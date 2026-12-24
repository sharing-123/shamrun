"""Draws the SVG figures in the README from docs/evidence.json, each in a dark and a light version."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
E = json.loads((ROOT / "docs/evidence.json").read_text("utf-8"))
SANS, SERIF = "Segoe UI,Helvetica,Arial,sans-serif", "Didot,Bodoni MT,Georgia,serif"
THEMES = {
    "dark": dict(paper="#0d0907", edge="#4a3329", ink="#f4eee8", soft="#b3a9a2", bad="#ec8259", good="#d5dae2", mark="#ffb45c", grid="#2b211c"),
    "light": dict(paper="#fdfaf7", edge="#dcc9bd", ink="#241a15", soft="#6d5f57", bad="#b8451f", good="#66707f", mark="#a86400", grid="#ece2da"),
}


def save(name, theme, width, height, label, body):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
           f'aria-label="{label}">{body}</svg>\n')
    (ROOT / f"assets/{name}-{theme}.svg").write_text(svg, encoding="utf-8", newline="\n")


leaky, sound = E["demo"]["leaky"], [r["rate"] for r in E["datasets"] if r["side"]]
LEFT = 430


def at(v):
    return LEFT + v * 690


CARDS = [(f"{leaky['findings']} of {leaky['runs']}", "shams fooled the leaky script", "bad"),
         (f"{100 * min(sound):.1f} to {100 * max(sound):.1f}%", "false findings, six sound analyses", "good"),
         (f"{E['runs_needed_05']}", "clean runs before 5% is ruled out", "mark"),
         (f"{1000 * E['overhead']['per_run']:.0f} ms", "added to each run", "good")]

for theme, t in THEMES.items():
    body = ""
    for i, (value, label, tone) in enumerate(CARDS):
        x = 4 + i * 300
        body += (f'<rect x="{x}" y="4" width="292" height="150" rx="10" fill="{t["paper"]}" stroke="{t["edge"]}"/>'
                 f'<path d="M{x + 118} 4h56" stroke="{t[tone]}" stroke-width="3"/>'
                 f'<text x="{x + 146}" y="84" text-anchor="middle" font-family="{SERIF}" font-size="44" fill="{t[tone]}">{value}</text>'
                 f'<text x="{x + 146}" y="122" text-anchor="middle" font-family="{SANS}" font-size="16.5" fill="{t["soft"]}">{label}</text>')
    save("stats", theme, 1200, 158, ", ".join(f"{v} {s}" for v, s, _ in CARDS), body)

    body = ""
    for v in (0, 0.25, 0.5, 0.75, 1):
        body += (f'<path d="M{at(v):.0f} 58V640" stroke="{t["grid"]}"/><text x="{at(v):.0f}" y="666" text-anchor="middle" '
                 f'font-family="{SANS}" font-size="16" fill="{t["soft"]}">{100 * v:.0f}%</text>')
    body += (f'<path d="M{at(0.05):.1f} 52V640" stroke="{t["mark"]}" stroke-width="2" stroke-dasharray="5 5"/>'
             f'<text x="{at(0.05) + 8:.0f}" y="48" font-family="{SANS}" font-size="16" fill="{t["mark"]}">5% allowed</text>')
    for r in E["pipelines"]:
        y, c = 88 + r["pair"] * 92 + r["side"] * 36, t["good" if r["side"] else "bad"]
        lo, hi = r["ci"]
        end = at(hi) + 14
        anchor, tx = ("end", at(lo) - 14) if hi > 0.93 else ("start", end)
        body += (f'<text x="{LEFT - 24}" y="{y + 6}" text-anchor="end" font-family="{SANS}" font-size="18" fill="{t["ink" if r["side"] == 0 else "soft"]}">{r["name"]}</text>'
                 f'<path d="M{at(lo):.1f} {y}H{at(hi):.1f}" stroke="{c}" stroke-width="3" stroke-linecap="round"/>'
                 f'<circle cx="{at(r["rate"]):.1f}" cy="{y}" r="7" fill="{c}"/>'
                 f'<text x="{tx:.0f}" y="{y + 6}" text-anchor="{anchor}" font-family="{SANS}" font-size="17" fill="{t["ink"]}">{100 * r["rate"]:.1f}%</text>')
    save("rates", theme, 1200, 690, "False finding rate of six flawed analyses and their repairs",
         f'<rect x="1" y="1" width="1198" height="688" rx="10" fill="{t["paper"]}" stroke="{t["edge"]}"/>{body}')
