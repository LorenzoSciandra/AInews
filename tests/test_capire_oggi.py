"""Prima consegna della roadmap «Capire l'IA»: Redazione, lettura rapida di «Oggi», dossier per domande.

Casi di collaudo richiesti dal revisore: 0, 1, 3 e 5 storie; una rettifica senza nuovi articoli; una fonte che non
risponde; una bozza privata; una storia delicata completa ma non confermata; un dossier che passa da un annuncio a
una conferma parziale, a una smentita e a una correzione minore, ricostruibile dal lettore.
"""

import html as htmllib
import re
from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from apps.newsroom.models import (
    EditionDay,
    Question,
    QuestionEvidence,
    QuestionReview,
    QuestionVersion,
    Revision,
    Story,
    StoryDocument,
    Topic,
)
from apps.newsroom.preparation import build as build_preparation
from apps.newsroom.questions import (
    QuestionError,
    publish,
    validate_version,
)
from apps.newsroom.questions import start_draft as start_question_draft
from apps.newsroom.readiness import readiness
from apps.newsroom.services import add_evidence_claim, publish_revision, start_draft, validate_revision
from apps.sources.models import Document, DocumentVersion, Source

from .conftest import fill_revision, publish_candidate

pytestmark = pytest.mark.django_db
LANGS = ["", "/en", "/fr", "/es", "/de"]
TITLES = [
    "Un nuovo modello di linguaggio aperto",
    "Un benchmark di matematica con prove verificate",
    "Una norma europea sui sistemi ad alto rischio",
    "Un dataset aperto per la robotica agricola",
    "Uno studio sul lavoro e l'automazione",
]


@pytest.fixture
def offline(registry):
    call_command("ingest_offline", stdout=open("/dev/null", "w"))
    return list(Story.objects.filter(state="candidato", collection="attualita").order_by("pk"))


def _clean(story):
    """Una candidata senza bozza automatica, senza temi delicati e con solidità sufficiente."""
    story.revisions.filter(state__in=["bozza", "in_revisione"]).delete()
    story.topics.remove(*story.topics.filter(sensitive=True))
    Story.objects.filter(pk=story.pk).update(solidity=3)
    story.refresh_from_db()
    return story


def _publish(stories, user, n, **extra):
    # Gruppi di origine diversi: la varietà di «Oggi» (al massimo due per gruppo) non deve nasconderne nessuna.
    for i, s in enumerate(stories[:n]):
        Story.objects.filter(pk=s.pk).update(origin_group=f"gruppo-{i}")
        s.origin_group = f"gruppo-{i}"
    for s, title in zip(stories[:n], TITLES, strict=False):
        publish_candidate(s, user, title=title, importance="evidenza", **extra)
    return TITLES[:n]


def _text(markup: str) -> str:
    """Testo visibile, senza tag (un'etichetta per le tecnologie assistive sostituisce il testo, non lo ripete)."""
    body = markup[markup.index("<body") :]
    body = re.sub(r"<script.*?</script>", " ", body, flags=re.S)
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", "", body)))


def _cover(html: str) -> str:
    return html[html.index('<div class="cover">') : html.index("</main>") if "</main>" in html else None]


# --- Redazione: che cosa blocca ogni proposta --------------------------------------------------------------


def test_bozza_vuota_va_in_da_scrivere_con_link_ai_campi(offline, curator):
    story = _clean(offline[0])
    r = readiness(story)
    assert r["keys"] == ["scrivere"]  # nessuna bozza: si parte da «Prepara la bozza»
    assert r["groups"][0]["items"][0]["action"] == "bozza"
    start_draft(story, curator)
    r = readiness(story)
    item = r["groups"][0]["items"][0]
    assert [f["text"] for f in item["fields"]] == [
        "Cosa è cambiato",
        "Perché conta",
        "Cosa resta incerto",
        "In breve",
        "Capire",
        "Tecnico",
    ]
    assert item["fields"][0]["href"].endswith(f"/storia/{story.pk}/modifica/#id_what_changed")
    assert r["original"]["ok"] and r["queue_age_h"] is not None


def test_storia_delicata_completa_ma_non_confermata(offline, curator):
    story = _clean(offline[0])
    story.topics.add(Topic.objects.get(slug="lavoro-societa"))
    rev = start_draft(story, curator)
    fill_revision(rev)
    rev.claims.all().delete()
    add_evidence_claim(
        rev,
        text="Il laboratorio dichiara 7 miliardi di parametri.",
        kind="dichiarazione",
        version=story.primary_document().current_version,
        locator="primo paragrafo",
    )
    r = readiness(story)
    # Completa ma senza la conferma umana: non è «pronta», e lo dice.
    assert r["keys"] == ["verifica"] and r["human_check"]
    assert "conferma di una persona" in r["groups"][0]["items"][0]["text"]
    assert not validate_revision(rev).ok
    rev.sensitive_checked = True
    rev.save()
    r = readiness(story)
    assert r["keys"] == ["pronta"] and not r["human_check"]


def test_segnalazione_senza_originale(offline, curator):
    story = offline[0]
    hn = Source.objects.get(slug="hacker-news")
    sd = story.story_documents.first()
    Document.objects.filter(pk=sd.document_id).update(source=hn)
    StoryDocument.objects.filter(pk=sd.pk).update(role="contesto")
    r = readiness(story)
    assert "originale" in r["keys"]
    assert "segnalazione" in r["groups"][0]["items"][0]["text"]
    assert r["groups"][0]["items"][0]["href"].endswith("#orig-title")


def test_coda_mostra_gruppi_prerequisiti_e_chiusura_edizione(offline, curator):
    c = Client()
    c.force_login(curator)
    body = htmllib.unescape(c.get("/redazione/").content.decode())
    for text in [
        "Manca l'originale",
        "da scrivere",
        "Dossier di preparazione",
        "AINEWS_ORIGINALS_NETWORK=0",
        "sempre proposte",
        "Chiudi l'edizione di oggi",
    ]:
        assert text.lower() in body.lower(), text
    assert c.post("/redazione/edizione/", {"azione": "chiudi"}).status_code == 302
    assert EditionDay.objects.get().closed_at is not None
    assert "Edizione chiusa" in Client().get("/").content.decode()
    c.post("/redazione/edizione/", {"azione": "riapri"})
    assert "Revisione ancora in corso" in Client().get("/").content.decode()
    # La scheda della storia ha il dossier di preparazione e i blocchi.
    page = c.get(f"/redazione/storia/{offline[0].pk}/").content.decode()
    assert "Che cosa blocca questa storia" in page and "Solo estratto" in page


def test_dossier_di_preparazione_differenze_ed_estratto(offline):
    story = offline[0]
    doc = story.primary_document()
    v1 = doc.current_version
    v2 = DocumentVersion.objects.create(
        document=doc,
        number=v1.number + 1,
        content_hash="h2",
        loose_hash="l2",
        title=v1.title,
        summary=v1.summary + " Il codice è ora su GitHub.",
        metadata={"linked_repos": ["github.com/x/y"]},
    )
    Document.objects.filter(pk=doc.pk).update(current_version=v2)
    prep = build_preparation(story)
    d = prep["docs"][0]
    assert d["diff"]["added"] == ["Il codice è ora su GitHub."]
    assert d["diff"]["meta"][0]["campo"] == "linked_repos"
    assert d["excerpt"]["only_excerpt"] and d["excerpt"]["limit"] > 0
    assert any("solo estratti" in q for q in prep["open_questions"])
    assert prep["paid_services"] is False


# --- «Oggi»: lettura rapida --------------------------------------------------------------------------------


def test_oggi_zero_storie_dice_quello_che_e_successo(offline):
    for prefix in LANGS:
        assert Client().get(prefix + "/").status_code == 200
    body = Client().get("/?finestra=24h").content.decode()
    assert "Nessun nuovo articolo pubblicato nelle ultime 24 ore" in body
    assert "Nessuna novità rilevante" not in body and "<em>rilevante</em>" not in body
    assert "Revisione ancora in corso" in body
    # Nessuna fonte ha ancora risposto nell'acquisizione offline: la raccolta è dichiarata incompleta.
    assert "Raccolta incompleta" in body


@pytest.mark.parametrize("n", [1, 3, 5])
def test_oggi_titoli_una_volta_e_tutte_raggiungibili(offline, curator, n):
    titles = _publish(offline, curator, n)
    html = Client().get("/").content.decode()
    cover = _cover(html)
    text = _text(html)
    for t in titles:
        assert text.count(t) == 1, t  # ogni titolo una volta sola nel testo della pagina
    quick = cover.count('class="quick-item"') + 1
    assert quick == min(n, 3)
    if n == 1:
        assert "Oggi in un minuto" not in cover and "In primo piano" in cover
    else:
        assert f"1/{min(n, 3)}" in cover
    # Le storie oltre le prime tre restano nelle schede.
    assert html.count("data-story-card") >= n
    for s in Story.objects.filter(state="pubblicata", collection="attualita"):
        assert f'href="{s.get_absolute_url()}' in html
    # Fonte, data del fatto distinta dalla pubblicazione, livelli diretti.
    assert "Pubblicato da noi il" in cover and "?livello=capire" in cover and "?livello=tecnico" in cover
    assert "Dichiarato" in cover and "Dubbio aperto" in cover


def test_domanda_del_lettore_e_risposta_dalla_stessa_revisione(offline, curator):
    story = offline[0]
    publish_candidate(
        story,
        curator,
        title=TITLES[0],
        reader_question="Quanti parametri ha il modello?",
        short_answer="Il laboratorio dichiara 7 miliardi di parametri; nessuno li ha ancora misurati.",
        main_limit="Le prestazioni non sono state misurate da terzi.",
    )
    page = Client().get("/").content.decode()
    h1 = re.search(r'<h1 id="lead-title".*?</h1>', page, flags=re.S).group(0)
    assert "Quanti parametri ha il modello?" in _text("<body>" + h1)
    cover = _cover(page)
    assert _text(Client().get("/").content.decode()).count("Un nuovo modello di linguaggio aperto") == 1
    assert "nessuno li ha ancora misurati" in cover
    assert "misurate da terzi" in cover


def test_lettura_rapida_non_inventa_numeri(offline, curator):
    story = offline[0]
    rev = start_draft(story, curator)
    fill_revision(
        rev, short_answer="Il modello ha 70 miliardi di parametri.", reader_question="Quanto è grande"
    )
    errors = " ".join(validate_revision(rev).errors)
    assert "Numeri della lettura rapida assenti" in errors and "70" in errors
    assert "punto interrogativo" in errors


def test_rettifica_senza_nuovi_articoli_resta_in_vista(offline, curator):
    story = offline[0]
    publish_candidate(story, curator, title=TITLES[0])
    old = timezone.now() - timedelta(days=3)
    Story.objects.filter(pk=story.pk).update(last_public_change_at=old)
    Revision.objects.filter(story=story).update(published_at=old)
    assert (
        "Nessun nuovo articolo pubblicato nelle ultime 24 ore"
        in Client().get("/?finestra=24h").content.decode()
    )
    rev = start_draft(story, curator, kind="rettifica")
    fill_revision(
        rev,
        change_summary="Corretto il numero dei parametri.",
        correction_note="Avevamo scritto 7 milioni invece di 7 miliardi.",
    )
    publish_revision(rev, curator, sensitive_ack=True)
    html = Client().get("/").content.decode()
    cover = _cover(html)
    assert "Rettifica" in cover and "7 milioni invece di 7 miliardi" in cover
    # Ed è nell'elenco delle rettifiche prima di tutto il resto del contenuto.
    assert html.index('id="corr-title"') < html.index('id="follow-title"')


def test_bozza_privata_mai_nelle_risposte_pubbliche(offline, curator):
    published = offline[0]
    publish_candidate(published, curator, title=TITLES[0])
    secret = "TITOLO SEGRETO DELLA BOZZA"
    d = start_draft(published, curator)
    fill_revision(d, title=secret, reader_question="DOMANDA SEGRETA?", short_answer="RISPOSTA SEGRETA")
    other = offline[1]
    d2 = start_draft(other, curator)
    fill_revision(d2, title=secret + " 2")
    q = Question.objects.create(slug="domanda-in-bozza", question="DOMANDA DEL DOSSIER IN BOZZA?")
    q.stories.add(published)
    QuestionVersion.objects.create(
        question=q,
        number=1,
        answer="RISPOSTA DEL DOSSIER IN BOZZA",
        main_doubt="x",
        now_known="y",
        verified_on=timezone.localdate(),
    )
    c = Client()
    urls = [
        "/",
        "/?finestra=settimana",
        "/esplora/",
        "/dossier/",
        "/feed.xml",
        "/sitemap.xml",
        "/news-sitemap.xml",
        "/stato.json",
        "/frammenti/novita/",
        f"/storia/{published.slug}/",
        "/rettifiche/",
    ]
    urls += [p + "/" for p in LANGS if p]
    for url in urls:
        body = c.get(url).content.decode()
        for s in ["SEGRETO", "SEGRETA", "IN BOZZA"]:
            assert s not in body, (url, s)
    assert c.get("/domande/domanda-in-bozza/").status_code == 404


# --- Dossier per domande -----------------------------------------------------------------------------------


def _claim(rev, text, kind="dichiarazione", role="primaria", stance="supporta"):
    from apps.newsroom.models import Claim, Evidence

    claim = Claim.objects.create(revision=rev, text=text, kind=kind, order=rev.claims.count() + 1)
    Evidence.objects.create(
        claim=claim,
        document_version=rev.story.primary_document().current_version,
        locator="punto",
        role=role,
        stance=stance,
    )
    return claim


def _new_revision(story, user, kind, **fields):
    rev = start_draft(story, user, kind=kind)
    fill_revision(rev, **fields)
    return rev


def test_dossier_annuncio_conferma_smentita_correzione(offline, curator):
    story = offline[0]
    first = publish_candidate(
        story, curator, title=TITLES[1], claim_text="Il laboratorio dichiara otto prove nuove."
    )
    q = Question.objects.create(slug="quante-prove", question="Quante prove sono state verificate con Lean?")
    q.stories.add(story)
    # 1. Annuncio
    v1 = start_question_draft(
        q,
        curator,
        answer="Non lo sappiamo: il produttore non lo dice.",
        main_doubt="Quali prove.",
        now_known="Otto prove annunciate, verifica non indicata.",
        trigger_revision=first,
    )
    QuestionEvidence.objects.create(version=v1, claim=first.claims.first(), role="prova")
    publish(v1, curator)
    assert Client().get("/domande/quante-prove/").status_code == 200
    # 2. Conferma parziale: una nuova fonte collegata mette il dossier in revisione, la risposta non cambia da sola.
    doc = Document.objects.exclude(story_link__isnull=False).filter(current_version__isnull=False).first()
    StoryDocument.objects.create(story=story, document=doc, role="conferma")
    q.refresh_from_db()
    assert q.needs_review and q.reviews.filter(resolved_at__isnull=True).count() == 1
    assert QuestionReview.objects.get().reason.startswith("Nuova fonte collegata")
    assert Client().get("/domande/quante-prove/").content.decode().count("Non lo sappiamo") >= 1
    upd = _new_revision(story, curator, "sostanziale", change_summary="Tre prove controllate in Lean.")
    c2 = _claim(upd, "Gli autori indicano tre prove controllate in Lean.")
    publish_revision(upd, curator, sensitive_ack=True)
    assert q.reviews.filter(resolved_at__isnull=True).count() == 2
    v2 = start_question_draft(q, curator)
    assert v2.before == v1.now_known  # «prima pensavamo» parte dalla risposta pubblicata
    v2.answer, v2.now_known = "Almeno tre su otto.", "Tre prove in Lean, le altre non indicate."
    v2.change_note = "Gli autori hanno indicato tre prove controllate."
    v2.trigger_revision = upd
    v2.save()
    QuestionEvidence.objects.create(version=v2, claim=c2, role="prova", order=1)
    publish(v2, curator)
    q.refresh_from_db()
    assert not q.needs_review and not q.reviews.filter(resolved_at__isnull=True).exists()
    # 3. Smentita: una rettifica sulla storia collegata.
    corr = _new_revision(
        story,
        curator,
        "rettifica",
        change_summary="Le prove in Lean sono due.",
        correction_note="Una delle tre prove non era completa in Lean.",
    )
    c3 = _claim(corr, "Una delle tre prove non è completa in Lean.")
    publish_revision(corr, curator, sensitive_ack=True)
    assert q.reviews.filter(resolved_at__isnull=True, reason__startswith="Rettifica").exists()
    v3 = start_question_draft(
        q,
        curator,
        answer="Due su otto.",
        now_known="Due prove complete in Lean.",
        before="Tre prove in Lean, le altre non indicate.",
        main_doubt="Le altre sei.",
        change_note="Una prova non era completa.",
        trigger_revision=corr,
    )
    v3.evidence.all().delete()  # la bozza eredita le prove: qui si prova la regola senza
    QuestionEvidence.objects.create(version=v3, claim=c3, role="contesta")
    errors = validate_version(v3)
    assert "Serve almeno una prova" in " ".join(errors)
    QuestionEvidence.objects.create(version=v3, claim=c2, role="prova", order=1)
    publish(v3, curator)
    # 4. Correzione minore.
    minor = _new_revision(story, curator, "minore")
    publish_revision(minor, curator, sensitive_ack=True)
    v4 = start_question_draft(q, curator, minor=True)
    v4.answer = "Due su otto, secondo gli autori."
    v4.save()
    publish(v4, curator)
    # Il lettore ricostruisce come è cambiata la risposta.
    page = Client().get("/domande/quante-prove/").content.decode()
    assert "Due su otto, secondo gli autori." in page
    for text in [
        "Prima pensavamo",
        "Ora sappiamo",
        "Su che cosa si basa",
        "Nessuna risposta pubblicata prima di questa.",
        "Otto prove annunciate, verifica non indicata.",
        "Tre prove in Lean, le altre non indicate.",
        "Gli autori hanno indicato tre prove controllate.",
        "modifica minore",
        "4 versioni pubblicate",
    ]:
        assert text in page, text
    old = Client().get("/domande/quante-prove/?versione=1").content.decode()
    assert "Stai leggendo una risposta superata" in old and "Non lo sappiamo" in old
    assert Client().get("/domande/quante-prove/?versione=9").status_code == 404
    # Versioni pubbliche immutabili.
    v1.refresh_from_db()
    v1.answer = "cambiata"
    with pytest.raises(ValidationError):
        v1.save()
    # Raggiungibile da Esplora, Dossier, dalla storia e da Oggi.
    for url in ["/esplora/", "/dossier/", f"/storia/{story.slug}/", "/"]:
        assert "/domande/quante-prove/" in Client().get(url).content.decode(), url
    assert "/domande/quante-prove/" in Client().get("/sitemap.xml").content.decode()


def test_dossier_rifiuta_prove_da_bozze_esempi_o_storie_scollegate(offline, curator):
    story, other = offline[0], offline[1]
    publish_candidate(story, curator, title=TITLES[0])
    draft = start_draft(other, curator)
    fill_revision(draft)
    bad = _claim(draft, "Affermazione in bozza.")
    q = Question.objects.create(slug="q", question="Domanda?")
    q.stories.add(story)
    v = start_question_draft(q, curator, answer="a", main_doubt="b", now_known="c")
    QuestionEvidence.objects.create(version=v, claim=bad, role="prova")
    errors = " ".join(validate_version(v))
    assert "non pubblicata" in errors and "non collegata" in errors
    with pytest.raises(QuestionError):
        publish(v, curator)
    assert Client().get("/domande/q/").status_code == 404


def test_confronto_tempi_separa_osservato_e_simulato_e_non_lascia_tracce(offline, tmp_path):
    from django.contrib.auth import get_user_model

    out = tmp_path / "tempi.md"
    drafts = Revision.objects.count()
    call_command("tempi_redazione", uscita=str(out), ripetizioni=1, stdout=open("/dev/null", "w"))
    text = out.read_text()
    assert "## Osservato" in text and "## Simulato" in text and "non tempo umano" in text
    assert "nessun tempo umano misurato" in text
    assert not get_user_model().objects.filter(username__startswith="misura").exists()
    assert Revision.objects.count() == drafts  # le pagine aperte nella simulazione non creano bozze
