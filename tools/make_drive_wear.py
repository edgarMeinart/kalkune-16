"""Bake the two local, metre-aligned strips used by autumn.js on the drive at 16.

Run with the project Python. The streets are projected in game X,Z. Use one
scalar for recessed damage, repair tone and worn paint. Fine gravel comes
from the existing asphalt normal and colour maps. No photograph is sampled.
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

PPM = 32
WIDTH = 112
OUT = Path(__file__).resolve().parents[1] / 'web/public/drive-wear.webp'


def strip(rng, side):
    # Front: u = X + 27, v = Z + 14. Side: u = Z - 2, v = X - 62.
    shape = ((20 if side else 16) * PPM, WIDTH * PPM)
    v, u = np.indices(shape, dtype='f') / PPM
    if side:
        along, across, lo, hi = u + 2, v + 62, 72, 78
    else:
        along, across, lo, hi = u - 27, v - 14, -11.75, -5.75

    def noise(scale, stretch=1):
        coarse = rng.standard_normal((round(shape[0] / scale), round(shape[1] / (scale * stretch))), dtype='f')
        return np.asarray(Image.fromarray(coarse).resize(shape[::-1], Image.Resampling.BICUBIC))

    def weather():
        return 0.045 * noise(8) + 0.017 * noise(2) + 0.007 * noise(1)

    a, b = along + weather(), across + weather()
    grain, grime = noise(1), noise(19)
    value = 132 + 9 * noise(60) + 6 * grime + 3 * grain
    # Longitudinal paving joint, traffic tracks and fragments of old repairs.
    for offset in (-1.9, -0.5, 0.5, 1.9):
        track = across - (lo + hi) / 2 - offset - 0.09 * noise(30, 6)
        value -= 12 * np.exp(-14 * track ** 2) * np.clip(0.7 + noise(14, 8), 0, 1)
    seam = across - (lo + hi) / 2 + 0.06 * noise(32, 2) + 0.009 * grain
    value -= 42 * np.exp(-900 * seam ** 2)
    for _ in range(34):
        x = rng.uniform(4, 74) if side else rng.uniform(-23, 81)
        y = rng.uniform(lo, hi)
        d = np.maximum(abs(a - x) - rng.uniform(0.32, 2.6), abs(b - y) - rng.uniform(0.2, 1.1))
        value += (d < 0) * rng.uniform(-37, 19) - 48 * np.exp(-700 * d ** 2)

    # Branched fractures. Displace on several scales, fading to small broken
    # islands around the wheel tracks and to single cracks on sound pavement.
    cracks = Image.new('L', shape[::-1])
    pen = ImageDraw.Draw(cracks)
    def split(x, y, angle, length, depth):
        shade = rng.integers(125, 255)
        for i in range(length):
            theta = angle + rng.normal(0, 0.48)
            step = rng.uniform(1, 5)
            xx, yy = x + step * np.cos(theta), y + step * np.sin(theta)
            pen.line((x, y, xx, yy), int(shade), width=1 + int(depth == 2 and rng.random() < 0.34))
            if depth and rng.random() < 0.15:
                split(xx, yy, angle + rng.choice([-1, 1]) * 1.1, rng.integers(3, 14), depth - 1)
            x, y = xx, yy
            angle += rng.normal(0, 0.19)

    for _ in range(185):
        x = rng.uniform(0, (86 if side else 112) * PPM)
        y = rng.uniform(5 if side else 2, 16 if side else 10) * PPM
        split(x, y, rng.uniform(-np.pi, np.pi), rng.integers(7, 42), 2)
    lines = np.asarray(cracks, dtype='f') / 255
    value -= 92 * lines + 82 * ndi.gaussian_filter(lines, 1.4)

    # Eroded pockets with a pale aggregate halo, dark fractured lip and
    # irregular gravel bed. Shapes are in metres, independent of tile UVs.
    for _ in range(43):
        x = rng.uniform(4, 75) if side else rng.uniform(-23, 80)
        y = rng.uniform(lo - 0.45, hi + 0.45)
        radius = rng.uniform(0.10, 0.41)
        sel = (abs(a - x) < 1.3) & (abs(b - y) < 0.9)
        da, db = a[sel] - x, b[sel] - y
        da += rng.uniform(-0.74, 0.74) * db
        da *= rng.uniform(0.47, 1.0)
        theta = np.arctan2(da, db)
        d = np.hypot(da, db) - radius * (1 + 0.24 * np.sin(3 * theta + x) + 0.15 * np.cos(5 * theta + y))
        scatter = grain[sel]
        value[sel] += np.exp(-55 * d ** 2) * (22 + 15 * scatter)
        value[sel] = np.where(d < 0, 78 + 17 * scatter + 11 * grime[sel], value[sel])
        value[sel] -= 58 * np.exp(-590 * d ** 2)
    value = np.clip(value, 6, 166)

    if side:
        paint = (along >= 11.9) & (along < 57.35) & (across > 67.12) & (across < 71.78)
        phase = (along - 12.0) / 2.65
        covers = [(21.5, 68.15), (16.9, 77.32), (46.2, 74.2)]
    else:
        paint = (along > -18.3) & (along < -4.95) & (across > -5.60) & (across < -0.94)
        phase = (along + 18.17) / 2.56
        covers = [(-16.6, -3.2), (25.1, -7.5), (61.2, -10.0)]
    pigment = np.clip(0.74 + 0.28 * noise(8) + 0.29 * grain, 0, 1)
    marks = paint & (abs(phase - phase.round()) < 0.022) & (value > 85)
    value[marks] += (247 - value[marks]) * pigment[marks]
    for x, y in covers:
        d = np.hypot(along - x, across - y)
        value[abs(d - 0.42) < 0.055] *= 0.64
        value[d < 0.36] = 92
        value[abs(d - 0.32) < 0.018] = 154
        value[(d < 0.29) & ((np.cos(80 * d) > 0) | (abs(across - y) < 0.026))] = 53
    return value.astype(np.uint8)


if __name__ == '__main__':
    rng = np.random.default_rng(1618)
    atlas = np.vstack([strip(rng, False), strip(rng, True)])
    Image.fromarray(atlas).save(OUT, quality=87, method=6)
