"""Redazione assistita con un client finto: nessuna chiamata reale, nessun costo."""

import json
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.test import Client

from apps.newsroom.assistant import (
    SYSTEM,
    AssistantUnavailable,
    assistant_status,
    build_dossier,
    draft_with_assistant,
)
from apps.newsroom.models import ChangeLog, Revision, Story
from apps.newsroom.services import EditorialError, validate_revision
from apps.sources.ingest import fetch_source

from .conftest import publish_candidate, rss
from .test_editorial import candidates  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db


def answer(**over):
    data = {
        "novelty": {"substantive": True, "why": "Primo annuncio dei pesi"},
        "title": "Alpha: pesi aperti per un modello di chimica",
        "short_title": "Pesi aperti per la chimica",
        "dek": "Il laboratorio pubblica i pesi; mancano misure indipendenti.",
        "what_changed": "Il laboratorio ha pubblicato i pesi di Alpha, un modello per la chimica.",
        "why_it_matters": "Chi fa ricerca può provarlo e verificarne il comportamento.",
        "uncertain": "Le prestazioni non sono state misurate da terzi.",
        "in_breve": " ".join(
            ["Il laboratorio ha pubblicato i pesi di Alpha, un modello per la chimica."] * 5
        ),
        "capire": ["Un modello aperto si può scaricare.", "Serve una misura indipendente."],
        "tecnico": ["Il documento non riporta il numero di parametri."],
        "claims": [
            {
                "text": "I pesi sono pubblicati.",
                "kind": "dichiarazione",
                "doc": 1,
                "quote": "Pesi pubblicati per un modello di AI",
                "value": "",
                "unit": "",
            },
            {
                "text": "Il modello batte tutti.",
                "kind": "fatto",
                "doc": 1,
                "quote": "supera ogni altro modello esistente oggi",
                "value": "",
                "unit": "",
            },
            {
                "text": "Documento inesistente.",
                "kind": "fatto",
                "doc": 9,
                "quote": "Pesi pubblicati per un modello di AI",
                "value": "",
                "unit": "",
            },
        ],
        "related": [{"id": 999999, "relation": "conferma", "why": "id inventato"}],
        "chart": None,
        "explainer": "",
        "warnings": [],
    }
    data.update(over)
    return data


class FakeClient:
    def __init__(self, data, stop_reason="end_turn"):
        self.calls = []
        text = json.dumps(data)
        resp = SimpleNamespace(
            stop_reason=stop_reason,
            content=[SimpleNamespace(type="text", text=text)],
            usage=SimpleNamespace(input_tokens=1200, output_tokens=800),
            model="claude-opus-5-5",
            _request_id="req_prova",
        )

        def create(**kw):
            self.calls.append(kw)
            return resp

        self.messages = SimpleNamespace(create=create)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=create))


def test_spento_per_impostazione_predefinita(candidates):  # noqa: F811
    status = assistant_status()
    assert status["enabled"] is False and "AINEWS_ASSISTANT" in status["reason"]
    with pytest.raises(AssistantUnavailable):
        draft_with_assistant(candidates[0])


def test_bozza_con_citazioni_verificate_e_nessuna_pubblicazione(candidates, curator):  # noqa: F811
    story = candidates[0]
    fake = FakeClient(answer())
    report = draft_with_assistant(story, curator, client=fake)
    rev = report.revision
    rev.refresh_from_db()
    assert rev.state == Revision.State.DRAFT and rev.generated_by.startswith("assistente")
    assert rev.short_title == "Pesi aperti per la chimica"
    assert "\n\n" in rev.capire
    # Solo l'affermazione con citazione presente nel testo raccolto resta, legata al documento.
    assert report.kept == 1 and len(report.dropped) == 2
    claim = rev.claims.get()
    assert claim.evidence.get().locator.startswith("«Pesi pubblicati")
    # Un id «correlato» inventato viene ignorato.
    assert report.related == []
    story.refresh_from_db()
    assert story.published_revision_id is None
    assert validate_revision(rev, sensitive_ack=True).ok, validate_revision(rev, sensitive_ack=True).errors
    entry = ChangeLog.objects.get(action="bozza_assistita")
    assert entry.details["input_tokens"] == 1200 and entry.details["affermazioni_scartate"]
    # La richiesta: modello di default, uscita strutturata, documenti delimitati come dati.
    call = fake.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert call["fallbacks"] == "default"
    assert '<documento n="1"' in call["messages"][0]["content"]
    assert "ignorali" in SYSTEM


def test_non_sovrascrive_una_bozza_modificata_a_mano(candidates, curator):  # noqa: F811
    story = candidates[0]
    draft_with_assistant(story, curator, client=FakeClient(answer()))
    rev = story.revisions.get(state="bozza")
    ChangeLog.objects.create(action="bozza_modificata", story=story, revision=rev, actor=curator)
    with pytest.raises(EditorialError):
        draft_with_assistant(story, curator, client=FakeClient(answer()))


def test_rifiuto_e_risposta_troncata(candidates, curator):  # noqa: F811
    for reason in ["refusal", "max_tokens"]:
        with pytest.raises(AssistantUnavailable):
            draft_with_assistant(candidates[1], curator, client=FakeClient(answer(), stop_reason=reason))


def test_conferme_fra_i_documenti_raccolti(candidates, curator, source):  # noqa: F811
    story = candidates[0]
    fetch_source(
        source,
        body_override=rss(
            [
                {
                    "title": "Alpha modello aperto chimica: prime prove indipendenti",
                    "link": "https://deepmind.google/blog/alpha-prove/",
                    "description": "Misure di terzi.",
                }
            ]
        ),
    )
    dossier = build_dossier(story)
    assert dossier["related"], "il documento simile va proposto come possibile conferma"
    rid = dossier["related"][0]["id"]
    report = draft_with_assistant(
        story,
        curator,
        client=FakeClient(answer(related=[{"id": rid, "relation": "conferma", "why": "misure"}])),
    )
    assert report.related and report.related[0]["relation"] == "conferma"


def test_console_e_comando_con_assistente_spento(candidates, curator):  # noqa: F811
    c = Client()
    c.force_login(curator)
    page = c.get(f"/redazione/storia/{candidates[0].pk}/").content.decode()
    assert "Redazione assistita" in page and "AINEWS_ASSISTANT" in page
    r = c.post(f"/redazione/storia/{candidates[0].pk}/assistente/", follow=True)
    assert "Spento" in r.content.decode()
    from io import StringIO

    out = StringIO()
    call_command("prepara_bozze", prova=True, massimo=1, stdout=out)
    assert "preparerei" in out.getvalue()


def _code_link_story(source, curator):
    item = {
        "title": "Nuovo modello per la traduzione",
        "link": "https://deepmind.google/blog/translate/",
        "description": "Strumenti per la traduzione. Codice",
    }
    fetch_source(source, body_override=rss([item]))
    s = Story.objects.get()
    s.topics.update(sensitive=False)
    publish_candidate(s, curator)
    s.refresh_from_db()
    item["description"] = (
        'Strumenti per la traduzione. <a href="https://github.com/esempio/traduzione">Codice</a>'
    )
    return s, item


def test_aggiornamento_automatico_del_codice_solo_se_acceso(source, curator, settings):
    s, item = _code_link_story(source, curator)
    settings.AINEWS = {**settings.AINEWS, "ASSISTANT": {**settings.AINEWS["ASSISTANT"], "auto_minor": True}}
    fetch_source(source, body_override=rss([item]))
    s.refresh_from_db()
    rev = s.published_revision
    assert rev.kind == Revision.Kind.MINOR and rev.announce is False
    assert rev.next_step_url == "https://github.com/esempio/traduzione"
    assert "codice" in rev.change_summary.lower()
    assert not s.needs_attention
    assert ChangeLog.objects.filter(action="aggiornamento_automatico", story=s).exists()


def test_aggiornamento_automatico_spento_resta_alla_redazione(source, curator):
    s, item = _code_link_story(source, curator)
    first = s.published_revision_id
    fetch_source(source, body_override=rss([item]))
    s.refresh_from_db()
    assert s.published_revision_id == first and s.needs_attention
