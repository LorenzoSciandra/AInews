from django.core.management.base import BaseCommand

from apps.library.checks import check_all


class Command(BaseCommand):
    help = "Verifica che i link della biblioteca rispondano e registra data ed esito."

    def handle(self, *args, **opts):
        for slug, status in check_all().items():
            self.stdout.write(f"{slug:<40} {status}")
