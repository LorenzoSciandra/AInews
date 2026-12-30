"""Parser sicuri per RSS 2.0, RSS 1.0 (RDF), Atom e release GitHub.

Il contenuto remoto è sempre trattato come dato: niente DTD, niente entità esterne,
HTML ridotto a testo semplice, link solo http(s).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

from .normalize import (
    arxiv_id,
    canonical_url,
    clean_text,
    extract_links,
    find_doi,
    github_repos,
    parse_date,
)

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "dc": "http://purl.org/dc/elements/1.1/",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rss1": "http://purl.org/rss/1.0/",
    "arxiv": "http://arxiv.org/schemas/atom",
    "arxivapi": "http://arxiv.org/schemas/atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
}


class FeedParseError(Exception):
    pass


@dataclass
class ParsedItem:
    external_id: str
    title: str
    url: str
    summary: str = ""
    authors: str = ""
    published_at: datetime | None = None
    updated_at: datetime | None = None
    version_label: str = ""
    categories: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    identifiers: dict = field(default_factory=dict)
    kind: str = "post"
    metadata: dict = field(default_factory=dict)
    raw_url: str = ""


@dataclass
class ParsedFeed:
    title: str
    items: list[ParsedItem]
    total_results: int | None = None
    diagnostics: dict = field(default_factory=dict)


def _text(el: Element | None) -> str:
    if el is None:
        return ""
    return "".join(el.itertext()).strip()


def _first(el: Element, *paths: str) -> Element | None:
    for p in paths:
        found = el.find(p, NS)
        if found is not None:
            return found
    return None


def _prepare_xml(body: bytes) -> bytes:
    """Toglie BOM e spazi prima della dichiarazione XML (caso osservato sul feed del Post)."""
    if body.startswith(b"\xef\xbb\xbf"):
        body = body[3:]
    return body.lstrip(b" \t\r\n")


def _finalize(item: ParsedItem, raw_html: str) -> ParsedItem:
    item.title = clean_text(item.title, 600) or "(senza titolo)"
    item.links = extract_links(raw_html)
    item.raw_url = item.url
    item.url = canonical_url(item.url)
    ax = arxiv_id(item.raw_url) or arxiv_id(item.external_id)
    if ax:
        # Un paper arXiv è un solo documento; v1, v2… diventano sue versioni.
        item.identifiers["arxiv"] = ax[0]
        item.version_label = item.version_label or ax[1]
        item.external_id = f"arxiv:{ax[0]}"
        item.url = f"https://arxiv.org/abs/{ax[0]}"
        item.kind = "paper"
    # Il DOI è un identificativo solo se viene dall'indirizzo o dall'ID dell'elemento:
    # un DOI nel testo è di solito un lavoro citato, non il documento stesso.
    doi = item.identifiers.get("doi") or find_doi(" ".join([item.raw_url, item.external_id]))
    if doi:
        item.identifiers["doi"] = doi
    cited = [d for d in {find_doi(raw_html[:20000])} if d and d != doi]
    if cited:
        item.metadata["cited_dois"] = cited
    repos = github_repos(item.links)
    if repos:
        item.metadata["linked_repos"] = repos
    item.summary = clean_text(raw_html, 4000)
    return item


def parse_xml_feed(body: bytes) -> ParsedFeed:
    try:
        root = fromstring(_prepare_xml(body), forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (ParseError, DefusedXmlException, ValueError) as exc:
        raise FeedParseError(f"XML non valido o non sicuro: {exc}") from exc
    tag = root.tag.split("}")[-1].lower()
    if tag == "rss":
        return _parse_rss2(root)
    if tag == "feed":
        return _parse_atom(root)
    if tag == "rdf":
        return _parse_rss1(root)
    raise FeedParseError(f"Formato non riconosciuto: elemento radice <{tag}>")


def _parse_rss2(root: Element) -> ParsedFeed:
    channel = root.find("channel")
    if channel is None:
        raise FeedParseError("RSS senza <channel>")
    items = []
    for it in channel.findall("item"):
        link = _text(it.find("link"))
        guid = _text(it.find("guid")) or link
        raw_html = _text(_first(it, "content:encoded")) or _text(it.find("description"))
        authors = ", ".join(
            filter(None, [_text(a) for a in it.findall("dc:creator", NS)] + [_text(it.find("author"))])
        )
        item = ParsedItem(
            external_id=guid[:500],
            title=_text(it.find("title")),
            url=link,
            authors=clean_text(authors, 500),
            published_at=parse_date(_text(it.find("pubDate")) or _text(it.find("dc:date", NS))),
            categories=[clean_text(_text(c), 80) for c in it.findall("category") if _text(c)][:20],
        )
        announce = _text(it.find("arxiv:announce_type", NS))
        if announce:
            item.metadata["arxiv_announce_type"] = announce
        rights = _text(it.find("dc:rights", NS))
        if rights:
            item.metadata["rights"] = rights[:200]
        if not item.external_id:
            continue
        items.append(_finalize(item, raw_html))
    return ParsedFeed(title=clean_text(_text(channel.find("title")), 200), items=items)


def _parse_rss1(root: Element) -> ParsedFeed:
    items = []
    for it in root.findall("rss1:item", NS):
        about = it.get(f"{{{NS['rdf']}}}about", "")
        link = _text(it.find("rss1:link", NS)) or about
        raw_html = _text(it.find("content:encoded", NS)) or _text(it.find("rss1:description", NS))
        item = ParsedItem(
            external_id=(about or link)[:500],
            title=_text(it.find("rss1:title", NS)),
            url=link,
            authors=clean_text(_text(it.find("dc:creator", NS)), 500),
            published_at=parse_date(_text(it.find("dc:date", NS))),
        )
        if item.external_id:
            items.append(_finalize(item, raw_html))
    channel = root.find("rss1:channel", NS)
    return ParsedFeed(
        title=clean_text(_text(channel.find("rss1:title", NS)) if channel is not None else "", 200),
        items=items,
    )


def _parse_atom(root: Element) -> ParsedFeed:
    items = []
    for entry in root.findall("atom:entry", NS):
        link = ""
        for ln in entry.findall("atom:link", NS):
            if ln.get("rel", "alternate") == "alternate" and ln.get("type", "text/html") in {"text/html", ""}:
                link = ln.get("href", "")
                break
        if not link:
            ln = entry.find("atom:link", NS)
            link = ln.get("href", "") if ln is not None else ""
        entry_id = _text(entry.find("atom:id", NS)) or link
        raw_html = _text(entry.find("atom:content", NS)) or _text(entry.find("atom:summary", NS))
        authors = ", ".join(_text(a.find("atom:name", NS)) for a in entry.findall("atom:author", NS))
        item = ParsedItem(
            external_id=entry_id[:500],
            title=_text(entry.find("atom:title", NS)),
            url=link,
            authors=clean_text(authors, 500),
            published_at=parse_date(_text(entry.find("atom:published", NS))),
            updated_at=parse_date(_text(entry.find("atom:updated", NS))),
            categories=[c.get("term", "")[:80] for c in entry.findall("atom:category", NS) if c.get("term")][
                :20
            ],
        )
        if item.published_at is None and item.updated_at is not None:
            # Atom senza <published>: la data disponibile è una modifica, non una prima pubblicazione.
            item.metadata["published_unknown"] = True
        primary = entry.find("arxiv:primary_category", NS)
        if primary is not None:
            item.metadata["arxiv_primary_category"] = primary.get("term", "")
        doi = _text(entry.find("arxiv:doi", NS))
        if doi:
            item.identifiers["doi"] = doi.lower()
        comment = _text(entry.find("arxiv:comment", NS))
        if comment:
            item.metadata["arxiv_comment"] = clean_text(comment, 400)
        rights = _text(entry.find("atom:rights", NS))
        if rights:
            item.metadata["rights"] = rights[:200]
        if item.external_id:
            items.append(_finalize(item, raw_html))
    total = root.find("opensearch:totalResults", NS)
    return ParsedFeed(
        title=clean_text(_text(root.find("atom:title", NS)), 200),
        items=items,
        total_results=int(_text(total)) if total is not None and _text(total).isdigit() else None,
    )


def parse_github_releases(body: bytes, repo: str) -> ParsedFeed:
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FeedParseError(f"JSON non valido: {exc}") from exc
    if not isinstance(data, list):
        raise FeedParseError("Risposta GitHub inattesa: serve un elenco di release")
    items = []
    for rel in data:
        if not isinstance(rel, dict) or rel.get("draft"):
            continue
        tag = str(rel.get("tag_name") or "")[:120]
        if not tag:
            continue
        body_md = str(rel.get("body") or "")
        item = ParsedItem(
            external_id=f"{repo}@{tag}",
            title=str(rel.get("name") or tag),
            url=str(rel.get("html_url") or ""),
            authors=clean_text(str((rel.get("author") or {}).get("login") or ""), 120),
            published_at=parse_date(rel.get("published_at")),
            updated_at=parse_date(rel.get("updated_at")),
            version_label=tag,
            kind="release",
            identifiers={"repo": repo.lower(), "tag": tag},
            metadata={"prerelease": bool(rel.get("prerelease")), "github_id": rel.get("id")},
        )
        name = clean_text(item.title, 300) or tag
        project = repo.split("/")[-1]
        item.title = name if project.lower() in name.lower() else f"{project} {name}"
        item.raw_url = item.url
        item.url = canonical_url(item.url)
        item.summary = clean_text(body_md, 4000)
        item.links = [
            canonical_url(u) for u in re.findall(r"https?://[^\s)\]>\"']+", body_md)[:50] if canonical_url(u)
        ]
        items.append(item)
    return ParsedFeed(title=f"Release di {repo}", items=items)
