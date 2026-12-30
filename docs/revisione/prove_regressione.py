"""Casi della revisione. Eseguire il file esplicitamente con pytest dalla radice del progetto."""

# ruff: noqa: F811
import pytest
import time_machine
from django.core.management import call_command
from django.forms.models import model_to_dict

from apps.newsroom.forms import StoryMetaForm
from apps.newsroom.services import publish_revision, start_draft
from apps.sources.ingest import fetch_source
from apps.sources.models import Document
from tests.conftest import curator, publish_candidate, registry, rss, source, web  # noqa: F401, F811
from tests.test_editorial import candidates as candidates

pytestmark = pytest.mark.django_db


def test_unapproved_metadata(candidates, curator, client):
    s = candidates[0]
    publish_candidate(s, curator)
    s.refresh_from_db()
    draft = start_draft(s, curator)
    data = model_to_dict(s, fields=StoryMetaForm.Meta.fields)
    data["evidence_status"] = "ritrattato"
    form = StoryMetaForm(data, instance=s)
    assert form.is_valid(), form.errors
    form.save()
    assert draft.state == "bozza"
    assert "Ritrattato o smentito" not in client.get(s.get_absolute_url()).content.decode()


def test_historical(candidates, curator, client):
    s = candidates[0]
    with time_machine.travel("2026-03-01 10:00:00+01:00"):
        publish_candidate(s, curator)
    old = client.get("/edizione/2026-03-01/").content.decode()
    assert s.slug in old
    with time_machine.travel("2026-03-02 10:00:00+01:00"):
        r = start_draft(s, curator)
        r.change_summary = "nuova versione"
        r.save()
        publish_revision(r, curator, sensitive_ack=True)
    assert s.slug in client.get("/edizione/2026-03-01/").content.decode()


def test_demo(client):
    call_command("bootstrap")
    call_command("load_demo")
    assert "esempio-sintetico-rettifica-data" not in client.get("/").content.decode()


def test_requeue(source):
    source.max_candidates_per_run = 1
    source.save()

    def entry(key, suffix):
        return {
            "title": key + suffix,
            "link": "https://deepmind.google/blog/" + key + "/",
            "description": "AI model announcement " + suffix,
        }

    fetch_source(source, body_override=rss([entry("a", "1"), entry("b", "1")]))
    doc = Document.objects.get(triage="escluso")
    assert doc.triage_reason.startswith("Oltre il limite")
    key = doc.title[0]
    fetch_source(source, body_override=rss([entry(key, " nuova versione, benchmark e release")]))
    doc.refresh_from_db()
    assert doc.current_version.number == 2
    assert doc.triage != "escluso"


def test_shared_reference_is_not_a_shared_event(source):
    articles = [
        {
            "title": title,
            "link": f"https://deepmind.google/blog/{i}/",
            "description": f'{description} <a href="https://example.org/datasets/vision">Dataset di riferimento</a>',
        }
        for i, (title, description) in enumerate(
            [
                ("Robot per la raccolta delle mele", "Una prova sul campo di un robot agricolo."),
                ("Nuovo studio sulla qualità delle foto", "Un algoritmo ricostruisce fotografie sfocate."),
            ]
        )
    ]
    fetch_source(source, body_override=rss(articles))
    docs = Document.objects.filter(source=source)
    assert docs.count() == 2
    assert len({doc.story_link.story_id for doc in docs}) == 2


def test_code_link_without_text_change(source, curator):
    from apps.newsroom.models import Story, UpdateSignal

    item = {
        "title": "Nuovo modello per la traduzione",
        "link": "https://deepmind.google/blog/translate/",
        "description": "Strumenti per la traduzione. Codice",
    }
    fetch_source(source, body_override=rss([item]))
    s = Story.objects.get()
    publish_candidate(s, curator)
    item["description"] = (
        'Strumenti per la traduzione. <a href="https://github.com/esempio/traduzione">Codice</a>'
    )
    fetch_source(source, body_override=rss([item]))
    assert UpdateSignal.objects.filter(story=s, kind="link_codice", resolved_at__isnull=True).exists()
