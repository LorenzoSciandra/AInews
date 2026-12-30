"""Settima iterazione: originali scientifici, centralità dell'IA, avvisi, valutazione alla cieca, confronti."""

import json
from datetime import timedelta
from unittest.mock import Mock

import pytest
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from apps.newsroom import originals
from apps.newsroom import resonance as r
from apps.newsroom.evaluation import blind_batch, evaluate, record
from apps.newsroom.models import BlindJudgment, ChangeLog, OriginalLink, Story
from apps.newsroom.pipeline import ai_centrality
from apps.sources.http import FetchError
from apps.sources.ingest import fetch_source
from apps.sources.models import Document, Source
from apps.sources.normalize import find_doi

from .conftest import rss
from .test_editorial import candidates  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db

SCIENCE = "https://www.science.org/doi/10.1126/science.ael6556?referrer=https%3A%2F%2Fvix.ing%2F"
CROSSREF_MESSAGE = {
    "title": ["Abandonment of safe medical advice by large language models under patient resistance"],
    "author": [{"given": "A.", "family": "Reddy"}, {"given": "B.", "family": "Kim"}],
    "container-title": ["Science"],
    "publisher": "AAAS",
    "type": "journal-article",
    "issued": {"date-parts": [[2026, 12, 24]]},
    "published-print": {"date-parts": [[2026, 12, 24]]},
    "URL": "https://doi.org/10.1126/science.ael6556",
    "abstract": "<jats:p>Testo dell'abstract</jats:p>",
}


def _story_from(slug, items):
    fetch_source(Source.objects.get(slug=slug), body_override=rss(items))
    return Story.objects.filter(story_documents__document__source__slug=slug).latest("pk")


class FakeRegistry:
    def __init__(self, answers):
        self.answers, self.calls = answers, 0

    def lookup(self, identifier):
        self.calls += 1
        answer = self.answers[identifier]
        if isinstance(answer, Exception):
            raise answer
        return ("Crossref" if identifier.startswith("doi:") else "arXiv"), answer


def test_doi_senza_la_query_dell_editore():
    assert find_doi(SCIENCE) == "10.1126/science.ael6556"
    assert find_doi("https://doi.org/10.1000/abc).") == "10.1000/abc"
    assert originals._from_url("https://doi.org/10.48550/arXiv.2401.01234") == "arxiv:2401.01234"
    assert originals._from_url("https://arxiv.org/abs/2401.01234v2?ref=x") == "arxiv:2401.01234"
    assert originals._from_url("https://example.org/?ref=arxiv.org/abs/2401.01234") == ""


def test_record_crossref_senza_abstract():
    rec = originals.crossref_record(CROSSREF_MESSAGE)
    assert rec["sede"] == "Science" and rec["tipo_letto"] == "articolo di rivista"
    assert rec["data_di_riferimento"] == "2026-12-24" and rec["autori"] == ["A. Reddy", "B. Kim"]
    assert "abstract" not in rec and rec["abstract_nel_registro"] is True


def test_proposta_dall_indirizzo_con_tempi_separati(registry, curator):
    story = _story_from(
        "theconversation-ai",
        [
            {
                "title": "Large language models abandon safe medical advice",
                "link": SCIENCE,
                "description": "AI",
            }
        ],
    )
    doc = story.primary_document()
    assert doc.identifiers["doi"] == "10.1126/science.ael6556"
    fake = FakeRegistry({"doi:10.1126/science.ael6556": originals.crossref_record(CROSSREF_MESSAGE)})
    summary = originals.refresh(story, registry=fake)
    assert summary["lette"] == 1 and fake.calls == 1
    link = story.original_links.get()
    assert link.status == "proposta" and link.conflicts == []
    assert {f["provenienza"] for f in link.found_in} >= {"indirizzo del documento"}
    t = originals.timeline(link)
    assert t["pubblicazione"] == "2026-12-24" and t["segnalazioni"][0]["rilevato"] == doc.first_seen_at
    # Idempotente e con cache: un secondo giro non interroga di nuovo il registro.
    originals.refresh(story, registry=fake)
    assert fake.calls == 1 and story.original_links.count() == 1
    # La conferma è del curatore e non tocca la solidità.
    solidity = story.solidity
    originals.decide(link, curator, confirm=True)
    story.refresh_from_db()
    assert story.solidity == solidity
    assert ChangeLog.objects.filter(story=story, action="originale_confermato").exists()


def test_bibliografia_non_e_l_originale(registry):
    links = "".join(f'<a href="https://doi.org/10.1000/rif{i}">rif</a>' for i in range(4))
    story = _story_from(
        "theconversation-ai",
        [
            {
                "title": "AI in hospitals",
                "link": "https://theconversation.com/ai-x",
                "description": f"AI {links}",
            }
        ],
    )
    assert originals.propose(story) == []


def test_titolo_diverso_rettifiche_mancanze_ed_errori(registry):
    story = _story_from(
        "theconversation-ai",
        [{"title": "AI chatbots and medicine", "link": SCIENCE, "description": "AI"}],
    )
    key = "doi:10.1126/science.ael6556"
    other = {**originals.crossref_record(CROSSREF_MESSAGE), "titolo": "Protein folding in yeast cells"}
    other["rettificato_da"] = ["10.1126/science.correction"]
    originals.refresh(story, registry=FakeRegistry({key: other}))
    link = story.original_links.get()
    assert any("somiglia poco" in c for c in link.conflicts)
    assert any("rettifiche registrate" in c for c in link.conflicts)
    # Un errore di rete non cancella i dati letti né la decisione.
    link.fetched_at = timezone.now() - timedelta(days=31)
    link.save()
    originals.refresh(story, registry=FakeRegistry({key: FetchError("timeout", temporary=True)}))
    link.refresh_from_db()
    assert link.status == "proposta" and link.record["titolo"] == "Protein folding in yeast cells"
    assert "da ritentare" in link.note
    # Un identificativo sconosciuto al registro resta visibile come non trovato.
    link.fetched_at = None
    link.save()
    originals.refresh(story, registry=FakeRegistry({key: None}))
    link.refresh_from_db()
    assert link.status == "non_trovata"
    with pytest.raises(ValueError):
        originals.decide(link, None, confirm=True)


def test_registro_crossref_404_e_non_trovato():
    reg = originals.Registry()
    reg.net = Mock(calls=0)
    reg.net.get_json.side_effect = FetchError("non trovato", temporary=False, status=404)
    assert reg.crossref("10.1/x") is None
    reg.net.get_json.side_effect = FetchError("errore", temporary=True, status=503)
    with pytest.raises(FetchError):
        reg.crossref("10.1/x")


def test_azioni_in_redazione(registry, curator, monkeypatch):
    story = _story_from(
        "theconversation-ai", [{"title": "AI chatbots", "link": SCIENCE, "description": "AI"}]
    )
    monkeypatch.setattr(
        originals.Registry,
        "lookup",
        lambda self, i: ("Crossref", originals.crossref_record(CROSSREF_MESSAGE)),
    )
    c = Client()
    c.force_login(curator)
    c.post(f"/redazione/storia/{story.pk}/azione/cerca-originali/")
    link = OriginalLink.objects.get(story=story)
    page = c.get(f"/redazione/storia/{story.pk}/").content.decode()
    assert "Originale scientifico" in page and "originale: 2026-12-24" in page
    assert "non certifica revisione paritaria" in page
    c.post(f"/redazione/storia/{story.pk}/azione/originale/", {"link": link.pk, "decision": "respingi"})
    link.refresh_from_db()
    assert link.status == "respinta" and link.decided_by == curator


def test_centralita_dell_ia(registry):
    istat, agid = Source.objects.get(slug="istat"), Source.objects.get(slug="agid")
    contest = (
        "Concorso internazionale per poster statistici rivolto a scuole e università. Il tema del poster è libero. "
        "Sono disponibili: regolamento; linee guida per i poster; criteri di valutazione; "
        "indicazioni per l'utilizzo dell'intelligenza artificiale. Le iscrizioni sono chiuse."
    )
    assert ai_centrality(istat, "Concorso ISLP per poster statistici", contest)[0] == "menzione"
    assert (
        ai_centrality(agid, "Intelligenza artificiale e istruttoria amministrativa", "Webinar")[0]
        == "centrale"
    )
    applied = "L'intelligenza artificiale aiuta i medici. Un algoritmo di machine learning legge le lastre."
    assert ai_centrality(istat, "Diagnosi più rapide negli ospedali", applied)[0] == "applicazione"
    lab = Source.objects.get(slug="deepmind")
    assert ai_centrality(lab, "Weather forecasts", "no mention")[0] == "centrale"


def test_ricalcolo_dei_punteggi_rispetta_il_curatore(registry, curator):
    story = _story_from(
        "istat",
        [
            {
                "title": "Concorso ISLP per poster statistici",
                "link": "https://www.istat.it/notizia/concorso-poster/",
                "description": "Il tema del poster è libero. Regolamento, linee guida per i poster, criteri di "
                "valutazione, scadenze, premi e giuria internazionale, modulo di iscrizione per le scuole "
                "e per le università, contatti degli uffici; indicazioni per l'utilizzo dell'intelligenza artificiale.",
            }
        ],
    )
    assert story.primary_document().prescore["centrality"] == "menzione"
    assert story.impact == 1
    story.impact, story.score_auto = 4, False
    story.save()
    call_command("ricalcola_punteggi", stdout=open("/dev/null", "w"))
    story.refresh_from_db()
    assert story.impact == 4  # il punteggio del curatore non si tocca


def _hn(story, value, hours_ago=1):
    story.resonance_details = {
        "hn": {"valore": value, "osservato_il": (timezone.now() - timedelta(hours=hours_ago)).isoformat()}
    }


def test_picco_su_una_piattaforma_separato_dal_bonus(registry):
    story = Story(
        working_title="x", solidity=1, novelty=3, impact=3, resonance=2, entered_queue_at=timezone.now()
    )
    _hn(story, 1987)
    assert r.profile(story).startswith("Picco su una sola piattaforma (Hacker News: 1987 punti)")
    _hn(story, 1987, hours_ago=30)
    assert r.profile(story) == ""  # dato scaduto: niente avviso
    _hn(story, 120)
    assert r.profile(story) == ""


def test_possibile_svolta_solo_dopo_il_curatore():
    story = Story(working_title="x", solidity=2, novelty=4, impact=3, entered_queue_at=timezone.now())
    story.score_auto = True
    assert r.profile(story) == ""
    story.score_auto = False
    assert r.profile(story).startswith("Possibile svolta")


def test_valutazione_alla_cieca(candidates, curator):  # noqa: F811
    _story_from(
        "latent-space", [{"title": "AI agents", "link": "https://latent.space/p/1", "description": "AI"}]
    )
    batch = blind_batch()
    assert {"con_risonanza", "sospesa"} <= {g for x in batch for g in x["gruppi"]}
    assert batch and all("gruppi" in x for x in batch)
    item = next(x for x in batch if "con_risonanza" in x["gruppi"])
    record(item["item"], "merita", curator)
    with pytest.raises(ValueError):
        record(item["item"], "merita", curator)
    with pytest.raises(ValueError):
        record("storia:999999", "merita", curator)
    data = evaluate()
    assert data["quota_decisi"]["con_risonanza"] == 1.0 and data["giudizi"] == 1
    assert data["precision_at_8"]["con_risonanza"] is None
    c = Client()
    c.force_login(curator)
    page = c.get("/redazione/valutazione/").content.decode()
    assert (
        "Merita spazio oggi?" in page
        and "punteggio" not in page.split("Da giudicare oggi")[1].split("Che cosa")[0]
    )
    assert BlindJudgment.objects.get().groups == item["gruppi"]


def test_misura_a_istante_fisso_e_tabelle_dai_json(registry, tmp_path, settings):
    settings.BASE_DIR = tmp_path
    (tmp_path / "apps").mkdir()
    call_command(
        "misura_selezione", istante="2026-12-26T18:04:48Z", etichetta="a", stdout=open("/dev/null", "w")
    )
    call_command(
        "misura_selezione", istante="2026-12-26T18:04:48Z", etichetta="b", stdout=open("/dev/null", "w")
    )
    a = json.loads((tmp_path / "docs/misure/a.json").read_text())
    assert a["misurato_il"].startswith("2026-12-26T18:04:48") and "ingressi" in a and "coda" in a["copertura"]
    out = tmp_path / "confronto.md"
    call_command(
        "confronta_misure",
        str(tmp_path / "docs/misure/a.json"),
        str(tmp_path / "docs/misure/b.json"),
        uscita=str(out),
        stdout=open("/dev/null", "w"),
    )
    text = out.read_text()
    assert "Stessi ingressi in A e B" in text and "Nessuna storia cambia" in text


def test_arrivi_dopo_l_istante_tenuti_separati(registry):
    _story_from("latent-space", [{"title": "AI", "link": "https://latent.space/p/z", "description": "AI"}])
    from apps.newsroom.measure import inputs

    past = timezone.now() - timedelta(days=1)
    assert inputs(past)["arrivati_dopo_l_istante"] == Document.objects.count()
