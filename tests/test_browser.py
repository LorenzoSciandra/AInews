"""Prove nel browser (Chromium via Playwright), telefono e computer. Si eseguono con `pytest -m browser`.

Le schermate restano in docs/schermate/ come documentazione del collaudo.
"""

import os
from pathlib import Path

import pytest
from django.core.management import call_command

os.environ.setdefault(
    "DJANGO_ALLOW_ASYNC_UNSAFE", "true"
)  # Playwright sync usa un loop asyncio nello stesso thread

pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]
SHOTS = Path(__file__).resolve().parent.parent / "docs" / "schermate"
PHONE = {"width": 360, "height": 740}
DESKTOP = {"width": 1280, "height": 860}
AP = "/storia/alphaproof-imo-2024-argento/"
PASSK = "/storia/esempio-sintetico-modello-davvero-migliore/"
NO_EXPLAINER = "/storia/esempio-sintetico-assistenza-clienti/"  # copertina con la curva decorativa
CHART = "[data-stepper]:not(.explainer)"


@pytest.fixture
def site(live_server):
    call_command("bootstrap", stdout=open("/dev/null", "w"))
    call_command("load_demo", stdout=open("/dev/null", "w"))
    call_command("ingest_offline", stdout=open("/dev/null", "w"))
    return live_server.url


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def new_page(browser, viewport, **kw):
    ctx = browser.new_context(viewport=viewport, locale="it-IT", timezone_id="Europe/Rome", **kw)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.errors = errors
    return page


def no_horizontal_scroll(page):
    return page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")


@pytest.mark.parametrize("name,viewport", [("telefono", PHONE), ("computer", DESKTOP)])
def test_pagine_principali_e_schermate(site, browser, name, viewport):
    SHOTS.mkdir(parents=True, exist_ok=True)
    page = new_page(browser, viewport)
    for slug, url in [
        ("oggi", "/"),
        ("storia-alphaproof", AP + "?livello=tecnico"),
        ("esplora", "/esplora/?q=lean"),
        ("impara", "/impara/"),
        ("fonti", "/fonti/"),
        ("rettifiche", "/rettifiche/"),
        ("salvati-vuoto", "/salvati/"),
    ]:
        page.goto(site + url)
        page.wait_for_load_state("networkidle")
        assert no_horizontal_scroll(page), f"{url} scorre in orizzontale su {name}"
        page.screenshot(path=str(SHOTS / f"{name}-{slug}.png"), full_page=True)
    assert not page.errors, page.errors


def test_tastiera_salto_e_livelli(site, browser):
    page = new_page(browser, DESKTOP)
    page.goto(site + AP)
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.classList.contains('skip-link')")
    page.keyboard.press("Enter")
    # Cambio di livello da tastiera: il pannello cambia, l'URL lo ricorda, i dati restano.
    page.focus("[data-depth] [data-level='tecnico']")
    page.keyboard.press("Enter")
    page.wait_for_function("!document.querySelector(\"[data-level-panel='tecnico']\").hidden")
    assert "livello=tecnico" in page.url
    assert page.is_hidden("[data-level-panel='breve']")
    assert "28/42" in page.inner_text("[data-level-panel='tecnico']")
    # Il livello scelto diventa la preferenza per la storia successiva.
    page.goto(site + "/storia/esempio-sintetico-modello-davvero-migliore/")
    assert not page.is_hidden("[data-level-panel='tecnico']")
    focus_visible = page.evaluate(
        "(() => { const a = document.querySelector('[data-level]'); a.focus(); "
        "const s = getComputedStyle(a); return s.outlineStyle !== 'none' || s.boxShadow !== 'none'; })()"
    )
    assert focus_visible


def test_movimento_ridotto_mostra_lo_stato_finale(site, browser):
    page = new_page(browser, DESKTOP, reduced_motion="reduce")
    page.goto(site + AP + "?livello=tecnico")
    steps = page.locator(f"{CHART} [data-step]")
    n = steps.count()
    assert n >= 3
    assert page.locator(f"{CHART} [data-step].on").count() == n  # nessuna animazione: tutto visibile
    page.click(f"{CHART} [data-play]")
    assert page.locator(f"{CHART} [data-step].on").count() == n
    duration = page.evaluate("getComputedStyle(document.querySelector('[data-step]')).transitionDuration")
    assert duration in {"1e-05s", "0.00001s", "0s"}


def test_animazione_a_comando_e_versione_statica(site, browser):
    page = new_page(browser, DESKTOP)
    page.goto(site + AP + "?livello=tecnico")
    assert page.locator(f"{CHART} [data-step].on").count() == 0  # nulla parte da solo
    page.click(f"{CHART} [data-next]")
    assert page.locator(f"{CHART} [data-step].on").count() == 1
    live = page.inner_text(f"{CHART} [data-step-live]")
    assert live.startswith("Passo 1 di")
    assert page.locator("figure[data-stepper] table, [data-stepper] ~ table, table").count() >= 1


def test_zoom_al_200_per_cento(site, browser):
    # 200% di zoom su un desktop 1280 px equivale a una finestra di 640 px CSS.
    page = new_page(browser, {"width": 640, "height": 430})
    for url in ["/", AP + "?livello=tecnico", "/esplora/?tema=matematica", "/impara/"]:
        page.goto(site + url)
        assert no_horizontal_scroll(page), url
    page.screenshot(path=str(SHOTS / "zoom-200-storia.png"), full_page=False)


def test_salvati_e_stato_vuoto(site, browser):
    page = new_page(browser, PHONE)
    page.goto(site + "/salvati/")
    page.wait_for_selector("[data-saved-empty]:not([hidden])")
    page.goto(site + AP)
    page.click("[data-save]")
    page.goto(site + "/salvati/")
    page.wait_for_selector("[data-saved-list] a")
    assert "Olimpiadi" in page.inner_text("[data-saved-list]")


def test_ritorno_alla_ricerca(site, browser):
    page = new_page(browser, DESKTOP)
    page.goto(site + "/esplora/?q=olimpiadi&raccolta=storico")
    page.click("a[data-story-link]")
    page.wait_for_url("**/storia/**")
    back = page.locator("[data-back-to-search]")
    assert back.is_visible()
    back.click()
    page.wait_for_url("**/esplora/**")
    assert "q=olimpiadi" in page.url and "raccolta=storico" in page.url
    assert page.input_value("input[name='q']") == "olimpiadi"


def test_filtri_si_combinano_e_si_tolgono(site, browser):
    page = new_page(browser, DESKTOP)
    page.goto(site + "/esplora/?raccolta=storico&raccolta=sintetico")
    assert page.locator("a[data-story-link]").count() >= 3
    page.goto(site + "/esplora/?raccolta=storico")
    assert page.locator("a[data-story-link]").count() == 1


def test_tema_scuro(site, browser):
    page = new_page(browser, PHONE, color_scheme="dark")
    page.goto(site + AP)
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert bg != "rgb(255, 255, 255)"
    page.screenshot(path=str(SHOTS / "telefono-storia-scuro.png"), full_page=False)


def test_console_di_redazione(site, browser, django_user_model):
    django_user_model.objects.create_user("curatrice", password="password-di-prova-lunga", is_staff=True)
    page = new_page(browser, DESKTOP)
    page.goto(site + "/redazione/")
    page.fill("input[name='username']", "curatrice")
    page.fill("input[name='password']", "password-di-prova-lunga")
    page.keyboard.press("Enter")
    page.wait_for_load_state("networkidle")
    assert "accesso" not in page.url, page.inner_text("main")[:500]
    assert page.locator("table, .queue, [data-queue]").count() >= 1
    page.screenshot(path=str(SHOTS / "redazione-coda.png"), full_page=False)
    assert not page.errors, page.errors


# --- Nuova copertina di Oggi: giorni con zero, una e cinque storie ----------------------------


def _publish_current(n, django_user_model):
    """Pubblica n storie di attualità prese dalle candidate dell'acquisizione offline."""
    from apps.newsroom.models import Story
    from tests.conftest import publish_candidate

    user = django_user_model.objects.create_user("curatore-copertina", password="x" * 20, is_staff=True)
    stories = list(
        Story.objects.filter(state=Story.State.CANDIDATE, collection=Story.Collection.CURRENT).order_by("pk")[
            :n
        ]
    )
    assert len(stories) == n
    titles = [
        "Un nuovo modello di linguaggio aperto",
        "Un benchmark di matematica con prove verificate",
        "Una norma europea sui sistemi ad alto rischio",
        "Un dataset aperto per la robotica agricola",
        "Uno studio sul lavoro e l'automazione",
    ]
    for s, title in zip(stories, titles, strict=False):
        publish_candidate(s, user, title=title, importance="evidenza")
    return titles[:n]


def _source_top(page):
    return page.evaluate(
        "(() => { const a = document.querySelector('.hero-meta a[rel=noopener]');"
        " return a ? a.getBoundingClientRect().top + scrollY : -1; })()"
    )


@pytest.mark.parametrize("n", [0, 1, 5])
@pytest.mark.parametrize(
    "name,viewport", [("telefono", {"width": 390, "height": 844}), ("computer", DESKTOP)]
)
def test_copertina_con_zero_una_cinque_storie(site, browser, django_user_model, n, name, viewport):
    titles = _publish_current(n, django_user_model) if n else []
    page = new_page(browser, viewport)
    page.goto(site + "/")
    page.wait_for_load_state("networkidle")
    assert no_horizontal_scroll(page)
    # La copertura parziale (fonti mai controllate nell'acquisizione offline) resta visibile.
    assert "copertura parziale" in page.inner_text(".cover-date").lower()
    assert page.locator("#copertura .notice").is_visible()
    if n == 0:
        # Nessuna novità: resta l'archivio, dichiarato come tale; il periodo scelto a mano dice che è vuoto.
        assert "Nessuna nuova storia" in page.inner_text(".weekly-info")
        assert "Dall'archivio" in page.inner_text(".hero .key")
        page.goto(site + "/?finestra=24h")
        assert "Nessun nuovo articolo pubblicato" in page.inner_text("h1")
        assert page.locator("[data-figure]").count() == 0
        assert page.locator("#study-title").is_visible()
    else:
        assert page.locator("h1").count() == 1
        hero = page.inner_text(".hero h1")
        assert hero in titles
        page.wait_for_selector("[data-figure][data-render-ms]")
        assert page.locator(".inside-cols").is_visible()
        others = page.locator(
            ".quick-list .quick-item, section[aria-labelledby=also-title] .front-card,"
            " section[aria-labelledby=rest-title] .card"
        ).count()
        assert others - page.locator(".still").count() == n - 1
        assert page.locator(".hero .still").count() == 0
        if name == "telefono":
            # La fonte arriva prima della figura, entro il primo schermo.
            assert 0 < _source_top(page) < 560, _source_top(page)
            assert (
                page.locator(".cta").bounding_box()["y"] < page.locator("[data-figure]").bounding_box()["y"]
            )
    page.screenshot(path=str(SHOTS / f"{name}-oggi-{n}-storie.png"), full_page=True)
    assert not page.errors, page.errors


def test_copertina_figura_livelli_e_tema_scuro(site, browser, django_user_model):
    _publish_current(1, django_user_model)
    page = new_page(browser, DESKTOP, color_scheme="dark")
    page.goto(site + "/")
    fig = page.wait_for_selector("[data-figure][data-render-ms]")
    first_ms = int(fig.get_attribute("data-render-ms"))
    assert first_ms < 2000, first_ms
    before = page.evaluate("document.querySelector('[data-figure] canvas').toDataURL()")
    page.click("[data-rotate]")
    page.wait_for_function(
        "(b) => document.querySelector('[data-figure] canvas').toDataURL() !== b", arg=before
    )
    # Nessuna animazione automatica: senza comandi il disegno resta fermo.
    still = page.evaluate("document.querySelector('[data-figure] canvas').toDataURL()")
    page.wait_for_timeout(600)
    assert page.evaluate("document.querySelector('[data-figure] canvas').toDataURL()") == still
    # Livelli in copertina: cambia il testo senza ricaricare, l'URL ricorda la scelta.
    page.click(".inside [data-level='capire']")
    page.wait_for_function("!document.querySelector(\".inside [data-level-panel='capire']\").hidden")
    assert page.is_hidden(".inside [data-level-panel='breve']")
    assert "livello=capire" in page.url
    assert "livello=capire" in page.get_attribute(".hero h1 a", "href")
    # Tema scuro: la superficie di lettura si scurisce, la copertina resta blu notte.
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert bg not in {"rgb(248, 248, 245)", "rgb(255, 255, 255)"}
    page.screenshot(path=str(SHOTS / "computer-oggi-scuro.png"), full_page=False)
    # Salva dalla copertina.
    page.click(".hero [data-save]")
    assert page.get_attribute(".hero [data-save]", "aria-pressed") == "true"
    # Zoom al 200%: nessuno scorrimento orizzontale.
    page.set_viewport_size({"width": 640, "height": 430})
    assert no_horizontal_scroll(page)
    assert not page.errors, page.errors


def test_copertina_da_tastiera(site, browser, django_user_model):
    _publish_current(1, django_user_model)
    page = new_page(browser, DESKTOP)
    page.goto(site + "/")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.classList.contains('skip-link')")
    page.focus(".inside [data-level='tecnico']")
    page.keyboard.press("Enter")
    page.wait_for_function("!document.querySelector(\".inside [data-level-panel='tecnico']\").hidden")
    page.focus("[data-rotate]")
    page.keyboard.press("Enter")
    assert not page.errors, page.errors


def test_lavagna_traccia_pausa_e_lettura(site, browser, django_user_model):
    _publish_current(1, django_user_model)
    page = new_page(browser, DESKTOP, reduced_motion="no-preference")
    page.goto(site + "/")
    page.wait_for_selector("[data-figure][data-render-ms]")
    page.click("[data-trace]")
    page.wait_for_selector("[data-arc]:not([aria-valuetext='0% della curva'])")
    page.click("[data-trace]")
    position = page.input_value("[data-arc]")
    page.wait_for_timeout(150)
    assert 0 < int(position) < 1000 and page.input_value("[data-arc]") == position
    page.focus("[data-arc]")
    page.keyboard.press("Home")
    assert page.input_value("[data-arc]") == "0"
    page.click("[data-explain]")
    assert page.is_visible("#curve-notes")
    page.click("[data-theme-toggle]")
    assert page.get_attribute("html", "data-theme") == "light"
    page.click(".hero h1 a")
    page.wait_for_selector("[data-figure][data-render-ms]")
    assert page.get_attribute("html", "data-theme") == "light"
    assert not page.errors, page.errors


def test_lavagna_a_passi_con_movimento_ridotto(site, browser):
    page = new_page(browser, PHONE, reduced_motion="reduce")
    page.goto(site + NO_EXPLAINER)
    page.wait_for_selector("[data-figure][data-render-ms]")
    page.click("[data-trace]")
    assert page.input_value("[data-arc]") == "83"
    page.wait_for_timeout(250)
    assert page.input_value("[data-arc]") == "83"
    page.click("[data-trace]")
    assert page.input_value("[data-arc]") == "167"
    page.click("[data-explain]")
    assert no_horizontal_scroll(page)
    assert not page.errors, page.errors


# --- Spiegazioni visive della notizia -------------------------------------------------------------


@pytest.mark.parametrize("name,viewport", [("telefono", PHONE), ("computer", DESKTOP)])
def test_spiegazione_visiva_a_passi(site, browser, name, viewport):
    page = new_page(browser, viewport, reduced_motion="no-preference")
    page.goto(site + PASSK)
    fig = ".cover .explainer"
    page.wait_for_selector(f"{fig}:not(.static)")
    # Parte completa: chi non tocca nulla vede subito la figura intera e la conclusione.
    assert page.inner_text(f"{fig} [data-step-count]") == "4 / 4"
    assert page.locator(f"{fig} [data-step-part]:not(.on)").count() == 0
    assert "dentro il margine" in page.inner_text(f"{fig} [data-step][aria-current=step]")
    assert page.locator("[data-figure]").count() == 0
    # Etichette leggibili anche sul telefono: testo HTML, non testo rimpicciolito dentro un'immagine.
    size = page.evaluate(f"parseFloat(getComputedStyle(document.querySelector('{fig} .ex-label')).fontSize)")
    assert size >= 13, size
    assert no_horizontal_scroll(page)
    page.screenshot(path=str(SHOTS / f"{name}-spiegazione-completa.png"), full_page=False)
    # Dall'inizio, poi un passo alla volta: le parti successive restano in ombra.
    page.click(f"{fig} [data-reset]")
    assert page.inner_text(f"{fig} [data-step-count]") == "1 / 4"
    assert page.locator(f"{fig} .ex-row.on").count() == 1
    page.click(f"{fig} [data-next]")
    assert page.locator(f"{fig} .ex-row.on:not(.ex-scale)").count() == 2
    assert page.inner_text(f"{fig} [data-step-live]").startswith("Passo 2 di 4: Il confronto")
    page.click(f"{fig} [data-next]")
    assert page.locator(f"{fig} .ex-err.on").count() == 2
    assert page.locator(f"{fig} .ex-gapmark.on").count() == 0
    # Riproduzione a comando, interrompibile.
    page.click(f"{fig} [data-play]")
    assert page.inner_text(f"{fig} [data-play]") == "Ferma"
    page.click(f"{fig} [data-play]")
    assert page.inner_text(f"{fig} [data-play]") == "Rivedi passo per passo"
    page.screenshot(path=str(SHOTS / f"{name}-spiegazione-passo.png"), full_page=False)
    assert not page.errors, page.errors


def test_spiegazione_visiva_senza_animazioni(site, browser):
    page = new_page(browser, PHONE, reduced_motion="reduce")
    page.goto(site + AP)
    fig = ".cover .explainer"
    page.wait_for_selector(f"{fig}:not(.static)")
    page.click(f"{fig} [data-play]")
    assert page.locator(f"{fig} [data-step-part]:not(.on)").count() == 0
    assert "sotto la soglia" in page.inner_text(f"{fig} [data-step][aria-current=step]")
    # Senza JavaScript la figura è completa e tutti i passi sono scritti.
    ctx = browser.new_context(viewport=PHONE, java_script_enabled=False)
    static = ctx.new_page()
    static.goto(site + AP)
    assert static.locator(".explainer.static").count() == 1
    assert static.locator(".explainer .ex-steps li").count() == 3
    assert static.is_hidden(".explainer [data-step-controls]")
    ctx.close()
    assert not page.errors, page.errors


def test_copertina_di_oggi_con_spiegazione(site, browser, django_user_model):
    from apps.newsroom.models import Story
    from tests.conftest import publish_candidate

    user = django_user_model.objects.create_user("direttrice", password="x" * 20, is_staff=True)
    story = (
        Story.objects.filter(state=Story.State.CANDIDATE, collection=Story.Collection.CURRENT)
        .order_by("pk")
        .first()
    )
    publish_candidate(
        story,
        user,
        importance="evidenza",
        explainer="tipo: meccanismo\ntitolo: Che cosa si può fare da oggi\npasso: Pesi pubblicati | Il modello si scarica"
        "\npasso: Prova locale | Si esegue sul proprio computer\npasso: Misura di terzi | Manca ancora",
    )
    page = new_page(browser, {"width": 390, "height": 844})
    page.goto(site + "/")
    page.wait_for_selector(".cover .explainer:not(.static)")
    assert page.locator("[data-figure]").count() == 0
    # La fonte resta prima della figura, nel primo schermo.
    assert 0 < _source_top(page) < 560, _source_top(page)
    assert page.locator(".cta").bounding_box()["y"] < page.locator(".cover .explainer").bounding_box()["y"]
    assert no_horizontal_scroll(page)
    page.screenshot(path=str(SHOTS / "telefono-oggi-spiegazione.png"), full_page=True)
    assert not page.errors, page.errors


def test_lingua_browser_e_scelta_esplicita(browser, site):
    ctx = browser.new_context(viewport=PHONE, locale="de-DE", java_script_enabled=False)
    page = ctx.new_page()
    page.goto(site + "/")
    assert page.url == site + "/de/"
    page.goto(site + "/de" + AP + "?livello=tecnico")
    page.locator(".locale-picker summary").click()
    page.locator('.locale-picker button[value="fr"]').click()
    assert page.url == site + "/fr" + AP + "?livello=tecnico"
    assert page.locator("html").get_attribute("lang") == "fr"
    page.goto(site + "/")
    assert page.url == site + "/fr/"
    ctx.close()


def test_telefono_multilingue(browser, site):
    ctx = browser.new_context(viewport=PHONE, locale="fr-CA")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    for lang in ["fr", "en", "es", "de"]:
        page.goto(site + "/" + lang + AP)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert page.locator(".locale-picker button").count() == 5
        page.locator('[data-level="tecnico"]').first.click()
        assert page.locator('[data-level-panel="tecnico"]').first.is_visible()
    page.goto(site + "/de/impara/")
    assert page.locator(".locale-picker button").count() == 5
    assert not errors
    ctx.close()


def test_ripasso_e_lettura_ingrandita(site, browser):
    page = new_page(browser, PHONE, reduced_motion="reduce")
    page.goto(site + AP)
    assert page.locator(".recall details").count() == 3
    page.locator(".recall summary").first.focus()
    page.keyboard.press("Enter")
    assert page.locator(".recall details p").first.is_visible()
    page.click("[data-reader] button")
    assert page.locator("[data-reader] button").get_attribute("aria-pressed") == "true"
    assert no_horizontal_scroll(page)
    page.click("[data-reader] button")
    assert no_horizontal_scroll(page) and not page.errors
    page.close()


def test_ripasso_nei_salvati_dopo_un_giorno(site, browser):
    page = new_page(browser, PHONE)
    page.goto(site + AP)
    page.click("[data-save]")
    page.goto(site + "/salvati/")
    page.click("[data-review] summary")
    page.click("[data-repeat]")
    assert page.is_visible("[data-review-set]")
    page.reload()
    page.wait_for_selector("[data-review]")
    assert page.is_hidden("[data-review-due]")
    page.evaluate("""() => {
        const key = 'ainews:reviewDue';
        const times = JSON.parse(localStorage.getItem(key));
        times[Object.keys(times)[0]].at -= 86401000;
        localStorage.setItem(key,JSON.stringify(times));
    }""")
    page.reload()
    page.wait_for_selector("[data-review-due]")
    assert no_horizontal_scroll(page)
    page.close()


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP])
def test_tema_chiaro_su_testata_copertina_e_articolo(site, browser, viewport):
    page = new_page(browser, viewport, color_scheme="dark")
    page.goto(site + "/")
    page.click("[data-theme-toggle]")
    for url in ("/", AP, "/esplora/"):
        page.goto(site + url)
        assert page.get_attribute("html", "data-theme") == "light"
        assert no_horizontal_scroll(page)
        for element in ["body", ".site-header"] + ([] if url == "/esplora/" else [".cover"]):
            colors = page.locator(element).first.evaluate(r"""node => {
              const style=getComputedStyle(node)
              return [style.backgroundColor,style.color].map(c=>c.match(/\d+/g).map(Number))
            }""")
            bg, fg = colors
            assert min(bg[:3]) > 200 and max(fg[:3]) < 100
    page.click("[data-theme-toggle]")
    page.reload()
    assert page.get_attribute("html", "data-theme") == "dark"
    assert not page.errors
    page.context.close()
