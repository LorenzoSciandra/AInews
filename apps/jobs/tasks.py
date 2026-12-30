"""Handler delle attività e giro dello scheduler."""

from __future__ import annotations

import logging
from datetime import timedelta

from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from apps.sources.models import Source

from .models import Job
from .queue import beat, enqueue, handler, recover_expired

log = logging.getLogger("ainews.scheduler")


@handler("fetch_source")
def task_fetch_source(payload: dict) -> dict:
    from apps.sources.ingest import fetch_source

    source = Source.objects.get(pk=payload["source_id"])
    run = fetch_source(
        source, trigger=payload.get("trigger", "scheduler"), backfill=payload.get("backfill", False)
    )
    return {"run": run.pk, "esito": run.outcome, "nuovi": run.items_new, "candidati": run.candidates_created}


@handler("publication_event")
def task_publication_event(payload: dict) -> dict:
    from apps.newsroom.services import process_publication_event

    return process_publication_event(payload["event_id"])


@handler("check_resources")
def task_check_resources(payload: dict) -> dict:
    from apps.library.checks import check_all

    return check_all()


@handler("refresh_resonance")
def task_refresh_resonance(payload: dict) -> dict:
    from apps.newsroom.resonance import refresh

    return refresh()


@handler("prepare_drafts")
def task_prepare_drafts(payload: dict) -> dict:
    from io import StringIO

    from django.core.management import call_command

    out = StringIO()
    call_command("prepara_bozze", massimo=payload.get("massimo"), stdout=out)
    return {"esito": out.getvalue().strip().splitlines()[-1:]}


def tick(now=None) -> dict:
    """Un giro dello scheduler. Idempotente: si può eseguire più volte senza duplicare lavoro."""
    from apps.newsroom.models import PublicationEvent

    now = now or timezone.now()
    summary = {"accodate": 0, "controlli_giornalieri": 0, "recuperate": recover_expired(), "eventi": 0}
    active = Source.objects.filter(status=Source.Status.ACTIVE).exclude(kind=Source.Kind.MANUAL)

    due = active.filter(Q(next_due_at__isnull=True) | Q(next_due_at__lte=now)).order_by(
        "priority", "next_due_at"
    )
    pending_ids = set(
        Job.objects.filter(
            kind="fetch_source", state__in=[Job.State.QUEUED, Job.State.RUNNING, Job.State.FAILED]
        ).values_list("payload__source_id", flat=True)
    )
    index = 0
    for source in due:
        if source.retry_after_until and source.retry_after_until > now:
            continue
        if source.pk in pending_ids:
            continue  # c'è già una raccolta in attesa: con il worker fermo non si accumulano duplicati
        slot = (source.next_due_at or now).strftime("%Y%m%dT%H%M")
        _, created = enqueue(
            "fetch_source",
            {"source_id": source.pk, "trigger": "scheduler"},
            f"raccolta:{source.slug}:{slot}",
            run_after=now + timedelta(seconds=15 * index),  # distribuisce gli accessi nel tempo
            priority=source.priority,
        )
        summary["accodate"] += int(created)
        index += 1

    # Garanzia: ogni fonte automatica attiva ha almeno un controllo ogni 24 ore.
    stale = active.filter(Q(last_success_at__isnull=True) | Q(last_success_at__lt=now - timedelta(hours=24)))
    for source in stale:
        pending = Job.objects.filter(
            kind="fetch_source",
            payload__source_id=source.pk,
            state__in=[Job.State.QUEUED, Job.State.RUNNING, Job.State.FAILED],
        ).exists()
        if pending:
            continue
        _, created = enqueue(
            "fetch_source",
            {"source_id": source.pk, "trigger": "controllo_giornaliero"},
            f"controllo-giornaliero:{source.slug}:{now:%Y-%m-%d}",
            priority=1,
        )
        summary["controlli_giornalieri"] += int(created)

    for event in PublicationEvent.objects.filter(processed_at__isnull=True, attempts__lt=5)[:200]:
        _, created = enqueue(
            "publication_event", {"event_id": event.pk}, f"evento:{event.pk}:{event.attempts}", priority=2
        )
        summary["eventi"] += int(created)

    enqueue("check_resources", {}, f"verifica-biblioteca:{now:%G-W%V}", priority=9)
    enqueue("rotate_social", {}, f"rotazione-social:{now:%G-W%V}", priority=9)

    # Risonanza: ogni poche ore (eco interna sempre, segnali esterni se consentiti in configurazione).
    from django.conf import settings as dj_settings

    every = max(1, dj_settings.AINEWS.get("RESONANCE", {}).get("every_hours", 2))
    slot = now.replace(minute=0, second=0, microsecond=0, hour=now.hour - now.hour % every)
    enqueue("refresh_resonance", {}, f"risonanza:{slot:%Y%m%dT%H}", priority=6)

    # Redazione assistita: una volta al giorno, dopo le 7, solo se accesa e con un numero di bozze > 0.
    from django.conf import settings

    enqueue("original_candidates", {}, f"originali:{timezone.localdate(now).isoformat()}", priority=8)
    assistant = settings.AINEWS.get("ASSISTANT", {})
    local = timezone.localtime(now)
    if assistant.get("enabled") and assistant.get("daily_drafts", 0) > 0 and local.hour >= 7:
        enqueue(
            "prepare_drafts",
            {"massimo": assistant["daily_drafts"]},
            f"bozze-assistite:{local:%Y-%m-%d}",
            priority=5,
        )
    from apps.newsroom.automation import schedule

    schedule(now, 15 * index)
    beat("scheduler", "scheduler", **summary)
    cache.set("ainews:scheduler:last_tick", now.isoformat(), None)
    log.info("giro dello scheduler: %s", summary)
    return summary


@handler("translate_public")
def task_translate_public(payload: dict) -> dict:
    import fcntl
    import subprocess

    from django.conf import settings
    from django.core.management import call_command

    if not settings.LOCAL_TRANSLATION:
        return {"attiva": False}
    work = settings.BASE_DIR / ".runtime/translation"
    with (work / "catalog.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        call_command("catalogo")
        subprocess.run(
            [
                work / "venv/bin/python",
                settings.BASE_DIR / "scripts/traduci.py",
                *[lang for lang, _ in settings.LANGUAGES if lang != "it"],
            ],
            check=True,
            timeout=240,
        )
    if settings.SOCIAL_EXPORT and payload.get("revision_id"):
        rev = payload["revision_id"]
        enqueue("prepare_social", {"revision_id": rev}, f"social:tradotte:{rev}", priority=8)
    return {"attiva": True}


@handler("prepare_social")
def task_social(payload):
    from django.conf import settings

    from apps.public.social import export

    if not settings.SOCIAL_EXPORT:
        return {"attiva": False}
    from apps.public.social import timings

    codes = export(payload["revision_id"], only_missing=True)
    done = [t for t in timings() if t["revisione"] == payload["revision_id"] and t["lingua"] in codes]
    return {"lingue": codes, "secondi": {t["lingua"]: t["secondi"] for t in done}}


@handler("rotate_social")
def task_rotate_social(payload):
    from apps.public.social import rotate

    return rotate()


@handler("original_candidates")
def task_originals(payload):
    from io import StringIO

    from django.conf import settings
    from django.core.management import call_command

    out = StringIO()
    call_command(
        "collega_originali",
        rete=settings.ORIGINALS_NETWORK,
        segui_confermati=settings.ORIGINALS_NETWORK,
        stdout=out,
    )
    return {"riepilogo": out.getvalue().splitlines()[-1]}


@handler("auto_publish")
def task_auto_publish(payload):
    from apps.newsroom.automation import run

    return run()


@handler("agents")
def task_agents(payload):
    """Un giro della redazione automatica. Dura diversi minuti: rinnova la propria prenotazione a ogni passaggio."""
    from apps.newsroom.agents.desk import run

    from .queue import renew

    return run(keep_alive=lambda: renew("agents"))
