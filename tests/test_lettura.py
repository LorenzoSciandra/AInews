"""Verifiche di lettura, distribuzione e misure sulla selezione."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.jobs.models import Job
from apps.jobs.tasks import task_social
from apps.newsroom import originals
from apps.newsroom import resonance as r
from apps.newsroom.evaluation import evaluate
from apps.newsroom.models import BlindJudgment, OriginalLink, Story
from apps.newsroom.services import start_draft
from apps.public import social
from apps.public.visuals import visual
from apps.sources.models import Signal

from .conftest import publish_candidate
from .test_editorial import candidates  # noqa: F401

pytestmark = pytest.mark.django_db


def test_una_storia_ancora_valida_resta_con_la_sua_data(candidates, curator, client):  # noqa: F811
    s = candidates[0]
    rev = publish_candidate(s, curator)
    Story.objects.filter(pk=s.pk).update(last_public_change_at=timezone.now() - timedelta(days=2))
    home = client.get("/").content.decode()
    assert "Conta ancora" in home and rev.title in home
    assert "Nessuna nuova storia nelle ultime 24 ore" in home
    assert rev.title not in client.get("/?finestra=24h").content.decode()
    assert 'class="recall"' in home


def test_schemi_solo_con_dati_adatti():
    rev = SimpleNamespace(
        kind="iniziale",
        state="pubblicata",
        explainer="",
        what_changed="Cogentic, otto problemi",
        in_breve="Esperti o in Lean 4, non dice quale controllo",
        uncertain="Non indica quali risultati",
        story=SimpleNamespace(collection="attualita"),
    )
    assert visual(rev, [])["template"].endswith("proof_map.html")
    rev.kind = "rettifica"
    assert not visual(rev, [])
    claims = [Mock(), Mock(), Mock()]
    for c, kind in zip(claims, ["Fatto", "Fatto", "Stima"], strict=True):
        c.get_kind_display.return_value = kind
    assert visual(rev, claims)["groups"] == {"Fatto": 2, "Stima": 1}
    rev.explainer = "tipo: prova"
    assert not visual(rev, claims)
    rev.explainer = ""
    rev.state = "bozza"
    assert not visual(rev, claims)


def test_pacchetto_social_e_anteprima(
    candidates,  # noqa: F811
    curator,
    client,
    settings,
    tmp_path,
    monkeypatch,
    django_capture_on_commit_callbacks,
):
    settings.SOCIAL_ROOT = tmp_path
    settings.SOCIAL_EXPORT = True
    with django_capture_on_commit_callbacks(execute=True):
        rev = publish_candidate(candidates[0], curator)
    job = Job.objects.get(kind="prepare_social")
    story = rev.story
    draft = start_draft(story, curator, kind="minore")
    draft.title = "RISERVATO"
    draft.save()
    assert social.export(draft.pk) == []
    preview = reverse("public:social_preview", args=[rev.pk])
    package = reverse("console:social_download", args=[story.pk, rev.pk, "it"])
    assert client.get(preview).status_code == 404
    assert client.get(package).status_code == 302
    seen = []

    def mock_bundle(browser, info):
        seen.append(info)
        return {"anteprima.jpg": b"JPG", "copertina-1x1.jpg": b"QUADRATA"}, b"ZIP"

    from playwright import sync_api

    monkeypatch.setattr(sync_api, "sync_playwright", MagicMock)
    monkeypatch.setattr(social, "_bundle", mock_bundle)
    assert task_social(job.payload)["lingue"] == ["it"]
    assert task_social(job.payload)["lingue"] == []
    assert rev.uncertain in seen[0]["instagram"] and "RISERVATO" not in repr(seen)
    assert "127.0.0.1" not in seen[0]["linkedin"]
    assert client.get(preview)["Content-Type"] == "image/jpeg"
    page = client.get(story.get_absolute_url()).content.decode()
    assert preview in page
    # Nei dati strutturati solo i formati che esistono davvero.
    square = reverse("public:social_preview_ratio", args=[rev.pk, "1x1"])
    assert square in page and "16x9" not in page
    assert b"".join(client.get(square).streaming_content) == b"QUADRATA"
    assert client.get(square.replace("1x1", "2x1")).status_code == 404
    client.force_login(curator)
    assert package in client.get(reverse("console:story", args=[story.pk])).content.decode()
    assert client.get(package)["Content-Type"] == "application/zip"
    Story.objects.filter(pk=story.pk).update(collection="sintetico")
    assert client.get(preview).status_code == 404
    assert client.get(package).status_code == 404 and social.export(rev.pk) == []


def test_giudizio_cieco_e_campione_fermo(candidates, curator, client):  # noqa: F811
    client.force_login(curator)
    page = client.get("/redazione/valutazione/")
    chosen = page.context["batch"][0]
    assert chosen["url"] and chosen["url"] not in page.content.decode()
    Story.objects.filter(pk=chosen["story"]).update(working_title="Cambiato dopo l'apertura")
    assert client.get("/redazione/valutazione/").context["batch"][0]["titolo"] == chosen["titolo"]
    response = client.post(
        "/redazione/valutazione/",
        {"verdict": "merita", "item": chosen["item"], "giorno": page.context["day_key"]},
        follow=True,
    )
    assert chosen["url"] in response.content.decode()
    assert evaluate()["precision_at_8"]["con_risonanza"] is None


def test_precision_solo_con_otto(curator):
    for i in range(8):
        BlindJudgment.objects.create(
            day=timezone.localdate(),
            item=f"storia:{i}",
            reviewer=curator,
            groups=["con_risonanza"],
            verdict="merita" if i < 5 else "non_merita",
        )
    assert evaluate()["precision_at_8"] == {"con_risonanza": 0.625, "senza_risonanza": None}


def test_misura_scade_anche_fra_due_giri(candidates):  # noqa: F811
    now = timezone.now()
    s = candidates[0]
    row = Signal(
        kind="hn", key="url:esempio.org/news", value=240, measured_at=now - timedelta(hours=23), details={}
    )
    s.resonance, _, s.resonance_details = r.score({"Test": "titolo"}, {("hn", row.key): [row]}, now)
    s.resonance_at = now
    assert r.selection_score(s, now) == float(s.score_total) + 12
    assert r.selection_score(s, now + timedelta(hours=2)) == float(s.score_total) + 4


def test_originale_senza_scheda_e_decisione_protetta(candidates, curator, monkeypatch):  # noqa: F811
    story = candidates[0]
    link = OriginalLink.objects.create(story=story, identifier="doi:10.1000/test")
    with pytest.raises(ValueError):
        originals.decide(link, curator, True)
    link.record = {"titolo": "Test"}
    link.fetched_at = timezone.now() - timedelta(days=40)
    link.save()
    link = originals.decide(link, curator, True, "nota del curatore")
    monkeypatch.setattr(originals, "propose", lambda s: [link])
    registry = Mock(calls=0)
    originals.refresh(story, registry=registry)
    link.refresh_from_db()
    assert link.note == "nota del curatore" and not registry.lookup.called


def test_profili_solo_se_configurati(client, settings):
    settings.SOCIAL_PROFILES = {"Instagram": "https://www.instagram.com/esempio_ai/"}
    home = client.get("/").content.decode()
    assert 'rel="me noopener noreferrer"' in home and '"sameAs"' in home
    assert settings.SOCIAL_PROFILES["Instagram"] in home
    settings.SOCIAL_PROFILES = {}
    assert "instagram.com/esempio_ai" not in client.get("/").content.decode()
