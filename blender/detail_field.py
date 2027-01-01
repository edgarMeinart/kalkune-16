"""A field of a detail tile (AGENTS.md section 2s): the crop and the bare ground, the wheel tracks and foot paths, the
scenes with their things, the life along the edges. detail_street.py builds the ground of a field in the same way as the
road surface (`gcut`, one surface, no face on another one).

The survey (data/detail/street/<i>_<j>.json `fields`) gives the outline, the crop, the tracks, the ditches and a story;
the scenes (detail_field_props.SCENES) are invented round it. A field has one main scene near the place where people
come from, two to four groups further away, and weeds, bushes and single trees along its edges.
"""
import json
import math
import os
import zlib

import numpy as np

import detail_field_props as props
from detail_street import (ASPHALT, CLEAR, DITCH, EDGE, GRASS, RD, RELIEF, ROOT, TILE_M, Shape, Way, area2, h01, in_poly, mean_of, mix01, noise, ring_segs, seg_dist, smooth)

FADE = 9.0                              # m: a track that leads nowhere runs out over this length
MIX = 0.17                              # m: the strip where bare ground changes into grass
BUDGET = 25000                          # triangles of a field: its new ground (beyond the replaced one) and its things
WHEELS, FOOT = 'wheels', 'foot'


def rounded(pts, times=2):
    """The polyline with its corners cut (Chaikin); the ends stay."""
    P = [tuple(map(float, p)) for p in pts]
    for _ in range(times if len(P) > 2 else 0):
        out = [P[0]]
        for a, b in zip(P, P[1:]):
            out += [(0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]), (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])]
        P = out + [P[-1]]
    return P


def length(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


class Mark:
    """Wheel tracks or a foot path. f0, f1: the length over which an end runs out; 0 = it joins something there."""

    def __init__(self, key, pts, kind=WHEELS, f0=FADE, f1=FADE, wet=False, depth=0.06):
        self.w = Way(dict(id=key, cls='track', surface='dirt', curb=False, lit=False, width=2.6 if kind == WHEELS else 0.9, sidewalk=None, pts=pts))
        self.kind, self.f0, self.f1, self.wet, self.depth = kind, min(f0, 0.9 * self.w.L), min(f1, 0.9 * self.w.L), wet, depth
        self.mid = 0.75 if kind == WHEELS else 0.0

    def life(self, s):
        a = smooth(s / self.f0) if self.f0 > 0 else 1.0
        b = smooth((self.w.L - s) / self.f1) if self.f1 > 0 else 1.0
        return np.minimum(a, b) * np.ones(np.shape(s))

    def half(self, s, side, edge):
        """Half the width of the bare strip at s. side: the wheel (-1, 1); edge: its outer (1) or inner (-1) border."""
        k = self.w.seed + 40 + np.asarray(side) * 2 + np.asarray(edge)
        n = lambda f, q: np.choose(((np.asarray(side) > 0) * 2 + (np.asarray(edge) > 0)).astype(int) * np.ones(np.shape(s), int), [noise(s * f, seed=self.w.seed + q + e) for e in range(4)])
        return self.life(s) * (0.20 + 0.12 * n(0.45, 40) + 0.13 * (n(2.6, 50) - 0.5))

    def raw(self, x, z):
        """How far (m) a point lies inside the bare strip (negative: outside), the arc length, the life there."""
        o, s = self.w.project(x, z)
        side = np.where(o >= 0, 1, -1)
        r = np.abs(o) - self.mid
        edge = np.where(r >= 0, 1, -1) if self.kind == WHEELS else side
        hw = self.half(s, side, edge)
        d = np.where(hw > 0.05, hw - np.abs(r), -1.0)               # thinner than that: no strip, as in `lines`
        # beyond the ends of the axis there is no track
        for q, sg in ((0, -1), (-1, 1)):
            p, u = self.w.P[q], self.w.U[q]
            m = (s <= 0) if q == 0 else (s >= self.w.L)
            d = np.where(m & (((x - p[0]) * u[0] + (z - p[1]) * u[1]) * sg > 1e-6), -9.0, d)
        return d, s, self.life(s)

    def lines(self, step):
        """The borders of the bare ground and of the mixed strip: arrays of (x, z)."""
        st = self.w.stations(0.0, self.w.L, step)
        s = st[:, 0]
        out = []
        for side in (-1, 1):
            for edge in ((-1, 1) if self.kind == WHEELS else (side,)):
                hw = self.half(s, side, edge)
                every = np.arange(len(s)) % 2 == 0                       # the inner line needs fewer vertices
                for h, take in ((hw, True), (hw - MIX, every)):
                    o = side * (self.mid + (edge if self.kind == WHEELS else 1) * h)
                    P = np.stack([st[:, 1] + st[:, 3] * o, st[:, 2] + st[:, 4] * o], 1)
                    oo, ss = self.w.project(P[:, 0], P[:, 1])
                    ok = (h > 0.05) & take & (np.abs(oo - o) < 0.04) & (np.abs(ss - s) < 0.04)
                    self._runs(P, ok, out)
        for side in ((-1, 1) if self.kind == WHEELS else (1,)):      # the middle: the full colour of the soil lies there
            P = np.stack([st[:, 1] + st[:, 3] * side * self.mid, st[:, 2] + st[:, 4] * side * self.mid], 1)
            oo, ss = self.w.project(P[:, 0], P[:, 1])
            self._runs(P, (self.life(s) > 0.25) & (np.arange(len(s)) % 2 == 0) & (np.abs(np.abs(oo) - self.mid) < 0.04) & (np.abs(ss - s) < 0.04), out)
        if self.kind == WHEELS:                                         # the grass between the wheels
            self._runs(st[:, 1:3], np.arange(len(s)) % 2 == 0, out)
        return out

    @staticmethod
    def _runs(P, ok, out):
        """The valid points as lines: a line goes on over the rows of a bend that cross each other on its inner side."""
        idx = np.nonzero(ok)[0]
        if len(idx) < 2:
            return
        for part in np.split(idx, np.nonzero(np.hypot(*np.diff(P[idx], axis=0).T) > 2.2)[0] + 1):
            if len(part) > 1:
                out.append(P[part])


class Patch:
    """Trodden ground with a ragged outline."""

    def __init__(self, x, z, rx, rz, yaw, kind):
        self.x, self.z, self.kind, self.r = x, z, kind, min(rx, rz)
        self.reach = max(rx, rz) * 1.4 + 0.6
        self.frame = rx, rz, yaw
        self.ring, self.inner = self._ring(0.0), self._ring(0.32)

    def _ring(self, inset):
        rx, rz, yaw = self.frame
        n = max(14, int(2 * math.pi * math.sqrt((rx * rx + rz * rz) / 2) / 0.33))
        a = 2 * math.pi * np.arange(n) / n
        ux, uz = rx * np.cos(a), rz * np.sin(a)
        c, s = math.cos(yaw), math.sin(yaw)
        dx, dz = c * ux + s * uz, -s * ux + c * uz
        ln = np.hypot(dx, dz)
        px, pz = self.x + dx, self.z + dz
        k = 1 + (0.55 * (noise(px * 0.55, pz * 0.55, 61) - 0.45) * min(1.0, self.r / 1.6) * 2 + 0.24 * (noise(px * 2.3, pz * 2.3, 62) - 0.5) - inset) / ln
        return list(zip((self.x + dx * k).tolist(), (self.z + dz * k).tolist()))

    def raw(self, x, z):
        m = np.hypot(x - self.x, z - self.z) < self.reach
        d = np.full(np.shape(x), -9.0)
        if m.any():
            P = np.stack([x[m], z[m]], 1)
            e = seg_dist(P, *ring_segs(self.ring))
            d[m] = np.where(in_poly(self.ring, P[:, 0], P[:, 1]), e, -e)
        return d


class Field:
    CROPS = {'stubble': RD + 'stubble', 'ploughed': RD + 'ploughed', 'potato': RD + 'ploughed', 'winter_crop': RD + 'winter'}
    RIDGE = {'ploughed': 0.055, 'potato': 0.095, 'stubble': 0.012, 'winter_crop': 0.010}      # half the height of a ridge
    ROW = 0.7                               # m from ridge to ridge: two in the picture of rd_ploughed

    def __init__(self, R, k, f, neighbours):
        self.R, self.k, self.kind, self.f = R, k, f['kind'], f
        self.ring = [tuple(p) for p in f['ring']]
        self.holes = [[tuple(p) for p in h] for h in f.get('holes') or []]
        self.crop = self.CROPS.get(self.kind)
        a = math.radians(f.get('rows_deg') or 0.0)
        self.u = np.array([math.cos(a), math.sin(a)])                       # along the rows
        self.v = np.array([-self.u[1], self.u[0]])
        self.seed = zlib.crc32(f"{R.tile}:{k}:{f.get('story')}".encode()) & 0xffff
        self.width = 5.5                    # m: the ridges are modelled this far from where people walk, the picture shows them beyond
        self.scale = 1.0
        self.edge = self.ragged(self.ring)
        self.edges = [self.ragged(h) for h in self.holes]
        self.E = np.array(self.edge)
        self.ditches = [Way(dict(id=f'{R.tile}:{k}:d{n}', cls='track', surface='dirt', curb=False, lit=False, width=2.2, sidewalk=None, pts=rounded(p))) for n, p in enumerate(f.get('ditches') or []) if length(p) > 4]
        self.ditches = [w for w in self.ditches if not R.waters.along(w.P)]      # the scan has it already, with its real bed
        self.scenes, self.marks, self.patches, self.pools = [], [], [], []
        self.taken = []                     # the numbers of the props of the survey that a scene used
        self._plan(neighbours)

    def r(self, *key):
        return h01(self.seed, *key)

    # ---- the outline
    def ragged(self, ring):
        """The outline in steps of 0.5 m: the plough did not draw it with a ruler."""
        P = []
        for a, b in zip(ring, ring[1:] + ring[:1]):
            n = max(1, int(math.ceil(math.dist(a, b) / 0.5)))
            P += [(a[0] + (b[0] - a[0]) * q / n, a[1] + (b[1] - a[1]) * q / n) for q in range(n)]
        P = np.array(P)
        n = lambda f, s: noise(P[:, 0] * f, P[:, 1] * f, self.seed + s) - 0.5
        P += np.stack([1.2 * n(0.22, 0) + 0.35 * n(1.7, 2), 1.2 * n(0.22, 1) + 0.35 * n(1.7, 3)], 1)
        return P.tolist()

    def inside(self, x, z):
        x, z = np.asarray(x, np.float64), np.asarray(z, np.float64)
        m = (x > self.E[:, 0].min()) & (x < self.E[:, 0].max()) & (z > self.E[:, 1].min()) & (z < self.E[:, 1].max())
        if m.any():
            for sign, ring in [(1, self.edge)] + [(-1, h) for h in self.edges]:
                hit = in_poly(ring, x[m], z[m])
                m[m] = hit if sign > 0 else ~hit
        return m

    def to_edge(self, P, reach=None):
        d = seg_dist(P, *ring_segs(self.edge), reach)
        for h in self.edges:
            d = np.minimum(d, seg_dist(P, *ring_segs(h), reach))
        return d

    # ---- the plan: scenes and tracks
    def _plan(self, neighbours):
        R, f = self.R, self.f
        x0, z0, x1, z1 = R.rect
        # where people come from: the roads and paths beside the field, its tracks
        survey = [rounded(p) for p in f.get('tracks') or [] if length(p) > 4]
        V = []
        for w in R.ways:
            s = np.arange(0.0, w.L, 6.0)
            Q = np.array([w.at(v)[:2] for v in s])
            m = (Q[:, 0] > x0 - 5) & (Q[:, 0] < x1 + 5) & (Q[:, 1] > z0 - 5) & (Q[:, 1] < z1 + 5)
            if m.any() and self.to_edge(Q[m]).min() < 45:
                V.append(Q[m][self.to_edge(Q[m]) < 45])
        road = np.concatenate(V) if V else np.zeros((0, 2))
        for p in survey:
            V.append(np.array(p))
        self.viewers = V = np.concatenate(V) if V else self.E[::12]
        self.tracks_xy = [np.array(p) for p in survey]
        self._scenes(V)
        # the tracks of the survey: each end reaches something or runs out
        n = 0
        for p in survey:
            fades = []
            for end in (0, -1):
                fade, more = self._end(p, end, survey, road, neighbours)
                fades.append(fade)
                p = (more[::-1] + p if end == 0 else p + more) if more else p
            self.marks.append(Mark(f'{R.tile}:{self.k}:t{n}', p, WHEELS, *fades, depth=0.05 + 0.04 * self.r('depth', n)))
            n += 1
        # the marks of the scenes: the first one comes from the track or the road
        for q, sc in enumerate(self.scenes):
            for kind, rows in ((WHEELS, sc['ruts']), (FOOT, sc['paths'])):
                for j, row in enumerate(rows):
                    P = [self.world(sc, *p) for p in row]
                    fade, more = self._reach(P, road) if j == 0 else (FADE, self._further(P))
                    P = more[::-1] + P
                    if length(P) > 2:
                        self.marks.append(Mark(f'{R.tile}:{self.k}:s{q}{kind}{j}', rounded(P), kind, fade, 0.0, wet=True, depth=0.075 if kind == WHEELS else 0.025))
            for x, z, rx, rz, yaw, kind in sc['mud']:
                wx, wz = self.world(sc, x, z)
                self.patches.append(Patch(wx, wz, rx, rz, yaw + sc['yaw'], kind))
        for g in f.get('ground') or []:       # under the scenes of detail_drone.py, the ways to lonely houses
            if g['kind'] in (WHEELS, FOOT):
                self.marks.append(Mark(f"{R.tile}:{self.k}:g{g['pts'][0]}", rounded(g['pts']), g['kind'], *(g.get('fade') or (0.0, 0.0)), wet=g['kind'] == WHEELS, depth=0.065 if g['kind'] == WHEELS else 0.025))
            else:
                self.patches.append(Patch(g['x'], g['z'], g['rx'], g['rz'], math.radians(g.get('yaw') or 0.0), g['kind']))
        self._plan_pools()

    @staticmethod
    def world(sc, x, z):
        c, s = math.cos(sc['yaw']), math.sin(sc['yaw'])
        return sc['x'] + c * x + s * z, sc['z'] - s * x + c * z

    def fits(self, x, z, r, near_track=True):
        """A scene of the radius r has room at (x, z)."""
        R = self.R
        a = np.arange(12) * math.pi / 6
        P = np.concatenate([[[x, z]], np.stack([x + 0.9 * r * np.cos(a), z + 0.9 * r * np.sin(a)], 1)])
        x0, z0, x1, z1 = R.rect
        if P[:, 0].min() < x0 + 1 or P[:, 0].max() > x1 - 1 or P[:, 1].min() < z0 + 1 or P[:, 1].max() > z1 - 1:
            return False
        if not self.inside(P[:, 0], P[:, 1]).all() or R.keep.house(P, 2.0).any() or R.rail_dist(P).min() < 6:
            return False
        for w in R.ways:
            if np.abs(w.project(P[:, 0], P[:, 1])[0]).min() < w.half + 1.5:
                return False
        c = P[:1]
        if any(seg_dist(c, t[:-1], t[1:])[0] < 0.75 * r + 1.6 for t in self.tracks_xy) or any(abs(w.project(c[:, 0], c[:, 1])[0][0]) < 0.8 * r + 1.6 for w in self.ditches):
            return False
        if any(math.hypot(x - s['x'], z - s['z']) < r + s['r'] + 3 for s in self.scenes):
            return False
        y = R.G.height(P[:, 0], P[:, 1])
        return not np.isnan(y).any() and float(np.ptp(y)) < 0.16 * r + 0.5

    def _add(self, name, x, z, main):
        h = lambda *key: self.r(name, *key)
        d = np.hypot(self.viewers[:, 0] - x, self.viewers[:, 1] - z)
        p = self.viewers[int(d.argmin())]
        yaw = math.atan2(p[0] - x, p[1] - z) + 0.5 * (h('turn') - 0.5)
        self.scenes.append(dict(props.SCENES[name](h), name=name, x=float(x), z=float(z), yaw=yaw, main=main) | {'paths': props.SCENES[name](h).get('paths', [])})

    def _scenes(self, V):
        first, second = props.STAGE[self.kind]
        story = (self.f.get('story') or '').lower()
        told = [s for w, s in props.WORDS if w in story]
        rows = self.f.get('props') or []
        # the things of the survey grow into scenes at their place
        seeds = [(props.SCENE_OF[p['kind']], p, n) for n, p in enumerate(rows) if p['kind'] in props.SCENE_OF]
        rank = lambda name: (name not in told, name not in first, name in second)
        seeds.sort(key=lambda q: rank(q[0]))
        done = set()
        for name, p, n in seeds:
            if n in done or len(self.scenes) >= 5:
                continue
            r = props.SCENES[name](lambda *k: 0.5)['r']
            spots = [(p['x'], p['z'])] + [(p['x'] + d * math.cos(a), p['z'] + d * math.sin(a)) for d in (3, 6, 9, 13, 18) for a in np.arange(8) * math.pi / 4 + d]
            at = next((q for q in spots if self.fits(*q, r)), None)
            if at is None:
                continue
            self._add(name, *at, main=not any(s['main'] for s in self.scenes))
            same = {k for k, v in props.SCENE_OF.items() if v == name}
            done |= {m for m, q in enumerate(rows) if q['kind'] in same and math.hypot(q['x'] - p['x'], q['z'] - p['z']) < 2 * r + 8} | {n}
        self.taken = done
        lo, hi = self.E.min(0), self.E.max(0)
        area = abs(area2(self.ring)) / 2
        if not any(s['main'] for s in self.scenes):
            order = [s for s in told if s in props.SCENES] + sorted(first, key=lambda s: self.r('main', s)) + sorted(second, key=lambda s: self.r('main', s))
            for name in dict.fromkeys(order):
                r = props.SCENES[name](lambda *k: 0.5)['r']
                best = None
                for t in range(260):
                    if t < 200:
                        p = V[int(self.r(t, 'p') * len(V))]
                        a, d = 6.283 * self.r(t, 'a'), r + 2 + 24 * self.r(t, 'd')
                        x, z = p[0] + d * math.cos(a), p[1] + d * math.sin(a)
                    else:
                        x, z = lo + (hi - lo) * (self.r(t, 'x'), self.r(t, 'z'))
                    # near the way of the people, but not at the rim of the field only
                    score = abs(float(np.hypot(V[:, 0] - x, V[:, 1] - z).min()) - (r + 6)) + 10 * self.r(t, 's')
                    if (best is None or score < best[0]) and self.fits(x, z, r):
                        best = score, x, z
                if best:
                    self._add(name, *best[1:], main=True)
                    break
        want = (0 if area < 900 else 1 if area < 3000 else 2 if area < 9000 else 3 if area < 30000 else 5) - sum(not s['main'] for s in self.scenes)
        names = sorted([s for s in second if s not in [q['name'] for q in self.scenes]], key=lambda s: self.r('second', s))
        for n in range(max(0, want)):
            name = names[n % len(names)] if names else 'stones'
            r = props.SCENES[name](lambda *k: 0.5)['r']
            best = None
            for t in range(160):
                x, z = lo + (hi - lo) * (self.r(n, t, 'x'), self.r(n, t, 'z'))
                away = min((math.hypot(x - s['x'], z - s['z']) for s in self.scenes), default=60.0)
                score = min(away, 75.0) - 0.45 * float(np.hypot(V[:, 0] - x, V[:, 1] - z).min()) + 14 * self.r(n, t, 's')
                if (best is None or score > best[0]) and self.fits(x, z, r):
                    best = score, x, z
            if best:
                self._add(name, *best[1:], main=False)

    def _free(self, P):
        """A new track may run over these points."""
        P = np.asarray(P, np.float64)
        x0, z0, x1, z1 = self.R.rect
        return bool(((P[:, 0] > x0 + 0.3) & (P[:, 0] < x1 - 0.3) & (P[:, 1] > z0 + 0.3) & (P[:, 1] < z1 - 0.3)).all() and not self.R.keep.house(P, 1.6).any() and self.R.rail_dist(P).min() > 5
                    and not any(np.abs(w.project(P[:, 0], P[:, 1])[0]).min() < 1.2 for w in self.ditches))

    def _road_near(self, p, most):
        """The point of the nearest road edge within `most` metres, or None."""
        best = None
        for w in self.R.ways:
            o, s = (float(v[0]) for v in w.project(np.array([p[0]]), np.array([p[1]])))
            d = abs(o) - w.half
            if d < most and (best is None or d < best[0]) and w.cls != 'path' or (w.cls == 'path' and d < min(most, 6) and best is None):
                best = d, w, s, math.copysign(w.half - 0.02, o)
        if best is None:
            return None
        return best[1].at(best[2], best[3])[:2]

    def _between(self, a, b):
        n = max(2, int(math.dist(a, b) / 1.5))
        return [(a[0] + (b[0] - a[0]) * q / n, a[1] + (b[1] - a[1]) * q / n) for q in range(1, n + 1)]

    def _further(self, P):
        """Points that lead the start of a mark on, away from the scene, so that it can run out (a list from the start outward)."""
        a, b = np.array(P[0]), np.array(P[1])
        d = (a - b) / (np.linalg.norm(a - b) or 1)
        turn = 0.10 * (self.r(P[0][0], 'turn') - 0.5)
        out, p = [], a
        for q in range(6):
            c, s = math.cos(turn), math.sin(turn)
            d = np.array([d[0] * c - d[1] * s, d[0] * s + d[1] * c])
            p = p + 1.6 * d
            if not self._free([p]) or not self.inside(p[:1], p[1:])[0]:
                break
            out.append((float(p[0]), float(p[1])))
        return out

    def _reach(self, P, road):
        """The way from the start of a mark of a scene to a track or a road: (fade, points from the start outward)."""
        a = P[0]
        goals = []
        for t in self.tracks_xy:
            d = np.hypot(t[:, 0] - a[0], t[:, 1] - a[1])
            goals.append((float(d.min()), tuple(t[int(d.argmin())])))
        q = self._road_near(a, 45)
        if q:
            goals.append((math.dist(a, q), q))
        for d, g in sorted(goals):
            if d < 45:
                L = self._between(a, g)
                if self._free(L[:-1] or L):
                    return 0.0, L
        return FADE, self._further(P)

    def _end(self, p, end, survey, road, neighbours):
        """What the end of a track of the survey does: (fade length, points to add from the end outward)."""
        a, b = p[end], p[1 if end == 0 else -2]
        for q in survey:                                    # another track
            if q is not p and tuple(q[0]) != tuple(p[0]):
                Q = np.array(q)
                if seg_dist(np.array([a]), Q[:-1], Q[1:])[0] < 2.5:
                    return 0.0, []
        g = self._road_near(a, 22)
        if g and self._free(self._between(a, g)[:-1] or [a]):
            return 0.0, self._between(a, g)
        x0, z0, x1, z1 = self.R.rect
        # the border of the tile: it goes on when the next tile has a track there
        for axis, v, dt in ((0, x0, (-1, 0)), (0, x1, (1, 0)), (1, z0, (0, -1)), (1, z1, (0, 1))):
            if abs(a[axis] - v) < 3.0:
                other = 1 - axis
                for q in neighbours.get(dt, []):
                    for e in (q[0], q[-1]):
                        if abs(e[axis] - v) < 3.0 and abs(e[other] - a[other]) < 2.0:
                            g = [0, 0]
                            g[axis], g[other] = v, (a[other] + e[other]) / 2
                            return 0.0, [tuple(g)]
        for sc in self.scenes:                              # a scene near the end: the track leads to it
            for x, z, rx, rz, yaw, kind in sc['mud'][:1]:
                g = self.world(sc, x, z)
                if math.dist(a, g) < 32 and self._free(self._between(a, g)):
                    return 0.0, self._between(a, g)
        return FADE, []

    # ---- water
    def _plan_pools(self):
        from detail_street import pool_ring
        for n, m in enumerate(self.marks):
            if m.kind != WHEELS:
                continue
            for q in range(int(m.w.L / (13 if m.wet else 24)) + 1):
                s = m.w.L * self.r(n, q, 'pool')
                side = 1 if self.r(n, q, 'side') < 0.5 else -1
                a = 0.45 + 0.75 * self.r(n, q, 'a')
                S = np.array([s - a, s, s + a])
                if s < a + 1 or s > m.w.L - a - 1 or m.life(S).min() < 0.95:
                    continue
                b = min(float(np.minimum(m.half(S, side, 1), m.half(S, side, -1)).min()) - 0.035, 0.24)
                if b < 0.11:
                    continue
                x, z, ux, uz = m.w.at(s, side * m.mid)
                self.pools.append(pool_ring(x, z, ux, uz, a, b, self.seed + 31 * n + q))
        for n, p in enumerate(self.patches):
            if p.kind != 'mud':
                continue
            for q in range(1 + (p.r > 2.0) + (p.r > 2.8)):
                for t in range(12):
                    a, d = 6.283 * self.r(n, q, t, 'ang'), (p.r - 0.9) * self.r(n, q, t, 'rad')
                    x, z, big = p.x + d * math.cos(a), p.z + d * math.sin(a), 0.45 + 0.5 * self.r(n, q, 'big')
                    ring = pool_ring(x, z, math.cos(a), math.sin(a), big * 1.35, big * 0.8, self.seed + 97 * n + q)
                    X = np.array(ring)
                    if p.raw(X[:, 0], X[:, 1]).min() > 0.36 and all(math.hypot(x - c[0], z - c[1]) > 1.4 * big + 1.1 for c in [np.mean(o, 0) for o in self.pools]):
                        self.pools.append(ring)
                        break

    # ---- the ground
    def covers(self, G, M):
        """The base triangles that the field changes."""
        m = np.zeros(len(M), bool)
        if self.crop:
            V = self.inside(G.V[:, 0], G.V[:, 2])
            m |= V[G.T].any(1) | self.inside(M[:, 0], M[:, 1])
        for w, reach in [(k.w, 2.9 if k.kind == WHEELS else 2.0) for k in self.marks] + [(w, 3.6) for w in self.ditches]:
            sel = np.nonzero((M[:, 0] > w.box[0] - 5) & (M[:, 0] < w.box[2] + 5) & (M[:, 1] > w.box[1] - 5) & (M[:, 1] < w.box[3] + 5))[0]
            m[sel] |= np.abs(w.project(M[sel, 0], M[sel, 1])[0]) < reach
        for p in self.patches:
            sel = np.nonzero(np.hypot(M[:, 0] - p.x, M[:, 1] - p.z) < p.reach + 2)[0]
            m[sel] |= p.raw(M[sel, 0], M[sel, 1]) > -1.7
        return m

    def shown(self, x, z):
        """How far (m) a point is from where people walk or drive: the roads, the tracks, the scenes."""
        d = np.full(np.shape(x), 1e9)
        for w in self.R.ways + [m.w for m in self.marks]:
            d = np.minimum(d, np.abs(w.project(x, z)[0]) - w.half)
        for p in self.patches:
            d = np.minimum(d, np.hypot(x - p.x, z - p.z) - p.r)
        return d

    def bare(self, x, z, but=None):
        """How far (m) inside bare ground a point lies (negative: outside); `but`: a mark or patch to leave out."""
        d = np.full(np.shape(x), -9.0)
        for e in self.marks + self.patches:
            if e is not but:
                r = e.raw(x, z)
                d = np.maximum(d, r[0] if isinstance(e, Mark) else r)
        return d

    def points(self, R, reg, border):
        G, (A, B), scale = R.G, border, self.scale
        x0, z0, x1, z1 = R.rect
        lines, grid = [], []

        def inside(P, gap):
            t, _ = G.locate(P[:, 0], P[:, 1])
            ok = (t >= 0) & (R.comp[np.maximum(t, 0)] == reg)
            ok[ok] = seg_dist(P[ok], A, B, 4.0) > gap
            return ok

        def chain(P, but=None, free=True):
            """The parts of a line inside the region; what lies in other bare ground is no border."""
            P = np.asarray(P, np.float64).reshape(-1, 2)
            ok = inside(P, CLEAR)
            if free and ok.any():
                ok[ok] = self.bare(P[ok][:, 0], P[ok][:, 1], but) < 0.02
            for part in np.split(np.arange(len(P)), np.nonzero(~ok)[0]):
                part = part[ok[part]]
                if len(part) > 1:
                    lines.append(P[part])
        for e in self.marks:
            for ln in e.lines(0.5 * scale):
                chain(ln, e)
        for p in self.patches:
            for ring in (p.ring, p.inner):
                chain(ring + ring[:1], p)
            q = np.arange(-p.reach, p.reach + 0.1, 0.6 * scale)
            Q = np.stack(np.meshgrid(q + p.x, q + p.z), 2).reshape(-1, 2)
            Q = Q[p.raw(Q[:, 0], Q[:, 1]) > 0.5]
            if len(Q):
                grid.append(Q[inside(Q, CLEAR)])
        if self.crop:
            for ring in [self.edge] + self.edges:
                chain(ring + ring[:1])
                P = np.array(ring)
                t = np.roll(P, -2, 0) - np.roll(P, 2, 0)
                n = np.stack([-t[:, 1], t[:, 0]], 1) / np.maximum(np.linalg.norm(t, axis=1), 1e-9)[:, None]
                Q = P + 0.4 * n
                Q = np.where(self.inside(Q[:, 0], Q[:, 1])[:, None], Q, P - 0.4 * n)[::2]
                grid.append(Q[inside(Q, CLEAR)])
        # grass between and beside the bare strips: without a vertex amid it a face would be bare from edge to edge
        for m in self.marks:
            q = 0.75 * scale
            Q = np.stack(np.meshgrid(np.arange(m.w.box[0] - 2, m.w.box[2] + 2, q), np.arange(m.w.box[1] - 2, m.w.box[3] + 2, q)), 2).reshape(-1, 2)
            Q = Q[np.abs(m.w.project(Q[:, 0], Q[:, 1])[0]) < m.mid + 0.9]
            if len(Q):
                b = self.bare(Q[:, 0], Q[:, 1])
                Q = Q[b < -0.18]
                grid.append(Q[inside(Q, CLEAR)])
        for w in self.ditches:
            st = w.stations(0.0, w.L, 0.6 * scale)
            for sg in (-1, 1):
                chain(self._offset(w, st, sg * self.ditch_half(w, st[:, 0], sg, 0)))
                if self.crop:
                    chain(self._offset(w, st, sg * self.ditch_half(w, st[:, 0], sg, 1)))
            for o in (-1.7, -1.15, -0.72, 0.0, 0.72, 1.15, 1.7):
                P = self._offset(w, st[::2], np.full(len(st[::2]), o))
                if len(P):
                    grid.append(P[inside(P, CLEAR)])
        if self.crop and self.RIDGE[self.kind] > 0.02:
            # the ridges near the roads, the tracks and the scenes: a vertex on each crest and in each furrow
            t = np.nonzero(R.comp == reg)[0]
            P = G.V[np.unique(G.T[t])][:, [0, 2]]
            pu, pv = P @ self.u, P @ self.v
            for q in range(int(math.ceil(pv.min() / (self.ROW / 2))), int(pv.max() / (self.ROW / 2)) + 1):
                s = np.arange(pu.min() + 0.75 * (q % 2), pu.max(), 1.5 * scale)
                L = s[:, None] * self.u + q * self.ROW / 2 * self.v
                L = L[(L[:, 0] > x0) & (L[:, 0] < x1) & (L[:, 1] > z0) & (L[:, 1] < z1)]
                if len(L):
                    L = L[self.shown(L[:, 0], L[:, 1]) < self.width]
                if len(L):
                    grid.append(L[inside(L, CLEAR) & self.inside(L[:, 0], L[:, 1])])
        return lines, grid, [], [p for p in self.pools if inside(np.array(p), 0.35).all()]

    @staticmethod
    def _offset(w, st, o):
        P = np.stack([st[:, 1] + st[:, 3] * o, st[:, 2] + st[:, 4] * o], 1)
        oo, s = w.project(P[:, 0], P[:, 1])
        return P[(np.abs(oo - o) < 0.04) & (np.abs(s - st[:, 0]) < 0.04)]

    @staticmethod
    def ditch_half(w, s, side, bank):
        """Half the width of the wet bottom (bank 0) or of the ditch with its banks (1)."""
        k = w.seed + (5 if side > 0 else 6) + 10 * bank
        n = 0.6 * noise(s * 0.4, seed=k) + 0.4 * noise(s * 1.9, seed=k + 3)
        return 0.22 + 0.30 * n if bank == 0 else 1.0 + 0.45 * n

    def relief(self, X, dist):
        x, z = X[:, 0], X[:, 1]
        out = np.zeros(len(X))
        if self.crop:
            a = self.RIDGE[self.kind]
            on = self.inside(x, z) * smooth(dist / 1.0)
            if a > 0.02:
                on = on * smooth((self.width - 0.7 - self.shown(x, z)) / 2.5)
                out += on * a * np.cos(2 * math.pi * (X @ self.v) / self.ROW) * (0.7 + 0.6 * noise(x * 1.3, z * 1.3, self.seed + 2))
            else:
                out += on * a * 2 * (noise(x * 0.8, z * 0.8, self.seed + 2) - 0.5)
        for p in self.patches:                                  # feet and hooves
            d = p.raw(x, z)
            on = smooth(d / 0.6) if p.kind != 'straw' else 0.6 * smooth(d / 0.6)
            out = out * (1 - on) + on * (-0.02 + 0.05 * (noise(x * 2.6, z * 2.6, 63) - 0.6) * (1.0 if p.kind == 'mud' else 0.4))
        for m in self.marks:
            d, s, life = m.raw(x, z)
            o = m.w.project(x, z)[0]
            depth = m.depth * (0.75 + 0.5 * noise(s * 0.2, seed=m.w.seed)) * life
            flat = smooth(((1.7 if m.kind == WHEELS else 0.6) - np.abs(o)) / 0.5) * life * (d > -8)
            r = np.abs(o) - m.mid
            out = out * (1 - 0.85 * flat) + (d > -8) * (-depth * smooth((d + 0.06) / 0.2) + (0.25 * depth * np.exp(-((r - 0.45) / 0.14) ** 2) if m.kind == WHEELS else 0))
        for ring in self.pools:                                 # the water stands in hollows
            c = np.mean(ring, 0)
            sel = np.nonzero(np.hypot(x - c[0], z - c[1]) < 2.6)[0]
            if len(sel):
                P = X[sel]
                d = seg_dist(P, *ring_segs(ring)) * np.where(in_poly(ring, P[:, 0], P[:, 1]), -1, 1)
                out[sel] -= 0.022 * smooth((0.3 - d) / 0.3)
        out = np.clip(out, -RELIEF + 0.002, RELIEF - 0.002) * smooth((dist - 0.04) / 0.42)
        for w in self.ditches:
            o, s = w.project(x, z)
            on = smooth((1.2 - np.abs(o)) / 0.95) * smooth(np.minimum(s, w.L - s) / 6)
            out = out * (1 - on) - (DITCH - 0.06) * (0.8 + 0.2 * noise(s * 0.15, seed=w.seed)) * on * smooth((dist - 0.04) / 1.6)
        return out

    def classes(self, M):
        x, z = M[:, 0], M[:, 1]
        mat = np.full(len(M), GRASS, object)
        if self.crop:
            mat[self.inside(x, z)] = self.crop
        soil = lambda wet: RD + ('mud' if wet or self.crop else 'dirt')
        for p in sorted(self.patches, key=lambda p: p.kind == 'mud'):
            if p.kind != 'mud':
                mat[p.raw(x, z) > 0] = RD + ('stubble' if p.kind == 'straw' else 'dirt')
        for m in self.marks:
            mat[m.raw(x, z)[0] > 0] = soil(m.wet and m.kind == WHEELS)
        for p in self.patches:
            if p.kind == 'mud':
                mat[p.raw(x, z) > 0] = RD + 'mud'
        for w in self.ditches:
            o, s = w.project(x, z)
            half = lambda b: np.where(o > 0, self.ditch_half(w, s, 1, b), self.ditch_half(w, s, -1, b))
            mat[(np.abs(o) < half(1)) & (mat == self.crop)] = GRASS
            mat[(np.abs(o) < half(0)) & (s > 1.5) & (s < w.L - 1.5)] = RD + 'mud'
        return mat, np.full(len(M), -1)

    def mix(self, X):
        """(how much of the bare ground's own colour a vertex has 0..1, the same for the crop, inside the crop)."""
        x, z = X[:, 0], X[:, 1]
        m = np.zeros(len(X))
        for e in self.marks:
            d, _, life = e.raw(x, z)
            m = np.maximum(m, np.clip(d / MIX, 0, 1) * smooth(life * 1.3))
        for p in self.patches:
            m = np.maximum(m, np.clip(p.raw(x, z) / 0.32, 0, 1))
        for w in self.ditches:
            o, s = w.project(x, z)
            m = np.maximum(m, smooth((np.where(o > 0, self.ditch_half(w, s, 1, 0), self.ditch_half(w, s, -1, 0)) + 0.05 - np.abs(o)) / 0.2))
        inside = self.inside(x, z) if self.crop else np.zeros(len(X), bool)
        c = np.ones(len(X))
        if self.crop:
            c = np.clip(self.to_edge(X, 2.0) / 0.4, 0, 1)
        return m, c, inside

    def uv(self, name, V, f):
        t = TILE_M.get(name) or TILE_M[name.replace(RD, '')]
        if name in (RD + 'stubble', RD + 'ploughed', RD + 'winter'):
            X = np.stack([V[f, 0], V[f, 2]], 2)
            return np.stack([X @ self.u / t, X @ self.v / t], 2)
        return np.stack([V[f, 0] / t, -V[f, 2] / t], 2)

    def colour(self, X):
        """The vertex colour of the crop at the points X, as detail_street.emit makes it."""
        x, z = X[:, 0], X[:, 1]
        big, small = noise(x * 0.35, z * 0.35, seed=21), noise(x * 2.3, z * 2.3, seed=22)
        v, warm, mean = (0.86 + 0.18 * big + 0.12 * small) * self.stain(x, z), 0.03 * (big - 0.5), mean_of(self.crop)
        rim = np.clip(self.to_edge(X, 2.0) / 0.4, 0, 1)[:, None]
        return (mean * np.stack([v * (1 + warm), v, v * (1 - warm)], 1) * rim + np.array(EDGE) * (1 - rim)) / mean

    def stain(self, x, z):
        """Wet hollows, bare patches, the strips of the sower: tones of some metres, longer along the rows."""
        p = np.stack([x, z], 1)
        a, b = p @ self.u, p @ self.v
        t = noise(a * 0.018, b * 0.05, self.seed + 3) * 0.6 + noise(a * 0.05, b * 0.14, self.seed + 4) * 0.4
        return 0.80 + 0.34 * smooth((t - 0.25) / 0.5)


# ============================================================================= the things

_COST = {}


def cost(name):
    """The triangles of a part (0: a part of another file)."""
    if name not in _COST:
        _COST[name] = 0
        if name in props.PARTS:
            g = Shape()
            props.PARTS[name](g)
            _COST[name] = sum(sum(len(f) - 2 for f in m['F']) for m in g.by.values())
    return _COST[name]


def field_things(R, town, G, keep, inst, trees, ground):
    """Puts the scenes, the bales, the bushes and the weeds on the fields. ground: {field: triangles it adds}."""
    kinds = town['kinds']
    meta = json.load(open(os.path.join(ROOT, 'web', 'public', 'trees', 'trees.json'), encoding='utf-8'))['kinds']
    x0, z0, x1, z1 = R.rect
    sx0, sz0, sx1, sz1 = town['site']

    def ok(x, z, gap, road=0.5):
        P = np.array([[x, z]])
        return x0 + 0.5 < x < x1 - 0.5 and z0 + 0.5 < z < z1 - 0.5 and not (sx0 - 1 < x < sx1 + 1 and sz0 - 1 < z < sz1 + 1) and not keep.house(P, gap)[0] and not keep.road(P, road)[0]
    height = lambda x, z: float(G.height([x], [z])[0])

    def put(name, x, z, yaw, s=1.0, dy=0.0, r=None):
        """One part; a large one stands at the median height of its footprint."""
        r = min(props.RADIUS.get(name, 0.3), 5.0) if r is None else r
        q = np.arange(6) * math.pi / 3
        y = G.height(np.concatenate([[x], x + 0.7 * r * np.cos(q)]), np.concatenate([[z], z + 0.7 * r * np.sin(q)]))
        if np.isnan(y).any() or (r > 1 and float(np.ptp(y)) > 0.3 + 0.35 * r):
            return False
        inst.setdefault(name, []).append([round(float(x), 3), round(float(np.median(y)) + dy, 3), round(float(z), 3), round(yaw, 4), round(s, 3)])
        return True

    scanned = R.yards.green is not None
    for f in R.farms:
        spent = [ground.get(f.k, 0)]
        r = lambda *key: mix01(f.seed, *key)                  # h01 (f.r) would set all islands, bales and bushes at the same place of their cells
        axes = [(m.w.P, 1.35 if m.kind == WHEELS else 0.4) for m in f.marks] + [(w.P, 1.2) for w in f.ditches]
        on_track = lambda x, z, gap: any(seg_dist(np.array([[x, z]]), P[:-1], P[1:])[0] < h + gap for P, h in axes)
        own = []                                              # what this field has put: (x, z, radius)
        clear = lambda x, z, gap: all(math.hypot(x - a, z - b) > c + gap for a, b, c in own)

        def tree(kind, x, z, h, key, gap=0.7):
            if scanned and key[0] in ('edge', 'lone', 'isle', 'orchard', 'shrub'):
                return False                                  # the scan has the real ones (Yards.open_land)
            if not ok(x, z, 1.5, 1.2) or on_track(x, z, 0.4) or not clear(x, z, gap) or keep.near(np.array([[x, z]]), 0.6)[0]:
                return False
            trees.append([kinds.index(kind), round(float(x), 2), round(height(x, z) - 0.1, 2), round(float(z), 2), round(6.283 * r(key, 'yaw'), 3), round(float(np.clip(h / meta[kind]['h'], 0.12, 1.25)), 2)])
            own.append((x, z, 0.5))
            return True

        def weed(x, z, key):
            t = r(key, 'w')
            name = 'weed_grass' if t < 0.45 else 'weed_tall' if t < 0.78 else 'weed_burdock'
            if spent[0] + cost(name) > BUDGET or not ok(x, z, 0.5, 0.25) or on_track(x, z, 0.0) or not clear(x, z, -0.1) or f.bare(np.array([x]), np.array([z]))[0] > 0.1:
                return False
            if put(name, x, z, 6.283 * r(key, 'y'), 0.8 + 0.5 * r(key, 's')):
                spent[0] += cost(name)
            return True
        # the scenes
        for q, sc in enumerate(f.scenes):
            first = len(own)
            for n, it in enumerate(sc['items']):
                name, x, z, yaw = it[:4]
                s, dy = (it[4] if len(it) > 4 else 1.0), (it[5] if len(it) > 5 else 0.0)
                wx, wz = f.world(sc, x, z)
                if ok(wx, wz, 0.6, 0.3) and put(name, wx, wz, sc['yaw'] + yaw, s, dy):
                    spent[0] += cost(name)
                    own.append((wx, wz, 0.55 * props.RADIUS.get(name, 0.5) * s))
            for n, (kind, x, z, h) in enumerate(sc['trees']):
                tree(kind, *f.world(sc, x, z), h * (0.85 + 0.3 * r(q, n, 'th')), (q, n), gap=0.3)
            for n, (x, z, rad, count) in enumerate(sc['weeds']):
                for k in range(count):
                    a, d = 6.283 * r(q, n, k, 'a'), rad * math.sqrt(r(q, n, k, 'd'))
                    weed(*f.world(sc, x + d * math.cos(a), z + d * math.sin(a)), (q, n, k))
            keep.points += [(sc['x'], sc['z'], 0.6 * sc['r'])] if len(own) > first else []
        # what the survey saw and no scene took
        for n, p in enumerate(f.f.get('props') or []):
            if n in f.taken:
                continue
            if p['kind'] == 'apple_tree':
                tree('rowan', p['x'], p['z'], 3.2 + 1.2 * r(n, 'h'), ('apple', n))
                continue
            rad = props.RADIUS.get(p['kind'], 0.5)
            if ok(p['x'], p['z'], rad * 0.7, 0.4) and not on_track(p['x'], p['z'], 0.3 * rad) and clear(p['x'], p['z'], 0.3 if p['kind'] == 'pasture_fence' else rad) and put(p['kind'], p['x'], p['z'], p['yaw']):
                spent[0] += cost(p['kind'])
                own.append((p['x'], p['z'], 0.2 if p['kind'] == 'pasture_fence' else rad))
                if p['kind'] == 'old_pole':
                    for k in range(3):
                        weed(p['x'] + 0.5 * math.cos(2.1 * k), p['z'] + 0.5 * math.sin(2.1 * k), ('pole', n, k))
        U = f.E @ f.u, f.E @ f.v
        rows = lambda du, dv: [(a, b) for a in np.arange(U[0].min() + du / 2, U[0].max(), du) for b in np.arange(U[1].min() + dv / 2, U[1].max(), dv)]
        if f.kind == 'hay':
            # the bales lie where the baler dropped them: along the swaths, the nearest ones to the people first
            spots = []
            for n, (a, b) in enumerate(rows(19.0, 13.0)):
                x, z = (a + 8 * r(n, 'a')) * f.u + (b + 1.2 * r(n, 'b')) * f.v
                if r(n, 'gone') < 0.8:
                    spots.append((float(np.hypot(f.viewers[:, 0] - x, f.viewers[:, 1] - z).min()), n, float(x), float(z)))
            have = sum(p['kind'] == 'hay_roll' for p in f.f.get('props') or [])
            for d, n, x, z in sorted(spots)[:max(0, 38 - have)]:
                if f.inside(np.array([x]), np.array([z]))[0] and f.to_edge(np.array([[x, z]]))[0] > 2 and ok(x, z, 2, 1) and not on_track(x, z, 0.8) and clear(x, z, 1.5) and all(math.hypot(x - s['x'], z - s['z']) > s['r'] for s in f.scenes) \
                        and spent[0] < BUDGET - 4500 and put('hay_roll', x, z, math.atan2(-f.u[1], f.u[0]) + 0.5 * (r(n, 'y') - 0.5)):
                    spent[0] += cost('hay_roll')
                    own.append((x, z, 0.9))
        if f.kind == 'orchard':
            # the old trees stand round the place of the house, in rows with gaps
            at = f.scenes[0] if f.scenes else dict(x=float(f.E[:, 0].mean()), z=float(f.E[:, 1].mean()), r=0)
            spots = []
            for n, (a, b) in enumerate(rows(6.5, 7.5)):
                x, z = (a + 0.9 * r(n, 'a')) * f.u + (b + 0.9 * r(n, 'b')) * f.v
                d = math.hypot(x - at['x'], z - at['z'])
                if r(n, 'gone') < 0.7 and d > at['r'] * 0.9:
                    spots.append((d, n, float(x), float(z)))
            for d, n, x, z in sorted(spots)[:48]:
                if f.inside(np.array([x]), np.array([z]))[0]:
                    tree('rowan', x, z, 2.8 + 1.6 * r(n, 'h'), ('orchard', n), gap=1.5)
        for n, (x, z, rad) in enumerate(f.f.get('shrubs') or []):
            for q in range(int(np.clip(rad * rad * 0.35, 1, 14))):
                a, d, t = 6.283 * r(n, q, 'a'), rad * math.sqrt(r(n, q, 'd')), r(n, q, 'k')
                kind = 'lilac' if t < 0.45 else 'rowan' if t < 0.75 else 'birch' if t < 0.93 else 'pine'
                tree(kind, x + d * math.cos(a), z + d * math.sin(a), (2.0 + 1.6 * r(n, q, 'h')) * {'lilac': 1, 'rowan': 1.5, 'birch': 2.6, 'pine': 2.6}[kind], ('shrub', n, q))
        # the life along the edges and the ditches
        runs = [(f.E, 0.5, 9.0)] + [(np.array(h), 0.5, 9.0) for h in f.edges] + [(np.array([w.at(s)[:2] for s in np.arange(0, w.L, 0.5)]), 0.5, 5.0) for w in f.ditches]
        for n, (P, step, every) in enumerate(runs):
            k = 0
            pos = int(every / step * r(n, 'start'))
            while pos < len(P):
                x, z = P[pos]
                pos += int(every / step * (0.6 + 0.9 * r(n, k, 'step')))
                k += 1
                if min(x - x0, x1 - x, z - z0, z1 - z) < 2.2:            # the field goes on in the next tile
                    continue
                t = r(n, k, 'what')
                near_ = lambda q, d: (x + d * (r(n, k, q, 'x') - 0.5), z + d * (r(n, k, q, 'z') - 0.5))
                if t < 0.42:
                    for q in range(1 + int(3.4 * r(n, k, 'n'))):
                        kind = ('lilac', 'rowan', 'lilac', 'birch')[int(4 * r(n, k, q, 'kind'))]
                        tree(kind, *near_(q, 4.5), {'lilac': 2.3, 'rowan': 3.4, 'birch': 5.0}[kind] * (0.7 + 0.6 * r(n, k, q, 'h')), ('edge', n, k, q))
                elif t < 0.55:
                    tree(('birch', 'linden', 'maple', 'birch')[int(4 * r(n, k, 'big'))], x, z, 9 + 5 * r(n, k, 'h'), ('lone', n, k))
                elif t < 0.60 and clear(x, z, 2.0) and spent[0] < BUDGET - 3000 and ok(x, z, 2, 1.5) and not on_track(x, z, 1.2) and put('stone_pile', x, z, 6.283 * r(n, k, 'y'), 0.7 + 0.4 * r(n, k, 's')):
                    spent[0] += cost('stone_pile')
                    own.append((x, z, 1.2))
                for q in range(2 + int(4 * r(n, k, 'w'))):
                    weed(*near_(('w', q), 3.2), ('ew', n, k, q))
        # a row of old poles across a large field that nobody ploughs
        if f.kind in ('meadow', 'fallow', 'wasteland', 'hay') and np.ptp(f.E, 0).min() > 110 and r('poles') < 0.6 and not any(p['kind'] == 'old_pole' for p in f.f.get('props') or []):
            a = 6.283 * r('poles', 'a')
            u, m0 = np.array([math.cos(a), math.sin(a)]), f.E.mean(0) + 30 * (r('poles', 'o') - 0.5)
            for q in range(-4, 5):
                x, z = m0 + q * 36.0 * u
                if f.inside(np.array([x]), np.array([z]))[0] and ok(x, z, 2, 1) and not on_track(x, z, 0.5) and clear(x, z, 1.0) and spent[0] < BUDGET - 1200 and put('old_pole', x, z, math.atan2(-u[1], u[0]) + 1.571 + 0.2 * (r('pole', q) - 0.5)):
                    spent[0] += cost('old_pole')
                    own.append((x, z, 0.4))
                    for k in range(2):
                        weed(x + 0.55 * math.cos(2.4 * k + q), z + 0.55 * math.sin(2.4 * k + q), ('pole', q, k))
        # islets: a stone that the plough goes round, a young birch, a bush. The eye always finds something near
        cell = 34.0 if f.crop else 25.0
        lo, hi = f.E.min(0), f.E.max(0)
        spots = []
        for n, (a, b) in enumerate((a, b) for a in np.arange(lo[0] + 6, hi[0], cell) for b in np.arange(lo[1] + 6, hi[1], cell)):
            x, z = a + 0.8 * cell * r('isle', n, 'x'), b + 0.8 * cell * r('isle', n, 'z')
            if r('isle', n) < (0.75 if f.crop else 0.9) and f.inside(np.array([x]), np.array([z]))[0] and all(math.hypot(x - q['x'], z - q['z']) > q['r'] + 3 for q in f.scenes) and not on_track(x, z, 2.2):
                spots.append((float(np.hypot(f.viewers[:, 0] - x, f.viewers[:, 1] - z).min()), n, float(x), float(z)))
        for d, n, x, z in sorted(spots):
            t = r('isle', n, 't')
            if t < 0.30 and spent[0] < BUDGET - 1500 and clear(x, z, 1.6) and ok(x, z, 2, 1.5) and put('stone_pile', x, z, 6.283 * r('isle', n, 'y'), 0.45 + 0.5 * r('isle', n, 's')):
                spent[0] += cost('stone_pile')
                own.append((x, z, 0.9))
            for q in range(1 + int(2.6 * r('isle', n, 'n'))):
                kind = ('rowan', 'lilac', 'birch', 'birch')[int(4 * r('isle', n, q, 'k'))]
                tree(kind, x + 3.4 * (r('isle', n, q, 'x') - 0.5), z + 3.4 * (r('isle', n, q, 'z') - 0.5), {'rowan': 3.4, 'lilac': 2.2, 'birch': 5.5}[kind] * (0.6 + 0.8 * r('isle', n, q, 'h')), ('isle', n, q))
            for q in range(3 + int(3 * r('isle', n, 'w'))):
                weed(x + 2.6 * (r('isle', n, q, 'wx') - 0.5), z + 2.6 * (r('isle', n, q, 'wz') - 0.5), ('isle', n, q))
        # tufts beside the tracks
        for n, m in enumerate(f.marks):
            for q in range(int(m.w.L / 7)):
                s, side = m.w.L * r(n, q, 'vs'), 1 if r(n, q, 'vo') < 0.5 else -1
                x, z, *_ = m.w.at(s, side * (m.w.half + 0.3 + 1.2 * r(n, q, 'vd')))
                weed(x, z, ('verge', n, q))
        f.spent = spent[0]
