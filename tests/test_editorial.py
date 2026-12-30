"""Lavoro editoriale: approvazione umana, controlli, immutabilità, rettifiche, unioni, isolamento delle bozze."""

import httpx
import pytest
from django.core.exceptions import ValidationError
from django.test import Client

from apps.newsroom.models import ChangeLog, Claim, PublicationEvent, Revision, Story, StoryDocument
from apps.newsroom.services import (
    EditorialError,
    add_evidence_claim,
    compare_revisions,
    merge_stories,
    publish_revision,
    split_document,
    start_draft,
    undo_merge,
    validate_revision,
)
from apps.sources.ingest import fetch_source

from .conftest import fill_revision, public_resolver, publish_candidate, rss

pytestmark = pytest.mark.django_db
FEED_URL = "https://deepmind.google/blog/rss.xml"


@pytest.fixture
def candidates(source, web):
    web.add(
        FEED_URL,
        httpx.Response(
            200,
            content=rss(
                [
                    {
                        "title": "Alpha: un modello aperto per la chimica",
                        "link": "https://deepmind.google/blog/alpha/",
                        "description": "Pesi pubblicati per un modello di AI.",
                    },
                    {
                        "title": "Beta: previsioni del tempo con le reti neurali",
                        "link": "https://deepmind.google/blog/beta/",
                        "description": "Un sistema di AI per il meteo.",
                    },
                ]
            ),
        ),
    )
    fetch_source(source, transport=web.transport, resolver=public_resolver)
    return list(Story.objects.order_by("pk"))


def test_nessuna_pubblicazione_automatica(candidates, settings):
    assert settings.AINEWS["AUTO_PUBLISH_ENABLED"] is False
    assert all(s.published_revision_id is None for s in candidates)
    assert all(r.state == Revision.State.DRAFT for r in Revision.objects.all())
    assert not Story.objects.public().exists()


def test_la_scheda_automatica_non_supera_i_controlli(candidates):
    rev = candidates[0].revisions.get()
    check = validate_revision(rev)
    assert not check.ok
    assert any("In breve" in e for e in check.errors)


def test_controlli_editoriali(candidates, curator):
    story = candidates[0]
    story.solidity = 1
    story.save()
    rev = start_draft(story, curator)
    fill_revision(rev, in_breve="Troppo corto.")
    errors = " ".join(validate_revision(rev).errors)
    assert "parole" in errors and "Solidità" in errors
    fill_revision(
        rev,
        in_breve=(
            "Il modello ha 13 miliardi di parametri secondo l'annuncio. " * 3
            + "Le cifre sono dichiarate dal produttore e attendono misure indipendenti da parte di altri gruppi."
        ),
    )
    errors = " ".join(validate_revision(rev).errors)
    assert "13" in errors  # numero non presente nei livelli di dettaglio
    fill_revision(rev, what_changed="[DA COMPLETARE]")
    assert "segnaposto" in " ".join(validate_revision(rev).errors)


def test_affermazione_senza_evidenza_bloccata(candidates, curator):
    story = candidates[0]
    story.solidity = 3
    story.save()
    rev = start_draft(story, curator)
    fill_revision(rev)
    rev.claims.all().delete()
    Claim.objects.create(revision=rev, order=1, text="Affermazione senza fonte", kind="fatto")
    with pytest.raises(EditorialError) as info:
        publish_revision(rev, curator, sensitive_ack=True)
    assert any("evidenze" in e for e in info.value.errors)


def test_pubblicazione_crea_eventi_e_rende_immutabile(
    candidates, curator, django_capture_on_commit_callbacks
):
    story = candidates[0]
    with django_capture_on_commit_callbacks(execute=True):
        rev = publish_candidate(story, curator)
    story.refresh_from_db()
    assert story.published_revision_id == rev.pk and story.state == Story.State.PUBLISHED
    assert rev.reviewer == curator and rev.state == Revision.State.PUBLISHED
    events = PublicationEvent.objects.filter(revision=rev)
    assert {e.channel for e in events} == {"sito", "indice", "rss"}
    assert all(e.processed_at for e in events.filter(channel__in=["sito", "indice"]))
    rev.title = "Titolo cambiato di nascosto"
    with pytest.raises(ValidationError):
        rev.save()
    with pytest.raises(EditorialError):
        publish_revision(Revision.objects.get(pk=rev.pk), curator)


def test_tipi_di_affermazione_distinti(candidates, curator):
    story = candidates[0]
    rev = publish_candidate(story, curator)
    draft = start_draft(story, curator, kind=Revision.Kind.SUBSTANTIAL)
    version = story.primary_document().current_version
    for kind in ["dichiarazione", "misura_indipendente", "stima", "scenario"]:
        add_evidence_claim(
            draft, text=f"Affermazione di tipo {kind}", kind=kind, version=version, locator="§1"
        )
    assert set(draft.claims.values_list("kind", flat=True)) >= {
        "dichiarazione",
        "misura_indipendente",
        "stima",
        "scenario",
    }
    warnings = " ".join(validate_revision(draft).warnings)
    assert "misura indipendente" in warnings  # sostenuta solo dalla fonte primaria
    assert rev.claims.count() == 1  # la revisione pubblicata resta com'era


def test_aggiornamento_sostanziale_con_diff_e_storia(candidates, curator):
    story = candidates[0]
    r1 = publish_candidate(story, curator)
    r2 = start_draft(story, curator)
    assert r2.kind == Revision.Kind.SUBSTANTIAL and r2.claims.count() == 1
    fill_revision(
        r2,
        what_changed="Il laboratorio ha aggiunto i dati di addestramento e 7 miliardi restano i parametri.",
    )
    with pytest.raises(EditorialError):
        publish_revision(r2, curator)  # manca «cosa cambia rispetto a prima»
    r2.change_summary = "Aggiunti i dati di addestramento"
    r2.save()
    publish_revision(r2, curator)
    r1.refresh_from_db()
    story.refresh_from_db()
    assert r1.state == Revision.State.SUPERSEDED and story.published_revision_id == r2.pk
    rows = {row["field"]: row for row in compare_revisions(r1, r2)}
    assert rows["what_changed"]["changed"] and "<ins>" in rows["what_changed"]["html"]
    c = Client()
    assert c.get(f"/storia/{story.slug}/revisioni/").status_code == 200
    assert b"Aggiunti i dati di addestramento" in c.get(f"/storia/{story.slug}/confronto/").content


def test_rettifica_conservata_e_visibile(candidates, curator):
    story = candidates[0]
    publish_candidate(story, curator)
    fix = start_draft(story, curator, kind=Revision.Kind.CORRECTION)
    fill_revision(fix, change_summary="Corretta la data")
    with pytest.raises(EditorialError) as info:
        publish_revision(fix, curator)
    assert any("errato" in e for e in info.value.errors)
    fix.correction_note = "Avevamo scritto 1 marzo: la data corretta è 1 aprile."
    fix.save()
    publish_revision(fix, curator)
    c = Client()
    body = c.get("/rettifiche/").content.decode()
    assert "1 aprile" in body
    assert "1 aprile" in c.get(f"/storia/{story.slug}/").content.decode()
    assert Revision.objects.filter(story=story).count() == 2  # la versione sbagliata resta consultabile


def test_unione_annullabile_e_separazione(candidates, curator):
    a, b = candidates
    entry = merge_stories(b, a, curator, "stesso evento")
    b.refresh_from_db()
    assert b.state == Story.State.MERGED and StoryDocument.objects.filter(story=a).count() == 2
    undo_merge(entry, curator)
    b.refresh_from_db()
    assert b.state != Story.State.MERGED and StoryDocument.objects.filter(story=b).count() == 1
    with pytest.raises(EditorialError):
        undo_merge(ChangeLog.objects.get(pk=entry.pk), curator)
    merge_stories(b, a, curator)
    doc = StoryDocument.objects.filter(story=a).exclude(document=a.primary_document()).first().document
    new = split_document(a, doc, curator, "eventi diversi")
    assert new.primary_document() == doc and StoryDocument.objects.filter(story=a).count() == 1


def test_storia_pubblicata_non_si_assorbe(candidates, curator):
    a, b = candidates
    publish_candidate(b, curator)
    with pytest.raises(EditorialError):
        merge_stories(b, a, curator)


def test_bozze_isolate_dal_pubblico(candidates, curator):
    published, draft_story = candidates
    publish_candidate(published, curator)
    start_draft(draft_story, curator)
    c = Client()
    assert c.get(f"/storia/{draft_story.slug}/").status_code == 404
    assert c.get(f"/s/{draft_story.uid}/").status_code == 404
    assert c.get(f"/storia/{draft_story.slug}/revisioni/").status_code == 404
    for url in ["/", "/esplora/?q=previsioni", "/feed.xml", "/sitemap.xml", "/esplora/"]:
        body = c.get(url).content.decode()
        assert "previsioni del tempo" not in body.lower(), url
    assert c.get(f"/storia/{published.slug}/").status_code == 200
    # Anche una nuova bozza di una storia pubblicata resta privata.
    d = start_draft(published, curator)
    fill_revision(d, title="TITOLO SEGRETO DELLA BOZZA")
    assert "TITOLO SEGRETO" not in c.get(f"/storia/{published.slug}/").content.decode()
    assert "TITOLO SEGRETO" not in c.get("/feed.xml").content.decode()


def test_console_riservata(candidates):
    c = Client()
    r = c.get("/redazione/")
    assert r.status_code == 302 and "/redazione/accesso/" in r["Location"]
    assert c.get(f"/redazione/storia/{candidates[0].pk}/anteprima/").status_code == 302
    assert c.post(f"/redazione/storia/{candidates[0].pk}/azione/pubblica/").status_code == 302
    assert not Story.objects.public().exists()


def test_console_protetta_da_csrf(candidates, curator):
    c = Client(enforce_csrf_checks=True)
    c.force_login(curator)
    assert c.post(f"/redazione/storia/{candidates[0].pk}/azione/pubblica/").status_code == 403


def test_accesso_limitato_dopo_tentativi_falliti(curator):
    c = Client()
    for _ in range(5):
        c.post("/redazione/accesso/", {"username": "curatrice", "password": "sbagliata"})
    r = c.post("/redazione/accesso/", {"username": "curatrice", "password": "password-di-prova-lunga"})
    assert "_auth_user_id" not in c.session
    assert r.status_code in {200, 403, 429}


def test_percorso_completo_dalla_console(candidates, curator):
    """Coda → modifica → punteggi → approva → pagina pubblica e RSS."""
    story = candidates[0]
    c = Client()
    r = c.post("/redazione/accesso/", {"username": "curatrice", "password": "password-di-prova-lunga"})
    assert r.status_code == 302
    queue = c.get("/redazione/").content.decode()
    assert "Alpha: un modello aperto per la chimica" in queue
    assert c.get(f"/redazione/storia/{story.pk}/").status_code == 200
    edit = c.get(f"/redazione/storia/{story.pk}/modifica/")
    assert edit.status_code == 200
    rev = story.revisions.get()
    version = story.primary_document().current_version
    claim = rev.claims.get()
    data = {
        "save": "1",
        "kind": "iniziale",
        "title": "Un modello aperto per la chimica",
        "dek": "Pesi scaricabili, prestazioni ancora da misurare",
        "what_changed": "Il laboratorio ha pubblicato i pesi di un modello da 7 miliardi di parametri.",
        "why_it_matters": "Chi fa ricerca può provarlo.",
        "uncertain": "Mancano misure indipendenti.",
        "in_breve": (
            "Il laboratorio ha pubblicato un modello di linguaggio con 7 miliardi di parametri e pesi scaricabili. "
            "Chi fa ricerca in chimica può provarlo sul proprio computer e controllare come si comporta. "
            "Le prestazioni sono per ora dichiarate dal produttore e non ancora misurate in modo indipendente."
        ),
        "capire": "Un modello aperto si può scaricare.",
        "tecnico": "Decoder, 7 miliardi di parametri.",
        "next_step_text": "Leggere l'annuncio",
        "next_step_url": "https://deepmind.google/blog/alpha/",
        "change_summary": "",
        "correction_note": "",
        "chart_key": "",
        "importance": "evidenza",
        "event_date": "2026-12-26",
        "announce": "on",
        "format": "annuncio",
        "evidence_status": "dichiarazione",
        "sector": "",
        "geo": "globale",
        "topics": list(story.topics.values_list("pk", flat=True)),
        "claims-TOTAL_FORMS": "2",
        "claims-INITIAL_FORMS": "1",
        "claims-MIN_NUM_FORMS": "0",
        "claims-MAX_NUM_FORMS": "1000",
        "claims-0-id": str(claim.pk),
        "claims-0-revision": str(rev.pk),
        "claims-0-order": "1",
        "claims-0-text": "Il laboratorio dichiara 7 miliardi di parametri.",
        "claims-0-kind": "dichiarazione",
        "claims-0-value": "",
        "claims-0-unit": "",
        "claims-0-protocol": "",
        "claims-0-document_version": str(version.pk),
        "claims-0-locator": "primo paragrafo",
        "claims-0-evidence_role": "primaria",
        "claims-1-revision": str(rev.pk),
        "claims-1-order": "0",
        "claims-1-text": "",
        "claims-1-kind": "fatto",
    }
    r = c.post(f"/redazione/storia/{story.pk}/modifica/", data)
    if r.status_code != 302:
        ctx = r.context
        pytest.fail(
            f"{ctx['form'].errors} {ctx['meta_form'].errors} {ctx['formset'].errors} {ctx['formset'].non_form_errors()}"
        )
    rev.refresh_from_db()
    assert rev.title == "Un modello aperto per la chimica"
    preview = c.get(f"/redazione/storia/{story.pk}/anteprima/?livello=tecnico")
    assert preview.status_code == 200 and preview["X-Robots-Tag"] == "noindex"
    c.post(
        f"/redazione/storia/{story.pk}/azione/punteggi/",
        {
            "novelty": 3,
            "novelty_why": "Nuovo",
            "solidity": 3,
            "solidity_why": "Fonte primaria",
            "impact": 2,
            "impact_why": "Settoriale",
            "utility": 3,
            "utility_why": "Provabile",
        },
    )
    assert Client().get(f"/storia/{story.slug}/").status_code == 404  # non ancora approvata
    c.post(f"/redazione/storia/{story.pk}/azione/pubblica/", {"sensitive_ack": "1"})
    story.refresh_from_db()
    assert story.published_revision is not None, list(
        c.get(f"/redazione/storia/{story.pk}/").context["messages"]
    )
    public = Client()
    page = public.get(f"/storia/{story.slug}/")
    assert page.status_code == 200 and "Un modello aperto per la chimica" in page.content.decode()
    feed = public.get("/feed.xml").content.decode()
    assert "Un modello aperto per la chimica" in feed and f"/storia/{story.slug}/" in feed
    assert "Un modello aperto per la chimica" in public.get("/").content.decode()
