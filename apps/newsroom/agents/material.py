"""Il materiale su cui lavorano gli agenti: frasi numerate prese dalla fonte.

Le frasi numerate sono la garanzia principale. Il modello indica un numero, non ricopia: la citazione che finisce
accanto a un'affermazione è quindi sempre testo vero della fonte.

Se il feed contiene solo un titolo si legge la pagina pubblica, una volta, con le stesse regole della raccolta:
host della fonte, robots.txt, attesa fra le richieste, limite di dimensione. Il testo resta in memoria per la durata
del giro; nel database vanno soltanto le brevi citazioni che sostengono le affermazioni.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urlsplit

from apps.sources.http import FetchError, safe_get
from apps.sources.normalize import clean_text
from apps.sources.robots import is_allowed

# Blog ufficiali con feed senza testo: leggere la pagina è l'unico modo di sapere che cosa dicono.
READ_PAGES = {"deepmind", "google-research", "huggingface-blog"}
MAX_CHARS = 6500
MIN_CHARS = 700
SENTENCE_RE = re.compile(r"(?<=[.!?])[\"”’»)]?\s+(?=[\"“‘«(]?[A-ZÀ-Ý0-9])")
# Righe di servizio delle pagine, mai contenuto.
NOISE = re.compile(
    r"^(share|copy link|table of contents|read more|learn more|acknowledg\w+|quick links|subscribe|follow us|"
    r"back to articles|condividi|leggi anche|all posts|related posts?|authors?)\b",
    re.I,
)
CREDIT = re.compile(
    r"^.{0,120}?(?:via Getty Images|/Getty|betterimagesofai|iStock|Shutterstock|AP Photo)(?:,? ?CC BY(?:-\w+)?)?\s*",
    re.I,
)
BYLINE = re.compile(
    r"\b(?:research scientists?|software engineers?|product managers?|google research|google deepmind)$|"
    r"\bfor the \w+ team\b|\bEMEA lead\b",
    re.I,
)


@dataclass
class Material:
    title: str
    publisher: str
    date: str
    origin: str  # «pagina» o «estratto»
    sentences: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join([self.title, *self.sentences])

    def quote(self, n: int) -> str:
        return self.sentences[n - 1] if isinstance(n, int) and 1 <= n <= len(self.sentences) else ""

    def numbered(self) -> str:
        return "\n".join(f"[{i}] {s}" for i, s in enumerate(self.sentences, 1))


class _Article(HTMLParser):
    """Paragrafi, titoletti ed elenchi dentro <article> o <main>, senza menu, note e codice."""

    SKIP = {
        "script",
        "style",
        "nav",
        "footer",
        "aside",
        "form",
        "button",
        "svg",
        "figure",
        "pre",
        "code",
        "table",
        "header",
    }
    KEEP = {"p", "h2", "h3", "li"}
    VOID = {"br", "img", "hr", "input", "meta", "link", "source", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip, self.inside, self.block, self.blocks, self.outside = [], 0, None, [], []

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        if tag in self.SKIP:
            self.skip.append(tag)
        elif tag in {"article", "main"}:
            self.inside += 1
        elif tag in self.KEEP and not self.skip:
            self._close()
            self.block = []

    def handle_endtag(self, tag):
        if self.skip and tag == self.skip[-1]:
            self.skip.pop()
        elif tag in {"article", "main"}:
            self._close()
            self.inside = max(0, self.inside - 1)
        elif tag in self.KEEP:
            self._close()

    def handle_data(self, data):
        if self.block is not None and not self.skip:
            self.block.append(data)

    def _close(self):
        if self.block:
            (self.blocks if self.inside else self.outside).append("".join(self.block))
        self.block = None


def article_text(html: str) -> list[str]:
    parser = _Article()
    parser.feed(html)
    parser.close()
    out = []
    for raw in parser.blocks or parser.outside:
        text = clean_text(raw.replace("<", " "), 3000)
        if len(text) >= 40 and not NOISE.match(text) and text not in out:
            out.append(text)
    return out


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in SENTENCE_RE.split(text or "") if p and p.strip()]
    # Un estratto tagliato finisce con «…»: l'ultima frase è incompleta e non può sostenere nulla.
    if parts and parts[-1].endswith("…"):
        parts.pop()
    return [p for p in parts if len(p.split()) >= 4 and not (len(p) < 220 and BYLINE.search(p.rstrip(".")))]


def _fetch_page(doc, transport=None, resolver=None) -> list[str]:
    from apps.sources.ingest import wait_for_host

    host = (urlsplit(doc.canonical_url).hostname or "").lower()
    home = (urlsplit(doc.source.homepage).hostname or "").lower()
    if not host or host != home or doc.url_flagged:
        return []
    kwargs = {k: v for k, v in {"transport": transport, "resolver": resolver}.items() if v is not None}
    allowed, _why = is_allowed(doc.canonical_url, **kwargs)
    if not allowed:
        return []
    wait_for_host(host, 5)
    res = safe_get(
        doc.canonical_url, allowed_hosts={host}, max_bytes=4 * 1024 * 1024, accept="text/html", **kwargs
    )
    if "html" not in res.headers.get("content-type", "text/html"):
        return []
    return article_text(res.body.decode("utf-8", errors="replace"))


def collect(doc, version, *, transport=None, resolver=None) -> Material | None:
    """Materiale leggibile di un documento, oppure None se è troppo poco per scrivere qualcosa di onesto."""
    material = Material(
        title=version.title,
        publisher=doc.source.publisher,
        date=doc.published_at.date().isoformat() if doc.published_at else "",
        origin="estratto",
        links=list(doc.outbound_links or []),
    )
    blocks = [CREDIT.sub("", version.summary or "")]
    if len(blocks[0]) < MIN_CHARS and doc.source.slug in READ_PAGES:
        try:
            page = _fetch_page(doc, transport, resolver)
        except FetchError:
            page = []
        if page:
            blocks, material.origin = page, "pagina"
    size = 0
    for block in blocks:
        for sentence in split_sentences(block):
            if size + len(sentence) > MAX_CHARS:
                break
            material.sentences.append(sentence[:600])
            size += len(sentence)
    return material if size >= MIN_CHARS else None
