"""Azioni editoriali. Ogni cambio di stato lascia traccia nel registro."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from django.conf import settings
from django.contrib.postgres.search import SearchVector
from django.core.cache import cache
from django.db import transaction
from django.db.models import Max, Value
from django.utils import timezone
from django.utils.html import escape
from django.utils.safestring import mark_safe

from apps.sources.models import Document
from apps.sources.seed import DISCOVERY

from .models import (
    ChangeLog,
    Claim,
    ClusterSuggestion,
    Evidence,
    PublicationEvent,
    Revision,
    Story,
    StoryDocument,
    StoryKey,
    UpdateSignal,
)

# Ruoli con cui una fonte sostiene un'affermazione. «Ripresa» e «contesto» non bastano a verificarla.
SUPPORTING_ROLES = {"primaria", "conferma"}
PLACEHOLDER_RE = re.compile(r"\[(da completare|completare|todo)[^\]]*\]|\bTODO\b|\bXXX\b|lorem ipsum", re.I)
NUMBER_RE = re.compile(r"(?<![\w/])\d+(?:[.,]\d+)*(?:\s?%)?")


class EditorialError(Exception):
    def __init__(self, message: str, errors: list[str] | None = None):
        super().__init__(message)
        self.errors = errors or [message]


@dataclass
class Validation:
    errors: list[str]
    warnings: list[str]

    @property
    def ok(self) -> bool:
        return not self.errors


def _numbers(text: str) -> set[str]:
    return {
        n.replace(" ", "").replace(",", ".").rstrip("%").rstrip(".") for n in NUMBER_RE.findall(text or "")
    }


# Che cosa deve sostenere ciascun tipo di affermazione per essere pubblicata.
FACT_KINDS = {"fatto", "misura_indipendente"}  # un fatto: fonte che lo attesta (primaria o conferma)
ATTRIBUTED_KINDS = {"dichiarazione"}  # attribuita a qualcuno: la fonte originale in cui è stata fatta
# Della redazione (stima, interpretazione, scenario): almeno una fonte che la fondi o la chiarisca.
REASONED_KINDS = {"stima", "interpretazione", "scenario"}


def claim_problems(claim, evidence) -> tuple[list[str], list[str]]:
    """Errori e avvisi di una singola affermazione. Usata all'approvazione e dal controllo in sola lettura.

    Una contestazione non sostiene mai nulla. Le segnalazioni (newsletter, social, interviste, aggregatori) non
    bastano da sole per fatti e dichiarazioni: serve una fonte originale.
    """
    errors, warnings = [], []
    label = f"«{claim.text[:60]}…»"
    if not evidence:
        return [f"L'affermazione {label} non ha evidenze."], []
    for e in evidence:
        if (e.role == "contestazione") != (e.stance == "contesta"):
            errors.append(
                f"{label}: ruolo «{e.get_role_display()}» e posizione «{e.get_stance_display()}» "
                "non sono coerenti (una contestazione contesta, le altre fonti no)."
            )

    def slug(e):
        return e.document_version.document.source.slug

    original = [e for e in evidence if slug(e) not in DISCOVERY and e.stance == "supporta"]
    if claim.kind in FACT_KINDS:
        if not [e for e in original if e.role in SUPPORTING_ROLES]:
            errors.append(
                f"{label} è un fatto: serve almeno una fonte originale che lo sostenga (ruolo primaria o conferma, "
                "posizione supporta). Una smentita non è una conferma; una segnalazione non basta."
            )
    elif claim.kind in ATTRIBUTED_KINDS:
        if not [e for e in original if e.role in SUPPORTING_ROLES | {"ripresa"}]:
            errors.append(
                f"{label} è attribuita a qualcuno: serve la fonte originale in cui è stata fatta (posizione "
                "supporta). Una smentita non è una conferma; una segnalazione non basta."
            )
    elif not [e for e in evidence if e.stance in {"supporta", "chiarisce"}]:
        errors.append(
            f"{label}: una stima, un'interpretazione o uno scenario deve poggiare su almeno una fonte che lo fondi o lo "
            "chiarisca; le sole contestazioni non bastano."
        )
    if any(e.stance == "contesta" for e in evidence):
        warnings.append(
            f"{label} è contestata da almeno una fonte: la contestazione resta visibile ai lettori."
        )
    return errors, warnings


def validate_revision(rev: Revision, *, sensitive_ack: bool | None = None) -> Validation:
    """Controlli di struttura, numeri, link ed evidenze prima dell'approvazione."""
    errors: list[str] = []
    warnings: list[str] = []
    story = rev.story
    required = {
        "title": "Titolo",
        "what_changed": "Cosa è cambiato",
        "why_it_matters": "Perché conta",
        "uncertain": "Cosa resta incerto",
        "in_breve": "In breve",
        "capire": "Capire",
        "tecnico": "Tecnico",
    }
    for field, label in required.items():
        if not (getattr(rev, field) or "").strip():
            errors.append(f"Manca «{label}».")
    if rev.short_title and len(rev.short_title) >= len(rev.title or ""):
        errors.append("Il titolo breve deve essere più corto del titolo.")
    quick = ["reader_question", "short_answer", "main_limit"]
    for field in [
        *required,
        "short_title",
        "dek",
        "change_summary",
        "correction_note",
        "next_step_text",
        *quick,
    ]:
        if PLACEHOLDER_RE.search(getattr(rev, field) or ""):
            errors.append(f"Il campo «{field}» contiene un segnaposto da completare.")
    words = rev.word_count_breve()
    if rev.in_breve and not 30 <= words <= 130:
        errors.append(f"«In breve» ha {words} parole: deve restare fra 30 e 130 (obiettivo 50–90).")
    elif rev.in_breve and not 50 <= words <= 90:
        warnings.append(f"«In breve» ha {words} parole: l'obiettivo è 50–90.")
    if rev.kind in {Revision.Kind.SUBSTANTIAL, Revision.Kind.CORRECTION} and not rev.change_summary.strip():
        errors.append("Per un aggiornamento o una rettifica serve «Cosa cambia rispetto a prima».")
    if rev.kind == Revision.Kind.CORRECTION and not rev.correction_note.strip():
        errors.append("Una rettifica deve dire che cosa era errato.")
    if rev.kind == Revision.Kind.INITIAL and story.published_revision_id:
        errors.append(
            "La storia è già pubblicata: scegli aggiornamento sostanziale, modifica minore o rettifica."
        )

    claims = list(rev.claims.prefetch_related("evidence__document_version__document__source"))
    if not claims:
        errors.append("Serve almeno un'affermazione collegata a una fonte.")
    for c in claims:
        c_errors, c_warnings = claim_problems(c, list(c.evidence.all()))
        errors += c_errors
        warnings += c_warnings
    # Coerenza fra livelli: ogni numero di «In breve» deve comparire anche nei dati di dettaglio.
    detail_numbers = _numbers(
        " ".join([rev.capire, rev.tecnico, rev.what_changed] + [f"{c.text} {c.value}" for c in claims])
    )
    missing = sorted(n for n in _numbers(rev.in_breve) - detail_numbers if len(n) > 0)
    if missing:
        errors.append("Numeri di «In breve» assenti da Capire, Tecnico o affermazioni: " + ", ".join(missing))
    # La lettura rapida di «Oggi» deriva dalla stessa revisione: niente numeri che il resto non sostiene.
    quick_missing = sorted(
        n
        for n in _numbers(f"{rev.reader_question} {rev.short_answer} {rev.main_limit}")
        - detail_numbers
        - _numbers(rev.in_breve)
        if n
    )
    if quick_missing:
        errors.append(
            "Numeri della lettura rapida assenti dal resto della storia: " + ", ".join(quick_missing)
        )
    if rev.reader_question.strip() and not rev.reader_question.strip().endswith("?"):
        errors.append("La «domanda del lettore» deve essere una domanda (con il punto interrogativo).")
    if rev.explainer.strip():
        from apps.public.explainers import parse, unsupported_numbers

        _spec, ex_errors = parse(rev.explainer)
        errors += [f"Spiegazione visiva: {e}" for e in ex_errors]
        if not ex_errors:
            loose = unsupported_numbers(rev.explainer, rev)
            if loose:
                errors.append(
                    "Spiegazione visiva: numeri non sostenuti dalle affermazioni o dal testo: "
                    + ", ".join(loose)
                )
    if story.solidity < 2:
        errors.append(
            "Solidità inferiore a 2: la storia resta sospesa finché la verifica non aggiorna il punteggio."
        )
    is_sensitive = story.is_sensitive
    checked = rev.sensitive_checked if sensitive_ack is None else (sensitive_ack or rev.sensitive_checked)
    if is_sensitive and not checked:
        errors.append(
            "Tema delicato (lavoro, norme, AGI, sicurezza o problemi aperti): conferma la verifica rafforzata."
        )
    kinds = {c.kind for c in claims}
    if "misura_indipendente" in kinds:
        roles = {e.role for c in claims if c.kind == "misura_indipendente" for e in c.evidence.all()}
        if roles <= {"primaria", "ripresa"}:
            warnings.append("Una «misura indipendente» è sostenuta solo dalla fonte primaria o da riprese.")
    primary = story.primary_document()
    if primary and primary.url_flagged:
        warnings.append("Il documento principale ha un link sospetto: non verrà reso cliccabile.")
    if not rev.next_step_text:
        warnings.append("Manca un passo successivo (leggere l'originale, provare, studiare).")
    from .qa import review

    warnings += [str(f) for f in review(rev, claims)]
    return Validation(errors, warnings)


def _log(action: str, *, story=None, revision=None, actor=None, reason: str = "", **details) -> ChangeLog:
    return ChangeLog.objects.create(
        action=action, story=story, revision=revision, actor=actor, reason=reason, details=details
    )


def update_search_vector(story: Story) -> None:
    rev = story.published_revision
    if rev is None:
        Story.objects.filter(pk=story.pk).update(search_vector=None)
        return
    names = " ".join(
        [t.name for t in story.topics.all()] + [e.name + " " + e.synonyms for e in story.entities.all()]
    )
    ids = " ".join(k.key.split(":", 1)[-1] for k in story.keys.all())
    head = f"{rev.title} {rev.dek}"
    body = f"{rev.what_changed} {rev.why_it_matters} {rev.in_breve} {rev.uncertain}"
    deep = f"{rev.capire} {rev.tecnico} " + " ".join(c.text for c in rev.claims.all())
    vector = (
        SearchVector(Value(head), config="italian", weight="A")
        + SearchVector(Value(head), config="english", weight="A")
        + SearchVector(Value(f"{names} {ids}"), config="simple", weight="A")
        + SearchVector(Value(body), config="italian", weight="B")
        + SearchVector(Value(body), config="english", weight="B")
        + SearchVector(Value(deep), config="italian", weight="C")
        + SearchVector(Value(deep), config="english", weight="C")
    )
    Story.objects.filter(pk=story.pk).update(search_vector=vector)


def bump_content_version() -> None:
    try:
        cache.incr("ainews:content_version")
    except ValueError:
        cache.set("ainews:content_version", 1, None)


# --- Metadati della storia: proposti nella bozza, pubblici solo all'approvazione ----------------

META_SCALARS = ["format", "evidence_status", "sector", "geo", "has_code", "has_weights", "event_date"]


def story_meta_snapshot(story: Story) -> dict:
    return {
        "format": story.format,
        "evidence_status": story.evidence_status,
        "sector": story.sector,
        "geo": story.geo,
        "has_code": story.has_code,
        "has_weights": story.has_weights,
        "event_date": story.event_date.isoformat() if story.event_date else None,
        "topics": sorted(story.topics.values_list("slug", flat=True)),
        "entities": sorted(story.entities.values_list("slug", flat=True)),
    }


def meta_from_form(data: dict) -> dict:
    """Dati puliti di StoryMetaForm → dizionario serializzabile."""
    event_date = data.get("event_date")
    return {
        "format": data.get("format", ""),
        "evidence_status": data.get("evidence_status", ""),
        "sector": data.get("sector", "") or "",
        "geo": data.get("geo", ""),
        "has_code": bool(data.get("has_code")),
        "has_weights": bool(data.get("has_weights")),
        "event_date": event_date.isoformat() if event_date else None,
        "topics": sorted(t.slug for t in data.get("topics", [])),
        "entities": sorted(e.slug for e in data.get("entities", [])),
    }


def apply_meta(story: Story, meta: dict) -> None:
    """Applica i metadati approvati alla storia (salvataggio a carico del chiamante, relazioni subito)."""
    from datetime import date as _date

    from .models import Entity, Topic

    for field in META_SCALARS:
        if field not in meta:
            continue
        value = meta[field]
        if field == "event_date":
            value = _date.fromisoformat(value) if value else None
        setattr(story, field, value)
    if "topics" in meta:
        story.topics.set(Topic.objects.filter(slug__in=meta["topics"]))
    if "entities" in meta:
        story.entities.set(Entity.objects.filter(slug__in=meta["entities"]))


def meta_initial(meta: dict) -> dict:
    """Valori iniziali di StoryMetaForm a partire dai metadati di una bozza."""
    from .models import Entity, Topic

    initial = {k: meta[k] for k in META_SCALARS if k in meta}
    if "topics" in meta:
        initial["topics"] = list(Topic.objects.filter(slug__in=meta["topics"]).values_list("pk", flat=True))
    if "entities" in meta:
        initial["entities"] = list(
            Entity.objects.filter(slug__in=meta["entities"]).values_list("pk", flat=True)
        )
    return initial


def stage_story_meta(story: Story, data: dict, user=None) -> Revision:
    """Registra i metadati nella bozza aperta. Una storia pubblicata non cambia finché non si approva."""
    meta = meta_from_form(data)
    with transaction.atomic():
        rev = (
            story.revisions.filter(state__in=[Revision.State.DRAFT, Revision.State.REVIEW])
            .order_by("-number")
            .first()
        )
        if rev is None:
            rev = start_draft(story, user)
        rev.meta = meta
        rev.save(update_fields=["meta", "updated_at"])
        fresh = Story.objects.get(pk=story.pk)
        if not fresh.published_revision_id:
            # Una storia mai pubblicata non è visibile: i metadati servono subito alla coda e ai filtri interni.
            apply_meta(fresh, meta)
            fresh.save()
    story.refresh_from_db()  # scarta i valori che il modulo aveva scritto sull'oggetto in memoria
    return rev


@transaction.atomic
def publish_revision(rev: Revision, user, *, sensitive_ack: bool = False) -> Revision:
    """Approva una versione immutabile e la rende pubblica nella stessa transazione degli eventi."""
    story = Story.objects.select_for_update().get(pk=rev.story_id)
    rev = Revision.objects.select_for_update().get(pk=rev.pk)
    if rev.state not in {Revision.State.DRAFT, Revision.State.REVIEW}:
        raise EditorialError(
            f"La revisione {rev.number} è «{rev.get_state_display()}»: non si può approvare."
        )
    if sensitive_ack and not rev.sensitive_checked:
        rev.sensitive_checked = True
        rev.save(update_fields=["sensitive_checked"])
    check = validate_revision(rev)
    if not check.ok:
        raise EditorialError("La revisione non supera i controlli: " + " · ".join(check.errors), check.errors)
    now = timezone.now()
    previous = story.published_revision
    rev.previous = previous
    rev.reviewer = user
    rev.state = Revision.State.APPROVED
    rev.approved_at = now
    rev.score_snapshot = {b["key"]: b["value"] for b in story.score_breakdown()} | {
        "totale": float(story.score_total)
    }
    rev.save()
    if previous is not None:
        previous.state = Revision.State.SUPERSEDED
        previous.save(update_fields=["state", "updated_at"])
    rev.state = Revision.State.PUBLISHED
    rev.published_at = now
    rev.save(update_fields=["state", "published_at", "updated_at"])

    if rev.meta:
        apply_meta(story, rev.meta)
    story.suspend_reason = ""
    story.published_revision = rev
    story.state = Story.State.PUBLISHED
    story.first_published_at = story.first_published_at or now
    if rev.is_public_event and rev.announce:
        story.last_public_change_at = now
    elif story.last_public_change_at is None:
        story.last_public_change_at = now
    story.needs_attention = False
    story.snoozed_until = None
    story.save()
    update_search_vector(story)
    UpdateSignal.objects.filter(story=story, resolved_at__isnull=True).update(
        resolved_at=now, resolution=f"revisione r{rev.number} pubblicata", resolved_by=user
    )
    events = [
        PublicationEvent.objects.get_or_create(revision=rev, channel=ch, recipient="")[0]
        for ch in ("sito", "indice", "rss")
    ]
    _log("pubblicata", story=story, revision=rev, actor=user, kind=rev.kind, numero=rev.number)
    from .questions import on_revision_published

    on_revision_published(rev)

    def after_commit():
        for ev in events:
            try:
                process_publication_event(ev.pk)
            except Exception:  # lo scheduler lo riprenderà
                pass

    transaction.on_commit(after_commit)
    return rev


def process_publication_event(event_id: int) -> dict:
    with transaction.atomic():
        ev = (
            PublicationEvent.objects.select_for_update(skip_locked=True)
            .filter(pk=event_id)
            .select_related("revision__story")
            .first()
        )
        if ev is None or ev.processed_at is not None:
            return {"saltato": True}
        ev.attempts += 1
        try:
            if ev.channel == "sito":
                bump_content_version()
                from apps.jobs.queue import enqueue

                if settings.LOCAL_TRANSLATION:
                    enqueue(
                        "translate_public",
                        {"revision_id": ev.revision_id},
                        f"lingue:{ev.revision_id}",
                        priority=6,
                    )
                if (
                    settings.SOCIAL_EXPORT
                    and ev.revision.story.collection == "attualita"
                    and not ev.revision.story.is_backfill
                ):
                    enqueue(
                        "prepare_social",
                        {"revision_id": ev.revision_id},
                        f"social:{ev.revision_id}",
                        priority=7,
                    )
            elif ev.channel == "indice":
                story = ev.revision.story
                if story.published_revision_id == ev.revision_id:
                    update_search_vector(story)
            ev.processed_at = timezone.now()
            ev.error = ""
        except Exception as exc:
            ev.error = str(exc)[:2000]
        ev.save()
        return {"evento": ev.pk, "canale": ev.channel, "elaborato": ev.processed_at is not None}


def _copy_claims(src: Revision, dst: Revision) -> None:
    for claim in src.claims.prefetch_related("evidence"):
        evidence = list(claim.evidence.all())
        claim.pk = None
        claim.revision = dst
        claim.save()
        for ev in evidence:
            ev.pk = None
            ev.claim = claim
            ev.save()


@transaction.atomic
def start_draft(story: Story, user, *, kind: str | None = None) -> Revision:
    """Restituisce la bozza aperta o ne crea una nuova a partire dall'ultima versione."""
    story = Story.objects.select_for_update().get(pk=story.pk)
    open_rev = (
        story.revisions.filter(state__in=[Revision.State.DRAFT, Revision.State.REVIEW])
        .order_by("-number")
        .first()
    )
    if open_rev:
        return open_rev
    base = story.published_revision or story.revisions.order_by("-number").first()
    number = (story.revisions.aggregate(m=Max("number"))["m"] or 0) + 1
    if kind is None:
        kind = Revision.Kind.SUBSTANTIAL if story.published_revision_id else Revision.Kind.INITIAL
    fields = (
        {f: getattr(base, f) for f in Revision.CONTENT_FIELDS}
        if base
        else {"title": story.working_title[:300]}
    )
    fields.update(
        {"kind": kind, "change_summary": "", "correction_note": "", "meta": story_meta_snapshot(story)}
    )
    rev = Revision.objects.create(
        story=story,
        number=number,
        state=Revision.State.DRAFT,
        author=user,
        previous=story.published_revision,
        announce=base.announce if base else True,
        generated_by="redazione",
        **fields,
    )
    if base:
        _copy_claims(base, rev)
    if not story.published_revision_id:
        story.state = Story.State.WORKING
        story.save(update_fields=["state", "updated_at"])
    _log("bozza_creata", story=story, revision=rev, actor=user, kind=kind)
    return rev


def submit_for_review(rev: Revision, user) -> Revision:
    if rev.state != Revision.State.DRAFT:
        raise EditorialError("Solo una bozza può passare in revisione.")
    rev.state = Revision.State.REVIEW
    rev.submitted_at = timezone.now()
    rev.save(update_fields=["state", "submitted_at", "updated_at"])
    _log("in_revisione", story=rev.story, revision=rev, actor=user)
    return rev


def discard_story(story: Story, user, reason: str) -> None:
    if not reason.strip():
        raise EditorialError("Indica il motivo dello scarto.")
    if story.published_revision_id:
        raise EditorialError("Una storia pubblicata non si scarta: pubblica una rettifica.")
    story.state = Story.State.DISCARDED
    story.discard_reason = reason
    story.save(update_fields=["state", "discard_reason", "updated_at"])
    story.revisions.filter(state__in=[Revision.State.DRAFT, Revision.State.REVIEW]).update(
        state=Revision.State.DISCARDED
    )
    _log("scartata", story=story, actor=user, reason=reason)


def suspend_story(story: Story, user, reason: str) -> None:
    story.state = Story.State.SUSPENDED
    story.suspend_reason = reason
    story.save(update_fields=["state", "suspend_reason", "updated_at"])
    _log("sospesa", story=story, actor=user, reason=reason)


def resume_story(story: Story, user) -> None:
    story.state = Story.State.PUBLISHED if story.published_revision_id else Story.State.CANDIDATE
    story.suspend_reason = ""
    story.snoozed_until = None
    story.save(update_fields=["state", "suspend_reason", "snoozed_until", "updated_at"])
    _log("ripresa", story=story, actor=user)


def snooze_story(story: Story, user, until, reason: str = "") -> None:
    story.snoozed_until = until
    story.save(update_fields=["snoozed_until", "updated_at"])
    _log("rinviata", story=story, actor=user, reason=reason, fino_a=until.isoformat())


def set_scores(
    story: Story, user, *, novelty, solidity, impact, utility, whys: dict, niche_exception: str = ""
) -> None:
    before = {b["key"]: b["value"] for b in story.score_breakdown()}
    story.novelty, story.solidity, story.impact, story.utility = novelty, solidity, impact, utility
    story.novelty_why = whys.get("novelty", story.novelty_why)
    story.solidity_why = whys.get("solidity", story.solidity_why)
    story.impact_why = whys.get("impact", story.impact_why)
    story.utility_why = whys.get("utility", story.utility_why)
    story.niche_exception = niche_exception
    story.score_auto = False
    if story.state == Story.State.SUSPENDED and not story.published_revision_id and solidity >= 2:
        story.state = Story.State.PUBLISHED if story.published_revision_id else Story.State.CANDIDATE
        story.suspend_reason = ""
    elif solidity < 2 and story.state in {Story.State.CANDIDATE, Story.State.WORKING}:
        story.state = Story.State.SUSPENDED
        story.suspend_reason = "Solidità inferiore a 2: verificare prima di pubblicare"
    story.save()
    _log(
        "punteggi",
        story=story,
        actor=user,
        prima=before,
        dopo={b["key"]: b["value"] for b in story.score_breakdown()},
    )


def set_interest(story: Story, user, *, interest: int, why: str) -> None:
    """La scelta di una persona vale sempre più del calcolo e non viene più ricalcolata."""
    before = story.interest
    story.interest, story.interest_why, story.interest_auto = interest, why, False
    story.save(update_fields=["interest", "interest_why", "interest_auto", "updated_at"])
    _log("interesse", story=story, actor=user, reason=why, prima=before, dopo=interest)


@transaction.atomic
def merge_stories(source: Story, target: Story, user, reason: str = "") -> ChangeLog:
    """Unisce `source` in `target`. Reversibile con undo_merge."""
    if source.pk == target.pk:
        raise EditorialError("Non si può unire una storia con sé stessa.")
    source = Story.objects.select_for_update().get(pk=source.pk)
    target = Story.objects.select_for_update().get(pk=target.pk)
    if source.state == Story.State.MERGED or target.state in {Story.State.MERGED, Story.State.DISCARDED}:
        raise EditorialError("Una delle due storie è già unita o scartata.")
    if source.published_revision_id:
        raise EditorialError(
            "La storia da assorbire è già pubblicata: collega invece le due storie in un dossier."
        )
    doc_ids = list(StoryDocument.objects.filter(story=source).values_list("document_id", flat=True))
    key_ids = list(StoryKey.objects.filter(story=source).values_list("pk", flat=True))
    StoryDocument.objects.filter(story=source).update(story=target, role="copertura")
    StoryKey.objects.filter(pk__in=key_ids).update(story=target)
    previous_state = source.state
    source.state = Story.State.MERGED
    source.merged_into = target
    source.save(update_fields=["state", "merged_into", "updated_at"])
    source.revisions.filter(state__in=[Revision.State.DRAFT, Revision.State.REVIEW]).update(
        state=Revision.State.DISCARDED
    )
    ClusterSuggestion.objects.filter(story__in=[source, target], other__in=[source, target]).update(
        status="unite", resolved_by=user, resolved_at=timezone.now()
    )
    return _log(
        "unione",
        story=target,
        actor=user,
        reason=reason,
        assorbita=source.pk,
        documenti=doc_ids,
        chiavi=key_ids,
        stato_precedente=previous_state,
    )


@transaction.atomic
def undo_merge(entry: ChangeLog, user) -> Story:
    if entry.action != "unione" or entry.details.get("annullata"):
        raise EditorialError("Questa voce non è un'unione annullabile.")
    source = Story.objects.get(pk=entry.details["assorbita"])
    StoryDocument.objects.filter(document_id__in=entry.details["documenti"]).update(
        story=source, role="originale"
    )
    StoryKey.objects.filter(pk__in=entry.details["chiavi"]).update(story=source)
    source.state = entry.details.get("stato_precedente", Story.State.CANDIDATE)
    source.merged_into = None
    source.save(update_fields=["state", "merged_into", "updated_at"])
    entry.details["annullata"] = True
    entry.save(update_fields=["details"])
    _log("unione_annullata", story=source, actor=user, voce=entry.pk)
    return source


@transaction.atomic
def split_document(story: Story, document: Document, user, reason: str = "") -> Story:
    """Separa un documento dalla storia e ne fa un nuovo candidato."""
    from .models import Topic
    from .pipeline import keys_for, match_topics, prescore

    link = StoryDocument.objects.select_for_update().get(story=story, document=document)
    if story.story_documents.count() <= 1:
        raise EditorialError("La storia ha un solo documento: non c'è nulla da separare.")
    version = document.current_version
    source = document.source
    topics = match_topics(f"{version.title} {version.summary}", list(Topic.objects.all())) or list(
        source.default_topics.all()
    )
    score = prescore(document, version, source, topics)
    link.delete()
    from .pipeline import create_candidate_story

    new_story = create_candidate_story(document, version, source, topics, score)
    StoryKey.objects.filter(story=story, key__in=keys_for(document, version)).update(story=new_story)
    ClusterSuggestion.objects.get_or_create(
        story=new_story,
        other=story,
        defaults={"similarity": 1.0, "reason": "Separata manualmente", "status": "separate"},
    )
    _log(
        "separazione",
        story=story,
        actor=user,
        reason=reason,
        documento=document.pk,
        nuova_storia=new_story.pk,
    )
    return new_story


def keep_separate(suggestion: ClusterSuggestion, user) -> None:
    suggestion.status = "separate"
    suggestion.resolved_by = user
    suggestion.resolved_at = timezone.now()
    suggestion.save()
    _log("tenute_separate", story=suggestion.story, actor=user, altra=suggestion.other_id)


def resolve_signal(signal: UpdateSignal, user, resolution: str) -> None:
    signal.resolved_at = timezone.now()
    signal.resolution = resolution
    signal.resolved_by = user
    signal.save()
    story = signal.story
    if not story.signals.filter(resolved_at__isnull=True).exists():
        story.needs_attention = False
        story.save(update_fields=["needs_attention", "updated_at"])
    _log("segnale_risolto", story=story, actor=user, segnale=signal.pk, esito=resolution)


def add_evidence_claim(
    rev: Revision,
    *,
    text: str,
    kind: str,
    version,
    locator: str,
    role: str = "primaria",
    value: str = "",
    unit: str = "",
    protocol: str = "",
) -> Claim:
    order = (rev.claims.aggregate(m=Max("order"))["m"] or 0) + 1
    claim = Claim.objects.create(
        revision=rev, order=order, text=text, kind=kind, value=value, unit=unit, protocol=protocol
    )
    Evidence.objects.create(claim=claim, document_version=version, locator=locator, role=role)
    return claim


# --- Confronto fra versioni ------------------------------------------------------------

DIFF_FIELDS = [
    ("title", "Titolo"),
    ("short_title", "Titolo breve"),
    ("what_changed", "Cosa è cambiato"),
    ("why_it_matters", "Perché conta"),
    ("uncertain", "Cosa resta incerto"),
    ("in_breve", "In breve"),
    ("capire", "Capire"),
    ("tecnico", "Tecnico"),
    ("next_step_text", "Passo successivo"),
    ("explainer", "Spiegazione visiva"),
]


def diff_html(old: str, new: str) -> str:
    a, b = (old or "").split(), (new or "").split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(escape(" ".join(a[i1:i2])))
        if op in {"delete", "replace"}:
            out.append(f"<del>{escape(' '.join(a[i1:i2]))}</del>")
        if op in {"insert", "replace"}:
            out.append(f"<ins>{escape(' '.join(b[j1:j2]))}</ins>")
    return mark_safe(" ".join(out))


def compare_revisions(old: Revision | None, new: Revision) -> list[dict]:
    rows = []
    for field, label in DIFF_FIELDS:
        before = getattr(old, field, "") if old else ""
        after = getattr(new, field, "")
        rows.append(
            {"field": field, "label": label, "changed": before != after, "html": diff_html(before, after)}
        )
    old_claims = [f"{c.get_kind_display()}: {c.text}" for c in old.claims.all()] if old else []
    new_claims = [f"{c.get_kind_display()}: {c.text}" for c in new.claims.all()]
    rows.append(
        {
            "field": "claims",
            "label": "Affermazioni",
            "changed": old_claims != new_claims,
            "html": diff_html("\n".join(old_claims), "\n".join(new_claims)),
        }
    )
    return rows
