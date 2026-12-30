"""Lettura rapida di «Oggi»: da 0 a 3 novità in un minuto, derivate dalla stessa revisione pubblicata.

Ogni voce ha una domanda concreta (o il titolo), la risposta più breve corretta, un limite, la fonte e due date
distinte: quando è successo il fatto e quando lo abbiamo pubblicato. Distingue in modo visibile ciò che è
verificato, ciò che è soltanto dichiarato e il dubbio ancora aperto. Nessun dato viene da bozze.
"""

from __future__ import annotations

import re

from django.utils import timezone

from apps.newsroom.models import EditionDay, Story

VERIFIED = {
    "verificabile",
    "revisione_paritaria",
    "atti",
    "misura_indipendente",
    "replica",
    "atto_ufficiale",
    "dato_ufficiale",
}
DECLARED = {"dichiarazione", "preprint", "stima", "scenario"}
CONTESTED = {"contestato", "ritrattato"}
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
QUICK_LIMIT = 3


def first_sentence(text: str) -> str:
    text = (text or "").strip()
    return SENTENCE_RE.split(text, maxsplit=1)[0] if text else ""


def evidence_kind(story: Story) -> str:
    status = story.evidence_status
    if status in CONTESTED:
        return "contestato"
    if status in VERIFIED:
        return "verificato"
    return "dichiarato"


def item(story: Story, rev=None) -> dict:
    rev = rev or getattr(story, "shown_revision", None) or story.published_revision
    doc = story.primary_document()
    return {
        "story": story,
        "rev": rev,
        "question": rev.reader_question.strip(),
        "heading": rev.reader_question.strip() or rev.short_title or rev.title,
        # Le traduzioni sono per paragrafo: si traduce il testo intero, poi si prende la prima frase.
        "answer": rev.short_answer.strip() or rev.dek.strip() or rev.what_changed.strip(),
        "answer_first": not (rev.short_answer.strip() or rev.dek.strip()),
        "limit": rev.main_limit.strip() or rev.uncertain.strip(),
        "limit_first": not rev.main_limit.strip(),
        "evidence": evidence_kind(story),
        "evidence_label": story.get_evidence_status_display(),
        "source": doc,
        "source_url": "" if doc is None or doc.url_flagged else doc.canonical_url,
        "fact_date": story.event_date,
        "published_at": rev.published_at,
        "kind": rev.kind,
        "questions": [q for q in story.questions.all() if q.published_version_id],
    }


def quick_items(stories: list) -> list[dict]:
    return [item(s) for s in stories[:QUICK_LIMIT]]


def counts(stories: list) -> dict:
    kinds = [(getattr(s, "shown_revision", None) or s.published_revision).kind for s in stories]
    return {
        "nuove": kinds.count("iniziale"),
        "aggiornate": kinds.count("sostanziale"),
        "rettifiche": kinds.count("rettifica"),
    }


STATE_TEXTS = {
    "automatica": ("Selezione automatica", "Le schede riportano la fonte e i limiti della verifica."),
    "pausa": ("Pubblicazione automatica in pausa", "Le storie già pubblicate restano consultabili."),
    "raccolta": ("Raccolta incompleta", "Alcune fonti non rispondono: la copertura di oggi è parziale."),
    "chiusa": ("Edizione chiusa", "La redazione ha deciso la giornata."),
    "in_corso": ("Revisione ancora in corso", "La redazione sta ancora esaminando le proposte di oggi."),
}


def edition_state_texts():
    for label, detail in STATE_TEXTS.values():
        yield label
        yield detail


def edition_state(now=None, coverage=None) -> list[dict]:
    """Stati della giornata, anche insieme: raccolta incompleta, revisione in corso, edizione chiusa.

    Non dice mai quali storie sono in revisione né quante: nessun titolo o dettaglio delle bozze.
    """
    from .today import rome_today

    now = now or timezone.now()
    states = []
    if coverage and coverage.get("partial"):
        states.append(_state("raccolta"))
    closed = EditionDay.objects.filter(day=rome_today(now), closed_at__isnull=False).first()
    if closed:
        states.append(_state("chiusa") | {"at": closed.closed_at})
    else:
        from django.conf import settings

        from apps.newsroom.automation import control

        if settings.AINEWS["AUTO_PUBLISH_ENABLED"]:
            plan = control()
            states.append(_state("automatica" if plan.enabled else "pausa") | {"at": plan.last_run})
        else:
            states.append(_state("in_corso"))
    return states


def _state(key: str) -> dict:
    label, detail = STATE_TEXTS[key]
    return {"key": key, "label": label, "detail": detail}
