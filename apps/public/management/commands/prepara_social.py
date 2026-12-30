from django.core.management.base import BaseCommand, CommandError

from apps.public.social import export, folder
from apps.public.today import current_public


class Command(BaseCommand):
    help = "Prepara i file locali delle revisioni pubbliche di attualità. Nessun invio."

    def add_arguments(self, parser):
        parser.add_argument("--storia", type=int)
        parser.add_argument("--lingua", action="append")

    def handle(self, *args, storia=None, lingua=None, **options):
        stories = current_public()
        if storia is not None:
            stories = stories.filter(pk=storia)
        if not stories.exists():
            raise CommandError("Nessuna storia di attualità pubblicata con questi criteri.")
        for story in stories:
            rev = story.published_revision
            codes = export(rev.pk, lingua)
            if not codes:
                raise CommandError(f"Storia {story.pk} non disponibile nelle lingue richieste.")
            for code in codes:
                self.stdout.write(str(folder(rev, code) / "social.zip"))
