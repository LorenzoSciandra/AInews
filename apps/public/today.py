"""Selezione di «Oggi» e riepilogo del giorno per Europe/Rome."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import F, Q
from django.utils import timezone

from apps.newsroom.interest import LEAD_MIN
from apps.newsroom.models import Revision, Story

ROME = ZoneInfo("Europe/Rome")


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """Inizio e fine di un giorno di calendario a Roma, in UTC: 23 o 25 ore nei giorni del cambio d'ora."""
    start = datetime.combine(day, time.min, tzinfo=ROME)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=ROME)
    return start.astimezone(ZoneInfo("UTC")), end.astimezone(ZoneInfo("UTC"))


def rome_today(now=None) -> date:
    return (now or timezone.now()).astimezone(ROME).date()


def public_stories():
    return Story.objects.public().select_related("published_revision").prefetch_related("topics", "entities")


def current_public():
    """Base comune di Oggi, edizioni, novità e rettifiche: solo attualità pubblicata, mai storico né esempi."""
    return public_stories().filter(collection=Story.Collection.CURRENT, is_backfill=False)


def changed_between(start, end=None):
    """Storie di attualità con un cambiamento pubblico rilevante (nuova o aggiornamento) nella finestra."""
    qs = current_public().filter(last_public_change_at__gte=start)
    if end is not None:
        qs = qs.filter(last_public_change_at__lt=end)
    return qs


PUBLIC_EVENT_KINDS = [Revision.Kind.INITIAL, Revision.Kind.SUBSTANTIAL, Revision.Kind.CORRECTION]


def edition_between(start, end) -> list:
    """Edizione di un giorno ricostruita dalle pubblicazioni avvenute allora, con la revisione allora visibile.

    Un aggiornamento successivo non toglie la storia dall'edizione passata: la segnala come aggiornata dopo.
    """
    revs = (
        Revision.objects.filter(
            published_at__gte=start,
            published_at__lt=end,
            state__in=[Revision.State.PUBLISHED, Revision.State.SUPERSEDED],
            kind__in=PUBLIC_EVENT_KINDS,
            announce=True,
            story__in=current_public(),
        )
        .select_related("story")
        .order_by("story_id", "-number")
    )
    shown = {}
    for rev in revs:
        shown.setdefault(rev.story_id, rev)  # l'ultima revisione pubblicata entro la fine della giornata
    stories = list(current_public().filter(pk__in=shown))
    for story in stories:
        story.shown_revision = shown[story.pk]
        story.updated_later = story.published_revision.number > story.shown_revision.number
    return stories


def select_main(stories, limit: int | None = None, per_group: int | None = None) -> tuple[list, list]:
    """Ordina per collocazione e punteggio, limitando lo spazio di ciascun gruppo di origine."""
    cfg = settings.AINEWS
    limit = limit or cfg["MAX_TODAY_STORIES"]
    per_group = per_group or cfg["MAX_PER_ORIGIN_GROUP"]

    def rev(s):
        return getattr(s, "shown_revision", None) or s.published_revision

    rank = {"evidenza": 0, "tematico": 1}
    ordered = sorted(
        stories,
        key=lambda s: (
            rank.get(rev(s).importance, 2),
            -float(s.score_total),
            -(s.last_public_change_at.timestamp() if s.last_public_change_at else 0),
        ),
    )
    main, rest, groups = [], [], {}
    for s in ordered:
        if rev(s).importance == "archivio":
            rest.append(s)
            continue
        g = s.origin_group or s.pk
        if len(main) < limit and groups.get(g, 0) < per_group:
            main.append(s)
            groups[g] = groups.get(g, 0) + 1
        else:
            rest.append(s)
    return main, rest


def chosen_by_hand(story) -> bool:
    """Una persona ha messo la storia in evidenza: vale più del calcolo dell'interesse."""
    rev = story.published_revision
    return rev.importance == "evidenza" and not rev.automatic


def for_everyone(story) -> bool:
    return story.published_revision.importance != "archivio" and (
        story.interest >= LEAD_MIN or chosen_by_hand(story)
    )


RECENT_DAYS = 7  # oltre, una storia appena pubblicata racconta un fatto precedente e lo dice


def home_age(story, now) -> float:
    """Giorni trascorsi per chi legge: dal fatto, oppure dall'ultimo aggiornamento sostanziale."""
    rev = getattr(story, "shown_revision", None) or story.published_revision
    changed = story.last_public_change_at or rev.published_at
    days = max(0.0, (now - changed).total_seconds() / 86400) if changed else 0.0
    if story.event_date and rev.kind == Revision.Kind.INITIAL:
        # Pubblicare oggi un fatto di due mesi fa non lo rende una novità.
        days = max(days, float((timezone.localdate(now) - story.event_date).days))
    return days


def home_value(story, now) -> float:
    """Quanto una storia merita la prima pagina adesso: interesse, qualità, età.

    Metà del valore viene dall'interesse per chi legge e metà dal punteggio editoriale. L'età toglie punti ogni
    giorno, ma meno a ciò che interessa a molti: una scoperta importante resta settimane, un rilascio pochi giorni.
    """
    value = 12.5 * story.interest + 0.5 * float(story.score_total)
    if chosen_by_hand(story):
        value += 8
    days = home_age(story, now)
    if days <= 1:
        return value + 10
    return value - (days - 1) * (5 - story.interest)


def _latest(story) -> float:
    """A parità di valore viene prima ciò che è uscito, o cambiato, più di recente."""
    return -story.last_public_change_at.timestamp() if story.last_public_change_at else 0.0


def home_selection(now, start=None) -> dict:
    """Prima pagina: le novità del giorno, più quelle che continuano a valere se il giorno è povero.

    - con almeno MIN_TODAY_STORIES novità per tutti, le storie precedenti lasciano il posto;
    - altrimenti restano le precedenti di maggior valore, sempre con la loro data e un'etichetta;
    - se non bastano, si aggiungono al massimo due storie dell'archivio storico;
    - le storie per chi sviluppa o studia hanno una sezione propria e aprono la pagina solo se non c'è altro.
    Una storia sospesa, sostituita o di esempio non rientra mai: la base è sempre `public_stories`.
    """
    cfg = settings.AINEWS
    minimum, per_group = cfg["MIN_TODAY_STORIES"], cfg["MAX_PER_ORIGIN_GROUP"]
    fresh = list(changed_between(start or now - timedelta(hours=24)))
    fresh_ids = {s.pk for s in fresh}
    general = [s for s in fresh if for_everyone(s)]
    older, kept, groups = [], [], Counter(s.origin_group or s.pk for s in general)
    if len(general) < minimum:
        older = (
            current_public()
            .filter(last_public_change_at__gte=now - timedelta(days=cfg["KEEP_DAYS"]))
            .exclude(pk__in=fresh_ids)
        )
        ranked = sorted(
            (s for s in older if for_everyone(s)), key=lambda s: (-home_value(s, now), _latest(s), -s.pk)
        )
        # Prima si varia l'origine; se la pagina resta corta, conta di più non lasciarla vuota.
        for limit in (per_group, None):
            for s in ranked:
                if len(general) + len(kept) >= minimum:
                    break
                group = s.origin_group or s.pk
                if s in kept or (limit and groups[group] >= limit):
                    continue
                groups[group] += 1
                kept.append(s)
        missing = minimum - len(general) - len(kept)
        if missing > 0:
            history = (
                public_stories()
                .filter(collection=Story.Collection.HISTORICAL, interest__gte=LEAD_MIN)
                .exclude(pk__in=fresh_ids)
            )
            kept += sorted(history, key=lambda s: (-s.interest, -float(s.score_total), -s.pk))[
                : min(2, missing)
            ]
    for s in fresh:
        s.home_label = "vale_ancora" if home_age(s, now) > RECENT_DAYS else ""
    for s in kept:
        s.home_label = "archivio" if s.collection == Story.Collection.HISTORICAL else "vale_ancora"
    # Una storia dell'archivio storico completa la pagina, non la apre se c'è attualità.
    front = sorted(
        general + kept, key=lambda s: (s.home_label == "archivio", -home_value(s, now), _latest(s), -s.pk)
    )
    general_ids = {s.pk for s in general}
    technical = sorted(
        (s for s in fresh if s.pk not in general_ids), key=lambda s: (-home_value(s, now), _latest(s), -s.pk)
    )
    if not front:
        # Meglio una notizia per specialisti, anche dei giorni scorsi, che una pagina vuota.
        if not technical:
            older = [s for s in older if s.published_revision.importance != "archivio"]
            kept = technical = sorted(older, key=lambda s: (-home_value(s, now), _latest(s), -s.pk))[:minimum]
            for s in kept:
                s.home_label = "vale_ancora"
        front, technical = technical, []
    return {"front": front, "technical": technical, "fresh": fresh, "kept": kept}


def corrections_between(start, end=None):
    qs = Revision.objects.filter(
        kind=Revision.Kind.CORRECTION,
        published_at__gte=start,
        state__in=[Revision.State.PUBLISHED, Revision.State.SUPERSEDED],
        story__in=current_public(),
    ).select_related("story")
    if end is not None:
        qs = qs.filter(published_at__lt=end)
    return qs.order_by("-published_at")


def updates_for_read(read: dict[str, int], since=None):
    """Revisioni sostanziali e rettifiche pubblicate dopo la versione letta dal lettore."""
    if not read:
        return []
    stories = current_public().filter(uid__in=list(read.keys()))
    out = []
    for s in stories:
        seen = read.get(str(s.uid), 0)
        newer = s.revisions.filter(
            number__gt=seen, state__in=["pubblicata", "superata"], kind__in=["sostanziale", "rettifica"]
        )
        if since is not None:
            newer = newer.filter(published_at__gte=since)
        latest = newer.order_by("-number").first()
        if latest:
            out.append({"story": s, "revision": latest})
    return sorted(out, key=lambda x: x["revision"].published_at, reverse=True)


def parse_read_param(value: str) -> dict[str, int]:
    """«uid:3,uid:1» → {uid: 3}. Ignora tutto ciò che non è ben formato."""
    read = {}
    for part in (value or "").split(",")[:200]:
        if ":" in part:
            uid, _, num = part.partition(":")
            uid = uid.strip()
            if len(uid) == 36 and num.strip().isdigit():
                read[uid] = int(num)
    return read


def week_digest(now=None):
    now = now or timezone.now()
    return changed_between(now - timedelta(days=7)).order_by(F("last_public_change_at").desc())


__all__ = ["Q"]
