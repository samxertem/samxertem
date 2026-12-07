#!/usr/bin/env python3
"""Turn a photo into the pixel portrait used by the profile card.

Run once, locally (needs Pillow). Only the dithered grid is saved, never the photo:

    python profile/make_portrait.py path/to/photo.jpg

The photo is cropped, its border-connected white background removed, reduced to a
small grid, and ordered-dithered (4x4 Bayer) into a handful of tone levels. The card
maps those levels onto a sunset palette.
"""
from __future__ import annotations

import json
import sys
from collections import deque
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

OUT = Path(__file__).resolve().parent / "portrait.json"
COLS = 72
LEVELS = 6
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
# crop box as fractions of the photo: left, top, right, bottom
CROP = (0.06, 0.04, 0.94, 1.0)


def main(photo: str):
    im = Image.open(photo).convert("RGB")
    w, h = im.size
    im = im.crop((int(CROP[0] * w), int(CROP[1] * h), int(CROP[2] * w), int(CROP[3] * h)))
    rows = round(COLS * im.height / im.width * 0.92)      # pixels drawn slightly tall
    im = im.filter(ImageFilter.UnsharpMask(radius=6, percent=160, threshold=2))
    small = im.resize((COLS, rows), Image.LANCZOS)
    px = small.load()

    # background: light, colourless pixels reachable from the top, left and right
    # edges. Skin is saturated and hair is dark, so neither is mistaken for wall.
    def is_wall(c):
        return min(c) > 150 and max(c) - min(c) < 22

    bg = [[False] * COLS for _ in range(rows)]
    q = deque([(x, 0) for x in range(COLS)] + [(0, y) for y in range(rows)]
              + [(COLS - 1, y) for y in range(rows)])
    while q:
        x, y = q.popleft()
        if not (0 <= x < COLS and 0 <= y < rows) or bg[y][x]:
            continue
        if not is_wall(px[x, y]):
            continue
        bg[y][x] = True
        q.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))

    # peel the pale anti-aliased fringe the flood fill leaves around the hair
    for _ in range(2):
        fringe = [(x, y) for y in range(rows) for x in range(COLS)
                  if not bg[y][x] and min(px[x, y]) > 140 and y < rows * 0.55 and any(
                      0 <= x + dx < COLS and 0 <= y + dy < rows and bg[y + dy][x + dx]
                      for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
        for x, y in fringe:
            bg[y][x] = True

    gray = ImageOps.grayscale(small)
    g = gray.load()
    face_rows = int(rows * 0.62)                   # set contrast from the head, not the shirt
    shirt_rows = int(rows * 0.74)
    tones = [g[x, y] for y in range(face_rows) for x in range(COLS) if not bg[y][x]]
    lo, hi = sorted(tones)[len(tones) // 50], sorted(tones)[-len(tones) // 50]

    grid = []
    for y in range(rows):
        line = []
        for x in range(COLS):
            if bg[y][x]:
                line.append(-1)
                continue
            v = min(1.0, max(0.0, (g[x, y] - lo) / max(1, hi - lo))) ** 1.1
            v = 0.45 * v + 0.55 * v * v * (3 - 2 * v)      # S-curve: crisper features
            t = (BAYER[y % 4][x % 4] + 0.5) / 16 - 0.5
            if y >= shirt_rows:                    # shirt: quieter, then dissolve away
                v *= 0.75
                fade = (y - shirt_rows) / max(1, rows - shirt_rows)
                if fade ** 0.8 > (BAYER[y % 4][x % 4] + 0.5) / 16 * 0.95 + 0.04:
                    line.append(-1)
                    continue
            line.append(min(LEVELS - 1, max(0, round(v * (LEVELS - 1) + t))))
        grid.append(line)

    OUT.write_text(json.dumps({"levels": LEVELS, "grid": grid}, separators=(",", ":")),
                   encoding="utf-8")
    print(f"wrote {COLS}x{rows} portrait to {OUT}")


if __name__ == "__main__":
    main(sys.argv[1])
