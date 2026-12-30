"""Spiegazioni visive specifiche di ogni storia: formato, calcolo, coerenza dei numeri, pagina, assistente."""

import pytest
from django.core.management import call_command
from django.test import Client

from apps.newsroom.assistant import draft_with_assistant
from apps.newsroom.models import Story
from apps.newsroom.services import EditorialError, publish_revision, start_draft, validate_revision
from apps.public.explainers import build, parse

from .conftest import publish_candidate
from .test_assistente import FakeClient, answer
from .test_editorial import candidates  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db

PASSK = """tipo: benchmark
titolo: Nove punti di scarto bastano?
misura: risposte corrette su 100
scala: 0-100
problemi: 100
valore: Modello A | 72 | 1 tentativo
valore: Modello B | 81 | 5 tentativi"""

MECCANISMO = """tipo: meccanismo
titolo: Dal rilascio alla prova sul proprio computer
passo: Pesi pubblicati | Il laboratorio rende scaricabile il modello
passo: Prova locale | Chi sviluppa lo esegue sul proprio computer
passo: Misura indipendente | Altri gruppi confrontano i risultati dichiarati
ciclo: 3 -> 2 | Se i numeri non tornano si riprova con altre impostazioni"""


def test_formato_errori_in_italiano():
    assert parse("") == (None, [])
    _, errors = parse("tipo: grafico\nriga senza due punti")
    assert any("Riga 2" in e for e in errors)
    assert any("tipo: benchmark" in e for e in errors) and any("titolo" in e for e in errors)
    _, errors = parse("tipo: prova\ntitolo: x\npasso: A | testo\npasso: B | fatto | testo")
    assert any("ogni passo indica lo stato" in e for e in errors)
    _, errors = parse("tipo: prova\ntitolo: x\npasso: A | forse | t\npasso: B | fatto | t")
    assert any("stato «forse»" in e for e in errors)
    _, errors = parse("tipo: meccanismo\ntitolo: x\npasso: A | t\npasso: B | t\nciclo: 5 -> 1 | t")
    assert any("non esistono" in e for e in errors)
    _, errors = parse("tipo: benchmark\ntitolo: x\nproblemi: 100\nvalore: A | 50")
    assert any("scala" in e for e in errors)


def test_benchmark_dice_se_lo_scarto_supera_il_caso():
    ex = build(PASSK)
    verdict = ex["steps"][-1]["text"]
    # Con 100 problemi: SE(0,72) ≈ 4,49, SE(0,81) ≈ 3,92, margine 2·√(SE₁²+SE₂²) ≈ 11,9 > 9.
    assert "dentro il margine del caso (circa 11,9)" in verdict
    assert "non è alla pari" in verdict
    assert ex["computed"] and ex["rows"][0]["err"][0] < 72 < ex["rows"][0]["err"][1]
    big = build(PASSK.replace("problemi: 100", "problemi: 2000").replace("| 1 tentativo", "| 5 tentativi"))
    assert "supera il margine" in big["steps"][-1]["text"] and "alla pari" not in big["steps"][-1]["text"]
    blind = build(PASSK.replace("problemi: 100\n", ""))
    assert "non si può stimare" in blind["steps"][-1]["text"] and not blind["computed"]
    soglia = build("tipo: benchmark\ntitolo: x\nscala: 0-42\nvalore: Sistema | 28\nsoglia: Oro | 29")
    assert "Il risultato di Sistema è 1 sotto la soglia «Oro»" in soglia["steps"][-1]["text"]
    assert soglia["marks"][0]["pct"] == pytest.approx(69.05, abs=0.01)


def test_numeri_non_sostenuti_bloccano_la_pubblicazione(candidates, curator):  # noqa: F811
    story = candidates[0]
    publish_candidate(story, curator)
    rev = start_draft(story, curator, kind="minore")
    rev.explainer = "tipo: benchmark\ntitolo: Quanto è grande?\nvalore: Parametri | 70"
    rev.change_summary = "Aggiunta la spiegazione visiva"
    rev.save()
    errors = validate_revision(rev, sensitive_ack=True).errors
    assert any("numeri non sostenuti" in e and "70" in e for e in errors)
    rev.explainer = (
        "tipo: benchmark\ntitolo: Quanto è grande?\nmisura: miliardi di parametri\nvalore: Parametri | 7"
    )
    rev.save()
    assert validate_revision(rev, sensitive_ack=True).ok
    rev.explainer = "tipo: prova\ntitolo: x\npasso: A | t"
    rev.save()
    assert any(
        "Spiegazione visiva: Servono da 2" in e for e in validate_revision(rev, sensitive_ack=True).errors
    )
    with pytest.raises(EditorialError):
        publish_revision(rev, curator, sensitive_ack=True)


def test_copertina_mostra_la_spiegazione_della_notizia(candidates, curator):  # noqa: F811
    story = candidates[0]
    publish_candidate(story, curator, explainer=MECCANISMO)
    c = Client()
    page = c.get(story.get_absolute_url()).content.decode()
    assert 'class="explainer ex-meccanismo compact static"' in page
    assert "Dal rilascio alla prova sul proprio computer" in page
    assert "Si torna a «Prova locale»" in page
    assert "data-figure" not in page  # la curva decorativa lascia il posto alla spiegazione
    home = c.get("/").content.decode()
    assert "ex-meccanismo" in home and "data-figure" not in home
    other = candidates[1]
    publish_candidate(other, curator, title="Un secondo modello aperto")
    assert "data-figure" in c.get(other.get_absolute_url()).content.decode()


def test_demo_benchmark_e_storico_con_soglia(registry):
    call_command("load_demo", stdout=open("/dev/null", "w"))
    c = Client()
    passk = Story.objects.get(slug="esempio-sintetico-modello-davvero-migliore")
    page = c.get(passk.get_absolute_url()).content.decode()
    assert "Nove punti di scarto bastano?" in page and "Calcolo indicativo della redazione" in page
    assert "scarto 9 · margine ±11,9" in page
    ap = c.get(Story.objects.get(slug="alphaproof-imo-2024-argento").get_absolute_url()).content.decode()
    assert "Quanto mancava all&#x27;oro?" in ap and "soglia «Oro»: 29" in ap


def test_assistente_propone_solo_spiegazioni_sostenute(candidates, curator):  # noqa: F811
    story = candidates[0]
    good = "tipo: meccanismo\ntitolo: Che cosa cambia\npasso: Pesi | Pubblicati\npasso: Prove | Da fare"
    report = draft_with_assistant(story, curator, client=FakeClient(answer(explainer=good)))
    report.revision.refresh_from_db()
    assert report.revision.explainer == good and report.explainer == good
    story2 = candidates[1]
    bad = "tipo: benchmark\ntitolo: Il migliore\nvalore: Alpha | 97\nvalore: Altri | 60"
    report = draft_with_assistant(story2, curator, client=FakeClient(answer(explainer=bad)))
    report.revision.refresh_from_db()
    assert report.revision.explainer == ""
    assert "97" in report.explainer_dropped and "60" in report.explainer_dropped
