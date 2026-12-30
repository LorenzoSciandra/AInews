from django.core.management.base import BaseCommand

from apps.newsroom.demo import purge_all


class Command(BaseCommand):
    help = "Rimuove l'archivio dimostrativo (storie, documenti ed entità creati da load_demo)."

    def handle(self, *args, **opts):
        self.stdout.write(f"Rimossi: {purge_all()}")
