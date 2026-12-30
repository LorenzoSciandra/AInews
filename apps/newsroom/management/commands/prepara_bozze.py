"""Prepara con l'assistente le bozze delle storie nella selezione del giorno che non ne hanno una.

Non pubblica nulla. Si ferma al numero indicato (o ad AINEWS_ASSISTANT_DAILY) per tenere sotto controllo il costo.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.newsroom.assistant import AssistantUnavailable, assistant_status, draft_with_assistant
from apps.newsroom.models import ChangeLog
from apps.newsroom.selection import daily_shortlist
from apps.newsroom.services import EditorialError


class Command(BaseCommand):
    help = "Prepara con l'assistente le bozze della selezione del giorno (non pubblica)."

    def add_arguments(self, parser):
        parser.add_argument("--massimo", type=int, default=None)
        parser.add_argument(
            "--prova", action="store_true", help="Elenca le storie senza chiamare l'assistente"
        )

    def handle(self, *args, massimo=None, prova=False, **opts):
        limit = massimo if massimo is not None else settings.AINEWS["ASSISTANT"]["daily_drafts"]
        status = assistant_status()
        if not prova and not status["enabled"]:
            raise CommandError(status["reason"])
        done = 0
        for item in daily_shortlist():
            if done >= limit:
                break
            story = item["story"]
            if item["ready"] or ChangeLog.objects.filter(story=story, action="bozza_assistita").exists():
                continue
            if prova:
                self.stdout.write(f"preparerei: {story.pk} {story.working_title[:90]}")
                done += 1
                continue
            try:
                report = draft_with_assistant(story)
            except (AssistantUnavailable, EditorialError) as exc:
                self.stdout.write(f"saltata {story.pk}: {exc}")
                continue
            done += 1
            self.stdout.write(f"bozza {story.pk}: {report.kept} affermazioni, {len(report.dropped)} scartate")
        self.stdout.write(f"Bozze preparate: {done}")
