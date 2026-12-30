"""Esempio animato in verticale. Richiede Chromium e ffmpeg con libx264."""

import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

folder = Path(__file__).resolve().parents[1] / "docs/brand"
fps = 24


def stamp(seconds):
    return f"00:00:{seconds:02},000"


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1080, "height": 1920})
    page.goto((folder / "video.html").as_uri())
    page.evaluate("document.fonts.ready")
    texts, times = page.evaluate("[texts,timings]")
    (folder / "cogentic.srt").write_text(
        "\n\n".join(
            f"{n + 1}\n{stamp(times[n])} --> {stamp(times[n + 1])}\n{text}" for n, text in enumerate(texts)
        )
        + "\n"
    )
    output = folder / "cogentic.mp4"
    with subprocess.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "image2pipe",
            "-framerate",
            str(fps),
            "-vcodec",
            "mjpeg",
            "-i",
            "pipe:0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-threads",
            "3",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "17",
            "-movflags",
            "+faststart",
            str(output),
        ],
        stdin=subprocess.PIPE,
    ) as encoder:
        for i in range(fps * times[-1]):
            t = i / fps
            # Durante le pause di lettura aggiorna soltanto l'indicatore di avanzamento.
            if i % 6 == 0 or any(0 <= t - start < 1 for start in times):
                bottom = page.evaluate(
                    "t=>{draw(t);return document.querySelector('p').getBoundingClientRect().bottom}", t
                )
                assert bottom < 1550, (bottom, t)
                frame = page.screenshot(type="jpeg", quality=95)
            encoder.stdin.write(frame)
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("Esportazione interrotta")
    browser.close()
