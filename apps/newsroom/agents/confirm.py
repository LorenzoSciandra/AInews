"""Riscontri: chi altri ne parla, e lo sa per conto suo?

Cerca fra i documenti già raccolti quelli sullo stesso fatto. Una ripresa non è una conferma: conta come
indipendente solo un'altra organizzazione, che non sia un aggregatore e che non rimandi al nostro stesso documento
come unica fonte. Ogni giudizio poggia su una frase vera dell'altro documento.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import timedelta

from apps.sources.models import Document
from apps.sources.seed import DISCOVERY

from ..pipeline import title_tokens
from .material import split_sentences

LIMIT = 4
RELATIONS = ["conferma", "ripresa", "contesta", "contesto", "altro"]
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["giudizi"],
    "properties": {
        "giudizi": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["documento", "relazione", "frase"],
                "properties": {
                    "documento": {"type": "integer"},
                    "relazione": {"type": "string", "enum": RELATIONS},
                    "frase": {"type": "integer"},
                },
            },
        }
    },
}
TASK = """COMPITO: confronta il MATERIALE con gli altri documenti qui sotto. Per ognuno scegli la relazione:
conferma = un'altra organizzazione riporta lo stesso fatto e aggiunge una verifica o un'esperienza propria
ripresa = racconta lo stesso fatto ripetendo ciò che dice la fonte
contesta = mette in dubbio il fatto o ne dichiara falsa una parte
contesto = stesso argomento, fatto diverso
altro = non c'entra
Indica anche il numero della frase che giustifica la scelta (0 se nessuna). Nel dubbio scegli «contesto» o «altro».

"""
NAME = re.compile(r"\b[A-Z][\w’'-]+(?:[ -][A-Z][\w’'-]+)*")


def _terms(title: str, sentences: list[str]) -> set[str]:
    names = {n.lower() for s in sentences[:12] for n in NAME.findall(s[1:]) if len(n) > 4}
    return title_tokens(title) | {t for n in names for t in title_tokens(n)}


def candidates(doc, material) -> list[dict]:
    """Documenti vicini nel tempo che condividono parole rare con la notizia."""
    when = doc.published_at or doc.first_seen_at
    pool = list(
        Document.objects.filter(
            published_at__gte=when - timedelta(days=30),
            published_at__lte=when + timedelta(days=30),
            current_version__isnull=False,
        )
        .exclude(pk=doc.pk)
        .exclude(kind__in=["release", "atti"])
        .select_related("source", "current_version")[:1500]
    )
    tokens = {
        d.pk: title_tokens(f"{d.current_version.title} {d.current_version.summary[:600]}") for d in pool
    }
    frequency = Counter(t for ts in tokens.values() for t in ts)
    rare = {
        t
        for t in _terms(doc.current_version.title, material.sentences)
        if 0 < frequency[t] <= max(3, len(pool) // 60)
    }
    scored = [(len(rare & tokens[d.pk]), d) for d in pool]
    scored = sorted((x for x in scored if x[0] >= 3), key=lambda x: (-x[0], -x[1].pk))
    out = []
    for _n, d in scored[:LIMIT]:
        sentences = split_sentences(d.current_version.summary)[:14] or [d.current_version.title]
        out.append({"doc": d, "sentences": sentences})
    return out


def independent(doc, other) -> bool:
    return (
        other.source.slug not in DISCOVERY
        and (other.source.origin_group or other.source.publisher)
        != (doc.source.origin_group or doc.source.publisher)
        and other.source.publisher.lower() != doc.source.publisher.lower()
    )


def check(engine, prefix: str, system: str, doc, material) -> dict:
    """Relazioni con gli altri documenti, solo se sostenute da una frase che esiste davvero."""
    found = candidates(doc, material)
    result = {"examined": len(found), "relations": [], "independent": 0, "contested": False}
    if not found:
        return result
    blocks = []
    for i, x in enumerate(found, 1):
        body = "\n".join(f"[{n}] {s[:300]}" for n, s in enumerate(x["sentences"], 1))
        blocks.append(
            f'<altro documento="{i}" editore="{x["doc"].source.publisher}">\n'
            f"{x['doc'].current_version.title}\n{body}\n</altro>"
        )
    data = engine.ask(system, prefix + TASK + "\n".join(blocks), SCHEMA, max_tokens=60 * len(found) + 60)
    seen = set()
    for g in data.get("giudizi", []):
        i, n, relation = g.get("documento"), g.get("frase"), g.get("relazione")
        if not isinstance(i, int) or not 1 <= i <= len(found) or i in seen or relation in {"altro", None}:
            continue
        seen.add(i)
        x = found[i - 1]
        quote = x["sentences"][n - 1] if isinstance(n, int) and 1 <= n <= len(x["sentences"]) else ""
        own = independent(doc, x["doc"])
        if relation == "conferma" and not (own and quote):
            relation = "ripresa" if quote else "contesto"
        result["relations"].append(
            {
                "documento": x["doc"].pk,
                "editore": x["doc"].source.publisher,
                "titolo": x["doc"].current_version.title[:200],
                "url": x["doc"].canonical_url,
                "relazione": relation,
                "citazione": quote[:300],
                "indipendente": own,
            }
        )
        result["independent"] += relation == "conferma"
        result["contested"] |= relation == "contesta" and own
    return result
