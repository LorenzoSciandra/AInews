"""Risonanza: quanto una storia circola, viene ripresa e discussa. Un segnale per scegliere, non una prova.

Due famiglie di segnali, entrambe spiegate al curatore:

- **Eco interna** (gratuita, senza rete): quante fonti *indipendenti* del nostro registro rimandano allo stesso
  documento (stesso URL, stesso arXiv, stesso repository, stesso DOI) negli ultimi giorni. Le newsletter come
  AINews o The Batch e gli aggregatori come Hacker News puntano agli originali: se tre gruppi diversi linkano lo
  stesso paper, è un segnale che una sola fonte non dà.
- **Segnali esterni** da API pubbliche documentate e consentite da robots.txt: punti e commenti su Hacker News
  (ricerca ufficiale Algolia), voti su Hugging Face Daily Papers per i paper arXiv, crescita delle stelle su
  GitHub. Le visualizzazioni non sono pubbliche per quasi nessuna piattaforma: non le stimiamo.

La risonanza non entra nei quattro punteggi editoriali e non rende pubblicabile niente: popolare non vuol dire
vero né importante. Serve a ordinare la selezione del giorno, a recuperare i documenti rinviati che vengono
ripresi altrove e a segnalare i due casi da guardare con attenzione: *molto discussa ma poco verificata* e
*solida ma ancora ignorata*.
"""

from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, unquote, urlsplit

from django.conf import settings
from django.db import DatabaseError, transaction
from django.utils import timezone

from apps.sources.http import FetchError, safe_get
from apps.sources.models import Document, Signal
from apps.sources.normalize import arxiv_id, canonical_url, find_doi

from .models import ChangeLog, Story, StoryDocument

log = logging.getLogger("ainews.resonance")

# Link che non indicano un contenuto: condivisione, iscrizione, profili.
NOISE_HOSTS = {
    "twitter.com",
    "x.com",
    "facebook.com",
    "www.facebook.com",
    "t.co",
    "bsky.app",
    "substack.com",
    "substackcdn.com",
    "open.spotify.com",
    "podcasts.apple.com",
    "www.linkedin.com",
    "linkedin.com",
}


def cfg() -> dict:
    return settings.AINEWS.get("RESONANCE", {})


# --- Chiavi: lo stesso contenuto raggiunto da indirizzi diversi -------------------------------------

GITHUB_RE = re.compile(r"^/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/(.*))?$")


def _github_key(parts) -> str:
    """release:proprietario/progetto@etichetta, repo:proprietario/progetto, oppure '' (altro indirizzo GitHub).

    Una release non è il progetto: vLLM 0.36.0 e vLLM 0.28.0 hanno discussioni, date e numeri diversi.
    """
    m = GITHUB_RE.match(parts.path.rstrip("/"))
    if not m:
        return ""
    repo = f"{m.group(1)}/{m.group(2)}".lower()
    rest = (m.group(3) or "").strip("/")
    if not rest:
        return f"repo:{repo}"
    tag = re.match(r"^releases/tag/(.+)$", rest)
    if tag:
        return f"release:{repo}@{unquote(tag.group(1)).lower()}"
    return ""


def link_key(url: str, own_host: str = "") -> str:
    """Una chiave stabile e precisa per un link, o '' se il link non indica un contenuto.

    Il confronto avviene sempre fra chiavi complete: mai per sottostringa.
    """
    c = canonical_url(url)
    if not c:
        return ""
    parts = urlsplit(c)
    host = (parts.hostname or "").removeprefix("www.")
    if host in ARXIV_HOSTS:
        # L'identità del paper viene da host e percorso; un arXiv citato in un parametro (?ref=…) non conta.
        ax = arxiv_id(f"arxiv.org{parts.path}")
        if ax:
            return f"arxiv:{ax[0]}"
    if host == "github.com":
        gh = _github_key(parts)
        if gh:
            return gh
    doi = find_doi(f"{host}{parts.path}")  # senza parametri come ?referrer=
    if doi:
        return f"doi:{doi}"
    if host in NOISE_HOSTS or host == own_host.removeprefix("www.") or parts.path in {"", "/"}:
        return ""
    return "url:" + host + parts.path.rstrip("/") + (f"?{parts.query}" if parts.query else "")


ARXIV_HOSTS = {"arxiv.org", "export.arxiv.org"}
# Ruoli dei documenti che *sono* la storia (lo stesso lavoro o la stessa notizia). Contesto, conferme e
# contestazioni sono altri lavori: le loro riprese non sono riprese di questa storia.
IDENTITY_ROLES = {"originale", "ripresa", "copertura"}


def project_key(key: str) -> str:
    """Il progetto di una release o di un repository: è lì che si misurano le stelle."""
    if key.startswith("release:"):
        return "repo:" + key[8:].split("@", 1)[0]
    return key if key.startswith("repo:") else ""


def identity_keys(doc: Document) -> set[str]:
    """Le chiavi del documento stesso (non dei link che contiene). Una release resta una release."""
    keys = set()
    if doc.canonical_url:
        k = link_key(doc.canonical_url)
        if k:
            keys.add(k)
    ids = doc.identifiers or {}
    if ids.get("arxiv"):
        keys.add(f"arxiv:{ids['arxiv']}")
    if ids.get("doi"):
        keys.add(f"doi:{ids['doi']}")
    return keys


def _host(doc: Document) -> str:
    return (urlsplit(doc.source.homepage or doc.source.url or "").hostname or "").lower()


def build_echo_index(now=None, days: int | None = None) -> dict[str, dict[str, str]]:
    """chiave → {gruppo di origine: titolo del documento che la cita}, sulle riprese recenti.

    Una ripresa è recente se il documento che cita è stato rilevato e pubblicato negli ultimi giorni.
    L'arretrato (archivio, recupero storico) e una citazione di mesi fa acquisita oggi non contano.
    """
    now = now or timezone.now()
    days = days or cfg().get("echo_days", 7)
    since = now - timedelta(days=days)
    index: dict[str, dict[str, str]] = defaultdict(dict)
    docs = (
        Document.objects.filter(first_seen_at__gte=since, is_backfill=False)
        .exclude(triage=Document.Triage.ARCHIVE)
        .exclude(published_at__lt=since)
        .select_related("source")
    )
    for doc in docs.iterator(chunk_size=500):
        group = doc.source.origin_group or doc.source.slug
        own = _host(doc)
        keys = identity_keys(doc)
        for link in doc.outbound_links or []:
            k = link_key(link, own)
            if k:
                keys.add(k)
        for k in keys:
            index[k].setdefault(group, doc.title[:120])
    return index


def identity_links(story: Story) -> list[StoryDocument]:
    """I documenti che sono la storia: il fondatore (anche se segnalazione) e le riprese della stessa notizia."""
    links = list(
        story.story_documents.select_related("document__source", "document__current_version").order_by(
            "added_at"
        )
    )
    return [sd for i, sd in enumerate(links) if i == 0 or sd.role in IDENTITY_ROLES]


def story_keys(story: Story) -> tuple[set[str], set[str]]:
    """(chiavi dei documenti della storia, gruppi di origine dei documenti originali)."""
    keys, own = set(), {story.origin_group} if story.origin_group else set()
    for sd in identity_links(story):
        keys |= identity_keys(sd.document)
        if sd.role in {"originale", "contesto"}:  # «contesto» qui è solo il documento fondatore
            own.add(sd.document.source.origin_group or sd.document.source.slug)
    return keys, own


def echo_groups(keys: set[str], own: set[str], index) -> dict[str, str]:
    out: dict[str, str] = {}
    for k in keys:
        for group, title in index.get(k, {}).items():
            if group not in own:
                out.setdefault(group, title)
    return out


# --- Segnali esterni -----------------------------------------------------------------------------

# Esito di ogni misura: serve a non scambiare un errore di rete per disinteresse.
FOUND, NONE, ERROR, NA = "trovato", "nessun_riscontro", "errore", "non_applicabile"


class _Net:
    """Richieste educate: robots.txt, un intervallo minimo per host, risposta JSON piccola."""

    def __init__(self, transport=None, resolver=None):
        self.transport = transport
        self.resolver = resolver
        self.calls = 0

    def get_json(self, url: str, interval: float = 1.0):
        from apps.sources.ingest import wait_for_host
        from apps.sources.robots import is_allowed

        host = urlsplit(url).hostname or ""
        extra = {}
        if self.transport is not None:
            extra["transport"] = self.transport
        if self.resolver is not None:
            extra["resolver"] = self.resolver
        allowed, why = is_allowed(url, **extra)
        if not allowed:
            raise FetchError(f"robots.txt non consente {host}: {why}", temporary=False)
        wait_for_host(host, interval)
        self.calls += 1
        res = safe_get(
            url,
            allowed_hosts={host},
            max_bytes=2 * 1024 * 1024,
            accept="application/json",
            **extra,
        )
        return json.loads(res.body.decode("utf-8"))


def _hn_needle(key: str) -> str:
    if key.startswith("arxiv:"):
        return f"arxiv.org/abs/{key[6:]}"
    if key.startswith("release:"):
        repo, tag = key[8:].split("@", 1)
        return f"github.com/{repo}/releases/tag/{tag}"
    if key.startswith("repo:"):
        return f"github.com/{key[5:]}"
    if key.startswith("url:"):
        return key[4:]
    if key.startswith("doi:"):
        return key[4:]  # il DOI compare nell'indirizzo dell'editore; l'abbinamento resta per chiave esatta
    return ""


def _date_only(when: datetime) -> bool:
    """Una data senza ora (mezzanotte esatta in UTC) è quasi sempre una data di solo giorno."""
    return when.astimezone(UTC).time() == datetime.min.time()


def _earliest(published: datetime) -> datetime:
    """Prima di quando una discussione non può parlare del documento.

    Con un orario preciso si scartano le discussioni anteriori (10 minuti di tolleranza per gli orologi); con la
    sola data si accetta tutto quel giorno e lo si dichiara come incerto.
    """
    return published if _date_only(published) else published - timedelta(minutes=10)


def date_quality(published: datetime | None) -> str:
    if published is None:
        return "data del documento assente"
    return "solo giorno: ordine incerto" if _date_only(published) else "orario preciso"


def hn_signal(net: _Net, key: str, not_before: datetime | None = None) -> dict | None:
    """La discussione con più punti su Hacker News per *questo* indirizzo (ricerca ufficiale Algolia).

    La ricerca è approssimata: una discussione conta solo se il suo indirizzo, normalizzato, dà la stessa
    chiave del documento, e se non è anteriore al documento (una discussione su una release precedente non
    parla di questa). Il punteggio usa i punti; i commenti si mostrano come contesto.
    """
    needle = _hn_needle(key)
    if not needle:
        return None
    url = (
        "https://hn.algolia.com/api/v1/search?restrictSearchableAttributes=url&hitsPerPage=20&query="
        + quote(needle, safe="")
    )
    data = net.get_json(url, interval=1.0)
    best = None
    for hit in data.get("hits", []):
        if link_key(hit.get("url") or "") != key:
            continue
        created = hit.get("created_at_i")
        if not_before and created and created < _earliest(not_before).timestamp():
            continue
        if best is None or (hit.get("points") or 0) > (best.get("points") or 0):
            best = hit
    if not best:
        return None
    return {
        "value": float(best.get("points") or 0),
        "details": {
            "punti": best.get("points") or 0,
            "commenti": best.get("num_comments") or 0,
            "url_trovato": best.get("url"),
            "creata_il": best.get("created_at"),
            "data_documento": date_quality(not_before),
        },
        "url": f"https://news.ycombinator.com/item?id={best.get('objectID')}",
    }


def hf_signal(net: _Net, key: str, not_before=None) -> dict | None:
    if not key.startswith("arxiv:"):
        return None
    try:
        data = net.get_json(f"https://huggingface.co/api/papers/{key[6:]}", interval=1.0)
    except FetchError as exc:
        if exc.status == 404:
            return None  # il paper non è stato segnalato su Hugging Face: nessun riscontro, non un errore
        raise
    votes = data.get("upvotes")
    if votes is None:
        return None
    return {
        "value": float(votes),
        "details": {"voti": votes, "url_trovato": f"https://arxiv.org/abs/{key[6:]}"},
        "url": f"https://huggingface.co/papers/{key[6:]}",
    }


def github_signal(net: _Net, key: str, not_before=None) -> dict | None:
    """Stelle del progetto. Per una release si misura il suo repository, e lo si dice."""
    repo = project_key(key)
    if not repo:
        return None
    data = net.get_json(f"https://api.github.com/repos/{repo[5:]}", interval=2.0)
    stars = data.get("stargazers_count")
    if stars is None:
        return None
    return {
        "key": repo,
        "value": float(stars),
        "details": {"stelle": stars, "progetto_di": key if key != repo else ""},
        "url": f"https://github.com/{repo[5:]}",
    }


FETCHERS = {Signal.Kind.HN: hn_signal, Signal.Kind.HF: hf_signal, Signal.Kind.GITHUB: github_signal}


def applies(kind: str, key: str) -> bool:
    """Se un segnale ha senso per questa chiave: si decide prima della richiesta, non dalla risposta."""
    if kind == Signal.Kind.HN:
        return bool(_hn_needle(key))
    if kind == Signal.Kind.HF:
        return key.startswith("arxiv:")
    return bool(project_key(key))


def _targets(story: Story) -> list[tuple[Document, str]]:
    """Al più tre oggetti da misurare per storia: paper, release o repository e indirizzo degli originali."""
    out: list[tuple[Document, str]] = []
    for sd in identity_links(story)[:4]:
        doc = sd.document
        keys = sorted(identity_keys(doc))
        meta = (doc.current_version.metadata if doc.current_version else {}) or {}
        keys += [f"repo:{r}" for r in meta.get("linked_repos", [])[:1]]
        for k in keys:
            if k not in {t[1] for t in out}:
                out.append((doc, k))
    return out[:3]


def measure_story(story: Story, net: _Net, now=None) -> tuple[list[Signal], dict[str, str]]:
    """Misura i segnali esterni di una storia. Restituisce i segnali e l'esito per tipo di segnale.

    Ogni misura è isolata: un errore (rete, risposta strana, indirizzo troppo lungo) resta un «errore» di
    quella misura e non interrompe le altre né il giro.
    """
    now = now or timezone.now()
    made: list[Signal] = []
    outcome: dict[str, str] = {}

    def note(kind, value):
        rank = {ERROR: 3, FOUND: 2, NONE: 1, NA: 0}
        if rank[value] >= rank.get(outcome.get(kind, NA), 0):
            outcome[kind] = value

    for doc, key in _targets(story):
        for kind, fetch in FETCHERS.items():
            if not applies(kind, key):
                note(kind, NA)
                continue
            try:
                got = fetch(net, key, not_before=doc.published_at)
            except (FetchError, ValueError, KeyError, TypeError, AttributeError) as exc:
                log.info("segnale %s per %s non disponibile: %s", kind, key[:120], exc)
                note(kind, ERROR)
                continue
            if not got:
                note(kind, NONE)
                continue
            try:
                with transaction.atomic():
                    made.append(
                        Signal.objects.create(
                            document=doc,
                            document_version_id=doc.current_version_id,
                            kind=kind,
                            key=got.get("key", key),
                            value=got["value"],
                            details=got["details"],
                            url=got["url"][:600],
                            measured_at=now,
                        )
                    )
                note(kind, FOUND)
            except (DatabaseError, KeyError, ValueError) as exc:
                log.warning("segnale %s per %s non salvato: %s", kind, key[:120], exc)
                note(kind, ERROR)
    return made, outcome


def _overall(outcome: dict[str, str]) -> str:
    applicable = {k: v for k, v in outcome.items() if v != NA}
    if not applicable:
        return "nessun segnale applicabile"
    if all(v == ERROR for v in applicable.values()):
        return "non riuscita"
    if any(v == ERROR for v in applicable.values()):
        return "parziale"
    return "completa"


# --- Punteggio --------------------------------------------------------------------------------


def _latest(story: Story, since) -> dict[tuple[str, str], list[Signal]]:
    docs = [sd.document_id for sd in identity_links(story)]
    rows = Signal.objects.filter(document_id__in=docs, measured_at__gte=since, valid=True).order_by(
        "measured_at"
    )
    out: dict[tuple[str, str], list[Signal]] = defaultdict(list)
    for s in rows:
        out[(s.kind, s.key)].append(s)
    return out


def _when(row: Signal) -> str:
    return timezone.localtime(row.measured_at).strftime("%d/%m %H:%M")


def score(
    echo: dict[str, str], series: dict[tuple[str, str], list[Signal]], now=None
) -> tuple[int, list[str], dict]:
    """Da 0 a 4, con le ragioni in italiano. Soglie in AINEWS['RESONANCE'] per tararle con il campione.

    Ogni osservazione esterna vale per `valid_hours` dall'ora in cui è stata fatta, non dall'ora del ricalcolo:
    un dato vecchio non dà punti anche se l'eco viene ricalcolata. In `details` restano le osservazioni sotto
    soglia e quelle scadute, con i loro numeri: il bonus zero non nasconde quello che si è visto.
    """
    t = cfg()
    now = now or timezone.now()
    fresh_since = now - timedelta(hours=t.get("valid_hours", 24))
    points, reasons = 0, []
    details: dict = {"eco": sorted(echo), "sotto_soglia": [], "scaduti": [], "osservazioni": {}}
    n = len(echo)
    if n:
        e = 3 if n >= t.get("echo_high", 3) else 2 if n >= 2 else 1
        points += e
        names = ", ".join(sorted(echo)[:4])
        reasons.append(f"ripresa da {n} {'fonti indipendenti' if n > 1 else 'fonte indipendente'} ({names})")
    details["contributi"] = {"eco": points}
    best: dict[str, Signal] = {}
    stale: dict[str, Signal] = {}
    growth, growth_row = 0.0, None
    for (kind, _key), rows in series.items():
        last = rows[-1]
        if last.measured_at < fresh_since:
            if kind not in stale or last.measured_at > stale[kind].measured_at:
                stale[kind] = last
            continue
        if kind == Signal.Kind.GITHUB:
            # La crescita appartiene a un repository preciso: si tiene il suo collegamento.
            g = 0.0
            if len(rows) >= 2:
                days = (last.measured_at - rows[0].measured_at).total_seconds() / 86400
                if days >= 0.25:
                    g = (last.value - rows[0].value) / days
            if growth_row is None or g > growth:
                growth, growth_row = max(g, 0.0), last
            continue
        if kind not in best or last.value > best[kind].value:
            best[kind] = last
    for kind, row in stale.items():
        if kind not in best and not (kind == Signal.Kind.GITHUB and growth_row):
            name = Signal.Kind(kind).label.split(" (")[0]
            details["scaduti"].append(f"{name}: dato del {_when(row)} scaduto, non conta")
    if Signal.Kind.HN in best:
        s = best[Signal.Kind.HN]
        low, high = t.get("hn_low", 50), t.get("hn_high", 200)
        p = 2 if s.value >= high else 1 if s.value >= low else 0
        points += p
        details["contributi"]["hn"] = p
        details["hn"] = {
            **s.details,
            "url": s.url,
            "valore": s.value,
            "osservato_il": s.measured_at.isoformat(),
        }
        text = f"Hacker News: {int(s.value)} punti ({s.details.get('commenti', 0)} commenti)"
        if p:
            reasons.append(text)
        else:
            details["sotto_soglia"].append(f"{text}, sotto la soglia di {low}")
    if Signal.Kind.HF in best:
        s = best[Signal.Kind.HF]
        low, high = t.get("hf_low", 20), t.get("hf_high", 80)
        p = 2 if s.value >= high else 1 if s.value >= low else 0
        points += p
        details["contributi"]["hf"] = p
        details["hf"] = {
            **s.details,
            "url": s.url,
            "valore": s.value,
            "osservato_il": s.measured_at.isoformat(),
        }
        text = f"Hugging Face Daily Papers: {int(s.value)} voti"
        if p:
            reasons.append(text)
        else:
            details["sotto_soglia"].append(f"{text}, sotto la soglia di {low}")
    if growth_row is not None:
        s = growth_row
        details["github"] = {
            **s.details,
            "url": s.url,
            "al_giorno": round(growth),
            "osservato_il": s.measured_at.isoformat(),
        }
        low, high = t.get("gh_low", 50), t.get("gh_high", 300)
        p = 2 if growth >= high else 1 if growth >= low else 0
        points += p
        details["contributi"]["github"] = p
        repo = s.url.removeprefix("https://github.com/")
        if p:
            reasons.append(f"GitHub ({repo}): circa {round(growth)} stelle in più al giorno")
        elif round(growth):
            details["sotto_soglia"].append(
                f"GitHub ({repo}): circa {round(growth)} stelle al giorno, sotto la soglia di {low}"
            )
    return min(4, points), reasons, details


SPIKE_LABELS = {"hn": ("Hacker News", "punti", "hn_high", 200), "hf": ("Hugging Face", "voti", "hf_high", 80)}


def single_platform_spike(story: Story, now=None) -> str:
    """Un valore oltre la soglia alta su una piattaforma, osservato da meno di `valid_hours`.

    È un avviso al curatore, separato dal bonus: una piattaforma da sola vale al massimo 2 punti di risonanza
    e quindi non fa mai scattare «molto discussa, poco verificata», anche con migliaia di punti.
    """
    t = cfg()
    now = now or timezone.now()
    d = story.resonance_details or {}
    for kind, (name, unit, key, default) in SPIKE_LABELS.items():
        row = d.get(kind) or {}
        when = row.get("osservato_il")
        value = row.get("valore")
        if value is None or not when:
            continue
        if now - datetime.fromisoformat(when) > timedelta(hours=t.get("valid_hours", 24)):
            continue
        if value >= t.get(key, default):
            return f"{name}: {int(value)} {unit}"
    gh = d.get("github") or {}
    if gh.get("osservato_il") and gh.get("al_giorno", 0) >= t.get("gh_high", 300):
        if now - datetime.fromisoformat(gh["osservato_il"]) <= timedelta(hours=t.get("valid_hours", 24)):
            return f"GitHub: circa {gh['al_giorno']} stelle al giorno"
    return ""


def measurement_is_recent(story: Story, now=None) -> bool:
    d = story.resonance_details or {}
    if not d.get("rete_at"):
        return False
    now = now or timezone.now()
    return now - datetime.fromisoformat(d["rete_at"]) <= timedelta(hours=cfg().get("valid_hours", 24))


def profile(story: Story, now=None) -> str:
    """Le combinazioni da segnalare al curatore. Stringa vuota se non c'è niente di particolare.

    «Ignorata» si dice solo dopo una ricerca esterna completa e recente che non ha trovato nulla: non dopo un
    errore, non con un dato scaduto e non se qualcosa è stato visto, anche sotto soglia.
    """
    if story.resonance >= 3 and story.solidity <= 1:
        return "Molto discussa, poco verificata: risalire al documento originale prima di tutto."
    d = story.resonance_details or {}
    spike = single_platform_spike(story, now)
    if spike and story.solidity <= 2:
        return (
            f"Picco su una sola piattaforma ({spike}): è attenzione, non eco tra fonti né conferma. "
            "Risalire all'originale prima di tutto."
        )
    # Solo dopo il punteggio del curatore: con i punteggi automatici novità e impatto arrivano al massimo a
    # 3 + 3, quindi la soglia 7 è per costruzione un avviso della fase di revisione.
    if not story.score_auto and story.novelty + story.impact >= 7 and story.solidity <= 2:
        return "Possibile svolta da verificare: cercare conferme indipendenti prima di darle spazio."
    nothing_seen = (
        not d.get("eco")
        and not d.get("scaduti")
        and not d.get("sotto_soglia")
        and not any(d.get(k) for k in ("github", "hn", "hf"))
        and all(v in {NONE, NA} for v in (d.get("esiti") or {}).values())
    )
    age = (now or timezone.now()) - story.entered_queue_at
    if (
        story.solidity >= 3
        and story.resonance == 0
        and d.get("misura") == "completa"
        and measurement_is_recent(story, now)
        and nothing_seen
        and age > timedelta(hours=24)
    ):
        return "Solida ma ancora ignorata: possibile notizia che altri non hanno visto."
    return ""


def resonance_is_current(story: Story, now=None) -> bool:
    """Il bonus vale solo se il ricalcolo è recente e la storia è ancora nella finestra di attualità.

    La scadenza delle singole osservazioni è già nel livello: `score` non conta i dati più vecchi di 24 ore.
    """
    now = now or timezone.now()
    t = cfg()
    if not story.resonance or not story.resonance_at:
        return False
    if now - story.resonance_at > timedelta(hours=t.get("valid_hours", 24)):
        return False
    return now - story.entered_queue_at <= timedelta(days=t.get("echo_days", 7))


def selection_score(story: Story, now=None, *, weight=None) -> float:
    """Ordine della selezione del giorno: valore editoriale più un peso limitato per la risonanza."""
    now = now or timezone.now()
    if not resonance_is_current(story, now):
        return float(story.score_total)
    t = cfg()
    details = story.resonance_details or {}
    points = story.resonance
    if "contributi" in details:
        since = now - timedelta(hours=t.get("valid_hours", 24))
        points = min(
            4,
            sum(
                value
                for key, value in details["contributi"].items()
                if key == "eco" or datetime.fromisoformat(details[key]["osservato_il"]) >= since
            ),
        )
    return float(story.score_total) + (t.get("weight", 4) if weight is None else weight) * points


# --- Giro periodico ---------------------------------------------------------------------------

IN_SCOPE = [Story.State.CANDIDATE, Story.State.WORKING, Story.State.PUBLISHED, Story.State.SUSPENDED]


def _last_try(story: Story) -> str:
    d = story.resonance_details or {}
    return d.get("rete_at") or d.get("tentata_at") or ""


def refresh(
    now=None, *, network: bool | None = None, transport=None, resolver=None, limit: int | None = None
) -> dict:
    """Ricalcola la risonanza delle storie recenti e recupera i rinviati ripresi altrove. Idempotente.

    Comprende le storie sospese per scarsa solidità: sono proprio quelle che possono essere molto discusse
    e poco verificate. La sospensione e il blocco editoriale restano: la risonanza non li tocca.

    Coda delle misure di rete: prima le storie mai misurate, poi quelle con la misura (o il tentativo) più
    vecchia, fino a `limit` per giro. Quante restano in attesa si legge nel riepilogo (`in_coda`).
    """
    now = now or timezone.now()
    t = cfg()
    network = t.get("network", False) if network is None else network
    limit = limit if limit is not None else t.get("stories_per_run", 30)
    index = build_echo_index(now)
    horizon = now - timedelta(days=t.get("echo_days", 7))
    current = Story.objects.filter(collection=Story.Collection.CURRENT)
    # Fuori dalla finestra il bonus scade: niente punti residui da una misura vecchia.
    expired = current.filter(entered_queue_at__lt=horizon, resonance__gt=0).update(
        resonance=0,
        resonance_why=f"Fuori dalla finestra di {t.get('echo_days', 7)} giorni: risonanza non più misurata",
        resonance_at=now,
    )
    stories = list(
        current.filter(state__in=IN_SCOPE, entered_queue_at__gte=horizon).order_by("-entered_queue_at")
    )
    refresh_after = timedelta(hours=t.get("refresh_hours", 6))

    def due(story) -> bool:
        last = (story.resonance_details or {}).get("rete_at")
        return not last or now - datetime.fromisoformat(last) >= refresh_after

    queue = sorted((s for s in stories if due(s)), key=lambda s: (bool(_last_try(s)), _last_try(s)))
    chosen = {s.pk for s in queue[:limit]} if network else set()
    net = _Net(transport, resolver)
    summary = {
        "storie": 0,
        "misurate": 0,
        "segnali": 0,
        "recuperati": 0,
        "errori": 0,
        "scadute": expired,
        "in_coda": len(queue) - len(chosen) if network else len(queue),
    }
    for story in stories:
        try:
            with transaction.atomic():
                _refresh_one(story, index, now, story.pk in chosen, net, summary)
            summary["storie"] += 1
        except Exception:  # noqa: BLE001 — una storia difettosa non ferma il giro
            log.exception("risonanza: storia %s non aggiornata", story.pk)
            summary["errori"] += 1
    summary["recuperati"] = rescue_deferred(index, now)
    summary["richieste"] = net.calls
    from django.core.cache import cache

    cache.set("ainews:risonanza:ultimo_giro", {**summary, "at": now.isoformat()}, None)
    return summary


def _refresh_one(story, index, now, measure_now, net, summary) -> None:
    t = cfg()
    keys, own = story_keys(story)
    echo = echo_groups(keys, own, index)
    previous = story.resonance_details or {}
    extra = {k: previous[k] for k in ("rete_at", "misura", "esiti", "tentata_at") if k in previous}
    if measure_now:
        made, outcome = measure_story(story, net, now)
        summary["segnali"] += len(made)
        summary["misurate"] += 1
        overall = _overall(outcome)
        extra = {"misura": overall, "esiti": outcome, "tentata_at": now.isoformat()}
        if overall != "non riuscita":
            extra["rete_at"] = now.isoformat()
        elif previous.get("rete_at"):
            extra["rete_at"] = previous["rete_at"]  # un errore non rinnova la misura
    elif not extra:
        extra = {"misura": "non eseguita"}
    level, reasons, details = score(
        echo, _latest(story, now - timedelta(days=t.get("echo_days", 7) + 7)), now
    )
    lines = reasons + details["sotto_soglia"] + details["scaduti"]
    if not lines:
        misura = extra.get("misura")
        if (
            misura == "completa"
            and extra.get("rete_at")
            and now - datetime.fromisoformat(extra["rete_at"]) <= timedelta(hours=t.get("valid_hours", 24))
        ):
            lines = ["Nessuna ripresa o discussione rilevata"]
        else:
            lines = [
                {
                    "completa": "Nessun riscontro nell'ultima misura, ma la misura non è più recente: dato scaduto",
                    "parziale": "Nessuna ripresa rilevata; misura esterna incompleta per un errore",
                    "non riuscita": "Misura esterna non riuscita: dato mancante, non assenza di interesse",
                    "nessun segnale applicabile": "Nessun segnale esterno applicabile a questi documenti",
                }.get(misura, "Solo eco interna: misura esterna non ancora eseguita")
            ]
    Story.objects.filter(pk=story.pk).update(
        resonance=level,
        resonance_why="; ".join(lines)[:600],
        resonance_details={**details, **extra},
        resonance_at=now,
    )


def invalidate_unverified(reason: str) -> int:
    """Segna come non valide le misure HN abbinate per sottostringa, senza indirizzo verificabile."""
    n = 0
    for s in Signal.objects.filter(kind=Signal.Kind.HN, valid=True):
        found = (s.details or {}).get("url_trovato")
        if not found or link_key(found) != s.key:
            s.valid = False
            s.invalid_reason = reason[:300]
            s.save(update_fields=["valid", "invalid_reason"])
            n += 1
    return n


def rescue_deferred(index, now=None) -> int:
    """Riporta fra le candidate i documenti rinviati per capacità che fonti indipendenti stanno riprendendo.

    Tetto giornaliero: la risonanza apre una porta stretta, non un secondo ingresso per il rumore.
    """
    from .selection import readmit_as_candidate

    now = now or timezone.now()
    t = cfg()
    day_start = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    done_today = ChangeLog.objects.filter(action="recupero_per_risonanza", at__gte=day_start).count()
    budget = t.get("rescue_per_day", 5) - done_today
    if budget <= 0:
        return 0
    horizon = now - timedelta(days=settings.AINEWS["DEFERRAL_DAYS"])
    found = []
    deferred = Document.objects.filter(
        triage=Document.Triage.DEFERRED, story_link__isnull=True, first_seen_at__gte=horizon
    ).select_related("source", "current_version")
    for doc in deferred:
        own = {doc.source.origin_group or doc.source.slug}
        echo = echo_groups(identity_keys(doc), own, index)
        if len(echo) >= t.get("rescue_min_groups", 2):
            found.append((len(echo), doc, echo))
    found.sort(key=lambda x: (-x[0], -(x[1].prescore or {}).get("total", 0)))
    n = 0
    for count, doc, echo in found[:budget]:
        why = f"Ripreso da {count} fonti indipendenti ({', '.join(sorted(echo)[:4])})"
        readmit_as_candidate(doc, None, why)
        link = StoryDocument.objects.filter(document=doc).select_related("story").first()
        story = link.story if link else None
        ChangeLog.objects.create(
            action="recupero_per_risonanza",
            story=story,
            reason=why,
            details={"documento": doc.pk, "fonti": sorted(echo)},
        )
        n += 1
    return n
