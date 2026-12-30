"""Strumenti comuni alle prove: registro caricato, curatore, feed costruiti a mano, rete simulata."""

from __future__ import annotations

from datetime import UTC, timedelta
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

import httpx
import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "snapshot-2026-12-26"
PUBLIC_IP = "93.184.216.34"


def public_resolver(host: str, port: int) -> list[str]:
    """Risolutore finto: ogni host è pubblico, tranne quelli dichiaratamente interni."""
    if host in {"interno.example", "localhost"}:
        return ["127.0.0.1"]
    if host == "rete-privata.example":
        return ["10.0.0.7"]
    return [PUBLIC_IP]


def _iso(dt) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def rss(items: list[dict], title: str = "Feed di prova") -> bytes:
    """Costruisce un RSS 2.0. Ogni elemento: title, link, description, guid, date (datetime)."""
    parts = [
        f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{escape(title)}</title>'
    ]
    for it in items:
        date = it.get("date") or timezone.now() - timedelta(
            hours=1
        )  # notizie fresche rispetto all'orologio (anche simulato)
        parts.append(
            "<item>"
            f"<title>{escape(it['title'])}</title>"
            f"<link>{escape(it['link'])}</link>"
            f"<guid>{escape(it.get('guid', it['link']))}</guid>"
            f"<description>{escape(it.get('description', ''))}</description>"
            f"<pubDate>{format_datetime(date)}</pubDate>"
            "</item>"
        )
    parts.append("</channel></rss>")
    return "".join(parts).encode()


def atom_arxiv(entries: list[dict]) -> bytes:
    """Risposta in stile API arXiv. Ogni voce: id (es. 2612.00001v2), title, summary, updated."""
    out = [
        '<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>arXiv</title>'
    ]
    for e in entries:
        out.append(
            "<entry>"
            f"<id>http://arxiv.org/abs/{e['id']}</id>"
            f"<title>{escape(e['title'])}</title>"
            f"<summary>{escape(e['summary'])}</summary>"
            f"<updated>{e.get('updated', _iso(timezone.now() - timedelta(hours=1)))}</updated>"
            f"<published>{e.get('published', _iso(timezone.now() - timedelta(days=1)))}</published>"
            "<author><name>Ada Rossi</name></author>"
            f'<link href="http://arxiv.org/abs/{e["id"]}" rel="alternate" type="text/html"/>'
            "</entry>"
        )
    out.append("</feed>")
    return "".join(out).encode()


class FakeWeb:
    """Trasporto httpx programmabile: risposte per URL, contatore delle richieste."""

    def __init__(self):
        self.routes: dict[str, list[httpx.Response] | httpx.Response | Exception] = {}
        self.requests: list[httpx.Request] = []

    def add(self, url: str, response):
        self.routes[url] = response

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        target = self.routes.get(url)
        if target is None and url.endswith("/robots.txt"):
            return httpx.Response(404, text="")
        if target is None:
            return httpx.Response(404, text="non trovato")
        if isinstance(target, list):
            target = target.pop(0) if len(target) > 1 else target[0]
        if isinstance(target, Exception):
            raise target
        return target

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


@pytest.fixture(autouse=True)
def _lingua_pulita():
    """La lingua attiva del processo non passa da una prova all'altra (reverse() la usa fuori dalle richieste)."""
    from django.utils import translation

    yield
    translation.activate("it")


@pytest.fixture(autouse=True)
def _cache_pulita():
    """La cache locale (limite dei tentativi di accesso, versione dei contenuti) non passa da una prova all'altra."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def web():
    return FakeWeb()


@pytest.fixture
def registry(db):
    call_command("bootstrap", verbosity=0, stdout=open("/dev/null", "w"))


@pytest.fixture
def curator(db):
    return get_user_model().objects.create_user(
        "curatrice", password="password-di-prova-lunga", is_staff=True
    )


@pytest.fixture
def source(registry):
    """Una fonte di laboratorio con limiti adatti alle prove."""
    from apps.sources.models import Source

    s = Source.objects.get(slug="deepmind")
    s.min_request_interval_s = 0
    s.max_candidates_per_run = 10
    s.save()
    return s


def fill_revision(rev, **overrides):
    """Compila una bozza in modo che superi i controlli editoriali."""
    fields = {
        "title": "Un nuovo modello di linguaggio aperto",
        "what_changed": "Il laboratorio ha pubblicato i pesi di un modello da 7 miliardi di parametri.",
        "why_it_matters": "Chi sviluppa può provarlo localmente e verificarne il comportamento.",
        "uncertain": "Le prestazioni dichiarate non sono ancora state misurate da terzi.",
        "in_breve": (
            "Il laboratorio ha pubblicato un modello di linguaggio con 7 miliardi di parametri e pesi scaricabili. "
            "Chi sviluppa software può provarlo sul proprio computer e controllare come si comporta su compiti reali. "
            "Le prestazioni sono per ora dichiarate dal produttore e non ancora misurate in modo indipendente da altri gruppi."
        ),
        "capire": "Un modello aperto si può scaricare e studiare.\n\nIl numero di parametri, 7 miliardi, indica la dimensione.",
        "tecnico": "Architettura a decoder con 7 miliardi di parametri; licenza dichiarata nel repository.",
        "next_step_text": "Leggere l'annuncio originale",
    }
    fields.update(overrides)
    for k, v in fields.items():
        setattr(rev, k, v)
    rev.save()
    return rev


def publish_candidate(
    story, user, *, claim_text="Il laboratorio dichiara 7 miliardi di parametri.", **overrides
):
    """Porta una storia candidata alla prima pubblicazione con l'approvazione di una persona."""
    from apps.newsroom.services import add_evidence_claim, publish_revision, set_scores, start_draft

    set_scores(
        story,
        user,
        novelty=3,
        solidity=3,
        impact=3,
        utility=3,
        whys={
            "novelty": "Nuovo rilascio",
            "solidity": "Fonte primaria",
            "impact": "Ampio",
            "utility": "Provabile",
        },
    )
    rev = start_draft(story, user)
    fill_revision(rev, **overrides)
    rev.claims.all().delete()
    doc = story.primary_document()
    add_evidence_claim(
        rev, text=claim_text, kind="dichiarazione", version=doc.current_version, locator="primo paragrafo"
    )
    return publish_revision(rev, user, sensitive_ack=True)
