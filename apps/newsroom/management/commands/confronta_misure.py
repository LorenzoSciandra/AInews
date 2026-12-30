"""Genera le tabelle di confronto da due misure salvate da `misura_selezione`. Non legge il database."""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError


def _num(v):
    return f"{v:,}".replace(",", ".") if isinstance(v, int) else str(v)


def _table(head, rows):
    out = [
        "| " + " | ".join(head) + " |",
        "|" + "|".join("---" if i == 0 else "---:" for i in range(len(head))) + "|",
    ]
    out += ["| " + " | ".join(_num(c) for c in r) + " |" for r in rows]
    return out


def _counts(a: dict, b: dict, label: str):
    keys = sorted(set(a) | set(b))
    rows = [[k, a.get(k, 0), b.get(k, 0), _delta(a.get(k, 0), b.get(k, 0))] for k in keys]
    return _table([label, "A", "B", "Differenza"], rows)


def _delta(x, y):
    if isinstance(x, int | float) and isinstance(y, int | float):
        d = y - x
        return "—" if d == 0 else f"{d:+}"
    return "—" if x == y else "cambia"


def render(a: dict, b: dict, name_a: str, name_b: str) -> str:
    ia, ib = a.get("ingressi", {}), b.get("ingressi", {})
    same = {k: v for k, v in ia.items() if k != "database"} == {
        k: v for k, v in ib.items() if k != "database"
    }
    lines = [
        f"# Confronto {name_a} (A) e {name_b} (B)",
        "",
        "Generato da `manage.py confronta_misure` dai due file JSON, senza leggere il database.",
        "",
        *_table(
            ["", "A", "B"],
            [
                ["File", name_a, name_b],
                ["Istante della misura", a.get("misurato_il"), b.get("misurato_il")],
                ["Impronta del codice", a.get("codice", "—"), b.get("codice", "—")],
                [
                    "Database",
                    a.get("database", ia.get("database", "—")),
                    b.get("database", ib.get("database", "—")),
                ],
            ],
        ),
        "",
        "## Ingressi",
        "",
        "**Stessi ingressi in A e B.**"
        if same
        else "**Attenzione: gli ingressi sono diversi, le differenze possono venire dai dati e non dal codice.**",
        "",
        *_table(
            ["Ingresso", "A", "B"],
            [[k, str(ia.get(k, "—")), str(ib.get(k, "—"))] for k in sorted(set(ia) | set(ib))],
        ),
        "",
        "## Flusso dei documenti",
        "",
        *_counts(a["flusso"]["tutti"]["per_stato"], b["flusso"]["tutti"]["per_stato"], "Stato"),
        "",
        *_counts(a["flusso"]["tutti"]["per_motivo"], b["flusso"]["tutti"]["per_motivo"], "Stato:motivo"),
        "",
        *_counts(a["flusso"]["storie_per_stato"], b["flusso"]["storie_per_stato"], "Storie di attualità"),
        "",
        "## Copertura della risonanza",
        "",
        *_counts(
            {k: v for k, v in a["copertura"].items() if isinstance(v, int)},
            {k: v for k, v in b["copertura"].items() if isinstance(v, int)},
            "Storie recenti",
        ),
        "",
    ]
    if "coda" in b["copertura"]:
        lines += [*_table(["Coda in B", "Valore"], list(b["copertura"]["coda"].items())), ""]
    sa, sb = a["segnali"].get("segnali", []), b["segnali"].get("segnali", [])
    lines += [
        "## Giudizi sugli abbinamenti",
        "",
        f"A elenca {len(sa)} righe, B {len(sb)}: un'unità diversa (per documento e chiave, oppure per osservazione) "
        "cambia i conteggi, non i giudizi.",
        "",
        *_counts(a["segnali"]["giudizi"], b["segnali"]["giudizi"], "Piattaforma:giudizio"),
        "",
        *_counts(a["eco"].get("giudizi", {}), b["eco"].get("giudizi", {}), "Eco:giudizio"),
        "",
        "## Selezione del giorno",
        "",
    ]
    for name, x in (("A", a), ("B", b)):
        s = x["selezione"]
        lines += [
            f"- **{name}**: con risonanza {[r['storia'] for r in s['con_risonanza']]}; "
            f"senza {[r['storia'] for r in s['senza_risonanza']]}; entrate {s['entrate_per_risonanza']}, "
            f"uscite {s['uscite_per_risonanza']}, spostate {s['spostate'] or '—'}"
        ]
    lines += ["", "## Storie che cambiano", ""]
    st_a, st_b = a.get("storie", {}), b.get("storie", {})
    changed = []
    for pk in sorted(set(st_a) | set(st_b), key=int):
        x, y = st_a.get(pk), st_b.get(pk)
        if not x or not y:
            changed.append([pk, (x or y)["titolo"][:50], "presente solo in " + ("A" if x else "B"), ""])
            continue
        for field in ("risonanza", "profilo", "perche"):
            if x[field] != y[field]:
                changed.append([pk, x["titolo"][:50], f"{field}: {x[field] or '—'}", f"{y[field] or '—'}"])
    if changed:
        lines += _table(["Storia", "Titolo", "A", "B"], changed)
    else:
        lines.append("Nessuna storia cambia risonanza, motivo o profilo.")
    lines += ["", f"Storie recenti confrontate: {len(st_a)} in A, {len(st_b)} in B.", ""]
    return "\n".join(lines)


class Command(BaseCommand):
    help = "Confronta due misure JSON di misura_selezione e scrive le tabelle in Markdown."

    def add_arguments(self, parser):
        parser.add_argument("prima")
        parser.add_argument("dopo")
        parser.add_argument("--uscita", default="", help="File Markdown da scrivere (predefinito: stampa)")

    def handle(self, *args, prima, dopo, uscita="", **opts):
        try:
            a, b = (json.loads(Path(p).read_text()) for p in (prima, dopo))
        except (OSError, ValueError) as exc:
            raise CommandError(f"Non riesco a leggere le misure: {exc}") from exc
        text = render(a, b, Path(prima).name, Path(dopo).name)
        if uscita:
            Path(uscita).write_text(text)
            self.stdout.write(self.style.SUCCESS(f"Scritto {uscita}"))
        else:
            self.stdout.write(text)
