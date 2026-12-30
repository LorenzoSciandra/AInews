"""Estrae un campione riproducibile di documenti e lo salva con metodo e ID, pronto per i giudizi."""

import json
import random

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.sources.models import Document


class Command(BaseCommand):
    help = (
        "Campione casuale riproducibile (seme fisso) di documenti di una fonte, filtrati per stato e motivo. "
        "Salva ID, titoli e metodo in docs/misure/<nome>.json con le colonne dei giudizi da compilare."
    )

    def add_arguments(self, parser):
        parser.add_argument("--fonte", required=True)
        parser.add_argument("--stato", default="")
        parser.add_argument("--motivo", default="", help="Testo contenuto nel motivo dello stato")
        parser.add_argument("-n", type=int, default=20)
        parser.add_argument("--seme", type=int, default=20261226)
        parser.add_argument("--nome", required=True)

    def handle(self, *args, fonte, stato="", motivo="", n=20, seme=20261226, nome, **opts):
        qs = Document.objects.filter(source__slug=fonte)
        if stato:
            qs = qs.filter(triage=stato)
        if motivo:
            qs = qs.filter(triage_reason__icontains=motivo)
        ids = sorted(qs.values_list("pk", flat=True))
        chosen = sorted(random.Random(seme).sample(ids, min(n, len(ids))))
        docs = {d.pk: d for d in Document.objects.filter(pk__in=chosen)}
        data = {
            "metodo": {
                "fonte": fonte,
                "stato": stato or "qualsiasi",
                "motivo_contiene": motivo or "—",
                "popolazione": len(ids),
                "campione": len(chosen),
                "seme": seme,
                "estrazione": "random.Random(seme).sample(ID ordinati, n), poi ordinati per ID",
                "comando": f"manage.py campione_documenti --fonte {fonte} --stato {stato} --motivo '{motivo}' "
                f"-n {n} --seme {seme} --nome {nome}",
            },
            "giudizi": {
                "pertinenza_ml": "Il lavoro riguarda machine learning o IA? (sì / no / incerto), con motivo",
                "importanza": "Merita l'attenzione di un lettore di AI News? Giudizio separato, del curatore",
            },
            "documenti": [
                {
                    "id": pk,
                    "titolo": docs[pk].title,
                    "indirizzo": docs[pk].canonical_url,
                    "pertinenza_ml": "",
                    "motivo_pertinenza": "",
                    "importanza": "",
                }
                for pk in chosen
            ],
        }
        path = settings.BASE_DIR / "docs/misure" / f"{nome}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(chosen)} su {len(ids)} · salvato in {path.relative_to(settings.BASE_DIR)}"
            )
        )
