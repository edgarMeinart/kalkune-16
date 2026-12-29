#!/usr/bin/env python3
"""Draws two sources of icons for the new game (Kalkune #287): fast travel and the artillery strike. No image generator is in it.

  uv run --no-project --with pillow --with numpy python tools/draw_field_icons.py <directory>

travel.png, strike.png: 1024 px, transparent. The icons of Kalkune come from them with its tools/icons.py (48 real px, one outline px), so
a line here is a whole number of these pixels wide. The light is that of the other icons: a warm low sun from the right, a cold shade at
the left. claymore.png and binoculars.png come from the models (blender/build_field_kit.py --icons).
"""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

SIDE, CELL = 1024, 1024 / 46             # px; one real pixel of the icon
INK, CREAM, GOLD, BROWN = (18, 18, 26), (242, 228, 209), (213, 150, 75), (124, 74, 45)
RED = ((104, 36, 40), (181, 71, 58), (228, 100, 79), (243, 160, 122))          # from the shade to the sun
STEEL = ((62, 72, 92), (112, 118, 122), (160, 156, 146), (236, 214, 176))
FIRE = ((124, 48, 34), (228, 100, 60), (246, 170, 84), (252, 236, 190))


def c(*v):
    """Real pixels to px."""
    return tuple(round(x * CELL) for x in v)


class Page:
    def __init__(self):
        self.image = Image.new("RGBA", (SIDE, SIDE))

    def shape(self, points, tones, sun=(0.8, -0.45), rim=1.0):
        """A closed form in three bands of light across `sun`, with an outline of `rim` real pixels."""
        mask = Image.new("L", (SIDE, SIDE))
        ImageDraw.Draw(mask).polygon([c(*p) for p in points], fill=255)
        self.paint(mask, tones, sun, rim)

    def paint(self, mask, tones, sun, rim):
        on = np.asarray(mask) > 127
        ys, xs = np.nonzero(on)
        way = xs * sun[0] + ys * sun[1]
        lo, hi = np.percentile(way, [2, 98])
        t = (way - lo) / max(1.0, hi - lo)
        band = np.select([t < 0.26, t < 0.66, t < 0.90], [0, 1, 2], 3)
        a = np.asarray(self.image).copy()
        if rim:
            r = round(rim * CELL)
            edge = Image.new("L", (SIDE, SIDE))
            pen = ImageDraw.Draw(edge)
            step = on & ~(np.roll(on, 1, 0) & np.roll(on, -1, 0) & np.roll(on, 1, 1) & np.roll(on, -1, 1))
            for y, x in np.argwhere(step)[::5]:
                pen.ellipse((x - r, y - r, x + r, y + r), fill=255)
            a[(np.asarray(edge) > 0) & ~on] = (*INK, 255)
        a[ys, xs, :3], a[ys, xs, 3] = np.array(tones)[band], 255
        self.image = Image.fromarray(a)

    def round(self, x, y, rx, ry, tones, **more):
        self.shape([(x + rx * math.cos(k), y + ry * math.sin(k)) for k in np.linspace(0, math.tau, 48, endpoint=False)], tones, **more)


def flat(colour):
    return (colour,) * 4


def arc(a, top, b, n=40):
    """n + 1 points of the curve from a to b that passes `top`."""
    m = [2 * top[i] - (a[i] + b[i]) / 2 for i in (0, 1)]
    return [tuple((1 - t) ** 2 * a[i] + 2 * t * (1 - t) * m[i] + t * t * b[i] for i in (0, 1)) for t in np.linspace(0, 1, n + 1)]


def ribbon(points, wide):
    """A band along `points`; `wide(t)` = half of its width."""
    left, right = [], []
    for i, (x, y) in enumerate(points):
        (x0, y0), (x1, y1) = points[max(i - 1, 0)], points[min(i + 1, len(points) - 1)]
        d = math.hypot(x1 - x0, y1 - y0)
        w = wide(i / (len(points) - 1))
        left.append((x - (y1 - y0) / d * w, y + (x1 - x0) / d * w))
        right.append((x + (y1 - y0) / d * w, y - (x1 - x0) / d * w))
    return left + right[::-1]


def travel():
    """From a dot to a pin of the map, in one swift arc."""
    p = Page()
    p.round(35.0, 40.5, 8.6, 3.4, flat(BROWN))                                      # the ground under the pin
    p.round(35.0, 40.5, 4.6, 1.7, flat(INK), rim=0)
    way = arc((7.0, 34.0), (8.6, 14.6), (17.0, 14.6))
    p.shape(ribbon(way, lambda t: 1.1 + 0.5 * t), (GOLD, GOLD, CREAM, CREAM), sun=(0.7, -0.7))
    p.shape([(16.4, 9.0), (23.2, 14.6), (16.4, 20.2)], (CREAM,) * 4)
    p.shape(ribbon(way[-7:], lambda t: 1.6), (CREAM,) * 4, rim=0)                   # the head and its shaft are one
    p.round(7.0, 37.6, 4.8, 4.8, (GOLD, GOLD, CREAM, CREAM))
    p.round(7.0, 37.6, 1.7, 1.7, flat(INK), rim=0)
    x, y, r = 35.0, 12.4, 9.8                                                       # the pin: a round head that runs into its point
    a = math.acos(r / 28.0)
    head = [(x + r * math.cos(k), y + r * math.sin(k)) for k in np.linspace(math.pi / 2 + a, math.tau + math.pi / 2 - a, 48)]
    p.shape(head + [(x, y + 28.0)], RED)
    p.round(x, y, 4.0, 4.0, (GOLD, CREAM, CREAM, CREAM))
    return p.image


def shell(p, x, y, size, turn):
    """A falling shell, its nose down at (x, y); `turn` = the lean of its way (rad)."""
    def at(u, v):
        u, v = u * size, v * size
        return x + u * math.cos(turn) + v * math.sin(turn), y + u * math.sin(turn) - v * math.cos(turn)
    side = [(0.0, 0.0), (1.5, 2.4), (2.4, 5.4), (2.6, 8.0), (2.6, 13.0), (1.7, 15.2)]
    p.shape([at(u, v) for u, v in side] + [at(-u, v) for u, v in side[::-1]], STEEL)
    p.shape([at(0, 0.2), at(1.5, 2.6), at(1.9, 4.2), at(-1.9, 4.2), at(-1.5, 2.6)], (BROWN, GOLD, GOLD, CREAM), rim=0)
    p.shape([at(-2.6, 10.4), at(2.6, 10.4), at(2.6, 12.0), at(-2.6, 12.0)], (BROWN, GOLD, GOLD, CREAM), rim=0)
    return at


def strike():
    """Two shells come down, and one has struck."""
    p = Page()
    lean = 0.42
    for x, y, size, lines in ((19.0, 22.0, 1.3, [(0.0, 20.8, 24.0)]), (34.6, 29.0, 1.3, [(-2.0, 21.0, 25.5), (1.4, 21.0, 30.6)])):
        def line(u, a, b, w=0.75):
            q = [(x + u * math.cos(lean) + v * math.sin(lean), y + u * math.sin(lean) - v * math.cos(lean)) for v in (a, b)]
            p.shape(ribbon(q, lambda t: w), flat(CREAM), rim=0.8)
        for u, a, b in lines:
            line(u, a, b)
        shell(p, x, y, size, lean)
    # the burst: a fan of fire over the ground, the earth thrown up beside it
    x, y = 16.0, 43.6
    spikes, rows = 9, []
    for i in range(2 * spikes + 1):
        k = math.pi + math.pi * i / (2 * spikes)
        far = (17.2 if i % 4 == 1 else 13.0) if i % 2 else 8.4
        rows.append((x + far * math.cos(k) * 1.02, y + far * math.sin(k)))
    p.shape(rows, (FIRE[0], FIRE[1], FIRE[1], FIRE[2]))
    inner = [(x + 0.66 * (q[0] - x), y + 0.66 * (q[1] - y)) for q in rows]
    p.shape(inner, (FIRE[1], FIRE[2], FIRE[2], FIRE[2]), rim=0)
    p.shape([(x + 0.34 * (q[0] - x), y + 0.36 * (q[1] - y)) for q in rows], flat(FIRE[3]), rim=0)
    p.shape([(2.0, 45.0), (3.6, 42.4), (9.0, 41.6), (15.0, 42.6), (23.0, 41.4), (31.0, 42.4), (34.0, 45.0)], (BROWN, BROWN, BROWN, GOLD))
    for u, v, w in ((2.4, 29.6, 1.1), (35.6, 37.0, 1.1)):
        p.shape([(u - w, v - w), (u + w, v - w), (u + w, v + w), (u - w, v + w)], flat(BROWN), rim=0.8)
    return p.image


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for make in (travel, strike):
        make().save(out / f"{make.__name__}.png")
        print(out / f"{make.__name__}.png")
