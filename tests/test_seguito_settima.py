"""Indicazioni della revisione della settima iterazione: campione condiviso, versione misurata, seguito degli
originali confermati, rotazione dei pacchetti social."""

import os
import time
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.newsroom import originals
from apps.newsroom.evaluation import daily_batch, record
from apps.newsroom.measure import judge_signal, signal_matches
from apps.newsroom.models import BlindSample, OriginalLink, Story, StoryDocument, UpdateSignal
from apps.newsroom.selection import rome_day
from apps.public import social
from apps.sources.ingest import fetch_source
from apps.sources.models import Document, Signal, Source

from .conftest import publish_candidate, rss
from .test_editorial import candidates  # noqa: F401  (fixture)
from .test_originali_e_valutazione import CROSSREF_MESSAGE, SCIENCE, FakeRegistry

pytestmark = pytest.mark.django_db

DOI = "doi:10.1126/science.ael6556"


def _fetch(slug, **item):
    fetch_source(Source.objects.get(slug=slug), body_override=rss([item]))


# --- Campione della valutazione alla cieca, uguale per tutti -------------------------------------------------


def test_campione_salvato_e_condiviso_fra_revisori(candidates, curator):  # noqa: F811
    day = rome_day()
    first = daily_batch(day)
    assert BlindSample.objects.filter(day=day).count() == 1
    # Arriva una storia nuova a metà giornata: il campione non cambia.
    _fetch("latent-space", title="AI agents", link="https://latent.space/p/nuova", description="AI")
    other = get_user_model().objects.create_user("seconda", password="password-di-prova-lunga", is_staff=True)
    second = daily_batch(day)
    assert [x["item"] for x in second] == [x["item"] for x in first]
    item = first[0]["item"]
    record(item, "merita", curator, day=day)
    record(item, "non_merita", other, day=day)  # due revisori, stesso elemento, stessi gruppi
    assert BlindSample.objects.filter(day=day).count() == 1


# --- Versione del documento su cui è stato fatto l'abbinamento -----------------------------------------------


def test_abbinamento_giudicato_sulla_versione_misurata(registry):
    link = "https://theconversation.com/ai-codice"
    _fetch(
        "theconversation-ai",
        title="AI code",
        link=link,
        guid="g1",
        description='AI <a href="https://github.com/owner/tool">codice</a>',
    )
    doc = Document.objects.get(canonical_url=link)
    v1 = doc.current_version
    assert v1.metadata.get("linked_repos") == ["owner/tool"]
    _fetch("theconversation-ai", title="AI code", link=link, guid="g1", description="AI, senza codice ora")
    doc.refresh_from_db()
    v2 = doc.current_version
    assert v2.pk != v1.pk
    on_v1 = Signal.objects.create(
        document=doc, document_version=v1, kind="github", key="repo:owner/tool", value=10
    )
    on_v2 = Signal.objects.create(
        document=doc, document_version=v2, kind="github", key="repo:owner/tool", value=10
    )
    assert judge_signal(on_v1)[0] == "repository del documento"
    assert judge_signal(on_v2)[0] == "errata"
    rows = {r["segnale"]: r for r in signal_matches()["segnali"]}
    assert "il documento è cambiato dopo la misura" in rows[on_v1.pk]["versione_misurata"]
    assert "ancora quella corrente" in rows[on_v2.pk]["versione_misurata"]


# --- Originali: il fondatore di contesto propone, il contesto aggiunto no ---------------------------------------


def test_segnalazione_fondatrice_propone_l_originale(registry):
    _fetch("hacker-news", title="LLM AI abandon medical advice", link=SCIENCE)
    story = Story.objects.get(origin_group="Hacker News")
    assert story.story_documents.get().role == "contesto"
    assert [x.identifier for x in originals.propose(story)] == [DOI]


def test_contesto_aggiunto_non_propone(candidates):  # noqa: F811
    story = candidates[0]
    extra = Document.objects.create(
        source=Source.objects.get(slug="theconversation-ai"),
        external_id="contesto",
        title="Altro lavoro",
        canonical_url=SCIENCE,
        identifiers={"doi": "10.1126/science.ael6556"},
    )
    StoryDocument.objects.create(story=story, document=extra, role="contesto")
    assert originals.propose(story) == []


# --- Originali confermati: citazione scomparsa, rettifiche e revoche --------------------------------------------


def _confirmed_story(curator):
    link = "https://theconversation.com/ai-studio"
    _fetch(
        "theconversation-ai",
        title="AI chatbots and medical advice",
        link=link,
        guid="s1",
        description='AI <a href="https://doi.org/10.1126/science.ael6556">lo studio</a>',
    )
    story = Story.objects.filter(story_documents__document__canonical_url=link).get()
    originals.refresh(story, registry=FakeRegistry({DOI: originals.crossref_record(CROSSREF_MESSAGE)}))
    original = story.original_links.get()
    originals.decide(original, curator, confirm=True, note="Controllato sul sito di Science")
    return story, original, link


def test_citazione_scomparsa_segnalata(registry, curator):
    story, original, link = _confirmed_story(curator)
    _fetch(
        "theconversation-ai", title="AI chatbots and medical advice", link=link, guid="s1", description="AI"
    )
    originals.propose(story)
    original.refresh_from_db()
    assert original.found_in == [] and original.status == "confermata"
    assert original.note == "Controllato sul sito di Science"
    assert any("contiene più questo identificativo" in c for c in original.conflicts)
    assert UpdateSignal.objects.filter(story=story, kind="citazione_scomparsa").count() == 1
    originals.propose(story)  # idempotente
    assert UpdateSignal.objects.filter(story=story, kind="citazione_scomparsa").count() == 1


def test_revoca_dell_originale_confermato(registry, curator):
    story, original, _ = _confirmed_story(curator)
    retracted = originals.crossref_record(
        {**CROSSREF_MESSAGE, "updated-by": [{"DOI": "10.1126/science.retraction", "type": "retraction"}]}
    )
    later = timezone.now() + timedelta(days=8)
    # Dentro la settimana non si ricontrolla.
    fake = FakeRegistry({DOI: retracted})
    assert originals.follow_confirmed(registry=fake)["controllati"] == 0 and fake.calls == 0
    # Un errore di rete non cambia nulla.
    from apps.sources.http import FetchError

    originals.follow_confirmed(registry=FakeRegistry({DOI: FetchError("timeout")}), now=later)
    assert not UpdateSignal.objects.filter(story=story, kind="rettifica_originale").exists()
    summary = originals.follow_confirmed(registry=fake, now=later)
    assert summary["rettifiche_nuove"] == 1
    signal = UpdateSignal.objects.get(story=story, kind="rettifica_originale")
    assert "revoca" in signal.detail and "rivedere subito" in signal.detail
    original.refresh_from_db()
    assert original.status == "confermata" and original.note == "Controllato sul sito di Science"
    # Lo stesso avviso non si ripete al controllo successivo.
    originals.follow_confirmed(registry=fake, now=later + timedelta(days=8))
    assert UpdateSignal.objects.filter(story=story, kind="rettifica_originale").count() == 1


# --- Pacchetti social: rotazione ----------------------------------------------------------------------------------


def test_rotazione_dei_pacchetti(candidates, curator, tmp_path, settings):  # noqa: F811
    settings.SOCIAL_ROOT = tmp_path
    publish_candidate(candidates[0], curator)
    live = Story.objects.get(pk=candidates[0].pk).published_revision_id
    old = time.time() - 40 * 86400
    for name, age in ((str(live), old), ("999998", time.time()), ("999999", old), ("appunti", old)):
        f = tmp_path / name / "it" / "social.zip"
        f.parent.mkdir(parents=True)
        f.write_bytes(b"x" * 10)
        os.utime(f, (age, age))
    result = social.rotate()
    assert result == {"conservati": 2, "rimossi": 1, "byte_liberati": 10}
    assert (
        (tmp_path / str(live)).exists() and (tmp_path / "999998").exists() and (tmp_path / "appunti").exists()
    )
    assert not (tmp_path / "999999").exists()


def test_originale_non_confermabile_senza_registro(registry, curator):
    _fetch("hacker-news", title="LLM AI study", link=SCIENCE)
    story = Story.objects.get(origin_group="Hacker News")
    link = originals.propose(story)[0]
    with pytest.raises(ValueError):
        originals.decide(link, curator, confirm=True)
    assert OriginalLink.objects.get(pk=link.pk).status == "proposta"
