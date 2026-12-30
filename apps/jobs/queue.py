"""Coda persistente su PostgreSQL con prenotazione atomica (SKIP LOCKED) e scadenza."""

from __future__ import annotations

import logging
import os
import socket
import traceback
from collections.abc import Callable
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Heartbeat, Job

log = logging.getLogger("ainews.jobs")
LONG_LEASE_S = 1800  # un passaggio degli agenti sul processore può durare parecchi minuti
HANDLERS: dict[str, Callable[[dict], dict | None]] = {}


def handler(kind: str):
    def register(fn):
        HANDLERS[kind] = fn
        return fn

    return register


def worker_name() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def enqueue(
    kind: str, payload: dict, key: str, *, run_after=None, priority: int = 5, max_attempts: int | None = None
) -> tuple[Job, bool]:
    """Accoda in modo idempotente. Restituisce (job, creato)."""
    try:
        with transaction.atomic():
            job = Job.objects.create(
                kind=kind,
                payload=payload,
                idempotency_key=key[:255],
                priority=priority,
                run_after=run_after or timezone.now(),
                max_attempts=max_attempts or settings.AINEWS["JOB_MAX_ATTEMPTS"],
            )
            return job, True
    except IntegrityError:
        return Job.objects.get(idempotency_key=key[:255]), False


def renew(kind: str) -> None:
    """Prolunga la prenotazione di un'attività lunga ancora viva, così nessuno la riprende a metà."""
    Job.objects.filter(kind=kind, state=Job.State.RUNNING, locked_by=worker_name()).update(
        locked_until=timezone.now() + timedelta(seconds=LONG_LEASE_S)
    )


def claim(worker: str, kinds: list[str] | None = None, exclude: list[str] | None = None) -> Job | None:
    """Prenota un'attività in una transazione breve; l'esecuzione avviene fuori."""
    now = timezone.now()
    with transaction.atomic():
        qs = Job.objects.select_for_update(skip_locked=True).filter(
            state__in=[Job.State.QUEUED, Job.State.FAILED], run_after__lte=now
        )
        if kinds:
            qs = qs.filter(kind__in=kinds)
        if exclude:
            qs = qs.exclude(kind__in=exclude)
        job = qs.order_by("priority", "run_after", "id").first()
        if job is None:
            return None
        job.state = Job.State.RUNNING
        job.locked_by = worker
        job.locked_until = now + timedelta(seconds=settings.AINEWS["JOB_LEASE_S"])
        job.attempts += 1
        job.save(update_fields=["state", "locked_by", "locked_until", "attempts", "updated_at"])
        return job


def complete(job: Job, result: dict | None = None) -> None:
    Job.objects.filter(pk=job.pk, locked_by=job.locked_by).update(
        state=Job.State.DONE,
        result=result or {},
        finished_at=timezone.now(),
        locked_until=None,
        last_error="",
    )


def fail(job: Job, error: str) -> None:
    now = timezone.now()
    if job.attempts >= job.max_attempts:
        state, run_after = Job.State.DEAD, now
    else:
        state, run_after = Job.State.FAILED, now + timedelta(seconds=min(60 * 2**job.attempts, 6 * 3600))
    Job.objects.filter(pk=job.pk).update(
        state=state, last_error=error[:4000], run_after=run_after, locked_until=None, locked_by=""
    )


def recover_expired() -> int:
    """Rimette in coda le prenotazioni scadute (worker interrotto)."""
    now = timezone.now()
    expired = Job.objects.filter(state=Job.State.RUNNING, locked_until__lt=now)
    count = 0
    for job in expired:
        if job.attempts >= job.max_attempts:
            Job.objects.filter(pk=job.pk, state=Job.State.RUNNING).update(
                state=Job.State.DEAD, last_error="Prenotazione scaduta troppe volte", locked_until=None
            )
        else:
            count += Job.objects.filter(pk=job.pk, state=Job.State.RUNNING).update(
                state=Job.State.QUEUED,
                last_error="Prenotazione scaduta: worker interrotto, attività ripresa",
                locked_until=None,
                locked_by="",
                run_after=now,
            )
    return count


def run_one(worker: str, kinds: list[str] | None = None, exclude: list[str] | None = None) -> Job | None:
    import apps.jobs.tasks  # noqa: F401  registra gli handler

    job = claim(worker, kinds, exclude)
    if job is None:
        return None
    fn = HANDLERS.get(job.kind)
    if fn is None:
        fail(job, f"Tipo di attività sconosciuto: {job.kind}")
        return job
    try:
        result = fn(job.payload) or {}
    except Exception as exc:  # l'errore viene registrato e l'attività ritentata con attesa crescente
        log.exception("attività %s fallita", job.kind, extra={"job": job.pk})
        fail(job, f"{exc.__class__.__name__}: {exc}\n{traceback.format_exc(limit=5)}")
    else:
        complete(job, result)
    return job


def beat(name: str, role: str, **detail) -> None:
    Heartbeat.objects.update_or_create(
        name=name, defaults={"role": role, "last_seen": timezone.now(), "detail": detail}
    )
