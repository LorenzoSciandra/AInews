"""Selezione periodica locale. Nessun servizio generativo, decisioni riproducibili."""

from collections import Counter
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.sources.models import Document, FetchRun, Source

from .bulletins import RISK, compose, trusted_source
from .interest import LEAD_MIN
from .models import Automation, ChangeLog, ClusterSuggestion, EditionDay, Revision, Story
from .pipeline import _evidence_status_for, _initial_claim_text, keys_for, prescore
from .services import EditorialError, publish_revision, validate_revision

MARKER = "bollettino automatico"
POLICY = "2.0"
WINDOW = timedelta(days=5)
DAILY = 5
PER_GROUP = 2
MIN_SCORE = 55
# Le schede per chi sviluppa o studia restano utili, ma non possono riempire il sito.
TECHNICAL_DAILY = 2


class Skip(Exception):
    """Caso previsto, senza modifiche alla storia."""


def control():
    return Automation.objects.filter(pk=1).first() or Automation(pk=1)


def locked_control():
    Automation.objects.get_or_create(pk=1)
    return Automation.objects.select_for_update().get(pk=1)


def schedule(now, delay):
    from apps.jobs.models import Job
    from apps.jobs.queue import enqueue

    if not settings.AINEWS["AUTO_PUBLISH_ENABLED"]:
        return
    plan = control()
    if not plan.enabled or (plan.next_due and now < plan.next_due):
        return
    if Job.objects.filter(
        kind="auto_publish", state__in=[Job.State.QUEUED, Job.State.RUNNING, Job.State.FAILED]
    ).exists():
        return
    # Slot Unix per evitare doppi invii fra scheduler, anche al cambio dell'ora.
    slot = int(now.timestamp()) // (plan.interval * 3600)
    if EditionDay.objects.filter(day=timezone.localdate(now), closed_at__isnull=False).exists():
        return
    enqueue(
        "auto_publish",
        {},
        f"autopubblica:{plan.interval}:{slot}",
        run_after=now + timedelta(seconds=delay),
        priority=8,
    )
    if settings.AINEWS["AGENTS"]["engine"] != "spento":
        # Dopo le schede semplici. Un errore si riprova al giro seguente, non a ripetizione.
        enqueue(
            "agents",
            {},
            f"agenti:{plan.interval}:{slot}",
            run_after=now + timedelta(seconds=delay + 120),
            priority=9,
            max_attempts=1,
        )


def prepare(story, now):
    if (
        story.state != "candidato"
        or story.published_revision_id
        or story.is_backfill
        or story.collection != "attualita"
        or story.merged_into_id
        or not story.score_auto
        or story.needs_attention
        or (story.snoozed_until and story.snoozed_until > now)
        or story.log.filter(actor__isnull=False).exists()
    ):
        raise Skip("Decisione umana o storia non disponibile")
    if story.is_sensitive or story.signals.filter(resolved_at__isnull=True).exists():
        raise Skip("Tema delicato o aggiornamento aperto")
    if (
        story.story_documents.filter(role="contestazione").exists()
        or story.original_links.exclude(conflicts=[]).exists()
        or ClusterSuggestion.objects.filter(Q(story=story) | Q(other=story), status="aperta").exists()
    ):
        raise Skip("Contestazione, conflitto o possibile duplicato")
    revision = story.revisions.select_for_update().filter(number=1).first()
    if (
        not revision
        or revision.generated_by != "scheda automatica"
        or revision.state != "bozza"
        or revision.kind != "iniziale"
        or revision.author_id
        or revision.reviewer_id
        or revision.sensitive_checked
        or not revision.announce
        or story.revisions.count() != 1
        or any(
            getattr(revision, f)
            for f in Revision.CONTENT_FIELDS
            if f not in {"kind", "title", "importance", "event_date"}
        )
    ):
        raise Skip("Bozza non intatta")
    links = list(story.story_documents.filter(role="originale", derives_from__isnull=True))
    if len(links) != 1:
        raise Skip("Manca un originale univoco")
    doc = Document.objects.select_for_update().get(pk=links[0].document_id)
    src = Source.objects.select_for_update().get(pk=doc.source_id)
    doc.source = src
    if (
        not src.auto_publish
        or not src.is_automatic
        or not trusted_source(src)
        or src.terms_status not in {Source.Terms.VERIFIED, Source.Terms.CONDITIONS}
        or not src.terms_checked_on
        or src.origin_group != story.origin_group
    ):
        raise Skip("Fonte non abilitata o non conforme al registro")
    if not src.last_success_at or now - src.last_success_at > timedelta(hours=24) or src.consecutive_failures:
        raise Skip("Fonte in errore o controllo scaduto")
    v = doc.current_version
    if (
        doc.url_flagged
        or doc.is_backfill
        or doc.triage != "candidato"
        or not v
        or v.document_id != doc.pk
        or not v.fetch_run_id
        or v.fetch_run.source_id != src.pk
        or v.fetch_run.outcome != FetchRun.Outcome.SUCCESS
        or v.fetch_run.trigger not in {"scheduler", "controllo_giornaliero", "manuale", "cli"}
    ):
        raise Skip("Provenienza non confermata da una raccolta reale")
    if (
        not doc.published_at
        or doc.published_at != v.published_at
        or not now - WINDOW <= doc.published_at <= now
        or revision.event_date != doc.published_at.date()
        or story.event_date != revision.event_date
    ):
        raise Skip("Data assente, discordante o fuori finestra")
    if (
        RISK.search(v.title)
        or RISK.search(v.summary)
        or story.evidence_status != _evidence_status_for(doc, src)
        or revision.title != v.title[:300]
        or doc.title != v.title
        or not doc.canonical_url
    ):
        raise Skip("Contenuto delicato o metadati cambiati")
    claim = revision.claims.first()
    evidence = claim.evidence.first() if claim else None
    if (
        not evidence
        or revision.claims.count() != 1
        or claim.evidence.count() != 1
        or evidence.document_version_id != v.pk
        or evidence.role != "primaria"
        or evidence.stance != "supporta"
        or (claim.text, claim.kind) != _initial_claim_text(doc, v, src)
        or claim.subject != src.publisher
        or claim.value
        or claim.unit
        or claim.protocol
        or claim.chart_data
    ):
        raise Skip("Affermazione modificata o versione non corrente")
    keys = keys_for(doc, v)
    if (
        not story.keys.filter(key=f"url:{doc.canonical_url}").exists()
        or Story.objects.exclude(pk=story.pk).filter(keys__key__in=keys).exists()
    ):
        raise Skip("Identità del documento ambigua")
    topics = list(story.topics.all())
    score = prescore(doc, v, src, topics)
    if (
        not topics
        or score["centrality"] != "centrale"
        or score["total"] < MIN_SCORE
        or score["solidity"] < 2
        or score["novelty"] < 3
        or score["impact"] < 2
        or any(score[k] != getattr(story, k) for k in ("novelty", "solidity", "utility", "impact"))
    ):
        raise Skip("Rilevanza, novità o solidità insufficienti")
    fields = compose(doc, v)
    if not fields:
        raise Skip("Nessuna scheda affidabile per questo formato o indirizzo")
    for field, value in fields.items():
        setattr(revision, field, value)
    revision.generated_by = MARKER
    # In evidenza va ciò che interessa a molti: un rilascio per sviluppatori non ci arriva con il solo punteggio.
    revision.importance = "evidenza" if score["total"] >= 75 and story.interest > LEAD_MIN else "tematico"
    revision.clean_fields()
    result = validate_revision(revision)
    if result.errors:
        raise Skip(result.errors[0])
    return revision, doc, v, score, claim, evidence


def publish(data):
    rev, doc, v, score, claim, evidence = data
    rev.save()
    claim.text = rev.what_changed
    claim.save(update_fields=["text"])
    if doc.kind == "release":
        evidence.locator = "Versione stabile e note di rilascio del progetto"
        evidence.save(update_fields=["locator"])
    published = publish_revision(rev, None)
    ChangeLog.objects.create(
        story=rev.story,
        revision=published,
        action="pubblicazione_automatica",
        details={"regole": POLICY, "fonte": doc.source.slug, "versione": v.pk, "punteggio": score},
    )


@transaction.atomic
def run(*, preview=False, now=None):
    now = now or timezone.now()
    plan = control() if preview else locked_control()
    if not preview and (not plan.enabled or (plan.next_due and now < plan.next_due)):
        return {"stato": "in pausa o non ancora dovuta"}
    if EditionDay.objects.filter(day=timezone.localdate(now), closed_at__isnull=False).exists():
        return {"stato": "edizione chiusa"}
    groups = Counter(
        Revision.objects.filter(
            generated_by=MARKER, kind="iniziale", published_at__gte=now - timedelta(hours=24)
        ).values_list("story__origin_group", flat=True)
    )
    recent = Story.objects.filter(
        collection="attualita",
        state="candidato",
        is_backfill=False,
        published_revision__isnull=True,
        event_date__gte=(now - WINDOW).date(),
    ).order_by("-interest", "-score_total", "-event_date", "-pk")
    technical = Revision.objects.filter(
        generated_by=MARKER,
        kind="iniziale",
        published_at__gte=now - timedelta(hours=24),
        story__interest__lt=LEAD_MIN,
    ).count()
    chosen = []
    decisions = []
    skipped = Counter()
    for pk in recent.values_list("pk", flat=True)[:250]:
        if sum(groups.values()) >= DAILY:
            break
        try:
            with transaction.atomic():
                story = Story.objects.select_for_update().get(pk=pk)
                if groups[story.origin_group] >= PER_GROUP:
                    raise Skip("Limite per origine")
                if story.interest < LEAD_MIN and technical >= TECHNICAL_DAILY:
                    raise Skip("Limite giornaliero delle schede per specialisti")
                data = prepare(story, now)
                rev, doc, v, score, _, _ = data
                if not preview:
                    publish(data)
                chosen.append(
                    {
                        "id": pk,
                        "titolo": rev.title,
                        "fonte": doc.source.slug,
                        "versione": v.pk,
                        "punti": score["total"],
                        "interesse": story.interest,
                    }
                )
                technical += story.interest < LEAD_MIN
                groups[story.origin_group] += 1
        except (Skip, EditorialError, ValidationError, Story.DoesNotExist) as exc:
            reason = str(exc)[:180]
            skipped[reason] += 1
            decisions.append({"id": pk, "motivo": reason})
    report = {
        "stato": "simulazione" if preview else "completata",
        "selezionate": chosen,
        "escluse": dict(skipped),
        "dettaglio": decisions,
        "regole": POLICY,
    }
    if not preview:
        plan.report = report
        plan.last_run = now
        plan.save()
    return report


@transaction.atomic
def hold_if_automatic(story, reason):
    """Una revoca sospende solo la scheda ancora automatica. Ripristino esplicito dalla console."""
    from .services import suspend_story

    fresh = Story.objects.select_for_update().get(pk=story.pk)
    if (
        fresh.state != Story.State.PUBLISHED
        or not fresh.published_revision_id
        or not fresh.published_revision.automatic
    ):
        return
    suspend_story(fresh, None, reason)
    Story.objects.filter(pk=fresh.pk).update(needs_attention=True)
