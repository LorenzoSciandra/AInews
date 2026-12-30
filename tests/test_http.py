"""Client HTTP prudente: destinazioni bloccate, redirect, limiti, richieste condizionali, rallentamenti."""

import gzip
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from apps.sources.http import BlockedDestination, FetchError, parse_retry_after, safe_get

from .conftest import public_resolver

HOSTS = {"feed.example"}


def get(url, web, **kw):
    return safe_get(
        url, allowed_hosts=kw.pop("hosts", HOSTS), transport=web.transport, resolver=public_resolver, **kw
    )


def test_risposta_normale_e_intestazioni_inviate(web):
    web.add("https://feed.example/rss", httpx.Response(200, content=b"<rss/>", headers={"ETag": '"abc"'}))
    res = get("https://feed.example/rss", web, etag='"old"', last_modified="Fri, 25 Dec 2026 10:00:00 GMT")
    assert res.status == 200 and res.body == b"<rss/>" and res.headers["etag"] == '"abc"'
    sent = web.requests[0].headers
    assert sent["If-None-Match"] == '"old"' and sent["If-Modified-Since"].startswith("Fri")
    assert sent["User-Agent"].startswith("AINewsBot/")


def test_304_non_modificato(web):
    web.add("https://feed.example/rss", httpx.Response(304))
    assert get("https://feed.example/rss", web, etag='"abc"').not_modified


@pytest.mark.parametrize(
    "url,hosts",
    [
        ("https://altro.example/rss", HOSTS),  # host fuori dalla lista della fonte
        ("http://interno.example/rss", {"interno.example"}),  # risolve a 127.0.0.1
        ("http://rete-privata.example/", {"rete-privata.example"}),  # risolve a 10.0.0.7
        ("http://127.0.0.1/", {"127.0.0.1"}),
        ("http://[::1]/", {"::1"}),
        ("http://169.254.169.254/latest/meta-data", {"169.254.169.254"}),
        ("file:///etc/passwd", {""}),
        ("ftp://feed.example/x", HOSTS),
    ],
)
def test_destinazioni_bloccate(web, url, hosts):
    with pytest.raises(BlockedDestination):
        get(url, web, hosts=hosts)
    assert web.requests == []


def test_redirect_verso_host_non_consentito_bloccato(web):
    web.add(
        "https://feed.example/rss", httpx.Response(302, headers={"Location": "http://169.254.169.254/meta"})
    )
    with pytest.raises(BlockedDestination):
        get("https://feed.example/rss", web)
    assert len(web.requests) == 1


def test_redirect_consentito_seguito(web):
    web.add("https://feed.example/rss", httpx.Response(301, headers={"Location": "/nuovo"}))
    web.add("https://feed.example/nuovo", httpx.Response(200, content=b"ok"))
    assert get("https://feed.example/rss", web).body == b"ok"


def test_troppi_redirect(web):
    web.add("https://feed.example/a", httpx.Response(302, headers={"Location": "/a"}))
    with pytest.raises(FetchError, match="redirect"):
        get("https://feed.example/a", web)


def test_dimensione_dichiarata_eccessiva(web):
    web.add("https://feed.example/big", httpx.Response(200, content=b"x" * 2000))
    with pytest.raises(FetchError, match="troppo grande|oltre il limite"):
        get("https://feed.example/big", web, max_bytes=1000)


def test_bomba_gzip_fermata_dopo_decompressione(web):
    bomb = gzip.compress(b"\0" * 5_000_000)
    assert len(bomb) < 10_000
    web.add(
        "https://feed.example/bomb", httpx.Response(200, content=bomb, headers={"Content-Encoding": "gzip"})
    )
    with pytest.raises(FetchError, match="dopo decompressione"):
        get("https://feed.example/bomb", web, max_bytes=100_000)


def test_429_con_retry_after(web):
    web.add("https://feed.example/rss", httpx.Response(429, headers={"Retry-After": "120"}))
    with pytest.raises(FetchError) as info:
        get("https://feed.example/rss", web)
    assert info.value.status == 429 and info.value.temporary
    assert info.value.retry_after > datetime.now(UTC) + timedelta(seconds=100)


def test_errori_permanenti_e_temporanei(web):
    web.add("https://feed.example/404", httpx.Response(404))
    web.add("https://feed.example/500", httpx.Response(500))
    with pytest.raises(FetchError) as e404:
        get("https://feed.example/404", web)
    with pytest.raises(FetchError) as e500:
        get("https://feed.example/500", web)
    assert not e404.value.temporary and e500.value.temporary


def test_timeout_e_rete_assente(web):
    web.add("https://feed.example/lento", httpx.ReadTimeout("lento"))
    web.add("https://feed.example/giu", httpx.ConnectError("rifiutata"))
    with pytest.raises(FetchError, match="Tempo scaduto"):
        get("https://feed.example/lento", web)
    with pytest.raises(FetchError, match="Errore di rete"):
        get("https://feed.example/giu", web)


def test_parse_retry_after():
    now = datetime(2026, 12, 26, 12, tzinfo=UTC)
    assert parse_retry_after("60", now) == now + timedelta(seconds=60)
    assert parse_retry_after("Sat, 26 Dec 2026 13:00:00 GMT", now) == now + timedelta(hours=1)
    assert parse_retry_after("999999999", now) == now + timedelta(days=1)  # mai oltre un giorno
    assert parse_retry_after("spazzatura", now) is None
