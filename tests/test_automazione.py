"""Dal feed alla pubblicazione locale, con dati sintetici e senza servizi esterni."""

import json
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.jobs.models import Job
from apps.jobs.tasks import task_auto_publish, tick
from apps.newsroom.automation import control, run
from apps.newsroom.models import Automation, ChangeLog, EditionDay, PublicationEvent, Story, Topic
from apps.newsroom.services import resume_story, suspend_story
from apps.sources.ingest import parse_body, process_items
from apps.sources.models import FetchRun, Source
from tests.conftest import atom_arxiv, rss

pytestmark = pytest.mark.django_db


def ingest(slug, body, trigger="scheduler"):
    src = Source.objects.get(slug=slug)
    src.last_success_at = timezone.now()
    src.auto_publish = True
    src.save()
    fetch = FetchRun.objects.create(
        source=src, trigger=trigger, outcome="successo", finished_at=timezone.now()
    )
    process_items(src, parse_body(src, body).items, fetch)
    return Story.objects.filter(story_documents__document__source=src).latest("pk")


def release(tag="v1.1.0", **kw):
    event = {
        "tag_name": tag,
        "published_at": (timezone.now() - timedelta(hours=1)).isoformat(),
        "html_url": f"https://github.com/vllm-project/vllm/releases/tag/{tag}",
        "body": "New models, KV cache and performance improvements.",
        **kw,
    }
    return ingest("github-vllm", json.dumps([event]).encode())


@pytest.fixture
def auto(registry, settings):
    settings.AINEWS = {**settings.AINEWS, "AUTO_PUBLISH_ENABLED": True, "AUTO_PUBLISH_HOURS": 2}


def test_reale_da_api_a_sito_e_ritiro(auto, curator, client):
    s = release()
    v = s.primary_document().current_version
    assert run(preview=True)["selezionate"][0]["versione"] == v.pk
    assert not Automation.objects.exists()
    assert s.revisions.get().in_breve == ""
    assert run()["selezionate"][0]["id"] == s.pk
    s.refresh_from_db()
    r = s.published_revision
    assert r.automatic and not r.author_id and not r.reviewer_id and not r.sensitive_checked
    assert r.claims.get().evidence.get().document_version == v
    assert ChangeLog.objects.filter(story=s, action="pubblicazione_automatica").exists()
    assert PublicationEvent.objects.filter(revision=r).count() == 3
    for url in ("/", s.get_absolute_url(), "/feed.xml"):
        assert "Scheda automatica" in client.get(url).content.decode()
    assert run(now=timezone.now() + timedelta(hours=3))["selezionate"] == []
    assert s.revisions.count() == 1
    suspend_story(s, curator, "Da verificare")
    assert client.get(s.get_absolute_url()).status_code == 404
    assert s.slug not in client.get("/feed.xml").content.decode()
    resume_story(s, curator)
    assert client.get(s.get_absolute_url()).status_code == 200


@pytest.mark.parametrize(
    "reason",
    [
        "manual",
        "source",
        "origin",
        "old",
        "sensitive",
        "stale",
        "offline",
        "changed",
        "signal",
        "prerelease",
        "bad_url",
        "blocked",
        "closed",
        "backfill",
        "low",
        "scope",
    ],
)
def test_non_pubblica(auto, reason, curator):
    s = release(prerelease=reason == "prerelease")
    r = s.revisions.get()
    d = s.primary_document()
    src = d.source
    if reason == "manual":
        r.capire = "La mia bozza"
        r.save()
    if reason == "source":
        src.auto_publish = False
    if reason == "origin":
        src.url = "https://example.org/feed"
    if reason == "old":
        d.published_at -= timedelta(days=7)
    if reason == "sensitive":
        s.topics.add(Topic.objects.filter(sensitive=True).first())
    if reason == "stale":
        src.last_success_at -= timedelta(hours=25)
    if reason == "offline":
        FetchRun.objects.update(trigger="offline")
    if reason == "changed":
        release(body="Different release notes with many more changes")
    if reason == "signal":
        s.signals.create(kind="nuova_versione", detail="Cambiato")
    if reason == "bad_url":
        d.canonical_url = "https://example.org/page"
    if reason == "blocked":
        src.terms_status = "non_consentito"
    if reason == "closed":
        EditionDay.objects.create(day=timezone.localdate(), closed_at=timezone.now())
    if reason == "backfill":
        s.is_backfill = True
    if reason == "low":
        s.solidity = 1
    if reason == "scope":
        s.collection = "sintetico"
    if reason != "changed":
        src.save()
        d.save()
        s.save()
    run()
    assert not Story.objects.public().exists()
    r.refresh_from_db()
    assert r.state == "bozza" and not r.in_breve
    if reason == "manual":
        assert r.capire == "La mia bozza"


def test_interruttori_e_cadenza(auto, settings, curator, client):
    s = release()
    now = timezone.now()
    url = reverse("console:automation")
    assert client.post(url, {"hours": 1, "mode": "pause"}).status_code == 302
    assert not Automation.objects.exists()
    client.force_login(curator)
    assert client.get(url).status_code == 405
    tick(now)
    tick(now)
    assert Job.objects.filter(kind="auto_publish").count() == 1
    client.post(url, {"hours": 7, "mode": "pause"})
    assert control().paused
    task_auto_publish({})
    assert not Story.objects.public().exists()
    client.post(url, {"hours": 0, "mode": "enable"})
    assert control().paused
    client.post(url, {"hours": 7, "mode": "enable"})
    settings.AINEWS["AUTO_PUBLISH_ENABLED"] = False
    assert "pausa" in run()["stato"]
    settings.AINEWS["AUTO_PUBLISH_ENABLED"] = True
    assert task_auto_publish({})["selezionate"][0]["id"] == s.pk
    assert "dovuta" in run(now=now + timedelta(hours=6))["stato"]
    assert run(now=now + timedelta(hours=8))["stato"] == "completata"
    assert "Schede automatiche recenti" in client.get(reverse("console:queue")).content.decode()


def test_limite_origine_anche_tra_giri(auto):
    for i in range(3):
        release(tag=f"v2.{i}.0")
    assert len(run()["selezionate"]) == 2
    assert not run(now=timezone.now() + timedelta(hours=3))["selezionate"]


def test_preprint_non_presentato_come_conferma(auto):
    data = atom_arxiv(
        [
            dict(
                id="2612.11111v1",
                title="Benchmark evaluation for language models",
                summary="A benchmark evaluation for language models.",
            )
        ]
    )
    s = ingest("arxiv-ricerca-lean", data)
    assert run()["selezionate"]
    s.refresh_from_db()
    assert s.evidence_status == "preprint" and "Preprint" in s.published_revision.title


def test_feed_annuncio(auto):
    data = rss(
        [
            dict(
                title="Introducing a new benchmark for language models",
                link="https://deepmind.google/blog/models/",
                description="Benchmark for language models with evaluation numbers.",
            )
        ]
    )
    s = ingest("deepmind", data)
    assert run()["selezionate"]
    s.refresh_from_db()
    assert s.evidence_status == "dichiarazione" and "indipendente" in s.published_revision.uncertain


def test_ritiro_fonte_sospende_scheda_automatica(auto, client):
    data = dict(
        title="Introducing a new benchmark for language models",
        link="https://deepmind.google/blog/models/",
        description="Benchmark for language models with evaluation numbers.",
    )
    story = ingest("deepmind", rss([data]))
    run()
    assert client.get(story.get_absolute_url()).status_code == 200
    ingest("deepmind", rss([{**data, "title": "[Withdrawn] " + data["title"]}]))
    story.refresh_from_db()
    assert story.state == "sospesa" and story.needs_attention
    assert client.get(story.get_absolute_url()).status_code == 404
    assert story.slug not in client.get("/feed.xml").content.decode()


def test_conferma_umana_non_simulata_e_niente_firma_umana(auto, settings, client):
    settings.EDITOR_NAME = "Ada Esempio"
    story = release()
    run()
    page = client.get(story.get_absolute_url()).content.decode()
    assert "Ada Esempio" not in page
    assert "Scheda automatica" in page


@pytest.mark.django_db(transaction=True)
def test_quattro_worker_pubblicano_la_stessa_storia_una_volta(auto):
    from tests.test_concurrency import run_in_threads

    story = release()
    reports = []
    run_in_threads(4, lambda _: reports.append(run()))
    assert len(reports) == 4
    assert sum(r["stato"] == "completata" for r in reports) == 1
    assert story.revisions.filter(state="pubblicata").count() == 1
    assert story.log.filter(action="pubblicazione_automatica").count() == 1
    assert PublicationEvent.objects.filter(revision__story=story).count() == 3


def test_due_cicli_senza_intervento_umano(auto):
    from apps.jobs.queue import run_one

    now = timezone.now()
    first = release()
    # Le raccolte sono già avvenute in questa simulazione.
    Source.objects.filter(status="attiva").update(last_success_at=now, next_due_at=now + timedelta(hours=4))
    tick(now)
    assert run_one("giornale", kinds=["auto_publish"])
    assert Story.objects.public().get() == first
    second = release("v1.2.0")
    tick(now + timedelta(minutes=55))
    assert Job.objects.filter(kind="auto_publish").count() == 1
    from time_machine import travel

    with travel(now + timedelta(hours=2, minutes=5)):
        tick(timezone.now())
        assert run_one("giornale", kinds=["auto_publish"])
        assert Job.objects.filter(kind="auto_publish", state=Job.State.DONE).count() == 2
        assert set(Story.objects.public()) == {first, second}
