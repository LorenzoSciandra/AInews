from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.sources.ingest import fetch_source
from apps.sources.models import Source


class Command(BaseCommand):
    help = (
        "Raccolta singola di una o più fonti (rete reale, oppure --file per un'acquisizione da file locale)."
    )

    def add_arguments(self, parser):
        parser.add_argument("slugs", nargs="*", help="Slug delle fonti; vuoto = tutte le fonti attive")
        parser.add_argument("--file", help="Usa questo file al posto della rete (una sola fonte)")
        parser.add_argument(
            "--backfill",
            action="store_true",
            help="Recupero storico: date originali, nessun avviso ai lettori",
        )

    def handle(self, *args, slugs, file=None, backfill=False, **opts):
        if slugs:
            sources = list(Source.objects.filter(slug__in=slugs))
            missing = set(slugs) - {s.slug for s in sources}
            if missing:
                raise CommandError(f"Fonti sconosciute: {', '.join(sorted(missing))}")
        else:
            sources = list(
                Source.objects.filter(status=Source.Status.ACTIVE).exclude(kind=Source.Kind.MANUAL)
            )
        if file and len(sources) != 1:
            raise CommandError("--file richiede esattamente una fonte")
        body = Path(file).read_bytes() if file else None
        failures = 0
        for source in sources:
            run = fetch_source(
                source,
                trigger="file" if file else ("recupero_storico" if backfill else "manuale"),
                body_override=body,
                backfill=backfill,
            )
            failures += run.outcome == "errore"
            line = (
                f"{source.slug:<24} {run.get_outcome_display():<26} trovati {run.items_found:>4} · nuovi {run.items_new:>4} "
                f"· aggiornati {run.items_updated:>3} · candidati {run.candidates_created:>3}"
            )
            if run.error:
                line += f" · {run.error[:140]}"
            self.stdout.write(line)
        if failures:
            self.stderr.write(f"{failures} fonti in errore")
