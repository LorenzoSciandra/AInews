"""Coda persistente e scheduler, con il tempo simulato."""

from datetime import UTC, datetime, timedelta

import pytest
import time_machine
from django.utils import timezone

from apps.jobs.models import Heartbeat, Job
from apps.jobs.queue import HANDLERS, claim, enqueue, fail, handler, recover_expired, run_one
from apps.jobs.tasks import tick
from apps.sources.health import system_health
from apps.sources.models import Source

pytestmark = pytest.mark.django_db
T0 = datetime(2026, 12, 26, 8, 0, tzinfo=UTC)


@pytest.fixture
def boom():
    calls = []

    @handler("prova_fallisce")
    def _boom(payload):
        calls.append(payload)
        raise RuntimeError("guasto simulato")

    yield calls
    HANDLERS.pop("prova_fallisce", None)


def test_errore_ritentato_con_attesa_crescente_poi_isolato(boom):
    with time_machine.travel(T0, tick=False) as clock:
        job, _ = enqueue("prova_fallisce", {}, "k1", max_attempts=3)
        waits = []
        for _attempt in range(3):
            assert run_one("w") is not None
            job.refresh_from_db()
            if job.state == Job.State.DEAD:
                break
            assert job.state == Job.State.FAILED
            waits.append((job.run_after - timezone.now()).total_seconds())
            assert claim("w") is None  # non prima del tempo
            clock.move_to(job.run_after + timedelta(seconds=1))
        assert job.state == Job.State.DEAD and "guasto simulato" in job.last_error
        assert waits == sorted(waits) and waits[0] >= 60


def test_prenotazione_scaduta_recuperata():
    with time_machine.travel(T0, tick=False) as clock:
        enqueue("noop", {}, "k2")
        job = claim("worker-interrotto")
        assert job.state == Job.State.RUNNING
        assert recover_expired() == 0
        clock.shift(timedelta(hours=2))
        assert recover_expired() == 1
        job.refresh_from_db()
        assert job.state == Job.State.QUEUED and "ripresa" in job.last_error
        assert claim("altro-worker").pk == job.pk


def test_fail_dopo_troppe_prenotazioni():
    job, _ = enqueue("noop", {}, "k3", max_attempts=1)
    job = claim("w")
    fail(job, "errore")
    job.refresh_from_db()
    assert job.state == Job.State.DEAD


def test_tick_idempotente_e_scadenzato(registry):
    with time_machine.travel(T0, tick=False) as clock:
        first = tick()
        active = Source.objects.filter(status="attiva").exclude(kind="manuale").count()
        assert first["accodate"] == active
        jobs = Job.objects.count()
        assert tick()["accodate"] == 0 and Job.objects.count() == jobs  # stesso istante: nessun duplicato
        # Le raccolte sono distribuite nel tempo, non tutte insieme.
        times = sorted(Job.objects.filter(kind="fetch_source").values_list("run_after", flat=True))
        assert times[-1] - times[0] >= timedelta(seconds=15 * (active - 1))
        assert Heartbeat.objects.get(name="scheduler").detail["accodate"] == 0
        clock.shift(timedelta(minutes=5))
        tick()
        assert (
            Job.objects.count() == jobs
        )  # le fonti non sono ancora dovute: next_due_at è nullo ma il lavoro esiste già


def test_controllo_giornaliero_anche_se_la_fonte_non_e_dovuta(registry):
    """Garanzia: almeno un controllo ogni 24 ore anche con cadenza lunga o scadenze spostate."""
    with time_machine.travel(T0, tick=False) as clock:
        Source.objects.filter(status="attiva").update(last_success_at=T0, next_due_at=T0 + timedelta(days=7))
        assert tick()["accodate"] == 0 and tick()["controlli_giornalieri"] == 0
        clock.move_to(T0 + timedelta(hours=23, minutes=59))
        assert tick()["controlli_giornalieri"] == 0
        clock.move_to(T0 + timedelta(hours=24, minutes=1))
        summary = tick()
        active = Source.objects.filter(status="attiva").exclude(kind="manuale").count()
        assert summary["controlli_giornalieri"] == active
        assert tick()["controlli_giornalieri"] == 0  # già in coda
        keys = Job.objects.filter(payload__trigger="controllo_giornaliero").values_list(
            "idempotency_key", flat=True
        )
        assert all(k.endswith("2026-12-27") for k in keys)


def test_retry_after_rispettato_dallo_scheduler(registry):
    with time_machine.travel(T0, tick=False):
        s = Source.objects.get(slug="deepmind")
        s.retry_after_until = T0 + timedelta(hours=1)
        s.last_success_at = T0
        s.save()
        tick()
        assert not Job.objects.filter(payload__source_id=s.pk).exists()


def test_salute_segnala_scheduler_e_worker_assenti(registry):
    with time_machine.travel(T0, tick=False) as clock:
        alerts = " ".join(system_health()["alerts"])
        assert "scheduler" in alerts.lower() and "worker" in alerts.lower()
        tick()
        Heartbeat.objects.create(name="w1", role="worker", last_seen=timezone.now())
        alerts = " ".join(system_health()["alerts"]).lower()
        assert "nessun worker" not in alerts and "scheduler" not in alerts
        clock.shift(timedelta(hours=1))
        alerts = " ".join(system_health()["alerts"]).lower()
        assert "worker" in alerts


def test_salute_fonte_dopo_24_ore_senza_successo(registry):
    with time_machine.travel(T0, tick=False):
        s = Source.objects.get(slug="agid")
        s.last_success_at = T0 - timedelta(hours=25)
        s.last_attempt_at = T0
        s.consecutive_failures = 3
        s.save()
        assert s.health in {"senza successo da 24 ore", "in errore"}
        assert any("agid" in a for a in system_health()["alerts"])
