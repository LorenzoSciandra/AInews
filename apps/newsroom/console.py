"""Console privata di redazione. Solo personale autenticato."""

from __future__ import annotations

import statistics
from datetime import datetime, time, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.jobs.models import Job
from apps.jobs.queue import enqueue
from apps.sources.health import system_health
from apps.sources.ingest import upsert_item
from apps.sources.models import Document, FetchRun, Source
from apps.sources.normalize import canonical_url, clean_text
from apps.sources.parsers import ParsedItem
from apps.sources.seed import DISCOVERY

from .assistant import AssistantUnavailable, assistant_status, draft_with_assistant
from .automation import control, locked_control
from .forms import (
    ClaimFormSet,
    InterestForm,
    ManualDocumentForm,
    MergeForm,
    QueueFilterForm,
    ReasonForm,
    RevisionForm,
    ScoreForm,
    SnoozeForm,
    StoryMetaForm,
)
from .models import (
    AGENTS_MARKER,
    AUTOMATIC,
    AgentRun,
    ChangeLog,
    ClusterSuggestion,
    EditionDay,
    Evidence,
    Revision,
    SelectionAudit,
    Story,
    Topic,
    UpdateSignal,
)
from .preparation import build as build_preparation
from .readiness import GROUPS as READINESS_GROUPS
from .readiness import network_prerequisites, readiness
from .scoring import BAND_LABELS, FEATURE_THRESHOLD
from .selection import (
    audit_sample,
    audit_stats,
    daily_shortlist,
    editing_seconds,
    newsroom_metrics,
    opened_token,
    readmit_as_candidate,
    record_verdict,
)
from .selection import rome_day as selection_day
from .services import (
    EditorialError,
    compare_revisions,
    discard_story,
    keep_separate,
    merge_stories,
    meta_initial,
    publish_revision,
    resolve_signal,
    resume_story,
    set_interest,
    set_scores,
    snooze_story,
    split_document,
    start_draft,
    submit_for_review,
    suspend_story,
    undo_merge,
    validate_revision,
)

staff = staff_member_required(login_url="/redazione/accesso/")


class RateLimitedLoginView(auth_views.LoginView):
    """Accesso con limite ai tentativi: 5 errori in 15 minuti per indirizzo e nome utente."""

    template_name = "console/login.html"
    redirect_authenticated_user = True

    def _key(self):
        ip = self.request.META.get("REMOTE_ADDR", "?")
        user = (self.request.POST.get("username") or "").lower()[:150]
        return f"ainews:login:{ip}:{user}"

    def post(self, request, *args, **kwargs):
        if cache.get(self._key(), 0) >= 5:
            return HttpResponseForbidden("Troppi tentativi di accesso. Riprova fra 15 minuti.")
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        key = self._key()
        cache.set(key, cache.get(key, 0) + 1, 15 * 60)
        return super().form_invalid(form)


def _queue_qs():
    return (
        Story.objects.filter(
            Q(state__in=[Story.State.CANDIDATE, Story.State.WORKING, Story.State.SUSPENDED])
            | Q(needs_attention=True)
            | Q(revisions__state__in=["bozza", "in_revisione"], state=Story.State.PUBLISHED)
        )
        .exclude(state__in=[Story.State.DISCARDED, Story.State.MERGED])
        .distinct()
        .annotate(
            open_signals=Count("signals", filter=Q(signals__resolved_at__isnull=True), distinct=True),
            open_suggestions=Count(
                "cluster_suggestions", filter=Q(cluster_suggestions__status="aperta"), distinct=True
            ),
        )
    )


def _review_delay_stats():
    since = timezone.now() - timedelta(days=30)
    firsts = Revision.objects.filter(number__gte=1, kind="iniziale", published_at__gte=since).select_related(
        "story"
    )
    delays = [(r.published_at - r.story.created_at).total_seconds() / 3600 for r in firsts if r.published_at]
    return {
        "count": len(delays),
        "median_h": round(statistics.median(delays), 1) if delays else None,
        "max_h": round(max(delays), 1) if delays else None,
    }


@staff
@require_POST
@transaction.atomic
def automation_settings(request):
    try:
        hours = int(request.POST.get("hours", ""))
        if not 1 <= hours <= 24 or request.POST.get("mode") not in {"pause", "enable"}:
            raise ValueError
    except ValueError:
        messages.error(request, "Scegli un intervallo da 1 a 24 ore e una modalità.")
        return redirect("console:queue")
    plan = locked_control()
    plan.hours = hours
    plan.paused = request.POST["mode"] == "pause"
    plan.save()
    ChangeLog.objects.create(
        action="automazione", actor=request.user, details={"pausa": plan.paused, "ore": hours}
    )
    messages.success(request, "Impostazioni della pubblicazione salvate.")
    return redirect("console:queue")


@staff
def queue(request):
    form = QueueFilterForm(request.GET or None)
    qs = _queue_qs()
    now = timezone.now()
    data = form.cleaned_data if form.is_valid() else {}
    if data.get("stato"):
        qs = Story.objects.filter(state=data["stato"]).annotate(
            open_signals=Count("signals", filter=Q(signals__resolved_at__isnull=True), distinct=True),
            open_suggestions=Count(
                "cluster_suggestions", filter=Q(cluster_suggestions__status="aperta"), distinct=True
            ),
        )
    if not data.get("rinviate"):
        qs = qs.filter(Q(snoozed_until__isnull=True) | Q(snoozed_until__lte=now))
    if data.get("q"):
        qs = qs.filter(
            Q(working_title__icontains=data["q"]) | Q(revisions__title__icontains=data["q"])
        ).distinct()
    if data.get("tema"):
        qs = qs.filter(topics=data["tema"])
    if data.get("fonte"):
        qs = qs.filter(story_documents__document__source__slug=data["fonte"])
    stories = list(
        qs.prefetch_related("topics", "story_documents__document__source")
        .select_related("published_revision")
        .order_by("-needs_attention", "-score_total", "entered_queue_at")[:200]
    )
    if data.get("banda"):
        stories = [s for s in stories if s.band == data["banda"]]
    for s in stories:
        s.wait_h = round((now - s.entered_queue_at).total_seconds() / 3600, 1)
        s.first_doc = next(iter(s.story_documents.all()), None)
    shortlist = _with_readiness(daily_shortlist(now), now)
    alerts = [
        s
        for s in stories
        if s.score_total >= FEATURE_THRESHOLD and s.solidity >= 2 and not s.published_revision_id
    ]
    automatic_stories = Story.objects.filter(published_revision__generated_by__in=AUTOMATIC)
    return render(
        request,
        "console/queue.html",
        {
            "automation": control(),
            "agents": agents_overview(),
            "automatic_stories": automatic_stories.order_by("-first_published_at")[:10],
            "automatic_alerts": automatic_stories.filter(needs_attention=True).order_by("-updated_at"),
            "auto_sources": Source.objects.filter(auto_publish=True, status="attiva").count(),
            "form": form,
            "stories": stories,
            "alerts": alerts,
            "shortlist": shortlist,
            "group_counts": _group_counts(shortlist),
            "edition_closed": EditionDay.objects.filter(
                day=selection_day(now), closed_at__isnull=False
            ).first(),
            "prerequisites": network_prerequisites(),
            "band_labels": BAND_LABELS,
            "delay": _review_delay_stats(),
            "health": system_health(now),
            "counts": {
                "candidati": Story.objects.filter(state="candidato").count(),
                "aggiornamenti": Story.objects.filter(needs_attention=True).count(),
                "sospese": Story.objects.filter(state="sospesa").count(),
                "pubblicate": Story.objects.public().count(),
            },
        },
    )


def agents_overview() -> dict:
    """Che cosa hanno fatto gli agenti e che cosa aspetta una persona."""
    from .agents.engine import status

    last = AgentRun.objects.first()
    steps = (
        list(AgentRun.objects.filter(cycle=last.cycle).select_related("story").order_by("pk")) if last else []
    )
    waiting = (
        Story.objects.filter(
            revisions__generated_by=AGENTS_MARKER, revisions__state__in=["bozza", "in_revisione"]
        )
        .distinct()
        .order_by("-updated_at")
    )
    for s in waiting:
        note = s.agent_runs.filter(agent=AgentRun.Agent.DESK).first()
        s.agent_note = note.summary if note else ""
    return {
        "status": status(),
        "level": settings.AINEWS["AGENTS"]["level"],
        "steps": steps,
        "waiting": waiting,
        "last_at": last.created_at if last else None,
    }


def _with_readiness(items: list[dict], now) -> list[dict]:
    for item in items:
        item["readiness"] = readiness(item["story"], now)
    return items


def _group_counts(items: list[dict]) -> list[dict]:
    return [
        {"key": k, "label": label, "n": sum(1 for i in items if k in i["readiness"]["keys"])}
        for k, label in READINESS_GROUPS
    ]


def _originals(story: Story) -> list[dict]:
    from .originals import NOT_A_CERTIFICATE, timeline

    links = list(story.original_links.all())
    return [{"link": x, "tempi": timeline(x), "avviso": NOT_A_CERTIFICATE} for x in links]


def _editor_context(story: Story, rev: Revision | None, **extra):
    published = story.published_revision
    docs = list(
        story.story_documents.select_related("document__source", "document__current_version", "derives_from")
    )
    return {
        "story": story,
        "rev": rev,
        "published": published,
        "documents": docs,
        "signals": story.signals.select_related("document_version").order_by("resolved_at", "-created_at"),
        "suggestions": ClusterSuggestion.objects.filter(
            Q(story=story) | Q(other=story), status="aperta"
        ).select_related("story", "other"),
        "log": story.log.select_related("actor")[:30],
        "band_labels": BAND_LABELS,
        "revisions": story.revisions.order_by("-number"),
        "validation": validate_revision(rev) if rev and rev.is_editable else None,
        "diff": compare_revisions(published, rev) if rev and published and rev.pk != published.pk else None,
        "levels": [("breve", "In breve"), ("capire", "Capire"), ("tecnico", "Tecnico")],
        "assistant": assistant_status(),
        "originals": _originals(story),
        "assisted": story.log.filter(action="bozza_assistita", revision=rev).first() if rev else None,
        **extra,
    }


@staff
def social_download(request, pk, revision, lang):
    from django.http import FileResponse, Http404

    from apps.public.languages import available_languages
    from apps.public.social import folder
    from apps.public.today import current_public

    story = get_object_or_404(current_public(), pk=pk, published_revision_id=revision)
    rev = story.published_revision
    if lang not in available_languages(rev):
        raise Http404
    path = folder(rev, lang) / "social.zip"
    if not path.is_file():
        raise Http404
    response = FileResponse(
        path.open("rb"), as_attachment=True, filename=f"ai-news-{pk}-r{rev.number}-{lang}.zip"
    )
    response["Cache-Control"] = "private, no-store"
    return response


def _social_languages(story):
    from apps.public.languages import available_languages
    from apps.public.social import folder

    rev = story.published_revision
    if not rev or story.collection != "attualita" or story.is_backfill or story.state != "pubblicata":
        return []
    return [lang for lang in available_languages(rev) if (folder(rev, lang) / "social.zip").is_file()]


@staff
def story_console(request, pk: int):
    story = get_object_or_404(Story, pk=pk)
    rev = story.revisions.filter(state__in=["bozza", "in_revisione"]).order_by("-number").first()
    initial = {b["key"]: b["value"] for b in story.score_breakdown()} | {
        f"{b['key']}_why": b["why"] for b in story.score_breakdown()
    }
    initial["niche_exception"] = story.niche_exception
    return render(
        request,
        "console/story.html",
        _editor_context(
            story,
            rev or story.published_revision,
            score_form=ScoreForm(initial=initial),
            interest_form=InterestForm(
                initial={"interest": story.interest, "interest_why": story.interest_why}
            ),
            agent_runs=story.agent_runs.all()[:24],
            meta_form=StoryMetaForm(
                instance=story, initial=meta_initial(rev.meta) if rev and rev.meta else None
            ),
            merge_form=MergeForm(story=story),
            snooze_form=SnoozeForm(),
            reason_form=ReasonForm(),
            open_rev=rev,
            social_languages=_social_languages(story),
            prep=build_preparation(story),
            ready_state=readiness(story),
        ),
    )


@staff
def edit_revision(request, pk: int):
    story = get_object_or_404(Story, pk=pk)
    rev = (
        start_draft(story, request.user)
        if request.method == "POST" and "start" in request.POST
        else (story.revisions.filter(state__in=["bozza", "in_revisione"]).order_by("-number").first())
    )
    if rev is None:
        rev = start_draft(story, request.user)
    from apps.sources.models import DocumentVersion

    versions = DocumentVersion.objects.filter(document__story_link__story=story).select_related("document")
    if request.method == "POST" and "save" in request.POST:
        form = RevisionForm(request.POST, instance=rev)
        meta = StoryMetaForm(request.POST, instance=story)
        formset = ClaimFormSet(request.POST, instance=rev, form_kwargs={"versions": versions})
        if form.is_valid() and formset.is_valid() and meta.is_valid():
            with transaction.atomic():
                form.save()
                meta.save(user=request.user)
                for cf in formset.forms:
                    if not cf.has_changed() and not cf.instance.pk:
                        continue
                    if cf.cleaned_data.get("DELETE"):
                        if cf.instance.pk:
                            cf.instance.delete()
                        continue
                    claim = cf.save()
                    for ev in cf.cleaned_data.get("remove_evidence") or []:
                        if ev.claim_id == claim.pk:
                            ev.delete()
                    dv = cf.cleaned_data.get("document_version")
                    if dv:
                        # Stessa versione già collegata: si aggiorna. Altrimenti è una nuova evidenza, e le
                        # altre restano: una conferma o una smentita si aggiungono, non sostituiscono.
                        fields = {
                            "locator": cf.cleaned_data.get("locator", ""),
                            "role": cf.cleaned_data["evidence_role"],
                            "stance": cf.cleaned_data["evidence_stance"],
                        }
                        ev = claim.evidence.filter(document_version=dv).first()
                        if ev is None:
                            Evidence.objects.create(claim=claim, document_version=dv, **fields)
                        else:
                            Evidence.objects.filter(pk=ev.pk).update(**fields)
                ChangeLog.objects.create(
                    action="bozza_modificata",
                    story=story,
                    revision=rev,
                    actor=request.user,
                    details={"secondi": editing_seconds(request.POST.get("aperta_il"))},
                )
            messages.success(request, "Bozza salvata.")
            return redirect("console:edit", pk=story.pk)
        messages.error(request, "Controlla i campi evidenziati.")
    else:
        form = RevisionForm(instance=rev)
        meta = StoryMetaForm(instance=story, initial=meta_initial(rev.meta) if rev.meta else None)
        formset = ClaimFormSet(instance=rev, form_kwargs={"versions": versions})
    return render(
        request,
        "console/edit.html",
        _editor_context(story, rev, form=form, meta_form=meta, formset=formset, opened=opened_token()),
    )


@staff
def preview(request, pk: int):
    story = get_object_or_404(Story, pk=pk)
    rev = (
        story.revisions.filter(state__in=["bozza", "in_revisione"]).order_by("-number").first()
        or story.published_revision
    )
    if rev is None:
        rev = story.revisions.order_by("-number").first()
    from apps.public.charts import CHARTS

    level = request.GET.get("livello", "breve")
    if rev.meta and rev.is_editable:
        # Anteprima con i metadati proposti, solo in memoria: la storia salvata non cambia.
        from datetime import date as _date

        for field in ("format", "evidence_status", "sector", "geo", "has_code", "has_weights"):
            if field in rev.meta:
                setattr(story, field, rev.meta[field])
        if rev.meta.get("event_date"):
            story.event_date = _date.fromisoformat(rev.meta["event_date"])
    resp = render(
        request,
        "console/preview.html",
        {
            "story": story,
            "rev": rev,
            "level": level,
            "levels": [("breve", "In breve"), ("capire", "Capire"), ("tecnico", "Tecnico")],
            "claims": rev.claims.prefetch_related("evidence__document_version__document__source"),
            "chart": CHARTS.get(rev.chart_key),
            "primary": story.primary_document(),
            "preview": True,
        },
    )
    resp["X-Robots-Tag"] = "noindex"
    resp["Cache-Control"] = "private, no-store"
    return resp


def _back(story: Story):
    return redirect("console:story", pk=story.pk)


@staff
@require_POST
def action(request, pk: int, name: str):
    story = get_object_or_404(Story, pk=pk)
    user = request.user
    try:
        if name == "bozza":
            start_draft(story, user, kind=request.POST.get("kind") or None)
            return redirect("console:edit", pk=story.pk)
        if name == "revisione":
            rev = story.revisions.filter(state="bozza").order_by("-number").first()
            if rev is None:
                raise EditorialError("Nessuna bozza da inviare in revisione.")
            submit_for_review(rev, user)
            messages.success(request, "Bozza inviata in revisione.")
        elif name == "pubblica":
            rev = story.revisions.filter(state__in=["bozza", "in_revisione"]).order_by("-number").first()
            if rev is None:
                raise EditorialError("Nessuna bozza da approvare.")
            publish_revision(rev, user, sensitive_ack=request.POST.get("sensitive_ack") == "1")
            messages.success(request, f"Revisione {rev.number} approvata e pubblicata.")
        elif name == "punteggi":
            form = ScoreForm(request.POST)
            if not form.is_valid():
                raise EditorialError(
                    "Punteggi non validi: ogni dimensione va da 0 a 4 con una giustificazione."
                )
            d = form.cleaned_data
            set_scores(
                story,
                user,
                novelty=d["novelty"],
                solidity=d["solidity"],
                impact=d["impact"],
                utility=d["utility"],
                whys={k: d[f"{k}_why"] for k in ("novelty", "solidity", "impact", "utility")},
                niche_exception=d["niche_exception"],
            )
            messages.success(request, f"Punteggio aggiornato: {story.score_total}.")
        elif name == "interesse":
            form = InterestForm(request.POST)
            if not form.is_valid():
                raise EditorialError("Indica un interesse da 0 a 4 e il motivo.")
            set_interest(
                story, user, interest=form.cleaned_data["interest"], why=form.cleaned_data["interest_why"]
            )
            messages.success(request, f"Interesse aggiornato: {story.interest} su 4.")
        elif name == "scarta":
            discard_story(story, user, request.POST.get("reason", ""))
            messages.success(request, "Storia scartata (motivo registrato).")
            return redirect("console:queue")
        elif name == "sospendi":
            suspend_story(story, user, request.POST.get("reason", "") or "Sospesa per verifica")
        elif name == "riprendi":
            resume_story(story, user)
        elif name == "rinvia":
            form = SnoozeForm(request.POST)
            if not form.is_valid():
                raise EditorialError("Indica una data valida.")
            until = timezone.make_aware(datetime.combine(form.cleaned_data["until"], time(6, 0)))
            snooze_story(story, user, until, form.cleaned_data["reason"])
            messages.success(request, "Storia rinviata.")
            return redirect("console:queue")
        elif name == "unisci":
            form = MergeForm(request.POST, story=story)
            if not form.is_valid():
                raise EditorialError("Scegli la storia di destinazione.")
            merge_stories(story, form.cleaned_data["target"], user, form.cleaned_data["reason"])
            messages.success(request, "Storie unite. L'operazione si può annullare dal registro.")
            return redirect("console:story", pk=form.cleaned_data["target"].pk)
        elif name == "annulla-unione":
            entry = get_object_or_404(ChangeLog, pk=request.POST.get("log"), action="unione")
            source = undo_merge(entry, user)
            messages.success(request, "Unione annullata.")
            return redirect("console:story", pk=source.pk)
        elif name == "separa":
            doc = get_object_or_404(Document, pk=request.POST.get("document"))
            new = split_document(story, doc, user, request.POST.get("reason", ""))
            messages.success(request, "Documento separato in una nuova storia candidata.")
            return redirect("console:story", pk=new.pk)
        elif name == "cerca-originali":
            from . import originals

            r = originals.refresh(story)
            messages.success(
                request,
                f"Originali: {r['proposte']} identificativi, {r['lette']} letti nel registro, "
                f"{r['non_trovate']} non trovati, {r['errori']} errori ({r['richieste']} richieste esterne).",
            )
        elif name == "originale":
            from . import originals
            from .models import OriginalLink

            link = get_object_or_404(OriginalLink, pk=request.POST.get("link"), story=story)
            try:
                originals.decide(
                    link, user, request.POST.get("decision") == "conferma", request.POST.get("note", "")
                )
            except ValueError as exc:
                raise EditorialError(str(exc)) from exc
            messages.success(request, f"{link.identifier}: {link.get_status_display().lower()}.")
        elif name == "tieni-separate":
            sug = get_object_or_404(ClusterSuggestion, pk=request.POST.get("suggestion"))
            keep_separate(sug, user)
        elif name == "unisci-suggerita":
            sug = get_object_or_404(ClusterSuggestion, pk=request.POST.get("suggestion"))
            src, dst = (
                (sug.story, sug.other) if not sug.story.published_revision_id else (sug.other, sug.story)
            )
            merge_stories(src, dst, user, "Suggerimento di raggruppamento accettato")
            return redirect("console:story", pk=dst.pk)
        elif name == "segnale":
            sig = get_object_or_404(UpdateSignal, pk=request.POST.get("signal"), story=story)
            resolve_signal(
                sig, user, request.POST.get("resolution") or "valutato: nessun aggiornamento necessario"
            )
        else:
            raise EditorialError("Azione sconosciuta.")
    except EditorialError as exc:
        for e in exc.errors:
            messages.error(request, e)
    return _back(story)


@staff
def manual_insert(request):
    form = ManualDocumentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        source = d["source"] or Source.objects.get(slug="manuale")
        url = canonical_url(d["url"])
        published = (
            timezone.make_aware(datetime.combine(d["published_on"], time(12, 0)))
            if d["published_on"]
            else None
        )
        item = ParsedItem(
            external_id=f"manuale:{url}",
            title=d["title"],
            url=url,
            summary=clean_text(d["summary"]),
            published_at=published,
            kind=d["kind"],
            metadata={"editore": d["publisher"], "controllato_il": d["checked_on"].isoformat()},
        )
        item.raw_url = d["url"]
        doc, version, _created, _prev = upsert_item(source, item, None)
        if version is None:
            messages.info(request, "Questo documento era già stato inserito.")
        else:
            from .pipeline import apply_route, route_document

            action_name, data = route_document(doc, version, source, list(Topic.objects.all()))
            if action_name == "exclude":
                action_name, data = (
                    "candidate",
                    {
                        "score": {
                            "novelty": 3,
                            "novelty_why": "Inserimento manuale",
                            "solidity": 1 if source.slug in DISCOVERY else 2,
                            "solidity_why": "Da verificare",
                            "impact": 2,
                            "impact_why": "Da valutare",
                            "utility": 2,
                            "utility_why": "Da valutare",
                            "total": 0,
                            "band": "verifica" if source.slug in DISCOVERY else "candidato",
                        },
                        "topics": [],
                        "keys": [f"url:{url}"],
                        "why": "Inserimento manuale",
                    },
                )
            with transaction.atomic():
                apply_route(doc, version, source, action_name, data)
            messages.success(request, "Documento registrato e instradato.")
        link = getattr(Document.objects.get(pk=doc.pk), "story_link", None)
        if link:
            return redirect("console:story", pk=link.story_id)
        return redirect("console:queue")
    return render(request, "console/manual.html", {"form": form})


@staff
def sources_console(request):
    sources = Source.objects.order_by("status", "priority", "name")
    runs = FetchRun.objects.select_related("source")[:40]
    since = timezone.now() - timedelta(days=7)
    triage_week = {
        t: Document.objects.filter(triage=t, first_seen_at__gte=since).count()
        for t in ["candidato", "rinviato", "escluso", "archivio"]
    }
    jobs = Job.objects.order_by("-updated_at")[:25]
    return render(
        request,
        "console/sources.html",
        {
            "sources": sources,
            "runs": runs,
            "triage_week": triage_week,
            "jobs": jobs,
            "health": system_health(),
        },
    )


@staff
@require_POST
def run_source(request, slug: str):
    source = get_object_or_404(Source, slug=slug)
    _, created = enqueue(
        "fetch_source",
        {"source_id": source.pk, "trigger": "manuale_console"},
        f"manuale:{source.slug}:{timezone.now():%Y%m%dT%H%M}",
        priority=1,
    )
    messages.success(
        request,
        f"Raccolta di «{source.name}» accodata." if created else "Raccolta già accodata in questo minuto.",
    )
    return redirect("console:sources")


@staff
@require_POST
def readmit_document(request, pk: int):
    doc = get_object_or_404(Document, pk=pk, triage__in=["escluso", "rinviato", "archivio"])
    readmit_as_candidate(doc, request.user, why="Riammesso a mano dal campione")
    messages.success(request, "Documento riammesso come candidato.")
    return redirect(request.POST.get("next") or reverse("console:selection"))


@staff
def selection_review(request):
    """Campione quotidiano di rinviati ed esclusi, con giudizio e indicazioni sulle soglie."""
    sample = audit_sample()
    recent = SelectionAudit.objects.select_related("document__source", "reviewer")[:20]
    return render(
        request,
        "console/selection.html",
        {
            "sample": sample,
            "stats": audit_stats(),
            "recent": recent,
            "verdicts": SelectionAudit.Verdict.choices,
        },
    )


@staff
@require_POST
def selection_verdict(request, pk: int):
    doc = get_object_or_404(Document, pk=pk, triage__in=["escluso", "rinviato", "archivio"])
    verdict = request.POST.get("verdict", "")
    if verdict not in SelectionAudit.Verdict.values:
        messages.error(request, "Scegli un giudizio.")
        return redirect("console:selection")
    record_verdict(
        doc,
        verdict,
        request.user,
        note=request.POST.get("note", "")[:400],
        readmit=bool(request.POST.get("readmit")),
    )
    messages.success(
        request,
        "Giudizio registrato."
        + (" Documento riammesso." if request.POST.get("readmit") and verdict == "meritava" else ""),
    )
    return redirect("console:selection")


@staff
def blind_review(request):
    """Valutazione alla cieca: punteggi e provenienza compaiono solo dopo il giudizio."""
    from .evaluation import GROUPS, daily_batch, evaluate, record
    from .models import BlindJudgment
    from .selection import rome_day

    day = rome_day()
    batch = daily_batch(day)
    if request.method == "POST":
        try:
            if request.POST.get("giorno") != day.isoformat():
                raise ValueError("Giornata cambiata. Controlla la nuova selezione.")
            record(
                request.POST.get("item", ""),
                request.POST.get("verdict", ""),
                request.user,
                day=day,
                batch=batch,
            )
            messages.success(request, "Giudizio registrato.")
        except ValueError as exc:
            messages.error(request, str(exc))
        return redirect("console:blind")
    done = {j.item: j for j in BlindJudgment.objects.filter(day=day, reviewer=request.user)}
    for x in batch:
        x["giudizio"] = done.get(x["item"])
        x["gruppi_letti"] = [GROUPS.get(g, g) for g in x["gruppi"]]
    return render(
        request,
        "console/blind.html",
        {
            "batch": batch,
            "day_key": day.isoformat(),
            "pending": sum(1 for x in batch if not x["giudizio"]),
            "verdicts": BlindJudgment.Verdict.choices,
            "summary": evaluate(),
            "groups": GROUPS,
        },
    )


def _last_run(giro):
    from datetime import datetime

    if giro and giro.get("at"):
        giro = {**giro, "quando": datetime.fromisoformat(giro["at"])}
    return giro


@staff
def metrics(request):
    try:
        days = max(1, min(365, int(request.GET.get("giorni", 30))))
    except ValueError:
        days = 30
    from django.core.cache import cache

    return render(
        request,
        "console/metrics.html",
        {
            "m": newsroom_metrics(days),
            "audit": audit_stats(days),
            "giro": _last_run(cache.get("ainews:risonanza:ultimo_giro")),
        },
    )


@staff
@require_POST
def assist(request, pk: int):
    """Chiede all'assistente una bozza. Il risultato resta una bozza da controllare e approvare."""
    story = get_object_or_404(Story, pk=pk)
    try:
        report = draft_with_assistant(story, request.user)
    except (AssistantUnavailable, EditorialError) as exc:
        messages.error(request, str(exc))
        return redirect("console:story", pk=story.pk)
    note = f"Bozza preparata dall'assistente: {report.kept} affermazioni con citazione verificata"
    if report.dropped:
        note += f", {len(report.dropped)} scartate perché la citazione non è nel testo raccolto"
    if report.explainer:
        note += "; propone una spiegazione visiva (guardala nell'anteprima)"
    elif report.explainer_dropped:
        note += f"; spiegazione visiva scartata ({report.explainer_dropped})"
    messages.success(request, note + ". Controllala prima di approvare.")
    return redirect("console:edit", pk=story.pk)


@staff
@require_POST
def edition(request):
    """Chiude o riapre l'edizione di oggi. Ai lettori arriva solo lo stato, mai i titoli in esame."""
    from apps.public.today import rome_today

    from .models import EditionDay

    day = rome_today()
    row, _ = EditionDay.objects.get_or_create(day=day)
    if request.POST.get("azione") == "chiudi":
        row.closed_at, row.closed_by = timezone.now(), request.user
        messages.success(request, "Edizione di oggi chiusa.")
    else:
        row.closed_at, row.closed_by = None, None
        messages.success(request, "Edizione di oggi riaperta.")
    row.save()
    ChangeLog.objects.create(
        action="edizione_" + ("chiusa" if row.closed_at else "riaperta"),
        actor=request.user,
        details={"giorno": day.isoformat()},
    )
    return redirect("console:queue")


@staff
def questions(request):
    from .models import Question

    rows = Question.objects.select_related("published_version").prefetch_related("versions", "reviews")
    return render(request, "console/questions.html", {"questions": rows})


@staff
def question_console(request, pk: int):
    from .models import Question
    from .questions import (
        QuestionError,
        history,
        open_draft,
        publish,
        resolve_reviews,
        start_draft,
        validate_version,
    )

    question = get_object_or_404(Question, pk=pk)
    if request.method == "POST":
        what = request.POST.get("azione")
        try:
            if what == "bozza":
                start_draft(question, request.user)
                messages.success(
                    request, "Bozza della nuova risposta creata: completala nell'amministrazione."
                )
            elif what == "pubblica":
                draft = open_draft(question)
                if draft is None:
                    raise QuestionError("Nessuna bozza da pubblicare.")
                publish(draft, request.user)
                messages.success(request, f"Versione {draft.number} pubblicata.")
            elif what == "riletta":
                n = resolve_reviews(question, request.user, request.POST.get("esito", ""))
                messages.success(request, f"{n} revisioni chiuse: la risposta resta quella pubblicata.")
        except QuestionError as exc:
            messages.error(request, str(exc))
            for d in exc.details:
                messages.error(request, d)
        return redirect("console:question", pk=question.pk)
    draft = open_draft(question)
    draft_view = None
    if draft is not None:
        rows = list(draft.evidence.select_related("claim__revision__story").order_by("order", "pk"))
        draft_view = {
            "version": draft,
            "proofs": [r for r in rows if r.role == "prova"],
            "limits": [r for r in rows if r.role == "limite"],
            "contests": [r for r in rows if r.role == "contesta"],
            "errors": validate_version(draft),
        }
    return render(
        request,
        "console/question.html",
        {
            "question": question,
            "draft": draft_view,
            "history": history(question),
            "reviews": question.reviews.select_related(
                "story", "revision", "document__source", "resolved_by"
            )[:50],
        },
    )
