"""Schemi derivati esclusivamente dalla revisione pubblica. Nessuna inferenza sui singoli risultati."""

from collections import Counter


def proof_map(rev):
    # Modello circoscritto al caso illustrato. Se il contenuto viene corretto, rivalutare lo schema.
    return (
        "otto problemi" in rev.what_changed.lower()
        and "cogentic" in rev.what_changed.lower()
        and "esperti o in lean 4" in rev.in_breve.lower()
        and "non dice quale controllo" in rev.in_breve.lower()
        and "non indica quali risultati" in rev.uncertain.lower()
        and rev.kind != "rettifica"
    )


def visual(rev, claims=None):
    if not rev or rev.explainer or rev.state != "pubblicata":
        return None
    if proof_map(rev):
        # I due limiti compaiono anche in una dichiarazione con fonte della stessa revisione.
        rows = list(rev.claims.all()) if claims is None else claims
        fractions = (
            "1/5" in getattr(rev, "capire", "")
            and "1/3" in rev.capire
            and any(
                c.kind == "dichiarazione"
                and "fattore 1/5" in c.text
                and "riferimento classico era 1/3" in c.text
                for c in rows
            )
        )
        return {"template": "public/includes/proof_map.html", "fractions": fractions}
    # Dati strutturali, non numeri dedotti dal testo. Il conteggio non è un voto di affidabilità.
    claims = list(rev.claims.all()) if claims is None else claims
    types = Counter(c.get_kind_display() for c in claims)
    if len(claims) >= 3 and len(types) >= 2 and rev.story.collection == "attualita":
        return {"template": "public/includes/claim_map.html", "groups": types, "total": len(claims)}
    return None
