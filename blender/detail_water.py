"""The waters of the territory (AGENTS.md section 2u): the real bed, the banks and the running water of the rivers, streams,
ditches and ponds, with what crosses them (culverts with their head walls, passages under a railway, planks for a path).

    blender -b --factory-startup -P blender/detail_water.py -- --tiles i,j[;i,j...] | --all [--check] [--out DIR]

Input: data/detail/water.json (tools/street/water.py: the courses, their levels and widths, measured in the laser scan),
the fine relief of the banks (`.street/water/h_<i>_<j>.npz`) and the ground of the published tiles (`tools/town_ground.mjs
--water`). Output: data/glb/water/w_<i>_<j>.glb, one file for a tile; tools/pack_water.sh packs it for the page.

One surface. The base triangles near a water go (`cut`), one new mesh takes their place. Its outer border has exactly the
vertices and the heights of the base ground, and the height is a function of the place alone (`Waters.ground`), so two tiles
meet at their border. The bed goes on under the water; the water sheet is made of those triangles of the ground that lie
below the level, lifted to it: at the shore both share their vertices, so nothing flickers there and nothing is open.

Whose triangle is it? `claims` names the base triangles of a tile that belong to a water: the grass beside it, never a road.
blender/detail_street.py leaves them alone (roads, fields and yards end there).
"""
import base64
import json
import math
import os
import sys
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STREET = os.path.join(os.path.dirname(ROOT), '.street')
if HERE not in sys.path:
    sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import detail_mill as mill  # noqa: E402

DATA = os.path.join(ROOT, 'data', 'detail', 'water.json')
GRASS, DIRT = 'k16_town_grass', ('k16_town_dirt', 'k16_lake_gravel')        # near the lake its gravel (LAKE.BOX of build_town.py)
ROADS = DIRT + ('k16_town_asphalt', 'k16_town_pavement')
MUD, GRAVEL = 'k16_dt_rd_mud', 'k16_dt_rd_gravel'
WOOD, CONCRETE, BRICK = 'k16_dt_st_wood', 'k16_dt_st_concrete', 'k16_dt_st_brick'
WATER = 'k16_flow_water'
# kind -> (the banks are those of the scan up to here, from here on the base ground stays), m from the water
BAND = {'ditch': (1.3, 3.2), 'drain': (2.2, 4.6), 'stream': (2.4, 5.0), 'canal': (2.4, 5.0), 'river': (5.0, 9.0), 'pond': (2.2, 4.6)}
SPEED = {'river': 0.45, 'stream': 0.55, 'drain': 0.25, 'canal': 0.15, 'ditch': 0.06, 'pond': 0.0}      # m/s on a usual slope
DEEP = 4.0                  # m of water for the value 1 of the vertex colour (pond.js)
WALL = 0.36                 # the thickness of a head wall
EPS = 0.02
LAKE_BOX = (1650, -20, 2300, 455)


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def h01(*parts):
    return zlib.crc32(':'.join(str(p) for p in parts).encode()) / 2 ** 32


FAR = 30.0                  # m: nothing asks for a distance beyond this


def _segments(P, A, B):
    """For each point the nearest of the segments: (distance, segment, place on it 0..1); inf beyond FAR."""
    d, k, t = np.full(len(P), np.inf), np.zeros(len(P), int), np.zeros(len(P))
    if not len(P) or not len(A):
        return d, k, t
    D = B - A
    L2 = np.maximum((D * D).sum(1), 1e-18)
    lo, hi = np.minimum(A, B) - FAR, np.maximum(A, B) + FAR
    size = 24.0
    cell = np.floor(P / size).astype(np.int64)
    key = cell[:, 0] * 1000003 + cell[:, 1]
    order = np.argsort(key, kind='stable')
    starts = np.nonzero(np.diff(key[order], prepend=key[order[0]] - 1))[0]
    for a, b in zip(starts, np.append(starts[1:], len(order))):
        idx = order[a:b]
        c = cell[idx[0]] * size
        m = np.nonzero((lo[:, 0] < c[0] + size) & (hi[:, 0] > c[0]) & (lo[:, 1] < c[1] + size) & (hi[:, 1] > c[1]))[0]
        if not len(m):
            continue
        Am, Dm = A[m], D[m]
        X, Z = P[idx, 0, None] - Am[:, 0], P[idx, 1, None] - Am[:, 1]
        u = np.clip((X * Dm[:, 0] + Z * Dm[:, 1]) / L2[m], 0, 1)
        X -= u * Dm[:, 0]
        Z -= u * Dm[:, 1]
        e = X * X + Z * Z
        q = e.argmin(1)
        row = np.arange(len(q))
        d[idx], k[idx], t[idx] = np.sqrt(e[row, q]), m[q], u[row, q]
    d[d > FAR] = np.inf
    return d, k, t


def _inside(rings, P):
    hit = np.zeros(len(P), bool)
    for A, B in rings:
        lo, hi = np.minimum(A, B).min(0), np.maximum(A, B).max(0)
        m = np.nonzero((P[:, 0] <= hi[0]) & (P[:, 1] >= lo[1]) & (P[:, 1] <= hi[1]))[0]
        for q in range(0, len(m), 4000):
            x, z = P[m[q:q + 4000], 0][:, None], P[m[q:q + 4000], 1][:, None]
            dz = np.where(B[:, 1] == A[:, 1], 1.0, B[:, 1] - A[:, 1])
            c = ((A[:, 1] > z) != (B[:, 1] > z)) & (x < A[:, 0] + (z - A[:, 1]) / dz * (B[:, 0] - A[:, 0]))
            hit[m[q:q + 4000]] ^= c.sum(1) % 2 == 1
    return hit


class Course:
    """A line of water with a width: `at(P)` -> (distance to its edge, negative in it; place along it; side)."""

    def __init__(self, c):
        self.id, self.kind, self.name, self.wet = c['id'], c['kind'], c['name'], c['wet']
        self.pts = np.array(c['pts'], float)
        self.P = self.pts[:, :2]
        self.ln = np.hypot(*np.diff(self.P, axis=0).T)
        self.S = np.r_[0, np.cumsum(self.ln)]
        self.L = float(self.S[-1])
        self.U = np.diff(self.P, axis=0) / np.maximum(self.ln, 1e-9)[:, None]
        self.level, self.hl, self.hr, self.depth = self.pts[:, 2:].T
        # a spring is narrow; a mouth is as wide as the course
        self.culverts = c['culverts']
        self.into = c['into']
        self.box = (*(self.P.min(0) - 16), *(self.P.max(0) + 16))

    def val(self, a, s):
        return np.interp(s, self.S, a)

    def half(self, s, left):
        """The half width at a place, on the left or right side: that of the scan with the small bays of a real shore."""
        import detail_street as ds
        s = np.asarray(s, float)
        q = self.id * 7.0 + np.where(left, 0.0, 3.5)
        bay = {'river': 0.10, 'ditch': 0.22}.get(self.kind, 0.34) * (ds.noise(s * 0.32, q, seed=51) - 0.5) + {'river': 0.03, 'ditch': 0.10}.get(self.kind, 0.16) * (ds.noise(s * 0.95, q, seed=52) - 0.5)
        return np.where(left, self.val(self.hl, s), self.val(self.hr, s)) * (1 + 2 * bay * self._free(s)) * (0.45 + 0.55 * smooth(s / 4.0))

    def _free(self, s):
        """0 at the mouth of a culvert, 1 from 2 m on."""
        out = np.ones(np.shape(s))
        for q in self.culverts:
            for e in (q['s0'], q['s1']):
                out = np.minimum(out, smooth((np.abs(s - e) - 0.5) / 2.0))
        return out

    def point(self, s, o=0.0):
        k = int(np.clip(np.searchsorted(self.S, s, side='right') - 1, 0, len(self.ln) - 1))
        # the direction turns evenly over a bend: the middle of the two parts at a station
        u = self.dir(s)
        p = self.P[k] + self.U[k] * (s - self.S[k])
        return p[0] + u[1] * o, p[1] - u[0] * o

    def dir(self, s):
        a, b = (np.array([np.interp(q, self.S, self.P[:, k]) for k in (0, 1)]) for q in (max(0.0, s - 1.2), min(self.L, s + 1.2)))
        return (b - a) / max(np.hypot(*(b - a)), 1e-9)

    def at(self, P):
        d, k, t = _segments(P, self.P[:-1], self.P[1:])
        s = self.S[k] + t * self.ln[k]
        Q = P - self.P[k]
        left = Q[:, 0] * self.U[k, 1] - Q[:, 1] * self.U[k, 0] >= 0         # the side of (uz, -ux)
        half = self.half(s, left)
        sd = d - half
        for q in self.culverts:                                              # the ground over a culvert is not carved
            if q['shape'] != 'planks':
                sd[(s > q['s0'] + EPS) & (s < q['s1'] - EPS)] = 99.0
        return sd, s, left, half


class Body:
    """Still water, or a river with a measured outline; the level of the part (or of the courses in it)."""

    def __init__(self, b, courses):
        seg = lambda rings: [(np.array(r), np.roll(np.array(r), -1, 0)) for r in rings if len(r) > 2]
        self.rings = seg(b['rings'])
        self.A, self.B = (np.concatenate([r[q] for r in self.rings]) for q in (0, 1))
        self.parts = [dict(p, seg=seg(p['rings']), lines=[courses[i] for i in p['lines']]) for p in b['parts']]
        self.wall = [np.array(w) for w in b.get('wall', [])]
        self.box = (*(self.A.min(0) - 16), *(self.A.max(0) + 16))
        self.kind = 'river' if any(p['kind'] == 'river' for p in self.parts) else 'pond'

    def edge(self, box):
        """The parts of the shore line in a box."""
        lo, hi = np.minimum(self.A, self.B), np.maximum(self.A, self.B)
        m = (lo[:, 0] < box[2]) & (hi[:, 0] > box[0]) & (lo[:, 1] < box[3]) & (hi[:, 1] > box[1])
        return self.A[m], self.B[m]

    def at(self, P):
        lo, hi = P.min(0), P.max(0)
        A, B = self.edge((*(lo - FAR), *(hi + FAR)))
        d = np.minimum(_segments(P, A, B)[0], FAR)
        sd = np.where(_inside(self.rings, P), -d, d)
        # the parts mix over 25 m at their border: no step in the bed where the Laucesa runs into the Daugava
        n = len(P)
        share = np.ones((n, 1))
        if len(self.parts) > 1:
            e = np.stack([np.where(_inside(p['seg'], P), 0.0, np.minimum(_segments(P, *(np.concatenate([r[q] for r in p['seg']]) for q in (0, 1)))[0], 99.0)) for p in self.parts], 1)
            e -= e.min(1, keepdims=True)
            share = np.maximum(0.0, 1 - e / 25.0)
            share /= share.sum(1, keepdims=True)
        level, depth, flow = np.zeros(n), np.zeros(n), np.zeros((n, 2))
        for k, p in enumerate(self.parts):
            m = np.nonzero(share[:, k] > 0)[0]
            if not len(m):
                continue
            w = share[m, k]
            if not p['lines']:
                level[m] += w * p['level']
                depth[m] += w * p['depth']
                continue
            rows = [c.at(P[m]) for c in p['lines']]
            best = np.stack([r[0] for r in rows]).argmin(0)
            for q, (c, r) in enumerate(zip(p['lines'], rows)):
                n_ = m[best == q]
                s, v = r[1][best == q], w[best == q]
                level[n_] += v * c.val(c.level, s)
                depth[n_] += v * p['depth'] * (0.6 + 0.8 * _wave(s, c.id))
                flow[n_] += v[:, None] * np.stack([c.val(np.gradient(c.P[:, a], c.S), s) for a in (0, 1)], 1) * SPEED['river']
        return sd, level, depth, flow


def _wave(s, seed):
    """Pools and shallows along a river, 0..1."""
    return 0.5 + 0.5 * np.sin(s / 17.0 + seed) * np.cos(s / 41.0 + 2 * seed)


class Waters:
    """All waters round a rectangle, and the ground that they make: functions of the place alone."""
    data = None

    def __init__(self, rect, pad=30.0):
        if Waters.data is None:
            Waters.data = json.load(open(DATA, encoding='utf-8'))
            Waters.data['courses'] = [mill.course(c) for c in Waters.data['courses']]
            Waters.courses = {c['id']: Course(c) for c in Waters.data['courses']}
            Waters.bodies = [Body(b, Waters.courses) for b in Waters.data['bodies']]
        hit = lambda b: b[0] < rect[2] + pad and b[2] > rect[0] - pad and b[1] < rect[3] + pad and b[3] > rect[1] - pad
        self.rect = rect
        self.lines = [c for c in Waters.courses.values() if hit(c.box)]
        self.still = [b for b in Waters.bodies if hit(b.box) and (len(b.edge((rect[0] - pad, rect[1] - pad, rect[2] + pad, rect[3] + pad))[0]) or _inside(b.rings, np.array([[(rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2]]))[0])]
        self.fine = {}

    def over(self, P, reach):
        """The points over a pipe or a vault: beside its line up to `reach`."""
        out = np.zeros(len(P), bool)
        for c in self.lines:
            for q in c.culverts:
                R = np.array([c.point(s) for s in np.linspace(q['s0'], q['s1'], max(2, int(q['s1'] - q['s0']) + 1))])
                m = np.nonzero((P > R.min(0) - reach).all(1) & (P < R.max(0) + reach).all(1))[0]
                if len(m):
                    f, d = np.asarray(R[-1] - R[0]), P[m] - R[0]
                    along = d @ f / max(float(np.hypot(*f)), 1e-9)
                    out[m] |= (_segments(P[m], R[:-1], R[1:])[0] < reach) & (along > -1) & (along < np.hypot(*f) + 1)
        return out

    def near(self, P):
        """What a point has to do with the water nearest to it: sd (m to its edge, negative in it), level, depth of its bed,
        half its width, flow, kind, wet; `reach` = where the base ground begins."""
        n = len(P)
        out = dict(sd=np.full(n, 99.0), level=np.zeros(n), depth=np.zeros(n), half=np.full(n, 9.0), flow=np.zeros((n, 2)), wet=np.ones(n, bool),
                   b0=np.ones(n), b1=np.full(n, 2.0), kind=np.full(n, '', object), s=np.zeros(n), of=np.full(n, -1), rank=np.full(n, 99.0))

        def put(m, sd, kind, level, depth, half, flow, wet, s, of):
            b0, b1 = BAND[kind]
            rank = np.where(sd < 0, sd, sd / b1)                        # beside two waters: the nearer one, in the measure of its own banks
            q = m[rank[m] < out['rank'][m]]
            for k, v in (('sd', sd), ('level', level), ('depth', depth), ('half', half), ('flow', flow), ('s', s), ('rank', rank)):
                out[k][q] = v[q]
            out['wet'][q], out['b0'][q], out['b1'][q], out['kind'][q], out['of'][q] = wet, b0, b1, kind, of

        for c in self.lines:
            m = np.nonzero((P[:, 0] > c.box[0]) & (P[:, 0] < c.box[2]) & (P[:, 1] > c.box[1]) & (P[:, 1] < c.box[3]))[0]
            if not len(m):
                continue
            sd, s, left, half = c.at(P[m])
            full = lambda v, a=99.0: _spread(n, m, v, a)
            slope = -np.gradient(c.level, c.S)
            if len(slope) > 9:
                slope = np.convolve(slope, np.ones(9) / 9, 'same')
            v = SPEED[c.kind] * np.clip(0.6 + 14 * c.val(slope, s), 0.4, 1.8)
            u = np.stack([c.val(np.gradient(c.P[:, a], c.S), s) for a in (0, 1)], 1)
            put(m, full(sd), c.kind, full(c.val(c.level, s)), full(c.val(c.depth, s)), full(half), full(u * v[:, None], 0.0), c.wet, full(s), c.id)
        for b in self.still:
            m = np.nonzero((P[:, 0] > b.box[0]) & (P[:, 0] < b.box[2]) & (P[:, 1] > b.box[1]) & (P[:, 1] < b.box[3]))[0]
            if not len(m):
                continue
            sd, level, depth, flow = b.at(P[m])
            full = lambda v, a=99.0: _spread(n, m, v, a)
            put(m, full(sd), b.kind, full(level), full(depth), full(np.full(len(m), 9.0)), full(flow, 0.0), True, full(np.zeros(len(m))), -2)
        if mill.touches(self.rect, 30):
            mill.near(P, out)
        return out

    def along(self, P):
        """A line that runs in or beside a water for the most part."""
        return len(P) > 0 and float((self.near(np.asarray(P, float).reshape(-1, 2))['sd'] < 3.5).mean()) > 0.4

    def scan(self, P):
        """The relief of the scan at the points (nan: no data)."""
        T = _tiles()
        out = np.full(len(P), np.nan)
        ij = np.floor((P - (T['x0'], T['z0'])) / T['size']).astype(int)
        for t in np.unique(ij, axis=0):
            t = tuple(t.tolist())
            if t not in self.fine:
                path = os.path.join(STREET, 'water', f'h_{t[0]}_{t[1]}.npz')
                self.fine[t] = np.load(path) if os.path.exists(path) else None
                if self.fine[t] is not None:
                    self.fine[t] = dict(self.fine[t])
            f = self.fine[t]
            if f is None:
                continue
            m = (ij == t).all(1)
            x, z = (P[m, 0] - f['x0']) / f['cell'], (P[m, 1] - f['z0']) / f['cell']
            i, k = np.floor(x).astype(int), np.floor(z).astype(int)
            tx, tz, h = x - i, z - k, f['h'] / 100.0
            out[m] = (h[k, i] * (1 - tx) + h[k, i + 1] * tx) * (1 - tz) + (h[k + 1, i] * (1 - tx) + h[k + 1, i + 1] * tx) * tz
        return out

    def ground(self, P, base, w, rim=None):
        """The height of the new ground at points with the base height `base`; w = near(P); rim = m to the ground that stays."""
        import detail_street as ds
        sd, L = w['sd'], w['level']
        rough = ds.noise(P[:, 0] * 1.7, P[:, 1] * 1.7, seed=91) - 0.5
        fine = self.scan(P)
        fine = np.where(np.isnan(fine), base, fine)
        out_ = np.maximum(sd, 0)
        line = w['of'] >= 0
        big = w['kind'] == 'river'
        # the bank: at the edge as high as the water, not steeper than the scan can be believed there, and above the water
        low, high = np.where(out_ < 3.0, np.minimum(0.32 * out_, 0.22), -9.0), np.where(big, 1.1, 1.9) * out_
        bank = L + np.clip(fine - L, low, np.maximum(high, low))
        # the bed: it falls at once from the edge, then it is flat, with stones and holes
        t = np.clip(-sd / np.where(line, np.maximum(0.72 * w['half'], 0.2), np.maximum(w['depth'], 0.1) / np.where(big, 0.3, 0.42)), 0, 1)
        bed = L - w['depth'] * (1 - (1 - t) ** 2) - 0.10 * rough * np.minimum(w['depth'], 0.5) * t
        damp = ~w['wet']                                                      # no open water: a soft hollow
        H = np.where(sd < 0, np.where(damp, L - 0.4 * w['depth'] * (1 - (1 - t) ** 2), bed), bank)
        k = 1 - smooth((sd - w['b0']) / (w['b1'] - w['b0']))
        if rim is not None:
            k = k * smooth((rim - 0.04) / 0.62)
        return base + np.where(sd < w['b1'], k, 0.0) * (H - base)


def _spread(n, m, v, fill):
    out = np.full((n, *np.shape(v)[1:]), fill, float)
    out[m] = v
    return out


_T = {}


def _tiles():
    if not _T:
        _T.update(json.load(open(os.path.join(ROOT, 'web', 'public', 'town_meta.json'), encoding='utf-8'))['tiles'])
        _T['set'] = {tuple(t) for t in _T['built']}
    return _T


def rect_of(i, j):
    T = _tiles()
    return T['x0'] + T['size'] * i, T['z0'] + T['size'] * j, T['x0'] + T['size'] * (i + 1), T['z0'] + T['size'] * (j + 1)


def base(i, j):
    """(the surface of a published tile, its file), None when there is none."""
    import detail_street as ds
    path = os.path.join(STREET, 'tiles', f'g_{i}_{j}.json')
    if (i, j) not in _tiles()['set'] or not os.path.exists(path):
        return None
    g = json.load(open(path, encoding='utf-8'))
    return ds.read_ground(g), {k: g.get(k) for k in ('version', 'tile', 'trees')}


def _samples(G, sel):
    """Points in the triangles `sel`, at most 1 m apart: (points, the row in `sel` of each)."""
    A, B, C = (G.V[G.T[sel, q]][:, [0, 2]] for q in range(3))
    size = np.max([np.hypot(*(p - q).T) for p, q in ((A, B), (B, C), (C, A))], 0)
    n = np.clip(np.ceil(size / 1.0).astype(int), 1, 60)
    P, K = [], []
    for v in np.unique(n):
        m = np.nonzero(n == v)[0]
        a, b = np.meshgrid(np.arange(v + 1), np.arange(v + 1))
        ok = a + b <= v
        a, b = a[ok] / v, b[ok] / v
        Q = A[m, None] * (1 - a - b)[None, :, None] + B[m, None] * a[None, :, None] + C[m, None] * b[None, :, None]
        P.append(Q.reshape(-1, 2))
        K.append(np.repeat(m, len(a)))
    return np.concatenate(P), np.concatenate(K)


def moved_in(rect):
    """The roads of the base tile that go, because the photos show them at another place or nowhere (detail_pave.py)."""
    import detail_pave
    t = _tiles()
    i, j = int((rect[0] + rect[2]) / 2 - t['x0']) // t['size'], int((rect[1] + rect[3]) / 2 - t['z0']) // t['size']
    return detail_pave.moved_roads() if os.path.exists(detail_pave.path_of(i, j)) else set()


def claims(G, rect, W=None, planks=True):
    """The base triangles that a water takes: a mask."""
    import detail_street as ds
    W = W or Waters(rect)
    out = np.zeros(len(G.T), bool)
    if not W.lines and not W.still:
        return out
    town = ds.Town.get()
    M = G.V[G.T].mean(1)[:, [0, 2]]
    moved = moved_in(rect)                           # its ground is free like grass
    free = G.mat == GRASS
    paved = np.nonzero(np.isin(G.mat, ROADS))[0]
    for keep in (False, True):
        for r in ds.near(town['roads'], rect, 10):
            if (r['id'] not in moved) == keep and len(paved):
                R = np.asarray(r['pts'], float)
                on = _segments(M[paved], R[:-1], R[1:])[0] < r['width'] / 2 * 1.04 + (0.03 if keep else 0.3)
                free[paved[on]] = not keep
    # the strips of the old stream lines are drawn as dirt in the base tile; a road over them is dirt too
    strip = np.zeros(len(G.T), bool)
    dirt = np.nonzero(np.isin(G.mat, DIRT))[0]
    if len(dirt):
        for r in ds.near(town['streams'], rect, 10):
            R = np.asarray(r['pts'], float)
            strip[dirt] |= _segments(M[dirt], R[:-1], R[1:])[0] < r['width'] / 2 + 0.9             # with the corners of its bends
        for r in [r for r in ds.near(town['roads'], rect, 10) if r['id'] not in moved] + [r for r in ds.near(town['rails'], rect, 10) if r['kind'] != 'rail']:
            R = np.asarray(r['pts'], float)
            strip[dirt] &= _segments(M[dirt], R[:-1], R[1:])[0] > r['width'] / 2 * 1.04 + 0.03
    free |= strip
    sel = np.nonzero(free)[0]
    A = G.V[G.T[sel]][:, :, [0, 2]]
    size = np.max(np.hypot(*(A - M[sel, None]).transpose(2, 0, 1)), 1)
    hit = np.zeros(len(sel), bool)
    for q in range(0, len(sel), 60000):                              # first the middles: most triangles are far from any water
        w = W.near(M[sel[q:q + 60000]])
        hit[q:q + 60000] = w['sd'] < 9.5 + size[q:q + 60000]
    sel = sel[hit]
    if len(sel):
        P, K = _samples(G, sel)
        m = np.zeros(len(P), bool)
        for q in range(0, len(P), 60000):
            w = W.near(P[q:q + 60000])
            m[q:q + 60000] = w['sd'] < w['b1']
        out[sel[np.unique(K[m])]] = True
    out |= strip
    # over a pipe: the bare grass beside the strip of the old stream line
    if G.C.ndim == 1:
        sel = np.nonzero(free & ~out & (G.C[G.T].min(1) < 0.75))[0]
        out[sel[W.over(M[sel], 4.0)]] = True
    # the bank round the mouth of a vault: steep triangles whose middle is behind the wall reach into the opening
    grass = np.nonzero(free)[0]
    T = G.V[G.T[grass]][:, :, [0, 2]]
    for c in W.lines:
        for q in c.culverts:
            if q['shape'] != 'box':
                continue
            for s, e in ((q['s0'], -1), (q['s1'], 1)):
                f = np.asarray(c.dir(s)) * e
                d = T - np.array(c.point(s))
                a, o = d @ f, np.abs(d @ np.array((f[1], -f[0])))
                out[grass[((a > -3.0) & (a < 2.0) & (o < q['w'] / 2 + 1.4)).any(1)]] = True
    # under the planks of a footbridge the path goes
    if planks:
        path = np.nonzero(np.isin(G.mat, DIRT))[0]
        for c in W.lines:
            for q in c.culverts:
                if q['shape'] == 'planks' and len(path):
                    s = (q['s0'] + q['s1']) / 2
                    d = np.hypot(*(M[path] - c.point(s)).T)
                    out[path[d < c.val(c.hl, s) + c.val(c.hr, s) + 1.0]] = True
    X = G.V[G.T]
    cr = np.abs((X[:, 1, 0] - X[:, 0, 0]) * (X[:, 2, 2] - X[:, 0, 2]) - (X[:, 2, 0] - X[:, 0, 0]) * (X[:, 1, 2] - X[:, 0, 2]))
    if out.any():                                    # a needle between two triangles that go
        half = {}
        for t in np.nonzero(out)[0]:
            f = G.T[t].tolist()
            for e in zip(f, f[1:] + f[:1]):
                half[e] = t
        long = np.max([np.hypot(X[:, a, 0] - X[:, b, 0], X[:, a, 2] - X[:, b, 2]) for a, b in ((0, 1), (1, 2), (2, 0))], 0)
        for t in np.nonzero(~out & (cr < 0.3 * long) & (free | (cr < 2e-3)))[0]:
            f = G.T[t].tolist()
            if sum((b, a) in half for a, b in zip(f, f[1:] + f[:1])) >= 2:
                out[t] = True
    return out


def _cut_tris(c):
    """The numbers of the triangles of a cut: `r` = [first, how many, ...], in older files `t` = all of them."""
    r = c.get('r', ())
    return {t for a, n in zip(r[::2], r[1::2]) for t in range(a, a + n)} | set(c.get('t', ()))


def published(i, j):
    """{material: the triangles that the detail file of the tile has taken}."""
    path = os.path.join(ROOT, 'web', 'public', 'detail', f'd_{i}_{j}.glb')
    if not os.path.exists(path):
        if f'detail/d_{i}_{j}.glb' in json.load(open(os.path.join(ROOT, 'web', 'tiles.json'), encoding='utf-8'))['files']:
            sys.exit(f'detail_water.py: d_{i}_{j}.glb is published, but not here: tools/tiles.py pull')
        return {}
    import struct
    with open(path, 'rb') as f:
        g = json.loads(f.read(struct.unpack_from('<I', f.read(20), 12)[0]))
    ex = next((n['extras'] for n in g['nodes'] if n.get('name') == 'detail_extras'), None)
    return json.loads(ex['json']).get('gcut', {}) if ex else {}


def region(i, j):
    """(G, g, W, the mask of the triangles to replace) of a tile, None without ground."""
    b = base(i, j)
    if b is None:
        return None
    G, g = b
    W = Waters(rect_of(i, j))
    cut = claims(G, W.rect, W)
    taken = published(i, j)
    lost = 0
    for m, c in taken.items():
        if G.counts.get(m) == c['n']:
            hit = cut & (G.mat == m) & np.isin(G.num, sorted(_cut_tris(c)))
            lost += int(hit.sum())
            cut &= ~hit
    return [G, g, W, cut, lost]


def border(G, cut):
    """The directed edges round the region (the region on their left as in the triangles)."""
    half = {}
    for t in np.nonzero(cut)[0]:
        f = G.T[t].tolist()
        if len(set(f)) == 3:
            for e in zip(f, f[1:] + f[:1]):
                half[e] = t
    return [e for e in half if (e[1], e[0]) not in half]


_REG = {}


def cached(i, j):
    if (i, j) not in _REG:
        while len(_REG) > 14:
            _REG.pop(next(iter(_REG)))
        _REG[(i, j)] = region(i, j)
    return _REG[(i, j)]


class Tile:
    """The waters of one tile: `build` makes the ground, the water, the walls and the plants."""

    def __init__(self, i, j):
        self.ij, self.rect = (i, j), rect_of(i, j)
        self.G, self.g, self.W, self.cut, self.lost = cached(i, j)[:5]
        self.rnd = np.random.default_rng(zlib.crc32(f'water:{i}:{j}'.encode()))
        self.report = {}

    # ---- the points

    def rims(self):
        """The edges where the base ground stays: those of this region that are not on the border of the tile, and those of the
        tiles beside it near that border (both tiles must see the same)."""
        x0, z0, x1, z1 = self.rect
        out = []
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                q = (self.ij[0] + di, self.ij[1] + dj)
                r = cached(*q) if q in _tiles()['set'] else None
                if r is None:
                    continue
                G, cut = r[0], r[3]
                a, b, c, d = rect_of(*q)
                e = np.array(border(G, cut), int).reshape(-1, 2)
                A, B = G.V[e[:, 0]][:, [0, 2]], G.V[e[:, 1]][:, [0, 2]]
                on = np.zeros(len(e), bool)
                for k, v in ((0, a), (0, c), (1, b), (1, d)):
                    m = (np.abs(A[:, k] - v) < 6e-3) & (np.abs(B[:, k] - v) < 6e-3)
                    if m.any():
                        on[m] = self._goes_on(q, k, v, (A[m, 1 - k] + B[m, 1 - k]) / 2)
                near = (np.minimum(A, B)[:, 0] < x1 + 3) & (np.maximum(A, B)[:, 0] > x0 - 3) & (np.minimum(A, B)[:, 1] < z1 + 3) & (np.maximum(A, B)[:, 1] > z0 - 3)
                m = ~on & near
                out.append((A[m], B[m]))
        return tuple(np.concatenate([o[k] for o in out]) for k in (0, 1))

    @staticmethod
    def _goes_on(q, k, v, at):
        """Where the tile on the other side of this border of the tile q has new ground too, at the places `at` along it."""
        a, b, c, d = rect_of(*q)
        n = {(0, a): (-1, 0), (0, c): (1, 0), (1, b): (0, -1), (1, d): (0, 1)}[(k, v)]
        r = cached(q[0] + n[0], q[1] + n[1]) if (q[0] + n[0], q[1] + n[1]) in _tiles()['set'] else None
        out = np.zeros(len(at), bool)
        if r is None:
            return out
        if len(r) == 5:                                   # its own edges on each side, once
            G, cut = r[0], r[3]
            e = np.array(border(G, cut), int).reshape(-1, 2)
            r.append((G.V[e[:, 0]][:, [0, 2]], G.V[e[:, 1]][:, [0, 2]]))
        A, B = r[5]
        m = (np.abs(A[:, k] - v) < 6e-3) & (np.abs(B[:, k] - v) < 6e-3)
        for lo, hi in np.sort(np.stack([A[m, 1 - k], B[m, 1 - k]], 1), 1):
            out |= (at > lo - 1e-4) & (at < hi + 1e-4)
        return out

    def points(self, edges):
        """The new vertices: rows along each water at fixed distances from its edge, a net in the wide ones."""
        x0, z0, x1, z1 = self.rect
        pts, want = [], []            # want: the distance to the edge that the row stands for; a point with another one belongs to another water
        gap = {'ditch': 0.8, 'stream': 0.7, 'drain': 0.9, 'canal': 1.0, 'river': 1.3}
        for c in self.W.lines:
            step = gap[c.kind]
            ss = np.arange(0, c.L + 1e-6, step)
            for q in c.culverts:
                if q['shape'] != 'planks':
                    ss = ss[(ss < q['s0'] - 0.5) | (ss > q['s1'] + 0.5)]
            P = np.array([c.point(s) for s in ss])
            if not len(P):
                continue
            k = (P[:, 0] > x0 - 14) & (P[:, 0] < x1 + 14) & (P[:, 1] > z0 - 14) & (P[:, 1] < z1 + 14)
            b0, b1 = BAND[c.kind]
            for n, (s, p) in enumerate(zip(ss, P)):
                if not k[n]:
                    continue
                u = c.dir(s)
                pts.append(p)
                want.append(np.nan)
                for sg, half in ((1, float(c.half(s, True))), (-1, float(c.half(s, False)))):
                    rows = [-half * 0.45, 0.0, 0.28, 0.75, 1.5, 2.6, 4.0, 6.0, 8.5]
                    if half > 2:
                        rows = [-half * 0.7, -half * 0.35, -0.6] + rows[1:]
                    for a, sd in enumerate(rows):
                        if sd > b1 or sd > 1.6 and (n + a) % 2:                    # fewer far from the water
                            continue
                        o = sg * (half + sd)
                        pts.append((p[0] + u[1] * o, p[1] - u[0] * o))
                        want.append(sd)
        for b in self.W.still:
            A, B = b.edge((x0 - 14, z0 - 14, x1 + 14, z1 + 14))
            b1 = BAND[b.kind][1]
            for (ax, az), (bx, bz) in zip(A, B):
                ln = math.hypot(bx - ax, bz - az)
                if ln < 1e-6:
                    continue
                n = max(1, int(round(ln / 1.1)))
                for q in range(n):
                    t = (q + (0.5 if n > 1 else 0.0)) / n if n > 1 else 0.0
                    x, z = ax + (bx - ax) * t, az + (bz - az) * t
                    if not (x0 - 14 < x < x1 + 14 and z0 - 14 < z < z1 + 14):
                        continue
                    nx, nz = (bz - az) / ln, -(bx - ax) / ln
                    for a, sd in enumerate((0.0, 0.3, 0.9, 1.9, 3.3, 5.2, 7.6, -0.5, -1.4, -2.8, -5.0)):
                        if sd > b1 or abs(sd) > 1.2 and (q + a) % 2:
                            continue
                        for sg in ((1, -1) if sd else (1,)):
                            pts.append((x + nx * sd * sg, z + nz * sd * sg))
                            want.append(sd)
        P, want = np.array(pts, float).reshape(-1, 2), np.array(want, float)
        # a net under the wide water, and wherever nothing else is
        net = [np.stack([a.ravel(), b.ravel()], 1) for a, b in (np.meshgrid(np.arange(x0 + g / 2, x1, g), np.arange(z0 + g / 2, z1, g)) for g in (2.0, 8.0))]
        P = np.concatenate([P, *net])
        rank = np.r_[np.where(np.isnan(want), 0, np.where(np.abs(want) < 0.01, -1, 1)), np.full(len(net[0]), 2), np.full(len(net[1]), 3)]
        want = np.r_[want, np.full(len(net[0]) + len(net[1]), np.nan)]
        k = (P[:, 0] > x0 + 0.24) & (P[:, 0] < x1 - 0.24) & (P[:, 1] > z0 + 0.24) & (P[:, 1] < z1 - 0.24)
        P, want, rank = P[k], want[k], rank[k]
        t, _ = self.G.locate(P[:, 0], P[:, 1])
        k = (t >= 0) & self.cut[np.maximum(t, 0)]
        P, want, rank = P[k], want[k], rank[k]
        w = self.W.near(P)
        sd = w['sd']
        k = np.isnan(want) | (np.abs(sd - want) < np.maximum(0.12, 0.12 * np.abs(want)))
        k &= ~((rank == 2) & (sd < -14)) & ~((rank == 3) & (sd > -12))
        k &= _segments(P, *edges)[0] > 0.2
        P, rank, sd = P[k], rank[k], sd[k]
        # not two nearer than this: first the shore, then the middle, the rows, the net
        order = np.lexsort((np.arange(len(P)), rank))
        need = np.where(rank <= 0, 0.24, np.where(rank == 1, 0.27, np.where(rank == 2, 1.3, 4.0)))
        cells, keep = {}, []
        for i in order:
            x, z, r = P[i, 0], P[i, 1], need[i]
            cx, cz = int(x // 1.4), int(z // 1.4)
            reach = 1 if r <= 1.4 else 3
            if any((x - a) ** 2 + (z - b) ** 2 < r * r for u in range(cx - reach, cx + reach + 1) for v in range(cz - reach, cz + reach + 1) for a, b in cells.get((u, v), ())):
                continue
            cells.setdefault((cx, cz), []).append((x, z))
            keep.append(i)
        return P[keep]

    def portals(self):
        """The head walls in the tile: (course, culvert, end 0|1, its frame)."""
        out = []
        for c in self.W.lines:
            for q in c.culverts:
                if q['shape'] == 'planks':
                    continue
                for e in (0,) if q.get('bare') else (0, 1):              # bare: its other end is in a wall of detail_mill.py
                    s = q['s1'] if e else q['s0']
                    x, z = c.point(s)
                    u = c.dir(s)
                    f = u if e else -u                               # out of the wall, along the water
                    out.append(dict(c=c, q=q, e=e, s=s, x=x, z=z, f=f, r=(f[1], -f[0]), half=max(q['w'] / 2, 0.15)))
        return out

    # ---- the ground

    def build(self, cdt):
        G, cut = self.G, self.cut
        x0, z0, x1, z1 = self.rect
        if not cut.any():
            return None
        edge = border(G, cut)
        ids = np.unique(np.array(edge))
        V = G.V[ids][:, [0, 2]]
        place = {int(v): k for k, v in enumerate(ids)}
        E = [(place[a], place[b]) for a, b in edge]
        ends = np.array([[V[a], V[b]] for a, b in E])
        rims = self.rims()
        P = self.points((ends[:, 0], ends[:, 1]))
        # the border of the tile: a vertex each half metre near the water, the same in both tiles
        more, split = [], []
        for a, b in E:
            A, B = V[a], V[b]
            k = next((k for k, v in ((0, x0), (0, x1), (1, z0), (1, z1)) if abs(A[k] - v) < 6e-3 and abs(B[k] - v) < 6e-3), None)
            chain = [a]
            if k is not None:
                lo, hi = sorted((A[1 - k], B[1 - k]))
                at = np.arange(math.ceil((lo + 0.05) * 2) / 2, hi - 0.05, 0.5)
                if B[1 - k] < A[1 - k]:
                    at = at[::-1]
                Q = np.stack([np.full(len(at), A[k]), at], 1) if k == 0 else np.stack([at, np.full(len(at), A[k])], 1)
                if len(Q):
                    w = self.W.near(Q)
                    Q = Q[w['sd'] < w['b1']]
                for p in Q:
                    chain.append(len(V) + len(more))
                    more.append(p)
            split += list(zip(chain, chain[1:] + [b]))
        fixed = len(V)
        X = np.concatenate([V, np.array(more).reshape(-1, 2)])
        hand, more_p, more_e = [], [], []                                # those of the ruin (detail_mill.py)
        # the lines of the head walls: low in front, the bank of the road behind
        walls = self.portals()
        lines = []
        near_edge = lambda p: _segments(np.array([p]), ends[:, 0], ends[:, 1])[0][0] < 0.12
        for w in walls:
            t = self.G.locate([w['x']], [w['z']])[0][0]
            w['mine'] = t >= 0 and bool(cut[t]) and x0 < w['x'] < x1 and z0 < w['z'] < z1
            half, s = w['half'], w['s']
            c = w['c']
            wide = max(float(c.val(c.hl, s)), float(c.val(c.hr, s)))
            w['wing'] = max(half + 0.45, min(wide + 0.9, half + 1.8))
            for back in (0.0, WALL):
                row = []
                for o in sorted({-w['wing'], w['wing'], -half, half, 0.0, -(half + w['wing']) / 2, (half + w['wing']) / 2}):
                    p = (w['x'] - w['f'][0] * back + w['r'][0] * o, w['z'] - w['f'][1] * back + w['r'][1] * o)
                    t = self.G.locate([p[0]], [p[1]])[0][0]
                    if t < 0 or not cut[t] or near_edge(p) or not (x0 + 0.1 < p[0] < x1 - 0.1 and z0 + 0.1 < p[1] < z1 - 0.1):
                        row.append(None)
                        continue
                    row.append(p)
                lines.append(row)
        if mill.touches(self.rect):
            more_p, more_e = mill.net()
            t = self.G.locate(*np.array(more_p).T)[0]
            hand = [a >= 0 and cut[a] and not near_edge(p) and x0 + 0.1 < p[0] < x1 - 0.1 and z0 + 0.1 < p[1] < z1 - 0.1 for p, a in zip(more_p, t)]
        extra = [p for row in lines for p in row if p]
        first = len(extra)
        extra += [p for p, ok in zip(more_p, hand) if ok]
        if extra:
            Q = np.array(extra)
            d = np.min([np.hypot(*(P - q).T) for q in Q], 0)
            P = P[d > 0.2]
        n1 = len(X) + len(P)
        X = np.concatenate([X, P, np.array(extra).reshape(-1, 2)])
        k = n1
        for row in lines:
            prev = None
            for p in row:
                if p is None:
                    prev = None
                    continue
                if prev is not None:
                    split.append((prev, k))
                prev = k
                k += 1
        num = np.cumsum([0, *hand]) + n1 + first
        split += [(int(num[a]), int(num[b])) for a, b in more_e if hand[a] and hand[b]]
        Vo, F, old = cdt(X, split)
        # a vertex of the border stays what it is
        back = np.full(len(Vo), -1)
        for v, o in enumerate(old):
            o = [q for q in o if q < fixed]
            if o:
                back[v] = ids[o[0]]
        F = np.asarray(F, int).reshape(-1, 3)
        C = Vo[F].mean(1)
        t, _ = self.G.locate(C[:, 0], C[:, 1])
        F = F[(t >= 0) & cut[np.maximum(t, 0)]]
        used, F = np.unique(F, return_inverse=True)
        F = F.reshape(-1, 3)
        XZ, back = Vo[used], back[used]
        XZ = np.where((back >= 0)[:, None], G.V[np.maximum(back, 0)][:, [0, 2]], XZ)
        a, b, c = XZ[F[:, 0]], XZ[F[:, 1]], XZ[F[:, 2]]
        cr = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
        F = np.where((cr > 0)[:, None], F[:, [0, 2, 1]], F)            # seen from above, z down
        F = F[np.abs(cr) > 1e-7]
        # ---- the heights
        t, bar = self.G.locate(XZ[:, 0], XZ[:, 1])
        y0 = (G.V[G.T[np.maximum(t, 0)], 1] * bar).sum(1)
        # the strip of an old stream line runs as one long triangle up a railway bank: there the scan knows the ground
        sc = self.W.scan(XZ)
        steep = np.abs(y0 - sc) > 0.8
        for q in walls:                                                # and behind the wall of a vault
            if q['q']['shape'] == 'box':
                d = XZ - (q['x'], q['z'])
                at, o = d @ q['f'], np.abs(d @ np.array(q['r']))
                bank = (at > -3.5) & (at < -0.2) & (o < q['half'] + 1.6)
                steep |= bank
                roof = float(q['c'].val(q['c'].level, q['s'])) + q['q']['h']
                over = bank & (o < q['wing'] + 0.1)
                sc = np.where(over, np.fmax(sc, roof + 0.4), sc)       # earth lies on it, even along the wall
                sc = np.where(over & (at > -0.6), np.minimum(sc, roof + 1.2), sc)
        y0 = np.where(np.isfinite(sc) & steep, sc, y0)
        y0 = np.where(back >= 0, G.V[np.maximum(back, 0), 1], y0)
        on = np.zeros(len(XZ), bool)
        for k, v in ((0, x0), (0, x1), (1, z0), (1, z1)):
            on |= np.abs(XZ[:, k] - v) < 6e-3
        w = self.W.near(XZ)
        rim = np.minimum(_segments(XZ, *rims)[0], 9.0) if len(rims[0]) else np.full(len(XZ), 9.0)
        Y = self.W.ground(XZ, y0, w, rim)
        for q in walls:                                                # the bank does not stand in the opening of a vault
            if q['mine'] and q['q']['shape'] == 'box':
                d = XZ - (q['x'], q['z'])
                at, o = d @ q['f'], np.abs(d @ np.array(q['r']))
                low = float(q['c'].val(q['c'].level, q['s'])) - 0.05 + 0.5 * np.maximum(at - 0.6, 0)
                Y = np.where((at > -0.05) & (at < 2.0) & (o < q['half'] + 0.06), np.minimum(Y, low), Y)
        if mill.touches(self.rect):
            Y = mill.ground(XZ, Y, y0, self.W, rim)
        Y = np.where((back >= 0) & ~on, y0, Y)
        # a vertex on the back line of a wall stands on the road bank
        self.V, self.F, self.w, self.y0 = np.stack([XZ[:, 0], Y, XZ[:, 1]], 1), F, w, y0
        self.back, self.on, self.walls, self.edge = back, on, walls, ends
        # the opening of a passage: no ground between its two lines
        gone = np.zeros(len(F), bool)
        C = XZ[F].mean(1)
        for q in walls:
            if not q['mine']:
                continue
            d = C - (q['x'], q['z'])
            a, o = d @ q['f'], d @ np.array(q['r'])
            gone |= (a < 0) & (a > -WALL) & (np.abs(o) < q['half'])
        self.free = 0.0                                                  # m2 without ground at the ruin
        if mill.touches(self.rect):
            m = mill.opened(C) & ~gone
            p, q = (XZ[F[m, e]] - XZ[F[m, 0]] for e in (1, 2))
            self.free = float(np.abs(p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]).sum() / 2)
            gone |= m
        self.F = F[~gone]
        self.finish()
        return self

    def finish(self):
        """The materials, the normals, the water sheet."""
        import detail_street as ds
        V, F, w = self.V, self.F, self.w
        A, B, C = (V[F[:, q]] for q in range(3))
        fn = np.cross(B - A, C - A)
        N = np.zeros_like(V)
        for q in range(3):
            np.add.at(N, F[:, q], fn)
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
        keep = (self.back >= 0) & ~self.on
        old = self.G.N[np.maximum(self.back, 0)]
        self.N = np.where((keep & ((old * N).sum(1) > 0.8))[:, None], old, N)
        # what lies there: mud in the bed and on the wet margin, gravel in the shallows of a stream, grass above it
        M = V[F].mean(1)
        c = self.W.near(M[:, [0, 2]])
        x, z = M[:, 0], M[:, 2]
        # the border runs along the rows of vertices (`points`), here along one of them, there along the next
        wide = ds.noise(x * 0.16, z * 0.16, seed=61) + 0.35 * (ds.noise(x * 0.7, z * 0.7, seed=62) - 0.5)
        rows = {'ditch': (0.0, 0.28, 0.28), 'river': (0.75, 1.5, 2.6), 'pond': (0.3, 0.9, 0.9)}
        margin = np.array([rows.get(k, (0.28, 0.28, 0.75))[0 if v < 0.36 else 1 if v < 0.66 else 2] for k, v in zip(c['kind'], wide)])
        margin = np.where(c['wet'], margin, np.where(wide < 0.5, -9.0, 0.0))
        far = w['sd'][F].max(1)
        fall = 1 - np.abs(fn[:, 1]) / np.maximum(np.linalg.norm(fn, axis=1), 1e-9)
        bare = (far < margin + 0.07) | ((far < 1.6) & (fall > 0.30) & (ds.noise(x * 0.35, z * 0.35, seed=63) > 0.55))
        over = c['sd'] > 90                                                    # over a culvert
        speed = np.hypot(*c['flow'].T)
        stony = bare & (speed > 0.2) & (c['depth'] < np.where(c['kind'] == 'river', 0.9, 0.34)) & (ds.noise(x * 0.14, z * 0.14, seed=64) > 0.42)
        mat = np.where(stony, GRAVEL, np.where(bare & ~over, MUD, GRASS)).astype(object)
        self.mat = mat
        # ---- the water: the triangles of the ground below the level, lifted to it
        level = self.w['level']
        deep = np.where((self.w['sd'] < 60) & self.w['wet'], level - V[:, 1], -9.0)
        under = deep > 0.004                                                   # low ground beside a water stays dry
        wet = under[F].any(1) & c['wet'] & (c['sd'] < 0.6) | (under & (self.w['sd'] < 0))[F].any(1)
        FW = F[wet]
        used, FW = np.unique(FW, return_inverse=True)
        self.sheet = dict(F=FW.reshape(-1, 3), V=np.stack([V[used, 0], level[used], V[used, 2]], 1), deep=deep[used], flow=self.w['flow'][used], of=used)

    def colours(self):
        """{material: the colour of each vertex}."""
        import detail_street as ds
        V, w = self.V, self.w
        x, z = V[:, 0], V[:, 2]
        out = {}
        def border(one, two):
            """The distance of each vertex to the border of two materials (up to 2.5 m)."""
            to = np.full(len(V), 9.0)
            S = V[np.intersect1d(np.unique(self.F[one]), np.unique(self.F[two]))][:, [0, 2]]
            m = np.nonzero(w['sd'] < 6)[0]
            for q in range(0, len(m) if len(S) else 0, 3000):
                P = V[m[q:q + 3000]][:, [0, 2]]
                best = np.full(len(P), 9.0)
                T = S[(S > P.min(0) - 2.5).all(1) & (S < P.max(0) + 2.5).all(1)]
                for a in range(0, len(T), 800):
                    best = np.minimum(best, np.hypot(P[:, None, 0] - T[None, a:a + 800, 0], P[:, None, 1] - T[None, a:a + 800, 1]).min(1))
                to[m[q:q + 3000]] = best
            return to
        to = border(self.mat != GRASS, self.mat == GRASS)
        stony = smooth(border(self.mat == MUD, self.mat == GRAVEL) / 0.9)[:, None]         # mud and gravel become one tone where they meet
        both = (np.array(ds.TONE['mud']) + ds.TONE['gravel']) / 2
        t, b = self.G.locate(x, z)
        # grass: the distance to the border of its surface (autumn.js); the old line of the stream in it has healed
        old = (self.G.C[self.G.T[np.maximum(t, 0)]] * b).sum(1) if self.G.C.ndim == 1 else np.ones(len(V))
        # where a road goes that is not there, the bare grass beside it (up to 3 m) goes too
        # and that of the old stream line over a pipe
        moved, bare = moved_in(self.rect), self.W.over(V[:, [0, 2]], 4.0)
        for keep in (False, True):
            for r in ds.near(ds.Town.get()['roads'], self.rect, 10):
                if (r['id'] not in moved) == keep:
                    R = np.asarray(r['pts'], float)
                    bare[_segments(V[:, [0, 2]], R[:-1], R[1:])[0] < r['width'] / 2 + 3.3] = not keep
        old = np.where(bare, 1.0, old)
        rim = np.minimum(_segments(V[:, [0, 2]], self.edge[:, 0], self.edge[:, 1])[0], 9.0)
        heal = smooth((rim - 0.1) / 1.2)
        grass = np.minimum(np.where((self.back >= 0) & ~self.on, old, np.maximum(old, heal)), 1.5 * to + 0.0)
        out[GRASS] = np.repeat(np.clip(grass, 0, 1)[:, None], 3, 1)
        big = ds.noise(x * 0.35, z * 0.35, seed=21)
        v = 0.86 + 0.18 * big + 0.12 * ds.noise(x * 2.3, z * 2.3, seed=22)
        wet = smooth((w['level'] + 0.14 - V[:, 1]) / 0.2)                        # dark where the water has been
        for m, tone in ((MUD, 'mud'), (GRAVEL, 'gravel')):
            colour = (both + (np.array(ds.TONE[tone]) - both) * stony) * (v * (1 - 0.34 * wet))[:, None]
            k = smooth(to / 0.35)[:, None]
            if mill.touches(self.rect):
                colour = colour * mill.silt(V[:, [0, 2]])
            out[m] = np.clip((colour * k + np.array(ds.EDGE) * (1 - k)) / ds.mean_of(m), 0, 1)
        return out

    # ---- what stands in the water

    def emit(self, add):
        import detail_street as ds
        i, j = self.ij
        V, N, C = self.V, self.N, self.colours()
        n = 0
        for m in (GRASS, MUD, GRAVEL):
            f = self.F[self.mat == m]
            if not len(f):
                continue
            used, back = np.unique(f, return_inverse=True)
            t = ds.TILE_M[m if m in ds.TILE_M else m.replace(ds.RD, '')]
            back = back.reshape(-1, 3)
            uv = np.stack([V[used][:, 0] / t, -V[used][:, 2] / t], 1)[back].reshape(-1, 2)
            add(f'solid__wt_{i}_{j}_{m.split("_")[-1]}', m, V[used].tolist(), back.tolist(), uv.tolist(), C[m][used][back].reshape(-1, 3).tolist(), normals=N[used].tolist())
            n += len(f)
        s = self.sheet
        if len(s['F']):
            col = np.stack([np.clip(s['deep'] / DEEP, 0, 1), np.clip(0.5 + s['flow'][:, 0] / 2, 0, 1), np.clip(0.5 + s['flow'][:, 1] / 2, 0, 1)], 1)
            uv = s['V'][:, [0, 2]][s['F']].reshape(-1, 2)
            add(f'water__wt_{i}_{j}', WATER, s['V'].tolist(), s['F'].tolist(), uv.tolist(), col[s['F']].reshape(-1, 3).tolist(), normals=np.tile((0.0, 1.0, 0.0), (len(s['V']), 1)).tolist())
        solid, deco = ds.Shape(), ds.Shape()
        water = ds.Shape()
        self.passages(solid, water)
        self.planks(solid, deco)
        self.abutments(solid)
        mill.build(self, solid, deco, _boulder)
        stones = self.stones(solid, deco)
        self.branches(deco)
        solid.emit(f'solid__wts_{i}_{j}', add)
        deco.emit(f'deco__wts_{i}_{j}', add)
        for m, g in water.by.items():
            add(f'water__wtp_{i}_{j}', m, g['V'], g['F'], g['uv'], g['col'])
        wall = self.wall()
        if wall:
            add(f'col__wt_{i}_{j}', 'k16_town_shore', *wall)
        self.report.update(ground=n, water=len(s['F']), stones=stones, walls=sum(w['mine'] for w in self.walls))
        return self.extras()

    def height(self, x, z):
        """The new ground (the base ground outside of it) at points."""
        import detail_street as ds
        if not hasattr(self, '_ground'):
            self._ground = ds.Ground(self.V, self.F, np.full(len(self.F), GRASS, object))
        y = self._ground.height(x, z)
        return np.where(np.isnan(y), self.G.height(x, z), y)

    def passages(self, sh, water):
        """The culverts: a head wall at each end, the pipe or the vault between them, the water in it. Each tile builds the
        ends that stand in it; the tile of the first end builds the passage."""
        import detail_street as ds
        for w in self.walls:
            if not w['mine']:
                continue
            c, q, f, r = w['c'], w['q'], w['f'], w['r']
            L = float(c.val(c.level, w['s']))
            bed = L - float(c.val(c.depth, w['s']))
            half, wing = w['half'], w['wing']
            P = lambda o, y, a: (w['x'] + r[0] * o + f[0] * a, y, w['z'] + r[1] * o + f[1] * a)
            behind = [float(v) for v in self.height(*np.array([P(o, 0, -WALL - 0.02)[::2] for o in np.linspace(-half, half, 7)]).T)]
            front = [float(v) for v in self.height(*np.array([P(o, 0, 0.1)[::2] for o in (-wing, 0, wing)]).T)]
            pipe = q['shape'] == 'pipe'
            roof = L + q['h']
            # up to the bank behind it: else there is a slot over the opening
            top = max(roof + 0.22, min(np.nanmax(behind) + 0.10, roof + 2.4))
            foot = min(bed, np.nanmin(front)) - 0.45
            stone = q['rail'] or h01('wall', round(w['x']), round(w['z'])) < 0.25
            mat, tint = (CONCRETE, (0.62, 0.60, 0.55)) if not stone else (BRICK, (0.92, 0.80, 0.74))
            # the front of the wall round its opening, its back, its top and its ends
            if pipe:
                R = q['w'] / 2
                cy = roof - R
                ring = [(R * math.cos(2 * math.pi * k / 14 + math.pi / 14), cy + R * math.sin(2 * math.pi * k / 14 + math.pi / 14)) for k in range(14)]
            else:
                ring = [(half, bed - 0.05), (half, roof), (-half, roof), (-half, bed - 0.05)]
            self._pierced(sh, P, ring, wing, foot, top, mat, tint)
            a0, a1 = -WALL, 0.0
            sh.quad([P(-wing, top, a1), P(wing, top, a1), P(wing, top, a0), P(-wing, top, a0)][::-1] if self._down(P(-wing, top, a1), P(wing, top, a1), P(wing, top, a0)) else [P(-wing, top, a1), P(wing, top, a1), P(wing, top, a0), P(-wing, top, a0)], mat, tint)
            for o in (-wing, wing):
                self._face(sh, [P(o, foot, a0), P(o, foot, a1), P(o, top, a1), P(o, top, a0)], (r[0] * np.sign(o), 0, r[1] * np.sign(o)), mat, tint)
            self._face(sh, [P(-wing, foot, a0), P(wing, foot, a0), P(wing, top, a0), P(-wing, top, a0)], (-f[0], 0, -f[1]), mat, tint, holes=ring)
            if not pipe:                                                       # a lintel
                self._block(sh, P, -half - 0.12, half + 0.12, roof + 0.002, min(top - 0.02, roof + 0.2), 0.0, 0.07, CONCRETE, (0.55, 0.53, 0.5))
            else:                                                              # the collar of the pipe
                out = [(1.16 * (o), cy + 1.16 * (y - cy)) for o, y in ring]
                for k in range(14):
                    (o0, y0), (o1, y1), (p0, z0), (p1, z1) = ring[k], ring[(k + 1) % 14], out[k], out[(k + 1) % 14]
                    self._face(sh, [P(o0, y0, 0.09), P(o1, y1, 0.09), P(p1, z1, 0.09), P(p0, z0, 0.09)], (f[0], 0, f[1]), CONCRETE, (0.5, 0.48, 0.45))
                    mid = ((p0 + p1) / 2, (z0 + z1) / 2 - cy)
                    self._face(sh, [P(p0, z0, 0.0), P(p1, z1, 0.0), P(p1, z1, 0.09), P(p0, z0, 0.09)], (r[0] * mid[0], mid[1], r[1] * mid[0]), CONCRETE, (0.5, 0.48, 0.45))
                    self._face(sh, [P(o0, y0, 0.0), P(o1, y1, 0.0), P(o1, y1, 0.09), P(o0, y0, 0.09)], (-r[0] * mid[0], -mid[1], -r[1] * mid[0]), CONCRETE, (0.4, 0.38, 0.35))
            if w['e'] == 0:
                self._tube(sh, water, c, q, ring, pipe, bed)

    @staticmethod
    def _down(a, b, c):
        return np.cross(np.subtract(b, a), np.subtract(c, a))[1] < 0

    @staticmethod
    def _face(sh, pts, n, mat, tint, holes=None):
        """A face that looks along n."""
        if holes is not None:
            return
        nn = np.cross(np.subtract(pts[1], pts[0]), np.subtract(pts[2], pts[0]))
        sh.quad(pts if nn @ np.asarray(n) >= 0 else pts[::-1], mat, tint)

    def _block(self, sh, P, o0, o1, y0, y1, a0, a1, mat, tint):
        c = np.array(P((o0 + o1) / 2, (y0 + y1) / 2, (a0 + a1) / 2))
        q = [[P(o, y, a) for o, y, a in f] for f in (
            ((o0, y0, a0), (o1, y0, a0), (o1, y1, a0), (o0, y1, a0)), ((o0, y0, a1), (o1, y0, a1), (o1, y1, a1), (o0, y1, a1)),
            ((o0, y0, a0), (o0, y0, a1), (o0, y1, a1), (o0, y1, a0)), ((o1, y0, a0), (o1, y0, a1), (o1, y1, a1), (o1, y1, a0)),
            ((o0, y1, a0), (o1, y1, a0), (o1, y1, a1), (o0, y1, a1)), ((o0, y0, a0), (o1, y0, a0), (o1, y0, a1), (o0, y0, a1)))]
        for f in q:
            self._face(sh, f, np.mean(f, 0) - c, mat, tint)

    def _pierced(self, sh, P, ring, wing, foot, top, mat, tint):
        """The front (and the back) of a head wall with its opening: strips from the ring to the outline."""
        n = len(ring)
        cy = sum(y for _, y in ring) / n
        def out(o, y):                         # the point of the outline behind the corner of the opening, seen from its middle
            d = (o, y - cy)
            k = min([(wing / abs(d[0])) if d[0] else 1e9, ((top - cy) / d[1]) if d[1] > 0 else 1e9, ((foot - cy) / d[1]) if d[1] < 0 else 1e9])
            return d[0] * k, cy + d[1] * k
        rim = [(out(*p), k) for k, p in enumerate(ring)]
        corners = [(wing, top), (-wing, top), (-wing, foot), (wing, foot)]
        ang = lambda p: math.atan2(p[1] - cy, p[0]) % (2 * math.pi)
        for a, sg in ((0.0, 1), (-WALL, -1)):
            f = np.subtract(P(0, 0, 1), P(0, 0, 0)) * sg
            for k in range(n):
                p, q = ring[k], ring[(k + 1) % n]
                (A, _), (B, _) = rim[k], rim[(k + 1) % n]
                a0, a1 = ang(A), ang(B)
                # a corner of the wall between the two rays
                mid = [c for c in corners if 1e-9 < (ang(c) - a0) % (2 * math.pi) < (a1 - a0) % (2 * math.pi) - 1e-9]
                mid.sort(key=lambda c: (ang(c) - a0) % (2 * math.pi))
                chain = [A, *mid, B]
                for u, v in zip(chain, chain[1:]):
                    self._face(sh, [P(*p, a), P(*u, a), P(*v, a)], f, mat, tint)
                self._face(sh, [P(*p, a), P(*B, a), P(*q, a)], f, mat, tint)

    def _tube(self, sh, water, c, q, ring, pipe, bed):
        """The inside from end to end: straight pieces of at most 6 m along the course, faces to the inside."""
        s = np.linspace(q['s0'], q['s1'], max(2, int(math.ceil((q['s1'] - q['s0']) / 6.0)) + 1))
        if np.abs(np.diff([math.atan2(*c.dir(v)) for v in s])).max(initial=0) < 0.02:
            s = s[[0, -1]]
        L0, half = float(c.val(c.level, s[0])), q['w'] / 2
        rows = []
        for v in s:
            x, z = c.point(v)
            u = c.dir(v)
            y = float(c.val(c.level, v)) - L0
            # the ring is drawn as seen at the first end: its right hand is (f.z, -f.x) with f = -u
            rows.append([(x - u[1] * o, h + y, z + u[0] * o) for o, h in ring])
        n = len(ring)
        for A, B in zip(rows, rows[1:]):
            mid = (np.mean(A, 0) + np.mean(B, 0)) / 2
            for k in range(n):
                e = (k + 1) % n
                f = [A[k], A[e], B[e], B[k]]
                low = np.mean(f, 0)[1] < L0 - 0.02
                mat, tint = (CONCRETE, (0.34, 0.32, 0.28)) if pipe or not low else (MUD, (0.6, 0.55, 0.45))
                if q['shape'] == 'box' and not low and abs(np.mean([ring[k][1], ring[e][1]]) - ring[1][1]) > 0.05:
                    mat, tint = BRICK if q['rail'] else CONCRETE, (0.55, 0.47, 0.42) if q['rail'] else (0.42, 0.40, 0.36)
                self._face(sh, f, mid - np.mean(f, 0), mat, tint)
        # the water in it
        depth = max(0.05, L0 - (ring[0][1] if not pipe else min(h for _, h in ring)))
        w = half if not pipe else math.sqrt(max(0.01, half ** 2 - (L0 - (max(h for _, h in ring) - half)) ** 2))
        for a, b in zip(s, s[1:]):
            (xa, za), (xb, zb), ua, ub = c.point(a), c.point(b), c.dir(a), c.dir(b)
            ya, yb = float(c.val(c.level, a)), float(c.val(c.level, b))
            f = [(xa - ua[1] * w, ya, za + ua[0] * w), (xa + ua[1] * w, ya, za - ua[0] * w), (xb + ub[1] * w, yb, zb - ub[0] * w), (xb - ub[1] * w, yb, zb + ub[0] * w)]
            v = c.dir((a + b) / 2) * SPEED[c.kind] * 1.3
            if self._down(*f[:3]):
                f = f[::-1]
            water.quad(f, WATER, (min(1.0, depth / DEEP), 0.5 + v[0] / 2, 0.5 + v[1] / 2), uv=[p[::2] for p in f])

    def planks(self, solid, deco):
        """A footbridge over a ditch: two beams, boards across, a rail on one side of the longer ones."""
        for c in self.W.lines:
            for q in c.culverts:
                if q['shape'] != 'planks':
                    continue
                s = (q['s0'] + q['s1']) / 2
                x, z = c.point(s)
                if not (self.rect[0] <= x < self.rect[2] and self.rect[1] <= z < self.rect[3]):
                    continue
                u = c.dir(s)                                                   # across the bridge
                a = np.array((u[1], -u[0]))                                    # along it: to the left bank
                far = [float(c.val(h, s)) + 0.85 for h in (c.hl, c.hr)]
                ends = [np.array((x, z)) + a * far[0], np.array((x, z)) - a * far[1]]
                ye = [float(v) for v in self.height(*np.array(ends).T)]
                y = max(max(ye) + 0.10, float(c.val(c.level, s)) + 0.38)
                n = int(round(sum(far) / 0.17))
                w = q['w'] / 2
                at = lambda t, o, h: (*(ends[1] + (ends[0] - ends[1]) * t + u * o)[:1], h, *(ends[1] + (ends[0] - ends[1]) * t + u * o)[1:])
                P = lambda o, h, d: at(d, o, h)
                for o in (-w * 0.62, w * 0.62):
                    self._block(solid, P, o - 0.06, o + 0.06, y - 0.19, y - 0.045, 0.0, 1.0, WOOD, (0.55, 0.50, 0.45))
                for k in range(n):
                    t0, t1 = (k + 0.04) / n, (k + 0.95) / n
                    v = 0.72 + 0.35 * h01('plank', round(x), k)
                    d = 0.05 * (h01('po', round(z), k) - 0.5)
                    self._block(solid, P, -w + d, w + d, y - 0.044, y, t0, t1, WOOD, (v, v * 0.95, v * 0.88))
                if sum(far) > 3.2:
                    for t in (0.06, 0.5, 0.94):
                        self._block(deco, P, w + 0.02, w + 0.09, y - 0.2, y + 0.92, t - 0.035 / sum(far), t + 0.035 / sum(far), WOOD, (0.62, 0.57, 0.5))
                    self._block(deco, P, w + 0.03, w + 0.08, y + 0.92, y + 0.98, 0.0, 1.0, WOOD, (0.7, 0.64, 0.56))

    def abutments(self, sh):
        """The bridges of the base tiles are slabs: their ends get walls down into the bed, a long one piers in the water."""
        import detail_street as ds
        path = os.path.join(STREET, 'tiles', f's_{self.ij[0]}_{self.ij[1]}.json')
        decks = json.load(open(path))['decks'] if os.path.exists(path) else []
        if not decks:
            return
        T = np.array(decks)
        town = ds.Town.get()
        for r in ds.near(town['roads'], self.rect, 4) + ds.near(town['rails'], self.rect, 4):
            R = np.asarray(r['pts'], float)
            ln = np.r_[0, np.cumsum(np.hypot(*np.diff(R, axis=0).T))]
            s = np.arange(0, ln[-1], 0.5)
            P = np.stack([np.interp(s, ln, R[:, k]) for k in (0, 1)], 1)
            if r['width'] < 2.5 or not len(P):
                continue
            w = self.W.near(P)
            wet = (w['sd'] < 0) & np.isin(w['kind'], ('river', 'pond'))
            for k in np.nonzero(wet[1:] != wet[:-1])[0]:
                p = P[k + (0 if wet[k + 1] else 1)]                              # the dry side of the shore
                if not (self.rect[0] <= p[0] < self.rect[2] and self.rect[1] <= p[1] < self.rect[3]):
                    continue
                near = np.hypot(T[..., 0] - p[0], T[..., 2] - p[1]).min(1) < 9
                if not near.any():
                    continue
                D = T[near].reshape(-1, 3)
                u = P[min(k + 2, len(P) - 1)] - P[max(k - 1, 0)]
                u /= np.hypot(*u)
                o = (D[:, [0, 2]] - p) @ np.array((u[1], -u[0]))
                under = np.sort(D[:, 1])
                low = float(under[:max(1, len(under) // 4)].mean()) + 0.02
                o0, o1 = float(np.percentile(o, 3)) + 0.35, float(np.percentile(o, 97)) - 0.35
                if low < w['level'][k] + 0.5 or o1 - o0 < 1.5:
                    continue
                Q = lambda o, y, a: (p[0] + u[1] * o + u[0] * a, y, p[1] - u[0] * o + u[1] * a)
                self._block(sh, Q, o0, o1, float(w['level'][k]) - 1.6, low, -0.35, 0.35, CONCRETE, (0.66, 0.64, 0.6))

    def stones(self, solid, deco):
        """Stones in the shallows and at the edge; more below the mouth of a culvert."""
        rnd, n = self.rnd, 0
        x0, z0, x1, z1 = self.rect
        inside = lambda x, z: x0 + 0.5 < x < x1 - 0.5 and z0 + 0.5 < z < z1 - 0.5
        def stone(x, z, r):
            nonlocal n
            if not inside(x, z):
                return
            t = self.G.locate([x], [z])[0][0]
            if t < 0 or not self.cut[t]:
                return
            y = float(self.height(np.array([x]), np.array([z]))[0])
            _boulder(solid if r > 0.22 else deco, x, y + r * 0.18, z, r, rnd)
            n += 1
        for w in self.walls:
            if w['mine'] and w['c'].wet:
                for _ in range(9 if w['e'] else 4):
                    a, o = rnd.uniform(0.35, 2.2), rnd.normal(0, w['half'] + 0.35)
                    stone(w['x'] + w['f'][0] * a + w['r'][0] * o, w['z'] + w['f'][1] * a + w['r'][1] * o, rnd.uniform(0.07, 0.2))
        for c in self.W.lines:
            if c.kind not in ('stream', 'river', 'drain') or n > 420:
                continue
            every = {'stream': 0.9, 'river': 1.6, 'drain': 6.0}[c.kind]
            s = 0.0
            while s < c.L:
                s += rnd.exponential(every)
                x, z = c.point(min(s, c.L))
                if s > c.L or not inside(x, z) or any(q['s0'] - 0.3 < s < q['s1'] + 0.3 for q in c.culverts):
                    continue
                shallow = math.sin(s / 11 + c.id) > -0.1
                if not shallow and rnd.random() < 0.8:
                    continue
                h = float(c.val(c.hl, s)) if rnd.random() < 0.5 else -float(c.val(c.hr, s))
                o = h * (rnd.uniform(0, 1.0) if c.kind != 'river' else rnd.uniform(0.75, 1.12))
                u = c.dir(s)
                r = rnd.uniform(0.05, 0.16) if rnd.random() < 0.86 else rnd.uniform(0.18, 0.34)
                stone(x + u[1] * o, z - u[0] * o, r * (1.5 if c.kind == 'river' else 1.0))
        return n

    def branches(self, sh):
        """A fallen branch or a stem here and there, half in the water."""
        rnd = self.rnd
        T = np.array([(t[1], t[3]) for t in self.g.get('trees') or []]).reshape(-1, 2)
        if not len(T):
            return
        for c in self.W.lines:
            if c.kind == 'ditch':
                continue
            s = rnd.uniform(5, 30)
            while s < c.L - 3:
                x, z = c.point(s)
                if self.rect[0] + 4 < x < self.rect[2] - 4 and self.rect[1] + 4 < z < self.rect[3] - 4 and np.hypot(*(T - (x, z)).T).min() < 9 and not any(q['s0'] - 4 < s < q['s1'] + 4 for q in c.culverts):
                    u, sg = c.dir(s), rnd.choice((-1, 1))
                    h = float(c.val(c.hl if sg > 0 else c.hr, s))
                    a = np.array((x, z)) + sg * np.array((u[1], -u[0])) * (h + rnd.uniform(0.5, 1.6)) + u * rnd.uniform(-0.8, 0.2)
                    b = np.array((x, z)) - sg * np.array((u[1], -u[0])) * rnd.uniform(-0.2, 0.5) * h + u * rnd.uniform(0.6, 1.8)
                    ya = float(self.height(np.array([a[0]]), np.array([a[1]]))[0]) + 0.10
                    yb = float(c.val(c.level, s)) + rnd.uniform(-0.10, 0.06)
                    A, B = np.array((a[0], ya, a[1])), np.array((b[0], yb, b[1]))
                    r = rnd.uniform(0.035, 0.09)
                    tint = tuple(np.array((0.50, 0.45, 0.40)) * rnd.uniform(0.7, 1.0))
                    knee = (A + B) / 2 + (0, rnd.uniform(0.02, 0.18), 0)
                    sh.rod(A, knee, r, WOOD, tint, n=6)
                    sh.rod(knee, B, r * 0.72, WOOD, tint, n=6)
                    for _ in range(rnd.integers(2, 5)):
                        k = rnd.uniform(0.3, 1.0)
                        p = A + (knee - A) * 2 * k if k < 0.5 else knee + (B - knee) * (2 * k - 1)
                        d = (B - A) / np.linalg.norm(B - A) + rnd.normal(0, 0.55, 3) + (0, 0.35, 0)
                        sh.rod(p, p + d / np.linalg.norm(d) * rnd.uniform(0.35, 1.0), r * 0.33, WOOD, tint, n=4, cap=False)
                s += rnd.exponential(34)

    def plants(self):
        """The reeds, cattails and sedges (reeds.js): 4 numbers of 16 bits for each plant, base64: x, z (cm from the corner of the
        tile), y (cm above `y0`), 4 x its height (cm) + the kind."""
        import detail_street as ds
        rnd = self.rnd
        rows, none = mill.marsh(self), dict(y0=0, d='')
        F = self.F
        A, B, C = (self.V[F[:, q]] for q in range(3))
        area = np.abs(np.cross(B - A, C - A)[:, 1]) / 2
        M = (A + B + C) / 3
        near = np.nonzero((self.w['sd'][F].min(1) < 2.4) & (area > 1e-4))[0]
        if not len(near) and not rows:
            return none
        n = rnd.poisson(area[near] * 5.5)
        t = np.repeat(near, n)
        r1, r2 = np.sqrt(rnd.random(len(t))), rnd.random(len(t))
        P = A[t] * (1 - r1)[:, None] + B[t] * (r1 * (1 - r2))[:, None] + C[t] * (r1 * r2)[:, None]
        w = self.W.near(P[:, [0, 2]])
        x, z = P[:, 0], P[:, 2]
        sd, deep = w['sd'], w['level'] - P[:, 1]
        bed = ds.noise(x * 0.09, z * 0.09, seed=81)                                # the stands of reed: long gaps between them
        patch = ds.noise(x * 0.5, z * 0.5, seed=82)
        kind = w['kind']
        still = np.isin(kind, ('pond', 'canal', 'drain')) | (np.hypot(*w['flow'].T) < 0.15)
        walls = np.array([[q['x'] + q['f'][0], q['z'] + q['f'][1]] for q in self.walls]).reshape(-1, 2)
        free = np.min([np.hypot(x - a, z - b) for a, b in walls], 0) > 1.7 if len(walls) else np.ones(len(x), bool)
        for c in self.W.lines:
            for q in c.culverts:
                if q['shape'] == 'planks':
                    a, b = c.point((q['s0'] + q['s1']) / 2)
                    free &= np.hypot(x - a, z - b) > 1.6
        u = rnd.random(len(x))
        tall = free & (sd > -np.where(kind == 'river', 2.2, 0.9)) & (sd < 0.7) & (deep < 0.55) & (sd < 60)
        reed = tall & (bed > np.where(still, 0.46, 0.68)) & (u < 0.75)
        cat = tall & ~reed & still & (deep > -0.1) & (patch > 0.68) & (u < 0.5)
        sedge = free & ~reed & ~cat & (sd > -0.25) & (sd < np.where(w['wet'], 1.5, 0.4)) & (deep < 0.12) & (u < np.where(kind == 'ditch', 0.30, 0.22) * (0.3 + 1.4 * patch))
        for m, k, lo, hi in ((reed, 0, 1.3, 2.1), (cat, 1, 1.0, 1.6), (sedge, 2, 0.34, 0.75)):
            q = np.nonzero(m)[0]
            most = (1500, 500, 1500)[k]
            if len(q) > most:
                q = np.sort(rnd.choice(q, most, False))
            h = rnd.uniform(lo, hi, len(q)) * np.where(kind[q] == 'ditch', 0.8, 1.0) if len(q) else []
            for i, v in zip(q, h):
                rows.append((x[i] - self.rect[0], z[i] - self.rect[1], P[i, 1] - 0.02, round(v * 100) * 0.04 + k * 0.01))
        self.report['plants'] = [int(reed.sum()), int(cat.sum()), int(sedge.sum())]
        if not rows:
            return none
        R = np.array(rows)
        y0 = math.floor(R[:, 2].min())
        R[:, 2] -= y0
        return dict(y0=y0, d=base64.b64encode(np.rint(R * 100).astype('<u2').tobytes()).decode())

    def wall(self):
        """The invisible wall in the Daugava, 5 m from its shore."""
        V, F = [], []
        for b in self.W.still:
            for line in b.wall:
                for a, c in zip(line, line[1:]):
                    n = max(1, int(math.ceil(math.hypot(*(c - a)) / 4)))
                    for k in range(n):
                        p, q = a + (c - a) * k / n, a + (c - a) * (k + 1) / n
                        m = (p + q) / 2
                        if not (self.rect[0] <= m[0] < self.rect[2] and self.rect[1] <= m[1] < self.rect[3]):
                            continue
                        y = float(b.parts[0]['level'])
                        F.append([len(V) + e for e in range(4)])
                        V += [(p[0], y - 3, p[1]), (q[0], y - 3, q[1]), (q[0], y + 3, q[1]), (p[0], y + 3, p[1])]
        return (V, F, [(0.0, 0.0)] * len(V), [(1.0, 1.0, 1.0)] * len(V)) if F else None

    def extras(self):
        """What the page needs: the triangles of the base tile that go, the trees in the water, the plants, the courses."""
        i, j = self.ij
        G, cut = self.G, self.cut
        out = dict(cut={}, flow=[], reeds=self.plants(), clear=[])
        for m in sorted(set(G.mat[cut].tolist())):
            sel = cut & (G.mat == m)
            t = np.sort(G.num[sel])
            a = np.r_[0, np.nonzero(np.diff(t) > 1)[0] + 1]
            out['cut'][m] = dict(n=int(G.counts[m]), r=[int(v) for q in zip(t[a], np.diff(np.r_[a, len(t)])) for v in q])        # first, number
        path = os.path.join(STREET, 'tiles', f's_{i}_{j}.json')
        s = json.load(open(path)) if os.path.exists(path) else dict(shore=dict(n=0, at=[]))
        if s['shore']['n']:
            at = np.array(s['shore']['at'])
            old = np.full(len(at), 99.0)
            for b in self.W.still:
                a, c = b.edge((self.rect[0] - 5, self.rect[1] - 5, self.rect[2] + 5, self.rect[3] + 5))
                if len(a):
                    old = np.minimum(old, _segments(at, a, c)[0])
                for p in b.parts:
                    a, c = (np.concatenate([r[q] for r in p['seg']]) for q in (0, 1))
                    old = np.minimum(old, _segments(at, a, c)[0])
            out['shore'] = dict(n=s['shore']['n'], t=np.nonzero(old < 1.0)[0].tolist())
        T = self.g.get('trees') or []
        if T:
            P = np.array([(t[1], t[3]) for t in T])
            w = self.W.near(P)
            for k in np.nonzero(w['sd'] < 0.35)[0]:
                x, z = P[k]
                out['clear'].append([round(x - 0.1, 2), round(z - 0.1, 2), round(x + 0.1, 2), round(z + 0.1, 2)])
        x0, z0, x1, z1 = self.rect
        for c in self.W.lines:
            if not c.wet:
                continue
            k = np.nonzero((c.P[:, 0] >= x0 - 2) & (c.P[:, 0] < x1 + 2) & (c.P[:, 1] >= z0 - 2) & (c.P[:, 1] < z1 + 2))[0]
            for part in np.split(k, np.nonzero(np.diff(k) > 1)[0] + 1):
                if len(part) < 2:
                    continue
                part = np.unique(np.r_[part[::3], part[-1]])
                v = SPEED[c.kind] * np.clip(0.6 + 14 * -np.gradient(c.level, c.S), 0.4, 1.8)
                out['flow'].append(dict(kind=c.kind, name=c.name, p=[round(float(q), 2) for a in part for q in (*c.P[a], c.level[a], v[a])]))
        if x0 <= mill.at(16, 4)[0] < x1 and z0 <= mill.at(16, 4)[1] < z1:
            out['flow'].append(mill.flow())
            out['falls'] = mill.falls()
        return out


def _boulder(sh, x, y, z, r, rnd):
    """A stone of 20 faces, uneven, wider than high."""
    t = (1 + 5 ** 0.5) / 2
    V = np.array([(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]) / math.hypot(1, t)
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
         (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    a = rnd.uniform(0, 6.28)
    V = V * rnd.uniform(0.75, 1.2, (12, 1)) * (r * rnd.uniform(0.9, 1.5), r * rnd.uniform(0.55, 0.85), r)
    V = np.stack([V[:, 0] * math.cos(a) + V[:, 2] * math.sin(a), V[:, 1], V[:, 2] * math.cos(a) - V[:, 0] * math.sin(a)], 1) + (x, y, z)
    v = rnd.uniform(0.55, 1.05)
    tint = (v, v * rnd.uniform(0.92, 1.0), v * rnd.uniform(0.82, 0.96))
    for f in F:
        if V[list(f), 1].mean() < y - 0.35 * r:                     # in the ground
            continue
        sh.quad([V[k] for k in f], CONCRETE, tint)


# ----------------------------------------------------------------------------- checks

def check(T):
    """The faults of a built tile: lines of text."""
    bad = []
    V, F, G = T.V, T.F, T.G
    A, B, C = (V[F[:, q]][:, [0, 2]] for q in range(3))
    cr = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (C[:, 0] - A[:, 0]) * (B[:, 1] - A[:, 1])
    if (cr > 0).any():
        bad.append(f'{int((cr > 0).sum())} triangles look down')
    a, b, c = (G.V[G.T[T.cut, q]][:, [0, 2]] for q in range(3))
    want = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])).sum() / 2
    hole = sum(2 * w['half'] * WALL for w in T.walls if w['mine']) + T.free
    got = np.abs(cr).sum() / 2
    if abs(got + hole - want) > 0.02 + 2e-4 * want + 0.25 * hole:
        bad.append(f'the new ground has {got:.2f} m2, the ground it replaces {want:.2f} m2, the openings {hole:.2f} m2')
    keep = (T.back >= 0) & ~T.on
    if len(np.nonzero(keep)[0]) and np.abs(V[keep] - G.V[T.back[keep]]).max() > 1e-9:
        bad.append('the rim differs from the base ground')
    # the edge of the water: the ground there is not below the level
    s = T.sheet
    if len(s['F']):
        half = {}
        for f in s['F'].tolist():
            for e in zip(f, f[1:] + f[:1]):
                half[e] = 1
        rim = sorted({v for e in half if (e[1], e[0]) not in half for v in e})
        x0, z0, x1, z1 = T.rect
        P, deep = s['V'][rim], s['deep'][rim]
        over = deep > 0.02
        for k, v in ((0, x0), (0, x1), (2, z0), (2, z1)):
            over &= np.abs(P[:, k] - v) > 0.01
        for w in T.walls:                                      # it goes on in the pipe
            over &= np.hypot(P[:, 0] - w['x'], P[:, 2] - w['z']) > w['wing'] + 0.5
        over &= ~mill.hidden(P[:, [0, 2]])
        # beside a road, a house plot or a made shore the bed ends: the rim is base ground there
        T.report['open'] = [int(over.sum()), round(float(deep[over].max(initial=0)), 2)]
        if (deep[over] > 0.05).any():
            k = np.nonzero(over)[0][np.argmax(deep[over])]
            bad.append(f'{int((deep[over] > 0.05).sum())} points where the water ends in the air, up to {deep[over].max():.2f} m, at {P[k].round(1).tolist()}')
    # the surface runs down with the course, never over a bank
    Lw = T.w['level'] - V[:, 1]
    out = (T.w['sd'] > 0.05) & (T.w['sd'] < 2.5) & T.w['wet'] & (T.back < 0)
    T.report['bank'] = round(float(Lw[out].max(initial=0)), 2)
    return bad


def seam(T, U):
    """The largest step (m) between the grounds of two built tiles at their border: the new ground and what is left of the
    base ground, along the whole line."""
    x0, z0, x1, z1 = T.rect
    a, b, c, d = U.rect
    k, v = next(((k, v) for k, v, o in ((0, x0, c), (0, x1, a), (2, z0, d), (2, z1, b)) if v == o), (None, 0))
    if k is None:
        return 0.0
    lines = []
    for t in (T, U):
        rows = []
        for V, F in ((t.V, t.F), (t.G.V, t.G.T[~t.cut])):
            on = np.abs(V[:, k] - v) < 6e-3
            for p, q in ((0, 1), (1, 2), (2, 0)):
                e = F[on[F[:, p]] & on[F[:, q]]]
                rows.append(np.stack([V[e[:, p]][:, [2 - k, 1]], V[e[:, q]][:, [2 - k, 1]]], 1))
        E = np.concatenate(rows)
        E = np.where((E[:, 0, 0] > E[:, 1, 0])[:, None, None], E[:, ::-1], E)
        lines.append(E[E[:, 1, 0] - E[:, 0, 0] > 1e-6])
    s = np.unique(np.concatenate([q for E in lines for q in (E[:, 0, 0] + 1e-4, E[:, 1, 0] - 1e-4)]))
    y = []
    for E in lines:
        i = np.clip(np.searchsorted(np.sort(E[:, 0, 0]), s, side='right') - 1, 0, len(E) - 1)
        E = E[np.argsort(E[:, 0, 0])][i]
        t = (s - E[:, 0, 0]) / (E[:, 1, 0] - E[:, 0, 0])
        y.append(np.where((t > -0.01) & (t < 1.01), E[:, 0, 1] + t * (E[:, 1, 1] - E[:, 0, 1]), np.nan))
    d = np.abs(y[0] - y[1])
    near = np.minimum(T.W.near(np.stack([np.full(len(s), v), s] if k == 0 else [s, np.full(len(s), v)], 1))['sd'], 50) < 10      # elsewhere it is the base tile
    return float(np.nanmax(np.where(near, d, 0), initial=0))


# ----------------------------------------------------------------------------- Blender

def blender_cdt(X, edges):
    from mathutils import Vector
    from mathutils.geometry import delaunay_2d_cdt
    V, _, F, old, _, _ = delaunay_2d_cdt([Vector(p) for p in X.tolist()], edges, [], 0, 1e-6)
    return np.array([(v.x, v.y) for v in V]), F, old


def main():
    argv = sys.argv[sys.argv.index('--') + 1:]
    import bpy
    import build_detail as bd
    opt = lambda n, v=None: argv[argv.index(n) + 1] if n in argv else v
    out = opt('--out', os.path.join(ROOT, 'data', 'glb', 'water'))
    data = json.load(open(DATA, encoding='utf-8'))
    tiles = [tuple(t) for t in data['tiles']] if '--all' in argv else [tuple(int(v) for v in t.split(',')) for t in opt('--tiles').split(';')]
    bd.k16.clear_scene()
    coll = bpy.data.collections.new('WATER')
    bpy.context.scene.collection.children.link(coll)
    faults, done, worst = [], {}, 0.0
    for i, j in tiles:
        if cached(i, j) is None:
            faults.append(f'tile {i},{j}: no ground (bun tools/town_ground.mjs --water {i},{j})')
            continue
        T = Tile(i, j)
        path = os.path.join(out, f'w_{i}_{j}.glb')
        if T.build(blender_cdt) is None:
            if os.path.exists(path):
                os.remove(path)
            continue
        bad = check(T)
        for q in ((i - 1, j), (i, j - 1)):
            if q in done:
                d = seam(done[q], T)
                worst = max(worst, d)
                if d > 0.02:                                                     # two crossings 1 cm apart on a steep bank: up to 19 mm
                    bad.append(f'a step of {d:.3f} m at the border to the tile {q[0]} {q[1]}')
        done[(i, j)] = T
        for q in [q for q in done if q[0] < i - 1]:
            done.pop(q)
        faults += [f'tile {i},{j}: {b}' for b in bad]
        if '--check' not in argv:
            add = bd.StreetAdd(coll, {})
            ex = T.emit(add)
            objs = add.objects()
            e = bpy.data.objects.new('water_extras', None)
            e['json'] = json.dumps(ex, ensure_ascii=False, separators=(',', ':'))
            coll.objects.link(e)
            bd.export(path, objs + [e])
            bd.drop(objs + [e])
        print(f'tile {i} {j}: {T.report}{f", {T.lost} triangles of the detail file stay" if T.lost else ""}', flush=True)
    print(f'the largest step at a border: {1000 * worst:.1f} mm')
    print(f'water faults: {len(faults)}')
    for b in faults:
        print('    ' + b)
    sys.exit(bool(faults))


if __name__ == '__main__':
    main()
