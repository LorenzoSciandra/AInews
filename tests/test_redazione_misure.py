"""Selezione del giorno, campione dei rinviati ed esclusi con giudizio, misure della redazione."""

from datetime import timedelta

import pytest
import time_machine
from django.test import Client
from django.utils import timezone

from apps.newsroom.models import ChangeLog, SelectionAudit, ShortlistEntry, Story
from apps.newsroom.selection import (
    audit_sample,
    audit_stats,
    daily_shortlist,
    editing_seconds,
    newsroom_metrics,
    opened_token,
    record_verdict,
)
from apps.sources.ingest import fetch_source
from apps.sources.models import Document

from .conftest import publish_candidate, rss

pytestmark = pytest.mark.django_db

NAMES = [
    "Alpha robotica agricola",
    "Beta previsioni meteo",
    "Gamma proteine",
    "Delta traduzione",
    "Epsilon scacchi",
    "Zeta chip",
    "Eta norme europee",
    "Theta scuola",
    "Iota lavoro",
    "Kappa sanità",
    "Lambda energia",
    "Mu clima",
]


def feed(names):
    when = timezone.now() - timedelta(hours=1)
    return rss(
        [
            {
                "title": n,
                "link": f"https://deepmind.google/blog/{i}-{n.split()[0].lower()}/",
                "description": "Un modello di AI.",
                "date": when,
            }
            for i, n in enumerate(names)
        ]
    )


@pytest.fixture
def many(source):
    source.max_candidates_per_run = 12
    source.save()
    fetch_source(source, body_override=feed(NAMES))
    return list(Story.objects.order_by("pk"))


@pytest.fixture
def staff_client(curator):
    c = Client()
    c.force_login(curator)
    return c


def test_selezione_del_giorno_da_5_a_10_con_varieta(many, curator):
    assert len(many) == 12
    for i, s in enumerate(many):
        Story.objects.filter(pk=s.pk).update(origin_group=f"gruppo-{i}")
    # Tre storie della stessa origine: al massimo due entrano, come in Oggi.
    Story.objects.filter(pk__in=[many[0].pk, many[1].pk, many[3].pk]).update(origin_group="stessa-origine")
    # Una rinviata dal curatore resta fuori fino alla data.
    Story.objects.filter(pk=many[2].pk).update(snoozed_until=timezone.now() + timedelta(days=2))
    picked = daily_shortlist(size=10)
    ids = [p["story"].pk for p in picked]
    assert 5 <= len(picked) <= 10
    assert len({many[0].pk, many[1].pk, many[3].pk} & set(ids)) <= 2
    assert many[2].pk not in ids
    assert ShortlistEntry.objects.count() == len(picked)
    # Ripetere nella stessa giornata non duplica le voci; la dimensione resta fra 5 e 10.
    daily_shortlist(size=50)
    assert ShortlistEntry.objects.count() <= 10
    assert len(daily_shortlist(size=1)) == 5
    # Con una sola origine si arriva comunque a 5, dichiarandolo.
    Story.objects.update(origin_group="unica")
    few = daily_shortlist(record=False)
    assert len(few) == 5 and "stessa origine" in few[-1]["reason"]


def test_aggiornamenti_in_testa_alla_selezione(many, curator):
    publish_candidate(many[5], curator)
    Story.objects.filter(pk=many[5].pk).update(needs_attention=True)
    picked = daily_shortlist()
    assert picked[0]["story"].pk == many[5].pk and picked[0]["kind"] == "aggiornamento"


def test_campione_stabile_nel_giorno_e_giudizi(source, curator):
    source.max_candidates_per_run = 2
    source.save()
    fetch_source(source, body_override=feed(NAMES))
    deferred = Document.objects.filter(triage="rinviato")
    assert deferred.count() == 10
    Document.objects.filter(pk__in=list(deferred.values_list("pk", flat=True))[:3]).update(
        triage="escluso", triage_reason="Nessun tema seguito"
    )
    first = [d.pk for d in audit_sample(n=6)]
    assert first == [d.pk for d in audit_sample(n=6)]  # stesso giorno, stesso campione
    kinds = {d.triage for d in audit_sample(n=6)}
    assert kinds == {"rinviato", "escluso"}
    doc = Document.objects.get(pk=first[0])
    record_verdict(doc, "meritava", curator, note="Era una notizia vera", readmit=True)
    doc.refresh_from_db()
    assert doc.triage == "candidato"
    assert doc.story_link.story.state == Story.State.CANDIDATE
    assert doc.pk not in [d.pk for d in audit_sample(n=6)]  # già giudicato
    stats = audit_stats()
    assert stats["total"] == 1
    assert "almeno 8" in " ".join(r["advice"] for r in stats["rows"])


def test_indicazione_sulle_soglie_dopo_otto_giudizi(source, curator):
    source.max_candidates_per_run = 1
    source.save()
    fetch_source(source, body_override=feed(NAMES))
    docs = list(Document.objects.filter(triage="rinviato")[:8])
    for i, d in enumerate(docs):
        record_verdict(d, "meritava" if i < 4 else "giusto", curator)
    row = next(r for r in audit_stats()["rows"] if r["triage"] == "rinviato")
    assert row["rate"] == 50 and "limite di candidati" in row["advice"]


def test_minuti_di_scrittura_misurati_dal_modulo(many, curator, staff_client):
    t0 = timezone.now()
    with time_machine.travel(t0, tick=False) as clock:
        token = opened_token()
        clock.shift(timedelta(minutes=12))
        assert editing_seconds(token) == 12 * 60
        clock.shift(timedelta(hours=3))
        assert editing_seconds(token) == 45 * 60  # tetto per salvataggio
    assert editing_seconds("falso") == 0 and editing_seconds(None) == 0
    story = many[0]
    page = staff_client.get(f"/redazione/storia/{story.pk}/modifica/")
    assert 'name="aperta_il"' in page.content.decode()
    log = ChangeLog(action="bozza_modificata", story=story, details={"secondi": 600})
    log.save()
    publish_candidate(story, curator)
    m = newsroom_metrics()
    assert m["first_count"] == 1 and m["minutes_median"] == 10
    assert m["detect_median_h"] is not None


def test_pagine_della_console_riservate_e_funzionanti(many, curator, staff_client):
    for url in ["/redazione/selezione/", "/redazione/metriche/"]:
        assert Client().get(url).status_code == 302
        assert staff_client.get(url).status_code == 200
    body = staff_client.get("/redazione/").content.decode()
    assert "Selezione del giorno" in body
    doc = Document.objects.filter(triage="candidato").first()
    Document.objects.filter(pk=doc.pk).update(triage="rinviato")
    r = staff_client.post(f"/redazione/selezione/{doc.pk}/giudizio/", {"verdict": "giusto", "note": "ok"})
    assert r.status_code == 302 and SelectionAudit.objects.filter(document=doc, verdict="giusto").exists()
    assert (
        staff_client.post(f"/redazione/selezione/{doc.pk}/giudizio/", {"verdict": "boh"}).status_code == 302
    )
    assert SelectionAudit.objects.count() == 1


def test_riammissione_anche_dei_rinviati(source, staff_client):
    source.max_candidates_per_run = 1
    source.save()
    fetch_source(source, body_override=feed(NAMES[:3]))
    doc = Document.objects.filter(triage="rinviato").first()
    r = staff_client.post(f"/redazione/documenti/{doc.pk}/riammetti/")
    assert r.status_code == 302
    doc.refresh_from_db()
    assert doc.triage == "candidato"
