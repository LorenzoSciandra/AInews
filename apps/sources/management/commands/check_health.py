import sys

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.sources.health import system_health
from apps.sources.models import Source


class Command(BaseCommand):
    help = "Stato di salute: scheduler, worker, coda e fonti. Esce con codice 1 se ci sono allarmi."

    def add_arguments(self, parser):
        parser.add_argument("--quiet", action="store_true")

    def handle(self, *args, quiet=False, **opts):
        h = system_health()
        tz = timezone.get_current_timezone()
        if not quiet:
            self.stdout.write(
                f"Fonti attive controllate con successo nelle ultime 24 ore: {h['ok_24h_count']}/{h['active_count']}"
            )
            self.stdout.write(f"Coda: {h['queued']} in attesa, {h['running']} in esecuzione")
            for s in Source.objects.order_by("status", "slug"):
                last = (
                    timezone.localtime(s.last_success_at, tz).strftime("%d/%m %H:%M")
                    if s.last_success_at
                    else "—"
                )
                self.stdout.write(
                    f"  {s.slug:<24} {s.get_status_display():<20} {s.health:<26} ultimo successo {last}"
                )
        for a in h["alerts"]:
            self.stdout.write(self.style.WARNING(f"ALLARME: {a}"))
        if h["alerts"]:
            sys.exit(1)
