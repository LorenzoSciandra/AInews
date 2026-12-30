"""Controllo editoriale: gli avvisi che una persona legge prima di approvare.

Applica `docs/editoriale/VOCE.md` e `docs/editoriale/QA-EDITORIALE.md`. Ogni controllo nomina una classe di errore
che altrimenti arriva al lettore. Segnala e spiega: non blocca, non corregge e non pubblica. I blocchi veri restano in
`services.validate_revision`. Le espressioni regolari non capiscono il testo: un avviso può essere sbagliato, e decide
chi cura la storia. Il testo fra virgolette è di altri e non viene giudicato.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

GATES = [
    ("mandato", "Mandato"),
    ("fatti", "Fatti e attribuzione"),
    ("struttura", "Struttura e chiarezza"),
    ("automatico", "Testo automatico"),
    ("voce", "Voce"),
    ("ricerca", "Ricerca e citazione"),
]
GATE_LABELS = dict(GATES)

# I pilastri della strategia (docs/editoriale/STRATEGIA.md): ogni tema del sito appartiene a uno solo.
PILLARS = {
    "Che cosa è stato davvero dimostrato": ["matematica", "ricerca", "benchmark"],
    "Che cosa si può fare oggi": ["modelli-agenti", "applicazioni", "infrastrutture"],
    "Che cosa cambia per le persone": ["lavoro-societa", "politica", "agi-sicurezza"],
    "Come si impara": ["imparare"],
}

# Parole che promettono più di quanto una fonte possa sostenere.
HYPE = [
    r"rivoluzionari[oaie]",
    r"rivoluziona\w*",
    r"epocal[ei]",
    r"game.?changer",
    r"dirompent[ei]",
    r"sbalorditiv[oaie]",
    r"incredibil[ei]",
    r"straordinari[oaie]",
    r"stupefacent[ei]",
    r"all'avanguardia",
    r"di nuova generazione",
    r"senza precedenti",
    r"cambierà (?:tutto|per sempre|il mondo)",
    r"il futuro è (?:qui|già)",
]
# Verbi della mente umana attribuiti a un sistema: il lettore ne ricava una capacità che nessuno ha misurato.
MIND = r"(?:il modello|il sistema|l'ia|l'intelligenza artificiale|l'agente|gli agenti|i modelli)"
MIND_RE = re.compile(
    rf"\b{MIND}\s+(?:non\s+)?(?:capisc\w+|comprend(?:e|ono)|pensa(?:no)?|vuole|vogliono|crede|credono|"
    r"è consapevole|ha intuito|intuisc\w+)\b",
    re.I,
)
# Formule che un modello linguistico, o chi scrive in fretta, usa per riempire.
FILLER = [
    r"in un mondo (?:in cui|sempre più|che)",
    r"nell'era del(?:l'|la )",
    r"è importante (?:notare|sottolineare|ricordare)",
    r"vale la pena (?:notare|sottolineare|ricordare)",
    r"non si tratta solo di",
    r"gioca(?:no)? un ruolo (?:chiave|cruciale|fondamentale)",
    r"in conclusione",
    r"in definitiva",
    r"detto questo",
    r"apre la strada a",
    r"segna(?:no)? un passo (?:avanti|importante)",
    r"una pietra miliare",
    r"e molto altro",
    r"solo il tempo (?:lo )?dirà",
]
UNNAMED_RE = re.compile(
    r"\b(?:secondo (?:gli |alcuni |molti |diversi )?(?:esperti|studi|analisti|ricercatori)|"
    r"(?:molti|alcuni|diversi|numerosi) (?:esperti|studi|analisti|ricercatori)|"
    r"gli studi (?:dimostrano|dicono|mostrano)|si dice che)\b",
    re.I,
)
# Primati: la fonte deve dirlo e la storia deve averlo fra le affermazioni.
PRIMACY_RE = re.compile(
    r"\bper la prima volta\b|\bmai prima\b|\bil miglior(?:e)? risultato\b|\bstato dell'arte\b|\b(?:un|il) record\b|"
    r"\bil prim[oa] (?:\w+ ){0,3}(?:al mondo|di sempre|dal \d{4})|\bprimo algoritmo\b|"
    r"\b(?:il|la|i|le) più \w+ (?:al mondo|di sempre|mai \w+)",
    re.I,
)
ATTRIBUTION_RE = re.compile(
    r"\b(?:secondo|rivendica\w*|dichiara\w*|annuncia\w*|afferma\w*|sostien\w*|sosteng\w*|attribui\w*|"
    r"riferi\w*|comunica\w*|presenta\w*|promett\w*|stima\w*|dice|dicono|propon\w*)\b",
    re.I,
)
ACRONYM_RE = re.compile(r"\b[A-Z]{3,}\b")
KNOWN_ACRONYMS = {"USA", "ONU", "PDF", "API", "GPU", "CPU", "OCSE", "ISTAT", "HTML", "CEO"}
QUOTED_RE = re.compile(r"«[^»]*»|“[^”]*”|\"[^\"]*\"")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")

DECLARED = {"dichiarazione", "preprint", "stima", "scenario"}
TITLE_MAX = 70
SENTENCE_MAX = 38
DASHES_PER_1000 = 8
BODY = [
    ("title", "Titolo"),
    ("short_title", "Titolo breve"),
    ("dek", "Sommario"),
    ("what_changed", "Cosa è cambiato"),
    ("why_it_matters", "Perché conta"),
    ("uncertain", "Cosa resta incerto"),
    ("in_breve", "In breve"),
    ("capire", "Capire"),
    ("tecnico", "Tecnico"),
    ("reader_question", "Domanda del lettore"),
    ("short_answer", "Risposta breve"),
    ("main_limit", "Limite principale"),
]
LABELS = dict(BODY)

# Istruzioni di voce per la redazione assistita: la stessa regola che poi controlla la bozza.
VOICE_RULES = """- Voce: precisa, sobria, franca sui limiti. Mai entusiasta, mai allarmata, mai ironica su chi non sa.
- Il titolo attribuisce ciò che è solo dichiarato («Google rivendica…», «Secondo…») e non promette più della fonte.
- Un primato («il primo», «il miglior risultato», «per la prima volta») si scrive solo se la fonte lo dice, con \
una affermazione in «claims», e tenendo conto dei risultati più recenti che la stessa fonte cita.
- Niente parole come rivoluzionario, epocale, dirompente, senza precedenti; niente punti esclamativi.
- Un sistema non «capisce», «pensa» o «vuole»: di' che cosa fa e come è stato misurato.
- Niente formule di riempimento («in un mondo in cui», «è importante notare», «in conclusione») e niente autorità \
senza nome («secondo gli esperti», «gli studi dimostrano»).
- Spiega ogni sigla la prima volta che compare in «in_breve»."""


@dataclass(frozen=True)
class Finding:
    gate: str
    field: str
    text: str
    must_fix: bool = False  # da risolvere prima di approvare, secondo il giudizio di chi cura

    def __str__(self) -> str:
        where = f"«{LABELS[self.field]}»: " if self.field in LABELS else ""
        return f"{GATE_LABELS[self.gate]} · {where}{self.text}"


def own_words(text: str) -> str:
    """Il testo della redazione, senza le citazioni e con gli apostrofi uniformi."""
    return QUOTED_RE.sub(" ", (text or "").replace("’", "'"))


def _found(patterns: list[str], text: str) -> list[str]:
    return list(
        dict.fromkeys(m.group(0) for m in re.finditer(r"\b(?:" + "|".join(patterns) + r")", text, re.I))
    )


def voice_findings(text: str, field: str = "") -> list[Finding]:
    """Voce e riempitivi in un testo qualsiasi: serve alle bozze e ai testi dell'interfaccia."""
    out, own = [], own_words(text)
    for word in _found(HYPE, own):
        out.append(Finding("voce", field, f"«{word}» promette più di una fonte: di' il fatto o il numero."))
    for m in MIND_RE.finditer(own):
        out.append(
            Finding("voce", field, f"«{m.group(0)}» attribuisce una mente al sistema: scrivi che cosa fa.")
        )
    if "!" in own:
        out.append(Finding("voce", field, "togli il punto esclamativo."))
    for phrase in _found(FILLER, own):
        out.append(Finding("automatico", field, f"«{phrase}» è riempitivo: taglia o scrivi il dato."))
    return out


def review(rev, claims=None) -> list[Finding]:
    """Tutti gli avvisi su una revisione, nell'ordine dei passaggi di GATES. I campi vuoti non danno avvisi."""
    claims = list(rev.claims.all()) if claims is None else claims
    story = rev.story
    texts = {f: own_words(getattr(rev, f)) for f, _ in BODY}
    out: list[Finding] = []
    written = bool(rev.in_breve.strip())

    if written and not story.topics.all():
        out.append(Finding("mandato", "", "nessun tema: la storia non appartiene a nessun pilastro."))
    if written and not rev.reader_question.strip():
        out.append(Finding("mandato", "reader_question", "manca. A quale domanda risponde questa storia?"))

    if written and story.evidence_status in DECLARED:
        if not ATTRIBUTION_RE.search(f"{texts['title']} {texts['short_title']} {texts['dek']}"):
            out.append(
                Finding(
                    "fatti",
                    "title",
                    f"la storia è «{story.get_evidence_status_display()}», ma né il titolo né il sommario dicono "
                    "chi lo afferma.",
                    True,
                )
            )
    claimed = own_words(" ".join(c.text for c in claims)).lower()
    for field, text in texts.items():
        for m in PRIMACY_RE.finditer(text):
            if m.group(0).lower() not in claimed:
                out.append(
                    Finding(
                        "fatti",
                        field,
                        f"«{m.group(0)}» è un primato senza un'affermazione che lo sostenga. Controlla sulla fonte, "
                        "compresi i risultati recenti che cita.",
                        True,
                    )
                )
        for m in UNNAMED_RE.finditer(text):
            out.append(Finding("fatti", field, f"«{m.group(0)}»: di' chi, con la fonte.", True))

    for field in ["what_changed", "why_it_matters", "uncertain", "in_breve"]:
        longest = max((len(s.split()) for s in SENTENCE_RE.split(getattr(rev, field) or "")), default=0)
        if longest > SENTENCE_MAX:
            out.append(Finding("struttura", field, f"una frase di {longest} parole: dividila."))
    raw = rev.in_breve or ""
    for acronym in dict.fromkeys(ACRONYM_RE.findall(raw)):
        if acronym not in KNOWN_ACRONYMS and f"({acronym})" not in raw and f"{acronym} (" not in raw:
            out.append(Finding("struttura", "in_breve", f"la sigla «{acronym}» non è spiegata."))

    whole = " ".join(texts.values())
    words, dashes = len(whole.split()), whole.count("—") + whole.count(" – ")
    if dashes >= 3 and dashes * 1000 / max(words, 1) >= DASHES_PER_1000:
        out.append(
            Finding("automatico", "", f"{dashes} trattini lunghi in {words} parole: usa punti o virgole.")
        )
    for field, text in texts.items():
        out += voice_findings(text, field)

    if len(rev.title) > TITLE_MAX and not rev.short_title.strip():
        out.append(
            Finding(
                "ricerca", "short_title", f"manca, e il titolo ha {len(rev.title)} caratteri: sarà troncato."
            )
        )
    if written and not rev.dek.strip():
        out.append(Finding("ricerca", "dek", "manca: è la frase che chi cerca legge per prima."))
    order = [g for g, _ in GATES]
    return sorted(out, key=lambda f: order.index(f.gate))


def pillar_of(topic_slug: str) -> str:
    return next((name for name, topics in PILLARS.items() if topic_slug in topics), "")
