"""Lato pubblico: Oggi e le sue finestre, livelli, filtri nell'URL, ricerca, demo, RSS, sicurezza delle risposte."""

from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
import time_machine
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from apps.newsroom.models import Revision, Story
from apps.newsroom.services import publish_revision, start_draft
from apps.public.search import StoryFilters
from apps.public.today import day_bounds, rome_today
from apps.sources.ingest import fetch_source

from .conftest import fill_revision, public_resolver, publish_candidate, rss

pytestmark = pytest.mark.django_db
FEED_URL = "https://deepmind.google/blog/rss.xml"


@pytest.fixture
def demo(registry):
    call_command("load_demo", stdout=open("/dev/null", "w"))


def make_story(source, web, curator, title, slug_hint, **overrides):
    web.add(
        FEED_URL,
        httpx.Response(
            200,
            content=rss(
                [
                    {
                        "title": title,
                        "link": f"https://deepmind.google/blog/{slug_hint}/",
                        "description": "Un modello di AI.",
                    }
                ]
            ),
        ),
    )
    fetch_source(source, transport=web.transport, resolver=public_resolver)
    story = Story.objects.get(
        story_documents__document__canonical_url=f"https://deepmind.google/blog/{slug_hint}/"
    )
    publish_candidate(story, curator, title=title, **overrides)
    story.refresh_from_db()
    return story


# --- Tempo: finestra di 24 ore, cambio di giorno, ora legale -------------------------------


def test_giorni_di_calendario_a_roma_con_cambio_ora():
    assert day_bounds(date(2026, 3, 29))[1] - day_bounds(date(2026, 3, 29))[0] == timedelta(hours=23)
    assert day_bounds(date(2026, 10, 25))[1] - day_bounds(date(2026, 10, 25))[0] == timedelta(hours=25)
    assert day_bounds(date(2026, 12, 26))[0] == datetime(2026, 12, 25, 23, 0, tzinfo=UTC)
    # 23:30 UTC del 26 dicembre è già il 27 a Roma.
    assert rome_today(datetime(2026, 12, 26, 23, 30, tzinfo=UTC)) == date(2026, 12, 27)


def test_oggi_mostra_le_ultime_24_ore_e_non_ricicla(source, web, curator):
    t0 = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
    with time_machine.travel(t0, tick=False) as clock:
        old = make_story(source, web, curator, "Vecchia notizia sul modello Alpha", "alpha")
        clock.move_to(t0 + timedelta(hours=20))
        new = make_story(source, web, curator, "Nuova notizia sul sistema Beta", "beta")
        c = Client()
        home = c.get("/").content.decode()
        assert old.published_revision.title in home and new.published_revision.title in home
        clock.move_to(t0 + timedelta(hours=25))
        home = c.get("/").content.decode()
        assert "Vecchia notizia" not in home
        assert "Nuova notizia sul sistema Beta" in home
        week = c.get("/?finestra=settimana").content.decode()
        assert "Vecchia notizia" in week
        # Una modifica minore non riporta la vecchia storia in prima pagina.
        minor = start_draft(old, curator, kind=Revision.Kind.MINOR)
        fill_revision(minor, title="Vecchia notizia sul modello Alpha", dek="refuso corretto")
        publish_revision(minor, curator)
        assert "Vecchia notizia" not in c.get("/").content.decode()
        # Un aggiornamento sostanziale sì, ed è segnalato come tale.
        sub = start_draft(old, curator, kind=Revision.Kind.SUBSTANTIAL)
        fill_revision(
            sub,
            title="Vecchia notizia sul modello Alpha",
            change_summary="Pubblicati i risultati indipendenti",
        )
        publish_revision(sub, curator)
        assert "Vecchia notizia" in c.get("/").content.decode()


def test_edizione_del_giorno_precedente(source, web, curator):
    with time_machine.travel(datetime(2026, 12, 25, 22, 30, tzinfo=UTC), tick=False) as clock:  # 23:30 a Roma
        make_story(source, web, curator, "Annuncio di Natale sul modello Gamma", "gamma")
        clock.move_to(datetime(2026, 12, 26, 10, 0, tzinfo=UTC))
        c = Client()
        assert "Annuncio di Natale" in c.get("/edizione/2026-12-25/").content.decode()
        assert "Annuncio di Natale" not in c.get("/edizione/2026-12-26/").content.decode()
        assert c.get("/edizione/non-una-data/").status_code == 404


def test_dall_ultima_visita(source, web, curator):
    t0 = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
    with time_machine.travel(t0, tick=False) as clock:
        letta = make_story(source, web, curator, "Storia già letta sul modello Delta", "delta")
        clock.shift(timedelta(hours=3))
        visita = timezone.now()
        clock.shift(timedelta(hours=2))
        make_story(source, web, curator, "Novità arrivata dopo la visita: Epsilon", "epsilon")
        fix = start_draft(letta, curator, kind=Revision.Kind.CORRECTION)
        fill_revision(
            fix,
            title="Storia già letta sul modello Delta",
            change_summary="Corretto il numero",
            correction_note="Il numero di parametri era sbagliato.",
        )
        publish_revision(fix, curator)
        c = Client()
        frag = c.get("/frammenti/novita/", {"dal": visita.isoformat(), "letti": f"{letta.uid}:1"})
        body = frag.content.decode()
        assert frag["Cache-Control"] == "no-store"
        assert "Epsilon" in body and "Delta" in body
        assert "rettifica" in body.lower() or "corrett" in body.lower()
        clock.shift(timedelta(minutes=1))
        empty = c.get("/frammenti/novita/", {"dal": timezone.now().isoformat()}).content.decode()
        assert "Epsilon" not in empty


# --- Livelli, filtri, ricerca -----------------------------------------------------------


def test_tre_livelli_e_preferenza_nell_url(demo):
    story = Story.objects.get(slug="alphaproof-imo-2024-argento")
    c = Client()
    for level in ["breve", "capire", "tecnico"]:
        body = c.get(f"/storia/{story.slug}/?livello={level}").content.decode()
        assert f'data-level-panel="{level}" hidden' not in body and f'data-level-panel="{level}"' in body
    tecnico = c.get(f"/storia/{story.slug}/?livello=tecnico").content.decode()
    assert "28/42" in tecnico
    assert c.get(f"/storia/{story.slug}/?livello=<script>").status_code == 200


def test_filtri_combinabili_nell_url():
    from django.http import QueryDict

    f = StoryFilters(QueryDict("tema=matematica&tema=lavoro-societa&formato=paper&codice=1&q=lean"))
    assert f.multi["tema"] == ["matematica", "lavoro-societa"] and f.flags["codice"]
    url = f.url()
    again = StoryFilters(QueryDict(url.split("?", 1)[1]))
    assert again.params() == f.params()
    assert "lavoro-societa" not in f.without("tema", "lavoro-societa")
    assert "matematica" in f.without("tema", "lavoro-societa")


def test_filtri_or_dentro_and_fra(demo):
    c = Client()
    both = c.get("/esplora/?raccolta=storico&raccolta=sintetico").content.decode()
    only_hist = c.get("/esplora/?raccolta=storico").content.decode()
    assert "Olimpiadi di matematica 2024" in both and "modello B batte il modello A" in both
    assert "Olimpiadi di matematica 2024" in only_hist and "modello B batte il modello A" not in only_hist
    fmt = Story.objects.get(slug="alphaproof-imo-2024-argento").format
    other = "paper" if fmt != "paper" else "annuncio"
    assert (
        "Olimpiadi di matematica 2024" in c.get(f"/esplora/?raccolta=storico&formato={fmt}").content.decode()
    )
    assert (
        "Olimpiadi di matematica 2024"
        not in c.get(f"/esplora/?raccolta=storico&formato={other}").content.decode()
    )


def test_ricerca_lavoro_trova_storia_e_risorsa_gratuita_in_italiano(demo):
    c = Client()
    body = c.get("/esplora/?q=lavoro").content.decode()
    assert "assistenza" in body.lower()
    learn = c.get("/impara/?costo=gratuito&lingua=it").content.decode()
    assert "Elements of AI" in learn


def test_ricerca_con_sinonimi_e_identificativi(demo):
    c = Client()
    assert "Olimpiadi di matematica 2024" in c.get("/esplora/?q=olimpiadi").content.decode()
    assert "Olimpiadi di matematica 2024" in c.get("/esplora/?q=IMO").content.decode()
    assert "Olimpiadi di matematica 2024" in c.get("/esplora/?q=AlphaProof").content.decode()
    assert "Nessun" in c.get("/esplora/?q=zzzzqqqq").content.decode()


def test_ritorno_alla_ricerca_conserva_i_filtri(demo):
    c = Client()
    story = Story.objects.get(slug="alphaproof-imo-2024-argento")
    back = "/esplora/?q=lean&tema=matematica"
    body = c.get(f"/storia/{story.slug}/", {"da": back}).content.decode()
    assert "/esplora/?q=lean&amp;tema=matematica" in body
    for bad in ["https://evil.example/", "//evil.example/", "/\\evil.example/"]:
        evil = c.get(f"/storia/{story.slug}/", {"da": bad}).content.decode()
        assert 'href="https://evil.example' not in evil and 'href="//evil.example' not in evil
        assert 'href="/\\evil' not in evil


# --- Demo: archivio separato, AlphaProof, pass@k ---------------------------------------------


def test_demo_separata_dall_attualita(demo):
    assert not Story.objects.current_affairs().exists()
    c = Client()
    # Senza attualità la prima pagina mostra al massimo storie vere dell'archivio, con etichetta e anno.
    home = c.get("/").content.decode()
    assert "Esempio sintetico" not in home
    assert "Dall'archivio" in home and "Nessuna nuova storia nelle ultime 24 ore" in home
    assert "Olimpiadi di matematica 2024" not in c.get("/?finestra=settimana").content.decode()
    feed = c.get("/feed.xml").content.decode()
    assert "Olimpiadi" not in feed and "Esempio sintetico" not in feed
    page = c.get("/storia/esempio-sintetico-modello-davvero-migliore/").content.decode()
    assert "Esempio sintetico di test" in page


def test_infografica_alphaproof_accessibile_con_fonti(demo):
    body = Client().get("/storia/alphaproof-imo-2024-argento/?livello=tecnico").content.decode()
    assert "<table" in body and "28" in body and "29" in body
    assert "deepmind.google" in body
    assert "Fonti" in body and "stepper" in body


def test_passk_mostra_il_protocollo(demo):
    story = Story.objects.filter(
        collection="sintetico", published_revision__chart_key="passk-confronto"
    ).first()
    assert story is not None
    body = Client().get(story.get_absolute_url() + "?livello=tecnico").content.decode()
    assert "Protocollo:" in body and "tentativ" in body


def test_storia_sospesa_non_pubblica(demo):
    assert not Story.objects.public().filter(state=Story.State.SUSPENDED).exists()
    s = Story.objects.get(state=Story.State.SUSPENDED)
    assert Client().get(f"/storia/{s.slug}/").status_code == 404


def test_purge_demo_ripulisce(demo):
    call_command("purge_demo", stdout=open("/dev/null", "w"))
    assert not Story.objects.filter(collection__in=["storico", "sintetico"]).exists()


# --- Pagine, stati vuoti, intestazioni ---------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "/",
        "/?finestra=settimana",
        "/esplora/",
        "/dossier/",
        "/impara/",
        "/salvati/",
        "/preferenze/",
        "/fonti/",
        "/rettifiche/",
        "/feed.xml",
        "/robots.txt",
        "/sitemap.xml",
        "/stato.json",
        "/frammenti/storie/?ids=",
    ],
)
def test_pagine_vuote_rispondono(registry, url):
    r = Client().get(url)
    assert r.status_code == 200


def test_stati_vuoti_spiegati(registry):
    c = Client()
    assert "Nessun" in c.get("/").content.decode() or "nessun" in c.get("/").content.decode()
    assert "Salvati" in c.get("/salvati/").content.decode()


def test_intestazioni_di_sicurezza(registry):
    r = Client().get("/")
    csp = r["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    assert r["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in csp


def test_nessuno_stile_o_script_inline(demo):
    import json
    import re

    for url in ["/", "/storia/alphaproof-imo-2024-argento/", "/esplora/", "/impara/", "/fonti/"]:
        body = Client().get(url).content.decode()
        # I soli blocchi senza src ammessi sono dati JSON validi, mai codice eseguibile.
        blocks = re.findall(r"<script(?![^>]*\bsrc=)([^>]*)>(.*?)</script>", body, re.S | re.I)
        assert blocks
        for attrs, raw in blocks:
            assert attrs.strip() in {
                'type="application/ld+json"',
                'id="client-i18n" type="application/json"',
            }, url
            assert isinstance(json.loads(raw), dict)
            assert "<" not in raw
        assert " style=" not in body, url
        assert not re.search(r"\son[a-z]+=", body), url


def test_fonti_e_metodo_mostra_registro_e_eccezione(registry):
    body = Client().get("/fonti/").content.decode()
    assert "arXiv" in body and "AgID" in body and "Istat" in body and "The Conversation" in body
    assert "Eccezione a robots.txt" in body


def test_rss_distingue_i_tipi_di_revisione(source, web, curator):
    story = make_story(source, web, curator, "Modello Zeta per la traduzione", "zeta")
    fix = start_draft(story, curator, kind=Revision.Kind.CORRECTION)
    fill_revision(
        fix,
        title="Modello Zeta per la traduzione",
        change_summary="Corretta la lingua",
        correction_note="Avevamo indicato la lingua sbagliata.",
    )
    publish_revision(fix, curator)
    feed = Client().get("/feed.xml").content.decode()
    assert "Rettifica" in feed or "rettifica" in feed


def test_stato_json_senza_dettagli_sensibili(registry):
    data = Client().get("/stato.json").json()
    text = str(data).lower()
    assert "password" not in text and "secret" not in text


def test_pagina_corta_si_completa_con_i_percorsi(client, db):
    """Con meno storie del minimo la pagina propone ciò che non invecchia, non notizie deboli."""
    from apps.library.models import LearningPath

    LearningPath.objects.create(slug="prova", title="Percorso di prova", goal="Capire", audience="Tutti")
    page = client.get("/").content.decode()
    assert "Percorso di prova" in page and 'id="paths-title"' in page
    assert "Percorso di prova" not in client.get("/?finestra=24h").content.decode()


def test_in_breve_non_ripete_le_tre_schede():
    from apps.newsroom.models import Revision

    rev = Revision(what_changed="Uno.", why_it_matters="Due.", uncertain="Tre.", in_breve="Uno. Due.  Tre.")
    assert rev.brief_repeats_cards
    rev.in_breve = "Un riassunto diverso."
    assert not rev.brief_repeats_cards
