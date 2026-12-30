"""Critico: prova a smontare il testo prima che lo veda un lettore.

Due passaggi. Il primo è fatto di regole e non si lascia convincere: numeri, nomi, lingua, toni, attribuzione. Il
secondo chiede al modello, una frase alla volta, se il materiale la sostiene. Una frase bocciata si toglie se il testo
regge senza; se tocca il cuore della notizia si riscrive una volta sola, poi la storia passa a una persona.
"""

from __future__ import annotations

import re

from ..qa import ATTRIBUTION_RE, FILLER, HYPE, MIND_RE, PRIMACY_RE, UNNAMED_RE, _found, own_words
from .engine import BadAnswer
from .spelling import misspelled

# Cambia quando cambia il modo di giudicare: una storia fermata da regole superate si può ritentare.
VERSION = "3"
CORE = ["titolo", "domanda", "risposta", "cosa_cambia", "perche_conta", "incerto", "limite", "in_breve"]
NUMBER = re.compile(r"\d+(?:[.,  ]\d{3})*(?:[.,]\d+)?")
SENTENCE = re.compile(r"(?<=[.!?])\s+")
NAME = re.compile(r"(?<![.!?«\"“:]\s)(?<!^)\b[A-ZÀ-Ý][\wÀ-ÿ’'-]{2,}")
ITALIAN = set(
    "il lo la i gli le un una di del della dei delle da dal in nel nella con su per tra che non è sono ha hanno si "
    "come più anche ma o e questo questa quando dove l a al alla allo agli alle dell all nell dall sull ora già solo se "
    "perché mentre può possono essere molto meno ogni chi cui".split()
)
# Parole che esistono anche in inglese o in altre lingue: da sole non dimostrano che il testo è italiano.
SHARED = {"in", "come", "a", "i", "o", "e", "per", "ha", "ma", "se", "la", "più"}
ENGLISH = set("the of and to with for that is are this from by an as it which was were be has have".split())
# Nomi sempre ammessi: parti del calendario, sigle e aggettivi comuni.
KNOWN = set(
    "ia ai news europa europeo europea europee europei terra sole luna internet web gennaio febbraio marzo aprile maggio "
    "giugno luglio agosto settembre ottobre novembre dicembre natale gpu cpu nord est ovest sud".split()
)
# Luoghi che in italiano cambiano nome: valgono solo se la fonte li cita con il suo.
PLACES = {
    "stati": "united states|u.s.|us |usa|american",
    "uniti": "united states|u.s.|us |usa|american",
    "regno": "united kingdom|uk |u.k.|brit|england",
    "unito": "united kingdom|uk |u.k.|brit|england",
    "unione": "european union|eu |union",
    "inghilterra": "england",
    "scozia": "scotland",
    "galles": "wales",
    "irlanda": "ireland",
    "cina": "china|chinese",
    "giappone": "japan",
    "corea": "korea",
    "germania": "german",
    "francia": "france|french",
    "spagna": "spain|spanish",
    "italia": "ital",
    "svizzera": "switzerland|swiss",
    "svezia": "swed",
    "norvegia": "norw",
    "danimarca": "denmark|danish",
    "finlandia": "finland|finnish",
    "paesi": "netherlands|dutch|countries",
    "bassi": "netherlands|dutch",
    "belgio": "belgi",
    "polonia": "poland|polish",
    "ucraina": "ukrain",
    "grecia": "gree",
    "turchia": "turk",
    "ungheria": "hungar",
    "repubblica": "republic|czech",
    "ceca": "czech",
    "cechia": "czech",
    "brasile": "brazil",
    "messico": "mexic",
    "argentina": "argentin",
    "cile": "chile",
    "perù": "peru",
    "thailandia": "thai",
    "filippine": "philippin",
    "singapore": "singapore",
    "nuova": "new ",
    "zelanda": "zealand",
    "sudafrica": "south africa",
    "egitto": "egypt",
    "marocco": "morocc",
    "etiopia": "ethiopia",
    "giordania": "jordan",
    "arabia": "arabia|saudi",
    "emirati": "emirates|uae",
    "israele": "israel",
    "londra": "london",
    "parigi": "paris",
    "berlino": "berlin",
    "roma": "rome",
    "pechino": "beijing",
    "organizzazione": "organi[sz]ation|who ",
    "nazioni": "nations|un ",
    "unite": "united nations|un ",
    "onu": "united nations|un ",
    "oms": "world health|who ",
    "asia": "asia",
    "africa": "africa",
    "america": "america",
}
# Falsi amici che cambiano il senso: parola italiana, parola inglese che la provoca, traduzione giusta.
FALSE_FRIENDS = [
    (
        r"licenziat\w+|licenziare",
        r"licen[sc]\w+",
        r"fired|laid off|layoffs?|dismiss\w+",
        "concesso o ottenuto in licenza",
    ),
    (r"eventualmente", r"eventually", r"possibly|if needed", "alla fine"),
    (r"educazione superiore", r"higher education", r"$^", "università"),
    (r"plasm(?:a|ò|ano|at[oaie]|are|ando)", r"shap(?:e[sd]?|ing)", r"$^", "influenzato, cambiato"),
    (r"viaggi[oa]?", r"journeys?", r"travel\w*|trips?|flights?", "percorso"),
    (r"(?:un|il|del|dal|nel) pilota", r"pilots?", r"drivers?|aircraft|flight", "progetto pilota"),
    (r"valorizz\w+", r"valued?|valuing", r"enhanc\w+", "apprezzare, tenere a"),
    (r"evidenze? aneddotic\w+", r"anecdotal", r"$^", "testimonianze isolate"),
]
# Rimandi a qualcosa che chi legge non ha davanti: nella fonte avevano un senso, da soli no.
DANGLING = re.compile(
    r"\b(?:a (?:quel|questo|tale) livello|verso questo momento|come (?:detto|visto) sopra)\b", re.I
)
# «L'IA plasmò»: un titolo di cronaca in italiano usa il presente o il passato prossimo.
REMOTE_PAST = re.compile(r"\b(?!può\b|però\b|ciò\b|perciò\b|falò\b)[a-zà-ù]{3,}(?:ò|arono|irono)\b")
MIN_CAPIRE_WORDS = 70


def digits(text: str) -> set[str]:
    """Numeri confrontabili fra grafia inglese e italiana: contano le cifre, non i separatori."""
    out = set()
    for raw in NUMBER.findall(text or ""):
        only = re.sub(r"\D", "", raw)
        out.add(only.lstrip("0") or "0")
    return out


def percents(text: str) -> set[str]:
    return {p.replace(",", ".") for p in PERCENT.findall(text or "")}


def _fold(text: str) -> str:
    return re.sub(r"[^\w]+", " ", (text or "").lower().replace("’", "'"))


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE.split(text or "") if s.strip()]


def all_text(draft: dict) -> str:
    return " ".join([*(draft[f] for f in CORE), *draft["capire"], *draft["tecnico"]])


def language_ok(text: str) -> bool:
    words = re.findall(r"[a-zà-ÿ]+", text.lower())
    it, en = sum(w in ITALIAN for w in words), sum(w in ENGLISH for w in words)
    if len(words) < 8 or (it >= len(words) * 0.12 and en <= it * 0.25):
        return True
    # Una frase fitta di nomi e verbi ha poche parole di servizio: basta che siano italiane e nessuna inglese.
    return not en and any(w in ITALIAN - SHARED for w in words)


# Concordanze che il modello sbaglia: nomi in -mento sono maschili, quelli in -zione femminili.
AGREEMENT = re.compile(
    r"\b(?:(?:la|una|le|della|delle|alla|alle|nella|nelle|dalla|dalle|sulla|sulle|questa|queste) [a-zà-ù]{3,}ment[oi]"
    r"|(?:il|lo|un|uno|i|gli|del|dello|dei|degli|al|ai|agli|nel|nei|negli|dal|dai|dagli|sul|sui|sugli|questo|questi)"
    r" [a-zà-ù]{3,}zion[ei]"
    r"|(?:la|una|della|alla|nella|questa) (?:stessa |propria )?(?:rigore|errore|valore|settore|fattore|motore|colore"
    r"|dolore|timore|calore))\b",
    re.I,
)


# Parole inglesi che hanno una traduzione corrente: restare vicini alla fonte non è una scusa.
TRANSLATE = {
    "nurse": "infermieri",
    "nurses": "infermieri",
    "healthcare": "assistenza sanitaria",
    "provider": "fornitore",
    "providers": "fornitori",
    "teacher": "insegnante",
    "teachers": "insegnanti",
    "student": "studente",
    "students": "studenti",
    "worker": "lavoratore",
    "workers": "lavoratori",
    "researcher": "ricercatore",
    "researchers": "ricercatori",
    "customer": "cliente",
    "customers": "clienti",
    "church": "chiesa",
    "scan": "esame",
    "journey": "percorso",
    "skill": "competenza",
    "skills": "competenze",
    "insight": "indicazione",
    "insights": "indicazioni",
    "issue": "problema",
    "issues": "problemi",
}
# «Milioni di controlli» quando la fonte dice «oltre un milione»: l'ordine di grandezza deve stare nella fonte.
MAGNITUDE = [
    (r"(?<!\d )milioni di", r"millions", "milioni"),
    (r"(?<!\d )miliardi di", r"billions", "miliardi"),
    (r"(?<!\d )migliaia di", r"thousands", "migliaia"),
]
# «Triplicato» quando si passa dal 17% al 29%: chi moltiplica o divide deve trovarlo scritto nella fonte.
MULTIPLES = [
    (r"raddoppi\w+|il doppio", r"doubl\w+|twice|two-?fold|raddoppi\w+|doppio"),
    (r"triplic\w+|il triplo", r"tripl\w+|three times|three-?fold"),
    (r"quadruplic\w+|il quadruplo", r"quadrupl\w+|four times|four-?fold"),
    (r"dimezz\w+|la metà", r"hal(?:f|ve[sd]?|ving)|50 ?(?:%|per ?cent)|dimezz\w+|metà"),
]
PERCENT = re.compile(r"(\d+(?:[.,]\d+)?) ?(?:%|per ?cent(?:o|age)?\b|(?:su|in|out of) (?:100|cento)\b)", re.I)
COUNTED = re.compile(
    r"\b(?:due|tre|quattro|cinque|sei|sette|otto|nove|dieci|venti|trenta|cento) (?:milioni|miliardi)"
)


def _supported(name: str, folded: str) -> bool:
    if name in KNOWN or f" {name}" in folded or name[:-1] in folded:
        return True
    return name in PLACES and bool(re.search(rf" (?:{PLACES[name].replace('.', ' ')})", folded))


def problems_in(text: str, source: str) -> list[str]:
    """Difetti verificabili di un testo rispetto alla fonte."""
    out = []
    extra = digits(text) - digits(source)
    if extra:
        out.append("numeri assenti dalla fonte: " + ", ".join(sorted(extra)))
    # «Sbaglia il 5% delle volte» può essere un conto fatto dal modello: vale solo se la fonte lo dice.
    elif computed := percents(text) - percents(source):
        out.append("percentuali assenti dalla fonte: " + ", ".join(f"{p}%" for p in sorted(computed)))
    folded = f" {_fold(source)} "
    unknown = []
    for name in dict.fromkeys(NAME.findall(own_words(text))):
        base = _fold(name).strip()
        parts = [p for p in base.split() if len(p) > 2]
        if parts and not all(_supported(p, folded) for p in parts):
            unknown.append(name)
    if unknown:
        out.append("nomi assenti dalla fonte: " + ", ".join(unknown[:5]))
    own = own_words(text)
    for word in _found(HYPE, own) + _found(FILLER, own):
        out.append(f"espressione da evitare: «{word}»")
    for m in MIND_RE.finditer(own):
        out.append(
            f"«{m[0]}» attribuisce una mente all'IA: di' che cosa fa, per esempio risponde o riconosce"
        )
    for m in UNNAMED_RE.finditer(own):
        out.append(f"espressione da evitare: «{m[0]}»: di' chi, con il nome che dà la fonte")
    if wrong := AGREEMENT.search(own):
        out.append(f"concordanza sbagliata: «{wrong[0]}»")
    for italian, english, legit, right in FALSE_FRIENDS:
        if re.search(rf"\b(?:{italian})\b", own, re.I) and re.search(rf"\b(?:{english})\b", source, re.I):
            if not re.search(rf"\b(?:{legit})\b", source, re.I):
                out.append(f"falso amico: qui la fonte vuol dire «{right}»")
    for word in dict.fromkeys(re.findall(r"[a-z]+", own.lower())):
        if word in TRANSLATE:
            out.append(f"parola da tradurre: «{word}» in italiano è «{TRANSLATE[word]}»")
    counted = COUNTED.sub("", own)
    for italian, english, name in MAGNITUDE:
        if re.search(rf"\b{italian}", counted, re.I) and not re.search(rf"\b{english}|{name}", source, re.I):
            out.append(f"quantità non sostenuta: la fonte non parla di «{name}» in generale")
    for italian, english in MULTIPLES:
        if (m := re.search(rf"\b(?:{italian})\b", own, re.I)) and not re.search(
            rf"\b(?:{english})", source, re.I
        ):
            out.append(f"calcolo non presente nella fonte: «{m[0]}»")
    if m := re.search(r"\b(?:al|nel|il) meno (?:del )?\d+", own, re.I):
        out.append(f"«{m[0]}» si legge al contrario, come «almeno»: scrivi «in meno del …»")
    if m := DANGLING.search(own):
        out.append(f"«{m[0]}» rimanda a qualcosa che il lettore non vede: di' a che cosa ti riferisci")
    if re.search(r"\bda un[ao]? [a-z]+ di volte", own, re.I):
        out.append("frase sbagliata: «da un … di volte»")
    if "!" in own:
        out.append("punto esclamativo")
    if not language_ok(text):
        out.append("testo non in italiano")
    else:
        wrong = misspelled(text, source)
        if wrong:
            out.append("parole che in italiano non esistono: " + ", ".join(wrong[:5]))
    return out


# Dopo un taglio la frase seguente può restare appesa a quella che non c'è più.
LINK = re.compile(r"^(?:tuttavia|però|inoltre|invece|quindi|eppure|infatti|ma)\b,? *", re.I)
POINTS_BACK = re.compile(
    r"^(?:quest[oaie]|ciò|così|per questo|in questo modo|lo stesso|entramb[ie]|quando invece|(?:il|la) (?:second|terz)[oa]|gli altri|le altre)\b",
    re.I,
)


def without(paragraph: str, wrong) -> str:
    """Toglie le frasi sbagliate e aggiusta quelle che si appoggiavano a loro."""
    out, gap = [], False
    for s in sentences(paragraph):
        if wrong(s) or (gap and POINTS_BACK.match(LINK.sub("", s))):
            gap = True
            continue
        if gap and (rest := LINK.sub("", s)) != s:
            s = rest[:1].upper() + rest[1:]
        out.append(s)
        gap = False
    return " ".join(out)


def same(a: str, b: str) -> bool:
    """Due campi che dicono la stessa cosa con le stesse parole."""
    x, y = (set(re.findall(r"[a-zà-ÿ]{4,}|\d+", t.lower())) for t in (a, b))
    return bool(x and y) and len(x & y) >= 0.8 * min(len(x), len(y))


def rules(draft: dict, material, *, declared: bool) -> tuple[list[str], dict]:
    """Errori del cuore della storia e testo ripulito dalle frasi difettose nei livelli lunghi."""
    source = f"{material.text} {material.publisher} {material.date}"
    fatal = []
    for f in CORE:
        if not draft[f]:
            fatal.append(f"«{f}» è vuoto")
        fatal += [f"in «{f}»: {p}" for p in problems_in(draft[f], source)]
    if not 15 <= len(draft["titolo"]) <= 110:
        fatal.append(f"il titolo ha {len(draft['titolo'])} caratteri: massimo 75")
    if m := REMOTE_PAST.search(own_words(draft["titolo"])):
        fatal.append(f"in «titolo»: «{m[0]}» è passato remoto: usa il presente o il passato prossimo")
    if not draft["domanda"].endswith("?"):
        fatal.append("la domanda non finisce con il punto interrogativo")
    if same(draft["limite"], draft["risposta"]):
        fatal.append("in «limite»: ripete la risposta: scrivi che cosa la fonte non dimostra o non dice")
    for f, most in (("domanda", 200), ("risposta", 400), ("limite", 300)):
        if len(draft[f]) > most:
            fatal.append(f"in «{f}»: testo troppo lungo, massimo {most} caratteri")
    if declared and not ATTRIBUTION_RE.search(f"{draft['titolo']} {draft['risposta']}"):
        fatal.append("né il titolo né la risposta dicono chi lo afferma: usa «secondo …»")
    for f in ("titolo", "risposta", "in_breve"):
        for m in PRIMACY_RE.finditer(own_words(draft[f])):
            fatal.append(f"in «{f}»: il primato «{m.group(0)}» va tolto o attribuito alla fonte")
    cleaned = {}
    for f in ("capire", "tecnico"):
        kept = [without(p, lambda s: bool(problems_in(s, source))) for p in draft[f]]
        cleaned[f] = [p for p in kept if p]
    draft = {**draft, **cleaned}
    return list(dict.fromkeys(fatal + too_short(draft))), draft


def too_short(draft: dict) -> list[str]:
    """Dopo i tagli la spiegazione deve reggere ancora."""
    out = []
    words = sum(len(p.split()) for p in draft["capire"])
    if words < MIN_CAPIRE_WORDS:
        out.append(
            f"in «capire»: tolte le frasi che la fonte non sostiene restano {words} parole: conserva quelle buone e "
            "completa fino a tre paragrafi, circa 120 parole"
        )
    if not draft["tecnico"]:
        out.append(
            "in «tecnico»: nessuna frase è sostenuta dalla fonte: riscrivi con i soli dati del MATERIALE"
        )
    return out


# Chiavi e valori brevi: un giudizio su quaranta righe non deve costare più della scrittura.
VERDICTS = {"ok": "sostenuta", "troppo": "esagerata", "no": "assente", "confusa": "confusa"}


def schema_for(rows: int, sentences_in_source: int = 999) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["esiti"],
        "properties": {
            "esiti": {
                "type": "array",
                "minItems": rows,
                "maxItems": rows,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["r", "f", "e"],
                    "properties": {
                        "r": {"type": "integer", "minimum": 1, "maximum": rows},
                        "f": {"type": "integer", "minimum": 0, "maximum": sentences_in_source},
                        "e": {"type": "string", "enum": list(VERDICTS)},
                    },
                },
            }
        },
    }


TASK = """COMPITO: sei un verificatore severo e non hai scritto tu questo testo. Per ogni riga, in ordine, indica:
r = numero della riga; f = numero della frase del MATERIALE che la sostiene (0 se nessuna); e = esito, fra
ok = il MATERIALE dice la stessa cosa, anche con altre parole, oppure è una cautela sensata su ciò che non dice
(un esempio che comincia con «Immagina» è ok se non aggiunge fatti sulla notizia)
troppo = dice più del MATERIALE: più certezza, più ampiezza, una causa o una conseguenza che non c'è
no = il MATERIALE non ne parla o dice il contrario
confusa = la frase in italiano è sgrammaticata, ambigua o non si capisce da sola

"""


ONE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["f", "in_piu", "e"],
    "properties": {
        "f": {"type": "integer", "minimum": 0, "maximum": 999},
        "in_piu": {"type": "string", "maxLength": 70},
        "e": {"type": "string", "enum": ["ok", "troppo", "no"]},
    },
}
# Dire prima che cosa la frase aggiunge, e poi decidere, dimezza gli errori del modello piccolo.
ONE = """COMPITO: controlla UNA sola frase scritta da un collega. Confronta il significato, non le parole: la frase è \
in italiano, il MATERIALE può essere in inglese. Riassumere e tacere dettagli è permesso.
f = numero della frase del MATERIALE più vicina (0 se nessuna)
in_piu = che cosa la FRASE afferma e il MATERIALE no, in massimo 8 parole; «niente» se non aggiunge nulla
e = ok se in_piu è «niente» o se è una cautela su ciò che non si sa; troppo se aggiunge una certezza, una causa, un \
effetto o una quantità; no se il MATERIALE dice il contrario o non ne parla

FRASE: """


def lines_to_check(draft: dict) -> list[tuple[str, str]]:
    rows = [("titolo", draft["titolo"])]
    for f in ("risposta", "cosa_cambia", "perche_conta", "in_breve"):
        rows += [(f, s) for s in sentences(draft[f])]
    for f in ("capire", "tecnico"):
        rows += [(f, s) for p in draft[f] for s in sentences(p)]
    seen, out = set(), []
    for field, text in rows:
        if text not in seen:
            seen.add(text)
            out.append((field, text))
    return out[:40]


def _one_by_one(engine, prefix: str, system: str, rows, keep_alive) -> list[dict]:
    """Una domanda per frase. Con tutte le righe insieme il modello locale finisce per dare a tutte lo stesso voto."""
    out = []
    for i, (_field, text) in enumerate(rows, 1):
        if keep_alive:
            keep_alive()
        try:
            out.append({"r": i, **engine.ask(system, prefix + ONE + text, ONE_SCHEMA, max_tokens=80)})
        except BadAnswer:
            continue  # resta «senza giudizio», quindi non passa
    return out


def _together(engine, prefix: str, system: str, rows, material) -> list[dict]:
    listed = "\n".join(f"{i}. {t}" for i, (_f, t) in enumerate(rows, 1))
    # Una riga di verdetto occupa quasi trenta token: il margine evita di buttare un testo per un taglio.
    data = engine.ask(
        system,
        prefix + TASK + listed,
        schema_for(len(rows), len(material.sentences)),
        max_tokens=48 * len(rows) + 200,
    )
    return data.get("esiti", [])


def faults(notes: list[str]) -> dict[str, str]:
    """Campi da riparare e perché: ogni difetto appartiene a un campo solo."""
    out: dict[str, str] = {}
    for note in notes:
        if m := re.match(r"(?:in )?«(\w+)»", note):
            field = m[1]
        elif note.startswith("il titolo"):
            field = "titolo"
        elif note.startswith("la domanda"):
            field = "domanda"
        else:  # «né il titolo né la risposta dicono chi lo afferma»: basta la risposta
            field = "risposta"
        out[field] = f"{out[field]}; {note}" if field in out else note
    return out


def judge(engine, prefix: str, system: str, draft: dict, material, keep_alive=None, before=None) -> dict:
    """Giudizio del modello, riga per riga. Non passa una riga senza giudizio, né un fatto centrale senza una frase.

    «before» conserva i giudizi della versione precedente: None se approvata, altrimenti il motivo del rifiuto. Una
    frase identica non si giudica due volte, così un rifiuto non diventa un sì solo perché si è chiesto di nuovo.
    """
    before = before or {}
    every = lines_to_check(draft)
    refused = [before[t] for _f, t in every if before.get(t)]
    rows = [(f, t) for f, t in every if t not in before]
    if not rows:
        return {"checked": len(every), "bad": refused, "good": [t for _f, t in every if not before[t]]}
    if getattr(engine, "one_by_one", False):
        answers = _one_by_one(engine, prefix, system, rows, keep_alive)
    else:
        answers = _together(engine, prefix, system, rows, material)
    verdicts, extra = {}, {}
    for e in answers:
        row = e.get("r")
        if not isinstance(row, int) or not 1 <= row <= len(rows):
            continue
        verdict = VERDICTS.get(e.get("e"), "senza giudizio")
        if verdict == "sostenuta" and rows[row - 1][0] in CORE and not material.quote(e.get("f")):
            verdict = "senza una frase che la sostenga"
        verdicts[row] = verdict
        extra[row] = str(e.get("in_piu") or "").strip(" .")
    bad = [
        {
            "campo": f,
            "testo": t,
            "esito": verdicts.get(i, "senza giudizio"),
            "in_piu": "" if extra.get(i, "").lower() == "niente" else extra.get(i, ""),
        }
        for i, (f, t) in enumerate(rows, 1)
        if verdicts.get(i) != "sostenuta"
    ]
    wrong = {b["testo"] for b in bad}
    wrong |= {b["testo"] for b in refused}
    return {"checked": len(every), "bad": refused + bad, "good": [t for _f, t in every if t not in wrong]}


def prune(draft: dict, bad: list[dict]) -> tuple[dict, list[str]]:
    """Toglie le frasi bocciate dai livelli lunghi; quelle del cuore diventano note per la riscrittura."""
    drop = {b["testo"] for b in bad if b["campo"] in {"capire", "tecnico"}}
    out = dict(draft)
    for f in ("capire", "tecnico"):
        paragraphs = [without(p, drop.__contains__) for p in draft[f]]
        out[f] = [p for p in paragraphs if p]
    notes = [
        f"in «{b['campo']}» la frase «{b['testo'][:160]}» è {b['esito']}"
        + (f": aggiunge «{b['in_piu']}»" if b.get("in_piu") else "")
        for b in bad
        if b["campo"] in CORE
    ]
    return out, notes + too_short(out)
