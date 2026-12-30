from django.core.management.base import BaseCommand
from django.db import transaction

from apps.library.models import LearningPath, PathStep, Resource
from apps.library.seed import PATHS, RESOURCES
from apps.newsroom.models import Topic
from apps.newsroom.seed import TOPICS
from apps.sources.models import Source
from apps.sources.seed import SOURCES

REGISTRY_FIELDS = {
    "name",
    "publisher",
    "origin_group",
    "kind",
    "role",
    "language",
    "url",
    "homepage",
    "terms_status",
    "terms_url",
    "terms_checked_on",
    "license",
    "terms_notes",
    "cadence_minutes",
    "priority",
    "min_request_interval_s",
    "relevance_keywords",
    "max_candidates_per_run",
    "default_format",
    "robots_exception",
    "excerpt_chars",
}


# Testi del registro mostrati in «Fonti e metodo»: se cambiano, i cataloghi delle lingue vanno aggiornati.
PUBLIC_TEXT_FIELDS = ("terms_notes", "robots_exception", "license")


def _translate_later(slugs: list[str]) -> None:
    """Accoda la traduzione locale dei testi pubblici (nessun servizio esterno), dopo il salvataggio."""
    import hashlib

    from django.conf import settings

    from apps.jobs.queue import enqueue

    if not getattr(settings, "LOCAL_TRANSLATION", False):
        return
    stamp = hashlib.sha256(
        "".join(
            f"{s.slug}{s.terms_notes}{s.robots_exception}{s.license}" for s in Source.objects.order_by("slug")
        ).encode()
    ).hexdigest()[:16]
    transaction.on_commit(
        lambda: enqueue("translate_public", {"fonti": slugs}, f"lingue:registro:{stamp}", priority=6)
    )


class Command(BaseCommand):
    help = "Carica (o aggiorna) temi, registro delle fonti e biblioteca. Idempotente; non tocca lo stato operativo."

    def add_arguments(self, parser):
        parser.add_argument(
            "--new-sources-only",
            action="store_true",
            help="Aggiungi solo le fonti mancanti al registro già inizializzato",
        )
        parser.add_argument(
            "--reset-status",
            action="store_true",
            help="Riporta anche lo stato delle fonti a quello del registro",
        )

    @transaction.atomic
    def handle(self, *args, reset_status=False, **opts):
        for t in [] if opts["new_sources_only"] else TOPICS:
            Topic.objects.update_or_create(
                slug=t["slug"], defaults={k: v for k, v in t.items() if k != "slug"}
            )
        topics = {t.slug: t for t in Topic.objects.all()}
        public_changed = []
        for data in SOURCES:
            defaults = {k: v for k, v in data.items() if k in REGISTRY_FIELDS}
            source, created = Source.objects.get_or_create(
                slug=data["slug"], defaults={**defaults, "status": data["status"]}
            )
            if created or any(
                getattr(source, f) != defaults.get(f, getattr(source, f)) for f in PUBLIC_TEXT_FIELDS
            ):
                public_changed.append(source.slug)
            if not created and opts["new_sources_only"]:
                continue
            if not created:
                for k, v in defaults.items():
                    setattr(source, k, v)
                if reset_status:
                    source.status = data["status"]
                source.save()
            source.default_topics.set([topics[s] for s in data.get("topics", [])])
        if public_changed:
            _translate_later(public_changed)
        if opts["new_sources_only"]:
            return
        for data in RESOURCES:
            defaults = {k: v for k, v in data.items() if k not in {"slug", "topics"}}
            res, _ = Resource.objects.update_or_create(slug=data["slug"], defaults=defaults)
            res.topics.set([topics[s] for s in data["topics"]])
        for data in PATHS:
            path, _ = LearningPath.objects.update_or_create(
                slug=data["slug"], defaults={k: data[k] for k in ("title", "goal", "audience", "intro")}
            )
            path.topics.set([topics[s] for s in data["topics"]])
            path.steps.all().delete()
            for order, (slug, note) in enumerate(data["steps"], start=1):
                PathStep.objects.create(
                    path=path, order=order, resource=Resource.objects.get(slug=slug), note=note
                )
        self.stdout.write(
            self.style.SUCCESS(
                f"Temi: {Topic.objects.count()} · fonti: {Source.objects.count()} "
                f"(attive {Source.objects.filter(status='attiva').count()}) · risorse: {Resource.objects.count()} · percorsi: {LearningPath.objects.count()}"
            )
        )
