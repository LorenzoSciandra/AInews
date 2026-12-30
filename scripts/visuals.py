"""Disegni vettoriali di AI News. Rigenera gli SVG locali con python scripts/visuals.py."""

from math import cos, sin, tau
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "static/img/brand"


def render():
    svg = [
        """<svg viewBox="0 0 640 360" xmlns="http://www.w3.org/2000/svg" fill="none">
<defs>
 <linearGradient id="t" x1="0" x2="1" y1="0" y2="0.8"><stop stop-color="#b2caff"/><stop offset=".29" stop-color="#568aff"/><stop offset=".56" stop-color="#3ce2ed"/><stop offset=".84" stop-color="#7bffcf"/><stop offset="1" stop-color="#2673bc"/></linearGradient>
 <radialGradient id="h"><stop stop-color="#121e37" stop-opacity=".1"/><stop offset=".59" stop-color="#185b98" stop-opacity=".34"/><stop offset="1" stop-color="#1b767c" stop-opacity="0"/></radialGradient>
 <radialGradient id="g"><stop stop-color="#fffdd5"/><stop offset=".15" stop-color="#ffdc72"/><stop offset=".23" stop-color="#ffbf3b" stop-opacity=".5"/><stop offset="1" stop-color="#ffb331" stop-opacity="0"/></radialGradient>
</defs>
<circle cx="195" cy="180" r="180" fill="url(#h)"/>"""
    ]
    for i, color in [(1, "#70ebd5"), (-1, "#9ab5ff")]:
        end = 180 - 98 * i
        for n in range(-10, 11):
            svg.append(
                f'<path d="M 334 {180 + n * 2} C422 {180 + n * 3},385 {end + n * 3},480 {end}" stroke="{color}" stroke-width=".85" opacity=".32"/>'
            )
        svg.append(f'<path d="M334 180 C422 180,385 {end},480 {end}" stroke="{color}" stroke-width="1.55"/>')
        svg.append(f'<circle cx="413" cy="{180 - i * 57}" r="4" fill="{color}"/>')
    for radius in (78, 148, 166):
        svg.append(
            f'<circle cx="195" cy="180" r="{radius}" stroke="#91ceed" opacity=".45" stroke-dasharray="1 6"/>'
        )
    # Curve parametriche. Solo gli otto punti dorati rappresentano un conteggio.
    for j in range(70):
        phase = tau * j / 70
        pts = []
        for k in range(121):
            a = tau * k / 120
            r = 114 + 24 * cos(3 * a + phase) + 15 * sin(2 * a - phase) + 5 * cos(6 * a - phase)
            pts.append(f"{195 + r * cos(a):.1f},{180 + r * sin(a):.1f}")
        svg.append(
            f'<polyline stroke="url(#t)" stroke-width="{1.4 if j % 10 == 0 else 0.8}" opacity="{0.84 if j % 10 == 0 else 0.46}" points="{" ".join(pts)}"/>'
        )
    for j in range(8):
        a = tau * (j + 0.5) / 8
        x, y = 195 + 137 * cos(a), 180 + 137 * sin(a)
        svg.append(
            f'<g transform="translate({x:.1f} {y:.1f})"><circle r="23" fill="url(#g)"/><circle r="5.4" fill="#ffdc83" stroke="#fff9cd" stroke-width="1.6"/></g>'
        )
    svg.append("</svg>")
    (OUT / "proof.svg").write_text("\n".join(svg))
    # Segnale della testata, senza assi né grandezze misurate.
    waves = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 350" fill="none">',
        svg[0].split("<defs>")[1].split("</defs>")[0],
    ]
    waves[1] = "<defs>" + waves[1] + "</defs>"
    for j in range(56):
        p = j / 55
        waves.append(
            f'<path d="M0 {185 + 70 * p} C135 {190 - 90 * p} 150 {305 + 60 * p} 268 {174 - 85 * p} S425 {55 + 450 * p} 532 {182 - 75 * p} S695 {38 + 260 * p} 800 {170 - 50 * p}" stroke="url(#t)" stroke-width="1.45" opacity=".72"/>'
        )
    waves.append("</svg>")
    (OUT / "waves.svg").write_text("\n".join(waves))


if __name__ == "__main__":
    render()
