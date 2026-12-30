"""Controllo editoriale di ciò che è pubblicato, delle bozze e delle pagine del sito. Sola lettura.

Tre parti: gli avvisi su ogni revisione (voce, attribuzione, primati, struttura), le pagine della sitemap (stato,
indicizzazione, titolo, descrizione, dati strutturati) e la copertura dei pilastri della strategia.
"""

import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from django.conf import settings
from django.core.management.base import BaseCommand
from django.test import Client
from django.utils import timezone

from apps.newsroom.models import Revision, Story
from apps.newsroom.qa import GATE_LABELS, GATES, PILLARS, pillar_of, review, voice_findings

LD_RE = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)


def _get(client, path):
    parts = urlsplit(settings.SITE_URL)
    return client.get(
        path, headers={"host": parts.netloc, "accept-language": "it"}, secure=parts.scheme == "https"
    )


def page_problems(client=None) -> tuple[int, list[str]]:
    """Ogni indirizzo della sitemap deve rispondere, essere indicizzabile e avere titolo e descrizione propri."""
    client = client or Client()
    root = ET.fromstring(_get(client, "/sitemap.xml").content)
    paths = [n.text.removeprefix(settings.SITE_URL) for n in root.iter() if n.tag.endswith("loc")]
    problems, seen = [], {}
    for path in paths:
        response = _get(client, path)
        if response.status_code != 200:
            problems.append(f"{path}: risponde {response.status_code}")
            continue
        html = response.content.decode()
        lang = response.headers.get("Content-Language", "it")
        if 'content="noindex' in html:
            problems.append(f"{path}: è nella sitemap ma chiede di non essere indicizzata")
        if len(re.findall(r"<h1[\s>]", html)) != 1:
            problems.append(f"{path}: deve avere un solo titolo principale (h1)")
        for name, pattern in [
            ("titolo", r"<title>(.*?)</title>"),
            ("descrizione", r'<meta name="description" content="(.*?)">'),
        ]:
            found = re.search(pattern, html, re.S)
            value = " ".join(found[1].split()) if found else ""
            if not value:
                problems.append(f"{path}: manca {name}")
            elif (lang, name, value) in seen:
                problems.append(f"{path}: {name} uguale a {seen[lang, name, value]}")
            else:
                seen[lang, name, value] = path
        for raw in LD_RE.findall(html):
            try:
                json.loads(raw)
            except ValueError:
                problems.append(f"{path}: dati strutturati non leggibili")
    return len(paths), problems


def interface_findings() -> list[str]:
    """La voce vale anche per i testi dell'interfaccia, non solo per le storie."""
    from apps.public.management.commands.catalogo import template_texts

    return [f"«{t[:70]}» → {f.text}" for t in sorted(set(template_texts())) for f in voice_findings(t)]


class Command(BaseCommand):
    help = (
        "Controlla voce, fatti, pagine e copertura dei pilastri. Sola lettura: non cambia né pubblica nulla."
    )

    def add_arguments(self, parser):
        parser.add_argument("--bozze", action="store_true", help="Includi le bozze aperte")
        parser.add_argument("--senza-pagine", action="store_true", help="Salta il controllo della sitemap")
        parser.add_argument("--uscita", help="Scrivi il rapporto Markdown in questo file")

    def handle(self, *args, **opts):
        states = ["pubblicata"] + (["bozza", "in_revisione"] if opts["bozze"] else [])
        revisions = (
            Revision.objects.filter(state__in=states)
            .exclude(in_breve="")
            .select_related("story")
            .prefetch_related("claims", "story__topics")
            .order_by("story_id", "number")
        )
        lines = [f"# Controllo editoriale · {timezone.localtime():%d/%m/%Y %H:%M}", ""]
        totals: Counter = Counter()
        lines += ["## Revisioni", ""]
        for rev in revisions:
            findings = review(rev, list(rev.claims.all()))
            totals.update(f.gate for f in findings)
            story = rev.story
            lines.append(
                f"### Storia {story.pk} · revisione {rev.number} · {rev.get_state_display().lower()} · "
                f"{story.get_collection_display().lower()}"
            )
            lines += ["", f"_{rev.title}_", ""]
            lines += [f"- {'**Da risolvere.** ' if f.must_fix else ''}{f}" for f in findings] or [
                "- Nessun avviso."
            ]
            lines.append("")
        lines += ["| Passaggio | Avvisi |", "|---|---:|"]
        lines += [f"| {GATE_LABELS[g]} | {totals[g]} |" for g, _ in GATES]
        lines += ["", "## Testi dell'interfaccia", ""]
        lines += [f"- {row}" for row in interface_findings()] or ["- Nessun avviso di voce."]
        if not opts["senza_pagine"]:
            count, problems = page_problems()
            lines += ["", f"## Pagine della sitemap ({count})", ""]
            lines += [f"- {p}" for p in problems] or ["- Nessun problema."]
        lines += [
            "",
            "## Copertura dei pilastri",
            "",
            "| Pilastro | Pubblicate | In coda |",
            "|---|---:|---:|",
        ]
        current = Story.objects.filter(collection=Story.Collection.CURRENT).prefetch_related("topics")
        published, queued = Counter(), Counter()
        for story in current.filter(state__in=["pubblicata", "candidato", "in_lavorazione"]):
            target = published if story.state == "pubblicata" else queued
            target.update({pillar_of(t.slug) for t in story.topics.all()} - {""})
        lines += [f"| {name} | {published[name]} | {queued[name]} |" for name in PILLARS]
        lines += ["", "Una storia con temi di pilastri diversi conta in ciascuno. Solo attualità."]
        text = "\n".join(lines) + "\n"
        if opts["uscita"]:
            Path(opts["uscita"]).write_text(text, encoding="utf-8")
            self.stdout.write(f"Rapporto scritto in {opts['uscita']}")
        else:
            self.stdout.write(text)
