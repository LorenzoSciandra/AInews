"""Valutazione alla cieca della selezione.

Ogni giorno il curatore giudica, senza vedere punteggi né provenienza, gli otto proposti nelle due configurazioni
(con e senza risonanza) e un campione di sospese, rinviati, esclusi e lavori arXiv rimasti fuori. Da qui:
Precision@8 per configurazione, casi meritevoli per gruppo e per fonte, tempi di scoperta.

Un campione parziale non misura il richiamo sull'intero flusso: dice solo se nei gruppi campionati ci sono casi
meritevoli e con che frequenza.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.sources.models import Document

from .models import BlindJudgment, ShortlistEntry, Story
from .selection import rome_day

GROUPS = {
    "con_risonanza": "Selezione con risonanza",
    "senza_risonanza": "Selezione senza risonanza",
    "sospesa": "Storia sospesa",
    "rinviato": "Documento rinviato",
    "escluso": "Documento escluso",
    "arxiv_fuori": "Lavoro arXiv rimasto fuori",
}
CONFIGS = ("con_risonanza", "senza_risonanza")


def _weight() -> float:
    return settings.AINEWS.get("RESONANCE", {}).get("weight", 4)


def _story_item(story: Story) -> dict:
    doc = story.primary_document()
    v = doc.current_version if doc else None
    return {
        "item": f"storia:{story.pk}",
        "story": story,
        "document": doc,
        "titolo": story.working_title,
        "fonte": doc.source.name if doc else "",
        "estratto": (v.summary if v else "")[:600],
        "url": doc.canonical_url if doc else "",
        "pubblicato": doc.published_at if doc else None,
        "rilevato": doc.first_seen_at if doc else story.entered_queue_at,
    }


def _doc_item(doc: Document) -> dict:
    v = doc.current_version
    return {
        "item": f"documento:{doc.pk}",
        "story": None,
        "document": doc,
        "titolo": doc.title,
        "fonte": doc.source.name,
        "estratto": (v.summary if v else "")[:600],
        "url": doc.canonical_url,
        "pubblicato": doc.published_at,
        "rilevato": doc.first_seen_at,
    }


def blind_batch(now=None, day: date | None = None, per_group: int = 4) -> list[dict]:
    """Gli elementi del giorno, in ordine casuale ma stabile per tutta la giornata."""
    from .measure import _in_scope, _shortlist

    now = now or timezone.now()
    day = day or rome_day()
    rng = random.Random(day.toordinal())
    items: dict[str, dict] = {}

    def add(item: dict, group: str):
        items.setdefault(item["item"], {**item, "gruppi": []})["gruppi"].append(group)

    stories = {s.pk: s for s in Story.objects.filter(collection=Story.Collection.CURRENT)}
    for group, weight in (("con_risonanza", _weight()), ("senza_risonanza", 0)):
        for row in _shortlist(now, weight):
            if row["storia"] in stories:
                add(_story_item(stories[row["storia"]]), group)
    suspended = list(_in_scope(now).filter(state=Story.State.SUSPENDED).order_by("pk"))
    rng.shuffle(suspended)
    for s in suspended[:per_group]:
        add(_story_item(s), "sospesa")
    since = now - timedelta(days=7)
    recent = Document.objects.filter(first_seen_at__gte=since, first_seen_at__lte=now).select_related(
        "source", "current_version"
    )
    for triage in ("rinviato", "escluso"):
        pool = list(recent.filter(triage=triage).exclude(source__slug__startswith="arxiv").order_by("pk"))
        rng.shuffle(pool)
        for d in pool[:per_group]:
            add(_doc_item(d), triage)
    arxiv = list(
        recent.filter(
            source__slug__startswith="arxiv", triage__in=["rinviato", "escluso", "archivio"]
        ).order_by("pk")
    )
    rng.shuffle(arxiv)
    for d in arxiv[:per_group]:
        add(_doc_item(d), "arxiv_fuori")
    out = list(items.values())
    rng.shuffle(out)
    return out


def daily_batch(day: date, now=None) -> list[dict]:
    """L'elenco della giornata, salvato alla prima apertura e uguale per tutti i revisori e le sessioni."""
    from datetime import datetime

    from .models import BlindSample

    sample = BlindSample.objects.filter(day=day).first()
    if sample is None:
        data = []
        for item in blind_batch(now=now, day=day):
            row = dict(item)
            for key in ("story", "document"):
                row[key] = row[key].pk if row[key] else None
            for key in ("rilevato", "pubblicato"):
                row[key] = row[key].isoformat() if row[key] else None
            data.append(row)
        try:
            with transaction.atomic():
                sample = BlindSample.objects.create(day=day, items=data)
        except IntegrityError:  # un altro revisore l'ha appena salvato: vale il suo
            sample = BlindSample.objects.get(day=day)
    rows = []
    for row in sample.items:
        item = dict(row)
        for key in ("rilevato", "pubblicato"):
            item[key] = datetime.fromisoformat(item[key]) if item[key] else None
        rows.append(item)
    return rows


def record(
    item_key: str, verdict: str, user, now=None, day: date | None = None, *, batch=None
) -> BlindJudgment:
    if verdict not in BlindJudgment.Verdict.values:
        raise ValueError("Giudizio non valido.")
    day = day or rome_day()
    rows = daily_batch(day, now) if batch is None else batch
    item = next((x for x in rows if x["item"] == item_key), None)
    if item is None:
        raise ValueError("Elemento non presente nella valutazione di oggi.")
    try:
        with transaction.atomic():
            return BlindJudgment.objects.create(
                day=day,
                item=item_key,
                story_id=getattr(item["story"], "pk", item["story"]),
                document_id=getattr(item["document"], "pk", item["document"]),
                groups=item["gruppi"],
                source=item["fonte"][:80],
                first_published_at=item["pubblicato"],
                first_seen_at=item["rilevato"],
                verdict=verdict,
                reviewer=user,
            )
    except IntegrityError as exc:
        raise ValueError("Elemento già giudicato oggi.") from exc


def _rate(c: Counter) -> float | None:
    decided = c["merita"] + c["non_merita"]
    return round(c["merita"] / decided, 2) if decided else None


def _hours(delta) -> float:
    return round(delta.total_seconds() / 3600, 1)


def evaluate(days: int = 7, today: date | None = None) -> dict:
    today = today or rome_day()
    rows = list(BlindJudgment.objects.filter(day__gt=today - timedelta(days=days), day__lte=today))
    by_group: dict[str, Counter] = defaultdict(Counter)
    by_source: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        for g in r.groups:
            by_group[g][r.verdict] += 1
        if not set(r.groups) & set(CONFIGS):
            by_source[r.source][r.verdict] += 1
    # Una classifica completa è una singola giornata per un singolo revisore.
    daily = defaultdict(Counter)
    for r in rows:
        for cfg in CONFIGS:
            if cfg in r.groups:
                daily[(cfg, r.day, r.reviewer_id)][r.verdict] += 1
    complete = {
        cfg: [
            c["merita"] for (k, _, _), c in daily.items() if k == cfg and c.total() == 8 and not c["incerto"]
        ]
        for cfg in CONFIGS
    }
    only = {
        cfg: [
            {"elemento": r.item, "giudizio": r.verdict, "giorno": r.day.isoformat()}
            for r in rows
            if cfg in r.groups and not set(CONFIGS) - {cfg} & set(r.groups)
        ]
        for cfg in CONFIGS
    }
    worthy = [r for r in rows if r.verdict == "merita"]
    acquisition = [
        _hours(r.first_seen_at - r.first_published_at)
        for r in worthy
        if r.first_published_at and r.first_seen_at
    ]
    to_shortlist = []
    for r in worthy:
        if r.story_id and r.first_seen_at:
            first = ShortlistEntry.objects.filter(story_id=r.story_id).order_by("created_at").first()
            if first:
                to_shortlist.append(_hours(first.created_at - r.first_seen_at))
    return {
        "giorni": days,
        "giudizi": len(rows),
        "giorni_con_giudizi": len({r.day for r in rows}),
        "precision_at_8": {
            cfg: round(sum(counts) / (8 * len(counts)), 4) if counts else None
            for cfg, counts in complete.items()
        },
        "classifiche_complete": {cfg: len(counts) for cfg, counts in complete.items()},
        "quota_decisi": {cfg: _rate(by_group[cfg]) for cfg in CONFIGS},
        "per_gruppo": {g: dict(c) | {"quota_meritevoli": _rate(c)} for g, c in by_group.items()},
        "per_fonte_fuori_selezione": {s: dict(c) for s, c in sorted(by_source.items())},
        "solo_in_una_configurazione": only,
        "ore_dalla_pubblicazione_alla_raccolta": {
            "mediana": median(acquisition) if acquisition else None,
            "casi": len(acquisition),
        },
        "ore_dalla_raccolta_alla_selezione": {
            "mediana": median(to_shortlist) if to_shortlist else None,
            "casi": len(to_shortlist),
        },
        "avvertenza": "Campione parziale: non misura il richiamo sull'intero flusso.",
    }


def shortlist_quality(now=None) -> dict:
    """Diversità e ridondanza degli otto proposti: senza giudizi umani, solo dalla struttura."""
    from .measure import _shortlist
    from .models import ClusterSuggestion

    now = now or timezone.now()
    ids = [r["storia"] for r in _shortlist(now, _weight())]
    stories = list(Story.objects.filter(pk__in=ids).prefetch_related("topics"))
    groups = Counter(s.origin_group or "—" for s in stories)
    topics = Counter(t.slug for s in stories for t in s.topics.all())
    similar = ClusterSuggestion.objects.filter(story_id__in=ids, other_id__in=ids, status="aperta").count()
    return {
        "storie": len(stories),
        "gruppi_di_origine_distinti": len(groups),
        "gruppo_piu_presente": groups.most_common(1)[0] if groups else None,
        "temi_distinti": len(topics),
        "coppie_forse_stesso_evento": similar,
    }
