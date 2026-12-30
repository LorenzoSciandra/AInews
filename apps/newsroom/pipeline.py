"""Dal documento alla storia: raggruppare, selezionare, preparare (sezione 5).

Tutto è deterministico e spiegabile: nessun modello linguistico è necessario.
Il contenuto remoto è solo dato: non viene mai interpretato come istruzione.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from urllib.parse import urlsplit

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.sources.models import Document, DocumentVersion, Source
from apps.sources.normalize import title_tokens
from apps.sources.seed import DISCOVERY, PEER_REVIEWED

from .models import (
    ChangeLog,
    Claim,
    ClusterSuggestion,
    Evidence,
    Revision,
    Story,
    StoryDocument,
    StoryKey,
    Topic,
    UpdateSignal,
)
from .scoring import band_for, compute_total

# Termini che rendono pertinente un elemento di una fonte generalista (AgID, Istat, giornali).
AI_TERMS = [
    "intelligenza artificiale",
    "artificial intelligence",
    " ia ",
    "(ia)",
    "machine learning",
    "apprendimento automatico",
    "modelli linguistici",
    "language model",
    "llm",
    "chatbot",
    "algoritm",
    "agenti ai",
    "ai agent",
    "deep learning",
    "reti neurali",
    "neural network",
    "ai act",
    "generativa",
    "generative",
    "automazione",
    "automation",
    "gpt",
    "gemini",
    "claude",
    "lean 4",
    "theorem prov",
]
# «ai» è una preposizione italiana: la sigla inglese vale solo per fonti in altre lingue.
AI_TERMS_NON_IT = [" ai ", "(ai)", " ai-", " ai,", " ai."]

HIGH_IMPACT_TERMS = [
    "introducing",
    "launch",
    "lancia",
    "presenta",
    "release",
    "open weights",
    "pesi aperti",
    "state-of-the-art",
    "state of the art",
    "regolamento",
    "ai act",
    "legge",
    "decreto",
    "guidelines",
    "linee guida",
    "benchmark",
    "frontier",
    "agi",
    "superintelligence",
    "breakthrough",
    "occupazione",
    "employment",
    "jobs",
    "lavoro",
    "investment",
    "investimento",
    "miliardi",
    "billion",
]


@dataclass
class Outcome:
    created_story: bool = False
    attached: bool = False
    excluded: bool = False
    signal: bool = False


def _contains_any(text: str, terms: list[str]) -> list[str]:
    padded = f" {text.lower()} "
    return [t for t in terms if t in padded]


def match_topics(text: str, topics: list[Topic]) -> list[Topic]:
    padded = f" {text.lower()} "
    found = []
    for topic in topics:
        for kw in topic.keyword_list():
            if re.search(rf"(?<![\w]){re.escape(kw)}", padded):
                found.append(topic)
                break
    return found


DISCOVERY_AI_TERMS = [
    "anthropic",
    "openai",
    "deepmind",
    "aligned ai",
    "inference engine",
    "transformer model",
    "reinforcement learning",
    "machine intelligence",
    " agi ",
    "deepseek",
    "neural net",
    "backpropagation",
    "formal proof",
    "mistral ai",
]


def ai_terms(source: Source) -> list[str]:
    """I termini che dicono «qui si parla di IA» per una fonte generalista: gli stessi per pertinenza e centralità."""
    terms = AI_TERMS if source.language == "it" else AI_TERMS + AI_TERMS_NON_IT
    return terms + DISCOVERY_AI_TERMS if source.slug in DISCOVERY else terms


def is_relevant(source: Source, text: str) -> tuple[bool, str]:
    keywords = source.keyword_list()
    if keywords:
        hits = _contains_any(text, keywords)
        if not hits:
            return False, "Nessuna parola chiave di pertinenza della fonte"
        return True, f"Pertinente: contiene «{hits[0].strip()}»"
    if source.slug in DISCOVERY or source.role in {Source.Role.INSTITUTION, Source.Role.PRESS}:
        terms = ai_terms(source)
        hits = _contains_any(text, terms)
        if not hits:
            return False, "Fonte generalista: nessun riferimento all'intelligenza artificiale"
        return True, f"Pertinente: contiene «{hits[0].strip()}»"
    return True, "Fonte specializzata"


CENTRALITY_LABELS = {
    "centrale": "L'IA è il tema",
    "applicazione": "L'IA è applicata a un altro tema",
    "menzione": "L'IA è una menzione accessoria",
}


def ai_centrality(source: Source, title: str, summary: str) -> tuple[str, str]:
    """Quanto l'IA è al centro del documento: tema, applicazione concreta o menzione accessoria.

    Si valuta solo per le fonti generaliste (istituzioni, giornali, segnalazioni): per laboratori, archivi di
    ricerca, riviste e repository l'IA è il tema per definizione. È rilevanza dell'evento per il lettore, non
    affidabilità della fonte: la solidità non cambia.
    """
    generalist = source.slug in DISCOVERY or source.role in {Source.Role.INSTITUTION, Source.Role.PRESS}
    if not generalist or source.keyword_list():
        return "centrale", "fonte dedicata all'IA o con parole chiave proprie"
    terms = ai_terms(source)
    if _contains_any(title, terms):
        return "centrale", "l'IA è nel titolo"
    body = f" {summary.lower()} "
    positions = [m.start() for t in terms for m in re.finditer(re.escape(t), body)]
    if not positions:
        return "menzione", "nessun riferimento all'IA nell'estratto"
    distinct = len(_contains_any(summary, terms))
    early = min(positions) <= max(len(body) * 0.4, 200)
    if len(positions) >= 3 or (len(positions) >= 2 and early) or (distinct >= 2 and early):
        return "applicazione", f"{len(positions)} riferimenti all'IA, il primo all'inizio del testo"
    return "menzione", f"{len(positions)} riferimento all'IA, a metà o in fondo al testo, assente dal titolo"


def prescore(doc: Document, version: DocumentVersion, source: Source, topics: list[Topic]) -> dict:
    """Punteggio preliminare con giustificazioni. La redazione lo rivede prima di pubblicare."""
    text = f"{version.title} {version.summary}"
    meta = version.metadata or {}
    is_release = doc.kind == "release"
    prerelease = bool(meta.get("prerelease")) or bool(
        re.search(r"-(rc|alpha|beta|pre)\d*", version.version_label or "", re.I)
    )

    if doc.kind == "atti":
        n, n_why = 2, "Atti di conferenza: molti lavori circolavano già come preprint"
    elif meta.get("arxiv_announce_type", "").startswith("replace"):
        n, n_why = 2, "Nuova versione di un lavoro già annunciato"
    elif is_release and prerelease:
        n, n_why = 1, "Versione di prova (release candidate o prerelease)"
    else:
        n, n_why = 3, "Primo documento su questo evento"

    role = source.role
    if source.slug in DISCOVERY:
        s, s_why = 1, "Segnalazione da verificare sul documento originale"
    elif doc.kind == "articolo":
        s, s_why = 3, "Pubblicato dopo revisione paritaria: valutato da revisori, non ancora replicato"
    elif doc.kind == "atti":
        s, s_why = (
            2,
            "Uscita di un volume di atti: attesta la pubblicazione, non la valutazione di un singolo lavoro "
            "(la revisione segue le regole di ciascuna conferenza)",
        )
    elif is_release and not prerelease:
        s, s_why = 4, "Release stabile verificabile nel repository ufficiale"
    elif is_release:
        s, s_why = 3, "Prerelease verificabile nel repository ufficiale"
    elif role == Source.Role.INSTITUTION:
        s, s_why = 3, "Comunicato di un'istituzione pubblica: attesta l'atto o il dato"
    elif doc.kind == "paper":
        s, s_why = 2, "Preprint: metodo leggibile ma non ancora revisionato"
    elif role == Source.Role.PRODUCER:
        s, s_why = 2, "Dichiarazione del produttore: manca una misura indipendente"
    elif role == Source.Role.PRESS and meta.get("cited_dois"):
        s, s_why = 2, "Articolo che cita uno studio identificabile: risalire all'originale"
    else:
        s, s_why = 1, "Fonte secondaria: risalire al documento originale prima di pubblicare"

    impact_hits = _contains_any(text, HIGH_IMPACT_TERMS)
    centrality, centrality_why = ai_centrality(source, version.title, version.summary)
    if is_release:
        major = re.fullmatch(r"v?\d+\.\d+\.0", version.version_label or "")
        i, i_why = (
            (2, "Versione minore con novità per chi usa lo strumento")
            if major
            else (1, "Correzione o versione intermedia")
        )
    elif centrality == "menzione":
        i, i_why = 1, f"{CENTRALITY_LABELS[centrality]} ({centrality_why}): impatto non attribuito all'IA"
    else:
        i = 1 + (1 if impact_hits else 0) + (1 if len(topics) >= 2 else 0)
        reasons = []
        if impact_hits:
            reasons.append(f"segnali di impatto («{impact_hits[0].strip()}»)")
        if len(topics) >= 2:
            reasons.append(f"tocca {len(topics)} temi seguiti")
        i_why = "Impatto da valutare" + (
            ": " + ", ".join(reasons) if reasons else ": nessun segnale specifico"
        )
        if centrality == "applicazione":
            i_why += f" · {CENTRALITY_LABELS[centrality]}"
    i = min(i, 4)

    if is_release:
        u, u_why = 3, "Si può installare e provare subito"
    elif meta.get("linked_repos"):
        u, u_why = 3, "Collega un repository di codice"
    elif doc.kind in {"paper", "articolo", "atti"}:
        u, u_why = 2, "Metodo consultabile nell'articolo, ad accesso aperto"
    elif role == Source.Role.INSTITUTION:
        u, u_why = 2, "Atto o dato consultabile alla fonte"
    else:
        u, u_why = 1, "Utilità pratica da chiarire"

    total = compute_total(n, s, i, u)
    return {
        "novelty": n,
        "novelty_why": n_why,
        "solidity": s,
        "solidity_why": s_why,
        "impact": i,
        "impact_why": i_why,
        "utility": u,
        "utility_why": u_why,
        "total": float(total),
        "band": band_for(total, s),
        "centrality": centrality,
        "centrality_why": centrality_why,
    }


def keys_for(doc: Document, version: DocumentVersion) -> list[str]:
    ids = doc.identifiers or {}
    keys = []
    if ids.get("arxiv"):
        keys.append(f"arxiv:{ids['arxiv']}")
    if ids.get("doi"):
        keys.append(f"doi:{ids['doi']}")
    if ids.get("repo") and ids.get("tag"):
        keys.append(f"release:{ids['repo']}@{ids['tag'].lower()}")
    if doc.canonical_url:
        keys.append(f"url:{doc.canonical_url}")
    if len(version.summary) >= 200:
        keys.append(f"testo:{version.loose_hash}")
    return keys


def _unique_slug(title: str) -> str:
    base = slugify(title)[:80].strip("-") or "storia"
    return f"{base}-{uuid.uuid4().hex[:6]}"


PEER = {"articolo", "atti"}


def _format_for(doc: Document, source: Source) -> str:
    if doc.kind in PEER:
        return "paper"
    if doc.kind in {"paper", "release"}:
        return doc.kind
    if source.default_format:
        return source.default_format
    return {"giornalistica": "analisi", "istituzione": "norma", "produttore": "annuncio"}.get(
        source.role, "annuncio"
    )


def _evidence_status_for(doc: Document, source: Source) -> str:
    if doc.kind == "release":
        return "verificabile"
    if doc.kind == "paper":
        return "preprint"
    if doc.kind == "atti":
        return "atti"  # il volume, non il singolo lavoro
    if doc.kind in PEER:
        return "revisione_paritaria"
    if source.role == Source.Role.INSTITUTION:
        return "atto_ufficiale"
    return "dichiarazione"


def _initial_claim_text(doc: Document, version: DocumentVersion, source: Source) -> tuple[str, str]:
    if doc.kind == "release":
        repo = doc.identifiers.get("repo", "")
        return f"Il repository ufficiale {repo} ha pubblicato la versione {version.version_label}.", "fatto"
    if doc.kind == "paper":
        return (
            f"È stato pubblicato su arXiv il lavoro «{version.title}» (versione {version.version_label or 'non indicata'}).",
            "fatto",
        )
    if doc.kind == "articolo":
        return f"«{version.title}» è stato pubblicato su {source.name} dopo revisione paritaria.", "fatto"
    if doc.kind == "atti":
        return f"{source.publisher} ha pubblicato il volume di atti «{version.title}».", "fatto"
    return f"{source.publisher} ha pubblicato «{version.title}».", "dichiarazione"


def create_candidate_story(
    doc: Document, version: DocumentVersion, source: Source, topics: list[Topic], score: dict
) -> Story:
    from .interest import reader_interest

    interest, interest_why = reader_interest(doc.kind, version.title, version.summary, source.role)
    story = Story.objects.create(
        slug=_unique_slug(version.title),
        interest=interest,
        interest_why=interest_why[:300],
        working_title=version.title[:600],
        format=_format_for(doc, source),
        evidence_status=_evidence_status_for(doc, source),
        origin_group=source.origin_group,
        geo="it" if source.language == "it" else "globale",
        event_date=(doc.published_at or doc.first_seen_at).date()
        if (doc.published_at or doc.first_seen_at)
        else None,
        novelty=score["novelty"],
        solidity=score["solidity"],
        impact=score["impact"],
        utility=score["utility"],
        novelty_why=score["novelty_why"][:400],
        solidity_why=score["solidity_why"][:400],
        impact_why=score["impact_why"][:400],
        utility_why=score["utility_why"][:400],
        has_code=bool((version.metadata or {}).get("linked_repos")) or doc.kind == "release",
        queue_reason="Nuovo candidato dalla raccolta automatica",
        is_backfill=doc.is_backfill,
        state=Story.State.SUSPENDED if score["band"] == "verifica" else Story.State.CANDIDATE,
        suspend_reason=(
            "Solidità inferiore a 2: verificare la fonte originale" if score["band"] == "verifica" else ""
        ),
    )
    story.topics.set(topics)
    discovery = source.slug in DISCOVERY
    StoryDocument.objects.create(story=story, document=doc, role="contesto" if discovery else "originale")
    rev = Revision.objects.create(
        story=story,
        number=1,
        title=version.title[:300],
        kind=Revision.Kind.INITIAL,
        event_date=story.event_date,
        generated_by="scheda automatica",
        score_snapshot=score,
        importance="evidenza" if score["band"] == "evidenza" else "tematico",
        announce=not doc.is_backfill,
    )
    text, kind = _initial_claim_text(doc, version, source)
    claim = Claim.objects.create(revision=rev, order=0, text=text, kind=kind, subject=source.publisher)
    Evidence.objects.create(
        claim=claim,
        document_version=version,
        locator="metadati del feed: titolo e data",
        role="contesto" if discovery else "primaria",
    )
    ChangeLog.objects.create(
        action="candidato_creato", story=story, revision=rev, details={"document": doc.pk, "score": score}
    )
    return story


def _attach(
    story: Story, doc: Document, role: str, derives_from: Document | None = None, note: str = ""
) -> None:
    StoryDocument.objects.get_or_create(
        document=doc,
        defaults={"story": story, "role": role, "derives_from": derives_from, "note": note[:300]},
    )
    doc.triage = Document.Triage.CANDIDATE
    doc.triage_reason = note[:500] or f"Collegato alla storia {story.slug}"
    doc.save(update_fields=["triage", "triage_reason"])


def _record_keys(story: Story, keys: list[str]) -> None:
    for key in keys:
        try:
            with transaction.atomic():
                StoryKey.objects.get_or_create(key=key, defaults={"story": story})
        except IntegrityError:
            pass


def find_origin(doc: Document) -> tuple[Story | None, Document | None, str]:
    """Riconosce la stessa origine: il documento cita (o è citato da) un documento già noto."""
    if doc.outbound_links:
        target = (
            Document.objects.filter(canonical_url__in=doc.outbound_links, story_link__isnull=False)
            .exclude(pk=doc.pk)
            .select_related("story_link__story")
            .first()
        )
        if target:
            return target.story_link.story, target, "ripresa"
    if doc.canonical_url:
        citing = (
            Document.objects.filter(outbound_links__contains=[doc.canonical_url], story_link__isnull=False)
            .exclude(pk=doc.pk)
            .select_related("story_link__story")
            .first()
        )
        if citing:
            return citing.story_link.story, citing, "originale_trovato"
    # Riprese che citano lo stesso documento esterno (es. lo stesso comunicato non ancora raccolto).
    for sibling, link in shared_citations(doc):
        if is_strong_shared_citation(doc, sibling, link):
            return sibling.story_link.story, sibling, "stessa_citazione"
    return None, None, ""


def shared_citations(doc: Document, days: int = 30) -> list[tuple[Document, str]]:
    """Documenti recenti, già in una storia viva, che citano uno stesso link specifico."""
    since = timezone.now() - timezone.timedelta(days=days)
    out, seen = [], set()
    for link in citation_links(doc)[:10]:
        siblings = (
            Document.objects.filter(
                outbound_links__contains=[link], story_link__isnull=False, first_seen_at__gte=since
            )
            .exclude(pk=doc.pk)
            .exclude(story_link__story__state__in=["scartata", "unita"])
            .select_related("story_link__story")[:5]
        )
        for sib in siblings:
            if sib.pk not in seen:
                seen.add(sib.pk)
                out.append((sib, link))
    return out


def _primary_prefixes() -> list[str]:
    """Indirizzi delle pagine di annuncio delle fonti del registro (laboratori, istituzioni, archivi)."""
    prefixes = []
    for home in Source.objects.exclude(homepage="").values_list("homepage", flat=True):
        parts = urlsplit(home)
        host = (parts.hostname or "").lower()
        if host and host not in {"github.com", "www.github.com"}:
            prefixes.append(host + (parts.path or "/"))
    return prefixes


def is_strong_shared_citation(doc: Document, sibling: Document, link: str) -> bool:
    """Un link comune indica lo stesso evento solo con un'identità forte.

    - il link è l'annuncio originale di una fonte del registro (es. il comunicato di un laboratorio), oppure
    - i titoli descrivono lo stesso evento (almeno due parole significative in comune e somiglianza ≥ 0,34).
    Un dataset, un repository o una pagina generica citati da due notizie diverse non bastano.
    """
    parts = urlsplit(link)
    target = (parts.hostname or "").lower() + (parts.path or "/")
    if any(target.startswith(p) and len(target) > len(p) for p in _primary_prefixes()):
        return True
    a, b = title_tokens(doc.title), title_tokens(sibling.title)
    common = a & b
    return len(common) >= 2 and len(common) / max(1, len(a | b)) >= 0.34


def related_by_citation(doc: Document) -> list[tuple[Story, str]]:
    """Relazioni deboli da proporre alla redazione (stesso documento citato, eventi forse diversi)."""
    out = []
    for sibling, link in shared_citations(doc):
        if not is_strong_shared_citation(doc, sibling, link):
            out.append((sibling.story_link.story, link))
    return out


GENERIC_LINK_HOSTS = {
    "twitter.com",
    "x.com",
    "facebook.com",
    "www.facebook.com",
    "linkedin.com",
    "www.linkedin.com",
    "t.co",
    "creativecommons.org",
    "youtube.com",
    "www.youtube.com",
    "instagram.com",
    "www.instagram.com",
    "bsky.app",
    "mastodon.social",
    "threads.net",
    "www.threads.net",
    "reddit.com",
    "www.reddit.com",
    "wa.me",
    "t.me",
}


def citation_links(doc: Document) -> list[str]:
    """Link specifici verso altri siti: candidati a essere la fonte comune di più riprese."""
    own = (urlsplit(doc.canonical_url).hostname or "").lower()
    source_host = (urlsplit(doc.source.url or doc.source.homepage or "").hostname or "").lower()
    out = []
    for link in doc.outbound_links or []:
        parts = urlsplit(link)
        host = (parts.hostname or "").lower()
        if not host or host in {own, source_host} or host in GENERIC_LINK_HOSTS:
            continue
        if len([p for p in parts.path.split("/") if p]) < 2:
            continue  # home page e pagine di sezione o di organizzazione non identificano una notizia
        out.append(link)
    return out


def suggest_clusters(story: Story, title: str) -> None:
    tokens = title_tokens(title)
    if len(tokens) < 3:
        return
    since = timezone.now() - timezone.timedelta(days=14)
    recent = (
        Story.objects.filter(created_at__gte=since)
        .exclude(pk=story.pk)
        .exclude(state__in=[Story.State.DISCARDED, Story.State.MERGED])
        .only("id", "working_title")[:500]
    )
    for other in recent:
        other_tokens = title_tokens(other.working_title)
        common = tokens & other_tokens
        if len(common) < 3:
            continue
        similarity = len(common) / len(tokens | other_tokens)
        if similarity >= 0.5:
            ClusterSuggestion.objects.get_or_create(
                story=story,
                other=other,
                defaults={
                    "similarity": round(similarity, 2),
                    "reason": "Titoli simili: " + ", ".join(sorted(common)[:6]),
                },
            )


def handle_new_version(doc: Document, version: DocumentVersion, previous: DocumentVersion | None) -> Outcome:
    """Un documento già collegato a una storia è cambiato."""
    story = doc.story_link.story
    if (
        story.published_revision_id
        and doc.story_link.role == "originale"
        and re.match(r"^\s*\[?(retracted|withdrawn|ritirato|revocato)\b", version.title, re.I)
    ):
        from .automation import hold_if_automatic

        hold_if_automatic(story, "La fonte indica un ritiro nel titolo. Verifica prima di ripubblicare.")
        story.refresh_from_db()
    old_repos = set((previous.metadata or {}).get("linked_repos", [])) if previous else set()
    new_repos = set((version.metadata or {}).get("linked_repos", []))
    code_added = sorted(new_repos - old_repos)
    same_text = previous is not None and previous.loose_hash == version.loose_hash
    if same_text and not code_added:
        UpdateSignal.objects.get_or_create(
            story=story,
            document_version=version,
            kind="modifica_minore",
            defaults={
                "detail": "Solo modifiche tipografiche o di spaziatura",
                "resolved_at": timezone.now(),
                "resolution": "registrata come minore",
            },
        )
        return Outcome(signal=True)
    if same_text:
        detail = "Testo invariato, ma compare un link al codice: " + ", ".join(code_added)
    else:
        label = version.version_label or f"versione {version.number}"
        detail = f"Nuova versione rilevata: {label} (prima: {previous.version_label or previous.number if previous else '—'})"
        UpdateSignal.objects.get_or_create(
            story=story, document_version=version, kind="nuova_versione", defaults={"detail": detail}
        )
    if code_added:
        UpdateSignal.objects.get_or_create(
            story=story,
            document_version=version,
            kind="link_codice",
            defaults={"detail": "Compare un link al codice: " + ", ".join(code_added)},
        )
    if same_text and code_added and story.published_revision_id:
        from .assistant import auto_publish_code_link

        if auto_publish_code_link(story, code_added, version):
            return Outcome(signal=True)
    if story.published_revision_id:
        story.needs_attention = True
        story.entered_queue_at = timezone.now()
        story.queue_reason = detail[:300]
        story.save(update_fields=["needs_attention", "entered_queue_at", "queue_reason", "updated_at"])
    return Outcome(signal=True)


def route_document(
    doc: Document, version: DocumentVersion, source: Source, topics_all: list[Topic]
) -> tuple[str, dict | None]:
    """Decide dove va un documento nuovo. Restituisce (azione, punteggio) senza creare la storia."""
    keys = keys_for(doc, version)
    existing = StoryKey.objects.filter(key__in=keys).select_related("story").first()
    if existing:
        return "attach_key", {"story": existing.story, "keys": keys}
    story, other, how = find_origin(doc)
    if story:
        return "attach_origin", {"story": story, "other": other, "how": how, "keys": keys}
    text = f"{version.title} {version.summary}"
    relevant, why = is_relevant(source, text)
    if not relevant:
        return "exclude", {"reason": why}
    topics = match_topics(text, topics_all)
    if not topics:
        topics = list(source.default_topics.all())
    if (
        source.kind == Source.Kind.FEED
        and source.role == Source.Role.RESEARCH
        # Le riviste e gli atti di machine learning sono pertinenti per definizione: un filtro a parole chiave
        # scarterebbe proprio i lavori che introducono una terminologia nuova (25 su 25 nel campione JMLR).
        and doc.kind != "atti"
        and source.slug not in PEER_REVIEWED
        and not match_topics(text, topics_all)
    ):
        return "exclude", {"reason": "Fuori dai temi monitorati (nessuna parola chiave dei temi)"}
    score = prescore(doc, version, source, topics)
    return "candidate", {
        "score": score,
        "topics": topics,
        "keys": keys,
        "why": why,
        "related": related_by_citation(doc),
    }


def apply_route(doc: Document, version: DocumentVersion, source: Source, action: str, data: dict) -> Outcome:
    if action == "exclude":
        doc.triage = Document.Triage.EXCLUDED
        doc.triage_reason = data["reason"]
        doc.save(update_fields=["triage", "triage_reason"])
        return Outcome(excluded=True)
    if action == "attach_key":
        story = data["story"]
        _attach(story, doc, "copertura", note="Stesso identificativo di un documento già raccolto")
        _record_keys(story, data["keys"])
        if story.published_revision_id:
            UpdateSignal.objects.get_or_create(
                story=story,
                document_version=version,
                kind="nuovo_documento",
                defaults={"detail": f"Nuova copertura da {source.name}: provenienza registrata"},
            )
        return Outcome(attached=True)
    if action == "attach_origin":
        story, other, how = data["story"], data["other"], data["how"]
        if how == "ripresa":
            _attach(story, doc, "ripresa", derives_from=other, note=f"Riprende {other.canonical_url}")
        elif how == "stessa_citazione":
            _attach(story, doc, "ripresa", note="Cita lo stesso documento di un articolo già raccolto")
        else:
            # È arrivato l'originale citato da articoli già raccolti: diventa l'origine.
            _attach(story, doc, "originale", note="Documento originale citato dalle riprese")
            StoryDocument.objects.filter(
                story=story, document__outbound_links__contains=[doc.canonical_url]
            ).exclude(document=doc).update(role="ripresa", derives_from=doc)
        _record_keys(story, data["keys"])
        return Outcome(attached=True)
    if action == "candidate":
        try:
            with transaction.atomic():
                story = create_candidate_story(doc, version, source, data["topics"], data["score"])
                for key in data["keys"]:
                    StoryKey.objects.create(key=key, story=story)
        except IntegrityError:
            # Un altro worker ha appena creato la storia con la stessa chiave: ci colleghiamo a quella.
            existing = StoryKey.objects.filter(key__in=data["keys"]).select_related("story").first()
            if existing is None:
                raise
            return apply_route(
                doc, version, source, "attach_key", {"story": existing.story, "keys": data["keys"]}
            )
        doc.triage = Document.Triage.CANDIDATE
        doc.triage_reason = data.get("why", "")
        doc.prescore = data["score"]
        doc.save(update_fields=["triage", "triage_reason", "prescore"])
        suggest_clusters(story, version.title)
        for other, link in data.get("related", []):
            ClusterSuggestion.objects.get_or_create(
                story=story,
                other=other,
                defaults={"similarity": 0.0, "reason": f"Citano lo stesso documento esterno: {link[:200]}"},
            )
        return Outcome(created_story=True)
    raise ValueError(action)
