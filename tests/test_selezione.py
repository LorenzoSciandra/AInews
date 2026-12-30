"""Selezione: archivio iniziale, rinvio per capacità, recupero con tetto giornaliero, scadenza, ricalcolo."""

from datetime import timedelta

import pytest
import time_machine
from django.core.management import call_command
from django.utils import timezone

from apps.newsroom.models import ChangeLog, Story
from apps.sources.ingest import fetch_source
from apps.sources.models import Document, Source

from .conftest import rss

pytestmark = pytest.mark.django_db


def items(titles, days_old=0):
    when = timezone.now() - timedelta(days=days_old, hours=1)
    return [
        {
            "title": t,
            "link": f"https://deepmind.google/blog/{i}-{abs(hash(t)) % 9999}/",
            "description": "Modello di AI.",
            "date": when,
        }
        for i, t in enumerate(titles)
    ]


TITLES = [
    "Alpha robotica agricola",
    "Beta previsioni meteo",
    "Gamma proteine",
    "Delta traduzione",
    "Epsilon scacchi",
]


def test_caricamento_iniziale_vecchio_va_in_archivio(source):
    run = fetch_source(source, body_override=rss(items(TITLES[:2]) + items(TITLES[2:], days_old=30)))
    assert run.diagnostics["candidates"] == 2 and run.diagnostics["archived"] == 3
    archived = Document.objects.filter(triage=Document.Triage.ARCHIVE)
    assert archived.count() == 3 and all("finestra" in d.triage_reason for d in archived)
    assert not Document.objects.filter(triage=Document.Triage.EXCLUDED).exists()


def test_rinviati_recuperati_entro_il_tetto_giornaliero_poi_scadono(source):
    source.max_candidates_per_run = 2
    source.save()
    t0 = timezone.now()
    with time_machine.travel(t0, tick=False) as clock:
        feed = rss(items(TITLES))
        fetch_source(source, body_override=feed)
        assert Story.objects.count() == 2
        assert Document.objects.filter(triage=Document.Triage.DEFERRED).count() == 3
        # Nella stessa giornata il tetto è raggiunto: un altro giro non recupera nulla.
        clock.shift(timedelta(hours=2))
        fetch_source(source, body_override=feed)
        assert Story.objects.count() == 2
        # Il giorno dopo c'è di nuovo posto: entrano i due rinviati con il punteggio più alto.
        clock.shift(timedelta(hours=23))
        run = fetch_source(source, body_override=feed)
        assert run.diagnostics.get("recovered") == 2 and Story.objects.count() == 4
        # Dopo la scadenza l'ultimo rinviato decade, con il motivo scritto.
        clock.shift(timedelta(days=8))
        fetch_source(source, body_override=feed)
        last = Document.objects.get(triage=Document.Triage.EXCLUDED)
        assert "non recuperato" in last.triage_reason


def test_ricalcolo_rispetta_il_lavoro_umano(registry, curator):
    istat = Source.objects.get(slug="istat")
    lab = Source.objects.get(slug="deepmind")
    now = timezone.now()
    # Un vecchio candidato Istat entrato per la preposizione «ai» e un rinvio etichettato come esclusione.
    d1 = Document.objects.create(
        source=istat, external_id="x1", title="Concorso a 54 posti ai servizi", first_seen_at=now
    )
    from apps.sources.models import DocumentVersion

    v1 = DocumentVersion.objects.create(
        document=d1,
        number=1,
        title=d1.title,
        summary="Bando di concorso ai servizi statistici",
        content_hash="h1",
        loose_hash="l1",
    )
    d1.current_version = v1
    d1.save()
    from apps.newsroom.pipeline import create_candidate_story, prescore

    auto = create_candidate_story(d1, v1, istat, [], prescore(d1, v1, istat, []))
    d2 = Document.objects.create(
        source=istat,
        external_id="x2",
        title="Uso dell'intelligenza artificiale nelle imprese",
        first_seen_at=now,
    )
    v2 = DocumentVersion.objects.create(
        document=d2,
        number=1,
        title=d2.title,
        summary="Imprese e intelligenza artificiale",
        content_hash="h2",
        loose_hash="l2",
    )
    d2.current_version = v2
    d2.save()
    touched = create_candidate_story(d2, v2, istat, [], prescore(d2, v2, istat, []))
    ChangeLog.objects.create(action="nota", story=touched, actor=curator)
    d3 = Document.objects.create(
        source=lab,
        external_id="x3",
        title="Altro",
        first_seen_at=now,
        triage="escluso",
        triage_reason="Oltre il limite di 5 candidati per raccolta (punteggio preliminare 40)",
    )
    call_command("ricalcola_selezione", "--prova", stdout=open("/dev/null", "w"))
    auto.refresh_from_db()
    assert auto.state == Story.State.CANDIDATE  # la prova non salva
    call_command("ricalcola_selezione", stdout=open("/dev/null", "w"))
    auto.refresh_from_db()
    touched.refresh_from_db()
    d3.refresh_from_db()
    assert auto.state == Story.State.DISCARDED and "pertinenza" in auto.discard_reason
    assert touched.state == Story.State.CANDIDATE
    assert d3.triage == Document.Triage.DEFERRED
