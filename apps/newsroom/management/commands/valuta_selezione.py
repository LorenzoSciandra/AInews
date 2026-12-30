import json

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.newsroom.evaluation import evaluate, shortlist_quality


class Command(BaseCommand):
    help = (
        "Riassume i giudizi alla cieca: Precision@8 per configurazione, meritevoli per gruppo e fonte, tempi."
    )

    def add_arguments(self, parser):
        parser.add_argument("--giorni", type=int, default=7)
        parser.add_argument("--salva", default="", help="Nome del file JSON in docs/misure/")

    def handle(self, *args, giorni=7, salva="", **opts):
        data = evaluate(giorni) | {"struttura_della_selezione": shortlist_quality()}
        text = json.dumps(data, ensure_ascii=False, indent=2, default=str)
        if salva:
            path = settings.BASE_DIR / "docs/misure" / f"{salva}.json"
            path.write_text(text + "\n")
            self.stdout.write(self.style.SUCCESS(f"Salvato in {path.relative_to(settings.BASE_DIR)}"))
        else:
            self.stdout.write(text)
