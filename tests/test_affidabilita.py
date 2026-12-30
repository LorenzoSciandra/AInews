"""Settima iterazione: casi aggiunti accanto alle prove del revisore."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from django.test import Client
from django.utils import timezone

from apps.newsroom import resonance as r
from apps.newsroom.models import Evidence, Story
from apps.newsroom.services import claim_problems, start_draft, validate_revision
from apps.sources.ingest import fetch_source, parse_body, upsert_item
from apps.sources.models import Source
from apps.sources.parsers import ParsedItem

from .conftest import fill_revision, rss
from .test_editorial import candidates  # noqa: F401  (fixture)
from .test_evidenze import payload

pytestmark = pytest.mark.django_db


def test_togliere_dal_modulo_l_ultima_fonte_a_favore_blocca_la_pubblicazione(candidates, curator):  # noqa: F811
    story = candidates[0]
    rev = fill_revision(start_draft(story, curator))
    claim = rev.claims.get()
    claim.kind = "fatto"
    claim.save()
    assert validate_revision(rev, sensitive_ack=True).ok
    only = claim.evidence.get()
    c = Client()
    c.force_login(curator)
    data = payload(story, rev, claim, remove_evidence=[str(only.pk)])
    r_ = c.post(f"/redazione/storia/{story.pk}/modifica/", data)
    assert r_.status_code == 302  # la bozza incompleta si salva
    assert claim.evidence.count() == 0
    errors = validate_revision(rev, sensitive_ack=True).errors
    assert any("non ha evidenze" in e for e in errors)


def _ev(claim, version, role, stance):
    return Evidence.objects.create(claim=claim, document_version=version, role=role, stance=stance)


def test_dichiarazione_interpretazione_e_scenario(candidates, curator):  # noqa: F811
    fetch_source(
        Source.objects.get(slug="latent-space"),
        body_override=rss([{"title": "AI agents in schools", "link": "https://example.org/news"}]),
    )
    newsletter = Story.objects.get(origin_group="Latent Space").primary_document().current_version
    lab = candidates[0].primary_document().current_version
    rev = fill_revision(start_draft(candidates[0], curator))
    claim = rev.claims.get()
    claim.evidence.all().delete()

    claim.kind = "dichiarazione"
    _ev(claim, newsletter, "primaria", "supporta")
    errors, _ = claim_problems(claim, list(claim.evidence.all()))
    assert any("attribuita" in e for e in errors)  # una newsletter da sola non basta per attribuirla
    _ev(claim, lab, "primaria", "supporta")
    assert claim_problems(claim, list(claim.evidence.all())) == ([], [])

    claim.evidence.all().delete()
    claim.kind = "interpretazione"
    _ev(claim, lab, "contestazione", "contesta")
    errors, warnings = claim_problems(claim, list(claim.evidence.all()))
    assert errors and warnings  # le sole contestazioni non fondano nulla, e restano visibili
    _ev(claim, lab, "contesto", "chiarisce")
    errors, warnings = claim_problems(claim, list(claim.evidence.all()))
    assert errors == [] and any("contestata" in w for w in warnings)


def test_ripristino_idempotente(registry):
    source = Source.objects.get(slug="latent-space")
    item = ParsedItem(external_id="a", url="https://latent.space/p/daily", title="AI", summary="prima")
    upsert_item(source, item, None)
    item.summary = "seconda"
    upsert_item(source, item, None)
    item.summary = "prima"
    for _ in range(2):  # A → B → A → A
        doc, version, *_ = upsert_item(source, item, None)
        assert version is None
    doc.refresh_from_db()
    assert doc.versions.count() == 2
    assert doc.current_version.summary == "prima"
    assert len(doc.current_version.metadata["ripristinata"]) == 1


def test_troncamento_dell_estratto_registrato(registry):
    source = Source.objects.get(slug="latent-space")
    long = rss([{"title": "AI", "link": "https://latent.space/p/x", "description": "parola " * 400}])
    short = rss([{"title": "AI", "link": "https://latent.space/p/y", "description": "breve"}])
    assert parse_body(source, long).items[0].metadata.get("estratto_troncato") is True
    assert not parse_body(source, short).items[0].metadata.get("estratto_troncato")


def test_data_solo_giorno_e_orario_preciso():
    day = datetime(2026, 12, 24, tzinfo=UTC)
    precise = datetime(2026, 12, 24, 15, 30, tzinfo=UTC)
    assert r.date_quality(None) == "data del documento assente"
    assert r.date_quality(day).startswith("solo giorno")
    assert r._earliest(day) == day  # tutto il giorno è ammesso
    assert r._earliest(precise) == precise - timedelta(minutes=10)


def test_coda_visibile_e_pagina_misure(candidates, curator, monkeypatch):  # noqa: F811
    monkeypatch.setattr(r._Net, "get_json", Mock(return_value={"hits": []}))
    summary = r.refresh(network=True, limit=1)
    assert summary["misurate"] == 1 and summary["in_coda"] == 1
    c = Client()
    c.force_login(curator)
    page = c.get("/redazione/metriche/").content.decode()
    assert "Coda delle misure di risonanza" in page and "in attesa di misura" in page
    later = r.refresh(now=timezone.now() + timedelta(hours=2), network=True, limit=1)
    assert later["in_coda"] == 0  # la mai misurata passa prima di quella già misurata
