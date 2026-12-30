"""Redazione automatica: ogni agente, i limiti che non può superare e la prima pagina che ne risulta."""

import copy
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.jobs.models import Job
from apps.newsroom.agents import confirm, critic, desk, figure, scout, spelling, writer
from apps.newsroom.agents.engine import BadAnswer, EngineUnavailable, _plain, read_json, status
from apps.newsroom.agents.material import Material, article_text, collect, split_sentences
from apps.newsroom.interest import reader_interest
from apps.newsroom.models import AGENTS_MARKER, AgentRun, ChangeLog, Revision, Story, Topic
from apps.public.explainers import build, parse
from apps.public.today import home_selection
from apps.sources.ingest import parse_body, process_items
from apps.sources.models import Document, FetchRun, Source

from .conftest import publish_candidate, rss

TITLE = "Why do people trust AI translations? A study of 1,200 readers explains"
TEXT = (
    "More and more readers rely on automatic translation for novels and news. "
    "Researchers at the University of Turin asked 1,200 readers to compare human and automatic translations. "
    "In 2024 only 21% of readers preferred the automatic version. "
    "In 2026 the share reached 44% of readers. "
    "The readers did not know which version was automatic. "
    "Translators checked every page for mistakes and marked the sentences that changed meaning. "
    "Short sentences were easier to translate than long ones, the authors write. "
    "Idioms remained the most common source of mistakes in the automatic versions. "
    "The study covers three languages and does not measure how the reading experience changes over time. "
    "The authors plan to publish the full data next year."
)

VOTES = {"voti": [{"n": 1, "voto": 3, "motivo": "Riguarda chiunque legga"}]}
FACTS = {
    "fatti": [
        {
            "frase": 2,
            "testo": "Secondo i ricercatori, 1.200 lettori hanno confrontato traduzioni umane e automatiche.",
            "tipo": "contesto",
        },
        {
            "frase": 4,
            "testo": "Nel 2026 il 44% dei lettori ha preferito la versione automatica.",
            "tipo": "risultato",
        },
        {
            "frase": 9,
            "testo": "Lo studio riguarda tre lingue e non misura gli effetti nel tempo.",
            "tipo": "limite",
        },
    ]
}
DRAFT = {
    "titolo": "Secondo uno studio, il 44% dei lettori preferisce la traduzione automatica",
    "domanda": "Una traduzione automatica può piacere più di una umana?",
    "risposta": "Secondo i ricercatori sì, per il 44% dei lettori che non sapevano quale versione avevano davanti.",
    "cosa_cambia": "La quota di chi preferisce la versione automatica è passata dal 21% al 44% in due anni.",
    "perche_conta": "Molte persone leggono già romanzi e notizie tradotti in questo modo.",
    "incerto": "Non sappiamo come cambia l'esperienza di lettura nel tempo, né che cosa succede in altre lingue.",
    "limite": "Lo studio riguarda soltanto tre lingue.",
    "in_breve": (
        "Un gruppo di ricercatori ha chiesto a 1.200 lettori di confrontare traduzioni umane e automatiche senza dire "
        "quale fosse quale. Nel 2026 il 44% ha preferito la versione automatica, contro il 21% del 2024. Gli errori più "
        "comuni riguardano i modi di dire. Lo studio copre tre lingue e non misura che cosa succede con il tempo."
    ),
    "capire": [
        "Quando leggiamo un libro straniero, qualcuno ha scelto le parole al posto dell'autore. Oggi quel lavoro può "
        "farlo anche un programma, e spesso il lettore non lo sa.",
        "I ricercatori hanno mostrato le due versioni della stessa pagina senza dire quale fosse automatica. Poi alcuni "
        "traduttori hanno controllato ogni pagina e segnato le frasi che cambiavano significato.",
        "Le frasi brevi sono risultate più facili. I modi di dire restano il punto debole, quindi una preferenza non "
        "significa che la traduzione sia corretta.",
    ],
    "tecnico": [
        "Il confronto è alla cieca su 1.200 lettori e tre lingue. I traduttori hanno annotato le frasi con un "
        "cambiamento di significato. Gli autori prevedono di pubblicare i dati completi."
    ],
}
FIGURE = {
    "forma": "dati",
    "titolo": "Quanti lettori preferiscono la versione automatica?",
    "misura": "lettori su 100",
    "voci": [
        {"etichetta": "2024", "valore": "21", "testo": "", "frase": 3},
        {"etichetta": "2026", "valore": "44", "testo": "", "frase": 4},
    ],
}


class FakeEngine:
    """Risponde secondo lo schema chiesto. Le risposte si cambiano per provare i casi difficili."""

    name = "motore di prova"

    def __init__(self, **answers):
        self.answers = {
            "voti": VOTES,
            "fatti": FACTS,
            "titolo": DRAFT,
            "forma": FIGURE,
            "giudizi": {"giudizi": []},
            "testo": {"testo": ""},
            **answers,
        }
        self.asked = []

    def ask(self, system, user, schema, *, max_tokens=900):
        keys = set(schema["properties"])
        if "in_piu" in keys:
            self.asked.append("frase")
            text = user.rsplit("FRASE: ", 1)[1]
            answer = self.answers.get("frase", lambda t: {"f": 2, "in_piu": "niente", "e": "ok"})(text)
            if isinstance(answer, Exception):
                raise answer
            return answer
        if "esiti" in keys:
            kind = "esiti"
            if "esiti" not in self.answers:
                rows = [x for x in user.split("\n") if x.split(". ")[0].isdigit()]
                return {"esiti": [{"r": i, "f": 2, "e": "ok"} for i in range(1, len(rows) + 1)]}
        else:
            kind = next(k for k in ("voti", "fatti", "giudizi", "forma", "titolo", "testo") if k in keys)
        self.asked.append(kind)
        answer = self.answers[kind]
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, Exception):
            raise answer
        return copy.deepcopy(answer)


def material(text=TEXT) -> Material:
    return Material(TITLE, "The Conversation", "2026-12-27", "estratto", split_sentences(text))


def ingest(title=TITLE, text=TEXT, slug="theconversation-ai", link="uno", topic="modelli-agenti"):
    src = Source.objects.get(slug=slug)
    src.last_success_at = timezone.now()
    src.save()
    fetch = FetchRun.objects.create(
        source=src, trigger="scheduler", outcome="successo", finished_at=timezone.now()
    )
    url = f"https://theconversation.com/{link}"
    # Un articolo di analisi entra solo se cita uno studio identificabile.
    text = text.replace("study", f'<a href="https://doi.org/10.1234/{link}">study</a>', 1)
    body = rss([{"title": title, "link": url, "description": text}])
    process_items(src, parse_body(src, body).items, fetch)
    doc = Document.objects.get(canonical_url=url)
    # Senza un tema riconosciuto l'articolo eredita quello della fonte, che è delicato: qui si prova il resto.
    if getattr(doc, "story_link", None):
        doc.story_link.story.topics.set(Topic.objects.filter(slug=topic))
    return doc


@pytest.fixture
def on(registry, settings):
    settings.AINEWS = {
        **settings.AINEWS,
        "AUTO_PUBLISH_ENABLED": True,
        "AGENTS": {**settings.AINEWS["AGENTS"], "engine": "locale", "level": 2},
    }
    return settings


# --- Interesse ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kind, title, role, low, high",
    [
        ("release", "vLLM v0.36.0", "produttore", 0, 0),
        ("paper", "Sparse attention for faster LLM inference", "ricerca", 0, 1),
        ("post", "Solving open problems in mathematics with AI", "produttore", 3, 4),
        ("articolo", "What AI can and can't tell patients about health", "giornalistica", 3, 4),
        ("post", "Introducing a new quantization framework for GPUs", "produttore", 0, 1),
    ],
)
def test_interesse_distingue_chi_legge_da_chi_sviluppa(kind, title, role, low, high):
    value, why = reader_interest(kind, title, "", role)
    assert low <= value <= high and why


# --- Materiale -----------------------------------------------------------------------------------


def test_pagina_letta_solo_nel_corpo_e_a_frasi_intere():
    html = (
        "<nav><p>Menu che non deve mai comparire nel testo raccolto</p></nav><article><h2>Titolo</h2>"
        "<p>Prima frase del testo vero, abbastanza lunga. Seconda frase del testo vero.</p>"
        "<script>var x = 'testo di uno script da ignorare sempre';</script></article>"
    )
    text = article_text(html)
    assert text == ["Prima frase del testo vero, abbastanza lunga. Seconda frase del testo vero."]
    assert split_sentences("Una frase intera di prova. Questa invece è taglia…") == [
        "Una frase intera di prova."
    ]


@pytest.mark.django_db
def test_troppo_poco_testo_nessuna_storia(on):
    doc = ingest(text="Only one short study here.")
    assert collect(doc, doc.current_version) is None
    report = desk.run(engine=FakeEngine())
    assert report["storie"] == [] and not Revision.objects.filter(generated_by=AGENTS_MARKER).exists()


# --- Agenti presi uno per uno -------------------------------------------------------------------


def test_la_citazione_contiene_le_cifre_del_fatto():
    m = material()
    text = "La quota è passata dal 21% del 2024 al 44% del 2026."
    quote = writer.supporting_quote(m, 4, text)
    assert "21%" in quote and "44%" in quote
    assert writer.supporting_quote(m, 4, "La quota è del 99%.") == ""
    assert writer.supporting_quote(m, 99, "Una frase che non esiste.") == ""


def test_la_citazione_spostata_di_una_riga_si_corregge():
    m = material()
    text = "I traduttori hanno controllato ogni pagina e segnato le frasi con un significato diverso."
    assert writer.nearest(m, 6, text) == 6
    assert writer.nearest(m, 8, "Secondo i ricercatori, 1.200 lettori umani e automatici.") == 8
    assert (
        writer.nearest(
            m,
            4,
            "I ricercatori di Torino hanno chiesto a 1.200 lettori di confrontare traduzioni umane e automatiche.",
        )
        == 2
    )


@pytest.mark.parametrize(
    "text, source, ok",
    [
        (
            "Lo studio in Thailandia riguarda la retinopatia.",
            "A study in Thailand on diabetic retinopathy.",
            True,
        ),
        ("Lo studio in Thailandia riguarda la vista.", "A study in India on eyesight.", False),
        ("I partner hanno licenziato il modello.", "Partners who licensed the model.", False),
        (
            "L'azienda ha licenziato cento persone.",
            "The company fired one hundred people, license aside.",
            True,
        ),
    ],
)
def test_nomi_tradotti_termini_medici_e_falsi_amici(text, source, ok):
    assert (critic.problems_in(text, source) == []) is ok


def test_la_sigla_italiana_rispetta_i_nomi_propri():
    source = "Published in AI and Ethics. Google AI released it. AI is used by Meta AI."
    text = "L'AI aiuta; la rivista AI and Ethics e Google AI Studio lo dicono. AI News spiega l'AI."
    assert writer.italian_acronym(text, source) == (
        "L'IA aiuta; la rivista AI and Ethics e Google AI Studio lo dicono. AI News spiega l'IA."
    )


def test_concordanze_sbagliate():
    source = "Il testo parla di insegnamenti, funzioni e strumenti."
    assert critic.problems_in("Contano le insegnamenti delle chiese.", source)
    assert critic.problems_in("Contano i funzioni di base.", source)
    assert not critic.problems_in("Contano gli insegnamenti, le funzioni e gli strumenti.", source)


@pytest.mark.parametrize(
    "text, source, ok",
    [
        ("Lo usano per milioni di controlli.", "Over one million screenings.", False),
        ("Lo usano per milioni di controlli.", "It reaches millions of patients.", True),
        ("Hanno previsto 6 milioni di controlli.", "They plan 6 million screenings.", True),
        ("Le nurse gestiscono i controlli.", "The nurses run the screening.", False),
        ("Un modello usato da un milione di volte.", "A model used one million times.", False),
    ],
)
def test_errori_trovati_leggendo_le_prime_storie(text, source, ok):
    assert (critic.problems_in(text, source) == []) is ok


def test_una_citazione_lunga_entra_nel_campo():
    text = desk.locator_for("parola " * 80)
    assert len(text) <= 200 and text.endswith(" …»")
    assert desk.locator_for("Breve.") == "«Breve.»"


def test_fatti_con_frase_o_cifre_inventate_si_perdono():
    invented = {
        "fatti": [
            FACTS["fatti"][0],
            {"frase": 77, "testo": "Un fatto senza alcuna frase nella fonte.", "tipo": "risultato"},
            {"frase": 4, "testo": "Il 93% dei lettori ha preferito la macchina.", "tipo": "risultato"},
        ]
    }
    found = writer.facts(FakeEngine(fatti=invented), "", material())
    assert [f["n"] for f in found] == [2]


@pytest.mark.parametrize(
    "field, value, expected",
    [
        ("risposta", "Secondo i ricercatori sì, per il 73% dei lettori.", "numeri assenti"),
        ("cosa_cambia", "Il lavoro di Giovanni Ferrari ha cambiato la quota.", "nomi assenti"),
        ("titolo", "Il 44% dei lettori preferisce una rivoluzionaria traduzione automatica", "da evitare"),
        ("domanda", "La traduzione automatica piace", "punto interrogativo"),
        (
            "perche_conta",
            "The readers prefer the automatic version of the novel and of the news.",
            "italiano",
        ),
        ("limite", "", "vuoto"),
    ],
)
def test_critico_le_regole_non_si_lasciano_convincere(field, value, expected):
    notes, _ = critic.rules({**copy.deepcopy(DRAFT), field: value}, material(), declared=True)
    assert any(expected in n for n in notes), notes


def test_critico_accetta_il_testo_corretto_e_toglie_la_frase_con_un_dato_estraneo():
    draft = copy.deepcopy(DRAFT)
    draft["capire"][1] += " Il programma ha 175 miliardi di parametri."
    notes, clean = critic.rules(draft, material(), declared=True)
    assert notes == []
    assert "175" not in " ".join(clean["capire"]) and "traduttori" in clean["capire"][1]


def test_figura_solo_con_dati_presenti_nella_frase_citata():
    good = figure.draw(FakeEngine(), "", "", material())
    spec, errors = parse(good["text"])
    assert not errors and [v["value"] for v in spec["values"]] == [21, 44]
    bad = copy.deepcopy(FIGURE)
    bad["voci"][1]["valore"] = "88"
    assert figure.draw(FakeEngine(forma=bad), "", "", material())["text"] == ""
    none = {"forma": "nessuna", "titolo": "", "misura": "", "voci": []}
    assert figure.draw(FakeEngine(forma=none), "", "", material())["text"] == ""


def test_figura_le_migliaia_non_diventano_decimali():
    m = material(
        "Researchers asked 1,200 readers in the first year. Then they asked 40,000 readers in the second."
    )
    data = {
        "forma": "dati",
        "titolo": "Quanti lettori hanno risposto?",
        "misura": "lettori",
        "voci": [
            {"etichetta": "Primo anno", "valore": "1.200", "testo": "", "frase": 1},
            {"etichetta": "Secondo anno", "valore": "40,000", "testo": "", "frase": 2},
        ],
    }
    ex = build(figure.draw(FakeEngine(forma=data), "", "", m)["text"])
    assert [r["value"] for r in ex["rows"]] == ["1200", "40.000"] and ex["rows"][0]["pct"] == 3.0


@pytest.mark.django_db
def test_riscontri_una_ripresa_non_diventa_conferma(on):
    doc = ingest()
    same = ingest(title="Turin translations study: idioms and novels", link="due")
    m = collect(doc, doc.current_version)
    assert not confirm.independent(doc, same)  # stesso editore
    answer = {"giudizi": [{"documento": 1, "relazione": "conferma", "frase": 2}]}
    result = confirm.check(FakeEngine(giudizi=answer), "", "", doc, m)
    assert result["examined"] == 1 and result["independent"] == 0
    assert result["relations"][0]["relazione"] == "ripresa"


def test_risposta_illeggibile_del_modello():
    assert read_json('<think>ragiono</think>{"a": 1}') == {"a": 1}
    for text in ("non è json", "[1, 2]", ""):
        with pytest.raises(BadAnswer):
            read_json(text)


def test_critico_un_fatto_centrale_senza_frase_non_passa():
    rows = critic.lines_to_check(DRAFT)
    answer = {
        "esiti": [{"r": i, "f": 0, "e": "ok"} for i in range(1, len(rows) + 1)] + [{"r": 999, "e": "ok"}]
    }
    bad = critic.judge(FakeEngine(esiti=answer), "", "", DRAFT, material())["bad"]
    assert {b["campo"] for b in bad} == {"titolo", "risposta", "cosa_cambia", "perche_conta", "in_breve"}
    missing = critic.judge(FakeEngine(esiti={"esiti": []}), "", "", DRAFT, material())["bad"]
    assert len(missing) == len(rows)


def test_critico_una_domanda_per_frase_con_il_modello_locale():
    """Il modello piccolo, davanti a venti righe insieme, dà a tutte lo stesso voto: una domanda per volta."""
    rows = critic.lines_to_check(DRAFT)
    engine = FakeEngine(
        frase=lambda t: (
            {"f": 2, "in_piu": "un effetto sulla salute", "e": "troppo"}
            if t == DRAFT["perche_conta"]
            else BadAnswer("illeggibile")
            if t == rows[-1][1]
            else {"f": 2, "in_piu": "niente", "e": "ok"}
        )
    )
    engine.one_by_one = True
    beats = []
    verdict = critic.judge(engine, "", "", DRAFT, material(), lambda: beats.append(1))
    assert engine.asked == ["frase"] * len(rows) and len(beats) == len(rows)
    assert [b["esito"] for b in verdict["bad"]] == ["esagerata", "senza giudizio"]
    _draft, notes = critic.prune(DRAFT, verdict["bad"])
    assert "aggiunge «un effetto sulla salute»" in notes[0]


def test_critico_percentuali_e_multipli_calcolati_dal_modello():
    source = "Use rose from 17% in 2024 to 29% in 2026. AI was right in 95% of 5 cases."
    assert not critic.problems_in("L'uso è salito dal 17% del 2024 al 29% del 2026.", source)
    assert "percentuali assenti dalla fonte: 5%" in critic.problems_in(
        "L'IA sbaglia nel 5% dei casi.", source
    )
    assert "«triplicato»" in critic.problems_in("L'uso dell'IA è triplicato dal 2024 al 2026.", source)[0]
    assert not critic.problems_in("L'uso dell'IA è raddoppiato.", "The use of AI has doubled.")


def test_critico_calchi_e_rimandi_del_primo_giro_vero():
    source = "The journey has been shaped by AI. The AI is rarely tested to that level. A pilot is under way in Utah."
    found = {
        "L'IA ha plasmato la diagnosi.": "falso amico",
        "Il viaggio verso la diagnosi è cambiato.": "percorso",
        "Un pilota nello Utah rinnova le ricette.": "progetto pilota",
        "L'IA è raramente testata a quel livello.": "il lettore non vede",
        "Non è provata con la stessa rigore delle cure.": "concordanza",
        "Quando fai lo scan, l'IA legge l'immagine.": "«esame»",
    }
    for text, expected in found.items():
        assert expected in " ".join(critic.problems_in(text, source)), text
    assert critic.problems_in("Un progetto pilota nello Utah prova l'IA con lo stesso rigore.", source) == []
    remote = {**DRAFT, "titolo": "Secondo i ricercatori, l'IA cambiò il modo di leggere"}
    assert any("passato remoto" in n for n in critic.rules(remote, material(), declared=True)[0])


def test_redattore_non_somma_due_formule():
    answer = {
        "fatti": [
            {"frase": 1, "testo": "Secondo gli autori scrivono che l'IA aiuta a leggere", "tipo": "limite"}
        ]
    }
    assert writer.facts(FakeEngine(fatti=answer), "", material())[0]["text"].startswith(
        "Secondo gli autori, l'IA"
    )


def test_critico_dice_come_correggere():
    notes = critic.problems_in(
        "Non è chiaro se l'IA capisce i sintomi.", "It is unclear if AI understands symptoms."
    )
    assert "di' che cosa fa" in notes[0]
    repeated = {**DRAFT, "limite": DRAFT["risposta"]}
    assert any("ripete la risposta" in n for n in critic.rules(repeated, material(), declared=True)[0])


def test_critico_almeno_e_meno_non_si_confondono():
    source = "They received correct answers in fewer than 35% of cases."
    assert "almeno" in critic.problems_in("Risposte corrette al meno 35% con il pubblico.", source)[0]
    assert "almeno" in critic.problems_in("Risposte corrette nel meno 35% dei casi.", source)[0]
    assert critic.problems_in("Le risposte erano corrette in meno del 35% dei casi.", source) == []
    text = "Il primo test usa conversazioni. Il secondo usa esami. I risultati migliorano."
    assert critic.without(text, lambda s: s.startswith("Il primo")) == "I risultati migliorano."


def test_la_figura_conosce_la_storia():
    seen = []

    class Listening(FakeEngine):
        def ask(self, system, user, schema, *, max_tokens=900):
            seen.append(user)
            return super().ask(system, user, schema, max_tokens=max_tokens)

    figure.draw(Listening(), "", "", material(), "Che cosa cambia per chi legge")
    assert "«Che cosa cambia per chi legge»" in seen[0]


def test_figura_scartata_dice_perche():
    english = {**FIGURE, "titolo": "The way the model was trained with data from the hospitals of the city"}
    drawing = figure.draw(FakeEngine(forma=english), "", "", material())
    assert drawing["text"] == "" and "titolo" in drawing["dropped"][-1]
    lost = copy.deepcopy(FIGURE)
    for v in lost["voci"]:
        v["frase"] = 0
    drawing = figure.draw(FakeEngine(forma=lost), "", "", material())
    assert "0 voci valide" in drawing["why"] and len(drawing["dropped"]) == len(lost["voci"])


def test_critico_una_frase_non_resta_orfana_dopo_un_taglio():
    text = "Da sola l'IA indovina. Tuttavia, con le persone sbaglia. Questo accade spesso. Resta un dubbio."
    assert critic.without(text, lambda s: s.startswith("Da sola")) == (
        "Con le persone sbaglia. Questo accade spesso. Resta un dubbio."
    )
    assert (
        critic.without(text, lambda s: s.startswith("Tuttavia")) == "Da sola l'IA indovina. Resta un dubbio."
    )
    assert critic.without(text, lambda s: False) == text


@pytest.mark.parametrize(
    "text,ok",
    [
        (
            "Perché l'intelligenza artificiale funziona bene nei test ma spesso dà consigli sbagliati alle persone?",
            True,
        ),
        (
            "L'IA ora aiuta a identificare rischi, leggere immagini, preparare referti e seguire pazienti.",
            True,
        ),
        ("Church leaders test AI in worship services across several American cities every week", False),
        ("The model was trained with data from the hospitals and it is used by doctors", False),
    ],
)
def test_lingua_senza_falsi_allarmi(text, ok):
    assert critic.language_ok(text) is ok


@pytest.mark.django_db
def test_un_rifiuto_di_regole_superate_non_vale_piu(on, monkeypatch):
    ingest()
    engine = FakeEngine(titolo={**DRAFT, "risposta": "Secondo i ricercatori sì, per il 73% dei lettori."})
    assert desk.run(engine=engine)["storie"] == []
    assert scout.shortlist(timezone.now(), page_is_short=True) == []
    monkeypatch.setattr(scout, "VERSION", "regole nuove")
    assert len(scout.shortlist(timezone.now(), page_is_short=True)) == 1
    assert AgentRun.objects.filter(outcome="fermato").exists()  # il registro resta


@pytest.mark.skipif(not spelling.ready(), reason="correttore ortografico non installato")
def test_parola_inventata_dal_modello():
    assert spelling.misspelled("Il modello può truccisi durante l'addestramento.") == ["truccisi"]
    assert spelling.misspelled("I lettori del nostro chatbot leggono «idiomatic pages».") == []
    draft = {**copy.deepcopy(DRAFT), "limite": "Lo studio riguarda soltanto tre linguezze."}
    notes, _ = critic.rules(draft, material(), declared=True)
    assert any("non esistono" in n for n in notes)


def test_schema_per_il_motore_a_pagamento_senza_limiti_di_elenco():
    assert "minItems" not in str(_plain(critic.schema_for(3))) and "enum" in str(_plain(critic.schema_for(3)))


# --- La scrivania: dalla fonte alla pagina ------------------------------------------------------


@pytest.mark.django_db
def test_dalla_fonte_alla_prima_pagina_e_ritorno_a_una_persona(on, client, curator):
    doc = ingest()
    report = desk.run(engine=FakeEngine())
    assert report["storie"][0]["esito"] == "pubblicata", AgentRun.objects.values_list("summary", flat=True)
    story = Story.objects.get(story_documents__document=doc)
    rev = story.published_revision
    assert rev.automatic and rev.generated_by == AGENTS_MARKER and rev.reviewer_id is None
    assert rev.explainer.startswith("tipo: dati")
    # Ogni affermazione porta una frase vera della fonte.
    for claim in rev.claims.all():
        assert claim.evidence.get().locator.strip("«»") in TEXT
    agents = set(AgentRun.objects.values_list("agent", flat=True))
    assert agents == {"cercatore", "riscontri", "redattore", "critico", "figure", "decisione"}
    log = ChangeLog.objects.get(story=story, action="pubblicazione_automatica")
    assert log.details["regole"].startswith("agenti")
    home = client.get("/").content.decode()
    page = client.get(story.get_absolute_url()).content.decode()
    assert DRAFT["domanda"] in home and "Scheda automatica" in home
    assert "ex-dati" in page and "lettori su 100" in page
    # Un secondo giro non la riscrive.
    assert desk.run(engine=FakeEngine())["stato"] == "nessuna notizia adatta da raccontare"
    # Chi cura la vede in console e può ritirarla.
    client.force_login(curator)
    assert "Redazione automatica" in client.get(reverse("console:queue")).content.decode()
    assert "Lavoro degli agenti" in client.get(reverse("console:story", args=[story.pk])).content.decode()
    client.post(reverse("console:action", args=[story.pk, "sospendi"]), {"reason": "Da verificare"})
    assert client.get(story.get_absolute_url()).status_code == 404


@pytest.mark.django_db
def test_livello_uno_prepara_e_non_pubblica(on, client, curator):
    on.AINEWS = {**on.AINEWS, "AGENTS": {**on.AINEWS["AGENTS"], "level": 1}}
    doc = ingest()
    report = desk.run(engine=FakeEngine())
    assert report["storie"][0]["esito"] == "bozza"
    story = doc.story_link.story
    assert story.published_revision_id is None
    assert DRAFT["domanda"] not in client.get("/").content.decode()
    client.force_login(curator)
    assert "Pronte per una persona" in client.get(reverse("console:queue")).content.decode()
    # Approvata da una persona, non è più una scheda automatica.
    client.post(reverse("console:action", args=[story.pk, "pubblica"]), {"sensitive_ack": "1"})
    story.refresh_from_db()
    assert story.published_revision_id and not story.published_revision.automatic


@pytest.mark.django_db
def test_tema_delicato_va_sempre_a_una_persona(on):
    doc = ingest(title="Why do people trust AI translations of court rulings and new laws?")
    report = desk.run(engine=FakeEngine())
    assert report["storie"][0]["esito"] == "bozza"
    assert "delicat" in report["storie"][0]["motivo"]
    assert doc.story_link.story.published_revision_id is None


@pytest.mark.django_db
def test_una_riscrittura_sola(on):
    ingest()
    wrong = {**DRAFT, "risposta": "Secondo i ricercatori sì, per il 73% dei lettori."}
    engine = FakeEngine(titolo=wrong, testo={"testo": DRAFT["risposta"]})
    assert desk.run(engine=engine)["storie"][0]["esito"] == "pubblicata"
    assert engine.asked.count("titolo") == 1 and engine.asked.count("testo") == 1


@pytest.mark.django_db
def test_una_spiegazione_troppo_corta_si_completa(on):
    """Con dodici frasi buone su quattordici la storia cadeva perché ne restavano poche: si completa solo quella parte."""
    ingest()
    engine = FakeEngine(
        titolo={**DRAFT, "capire": ["Il campione era di 9.999 lettori."]}, testo={"testo": DRAFT["capire"]}
    )
    assert desk.run(engine=engine)["storie"][0]["esito"] == "pubblicata"
    assert engine.asked.count("titolo") == 1 and engine.asked.count("testo") == 1
    assert Revision.objects.get(generated_by=AGENTS_MARKER).capire == "\n\n".join(DRAFT["capire"])


@pytest.mark.django_db
def test_un_dubbio_del_critico_va_a_una_persona_anche_al_livello_2(on):
    """Regole superate ma una frase centrale resta «esagerata»: bozza con il dubbio in vista, mai sul sito."""
    doc = ingest()
    rows = critic.lines_to_check(DRAFT)
    esiti = [
        {"r": i, "f": 2, "e": "troppo" if f == "perche_conta" else "ok"} for i, (f, _t) in enumerate(rows, 1)
    ]
    report = desk.run(engine=FakeEngine(esiti={"esiti": esiti}))
    assert report["storie"][0]["esito"] == "bozza" and "da rivedere" in report["storie"][0]["motivo"]
    assert doc.story_link.story.published_revision_id is None


@pytest.mark.django_db
def test_una_figura_fallita_non_perde_la_storia(on):
    doc = ingest()
    report = desk.run(engine=FakeEngine(forma=BadAnswer("Risposta troppo lunga.")))
    # Il testo resta. Qui l'anno era provato solo dalla figura: la validazione se ne accorge e chiede una persona.
    assert report["storie"][0]["esito"] == "bozza" and "2024" in report["storie"][0]["motivo"]
    assert doc.story_link.story.revisions.get().explainer == ""


@pytest.mark.django_db
def test_si_rifa_una_bozza_mai_toccata(on, curator):
    on.AINEWS["AGENTS"]["level"] = 1
    story = ingest().story_link.story
    desk.run(engine=FakeEngine())
    rev = story.revisions.get()
    assert rev.generated_by == AGENTS_MARKER and rev.state == "bozza"
    better = {**DRAFT, "cosa_cambia": "Chi legge su carta riconosce prima le parti che contano."}
    assert desk.redo(story.pk, engine=FakeEngine(titolo=better))["stato"] == "rifatta"
    rev.refresh_from_db()
    assert rev.what_changed == better["cosa_cambia"] and rev.generated_by == AGENTS_MARKER
    # Un tentativo fallito non perde la bozza che c'era.
    kept = rev.in_breve
    failed = desk.redo(story.pk, engine=FakeEngine(fatti={"fatti": []}))
    rev.refresh_from_db()
    assert "conservata" in failed["stato"] and rev.in_breve == kept and rev.generated_by == AGENTS_MARKER
    # Se una persona l'ha già presa in mano, gli agenti non la riscrivono.
    ChangeLog.objects.create(action="modifica", story=story, actor=curator)
    assert "persona" in desk.redo(story.pk, engine=FakeEngine())["stato"]
    rev.refresh_from_db()
    assert rev.in_breve == kept and rev.generated_by == AGENTS_MARKER


@pytest.mark.django_db
def test_si_ripara_solo_il_campo_respinto(on):
    """Una frase centrale respinta: si riscrive quella, il resto non cambia e non viene giudicato due volte."""
    ingest()
    better = "Chi legge riconosce più facilmente le parti che contano."
    first = DRAFT["perche_conta"]
    engine = FakeEngine(
        testo={"testo": better},
        frase=lambda t: (
            {"f": 2, "in_piu": "un effetto", "e": "troppo"} if t == first else {"f": 2, "e": "ok"}
        ),
    )
    engine.one_by_one = True
    report = desk.run(engine=engine)
    assert report["storie"], list(AgentRun.objects.values_list("summary", "details"))
    rev = Revision.objects.get(generated_by=AGENTS_MARKER)
    assert rev.why_it_matters == better and rev.what_changed == DRAFT["cosa_cambia"]
    assert engine.asked.count("titolo") == 1 and engine.asked.count("testo") == 1
    assert engine.asked.count("frase") == len(critic.lines_to_check(DRAFT)) + 1
    assert AgentRun.objects.filter(
        summary__startswith="Corretti soltanto i campi respinti: perche_conta"
    ).exists()


def test_un_rifiuto_resta_valido_se_la_frase_non_cambia():
    rows = critic.lines_to_check(DRAFT)
    refused = {"campo": "titolo", "testo": rows[0][1], "esito": "esagerata", "in_piu": ""}
    before = {t: None for _f, t in rows} | {rows[0][1]: refused}
    engine = FakeEngine()
    verdict = critic.judge(engine, "", "", DRAFT, material(), before=before)
    assert verdict["bad"] == [refused] and engine.asked == [] and len(verdict["good"]) == len(rows) - 1


def test_ogni_difetto_ha_il_suo_campo():
    assert critic.faults(["in «titolo»: x", "il titolo ha 130 caratteri: massimo 75"]) == {
        "titolo": "in «titolo»: x; il titolo ha 130 caratteri: massimo 75"
    }
    assert set(critic.faults(critic.too_short({"capire": [], "tecnico": []}))) == {"capire", "tecnico"}
    assert set(
        critic.faults(["né il titolo né la risposta dicono chi lo afferma", "la domanda non finisce"])
    ) == {
        "risposta",
        "domanda",
    }


@pytest.mark.django_db
def test_due_versioni_sbagliate_e_ci_si_ferma(on):
    ingest()
    wrong = {**DRAFT, "risposta": "Secondo i ricercatori sì, per il 73% dei lettori."}
    engine = FakeEngine(titolo=wrong, testo={"testo": wrong["risposta"]})
    report = desk.run(engine=engine)
    assert report["storie"] == [] and engine.asked.count("testo") == 1
    assert not Story.objects.filter(published_revision__isnull=False).exists()
    # E non si ritenta all'infinito nei giri successivi.
    assert desk.run(engine=FakeEngine())["stato"] == "nessuna notizia adatta da raccontare"


@pytest.mark.django_db
def test_frase_non_sostenuta_si_toglie_o_ferma(on):
    ingest()
    rows = critic.lines_to_check(DRAFT)
    last = next(i for i, (_f, t) in enumerate(rows, 1) if t.startswith("Le frasi brevi"))
    verdict = {"esiti": [{"r": i, "f": 2, "e": "no" if i == last else "ok"} for i in range(1, len(rows) + 1)]}
    report = desk.run(engine=FakeEngine(esiti=verdict))
    assert report["storie"], list(AgentRun.objects.values_list("summary", "details"))
    rev = Revision.objects.get(generated_by=AGENTS_MARKER)
    assert rows[last - 1][1] not in rev.capire


@pytest.mark.django_db
def test_una_persona_viene_prima_degli_agenti(on, curator):
    from apps.newsroom.services import set_interest

    story = ingest().story_link.story
    set_interest(story, curator, interest=4, why="La seguo io")
    assert scout.shortlist(timezone.now(), page_is_short=True) == []


@pytest.mark.django_db
def test_pausa_risposta_illeggibile_e_motore_assente(on, curator, client):
    ingest()
    report = desk.run(engine=FakeEngine(fatti=BadAnswer("Risposta non leggibile.")))
    assert report["stato"] == "completato" and report["storie"] == []
    assert AgentRun.objects.filter(outcome="errore").exists()
    assert desk.run(engine=FakeEngine(voti=BadAnswer("x")))["storie"][0]["esito"] == "pubblicata"
    client.force_login(curator)
    client.post(reverse("console:automation"), {"mode": "pause", "hours": 2})
    assert desk.run(engine=FakeEngine())["stato"] == "pubblicazione automatica in pausa"


@pytest.mark.django_db
def test_modello_non_installato_lo_dice(on, tmp_path):
    on.AINEWS = {**on.AINEWS, "AGENTS": {**on.AINEWS["AGENTS"], "model": tmp_path / "manca.gguf"}}
    assert not status()["ready"]
    assert "setup-modello" in desk.run()["stato"]
    with pytest.raises(EngineUnavailable):
        from apps.newsroom.agents.engine import open_engine

        with open_engine():
            pass


# --- Prima pagina ------------------------------------------------------------------------------


def _publish(curator, n, *, days=0, interest=3, title=None):
    subject = ["romanzi", "ospedali", "robot", "musei", "violini", "vulcani", "treni", "giardini", "stelle"][
        n - 1
    ]
    text = f"{subject.capitalize()} and AI: a study with 1{n}0 people about {subject}. " * 3
    story = ingest(link=f"storia-{n}", title=f"AI and {subject}: what changes", text=text).story_link.story
    publish_candidate(story, curator, title=title or f"Storia di prova numero {n}", importance="tematico")
    when = timezone.now() - timedelta(days=days)
    Story.objects.filter(pk=story.pk).update(
        interest=interest, origin_group=f"g{n}", event_date=when.date(), last_public_change_at=when
    )
    Revision.objects.filter(story=story).update(published_at=when)
    return story


@pytest.fixture
def many(registry, settings):
    settings.AINEWS = {**settings.AINEWS, "MIN_TODAY_STORIES": 3, "MAX_CANDIDATES_PER_RUN": 50}
    Source.objects.filter(slug="theconversation-ai").update(max_candidates_per_run=50)


@pytest.mark.django_db
def test_giorno_povero_restano_le_storie_che_contano(many, curator, client):
    new = _publish(curator, 1)
    old = _publish(curator, 2, days=12, interest=4)
    dull = _publish(curator, 3, days=12, interest=0)
    expired = _publish(curator, 4, days=80, interest=4)
    front = home_selection(timezone.now())
    assert [s.pk for s in front["front"]] == [new.pk, old.pk]
    assert front["front"][1].home_label == "vale_ancora"
    home = client.get("/").content.decode()
    assert "Conta ancora" in home and "Storia di prova numero 2" in home
    assert f"numero {3}" not in home and f"numero {4}" not in home and dull and expired


@pytest.mark.django_db
def test_giorno_ricco_le_vecchie_lasciano_il_posto(many, curator):
    fresh = {_publish(curator, i).pk for i in range(1, 4)}
    _publish(curator, 9, days=3, interest=4)
    front = home_selection(timezone.now())
    assert {s.pk for s in front["front"]} == fresh and front["kept"] == []


@pytest.mark.django_db
def test_la_versione_di_uno_strumento_non_apre_la_pagina(many, curator, client):
    tool = _publish(curator, 1, interest=0, title="È uscita la versione di uno strumento")
    old = _publish(curator, 2, days=9)
    front = home_selection(timezone.now())
    assert [s.pk for s in front["front"]] == [old.pk] and [s.pk for s in front["technical"]] == [tool.pk]
    html = client.get("/").content.decode()
    assert html.index("Storia di prova numero 2") < html.index("Per chi sviluppa e per chi studia")
    assert html.index("Per chi sviluppa e per chi studia") < html.index(
        "È uscita la versione di uno strumento"
    )


@pytest.mark.django_db
def test_un_fatto_vecchio_pubblicato_oggi_non_e_una_novita(many, curator):
    story = _publish(curator, 1)
    Story.objects.filter(pk=story.pk).update(event_date=timezone.localdate() - timedelta(days=40))
    assert home_selection(timezone.now())["front"][0].home_label == "vale_ancora"


# --- Attività ----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_gli_agenti_hanno_un_lavoratore_proprio(on):
    from apps.jobs.queue import enqueue, run_one
    from apps.newsroom.automation import schedule

    schedule(timezone.now(), 0)
    job = Job.objects.get(kind="agents")
    assert job.max_attempts == 1
    schedule(timezone.now(), 0)
    assert Job.objects.filter(kind="agents").count() == 1
    enqueue("agents", {}, "altro")
    while run_one("prova", exclude=["agents"]):
        pass
    job.refresh_from_db()
    assert job.state == Job.State.QUEUED


@pytest.mark.django_db
def test_spenti_di_serie(registry, settings):
    from apps.newsroom.automation import schedule

    settings.AINEWS = {
        **settings.AINEWS,
        "AUTO_PUBLISH_ENABLED": True,
        "AGENTS": {**settings.AINEWS["AGENTS"], "engine": "spento"},
    }
    schedule(timezone.now(), 0)
    assert not Job.objects.filter(kind="agents").exists()


@pytest.mark.django_db
def test_una_pagina_illeggibile_non_consuma_un_tentativo(on, monkeypatch):
    ingest()
    monkeypatch.setattr(desk, "collect", lambda *_a, **_k: None)
    report = desk.run(engine=FakeEngine())
    assert report["storie"] == [] and report["tentativi"] == 0


@pytest.mark.parametrize(
    "text, stop",
    [
        ("Court documents allege the chatbot affirmed his decision to end his life.", True),
        ("People discuss suicide with ChatGPT.", True),
        ("The tool detects child sexual abuse material.", True),
        ("AI can change the life of patients with diabetes.", False),
        ("A battery that ends its life after ten years.", False),
    ],
)
def test_temi_su_cui_gli_agenti_non_scrivono(text, stop):
    assert bool(scout.off_limits(text)) is stop


@pytest.mark.django_db
def test_un_tema_riservato_non_diventa_bozza(on):
    ingest(text=TEXT + " Some readers who talked about suicide were excluded.")
    engine = FakeEngine()
    report = desk.run(engine=engine)
    assert not report.get("storie") and "titolo" not in engine.asked
