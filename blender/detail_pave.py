"""The measured roads of a detail tile (AGENTS.md section 2s): data/detail/roads/<i>_<j>.json (tools/street/schema.py ROADS).

The file is one planar partition: carriageways, junctions, islands, sidewalks, paths and drives share their borders. This
module makes ONE surface from it, a height field over the plan: the curb is a part of that surface (a face of 2 cm in plan
and its top), so nothing lies over anything, nothing can open, and it can go round any corner. It replaces the base
triangles under and beside the areas (`take`); its rim has the vertices of the base ground.

Two tiles make the same points and the same heights on their common border: both read the areas of both tiles, and a
height is a function of the place alone (the base ground, the distance to the curbs and to the borders of the areas).
"""
import json
import math
import os
import zlib
from collections import defaultdict

import numpy as np

import detail_street as ds
from detail_street import ASPHALT, GRASS, RD, h01, in_poly, mean_of, noise, seg_dist, smooth

LEVEL_MAX = 0.24                          # no curb is higher: the scan of a planted border is not one
DIR = os.environ.get('K16_ROADS') or os.path.join(ds.ROOT, 'data', 'detail', 'roads')
LOW = ('carriage', 'parking')             # the wheels run here; everything else can stand on a curb
CURB, FACE = 0.15, 0.02                   # the width of a curb stone, and of its front face in plan
MARGIN = 2.4                              # the ground beside the areas that this module makes new
FALL = 1.25                               # there the height of a sidewalk goes down to the ground
RAMP = 0.12                               # m/m: a sidewalk goes down to a carriage without a curb
REACH = 14.0                              # the areas of the next tile that have a say here
HARD = ('asphalt', 'asphalt_patched', 'concrete_slab', 'paver', 'paver_red', 'sett')
GREEN = ('grass', 'flowerbed')
CURB_MAT = RD + 'curb'
TAR = RD + 'tar'
CROP = 100000                             # the piece of a face of a crop: this + the number of its field
MAT = {'asphalt': TAR, 'asphalt_patched': TAR, 'concrete_slab': RD + 'concrete_slab', 'paver': RD + 'paver', 'gravel': RD + 'gravel',
       'paver_red': RD + 'paver', 'flowerbed': RD + 'mud', 'dirt': RD + 'dirt', 'dirt_grass': RD + 'dirt', 'sett': RD + 'sett', 'grass': GRASS}
# linear colours of the dry surfaces; autumn.js makes them darker in the wet
TONE = {'asphalt': (0.158, 0.143, 0.114), 'asphalt_patched': (0.205, 0.185, 0.147), 'concrete_slab': (0.330, 0.315, 0.290), 'paver': (0.260, 0.250, 0.235), 'paver_red': (0.225, 0.088, 0.062), 'flowerbed': (0.060, 0.046, 0.032), 'gravel': ds.LOOSE['gravel'],
        'dirt': ds.LOOSE['dirt'], 'dirt_grass': (0.300, 0.190, 0.105), 'sett': (0.270, 0.218, 0.168), 'curb': (0.400, 0.385, 0.355)}
DUST, SILT, MOSS = np.array((0.300, 0.240, 0.172)), np.array((0.100, 0.085, 0.066)), np.array((0.095, 0.100, 0.052))


# The site (the houses 14 to 22) is a part of web/public/k16.glb and no tile: blender/build_site_roads.py builds its public
# roads. The areas of the six tiles under it that are not in this list lie on ground that was made by hand (the drives, the
# garages, the park): that ground stays.
SITE_RECT = (-240.0, -240.0, 304.0, 240.0)
SITE, SITE_TILES = (100, 100), [(i, j) for i in (16, 17, 18) for j in (8, 9)]
SITE_ROADS = ('r1298791183_', 'r616594068_', 'r265666782_', 'r1347100580_', 'r1299078858_', 'r716932419_', 'r716932429_', 'r982882652_', 'r1062855753_', 'isl:32_', 'bay:', 'sw:', 'p14253573',
              'p847858212_', 'p9828826')
SITE_JUNCTIONS = [(-39, -192), (-61, -172), (-81, -168), (-132, -174), (85, -204), (11, -239), (53, -181), (94, -140), (61, -232), (173, -45), (265, 63)]
SITE_PARTS = {'r716932386_': (-60, -240, 0, -118), 'r716932374_': (149, -60, 180, -8)}      # of these roads only the parts in the box


OLD_ASPHALT = np.array((0.48, 0.39, 0.44))     # the asphalt of the base beside the measured one, as the game shows both


def on_public(a):
    """The area `a` (Area) of the tiles under the site belongs to a public road."""
    x, z = (a.lo + a.hi) / 2
    if a.id.startswith('jct:'):
        return any(math.hypot(x - u, z - v) < 12 for u, v in SITE_JUNCTIONS)
    for k, (x0, z0, x1, z1) in SITE_PARTS.items():
        if a.id.startswith(k):
            return x0 < x < x1 and z0 < z < z1
    return a.id.startswith(SITE_ROADS)


_moved = set()


def moved_roads():
    """The roads of town.json that the photos show at another place, or nowhere (data/detail/road_axes.json): the base tiles have them at the wrong one."""
    path = os.path.join(ds.ROOT, 'data', 'detail', 'road_axes.json')
    if not _moved and os.path.exists(path):
        _moved.update(int(k) for k in json.load(open(path, encoding='utf-8'))['roads'])
    return _moved


def path_of(i, j):
    return os.path.join(DIR, f'{i}_{j}.json')


def closest(P, A, B, reach):
    """(distance, number of the segment or -1, place 0..1 on it) of the nearest of the segments A-B for each point."""
    d, k, t = np.full(len(P), float(reach)), np.full(len(P), -1), np.zeros(len(P))
    if not len(A) or not len(P):
        return d, k, t
    lo, hi, D = np.minimum(A, B) - reach, np.maximum(A, B) + reach, B - A
    L2 = np.maximum((D * D).sum(1), 1e-18)
    cell = np.floor(P / 8.0).astype(np.int64)
    key = cell[:, 0] * 1000003 + cell[:, 1]
    order = np.argsort(key, kind='stable')
    starts = np.nonzero(np.diff(key[order], prepend=key[order[0]] - 1))[0]
    for a, b in zip(starts, np.append(starts[1:], len(order))):
        c = cell[order[a]] * 8.0
        m = np.nonzero((lo[:, 0] < c[0] + 8) & (hi[:, 0] > c[0]) & (lo[:, 1] < c[1] + 8) & (hi[:, 1] > c[1]))[0]
        if not len(m):
            continue
        for q in range(a, b, 1500):
            idx = order[q:min(b, q + 1500)]
            Q = P[idx, None] - A[None, m]
            s = np.clip((Q * D[None, m]).sum(2) / L2[m], 0, 1)
            E = Q - s[..., None] * D[None, m]
            e = np.sqrt((E * E).sum(2))
            n = e.argmin(1)
            row = np.arange(len(idx))
            ok = e[row, n] < reach
            d[idx[ok]], k[idx[ok]], t[idx[ok]] = e[row, n][ok], m[n[ok]], s[row, n][ok]
    return d, k, t


def islands_of_earth(F):
    """A paved island of the map in the middle of a bay of earth is not there in the photos: it becomes a part of the bay."""
    bays = [(np.asarray(r, np.float64), a['surface']) for a in F['areas'] if str(a['id']).startswith('bay') for r in [a['ring'], *(a.get('holes') or [])]]
    if not bays:
        return
    A, B = np.concatenate([r for r, _ in bays]), np.concatenate([np.roll(r, -1, 0) for r, _ in bays])
    for a in F['areas']:
        if a['kind'] == 'island' and a['surface'] not in GREEN and (seg_dist(np.asarray(a['ring'], np.float64), A, B, 1.0) < 0.3).all():
            r = np.asarray(a['ring'], np.float64)
            a.update(kind='carriage', surface=min(bays, key=lambda b: seg_dist(r, b[0], np.roll(b[0], -1, 0), 9.0).mean())[1])
            F['edges'] = [e for e in F.get('edges') or [] if not (seg_dist(np.asarray(e['pts'], np.float64), r, np.roll(r, -1, 0), 1.0) < 0.35).all()]


class Area:
    def __init__(self, a, own):
        self.id, self.kind, self.surface, self.own = a['id'], a['kind'], a['surface'], own
        self.wear, self.colour, self.road = a.get('wear') or 0, a.get('colour'), a.get('road')
        self.rings = [np.asarray(r, np.float64) for r in [a['ring'], *(a.get('holes') or [])] if len(r) > 2]
        self.lo, self.hi = self.rings[0].min(0), self.rings[0].max(0)
        self.low, self.loose = self.kind in LOW, self.surface not in HARD and self.surface not in GREEN
        wide = a.get('width') or 5.0
        self.axes = [(x['pts'], x.get('width') or wide) if isinstance(x, dict) else (x, wide) for x in a.get('axes') or ([a['axis']] if a.get('axis') else [])]
        self.seed = zlib.crc32(str(self.id).encode()) & 0xffff
        self.ways = []

    def inside(self, P):
        m = (P[:, 0] >= self.lo[0]) & (P[:, 0] <= self.hi[0]) & (P[:, 1] >= self.lo[1]) & (P[:, 1] <= self.hi[1])
        idx = np.nonzero(m)[0]
        if len(idx):
            hit = np.zeros(len(idx), bool)
            for r in self.rings:
                hit ^= in_poly(r.tolist(), P[idx, 0], P[idx, 1])
            m[idx] = hit
        return m

    def segs(self):
        A = np.concatenate(self.rings)
        return A, np.concatenate([np.roll(r, -1, 0) for r in self.rings])


def chain(edges):
    """The runs of the lines [(points, value)] that go on from end to end: [(points, value of each segment)]."""
    key = lambda p: (round(p[0], 2), round(p[1], 2))
    start = {}
    for n, (P, _) in enumerate(edges):
        start.setdefault(key(P[0]), []).append(n)
    ends = {key(P[-1]) for P, _ in edges}
    left, out = set(range(len(edges))), []
    for first in sorted(left, key=lambda n: key(edges[n][0][0]) in ends):
        if first not in left:
            continue
        left.discard(first)
        P, H = list(map(tuple, edges[first][0])), [edges[first][1]] * (len(edges[first][0]) - 1)
        while True:
            n = next((n for n in start.get(key(P[-1]), ()) if n in left), None)
            if n is None:
                break
            left.discard(n)
            P += list(map(tuple, edges[n][0][1:]))
            H += [edges[n][1]] * (len(edges[n][0]) - 1)
        out.append((np.array(P), np.array(H)))
    return out


def offset(P, d, closed):
    """The line P moved by d to its left normal (-uz, ux), with mitred corners."""
    D = np.diff(P, axis=0)
    U = D / np.maximum(np.hypot(D[:, 0], D[:, 1]), 1e-9)[:, None]
    N = np.stack([-U[:, 1], U[:, 0]], 1)
    a, b = np.concatenate([N[-1:] if closed else N[:1], N]), np.concatenate([N, N[:1] if closed else N[-1:]])
    m = a + b
    m /= np.maximum(np.hypot(m[:, 0], m[:, 1]), 1e-9)[:, None]
    return P + m * (d / np.maximum(0.5, (m * a).sum(1)))[:, None]


_files = {}


def measured(P, gap=0.0, low=False):
    """The points on an area of the measured roads of any tile, or nearer to one than gap (low: only the carriageways)."""
    P = np.asarray(P, np.float64).reshape(-1, 2)
    out = np.zeros(len(P), bool)
    t = ds.Town.get()['tiles']
    cell = np.floor((P - (t['x0'], t['z0'])) / t['size']).astype(int)
    for i, j in {(a + di, b + dj) for a, b in set(map(tuple, cell.tolist())) for di in (-1, 0, 1) for dj in (-1, 0, 1)}:
        if (i, j) not in _files:
            p = path_of(i, j)
            rows = json.load(open(p, encoding='utf-8'))['areas'] if os.path.exists(p) else []
            _files[i, j] = [Area(a, True) for a in rows if not a.get('level')]
        for a in _files[i, j]:
            if low and not a.low:
                continue
            m = np.nonzero(~out & (P > a.lo - gap).all(1) & (P < a.hi + gap).all(1))[0]
            if len(m):
                out[m] = a.inside(P[m])
                if gap > 0:
                    n = m[~out[m]]
                    out[n] = seg_dist(P[n], *a.segs()) < gap
    return out


class Pave:
    def __init__(self, R):
        self.R = R
        i, j = R.tile
        self.areas, edges, self.marks, self.things, self.quality, self.have = [], [], [], [], [], set()
        x0, z0, x1, z1 = R.rect
        site = R.tile == SITE
        cells = [(0, 0, a, b) for a, b in SITE_TILES] if site else [(di, dj, i + di, j + dj) for di in (0, -1, 1) for dj in (0, -1, 1)]
        for di, dj, ti, tj in cells:
            p = path_of(ti, tj)
            if os.path.exists(p):
                F = json.load(open(p, encoding='utf-8'))
                self.have.add((di, dj))
                islands_of_earth(F)
                for a in F['areas']:
                    if a.get('level'):                              # a bridge: its slab is the road
                        continue
                    q = Area(a, (di, dj) == (0, 0))
                    q.old = site and not on_public(q)
                    if q.own and not site or (q.hi > (x0 - REACH, z0 - REACH)).all() and (q.lo < (x1 + REACH, z1 + REACH)).all():
                        self.areas.append(q)
                edges += [e for e in F.get('edges') or [] if (di, dj) == (0, 0) or any(x0 - REACH < x < x1 + REACH and z0 - REACH < z < z1 + REACH for x, z in e['pts'])]
                self.quality += F.get('quality') or []
                if (di, dj) == (0, 0):
                    self.marks += F.get('marks') or []
                    self.things += F.get('things') or []
        if site:                                                    # a mark or a thing on the ground that stays goes
            self.old = np.array([a.old for a in self.areas])
            self.marks = [m for m in self.marks if not self.old_at(np.asarray(m.get('ring') or m['pts'], np.float64)).any()]
        self.A = np.concatenate([a.segs()[0] for a in self.areas])
        self.B = np.concatenate([a.segs()[1] for a in self.areas])
        self.of = np.concatenate([np.full(sum(len(r) for r in a.rings), n) for n, a in enumerate(self.areas)])
        self._borders(edges)
        self._ways()

    # ---- the borders of the areas

    def area_of(self, P):
        """The number of the area over each point, -1: the ground beside them."""
        out = np.full(len(P), -1)
        if not len(P):
            return out
        if not hasattr(self, '_lo'):
            self._lo, self._hi = np.array([a.lo for a in self.areas]), np.array([a.hi for a in self.areas])
        for n in np.nonzero((self._hi >= P.min(0)).all(1) & (self._lo <= P.max(0)).all(1))[0].tolist():
            out[self.areas[n].inside(P) & (out < 0)] = n
        return out

    def _borders(self, edges):
        low = np.array([a.low for a in self.areas])
        is_low = lambda P: (lambda n: (n >= 0) & low[np.maximum(n, 0)])(self.area_of(P))
        rows = []
        for e in edges:
            if e['kind'] not in ('curb', 'curb_low') or not e.get('h') or len(e['pts']) < 2:
                continue
            P = np.asarray(e['pts'], np.float64)
            keep = np.concatenate([[True], np.hypot(*np.diff(P, axis=0).T) > 0.004])
            P = P[keep]
            if len(P) < 2:
                continue
            # the raised side on the left normal
            D = np.diff(P, axis=0)
            q = int(np.hypot(D[:, 0], D[:, 1]).argmax())
            n = np.array([-D[q, 1], D[q, 0]]) / np.hypot(*D[q])
            m = (P[q] + P[q + 1]) / 2
            left, right = is_low(np.array([m + 0.04 * n, m - 0.04 * n]))
            if left and not right:
                P, n = P[::-1], -n
            b, c = self.area_of(np.array([m + 0.04 * n, m - 0.04 * n]))
            if (b < 0 or self.areas[b].kind != 'island') and self._bare_edge(c, m):
                continue                                             # the scan is younger than the photo of 2011, which shows earth there
            # a person must get over it (0.14 m); the border of an island can be higher
            rows.append((P, min(LEVEL_MAX if b >= 0 and self.areas[b].kind == 'island' else 0.135, float(e['h']))))
        self.curbs = chain(rows)                                     # [(points, height of each segment)], the carriage on the right
        cat = lambda L, w=2: np.concatenate(L) if L else np.zeros((0, w) if w else 0)
        self.CA, self.CB = cat([P[:-1] for P, _ in self.curbs]), cat([P[1:] for P, _ in self.curbs])
        self.CH = cat([H for _, H in self.curbs], 0)
        self.CS = cat([np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(P, axis=0).T))[:-1]]) for P, _ in self.curbs], 0)
        self.CL = np.hypot(*(self.CB - self.CA).T) if len(self.CA) else np.zeros(0)
        # points along the curbs with their heights: the ground between them takes the mean of the near ones
        from mathutils.kdtree import KDTree
        S, H = [], []
        for a, b, h, ln in zip(self.CA, self.CB, self.CH, self.CL):
            n = max(1, int(math.ceil(ln / 0.25)))
            for q in range(n):
                S.append(a + (b - a) * (q + 0.5) / n)
                H.append(h)
        self.sample_h = np.array(H)
        self.tree = KDTree(max(1, len(S)))
        for n, p in enumerate(S):
            self.tree.insert((p[0], p[1], 0.0), n)
        self.tree.balance()
        # each border segment of an area: beside what does it lie
        mid, D = (self.A + self.B) / 2, self.B - self.A
        ln = np.maximum(np.hypot(D[:, 0], D[:, 1]), 1e-9)
        n = np.stack([-D[:, 1], D[:, 0]], 1) / ln[:, None]
        s0, s1 = self.area_of(mid + 0.03 * n), self.area_of(mid - 0.03 * n)
        self.beside = np.where(s0 == self.of, s1, s0)
        with_curb = seg_dist(mid, self.CA, self.CB, 1.0) < 0.03
        self.with_curb = with_curb
        mine = low[self.of]
        theirs = (self.beside >= 0) & low[np.maximum(self.beside, 0)]
        self.flush = mine & ~theirs & ~with_curb & ~self._on_closed(mid)
        self.FA, self.FB = self.A[self.flush], self.B[self.flush]
        # where loose ground or asphalt ends without a curb the line wanders
        soft = np.array([a.loose for a in self.areas])
        grassy = np.array([a.surface in GREEN for a in self.areas])
        o = np.maximum(self.beside, 0)
        out_ = (self.beside < 0) | grassy[o]
        same = (self.beside >= 0) & np.array([MAT[a.surface] for a in self.areas], object)[self.of].__eq__(np.array([MAT[a.surface] for a in self.areas], object)[o])
        kind = np.array([a.kind for a in self.areas], object)
        paved_walk = np.isin(kind[self.of], ('sidewalk', 'island')) & ~soft[self.of] | (self.beside >= 0) & np.isin(kind[o], ('sidewalk', 'island')) & ~soft[o]
        tarred = np.array([a.surface.startswith('asphalt') for a in self.areas])
        amp = np.where(soft[self.of] & out_, 1.0, np.where((soft[self.of] ^ soft[o]) & ~out_, np.where(tarred[self.of] | tarred[o], 1.9, 0.9), np.where(tarred[self.of] & out_, 0.8, 0.0)))
        amp = np.where(with_curb | same | paved_walk | self._on_rect(mid) | grassy[self.of], 0.0, amp)
        first = np.where(self.beside >= 0, self.of < self.beside, True)   # each common border once
        self.wander_rows = np.nonzero((amp > 0) & first)[0]
        self.amp = amp

    def _bare_edge(self, n, m):
        """The photo of the road n at the point m says that earth or gravel lies beside it."""
        if n < 0:
            return False
        w = next((w for w in self.R.ways if w.id == self.areas[n].road), None)
        if w is None:
            return False
        rows = [q for q in self.quality if q.get('road') == w.id and q.get('s0') is not None]
        return self._verge(w, rows, m, 0.0) in ('dirt', 'gravel', 'dirt_grass')

    @staticmethod
    def _verge(w, rows, m, eps=1.0):
        """What the photos say lies beside the road w at the point m: `verges` is [left, right] along the road, `shoulder` both sides."""
        o, s = (float(v[0]) for v in w.project(m[:1], m[1:]))
        for q in rows:
            if q['s0'] - eps <= s <= q['s1'] + eps:
                says = (q.get('verges') or (None, None))[o > 0] or q.get('shoulder')
                if says:
                    return says
        return None

    def _on_rect(self, P, eps=0.006):
        x0, z0, x1, z1 = self.R.rect
        return (np.abs(P[:, 0] - x0) < eps) | (np.abs(P[:, 0] - x1) < eps) | (np.abs(P[:, 1] - z0) < eps) | (np.abs(P[:, 1] - z1) < eps)

    def _on_closed(self, P, eps=0.006):
        """On the border of a tile that has no file: there the road goes on as the base made it."""
        x0, z0, x1, z1 = self.R.rect
        m = np.zeros(len(P), bool)
        for d, on in (((-1, 0), np.abs(P[:, 0] - x0) < eps), ((1, 0), np.abs(P[:, 0] - x1) < eps), ((0, -1), np.abs(P[:, 1] - z0) < eps), ((0, 1), np.abs(P[:, 1] - z1) < eps)):
            if d not in self.have:
                m |= on
        return m

    @staticmethod
    def ragged(P):
        """How far a border without a curb wanders (m, times the `amp` of the border)."""
        x, z = P[..., 0], P[..., 1]
        return 0.50 * (noise(x * 0.45, z * 0.45, 171) - 0.5) + 0.26 * (noise(x * 1.9, z * 1.9, 172) - 0.5) + 0.12 * (noise(x * 6.0, z * 6.0, 173) - 0.5)

    def _drift(self, k, C):
        """The wander at the place C on the segments k: 0 at the ends of a run, so that the borders meet in their nodes."""
        return self.amp[k] * self.ragged(C) * smooth(self.calm(C) / 0.8)

    def calm(self, C):
        """The distance to the nearest node of the partition where a wandering border ends."""
        if not hasattr(self, '_nodes'):
            count = defaultdict(int)
            for n in self.wander_rows:
                for p in (self.A[n], self.B[n]):
                    count[round(p[0], 2), round(p[1], 2)] += 1
            self._nodes = np.array([p for p, c in count.items() if c != 2] or [(1e9, 1e9)])
        out = np.full(len(C), 9.0)
        for q in range(0, len(self._nodes), 400):
            N = self._nodes[q:q + 400]
            out = np.minimum(out, np.sqrt(((C[:, None] - N[None]) ** 2).sum(2)).min(1))
        return out

    # ---- the axes: tracks of the wheels, ruts, joints

    def _ways(self):
        R, made = self.R, {}
        town = {w.id: w for w in R.ways}
        rows = defaultdict(list)
        for q in self.quality:
            if q.get('s0') is not None and q.get('road') is not None:
                rows[q['road']].append(q)
        for a in self.areas:
            axes = a.axes
            if not axes and a.low:                                  # the roads of the map that run through it
                axes = [(w.P.tolist(), 2 * w.half) for w in R.ways if w.cls != 'path' and a.inside(w.P).any()] or [(w.P.tolist(), 2 * w.half) for w in R.ways if w.id == a.road]
            for pts, width in axes:
                if len(pts) < 2:
                    continue
                key = (tuple(map(tuple, pts)), a.surface if a.loose else 'hard', width)
                if key not in made:
                    base = town.get(a.road)
                    w = ds.Way(dict(id=a.road or a.id, cls='path' if a.kind == 'path' else base.cls if base else 'service', surface='asphalt' if a.surface in HARD else 'dirt', curb=False, lit=False, width=width, sidewalk=None, pts=pts))
                    if w.L < 1:
                        continue
                    self._segments(w, a, rows.get(a.road, []), base)
                    made[key] = w
                a.ways.append(made[key])
        for w in made.values():                                      # the areas whose points lie in rows along it
            w.uses = [n for n, a in enumerate(self.areas) if w in a.ways and (a.loose or len(a.ways) == 1)]
        self.ways = list(made.values())
        self._pieces()
        self._shoulders(rows, town)
        self._dusty()

    def _shoulders(self, rows, town):
        """The strip of bare earth or gravel between a road without a curb and the grass: cars drive on it when they pass and
        turn. One row for each border segment, with its width at both ends. The photo of the segment says earth, gravel or grass
        (then only a worn edge); without a photo the class of the road does."""
        self.sh = np.zeros(0, int)
        green = np.array([a.surface in GREEN for a in self.areas])
        cand = np.nonzero(self.flush & ((self.beside < 0) | green[np.maximum(self.beside, 0)]))[0]
        keep, wide, soil = [], [], []
        for n in cand.tolist():
            a = self.areas[self.of[n]]
            if a.surface in GREEN or a.old or np.hypot(*(self.B[n] - self.A[n])) < 1e-3:      # old: the site keeps that road as it is
                continue
            m = (self.A[n] + self.B[n]) / 2
            w = town.get(a.road)
            cls = w.cls if w else 'service'
            says = self._verge(w, rows.get(a.road, []), m) if w is not None else None
            width = {'main': 0.75, 'street': 0.80}.get(cls, 0.62) * (0.8 if a.loose else 1.0) * (1.5 if a.id.startswith('jct') else 1.0)
            width *= {'dirt': 1.8, 'gravel': 2.0, 'dirt_grass': 1.6, 'grass': 1.0, 'curb': 0.3}.get(says, 1.0)
            if any(t['kind'] == 'sign' and str(t.get('code'))[:3] == '541' and math.dist((t['x'], t['z']), m) < 11 for t in self.things):
                width *= 1.6                                           # a bus stops here
            keep.append(n)
            wide.append(width)
            soil.append(1.0 if says == 'gravel' or says is None and cls == 'main' or a.surface == 'gravel' and says != 'dirt' else 0.60)
        if not keep:
            return
        self.sh, w, self.soil = np.array(keep), np.array(wide), np.array(soil)      # soil: 1 sand and gravel, 0.6 brown earth
        # one width at a common point; it fades out only where a curb or a paved walk begins, at a drive of earth it goes on
        at = defaultdict(list)
        for q, n in enumerate(keep):
            for p in (self.A[n], self.B[n]):
                at[round(p[0], 2), round(p[1], 2)].append(q)
        end = lambda P: np.array([w[at[round(p[0], 2), round(p[1], 2)]].mean() for p in P])
        self.shw = np.stack([end(self.A[self.sh]), end(self.B[self.sh])], 1)
        ends = np.array([p for p, q in at.items() if len(q) != 2] or [(1e9, 1e9)])
        walk = np.array([a.kind == 'sidewalk' and not a.loose for a in self.areas])[self.of]
        hard = seg_dist(ends, self.CA, self.CB, 1.0) < 0.3
        if walk.any():
            hard |= seg_dist(ends, self.A[walk], self.B[walk], 1.0) < 0.3
        self.shends = ends[hard] if hard.any() else np.array([(1e9, 1e9)])

    def strip(self, k, t, C):
        """The width of the shoulder at the places C (t along the rows k of `sh`)."""
        w = self.shw[k, 0] * (1 - t) + self.shw[k, 1] * t
        full = np.maximum(self.shw[k].max(1), 1e-9)
        x, z = C[:, 0], C[:, 1]
        v = 0.10 + 1.5 * noise(x * 0.27, z * 0.27, 91) + 0.9 * (noise(x * 0.85, z * 0.85, 92) - 0.5) + 0.4 * (noise(x * 2.4, z * 2.4, 93) - 0.5)
        d = np.full(len(C), 9.0)
        for q in range(0, len(self.shends), 400):
            d = np.minimum(d, np.sqrt(((C[:, None] - self.shends[None, q:q + 400]) ** 2).sum(2)).min(1))
        return np.clip(np.maximum(w, full * 0.9) * v, 0.16 + 0.24 * noise(x * 1.3, z * 1.3, 95), 1.9) * smooth(d / 4.0)

    def shoulder(self, M):
        """(the distance of each point to the road, m; the width of the shoulder there, 0: none; its soil)."""
        if not len(self.sh):
            return np.full(len(M), 9.0), np.zeros(len(M)), np.zeros(len(M))
        d, k, t = closest(M, self.A[self.sh], self.B[self.sh], 3.0)
        near_ = np.nonzero(k >= 0)[0]
        out = np.zeros(len(M))
        a, b = self.A[self.sh[k[near_]]], self.B[self.sh[k[near_]]]
        out[near_] = self.strip(k[near_], t[near_], a + (b - a) * t[near_][:, None])
        return np.where(k >= 0, d, 9.0), out, np.where(k >= 0, self.soil[np.maximum(k, 0)], 0.0)

    def _dusty(self):
        """The border segments of paved ground beside earth or gravel, or beside a shoulder: from there dust and small stones
        lie on it. `du`: the segments, `duw`: how wide at the most, `duk`: 0 brown earth of a shoulder, 0.5 earth, 1 gravel."""
        paved = np.array([a.surface in HARD and not a.old for a in self.areas])
        loose = np.array([a.loose for a in self.areas])
        gravel = np.array([a.surface == 'gravel' for a in self.areas])
        o = np.maximum(self.beside, 0)
        beside = np.nonzero(paved[self.of] & (self.beside >= 0) & loose[o] & ~self.with_curb)[0]
        rows = [(n, 1.15, 1.0 if gravel[self.beside[n]] else 0.5) for n in beside.tolist()]
        rows += [(n, 0.55, 1.0 if k > 0.8 else 0.0) for n, k in zip(self.sh.tolist(), self.soil.tolist() if len(self.sh) else []) if paved[self.of[n]]]
        self.du = np.array([r[0] for r in rows], int)
        self.duw, self.duk = np.array([r[1] for r in rows]), np.array([r[2] for r in rows])

    @staticmethod
    def _spread(P, wide):
        """How far the dust goes at the places P of the border, m."""
        x, z = P[:, 0], P[:, 1]
        return wide * np.clip(0.25 + 1.0 * noise(x * 0.35, z * 0.35, 181) + 0.5 * (noise(x * 1.3, z * 1.3, 182) - 0.5), 0.25, 1.0)

    def dust(self, X):
        """(how much dust lies at the points X of paved ground, 0..1; its kind)."""
        # the wheels throw earth and stones out of the holes
        spill, H = np.zeros(len(X)), self._deep()
        for x, z, rad in H[((H[:, :2] > X.min(0) - 2) & (H[:, :2] < X.max(0) + 2)).all(1)] if len(H) and len(X) else ():
            spill = np.maximum(spill, 0.62 * np.clip(1 - (np.hypot(X[:, 0] - x, X[:, 1] - z) - 0.8 * rad) / 0.75, 0, 1))
        if not len(self.du):
            return spill, 1.0 * (spill > 0)
        d, k, t = closest(X, self.A[self.du], self.B[self.du], 1.6)
        q = np.maximum(k, 0)
        C = self.A[self.du[q]] + (self.B[self.du[q]] - self.A[self.du[q]]) * t[:, None]
        n = self.area_of(X)
        over = (n < 0) | ~np.array([a.surface in HARD for a in self.areas])[np.maximum(n, 0)]      # the broken edge beyond the line of the map
        much = np.where(over & (d < 0.6), 1.0, np.clip(1 - d / np.maximum(self._spread(C, self.duw[q]), 0.05), 0, 1))
        much = np.where(k >= 0, much, 0.0)
        return np.maximum(much, spill), np.where(spill > much, 1.0, np.where(k >= 0, self.duk[q], 0.0))

    def _deep(self):
        if not hasattr(self, '_deep_'):
            self._deep_ = np.array([(*w.at(h[0], h[1])[:2], h[2]) for w in self.ways for h in w.holes if h[4]]).reshape(-1, 3)
        return self._deep_

    def hollow(self, X, n):
        """The dip of a bay of earth: cars turn there."""
        out = np.zeros(len(X))
        for a_n in self.bays:
            v = np.nonzero(n == a_n)[0]
            if len(v):
                d = seg_dist(X[v], *self.areas[a_n].segs(), 6.0)
                x, z = X[v, 0], X[v, 1]
                out[v] = -(0.045 * smooth(d / 1.8) * (0.4 + 1.2 * noise(x * 0.4, z * 0.4, 191)) + 0.02 * smooth(d / 0.6) * noise(x * 1.4, z * 1.4, 192))
        return out

    @property
    def bays(self):
        return [n for n, a in enumerate(self.areas) if a.id.startswith('bay:') and a.loose and not a.ways]

    def bay_pools(self):
        """The outlines of the puddles in the bays: in the hollows, away from the border."""
        out = []
        for a_n in self.bays:
            a = self.areas[a_n]
            P = self._net(a.lo, a.hi, 0.7, a.inside)
            if not len(P):
                continue
            d = seg_dist(P, *a.segs(), 6.0)
            low = self.hollow(P, np.full(len(P), a_n))
            mine = []
            for q in np.argsort(low).tolist():
                if len(mine) >= (1 if len(P) < 60 else 2 if len(P) < 200 else 3):
                    break
                r = min(0.55 + 0.75 * h01(a.seed, q, 'pool'), (d[q] - 0.35) / 1.25)
                if r < 0.4 or any(math.dist(P[q], c) < r + e + 1.2 for c, e in mine):
                    continue
                mine.append((P[q], r))
                t = 6.283 * h01(a.seed, q, 'yaw')
                out.append(np.array(ds.pool_ring(P[q][0], P[q][1], math.cos(t), math.sin(t), r, r * (0.45 + 0.35 * h01(a.seed, q, 'b')), (a.seed + q) & 0xffff)))
        return out

    def _pieces(self):
        """Where the asphalt was laid again: pieces of a lane, of the whole width, of a junction, lighter or darker than the
        rest, with a straight seam. [(outline, factor of the colour, area)]."""
        self.pieces = []
        for n, a in enumerate(self.areas):
            if not a.low or not a.surface.startswith('asphalt') or not a.ways:
                continue
            w = a.ways[0]
            wear = min(3, a.wear + (1 if a.surface == 'asphalt_patched' else 0))
            r = lambda *q: h01(a.id, 'piece', *q)
            size = abs(ds.area2(list(map(tuple, a.rings[0])))) / 2
            mine = []
            for q in range(int(size / ({0: 600, 1: 200, 2: 75, 3: 45} if a.surface == 'asphalt_patched' else {0: 1500, 1: 900, 2: 600, 3: 400})[wear] + r('n'))):
                for turn in range(14):
                    p = np.array(w.at(r(q, turn, 'x') * w.L)[:2]) if len(a.ways) == 1 else a.lo + (a.hi - a.lo) * (r(q, turn, 'x'), r(q, turn, 'z'))
                    if self.area_of(p[None])[0] != n:
                        continue
                    if len(a.ways) == 1:                            # along the road: one lane or both
                        s = float(w.project(p[:1], p[1:])[1][0])
                        L, side = (2.5 + 24 * r(q, 'l') ** 2) * 0.86 ** turn, (1 if r(q, 'd') < 0.5 else -1)
                        o0, o1 = (-w.half + 0.35, w.half - 0.35) if r(q, 'w') < 0.25 else sorted((side * 0.04, side * (w.half - 0.35)))
                        S = np.arange(s, s + L + 0.01, L / max(1, round(L / 2)))
                        if S[-1] > w.L or S[0] < 0:
                            continue
                        ring = [w.at(v, o0)[:2] for v in S] + [w.at(v, o1)[:2] for v in S[::-1]]
                    else:
                        t = min(a.ways, key=lambda v: abs(float(v.project(p[:1], p[1:])[0][0])))
                        _, _, ux, uz = t.at(float(t.project(p[:1], p[1:])[1][0]))
                        L, W = 3 + 6 * r(q, 'l'), 2 + 2.5 * r(q, 'w')
                        ring = [p + np.array([ux, uz]) * L * i + np.array([-uz, ux]) * W * k for i, k in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5))]
                    ring = np.array(ring)
                    dense = np.concatenate([np.linspace(x, y, 6)[:-1] for x, y in zip(ring, np.roll(ring, -1, 0))])
                    if (self.area_of(dense) != n).any() or seg_dist(dense, self.A, self.B, 1.0).min() < 0.2:
                        continue
                    if any(seg_dist(dense, *ds.ring_segs(o)).min() < 0.25 or in_poly(o.tolist(), *dense[:1].T)[0] or in_poly(ring.tolist(), *o[:1].T)[0] for o in mine):
                        continue
                    mine.append(ring)
                    self.pieces.append((ring, 0.64 + 0.26 * r(q, 'c') if r(q, 't') < 0.6 else 1.08 + 0.20 * r(q, 'c'), n))
                    break

    def _segments(self, w, a, rows, base):
        n = max(1, int(round(w.L / ds.SEG)))
        r = h01(w.id, 'state')
        for k in range(n):
            s0, s1 = w.L * k / n, w.L * (k + 1) / n
            st = dict(surface=a.surface, wear=a.wear, potholes=0, ruts=None, puddles=0, shoulder='grass', loose_stone=0, marking='none')
            if a.surface == 'gravel':
                st.update(ruts=dict(depth=0.022, gauge=1.55, grass_mid=False), loose_stone=1, potholes=1 if h01(w.id, k) < 0.5 else 0, puddles=1 if h01(w.id, k, 'p') < 0.4 else 0)
            elif a.surface.startswith('dirt'):
                st.update(ruts=dict(depth=0.05 + 0.03 * r, gauge=1.5, grass_mid=a.surface == 'dirt_grass'), potholes=1, puddles=1 if h01(w.id, k, 'p') < 0.6 else 2)
            if a.kind == 'path':
                st.update(ruts=None, potholes=0, puddles=0)
            if base is not None and rows:
                x, z, *_ = w.at((s0 + s1) / 2)
                s = float(base.project(np.array([x]), np.array([z]))[1][0])
                hit = next((q for q in rows if q['s0'] <= s <= q['s1']), None)
                if hit:
                    st.update({q: hit[q] for q in ('wear', 'potholes', 'ruts', 'puddles', 'loose_stone') if hit.get(q) is not None})
            g = ds.segment(w, s0, s1, st)
            g['loose'], g['slab'], g['broken'] = 1.0 if a.loose else 0.0, 1.0 if a.surface == 'concrete_slab' else 0.0, 0.0
            w.segs.append(g)
        self.R._holes(w)
        self.R._plan_pools(w)

    def covers_way(self, w):
        """Most of the road of the map in this tile lies on the areas: this module makes it."""
        x0, z0, x1, z1 = self.R.rect
        s = np.linspace(0, w.L, max(3, int(w.L / 3)))
        P = np.array([w.at(q)[:2] for q in s])
        P = P[(P[:, 0] > x0 - 6) & (P[:, 0] < x1 + 6) & (P[:, 1] > z0 - 6) & (P[:, 1] < z1 + 6)]      # its border can lie here, the road beside the tile
        return bool(len(P)) and (seg_dist(P, self.A, self.B, 4.0) < 1.5).__or__(self.area_of(P) >= 0).mean() > 0.6

    def paved(self, P, gap):
        """On an area that is no lawn, or on its edge."""
        n = self.area_of(P)
        green = np.array([a.surface in GREEN for a in self.areas])
        hard = ~green[self.of]
        return (n >= 0) & ~green[np.maximum(n, 0)] | (seg_dist(P, self.A[hard], self.B[hard], gap + 0.1) < gap)

    def near(self, P, gap, low=False):
        """On an area or nearer to it than gap (low: only the carriageways)."""
        n = self.area_of(P)
        if not low:
            return (n >= 0) | (seg_dist(P, self.A, self.B, max(gap, 0.0) + 0.1) < gap)
        is_low = np.array([a.low for a in self.areas])
        m = is_low[self.of]
        return (n >= 0) & is_low[np.maximum(n, 0)] | (seg_dist(P, self.A[m], self.B[m], max(gap, 0.0) + 0.1) < gap)

    # ---- the base triangles that go

    def take(self, G, M):
        m = np.zeros(len(G.T), bool)
        X = G.V[:, [0, 2]]
        x0, z0, x1, z1 = self.R.rect
        near_v = np.zeros(len(X), bool)
        for q in (X, M):
            on = (self.area_of(q) >= 0) | (seg_dist(q, self.A, self.B, 4.0) < MARGIN)
            if q is M:
                m |= on
            else:
                near_v = on
        m |= near_v[G.T].any(1)
        # a triangle that is larger than the areas over it
        n = np.maximum(1, np.ceil(np.hypot(*(self.B - self.A).T) / 0.4)).astype(int)
        S = np.concatenate([a + (b - a) * (np.arange(c)[:, None] / c) for a, b, c in zip(self.A, self.B, n)])
        for r in (0.0, 0.7, MARGIN):
            for q in range(8 if r else 1):
                P = S + r * np.array([math.cos(q * math.pi / 4), math.sin(q * math.pi / 4)])
                P = P[(P[:, 0] > x0) & (P[:, 0] < x1) & (P[:, 1] > z0) & (P[:, 1] < z1)]
                if len(P):
                    t, _ = G.locate(P[:, 0], P[:, 1])
                    m[t[t >= 0]] = True
        return m

    def old_at(self, P):
        """The points on an area whose ground was made by hand and stays (only on the site)."""
        n = self.area_of(P)
        return (n >= 0) & self.old[np.maximum(n, 0)] if hasattr(self, 'old') else np.zeros(len(P), bool)

    def by_hand(self, P):
        """On an area of the tiles under the site whose ground stays."""
        n, (x0, z0, x1, z1) = self.area_of(P), SITE_RECT
        old = np.array([not on_public(a) and x0 < (a.lo[0] + a.hi[0]) / 2 < x1 and z0 < (a.lo[1] + a.hi[1]) / 2 < z1 for a in self.areas])
        return (n >= 0) & old[np.maximum(n, 0)] | (seg_dist(P, self.A[old[self.of]], self.B[old[self.of]], 2.5) < 2.0 if old.any() else False)

    def old_curbs(self, ground):
        """The triangles of the curbs of the base tile that stand on the new ground: {n: number of indices, t: [...]}."""
        if 'curb_mesh' not in ground:
            raise SystemExit(f'tile {self.R.tile}: its ground file is too old: bun tools/town_ground.mjs --force')
        C = ground['curb_mesh']
        if not C:
            return None
        G = self.R.G
        V = np.asarray(C['pos'], np.float64).reshape(-1, 3)
        T = np.asarray(C['idx']).reshape(-1, 3)
        M = V[T].mean(1)
        t, _ = G.locate(M[:, 0], M[:, 2])
        gone = (t >= 0) & (self.R.tag[np.maximum(t, 0)] == ds.PAVED) & self.R.cut[np.maximum(t, 0)]
        # the curb of an old road that was wider stands in the grass beside the new one
        # (the tiles under the site have the curbs of the roads there too)
        x0, z0, x1, z1 = SITE_RECT
        old = np.array([not on_public(a) and x0 < (a.lo[0] + a.hi[0]) / 2 < x1 and z0 < (a.lo[1] + a.hi[1]) / 2 < z1 for a in self.areas])
        P, mine = M[:, [0, 2]], ~old[self.of]
        off = np.array([w.id in moved_roads() for w in self.R.ways] + [False])
        near_ = np.nonzero(~gone & ((seg_dist(P, self.A[mine], self.B[mine], 6.0) < 5.0) | off.any()))[0]
        if old.any():
            near_ = near_[seg_dist(P[near_], self.A[~mine], self.B[~mine], 3.0) > 2.0]
        best, whose = np.full(len(near_), 4.0), np.full(len(near_), -1)
        for k, w in enumerate(self.R.ways):
            if len(near_) and w.cls != 'path':
                d = np.abs(np.abs(w.project(P[near_, 0], P[near_, 1])[0]) - w.half)
                m = d < best
                best[m], whose[m] = d[m], k
        paved = np.array([w.id in self.R.paved for w in self.R.ways] + [False])
        gap = seg_dist(P[near_], self.A[mine], self.B[mine], 6.0)
        n = self.area_of(P[near_])
        on = (n >= 0) & ~old[np.maximum(n, 0)] | (gap < 1.0)
        gone[near_[paved[whose] & (gap < 5.0) | off[whose] | on]] = True
        return dict(n=int(len(T) * 3), t=np.nonzero(gone)[0].tolist())

    # ---- heights

    def raise_of(self, X, dc):
        """How high the ground beside the carriageways stands over the base: the curbs near it, less with the distance."""
        out = np.zeros(len(X))
        near_ = np.nonzero((dc < 5.0) | np.isin(self.area_of(X), self.isles))[0]
        if not len(near_) or not len(self.sample_h):
            return out
        for v in near_.tolist():
            w = h = 0.0
            for _, n, d in self.tree.find_n((X[v, 0], X[v, 1], 0.0), 12):
                q = 1.0 / (d + 0.12) ** 3
                w += q
                h += q * self.sample_h[n]
            out[v] = h / w
        # down again: beside the raised areas, and on a path that leaves the road
        tall = np.array([not a.low for a in self.areas])
        inside = self.area_of(X[near_])
        on = (inside >= 0) & tall[np.maximum(inside, 0)]
        far = np.where(on, 0.0, np.minimum(np.maximum(dc[near_] - CURB, 0.0), seg_dist(X[near_], *self._tall(), FALL + 0.1)))
        far = np.where(np.isin(inside, self.isles), 0.0, far)
        fade = np.where(np.isin(inside, self.isles), 1.0, 1 - smooth((dc[near_] - 2.6) / 2.4))
        out[near_] *= fade * (1 - smooth(far / FALL))
        return out

    def _tall(self):
        """The borders of the raised areas that touch a curb: the ground beside them keeps their height."""
        if not hasattr(self, '_tall_'):
            tall = np.array([not a.low for a in self.areas])[self.of]
            near_ = seg_dist((self.A + self.B) / 2, self.CA, self.CB, 4.0) < 3.6
            self._tall_ = self.A[tall & near_], self.B[tall & near_]
        return self._tall_

    @property
    def isles(self):
        return [n for n, a in enumerate(self.areas) if a.kind == 'island']

    def crops(self):
        """The fields with a crop: their number in the piece of a face is CROP + their place here."""
        return [f for f in getattr(self.R, 'fields', ()) if getattr(f, 'crop', None)]

    def _at_road(self, P):
        """On an area of the road map or so near to one that no crop grows there."""
        return (self.area_of(P) >= 0) | (seg_dist(P, self.A, self.B, 1.0) < 0.6)

    def relief(self, X, rim):
        """The new surface over the base ground at the points X; rim: the distance to the old ground."""
        R = self.R
        X = np.round(X, 3)                                           # the float32 of two tiles differ in the last bit
        n = self.area_of(X)
        low = (n >= 0) & np.array([a.low for a in self.areas])[np.maximum(n, 0)]
        dc = closest(X, self.CA, self.CB, 6.0)[0]
        df = seg_dist(X, self.FA, self.FB, 3.0)
        # the carriageway: a gutter along the curb, a soft swell, the ruts of loose ground
        road = -0.016 * (1 - smooth(dc / 0.45)) + 0.022 * (noise(X[:, 0] * 0.22, X[:, 1] * 0.22, 61) - 0.5) * smooth(np.minimum(dc, df) / 1.2)
        loose = np.array([a.loose for a in self.areas])
        for a_n in np.unique(n[n >= 0]):
            a = self.areas[a_n]
            if not a.ways or not (a.loose or a.surface == 'concrete_slab') or a.kind not in ('carriage', 'parking', 'driveway'):
                continue
            v = np.nonzero(n == a_n)[0]
            seg = self.of == a_n
            other = np.maximum(self.beside, 0)
            hard_side = seg & ((self.beside < 0) | ~loose[other] | (np.array([MAT[q.surface] for q in self.areas], object)[other] != MAT[a.surface])) & ~self._on_open((self.A + self.B) / 2)
            edge = smooth((seg_dist(X[v], self.A[hard_side], self.B[hard_side], 2.0) - 0.05) / 0.5)
            left = np.ones(len(v))
            for w in a.ways:
                o, s = w.project(X[v, 0], X[v, 1])
                on = smooth((w.half + 0.3 - np.abs(o)) / 0.5) * smooth(np.minimum(s, w.L - s) / 1.5 + 0.02)
                road[v] += R.relief(w, s, o) * on * left * edge
                left *= 1 - on
        road += self.hollow(X, n)
        # the edge of much repaired asphalt without a curb has sunk where the lorries go
        weak = (n >= 0) & np.array([a.surface == 'asphalt_patched' and a.wear >= 2 for a in self.areas])[np.maximum(n, 0)]
        road -= weak * 0.045 * smooth(1 - df / 1.1) * smooth((noise(X[:, 0] * 0.16, X[:, 1] * 0.16, 201) - 0.42) / 0.25) * smooth(dc / 1.5)
        up = np.minimum(self.raise_of(X, dc), RAMP * df)
        # a lawn in the middle of a junction is a low mound
        for a_n in self.isles:
            a = self.areas[a_n]
            v = np.nonzero(n == a_n)[0]
            if len(v) and a.surface in GREEN:
                d = seg_dist(X[v], self.CA, self.CB, 12.0)
                up[v] += 0.06 * smooth((d - 0.3) / 6.0) + (0.10 * smooth(seg_dist(X[v], *a.segs(), 2.0) / 0.5) if a.surface == 'flowerbed' else 0.0)
            elif len(v):
                up[v] += 0.05 * smooth((seg_dist(X[v], *a.segs(), 3.0) - CURB) / 0.9)
        k = np.where(low, 0.0, np.where(n >= 0, 1.0, 1.0)) * np.minimum(1.0, dc / FACE)
        k = np.where(low, 0.0, k)
        side = np.where(low, road, np.where(dc < FACE, road * (1 - dc / FACE), 0.0) + up * k)
        return side * smooth((rim - 0.04) / 0.42), n, low

    def _on_open(self, P, eps=0.006):
        return self._on_rect(P, eps) & ~self._on_closed(P, eps)

    # ---- the lines of the mesh

    def lines(self, scale):
        """[(points, gap to an earlier point)]: the lines that must be edges, the first ones first."""
        out = []
        for P, H in self.curbs:
            closed = len(P) > 3 and np.hypot(*(P[0] - P[-1])) < 0.02
            out.append((P, 0.004))
            out += [(offset(P, d, closed), 0.009) for d in (FACE, CURB)]
        # the other borders: straight ones as they are, the ragged ones as they wander
        ragged = np.zeros(len(self.A), bool)
        ragged[self.wander_rows] = True
        ln = np.hypot(*(self.B - self.A).T)
        rows = []
        for n in np.nonzero(~(self.amp > 0) & (ln > 0.004))[0].tolist():
            if self.beside[n] >= 0 and self.of[n] > self.beside[n] or seg_dist(((self.A[n] + self.B[n]) / 2)[None], self.CA, self.CB, 1.0)[0] < 0.03:
                continue
            rows.append((self.A[n:n + 1].tolist() + self.B[n:n + 1].tolist(), n))
        for P, _ in chain(rows):
            D = np.hypot(*np.diff(P, axis=0).T)
            q = [np.linspace(P[k], P[k + 1], max(1, int(math.ceil(D[k] / 2.0))) + 1)[:-1] for k in range(len(D))]
            out.append((np.concatenate([*q, P[-1:]]), 0.02))
        for P, H in chain([(self.A[n:n + 1].tolist() + self.B[n:n + 1].tolist(), n) for n in self.wander_rows.tolist()]):
            Q, K = [], []
            for a, b, n in zip(P, P[1:], H):
                c = max(1, int(math.ceil(math.hypot(*(b - a)) / ((0.36 if self.amp[n] > 0.9 else 0.55) * scale))))
                Q.append(a + (b - a) * (np.arange(c)[:, None] / c))
                K += [n] * c
            Q, K = np.concatenate([*Q, P[-1:]]), np.array(K + [H[-1]]).astype(int)
            closed = np.hypot(*(P[0] - P[-1])) < 0.02
            S = offset(Q, 1.0, closed) - Q
            S /= np.maximum(np.hypot(*S.T), 1e-9)[:, None]
            out.append((Q + S * self._drift(K, Q)[:, None], 0.03))
        # and across the dust on the paved side
        for P, H in chain([(self.A[n:n + 1].tolist() + self.B[n:n + 1].tolist(), q) for q, n in enumerate(self.du.tolist())]):
            Q, K = [], []
            for a, b, q in zip(P, P[1:], H):
                c = max(1, int(math.ceil(math.hypot(*(b - a)) / (0.7 * scale))))
                Q.append(a + (b - a) * (np.arange(c) / c)[:, None])
                K += [int(q)] * c
            Q = np.concatenate(Q)
            if len(Q) < 2:
                continue
            S = offset(Q, 1.0, False) - Q
            S /= np.maximum(np.hypot(*S.T), 1e-9)[:, None]
            if self.area_of((Q[len(Q) // 2] + 0.05 * S[len(Q) // 2])[None])[0] != self.of[self.du[K[len(Q) // 2]]]:
                S = -S
            w = self._spread(Q, self.duw[K])
            out += [(Q + S * w[:, None], 0.15)] + ([(Q + S * (0.5 * w)[:, None], 0.15)] if self.duw[K].max() > 0.8 else [])
        # vertices across the shoulders: the grass comes back over their width
        for P, H in chain([(self.A[n:n + 1].tolist() + self.B[n:n + 1].tolist(), q) for q, n in enumerate(self.sh.tolist())]):
            Q, K, T = [], [], []
            for a, b, q in zip(P, P[1:], H):
                q = int(q)
                c = max(1, int(math.ceil(math.hypot(*(b - a)) / (0.5 * scale))))
                t = np.arange(c) / c
                Q.append(a + (b - a) * t[:, None])
                K += [q] * c
                T += (t if np.hypot(*(a - self.A[self.sh[q]])) < 0.02 else 1 - t).tolist()
            Q = np.concatenate(Q)
            K, T = np.array(K), np.array(T)
            if len(Q) < 3:
                continue
            S = offset(Q, 1.0, False) - Q
            S /= np.maximum(np.hypot(*S.T), 1e-9)[:, None]
            m = Q[len(Q) // 2] + 0.05 * S[len(Q) // 2]
            n = self.area_of(m[None])[0]
            if n >= 0 and self.areas[n].low:
                S = -S
            w = self.strip(K, T, Q)
            for run in np.split(np.arange(len(Q)), np.nonzero(np.diff((w > 0.12).astype(int)))[0] + 1):
                if len(run) > 1 and w[run[0]] > 0.12:
                    out += [(Q[run] + S[run] * (w[run] * f + more)[:, None], 0.12) for f, more in ((0.45, 0.0), (1.0, 0.0), (1.0, 0.45))]
        return out

    def inner(self, scale):
        """Lines and points inside the areas: (lines, points, pits, pools)."""
        R = self.R
        lines, grid, pits, pools = [], [], [], []
        for w in self.ways:
            loose = w.segs[0]['loose'] > 0
            slab = w.segs[0]['slab'] > 0
            if w.cls == 'path':
                st = w.stations(0, w.L, 1.4 * scale)
                grid.append(np.stack([st[:, 1], st[:, 2]], 1))
                continue
            along, cross = (0.6 * scale, 0.28) if loose else (1.5, w.half / 2) if slab else (2.2 * scale, 0.78)
            st = w.stations(0, w.L, along)
            sway = R.sway(w, st[:, 0]) if loose else np.zeros(len(st))
            row = lambda o: np.stack([st[:, 1] + st[:, 3] * o, st[:, 2] + st[:, 4] * o], 1)
            for q in range(-int(w.half / cross) - 1, int(w.half / cross) + 2):
                P = row(sway + q * cross)
                P[::2] += 0.0
                o = w.project(P[:, 0], P[:, 1])[0]
                P = P[np.abs(o - sway - q * cross) < 0.05]
                grid.append(P[np.isin(self.area_of(P), w.uses)])
            if any(g['grass'] for g in w.segs):
                for sg in (-1, 1):
                    c = R.crest(w, st[:, 0], sg)
                    for more in (0.0, 0.15):
                        lines.append((row(sway + sg * (c + more)), 0.03))
                lines.append((row(sway), 0.03))
            if slab:
                for o in (-0.02, 0.02):
                    lines.append((row(np.full(len(st), o)), 0.012))
                for r in range(1, int(w.L / ds.SLAB)):
                    for e in (-0.02, 0.02):
                        x, z, ux, uz = w.at(r * ds.SLAB + e)
                        o = np.linspace(-w.half - 0.3, w.half + 0.3, 7)
                        lines.append((np.stack([x - uz * o, z + ux * o], 1), 0.012))
            for hole in w.holes:
                if hole[4]:
                    pits.append((hole, np.array(R.hole_ring(w, hole, 1.0)), np.array(R.hole_ring(w, hole, 0.80))))
            pools += [np.array(p) for p in w.pools]
        pools += self.bay_pools()
        # the paths and drives of the yards that come up to a road: their part on the ground beside it
        for b in R.beds.beds if R.beds else ():
            ring = np.asarray(b.ring, np.float64)
            if (ring.max(0) > np.array(R.rect[:2]) - 2).all() and (ring.min(0) < np.array(R.rect[2:]) + 2).all():
                P = np.concatenate([ring, ring[:1]])
                out_ = self.area_of(P) < 0
                for part in np.split(np.arange(len(P)), np.nonzero(~out_)[0]):
                    part = part[out_[part]]
                    if len(part) > 1:
                        lines.append((P[part], 0.03))
        # the edge of a crop beside the road, where it runs over triangles that the road took
        for f in self.crops():
            for ring in [f.edge] + f.edges:
                P = np.array(ring + ring[:1])
                out_ = ~self._at_road(P) & ~self._on_rect(P, 0.6)
                for part in np.split(np.arange(len(P)), np.nonzero(~out_)[0]):
                    part = part[out_[part]]
                    if len(part) > 1:
                        lines.append((P[part], 0.10))
        for ring, _, _ in self.pieces:
            P = np.concatenate([ring, ring[:1]])
            lines.append((np.concatenate([*(np.linspace(x, y, max(1, int(math.ceil(math.dist(x, y) / 1.6))) + 1)[:-1] for x, y in zip(P, P[1:])), P[-1:]]), 0.03))
        # the junctions, the other areas and the ground beside them: a net of triangles
        lo, hi = np.array(R.rect[:2]) - 2, np.array(R.rect[2:]) + 2
        for a in self.areas:
            step = (1.35 if a.kind in LOW else 1.6) * scale
            if a.ways and (a.loose or len(a.ways) == 1) or (a.hi < lo).any() or (a.lo > hi).any():
                continue
            grid.append(self._net(a.lo, a.hi, step, a.inside))
        for s in (0.55, 1.25):
            rows = []
            for P in (r for a in self.areas for r in a.rings):
                P = np.concatenate([P, P[:1]])
                D = np.hypot(*np.diff(P, axis=0).T)
                at = np.arange(0, D.sum(), 1.2 * scale)
                S = np.concatenate([[0], np.cumsum(D)])
                C = np.stack([np.interp(at, S, P[:, 0]), np.interp(at, S, P[:, 1])], 1)
                q = np.clip(np.searchsorted(S, at, side='right') - 1, 0, len(D) - 1)
                U = np.diff(P, axis=0)[q] / np.maximum(D[q], 1e-9)[:, None]
                for sg in (-1, 1):
                    rows.append(C + sg * s * np.stack([-U[:, 1], U[:, 0]], 1))
            Q = np.concatenate(rows)
            Q = Q[seg_dist(Q, self.A, self.B, 3.0) > 0.8 * s]
            grid.append(Q[self.area_of(Q) < 0])
        return lines, grid, pits, pools

    @staticmethod
    def _net(lo, hi, step, test):
        r = step * 0.866
        kz = np.arange(math.floor(lo[1] / r), math.ceil(hi[1] / r) + 1)
        kx = np.arange(math.floor(lo[0] / step) - 1, math.ceil(hi[0] / step) + 1)
        X, K = np.meshgrid(kx * step, kz)
        P = np.stack([(X + (K % 2) * step / 2).ravel(), (K * r).ravel()], 1)
        P += (np.stack([noise(P[:, 0] * 3.1, P[:, 1] * 3.1, 5), noise(P[:, 0] * 3.1, P[:, 1] * 3.1, 6)], 1) - 0.5) * 0.3 * step
        return P[test(P)]

    # ---- the mesh of one region

    def region(self, reg, ts, scale):
        from mathutils import Vector
        from mathutils.geometry import delaunay_2d_cdt
        R, G = self.R, self.R.G
        # an edge with one face of the region is its rim. (The needles of the base are turned over here and there: their
        # direction tells nothing.)
        count = defaultdict(int)
        for a, b, c in G.T[ts].tolist():
            for e in ((a, b), (b, c), (c, a)):
                count[min(e), max(e)] += 1
        directed = sorted(e for e, n in count.items() if n % 2)
        XZ = G.V[:, [0, 2]]
        on_rect = self._on_rect(XZ, 2e-3) if not hasattr(self, '_vr') else self._vr
        self._vr = on_rect
        side = lambda a, b: any(abs(XZ[a, q] - v) < 2e-3 and abs(XZ[b, q] - v) < 2e-3 for q, v in ((0, R.rect[0]), (1, R.rect[1]), (0, R.rect[2]), (1, R.rect[3])))
        open_ = {e for e in directed if on_rect[e[0]] and on_rect[e[1]] and side(*e) and not self._on_closed((XZ[[e[0]]] + XZ[[e[1]]]) / 2)[0]}
        shut = [e for e in directed if e not in open_]
        rim = XZ[[e[0] for e in shut]].reshape(-1, 2), XZ[[e[1] for e in shut]].reshape(-1, 2)
        org = np.array(R.rect[:2])
        P, E, taken, ids = [], [], defaultdict(list), {}

        def put(p, gap):
            """The number of the vertex at p: a new one, or the nearest one nearer than gap."""
            p = np.float64(np.float32(p))
            i, k = int(p[0] // 0.25), int(p[1] // 0.25)
            best, d = None, gap
            for a in (i - 1, i, i + 1):
                for b in (k - 1, k, k + 1):
                    for q in taken.get((a, b), ()):
                        e = math.hypot(P[q][0] - p[0], P[q][1] - p[1])
                        if e < d:
                            best, d = q, e
            if best is not None:
                return best
            P.append((float(p[0]), float(p[1])))
            taken[i, k].append(len(P) - 1)
            return len(P) - 1

        def vertex(v):
            if v not in ids:
                ids[v] = len(P)
                P.append((float(XZ[v, 0]), float(XZ[v, 1])))
                taken[int(XZ[v, 0] // 0.25), int(XZ[v, 1] // 0.25)].append(ids[v])
            return ids[v]
        for a, b in directed:
            vertex(a), vertex(b)
        lines = self.L
        # the border to the next tile: the points where lines cross it, and one each half metre beside a road
        cross = self._crossings()
        for a, b in directed:
            if (a, b) not in open_:
                E.append((ids[a], ids[b]))
                continue
            q = 0 if abs(XZ[a, 0] - XZ[b, 0]) < 4e-3 else 1                       # the coordinate that stays
            lo, hi = sorted((XZ[a, 1 - q], XZ[b, 1 - q]))
            v = min(((abs(XZ[a, q] - w), w, k) for w, k in ((R.rect[q], 0), (R.rect[2 + q], 1))))[1:]
            C = cross[q, v[1]]
            C = C[(C > lo + 0.006) & (C < hi - 0.006)]
            chain_ = [ids[a]]
            for c in (C if XZ[a, 1 - q] < XZ[b, 1 - q] else C[::-1]):
                p = (XZ[a, q], c) if q == 0 else (c, XZ[a, q])
                P.append((float(np.float32(p[0])), float(np.float32(p[1]))))
                taken[int(P[-1][0] // 0.25), int(P[-1][1] // 0.25)].append(len(P) - 1)
                chain_.append(len(P) - 1)
            chain_.append(ids[b])
            E += list(zip(chain_, chain_[1:]))
        nb = len(P)
        border = np.array([P[a] for a, _ in E]), np.array([P[b] for _, b in E])
        n_rim = len(E)

        def ok_points(Q, gap):
            t, _ = G.locate(Q[:, 0], Q[:, 1])
            ok = (t >= 0) & (R.comp[np.maximum(t, 0)] == reg)
            ok[ok] = seg_dist(Q[ok], *rim, reach=4.0) > gap
            return ok
        x0, z0, x1, z1 = R.rect
        lo, hi = np.minimum(*border).min(0) - 0.01, np.maximum(*border).max(0) + 0.01
        rings = []
        for hole, outer, inner in self.pits:
            if (outer > lo).all() and (outer < hi).all() and ok_points(outer, 0.3).all() and self._one_area(outer, 0.35):
                rings.append((hole, outer, inner))
        pools = [p for p in self.pools if (p > lo).all() and (p < hi).all() and ok_points(p, 0.3).all() and self._one_area(p, 0.25) and all(np.hypot(*(p.mean(0) - o.mean(0))) > 1.6 for _, o, _ in rings)]
        rim_p = np.array(P)

        def polyline(L, gap):
            L = np.asarray(L)
            if (L.max(0) < lo).any() or (L.min(0) > hi).any():
                return
            edge = self._on_open_eps(L)
            ok = ok_points(L, 0.03) & ~self._on_rect(L, 0.012) | edge
            prev = None
            mid = (L[1:] + L[:-1]) / 2
            em = ok_points(mid, 0.02) if len(mid) else mid
            for n, p in enumerate(L):
                if not ok[n]:
                    prev = None
                    continue
                if edge[n]:                                         # on the border of the tile only the points that both tiles have
                    q = int(np.hypot(*(rim_p - p).T).argmin())
                    if math.dist(P[q], p) > 0.03:
                        prev = None
                        continue
                else:
                    q = put(p, gap)
                if prev is not None and q != prev and em[n - 1] and not (q < nb and prev < nb):
                    E.append((prev, q))
                prev = q
        for hole, outer, inner in rings:
            for ring in (outer, inner):
                q = [put(p, 0.0) for p in ring]
                E.extend(zip(q, q[1:] + q[:1]))
            put(inner.mean(0), 0.0)
        shores = []
        for p in pools:
            q = [put(v, 0.0) for v in p]
            E.extend(zip(q, q[1:] + q[:1]))
            put(p.mean(0), 0.05)
            shores.append((p, q))
        solid = [o for _, o, _ in rings] + pools
        for L, gap in lines:
            polyline(L, gap)
        m_lines = np.array([(P[a], P[b]) for a, b in E]).reshape(-1, 2, 2)

        def clear(Q):
            m = np.ones(len(Q), bool)
            for r in solid:
                c, big = r.mean(0), np.hypot(*(r - r.mean(0)).T).max()
                n = np.nonzero(np.hypot(*(Q - c).T) < big + 0.1)[0]
                m[n] = False
            return m
        for L, gap in self.more:
            L = np.asarray(L)
            ok = clear(L) & (seg_dist(L, m_lines[:, 0], m_lines[:, 1], 1.0) > 0.03)
            for part in np.split(np.arange(len(L)), np.nonzero(~ok)[0]):
                part = part[ok[part]]
                if len(part) > 1:
                    polyline(L[part], gap)
        m_lines = np.array([(P[a], P[b]) for a, b in E]).reshape(-1, 2, 2)
        old = np.setdiff1d(np.unique(G.T[ts]), np.array(list(ids)))
        # the base keeps its shape beside the roads; on them it is smooth, a few of its points do
        out_ = self.area_of(XZ[old]) < 0 if len(old) else np.zeros(0, bool)
        for Q, gap in [(XZ[old][out_], 0.4)] + [(q, 0.30) for q in self.grid] + [(XZ[old][~out_], 1.1)]:
            if not len(Q):
                continue
            Q = Q[(Q > lo).all(1) & (Q < hi).all(1)]
            if not len(Q):
                continue
            Q = Q[ok_points(Q, 0.12) & clear(Q) & ~self._on_rect(Q, 0.12)]
            Q = Q[seg_dist(Q, m_lines[:, 0], m_lines[:, 1], 1.0) > 0.12] if len(Q) else Q
            for p in Q:
                put(p, gap)
        E = E[:n_rim] + self._free(np.array(P), E[:n_rim], sorted({(min(e), max(e)) for e in E[n_rim:]} - {(min(e), max(e)) for e in E[:n_rim]}))
        res = delaunay_2d_cdt([Vector((x - org[0], z - org[1])) for x, z in P], E, [], 0, 1e-6)
        rv, faces, orig = res[0], res[2], res[3]
        for o in orig:
            if len([q for q in o if q < nb]) > 1:
                e = ds.BadBorder(G, {v for v, q in ids.items() if q in o})
                e.why = f'merged {[P[q] for q in o]}'
                raise e
        X = np.array([P[min(o)] if o else tuple(np.float64(np.float32((v.x + org[0], v.y + org[1])))) for v, o in zip(rv, orig)])
        base = np.array([min(o) if o and min(o) < nb else -1 for o in orig])
        F = np.array([f for f in faces if len(f) == 3])[:, ::-1]
        num = {b: v for v, b in enumerate(base.tolist()) if b >= 0}
        want = {(min(num[a], num[b]), max(num[a], num[b])) for a, b in E[:n_rim]}
        of = defaultdict(list)
        for f, (a, b, c) in enumerate(F.tolist()):
            for e in ((a, b), (b, c), (c, a)):
                of[min(e), max(e)].append(f)
        lost = [e for e in want if e not in of]
        back = {q: v for v, q in ids.items()}
        if lost:
            bad = {back[int(base[v])] for e in lost for v in e if int(base[v]) in back}
            e = ds.BadBorder(G, bad or {back[min(back)]})
            e.why = f'lost {[(X[a].tolist(), X[b].tolist()) for a, b in lost[:6]]}'
            raise e
        # the parts between the rims: one is inside when the middle of its largest face lies on this region
        part = np.full(len(F), -1)
        beside = [[] for _ in range(len(F))]
        for e, fs in of.items():
            if len(fs) == 2 and e not in want:
                beside[fs[0]].append(fs[1])
                beside[fs[1]].append(fs[0])
        n = 0
        for f in range(len(F)):
            if part[f] < 0:
                part[f], stack = n, [f]
                while stack:
                    for q in beside[stack.pop()]:
                        if part[q] < 0:
                            part[q] = n
                            stack.append(q)
                n += 1
        D, H = X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]]
        size = np.abs(D[:, 0] * H[:, 1] - D[:, 1] * H[:, 0])
        order = np.lexsort((-size, part))
        first = order[np.concatenate([[True], np.diff(part[order]) > 0])]
        C = X[F[first]].mean(1)
        t, _ = G.locate(C[:, 0], C[:, 1])
        inside = (t >= 0) & (R.comp[np.maximum(t, 0)] == reg)
        F = F[inside[part]]
        used, F = np.unique(F, return_inverse=True)
        F = F.reshape(-1, 3)
        X, base = X[used], base[used]
        M = X[F].mean(1)
        vt, vb = G.locate(X[:, 0], X[:, 1])
        y0 = R.base_at(X, vt, vb, G.V[:, 1])
        # on the border of the tile: the vertices of the base as they are, between them on its edge (both tiles have that)
        on_rect = self._on_rect(X, 2e-3)
        for v in np.nonzero(on_rect | (vt < 0) | (base >= 0))[0].tolist():
            q = int(base[v])
            if q in back:
                y0[v] = G.V[back[q], 1]
            elif on_rect[v] or vt[v] < 0:
                y0[v] = self._edge_height(G, X[v])
        dist = seg_dist(X, *rim, reach=4.0)
        rel, area, low = self.relief(X, dist)
        for hole, outer, inner in rings:
            m = in_poly(inner.tolist(), X[:, 0], X[:, 1]) | (closest(X, inner, np.roll(inner, -1, 0), 1.0)[0] < 1e-3)
            rel[m] = np.minimum(rel[m], rel[m] - hole[3] * (0.85 + 0.3 * noise(X[m, 0] * 5, X[m, 1] * 5, seed=9)))
        y = y0 + rel
        fixed = np.array([int(b) in back and not self._on_open(X[[v]])[0] for v, b in enumerate(base)])
        for v in np.nonzero(fixed)[0]:
            y[v] = G.V[back[int(base[v])], 1]
        mat, own, kind = self._classes(M, rings)
        self._to_the_wall(X, F, mat, own, kind)
        piece = np.full(len(F), -1)
        for q, (ring, _, _) in enumerate(self.pieces):
            f = np.nonzero((M > ring.min(0)).all(1) & (M < ring.max(0)).all(1) & (mat == TAR))[0]
            piece[f[in_poly(ring.tolist(), M[f, 0], M[f, 1])]] = q
        for q, c in enumerate(self.crops()):
            f = np.nonzero(kind == 'crop')[0]
            piece[f[c.inside(M[f, 0], M[f, 1])]] = CROP + q
        dc = closest(X, self.CA, self.CB, 1.0)[0]
        for ring, _ in shores:
            sh = closest(X, ring, np.roll(ring, -1, 0), 1.0)[0] < 1e-3
            m = in_poly(ring.tolist(), X[:, 0], X[:, 1]) | sh
            if not sh.any() or np.ptp(y[sh]) > 0.09 or (dc[m] < 0.2).any():
                continue
            level = float(np.float32(y[sh].min() - 0.004))
            y[m] = level
            f = in_poly(ring.tolist(), M[:, 0], M[:, 1])
            mat[f], kind[f] = RD + 'puddle', 'pool'
        for hole, outer, inner in rings:
            if hole[5]:
                m = in_poly(inner.tolist(), X[:, 0], X[:, 1]) | (closest(X, inner, np.roll(inner, -1, 0), 1.0)[0] < 1e-3)
                y[m] = float(np.float32(min(y[m].min() + 0.45 * hole[3], (y0 + 0 * y)[m].min() - 0.008)))
                f = in_poly(inner.tolist(), M[:, 0], M[:, 1])
                mat[f], kind[f] = RD + 'puddle', 'pool'
        out_base = np.array([back.get(int(b), -1) for b in base])
        return dict(V=np.stack([X[:, 0], np.float64(np.float32(y)), X[:, 1]], 1), F=F, mat=mat, own=np.full(len(F), -1), area=own, kind=kind, piece=piece, y0=y0, base=out_base, dist=dist, holes=[], field=None, pave=True,
                    low=low, pools=len(shores), pits=len(rings), fixed=fixed, taken=float(R.size[ts].sum()))

    @staticmethod
    def _free(P, rim, E):
        """The edges of E that neither cross an edge of the rim nor touch a vertex of it on their way."""
        E = np.array(E, int).reshape(-1, 2)
        rim = np.array(rim)
        A, B, C, D = P[E[:, 0]], P[E[:, 1]], P[rim[:, 0]], P[rim[:, 1]]
        good = np.ones(len(E), bool)
        half = np.hypot(*(B - A).T) / 2
        near_ = np.nonzero(seg_dist((A + B) / 2, C, D, 2.5) < np.minimum(half + 0.01, 2.45))[0]
        side = lambda p, u, w: (u[..., 0] - p[..., 0]) * (w[..., 1] - p[..., 1]) - (u[..., 1] - p[..., 1]) * (w[..., 0] - p[..., 0])
        for q in near_.tolist():
            a, b = A[q], B[q]
            lo, hi = np.minimum(a, b) - 0.01, np.maximum(a, b) + 0.01
            m = np.nonzero((np.maximum(C, D) > lo).all(1) & (np.minimum(C, D) < hi).all(1))[0]
            if not len(m):
                continue
            own = np.isin(rim[m], E[q])
            c, d = C[m], D[m]
            x = ~own.any(1) & (side(a, b, c) * side(a, b, d) < 0) & (side(c, d, a) * side(c, d, b) < 0)
            v = np.concatenate([c[~own[:, 0]], d[~own[:, 1]]])
            if x.any() or len(v) and seg_dist(v, a[None], b[None]).min() < 1.5e-3:
                good[q] = False
                continue
            # an end of the line on an edge of the rim splits it
            if not own.all() and seg_dist(np.array([p for p, n in ((a, E[q, 0]), (b, E[q, 1])) if n not in rim[m]] or [(1e9, 1e9)]), c, d).min() < 1.5e-3:
                good[q] = False
        return [tuple(e) for e in E[good].tolist()]

    def _on_open_eps(self, L):
        return self._on_rect(L, 2e-3) & ~self._on_closed(L, 2e-3)

    def _edge_height(self, G, p):
        """The base height on the border of the tile: between the two border vertices beside the point."""
        X = G.V[:, [0, 2]]
        q = 0 if min(abs(p[0] - self.R.rect[0]), abs(p[0] - self.R.rect[2])) < 2e-3 else 1
        m = np.nonzero(np.abs(X[:, q] - p[q]) < 3e-3)[0]
        o = m[np.argsort(X[m, 1 - q])]
        return float(np.interp(p[1 - q], X[o, 1 - q], G.V[o, 1]))

    def _one_area(self, ring, gap):
        n = self.area_of(ring)
        return n[0] >= 0 and (n == n[0]).all() and seg_dist(ring, self.A, self.B, 1.0).min() > gap

    def _crossings(self):
        """{(axis, end): the other coordinate of the points on that border of the tile}, the same in both tiles."""
        if hasattr(self, '_cross'):
            return self._cross
        out = {}
        for q in (0, 1):
            for e in (0, 1):
                v = self.R.rect[2 * e + q]
                hits = []
                for L, _ in self.L + self.more:
                    L = np.asarray(L)
                    s = L[:, q] - v
                    on = np.nonzero(np.abs(s) < 2e-3)[0]
                    hits += L[on, 1 - q].tolist()
                    for k in np.nonzero(s[:-1] * s[1:] < 0)[0]:
                        if min(abs(s[k]), abs(s[k + 1])) >= 2e-3:
                            hits.append(L[k, 1 - q] + (L[k + 1, 1 - q] - L[k, 1 - q]) * s[k] / (s[k] - s[k + 1]))
                C = sorted({round(h, 3) for h in hits})
                lo = self.R.rect[1 - q]
                net = np.arange(lo, lo + self.R.rect[2 + 1 - q] - self.R.rect[1 - q], 0.5)
                p = np.stack([np.full(len(net), v), net] if q == 0 else [net, np.full(len(net), v)], 1)
                for c in net[(self.area_of(p) >= 0) | (seg_dist(p, self.A, self.B, 4.0) < MARGIN - 0.1)].tolist():
                    if not C or min(abs(c - h) for h in C) > 0.12:
                        C.append(c)
                keep = []
                for c in sorted(C):
                    if not keep or c - keep[-1] > 0.008:
                        keep.append(c)
                out[q, e] = np.array(keep)
        self._cross = out
        return out

    def prepare(self, scale):
        """The lines and the points for this scale (all regions of the tile use them); lines end on the border of the tile."""
        self._cross = None
        del self._cross
        lines = self.lines(scale)
        more, self.grid, self.pits, self.pools = self.inner(scale)
        self.L, self.more = lines, more
        cross = self._crossings()
        self.L = [(self._split(L, cross), g) for L, g in lines]
        self.more = [(self._split(L, cross), g) for L, g in more]

    def _split(self, L, cross):
        """The line with a vertex wherever it crosses the border of the tile, exactly on the point of that border."""
        L = np.asarray(L, np.float64)
        for q in (0, 1):
            for e in (0, 1):
                v, C = self.R.rect[2 * e + q], cross[q, e]
                s = L[:, q] - v
                if not len(C) or (s > 2e-3).all() or (s < -2e-3).all():
                    continue
                out = []
                for k in range(len(L)):
                    p = L[k].copy()
                    if abs(s[k]) < 2e-3:
                        p[q] = v
                        n = C[np.abs(C - p[1 - q]).argmin()]
                        if abs(n - p[1 - q]) < 0.02:
                            p[1 - q] = n
                    out.append(p)
                    if k + 1 < len(L) and s[k] * s[k + 1] < 0 and min(abs(s[k]), abs(s[k + 1])) >= 2e-3:
                        c = L[k, 1 - q] + (L[k + 1, 1 - q] - L[k, 1 - q]) * s[k] / (s[k] - s[k + 1])
                        n = C[np.abs(C - c).argmin()]
                        out.append(np.array([v, n]) if q == 0 else np.array([n, v]))
                L = np.array(out)
        return L

    def _to_the_wall(self, X, F, mat, own, kind):
        """Paving that ends a hand from a wall goes on to the wall: no teeth of grass between them."""
        free = np.nonzero((own < 0) & (mat == GRASS))[0]
        hard = np.nonzero(np.isin(mat, [MAT[q] for q in HARD]) & (kind != 'rim'))[0]
        if not len(free) or not len(hard):
            return
        by = np.full(len(X), -1)
        by[F[hard].ravel()] = np.repeat(hard, 3)
        free = free[(by[F[free]] >= 0).any(1)]
        v = np.unique(F[free])
        near_ = np.zeros(len(X), bool)
        for H, (A, B) in self.R.keep.houses if len(v) else ():
            m = v[(X[v] > H.min(0) - 0.5).all(1) & (X[v] < H.max(0) + 0.5).all(1)]
            if len(m):
                near_[m[seg_dist(X[m], A, B, 1.0) < 0.42]] = True
        free = free[near_[F[free]].all(1)]
        free = free[[not any((c > H.min(0)).all() and (c < H.max(0)).all() and in_poly(H.tolist(), c[:1], c[1:])[0] and seg_dist(c[None], A, B, 1.0)[0] > 0.3 for H, (A, B) in self.R.keep.houses) for c in X[F[free]].mean(1)]]
        like = by[F[free]].max(1)
        mat[free], own[free], kind[free] = mat[like], own[like], kind[like]

    # ---- materials

    def _classes(self, M, rings):
        """(material, area or -1, kind) of each face from its middle. kind: road, curb, face, pit, rim, joint, crest, verge."""
        n = self.area_of(M)
        # a border that wanders: beyond the drifted line lies the neighbour
        w = self.wander_rows
        d, k, t = closest(M, self.A[w], self.B[w], 0.8)
        near_ = np.nonzero(k >= 0)[0]
        if len(near_):
            g = w[k[near_]]
            a, b = self.A[g], self.B[g]
            C = a + (b - a) * t[near_][:, None]
            U = (b - a) / np.maximum(np.hypot(*(b - a).T), 1e-9)[:, None]
            s = (M[near_, 1] - C[:, 1]) * U[:, 0] - (M[near_, 0] - C[:, 0]) * U[:, 1]           # + on the left normal
            left = s > self._drift(g, C)
            mine = self.of[g]
            other = self.beside[g]
            # is the area `mine` on the left of its border segment?
            on_left = self._left(g)
            new = np.where(left == on_left, mine, other)
            ok = np.isin(n[near_], (-1,)) & ((mine >= 0)) | (n[near_] == mine) | (n[near_] == other)
            n[near_[ok]] = new[ok]
        mat = np.full(len(M), GRASS, object)
        kind = np.full(len(M), 'verge', object)
        for q in np.unique(n[n >= 0]):
            a = self.areas[q]
            f = np.nonzero(n == q)[0]
            m = MAT[a.surface]
            mat[f], kind[f] = m, 'verge' if a.surface == 'grass' else 'road'
            for w_ in a.ways:
                o, s = w_.project(M[f, 0], M[f, 1])
                in_ = np.abs(o) < w_.half
                if any(g_['grass'] for g_ in w_.segs):
                    c = o - self.R.sway(w_, s)
                    m_ = in_ & (np.abs(c) < self.R.crest(w_, s, np.sign(c)))
                    mat[f[m_]], kind[f[m_]] = GRASS, 'crest'
                if a.surface == 'concrete_slab':
                    js = np.abs((s + ds.SLAB / 2) % ds.SLAB - ds.SLAB / 2)
                    m_ = in_ & ((js < 0.02) | (np.abs(o) < 0.02))
                    mat[f[m_]], kind[f[m_]] = RD + 'mud', 'joint'
        if hasattr(self, 'old'):                                    # a road of the site that stays: a cut triangle at its end keeps its surface
            f = np.nonzero((n >= 0) & self.old[np.maximum(n, 0)])[0]
            t = self.R.G.locate(M[f, 0], M[f, 1])[0]
            base = np.array([self.R.G.mat[q] if q >= 0 else GRASS for q in t.tolist()], object)
            mat[f] = [TAR if 'asphalt' in m else MAT['dirt'] if 'dirt' in m or 'gravel' in m else GRASS for m in base]
            kind[f] = np.where(mat[f] == GRASS, 'verge', 'road')
            n[f] = -1
        for q, b in enumerate(self.R.beds.beds if self.R.beds else ()):
            f = np.nonzero((n < 0) & (M > b.lo).all(1) & (M < b.hi).all(1))[0]
            f = f[b.raw(M[f, 0], M[f, 1]) > 0] if len(f) else f
            mat[f], kind[f] = b.mat, 'bed'
        for c in self.crops():                                      # the plough did not stop at the triangles of the base: a saw edge along each track
            f = np.nonzero((n < 0) & (kind == 'verge'))[0]
            f = f[c.inside(M[f, 0], M[f, 1])] if len(f) else f
            f = f[~self._at_road(M[f])] if len(f) else f
            mat[f], kind[f] = c.crop, 'crop'
        low = (n >= 0) & np.array([a.low for a in self.areas])[np.maximum(n, 0)]
        d, k, _ = closest(M, self.CA, self.CB, 0.5)
        zone = ~low & (d < CURB) & (k >= 0)
        # only on the raised side: at the end of a curb the ground goes on round it
        mat[zone], kind[zone] = CURB_MAT, 'curb'
        kind[zone & (d < FACE)] = 'face'
        for hole, outer, inner in rings:
            f = in_poly(outer.tolist(), M[:, 0], M[:, 1])
            mat[f], kind[f] = TAR, 'rim'
            f = in_poly(inner.tolist(), M[:, 0], M[:, 1])
            mat[f], kind[f] = RD + 'gravel', 'pit'
        return mat, n, kind

    def _left(self, g):
        D = self.B[g] - self.A[g]
        L = np.maximum(np.hypot(*D.T), 1e-9)[:, None]
        P = (self.A[g] + self.B[g]) / 2 + 0.03 * np.stack([-D[:, 1], D[:, 0]], 1) / L
        return self.area_of(P) == self.of[g]

    # ---- colours

    def worn(self, a, X):
        """The wear of the asphalt at the points X, 0..1, for the shader: up to 0.5 with cracks only, above it with repairs too.
        It comes from the segments of the photos; round a hole the asphalt is broken."""
        level = lambda surface, wear, pot: min(0.96, 0.52 + 0.13 * wear + 0.02 * pot) if surface == 'asphalt_patched' else 0.10 + 0.12 * wear
        out, best = np.full(len(X), level(a.surface, min(3, a.wear), 0)), np.full(len(X), 1e9)
        for w in a.ways:
            o, s = w.project(X[:, 0], X[:, 1])
            lv = np.array([level(a.surface, min(3, g['wear']), min(3, g['potholes'])) for g in w.segs])
            m = np.abs(o) < best
            out[m], best[m] = np.interp(s[m], [(g['s0'] + g['s1']) / 2 for g in w.segs], lv), np.abs(o)[m]
            for h in w.holes:
                x, z = w.at(h[0], h[1])[:2]
                d = np.hypot(X[:, 0] - x, X[:, 1] - z) - h[2]
                out = np.maximum(out, 0.98 * (d < 0.9) * smooth(1.2 - d / 1.1))
        return out

    def tint(self, a, X):
        """The linear colour of the area `a` at its points."""
        x, z = X[:, 0], X[:, 1]
        surface = a.surface
        c = np.array(TONE.get(surface, TONE['dirt']))                 # the bare rim of a lawn
        if surface == 'asphalt':
            c = c * (1.0 + 0.16 * min(a.wear, 3))
        if a.kind == 'sidewalk' and surface.startswith('asphalt'):
            c = c * 1.12
        if a.colour:
            c = np.array(ds.lin(a.colour) if isinstance(a.colour, str) else [(v / 255) ** 2.2 for v in a.colour])
        big, mid_, small = noise(x * 0.13, z * 0.13, 21), noise(x * 0.55, z * 0.55, 22), noise(x * 2.1, z * 2.1, 23)
        v = 0.60 + 0.52 * big + 0.18 * mid_ + 0.10 * small
        v = v * (0.94 + 0.12 * h01(a.seed, 'tone'))
        # the wheels polish two tracks in each lane, dust and oil stay between them
        if a.low and not a.loose and len(a.ways) == 1:
            for w in a.ways:
                o, _ = w.project(x, z)
                lane = np.where(np.abs(o) < 0.01, 1, np.sign(o)) * w.half / 2 if w.half > 2.6 else 0.0 * o
                q = np.abs(o - lane)
                on = smooth((w.half - np.abs(o)) / 0.4)
                v = v * (1 - on * (0.15 * np.exp(-((q - 0.78) / 0.30) ** 2) + 0.07 * np.exp(-(q / 0.22) ** 2)))
        elif a.low and not a.loose:
            # in a junction the wheels keep their distance to the curbs and the islands
            q = seg_dist(X, self.CA, self.CB, 8.0)
            for at_, k in ((1.15, 0.9), (2.75, 1.0), (4.6, 0.7), (6.2, 0.6)):
                v = v * (1 - 0.21 * k * np.exp(-((q - at_) / 0.34) ** 2))
        warm = 0.05 * (mid_ - 0.5)
        out = c * v[:, None] * np.stack([1 + warm, np.ones(len(v)), 1 - warm], 1)
        A, B = a.segs()
        n = np.nonzero(self.of == self.areas.index(a))[0]
        closed = self._on_rect((self.A[n] + self.B[n]) / 2)
        same = (self.beside[n] >= 0) & np.array([self.areas[max(q, 0)].low for q in self.beside[n]]) & a.low
        e = n[~closed & ~same & ~(np.isin(n, self.sh) & a.loose)]       # beside a shoulder the gravel goes on
        d = seg_dist(X, self.A[e], self.B[e], 1.6)
        rag = 0.5 + 0.9 * (noise(x * 1.1, z * 1.1, 31) - 0.3)
        if a.low and not a.loose:
            dc = seg_dist(X, self.CA, self.CB, 1.6)
            k = np.clip((1 - smooth(d / 1.1)) * rag, 0, 0.85)[:, None]
            out = out * (1 - k) + DUST * k
            k = np.clip((1 - smooth(dc / 0.32)) * (0.35 + rag * 0.6), 0, 0.9)[:, None]
            out = out * (1 - k) + SILT * k
        elif not a.loose:
            k = np.clip((1 - smooth(d / 0.45)) * rag * (1.0 if surface == 'sett' else 0.6), 0, 0.7)[:, None]
            out = out * (1 - k) + MOSS * k
        else:
            for w in a.ways[:4]:
                if w.cls == 'path':
                    continue
                o, s = w.project(x, z)
                low_ = np.clip(-self.R.relief(w, s, o) / 0.06, -0.5, 1) * smooth((w.half - np.abs(o)) / 0.3)
                out = out * (1 - 0.30 * np.maximum(low_, 0) + 0.12 * np.maximum(-low_, 0))[:, None]
            if a.kind in ('sidewalk', 'path') and a.surface != 'gravel':
                # trodden earth: grass comes through where nobody walks
                k = np.clip(1.6 * (0.5 * mid_ + 0.3 * small + 0.2 * noise(x * 5.3, z * 5.3, 24) - 0.42) * (0.45 + smooth(1 - d / 0.9)), 0, 0.75)[:, None]
                out = out * (1 - k) + np.array((0.110, 0.108, 0.052)) * k
            k = np.clip((1 - smooth(d / 0.45)) * rag, 0, 0.8)[:, None] * (0.8 if a.kind != 'path' else 0.5)
            out = out * (1 - k) + np.array(ds.EDGE) * k
        return out

    def emit(self, regions, add):
        """The meshes: one for each material. The normals are smooth within the surface, sharp at the curbs and the pits."""
        R, G = self.R, self.R.G
        i, j = R.tile
        out = defaultdict(lambda: dict(V=[], F=[], uv=[], col=[], N=[], n=0))
        group = {'curb': 1, 'face': 2, 'pit': 3, 'rim': 3, 'pool': 4}
        rest = np.zeros(len(G.V), bool)                              # the vertices that the ground of the base still uses
        rest[G.T[~R.cut]] = True
        shores = [np.concatenate(q) for q in zip(*((p, np.roll(p, -1, 0)) for p in self.pools))]
        stays = np.zeros(len(G.V), bool)                             # those of old asphalt that stays (the site, a level crossing): the new one gets its tone there
        stays[G.T[~R.cut & np.array(['asphalt' in m for m in G.mat], bool)]] = True
        for r in regions:
            V, F, mat, kind, area = r['V'], r['F'], r['mat'], r['kind'], r['area']
            fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
            grp = np.array([group.get(k, 0) for k in kind])
            N = np.zeros((5, len(V), 3))
            for q in range(3):
                np.add.at(N, (grp, F[:, q]), fn)
            N /= np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-12)
            has = r['fixed'] & (r['base'] >= 0)
            old = G.N[np.maximum(r['base'], 0)]
            N[0] = np.where((has & (old[:, 1] > 0.8))[:, None], old, N[0])
            N[4] = (0, 1, 0)
            X = V[:, [0, 2]]
            hard = np.unique(F[mat != GRASS])
            seam = np.nonzero(has & stays[np.maximum(r['base'], 0)])[0]
            edge = np.minimum(1.0, 1.5 * seg_dist(X, self.A, self.B, 1.5))
            t, b = G.locate(X[:, 0], X[:, 1])
            was = np.where(t >= 0, (G.C[G.T[np.maximum(t, 0)]] * b).sum(1), 1.0)
            if hasattr(self, 'old') and self.old.any():              # beside a road of the site that stays the grass stays too
                own = self.old[self.of]
                edge = np.where((t >= 0) & (seg_dist(X, self.A[own], self.B[own], 3.0) < seg_dist(X, self.A[~own], self.B[~own], 3.0)), was, edge)
            edge = np.where(has & rest[np.maximum(r['base'], 0)], was, edge)
            # a shoulder is no surface of its own: the grass thins out towards the road (red), and what is under it is sand
            # (green above red; autumn.js draws it for each pixel, grass.js sets the blades by the red)
            bare, wide, soil = self.shoulder(X)
            sand = np.clip(1.9 - bare / np.maximum(wide + 0.35, 0.05), 0, 1) * (wide > 0) * soil
            thin = np.clip((bare / np.maximum(wide, 0.05)) ** 1.25 * 0.72, 0, 1) + np.clip((bare - wide) / 0.5, 0, 1) * 0.3
            crops = self.crops()
            for c in crops:                                              # and the grass ends at a crop as it does in a field
                v = np.nonzero(~(has & rest[np.maximum(r['base'], 0)]))[0]
                edge[v] = np.minimum(edge[v], 1.5 * c.to_edge(X[v], 1.0) + 0.02)
            fixed_ = has & rest[np.maximum(r['base'], 0)]
            edge = np.where((wide > 0) & ~fixed_, np.minimum(np.maximum(edge * (wide < 0.15), thin), 1.0), edge)
            on = self.area_of(X)
            mown = (closest(X, self.CA, self.CB, 6.0)[0] < 4.5) & ~has | np.isin(on, self.isles)
            key = np.array([f'{m}|{g}|{a if a >= 0 and m != GRASS else -1}|{p}' for m, g, a, p in zip(mat.tolist(), grp.tolist(), area.tolist(), r['piece'].tolist())], object)
            for k in np.unique(key):
                sel = np.nonzero(key == k)[0]
                name, g, a, piece = k.split('|')
                g, a, piece = int(g), int(a), int(piece)
                used, back = np.unique(F[sel], return_inverse=True)
                back = back.reshape(-1, 3)
                q = out[name]
                Y = V[used]
                if name == GRASS:
                    crest = kind[sel[0]] == 'crest'
                    c = np.repeat(edge[used][:, None], 3, 1)
                    c[:, 1] += (1 - c[:, 0]) * sand[used] * ~fixed_[used]
                    c[:, 2] *= ~mown[used]                       # grass.js: a lawn that is cut, not a meadow
                    if (kind[sel] == 'crest').any():
                        rim_ = np.intersect1d(used, hard)
                        on_ = np.isin(used, np.unique(F[sel[kind[sel] == 'crest']]))      # the grass between two tracks
                        if len(rim_):
                            c[on_] = np.minimum(1.0, 2.4 * R._to(V, used[on_], rim_))[:, None]
                elif name == CURB_MAT:
                    v = 0.84 + 0.20 * noise(Y[:, 0] * 0.9, Y[:, 2] * 0.9, 41) + 0.10 * noise(Y[:, 0] * 5, Y[:, 2] * 5, 42)
                    c = np.array(TONE['curb']) * v[:, None]
                    if g == 2:                                       # dirt at the foot of the face
                        dc = closest(Y[:, [0, 2]], self.CA, self.CB, 1.0)[0]
                        c = np.where((dc < FACE / 2)[:, None], 0.45 * c + 0.4 * SILT, c)
                    c = c / mean_of(name)
                elif piece >= CROP:
                    c = np.minimum(1.0, crops[piece - CROP].colour(Y[:, [0, 2]]))
                else:
                    if a >= 0:
                        c = self.tint(self.areas[a], Y[:, [0, 2]]) * (self.pieces[piece][1] if piece >= 0 else 1.0)
                    else:                                            # a path or a drive of a yard
                        v = 0.86 + 0.18 * noise(Y[:, 0] * 0.35, Y[:, 2] * 0.35, 21) + 0.12 * noise(Y[:, 0] * 2.3, Y[:, 2] * 2.3, 22)
                        c = np.array({**ds.TONE, **ds.LOOSE, TAR.replace(RD, ''): TONE['asphalt_patched']}.get(name.replace(RD, ''), mean_of(name))) * v[:, None]
                    if g == 3:
                        c = np.array((0.400, 0.300, 0.205)) * (0.45 + 0.5 * noise(Y[:, 0] * 3.1, Y[:, 2] * 3.1, 211))[:, None] if name == RD + 'gravel' else c * 0.42      # earth and broken stone
                    if a >= 0 and self.areas[a].loose and len(shores):    # wet earth round a puddle
                        c = c * (1 - 0.5 * (1 - smooth(closest(Y[:, [0, 2]], *shores, 0.5)[0] / 0.45)))[:, None]
                    if name == RD + 'puddle':
                        c = np.tile(ds.TONE['puddle'], (len(Y), 1))
                    if name == RD + 'mud':
                        c = c * 0.45
                    c = c / mean_of(name)
                    if name == TAR:                                  # blue below red = the wear (autumn.js draws it)
                        fresh = piece >= 0 and self.pieces[piece][1] < 1
                        c[:, 2] = c[:, 0] * (1 - (self.worn(self.areas[a], Y[:, [0, 2]]) * (0.35 if fresh else 1.0) if a >= 0 and self.areas[a].low else 0.12))
                    if a >= 0 and self.areas[a].surface in HARD and name != RD + 'gravel' and g != 4:
                        # dust: green above red = how much, blue above red = its part of gravel (autumn.js draws it for each pixel)
                        much, sort = self.dust(Y[:, [0, 2]])
                        on_ = np.nonzero(much > 0.004)[0]
                        r = np.minimum(c[on_, 0], 0.85)
                        c[on_, 2] *= r / np.maximum(c[on_, 0], 1e-6)
                        c[on_] = np.stack([r, r + (1 - r) * much[on_], np.where(sort[on_] > 0, r + (1 - r) * much[on_] * sort[on_], np.minimum(c[on_, 2], r))], 1)
                    if name == TAR and len(seam):
                        c = c * (OLD_ASPHALT + (1 - OLD_ASPHALT) * smooth(R._to(V, used, seam) / 2.5)[:, None])
                q['F'].append(back + q['n'])
                q['n'] += len(used)
                q['V'].append(Y)
                q['N'].append(N[g][used])
                q['uv'].append(crops[piece - CROP].uv(name, V, F[sel]) if piece >= CROP else R.beds.uv(name, V, F[sel]) if (kind[sel] == 'bed').all() else self._uv(name, V, F[sel], a, g))
                q['col'].append(np.clip(c, 0, 1)[back])
        total = 0
        for name, q in sorted(out.items()):
            F = np.concatenate(q['F'])
            total += len(F)
            add(f"solid__rd_{i}_{j}_pv_{name.replace('k16_dt_rd_', '').replace('k16_', '')}", name, np.concatenate(q['V']).tolist(), F.tolist(),
                np.concatenate(q['uv']).reshape(-1, 2).tolist(), np.concatenate(q['col']).reshape(-1, 3).tolist(), normals=np.concatenate(q['N']).tolist())
        return total

    def _uv(self, name, V, f, a, group):
        t = ds.TILE_M[name if name in ds.TILE_M else name.replace(RD, '')]
        x, z = V[f, 0], V[f, 2]
        if name == CURB_MAT:                                       # along the stone, and round it from the foot to the back
            d, k, s = closest(np.stack([x.ravel(), z.ravel()], 1), self.CA, self.CB, 1.0)
            c, kk, _ = closest(np.stack([x.mean(1), z.mean(1)], 1), self.CA, self.CB, 1.0)
            u = np.where(k >= 0, self.CS[k] + s * self.CL[k], 0.0).reshape(-1, 3)
            v = np.where(d < FACE / 2, 0.0, 0.12 + d).reshape(-1, 3)
            jump = np.ptp(u, axis=1) > 3.0                          # the two ends of a ring
            u[jump] = np.where(u[jump] < u[jump].max(1, keepdims=True) - 3, u[jump].max(1, keepdims=True), u[jump])
            return np.stack([u / t, v / t], 2)
        if name in (RD + 'sett', RD + 'concrete_slab', RD + 'paver') and a >= 0:
            w = min(self.areas[a].ways or [None], key=lambda w: abs(float(w.project(x.mean(), z.mean())[0])) if w else 0)
            if w is None:
                w = self._long_way(self.areas[a])
            if w is not None:
                q = np.clip(np.searchsorted(w.S, w.project(x.mean(1), z.mean(1))[1], side='right') - 1, 0, len(w.ln) - 1)
                U, P, S = w.U[q][:, None], w.P[q][:, None], w.S[q][:, None]
                dx, dz = x - P[..., 0], z - P[..., 1]
                return np.stack([(S + dx * U[..., 0] + dz * U[..., 1]) / t, (dz * U[..., 0] - dx * U[..., 1]) / t], 2)
        return np.stack([x / t, -z / t], 2)

    def _long_way(self, a):
        """The direction of a paved area without an axis: its curb, else its longest border."""
        if hasattr(a, 'lay'):
            return a.lay
        A, B = a.segs()
        near_ = [P for P, _ in self.curbs if len(P) > 1 and a.kind != 'island' and seg_dist(P, A, B, 1.0).min() < 0.02]
        a.lay = None
        if near_:
            P = max(near_, key=len)
            a.lay = ds.Way(dict(id=a.id, cls='path', surface='asphalt', curb=False, lit=False, width=2.0, sidewalk=None, pts=P.tolist()))
        return a.lay

    # ---- what is painted and what lies on the surface (k16_dt_decal: one plane over the ground, no two overlap)

    def decals(self, F, budget):
        D = ds.Decals(F, budget)
        R = self.R
        x0, z0, x1, z1 = R.rect
        tar = lambda m: m == TAR
        hard = lambda m: tar(m) or m in (RD + 'paver', RD + 'sett', RD + 'concrete_slab')
        def surface(points):
            """The surface that a mark may lie on: that of the carriageway there, not the refuge that it runs over."""
            n = self.area_of(np.asarray(points, np.float64).reshape(-1, 2))
            mats = {MAT[self.areas[q].surface] for q in n if q >= 0 and self.areas[q].low} or {TAR}
            stone = {MAT[a.surface] for a in self.areas if not a.low}
            mats = (mats - stone) or {TAR}
            return lambda m: m in mats
        way = lambda pts, wd=1.0: ds.Way(dict(id='mark', cls='path', surface='asphalt', curb=False, lit=False, width=wd, sidewalk=None, pts=pts))
        here = lambda p: x0 - 3 < p[0] < x1 + 3 and z0 - 3 < p[1] < z1 + 3
        for t in self.things:
            if t['kind'] in ('manhole', 'drain'):
                x, z = t['x'], t['z']
                a = math.radians(t.get('yaw') or 0)
                ux, uz = math.sin(a), math.cos(a)
                if t['kind'] == 'drain' and len(self.CA):                      # it lies along its curb
                    d, k, s = closest(np.array([[x, z]]), self.CA, self.CB, 3.0)
                    if k[0] >= 0:
                        u = (self.CB[k[0]] - self.CA[k[0]]) / self.CL[k[0]]
                        p = self.CA[k[0]] + u * s[0] * self.CL[k[0]] - 0.27 * np.array([-u[1], u[0]])
                        x, z, ux, uz = p[0], p[1], u[0], u[1]
                self._cell(D, x, z, ux, uz, 0.84 if t['kind'] == 'manhole' else 0.42, 0.84 if t['kind'] == 'manhole' else 0.42, 'manhole' if t['kind'] == 'manhole' else 'grate', hard, (0.82, 0.82, 0.82))
        for q, m in enumerate(self.marks):
            wear, paint = int(m.get('wear') or 0), 1.0 - 0.06 * int(m.get('wear') or 0)
            white = (paint, paint, paint * 0.95)
            on_ = surface([p for p in m.get('ring') or m.get('pts') or []])
            bar = lambda a, b, wd: self._bar(D, a, b, wd, white, on_)
            kind = m['kind']
            if kind == 'zebra' and len(m.get('ring') or []) >= 4:
                a, b, c, d = (np.asarray(p, np.float64) for p in m['ring'][:4])
                n = max(2, int(round(math.dist(a, d) / 1.0)))
                for k in range(n):
                    t = (k + 0.5) / n
                    if wear < 3 or h01(q, k, 'gone') > 0.25:
                        bar(a + (d - a) * t, b + (c - b) * t, 0.5)
                continue
            pts = m.get('pts') or []
            if len(pts) < 2:
                continue
            w = way(pts)
            wd = float(m.get('w') or 0.12)
            dash, gap = {'centre_dash': (2.0, 4.0), 'lane': (1.5, 4.5), 'give_way': (0.5, 0.25)}.get(kind, (w.L, 0.0))
            dash, gap = m.get('dash') or dash, m.get('gap') or gap
            if kind in ('stop_line', 'give_way'):
                wd = max(wd, 0.3)
            if kind == 'arrow':
                a, b = np.asarray(pts[0], np.float64), np.asarray(pts[-1], np.float64)
                u = (b - a) / max(math.dist(a, b), 1e-6)
                v = np.array([-u[1], u[0]])
                bar(a, b - u * 1.0, 0.15)
                for sg in (-1, 1):
                    bar(b - u * 0.05 + v * sg * 0.02, b - u * 0.95 + v * sg * 0.38, 0.16)
                continue
            s, k = (gap / 2 if gap else 0.0), 0
            while s < w.L - 0.05:
                e = min(w.L, s + dash)
                cuts = np.arange(s, e, 2.0).tolist() + [e]
                for a, b in zip(cuts, cuts[1:]):
                    if b - a > 0.06 and here(w.at(a)) and not (wear >= 2 and h01(q, k, a) < 0.10 * (wear - 1)):
                        D.strip(w, a, b, -wd / 2, wd / 2, 'line', on_, white, 6.0)
                s, k = e + gap, k + 1
                if not gap:
                    break
        # leaves in the gutters
        soft = lambda m: m == GRASS
        for P, H in self.curbs:
            w = way(P.tolist())
            for s in np.arange(1.0, w.L - 1, 2.6):
                r = h01(round(P[0][0]), round(P[0][1]), int(s))
                if r < 0.30 and here(w.at(s)):
                    size = 0.30 + 0.25 * h01(r)
                    x, z, ux, uz = w.at(s, -0.04 - size / 2)
                    self._cell(D, x, z, ux, uz, size * (2 + 2 * h01(r, 1)), size, 'leaves', hard, (0.8, 0.8, 0.8))
        # the age of the asphalt: cracks, oil
        for a in self.areas:
            if not a.own or not a.surface.startswith('asphalt') or not a.low or not a.ways:
                continue
            size = abs(ds.area2(list(map(tuple, a.rings[0])))) / 2
            w = a.ways[0]
            count = lambda per, name: int(size / per + h01(a.id, name))
            r = lambda *q: h01(a.id, *q)
            jobs = []
            worn = min(3, a.wear + (a.surface == 'asphalt_patched'))
            if worn >= 1:
                jobs += [('crack', q) for q in range(count({1: 260, 2: 200, 3: 160}[worn], 'crack'))]      # the nets and the patches: autumn.js, from `worn`
            if a.kind == 'parking':                                      # on a road they look like holes
                jobs += [('oil', q) for q in range(count(200, 'oil'))]
            for name, q in jobs:
                for turn in range(5):
                    p = a.lo + (a.hi - a.lo) * (r(name, q, turn, 'x'), r(name, q, turn, 'z'))
                    if self.area_of(p[None])[0] < 0 or self.areas[self.area_of(p[None])[0]] is not a:
                        continue
                    o, s = (float(v[0]) for v in w.project(p[:1], p[1:]))
                    _, _, ux, uz = w.at(s)
                    if name == 'oil':
                        done = self._cell(D, *p, ux, uz, 0.9, 0.8, 'oil', tar, (1, 1, 1))
                    else:
                        L, wd = 3 + 6 * r(q, 'l'), 0.62
                        across = r(q, 'd') < 0.45
                        u = np.array([-uz, ux] if across else [ux, uz]) + 0.25 * (np.array([r(q, 'a'), r(q, 'b')]) - 0.5)
                        u /= np.hypot(*u)
                        v = np.array([-u[1], u[0]]) * wd / 2
                        v0, v1, _, rep = ds.ROWS['crack']
                        b0, b1, t0 = p - u * L / 2, p + u * L / 2, r(q, 't')
                        done = D.put([tuple(b0 - v), tuple(b1 - v), tuple(b1 + v), tuple(b0 + v)], [(t0, v0 / 1024), (t0 + L / rep, v0 / 1024), (t0 + L / rep, v1 / 1024), (t0, v1 / 1024)], tar)
                    if done:
                        break
        return D

    @staticmethod
    def _cell(D, x, z, ux, uz, w, h, name, on, tint):
        u0, v0, u1, v1 = ds.cell_uv(name)
        p = [(x + ux * a * w / 2 - uz * b * h / 2, z + uz * a * w / 2 + ux * b * h / 2) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        return D.put(p, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], on, tint, name not in ('leaves', 'web', 'star'))

    @staticmethod
    def _bar(D, a, b, wd, tint, on):
        """A painted bar from a to b."""
        a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
        L = math.dist(a, b)
        if L < 0.05:
            return False
        u = (b - a) / L
        v = np.array([-u[1], u[0]]) * wd / 2
        v0, v1, _, rep = ds.ROWS['line']
        t = h01(round(a[0], 2), round(a[1], 2))
        return D.put([tuple(a - v), tuple(b - v), tuple(b + v), tuple(a + v)], [(t, v0 / 1024), (t + L / rep, v0 / 1024), (t + L / rep, v1 / 1024), (t, v1 / 1024)], on, tint)

    def stones(self, regions):
        """Loose stones on gravel and dirt."""
        rows = []
        for r in regions:
            ok = np.nonzero(np.isin(r['mat'], (RD + 'gravel', RD + 'dirt', 'pit')) & (r['kind'] == 'road'))[0]
            M = r['V'][r['F'][ok]].mean(1)
            roll = ds._hash2(np.round(M[:, 0] * 50), np.round(M[:, 2] * 50), 77)
            for k in np.nonzero(roll < 0.022)[0].tolist():
                x, y, z = M[k]
                q = h01(round(x, 2), round(z, 2))
                rows.append((q, [round(x, 3), round(y - 0.008, 3), round(z, 3), round(q * 6.28, 3), round(0.6 + 0.8 * h01(q), 2)]))
        rows = sorted(rows, key=lambda r: r[0])[:400]
        # and on the shoulders
        for q, n in enumerate(self.sh.tolist()):
            a, b = self.A[n], self.B[n]
            for c in range(int(math.dist(a, b) * 0.5 + h01(n, round(a[0], 1), 'stones'))):
                t, o = h01(n, c, round(a[0], 1), 't'), h01(n, c, round(a[1], 1), 'o')
                p = a + (b - a) * t
                w = float(self.strip(np.array([q]), np.array([t]), p[None])[0])
                m = np.array([-(b - a)[1], (b - a)[0]]) / max(math.dist(a, b), 1e-9) * (0.06 + o * w)
                if w > 0.35:
                    for z_ in (p + m, p - m):
                        if self.area_of(z_[None])[0] < 0:
                            y = float(self.R.final.height([z_[0]], [z_[1]])[0]) if hasattr(self.R, 'final') else float('nan')
                            if y == y:
                                rows.append((o, [round(float(z_[0]), 3), round(y - 0.008, 3), round(float(z_[1]), 3), round(o * 6.28, 3), round(0.5 + 0.8 * t, 2)]))
                            break
        return [r for _, r in rows[:900]]

    # ---- the checks

    def check(self, meshes, extras, regions, F):
        """The errors of the measured roads of a tile ([] = good)."""
        R, G, err = self.R, self.R.G, []
        ids, faces = {}, []
        for name, mat, V, T, *_ in meshes:
            if name.startswith('solid__rd_') and '_pv_' in name:
                n = [ids.setdefault(tuple(v), len(ids)) for v in np.asarray(V, np.float32).tolist()]
                faces += [[n[q] for q in f] for f in T]
        P, T = np.array(list(ids), np.float64).reshape(-1, 3), np.array(faces, int).reshape(-1, 3)
        T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
        at = lambda p: [round(float(v), 2) for v in p]

        def rim(tris, pos):
            count = defaultdict(int)
            for a, b, c in tris.tolist():
                for e in ((a, b), (b, c), (c, a)):
                    count[min(e), max(e)] += 1
            many = [e for e, n in count.items() if n > 2]
            return {tuple(sorted((pos[a], pos[b]))) for (a, b), n in count.items() if n == 1}, many
        # cracks: the only edges with one face are those of the old ground, and the border to the next tile
        cut = R.cut & (R.tag == ds.PAVED)
        old, _ = rim(G.T[cut], [tuple(np.float32(v).tolist()) for v in G.V])
        new, many = rim(T, list(ids))
        if many:
            err.append(f'roads: {len(many)} edges with more than two faces, e.g. at {at(P[many[0][0]])}')
        open_ = lambda e: bool(self._on_open(np.array([[(e[0][0] + e[1][0]) / 2, (e[0][2] + e[1][2]) / 2]]), 2e-3)[0])
        crack = [e for e in new - old if not open_(e)]
        lost = [e for e in old - new if not open_(e)]
        # the base has edges that lie in one another (its needles): an edge of no width is no crack
        if len(crack) + len(lost) > 0:
            err.append(f'roads: {len(crack)} open edges and {len(lost)} lost ones, e.g. {[[at(p) for p in e] for e in (crack + lost)[:2]]}')
        A, B, C = (P[T[:, q]] for q in range(3))
        up = np.cross(B - A, C - A)[:, 1] / 2
        long_ = np.max([np.linalg.norm(q, axis=1) for q in (B - A, C - B, A - C)], 0)
        down = up < np.minimum(-1e-5, -3e-4 * long_)
        if down.any():
            err.append(f'roads: {int(down.sum())} faces look down, e.g. at {at(A[down][0])}')
        want = sum(r['taken'] for r in regions if r.get('pave'))
        if abs(up.sum() - want) > 2e-3 * want:
            err.append(f'roads: {up.sum():.1f} m2 in place of {want:.1f}')
        for r in regions:
            if not r.get('pave'):
                continue
            rel = r['V'][:, 1] - r['y0']
            n = self.area_of(r['V'][:, [0, 2]])
            top = np.where(np.isin(n, self.isles), 0.75, LEVEL_MAX + 0.06)
            bad = (rel < -0.17) | (rel > np.where(r['low'], 0.09, top)) | ~np.isfinite(rel)
            if bad.any():
                err.append(f"roads: {int(bad.sum())} points {rel[bad].min():.2f} .. {rel[bad].max():.2f} m from the ground, e.g. at {at(r['V'][bad][0])}")
        # what stands on a carriageway, in the air, in the ground
        low = np.array([a.low for a in self.areas])
        for name, rows in extras['inst'].items():
            if name == 'stone' or not rows:
                continue
            Q = np.array([[r[0], r[2]] for r in rows], np.float64)
            n = self.area_of(Q)
            on = (n >= 0) & low[np.maximum(n, 0)] & (not name.startswith(('railing', 'beam')))
            on &= seg_dist(Q, self.A, self.B, 1.0) > 0.05
            if name[:3] in ('yg_', 'yw_', 'yp_') and on.any():
                import detail_yard
                on &= ~detail_yard.over_road(Q)
            if on.any():
                err.append(f'{int(on.sum())} {name} on a carriageway, e.g. at {at(Q[on][0])}')
            if name.startswith(('lamp_', 'pole_', 'sign_', 'tl_', 'bollard', 'street_cabinet', 'shelter', 'railing', 'beam')):
                y = np.array([r[1] for r in rows]) - F.height(Q[:, 0], Q[:, 1])
                off = ~(np.abs(y) < 0.05)
                if off.any():
                    err.append(f'{int(off.sum())} {name} {np.nanmin(y):+.2f} .. {np.nanmax(y):+.2f} m from the ground, e.g. at {at(Q[off][0])}')
        for t in extras['trees']:
            if self.paved(np.array([[t[1], t[3]]]), 0.1)[0]:
                err.append(f'a tree on a road at {at((t[1], t[3]))}')
        # a sign looks at the drivers on its side of the road
        right = R.town['right']
        with open(os.path.join(ds.ROOT, 'data', 'detail', 'roads_hand.json'), encoding='utf-8') as f:
            allow = {(a['photo'], a['code']) for a in json.load(f)['allow']}
        for t in self.things:
            if t['kind'] != 'sign' or not str(t.get('code'))[:1] in '1235' or str(t.get('code'))[:3] in ('535', '536'):
                continue
            if ((t.get('photos') or [''])[0], str(t.get('code'))) in allow:
                continue                                            # a person saw on the photo that it stands so
            x, z, yaw = t['x'], t['z'], math.radians(t.get('yaw') or 0)
            near = [(*(float(v[0]) for v in w.project(np.array([x]), np.array([z]))), w) for w in self.ways if w.cls != 'path']
            best = min((abs(o) for o, _, _ in near), default=99)
            if best > 14:
                continue
            f = []
            for o, s, w in near:
                if abs(o) < best + 1:                               # on the corner of a junction the sign can belong to either arm
                    _, _, ux, uz = w.at(s)
                    go = (1 if o * right > 0 else -1)               # the travellers who have the sign at their right hand go along go * u
                    f.append((math.sin(yaw) * ux + math.cos(yaw) * uz) * go)
            if min(f) > 0.35:
                err.append(f"sign {t['code']} at {at((x, z))} looks away from the traffic")
        # the step into a drive or a path
        step = [(h, a, b) for h, a, b in zip(self.CH, self.CA, self.CB) if h > 0.14]
        if step:
            M = np.array([(a + b) / 2 for _, a, b in step])
            D = np.array([b - a for _, a, b in step])
            n = self.area_of(M + 0.25 * np.stack([-D[:, 1], D[:, 0]], 1) / np.maximum(np.hypot(*D.T), 1e-9)[:, None])
            bad = [k for k, q in enumerate(n) if q >= 0 and self.areas[q].kind in ('driveway', 'path') and np.hypot(*D[k]) > 0.3]
            if bad:
                err.append(f'{len(bad)} curbs over 0.14 m before a drive or a path, e.g. at {at(M[bad[0]])}')
        return err
