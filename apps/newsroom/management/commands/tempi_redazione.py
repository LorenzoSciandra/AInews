"""Confronto dei tempi editoriali prima e dopo la selezione con i blocchi, tenendo separati osservato e simulato.

OSSERVATO: solo ciò che il database registra davvero (pubblicazioni, minuti di scrittura salvati dal modulo, giudizi).
SIMULATO: un percorso scritto che apre le pagine della Redazione come farebbe una persona per sapere che cosa blocca
ciascuna proposta della selezione, prima (scheda + modulo per ogni storia) e dopo (una sola pagina). Misura richieste
e tempo del server, non il tempo di lettura di una persona. Gira in una transazione annullata: non resta nulla, né
utenti né bozze né voci della selezione.
"""

import statistics
import time
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.test import Client
from django.utils import timezone

from apps.newsroom.models import BlindJudgment, ChangeLog, Revision, Story
from apps.newsroom.readiness import readiness
from apps.newsroom.selection import _ready, daily_shortlist


class _Rollback(Exception):
    pass


def _ms(client, url) -> tuple[float, int]:
    t = time.perf_counter()
    r = client.get(url, HTTP_HOST="127.0.0.1")
    return (time.perf_counter() - t) * 1000, r.status_code


class Command(BaseCommand):
    help = "Confronta osservato e simulato: richieste e tempi per sapere che cosa blocca la selezione del giorno."

    def add_arguments(self, parser):
        parser.add_argument("--uscita", default="", help="File Markdown in cui scrivere il confronto")
        parser.add_argument("--ripetizioni", type=int, default=3)

    def handle(self, *args, **opts):
        now = timezone.now()
        observed = self.observed(now)
        simulated = self.simulated(opts["ripetizioni"])
        text = self.render(now, observed, simulated)
        if opts["uscita"]:
            Path(opts["uscita"]).write_text(text)
            self.stdout.write(f"Scritto {opts['uscita']}")
        else:
            self.stdout.write(text)

    def observed(self, now) -> dict:
        current = Story.objects.filter(collection=Story.Collection.CURRENT, is_backfill=False)
        firsts = Revision.objects.filter(story__in=current, kind="iniziale", published_at__isnull=False)
        delays = []
        for rev in firsts.select_related("story"):
            seen = (
                rev.story.story_documents.order_by("document__first_seen_at")
                .values_list("document__first_seen_at", flat=True)
                .first()
            )
            if seen:
                delays.append(round((rev.published_at - seen).total_seconds() / 3600, 1))
        seconds = [
            c.details.get("secondi")
            for c in ChangeLog.objects.filter(action="bozza_modificata")
            if isinstance(c.details.get("secondi"), (int, float))
        ]
        items = daily_shortlist(now, record=False)
        ready_old = sum(1 for i in items if _ready(i["story"]))
        states = [readiness(i["story"], now) for i in items]
        rows = []
        for i, st in zip(items, states, strict=True):
            rows.append(
                {
                    "story": i["story"],
                    "keys": st["keys"],
                    "original": st["original"]["label"]
                    if st["original"]["ok"]
                    else "manca: " + st["original"]["label"],
                    "fact_age_h": st["fact_age_h"],
                    "queue_age_h": st["queue_age_h"],
                    "lane": i.get("lane", i["kind"]),
                }
            )
        return {
            "rows": rows,
            "published": len(delays),
            "delays_h": delays,
            "edit_sessions": len(seconds),
            "edit_minutes": round(sum(seconds) / 60, 1) if seconds else None,
            "blind": BlindJudgment.objects.count(),
            "shortlist": len(items),
            "ready_old": ready_old,
            "groups": {
                k: sum(1 for s in states if k in s["keys"])
                for k in ("originale", "scrivere", "verifica", "pronta")
            },
            "human": sum(1 for s in states if s["human_check"]),
        }

    def simulated(self, reps: int) -> dict:
        out = {}
        try:
            with transaction.atomic():
                user = get_user_model().objects.create_user(
                    "misura-tempi-temporaneo", password=None, is_staff=True
                )
                client = Client()
                client.force_login(user)
                items = daily_shortlist(record=False)
                pks = [i["story"].pk for i in items]
                before, after = [], []
                for _ in range(reps):
                    total, requests = 0.0, 0
                    for url in ["/redazione/"] + [
                        u
                        for pk in pks
                        for u in (f"/redazione/storia/{pk}/", f"/redazione/storia/{pk}/modifica/")
                    ]:
                        ms, status = _ms(client, url)
                        assert status == 200, (url, status)
                        total, requests = total + ms, requests + 1
                    before.append((total, requests))
                    ms, status = _ms(client, "/redazione/")
                    after.append((ms, 1))
                out = {
                    "items": len(pks),
                    "before_requests": before[0][1],
                    "before_ms": round(statistics.median(x for x, _ in before)),
                    "after_requests": 1,
                    "after_ms": round(statistics.median(x for x, _ in after)),
                    "reps": reps,
                }
                raise _Rollback
        except _Rollback:
            pass
        return out

    def render(self, now, o, s) -> str:
        db = settings.DATABASES["default"]["NAME"]
        g = o["groups"]
        lines = [
            f"# Tempi editoriali: prima e dopo la selezione con i blocchi ({now:%d/%m/%Y %H:%M} UTC)",
            "",
            f"Database: `{db}`. Comando: `manage.py tempi_redazione`.",
            "",
            "## Osservato (dati reali registrati)",
            "",
            f"- Storie di attualità pubblicate per la prima volta: **{o['published']}**"
            + (
                f"; dalla rilevazione alla pubblicazione: {', '.join(f'{d} h' for d in o['delays_h'])}."
                if o["delays_h"]
                else "."
            ),
            f"- Sessioni di scrittura con il tempo registrato dal modulo: **{o['edit_sessions']}**"
            + (
                f" ({o['edit_minutes']} minuti in tutto)."
                if o["edit_minutes"] is not None
                else ": nessun tempo umano misurato finora."
            ),
            f"- Giudizi alla cieca registrati: **{o['blind']}**.",
            f"- Selezione di oggi: {o['shortlist']} storie. Con la regola di prima («bozza pronta», conferma della verifica "
            f"rafforzata data per scontata) risultavano pronte **{o['ready_old']}**. Con i blocchi espliciti: "
            f"da scrivere {g['scrivere']}, verifica rafforzata richiesta {g['verifica']}, manca l'originale "
            f"{g['originale']}, pronte per la decisione {g['pronta']}; conferma umana ancora da dare: {o['human']}.",
            "",
            "| # | Storia | Blocchi | Originale | Fonte di | In coda da | Corsia |",
            "|---:|---|---|---|---:|---:|---|",
            *[
                f"| {n} | {r['story'].working_title[:70]} (storia {r['story'].pk}) | {', '.join(r['keys'])} | "
                f"{r['original'][:60]} | {r['fact_age_h']} h | {r['queue_age_h']} h | {r['lane']} |"
                for n, r in enumerate(o["rows"], start=1)
            ],
            "",
            "Con questi numeri non si può dire quanto tempo risparmia una persona: servono sessioni reali di scrittura "
            "e decisione, che il modulo registra da sé (campo `secondi` del registro).",
            "",
            "## Simulato (percorso scritto, non tempo umano)",
            "",
            f"Per sapere che cosa blocca ciascuna delle {s.get('items', 0)} proposte:",
            "",
            "| Percorso | Pagine aperte | Tempo del server (mediana di " + str(s.get("reps", 0)) + " giri) |",
            "|---|---:|---:|",
            f"| Prima: coda, poi scheda e modulo di ogni storia | {s.get('before_requests', 0)} | {s.get('before_ms', 0)} ms |",
            f"| Dopo: la sola coda, con blocchi e link al campo | {s.get('after_requests', 0)} | {s.get('after_ms', 0)} ms |",
            "",
            "Il percorso «prima» usa la coda di oggi, che calcola anche i blocchi: il suo tempo è quindi un po' "
            "sovrastimato. La simulazione conta pagine e millisecondi del server; non misura il tempo di lettura né la qualità della "
            "decisione. Gira in una transazione annullata: l'utente temporaneo e ogni scrittura spariscono alla fine.",
            "",
        ]
        return "\n".join(lines)
