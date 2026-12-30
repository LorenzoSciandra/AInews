import signal
import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.jobs.tasks import tick


class Command(BaseCommand):
    help = "Avvia lo scheduler: accoda le fonti in scadenza e garantisce il controllo giornaliero."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Esegue un solo giro ed esce")
        parser.add_argument("--interval", type=int, default=None, help="Secondi fra un giro e l'altro")

    def handle(self, *args, once=False, interval=None, **opts):
        interval = interval or settings.AINEWS["SCHEDULER_INTERVAL_S"]
        stop = {"now": False}

        def _stop(*_):
            stop["now"] = True

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)
        self.stdout.write(f"Scheduler avviato (giro ogni {interval} s)")
        while not stop["now"]:
            close_old_connections()
            try:
                summary = tick()
                self.stdout.write(f"giro: {summary}")
            except Exception as exc:  # il giro successivo riprova: lo scheduler non deve morire
                self.stderr.write(f"errore nel giro: {exc}")
            if once:
                break
            for _ in range(interval):
                if stop["now"]:
                    break
                time.sleep(1)
        self.stdout.write("Scheduler arrestato")
