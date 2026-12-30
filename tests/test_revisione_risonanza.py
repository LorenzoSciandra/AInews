"""Le 12 prove indipendenti del revisore (docs/revisione/prove_risonanza.py), ora nella suite permanente."""

# ruff: noqa: F811
from datetime import timedelta
from unittest.mock import Mock

import pytest
from django.utils import timezone

from apps.newsroom import resonance as r
from apps.newsroom.models import Evidence, Story
from apps.newsroom.services import EditorialError, publish_revision, set_scores, start_draft
from apps.sources.http import FetchError
from apps.sources.ingest import fetch_source, upsert_item
from apps.sources.models import Document, Signal, Source
from apps.sources.parsers import ParsedItem
from tests.conftest import curator, fill_revision, registry, rss, source, web  # noqa: F401
from tests.test_editorial import candidates as candidates

pytestmark = pytest.mark.django_db


def discussion(url, points=108):
    return {"objectID": "1", "url": url, "points": points, "num_comments": 43}


def test_hn_stessa_release():
    release = "https://github.com/vllm-project/vllm/releases/tag/"
    net = Mock()
    net.get_json.return_value = {"hits": [discussion(release + "v0.28.0")]}
    assert r.hn_signal(net, r.link_key(release + "v0.36.0")) is None


def test_hn_stesso_articolo():
    url = "https://example.org/article"
    net = Mock()
    net.get_json.return_value = {
        "hits": [discussion(url + "-other", 300), discussion(url + "/?utm_source=x", 8)]
    }
    assert r.hn_signal(net, r.link_key(url))["value"] == 8


def test_sospesa_per_bassa_solidita(registry):
    url = "https://example.org/story"
    src = Source.objects.get(slug="hacker-news")
    fetch_source(src, body_override=rss([{"title": "AI agents in schools", "link": url}]))
    story = Story.objects.get(origin_group="Hacker News")
    assert story.solidity == 1 and story.state == Story.State.SUSPENDED
    for slug in ("latent-space", "ai-optimist", "deepmind", "google-research"):
        Document.objects.create(
            source=Source.objects.get(slug=slug), external_id="citation", title="AI", outbound_links=[url]
        )
    r.refresh(network=False)
    story.refresh_from_db()
    assert story.state == Story.State.SUSPENDED
    assert "Molto discussa" in r.profile(story)


def test_contestazione_non_e_conferma(candidates, curator):
    src = Source.objects.get(slug="latent-space")
    fetch_source(
        src, body_override=rss([{"title": "AI agents in schools", "link": "https://example.org/news"}])
    )
    s = Story.objects.get(origin_group="Latent Space")
    set_scores(s, curator, novelty=3, solidity=3, impact=3, utility=3, whys={})
    rev = fill_revision(start_draft(s, curator))
    claim = rev.claims.get()
    claim.text = "Il laboratorio ha rilasciato il modello."
    claim.save()
    with pytest.raises(EditorialError):
        publish_revision(rev, curator, sensitive_ack=True)
    Evidence.objects.create(
        claim=claim,
        document_version=candidates[0].primary_document().current_version,
        locator="Smentita",
        role="contestazione",
        stance="contesta",
    )
    with pytest.raises(EditorialError):
        publish_revision(rev, curator, sensitive_ack=True)


def test_archivio_non_e_eco_recente(candidates):
    story = candidates[0]
    Document.objects.create(
        source=Source.objects.get(slug="latent-space"),
        external_id="old",
        title="Old",
        triage=Document.Triage.ARCHIVE,
        published_at=timezone.now() - timedelta(days=120),
        outbound_links=[story.primary_document().canonical_url],
    )
    r.refresh(network=False)
    story.refresh_from_db()
    assert story.resonance == 0


def test_segnale_scaduto_non_influenza_la_selezione(candidates):
    s = candidates[0]
    Story.objects.filter(pk=s.pk).update(
        entered_queue_at=timezone.now() - timedelta(days=10),
        resonance=4,
        resonance_at=timezone.now() - timedelta(days=4),
    )
    r.refresh(network=False)
    s.refresh_from_db()
    assert r.selection_score(s) == float(s.score_total)


def test_errore_di_rete_non_vuol_dire_ignorata(candidates, monkeypatch):
    s = candidates[0]
    Story.objects.filter(pk=s.pk).update(entered_queue_at=timezone.now() - timedelta(days=2), solidity=4)
    monkeypatch.setattr(r._Net, "get_json", Mock(side_effect=FetchError("timeout", temporary=True)))
    r.refresh(network=True)
    s.refresh_from_db()
    assert "ignorata" not in r.profile(s)


def test_attribuzione_crescita_repo():
    now = timezone.now()
    rows = {}
    for repo, values in [("large", (5000, 5000)), ("fast", (50, 450))]:
        key = "repo:acme/" + repo
        rows[("github", key)] = [
            Signal(
                kind="github",
                key=key,
                value=value,
                measured_at=now - timedelta(days=1 - i),
                details={"stelle": value},
                url="https://github.com/acme/" + repo,
            )
            for i, value in enumerate(values)
        ]
    score, _, details = r.score({}, rows)
    assert score == 2 and details["github"]["al_giorno"] == 400
    assert details["github"]["url"].endswith("/fast")


def test_rimozione_link_esterno(registry):
    source = Source.objects.get(slug="latent-space")
    url = "https://example.org/news"
    item = ParsedItem(
        external_id="a", url="https://latent.space/p/daily", title="AI", summary="abc", links=[url]
    )
    upsert_item(source, item, None)
    item.summary = "correzione"
    item.links = []
    doc, version, _, _ = upsert_item(source, item, None)
    assert version and version.number == 2
    assert url not in doc.outbound_links


def test_indirizzo_lungo_non_interrompe_il_giro(candidates):
    s = candidates[0]
    url = "https://example.org/" + "a" * 350
    Document.objects.filter(pk=s.primary_document().pk).update(canonical_url=url)
    net = Mock()
    net.get_json.return_value = {"hits": [discussion(url)]}
    r.measure_story(s, net)


def test_correzione_titolo_archivio_jmlr(registry):
    from tests.test_riviste import jmlr_feed

    journal = Source.objects.get(slug="jmlr")
    slug = "26-1200"
    fetch_source(journal, body_override=jmlr_feed([("Reti neurali per il clima", slug)]))
    old = journal.documents.get()
    assert old.triage == "archivio" and old.published_at is None
    fetch_source(journal, body_override=jmlr_feed([("Reti neurali per il clima.", slug)]))
    old.refresh_from_db()
    assert old.versions.count() == 2
    assert old.triage == "archivio"


def test_note_fonti_tradotte(registry, client):
    from apps.public.languages import catalog

    missing = {}
    for lang in ("en", "fr", "de", "es"):
        page = client.get(f"/{lang}/fonti/").content.decode()
        assert "Journal of Machine Learning Research" in page
        if "Rivista o collana ad accesso aperto" in page:
            missing[lang] = [
                s.slug
                for s in Source.objects.filter(
                    slug__in=["latent-space", "ai-optimist", "the-batch", "jmlr", "jair", "pmlr"]
                )
                if s.terms_notes not in catalog(lang)
            ]
    assert not missing, missing
