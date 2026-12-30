"""La scrivania: fa lavorare gli agenti in ordine e decide che cosa succede alla bozza.

Livello 1: ogni storia pronta aspetta una persona. Livello 2: esce da sola se non è delicata, non è contestata e ha
superato tutti i controlli. Un tema delicato, un dubbio o un errore portano sempre in Redazione, mai sul sito.
Per intervenire: pausa generale, sospensione della singola storia, rettifica. Una storia toccata da una persona non
viene più modificata dagli agenti.
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import DatabaseError, transaction
from django.utils import timezone

from ..interest import LEAD_MIN
from ..models import AGENTS_MARKER, AgentRun, ChangeLog, EditionDay, Evidence, Revision, Story, StoryDocument
from ..services import EditorialError, add_evidence_claim, publish_revision, validate_revision
from . import confirm, critic, figure, scout, writer
from .engine import BadAnswer, EngineUnavailable, open_engine, status
from .material import collect

log = logging.getLogger("ainews.agenti")
A = AgentRun.Agent
END = AgentRun.Outcome
MAX_VERSIONS = 4  # la prima e al massimo tre riparazioni, ciascuna su campi diversi


class Stop(Exception):
    """La storia non prosegue: il motivo resta scritto nel registro dei passaggi."""


class Cycle:
    """Un giro di lavoro, con il registro dei passaggi e il rinnovo della prenotazione dell'attività."""

    def __init__(self, engine_name: str, keep_alive=None):
        self.id, self.engine, self.keep_alive = uuid.uuid4(), engine_name, keep_alive

    def step(self, agent, fn, *, story=None, describe=lambda r: "", details=lambda r: {}):
        started = time.monotonic()
        if self.keep_alive:
            self.keep_alive()
        try:
            result = fn()
        except EngineUnavailable as exc:
            self.note(agent, str(exc), story=story, outcome=END.ERROR, seconds=time.monotonic() - started)
            raise
        self.note(
            agent,
            describe(result),
            story=story,
            seconds=time.monotonic() - started,
            details=details(result),
        )
        return result

    def note(self, agent, summary, *, story=None, revision=None, outcome=END.OK, seconds=0.0, details=None):
        details = {**(details or {}), **({"regole": critic.VERSION} if agent == A.DESK else {})}
        return AgentRun.objects.create(
            cycle=self.id,
            agent=agent,
            story=story,
            revision=revision,
            outcome=outcome,
            engine=self.engine if agent != A.DESK else "regole",
            summary=summary[:400],
            details=details,
            seconds=round(seconds, 1),
        )


class NoText(Stop):
    """L'originale non si legge o non spetta agli agenti: nessun lavoro del modello, quindi non è un tentativo."""


def page_is_short(now) -> bool:
    from apps.public.today import home_selection

    return len(home_selection(now)["front"]) < settings.AINEWS["MIN_TODAY_STORIES"]


def _compose_brief(draft: dict) -> str:
    """«In breve» nella misura giusta: se il modello sbaglia lunghezza si usano le sue tre frasi già controllate."""
    text = draft["in_breve"]
    if 40 <= len(text.split()) <= 110:
        return text
    return " ".join(dict.fromkeys([draft["cosa_cambia"], draft["perche_conta"], draft["incerto"]]))


def locator_for(quote: str) -> str:
    """Citazione tra virgolette nello spazio del campo: se è lunga si ferma a una parola intera e lo mostra."""
    room = Evidence._meta.get_field("locator").max_length - 2
    if len(quote) > room:
        quote = quote[: room - 2].rsplit(" ", 1)[0].rstrip(" ,;:") + " …"
    return f"«{quote}»"


@transaction.atomic
def save_draft(story, version, draft, facts, drawing, relations, *, own=False) -> Revision:
    """Scrive la bozza. Se nel frattempo una persona ha aperto la storia, ci si ferma."""
    story = Story.objects.select_for_update().get(pk=story.pk)
    if not scout.available(story, own=own):
        raise Stop("Nel frattempo la storia è cambiata: decide una persona")
    rev = story.revisions.select_for_update().get()
    doc = version.document
    rev.title = draft["titolo"][:300]
    rev.dek = draft["risposta"][:400]
    rev.reader_question = draft["domanda"]
    rev.short_answer = draft["risposta"]
    rev.what_changed = draft["cosa_cambia"]
    rev.why_it_matters = draft["perche_conta"]
    rev.uncertain = draft["incerto"]
    rev.main_limit = draft["limite"]
    rev.in_breve = _compose_brief(draft)
    rev.capire = "\n\n".join(draft["capire"])
    rev.tecnico = "\n\n".join(draft["tecnico"])
    rev.explainer = drawing["text"]
    rev.next_step_text = f"Leggi l'originale su {doc.source.publisher}"[:300]
    rev.next_step_url = doc.canonical_url
    rev.importance = "evidenza" if story.interest > LEAD_MIN else "tematico"
    rev.generated_by = AGENTS_MARKER
    rev.clean_fields()
    rev.save()
    rev.claims.all().delete()
    for f in facts:
        add_evidence_claim(
            rev, text=f["text"], kind="dichiarazione", version=version, locator=locator_for(f["quote"])
        )
    for c in drawing["claims"]:
        add_evidence_claim(
            rev,
            text=c["text"],
            kind="dichiarazione",
            version=version,
            locator=locator_for(c["quote"]),
            value=c["value"][:80],
        )
    roles = {
        "conferma": "conferma",
        "contesta": "contestazione",
        "ripresa": "ripresa",
        "contesto": "contesto",
    }
    for r in relations["relations"]:
        # Un documento appartiene a una sola storia: chi ne ha già una resta dov'è.
        StoryDocument.objects.get_or_create(
            document_id=r["documento"],
            defaults={
                "story": story,
                "role": roles[r["relazione"]],
                "note": (f"Agente Riscontri: «{r['citazione']}»" if r["citazione"] else "Agente Riscontri")[
                    :300
                ],
            },
        )
    return rev


def _write_and_check(cycle, engine, item, story, material) -> tuple[dict, list[dict], dict]:
    """Redattore e Critico: si scrive una volta, poi si riparano i soli campi respinti, ciascuno una volta.

    Le regole fisse non si trattano: un campo che le viola anche dopo la riparazione ferma la storia. Se invece resta
    soltanto un dubbio del modello, la bozza arriva a una persona con quel dubbio scritto accanto: non può uscire da sola.
    """
    doc = item["doc"]
    start = writer.prefix(doc, material)
    declared = story.evidence_status in {"dichiarazione", "preprint", "stima", "scenario"}
    found = cycle.step(
        A.WRITER,
        lambda: writer.facts(engine, start, material),
        story=story,
        describe=lambda r: f"{len(r)} fatti, ciascuno legato a una frase della fonte",
        details=lambda r: {"fatti": r},
    )
    source = f"{material.text} {material.publisher} {material.date}"
    found = [f for f in found if not critic.problems_in(f["text"], source)]
    if len(found) < 3:
        raise Stop("Meno di tre fatti dimostrabili con una frase della fonte")
    draft = cycle.step(
        A.WRITER,
        lambda: writer.write(engine, start, found),
        story=story,
        describe=lambda r: f"Versione 1: «{r['titolo'][:120]}»",
        details=lambda r: {"testo": r},
    )
    doubtful, before, removed, repaired = None, {}, [], set()
    for version in range(1, MAX_VERSIONS + 1):
        notes, draft = critic.rules(draft, material, declared=declared)
        broken = bool(notes)  # regola fissa violata, non un dubbio
        if not notes:
            verdict = cycle.step(
                A.CRITIC,
                lambda d=draft, k=dict(before): critic.judge(
                    engine, start, writer.SYSTEM, d, material, cycle.keep_alive, k
                ),
                story=story,
                describe=lambda r: f"{r['checked'] - len(r['bad'])} frasi sostenute su {r['checked']}",
                details=lambda r: r,
            )
            draft, notes = critic.prune(draft, verdict["bad"])
            before |= dict.fromkeys(verdict["good"]) | {b["testo"]: b for b in verdict["bad"]}
            removed += [b for b in verdict["bad"] if b["campo"] not in critic.CORE]
            verdict = {**verdict, "removed": removed, "doubts": notes}
            if not notes:
                return draft, found, verdict
            if not critic.too_short(draft):  # un testo troppo ridotto dai tagli non è una bozza utile
                doubtful = (draft, found, verdict)
        cycle.note(
            A.CRITIC,
            f"Versione {version} respinta: {notes[0]}",
            story=story,
            outcome=END.STOP,
            details={"note": notes},
        )
        faults = critic.faults(notes)
        todo = {f: why for f, why in faults.items() if f not in repaired}
        if not todo or (broken and len(todo) < len(faults)) or version == MAX_VERSIONS:
            break
        repaired |= set(todo)
        draft = cycle.step(
            A.WRITER,
            lambda d=draft, x=todo: writer.repair(engine, start, found, d, x),
            story=story,
            describe=lambda r, x=todo: "Corretti soltanto i campi respinti: " + ", ".join(x),
            details=lambda r: {"testo": r},
        )
    if doubtful:
        return doubtful
    raise Stop("Il Critico ha respinto il testo anche dopo le correzioni: " + notes[0])


def work(cycle, engine, item: dict, now) -> dict:
    """Una storia, dall'originale alla decisione."""
    doc = item["doc"]
    version = doc.current_version
    material = collect(doc, version)
    if material is None:
        raise NoText("La fonte offre troppo poco testo per una spiegazione onesta")
    if word := scout.off_limits(material.text):
        raise NoText(f"Tema riservato a una persona («{word}»): gli agenti non scrivono")
    risky = scout.delicate(version.title, material.text, item["topics"])
    story = item["story"] = scout.claim_story(item)
    start = writer.prefix(doc, material)
    relations = cycle.step(
        A.CONFIRM,
        lambda: confirm.check(engine, start, writer.SYSTEM, doc, material),
        story=story,
        describe=lambda r: (
            f"{r['examined']} documenti vicini esaminati, {r['independent']} conferme indipendenti"
            + (", una contestazione" if r["contested"] else "")
        ),
        details=lambda r: r,
    )
    draft, facts, verdict = _write_and_check(cycle, engine, item, story, material)
    drawing = {"text": "", "claims": []}
    try:
        drawing = cycle.step(
            A.FIGURE,
            lambda: figure.draw(
                engine, start, writer.SYSTEM, material, f"{draft['titolo']}. {draft['risposta']}"
            ),
            story=story,
            describe=lambda r: r["why"][0].upper() + r["why"][1:],
            details=lambda r: {"figura": r["text"], "scartate": r.get("dropped", [])},
        )
    except BadAnswer:
        pass  # una figura mancata non butta un testo già controllato
    rev = save_draft(story, version, draft, facts, drawing, relations, own=item.get("own", False))
    check = validate_revision(rev)
    if check.errors and rev.explainer:
        only_figure = all(e.startswith("Spiegazione visiva") for e in check.errors)
        if only_figure:
            rev.explainer = ""
            rev.save(update_fields=["explainer", "updated_at"])
            check = validate_revision(rev)
    reasons = []
    if settings.AINEWS["AGENTS"]["level"] < 2:
        reasons.append("autonomia al livello 1: approva una persona")
    if verdict["doubts"]:
        reasons.insert(0, f"da rivedere: {verdict['doubts'][0]}")
    if risky:
        reasons.append(risky)
    if relations["contested"]:
        reasons.append("un'altra fonte contesta il fatto")
    reasons += [e for e in check.errors if e not in reasons]
    details = {
        "motivi": reasons,
        "avvisi": check.warnings[:12],
        "conferme_indipendenti": relations["independent"],
        "origine_testo": material.origin,
        "interesse": story.interest,
        "voto": item.get("vote"),
        "dubbi": verdict["doubts"],
        "frasi_tolte": [b["testo"] for b in verdict["removed"]],
    }
    if reasons:
        cycle.note(
            A.DESK,
            "Pronta per una persona: " + reasons[0],
            story=story,
            revision=rev,
            outcome=END.STOP,
            details=details,
        )
        ChangeLog.objects.create(action="bozza_automatica", story=story, revision=rev, details=details)
        return {"storia": story.pk, "titolo": rev.title, "esito": "bozza", "motivo": reasons[0]}
    published = publish_revision(rev, None)
    cycle.note(A.DESK, "Pubblicata", story=story, revision=published, details=details)
    ChangeLog.objects.create(
        action="pubblicazione_automatica",
        story=story,
        revision=published,
        details={"regole": "agenti 1.0", **details},
    )
    return {"storia": story.pk, "titolo": published.title, "esito": "pubblicata"}


def published_today(now) -> int:
    return Revision.objects.filter(
        generated_by=AGENTS_MARKER, kind="iniziale", published_at__gte=now - timedelta(hours=24)
    ).count()


def run(*, engine=None, now=None, keep_alive=None, limit: int | None = None) -> dict:
    """Un giro completo. Senza motore non fa nulla e lo dice."""
    from ..automation import control

    now = now or timezone.now()
    cfg = settings.AINEWS["AGENTS"]
    if not control().enabled:
        return {"stato": "pubblicazione automatica in pausa"}
    if EditionDay.objects.filter(day=timezone.localdate(now), closed_at__isnull=False).exists():
        return {"stato": "edizione chiusa"}
    if engine is None:
        st = status()
        if not st["ready"]:
            return {"stato": st["reason"]}
    short = page_is_short(now)
    room = max(0, cfg["daily"] - published_today(now)) if not short else cfg["per_cycle"]
    goal = min(limit or cfg["per_cycle"], room)
    if goal < 1:
        return {"stato": "limite giornaliero raggiunto"}
    items = scout.shortlist(now, page_is_short=short)
    if not items:
        return {"stato": "nessuna notizia adatta da raccontare"}
    if engine is not None:
        return _loop(engine, items, goal, now, keep_alive)
    try:
        with open_engine() as running:
            return _loop(running, items, goal, now, keep_alive)
    except EngineUnavailable as exc:
        return {"stato": str(exc)}


def redo(story_id: int, *, engine=None, now=None) -> dict:
    """Rifà una bozza degli agenti che nessuno ha toccato. Fino al salvataggio non cambia nulla: se qualcosa va storto
    resta la bozza di prima."""
    story = Story.objects.filter(pk=story_id).first()
    if story is None or not scout.available(story, own=True):
        return {"stato": "Non è una bozza degli agenti in attesa, oppure è già passata da una persona"}
    item = {
        "doc": story.primary_document(),
        "story": story,
        "topics": list(story.topics.all()),
        "interest": story.interest,
        "own": True,
    }

    def attempt(running):
        cycle = Cycle(running.name)
        try:
            return work(cycle, running, item, now or timezone.now())
        except (Stop, BadAnswer) as exc:
            cycle.note(A.DESK, f"Bozza precedente conservata: {exc}", story=story, outcome=END.STOP)
            return None

    try:
        if engine is not None:
            done = attempt(engine)
        else:
            with open_engine() as running:
                done = attempt(running)
    except EngineUnavailable as exc:
        return {"stato": str(exc)}
    return {"stato": "rifatta" if done else "conservata la bozza precedente", "storia": done}


def _loop(engine, items, goal, now, keep_alive) -> dict:
    cycle = Cycle(engine.name, keep_alive)
    try:
        items = cycle.step(
            A.SCOUT,
            lambda: scout.rank(engine, items),
            describe=lambda r: (
                f"{len(r)} proposte, prima: «{r[0]['doc'].current_version.title[:120]}»" if r else "Nessuna"
            ),
            details=lambda r: {
                "proposte": [
                    {
                        "documento": x["doc"].pk,
                        "titolo": x["doc"].current_version.title[:200],
                        "valore": x["value"],
                        "interesse": x["interest"],
                        "perche": x["why"],
                        "voto": x.get("vote"),
                        "motivo": x.get("vote_why", ""),
                        "delicata": x["delicate"],
                    }
                    for x in r
                ]
            },
        )
    except BadAnswer:
        pass  # resta l'ordine calcolato dalle regole
    done, tried = [], 0
    for item in items:
        # Al massimo due tentativi a vuoto per giro: un giro ha una durata prevedibile.
        if len(done) >= goal or tried >= goal + 2:
            break
        tried += 1
        try:
            done.append(work(cycle, engine, item, now))
        except Stop as exc:
            tried -= isinstance(exc, NoText)
            story = item["story"]
            cycle.note(
                A.DESK,
                str(exc),
                story=story,
                outcome=END.STOP,
                details={"documento": item["doc"].pk, "titolo": item["doc"].current_version.title[:200]},
            )
        except BadAnswer:
            continue  # già scritto nel registro dal passaggio che ha fallito
        except EditorialError as exc:
            cycle.note(A.DESK, "; ".join(exc.errors)[:400], story=item["story"], outcome=END.STOP)
        except DatabaseError as exc:
            # La bozza si salva tutta o niente: il difetto di una storia non ferma le altre e resta scritto.
            log.exception("Salvataggio non riuscito")
            cycle.note(
                A.DESK, f"Salvataggio non riuscito: {exc}"[:400], story=item["story"], outcome=END.ERROR
            )
    return {"stato": "completato", "giro": str(cycle.id), "storie": done, "tentativi": tried}
