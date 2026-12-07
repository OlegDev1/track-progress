#!/usr/bin/env python3
"""Draw the app icons: five vertical "voice" bars in the mood-scale colors (1 blue … 5 orange) on a dark tile.

    pip install pillow
    python3 tools/make_icons.py

Writes to app/: icon-192.png, icon-512.png (rounded square, purpose "any")
and icon-maskable-512.png (full-bleed background, artwork inside the 80% safe zone, purpose "maskable").
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / 'app'
BG = (20, 23, 31)
COLS = [(79, 99, 174), (131, 146, 198), (169, 165, 152), (221, 177, 90), (236, 141, 78)]  # --r1 … --r5
HEIGHTS = [0.34, 0.58, 0.86, 0.6, 0.38]


def draw(size: int, safe: float, rounded: bool) -> Image.Image:
    s = size * 4  # draw large and downscale for smooth edges
    im = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if rounded:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.225), fill=BG)
    else:
        d.rectangle([0, 0, s, s], fill=BG)
    box = s * safe
    x0 = (s - box) / 2
    bw = box * 0.1
    gap = (box - len(HEIGHTS) * bw) / (len(HEIGHTS) - 1)
    for i, (h, c) in enumerate(zip(HEIGHTS, COLS)):
        bh = box * h
        x = x0 + i * (bw + gap)
        y = (s - bh) / 2
        d.rounded_rectangle([x, y, x + bw, y + bh], radius=bw / 2, fill=c)
    return im.resize((size, size), Image.LANCZOS)


if __name__ == '__main__':
    draw(192, 0.56, True).save(OUT / 'icon-192.png')
    draw(512, 0.56, True).save(OUT / 'icon-512.png')
    draw(512, 0.46, False).save(OUT / 'icon-maskable-512.png')
    print('Icons written to', OUT)
