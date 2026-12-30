"""Spiegazioni visive legate al contenuto di ciascuna storia.

La redazione (o l'assistente, in bozza) descrive la spiegazione con un testo strutturato, una riga per elemento.
Il sito la valida, controlla che ogni numero sia sostenuto dalle affermazioni della revisione e la disegna
come figura SVG a passi: si legge anche senza JavaScript, ha un testo equivalente e si anima solo a comando.

Cinque tipi, scelti fra le domande più frequenti del lettore:

    tipo: benchmark        «questo risultato è davvero migliore?»
    titolo: Il modello B è davvero migliore?
    misura: risposte corrette su 100
    scala: 0-100
    problemi: 100                                  (facoltativo: permette di stimare il rumore)
    valore: Modello A | 72 | 1 tentativo           (etichetta | numero | protocollo, facoltativo)
    valore: Modello B | 81 | 5 tentativi
    soglia: Oro | 29                               (facoltativo)
    nota: Testo libero                             (facoltativo, anche più volte)

    tipo: prova            «come si arriva a una dimostrazione verificata?»
    titolo: Dalla domanda alla prova controllata
    passo: Enunciato | fatto | Otto problemi indicati nel post
    passo: Verifica in Lean 4 | parziale | Non si sa per quali problemi
    (stati: fatto, dichiarato, parziale, non_indicato, assente)

    tipo: meccanismo       «come funziona?»
    titolo: Come collaborano gli agenti
    passo: Proponente | Un agente scrive un tentativo
    passo: Critico | Un secondo agente cerca l'errore
    ciclo: 2 -> 1 | Se trova un errore si ricomincia (facoltativo)

    tipo: dati             «quanto è grande?»
    titolo: Chi chiede consigli di salute all'IA
    misura: persone su 100, almeno una volta al mese
    valore: 2024 | 17
    valore: 2026 | 29

    tipo: tempo            «come ci siamo arrivati?»
    titolo: Un anno di dimostrazioni
    passo: Febbraio | Quattro problemi di Erdős risolti
    passo: Maggio | Altri nove
"""

from __future__ import annotations

import math
import re

TYPES = {"benchmark", "prova", "meccanismo", "dati", "tempo"}
STATUSES = {
    "fatto": "Verificato",
    "dichiarato": "Dichiarato dalla fonte",
    "parziale": "Solo in parte",
    "non_indicato": "Non indicato",
    "assente": "Assente",
}
NUM_RE = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)?")
MAX_STEPS = 6


def _num(s: str) -> float | None:
    try:
        return float(s.strip().replace(",", "."))
    except (ValueError, AttributeError):
        return None


def numbers_in(text: str) -> set[str]:
    out = set()
    for m in NUM_RE.findall(text or ""):
        v = _num(m)
        if v is not None:
            out.add(f"{v:g}")
    return out


def parse(text: str) -> tuple[dict | None, list[str]]:
    """Dal testo strutturato a un dizionario. Restituisce anche gli errori, in italiano."""
    text = (text or "").strip()
    if not text:
        return None, []
    spec: dict = {"values": [], "thresholds": [], "steps": [], "notes": [], "loops": []}
    errors: list[str] = []
    for n, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, rest = line.partition(":")
        if not sep:
            errors.append(f"Riga {n}: manca «chiave: valore».")
            continue
        key, rest = key.strip().lower(), rest.strip()
        parts = [p.strip() for p in rest.split("|")]
        if key == "tipo":
            spec["type"] = rest.lower()
        elif key in {"titolo", "misura"}:
            spec[{"titolo": "title", "misura": "measure"}[key]] = rest[:140]
        elif key == "scala":
            m = re.fullmatch(r"\s*(-?\d+(?:[.,]\d+)?)\s*-\s*(\d+(?:[.,]\d+)?)\s*", rest)
            if not m:
                errors.append(f"Riga {n}: la scala si scrive come «0-100».")
            else:
                spec["scale"] = (_num(m.group(1)), _num(m.group(2)))
        elif key == "problemi":
            v = _num(rest)
            if v is None or v < 1 or v != int(v):
                errors.append(f"Riga {n}: «problemi» deve essere un numero intero positivo.")
            else:
                spec["n"] = int(v)
        elif key in {"valore", "soglia"}:
            v = _num(parts[1]) if len(parts) > 1 else None
            if len(parts) < 2 or not parts[0] or v is None:
                errors.append(f"Riga {n}: si scrive «{key}: etichetta | numero».")
                continue
            item = {
                "label": parts[0][:60],
                "value": v,
                "raw": parts[1],
                "protocol": parts[2][:80] if len(parts) > 2 else "",
            }
            spec["values" if key == "valore" else "thresholds"].append(item)
        elif key == "passo":
            if len(parts) < 2 or not parts[0]:
                errors.append(
                    f"Riga {n}: si scrive «passo: nome | spiegazione» (o «nome | stato | spiegazione»)."
                )
                continue
            if len(parts) >= 3:
                status = parts[1].lower().replace(" ", "_")
                if status not in STATUSES:
                    errors.append(f"Riga {n}: stato «{parts[1]}» sconosciuto ({', '.join(STATUSES)}).")
                    continue
                spec["steps"].append({"label": parts[0][:50], "status": status, "text": parts[2][:240]})
            else:
                spec["steps"].append({"label": parts[0][:50], "status": "", "text": parts[1][:240]})
        elif key == "ciclo":
            m = re.fullmatch(r"\s*(\d+)\s*->\s*(\d+)\s*", parts[0])
            if not m:
                errors.append(f"Riga {n}: il ciclo si scrive «2 -> 1 | spiegazione».")
                continue
            spec["loops"].append(
                {
                    "from": int(m.group(1)),
                    "to": int(m.group(2)),
                    "text": (parts[1] if len(parts) > 1 else "")[:200],
                }
            )
        elif key == "nota":
            spec["notes"].append(rest[:240])
        else:
            errors.append(f"Riga {n}: chiave «{key}» sconosciuta.")
    kind = spec.get("type")
    if kind not in TYPES:
        errors.append(
            "Indica «tipo: benchmark», «tipo: prova», «tipo: meccanismo», «tipo: dati» o «tipo: tempo»."
        )
    if not spec.get("title"):
        errors.append("Manca «titolo».")
    if kind == "benchmark":
        if not 1 <= len(spec["values"]) <= 5:
            errors.append("Un benchmark ha da 1 a 5 righe «valore».")
        if "n" in spec and spec.get("scale", (0, 100))[0] != 0:
            errors.append("Per stimare il rumore la scala deve partire da 0.")
        if "n" in spec and "scale" not in spec:
            errors.append("Per stimare il rumore indica anche la scala (per esempio «scala: 0-100»).")
    if kind == "dati":
        if not 2 <= len(spec["values"]) <= 5:
            errors.append("Un confronto fra dati ha da 2 a 5 righe «valore».")
        if any(v["value"] < 0 for v in spec["values"]):
            errors.append("Le barre partono da zero: servono valori positivi.")
        if not spec.get("measure"):
            errors.append("Indica in «misura» che cosa si conta e con quale unità.")
    if kind in {"prova", "meccanismo", "tempo"}:
        if not 2 <= len(spec["steps"]) <= MAX_STEPS:
            errors.append(f"Servono da 2 a {MAX_STEPS} righe «passo».")
        if kind == "prova" and any(not s["status"] for s in spec["steps"]):
            errors.append("Nella spiegazione di una prova ogni passo indica lo stato (fatto, dichiarato, …).")
        for loop in spec["loops"]:
            if not (1 <= loop["from"] <= len(spec["steps"]) and 1 <= loop["to"] <= len(spec["steps"])):
                errors.append("Il ciclo collega passi che non esistono.")
    return (spec if not errors else None), errors


def unsupported_numbers(text: str, rev) -> list[str]:
    """Numeri della spiegazione che non compaiono nelle affermazioni o nei tre livelli della revisione."""
    if not (text or "").strip():
        return []
    claims = set()
    for c in rev.claims.all():
        claims |= numbers_in(f"{c.text} {c.value} {c.unit} {c.protocol}")
    prose = claims | numbers_in(
        " ".join([rev.title, rev.in_breve, rev.capire, rev.tecnico, rev.what_changed, rev.uncertain])
    )
    missing = set()
    for line in text.splitlines():
        key = line.partition(":")[0].strip().lower()
        if key in {"tipo", "scala"}:
            continue  # la scala è una scelta grafica, non un dato
        # I numeri disegnati come dati devono stare nelle affermazioni con evidenza; gli altri almeno nel testo.
        support = claims if key in {"valore", "soglia", "problemi"} else prose
        body = line.partition(":")[2]
        if key == "ciclo":
            body = body.partition("|")[2]  # «3 -> 2» sono numeri di passo, non dati
        missing |= numbers_in(body) - support
    return sorted(missing, key=float)


# --- Disegno -----------------------------------------------------------------------------------
# Le etichette restano testo HTML (leggibile e ridimensionabile su ogni schermo); le parti grafiche sono
# piccole tracce SVG in percentuale. Ogni elemento porta il numero del passo in cui compare.


def _fmt(v: float) -> str:
    if v >= 10000 and v == int(v):
        return f"{int(v):,}".replace(",", ".")
    return f"{v:g}".replace(".", ",")


def _benchmark(spec: dict) -> dict:
    values, thresholds = spec["values"], spec["thresholds"]
    lo, hi = spec.get("scale", (0.0, max([v["value"] for v in values + thresholds] + [1]) * 1.15))
    hi = hi if hi > lo else lo + 1

    def pct(v):
        return round((min(max(v, lo), hi) - lo) / (hi - lo) * 100, 2)

    n = spec.get("n")
    steps: list[dict] = []
    first = values[0]
    steps.append(
        {
            "label": first["label"],
            "text": f"{first['label']}: {_fmt(first['value'])}{' su ' + _fmt(hi) if lo == 0 else ''}{', ' + first['protocol'] if first['protocol'] else ''}.",
        }
    )
    if len(values) > 1:
        steps.append(
            {
                "label": "Il confronto",
                "text": "; ".join(
                    f"{v['label']}: {_fmt(v['value'])}{', ' + v['protocol'] if v['protocol'] else ''}"
                    for v in values[1:]
                )
                + ".",
            }
        )
    rows = []
    for i, v in enumerate(values):
        rows.append(
            {
                "label": v["label"],
                "protocol": v["protocol"],
                "value": _fmt(v["value"]),
                "pct": pct(v["value"]),
                "part": min(i, 1),
            }
        )
    part = len(steps)
    err_part = thr_part = None
    if n:
        ses = []
        for v, r in zip(values, rows, strict=True):
            p = min(max((v["value"] - lo) / (hi - lo), 0), 1)
            se = math.sqrt(p * (1 - p) / n) * (hi - lo)
            ses.append(se)
            r["err"] = (pct(v["value"] - 2 * se), pct(v["value"] + 2 * se))
        steps.append(
            {
                "label": "Quanto conta il caso",
                "text": f"Con {n} problemi lo stesso sistema, rimisurato, potrebbe ottenere qualche punto in più o in meno solo per caso: le barrette attorno a ogni risultato mostrano circa ±{_fmt(round(2 * max(ses), 1))} (due errori standard).",
            }
        )
        err_part, part = part, part + 1
    if thresholds:
        steps.append(
            {
                "label": "La soglia",
                "text": "; ".join(f"{t['label']}: {_fmt(t['value'])}" for t in thresholds) + ".",
            }
        )
        thr_part, part = part, part + 1
    verdict = []
    gap = None
    if len(values) >= 2:
        a, b = values[0], values[-1]
        diff = b["value"] - a["value"]
        gap = {"from": pct(a["value"]), "to": pct(b["value"])}
        if n:
            margin = 2 * math.sqrt(ses[0] ** 2 + ses[-1] ** 2)
            gap["margin"] = _fmt(round(margin, 1))
            if abs(diff) <= margin:
                verdict.append(
                    f"Lo scarto di {_fmt(round(abs(diff), 1))} punti è dentro il margine del caso (circa {_fmt(round(margin, 1))}): da solo non basta a dire che {b['label']} sia migliore."
                )
            else:
                verdict.append(
                    f"Lo scarto di {_fmt(round(abs(diff), 1))} punti supera il margine del caso (circa {_fmt(round(margin, 1))}): difficilmente è solo fortuna."
                )
        else:
            verdict.append(
                f"Lo scarto è di {_fmt(round(abs(diff), 1))}. Senza il numero di problemi non si può stimare quanto dipenda dal caso."
            )
        if len({v["protocol"] for v in values}) > 1:
            verdict.append("Le condizioni di prova sono diverse: il confronto non è alla pari.")
        gap["label"] = f"scarto {_fmt(round(abs(diff), 1))}" + (f" · margine ±{gap['margin']}" if n else "")
    for t in thresholds:
        best = values[-1]
        d = best["value"] - t["value"]
        if d >= 0:
            verdict.append(
                f"Il risultato di {best['label']} supera la soglia «{t['label']}» di {_fmt(round(d, 1))}."
            )
        else:
            verdict.append(
                f"Il risultato di {best['label']} è {_fmt(round(abs(d), 1))} sotto la soglia «{t['label']}»."
            )
    verdict += spec["notes"]
    verdict_part = None
    if verdict:
        steps.append({"label": "Che cosa se ne ricava", "text": " ".join(verdict)})
        verdict_part = part
    marks = [{"label": t["label"], "value": _fmt(t["value"]), "pct": pct(t["value"])} for t in thresholds]
    for r in rows[1:]:
        r["gap"] = gap if r is rows[-1] else None
    return {
        "rows": rows,
        "marks": marks,
        "lo": _fmt(lo),
        "hi": _fmt(hi),
        "err_part": err_part,
        "thr_part": thr_part,
        "verdict_part": verdict_part,
        "gap": gap,
        "computed": bool(n),
        "steps": steps,
    }


def _facts(spec: dict) -> dict:
    """Barre da zero, senza giudizi: due o più quantità misurate allo stesso modo."""
    top = max(v["value"] for v in spec["values"]) or 1
    rows = [
        {
            "label": v["label"],
            "protocol": v["protocol"],
            "value": _fmt(v["value"]),
            "pct": round(v["value"] / top * 100, 2),
            "part": i,
        }
        for i, v in enumerate(spec["values"])
    ]
    return {
        "rows": rows,
        "note": " ".join(spec["notes"]),
        "steps": [{"label": r["label"], "text": f"{r['label']}: {r['value']}."} for r in rows],
    }


def _chain(spec: dict) -> dict:
    loops = {}
    for lp in spec["loops"]:
        loops.setdefault(lp["from"] - 1, []).append(lp)
    out = []
    for i, s in enumerate(spec["steps"]):
        text = s["text"]
        back = [
            {"to": lp["to"], "to_label": spec["steps"][lp["to"] - 1]["label"], "text": lp["text"]}
            for lp in loops.get(i, [])
        ]
        out.append(
            {**s, "text": text, "status_label": STATUSES.get(s["status"], ""), "loops": back, "n": i + 1}
        )
    if spec["notes"]:
        out[-1]["note"] = " ".join(spec["notes"])
    return {"nodes": out, "steps": [{"label": s["label"], "text": s["text"]} for s in out]}


def build(text: str) -> dict | None:
    """Spiegazione pronta per il template, oppure None se il testo è vuoto o non valido."""
    spec, errors = parse(text)
    if not spec or errors:
        return None
    kind = spec["type"]
    geo = {"benchmark": _benchmark, "dati": _facts}.get(kind, _chain)(spec)
    return {
        "type": kind,
        "title": spec["title"],
        "measure": spec.get("measure", ""),
        "last": len(geo["steps"]) - 1,
        **geo,
    }
