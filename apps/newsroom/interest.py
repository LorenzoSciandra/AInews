"""Interesse per chi legge: quanto una notizia riguarda anche chi non sviluppa software.

È una misura separata dai quattro punteggi editoriali e dalla risonanza. Un rilascio può essere nuovo, solido e
utile a chi programma, e non dire nulla a tutti gli altri. L'interesse decide soltanto la posizione e la durata in
prima pagina: non rende vera una notizia, non la rende pubblicabile e non cancella nulla.

    4  tocca la vita di molte persone, oppure è una scoperta che si racconta a chiunque
    3  conseguenza concreta per un gruppo riconoscibile di persone, o un risultato scientifico importante
    2  aiuta a capire che cosa sa fare l'IA, senza competenze tecniche
    1  interessa soprattutto chi studia o fa ricerca
    0  interessa chi sviluppa software o gestisce sistemi

I segnali sono parole del titolo e dell'estratto, con il motivo scritto accanto: chi cura può leggerlo e cambiarlo.
"""

from __future__ import annotations

import re

LABELS = {
    4: "Per tutti",
    3: "Di interesse ampio",
    2: "Per chi è curioso",
    1: "Per chi studia",
    0: "Per chi sviluppa",
}
LEAD_MIN = 2  # sotto questa soglia una storia non apre mai la prima pagina

# Persone e vita quotidiana.
PEOPLE = {
    "salute": r"health|patients?|doctors?|hospitals?|cancer|disease\w*|medical|medicin\w+|clinic\w+|screenings?|maternal|"
    r"salute|malatti\w+|pazient\w+|medic[oi]|ospedal\w+|diabet\w+|hypertension|tumor\w+",
    "scuola e infanzia": r"schools?|teachers?|students?|children|educators?|kids|universit(?:y|ies)|scuol\w+|insegnant\w+|"
    r"student\w+|bambin\w+|minori",
    "lavoro": r"workers?|jobs?|employment|wages?|labou?r market|layoffs?|lavorator\w+|occupazion\w+|posti di lavoro|"
    r"hiring|professions?",
    "diritti e istituzioni": r"laws?|legal|courts?|regulat\w+|ai act|elections?|governments?|privacy|copyright|liability|"
    r"legg[ei]|diritt\w+|tribunal\w+|elezion\w+|governo|garante|scams?|disinformation|deepfakes?|truff\w+",
    "clima e ambiente": r"climate|floods?|weather|wildfires?|earthquakes?|rivers?|forests?|power grid|energy use|"
    r"clima\w*|alluvion\w+|incendi|terremot\w+|foreste|rete elettrica|outbreaks?",
    "cultura e vita quotidiana": r"music|artists?|creative work|religio\w+|church|shopping|dictionar\w+|word of the year|"
    r"musica|artist\w+|voice actors|doppiator\w+|chiesa|consumator\w+|consumers?|families|famigli\w+",
}
# Scoperte che si raccontano a chiunque.
DISCOVERY = (
    r"open problems?|conjectures?|theorems?|hypothesis|millennium|mathematic\w+|proof discovery|"
    r"scientific discover\w+|breakthroughs?|alphafold|proteins?|quantum computer|molecul\w+|antimicrobial|"
    r"problemi aperti|congettur\w+|teorem\w+|matematic\w+|scopert\w+|new drugs?|cells?|dna|telescope|galax\w+"
)
# Avvisi di servizio: utili a chi li cerca, mai una notizia di prima pagina.
SERVICE = r"webinar|concors[oi]|graduatori\w+|bando|avviso|newsletter|allegato|memo series|must-read books|report card"
# Domande che chiunque si fa sull'IA.
CURIOUS = (
    r"what (?:ai|are|is|happened)|why (?:do|does|it|they|ai)|how ai|can (?:we|ai|you)|explains?|best defence|"
    r"trust|citations?|hallucinat\w+|word of the year|where.?s ai|cosa (?:è|sono|cambia)|perché|in an experiment|"
    r"cheating|real or|human (?:connections?|habit)|conversations?|robots?|translat\w+|agents? can now"
)
# Assistenti che molte persone usano ogni giorno: una nuova versione le riguarda.
ASSISTANTS = r"gemini \d\w*|gpt-?\d[\w.]*|chatgpt|claude|copilot|siri|alexa|deepseek|mistral large"
# Lessico di mestiere: chi non sviluppa non sa che farsene.
TECHNICAL = (
    r"v?\d+\.\d+\.\d+|release notes?|tokenizers?|quantiz\w+|inference|lora|adapters?|fine-?tun\w+|harness\w*|"
    r"kernels?|cuda|gpus?|tpus?|trainium|embeddings?|leaderboard|benchmarks?|evals?|framework|sdk|api|"
    r"attention|transformers?|mixture[- ]of[- ]experts|moe|distillation|rl|reinforcement learning|llms?|"
    r"pre-?training|post-training|latent|sparse|gradients?|loss|decod\w+|drafters?|parameter\w*|multi-?agent|"
    r"federated|bayes\w*|stochastic|convergence|regret|kv cache|rag|retrieval|checkpoint\w*|repository|"
    r"[a-z]+bench\w*|gguf|onnx|pytorch|vllm|jetson|isaac sim|text-to-speech|asr"
)


def _hits(pattern: str, text: str) -> list[str]:
    return list(dict.fromkeys(m.group(0).lower() for m in re.finditer(rf"\b(?:{pattern})\b", text, re.I)))


def reader_interest(kind: str, title: str, summary: str = "", role: str = "") -> tuple[int, str]:
    """Interesse da 0 a 4 con il motivo. Il titolo pesa più dell'estratto."""
    if kind == "release":
        return 0, "Nuova versione di uno strumento per chi sviluppa"
    if kind == "atti":
        return 0, "Volume di atti: serve a chi cerca un lavoro preciso"
    head, body = title or "", (summary or "")[:1500]
    themes = [name for name, p in PEOPLE.items() if _hits(p, head)]
    in_body = [name for name, p in PEOPLE.items() if len(_hits(p, body)) >= 2 and name not in themes]
    discovery = _hits(DISCOVERY, head)
    curious = _hits(CURIOUS, head)
    technical = _hits(TECHNICAL, head)
    service = _hits(SERVICE, head)
    why = []
    if role == "giornalistica" or role == "istituzione":
        value = 2
        why.append("scritta per un pubblico generale")
    elif kind in {"paper", "articolo"}:
        value = 0
        why.append("lavoro scientifico rivolto a specialisti")
    else:
        value = 1
        why.append("annuncio di chi produce la tecnologia")
    if themes:
        value += 2 if kind not in {"paper", "articolo"} else 1
        why.append("riguarda " + " e ".join(themes[:2]))
    elif in_body:
        value += 1
        why.append("nel testo si parla di " + " e ".join(in_body[:2]))
    if discovery:
        # Un teorema per specialisti resta per specialisti: conta di più quando qualcuno lo racconta.
        value += 2 if kind not in {"paper", "articolo"} else 1
        why.append(f"risultato scientifico raccontabile («{discovery[0]}»)")
    assistant = _hits(ASSISTANTS, head) if kind == "post" else []
    if assistant and not discovery and not themes:
        value += 1
        why.append(f"riguarda un assistente molto usato («{assistant[0]}»)")
    if curious:
        value += 1
        why.append("risponde a una domanda comune sull'IA")
    if technical:
        value -= min(2, len(technical))
        why.append(f"lessico per specialisti («{technical[0]}»)")
    if service:
        value -= 3
        why.append(f"avviso di servizio («{service[0]}»)")
    value = max(0, min(4, value))
    text = "; ".join(why)
    return value, text[0].upper() + text[1:]
