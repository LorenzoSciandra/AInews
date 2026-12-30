"""Client HTTP difensivo per la raccolta.

Regole (sezione 6, «Sicurezza, diritti e privacy»):
- solo http/https verso host configurati per la fonte;
- ogni redirect viene ricontrollato; massimo N salti;
- nessun accesso a reti private, loopback, link-local o indirizzi riservati;
- limiti di tempo e di dimensione, anche sul contenuto decompresso;
- richieste condizionali (ETag / Last-Modified) e rispetto di Retry-After.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

import httpx
from django.conf import settings


class FetchError(Exception):
    """Errore di raccolta. `temporary` indica se ha senso riprovare."""

    def __init__(
        self,
        message: str,
        *,
        temporary: bool = True,
        status: int | None = None,
        retry_after: datetime | None = None,
    ):
        super().__init__(message)
        self.temporary = temporary
        self.status = status
        self.retry_after = retry_after


class BlockedDestination(FetchError):
    def __init__(self, message: str):
        super().__init__(message, temporary=False)


@dataclass
class HttpResult:
    status: int
    url: str
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def not_modified(self) -> bool:
        return self.status == 304


Resolver = Callable[[str, int], list[str]]


def system_resolver(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise FetchError(f"Risoluzione DNS fallita per {host}: {exc}") from exc
    return sorted({info[4][0] for info in infos})


def is_public_address(addr: str) -> bool:
    ip = ipaddress.ip_address(addr)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local)


def check_destination(url: str, allowed_hosts: set[str], resolver: Resolver) -> None:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"}:
        raise BlockedDestination(f"Protocollo non consentito: {parts.scheme or '(vuoto)'}")
    host = (parts.hostname or "").lower()
    if not host:
        raise BlockedDestination("URL senza host")
    if parts.username or parts.password:
        raise BlockedDestination("Credenziali nell'URL non consentite")
    if host not in allowed_hosts:
        raise BlockedDestination(f"Host non autorizzato per questa fonte: {host}")
    if settings.AINEWS.get("ALLOW_PRIVATE_HOSTS"):
        return
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    addresses = (
        [str(literal)] if literal else resolver(host, parts.port or (443 if parts.scheme == "https" else 80))
    )
    if not addresses:
        raise FetchError(f"Nessun indirizzo per {host}")
    for addr in addresses:
        if not is_public_address(addr):
            raise BlockedDestination(f"Destinazione su rete privata o riservata bloccata: {host} → {addr}")


def parse_retry_after(value: str | None, now: datetime | None = None) -> datetime | None:
    if not value:
        return None
    now = now or datetime.now(UTC)
    value = value.strip()
    if value.isdigit():
        return now + timedelta(seconds=min(int(value), 86400))
    try:
        dt = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return min(dt, now + timedelta(days=1))


def safe_get(
    url: str,
    *,
    allowed_hosts: set[str],
    etag: str = "",
    last_modified: str = "",
    max_bytes: int | None = None,
    timeout: float | None = None,
    accept: str = "application/rss+xml, application/atom+xml, application/xml;q=0.9, application/json;q=0.9, text/xml;q=0.8, */*;q=0.1",
    transport: httpx.BaseTransport | None = None,
    resolver: Resolver = system_resolver,
) -> HttpResult:
    cfg = settings.AINEWS
    max_bytes = max_bytes or cfg["DEFAULT_MAX_BYTES"]
    timeout = timeout or cfg["HTTP_TIMEOUT_S"]
    headers = {"User-Agent": cfg["USER_AGENT"], "Accept": accept, "Accept-Encoding": "gzip, deflate"}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    current = url
    with httpx.Client(
        follow_redirects=False,
        timeout=httpx.Timeout(timeout, connect=min(10.0, timeout)),
        transport=transport,
        trust_env=False,
    ) as client:
        for _hop in range(cfg["MAX_REDIRECTS"] + 1):
            check_destination(current, allowed_hosts, resolver)
            try:
                with client.stream("GET", current, headers=headers) as resp:
                    if resp.status_code in {301, 302, 303, 307, 308}:
                        location = resp.headers.get("location")
                        if not location:
                            raise FetchError(
                                f"Redirect {resp.status_code} senza Location", status=resp.status_code
                            )
                        current = urljoin(current, location)
                        continue
                    result_headers = {k.lower(): v for k, v in resp.headers.items()}
                    if resp.status_code == 304:
                        return HttpResult(304, str(resp.url), b"", result_headers)
                    if resp.status_code in {429, 503} or (
                        resp.status_code == 403 and "retry-after" in result_headers
                    ):
                        raise FetchError(
                            f"HTTP {resp.status_code}: la fonte chiede di rallentare",
                            status=resp.status_code,
                            retry_after=parse_retry_after(result_headers.get("retry-after")),
                        )
                    if resp.status_code >= 500:
                        raise FetchError(
                            f"HTTP {resp.status_code} dal server della fonte", status=resp.status_code
                        )
                    if resp.status_code >= 400:
                        raise FetchError(
                            f"HTTP {resp.status_code}",
                            status=resp.status_code,
                            temporary=resp.status_code in {408, 425},
                        )
                    declared = resp.headers.get("content-length")
                    if declared and declared.isdigit() and int(declared) > max_bytes:
                        raise FetchError(
                            f"Risposta troppo grande ({declared} byte > {max_bytes})", temporary=False
                        )
                    chunks: list[bytes] = []
                    total = 0
                    # iter_bytes restituisce il contenuto già decompresso: il limite vale anche per gzip «bomba».
                    for chunk in resp.iter_bytes():
                        total += len(chunk)
                        if total > max_bytes:
                            raise FetchError(
                                f"Contenuto oltre il limite di {max_bytes} byte (dopo decompressione)",
                                temporary=False,
                            )
                        chunks.append(chunk)
                    return HttpResult(resp.status_code, str(resp.url), b"".join(chunks), result_headers)
            except httpx.TimeoutException as exc:
                raise FetchError(f"Tempo scaduto: {exc.__class__.__name__}") from exc
            except httpx.TransportError as exc:
                raise FetchError(f"Errore di rete: {exc.__class__.__name__}: {exc}") from exc
            except httpx.DecodingError as exc:
                raise FetchError(f"Compressione non valida: {exc}", temporary=False) from exc
        raise FetchError(f"Troppi redirect (oltre {cfg['MAX_REDIRECTS']})", temporary=False)
