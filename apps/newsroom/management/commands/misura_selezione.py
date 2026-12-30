import hashlib
import json
from datetime import datetime

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.newsroom.measure import report


def code_fingerprint() -> str:
    """Impronta del codice applicativo misurato: stesso valore, stesso codice."""
    digest = hashlib.sha256()
    for path in sorted((settings.BASE_DIR / "apps").rglob("*.py")):
        if "migrations" not in path.parts:
            digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


class Command(BaseCommand):
    help = (
        "Misura flusso, risonanza, abbinamenti e selezione. Non modifica nulla, salvo --ricalcola-risonanza. "
        "Per un confronto riproducibile: ripristina lo stesso backup in due database e misura con lo stesso --istante."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--etichetta", default="", help="Nome del file in docs/misure/ (predefinito: istante-codice)"
        )
        parser.add_argument(
            "--istante",
            default="",
            help="Istante della misura (ISO 8601, es. 2026-12-26T18:04:48Z): per confronti sugli stessi dati",
        )
        parser.add_argument(
            "--ricalcola-risonanza",
            action="store_true",
            help="Prima della misura ricalcola la risonanza a quell'istante, senza rete (scrive nel database: "
            "usalo solo su una copia)",
        )

    def handle(self, *args, etichetta="", istante="", ricalcola_risonanza=False, **opts):
        from django.utils import timezone

        now = datetime.fromisoformat(istante.replace("Z", "+00:00")) if istante else timezone.now()
        giro = None
        if ricalcola_risonanza:
            from apps.newsroom.resonance import refresh

            giro = refresh(now=now, network=False)
        data = report(now)
        data["codice"] = code_fingerprint()
        data["database"] = settings.DATABASES["default"]["NAME"]
        if giro is not None:
            data["giro_risonanza"] = {k: v for k, v in giro.items() if isinstance(v, int | float | str)}
        etichetta = etichetta or f"{now.strftime('%Y%m%dT%H%M%SZ')}-{data['codice']}"
        dest = settings.BASE_DIR / "docs/misure"
        dest.mkdir(parents=True, exist_ok=True)
        path = dest / f"{etichetta}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n")
        f, c, sel = data["flusso"], data["copertura"], data["selezione"]
        self.stdout.write(f"Ingressi: {data['ingressi']}")
        self.stdout.write(f"Documenti: {f['tutti']['per_stato']}")
        self.stdout.write(f"Storie: {f['storie_per_stato']}")
        self.stdout.write(f"Coda: {c['coda']}")
        self.stdout.write(f"Segnali: {data['segnali']['giudizi']}")
        self.stdout.write(f"Eco: {data['eco']['giudizi']}")
        self.stdout.write(
            f"Selezione: entrate per risonanza {sel['entrate_per_risonanza']}, uscite {sel['uscite_per_risonanza']}, "
            f"spostate {sel['spostate']}"
        )
        self.stdout.write(self.style.SUCCESS(f"Salvato in {path.relative_to(settings.BASE_DIR)}"))
