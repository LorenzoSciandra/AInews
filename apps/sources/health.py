"""Stato di salute del sistema: separa l'allarme tecnico dalla dicitura pubblica «Nessuna novità»."""

from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from apps.jobs.models import Heartbeat, Job

from .models import Source


def system_health(now=None) -> dict:
    now = now or timezone.now()
    interval = settings.AINEWS["SCHEDULER_INTERVAL_S"]
    alerts = []
    sched = Heartbeat.objects.filter(role="scheduler").order_by("-last_seen").first()
    if sched is None or now - sched.last_seen > timedelta(seconds=interval * 3):
        alerts.append(
            "Scheduler assente: nessun giro recente"
            + (f" (ultimo {sched.last_seen:%d/%m %H:%M} UTC)" if sched else "")
        )
    # Filtro in Python: in SQL un exclude su una chiave JSON assente scarterebbe anche i battiti normali.
    workers = [
        h
        for h in Heartbeat.objects.filter(role="worker", last_seen__gte=now - timedelta(minutes=3))
        if not (h.detail or {}).get("arrestato")
    ]
    if not workers:
        alerts.append("Nessun worker attivo negli ultimi 3 minuti")
    stuck = Job.objects.filter(state=Job.State.QUEUED, run_after__lt=now - timedelta(minutes=30)).count()
    if stuck:
        alerts.append(f"Coda bloccata: {stuck} attività in attesa da oltre 30 minuti")
    dead = Job.objects.filter(state=Job.State.DEAD, updated_at__gte=now - timedelta(days=1)).count()
    if dead:
        alerts.append(f"{dead} attività isolate dopo troppi errori nelle ultime 24 ore")
    active = list(Source.objects.filter(status=Source.Status.ACTIVE).exclude(kind=Source.Kind.MANUAL))
    ok_24h = [s for s in active if s.last_success_at and now - s.last_success_at <= timedelta(hours=24)]
    for s in active:
        if s.consecutive_failures >= 3:
            alerts.append(
                f"Fonte {s.slug}: {s.consecutive_failures} fallimenti consecutivi ({s.last_error[:80]})"
            )
        elif s.last_attempt_at and (
            s.last_success_at is None or now - s.last_success_at > timedelta(hours=24)
        ):
            alerts.append(f"Fonte {s.slug}: nessun controllo riuscito nelle ultime 24 ore")
        if s.zero_streak >= 8:
            alerts.append(
                f"Fonte {s.slug}: {s.zero_streak} raccolte consecutive senza elementi, controllare il parser"
            )
    last_success = max((s.last_success_at for s in active if s.last_success_at), default=None)
    missing = [s for s in active if s not in ok_24h]
    return {
        "alerts": alerts,
        "active_count": len(active),
        "ok_24h_count": len(ok_24h),
        "coverage_ratio": (len(ok_24h) / len(active)) if active else 0,
        "last_success": last_success,
        "missing_sources": missing,
        "scheduler_last": sched.last_seen if sched else None,
        "queued": Job.objects.filter(state__in=[Job.State.QUEUED, Job.State.FAILED]).count(),
        "running": Job.objects.filter(state=Job.State.RUNNING).count(),
    }


def public_coverage(now=None) -> dict:
    """Ciò che il lettore deve sapere: ultimo controllo e fonti mancanti (senza dettagli tecnici)."""
    now = now or timezone.now()
    active = Source.objects.filter(status=Source.Status.ACTIVE).exclude(kind=Source.Kind.MANUAL)
    last = active.filter(last_success_at__isnull=False).order_by("-last_success_at").first()
    failing = active.filter(
        Q(last_success_at__isnull=True, last_attempt_at__isnull=False)
        | Q(last_success_at__lt=now - timedelta(hours=24))
        | Q(consecutive_failures__gte=3)
    )
    never = active.filter(last_attempt_at__isnull=True)
    return {
        "last_check": last.last_success_at if last else None,
        "partial": failing.exists() or never.exists(),
        "failing": [{"name": s.name, "since": s.failing_since or s.last_success_at} for s in failing],
        "never": [s.name for s in never],
        "active": active.count(),
    }
