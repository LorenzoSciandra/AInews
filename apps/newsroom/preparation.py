"""Dossier di preparazione di una storia: tutto ciò che serve prima di scrivere, senza servizi a pagamento.

Riusa il materiale che l'assistente riceverebbe (`assistant.build_dossier`) e lo arricchisce con dati già nel
database: differenze fra le versioni dei documenti, estratti consentiti, originali, affermazioni già pubblicate,
contraddizioni e domande aperte. Dichiara sempre quando abbiamo solo un estratto e non il testo integrale.
"""

from __future__ import annotations

import difflib
import re

from apps.sources.seed import DISCOVERY

from .models import Evidence, Revision, Story

DEFAULT_EXCERPT = 4000
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE_RE.split(text or "") if s.strip()]


def version_diff(previous, current) -> dict | None:
    """Frasi aggiunte e tolte fra due versioni di un documento, con titolo e metadati cambiati."""
    if previous is None or current is None:
        return None
    old, new = _sentences(previous.summary), _sentences(current.summary)
    added, removed = [], []
    for op in difflib.ndiff(old, new):
        if op.startswith("+ "):
            added.append(op[2:])
        elif op.startswith("- "):
            removed.append(op[2:])
    meta = []
    for key in ("linked_repos", "cited_dois", "version"):
        a, b = (previous.metadata or {}).get(key), (current.metadata or {}).get(key)
        if a != b:
            meta.append({"campo": key, "prima": a, "dopo": b})
    return {
        "from": previous.number,
        "to": current.number,
        "title_changed": previous.title != current.title,
        "old_title": previous.title,
        "added": added[:8],
        "removed": removed[:8],
        "meta": meta,
        "fetched_at": current.fetched_at,
    }


def _excerpt(doc, version) -> dict:
    limit = doc.source.excerpt_chars or DEFAULT_EXCERPT
    text = version.summary or ""
    return {
        "text": text,
        "chars": len(text),
        "limit": limit,
        "only_excerpt": True,  # non conserviamo mai il testo integrale: lo diciamo sempre
        "terms": doc.source.get_terms_status_display(),
        "terms_notes": doc.source.terms_notes,
        "truncated": len(text) >= limit - 5,
    }


def build(story: Story) -> dict:
    from .assistant import build_dossier
    from .readiness import original_status

    base = build_dossier(story)
    docs = []
    for d in base["docs"]:
        version = d["version"]
        doc = version.document
        previous = doc.versions.filter(number__lt=version.number).order_by("-number").first()
        docs.append(
            {
                "n": d["n"],
                "publisher": d["publisher"],
                "title": version.title,
                "role": d["role"],
                "source_role": d["source_role"],
                "discovery": doc.source.slug in DISCOVERY,
                "url": "" if doc.url_flagged else d["url"],
                "date": d["date"],
                "versions": doc.versions.count(),
                "diff": version_diff(previous, version),
                "excerpt": _excerpt(doc, version),
            }
        )
    published = story.published_revision
    covered = []
    if published:
        for c in published.claims.all().order_by("order"):
            covered.append(
                {
                    "text": c.text,
                    "kind": c.get_kind_display(),
                    "where": f"r{published.number} di questa storia",
                }
            )
    entity_ids = list(story.entities.values_list("pk", flat=True))
    if entity_ids:
        others = (
            Story.objects.public()
            .filter(entities__in=entity_ids)
            .exclude(pk=story.pk)
            .exclude(collection=Story.Collection.SYNTHETIC)
            .select_related("published_revision")
            .distinct()[:5]
        )
        for o in others:
            for c in o.published_revision.claims.all().order_by("order")[:3]:
                covered.append(
                    {
                        "text": c.text,
                        "kind": c.get_kind_display(),
                        "where": o.published_revision.title[:90],
                        "url": o.get_absolute_url(),
                    }
                )
    contradictions = []
    revs = Revision.objects.filter(story=story)
    for ev in Evidence.objects.filter(claim__revision__in=revs, stance="contesta").select_related(
        "claim", "document_version__document__source"
    ):
        contradictions.append(
            {
                "text": ev.claim.text,
                "by": ev.document_version.document.source.publisher,
                "kind": "contestazione registrata",
            }
        )
    for sd in story.story_documents.filter(role="contestazione").select_related("document__source"):
        contradictions.append(
            {"text": sd.document.title, "by": sd.document.source.publisher, "kind": "documento contestante"}
        )
    originals = []
    for link in story.original_links.all():
        originals.append(
            {"identifier": link.identifier, "status": link.get_status_display(), "conflicts": link.conflicts}
        )
        for c in link.conflicts or []:
            contradictions.append({"text": c, "by": link.identifier, "kind": "da controllare sull'originale"})
    open_questions = []
    original = original_status(story)
    if not original["ok"]:
        open_questions.append(original["label"])
    if published and published.uncertain:
        open_questions.append(f"Già dichiarato incerto: {published.uncertain}")
    if any(d["discovery"] for d in docs):
        open_questions.append(
            "Una segnalazione dice che se ne parla, non che è vero: ogni fatto va ritrovato nella fonte originale."
        )
    if docs:
        open_questions.append(
            "Abbiamo solo estratti dei documenti, non il testo integrale: numeri e citazioni vanno controllati "
            "sull'originale prima di scriverli."
        )
    for d in docs:
        if d["diff"] and (d["diff"]["added"] or d["diff"]["removed"] or d["diff"]["meta"]):
            open_questions.append(
                f"Il documento {d['n']} ({d['publisher']}) è cambiato fra la versione {d['diff']['from']} e la "
                f"{d['diff']['to']}: le affermazioni già scritte reggono ancora?"
            )
    return {
        "docs": docs,
        "related": base["related"],
        "originals": originals,
        "covered": covered,
        "contradictions": contradictions,
        "open_questions": open_questions,
        "paid_services": False,
    }
