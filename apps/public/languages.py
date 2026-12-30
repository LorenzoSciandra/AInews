"""Cataloghi separati dai dati editoriali e dagli URL delle fonti."""

import json
from functools import lru_cache

from django.conf import settings
from django.http import HttpResponseBadRequest, HttpResponseRedirect
from django.utils import translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .explainers import build


@lru_cache(maxsize=12)
def _load(path, stamp):
    return json.loads(path.read_text(encoding="utf-8"))


def catalog(lang):
    if lang == "it" or lang not in dict(settings.LANGUAGES):
        return {}
    path = settings.BASE_DIR / "apps/public/locales" / f"{lang}.json"
    try:
        return _load(path, path.stat().st_mtime_ns)
    except FileNotFoundError:
        return {}


def local(text):
    if not text or not isinstance(text, str):
        return text
    translations = catalog(translation.get_language())
    if not translations:
        return text
    return "\n\n".join(translations.get(p.strip(), p) for p in text.split("\n\n"))


def story_texts(rev):
    for field in (
        "title",
        "short_title",
        "dek",
        "what_changed",
        "why_it_matters",
        "uncertain",
        "in_breve",
        "capire",
        "tecnico",
        "next_step_text",
        "change_summary",
        "correction_note",
        "reader_question",
        "short_answer",
        "main_limit",
    ):
        for paragraph in getattr(rev, field).split("\n\n"):
            if paragraph.strip():
                yield paragraph.strip()
    ex = build(rev.explainer or "")
    if ex:
        for field in ("title", "measure"):
            if ex.get(field):
                yield ex[field]
        for step in ex["steps"]:
            yield step["label"]
            yield step["text"]


def question_texts(question, version):
    """I testi che reggono la pagina di una domanda: senza traduzione, quella lingua non va indicizzata."""
    for text in (question.question, version.answer, version.main_doubt, version.now_known):
        for paragraph in (text or "").split("\n\n"):
            if paragraph.strip():
                yield paragraph.strip()


def available_languages(rev=None, texts=None):
    if rev is None and texts is None:
        return list(dict(settings.LANGUAGES))
    required = set(story_texts(rev) if texts is None else texts) - {""}
    return [code for code, _ in settings.LANGUAGES if code == "it" or required.issubset(catalog(code))]


def localized_path(path, lang):
    prefix = translation.get_language_from_path(path)
    if prefix:
        path = path[len(prefix) + 1 :]
    return path if lang == "it" else f"/{lang}{path}"


@require_POST
def choose_language(request):
    lang = request.POST.get("language", "")
    path = request.POST.get("next", "/")
    if lang not in dict(settings.LANGUAGES) or not path.startswith("/"):
        return HttpResponseBadRequest()
    target = localized_path(path, lang)
    if not target.startswith("/") or not url_has_allowed_host_and_scheme(target, allowed_hosts=set()):
        return HttpResponseBadRequest()
    response = HttpResponseRedirect(target)
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME,
        lang,
        max_age=31536000,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite="Lax",
    )
    return response
