"""Controllo in sola lettura: le affermazioni delle revisioni pubblicate rispettano ancora le regole di sostegno?

Le regole valgono all'approvazione; questo comando le riapplica a ciò che è già online (anche dopo un cambio di
regola) e segnala i casi al curatore. Non modifica nulla.
"""

import json

from django.core.management.base import BaseCommand

from apps.newsroom.models import Revision
from apps.newsroom.services import claim_problems


class Command(BaseCommand):
    help = "Riapplica le regole di sostegno alle affermazioni pubblicate. Sola lettura."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true", help="Uscita in JSON")
        parser.add_argument("--anche-superate", action="store_true", help="Includi le revisioni superate")

    def handle(self, *args, **opts):
        states = ["pubblicata", "superata"] if opts["anche_superate"] else ["pubblicata"]
        revisions = (
            Revision.objects.filter(state__in=states).select_related("story").order_by("story_id", "number")
        )
        rows, counts = (
            [],
            {"revisioni": 0, "affermazioni": 0, "con_errori": 0, "con_avvisi": 0, "per_tipo": {}},
        )
        for rev in revisions:
            counts["revisioni"] += 1
            for claim in rev.claims.prefetch_related("evidence__document_version__document__source"):
                evidence = list(claim.evidence.all())
                errors, warnings = claim_problems(claim, evidence)
                counts["affermazioni"] += 1
                counts["per_tipo"][claim.kind] = counts["per_tipo"].get(claim.kind, 0) + 1
                counts["con_errori"] += bool(errors)
                counts["con_avvisi"] += bool(warnings)
                if errors or warnings:
                    rows.append(
                        {
                            "storia": rev.story_id,
                            "revisione": rev.number,
                            "stato": rev.state,
                            "affermazione": claim.pk,
                            "tipo": claim.kind,
                            "testo": claim.text[:120],
                            "evidenze": [
                                f"{e.role}/{e.stance}/{e.document_version.document.source.slug}"
                                for e in evidence
                            ],
                            "errori": errors,
                            "avvisi": warnings,
                        }
                    )
        if opts.get("json"):
            self.stdout.write(json.dumps({"conteggi": counts, "casi": rows}, ensure_ascii=False, indent=2))
            return
        self.stdout.write(
            f"{counts['revisioni']} revisioni, {counts['affermazioni']} affermazioni "
            f"({', '.join(f'{k} {v}' for k, v in sorted(counts['per_tipo'].items()))}): "
            f"{counts['con_errori']} con errori, {counts['con_avvisi']} con avvisi."
        )
        for row in rows:
            self.stdout.write(f"- storia {row['storia']} rev. {row['revisione']}: {row['testo']}")
            for e in row["errori"]:
                self.stdout.write(self.style.ERROR(f"    errore: {e}"))
            for w in row["avvisi"]:
                self.stdout.write(f"    avviso: {w}")
