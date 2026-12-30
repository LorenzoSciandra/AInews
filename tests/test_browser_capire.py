"""Lettura rapida di «Oggi», dossier per domande e selezione in Redazione, nel browser.

Telefono a 360 px, testo al 200%, tastiera, JavaScript spento. Dati di prova creati nel database di test:
la pubblicazione del dossier qui è simulata, non è una decisione del curatore sul sito reale.
"""

import pytest
from django.core.management import call_command
from django.utils import timezone

from .test_browser import DESKTOP, PHONE, SHOTS, browser, new_page, no_horizontal_scroll  # noqa: F401

pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]
OUT = SHOTS / "capire"


@pytest.fixture
def site(live_server):
    call_command("bootstrap", stdout=open("/dev/null", "w"))
    call_command("ingest_offline", stdout=open("/dev/null", "w"))
    return live_server.url


@pytest.fixture
def scene(site, django_user_model):
    """Tre storie pubblicate (la prima con la domanda del lettore) e un dossier per domanda pubblicato."""
    from apps.newsroom.models import Question, QuestionEvidence, Story
    from apps.newsroom.questions import publish, start_draft
    from tests.conftest import publish_candidate

    user = django_user_model.objects.create_user("curatore-prova", password="x" * 20, is_staff=True)
    stories = list(Story.objects.filter(state="candidato", collection="attualita").order_by("pk")[:3])
    for i, s in enumerate(stories):
        Story.objects.filter(pk=s.pk).update(origin_group=f"gruppo-{i}", interest=2)
        s.origin_group, s.interest = f"gruppo-{i}", 2
    # A parità di punteggio va in primo piano la pubblicazione più recente: la storia con la domanda.
    publish_candidate(
        stories[1], user, title="Una norma europea sui sistemi ad alto rischio", importance="evidenza"
    )
    publish_candidate(
        stories[2], user, title="Un dataset aperto per la robotica agricola", importance="evidenza"
    )
    first = publish_candidate(
        stories[0],
        user,
        title="Un benchmark di matematica con prove verificate",
        importance="evidenza",
        claim_text="Il laboratorio dichiara 7 miliardi di parametri.",
        reader_question="Quante delle prove sono state verificate da terzi?",
        short_answer="Nessuna verifica esterna è indicata: il laboratorio dichiara 7 miliardi di parametri e i risultati.",
        main_limit="Il numero delle verifiche indipendenti è sconosciuto, non zero.",
    )
    from apps.library.models import LearningPath

    q = Question.objects.create(
        slug="quante-prove-verificate",
        question="Quante prove sono state verificate con Lean?",
        learn_label="Come funziona una verifica formale?",
        learning_path=LearningPath.objects.get(slug="primi-passi-con-lean"),
    )
    q.stories.add(stories[0])
    v = start_draft(
        q,
        user,
        answer="Non lo sappiamo: il produttore indica due metodi di verifica, esperti o Lean 4, senza dire "
        "quale valga per ciascun risultato. Il numero resta sconosciuto, non zero.",
        main_doubt="Quali risultati hanno una prova controllata in Lean.",
        now_known="Due metodi dichiarati.",
        trigger_revision=first,
        verified_on=timezone.localdate(),
        next_check="Cercare i file Lean pubblicati.",
    )
    QuestionEvidence.objects.create(version=v, claim=first.claims.first(), role="prova")
    publish(v, user)
    return {"user": user, "question": q}


def test_oggi_rapida_telefono_360_testo_200_e_tastiera(site, scene, browser):  # noqa: F811
    OUT.mkdir(parents=True, exist_ok=True)
    page = new_page(browser, PHONE)
    page.goto(site + "/")
    page.wait_for_load_state("networkidle")
    assert no_horizontal_scroll(page)
    # Le tre novità arrivano prima dell'approfondimento della prima.
    deep = page.locator("#lettura").bounding_box()["y"]
    assert page.locator(".quick-item").count() == 2
    for box in [
        page.locator(".hero h1").bounding_box(),
        *[b.bounding_box() for b in page.locator(".quick-item").all()],
    ]:
        assert box["y"] < deep
    assert "Quante delle prove sono state verificate da terzi?" in page.inner_text(".hero h1")
    assert page.locator(".hero .ev-dichiarato").is_visible() and page.locator(".hero .ev-dubbio").is_visible()
    assert page.locator(".hero .follow-q").count() == 1
    page.screenshot(path=str(OUT / "telefono-oggi-rapida.png"), full_page=True)
    # Testo al 200%: niente scorrimento orizzontale, nulla di nascosto.
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    page.wait_for_timeout(200)
    wide = page.evaluate(
        "[...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right >"
        " document.documentElement.clientWidth + 1).slice(0, 8).map(e => e.tagName + '.' + e.className + '<' + e.parentElement.className + '<' + e.parentElement.parentElement.className + ' '"
        " + Math.round(e.getBoundingClientRect().right))"
    )
    wide.append(page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]"))
    wide += page.evaluate(
        "[...document.querySelector('main').querySelectorAll('*')].filter(e => {const r = e.getBoundingClientRect();"
        " return r.right > 361 || r.width > 361}).slice(0, 10).map(e => e.tagName + '.' + e.className + ' '"
        " + Math.round(e.getBoundingClientRect().right) + ' ' + getComputedStyle(e).position)"
    )
    wide += page.evaluate(
        "[...document.querySelectorAll('body *')].filter(e => e.scrollWidth > e.clientWidth + 1 &&"
        " getComputedStyle(e).overflowX === 'visible').slice(0, 14).map(e => e.tagName + '.' + e.className + ' '"
        " + e.scrollWidth + '/' + e.clientWidth)"
    )
    assert no_horizontal_scroll(page), " | ".join(map(str, wide))
    page.screenshot(path=str(OUT / "telefono-oggi-rapida-testo-200.png"), full_page=False)
    page.evaluate("document.documentElement.style.fontSize = ''")
    # Tastiera: i livelli di ogni voce si raggiungono con Tab e si aprono con Invio.
    page.focus(".quick-item .quick-levels a[href*='livello=capire']")
    page.keyboard.press("Enter")
    page.wait_for_url("**livello=capire**")
    assert not page.errors, page.errors


def test_oggi_rapida_e_dossier_senza_javascript(site, scene, browser):  # noqa: F811
    page = new_page(browser, PHONE, java_script_enabled=False)
    page.goto(site + "/")
    assert page.locator(".quick-item").count() == 2 and page.locator(".hero .quick-answer").is_visible()
    page.click(".hero .follow-q")
    page.wait_for_url("**/domande/quante-prove-verificate/")
    assert "la risposta di oggi" in page.inner_text("main").lower()
    assert "sconosciuto, non zero" in page.inner_text(".answer-box")
    assert no_horizontal_scroll(page)
    page.screenshot(path=str(OUT / "telefono-dossier-senza-js.png"), full_page=True)


def test_dossier_computer_e_telefono(site, scene, browser):  # noqa: F811
    for name, viewport in [("telefono", PHONE), ("computer", DESKTOP)]:
        page = new_page(browser, viewport)
        page.goto(site + "/domande/quante-prove-verificate/")
        assert no_horizontal_scroll(page)
        for text in ["Su che cosa si basa", "Come è cambiata la risposta", "Prima pensavamo", "Ora sappiamo"]:
            assert text in page.inner_text("main"), text
        page.screenshot(path=str(OUT / f"{name}-dossier.png"), full_page=True)
        assert not page.errors, page.errors


def test_redazione_selezione_con_blocchi(site, scene, browser):  # noqa: F811
    page = new_page(browser, DESKTOP)
    page.goto(site + "/redazione/accesso/")
    page.fill("input[name=username]", "curatore-prova")
    page.fill("input[name=password]", "x" * 20)
    page.click("button[type=submit]")
    page.wait_for_url("**/redazione/")
    assert page.locator(".ready-item").count() >= 1
    assert "Da scrivere" in page.inner_text(".shortlist")
    page.locator(".ready-item a[href*='#id_']").first.click()
    page.wait_for_url("**/modifica/**")
    assert page.evaluate("location.hash").startswith("#id_")
    page.go_back()
    page.screenshot(path=str(OUT / "computer-redazione-selezione.png"), full_page=False)
    page.set_viewport_size(PHONE)
    assert no_horizontal_scroll(page)
    page.screenshot(path=str(OUT / "telefono-redazione-selezione.png"), full_page=False)
    assert not page.errors, page.errors
