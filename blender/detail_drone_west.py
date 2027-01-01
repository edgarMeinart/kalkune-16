"""The parts of the zone West (the tiles with i <= 10) for the scenes of data/detail/drone/west.json (detail_drone.py): what the
people of Griva, the soldiers at the bridge and the keepers of the prison left behind, late October 2011.
PARTS = {name: build(g)}, COL, RADIUS: see detail_drone.py. x = the length, the front looks to +z, the measures are real ones.
Everything is invented: no real unit, maker or name.
"""
import functools
import json
import math
import os

import numpy as np

import detail_field_props as fp
from detail_field_props import BRICK, CONCRETE, DARK, HAY, MESH, METAL, OLD, RUST, WOOD, h01, lin, shade

BLACK, STEEL, ZINC, WHITE = (0.045, 0.045, 0.045), (0.36, 0.37, 0.38), (0.55, 0.57, 0.58), (0.78, 0.78, 0.75)
RUSTY = (0.95, 0.85, 0.78)
KHAKI, JUTE, OLIVE = '#5d5b3c', '#8b7b58', '#3f4630'


def cloth(h):
    """The colour of a cloth: it is drawn with the picture of the concrete (Shape.emit), a fine grain."""
    return tuple(min(3.2, v / 0.26) for v in lin(h))


def turned(g, at):
    """A view of `g` that draws in the frame (x, y, z, yaw, lean about x, lean about z), in radians."""
    x, y, z, yaw, rx, rz = (*at, 0, 0, 0)[:6]
    c = lambda a: (math.cos(a), math.sin(a))
    (ca, sa), (cb, sb), (cy, sy) = c(rx), c(rz), c(yaw)
    T = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]]) @ np.array([[cb, -sb, 0], [sb, cb, 0], [0, 0, 1]])

    class View:
        def quad(self, pts, mat, tint=(1, 1, 1), uv=None):
            g.quad((np.asarray(pts, np.float64) @ T.T + (x, y, z)).tolist(), mat, tint, uv)
    v = View()
    import detail_street
    for name in ('box', 'tube', 'rod', 'wheel'):
        setattr(v, name, getattr(detail_street.Shape, name).__get__(v))
    return v


def loft(g, rings, mat, tint, seed='l', by=0.08, caps=True):
    """A skin over rings of the same number of points."""
    n = len(rings[0])
    for k, (a, b) in enumerate(zip(rings, rings[1:])):
        for q in range(n):
            m = (q + 1) % n
            g.quad([a[q], a[m], b[m], b[q]], mat, shade(tint, seed, k, q, by=by))
    if caps:
        g.quad(rings[0][::-1], mat, tint)
        g.quad(rings[-1], mat, tint)


def bar(g, pts, r, mat, tint, n=3, close=False):
    """A bent wire or pipe through the points, its corners mitred: two rods that end in each other have faces almost in one plane there."""
    P = np.asarray(pts, np.float64)
    m = len(P)
    way = [P[(k + 1) % m] - P[k - 1] if close or 0 < k < m - 1 else P[1] - P[0] if k == 0 else P[-1] - P[-2] for k in range(m)]
    side = np.cross(way[0], (0.0, 1.0, 0.0) if abs(way[0][1]) < 0.9 * np.linalg.norm(way[0]) else (1.0, 0.0, 0.0))
    rings = []
    for c, d in zip(P, way):
        d = d / np.linalg.norm(d)
        side = side - d * (side @ d)
        side = side / np.linalg.norm(side)
        up = np.cross(d, side)
        rings.append([tuple(c + r * (math.cos(6.283 * q / n) * side + math.sin(6.283 * q / n) * up)) for q in range(n)])
    for a, b in zip(rings, rings[1:] + (rings[:1] if close else [])):
        for q in range(n):
            g.quad([a[q], a[(q + 1) % n], b[(q + 1) % n], b[q]], mat, tint)


def heap(g, rx, rz, h, mat, tint, seed, x=0.0, y=0.0, z=0.0, n=14):
    """A round heap with soft shoulders: a grave, a folded blanket."""
    R = [[(x + rx * r * (1 + 0.10 * (h01(seed, q) - 0.5)) * math.cos(6.283 * q / n), y + h * t * (1 + 0.16 * (h01(seed, q, r) - 0.5)) - (0.05 if t == 0 else 0), z - rz * r * (1 + 0.10 * (h01(seed, q) - 0.5)) * math.sin(6.283 * q / n)) for q in range(n)]
         for r, t in ((1.0, 0.0), (0.84, 0.55), (0.58, 0.88), (0.24, 1.0))]
    loft(g, R, mat, tint, seed, 0.10, caps=False)
    g.quad(R[-1], mat, tint)


def _bag(g, x, y, z, yaw, seed, L=0.58, W=0.34, H=0.17, tint=JUTE):
    """A filled sand bag, flat, with narrow ends."""
    v = turned(g, (x, y, z, yaw))
    ring = lambda px, k: [(px, H / 2 + k * H / 2 * s, k ** 0.6 * W / 2 * c) for c, s in ((0.72, 1), (-0.72, 1), (-1, 0), (-0.72, -1), (0.72, -1), (1, 0))]
    loft(v, [ring(-L / 2, 0.55), ring(-L * 0.33, 1.0), ring(L * 0.33, 1.0), ring(L / 2, 0.55)], CONCRETE, shade(cloth(tint), seed, by=0.14), seed, 0.05)


def _bag_row(g, x0, x1, z, rows, seed, step=0.55, gap=()):
    for r in range(rows):
        shift = 0.0 if r % 2 else step / 2
        x = x0 + step / 2 + shift * 0.5
        k = 0
        while x < x1 - 0.12 - shift * 0.5:
            if not any(a < x < b and r >= q for a, b, q in gap):
                _bag(g, x, r * 0.158 - 0.03 + 0.008 * h01(seed, k, r, 'y'), z + 0.03 * (h01(seed, r, k) - 0.5), 0.10 * (h01(seed, k, r) - 0.5), f'{seed}{r}{k}', L=0.535)
            x += step
            k += 1


def sandbags(g):
    """A breastwork of sand bags, 3.3 m long and 1.1 m high, with a notch for a weapon."""
    _bag_row(g, -1.65, 1.65, 0.0, 7, 'sb', gap=((-0.3, 0.3, 5),))
    _bag_row(g, -1.65, 1.65, 0.385, 2, 'sc')
    _bag(g, 0.9, 0.0, -0.62, 1.1, 'loose')


def sandbag_nest(g):
    """A round nest of sand bags, 1.1 m high, open at the back."""
    R = 1.75
    for r in range(7):
        n = 14
        for k in range(n):
            a = -2.25 + 4.5 * (k + 0.5 * (r % 2) + 0.25) / n
            if r == 6 and k in (6, 7):
                continue
            _bag(g, R * math.sin(a), r * 0.158 - 0.03 + 0.008 * h01('n', k, r), R * math.cos(a), a, f'n{r}{k}', L=0.545)
    for k in range(4):                                           # a pallet as the floor
        g.box(-0.6, 0.06, -0.55 + 0.29 * k, 0.6, 0.09, -0.33 + 0.29 * k, WOOD, shade(OLD, k), skip='y')
    for x in (-0.5, 0.5):
        g.box(x - 0.05, -0.05, -0.5, x + 0.05, 0.06, 0.5, WOOD, DARK, skip='yY')


def hedgehog(g):
    """An anti-tank hedgehog of three rails."""
    h = 0.62
    for k in range(3):
        a = k * 2.0944
        d = np.array([math.cos(a) * 0.79, 0.613, math.sin(a) * 0.79])
        c = np.array([0.063 * math.cos(a + 1.57), h, 0.063 * math.sin(a + 1.57)])
        A, B = c - d * 0.98, c + d * 0.98
        u = np.cross(d, (0, 1, 0))
        u /= np.linalg.norm(u)
        w = np.cross(d, u)
        t = shade((0.85, 0.78, 0.72), k)
        for p, q, r, s in ((0.07, 0.008, 0, 0), (0.008, 0.051, 0, 0), (0.07, 0.008, 0, 0.11)):           # the web and the two flanges of the beam
            o = w * (0.055 if s else -0.055 if p > 0.05 else 0.0)
            f = lambda i, j: (o + u * i * p + w * j * q)
            C = [f(-1, -1), f(1, -1), f(1, 1), f(-1, 1)]
            for m in range(4):
                n = (m + 1) % 4
                g.quad([A + C[m], A + C[n], B + C[n], B + C[m]], RUST, t)
            g.quad([A + C[m] for m in (3, 2, 1, 0)], RUST, t)
            g.quad([B + C[m] for m in range(4)], RUST, t)
    g.box(-0.16, h - 0.16, -0.16, 0.16, h + 0.16, 0.16, RUST, (0.6, 0.55, 0.5), at=(0, 0, 0, 0.5))


def wire(g):
    """A coil of barbed wire, 4 m long and 0.9 m high, on three stakes."""
    R, n, turns = 0.44, 10, 11
    P = [(-2.0 + 4.0 * k / (n * turns), R + 0.01 + R * math.sin(6.283 * k / n), R * math.cos(6.283 * k / n) * (1 + 0.1 * h01('w', k // n))) for k in range(n * turns + 1)]
    for k, (a, b) in enumerate(zip(P, P[1:])):
        g.rod(a, b, 0.0065, RUST, (1.3, 1.2, 1.1), 3, cap=False)
        if k % 3 == 0:
            g.rod((a[0] - 0.03, a[1] - 0.03, a[2]), (a[0] + 0.03, a[1] + 0.03, a[2]), 0.004, METAL, STEEL, 3, cap=False)
    for x in (-1.9, 0.05, 1.9):
        g.rod((x, -0.35, 0.0), (x + 0.03, 1.15, 0.02), 0.014, RUST, RUSTY, 5)
    for y in (0.5, 1.02):
        g.rod((-1.88, y, 0.01), (1.92, y, 0.01), 0.004, RUST, RUSTY, 3, cap=False)


def block(g):
    """A foundation block of concrete, 2.4 x 0.6 x 0.6 m, with its two lifting eyes."""
    c = (0.95, 0.95, 0.92)
    g.box(-1.2, -0.06, -0.3, 1.2, 0.56, 0.3, CONCRETE, c, skip='yY')
    g.quad([(-1.2, 0.56, 0.3), (1.2, 0.56, 0.3), (1.2, 0.56, -0.3), (-1.2, 0.56, -0.3)], CONCRETE, (1.05, 1.05, 1.0))
    for x in (-0.7, 0.7):
        g.rod((x - 0.07, 0.55, 0), (x, 0.66, 0), 0.008, RUST, RUSTY, 4)
        g.rod((x, 0.66, 0), (x + 0.07, 0.55, 0), 0.008, RUST, RUSTY, 4)


def tent(g):
    """An army tent of 4 x 5 m, 2.6 m high: canvas on a ridge pole, the front open, one wall torn. A person walks in."""
    k, dark = cloth(KHAKI), cloth('#4b4a31')
    W, L, e, r = 2.0, 2.5, 1.25, 2.55
    n = 8
    zs = [-L + 2 * L * q / n for q in range(n + 1)]
    sag = lambda z: 0.10 * (1 - math.cos(2 * math.pi * (z + L) / (2 * L))) / 2
    for sg in (-1, 1):
        for q in range(n):
            a, b = zs[q], zs[q + 1]
            P = [(0, r - sag(a), a), (0, r - sag(b), b), (sg * W * 0.5, (r + e) / 2 - 0.05 - sag(b), b), (sg * W * 0.5, (r + e) / 2 - 0.05 - sag(a), a)]
            g.quad(P, CONCRETE, shade(k, sg, q, by=0.06))
            Q = [P[3], P[2], (sg * (W + 0.15), e - 0.08 - 0.5 * sag(b), b), (sg * (W + 0.15), e - 0.08 - 0.5 * sag(a), a)]
            g.quad(Q, CONCRETE, shade(k, sg, q, 1, by=0.06))
            if not (sg > 0 and q in (2, 3)):                                       # the torn wall
                g.quad([(sg * W, e, a), (sg * W, e, b), (sg * (W + 0.04 * h01(q)), -0.03, b), (sg * (W + 0.04 * h01(q - 1)), -0.03, a)], CONCRETE, shade(dark, sg, q, 2, by=0.06))
        for z in (-L, 0.0, L):
            g.rod((sg * (W - 0.03), -0.2, z * 0.985), (sg * (W - 0.03), e, z * 0.985), 0.022, WOOD, OLD, 5)
            g.rod((sg * (W + 0.12), e - 0.10, z), (sg * (W + 1.15), -0.02, z * 1.08), 0.006, HAY, (1.3, 1.2, 1.0), 3, cap=False)
            g.rod((sg * (W + 1.10), 0.16, z * 1.08), (sg * (W + 1.22), -0.2, z * 1.08), 0.018, WOOD, OLD, 4)
    for z in (-L + 0.04, L - 0.04):
        g.rod((0, -0.2, z), (0, r + 0.10, z), 0.032, WOOD, OLD, 6)
    g.rod((0, r - 0.03, 0.02 - L), (0, r - 0.03, L - 0.02), 0.026, WOOD, OLD, 6)
    z = -L
    g.quad([(-W, -0.03, z), (W, -0.03, z), (W, e, z), (0, r, z), (-W, e, z)], CONCRETE, dark)
    z = L                                                                          # the front: the two flaps are tied to the sides
    for sg in (-1, 1):
        g.quad([(sg * W, -0.03, z), (sg * 1.25, -0.03, z + 0.12), (sg * 0.95, 1.1, z + 0.10), (sg * 0.55, r - 0.62, z), (sg * W, e, z)], CONCRETE, shade(dark, sg))
    g.quad([(0, r, z), (-0.62, r - 0.50, z), (0.0, r - 0.66, z + 0.05), (0.62, r - 0.50, z)], CONCRETE, k)


def cot(g):
    """A folding bed with an army blanket thrown back."""
    for x in (-0.9, 0.9):
        for sg in (-1, 1):
            g.rod((x, -0.03, sg * 0.34), (x, 0.38, -sg * 0.30), 0.014, METAL, STEEL, 5)
        g.rod((x * 1.03, 0.372, -0.34), (x * 1.03, 0.372, 0.34), 0.012, METAL, STEEL, 6)
    for z in (-0.34, 0.34):
        g.rod((-0.95, 0.38, z), (0.95, 0.38, z), 0.016, METAL, STEEL, 5)
    n = 5
    for q in range(n):
        a, b = -0.93 + 1.86 * q / n, -0.93 + 1.86 * (q + 1) / n
        s = lambda x: 0.392 - 0.07 * (1 - (x / 0.93) ** 2)
        g.quad([(a, s(a), 0.33), (b, s(b), 0.33), (b, s(b), -0.33), (a, s(a), -0.33)], CONCRETE, cloth('#6d6a4a'))
        if q < 3:
            t = lambda x, z: s(x) + 0.05 + 0.03 * math.sin(7 * x + 5 * z)
            g.quad([(a, t(a, 0.38), 0.38), (b, t(b, 0.38), 0.38), (b, t(b, -0.3), -0.30), (a, t(a, -0.3), -0.30)], CONCRETE, shade(cloth('#4a4d52'), q))
            g.quad([(a, 0.16 + 0.05 * h01(q), 0.42), (b, 0.16 + 0.05 * h01(q + 1), 0.42), (b, t(b, 0.38), 0.38), (a, t(a, 0.38), 0.38)], CONCRETE, shade(cloth('#4a4d52'), q, 1))
    _bag(g, 0.72, 0.36, 0.0, 1.571, 'pillow', L=0.52, W=0.34, H=0.12, tint='#b9b4a2')


def stretcher(g):
    """A stretcher on the ground, its canvas stained."""
    for z in (-0.28, 0.28):
        g.rod((-1.12, 0.15, z), (1.12, 0.15, z), 0.018, WOOD, OLD, 5)
        for x in (-0.75, 0.75):
            g.rod((x, 0.0, z), (x, 0.15, z), 0.012, METAL, STEEL, 4, cap=False)
    tint = (cloth('#7d7a5c'), cloth('#5a3a2c'), cloth('#7d7a5c'))
    for q in range(3):
        a, b = -0.9 + 0.6 * q, -0.3 + 0.6 * q
        g.quad([(a, 0.145, 0.27), (b, 0.145, 0.27), (b, 0.115, 0.0), (a, 0.115, 0.0)], CONCRETE, tint[q])
        g.quad([(a, 0.115, 0.0), (b, 0.115, 0.0), (b, 0.145, -0.27), (a, 0.145, -0.27)], CONCRETE, tint[q])


def body(g):
    """A dead person under a blanket: only the shape of it."""
    prof = ((-0.95, 0.13, 0.03), (-0.84, 0.17, 0.24), (-0.62, 0.15, 0.13), (-0.45, 0.28, 0.20), (0.0, 0.27, 0.17), (0.45, 0.22, 0.14), (0.78, 0.17, 0.11), (0.92, 0.16, 0.20), (1.0, 0.12, 0.02))
    R = [[(x, 0.0, w + 0.10), (x, 0.75 * h, 0.8 * w), (x, h, 0.0), (x, 0.75 * h, -0.8 * w), (x, 0.0, -w - 0.10)] for x, w, h in prof]
    c = cloth('#8f8b7c')
    for k, (a, b) in enumerate(zip(R, R[1:])):
        for q in range(4):
            g.quad([a[q], b[q], b[q + 1], a[q + 1]], CONCRETE, shade(c, k, q, by=0.10))


def field_kitchen(g):
    """A field kitchen on two wheels: the boiler, the chimney, the lid stands open; the soup froze long ago."""
    gr = lin(OLIVE)
    for sg in (-1, 1):
        g.wheel(0.0, 0.42, sg * 0.86 - 0.10, sg * 0.86 + 0.10, 0.42, METAL, BLACK, 14)
        n = 10
        g.quad([(0.22 * math.cos(6.283 * q / n), 0.42 + 0.22 * math.sin(6.283 * q / n), sg * 0.965) for q in range(n)][::sg], METAL, gr)
        g.box(-0.62, 0.88, sg * 0.86 - 0.14, 0.62, 0.91, sg * 0.86 + 0.14, METAL, gr)
        g.rod((-1.1, 0.55, sg * 0.5), (-2.35, 0.48, 0.0), 0.035, METAL, gr, 5)
    g.rod((0, 0.42, -0.8), (0, 0.42, 0.8), 0.045, METAL, BLACK, 6)
    g.box(-1.15, 0.52, -0.62, 1.15, 0.62, 0.62, METAL, shade(gr, 1))
    g.tube(-0.25, 0, 0.62, 1.28, 0.58, 0.60, METAL, shade(gr, 2), 14)                     # the boiler
    g.tube(-0.25, 0, 1.281, 1.33, 0.50, 0.50, METAL, STEEL, 14)
    g.quad([(-0.25 + 0.44 * math.cos(6.283 * q / 12), 1.335, -0.44 * math.sin(6.283 * q / 12)) for q in range(12)], HAY, (0.55, 0.42, 0.28))
    v = turned(g, (-0.25, 1.33, -0.50, 0, -1.2))                                          # the lid on its hinge
    v.tube(0, 0.5, 0.0, 0.05, 0.50, 0.46, METAL, shade(gr, 3), 14)
    v.quad([(0.5 * math.cos(6.283 * q / 14), -0.002, 0.5 + 0.5 * math.sin(6.283 * q / 14)) for q in range(14)], METAL, STEEL)
    g.box(0.45, 0.60, -0.55, 1.05, 1.18, 0.55, METAL, shade(gr, 4), skip='y')
    g.box(0.55, 0.70, 0.54, 0.95, 1.02, 0.57, METAL, BLACK, skip='z')
    g.tube(0.62, -0.35, 1.18, 2.35, 0.07, 0.07, RUST, RUSTY, 8)
    g.tube(0.62, -0.35, 2.40, 2.52, 0.14, 0.02, RUST, RUSTY, 8)
    g.rod((-2.3, 0.45, 0), (-2.3, -0.1, 0), 0.03, METAL, gr, 5)
    for x in (0.9,):
        for z in (-0.5, 0.5):
            g.rod((x, 0.55, z), (x, -0.05, z), 0.025, METAL, gr, 5)


def water_tank(g):
    """The yellow drum of the kvass seller on its trailer: now it has the drinking water."""
    y = lin('#b8862a')
    n = 16
    R = 0.62
    ring = lambda x, r: [(x, 1.25 + r * math.sin(6.283 * q / n), r * math.cos(6.283 * q / n)) for q in range(n)]
    loft(g, [ring(-1.15, 0.30), ring(-1.02, R), ring(1.02, R), ring(1.15, 0.30)], METAL, y, 'kv', 0.05)
    g.box(-1.1, 0.60, -0.5, 1.1, 0.68, 0.5, METAL, STEEL)
    for sg in (-1, 1):
        g.wheel(0.1, 0.33, sg * 0.72 - 0.09, sg * 0.72 + 0.09, 0.33, METAL, BLACK, 14)
        g.box(-0.35, 0.70, sg * 0.72 - 0.12, 0.55, 0.73, sg * 0.72 + 0.12, METAL, shade(y, sg))
        g.rod((-1.1, 0.62, sg * 0.4), (-2.1, 0.50, 0.0), 0.03, METAL, STEEL, 5)
    g.rod((-2.05, 0.5, 0), (-2.05, -0.08, 0), 0.03, METAL, STEEL, 5)
    g.rod((0.95, 0.62, 0), (0.95, -0.05, 0), 0.03, METAL, STEEL, 5)
    g.tube(0, 0, 1.84, 1.95, 0.20, 0.20, METAL, STEEL, 10)
    g.box(1.10, 0.85, -0.35, 1.45, 0.89, 0.35, METAL, STEEL)                               # the shelf with the tap
    g.rod((1.14, 1.10, 0), (1.32, 1.10, 0), 0.02, METAL, ZINC, 6)
    g.rod((1.30, 1.10, 0), (1.30, 1.00, 0), 0.016, METAL, ZINC, 6)
    from detail_things import _name_plate
    _name_plate(turned(g, (0, 0, 0.585, 0)), 'KVASS', 1.25, 0.34, 'town')


def bucket_row(g):
    """Cans and buckets that wait in the queue for the water."""
    for k, (x, z) in enumerate(((-1.5, 0.05), (-1.05, -0.08), (-0.6, 0.06), (-0.1, 0.0), (0.42, 0.10), (0.9, -0.05), (1.5, 0.1))):
        t = ((0.55, 0.57, 0.58), lin('#3f6f8a'), lin('#c9c5b8'), lin('#8a2f2a'))[k % 4]
        if k in (1, 4):                                        # a can for milk
            g.tube(x, z, -0.02, 0.36, 0.15, 0.15, METAL, ZINC, 10)
            g.tube(x, z, 0.36, 0.46, 0.15, 0.09, METAL, ZINC, 10, cap=False)
            g.tube(x, z, 0.46, 0.55, 0.095, 0.10, METAL, STEEL, 10)
        elif k == 6:                                           # one fell
            v = turned(g, (x, 0.14, z, 0.6, 0, 1.45))
            v.tube(0, 0, -0.15, 0.15, 0.105, 0.145, METAL, t, 10, cap=False)
        else:
            g.tube(x, z, -0.01, 0.28, 0.105, 0.145, METAL, t, 10, cap=False)
            g.quad([(x + 0.13 * math.cos(6.283 * q / 10), 0.20, z - 0.13 * math.sin(6.283 * q / 10)) for q in range(10)], METAL, (0.03, 0.035, 0.04))
            g.rod((x - 0.145, 0.27, z), (x, 0.31, z + 0.13), 0.005, METAL, STEEL, 3, cap=False)
            g.rod((x, 0.31, z + 0.13), (x + 0.145, 0.27, z), 0.005, METAL, STEEL, 3, cap=False)


def _case(g, at, L, H, W, hexa, seed):
    v = turned(g, at)
    c = lin(hexa)
    v.box(-L / 2, 0, -W / 2, L / 2, H, W / 2, METAL, c)
    for x in (-L * 0.3, L * 0.3):
        v.box(x - 0.018, -0.004, -W / 2 - 0.006, x + 0.018, H + 0.006, W / 2 + 0.006, METAL, shade(tuple(0.5 * q for q in c), seed))
    v.box(-0.07, H, -0.012, 0.07, H + 0.035, 0.012, METAL, BLACK, skip='y')


def suitcases(g):
    """What a family could carry and then left: suitcases, a bundle, a bag."""
    _case(g, (0, 0, 0, 0.2), 0.68, 0.46, 0.20, '#5a3a24', 1)
    _case(g, (0.10, 0, 0.30, -0.15), 0.60, 0.40, 0.18, '#3d4a58', 2)
    _case(g, (-0.72, 0.19, 0.15, 0.9, -1.571), 0.62, 0.42, 0.19, '#6a2e24', 3)
    _case(g, (-0.70, 0.392, 0.18, 0.5, -1.571), 0.50, 0.34, 0.17, '#7a6a48', 4)
    fp._mound(g, 0.34, 0.30, 0.40, CONCRETE, cloth('#7c7466'), 9, x=0.72, z=0.05, seed='bundle')
    g.rod((0.58, 0.36, 0.05), (0.66, 0.50, 0.12), 0.035, CONCRETE, cloth('#8d8576'), 5)
    g.rod((0.86, 0.36, 0.05), (0.78, 0.50, 0.0), 0.035, CONCRETE, cloth('#8d8576'), 5)
    fp._mound(g, 0.28, 0.20, 0.24, CONCRETE, cloth('#a33b32'), 8, x=0.35, z=0.68, seed='bag')


def case_open(g):
    """A suitcase that burst on the road, with its clothes."""
    v = turned(g, (0, 0, 0, 0))
    c = lin('#6b4a2c')
    v.box(-0.34, -0.01, -0.24, 0.34, 0.10, 0.24, METAL, c, skip='yY')
    v.quad([(-0.33, 0.03, 0.23), (0.33, 0.03, 0.23), (0.33, 0.03, -0.23), (-0.33, 0.03, -0.23)], CONCRETE, cloth('#a79c80'))
    w = turned(g, (0, 0.09, -0.25, 0, -1.95))
    w.box(-0.34, 0.0, 0.0, 0.34, 0.045, 0.48, METAL, shade(c, 1))
    for k, (x, z, r, h) in enumerate(((-0.1, 0.05, 0.24, '#8a3b46'), (0.22, 0.52, 0.30, '#c9c3b2'), (-0.45, 0.62, 0.28, '#40566e'), (0.66, 0.18, 0.22, '#55603c'), (-0.72, 0.1, 0.2, '#b08a3c'))):
        fp._mound(g, r, 0.62 * r, 0.07 if k else 0.14, CONCRETE, cloth(h), 8, x=x, z=z, seed=f'cl{k}')


def pram(g):
    """A deep pram of the eighties, chrome and blue, with nobody in it."""
    c = lin('#32506a')
    R = [[(x, y, z) for x, y, z in ((a, 0.52, 0.17), (a * 1.12, 0.84, 0.21), (a * 1.12, 0.84, -0.21), (a, 0.52, -0.17))] for a in (-0.36, 0.36)]
    a, b = R
    for q in (0, 1, 2, 3):
        m = (q + 1) % 4
        if q != 1:
            g.quad([a[q], b[q], b[m], a[m]], METAL, shade(c, q))
    g.quad(a, METAL, c)
    g.quad(b[::-1], METAL, c)
    g.quad([(-0.38, 0.70, 0.19), (0.38, 0.70, 0.19), (0.38, 0.70, -0.19), (-0.38, 0.70, -0.19)], CONCRETE, cloth('#b8b2a0'))
    n = 5                                                                 # the hood
    arc = [(0.40 - 0.44 * math.sin(q * 1.571 / n), 0.84 + 0.36 * math.cos(q * 1.571 / n) if q < n else 0.84) for q in range(n + 1)]
    for p, q in zip(arc, arc[1:]):
        g.quad([(*p, 0.215), (*q, 0.215), (*q, -0.215), (*p, -0.215)], METAL, shade(c, p[0]))
    for sg in (-1, 1):
        g.quad([(0.40, 0.84, sg * 0.214)] + [(x, y, sg * 0.214) for x, y in arc], METAL, shade(c, sg))
    for x in (-0.33, 0.33):
        g.rod((x, 0.15, -0.26), (x, 0.15, 0.26), 0.009, METAL, ZINC, 4)
        for sg in (-1, 1):
            m = 12
            P = [(x + 0.145 * math.cos(6.283 * q / m), 0.15 + 0.145 * math.sin(6.283 * q / m), sg * 0.26) for q in range(m)]
            for p, q in zip(P, P[1:] + P[:1]):
                g.rod(p, q, 0.011, METAL, BLACK, 4, cap=False)
            for q in range(4):
                t = 0.7854 * q
                g.rod((x - 0.14 * math.cos(t), 0.15 - 0.14 * math.sin(t), sg * 0.26), (x + 0.14 * math.cos(t), 0.15 + 0.14 * math.sin(t), sg * 0.26), 0.0035, METAL, ZINC, 3, cap=False)
            g.rod((x, 0.15, sg * 0.22), (-x * 0.9, 0.52, sg * 0.19), 0.009, METAL, ZINC, 4, cap=False)
    for sg in (-1, 1):
        g.rod((-0.36, 0.55, sg * 0.20), (-0.72, 1.02, sg * 0.20), 0.009, METAL, ZINC, 4)
    g.rod((-0.72, 1.02, -0.21), (-0.72, 1.02, 0.21), 0.014, METAL, BLACK, 5)


def bicycle(g):
    """A man's bicycle that lies on its side."""
    v = turned(g, (0, 0.06, 0, 0, 1.44))
    c = lin('#274a34')
    for x in (-0.53, 0.53):
        m = 16
        P = [(x + 0.33 * math.cos(6.283 * q / m), 0.34 + 0.33 * math.sin(6.283 * q / m), 0) for q in range(m)]
        for p, q in zip(P, P[1:] + P[:1]):
            v.rod(p, q, 0.014, METAL, BLACK, 4, cap=False)
        for q in range(6):
            t = 0.5236 * q
            v.rod((x - 0.32 * math.cos(t), 0.34 - 0.32 * math.sin(t), 0), (x + 0.32 * math.cos(t), 0.34 + 0.32 * math.sin(t), 0), 0.0028, METAL, ZINC, 3, cap=False)
    F = dict(r=(-0.53, 0.34), b=(-0.08, 0.28), s=(-0.20, 0.82), h=(0.36, 0.84), f=(0.53, 0.34), bar=(0.33, 1.0), seat=(-0.23, 0.94))
    for k, (a, b, r) in enumerate((('r', 'b', 0.010), ('r', 's', 0.009), ('b', 's', 0.015), ('b', 'h', 0.016), ('s', 'h', 0.015), ('h', 'f', 0.013), ('h', 'bar', 0.012), ('s', 'seat', 0.012))):
        v.rod((*F[a], 0), (*F[b], 0), r, METAL, c, 4 + k % 4)
    v.rod((0.30, 1.0, -0.26), (0.30, 1.0, 0.26), 0.011, METAL, ZINC, 5)
    v.box(-0.36, 0.94, -0.07, -0.10, 0.99, 0.07, METAL, BLACK)
    v.box(-0.78, 0.70, -0.06, -0.28, 0.715, 0.06, METAL, STEEL)
    v.wheel(-0.08, 0.28, 0.03, 0.04, 0.09, METAL, ZINC, 10)
    v.rod((-0.08, 0.28, 0.05), (0.02, 0.14, 0.10), 0.008, METAL, ZINC, 4)


def tarp(g):
    """A shelter of a tarpaulin over a rope: the camp of one family, with blankets and a pot."""
    b = cloth('#35586e')
    n = 6
    for q in range(n):
        a, c = -1.6 + 3.2 * q / n, -1.6 + 3.2 * (q + 1) / n
        s = lambda x: 1.62 - 0.16 * (1 - (x / 1.6) ** 2)
        m = lambda x: 0.78 - 0.14 * (1 - (x / 1.6) ** 2) + 0.05 * math.sin(6 * x)
        g.quad([(a, s(a), 0.35), (c, s(c), 0.35), (c, m(c), -0.55), (a, m(a), -0.55)], CONCRETE, shade(b, q, by=0.08))
        g.quad([(a, m(a), -0.55), (c, m(c), -0.55), (c, 0.0, -1.35), (a, 0.0, -1.35)], CONCRETE, shade(b, q, 1, by=0.08))
        g.quad([(a, s(a), 0.35), (c, s(c), 0.35), (c, s(c) - 0.30 - 0.05 * h01(q + 1), 0.52), (a, s(a) - 0.30 - 0.05 * h01(q), 0.52)], CONCRETE, shade(b, q, 2, by=0.08))
    for x in (-1.62, 1.62):
        g.rod((x, -0.3, 0.35), (x * 1.02, 1.75, 0.35), 0.035, WOOD, DARK, 6)
        g.rod((x * 1.02, 1.66, 0.35), (x * 1.75, 0.0, 0.5), 0.005, HAY, (1.3, 1.2, 1.0), 3, cap=False)
    g.rod((-1.62, 1.66, 0.35), (1.62, 1.66, 0.35), 0.006, HAY, (1.3, 1.2, 1.0), 3, cap=False)
    for k, (x, hx) in enumerate(((-0.85, '#7d4a42'), (0.05, '#56604a'))):
        heap(g, 0.95 if k else 0.8, 0.40, 0.13, CONCRETE, cloth(hx), f'bl{k}', x=x, z=-0.45 + 0.35 * k)
    _bag(g, 1.15, 0.0, -0.35, 1.3, 'p1', L=0.5, W=0.34, H=0.14, tint='#b9b4a2')
    g.tube(1.2, 0.25, 0.0, 0.16, 0.13, 0.13, METAL, lin('#7a8a92'), 10, cap=False)
    g.quad([(1.2 + 0.125 * math.cos(6.283 * q / 10), 0.06, 0.25 - 0.125 * math.sin(6.283 * q / 10)) for q in range(10)], METAL, BLACK)


def stove(g):
    """A stove made of a steel drum, with its pipe."""
    n = 12
    ring = lambda x, r=0.29: [(x, 0.46 + r * math.sin(6.283 * q / n), r * math.cos(6.283 * q / n)) for q in range(n)]
    loft(g, [ring(-0.43), ring(-0.14, 0.305), ring(0.14, 0.305), ring(0.43)], RUST, RUSTY, 'st', 0.15)
    for x in (-0.3, 0.3):
        for sg in (-1, 1):
            g.rod((x, 0.25, sg * 0.2), (x, -0.05, sg * 0.3), 0.014, RUST, RUSTY, 4)
    g.box(0.40, 0.34, -0.14, 0.445, 0.60, 0.14, METAL, BLACK, skip='x')
    g.tube(-0.25, 0, 0.72, 1.55, 0.055, 0.055, RUST, (0.7, 0.62, 0.58), 8)
    g.rod((-0.25, 1.52, 0), (-0.62, 1.72, 0), 0.055, RUST, (0.7, 0.62, 0.58), 8)
    g.tube(0.12, 0, 0.765, 0.92, 0.12, 0.13, METAL, lin('#6a7074'), 10)
    for k in range(5):
        g.rod((0.75 + 0.05 * (k % 2), 0.05 + 0.09 * (k // 2), -0.2 + 0.1 * k), (1.15, 0.05 + 0.09 * (k // 2), -0.15 + 0.1 * k), 0.045, WOOD, shade((0.6, 0.45, 0.33), k), 6)


def bedframes(g):
    """A barricade: iron bedsteads on their sides, a door, a cupboard, planks and wire."""
    def bed(at, seed):
        v, c = turned(g, at), shade(lin('#9a9c96'), seed)
        for x in (-0.97, 0.97):
            h = 1.0 if x < 0 else 0.75
            for z in (-0.44, 0.44):
                v.rod((x, 0, z), (x, h, z), 0.017, METAL, c, 6)
            for y in (0.40, h - 0.02):
                v.rod((x, y, -0.44), (x, y, 0.44), 0.014, METAL, c, 5)
            for z in (-0.22, 0.0, 0.22):
                v.rod((x, 0.40, z), (x, h - 0.02, z), 0.008, METAL, c, 4, cap=False)
        for z in (-0.42, 0.42):
            v.rod((-0.97, 0.38, z), (0.97, 0.38, z), 0.016, RUST, RUSTY, 4)
        v.quad([(-0.95, 0.375, 0.41), (0.95, 0.375, 0.41), (0.95, 0.375, -0.41), (-0.95, 0.375, -0.41)], MESH, (0.5, 0.48, 0.45))
    bed((-1.0, 0.44, 0.15, 0.08, 1.52), 1)
    bed((1.05, 0.44, 0.05, -0.12, 1.40), 2)
    bed((0.1, 0.95, -0.25, 0.25, 1.15, 0.12), 3)
    w = turned(g, (0.15, 0.0, 0.55, 0.05, -0.28))
    w.box(-0.42, 0.0, -0.02, 0.42, 1.95, 0.02, WOOD, tuple(v * 2.6 for v in lin('#7a8a78')))
    w.box(-0.30, 1.05, 0.02, 0.30, 1.80, 0.035, WOOD, tuple(v * 2.3 for v in lin('#7a8a78')), skip='z')
    w.box(-0.30, 0.15, 0.02, 0.30, 0.90, 0.035, WOOD, tuple(v * 2.3 for v in lin('#7a8a78')), skip='z')
    c = turned(g, (-1.75, 0.0, -0.45, 0.35, 0.0, 0.14))
    c.box(-0.45, -0.05, -0.27, 0.45, 1.65, 0.27, WOOD, (1.1, 0.75, 0.5))
    c.box(-0.44, 0.05, 0.272, -0.01, 1.6, 0.288, WOOD, (1.2, 0.82, 0.55), skip='z')
    for k, (x0, y0, z0, x1, y1, z1) in enumerate(((-2.3, 0.3, 0.75, 1.9, 1.15, 0.50), (-1.6, 1.05, 0.62, 2.3, 0.35, 0.72), (1.6, -0.1, 1.1, 1.2, 1.5, 0.0))):
        v = turned(g, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, -math.atan2(z1 - z0, x1 - x0), 0, math.asin((y1 - y0) / math.dist((x0, y0, z0), (x1, y1, z1)))))
        L = math.dist((x0, y0, z0), (x1, y1, z1)) / 2
        v.box(-L, -0.08, -0.016, L, 0.08, 0.016, WOOD, shade(OLD, k))


def grave(g):
    """A fresh grave: a mound of sand, a cross of two boards, a wreath of fir."""
    heap(g, 0.50, 1.0, 0.30, CONCRETE, tuple(v / 0.26 for v in (0.17, 0.115, 0.07)), 'gr')
    g.box(-0.045, -0.35, -1.10, 0.045, 1.25, -1.05, WOOD, shade(OLD, 'c1'), skip='y')
    g.box(-0.36, 0.86, -1.060, 0.36, 0.95, -1.016, WOOD, shade(OLD, 'c2'))
    m = 12
    P = [(0.17 * math.cos(6.283 * q / m), 0.46 + 0.17 * math.sin(6.283 * q / m), -1.02) for q in range(m)]
    bar(g, P, 0.045, HAY, (0.16, 0.30, 0.14), 6, close=True)


def grave_helmet(g):
    """A grave of a soldier: a rifle-high stake with a helmet, stones round the mound."""
    heap(g, 0.48, 0.97, 0.27, CONCRETE, tuple(v / 0.26 for v in (0.15, 0.10, 0.062)), 'gs')
    g.rod((0, -0.3, -1.05), (0.03, 0.95, -1.07), 0.03, WOOD, DARK, 6)
    n = 10
    c = lin('#3d4530')
    R = [[(0.03 + r * math.cos(6.283 * q / n), y, -1.07 - 1.15 * r * math.sin(6.283 * q / n)) for q in range(n)] for r, y in ((0.145, 0.86), (0.13, 0.95), (0.10, 1.01), (0.04, 1.04))]
    loft(g, R, METAL, c, 'helm', 0.04)
    for k in range(12):
        a = 6.283 * k / 12
        fp._stone(g, 0.56 * math.cos(a), 0.0, 1.04 * math.sin(a), 0.10 + 0.04 * h01(k), k, (1.0, 0.98, 0.94))


def notice_board(g):
    """The board where people look for each other: two posts, a small roof, papers and photographs."""
    for x in (-0.95, 0.95):
        g.box(x - 0.045, -0.35, -0.045, x + 0.045, 2.05, 0.045, WOOD, DARK, skip='yY')
    g.box(-0.90, 0.85, -0.015, 0.90, 1.90, 0.015, WOOD, (0.9, 0.72, 0.5))
    for sg in (-1, 1):
        g.quad([(-1.15, 2.20, 0), (1.15, 2.20, 0), (1.15, 2.02, sg * 0.26), (-1.15, 2.02, sg * 0.26)], METAL, lin('#5a3626'))
    k = 0
    for row in range(3):
        x = -0.84
        while x < 0.72:
            w, h = ((0.21, 0.297), (0.297, 0.21), (0.10, 0.15), (0.15, 0.21))[int(4 * h01('pp', k))]
            y = 1.72 - 0.33 * row - 0.5 * h + 0.05 * h01('py', k)
            c = ((0.80, 0.79, 0.74), (0.72, 0.70, 0.62), (0.80, 0.76, 0.50), (0.60, 0.66, 0.74))[int(4 * h01('pc', k))]
            a = 0.10 * (h01('pa', k) - 0.5)
            z = 0.019 + 0.0035 * (k % 4)
            P = [(x + w / 2 + u * math.cos(a) - v * math.sin(a), y + u * math.sin(a) + v * math.cos(a)) for u, v in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
            g.quad([(px, py, z + (0.02 if q < 2 and h01('curl', k) < 0.3 else 0)) for q, (px, py) in enumerate(P)], METAL, c)
            if w * h > 0.05 and h01('ph', k) < 0.7:                        # a photograph on the sheet
                g.box(x + w / 2 - 0.05, y, z + 0.022, x + w / 2 + 0.05, y + 0.10, z + 0.0225, METAL, (0.10, 0.09, 0.085), skip='xXyYz')
            x += w + 0.02 + 0.06 * h01('px', k)
            k += 1
    from detail_things import _name_plate
    _name_plate(g, 'MEKLĒJAM', 1.99, 0.13, 'town', z=0.06)


def candles(g):
    """Grave candles in red and white glasses, burnt out, and flowers in a jar."""
    for k in range(9):
        a, r = 2.4 * k, 0.10 + 0.13 * math.sqrt(k)
        x, z = r * math.cos(a), 0.6 * r * math.sin(a)
        g.tube(x, z, -0.01, 0.12 + 0.05 * h01(k), 0.035, 0.04, METAL, (lin('#8a1f1a'), (0.75, 0.74, 0.68), lin('#3a5a34'))[k % 3], 8, cap=False)
        g.quad([(x + 0.035 * math.cos(6.283 * q / 6), 0.05, z - 0.035 * math.sin(6.283 * q / 6)) for q in range(6)], METAL, (0.5, 0.48, 0.42))
    g.tube(0.62, 0.05, -0.01, 0.17, 0.045, 0.05, METAL, (0.35, 0.42, 0.40), 8, cap=False)
    for k in range(6):
        a = k * 1.05
        g.rod((0.62, 0.05, 0.05), (0.62 + 0.13 * math.cos(a), 0.38 - 0.05 * (k % 2), 0.05 + 0.13 * math.sin(a)), 0.004, HAY, (0.25, 0.35, 0.18), 3, cap=False)
        g.box(0.62 + 0.13 * math.cos(a) - 0.03, 0.35 - 0.05 * (k % 2), 0.05 + 0.13 * math.sin(a) - 0.03, 0.62 + 0.13 * math.cos(a) + 0.03, 0.40 - 0.05 * (k % 2), 0.05 + 0.13 * math.sin(a) + 0.03, HAY, (1.6, 1.5, 0.9) if k % 2 else (1.5, 0.5, 0.5))


# ---- at the water

def pier(g):
    """A landing of planks on piles: 1.5 m wide, 9 m out into the water (+z), its foot on the bank."""
    for z in (0.3, 2.6, 4.9, 7.2, 8.8):
        for x in (-0.62, 0.62):
            g.tube(x, z, -2.6, 0.62 if z > 4 else 0.40, 0.075, 0.070, WOOD, shade(DARK, x, z), 7)
        g.box(-0.72, 0.20, z - 0.06, 0.72, 0.32, z + 0.06, WOOD, DARK)
    for x in (-0.5, 0.5):
        g.box(x - 0.05, 0.305, -0.4, x + 0.05, 0.40, 9.0, WOOD, DARK, skip='Y')
    n = 48
    for q in range(n):
        if q in (21, 22, 37):                                   # boards that broke
            continue
        z = -0.45 + 9.5 * q / n
        o = 0.05 * (h01('pl', q) - 0.5)
        g.box(-0.75 + o, 0.401, z, 0.75 + o, 0.436 + 0.006 * h01('ph', q), z + 0.182, WOOD, shade(OLD, 'pier', q), skip='y')
    g.box(0.10, 0.445, 4.0, 0.30, 0.475, 5.3, WOOD, shade(OLD, 'loose'), at=(0.0, 0.0, 0.0, 0.10))
    g.rod((-0.62, 0.55, 7.2), (-0.62, 0.55, 8.8), 0.012, HAY, (1.2, 1.1, 0.9), 4)


def boat(g):
    """A rowing boat that swims, its oars in it: 4 m, the bow to +z, the water line at y = 0."""
    c = lin('#4f6f78')
    st = [(-1.9, 0.46, 0.30), (-1.2, 0.60, 0.36), (-0.2, 0.66, 0.38), (0.9, 0.56, 0.40), (1.6, 0.30, 0.46), (2.05, 0.03, 0.54)]
    prof = lambda z, w, h, k: [(-w * k, h, z), (-0.86 * w * k, 0.02, z), (-0.5 * w * k, -0.16 * k, z), (0.5 * w * k, -0.16 * k, z), (0.86 * w * k, 0.02, z), (w * k, h, z)]
    for k, paint in ((1.0, c), (0.93, (0.30, 0.25, 0.19))):
        R = [prof(s[0] + (0.04 if k < 1 and not i else 0.0), *s[1:], k) for i, s in enumerate(st)]
        for i, (a, b) in enumerate(zip(R, R[1:])):
            for q in range(5):
                f = [a[q], a[q + 1], b[q + 1], b[q]]
                g.quad(f[::-1] if k < 1 else f, METAL, shade(paint, i, q, k, by=0.06))
        g.quad(R[0] if k < 1 else R[0][::-1], METAL, paint)
    for a, b in zip(st, st[1:]):
        for sg in (-1, 1):
            g.rod((sg * a[1] * 0.97, a[2], a[0]), (sg * b[1] * 0.97, b[2], b[0]), 0.022, WOOD, OLD, 4, cap=False)
    for z, w in ((-1.45, 0.50), (-0.35, 0.58), (0.85, 0.50)):
        g.box(-w, 0.16, z - 0.12, w, 0.195, z + 0.12, WOOD, shade(OLD, z))
    for sg in (-1, 1):
        g.rod((sg * 0.22, 0.22, -1.5), (sg * 0.30, 0.26, 0.75), 0.02, WOOD, OLD, 5)
        g.box(sg * 0.30 - 0.06, 0.25, 0.75, sg * 0.30 + 0.06, 0.27, 1.25, WOOD, OLD)
    g.quad([(-0.30, -0.06, -1.3), (-0.30, -0.06, 0.8), (0.30, -0.06, 0.8), (0.30, -0.06, -1.3)], METAL, (0.035, 0.045, 0.05))         # rain water


def washing_raft(g):
    """The place where the women rinse the linen: a raft of planks on logs, a rail, a basin."""
    for x in (-1.1, -0.35, 0.4, 1.1):
        g.rod((x, 0.02, -1.0), (x, 0.02, 1.3), 0.13, WOOD, shade((0.45, 0.36, 0.28), x), 8)
    for q in range(11):
        z = -0.95 + 0.205 * q
        g.box(-1.3, 0.152, z, 1.3, 0.19, z + 0.19, WOOD, shade(OLD, 'raft', q), skip='y')
    for x in (-1.2, 1.2):
        g.rod((x, 0.0, 1.2), (x, 0.95, 1.2), 0.03, WOOD, OLD, 6)
    g.rod((-1.3, 0.90, 1.2), (1.3, 0.90, 1.2), 0.03, WOOD, OLD, 6)
    g.tube(-0.5, 0.3, 0.19, 0.36, 0.22, 0.30, METAL, ZINC, 12, cap=False)
    fp._mound(g, 0.26, 0.24, 0.16, CONCRETE, cloth('#c9c6bb'), 9, y=0.26, x=-0.5, z=0.3, seed='linen')
    g.quad([(0.15, 0.88, 1.235), (1.0, 0.88, 1.235), (1.0, 0.22, 1.26), (0.15, 0.30, 1.25)], CONCRETE, cloth('#b5b7bd'))
    g.quad([(0.15, 0.93, 1.20), (1.0, 0.93, 1.20), (1.0, 0.88, 1.235), (0.15, 0.88, 1.235)], CONCRETE, cloth('#b5b7bd'))


def net_rack(g):
    """Nets that dry on poles, with their floats, and fish on a string."""
    for x in (-1.9, 0.0, 1.9):
        g.rod((x, -0.3, 0), (x, 1.75, 0), 0.03, WOOD, OLD, 6)
        g.rod((x, 1.70, 0), (x, 0.0, -0.8), 0.02, WOOD, DARK, 5)
    g.rod((-2.05, 1.72, 0), (2.05, 1.72, 0), 0.028, WOOD, OLD, 6)
    for k in range(8):
        a, b = -1.85 + 0.45 * k, -1.85 + 0.45 * (k + 1)
        low = lambda q: 0.35 + 0.22 * math.sin(2.1 * q)
        g.quad([(a, 1.70, 0.035), (b, 1.70, 0.035), (b, low(b), 0.12), (a, low(a), 0.12)], MESH, (0.20, 0.26, 0.20))
        g.tube(a + 0.1, 0.12, low(a) - 0.05, low(a) + 0.03, 0.035, 0.035, WOOD, (1.2, 0.6, 0.3), 6)
    for k in range(7):
        x = 0.35 + 0.2 * k
        g.quad([(x - 0.03, 1.66, -0.07), (x + 0.03, 1.64, -0.07), (x + 0.045, 1.48, -0.07), (x, 1.36, -0.07), (x - 0.045, 1.48, -0.07)], METAL, (0.30, 0.30, 0.27))


# ---- the playground of the housing estate

def rocket(g):
    """The rocket of every Soviet playground: a cage of pipes with a pointed top, 5 m, a slide on one side."""
    red, blue, yel = lin('#8f2f28'), lin('#2f5f86'), lin('#b88a2c')
    n = 8
    lv = ((0.0, 0.85), (1.9, 0.85), (3.3, 0.72), (4.3, 0.42), (5.1, 0.03))
    at = lambda r, y, q: (r * math.cos(6.283 * q / n), y, r * math.sin(6.283 * q / n))
    for q in range(n):
        for (y0, r0), (y1, r1) in zip(lv, lv[1:]):
            if y0 == 0 and q in (1, 2):                          # the way in
                y0 = 1.25 if q == 1 else 0.0
            g.rod(at(r0, y0 - (0.3 if y0 == 0 else 0), q), at(r1, y1, q), 0.019, METAL, (red, yel)[q % 2], 5, cap=False)
    for k, (y, r) in enumerate(((0.45, 0.85), (0.9, 0.85), (1.35, 0.85), (1.9, 0.85), (2.35, 0.81), (2.8, 0.765), (3.3, 0.72), (3.8, 0.57), (4.3, 0.42))):
        for q in range(n):
            if y < 1.2 and q == 1:
                continue
            g.rod(at(r, y, q), at(r, y, q + 1), 0.015, METAL, (blue, red)[k % 2], 4, cap=False)
    m = 10
    g.quad([(0.82 * math.cos(6.283 * q / m), 1.93, -0.82 * math.sin(6.283 * q / m)) for q in range(m)], METAL, STEEL)
    for q in range(4):                                           # the fins
        a = 0.785 + 1.571 * q
        c, s = math.cos(a), math.sin(a)
        g.quad([(0.87 * c, 0.05, 0.87 * s), (1.45 * c, 0.0, 1.45 * s), (1.35 * c, 0.55, 1.35 * s), (0.87 * c, 1.35, 0.87 * s)], METAL, blue)
    P = [(0.85 + 0.0, 1.95), (1.25, 1.75), (2.6, 0.75), (3.5, 0.32), (4.1, 0.30)]        # the slide
    for (x0, y0), (x1, y1) in zip(P, P[1:]):
        g.quad([(x0, y0, 0.24), (x1, y1, 0.24), (x1, y1, -0.24), (x0, y0, -0.24)], METAL, ZINC)
        g.quad([(x0, y0 - 0.012, -0.24), (x1, y1 - 0.012, -0.24), (x1, y1 - 0.012, 0.24), (x0, y0 - 0.012, 0.24)], RUST, RUSTY)
        for sg in (-1, 1):
            g.rod((x0, y0 + 0.13, sg * 0.25), (x1, y1 + 0.13, sg * 0.25), 0.014, METAL, yel, 4)
            g.quad([(x0, y0, sg * 0.245), (x1, y1, sg * 0.245), (x1, y1 + 0.13, sg * 0.245), (x0, y0 + 0.13, sg * 0.245)], METAL, blue)
    for x, y in ((2.6, 0.72), (3.9, 0.28)):
        for sg in (-1, 1):
            g.rod((x, -0.2, sg * 0.25), (x, y, sg * 0.25), 0.018, METAL, blue, 5)


def globe(g):
    """A climbing globe of pipes, 1.9 m high, its paint half gone."""
    R, n = 1.55, 10
    c = (lin('#b88a2c'), lin('#2f6b4a'), lin('#8f2f28'))
    at = lambda e, q: (R * math.cos(e) * math.cos(6.283 * q / n), 0.35 + R * math.sin(e), R * math.cos(e) * math.sin(6.283 * q / n))
    E = (-0.28, 0.12, 0.52, 0.92, 1.25)
    for q in range(n):
        g.rod((at(E[0], q)[0], -0.25, at(E[0], q)[2]), at(E[0], q), 0.017, RUST, RUSTY, 5, cap=False)
        for a, b in zip(E, E[1:]):
            rust = h01('gl', q, a) < 0.3
            g.rod(at(a, q), at(b, q), 0.017, RUST if rust else METAL, RUSTY if rust else c[q % 3], 5, cap=False)
    for k, e in enumerate(E[1:]):
        for q in range(n):
            g.rod(at(e, q), at(e, q + 1), 0.015, METAL, c[k % 3], 4, cap=False)


def carousel(g):
    """A roundabout with wooden seats, a little crooked."""
    v = turned(g, (0, 0, 0, 0.3, 0.05, 0.03))
    g.tube(0, 0, -0.3, 0.75, 0.05, 0.05, METAL, STEEL, 8)
    for q in range(6):
        a = 1.0472 * q
        c, s = math.cos(a), math.sin(a)
        b = (math.cos(a + 1.0472), math.sin(a + 1.0472))
        v.rod((0.05 * c, 0.42, 0.05 * s), (1.15 * c, 0.42, 1.15 * s), 0.02, METAL, lin('#2f5f86'), 5)
        v.rod((0.7 * c, 0.42, 0.7 * s), (0.72 * c, 0.85, 0.72 * s), 0.014, METAL, lin('#8f2f28'), 5)
        v.rod((0.72 * c, 0.85, 0.72 * s), (0.72 * b[0], 0.85, 0.72 * b[1]), 0.014, METAL, lin('#8f2f28'), 4)
        if q != 4:
            P = [(0.82 * c, 0.455, 0.82 * s), (1.12 * c, 0.455, 1.12 * s), (1.12 * b[0], 0.455, 1.12 * b[1]), (0.82 * b[0], 0.455, 0.82 * b[1])]
            v.quad(P[::-1], WOOD, shade((1.2, 0.6, 0.4), q))
            v.quad([(x, y - 0.03, z) for x, y, z in P], WOOD, DARK)
            v.quad([P[1], (P[1][0], 0.425, P[1][2]), (P[2][0], 0.425, P[2][2]), P[2]], WOOD, OLD)


# ---- at the railway

def handcar(g):
    """A hand car of the line keepers (gauge 1.52 m), the rails along z: y = 0 is the head of the rail."""
    for z in (-0.6, 0.6):
        g.rod((-0.86, 0.25, z), (0.86, 0.25, z), 0.035, METAL, STEEL, 6)
        for sg in (-1, 1):
            m = 14
            for x0, x1, r in ((0.755, 0.80, 0.27), (0.70, 0.765, 0.25)):
                a = [(sg * x0, 0.25 + r * math.sin(6.283 * q / m), z + r * math.cos(6.283 * q / m)) for q in range(m)]
                b = [(sg * x1, p[1], p[2]) for p in a]
                for q in range(m):
                    g.quad([a[q], a[(q + 1) % m], b[(q + 1) % m], b[q]], RUST, RUSTY)
                g.quad(a, RUST, (0.7, 0.62, 0.56))
                g.quad(b[::-1], RUST, (0.7, 0.62, 0.56))
    for x in (-0.55, 0.55):
        g.box(x - 0.06, 0.29, -1.15, x + 0.06, 0.42, 1.15, WOOD, DARK)
    for q in range(9):
        z = -1.15 + 0.256 * q
        g.box(-0.85, 0.421, z, 0.85, 0.46, z + 0.245, WOOD, shade(OLD, 'hc', q), skip='y')
    y = lin('#b58a2a')
    for sg in (-1, 1):
        g.rod((sg * 0.28, 0.46, 0.30), (sg * 0.06, 1.25, 0.0), 0.022, METAL, y, 5)
        g.rod((sg * 0.28, 0.46, -0.30), (sg * 0.06, 1.25, 0.0), 0.022, METAL, y, 5)
    g.rod((0, 1.12, -0.95), (0, 1.42, 0.95), 0.025, METAL, y, 6)
    for z, h in ((-0.95, 1.12), (0.95, 1.42)):
        g.rod((-0.35, h, z), (0.35, h, z), 0.018, WOOD, OLD, 6)
    _case(g, (0.55, 0.472, -0.85, 1.2), 0.60, 0.40, 0.18, '#4a5a48', 9)


def sleepers(g):
    """A stack of tarred sleepers, crossed, some slid off."""
    for r in range(4):
        for q in range(5 - (r == 3) * 2):
            o = -0.62 + 0.31 * q
            t = shade((0.34, 0.27, 0.22), r, q)
            if r % 2:
                g.box(-1.32, 0.16 * r, o - 0.12, 1.32, 0.16 * r + 0.150, o + 0.12, WOOD, t)
            else:
                for s in (-0.65, 0.65):
                    if q == 0:
                        g.box(s - 0.12, 0.16 * r - (0.05 if r == 0 else 0), -1.3, s + 0.12, 0.16 * r + 0.150, 1.3, WOOD, t)
    g.box(-1.32, -0.05, 0.0, 1.32, 0.15, 0.25, WOOD, shade((0.34, 0.27, 0.22), 'fell'), at=(0.3, 0, 1.55, 0.35))


def spool(g):
    """A wooden drum of cable, used as a table: bottles, a tin, cards."""
    for y in (0.0, 0.70):
        g.tube(0, 0, y - (0.04 if y == 0 else 0), y + 0.06, 0.62, 0.62, WOOD, shade(OLD, y), 16)
        if y:
            g.quad([(0.62 * math.cos(6.283 * q / 16), y, 0.62 * math.sin(6.283 * q / 16)) for q in range(16)], WOOD, DARK)
    g.tube(0, 0, 0.06, 0.70, 0.30, 0.30, WOOD, DARK, 12, cap=False)
    for x, z, h, c in ((0.15, 0.2, 0.26, (0.05, 0.12, 0.05)), (-0.2, 0.1, 0.24, (0.16, 0.09, 0.03)), (0.3, -0.25, 0.26, (0.05, 0.12, 0.05))):
        g.tube(x, z, 0.762, 0.762 + 0.62 * h, 0.034, 0.034, METAL, c, 8)
        g.tube(x, z, 0.762 + 0.62 * h, 0.762 + h, 0.030, 0.013, METAL, c, 8)
    g.tube(-0.32, -0.2, 0.762, 0.84, 0.05, 0.05, METAL, ZINC, 8, cap=False)
    for k in range(5):
        g.box(-0.05 + 0.09 * k - 0.03, 0.762 + 0.0025 * k, -0.05, -0.05 + 0.09 * k + 0.03, 0.764 + 0.0025 * k, 0.04, METAL, WHITE, at=(0, 0, 0, 0.3 * k - 0.5), skip='y')


def heat_pipe(g):
    """6 m of the heating line above the ground: two pipes on a concrete foot, the glass wool hangs out. x = the line."""
    for z, torn in ((-0.34, 2), (0.34, 4)):
        for q in range(6):
            a, b = -3.0 + q, -2.0 + q
            bare = q == torn
            r = 0.11 if bare else 0.20
            n = 10
            P = lambda x, rr: [(x, 0.72 + rr * math.sin(6.283 * k / n), z + rr * math.cos(6.283 * k / n)) for k in range(n)]
            loft(g, [P(a, r), P(b, r)], RUST if bare else METAL, RUSTY if bare else shade((0.42, 0.43, 0.43), z, q, by=0.15), (q, z), 0.06, caps=False)
            if q in (0, 5):
                g.quad(P(a if q == 0 else b, r), METAL, (0.30, 0.30, 0.30))
            if bare:
                fp._mound(g, 0.40, 0.20, 0.20, HAY, (1.5, 1.25, 0.6), 8, y=0.0, x=a + 0.5, z=z, seed=f'wool{z}')
    for x in (-1.5, 1.5):
        g.box(x - 0.15, -0.3, -0.62, x + 0.15, 0.46, 0.62, CONCRETE, (0.95, 0.95, 0.92), skip='y')
        for z in (-0.34, 0.34):
            g.box(x - 0.08, 0.461, z - 0.10, x + 0.08, 0.545, z + 0.10, RUST, RUSTY, skip='y')


def watch_tower(g):
    """A watch tower of the prison: 4 posts, a cabin with open windows at 4 m, a ladder, a searchlight on the rail."""
    H = 4.0
    for x in (-1.1, 1.1):
        for z in (-1.1, 1.1):
            g.rod((x * 1.25, -0.4, z * 1.25), (x, H, z), 0.07, RUST, RUSTY, 6)
    for y, k in ((1.3, 1.19), (2.7, 1.10)):
        w = 1.1 * k
        C = [(-w, y, -w), (w, y, -w), (w, y, w), (-w, y, w)]
        for a, b in zip(C, C[1:] + C[:1]):
            g.rod(a, b, 0.03, RUST, RUSTY, 5)
            g.rod((a[0], y, a[2]), (b[0] * 0.97, y + 1.3, b[2] * 0.97), 0.022, RUST, RUSTY, 4)
    g.box(-1.35, H, -1.35, 1.35, H + 0.09, 1.35, WOOD, DARK)
    c = tuple(2.3 * v for v in lin('#5f7361'))
    from detail_yard_props import boards
    for yaw in range(4):
        v = turned(g, (0, 0, 0, yaw * math.pi / 2))
        if yaw == 2:
            boards(v, 0.35, 1.25, H + 0.09, H + 1.1, 1.25, 4, c, yaw)
        else:
            boards(v, -1.25, 1.25, H + 0.09, H + 1.1, 1.25, 11, c, yaw)
        e = 1.29 - 0.10 * (yaw % 2)
        v.box(-e, H + 1.1, 1.21, e, H + 1.16, 1.29, WOOD, OLD)
        v.box(1.20, H + 0.09, 1.20, 1.28, H + 2.15, 1.28, WOOD, OLD, skip='yY')
    for sg in (-1, 1):
        g.quad([(-1.6, H + 2.45, 0), (1.6, H + 2.45, 0), (1.6, H + 2.08, sg * 1.65), (-1.6, H + 2.08, sg * 1.65)], METAL, (0.34, 0.33, 0.32))
        g.quad([(sg * 1.25, H + 2.15, -1.25), (sg * 1.25, H + 2.15, 1.25), (sg * 1.25, H + 2.43, 0)], WOOD, c)
    for x in (-0.75, -0.25):
        g.rod((x, -0.2, -2.15), (x, H + 1.0, -1.42), 0.025, RUST, RUSTY, 5)
    for k in range(13):
        y = 0.25 + 0.32 * k
        z = -2.15 + 0.73 * (y + 0.2) / (H + 1.2)
        g.rod((-0.75, y, z), (-0.25, y, z), 0.014, RUST, RUSTY, 4)
    v = turned(g, (0.6, H + 1.30, 1.32, 0.3, 0.45))
    v.wheel(0, 0.16, -0.12, 0.14, 0.20, METAL, lin(OLIVE), 12)
    v.quad([(0.18 * math.cos(6.283 * q / 12), 0.16 + 0.18 * math.sin(6.283 * q / 12), 0.145) for q in range(12)], METAL, (0.75, 0.78, 0.78))
    g.rod((0.6, H + 1.14, 1.27), (0.6, H + 1.34, 1.32), 0.03, METAL, BLACK, 5)


def sheet_rope(g):
    """Bed sheets tied to a rope that hangs down a wall of 6 m: the wall is at z = 0, the top at y = 6."""
    y, x, k = 6.0, 0.0, 0
    while y > 0.4:
        h = 0.95 + 0.25 * h01('sr', k)
        a, b = x, x + 0.10 * (h01('sx', k) - 0.5)
        y1 = max(0.25, y - h)
        m = (y + y1) / 2
        w = 0.09
        c = shade(cloth(('#c4c0b4', '#a9b0b8', '#b8ae98')[k % 3]), k)
        for z, f in ((0.10, 1), (0.05, -1)):
            P = [(a - 0.03, y, z), (a + 0.03, y, z), ((a + b) / 2 + w, m, z + 0.02 * f), (b + 0.03, y1, z), (b - 0.03, y1, z), ((a + b) / 2 - w, m, z + 0.02 * f)]
            g.quad(P[::-1] if f > 0 else P, CONCRETE, c)
        g.box(b - 0.055, y1 - 0.05, 0.03, b + 0.055, y1 + 0.05, 0.13, CONCRETE, c)
        x, y, k = b, y1, k + 1
    fp._mound(g, 0.4, 0.3, 0.12, CONCRETE, cloth('#b5b1a5'), 9, z=0.35, seed='srope')


def dump(g):
    """A heap of household waste: bags, a television, a pan, a mattress, a fridge on its back."""
    fp._mound(g, 1.9, 1.3, 0.55, HAY, (0.55, 0.46, 0.36), 14, seed='du1')
    for k in range(11):
        a, r = 2.4 * k, 0.45 + 0.42 * math.sqrt(k)
        hx = ('#1c1d20', '#2b3340', '#1c1d20', '#a8a69c', '#33503e')[k % 5]
        fp._mound(g, 0.34 + 0.1 * h01(k), 0.30, 0.34, METAL, lin(hx), 8, y=max(0.0, 0.42 - 0.25 * r), x=r * math.cos(a), z=0.7 * r * math.sin(a), seed=f'dub{k}')
    v = turned(g, (-1.3, 0.05, 1.05, 0.5, -1.45))
    v.box(-0.30, -0.3, -0.30, 0.30, 1.15, 0.26, METAL, WHITE)
    v.box(-0.285, 0.30, 0.262, 0.285, 1.12, 0.30, METAL, (0.66, 0.66, 0.62), skip='z')
    w = turned(g, (1.15, 0.12, 0.95, -0.5, -0.35))
    w.box(-0.33, 0.0, -0.22, 0.33, 0.46, 0.22, WOOD, (0.9, 0.55, 0.35))
    w.box(-0.28, 0.06, 0.222, 0.14, 0.40, 0.235, METAL, (0.03, 0.035, 0.035), skip='z')
    m = turned(g, (0.3, 0.42, -0.85, 0.2, 0.95))
    m.box(-0.95, 0.0, -0.07, 0.95, 0.85, 0.07, CONCRETE, cloth('#8c8a80'))
    for q in range(5):
        m.box(-0.90 + 0.38 * q, 0.02, 0.060, -0.76 + 0.38 * q, 0.83, 0.0745, CONCRETE, cloth('#5a6678'), skip='z')


def drum_fire(g):
    """A drum for a fire at a road block, its holes black, ash under it."""
    fp.barrel(g)
    for q in range(6):
        a = 1.047 * q + 0.26
        c, s = math.cos(a), math.sin(a)
        g.quad([(0.302 * c + u * s, 0.16 + v, -0.302 * s + u * c) for u, v in ((-0.03, -0.05), (0.03, -0.05), (0.03, 0.05), (-0.03, 0.05))], METAL, BLACK)
    for q in range(5):
        a = 1.3 * q
        g.rod((0.1 * math.cos(a), 0.6, 0.1 * math.sin(a)), (0.24 * math.cos(a), 1.1 + 0.12 * h01(q), 0.24 * math.sin(a)), 0.022, WOOD, (0.16, 0.13, 0.11), 5)
    fp._mound(g, 0.62, 0.55, 0.05, CONCRETE, (0.35, 0.33, 0.32), 11, seed='ash')


def boom(g):
    """A home-made barrier: a striped pole of 5 m on a forked post, a wheel rim with stones as its weight."""
    g.box(-2.72, -0.3, -0.07, -2.58, 1.05, 0.07, WOOD, DARK, skip='y')
    g.box(-2.72, 1.05, -0.07, -2.58, 1.25, -0.045, WOOD, DARK, skip='y')
    g.box(-2.72, 1.05, 0.045, -2.58, 1.25, 0.07, WOOD, DARK, skip='y')
    for q in range(9):
        a, b = -3.3 + 0.62 * q, -3.3 + 0.62 * (q + 1)
        g.rod((a, 1.12, 0), (b, 1.12, 0), 0.042, METAL, lin('#9a2a22') if q % 2 else WHITE, 7, cap=q in (0, 8))
    g.box(2.10, -0.3, -0.05, 2.20, 1.07, 0.05, WOOD, DARK, skip='y')
    g.rod((-3.15, 1.12, 0), (-3.15, 0.75, 0), 0.01, RUST, RUSTY, 4)
    fp.tyre(turned(g, (-3.15, 0.40, -0.10, 0, 1.571)), r=0.33)


PARTS = {f'dw_{f.__name__}': f for f in (sandbags, sandbag_nest, hedgehog, wire, block, tent, cot, stretcher, body, field_kitchen, water_tank, bucket_row, suitcases, case_open, pram, bicycle, tarp, stove, bedframes, grave,
                                         grave_helmet, notice_board, candles, pier, boat, washing_raft, net_rack, rocket, globe, carousel, handcar, sleepers, spool, heat_pipe, watch_tower, sheet_rope, dump, drum_fire, boom)}
# what stops a player, a bullet or a car; small things have no box
COL = {f'dw_{k}': v for k, v in {
    'sandbags': [(-1.65, 0, -0.17, -0.3, 1.08, 0.17), (0.3, 0, -0.17, 1.65, 1.08, 0.17), (-0.3, 0, -0.17, 0.3, 0.77, 0.17), (-1.65, 0, 0.17, 1.65, 0.3, 0.52)],
    'sandbag_nest': [(-0.75, 0, 1.55, 0.75, 1.05, 1.95), (-1.35, 0, 1.1, -0.72, 1.08, 1.75), (0.72, 0, 1.1, 1.35, 1.08, 1.75), (-1.95, 0, -0.4, -1.3, 1.08, 1.2), (1.3, 0, -0.4, 1.95, 1.08, 1.2), (-1.8, 0, -1.25, -1.15, 1.08, -0.4), (1.15, 0, -1.25, 1.8, 1.08, -0.4)],
    'hedgehog': [(-0.5, 0, -0.5, 0.5, 1.15, 0.5)], 'wire': [(-2.0, 0, -0.38, 2.0, 0.9, 0.38)], 'block': [(-1.2, 0, -0.3, 1.2, 0.56, 0.3)],
    'tent': [(-2.05, 0, -2.5, -1.97, 1.25, 2.5), (1.97, 0, -2.5, 2.05, 1.25, -1.25), (1.97, 0, 0.0, 2.05, 1.25, 2.5), (-2.0, 0, -2.54, 2.0, 1.9, -2.46), (-2.0, 0, 2.46, -1.2, 1.25, 2.56), (1.2, 0, 2.46, 2.0, 1.25, 2.56), (-0.05, 0, 2.4, 0.05, 2.5, 2.5)],
    'cot': [(-0.95, 0, -0.35, 0.95, 0.42, 0.35)], 'field_kitchen': [(-1.15, 0, -0.95, 1.15, 1.3, 0.95)], 'water_tank': [(-1.15, 0, -0.8, 1.15, 1.85, 0.8)], 'suitcases': [(-1.0, 0, -0.15, 0.95, 0.42, 0.42)], 'pram': [(-0.5, 0, -0.27, 0.48, 0.9, 0.27)],
    'tarp': [(-1.67, 0, 0.3, -1.57, 1.7, 0.4), (1.57, 0, 0.3, 1.67, 1.7, 0.4)], 'stove': [(-0.45, 0, -0.3, 0.45, 0.78, 0.3)], 'bedframes': [(-2.2, 0, -0.5, 2.1, 1.15, 0.55), (-2.2, 1.15, -0.7, -1.3, 1.65, 0.0)],
    'grave': [(-0.05, 0, -1.1, 0.05, 1.25, -1.0)], 'grave_helmet': [(-0.1, 0, -1.15, 0.14, 1.0, -0.98)], 'notice_board': [(-1.0, 0, -0.06, 1.0, 2.1, 0.06)], 'pier': [(-0.75, -0.5, -0.45, 0.75, 0.44, 9.05)], 'boat': [(-0.58, -0.2, -1.9, 0.58, 0.34, 1.5)],
    'washing_raft': [(-1.3, -0.1, -0.95, 1.3, 0.19, 1.3)], 'net_rack': [(-1.95, 0, -0.06, 1.95, 1.72, 0.06)],
    'rocket': [(-0.95, 0, -0.9, -0.65, 1.93, 0.9), (-0.65, 0, -0.95, 0.95, 1.93, -0.7), (0.72, 0, -0.5, 0.92, 1.93, 0.4), (-0.9, 1.93, -0.9, 0.9, 3.4, 0.9), (1.2, 0, -0.26, 2.6, 1.1, 0.26), (2.6, 0, -0.26, 4.1, 0.45, 0.26)],
    'globe': [(-1.1, 0, -1.1, 1.1, 1.5, 1.1)], 'carousel': [(-0.95, 0, -0.95, 0.95, 0.5, 0.95)], 'handcar': [(-0.86, 0, -1.15, 0.86, 0.48, 1.15), (-0.1, 0.48, -0.3, 0.1, 1.3, 0.3)], 'sleepers': [(-1.32, 0, -1.3, 1.32, 0.62, 1.3)],
    'spool': [(-0.55, 0, -0.55, 0.55, 0.76, 0.55)], 'heat_pipe': [(-3.0, 0.5, -0.55, 3.0, 0.93, 0.55), (-1.65, 0, -0.62, -1.35, 0.5, 0.62), (1.35, 0, -0.62, 1.65, 0.5, 0.62)],
    'watch_tower': [(sx * 1.25 - 0.13, 0, sz * 1.25 - 0.13, sx * 1.25 + 0.13, 4.0, sz * 1.25 + 0.13) for sx in (-1, 1) for sz in (-1, 1)] + [(-1.35, 4.0, -1.35, 1.35, 4.09, 1.35), (-1.3, 4.09, 1.2, 1.3, 5.16, 1.3), (-1.3, 4.09, -1.3, -1.2, 5.16, 1.3), (1.2, 4.09, -1.3, 1.3, 5.16, 1.3)],
    'dump': [(-1.5, 0, -0.9, 1.5, 0.55, 0.9)], 'drum_fire': [(-0.3, 0, -0.3, 0.3, 0.88, 0.3)], 'boom': [(-3.4, 1.0, -0.1, 2.3, 1.2, 0.1), (-2.75, 0, -0.1, -2.55, 1.2, 0.1), (2.08, 0, -0.07, 2.22, 1.07, 0.07)]}.items()}
RADIUS = {f'dw_{k}': v for k, v in dict(sandbags=1.7, sandbag_nest=2.1, hedgehog=1.0, wire=2.1, block=1.3, tent=3.2, cot=1.0, stretcher=1.1, body=1.0, field_kitchen=2.0, water_tank=2.0, bucket_row=1.7, suitcases=1.1, case_open=0.9, pram=0.7,
                                         bicycle=1.0, tarp=1.9, stove=1.0, bedframes=2.4, grave=1.1, grave_helmet=1.1, notice_board=1.1, candles=0.5, pier=1.0, boat=1.0, washing_raft=1.5, net_rack=2.0, rocket=2.5, globe=1.7, carousel=1.3, handcar=1.4,
                                         sleepers=1.8, spool=0.8, heat_pipe=3.1, watch_tower=2.3, sheet_rope=0.5, dump=2.0, drum_fire=0.7, boom=3.3).items()}


# ============================================================================= the ground that a place lost

def _cut(poly, a, b):
    """(the part of a convex polygon [(x, z)] on the left of a -> b, the part on its right)."""
    side = [(b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) for p in poly]
    left, right = [], []
    for p, q, s, t in zip(poly, poly[1:] + poly[:1], side, side[1:] + side[:1]):
        if s >= 0:
            left.append(p)
        if s <= 0:
            right.append(p)
        if s * t < 0:
            u, v, k = (p, q, s / (s - t)) if p < q else (q, p, t / (t - s))             # the triangle on the other side of this edge gets the same point
            m = (u[0] + (v[0] - u[0]) * k, u[1] + (v[1] - u[1]) * k)
            left.append(m)
            right.append(m)
    return left, right


def _flat_area(p):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / 2


def lay(c, grounds):
    """Turns the grass inside of convex rings into another ground. grounds: [([(x, z), ...], material, linear colour)], of two that
    overlap the first one stays. The triangles of the base go and come back, cut along the rings, on the same planes: nothing lies
    on anything, and no blade of grass grows on what is no grass."""
    import detail_street as ds
    G, R = c.R.G, c.R
    x0, z0, x1, z1 = R.rect
    P = G.V[G.T]
    lo, hi = P.min(1), P.max(1)
    free = ~R.cut & (G.mat == ds.GRASS)
    work = {}
    for k, (ring, mat, tint) in enumerate(grounds):
        ring = [tuple(map(float, p)) for p in ring]
        if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) < 0:
            ring = ring[::-1]
        a, b = np.min(ring, 0), np.max(ring, 0)
        if a[0] > x1 or b[0] < x0 or a[1] > z1 or b[1] < z0:
            continue
        for t in np.nonzero(free & (hi[:, 0] > a[0]) & (lo[:, 0] < b[0]) & (hi[:, 2] > a[1]) & (lo[:, 2] < b[1]))[0].tolist():
            work.setdefault(t, []).append((ring, mat, tint))
    for t, rings in work.items():
        A, B, C = P[t]
        det = (B[0] - A[0]) * (C[2] - A[2]) - (C[0] - A[0]) * (B[2] - A[2])
        if abs(det) < 1e-7:
            continue
        rest, done = [[(A[0], A[2]), (B[0], B[2]), (C[0], C[2])]], []
        for ring, mat, tint in rings:
            left = []
            for piece in rest:
                outer, inner = [], piece
                for a, b in zip(ring, ring[1:] + ring[:1]):
                    inner, off = _cut(inner, a, b)
                    if len(off) > 2 and _flat_area(off) > 1e-7:
                        outer.append(off)
                    if len(inner) < 3:
                        break
                if len(inner) > 2 and _flat_area(inner) > 1e-4:
                    done.append((inner, mat, tint))
                    left += outer
                else:
                    left.append(piece)
            rest = left
        if not done:
            continue
        R.cut[t], R.tag[t] = True, ds.LAID

        def y(p):
            dx, dz = p[0] - A[0], p[1] - A[2]
            return A[1] + (dx * (C[2] - A[2]) - dz * (C[0] - A[0])) / det * (B[1] - A[1]) + (dz * (B[0] - A[0]) - dx * (B[2] - A[2])) / det * (C[1] - A[1])
        for part, mat, tint in done + [(q, ds.GRASS, None) for q in rest]:
            col = (1.0, 1.0, 1.0)
            if tint:
                n = 0.82 + 0.36 * ds.noise(part[0][0] * 0.11, part[0][1] * 0.11, 7)
                col = tuple(np.clip(np.array(tint) / ds.mean_of(mat) * n, 0, 1).tolist())
            size = ds.TILE_M.get(mat) or ds.TILE_M[mat.replace(ds.RD, '')]
            pts = [(p[0], float(y(p)), p[1]) for p in part]
            if sum(a[0] * b[2] - b[0] * a[2] for a, b in zip(pts, pts[1:] + pts[:1])) > 0:
                pts = pts[::-1]
            c.solid.quad(pts, mat, col, uv=[(px / size, -pz / size) for px, _, pz in pts])


def path(pts, w, mat='k16_dt_rd_dirt', tint=(0.30, 0.185, 0.10)):
    """The grounds of a trodden way along the points: it wanders a little and is never equally wide."""
    out = []
    P = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, b) / 2.5))
        P += [(a[0] + (b[0] - a[0]) * q / n + 0.5 * (h01(a, q, 'x') - 0.5) * (q < n), a[1] + (b[1] - a[1]) * q / n + 0.5 * (h01(a, q, 'z') - 0.5) * (q < n)) for q in range(1, n + 1)]
    edge = []
    for k, p in enumerate(P):
        a, b = P[max(0, k - 1)], P[min(len(P) - 1, k + 1)]
        L = math.dist(a, b) or 1
        h = w / 2 * (0.75 + 0.5 * h01(p, 'w'))
        edge.append(((p[0] - (b[1] - a[1]) / L * h, p[1] + (b[0] - a[0]) / L * h), (p[0] + (b[1] - a[1]) / L * h, p[1] - (b[0] - a[0]) / L * h)))
    for (a, b), (d, e) in zip(edge, edge[1:]):
        out.append(([a, b, e, d], mat, tint))
    return out


# ============================================================================= the prison of Griva in the old bridgehead

# Two walls of concrete panels with a raked strip of sand between them: their lines after the orthophoto of 2010-2011. The same number of
# points in both: the strip lies between the same segments.
OUTER = [(-3692.0, -1147.6), (-3566.0, -1034.0), (-3460.0, -1089.0), (-3219.5, -1312.0), (-3219.5, -1331.0), (-3284.0, -1429.0), (-3364.0, -1523.0), (-3375.0, -1525.6), (-3397.6, -1552.4), (-3656.0, -1332.0), (-3747.6, -1197.6), (-3731.0, -1182.0)]
INNER = [(-3685.0, -1157.0), (-3559.0, -1050.0), (-3460.0, -1101.0), (-3226.0, -1315.0), (-3226.0, -1326.0), (-3291.5, -1424.0), (-3368.0, -1510.0), (-3386.0, -1517.0), (-3398.4, -1533.0), (-3650.7, -1320.3), (-3734.0, -1203.0), (-3722.0, -1190.5)]
WALL_H, PANEL = 4.2, 3.0
# what opened the walls: (x, z, half width, how). 'blown' = from inside, the slabs lie outside; 'fell' = a panel lies flat
BREACHES = [(-3424.0, -1129.0, 4.6, 'blown'), (-3250.5, -1375.0, 3.2, 'fell'), (-3622.0, -1092.0, 1.6, 'fell')]


def _wall_panel(g, L, seed, out):
    """A panel of the wall, x = its length; the barbed wire leans to +z * out."""
    c = shade((0.86, 0.86, 0.83), seed, by=0.10)
    g.box(-0.11, -0.6, -0.15, 0.11, WALL_H + 0.06, 0.15, CONCRETE, shade(c, 1), skip='y')
    for k in range(3):                                           # three slabs on each other, each one a little off the plane
        y0, y1, o = WALL_H / 3 * k - (0.5 if k == 0 else 0), WALL_H / 3 * (k + 1) - 0.012, 0.012 * (h01(seed, k) - 0.5)
        g.box(0.11, y0, -0.07 + o, L - 0.11, y1, 0.07 + o, CONCRETE, shade(c, k, 'p', by=0.07), skip='xXy' if k == 0 else 'xX')
    a, b = (0.0, WALL_H + 0.05, 0.0), (0.0, WALL_H + 0.55, 0.38 * out)
    g.rod(a, b, 0.018, RUST, RUSTY, 4)
    for k in range(3):
        t = 0.25 + 0.35 * k
        y, z = WALL_H + 0.05 + 0.5 * t, 0.38 * out * t
        m = 0.05 + 0.05 * h01(seed, k, 'sag')
        bar(g, [(0, y, z), (L / 2, y - m, z), (L, y, z)], 0.006, RUST, (1.2, 1.1, 1.0))


def _slab(c, x, z, yaw, L, W, lean, seed):
    """A piece of a wall slab on the ground."""
    y = c.y(x, z)
    if y == y:
        v = turned(c.deco, (x, y + 0.06 + 0.22 * abs(lean), z, yaw, lean, 0.6 * lean * (h01(seed) - 0.5)))
        v.box(-L / 2, -0.07, -W / 2, L / 2, 0.07, W / 2, CONCRETE, shade((0.84, 0.84, 0.81), seed, by=0.1))
        for k in range(2):
            v.rod((L / 2, 0.0, -W / 4 + W / 2 * k), (L / 2 + 0.25 + 0.2 * h01(seed, k), 0.06, -W / 4 + W / 2 * k + 0.1), 0.008, RUST, RUSTY, 3)
        c.col.box(-L / 2, -0.1, -W / 2, L / 2, 0.16 + 0.4 * abs(lean), W / 2, METAL, at=(x, y, z, yaw), skip='y')


def prison_wall(c, line, out, seed):
    """The panels of a wall along `line`; where a road goes through there is a gap, a breach has broken slabs beside it."""
    import detail_street as ds
    x0, z0, x1, z1 = c.rect
    for s, (a, b) in enumerate(zip(line, line[1:])):
        L = math.dist(a, b)
        n = max(1, round(L / PANEL))
        ux, uz, step = (b[0] - a[0]) / L, (b[1] - a[1]) / L, L / n
        yaw = math.atan2(-uz, ux)
        for k in range(n):
            px, pz = a[0] + ux * step * k, a[1] + uz * step * k
            mx, mz = px + ux * step / 2, pz + uz * step / 2
            if not (x0 <= mx < x1 and z0 <= mz < z1):
                continue
            if any(math.hypot(mx - q[0], mz - q[1]) < q[2] + 6.0 and abs((mx - q[0]) * ux + (mz - q[1]) * uz) < q[2] for q in BREACHES):
                continue
            if any(w.cls != 'path' and abs(float(w.project(np.array([mx]), np.array([mz]))[0][0])) < w.half + 1.0 for w in c.R.ways):
                continue
            ys = [y for y in (c.y(px + ux * q, pz + uz * q) for q in (0.05, step / 2, step - 0.05)) if y == y]
            if not ys:
                continue
            _wall_panel(turned(c.deco, (px, min(ys) + 0.35 * (max(ys) - min(ys)), pz, yaw)), step, (seed, s, k), out)
            c.col.box(0, -0.6, -0.12, step, WALL_H + 0.1, 0.12, METAL, at=(px, min(ys), pz, yaw), skip='y')
            c.keep.lines.append(((px, pz), (px + ux * step, pz + uz * step), (-2, 0)))
            c.wiped.append(dict(x=mx, z=mz, r=2.4))


def prison(c):
    """The walls, the strip between them with its low signal fence, and what the breaches threw out."""
    x0, z0, x1, z1 = c.rect
    if x0 > -3200 or x1 < -3760 or z0 > -1020 or z1 < -1560:
        return
    prison_wall(c, OUTER, 1, 'o')
    prison_wall(c, INNER, -1, 'i')
    mix = lambda p, q, t: (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
    sand, track = [], []
    for k, (a, b, p, q) in enumerate(zip(OUTER, OUTER[1:], INNER, INNER[1:])):
        sand.append([a, b, q, p])
        L = math.dist(mix(a, p, 0.5), mix(b, q, 0.5))
        n = max(1, int(L / 5))
        for s in range(n):                                       # the signal fence in the middle of the strip
            e, f = (mix(mix(a, p, 0.5), mix(b, q, 0.5), t) for t in (s / n, (s + 1) / n))
            m = mix(e, f, 0.5)
            if math.dist(a, p) < 9 or not (x0 <= m[0] < x1 and z0 <= m[1] < z1) or any(math.hypot(m[0] - w[0], m[1] - w[1]) < w[2] + 7 for w in BREACHES):
                continue
            ye, yf = c.y(*e), c.y(*f)
            if ye != ye or yf != yf:
                continue
            c.deco.rod((e[0], ye - 0.3, e[1]), (e[0], ye + 1.9, e[1]), 0.03, CONCRETE, (0.8, 0.8, 0.78), 5)
            if h01('sig', k, s) < 0.86:
                for h in (0.3, 0.75, 1.2, 1.65):
                    c.deco.rod((e[0], ye + h, e[1]), (f[0], yf + h, f[1]), 0.005, RUST, (1.2, 1.1, 1.0), 3, cap=False)
    c.grounds += [(ring, 'k16_dt_rd_dirt', (0.44, 0.31, 0.175)) for ring in sand]
    for x, z, w, how in BREACHES:
        if not (x0 <= x < x1 and z0 <= z < z1):
            continue
        for k in range(14 if how == 'blown' else 5):
            a, r = 6.283 * h01(x, k), (1.0 + 1.1 * w * h01(x, k, 'r')) * (1.3 if how == 'blown' else 0.8)
            px, pz = x + r * math.cos(a), z + r * math.sin(a)
            if k % 3 or how == 'fell':
                _slab(c, px, pz, 6.283 * h01(x, k, 'y'), 0.7 + 1.5 * h01(x, k, 'l'), 0.5 + 0.8 * h01(x, k, 'w'), 0.5 * (h01(x, k, 'a') - 0.5), (x, k))
            else:
                c.put('rubble_heap', px, pz, 360 * h01(x, k, 'y'), bake=True, s=0.7 + 0.6 * h01(x, k, 's'))


# ============================================================================= grounds of other places

GROUND = {'asphalt': ('k16_dt_rd_asphalt_old', (0.150, 0.145, 0.136)), 'concrete': ('k16_dt_rd_concrete_slab', (0.33, 0.31, 0.28)), 'sand': ('k16_dt_rd_dirt', (0.44, 0.31, 0.175)),
          'gravel': ('k16_dt_rd_gravel', (0.285, 0.255, 0.21)), 'yard': ('k16_dt_rd_gravel', (0.29, 0.25, 0.20)), 'dirt': ('k16_dt_rd_dirt', (0.30, 0.185, 0.10)), 'mud': ('k16_dt_rd_mud', (0.115, 0.083, 0.056))}


def hull(pts):
    """The convex outline of the points."""
    P = sorted(map(tuple, pts))
    half = lambda Q: functools.reduce(lambda o, p: _turn_left(o, p), Q, [])
    return half(P)[:-1] + half(P[::-1])[:-1]


def _turn_left(out, p):
    while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 0:
        out.pop()
    return out + [p]


@functools.cache
def grounds():
    """`grounds` of west.json: {"kind", "ring": [[x, z], ...] (convex)} or {"kind", "way": points, "w"} or {"kind", "x", "z", "r", "rz"} (a trodden place)."""
    out = []
    for g in json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'detail', 'drone', 'west.json'), encoding='utf-8')).get('grounds') or []:
        mat, tint = GROUND[g['kind']]
        if 'way' in g:
            out += path([tuple(p) for p in g['way']], g['w'], mat, tint)
        elif 'ring' in g:
            out.append((hull(g['ring']), mat, tint))
        else:
            n = 18
            r = [1 + 0.34 * (h01(g['x'], g['z'], k) - 0.5) for k in range(n)]
            out.append((hull([(g['x'] + g['r'] * r[k] * math.cos(6.283 * k / n), g['z'] + g.get('rz', g['r']) * r[k] * math.sin(6.283 * k / n)) for k in range(n)]), mat, tint))
    return out


def build(c):
    c.grounds = []
    prison(c)
    lay(c, c.grounds + grounds())
