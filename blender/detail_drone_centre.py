"""The scenes of the zone Centre (tiles i = 14 to 16) after the outbreak, late October 2011: what the people, the residents'
guard and the army left between the houses, at the ponds and on the fields. PARTS = {name: build(g)}: direct geometry of the
tile (detail_drone.py), not instanced parts; frame of a part: y up, the origin on the ground, the front looks to +z;
g = detail_street.Shape. COL = the boxes that stop a player, RADIUS = the free ground that a part needs.
The places are in data/detail/drone/centre.json. Nothing here carries a real name, maker or number.
"""
import math

import numpy as np

import drone_an2
from detail_field_props import BRICK, CONCRETE, DARK, GREY, HAY, METAL, MESH, OLD, RUST, WIRE, WOOD, _mound, h01, lin, shade
from detail_yard_props import BLACK, STEEL, WHITE, ZINC, boards, gable

LOG, SHEET, CLOTH = 'k16_dt_ex_log', 'k16_dt_ex_roof_metal', 'k16_dt_ex_plaster'
OLIVE, KHAKI, SAND = lin('#4d5236'), lin('#77704f'), lin('#8d8468')
RED, CREAM, BLUE = lin('#8a2a22'), lin('#d8d0b8'), lin('#3a6488')
TAU = 2 * math.pi


def lathe(g, prof, mat, tint, n=12, x=0.0, z=0.0, key='l', by=0.06):
    """A body of revolution round the upright axis: prof = [(radius, height)] from the bottom to the top."""
    P = lambda r, y, q: (x + r * math.cos(TAU * q / n), y, z - r * math.sin(TAU * q / n))
    for k, ((r0, y0), (r1, y1)) in enumerate(zip(prof, prof[1:])):
        for q in range(n):
            f = [P(r0, y0, q), P(r0, y0, q + 1), P(r1, y1, q + 1), P(r1, y1, q)]
            if r0 < 1e-6:
                f = f[1:]
            elif r1 < 1e-6:
                f = f[:3]
            g.quad(f, mat, shade(tint, key, k, q, by=by))


def cloth(g, P, mat, tint, key, by=0.07):
    """A cloth over a net of points P[row][column]."""
    for r, (a, b) in enumerate(zip(P, P[1:])):
        for q in range(len(a) - 1):
            g.quad([a[q], a[q + 1], b[q + 1]], mat, shade(tint, key, r, q, by=by))
            g.quad([a[q], b[q + 1], b[q]], mat, shade(tint, key, r, q, 1, by=by))


def plank(g, a, b, w, t, tint, mat=WOOD, flat=True):
    """A board from a to b: w across, t thick; flat: its wide side looks up."""
    A, B = np.asarray(a, float), np.asarray(b, float)
    d = (B - A) / np.linalg.norm(B - A)
    s = np.cross(d, (0.0, 1.0, 0.0)) if abs(d[1]) < 0.95 else np.array((1.0, 0.0, 0.0))
    s /= np.linalg.norm(s)
    u = np.cross(s, d)
    if not flat:
        s, u = u, -s
    c = lambda p, i, j: tuple(p + s * i * w / 2 + u * j * t / 2)
    q = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for (i, j), (k, m) in zip(q, q[1:] + q[:1]):
        g.quad([c(A, i, j), c(A, k, m), c(B, k, m), c(B, i, j)][::-1], mat, tint)
    g.quad([c(A, i, j) for i, j in q], mat, shade(tint, a, by=0.1))
    g.quad([c(B, i, j) for i, j in q][::-1], mat, shade(tint, b, by=0.1))


def can(g, x, z, yaw, tint, y=0.0):
    """A canister of 20 l."""
    at = (x, y, z, yaw)
    g.box(-0.17, 0.0, -0.08, 0.17, 0.42, 0.08, METAL, tint, at=at, skip='y')
    g.box(-0.13, 0.42, -0.016, 0.06, 0.47, 0.016, METAL, shade(tint, 'h'), at=at, skip='y')
    g.box(0.09, 0.42, -0.03, 0.15, 0.475, 0.03, METAL, STEEL, at=at, skip='y')


def crate(g, x, z, yaw, L=0.8, W=0.5, H=0.4, tint=OLIVE, y=0.0, lid=True):
    """A box of boards with two battens on its sides; without the lid it is open."""
    at = (x, y, z, yaw)
    g.box(-L / 2, 0.02, -W / 2, L / 2, H, W / 2, WOOD, tint, at=at, skip='y' if lid else 'yY')
    if not lid:
        g.box(-L / 2 + 0.02, 0.05, -W / 2 + 0.02, L / 2 - 0.02, 0.06, W / 2 - 0.02, WOOD, shade(DARK, 'in'), at=at, skip='yxXzZ')
        plank(g, *(_at(at, p) for p in ((L / 2 + 0.25, 0.03, -W / 2), (L / 2 + 0.05, H * 0.9, W / 2))), 0.45, 0.02, shade(tint, 'lid'))
    for sx in (-0.33, 0.33):
        for sz in (-1, 1):
            a, b = sorted((sz * (W / 2 - 0.012), sz * (W / 2 + 0.022)))
            g.box(sx * L - 0.035, 0.0, a, sx * L + 0.035, H - 0.02, b, WOOD, shade(tint, sx, sz, by=0.12), at=at, skip='y')


def _at(at, p):
    c, s = math.cos(at[3]), math.sin(at[3])
    return at[0] + c * p[0] + s * p[2], at[1] + p[1], at[2] - s * p[0] + c * p[2]


def plate(g, text, y, h, z):
    """Words on a board: the letters of the street name plates."""
    import detail_things
    detail_things._name_plate(g, text, y, h, z=z)


# ------------------------------------------------------------------------- the land and its old things

def crucifix(g):
    """A roadside cross of Latgale: 4.4 m of oak with a small tin roof and the figure, a picket fence round it, flowers, candles."""
    g.box(-0.095, -0.5, -0.095, 0.095, 4.35, 0.095, WOOD, (0.50, 0.40, 0.32), skip='y')
    g.box(-1.0, 3.02, -0.075, 1.0, 3.19, 0.075, WOOD, (0.48, 0.39, 0.31))
    for sg in (-1, 1):
        g.quad([(0, 4.62, 0.36), (sg * 0.72, 4.02, 0.36), (sg * 0.72, 4.02, -0.22), (0, 4.62, -0.22)], SHEET, (0.55, 0.30, 0.26))
        g.quad([(0, 4.585, 0.35), (sg * 0.70, 4.0, 0.35), (sg * 0.70, 4.0, -0.21), (0, 4.585, -0.21)], WOOD, DARK)
        g.rod((sg * 0.08, 3.62, 0), (sg * 0.56, 4.1, 0), 0.03, WOOD, DARK, 4)
        g.rod((sg * 0.07, 2.95, 0.13), (sg * 0.62, 3.20, 0.11), 0.026, METAL, (0.80, 0.80, 0.76), 6)          # the arms of the figure
    lathe(g, [(0.0, 2.02), (0.035, 2.05), (0.05, 2.35), (0.085, 2.50), (0.075, 2.66), (0.10, 2.90), (0.05, 3.00), (0.035, 3.03), (0.07, 3.08), (0.078, 3.16), (0.0, 3.26)], METAL, (0.80, 0.80, 0.76), 8, 0.0, 0.155, 'f')
    g.box(-0.16, 3.42, 0.096, 0.16, 3.56, 0.12, METAL, CREAM, skip='z')
    a = 1.15
    for k in range(4):
        c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[k]
        P = lambda u, v: (c * u + s * v, -s * u + c * v)
        for h in (0.32, 0.74):
            (x0, z0), (x1, z1) = P(0.02 - a, a - 0.03), P(a - 0.02, a - 0.03)
            if k or h:
                plank(g, (x0, h + 0.009 * k, z0), (x1, h + 0.009 * k, z1), 0.05, 0.03, (0.72, 0.73, 0.72), flat=False)
        for q in range(14):
            u = -a + 0.10 + q * (2 * a - 0.2) / 13
            if k == 0 and q in (6, 7):
                continue
            x, z = P(u, a + 0.005)
            y = 0.98 + 0.05 * (q % 2) - (0.3 if h01('cr', k, q) < 0.06 else 0)
            g.box(-0.035, 0.05, -0.011, 0.035, y, 0.011, WOOD, shade((0.80, 0.82, 0.82), 'cr', k, q, by=0.10), at=(x, 0, z, k * math.pi / 2), skip='y')
        x, z = P(-a, a - 0.045)
        g.box(-0.052, -0.3, -0.052, 0.052, 1.08, 0.052, WOOD, (0.66, 0.67, 0.66), at=(x, 0, z, 0), skip='y')
    # a wreath at the foot, bunches, glasses of candles
    for q in range(12):
        t = TAU * q / 12
        g.rod((0.26 * math.cos(t), 0.55 + 0.26 * math.sin(t), 0.125), (0.26 * math.cos(t + 0.55), 0.55 + 0.26 * math.sin(t + 0.55), 0.14), 0.045, HAY, shade((0.30, 0.55, 0.25), q), 5)
        if q % 2:
            g.box(-0.035, -0.035, 0, 0.035, 0.035, 0.03, METAL, (RED, CREAM, lin('#c8953a'))[q // 2 % 3], at=(0.27 * math.cos(t), 0.55 + 0.27 * math.sin(t), 0.17, 0), skip='z')
    for q in range(9):
        x, z = -0.75 + 0.19 * q, 0.42 + 0.22 * h01('c', q)
        g.tube(x, z, 0.0, 0.13 + 0.05 * h01('ch', q), 0.032, 0.036, METAL, (0.55, 0.05, 0.04) if q % 3 else (0.8, 0.75, 0.6), 7)
    for q in range(5):
        x, z = -0.5 + 0.27 * q, 0.84
        for k in range(4):
            e = (x + 0.14 * (h01(q, k) - 0.5), 0.25 + 0.016 * k + 0.012 * h01(q, k, 1), z + 0.14 * (h01(q, k, 2) - 0.5))
            g.rod((x + 0.012 * (k - 1.5), 0.0, z), e, 0.006 + 0.0012 * k, HAY, (0.3, 0.5, 0.25), 3 + k, cap=False)
            lathe(g, [(0.0, e[1] - 0.01), (0.034 + 0.005 * k, e[1] + 0.015), (0.0, e[1] + 0.03 + 0.006 * k)], METAL, ((0.75, 0.72, 0.62), (0.55, 0.12, 0.30), (0.80, 0.50, 0.08))[q % 3], 6, e[0], e[2], (q, k))


def stork_nest(g):
    """A pole with an old cart wheel for the storks; they left in August."""
    H = 8.6
    g.tube(0, 0, -0.6, H, 0.15, 0.10, WOOD, (0.55, 0.50, 0.44), 9)
    for k in range(4):
        t = k * math.pi / 2 + 0.3
        g.rod((0.09 * math.cos(t), H - 0.95, 0.09 * math.sin(t)), (0.55 * math.cos(t), H - 0.02, 0.55 * math.sin(t)), 0.03, WOOD, DARK, 5)
    n = 14
    for q in range(n):
        a, b = TAU * q / n, TAU * (q + 1) / n
        p = lambda t, r, y: (r * math.cos(t), y, r * math.sin(t))
        g.rod(p(a, 0.70, H + 0.02), p(b, 0.70, H + 0.02), 0.035, WOOD, DARK, 4, cap=False)
        if q % 2:
            g.rod((0, H + 0.02, 0), p(a, 0.70, H + 0.02), 0.022, WOOD, DARK, 4, cap=False)
    lathe(g, [(0.50, H + 0.06), (0.78, H + 0.20), (0.84, H + 0.52), (0.60, H + 0.66), (0.0, H + 0.56)], HAY, (0.55, 0.45, 0.36), 13, key='nest', by=0.25)
    for q in range(58):
        t, r, y = TAU * h01('n', q), 0.66 + 0.18 * h01('n', q, 1), H + 0.12 + 0.52 * h01('n', q, 2)
        d, u = 1.2 + 1.0 * h01('n', q, 3), 0.28 + 0.34 * h01('n', q, 4)
        c, s = math.cos(t), math.sin(t)
        f = lambda k: (r * c + k * u * math.cos(t + d), y + k * 0.14 * (h01('n', q, 5) - 0.5), r * s + k * u * math.sin(t + d))
        g.rod(f(-1), f(1), 0.011 + 0.0006 * (q % 6), WOOD, shade(DARK, 'n', q, by=0.4), 3)
    for q in range(6):
        t = TAU * q / 6 + 0.4
        g.quad([(0.108 * math.cos(t) + 0.0, H - 0.4 - 0.5 * h01(q), 0.108 * math.sin(t)), (0.112 * math.cos(t + 0.35), H - 0.6, 0.112 * math.sin(t + 0.35)), (0.112 * math.cos(t + 0.3), H - 0.1, 0.112 * math.sin(t + 0.3)), (0.108 * math.cos(t), H - 0.1, 0.108 * math.sin(t))][::-1],
               CONCRETE, (1.0, 1.0, 0.95))


def well_sweep(g):
    """A farm well with a sweep: a log crib, the forked post, the long beam with a stone at its end, a bucket on the pole."""
    for k in range(5):
        for sg in (-1, 1):
            y = 0.06 + 0.185 * k
            g.rod((-0.72, y, sg * 0.56), (0.72, y, sg * 0.56), 0.096, LOG, shade((0.36, 0.31, 0.26), k, sg), 7)
            g.rod((sg * 0.56, y + 0.092, -0.72), (sg * 0.56, y + 0.092, 0.72), 0.096, LOG, shade((0.36, 0.31, 0.26), k, sg, 1), 7)
    g.quad([(-0.5, 0.30, -0.5), (0.5, 0.30, -0.5), (0.5, 0.30, 0.5), (-0.5, 0.30, 0.5)], METAL, (0.03, 0.035, 0.04))
    px, H = 3.0, 3.9
    g.rod((px, -0.6, 0), (px, H - 0.5, 0), 0.14, LOG, (0.33, 0.29, 0.24), 8)
    for sg in (-1, 1):
        g.rod((px, H - 0.6, sg * 0.05), (px, H + 0.3, sg * 0.24), 0.075, LOG, (0.33, 0.29, 0.24), 6)
    g.rod((px, H - 0.02, -0.28), (px, H - 0.02, 0.28), 0.025, RUST, WHITE, 6)
    tip, end = np.array((0.0, 5.75, 0.0)), np.array((px + 2.7, H - 1.62, 0.0))
    mid = np.array((px, H + 0.10, 0.0))
    g.rod(tuple(end), tuple(mid), 0.105, LOG, (0.38, 0.33, 0.28), 7)
    g.rod(tuple(mid), tuple(tip), 0.085, LOG, (0.38, 0.33, 0.28), 7)
    lathe(g, [(0.0, end[1] - 0.72), (0.22, end[1] - 0.62), (0.27, end[1] - 0.38), (0.16, end[1] - 0.2), (0.0, end[1] - 0.16)], CONCRETE, (0.62, 0.60, 0.57), 8, end[0] - 0.2, 0, 'st', 0.2)
    for sg in (-1, 1):
        g.rod((end[0] - 0.2, end[1] - 0.6, sg * 0.18), (end[0] - 0.2, end[1] + 0.14, sg * 0.09), 0.012, RUST, WHITE, 4)
    g.rod((0, 5.7, 0), (0.05, 1.55, 0.1), 0.022, WOOD, OLD, 5)
    g.tube(0.05, 0.1, 1.05, 1.36, 0.105, 0.14, METAL, ZINC, 10, cap=False)
    g.quad([(0.05 + 0.12 * math.cos(TAU * q / 10), 1.16, 0.1 - 0.12 * math.sin(TAU * q / 10)) for q in range(10)], METAL, (0.20, 0.22, 0.24))
    for sg in (-1, 1):
        g.rod((0.05 + sg * 0.135, 1.35, 0.1), (0.05, 1.58, 0.1), 0.006, WIRE, STEEL, 3)
    plank(g, (-0.95, 0.44, 1.05), (0.75, 0.44, 1.05), 0.26, 0.05, OLD)
    for x in (-0.7, 0.5):
        g.box(x - 0.05, -0.1, 0.95, x + 0.05, 0.414, 1.15, WOOD, DARK, skip='yY')


def water_tower(g):
    """The steel water tower of a farm: a pipe of 1.2 m, the tank of 3 m over it, a ladder in hoops. 15 m high."""
    grey, rust = (0.62, 0.66, 0.68), (0.95, 0.85, 0.78)
    g.tube(0, 0, -0.4, 0.28, 1.35, 1.25, CONCRETE, (0.62, 0.61, 0.58), 14)
    lathe(g, [(0.62, 0.28), (0.62, 3.2), (0.625, 3.24), (0.62, 3.28), (0.62, 6.4), (0.625, 6.44), (0.62, 6.48), (0.62, 9.1)], 'k16_dt_ex_metal', grey, 16, key='leg', by=0.05)
    lathe(g, [(0.62, 9.1), (1.5, 10.0), (1.5, 11.5), (1.51, 11.53), (1.5, 11.56), (1.5, 13.3), (0.35, 14.05), (0.35, 14.3), (0.0, 14.42)], 'k16_dt_ex_metal', grey, 18, key='tank', by=0.06)
    for q in range(9):                                            # rust that runs down from the seams
        t, w, d = TAU * h01('ru', q), 0.10 + 0.16 * h01('ru', q, 1), 0.7 + 1.5 * h01('ru', q, 2)
        r, y = (1.512, 13.25) if q % 3 else (1.512, 11.5)
        m = d / 2
        p = lambda a, yy: (r * math.cos(t + a), yy, -r * math.sin(t + a))
        g.quad([p(-w * 0.35, y - min(d, 1.4)), p(w * 0.35, y - min(d, 1.4)), p(w, y), p(-w, y)], RUST, rust)
    for k in range(3):                                            # the guy ropes
        t = TAU * k / 3 + 0.5
        g.rod((0.62 * math.cos(t), 8.9, 0.62 * math.sin(t)), (5.0 * math.cos(t), 0.12, 5.0 * math.sin(t)), 0.013, WIRE, STEEL, 4, cap=False)
        g.box(-0.3, -0.3, -0.3, 0.3, 0.16, 0.3, CONCRETE, GREY, at=(5.0 * math.cos(t), 0, 5.0 * math.sin(t), t), skip='y')
    L = lambda x, y, r: (x, y, r)
    path = [(0.80, 0.5), (0.80, 9.1), (1.68, 10.0), (1.68, 13.35)]
    for x in (-0.22, 0.22):
        for (r0, y0), (r1, y1) in zip(path, path[1:]):
            g.rod(L(x, y0, r0), L(x, y1, r1), 0.02, RUST, rust, 4, cap=False)
    for q in range(42):
        y = 0.7 + 0.30 * q
        r = np.interp(y, [p[1] for p in path], [p[0] for p in path])
        g.rod(L(-0.22, y, r), L(0.22, y, r), 0.011, RUST, rust, 3, cap=False)
    for q in range(10):
        y = 2.6 + q * 1.15
        r = float(np.interp(y, [p[1] for p in path], [p[0] for p in path]))
        H = [(0.34 * math.sin(a) * 1.0, y, r + 0.34 - 0.36 * math.cos(a)) for a in np.linspace(0.7, TAU - 0.7, 7)]
        for a, b in zip(H, H[1:]):
            g.rod(a, b, 0.010, RUST, rust, 3, cap=False)
    g.rod((0.95, 0.0, -0.95), (0.95, 1.1, -0.95), 0.06, RUST, rust, 7)
    g.rod((0.95, 1.05, -0.95), (0.42, 1.05, -0.42), 0.05, RUST, rust, 6)
    g.wheel(0.95, 1.1, -0.80, -0.77, 0.14, METAL, RED, 9)
    lathe(g, [(0.16, 14.42), (0.05, 14.5), (0.02, 15.1)], RUST, rust, 6)


def hay_rack(g):
    """A drying rack of Latgale: a comb of poles with the last hay of the year."""
    L = 5.2
    for q in range(4):
        x = -L / 2 + 0.25 + q * (L - 0.5) / 3
        for sg in (-1, 1):
            g.rod((x, -0.2, sg * 1.05), (x + 0.05 * sg, 2.45, -sg * 0.12), 0.045, WOOD, shade((0.48, 0.43, 0.37), q, sg), 5)
    for y, w in ((0.55, 0.80), (1.15, 0.55), (1.75, 0.30)):
        for sg in (-1, 1):
            g.rod((-L / 2, y, sg * (w + 0.055)), (L / 2, y + 0.05 * sg, sg * (w + 0.055)), 0.032, WOOD, shade(OLD, y, sg), 5)
    g.rod((-L / 2 - 0.2, 2.40, 0), (L / 2 + 0.2, 2.44, 0), 0.04, WOOD, OLD, 5)
    n = 13
    for sg in (-1, 1):                                            # the hay hangs over the poles in thick locks
        rows = []
        for y, z0 in ((2.62, 0.06), (2.05, 0.46), (1.35, 0.78), (0.55, 1.10)):
            rows.append([(-L / 2 + 0.3 + (L - 0.9) * q / n, y + 0.16 * (h01('hr', sg, y, q) - 0.5) - (0.25 * h01('hl', sg, q) if y < 1 else 0), sg * (z0 + 0.20 * h01('hz', sg, y, q))) for q in range(n + 1)])
        cloth(g, rows, HAY, (0.95, 0.86, 0.62), ('hay', sg), by=0.16)
    for x, k in ((-L / 2 + 0.3, 0), (L / 2 - 0.6, n)):            # the ends are closed
        pts = [(2.6, 0.0), (2.05, 0.5), (1.35, 0.85), (0.62, 1.12)]
        g.quad([(x, y, z) for y, z in pts] + [(x, y, -z) for y, z in pts[:0:-1]], HAY, (0.62, 0.55, 0.40))


def sauna(g):
    """A bath house of logs at the pond, 5.2 x 3.4 m: an open porch under the roof, the dressing room, the stove with its bench behind."""
    L, W, h, t, p = 5.2, 3.4, 2.15, 0.16, 1.3
    log, x0, x1 = (0.36, 0.28, 0.21), -L / 2 + p, L / 2
    g.box(-L / 2, -0.35, -W / 2, L / 2, 0.14, W / 2, WOOD, (0.52, 0.48, 0.42), skip='y')
    n, d = 10, h / 10

    def wall(a, b, gaps=()):
        """Rows of round logs from a to b; gaps: (from, to, low, high) along the wall."""
        A, B = np.array(a), np.array(b)
        ln = np.linalg.norm(B - A)
        u = (B - A) / ln
        for k in range(n):
            y = 0.14 + d * (k + 0.5)
            cuts = sorted((q0, q1) for q0, q1, lo, hi in gaps if lo < y < hi)
            s = -0.14
            for q0, q1 in cuts + [(ln + 0.14, None)]:
                if q0 - s > 0.05:
                    P, Q = A + u * s, A + u * q0
                    g.rod((P[0], y, P[1]), (Q[0], y, Q[1]), d * 0.52, LOG, shade(log, a, k, s, by=0.12), 7)
                s = q1
    zi = W / 2 - t / 2
    wall((x0, zi), (x1, zi), [(2.5, 3.1, 1.05, 1.6)])
    wall((x0, -zi), (x1, -zi))
    wall((x1 - t / 2, -zi), (x1 - t / 2, zi))
    wall((x0 + t / 2, -zi), (x0 + t / 2, zi), [(1.25, 2.1, 0.0, 1.9)])
    wall((0.7, -zi), (0.7, zi), [(0.45, 1.2, 0.0, 1.8)])
    for z, w in ((-0.37, 1), (0.48, 1)):                          # the door case and the open leaf
        g.box(x0 - 0.06, 0.14, z - 0.03, x0 + t + 0.06, 2.06, z + 0.03, WOOD, OLD, skip='y')
    for q in range(4):
        g.box(-0.80 + 0.2 * q, 0.18, -0.02, -0.604 + 0.2 * q, 2.0, 0.02, WOOD, shade((0.58, 0.46, 0.34), 'dl', q), at=(x0 - 0.10, 0, 0.56, 1.05))
    for x in (-L / 2 + 0.10,):
        for z in (-W / 2 + 0.10, W / 2 - 0.10):
            g.box(x - 0.07, 0.14, z - 0.07, x + 0.07, h + 0.12, z + 0.07, WOOD, DARK, skip='yY')
    g.box(-L / 2, h + 0.12, -W / 2, x0 + 0.1, h + 0.24, -W / 2 + 0.12, WOOD, DARK)
    g.box(-L / 2, h + 0.12, W / 2 - 0.12, x0 + 0.1, h + 0.24, W / 2, WOOD, DARK)
    gable(g, L, W, h + 0.16, h + 1.45, SHEET, (0.60, 0.62, 0.60), over=0.35, t=0.05)
    for x in (-L / 2 + 0.05, L / 2 - 0.05):                       # the gables of boards
        m = 12
        for q in range(m):
            a, b = -W / 2 + W * q / m, -W / 2 + W * (q + 1) / m - 0.006
            y = lambda z: h + 0.16 + 1.22 * (1 - abs(z) / (W / 2))
            pts = [(x, h + 0.14, a), (x, h + 0.14, b), (x, y(b), b)] + ([(x, y(0), 0)] if a < 0 < b else []) + [(x, y(a), a)]
            g.quad(pts, WOOD, shade((0.50, 0.44, 0.38), x, q, by=0.14))
    g.box(1.35, h - 0.3, -1.05, 1.80, h + 2.0, -0.60, BRICK, (0.9, 0.85, 0.8), skip='y')
    g.box(1.25, 0.14, -1.20, 1.95, 1.05, -0.35, BRICK, (0.95, 0.9, 0.85), skip='y')          # the stove
    g.box(1.235, 0.34, -0.95, 1.26, 0.66, -0.58, RUST, WHITE, skip='X')
    for q in range(16):
        g.box(-0.09, 0, -0.08, 0.09, 0.15, 0.08, CONCRETE, shade((0.30, 0.29, 0.28), 'hot', q, by=0.3), at=(1.40 + 0.14 * (q % 4), 1.02 + 0.006 * (q * 7 % 16), -1.05 + 0.18 * (q // 4), 6 * h01('s', q)), skip='y')
    for y, z, w in ((0.58, 0.72, 0.5), (1.02, 1.18, 0.55)):       # two steps of the bench
        for q in range(4):
            plank(g, (0.95, y, z + w * (q - 1.5) / 4), (L / 2 - t - 0.12, y, z + w * (q - 1.5) / 4), w / 4 - 0.015, 0.03, shade((0.72, 0.60, 0.46), y, q))
        for x in (1.1, 2.1):
            g.box(x - 0.03, 0.14, z - 0.05, x + 0.03, y - 0.016, z + 0.05, WOOD, OLD, skip='yY')
    plank(g, (x0 + 0.35, 0.56, 1.22), (0.5, 0.56, 1.22), 0.36, 0.04, OLD)
    plank(g, (-L / 2 + 0.25, 0.56, 1.28), (x0 - 0.15, 0.56, 1.28), 0.36, 0.04, OLD)
    for x in (x0 + 0.5, 0.35, -L / 2 + 0.35, x0 - 0.3):
        g.box(x - 0.03, 0.14, 1.10, x + 0.03, 0.54, 1.44, WOOD, DARK, skip='yY')
    for q in range(5):                                            # birch whisks on the porch wall
        z = -1.25 + 0.17 * q
        lathe(g, [(0.0, 1.05), (0.07, 1.12), (0.085, 1.35), (0.03, 1.55), (0.018, 1.78)], HAY, (0.45, 0.48, 0.25), 6, x0 - 0.20, z, ('wh', q), 0.2)
    g.tube(-L / 2 + 0.6, -1.1, 0.14, 0.74, 0.27, 0.30, WOOD, (0.55, 0.45, 0.35), 11, cap=False)
    g.quad([(-L / 2 + 0.6 + 0.28 * math.cos(TAU * q / 11), 0.62, -1.1 - 0.28 * math.sin(TAU * q / 11)) for q in range(11)], METAL, (0.05, 0.07, 0.08))
    g.box(-L / 2 - 0.75, -0.3, -0.5, -L / 2 - 0.01, 0.02, 0.6, CONCRETE, GREY, skip='y')


def jetty(g):
    """A washing and fishing pier of 7 m: it starts on the bank (z = 0) and goes over the water to +z."""
    for q in range(5):
        z = 0.3 + 1.6 * q
        for sg in (-1, 1):
            g.rod((sg * 0.62, -2.2, z), (sg * 0.60, 0.44 + (0.55 if q in (2, 4) else 0), z), 0.06, WOOD, shade(DARK, q, sg), 6)
        plank(g, (-0.72, 0.29, z), (0.72, 0.29, z), 0.10, 0.10, DARK)
    for q in range(33):
        if q in (11, 24):
            continue
        z = 0.06 + 0.205 * q
        plank(g, (-0.68 - 0.05 * h01('j', q), 0.37, z), (0.68 + 0.06 * h01('j', q, 1), 0.37, z), 0.19, 0.04, shade(OLD, 'j', q, by=0.22))
    plank(g, (0.60, 0.95, 3.3), (0.60, 0.97, 6.9), 0.08, 0.05, OLD, flat=False)
    plank(g, (-0.46, 0.80, 5.9), (-0.46, 0.80, 6.85), 0.30, 0.04, OLD)
    for z in (6.05, 6.7):
        g.box(-0.5, 0.39, z - 0.03, -0.42, 0.78, z + 0.03, WOOD, DARK, skip='yY')
    for x in (-0.18, 0.18):
        g.rod((x, -1.2, 6.95), (x, 0.95, 6.86), 0.02, METAL, STEEL, 5)
    for q in range(4):
        g.rod((-0.18, -0.6 + 0.3 * q, 6.93), (0.18, -0.6 + 0.3 * q, 6.93), 0.014, METAL, STEEL, 4)
    g.tube(0.38, 5.2, 0.39, 0.66, 0.12, 0.15, METAL, ZINC, 9, cap=False)
    g.rod((0.45, 0.42, 6.3), (1.5, 1.35, 8.4), 0.012, WOOD, (0.6, 0.45, 0.25), 4)


def changing_cabin(g):
    """The changing cabin of a Soviet bathing place: a spiral of painted sheets on pipes."""
    blue = (0.28, 0.45, 0.58)
    pts = [(-1.3, 0.9), (-1.3, -0.9), (1.3, -0.9), (1.3, 0.9), (-0.55, 0.9), (-0.55, -0.15), (0.55, -0.15)]
    for k, (x, z) in enumerate(pts):
        g.tube(x, z, -0.4, 1.92, 0.03, 0.03, METAL, CREAM, 7)
    for k, ((ax, az), (bx, bz)) in enumerate(zip(pts, pts[1:])):
        ln = math.hypot(bx - ax, bz - az)
        yaw = math.atan2(-(bz - az), bx - ax)
        g.box(0.035, 0.42, -0.006, ln - 0.035, 1.80, 0.006, 'k16_dt_ex_metal', shade(blue, 'cc', k, by=0.10), at=(ax, 0, az, yaw))
        g.box(0.036, 0.40, 0.012, ln - 0.036, 0.62, 0.02, RUST, (0.9, 0.8, 0.75), at=(ax, 0, az, yaw))
    plank(g, (-0.45, 0.48, -0.72), (1.15, 0.48, -0.72), 0.28, 0.04, OLD)
    for x in (-0.2, 0.9):
        g.box(x - 0.03, -0.1, -0.82, x + 0.03, 0.46, -0.62, WOOD, DARK, skip='yY')


def table_tennis(g):
    """The concrete tennis table of a yard, its net of steel, one corner broken."""
    g.quad([(-1.37, 0.76, 0.76), (1.05, 0.76, 0.76), (1.37, 0.76, 0.50), (1.37, 0.76, -0.76), (-1.37, 0.76, -0.76)], CONCRETE, (0.50, 0.62, 0.56))
    o = [(-1.37, 0.76), (1.05, 0.76), (1.37, 0.50), (1.37, -0.76), (-1.37, -0.76)]
    for (ax, az), (bx, bz) in zip(o, o[1:] + o[:1]):
        g.quad([(ax, 0.68, az), (bx, 0.68, bz), (bx, 0.76, bz), (ax, 0.76, az)], CONCRETE, GREY)
    g.quad([(x, 0.68, z) for x, z in o][::-1], CONCRETE, (0.4, 0.4, 0.4))
    for x in (-0.85, 0.85):
        g.box(x - 0.09, -0.2, -0.45, x + 0.09, 0.68, 0.45, CONCRETE, shade(GREY, x), skip='yY')
    g.box(-0.006, 0.772, -0.775, 0.006, 0.91, 0.775, 'k16_dt_ex_metal', (0.45, 0.50, 0.50))
    for z in (-0.79, 0.79):
        g.rod((0, 0.60, z), (0, 0.93, z), 0.014, RUST, WHITE, 5)
    g.box(-1.33, 0.762, -0.012, 1.33, 0.765, 0.012, CONCRETE, WHITE, skip='yxXzZ')


def kiosk(g):
    """A newspaper kiosk of 3.2 x 2.2 m, broken open: a person can go in at the back. The words on it: KIOSKS."""
    L, W, h = 3.2, 2.2, 2.45
    body, rim = (0.34, 0.50, 0.52), (0.70, 0.72, 0.70)
    g.box(-L / 2 - 0.05, -0.3, -W / 2 - 0.05, L / 2 + 0.05, 0.10, W / 2 + 0.05, CONCRETE, GREY, skip='y')
    EX = 'k16_dt_ex_metal'
    for x in (-L / 2 + 0.03, -0.53, 0.53, L / 2 - 0.03):
        g.box(x - 0.03, 0.10, W / 2 - 0.06, x + 0.03, h, W / 2, METAL, rim, skip='yY')
    for x in (-L / 2 + 0.03, L / 2 - 0.03):
        g.box(x - 0.03, 0.10, -W / 2, x + 0.03, h, -W / 2 + 0.06, METAL, rim, skip='yY')
    t = 0.025
    g.box(-L / 2 + 0.05, 0.12, W / 2 - 0.045, L / 2 - 0.05, 0.95, W / 2 - 0.045 + t, EX, body)
    for q in range(8):                                            # ribs of the sheet under the counter
        x = -1.4 + 0.4 * q
        g.box(x - 0.02, 0.16, W / 2 - 0.021, x + 0.02, 0.92, W / 2 - 0.008, EX, shade(body, q), skip='z')
    for sg in (-1, 1):
        g.box(-W / 2 + 0.05, 0.12, L / 2 - 0.045, W / 2 - 0.05, h - 0.02, L / 2 - 0.02, EX, shade(body, sg), at=(0, 0, 0, sg * math.pi / 2))
    g.box(-L / 2 + 0.05, 0.12, -W / 2 + 0.02, 0.35, h - 0.02, -W / 2 + 0.045, EX, body)
    g.box(1.25, 0.12, -W / 2 + 0.02, L / 2 - 0.05, h - 0.02, -W / 2 + 0.045, EX, body)
    g.box(0.35, 2.1, -W / 2 + 0.02, 1.25, h - 0.02, -W / 2 + 0.045, EX, body, skip='xX')
    g.box(0.0, 0.14, -0.015, 0.88, 2.06, 0.015, EX, shade(body, 'door'), at=(1.25, 0, -W / 2 + 0.01, 2.0))
    # the shutter: the left half down, the middle torn up, the right one gone
    for q in range(16):
        y = 1.0 + 0.085 * q
        g.box(-L / 2 + 0.07, y, W / 2 - 0.04, -0.57, y + 0.078, W / 2 - 0.022, METAL, shade((0.50, 0.52, 0.53), q, by=0.08))
        if q > 7:
            k = (15 - q) * 0.03
            g.quad([(-0.49, y, W / 2 - 0.03), (0.49, y - 0.3 * k, W / 2 + 0.55 * k), (0.49, y + 0.078 - 0.3 * k, W / 2 + 0.55 * k), (-0.49, y + 0.078, W / 2 - 0.03)], METAL, shade((0.48, 0.50, 0.51), q, 1, by=0.08))
    g.box(-L / 2 + 0.05, 0.955, W / 2 - 0.30, L / 2 - 0.05, 0.99, W / 2 + 0.24, WOOD, (0.62, 0.52, 0.40))
    g.quad([(0.57, 0.995, W / 2 - 0.03), (1.0, 0.995, W / 2 - 0.03), (0.78, 1.5, W / 2 - 0.03)], METAL, (0.55, 0.66, 0.68))
    g.quad([(1.53, 1.3, W / 2 - 0.03), (1.53, 2.38, W / 2 - 0.03), (1.05, 2.38, W / 2 - 0.03)], METAL, (0.55, 0.66, 0.68))
    g.box(-L / 2 - 0.35, h, -W / 2 - 0.15, L / 2 + 0.35, h + 0.09, W / 2 + 0.65, EX, (0.55, 0.56, 0.55))
    g.box(-L / 2 - 0.10, h + 0.09, W / 2 - 0.1, L / 2 + 0.10, h + 0.52, W / 2 - 0.02, METAL, BLUE, skip='y')
    plate(g, 'KIOSKS', h + 0.30, 0.34, W / 2 - 0.02)
    for y in (0.55, 1.05, 1.55, 2.0):                             # shelves, what was left of the goods
        g.box(-L / 2 + 0.08, y, -W / 2 + 0.05, 0.30, y + 0.025, -W / 2 + 0.38, WOOD, (0.66, 0.58, 0.46))
        for q in range(9):
            if h01('ki', y, q) < 0.45:
                x, hh = -L / 2 + 0.18 + 0.19 * q, 0.10 + 0.16 * h01('ki', y, q, 1)
                g.box(x, y + 0.027, -W / 2 + 0.10, x + 0.12, y + 0.027 + hh, -W / 2 + 0.10 + 0.05 + 0.12 * h01('ki', y, q, 2), METAL, ((0.55, 0.12, 0.10), (0.10, 0.25, 0.45), (0.70, 0.60, 0.20), (0.75, 0.74, 0.70))[int(4 * h01('ki', y, q, 3))], skip='y')
    for q in range(26):                                           # newspapers and packs on the ground
        x, z = -2.0 + 4.2 * h01('pn', q), 1.3 + 2.0 * h01('pn', q, 1)
        if q > 17:
            x, z = -1.2 + 2.2 * h01('pn', q), -0.7 + 1.2 * h01('pn', q, 1)
        a, s, y = TAU * h01('pn', q, 2), 0.10 + 0.13 * h01('pn', q, 3), (0.115 if q > 17 else 0.02) + (0.0065 if q > 17 else 0.009) * q
        c, n = math.cos(a) * s, math.sin(a) * s
        g.quad([(x - c, y, z - n), (x + 0.7 * n, y + 0.012, z - 0.7 * c), (x + c, y, z + n), (x - 0.7 * n, y + 0.02, z + 0.7 * c)][::-1], METAL, ((0.75, 0.74, 0.70), (0.62, 0.60, 0.54), (0.50, 0.16, 0.13))[q % 3])
    g.tube(1.95, 0.9, 0.0, 0.62, 0.17, 0.20, RUST, WHITE, 9, cap=False)


# ------------------------------------------------------------------------- what the army brought

def supply_drop(g):
    """A load from the air: a pallet box of 1.3 m under straps, burst on one side, its parachute of 9 m on the grass beside it."""
    for z in (-0.5, 0.0, 0.5):
        g.box(-0.65, -0.05, z - 0.05, 0.65, 0.094, z + 0.05, WOOD, OLD, skip='y')
    for q in range(6):
        g.box(-0.66 + 0.222 * q, 0.10, -0.62, -0.66 + 0.222 * q + 0.19, 0.125, 0.62, WOOD, shade(OLD, q))
    g.box(-0.6, 0.13, -0.56, 0.6, 1.15, 0.56, WOOD, (0.48, 0.50, 0.32), skip='yZ')
    for q in range(7):
        y = 0.135 + 0.144 * q
        if q in (2, 3):
            plank(g, (-0.6, 0.04, 0.95 + 0.25 * q), (0.45, 0.06, 0.75 + 0.3 * q), 0.14, 0.02, (0.48, 0.50, 0.32))
            continue
        g.box(-0.606, y, 0.54, 0.606, y + 0.138, 0.567, WOOD, shade((0.48, 0.50, 0.32), q))
    g.box(-0.57, 0.14, -0.3, 0.57, 0.15, 0.53, WOOD, DARK, skip='yxXzZ')
    for q in range(4):
        g.box(-0.5 + 0.27 * q, 0.155, 0.10, -0.28 + 0.27 * q, 0.62 - 0.1 * (q % 2), 0.45, METAL, (KHAKI, OLIVE, CREAM, KHAKI)[q])
    for x in (-0.35, 0.35):
        g.box(x - 0.03, 0.09, -0.59, x + 0.03, 1.166, -0.544, METAL, BLACK)
        g.box(x - 0.026, 1.129, -0.583, x + 0.026, 1.172, 0.588, METAL, BLACK)
        g.box(x - 0.03, 0.09, 0.555, x + 0.03, 1.16, 0.594, METAL, BLACK)
    # the canopy: gores that lie in folds over the grass, the vent in the middle
    cx, cz, n = 5.6, -2.2, 32
    ring = []
    for r, y in ((0.35, 0.55), (1.6, 0.62), (2.9, 0.34), (3.9, 0.20), (4.5, 0.05)):
        row = []
        for q in range(n + 1):
            k = q % n
            t = TAU * k / n
            f = r * (0.92 - 0.06 * (k % 2) * r / 4.5 + 0.12 * math.sin(3 * t + 1.0) * r / 4.5 + 0.05 * h01('ca', k))
            lump = 0.95 * max(0.0, math.cos(t - 2.3)) ** 2 * (1 if 1 < r < 3.5 else 0.45 if r < 4.2 else 0.0)
            row.append((cx + f * math.cos(t) * 1.15, 0.05 + y * (0.55 + 0.35 * h01('cy', k // 2, r)) * (1.25 if k % 2 else 0.7) + lump, cz + f * math.sin(t) * 0.85))
        ring.append(row)
    for r, (a, b) in enumerate(zip(ring, ring[1:])):
        for q in range(n):
            tint = (0.62, 0.64, 0.50) if (q // 4) % 2 else (0.80, 0.79, 0.72)
            g.quad([a[q], b[q], b[q + 1]], CLOTH, shade(tint, r, q, by=0.08))
            g.quad([a[q], b[q + 1], a[q + 1]], CLOTH, shade(tint, r, q, 1, by=0.08))
    for q in range(0, n, 3):
        p = ring[-1][q]
        m = ((p[0] + 0.5) / 2, 0.06, (p[2]) / 2 + 0.25 * (h01('li', q) - 0.5))
        g.rod(p, m, 0.007, WIRE, CREAM, 3, cap=False)
        g.rod(m, (0.55, 1.12, -0.35 + 0.02 * q), 0.007, WIRE, CREAM, 3, cap=False)


def sheet_sign(g):
    """A strip of bed linen, 2.0 m, nailed on a frame so that a pilot sees it: letters are made of these."""
    for x in (-0.95, 0.0, 0.95):
        g.box(x - 0.03, -0.25, -0.03, x + 0.03, 0.60, 0.03, WOOD, DARK, skip='yY')
    n = 6
    cloth(g, [[(-1.0 + 2.0 * q / n, 0.66 + 0.035 * h01('sh', k, q), -0.27 + 0.18 * k) for q in range(n + 1)] for k in range(4)], CLOTH, (1.0, 1.0, 0.97), 'sh', by=0.05)
    for z in (-0.2, 0.2):
        plank(g, (-1.0, 0.625, z), (1.0, 0.625, z), 0.05, 0.03, OLD)


def tape_post(g):
    """A post of the quarantine line with 4 m of red and white tape to the next one (along +x)."""
    g.rod((0, -0.3, 0), (0.03, 1.15, 0), 0.028, WOOD, OLD, 5)
    n = 12
    y = lambda q: 1.02 - 0.16 * 4 * (q / n) * (1 - q / n)
    for q in range(n):
        a, b = 4.0 * q / n, 4.0 * (q + 1) / n
        w = lambda v: 0.05 * math.sin(3.1 * v)
        g.quad([(a, y(q) - 0.07, w(a)), (b, y(q + 1) - 0.07, w(b)), (b, y(q + 1), w(b + 0.2)), (a, y(q), w(a + 0.2))], METAL, (0.60, 0.05, 0.04) if q % 2 else (0.95, 0.95, 0.93))


def burial(g):
    """The common grave of October: two long mounds, lime over them, spades in the earth, bodies under a tarpaulin that nobody buried."""
    for k, (x, z, L) in enumerate(((0, 0, 4.4), (0.4, 2.9, 3.4))):
        for q in range(5):
            _mound(g, L / 4.4, 0.95, 0.52 - 0.05 * (q % 2), 'k16_dt_rd_dirt', (0.55, 0.46, 0.38), 9, x=x - L / 2 + L * (q + 0.5) / 5, z=z + 0.07 * (q % 2), seed=('bu', k, q))
        for q in range(7):
            a = x - L / 2 + 0.5 + (L - 0.8) * q / 6
            _mound(g, 0.36 + 0.2 * h01('lm', k, q), 0.36, 0.13, CONCRETE, (1.0, 1.0, 1.0), 7, y=0.34, x=a, z=z + 0.28 * (h01('lm', k, q, 1) - 0.5), seed=('lm', k, q))
        for q in range(4 - k):
            cx = x - L / 2 + 0.5 + q * 1.05
            g.rod((cx, 0.0, z - 1.05), (cx + 0.03, 0.98, z - 1.07), 0.022, WOOD, OLD, 4)
            g.rod((cx - 0.22, 0.70, z - 1.04), (cx + 0.24, 0.72, z - 1.04), 0.018, WOOD, OLD, 4)
    g.rod((2.9, -0.1, 0.5), (3.15, 1.15, 0.55), 0.018, WOOD, OLD, 5)
    g.quad([(2.78, 0.16, 0.50), (3.05, 0.16, 0.50), (3.05, -0.1, 0.45), (2.91, -0.16, 0.43), (2.78, -0.1, 0.45)], METAL, STEEL)
    g.rod((-2.7, 0.06, 1.6), (-1.5, 0.10, 1.4), 0.018, WOOD, OLD, 5)
    for q in range(4):                                            # under the tarpaulin: only the shapes
        x = -4.6 + 0.0 * q
        z = -0.9 + 0.72 * q
        L = [(0.0, 0.13, 0.10), (0.35, 0.21, 0.24), (0.75, 0.24, 0.25), (1.2, 0.19, 0.19), (1.65, 0.12, 0.13), (1.8, 0.20, 0.10)]
        rows = [[(x - 0.9 + s + 0.05 * q, max(0.015, hh * math.sin(math.pi * k / 6)), z + (w + 0.09) * math.cos(math.pi * k / 6)) for k in range(7)] for s, hh, w in L]
        cloth(g, rows, CLOTH, (0.66, 0.66, 0.60) if q != 2 else (0.34, 0.37, 0.26), ('bo', q), by=0.06)
        for e in (rows[0], rows[-1]):
            g.quad(e, CLOTH, (0.5, 0.5, 0.46))
        for s in (0.5, 1.3):
            g.rod((x - 0.9 + s, 0.02, z - 0.34), (x - 0.9 + s, 0.25, z), 0.008, WIRE, OLD, 3, cap=False)
            g.rod((x - 0.9 + s, 0.25, z), (x - 0.9 + s, 0.02, z + 0.34), 0.008, WIRE, OLD, 3, cap=False)
    for q in range(3):
        g.box(-0.28, 0.0, -0.2, 0.28, 0.17, 0.2, HAY, (1.0, 1.0, 0.98), at=(2.6 + 0.2 * (q // 2), 0.172 * (q // 2), -1.2 + 0.47 * (q % 2), 0.2 * q), skip='y')


def water_point(g):
    """Where the army gave out water: a rubber tank on planks, a tap rail, the canisters of the queue that ran away."""
    for q in range(8):
        plank(g, (-1.35, 0.05, -0.95 + 0.27 * q), (1.35, 0.05, -0.95 + 0.27 * q), 0.20, 0.06, shade(OLD, 'wp', q))
    n, rows = 16, []
    for r, y in ((1.02, 0.10), (1.16, 0.34), (1.10, 0.62), (0.80, 0.80), (0.0, 0.86)):
        rows.append([(1.12 * r * math.cos(TAU * q / n) * (1 + 0.04 * math.cos(4 * TAU * q / n)), y + 0.03 * h01('ru', q % n, r), -0.80 * r * math.sin(TAU * q / n)) for q in range(n + 1)])
    for k, (a, b) in enumerate(zip(rows, rows[1:])):
        for q in range(n):
            g.quad([a[q], a[q + 1], b[q + 1], b[q]] if k < 3 else [a[q], a[q + 1], b[q]], METAL, shade((0.12, 0.15, 0.09), k, q, by=0.06))
    g.tube(0, 0, 0.84, 0.94, 0.14, 0.12, METAL, STEEL, 9)
    g.rod((1.15, 0.35, 0.0), (1.9, 0.30, 0.6), 0.03, METAL, BLACK, 6)
    g.rod((1.9, 0.30, 0.6), (2.2, 0.82, 1.0), 0.03, METAL, BLACK, 6)
    for x in (1.0, 3.0):
        g.rod((x, -0.2, 1.05), (x, 0.86, 1.05), 0.025, METAL, OLIVE, 5)
    g.rod((0.9, 0.84, 1.05), (3.1, 0.84, 1.05), 0.03, METAL, ZINC, 7)
    for q in range(5):
        x = 1.15 + 0.43 * q
        g.rod((x, 0.84, 1.05), (x, 0.80, 1.20), 0.014, METAL, (0.55, 0.42, 0.12), 5)
        g.rod((x, 0.80, 1.20), (x, 0.70, 1.20), 0.012, METAL, (0.55, 0.42, 0.12), 5)
    tints = (OLIVE, lin('#2f5f8a'), CREAM, lin('#8a2f2a'), OLIVE, CREAM, lin('#3f6a44'))
    for q in range(11):
        x, z = 1.1 + 0.36 * q + 0.15 * h01('ca', q), 1.75 + 0.55 * h01('ca', q, 1) + 0.12 * q
        if q % 4 == 3:                                            # a bucket that fell over
            g.rod((x, 0.14, z), (x + 0.28, 0.16, z + 0.05), 0.14, METAL, ZINC, 9)
        else:
            can(g, x, z, 6 * h01('ca', q, 2), tints[q % 7])
    g.box(-0.5, 0.95, -0.02, 0.5, 1.55, 0.0, WOOD, CREAM, at=(-1.9, 0, 0.9, 0.3))
    for x in (-0.4, 0.4):
        g.rod((-1.9 + x * math.cos(0.3), -0.2, 0.9 - x * math.sin(0.3) - 0.04), (-1.9 + x * math.cos(0.3), 1.5, 0.9 - x * math.sin(0.3) - 0.04), 0.025, WOOD, DARK, 5)


def radio_post(g):
    """A radio amateur's post in the field: a mast of pipes with guys and a wire aerial, a table with the set and two batteries under a tarpaulin."""
    H = 8.5
    for y0, y1, r in ((-0.3, 3.0, 0.035), (2.95, 5.9, 0.028), (5.85, H, 0.02)):
        g.rod((0, y0, 0), (0, y1, 0), r, METAL, ZINC, 7)
    for k in range(3):
        t = TAU * k / 3 + 0.4
        for y, r in ((2.9, 2.6), (5.8, 3.6)):
            e = (r * math.cos(t), 0.05, r * math.sin(t))
            g.rod((0, y, 0), e, 0.006, WIRE, STEEL, 3, cap=False)
            g.rod((e[0] * 1.03, 0.22, e[2] * 1.03), (e[0] * 0.97, -0.2, e[2] * 0.97), 0.015, RUST, WHITE, 4)
    g.rod((0, H - 0.1, 0), (-7.5, 2.3, 4.5), 0.005, WIRE, (0.6, 0.35, 0.15), 3, cap=False)
    g.rod((-7.5, -0.3, 4.5), (-7.5, 2.35, 4.5), 0.03, WOOD, OLD, 5)
    for k, (w, y) in enumerate(((0.9, H - 0.35), (0.75, H - 0.9), (0.6, H - 1.4))):
        g.rod((-w, y, 0.03), (w, y, 0.03), 0.009, METAL, ZINC, 4)
    # the tarpaulin over four poles, one corner down
    X = [(1.0, 1.0, 2.05), (3.6, 1.0, 1.95), (3.6, 3.2, 1.6), (1.0, 3.2, 0.95)]
    for x, z, y in X:
        g.rod((x, -0.25, z), (x, y + 0.06, z), 0.03, WOOD, OLD, 5)
    rows = [[((1 - v) * (X[0][0] * (1 - u) + X[1][0] * u) + v * (X[3][0] * (1 - u) + X[2][0] * u), (1 - v) * (X[0][2] * (1 - u) + X[1][2] * u) + v * (X[3][2] * (1 - u) + X[2][2] * u) - 0.55 * u * (1 - u) * 4 * v * (1 - v) * 4 * 0.4,
              (1 - v) * X[0][1] + v * X[2][1]) for u in np.linspace(-0.04, 1.04, 8)] for v in np.linspace(-0.04, 1.04, 6)]
    cloth(g, rows, CLOTH, (0.30, 0.36, 0.28), 'tp')
    tx, tz = 2.3, 1.65
    for q in range(4):
        plank(g, (tx - 0.8, 0.74, tz - 0.27 + 0.18 * q), (tx + 0.8, 0.74, tz - 0.27 + 0.18 * q), 0.17, 0.03, shade(OLD, 'rt', q))
    for x in (-0.7, 0.7):
        for z in (-0.25, 0.25):
            g.rod((tx + x, -0.1, tz + z), (tx + x, 0.718, tz + z), 0.028, WOOD, DARK, 4)
    g.box(-0.24, 0.755, -0.16, 0.24, 0.98, 0.16, METAL, (0.22, 0.24, 0.20), at=(tx - 0.3, 0, tz - 0.05, 0.1), skip='y')
    g.box(-0.20, 0.80, 0.161, 0.05, 0.93, 0.172, METAL, (0.55, 0.50, 0.25), at=(tx - 0.3, 0, tz - 0.05, 0.1), skip='z')
    for q, x in enumerate((0.10, 0.18)):
        g.wheel(tx - 0.3 + x, 0.84, tz + 0.10, tz + 0.15, 0.028, METAL, BLACK, 8)
    for q in range(2):
        g.box(tx + 0.25 + 0.27 * q, 0.0, tz - 0.1, tx + 0.48 + 0.27 * q, 0.22, tz + 0.1, METAL, (0.06, 0.06, 0.07), skip='y')
    g.rod((tx + 0.35, 0.22, tz), (tx - 0.1, 0.85, tz - 0.2), 0.008, WIRE, RED, 3)
    g.box(tx + 0.25, 0.757, tz - 0.14, tx + 0.52, 0.775, tz + 0.06, CONCRETE, (1.0, 1.0, 0.95), skip='y')
    crate(g, tx - 0.05, tz + 0.95, 0.25, 0.7, 0.42, 0.42, KHAKI)
    g.rod((-0.05 + 0.03, 1.2, 0.05), (tx - 0.5, 0.95, tz - 0.2), 0.006, WIRE, BLACK, 3, cap=False)


def dugout(g):
    """A shelter of the residents' guard, half in the earth: walls of logs, sods on the roof, a slit to the road, bunks inside. 4.6 x 3.6 m."""
    L, W, h = 4.6, 3.6, 1.85
    log = (0.34, 0.29, 0.23)
    r = 0.11
    X, Z = L / 2 - 0.5, W / 2 - 0.5
    for k in range(8):
        y = 0.05 + 0.215 * k
        for sg in (-1, 1):
            parts = [(-X - 0.13, -0.45), (0.45, X + 0.13)] if sg > 0 and y < 1.62 else [(-X - 0.13, X + 0.13)]
            if sg > 0 and 1.0 < y < 1.3:
                parts = [(-X - 0.13, -X + 0.25), (-0.72, -0.45), (0.45, 0.72), (X - 0.25, X + 0.13)]
            for a, b in parts:
                g.rod((a, y, sg * (Z + 0.008 * (k % 2))), (b, y, sg * (Z + 0.008 * (k % 2))), r, LOG, shade(log, k, sg, a), 7)
            g.rod((sg * (X + 0.008 * (k % 2)), y + 0.02, -Z + 0.05), (sg * (X + 0.008 * (k % 2)), y + 0.02, Z - 0.05), r, LOG, shade(log, k, sg, 'x'), 7)
    for q in range(14):
        x = -X - 0.15 + q * (2 * X + 0.3) / 13
        g.rod((x, h, -Z - 0.35), (x, h, Z + 0.55), 0.115, LOG, shade(log, 'r', q), 7)
    for x in (-0.5, 0.5):
        g.rod((x, -0.2, Z + 0.02), (x, h - 0.1, Z + 0.02), 0.10, LOG, log, 7)
    # the earth against the walls and over the roof: turf
    turf, n = 'k16_town_grass', 22
    top, mid, foot = [], [], []
    for q in range(n):
        t = TAU * (q + 0.5) / n
        c, s = math.cos(t), math.sin(t)
        k = 1 / max(abs(c) / (X + 0.35), abs(s) / (Z + 0.35))
        top.append((k * c, h + 0.18 + 0.10 * h01('du', q), -k * s))
        for row, e, y in ((mid, 0.95 + 0.25 * h01('du', q, 1), 1.18 + 0.2 * h01('du', q, 2)), (foot, 2.35 + 0.6 * h01('du', q, 3), -0.15)):
            row.append(((k + e) * c, y, -(k + e) * s))
    for q in range(n):
        m = (q + 1) % n
        front = all(top[w][2] > Z * 0.9 and abs(top[w][0]) < X + 0.1 for w in (q, m))
        g.quad([top[q], top[m], (0, h + 0.52, 0)], turf, shade((0.92, 0.92, 0.92), 'tf', q, by=0.06))
        if not front:
            for a, b in ((foot, mid), (mid, top)):
                g.quad([a[q], a[m], b[m]], turf, shade((0.9, 0.9, 0.9), 'ts', q, by=0.06))
                g.quad([a[q], b[m], b[q]], turf, shade((0.9, 0.9, 0.9), 'ts', q, by=0.06))
        else:
            g.quad([(top[q][0], h + 0.08, top[q][2]), (top[m][0], h + 0.08, top[m][2]), top[m], top[q]], 'k16_dt_rd_dirt', (0.6, 0.5, 0.42))
    for sg in (-1, 1):                                            # sandbags on both sides of the way in
        for k in range(3):
            for q in range(3 - k // 2):
                sack(g, sg * (0.95 + 0.52 * q + 0.26 * (k % 2)), 0.0 + 0.17 * k, Z + 0.50, 0.06 * q * sg, ('ds', sg, k, q))
    for z in (-0.75,):
        for q in range(4):
            plank(g, (-X + 0.15, 0.48, z - 0.28 + 0.19 * q), (X - 0.15, 0.48, z - 0.28 + 0.19 * q), 0.18, 0.03, shade(OLD, 'bk', q))
        for x in (-X + 0.4, 0, X - 0.4):
            g.box(x - 0.05, 0.0, z - 0.3, x + 0.05, 0.46, z + 0.3, WOOD, DARK, skip='yY')
    cloth(g, [[(-1.5 + 0.33 * q, 0.52 + 0.07 * h01('bl', k, q), -1.0 + 0.17 * k) for q in range(5)] for k in range(4)], CLOTH, (0.42, 0.30, 0.24), 'bl')
    crate(g, 1.25, 0.25, 0.1, 0.7, 0.45, 0.42, OLIVE)


def sack(g, x, y, z, yaw, key, tint=(0.95, 0.88, 0.74)):
    """A sandbag of 52 x 30 x 18 cm."""
    at, P = (x, y, z, yaw), []
    for s, w, h in ((-0.27, 0.07, 0.07), (-0.2, 0.15, 0.17), (0.0, 0.16, 0.18), (0.2, 0.15, 0.17), (0.27, 0.07, 0.07)):
        P.append([_at(at, (s, 0.095 + 0.5 * h * b, w * a)) for a, b in ((-0.7, -1), (0.7, -1), (1, 0), (0.7, 1), (-0.7, 1), (-1, 0))])
    for k, (a, b) in enumerate(zip(P, P[1:])):
        for q in range(1, 6):
            g.quad([a[q], a[(q + 1) % 6], b[(q + 1) % 6], b[q]], HAY, shade(tint, key, by=0.10))
    g.quad(P[0], HAY, shade(tint, key, 1))
    g.quad(P[-1][::-1], HAY, shade(tint, key, 2))


def log_barrier(g):
    """The road block of the residents: trunks across the road with sharpened stakes, a harrow with its teeth up, a lamp, a gap to pass."""
    bark = (0.30, 0.25, 0.20)
    for k, (y, z, x0, x1, r) in enumerate(((0.22, 0.24, -3.3, 2.5, 0.22), (0.20, -0.24, -2.9, 2.9, 0.20), (0.57, 0.0, -3.0, 2.3, 0.19))):
        g.rod((x0, y, z), (x1, y + 0.03, z + 0.05 * k), r, LOG, shade(bark, k), 9)
    for q in range(8):
        x = -2.8 + 0.72 * q + 0.15 * h01('st', q)
        g.rod((x, -0.1, -0.55), (x + 0.10, 1.10, 1.15), 0.05, WOOD, shade((0.72, 0.62, 0.46), q), 6, cap=False)
        a, b = np.array((x, -0.1, -0.55)), np.array((x + 0.10, 1.10, 1.15))
        u = (b - a) / np.linalg.norm(b - a)
        side = np.cross(u, (1.0, 0, 0))
        side /= np.linalg.norm(side)
        tip = tuple(b + u * 0.24)
        R = [tuple(b + 0.05 * (math.cos(TAU * k / 6) * np.array((1.0, 0, 0)) + math.sin(TAU * k / 6) * side)) for k in range(6)]
        for k in range(6):
            g.quad([R[k], R[(k + 1) % 6], tip], WOOD, (0.95, 0.85, 0.62))
    for q in range(5):                                            # branches that nobody cut off
        x = -2.3 + 1.1 * q
        g.rod((x, 0.6, 0.05), (x + 0.5 * (h01('br', q) - 0.5), 1.25 + 0.3 * h01('br', q, 1), -0.45), 0.025, WOOD, DARK, 4)
    for x in (-3.0, 2.6):
        for z in (-0.52, 0.52):
            g.rod((x, -0.4, z), (x, 0.95, z * 0.95), 0.06, WOOD, DARK, 6)
    ox, oz = 4.2, 0.9                                             # the harrow lies with its teeth up
    for q in range(4):
        g.rod((ox - 0.7, 0.07, oz - 0.6 + 0.4 * q), (ox + 0.7, 0.07, oz - 0.6 + 0.4 * q), 0.022, RUST, WHITE, 4)
        g.rod((ox - 0.6 + 0.4 * q, 0.105, oz - 0.7), (ox - 0.6 + 0.4 * q, 0.105, oz + 0.7), 0.020, RUST, WHITE, 4)
        for k in range(4):
            lathe(g, [(0.013, 0.12), (0.0, 0.31)], RUST, WHITE, 4, ox - 0.6 + 0.4 * q, oz - 0.6 + 0.4 * k)
    g.box(-3.95, 0.0, -0.35, -3.45, 0.02, 0.15, WOOD, OLD, skip='y')
    g.tube(-3.7, -0.1, 0.02, 0.08, 0.09, 0.09, METAL, RED, 9)
    g.tube(-3.7, -0.1, 0.085, 0.24, 0.055, 0.06, METAL, (0.55, 0.50, 0.38), 9, cap=False)
    g.tube(-3.7, -0.1, 0.245, 0.30, 0.07, 0.03, METAL, RED, 9)


def guard_fire(g):
    """The fire of the guard in half a barrel, a bench of a plank, a car seat, a kettle, empty tins."""
    for k in range(10):
        a, b = TAU * k / 10, TAU * (k + 1) / 10
        p = lambda t, y, r=0.29: (r * math.cos(t), y, -r * math.sin(t))
        g.quad([p(a, 0.0), p(b, 0.0), p(b, 0.48), p(a, 0.48)], RUST, shade((0.8, 0.7, 0.65), k))
        g.quad([p(a, 0.05, 0.275), p(a, 0.47, 0.275), p(b, 0.47, 0.275), p(b, 0.05, 0.275)], METAL, BLACK)
    g.quad([(0.27 * math.cos(TAU * k / 10), 0.34, -0.27 * math.sin(TAU * k / 10)) for k in range(10)], CONCRETE, (0.14, 0.13, 0.13))
    for q in range(6):
        t = 1.05 * q
        g.rod((0.1 * math.cos(t), 0.34, 0.1 * math.sin(t)), (0.26 * math.cos(t + 0.4), 0.58 + 0.12 * h01('gf', q), 0.26 * math.sin(t + 0.4)), 0.032, WOOD, (0.12, 0.10, 0.09), 5)
    plank(g, (-1.0, 0.42, 1.15), (1.0, 0.44, 1.20), 0.28, 0.05, OLD)
    for x in (-0.8, 0.8):
        for y in (0.0, 0.2):
            g.box(x - 0.19, y + 0.002, 1.08, x + 0.19, y + 0.196, 1.28, CONCRETE, shade(GREY, x, y), skip='y')
    at = (-1.45, 0, -0.2, 1.3)                                    # a seat out of a car
    g.box(-0.25, 0.10, -0.25, 0.25, 0.28, 0.25, CLOTH, (0.16, 0.15, 0.15), at=at)
    P = [_at(at, p) for p in ((-0.24, 0.285, -0.20), (0.24, 0.285, -0.20), (0.22, 0.86, -0.38), (-0.22, 0.86, -0.38), (-0.24, 0.285, -0.33), (0.24, 0.285, -0.33), (0.22, 0.86, -0.50), (-0.22, 0.86, -0.50))]
    for f in ((0, 1, 2, 3), (5, 4, 7, 6), (1, 5, 6, 2), (4, 0, 3, 7), (3, 2, 6, 7)):
        g.quad([P[i] for i in f], CLOTH, (0.17, 0.16, 0.16))
    lathe(g, [(0.10, 0.0), (0.12, 0.03), (0.11, 0.14), (0.05, 0.18), (0.0, 0.19)], METAL, (0.25, 0.32, 0.36), 9, 0.75, 0.55, 'ket')
    g.rod((0.85, 0.08, 0.55), (0.94, 0.15, 0.55), 0.014, METAL, (0.25, 0.32, 0.36), 5)
    for q in range(7):
        x, z = 0.25 + 0.17 * q, 1.55 + 0.6 * h01('ti', q, 1)
        g.tube(x, z, 0.0, 0.11, 0.045, 0.045, METAL, shade(ZINC, q), 7, cap=q % 2 == 0)


# ------------------------------------------------------------------------- the farm and the trade

def conveyor(g):
    """A grain conveyor of a collective farm, 9 m long, 4 m up, on two wheels."""
    a, b = np.array((-3.6, 0.45, 0)), np.array((4.2, 4.25, 0))
    d = (b - a) / np.linalg.norm(b - a)
    up = np.array((-d[1], d[0], 0))
    green, rust = lin('#3f6a4c'), (0.95, 0.88, 0.82)
    for sg in (-1, 1):
        for off, mat, tint in ((0.0, METAL, green), (-0.42, RUST, rust)):
            p, q = a + up * off + (0, 0, sg * 0.32), b + up * off * 0.4 + (0, 0, sg * 0.32)
            plank(g, tuple(p), tuple(q), 0.14 if not off else 0.05, 0.04, tint, mat, flat=False)
        for k in range(9):
            p = a + (b - a) * (k + 0.1) / 9 + (0, 0, sg * 0.32)
            q = a + (b - a) * (k + 0.6) / 9 + up * (-0.42 * (1 - 0.6 * (k + 0.6) / 9)) + (0, 0, sg * 0.32)
            q2 = a + (b - a) * (k + 1.0) / 9 + (0, 0, sg * 0.32)
            g.rod(tuple(p), tuple(q), 0.014, RUST, rust, 4)
            g.rod(tuple(q), tuple(q2), 0.014, RUST, rust, 4)
    n = 24
    for k in range(n):
        p, q = a + (b - a) * k / n + up * 0.03, a + (b - a) * (k + 1) / n + up * 0.03
        g.quad([tuple(p + (0, 0, 0.28)), tuple(q + (0, 0, 0.28)), tuple(q - (0, 0, 0.28)), tuple(p - (0, 0, 0.28))], METAL, shade((0.07, 0.07, 0.07), k))
        if k % 3 == 1:
            m = (p + q) / 2
            plank(g, tuple(m + up * 0.03 + (0, 0, -0.26)), tuple(m + up * 0.03 + (0, 0, 0.26)), 0.03, 0.05, rust, RUST)
    for e, r in ((a, 0.10), (b, 0.10)):
        g.wheel(e[0], e[1] - 0.05, -0.27, 0.27, r, RUST, rust, 9)
    for sg in (-1, 1):
        g.wheel(0.4, 0.42, sg * 0.95 - 0.09, sg * 0.95 + 0.09, 0.42, METAL, BLACK, 14)
        g.wheel(0.4, 0.42, sg * 0.95 - 0.10, sg * 0.95 + 0.10, 0.20, METAL, RED, 9)
        g.rod((0.4, 0.42, sg * 0.84), tuple(a + (b - a) * 0.72 + up * -0.2 + (0, 0, sg * 0.34)), 0.032, RUST, rust, 6)
        g.rod((0.4, 0.42, sg * 0.84), tuple(a + (b - a) * 0.16 + up * -0.4 + (0, 0, sg * 0.34)), 0.032, RUST, rust, 6)
    g.rod((0.4, 0.42, -0.9), (0.4, 0.42, 0.9), 0.04, RUST, rust, 7)
    g.box(-4.1, 0.0, -0.7, -3.2, 0.12, 0.7, METAL, green, skip='y')                     # the trough at the foot
    for sg in (-1, 1):
        g.quad([(-4.1, 0.12, sg * 0.7), (-3.2, 0.12, sg * 0.7), (-3.05, 0.55, sg * 0.95), (-4.35, 0.55, sg * 0.95)], METAL, shade(green, sg))
    g.quad([(-4.1, 0.12, -0.7), (-4.1, 0.12, 0.7), (-4.35, 0.55, 0.95), (-4.35, 0.55, -0.95)], METAL, green)
    _mound(g, 1.7, 1.5, 0.85, HAY, (1.0, 0.80, 0.45), 12, x=4.5, z=0.1, seed='grain')


def fuel_tank(g):
    """The fuel store of a farm: a lying tank of 5 m on brick feet, its ladder and platform, a hand pump with a hose, drums."""
    R, n, grey = 1.05, 18, (0.50, 0.50, 0.45)
    cy, EX = 1.95, 'k16_dt_ex_metal'
    P = lambda x, r, q: (x, cy + r * math.cos(TAU * q / n), r * math.sin(TAU * q / n))
    st = [(-2.72, 0.55), (-2.58, 0.9), (-2.45, R), (-0.85, R), (-0.83, R + 0.012), (-0.81, R), (0.81, R), (0.83, R + 0.012), (0.85, R), (2.45, R), (2.58, 0.9), (2.72, 0.55)]
    for k, ((x0, r0), (x1, r1)) in enumerate(zip(st, st[1:])):
        for q in range(n):
            g.quad([P(x0, r0, q), P(x0, r0, q + 1), P(x1, r1, q + 1), P(x1, r1, q)], EX, shade(grey, k, q, by=0.04))
    g.quad([P(-2.72, 0.55, q) for q in range(n)][::-1], EX, grey)
    g.quad([P(2.72, 0.55, q) for q in range(n)], EX, grey)
    for x in (-1.65, 1.65):
        g.box(x - 0.25, -0.3, -0.85, x + 0.25, 1.08, 0.85, BRICK, shade((0.95, 0.9, 0.85), x), skip='y')
    g.tube(0.0, 0.0, cy + R - 0.05, cy + R + 0.22, 0.30, 0.30, RUST, WHITE, 11)
    for x in (-0.2, 0.2):
        g.rod((x, 0.0, 1.55), (x, cy + R + 0.7, 0.55), 0.02, RUST, WHITE, 5)
    for q in range(10):
        t = (q + 0.7) / 12.5
        g.rod((-0.2, (cy + R + 0.7) * t, 1.55 - t), (0.2, (cy + R + 0.7) * t, 1.55 - t), 0.012, RUST, WHITE, 4)
    for q in range(7):                                            # the spill below the valve
        t = TAU * q / 7
    g.rod((2.3, 0.95, 0.3), (2.3, 0.5, 0.9), 0.035, RUST, WHITE, 6)
    g.rod((2.3, 0.5, 0.9), (2.3, 0.5, 1.38), 0.035, RUST, WHITE, 6)
    g.box(2.15, 0.0, 1.35, 2.45, 1.05, 1.60, METAL, RED, skip='y')
    g.rod((2.3, 0.8, 1.62), (2.62, 1.12, 1.66), 0.016, METAL, STEEL, 5)
    pts = [(2.15, 0.6, 1.5), (1.7, 0.15, 1.75), (1.2, 0.04, 2.1), (1.35, 0.035, 2.5), (1.9, 0.04, 2.4)]
    for a, b in zip(pts, pts[1:]):
        g.rod(a, b, 0.022, METAL, BLACK, 5)
    for q, (x, z) in enumerate(((3.3, -0.6), (3.45, 0.1), (3.95, -0.35))):
        g.tube(x, z, 0.0, 0.88, 0.29, 0.29, (RUST, METAL, RUST)[q], ((0.95, 0.85, 0.8), BLUE, (0.9, 0.7, 0.6))[q], 11)
        for y in (0.28, 0.58):
            g.tube(x, z, y, y + 0.03, 0.302, 0.302, RUST, (0.8, 0.7, 0.65), 11, cap=False)


def stall(g):
    """A table of the autumn harvest beside the road: pumpkins, cabbage, apples, jars, a tin for the money. Nobody came for it."""
    for q in range(5):
        plank(g, (-1.15, 0.78, -0.32 + 0.16 * q), (1.15, 0.78, -0.32 + 0.16 * q), 0.15, 0.03, shade(OLD, 'sl', q))
    for x in (-1.0, 1.0):
        for z in (-0.3, 0.3):
            g.rod((x, -0.15, z), (x, 0.758, z), 0.035, WOOD, DARK, 5)
    for x, y in ((-1.1, 2.15), (1.1, 2.15)):
        g.rod((x, -0.3, -0.42), (x, y, -0.42), 0.035, WOOD, DARK, 5)
        g.rod((x, -0.3, 0.55), (x, y - 0.30, 0.55), 0.03, WOOD, DARK, 5)
    cloth(g, [[(-1.3 + 2.6 * q / 7, 2.22 - 0.36 * k / 4 - 0.10 * math.sin(math.pi * q / 7) * math.sin(math.pi * k / 4), -0.55 + 1.3 * k / 4) for q in range(8)] for k in range(5)], CLOTH, (0.50, 0.58, 0.62), 'aw')

    def round_(x, y, z, r, tint, key, mat=METAL, flat=0.8):
        lathe(g, [(0.0, y), (0.75 * r, y + 0.18 * r), (r, y + flat * r), (0.72 * r, y + 1.7 * flat * r), (0.0, y + 1.85 * flat * r)], mat, tint, 8, x, z, key, 0.10)
    for q, (x, z, r) in enumerate(((-0.85, 0.05, 0.19), (-0.48, -0.12, 0.15), (-0.55, 0.20, 0.13))):
        round_(x, 0.796, z, r, (0.75, 0.30, 0.04), ('pu', q))
        g.rod((x, 0.79 + 1.4 * r, z), (x + 0.03, 0.85 + 1.5 * r, z), 0.018, HAY, (0.4, 0.4, 0.25), 4)
    for q in range(3):
        round_(-0.12 + 0.24 * q, 0.796, 0.16 - 0.14 * (q % 2), 0.11, (0.42, 0.55, 0.30), ('cb', q), flat=0.95)
    crate(g, 0.78, 0.0, 0.0, 0.55, 0.42, 0.20, OLD, y=0.795, lid=False)
    for q in range(16):
        round_(0.58 + 0.13 * (q % 4), 0.90 + 0.02 * h01(q), -0.15 + 0.10 * (q // 4), 0.045, (0.55, 0.10, 0.06) if q % 3 else (0.60, 0.55, 0.15), ('ap', q), flat=0.95)
    for q in range(5):
        g.tube(-0.25 + 0.13 * q, -0.28, 0.796, 0.95, 0.045, 0.045, METAL, ((0.35, 0.10, 0.06), (0.50, 0.30, 0.05), (0.25, 0.32, 0.12))[q % 3], 7)
    for q in range(4):
        round_(-1.25 + 0.42 * q, 0.0, 0.98 + 0.1 * (q % 2), 0.20 - 0.02 * q, (0.72, 0.28 + 0.05 * q, 0.04), ('pg', q))
    g.box(-0.45, 0.35, 0.47, 0.45, 0.66, 0.50, WOOD, CREAM)
    for x in (-0.38, 0.38):
        g.rod((x, 0.6, 0.46), (x, 0.79, 0.40), 0.006, WIRE, STEEL, 3)
    for y, a, b in ((0.58, -0.32, 0.30), (0.50, -0.25, 0.25), (0.42, -0.30, 0.12)):
        g.quad([(a, y - 0.015, 0.507), (b, y - 0.015, 0.507), (b, y + 0.015, 0.507), (a, y + 0.015, 0.507)], METAL, (0.15, 0.06, 0.05))


def bonfire_pole(g):
    """The tar barrel of the midsummer feast on its pole, 7 m high, oak wreaths dry on it, benches of trunks round the ashes."""
    g.tube(0, 0, -0.6, 6.4, 0.12, 0.08, WOOD, (0.50, 0.45, 0.38), 8)
    g.tube(0, 0, 6.35, 7.1, 0.24, 0.24, WOOD, (0.16, 0.13, 0.11), 11, cap=False)
    g.quad([(0.23 * math.cos(TAU * q / 11), 6.5, -0.23 * math.sin(TAU * q / 11)) for q in range(11)], WOOD, BLACK)
    for y in (6.5, 6.9):
        g.tube(0, 0, y, y + 0.05, 0.252, 0.252, RUST, WHITE, 11, cap=False)
    for k, y in enumerate((3.0, 4.6)):
        for q in range(10):
            a, b = TAU * q / 10, TAU * (q + 1.15) / 10
            g.rod((0.34 * math.cos(a), y + 0.10 * math.cos(a + k), 0.34 * math.sin(a)), (0.34 * math.cos(b), y + 0.10 * math.cos(b + k), 0.34 * math.sin(b)), 0.06, HAY, shade((0.48, 0.42, 0.22), k, q, by=0.25), 5)
    _mound(g, 1.5, 1.4, 0.22, CONCRETE, (0.24, 0.23, 0.22), 11, x=3.4, z=1.0, seed='ash')
    for q in range(9):
        t = TAU * q / 9
        g.rod((3.4 + 0.35 * math.cos(t), 0.14, 1.0 + 0.35 * math.sin(t)), (3.4 + 1.25 * math.cos(t + 0.2), 0.10 + 0.25 * h01('jb', q), 1.0 + 1.25 * math.sin(t + 0.2)), 0.07, WOOD, (0.10, 0.09, 0.08), 6)
    for k, t in enumerate((0.2, 1.7, 3.3, 4.8)):
        c, s = math.cos(t), math.sin(t)
        x, z = 3.4 + 3.0 * c, 1.0 + 3.0 * s
        g.rod((x - 1.1 * s, 0.20, z + 1.1 * c), (x + 1.1 * s, 0.22, z - 1.1 * c), 0.20, LOG, shade((0.32, 0.27, 0.22), k), 8)


def footbridge(g):
    """A bridge of two trunks and planks over a ditch of 5 m (along z), a rail on one side."""
    for x in (-0.42, 0.42):
        g.rod((x, 0.10, -3.0), (x, 0.10, 3.0), 0.13, LOG, shade((0.33, 0.28, 0.23), x), 8)
    for q in range(27):
        if q in (9, 18):
            continue
        z = -2.7 + 0.208 * q
        plank(g, (-0.66 - 0.05 * h01('fb', q), 0.255, z), (0.66 + 0.06 * h01('fb', q, 1), 0.255, z), 0.19, 0.045, shade(OLD, 'fb', q, by=0.2))
    for z in (-2.6, 0.0, 2.6):
        g.rod((0.58, -0.3, z), (0.60, 1.18, z), 0.04, WOOD, DARK, 5)
    g.rod((0.60, 1.12, -2.8), (0.60, 1.14, 2.8), 0.035, WOOD, OLD, 5)
    g.rod((0.59, 0.70, -2.7), (0.59, 0.68, 2.7), 0.028, WOOD, OLD, 5)
    for z in (-3.1, 3.1):
        g.box(-0.8, -0.3, z - 0.3, 0.8, 0.12, z + 0.3, CONCRETE, GREY, skip='y')


def bus_wait(g):
    """What the people left who waited for the last bus: suitcases, a pram, bags, a child's sledge, a note on a board."""
    cases = ((-0.9, 0.1, 0.62, 0.20, 0.42, lin('#5b3a26')), (-0.35, -0.15, 0.72, 0.24, 0.50, lin('#3a4a3a')), (0.55, 0.05, 0.55, 0.18, 0.38, lin('#7a2a24')), (-0.60, 0.55, 0.66, 0.44, 0.20, lin('#4a4038')), (-0.55, 0.52, 0.50, 0.34, 0.16, lin('#8a7a52')))
    for q, (x, z, L, W, H, t) in enumerate(cases):
        at = (x, 0.202 if q == 4 else 0.0, z, 0.5 * (h01('ca', q) - 0.5))
        g.box(-L / 2, 0.0, -W / 2, L / 2, H, W / 2, WOOD if q % 2 else METAL, t, at=at, skip='y')
        for sx in (-0.3, 0.3):
            g.box(sx * L - 0.02, -0.0, -W / 2 - 0.006, sx * L + 0.02, H + 0.006, W / 2 + 0.006, METAL, tuple(0.5 * c for c in t), at=at, skip='y')
        if H > W:
            g.rod(_at(at, (-0.09, H + 0.045, 0)), _at(at, (0.09, H + 0.045, 0)), 0.012, METAL, BLACK, 5)
            for sx in (-0.09, 0.09):
                g.rod(_at(at, (sx, H - 0.02, 0)), _at(at, (sx, H + 0.045, 0)), 0.009, METAL, BLACK, 4)
    for q, (x, z) in enumerate(((1.15, 0.35), (1.0, -0.35), (-1.45, 0.45))):   # bags and a bundle
        lathe(g, [(0.15, 0.0), (0.23, 0.10), (0.22, 0.26), (0.13, 0.38), (0.045, 0.43), (0.09, 0.50)], CLOTH, ((0.20, 0.24, 0.34), (0.38, 0.32, 0.24), (0.32, 0.15, 0.16))[q], 9, x, z, ('bag', q), 0.14)
    for sg in (-1, 1):                                            # the sledge
        pts = [(1.75, 0.03, 0.9 + sg * 0.15), (2.5, 0.03, 0.9 + sg * 0.15), (2.62, 0.18, 0.9 + sg * 0.15)]
        for a, b in zip(pts, pts[1:]):
            g.rod(a, b, 0.012, METAL, STEEL, 4)
        for x in (1.85, 2.4):
            g.rod((x, 0.03, 0.9 + sg * 0.15), (x, 0.2, 0.9 + sg * 0.13), 0.01, METAL, STEEL, 4)
    for q in range(4):
        plank(g, (1.75, 0.21, 0.78 + 0.08 * q), (2.5, 0.21, 0.78 + 0.08 * q), 0.06, 0.018, ((0.6, 0.12, 0.08), (0.65, 0.5, 0.2))[q % 2])


def burnt_house(g):
    """A farm house that burnt down in October, 9 x 6.5 m: the plinth, the stove with its chimney, two walls of charred logs, fallen rafters. One can go through it."""
    L, W = 9.0, 6.5
    coal, ash = (0.07, 0.06, 0.055), (0.30, 0.29, 0.28)
    for a, b in (((-L / 2, -W / 2), (L / 2, -W / 2)), ((L / 2, -W / 2), (L / 2, W / 2)), ((L / 2, W / 2), (0.9, W / 2)), ((-0.5, W / 2), (-L / 2, W / 2)), ((-L / 2, W / 2), (-L / 2, -W / 2)), ((-0.6, -W / 2), (-0.6, 0.4))):
        ln, yaw = math.dist(a, b), math.atan2(-(b[1] - a[1]), b[0] - a[0])
        n = max(1, round(ln / 1.1))
        for q in range(n):
            g.box(ln * q / n + (0.012 if q else -0.16), -0.4, -0.2, ln * (q + 1) / n + (0 if q < n - 1 else 0.16), 0.34 + 0.07 * h01('bh', a, q), 0.2 - 0.02 * h01('bd', a, q), CONCRETE, shade((0.48, 0.47, 0.45), 'bh', a, q), at=(a[0], 0, a[1], yaw), skip='y')
    for k, x0 in enumerate((-L / 2 + 0.2, 0.0)):                  # the floor fell in: ash between the walls
        _mound(g, 1.9, 2.3, 0.26, CONCRETE, ash, 11, x=x0 + 2.0, z=0.2 - 0.6 * k, seed=('ash', k))
    step = 0.2
    for k in range(9):                                            # the corner that stood in the lee of the wind
        y = 0.52 + step * k
        a, b = 3.6 - 0.36 * k - 0.5 * h01('bw', k), 4.4 - 0.45 * k - 0.6 * h01('bx', k)
        g.rod((-L / 2 - 0.15, y, -W / 2), (-L / 2 + a, y, -W / 2), 0.103, LOG, shade(coal, k, by=0.3), 7)
        g.rod((-L / 2, y + step / 2, -W / 2 - 0.15), (-L / 2, y + step / 2, -W / 2 + b), 0.103, LOG, shade(coal, k, 1, by=0.3), 7)
    bx, bz = 1.3, -0.9                                            # the stove and its chimney
    g.box(bx - 0.75, -0.1, bz - 1.0, bx + 0.75, 1.55, bz + 1.0, 'k16_dt_ex_plaster_worn', (0.52, 0.48, 0.44), skip='y')
    g.box(bx - 0.66, 1.55, bz - 0.15, bx + 0.62, 2.1, bz + 0.92, BRICK, (0.8, 0.72, 0.66), skip='y')
    g.box(bx - 0.36, 2.1, bz + 0.1, bx + 0.34, 5.6, bz + 0.72, BRICK, (0.9, 0.82, 0.76), skip='y')
    g.box(bx - 0.43, 5.35, bz + 0.03, bx + 0.41, 5.5, bz + 0.79, BRICK, (0.8, 0.72, 0.66))
    g.box(bx - 0.3, 0.45, bz + 0.97, bx + 0.3, 0.95, bz + 1.02, METAL, (0.03, 0.03, 0.03), skip='z')
    g.box(bx - 0.26, 0.12, bz + 0.985, bx + 0.26, 0.34, bz + 1.03, RUST, (0.7, 0.65, 0.6), skip='z')
    g.box(bx - 0.4, 1.0, bz + 0.98, bx + 0.42, 1.12, bz + 1.12, BRICK, (0.7, 0.62, 0.56))
    for q in range(13):                                           # rafters and beams as they fell
        x, z, t = -3.6 + 7.2 * h01('rf', q), -2.2 + 4.4 * h01('rf', q, 1), TAU * h01('rf', q, 2)
        ln, y0, y1 = 1.1 + 1.3 * h01('rf', q, 3), 0.16 + 0.02 * q, 0.35 + 1.0 * h01('rf', q, 4) * (q % 3 == 0)
        g.rod((x - ln * math.cos(t), y0, z - ln * math.sin(t)), (x + ln * math.cos(t), y0 + y1, z + ln * math.sin(t)), 0.055 + 0.004 * (q % 7), WOOD, shade(coal, 'rf', q, by=0.35), 5)
    for sg in (-1, 1):                                            # the bed: only the iron of it
        for z in (-2.5, -1.7):
            g.rod((-2.4 + sg * 0.95, 0.1, z), (-2.4 + sg * 0.95, 0.95, z), 0.02, RUST, WHITE, 6)
        for y in (0.55, 0.92):
            g.rod((-2.4 + sg * 0.95, y, -2.5), (-2.4 + sg * 0.95, y, -1.7), 0.014, RUST, WHITE, 5)
    for z in (-2.5, -1.7):
        g.rod((-3.35, 0.5, z), (-1.45, 0.47, z), 0.02, RUST, WHITE, 5)
    for q in range(7):
        g.rod((-3.1 + 0.24 * q, 0.485, -2.5), (-3.1 + 0.24 * q, 0.46 - 0.02 * (q % 3), -1.7), 0.006, RUST, WHITE, 3)
    for q in range(3):                                            # sheets of the roof on the grass in front
        w = 1.0 + 0.2 * q
        x, z, y = -3.0 + 2.9 * q, W / 2 + 1.3 + 0.5 * (q % 2), 0.05 + 0.03 * q
        cloth(g, [[(x + w * (c / 4 - 0.5) * 1.5, y + 0.07 * (c % 2) + 0.18 * h01('rs', q, c, k), z + 0.55 * (k - 1)) for c in range(5)] for k in range(3)], RUST, (0.9, 0.8, 0.75), ('rs', q))
    g.box(0.9 - 1.25, -0.3, W / 2 + 0.25, 0.75, 0.16, W / 2 + 0.95, CONCRETE, GREY, skip='y')


def pole_barn(g):
    """An open barn for hay on ten posts, 8.4 x 5.2 m: a roof of slate with holes, hay on one side, a ladder to it, a lantern on a nail."""
    L, W, h = 8.4, 5.2, 2.9
    post, X, Z = (0.34, 0.30, 0.25), L / 2 - 0.3, W / 2 - 0.3
    for q in range(5):
        x = -X + 2 * X * q / 4
        for sg in (-1, 1):
            g.rod((x, -0.5, sg * Z), (x, h, sg * Z), 0.10, LOG, shade(post, q, sg), 7)
            if q in (0, 4):
                g.rod((x, h - 0.9, sg * Z), (x - (1 if q else -1) * 0.8, h - 0.06, sg * Z), 0.05, WOOD, shade(post, q, sg, 'b'), 5)
        g.rod((x, h + 0.02, -Z - 0.25), (x, h + 0.02, Z + 0.25), 0.075, LOG, shade(post, q, 't'), 6)
        g.rod((x, h, 0), (x, h + 1.55, 0), 0.06, WOOD, shade(post, q, 'k'), 5)
        for sg in (-1, 1):
            g.rod((x, h + 1.58, 0), (x, h - 0.15, sg * (W / 2 + 0.4)), 0.05, WOOD, shade(post, q, sg, 'r'), 5)
    for sg in (-1, 1):
        g.rod((-L / 2 - 0.2, h - 0.10, sg * Z), (L / 2 + 0.2, h - 0.10, sg * Z), 0.08, LOG, shade(post, sg, 'p'), 6)
        P = lambda u, v, d=0.0: (-L / 2 - 0.35 + (L + 0.7) * u, h + 1.66 - 1.85 * v + d, sg * (W / 2 + 0.55) * v)
        n, m = 9, 4                                               # the sheets of slate, each a little over the next one; three are gone
        for a in range(n):
            for b in range(m):
                if (a, b) in (((2, 1), (6, 2)) if sg > 0 else ((4, 0), (4, 1))):
                    continue
                d = 0.012 * (b % 2) + 0.007 * (a % 2)
                g.quad([P(a / n, b / m, 0.02 + d), P((a + 1) / n, b / m, 0.02 + d), P((a + 1) / n, (b + 1.08) / m, 0.045 + d), P(a / n, (b + 1.08) / m, 0.045 + d)], 'k16_dt_ex_roof_slate', shade((0.46, 0.47, 0.44), sg, a, b, by=0.12))
    for q in range(24):                                           # boards at the weather side
        if q in (7, 15, 16):
            continue
        x = -X + 2 * X * q / 24
        g.box(x, 0.12 + 0.1 * h01('pb', q), -Z - 0.135, x + 2 * X / 24 - 0.02, h - 0.2, -Z - 0.108, WOOD, shade(OLD, 'pb', q, by=0.2))
    rows = []
    for v, (y, z) in enumerate(((0.0, 0.55), (1.25, 0.35), (1.95, -0.25), (2.3, -1.2), (2.2, -2.05))):
        rows.append([(-X + 0.25 + 4.6 * q / 9, max(0.0, y + (0.22 * (h01('hb', v, q) - 0.5) if v else 0)) * (1.0 - 0.30 * (q / 9) ** 3), z + 0.3 * (h01('hc', v, q) - 0.5)) for q in range(10)])
    cloth(g, rows, HAY, (1.0, 0.88, 0.60), 'hb', by=0.16)
    for c in (0, 9):
        g.quad([r[c] for r in rows] + [(rows[-1][c][0], 0.0, -2.05)], HAY, (0.80, 0.70, 0.48))
    for x in (0.9, 1.3):
        g.rod((x, 0.0, 0.9), (x, 2.75, -0.35), 0.03, WOOD, OLD, 5)
    for q in range(8):
        t = (q + 0.7) / 8.5
        g.rod((0.9, 2.75 * t, 0.9 - 1.25 * t), (1.3, 2.75 * t, 0.9 - 1.25 * t), 0.018, WOOD, OLD, 4)
    crate(g, 2.9, 0.9, 0.3, 0.9, 0.55, 0.5, KHAKI)
    crate(g, 2.2, 1.35, 1.2, 0.7, 0.45, 0.4, OLD)
    cloth(g, [[(2.1 + 0.45 * q, 0.10 + 0.05 * h01('pl', k, q), -1.9 + 0.3 * k) for q in range(5)] for k in range(4)], CLOTH, (0.30, 0.27, 0.34), 'pl')        # somebody sleeps here
    g.tube(X - 0.02, Z - 0.16, 1.55, 1.75, 0.05, 0.05, METAL, (0.5, 0.42, 0.18), 8)
    g.rod((X - 0.02, 1.75, Z - 0.16), (X - 0.02, 1.95, Z - 0.05), 0.006, WIRE, STEEL, 3)


def breastwork(g):
    """A firing line of the guard, 9 m: a bank of earth before a wall of stakes and boards, a row of sandbags with two gaps, boxes, a step to shoot from. The enemy comes from +z."""
    for q in range(9):
        _mound(g, 1.15, 1.25, 0.90 - 0.08 * h01('bk', q), 'k16_dt_rd_dirt', (0.34, 0.27, 0.21), 11, x=-4.2 + 1.05 * q, z=0.75 + 0.14 * (q % 2), seed=('bk', q))
    for q in range(10):
        x = -4.55 + 9.1 * q / 9
        g.rod((x, -0.3, -0.24), (x + 0.03, 0.98 + 0.08 * h01('sk', q), -0.19), 0.045, WOOD, shade((0.45, 0.38, 0.30), q), 6)
    for k in range(4):
        for a, b in ((-4.6, -1.52), (-1.505, 1.505), (1.52, 4.6)):
            plank(g, (a, 0.12 + 0.225 * k, -0.135 + 0.008 * (k % 2)), (b, 0.12 + 0.225 * k + 0.008 * (h01('bp', k, a) - 0.5), -0.135 + 0.008 * (k % 2)), 0.21, 0.03, shade(OLD, 'bp', k, a, by=0.2), flat=False)
    for k in range(3):
        for q in range(16 - k):
            x = -4.3 + 0.565 * q + 0.28 * (k % 2)
            if k and (abs(x + 2.2) < 0.45 or abs(x - 2.3) < 0.45):
                continue
            sack(g, x, 0.90 + 0.168 * k, 0.16 + 0.02 * (q % 2), 0.10 * (h01('bs', k, q) - 0.5), ('bs', k, q))
    for q in range(3):
        plank(g, (-4.3, 0.24, -0.62 - 0.2 * q), (4.3, 0.24, -0.62 - 0.2 * q), 0.185, 0.04, shade(OLD, 'st', q))
    for x in (-3.9, -1.4, 1.2, 3.9):
        g.box(x - 0.06, -0.1, -1.1, x + 0.06, 0.218, -0.5, WOOD, DARK, skip='yY')
    crate(g, -0.6, -1.75, 0.15, 0.9, 0.42, 0.32, OLIVE, lid=False)
    crate(g, 0.55, -1.65, -0.2, 0.9, 0.42, 0.32, OLIVE)
    for q in range(34):                                           # empty cases on the step and behind it
        x, z = -3.6 + 7.2 * h01('cs', q), -0.55 - 0.9 * h01('cs', q, 1)
        y, t = (0.268 if z > -1.1 else 0.012), TAU * h01('cs', q, 2)
        g.rod((x, y, z), (x + 0.04 * math.cos(t), y, z + 0.04 * math.sin(t)), 0.006, METAL, (0.60, 0.45, 0.14), 4)


def target(g):
    """A man cut out of a board, on two stakes, full of holes."""
    for x in (-0.16, 0.16):
        g.rod((x, -0.3, -0.03), (x, 0.95, -0.03), 0.02, WOOD, DARK, 5)
    pts = [(-0.22, 0.45), (0.22, 0.45), (0.25, 1.35), (0.13, 1.47), (0.06, 1.50), (0.12, 1.60), (0.11, 1.74), (0.0, 1.82), (-0.11, 1.74), (-0.12, 1.60), (-0.06, 1.50), (-0.13, 1.47), (-0.25, 1.35)]
    g.quad([(x, y, 0.012) for x, y in pts], WOOD, (0.55, 0.52, 0.46))
    g.quad([(x, y, -0.006) for x, y in pts][::-1], WOOD, (0.40, 0.36, 0.30))
    ring = [(0.13 * math.cos(TAU * k / 12), 1.12 + 0.13 * math.sin(TAU * k / 12), 0.017) for k in range(12)]
    g.quad(ring, METAL, (0.50, 0.06, 0.05))
    for q in range(11):
        x, y, r = 0.36 * (h01('tg', q) - 0.5), 0.75 + 0.95 * h01('tg', q, 1), 0.009 + 0.004 * h01('tg', q, 2)
        if abs(x) > 0.1 and y > 1.4:
            continue
        g.quad([(x + r * math.cos(TAU * k / 6), y + r * math.sin(TAU * k / 6), 0.022) for k in range(6)], METAL, BLACK)


def firing_bench(g):
    """A table to shoot from, a seat, tins on a rail, a board with the shots of each man."""
    for q in range(4):
        plank(g, (-0.9, 0.80, -0.28 + 0.19 * q), (0.9, 0.80, -0.28 + 0.19 * q), 0.18, 0.04, shade(OLD, 'fb', q))
    for x in (-0.75, 0.75):
        for z in (-0.25, 0.25):
            g.rod((x * 1.05, -0.2, z * 1.1), (x, 0.775, z), 0.04, WOOD, DARK, 5)
    for k, (x, y) in enumerate(((-0.1, 0.0), (0.45, 0.0), (0.18, 0.17))):
        sack(g, x, 0.822 + y, 0.10, 0.08 * k, ('fs', k))
    plank(g, (-0.5, 0.45, -0.95), (0.5, 0.45, -0.95), 0.26, 0.04, OLD)
    for x in (-0.4, 0.4):
        g.box(x - 0.04, -0.1, -1.05, x + 0.04, 0.428, -0.85, WOOD, DARK, skip='yY')
    for x in (1.5, 3.3):
        g.rod((x, -0.3, 0.2), (x, 1.045, 0.2), 0.035, WOOD, DARK, 5)
    plank(g, (1.4, 1.07, 0.2), (3.4, 1.07, 0.2), 0.12, 0.035, OLD)
    for q in range(7):
        g.tube(1.6 + 0.26 * q, 0.2, 1.088, 1.20, 0.04, 0.04, METAL, shade((ZINC, RED, ZINC, BLUE)[q % 4], q), 8)
    g.box(-1.9, 0.9, -0.02, -1.3, 1.7, 0.0, WOOD, CREAM)
    for x in (-1.85, -1.35):
        g.rod((x, -0.3, -0.045), (x, 1.75, -0.045), 0.025, WOOD, DARK, 5)
    for q in range(5):
        g.quad([(-1.84, 1.58 - 0.13 * q, 0.006), (-1.84 + 0.12 + 0.35 * h01('sc', q), 1.58 - 0.13 * q, 0.006), (-1.84 + 0.12 + 0.35 * h01('sc', q), 1.61 - 0.13 * q, 0.006), (-1.84, 1.61 - 0.13 * q, 0.006)], METAL, (0.10, 0.09, 0.09))


def street_gate(g):
    """The people of a street made a gate of farm gates and sheet: two leaves over 6 m of road, one of them open, barbed wire, a lamp, tins that rattle."""
    def leaf(x, z, yaw, L, key):
        at = (x, 0.0, z, yaw)
        for y in (0.30, 0.75, 1.20, 1.62):
            g.rod(_at(at, (0.05, y, 0)), _at(at, (L, y, 0)), 0.024, METAL, STEEL, 6)
        for u in (0.05, L / 2, L - 0.02):
            g.rod(_at(at, (u, 0.16, 0)), _at(at, (u, 1.68, 0)), 0.03, METAL, STEEL, 6)
        g.rod(_at(at, (0.1, 0.34, 0)), _at(at, (L / 2 - 0.05, 1.58, 0)), 0.018, METAL, STEEL, 5)
        n = max(2, int(L / 0.62))
        for q in range(n):                                        # sheets of an old roof on it
            if h01(key, q, 'no') < 0.18:
                continue
            a, b = 0.08 + (L - 0.12) * q / n, 0.08 + (L - 0.12) * (q + 1) / n - 0.015
            g.box(a, 0.24 + 0.09 * h01(key, q), 0.034 + 0.008 * (q % 2), b, 1.42 + 0.22 * h01(key, q, 1), 0.042 + 0.008 * (q % 2), (SHEET, RUST, SHEET)[q % 3], shade((0.62, 0.62, 0.58), key, q, by=0.25), at=at)
        for u in np.linspace(0.3, L - 0.3, 4):
            g.tube(*(_at(at, (u, 0, -0.07))[i] for i in (0, 2)), 0.86, 0.97, 0.04, 0.04, METAL, shade(ZINC, key, u), 7)
            g.rod(_at(at, (u, 0.97, -0.07)), _at(at, (u, 1.19, -0.03)), 0.004, WIRE, STEEL, 3, cap=False)
    for x in (-3.3, 3.3):
        g.rod((x, -0.5, 0), (x, 2.15, 0), 0.11, LOG, (0.33, 0.28, 0.23), 8)
        g.rod((x, 1.5, -0.05), (x * 1.06, -0.1, -1.25), 0.06, LOG, (0.33, 0.28, 0.23), 6)
    leaf(-3.18, 0.0, 0.0, 3.05, 'la')
    leaf(3.18, 0.0, math.pi - 1.42, 2.95, 'lb')                   # a car goes through
    for k in range(2):                                            # wire in coils over the closed leaf
        P = [(-3.15 + 3.0 * q / 40, 1.82 + 0.17 * math.sin(0.95 * q + 2 * k), 0.17 * math.cos(0.95 * q + 2 * k)) for q in range(41)]
        for a, b in zip(P, P[1:]):
            g.rod(a, b, 0.006, WIRE, STEEL, 3, cap=False)
    g.rod((3.3, 2.0, 0.08), (3.3, 2.0, 0.38), 0.014, RUST, WHITE, 5)
    lathe(g, [(0.05, 1.62), (0.06, 1.65), (0.045, 1.70), (0.05, 1.86), (0.065, 1.89), (0.02, 1.96)], METAL, (0.45, 0.10, 0.07), 8, 3.3, 0.36, 'lamp')
    for sg in (-1, 1):                                            # boards and a bed net from the post to the fence
        for q in range(3):
            plank(g, (sg * 3.35, 0.35 + 0.42 * q, 0.13), (sg * 4.6, 0.30 + 0.42 * q + 0.08 * h01('sb', sg, q), 0.10), 0.19, 0.028, shade(OLD, 'sb', sg, q, by=0.2), flat=False)
        g.rod((sg * 4.5, -0.3, 0.03), (sg * 4.5, 1.45, 0.03), 0.05, WOOD, DARK, 6)
    for q in range(3):
        sack(g, -2.5 + 0.56 * q, 0.0, -0.45, 0.05 * q, ('sg', q))
    sack(g, -2.2, 0.172, -0.45, 0.1, ('sg', 9))


def household_heap(g):
    """What somebody threw out of a house in an hour: a sofa on its back, a wardrobe with open doors, a television, chairs, a carpet, boxes. 4.5 x 2.6 m."""
    FAB, WD = CLOTH, 'k16_dt_ex_boards_v'
    at = (-1.0, 0.0, 0.1, 0.35)                                   # the sofa
    brown = (0.30, 0.17, 0.11)
    for x0, y0, z0, x1, y1, z1 in ((-0.95, 0.10, -0.40, 0.95, 0.44, 0.42), (-0.95, 0.44, -0.42, 0.95, 0.92, -0.20), (-1.12, 0.06, -0.43, -0.955, 0.66, 0.44), (0.955, 0.06, -0.43, 1.12, 0.66, 0.44)):
        g.box(x0, y0, z0, x1, y1, z1, FAB, shade(brown, x0, y0), at=at, skip='y' if y0 > 0.4 else '')
    for q in range(2):
        g.box(-0.93 + 0.95 * q, 0.446, -0.19, -0.03 + 0.95 * q, 0.57 - 0.05 * q, 0.43, FAB, shade(brown, 'cu', q, by=0.25), at=at, skip='y')
    for x in (-1.0, 1.0):
        g.box(x - 0.04, -0.05, 0.28, x + 0.04, 0.056, 0.36, WOOD, DARK, at=at, skip='yY')
    at = (1.15, 0.0, -0.45, -0.25)                                # the wardrobe lies on its back, one door up
    wood = (0.42, 0.28, 0.17)
    g.box(-0.95, 0.0, -0.6, 0.95, 0.05, 0.6, WD, wood, at=at, skip='y')
    for a, b in (((-0.95, -0.6), (0.95, -0.57)), ((-0.95, 0.57), (0.95, 0.6)), ((-0.95, -0.565), (-0.92, 0.565)), ((0.92, -0.565), (0.95, 0.565))):
        g.box(a[0], 0.05, a[1], b[0], 0.55, b[1], WD, shade(wood, a), at=at, skip='y')
    g.box(-0.94, 0.555, 0.01, 0.94, 0.575, 0.59, WD, shade(wood, 'd1'), at=at)
    P = [_at(at, p) for p in ((-0.94, 0.57, -0.59), (0.94, 0.57, -0.59), (0.94, 1.10, -0.80), (-0.94, 1.10, -0.80))]
    g.quad(P, WD, shade(wood, 'd2'))
    g.quad([(x, y, z - 0.022) for x, y, z in P][::-1], WD, shade(wood, 'd3'))
    cloth(g, [[_at(at, (-0.75 + 0.3 * q, 0.10 + 0.30 * h01('cl', k, q), -0.5 + 0.28 * k)) for q in range(6)] for k in range(4)], FAB, (0.34, 0.20, 0.26), 'cl', by=0.3)
    at = (0.1, 0.0, 1.15, 2.7)                                    # the television, its glass broken
    g.box(-0.33, 0.0, -0.22, 0.33, 0.48, 0.2, WOOD, (0.25, 0.16, 0.10), at=at, skip='y')
    g.box(-0.29, 0.05, 0.19, 0.15, 0.43, 0.215, METAL, (0.10, 0.11, 0.11), at=at, skip='z')
    g.box(0.18, 0.05, 0.19, 0.30, 0.43, 0.21, METAL, (0.35, 0.34, 0.31), at=at, skip='z')
    for x, a in ((-0.1, 2.2), (0.1, 0.9)):
        g.rod(_at(at, (x * 0.3, 0.47, -0.05)), _at(at, (x * 5, 1.0, -0.05)), 0.005, METAL, ZINC, 4)
    for k, (x, z, yaw, lie) in enumerate(((-2.0, 1.1, 0.6, False), (2.15, 0.75, 2.2, True))):
        c = (0.36, 0.24, 0.15)                                    # two chairs of a kitchen, one on its side
        R = (lambda p: _at((x, 0.0, z, yaw), p)) if not lie else (lambda p: _at((x, 0.21, z, yaw), (p[1] - 0.4, p[0], p[2])))
        for lx in (-0.18, 0.18):
            g.rod(R((lx, 0.0, 0.18)), R((lx, 0.44, 0.17)), 0.017, WOOD, c, 5)
            g.rod(R((lx, 0.0, -0.20)), R((lx * 0.95, 0.90, -0.22)), 0.018, WOOD, c, 5)
        plank(g, R((0, 0.455, -0.20)), R((0, 0.455, 0.20)), 0.42, 0.028, shade(c, k), flat=not lie)
        for h in (0.66, 0.82):
            g.rod(R((-0.175, h, -0.212)), R((0.175, h, -0.212)), 0.02, WOOD, c, 5)
    g.rod((-2.35, 0.13, -0.95), (-0.35, 0.14, -1.25), 0.13, FAB, (0.42, 0.13, 0.10), 11)          # the carpet, rolled
    g.rod((-2.36, 0.13, -0.948), (-0.34, 0.14, -1.252), 0.05, FAB, (0.55, 0.42, 0.25), 8)
    for q, (x, z, a, w) in enumerate(((-0.35, -0.75, 0.3, 0.42), (-2.15, 0.35, 1.0, 0.38), (1.05, 1.35, 0.1, 0.46))):
        g.box(-w / 2, 0.0, -w * 0.4, w / 2, 0.32, w * 0.4, WOOD, (0.52, 0.42, 0.29), at=(x, 0.0, z, a), skip='yY')
        cloth(g, [[_at((x, 0, z, a), (-w * 0.46 + w * 0.46 * i, 0.27 + 0.10 * h01('bx', q, i, j), w * 0.37 * (j - 1))) for i in range(3)] for j in range(3)], FAB, ((0.5, 0.5, 0.45), (0.25, 0.30, 0.42), (0.55, 0.50, 0.30))[q], ('bx', q), by=0.25)
    for q in range(12):                                           # photos, papers
        x, z, t = -2.2 + 4.6 * h01('ph', q), 1.5 + 0.9 * h01('ph', q, 1), TAU * h01('ph', q, 2)
        c, n, r = math.cos(t) * 0.07, math.sin(t) * 0.07, 0.016 + 0.006 * q
        g.quad([(x - c, r, z - n), (x + 0.7 * n, r, z - 0.7 * c), (x + c, r, z + n), (x - 0.7 * n, r, z + 0.7 * c)][::-1], METAL, ((0.75, 0.74, 0.70), (0.45, 0.42, 0.38))[q % 2])


def watch_post(g):
    """A deck of boards on four posts, 2.8 m up, at the corner of a street: sheets of iron as a parapet, a chair, a rail to beat the alarm, a ladder."""
    H, a = 2.8, 1.05
    for x in (-a, a):
        for z in (-a, a):
            g.rod((x * 1.12, -0.5, z * 1.12), (x, H + 1.0 + (1.15 if z < 0 else 0.9), z), 0.075, LOG, shade((0.34, 0.29, 0.24), x, z), 7)
    for k in range(4):
        c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[k]
        P = lambda u, v, y: (c * u + s * v, y, -s * u + c * v)
        g.rod(P(-a - 0.15, a, H - 0.13 - 0.02 * (k % 2)), P(a + 0.15, a, H - 0.13 - 0.02 * (k % 2)), 0.06, LOG, shade((0.34, 0.29, 0.24), k), 6)
        if k != 2:
            g.rod(P(-a * 1.1, a * 1.1, 0.45), P(a, a, H - 0.5), 0.035, WOOD, shade(DARK, k), 5)
            n = 3
            for q in range(n):
                x0, x1 = -a + 2 * a * q / n + 0.01, -a + 2 * a * (q + 1) / n - 0.01
                lo, hi = H + 0.10 + 0.05 * h01('wp', k, q), H + 0.98 + 0.12 * h01('wp', k, q, 1)
                g.box(x0, lo, a + 0.085 + 0.006 * (q % 2), x1, hi, a + 0.093 + 0.006 * (q % 2), (SHEET, RUST)[(q + k) % 2], shade((0.6, 0.6, 0.56), 'wp', k, q, by=0.2), at=(0, 0, 0, k * math.pi / 2))
        g.rod(P(-a, a, H + 1.02 + 0.012 * k), P(a, a, H + 1.02 + 0.012 * k), 0.03, WOOD, OLD, 5)
    for q in range(11):
        z = -a + 0.02 + 2 * a * q / 10.6
        plank(g, (-a - 0.05 * h01('dk', q), H - 0.03, z), (a + 0.06 * h01('dk', q, 1), H - 0.03, z), 0.18, 0.035, shade(OLD, 'dk', q, by=0.2))
    top = [(-a - 0.3, H + 2.14, -a - 0.3), (a + 0.3, H + 2.14, -a - 0.3), (a + 0.3, H + 1.86, a + 0.35), (-a - 0.3, H + 1.86, a + 0.35)]
    g.quad(top[::-1], SHEET, (0.48, 0.50, 0.48))
    g.quad([(x, y - 0.03, z) for x, y, z in top], WOOD, DARK)
    for x in (-0.28, 0.28):
        g.rod((x - 0.35, -0.1, -a - 1.0), (x - 0.35, H + 0.95, -a - 0.12), 0.032, WOOD, OLD, 5)
    for q in range(10):
        t = (q + 0.8) / 12.5
        y, z = -0.1 + (H + 1.05) * t, -a - 1.0 + 0.88 * t
        g.rod((-0.63, y, z), (-0.07, y, z), 0.02, WOOD, shade(OLD, q), 5)
    g.rod((a + 0.02, H + 1.75, a + 0.25), (a - 0.42, H + 1.74, a + 0.26), 0.012, RUST, WHITE, 5)
    for x in (a - 0.3, a - 0.1):
        g.rod((x, H + 1.74, a + 0.255), (x, H + 1.45, a + 0.255), 0.004, WIRE, STEEL, 3, cap=False)
    g.rod((a - 0.38, H + 1.42, a + 0.255), (a - 0.02, H + 1.42, a + 0.255), 0.035, RUST, WHITE, 6)
    for lx in (-0.18, 0.18):                                      # a chair of a school
        for lz in (-0.17, 0.17):
            g.rod((0.4 + lx, H - 0.02, 0.1 + lz), (0.4 + lx, H + 0.424, 0.1 + lz), 0.012, METAL, STEEL, 5)
        g.rod((0.4 + lx, H + 0.44, -0.07), (0.4 + lx, H + 0.82, -0.12), 0.012, METAL, STEEL, 5)
    g.box(0.19, H + 0.43, -0.09, 0.61, H + 0.45, 0.30, WOOD, (0.55, 0.42, 0.26))
    g.box(0.21, H + 0.62, -0.125, 0.59, H + 0.80, -0.105, WOOD, (0.55, 0.42, 0.26))
    for q in range(5):
        sack(g, -1.1 + 0.55 * q, 0.0, a + 0.55, 0.06 * q, ('ws', q))
    for q in range(4):
        sack(g, -0.82 + 0.55 * q, 0.172, a + 0.55, -0.05 * q, ('wt', q))


def covered_body(g):
    """One who did not get home: a body under a curtain, shoes beside it, two candles, a bunch of asters."""
    L = [(0.0, 0.12, 0.10), (0.30, 0.20, 0.25), (0.75, 0.24, 0.28), (1.2, 0.18, 0.22), (1.62, 0.12, 0.17), (1.78, 0.19, 0.12)]
    rows = [[(-0.9 + s, max(0.018 + 0.004 * (i % 2), hh * math.sin(math.pi * k / 6)), (w + 0.12 + 0.05 * h01('cb', i, k)) * math.cos(math.pi * k / 6)) for k in range(7)] for i, (s, hh, w) in enumerate(L)]
    cloth(g, rows, CLOTH, (0.56, 0.50, 0.42), 'cb', by=0.08)
    for e in (rows[0], rows[-1]):
        g.quad(e, CLOTH, (0.42, 0.37, 0.31))
    for q, (x, z, a) in enumerate(((1.15, 0.25, 0.4), (1.22, 0.02, 1.5))):
        at = (x, 0.0, z, a)
        g.box(-0.13, 0.0, -0.045, 0.13, 0.055, 0.045, METAL, (0.06, 0.05, 0.05), at=at, skip='y')
        g.box(-0.13, 0.055, -0.042, 0.0, 0.10, 0.042, METAL, (0.07, 0.06, 0.05), at=at, skip='y')
    for x, z, h in ((-1.15, 0.2, 0.12), (-1.2, -0.12, 0.09)):
        g.tube(x, z, 0.0, h, 0.032, 0.036, METAL, (0.50, 0.05, 0.04), 7)
    for q in range(5):
        g.rod((-0.25 + 0.02 * q, 0.235 + 0.006 * q, 0.05 * (q - 2)), (0.1, 0.25 + 0.007 * q, 0.02 * (q - 2)), 0.005, HAY, (0.3, 0.45, 0.22), 3, cap=False)
        lathe(g, [(0.0, 0.225 + 0.006 * q), (0.030 + 0.002 * q, 0.245 + 0.006 * q), (0.0, 0.27 + 0.006 * q)], METAL, ((0.35, 0.16, 0.42), (0.70, 0.68, 0.62))[q % 2], 6, -0.27 + 0.02 * q, 0.065 * (q - 2), ('as', q))


def dropped_things(g):
    """A trail of 12 m along a road (z) of what people could not carry any more."""
    def case(x, z, yaw, L, W, H, t, open_=False):
        at = (x, 0.0, z, yaw)
        g.box(-L / 2, 0.0, -W / 2, L / 2, H, W / 2, METAL, t, at=at, skip='y')
        if open_:
            P = [_at(at, p) for p in ((-L / 2, H - 0.01, -W / 2 - 0.005), (L / 2, H - 0.01, -W / 2 - 0.005), (L / 2, H + 0.36, -W / 2 - 0.20), (-L / 2, H + 0.36, -W / 2 - 0.20))]
            g.quad(P, METAL, t)
            cloth(g, [[_at(at, (-L / 2 - 0.05 + (L + 0.1) * i / 4, H + 0.02 + 0.09 * h01('dt', i, j), -W / 2 + 0.05 + (W + 0.25) * j / 3 if j < 3 else W / 2 + 0.35)) for i in range(5)] for j in range(4)], CLOTH, (0.32, 0.36, 0.44), 'dt', by=0.3)
    case(0.2, -5.4, 0.5, 0.66, 0.44, 0.17, lin('#5b3a26'), True)
    case(-0.5, 0.9, 1.9, 0.60, 0.40, 0.16, lin('#3a4a3a'))
    case(0.5, 4.6, 2.5, 0.52, 0.18, 0.38, lin('#7a2a24'))
    lathe(g, [(0.14, 0.0), (0.22, 0.09), (0.20, 0.24), (0.12, 0.35), (0.04, 0.40), (0.08, 0.46)], CLOTH, (0.38, 0.32, 0.24), 9, -0.3, -3.1, 'db', 0.14)
    g.rod((0.5, 0.13, -1.4), (0.78, 0.15, -1.25), 0.13, METAL, ZINC, 9)
    cloth(g, [[(-0.9 + 0.28 * i, 0.03 + 0.09 * h01('bk', i, j), 2.3 + 0.28 * j) for i in range(6)] for j in range(5)], CLOTH, (0.42, 0.20, 0.17), 'bk')
    for k, (x, z, a) in enumerate(((0.3, -4.2, 0.2), (-0.1, -2.1, 2.0), (0.6, 0.0, 1.0), (-0.6, 3.9, 2.8), (0.1, 5.7, 0.9))):
        at = (x, 0.0, z, a)
        g.box(-0.12, 0.0, -0.042, 0.12, 0.05, 0.042, METAL, ((0.07, 0.06, 0.05), (0.35, 0.10, 0.08), (0.12, 0.14, 0.22))[k % 3], at=at, skip='y')
        g.box(-0.12, 0.05, -0.039, 0.0, 0.09, 0.039, METAL, ((0.07, 0.06, 0.05), (0.35, 0.10, 0.08), (0.12, 0.14, 0.22))[k % 3], at=at, skip='y')
    x, z = -0.2, 1.9                                              # a bear
    for px, py, r in ((x, 0.10, 0.10), (x + 0.15, 0.09, 0.07)):
        lathe(g, [(0.0, py - r), (r * 0.8, py - r * 0.5), (r, py), (r * 0.8, py + r * 0.5), (0.0, py + r)], HAY, (0.85, 0.60, 0.40), 8, px, z, ('be', r))
    for dx, dz in ((-0.05, 0.11), (-0.05, -0.11), (0.06, 0.12), (0.06, -0.12), (0.19, 0.055), (0.19, -0.055)):
        lathe(g, [(0.0, 0.03), (0.03, 0.05), (0.03, 0.09), (0.0, 0.11)], HAY, (0.80, 0.56, 0.38), 6, x + dx, z + dz, ('bl', dx, dz))
    g.box(-0.25, 0.0, -0.17, 0.25, 0.30, 0.17, WOOD, (0.50, 0.40, 0.28), at=(0.75, 0, 3.1, 0.7), skip='yY')
    for q in range(8):
        g.tube(0.62 + 0.09 * (q % 4), 3.03 + 0.11 * (q // 4), 0.02, 0.26, 0.036, 0.034, METAL, ((0.20, 0.28, 0.10), (0.35, 0.12, 0.06), (0.45, 0.30, 0.08))[q % 3], 7)


PARTS = {f'dc_{f.__name__}': f for f in (crucifix, stork_nest, well_sweep, water_tower, hay_rack, sauna, jetty, changing_cabin, table_tennis, kiosk, supply_drop, sheet_sign, tape_post, burial, water_point, radio_post, dugout,
                                        log_barrier, guard_fire, conveyor, fuel_tank, stall, bonfire_pole, footbridge, bus_wait, burnt_house, pole_barn, breastwork, target, firing_bench, street_gate, household_heap, watch_post, covered_body, dropped_things)}
PARTS.update(drone_an2.PARTS)
# what stops a player or a car: boxes (x0, y0, z0, x1, y1, z1)
COL = {'dc_crucifix': [(-0.1, 0, -0.1, 0.1, 4.3, 0.1), (-1.18, 0, -1.18, 1.18, 1.0, -1.10), (-1.18, 0, -1.1, -1.10, 1.0, 1.18), (1.10, 0, -1.1, 1.18, 1.0, 1.18), (-1.1, 0, 1.10, -0.2, 1.0, 1.18), (0.2, 0, 1.10, 1.1, 1.0, 1.18)],
       'dc_stork_nest': [(-0.14, 0, -0.14, 0.14, 8.6, 0.14)], 'dc_well_sweep': [(-0.72, 0, -0.72, 0.72, 0.95, 0.72), (2.86, 0, -0.14, 3.14, 3.9, 0.14)],
       'dc_water_tower': [(-1.25, 0, -1.25, 1.25, 0.28, 1.25), (-0.6, 0.28, -0.6, 0.6, 9.2, 0.85), (-1.3, 9.8, -1.3, 1.3, 13.6, 1.3)], 'dc_hay_rack': [(-2.6, 0, -0.95, 2.6, 2.3, 0.95)],
       'dc_sauna': [(-2.6, -0.3, -1.7, 2.6, 0.14, 1.7), (-1.3, 0.14, 1.52, 2.6, 2.3, 1.7), (-1.3, 0.14, -1.7, 2.6, 2.3, -1.52), (2.42, 0.14, -1.55, 2.6, 2.3, 1.55), (-1.3, 0.14, -1.55, -1.14, 2.3, -0.37), (-1.3, 0.14, 0.48, -1.14, 2.3, 1.55), (-1.3, 2.04, -0.37, -1.14, 2.3, 0.48),
                    (0.62, 0.14, -1.55, 0.78, 2.3, -1.12), (0.62, 0.14, -0.40, 0.78, 2.3, 1.55), (1.25, 0.14, -1.2, 1.95, 1.2, -0.35), (1.35, 1.2, -1.05, 1.8, 2.3, -0.6), (0.9, 0.14, 0.9, 2.42, 1.03, 1.52), (-2.56, 0.14, -1.66, -2.44, 2.3, -1.54), (-2.56, 0.14, 1.54, -2.44, 2.3, 1.66),
                    (-2.9, 2.3, -1.9, 2.9, 3.0, 1.9), (-3.35, -0.3, -0.5, -2.6, 0.02, 0.6)],
       'dc_jetty': [(-0.7, 0.2, 0.0, 0.7, 0.39, 6.8)], 'dc_changing_cabin': [(-1.33, 0, -0.93, -1.27, 1.8, 0.93), (-1.33, 0, -0.93, 1.33, 1.8, -0.87), (1.27, 0, -0.93, 1.33, 1.8, 0.93), (-0.55, 0, 0.87, 1.33, 1.8, 0.93), (-0.58, 0, -0.15, -0.52, 1.8, 0.93), (-0.55, 0, -0.18, 0.55, 1.8, -0.12)],
       'dc_table_tennis': [(-1.37, 0, -0.76, 1.37, 0.77, 0.76)],
       'dc_kiosk': [(-1.65, -0.3, -1.15, 1.65, 0.10, 1.15), (-1.6, 0.1, 1.04, 1.6, 0.99, 1.12), (-1.6, 0.99, 1.04, -0.5, 2.4, 1.1), (-1.6, 0.1, -1.1, -1.55, 2.4, 1.1), (1.55, 0.1, -1.1, 1.6, 2.4, 1.1), (-1.6, 0.1, -1.1, 0.35, 2.4, -1.04), (1.25, 0.1, -1.1, 1.6, 2.4, -1.04),
                    (-1.95, 2.45, -1.25, 1.95, 2.55, 1.75), (-1.55, 0.1, -1.04, 0.3, 2.0, -0.72)],
       'dc_supply_drop': [(-0.66, 0, -0.62, 0.66, 1.17, 0.62)], 'dc_sheet_sign': [], 'dc_tape_post': [], 'dc_burial': [(-2.3, 0, -0.6, 2.3, 0.4, 0.6), (-1.4, 0, 2.3, 2.1, 0.35, 3.5)],
       'dc_water_point': [(-1.2, 0, -0.85, 1.2, 0.85, 0.85), (0.95, 0, 1.0, 3.05, 0.88, 1.1)], 'dc_radio_post': [(-0.05, 0, -0.05, 0.05, 8, 0.05), (1.5, 0, 1.35, 3.1, 0.76, 1.95), (1.9, 0, 2.38, 2.6, 0.42, 2.8)],
       'dc_dugout': [(-2.9, 0, -2.2, 2.9, 1.9, -1.15), (-2.6, 0, -1.2, -1.68, 1.9, 1.75), (1.68, 0, -1.2, 2.6, 1.9, 1.75), (-1.7, 0, 1.18, -0.45, 1.0, 1.42), (0.45, 0, 1.18, 1.7, 1.0, 1.42), (-1.7, 1.36, 1.18, -0.45, 1.75, 1.42), (0.45, 1.36, 1.18, 1.7, 1.75, 1.42), (-2.1, 1.74, -1.6, 2.1, 2.25, 1.8),
                     (-1.65, 0, -1.15, 1.65, 0.5, -0.45), (-2.2, 0, 1.6, -0.7, 0.5, 1.95), (0.7, 0, 1.6, 2.2, 0.5, 1.95)],
       'dc_log_barrier': [(-3.3, 0, -0.5, 2.8, 0.78, 0.5)], 'dc_guard_fire': [(-0.3, 0, -0.3, 0.3, 0.5, 0.3), (-1.0, 0, 1.02, 1.0, 0.46, 1.34), (-1.75, 0, -0.5, -1.2, 0.7, 0.1)],
       'dc_conveyor': [(-4.3, 0, -0.9, -2.9, 0.7, 0.9), (-3.0, 0.3, -0.35, -1.0, 1.7, 0.35), (-1.0, 0.9, -0.35, 1.0, 2.7, 0.35), (0.0, 0, -1.05, 0.82, 0.84, 1.05), (3.3, 0, -0.9, 5.7, 0.55, 1.1)],
       'dc_fuel_tank': [(-2.7, 0.95, -1.0, 2.7, 3.0, 1.0), (-1.9, 0, -0.85, -1.4, 1.1, 0.85), (1.4, 0, -0.85, 1.9, 1.1, 0.85), (2.15, 0, 1.35, 2.45, 1.05, 1.6), (3.0, 0, -0.9, 4.25, 0.88, 0.4)],
       'dc_stall': [(-1.15, 0, -0.4, 1.15, 0.8, 0.4)], 'dc_bonfire_pole': [(-0.12, 0, -0.12, 0.12, 6.4, 0.12)], 'dc_footbridge': [(-0.68, 0.0, -2.9, 0.68, 0.28, 2.9), (0.55, 0.28, -2.8, 0.65, 1.15, 2.8)], 'dc_bus_wait': [(-1.2, 0, -0.3, 0.9, 0.5, 0.75)]}
COL.update({'dc_burnt_house': [(-4.7, 0, -3.45, 4.7, 0.4, -3.05), (-4.7, 0.4, -3.38, -1.6, 2.2, -3.12), (-4.7, 0, -3.45, -4.3, 0.4, 3.45), (-4.63, 0.4, -3.4, -4.37, 2.2, -0.4), (4.3, 0, -3.45, 4.7, 0.4, 3.45), (0.9, 0, 3.05, 4.7, 0.4, 3.45), (-4.7, 0, 3.05, -0.5, 0.4, 3.45), (-0.8, 0, -3.25, -0.4, 0.4, 0.4),
                                (0.55, 0, -1.9, 2.05, 1.55, 0.1), (0.94, 1.55, -0.8, 1.64, 5.6, -0.18), (-3.4, 0, -2.6, -1.4, 0.55, -1.6)],
            'dc_pole_barn': [(x - 0.1, 0, sg * 2.3 - 0.1, x + 0.1, 2.9, sg * 2.3 + 0.1) for x in (-3.9, -1.95, 0.0, 1.95, 3.9) for sg in (-1, 1)] + [(-3.9, 0, -2.45, 3.9, 2.7, -2.38), (-3.65, 0, -2.1, 1.0, 1.9, 0.3), (2.4, 0, 0.6, 3.4, 0.5, 1.2), (-4.55, 3.0, -3.1, 4.55, 3.2, -1.9), (-4.55, 3.0, 1.9, 4.55, 3.2, 3.1), (-4.55, 4.2, -0.6, 4.55, 4.5, 0.6)],
            'dc_breastwork': [(-4.7, 0, -0.27, 4.7, 1.08, 1.0), (-4.6, 1.0, 0.0, -2.65, 1.42, 0.34), (-1.75, 1.0, 0.0, 1.85, 1.42, 0.34), (2.75, 1.0, 0.0, 4.5, 1.42, 0.34), (-4.3, 0, -1.12, 4.3, 0.26, -0.5), (-1.05, 0, -1.98, 1.0, 0.33, -1.45)],
            'dc_target': [(-0.22, 0, -0.05, 0.22, 1.8, 0.03)], 'dc_firing_bench': [(-0.9, 0, -0.38, 0.9, 0.82, 0.38), (1.4, 0, 0.14, 3.4, 1.09, 0.26), (-1.9, 0.9, -0.06, -1.3, 1.7, 0.02)]})
COL.update({'dc_street_gate': [(-3.42, 0, -0.12, -3.18, 2.1, 0.12), (3.18, 0, -0.12, 3.42, 2.1, 0.12), (-3.18, 0.1, -0.06, -0.12, 1.7, 0.08), (2.66, 0.1, -3.0, 3.24, 1.7, -0.05), (-4.65, 0, 0.0, -3.4, 1.4, 0.16), (3.4, 0, 0.0, 4.65, 1.4, 0.16), (-2.8, 0, -0.62, -1.1, 0.34, -0.28)],
            'dc_household_heap': [(-2.0, 0, -0.55, 0.05, 0.75, 0.75), (0.15, 0, -1.25, 2.15, 0.6, 0.35), (-0.3, 0, 0.9, 0.5, 0.5, 1.4), (-2.4, 0, -1.3, -0.3, 0.27, -0.85)],
            'dc_watch_post': [(x - 0.09, 0, z - 0.09, x + 0.09, 4.8, z + 0.09) for x in (-1.1, 1.1) for z in (-1.1, 1.1)] + [(-1.1, 2.72, -1.1, 1.1, 2.82, 1.1), (-1.1, 2.82, 1.05, 1.1, 3.85, 1.16), (-1.16, 2.82, -1.05, -1.05, 3.85, 1.1), (1.05, 2.82, -1.05, 1.16, 3.85, 1.1), (-1.4, 0, 1.4, 1.4, 0.34, 1.8)],
            'dc_covered_body': [], 'dc_dropped_things': []})
COL.update(drone_an2.COL)
RADIUS = {'dc_crucifix': 1.8, 'dc_stork_nest': 0.5, 'dc_well_sweep': 3.2, 'dc_water_tower': 1.6, 'dc_hay_rack': 2.9, 'dc_sauna': 3.4, 'dc_jetty': 0.9, 'dc_changing_cabin': 1.7, 'dc_table_tennis': 1.9, 'dc_kiosk': 2.3, 'dc_supply_drop': 1.2, 'dc_sheet_sign': 1.0, 'dc_tape_post': 0.3,
          'dc_burial': 3.6, 'dc_water_point': 2.4, 'dc_radio_post': 2.0, 'dc_dugout': 4.4, 'dc_log_barrier': 3.0, 'dc_guard_fire': 1.8, 'dc_conveyor': 4.4, 'dc_fuel_tank': 3.4, 'dc_stall': 1.5, 'dc_bonfire_pole': 2.5, 'dc_footbridge': 1.2, 'dc_bus_wait': 1.6}
RADIUS.update({'dc_burnt_house': 6.2, 'dc_pole_barn': 5.2, 'dc_breastwork': 4.6, 'dc_target': 0.4, 'dc_firing_bench': 1.8})
RADIUS.update({'dc_street_gate': 3.0, 'dc_household_heap': 2.3, 'dc_watch_post': 1.8, 'dc_covered_body': 1.0, 'dc_dropped_things': 0.9})
RADIUS.update(drone_an2.RADIUS)
