"""The scenes of the zone Mid (tiles i = 11 to 13), late October 2011, some weeks after the outbreak. detail_drone.py calls `build(c)`
for each tile. The list `free` of data/detail/drone/mid.json says what stands where: [{"scene", "x", "z", "yaw" (rad), ...}]; a scene belongs
to the tile of its point. Each scene is a small story with cover, a way or a place to search; all of it is invented.

A scene is built in a frame of its own: x to the right, z to the front (where people come from), y over the ground at its point.
What a player meets has simple boxes in `col`; the drawn parts are in `deco`. No two faces lie in one plane: a part that stands on
another one is 1 cm in it.
"""
import json
import math
import os

import numpy as np

import detail_field_props as fp
import detail_street as ds
import detail_things as things
from detail_street import ASPHALT, BRICK, CONCRETE, METAL, ROOT, ST, WIRE, WOOD, Shape, lin, mix01 as h01

EX = 'k16_dt_ex_'
RUST, HAY, MESH, FILM = ST + 'rust', ST + 'hay', ST + 'mesh', ST + 'film'
CANVAS, SILICATE, RED, OLD_BRICK, SHEET, BOARDS, FELT, PLASTER = (EX + n for n in ('plaster', 'brick_silicate', 'brick_red', 'brick_old', 'roof_metal', 'boards_peel', 'roof_felt', 'plaster_worn'))
MUD, DIRT = 'k16_dt_rd_mud', 'k16_dt_rd_dirt'
# the colour that Shape.emit gives a part with the tint 1
GROUND = {METAL: (1.0, 1.0, 1.0), CONCRETE: (0.27, 0.26, 0.24), WOOD: (0.33, 0.29, 0.24), BRICK: (0.38, 0.17, 0.11), HAY: (0.31, 0.25, 0.15), RUST: (0.15, 0.07, 0.04)}
SCALE = {CANVAS: 2.5, SILICATE: 1.04, RED: 1.56, OLD_BRICK: 2.6, SHEET: 1.2, BOARDS: 1.4, FELT: 2.0, PLASTER: 3.0, MUD: 2.0, DIRT: 3.0}
DATA = os.path.join(ROOT, 'data', 'detail', 'drone', 'mid.json')


def paint(hexa, mat=METAL, k=1.0):
    """The tint that gives the material this colour."""
    base = GROUND[mat] if mat in GROUND else ds.mean_of(mat)[:3]
    return tuple(min(4.0, c * k / max(b, 1e-3)) for c, b in zip(lin(hexa), base))


def matrix(yaw=0.0, pitch=0.0, roll=0.0):
    """yaw round y, then pitch round the own x, roll round the own z."""
    (a, b), (c, d), (e, f) = ((math.cos(q), math.sin(q)) for q in (yaw, pitch, roll))
    return np.array([[a, 0, b], [0, 1, 0], [-b, 0, a]]) @ np.array([[1, 0, 0], [0, c, -d], [0, d, c]]) @ np.array([[e, -f, 0], [f, e, 0], [0, 0, 1]])


class Kit(Shape):
    """A Shape with the boxes that a player meets (`hit`), and with more tools."""

    def __init__(self):
        super().__init__()
        self.hits = []                     # [8 corners]

    def quad(self, pts, mat, tint=(1, 1, 1), uv=None):
        if uv is None and mat in SCALE:                       # Shape knows the size of few pictures
            P = np.asarray(pts, float)
            a = P[1] - P[0]
            a = a / (np.linalg.norm(a) or 1)
            b = np.cross(np.cross(a, P[-1] - P[0]), a)
            b = b / (np.linalg.norm(b) or 1)
            if abs(a[1]) > abs(b[1]):
                a, b = b, a
            uv = [(float(p @ a) / SCALE[mat], float(p @ b) / SCALE[mat]) for p in P]
        if len(pts) == 4:                                     # a bent quad: always the same diagonal, so that two skins do not cross
            P = np.asarray(pts, float)
            n = np.cross(P[2] - P[0], P[3] - P[1])
            if abs((P[1] - P[0]) @ n) > 0.002 * np.linalg.norm(n):
                for k in ((0, 1, 2), (0, 2, 3)):
                    super().quad([pts[q] for q in k], mat, tint, [uv[q] for q in k] if uv else None)
                return
        super().quad(pts, mat, tint, uv)

    def hit(self, x0, y0, z0, x1, y1, z1):
        self.hits.append(np.array([(x, y, z) for y in (y0, y1) for x, z in ((x0, z0), (x1, z0), (x1, z1), (x0, z1))], float))

    def add(self, g, x=0.0, y=0.0, z=0.0, yaw=0.0, s=1.0, pitch=0.0, roll=0.0):
        T, o = matrix(yaw, pitch, roll) * s, np.array([x, y, z], float)
        for mat, m in g.by.items():
            t = self.by.setdefault(mat, dict(V=[], F=[], uv=[], col=[]))
            n = len(t['V'])
            t['V'] += [tuple(p) for p in (np.asarray(m['V'], float) @ T.T + o).tolist()]
            t['F'] += [[n + q for q in f] for f in m['F']]
            t['uv'] += m['uv']
            t['col'] += m['col']
        self.hits += [h @ T.T + o for h in getattr(g, 'hits', ())]
        return self

    def sheet(self, pts, mat, tint, back=None, t=0.006):
        """A thin thing with two faces."""
        P = np.asarray(pts, float)
        n = np.cross(P[1] - P[0], P[2] - P[0])
        n = n / (np.linalg.norm(n) or 1) * t
        self.quad(P, mat, tint)
        self.quad(np.roll((P - n)[::-1], 1, 0), mat, back or tuple(0.8 * c for c in tint))

    def beam(self, a, b, w, h, mat, tint, up=(0, 1, 0), caps=True):
        """A bar of w x h from a to b."""
        A, B = np.asarray(a, float), np.asarray(b, float)
        d = B - A
        d /= np.linalg.norm(d)
        u = np.cross(d, up) if abs(d @ np.asarray(up, float)) < 0.97 else np.cross(d, (1.0, 0, 0))
        u /= np.linalg.norm(u)
        v = np.cross(u, d)
        r = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
        p, q = ([c + u * i * w / 2 + v * k * h / 2 for i, k in r] for c in (A, B))
        for k in range(4):
            m = (k + 1) % 4
            self.quad([p[m], p[k], q[k], q[m]], mat, tint)
        if caps:
            self.quad(p, mat, tint)
            self.quad(q[::-1], mat, tint)

    def wheel(self, x, y, z0, z1, r, mat, tint, n=14):
        """A cylinder along z."""
        self.rod((x, y, z0), (x, y, z1), r, mat, tint, n)

    def loft(self, rings, mat, tint, skip=lambda i, q: False, flip=False):
        """A skin through closed rings of the same number of points; tint: a colour or f(i, q)."""
        for i, (a, b) in enumerate(zip(rings, rings[1:])):
            n = len(a)
            for q in range(n):
                if not skip(i, q):
                    f = [a[q], a[(q + 1) % n], b[(q + 1) % n], b[q]]
                    self.quad(f[::-1] if flip else f, mat, tint(i, q) if callable(tint) else tint)

    def tris(self):
        return sum(len(f) - 2 for m in self.by.values() for f in m['F'])


def vary(c, *key, by=0.14):
    f = 1 - by + 2 * by * h01(*key)
    return tuple(v * f for v in c)


# ============================================================================= the things

OLIVE, SAND, GREEN, BLUE, GREYP = '#4d5138', '#8b7d5c', '#3f5744', '#3b5a72', '#7d8183'


def bag(g, x, y, z, yaw, key, L=0.58, H=0.16, W=0.34, hexa='#8d8163'):
    """A sandbag: a box with round ends and a soft back."""
    a, b, c, s = L / 2, W / 2, math.cos(yaw), math.sin(yaw)
    at = lambda p, h, q: (x + c * p + s * q, y + h, z - s * p + c * q)
    lo = [(-a, -0.55 * b), (-0.62 * a, -b), (0.62 * a, -b), (a, -0.55 * b), (a, 0.55 * b), (0.62 * a, b), (-0.62 * a, b), (-a, 0.55 * b)]
    low = [at(p * 0.94, 0.0, q * 0.90) for p, q in lo]
    mid = [at(p, H * 0.52, q) for p, q in lo]
    top = [at(p * 0.80, H * (1 + 0.10 * (h01(key, k) - 0.5)), q * 0.66) for k, (p, q) in enumerate(lo)]
    t = vary(paint(hexa, CANVAS), key)
    for A, B in ((low, mid), (mid, top)):
        for q in range(8):
            m = (q + 1) % 8
            g.quad([A[m], A[q], B[q], B[m]], CANVAS, t)
    g.quad(top[::-1], CANVAS, vary(t, key, 'top', by=0.06))


def sandbags(g, pts, rows, key, h=lambda x, z: 0.0, gone=0.06):
    """A wall of bags along the polyline `pts` [(x, z)]; the upper rows are shorter, some bags fell down."""
    step, rise = 0.53, 0.135
    for m, (p, q) in enumerate(zip(pts, pts[1:])):
        L, yaw = math.dist(p, q), math.atan2(-(q[1] - p[1]), q[0] - p[0])
        u = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
        for r in range(rows):
            n = int((L - 0.10 * r) / step)
            off = (L - n * step) / 2 + step / 2
            for k in range(n):
                t = off + k * step + (0.13 if r % 2 else -0.13)
                if (r == rows - 1 and h01(key, m, k, 'gone') < 4 * gone) or not 0.1 < t < L - 0.05:
                    continue
                j = 0.03 * (h01(key, m, r, k) - 0.5)
                x, z = p[0] + u[0] * t - u[1] * j, p[1] + u[1] * t + u[0] * j
                bag(g, x, h(x, z) - 0.03 + r * rise, z, yaw + 0.12 * (h01(key, m, r, k, 'y') - 0.5), (key, m, r, k))
        for k in range(max(1, round(L / 1.5))):               # the boxes follow the ground
            a, b = k / max(1, round(L / 1.5)) * L, (k + 1) / max(1, round(L / 1.5)) * L
            c = (a + b) / 2
            w = Kit()
            w.hit(-(b - a) / 2, -0.2, -0.17, (b - a) / 2, rows * rise, 0.17)
            g.add(w, p[0] + u[0] * c, h(p[0] + u[0] * c, p[1] + u[1] * c), p[1] + u[1] * c, yaw)


def block(g, x, y, z, yaw, key, L=2.38, H=0.58, W=0.40):
    """A concrete block of a foundation, 2.4 m: two notches with the loops of the crane."""
    b, t = Kit(), vary(paint('#a19e95', CONCRETE), key, by=0.10)
    e = 0.015
    ring = [(-W / 2 + e, 0), (W / 2 - e, 0), (W / 2, e), (W / 2, H - e), (W / 2 - e, H), (-W / 2 + e, H), (-W / 2, H - e), (-W / 2, e)]
    a, c = ([(s * L / 2, q, p) for p, q in ring] for s in (-1, 1))
    for k in range(8):
        m = (k + 1) % 8
        b.quad([a[m], a[k], c[k], c[m]], CONCRETE, t)
    b.quad(a, CONCRETE, vary(t, 1))
    b.quad(c[::-1], CONCRETE, vary(t, 2))
    for s in (-1, 1):
        for p, q in (((s * 0.62 - 0.08, H - 0.02, 0), (s * 0.62 - 0.05, H + 0.10, 0)), ((s * 0.62 - 0.05, H + 0.10, 0), (s * 0.62 + 0.05, H + 0.10, 0)), ((s * 0.62 + 0.05, H + 0.10, 0), (s * 0.62 + 0.08, H - 0.02, 0))):
            b.rod(p, q, 0.008, RUST, (1, 1, 1), 4, cap=False)
    b.hit(-L / 2, 0, -W / 2, L / 2, H, W / 2)
    g.add(b, x, y, z, yaw)


def striped(g, x0, x1, y0, y1, z, n):
    """Red and white stripes on a face that looks to +z."""
    for k in range(n):
        a, b = x0 + (x1 - x0) * k / n, x0 + (x1 - x0) * (k + 1) / n
        g.quad([(a, y0, z), (b, y0, z), (b, y1, z), (a, y1, z)], METAL, paint('#a8322a' if k % 2 else '#d6d4cc', METAL))


def hedgehog(g, x, y, z, yaw, key, r=0.95):
    """An anti-tank hedgehog: three rails through one point."""
    b = Kit()
    t = vary(paint('#5b4436', RUST), key)
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.2
        d = np.array([math.cos(a) * 0.82, 0.573, math.sin(a) * 0.82]) * r
        side = np.cross(d / r, (0, 1, 0))
        o = side / np.linalg.norm(side) * 0.05 + (0, 0.54 + 0.012 * k, 0)
        b.beam(o - d, o + d, 0.012, 0.13, RUST, t)
        for s in (-1, 1):
            q = np.cross(side, d)
            q = q / np.linalg.norm(q) * 0.068 * s
            b.beam(o - d * 0.998 + q, o + d * 0.998 + q, 0.13, 0.012, RUST, vary(t, k, s))
    b.hit(-0.5, 0, -0.5, 0.5, 0.95, 0.5)
    g.add(b, x, y, z, yaw)


def razor(g, p, q, h=lambda x, z: 0.0, r=0.42, pitch=0.34):
    """A coil of razor wire from p to q (x, z) with its stakes."""
    L = math.dist(p, q)
    u, n = ((q[0] - p[0]) / L, (q[1] - p[1]) / L), int(L / pitch)
    at = lambda t, a: (p[0] + u[0] * t - u[1] * r * math.cos(a), h(p[0] + u[0] * t, p[1] + u[1] * t) + r * 0.97 + r * math.sin(a) * 1.02, p[1] + u[1] * t + u[0] * r * math.cos(a))
    N, last = 9, None
    for k in range(n * N + 1):
        c = at(L * k / (n * N), 2 * math.pi * k / N + 0.3)
        if last:
            g.rod(last, c, 0.007, METAL, paint('#6d7174'), 3, cap=False)
        last = c
    for t in np.arange(0.2, L + 0.1, max(1.6, (L - 0.4) / max(1, round(L / 2.2)) - 1e-6)):
        x, z = p[0] + u[0] * t, p[1] + u[1] * t
        g.beam((x, h(x, z) - 0.3, z), (x + 0.03, h(x, z) + 1.05, z), 0.035, 0.035, RUST, (1, 1, 1))
    m = max(1, round(L / 2))
    for k in range(m):
        c = (k + 0.5) / m * L
        w = Kit()
        w.hit(-L / m / 2, -0.1, -0.34, L / m / 2, 0.84, 0.34)
        g.add(w, p[0] + u[0] * c, h(p[0] + u[0] * c, p[1] + u[1] * c), p[1] + u[1] * c, math.atan2(-u[1], u[0]))


def boom(g, L=5.2, up=0.0):
    """A barrier of a road block: a post with its weight at x = 0, a beam to +x, open by the angle `up`."""
    g.box(-0.16, -0.3, -0.13, 0.16, 0.98, 0.13, METAL, paint('#c9c6bc'), skip='y')
    g.box(-0.17, 0.30, -0.14, 0.17, 0.46, 0.14, METAL, paint('#a8322a'), skip='')
    b = Kit()
    n = 9
    for k in range(n):
        a = -0.9 + (L + 0.9) * k / n
        b.box(a, -0.045, -0.035, a + (L + 0.9) / n, 0.045, 0.035, METAL, paint('#a8322a' if k % 2 else '#d6d4cc'), skip='' if k in (0, n - 1) else 'xX')
    b.box(-1.05, -0.20, -0.10, -0.55, 0.12, 0.10, CONCRETE, (0.9, 0.9, 0.9))
    b.hit(0.2, -0.06, -0.05, L, 0.06, 0.05)
    g.add(b, 0.0, 1.03, 0.19, roll=up)
    if up < 0.3:
        g.box(L - 0.12, -0.3, 0.14, L - 0.06, 0.985, 0.24, METAL, paint('#55595b'), skip='y')
    g.hit(-0.18, 0, -0.15, 0.18, 1.1, 0.15)


def booth(g):
    """The booth of a guard, 1.5 x 1.5 m: sheet on a frame, windows without glass, the door stands open to -x."""
    wall, frame = paint('#566b58', SHEET), paint('#3d4a40')
    for x in (-0.75, 0.75):
        for z in (-0.75, 0.75):
            g.box(x - 0.04, -0.2, z - 0.04, x + 0.04, 2.25, z + 0.04, METAL, frame, skip='y')
    w = lambda x0, x1, z0, z1, y0, y1: (g.box(x0, y0, z0, x1, y1, z1, SHEET, wall), g.hit(x0, y0, z0, x1, y1, z1))
    for z in (-0.75, 0.75):
        w(-0.71, 0.71, z - 0.02, z + 0.02, 0.05, 1.05)
        g.box(-0.71, 1.95, z - 0.021, 0.71, 2.2, z + 0.021, SHEET, wall)
    w(0.73, 0.77, -0.71, 0.71, 0.05, 1.05)
    g.box(0.729, 1.95, -0.71, 0.771, 2.2, 0.71, SHEET, wall)
    w(-0.77, -0.73, -0.71, -0.20, 0.05, 2.2)
    d = Kit()                                                   # the door
    d.box(0, 0.06, -0.02, 0.86, 2.14, 0.02, SHEET, vary(wall, 'door'))
    d.hit(0, 0.06, -0.03, 0.86, 2.14, 0.03)
    g.add(d, -0.80, 0, 0.72, math.radians(197))
    g.box(-0.72, -0.1, -0.72, 0.72, 0.06, 0.72, WOOD, (0.7, 0.7, 0.7), skip='y')
    g.box(-0.95, 2.24, -0.95, 0.95, 2.31, 0.95, SHEET, paint('#77706a', SHEET))
    g.box(0.30, 0.86, -0.70, 0.72, 0.90, 0.70, WOOD, (1, 1, 1))                   # a shelf with a thermos and papers
    g.tube(0.5, -0.35, 0.89, 1.16, 0.05, 0.045, METAL, paint('#8c2f2b'), n=8)
    g.quad([(0.38, 0.908, 0.35), (0.62, 0.908, 0.40), (0.66, 0.908, 0.12), (0.41, 0.908, 0.08)], METAL, paint('#cfcabb'))
    g.box(-0.05, 0.05, 0.25, 0.30, 0.50, 0.58, WOOD, (0.8, 0.75, 0.7))


def text_board(g, text, x=0.0, y=1.5, h=0.20, posts=True):
    """A plate with words in the letters of the town."""
    b = Shape()
    try:
        H, W = things._name_plate(b, text, y, h)
    except TypeError:
        return
    g.add(b, x, 0, 0)
    if posts:
        for s in (-1, 1):
            g.box(x + s * W * 0.36 - 0.03, -1.1, -0.02, x + s * W * 0.36 + 0.03, y + h / 2 + 0.08, 0.035, WOOD, (0.9, 0.85, 0.8), skip='y')


def papers(g, W=1.7, H=1.15, low=1.0, key='p'):
    """A board of planks under a small roof with lists and letters: who looks for whom."""
    for x in (-W / 2, W / 2):
        g.box(x - 0.05, -0.4, -0.05, x + 0.05, low + H + 0.18, 0.05, WOOD, (0.75, 0.72, 0.68), skip='y')
    n = 6
    for k in range(n):
        y0 = low + H * k / n
        g.box(-W / 2 - 0.04, y0 + 0.006, 0.045, W / 2 + 0.04, y0 + H / n - 0.006, 0.072, WOOD, vary((0.85, 0.80, 0.74), key, k))
    g.beam((-W / 2 - 0.2, low + H + 0.16, 0.17), (W / 2 + 0.2, low + H + 0.16, 0.17), 0.30, 0.025, WOOD, (0.6, 0.55, 0.5), up=(0, 1, 0.5))
    k = 0
    for row in range(int((H - 0.05) / 0.27)):
        x = -W / 2 + 0.06
        while x < W / 2 - 0.16:
            w, t = 0.15 + 0.07 * h01(key, k, 'w'), h01(key, k)
            if t < 0.86:
                y, hh, a = low + 0.06 + row * 0.27 + 0.03 * h01(key, k, 'y'), 0.20, 0.16 * (h01(key, k, 'a') - 0.5)
                c, s, z = math.cos(a), math.sin(a), 0.078 + 0.012 * (k % 3)
                P = [(x + c * p - s * q, y + s * p + c * q, z) for p, q in ((0, 0), (w, 0), (w, hh), (0, hh))]
                g.quad(P, METAL, vary(paint(('#d8d3c3', '#cfcab9', '#d9d9d6', '#c8bd9e')[k % 4]), key, k))
                m = [(x + c * p - s * q, y + s * p + c * q, z + 0.006) for p, q in ((0.02, 0.09), (w - 0.02, 0.09), (w - 0.02, hh - 0.02), (0.02, hh - 0.02))]
                if t < 0.5:
                    g.quad(m, METAL, paint('#6c675e' if t < 0.3 else '#3e4246'))           # a photo
            x += w + 0.03
            k += 1
    g.hit(-W / 2 - 0.05, 0, -0.06, W / 2 + 0.05, low + H + 0.2, 0.09)


def wardrobe(g, key, lie=False):
    """An old wardrobe of two doors, 1.1 x 1.8 x 0.55 m."""
    t = paint(('#5b3c28', '#6f5335', '#8a765a', '#4b3a2e')[int(4 * h01(key))], WOOD)
    g.box(-0.55, 0.0, -0.27, 0.55, 1.80, 0.27, WOOD, t)
    for s in (-1, 1):
        g.box(s * 0.275 - 0.255, 0.10, 0.262, s * 0.275 + 0.255, 1.74, 0.285, WOOD, vary(t, key, s, by=0.2), skip='z')
        g.box(s * 0.06 - 0.012, 0.85, 0.28, s * 0.06 + 0.012, 0.98, 0.305, METAL, paint('#a89a6a'), skip='z')
    g.hit(-0.55, 0, -0.27, 0.55, 1.8, 0.28)


def fridge(g):
    """A round-shouldered fridge of the 60s, its door half open."""
    w = paint('#c9c7ba')
    r = lambda y, k: [(-0.29 * k, y, -0.28), (0.29 * k, y, -0.28), (0.29 * k, y, 0.22), (-0.29 * k, y, 0.22)][::-1]
    g.loft([r(0.06, 1), r(1.22, 1), r(1.33, 0.92), r(1.38, 0.7)], METAL, w)
    g.quad(r(1.38, 0.7), METAL, w)
    d = Kit()
    d.box(0, 0.10, 0, 0.56, 1.28, 0.07, METAL, vary(w, 'd'))
    d.box(0.47, 0.72, 0.065, 0.51, 0.92, 0.10, METAL, paint('#8f9294'), skip='z')
    g.add(d, -0.28, 0, 0.235, -0.5)
    g.quad([(-0.25, 0.12, 0.226), (0.25, 0.12, 0.226), (0.25, 1.24, 0.226), (-0.25, 1.24, 0.226)], METAL, paint('#3a3d3c'))
    for y in (0.45, 0.80):
        g.box(-0.25, y, 0.0, 0.25, y + 0.012, 0.30, METAL, paint('#9a9d9c'), skip='z')
    g.hit(-0.3, 0, -0.28, 0.3, 1.38, 0.26)


def door_leaf(g, key):
    """A panel door, 0.8 x 2.0 m, in the plane z = 0."""
    t = paint(('#c9c3b2', '#6b4a30', '#7d8f8b', '#a59a80')[int(4 * h01(key, 'd'))], WOOD)
    g.box(-0.4, 0, -0.02, 0.4, 2.0, 0.02, WOOD, t)
    for s in (-1, 1):
        for y0, y1 in ((0.15, 0.85), (1.05, 1.85)):
            g.box(-0.29, y0, s * 0.024 - 0.006, 0.29, y1, s * 0.024 + 0.006, WOOD, vary(t, key, y0, by=0.2))
    g.hit(-0.4, 0, -0.03, 0.4, 2.0, 0.03)


def bed_frame(g):
    """The iron back and the net of a hospital bed, upright."""
    t = paint('#8e9a9c')
    for x in (-0.45, 0.45):
        g.rod((x, 0, 0), (x, 1.95, 0), 0.02, METAL, t, 6)
    for y in (0.03, 0.5, 1.0, 1.5, 1.92):
        g.rod((-0.45, y, 0.0), (0.45, y, 0.0), 0.012, METAL, vary(t, y), 5, cap=False)
    g.sheet([(-0.43, 0.05, 0.006), (0.43, 0.05, 0.006), (0.43, 1.9, 0.006), (-0.43, 1.9, 0.006)], MESH, paint('#6b6f70'))
    g.hit(-0.47, 0, -0.03, 0.47, 1.95, 0.03)


def mattress(g, key, L=1.9, W=0.8, H=0.14):
    t = paint(('#a79f8c', '#8c94a0', '#9b8474')[int(3 * h01(key))], CANVAS)
    a = [(-L / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2), (-L / 2, W / 2)]
    ring = lambda y, k: [(x * k, y + 0.02 * h01(key, x, z, y), z * k) for x, z in a]
    g.loft([ring(0, 0.97), ring(H * 0.5, 1.0), ring(H, 0.97)], CANVAS, t, flip=True)
    g.quad(ring(H, 0.97)[::-1], CANVAS, vary(t, key, 'top'))
    for k in range(3):                                            # the stripes of the ticking
        x = -L * 0.28 + k * L * 0.28
        g.box(x - 0.05, H * 0.9, -W / 2 * 0.93, x + 0.05, H + 0.028, W / 2 * 0.93, CANVAS, tuple(0.6 * v for v in t), skip='y')


def suitcase(g, key, L=0.62, H=0.42, W=0.19):
    """Stands on its long edge."""
    t = paint(('#5a3a24', '#3b4438', '#6e5d46', '#2f3a4a', '#7a2f28')[int(5 * h01(key, 'c'))], METAL)
    g.box(-L / 2, 0, -W / 2, L / 2, H, W / 2, METAL, t)
    for s in (-1, 1):
        g.box(s * L * 0.28 - 0.02, -0.004, -W / 2 - 0.006, s * L * 0.28 + 0.02, H + 0.006, W / 2 + 0.006, METAL, tuple(0.5 * v for v in t))
    g.box(-0.07, H, -0.012, 0.07, H + 0.035, 0.012, METAL, tuple(0.4 * v for v in t), skip='y')


def bundle(g, key, r=0.34):
    """Clothes and a blanket tied into a sheet."""
    t = paint(('#8d8676', '#6d5f6b', '#5f6f62', '#7c5345', '#9a927e')[int(5 * h01(key, 'b'))], CANVAS)
    n = 8
    ring = lambda y, k, s: [(r * k * (0.86 + 0.28 * h01(key, s, q)) * math.cos(2 * math.pi * q / n), y, -r * k * (0.86 + 0.28 * h01(key, s, q, 1)) * math.sin(2 * math.pi * q / n)) for q in range(n)]
    R = [ring(-0.02, 0.75, 0), ring(r * 0.5, 1.0, 1), ring(r * 1.05, 0.72, 2), ring(r * 1.3, 0.16, 3), ring(r * 1.55, 0.3, 4)]
    g.loft(R, CANVAS, lambda i, q: vary(t, key, i, q))
    g.quad(R[-1], CANVAS, t)


def tourist_tent(g, hexa='#a4622c', L=2.1, W=1.5, H=1.15, open_=True, torn=False):
    """A tent of cotton for two people: a ridge, guy ropes, the front (+z) open."""
    t = paint(hexa, CANVAS)
    a, b, z0, z1 = (-W / 2, 0), (W / 2, 0), -L / 2, L / 2
    sag = H - 0.07
    ridge = [(0, H, z1), (0, sag, 0), (0, H, z0)]
    for s in (-1, 1):
        for k, (p, q) in enumerate(zip(ridge, ridge[1:])):
            if torn and s > 0 and k == 0:
                continue
            f = [(s * W / 2, -0.02, q[2]), (s * W / 2, -0.02, p[2]), p, q]
            g.sheet(f if s > 0 else f[::-1], CANVAS, vary(t, s, k))
    g.sheet([(W / 2, -0.02, z0 + 0.01), (-W / 2, -0.02, z0 + 0.01), (0, H - 0.01, z0 + 0.01)], CANVAS, vary(t, 9))
    for s in (-1, 1) if open_ else ():
        f = [(s * W / 2, -0.02, z1), (s * W * 0.44, 0.0, z1 + 0.35), (0, H - 0.02, z1 + 0.012 * s)]
        g.sheet(f if s > 0 else f[::-1], CANVAS, vary(t, s, 'flap'))
    for z, s in ((z1 + 0.02, 1), (z0 - 0.02, -1)):
        g.rod((0, -0.1, z), (0, H + 0.03, z), 0.014, METAL, paint('#9a9d9c'), 5)
        g.rod((0, H, z), (0, -0.03, z + 1.0 * s), 0.004, WIRE, (1, 1, 1), 3, cap=False)
    g.quad([(-W / 2 + 0.05, 0.03, z1 - 0.05), (W / 2 - 0.05, 0.03, z1 - 0.05), (W / 2 - 0.05, 0.03, z0 + 0.05), (-W / 2 + 0.05, 0.03, z0 + 0.05)], CANVAS, paint('#4a4f4a', CANVAS))
    g.hit(-W / 2, 0, z0, -W / 4, H * 0.5, z1)
    g.hit(W / 4, 0, z0, W / 2, H * 0.5, z1)


def awning(g, W=4.6, D=3.4, H=2.35, hexa=OLIVE):
    """A canvas roof on poles, its back wall down."""
    t, pole = paint(hexa, CANVAS), paint('#6b6450', WOOD)
    for x in (-W / 2, 0, W / 2):
        for z, h in ((-D / 2, H - 0.35), (D / 2, H - 0.25)):
            g.rod((x, -0.3, z), (x, h + 0.02, z), 0.028, WOOD, pole, 6)
            g.hit(x - 0.04, 0, z - 0.04, x + 0.04, h, z + 0.04)
    g.rod((-W / 2, -0.3, 0), (-W / 2, H, 0), 0.03, WOOD, pole, 6)
    g.rod((W / 2, -0.3, 0), (W / 2, H, 0), 0.03, WOOD, pole, 6)
    n = 4
    for k in range(n):
        x0, x1 = -W / 2 - 0.12 + (W + 0.24) * k / n, -W / 2 - 0.12 + (W + 0.24) * (k + 1) / n
        y = [H + 0.03 - 0.10 * math.sin(math.pi * q / n) for q in (k, k + 1)]
        for zz, hh in ((D / 2 + 0.2, H - 0.24), (-D / 2 - 0.1, H - 0.34)):
            e = [(x0, hh, zz), (x1, hh, zz), (x1, y[1], 0), (x0, y[0], 0)]
            g.sheet(e if zz > 0 else e[::-1], CANVAS, vary(t, k, zz))
        if k != 2:
            b = [(x0, 0.02, -D / 2 - 0.06 - 0.05 * (k % 2)), (x1, 0.02, -D / 2 - 0.11 + 0.05 * (k % 2)), (x1, H - 0.37, -D / 2 - 0.06), (x0, H - 0.37, -D / 2 - 0.06)]
            g.sheet(b, CANVAS, vary(t, k, 'b'))
    for x in (-W / 2, W / 2):
        for z, s in ((D / 2, 1), (-D / 2, -1)):
            g.rod((x, H - 0.32, z), (x * 1.16, -0.05, z + s * 1.3), 0.005, WIRE, (1, 1, 1), 3, cap=False)


def cot(g, key, used=True):
    """A folding bed of canvas on a steel frame, with a grey blanket."""
    t = paint('#5e6355', CANVAS)
    for s in (-1, 1):
        g.rod((s * 0.95, 0.40, -0.33), (s * 0.95, 0.40, 0.33), 0.014, METAL, paint('#7d8183'), 5)
        g.rod((-0.95, 0.40, s * 0.33), (0.95, 0.40, s * 0.33), 0.014, METAL, paint('#7d8183'), 5)
        for x in (-0.7, 0.0, 0.7):
            g.rod((x, -0.02, s * 0.28), (x, 0.40, s * 0.33), 0.011, METAL, paint('#7d8183'), 4, cap=False)
    g.sheet([(-0.94, 0.395, 0.32), (0.94, 0.395, 0.32), (0.94, 0.395, -0.32), (-0.94, 0.395, -0.32)], CANVAS, t)
    if used:
        b = paint(('#5b5a5e', '#6a4a42', '#4a5560')[int(3 * h01(key))], CANVAS)
        P = [(x, 0.42 + 0.05 * h01(key, x, z), z) for x, z in ((-0.5, 0.36), (0.1, 0.37), (0.85, 0.35), (0.8, -0.34), (0.1, -0.35), (-0.45, -0.34))]
        g.sheet([P[0], P[1], P[4], P[5]], CANVAS, b)
        g.sheet([P[1], P[2], P[3], P[4]], CANVAS, vary(b, 2))
        g.sheet([(-0.45, 0.10, 0.375), (0.75, 0.16, 0.38), (0.85, 0.44, 0.362), (-0.5, 0.45, 0.365)], CANVAS, vary(b, 3))
        p = Kit()
        bag(p, 0, 0, 0, 1.57, (key, 'pillow'), 0.5, 0.12, 0.30, '#b9b4a4')
        g.add(p, -0.74, 0.40, 0.0)
    g.hit(-0.96, 0, -0.34, 0.96, 0.46, 0.34)


def crate(g, key, L=0.8, H=0.38, W=0.5, hexa=OLIVE, lid=True):
    """An army box of boards with its lid (half off)."""
    t = vary(paint(hexa, WOOD), key)
    for s in (-1, 1):
        g.box(-L / 2, 0, s * (W / 2 - 0.01) - 0.01, L / 2, H, s * (W / 2 - 0.01) + 0.01, WOOD, t, skip='y')
        g.box(s * (L / 2 - 0.01) - 0.01, 0.0, -W / 2 + 0.02, s * (L / 2 - 0.01) + 0.01, H - 0.004, W / 2 - 0.02, WOOD, vary(t, s), skip='y')
        g.box(s * L * 0.3 - 0.03, 0.02, -W / 2 - 0.018, s * L * 0.3 + 0.03, H - 0.02, W / 2 + 0.018, WOOD, vary(t, 4, s))
    if lid:
        q = Kit()
        q.box(-L / 2 - 0.02, 0, -W / 2 - 0.02, L / 2 + 0.02, 0.025, W / 2 + 0.02, WOOD, vary(t, 'lid'))
        if h01(key, 'off') < 0.5:
            g.add(q, 0.0, H + 0.002, 0.0, 0.0)
        else:
            g.add(q, 0.12, 0.10, W / 2 + 0.16, 0.06, pitch=-1.15)
            g.quad([(-L / 2 + 0.03, 0.15, W / 2 - 0.03), (L / 2 - 0.03, 0.15, W / 2 - 0.03), (L / 2 - 0.03, 0.15, -W / 2 + 0.03), (-L / 2 + 0.03, 0.15, -W / 2 + 0.03)], HAY, (0.7, 0.65, 0.5))
    g.hit(-L / 2, 0, -W / 2, L / 2, H + 0.02, W / 2)


def stretcher(g):
    for s in (-1, 1):
        g.rod((-1.1, 0.14, s * 0.27), (1.1, 0.14, s * 0.27), 0.018, WOOD, (1, 0.95, 0.85), 6)
        g.box(-0.72, 0.0, s * 0.27 - 0.012, -0.69, 0.13, s * 0.27 + 0.012, METAL, paint('#55595b'), skip='yY')
        g.box(0.69, 0.0, s * 0.27 - 0.012, 0.72, 0.13, s * 0.27 + 0.012, METAL, paint('#55595b'), skip='yY')
    g.sheet([(-0.9, 0.135, 0.26), (0.9, 0.135, 0.26), (0.9, 0.135, -0.26), (-0.9, 0.135, -0.26)], CANVAS, paint('#767a66', CANVAS))
    g.quad([(-0.3, 0.139, 0.16), (0.2, 0.139, 0.19), (0.25, 0.139, -0.12), (-0.24, 0.139, -0.17)], METAL, paint('#4c1b16'))


def milk_can(g, key):
    t = vary(paint('#8f9496'), key)
    for (r0, y0), (r1, y1) in zip([(0.17, 0), (0.17, 0.42), (0.10, 0.54), (0.115, 0.60)], [(0.17, 0.42), (0.10, 0.54), (0.115, 0.60), (0.12, 0.66)]):
        g.tube(0, 0, y0, y1, r0, r1, METAL, t, n=10, cap=False)
    g.tube(0, 0, 0.64, 0.69, 0.13, 0.12, METAL, vary(t, 2), n=10)
    for s in (-1, 1):
        g.rod((s * 0.10, 0.50, 0.0), (s * 0.19, 0.40, 0.0), 0.012, METAL, t, 4)


def milk_platform(g):
    """The platform at the road where the milk lorry took the cans: planks at the height of its bed, steps, a roof."""
    t = (0.85, 0.82, 0.78)
    for x in (-1.5, 0, 1.5):
        for z in (-0.75, 0.75):
            g.box(x - 0.07, -0.4, z - 0.07, x + 0.07, 0.93 if z > 0 else 3.0, z + 0.07, WOOD, vary(t, x, z), skip='y')
        g.beam((x, 0.875, -0.85), (x, 0.875, 0.85), 0.08, 0.12, WOOD, vary(t, x))
        g.beam((x, 2.96, -0.85), (x, 3.16 - 0.02, 0.95), 0.07, 0.10, WOOD, vary(t, x, 1))
        g.beam((x, 1.85, -0.72), (x, 3.08, 0.60), 0.05, 0.07, WOOD, vary(t, x, 2))
    for k in range(11):
        z = -0.80 + 0.16 * k
        if k != 7:
            g.box(-1.72, 0.935, z - 0.07, 1.72 - 0.2 * (k == 4), 0.975, z + 0.07, WOOD, vary(t, 'p', k, by=0.2))
    for k in range(5):
        a = -1.95 + 0.78 * k
        g.beam((a + 0.39, 3.055, -0.98), (a + 0.39, 3.25, 1.12), 0.80 if k % 2 else 0.76, 0.02 if k % 2 else 0.035, SHEET, vary(paint('#7a6e62', SHEET), k))
    for k in range(3):                                         # the steps at the left end
        g.box(-2.62 + 0.29 * k, 0.15 + 0.245 * k, -0.45, -2.30 + 0.29 * k, 0.19 + 0.245 * k, 0.45, WOOD, vary(t, 's', k))
        g.hit(-2.62 + 0.29 * k, 0, -0.45, -1.7, 0.19 + 0.245 * k, 0.45)
    for s in (-1, 1):
        g.beam((-2.66, 0.02, s * 0.36), (-1.74, 0.80, s * 0.36), 0.045, 0.16, WOOD, t)
    g.hit(-1.72, 0, -0.85, 1.72, 0.975, 0.85)
    for n, (x, z, lie) in enumerate(((-0.9, -0.3, 0), (-0.45, -0.38, 0), (0.55, -0.2, 0), (0.95, 0.25, 1))):
        c = Kit()
        milk_can(c, n)
        g.add(c, x, 1.15 if lie else 0.97, z, 1.1 * n, roll=1.57 * lie)
    g.hit(-1.1, 0.97, -0.6, 0.75, 1.6, 0.0)


def star(g, x, y, z, r, mat, tint, d=0.05):
    """A star of five points that looks to +z, with a raised middle."""
    P = [(x + (r if k % 2 == 0 else 0.40 * r) * math.sin(math.pi * k / 5), y + (r if k % 2 == 0 else 0.40 * r) * math.cos(math.pi * k / 5), z) for k in range(10)]
    for a, b in zip(P, P[1:] + P[:1]):
        g.quad([b, a, (x, y, z + d)], mat, vary(tint, a[0], b[0], by=0.2))
        g.quad([a, b, (b[0], b[1], z - 0.05), (a[0], a[1], z - 0.05)], mat, tint)


def wreath(g, key, r=0.42):
    """A wreath of fir with a ribbon, leaning back."""
    n = 12
    c = lambda q, k: (k * math.cos(2 * math.pi * q / n), r + k * math.sin(2 * math.pi * q / n))
    for q in range(n):
        a = [c(q, r - 0.10), c(q + 1, r - 0.10), c(q + 1, r + 0.04), c(q, r + 0.04)]
        m = (c(q, r - 0.03), c(q + 1, r - 0.03))
        t = vary(paint('#2d4029', HAY), key, q, by=0.3)
        g.quad([(*a[0], 0), (*a[1], 0), (*m[1], 0.09), (*m[0], 0.09)][::-1], HAY, t)
        g.quad([(*m[0], 0.09), (*m[1], 0.09), (*a[2], 0), (*a[3], 0)][::-1], HAY, vary(t, 1))
        g.quad([(*a[3], -0.005), (*a[2], -0.005), (*a[1], -0.005), (*a[0], -0.005)][::-1], HAY, t)
        if q % 2:
            x, y = c(q + 0.5, r - 0.03)
            g.tube(x, 0.10, y - 0.03, y + 0.03, 0.035, 0.03, METAL, paint(('#8f1f22', '#c9b9a4')[q % 4 // 2]), n=5)
    for s in (-1, 1):
        g.sheet([(s * 0.05 - 0.04, 0.02, 0.10), (s * 0.05 + 0.04, 0.02, 0.10), (s * 0.02 + 0.04, 0.34, 0.11), (s * 0.02 - 0.04, 0.34, 0.11)], METAL, paint('#8a2024'))


def memorial(g):
    """A memorial of the fallen of 1944, 7 x 6 m: slabs, a stele of granite with a star, two stones with names, a chain round it."""
    slab, gran = paint('#9c998f', CONCRETE), paint('#6a6664', CONCRETE)
    for i in range(6):                                              # the slabs of the yard, one is broken
        for j in range(5):
            x, z, k = -3.0 + 1.2 * i, -2.1 + 1.2 * j, h01(i, j, 'sl')
            g.box(x - 0.585, -0.35, z - 0.585, x + 0.585, 0.055 + 0.02 * k, z + 0.585, CONCRETE, vary(slab, i, j), skip='y')
    g.hit(-3.6, -0.3, -2.7, 3.6, 0.065, 3.3)
    g.box(-1.5, 0.05, -2.3, 1.5, 0.19, -0.5, CONCRETE, vary(gran, 1), skip='y')
    g.box(-1.1, 0.18, -2.0, 1.1, 0.33, -0.8, CONCRETE, vary(gran, 2), skip='y')
    r = lambda y, a, b: [(-a, y, -1.4 + b), (a, y, -1.4 + b), (a, y, -1.4 - b), (-a, y, -1.4 - b)]
    P = [r(0.32, 0.62, 0.34), r(3.2, 0.50, 0.25), r(3.55, 0.28, 0.22)]
    g.loft(P, CONCRETE, lambda i, q: vary(gran, i, q, 's', by=0.08))
    g.quad(P[-1], CONCRETE, gran)
    star(g, 0, 2.72, -1.118, 0.30, METAL, paint('#8b2a22'))
    for text, y, h in (('1941 - 1945', 1.95, 0.12), ('KRITUSAJIEM', 1.66, 0.10)):
        b = Shape()
        things._name_plate(b, text, y, h)
        g.add(b, 0, 0, -1.145 + 0.018 * (1.95 - y))
    for s in (-1, 1):
        k = Kit()
        k.box(-0.75, 0.05, -0.16, 0.75, 0.95, 0.16, CONCRETE, vary(gran, s, 'n'), skip='y')
        for row in range(6):
            for col in (-1, 1):
                w = 0.20 + 0.10 * h01(s, row, col)
                k.quad([(col * 0.36 - w, 0.80 - 0.11 * row, 0.165), (col * 0.36 + w, 0.80 - 0.11 * row, 0.165), (col * 0.36 + w, 0.835 - 0.11 * row, 0.165), (col * 0.36 - w, 0.835 - 0.11 * row, 0.165)], METAL, paint('#a69a6c'))
        k.hit(-0.75, 0, -0.16, 0.75, 0.95, 0.16)
        g.add(k, s * 2.35, 0, -1.3, -0.35 * s)
    g.hit(-1.5, 0, -2.3, 1.5, 0.19, -0.5)
    g.hit(-1.1, 0, -2.0, 1.1, 0.33, -0.8)
    g.hit(-0.6, 0.3, -1.72, 0.6, 3.5, -1.08)
    for k, (x, z, y, t) in enumerate(((-0.62, -0.74, 0.185, 0.0), (0.66, -0.72, 0.185, 0.2), (0.05, -0.32, 0.07, -0.1), (1.3, 0.0, 0.07, 0.4))):
        w = Kit()
        wreath(w, k, 0.40 - 0.04 * k)
        g.add(w, x, y, z, t, pitch=-0.35)
    for x, z in ((-0.35, 0.1), (-0.2, 0.22), (0.35, 0.05), (0.5, 0.3), (-0.6, 0.3)):                 # candles in glasses
        g.tube(x, z, 0.06, 0.20, 0.032, 0.034, METAL, paint(('#a3312a', '#c6c1ad', '#4d6b4a')[int(3 * h01(x, z))]), n=6)
    posts = [(-3.75, 3.4), (-3.75, 0.3), (-3.75, -2.85), (-1.25, -2.85), (1.25, -2.85), (3.75, -2.85), (3.75, 0.3), (3.75, 3.4), (1.5, 3.4), (-1.5, 3.4)]
    for k, (x, z) in enumerate(posts):
        g.box(x - 0.09, -0.35, z - 0.09, x + 0.09, 0.62, z + 0.09, CONCRETE, vary(gran, k), skip='y')
        g.hit(x - 0.1, 0, z - 0.1, x + 0.1, 0.62, z + 0.1)
        if k == 8:
            continue                                               # the way in
        a, b = (x, z), posts[(k + 1) % len(posts)]
        p = [(a[0] + (b[0] - a[0]) * t, 0.52 - 0.72 * t * (1 - t), a[1] + (b[1] - a[1]) * t) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
        for u, v in zip(p, p[1:]):
            g.rod(u, v, 0.016, METAL, paint('#2e3031'), 4, cap=False)


def pipes(g, pts, h, key, loop=None):
    """Two lines of a heating main over the ground along `pts` [(x, z)]: wool under sheet, bands, supports of concrete; the sheet is torn
    at some places. `loop`: the number of a leg that goes up as a gate (a way under it)."""
    R, gap, top = 0.16, 0.48, 0.62
    zinc, wool = '#8b9091', '#9a8d6d'
    def line(P, side):
        for a, b in zip(P, P[1:]):
            L = float(np.linalg.norm(np.subtract(b, a)))
            n = max(1, round(L / 1.0))
            for k in range(n):
                t = h01(key, side, round(a[0], 1), round(a[2], 1), k)
                p, q = (tuple(a[i] + (b[i] - a[i]) * f for i in range(3)) for f in (k / n, (k + 1) / n))
                bare = t < 0.10
                g.rod(p, q, R * (0.72 if t < 0.05 else 0.93 if bare else 1.0), RUST if t < 0.05 else CANVAS if bare else METAL, (1.2, 1.1, 1.0) if t < 0.05 else paint(wool, CANVAS) if bare else vary(paint(zinc), key, side, k, by=0.10), 8, cap=bare or k in (0, n - 1))
                if not bare and k:
                    e = tuple(p[i] + (q[i] - p[i]) * 0.04 for i in range(3))
                    g.rod(p, e, R + 0.012, METAL, paint('#5f6466'), 8)
    for side in (-1, 1):
        P = []
        for m, (x, z) in enumerate(pts):
            d = [np.subtract(pts[m + 1], pts[m]) if m + 1 < len(pts) else None, np.subtract(pts[m], pts[m - 1]) if m else None]
            d = [q / np.linalg.norm(q) for q in d if q is not None]
            nrm = sum(np.array([-q[1], q[0]]) for q in d)
            nrm = nrm / (nrm @ np.array([-d[0][1], d[0][0]]))
            o = np.array([x, z]) + nrm * side * gap / 2
            P.append((float(o[0]), h(x, z) + top + R, float(o[1])))
        out = [P[0]]
        for m, (a, b) in enumerate(zip(P, P[1:])):
            if loop == m:
                A, B = np.array(a), np.array(b)
                for t, up in ((0.30, 0), (0.30, 1), (0.70, 1), (0.70, 0)):
                    c = A + (B - A) * t
                    out.append((c[0], c[1] + 2.45 * up, c[2]))
            out.append(b)
        line(out, side)
    for m, (a, b) in enumerate(zip(pts, pts[1:])):
        L = math.dist(a, b)
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        yaw = math.atan2(-u[1], u[0])
        n = max(1, round(L / 3.0))
        for k in range(n):
            t = (k + 0.5) / n * L
            x, z = a[0] + u[0] * t, a[1] + u[1] * t
            s = Kit()
            if loop == m and 0.28 < t / L < 0.72:
                continue
            s.box(-0.11, -0.4, -0.20, 0.11, top - 0.09, 0.20, CONCRETE, vary(paint('#8f8c84', CONCRETE), m, k), skip='y')
            s.box(-0.14, top - 0.10, -0.46, 0.14, top + 0.01, 0.46, CONCRETE, vary(paint('#8f8c84', CONCRETE), m, k, 1))
            g.add(s, x, h(x, z), z, yaw)
        m2 = max(1, round(L / 3.0))
        for k in range(m2):
            t = (k + 0.5) / m2 * L
            x, z = a[0] + u[0] * t, a[1] + u[1] * t
            s = Kit()
            if loop == m and 0.30 < t / L < 0.70:
                continue
            s.hit(-L / m2 / 2, -0.2, -0.42, L / m2 / 2, top + 2 * R, 0.42)
            g.add(s, x, h(x, z), z, yaw)
        if loop == m:
            for t in (0.30, 0.70):
                x, z = a[0] + u[0] * L * t, a[1] + u[1] * L * t
                for s in (-1, 1):
                    px, pz = x - u[1] * s * 0.55, z + u[0] * s * 0.55
                    g.box(px - 0.04, h(px, pz) - 0.4, pz - 0.04, px + 0.04, h(x, z) + top + 2.45, pz + 0.04, METAL, paint('#5a4a40'), skip='y')
                    w = Kit()
                    w.hit(px - 0.1, h(px, pz), pz - 0.1, px + 0.1, h(x, z) + 3, pz + 0.1)
                    g.add(w)
                g.beam((x + u[1] * 0.62, h(x, z) + top + 2.37, z - u[0] * 0.62), (x - u[1] * 0.62, h(x, z) + top + 2.37, z + u[0] * 0.62), 0.07, 0.08, METAL, paint('#5a4a40'))


def scaffold(g, levels=2, L=2.5, W=1.5, H=2.0):
    """A lookout of scaffolding: frames, planks, a ladder inside, sheets of iron round the top."""
    t = paint('#8a7a54')
    legs = [(x, z) for x in (-L / 2, L / 2) for z in (-W / 2, W / 2)]
    for x, z in legs:
        g.rod((x, -0.1, z), (x, levels * H + 1.15, z), 0.024, METAL, t, 6)
        g.box(x - 0.09, -0.06, z - 0.09, x + 0.09, 0.03, z + 0.09, WOOD, (0.7, 0.66, 0.6), skip='y')
        g.hit(x - 0.05, 0, z - 0.05, x + 0.05, levels * H, z + 0.05)
    for k in range(levels):
        y = k * H
        for z in (-W / 2, W / 2):
            for yy in (y + 0.25, y + H - 0.12):
                g.rod((-L / 2, yy, z), (L / 2, yy, z), 0.019, METAL, vary(t, k, z), 5, cap=False)
            s = 1 if k % 2 else -1
            g.rod((-L / 2 * s, y + 0.3, z * 1.02), (L / 2 * s, y + H - 0.2, z * 1.02), 0.016, METAL, vary(t, k, z, 1), 5)
        for x in (-L / 2, L / 2):
            for yy in (y + 0.55, y + 1.1, y + H - 0.10):
                g.rod((x, yy, -W / 2), (x, yy, W / 2), 0.019, METAL, vary(t, k, x), 5, cap=False)
    top = levels * H
    for k in range(5):
        z = -W / 2 + 0.16 + 0.295 * k
        x1 = L / 2 - (0.75 if k > 2 else -0.1)                   # the hole of the ladder
        g.box(-L / 2 - 0.1, top - 0.05, z - 0.14, x1, top, z + 0.14, WOOD, vary((0.95, 0.9, 0.8), k))
        g.hit(-L / 2 - 0.1, top - 0.08, z - 0.15, x1, top, z + 0.15)
    for z, c in ((-W / 2 - 0.035, '#70584a'), (W / 2 + 0.035, '#5d6a62')):
        g.box(-L / 2 - 0.05, top + 0.02, z - 0.012, L / 2 + 0.05, top + 0.95, z + 0.012, SHEET, paint(c, SHEET))
        g.hit(-L / 2, top, z - 0.03, L / 2, top + 0.95, z + 0.03)
    g.box(-L / 2 - 0.045, top + 0.03, -W / 2 + 0.02, -L / 2 - 0.022, top + 0.98, W / 2 - 0.02, SHEET, paint('#7c7265', SHEET))
    g.hit(-L / 2 - 0.05, top, -W / 2, -L / 2, top + 0.95, W / 2)
    for s in (-0.22, 0.22):                                     # the ladder at the right end
        g.beam((L / 2 - 0.62 + 0.45, 0.0, 0.42 + s), (L / 2 - 0.42, top + 0.85, 0.42 + s), 0.05, 0.07, WOOD, (0.9, 0.84, 0.72))
    for k in range(int((top + 0.7) / 0.29)):
        f = (0.2 + 0.29 * k) / (top + 0.85)
        x = L / 2 - 0.17 - 0.25 * f
        g.rod((x, 0.2 + 0.29 * k, 0.20), (x, 0.2 + 0.29 * k, 0.64), 0.016, WOOD, (0.85, 0.8, 0.7), 5, cap=False)


def lamp_mast(g, H=4.2):
    """A searchlight on a tripod with its battery."""
    for k in range(3):
        a = 2.094 * k + 0.5
        g.rod((0.9 * math.cos(a), -0.05, 0.9 * math.sin(a)), (0, 1.9, 0), 0.02, METAL, paint('#5b5f52'), 5)
    g.rod((0, 0.9, 0), (0, H, 0), 0.03, METAL, paint('#5b5f52'), 6)
    b = Kit()
    for s in (-0.32, 0.32):
        b.box(s - 0.24, -0.18, -0.10, s + 0.24, 0.18, 0.06, METAL, paint('#3c3f36'))
        b.quad([(s - 0.21, -0.15, 0.067), (s + 0.21, -0.15, 0.067), (s + 0.21, 0.15, 0.067), (s - 0.21, 0.15, 0.067)], METAL, paint('#b9bcae'))
    b.box(-0.6, -0.025, -0.14, 0.6, 0.025, -0.09, METAL, paint('#5b5f52'))
    g.add(b, 0, H, 0.05, pitch=0.35)
    g.box(0.35, 0.0, -0.25, 0.75, 0.24, 0.05, METAL, paint('#2b2d2c'), skip='y')
    g.hit(-0.08, 0, -0.08, 0.08, 3, 0.08)


# ---- the helicopter

def _ring(x, y, w, hh, n=14, p=2.5):
    """A section of the fuselage at x: a soft rectangle with the middle height y, half width w, half height hh."""
    out = []
    for q in range(n):
        a = 2 * math.pi * (q + 0.5) / n
        c, s = math.cos(a), math.sin(a)
        r = (abs(c) ** p + abs(s) ** p) ** (-1 / p)
        out.append((x, y + hh * r * s, -w * r * c))
    return out


def heli_cabin(g):
    """The front of a Mi-8 to its break behind the cabin: 10 m; x = 0 at the nose, the floor at y = 0.55. People can go in from behind and
    through the door on the left side (-z)."""
    cam, belly, glass, dark = '#565c46', '#6f7a80', '#1d2426', '#22211f'
    S = [(0.0, 1.05, 0.30, 0.34), (0.35, 1.12, 0.78, 0.72), (0.95, 1.28, 1.08, 1.00), (1.7, 1.45, 1.20, 1.18), (2.5, 1.50, 1.25, 1.25), (3.4, 1.50, 1.25, 1.25), (4.3, 1.50, 1.25, 1.25),
         (5.2, 1.50, 1.25, 1.25), (6.1, 1.50, 1.25, 1.25), (7.0, 1.50, 1.25, 1.25), (7.9, 1.55, 1.22, 1.20), (8.8, 1.66, 1.12, 1.08)]
    R = [_ring(*s) for s in S]
    R[-1] = [(x + 0.5 * (h01('br', q) - 0.5) * (1 + (q % 2)), y, z) for q, (x, y, z) in enumerate(R[-1])]        # a torn edge
    n = 14
    side = lambda q: R[3][q][2]
    hole = lambda i, q: i in (3,) and q in (0, 6, 7, 13) and side(q) < 0                                             # the sliding door on the left
    def tint(i, q):
        y = (R[i][q][1] + R[i + 1][(q + 1) % n][1]) / 2
        if i < 3 and 1.15 < y < 2.35 and (q + i) % 7:
            return vary(paint(glass), i, q)
        c = paint(belly if y < 0.75 else cam if h01('cam', i // 2, q // 3) < 0.55 else '#7a7357')
        return vary(tuple(v * (0.45 if i > 7 and y > 1.5 else 1.0) for v in c), i, q, by=0.10)            # soot round the engines and the break
    g.loft(R, METAL, tint, hole)
    g.quad(R[0][::-1], METAL, paint(glass))
    inner = [[(x, 1.5 + (y - 1.5) * 0.95, z * 0.95) for x, y, z in r] for r in R[:]]
    inner[0] = [(x + 0.05, y, z) for x, y, z in inner[0]]
    g.quad(inner[0], METAL, paint('#3a4040'))
    g.loft(inner, METAL, lambda i, q: vary(paint('#8a948a'), 'in', i, q), lambda i, q: hole(i, q), flip=True)
    for a, b, c, d in zip(R[-1], R[-1][1:] + R[-1][:1], inner[-1], inner[-1][1:] + inner[-1][:1]):
        g.quad([a, b, d, c], METAL, paint(dark))
    mid = np.mean([R[i][q] for i in (3, 4) for q in (13, 1)], 0)                                                     # the frame of the door
    for i, q, k, m in ((3, 13, 3, 0), (3, 0, 3, 1), (4, 13, 4, 0), (4, 0, 4, 1), (3, 13, 4, 13), (3, 1, 4, 1)):
        f = [R[i][q], R[k][m], inner[k][m], inner[i][q]]
        g.quad(f if np.cross(np.subtract(f[1], f[0]), np.subtract(f[2], f[0])) @ (mid - f[0]) > 0 else f[::-1], METAL, paint(dark))
    g.quad([(1.1, 0.55, 0.83), (8.4, 0.55, 0.80), (8.4, 0.55, -0.80), (1.1, 0.55, -0.83)], METAL, paint('#5f645c'))
    g.box(1.35, 0.50, -1.02, 1.42, 2.35, -0.38, METAL, paint('#6c746c'))                                            # the wall of the cockpit
    g.box(1.35, 0.50, 0.38, 1.42, 2.35, 1.02, METAL, paint('#6c746c'))
    for s in (-1, 1):                                                                                                # seats of the crew, benches
        g.box(0.95, 0.54, s * 0.5 - 0.22, 1.30, 0.90, s * 0.5 + 0.22, METAL, paint('#34382f'), skip='y')
        g.box(1.22, 0.89, s * 0.5 - 0.22, 1.32, 1.55, s * 0.5 + 0.22, METAL, paint('#34382f'), skip='y')
        x0 = 3.6 if s < 0 else 1.9
        g.box(x0, 0.92, s * 0.90 - 0.18, 7.6, 0.96, s * 0.90 + 0.18, CANVAS, paint('#5a5c48', CANVAS))
        for x in np.arange(x0 + 0.2, 7.6, 1.2):
            g.rod((x, 0.54, s * 0.76), (x, 0.93, s * 0.76), 0.015, METAL, paint('#7d8183'), 4, cap=False)
    for s in (-1, 1):                                                                                                # round windows, tanks, wheels
        for k in range(5):
            x, zz = 3.1 + 1.02 * k + (0.55 if s < 0 else 0), s * 1.256
            c = [(x + 0.21 * math.cos(math.pi * q / 5), 1.62 + 0.21 * math.sin(math.pi * q / 5)) for q in range(10)]
            g.quad([(p, y, zz) for p, y in (c if s > 0 else c[::-1])], METAL, paint(glass if k != 2 else '#0c0d0d'))
        g.rod((3.0, 0.62, s * 1.52), (6.1, 0.62, s * 1.52), 0.36, METAL, vary(paint('#5d634e'), s), 12)
        for x in (3.6, 5.4):
            g.beam((x, 0.90, s * 1.15), (x, 0.78, s * 1.5), 0.06, 0.05, METAL, paint('#3a3d33'))
        g.wheel(6.75, 0.34, s * 1.95 - 0.13, s * 1.95 + 0.13, 0.43, METAL, paint('#191919'), 14)
        g.wheel(6.75, 0.34, s * 1.95 - 0.145, s * 1.95 + 0.145, 0.20, METAL, paint('#7c8078'), 8)
        g.beam((6.6, 0.95, s * 1.1), (6.75, 0.36, s * 1.84), 0.08, 0.08, METAL, paint('#5d634e'))
        g.hit(2.9, 0.2, s * 1.52 - 0.36, 6.2, 1.0, s * 1.52 + 0.36)
    # the engines, the gear box, the hub with what is left of the blades
    E = [_ring(x, y, w, h, 10) for x, y, w, h in ((1.9, 2.95, 0.55, 0.20), (2.3, 3.02, 0.72, 0.36), (3.6, 3.05, 0.78, 0.42), (5.0, 3.02, 0.76, 0.44), (6.3, 2.95, 0.66, 0.36), (7.6, 2.75, 0.45, 0.22))]
    g.loft(E, METAL, lambda i, q: vary(tuple(v * (0.35 if i > 1 else 0.8) for v in paint(cam)), 'e', i, q))
    g.quad(E[0][::-1], METAL, paint(dark))
    g.quad(E[-1], METAL, paint(dark))
    for s in (-1, 1):
        g.rod((1.72, 3.03, s * 0.34), (2.36, 3.03, s * 0.34), 0.27, METAL, paint('#2a2c2b'), 12)
        g.rod((1.60, 3.03, s * 0.34), (1.75, 3.03, s * 0.34), 0.12, METAL, paint('#8b8f90'), 8)
        g.rod((4.5, 3.05, s * 0.60), (4.7, 3.10, s * 1.02), 0.20, RUST, (1, 1, 1), 10)
    g.tube(4.25, 0, 3.35, 4.0, 0.30, 0.16, METAL, paint('#4b4e49'), n=10)
    g.rod((4.25, 3.94, 0), (4.25, 4.16, 0), 0.38, METAL, paint('#3b3d3a'), 10)
    for k, (a, L, drop) in enumerate(((0.5, 6.3, 2.3), (1.76, 1.3, 0.1), (3.0, 4.4, 1.0), (4.27, 2.0, 0.2), (5.5, 1.2, 0.0))):
        p = [np.array([4.25 + d * math.cos(a), 4.05 - drop * (d / L) ** 2, d * math.sin(a)]) for d in (0.3, L * 0.45, L * 0.75, L)]
        for m, (u, v) in enumerate(zip(p, p[1:])):
            g.beam(u, v, 0.12 if m == 0 and L < 1.5 else 0.46, 0.05, METAL, vary(paint('#494c48'), k, m), caps=m == 2)
    # the walls for the player: a box for each side piece
    for x0, x1 in ((0.2, 1.4), (1.4, 2.4), (3.5, 4.8), (4.8, 6.1), (6.1, 7.4), (7.4, 8.7)):
        for s in (-1, 1):
            g.hit(x0, 0.2, s * 1.2 - 0.06, x1, 2.7, s * 1.2 + 0.06)
    g.hit(2.4, 0.2, 1.14, 3.5, 2.7, 1.26)
    g.hit(1.36, 0.5, -1.1, 1.42, 2.5, -0.38)
    g.hit(1.36, 0.5, 0.38, 1.42, 2.5, 1.1)
    g.hit(0.1, 0.2, -1.0, 0.5, 2.4, 1.0)
    g.hit(0.3, -0.1, -1.15, 8.6, 0.55, 1.15)
    g.hit(0.9, 2.62, -1.15, 8.6, 3.4, 1.15)


def heli_tail(g):
    """The tail boom, 7.5 m, with the fin and the tail rotor: x = 0 at the break."""
    S = [(0.0, 0.62, 0.60, 0.62), (1.2, 0.66, 0.50, 0.52), (3.2, 0.74, 0.40, 0.42), (5.2, 0.82, 0.30, 0.34), (6.0, 1.00, 0.26, 0.42)]
    R = [_ring(*s, n=10, p=2.2) for s in S]
    R[0] = [(x - 0.5 * h01('t', q), y, z) for q, (x, y, z) in enumerate(R[0])]
    g.loft(R, METAL, lambda i, q: vary(tuple(v * (0.5 if i == 0 else 1) for v in paint('#565c46' if h01('ct', i, q // 3) < 0.6 else '#7a7357')), i, q, by=0.1))
    g.loft([[(x, 0.66 + (y - 0.66) * 0.93, z * 0.93) for x, y, z in r] for r in R[:3]], METAL, paint('#2b2c29'), flip=True)
    g.quad([(x - 0.02, 0.66 + (y - 0.66) * 0.93, z * 0.93) for x, y, z in R[2]][::-1], METAL, paint('#191a18'))
    g.quad(R[-1][::-1], METAL, paint('#565c46'))
    F = [[(5.5, 1.2, -0.12), (6.6, 1.2, -0.10), (6.6, 1.2, 0.10), (5.5, 1.2, 0.12)], [(6.6, 2.9, -0.07), (7.35, 2.9, -0.05), (7.35, 2.9, 0.05), (6.6, 2.9, 0.07)]]
    g.loft(F, METAL, vary(paint('#565c46'), 'fin'), flip=True)
    g.quad(F[1][::-1], METAL, paint('#565c46'))
    for s in (-1, 1):
        f = [(4.3, 0.95, s * 0.3), (5.0, 0.95, s * 0.28), (4.95, 1.0, s * 1.35), (4.45, 1.0, s * 1.35)]
        g.sheet(f if s > 0 else f[::-1], METAL, paint('#5c6250'), t=0.03)
    for k in range(3):
        a = 2.094 * k + 0.4
        g.beam((7.05, 2.75, 0.22), (7.05 + 1.85 * math.cos(a), 2.75 + 1.85 * math.sin(a), 0.24 + 0.1 * (k == 1)), 0.26, 0.03, METAL, paint('#4a4d49'), up=(0, 0, 1))
    g.rod((7.05, 2.75, 0.0), (7.05, 2.75, 0.30), 0.14, METAL, paint('#3a3c38'), 8)
    g.hit(-0.3, 0.1, -0.5, 2.4, 1.2, 0.5)
    g.hit(2.4, 0.35, -0.38, 6.2, 1.25, 0.38)
    g.hit(5.7, 1.2, -0.12, 7.3, 2.9, 0.12)


# ---- playground and yard

def slide(g):
    """A slide of sheet on a steel frame, 1.9 m high, with its stairs and a small roof."""
    b, r = paint('#3f6a86'), paint('#a63d30')
    for x in (-0.38, 0.38):
        for z in (-0.38, 0.38):
            g.rod((x, -0.3, z), (x, 2.9, z), 0.025, METAL, b, 6)
            g.hit(x - 0.04, 0, z - 0.04, x + 0.04, 1.9, z + 0.04)
    g.box(-0.42, 1.84, -0.42, 0.42, 1.90, 0.42, WOOD, (0.9, 0.8, 0.65))
    for s in (-1, 1):
        f = [(s * 0.55, 2.78, -0.52), (s * 0.55, 2.78, 0.52), (0, 3.15, 0.52), (0, 3.15, -0.52)]
        g.sheet(f[::-1] if s > 0 else f, METAL, r, t=0.01)
        g.rod((s * 0.38, 2.65, -0.38), (s * 0.38, 2.65, 0.38), 0.018, METAL, b, 5, cap=False)
        g.rod((s * 0.30, 1.0, -1.02), (s * 0.30, 2.6, -0.38), 0.016, METAL, r, 5)
        g.beam((s * 0.27, -0.1, -1.55), (s * 0.27, 1.84, -0.42), 0.04, 0.09, METAL, b)
    for k in range(7):
        t = (k + 0.7) / 7.4
        g.box(-0.25, 1.94 * t - 0.12, -1.55 + 1.13 * t - 0.09, 0.25, 1.94 * t - 0.09, -1.55 + 1.13 * t + 0.09, METAL, paint('#7d8183'))
        g.hit(-0.3, 0, -1.55 + 1.13 * t - 0.09, 0.3, 1.94 * t - 0.09, -0.42)
    P = [(0.36, 1.90), (0.75, 1.72), (2.45, 0.52), (2.9, 0.34), (3.35, 0.31)]
    for (z0, y0), (z1, y1) in zip(P, P[1:]):
        g.sheet([(-0.24, y0, z0), (-0.24, y1, z1), (0.24, y1, z1), (0.24, y0, z0)], METAL, paint('#a9adad'), t=0.012)
        for s in (-1, 1):
            f = [(s * 0.25, y0 - 0.02, z0), (s * 0.25, y1 - 0.02, z1), (s * 0.25, y1 + 0.15, z1), (s * 0.25, y0 + 0.15, z0)]
            g.sheet(f[::-1] if s > 0 else f, METAL, b, t=0.02)
        g.hits.append(np.array([(-0.27, y0 - 0.1, z0), (0.27, y0 - 0.1, z0), (0.27, y1 - 0.1, z1), (-0.27, y1 - 0.1, z1), (-0.27, y0, z0), (0.27, y0, z0), (0.27, y1, z1), (-0.27, y1, z1)], float))
    g.rod((0, -0.2, 2.9), (0, 0.33, 2.9), 0.025, METAL, b, 6)


def mushroom(g):
    """A sandpit under a mushroom of sheet: the red cap with white dots that stood in each yard."""
    for k in range(4):
        b = Kit()
        b.box(-1.28, -0.15, -0.07, 1.28, 0.24, 0.07, WOOD, vary((0.9, 0.75, 0.6), k), skip='y')
        b.box(-1.22, 0.23, -0.13, 1.22, 0.265, 0.13, WOOD, paint(('#4a6b8a', '#9a7a3a')[k % 2], WOOD))
        b.hit(-1.28, 0, -0.1, 1.28, 0.26, 0.1)
        a = math.pi / 2 * k
        g.add(b, 1.21 * math.sin(a), 0, 1.21 * math.cos(a), a)
    g.quad([(-1.14, 0.09, 1.14), (1.14, 0.10, 1.14), (1.14, 0.12, -1.14), (-1.14, 0.08, -1.14)], DIRT, paint('#a88f66', DIRT))
    fp._mound(g, 0.5, 0.45, 0.22, DIRT, paint('#a88f66', DIRT), 9, y=0.10, x=0.3, z=-0.3, seed='sand')
    g.tube(0, 0, -0.3, 2.1, 0.09, 0.075, METAL, paint('#cfcbbd'), n=8)
    g.hit(-0.1, 0, -0.1, 0.1, 2, 0.1)
    n, top, rim = 12, (0, 2.62, 0), []
    ring = lambda r, y: [(r * math.cos(2 * math.pi * q / n), y, -r * math.sin(2 * math.pi * q / n)) for q in range(n)]
    A, B = ring(1.25, 1.95), ring(0.75, 2.42)
    for q in range(n):
        m = (q + 1) % n
        g.quad([A[q], A[m], B[m], B[q]], METAL, vary(paint('#9c3329'), q, by=0.07))
        g.quad([B[q], B[m], top], METAL, vary(paint('#9c3329'), q, 1, by=0.07))
        g.quad([A[m], A[q], (0, 2.0, 0)], METAL, paint('#b9b3a2'))
        if q % 2 == 0:                                       # the dots: on the face, 8 mm over it
            c = (np.array(A[q]) + A[m] + B[m] + B[q]) / 4
            u = np.array(A[m], float) - A[q]
            u /= np.linalg.norm(u)
            w = np.cross(u, np.array(B[q], float) - A[q])
            w /= np.linalg.norm(w)
            v = np.cross(w, u)
            g.quad([c + w * 0.008 + 0.13 * (u * math.cos(1.047 * k) + v * math.sin(1.047 * k)) for k in range(6)], METAL, paint('#d8d4c6'))


def tyre_row(g, n=7):
    """Tyres half in the ground, painted in the colours that somebody had."""
    for k in range(n):
        c, r, w = paint(('#a63d30', '#c9b04a', '#3f6a86', '#4d7a4a', '#d6d4cc')[k % 5]), 0.42 + 0.06 * (k % 2), 0.11
        N = 9
        P = lambda q, e, z: ((r - e) * math.cos(math.pi * q / N), (r - e) * math.sin(math.pi * q / N), z)
        b = Kit()
        for q in range(-1, N + 1):
            b.quad([P(q, 0, w), P(q + 1, 0, w), P(q + 1, 0, -w), P(q, 0, -w)][::-1], METAL, c)
            b.quad([P(q, 0.16, w), P(q + 1, 0.16, w), P(q + 1, 0, w), P(q, 0, w)][::-1], METAL, vary(c, k, 1))
            b.quad([P(q, 0, -w), P(q + 1, 0, -w), P(q + 1, 0.16, -w), P(q, 0.16, -w)][::-1], METAL, vary(c, k, 2))
            b.quad([P(q, 0.16, -w), P(q + 1, 0.16, -w), P(q + 1, 0.16, w), P(q, 0.16, w)][::-1], METAL, paint('#1c1c1c'))
        b.hit(-r, 0, -w, r, r * 0.9, w)
        g.add(b, 0.95 * (k - (n - 1) / 2), 0, 0.06 * (k % 3), 0.06 * (h01(k) - 0.5))


def bars(g):
    """A Swedish wall, a high bar and parallel bars of pipe."""
    t = [paint(c) for c in ('#3f6a86', '#a63d30', '#8f8a54')]
    for x in (-2.6, -1.7):
        g.rod((x, -0.3, 0), (x, 2.5, 0), 0.03, METAL, t[0], 6)
    for k in range(8):
        g.rod((-2.6, 0.3 + 0.30 * k, 0), (-1.7, 0.3 + 0.30 * k, 0), 0.017, METAL, t[1], 5, cap=False)
    g.hit(-2.63, 0, -0.03, -1.67, 2.5, 0.03)
    for x in (-0.9, 0.5):
        g.rod((x, -0.3, 0), (x, 2.2, 0), 0.03, METAL, t[1], 6)
        g.hit(x - 0.05, 0, -0.05, x + 0.05, 2.2, 0.05)
    g.rod((-0.9, 2.15, 0), (0.5, 2.15, 0), 0.016, METAL, paint('#8f9294'), 6, cap=False)
    for z in (-0.28, 0.28):
        for x in (1.3, 2.9):
            g.rod((x, -0.3, z), (x, 1.35, z), 0.028, METAL, t[2], 6)
            g.hit(x - 0.05, 0, z - 0.05, x + 0.05, 1.35, z + 0.05)
        g.rod((1.1, 1.36, z), (3.1, 1.36, z), 0.022, METAL, t[2], 6)


def carpet_rack(g):
    """The rack where the carpets were beaten, a carpet still on it, and the washing of somebody who did not come back."""
    t = paint('#5d6a62')
    for z in (-0.5, 0.5):
        for x in (-1.3, 1.3):
            g.rod((x, -0.3, z), (x, 1.75 if z < 0 else 1.45, z), 0.03, METAL, t, 6)
            g.hit(x - 0.05, 0, z - 0.05, x + 0.05, 1.45, z + 0.05)
        g.rod((-1.35, 1.75 if z < 0 else 1.45, z), (1.35, 1.75 if z < 0 else 1.45, z), 0.026, METAL, t, 6)
    for x in (-1.3, 1.3):
        g.rod((x, 1.0, -0.5), (x, 1.0, 0.5), 0.02, METAL, t, 5, cap=False)
    c = paint('#6e2a26', CANVAS)
    for s, y0 in ((-1, 0.55), (1, 0.75)):
        z = -0.5 + s * 0.045
        for w, col in ((0.85, c), (0.70, paint('#a58d5e', CANVAS)), (0.60, paint('#4b2320', CANVAS))):
            z += s * 0.005
            e = (0.85 - w) * 0.9
            f = [(-0.1 - w, y0 + e, z), (-0.1 + w, y0 + e, z), (-0.1 + w, 1.775 - e, z), (-0.1 - w, 1.775 - e, z)]
            g.quad(f if s > 0 else f[::-1], CANVAS, col)
    g.quad([(-0.95, 1.782, -0.455), (0.75, 1.782, -0.455), (0.75, 1.782, -0.545), (-0.95, 1.782, -0.545)], CANVAS, c)


# ---- water, rubbish, huts

def footbridge(g, L=7.0, h=0.55, water=None):
    """A bridge of planks for the washing: piles, two beams, planks, a rail on one side, a low step at the far end."""
    t = (0.72, 0.70, 0.66)
    for k in range(4):
        z = -L / 2 + 0.3 + (L - 0.6) * k / 3
        for s in (-1, 1):
            g.tube(s * 0.55, z, -2.2, h - 0.02 if s > 0 or k % 2 else h + 0.95, 0.075, 0.07, WOOD, vary(t, k, s), n=7)
        g.beam((-0.72, h - 0.14, z + 0.09), (0.72, h - 0.14, z + 0.09), 0.05, 0.14, WOOD, t)
    for s in (-0.42, 0.42):
        g.beam((s, h - 0.03, -L / 2), (s, h - 0.03, L / 2), 0.10, 0.10, WOOD, t)
    n = int(L / 0.20)
    for k in range(n):
        if k not in (9, 22):
            z = -L / 2 + 0.1 + k * L / n
            g.box(-0.62 - 0.05 * h01(k), h + 0.02, z - 0.085, 0.62 + 0.05 * h01(k, 1), h + 0.055, z + 0.085, WOOD, vary(t, 'pl', k, by=0.22))
    g.beam((-0.56, h + 0.92, -L / 2 + 0.2), (-0.56, h + 0.90, L / 2 - 2.3), 0.05, 0.07, WOOD, t)
    g.hit(-0.65, h - 0.25, -L / 2, 0.65, h + 0.05, L / 2)
    b = Kit()                                                     # a zinc tub, a wash board, sheets that stayed
    for r0, r1, y0, y1 in ((0.24, 0.30, 0, 0.22),):
        b.tube(0, 0, y0, y1, r0, r1, METAL, paint('#8d9293'), n=12, cap=False)
        b.loft([[(0.235 * math.cos(q), 0.14, -0.235 * math.sin(q)) for q in np.arange(12) * math.pi / 6], [(0.292 * math.cos(q), 0.225, -0.292 * math.sin(q)) for q in np.arange(12) * math.pi / 6]], METAL, paint('#70767a'))
        b.tube(0, 0, 0.14, 0.145, 0.27, 0.27, METAL, paint('#5b6260'), n=12)
        b.tube(0, 0, y1 - 0.02, y1 + 0.012, r1 + 0.012, r1 + 0.012, METAL, paint('#7b8081'), n=12, cap=False)
    b.box(-0.14, 0.05, -0.02, 0.14, 0.55, 0.01, WOOD, (1.1, 1.0, 0.85))
    g.add(b, 0.20, h + 0.05, -L / 2 + 0.55)
    k = Kit()
    bundle(k, 'wash', 0.26)
    g.add(k, -0.25, h + 0.05, -L / 2 + 1.2)


def substation(g):
    """A transformer hut of white brick, 3.2 x 2.9 x 3.4 m: steel doors, one of them open, louvres, isolators, a flat roof."""
    w, d, H = 1.6, 1.45, 3.3
    b, st = paint('#b5afa2', SILICATE), paint('#55665a')
    g.box(-w - 0.06, -0.5, -d - 0.06, w + 0.06, 0.28, d + 0.06, CONCRETE, (0.95, 0.95, 0.93), skip='y')
    g.box(-w, 0.27, -d, w, H, d, SILICATE, b, skip='yZ')
    # the front with the niche of the open door (x 0.15 to 1.25)
    for x0, x1, y0, y1 in ((-w, 0.15, 0.27, H), (1.25, w, 0.27, H), (0.15, 1.25, 2.35, H)):
        g.quad([(x0, y0, d), (x1, y0, d), (x1, y1, d), (x0, y1, d)], SILICATE, b)
    c = paint('#26282a')
    g.quad([(0.15, 0.29, d - 0.9), (1.25, 0.29, d - 0.9), (1.25, 2.35, d - 0.9), (0.15, 2.35, d - 0.9)], METAL, c)
    g.quad([(0.15, 0.29, d), (0.15, 0.29, d - 0.9), (0.15, 2.35, d - 0.9), (0.15, 2.35, d)], METAL, paint('#3c3f40'))
    g.quad([(1.25, 0.29, d), (1.25, 0.29, d - 0.9), (1.25, 2.35, d - 0.9), (1.25, 2.35, d)][::-1], METAL, paint('#3c3f40'))
    g.quad([(0.15, 2.35, d), (1.25, 2.35, d), (1.25, 2.35, d - 0.9), (0.15, 2.35, d - 0.9)][::-1], METAL, c)
    for k in range(3):
        g.box(0.25 + 0.33 * k, 0.75, d - 0.9, 0.50 + 0.33 * k, 1.35, d - 0.72, METAL, paint('#6f7574'), skip='z')
        g.rod((0.37 + 0.33 * k, 1.34, d - 0.80), (0.37 + 0.33 * k, 2.34, d - 0.84), 0.016, METAL, paint('#8b4a2c'), 4, cap=False)
    g.box(-1.20, 0.30, d - 0.01, -0.10, 2.33, d + 0.03, METAL, st, skip='z')
    for k in range(6):
        g.box(-1.02, 1.62 + 0.09 * k, d + 0.028, -0.28, 1.67 + 0.09 * k, d + 0.05, METAL, vary(st, k), skip='z')
    l = Kit()
    l.box(0, 0.30, -0.02, 1.08, 2.33, 0.02, METAL, vary(st, 'open'))
    l.hit(0, 0.3, -0.03, 1.08, 2.33, 0.03)
    g.add(l, 1.27, 0, d + 0.03, 0.62)
    tri = lambda x, y, z, r: [(x + r * math.sin(a), y + r * math.cos(a), z) for a in (0.0, -2.094, 2.094)]
    g.quad(tri(-0.65, 1.20, d + 0.037, 0.17), METAL, paint('#1e1e1e'))
    g.quad(tri(-0.65, 1.20, d + 0.042, 0.135), METAL, paint('#c9a82e'))
    g.box(-w - 0.16, H - 0.01, -d - 0.16, w + 0.16, H + 0.14, d + 0.22, CONCRETE, (0.85, 0.85, 0.83))
    g.box(-w - 0.10, H + 0.13, -d - 0.10, w + 0.10, H + 0.16, d + 0.16, FELT, paint('#3a3937', FELT), skip='y')
    for k in range(3):
        x = -0.6 + 0.6 * k
        g.rod((x, H - 0.42, -d), (x, H - 0.34, -d - 0.34), 0.025, METAL, paint('#5b4a3e'), 5)
        for q in range(3):
            g.tube(x, -d - 0.34, H - 0.34 + 0.06 * q, H - 0.30 + 0.06 * q, 0.06, 0.045, METAL, paint('#7a4632'), n=7)
    for x0, x1, z0, z1 in ((-w, w, -d, d - 0.9), (-w, 0.15, d - 0.9, d), (1.25, w, d - 0.9, d)):
        g.hit(x0, 0, z0, x1, H + 0.1, z1)


def rubbish(g, key, n=26, r=3.2, h=lambda x, z: 0.0):
    """A wild dump: bags, planks, a bath, a stove, bottles, a pram; the heap is highest in its middle."""
    f = lambda x, z: h(x, z) + 0.75 * max(0.0, 1 - math.hypot(x / r, z / (0.72 * r))) ** 0.8
    N = 14
    ring = lambda k, s: [(k * r * (0.88 + 0.24 * h01(key, s, q)) * math.cos(2 * math.pi * q / N), k * 0.72 * r * (0.88 + 0.24 * h01(key, s, q)) * math.sin(-2 * math.pi * q / N)) for q in range(N)]
    R = [[(x, (f(x, z) if k < 1 else h(x, z) - 0.05), z) for x, z in ring(k, s)] for s, k in enumerate((1.0, 0.72, 0.42, 0.16))]
    g.loft(R, DIRT, lambda i, q: vary(paint('#4c4337', DIRT), key, i, q, by=0.35))
    g.quad(R[-1], DIRT, paint('#4c4337', DIRT))
    for k in range(n):
        a, d, t = 6.283 * h01(key, k, 'a'), r * 0.9 * math.sqrt(h01(key, k, 'd')), h01(key, k, 't')
        x, z = d * math.cos(a), 0.72 * d * math.sin(a)
        b = Kit()
        if t < 0.52:
            bundle(b, (key, k), 0.24 + 0.10 * h01(key, k, 's'))
            for m in b.by.values():
                c = paint(('#1b1c1e', '#1b1c1e', '#24324a', '#8d8f8c')[int(4 * h01(key, k, 'c'))], CANVAS)
                m['col'] = [c] * len(m['col'])
            g.add(b, x, f(x, z) - 0.04, z, a)
        elif t < 0.70:
            b.box(-0.6 - 0.5 * h01(key, k), -0.015, -0.06, 0.6, 0.015, 0.06, WOOD, vary((0.9, 0.85, 0.78), k))
            g.add(b, x, f(x, z) + 0.06, z, a * 2, roll=0.4 * (h01(key, k, 'r') - 0.3))
        elif t < 0.84:
            b.box(-0.22, 0, -0.18, 0.22, 0.36, 0.18, METAL, vary(paint(('#b5ab92', '#8f7a58', '#a9a9a4')[k % 3]), k), skip='y')
            g.add(b, x, f(x, z) - 0.08, z, a, roll=0.5 * (h01(key, k, 'r') - 0.5))
        else:
            b.sheet([(-0.7, 0, 0.5), (0.7, 0, 0.5), (0.7, 0.05, -0.5), (-0.7, 0.1, -0.5)], SHEET, vary(paint('#7a5a46', SHEET), k), t=0.01)
            g.add(b, x, f(x, z) + 0.09, z, a, roll=0.2)
    st = Kit()                                                     # a gas stove with its oven open
    st.box(-0.25, 0, -0.28, 0.25, 0.85, 0.28, METAL, paint('#b9b7ac'))
    st.quad([(-0.20, 0.25, 0.286), (0.20, 0.25, 0.286), (0.20, 0.62, 0.286), (-0.20, 0.62, 0.286)], METAL, paint('#1b1b1b'))
    st.box(-0.22, 0.20, 0.28, 0.22, 0.235, 0.66, METAL, paint('#a5a399'), skip='z')
    g.add(st, 0.9, f(0.9, 1.0) - 0.15, 1.0, 0.3, roll=0.22)
    g.hit(-0.62 * r, -0.2, -0.45 * r, 0.62 * r, 0.42, 0.45 * r)
    g.hit(-0.3 * r, 0, -0.22 * r, 0.3 * r, 0.72, 0.22 * r)


def cross(g, key, H=1.25):
    t = vary((0.95, 0.9, 0.82), key, by=0.2)
    g.box(-0.04, -0.4, -0.025, 0.04, H, 0.025, WOOD, t, skip='y')
    g.box(-0.30, H * 0.68, -0.020 + 0.03, 0.30, H * 0.68 + 0.075, 0.045, WOOD, vary(t, 1))


def grave(g, key, L=2.0):
    """A fresh grave with its cross at the head (-z), flowers of paper or a thing of the dead."""
    ring = lambda k, y: [(0.42 * k * math.cos(2 * math.pi * (q + 0.5) / 8) * 1.2, y, -L / 2 * k * math.sin(2 * math.pi * (q + 0.5) / 8) * 1.05) for q in range(8)]
    R = [ring(1.0, -0.06), ring(0.82, 0.20), ring(0.45, 0.31)]
    c = paint('#5d4a36', DIRT)
    g.loft(R, DIRT, lambda i, q: vary(c, key, i, q, by=0.25))
    g.quad(R[-1], DIRT, c)
    b = Kit()
    cross(b, key, 1.05 + 0.3 * h01(key, 'h'))
    g.add(b, 0, 0, -L / 2 - 0.12, 0.2 * (h01(key, 'y') - 0.5), roll=0.12 * (h01(key, 'r') - 0.5))


def scrap_tyre(g, x, y, z, key, r=0.34, lie=True, dark='#1b1b1c'):
    b, n, w = Kit(), 12, 0.10
    c = vary(paint(dark), key)
    P = lambda k, e, q: ((r - e) * math.cos(2 * math.pi * q / n), k, -(r - e) * math.sin(2 * math.pi * q / n))
    prof = [(w, 0.14), (w * 1.05, 0.05), (w * 0.6, 0.0), (-w * 0.6, 0.0), (-w * 1.05, 0.05), (-w, 0.14)]
    for (k0, e0), (k1, e1) in zip(prof, prof[1:] + prof[:1]):
        for q in range(n):
            b.quad([P(k1, e1, q), P(k1, e1, q + 1), P(k0, e0, q + 1), P(k0, e0, q)], METAL, c)
    g.add(b, x, y + (w if lie else r), z, 6.28 * h01(key, 'y'), pitch=0.0 if lie else 1.57)


# ============================================================================= a scene and its ground

class Scene:
    """What one scene builds, in its own frame."""

    def __init__(self, c, row):
        self.c, self.row, self.x, self.z, self.yaw = c, row, float(row['x']), float(row['z']), float(row.get('yaw', 0.0))
        self.g, self.soil = Kit(), Kit()
        self.key = (row['scene'], round(self.x), round(self.z))
        self.base = self.ground(0, 0)

    def world(self, x, z):
        a, b = math.cos(self.yaw), math.sin(self.yaw)
        return self.x + a * x + b * z, self.z - b * x + a * z

    def ground(self, x, z):
        y = float(self.c.F.height(*[[q] for q in self.world(x, z)])[0])
        return y if y == y else getattr(self, 'base', 0.0)

    def h(self, x, z):
        return self.ground(x, z) - self.base

    def put(self, build, x, z, yaw=0.0, s=1.0, y=None, r=0.0, dy=0.0, pitch=0.0, roll=0.0, **kw):
        """One thing on the ground; r = the radius of its foot: it stands on the lowest point of it, like a thing that was set down."""
        b = Kit()
        build(b, **kw)
        if y is None:
            y = min(self.h(x + r * math.cos(1.5708 * q), z + r * math.sin(1.5708 * q)) for q in range(4)) if r else self.h(x, z)
        self.g.add(b, x, y + dy, z, yaw, s, pitch, roll)
        return b

    def inst(self, name, x, z, yaw=0.0, s=1.0, dy=0.0, bake=False):
        """A part of detail_parts.glb; `bake`: into the mesh of the tile (no instance may stand on a carriageway)."""
        if bake:
            b = Kit()
            fp.PARTS[name](b)
            for q in fp.COL.get(name, ()):
                b.hit(*q)
            self.g.add(b, x, self.h(x, z) + dy, z, yaw, s)
            return
        a, b = self.world(x, z)
        if name.startswith('yt_') and hasattr(self.c, 'put'):           # it brings the paint of a yard part
            self.c.put(name, a, b, math.degrees(self.yaw + yaw), s=s, dy=dy)
            return
        row = [round(a, 3), round(self.ground(x, z) + dy, 3), round(b, 3), round(self.yaw + yaw, 4), s]
        self.c.inst.setdefault(name, []).append(row)
        self.c.own.add(id(row))

    def bare(self, x, z, r):
        """What the yards, the fields and the scan of the greenery put here after the scenes goes again (`wipe` of detail_drone.py)."""
        a, b = self.world(x, z)
        self.c.wiped.append(dict(x=a, z=b, r=r))

    def patch(self, x, z, rx, rz, yaw=0.0, mat=MUD, hexa='#4f4435', lift=0.035, rings=None, n=None, square=0.0):
        """Trodden ground: a thin skin over the grass whose rim goes into it."""
        co, si = math.cos(yaw), math.sin(yaw)
        r, e = min(rx, rz) + 0.3, abs(rx - rz)
        for k in np.linspace(-e, e, 2 * math.ceil(e / r) + 1):
            self.bare(*((x + co * k, z - si * k) if rx > rz else (x + si * k, z + co * k)), r)
        rings, n = rings or max(3, round(max(rx, rz) / 1.1)), n or max(14, 2 * round(1.6 * (rx + rz)))
        def P(k, q):
            a, f = 2 * math.pi * q / n, (1 + min(0.32, 1.5 / max(rx, rz)) * (0.6 * h01(self.key, x, z, q % n) + 0.4 * h01(self.key, x, z, 'w', q % n // 3) - 0.5)) * max(abs(math.cos(2 * math.pi * q / n)), abs(math.sin(2 * math.pi * q / n))) ** -square
            u, v = rx * k * f * math.cos(a), -rz * k * f * math.sin(a)
            p = (x + co * u + si * v, z - si * u + co * v)
            return p[0], self.h(*p) + (lift * (1 - 0.3 * (k > 0.85)) if k < 1 else -0.05), p[1]
        t = paint(hexa, mat)
        for m in range(rings):
            a, b = 1 - m / rings, 1 - (m + 1) / rings
            for q in range(n):
                f = [P(a, q), P(a, q + 1), P(b, q + 1), P(b, q)] if m < rings - 1 else [P(a, q), P(a, q + 1), (x, self.h(x, z) + lift, z)]
                self.soil.quad(f, mat, vary(t, self.key, m, q, by=0.12), uv=[(p[0] / SCALE[mat], p[2] / SCALE[mat]) for p in f])

    def strip(self, pts, half, mat=MUD, hexa='#4f4435', lift=0.035, berm=0.0):
        """A track of wheels, feet or a wreck along pts [(x, z)]; berm = the earth that it pushed to its sides."""
        P = [np.array(p, float) for p in ds_dense(pts, 1.2)]
        for p in P:
            self.bare(*p, half + 0.5)
        prof = [(-1.45, -0.06), (-1.05, berm), (-0.72, lift), (0.0, lift), (0.72, lift), (1.05, berm), (1.45, -0.06)] if berm else [(-1.0, -0.05), (-0.75, lift), (0.75, lift), (1.0, -0.05)]
        rows = []
        for k, p in enumerate(P):
            d = P[min(k + 1, len(P) - 1)] - P[max(k - 1, 0)]
            d /= np.linalg.norm(d)
            e = min(1.0, (k + 0.02) / 2, (len(P) - 1 - k + 0.02) / 2)
            row = []
            for m, (o, y) in enumerate(prof):
                q = p + np.array([-d[1], d[0]]) * o * half * (0.9 + 0.2 * h01(self.key, k, m)) * (0.5 + 0.5 * e)
                row.append((float(q[0]), self.h(*q) + (y * (0.75 + 0.5 * h01(self.key, k, m, 'y')) if y > 0 else y) * e - 0.05 * (1 - e), float(q[1])))
            rows.append(row)
        t = paint(hexa, mat)
        for k, (a, b) in enumerate(zip(rows, rows[1:])):
            for m in range(len(prof) - 1):
                f = [a[m], b[m], b[m + 1], a[m + 1]]
                n = np.cross(np.subtract(f[1], f[0]), np.subtract(f[2], f[0]))
                self.soil.quad(f if n[1] > 0 else f[::-1], mat, vary(t, self.key, k, m, by=0.07), uv=[(p[0] / SCALE[mat], p[2] / SCALE[mat]) for p in (f if n[1] > 0 else f[::-1])])

    def shore(self, reach=25.0):
        """(z of the edge of the water before the scene (-z), its level over the scene, its width there)."""
        zs = np.arange(0.0, -reach, -0.2)
        w = self.c.R.waters.near(np.array([self.world(0, z) for z in zs]))
        k = int(np.argmax(w['sd'] < 0))
        if w['sd'][k] >= 0:
            raise ValueError(f'{self.key}: no water before it')
        return float(zs[k]), float(w['level'][k]) - self.base, 2 * float(w['half'][min(k + 5, len(zs) - 1)])

    def free(self, r, x=0.0, z=0.0):
        """No tree, bush or weed of the tile within r."""
        a, b = self.world(x, z)
        self.c.clear.append([round(a - r, 2), round(b - r, 2), round(a + r, 2), round(b + r, 2)])
        self.c.trees[:] = [t for t in self.c.trees if math.hypot(t[1] - a, t[3] - b) > r]
        self.c.keep.points.append((a, b, r))
        self.bare(x, z, r)

    def part(self):
        """No two faces in one plane: of two that look at each other the smaller one goes when it lies wholly in the other
        (nobody sees it), else it comes out by 6 mm."""
        for turn in range(12):
            at = [(m, k) for m in self.g.by.values() for k in range(len(m['F']))]
            faces = [('', [m['V'][q] for q in m['F'][k]]) for m, k in at]
            pairs = ds.coplanar(faces, tol=0.0045)
            if not pairs:
                return 0
            gone, moved = set(), set()
            for a, b, _ in pairs:
                if gone & {a, b} or moved & {a, b}:
                    continue
                n = [sum(np.cross(np.subtract(P[q], P[0]), np.subtract(P[q + 1], P[0])) for q in range(1, len(P) - 1)) for P in (faces[a][1], faces[b][1])]
                small = a if np.linalg.norm(n[0]) < np.linalg.norm(n[1]) else b
                if n[0] @ n[1] < 0 and within(faces[small][1], faces[b if small == a else a][1]):
                    gone.add(small)
                    continue
                moved.add(small)
                m, k = at[small]
                u = n[0 if small == a else 1]
                u = u / np.linalg.norm(u) * (0.006 + 0.0023 * turn)
                for q in m['F'][k]:
                    m['V'][q] = tuple(np.add(m['V'][q], u).tolist())
            drop = {}
            for q in gone:
                drop.setdefault(id(at[q][0]), set()).add(at[q][1])
            for m in self.g.by.values():
                m['F'] = [f for k, f in enumerate(m['F']) if k not in drop.get(id(m), ())]
            for m in self.g.by.values():                       # the points that no face has
                used = sorted({q for f in m['F'] for q in f})
                new = {q: k for k, q in enumerate(used)}
                m.update(V=[m['V'][q] for q in used], uv=[m['uv'][q] for q in used], col=[m['col'][q] for q in used], F=[[new[q] for q in f] for f in m['F']])
        return len(pairs)

    def done(self):
        left = self.part()
        if left:
            self.c.faults.append(f"{self.row['scene']}: {left} pairs of faces in one plane")
        w = Kit()
        for kit, out in ((self.soil, self.c.soil), (self.g, self.c.deco)):
            part = Kit().add(kit, self.x, self.base, self.z, self.yaw)
            w.add(part)
            for mat, m in part.by.items():
                t = out.by.setdefault(mat, dict(V=[], F=[], uv=[], col=[]))
                n = len(t['V'])
                t['V'] += m['V']
                t['F'] += [[n + q for q in f] for f in m['F']]
                t['uv'] += m['uv']
                t['col'] += m['col']
        for h in w.hits:
            for f in ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
                self.c.col.quad([h[k] for k in f][::-1], METAL)
        P = np.array([p for m in w.by.values() for p in m['V']])
        return w.tris(), (P.min(0).round(1).tolist(), P.max(0).round(1).tolist()) if len(P) else None


def within(P, Q):
    """The flat face P lies wholly in the flat face Q (both convex, in one plane)."""
    P, Q = np.asarray(P, float), np.asarray(Q, float)
    n = sum(np.cross(Q[q] - Q[0], Q[q + 1] - Q[0]) for q in range(1, len(Q) - 1))
    P = P.mean(0) + 0.97 * (P - P.mean(0))
    return all((np.cross(b - a, P - a) @ n > 0).all() for a, b in zip(Q, np.roll(Q, -1, 0)))


def ds_dense(pts, step):
    out = [tuple(map(float, pts[0]))]
    for a, b in zip(pts, pts[1:]):
        n = max(1, round(math.dist(a, b) / step))
        out += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
    return out


# ============================================================================= the scenes

def scene_helicopter(s):
    """The evacuation machine that came down in the meadow: the furrow, the cabin on its belly, the tail 15 m behind, what the people threw out."""
    s.strip([(26, 1.5), (17, 0.8), (8, 0.3), (0.4, 0)], 1.9, DIRT, '#4a3b2b', 0.05, berm=0.34)
    s.patch(-5.3, -0.8, 7.6, 5.4, 0, DIRT, '#2f2923', 0.03)
    s.patch(13.2, 6.0, 4.6, 2.4, -0.55, DIRT, '#3a3028', 0.06)
    s.put(heli_cabin, -9.0, 0.0, 0.0, y=(s.h(-9, 0) + s.h(-1, 0) + s.h(-5, 2) + s.h(-5, -2)) / 4 - 0.24, roll=0.0, pitch=0.13)
    s.put(heli_tail, 9.5, 4.6, -0.55, dy=-0.16, pitch=-0.35)
    b = Kit()
    b.beam((0, -0.5, 0), (0.5, 3.9, 0.3), 0.46, 0.05, METAL, paint('#494c48'), up=(0, 0, 1))
    b.hit(-0.2, 0, -0.1, 0.4, 2.2, 0.3)
    s.g.add(b, -3.5, s.h(-3.5, 8.5), 8.5, 0.7)                            # a blade that stands in the ground
    s.put(lambda g: g.beam((-2.3, 0.05, 0), (2.3, 0.10, 0.2), 0.46, 0.05, METAL, paint('#494c48')), 2.5, -6.5, 0.5)
    for k, (x, z, yw) in enumerate(((1.6, 1.9, 0.4), (2.6, -2.2, 1.9), (5.0, 1.0, 1.0), (-7.2, -3.9, 0.2), (-5.9, -4.2, 0.5))):
        s.put(crate, x, z, yw, dy=-0.02, r=0.3, key=(s.key, k), hexa=('#4d5138', '#8b8f8c', '#4d5138')[k % 3])
    for k, (x, z) in enumerate(((3.4, 2.9), (0.6, -3.2), (-6.3, -5.1), (6.6, 3.1), (-8.6, -3.6))):
        s.put(bundle, x, z, k, key=(s.key, k), r=0.2)
    for k, (x, z) in enumerate(((1.0, 3.3), (4.1, -1.9))):
        s.put(suitcase, x, z, 1.3 * k + 0.4, key=(s.key, k), dy=0.09, pitch=1.5)
    s.put(stretcher, -5.0, -5.6, 0.35, r=0.5)
    sheet = Kit()                                                    # a parachute of cargo over the nose: orange cloth that is seen from far
    P = [[(x, 0.0, z) for z in (-2.6, -1.3, 0.0, 1.3, 2.6)] for x in (0, 1.2, 2.4, 3.6)]
    y = lambda i, k: 0.05 + 0.25 * h01('par', i, k) * (0 < i < 3 and 0 < k < 4)
    for i in range(3):
        for k in range(4):
            f = [(P[a][b][0] + 0.3 * h01(a, b), y(a, b) + s.h(-14.5 + P[a][b][0], -4.5 + P[a][b][2]), P[a][b][2]) for a, b in ((i, k), (i, k + 1), (i + 1, k + 1), (i + 1, k))]
            sheet.sheet(f, CANVAS, vary(paint('#b0562a' if (i + k) % 2 else '#b9b2a0', CANVAS), i, k))
    s.g.add(sheet, -14.5, 0, -4.5)
    s.free(13, -3, 0)
    s.free(8, 12, 3)


def scene_roadblock(s):
    """A block of the army on a main road (along z): a way in S between concrete blocks, a nest of bags, a barrier, a booth, wire to both sides.
    `half` = half of the carriageway."""
    w, h = s.row.get('half', 4.0), s.h
    for k, (x, z, yw) in enumerate(((-w * 0.5, 9.5, 0.0), (w * 0.52, 2.2, 0.0), (w * 0.52, 2.95, 0.03), (-w * 0.5, 10.3, -0.04), (w * 0.5, -9.0, 0.02), (-w * 0.52, -3.6, 0.0))):
        b = Kit()
        block(b, 0, 0, 0, yw, (s.key, k), L=2.38)
        s.g.add(b, x, h(x, z) - 0.02, z)
    b = Kit()
    block(b, 0, 0, 0, 0.0, 'up', L=2.38)
    s.g.add(b, w * 0.52, h(w * 0.52, 2.55) + 0.55, 2.57)
    for sx, x0 in ((-1, -w - 0.9), (1, w + 0.9)):
        for k, z in enumerate((4.8, 7.2)):
            hedgehog(s.g, x0 + sx * 0.3, h(x0, z), z, 0.7 * k + sx, (s.key, sx, k))
        razor(s.g, (x0 + sx * 0.4, -0.6), (x0 + sx * 7.5, -1.8), h)
    sandbags(s.g, [(-w - 3.9, 1.2), (-w - 1.3, 1.5), (-w - 0.7, 0.2)], 7, (s.key, 'n'), h)
    sandbags(s.g, [(-w - 4.1, -1.9), (-w - 4.0, 1.0)], 6, (s.key, 'm'), h)
    for k, (x, z, yw) in enumerate(((-w - 3.2, -1.2, 0.1), (-w - 2.4, -1.35, -0.2))):
        s.put(crate, x, z, yw, key=(s.key, k), r=0.3)
    s.put(booth, -w - 2.3, -9.4, math.pi, r=0.7)
    s.put(boom, w + 0.45, -6.2, math.pi, L=2 * w * 0.94, up=s.row.get('up', 1.15))
    s.put(lamp_mast, -w - 2.4, -4.2, 0.25, r=0.6)
    s.put(text_board, w + 1.1, 9.0, 0.0, text='STOP KARANTĪNA', y=1.7, h=0.24)
    s.inst('barrel', w + 1.5, 0.6, 1.0)
    s.inst('campfire', -w - 2.6, -6.6, 2.0)
    s.inst('crate', -w - 3.8, -6.0, 0.5)
    for k in range(5):
        scrap_tyre(s.g, w + 1.9 + 0.1 * (k % 2), h(w + 1.9, 2.2) - 0.02 + 0.2 * (k % 3), 2.2 + 0.75 * (k // 3), (s.key, k))
    s.patch(-w - 2.6, -3.2, 2.4, 4.6, 0, MUD, '#4b4032')
    s.patch(-w - 2.0, -9.0, 2.0, 2.2, 0, MUD, '#4b4032')
    s.free(5.5, -w - 3.5, -1)
    s.free(3.5, -w - 2.3, -9)


def scene_barricade(s):
    """The people of the street closed it with what they had: wardrobes, doors, beds, a fridge; a lookout of scaffolding behind it; a gap at one
    side for those who know. The road goes along z."""
    w, h = s.row.get('half', 3.0), s.h
    x, k = -w - 0.6, 0
    while x < w - 1.0:                                            # the gap of 1.4 m is on the right
        kind = int(5 * h01(s.key, k, 'kind'))
        yw = 0.5 * (h01(s.key, k, 'y') - 0.5)
        if kind in (0, 1):
            lie = h01(s.key, k, 'lie') < 0.5
            s.put(wardrobe, x + (0.9 if lie else 0.55), 0.35 * (h01(s.key, k, 'z') - 0.5), yw, key=(s.key, k), dy=0.53 if lie else -0.02, roll=1.57 if lie else 0.06 * (h01(k) - 0.5), pitch=0.0)
            if lie:
                s.put(mattress, x + 0.9, 0.0, yw + 0.1, key=(s.key, k), dy=1.06, roll=0.06)
            x += 1.85 if lie else 1.12
        elif kind == 2:
            s.put(fridge, x + 0.3, 0.1, yw)
            x += 0.66
        elif kind == 3:
            s.put(bed_frame, x + 0.45, -0.25, yw, pitch=0.22)
            s.put(mattress, x + 0.45, 0.2, yw + 1.57, key=(s.key, k), dy=0.42, roll=1.25, pitch=0)
            x += 0.95
        else:
            for q in range(4):
                scrap_tyre(s.g, x + 0.36 + 0.05 * (q % 2), h(x + 0.36, 0) + 0.2 * q, 0.04 * (q % 3), (s.key, k, q), 0.36)
            b = Kit()
            b.hit(0, 0, -0.35, 0.74, 0.82, 0.35)
            s.g.add(b, x, h(x + 0.36, 0), 0)
            x += 0.78
        k += 1
    for q, (x, z, yw, lean) in enumerate(((-w * 0.75, 0.75, 0.15, 0.42), (-w * 0.1, 0.85, -0.2, 0.5), (w * 0.45, 0.72, 0.1, 0.38))):
        s.put(door_leaf, x, z, yw, key=(s.key, q), pitch=-lean)
    for q in range(3):                                              # planks through it with points to the front
        a = -w * 0.8 + q * w * 0.62
        s.g.beam((a, h(a, -0.9) + 0.25, -0.9), (a + 0.5, h(a, 1.7) + 1.25, 1.75), 0.10, 0.07, WOOD, vary((0.95, 0.9, 0.8), q))
    s.put(text_board, -w * 0.25, 1.35, 0.06, text='IEBRAUKT AIZLIEGTS', y=1.15, h=0.17)
    s.put(scaffold, -w - 2.2, -1.9, 0.0, r=0.8)
    s.inst('barrel', w - 0.9, -2.2, 0.4, bake=True)
    s.inst('campfire', -w * 0.3, -3.6, 0.5, bake=True)
    s.inst('bench_log', -w * 0.3 - 0.2, -5.2, 0.1, bake=True)
    s.put(crate, 0.9, -3.8, 0.6, key=s.key, hexa='#7c6a4c')
    s.free(3, -w - 2.2, -1.9)


def scene_memorial(s):
    s.put(memorial, 0, 0, r=2.6, dy=0.05)
    s.patch(0, 0.25, 4.1, 3.7, 0, DIRT, '#6b5b44', 0.03, square=0.8)
    s.put(papers, -5.3, 2.4, 0.5, key=s.key)
    for k, (x, z) in enumerate(((1.8, 2.1), (2.25, 1.9), (-2.2, 2.0), (2.1, 2.5))):
        s.put(suitcase if k % 2 else bundle, x, z, 0.7 * k, key=(s.key, k), y=0.065)
    s.inst('yt_bench', -5.6, -0.6, 1.57)
    s.inst('yt_bench', 5.6, -0.6, -1.57)
    s.patch(0, 5.4, 1.3, 2.0, 0, DIRT, '#6b5b44', 0.03)
    s.free(6.2)


def scene_milk(s):
    """The milk platform at the road: now a place where people wait for a lorry that takes them away."""
    s.put(milk_platform, 0, 0, r=1.3)
    for k, (x, z, yw) in enumerate(((2.5, 0.5, 0.2), (2.9, 0.2, 1.1), (2.4, -0.4, 2.0))):
        s.put(suitcase, x, z, yw, key=(s.key, k))
    s.put(bundle, 2.9, 0.9, 0, key=s.key)
    s.put(papers, -4.2, 0.2, 0.25, key=s.key, W=1.3, H=0.9)
    s.put(text_board, 4.6, 0.6, -0.1, text='EVAKUĀCIJA 7:00', y=1.6, h=0.19)
    s.patch(0.3, 0.7, 4.0, 2.3, 0, MUD, '#54483a')
    s.free(4.0)


def scene_hayfort(s):
    """Two rows of hay rolls in a ring: somebody slept here for weeks. A way in from the front, a lookout of planks on top."""
    R = 4.6
    for k in range(19):
        a = math.radians(24 + k * 312 / 18)
        s.inst('hay_roll', R * math.sin(a), R * math.cos(a), a + 0.1 * (h01(s.key, k) - 0.5))
        if k < 18 and k not in (0, 5, 17) and h01(s.key, k, 'up') < 0.9:
            b = a + math.radians(312 / 36)
            s.inst('hay_roll', 0.985 * R * math.sin(b), 0.985 * R * math.cos(b), b + 0.15 * (h01(s.key, k, 1) - 0.5), 0.97, dy=1.17)
    s.put(tourist_tent, -1.3, -1.2, 0.3, hexa='#5f6b45')
    s.inst('campfire', 1.2, 0.9, 1.0)
    s.inst('bench_log', 1.1, -1.1, 0.0)
    s.put(crate, 2.6, -1.3, 0.8, key=(s.key, 1))
    s.put(mattress, -0.2, 2.2, 0.5, key=(s.key, 2))
    s.put(bundle, 2.5, 1.6, 0.0, key=s.key)
    b = Kit()
    for q in (-0.22, 0.22):
        b.beam((q, 0, 0.9), (q, 2.75, 0), 0.05, 0.07, WOOD, (0.9, 0.84, 0.72))
    for q in range(8):
        f = (q + 0.6) / 8.6
        b.rod((-0.22, 2.75 * f, 0.9 * (1 - f)), (0.22, 2.75 * f, 0.9 * (1 - f)), 0.017, WOOD, (0.85, 0.8, 0.7), 5, cap=False)
    s.g.add(b, 0.2, s.h(0.2, -3.6), -3.5, 0.0)
    s.patch(0, 0.1, 4.9, 4.9, 0, DIRT, '#7a6a48', 0.03)
    s.strip([(0.2, 3.6), (0.5, 7), (1.6, 11)], 0.45, DIRT, '#6b5c42', 0.03)
    s.free(7)


def scene_aid(s):
    """An aid post of the first days: an awning, cots, boxes, a table; now only the blankets are left."""
    s.put(awning, 0, 0, r=1.8, dy=0.06)
    for k, (x, z, yw) in enumerate(((-1.45, -0.8, 1.57), (-0.35, -0.75, 1.57), (0.75, -0.7, 1.6), (3.6, 0.4, 0.5))):
        s.put(cot, x, z, yw, key=(s.key, k), dy=0.01)
    s.put(stretcher, 1.8, 2.7, 0.3)
    s.put(stretcher, 2.4, 3.6, 0.05)
    for k, (x, z, yw) in enumerate(((1.9, -1.1, 0.1), (1.9, -0.35, 0.0), (-3.3, -0.9, 1.5))):
        s.put(crate, x, z, yw, key=(s.key, k), hexa='#9a9c92', r=0.25)
    red = Kit()                                                         # the sign of the post on a board
    red.box(-0.45, 1.1, -0.015, 0.45, 2.0, 0.015, METAL, paint('#cfccc2'))
    for a, b in ((0.30, 0.10), (0.10, 0.30)):
        red.box(-a, 1.55 - b, 0.012, a, 1.55 + b, 0.022 + 0.004 * (a > b), METAL, paint('#9c2723'), skip='z')
    red.box(-0.04, -0.4, -0.06, 0.04, 1.95, -0.014, WOOD, (0.9, 0.85, 0.8), skip='y')
    s.g.add(red, -3.2, s.h(-3.2, 2.2), 2.2, 0.25)
    sandbags(s.g, [(-3.0, -2.5), (2.9, -2.5)], 4, s.key, s.h)
    s.put(papers, 4.2, 2.6, -0.5, key=s.key, W=1.3, H=0.9)
    s.patch(0.3, 0.8, 4.6, 3.9, 0, MUD, '#5a4e3f')
    s.free(5)


def scene_playground(s):
    """The playground of the yard: the children are gone, a car of toys and a small shoe stay."""
    s.put(slide, -4.2, -1.0, 0.25, r=0.4)
    s.put(mushroom, 0.6, 0.4, 0.2, r=1.0)
    s.put(tyre_row, 0.5, 4.0, 0.03)
    s.put(bars, 0.8, -4.2, 0.0)
    s.put(carpet_rack, 6.4, -2.4, 1.3, r=0.8)
    s.inst('yt_swing', 5.2, 2.2, 1.45)
    s.inst('yt_bench', -3.6, 3.2, 2.6)
    s.inst('yt_bench', 3.4, -1.9, -0.4)
    b = Kit()                                                         # a toy lorry and a ball
    b.box(-0.16, 0.05, -0.08, 0.05, 0.10, 0.08, METAL, paint('#a63d30'))
    b.box(-0.155, 0.09, -0.075, 0.03, 0.17, 0.075, METAL, paint('#3f6a86'))
    b.box(0.055, 0.05, -0.075, 0.16, 0.20, 0.075, METAL, paint('#c9b04a'))
    for x in (-0.10, 0.10):
        b.wheel(x, 0.045, -0.095, 0.095, 0.045, METAL, paint('#1b1b1b'), 8)
    s.g.add(b, -0.15, s.h(-0.15, 0.9) + 0.10, 0.9, 0.9)
    s.patch(0.9, 0.0, 6.6, 5.6, 0, DIRT, '#77674c', 0.03)
    s.free(6.6)


def scene_dump(s):
    """A wild dump at the end of a way, burnt at one side."""
    s.put(lambda g: rubbish(g, s.key, 30, 3.6, lambda x, z: s.h(x, z)), 0, 0, y=0.0)
    s.put(lambda g: rubbish(g, (s.key, 2), 14, 2.0, lambda x, z: s.h(x + 4.9, z - 1.6)), 4.9, -1.6, y=0.0)
    for k, (x, z) in enumerate(((-4.3, 1.5), (-4.6, 2.1), (-3.9, 2.3), (2.9, 2.9))):
        scrap_tyre(s.g, x, s.h(x, z) - 0.02 + 0.12 * (k == 2), z, (s.key, k), 0.38)
    s.put(fridge, -3.4, -1.9, 2.4, pitch=-1.50, dy=0.27)
    s.put(wardrobe, 3.0, 1.4, 0.6, key=s.key, pitch=-1.45, dy=0.24)
    s.put(bed_frame, 0.8, 3.0, 0.3, pitch=-1.38, dy=0.06)
    s.patch(1.2, 0.2, 7.0, 4.4, 0, DIRT, '#564a39', 0.03)
    s.patch(-1.0, 3.4, 2.1, 1.5, 0, DIRT, '#231f1c', 0.045)
    s.strip([(0.5, 3.5), (1.2, 7.5), (1.6, 12)], 1.3, MUD, '#54483a', 0.03)
    s.free(5.5)


def scene_graves(s):
    """The field where the town buried its dead in the first weeks: rows of crosses, open graves, lime, a spade."""
    nx, nz = s.row.get('rows', [7, 3])
    s.patch(1.0, -1.55 * (nz - 1), nx * 0.85 + 2.6, 1.55 * nz + 1.3, 0, DIRT, '#6a5a43', 0.03, square=0.6)
    for j in range(nz):
        for i in range(nx):
            if h01(s.key, i, j, 'no') < 0.10 and j:
                continue
            x, z = (i - (nx - 1) / 2) * 1.65 + 0.15 * (h01(s.key, i, j) - 0.5), -3.1 * j + 0.2 * (h01(s.key, i, j, 1) - 0.5)
            s.put(grave, x, z, 0.06 * (h01(s.key, i, j, 2) - 0.5), key=(s.key, i, j))
            if h01(s.key, i, j, 'w') < 0.35:
                s.put(wreath, x + 0.05, z + 0.25, 0.3, dy=0.20, pitch=-1.15, key=(s.key, i, j), r=0.0)
    x = nx * 0.85 + 1.2
    s.patch(x, -1.0, 1.0, 1.8, 0, DIRT, '#33271b', 0.045)                # the heap beside the next grave
    s.put(lambda g: fp._mound(g, 1.1, 2.0, 0.75, DIRT, paint('#5d4a36', DIRT), 11, seed=str(s.key)), x + 1.5, -1.0)
    b = Kit()
    b.hit(-0.8, 0, -1.4, 0.8, 0.5, 1.4)
    s.g.add(b, x + 1.5, s.h(x + 1.5, -1), -1.0)
    b = Kit()                                                           # the spade in it
    b.rod((0, 0.1, 0), (0.12, 1.25, 0.1), 0.016, WOOD, (0.95, 0.85, 0.7), 5)
    b.sheet([(-0.10, -0.15, 0.0), (0.10, -0.15, 0.0), (0.11, 0.14, 0.02), (-0.09, 0.14, 0.02)], METAL, paint('#5c5f60'), t=0.006)
    s.g.add(b, x + 1.1, s.h(x + 1.1, -0.2) + 0.45, -0.2, 0.4)
    for k in range(5):
        s.put(lambda g: bag(g, 0, 0, 0, 0, (s.key, 'l', k), 0.62, 0.17, 0.38, '#b9b6ab'), x + 0.2 + 0.12 * (k % 2), 2.4 + 0.42 * (k % 3), 0.2 * k, dy=0.14 * (k // 3))
    for k in range(2):
        s.put(lambda g: (g.box(-0.95, 0, -0.27, 0.95, 0.42, 0.27, WOOD, vary((1.0, 0.92, 0.78), k), skip='y'), g.box(-1.0, 0.415, -0.31, 1.0, 0.46, 0.31, WOOD, vary((0.95, 0.88, 0.75), k, 1)), g.hit(-1, 0, -0.3, 1, 0.46, 0.3)),
              -nx * 0.85 - 1.2, -0.6 - 1.0 * k, 1.5 + 0.1 * k)
    s.put(cross, 0, -3.1 * nz + 0.2, 0.0, key='big', s=2.1, H=1.5)
    s.free(max(nx * 1.0 + 3.5, 6), 0, -1.55 * (nz - 1))


def scene_washing(s):
    """A bridge of planks into the pond where the village washed its linen; who lives here now takes the water from it."""
    L = s.row.get('length', 7.0)
    edge, level, _ = s.shore()
    s.put(footbridge, 0, edge + 1.8 - L / 2, 0.0, y=level, L=L, h=0.38)
    for k, (x, z) in enumerate(((1.9, 3.4), (-1.5, 3.0), (2.3, 2.6))):
        s.inst('barrel' if k == 0 else 'crate', x, edge + z, k)
    s.inst('yt_clothes_line', -3.4, edge + 5.0, 0.3)
    s.put(tourist_tent, 4.5, edge + 6.2, 2.7, hexa='#3f5f78')
    s.inst('campfire', 1.9, edge + 7.4, 0.0)
    s.patch(1.2, edge + 4.9, 5.0, 3.9, 0, MUD, '#5a4e3f')
    s.free(3.0, 0, edge + 3)
    s.free(4.5, 1, edge + 6)


def raft(g, W=3.0, L=4.2):
    """A raft of 8 drums under a deck of planks, with a guide for its rope; y = 0 is the water."""
    for k in range(4):
        for s in (-1, 1):
            x, z = s * 0.95, -L / 2 + 0.62 + k * (L - 1.24) / 3
            c = (RUST, (1.1, 1.0, 1.0)) if h01(k, s) < 0.4 else (METAL, vary(paint(('#35566b', '#6b5a2e', '#4d5a4a')[int(3 * h01(k, s, 1))]), k, s))
            g.rod((x - 0.43, 0.10, z), (x + 0.43, 0.10, z), 0.29, *c, 12)
            for q in (-0.14, 0.14):
                g.rod((x + q - 0.02, 0.10, z), (x + q + 0.02, 0.10, z), 0.305, *c, 12)
    for x in (-1.3, -0.45, 0.45, 1.3):
        g.beam((x, 0.44, -L / 2), (x, 0.44, L / 2), 0.10, 0.10, WOOD, vary((0.8, 0.76, 0.7), x))
    n = int(L / 0.19)
    for k in range(n):
        z = -L / 2 + (k + 0.5) * L / n
        g.box(-W / 2 - 0.05 * h01(k), 0.484, z - 0.082, W / 2 + 0.05 * h01(k, 1), 0.52, z + 0.082, WOOD, vary((0.85, 0.8, 0.74), 'd', k, by=0.2))
    for z in (-L / 2 + 0.2, L / 2 - 0.2):                          # the two posts with their rings on the side of the rope
        g.beam((-W / 2 + 0.12, 0.40, z), (-W / 2 + 0.12, 1.52, z), 0.09, 0.09, WOOD, (0.8, 0.76, 0.7))
        g.beam((W / 2 - 0.12, 0.40, z), (W / 2 - 0.12, 1.35, z), 0.08, 0.08, WOOD, (0.8, 0.76, 0.7))
    g.beam((W / 2 - 0.12, 1.30, -L / 2 + 0.1), (W / 2 - 0.12, 1.30, L / 2 - 0.1), 0.05, 0.08, WOOD, (0.85, 0.8, 0.72))
    g.hit(-W / 2, -0.3, -L / 2, W / 2, 0.52, L / 2)


def scene_ferry(s):
    """The ferry of the first weeks: a raft of drums on a rope over the river, a landing of planks, the things that nobody could take along."""
    edge, level, width = s.shore()
    y = level
    n = 20                                                            # the landing
    for k in range(n):
        z = edge + 1.9 - 0.2 * k
        if k not in (13,):
            s.g.box(-0.75 - 0.06 * h01(k), y + 0.36, z - 0.088, 0.75 + 0.06 * h01(k, 1), y + 0.40, z + 0.088, WOOD, vary((0.85, 0.8, 0.72), k, by=0.2))
    for x in (-0.55, 0.55):
        s.g.beam((x, y + 0.31, edge + 2.0), (x, y + 0.31, edge - 2.05), 0.09, 0.11, WOOD, (0.7, 0.66, 0.6))
        for z in (edge + 0.1, edge - 1.9):
            s.g.tube(x * 1.25, z, y - 2.2, y + 0.72, 0.07, 0.065, WOOD, vary((0.7, 0.66, 0.6), x, z), n=7)
    w = Kit()
    w.hit(-0.78, y - 0.1, edge - 2.1, 0.78, y + 0.40, edge + 2.0)
    s.g.add(w)
    s.put(raft, 0.15, edge - 4.45, 0.05, y=y - 0.06, roll=0.015)
    far = edge - width - 3.0
    top = lambda z: s.h(-1.2, z) + 1.5
    a, b = np.array([-1.2, max(top(edge + 3.4), y + 1.5), edge + 3.4]), np.array([-1.2, max(top(far), y + 1.5), far])
    for p in (a, b):
        s.g.tube(p[0], p[2], p[1] - 2.2, p[1] + 0.15, 0.10, 0.085, WOOD, (0.8, 0.76, 0.7), n=8)
        w = Kit()
        w.hit(p[0] - 0.1, p[1] - 1.5, p[2] - 0.1, p[0] + 0.1, p[1] + 0.1, p[2] + 0.1)
        s.g.add(w)
    last, m = None, max(8, int(abs(far - edge) / 2.5))
    for k in range(m + 1):
        t = k / m
        p = a + (b - a) * t - (0, 1.9 * 4 * t * (1 - t) * min(1.0, width / 60), 0)
        p[1] = max(p[1], y + 0.25)
        if last is not None:
            s.g.rod(last, p, 0.016, WIRE, (1.6, 1.4, 1.1), 4, cap=False)
        last = p
    top = s.row.get('crest', edge + 4.0)                            # z of the edge of the bank: the stairs go from there to the landing
    last = edge + 1.9
    n = max(1, round((top - last) / 0.30))
    for k in range(n):
        z = last + (k + 0.5) * (top - last) / n
        yy = max(s.h(-0.6, z), s.h(0.6, z), y + 0.33) + 0.04
        s.g.box(-0.62, yy, z - 0.14, 0.62, yy + 0.045, z + 0.14, WOOD, vary((0.85, 0.8, 0.72), 'st', k, by=0.2))
        w = Kit()
        w.hit(-0.62, yy - 0.5, z - 0.16, 0.62, yy + 0.045, z + 0.16)
        s.g.add(w)
    for k in range(0, n + 1, 5):
        z = last + k * (top - last) / n
        s.g.box(0.66, s.h(0.7, z) - 0.4, z - 0.035, 0.73, s.h(0.7, z) + 0.95, z + 0.035, WOOD, (0.8, 0.76, 0.7), skip='y')
        if k + 5 <= n:
            q = last + (k + 5) * (top - last) / n
            s.g.beam((0.695, s.h(0.7, z) + 0.90, z), (0.695, s.h(0.7, q) + 0.90, q), 0.045, 0.06, WOOD, (0.85, 0.8, 0.74))
    s.strip([(0, top + 0.6), (0, (top + last) / 2), (0, last - 0.4)], 1.0, DIRT, '#5a4c38', 0.03)
    s.patch(-0.6, top + 2.2, 6.4, 2.6, 0, MUD, '#5a4e3f')
    s.put(text_board, 2.0, top + 1.0, 0.0, text='PĀRCELTUVE', y=1.7, h=0.2)
    s.put(papers, -3.2, top + 1.6, 0.3, key=s.key, W=1.3, H=0.9)
    for k, (x, z) in enumerate(((1.7, 2.1), (2.2, 2.5), (1.6, 3.1), (2.7, 1.9), (-1.6, 2.2), (-1.9, 2.9), (3.3, 2.6))):
        s.put(bundle if k % 3 == 1 else suitcase, x, top + z, 1.3 * k, key=(s.key, k), **(dict(pitch=1.5, dy=0.09) if k % 3 == 2 else {}))
    s.put(suitcase, -1.9, edge + 1.6, 0.5, key=(s.key, 'w'), pitch=1.3, dy=0.05)
    s.put(mattress, -2.9, top + 3.6, 0.5, key=s.key)
    s.inst('yt_boat', 5.0, top + 2.7, 1.35)
    s.inst('campfire', -5.6, top + 1.6, 0.0)
    s.inst('bench_log', -5.7, top + 3.5, math.pi)
    s.free(3.0, 0, edge + 2)
    s.free(5.5, 0, top + 3)


def scene_substation(s):
    """A transformer hut. Somebody took the copper; the cable runs to a house."""
    s.put(substation, 0, 0, r=1.9, dy=0.10)
    s.inst('yt_scrap', -2.9, 1.9, 0.5)
    s.put(crate, 2.4, 2.9, 0.4, key=s.key, L=0.5, H=0.25, W=0.3, hexa='#55595b')
    c = [(0.9, 0.35, 0.9), (1.3, 0.05, 2.0), (2.0, 0.04, 3.4), (1.2, 0.04, 4.6), (2.4, 0.04, 6.0)]
    for a, b in zip(c, c[1:]):
        s.g.rod((a[0], a[1] + s.h(a[0], a[2]), a[2]), (b[0], b[1] + s.h(b[0], b[2]), b[2]), 0.022, METAL, paint('#17181a'), 5)
    s.patch(0.2, 1.2, 3.6, 3.2, 0, DIRT, '#665843', 0.03)
    s.free(3.4)


def scene_pipes(s):
    """A heating main over the ground; `line` [[x, z], …] in the world."""
    a, b = math.cos(s.yaw), math.sin(s.yaw)
    P = [(a * (x - s.x) - b * (z - s.z), b * (x - s.x) + a * (z - s.z)) for x, z in s.row['line']]
    pipes(s.g, P, s.h, s.key, s.row.get('loop'))
    m = s.row.get('bed')                                            # somebody sleeps at the warm pipe
    if m:
        x, z = a * (m[0] - s.x) - b * (m[1] - s.z), b * (m[0] - s.x) + a * (m[1] - s.z)
        s.put(mattress, x, z, m[2] - s.yaw, key=s.key)
        s.put(bundle, x + 0.9, z + 0.5, 0, key=s.key)
        s.put(suitcase, x - 1.1, z + 0.4, 0.7, key=s.key)
    for x, z in P:
        s.free(1.6, x, z)


def scene_camp(s):
    """A camp of people who walked away from the city: tents, a line, a fire that went out of hand."""
    s.put(tourist_tent, -2.7, -1.8, 0.5, hexa='#a4622c')
    s.put(tourist_tent, 0.4, -3.1, -0.1, hexa='#3f5f78', L=2.4, W=1.8, H=1.3)
    s.put(tourist_tent, 3.4, -1.3, -0.8, hexa='#2b2723', torn=True)
    s.patch(3.2, -1.0, 2.0, 1.8, 0, DIRT, '#1f1c1a', 0.045)
    s.inst('campfire', 0.3, 0.7, 0.3)
    s.inst('bench_log', 0.2, 2.5, math.pi)
    s.inst('log_pile', -4.0, 1.6, 0.4)
    for k, (x, z) in enumerate(((-1.3, 0.3), (1.6, 1.7), (2.3, 1.3), (-2.0, 1.9), (4.5, 1.2), (-0.6, -1.0))):
        s.put(suitcase if k % 3 else bundle, x, z, 1.1 * k, key=(s.key, k), **(dict(pitch=1.5, dy=0.09) if k % 3 == 2 else {}))
    s.put(mattress, 1.9, -0.4, 0.9, key=(s.key, 'm'))
    s.put(cot, -3.9, 0.1, 1.3, key=(s.key, 'c'))
    s.patch(0.2, -0.7, 5.6, 4.3, 0, DIRT, '#665843', 0.03)
    s.free(5.5)


def patchwork(s, a, b, key, gaps=()):
    """A fence of what people had: doors, nets of beds, sheets, pallets between posts; from a to b (x, z)."""
    L = math.dist(a, b)
    n = max(1, round(L / 1.25))
    u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    yaw = math.atan2(-u[1], u[0])
    for k in range(n + 1):
        x, z = a[0] + u[0] * L * k / n, a[1] + u[1] * L * k / n
        s.g.box(x - 0.04, s.h(x, z) - 0.4, z - 0.04, x + 0.04, s.h(x, z) + 1.25 + 0.3 * h01(key, k, 'p'), z + 0.04, WOOD, vary((0.85, 0.8, 0.74), key, k), skip='y')
        if k == n or k in gaps:
            continue
        w, m, t = L / n, (k + 0.5) / n * L, h01(key, k)
        x, z = a[0] + u[0] * m, a[1] + u[1] * m
        g = Kit()
        if t < 0.22:                                              # a door that lies on its side
            d = Kit()
            door_leaf(d, (key, k))
            g.add(d, 0.55, 0.5, 0.07, 0, 0.58, roll=1.5708)
            g.hit(-w / 2, 0, 0.02, w / 2, 0.8, 0.12)
        elif t < 0.40:
            for y in (0.12, 1.02):
                g.box(-w / 2 + 0.02, y, 0.042, w / 2 - 0.02, y + 0.05, 0.072, WOOD, (0.8, 0.75, 0.7))
            g.sheet([(-w / 2 + 0.03, 0.10, 0.085), (w / 2 - 0.03, 0.10, 0.085), (w / 2 - 0.03, 1.1, 0.085), (-w / 2 + 0.03, 1.1, 0.085)], MESH, paint('#6b6f70'))
            g.hit(-w / 2, 0, 0.02, w / 2, 1.1, 0.1)
        elif t < 0.70:
            c = paint(('#70584a', '#5d6a62', '#7c7265', '#8b8f8c')[int(4 * h01(key, k, 'c'))], SHEET)
            h = 0.95 + 0.3 * h01(key, k, 'h')
            g.box(-w / 2 - 0.03, 0.03, 0.045, w / 2 + 0.03, h, 0.058, SHEET, c)
            g.hit(-w / 2, 0, 0.02, w / 2, h, 0.1)
        else:
            for q in range(7):
                x0 = -w / 2 + 0.05 + q * (w - 0.1) / 7
                g.box(x0, 0.04, 0.072, x0 + (w - 0.1) / 7 - 0.035, 0.95 + 0.18 * h01(key, k, q), 0.092, WOOD, vary((0.9, 0.85, 0.78), key, k, q, by=0.2))
            for y in (0.3, 0.75):
                g.box(-w / 2 + 0.02, y, 0.041, w / 2 - 0.02, y + 0.07, 0.074, WOOD, (0.8, 0.75, 0.7))
            g.hit(-w / 2, 0, 0.02, w / 2, 1.0, 0.1)
        s.g.add(g, x, s.h(x, z), z, yaw)


def scene_allotment(s):
    """Garden plots at the edge of the town: a hut, beds, a greenhouse of foil and a fence of old doors for each. People dug here until the
    last day; who comes now comes at night. `plots` = their number."""
    N, W, D = s.row.get('plots', 3), 9.5, 14.0
    x0 = -N * W / 2
    patchwork(s, (x0, -D / 2), (x0 + N * W, -D / 2), (s.key, 'b'))
    for k in range(N + 1):
        patchwork(s, (x0 + k * W, -D / 2), (x0 + k * W, D / 2), (s.key, 's', k))
    for k in range(N):
        a, r = x0 + k * W, lambda *q: h01(s.key, k, *q)
        g = 1 + int(4 * r('gate'))
        patchwork(s, (a, D / 2), (a + W, D / 2), (s.key, 'f', k), gaps=(g,))
        gx, m = a + (g + 0.5) * W / 8, 1 if r('side') < 0.5 else -1
        cx = a + W / 2
        s.strip([(gx, D / 2 + 1.5), (gx, 2.0), (cx, -2.6)], 0.42, DIRT, '#7d6d50', 0.05)
        s.inst('yt_shed_small', cx + m * 1.9, -D / 2 + 1.9, 0.0)
        s.inst('yt_greenhouse' if k % 3 != 2 else 'yt_cold_frame', cx - m * 2.6, -3.2 if k % 3 != 2 else -4.6, 1.571)
        s.inst(('yt_outhouse', 'yt_compost', 'yt_rabbit_hutch')[(k + int(3 * r('o'))) % 3], cx - m * 3.5, -D / 2 + 1.3 if k % 3 == 2 else 0.9, 0.1)
        s.inst('yt_bath_tub' if k % 2 else 'barrel', cx + m * 3.7, -2.4, 1.5)
        s.patch(cx, 1.2, W / 2 - 0.5, 5.2, 0, DIRT, '#66573f', 0.025, square=0.85)
        for q in range(3):                                       # the beds lie across, on the side without the path
            bx, bz = a + W / 2 + (1.75 if gx < cx else -1.75), 1.1 + 2.0 * q
            s.patch(bx, bz, 2.1, 0.62, 0, DIRT, '#3b2e22', 0.07, n=12, square=0.8)
            for e in (-1.4, 0.0, 1.4):
                s.inst(('yb_haulm', 'yb_cabbage', 'yb_stakes', 'yb_dill')[int(4 * r(q, 'bed'))], bx + e, bz, 0.1 * e, dy=0.04)
        if k == N // 2:
            s.inst('scarecrow', a + W / 2 + (1.75 if gx < cx else -1.75), 2.1, 0.2)
            s.inst('yt_table', cx + m * 1.9, -1.3, 0.3)
        else:
            s.inst('fork', cx + m * 0.6, 0.4, r('fk') * 6)
            s.inst('sacks', cx + m * 2.4, -2.6, r('sk') * 6)
    s.put(text_board, x0 - 0.9, D / 2 + 0.6, 0.0, text='NEZAGT - ŠAUJAM', y=1.35, h=0.15)
    s.free(max(N * W / 2, D / 2) * 0.75)
    for k in range(N):
        s.free(6.5, x0 + (k + 0.5) * W, 0)


def scene_halt(s):
    """A place at the line where the last train was to stop: a platform of sleepers, a shelter, a heap of luggage; the train did not come.
    The track is in front of it (+z)."""
    L = 13.0
    for k in range(int(L / 0.27)):
        x = -L / 2 + (k + 0.5) * 0.27
        if h01(s.key, k) > 0.04:
            s.g.box(x - 0.118, 0.40, -1.25 + 0.06 * h01(k), x + 0.118, 0.56, 1.25 - 0.06 * h01(k, 1), WOOD, vary((0.46, 0.41, 0.36), 'sl', k, by=0.22))
    for x in np.arange(-L / 2 + 0.4, L / 2, 2.05):
        for z in (-0.95, 0.95):
            s.g.box(x - 0.13, min(s.h(x, z), 0.2) - 0.3, z - 0.14, x + 0.13, 0.41, z + 0.14, WOOD, vary((0.4, 0.36, 0.32), x, z), skip='y')
    for z in (-0.95, 0.95):
        s.g.box(-L / 2 + 0.1, 0.26, z - 0.09, L / 2 - 0.1, 0.405, z + 0.09, WOOD, (0.42, 0.38, 0.33))
    w = Kit()
    w.hit(-L / 2, -0.3, -1.25, L / 2, 0.56, 1.25)
    s.g.add(w)
    for q in range(3):                                             # steps at the left end
        s.g.box(-L / 2 - 0.35 - 0.3 * q, 0.38 - 0.14 * q, -0.6, -L / 2 - 0.02 - 0.3 * q, 0.43 - 0.14 * q, 0.6, WOOD, vary((0.8, 0.75, 0.68), q))
        w = Kit()
        w.hit(-L / 2 - 0.35 - 0.3 * q, -0.2, -0.6, -L / 2, 0.43 - 0.14 * q, 0.6)
        s.g.add(w)
    b = Kit()                                                      # the shelter: three walls of boards, a roof of sheet
    for x in (-1.9, 1.9):
        for z, h in ((-0.95, 2.25), (0.35, 2.5)):
            b.box(x - 0.05, 0, z - 0.05, x + 0.05, h, z + 0.05, WOOD, (0.8, 0.75, 0.7), skip='y')
        b.box(x - 0.018, 0.25, -0.90, x + 0.018, 2.1, 0.30, BOARDS, paint('#7f8d88', BOARDS))
        b.hit(x - 0.05, 0, -1.0, x + 0.05, 2.2, 0.4)
    b.box(-1.85, 0.25, -0.97, 1.85, 2.15, -0.93, BOARDS, paint('#7f8d88', BOARDS))
    b.hit(-1.9, 0, -1.0, 1.9, 2.2, -0.9)
    b.beam((0, 2.27, -1.25), (0, 2.58, 0.75), 4.3, 0.03, SHEET, paint('#6e625a', SHEET))
    b.box(-1.6, 0.44, -0.88, 1.6, 0.48, -0.50, WOOD, (0.9, 0.82, 0.72))
    for x in (-1.3, 1.3):
        b.box(x - 0.04, 0, -0.84, x + 0.04, 0.445, -0.56, WOOD, (0.7, 0.66, 0.6), skip='y')
    b.hit(-1.6, 0, -0.88, 1.6, 0.48, -0.50)
    s.g.add(b, -2.6, 0.55, -0.1)
    s.put(text_board, 3.4, -0.95, 0.0, text='VILCIENS 14:30', y=2.0, h=0.2, dy=0.0)
    for k in range(17):                                            # the heap of luggage
        x, z = 2.6 + 2.6 * h01(s.key, k, 'x'), -0.5 + 1.2 * h01(s.key, k, 'z')
        up = k > 11
        if k % 3 == 1:
            s.put(bundle, x, z, k, key=(s.key, k), y=0.55 + 0.38 * up, r=0)
        else:
            s.put(suitcase, x, z, 6.28 * h01(s.key, k, 'a'), key=(s.key, k), y=0.55 + 0.36 * up + (0.09 if k % 3 == 2 else 0), pitch=1.5 if k % 3 == 2 else 0.05)
    s.put(bundle, -4.6, 0.3, 0, key=(s.key, 'b'), y=0.56)
    s.put(suitcase, -4.9, -0.4, 0.4, key=(s.key, 'c'), y=0.55)
    s.put(mattress, -5.6, 0.1, 1.5, key=s.key, y=0.56)
    s.put(papers, -7.6, -1.7, 0.2, key=s.key, W=1.3, H=0.9)
    s.put(suitcase, 1.2, 1.9, 0.9, key=(s.key, 'd'), pitch=1.5, dy=0.09)
    s.inst('campfire', -3.0, -4.4, 0)
    s.inst('bench_log', -3.1, -6.2, math.pi)
    s.put(tourist_tent, 1.6, -4.6, 0.4, hexa='#5f6b45')
    s.patch(-1.0, -3.9, 5.4, 2.6, 0, MUD, '#54483a')
    s.patch(0, 0.1, L / 2 + 1.0, 2.1, 0, DIRT, '#4f4536', 0.03, square=0.85)
    s.strip([(-7.6, 0.2), (-9.5, -2.2), (-12.5, -6.0)], 0.6, MUD, '#54483a', 0.03)
    s.free(6.5, -3, -3)
    s.free(5.0, 4, -2)


def army_tent(g, L=9.0, W=5.2, H=2.9, hexa=OLIVE, key='t'):
    """A tent of the army one can walk through: walls of 1.55 m, windows of film, both ends open in the middle."""
    t, wall, n = paint(hexa, CANVAS), 1.55, 6
    for k in range(n):
        z0, z1 = -L / 2 + L * k / n, -L / 2 + L * (k + 1) / n
        for s in (-1, 1):
            sag = lambda z: 0.05 * math.sin(math.pi * ((z + L / 2) / L * 3 % 1))
            r = [(s * (W / 2 + 0.16), wall - 0.10, z1), (s * (W / 2 + 0.16), wall - 0.10, z0), (s * W / 4, (wall + H) / 2 - sag(z0), z0), (s * W / 4, (wall + H) / 2 - sag(z1), z1)]
            u = [(s * W / 4, (wall + H) / 2 - sag(z1), z1), (s * W / 4, (wall + H) / 2 - sag(z0), z0), (0, H, z0), (0, H, z1)]
            for f in (r, u):
                g.sheet(f if s > 0 else f[::-1], CANVAS, vary(t, key, k, s, len(f), by=0.08))
            b = 0.04 * (1 if k % 2 else -1)
            w = [(s * (W / 2 + b), -0.02, z1), (s * (W / 2 - b), -0.02, z0), (s * W / 2, wall, z0), (s * W / 2, wall, z1)]
            g.sheet(w if s > 0 else w[::-1], CANVAS, vary(t, key, k, s, 'w', by=0.10))
            if k % 2 == 0:
                p = [(s * (W / 2 + 0.055), 0.75, (z0 + z1) / 2 + 0.3), (s * (W / 2 + 0.055), 0.75, (z0 + z1) / 2 - 0.3), (s * (W / 2 + 0.03), 1.2, (z0 + z1) / 2 - 0.3), (s * (W / 2 + 0.03), 1.2, (z0 + z1) / 2 + 0.3)]
                g.quad(p if s > 0 else p[::-1], METAL, paint('#3b403d'))
            g.rod((s * W / 2, wall - 0.05, z0 + 0.02), (s * (W / 2 + 1.25), -0.05, z0 + 0.02), 0.006, WIRE, (1.2, 1.1, 0.9), 3, cap=False)
            g.rod((s * (W / 2 + 1.2), -0.2, z0 + 0.02), (s * (W / 2 + 1.3), 0.14, z0 + 0.02), 0.014, WOOD, (0.9, 0.85, 0.8), 4)
    for z in (-L / 2, L / 2):
        s = 1 if z > 0 else -1
        for m in (-1, 1):                                        # the ends: two halves with the way between them
            f = [(m * W / 2, 0.0, z), (m * 0.75, 0.0, z + s * 0.05), (m * 0.75, H - 0.62, z + s * 0.02), (m * W / 2, wall - 0.03, z)]
            g.sheet(f if m * s < 0 else f[::-1], CANVAS, vary(t, key, z, m))
            g.beam((m * 0.80, H - 0.62, z + s * 0.06), (m * 1.25, 0.35, z + s * 0.10), 0.16, 0.10, CANVAS, vary(t, key, z, m, 1))        # the flap, rolled up
            g.hit(min(m * W / 2, m * 0.75), 0, z - 0.05, max(m * W / 2, m * 0.75), 2.0, z + 0.05)
        f = [(-0.80, H - 0.66, z + s * 0.01), (0.80, H - 0.66, z + s * 0.01), (0.0, H - 0.02, z + s * 0.01)]
        g.sheet(f if s > 0 else f[::-1], CANVAS, vary(t, key, z))
    for z in (-L / 2 + 0.1, 0.0, L / 2 - 0.1):
        g.rod((0, -0.1, z), (0, H - 0.03, z), 0.035, WOOD, (0.9, 0.82, 0.7), 6)
        g.hit(-0.05, 0, z - 0.05, 0.05, H, z + 0.05)
    for s in (-1, 1):
        g.hit(s * W / 2 - 0.05, 0, -L / 2, s * W / 2 + 0.05, wall, L / 2)


def pram(g, key):
    c = paint(('#5b3a3a', '#34465a', '#6b6a45')[int(3 * h01(key))], CANVAS)
    a = [(-0.38, 0.42), (0.38, 0.42), (0.46, 0.68), (-0.42, 0.68)]
    for s in (-1, 1):
        g.sheet([(x, y, s * 0.19) for x, y in (a if s > 0 else a[::-1])], CANVAS, c, t=0.015)
        for x in (-0.3, 0.3):
            g.wheel(x, 0.16, s * 0.235 - 0.018, s * 0.235 + 0.018, 0.16, METAL, paint('#232324'), 12)
            g.wheel(x, 0.16, s * 0.235 - 0.024, s * 0.235 + 0.024, 0.10, METAL, paint('#9a9d9c'), 8)
        g.beam((-0.3, 0.16, s * 0.20), (0.25, 0.43, s * 0.19), 0.016, 0.016, METAL, paint('#9a9d9c'))
        g.beam((0.3, 0.16, s * 0.20), (-0.25, 0.43, s * 0.19), 0.016, 0.016, METAL, paint('#9a9d9c'))
        g.beam((0.42, 0.60, s * 0.19), (0.78, 0.98, s * 0.19), 0.018, 0.018, METAL, paint('#9a9d9c'))
    g.beam((0.78, 0.98, -0.20), (0.78, 0.98, 0.20), 0.026, 0.026, METAL, paint('#2b2b2b'))
    for (x0, y0), (x1, y1) in (((-0.38, 0.42), (-0.42, 0.68)), ((0.46, 0.68), (0.38, 0.42))):
        g.sheet([(x0, y0, 0.19), (x1, y1, 0.19), (x1, y1, -0.19), (x0, y0, -0.19)][::-1], CANVAS, c)
    g.sheet([(-0.38, 0.425, 0.19), (0.38, 0.425, 0.19), (0.38, 0.425, -0.19), (-0.38, 0.425, -0.19)], CANVAS, vary(c, 2))
    P = [(-0.42 + 0.36 * (1 - math.cos(q)), 0.68 + 0.34 * math.sin(q)) for q in (0.0, 0.6, 1.2, 1.7)]
    for (x0, y0), (x1, y1) in zip(P, P[1:]):
        g.sheet([(x0, y0, 0.2), (x1, y1, 0.2), (x1, y1, -0.2), (x0, y0, -0.2)][::-1], CANVAS, vary(c, x0))
    b = Kit()
    bundle(b, (key, 'b'), 0.17)
    g.add(b, 0.1, 0.45, 0)


def barrow(g, key):
    """A wheelbarrow of a building site with somebody's whole house in it."""
    t = vary(paint('#6b7074'), key)
    top, low = [(-0.55, 0.62, -0.32), (0.45, 0.62, -0.32), (0.45, 0.62, 0.32), (-0.55, 0.62, 0.32)], [(-0.32, 0.34, -0.2), (0.35, 0.34, -0.2), (0.35, 0.34, 0.2), (-0.32, 0.34, 0.2)]
    for k in range(4):
        m = (k + 1) % 4
        g.sheet([low[m], low[k], top[k], top[m]], METAL, vary(t, key, k), t=0.008)
    g.sheet(low[::-1], METAL, t, t=0.008)
    g.wheel(-0.62, 0.19, -0.045, 0.045, 0.19, METAL, paint('#1d1d1d'), 12)
    for s in (-1, 1):
        g.beam((-0.68, 0.19, s * 0.08), (1.05, 0.58, s * 0.29), 0.035, 0.035, METAL, paint('#8a3b2c'))
        g.beam((0.30, 0.36, s * 0.22), (0.38, 0.0, s * 0.26), 0.03, 0.03, METAL, paint('#8a3b2c'))
    for k, (x, y, z, q) in enumerate(((-0.15, 0.40, 0.0, 0.25), (0.2, 0.42, 0.05, 0.2))):
        b = Kit()
        bundle(b, (key, k), q)
        g.add(b, x, y, z, k)
    c = Kit()
    suitcase(c, (key, 's'))
    g.add(c, 0.02, 0.66, -0.06, 0.3, pitch=1.45)


def scene_quarantine(s):
    """The quarantine camp: two big tents, the lanes of mesh to the table where people were sorted, privies, a heap of what was taken from
    them. It was left in one night."""
    for k, x in enumerate((-4.6, 4.2)):
        s.put(army_tent, x, -4.5, 0.03 * (k - 0.5), key=(s.key, k), r=2.0, dy=0.03)
        for q in range(4):
            for m in (-1, 1):
                if h01(s.key, k, q, m) < 0.82:
                    s.put(cot, x + m * 1.75, -7.4 + 1.95 * q, 1.571 + 0.15 * (h01(s.key, k, q, m, 1) - 0.5), key=(s.key, k, q, m), used=h01(s.key, q, m, k) < 0.7)
    for k, z0 in enumerate((1.6, 1.6, 1.6)):                        # the lanes: panels of mesh on feet
        x = -2.4 + 2.4 * k
        for q in range(3):
            if (k, q) == (2, 1):
                continue
            b = Kit()
            for y in (0.12, 1.12):
                b.rod((0, y, -1.05), (0, y, 1.05), 0.018, METAL, paint('#8d9292'), 5)
            for z in (-1.05, 1.05):
                b.rod((0, 0, z), (0, 1.15, z), 0.02, METAL, paint('#8d9292'), 5)
                b.box(-0.28, 0.0, z - 0.03, 0.28, 0.035, z + 0.03, METAL, paint('#8d9292'), skip='y')
            b.sheet([(0.0, 0.13, 1.03), (0.0, 0.13, -1.03), (0.0, 1.11, -1.03), (0.0, 1.11, 1.03)], MESH, paint('#8d9292'))
            b.hit(-0.04, 0, -1.06, 0.04, 1.15, 1.06)
            s.g.add(b, x + 0.06 * (h01(k, q) - 0.5), s.h(x, z0 + 2.2 * q), z0 + 2.2 * q, 0.08 * (h01(k, q, 1) - 0.5))
    for x in (-1.2, 1.2):                                              # a table for each lane
        b = Kit()
        b.box(-0.7, 0.70, -0.35, 0.7, 0.74, 0.35, WOOD, (1.0, 0.92, 0.8))
        for p in (-0.6, 0.6):
            for q in (-0.28, 0.28):
                b.box(p - 0.025, 0, q - 0.025, p + 0.025, 0.705, q + 0.025, METAL, paint('#55595b'), skip='yY')
        for q in range(7):
            p, z, a = -0.55 + 1.05 * h01(x, q), -0.2 + 0.4 * h01(x, q, 1), h01(x, q, 2)
            b.quad([(p, 0.742 + 0.002 * q, z + 0.14), (p + 0.2, 0.742 + 0.002 * q, z + 0.14 - 0.1 * a), (p + 0.2, 0.742 + 0.002 * q, z - 0.14 - 0.1 * a), (p, 0.742 + 0.002 * q, z - 0.14)], METAL, vary(paint('#cfcabb'), q))
        b.hit(-0.7, 0, -0.35, 0.7, 0.75, 0.35)
        s.g.add(b, x, s.h(x, 0.4), 0.2, 0.1 * x)
    s.put(text_board, 0.0, 8.4, 0.0, text='KARANTĪNA - VIENA RINDA', y=2.35, h=0.2)
    s.put(papers, -4.2, 7.0, 0.25, key=s.key)
    s.put(lamp_mast, 4.4, 2.6, -0.3, r=0.5)
    for k in range(3):
        s.inst('yt_outhouse', 9.0, -7.6 + 1.9 * k, -1.571)
    for k in range(20):                                                # what they had to leave
        a, d = 6.283 * h01(s.key, k, 'a'), 1.5 * math.sqrt(h01(s.key, k, 'd'))
        x, z, up = 6.6 + d * math.cos(a), 5.2 + d * math.sin(a), 0.32 * (k > 12) + 0.25 * (k > 17)
        if k % 3 == 1:
            s.put(bundle, x, z, k, key=(s.key, k), dy=up)
        else:
            s.put(suitcase, x, z, 6.28 * h01(s.key, k), key=(s.key, k), dy=up + 0.09 * (k % 3 == 2), pitch=1.5 if k % 3 == 2 else 0.1)
    b = Kit()
    b.hit(-1.3, 0, -1.3, 1.3, 0.5, 1.3)
    s.g.add(b, 6.6, s.h(6.6, 5.2), 5.2)
    for k, (x, z) in enumerate(((-7.9, 2.0), (-7.2, 2.3), (-7.6, 2.9))):
        s.inst('barrel', x, z, k)
    for k, (x, z, yw) in enumerate(((-7.8, 0.2, 0.1), (-7.7, -0.5, 0.0), (1.2, -9.9, 0.3))):
        s.put(crate, x, z, yw, key=(s.key, k), hexa='#9a9c92', r=0.25)
    s.put(pram, 2.7, 7.2, 0.8, key=s.key)
    s.put(stretcher, -0.2, -3.2, 1.5)
    razor(s.g, (-9.6, -10.6), (-1.0, -10.9), s.h)
    razor(s.g, (-9.9, -10.2), (-10.0, -2.0), s.h)
    if not s.row.get('paved'):
        s.patch(0, -1.2, 10.3, 10.0, 0, MUD, '#5d5142', 0.03, square=0.7)
    s.free(9.5, 0, -2)


def scene_column(s):
    """The column that did not get through: what people pushed and pulled along the road, left where its owners ran. `length` along z; the
    left half of the road stays free."""
    L, w = s.row.get('length', 34.0), s.row.get('half', 3.0)
    n = int(L / 1.9)
    for k in range(n):
        z, t = -L / 2 + (k + 0.5) * L / n + 0.7 * (h01(s.key, k, 'z') - 0.5), h01(s.key, k, 't')
        x, yw = w * (0.30 + 0.62 * h01(s.key, k, 'x')), 1.571 + 0.7 * (h01(s.key, k, 'y') - 0.5)
        if k % 6 == 1:
            s.put(pram, x, z, yw, key=(s.key, k), **(dict(roll=0.0, pitch=1.35, dy=0.2) if k % 4 == 1 else {}))
        elif k % 6 == 3:
            s.put(barrow, x, z, yw, key=(s.key, k))
        elif k % 7 == 5:
            s.inst('cart', x + 0.6, z, yw - 1.571, bake=True)
        elif t < 0.75:
            s.put(suitcase, x, z, 6.28 * t, key=(s.key, k), pitch=1.5 if t < 0.4 else 0.0, dy=0.09 if t < 0.4 else 0.0)
            s.put(bundle, x + 0.7 * (t - 0.2), z + 0.6, k, key=(s.key, k, 1))
        else:
            s.put(mattress, x, z, yw + 0.4, key=(s.key, k))
            s.put(suitcase, x - 0.4, z + 0.9, t * 9, key=(s.key, k, 2))
    s.put(papers, w + 1.6, L / 2 - 4, -1.0, key=s.key, W=1.3, H=0.9)
    for k in range(3):
        s.put(grave, w + 3.0 + 1.5 * k, -L / 2 + 6 + 0.3 * k, 0.1, key=(s.key, 'g', k))
    s.patch(w + 4.5, -L / 2 + 5.8, 3.0, 2.0, 0, DIRT, '#665843', 0.03)
    s.free(4, w + 4.5, -L / 2 + 6)
    s.free(1.6, w + 1.6, L / 2 - 4)


def glasshouse(g, L=26.0, W=8.0, key='gh'):
    """What is left of a greenhouse of the collective farm: arches of steel pipe, some film, gutters, a stove."""
    st, n, m = paint('#7c8482'), int(26 / 2), 10
    arch = lambda z, a: (-W / 2 * math.cos(a), 1.1 + 2.1 * math.sin(a), z)
    for k in range(n + 1):
        z = -L / 2 + L * k / n
        if h01(key, k, 'down') < 0.12:
            continue
        lean = 0.5 * (h01(key, k, 'lean') < 0.15)
        P = [(-W / 2, -0.4, z)] + [tuple(np.add(arch(z, math.pi * q / m), (0, 0, lean * math.sin(math.pi * q / m)))) for q in range(m + 1)] + [(W / 2, -0.4, z)]
        for a, b in zip(P, P[1:]):
            g.rod(a, b, 0.028, METAL, vary(st, key, k), 5, cap=False)
        for s in (-1, 1):
            g.hit(s * W / 2 - 0.05, 0, z - 0.05, s * W / 2 + 0.05, 1.2, z + 0.05)
    for q in (0, 3, 5, 7, 10):
        a = math.pi * q / m
        g.rod(arch(-L / 2, a), arch(L / 2, a), 0.02, METAL, vary(st, q), 5)
    for k in range(n):                                                # film on some fields, torn at its lower end
        z0, z1 = -L / 2 + L * k / n, -L / 2 + L * (k + 1) / n
        for q in range(m):
            if h01(key, k, q // 3, 'film') < 0.42:
                a0, a1 = math.pi * q / m, math.pi * (q + 1) / m
                f = [np.array(arch(z, a)) * (1.012, 1.012, 1) for z, a in ((z1, a0), (z0, a0), (z0, a1), (z1, a1))]
                g.sheet(f, FILM, (0.95, 0.95, 0.9), t=0.01)
    for s in (-1, 1):                                                 # a low wall of slabs
        g.box(s * W / 2 - 0.05 + 0.09 * s, -0.3, -L / 2, s * W / 2 + 0.05 + 0.09 * s, 0.32, L / 2, CONCRETE, (0.85, 0.85, 0.82), skip='y')
        g.hit(s * W / 2 - 0.1, -0.3, -L / 2, s * W / 2 + 0.1, 0.32, L / 2)
    g.rod((2.9, 0.0, -L / 2 + 1.6), (2.9, 1.3, -L / 2 + 1.6), 0.32, RUST, (1.2, 1.1, 1.1), 12)
    g.rod((2.9, 1.25, -L / 2 + 1.6), (2.9, 3.6, -L / 2 + 1.6), 0.08, RUST, (1, 1, 1), 8)
    g.hit(2.6, 0, -L / 2 + 1.3, 3.2, 1.3, -L / 2 + 1.9)


def scene_glasshouse(s):
    """An old greenhouse of the kolkhoz out in the fields. Somebody grows potatoes in it again and sleeps behind the stove."""
    L, W = 26.0, 8.0
    s.put(glasshouse, 0, 0, r=3.0, dy=0.05)
    s.patch(0, 0, W / 2 - 0.15, L / 2 + 0.3, 0, DIRT, '#574633', 0.03, square=0.95)
    for k, x in enumerate((-2.3, 0.9)):
        for q in range(4):
            z = -5.0 + 4.0 * q
            s.patch(x, z, 0.75, 1.8, 0, DIRT, '#33271b', 0.09, square=0.8)
            for e in (-1.3, 0.0, 1.3):
                s.inst(('yb_haulm', 'yb_stakes', 'yb_cabbage')[(k + q) % 3], x, z + e, e, dy=0.05)
    s.put(mattress, 0.9, -L / 2 + 1.7, 0.1, key=s.key)
    s.put(bundle, 1.8, -L / 2 + 2.7, 0, key=s.key)
    s.put(crate, -0.9, -L / 2 + 1.6, 1.5, key=s.key, hexa='#7c6a4c')
    s.inst('sacks', -2.7, -L / 2 + 1.9, 0.6)
    s.inst('log_pile', 3.3, -L / 2 - 1.3, 0.2)
    s.inst('fork', -0.7, 5.2, 1.0)
    s.inst('barrel', 2.9, L / 2 - 1.5, 0.3)
    s.inst('yt_bath_tub', -2.7, L / 2 - 1.3, 1.57)
    s.strip([(0.0, L / 2 + 0.5), (0.3, L / 2 + 5), (2.0, L / 2 + 10)], 0.6, MUD, '#54483a', 0.03)
    for z in (-9, -3, 3, 9):
        s.free(5.0, 0, z)


def lookout(g, legs=6, key='tower'):
    """A lookout tower of timber as they stand over the lakes: the stairs wind round a shaft, 11 steps of 17 cm on each side; a deck with a roof."""
    H, C, W, rise, n = 2.35, 1.05, 0.95, 0.17, 10                    # half the side, the corner landings, the width of the stairs
    wood, dark = (0.80, 0.74, 0.66), (0.58, 0.52, 0.46)
    top = legs * (n + 1) * rise
    run = (2 * H - 2 * C) / n
    for sx in (-1, 1):
        for sz in (-1, 1):
            g.box(sx * H - 0.11, -0.7, sz * H - 0.11, sx * H + 0.11, top + 2.3, sz * H + 0.11, WOOD, vary(dark, sx, sz), skip='y')
            i = H - C - 0.07
            g.box(sx * i - 0.08, -0.7, sz * i - 0.08, sx * i + 0.08, top - 0.03, sz * i + 0.08, WOOD, vary(dark, sx, sz, 1), skip='y')
            g.hit(sx * H - 0.12, 0, sz * H - 0.12, sx * H + 0.12, top + 2.3, sz * H + 0.12)
            g.hit(sx * i - 0.09, 0, sz * i - 0.09, sx * i + 0.09, top, sz * i + 0.09)
            g.box(sx * H - 0.3, -0.4, sz * H - 0.3, sx * H + 0.3, 0.06, sz * H + 0.3, CONCRETE, (0.9, 0.9, 0.88), skip='y')
    for k in range(legs):                                             # leg k goes along side k (0: z = +H from left to right, then round)
        y0 = k * (n + 1) * rise
        b = Kit()                                                     # in the frame of the side: a = along, b = H (outside) to H - W
        b.box(-H + 0.12, y0 - 0.05, H - C, -H + C, y0, H - 0.12, WOOD, vary(wood, k, 'l')) if k else None
        b.hit(-H, y0 - 0.15, H - C - 0.02, -H + C, y0, H)
        for q in range(n):
            y, a = y0 + (q + 1) * rise, -H + C + q * run
            b.box(a - 0.02, y - 0.045, H - W, a + run + 0.01, y, H - 0.10, WOOD, vary(wood, k, q, by=0.2))
            b.hit(a - 0.01, y - 0.17, H - W, a + run + 0.01, y, H)
        for z in (H - W + 0.02, H - 0.13):                            # the strings
            b.beam((-H + C - 0.1, y0 - 0.04, z), (H - C + 0.06, y0 + (n + 1) * rise - 0.14, z), 0.05, 0.20, WOOD, dark)
        for z, e in ((H - 0.045, 0.0), ):                             # the rail outside
            for up in (0.55, 0.98):
                b.beam((-H + 0.1, y0 + up, z), (-H + C, y0 + up, z), 0.045, 0.09, WOOD, vary(wood, k, up))
                b.beam((-H + C, y0 + up, z), (H - C + 0.1, y0 + up + (n + 1) * rise, z), 0.045, 0.09, WOOD, vary(wood, k, up, 1))
            for q in range(0, n, 3):
                b.hit(-H + C + q * run, y0 + q * rise, H - 0.06, -H + C + min(n, q + 3) * run + 0.1, y0 + q * rise + 1.35, H)
            b.hit(-H, y0, H - 0.06, -H + C, y0 + 1.0, H)
        for up in (0.55, 0.98):                                        # and at the corner, on its other outer side
            if k:
                b.beam((-H + 0.045, y0 + up, H - C), (-H + 0.045, y0 + up, H - 0.1), 0.045, 0.09, WOOD, vary(wood, k, up, 2))
        if k:
            b.hit(-H, y0, H - C, -H + 0.06, y0 + 1.0, H)
        b.beam((-H, y0 + 1.75, H - C - 0.20), (H, y0 + 1.75, H - C - 0.20), 0.07, 0.14, WOOD, dark)
        b.beam((-H + 0.1, y0 + 0.1, -H + C + 0.35), (H - 0.1, y0 + 1.7, -H + C + 0.35), 0.05, 0.10, WOOD, vary(dark, k)) if k % 2 else None
        g.add(b, yaw=math.pi / 2 * k)
    last = math.pi / 2 * (legs - 1)                                   # the deck leaves the strip over the last stairs open
    d = Kit()
    m = 17
    for q in range(m):
        z = -H + 0.13 + q * (2 * H - W - 0.15) / m
        d.box(-H + 0.12, top - 0.05, z, H - 0.12, top, z + (2 * H - W - 0.15) / m - 0.02, WOOD, vary(wood, 'deck', q, by=0.2))
    d.box(H - C, top - 0.05, H - W - 0.02, H - 0.12, top - 0.004, H - 0.12, WOOD, vary(wood, 'deck', 99))
    d.hit(-H, top - 0.17, -H, H, top, H - W - 0.01)
    d.hit(H - C - 0.01, top - 0.17, H - W - 0.02, H, top, H)
    for (x0, z0), (x1, z1) in (((-H, -H), (H, -H)), ((-H, -H), (-H, H)), ((H, -H), (H, H)), ((-H, H), (H, H)), ((-H, H - W - 0.05), (H - C - 0.05, H - W - 0.05))):
        for up in (0.35, 0.70, 1.05):
            d.beam((x0, top + up, z0), (x1, top + up, z1), 0.045, 0.10, WOOD, vary(wood, x0, z1, up))
        d.hit(min(x0, x1) - 0.03, top, min(z0, z1) - 0.03, max(x0, x1) + 0.03, top + 1.1, max(z0, z1) + 0.03)
    g.add(d, yaw=last)
    e = H + 0.55
    for k in range(4):                                                # the roof
        b = Kit()
        b.sheet([(-e, top + 2.2, e), (e, top + 2.2, e), (0, top + 3.5, 0)], SHEET, vary(paint('#5d5048', SHEET), k), t=0.03)
        b.beam((-H, top + 2.25, H), (H, top + 2.25, H), 0.10, 0.14, WOOD, dark)
        g.add(b, yaw=math.pi / 2 * k)


def scene_lookout(s):
    """The lookout tower over the fields: who sat up here saw the city burn. Water, a mattress and a chair are still on the deck."""
    H, top = 2.35, 6 * 11 * 0.17
    s.put(lookout, 0, 0, r=2.3, dy=0.06)
    b = min(s.h(2.3 * math.cos(1.5708 * q), 2.3 * math.sin(1.5708 * q)) for q in range(4)) + 0.06
    s.put(mattress, -0.9, 0.6, 0.0, key=s.key, y=b + top + 0.005)
    s.put(crate, 0.9, 0.8, 0.3, key=s.key, y=b + top + 0.003, L=0.6, H=0.3, W=0.4)
    s.put(bundle, -1.5, -0.6, 0.0, key=s.key, y=b + top + 0.01)
    s.put(papers, 5.0, 3.2, 0.5, key=s.key, W=1.3, H=0.9)
    s.inst('yt_table', -5.2, 1.6, 0.4)
    s.inst('campfire', -3.6, 5.0, 0.0)
    sandbags(s.g, [(1.2, 3.9), (4.2, 3.7)], 5, s.key, s.h)
    s.patch(-0.6, 1.4, 5.6, 5.0, 0, DIRT, '#6b5c42', 0.03)
    s.strip([(0, 6), (1.2, 11), (4, 17)], 0.5, DIRT, '#6b5c42', 0.03)
    s.free(6.5, -0.5, 1)


def hoist(g):
    """Three poles with a chain, an engine of a Zhiguli on it."""
    for k in range(3):
        a = 2.094 * k + 0.3
        g.rod((1.15 * math.cos(a), -0.1, 1.15 * math.sin(a)), (0.05 * math.cos(a), 2.6, 0.05 * math.sin(a)), 0.045, WOOD, vary((0.8, 0.74, 0.66), k), 6)
        g.hit(1.0 * math.cos(a) - 0.06, 0, 1.0 * math.sin(a) - 0.06, 1.0 * math.cos(a) + 0.06, 1.2, 1.0 * math.sin(a) + 0.06)
    g.rod((0, 2.5, 0), (0, 1.25, 0), 0.014, METAL, paint('#3a3c3d'), 4, cap=False)
    g.box(-0.30, 0.72, -0.17, 0.26, 1.10, 0.17, RUST, (1.4, 1.3, 1.3))
    g.box(-0.24, 1.09, -0.10, 0.20, 1.26, 0.13, METAL, paint('#5f6466'), skip='y')
    g.box(0.25, 0.80, -0.13, 0.52, 1.04, 0.13, METAL, paint('#7d8183'), skip='x')
    g.wheel(-0.33, 0.90, -0.02, 0.02, 0.12, METAL, paint('#4a4d4e'), 10)
    g.hit(-0.35, 0.6, -0.2, 0.5, 1.3, 0.2)


def bench_vice(g):
    """A workbench with a vice, tools and a lamp of a car on it."""
    for x in (-0.8, 0.8):
        for z in (-0.25, 0.25):
            g.box(x - 0.04, -0.1, z - 0.04, x + 0.04, 0.80, z + 0.04, WOOD, (0.7, 0.66, 0.6), skip='y')
    for k in range(3):
        g.box(-0.95, 0.795, -0.33 + 0.22 * k, 0.95, 0.845, -0.12 + 0.22 * k, WOOD, vary((0.72, 0.66, 0.58), k))
    g.box(-0.85, 0.20, -0.27, 0.85, 0.23, 0.27, WOOD, (0.68, 0.62, 0.55))
    b = paint('#2f4a63')
    g.box(0.52, 0.84, -0.02, 0.72, 0.98, 0.16, METAL, b, skip='y')
    g.box(0.50, 0.975, 0.02, 0.74, 1.06, 0.07, METAL, vary(b, 1))
    g.box(0.50, 0.975, 0.11, 0.74, 1.06, 0.155, METAL, vary(b, 2))
    g.rod((0.62, 0.95, 0.15), (0.62, 0.95, 0.36), 0.014, METAL, paint('#8d9292'), 5)
    for k, (x, z, a) in enumerate(((-0.6, 0.1, 0.3), (-0.35, -0.1, 1.1), (-0.1, 0.12, -0.4))):
        g.rod((x - 0.12 * math.cos(a), 0.858, z - 0.12 * math.sin(a)), (x + 0.12 * math.cos(a), 0.858, z + 0.12 * math.sin(a)), 0.011, METAL, vary(paint('#8d9292'), k), 5)
    g.tube(-0.70, -0.15, 0.84, 1.0, 0.07, 0.07, METAL, paint('#8a3b2c'), n=9)
    for k in range(3):
        g.box(-0.55 + 0.42 * k, 0.228, -0.16, -0.25 + 0.42 * k, 0.42, 0.14, METAL, vary(paint(('#5a5f4a', '#6b6f72', '#7a5a3a')[k]), k), skip='y')
    g.hit(-0.95, 0, -0.34, 0.95, 0.85, 0.34)


def car_seat(g, key):
    t = paint(('#3a2f2a', '#2c3440')[int(2 * h01(key))], CANVAS)
    g.box(-0.27, 0.0, -0.05, 0.27, 0.20, 0.47, CANVAS, t, skip='y')
    b = Kit()
    b.box(-0.26, 0.0, -0.07, 0.26, 0.62, 0.07, CANVAS, vary(t, 1))
    b.box(-0.14, 0.61, -0.05, 0.14, 0.78, 0.05, CANVAS, vary(t, 2), skip='y')
    g.add(b, 0, 0.14, -0.05, pitch=-0.28)
    g.hit(-0.27, 0, -0.1, 0.27, 0.22, 0.47)


def scene_garages(s):
    """The lanes between the rows of garages: oil, an engine on three poles, a bench, seats round a barrel where men sat each evening.
    `lanes` [x], `half` their half length, `link` a way to the road [[x, z], …] in the world."""
    H = s.row.get('half', 23.0)
    lanes = s.row.get('lanes', [0.0])
    for x in lanes:
        s.strip([(x, -H - 3), (x + 0.3, -H / 2), (x - 0.3, 0), (x + 0.2, H / 2), (x, H + 5)], 3.6, DIRT, '#5c5344', 0.03)
    if len(lanes) > 1:
        s.strip([(min(lanes) - 2, H + 4.2), (max(lanes) + 2, H + 4.2)], 2.2, DIRT, '#574e40', 0.045)
    if s.row.get('link'):
        a, b = math.cos(s.yaw), math.sin(s.yaw)
        P = [(a * (x - s.x) - b * (z - s.z), b * (x - s.x) + a * (z - s.z)) for x, z in s.row['link']]
        for o in (-0.85, 0.85):
            s.strip([(x + o, z + 0.3 * o) for x, z in P], 0.5, MUD, '#54483a', 0.055)
    for n, x in enumerate(lanes):
        r = lambda *k: h01(s.key, n, *k)
        m = 1 if r('side') < 0.5 else -1
        z = (r('z') - 0.5) * H
        s.put(hoist, x + m * 1.6, z, r('a') * 6, r=0.8)
        s.patch(x + m * 1.6, z, 1.1, 0.9, r('b') * 3, MUD, '#211d1a', 0.05)
        s.put(bench_vice, x - m * 2.6, z + 1.4, math.pi / 2 * m, r=0.4)
        for k in range(3):
            scrap_tyre(s.g, x + m * 2.9, s.h(x + m * 2.9, z - 3) + 0.19 * k - 0.02, z - 3 + 0.05 * k, (s.key, n, k))
        s.inst('barrel', x - m * 2.9, z - 2.3, r('bar') * 6)
        s.inst('yt_scrap', x + m * 2.6, z + 5.2, r('sc') * 6)
        s.put(lambda g: g.beam((-0.65, 0.03, 0), (0.65, 0.42, 0), 0.95, 0.03, METAL, paint(('#7a2a22', '#c9c2a8', '#2f4a6a')[n % 3])), x - m * 3.0, z + 4.4, 1.3 * m)      # a bonnet
        if n == len(lanes) // 2:
            q = -z / abs(z or 1) * H * 0.45
            s.inst('barrel', x, q, 1.0)
            for k in range(4):
                a = 1.5708 * k + 0.4
                if k < 2:
                    s.put(car_seat, x + 1.25 * math.sin(a), q + 1.25 * math.cos(a), a + math.pi, key=(s.key, k))
                else:
                    s.put(crate, x + 1.3 * math.sin(a), q + 1.3 * math.cos(a), a, key=(s.key, k), L=0.5, H=0.35, W=0.35, hexa='#7c6a4c')
            s.put(text_board, x + 2.6, H + 7.0, 0.1, text='GARĀŽAS', y=1.9, h=0.2)
        s.free(4.5, x, z)
        s.free(4.5, x, z + 8)
        s.free(4.5, x, z - 8)


def scene_farm(s):
    """The yard of a house that stands alone in the fields: what each such yard has (a well, wood, the dog's house, beds) and one sign of
    its last days. The front wall of the house is at z = -4. `L` = its length, `way` = the path to the road [[x, z], …] in the world."""
    L, r = s.row.get('L', 10.0), lambda *k: h01(s.key, *k)
    m = 1 if r('side') < 0.5 else -1
    gone, taken = [], list(s.c.keep.points)

    def free(x, z, d=1.2):
        p = np.array([s.world(x, z)])
        ok = not (s.c.keep.house(p, d)[0] or s.c.keep.road(p, 0.6)[0]) and all(math.hypot(p[0, 0] - a, p[0, 1] - b) > d + e for a, b, e in taken) and all(math.hypot(x - a, z - b) > d + e for a, b, e in gone)
        if ok:
            gone.append((x, z, d))
        return ok

    def inst(name, x, z, yaw=0.0, d=1.2, **kw):
        if free(x, z, d):
            s.inst(name, x, z, yaw, **kw)
            return True
    s.patch(0, -0.6, min(6.0, L / 2 + 0.6), 3.0, 0, DIRT, '#6b5b44', 0.03)
    gone.append((0.0, -2.0, 1.6))                                # the way to the door
    a, b = math.cos(s.yaw), math.sin(s.yaw)
    P = [(a * (x - s.x) - b * (z - s.z), b * (x - s.x) + a * (z - s.z)) for x, z in s.row.get('way') or ()]
    gone += [(x, z, 0.7) for x, z in (ds_dense(P, 1.0) if P else ())]
    inst('yt_well', m * (L / 2 + 2.5), 1.6, 0.4 * (r('w') - 0.5), 1.4)
    inst('yt_woodpile', -m * (L / 2 + 2.6), -1.2, 0.1, 1.7)
    inst('yt_dog_house', m * 3.4, -1.8, 0.5 * m, 1.0)
    inst('yt_bench', -m * 2.6, -2.9, 0.0, 0.9)
    inst('yt_clothes_line', -m * 5.4, 4.2, 0.2 * m, 2.4)
    extras = ['yt_scrap', 'yt_compost', 'yt_rabbit_hutch', 'yt_bath_tub', 'yt_table', 'yt_timber_pile', 'cart', 'yt_trailer', 'yt_concrete_rings', 'yt_grill']
    for k in range(4):
        name = extras[int((r('first') + 0.1 * k * 3) * len(extras)) % len(extras)]
        inst(name, m * (4.5 + 3.2 * k) * (1 if k % 2 else -1), 3.2 + 2.6 * (k // 2) + r(k, 'z'), 6.28 * r(k, 'yaw'), 1.9)
    inst('yt_outhouse', -m * (L / 2 + 6.5), 1.0, 1.571 * m, 1.2)
    bx = m * 3.2
    if free(bx, 9.5, 3.2):                                       # the beds
        s.patch(bx, 9.5, 3.9, 3.0, 0, DIRT, '#66573f', 0.03, square=0.85)
        for q in range(3):
            s.patch(bx, 7.6 + 1.9 * q, 3.2, 0.6, 0, DIRT, '#3b2e22', 0.075, square=0.8)
            for e in (-2.2, -0.7, 0.8, 2.3):
                s.inst(('yb_haulm', 'yb_cabbage', 'yb_stakes', 'yb_dill')[int(4 * r(q, 'bed'))], bx + e, 7.6 + 1.9 * q, e, dy=0.04)
        if r('crow') < 0.5:
            s.inst('scarecrow', bx, 11.6, 0.2)
    if r('hives') < 0.35:
        for k in range(4):
            inst('yt_beehive', -m * (7.0 + 1.6 * k), 8.0 + 0.5 * (k % 2), 0.1 * k, 0.7)
    end = r('end')
    if end < 0.3 and free(-m * 2.4, 7.6, 1.5):                   # two graves under the apple tree
        for k in range(2):
            s.put(grave, -m * (1.8 + 1.5 * k), 7.6, 0.1, key=(s.key, k), s=0.95)
        s.patch(-m * 2.5, 7.6, 2.1, 1.7, 0, DIRT, '#6a5a43', 0.03)
    elif end < 0.55 and free(1.0, 3.2, 1.3):                     # packed, never left
        for k in range(4):
            s.put(suitcase if k % 2 else bundle, 0.4 + 0.5 * k, 3.0 + 0.4 * (k % 2), 1.7 * k, key=(s.key, k))
        s.patch(1.0, 3.2, 1.6, 1.0, 0, DIRT, '#6b5b44', 0.03)
    elif end < 0.8:                                              # it was defended
        sandbags(s.g, [(-1.6, -0.2), (-0.9, 0.6), (1.4, 0.7)], 5, s.key, s.h)
        s.put(crate, 1.9, -0.6, 0.3, key=s.key, r=0.3)
    else:                                                        # a mattress was carried out and burnt
        s.put(mattress, 2.2 * m, 2.4, 0.6, key=s.key, dy=0.02)
        s.patch(2.2 * m, 2.4, 1.6, 1.3, 0, DIRT, '#1f1c1a', 0.03)
    for o in (-0.8, 0.8) if P else ():
        s.strip([(x + o * (0.5 if k == 0 else 1), z) for k, (x, z) in enumerate(P)], 0.42, DIRT, '#6b5b44', 0.03)
    s.free(4.0, 0, 0)
    s.free(3.5, bx, 9.5)


def stall(g, key, kind=0, hexa='#7a7f55'):
    """A stall of a door on two boxes under a tarpaulin; kind: 0 jars and food, 1 clothes and boots, 2 tools, radio, batteries."""
    for x in (-0.7, 0.7):
        b = Kit()
        crate(b, (key, x), L=0.5, H=0.62, W=0.55, hexa='#8a7a5c', lid=False)
        g.add(b, x, 0, 0)
    d = Kit()
    door_leaf(d, (key, 'door'))
    d.hits = []
    g.add(d, -1.0, 0.655, 0.0, math.pi / 2, pitch=1.5708)
    g.hit(-1.02, 0, -0.42, 1.02, 0.69, 0.42)
    y, r = 0.69, lambda *k: h01(key, *k)
    if kind == 0:
        for k in range(14):
            x, z = -0.85 + 0.13 * k + 0.03 * r(k), -0.18 + 0.30 * r(k, 'z')
            if k % 5 == 4:
                g.box(x - 0.05, y - 0.005, z - 0.04, x + 0.05, y + 0.07, z + 0.04, METAL, paint('#a9a9a4'), skip='y')
            else:
                c = paint(('#6b7a3a', '#8a2f22', '#a07a2e', '#5a3030')[int(4 * r(k, 'c'))])
                g.tube(x, z, y - 0.005, y + 0.15, 0.045, 0.045, METAL, c, n=8, cap=False)
                g.tube(x, z, y + 0.15, y + 0.17, 0.035, 0.035, METAL, paint('#b8b4a4'), n=8)
    elif kind == 1:
        for k in range(5):
            b = Kit()
            bag(b, 0, 0, 0, 0, (key, k), 0.38, 0.07 + 0.05 * r(k), 0.30, ('#5b4a5e', '#6a6f5a', '#7c5345', '#4a5560', '#8d8676')[k])
            g.add(b, -0.78 + 0.36 * k, y - 0.005, 0.02 * k, 0.3 * (r(k, 'y') - 0.5))
        for k in range(3):                                     # boots before the stall
            for q in (-0.06, 0.06):
                x = -0.5 + 0.45 * k + q
                g.box(x - 0.045, 0, 0.52, x + 0.045, 0.09, 0.78, METAL, paint('#2a211b'), skip='y')
                g.box(x - 0.045, 0.085, 0.52, x + 0.045, 0.30, 0.64, METAL, paint('#2f251e'), skip='y')
    else:
        g.box(-0.85, y - 0.005, -0.15, -0.45, y + 0.24, 0.05, METAL, paint('#5a3b2a'), skip='y')                # a radio
        g.box(-0.82, y + 0.05, 0.048, -0.62, y + 0.20, 0.058, METAL, paint('#a89a6a'), skip='z')
        g.rod((-0.5, y + 0.23, -0.1), (-0.35, y + 0.75, -0.12), 0.005, METAL, paint('#b0b4b4'), 4)
        for k in range(8):
            g.box(-0.25 + 0.07 * k, y - 0.005, -0.1, -0.20 + 0.07 * k, y + 0.06, 0.0, METAL, paint(('#a9852e', '#2b2d2c')[k % 2]), skip='y')
        for k in range(4):
            a = 0.3 + 0.5 * r(k)
            x = -0.15 + 0.28 * k
            g.rod((x - 0.1 * math.cos(a), y + 0.012, 0.2 - 0.1 * math.sin(a)), (x + 0.1 * math.cos(a), y + 0.012, 0.2 + 0.1 * math.sin(a)), 0.012, METAL, vary(paint('#8d9292'), k), 5)
        g.box(0.62, y - 0.005, -0.18, 0.9, y + 0.16, 0.12, METAL, paint('#4d5138'), skip='y')
    t = paint(hexa, CANVAS)
    for x in (-1.15, 1.15):
        for z, h in ((-0.75, 1.95), (0.75, 2.2)):
            g.rod((x, -0.2, z), (x * 1.01, h, z), 0.022, WOOD, (0.85, 0.8, 0.72), 5)
            g.hit(x - 0.04, 0, z - 0.04, x + 0.04, h, z + 0.04)
    for k in range(4):
        x0, x1 = -1.3 + 0.65 * k, -0.65 + 0.65 * k
        s0, s1 = (0.10 * math.sin(math.pi * q / 4) for q in (k, k + 1))
        g.sheet([(x0, 2.22 - s0, 0.95), (x1, 2.22 - s1, 0.95), (x1, 1.96 - s1, -0.9), (x0, 1.96 - s0, -0.9)], CANVAS, vary(t, key, k))


def scene_barter(s):
    """The place where the street trades since money is worth nothing: three stalls, a drum with a fire, benches, a board with what is wanted."""
    for k, (x, z, yw, c) in enumerate(((-3.4, 0.2, 0.35, '#4d6b7a'), (0.0, -1.3, 0.0, '#7a7f55'), (3.4, 0.0, -0.4, '#8a5a3a'))):
        s.put(stall, x, z, yw, key=(s.key, k), kind=k, hexa=c, r=0.5)
    s.inst('barrel', 0.4, 2.6, 0.5)
    s.inst('yt_bench', -2.0, 3.6, 2.7)
    s.inst('yt_bench', 2.6, 3.7, -2.7)
    s.put(papers, -5.6, 2.2, 0.8, key=s.key, W=1.3, H=0.9)
    s.put(text_board, 0.0, -2.6, 0.0, text='MAIŅA', y=2.65, h=0.26)
    s.put(barrow, 5.2, 2.4, 2.2, key=s.key)
    s.inst('sacks', -4.9, -1.2, 0.6)
    s.put(crate, 1.9, -2.2, 0.2, key=(s.key, 7), hexa='#7c6a4c')
    s.patch(0, 0.8, 6.2, 3.9, 0, DIRT, '#6b5b44', 0.03)
    s.free(5.5, 0, 0.5)


SCENES = {k[6:]: v for k, v in list(globals().items()) if k.startswith('scene_')}


def rows():
    return json.load(open(DATA, encoding='utf-8')).get('free') or [] if os.path.exists(DATA) else []


def build(c):
    """The scenes of a tile. c: tile, F (the ground), keep, inst, trees, clear, deco, col (blender/detail_drone.py)."""
    town = ds.Town.get()['tiles'] if 'tiles' in ds.Town.get() else dict(x0=-4352, z0=-2304, size=256)
    for row in rows():
        if (int((row['x'] - town['x0']) // town['size']), int((row['z'] - town['z0']) // town['size'])) != tuple(c.tile):
            continue
        s = Scene(c, row)
        SCENES[row['scene']](s)
        n, box = s.done()
        print(f"drone mid: {row['scene']} at {row['x']}, {row['z']}: {n} triangles, {box}")
