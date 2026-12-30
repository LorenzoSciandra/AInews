"""Collegamento agli originali scientifici: proposte da DOI e arXiv, con controllo umano.

Distingue tre momenti che una notizia scientifica confonde facilmente:
- **pubblicazione** dell'originale (dal registro: Crossref per i DOI, arXiv per i preprint);
- **segnalazione**, cioè quando la fonte che ce l'ha fatto scoprire ne ha parlato;
- **acquisizione**, cioè quando la nostra raccolta l'ha visto.

Regole:
- un identificativo vale solo se viene dall'indirizzo del documento, da un suo link o dall'identificativo dichiarato
  dalla fonte; un DOI citato nel testo è di solito un lavoro citato, non l'originale, e non si propone;
- si leggono solo metadati bibliografici; l'abstract non si salva (può avere diritti dell'editore, vedi
  docs/DECISIONI.md);
- la proposta non tocca solidità, livello di evidenza o pubblicazione: un DOI da solo non certifica revisione
  paritaria, replica o sostegno a una specifica affermazione;
- i registri si interrogano con l'identità del programma, senza indirizzi email, con una cache di 30 giorni.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree as ET

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.sources.http import FetchError
from apps.sources.models import Document, Source
from apps.sources.normalize import arxiv_id, find_doi

from .models import ChangeLog, OriginalLink, Story, UpdateSignal

log = logging.getLogger(__name__)

CROSSREF = "https://api.crossref.org/works/"
ARXIV_API = "https://export.arxiv.org/api/query?id_list="
ARXIV_HOSTS = {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}
DOI_HOSTS = {"doi.org", "dx.doi.org", "www.doi.org"}
CACHE = timedelta(days=30)
# Un documento che collega più di due lavori scientifici ne sta citando una bibliografia: i suoi link non
# diventano proposte (restano visibili nella scheda del documento).
MAX_LINKED = 2
ARXIV_DOI = re.compile(r"^10\.48550/arxiv\.(.+)$", re.I)
ATOM = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
NOT_A_CERTIFICATE = (
    "Un DOI o un identificativo arXiv non certifica revisione paritaria, replica o sostegno a una specifica "
    "affermazione: solidità e pubblicazione restano decisioni del curatore."
)

# Tipi Crossref → che cosa dice il registro (non che cosa vale l'evidenza).
CROSSREF_TYPES = {
    "journal-article": "articolo di rivista",
    "proceedings-article": "articolo negli atti di un convegno",
    "posted-content": "preprint o contenuto depositato",
    "book-chapter": "capitolo di libro",
    "dataset": "dataset",
    "report": "rapporto",
    "peer-review": "revisione paritaria pubblicata",
}


def _from_url(url: str) -> str:
    """Identificativo scientifico di un indirizzo, se l'indirizzo è proprio quello dell'opera."""
    parts = urlsplit(url or "")
    host = (parts.hostname or "").lower()
    if host in ARXIV_HOSTS:
        ax = arxiv_id(f"arxiv.org{parts.path}")
        return f"arxiv:{ax[0]}" if ax else ""
    if host in DOI_HOSTS or "/doi/" in parts.path:
        doi = find_doi(parts.path)
        if doi:
            m = ARXIV_DOI.match(doi)
            return f"arxiv:{m.group(1)}" if m else f"doi:{doi}"
    return ""


def identifiers_in(doc: Document) -> list[tuple[str, str]]:
    """(identificativo, provenienza) di un documento, senza i DOI citati nel testo."""
    found: list[tuple[str, str]] = []
    ids = doc.identifiers or {}
    own_arxiv = ids.get("arxiv", "")
    if ids.get("doi"):
        doi = find_doi(ids["doi"])
        if doi:
            m = ARXIV_DOI.match(doi)
            found.append(
                (f"arxiv:{m.group(1)}" if m else f"doi:{doi}", "identificativo dichiarato dalla fonte")
            )
    if own_arxiv and not doc.source.slug.startswith("arxiv"):
        found.append((f"arxiv:{own_arxiv}", "identificativo dichiarato dalla fonte"))
    key = _from_url(doc.canonical_url)
    if key:
        found.append((key, "indirizzo del documento"))
    linked = []
    for link in doc.outbound_links or []:
        key = _from_url(link if isinstance(link, str) else link.get("url", ""))
        if key and key not in linked:
            linked.append(key)
    if len(linked) <= MAX_LINKED:
        found += [(k, "link nel documento") for k in linked]
    if doc.source.slug.startswith("arxiv") and own_arxiv:
        # Il documento è già l'originale: non si propone sé stesso.
        found = [(k, p) for k, p in found if k != f"arxiv:{own_arxiv}"]
    seen, out = set(), []
    for k, p in found:
        if (k, p) not in seen:
            seen.add((k, p))
            out.append((k, p))
    return out


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 2}


def title_similarity(a: str, b: str) -> float:
    x, y = _words(a), _words(b)
    return round(len(x & y) / len(x | y), 2) if x and y else 0.0


def _date_parts(block) -> str:
    parts = ((block or {}).get("date-parts") or [[None]])[0]
    parts = [p for p in parts if p]
    return "-".join(f"{p:02d}" if i else str(p) for i, p in enumerate(parts))


def crossref_record(message: dict) -> dict:
    """Solo metadati bibliografici: l'abstract si scarta."""
    rels = message.get("relation") or {}
    return {
        "titolo": (message.get("title") or [""])[0],
        "autori": [
            " ".join(x for x in (a.get("given"), a.get("family")) if x) or a.get("name", "")
            for a in (message.get("author") or [])[:12]
        ],
        "autori_totali": len(message.get("author") or []),
        "sede": (message.get("container-title") or [""])[0],
        "editore": message.get("publisher", ""),
        "tipo": message.get("type", ""),
        "tipo_letto": CROSSREF_TYPES.get(message.get("type", ""), message.get("type", "")),
        "pubblicato_online": _date_parts(message.get("published-online")),
        "pubblicato_a_stampa": _date_parts(message.get("published-print")),
        "data_di_riferimento": _date_parts(message.get("issued")),
        "indirizzo": message.get("URL", ""),
        "rettifica_di": [u.get("DOI", "") for u in message.get("update-to") or []],
        "tipo_di_rettifica": [u.get("type", "") for u in message.get("update-to") or []],
        "rettificato_da": [u.get("DOI", "") for u in message.get("updated-by") or []],
        "tipo_rettificato_da": [u.get("type", "") for u in message.get("updated-by") or []],
        "relazioni": {
            name: [r.get("id", "") for r in items][:5]
            for name, items in rels.items()
            if name in {"has-preprint", "is-preprint-of", "is-version-of", "has-version", "is-replaced-by"}
        },
        "abstract_nel_registro": bool(message.get("abstract")),
    }


def arxiv_record_from_doc(doc: Document) -> dict:
    v = doc.current_version
    return {
        "titolo": doc.title,
        "autori": [a.strip() for a in (doc.authors or "").split(",") if a.strip()][:12],
        "sede": "arXiv",
        "tipo": "preprint",
        "tipo_letto": "preprint (non sottoposto a revisione paritaria da arXiv)",
        "pubblicato_online": doc.published_at.date().isoformat() if doc.published_at else "",
        "versione": (v.version_label if v else "") or "",
        "doi_dichiarato": (doc.identifiers or {}).get("doi", ""),
        "indirizzo": doc.canonical_url,
        "da": f"documento locale {doc.pk} (fonte {doc.source.slug})",
    }


def arxiv_record_from_atom(body: bytes) -> dict | None:
    root = ET.fromstring(body)
    entry = root.find("a:entry", ATOM)
    if entry is None or entry.find("a:title", ATOM) is None:
        return None
    ident = (entry.findtext("a:id", "", ATOM) or "").rsplit("/", 1)[-1]
    ax = arxiv_id(f"arxiv.org/abs/{ident}")
    return {
        "titolo": " ".join((entry.findtext("a:title", "", ATOM) or "").split()),
        "autori": [a.findtext("a:name", "", ATOM) for a in entry.findall("a:author", ATOM)][:12],
        "sede": "arXiv",
        "tipo": "preprint",
        "tipo_letto": "preprint (non sottoposto a revisione paritaria da arXiv)",
        "pubblicato_online": (entry.findtext("a:published", "", ATOM) or "")[:10],
        "aggiornato": (entry.findtext("a:updated", "", ATOM) or "")[:10],
        "versione": ax[1] if ax else "",
        "doi_dichiarato": entry.findtext("arxiv:doi", "", ATOM) or "",
        "sede_dichiarata": entry.findtext("arxiv:journal_ref", "", ATOM) or "",
        "indirizzo": f"https://arxiv.org/abs/{ax[0]}" if ax else "",
    }


class Registry:
    """Accesso ai registri: robots.txt per Crossref; per arXiv l'eccezione documentata della fonte arXiv."""

    def __init__(self, transport=None, resolver=None):
        from .resonance import _Net

        self.net = _Net(transport, resolver)

    @property
    def calls(self) -> int:
        return self.net.calls

    def crossref(self, doi: str) -> dict | None:
        try:
            data = self.net.get_json(CROSSREF + quote(doi, safe="/()"), interval=1.0)
        except FetchError as exc:
            if exc.status == 404:
                return None
            raise
        return crossref_record(data.get("message") or {})

    def arxiv(self, ident: str) -> dict | None:
        local = (
            Document.objects.filter(identifiers__arxiv=ident, source__slug__startswith="arxiv")
            .select_related("source", "current_version")
            .first()
        )
        if local:
            return arxiv_record_from_doc(local)
        allowed = (
            Source.objects.filter(slug__startswith="arxiv", status=Source.Status.ACTIVE)
            .exclude(robots_exception="")
            .exists()
        )
        if not allowed:
            raise FetchError("API arXiv senza eccezione documentata attiva: non interrogata", temporary=False)
        from apps.sources.http import safe_get
        from apps.sources.ingest import wait_for_host

        wait_for_host("export.arxiv.org", 3.0)  # condizioni d'uso dell'API: una richiesta ogni 3 secondi
        self.net.calls += 1
        extra = {k: v for k, v in (("transport", self.net.transport), ("resolver", self.net.resolver)) if v}
        res = safe_get(
            ARXIV_API + quote(ident),
            allowed_hosts={"export.arxiv.org"},
            max_bytes=512 * 1024,
            accept="application/atom+xml",
            **extra,
        )
        return arxiv_record_from_atom(res.body)

    def lookup(self, identifier: str) -> tuple[str, dict | None]:
        scheme, value = identifier.split(":", 1)
        if scheme == "doi":
            return "Crossref", self.crossref(value)
        return "arXiv", self.arxiv(value)


def conflicts_for(link: OriginalLink, story: Story) -> list[str]:
    """Che cosa il curatore deve controllare prima di confermare."""
    out = []
    rec = link.record or {}
    titles = [
        d.title for d in Document.objects.filter(pk__in=[f["documento"] for f in link.found_in]).only("title")
    ] + [story.working_title]
    best = max((title_similarity(rec.get("titolo", ""), t) for t in titles), default=0.0)
    if rec.get("titolo") and best < 0.35:
        out.append(
            f"Il titolo nel registro («{rec['titolo'][:90]}») somiglia poco ai titoli della storia "
            f"(somiglianza {best}): può essere un lavoro citato, non l'originale."
        )
    if rec.get("rettifica_di"):
        kinds = ", ".join(k for k in rec.get("tipo_di_rettifica", []) if k) or "aggiornamento"
        out.append(f"Questo record è una rettifica ({kinds}) di {', '.join(rec['rettifica_di'])}.")
    if rec.get("rettificato_da"):
        out.append(f"L'originale ha rettifiche registrate: {', '.join(rec['rettificato_da'])}.")
    if not link.found_in:
        out.append("Nessun documento della storia contiene più questo identificativo (versione corrente).")
    others = story.original_links.exclude(pk=link.pk).exclude(
        status__in=["respinta", "non_trovata", "errore"]
    )
    for other in others:
        t = (other.record or {}).get("titolo", "")
        if t and rec.get("titolo") and title_similarity(t, rec["titolo"]) < 0.35:
            out.append(
                f"La storia ha anche {other.identifier} con un titolo diverso: originali in conflitto."
            )
    declared = rec.get("doi_dichiarato", "")
    if declared and not story.original_links.filter(identifier=f"doi:{declared.lower()}").exists():
        out.append(f"arXiv dichiara una versione pubblicata (DOI {declared}): proponila e confrontale.")
    return out


def timeline(link: OriginalLink) -> dict:
    """Pubblicazione, segnalazione e acquisizione, separate."""
    rec = link.record or {}
    docs = Document.objects.filter(pk__in=[f["documento"] for f in link.found_in]).select_related("source")
    return {
        "pubblicazione": rec.get("pubblicato_online") or rec.get("data_di_riferimento") or "",
        "pubblicazione_a_stampa": rec.get("pubblicato_a_stampa", ""),
        "segnalazioni": [
            {"documento": d.pk, "fonte": d.source.name, "quando": d.published_at, "rilevato": d.first_seen_at}
            for d in docs
        ],
    }


def propose(story: Story) -> list[OriginalLink]:
    """Crea o aggiorna le proposte per gli identificativi trovati nei documenti della storia. Idempotente."""
    found: dict[str, list[dict]] = {}
    # Un documento di contesto non propone originali, tranne il fondatore della storia: per una segnalazione
    # (Hacker News, newsletter) è proprio il rimando all'originale.
    founder = story.story_documents.order_by("added_at", "pk").values_list("pk", flat=True).first()
    links_qs = story.story_documents.exclude(Q(role="contesto") & ~Q(pk=founder))
    for sd in links_qs.select_related("document__source"):
        for key, prov in identifiers_in(sd.document):
            rows = found.setdefault(key, [])
            if not any(r["documento"] == sd.document_id and r["provenienza"] == prov for r in rows):
                rows.append({"documento": sd.document_id, "provenienza": prov, "ruolo": sd.role})
    links = []
    for key, rows in found.items():
        link, _ = OriginalLink.objects.get_or_create(story=story, identifier=key, defaults={"found_in": rows})
        if link.found_in != rows:
            link.found_in = rows
            link.save(update_fields=["found_in"])
        links.append(link)
    gone_note = "Nessun documento della storia contiene più questo identificativo (versione corrente)."
    for link in story.original_links.exclude(identifier__in=list(found)):
        if not link.found_in:
            continue
        link.found_in = []
        if gone_note not in link.conflicts:
            link.conflicts = [*link.conflicts, gone_note]
        link.save(update_fields=["found_in", "conflicts"])
        if link.status == OriginalLink.Status.CONFIRMED:
            UpdateSignal.objects.create(
                story=story,
                kind="citazione_scomparsa",
                detail=f"{link.identifier}: la fonte non lo cita più. La conferma del curatore resta; da ricontrollare.",
            )
    return links


def refresh(story: Story, *, registry: Registry | None = None, network: bool = True, now=None) -> dict:
    """Propone e legge i registri. Non tocca le decisioni del curatore; un errore non cancella i dati letti."""
    now = now or timezone.now()
    registry = registry or Registry()
    summary = {"proposte": 0, "lette": 0, "non_trovate": 0, "errori": 0}
    for link in propose(story):
        if link.decided_by_id or link.status in (OriginalLink.Status.CONFIRMED, OriginalLink.Status.REJECTED):
            continue
        summary["proposte"] += 1
        fresh = link.fetched_at and now - link.fetched_at < CACHE and link.status != OriginalLink.Status.ERROR
        if network and not fresh:
            try:
                registry_name, rec = registry.lookup(link.identifier)
            except (FetchError, ValueError, ET.ParseError) as exc:
                summary["errori"] += 1
                link.note = f"Registro non raggiungibile ({str(exc)[:200]}): da ritentare"
                if link.status == OriginalLink.Status.PROPOSED and not link.record:
                    link.status = OriginalLink.Status.ERROR
                link.save(update_fields=["note", "status"])
                continue
            link.registry, link.fetched_at = registry_name, now
            if rec is None:
                summary["non_trovate"] += 1
                if link.status in (OriginalLink.Status.PROPOSED, OriginalLink.Status.ERROR):
                    link.status = OriginalLink.Status.NOT_FOUND
                link.note = f"{registry_name} non conosce {link.identifier}"
            else:
                summary["lette"] += 1
                link.record = rec
                if link.status in (OriginalLink.Status.ERROR, OriginalLink.Status.NOT_FOUND):
                    link.status = OriginalLink.Status.PROPOSED
                link.note = ""
            link.save()
        link.conflicts = conflicts_for(link, story)
        link.save(update_fields=["conflicts"])
    summary["richieste"] = registry.calls
    return summary


@transaction.atomic
def decide(link: OriginalLink, user, confirm: bool, note: str = "") -> OriginalLink:
    link = OriginalLink.objects.select_for_update().get(pk=link.pk)
    if confirm and (not link.record or not link.fetched_at):
        raise ValueError("Per confermare l’originale serve un riscontro dal registro.")
    if link.status not in (
        OriginalLink.Status.PROPOSED,
        OriginalLink.Status.CONFIRMED,
        OriginalLink.Status.REJECTED,
    ):
        raise ValueError("Si decide solo su una proposta letta nel registro.")
    link.status = OriginalLink.Status.CONFIRMED if confirm else OriginalLink.Status.REJECTED
    link.decided_by, link.decided_at, link.note = user, timezone.now(), note[:300]
    link.save()
    ChangeLog.objects.create(
        story=link.story,
        actor=user,
        action="originale_confermato" if confirm else "originale_respinto",
        reason=note[:300],
        details={"identificativo": link.identifier, "titolo": (link.record or {}).get("titolo", "")[:200]},
    )
    return link


FOLLOW_EVERY = timedelta(days=7)
UPDATE_TYPES = {
    "retraction": "revoca",
    "withdrawal": "ritiro",
    "removal": "rimozione",
    "expression_of_concern": "espressione di preoccupazione",
    "correction": "correzione",
    "erratum": "errata corrige",
    "corrigendum": "corrigendum",
    "addendum": "addendum",
}


def follow_confirmed(*, registry: Registry | None = None, now=None) -> dict:
    """Ricontrolla ogni settimana i DOI confermati: segnala rettifiche e revoche nuove alla redazione.

    Aggiorna i metadati letti, mai la decisione né la nota del curatore. Una novità diventa un segnale di
    aggiornamento sulla storia, da valutare come gli altri; un errore di rete non cambia nulla.
    """
    now = now or timezone.now()
    registry = registry or Registry()
    summary = {"controllati": 0, "rettifiche_nuove": 0, "errori": 0}
    due = OriginalLink.objects.filter(status=OriginalLink.Status.CONFIRMED, identifier__startswith="doi:")
    for link in due.select_related("story"):
        checked = (link.record or {}).get("ricontrollato_il") or (
            link.fetched_at and link.fetched_at.isoformat()
        )
        if checked and now - datetime.fromisoformat(checked) < FOLLOW_EVERY:
            continue
        try:
            _, rec = registry.lookup(link.identifier)
        except (FetchError, ValueError) as exc:
            summary["errori"] += 1
            log.info("ricontrollo di %s non riuscito: %s", link.identifier, exc)
            continue
        summary["controllati"] += 1
        old = link.record or {}
        if rec is None:
            rec = {**old, "non_trovato_al_ricontrollo": now.isoformat()}
        known = set(old.get("rettificato_da", []))
        new = [
            (doi, kind)
            for doi, kind in zip(
                rec.get("rettificato_da", []), rec.get("tipo_rettificato_da", []), strict=False
            )
            if doi not in known
        ]
        link.record = {**rec, "ricontrollato_il": now.isoformat()}
        if new:
            summary["rettifiche_nuove"] += len(new)
            words = ", ".join(f"{UPDATE_TYPES.get(k, k or 'aggiornamento')} ({d})" for d, k in new)
            serious = any(
                k in {"retraction", "withdrawal", "removal", "expression_of_concern"} for _, k in new
            )
            text = f"{link.identifier}: il registro indica {words}."
            if serious:
                from .automation import hold_if_automatic

                hold_if_automatic(
                    link.story, "Il registro segnala una revoca o un avviso grave sull’originale."
                )
                text += " È una revoca o un avviso grave: rivedere subito le affermazioni che ne dipendono."
            link.conflicts = [*link.conflicts, text]
            UpdateSignal.objects.create(story=link.story, kind="rettifica_originale", detail=text)
        link.save(update_fields=["record", "conflicts"])
    summary["richieste"] = registry.calls
    return summary
