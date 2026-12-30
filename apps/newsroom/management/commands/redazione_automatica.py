import json

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.newsroom.agents import desk, scout
from apps.newsroom.agents.engine import status


class Command(BaseCommand):
    help = "Redazione automatica: mostra che cosa sceglierebbe (--proposte) o esegue un giro adesso."

    def add_arguments(self, parser):
        parser.add_argument(
            "--proposte", action="store_true", help="Solo l'elenco del Cercatore, senza scrivere"
        )
        parser.add_argument("--massimo", type=int, default=None, help="Storie da preparare in questo giro")

        parser.add_argument(
            "--rifai",
            type=int,
            metavar="STORIA",
            help="Riscrive una bozza degli agenti mai toccata da una persona",
        )

    def handle(self, *args, proposte=False, massimo=None, rifai=None, **opts):
        now = timezone.now()
        self.stdout.write(f"Motore: {status()['reason']}")
        if rifai:
            self.stdout.write(json.dumps(desk.redo(rifai, now=now), ensure_ascii=False, indent=2))
            return
        if proposte:
            short = desk.page_is_short(now)
            self.stdout.write(
                "Prima pagina: " + ("sotto il minimo, cerco anche indietro" if short else "completa")
            )
            for x in scout.shortlist(now, page_is_short=short):
                v = x["doc"].current_version
                flag = f"  [persona: {x['delicate']}]" if x["delicate"] else ""
                self.stdout.write(
                    f"{x['value']:6} · {x['interest']} · {x['doc'].source.slug} · {v.title[:110]}{flag}"
                )
            return
        self.stdout.write(json.dumps(desk.run(now=now, limit=massimo), ensure_ascii=False, indent=2))
