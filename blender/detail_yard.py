"""The yards of a tile: the fences on the borders of the cadastre and the measured trees and bushes.

Data: data/detail/plots.json (borders that two neighbours share), data/detail/yards/<plot>.json (YARD in
tools/street/schema.py), data/detail/greenery/<i>_<j>.json (laser scan).

A fence is planned border by border from data that every tile sees (cadastre, roads), never from what one tile builds: so
the two tiles beside an edge find the same panels, and each draws those whose middle lies in it.
"""
import glob
import heapq
import json
import math
import os

import numpy as np

import detail_mill as mill
import detail_street as ds
import detail_yard_props as props
from detail_pave import measured
from detail_street import CONCRETE, METAL, WIRE, WOOD, Shape, Way, h01, in_poly, lin, near, noise, ring_segs, seg_dist, smooth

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
    for name, build in props.PARTS.items():
        g = Shape()
        build(g)
        g.emit(f'inst_{name}', add)


# ============================================================================= the data

_LAND = {}
front_doors = None            # build_detail.py puts its function here: house -> [(foot, door way, porches)] of the outside doors of a
                             # house one can enter: where one stands before the steps, the points from there to the door, the outlines of all its steps
built_rings = None            # and here: house -> the rings of its walls as it is built
AJAR = 1.35                                                              # rad: how far a wicket stands open (`AJAR` of the game)
HAND_MADE = ((1090, -470, 1290, -250), (1650, -20, 2300, 455))        # the sands and the lake: their plants are in the base tiles
OPENING = {'brick_posts': 1.55, 'wall': 1.5, 'concrete': 1.35}         # m from post to post of a wicket, else 1.25: a body is 0.7 m wide, and nobody aims well
BODY = 0.35
STEP, FLIGHT = 0.14, 0.22    # m: the player of the game stops at a higher edge (measured); he gets over the front of a flight of steps
EASE = 0.10                  # m of room on each side of a body, else the player gets stuck at a post


def land():
    """plots.json and all yard files, once."""
    if not _LAND:
        path = os.path.join(DETAIL, 'plots.json')
        d = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else dict(plots={}, borders=[])
        more = json.load(open(os.path.join(DETAIL, 'plots_hand.json'), encoding='utf-8'))          # land that plots.py does not write: the yard of the mill
        d = dict(plots={**d['plots'], **more['plots']}, borders=d['borders'] + more['borders'])
        _LAND.update(plots=d['plots'], borders={b['id']: b for b in d['borders']}, yards={})
        for p in sorted(glob.glob(os.path.join(os.environ.get('K16_YARDS') or os.path.join(DETAIL, 'yards'), '*.json'))):          # K16_YARDS: test data
            y = json.load(open(p, encoding='utf-8'))
            _LAND['yards'][y['plot']] = y
        hand = os.path.join(DETAIL, 'fences_hand.json')                 # fences on land that is no plot: read by a person in the photos
        rows = json.load(open(hand, encoding='utf-8')) if os.path.exists(hand) else []
        _LAND['borders'].update({f['id']: dict(id=f['id'], line=f['line'], a=f.get('plot'), b=None, kind='street') for f in rows})
        _LAND['hand'] = [{**dict(gate=None, wicket=None, gap=None, inferred=False), **{k: v for k, v in f.items() if k not in ('line', 'why', 'plot')}} for f in rows]
        for p in sorted(glob.glob(os.path.join(DETAIL, 'gardens', '*.json'))):          # the plots that no photo shows, by rule (tools/street/gardens.py)
            g = json.load(open(p, encoding='utf-8'))
            _LAND['plots'].update({c: q for c, q in g['plots'].items() if c not in _LAND['plots']})
            _LAND['borders'].update({b['id']: b for b in g['borders']})
            _LAND['yards'].update({y['plot']: y for y in g['yards'] if y['plot'] not in _LAND['yards']})
        _LAND['glass'] = _greenhouses(_LAND['yards'])
    return _LAND


def fence_lines():
    """(A, B): the segments of all borders with a fence."""
    L = land()
    if 'lines' not in L:
        on = {f['id'] for q in (*(y.get('fences') or [] for y in L['yards'].values()), L['hand']) for f in q if f['type'] != 'none' and f['id'] in L['borders']}
        S = np.array([s for k in sorted(on) for s in zip(L['borders'][k]['line'], L['borders'][k]['line'][1:])], np.float64).reshape(-1, 2, 2)
        L['lines'] = S[:, 0], S[:, 1]
    return L['lines']


def over_road(P):
    """The points at a fence whose gate stands on the drive itself (`over` in fences_hand.json)."""
    L = land()
    on = np.zeros(len(P), bool)
    for f in L['hand']:
        if f.get('over'):
            line = np.array(L['borders'][f['id']]['line'], np.float64)
            on |= seg_dist(P, line[:-1], line[1:]) < 0.4
    return on


def _greenhouses(yards):
    """{building: its thing}: an outbuilding of the cadastre in which a greenhouse was measured IS that greenhouse. It gets no
    walls (build_detail.py) and its placeholder goes; the thing takes over its rectangle."""
    glass = [(c, k, t) for c, y in yards.items() for k, t in enumerate(y.get('things') or []) if t['kind'] == 'greenhouse' and not t.get('inferred', True)]
    if not glass:
        return {}
    street = {i for b in json.load(open(os.path.join(DETAIL, 'blocks.json'), encoding='utf-8'))['blocks'] for i in b['houses']}
    B, out = [b for b in ds.Town.get()['buildings'] if b.get('rect') and b['id'] not in street], {}
    C = np.array([b['rect'][:2] for b in B])
    for c, k, t in glass:
        at = np.array([[t['x'], t['z']]], np.float64)
        for n in np.nonzero(np.hypot(*(C - at).T) < 25)[0].tolist():
            b = B[n]
            cx, cz, ang, ln, wd = b['rect']
            if b['id'] in out or not in_poly(b['pts'], at[:, 0], at[:, 1])[0] or any(max(p, q) > 2 * min(p, q) for p, q in zip(sorted((t['l'], t['w'])), sorted((ln, wd)))):
                continue
            t.update(x=cx, z=cz, yaw=-ang if ln >= wd else -ang + math.pi / 2, l=max(ln, wd), w=min(ln, wd), building=b['id'])
            out[b['id']] = t
            break
    return out


def greenery_of(tile):
    path = os.path.join(DETAIL, 'greenery', f'{tile[0]}_{tile[1]}.json')
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else None


class Yards:
    def __init__(self, R, town, tile, houses, ground):
        self.R, self.town, self.G, self.tile, self.ground = R, town, R.G, tile, ground
        self.kinds = town['kinds']
        self.meta = json.load(open(os.path.join(ds.ROOT, 'web', 'public', 'trees', 'trees.json'), encoding='utf-8'))['kinds']
        L = land()
        x0, z0, x1, z1 = self.rect = R.rect
        hit = lambda r, pad: min(p[0] for p in r) < x1 + pad and max(p[0] for p in r) > x0 - pad and min(p[1] for p in r) < z1 + pad and max(p[1] for p in r) > z0 - pad
        self.plots = {c: p for c, p in sorted(L['plots'].items()) if hit(p['ring'], 8)}
        self.yards = {c: L['yards'][c] for c in self.plots if c in L['yards']}
        self.houses = {h for c in self.yards for h in self.plots[c]['houses']}
        self.built = [(np.asarray(h, np.float64), ring_segs(h)) for h in houses if len(h) > 2]
        self.boxes = None                                             # of `built`, for `_free`
        self.green = greenery_of(tile)
        self.panels, self.posts, self.runs, self.trunks, self.roads_in, self.ways = [], {}, [], [], [], []
        self.reserved, self.shut, self.landings, self.free = [], [], [], []                 # the ways from the doors to the road, their segments
        self.beds, self.stuff, self.lost, self.seats, self.stand = [], [], [], [], []
        self._plan()
        self._beds()
        self._seats()
        for b in self.beds:                                              # the ground of a yard ends at the walls
            b.cuts = [(H, s) for H, s in self.built if (H.min(0) < b.hi).all() and (H.max(0) > b.lo).all()]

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
        x0, z0, x1, z1 = self.rect
        for f in L['hand']:
            if any(x0 - 60 < x < x1 + 60 and z0 - 60 < z < z1 + 60 for x, z in L['borders'][f['id']]['line']):
                rows[f['id']] = ((False, ''), f)
        rows = {k: f for k, (_, f) in sorted(rows.items()) if f['type'] != 'none'}
        if not rows:
            return
        P = np.array([p for k in rows for p in L['borders'][k]['line']])
        box = (*P.min(0), *P.max(0))
        self.ways = [Way(r) for r in near(self.town['roads'], box, 14)]
        self.rails = [np.asarray(r['pts'], np.float64) for r in near(self.town['rails'], box, 14)]
        self.walls = [(np.asarray(b['pts'], np.float64), ring_segs(b['pts'])) for b in near([b for b in self.town['buildings'] if len(b['pts']) > 2 and not b.get('gone')], box, 3)]
        self.hedges = []
        self.porches = [np.asarray(q, np.float64) for h in sorted({h for p in self.plots.values() for h in p['houses']}) for q in {tuple(map(tuple, q)) for d in front_doors(h) for q in d[2]}] if front_doors else []
        # the cadastre can have a part that the house does not get: with the steps of a door in it nobody finds a way out of that wall
        self.solid = self.walls
        if front_doors:
            own = {}
            for h in sorted({h for p in self.plots.values() for h in p['houses']}):
                ring = self.town['buildings'][h]['pts']
                if any(in_poly(ring, np.array([d[0][0]]), np.array([d[0][1]]))[0] for d in front_doors(h)):
                    own[tuple(map(tuple, ring))] = [(np.asarray(r, np.float64), ring_segs(r)) for r in built_rings(h)]
            if own:
                self.solid = [w for H, segs in self.walls for w in own.get(tuple(map(tuple, H.tolist())), [(H, segs)])]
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
        lay = []
        for k, f in rows.items():
            b = L['borders'][k]
            line = [corner(p) for p in b['line']]
            line = [p for q, p in enumerate(line) if q == 0 or np.hypot(*(p - line[q - 1])) > 0.05]
            if len(line) > 1:
                lay.append((k, b, f, line))
        self._lay(lay, {})
        if front_doors and self.runs:                                   # nobody is locked in: a wicket where the way to a door needs one
            more = {}
            for _ in range(3):
                need = self._ways_out(True)
                if not need:
                    break
                for k, p in need.items():
                    more.setdefault(k, []).extend(p)
                self._lay(lay, more)
            self._ways_out(False)

    def _lay(self, lay, more):
        self.panels, self.posts, self.runs, self.hedges = [], {}, [], []
        for k, b, f, line in lay:
            self._border(k, b, f, line, more.get(k, ()))
        # two borders of the cadastre along one line: one fence
        keep, posts = [], set()
        for q in self.panels:
            twin = q['what'] == 'panel' and any(o['what'] != 'wicket' and _on_line(q['m'], o['a'], o['b'], o['u'], q['u']) for o in keep if o['border'] != q['border'])
            if not twin:
                keep.append(q)
        self.panels = keep

    def _ways_out(self, make):
        """The way from each outside door to the road. make: where it must cross a fence, the points per border for a wicket;
        else the ways are kept in `reserved`."""
        self.reserved, self.shut, self.landings, need = [], [], [], {}
        A, B = np.array([r[0] for r in self.runs]), np.array([r[1] for r in self.runs])
        doors = []
        for bid, c in sorted({h: c for c, p in sorted(self.plots.items(), reverse=True) for h in p['houses']}.items()):
            for d in front_doors(bid):
                if seg_dist(np.array([d[0]]), A, B)[0] < 45:
                    doors.append((bid, c, d))
        steps = [r for r in {tuple(map(tuple, r)) for _, _, d in doors for r in d[2]}]          # round the steps of the neighbours too
        steps.sort()
        for bid, c, d in doors:
            for pad in (22.0, 55.0, 100.0):
                way = self._walk(np.array(d[0]), steps, pad, A, B, need, make)
                if way is not None:
                    break
            if way is None:
                self.shut.append(bid)
                continue
            if make:
                for p, q in zip(way, way[1:]):
                    e = q - p
                    D = B - A
                    det = e[0] * D[:, 1] - e[1] * D[:, 0]
                    r = A - p
                    with np.errstate(divide='ignore', invalid='ignore'):
                        s, t = (r[:, 0] * D[:, 1] - r[:, 1] * D[:, 0]) / det, (r[:, 0] * e[1] - r[:, 1] * e[0]) / det
                    for n in np.nonzero((np.abs(det) > 1e-9) & (s >= 0) & (s < 1) & (t >= 0) & (t <= 1))[0].tolist():
                        x = A[n] + D[n] * t[n]
                        old = need.setdefault(self.runs[n][2], [])
                        if all(np.hypot(*(x - o)) > 1.2 for o in old):
                            old.append(x)
            else:
                self.reserved.append((c, bid, way))
                self.landings.append(np.array([*d[1], d[0]]))
        return {k: v for k, v in need.items() if v}

    def _walk(self, p, porches, pad, A, B, need, make):
        """The cheapest way of a body from the foot p of the steps of a door, round all steps (`porches`), to a carriageway, on a grid of 25 cm."""
        step = 0.25
        o = np.floor((p - pad) / step) * step
        m = int(2 * pad / step)
        ax, az = o[0] + step * np.arange(m), o[1] + step * np.arange(m)
        X, Z = np.meshgrid(ax, az)
        P = np.stack([X.ravel(), Z.ravel()], 1)

        def near_(lo, hi, r):
            """The numbers of the points of the grid inside the box lo-hi with r more on each side."""
            i0, i1 = ax.searchsorted(lo[0] - r, 'right'), ax.searchsorted(hi[0] + r, 'left')
            j0, j1 = az.searchsorted(lo[1] - r, 'right'), az.searchsorted(hi[1] + r, 'left')
            return (np.arange(j0, max(j0, j1))[:, None] * m + np.arange(i0, max(i0, i1))).ravel()

        def round_(x, z, r):
            """The numbers of the points nearer to (x, z) than r."""
            k = near_((x, z), (x, z), r + 0.01)
            return k[np.hypot(P[k, 0] - x, P[k, 1] - z) < r]
        cost, wall, goal = np.ones(len(P)), np.zeros(len(P), bool), np.zeros(len(P), bool)
        for H, (a, b) in self.solid:
            if (H.min(0) > p + pad + 1).any() or (H.max(0) < p - pad - 1).any():
                continue
            k = near_(H.min(0), H.max(0), 0.8)
            if len(k):
                d = np.where(in_poly(H.tolist(), P[k, 0], P[k, 1]), 0.0, seg_dist(P[k], a, b))
                wall[k] |= d < BODY + 0.08
                cost[k] += 1.5 * (d < 0.75)
        for q in porches:
            H = np.array(q)
            if (H.min(0) > p + pad + 1).any() or (H.max(0) < p - pad - 1).any():
                continue
            k = near_(H.min(0), H.max(0), 0.6)
            wall[k] |= in_poly(H.tolist(), P[k, 0], P[k, 1]) | (seg_dist(P[k], *ring_segs(H)) < 0.25)
        for r in self.rails:
            wall |= seg_dist(P, r[:-1], r[1:]) < 1.8
        for w in self.ways:
            k = near_(w.box[:2], w.box[2:], w.half + 0.5)
            if len(k):
                off = np.abs(w.project(P[k, 0], P[k, 1])[0])
                if w.cls == 'path':
                    cost[k[off < w.half]] *= 0.6
                else:
                    goal[k] |= off < w.half - 0.3
        for y in self.yards.values():                                   # rather round the beds, rather on the paths
            for a in y.get('areas') or []:
                if a['kind'] in ('vegetables', 'flowerbed') and len(a['ring']) > 2:
                    H = np.array(a['ring'])
                    k = near_(H.min(0), H.max(0), 0)
                    cost[k[in_poly(a['ring'], P[k, 0], P[k, 1])]] += 1.5
            for ln in y.get('lines') or []:
                L = np.array(ln['pts'], np.float64)
                k = near_(L.min(0), L.max(0), ln['w'])
                if len(k) and len(L) > 1:
                    cost[k[seg_dist(P[k], L[:-1], L[1:]) < ln['w'] / 2]] *= 0.6
            for t in y.get('things') or []:
                if t['kind'] in props.COL:
                    k = near_((t['x'], t['z']), (t['x'], t['z']), math.hypot(t['l'], t['w']) / 2 + 0.8)
                    q = P[k] - (t['x'], t['z'])
                    u, v = math.cos(t['yaw']) * q[:, 0] - math.sin(t['yaw']) * q[:, 1], math.sin(t['yaw']) * q[:, 0] + math.cos(t['yaw']) * q[:, 1]
                    cost[k[(np.abs(u) < t['l'] / 2 + 0.5) & (np.abs(v) < t['w'] / 2 + 0.5)]] += 6.0
            for t in y.get('trees') or []:
                cost[round_(t['x'], t['z'], 0.7)] += 5.0
        for t in [*(self.green or {}).get('trees', ()), *(self.green or {}).get('shrubs', ())]:
            if abs(t[0] - p[0]) < pad and abs(t[1] - p[1]) < pad:
                cost[round_(t[0], t[1], 0.7)] += 4.0
        for g in (*((self.green or {}).get('hedges') or ()), *(q for y in self.yards.values() for q in y.get('hedges') or ())):
            L = np.array(g['line'], np.float64)
            k = near_(L.min(0), L.max(0), g['w'] / 2 + 0.6)
            if len(k):                                                  # nobody gets through; dear and no wall: a yard can be hedged all round
                cost[k[seg_dist(P[k], L[:-1], L[1:]) < g['w'] / 2 + BODY + 0.15]] += 40.0
        for t in self.R.pave.things if self.R.pave else ():             # the measured poles and signs of the street
            if t['kind'] in ('pole', 'lamp', 'sign', 'bin', 'signal') and abs(t['x'] - p[0]) < pad and abs(t['z'] - p[1]) < pad:
                wall[round_(t['x'], t['z'], BODY + 0.25)] = True
        streets = land()['borders']
        for a, b, k_ in self.runs:
            if (np.minimum(a, b) > p + pad + 1).any() or (np.maximum(a, b) < p - pad - 1).any():
                continue
            k = near_(np.minimum(a, b), np.maximum(a, b), 0.5)
            if not len(k):
                continue
            ln = float(np.hypot(*(b - a)))
            s, d = (P[k] - a) @ (b - a) / ln, seg_dist(P[k], a[None], b[None])
            on = d < BODY + 0.05
            end = ((s < 0.8) | (s > ln - 0.8)) & (ln > 1.7)              # no room for a wicket there; a short piece between two houses goes as a whole
            wall[k[on & (end | (not make))]] = True
            cost[k[np.minimum(np.hypot(*(P[k] - a).T), np.hypot(*(P[k] - b).T)) < BODY + 0.2]] += 40.0      # the slit between its post and the next fence only when there is nothing else
            cost[k[on]] += 14.0 if streets[k_]['kind'] == 'street' else 34.0
            cost[k[on & ((s < 1.7) | (s > ln - 1.7))]] += 12.0          # not in the corner: the next fence leaves no room there
        for q in self.panels:
            if q['what'] == 'gate':
                k = near_(np.minimum(q['a'], q['b']), np.maximum(q['a'], q['b']), 0.5)
                wall[k[seg_dist(P[k], q['a'][None], q['b'][None]) < BODY + 0.05]] = True
        # the open wickets; those that were found for the door before
        holes = [(q['m'], q['u']) for q in self.panels if q['what'] == 'wicket']
        if make:
            holes += [(x, next(((b - a) / np.hypot(*(b - a)) for a, b, k_ in self.runs if k_ == bk and seg_dist(x[None], a[None], b[None])[0] < 0.05), np.array([1.0, 0.0]))) for bk, xs in need.items() for x in xs]
        for c, u in holes:
            k = near_(c, c, 0.8)
            q = P[k] - c
            k = k[(np.abs(q @ u) < 0.20) & (np.abs(q @ np.array([-u[1], u[0]])) < 0.7)]
            wall[k], cost[k] = False, 1.0
        k = np.hypot(*(P - p).T)
        k[wall] = 1e9
        s = int(k.argmin())
        if k[s] > 0.8 or not goal.any():
            return None
        cost, wall, goal = cost.tolist(), wall.tolist(), goal.tolist()
        best, back, heap = {s: 0.0}, {}, [(0.0, s)]
        while heap:
            c, i = heapq.heappop(heap)
            if c > best[i]:
                continue
            if goal[i]:
                break
            x, z = i % m, i // m
            for dx, dz, f in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.4143), (1, -1, 1.4143), (-1, 1, 1.4143), (-1, -1, 1.4143)):
                if 0 <= x + dx < m and 0 <= z + dz < m:
                    j = i + dx + dz * m
                    if not wall[j]:
                        v = c + f * cost[j]
                        if v < best.get(j, 1e18):
                            best[j], back[j] = v, i
                            heapq.heappush(heap, (v, j))
        else:
            return None
        way = [i]
        while i in back:
            i = back[i]
            way.append(i)
        return P[way[::-1]]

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
            on = np.abs(o) < w.half * (1.04 if w.cls != 'path' else 1.0) + (ROAD_GAP if w.cls != 'path' else 0.1)       # with the round end of a dead end, as `_on_road`
            if w.cls == 'path':
                on &= (s > 0) & (s < w.L)
            if w.cls == 'path' and on.any():
                k = np.clip(np.searchsorted(w.S, s, side='right') - 1, 0, len(w.U) - 1)
                on &= np.abs(w.U[k] @ u) < 0.87                     # one along the fence is no gap
            bad[m] |= on
        bad |= measured(P, 0.12)                                     # the measured roads with their sidewalks and paths
        x0, z0, x1, z1 = self.town['site']                           # a fence ends at the site of the game: there is no ground in it
        bad |= (P > (x0 - 0.15, z0 - 0.15)).all(1) & (P < (x1 + 0.15, z1 + 0.15)).all(1)
        for r in self.rails:
            bad |= seg_dist(P, r[:-1], r[1:]) < 2.6
        for H in self.porches:                                       # the steps before a door that come up to the road: the fence ends at them
            bad |= in_poly(H.tolist(), P[:, 0], P[:, 1])
        return bad

    def _border(self, k, b, f, line, more=()):
        """The fence of one border: free stretches between the obstacles, the gate and the wicket, cut into panels."""
        seg = [(p, q, float(np.hypot(*(q - p)))) for p, q in zip(line, line[1:])]
        ends = np.concatenate([[0.0], np.cumsum([s[2] for s in seg])])
        total = float(ends[-1])
        flip = self._flip(b, line)
        kind = f['type']
        look = dict(kind=kind, h=float(np.clip(f.get('h') or KINDS.get(kind, (1.5,))[0], 0.5, 2.6)), colour=f.get('colour') or '#8d8678', border=k, flip=flip)
        if b['kind'] == 'street':
            f = {**f, **self._crossed(f, line, total)}
        # the openings on the segment of their middle: [from, to, what]
        holes = []
        pass_ = OPENING.get(kind, 1.25)
        asked = [(what, wide, float(f[what]) * total) for what, wide in (('gate', GATE), ('wicket', pass_)) if f.get(what) is not None]
        for x in more:                                                  # where the way to a door goes through
            q = min(range(len(seg)), key=lambda q: _nearest(x, seg[q][0][None], seg[q][1][None])[0])
            asked.append(('wicket', pass_, float(ends[q]) + float((x - seg[q][0]) @ (seg[q][1] - seg[q][0])) / seg[q][2]))
        for what, wide, at in asked:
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
                if what and (f.get('over') or not bad[m].any()):          # over: a gate that a person read in a photo stands on the drive itself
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

    def _crossed(self, f, line, total):
        """A drive or a path through a street fence without an opening: there is a gate or a wicket."""
        out = {}
        for y in self.yards.values():
            for ln in y.get('lines') or []:
                what = 'gate' if ln['kind'].startswith('drive') else 'wicket'
                if f.get(what) is not None or what in out:
                    continue
                at = 0.0
                for p, q in zip(line, line[1:]):
                    d = q - p
                    for a, b in zip(ln['pts'], ln['pts'][1:]):
                        a, e = np.array(a, np.float64), np.array(b, np.float64) - np.array(a, np.float64)
                        det = d[0] * e[1] - d[1] * e[0]
                        if abs(det) > 1e-6:
                            r = a - p
                            s, t = (r[0] * e[1] - r[1] * e[0]) / det, (r[0] * d[1] - r[1] * d[0]) / det
                            if 0 <= s <= 1 and 0 <= t <= 1:
                                out[what] = (at + s * float(np.hypot(*d))) / total
                    at += float(np.hypot(*d))
        return out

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

    # ------------------------------------------------------------------------- the beds, the paths, the drives

    def _beds(self):
        """The areas and lines of the yard files; each gate and wicket of a street fence gets its way to the road."""
        doors = []
        for q in self.panels:
            b = land()['borders'][q['border']]
            if q['what'] == 'panel' or b['kind'] != 'street':
                continue
            n = np.array([-q['u'][1], q['u'][0]])
            ring = land()['plots'].get(b['a'], {}).get('ring')
            if ring and in_poly(ring, (q['m'] + n)[:1], (q['m'] + n)[1:2])[0]:
                n = -n
            goal = self._to_road(q['m'], n)
            doors.append(dict(m=q['m'], n=n, goal=goal, gate=q['what'] == 'gate', w=q['ln'] - (0.3 if q['what'] == 'gate' else 0.1), used=False, plot=b['a']))
        for c, y in self.yards.items():
            for k, a in enumerate(y.get('areas') or []):
                if a['kind'] in GROUND and len(a['ring']) > 2 and abs(ds.area2([tuple(p) for p in a['ring']])) > 0.6:
                    self.beds.append(Bed(a['kind'], a['ring'], None, (c, 'a', k)))
            for k, ln in enumerate(y.get('lines') or []):
                pts = [np.array(p, np.float64) for p in ln['pts']]
                for end in (0, -1):
                    d = min((d for d in doors if d['goal'] is not None and np.hypot(*(d['m'] - pts[end])) < 2.6 and not d['used'] and d['gate'] == ln['kind'].startswith('drive')),
                            key=lambda d: np.hypot(*(d['m'] - pts[end])), default=None)
                    if d:
                        d['used'] = True
                        more = [d['m'] - d['n'] * 0.6, d['m'], d['goal']]
                        pts = more[::-1] + pts if end == 0 else pts + more
                for d in doors:                                         # it goes through the gate already: on to the road
                    if not d['used'] and d['goal'] is not None and d['gate'] == ln['kind'].startswith('drive') and _nearest(d['m'], np.array(pts[:-1]), np.array(pts[1:]))[0] < 1.0:
                        d['used'] = True
                        first = (pts[0] - d['m']) @ d['n'] > (pts[-1] - d['m']) @ d['n']
                        goal = self._to_road(pts[0 if first else -1], d['n'])
                        if goal is not None:
                            pts = [goal] + pts if first else pts + [goal]
                self._way(ln['kind'], self._forward(pts), ln['w'], (c, 'l', k), pts)
        for n, (c, bid, way) in enumerate(self.reserved):
            way = _thin(way, 0.16)
            S = (way[:-1], way[1:])
            for d in doors:
                d['used'] |= not d['gate'] and seg_dist(d['m'][None], *S)[0] < 0.6
            if c in self.yards:
                self._way('path_dirt', list(way), 0.8, (c, 'w', n), None)
            self.free += list(zip(*S))
        self.free += [s for w in self.landings for s in zip(w[:-1], w[1:])]
        for k, d in enumerate(doors):
            if d['goal'] is not None and not d['used']:
                kind = ('drive_gravel' if h01(d['plot'], 'drive') < 0.5 else 'drive_dirt') if d['gate'] else 'path_dirt'
                self._way(kind, [d['m'] - d['n'] * (2.0 if d['gate'] else 1.0), d['m'], d['goal']], d['w'], (d['plot'], 'd', k), None)

    @staticmethod
    def _forward(pts):
        """Without points that lead back (the line of a file can begin on the street side of its gate)."""
        out = [pts[0]]
        for p, q in zip(pts[1:], pts[2:] + [None]):
            if np.hypot(*(p - out[-1])) < 0.25 or q is not None and (p - out[-1]) @ (q - p) < -0.2 * np.hypot(*(p - out[-1])) * np.hypot(*(q - p)):
                continue
            out.append(p)
        return out if len(out) > 1 else [pts[0], pts[-1]]

    def _way(self, kind, pts, w, key, _):
        for n, pts in enumerate(self._outside(pts)):
            ring = strip(pts, w)
            if ring:
                self.beds.append(Bed(kind, ring, pts[-1] - pts[0] if len(pts) == 2 else pts[1] - pts[0], (*key, n)))
                self.roads_in += [(p, q, w / 2) for p, q in zip(pts, pts[1:])]

    def _outside(self, pts):
        """The parts of a path outside the buildings; each ends in the face of the wall. A stub under 0.8 m is no path."""
        pts = [np.asarray(p, np.float64) for p in pts]
        D = np.array([0.0, *np.cumsum([np.hypot(*(q - p)) for p, q in zip(pts, pts[1:])])])
        S = np.linspace(0, D[-1], max(2, int(D[-1] / 0.1) + 1))
        at = lambda s: np.stack([np.interp(s, D, [p[k] for p in pts]) for k in (0, 1)], -1)
        bad = _in_house(self.built, at(S), 0.0)
        if not bad.any():
            return [pts]
        out = []
        for run in np.split(np.arange(len(S)), np.nonzero(np.diff(bad.astype(int)))[0] + 1):
            a, b = S[max(run[0] - 1, 0)], S[min(run[-1] + 1, len(S) - 1)]
            if not bad[run[0]] and b - a > 0.8:
                out.append([at(a), *(p for p, d in zip(pts, D) if a + 0.05 < d < b - 0.05), at(b)])
        return out

    def _to_road(self, m, n):
        """The point in the carriageway before a gate, up to 14 m away."""
        T = np.arange(0.4, 14.0, 0.2)
        P = m + n * T[:, None]
        best = None
        for w in self.ways:
            if w.cls == 'path':
                continue
            o, s = w.project(P[:, 0], P[:, 1])
            on = np.nonzero((np.abs(o) < w.half - 0.3) & (s > 0) & (s < w.L))[0]
            if len(on) and (best is None or on[0] < best):
                best = int(on[0])
        on = np.nonzero(measured(P))[0]                             # a measured road, its sidewalk or a path comes first
        if len(on):
            best = int(on[0]) if best is None else min(best, int(on[0]))
        return P[best] if best is not None else None

    # ------------------------------------------------------------------------- the fences in the tile

    def mine(self, p):
        """The point is in this tile, and the tile has ground there (the site of the game is a hole in some tiles)."""
        x0, z0, x1, z1 = self.rect
        return x0 <= p[0] < x1 and z0 <= p[1] < z1 and not np.isnan(self.height(p)[0])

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
            if q['what'] == 'wicket' and self._leaf_hits(a, b) > self._leaf_hits(b, a):
                a, b, q = b, a, {**q, 'a': q['b'], 'b': q['a'], 'u': -q['u']}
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
            inst.setdefault(name, []).append([round(float(a[0]), 3), round(float(y[0] + down), 3), round(float(a[1]), 3), round(yaw - (AJAR if open_ else 0.0), 4), 1.0,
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

    def _leaf_hits(self, a, b):
        """How much is in the way of the open leaf of a wicket with its hinge at a: the steps of a door or a house.
        With a and b exchanged the leaf hangs on the other post and opens to the other side."""
        u, ln = (b - a) / np.hypot(*(b - a)), float(np.hypot(*(b - a)))
        yaw = math.atan2(-u[1], u[0]) - AJAR
        P = a + np.array([math.cos(yaw), -math.sin(yaw)]) * np.linspace(0.1, ln, 12)[:, None]
        hits = 0
        for H in self.porches:
            hits += int((in_poly(H.tolist(), P[:, 0], P[:, 1]) | (seg_dist(P, *ring_segs(H)) < 0.05)).sum())
        for H, (A, B) in self.walls:
            if (P > H.min(0) - 0.1).all(1).any() and (P < H.max(0) + 0.1).all(1).any():
                hits += int((in_poly(H.tolist(), P[:, 0], P[:, 1]) | (seg_dist(P, A, B) < 0.05)).sum())
        return hits

    def _used(self, x, z, ends):
        """A post stands where a panel ends, in this tile or beyond its edge."""
        if len(ends) and np.hypot(ends[:, 0] - x, ends[:, 1] - z).min() < 0.17:
            return True
        return any(not self.mine(q['m']) and min(np.hypot(*(q['a'] - (x, z))), np.hypot(*(q['b'] - (x, z)))) < 0.17 for q in self.panels)

    # ------------------------------------------------------------------------- the things, what is left in the beds

    def lanes(self, town):
        """The segments from the doors of all houses here that one can enter over their steps, and 0.8 m on: nothing stands there."""
        out = []
        x0, z0, x1, z1 = self.rect
        for b in near(town['buildings'], self.rect, 4) if front_doors else ():
            for foot, way, _ in front_doors(b['id']):
                P = np.array([*way, foot])
                d = P[-1] - P[-2]
                P = np.concatenate([P, [P[-1] + d / max(np.hypot(*d), 1e-6) * 0.8]])
                out += list(zip(P[:-1], P[1:]))
        self.free += out
        return np.array(out).reshape(-1, 2, 2)

    def _seats(self):
        """Where the things of the yard files stand: on their measured place, up to 1.5 m aside if something is there. A measured
        greenhouse slides along its axis and gets shorter before it stays away."""
        keep = self.R.keep
        L = np.array([(q['a'], q['b']) for q in self.panels]).reshape(-1, 2, 2)
        rows = sorted(((t.get('inferred', True), c, k, t) for c, y in self.yards.items() for k, t in enumerate(y.get('things') or [])), key=lambda r: ('building' not in r[3], *r[:3]))
        ring = sorted(((r * math.cos(a), r * math.sin(a)) for r in np.arange(0.0, 1.55, 0.15) for a in np.arange(0, 6.28, 0.3 / max(r, 0.05))), key=lambda p: math.hypot(*p)) if rows else []
        for inferred, c, k, t in rows:
            glass, given = t['kind'] == 'greenhouse', 'building' in t
            if t['kind'] not in props.THINGS:
                self.lost.append((t['kind'], t['x'], t['z'], 'no part'))
                continue
            u, v = np.array([math.cos(t['yaw']), -math.sin(t['yaw'])]), np.array([math.sin(t['yaw']), math.cos(t['yaw'])])
            tries = [(1.0, 1.0, True, 0.0), (1.0, 1.0, False, 0.0), (0.85, 0.85, False, 0.0)]
            if given:                                                 # on the rectangle of the cadastre, a hand from what is built against it
                tries = [(0.97, 0.97, False, 0.0)]
            elif glass and not inferred:
                tries += [(f, g, False, sg * (1 - f) / 2) for f, g in ((0.7, 0.85), (0.5, 0.8)) for sg in (0, 1, -1)]
            for f, g, paths, slide in tries:
                kind = 'greenhouse_long' if glass and t['l'] * f > 8.0 else t['kind']
                L0, W0 = props.SIZE[kind]
                if kind in props.OPEN and kind != 'carport':
                    sx = sz = 1.0
                else:
                    sx, sz = (float(np.clip(t['l'] * f / L0, 0.6, 1.5)), float(np.clip(t['w'] * g / W0, 0.6, 1.5))) if glass else (f * float(np.clip(t['l'] / L0, 0.7, 1.5)), g * float(np.clip(t['w'] / W0, 0.7, 1.5)))
                hx, hz = L0 * sx / 2, W0 * sz / 2
                m = np.array([t['x'], t['z']]) + u * slide * t['l']
                U, V = np.meshgrid(np.linspace(-hx, hx, max(2, int(2 * hx / 0.25) + 1)), np.linspace(-hz, hz, max(2, int(2 * hz / 0.25) + 1)))
                F = u * U.ravel()[:, None] + v * V.ravel()[:, None]
                at = next((m + d for d in (ring if not given else ((0.0, 0.0),)) if given or self._free(F + m + d, keep, L, paths and kind[:3] not in ('car', 'tra'))), None)
                if at is not None:
                    break
            if at is None:
                if self.mine((t['x'], t['z'])):
                    self.lost.append((kind, t['x'], t['z'], 'in a house' if _in_house(self.built, F + (t['x'], t['z']), 0.0).mean() > 0.4 else 'no room'))
                continue
            # the same in both tiles of a border: the tile of its middle draws it
            R = np.array([at + u * a + v * b for a, b in ((-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz))])
            self.stuff.append((R, ring_segs(R), kind))
            self.seats.append((c, k, t, kind, at, R, hx, sx, sz))
            if t['kind'] in props.SOIL:
                more = props.SOIL[t['kind']]
                a, b = u * (hx + more), v * (hz + more)
                self.beds.append(Bed('soil', [at - a * 0.8 - b, at + a * 0.8 - b, at + a - b * 0.6, at + a + b * 0.6, at + a * 0.8 + b, at - a * 0.8 + b, at - a + b * 0.6, at - a - b * 0.6], u, (c, 'th', k)))

    def things(self, inst, col):
        for c, k, t, kind, at, R, hx, sx, sz in self.seats:
            if not self.mine(at):
                continue
            sy = float(np.clip(math.sqrt(sx * sz), 0.8, 1.15))
            y = self.height(R)
            rise = 0.0 if kind in props.LEVEL else float(np.clip((y[1] + y[2] - y[0] - y[3]) / 2 / (2 * hx), -0.2, 0.2))
            y0 = float(y.mean())
            # the ground beside a measured road is not that of the scan: half way between the corners, and nothing on a steep place
            gap = y - rise * np.array([-hx, hx, hx, -hx])
            if gap.max() - y0 > 0.22 or y0 - gap.min() > 0.22:
                y0 = float(gap.max() + gap.min()) / 2
            if gap.max() - y0 > 0.235:
                continue
            if kind in props.PAINT:
                tint = self.paint(kind, t.get('colour') or props.PAINT[kind][int(h01(c, k) * len(props.PAINT[kind]))])
            else:
                g = 0.88 + 0.24 * h01(c, k, 'g')
                tint = (round(g, 3),) * 3 if kind[:10] != 'greenhouse' else WHITE
            row = [round(float(at[0]), 3), round(y0, 3), round(float(at[1]), 3), round(t['yaw'], 4), 1.0, round(sx, 3), round(sy, 3), round(sz, 3), round(rise, 4), *tint]
            inst.setdefault(f'yt_{kind}', []).append(row)
            self.stand.append((kind, R, y, y0, rise, hx))
            T, o = ds.inst_frame(row)
            for b in props.COL.get(kind, ()):
                q = [T @ np.array([b[0 if i in (0, 3) else 3], b[1] - 0.15 * (b[1] == 0) if j == 0 else b[4], b[2 if i < 2 else 5]]) + o for j in (0, 1) for i in range(4)]
                for f in ((4, 7, 6, 5), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
                    col.quad([q[i] for i in f], METAL, WHITE)

    @staticmethod
    def paint(kind, colour):
        mean = ds.mean_of(props.PAINTED_ON.get(kind, METAL))
        return tuple(round(float(min(2.2, v / 0.9 / m)), 3) for v, m in zip(lin(colour), mean))

    def _free(self, P, keep, L, paths):
        lo, hi = P.min(0) - 0.5, P.max(0) + 0.5
        if self.boxes is None or len(self.boxes) != len(self.built):
            self.boxes = np.array([(*H.min(0), *H.max(0)) for H, _ in self.built]).reshape(-1, 4)
        b = self.boxes
        close = np.nonzero((b[:, 0] < hi[0]) & (b[:, 1] < hi[1]) & (b[:, 2] > lo[0]) & (b[:, 3] > lo[1]))[0]
        if _in_house([self.built[q] for q in close], P, 0.04).any() or any(_in_house([(H, s)], P, 0.12).any() for H, s, _ in self.stuff):
            return False
        # a corner of another thing inside this one is found by the points of the other: the grid is 25 cm
        near_ = (np.minimum(L[:, 0], L[:, 1]) < hi).all(1) & (np.maximum(L[:, 0], L[:, 1]) > lo).all(1)
        if near_.any() and seg_dist(P, L[near_, 0], L[near_, 1]).min() < 0.22:
            return False
        for x, z, r in keep.points:
            if lo[0] < x < hi[0] and lo[1] < z < hi[1] and np.hypot(P[:, 0] - x, P[:, 1] - z).min() < r + 0.10:
                return False
        if paths:
            for a, b, w in self.roads_in:
                if (np.minimum(a, b) - w < hi).all() and (np.maximum(a, b) + w > lo).all() and seg_dist(P, a[None], b[None]).min() < w:
                    return False
        if self.free and seg_dist(P, *map(np.array, zip(*self.free))).min() < BODY + 0.3:         # the way to a door: a fence may stand close on its other side
            return False
        y = self.height(P)
        return not ds._on_road(self.R, P).any() and float(np.ptp(y)) < 0.45

    def tops(self, keep, inst, few=False):
        """Dead haulm, cabbage stems, stakes, dry flowers in the beds; tall weeds in the forgotten corners."""
        lines = np.array([(a, b) for a, b, _ in keep.lines]).reshape(-1, 2, 2)
        beds = [(b, None) for b in self.beds if b.kind in ('vegetables', 'flowerbed')]
        beds += [(Bed('dirt', a['ring'], None, (c, 't', k)), 'weeds') for c, y in self.yards.items() for k, a in enumerate(y.get('areas') or []) if a['kind'] == 'tall_grass' and len(a['ring']) > 2]
        for b, weeds in beds:
            C = np.array(b.ring)
            pu, pv = C @ b.u, C @ b.v
            step, row = (0.75, ROW) if b.kind == 'vegetables' else (0.42, 0.45) if not weeds else (0.8, 0.8)
            crops = [('haulm', 'haulm', 'cabbage', 'stakes', 'dill', None)[int(6 * h01(b.key, 'crop', q))] for q in range(40)]
            m = 0
            for i in range(int(math.ceil(pv.min() / row)), int(pv.max() / row) + 1):
                kind = ('yb_flowers' if b.kind == 'flowerbed' else None) if b.kind != 'vegetables' else crops[(i // 3) % 40] and 'yb_' + crops[(i // 3) % 40]
                for q in range(int((pu.max() - pu.min()) / step) + 1):
                    r = lambda *k: h01(b.key, i, q, *k)
                    if weeds:
                        kind = 'weed_grass' if r('w') < 0.7 else 'weed_tall'
                    if kind is None or r('gap') < (0.7 if few else 0.28):
                        continue
                    p = b.u * (pu.min() + step * (q + 0.3 + 0.4 * r('u'))) + b.v * (i * row + 0.12 * (r('v') - 0.5))
                    P = p[None]
                    if not self.mine(p) or b.raw(P[:, 0], P[:, 1])[0] < 0.22 or any(c.rank > b.rank and c.raw(P[:, 0], P[:, 1])[0] > -0.15 for c in self.beds):
                        continue
                    if _in_house(self.built, P, 0.3)[0] or any(_in_house([(H, s)], P, 0.3)[0] for H, s, _ in self.stuff) or len(lines) and seg_dist(P, lines[:, 0], lines[:, 1])[0] < 0.35 or ds._on_road(self.R, P)[0]:
                        continue
                    m += 1
                    if m > 90:
                        break
                    s, g = 0.8 + 0.4 * r('s'), 0.8 + 0.35 * r('g')
                    inst.setdefault(kind, []).append([round(float(p[0]), 3), round(float(self.height(p)[0]) - 0.01, 3), round(float(p[1]), 3), round(6.283 * r('y'), 3), round(s, 3)] + ([1.0, 1.0, 1.0, 0.0, *(round(g * v, 3) for v in (1.0, 0.98, 0.95))] if not weeds else []))

    # ------------------------------------------------------------------------- the greenery

    def in_plots(self, P, pad=0.0):
        out = np.zeros(len(P), bool)
        for p in self.plots.values():
            H = np.asarray(p['ring'], np.float64)
            m = np.nonzero(~out & (P > H.min(0) - pad).all(1) & (P < H.max(0) + pad).all(1))[0]
            if len(m):
                out[m] |= in_poly(H.tolist(), P[m, 0], P[m, 1]) | ((seg_dist(P[m], *ring_segs(H)) < pad) if pad else False)
        return out

    def open_land(self, P):
        """The meadows, fallows, orchards and banks: the scan has each tree there. Not on a crop, a track, the water, the places made by hand."""
        out = np.full(len(P), self.green is not None)
        for x0, z0, x1, z1 in HAND_MADE:
            out &= ~((P[:, 0] > x0) & (P[:, 0] < x1) & (P[:, 1] > z0) & (P[:, 1] < z1))
        for f in self.R.farms:
            m = np.nonzero(out)[0]
            x, z = P[m, 0], P[m, 1]
            out[m] &= ~((f.inside(x, z) if f.crop else np.zeros(len(m), bool)) | (f.bare(x, z) > -0.6))
        if out.any():
            m = np.nonzero(out)[0]
            out[m] &= self.R.waters.near(P[m])['sd'] > 0.3
        return out

    def in_orchard(self, P):
        out = np.zeros(len(P), bool)
        for f in self.R.farms:
            if f.kind == 'orchard':
                out |= f.inside(P[:, 0], P[:, 1])
        return out

    def zone(self, P):
        """Where the measured plants replace the random ones: the plots with 6 m round them, 10 m beside the roads, the open land; no forest."""
        out = self.in_plots(P, 6.0) | self.open_land(P)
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
        y = float(self.height([x, z])[0])
        if math.isnan(y):                       # the ground of the site (k16.glb), not of the tile: the site plants its own trees
            return
        name = self.species(kind, h, r, key, garden)
        m = self.meta[name]
        s = h / m['h']
        width = float(np.clip((r if wide is None else wide) / (m['w'] / 2 * s), 0.45, 1.9))
        lean = 0.05 * (h01(key, 'lx') - 0.5), 0.05 * (h01(key, 'lz') - 0.5)
        trees.append([self.kinds.index(name), round(x, 2), round(y - 0.06, 2), round(z, 2), round(6.283 * h01(key, 'yaw'), 2), round(s, 3), round(lean[0], 3), round(lean[1], 3), round(width, 2), 1.0])
        self.trunks.append((x, z, m['trunk'] * s * width, h))

    def _place(self, x, z, h, r, keep, lines):
        """The foot of a measured plant: out of walls, fences and carriageways by up to 0.9 m; None: it is no plant there."""
        p = np.array([x, z], np.float64)
        foot = 0.30 if h < 2.6 else 0.42
        walls = self.built + [s[:2] for s in self.stuff if s[2] not in props.OPEN]
        for _ in range(4):
            move = np.zeros(2)
            for H, (A, B) in walls:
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
        for H, (A, B) in self.built + [s[:2] for s in self.stuff if s[2] not in props.OPEN]:
            if (p > H.min(0) - 1).all() and (p < H.max(0) + 1).all() and (in_poly(H.tolist(), P[:, 0], P[:, 1])[0] or seg_dist(P, A, B)[0] < gap):
                return True
        if self.free and seg_dist(P, *map(np.array, zip(*self.free)))[0] < BODY + 0.2:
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
        clear += [[round(x - 0.1, 2), round(z - 0.1, 2), round(x + 0.1, 2), round(z + 0.1, 2)] for _, x, z in mill.felled(base, self.kinds)]
        L = [ln for ln in keep.lines]
        lines = (np.array([ln[0] for ln in L]).reshape(-1, 2), np.array([ln[1] for ln in L]).reshape(-1, 2))
        self.ways_in = list(self.roads_in)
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
        named += mill.instead(base, self.kinds, self.meta)
        g = self.green or dict(trees=[], shrubs=[], hedges=[])
        self.hedges = getattr(self, 'hedges', []) + [dict(line=[np.array(p, np.float64) for p in h['line']], h=h['h'], w=h['w'], kind=None) for h in g['hedges']]
        scan = mill.wood([(*t[:4], None, 0) for t in g['trees']] + [(*t[:4], None, 1) for t in g['shrubs']])
        rows = [(*t, 0) for t in named if self.mine(t[:2])] + [t for t in scan if self.mine(t[:2])]
        if not rows and not self.hedges:
            return
        done = []
        N = np.array([t[:2] for t in named]).reshape(-1, 2)
        D = np.array(drop).reshape(-1, 2)
        P = np.array([t[:2] for t in rows]).reshape(-1, 2)
        zone, garden = (self.zone(P), self.in_plots(P) | self.in_orchard(P)) if len(P) else (np.zeros(0, bool), np.zeros(0, bool))
        H = [(h['line'][q], h['line'][q + 1]) for h in self.hedges for q in range(len(h['line']) - 1)]
        for k, (x, z, h, r, kind, bush) in enumerate(rows):
            if kind is None:
                if not zone[k] or len(D) and np.hypot(D[:, 0] - x, D[:, 1] - z).min() < 0.6 or len(N) and np.hypot(N[:, 0] - x, N[:, 1] - z).min() < 0.8:
                    continue
                if any(_in_house([s[:2]], np.array([[x, z]]), 0.25)[0] for s in self.stuff if s[2] not in props.OPEN):          # the scan saw the thing itself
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
        # a way to a door goes through it, and a road: no bush there, and no wall that nobody sees
        shut = lambda P: (seg_dist(P, *map(np.array, zip(*self.free))) < BODY + 0.1 + 0.3 * h['w'] if self.free else np.zeros(len(P), bool)) | ds._on_road(self.R, P)
        for a, b in zip(h['line'], h['line'][1:]):
            ln = float(np.hypot(*(b - a)))
            if ln < 0.3:
                continue
            n = max(1, int(math.ceil(ln / float(np.clip(h['w'] * 0.75, 0.45, 1.1)))))
            for q in range(n):
                p = a + (b - a) * (q + 0.5) / n
                if not self.mine(p) or shut(p[None])[0] or any(self._inside(p, s[0], *s[1]) for s in self.built + self.stuff):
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
                T = np.linspace(0, 1, max(2, int(ln / 0.2) + 1))
                P = a + (b - a) * T[:, None]
                for part in np.split(np.arange(len(P)), np.nonzero(shut(P))[0]):
                    part = part[~shut(P[part])] if len(part) else part
                    if len(part) > 1:
                        p, q = P[part[0]], P[part[-1]]
                        y = self.height([p, q])
                        wall(col, p, q, y[0] - 0.2, y[1] - 0.2, 0.8 * h['h'] + 0.2, 0.3 * h['w'])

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
            for what, bad in (('in a house', _in_house(self.built, P, 0.05)), ('on a road', ds._on_road(self.R, P) & ~over_road(P))):
                if bad.any():
                    err.append(f'yards: {len(set(own[bad].tolist()))} panels {what}, e.g. border {D[own[bad][0]][2]["border"]} at {P[bad][0].round(1).tolist()}')
            twice = []
            for i in range(len(D)):
                m = (A[i] + B[i]) / 2
                near_ = np.nonzero(seg_dist((A + B) / 2, A[i][None], B[i][None]) < 0.25)[0]
                for j in near_[near_ > i].tolist():
                    if _on_line((A[j] + B[j]) / 2, A[i], B[i], D[i][2]['u'], D[j][2]['u']):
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
        # the ground of a yard ends at the walls: none of it well inside a building
        for H in {id(H): H for b in self.beds for H, _ in b.cuts}.values():
            X, Z = np.meshgrid(np.arange(H[:, 0].min(), H[:, 0].max(), 0.3), np.arange(H[:, 1].min(), H[:, 1].max(), 0.3))
            P = np.stack([X.ravel(), Z.ravel()], 1)
            P = P[in_poly(H.tolist(), P[:, 0], P[:, 1])]
            P = P[seg_dist(P, *ring_segs(H)) > 0.45] if len(P) else P
            if len(P):
                t, _ = self.G.locate(P[:, 0], P[:, 1])
                on = np.zeros(len(P), bool)
                for b in self.beds:                                      # a road through a building is not of the yard
                    on |= (b.raw(P[:, 0], P[:, 1], cut=False) > 0) & (t >= 0) & (self.G.mat[np.maximum(t, 0)] == b.mat)
                for w in self.R.ways:
                    on &= np.abs(w.project(P[:, 0], P[:, 1])[0]) > w.half + 1.0
                on &= ~measured(P, 0.6)                                # a measured road under a roof on posts
                if on.sum() > 3:                                         # a point or two: a sliver at a corner, under the floor
                    err.append(f'yards: {0.09 * on.sum():.1f} m2 of a path or a bed in a building at {P[on][0].round(1).tolist()}')
        for n, (kind, R, y, y0, rise, hx) in enumerate(self.stand):
            at = R.mean(0).round(1).tolist()
            P = np.concatenate([R[q] + (R[(q + 1) % 4] - R[q]) * np.linspace(0, 1, 12)[:, None] for q in range(4)])
            if _in_house(self.built, P, 0.0).any() or ds._on_road(self.R, P).any():
                err.append(f'yards: {kind} at {at} in a house or on a road')
            if D and seg_dist(P, A, B).min() < 0.08:
                err.append(f'yards: {kind} at {at} in a fence')
            line = y0 + rise * np.array([-hx, hx, hx, -hx])
            if (line - y).max() > 0.24 or (y - line).max() > 0.24:
                err.append(f'yards: {kind} at {at} {np.abs(line - y).max():.2f} m off the ground at a corner')
            if any(_in_house([m[:2]], P, 0.02).any() for m in self.stuff if m[2] != kind or np.abs(m[0] - R).max() > 0.01):
                err.append(f'yards: {kind} at {at} in another thing')
        if self.trunks:
            P = np.array([t[:2] for t in self.trunks])
            r = np.array([t[2] for t in self.trunks])
            bad = _in_house(self.built, P, 0.05) | ds._on_road(self.R, P)
            if D:
                bad |= seg_dist(P, A, B) < np.minimum(r, 0.3) + 0.03
            if bad.any():
                err.append(f'yards: {int(bad.sum())} trunks in a wall, a fence or a road, e.g. at {P[bad][0].round(1).tolist()}')
        return err


# ============================================================================= the ground of the yards

# kind -> (material, rank: the higher one lies on top, hard: a straight edge and a slab of 2 cm)
GROUND = {'vegetables': ('ploughed', 0, False), 'flowerbed': ('mud', 1, False), 'soil': ('dirt', 0.5, False), 'dirt': ('dirt', 2, False), 'path_dirt': ('dirt', 3, False), 'drive_dirt': ('dirt', 3, False),
          'gravel': ('gravel', 4, False), 'drive_gravel': ('gravel', 5, False), 'concrete': ('concrete_slab', 6, True), 'drive_concrete': ('concrete_slab', 7, True),
          'path_concrete': ('concrete_slab', 8, True), 'path_slabs': ('concrete_slab', 8, True)}
ROW = 0.7                    # m from ridge to ridge, as in the picture of rd_ploughed


class Bed:
    """An area or a path: its outline and the signed distance to it (positive inside)."""

    def __init__(self, kind, ring, u, key):
        name, self.rank, self.hard = GROUND[kind]
        self.kind, self.mat, self.key = kind, ds.RD + name, key
        ring = [tuple(map(float, p)) for q, p in enumerate(ring) if math.dist(p, ring[q - 1]) > 0.02]
        if ds.area2(ring) < 0:
            ring.reverse()
        P = np.array(ring)
        if u is None:                                                   # the rows run along the longest side
            q = max(range(len(P)), key=lambda q: np.hypot(*(P[q] - P[q - 1])))
            u = P[q] - P[q - 1]
        self.u = np.asarray(u, np.float64) / max(np.hypot(*u), 1e-9)
        self.v = np.array([-self.u[1], self.u[0]])
        step = 0.4 if not self.hard else 1.0
        Q = []
        for a, b in zip(P, np.roll(P, -1, 0)):
            n = max(1, int(math.ceil(np.hypot(*(b - a)) / step)))
            Q += [a + (b - a) * k / n for k in range(n)]
        Q = np.array(Q)
        N = self._out(Q)
        if not self.hard:                                               # a spade drew it, not a ruler
            Q = Q + N * (0.16 * (noise(Q[:, 0] * 0.9, Q[:, 1] * 0.9, 81) - 0.5) + 0.10 * (noise(Q[:, 0] * 3.1, Q[:, 1] * 3.1, 82) - 0.5))[:, None]
        self.ring = Q.tolist()
        self.segs = ring_segs(self.ring)
        self.lo, self.hi = Q.min(0), Q.max(0)
        inset = 0.05 if self.hard else 0.20
        I = Q - self._out(Q) * inset
        self.inner = I[self.raw(I[:, 0], I[:, 1]) > 0.8 * inset].tolist()

    cuts = ()                   # the buildings that stand on it

    @staticmethod
    def _out(Q):
        t = np.roll(Q, -1, 0) - np.roll(Q, 1, 0)
        return np.stack([t[:, 1], -t[:, 0]], 1) / np.maximum(np.hypot(*t.T), 1e-9)[:, None]

    def raw(self, x, z, cut=True):
        d = np.full(np.shape(x), -9.0)
        m = (x > self.lo[0] - 2) & (x < self.hi[0] + 2) & (z > self.lo[1] - 2) & (z < self.hi[1] + 2)
        if m.any():
            P = np.stack([x[m], z[m]], 1)
            e = seg_dist(P, *self.segs)
            d[m] = np.where(in_poly(self.ring, P[:, 0], P[:, 1]), e, -e)
            if cut:
                for H, s in self.cuts:
                    e = seg_dist(P, *s)
                    d[m] = np.minimum(d[m], np.where(in_poly(H.tolist(), P[:, 0], P[:, 1]), -e, e))
        return d


def _dense(H, step=0.5):
    out = []
    for a, b in zip(H, np.roll(H, -1, 0)):
        n = max(1, int(math.ceil(np.hypot(*(b - a)) / step)))
        out += [(a + (b - a) * k / n).tolist() for k in range(n)]
    return out


def strip(pts, w):
    """The outline of a path of the width w."""
    P = np.array([p for q, p in enumerate(pts) if q == 0 or math.dist(p, pts[q - 1]) > 0.05], np.float64)
    if len(P) < 2:
        return None
    D = np.diff(P, axis=0)
    D /= np.hypot(*D.T)[:, None]
    T = np.concatenate([D[:1], D[:-1] + D[1:], D[-1:]])
    ln = np.maximum(np.hypot(*T.T), 1e-6)
    T /= ln[:, None]
    k = np.concatenate([[1.0], 1 / np.maximum(0.6, (T[1:-1] * D[1:]).sum(1)), [1.0]])
    N = np.stack([-T[:, 1], T[:, 0]], 1) * (w / 2 * k)[:, None]
    return (P + N).tolist() + (P - N)[::-1].tolist()


class YardGround:
    """The beds, paths and drives of the yards of a tile, with the interface of a field (detail_field.py): the ground there
    is made new, so nothing lies on it and no grass grows through."""
    kind, crop, holes, ditches, scenes, marks, pools, f = 'yards', None, (), (), (), (), (), {}

    def __init__(self, R, k, yards):
        self.R, self.k = R, k
        self.scale, self.width = 1.0, 5.5
        self.beds = [b for b in yards.beds if (b.hi > np.array(R.rect[:2]) - 2).all() and (b.lo < np.array(R.rect[2:]) + 2).all()]
        self.beds.sort(key=lambda b: (b.rank, b.key))
        self.E = np.array([p for b in self.beds for p in b.ring]).reshape(-1, 2)
        self.ring = self.E.tolist()

    def covers(self, G, M, reach=1.7):
        m = np.zeros(len(M), bool)
        for b in self.beds:
            sel = np.nonzero((M > b.lo - 2).all(1) & (M < b.hi + 2).all(1))[0]
            m[sel] |= b.raw(M[sel, 0], M[sel, 1]) > -reach
        return m

    def bare(self, x, z, but=None):
        d = np.full(np.shape(x), -9.0)
        for b in self.beds:
            if b is not but:
                d = np.maximum(d, b.raw(x, z))
        return d

    def inside(self, x, z):
        return self.bare(np.asarray(x, np.float64), np.asarray(z, np.float64)) > 0

    def points(self, R, reg, border):
        G, (A, B), k = R.G, border, self.scale
        lines, grid = [], []

        def inside(P):
            t, _ = G.locate(P[:, 0], P[:, 1])
            ok = (t >= 0) & (R.comp[np.maximum(t, 0)] == reg)
            ok[ok] = seg_dist(P[ok], A, B, 4.0) > ds.CLEAR
            return ok
        lo, hi = np.minimum(A, B).min(0), np.maximum(A, B).max(0)
        for n, b in enumerate(self.beds):
            if (b.lo > hi).any() or (b.hi < lo).any():
                continue
            top = [c for c in self.beds if c.rank > b.rank and (c.lo < b.hi).all() and (c.hi > b.lo).all()]
            for ring in (b.ring, b.inner, *(_dense(H) for H, _ in b.cuts)):
                if len(ring) < 3:
                    continue
                P = np.array(ring + ring[:1])
                ok = inside(P)
                if b.cuts:
                    ok &= b.raw(P[:, 0], P[:, 1]) > -0.02
                for c in top:                                           # no border where something lies on it
                    ok &= c.raw(P[:, 0], P[:, 1]) < 0.02
                for part in np.split(np.arange(len(P)), np.nonzero(~ok)[0]):
                    part = part[ok[part]]
                    if len(part) > 1:
                        lines.append(P[part])
            if b.kind == 'vegetables':                                  # a vertex on each ridge and in each furrow
                C = np.array(b.ring)
                pu, pv = C @ b.u, C @ b.v
                Q = np.array([b.u * (s + 0.45 * (q % 2)) + b.v * q * ROW / 2 for q in range(int(math.ceil(pv.min() / (ROW / 2))), int(pv.max() / (ROW / 2)) + 1)
                              for s in np.arange(pu.min(), pu.max(), 0.9 * k)]).reshape(-1, 2)
            else:
                s = (0.8 if not b.hard else 1.6) * k
                Q = np.stack(np.meshgrid(np.arange(b.lo[0] + s / 2, b.hi[0], s), np.arange(b.lo[1] + s / 2, b.hi[1], s)), 2).reshape(-1, 2)
            if len(Q):
                Q = Q[b.raw(Q[:, 0], Q[:, 1]) > (0.12 if b.hard else 0.26)]
            if len(Q):
                grid.append(Q[inside(Q)])
        return lines, grid, [], []

    def relief(self, X, dist):
        x, z = X[:, 0], X[:, 1]
        out = np.zeros(len(X))
        for b in self.beds:
            d = b.raw(x, z)
            m = d > -0.01
            if not m.any():
                continue
            n = noise(x[m] * 2.4, z[m] * 2.4, 83) - 0.5
            on = smooth(np.maximum(d[m], 0) / (0.045 if b.hard else 0.35))
            h = {'vegetables': lambda: 0.058 * np.cos(2 * math.pi * (X[m] @ b.v) / ROW) * (0.8 + 0.5 * n) + 0.02, 'flowerbed': lambda: 0.035 + 0.03 * n}.get(
                b.kind, lambda: np.full(len(n), 0.022) if b.hard else -0.012 + 0.018 * n)()
            out[m] = out[m] * (1 - on) + on * h
        return np.clip(out, -ds.RELIEF + 0.02, ds.RELIEF - 0.02) * smooth((dist - 0.04) / 0.42)

    def classes(self, M):
        mat = np.full(len(M), ds.GRASS, object)
        for b in self.beds:
            mat[b.raw(M[:, 0], M[:, 1]) > 0] = b.mat
        return mat, np.full(len(M), -1)

    def mix(self, X):
        m = np.zeros(len(X))
        for b in self.beds:
            d = b.raw(X[:, 0], X[:, 1])
            m = np.maximum(m, np.clip((d + 0.02) / 0.02, 0, 1) if b.hard else np.clip(d / 0.20, 0, 1))
        return m, np.ones(len(X)), np.zeros(len(X), bool)

    def uv(self, name, V, f):
        t = ds.TILE_M.get(name) or ds.TILE_M[name.replace(ds.RD, '')]
        uv = np.stack([V[f, 0] / t, -V[f, 2] / t], 2)
        M = V[f].mean(1)
        for b in self.beds:
            if b.mat == name and (b.hard or b.kind == 'vegetables'):
                m = b.raw(M[:, 0], M[:, 2]) > 0
                if m.any():
                    X = np.stack([V[f[m], 0], V[f[m], 2]], 2)
                    s = 2.0 if b.kind == 'path_slabs' else 1.0              # small slabs
                    uv[m] = np.stack([X @ b.u * s / t, X @ b.v * s / t], 2)
        return uv

    def stain(self, x, z):
        return np.ones(np.shape(x))


def _on_line(m, a, b, u, v):
    """The middle m of a panel with the direction v lies in the panel a..b (u), not only near its end."""
    r = m - a
    return abs(u @ v) > 0.97 and 0.0 < r @ u < (b - a) @ u and abs(r[0] * u[1] - r[1] * u[0]) < 0.25


def _thin(P, tol):
    """A line with fewer points, nowhere further than tol from the old one."""
    if len(P) < 3:
        return P
    d = seg_dist(P[1:-1], P[:1], P[-1:])
    k = int(d.argmax()) + 1
    return np.array([P[0], P[-1]]) if d[k - 1] < tol else np.concatenate([_thin(P[:k + 1], tol)[:-1], _thin(P[k:], tol)])


def no_way(yards, doors, rings, meshes, trees, steps, rails, flights):
    """The outside doors that nobody can reach from the road: [(house, x, z)]. A flood of a body of 0.35 m radius over a grid of
    20 cm from the carriageways, against the colliders that the build made (not against its plans). rings: the outlines of the houses, meshes: those of build_street, trees: [(x, z)] of the trunks,
    steps: the faces [(x, y, z), ...] of the porches one can stand on, rails: [(a, b)] the edges of
    their steps that nobody gets over from the side, flights: the outlines of the steps. The doors: (house, x, y, z, nx, nz)."""
    step, x0, z0 = 0.2, yards.rect[0] - 40, yards.rect[1] - 40
    nx, nz = int((yards.rect[2] + 40 - x0) / step), int((yards.rect[3] + 40 - z0) / step)
    house, stuff = np.zeros((nz, nx), bool), np.zeros((nz, nx), bool)

    def window(lo, hi):
        i0, i1 = max(0, int((lo[0] - x0) / step)), min(nx, int((hi[0] - x0) / step) + 2)
        k0, k1 = max(0, int((lo[1] - z0) / step)), min(nz, int((hi[1] - z0) / step) + 2)
        X, Z = np.meshgrid(x0 + step * np.arange(i0, i1), z0 + step * np.arange(k0, k1))
        return (slice(k0, k1), slice(i0, i1)), np.stack([X.ravel(), Z.ravel()], 1), X.shape
    for r in rings:
        H = np.asarray(r, np.float64)
        w, P, shape = window(H.min(0) - BODY, H.max(0) + BODY)
        if P.size:
            house[w] |= (in_poly(H.tolist(), P[:, 0], P[:, 1]) | (seg_dist(P, *ring_segs(H)) < BODY - 0.02)).reshape(shape)

    def mark(Q, r=BODY + EASE):
        n = int(math.ceil(r / step))
        i, k = np.round((Q[:, 0] - x0) / step).astype(int), np.round((Q[:, 1] - z0) / step).astype(int)
        for a in range(-n, n + 1):
            for b in range(-n, n + 1):
                u, v = i + a, k + b
                m = (u >= 0) & (u < nx) & (v >= 0) & (v < nz)
                m[m] = np.hypot(x0 + step * u[m] - Q[m, 0], z0 + step * v[m] - Q[m, 1]) < r
                stuff[v[m], u[m]] = True
    # the colliders between a step that the player can take and his head (tools of the harness: bot.js wayOut)
    S = []
    for name, _, V, F, *_ in meshes:
        if not name.startswith('col__'):
            continue
        V = np.array(V, np.float64)
        for f in F:
            q = V[list(f)]
            if np.isnan(q).any():                                       # over a hole of the base ground (a bridge)
                continue
            if len(q) == 3:
                q = np.concatenate([q, q[2:]])
            n, m = (max(2, int(np.ceil(max(np.linalg.norm(q[b] - q[a]), np.linalg.norm(q[d] - q[c])) / 0.15)) + 1) for a, b, c, d in ((0, 1, 3, 2), (1, 2, 0, 3)))
            s, t = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, m))
            s, t = s.ravel()[:, None], t.ravel()[:, None]
            S.append(q[0] * (1 - s) * (1 - t) + q[1] * s * (1 - t) + q[2] * s * t + q[3] * (1 - s) * t)
    if S:
        S = np.concatenate(S)
        g = yards.height(S[:, [0, 2]])
        mark(S[~((S[:, 1] < g + STEP + 0.03) | (S[:, 1] > g + 1.75))][:, [0, 2]])
    # what stands beyond the edge of the tile is not in these meshes: the plan of the neighbour
    for q in yards.panels:
        if q['what'] != 'wicket' and not yards.mine(q['m']):
            mark(q['a'] + (q['b'] - q['a']) * np.linspace(0, 1, 24)[:, None])
    for q in yards.stuff:
        if q[2] in props.COL and q[2] not in props.OPEN and not yards.mine(q[0].mean(0)):
            w, P, shape = window(q[0].min(0) - BODY, q[0].max(0) + BODY)
            if P.size:
                stuff[w] |= (in_poly(q[0].tolist(), P[:, 0], P[:, 1]) | (seg_dist(P, *q[1]) < BODY)).reshape(shape)
    if len(trees):
        mark(np.asarray(trees, np.float64), BODY + 0.12)
    for a, b in rails:
        a, b = np.array(a, np.float64), np.array(b, np.float64)
        mark(a + (b - a) * np.linspace(0, 1, max(2, int(np.hypot(*(b - a)) / 0.08) + 1))[:, None], 0.15)
    # the porches: how far their top is above the ground; a body gets up STEP
    up, flight = np.zeros((nz, nx)), np.zeros((nz, nx), bool)
    for q in flights:                                                   # and the first step from the ground
        H = np.array(q)
        w, P, shape = window(H.min(0), H.max(0))
        if P.size:
            flight[w] |= in_poly(H.tolist(), P[:, 0], P[:, 1]).reshape(shape)
    flight = flight.ravel()
    inside = lambda P: (P > np.array(yards.rect[:2]) + 0.02).all(1) & (P < np.array(yards.rect[2:]) - 0.02).all(1)

    def ground(P, more):                                                # a house at the edge stands on the ground of two tiles
        y = yards.height(P)
        for n in np.nonzero(~inside(P))[0].tolist():
            v = more(*P[n])
            y[n] = y[n] if v is None else v
        return y
    for q, more in steps:
        q = np.asarray(q, np.float64)
        w, P, shape = window(q[:, [0, 2]].min(0), q[:, [0, 2]].max(0))
        if P.size:
            m = in_poly(q[:, [0, 2]].tolist(), P[:, 0], P[:, 1])
            c, v = q.mean(0), np.zeros(len(P))
            if m.any():
                n = sum(np.cross(q[k] - q[0], q[k + 1] - q[0]) for k in range(1, len(q) - 1))
                v[m] = c[1] - ((P[m] - c[[0, 2]]) @ n[[0, 2]]) / n[1] - ground(P[m], more)
            up[w] = np.maximum(up[w], v.reshape(shape))
    up = up.ravel()
    free, seen = ~(house | stuff).ravel(), np.zeros(nx * nz, bool)
    for w in yards.R.ways:
        if w.cls != 'path':
            k = np.arange(0, w.L, 0.2)
            P = np.array([w.at(s)[:2] for s in k])
            i, j = np.round((P[:, 0] - x0) / step).astype(int), np.round((P[:, 1] - z0) / step).astype(int)
            m = (i > 0) & (i < nx - 1) & (j > 0) & (j < nz - 1)
            seen[(j * nx + i)[m]] = True
    seen &= free
    if not seen.any():                                                  # a tile of fields without a road: people come over the open land
        m = np.zeros((nz, nx), bool)
        m[[1, -2], 1:-1] = m[1:-1, [1, -2]] = True
        seen = m.ravel() & free
    edge = np.nonzero(seen)[0]
    rim = np.zeros((nz, nx), bool)
    rim[[0, -1]] = rim[:, [0, -1]] = True
    free &= ~rim.ravel()
    while len(edge):
        n = np.concatenate([edge + 1, edge - 1, edge + nx, edge - nx])
        edge = np.unique(n[free[n] & ~seen[n] & (np.abs(up[n] - np.tile(up[edge], 4)) <= np.where(flight[n] | np.tile(flight[edge], 4), FLIGHT, STEP))])
        seen[edge] = True
    seen, up, out = seen.reshape(nz, nx), up.reshape(nz, nx), []
    for bid, x, y, z, ux, uz, more in doors:
        ok = False
        for d in np.arange(0.4, 1.0, 0.1):                              # the landing before the door
            i, k = int(round((x + ux * d - x0) / step)), int(round((z + uz * d - z0) / step))
            if stuff[k, i] and d > 0.45:
                break
            if seen[k, i] and y - up[k, i] - float(ground(np.array([[x0 + step * i, z0 + step * k]]), more)[0]) <= STEP + 0.03:          # the sill lies 1 cm above the slab
                ok = True
                break
        if not ok:
            out.append((bid, round(float(x), 1), round(float(z), 1)))
    return out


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
