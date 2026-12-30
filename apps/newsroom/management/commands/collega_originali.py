from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.newsroom import originals
from apps.newsroom.models import Story


class Command(BaseCommand):
    help = (
        "Propone i collegamenti agli originali scientifici (DOI, arXiv) delle storie recenti. Non conferma nulla: "
        "la decisione resta al curatore. Senza --rete si limita a trovare gli identificativi."
    )

    def add_arguments(self, parser):
        parser.add_argument("--storia", type=int, action="append", help="Solo queste storie (ripetibile)")
        parser.add_argument("--giorni", type=int, default=7)
        parser.add_argument(
            "--rete", action="store_true", help="Legge Crossref e arXiv (metadati, niente abstract)"
        )
        parser.add_argument(
            "--segui-confermati",
            action="store_true",
            help="Con --rete ricontrolla ogni settimana i DOI confermati e segnala rettifiche e revoche",
        )

    def handle(self, *args, storia=None, giorni=7, rete=False, segui_confermati=False, **opts):
        qs = Story.objects.filter(collection=Story.Collection.CURRENT).exclude(
            state__in=["scartata", "unita"]
        )
        qs = (
            qs.filter(pk__in=storia)
            if storia
            else qs.filter(entered_queue_at__gte=timezone.now() - timedelta(days=giorni))
        )
        registry = originals.Registry()
        total = {"storie": 0, "proposte": 0, "lette": 0, "non_trovate": 0, "errori": 0}
        for s in qs.order_by("pk"):
            r = originals.refresh(s, registry=registry, network=rete)
            if r["proposte"]:
                total["storie"] += 1
                for k in ("proposte", "lette", "non_trovate", "errori"):
                    total[k] += r[k]
                for link in s.original_links.all():
                    title = (link.record or {}).get("titolo", "")[:70]
                    flag = f" · da controllare: {len(link.conflicts)}" if link.conflicts else ""
                    self.stdout.write(f"  storia {s.pk}: {link.identifier} [{link.status}] {title}{flag}")
        if rete and segui_confermati:
            followed = originals.follow_confirmed(registry=registry)
            self.stdout.write(f"Confermati ricontrollati: {followed}")
        self.stdout.write(self.style.SUCCESS(f"{total} · richieste esterne {registry.calls}"))
