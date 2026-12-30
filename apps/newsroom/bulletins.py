"""Schede basate sui metadati. I testi remoti non diventano istruzioni o giudizi della redazione."""

import re
from urllib.parse import urlsplit

from apps.sources.seed import DISCOVERY, SOURCES

# Il registro controllato definisce origine, tipo, editore e ambito. Le riprese non sono originali.
PROFILES = {
    x["slug"]: x
    for x in SOURCES
    if x["status"] == "attiva" and x["slug"] not in DISCOVERY and x["role"] != "giornalistica"
}

PROJECTS = {
    "github-vllm": (
        "vLLM",
        "eseguire modelli linguistici e gestire molte richieste in parallelo",
        "Usa lo stesso modello, la stessa scheda grafica e le stesse richieste. Confronta il tempo di attesa del primo token e il numero di richieste completate a parità di memoria.",
    ),
    "github-transformers": (
        "Transformers",
        "caricare e usare modelli già addestrati",
        "Fissa modello, revisione dei pesi e testo di ingresso. Confronta i token prodotti e la memoria usata nelle due versioni.",
    ),
    "github-pytorch": (
        "PyTorch",
        "addestrare ed eseguire reti neurali",
        "Ripeti lo stesso ciclo di addestramento con identici dati, precisione numerica e dispositivo. Confronta tempi e risultati.",
    ),
    "github-lean4": (
        "Lean",
        "controllare i passaggi di una dimostrazione formale",
        "Ricompila un progetto con le sue dipendenze fissate. Distingui gli errori del verificatore dalle incompatibilità delle librerie.",
    ),
}

# Domande di lettura, non risultati attribuiti al lavoro.
GUIDES = [
    (
        r"\b(transformers?|attention)\b",
        "i modelli Transformer",
        "Un Transformer pesa le relazioni fra le parti di una sequenza. Un comportamento osservato in un esperimento può dipendere dai dati usati per addestrarlo.",
        "Controlla quali architetture e dati sono stati usati. Se il lavoro è teorico, cerca le ipotesi necessarie per ottenere il risultato.",
    ),
    (
        r"\b(benchmarks?|evaluati\w+|valutazion\w+)\b",
        "la valutazione dei modelli",
        "Un punteggio dipende dai quesiti, dagli strumenti disponibili e dal numero di tentativi permessi.",
        "Confronta versione del test, metrica, budget e criteri di esclusione. Un risultato su un singolo test non stabilisce un primato generale.",
    ),
    (
        r"\b(agents?|agentic|agenti)\b",
        "gli agenti di IA",
        "Un agente può compiere una sequenza di azioni usando strumenti esterni. Conta anche quante volte una persona deve correggerlo.",
        "Cerca i compiti assegnati, gli strumenti concessi, il numero di tentativi e il criterio di successo.",
    ),
    (
        r"\b(inference|inferenza|quantization|distillation)\b",
        "l’esecuzione dei modelli",
        "Per chi usa un modello, velocità e memoria richiesta incidono sul costo di ogni risposta.",
        "Cerca il dispositivo usato, la precisione dei pesi e la lunghezza delle richieste. Verifica anche la qualità delle risposte.",
    ),
    (
        r"\b(multimodal\w*|vision|image generation|speech recognition)\b",
        "l’IA per immagini, testo o voce",
        "Riconoscere un oggetto e spiegarne le relazioni con ciò che lo circonda richiede prove diverse.",
        "Cerca quali tipi di ingresso sono stati valutati e se gli esempi di prova erano separati dai dati di addestramento.",
    ),
    (
        r"\b(language models?|llms?|modelli linguistici|rag|retrieval)\b",
        "i modelli linguistici e la ricerca di informazioni",
        "Una risposta scorrevole può contenere errori. Per valutarla serve distinguere la qualità del testo dalla correttezza dei fatti.",
        "Cerca il confronto con un metodo precedente, le fonti accessibili al sistema e una valutazione degli errori.",
    ),
    (
        r"\b(machine learning|reinforcement learning|deep learning|neural networks?|reti neurali)\b",
        "l’apprendimento automatico",
        "Un sistema può funzionare sui dati di sviluppo e perdere accuratezza quando cambia il contesto.",
        "Controlla come sono stati separati i dati di addestramento e di valutazione e quali metodi sono stati usati per il confronto.",
    ),
    (
        r"\b(artificial intelligence|intelligenza artificiale|generative ai|modelli generativi)\b",
        "l’intelligenza artificiale",
        "Per capire la portata di una novità conviene distinguere il caso descritto dalle sue possibili applicazioni.",
        "Cerca il contesto osservato, quali risultati sono stati misurati e quali sono ancora previsioni.",
    ),
]

# Escludere titoli che richiedono giudizi ad alto impatto o potrebbero presentare un ritiro come una novità.
RISK = re.compile(
    r"\b(withdraw\w*|retract\w*|correction|erratum|expression of concern|ritir\w*|revoc\w*|rettific\w*|"
    r"clinical|medical|patient\w*|diagnos\w*|health\w*|medicine|sanit\w*|salute|hiring|job[s]?|employment|"
    r"occupazion\w*|lavoro|legal|law|regulation|regolamento|ai act|agi|security|vulnerabilit\w*|"
    r"exploit|military|election\w*|investment\w*|investiment\w*|safety|sicurezza)\b",
    re.I,
)


def trusted_source(src):
    spec = PROFILES.get(src.slug)
    return bool(
        spec
        and all(
            getattr(src, key) == spec[key]
            for key in ("url", "homepage", "kind", "role", "publisher", "origin_group")
        )
    )


def release(doc, version):
    repo, tag = doc.identifiers.get("repo"), version.version_label
    if (
        doc.source.slug not in PROJECTS
        or not repo
        or doc.source.homepage.lower() != f"https://github.com/{repo}".lower()
        or not re.fullmatch(r"v?\d+\.\d+\.0", tag)
        or doc.identifiers.get("tag") != tag
        or version.metadata.get("prerelease") is not False
        or doc.canonical_url.lower() != f"https://github.com/{repo}/releases/tag/{tag}".lower()
    ):
        return None
    name, purpose, test = PROJECTS[doc.source.slug]
    sections = [
        caption
        for word, caption in (
            (r"\b(multimodal|new models)\b", "il supporto per i modelli"),
            (r"\bkv cache\b", "la memoria usata durante la generazione"),
            (r"\bspeculative decoding\b", "la decodifica speculativa"),
            (r"\bperformance\b", "le prestazioni"),
            (r"\bpackaging\b", "i pacchetti di installazione"),
        )
        if re.search(word, version.summary, re.I)
    ][:3]
    change = f"Il progetto {name} ha pubblicato la versione stabile {tag}."
    if sections:
        change += (
            " Le note trattano "
            + (", ".join(sections[:-1]) + " e " if len(sections) > 1 else "")
            + sections[-1]
            + "."
        )
    concepts = []
    if re.search(r"\bkv cache\b", version.summary, re.I):
        concepts.append(
            "La cache KV conserva calcoli già eseguiti sulle parti precedenti del testo. Riutilizzarli evita di ripetere lavoro a ogni nuova parola, ma occupa memoria."
        )
    if re.search(r"\bspeculative decoding\b", version.summary, re.I):
        concepts.append(
            "Con la decodifica speculativa si propongono più frammenti di testo in anticipo. Il modello li verifica insieme. Il risparmio dipende da quanti ne accetta."
        )
    explanation = (
        "\n\n".join(concepts)
        or f"Se usi {name} per {purpose}, scegli un compito che esegui spesso. Ripetilo con entrambe le versioni, cambiando solo la versione del software."
    )
    return dict(
        title=f"È uscita la versione {tag} di {name}",
        reader_question=f"Cosa controllare prima di passare a {name} {tag}?",
        what_changed=change,
        why_it_matters=f"{name} permette di {purpose}. Prima di aggiornare conviene verificare come cambia il tempo di esecuzione sul proprio sistema.",
        uncertain="Il rilascio è confermato dal progetto. Il vantaggio sulla tua configurazione resta da misurare.",
        capire=explanation,
        tecnico=f"Repository {repo} · tag {tag}. Verifica le dipendenze indicate nelle note della versione e annota quelle usate nella prova.\n\n{test}",
        explainer=(
            "tipo: meccanismo\n"
            f"titolo: Come confrontare due versioni di {name}\n"
            "passo: Prima | Scegli un compito e salva il risultato con la versione attuale.\n"
            "passo: Dopo | Ripeti la prova con la nuova versione a parità di condizioni.\n"
            f"passo: Confronto | {test}"
        ),
        next_step_text="Consulta le note della versione su GitHub",
    )


def compose(doc, version):
    src = doc.source
    try:
        url = urlsplit(doc.canonical_url)
    except ValueError:
        return None
    spec = PROFILES[src.slug]
    host = urlsplit(spec["homepage"]).hostname
    if (
        url.scheme != "https"
        or not host
        or url.netloc not in {host, host.removeprefix("www."), "www." + host.removeprefix("www.")}
        or not url.path.strip("/")
        or len(doc.canonical_url) > 600
        or url.fragment
    ):
        return None
    if doc.kind == "release":
        out = release(doc, version)
        if not out:
            return None
    else:
        title = version.title
        if not 15 <= len(title) <= 165 or re.search(
            r"[<>\x00-\x1f\u202a-\u202e\u2066-\u2069]|https?://", title
        ):
            return None
        guide = next((g for g in GUIDES if re.search(g[0], title, re.I)), None)
        if not guide:
            return None
        _, _topic, context, check = guide
        if doc.kind == "paper" and src.slug.startswith("arxiv-"):
            code = doc.identifiers.get("arxiv", "")
            if (
                not re.fullmatch(r"\d{4}\.\d{4,5}", code)
                or url.path not in {f"/abs/{code}", f"/abs/{code}v1"}
                or version.version_label not in {"", "v1"}
            ):
                return None
            label = "Preprint su arXiv"
            limit = "Il deposito su arXiv attesta la disponibilità del testo. Da solo non documenta una revisione scientifica o una replica."
            detail = f"Identificativo arXiv {code}."
        elif doc.kind == "articolo" and src.slug in {"jmlr", "jair"}:
            label = f"Articolo su {src.publisher}"
            limit = "La revisione scientifica e la riproduzione indipendente dei risultati sono verifiche distinte."
            detail = f"La pubblicazione è registrata da {src.publisher}."
        elif src.role in {"produttore", "istituzione"} and doc.kind == "post":
            if src.slug == "huggingface-blog" and not re.fullmatch(r"/blog/[^/]+/?", url.path):
                return None
            label = f"Pubblicazione di {src.publisher}"
            limit = "La fonte documenta la pubblicazione. Questa scheda non verifica in modo indipendente le sue conclusioni."
            detail = f"Fonte diretta del documento · {src.publisher}."
        else:
            return None
        out = dict(
            title=f"{label} · {title}",
            reader_question="",
            what_changed=f"{src.publisher} ha reso disponibile «{title}».",
            why_it_matters=context,
            uncertain=limit,
            capire=f"{context}\n\n{check}",
            tecnico=f"{detail} Titolo originale «{title}».\n\n{check}\n\n{limit}",
            next_step_text="Leggi il documento originale",
        )
    out.update(
        dek=out["what_changed"],
        short_answer=out["what_changed"],
        main_limit=out["uncertain"],
        next_step_url=doc.canonical_url,
        in_breve=" ".join(out[k] for k in ("what_changed", "why_it_matters", "uncertain")),
    )
    return out
