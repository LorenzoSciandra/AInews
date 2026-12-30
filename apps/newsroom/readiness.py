"""Che cosa blocca una proposta della selezione: originale, testo, verifica rafforzata, decisione.

Riusa i controlli di `validate_revision` senza conferme implicite: se una storia su un tema delicato è completa ma
nessuno ha ancora confermato la verifica rafforzata, lo dice. Più gruppi possono valere insieme. Non pubblica e non
cambia nulla: legge e spiega, con un link al punto giusto del modulo.
"""

from __future__ import annotations

from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from apps.sources.seed import DISCOVERY

from .models import Revision, Story

GROUPS = [
    ("originale", "Manca l'originale"),
    ("scrivere", "Da scrivere"),
    ("verifica", "Verifica rafforzata richiesta"),
    ("pronta", "Pronta per la decisione"),
]
LABELS = dict(GROUPS)

# I sei campi che spiegano la notizia al lettore: vuoti, la bozza non dice ancora nulla.
WRITE_FIELDS = [
    ("what_changed", "Cosa è cambiato"),
    ("why_it_matters", "Perché conta"),
    ("uncertain", "Cosa resta incerto"),
    ("in_breve", "In breve"),
    ("capire", "Capire"),
    ("tecnico", "Tecnico"),
]
FIELD_BY_LABEL = {label: field for field, label in [("title", "Titolo"), *WRITE_FIELDS]}
SENSITIVE_PREFIX = "Tema delicato"


def open_draft(story: Story) -> Revision | None:
    return story.revisions.filter(state__in=["bozza", "in_revisione"]).order_by("-number").first()


def original_status(story: Story) -> dict:
    """Il documento originale fra quelli raccolti, oppure che cosa c'è al suo posto."""
    links = list(story.story_documents.select_related("document__source").order_by("added_at", "pk"))
    for sd in links:
        doc = sd.document
        if doc.source.slug not in DISCOVERY and sd.role in {"originale", "conferma", "copertura", "ripresa"}:
            return {
                "ok": True,
                "label": f"{doc.source.publisher}: {doc.title[:110]}",
                "url": "" if doc.url_flagged else doc.canonical_url,
                "published_at": doc.published_at,
            }
    origs = list(story.original_links.exclude(status__in=["respinta"]).order_by("status", "pk"))
    confirmed = [o for o in origs if o.status == "confermata"]
    proposed = [o for o in origs if o.status in {"proposta", "non_trovata", "errore"}]
    founder = links[0].document if links else None
    if confirmed:
        note = (
            f"Originale identificato ({confirmed[0].identifier}) ma non ancora fra i documenti raccolti: le "
            "affermazioni non possono poggiare su una segnalazione."
        )
    elif proposed:
        note = f"Possibile originale da confermare: {proposed[0].identifier}."
    elif founder is not None:
        note = f"La storia nasce da una segnalazione ({founder.source.name}) e non ha ancora una fonte originale."
    else:
        note = "Nessun documento collegato."
    return {
        "ok": False,
        "label": note,
        "url": "",
        "published_at": founder.published_at if founder else None,
    }


def _hours(delta) -> float:
    return round(delta.total_seconds() / 3600, 1)


def readiness(story: Story, now=None) -> dict:
    """Stato di preparazione di una storia: gruppi di problemi, ciascuno con il link al punto da correggere."""
    from .services import validate_revision

    now = now or timezone.now()
    story_url = reverse("console:story", args=[story.pk])
    edit_url = reverse("console:edit", args=[story.pk])
    original = original_status(story)
    draft = open_draft(story)
    groups: dict[str, list[dict]] = {key: [] for key, _ in GROUPS}
    warnings: list[str] = []
    human_check = False

    if not original["ok"]:
        groups["originale"].append({"text": original["label"], "href": f"{story_url}#orig-title"})

    if draft is None:
        labels = ", ".join(label for _, label in WRITE_FIELDS)
        groups["scrivere"].append(
            {
                "text": f"Nessuna bozza: da scrivere {labels} e le affermazioni con le fonti.",
                "href": story_url + "#act-title",
                "action": "bozza",
            }
        )
    else:
        validation = validate_revision(draft)
        warnings = validation.warnings
        missing = []
        for err in validation.errors:
            if err.startswith("Manca «"):
                label = err[len("Manca «") :].rstrip(".»")
                field = FIELD_BY_LABEL.get(label, "")
                missing.append({"text": label, "href": f"{edit_url}#id_{field}" if field else edit_url})
            elif err.startswith(SENSITIVE_PREFIX):
                human_check = True
                groups["verifica"].append(
                    {
                        "text": "Tema delicato: serve la conferma di una persona che ha verificato le affermazioni. "
                        "Il sistema non la dà per scontata.",
                        "href": f"{story_url}#act-title",
                    }
                )
            elif err.startswith("Solidità inferiore"):
                groups["verifica"].append({"text": err, "href": f"{story_url}#score-title"})
            elif "fonte originale" in err or "segnalazione" in err or "non ha evidenze" in err:
                target = "originale" if not original["ok"] else "scrivere"
                groups[target].append({"text": err, "href": f"{edit_url}#affermazioni"})
            elif err.startswith("Serve almeno un'affermazione"):
                groups["scrivere"].append({"text": err, "href": f"{edit_url}#affermazioni"})
            else:
                field = next((f for label, f in FIELD_BY_LABEL.items() if f"«{label}»" in err), "")
                groups["scrivere"].append(
                    {"text": err, "href": f"{edit_url}#id_{field}" if field else edit_url}
                )
        if missing:
            groups["scrivere"].insert(
                0,
                {
                    "text": "Campi vuoti: " + ", ".join(m["text"] for m in missing) + ".",
                    "href": missing[0]["href"],
                    "fields": missing,
                },
            )
        if not validation.errors:
            groups["pronta"].append(
                {
                    "text": f"Revisione {draft.number}: tutti i controlli superati. Decide una persona.",
                    "href": story_url + "#act-title",
                }
            )
    if story.is_sensitive and draft is not None and not draft.sensitive_checked and not human_check:
        # Anche con altri errori aperti: la conferma resta un passo umano da fare.
        human_check = True
        groups["verifica"].append(
            {
                "text": "Tema delicato: alla fine servirà la conferma esplicita della verifica rafforzata.",
                "href": f"{story_url}#act-title",
            }
        )
    first_seen = (
        story.story_documents.order_by("document__first_seen_at")
        .values_list("document__first_seen_at", flat=True)
        .first()
    )
    fact_at = original["published_at"]
    return {
        "original": original,
        "draft": draft,
        "groups": [{"key": k, "label": LABELS[k], "items": groups[k]} for k, _ in GROUPS if groups[k]],
        "keys": [k for k, _ in GROUPS if groups[k]],
        "warnings": warnings,
        "human_check": human_check,
        "fact_age_h": _hours(now - fact_at) if fact_at else None,
        "seen_age_h": _hours(now - first_seen) if first_seen else None,
        "queue_age_h": _hours(now - story.entered_queue_at),
    }


def network_prerequisites() -> list[dict]:
    """Che cosa serve perché i metadati DOI e il controllo delle revoche girino davvero."""
    net = bool(getattr(settings, "ORIGINALS_NETWORK", False))
    return [
        {
            "label": "Lettura dei metadati DOI (Crossref) e arXiv",
            "on": net,
            "detail": "attiva"
            if net
            else "spenta: AINEWS_ORIGINALS_NETWORK=0. Gli identificativi si propongono "
            "dal testo raccolto, senza chiamate esterne.",
        },
        {
            "label": "Controllo settimanale di rettifiche e revoche sugli originali confermati",
            "on": net,
            "detail": "attivo"
            if net
            else "spento: richiede la stessa variabile. Nessun originale confermato viene "
            "ricontrollato finché resta spenta.",
        },
        {
            "label": "Valore dei collegamenti",
            "on": True,
            "detail": "sempre proposte: un identificativo diventa originale solo con la conferma di un redattore, e non "
            "certifica il contenuto.",
        },
    ]
