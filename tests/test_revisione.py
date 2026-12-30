"""I sei difetti segnalati dalla revisione del 26/12/2026 (docs/revisione/), come prove permanenti.

Le asserzioni sono quelle del revisore: descrivono il comportamento desiderato.
"""

import pytest
import time_machine
from django.core.management import call_command
from django.forms.models import model_to_dict

from apps.newsroom.forms import StoryMetaForm
from apps.newsroom.models import ClusterSuggestion, Story, UpdateSignal
from apps.newsroom.services import publish_revision, start_draft
from apps.sources.ingest import fetch_source
from apps.sources.models import Document

from .conftest import publish_candidate, rss
from .test_editorial import candidates  # noqa: F401

pytestmark = pytest.mark.django_db


def test_metadati_della_bozza_restano_privati(candidates, curator, client):  # noqa: F811
    s = candidates[0]
    publish_candidate(s, curator)
    s.refresh_from_db()
    draft = start_draft(s, curator)
    data = model_to_dict(s, fields=StoryMetaForm.Meta.fields)
    data["evidence_status"] = "ritrattato"
    form = StoryMetaForm(data, instance=s)
    assert form.is_valid(), form.errors
    form.save()
    assert draft.state == "bozza"
    assert "Ritrattato o smentito" not in client.get(s.get_absolute_url()).content.decode()
    # Il valore proposto resta nella bozza e diventa pubblico solo con l'approvazione.
    draft.refresh_from_db()
    assert draft.meta["evidence_status"] == "ritrattato"
    s.refresh_from_db()
    assert s.evidence_status != "ritrattato"
    from .conftest import fill_revision

    fill_revision(draft, change_summary="La fonte ha ritirato l'annuncio")
    publish_revision(draft, curator, sensitive_ack=True)
    assert "Ritrattato o smentito" in client.get(s.get_absolute_url()).content.decode()


def test_edizione_passata_non_cambia_con_gli_aggiornamenti(candidates, curator, client):  # noqa: F811
    s = candidates[0]
    with time_machine.travel("2026-03-01 10:00:00+01:00"):
        publish_candidate(s, curator)
    old = client.get("/edizione/2026-03-01/").content.decode()
    assert s.slug in old
    with time_machine.travel("2026-03-02 10:00:00+01:00"):
        r = start_draft(s, curator)
        r.change_summary = "nuova versione"
        r.save()
        publish_revision(r, curator, sensitive_ack=True)
    assert s.slug in client.get("/edizione/2026-03-01/").content.decode()
    assert s.slug in client.get("/edizione/2026-03-02/").content.decode()


def test_rettifica_sintetica_fuori_dall_attualita(client):
    call_command("bootstrap", stdout=open("/dev/null", "w"))
    call_command("load_demo", stdout=open("/dev/null", "w"))
    assert "esempio-sintetico-rettifica-data" not in client.get("/").content.decode()
    assert "esempio-sintetico-rettifica-data" not in client.get("/?finestra=settimana").content.decode()


def test_rinviato_per_capacita_rientra_quando_cambia(source):
    source.max_candidates_per_run = 1
    source.save()

    def entry(key, suffix):
        return {
            "title": key + suffix,
            "link": "https://deepmind.google/blog/" + key + "/",
            "description": "AI model announcement " + suffix,
        }

    fetch_source(source, body_override=rss([entry("a", "1"), entry("b", "1")]))
    doc = Document.objects.get(triage=Document.Triage.DEFERRED)
    assert doc.triage_reason.startswith("Oltre il limite")
    key = doc.title[0]
    fetch_source(source, body_override=rss([entry(key, " nuova versione, benchmark e release")]))
    doc.refresh_from_db()
    assert doc.current_version.number == 2
    assert doc.triage != "escluso"
    assert doc.triage == Document.Triage.CANDIDATE


def test_riferimento_comune_non_e_lo_stesso_evento(source):
    articles = [
        {
            "title": title,
            "link": f"https://deepmind.google/blog/{i}/",
            "description": f'{description} <a href="https://example.org/datasets/vision">Dataset di riferimento</a>',
        }
        for i, (title, description) in enumerate(
            [
                ("Robot per la raccolta delle mele", "Una prova sul campo di un robot agricolo."),
                ("Nuovo studio sulla qualità delle foto", "Un algoritmo ricostruisce fotografie sfocate."),
            ]
        )
    ]
    fetch_source(source, body_override=rss(articles))
    docs = Document.objects.filter(source=source)
    assert docs.count() == 2
    assert len({doc.story_link.story_id for doc in docs}) == 2
    # Il legame resta visibile alla redazione come suggerimento, non come fusione.
    assert ClusterSuggestion.objects.filter(reason__icontains="stesso documento").exists()


def test_link_al_codice_senza_cambio_di_testo(source, curator):
    item = {
        "title": "Nuovo modello per la traduzione",
        "link": "https://deepmind.google/blog/translate/",
        "description": "Strumenti per la traduzione. Codice",
    }
    fetch_source(source, body_override=rss([item]))
    s = Story.objects.get()
    publish_candidate(s, curator)
    item["description"] = (
        'Strumenti per la traduzione. <a href="https://github.com/esempio/traduzione">Codice</a>'
    )
    fetch_source(source, body_override=rss([item]))
    assert UpdateSignal.objects.filter(story=s, kind="link_codice", resolved_at__isnull=True).exists()
    fetch_source(source, body_override=rss([item]))  # una seconda acquisizione identica non duplica
    assert UpdateSignal.objects.filter(story=s, kind="link_codice").count() == 1
    s.refresh_from_db()
    assert s.needs_attention
