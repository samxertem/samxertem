#!/usr/bin/env python3
"""Build the profile cards: a retro terminal with a dithered pixel portrait.

Standard library only, no network. Reads profile.json and portrait.json and writes
assets/card.svg and assets/work.svg. Runs nightly so the uptime line stays true.

    python profile/build.py
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"

W = 1040
PAD = 26
FONT_SIZE = 15
CW = 8.8                 # character cell width; textLength pins every line to it
LH = 20                  # line height
PIX = 6                  # portrait pixel size
WIDTH = 62               # characters per line on the main card

C = dict(
    ground="#0d0b12", frame="#2a2233", bar="#16121d",
    dim="#4d4359", key="#e2668e", value="#f3dcb8", head="#f0904a", num="#7fd1c7",
    soft="#9a8ea6",
)
SUNSET = ["#24102e", "#4a1748", "#8e2560", "#d9446b", "#f2854c", "#ffd3a1"]
FONT = "ui-monospace,'Cascadia Mono',Consolas,'SFMono-Regular',Menlo,'Liberation Mono',monospace"


def uptime(since: str, today: dt.date) -> str:
    born = dt.date.fromisoformat(since)
    months = (today.year - born.year) * 12 + today.month - born.month
    if today.day < born.day:
        months -= 1
    y_, m_ = divmod(born.month - 1 + months, 12)
    days = (today - dt.date(born.year + y_, m_ + 1, min(born.day, 28))).days
    y, m = divmod(months, 12)
    unit = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"
    return f"{unit(y, 'year')}, {unit(m, 'month')}, {unit(days, 'day')}"


# ------------------------------------------------------------------- text lines
# A line is a list of (text, colour) runs. Every line of a block has the same
# number of characters, so the dotted leaders right-align values in any font.

def kv(key: str, value: str) -> list:
    dots = WIDTH - len(key) - len(value) - 5
    if dots < 1:
        raise SystemExit(f"line too long by {1 - dots} chars: {key}: {value}")
    return [(". ", C["dim"]), (key, C["key"]), (": ", C["dim"]),
            ("." * dots + " ", C["dim"]), (value, C["value"])]


def note(text: str) -> list:
    """A right-aligned follow-up line under a key/value, in a softer colour."""
    pad = WIDTH - len(text) - 2
    if pad < 0:
        raise SystemExit(f"note too long by {-pad} chars: {text}")
    return [(". ", C["dim"]), (" " * pad, C["dim"]), (text, C["soft"])]


def rule(title: str, prompt: bool = False) -> list:
    if prompt:
        user, host = title.split("@")
        return [(user, C["key"]), ("@", C["dim"]), (host, C["key"]),
                (" " + "─" * (WIDTH - len(title) - 1), C["dim"])]
    return [("- ", C["dim"]), (title, C["head"]),
            (" " + "─" * (WIDTH - len(title) - 3), C["dim"])]


def blank() -> list:
    return [(".", C["dim"])]


def text_line(x: float, y: float, runs: list) -> str:
    n = sum(len(t) for t, _ in runs)
    spans = "".join(f'<tspan fill="{c}">{escape(t)}</tspan>' for t, c in runs)
    return (f'<text x="{x}" y="{y}" textLength="{n * CW:.1f}" lengthAdjust="spacing" '
            f'xml:space="preserve">{spans}</text>')


# ------------------------------------------------------------------- drawing

def frame(h: int, title: str, body: str, defs: str = "") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" '
        f'height="{h}" font-family="{FONT}" font-size="{FONT_SIZE}" role="img" '
        f'aria-label="{escape(title)}"><title>{escape(title)}</title><defs>{defs}</defs>'
        f'<rect x=".5" y=".5" width="{W - 1}" height="{h - 1}" rx="10" fill="{C["ground"]}" '
        f'stroke="{C["frame"]}"/>'
        f'<path d="M.5 34V10.5a10 10 0 0 1 10-10h{W - 21}a10 10 0 0 1 10 10V34z" '
        f'fill="{C["bar"]}"/><path d="M1 34.5h{W - 2}" stroke="{C["frame"]}"/>'
        + "".join(f'<rect x="{18 + i * 16}" y="13" width="9" height="9" fill="{col}"/>'
                  for i, col in enumerate((SUNSET[3], SUNSET[4], C["num"])))
        + f'<text x="{W / 2}" y="22" text-anchor="middle" fill="{C["soft"]}" '
          f'font-size="12">{escape(title)}</text>'
        f'{body}</svg>')


def portrait(grid: list, x0: float, y0: float) -> str:
    rects = []
    for y, row in enumerate(grid):
        x = 0
        while x < len(row):           # merge horizontal runs of one colour
            v = row[x]
            run = 1
            while x + run < len(row) and row[x + run] == v:
                run += 1
            if v >= 0:
                rects.append(f'<rect x="{x0 + x * PIX}" y="{y0 + y * PIX}" '
                             f'width="{run * PIX}" height="{PIX}" fill="{SUNSET[v]}"/>')
            x += run
    w, h = len(grid[0]) * PIX, len(grid) * PIX
    # CRT: fixed scanlines plus a faint bright band that rolls down now and then
    return (f'<clipPath id="crt"><rect x="{x0}" y="{y0}" width="{w}" height="{h}"/></clipPath>'
            f'<g>{"".join(rects)}</g>'
            f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="url(#scan)"/>'
            f'<rect clip-path="url(#crt)" x="{x0}" y="{y0 - 40}" width="{w}" height="40" '
            f'fill="url(#roll)" opacity="0"><animate attributeName="y" '
            f'values="{y0 - 40};{y0 + h}" dur="7s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;.5;.5;0" keyTimes="0;.05;.9;1" '
            f'dur="7s" repeatCount="indefinite"/></rect>')


def card(cfg: dict, grid: list, today: dt.date) -> str:
    lines = [rule(cfg["prompt"], prompt=True)]
    for section in cfg["sections"]:
        if section["title"]:
            lines += [blank(), rule(section["title"])]
        for item in section["items"]:
            if item is None:
                lines.append(blank())
                continue
            k, v, *notes = item
            lines.append(kv(k, v.replace("{uptime}", uptime(cfg["github_since"], today))))
            lines += [note(n) for n in notes]

    top = 34 + PAD
    tx = W - PAD - WIDTH * CW
    body_h = len(lines) * LH
    ph = len(grid) * PIX
    h = int(top + max(body_h, ph) + PAD - 4)
    py = top + (max(body_h, ph) - ph) / 2 - 2
    text = "".join(text_line(tx, top + 12 + i * LH, ln) for i, ln in enumerate(lines))
    defs = (f'<pattern id="scan" width="4" height="3" patternUnits="userSpaceOnUse">'
            f'<rect y="2" width="4" height="1" fill="{C["ground"]}" opacity=".55"/></pattern>'
            f'<linearGradient id="roll" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="#fff" stop-opacity="0"/>'
            f'<stop offset=".8" stop-color="#ffd3a1" stop-opacity=".18"/>'
            f'<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    return frame(h, f"{cfg['prompt']}: ~", portrait(grid, PAD + 4, py) + text, defs)


def work(cfg: dict) -> str:
    width = int((W - 2 * PAD) / CW) - 1
    name_w = max(len(n) for n, _, _ in cfg["work"]) + 4
    tag_w = max(len(t) for _, _, t in cfg["work"]) + 2
    prompt = [(cfg["prompt"], C["key"]), (":", C["dim"]), ("~", C["num"]), ("$ ", C["dim"])]
    lines = [prompt + [("ls ~/work --by-impact", C["value"])], []]
    for name, desc, tag in cfg["work"]:
        gap = width - name_w - len(desc) - tag_w
        lines.append([(name, C["value"]), (" " + "." * (name_w - len(name) - 1) + " ", C["dim"]),
                      (desc, C["soft"]), (" " * gap, C["dim"]),
                      ("[", C["dim"]), (tag, C["head"]), ("]", C["dim"])])
    lines += [[], prompt]
    top = 34 + PAD
    h = int(top + len(lines) * LH + PAD - 6)
    out = [text_line(PAD, top + 12 + i * LH, ln) for i, ln in enumerate(lines) if ln]
    cx = PAD + sum(len(t) for t, _ in prompt) * CW + 2
    cy = top + 12 + (len(lines) - 1) * LH
    out.append(f'<rect x="{cx:.1f}" y="{cy - 13}" width="{CW:.1f}" height="16" '
               f'fill="{C["key"]}"><animate attributeName="opacity" values="1;0" '
               f'dur="1.1s" calcMode="discrete" repeatCount="indefinite"/></rect>')
    return frame(h, f"{cfg['prompt']}: ~/work", "".join(out))


def main():
    cfg = json.loads((HERE / "profile.json").read_text(encoding="utf-8"))
    grid = json.loads((HERE / "portrait.json").read_text(encoding="utf-8"))["grid"]
    today = dt.datetime.now(dt.timezone.utc).date()
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "card.svg").write_text(card(cfg, grid, today), encoding="utf-8", newline="\n")
    (ASSETS / "work.svg").write_text(work(cfg), encoding="utf-8", newline="\n")
    print("built card.svg and work.svg")


if __name__ == "__main__":
    main()
