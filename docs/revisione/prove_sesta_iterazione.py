"""Verifiche aggiuntive per la sesta iterazione. Solo database di test e rete simulata.

Esecuzione esplicita con python -m pytest docs/revisione/prove_sesta_iterazione.py
Le aspettative proposte per cronologia e copertura sono discusse nella revisione.
"""

# ruff: noqa: F811
from datetime import timedelta
from unittest.mock import Mock

import pytest
from django.utils import timezone

from apps.newsroom import resonance as r
from apps.newsroom.measure import signal_matches
from apps.newsroom.models import Story, StoryDocument
from apps.newsroom.services import EditorialError, publish_revision, start_draft
from apps.sources.ingest import process_items, upsert_item
from apps.sources.models import Document, Signal, Source
from apps.sources.parsers import ParsedItem
from tests.conftest import curator, fill_revision, registry, rss, source, web  # noqa: F401
from tests.test_editorial import candidates as candidates
from tests.test_evidenze import payload

pytestmark = pytest.mark.django_db


def test_fatto_con_sola_contestazione_dal_modulo(candidates, curator, client):
    story = candidates[0]
    rev = fill_revision(start_draft(story, curator))
    claim = rev.claims.get()
    claim.text = "Il laboratorio ha rilasciato il modello."
    claim.kind = "fatto"
    client.force_login(curator)
    data = payload(
        story,
        rev,
        claim,
        document_version=claim.evidence.get().document_version_id,
        evidence_role="contestazione",
        evidence_stance="contesta",
    )
    response = client.post(f"/redazione/storia/{story.pk}/modifica/", data)
    assert response.status_code == 302
    rev.refresh_from_db()
    claim.refresh_from_db()
    assert claim.kind == "fatto" and claim.evidence.get().stance == "contesta"
    with pytest.raises(EditorialError):
        publish_revision(rev, curator, sensitive_ack=True)


def hn_row(doc, when, url=None):
    url = url or doc.canonical_url
    return Signal.objects.create(
        document=doc,
        key=r.link_key(url),
        kind="hn",
        value=240,
        details={"punti": 240, "url_trovato": url, "creata_il": when.isoformat()},
        url="https://news.ycombinator.com/item?id=1",
        measured_at=when,
    )


@pytest.mark.parametrize("network", [False, True], ids=["solo_eco", "nessun_riscontro"])
def test_scadenza_del_dato_dopo_ricalcolo(candidates, monkeypatch, network):
    s = candidates[0]
    now = timezone.now()
    Story.objects.filter(pk=s.pk).update(entered_queue_at=now - timedelta(days=2))
    doc = s.primary_document()
    Document.objects.filter(pk=doc.pk).update(published_at=now - timedelta(days=2))
    hn_row(doc, now - timedelta(hours=36))
    monkeypatch.setattr(r._Net, "get_json", Mock(return_value={"hits": []}))
    assert r.refresh(now=now, network=network)["errori"] == 0
    s.refresh_from_db()
    if network:
        assert s.resonance_details["esiti"]["hn"] == r.NONE
    assert r.selection_score(s, now) == float(s.score_total)


def test_segnale_sotto_soglia(candidates, monkeypatch):
    s = candidates[0]
    now = timezone.now()
    Story.objects.filter(pk=s.pk).update(entered_queue_at=now - timedelta(days=2), solidity=3)
    hit = {
        "objectID": "1",
        "url": s.primary_document().canonical_url,
        "points": 29,
        "num_comments": 8,
        "created_at": now.isoformat(),
        "created_at_i": int(now.timestamp()),
    }
    monkeypatch.setattr(r._Net, "get_json", Mock(return_value={"hits": [hit]}))
    r.refresh(now=now, network=True)
    s.refresh_from_db()
    assert s.resonance_details["esiti"]["hn"] == r.FOUND and s.resonance == 0
    assert "Nessuna ripresa o discussione" not in s.resonance_why and "ignorata" not in r.profile(s), (
        s.resonance_why,
        r.profile(s),
    )


def test_link_rimosso_senza_cambiare_testo(registry):
    source = Source.objects.get(slug="latent-space")
    url = "https://example.org/news"
    item = ParsedItem(
        external_id="a", url="https://latent.space/p/daily", title="AI", summary="abc", links=[url]
    )
    upsert_item(source, item, None)
    assert r.link_key(url) in r.build_echo_index()
    item.links = []
    upsert_item(source, item, None)
    assert r.link_key(url) not in r.build_echo_index()


def test_ripristino_di_una_versione_precedente(registry):
    source = Source.objects.get(slug="latent-space")
    item = ParsedItem(external_id="a", url="https://latent.space/p/daily", title="AI", summary="prima")
    upsert_item(source, item, None)
    item.summary = "seconda"
    item.links = ["https://example.org/news"]
    upsert_item(source, item, None)
    item.summary = "prima"
    item.links = []
    doc, *_ = upsert_item(source, item, None)
    doc.refresh_from_db()
    assert (doc.current_version.summary, doc.outbound_links) == ("prima", [])


@pytest.mark.parametrize(
    ("prima", "dopo"), [("Delta +12%", "Delta -12%"), ("Accuratezza 90%", "Accuratezza 10%")]
)
def test_correzione_numerica_archivio(registry, prima, dopo):
    journal = Source.objects.get(slug="jmlr")
    item = ParsedItem(
        external_id="26-0900",
        url="https://jmlr.org/papers/v27/26-0900.html",
        title="Valutazione dei modelli AI",
        summary=prima,
    )
    process_items(journal, [item], None)
    assert journal.documents.get().triage == "archivio"
    item.summary = dopo
    process_items(journal, [item], None)
    doc = journal.documents.get()
    assert doc.versions.count() == 2
    assert doc.triage != "archivio"


def test_contesto_non_e_una_citazione(candidates):
    s = candidates[0]
    doc = Document.objects.create(
        source=Source.objects.get(slug="latent-space"),
        external_id="context",
        title="Glossario dell'IA",
        canonical_url="https://latent.space/p/glossario",
    )
    StoryDocument.objects.create(story=s, document=doc, role="contesto")
    assert r.echo_groups(*r.story_keys(s), r.build_echo_index()) == {}


def test_verifica_indipendente_della_chiave(candidates):
    doc = candidates[0].primary_document()
    wrong = "https://example.org/unrelated"
    assert r.link_key(wrong) not in r.identity_keys(doc)
    hn_row(doc, timezone.now(), wrong)
    assert signal_matches()["giudizi"].get("hn:verificata", 0) == 0


def test_discussione_precedente_di_dodici_ore():
    now = timezone.now()
    before = now - timedelta(hours=12)
    url = "https://example.org/news"
    net = Mock()
    net.get_json.return_value = {
        "hits": [
            {
                "objectID": "1",
                "url": url,
                "points": 200,
                "created_at": before.isoformat(),
                "created_at_i": int(before.timestamp()),
            }
        ]
    }
    assert r.hn_signal(net, r.link_key(url), not_before=now) is None


@pytest.mark.parametrize("totale", [2, 4])
def test_copertura_delle_storie_mai_misurate(candidates, monkeypatch, totale):
    now = timezone.now()
    monkeypatch.setattr(r._Net, "get_json", Mock(return_value={"hits": []}))
    Story.objects.filter(pk=candidates[0].pk).update(entered_queue_at=now - timedelta(days=1))
    for i in range(2, totale):
        doc = Document.objects.create(
            source=candidates[1].primary_document().source,
            external_id=f"new{i}",
            title=f"AI {i}",
            canonical_url=f"https://example.org/new{i}",
        )
        story = Story.objects.create(
            slug=f"new-{i}", working_title=doc.title, entered_queue_at=now - timedelta(hours=i)
        )
        StoryDocument.objects.create(story=story, document=doc, role="originale")
        candidates.append(story)
    for hours in [0, 2, 4, 6, 8, 10, 12]:
        assert r.refresh(now=now + timedelta(hours=hours), network=True, limit=1)["errori"] == 0
    for s in candidates:
        s.refresh_from_db()
        assert s.resonance_details["misura"] == "completa"


def test_arxiv_indicato_solo_come_parametro():
    original = "https://arxiv.org/abs/2501.12345"
    other = "https://example.org/article?ref=" + original
    assert r.link_key(original) == "arxiv:2501.12345"
    assert r.link_key(other) != r.link_key(original)


def test_riscontro_fresco_mantiene_il_bonus(candidates, monkeypatch):
    s = candidates[0]
    now = timezone.now()
    hit = {
        "objectID": "2",
        "url": s.primary_document().canonical_url,
        "points": 240,
        "num_comments": 42,
        "created_at": now.isoformat(),
        "created_at_i": int(now.timestamp()),
    }
    monkeypatch.setattr(r._Net, "get_json", Mock(return_value={"hits": [hit]}))
    assert r.refresh(now=now, network=True)["errori"] == 0
    s.refresh_from_db()
    assert s.resonance_details["esiti"]["hn"] == r.FOUND
    assert r.selection_score(s, now) > float(s.score_total)
