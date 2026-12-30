"""Riapplica le regole di selezione attuali ai documenti e ai candidati automatici già raccolti.

Non tocca nulla su cui una persona ha lavorato: storie pubblicate, bozze modificate, scarti, unioni, punteggi.
"""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.newsroom.models import ChangeLog, Story
from apps.newsroom.pipeline import is_relevant
from apps.sources.models import Document
from apps.sources.seed import PEER_REVIEWED


def _old_at_first_sight(doc: Document, window: timedelta) -> bool:
    return bool(doc.published_at and doc.first_seen_at and doc.published_at < doc.first_seen_at - window)


class Command(BaseCommand):
    help = "Ricalcola rinvii, archivio e pertinenza dei candidati automatici con le regole attuali."

    def add_arguments(self, parser):
        parser.add_argument("--prova", action="store_true", help="Mostra che cosa cambierebbe senza salvare")
        parser.add_argument(
            "--solo-riviste",
            action="store_true",
            help="Applica solo la nuova regola sulle riviste di machine learning (filtro a parole chiave)",
        )

    def handle(self, *args, prova=False, solo_riviste=False, **opts):
        window = timedelta(days=settings.AINEWS["CANDIDATE_WINDOW_DAYS"])
        counts = {
            "rinviati": 0,
            "archiviati": 0,
            "riviste_archiviate": 0,
            "riviste_rinviate": 0,
            "candidati_archiviati": 0,
            "candidati_non_pertinenti": 0,
        }
        with transaction.atomic():
            # 1. «Oltre il limite» non è «non pertinente»: diventa rinvio o archivio.
            over_limit = Document.objects.filter(
                triage="escluso", triage_reason__startswith="Oltre il limite"
            )
            for doc in over_limit.none() if solo_riviste else over_limit:
                if _old_at_first_sight(doc, window):
                    doc.triage = Document.Triage.ARCHIVE
                    doc.triage_reason = (
                        f"Pubblicato il {doc.published_at:%d/%m/%Y}, prima della finestra di attualità al primo "
                        "controllo: conservato come contesto"
                    )
                    counts["archiviati"] += 1
                else:
                    doc.triage = Document.Triage.DEFERRED
                    doc.triage_reason = doc.triage_reason + " — riclassificato come rinvio per capacità"
                    counts["rinviati"] += 1
                if not prova:
                    doc.save(update_fields=["triage", "triage_reason"])

            # 1b. Riviste e atti di machine learning: il filtro a parole chiave non si applica più.
            #     L'arretrato della prima raccolta diventa archivio; il resto rientra come rinvio e si rivaluta.
            journals = Document.objects.filter(
                triage="escluso",
                triage_reason__startswith="Fuori dai temi",
                source__slug__in=PEER_REVIEWED,
                story_link__isnull=True,
            ).select_related("source")
            for doc in journals:
                first = Document.objects.filter(source=doc.source).order_by("first_seen_at").first()
                backlog = first and doc.first_seen_at - first.first_seen_at < timedelta(hours=1)
                if backlog and (doc.published_at is None or _old_at_first_sight(doc, window)):
                    doc.triage = Document.Triage.ARCHIVE
                    doc.triage_reason = (
                        "Arretrato della prima raccolta, prima escluso dal filtro a parole chiave che non si "
                        "applica più alle riviste di machine learning: conservato come contesto"
                    )
                    counts["riviste_archiviate"] += 1
                else:
                    doc.triage = Document.Triage.DEFERRED
                    doc.triage_reason = (
                        "Prima escluso dal filtro a parole chiave, che non si applica più alle riviste di "
                        "machine learning: rientra come rinvio"
                    )
                    counts["riviste_rinviate"] += 1
                if not prova:
                    doc.save(update_fields=["triage", "triage_reason"])

            # 2. Candidati creati in automatico e mai toccati da una persona.
            touched = set(ChangeLog.objects.exclude(actor=None).values_list("story_id", flat=True))
            stories = (
                Story.objects.filter(
                    state=Story.State.CANDIDATE,
                    collection=Story.Collection.CURRENT,
                    published_revision__isnull=True,
                )
                .exclude(pk__in=touched)
                .prefetch_related(
                    "story_documents__document__source", "story_documents__document__current_version"
                )
            )
            for story in stories.none() if solo_riviste else stories:
                links = list(story.story_documents.all())
                if len(links) != 1:
                    continue  # già raggruppata con altri documenti: la decide la redazione
                doc = links[0].document
                version = doc.current_version
                relevant, why = is_relevant(doc.source, f"{version.title} {version.summary}")
                if _old_at_first_sight(doc, window):
                    reason = "Archiviata in automatico: era già vecchia alla prima raccolta (regola della finestra di attualità)"
                    triage, key = Document.Triage.ARCHIVE, "candidati_archiviati"
                elif not relevant:
                    reason = f"Scartata in automatico con la regola di pertinenza aggiornata: {why}"
                    triage, key = Document.Triage.EXCLUDED, "candidati_non_pertinenti"
                else:
                    continue
                counts[key] += 1
                self.stdout.write(f"  {key:<26} {story.working_title[:90]}")
                if prova:
                    continue
                story.state = Story.State.DISCARDED
                story.discard_reason = reason
                story.save(update_fields=["state", "discard_reason", "updated_at"])
                story.revisions.filter(state="bozza").update(state="scartata")
                Document.objects.filter(pk=doc.pk).update(triage=triage, triage_reason=reason[:500])
                ChangeLog.objects.create(
                    action="scartata", story=story, actor=None, reason=reason, details={"automatico": True}
                )
            if prova:
                transaction.set_rollback(True)
        self.stdout.write(
            ("Prova (nulla salvato): " if prova else "Fatto: ")
            + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in counts.items())
        )
