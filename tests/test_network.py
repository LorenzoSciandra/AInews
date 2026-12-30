"""Prova di rete separata: contatta davvero le fonti attive. Si esegue con `pytest -m network`.

Rispetta robots.txt, i limiti per host e le condizioni del registro, come la raccolta normale.
"""

import pytest
from django.core.management import call_command

from apps.sources.ingest import fetch_source
from apps.sources.models import FetchRun, Source

pytestmark = [pytest.mark.network, pytest.mark.django_db]
OK = {FetchRun.Outcome.SUCCESS, FetchRun.Outcome.EMPTY, FetchRun.Outcome.NOT_MODIFIED}


@pytest.fixture(scope="module")
def django_db_setup(django_db_setup, django_db_blocker):
    with django_db_blocker.unblock():
        call_command("bootstrap", stdout=open("/dev/null", "w"))


@pytest.mark.parametrize(
    "slug",
    [
        "arxiv-rss",
        "arxiv-ricerca-lean",
        "arxiv-ricerca-lavoro",
        "github-lean4",
        "github-transformers",
        "github-vllm",
        "github-pytorch",
        "lex-fridman",
        "hacker-news",
        "deepmind",
        "google-research",
        "huggingface-blog",
        "agid",
        "istat",
        "theconversation-ai",
    ],
)
def test_fonte_attiva_raggiungibile_e_leggibile(slug):
    source = Source.objects.get(slug=slug)
    assert source.status == Source.Status.ACTIVE
    run = fetch_source(source, trigger="prova_di_rete")
    assert run.outcome in OK, f"{slug}: {run.outcome} {run.error}"
    if slug != "arxiv-rss":  # nei giorni senza annunci arXiv pubblica un feed valido ma vuoto
        assert run.items_found > 0, f"{slug}: nessun elemento"
    # Seconda raccolta subito dopo: nessun duplicato.
    source.refresh_from_db()
    source.next_due_at = None
    again = fetch_source(source, trigger="prova_di_rete")
    assert again.outcome in OK and again.items_new == 0
