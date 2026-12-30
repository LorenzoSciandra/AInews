"""Misure sui dati reali per verificare la selezione: flusso dei documenti, risonanza, abbinamenti, rischi.

Non modifica nulla. Lo stesso codice gira prima e dopo una modifica delle regole, così il confronto è onesto:
`manage.py misura_selezione --etichetta prima` e poi `--etichetta dopo`, con i due file JSON in docs/misure/.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

from apps.sources.models import Document, DocumentVersion, Signal

from .models import Story

REASONS = [
    ("quota", r"^Oltre il limite"),
    ("filtro_tematico", r"^Fuori dai temi"),
    ("generalista_senza_ia", r"^Fonte generalista"),
    ("pertinenza_aggiornata", r"^Scartata in automatico"),
    ("arretrato_senza_data", r"^Senza data"),
    ("vecchio_alla_prima_raccolta", r"^(Pubblicato il|Archiviata in automatico)"),
]


def _reason_kind(text: str) -> str:
    for name, pattern in REASONS:
        if re.search(pattern, text or ""):
            return name
    return "altro"


def funnel(now, days: int = 7) -> dict:
    out = {}
    for label, qs in [
        ("tutti", Document.objects.filter(first_seen_at__lte=now)),
        (
            f"ultimi_{days}_giorni",
            Document.objects.filter(first_seen_at__gte=now - timedelta(days=days), first_seen_at__lte=now),
        ),
    ]:
        by_triage = Counter(qs.values_list("triage", flat=True))
        reasons = Counter(
            f"{t}:{_reason_kind(r)}"
            for t, r in qs.filter(triage__in=["escluso", "rinviato", "archivio"]).values_list(
                "triage", "triage_reason"
            )
        )
        out[label] = {"totale": qs.count(), "per_stato": dict(by_triage), "per_motivo": dict(reasons)}
    stories = Story.objects.filter(collection=Story.Collection.CURRENT)
    out["storie_per_stato"] = dict(Counter(stories.values_list("state", flat=True)))
    out["storie_per_evidenza"] = dict(
        Counter(stories.exclude(state__in=["scartata", "unita"]).values_list("evidence_status", flat=True))
    )
    return out


def _in_scope(now):
    from .resonance import cfg

    horizon = now - timedelta(days=cfg().get("echo_days", 7))
    return Story.objects.filter(collection=Story.Collection.CURRENT, entered_queue_at__gte=horizon).exclude(
        state__in=["scartata", "unita"]
    )


def coverage(now) -> dict:
    """Quante storie recenti hanno una misura, e di che tipo."""
    rows = []
    for s in _in_scope(now):
        d = s.resonance_details or {}
        rows.append(
            {
                "stato": s.state,
                "misurata": bool(s.resonance_at),
                "rete": bool(d.get("rete_at")),
                "esito_rete": d.get("misura", "non registrato"),
                "risonanza": s.resonance,
            }
        )
    by_state = defaultdict(lambda: Counter())
    for r in rows:
        c = by_state[r["stato"]]
        c["storie"] += 1
        c["con_misura"] += r["misurata"]
        c["con_misura_di_rete"] += r["rete"]
        c["con_risonanza"] += r["risonanza"] > 0
    return {
        "storie_recenti": len(rows),
        "per_stato": {k: dict(v) for k, v in by_state.items()},
        "esiti_rete": dict(Counter(r["esito_rete"] for r in rows)),
        "con_risonanza": sum(r["risonanza"] > 0 for r in rows),
        "coda": queue_state(now),
    }


def queue_state(now) -> dict:
    """La coda delle misure di rete com'è a `now`: mai misurate, scadute, in regola, e il dato più vecchio."""
    from .resonance import IN_SCOPE, cfg

    t = cfg()
    after = timedelta(hours=t.get("refresh_hours", 6))
    horizon = now - timedelta(days=t.get("echo_days", 7))
    never = stale = fresh = 0
    oldest = None
    for s in Story.objects.filter(
        collection=Story.Collection.CURRENT, state__in=IN_SCOPE, entered_queue_at__gte=horizon
    ):
        last = (s.resonance_details or {}).get("rete_at")
        if not last:
            never += 1
            continue
        when = datetime.fromisoformat(last)
        oldest = min(oldest or when, when)
        if now - when >= after:
            stale += 1
        else:
            fresh += 1
    return {
        "mai_misurate": never,
        "da_rinnovare": stale,
        "in_regola": fresh,
        "in_coda": never + stale,
        "per_giro": t.get("stories_per_run", 30),
        "misura_piu_vecchia": oldest.isoformat() if oldest else None,
    }


def admissible_keys(doc, version=None) -> set[str]:
    """Le chiavi che un segnale può legittimamente avere per questo documento, ricostruite dal documento stesso:
    identità (URL, arXiv, DOI, release), progetto di una release e repository collegati.

    Con la versione misurata si usano solo i repository di quella versione; per le misure salvate prima che la
    versione fosse registrata, quelli di tutte le versioni."""
    from .resonance import identity_keys, project_key

    keys = set(identity_keys(doc))
    keys |= {project_key(k) for k in keys if project_key(k)}
    metas = [version.metadata] if version is not None else doc.versions.values_list("metadata", flat=True)
    for meta in metas:
        keys |= {f"repo:{r.lower()}" for r in (meta or {}).get("linked_repos", [])}
    return keys


def judge_signal(s) -> tuple[str, str]:
    """(giudizio, motivo). Mai autoconferma: la chiave del segnale non prova niente da sola."""
    from .resonance import link_key

    if not s.valid:
        return "invalidato", s.invalid_reason or "segnato non valido"
    allowed = admissible_keys(s.document, s.document_version)
    if s.kind == "github":
        if s.key in allowed:
            return (
                "repository del documento",
                f"{s.key} è il repository del documento o un repository collegato",
            )
        return "errata", f"{s.key} non è fra le chiavi del documento"
    found = (s.details or {}).get("url_trovato")
    if not found:
        return "non verificabile", "il segnale non conserva l'indirizzo trovato"
    fk = link_key(found)
    if fk != s.key:
        return "errata", f"l'indirizzo trovato dà {fk or 'nessuna chiave'}, il segnale dice {s.key}"
    if fk not in allowed:
        return "errata", f"{fk} non è fra le chiavi del documento ({', '.join(sorted(allowed)) or 'nessuna'})"
    return "verificata", f"l'indirizzo trovato dà {fk}, chiave del documento"


def signal_matches() -> dict:
    """Ogni misura esterna salvata, con giudizio e motivo. Una riga per misura, non solo l'ultima."""
    rows, verdicts = [], Counter()
    for s in Signal.objects.select_related("document", "document_version").order_by("measured_at", "pk"):
        verdict, why = judge_signal(s)
        v = s.document_version
        if v is None:
            version = "non registrata (misura precedente al 27/12/2026)"
        elif v.pk == s.document.current_version_id:
            version = f"n. {v.number}, ancora quella corrente"
        else:
            version = f"n. {v.number}; il documento è cambiato dopo la misura"
        verdicts[f"{s.kind}:{verdict}"] += 1
        rows.append(
            {
                "segnale": s.pk,
                "tipo": s.kind,
                "documento": s.document_id,
                "titolo": s.document.title[:90],
                "chiave": s.key[:200],
                "url_trovato": (s.details or {}).get("url_trovato", ""),
                "valore": s.value,
                "osservato_il": s.measured_at.isoformat(),
                "giudizio": verdict,
                "motivo": why,
                "versione_misurata": version,
                "url": s.url,
            }
        )
    return {"giudizi": dict(verdicts), "segnali": rows}


def echo_matches(now) -> dict:
    """Ogni eco che oggi dà punti a una storia: chiave, gruppo, ID del documento che cita, e suo stato."""
    from .resonance import _host, cfg, identity_keys, link_key, story_keys

    days = cfg().get("echo_days", 7)
    since = now - timedelta(days=days)
    by_key = defaultdict(list)
    docs = (
        Document.objects.filter(first_seen_at__gte=since, first_seen_at__lte=now, is_backfill=False)
        .exclude(triage=Document.Triage.ARCHIVE)
        .exclude(published_at__lt=since)
        .select_related("source")
    )
    for d in docs.iterator(chunk_size=500):
        own = _host(d)
        keys = set(identity_keys(d)) | {link_key(u, own) for u in d.outbound_links or []}
        for k in keys - {""}:
            by_key[k].append(d)
    rows, verdicts = [], Counter()
    for story in _in_scope(now):
        keys, own = story_keys(story)
        for k in sorted(keys):
            for d in by_key.get(k, []):
                group = d.source.origin_group or d.source.slug
                if group in own:
                    continue
                verdicts["ripresa recente"] += 1
                rows.append(
                    {
                        "storia": story.pk,
                        "chiave": k,
                        "gruppo": group,
                        "documento_citante": d.pk,
                        "pubblicato": d.published_at.isoformat() if d.published_at else None,
                        "stato_citante": d.triage,
                    }
                )
    return {"giudizi": dict(verdicts), "abbinamenti": rows}


def _shortlist(now, weight) -> list[dict]:
    from .selection import daily_shortlist

    picked = daily_shortlist(now, record=False, weight=weight)
    return [
        {
            "posto": p["rank"],
            "storia": p["story"].pk,
            "titolo": p["story"].working_title[:80],
            "valore": float(p["story"].score_total),
            "risonanza": p["story"].resonance,
            "tipo": p["kind"],
            "corsia": p.get("lane", ""),
        }
        for p in picked
    ]


def selection_effect(now) -> dict:
    with_res = _shortlist(now, settings.AINEWS.get("RESONANCE", {}).get("weight", 4))
    without = _shortlist(now, 0)
    a, b = [r["storia"] for r in with_res], [r["storia"] for r in without]
    moved = {
        r["storia"]: {"con": a.index(r["storia"]) + 1, "senza": b.index(r["storia"]) + 1}
        for r in with_res
        if r["storia"] in b and a.index(r["storia"]) != b.index(r["storia"])
    }
    return {
        "con_risonanza": with_res,
        "senza_risonanza": without,
        "entrate_per_risonanza": [x for x in a if x not in b],
        "uscite_per_risonanza": [x for x in b if x not in a],
        "spostate": moved,
    }


def risks(now) -> dict:
    """Che cosa rischiamo di perdere: rinviati migliori, esclusi dalle fonti di ricerca, candidate forti ma ignorate."""
    deferred = sorted(
        Document.objects.filter(triage="rinviato").select_related("source"),
        key=lambda d: -float((d.prescore or {}).get("total", 0)),
    )[:10]
    research_excluded = Document.objects.filter(
        triage="escluso", source__role__in=["ricerca", "ricerca_mirata"]
    ).select_related("source")
    by_source = Counter(d.source.slug for d in research_excluded)
    strong = [
        s
        for s in _in_scope(now).filter(state__in=["candidato", "in_lavorazione", "sospesa"])
        if s.novelty + s.impact >= 6
    ]
    shortlisted = {
        r["storia"] for r in _shortlist(now, settings.AINEWS.get("RESONANCE", {}).get("weight", 4))
    }
    return {
        "rinviati_migliori": [
            {"fonte": d.source.slug, "titolo": d.title[:90], "punteggio": (d.prescore or {}).get("total")}
            for d in deferred
        ],
        "esclusi_fonti_ricerca": dict(by_source),
        "candidate_forti": [
            {
                "storia": s.pk,
                "titolo": s.working_title[:80],
                "novita": s.novelty,
                "impatto": s.impact,
                "solidita": s.solidity,
                "risonanza": s.resonance,
                "in_selezione": s.pk in shortlisted,
            }
            for s in strong
        ],
    }


def inputs(now) -> dict:
    """Impronta dei dati di partenza: due misure con la stessa impronta hanno letto gli stessi ingressi."""
    import hashlib

    docs = list(Document.objects.order_by("pk").values_list("pk", flat=True))
    versions = list(DocumentVersion.objects.order_by("pk").values_list("pk", "content_hash"))
    signals = list(Signal.objects.order_by("pk").values_list("pk", "key", "measured_at"))

    def digest(rows):
        return hashlib.sha256(repr(rows).encode()).hexdigest()[:12]

    return {
        "documenti": len(docs),
        "ultimo_documento": docs[-1] if docs else None,
        "versioni": len(versions),
        "impronta_versioni": digest(versions),
        "segnali": len(signals),
        "impronta_segnali": digest(signals),
        "arrivati_dopo_l_istante": Document.objects.filter(first_seen_at__gt=now).count(),
    }


def stories(now) -> dict:
    """Risonanza, motivo e profilo di ogni storia recente: per confrontare storia per storia."""
    from .resonance import profile

    return {
        str(s.pk): {
            "stato": s.state,
            "titolo": s.working_title[:80],
            "solidita": s.solidity,
            "risonanza": s.resonance,
            "perche": s.resonance_why,
            "profilo": profile(s, now=now),
        }
        for s in _in_scope(now).order_by("pk")
    }


def _structure(now) -> dict:
    from .evaluation import shortlist_quality

    return shortlist_quality(now)


def report(now=None) -> dict:
    now = now or timezone.now()
    return {
        "misurato_il": now.isoformat(),
        "ingressi": inputs(now),
        "storie": stories(now),
        "flusso": funnel(now),
        "copertura": coverage(now),
        "segnali": signal_matches(),
        "eco": echo_matches(now),
        "selezione": selection_effect(now),
        "rischi": risks(now),
        "struttura_della_selezione": _structure(now),
        "segnali_salvati": Signal.objects.count(),
    }
