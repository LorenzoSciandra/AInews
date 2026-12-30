"""Pacchetti social privati e anteprime pubbliche per revisione. Rendering locale, senza account social."""

import base64
import io
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone, translation

from .languages import available_languages, local, localized_path
from .today import current_public
from .visuals import proof_map

# Le proporzioni consigliate per gli articoli nei motori di ricerca, oltre a quella dei link condivisi.
RATIOS = {"16x9": (1200, 675), "4x3": (1200, 900), "1x1": (1200, 1200)}


def preview_name(ratio=""):
    return f"copertina-{ratio}.jpg" if ratio else "anteprima.jpg"


def folder(rev, lang):
    return Path(settings.SOCIAL_ROOT) / str(rev.pk) / lang


def _data(name, mime):
    contents = (settings.BASE_DIR / "static" / name).read_bytes()
    return f"data:{mime};base64," + base64.b64encode(contents).decode("ascii")


def _atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def content(story, lang):
    rev = story.published_revision
    doc = story.primary_document()
    publisher = doc.source.publisher if doc else "AI News"
    url = settings.SITE_URL + localized_path(story.get_absolute_url(), lang)
    source = doc.canonical_url if doc and not doc.url_flagged else ""
    shared = url if url.startswith("https://") else source
    lead = local(rev.short_title or rev.title)
    credit = f"{publisher}  ·  {timezone.localdate(rev.published_at):%d.%m.%Y}"
    if rev.automatic:
        credit += " · " + local("Scheda automatica")
    kind = local(story.get_evidence_status_display())
    if rev.kind == "rettifica":
        kind = local("Rettifica") + " · " + kind
    slides = [(kind, lead)]
    if rev.kind == "rettifica":
        slides.append((local("Rettifica"), local(rev.correction_note)))
    slides.extend(
        [
            (local("Cosa cambia"), local(rev.what_changed)),
            (local("Perché conta"), local(rev.why_it_matters)),
            (local("Cosa resta incerto"), local(rev.uncertain)),
        ]
    )
    if proof_map(rev):
        slides.insert(
            -1,
            (
                local("Come sono state controllate le prove?"),
                local(
                    "Un esperto legge la prova. Lean 4 controlla i passaggi scritti in un linguaggio formale."
                ),
            ),
        )
    slides = [(a, b) for a, b in slides if b]
    # Mantieni per intero qualifiche, attribuzioni e avvisi anche fuori dal sito.
    caution = local(rev.correction_note) if rev.kind == "rettifica" else ""

    def lines(*parts):
        return "\n\n".join(x for x in parts if x)

    return {
        "lang": lang,
        "slides": slides,
        "credit": credit,
        "url": url,
        "source": source,
        "instagram": lines(lead, caution, local(rev.dek), local(rev.uncertain), credit, shared),
        "linkedin": lines(
            lead,
            caution,
            local(rev.why_it_matters),
            local(rev.what_changed),
            local(rev.uncertain),
            credit,
            source,
            url if shared == url else "",
        ),
        "proof": proof_map(rev),
    }


def _bundle(browser, info):
    page = browser.new_page(offline=True, device_scale_factor=1)
    graphics = {
        "font": _data("fonts/inter-vf.woff2", "font/woff2"),
        "serif": _data("fonts/fraunces-vf.woff2", "font/woff2"),
        "logo": _data("img/favicon.svg", "image/svg+xml"),
        "wave": _data("img/brand/waves.svg", "image/svg+xml"),
        "ring": _data("img/brand/proof.svg", "image/svg+xml") if info["proof"] else "",
    }
    slides = info["slides"]

    def draw(index, mode, width, height):
        label, body = slides[index]
        page.set_viewport_size({"width": width, "height": height})
        html = render_to_string(
            "social/slide.html",
            {
                **graphics,
                **info,
                "label": label,
                "body": body,
                "mode": mode,
                "number": index + 1,
                "diagram": info["proof"] and label == local("Come sono state controllate le prove?"),
            },
        )
        page.set_content(html)
        page.evaluate("document.fonts.ready")
        fits = page.evaluate("""() => {
          const article = document.querySelector("article"), box = document.querySelector("main");
          while (box.scrollHeight > box.clientHeight + 1 || article.scrollWidth > box.clientWidth + 1) {
            const size = parseFloat(getComputedStyle(article).fontSize);
            if(size <= 36) return false;
            article.style.fontSize = (size - 2) + 'px';
          }
          return document.body.scrollWidth <= innerWidth && document.body.scrollHeight <= innerHeight;
        }""")
        if not fits:
            raise ValueError(f"Testo troppo lungo per {mode}, scheda {index + 1}. Rivedere la sintesi.")
        return page.screenshot(type="jpeg", quality=94)

    pack = io.BytesIO()
    try:
        previews = {preview_name(): draw(0, "preview", 1200, 630)}
        for ratio, size in RATIOS.items():
            previews[preview_name(ratio)] = draw(0, "preview" if ratio == "16x9" else "card", *size)
        with ZipFile(pack, "w", compression=ZIP_DEFLATED) as z:
            alt = []
            for i, (label, text) in enumerate(slides):
                z.writestr(f"carosello/{i + 1:02}.jpg", draw(i, "carousel", 1080, 1350))
                alt.append(f"{i + 1}. {label} — {text} · {info['credit']}")
            z.writestr("storia.jpg", draw(0, "vertical", 1080, 1920))
            for name, picture in previews.items():
                z.writestr(name, picture)
            z.writestr("testi-alternativi.txt", "\n\n".join(alt))
            for channel in ["instagram", "linkedin"]:
                z.writestr(channel + ".txt", info[channel])
            z.writestr(
                "fonti.json",
                json.dumps(
                    {k: info[k] for k in ("credit", "url", "source", "lang")}, ensure_ascii=False, indent=2
                ),
            )
    finally:
        page.close()
    return previews, pack.getvalue()


def export(revision_id, languages=None, *, only_missing=False):
    """Genera solo dalla versione pubblicata in attualità, mai da bozze, archivio o esempi."""
    story = current_public().filter(published_revision_id=revision_id).first()
    if not story:
        return []
    rev = story.published_revision
    codes = [code for code in available_languages(rev) if not languages or code in languages]
    if only_missing:
        codes = [c for c in codes if not (folder(rev, c) / "social.zip").is_file()]
    if not codes:
        return []
    from playwright.sync_api import sync_playwright

    editions = {}
    for code in codes:
        with translation.override(code):
            editions[code] = content(story, code)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for code, info in editions.items():
            with translation.override(code):
                started = time.monotonic()
                previews, pack = _bundle(browser, info)
                dest = folder(rev, code)
                for name, picture in previews.items():
                    _atomic(dest / name, picture)
                _atomic(dest / "social.zip", pack)
                timing = {
                    "secondi": round(time.monotonic() - started, 1),
                    "byte": len(pack),
                    "generato_il": timezone.now().isoformat(),
                }
                _atomic(dest / "tempi.json", json.dumps(timing).encode())
        browser.close()
    return codes


def timings() -> list[dict]:
    """Tempi di generazione registrati, per revisione e lingua: per sapere quanto impegna il worker."""
    out = []
    for path in sorted(Path(settings.SOCIAL_ROOT).glob("*/*/tempi.json")):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        out.append({"revisione": int(path.parent.parent.name), "lingua": path.parent.name, **data})
    return out


def rotate(now=None, keep_days: int = 30) -> dict:
    """Toglie i pacchetti delle revisioni non più pubblicate dopo `keep_days` giorni.

    Quelli della versione pubblicata restano sempre. I superati restano per un mese: se un post era già uscito
    servono per capire che cosa correggere. Non tocca nulla fuori da SOCIAL_ROOT.
    """
    from apps.newsroom.models import Story

    now = now or timezone.now()
    root = Path(settings.SOCIAL_ROOT)
    live = {
        str(pk)
        for pk in Story.objects.exclude(published_revision=None).values_list(
            "published_revision_id", flat=True
        )
    }
    kept, removed, freed = 0, 0, 0
    for path in sorted(root.glob("*")):
        if not path.is_dir() or not path.name.isdigit() or path.is_symlink():
            continue
        if path.name in live:
            kept += 1
            continue
        newest = max(
            (f.stat().st_mtime for f in path.rglob("*") if f.is_file()), default=path.stat().st_mtime
        )
        if now.timestamp() - newest < keep_days * 86400:
            kept += 1
            continue
        freed += sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
        shutil.rmtree(path)
        removed += 1
    return {"conservati": kept, "rimossi": removed, "byte_liberati": freed}
