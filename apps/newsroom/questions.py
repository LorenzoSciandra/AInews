"""Dossier per domande: bozza, controlli, pubblicazione versionata e revisioni da fare.

Una versione pubblicata è immutabile. Ogni prova è un'affermazione di una revisione pubblicata (o superata) di una
storia collegata, pubblica e non sintetica: la risposta non può poggiare su bozze o su esempi di test. Quando una
storia collegata riceve una nuova revisione pubblica o una nuova fonte, il dossier va in revisione; la risposta
cambia solo con una nuova versione approvata da una persona.
"""

from __future__ import annotations

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from .models import (
    ChangeLog,
    Question,
    QuestionEvidence,
    QuestionReview,
    QuestionVersion,
    Revision,
    Story,
)

PUBLIC_REV_STATES = {Revision.State.PUBLISHED, Revision.State.SUPERSEDED}


class QuestionError(Exception):
    def __init__(self, message: str, details: list[str] | None = None):
        super().__init__(message)
        self.details = details or []


def validate_version(version: QuestionVersion) -> list[str]:
    errors = []
    for field, label in [
        ("answer", "Risposta attuale"),
        ("main_doubt", "Dubbio principale"),
        ("now_known", "Ora sappiamo"),
    ]:
        if not (getattr(version, field) or "").strip():
            errors.append(f"Manca «{label}».")
    if version.verified_on is None:
        errors.append("Manca la data dell'ultima verifica delle fonti.")
    elif version.verified_on > timezone.localdate():
        errors.append("La data dell'ultima verifica non può essere nel futuro.")
    question = version.question
    linked = set(question.stories.values_list("pk", flat=True))
    previous = question.published_version
    if previous is not None and not version.minor and not version.change_note.strip():
        errors.append("Una nuova risposta deve dire che cosa l'ha cambiata.")
    if previous is not None and not version.before.strip():
        errors.append(
            "Serve «Prima pensavamo»: il lettore deve poter ricostruire come è cambiata la risposta."
        )
    rows = list(version.evidence.select_related("claim__revision__story"))
    if not [r for r in rows if r.role == "prova"]:
        errors.append("Serve almeno una prova: un'affermazione di una revisione pubblicata.")
    for row in rows:
        rev = row.claim.revision
        story = rev.story
        if rev.state not in PUBLIC_REV_STATES:
            errors.append(f"«{row.claim.text[:60]}…» viene da una revisione non pubblicata (r{rev.number}).")
        if story.pk not in linked:
            errors.append(f"«{row.claim.text[:60]}…» viene da una storia non collegata al dossier.")
        if story.collection == Story.Collection.SYNTHETIC:
            errors.append(f"«{row.claim.text[:60]}…» viene da un esempio sintetico di test.")
    trigger = Revision.objects.filter(pk=version.trigger_revision_id).first()  # stato letto dal database
    if trigger is not None and (trigger.state not in PUBLIC_REV_STATES or trigger.story_id not in linked):
        errors.append(
            "La notizia che ha cambiato la risposta deve essere una revisione pubblicata di una storia collegata."
        )
    return errors


def next_number(question: Question) -> int:
    return (question.versions.aggregate(m=Max("number"))["m"] or 0) + 1


def open_draft(question: Question) -> QuestionVersion | None:
    return question.versions.filter(state=QuestionVersion.State.DRAFT).order_by("-number").first()


@transaction.atomic
def start_draft(question: Question, user=None, **fields) -> QuestionVersion:
    """La bozza aperta, oppure una nuova bozza che parte dalla risposta pubblicata («prima pensavamo»)."""
    question = Question.objects.select_for_update().get(pk=question.pk)
    draft = open_draft(question)
    if draft is not None:
        return draft
    base = question.published_version
    data = {
        "answer": base.answer if base else "",
        "main_doubt": base.main_doubt if base else "",
        "before": base.now_known if base else "",
        "now_known": base.now_known if base else "",
        "verified_on": base.verified_on if base else timezone.localdate(),
        "next_check": base.next_check if base else "",
        "next_check_on": base.next_check_on if base else None,
    }
    data.update(fields)
    draft = QuestionVersion.objects.create(
        question=question, number=next_number(question), author=user, **data
    )
    if base is not None and "claims" not in fields:
        for row in base.evidence.all():
            QuestionEvidence.objects.create(version=draft, claim=row.claim, role=row.role, order=row.order)
    return draft


@transaction.atomic
def publish(version: QuestionVersion, user) -> QuestionVersion:
    version = QuestionVersion.objects.select_for_update().get(pk=version.pk)
    question = Question.objects.select_for_update().get(pk=version.question_id)
    if version.state != QuestionVersion.State.DRAFT:
        raise QuestionError(f"La versione {version.number} è già {version.get_state_display().lower()}.")
    errors = validate_version(version)
    if errors:
        raise QuestionError("La versione non supera i controlli.", errors)
    now = timezone.now()
    previous = question.published_version
    if previous is not None:
        previous.state = QuestionVersion.State.SUPERSEDED
        previous.save(update_fields=["state"])
    version.state = QuestionVersion.State.PUBLISHED
    version.published_at = now
    version.approved_by = user
    version.save(update_fields=["state", "published_at", "approved_by"])
    question.published_version = version
    open_reviews = question.reviews.filter(resolved_at__isnull=True, created_at__lte=now)
    open_reviews.update(resolved_at=now, resolved_by=user, resolution=f"versione {version.number} pubblicata")
    question.needs_review = False
    question.save(update_fields=["published_version", "needs_review"])
    ChangeLog.objects.create(
        action="dossier_pubblicato",
        actor=user,
        details={"domanda": question.slug, "versione": version.number},
    )
    return version


def resolve_reviews(question: Question, user, resolution: str) -> int:
    """La rilettura non cambia la risposta: si registra perché e si chiude."""
    now = timezone.now()
    n = question.reviews.filter(resolved_at__isnull=True).update(
        resolved_at=now, resolved_by=user, resolution=resolution[:300] or "riletta: la risposta non cambia"
    )
    Question.objects.filter(pk=question.pk).update(needs_review=False)
    return n


def queue_review(story: Story, *, reason: str, revision=None, document=None) -> int:
    """Mette in revisione i dossier pubblicati collegati alla storia. Idempotente per revisione e documento."""
    made = 0
    for q in story.questions.filter(published_version__isnull=False):
        exists = q.reviews.filter(
            resolved_at__isnull=True, story=story, revision=revision, document=document
        ).exists()
        if exists:
            continue
        QuestionReview.objects.create(
            question=q, story=story, revision=revision, document=document, reason=reason[:300]
        )
        Question.objects.filter(pk=q.pk).update(needs_review=True)
        made += 1
    return made


REASONS = {
    Revision.Kind.CORRECTION: "rettifica",
    Revision.Kind.SUBSTANTIAL: "aggiornamento sostanziale",
    Revision.Kind.MINOR: "modifica minore",
    Revision.Kind.INITIAL: "prima pubblicazione",
}


def on_revision_published(rev: Revision) -> int:
    return queue_review(
        rev.story,
        revision=rev,
        reason=f"{REASONS.get(rev.kind, rev.kind).capitalize()} pubblicata (r{rev.number}): «{rev.title[:120]}»",
    )


def on_document_added(story_document) -> int:
    doc = story_document.document
    return queue_review(
        story_document.story,
        document=doc,
        reason=f"Nuova fonte collegata ({story_document.get_role_display().lower()}): {doc.source.publisher}, "
        f"«{doc.title[:120]}»",
    )


def history(question: Question) -> list[dict]:
    """Le versioni pubbliche, dalla più recente: prima pensavamo / ora sappiamo / questa è la prova."""
    out = []
    versions = (
        question.versions.filter(state__in=["pubblicata", "superata"])
        .select_related("trigger_revision__story")
        .order_by("-number")
    )
    for v in versions:
        rows = list(v.evidence.select_related("claim__revision__story").order_by("order", "pk"))
        out.append(
            {
                "version": v,
                "proofs": [r for r in rows if r.role == "prova"],
                "limits": [r for r in rows if r.role == "limite"],
                "contests": [r for r in rows if r.role == "contesta"],
            }
        )
    return out


def _on_story_document(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        on_document_added(instance)


def _on_update_signal(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        queue_review(
            instance.story,
            reason=f"Segnale sulla storia: {instance.get_kind_display().lower()}",
            document=instance.document_version.document if instance.document_version_id else None,
        )


def connect() -> None:
    from django.db.models.signals import post_save

    from .models import StoryDocument, UpdateSignal

    post_save.connect(_on_story_document, sender=StoryDocument, dispatch_uid="dossier-nuova-fonte")
    post_save.connect(_on_update_signal, sender=UpdateSignal, dispatch_uid="dossier-segnale")
