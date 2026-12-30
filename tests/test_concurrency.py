"""Idempotenza con più worker contemporanei (transazioni reali, thread separati)."""

import threading

import httpx
import pytest
from django.core.management import call_command
from django.db import connection

from apps.jobs.models import Job
from apps.jobs.queue import claim, enqueue
from apps.newsroom.models import Story, StoryKey
from apps.sources.ingest import process_items
from apps.sources.models import Document, DocumentVersion, Source
from apps.sources.parsers import parse_xml_feed

from .conftest import public_resolver, rss

pytestmark = pytest.mark.django_db(transaction=True)


def run_in_threads(n, target):
    errors = []
    barrier = threading.Barrier(n)

    def wrapper(i):
        try:
            barrier.wait()
            target(i)
        except Exception as exc:  # pragma: no cover - riportato sotto
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=wrapper, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert not errors, errors


def test_stesso_feed_elaborato_da_quattro_worker_insieme():
    call_command("bootstrap", stdout=open("/dev/null", "w"))
    source = Source.objects.get(slug="deepmind")
    body = rss(
        [
            {
                "title": f"Modello {i} per il ragionamento matematico",
                "link": f"https://deepmind.google/blog/m{i}/",
                "description": "Un modello di AI.",
            }
            for i in range(4)
        ]
    )
    items = parse_xml_feed(body).items

    def work(_):
        process_items(Source.objects.get(pk=source.pk), parse_xml_feed(body).items, None)

    run_in_threads(4, work)
    assert Document.objects.count() == len(items)
    assert DocumentVersion.objects.count() == len(items)
    assert Story.objects.count() == len(items)
    assert StoryKey.objects.values("key").distinct().count() == StoryKey.objects.count()


def test_lock_della_fonte_una_sola_raccolta_alla_volta():
    call_command("bootstrap", stdout=open("/dev/null", "w"))
    source = Source.objects.get(slug="deepmind")
    source.min_request_interval_s = 0
    source.save()
    hits = []

    def handler(request):
        hits.append(str(request.url))
        import time

        time.sleep(0.3)
        return httpx.Response(
            200, content=rss([{"title": "Unico", "link": "https://deepmind.google/blog/u/"}])
        )

    from apps.sources.ingest import fetch_source

    outcomes = []

    def work(_):
        run = fetch_source(
            Source.objects.get(pk=source.pk), transport=httpx.MockTransport(handler), resolver=public_resolver
        )
        outcomes.append(run.outcome)

    run_in_threads(3, work)
    assert sorted(outcomes) == ["saltata", "saltata", "successo"]
    assert len([h for h in hits if not h.endswith("robots.txt")]) == 1
    assert Document.objects.count() == 1


def test_coda_skip_locked_nessun_lavoro_preso_due_volte():
    for i in range(20):
        enqueue("noop", {"i": i}, f"prova:{i}")
    taken = []
    lock = threading.Lock()

    def work(i):
        while True:
            job = claim(f"w{i}")
            if job is None:
                return
            with lock:
                taken.append(job.pk)

    run_in_threads(4, work)
    assert len(taken) == 20 and len(set(taken)) == 20
    assert Job.objects.filter(state=Job.State.RUNNING).count() == 20


def test_accodamento_idempotente_concorrente():
    def work(_):
        enqueue("fetch_source", {"source_id": 1}, "raccolta:x:20261226T1200")

    run_in_threads(6, work)
    assert Job.objects.filter(idempotency_key="raccolta:x:20261226T1200").count() == 1
