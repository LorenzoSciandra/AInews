import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.jobs.queue import beat, run_one, worker_name


class Command(BaseCommand):
    help = "Avvia un worker: esegue le attività in coda (raccolta, eventi di pubblicazione, verifiche)."

    def add_arguments(self, parser):
        parser.add_argument("--burst", action="store_true", help="Svuota la coda ed esce")
        parser.add_argument("--max-jobs", type=int, default=0)
        parser.add_argument(
            "--solo", action="append", help="Esegue solo questo tipo di attività (ripetibile)"
        )
        parser.add_argument("--escludi", action="append", help="Lascia ad altri questo tipo di attività")

    def handle(self, *args, burst=False, max_jobs=0, solo=None, escludi=None, **opts):
        name = worker_name()
        stop = {"now": False}

        def _stop(*_):
            stop["now"] = True

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)
        done = 0
        role = "agenti" if solo == ["agents"] else "worker"  # chi raccoglie si controlla a parte
        last_beat = 0.0
        self.stdout.write(f"Worker {name} avviato")
        while not stop["now"]:
            close_old_connections()
            if time.monotonic() - last_beat > 30:
                beat(name, role, eseguite=done)
                last_beat = time.monotonic()
            job = run_one(name, solo, escludi)
            if job is None:
                if burst:
                    break
                time.sleep(2)
                continue
            done += 1
            self.stdout.write(f"{job.kind} #{job.pk} → eseguita")
            if max_jobs and done >= max_jobs:
                break
        beat(name, role, eseguite=done, arrestato=True)
        self.stdout.write(f"Worker arrestato dopo {done} attività")
