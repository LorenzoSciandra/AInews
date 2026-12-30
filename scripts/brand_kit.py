"""Rendering del manuale e delle risorse dei profili a partire dai file locali."""

from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
folder = root / "docs/brand"

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto((folder / "identita.html").as_uri())
    page.evaluate("document.fonts.ready")
    assert page.evaluate("Array.from(document.images).every(i=>i.complete && i.naturalWidth)")
    page.pdf(path=str(folder / "AI-News-Identita.pdf"), print_background=True, prefer_css_page_size=True)
    for i, slide in enumerate(page.locator("section").all(), 1):
        slide.screenshot(path=str(folder / f"tavola-{i}.png"))
    for name, w, h in [("avatar", 1080, 1080), ("banner", 1584, 396)]:
        page.set_viewport_size({"width": w, "height": h})
        page.evaluate(
            """avatar => {
          document.body.innerHTML=avatar ?
          '<img width="815" src="../../static/img/favicon.svg" alt="">' :
          '<div class="logo" style="font-size:104px;gap:30px"><img style="width:154px" src="../../static/img/favicon.svg" alt="">AI News</div><img width="580" src="../../static/img/brand/waves.svg" alt="">';
          document.body.style.cssText='display:flex; align-items:center; justify-content:'+(avatar?'center':'flex-end')+'; gap:64px; height:100vh; background:#080e1a'
        }""",
            name == "avatar",
        )
        page.evaluate("Promise.all(Array.from(document.images,i=>i.decode()))")
        page.screenshot(path=str(folder / f"{name}.png"))
    browser.close()
