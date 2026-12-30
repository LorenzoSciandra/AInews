"""Voce, controllo editoriale e visibilità: ciò che i documenti in docs/editoriale promettono, provato."""

import json
import re
from io import StringIO
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest
from django.conf import settings
from django.core.management import call_command
from django.utils import timezone
from django.utils.translation import override

from apps.newsroom.management.commands.controllo_editoriale import interface_findings, page_problems
from apps.newsroom.models import (
    Question,
    QuestionEvidence,
    QuestionVersion,
    Revision,
    Story,
    Topic,
)
from apps.newsroom.qa import BODY, PILLARS, VOICE_RULES, review, voice_findings
from apps.newsroom.services import validate_revision
from apps.public.templatetags.multilingual import lower_name

pytestmark = pytest.mark.django_db


class _Story:
    evidence_status = "dichiarazione"
    topics = SimpleNamespace(all=lambda: ["matematica"])

    def get_evidence_status_display(self):
        return "Dichiarazione del produttore"


def _rev(**fields):
    base = {name: "" for name, _ in BODY}
    base |= {
        "title": "Il laboratorio dichiara un modello più piccolo",
        "dek": "Un sommario.",
        "in_breve": "Il laboratorio ha pubblicato un modello.",
        "reader_question": "Che cosa cambia?",
    }
    return SimpleNamespace(story=_Story(), **(base | fields))


def _texts(rev, claims=()):
    return [str(f) for f in review(rev, list(claims))]


def test_primato_senza_affermazione_da_risolvere():
    rev = _rev(in_breve="Il fattore è 1/5: il miglior risultato precedente era 1/3.")
    found = review(rev, [])
    assert [f.gate for f in found] == ["fatti"] and found[0].must_fix
    claim = SimpleNamespace(text="Per la fonte il miglior risultato precedente era 1/3.")
    assert review(rev, [claim]) == []


def test_dichiarazione_va_attribuita():
    assert any("chi lo afferma" in t for t in _texts(_rev(title="Un modello più piccolo e più veloce")))
    assert _texts(_rev()) == []


@pytest.mark.parametrize(
    ("text", "gate"),
    [
        ("Un risultato rivoluzionario.", "voce"),
        ("Il modello capisce la fisica.", "voce"),
        ("Finalmente!", "voce"),
        ("È importante notare il costo.", "automatico"),
    ],
)
def test_voce_segnala_solo_parole_nostre(text, gate):
    assert [f.gate for f in voice_findings(text)] == [gate]
    # Lo stesso testo fra virgolette è di altri: non si giudica.
    assert voice_findings(f"L'azienda scrive: «{text}»") == []


def test_fonte_senza_nome_sigla_e_frase_lunga():
    found = _texts(
        _rev(in_breve="Secondo gli esperti il metodo RLHF funziona.", what_changed=" ".join(["parola"] * 45))
    )
    assert any("di' chi" in t for t in found)
    assert any("«RLHF» non è spiegata" in t for t in found)
    assert any("45 parole" in t for t in found)


def test_gli_avvisi_non_bloccano(registry, curator):
    call_command("load_demo", verbosity=0)
    rev = Story.objects.public().get(slug="alphaproof-imo-2024-argento").published_revision
    before = validate_revision(rev, sensitive_ack=True).errors
    rev.dek = "Un risultato rivoluzionario!"
    after = validate_revision(rev, sensitive_ack=True)
    assert after.errors == before
    assert any("rivoluzionario" in w for w in after.warnings)


def test_pilastri_coprono_ogni_tema_una_volta(registry):
    assigned = [slug for slugs in PILLARS.values() for slug in slugs]
    assert len(assigned) == len(set(assigned))
    assert set(assigned) == set(Topic.objects.values_list("slug", flat=True))


def test_assistente_e_interfaccia_seguono_la_stessa_voce():
    from apps.newsroom.assistant import SYSTEM

    assert VOICE_RULES in SYSTEM
    assert interface_findings() == []


def _question(user):
    story = Story.objects.public().get(slug="alphaproof-imo-2024-argento")
    q = Question.objects.create(slug="quanti-problemi", question="Quanti problemi ha risolto?")
    versions = []
    for n, answer in [(1, "Quattro su sei."), (2, "Quattro su sei, con un limite di tempo diverso.")]:
        v = QuestionVersion.objects.create(
            question=q,
            number=n,
            answer=answer,
            main_doubt="Il tempo usato supera quello di gara.",
            now_known=answer,
            verified_on=timezone.localdate(),
            state="pubblicata",
            published_at=timezone.now(),
            approved_by=user,
        )
        QuestionEvidence.objects.create(
            version=v, claim=story.published_revision.claims.first(), role="prova"
        )
        versions.append(v)
    q.published_version = versions[-1]
    q.save()
    return q


def test_domanda_indicizzabile_con_dati_strutturati(client, registry, curator, settings):
    settings.SITE_URL = "https://example.org"
    call_command("load_demo", verbosity=0)
    q = _question(curator)
    html = client.get(q.get_absolute_url()).content.decode()
    assert 'content="noindex' not in html
    data = [
        json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    ]
    assert [d["@type"] for d in data] == ["Article", "BreadcrumbList"]
    assert data[0]["publisher"]["correctionsPolicy"].endswith("/rettifiche/")
    old = client.get(q.get_absolute_url() + "?versione=1").content.decode()
    assert 'content="noindex' in old


def test_pagine_della_sitemap_senza_problemi(client, registry, curator, settings):
    settings.SITE_URL = "http://testserver"
    call_command("load_demo", verbosity=0)
    _question(curator)
    count, problems = page_problems(client)
    assert count > 40
    assert problems == []
    root = ET.fromstring(client.get("/sitemap.xml").content)
    assert any("quanti-problemi" in n.text for n in root.iter() if n.tag.endswith("loc"))


def test_llms_txt_solo_pubblicato_e_reale(client, registry, curator):
    call_command("load_demo", verbosity=0)
    Question.objects.create(slug="riservata", question="DOMANDA ANCORA IN BOZZA?")
    _question(curator)
    res = client.get("/llms.txt")
    body = res.content.decode()
    assert res["Content-Type"].startswith("text/plain")
    assert "Quanti problemi ha risolto?" in body and "alphaproof-imo-2024-argento" in body
    assert "IN BOZZA" not in body and "sintetico" not in body.lower()


@pytest.mark.parametrize("path", ["/non-esiste/", "/storia/non-esiste/", "/en/storia/non-esiste/"])
def test_pagina_non_trovata(client, registry, path):
    res = client.get(path, headers={"accept-language": "it"})
    html = res.content.decode()
    assert res.status_code == 404
    assert 'content="noindex' in html and 'hreflang="' not in html
    assert ("This page does not exist" if path.startswith("/en/") else "Questa pagina non c'è") in html


def test_etichette_delle_evidenze_bloccate():
    """Termini che nelle traduzioni automatiche avevano cambiato significato: vedi il glossario in VOCE.md."""
    fixed = {
        "Dichiarazione del produttore": [
            "Developer claim",
            "Déclaration du développeur",
            "Declaración del desarrollador",
            "Angabe des Entwicklers",
        ],
        "Ritrattato o smentito": [
            "Retracted or refuted",
            "Rétracté ou démenti",
            "Retractado o desmentido",
            "Zurückgezogen oder widerlegt",
        ],
        "Replica indipendente": [
            "Independent replication",
            "Réplication indépendante",
            "Replicación independiente",
            "Unabhängige Replikation",
        ],
        "Stima": ["Estimate", "Estimation", "Estimación", "Schätzung"],
    }
    for i, code in enumerate(["en", "fr", "es", "de"]):
        catalog = json.load(open(f"apps/public/locales/{code}.json", encoding="utf-8"))
        labels = [str(label) for _, label in Story._meta.get_field("evidence_status").choices]
        assert all(catalog.get(label) for label in labels)
        for italian, translations in fixed.items():
            assert catalog[italian] == translations[i]


def test_controllo_editoriale_in_sola_lettura(registry, curator):
    call_command("load_demo", verbosity=0)
    before = list(Revision.objects.values_list("pk", "state", "title"))
    out = StringIO()
    call_command("controllo_editoriale", "--bozze", "--senza-pagine", stdout=out)
    assert "Copertura dei pilastri" in out.getvalue()
    assert list(Revision.objects.values_list("pk", "state", "title")) == before


def test_robots_distingue_risposte_e_addestramento(client, settings):
    settings.AI_TRAINING_ALLOWED = False
    closed, rest = client.get("/robots.txt").content.decode().split("\n\n", 1)
    assert closed.splitlines()[-1] == "Disallow: /"
    assert {"User-agent: GPTBot", "User-agent: ClaudeBot", "User-agent: Google-Extended"} <= set(
        closed.splitlines()
    )
    # Chi cita nelle risposte non è mai nominato fra gli esclusi: vale la regola generale.
    assert not any(
        name in closed for name in ["OAI-SearchBot", "Claude-SearchBot", "PerplexityBot", "Googlebot"]
    )
    assert rest.startswith("User-agent: *\nDisallow: /redazione/")
    settings.AI_TRAINING_ALLOWED = True
    assert client.get("/robots.txt").content.decode().startswith("User-agent: *")


def test_firma_solo_se_indicata(client, registry, settings):
    call_command("load_demo", verbosity=0)
    url = Story.objects.public().get(slug="alphaproof-imo-2024-argento").get_absolute_url()
    page = client.get(url).content.decode()
    assert "A cura di" not in page and '"Person"' not in page
    settings.EDITOR_NAME, settings.EDITOR_URL = "Ada Prova", "https://example.org/ada"
    page = client.get(url).content.decode()
    assert "A cura di" in page and 'href="https://example.org/ada" rel="author"' in page
    assert '"@type": "Person"' in page


NOMI = (
    r"AlphaProof|AlphaGeometry|DeepMind|Google|Gemini|Cogentic|Lean|Nature|mathlib|Gowers|Myers|GitHub"
    r"|arXiv|PyTorch|Python|OpenAI|Substack|Nguyen|Jung|Zulip|Springer|ACL|TMLR|Nash|Erdős|Apache|pass@\d"
)


@pytest.mark.parametrize("lang", ["en", "fr", "es", "de"])
def test_traduzioni_conservano_nomi_e_numeri(lang):
    """Un traduttore automatico aveva reso Gemini «Gémeaux», Nature «Naturaleza» e Gowers «Les tondeuses»."""

    def names(text):
        return set(re.findall(rf"(?<!\w)(?:{NOMI})(?!\w)", text))

    def numbers(text):
        found = re.findall(r"\d+(?:[.,\s]\d+)*", text)
        return {re.sub(r"[.,\s]", "", n) for n in found}

    path = settings.BASE_DIR / f"apps/public/locales/{lang}.json"
    broken = [
        key
        for key, value in json.loads(path.read_text()).items()
        if names(key) - names(value) or numbers(key) - numbers(value)
    ]
    assert broken == []


def test_nomi_tedeschi_restano_maiuscoli_dentro_la_frase():
    with override("de"):
        assert lower_name("Kurs") == "Kurs"
    with override("fr"):
        assert lower_name("Cours") == "cours"
