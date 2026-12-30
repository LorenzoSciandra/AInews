import json
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.sources.ingest import fetch_source
from apps.sources.models import Source

DEFAULT_DIR = Path(settings.BASE_DIR) / "fixtures" / "snapshot-2026-12-26"


class Command(BaseCommand):
    help = "Esempio ripetibile offline: acquisisce l'istantanea reale del 26/12/2026 senza rete."

    def add_arguments(self, parser):
        parser.add_argument("--dir", default=str(DEFAULT_DIR))

    def handle(self, *args, dir, **opts):
        folder = Path(dir)
        manifest = json.loads((folder / "MANIFEST.json").read_text(encoding="utf-8"))
        self.stdout.write(manifest["descrizione"])
        # La finestra di attualità si misura dal momento dell'istantanea: il risultato è lo stesso in ogni giorno.
        snapshot_time = datetime.fromisoformat(manifest["scaricato_il"].replace("Z", "+00:00"))
        for filename, meta in manifest["file"].items():
            source = Source.objects.get(slug=meta["fonte"])
            run = fetch_source(
                source,
                trigger="offline",
                body_override=(folder / filename).read_bytes(),
                reference_now=snapshot_time,
            )
            self.stdout.write(
                f"{source.slug:<24} {run.get_outcome_display():<24} trovati {run.items_found:>3} · nuovi {run.items_new:>3} "
                f"· candidati {run.candidates_created:>3}  ← {filename} (da {meta['url'][:60]}…)"
            )
