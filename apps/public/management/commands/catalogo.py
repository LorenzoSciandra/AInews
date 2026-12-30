"""Estrae esclusivamente testi pubblici per il traduttore offline."""

import ast
import json
import re

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.library.models import LearningPath, PathStep, Resource
from apps.newsroom.interest import LABELS
from apps.newsroom.models import (
    Claim,
    Entity,
    Evidence,
    Milestone,
    Question,
    QuestionVersion,
    Revision,
    Story,
    StoryDocument,
    Topic,
)
from apps.public.charts import CHARTS
from apps.public.explainers import build
from apps.public.templatetags.ainews import COVER_FIGURES
from apps.public.views import LEVELS
from apps.sources.models import Source
from apps.sources.seed import SOURCES


def strings(data):
    if isinstance(data, str):
        for part in data.split("\n\n"):
            if re.search(r"[a-zA-Z]", part) and not part.startswith("http"):
                yield part.strip()
    elif isinstance(data, (list, tuple, dict)):
        for value in data.values() if isinstance(data, dict) else data:
            yield from strings(value)


def template_texts():
    """I testi fissi delle pagine pubbliche, scritti nei modelli HTML."""
    base = settings.BASE_DIR
    for folder in ("public", "charts", "base.html", "404.html"):
        for path in (
            (base / "templates" / folder).rglob("*.html")
            if not folder.endswith(".html")
            else [base / "templates" / folder]
        ):
            for msg in re.findall(r"{% tr ('.*?') %}", path.read_text()):
                yield ast.literal_eval(msg)


def public_texts():
    base = settings.BASE_DIR
    yield from template_texts()
    for name in ("app", "figure"):
        yield from [
            s.strip() for s in re.findall(r'tr\("([^"]+)"\)', (base / f"static/js/{name}.js").read_text())
        ]
    yield from (x[-1] for x in COVER_FIGURES.values())
    yield from (x[-1] for x in LEVELS)
    yield from LABELS.values()
    for key in CHARTS:
        yield from strings(CHARTS.get(key)["data"])
    stories = Story.objects.public()
    revisions = Revision.objects.filter(story__in=stories, state__in=["pubblicata", "superata"])
    for text in revisions.exclude(explainer="").values_list("explainer", flat=True):
        yield from strings(build(text))
    for qs, fields in [
        (stories, "novelty_why"),
        (StoryDocument.objects.none(), "role"),
        (
            revisions,
            "title short_title dek what_changed why_it_matters uncertain in_breve capire tecnico next_step_text change_summary correction_note reader_question short_answer main_limit",
        ),
        (Claim.objects.filter(revision__in=revisions), "text protocol"),
        (Evidence.objects.filter(claim__revision__in=revisions), "locator"),
        (Topic.objects.all(), "name"),
        (Entity.objects.all(), "description"),
        (Milestone.objects.all(), "title"),
        (Source.objects.all(), "terms_notes robots_exception license"),
        (
            Resource.objects.filter(is_published=True),
            "outcome duration_note prerequisites review last_check_status",
        ),
        (LearningPath.objects.all(), "title goal audience intro"),
        (Question.objects.filter(published_version__isnull=False), "question learn_label"),
        (
            QuestionVersion.objects.filter(state__in=["pubblicata", "superata"]),
            "answer main_doubt before now_known change_note next_check",
        ),
        (PathStep.objects.all(), "note"),
    ]:
        for field in qs.model._meta.fields:
            if field.choices:
                yield from (label for key, label in field.flatchoices if label)
        for row in qs.values_list(*fields.split()):
            yield from strings(row)
    for row in SOURCES:
        yield from strings(row.get("terms_notes", ""))
    yield from [
        "Nessuna delle storie salvate è disponibile.",
        "manuale",
        "candidata",
        "sospesa",
        "mai controllata",
        "senza successo da 24 ore",
        "instabile",
        "zero elementi prolungato",
        "di",
    ]
    from apps.public.quick import edition_state_texts

    yield from edition_state_texts()
    yield from [
        "Italiano",
        "Inglese",
        "nessuno",
        "non indicato",
        "Fonte",
        "Aggiornata",
        "Rettifica",
        "Nuove storie, schede automatiche, aggiornamenti e rettifiche di AI News.",
        "Lingua",
        "Traduzione automatica",
        "Originale italiano",
        "attiva",
        "in ritardo",
        "regolare",
        "mai verificata",
        "in errore",
    ]


class Command(BaseCommand):
    help = "Esporta i testi pubblici per scripts/traduci.py"

    def handle(self, **options):
        dest = settings.BASE_DIR / ".runtime/translation"
        dest.mkdir(exist_ok=True, parents=True)
        keys = sorted(set(public_texts()))
        (dest / "it.json").write_text(json.dumps(keys, ensure_ascii=False, indent=2))
        self.stdout.write(f"{len(keys)} testi pubblici")
