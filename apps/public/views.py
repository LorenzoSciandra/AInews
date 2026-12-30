from __future__ import annotations

from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib.syndication.views import Feed
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.feedgenerator import Rss201rev2Feed
from django.views.decorators.http import require_GET
from django.views.decorators.vary import vary_on_headers

from apps.library.models import LearningPath, Resource
from apps.newsroom.models import (
    EVIDENCE_STATES,
    FORMATS,
    GEOS,
    SECTORS,
    Entity,
    Question,
    Revision,
    Story,
    Topic,
)
from apps.newsroom.scoring import BAND_LABELS
from apps.newsroom.services import compare_revisions
from apps.sources.health import public_coverage
from apps.sources.models import Source

from .charts import CHARTS
from .languages import available_languages, local, localized_path
from .quick import counts as quick_counts
from .quick import edition_state, quick_items
from .search import StoryFilters
from .today import (
    changed_between,
    corrections_between,
    day_bounds,
    edition_between,
    home_selection,
    parse_read_param,
    public_stories,
    rome_today,
    select_main,
    updates_for_read,
)
from .visuals import visual

LEVELS = [("breve", "In breve"), ("capire", "Capire"), ("tecnico", "Tecnico")]


def _level(request) -> str:
    value = request.GET.get("livello", "")
    return value if value in {"breve", "capire", "tecnico"} else ""


def _deep_resource(stories) -> Resource | None:
    topics = {t.pk for s in stories for t in s.topics.all()}
    qs = Resource.objects.filter(is_published=True)
    if topics:
        found = qs.filter(topics__in=topics).distinct().order_by("level", "title").first()
        if found:
            return found
    return qs.filter(level="base").order_by("title").first()


@require_GET
@vary_on_headers("Accept-Language", "Cookie")
def today(request):
    if request.path == "/":
        wanted = translation.get_language_from_request(request)
        if wanted != "it":
            return redirect(localized_path(request.get_full_path(), wanted))
    now = timezone.now()
    window = request.GET.get("finestra", "")
    window = window if window in {"24h", "settimana"} else ""
    start = now - (timedelta(days=7) if window == "settimana" else timedelta(hours=24))
    technical, kept, paths = [], [], []
    if window:  # periodo scelto da chi legge: soltanto ciò che è uscito allora
        stories = list(changed_between(start))
        main, rest = select_main(stories)
    else:  # prima pagina: le novità, più ciò che vale ancora se il giorno è povero
        front = home_selection(now)
        stories, kept, technical = front["fresh"], front["kept"], front["technical"]
        limit = settings.AINEWS["MAX_HOME_STORIES"]
        main, rest = front["front"][:limit], front["front"][limit:]
        if len(main) < settings.AINEWS["MIN_TODAY_STORIES"]:
            # Poche storie degne: la pagina si completa con ciò che non invecchia, non con notizie deboli.
            paths = LearningPath.objects.prefetch_related("steps__resource")[:3]
    corrections = list(corrections_between(start))
    all_topics = list(Topic.objects.all())
    lead = main[0] if main else None
    coverage = public_coverage(now)
    quick = quick_items(main)
    context = {
        "quick": quick,
        "counts": quick_counts(stories),
        "edition_states": edition_state(now, coverage),
        "nav": "oggi",
        "now": now,
        "today": rome_today(now),
        "window": window or "oggi",
        "lead": lead,
        "kept": kept,
        "paths": paths,
        "technical": technical,
        "nothing_new": not stories and not window,
        "graphic": visual(lead.published_revision) if lead else None,
        "missing_translation": bool(
            lead and request.LANGUAGE_CODE not in available_languages(lead.published_revision)
        ),
        "main": main[len(quick) :],
        "rest": rest,
        "corrections": corrections,
        "coverage": coverage,
        "topics": all_topics,
        "deep": _deep_resource(main[:3]),
        "level": _level(request),
        "levels": LEVELS,
        "yesterday": rome_today(now) - timedelta(days=1),
        "week_count": changed_between(now - timedelta(days=7)).count() if window != "settimana" else None,
    }
    return render(request, "public/today.html", context)


@require_GET
def edition(request, day: str):
    try:
        d = date.fromisoformat(day)
    except ValueError as exc:
        raise Http404("Data non valida") from exc
    start, end = day_bounds(d)
    stories = edition_between(start, end)
    main, rest = select_main(stories)
    return render(
        request,
        "public/edition.html",
        {
            "nav": "oggi",
            "day": d,
            "main": main,
            "rest": rest,
            "corrections": list(corrections_between(start, end)),
            "prev_day": d - timedelta(days=1),
            "next_day": d + timedelta(days=1) if d < rome_today() else None,
            "hours": round((end - start).total_seconds() / 3600),
            "level": _level(request),
            "levels": LEVELS,
        },
    )


@require_GET
def novelties_fragment(request):
    """«Dall'ultima visita»: nuovi eventi e revisioni sostanziali, più le correzioni alle storie lette."""
    since_raw = request.GET.get("dal", "")
    try:
        since = datetime.fromisoformat(since_raw.replace("Z", "+00:00"))
        if timezone.is_naive(since):
            since = timezone.make_aware(since)
    except ValueError:
        since = None
    now = timezone.now()
    if since is None or since > now:
        since = now - timedelta(hours=24)
    since = max(since, now - timedelta(days=30))
    read = parse_read_param(request.GET.get("letti", ""))
    stories = list(changed_between(since))
    updates = updates_for_read(read, since)
    read_uids = {str(u["story"].uid) for u in updates}
    new_items = [s for s in stories if str(s.uid) not in read_uids]
    resp = render(
        request,
        "public/fragments/novelties.html",
        {
            "since": since,
            "items": new_items,
            "updates": updates,
            "level": _level(request),
        },
    )
    resp["Cache-Control"] = "no-store"
    return resp


@require_GET
def stories_fragment(request):
    uids = [u for u in request.GET.get("ids", "").split(",") if len(u) == 36][:100]
    stories = list(public_stories().filter(uid__in=uids))
    order = {u: i for i, u in enumerate(uids)}
    stories.sort(key=lambda s: order.get(str(s.uid), 999))
    resp = render(
        request,
        "public/fragments/story_list.html",
        {
            "stories": stories,
            "level": _level(request),
            "empty_text": "Nessuna delle storie salvate è disponibile.",
        },
    )
    resp["Cache-Control"] = "no-store"
    return resp


def _story_or_redirect(slug: str):
    story = public_stories().filter(slug=slug).first()
    if not story:
        merged = (
            Story.objects.filter(slug=slug, merged_into__in=Story.objects.public())
            .select_related("merged_into")
            .first()
        )
        if merged:
            return None, redirect(merged.merged_into.get_absolute_url(), permanent=True)
        raise Http404("Storia non pubblicata")
    return story, None


@require_GET
def social_preview(request, revision, ratio=""):
    from django.http import FileResponse

    from .social import RATIOS, folder, preview_name
    from .today import current_public

    if ratio and ratio not in RATIOS:
        raise Http404

    story = get_object_or_404(current_public(), published_revision_id=revision)
    path = folder(story.published_revision, request.LANGUAGE_CODE) / preview_name(ratio)
    if not path.is_file():
        raise Http404
    return FileResponse(path.open("rb"), content_type="image/jpeg")


@require_GET
def story_detail(request, slug: str):
    story, resp = _story_or_redirect(slug)
    if resp:
        return resp
    rev = story.published_revision
    level = _level(request) or "breve"
    claims = list(rev.claims.prefetch_related("evidence__document_version__document__source"))
    history = list(story.revisions.filter(state__in=["pubblicata", "superata"]).order_by("-number"))
    documents = list(
        story.story_documents.select_related("document__source", "derives_from").order_by("added_at")
    )
    origins = [d for d in documents if d.role == "originale"]
    resources = list(story.resources.filter(is_published=True)[:3]) or (
        list(Resource.objects.filter(topics__in=story.topics.all(), is_published=True).distinct()[:2])
    )
    primary = story.primary_document()
    back = request.GET.get("da", "")
    if not back.startswith("/") or back.startswith("//") or "\\" in back or len(back) > 500:
        back = ""  # solo percorsi interni: niente redirect verso altri siti
    return render(
        request,
        "public/story.html",
        {
            "nav": "esplora",
            "story": story,
            "rev": rev,
            "missing_translation": request.LANGUAGE_CODE not in available_languages(rev),
            "level": level,
            "levels": LEVELS,
            "claims": claims,
            "graphic": visual(rev, claims),
            "history": history,
            "documents": documents,
            "origin_count": len(origins) or (1 if documents else 0),
            "resources": resources,
            "primary": primary,
            "chart": CHARTS.get(rev.chart_key),
            "back": back,
            "entities": list(story.entities.all()),
            "questions": list(story.questions.filter(published_version__isnull=False)),
            "band_labels": BAND_LABELS,
            "corrections": [r for r in history if r.kind == "rettifica"],
        },
    )


@require_GET
def story_history(request, slug: str):
    story, resp = _story_or_redirect(slug)
    if resp:
        return resp
    revs = list(story.revisions.filter(state__in=["pubblicata", "superata"]).order_by("-number"))
    return render(request, "public/history.html", {"nav": "esplora", "story": story, "revisions": revs})


@require_GET
def story_compare(request, slug: str):
    story, resp = _story_or_redirect(slug)
    if resp:
        return resp
    public = story.revisions.filter(state__in=["pubblicata", "superata"])
    try:
        a = public.get(number=int(request.GET.get("da", 0)))
        b = public.get(number=int(request.GET.get("a", 0)))
    except (ValueError, Revision.DoesNotExist):
        latest = public.order_by("-number")[:2]
        if len(latest) < 2:
            return redirect(reverse("public:story_history", args=[slug]))
        b, a = latest[0], latest[1]
    return render(
        request,
        "public/compare.html",
        {
            "nav": "esplora",
            "story": story,
            "a": a,
            "b": b,
            "rows": compare_revisions(a, b),
        },
    )


@require_GET
def explore(request):
    filters = StoryFilters(request.GET)
    qs = filters.apply(public_stories())
    stories = list(qs[:60])
    total = qs.count()
    suggestions = []
    if total == 0 and filters.active:
        for chip in filters.chips():
            alt = StoryFilters(_qd(chip.remove_url)).apply(public_stories()).count()
            if alt:
                suggestions.append({"chip": chip, "count": alt})
    resources = []
    if filters.q:
        from .search import expand_terms

        rq = Q()
        for term in expand_terms(filters.q):
            rq |= (
                Q(title__icontains=term)
                | Q(outcome__icontains=term)
                | Q(review__icontains=term)
                | Q(topics__name__icontains=term)
            )
        res_qs = Resource.objects.filter(rq, is_published=True).distinct()
        if request.GET.get("costo"):
            res_qs = res_qs.filter(cost__in=request.GET.getlist("costo"))
        if request.GET.get("lingua"):
            res_qs = res_qs.filter(language__in=request.GET.getlist("lingua"))
        resources = list(res_qs[:6])
    facet_counts = dict(public_stories().values_list("topics__slug").annotate(n=Count("pk", distinct=True)))
    return render(
        request,
        "public/explore.html",
        {
            "nav": "esplora",
            "questions": Question.objects.filter(published_version__isnull=False),
            "filters": filters,
            "stories": stories,
            "total": total,
            "suggestions": suggestions,
            "resources": resources,
            "topics": Topic.objects.all(),
            "formats": FORMATS,
            "evidence_states": EVIDENCE_STATES,
            "sectors": [s for s in SECTORS if s[0]],
            "geos": GEOS,
            "collections": Story.Collection.choices,
            "facet_counts": facet_counts,
            "level": filters.livello,
            "levels": LEVELS,
            "back_url": filters.url(),
        },
    )


def _qd(url: str):
    from django.http import QueryDict

    return QueryDict(url.split("?", 1)[1] if "?" in url else "")


@require_GET
def dossier_list(request):
    entities = (
        Entity.objects.annotate(
            n=Count("stories", filter=Q(stories__in=Story.objects.public()), distinct=True)
        )
        .filter(Q(n__gt=0) | Q(milestones__isnull=False))
        .distinct()
        .order_by("-n", "name")
    )
    questions = Question.objects.filter(published_version__isnull=False).select_related("published_version")
    return render(
        request, "public/dossier_list.html", {"nav": "dossier", "entities": entities, "questions": questions}
    )


@require_GET
def question_detail(request, slug: str):
    """Dossier per domanda: risposta corrente, prove, dubbio, prossimo controllo e storia delle risposte.

    Solo versioni pubblicate o superate: una bozza non appare mai, nemmeno come numero di versione.
    """
    from apps.newsroom.questions import history

    question = get_object_or_404(
        Question.objects.select_related("published_version__trigger_revision__story", "learning_path"),
        slug=slug,
        published_version__isnull=False,
    )
    versions = history(question)
    shown = versions[0]
    wanted = request.GET.get("versione", "")
    if wanted.isdigit():
        shown = next((v for v in versions if v["version"].number == int(wanted)), None)
        if shown is None:
            raise Http404("Versione non pubblicata")
    milestones = sorted(question.milestones.all(), key=lambda m: m.sort_date or date.max)
    return render(
        request,
        "public/question.html",
        {
            "nav": "dossier",
            "question": question,
            "shown": shown,
            "is_current": shown["version"].pk == question.published_version_id,
            "versions": versions,
            "milestones": milestones,
            "stories": public_stories().filter(questions=question).order_by("-first_published_at"),
            "today": rome_today(),
        },
    )


@require_GET
def dossier_detail(request, slug: str):
    entity = get_object_or_404(Entity, slug=slug)
    stories = list(public_stories().filter(entities=entity).order_by("event_date", "first_published_at"))
    milestones = list(entity.milestones.select_related("story").all())
    milestones.sort(key=lambda m: m.sort_date or date.max)
    return render(
        request,
        "public/dossier.html",
        {
            "nav": "dossier",
            "entity": entity,
            "stories": stories,
            "milestones": milestones,
            "today": rome_today(),
        },
    )


@require_GET
def learn(request):
    qs = Resource.objects.filter(is_published=True).prefetch_related("topics")
    sel = {
        "tema": request.GET.getlist("tema"),
        "livello": request.GET.getlist("livello"),
        "lingua": request.GET.getlist("lingua"),
        "costo": request.GET.getlist("costo"),
        "tipo": request.GET.getlist("tipo"),
    }
    if sel["tema"]:
        qs = qs.filter(topics__slug__in=sel["tema"])
    if sel["livello"]:
        qs = qs.filter(level__in=sel["livello"])
    if sel["lingua"]:
        qs = qs.filter(language__in=sel["lingua"])
    if sel["costo"]:
        qs = qs.filter(cost__in=sel["costo"])
    if sel["tipo"]:
        qs = qs.filter(kind__in=sel["tipo"])
    no_prereq = request.GET.get("senza_prerequisiti") == "1"
    if no_prereq:
        qs = qs.filter(Q(prerequisites="") | Q(prerequisites__istartswith="nessun"))
    resources = list(qs.distinct())
    return render(
        request,
        "public/learn.html",
        {
            "nav": "impara",
            "resources": resources,
            "paths": LearningPath.objects.prefetch_related("steps__resource"),
            "topics": Topic.objects.all(),
            "sel": sel,
            "no_prereq": no_prereq,
            "levels_r": Resource.LEVELS,
            "costs": Resource.COSTS,
            "kinds": Resource.KINDS,
            "languages": [("it", "Italiano"), ("en", "Inglese")],
            "filtered": any(sel.values()) or no_prereq,
        },
    )


@require_GET
def learning_path(request, slug: str):
    path = get_object_or_404(LearningPath.objects.prefetch_related("steps__resource"), slug=slug)
    related = (
        public_stories()
        .filter(topics__in=path.topics.all())
        .distinct()
        .order_by("-last_public_change_at")[:4]
    )
    return render(request, "public/path.html", {"nav": "impara", "path": path, "related": related})


@require_GET
def saved(request):
    return render(request, "public/saved.html", {"nav": "salvati"})


@require_GET
def preferences(request):
    return render(
        request,
        "public/preferences.html",
        {
            "nav": "preferenze",
            "topics": Topic.objects.all(),
            "levels": LEVELS,
            "entities": Entity.objects.filter(stories__in=Story.objects.public()).distinct().order_by("name"),
        },
    )


@require_GET
def sources_method(request):
    sources = Source.objects.prefetch_related("default_topics").order_by("status", "priority", "name")
    groups = {}
    for s in sources:
        groups.setdefault(s.get_status_display(), []).append(s)
    return render(
        request,
        "public/sources.html",
        {
            "nav": "fonti",
            "groups": groups,
            "coverage": public_coverage(),
            "band_labels": BAND_LABELS,
            "agents_on": settings.AINEWS["AUTO_PUBLISH_ENABLED"]
            and settings.AINEWS["AGENTS"]["engine"] != "spento",
        },
    )


@require_GET
def corrections(request):
    base = (
        Revision.objects.filter(
            kind=Revision.Kind.CORRECTION,
            state__in=["pubblicata", "superata"],
            story__in=Story.objects.public(),
        )
        .select_related("story", "previous")
        .order_by("-published_at")
    )
    revs = base.filter(story__collection=Story.Collection.CURRENT)
    demo = base.exclude(story__collection=Story.Collection.CURRENT)
    return render(request, "public/corrections.html", {"nav": "rettifiche", "revisions": revs, "demo": demo})


class StoriesFeed(Feed):
    feed_type = Rss201rev2Feed

    def title(self):
        return local("AI News · storie pubblicate")

    def link(self):
        return reverse("public:today")

    def description(self):
        return local("Nuove storie, schede automatiche, aggiornamenti e rettifiche di AI News.")

    @property
    def language(self):
        return translation.get_language()

    def items(self):
        return (
            Revision.objects.filter(
                state__in=["pubblicata", "superata"],
                kind__in=["iniziale", "sostanziale", "rettifica"],
                announce=True,
                story__in=Story.objects.current_affairs(),
            )
            .select_related("story")
            .order_by("-published_at")[:50]
        )

    def item_title(self, item):
        prefix = {"sostanziale": "Aggiornata: ", "rettifica": "Rettifica: "}.get(item.kind, "")
        return (local(prefix[:-2]) + ": " if prefix else "") + local(item.title)

    def item_description(self, item):
        text = local(item.in_breve)
        if item.automatic:
            text = local("Scheda automatica") + " · " + text
        if item.kind != "iniziale" and item.change_summary:
            text = f"{local(item.change_summary)}\n\n{text}"
        return text

    def item_link(self, item):
        return f"{item.story.get_absolute_url()}?r={item.number}"

    def item_guid(self, item):
        return f"{settings.SITE_URL}/s/{item.story.uid}/r{item.number}"

    item_guid_is_permalink = False

    def item_pubdate(self, item):
        return item.published_at


@require_GET
def story_by_uid(request, uid):
    # Solo storie pubbliche: lo slug di una bozza rivelerebbe il titolo di lavoro.
    story = get_object_or_404(Story.objects.public(), uid=uid)
    return redirect(story.get_absolute_url(), permanent=True)


@require_GET
def robots_txt(request):
    lines = []
    if not settings.AI_TRAINING_ALLOWED:
        # Solo addestramento: OAI-SearchBot, Claude-SearchBot, PerplexityBot e Googlebot restano ammessi.
        lines += [f"User-agent: {name}" for name in ("GPTBot", "ClaudeBot", "Google-Extended")]
        lines += ["Disallow: /", ""]
    lines += [
        "User-agent: *",
        "Disallow: /redazione/",
        "Disallow: /admin/",
        "Disallow: /frammenti/",
        f"Sitemap: {settings.SITE_URL}/sitemap.xml",
        f"Sitemap: {settings.SITE_URL}/news-sitemap.xml",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")


@require_GET
def status_json(request):
    cov = public_coverage()
    return JsonResponse(
        {
            "stato": "ok",
            "ultimo_controllo_fonti": cov["last_check"].isoformat() if cov["last_check"] else None,
            "copertura_parziale": cov["partial"],
            "fonti_attive": cov["active"],
        }
    )
