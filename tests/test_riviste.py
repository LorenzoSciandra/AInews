"""Riviste e atti di conferenza: revisione paritaria, feed senza data, volumi PMLR, fonti che rifiutano i bot."""

import httpx
import pytest

from apps.newsroom.models import Story
from apps.sources.ingest import fetch_source
from apps.sources.models import Document, Source

from .conftest import public_resolver

pytestmark = pytest.mark.django_db


def jmlr_feed(items: list[tuple[str, str]]) -> bytes:
    """Come il feed reale di JMLR: la data è solo l'anno."""
    body = "".join(
        f"<item><title>\n{t}\n</title><link>\nhttp://jmlr.org/papers/v27/{slug}.html\n</link>"
        f"<pubDate>2026</pubDate><author>Ada Rossi</author>"
        f"<description>Un metodo di apprendimento automatico per {t.lower()}. "
        + "Dettagli. " * 200
        + "</description></item>"
        for t, slug in items
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>JMLR</title>'
        f"<link>http://www.jmlr.org</link>{body}</channel></rss>"
    ).encode()


def prepare(slug: str) -> Source:
    s = Source.objects.get(slug=slug)
    s.min_request_interval_s = 0
    s.save()
    return s


def test_registro_di_riviste_e_conferenze(registry):
    for slug in ["jmlr", "jair", "pmlr"]:
        s = Source.objects.get(slug=slug)
        assert s.status == "attiva" and s.role == "ricerca" and s.excerpt_chars == 600
    nature = Source.objects.get(slug="nature-machine-intelligence")
    assert nature.status == "candidata" and "503" in nature.terms_notes
    assert "verifica anti-bot" in Source.objects.get(slug="openreview").terms_notes
    assert Source.objects.get(slug="acl-anthology").status == "manuale"


def test_jmlr_arretrato_in_archivio_poi_novita_con_revisione_paritaria(registry, web):
    jmlr = prepare("jmlr")
    old = [(f"Vecchio lavoro {i}", f"26-{i:04d}") for i in range(6)]
    web.add(jmlr.url, httpx.Response(200, content=jmlr_feed(old)))
    fetch_source(jmlr, transport=web.transport, resolver=public_resolver)
    docs = Document.objects.filter(source=jmlr)
    assert docs.count() == 6
    assert set(docs.values_list("triage", flat=True)) == {"archivio"}  # l'arretrato non inonda la coda
    assert docs.first().triage_reason.startswith("Senza data e già presente alla prima raccolta")
    assert all(len(d.current_version.summary) <= 600 for d in docs)

    web.add(
        jmlr.url, httpx.Response(200, content=jmlr_feed([("Reti neurali per la logistica", "26-9999"), *old]))
    )
    jmlr.refresh_from_db()
    jmlr.next_due_at = None
    jmlr.save()
    fetch_source(jmlr, transport=web.transport, resolver=public_resolver)
    story = Story.objects.get(working_title__icontains="logistica")
    assert story.format == "paper" and story.evidence_status == "revisione_paritaria"
    assert story.solidity == 3 and "revisione paritaria" in story.solidity_why
    rev = story.revisions.first()
    claim = rev.claims.first() if rev else None
    if claim:
        assert "dopo revisione paritaria" in claim.text


def test_pmlr_volume_con_nome_della_conferenza(registry, web):
    pmlr = prepare("pmlr")
    feed = (
        b'<?xml version="1.0"?><rss version="2.0"><channel><title>PMLR</title>'
        b"<item><title>v1</title><description>Gaussian Processes in Practice</description>"
        b"<link>https://proceedings.mlr.press/v1</link><guid>https://proceedings.mlr.press/v1</guid></item>"
        b"</channel></rss>"
    )
    web.add(pmlr.url, httpx.Response(200, content=feed))
    fetch_source(pmlr, transport=web.transport, resolver=public_resolver)
    feed2 = feed.replace(
        b"<item>",
        b"<item><title>v362</title><description>Proceedings of the 43rd International Conference on Machine "
        b"Learning</description><link>https://proceedings.mlr.press/v362</link>"
        b"<guid>https://proceedings.mlr.press/v362</guid></item><item>",
        1,
    )
    web.add(pmlr.url, httpx.Response(200, content=feed2))
    pmlr.refresh_from_db()
    pmlr.next_due_at = None
    pmlr.save()
    fetch_source(pmlr, transport=web.transport, resolver=public_resolver)
    doc = Document.objects.get(source=pmlr, external_id__endswith="v362")
    assert doc.kind == "atti"
    assert doc.title == "Proceedings of the 43rd International Conference on Machine Learning (PMLR v362)"
    story = doc.story_link.story
    # Un volume attesta la pubblicazione, non la valutazione di un singolo lavoro.
    assert story.novelty == 2 and story.solidity == 2 and story.evidence_status == "atti"
