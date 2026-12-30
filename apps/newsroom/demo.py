"""Archivio dimostrativo separato (sezione 7, «Prova editoriale»).

- Una storia storica reale (AlphaProof, IMO 2024) con date reali e fonti verificate il 26/12/2026.
- Esempi sintetici di test, dichiarati come tali ovunque compaiano.
La produzione parte senza questi contenuti: si caricano con `manage.py load_demo` e si tolgono con `purge_demo`.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from django.contrib.auth import get_user_model
from django.db import transaction

from apps.library.models import Resource
from apps.sources.models import Document, DocumentVersion, Source
from apps.sources.normalize import content_hash, loose_hash

from .models import (
    Claim,
    Entity,
    Evidence,
    Milestone,
    Revision,
    Story,
    StoryDocument,
    StoryKey,
    Topic,
    UpdateSignal,
)
from .services import publish_revision, start_draft

DEMO_PREFIX = "demo:"
DEMO_ENTITIES = ["alphaproof", "alphageometry-2", "olimpiadi-internazionali-di-matematica"]


def _user():
    User = get_user_model()
    user, created = User.objects.get_or_create(
        username="archivio-dimostrativo",
        defaults={"is_active": False, "first_name": "Archivio", "last_name": "dimostrativo"},
    )
    if created:
        user.set_unusable_password()
        user.save()
    return user


def _doc(
    key: str,
    title: str,
    url: str,
    published: date | None,
    kind: str,
    note: str,
    versions: list[tuple[str, str]] | None = None,
):
    source = Source.objects.get(slug="manuale")
    doc, _ = Document.objects.get_or_create(
        source=source,
        external_id=DEMO_PREFIX + key,
        defaults={
            "title": title,
            "canonical_url": url,
            "kind": kind,
            "language": "it" if not url else "en",
            "published_at": datetime(published.year, published.month, published.day, 12, tzinfo=UTC)
            if published
            else None,
            "triage": Document.Triage.CANDIDATE,
            "triage_reason": "Archivio dimostrativo",
        },
    )
    out = []
    for number, (label, summary) in enumerate(versions or [("", note)], start=1):
        v, _ = DocumentVersion.objects.get_or_create(
            document=doc,
            number=number,
            defaults={
                "version_label": label,
                "title": title,
                "summary": summary,
                "content_hash": content_hash(title, summary, label),
                "loose_hash": loose_hash(title, summary),
                "published_at": doc.published_at,
                "metadata": {"inserimento": "archivio dimostrativo"},
            },
        )
        out.append(v)
    doc.current_version = out[-1]
    doc.save(update_fields=["current_version"])
    return doc, out


def _story(
    slug: str,
    collection: str,
    title: str,
    *,
    topics: list[str],
    fmt: str,
    evidence: str,
    scores: tuple,
    whys: tuple,
    event_date: date,
    sector: str = "",
    geo: str = "globale",
    entities: list[str] | None = None,
    has_code=False,
):
    story = Story.objects.create(
        slug=slug,
        collection=collection,
        working_title=title,
        format=fmt,
        evidence_status=evidence,
        sector=sector,
        geo=geo,
        event_date=event_date,
        novelty=scores[0],
        solidity=scores[1],
        impact=scores[2],
        utility=scores[3],
        novelty_why=whys[0],
        solidity_why=whys[1],
        impact_why=whys[2],
        utility_why=whys[3],
        score_auto=False,
        origin_group="Redazione" if collection == "sintetico" else "Google",
        has_code=has_code,
        queue_reason="Archivio dimostrativo",
    )
    story.topics.set(Topic.objects.filter(slug__in=topics))
    if entities:
        story.entities.set(Entity.objects.filter(slug__in=entities))
    return story


def _revision(story: Story, number: int, kind: str, user, **fields) -> Revision:
    return Revision.objects.create(
        story=story, number=number, kind=kind, author=user, generated_by="redazione", **fields
    )


def _claim(rev, order, text, kind, version, locator, role="primaria", value="", unit="", protocol=""):
    c = Claim.objects.create(
        revision=rev, order=order, text=text, kind=kind, value=value, unit=unit, protocol=protocol
    )
    Evidence.objects.create(claim=c, document_version=version, locator=locator, role=role)
    return c


def _link(story, doc, role="originale"):
    StoryDocument.objects.get_or_create(document=doc, defaults={"story": story, "role": role})
    StoryKey.objects.get_or_create(key=f"demo:{doc.external_id}", defaults={"story": story})


def _next_revision(story: Story, user, kind: str, **changes) -> Revision:
    rev = start_draft(story, user, kind=kind)
    for k, v in changes.items():
        setattr(rev, k, v)
    rev.save()
    return rev


# --- 1. Archivio storico: AlphaProof e IMO 2024 --------------------------------------------------

AP_BREVE = (
    "Google DeepMind ha presentato due sistemi che insieme hanno risolto quattro problemi su sei delle Olimpiadi "
    "internazionali di matematica 2024. Il punteggio corrispondeva a un argento. Persone hanno tradotto i problemi in un "
    "linguaggio preciso per i programmi, che per alcune soluzioni hanno impiegato fino a tre giorni. Gli studenti avevano "
    "in tutto nove ore. Il risultato mostra un progresso, ma il confronto con una gara umana ha dei limiti."
)
AP_CAPIRE = (
    "Immagina di dover risolvere due compiti. Prima devi trasformare la domanda in una serie di regole senza ambiguità. "
    "Poi devi trovare una sequenza di passaggi che porti alla risposta. Nel test il primo lavoro è stato fatto da persone.\n\n"
    "Per il secondo, AlphaProof ha cercato dimostrazioni controllabili con Lean, un programma che verifica i passaggi "
    "formali: se Lean accetta una dimostrazione, ogni passo è giustificato. AlphaGeometry 2 si è occupato della geometria.\n\n"
    "Resta da controllare anche che la traduzione dica davvero ciò che chiedeva il testo: una formalizzazione sbagliata "
    "può rendere un problema più facile senza che nessuno se ne accorga. E il confronto con gli studenti è imperfetto: "
    "tempi, aiuti e regole erano diversi."
)
AP_TECNICO = (
    "Alle IMO 2024 il punteggio combinato riportato è 28/42, sette punti per ciascuno dei quattro problemi risolti; la soglia dell'oro "
    "era 29. Le soluzioni sono state valutate secondo le regole IMO da Timothy Gowers e Joseph Myers, su richiesta di "
    "DeepMind: non è un risultato ufficiale della gara.\n\n"
    "Attribuzione: ad AlphaProof due problemi di algebra e uno di teoria dei numeri; ad AlphaGeometry 2 il problema 4, di "
    "geometria, risolto in 19 secondi dopo aver ricevuto la formalizzazione. I due problemi di combinatoria sono rimasti "
    "irrisolti. Il resoconto non indica il numero di gara dei problemi di AlphaProof.\n\n"
    "Per AlphaProof vanno distinti la ricerca sull'albero delle prove, il controllo dei termini in Lean e l'apprendimento "
    "per rinforzo su varianti dei problemi eseguito durante la gara. Il protocollo sperimentale (formalizzazione manuale, "
    "fino a tre giorni di calcolo) va confrontato separatamente da quello della gara (due sessioni da 4,5 ore, senza aiuti)."
)


AP_EXPLAINER = """tipo: benchmark
titolo: Quanto mancava all'oro?
misura: punti su 42 alle Olimpiadi internazionali di matematica 2024
scala: 0-42
valore: AlphaProof e AlphaGeometry 2 | 28 | problemi tradotti a mano, fino a 3 giorni
soglia: Oro | 29
nota: Gli studenti avevano due sessioni da 4,5 ore e nessuna traduzione: il punteggio è vicino all'oro, ma il protocollo non è quello della gara."""

PASSK_EXPLAINER = """tipo: benchmark
titolo: Nove punti di scarto bastano?
misura: risposte corrette su 100 domande (dati inventati)
scala: 0-100
problemi: 100
valore: Modello A | 72 | 1 tentativo
valore: Modello B | 81 | 5 tentativi"""

DEMO_EXPLAINERS = {
    "alphaproof-imo-2024-argento": AP_EXPLAINER,
    "esempio-sintetico-modello-davvero-migliore": PASSK_EXPLAINER,
}


def add_demo_explainers() -> list[Story]:
    """Aggiunge le spiegazioni visive a un archivio dimostrativo caricato prima che esistessero (modifica minore)."""
    user = _user()
    done = []
    for slug, text in DEMO_EXPLAINERS.items():
        story = Story.objects.filter(slug=slug).first()
        rev = story.published_revision if story else None
        if rev is None or rev.explainer.strip() or story.revisions.filter(state="bozza").exists():
            continue
        draft = _next_revision(
            story, user, "minore", explainer=text, change_summary="Aggiunta la spiegazione visiva."
        )
        publish_revision(draft, user, sensitive_ack=True)
        done.append(story)
    return done


def load_alphaproof(user) -> Story:
    d1, (v1,) = _doc(
        "deepmind-imo-2024",
        "AI achieves silver-medal standard solving International Mathematical Olympiad problems",
        "https://deepmind.google/blog/ai-solves-imo-problems-at-silver-medal-level/",
        date(2024, 7, 25),
        "post",
        "Resoconto di Google DeepMind (25 luglio 2024): punteggio 28 su 42, ripartizione per area, formalizzazione manuale, "
        "tempi da pochi minuti a tre giorni, valutazione di T. Gowers e J. Myers. Nota del 12 novembre 2025 sulla pubblicazione "
        "del metodo su Nature. Verificato dalla redazione il 26/12/2026.",
    )
    d2, (v2,) = _doc(
        "nature-alphaproof-2025",
        "Metodo di AlphaProof pubblicato su Nature (articolo s41586-025-09833-y)",
        "https://www.nature.com/articles/s41586-025-09833-y",
        date(2025, 11, 12),
        "paper",
        "Pubblicazione del metodo di AlphaProof su Nature. Data riportata dalla nota del 12 novembre 2025 sul blog di DeepMind; "
        "la pagina di Nature non era raggiungibile durante la verifica del 26/12/2026 (HTTP 503).",
    )
    for slug, name, kind, desc, url, syn in [
        (
            "alphaproof",
            "AlphaProof",
            "modello",
            "Sistema di Google DeepMind che cerca dimostrazioni formali verificabili in Lean, addestrato con apprendimento per rinforzo.",
            "",
            "Alpha Proof",
        ),
        (
            "alphageometry-2",
            "AlphaGeometry 2",
            "modello",
            "Sistema di Google DeepMind specializzato in problemi di geometria olimpica.",
            "",
            "AlphaGeometry",
        ),
        (
            "olimpiadi-internazionali-di-matematica",
            "Olimpiadi internazionali di matematica (IMO)",
            "evento",
            "La principale gara di matematica per studenti delle superiori: sei problemi in due giornate.",
            "https://www.imo-official.org/",
            "IMO\nInternational Mathematical Olympiad",
        ),
    ]:
        e, _ = Entity.objects.get_or_create(
            slug=slug, defaults={"name": name, "kind": kind, "description": desc, "url": url, "synonyms": syn}
        )
        e.topics.set(Topic.objects.filter(slug="matematica"))
    story = _story(
        "alphaproof-imo-2024-argento",
        "storico",
        "Google DeepMind: due sistemi hanno risolto quattro dei sei problemi delle Olimpiadi di matematica 2024",
        topics=["matematica", "ricerca"],
        fmt="annuncio",
        evidence="dichiarazione",
        scores=(3, 3, 3, 3),
        whys=(
            "Primo risultato di livello argento alle IMO per sistemi automatici",
            "Resoconto del produttore con valutatori esterni noti; nessuna replica indipendente",
            "Cambia la discussione sul ragionamento matematico automatico",
            "Metodo descritto; risorse Lean per studiarlo",
        ),
        event_date=date(2024, 7, 25),
        entities=DEMO_ENTITIES,
    )
    _link(story, d1)
    _link(story, d2, "conferma")
    rev = _revision(
        story,
        1,
        "iniziale",
        user,
        announce=False,
        event_date=date(2024, 7, 25),
        chart_key="alphaproof-imo2024",
        explainer=AP_EXPLAINER,
        title="Google DeepMind: due sistemi hanno risolto quattro dei sei problemi delle Olimpiadi di matematica 2024",
        dek="Punteggio da argento dichiarato dal produttore, con problemi tradotti a mano e giorni di calcolo.",
        what_changed="Google DeepMind dichiara che i suoi due sistemi hanno raggiunto il livello di una medaglia d'argento sui problemi delle Olimpiadi internazionali di matematica.",
        why_it_matters="Le dimostrazioni di AlphaProof sono controllate da Lean, quindi verificabili passo per passo: un tipo di ragionamento che finora i sistemi automatici faticavano a produrre.",
        uncertain="La traduzione formale è stata fatta da persone e i tempi superavano di molto quelli della gara: non è un confronto alla pari con gli studenti.",
        in_breve=AP_BREVE,
        capire=AP_CAPIRE,
        tecnico=AP_TECNICO.split("\n\nPer AlphaProof")[0]
        + "\n\nPer AlphaProof vanno distinti la ricerca sull'albero delle prove, il controllo dei termini in Lean e l'apprendimento per rinforzo su varianti dei problemi eseguito durante la gara. Il protocollo sperimentale (formalizzazione manuale, fino a tre giorni di calcolo) va confrontato separatamente da quello della gara (due sessioni da 4,5 ore, senza aiuti).",
        next_step_text="Prova a leggere e scrivere dimostrazioni in Lean con Mathematics in Lean",
        next_step_url="https://leanprover-community.github.io/mathematics_in_lean/",
    )
    _claim(
        rev,
        1,
        "Il punteggio combinato riportato è di 28 punti su 42, nella fascia alta dell'argento; la soglia dell'oro era 29.",
        "dichiarazione",
        v1,
        "paragrafo sul punteggio",
        value="28",
        unit="punti su 42",
        protocol="Valutazione secondo le regole IMO di T. Gowers e J. Myers, su richiesta di DeepMind",
    )
    _claim(
        rev,
        2,
        "AlphaProof ha risolto due problemi di algebra e uno di teoria dei numeri; AlphaGeometry 2 il problema 4, di geometria; i due di combinatoria sono rimasti irrisolti.",
        "dichiarazione",
        v1,
        "paragrafo sui risultati per area",
    )
    _claim(
        rev,
        3,
        "I problemi sono stati tradotti manualmente in linguaggio matematico formale prima di essere dati ai sistemi.",
        "dichiarazione",
        v1,
        "descrizione del procedimento",
    )
    _claim(
        rev,
        4,
        "Un problema è stato risolto in pochi minuti, gli altri hanno richiesto fino a tre giorni; i concorrenti hanno due sessioni da 4,5 ore.",
        "dichiarazione",
        v1,
        "paragrafo sui tempi",
        value="3",
        unit="giorni al massimo",
    )
    publish_revision(rev, user, sensitive_ack=True)

    rev2 = _next_revision(
        story,
        user,
        "sostanziale",
        event_date=date(2025, 11, 12),
        change_summary="Aggiunta la pubblicazione del metodo di AlphaProof su Nature (12 novembre 2025): più dettagli, ma dallo stesso gruppo, quindi non è una replica indipendente.",
        tecnico=AP_TECNICO
        + "\n\nLa pubblicazione del metodo su Nature, il 12 novembre 2025, aggiunge dettagli al risultato del 2024. Si tratta dello stesso gruppo di ricerca, quindi la pubblicazione da sola non costituisce una replica indipendente.",
        uncertain="La traduzione formale è stata fatta da persone e i tempi superavano di molto quelli della gara. Il metodo è ora pubblicato, ma manca una replica indipendente.",
    )
    _claim(
        rev2,
        5,
        "Il 12 novembre 2025 il metodo di AlphaProof è stato pubblicato su Nature dallo stesso gruppo di ricerca.",
        "fatto",
        v2,
        "nota di aggiornamento del blog e pagina dell'articolo",
        role="conferma",
    )
    publish_revision(rev2, user, sensitive_ack=True)
    ap = Entity.objects.get(slug="alphaproof")
    Milestone.objects.get_or_create(
        entity=ap,
        title="Punteggio da argento alle IMO 2024 (28 su 42), annunciato da Google DeepMind",
        defaults={
            "kind": "risultato",
            "status": "realizzata",
            "happened_on": date(2024, 7, 25),
            "source_url": d1.canonical_url,
            "source_label": "Google DeepMind, 25 luglio 2024",
            "story": story,
        },
    )
    Milestone.objects.get_or_create(
        entity=ap,
        title="Metodo pubblicato su Nature",
        defaults={
            "kind": "risultato",
            "status": "realizzata",
            "happened_on": date(2025, 11, 12),
            "source_url": d2.canonical_url,
            "source_label": "Nature, 12 novembre 2025",
            "story": story,
        },
    )
    Milestone.objects.get_or_create(
        entity=ap,
        title="Replica indipendente del risultato",
        defaults={
            "kind": "scadenza",
            "status": "attesa",
            "recheck_on": date(2027, 3, 1),
            "notes": "Nessuna data annunciata: la redazione ricontrolla periodicamente.",
        },
    )
    story.resources.set(Resource.objects.filter(slug__in=["mathematics-in-lean", "natural-number-game"]))
    return story


# --- 2. Esempi sintetici ------------------------------------------------------------------------------

SYN = "Esempio sintetico: "


def load_passk(user) -> Story:
    d, (v,) = _doc(
        "sintetico-passk",
        "Scheda sintetica: protocollo di valutazione dei modelli A e B",
        "",
        date(2026, 12, 26),
        "studio",
        "Dati inventati per collaudare il sito: modello A 72/100 con un tentativo, modello B 81/100 con cinque tentativi.",
    )
    story = _story(
        "esempio-sintetico-modello-davvero-migliore",
        "sintetico",
        SYN + "il modello nuovo è davvero migliore?",
        topics=["benchmark", "modelli-agenti"],
        fmt="benchmark",
        evidence="dichiarazione",
        scores=(3, 2, 2, 4),
        whys=(
            "Nuovo confronto fra due modelli (inventati)",
            "Solo dati del produttore, protocolli diversi",
            "Utile per chi sceglie un modello",
            "Insegna a leggere un protocollo",
        ),
        event_date=date(2026, 12, 26),
        sector="ricerca",
    )
    _link(story, d)
    rev = _revision(
        story,
        1,
        "iniziale",
        user,
        chart_key="passk-confronto",
        explainer=PASSK_EXPLAINER,
        event_date=date(2026, 12, 26),
        title=SYN + "il modello B batte il modello A? Dipende da quanti tentativi conti",
        dek="Nove punti di scarto che vengono da due protocolli diversi, non da un miglioramento dimostrato.",
        what_changed="Il produttore del modello B dichiara 81 risposte corrette su 100 contro le 72 del modello A.",
        why_it_matters="Chi deve scegliere un modello rischia di confondere un protocollo più generoso con un modello migliore.",
        uncertain="Manca il risultato del modello B con un solo tentativo: senza, il confronto non è alla pari.",
        in_breve="In questo esempio inventato il modello A risponde bene a 72 domande su 100 con un solo tentativo. Il modello B arriva a 81 su 100, ma ha avuto cinque tentativi per domanda e conta come successo anche una sola risposta giusta. Il secondo sistema ha avuto più occasioni: i nove punti di scarto non dimostrano che sia migliore.",
        capire="Pensa a un esame in cui uno studente consegna una risposta sola e un altro può consegnarne cinque, con il voto pieno se almeno una è giusta. Il secondo prenderà quasi sempre un voto più alto, anche se sa le stesse cose.\n\nI test dei modelli funzionano allo stesso modo. Prima di confrontare due numeri bisogna controllare che siano stati ottenuti con le stesse regole: stesse domande, stesso numero di tentativi, stesso modo di contare i successi.",
        tecnico="Condizione A: pass@1 = 72/100 (un campione per domanda). Condizione B: pass@5 = 81/100 (successo se almeno uno dei cinque campioni supera il controllo). Le due metriche non sono confrontabili: pass@k cresce con k a parità di modello.\n\nDato mancante: pass@1 del modello B, oppure pass@5 del modello A, sullo stesso insieme di 100 domande e con gli stessi parametri di campionamento (temperatura, lunghezza massima). Servirebbe anche l'incertezza: con 100 domande uno scarto di 9 punti ha un intervallo di confidenza ampio. L'azione utile è aprire il protocollo prima di citare il numero.",
        next_step_text="Impara a leggere il protocollo di un test nel percorso «Modelli linguistici dal codice»",
        next_step_url="",
    )
    _claim(
        rev,
        1,
        "Il modello A risponde correttamente a 72 domande su 100 con un tentativo per domanda (pass@1).",
        "dichiarazione",
        v,
        "tabella dei risultati (sintetica)",
        value="72",
        unit="su 100",
        protocol="1 tentativo per domanda",
    )
    _claim(
        rev,
        2,
        "Il modello B risponde correttamente a 81 domande su 100 con cinque tentativi per domanda (pass@5).",
        "dichiarazione",
        v,
        "tabella dei risultati (sintetica)",
        value="81",
        unit="su 100",
        protocol="5 tentativi, successo se almeno uno è corretto",
    )
    _claim(
        rev,
        3,
        "I nove punti di scarto non sono un miglioramento dimostrato, perché i protocolli sono diversi.",
        "interpretazione",
        v,
        "confronto della redazione",
        value="9",
        unit="punti",
    )
    publish_revision(rev, user)
    return story


def load_work(user) -> Story:
    d, (v,) = _doc(
        "sintetico-assistenza",
        "Studio sintetico sulle attività dell'assistenza clienti",
        "",
        date(2026, 12, 20),
        "studio",
        "Studio inventato per i test: distingue classificare richieste, preparare risposte e risolvere reclami complessi.",
    )
    story = _story(
        "esempio-sintetico-assistenza-clienti",
        "sintetico",
        SYN + "che cosa cambia nell'assistenza clienti",
        topics=["lavoro-societa", "applicazioni"],
        fmt="studio",
        evidence="stima",
        scores=(2, 2, 3, 4),
        whys=(
            "Nuovo studio (inventato) su un settore",
            "Stime, non effetti osservati",
            "Riguarda molte persone",
            "Propone un esercizio concreto",
        ),
        event_date=date(2026, 12, 20),
        sector="servizi",
        geo="it",
    )
    _link(story, d)
    story.resources.set(
        Resource.objects.filter(
            slug__in=[
                "elements-of-ai-italiano",
                "mitchell-guida-esseri-umani-pensanti",
                "ilo-indice-esposizione",
            ]
        )
    )
    rev = _revision(
        story,
        1,
        "iniziale",
        user,
        event_date=date(2026, 12, 20),
        title=SYN + "nell'assistenza clienti cambiano alcune attività, non tutte allo stesso modo",
        dek="Classificare le richieste è l'attività più esposta; risolvere un reclamo complesso molto meno.",
        what_changed="Uno studio (inventato per i test) separa tre attività dell'assistenza clienti e stima quanto ciascuna sia esposta all'IA generativa.",
        why_it_matters="Chi lavora nel settore può capire quali parti del proprio lavoro cambiano e quali competenze diventano più utili.",
        uncertain="Sono stime di esposizione, non effetti osservati: non dicono quanti posti di lavoro si perderanno né che cosa accadrà a una persona.",
        in_breve="Uno studio inventato per i nostri test divide il lavoro dell'assistenza clienti in tre attività: classificare le richieste, preparare le risposte e risolvere i reclami complessi. La prima è la più esposta agli strumenti automatici, l'ultima la meno. Attenzione: «esposta» non vuol dire «sostituita». È una stima, non una misura di posti persi.",
        capire="Esposizione vuol dire che uno strumento automatico può svolgere una parte dei compiti. Non vuol dire che il lavoro sparisca: spesso cambia, e serve qualcuno che controlli.\n\nUn esercizio di venti minuti: scrivi cinque richieste tipiche (inventate, senza dati veri di clienti). Per ciascuna annota quali informazioni controlleresti in una risposta preparata da un sistema automatico e in quale caso passeresti la decisione a una persona. È un esercizio di verifica, senza previsioni sul destino del singolo impiego.",
        tecnico="Lo studio sintetico classifica le attività con una scala di esposizione a tre livelli (alta, media, bassa): classificazione delle richieste alta, preparazione delle bozze di risposta media, gestione dei reclami complessi bassa. Metodo: stima basata sulla descrizione delle mansioni, non su osservazioni sul campo.\n\nLimiti: nessun dato su produttività, salari o occupazione; nessun gruppo di controllo. Per un metodo reale e documentato vedi l'indice di esposizione dell'ILO, che distingue esposizione potenziale, automazione effettiva e perdita osservata di posti.",
        next_step_text="Inizia il corso gratuito Elements of AI in italiano",
        next_step_url="https://www.elementsofai.it/",
    )
    _claim(
        rev,
        1,
        "La classificazione delle richieste è l'attività più esposta agli strumenti automatici.",
        "stima",
        v,
        "tabella delle attività (sintetica)",
        protocol="Stima dalla descrizione delle mansioni",
    )
    _claim(
        rev,
        2,
        "La gestione dei reclami complessi è l'attività meno esposta.",
        "stima",
        v,
        "tabella delle attività (sintetica)",
    )
    _claim(
        rev,
        3,
        "Lo studio non misura posti di lavoro persi né effetti osservati.",
        "fatto",
        v,
        "sezione sui limiti (sintetica)",
    )
    publish_revision(rev, user, sensitive_ack=True)
    return story


def load_versions(user) -> Story:
    d, (va, vb) = _doc(
        "sintetico-preprint",
        "Preprint sintetico: un metodo di addestramento che migliora il ragionamento",
        "",
        date(2026, 12, 10),
        "paper",
        "",
        versions=[
            (
                "v1",
                "Versione 1 (inventata): il metodo migliora l'accuratezza di 12 punti sul test di ragionamento.",
            ),
            (
                "v2",
                "Versione 2 (inventata): dopo aver tolto dal test domande presenti nei dati di addestramento, il miglioramento è di 4 punti.",
            ),
        ],
    )
    story = _story(
        "esempio-sintetico-preprint-versione-2",
        "sintetico",
        SYN + "la versione 2 di un preprint ridimensiona il risultato",
        topics=["ricerca", "benchmark"],
        fmt="paper",
        evidence="preprint",
        scores=(3, 2, 2, 3),
        whys=(
            "Nuovo preprint (inventato)",
            "Preprint non revisionato",
            "Interessa chi lavora sul ragionamento",
            "Codice e dati dichiarati disponibili",
        ),
        event_date=date(2026, 12, 10),
        sector="ricerca",
        has_code=True,
    )
    _link(story, d)
    rev = _revision(
        story,
        1,
        "iniziale",
        user,
        event_date=date(2026, 12, 10),
        title=SYN + "un preprint dichiara 12 punti in più nel ragionamento",
        what_changed="Un preprint (inventato) presenta un metodo di addestramento che migliora l'accuratezza di 12 punti su un test di ragionamento.",
        why_it_matters="Se confermato, sarebbe un guadagno ampio con un metodo semplice da riprodurre.",
        uncertain="È un preprint non revisionato e non è stata controllata la contaminazione fra dati di addestramento e test.",
        in_breve="Un preprint inventato per i nostri test dichiara che un nuovo metodo di addestramento migliora di 12 punti l'accuratezza su un test di ragionamento. È un lavoro non ancora revisionato e gli autori non dicono se alcune domande del test erano già nei dati usati per addestrare il modello. Prima di fidarsi conviene aspettare una verifica.",
        capire="Un test misura bene solo se il modello non ha già visto le domande. Se alcune erano nei dati di addestramento, il punteggio sale per memoria, non per capacità.\n\nPer questo un risultato nuovo va letto con cautela finché qualcuno non controlla la contaminazione.",
        tecnico="Versione v1 del preprint: +12 punti di accuratezza rispetto alla baseline sullo stesso test, stesso numero di tentativi. Non è riportata un'analisi di contaminazione fra dati di addestramento e insieme di test.",
        next_step_text="Leggi come si controlla la contaminazione nel percorso «Modelli linguistici dal codice»",
    )
    _claim(
        rev,
        1,
        "Nella versione 1 gli autori dichiarano un miglioramento di 12 punti di accuratezza.",
        "dichiarazione",
        va,
        "abstract, v1",
        value="12",
        unit="punti",
    )
    publish_revision(rev, user)
    UpdateSignal.objects.get_or_create(
        story=story,
        document_version=vb,
        kind="nuova_versione",
        defaults={"detail": "Nuova versione rilevata: v2 (prima: v1)"},
    )
    rev2 = _next_revision(
        story,
        user,
        "sostanziale",
        title=SYN + "la versione 2 del preprint ridimensiona il guadagno da 12 a 4 punti",
        change_summary="La versione 2 del preprint riduce il miglioramento dichiarato da 12 a 4 punti dopo aver tolto le domande contaminate.",
        what_changed="Nella versione 2 gli autori tolgono dal test le domande già presenti nei dati di addestramento: il miglioramento scende da 12 a 4 punti.",
        uncertain="Anche 4 punti vanno confermati da una replica indipendente; restano da pubblicare gli intervalli di confidenza.",
        in_breve="Un preprint inventato per i nostri test aveva dichiarato un miglioramento di 12 punti nel ragionamento. Nella versione 2 gli autori hanno tolto dal test le domande che il modello aveva già visto durante l'addestramento: il guadagno scende a 4 punti. È un ridimensionamento importante e mostra perché le prime versioni vanno lette con cautela.",
        tecnico="v1: +12 punti di accuratezza rispetto alla baseline. v2: +4 punti dopo la rimozione delle domande contaminate (sovrapposizione fra dati di addestramento e test). Stesso numero di tentativi in entrambe le versioni. Mancano intervalli di confidenza e una replica indipendente.",
    )
    for c in rev2.claims.all():
        c.delete()
    _claim(
        rev2,
        1,
        "Nella versione 1 gli autori dichiaravano un miglioramento di 12 punti.",
        "dichiarazione",
        va,
        "abstract, v1",
        value="12",
        unit="punti",
    )
    _claim(
        rev2,
        2,
        "Nella versione 2, tolte le domande contaminate, il miglioramento dichiarato è di 4 punti.",
        "dichiarazione",
        vb,
        "abstract e tabella 2, v2",
        value="4",
        unit="punti",
    )
    publish_revision(rev2, user)
    return story


def load_correction(user) -> Story:
    d, (v,) = _doc(
        "sintetico-norma",
        "Regolamento sintetico sull'uso dei sistemi automatici negli uffici pubblici",
        "",
        date(2026, 12, 15),
        "atto",
        "Atto inventato per i test: adottato il 15 dicembre 2026, entra in vigore il 1° aprile 2027.",
    )
    story = _story(
        "esempio-sintetico-rettifica-data",
        "sintetico",
        SYN + "quando entra in vigore il regolamento",
        topics=["politica"],
        fmt="norma",
        evidence="atto_ufficiale",
        scores=(3, 3, 3, 2),
        whys=(
            "Nuovo atto (inventato)",
            "Testo dell'atto",
            "Riguarda gli uffici pubblici",
            "Date utili a chi lavora nella PA",
        ),
        event_date=date(2026, 12, 15),
        sector="pa",
        geo="it",
    )
    _link(story, d)
    common = dict(
        what_changed="È stato adottato un regolamento (inventato) sull'uso dei sistemi automatici negli uffici pubblici.",
        why_it_matters="Gli uffici dovranno documentare quando una decisione è preparata da un sistema automatico.",
        uncertain="Non sono ancora note le linee guida applicative.",
        capire="Un atto ha più date: quando viene adottato, quando entra in vigore e quando le regole si applicano davvero. Confonderle porta a errori di pianificazione.",
        tecnico="Adozione: 15 dicembre 2026. Entrata in vigore: 1 aprile 2027. Applicazione: da definire con linee guida successive.",
    )
    rev = _revision(
        story,
        1,
        "iniziale",
        user,
        event_date=date(2026, 12, 15),
        title=SYN + "nuovo regolamento sui sistemi automatici negli uffici pubblici",
        in_breve="Un regolamento inventato per i nostri test stabilisce che gli uffici pubblici dovranno documentare quando una decisione è preparata da un sistema automatico. È stato adottato il 15 dicembre ed entra in vigore il 1 marzo. Non sono ancora note le linee guida che diranno come applicarlo in pratica.",
        **{
            **common,
            "tecnico": "Adozione: 15 dicembre 2026. Entrata in vigore: 1 marzo 2027. Applicazione: da definire con linee guida successive.",
        },
    )
    _claim(
        rev,
        1,
        "Il regolamento è stato adottato il 15 dicembre 2026.",
        "fatto",
        v,
        "articolo 1 (sintetico)",
        value="15",
        unit="dicembre 2026",
    )
    _claim(
        rev,
        2,
        "Il regolamento entra in vigore il 1 marzo 2027.",
        "fatto",
        v,
        "articolo 9 (sintetico)",
        value="1",
        unit="marzo 2027",
    )
    publish_revision(rev, user, sensitive_ack=True)
    rev2 = _next_revision(
        story,
        user,
        "rettifica",
        correction_note="Avevamo scritto che il regolamento entra in vigore il 1 marzo 2027: la data corretta è il 1 aprile 2027. Avevamo letto la data di una bozza precedente.",
        change_summary="Corretta la data di entrata in vigore: 1 aprile 2027, non 1 marzo. La conclusione non cambia.",
        in_breve="Un regolamento inventato per i nostri test stabilisce che gli uffici pubblici dovranno documentare quando una decisione è preparata da un sistema automatico. È stato adottato il 15 dicembre ed entra in vigore il 1 aprile. Non sono ancora note le linee guida che diranno come applicarlo in pratica.",
        tecnico=common["tecnico"],
    )
    for c in rev2.claims.filter(order=2):
        c.delete()
    _claim(
        rev2,
        2,
        "Il regolamento entra in vigore il 1 aprile 2027.",
        "fatto",
        v,
        "articolo 9 (sintetico)",
        value="1",
        unit="aprile 2027",
    )
    publish_revision(rev2, user, sensitive_ack=True)
    return story


def load_uncertain(user) -> tuple[Story, Story]:
    d, (v,) = _doc(
        "sintetico-agente",
        "Annuncio sintetico: un laboratorio presenta un agente per la contabilità",
        "",
        date(2026, 12, 22),
        "post",
        "Annuncio inventato: il laboratorio dichiara che l'agente chiude il 90% delle pratiche senza intervento umano.",
    )
    story = _story(
        "esempio-sintetico-agente-contabilita",
        "sintetico",
        SYN + "un agente per la contabilità, solo dichiarazioni",
        topics=["modelli-agenti", "applicazioni"],
        fmt="annuncio",
        evidence="dichiarazione",
        scores=(3, 2, 2, 2),
        whys=(
            "Nuovo prodotto (inventato)",
            "Solo dichiarazioni del produttore",
            "Potenziale impatto sugli uffici amministrativi",
            "Prova gratuita dichiarata",
        ),
        event_date=date(2026, 12, 22),
        sector="finanza",
    )
    _link(story, d)
    rev = _revision(
        story,
        1,
        "iniziale",
        user,
        event_date=date(2026, 12, 22),
        title=SYN + "un laboratorio dichiara che il suo agente chiude il 90% delle pratiche contabili",
        what_changed="Un laboratorio (inventato) presenta un agente che, secondo l'annuncio, chiude il 90% delle pratiche contabili senza intervento umano.",
        why_it_matters="Se il dato reggesse, cambierebbe il lavoro di molti uffici amministrativi.",
        uncertain="Il 90% è una dichiarazione del produttore: non sappiamo su quali pratiche, con quali errori, né se qualcuno l'ha misurato in modo indipendente.",
        in_breve="Un laboratorio inventato per i nostri test annuncia un agente che, secondo lui, chiude il 90% delle pratiche contabili senza intervento umano. Il numero viene solo dal produttore: non sappiamo su quali pratiche è stato misurato né quanti errori fa l'agente. Prima di trarne conseguenze serve una misura indipendente.",
        capire="Un annuncio è una dichiarazione: dice che cosa sostiene chi vende il prodotto. Una misura indipendente è un controllo fatto da altri, con un metodo pubblico.\n\nIn questa scheda distinguiamo tre cose: ciò che il produttore dichiara, una stima della redazione su chi potrebbe essere interessato e uno scenario possibile, che non è una previsione.",
        tecnico="Dichiarazione del produttore: 90% di pratiche chiuse senza intervento umano. Non sono indicati: composizione del campione di pratiche, tasso di errore, criteri per «chiusa», periodo di osservazione. Nessuna misura indipendente disponibile alla data della scheda.",
        next_step_text="Chiedi al produttore il protocollo di misura prima di citare il 90%",
    )
    _claim(
        rev,
        1,
        "Il produttore dichiara che l'agente chiude il 90% delle pratiche senza intervento umano.",
        "dichiarazione",
        v,
        "annuncio (sintetico)",
        value="90",
        unit="% delle pratiche",
    )
    _claim(
        rev,
        2,
        "Gli uffici con molte pratiche ripetitive sarebbero i primi a provarlo.",
        "stima",
        v,
        "valutazione della redazione",
        role="contesto",
    )
    _claim(
        rev,
        3,
        "Se il dato fosse confermato, parte del lavoro passerebbe dalla compilazione al controllo delle pratiche.",
        "scenario",
        v,
        "valutazione della redazione",
        role="contesto",
    )
    publish_revision(rev, user)

    d2, (v2,) = _doc(
        "sintetico-non-verificato",
        "Annuncio sintetico non verificabile: «la nostra IA è cosciente»",
        "",
        date(2026, 12, 24),
        "post",
        "Annuncio inventato senza alcun dato a supporto.",
    )
    pending = _story(
        "esempio-sintetico-annuncio-non-verificabile",
        "sintetico",
        SYN + "un'azienda dichiara un'IA «cosciente» senza dati",
        topics=["agi-sicurezza"],
        fmt="annuncio",
        evidence="dichiarazione",
        scores=(2, 0, 2, 0),
        whys=(
            "Affermazione nuova",
            "Nessun dato né metodo",
            "Affermazione straordinaria",
            "Nulla da verificare",
        ),
        event_date=date(2026, 12, 24),
    )
    pending.state = Story.State.SUSPENDED
    pending.suspend_reason = "Solidità 0: affermazione straordinaria senza alcuna evidenza. Resta in coda come esempio di sospensione."
    pending.save()
    _link(pending, d2)
    r = _revision(pending, 1, "iniziale", user, title=SYN + "un'azienda dichiara un'IA «cosciente»")
    _claim(
        r,
        1,
        "L'azienda dichiara che il suo sistema è cosciente.",
        "dichiarazione",
        v2,
        "comunicato (sintetico)",
    )
    return story, pending


DEMO_SLUGS = [
    "alphaproof-imo-2024-argento",
    "esempio-sintetico-modello-davvero-migliore",
    "esempio-sintetico-assistenza-clienti",
    "esempio-sintetico-preprint-versione-2",
    "esempio-sintetico-rettifica-data",
    "esempio-sintetico-agente-contabilita",
    "esempio-sintetico-annuncio-non-verificabile",
]


@transaction.atomic
def load_all() -> list[Story]:
    if Story.objects.filter(slug__in=DEMO_SLUGS).exists():
        raise RuntimeError("L'archivio dimostrativo è già caricato: usa purge_demo prima di ricaricarlo.")
    user = _user()
    out = [
        load_alphaproof(user),
        load_passk(user),
        load_work(user),
        load_versions(user),
        load_correction(user),
    ]
    out.extend(load_uncertain(user))
    return out


@transaction.atomic
def purge_all() -> dict:
    stories = Story.objects.filter(slug__in=DEMO_SLUGS)
    n = stories.count()
    for s in stories:
        Story.objects.filter(pk=s.pk).update(published_revision=None)
    stories.delete()
    docs = Document.objects.filter(external_id__startswith=DEMO_PREFIX)
    Document.objects.filter(pk__in=docs).update(current_version=None)
    nd = docs.count()
    docs.delete()
    Entity.objects.filter(slug__in=DEMO_ENTITIES).delete()
    return {"storie": n, "documenti": nd}
