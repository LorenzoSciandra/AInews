import json

from django.core.management.base import BaseCommand

from apps.newsroom.automation import run
from apps.newsroom.bulletins import trusted_source
from apps.sources.models import Source


class Command(BaseCommand):
    help = "Simula la selezione. --esegui rispetta pausa, intervallo e limiti di pubblicazione."

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--esegui", action="store_true")
        group.add_argument(
            "--abilita-fonti",
            action="store_true",
            help="Configurazione iniziale delle fonti originali compatibili",
        )

    def handle(self, *args, **opts):
        if opts["abilita_fonti"]:
            ids = [
                s.pk
                for s in Source.objects.filter(
                    status="attiva", terms_status__in=["verificate", "con_condizioni"]
                )
                if trusted_source(s) and s.slug != "pmlr"
            ]
            n = Source.objects.filter(pk__in=ids, auto_publish=False).update(auto_publish=True)
            self.stdout.write(f"Fonti abilitate ora: {n}")
            return
        self.stdout.write(json.dumps(run(preview=not opts["esegui"]), ensure_ascii=False, indent=2))
