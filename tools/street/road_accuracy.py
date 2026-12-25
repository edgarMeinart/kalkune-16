#!/usr/bin/env python3
"""How exact the measured edges are: places read by hand from the orthophoto against the map.

    ... python tools/street/road_accuracy.py --sheets DIR     pictures of the places with a ruler, without the measured edges
    ... python tools/street/road_accuracy.py                  the table: data/detail/road_checks.json against the map

A place is a cut across a road: from the point `at` along `across`, `left` and `right` are the edges in metres, read in the picture
before the measured value was seen. The places were a random draw over the classes of roads (seed 7), without those under trees.
"""
import json, os, pickle, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import road_measure as M  # noqa: E402
import road_rasters as R  # noqa: E402
from road_map import Map  # noqa: E402

FILE = os.path.join(ROOT, 'data', 'detail', 'road_checks.json')
COUNT = {'main': 10, 'street': 14, 'service': 6, 'track': 4}


def places():
    m = Map(None, False, lambda s: None)
    m.measure()
    rng, out = np.random.default_rng(7), []
    for cls, n in COUNT.items():
        rows = []
        for l in m.links:
            if l.cls != cls or l.n not in m.of or l.level:
                continue
            x, s0, s1, _ = m.of[l.n]
            k = np.flatnonzero((x.t > s0 + m.ends[l.n, 0].cut + 6) & (x.t < s1 - m.ends[l.n, 1].cut - 6))
            rows += [(l, x, i) for i in k[::10]]
        rng.shuffle(rows)
        got = 0
        for l, x, i in rows:
            D = np.arange(-9, 9.1, 0.5)
            over = m.r.sample('over', x.c[i, 0] + x.norm[i, 0] * D, x.c[i, 1] + x.norm[i, 1] * D)
            t = int((x.c[i, 0] - R.X0) // R.SIDE), int((x.c[i, 1] - R.Z0) // R.SIDE)
            if (over > 20).mean() < 0.08 and t in m.r.built:
                out.append((l, x, i))
                got += 1
                if got == n:
                    break
    return m, out


def main():
    if '--sheets' in sys.argv:
        m, rows = places()
        from PIL import Image, ImageDraw
        folder, P = sys.argv[sys.argv.index('--sheets') + 1], 40
        os.makedirs(folder, exist_ok=True)
        for a in range(0, len(rows), 6):
            im = Image.new('RGB', (2 * 18 * P + 10, 3 * 9 * P + 20))
            d = ImageDraw.Draw(im)
            for q, (l, x, i) in enumerate(rows[a:a + 6]):
                X, Y = np.meshgrid(np.linspace(-9, 9, 18 * P, endpoint=False), np.linspace(-4.5, 4.5, 9 * P, endpoint=False))
                px, pz = x.c[i, 0] + x.norm[i, 0] * X + x.dir[i, 0] * Y, x.c[i, 1] + x.norm[i, 1] * X + x.dir[i, 1] * Y
                ox, oy = (q % 2) * (18 * P + 10), (q // 2) * (9 * P + 10)
                im.paste(Image.fromarray(m.r.sample('rgb', px, pz).copy()), (ox, oy))
                for v in range(-9, 10):
                    u = ox + (v + 9) * P
                    d.line([u, oy + 4.5 * P - (9 if v % 5 else 16), u, oy + 4.5 * P + (9 if v % 5 else 16)], fill=(255, 255, 0), width=1)
                    d.text((u + 2, oy + 4.5 * P + 8), str(v), fill=(255, 255, 0), font_size=13)
                d.text((ox + 4, oy + 2), f'#{a + q} {l.cls}', fill=(255, 0, 0), font_size=20)
            im.save(os.path.join(folder, f'check_{a // 6}.png'))
        return
    m = Map(None, False, lambda s: None)
    m.measure()
    err = []
    print('| # | road | class | left: by hand / map | right: by hand / map | contrast |\n|---|---|---|---|---|---|')
    for n, h in json.load(open(FILE, encoding='utf-8')).items():
        at, across = np.array(h['at']), np.array(h['across'])
        near = []
        for l in m.links:
            if l.road['id'] == h['road'] and l.n in m.of:
                x, s0, s1, _ = m.of[l.n]
                k = np.flatnonzero((x.t >= s0) & (x.t <= s1))
                near += [(abs((x.c[i] - at) @ [across[1], -across[0]]) + 0.1 * np.hypot(*(x.c[i] - at)), i, l, x) for i in k]
        if not near:
            continue
        _, i, l, x = min(near, key=lambda q: q[:2])
        side, base = np.sign(x.norm[i] @ across), (x.c[i] - at) @ across
        v = sorted((base + side * float(x.l[i]), base + side * float(x.r[i])), reverse=True)
        con = [float(np.nan_to_num(x.con[s][i])) for s in ('lr' if side > 0 else 'rl')]
        for a, b, c in ((h['left'], v[0], con[0]), (h['right'], v[1], con[1])):
            if a is not None:
                err.append((b - a if a == h['left'] else a - b, c))
        f = lambda a, b: f'{a:+.1f} / {b:+.1f}' if a is not None else f'hidden / {b:+.1f}'
        print(f'| {n} | {l.road["name"] or l.road["id"]} | {l.cls} | {f(h["left"], v[0])} | {f(h["right"], v[1])} | {con[0]:.2f} {con[1]:.2f} |')
    e = np.array(err)
    for name, k in (('all edges', e[:, 1] > -9), ('measured edges', e[:, 1] > M.UNSEEN)):
        q = e[k, 0]
        print(f'{name}: {len(q)}; mean absolute error {np.abs(q).mean():.2f} m, median {np.median(np.abs(q)):.2f} m, 90 % below {np.percentile(np.abs(q), 90):.2f} m, bias {q.mean():+.2f} m (+ = the map is wider)')


if __name__ == '__main__':
    main()
