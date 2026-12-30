from django.core.management.base import BaseCommand, CommandError

from apps.newsroom.demo import load_all
from apps.newsroom.services import EditorialError


class Command(BaseCommand):
    help = "Carica l'archivio dimostrativo separato (AlphaProof storico + esempi sintetici dichiarati). Facoltativo."

    def handle(self, *args, **opts):
        try:
            stories = load_all()
        except EditorialError as exc:
            raise CommandError("; ".join(exc.errors)) from exc
        except RuntimeError as exc:
            raise CommandError(str(exc)) from exc
        for s in stories:
            self.stdout.write(
                f"{s.get_collection_display():<28} {s.get_state_display():<22} /storia/{s.slug}/"
            )
