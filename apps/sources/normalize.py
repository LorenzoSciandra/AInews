"""Normalizzazione: URL canonici, testo ripulito, identificativi, hash e date."""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import nh3

TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "igshid",
    "yclid",
    "_hsenc",
    "_hsmi",
    "mkt_tok",
    "spm",
    "cmpid",
    "ito",
    "src",
    "source",
}
ARXIV_ID_RE = re.compile(
    r"(?:arxiv\.org/(?:abs|pdf)/|arXiv:|oai:arXiv\.org:)(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?",
    re.I,
)
# Un DOI finisce prima di «?», «#» e «&»: nell'indirizzo di un editore lì comincia la query, non il DOI.
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>?#&]+[^\s\"<>?#&.,;)\]])", re.I)
HREF_RE = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.I)
GITHUB_REPO_RE = re.compile(r"https?://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", re.I)


def canonical_url(url: str) -> str:
    """URL canonico senza parametri di tracciamento né frammento. Restituisce '' se non http(s)."""
    url = (url or "").strip()
    if not url:
        return ""
    parts = urlsplit(url)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        return ""
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
    ]
    netloc = parts.hostname.lower()
    if parts.port and not (
        (parts.scheme == "http" and parts.port == 80) or (parts.scheme == "https" and parts.port == 443)
    ):
        netloc += f":{parts.port}"
    path = parts.path or "/"
    return urlunsplit((parts.scheme.lower(), netloc, path, urlencode(query), ""))


def is_suspicious_url(url: str) -> bool:
    """Link verso host locali o indirizzi privati: non va mai reso cliccabile né seguito."""
    from ipaddress import ip_address

    host = (urlsplit(url).hostname or "").lower()
    if not host:
        return True
    if (
        host in {"localhost"}
        or host.endswith(".localhost")
        or host.endswith(".local")
        or host.endswith(".internal")
    ):
        return True
    try:
        ip = ip_address(host)
    except ValueError:
        return False
    return not ip.is_global


def clean_text(fragment: str, limit: int = 4000) -> str:
    """Testo semplice da HTML non fidato: nessun tag, nessuno script, spazi compattati."""
    if not fragment:
        return ""
    cleaned = nh3.clean(
        fragment, tags=set(), clean_content_tags={"script", "style", "iframe", "object", "template"}
    )
    text = html.unescape(cleaned)
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0] + "…"
    return text


def extract_links(fragment: str, limit: int = 50) -> list[str]:
    links = []
    for raw in HREF_RE.findall(fragment or ""):
        url = canonical_url(html.unescape(raw))
        if url and url not in links:
            links.append(url)
        if len(links) >= limit:
            break
    return links


def content_hash(*parts: str) -> str:
    return hashlib.sha256("\n".join(p or "" for p in parts).encode("utf-8")).hexdigest()


def loose_hash(*parts: str) -> str:
    """Insensibile a maiuscole, spazi e punteggiatura: separa le modifiche tipografiche da quelle reali."""
    joined = " ".join(p or "" for p in parts).lower()
    joined = unicodedata.normalize("NFKD", joined)
    joined = re.sub(r"[^\w]+", "", joined)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def parse_date(value: str | None) -> datetime | None:
    """Data RFC 822 o ISO 8601 in UTC. Restituisce None se ignota: mai inventare una data."""
    if not value:
        return None
    value = value.strip()
    dt = None
    try:
        dt = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def arxiv_id(text: str) -> tuple[str, str] | None:
    """(id senza versione, versione) da un URL, GUID o testo arXiv."""
    m = ARXIV_ID_RE.search(text or "")
    if not m:
        return None
    return m.group(1), (m.group(2) or "")


def find_doi(text: str) -> str:
    from urllib.parse import unquote

    m = DOI_RE.search(unquote(text or ""))
    return m.group(1).lower() if m else ""


def github_repos(links: list[str]) -> list[str]:
    repos = []
    for link in links:
        m = GITHUB_REPO_RE.match(link)
        if m:
            repo = m.group(1).removesuffix(".git").lower()
            if repo not in repos:
                repos.append(repo)
    return repos


def title_tokens(title: str) -> set[str]:
    stop = {
        "the",
        "a",
        "an",
        "of",
        "and",
        "for",
        "to",
        "in",
        "on",
        "with",
        "is",
        "by",
        "at",
        "from",
        "new",
        "il",
        "lo",
        "la",
        "i",
        "gli",
        "le",
        "di",
        "da",
        "e",
        "per",
        "con",
        "un",
        "una",
        "del",
        "della",
        "che",
        "nuovo",
    }
    words = re.findall(r"[\w][\w.\-]*", (title or "").lower())
    return {w for w in words if w not in stop and len(w) > 1}
