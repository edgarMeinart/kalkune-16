#!/usr/bin/env python3
"""The trees of the yard of Selhoztekhnika, Kalkūnes iela 19 (AGENTS.md section 2r, no. 8), from the laser scan: writes
`data/selhoz.json`: {"clear": [ring], "trees": [[x, z, height, class], ...]} in the game frame, as `data/yards.json`.

`clear` = the place where no random tree of the site stands; the trees of the scan stand there. The class is `d` (a
deciduous tree), `s` (a bush or a young tree, lower than 4.5 m), and `l` for the old lime trees at the fence (photos of 2011).

Run: uv run --no-project --with numpy --with pillow python tools/extract_selhoz.py [--check out.png]
Source: the LAS tile 2443-42-21 (data/lidar/, tools/extract_ground.py downloads it). Inside the site only (x < 304): the
plants east of it are those of the tile 18 x 8.
"""
import json, math, os, sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from extract_ground import fetch  # noqa: E402
from extract_yards import inside  # noqa: E402
from geo import Frame  # noqa: E402

F = Frame()
BOX = (150, -200, 304, 62)                        # game x0, z0, x1, z1
DEG = 48.75                                       # the frame of the works: origin (257, -34), x along Kalkūnes iela, y to the street
C, S = math.cos(math.radians(DEG)), math.sin(math.radians(DEG))
W = lambda u, v: (round(257 + u * C - v * S, 1), round(-34 + u * S + v * C, 1))
CLEAR = [[W(-138, -74), W(-45, -92), W(52, -60), W(74, -36), W(74, 56), W(-60, 56), W(-70, 49), W(-77, 22), W(-138, 10)]]
# the buildings of build_selhoz.py: centre x, z, turn in degrees, half sizes along and across
HOUSES = [(*W(-29, -1.5), DEG, 23.5, 44), (*W(24, 9), DEG, 31.5, 11.5), (195.6, -146.5, 136.75, 43, 11), (299.8, -101.5, 51.5, 20.5, 7.5), (309.7, -46.2, 48.75, 25.5, 11.5),
          (171.1, -87, 49.6, 19.3, 6), (173.5, -60.6, 51.8, 5, 3)]
# the gravel of the yard, the fuel point, the 2 inner courts (the scan has machines there as plants), the columns: no tree
OPEN = [[W(-77, -71), W(2, -71), W(2, -44), W(-51, -44), W(-51, 46), W(-77, 46)], [W(-114, -31), W(-76, -31), W(-76, 23), W(-114, 23)],
        [W(-26, -46), W(2, -46), W(2, -32), W(56, -32), W(56, 5), W(-6, 5), W(-6, -3), W(-26, -3)], [W(-1.5, 24.5), W(56.5, 24.5), W(56.5, 46.5), W(-1.5, 46.5)]]
# the fence (a tree does not stand in it)
FENCE = [W(-51.1, 46.9), W(71.5, 47.3), W(71.5, 1.0)]
TOP_MIN, BUSH_MIN = 4.5, 2.2


def canopy():
    x0, z0, x1, z1 = BOX
    g = json.load(open(os.path.join(ROOT, 'data', 'ground.json')))
    G = np.fromfile(os.path.join(ROOT, 'data', g['file']), '<i2').reshape(g['nz'], g['nx']) / 1000 + g['base']
    chm = np.zeros((z1 - z0, x1 - x0))
    path = fetch('2443-42-21')
    with open(path, 'rb') as fh:
        head = fh.read(375)
    off, size = np.frombuffer(head, '<u4', 1, 96)[0], np.frombuffer(head, '<u2', 1, 105)[0]
    count, scale, shift = np.frombuffer(head, '<u4', 1, 107)[0], np.frombuffer(head, '<f8', 3, 131), np.frombuffer(head, '<f8', 3, 155)
    dt = np.dtype({'names': ['x', 'y', 'z', 'c'], 'formats': ['<i4', '<i4', '<i4', 'u1'], 'offsets': [0, 4, 8, 15], 'itemsize': int(size)})
    p = np.fromfile(path, dt, int(count), offset=int(off))
    p = p[np.isin(p['c'] & 0x1f, (3, 4, 5))]
    dE, dN, h = p['x'] * scale[0] + shift[0] - F.E, p['y'] * scale[1] + shift[1] - F.N, p['z'] * scale[2] + shift[2]
    x, z = F.x + dE * F.ex[0] + dN * F.ex[1], F.z + dE * F.ez[0] + dN * F.ez[1]
    k = (x > x0) & (x < x1) & (z > z0) & (z < z1)
    x, z, h = x[k], z[k], h[k]
    hh = h - G[np.rint(z - g['z0']).astype(int), np.rint(x - g['x0']).astype(int)]
    np.maximum.at(chm, ((z - z0).astype(int), (x - x0).astype(int)), hh)
    q = np.pad(chm, 1, mode='edge')
    n, m = chm.shape
    return sum(q[a:a + n, b:b + m] for a in range(3) for b in range(3)) / 9


def main():
    s = canopy()
    x0, z0 = BOX[:2]
    n, m = s.shape

    def free(x, z, h):
        if not any(inside(r, x, z) for r in CLEAR) or any(inside(r, x, z) for r in OPEN):
            return False
        for (ax, az), (bx, bz) in zip(FENCE, FENCE[1:]):
            t = min(1, max(0, ((x - ax) * (bx - ax) + (z - az) * (bz - az)) / ((bx - ax) ** 2 + (bz - az) ** 2)))
            if math.hypot(x - ax - t * (bx - ax), z - az - t * (bz - az)) < 1.3:
                return False
        for cx, cz, deg, hu, hv in HOUSES:
            c, q = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            u, v = (x - cx) * c + (z - cz) * q, -(x - cx) * q + (z - cz) * c
            if math.hypot(max(abs(u) - hu, 0), max(abs(v) - hv, 0)) < (1.0 + .32 * h if h >= TOP_MIN else 1.2):      # no crown in a wall
                return False
        return True

    def pick(lo, hi, gap_of, taken, cap):
        cand = []
        for j in range(n):
            for i in range(m):
                h = s[j, i]
                if lo <= h < hi and h >= s[max(0, j - 1):j + 2, max(0, i - 1):i + 2].max() - 1e-9:
                    cand.append((h, x0 + i + .5, z0 + j + .5))
        out = []
        for h, x, z in sorted(cand, reverse=True):
            if len(out) < cap and free(x, z, h) and all((x - q[0]) ** 2 + (z - q[1]) ** 2 >= max(gap_of(h), gap_of(q[2]) * .8) ** 2 for q in taken + out):
                out.append((x, z, float(h)))
        return out

    trees = pick(TOP_MIN, 99, lambda h: max(3.0, .27 * h), [], 150)
    bushes = pick(BUSH_MIN, TOP_MIN, lambda h: 3.2, trees, 60)
    street = lambda x, z: -(x - 257) * S + (z + 34) * C > 46.0         # between the fence and Kalkūnes iela
    rows = [[x, z, round(h, 1), 'l' if street(x, z) and h > 11 else 'd'] for x, z, h in trees] + [[x, z, round(h, 1), 's'] for x, z, h in bushes]
    json.dump(dict(clear=CLEAR, trees=rows), open(os.path.join(ROOT, 'data', 'selhoz.json'), 'w'), separators=(',', ':'))
    print(f'selhoz: {len(trees)} trees ({sum(r[3] == "l" for r in rows)} limes at the street), {len(bushes)} bushes, highest {max(r[2] for r in rows)} m')
    if '--check' in sys.argv:
        from PIL import Image, ImageDraw
        im = Image.fromarray((np.clip(s / 22, 0, 1) * 255).astype(np.uint8)).convert('RGB').resize((m * 5, n * 5))
        d = ImageDraw.Draw(im)
        for x, z, h, c in rows:
            q = ((x - x0) * 5, (z - z0) * 5)
            d.ellipse((q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4), outline={'l': (160, 255, 120), 'd': (255, 140, 40), 's': (120, 160, 255)}[c], width=2)
        for cx, cz, deg, hu, hv in HOUSES:
            c, q = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            d.polygon([((cx + a * hu * c - b * hv * q - x0) * 5, (cz + a * hu * q + b * hv * c - z0) * 5) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], outline=(255, 0, 0))
        for r in CLEAR + OPEN:
            d.polygon([((x - x0) * 5, (z - z0) * 5) for x, z in r], outline=(255, 255, 0))
        im.save(sys.argv[sys.argv.index('--check') + 1])


if __name__ == '__main__':
    main()
