"""The sleeper depot on the railway sidings at Birķeneļu iela, state of September 2011 (AGENTS.md section 2s, no. 16).
By hand, a place to fight in the sector `sidings`.

    stacks   the wall of concrete sleepers along the tracks, 3.1 m high, in blocks with gaps               seen (photos of the road, 2011)
    train    the work train of a track gang: living coach, crane UK-25, platforms, wagons                  invented
    camp     the fire, the rails, the old sleepers, the tools between the tracks and the road              invented
    mast     the mast with floodlights                                                                     invented

The story: the gang lays the track anew. A panel hangs on the crane, half a platform is unloaded, the kettle stands on the fire:
they left in the middle of the shift.

Frame of the place: s along the tracks to the east, b across them to the south, metres from ORIGIN. The tracks are those of
the map (TRACKS); a vehicle stands on the line of its track. `build` is called by build_detail.street_of for each tile; a part
belongs to the tile of its centre. The vehicles are in detail_rail_stock.py.
"""
import functools
import json
import math
import os

import numpy as np

import detail_brick as db
import detail_rail_stock as stock
from detail_brick import CONCRETE, RUST, SHEET, ST, Frame, bar, drum, grey, h01, hexa, obox, tone

METAL, WOOD, LAMP = ST + 'metal', ST + 'wood', ST + 'lamp'
ORIGIN, ALONG = (-450.0, -482.0), (0.9363, -0.3511)
RECT = (-540.0, -560.0, -340.0, -420.0)
TRACKS = {2: 1082912006, 3: 1082912007, 4: 1082912004, 5: 462662154}         # from the gardens in the north to the road
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = Frame(*ORIGIN, *ALONG)
LAYER, PITCH, HALF = 0.27, 0.36, 1.35                                          # m: a layer with its battens, sleeper to sleeper, half a sleeper

# The stacks: (s of the west end, length, b, layers, the end with steps). Row A is the long wall of the photos; row B covers the train
STACKS = [(-52.0, 9.4, -13.2, 9, 'w'), (-40.4, 11.2, -13.3, 11, ''), (-27.0, 8.6, -13.1, 11, ''), (-16.2, 12.2, -13.3, 11, ''), (-1.6, 7.6, -13.2, 7, 'e'),
          (11.8, 11.5, -13.4, 11, ''), (25.6, 9.0, -13.5, 11, ''), (37.0, 12.6, -13.7, 10, 'e'), (58.0, 8.6, -14.0, 6, ''),
          (-38.5, 11.0, 3.7, 8, ''), (-3.2, 9.0, 3.5, 11, 'e'), (12.8, 8.0, 3.3, 9, ''), (42.0, 9.0, 3.0, 7, 'w'),
          (-27.5, 5.8, 20.4, 5, ''), (9.5, 7.2, 19.6, 6, 'e'), (26.0, 5.0, 20.8, 4, '')]      # those of row C are what the gang brings to the road
PLANKS = [(0, 1), (1, 2), (2, 3), (5, 6), (6, 7)]                             # boards from stack to stack: the way over the wall
# The vehicles: (track, s, function, arguments, half length over the couplers)
TRAIN = [(4, -52.0, 'crewcar', {}, 12.4), (4, -32.1, 'flatcar', dict(load='boxes'), 7.4), (4, -15.6, 'uk25', {}, 8.8), (4, 16.2, 'flatcar', dict(load='panels'), 7.4),
         (4, 31.3, 'boxcar', {}, 7.5), (3, -33.0, 'gondola', dict(load='ballast'), 7.2), (3, -10.5, 'flatcar', dict(load='sleepers'), 7.4),
         (3, 9.5, 'motor_trolley', {}, 1.6), (3, 48.0, 'tank', dict(tint='#3b3f3e'), 6.1), (3, 61.1, 'tank', dict(tint='#7d6a3c'), 6.1)]


@functools.lru_cache(None)
def _tracks():
    rails = {r['id']: r['pts'] for r in json.load(open(os.path.join(ROOT, 'data', 'town', 'town.json'), encoding='utf-8'))['rails']}
    return {k: np.array(rails[i], float) for k, i in TRACKS.items()}


def on_track(k, s):
    """The frame of a vehicle: the point of the track k at the station s, and its direction to the east."""
    u = np.array(ALONG) / math.hypot(*ALONG)
    P = _tracks()[k]
    t = (P - ORIGIN) @ u

    def at(q):
        for i in range(len(P) - 1):
            a, b = sorted((i, i + 1), key=lambda m: t[m])
            if t[a] <= q <= t[b]:
                return P[a] + (P[b] - P[a]) * (q - t[a]) / max(1e-9, t[b] - t[a])
        raise ValueError(f'track {k} does not reach {q}')
    d = at(s + 5.0) - at(s - 5.0)
    return Frame(*at(s), *d)


class Kit(db.Kit):
    def __init__(self, ij, ground, Shape):
        super().__init__(ij, ground, Shape)
        x0, z0, x1, z1 = ground.rect
        self._h = ground.sampler(max(RECT[0], x0 - 60), max(RECT[1], z0 - 60), min(RECT[2], x1 + 60), min(RECT[3], z1 + 60))
        self.plain, self.lights = Shape(), []                # plain: many equal bodies that cannot share a plane (the sleepers)

    def light(self, fr, a, b, h, kind='sodium'):
        """A light of the night (`extras.lit`): the page takes the nearest 8 of these and of the street lamps."""
        self.lights.append([*(round(v, 2) for v in fr.P(a, b, h)), kind])


def sleeper(sh, fr, a, b, h, k, w=0.145, t=0.095, tall=0.21, half=HALF):
    """A concrete sleeper across the frame: 10 triangles, no bottom."""
    c = [fr.P(a + i * w, b + j * half, h) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    hexa(sh, c + [fr.P(a + i * t, b + j * (half - 0.02), h + tall) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], CONCRETE, grey(k), 'y')


def stack(kit, n):
    """A stack of sleepers with battens between the layers. Its end with steps lets a player climb it: each step is one layer."""
    s0, L, b, layers, steps = STACKS[n]
    fr = Frame(*BASE.xz(s0 + L / 2, b), *ALONG)
    if not kit.mine(*fr.o):
        return
    run = 0.44                                                                # the depth of a step: a slope of 32 degrees
    fr.y = kit.floor(fr, -L / 2, L / 2, -HALF, HALF, 5) + 0.05
    ext = run * (layers - 1)
    west, east = -L / 2 - (ext if steps == 'w' else 0), L / 2 + (ext if steps == 'e' else 0)
    for q in np.arange(west + 0.5, east, 1.6):                                # old wooden sleepers under it
        obox(kit.deco, fr, q - 0.11, q + 0.11, -HALF - 0.1, HALF + 0.1, -0.25, 0.06, WOOD, (0.34, 0.29, 0.25), 'yY')
    for y in range(layers):
        h = 0.05 + LAYER * y
        a0, a1 = (-L / 2 - run * (layers - 1 - y) if steps == 'w' else -L / 2), (L / 2 + run * (layers - 1 - y) if steps == 'e' else L / 2)
        wet = 0.8 + 0.25 * h01('wet', n, y)
        for i in range(int((a1 - a0) / PITCH)):
            if y == layers - 1 and not steps and h01('gone', n, i) < 0.12:
                continue
            k = wet * (0.72 + 0.4 * h01('sl', n, y, i)) * (0.62 if h01('moss', n, i) < 0.12 else 1.0)
            sleeper(kit.plain, fr, a0 + 0.17 + PITCH * i, 0.05 * (h01('out', n, y, i) - 0.5), h, k)
        if y:
            for o in (-0.86, 0.86):                                           # the battens, sunk in both layers
                obox(kit.plain, fr, a0 + 0.02, a1 - 0.02, o - 0.05, o + 0.05, h - LAYER + 0.2, h + 0.01, WOOD, (0.55, 0.47, 0.38), 'yY')
        if y < layers - 1:
            obox(kit.plain, fr, a0 + 0.3, a1 - 0.3, -0.98, 0.98, h + 0.02, h + LAYER - 0.07, CONCRETE, (0.07, 0.07, 0.065), 'yY')       # the dark between the sleepers
    top = 0.05 + LAYER * (layers - 1) + 0.21
    obox(kit.col, fr, -L / 2, L / 2, -HALF, HALF, 0.0, top, CONCRETE)
    if steps:
        e = -1 if steps == 'w' else 1
        x0, x1 = e * L / 2, e * (L / 2 + (top + 0.12) * run / LAYER)      # to the ground: the first step alone is too high for a player
        c = [(x0, -HALF), (x1, -HALF), (x1, HALF), (x0, HALF)]
        hexa(kit.col, [fr.P(*q, -0.3) for q in c] + [fr.P(*q, v) for q, v in zip(c, (top, -0.12, -0.12, top))], CONCRETE, (1, 1, 1))
        kit.clear.append(fr.box(min(x0, x1) - 3.0, max(x0, x1) + 3.0, -HALF, HALF))
    kit.clear.append(fr.box(west - 0.6, east + 0.6, -HALF - 1.0, HALF + 1.0))


def planks(kit, m, n):
    """Three boards over the gap between two stacks of one row: with their own collision the way over the wall goes on."""
    A, B = STACKS[m], STACKS[n]
    s0, s1 = A[0] + A[1], B[0]
    fr = Frame(*BASE.xz((s0 + s1) / 2, (A[2] + B[2]) / 2), *ALONG)
    if not kit.mine(*fr.o):
        return
    ys = []
    for q in (A, B):
        f = Frame(*BASE.xz(q[0] + q[1] / 2, q[2]), *ALONG)
        ys.append(kit.floor(f, -q[1] / 2, q[1] / 2, -HALF, HALF, 5) + 0.05 + 0.05 + LAYER * (q[3] - 1) + 0.21)
    g, over = (s1 - s0) / 2, 0.7
    for k, o in enumerate((-0.31, 0.0, 0.31)):
        e0, e1 = g + over + 0.25 * h01('pl', m, k), g + over + 0.25 * h01('pl', n, k, 1)
        slope = (ys[1] - ys[0]) / (2 * g)
        p, q = fr.P(-e0, o, ys[0] + 0.03 - slope * 0.0), fr.P(e1, o, ys[1] + 0.03)
        bar(kit.deco, p, q, fr.dir(0, 1), 0.28, 0.045, WOOD, tuple(v * (0.8 + 0.4 * h01('pc', m, k)) for v in (0.75, 0.66, 0.52)))
    c = [fr.P(-g - over, -0.47, ys[0] - 0.02), fr.P(g + over, -0.47, ys[1] - 0.02), fr.P(g + over, 0.47, ys[1] - 0.02), fr.P(-g - over, 0.47, ys[0] - 0.02)]
    hexa(kit.col, c + [np.add(p, (0, 0.07, 0)) for p in c], WOOD, (1, 1, 1))


def vehicle(kit, k, s, name, args, half):
    fr = on_track(k, s)
    if not kit.mine(*fr.o):
        return
    ys = [kit.h(*fr.xz(a, 0.0)) for a in (-5.0, -2.0, 2.0, 5.0)]
    fr.y = float(np.mean([y for y in ys if y is not None]))
    getattr(stock, name)(kit, fr, **args)
    kit.clear.append(fr.box(-half, half, -2.6, 2.6))
    if name == 'crewcar':
        for a in (-6.0, 5.0):
            kit.light(fr, a, 2.6, 2.3)
    elif name == 'uk25':
        kit.light(fr, 15.0, 0.0, 5.6, 'led')
    elif name == 'boxcar':
        kit.light(fr, 0.0, 0.0, 3.4)


def mast(kit, s, b, H=17.0):
    """A lattice mast with two galleries of floodlights: the sign of the yard by day, its light at night."""
    fr = Frame(*BASE.xz(s, b), *ALONG)
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    fr.y = kit.floor(fr, -1.2, 1.2, -1.2, 1.2, 2, 0.5)
    w = lambda h: 0.95 - 0.6 * h / H
    zinc, rust = (0.75, 0.66, 0.6), (0.6, 0.45, 0.36)
    for i in (-1, 1):
        for j in (-1, 1):
            obox(so, fr, i * 0.95 - 0.28, i * 0.95 + 0.28, j * 0.95 - 0.28, j * 0.95 + 0.28, -0.6, 0.35, CONCRETE, grey(0.9), 'y')
            bar(so, fr.P(i * 0.95, j * 0.95, 0.34), fr.P(i * w(H), j * w(H), H), fr.dir(1, 0), 0.11, 0.11, RUST, zinc)
    hs = np.linspace(0.6, H, 11)
    for q, (h0, h1) in enumerate(zip(hs, hs[1:])):
        for (i0, j0), (i1, j1) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
            a, c = ((i0, j0), (i1, j1)) if q % 2 else ((i1, j1), (i0, j0))
            de.rod(fr.P(a[0] * w(h0), a[1] * w(h0), h0), fr.P(c[0] * w(h1), c[1] * w(h1), h1), 0.028, RUST, rust, 4, cap=False)
            de.rod(fr.P(i0 * w(h1), j0 * w(h1), h1), fr.P(i1 * w(h1), j1 * w(h1), h1), 0.024, RUST, rust, 4, cap=False)
    for y in np.arange(0.5, H, 0.32):                                         # the ladder on the side of the road
        de.rod(fr.P(-0.2, w(y) + 0.06, y), fr.P(0.2, w(y) + 0.06, y), 0.014, RUST, zinc, 4, cap=False)
    for g, h in enumerate((H - 3.6, H)):
        obox(so, fr, -1.1, 1.1, -1.1, 1.1, h, h + 0.05, RUST, zinc)
        P = [(-1.08, -1.08), (1.08, -1.08), (1.08, 1.08), (-1.08, 1.08)]
        for p, q in zip(P, P[1:] + P[:1]):
            for y in (0.5, 1.0):
                de.rod(fr.P(*p, h + y), fr.P(*q, h + y), 0.018, RUST, zinc, 4, cap=False)
            de.rod(fr.P(*p, h), fr.P(*p, h + 1.0), 0.02, RUST, zinc, 4, cap=False)
        for k, (i, j) in enumerate(((0.55, -1.3), (-0.55, -1.3), (0.5, 1.3), (-0.5, 1.3)) if g else ((-1.3, -0.4), (1.3, -0.4), (1.3, 0.5))):      # a floodlight looks down and out
            n = np.array((i if abs(i) > 1 else 0.0, j if abs(j) > 1 else 0.0)) / 1.3
            p, q = (i, j, h + 0.75), (i + n[0] * 0.3, j + n[1] * 0.3, h + 0.6)
            bar(de, fr.P(*p), fr.P(*q), fr.dir(-n[1], n[0]), 0.46, 0.4, METAL, tone(METAL, '#5b6164'))
            e = np.array(q) + 0.006 * np.array((n[0], n[1], -0.5))
            bar(de, fr.P(*e), fr.P(*(e + 0.02 * np.array((n[0], n[1], -0.5)))), fr.dir(-n[1], n[0]), 0.4, 0.34, LAMP, (1.0, 0.95, 0.82))
    for a, b in ((-9.0, -6.0), (4.0, -6.5), (-7.0, 7.0)):                        # a lamp of the page reaches about 12 m: its beams end here
        kit.light(fr, a, b, 5.5, 'led')


def rails(kit, s, b, n, turn=0.0):
    """A pile of rails of 12.5 m: low cover."""
    fr = Frame(*BASE.xz(s, b), *ALONG)
    fr = Frame(*fr.o, *fr.dir(math.cos(turn), math.sin(turn))[[0, 2]])
    if not kit.mine(*fr.o):
        return
    fr.y = kit.floor(fr, -6.2, 6.2, -0.6, 0.6, 6, 0.8) + 0.02
    for a in (-4.6, 0.2, 4.9):
        obox(kit.solid, fr, a - 0.1, a + 0.1, -0.85, 0.85, -0.3, 0.14, WOOD, (0.4, 0.34, 0.28), 'y')
    for y in range(3):
        for i in range(n - y):
            o, e = -0.16 * (n - y) + 0.32 * i + 0.16, 0.25 * (h01('rl', s, y, i) - 0.5)
            k = 0.7 + 0.5 * h01('rk', s, y, i)
            h = 0.146 + 0.186 * y
            for w, h0, h1 in ((0.07, 0.0, 0.03), (0.011, 0.024, 0.14), (0.036, 0.134, 0.18)):        # the foot, the web, the head
                obox(kit.deco, fr, -6.25 + e + (0.01 if w < 0.02 else 0), 6.25 + e - (0.01 if w < 0.02 else 0), o - w, o + w, h + h0, h + h1, RUST, (0.62 * k, 0.46 * k, 0.36 * k), 'y' if w < 0.07 else '')
    obox(kit.col, fr, -6.25, 6.25, -0.16 * n - 0.07, 0.16 * n + 0.07, 0.0, 0.7, RUST)


def panels(kit, s, b, n, turn=0.0):
    """Old track panels with wooden sleepers, one on the other: a wall of 0.37 m for each, one can look and shoot through it."""
    fr = Frame(*BASE.xz(s, b), *ALONG)
    fr = Frame(*fr.o, *fr.dir(math.cos(turn), math.sin(turn))[[0, 2]])
    if not kit.mine(*fr.o):
        return
    fr.y = kit.floor(fr, -6.3, 6.3, -1.3, 1.3, 6, 0.85)
    for k in range(n):
        o = 0.25 * (h01('pn', s, k) - 0.5)
        stock.track_panel(kit, fr, -6.25 + o, 6.25 + o, 0.01 + 0.364 * k, 'wood')


def heap(kit, s, b, r, h, seed):
    """Old wooden sleepers thrown on a heap: cover of 1.2 m with a broken line."""
    fr = Frame(*BASE.xz(s, b), *ALONG)
    if not kit.mine(*fr.o):
        return
    fr.y = kit.floor(fr, -r, r, -r, r, 4, 0.6)
    rnd = np.random.default_rng(seed)
    for k in range(int(34 * r / 2)):
        t = rnd.uniform(-0.5, 0.5) + (math.pi / 2 if rnd.random() < 0.3 else 0)
        q = k / (34 * r / 2)
        d = (1 - q) * r * 0.75
        a, c, y = rnd.uniform(-d, d), rnd.uniform(-d, d), 0.1 + (h - 0.2) * q + rnd.uniform(-0.05, 0.05)
        v, tilt = np.array((math.cos(t), math.sin(t))) * 1.3, rnd.uniform(-0.28, 0.28)
        m = rnd.uniform(0.6, 1.25)
        bar(kit.solid, fr.P(a - v[0], c - v[1], y - tilt), fr.P(a + v[0], c + v[1], y + tilt), fr.dir(-v[1], v[0]), 0.24, 0.16, WOOD, (0.36 * m, 0.3 * m, 0.25 * m))


def camp(kit, s, b):
    """Where the gang ate an hour ago: a ring of sleepers round the fire, the kettle on its stand, one jacket, a game of dominoes."""
    fr = Frame(*BASE.xz(s, b), *ALONG)
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    fr.y = kit.floor(fr, -2.5, 2.5, -2.5, 2.5, 4, 0.7)
    for k, (a, c, t) in enumerate(((0.1, -1.9, 0.08), (-2.0, 0.2, 1.45), (1.95, 0.5, 1.75))):       # three benches
        v = (math.cos(t), math.sin(t))
        for o in (-0.8, 0.8):
            bar(so, fr.P(a + v[0] * o + v[1] * 0.3, c + v[1] * o - v[0] * 0.3, 0.08), fr.P(a + v[0] * o - v[1] * 0.3, c + v[1] * o + v[0] * 0.3, 0.08), fr.dir(*v), 0.22, 0.24, CONCRETE, grey(0.8))
        bar(so, fr.P(a - v[0] * 1.3, c - v[1] * 1.3, 0.29), fr.P(a + v[0] * 1.3, c + v[1] * 1.3, 0.29), fr.dir(-v[1], v[0]), 0.25, 0.165, WOOD, (0.4, 0.33, 0.27))
    for k in range(9):                                                        # the stones, the coals, the burnt boards
        t = 2 * math.pi * k / 9
        q = 0.11 + 0.05 * h01('st', k)
        obox(so, fr, 0.52 * math.cos(t) - q, 0.52 * math.cos(t) + q, 0.52 * math.sin(t) - q, 0.52 * math.sin(t) + q * 0.8, -0.1, 0.12 + 0.07 * h01('sh', k), CONCRETE, grey(0.5 + 0.3 * h01('sc', k)), 'y')
    drum(de, fr, 0.0, 0.0, 0.42, 0.3, -0.05, 0.07, LAMP, (1.0, 0.28, 0.05), 9, 'Y')
    for k in range(5):
        t = 1.3 * k
        bar(de, fr.P(0.45 * math.cos(t), 0.45 * math.sin(t), 0.06), fr.P(0.04 * math.cos(t), 0.04 * math.sin(t), 0.3), fr.dir(-math.sin(t), math.cos(t)), 0.07, 0.06, WOOD, (0.1, 0.09, 0.08))
    for a in (-0.62, 0.62):                                                   # two forks of rail steel and the bar with the kettle
        de.rod(fr.P(a, 0.0, 0.0), fr.P(a, 0.0, 0.95), 0.018, RUST, (0.5, 0.38, 0.3), 5)
    de.rod(fr.P(-0.72, 0.0, 0.94), fr.P(0.72, 0.0, 0.94), 0.014, RUST, (0.45, 0.36, 0.3), 5)
    de.rod(fr.P(0.0, 0.0, 0.94), fr.P(0.0, 0.0, 0.72), 0.006, RUST, (0.4, 0.3, 0.25), 4)
    drum(de, fr, 0.0, 0.0, 0.14, 0.1, 0.46, 0.66, METAL, tone(METAL, '#39424a'), 10, 'yY')
    obox(so, fr, 1.0, 1.5, -2.95, -2.5, 0.0, 0.42, WOOD, (0.7, 0.6, 0.45))      # a crate as the table of the dominoes
    for k in range(7):
        de.box(0, 0, 0, 0.05, 0.012, 0.025, METAL, tone(METAL, '#d9d4c4'), 'y', (*np.add(fr.P(1.08 + 0.055 * k, -2.8 + 0.05 * (k % 3), 0.42), 0), 0.5 * k))
    bar(de, fr.P(-2.1, 1.1, 0.375), fr.P(-2.0, 0.5, 0.385), fr.dir(1, 0), 0.42, 0.025, SHEET, tone(SHEET, '#d8641e'))         # an orange vest on the bench
    kit.light(fr, 0.0, 0.0, 1.0)


def drums(kit, s, b):
    """Cable drums and barrels: single cover between the train and the road."""
    fr = Frame(*BASE.xz(s, b), *ALONG)
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    fr.y = kit.floor(fr, -2, 2, -1, 1, 3, 0.7)
    wood = lambda k: tuple(v * k for v in (0.62, 0.54, 0.42))
    for a, c, r, t in ((-1.2, 0.0, 0.8, 0.2), (1.0, 0.4, 0.62, 1.3)):           # one stands, its axle across
        v = fr.dir(math.cos(t), math.sin(t))
        m = np.array(fr.P(a, c, r))
        so.rod(m - v * 0.42, m - v * 0.34, r, WOOD, wood(1.0), 16)
        so.rod(m + v * 0.34, m + v * 0.42, r, WOOD, wood(0.9), 16)
        so.rod(m - v * 0.345, m + v * 0.345, r * 0.6, RUST, (0.16, 0.16, 0.17), 14, cap=False)
    for k, (a, c) in enumerate(((2.6, -0.5), (3.25, -0.3), (2.95, 0.25))):
        drum(so, fr, a, c, 0.29, 0.29, -0.05, 0.86, METAL, tone(METAL, ('#40586a', '#7a3526', '#5d5f4a')[k]), 14, 'Y')
        for y in (0.27, 0.55):
            drum(de, fr, a, c, 0.302, 0.302, y, y + 0.03, METAL, tone(METAL, ('#40586a', '#7a3526', '#5d5f4a')[k], 0.8), 14)


def parts(kit):
    for n in range(len(STACKS)):
        stack(kit, n)
    for m, n in PLANKS:
        planks(kit, m, n)
    for v in TRAIN:
        vehicle(kit, *v)
    mast(kit, 34.0, 14.5)
    rails(kit, -22.0, 12.6, 4, 0.03)
    rails(kit, 6.0, 12.2, 3, -0.05)
    heap(kit, 22.0, 13.0, 2.0, 1.25, 5)
    heap(kit, -54.0, 12.8, 1.8, 1.1, 8)
    panels(kit, -46.0, 18.6, 4, 0.06)
    panels(kit, 40.0, 20.0, 3, -0.1)
    camp(kit, -6.0, 16.5)
    drums(kit, -36.0, 14.0)
    drums(kit, 46.0, 11.5)


def outlines(x0, z0, x1, z1):
    """The ground plans of the parts for build_detail.keep_clear: no plants and no wagon of the builder in them."""
    out = []

    def ring(fr, a0, a1, b0, b1):
        out.append([fr.xz(a0, b0), fr.xz(a1, b0), fr.xz(a1, b1), fr.xz(a0, b1)])
    for s0, L, b, layers, steps in STACKS:
        e = 0.44 * (layers - 1)
        ring(BASE, s0 - 1.0 - (e if steps == 'w' else 0), s0 + L + 1.0 + (e if steps == 'e' else 0), b - HALF - 0.5, b + HALF + 0.5)
    for k, s, name, _, half in TRAIN:
        ring(on_track(k, s), -half, half, -1.7, 1.7)
    ring(on_track(4, -52.0), -13.0, 13.0, 1.7, 4.4)                            # the steps of the coach
    ring(on_track(4, 31.3), -1.4, 1.4, -5.0, 5.0)                              # the ramps of the wagon
    for s, b, r, q in ((34.0, 14.5, 1.6, 1.6), (-22.0, 12.6, 6.5, 1.0), (6.0, 12.2, 6.5, 1.0), (22.0, 13.0, 2.6, 2.6), (-54.0, 12.8, 2.5, 2.5), (-6.0, 16.5, 3.6, 3.4),
                       (-46.0, 18.6, 7.0, 2.4), (40.0, 20.0, 7.0, 2.6), (-34.5, 14.0, 3.4, 1.6), (47.5, 11.5, 3.4, 1.6)):
        ring(BASE, s - r, s + r, b - q, b + q)
    return [r for r in out if any(x0 - 40 < x < x1 + 40 and z0 - 40 < z < z1 + 40 for x, z in r)]


def build(i, j, ground, add, Shape):
    """The parts of the depot in the tile (i, j) through `add`: the rectangles without trees and the lights, for the extras."""
    r = ground.rect
    if r[0] >= RECT[2] or r[2] <= RECT[0] or r[1] >= RECT[3] or r[3] <= RECT[1]:
        return {}
    kit = Kit((i, j), ground, Shape)
    parts(kit)
    return db.emit(kit, 'rw', add)
