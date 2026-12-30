import json

from django import template
from django.conf import settings
from django.templatetags.static import static
from django.urls import reverse
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils.translation import get_language

from apps.public.languages import available_languages, local, localized_path, question_texts

register = template.Library()
register.filter("local", local)
register.simple_tag(local, name="tr")


@register.filter
def local_date(value):
    return value.lower() if get_language() in {"it", "es", "fr"} else value


@register.filter
def lower_name(value):
    """Minuscolo dentro una frase, tranne in tedesco, dove i nomi vogliono la maiuscola."""
    return value if get_language() == "de" else value.lower()


def _script(data):
    raw = json.dumps(data, ensure_ascii=False).translate({60: r"\u003C", 62: r"\u003E", 38: r"\u0026"})
    return format_html('<script type="application/ld+json">{}</script>', mark_safe(raw))


def _organization(lang):
    """Chi pubblica, con le pagine che spiegano metodo e rettifiche: sono quelle che un lettore può controllare."""

    def page(name):
        return settings.SITE_URL + localized_path(reverse(f"public:{name}"), lang)

    data = {
        "@type": "NewsMediaOrganization",
        "@id": settings.SITE_URL + "/#redazione",
        "name": "AI News",
        "url": settings.SITE_URL + "/",
        "logo": settings.SITE_URL + static("img/favicon.svg"),
        "publishingPrinciples": page("sources"),
        "correctionsPolicy": page("corrections"),
    }
    if settings.SOCIAL_PROFILES:
        data["sameAs"] = list(settings.SOCIAL_PROFILES.values())
    return data


def _author(publisher):
    """La persona che firma, se indicata nelle impostazioni; altrimenti la redazione."""
    if not settings.EDITOR_NAME:
        return publisher
    person = {"@type": "Person", "name": settings.EDITOR_NAME}
    return person | ({"url": settings.EDITOR_URL} if settings.EDITOR_URL.startswith("https://") else {})


def _breadcrumb(route, context, lang, canonical):
    """Percorso fino alla pagina, solo dove esiste davvero una sezione superiore."""
    if route == "story":
        parent, title = ("explore", "Esplora"), context["rev"].title
    elif route == "question":
        parent, title = ("dossier_list", "Dossier"), context["question"].question
    elif route == "dossier":
        parent, title = ("dossier_list", "Dossier"), context["entity"].name
    elif route == "path":
        parent, title = ("learn", "Impara"), context["path"].title
    else:
        return None
    steps = [
        ("AI News", settings.SITE_URL + localized_path(reverse("public:today"), lang)),
        (local(parent[1]), settings.SITE_URL + localized_path(reverse(f"public:{parent[0]}"), lang)),
        (local(title), canonical),
    ]
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": url}
            for i, (name, url) in enumerate(steps, 1)
        ],
    }


@register.inclusion_tag("public/includes/seo.html", takes_context=True)
def seo(context):
    request = context["request"]
    match = request.resolver_match
    route = match.url_name if match and match.namespace == "public" else ""
    story = context.get("story") if route == "story" else None
    rev = context.get("rev") if story else None
    rev_for_language = rev or (
        context["lead"].published_revision if route == "today" and context.get("lead") else None
    )
    question = context.get("question") if route == "question" else None
    version = context["shown"]["version"] if question else None
    languages = available_languages(rev_for_language, question_texts(question, version) if question else None)
    lang = request.LANGUAGE_CODE
    canonical = settings.SITE_URL + request.path
    indexable = (
        route
        in {
            "today",
            "explore",
            "learn",
            "dossier_list",
            "dossier",
            "question",
            "path",
            "story",
            "sources",
            "corrections",
        }
        and not (route in {"learn", "explore"} and request.GET)
        and not (question and not context["is_current"])
        and not (story and story.collection == "sintetico")
        and lang in languages
        and "exception" not in context  # la pagina «non trovata» conserva la rotta della pagina cercata
    )
    links = (
        [(code, settings.SITE_URL + localized_path(request.path, code)) for code in languages]
        if indexable
        else []
    )
    publisher = _organization(lang)
    data = None
    if indexable and rev:
        data = {
            "@context": "https://schema.org",
            "@type": "NewsArticle" if story.collection == "attualita" else "Article",
            "headline": local(rev.title),
            "description": local(rev.in_breve),
            "inLanguage": lang,
            "mainEntityOfPage": canonical,
            "url": canonical,
            "datePublished": (story.first_published_at or rev.published_at).isoformat(),
            "dateModified": rev.published_at.isoformat(),
            "publisher": publisher,
            "author": publisher if rev.automatic else _author(publisher),
            "articleSection": [local(t.name) for t in story.topics.all()],
            "citation": [
                d.document.canonical_url
                for d in context["documents"]
                if d.document.canonical_url and not d.document.url_flagged
            ],
        }
    elif indexable and question:
        first = context["versions"][-1]["version"]
        data = {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": local(question.question),
            "description": local(version.answer),
            "inLanguage": lang,
            "mainEntityOfPage": canonical,
            "url": canonical,
            "datePublished": first.published_at.isoformat(),
            "dateModified": version.published_at.isoformat(),
            "publisher": publisher,
            "author": _author(publisher),
            "citation": [
                settings.SITE_URL + localized_path(s.get_absolute_url(), lang) for s in context["stories"]
            ],
        }
    elif indexable and route == "today":
        data = {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": "AI News",
            "url": canonical,
            "inLanguage": lang,
            "publisher": publisher,
        }
    preview = ""
    if indexable and rev and story.collection == "attualita" and not story.is_backfill:
        from apps.public.social import RATIOS, folder, preview_name

        files = folder(rev, lang)
        if (files / preview_name()).is_file():
            preview = settings.SITE_URL + reverse("public:social_preview", args=[rev.pk])
            data["image"] = [
                settings.SITE_URL + reverse("public:social_preview_ratio", args=[rev.pk, ratio])
                for ratio in RATIOS
                if (files / preview_name(ratio)).is_file()
            ] or preview
    crumbs = _breadcrumb(route, context, lang, canonical) if indexable else None
    structured = mark_safe("\n".join(_script(d) for d in (data, crumbs) if d))
    return {
        "links": links,
        "preview": preview,
        "indexable": indexable,
        "structured": structured,
        "canonical": canonical,
        "default_url": settings.SITE_URL + localized_path(request.path, "it"),
        "locale": {"it": "it_IT", "fr": "fr_FR", "de": "de_DE", "es": "es_ES", "en": "en_US"}.get(lang, lang),
        "story_rev": rev,
        "published": story.first_published_at if story else None,
    }
