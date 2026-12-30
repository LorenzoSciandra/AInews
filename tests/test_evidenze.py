"""Il percorso dal modulo di redazione: più evidenze per affermazione, ruolo e posizione coerenti."""

import pytest
from django.test import Client

from apps.newsroom.models import Story, StoryDocument
from apps.newsroom.services import (
    EditorialError,
    publish_revision,
    set_scores,
    start_draft,
    validate_revision,
)
from apps.sources.ingest import fetch_source
from apps.sources.models import Source

from .conftest import fill_revision, rss
from .test_editorial import candidates  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db


def payload(story, rev, claim, **evidence):
    data = {
        "save": "1",
        "kind": rev.kind,
        "title": rev.title,
        "dek": rev.dek,
        "what_changed": rev.what_changed,
        "why_it_matters": rev.why_it_matters,
        "uncertain": rev.uncertain,
        "in_breve": rev.in_breve,
        "capire": rev.capire,
        "tecnico": rev.tecnico,
        "next_step_text": "",
        "next_step_url": "",
        "change_summary": "",
        "correction_note": "",
        "chart_key": "",
        "importance": "evidenza",
        "event_date": "2026-12-26",
        "format": "annuncio",
        "evidence_status": "dichiarazione",
        "sector": "",
        "geo": "globale",
        "topics": list(story.topics.values_list("pk", flat=True)),
        "claims-TOTAL_FORMS": "1",
        "claims-INITIAL_FORMS": "1",
        "claims-MIN_NUM_FORMS": "0",
        "claims-MAX_NUM_FORMS": "1000",
        "claims-0-id": str(claim.pk),
        "claims-0-revision": str(rev.pk),
        "claims-0-order": "1",
        "claims-0-text": claim.text,
        "claims-0-kind": claim.kind,
        "claims-0-value": "",
        "claims-0-unit": "",
        "claims-0-protocol": "",
    }
    data.update({f"claims-0-{k}": v for k, v in evidence.items()})
    return data


def test_smentita_dal_modulo_non_sblocca_e_resta_visibile(candidates, curator):  # noqa: F811
    fetch_source(
        Source.objects.get(slug="latent-space"),
        body_override=rss([{"title": "AI agents in schools", "link": "https://example.org/news"}]),
    )
    story = Story.objects.get(origin_group="Latent Space")
    set_scores(story, curator, novelty=3, solidity=3, impact=3, utility=3, whys={})
    rev = fill_revision(start_draft(story, curator))
    claim = rev.claims.get()
    claim.text = "Il laboratorio ha rilasciato il modello."
    claim.save()
    first = claim.evidence.get()
    other = candidates[0].primary_document().current_version
    support = candidates[1].primary_document().current_version
    # Il curatore collega alla storia una smentita e una fonte originale (solo i documenti collegati si scelgono).
    for version, role in ((other, "contestazione"), (support, "conferma")):
        StoryDocument.objects.filter(document=version.document).delete()
        StoryDocument.objects.create(story=story, document=version.document, role=role)
    c = Client()
    c.force_login(curator)
    url = f"/redazione/storia/{story.pk}/modifica/"

    # Incoerente: una contestazione che «supporta» viene rifiutata dal modulo.
    bad = payload(
        story,
        rev,
        claim,
        document_version=other.pk,
        evidence_role="contestazione",
        evidence_stance="supporta",
    )
    r = c.post(url, bad)
    assert r.status_code == 200 and "non sono coerenti" in r.content.decode()
    assert claim.evidence.count() == 1

    # La smentita si aggiunge: non sostituisce la prima evidenza.
    r = c.post(url, payload(story, rev, claim, document_version=other.pk, evidence_role="contestazione"))
    assert r.status_code == 302
    roles = sorted(claim.evidence.values_list("role", "stance"))
    assert ("contestazione", "contesta") in roles and claim.evidence.filter(pk=first.pk).exists()
    page = c.get(url).content.decode()
    assert "Contestazione, contesta" in page and "evidenze collegate" in page.lower()

    assert any(
        "Una smentita non è una conferma" in e for e in validate_revision(rev, sensitive_ack=True).errors
    )
    with pytest.raises(EditorialError):
        publish_revision(rev, curator, sensitive_ack=True)

    # Una fonte originale che sostiene l'affermazione la sblocca; la smentita resta e viene segnalata.
    r = c.post(url, payload(story, rev, claim, document_version=support.pk, evidence_role="primaria"))
    assert r.status_code == 302
    v = validate_revision(rev, sensitive_ack=True)
    assert not any("smentita" in e for e in v.errors)
    assert any("contestata" in w for w in v.warnings)
    assert claim.evidence.count() == 3 and claim.evidence.filter(stance="contesta").exists()
