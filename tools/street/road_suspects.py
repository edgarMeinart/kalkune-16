#!/usr/bin/env python3
"""Roads of the map that no evidence shows where the map puts them: for a person to look at (the answers go to data/detail/road_axes.json).

    ... python tools/street/road_suspects.py

For each 25 m of a road the band under its axis is compared with the ground beside it, in the picture of 2010-2011, in that of
2016-2018 and in the scan. A window is a suspect when no source shows a band there, or when a much clearer band runs 3 to 14 m
beside it, or when both edges came from the rule although the ground is open. Windows under trees are left out. `settle` finds the clearest band along a whole strand, `crop` draws a place with the present outlines.
"""
import json, math, os, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import road_measure as M  # noqa: E402
import road_rasters as R  # noqa: E402
from road_map import Map  # noqa: E402


def mean(v, axis=0):
    ok = ~np.isnan(v)
    return np.where(ok.any(axis), np.where(ok, v, 0).sum(axis) / np.maximum(ok.sum(axis), 1), np.nan)


def contrast(profile, D, width):
    """How much the band at each offset differs from the ground at its two sides (profile: one value for each offset)."""
    out = np.full(len(D), np.nan)
    for i, o in enumerate(D):
        a = np.abs(D - o)
        band, side = profile[a <= width / 2], [profile[(a > width / 2 + 0.7) & (a < width / 2 + 3.7) & ((D - o) * s > 0)] for s in (1, -1)]
        if abs(o) < 15 and not np.isnan(band).all() and all((~np.isnan(q)).any() for q in side):
            out[i] = min(np.nanmean(q) for q in side) - np.nanmean(band)
    return out


def suspects(m):
    old, rows = R.Old(m.r), []
    links = [l for l in m.links if l.cls != 'path' and l.n in m.of and not l.level]
    for l in links:
        x, s0, s1, _ = m.of[l.n]
        a, b = (m.ends[l.n, e].cut for e in ((1, 0) if m.of[l.n][3] else (0, 1)))
        for u in np.arange(s0 + min(a, 8), s1 - min(b, 8) - 6, 25):
            k = np.flatnonzero((x.t >= u) & (x.t < min(u + 25, s1)))
            if len(k) < 6:
                continue
            X, Z = x.c[k, :1] + x.norm[k, :1] * D, x.c[k, 1:] + x.norm[k, 1:] * D
            t = {(int(p), int(q)) for p, q in zip(((X[:, 40] - R.X0) // R.SIDE), ((Z[:, 40] - R.Z0) // R.SIDE))}
            if not t <= m.r.built:
                continue
            L, o = m.looks.at(X, Z), old.sample(X, Z).astype(np.float32)
            free = (L['over'] < 2.2) & ~L['wall']
            mid = np.abs(D) < 3
            if free[:, mid].mean() < 0.5:
                continue
            green = np.where(free, 2 * o[..., 1] - o[..., 0] - o[..., 2], np.nan) / np.maximum(o.sum(-1), 60)
            pale = np.where(free, -o.mean(-1), np.nan)
            w = float(np.clip(np.median(x.l[k] - x.r[k]) * 0.6, 1.8, 4))
            veg, it = np.where(free, L['veg'], np.nan), np.where(free, L['it'], np.nan)
            c = [contrast(mean(v), D, w) / unit for v, unit in ((veg, 0.06), (it, 18.0), (green, 0.035), (pale, 16.0))]
            top = np.nanmax(np.where(np.isnan(np.stack(c)), -9, np.stack(c)), 0)
            at = float(np.median(x.l[k] + x.r[k]) / 2)
            here, there = top[np.abs(D - at) <= 1.5].max(), np.where((np.abs(D - at) >= 3) & (np.abs(D - at) <= 14), top, -9)
            con = min(np.nan_to_num(x.con['l'][k]).mean(), np.nan_to_num(x.con['r'][k]).mean()), max(np.nan_to_num(x.con['l'][k]).mean(), np.nan_to_num(x.con['r'][k]).mean())
            why = 'no band' if here < 0.7 else 'a clearer band beside' if there.max() > here + 1.2 and here < 1.5 else 'both edges by rule' if con[1] < 0.2 else None
            if why:
                q = len(k) // 2
                rows.append(dict(link=l.n, road=l.road['id'], cls=l.cls, u=float(u), x=float(x.c[k[q], 0]), z=float(x.c[k[q], 1]), why=why, here=round(float(here), 2), there=round(float(there.max()), 2), off=float(D[int(np.argmax(there))]), con=[round(float(v), 2) for v in con]))
    return rows, old


WIDTHS = (2.4, 3.2, 4.5, 6.0)
D = np.arange(-20, 20.1, 0.5)


def settle(m, old, chain, rails, others):
    """The band that the pictures and the scan show along a strand: (stations, axis points, normals, offsets of the band, its width,
    gain over the present place, clearness)."""
    pts = []
    for link, turned in chain:
        p = link.pts[::-1] if turned else link.pts
        pts += p if not pts else p[1:]
    P, t, _ = M.resample(pts)
    if len(P) < 16:
        return None
    Q = np.c_[M.smooth(P[:, 0], 2.5), M.smooth(P[:, 1], 2.5)]
    T = np.gradient(Q, axis=0)
    T = np.c_[M.smooth(T[:, 0], 1.5), M.smooth(T[:, 1], 1.5)]
    T /= np.maximum(np.hypot(*T.T), 1e-9)[:, None]
    N = np.c_[T[:, 1], -T[:, 0]]
    X, Z = P[:, :1] + N[:, :1] * D, P[:, 1:] + N[:, 1:] * D
    L, o = m.looks.at(X, Z), old.sample(X, Z).astype(np.float32)
    free = (L['over'] < 2.2) & ~L['wall']
    open_ = np.where(free, 1.0, np.nan)
    layers = [(L['veg'] * open_, 0.06), (L['it'] * open_, 18.0), ((2 * o[..., 1] - o[..., 0] - o[..., 2]) / np.maximum(o.sum(-1), 60) * open_, 0.035), (-o.mean(-1) * open_, 16.0)]
    at = np.arange(6, len(P) - 5, 6)
    S = np.zeros((len(WIDTHS), len(at), len(D)))
    for k, a in enumerate(at):
        rows = slice(max(0, a - 7), a + 8)
        prof = [(mean(v[rows]), u) for v, u in layers]
        shut = free[rows].mean(0) < 0.35
        for w, width in enumerate(WIDTHS):
            c = np.sort(np.stack([np.clip(np.nan_to_num(contrast(q, D, width) / u), -1, 3) for q, u in prof]), 0)
            S[w, k] = np.where(shut, 0, (c[-1] + c[-2]) / 2) * width ** 0.25
        q = np.c_[X[a], Z[a]]
        import shapely
        g = shapely.points(q)
        S[:, k][:, shapely.distance(rails, g) < 3.4] = -3
        near = others.query(shapely.LineString(q).buffer(2), predicate='intersects')
        for i in near:
            if others.owner[i] not in {l.n for l, _ in chain}:
                S[:, k][:, (shapely.distance(others.geometries[i], g) < 2.5) & (np.abs(D) > 2)] = -1
    S[:, :, np.abs(D) > 13] = -9
    best = None
    for w in range(len(WIDTHS)):
        j = M.viterbi(-S[w] + 0.03 * np.abs(D), 0.35, 4)
        v = S[w][np.arange(len(at)), j]
        if best is None or v.mean() > best[0] + 0.05:
            best = v.mean(), w, D[j], v
    _, w, off, v = best
    mid = np.abs(D) <= 1.5
    return at, P, N, off, WIDTHS[w], v - S[w][:, mid].max(1), v


def outline(d, m, to, colour):
    import shapely
    for g in m.hard:
        for p in shapely.get_parts(g):
            q = [to(*c) for c in p.exterior.coords]
            if any(-400 < a < 800 and -400 < b < 800 for a, b in q):
                d.line(q, fill=colour, width=1)


def crop(m, old, x, z, half, px, outlines=True):
    """One picture: 2010-2011, 2016-2018 and the scan side by side, with the present outlines and the houses."""
    from PIL import Image, ImageDraw
    n = int(2 * half * px)
    g = np.linspace(-half, half, n, endpoint=False)
    X, Z = np.meshgrid(x + g, z + g)
    im = Image.fromarray(np.hstack([old.sample(X, Z), m.r.sample('rgb', X, Z), np.repeat(m.r.sample('inten', X, Z)[..., None], 3, 2)]))
    d = ImageDraw.Draw(im)
    for k in range(3 if outlines else 0):
        one = Image.new('RGBA', (n, n))
        e = ImageDraw.Draw(one)
        to = lambda a, b: ((a - x + half) * px, (b - z + half) * px)
        outline(e, m, to, (255, 60, 60, 255))
        for b in m.town['buildings']:
            if math.dist(b['rect'][:2], (x, z)) < half * 1.5 + 25:
                e.line([to(*p) for p in b['pts'] + b['pts'][:1]], fill=(0, 255, 255, 255), width=1)
        im.paste(one, (k * n, 0), one)
    return im, d


def main():
    m = Map(None, False, lambda s: None)
    m.measure()
    rows, old = suspects(m)
    groups = {}
    for r in rows:
        groups.setdefault(r['link'], []).append(r)
    order = sorted(groups.values(), key=lambda g: (-len(g), g[0]['link']))
    for k, g in enumerate(order):
        r = g[len(g) // 2]
        print(k, r['road'], r['cls'], f'{len(g)} windows', f'({r["x"]:.0f},{r["z"]:.0f})', r['why'], r['here'], r['there'], f'at {r["off"]:.0f}', r['con'], flush=True)
    json.dump(order, open(os.path.join(R.OUT, 'suspects.json'), 'w'))


if __name__ == '__main__':
    main()
