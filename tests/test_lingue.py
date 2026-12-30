import json
import re
from datetime import timedelta
from xml.etree import ElementTree as ET

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.newsroom.models import Story
from apps.newsroom.pipeline import is_relevant
from apps.newsroom.services import publish_revision, start_draft, validate_revision
from apps.public.languages import available_languages
from apps.sources.ingest import fetch_source
from apps.sources.models import Source
from apps.sources.robots import _parser_for

from .conftest import rss

pytestmark = pytest.mark.django_db


@pytest.fixture
def article(registry):
    call_command("load_demo", verbosity=0)
    return Story.objects.public().get(slug="alphaproof-imo-2024-argento")


def test_preferenza_url_e_browser(client):
    client.defaults["HTTP_ACCEPT_LANGUAGE"] = "ja-JP,fr-CA;q=0.9,de;q=0.3"
    res = client.get("/?finestra=settimana")
    assert res.status_code == 302 and res.url == "/fr/?finestra=settimana"
    assert "Accept-Language" in res["Vary"] and "Cookie" in res["Vary"]
    res = client.post("/lingua/", {"language": "it", "next": "/fr/esplora/?tema=ricerca&tema=benchmark"})
    assert res.url == "/esplora/?tema=ricerca&tema=benchmark"
    assert client.get("/")["Content-Language"] == "it"
    assert client.get("/de/impara/").content.count(b'name="language" value="es"') == 1
    for code in ["fr", "de", "es", "en"]:
        page = client.get(f"/{code}/")
        assert page["Content-Language"] == code
        assert f'href="/{code}/impara/"' in page.content.decode()
    for bad in ["//other.invalid", "/en//other.invalid", "https://other.invalid"]:
        assert client.post("/lingua/", {"language": "it", "next": bad}).status_code == 400
    assert client.post("/lingua/", {"language": "invalid", "next": "/"}).status_code == 400


def test_alternate_canonical_jsonld(client, article, settings):
    settings.SITE_URL = "https://example.org"
    path = article.get_absolute_url()
    assert len(available_languages(article.published_revision)) == 5
    for code, _ in settings.LANGUAGES:
        url = path if code == "it" else "/" + code + path
        html = client.get(url + "?livello=tecnico").content.decode()
        assert html.count('hreflang="') == 6
        assert f'rel="canonical" href="https://example.org{url}"' in html
        ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html)[1])
        assert ld["inLanguage"] == code and ld["url"] == "https://example.org" + url
        assert ld["@type"] == "Article"
    for url in ["/de/salvati/", "/en/esplora/?q=abc", "/storia/esempio-sintetico-modello-davvero-migliore/"]:
        assert 'content="noindex,follow"' in client.get(url).content.decode()
    assert "noindex" in client.get("/redazione/")["X-Robots-Tag"]


def test_sitemap_finestra_e_nuova_revisione(client, article, curator):
    path = article.get_absolute_url()
    body = client.get("/sitemap.xml").content.decode()
    assert "esempio-sintetico" not in body and "/de/storia/alphaproof" in body
    assert "alphaproof" not in client.get("/news-sitemap.xml").content.decode()
    article.collection = "attualita"
    article.is_backfill = False
    article.first_published_at = timezone.now()
    article.save()
    root = ET.fromstring(client.get("/news-sitemap.xml").content)
    assert len(root.findall(".//{*}publication_date")) == 5
    rev = start_draft(article, curator, kind="minore")
    rev.short_title = ""
    rev.change_summary = "Correzione del titolo"
    rev.title = "Test </script><script>unexpected</script>"
    rev.save()
    publish_revision(rev, curator, sensitive_ack=True)
    article.refresh_from_db()
    assert len(ET.fromstring(client.get("/news-sitemap.xml").content)) == 1
    assert 'content="noindex,follow"' in client.get("/en" + path).content.decode()
    html = client.get(path).content.decode()
    assert "</script><script>unexpected" not in html
    assert '"@type": "NewsArticle"' in html
    article.first_published_at -= timedelta(days=3)
    article.save()
    assert "alphaproof" not in client.get("/news-sitemap.xml").content.decode()


def test_raccolta_con_verifica(registry):
    parser = _parser_for("User-agent: *\nDisallow: /r?\nDisallow: /private")
    assert parser.can_fetch("bot", "https://news.ycombinator.com/rss")
    assert not parser.can_fetch("bot", "https://news.ycombinator.com/r?id=2")
    assert not parser.can_fetch("bot", "https://news.ycombinator.com/private")
    source = Source.objects.get(slug="hacker-news")
    assert not is_relevant(source, "A new camera")[0]
    assert is_relevant(source, "AI agent for machine learning")[0]
    fetch_source(
        source,
        body_override=rss(
            [{"title": "LLM AI agent", "link": "https://example.org/1", "description": "text"}]
        ),
    )
    story = Story.objects.get(origin_group="Hacker News")
    assert story.state == Story.State.SUSPENDED
    assert story.story_documents.get().role == "contesto"
    assert any("segnalazione" in err for err in validate_revision(story.revisions.get()).errors)
    assert (
        not Source.objects.filter(slug__in=["youtube-lex", "linkedin-huggingface", "reddit-machinelearning"])
        .exclude(status="manuale")
        .exists()
    )


def test_quota_segnalazioni_sospese(registry):
    source = Source.objects.get(slug="hacker-news")
    items = [
        {"title": "AI " + s, "link": "https://example.org/" + s, "guid": s}
        for s in ("banking", "translation", "driving")
    ]
    run = fetch_source(source, body_override=rss(items))
    assert run.candidates_created == 2
    assert source.documents.filter(triage="rinviato").count() == 1
