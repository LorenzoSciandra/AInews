"""Risonanza: eco fra fonti indipendenti, segnali esterni simulati, selezione del giorno, recupero dei rinviati."""

import uuid
from datetime import timedelta
from urllib.parse import quote

import httpx
import pytest
from django.utils import timezone

from apps.jobs.models import Job
from apps.jobs.tasks import tick
from apps.newsroom import resonance
from apps.newsroom.models import ChangeLog, Story
from apps.newsroom.selection import daily_shortlist
from apps.sources.http import FetchError
from apps.sources.ingest import fetch_source, parse_body
from apps.sources.models import Document, Signal, Source

from .conftest import public_resolver, rss
from .test_editorial import FEED_URL, candidates  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db
ALPHA = "https://deepmind.google/blog/alpha/"


def cite(slug: str, n: int, *, links=(), url: str = "") -> Document:
    """Un documento di un'altra fonte che rimanda a qualcosa (newsletter) o che è un rimando (Hacker News)."""
    return Document.objects.create(
        source=Source.objects.get(slug=slug),
        external_id=f"prova-{slug}-{n}",
        title=f"Segnalazione {n} da {slug}",
        canonical_url=url,
        outbound_links=list(links),
        triage=Document.Triage.EXCLUDED,
    )


@pytest.fixture
def no_wait(monkeypatch):
    monkeypatch.setattr("apps.sources.ingest.wait_for_host", lambda host, interval: 0.0)


def test_chiavi_dei_link():
    k = resonance.link_key
    assert (
        k("https://arxiv.org/abs/2612.34628v2") == k("https://arxiv.org/pdf/2612.34628") == "arxiv:2612.34628"
    )
    # Una release non è il progetto: chiavi diverse per versioni diverse, e per il repository.
    assert k("https://github.com/vllm-project/vllm") == "repo:vllm-project/vllm"
    assert (
        k("https://github.com/vllm-project/vllm/releases/tag/v0.36.0") == "release:vllm-project/vllm@v0.36.0"
    )
    assert k("https://github.com/vllm-project/vllm/releases/tag/v0.28.0") != k(
        "https://github.com/vllm-project/vllm/releases/tag/v0.36.0"
    )
    assert resonance.project_key("release:vllm-project/vllm@v0.36.0") == "repo:vllm-project/vllm"
    assert k("https://github.com/vllm-project/vllm/releases") == "url:github.com/vllm-project/vllm/releases"
    assert k("https://twitter.com/intent/tweet?url=x") == ""
    assert k("https://www.latent.space/") == ""  # una home non indica un contenuto
    assert k("https://www.latent.space/p/ainews", own_host="www.latent.space") == ""  # link a sé stessi
    assert k("https://deepmind.google/blog/alpha/?utm_source=x") == "url:deepmind.google/blog/alpha"
    assert k("https://www.science.org/doi/10.1126/science.ael6556?referrer=https%3A%2F%2Fvix.ing%2F") == (
        "doi:10.1126/science.ael6556"
    )


def test_eco_conta_solo_fonti_indipendenti(candidates):  # noqa: F811
    alpha = candidates[0]
    cite("latent-space", 1, links=[ALPHA + "?utm_source=newsletter", "https://www.latent.space/subscribe"])
    cite("hacker-news", 1, url=ALPHA)
    cite("hacker-news", 2, url=ALPHA)  # stesso gruppo: conta una volta
    cite("deepmind", 99, links=[ALPHA])  # la fonte stessa non è un'eco
    summary = resonance.refresh(network=False)
    alpha.refresh_from_db()
    assert summary["storie"] == 2 and summary["richieste"] == 0
    assert alpha.resonance == 2
    assert "ripresa da 2 fonti indipendenti" in alpha.resonance_why
    assert "Hacker News" in alpha.resonance_why and "Latent Space" in alpha.resonance_why
    other = candidates[1]
    other.refresh_from_db()
    # Senza rete non si dice «nessuna discussione»: si dice che la misura esterna non c'è.
    assert other.resonance == 0 and other.resonance_why.startswith("Solo eco interna")
    assert other.resonance_details["misura"] == "non eseguita"


def test_rinviato_ripreso_altrove_torna_candidato_con_tetto(source, web, settings):
    source.max_candidates_per_run = 1
    source.save()
    items = [
        {
            "title": f"Gamma {i}: un modello di AI per la biologia",
            "link": f"https://deepmind.google/blog/g{i}/",
        }
        for i in range(3)
    ]
    web.add(FEED_URL, httpx.Response(200, content=rss(items)))
    fetch_source(source, transport=web.transport, resolver=public_resolver)
    deferred = list(Document.objects.filter(triage=Document.Triage.DEFERRED).order_by("pk"))
    assert len(deferred) == 2
    for d in deferred:
        cite("latent-space", d.pk, links=[d.canonical_url])
        cite("hacker-news", d.pk, url=d.canonical_url)
    settings.AINEWS = {**settings.AINEWS, "RESONANCE": {**settings.AINEWS["RESONANCE"], "rescue_per_day": 1}}
    assert resonance.refresh(network=False)["recuperati"] == 1
    assert resonance.refresh(network=False)["recuperati"] == 0  # tetto giornaliero
    rescued = Document.objects.filter(triage=Document.Triage.CANDIDATE, story_link__isnull=False).exclude(
        triage_reason=""
    )
    assert rescued.count() == 2  # quello raccolto subito + quello recuperato
    entry = ChangeLog.objects.get(action="recupero_per_risonanza")
    assert entry.reason.startswith("Ripreso da 2 fonti indipendenti") and entry.story is not None


def test_segnali_esterni_simulati_e_robots(candidates, web, no_wait):  # noqa: F811
    alpha = candidates[0]
    hn = (
        "https://hn.algolia.com/api/v1/search?restrictSearchableAttributes=url&hitsPerPage=20&query="
        + quote("deepmind.google/blog/alpha", safe="")
    )
    web.add(
        hn,
        httpx.Response(
            200,
            json={
                "hits": [
                    {"objectID": "1", "url": ALPHA, "points": 240, "num_comments": 118},
                    {
                        "objectID": "2",
                        "url": "https://altro.example/alpha",
                        "points": 900,
                    },  # indirizzo diverso
                ]
            },
        ),
    )
    net = resonance._Net(web.transport, public_resolver)
    made, outcome = resonance.measure_story(alpha, net)
    assert [(s.kind, s.value) for s in made] == [(Signal.Kind.HN, 240.0)]
    assert made[0].url == "https://news.ycombinator.com/item?id=1"
    assert made[0].details["url_trovato"] == ALPHA  # si conserva l'indirizzo trovato: verificabile
    assert outcome == {"hn": "trovato", "hf": "non_applicabile", "github": "non_applicabile"}
    # Hugging Face e GitHub: solo per paper arXiv e repository.
    web.add("https://huggingface.co/api/papers/2612.34628", httpx.Response(200, json={"upvotes": 95}))
    web.add("https://api.github.com/repos/acme/model", httpx.Response(200, json={"stargazers_count": 1200}))
    assert resonance.hf_signal(net, "arxiv:2612.34628")["value"] == 95
    assert resonance.hf_signal(net, "arxiv:2612.00000") is None  # 404: nessun riscontro, non un errore
    assert resonance.github_signal(net, "repo:acme/model")["value"] == 1200
    # robots.txt che vieta: nessuna richiesta all'API.
    web.add("https://api.github.com/robots.txt", httpx.Response(200, text="User-agent: *\nDisallow: /"))
    from apps.sources.models import RobotsCache

    RobotsCache.objects.filter(host="api.github.com").delete()
    before = len([r for r in web.requests if r.url.path.startswith("/repos/")])
    assert resonance.measure_story(alpha, net)[0]  # HN sì
    with pytest.raises(FetchError, match="robots.txt"):
        resonance.github_signal(net, "repo:acme/model")
    assert len([r for r in web.requests if r.url.path.startswith("/repos/")]) == before


def test_punteggio_con_crescita_github_e_soglie():
    now = timezone.now()
    doc = None
    rows = {
        ("github", "repo:acme/model"): [
            Signal(
                document=doc,
                kind="github",
                key="repo:acme/model",
                value=1000,
                measured_at=now - timedelta(days=1),
            ),
            Signal(document=doc, kind="github", key="repo:acme/model", value=1400, measured_at=now),
        ],
        ("hf", "arxiv:1"): [
            Signal(document=doc, kind="hf", key="arxiv:1", value=30, details={"voti": 30}, measured_at=now)
        ],
        ("hn", "url:x"): [
            Signal(document=doc, kind="hn", key="url:x", value=10, details={"punti": 10}, measured_at=now)
        ],
    }
    level, reasons, details = resonance.score({}, rows)
    assert level == 3  # GitHub +400/giorno (2) + Hugging Face 30 voti (1); HN sotto soglia (0)
    assert any("400 stelle" in r for r in reasons) and any("30 voti" in r for r in reasons)
    assert not any("Hacker News" in r for r in reasons) and details["hn"]["punti"] == 10
    level, _r, _d = resonance.score({f"G{i}": "t" for i in range(6)}, {})
    assert level == 3


def test_selezione_ordina_con_risonanza_e_segnala_il_rumore(candidates):  # noqa: F811
    a, b = candidates
    now = timezone.now()
    Story.objects.filter(pk=a.pk).update(score_total=70, solidity=2)
    Story.objects.filter(pk=b.pk).update(
        score_total=60, resonance=4, solidity=1, resonance_at=now, resonance_why="Hacker News: 900 punti"
    )
    b.refresh_from_db()
    assert resonance.selection_score(b) == 60 + 16  # peso limitato: al massimo 16 punti su 100
    picked = daily_shortlist(record=False)
    assert [p["story"].pk for p in picked] == [a.pk, b.pk]
    assert "Molto discussa, poco verificata" in picked[1]["reason"]
    assert "Risonanza 4/4" in picked[1]["reason"]
    b.refresh_from_db()
    assert b.solidity == 1  # la risonanza non tocca i punteggi editoriali
    # Misura vecchia: il bonus scade anche in fase di ordinamento.
    Story.objects.filter(pk=b.pk).update(resonance_at=now - timedelta(days=2))
    b.refresh_from_db()
    assert resonance.selection_score(b) == 60


def test_la_popolarita_non_toglie_i_posti_del_valore_editoriale(candidates):  # noqa: F811
    from apps.newsroom.models import Topic

    base = candidates[0]
    topics = list(Topic.objects.all()[:6])
    now = timezone.now()
    made = []
    for i, value in enumerate([80, 75, 70, 65, 60, 55]):
        s = Story.objects.get(pk=base.pk)
        s.pk = None
        s.slug = f"prova-corsie-{i}"
        s.uid = uuid.uuid4()
        s.origin_group = f"Gruppo {i}"
        s.save()
        Story.objects.filter(pk=s.pk).update(
            score_total=value, resonance=4 if value in {60, 55} else 0, resonance_at=now
        )
        s.topics.set([topics[i]])
        made.append(s)
    Story.objects.filter(pk__in=[c.pk for c in candidates]).update(state=Story.State.DISCARDED)
    picked = daily_shortlist(size=5, record=False)
    ids = [p["story"].pk for p in picked]
    # Prima corsia: i due migliori per valore, comunque. Seconda: valore + risonanza.
    assert ids[:2] == [made[0].pk, made[1].pk]
    assert all(p["lane"] == "valore" for p in picked[:2])
    assert "indipendente dalla popolarità" in picked[0]["reason"]
    assert set(ids[2:]) == {made[4].pk, made[5].pk, made[2].pk}  # 60+16 e 55+16 superano 65
    assert made[3].pk not in ids


def test_nuove_fonti_ed_estratto_breve(registry):
    latent = Source.objects.get(slug="latent-space")
    assert latent.status == "attiva" and latent.excerpt_chars == 600 and "Substack" in latent.terms_notes
    assert Source.objects.get(slug="ai-optimist").status == "attiva"
    batch = Source.objects.get(slug="the-batch")
    assert batch.status == "manuale" and batch.terms_status == "non_consentito"
    long = "<p>" + "parola " * 800 + '<a href="https://arxiv.org/abs/2612.34628">paper</a></p>'
    parsed = parse_body(
        latent,
        rss([{"title": "[AINews] Un giorno", "link": "https://www.latent.space/p/x", "description": long}]),
    )
    item = parsed.items[0]
    assert len(item.summary) <= 600 and "https://arxiv.org/abs/2612.34628" in item.links


def test_scheduler_accoda_la_risonanza(registry):
    tick()
    assert Job.objects.filter(kind="refresh_resonance").count() == 1
    tick()
    assert Job.objects.filter(kind="refresh_resonance").count() == 1  # stessa fascia oraria: nessun doppione
