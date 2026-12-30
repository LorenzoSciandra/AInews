from django.core.management.base import BaseCommand
from django.db import transaction

from apps.newsroom.models import ChangeLog, Story
from apps.newsroom.pipeline import prescore


class Command(BaseCommand):
    help = (
        "Ricalcola i punteggi automatici delle storie aperte con le regole attuali (es. centralità dell'IA). "
        "Non tocca le storie che il curatore ha già valutato, né stato, bozze o pubblicazioni."
    )

    def add_arguments(self, parser):
        parser.add_argument("--prova", action="store_true", help="Mostra che cosa cambierebbe senza salvare")

    def handle(self, *args, prova=False, **opts):
        stories = Story.objects.filter(
            collection=Story.Collection.CURRENT,
            score_auto=True,
            state__in=[Story.State.CANDIDATE, Story.State.SUSPENDED],
        ).order_by("pk")
        changed = rescored = 0
        for story in stories:
            doc = story.primary_document()
            if doc is None or doc.current_version is None:
                continue
            score = prescore(doc, doc.current_version, doc.source, list(story.topics.all()))
            new = (score["novelty"], score["solidity"], score["impact"], score["utility"])
            old = (story.novelty, story.solidity, story.impact, story.utility)
            if new == old and (doc.prescore or {}).get("centrality") == score["centrality"]:
                continue
            before = float(story.score_total)
            changed += 1
            rescored += old != new
            if not prova:
                with transaction.atomic():
                    story.novelty, story.solidity, story.impact, story.utility = new
                    story.novelty_why = score["novelty_why"][:400]
                    story.solidity_why = score["solidity_why"][:400]
                    story.impact_why = score["impact_why"][:400]
                    story.utility_why = score["utility_why"][:400]
                    story.save()
                    doc.prescore = score
                    doc.save(update_fields=["prescore"])
                    ChangeLog.objects.create(
                        story=story,
                        action="punteggio_ricalcolato",
                        reason="Regole automatiche aggiornate (centralità dell'IA)",
                        details={"prima": old, "dopo": new, "centralita": score["centrality"]},
                    )
                story.refresh_from_db()
            after = float(story.score_total) if not prova else score["total"]
            if old != new:
                self.stdout.write(
                    f"  storia {story.pk}: {before} → {after} · {score['centrality']} ({score['centrality_why']}) "
                    f"· {story.working_title[:60]}"
                )
        verb = "cambierebbe" if prova else "cambiato"
        self.stdout.write(
            self.style.SUCCESS(
                f"Punteggio {verb}: {rescored} storie · centralità registrata: {changed} storie"
            )
        )
