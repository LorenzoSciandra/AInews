"""Figure: una spiegazione visiva fatta per questa notizia, oppure nessuna.

Il modello sceglie la forma e riempie le voci; ogni voce rimanda a una frase della fonte e ogni numero disegnato deve
trovarsi in quella frase. Il disegno lo fa il sito con le sue figure a passi. Meglio nessuna figura che una generica.
"""

from __future__ import annotations

import re

from .critic import digits, language_ok, problems_in
from .writer import italian_acronym

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["forma", "titolo", "misura", "voci"],
    "properties": {
        "forma": {"type": "string", "enum": ["dati", "tempo", "meccanismo", "nessuna"]},
        "titolo": {"type": "string"},
        "misura": {"type": "string"},
        "voci": {
            "type": "array",
            "maxItems": 5,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["etichetta", "valore", "testo", "frase"],
                "properties": {
                    "etichetta": {"type": "string"},
                    "valore": {"type": "string"},
                    "testo": {"type": "string"},
                    "frase": {"type": "integer"},
                },
            },
        },
    },
}
TASK = """COMPITO: scegli la figura che fa capire meglio questa notizia a chi parte da zero.
dati = da 2 a 5 numeri della STESSA grandezza e con la STESSA unità, da confrontare con barre (per esempio la stessa \
percentuale in due anni). «misura» dice che cosa si conta e l'unità; «valore» è solo il numero.
tempo = da 3 a 5 momenti in ordine di data. «etichetta» è la data, «testo» che cosa è successo.
meccanismo = da 3 a 5 passi che spiegano come funziona. «etichetta» è il nome del passo in 1-4 parole, «testo» lo \
spiega in una frase di massimo 20 parole.
nessuna = se nessuna delle tre aiuta davvero.
Preferisci «meccanismo» quando la fonte spiega come funziona qualcosa. Non mescolare grandezze diverse.
«titolo» è una domanda o una frase di massimo 60 caratteri. «frase» è il numero della frase del MATERIALE che contiene \
quel dato o quel passo. Scrivi in italiano."""


def _clean(text: str, limit: int) -> str:
    text = " ".join(str(text or "").replace("|", "/").split()).rstrip(" .")
    return text if len(text) <= limit else ""


def draw(engine, start: str, system: str, material, about: str = "") -> dict:
    """Testo della figura e affermazioni che la sostengono, oppure il motivo per cui non c'è."""
    told = (
        f"\nLa storia già scritta dice: «{about}». La figura deve spiegare proprio questo." if about else ""
    )
    data = engine.ask(system, start + TASK + told, SCHEMA, max_tokens=700)
    kind = data.get("forma")
    if kind not in {"dati", "tempo", "meccanismo"}:
        return {"text": "", "why": "nessuna forma aiuta a capire questa notizia", "claims": []}
    title = italian_acronym(_clean(data.get("titolo"), 90), start)
    items, claims, seen, dropped = [], [], set(), []

    def nothing(why: str) -> dict:
        return {"text": "", "why": why, "claims": [], "dropped": dropped}

    for v in data.get("voci") or []:
        quote = material.quote(v.get("frase"))
        label = italian_acronym(_clean(v.get("etichetta"), 50), start)
        text = italian_acronym(_clean(v.get("testo"), 220), start)
        if not quote or not label or label.lower() in seen:
            dropped.append(f"{label or v.get('etichetta')}: senza frase della fonte, ripetuta o troppo lunga")
            continue
        if kind == "dati":
            raw = re.sub(r"[^\d.,]", "", str(v.get("valore") or "")).strip(".,")
            # Il numero deve stare proprio nella frase citata, non altrove nel testo.
            if not raw or not digits(raw) <= digits(quote):
                dropped.append(f"{label} = {v.get('valore')}: il numero non è nella frase citata")
                continue
            # «40.000» nel testo italiano e «40,000» in una fonte inglese sono lo stesso numero, non quaranta.
            if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw) and re.sub(r"[.,]", ",", raw) in quote:
                value = re.sub(r"[.,]", "", raw)
            else:
                value = raw.replace(",", ".")
            items.append(f"valore: {label} | {value}")
            claims.append({"text": f"{label}: {value}", "quote": quote, "value": value})
        else:
            wrong = problems_in(f"{label}. {text}", f"{material.text} {material.date}")
            if not text or wrong:
                dropped.append(f"{label}: {wrong[0] if wrong else 'testo assente o troppo lungo'}")
                continue
            items.append(f"passo: {label} | {text}.")
        seen.add(label.lower())
    enough = 2 if kind == "dati" else 3
    if len(items) < enough:
        return nothing(f"figura «{kind}» scartata: {len(items)} voci valide, ne servono {enough}")
    wrong = problems_in(title, material.text)
    if not title or wrong or not language_ok(title):
        dropped.append(f"titolo: {data.get('titolo')} ({wrong[0] if wrong else 'non utilizzabile'})")
        return nothing(f"figura «{kind}» scartata: il titolo non regge")
    lines = [f"tipo: {kind}", f"titolo: {title}"]
    if kind == "dati":
        measure = _clean(data.get("misura"), 120)
        # «su 100» è il modo italiano di dire «per cento»: vale se la fonte parla di percentuali.
        percent = " 100" if re.search(r"%|per ?cent", material.text) else ""
        if not measure or problems_in(measure, material.text + percent):
            return nothing("figura «dati» scartata: manca l'unità di misura")
        lines.append(f"misura: {measure}")
        claims = [{**c, "text": f"{measure}, {c['text']}"} for c in claims]
    return {
        "text": "\n".join(lines + items),
        "why": f"figura «{kind}» con {len(items)} voci",
        "claims": claims,
        "dropped": dropped,
    }
