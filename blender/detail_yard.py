"""The yards of a tile: the fences on the borders of the cadastre and the measured trees and bushes.

Data: data/detail/plots.json (borders that two neighbours share), data/detail/yards/<plot>.json (YARD in
tools/street/schema.py), data/detail/greenery/<i>_<j>.json (laser scan).

A fence is planned border by border from data that every tile sees (cadastre, roads), never from what one tile builds: so
the two tiles beside an edge find the same panels, and each draws those whose middle lies in it.
"""
import glob
import json
import math
import os

import numpy as np

import detail_street as ds
from detail_street import CONCRETE, METAL, WIRE, WOOD, BRICK, Shape, Way, h01, in_poly, lin, near, ring_segs, seg_dist

DETAIL = os.path.join(ds.ROOT, 'data', 'detail')
PANEL, GATE, WICKET = ds.PANEL, ds.GATE, ds.WICKET
WALL_GAP = 0.40              # m between a fence and the outline of a house in the cadastre: the detailed walls move by up to 0.35 m
ROAD_GAP = 0.20              # m between a fence and the carriageway
NUDGE = 0.40                 # m: how far a corner may move away from a road
# kind -> (height of the part, rank of its post: the higher one stands where two fences meet)
KINDS = {'brick_posts': (1.5, 7), 'wall': (1.6, 6), 'concrete': (2.0, 5), 'sheet': (1.8, 4), 'picket': (1.3, 3), 'chainlink': (1.5, 2), 'rail': (1.1, 1), 'wire': (1.2, 0)}
DEPTH = {'brick_posts': 0.19, 'wall': 0.10, 'concrete': 0.11, 'sheet': 0.12, 'picket': 0.16, 'chainlink': 0.08, 'rail': 0.12, 'wire': 0.08}
WHITE = (1.0, 1.0, 1.0)


# ============================================================================= the parts

def _panel(g, kind):
    h = KINDS[kind][0]
    end = {'brick_posts': 0.12, 'concrete': 0.06, 'wall': 0.06}.get(kind, 0.004)
    a, b = end, PANEL - end
    if kind in ('picket', 'brick_posts'):
        # the boards of a private fence: one sheet with its edges (the material is drawn from both sides)
        for y in (0.30, h - 0.34):
            g.box(a, y, 0.014, b, y + 0.07, 0.050, WOOD, (0.8, 0.8, 0.8), skip='xX')
        n = 15
        p = (b - a) / n
        for q in range(n):
            x, v, top = a + (q + 0.5) * p, 0.84 + 0.16 * h01(kind, q), h - 0.06 + 0.03 * h01(q, 't')
            x0, x1, c = x - 0.048, x + 0.048, (v, v, v)
            g.quad([(x1, 0.07, -0.010), (x0, 0.07, -0.010), (x0, top, -0.010), (x1, top, -0.010)], WOOD, c)
            g.quad([(x1, top, -0.010), (x0, top, -0.010), (x, top + 0.06, -0.010)], WOOD, c)
            g.quad([(x0, 0.07, -0.010), (x0, 0.07, 0.009), (x0, top, 0.009), (x0, top, -0.010)], WOOD, c)
            g.quad([(x1, 0.07, 0.009), (x1, 0.07, -0.010), (x1, top, -0.010), (x1, top, 0.009)], WOOD, c)
    elif kind == 'wire':
        for q in range(4):
            y = 0.25 + q * 0.29
            pts = [(a, y), (a + (b - a) / 2, y - 0.012 - 0.006 * q), (b, y)]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                g.rod((x0, y0, 0.0), (x1, y1, 0.0), 0.004, WIRE, (0.9, 0.9, 0.9), 3, cap=False)
    elif kind == 'rail':
        for y in (0.45, 0.95):
            g.rod((a, y, 0.0), (b, y, 0.0), 0.038, WOOD, WHITE, 6, cap=False)
    elif kind == 'wall':
        g.box(a, -0.35, -0.10, b, h - 0.06, 0.10, CONCRETE, WHITE, skip='xXyY')
        g.box(a, h - 0.06, -0.14, b, h, 0.14, CONCRETE, (0.75, 0.75, 0.75), skip='xX')
    else:
        ds._infill(g, kind, a, b, h, WHITE if kind != 'concrete' else (0.8, 0.8, 0.78), skip='xX')


def _post(g, kind):
    h = KINDS[kind][0]
    if kind in ('picket', 'sheet', 'chainlink', 'concrete', 'brick_posts'):
        ds._post(g, kind, 0.0, h, WHITE if kind != 'concrete' else (0.8, 0.8, 0.78))
        if kind in ('picket', 'sheet', 'chainlink'):                    # 6 mm more behind the rails
            for q in g.by.values():
                q['V'] = [(x, y, z + 0.006) for x, y, z in q['V']]
    elif kind == 'wire':
        g.tube(0.0, 0.0, -0.5, h + 0.08, 0.042, 0.036, WOOD, (0.8, 0.8, 0.8), 6)
    elif kind == 'rail':
        g.tube(0.0, 0.0, -0.5, h, 0.062, 0.055, WOOD, (0.85, 0.85, 0.85), 7)
    else:
        g.box(-0.16, -0.5, -0.16, 0.16, h + 0.10, 0.16, CONCRETE, WHITE, skip='yY')
        g.box(-0.20, h + 0.10, -0.20, 0.20, h + 0.17, 0.20, CONCRETE, (0.75, 0.75, 0.75))


def _leaf(g, kind, x0, x1):
    h = KINDS[kind][0]
    if kind in ('wire', 'rail'):
        for y in (0.25, 0.58, 0.92):
            g.box(x0, y, 0.0, x1, y + 0.07, 0.03, WOOD, (0.9, 0.9, 0.9))
        for x in (x0 + 0.03, x1 - 0.10):
            g.box(x, 0.16, 0.034, x + 0.07, 1.08, 0.064, WOOD, (0.8, 0.8, 0.8))
    else:
        ds._leaf(g, 'sheet' if kind in ('wall', 'concrete') else kind, x0, x1, h, WHITE)


def build_parts(add):
    """inst_yf_ (panel), yp_ (post), yg_ (gate), yw_ (wicket): white, the row of the instance brings the colour."""
    for kind in KINDS:
        side = {'brick_posts': 0.21, 'wall': 0.18, 'concrete': 0.11}.get(kind, 0.06)
        for name, build in (('yf', lambda g: _panel(g, kind)), ('yp', lambda g: _post(g, kind)), ('yw', lambda g: _leaf(g, kind, side, WICKET - 0.03)),
                            ('yg', lambda g: (_leaf(g, kind, side, GATE / 2 - 0.01), _leaf(g, kind, GATE / 2 + 0.01, GATE - side)))):
            g = Shape()
            build(g)
            g.emit(f'inst_{name}_{kind}', add)


# ============================================================================= the data

_LAND = {}


def land():
    """plots.json and all yard files, once."""
    if not _LAND:
        path = os.path.join(DETAIL, 'plots.json')
        d = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else dict(plots={}, borders=[])
        _LAND.update(plots=d['plots'], borders={b['id']: b for b in d['borders']}, yards={})
        for p in sorted(glob.glob(os.path.join(os.environ.get('K16_YARDS') or os.path.join(DETAIL, 'yards'), '*.json'))):          # K16_YARDS: test data
            y = json.load(open(p, encoding='utf-8'))
            _LAND['yards'][y['plot']] = y
    return _LAND


def greenery_of(tile):
    path = os.path.join(DETAIL, 'greenery', f'{tile[0]}_{tile[1]}.json')
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else None


class Yards:
    def __init__(self, R, town, G, tile, houses, ground):
        self.R, self.town, self.G, self.tile, self.ground = R, town, G, tile, ground
        self.kinds = town['kinds']
        self.meta = json.load(open(os.path.join(ds.ROOT, 'web', 'public', 'trees', 'trees.json'), encoding='utf-8'))['kinds']
        L = land()
        x0, z0, x1, z1 = self.rect = R.rect
        hit = lambda r, pad: min(p[0] for p in r) < x1 + pad and max(p[0] for p in r) > x0 - pad and min(p[1] for p in r) < z1 + pad and max(p[1] for p in r) > z0 - pad
        self.plots = {c: p for c, p in sorted(L['plots'].items()) if hit(p['ring'], 8)}
        self.yards = {c: L['yards'][c] for c in self.plots if c in L['yards']}
        self.houses = {h for c in self.yards for h in self.plots[c]['houses']}
        self.built = [(np.asarray(h, np.float64), ring_segs(h)) for h in houses if len(h) > 2]
        self.green = greenery_of(tile)
        self.panels, self.posts, self.runs, self.trunks = [], {}, [], []
        self._plan()

    # ------------------------------------------------------------------------- the plan of the fences

    def _plan(self):
        """All panels and posts of the borders of these plots; the same in each tile that sees them."""
        L = land()
        rows = {}
        for c, y in self.yards.items():
            for f in y.get('fences') or []:
                if f['id'] in L['borders']:
                    key = (bool(f.get('inferred')), c)               # what a photo shows wins, then the lower code
                    if f['id'] not in rows or key < rows[f['id']][0]:
                        rows[f['id']] = (key, f)
        rows = {k: f for k, (_, f) in sorted(rows.items()) if f['type'] != 'none'}
        if not rows:
            return
        P = np.array([p for k in rows for p in L['borders'][k]['line']])
        box = (*P.min(0), *P.max(0))
        self.ways = [Way(r) for r in near(self.town['roads'], box, 14)]
        self.rails = [np.asarray(r['pts'], np.float64) for r in near(self.town['rails'], box, 14)]
        self.walls = [(np.asarray(b['pts'], np.float64), ring_segs(b['pts'])) for b in near([b for b in self.town['buildings'] if len(b['pts']) > 2], box, 3)]
        self.hedges = []
        # the corners of all borders there: those nearer than 0.5 m are one corner (the first in the order of x, z)
        lo, hi = P.min(0) - 2, P.max(0) + 2
        N = sorted({(float(p[0]), float(p[1])) for b in L['borders'].values() for p in b['line'] if lo[0] < p[0] < hi[0] and lo[1] < p[1] < hi[1]})
        moved, heads = {}, []
        for p in N:
            head = next((h for h in heads if abs(h[0] - p[0]) < 0.5 and math.dist(h, p) < 0.5), None)
            if head is None:
                heads.append(p)
                moved[p] = self._off_road(np.array(p))
            else:
                moved[p] = moved[head]

        def corner(p):
            return moved[(float(p[0]), float(p[1]))]
        for k, f in rows.items():
            b = L['borders'][k]
            line = [corner(p) for p in b['line']]
            line = [p for q, p in enumerate(line) if q == 0 or np.hypot(*(p - line[q - 1])) > 0.05]
            if len(line) > 1:
                self._border(k, b, f, line)

    def _off_road(self, p):
        """A corner of the cadastre that lies in the edge of a road moves out of it, by 0.4 m at most."""
        for _ in range(2):
            for w in self.ways:
                if w.cls == 'path':
                    continue
                o, s = (float(v[0]) for v in w.project(p[:1], p[1:2]))
                lack = w.half * 1.04 + ROAD_GAP + 0.05 - abs(o)
                if 0 < lack <= NUDGE and 0 < s < w.L:
                    _, _, ux, uz = w.at(s)
                    p = p + np.array([-uz, ux]) * math.copysign(lack, o or 1)
        return p

    def blocked(self, P, u):
        """Where no fence can stand, points P of a line with the direction u: buildings, carriageways, rails, foot ways that cross."""
        bad = np.zeros(len(P), bool)
        for H, (A, B) in self.walls:
            m = np.nonzero((P > H.min(0) - WALL_GAP).all(1) & (P < H.max(0) + WALL_GAP).all(1))[0]
            if len(m):
                bad[m] |= in_poly(H.tolist(), P[m, 0], P[m, 1]) | (seg_dist(P[m], A, B) < WALL_GAP)
        for w in self.ways:
            m = np.nonzero((P > np.array(w.box[:2]) - w.half - 1).all(1) & (P < np.array(w.box[2:]) + w.half + 1).all(1))[0]
            if not len(m):
                continue
            o, s = w.project(P[m, 0], P[m, 1])
            on = (np.abs(o) < w.half * (1.04 if w.cls != 'path' else 1.0) + (ROAD_GAP if w.cls != 'path' else 0.1)) & (s > 0) & (s < w.L)
            if w.cls == 'path' and on.any():
                k = np.clip(np.searchsorted(w.S, s, side='right') - 1, 0, len(w.U) - 1)
                on &= np.abs(w.U[k] @ u) < 0.87                     # one along the fence is no gap
            bad[m] |= on
        for r in self.rails:
            bad |= seg_dist(P, r[:-1], r[1:]) < 2.6
        return bad

    def _border(self, k, b, f, line):
        """The fence of one border: free stretches between the obstacles, the gate and the wicket, cut into panels."""
        seg = [(p, q, float(np.hypot(*(q - p)))) for p, q in zip(line, line[1:])]
        ends = np.concatenate([[0.0], np.cumsum([s[2] for s in seg])])
        total = float(ends[-1])
        flip = self._flip(b, line)
        kind = f['type']
        look = dict(kind=kind, h=float(np.clip(f.get('h') or KINDS.get(kind, (1.5,))[0], 0.5, 2.6)), colour=f.get('colour') or '#8d8678', border=k, flip=flip)
        # the openings on the segment of their middle: [from, to, what]
        holes = []
        for what, wide in (('gate', GATE), ('wicket', WICKET)):
            if f.get(what) is None:
                continue
            at = float(f[what]) * total
            q = int(np.clip(np.searchsorted(ends, at, side='right') - 1, 0, len(seg) - 1))
            lo, hi = float(ends[q]) + 0.05, float(ends[q + 1]) - 0.05
            wide = min(wide, hi - lo)
            if wide < 0.8:
                continue
            a = min(max(at - wide / 2, lo), hi - wide)
            for c, d, _ in holes:                                     # the wicket beside the gate
                if a < d + 0.05 and a + wide > c - 0.05:
                    a = d + 0.05 if d + 0.05 + wide <= hi else c - 0.05 - wide
            if a >= lo - 1e-6:
                holes.append((a, a + wide, what))
        if f.get('gap'):
            g0, g1 = sorted(float(v) * total for v in f['gap'])
            holes.append((g0, g1, None))
        for q, (p0, p1, ln) in enumerate(seg):
            u = (p1 - p0) / ln
            s = np.linspace(0, ln, max(2, int(ln / 0.1) + 1))
            P = p0 + u * s[:, None]
            bad = self.blocked(P, u)
            for a, d, what in holes:
                a, d = a - ends[q], d - ends[q]
                if d <= 0 or a >= ln:
                    continue
                m = (s > a + 1e-6) & (s < d - 1e-6)
                if what and not bad[m].any():
                    self._part(what, p0 + u * max(a, 0), p0 + u * min(d, ln), look if kind != 'hedge' else {**look, 'kind': 'picket', 'h': min(look['h'], 1.4)})
                bad |= m
            free = ~bad
            for run in np.split(np.arange(len(s)), np.nonzero(np.diff(free.astype(int)))[0] + 1):
                if not free[run[0]]:
                    continue
                a, d = float(s[run[0]]), float(s[run[-1]])
                # the exact edge of an opening, not the next sample
                for c, e, _ in holes:
                    c, e = c - ends[q], e - ends[q]
                    a, d = (e if abs(a - e) < 0.11 else a), (c if abs(d - c) < 0.11 else d)
                a, d = max(a, 0.0), min(d, ln)
                if d - a < 0.45:
                    continue
                self.runs.append((p0 + u * a, p0 + u * d, k))
                if kind == 'hedge':
                    self.hedges.append(dict(line=[p0 + u * a, p0 + u * d], h=look['h'], w=float(np.clip(look['h'] * 0.6, 0.5, 1.2)), kind='hedge'))
                    continue
                n = max(1, int(math.ceil((d - a) / PANEL - 0.12)))
                T = np.linspace(a, d, n + 1)
                for c, e in zip(T, T[1:]):
                    self._part('panel', p0 + u * c, p0 + u * e, look)

    def _flip(self, b, line):
        """The posts and the rails stand on the side of plot a (the yard behind a street fence)."""
        p, q = line[0], line[1]
        m, u = (p + q) / 2, (q - p) / np.hypot(*(q - p))
        ring = land()['plots'].get(b['a'], {}).get('ring')
        if not ring:
            return False
        t = m + np.array([-u[1], u[0]]) * 0.6                          # +z of a part with the yaw of the line
        return not bool(in_poly(ring, t[:1], t[1:2])[0])

    def _part(self, what, a, b, look):
        """A panel, a gate or a wicket from a to b, and its two posts. A second fence on the same line is left out."""
        m, ln = (a + b) / 2, float(np.hypot(*(b - a)))
        u = (b - a) / ln
        for q in self.panels:
            if np.hypot(*(q['m'] - m)) < (q['ln'] + ln) / 2 and abs(q['u'] @ u) > 0.97:
                o = q['m'] - m
                if abs(o[0] * u[1] - o[1] * u[0]) < 0.30 and abs(o @ u) < (q['ln'] + ln) / 2 - 0.15:
                    return
        if look['flip']:
            a, b, u = b, a, -u
        self.panels.append(dict(what=what, a=a, b=b, m=m, u=u, ln=ln, **look))
        for p in (a, b):
            for key, old in self.posts.items():
                if math.hypot(key[0] - p[0], key[1] - p[1]) < 0.16:
                    if (KINDS[look['kind']][1], look['h']) > (KINDS[old['kind']][1], old['h']):
                        old.update(kind=look['kind'], colour=look['colour'], u=u)
                    old['h'] = max(old['h'], look['h'])
                    break
            else:
                self.posts[(float(p[0]), float(p[1]))] = dict(kind=look['kind'], h=look['h'], colour=look['colour'], u=u)

    # ------------------------------------------------------------------------- the fences in the tile

    def mine(self, p):
        x0, z0, x1, z1 = self.rect
        return x0 <= p[0] < x1 and z0 <= p[1] < z1

    def height(self, P):
        """The ground; a point beyond the edge of the tile gets the height at the edge."""
        x0, z0, x1, z1 = self.rect
        P = np.asarray(P, np.float64).reshape(-1, 2)
        return self.G.height(np.clip(P[:, 0], x0 + 0.01, x1 - 0.01), np.clip(P[:, 1], z0 + 0.01, z1 - 0.01))

    def _clear_of_houses(self, q):
        """A panel ends before the walls that this tile really builds (porches, sheds): (a, b) or None."""
        T = np.linspace(0, 1, max(3, int(q['ln'] / 0.1) + 1))
        P = q['a'] + (q['b'] - q['a']) * T[:, None]
        bad = np.zeros(len(P), bool)
        for H, (A, B) in self.built:
            m = np.nonzero((P > H.min(0) - 0.3).all(1) & (P < H.max(0) + 0.3).all(1))[0]
            if len(m):
                bad[m] |= in_poly(H.tolist(), P[m, 0], P[m, 1]) | (seg_dist(P[m], A, B) < 0.14)
        if not bad.any():
            return q['a'], q['b']
        runs = [r for r in np.split(np.arange(len(T)), np.nonzero(np.diff(bad.astype(int)))[0] + 1) if not bad[r[0]]]
        r = max(runs, key=len, default=[0])
        return (P[r[0]], P[r[-1]]) if len(r) > 4 and q['what'] == 'panel' else None

    @staticmethod
    def tint(kind, colour):
        """The colour of the instance: it multiplies the picture, whose mean goes out of it."""
        if kind == 'concrete':
            return WHITE
        mean = ds.mean_of(METAL if kind in ('sheet', 'chainlink') else CONCRETE if kind == 'wall' else WOOD)
        return tuple(round(float(min(3.0, v / 0.9 / m)), 3) for v, m in zip(lin(colour), mean))

    def fences(self, keep, inst, col):
        """The panels and posts of this tile."""
        self.drawn = []
        gone = set()
        for q in self.panels:
            if not self.mine(q['m']):
                continue
            ends = self._clear_of_houses(q)
            if ends is None:
                gone.add(id(q))
                continue
            a, b = ends
            cut = np.hypot(*(a - q['a'])) > 0.01, np.hypot(*(b - q['b'])) > 0.01
            ln = float(np.hypot(*(b - a)))
            T = np.linspace(0, 1, 13)
            y = self.height(a + (b - a) * T[:, None])
            line = y[0] + (y[-1] - y[0]) * T
            down = min(0.0, float((y - line).min()) + 0.08) if q['kind'] != 'wire' else 0.0        # no hole under the fence: it goes down into the hollow
            h0 = KINDS[q['kind']][0]
            wide = {'panel': PANEL, 'gate': GATE, 'wicket': WICKET}[q['what']]
            yaw = math.atan2(-q['u'][1], q['u'][0])
            name = {'panel': 'yf', 'gate': 'yg', 'wicket': 'yw'}[q['what']] + '_' + q['kind']
            open_ = q['what'] == 'wicket'
            shear = (y[-1] - y[0]) / ln
            inst.setdefault(name, []).append([round(float(a[0]), 3), round(float(y[0] + down), 3), round(float(a[1]), 3), round(yaw - (1.35 if open_ else 0.0), 4), 1.0,
                                              round(ln / wide, 4), round(q['h'] / h0, 3), 1.0, 0.0 if open_ else round(float(shear), 4), *self.tint(q['kind'], q['colour'])])
            for p, k in ((a, 0), (b, 1)):
                if cut[k]:                                             # a new end before a wall
                    self.posts.setdefault((float(p[0]), float(p[1])), dict(kind=q['kind'], h=q['h'], colour=q['colour'], u=q['u']))
            self.drawn.append((a, b, q))
            keep.lines.append((tuple(a), tuple(b), (-1, q['border'])))        # -1: no road
            if not open_:
                t = 0.06 if q['kind'] in ('wire', 'rail', 'chainlink') else 0.09
                wall(col, a, b, y[0] + down - 0.3, y[-1] + down - 0.3, q['h'] + 0.3, t)
        ends = np.array([p for a, b, q in self.drawn for p in (a, b)]).reshape(-1, 2)
        for (x, z), p in self.posts.items():
            if not self.mine((x, z)) or keep.house(np.array([[x, z]]), 0.05)[0]:
                continue
            if not self._used(x, z, ends):
                continue
            y = float(self.height([x, z])[0])
            yaw = math.atan2(-p['u'][1], p['u'][0])
            tint = self.tint(p['kind'], p['colour']) if p['kind'] in ('picket', 'rail', 'wall') else WHITE
            inst.setdefault(f"yp_{p['kind']}", []).append([round(x, 3), round(y, 3), round(z, 3), round(yaw, 4), 1.0, 1.0, round(p['h'] / KINDS[p['kind']][0], 3), 1.0, 0.0, *tint])
            keep.points.append((x, z, 0.1))
            keep.posts.append((x, z))

    def _used(self, x, z, ends):
        """A post stands where a panel ends, in this tile or beyond its edge."""
        if len(ends) and np.hypot(ends[:, 0] - x, ends[:, 1] - z).min() < 0.17:
            return True
        return any(not self.mine(q['m']) and min(np.hypot(*(q['a'] - (x, z))), np.hypot(*(q['b'] - (x, z)))) < 0.17 for q in self.panels)

    # ------------------------------------------------------------------------- the greenery

    def in_plots(self, P, pad=0.0):
        out = np.zeros(len(P), bool)
        for p in self.plots.values():
            H = np.asarray(p['ring'], np.float64)
            m = np.nonzero(~out & (P > H.min(0) - pad).all(1) & (P < H.max(0) + pad).all(1))[0]
            if len(m):
                out[m] |= in_poly(H.tolist(), P[m, 0], P[m, 1]) | ((seg_dist(P[m], *ring_segs(H)) < pad) if pad else False)
        return out

    def zone(self, P):
        """Where the measured plants replace the random ones: the plots with 6 m round them, 10 m beside the roads; no forest."""
        out = self.in_plots(P, 6.0)
        for w in self.R.ways:
            if w.cls in ('path', 'track'):
                continue
            m = np.nonzero(~out)[0]
            o, s = w.project(P[m, 0], P[m, 1])
            out[m] |= (np.abs(o) < w.half + 10) & (s > 0) & (s < w.L)
        inside = self.in_plots(P)
        for f in self.town['forest']:
            ring = np.asarray(f['rings'][0], np.float64)
            m = np.nonzero(out & ~inside & (P > ring.min(0)).all(1) & (P < ring.max(0)).all(1))[0]
            if len(m):
                out[m] &= ~in_poly(ring.tolist(), P[m, 0], P[m, 1])
        return out

    def species(self, kind, h, r, key, garden):
        """The kind of trees.js for a plant of this height and crown. kind: a name of the yard file or None."""
        q, slim = h01(key, 'kind'), r / max(h, 0.1)
        pick = lambda *rows: next(n for n, p in rows if q < p)
        if kind is None:
            if h < 2.6:
                kind = pick(('shrub', 0.45), ('currant', 0.70), ('lilac', 1.01)) if garden else pick(('shrub', 0.8), ('lilac', 1.01))
            elif h < 6.5:
                kind = ('thuja' if q < 0.5 else 'spruce') if slim < 0.17 else pick(('apple', 0.62), ('rowan', 0.80), ('lilac', 1.01)) if garden else pick(('rowan', 0.4), ('shrub', 0.6), ('broadleaf', 1.01))
            elif h < 11:
                kind = pick(('spruce', 0.4), ('birch', 1.01)) if slim < 0.22 else pick(('broadleaf', 0.45), ('apple', 0.60), ('maple', 0.80), ('birch', 1.01))
            else:
                kind = pick(('birch', 0.5), ('spruce', 0.85), ('broadleaf', 1.01)) if slim < 0.20 else pick(('birch', 0.40), ('linden', 0.68), ('maple', 0.85), ('broadleaf', 1.01))
        return {'apple': 'cherry', 'thuja': 'spruce', 'currant': 'briar', 'flowers': 'wormwood', 'vine': 'briar',
                'conifer': 'pinelet', 'pine': 'pine' if h > 7 else 'pinelet', 'willow': 'willow' if h > 6 else 'sallow',
                'shrub': 'buckthorn' if q < 0.5 or h < 1.3 else 'sallow',
                'broadleaf': 'aspen' if slim < 0.24 else 'boxelder' if h < 10 else 'maple'}.get(kind, kind)

    def plant(self, trees, x, z, h, r, kind, key, garden=True, wide=None):
        name = self.species(kind, h, r, key, garden)
        m = self.meta[name]
        s = h / m['h']
        width = float(np.clip((r if wide is None else wide) / (m['w'] / 2 * s), 0.45, 1.9))
        y = float(self.height([x, z])[0])
        lean = 0.05 * (h01(key, 'lx') - 0.5), 0.05 * (h01(key, 'lz') - 0.5)
        trees.append([self.kinds.index(name), round(x, 2), round(y - 0.06, 2), round(z, 2), round(6.283 * h01(key, 'yaw'), 2), round(s, 3), round(lean[0], 3), round(lean[1], 3), round(width, 2), 1.0])
        self.trunks.append((x, z, m['trunk'] * s * width, h))

    def _place(self, x, z, h, r, keep, lines):
        """The foot of a measured plant: out of walls, fences and carriageways by up to 0.9 m; None: it is no plant there."""
        p = np.array([x, z], np.float64)
        foot = 0.30 if h < 2.6 else 0.42
        for _ in range(4):
            move = np.zeros(2)
            for H, (A, B) in self.built:
                if (p > H.min(0) - 1).all() and (p < H.max(0) + 1).all():
                    d, c = _nearest(p, A, B)
                    if in_poly(H.tolist(), p[:1], p[1:2])[0]:
                        move += (c - p) / max(d, 1e-6) * (d + foot)
                    elif d < foot:
                        move += (p - c) / max(d, 1e-6) * (foot - d)
            if len(lines[0]):
                d, c = _nearest(p, *lines)
                if d < foot:
                    move += (p - c) / d * (foot - d) if d > 1e-3 else np.array([foot, 0.0])
            for w in self.R.ways:
                if w.cls == 'path':
                    continue
                o, s = (float(v[0]) for v in w.project(p[:1], p[1:2]))
                lack = w.half * 1.04 + 0.45 - abs(o)
                if lack > 0 and 0 < s < w.L:
                    _, _, ux, uz = w.at(s)
                    move += np.array([-uz, ux]) * math.copysign(lack, o or 1)
            for a, b, half in self.ways_in:                                 # a gate, a path, a drive
                d, c = _nearest(p, a[None], b[None])
                if d < half + 0.15:
                    n = (p - c) / d if d > 1e-3 else np.array([-(b - a)[1], (b - a)[0]]) / max(np.hypot(*(b - a)), 1e-6)
                    move += n * (half + 0.15 - d)
            for q in keep.points:
                d = math.hypot(p[0] - q[0], p[1] - q[1])
                if d < q[2] + 0.2:
                    move += (p - q[:2]) / max(d, 1e-3) * (q[2] + 0.2 - d) if d > 1e-3 else np.array([0.3, 0.0])
            if not move.any():
                break
            p = p + move * 1.02
        if np.hypot(*(p - (x, z))) > 0.9 or not self.mine(p) or self._bad_foot(p, foot - 0.08, lines):
            return None
        return float(p[0]), float(p[1])

    def _bad_foot(self, p, gap, lines):
        P = np.array([p])
        for H, (A, B) in self.built:
            if (p > H.min(0) - 1).all() and (p < H.max(0) + 1).all() and (in_poly(H.tolist(), P[:, 0], P[:, 1])[0] or seg_dist(P, A, B)[0] < gap):
                return True
        return len(lines[0]) and seg_dist(P, *lines)[0] < gap or ds._on_road(self.R, P)[0] or self.R.rail_dist(P)[0] < 2.6

    def greenery(self, keep, trees, clear, col):
        """The measured plants of the tile, the hedges; the random trees of the base tile in their zone go."""
        if self.green is None and not self.yards:
            return
        x0, z0, x1, z1 = self.rect
        base = self.ground.get('trees') or []
        if self.green is not None and base:
            P = np.array([[t[1], t[3]] for t in base])
            for x, z in P[self.zone(P)].tolist():
                clear.append([round(x - 0.1, 2), round(z - 0.1, 2), round(x + 0.1, 2), round(z + 0.1, 2)])
        L = [ln for ln in keep.lines]
        lines = (np.array([ln[0] for ln in L]).reshape(-1, 2), np.array([ln[1] for ln in L]).reshape(-1, 2))
        self.ways_in = [(np.array(p, np.float64), np.array(q, np.float64), ln['w'] / 2) for y in self.yards.values() for ln in y.get('lines') or [] for p, q in zip(ln['pts'], ln['pts'][1:])]
        for a, b, q in getattr(self, 'drawn', []):
            if q['what'] != 'panel':
                n = np.array([-q['u'][1], q['u'][0]])
                self.ways_in.append(((a + b) / 2 - 2.0 * n, (a + b) / 2 + 2.0 * n, q['ln'] / 2))
        # what the yard files say about their plots goes before the scan
        named, drop, own, rows = [], [], np.zeros((0, 2)), []
        for c, y in self.yards.items():
            named += [(t['x'], t['z'], t['h'], t['r'], t['kind']) for t in y.get('trees') or []]
            drop += y.get('drop') or []
            self.hedges = getattr(self, 'hedges', []) + [dict(line=[np.array(p, np.float64) for p in h['line']], h=h['h'], w=h['w'], kind=h['kind']) for h in y.get('hedges') or []]
        g = self.green or dict(trees=[], shrubs=[], hedges=[])
        self.hedges = getattr(self, 'hedges', []) + [dict(line=[np.array(p, np.float64) for p in h['line']], h=h['h'], w=h['w'], kind=None) for h in g['hedges']]
        scan = [(*t[:4], None, 0) for t in g['trees']] + [(*t[:4], None, 1) for t in g['shrubs']]
        rows = [(*t, 0) for t in named if self.mine(t[:2])] + [t for t in scan if self.mine(t[:2])]
        if not rows and not self.hedges:
            return
        done = []
        N = np.array([t[:2] for t in named]).reshape(-1, 2)
        D = np.array(drop).reshape(-1, 2)
        P = np.array([t[:2] for t in rows]).reshape(-1, 2)
        zone, garden = (self.zone(P), self.in_plots(P)) if len(P) else (np.zeros(0, bool), np.zeros(0, bool))
        H = [(h['line'][q], h['line'][q + 1]) for h in self.hedges for q in range(len(h['line']) - 1)]
        for k, (x, z, h, r, kind, bush) in enumerate(rows):
            if kind is None:
                if not zone[k] or len(D) and np.hypot(D[:, 0] - x, D[:, 1] - z).min() < 0.6 or len(N) and np.hypot(N[:, 0] - x, N[:, 1] - z).min() < 0.8:
                    continue
                # the scan sees a fence as a row of low narrow bushes
                if bush and r < 0.8 and len(lines[0]) and seg_dist(np.array([[x, z]]), *lines)[0] < 0.35:
                    continue
                if H and h < 3 and seg_dist(np.array([[x, z]]), np.array([a for a, _ in H]), np.array([b for _, b in H]))[0] < 0.5:
                    continue
            if h < 0.35:
                continue
            at = self._place(x, z, h, r, keep, lines)
            if at is None or any(math.hypot(at[0] - a, at[1] - b) < (0.5 if bush else 0.9) for a, b in done if abs(at[0] - a) < 1):
                continue
            done.append(at)
            self.plant(trees, *at, h, r, kind, (round(x, 1), round(z, 1)), bool(garden[k]))
        for k, h in enumerate(self.hedges):
            self._hedge(h, trees, keep, col)
        for x, z, r, h in self.trunks:
            keep.points.append((x, z, 0.25))

    def _hedge(self, h, trees, keep, col):
        """A closed row of bushes, two crowns in each other's half."""
        kind = {'thuja': 'thuja', 'lilac': 'lilac', None: 'shrub'}.get(h['kind'], 'hedge')
        for a, b in zip(h['line'], h['line'][1:]):
            ln = float(np.hypot(*(b - a)))
            if ln < 0.3:
                continue
            n = max(1, int(math.ceil(ln / float(np.clip(h['w'] * 0.75, 0.45, 1.1)))))
            for q in range(n):
                p = a + (b - a) * (q + 0.5) / n
                if not self.mine(p) or any(self._inside(p, H, A, B) for H, (A, B) in self.built) or ds._on_road(self.R, np.array([p]))[0]:
                    continue
                key = (round(float(p[0]), 1), round(float(p[1]), 1), 'hedge')
                high = h['h'] * (0.92 + 0.16 * h01(key, 'h'))
                name = {'hedge': 'buckthorn', 'shrub': 'buckthorn'}.get(kind, kind)
                m = self.meta[{'thuja': 'spruce'}.get(name, name)]
                s = high / m['h']
                self.plant(trees, float(p[0]), float(p[1]), high, h['w'] / 2, name if name in ('thuja', 'lilac') else 'buckthorn', key, wide=max(h['w'], ln / n * 1.35) / 2)
                self.trunks.pop()
            m = (a + b) / 2
            if self.mine(m):
                y = self.height([a, b])
                wall(col, a, b, y[0] - 0.2, y[1] - 0.2, 0.8 * h['h'] + 0.2, 0.3 * h['w'])

    @staticmethod
    def _inside(p, H, A, B):
        return (p > H.min(0) - 0.4).all() and (p < H.max(0) + 0.4).all() and (bool(in_poly(H.tolist(), p[:1], p[1:2])[0]) or seg_dist(p[None], A, B)[0] < 0.25)

    # ------------------------------------------------------------------------- the check

    def check(self, inst, trees):
        """Errors of the yards: a hole in a planned fence, one across a house or a road, doubled panels, plants in walls."""
        err = []
        D = getattr(self, 'drawn', [])
        if D:
            A, B = np.array([d[0] for d in D]), np.array([d[1] for d in D])
            S = []
            for a, b, k in self.runs:
                n = max(2, int(np.hypot(*(b - a)) / 0.25))
                S += [p for p in (a + (b - a) * t for t in (np.arange(n) + 0.5) / n) if self.mine(p)]
            x0, z0, x1, z1 = self.rect
            S = np.array(S).reshape(-1, 2)
            hedge = np.array([(h['line'][0], h['line'][1]) for h in self.hedges]).reshape(-1, 2, 2) if self.hedges else np.zeros((0, 2, 2))
            inner = (S > (x0 + 1.4, z0 + 1.4)).all(1) & (S < (x1 - 1.4, z1 - 1.4)).all(1)      # a panel at the edge can belong to the next tile
            S = S[inner]
            d = np.minimum(seg_dist(S, A, B), seg_dist(S, hedge[:, 0], hedge[:, 1]) if len(hedge) else np.inf)
            near_ = np.zeros(len(S), bool)
            for H, (a, b) in self.built:
                m = np.nonzero((S > H.min(0) - 0.6).all(1) & (S < H.max(0) + 0.6).all(1))[0]
                if len(m):
                    near_[m] |= in_poly(H.tolist(), S[m, 0], S[m, 1]) | (seg_dist(S[m], a, b) < 0.55)
            hole = (d > 0.31) & ~near_
            if hole.any():
                err.append(f'yards: {0.25 * hole.sum():.1f} m of planned fence are missing, e.g. at {S[hole][0].round(1).tolist()}')
            P = np.concatenate([a + (b - a) * np.linspace(0.02, 0.98, 14)[:, None] for a, b, _ in D])
            own = np.repeat(np.arange(len(D)), 14)
            for what, bad in (('in a house', _in_house(self.built, P, 0.05)), ('on a road', ds._on_road(self.R, P))):
                if bad.any():
                    err.append(f'yards: {len(set(own[bad].tolist()))} panels {what}, e.g. border {D[own[bad][0]][2]["border"]} at {P[bad][0].round(1).tolist()}')
            twice = []
            for i in range(len(D)):
                m = (A[i] + B[i]) / 2
                near_ = np.nonzero(seg_dist((A + B) / 2, A[i][None], B[i][None]) < 0.25)[0]
                for j in near_[near_ > i].tolist():
                    if abs(D[i][2]['u'] @ D[j][2]['u']) > 0.97:
                        twice.append(m.round(1).tolist())
            if twice:
                err.append(f'yards: {len(twice)} doubled panels, e.g. at {twice[0]}')
            # the ground under each panel: no hole above 15 cm
            high = []
            for name, rows in inst.items():
                if name.startswith('yf_') and name != 'yf_wire':
                    for r in rows:
                        T = np.linspace(0, r[5] * PANEL, 13)
                        x, z, y = r[0] + math.cos(r[3]) * T, r[2] - math.sin(r[3]) * T, r[1] + r[8] * T
                        gap = float(np.nanmax(y - self.height(np.stack([x, z], 1))))
                        if gap > 0.10:                               # and 5 cm of air under the boards
                            high.append((gap, [round(r[0], 1), round(r[2], 1)]))
            if high:
                err.append(f'yards: {len(high)} panels with a hole of up to {max(high)[0] + 0.05:.2f} m under them, e.g. at {max(high)[1]}')
        if self.trunks:
            P = np.array([t[:2] for t in self.trunks])
            r = np.array([t[2] for t in self.trunks])
            bad = _in_house(self.built, P, 0.05) | ds._on_road(self.R, P)
            if D:
                bad |= seg_dist(P, A, B) < np.minimum(r, 0.3) + 0.03
            if bad.any():
                err.append(f'yards: {int(bad.sum())} trunks in a wall, a fence or a road, e.g. at {P[bad][0].round(1).tolist()}')
        return err


def _in_house(built, P, gap):
    bad = np.zeros(len(P), bool)
    for H, (A, B) in built:
        m = np.nonzero((P > H.min(0) - gap).all(1) & (P < H.max(0) + gap).all(1))[0]
        if len(m):
            bad[m] |= in_poly(H.tolist(), P[m, 0], P[m, 1]) | (seg_dist(P[m], A, B) < gap)
    return bad


def _nearest(p, A, B):
    """(distance, point) of the nearest of the segments."""
    D = B - A
    t = np.clip(((p - A) * D).sum(1) / np.maximum((D * D).sum(1), 1e-12), 0, 1)
    C = A + D * t[:, None]
    d = np.hypot(*(C - p).T)
    k = int(d.argmin())
    return float(d[k]), C[k]


def wall(col, a, b, ya, yb, h, t):
    """An invisible wall from a to b, 2 t thick, with the slope of the ground."""
    u = (b - a) / max(np.hypot(*(b - a)), 1e-9)
    n = np.array([-u[1], u[0]]) * t
    c = [(p[0] + s * n[0], y, p[1] + s * n[1]) for p, y in ((a, ya), (b, yb)) for s in (-1, 1)]
    top = [(x, y + h, z) for x, y, z in c]
    f = lambda *q: col.quad([(c + top)[k] for k in q], METAL, WHITE)
    f(0, 2, 6, 4)
    f(3, 1, 5, 7)
    f(1, 0, 4, 5)
    f(2, 3, 7, 6)
    f(4, 6, 7, 5)
