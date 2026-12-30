"""Raccolta di una fonte: acquisire, normalizzare, registrare, instradare."""

from __future__ import annotations

import logging
import re
import time
import unicodedata
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from .http import FetchError, safe_get
from .models import Document, DocumentVersion, FetchRun, HostThrottle, Source
from .normalize import content_hash, is_suspicious_url, loose_hash
from .parsers import FeedParseError, ParsedFeed, ParsedItem, parse_github_releases, parse_xml_feed
from .robots import is_allowed
from .seed import DISCOVERY

log = logging.getLogger("ainews.ingest")
LOCK_TTL = timedelta(minutes=10)


class SourceBusy(Exception):
    pass


def acquire_lock(source: Source) -> bool:
    now = timezone.now()
    updated = (
        Source.objects.filter(pk=source.pk)
        .filter(Q(fetch_lock_until__isnull=True) | Q(fetch_lock_until__lt=now))
        .update(fetch_lock_until=now + LOCK_TTL)
    )
    return updated == 1


def release_lock(source: Source) -> None:
    Source.objects.filter(pk=source.pk).update(fetch_lock_until=None)


def wait_for_host(host: str, min_interval: float) -> float:
    """Prenota il prossimo slot per l'host (fra tutti i worker) e attende. Restituisce i secondi attesi."""
    if min_interval <= 0:
        return 0.0
    with transaction.atomic():
        HostThrottle.objects.get_or_create(host=host, defaults={"next_allowed_at": timezone.now()})
        row = HostThrottle.objects.select_for_update().get(host=host)
        now = timezone.now()
        start = max(now, row.next_allowed_at)
        row.next_allowed_at = start + timedelta(seconds=min_interval)
        row.save(update_fields=["next_allowed_at"])
    wait = (start - now).total_seconds()
    if wait > 0:
        time.sleep(min(wait, 60))
    return wait


def github_repo_from_url(url: str) -> str:
    parts = [p for p in urlsplit(url).path.split("/") if p]
    # /repos/{owner}/{repo}/releases
    if len(parts) >= 4 and parts[0] == "repos":
        return f"{parts[1]}/{parts[2]}"
    raise FetchError(f"URL GitHub non riconosciuto: {url}", temporary=False)


def parse_body(source: Source, body: bytes) -> ParsedFeed:
    if source.kind == Source.Kind.GITHUB_RELEASES:
        return parse_github_releases(body, github_repo_from_url(source.url))
    parsed = parse_xml_feed(body)
    if source.slug in {"lex-fridman", "hacker-news"}:
        # Il feed del podcast include anche centinaia di episodi storici.
        if source.slug == "lex-fridman":
            parsed.items = parsed.items[:12]
        for item in parsed.items:
            item.summary = ""
            item.links = []
            item.metadata = {}
    from .seed import PEER_REVIEWED

    if source.slug in PEER_REVIEWED:
        for item in parsed.items:
            if source.slug == "pmlr":
                item.kind = "atti"
                # Il feed intitola i volumi «v362»: il nome della conferenza è nella descrizione.
                if re.fullmatch(r"v\d+", item.title.strip()) and item.summary:
                    item.title = f"{item.summary[:300]} (PMLR {item.title.strip()})"
            else:
                item.kind = "articolo"
    if source.excerpt_chars:
        from .normalize import clean_text

        # Condizioni che vietano di conservare porzioni significative: estratto breve, i link restano.
        for item in parsed.items:
            full = clean_text(item.summary, 10**7)
            item.summary = clean_text(item.summary, source.excerpt_chars)
            if len(full) > len(item.summary):
                # Troncamento documentato: solo così una differenza sul finale può dirsi cosmetica.
                item.metadata = {**(item.metadata or {}), "estratto_troncato": True}
    return parsed


def significant_refs(item: ParsedItem) -> list[str]:
    """Riferimenti che cambiano il significato anche a testo invariato: codice e lavori citati."""
    meta = item.metadata or {}
    refs = [f"repo:{r.lower()}" for r in meta.get("linked_repos", [])]
    refs += [f"doi:{d.lower()}" for d in meta.get("cited_dois", [])]
    return sorted(set(refs))


def signature(item: ParsedItem) -> str:
    """Impronta del contenuto. Senza riferimenti resta identica a quella storica (nessuna versione spuria)."""
    parts = [item.title, item.summary, item.version_label, item.url]
    refs = significant_refs(item)
    if refs:
        parts.append("riferimenti:" + ",".join(refs))
    return content_hash(*parts)


def upsert_item(source: Source, item: ParsedItem, run: FetchRun | None, backfill: bool = False):
    """Registra il documento e, se il contenuto è cambiato, una nuova versione (mai sovrascritta)."""
    now = timezone.now()
    flagged = bool(item.url) and is_suspicious_url(item.url)
    with transaction.atomic():
        doc, created = Document.objects.get_or_create(
            source=source,
            external_id=item.external_id,
            defaults={
                "kind": item.kind,
                "title": item.title[:600],
                "canonical_url": "" if flagged else item.url,
                "url_flagged": flagged or (not item.url and bool(item.raw_url)),
                "authors": item.authors,
                "language": source.language,
                "identifiers": item.identifiers,
                "outbound_links": [u for u in item.links if not is_suspicious_url(u)],
                "published_at": item.published_at,
                "source_updated_at": item.updated_at,
                "first_seen_at": now,
                "last_seen_at": now,
                "is_backfill": backfill,
            },
        )
        doc = Document.objects.select_for_update().get(pk=doc.pk)
        chash = signature(item)
        links = [u for u in item.links if not is_suspicious_url(u)]
        known = doc.versions.filter(content_hash=chash).first()
        if known is not None:
            # Testo già noto. I link però contano anche a testo invariato, e A → B → A riporta corrente A.
            updates = {"last_seen_at": now}
            if doc.current_version_id != known.pk:
                known.metadata = {
                    **known.metadata,
                    "ripristinata": [*known.metadata.get("ripristinata", []), now.isoformat()][-10:],
                }
                known.save(update_fields=["metadata"])
                updates.update(current_version=known, title=known.title)
            if links != (doc.outbound_links or []):
                removed = [u for u in doc.outbound_links or [] if u not in links]
                if removed:
                    known.metadata = {
                        **known.metadata,
                        "link_rimossi": [*known.metadata.get("link_rimossi", []), *removed][-50:],
                    }
                    known.save(update_fields=["metadata"])
                updates["outbound_links"] = links
            Document.objects.filter(pk=doc.pk).update(**updates)
            doc.refresh_from_db()
            return doc, None, created, None
        previous = doc.current_version
        number = (doc.versions.aggregate(m=Max("number"))["m"] or 0) + 1
        metadata = dict(item.metadata)
        if item.published_at is None:
            metadata["data_ignota"] = True
        version = DocumentVersion.objects.create(
            document=doc,
            number=number,
            version_label=item.version_label[:40],
            content_hash=chash,
            loose_hash=loose_hash(item.title, item.summary),
            title=item.title[:600],
            summary=item.summary,
            categories=item.categories,
            metadata=metadata,
            published_at=item.published_at,
            source_updated_at=item.updated_at,
            fetched_at=now,
            fetch_run=run,
        )
        doc.current_version = version
        doc.title = item.title[:600]
        doc.last_seen_at = now
        doc.source_updated_at = item.updated_at or doc.source_updated_at
        if doc.published_at is None and item.published_at is not None:
            doc.published_at = item.published_at
        doc.identifiers = {**(doc.identifiers or {}), **item.identifiers}
        # I link sono quelli della versione corrente: un link tolto dalla fonte non deve più produrre eco.
        removed = [u for u in doc.outbound_links or [] if u not in links]
        if removed:
            version.metadata = {**version.metadata, "link_rimossi": removed[:50]}
            version.save(update_fields=["metadata"])
        doc.outbound_links = links
        doc.save()
        return doc, version, created, previous


REROUTABLE = {"raccolto", "rinviato", "escluso", "archivio"}


def _plain(text: str) -> str:
    return re.sub(r"[^\w]+", "", unicodedata.normalize("NFKD", (text or "").lower()))


# Ciò che cambia il significato anche quando le lettere restano: segni, numeri, decimali, percentuali, negazioni.
SIGNIFICANT_RE = re.compile(
    r"[+\-−±]?\d+(?:[.,]\d+)*\s*(?:%|‰)?|\b(?:non|not|no|never|mai|senza|without|nessun\w*|none|neither|nor)\b",
    re.I,
)


def _significant(text: str) -> list[str]:
    return [
        re.sub(r"\s+", "", m.group(0)).replace("−", "-").lower() for m in SIGNIFICANT_RE.finditer(text or "")
    ]


def _truncated(version: DocumentVersion, limit: int) -> bool:
    """Estratto troncato: lo dice la versione, oppure (versioni precedenti alla registrazione) la lunghezza al limite."""
    meta = version.metadata or {}
    return bool(meta.get("estratto_troncato")) or bool(limit and len(version.summary or "") >= limit - 5)


def cosmetic_change(old: DocumentVersion, new: DocumentVersion, limit: int = 0) -> bool:
    """Solo punteggiatura, spazi o maiuscole, senza toccare numeri, segni o negazioni.

    Una tolleranza sul finale (dove il taglio dell'estratto può spostarsi) vale solo se entrambe le versioni
    sono troncate, e mai su un estratto breve.
    """
    if _plain(old.title) != _plain(new.title) or _significant(old.title) != _significant(new.title):
        return False
    a, b = old.summary or "", new.summary or ""
    if _plain(a) == _plain(b):
        return _significant(a) == _significant(b)
    if not (_truncated(old, limit) and _truncated(new, limit)):
        return False
    margin = 40
    pa, pb = sorted((_plain(a), _plain(b)), key=len)
    if len(pa) < 4 * margin or len(pb) - len(pa) > margin or not pb.startswith(pa[: len(pa) - margin]):
        return False
    sa, sb = _significant(a), _significant(b)
    common = min(len(sa), len(sb)) - 1  # l'ultimo elemento può cadere nel taglio
    return sa[: max(0, common)] == sb[: max(0, common)]


def _is_old(doc: Document, now, created: bool, first_run: bool = False) -> bool:
    """Alla prima raccolta, un documento pubblicato prima della finestra è contesto e non novità.

    Senza data (JMLR indica solo l'anno, PMLR nessuna) non si può dire: ciò che c'è già alla prima raccolta
    di una fonte è il suo arretrato e diventa archivio; da lì in poi conta la data del primo rilevamento.
    """
    if not created:
        return False
    if doc.published_at is None:
        return first_run
    return doc.published_at < now - timedelta(days=settings.AINEWS["CANDIDATE_WINDOW_DAYS"])


def process_items(
    source: Source,
    items: list[ParsedItem],
    run: FetchRun | None,
    backfill: bool = False,
    now=None,
) -> dict:
    """Registra gli elementi e decide il loro percorso.

    Stati possibili di un documento non collegato: candidato (storia creata), escluso (non pertinente),
    rinviato (pertinente ma oltre la quota di questa raccolta) o archivio (già vecchio alla prima raccolta).
    Uno scarto del curatore riguarda la storia e non viene mai rimesso in discussione qui.
    """
    from apps.newsroom.models import Topic
    from apps.newsroom.pipeline import apply_route, handle_new_version, route_document

    now = now or timezone.now()
    topics_all = list(Topic.objects.all())
    counts = {
        "new": 0,
        "updated": 0,
        "candidates": 0,
        "attached": 0,
        "excluded": 0,
        "deferred": 0,
        "archived": 0,
    }
    pending = []
    first_run = not Document.objects.filter(source=source).exists()
    for item in items:
        doc, version, created, previous = upsert_item(source, item, run, backfill=backfill)
        if version is None:
            continue
        counts["new" if created else "updated"] += 1
        if hasattr(doc, "story_link"):
            with transaction.atomic():
                handle_new_version(doc, version, previous)
            continue
        if not created and doc.triage not in REROUTABLE:
            continue
        if not created and doc.triage == Document.Triage.ARCHIVE:
            if previous is not None and cosmetic_change(previous, version, source.excerpt_chars):
                # Punteggiatura, spazi, maiuscole: la classificazione storica resta.
                continue
            comeback = (
                "Rientrato dall'archivio dopo una modifica sostanziale "
                f"(versione {version.number}: titolo o estratto cambiati)"
            )
            version.metadata = {**version.metadata, "rientro": comeback}
            version.save(update_fields=["metadata"])
        else:
            comeback = ""
        # Un documento nuovo, o cambiato dopo un rinvio o un'esclusione automatica, si rivaluta da capo.
        action, data = route_document(doc, version, source, topics_all)
        if comeback and action == "candidate":
            data = {**data, "why": f"{comeback}. {data.get('why', '')}".strip()}
        if action == "candidate" and (backfill or _is_old(doc, now, created, first_run)):
            _set_triage(
                doc,
                Document.Triage.ARCHIVE,
                (
                    f"Pubblicato il {doc.published_at:%d/%m/%Y}, prima della finestra di "
                    f"{settings.AINEWS['CANDIDATE_WINDOW_DAYS']} giorni: conservato come contesto"
                )
                if doc.published_at
                else "Senza data e già presente alla prima raccolta della fonte: arretrato conservato come contesto",
                data["score"],
            )
            counts["archived"] += 1
        elif action == "candidate":
            pending.append((data["score"]["total"], doc, version, data))
        else:
            with transaction.atomic():
                outcome = apply_route(doc, version, source, action, data)
            counts["attached" if outcome.attached else "excluded"] += 1

    limit = source.max_candidates_per_run
    _create_candidates(source, pending, limit, topics_all, counts)
    if not backfill:
        _recover_deferred(source, limit, topics_all, counts, now)
    return counts


def _set_triage(doc: Document, state: str, reason: str, score: dict | None = None) -> None:
    fields = {"triage": state, "triage_reason": reason[:500]}
    if score is not None:
        fields["prescore"] = score
    Document.objects.filter(pk=doc.pk).update(**fields)
    doc.triage, doc.triage_reason = state, reason[:500]


def _create_candidates(source, pending, limit, topics_all, counts) -> int:
    from apps.newsroom.pipeline import apply_route, route_document

    pending.sort(key=lambda p: p[0], reverse=True)
    slots_used = 0
    for total, doc, version, data in pending:
        with transaction.atomic():
            # Un elemento precedente dello stesso feed può aver appena creato la storia a cui questo appartiene.
            action, fresh = route_document(doc, version, source, topics_all)
            if action in {"attach_key", "attach_origin"}:
                apply_route(doc, version, source, action, fresh)
                counts["attached"] += 1
            elif slots_used < limit:
                if action == "candidate":
                    data = {**data, "related": fresh.get("related", [])}
                outcome = apply_route(doc, version, source, "candidate", data)
                counts["candidates" if outcome.created_story else "attached"] += 1
                slots_used += 1
            else:
                _set_triage(
                    doc,
                    Document.Triage.DEFERRED,
                    f"Oltre il limite di {limit} candidati per raccolta (punteggio preliminare {total}): "
                    "rientra se cambia o quando si libera un posto",
                    data["score"],
                )
                counts["deferred"] += 1
    return slots_used


def _recover_deferred(source, limit, topics_all, counts, now) -> None:
    """Recupera i rinviati più promettenti finché la fonte resta sotto la sua quota nelle ultime 24 ore.

    La quota vale quindi anche come tetto giornaliero: il rumore non rientra dalla porta di servizio.
    I rinviati troppo vecchi decadono con il loro motivo.
    """
    from apps.newsroom.models import StoryDocument
    from apps.newsroom.pipeline import apply_route, route_document

    recent = StoryDocument.objects.filter(
        document__source=source,
        role="contesto" if source.slug in DISCOVERY else "originale",
        added_at__gte=timezone.now() - timedelta(hours=24),
    ).count()
    free_slots = limit - recent

    horizon = now - timedelta(days=settings.AINEWS["DEFERRAL_DAYS"])
    deferred = Document.objects.filter(
        source=source, triage=Document.Triage.DEFERRED, story_link__isnull=True
    )
    expired = deferred.filter(first_seen_at__lt=horizon)
    n_expired = expired.update(
        triage=Document.Triage.EXCLUDED,
        triage_reason=f"Rinviato per capacità e non recuperato entro {settings.AINEWS['DEFERRAL_DAYS']} giorni",
    )
    counts["expired"] = n_expired
    if free_slots <= 0:
        return
    candidates = sorted(
        deferred.filter(first_seen_at__gte=horizon).select_related("current_version"),
        key=lambda d: (d.prescore or {}).get("total", 0),
        reverse=True,
    )
    for doc in candidates:
        if free_slots <= 0:
            break
        version = doc.current_version
        with transaction.atomic():
            action, data = route_document(doc, version, source, topics_all)
            if action == "candidate":
                data["why"] = "Recuperato dai rinviati: posto libero in questa raccolta. " + data.get(
                    "why", ""
                )
                outcome = apply_route(doc, version, source, "candidate", data)
                counts["candidates" if outcome.created_story else "attached"] += 1
                counts["recovered"] = counts.get("recovered", 0) + 1
                free_slots -= 1
            else:
                apply_route(doc, version, source, action, data)


def _mark_failure(source: Source, run: FetchRun, exc: Exception, now) -> None:
    source.consecutive_failures += 1
    source.failing_since = source.failing_since or now
    source.last_error = str(exc)[:2000]
    retry_after = getattr(exc, "retry_after", None)
    status = getattr(exc, "status", None)
    source.last_http_status = status
    backoff = min(
        timedelta(minutes=source.cadence_minutes),
        timedelta(minutes=5 * 2 ** (source.consecutive_failures - 1)),
    )
    source.next_due_at = now + backoff
    if retry_after and retry_after > now:
        source.retry_after_until = retry_after
        source.next_due_at = max(source.next_due_at, retry_after)
    run.outcome = FetchRun.Outcome.ERROR
    run.error = str(exc)[:4000]
    run.http_status = status


def fetch_source(
    source: Source,
    *,
    trigger: str = "manuale",
    body_override: bytes | None = None,
    transport=None,
    resolver=None,
    backfill: bool = False,
    reference_now=None,
) -> FetchRun:
    """Esegue una raccolta completa e aggiorna lo stato della fonte. Non solleva per errori della fonte.

    `reference_now` serve all'acquisizione offline: la finestra di attualità si misura dalla data dell'istantanea.
    """
    now = timezone.now()
    if not acquire_lock(source):
        return FetchRun.objects.create(
            source=source,
            trigger=trigger,
            outcome=FetchRun.Outcome.SKIPPED,
            finished_at=now,
            error="Raccolta già in corso su un altro worker",
        )
    run = FetchRun.objects.create(source=source, trigger=trigger, started_at=now)
    source.refresh_from_db()
    try:
        if body_override is None and source.retry_after_until and source.retry_after_until > now:
            run.outcome = FetchRun.Outcome.SKIPPED
            run.error = (
                f"La fonte ha chiesto di attendere fino a {source.retry_after_until:%Y-%m-%d %H:%M} UTC"
            )
            return run
        source.last_attempt_at = now
        http_kwargs = {}
        if transport is not None:
            http_kwargs["transport"] = transport
        if resolver is not None:
            http_kwargs["resolver"] = resolver
        try:
            bodies: list[bytes] = []
            new_etag, new_lm, status = source.etag, source.last_modified, 200
            if body_override is not None:
                bodies = [body_override]
                run.diagnostics["modalita"] = "offline (dati locali)"
            else:
                if source.kind == Source.Kind.MANUAL or not source.url:
                    raise FetchError("Fonte manuale: nessuna raccolta automatica", temporary=False)
                if source.robots_exception:
                    run.diagnostics["robots"] = f"eccezione documentata: {source.robots_exception[:200]}"
                else:
                    allowed, why = is_allowed(source.url, **http_kwargs)
                    run.diagnostics["robots"] = why
                    if not allowed:
                        raise FetchError(why, temporary=False)
                pages = (
                    source.backfill_pages if backfill and source.kind == Source.Kind.GITHUB_RELEASES else 1
                )
                for page in range(1, pages + 1):
                    url = source.url
                    if page > 1:
                        url += ("&" if "?" in url else "?") + f"page={page}"
                    wait_for_host(urlsplit(url).hostname or "", source.min_request_interval_s)
                    res = safe_get(
                        url,
                        allowed_hosts=source.allowed_hosts(),
                        max_bytes=source.max_bytes,
                        etag="" if backfill else source.etag,
                        last_modified="" if backfill else source.last_modified,
                        **http_kwargs,
                    )
                    status = res.status
                    run.http_status = res.status
                    if res.not_modified:
                        break
                    run.bytes_received += len(res.body)
                    bodies.append(res.body)
                    if page == 1:
                        new_etag = res.headers.get("etag", "")[:400]
                        new_lm = res.headers.get("last-modified", "")[:100]
                    if 'rel="next"' not in res.headers.get("link", ""):
                        break
            if status == 304 and not bodies:
                run.outcome = FetchRun.Outcome.NOT_MODIFIED
                counts = {"new": 0, "updated": 0, "candidates": 0}
                source.zero_streak = 0
            else:
                items: list[ParsedItem] = []
                for body in bodies:
                    parsed = parse_body(source, body)
                    items.extend(parsed.items)
                run.items_found = len(items)
                counts = process_items(source, items, run, backfill=backfill, now=reference_now)
                run.outcome = FetchRun.Outcome.SUCCESS if items else FetchRun.Outcome.EMPTY
                source.zero_streak = 0 if items else source.zero_streak + 1
                source.last_item_count = len(items)
                # Il cursore si aggiorna solo dopo aver salvato i documenti.
                if body_override is None and not backfill:
                    source.etag, source.last_modified = new_etag, new_lm
                dates = [i.published_at for i in items if i.published_at]
                source.cursor = {
                    **(source.cursor or {}),
                    "ultimo_elemento": max(dates).isoformat()
                    if dates
                    else (source.cursor or {}).get("ultimo_elemento"),
                    "ultima_raccolta": now.isoformat(),
                }
            run.items_new = counts.get("new", 0)
            run.items_updated = counts.get("updated", 0)
            run.candidates_created = counts.get("candidates", 0)
            run.diagnostics.update({k: v for k, v in counts.items()})
            source.consecutive_failures = 0
            source.failing_since = None
            source.last_error = ""
            source.last_http_status = status
            source.last_success_at = now
            source.retry_after_until = None
            source.next_due_at = now + timedelta(minutes=source.cadence_minutes)
        except (FetchError, FeedParseError) as exc:
            _mark_failure(source, run, exc, now)
            if isinstance(exc, FeedParseError):
                run.diagnostics["inizio_risposta"] = repr(bodies[0][:200]) if bodies else ""
            log.warning("raccolta fallita: %s", exc, extra={"source": source.slug})
        except Exception as exc:  # errore interno: si registra e si lascia ritentare al worker
            _mark_failure(source, run, RuntimeError(f"Errore interno: {exc.__class__.__name__}: {exc}"), now)
            raise
        return run
    finally:
        run.finished_at = timezone.now()
        run.save()
        if body_override is None:
            source.fetch_lock_until = None
            source.save()
        else:
            # Un'acquisizione da file locale non è un controllo della fonte: lo stato di salute resta invariato.
            Source.objects.filter(pk=source.pk).update(fetch_lock_until=None)
        log.info(
            "raccolta %s: %s (nuovi %s, candidati %s)",
            source.slug,
            run.outcome,
            run.items_new,
            run.candidates_created,
            extra={"source": source.slug, "run": run.pk},
        )
