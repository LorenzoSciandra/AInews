"""Selezione del giorno, campione degli esclusi e misure del lavoro di redazione.

Tre domande per il direttore editoriale:
- quali 5–10 storie meritano oggi il mio tempo?
- ciò che il sistema lascia fuori meritava di entrare? (campione giornaliero con giudizio)
- quanto costa e quanto rende il lavoro? (tempi, doppioni, fusioni sbagliate, rettifiche)
"""

from __future__ import annotations

import random
import statistics
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.core import signing
from django.db.models import Min, Q
from django.utils import timezone

from apps.sources.models import Document, FetchRun

from .models import ChangeLog, ClusterSuggestion, Revision, SelectionAudit, ShortlistEntry, Story

SAMPLED_TRIAGES = ("rinviato", "escluso")
MIN_JUDGEMENTS = 8
EDIT_CAP_SECONDS = 45 * 60


def _cfg(key, default):
    return settings.AINEWS.get(key, default)


def rome_day(now=None) -> date:
    from apps.public.today import rome_today

    return rome_today(now)


# --- Selezione del giorno ------------------------------------------------------------------


def _main_topic_slug(story) -> str:
    from apps.public.templatetags.ainews import main_topic

    t = main_topic(story)
    return t.slug if t else ""


def _ready(story) -> bool:
    from .services import validate_revision

    draft = story.revisions.filter(state__in=["bozza", "in_revisione"]).order_by("-number").first()
    return bool(draft and validate_revision(draft, sensitive_ack=True).ok)


def _reason(story, profile) -> str:
    base = story.novelty_why or "Candidata con punteggio alto"
    if story.resonance and story.resonance_why:
        base += f". Risonanza {story.resonance}/4: {story.resonance_why}"
    flag = profile(story)
    return f"{base}. {flag}" if flag else base


def daily_shortlist(now=None, size: int | None = None, record: bool = True, *, weight=None) -> list[dict]:
    """Da 5 a 10 storie su cui lavorare oggi: prima gli aggiornamenti, poi le candidate migliori.

    Due corsie. Metà dei posti nuovi va al solo valore editoriale, e la popolarità non può toglierli; gli altri
    seguono il valore più un peso limitato per la risonanza recente. Varietà: come in Oggi, al massimo due
    storie per gruppo di origine e tre per tema. Le storie rinviate restano fuori fino alla data.
    """
    now = now or timezone.now()
    size = max(5, min(10, size or _cfg("SHORTLIST_SIZE", 8)))
    current = Story.Collection.CURRENT
    active = Q(snoozed_until__isnull=True) | Q(snoozed_until__lte=now)
    base = Story.objects.filter(collection=current).filter(active).prefetch_related("topics")

    updates = list(
        base.filter(state=Story.State.PUBLISHED, needs_attention=True).order_by("-score_total")[:3]
    )
    from .resonance import profile, selection_score

    pool = list(
        base.filter(state__in=[Story.State.CANDIDATE, Story.State.WORKING]).order_by(
            "-score_total", "-entered_queue_at"
        )[:300]
    )
    per_group = _cfg("MAX_PER_ORIGIN_GROUP", 2)
    picked, groups, topics = [], {}, {}
    for s in updates:
        picked.append({"story": s, "kind": "aggiornamento", "reason": "Novità su una storia già pubblicata"})

    def fits(s) -> bool:
        group = s.origin_group or f"storia-{s.pk}"
        topic = _main_topic_slug(s)
        if groups.get(group, 0) >= per_group or topics.get(topic, 0) >= 3:
            return False
        groups[group] = groups.get(group, 0) + 1
        topics[topic] = topics.get(topic, 0) + 1
        return True

    # Prima corsia: metà dei posti per solo valore editoriale. La popolarità non può toglierli: una scoperta
    # importante che nessuno ha ancora ripreso deve poter entrare quanto una molto discussa.
    protected = len(picked) + max(1, (size - len(picked)) // 2)
    by_value = sorted(pool, key=lambda s: (float(s.score_total), s.novelty + s.impact, s.entered_queue_at))
    taken = set()
    for s in reversed(by_value):
        if len(picked) >= protected:
            break
        if fits(s):
            taken.add(s.pk)
            reason = _reason(s, profile) + ". Scelta per valore editoriale, indipendente dalla popolarità"
            picked.append({"story": s, "kind": "nuova", "reason": reason, "lane": "valore"})
    # Seconda corsia: valore editoriale più un peso limitato per la risonanza recente.
    pool.sort(key=lambda s: (selection_score(s, now, weight=weight), s.entered_queue_at), reverse=True)
    left = []
    for s in pool:
        if s.pk in taken:
            continue
        if len(picked) >= size:
            break
        if not fits(s):
            left.append(s)
            continue
        lane = "risonanza" if selection_score(s, now, weight=weight) > float(s.score_total) else "valore"
        picked.append({"story": s, "kind": "nuova", "reason": _reason(s, profile), "lane": lane})
    # Poche fonti attive: si arriva comunque a 5, dichiarando che la varietà non è garantita.
    for s in left:
        if len(picked) >= 5:
            break
        picked.append(
            {
                "story": s,
                "kind": "nuova",
                "reason": f"{s.novelty_why or 'Candidata'} (stessa origine o tema di altre)",
            }
        )
    day = rome_day(now)
    for rank, item in enumerate(picked, start=1):
        s = item["story"]
        item["rank"] = rank
        item["ready"] = _ready(s)
        if record:
            ShortlistEntry.objects.get_or_create(
                day=day,
                story=s,
                defaults={
                    "rank": rank,
                    "kind": item["kind"],
                    "score": s.score_total,
                    "reason": item["reason"][:300],
                },
            )
    return picked


# --- Campione dei rinviati e degli esclusi ---------------------------------------------------


def audit_sample(day: date | None = None, n: int = 10, days: int = 7) -> list[Document]:
    """Campione del giorno, uguale per tutta la giornata: metà rinviati, metà esclusi, non ancora giudicati."""
    day = day or rome_day()
    since = timezone.now() - timedelta(days=days)
    judged = SelectionAudit.objects.values("document_id")
    rng = random.Random(day.toordinal())
    out: list[Document] = []
    pools = {}
    for triage in SAMPLED_TRIAGES:
        ids = list(
            Document.objects.filter(triage=triage, first_seen_at__gte=since)
            .exclude(pk__in=judged)
            .order_by("pk")
            .values_list("pk", flat=True)[:2000]
        )
        rng.shuffle(ids)
        pools[triage] = ids
    half = n // 2
    chosen = pools["rinviato"][:half] + pools["escluso"][: n - half]
    # Se uno dei due gruppi è scarso, si completa con l'altro.
    rest = pools["rinviato"][half:] + pools["escluso"][n - half :]
    chosen += rest[: max(0, n - len(chosen))]
    docs = {
        d.pk: d for d in Document.objects.filter(pk__in=chosen).select_related("source", "current_version")
    }
    for pk in chosen:
        if pk in docs:
            out.append(docs[pk])
    return out


def record_verdict(
    doc: Document, verdict: str, user, note: str = "", readmit: bool = False
) -> SelectionAudit:
    total = (doc.prescore or {}).get("total")
    audit = SelectionAudit.objects.create(
        document=doc,
        triage=doc.triage,
        triage_reason=doc.triage_reason[:2000],
        prescore_total=Decimal(str(total)) if total is not None else None,
        verdict=verdict,
        note=note[:400],
        reviewer=user,
    )
    if readmit and verdict == SelectionAudit.Verdict.DESERVED:
        readmit_as_candidate(doc, user, why="Riammesso dal campione degli esclusi: giudicato «meritava»")
        audit.readmitted = True
        audit.save(update_fields=["readmitted"])
    return audit


def readmit_as_candidate(doc: Document, user, why: str):
    from django.db import transaction

    from .models import Topic
    from .pipeline import apply_route, keys_for, match_topics, prescore

    version = doc.current_version
    topics = match_topics(f"{version.title} {version.summary}", list(Topic.objects.all())) or list(
        doc.source.default_topics.all()
    )
    name = user.get_username() if user else "sistema"
    with transaction.atomic():
        apply_route(
            doc,
            version,
            doc.source,
            "candidate",
            {
                "score": prescore(doc, version, doc.source, topics),
                "topics": topics,
                "keys": keys_for(doc, version),
                "why": f"{why} ({name})",
            },
        )


def audit_stats(days: int = 30) -> dict:
    """Quanti giudizi, quanti «meritava» per stato e che cosa suggeriscono per le soglie."""
    since = timezone.now() - timedelta(days=days)
    audits = list(SelectionAudit.objects.filter(created_at__gte=since).select_related("document__source"))
    rows = []
    for triage, label in [("rinviato", "Rinviati per capacità"), ("escluso", "Esclusi come non pertinenti")]:
        group = [a for a in audits if a.triage == triage]
        deserved = [a for a in group if a.verdict == "meritava"]
        decided = [a for a in group if a.verdict != "incerto"]
        rate = len(deserved) / len(decided) if decided else None
        scores = [float(a.prescore_total) for a in deserved if a.prescore_total is not None]
        sources = {}
        for a in deserved:
            sources[a.document.source.name] = sources.get(a.document.source.name, 0) + 1
        rows.append(
            {
                "triage": triage,
                "label": label,
                "total": len(group),
                "deserved": len(deserved),
                "right": len([a for a in group if a.verdict == "giusto"]),
                "unsure": len([a for a in group if a.verdict == "incerto"]),
                "rate": round(rate * 100) if rate is not None else None,
                "min_score": min(scores) if scores else None,
                "median_score": round(statistics.median(scores), 1) if scores else None,
                "sources": sorted(sources.items(), key=lambda kv: -kv[1])[:3],
                "advice": _advice(triage, len(decided), rate, sources),
            }
        )
    return {"rows": rows, "total": len(audits), "days": days}


def _advice(triage: str, decided: int, rate: float | None, sources: dict) -> str:
    if decided < MIN_JUDGEMENTS:
        return f"Servono almeno {MIN_JUDGEMENTS} giudizi decisi per un'indicazione (ora {decided})."
    top = ", ".join(name for name, _ in sorted(sources.items(), key=lambda kv: -kv[1])[:2])
    if triage == "rinviato" and rate >= 0.25:
        return (
            "Un rinviato su quattro o più meritava: il limite di candidati per raccolta è stretto. "
            f"Alzalo in amministrazione per le fonti più colpite{f' ({top})' if top else ''}."
        )
    if triage == "escluso" and rate >= 0.15:
        return (
            "Il filtro di pertinenza scarta documenti utili: rivedi parole chiave e temi"
            f"{f' per {top}' if top else ''}."
        )
    return "Le soglie reggono: nessun intervento suggerito."


# --- Misure del lavoro di redazione ----------------------------------------------------------


def opened_token(now=None) -> str:
    """Firma l'ora di apertura del modulo di modifica: misura il tempo di lavoro senza JavaScript."""
    return signing.dumps((now or timezone.now()).timestamp(), salt="ainews.edit")


def editing_seconds(token: str | None, now=None) -> int:
    if not token:
        return 0
    try:
        opened = signing.loads(token, salt="ainews.edit", max_age=12 * 3600)
    except signing.BadSignature:
        return 0
    elapsed = (now or timezone.now()).timestamp() - float(opened)
    return int(max(0, min(EDIT_CAP_SECONDS, elapsed)))


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    values = sorted(values)
    k = min(len(values) - 1, max(0, round(q * (len(values) - 1))))
    return values[k]


def newsroom_metrics(days: int = 30, now=None) -> dict:
    now = now or timezone.now()
    since = now - timedelta(days=days)
    firsts = list(
        Revision.objects.filter(kind="iniziale", published_at__gte=since, story__collection="attualita")
        .select_related("story")
        .annotate(first_seen=Min("story__story_documents__document__first_seen_at"))
    )
    detect_h = [
        (r.published_at - r.first_seen).total_seconds() / 3600
        for r in firsts
        if r.published_at and r.first_seen
    ]
    story_ids = [r.story_id for r in firsts]
    seconds_by_story: dict[int, int] = {}
    for log in ChangeLog.objects.filter(story_id__in=story_ids, action="bozza_modificata"):
        seconds_by_story[log.story_id] = seconds_by_story.get(log.story_id, 0) + int(
            (log.details or {}).get("secondi", 0)
        )
    minutes = [v / 60 for v in seconds_by_story.values() if v > 0]
    logs = ChangeLog.objects.filter(at__gte=since)
    merges = logs.filter(action="unione").count()
    undone = logs.filter(action="unione_annullata").count()
    splits = logs.filter(action="separazione").count()
    suggestions = ClusterSuggestion.objects.filter(created_at__gte=since)
    corrections = Revision.objects.filter(
        kind="rettifica", published_at__gte=since, story__collection="attualita"
    ).count()
    published = Revision.objects.filter(
        published_at__gte=since, announce=True, story__collection="attualita"
    ).count()
    entries = list(ShortlistEntry.objects.filter(created_at__gte=since).select_related("story"))
    sl_published = sum(1 for e in entries if e.story.published_revision_id)
    sl_discarded = sum(1 for e in entries if e.story.state == Story.State.DISCARDED)
    runs = FetchRun.objects.filter(started_at__gte=since)
    recovered = sum(int((r.diagnostics or {}).get("recovered", 0)) for r in runs)
    deferred = sum(int((r.diagnostics or {}).get("deferred", 0)) for r in runs)
    triage_counts = {
        t: Document.objects.filter(first_seen_at__gte=since, triage=t).exclude(source__kind="manuale").count()
        for t in ["candidato", "rinviato", "escluso", "archivio", "raccolto"]
    }
    return {
        "days": days,
        "first_count": len(firsts),
        "detect_median_h": round(statistics.median(detect_h), 1) if detect_h else None,
        "detect_p90_h": round(_pct(detect_h, 0.9), 1) if detect_h else None,
        "minutes_median": round(statistics.median(minutes)) if minutes else None,
        "minutes_measured": len(minutes),
        "merges": merges,
        "undone": undone,
        "splits": splits,
        "wrong_merge_rate": round(undone / merges * 100) if merges else None,
        "suggestions_open": suggestions.filter(status="aperta").count(),
        "suggestions_united": suggestions.filter(status="unite").count(),
        "suggestions_separate": suggestions.filter(status="separate").count(),
        "corrections": corrections,
        "published": published,
        "correction_rate": round(corrections / published * 100) if published else None,
        "shortlist_total": len(entries),
        "shortlist_published": sl_published,
        "shortlist_discarded": sl_discarded,
        "shortlist_days": len({e.day for e in entries}),
        "recovered": recovered,
        "deferred": deferred,
        "triage": triage_counts,
        "since": since,
    }


def day_start(day: date) -> datetime:
    from apps.public.today import day_bounds

    return day_bounds(day)[0]
