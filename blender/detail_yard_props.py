"""The things in the yards (blender/detail_yard.py), late October 2011 in a small town that was Soviet for 50 years.
PARTS = {name: build(g)}: the parts `inst_yt_<name>` (game frame: y up, the origin on the ground in the middle, x = the
length, the front looks to +z), g = detail_street.Shape. SIZE = the length and the width of the part: the instance is
stretched to the measured ones. COL = collision boxes, HIGH = how much of the height follows the size.
What is painted is white here when PAINT names a colour for it: the instance brings the paint. All is invented.
"""
import math

import detail_field_props as fp
from detail_field_props import BRICK, CONCRETE, DARK, GREY, HAY, METAL, MESH, OLD, RUST, WIRE, WOOD, h01, lin, shade

FILM = 'k16_dt_st_film'                      # the foil of a greenhouse: transparent
BLACK, STEEL, ZINC = (0.045, 0.045, 0.045), (0.36, 0.37, 0.38), (0.62, 0.64, 0.66)
WHITE = (1.0, 1.0, 1.0)
EARTH = (0.42, 0.34, 0.28)


def extrude(g, poly, z0, z1, mat, tint, sides=None, caps=True):
    """A plate with the outline `poly` [(x, y)] from z0 to z1; sides: {edge: tint} for edges of another colour, None = no face."""
    for k, (a, b) in enumerate(zip(poly, poly[1:] + poly[:1])):
        t = (sides or {}).get(k, tint)
        if t is not None:
            g.quad([(a[0], a[1], z1), (b[0], b[1], z1), (b[0], b[1], z0), (a[0], a[1], z0)][::-1], mat, t)
    if caps:
        g.quad([(x, y, z1) for x, y in poly], mat, tint)
        g.quad([(x, y, z0) for x, y in poly][::-1], mat, tint)


def boards(g, x0, x1, y0, y1, z, n, tint, key, mat=WOOD):
    """A wall of upright boards in the plane z."""
    for q in range(n):
        a, b = x0 + (x1 - x0) * q / n, x0 + (x1 - x0) * (q + 1) / n - 0.006
        g.quad([(a, y0, z), (b, y0, z), (b, y1, z), (a, y1, z)], mat, shade(tint, key, q, by=0.10))


def gable(g, L, W, y0, y1, mat, tint, over=0.12, t=0.035):
    """A gable roof over L x W with the ridge along x."""
    for sg in (-1, 1):
        a = [(-L / 2 - over, y1, 0.0), (L / 2 + over, y1, 0.0), (L / 2 + over, y0 - 0.06, sg * (W / 2 + over)), (-L / 2 - over, y0 - 0.06, sg * (W / 2 + over))]
        g.quad(a, mat, tint)
        g.quad([(x, y - t, z) for x, y, z in a], mat, tuple(0.7 * c for c in tint))
        g.quad([a[3], a[2], (a[2][0], a[2][1] - t, a[2][2]), (a[3][0], a[3][1] - t, a[3][2])], mat, tint)
        for q in (0, 1):
            e, f = a[q], a[3 - q]
            g.quad([e, f, (f[0], f[1] - t, f[2]), (e[0], e[1] - t, e[2])], mat, tint)


def cabin(g, L, W, h, tint, key, roof=(0.42, 0.42, 0.42), door=True, slope=0.35):
    """A small board house with a lean-to roof that falls to the back."""
    g.box(-L / 2 - 0.03, -0.28, -W / 2 - 0.03, L / 2 + 0.03, 0.06, W / 2 + 0.03, CONCRETE, (0.7, 0.7, 0.68), skip='y')
    y = lambda z: h - slope * (0.5 - z / W)
    n = max(4, int(L / 0.24))
    d0, d1 = (-0.38, 0.38) if door else (0, 0)
    for a, b in ((-L / 2, d0), (d1, L / 2)) if door else ((-L / 2, L / 2),):
        boards(g, a, b, 0.06, y(W / 2) - 0.02, W / 2, max(1, int(round(n * (b - a) / L))), tint, (key, 'f', a))
    boards(g, -L / 2, L / 2, 0.06, y(-W / 2) - 0.02, -W / 2, n, tint, (key, 'b'))
    for sg in (-1, 1):
        m = max(3, int(W / 0.24))
        for q in range(m):
            a, b = -W / 2 + W * q / m, -W / 2 + W * (q + 1) / m - 0.006
            g.quad([(sg * L / 2, 0.06, a), (sg * L / 2, 0.06, b), (sg * L / 2, y(b) - 0.02, b), (sg * L / 2, y(a) - 0.02, a)], WOOD, shade(tint, key, sg, q, by=0.10))
    if door:
        g.quad([(d0, y(W / 2) - 0.30, W / 2), (d1, y(W / 2) - 0.30, W / 2), (d1, y(W / 2) - 0.02, W / 2), (d0, y(W / 2) - 0.02, W / 2)], WOOD, tint)
        boards(g, d0 + 0.01, d1 - 0.01, 0.09, y(W / 2) - 0.31, W / 2 - 0.03, 4, tuple(0.72 * c for c in tint), (key, 'd'))
        for yy in (0.45, y(W / 2) - 0.65):
            g.box(d0 + 0.05, yy, W / 2 - 0.024, d1 - 0.05, yy + 0.07, W / 2 + 0.004, WOOD, tuple(0.6 * c for c in tint), skip='z')
        g.box(d1 - 0.12, 1.02, W / 2 - 0.022, d1 - 0.08, 1.16, W / 2 + 0.03, METAL, BLACK, skip='z')
    o = 0.16
    top = [(-L / 2 - o, y(W / 2) + 0.03, W / 2 + o), (L / 2 + o, y(W / 2) + 0.03, W / 2 + o), (L / 2 + o, y(-W / 2) - 0.03, -W / 2 - o), (-L / 2 - o, y(-W / 2) - 0.03, -W / 2 - o)]
    low = [(a, b - 0.045, c) for a, b, c in top]
    g.quad(top, METAL, roof)
    g.quad(low, WOOD, DARK)
    for q in range(4):
        g.quad([top[q], top[(q + 1) % 4], low[(q + 1) % 4], low[q]], METAL, roof)


# ---- what grows under glass and what is stored

def bent(g, x, pts, r, mat, tint):
    """One lath through the points (z, y) in the plane x. Its corners are mitred: two bars that end in each other have faces almost in one plane."""
    rings = []
    for k, (z, y) in enumerate(pts):
        ways = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts[max(0, k - 1):k + 2], pts[max(0, k - 1) + 1:k + 2])]
        N = [(-dy / math.hypot(dz, dy), dz / math.hypot(dz, dy)) for dz, dy in ways]
        n = (sum(q[0] for q in N), sum(q[1] for q in N))
        m = math.hypot(*n)
        n = (n[0] / m, n[1] / m)
        out = r / (n[0] * N[0][0] + n[1] * N[0][1])                  # the lath keeps its thickness in the corner
        rings.append([(x + r, y, z), (x, y + n[1] * out, z + n[0] * out), (x - r, y, z), (x, y - n[1] * out, z - n[0] * out)])
    for a, b in zip(rings, rings[1:]):
        for q in range(4):
            g.quad([a[q], a[(q + 1) % 4], b[(q + 1) % 4], b[q]], mat, tint)


def greenhouse(g, L=5.0, n=5):
    """A home-made greenhouse: a frame of laths, foil nailed on it, a door in the end; the tomatoes are dead."""
    W, h, top = 2.8, 1.55, 2.25
    prof = [(-W / 2, 0.0), (-W / 2, h), (-W / 4, h + 0.45), (0.0, top), (W / 4, h + 0.45), (W / 2, h), (W / 2, 0.0)]
    xs = [-L / 2 + L * q / n for q in range(n + 1)]
    for x in xs:
        bent(g, x, [(z, y if y else -0.25) for z, y in prof], 0.024, WOOD, OLD)
    for z, y in prof[1:-1]:
        g.rod((-L / 2, y, z), (L / 2, y, z), 0.018, WOOD, OLD, 4, cap=False)
    for sg in (-1, 1):
        g.box(-L / 2, -0.25, sg * (W / 2 + 0.03) - 0.02, L / 2, 0.22, sg * (W / 2 + 0.03) + 0.02, WOOD, DARK, skip='y')
    k = 1.018
    for a in range(n):
        for (z0, y0), (z1, y1) in zip(prof, prof[1:]):
            sag = 0.02 * h01(a, z0)
            g.quad([(xs[a], y0 * k, z0 * k), (xs[a + 1], y0 * k, z0 * k), (xs[a + 1], y1 * k - sag, z1 * k), (xs[a], y1 * k - sag, z1 * k)], FILM, WHITE)
    for sg in (-1, 1):
        x = sg * (L / 2 + 0.03)
        for z0, z1 in ((-W / 2, -0.42), (0.42, W / 2)) if sg > 0 else ((-W / 2, 0.0), (0.0, W / 2)):
            y = lambda z: next(b[1] + (a[1] - b[1]) * (b[0] - z) / (b[0] - a[0]) for a, b in zip(prof[1:-1], prof[2:]) if a[0] <= z <= b[0])
            zz = [z0] + [p[0] for p in prof[2:-2] if z0 < p[0] < z1] + [z1]
            g.quad([(x, 0.05, z0), (x, 0.05, z1)] + [(x, y(z), z) for z in zz[::-1]], FILM, WHITE)
    x = L / 2 + 0.05                                                 # the door stands open
    for a, b in (((x, 0.08, 0.42), (x + 0.55, 0.08, 1.0)), ((x, 1.85, 0.42), (x + 0.55, 1.85, 1.0)), ((x, 0.08, 0.42), (x, 1.85, 0.42)), ((x + 0.55, 0.08, 1.0), (x + 0.55, 1.85, 1.0)), ((x, 0.08, 0.42), (x + 0.55, 1.85, 1.0))):
        g.rod(a, b, 0.02, WOOD, OLD, 4)
    g.quad([(x + 0.004, 0.1, 0.43), (x + 0.554, 0.1, 1.01), (x + 0.554, 1.83, 1.01), (x + 0.004, 1.83, 0.43)], FILM, WHITE)
    for sg in (-1, 1):
        g.box(-L / 2 + 0.1, 0.0, sg * 0.85 - 0.42, L / 2 - 0.2, 0.10 + 0.006 * sg, sg * 0.85 + 0.42, CONCRETE, (0.17, 0.13, 0.10), skip='y')
        m = 7 if L < 8 else 11
        for q in range(m):
            p = (-0.42 * L + 0.82 * L * q / (m - 1), 0.08, sg * (0.85 + 0.2 * (h01(q, sg) - 0.5)))
            t = (p[0] + 0.12 * (h01(q, sg, 'x') - 0.5), 1.0 + 0.5 * h01(q, sg, 'h'), p[2])
            g.rod(p, t, 0.012, WOOD, OLD, 3, cap=False)
            for j in range(3):
                a, y = 2.4 * j + q, 0.35 + 0.3 * j
                g.quad([(t[0], y, t[2]), (t[0] + 0.2 * math.cos(a), y - 0.16, t[2] + 0.2 * math.sin(a)), (t[0] + 0.1 * math.cos(a + 0.8), y - 0.26, t[2] + 0.1 * math.sin(a + 0.8))], HAY, (0.5, 0.42, 0.33))


def greenhouse_long(g):
    greenhouse(g, 12.5, 9)


def cold_frame(g):
    L, W = 2.4, 1.2
    y = lambda z: 0.36 - 0.16 * (z / W + 0.5)
    for z in (-W / 2, W / 2):
        g.box(-L / 2, -0.2, z - 0.025, L / 2, y(z) - 0.012, z + 0.025, WOOD, OLD, skip='y')
    for x in (-L / 2, L / 2):
        extrude(g, [(-W / 2 + 0.03, -0.2), (W / 2 - 0.03, -0.2), (W / 2 - 0.03, y(W / 2) - 0.012), (-W / 2 + 0.03, y(-W / 2) - 0.012)], x - 0.02, x + 0.02, WOOD, OLD)
        # turned: the plate of `extrude` stands across
        q = g.by[WOOD]
        q['V'][-24:] = [(c, b, a) for a, b, c in q['V'][-24:]]
    g.quad([(-L / 2 + 0.03, 0.05, -W / 2 + 0.03), (L / 2 - 0.03, 0.05, -W / 2 + 0.03), (L / 2 - 0.03, 0.05, W / 2 - 0.03), (-L / 2 + 0.03, 0.05, W / 2 - 0.03)], CONCRETE, (0.15, 0.12, 0.09))
    for q in range(3):                                               # old window sashes, one is pushed open
        a, b, d = -L / 2 + 0.8 * q + 0.01, -L / 2 + 0.8 * (q + 1) - 0.01, 0.35 if q == 1 else 0.0
        P = lambda x, z: (x, y(z) + 0.012 + d * 0.5 * (0.5 - z / W) * 0.6, z)
        for (x0, z0), (x1, z1) in (((a, -W / 2), (b, -W / 2)), ((a, W / 2), (b, W / 2)), ((a, -W / 2), (a, W / 2)), ((b, -W / 2), (b, W / 2)), (((a + b) / 2, -W / 2), ((a + b) / 2, W / 2))):
            g.rod(P(x0, z0), P(x1, z1), 0.022, WOOD, (0.85, 0.85, 0.82), 4)
        g.quad([P(a, W / 2), P(b, W / 2), P(b, -W / 2), P(a, -W / 2)], FILM, (0.9, 1.0, 1.0))


def woodpile(g):
    """Split birch between two posts under a sheet of slate."""
    L, W, h = 3.0, 0.8, 1.35
    for sg in (-1, 1):
        for z in (-W / 2 + 0.06, W / 2 - 0.06):
            g.box(sg * L / 2 - 0.04, -0.25, z - 0.04, sg * L / 2 + 0.04, h + 0.12 + 0.12 * (z > 0), z + 0.04, WOOD, DARK, skip='y')
    g.box(-L / 2 + 0.05, 0.06, -W / 2 + 0.05, L / 2 - 0.05, h - 0.05, W / 2 - 0.05, WOOD, (0.16, 0.13, 0.10), skip='y')
    rows, n = 9, 20
    for r in range(rows):
        for q in range(n):
            a, b = h01(r, q), h01(q, r)
            x, y, s = -L / 2 + 0.12 + (L - 0.24) * (q + 0.5 + 0.35 * (a - 0.5)) / n, 0.08 + (h - 0.12) * (r + 0.5) / rows, 0.062 + 0.018 * b
            t = 6.28 * a
            for sg in (-1, 1):
                z = sg * (W / 2 - 0.03 + 0.0045 * (q % 3 + 3 * (r % 3)))          # the ends of neighbours never share a plane
                m = 3 if b < 0.6 else 4
                g.quad([(x + s * math.cos(t + 6.283 * k / m), y + s * math.sin(t + 6.283 * k / m), z) for k in range(m)], WOOD, shade((1.0, 0.86, 0.62) if b < 0.75 else (0.75, 0.72, 0.68), r, q, sg, by=0.22))
    top = [(-L / 2 - 0.15, h + 0.10, -W / 2 - 0.15), (L / 2 + 0.15, h + 0.10, -W / 2 - 0.15), (L / 2 + 0.15, h + 0.27, W / 2 + 0.15), (-L / 2 - 0.15, h + 0.27, W / 2 + 0.15)]
    g.quad(top[::-1], CONCRETE, (0.42, 0.42, 0.42))
    g.quad([(x, y - 0.03, z) for x, y, z in top], CONCRETE, (0.3, 0.3, 0.3))


def compost(g):
    L, W = 1.5, 1.3
    for x in (-L / 2, L / 2):
        for z in (-W / 2, W / 2):
            g.box(x - 0.04, -0.25, z - 0.04, x + 0.04, 0.92, z + 0.04, WOOD, DARK, skip='y')
    for k in range(5):
        y = 0.04 + 0.175 * k
        for sg in (-1, 1):
            if sg < 0 or k < 3:
                g.box(-L / 2 + 0.045, y, sg * W / 2 - 0.014, L / 2 - 0.045, y + 0.13, sg * W / 2 + 0.014, WOOD, shade(OLD, k, sg), skip='xX')
            g.box(sg * L / 2 - 0.014, y, -W / 2 + 0.045, sg * L / 2 + 0.014, y + 0.13, W / 2 - 0.045, WOOD, shade(OLD, k, sg, 1), skip='zZ')
    fp._mound(g, L / 2 - 0.08, W / 2 - 0.08, 0.72, HAY, (0.50, 0.38, 0.30), 10, seed='c')
    for q in range(14):
        a, r = 2.4 * q, 0.5 * math.sqrt(h01(q))
        x, z = r * math.cos(a), r * math.sin(a)
        y = 0.72 * (1 - (r / 0.75) ** 2) + 0.03
        g.quad([(x - 0.07, y, z), (x, y + 0.03 * h01(q, 1), z + 0.06), (x + 0.07, y - 0.01, z), (x, y + 0.02, z - 0.06)], CONCRETE, ((0.12, 0.17, 0.05), (0.35, 0.18, 0.05), (0.14, 0.09, 0.05))[q % 3])


def cellar(g):
    """A mound of earth over a vault with a door: potatoes and jars for the winter."""
    L, W = 3.0, 2.4
    n = 9
    arc = lambda x, s: [(x, max(-0.12, 1.45 * s * math.sin(math.pi * k / n) - 0.06), W / 2 * (0.75 + 0.35 * s) * math.cos(math.pi * k / n)) for k in range(n + 1)]
    xs = ((-L / 2, 0.25), (-L / 2 + 0.6, 0.85), (0.2, 1.0), (L / 2 - 0.35, 0.95))
    R = [arc(*p) for p in xs]
    for a, b in zip(R, R[1:]):
        for k in range(n):
            g.quad([a[k], a[k + 1], b[k + 1], b[k]], HAY, shade((0.36, 0.48, 0.26), k, a[0][0], by=0.10))
    g.quad(R[0], HAY, (0.36, 0.46, 0.26))
    x = L / 2 - 0.38
    g.box(x, -0.25, -0.95, x + 0.16, 1.05, 0.95, BRICK, (0.85, 0.85, 0.85), skip='y')
    g.box(x, 1.05, -0.62, x + 0.16, 1.62, 0.62, BRICK, (0.85, 0.85, 0.85), skip='yY')
    g.box(x - 0.05, 1.62, -0.72, x + 0.24, 1.68, 0.72, CONCRETE, (0.7, 0.7, 0.68))
    q0 = x + 0.17
    for k in range(4):
        a, b = -0.40 + 0.2 * k, -0.40 + 0.2 * (k + 1) - 0.008
        g.quad([(q0, 0.03, a), (q0, 0.03, b), (q0, 1.45, b), (q0, 1.45, a)], WOOD, shade((0.45, 0.32, 0.24), k))
    for y in (0.3, 1.15):
        g.box(q0 + 0.004, y, -0.36, q0 + 0.012, y + 0.05, 0.36, METAL, BLACK, skip='x')
    g.box(q0 + 0.005, 0.70, 0.24, q0 + 0.04, 0.84, 0.30, METAL, STEEL, skip='x')


# ---- small houses

def shed_small(g):
    cabin(g, 3.0, 2.2, 2.15, WHITE, 'shed')


def outhouse(g):
    cabin(g, 1.15, 1.25, 2.05, WHITE, 'wc', slope=0.25)
    n = 9                                                            # the heart of the door is a round hole here
    g.quad([(0.07 * math.cos(6.283 * k / n), 1.52 + 0.07 * math.sin(6.283 * k / n), 0.625 + 0.012) for k in range(n)], METAL, BLACK)


def dog_house(g):
    L, W, h = 1.1, 0.85, 0.72
    g.box(-L / 2, -0.12, -W / 2, L / 2, 0.08, W / 2, WOOD, DARK, skip='y')
    y = lambda z: h - 0.12 * abs(z) / (W / 2)
    for sg in (-1, 1):
        boards(g, -L / 2, L / 2, 0.08, h - 0.14, sg * W / 2, 6, WHITE, ('dog', sg))
    for sg in (-1, 1):
        x = sg * L / 2
        g.quad([(x, 0.08, -W / 2), (x, 0.08, W / 2), (x, h - 0.14, W / 2), (x, h + 0.16, 0), (x, h - 0.14, -W / 2)], WOOD, WHITE)
    x = L / 2 + 0.006
    g.quad([(x, 0.10, -0.17), (x, 0.10, 0.17), (x, 0.42, 0.17), (x, 0.52, 0.0), (x, 0.42, -0.17)], METAL, BLACK)
    gable(g, L, W, h - 0.08, h + 0.22, METAL, (0.40, 0.40, 0.40), over=0.09)
    g.tube(0.74, 0.32, 0.0, 0.07, 0.13, 0.15, METAL, ZINC, 9, cap=False)
    g.quad([(0.74 + 0.12 * math.cos(0.7 * k), 0.035, 0.32 + 0.12 * math.sin(0.7 * k)) for k in range(9)], METAL, (0.25, 0.27, 0.28))


def arbour(g):
    """An open summer house: a floor, lattice, benches, a tent roof."""
    a, h = 1.4, 2.15
    g.box(-a, -0.25, -a, a, 0.12, a, WOOD, (0.55, 0.5, 0.45), skip='y')
    for x in (-a + 0.06, a - 0.06):
        for z in (-a + 0.06, a - 0.06):
            g.box(x - 0.05, 0.12, z - 0.05, x + 0.05, h, z + 0.05, WOOD, WHITE, skip='yY')
    for k in range(4):
        c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[k]
        P = lambda u, v, y: (c * u + s * v, y, -s * u + c * v)
        z = a - 0.06
        parts = ((-a + 0.12, a - 0.12),) if k else ((-a + 0.12, -0.48), (0.48, a - 0.12))
        for u0, u1 in parts:
            g.rod(P(u0, z, 0.88), P(u1, z, 0.88), 0.03, WOOD, WHITE, 4, cap=False)
            n = max(2, int((u1 - u0) / 0.2))
            for q in range(n):
                u = u0 + (u1 - u0) * (q + 0.5) / n
                g.rod(P(u, z, 0.14), P(u, z, 0.86), 0.014, WOOD, WHITE, 4, cap=False)
        g.rod(P(-a, z, h - 0.05), P(a, z, h - 0.05), 0.04, WOOD, WHITE, 4, cap=False)
        if k:
            q = [P(-a + 0.2 + 0.05 * k, z - 0.10, 0.52 + 0.004 * k), P(a - 0.2 - 0.05 * k, z - 0.10, 0.52 + 0.004 * k), P(a - 0.5 - 0.05 * k, z - 0.45, 0.52 + 0.004 * k), P(-a + 0.5 + 0.05 * k, z - 0.45, 0.52 + 0.004 * k)]
            g.quad(q, WOOD, (0.7, 0.62, 0.5))
        e = a + 0.28
        g.quad([P(-e, e, h - 0.08), P(e, e, h - 0.08), (0, h + 0.85, 0)], METAL, (0.38, 0.20, 0.15))


def carport(g):
    L, W = 5.5, 3.0
    for x in (-L / 2 + 0.15, 0.0, L / 2 - 0.15):
        for sg in (-1, 1):
            g.rod((x, -0.3, sg * (W / 2 - 0.1)), (x, 2.12 + 0.16 * sg, sg * (W / 2 - 0.1)), 0.045, METAL, STEEL, 6, cap=False)
        g.rod((x, 1.96, -W / 2 - 0.1), (x, 2.30, W / 2 + 0.1), 0.035, METAL, STEEL, 4)
    n = 22
    top = lambda x, z, d: (x, 2.19 + 0.17 * z / (W / 2) + d, z)
    for q in range(n):
        x0, x1 = -L / 2 - 0.15 + (L + 0.3) * q / n, -L / 2 - 0.15 + (L + 0.3) * (q + 1) / n
        d0, d1 = (0.0, 0.05) if q % 2 else (0.05, 0.0)
        g.quad([top(x0, W / 2 + 0.2, d0), top(x1, W / 2 + 0.2, d1), top(x1, -W / 2 - 0.2, d1), top(x0, -W / 2 - 0.2, d0)], CONCRETE, shade((0.52, 0.52, 0.51), q, by=0.07))


# ---- for the people

def bench(g):
    for x in (-0.6, 0.6):
        g.box(x - 0.05, -0.2, -0.16, x + 0.05, 0.42, 0.14, WOOD, DARK, skip='yY')
        g.box(x - 0.03, 0.42, -0.21, x + 0.03, 0.86, -0.165, WOOD, DARK, skip='y')
    for k in range(3):
        g.box(-0.8, 0.42, -0.15 + 0.115 * k, 0.8, 0.455, -0.045 + 0.115 * k, WOOD, shade(WHITE, 'b', k, by=0.08))
    for y in (0.58, 0.74):
        g.box(-0.8, y, -0.16, 0.8, y + 0.10, -0.135, WOOD, shade(WHITE, 'r', y, by=0.08))


def table(g):
    for x in (-0.55, 0.55):
        for z in (-0.28, 0.28):
            g.rod((x, -0.2, z), (x, 0.70, z), 0.035, WOOD, DARK, 6, cap=False)
    for k in range(5):
        g.box(-0.7, 0.70, -0.39 + 0.158 * k, 0.7, 0.735, -0.39 + 0.158 * k + 0.15, WOOD, shade(OLD, 't', k))
    for sg in (-1, 1):
        for x in (-0.5, 0.5):
            g.rod((x, -0.2, sg * 0.72), (x, 0.40, sg * 0.72), 0.045, WOOD, DARK, 6, cap=False)
        g.box(-0.7, 0.40, sg * 0.72 - 0.12, 0.7, 0.44, sg * 0.72 + 0.12, WOOD, shade(OLD, 's', sg))


def swing(g):
    """A child's swing of water pipes, painted."""
    h = 2.1
    for x in (-1.05, 1.05):
        for z in (-0.62, 0.62):
            g.rod((x + 0.04 * z, -0.2, z), (x + 0.04 * z, h, 0.0), 0.024, METAL, WHITE, 6, cap=False)
    g.rod((-1.12, h, 0), (1.12, h, 0), 0.027, METAL, WHITE, 6)
    for x in (-0.26, 0.26):
        g.rod((x, h - 0.02, 0.0), (x, 0.50, 0.12), 0.009, METAL, STEEL, 4, cap=False)
    g.box(-0.30, 0.47, 0.02, 0.30, 0.50, 0.24, WOOD, OLD)


def clothes_line(g):
    for x in (-2.4, 2.4):
        g.rod((x, -0.3, 0), (x, 2.0, 0), 0.03, METAL, STEEL, 6)
        g.rod((x, 1.94, -0.45), (x, 1.94, 0.45), 0.022, METAL, STEEL, 5)
    for z in (-0.4, 0.0, 0.4):
        P = [(x, 1.95 - 0.10 * (1 - (x / 2.4) ** 2), z) for x in (-2.4, -1.2, 0.0, 1.2, 2.4)]
        for a, b in zip(P, P[1:]):
            g.rod(a, b, 0.004, WIRE, (0.8, 0.8, 0.8), 3, cap=False)
    # the washing of the week: a sheet, a shirt, trousers, towels
    y = lambda x: 1.94 - 0.10 * (1 - (x / 2.4) ** 2)
    for x0, x1, z, d, t in ((-1.9, -0.6, 0.0, 1.05, (0.82, 0.83, 0.86)), (-0.35, 0.25, 0.4, 0.62, (0.30, 0.38, 0.55)), (0.55, 0.95, 0.0, 0.9, (0.16, 0.17, 0.20)), (1.2, 1.65, 0.4, 0.7, (0.70, 0.34, 0.26)), (-1.6, -1.2, 0.4, 0.55, (0.75, 0.70, 0.50))):
        n = 3
        for q in range(n):
            a, b = x0 + (x1 - x0) * q / n, x0 + (x1 - x0) * (q + 1) / n
            w = lambda v: 0.05 * math.sin(5 * v + z)
            g.quad([(a, y(a), z), (b, y(b), z), (b, y(b) - d, z + w(b)), (a, y(a) - d, z + w(a))], CONCRETE, t)


def sandpit(g):
    a = 0.9
    for k in range(4):
        g.box(-a, -0.15, a - 0.06, a - 0.066, 0.20 + 0.004 * k, a, WOOD, (0.30, 0.55, 0.75), skip='y', at=(0, 0, 0, k * math.pi / 2))
    b = a - 0.065
    g.quad([(-b, 0.045, -b), (b, 0.045, -b), (b, 0.045, b), (-b, 0.045, b)], CONCRETE, (0.55, 0.45, 0.30))
    fp._mound(g, a - 0.08, a - 0.08, 0.17, CONCRETE, (0.62, 0.50, 0.33), 10, seed='sand')
    g.tube(0.35, 0.3, 0.13, 0.29, 0.06, 0.085, METAL, (0.55, 0.06, 0.05), 8, cap=False)
    g.rod((-0.3, 0.13, 0.35), (-0.12, 0.20, 0.5), 0.016, METAL, (0.08, 0.25, 0.5), 4)


def grill(g):
    for x in (-0.33, 0.33):
        for z in (-0.17, 0.17):
            g.rod((x * 1.15, -0.1, z * 1.2), (x, 0.62, z), 0.012, METAL, BLACK, 4, cap=False)
    g.box(-0.38, 0.62, -0.19, 0.38, 0.80, 0.19, RUST, (1.0, 0.9, 0.85), skip='Y')
    g.quad([(-0.36, 0.70, -0.17), (0.36, 0.70, -0.17), (0.36, 0.70, 0.17), (-0.36, 0.70, 0.17)], CONCRETE, (0.20, 0.19, 0.19))
    for q in range(5):
        x = -0.28 + 0.14 * q
        g.rod((x, 0.812, -0.26), (x + 0.02, 0.812, 0.24), 0.005, METAL, STEEL, 3)


# ---- vehicles

def _car(g, low, cab, W, axle, r, glass, seed):
    """low = the outline of the body [(x, y)], cab = that of the roof with the windows, axle = the x of the wheels."""
    extrude(g, low, -W / 2, W / 2, METAL, WHITE)
    w = W / 2 - 0.13
    n = len(cab)
    base = [(x, y, W / 2 - 0.05) for x, y in cab]
    top = max(y for _, y in cab)
    P = lambda k, sg: (cab[k][0], cab[k][1], sg * (W / 2 - 0.04 if cab[k][1] < top - 0.05 else w))
    for k in range(n - 1):                                           # the screens and the roof
        a, b = cab[k], cab[k + 1]
        flat = abs(a[1] - b[1]) < 0.09
        g.quad([P(k, 1), P(k + 1, 1), P(k + 1, -1), P(k, -1)], METAL, WHITE if flat else glass)
        if not flat:                                                 # the pillars beside the screen
            for sg in (-1, 1):
                p, q = P(k, sg), P(k + 1, sg)
                g.quad([(p[0], p[1] + 0.009, p[2]), (q[0], q[1] + 0.009, q[2]), (q[0], q[1] + 0.009, q[2] - sg * 0.07), (p[0], p[1] + 0.009, p[2] - sg * 0.07)], METAL, WHITE)
    for sg in (-1, 1):
        g.quad([P(k, sg) for k in range(n)], METAL, WHITE)
        c = [sum(p[q] for p in cab) / n for q in (0, 1)]
        for half in (-1, 1):                                         # the side windows, dark, a little outside
            q = [(c[0] + 0.02 * half, cab[0][1] + 0.05), (c[0] + 0.02 * half, top - 0.07)]
            far = [p for p in cab if (p[0] - c[0]) * half > 0]
            lowp, highp = min(far, key=lambda p: p[1]), max(far, key=lambda p: p[1])
            u = lambda p, f: p[0] - half * f
            t = lambda y: (y - cab[0][1]) / (top - cab[0][1])
            z = lambda y: sg * (W / 2 - 0.04 - (0.09) * t(y) + 0.008)
            f = [(q[0][0], q[0][1]), (q[1][0], q[1][1]), (u(highp, 0.05), top - 0.07), (u(lowp, 0.20), cab[0][1] + 0.05)]
            g.quad([(x, y, z(y)) for x, y in f], METAL, glass)
    for x in axle:
        for sg in (-1, 1):
            zc = sg * (W / 2 - 0.07)
            g.wheel(x, r - 0.02, zc - 0.085, zc + 0.095, r, METAL, BLACK, 12)
            m = 10
            g.quad([(x + 0.55 * r * math.cos(6.283 * k / m), r - 0.02 + 0.55 * r * math.sin(6.283 * k / m), zc + sg * (0.101 if sg > 0 else 0.091)) for k in range(m)], METAL, ZINC)
    x0, x1 = min(p[0] for p in low), max(p[0] for p in low)
    for x, s in ((x0, -1), (x1, 1)):                                 # bumpers, lamps, number plate without a number
        g.box(min(x, x + s * 0.09), 0.36, -W / 2 + 0.02, max(x, x + s * 0.09), 0.47, W / 2 - 0.02, METAL, ZINC)
        for sg in (-1, 1):
            zc = sg * (W / 2 - 0.24)
            if s < 0:
                m = 10
                g.quad([(x - 0.012, 0.62 + 0.085 * math.cos(6.283 * k / m), zc + 0.085 * math.sin(6.283 * k / m)) for k in range(m)], METAL, (0.9, 0.9, 0.85))
            else:
                g.quad([(x + 0.012, 0.55, zc - 0.13), (x + 0.012, 0.55, zc + 0.13), (x + 0.012, 0.69, zc + 0.13), (x + 0.012, 0.69, zc - 0.13)], METAL, (0.35, 0.02, 0.015))
    g.quad([(x0 - 0.012, 0.55, -0.42), (x0 - 0.012, 0.55, 0.42), (x0 - 0.012, 0.68, 0.42), (x0 - 0.012, 0.68, -0.42)], METAL, BLACK)


def car_lada(g):
    """A boxy saloon of the seventies; the front looks to -x."""
    low = [(-2.0, 0.32), (-1.62, 0.24), (-0.95, 0.24), (0.95, 0.24), (1.62, 0.24), (2.0, 0.32), (2.02, 0.80), (1.12, 0.87), (-0.80, 0.87), (-1.98, 0.76)]
    cab = [(-0.80, 0.865), (-0.32, 1.38), (0.82, 1.38), (1.22, 0.865)]
    _car(g, low, cab, 1.60, (-1.24, 1.18), 0.29, (0.05, 0.06, 0.065), 'lada')


def car_old(g):
    """A round small car that has not driven for years: flat tyres, on bricks behind."""
    low = [(-1.85, 0.36), (-1.45, 0.24), (1.45, 0.26), (1.85, 0.40), (1.88, 0.66), (1.62, 0.84), (1.05, 0.90), (-0.78, 0.88), (-1.62, 0.80), (-1.86, 0.62)]
    cab = [(-0.72, 0.875), (-0.34, 1.30), (0.10, 1.39), (0.62, 1.34), (1.10, 0.895)]
    _car(g, low, cab, 1.52, (-1.15, 1.10), 0.27, (0.10, 0.11, 0.11), 'old')
    for z in (-0.5, 0.5):
        for k in range(2):
            g.box(1.32, -0.05 + 0.13 * k, z - 0.13, 1.57, 0.08 + 0.13 * k - 0.006, z + 0.13, BRICK, shade((0.9, 0.85, 0.8), z, k))
    g.quad([(-1.0, 0.8875, -0.3), (-0.75, 0.8925, 0.1), (-1.05, 0.8855, 0.42), (-1.4, 0.849, 0.2), (-1.35, 0.853, -0.2)], RUST, (1.0, 0.9, 0.8))


def trailer(g):
    L, W = 1.75, 1.15
    g.box(-L / 2, 0.42, -W / 2, L / 2, 0.47, W / 2, METAL, STEEL)
    for sg in (-1, 1):
        g.box(-L / 2, 0.47, sg * W / 2 - 0.012, L / 2, 0.80, sg * W / 2 + 0.012, METAL, WHITE, skip='y')
        g.box(sg * L / 2 - 0.012, 0.47, -W / 2 + 0.014, sg * L / 2 + 0.012, 0.80, W / 2 - 0.014, METAL, WHITE, skip='yzZ')
        g.wheel(0.1, 0.27, sg * (W / 2 + 0.13) - 0.07, sg * (W / 2 + 0.13) + 0.07, 0.28, METAL, BLACK, 12)
        g.box(-0.24, 0.57, sg * (W / 2 + 0.13) - 0.09, 0.44, 0.60, sg * (W / 2 + 0.13) + 0.09, METAL, WHITE)
        g.rod((L / 2, 0.40, sg * 0.4), (L / 2 + 0.75, 0.40, 0.0), 0.03, METAL, STEEL, 4)
    g.rod((L / 2 + 0.7, 0.38, 0), (L / 2 + 0.7, -0.05, 0), 0.025, METAL, STEEL, 5)
    g.quad([(-L / 2 + 0.05, 0.62, -W / 2 + 0.05), (L / 2 - 0.05, 0.62, -W / 2 + 0.05), (L / 2 - 0.05, 0.66, W / 2 - 0.05), (-L / 2 + 0.05, 0.66, W / 2 - 0.05)], HAY, (0.5, 0.42, 0.3))


def boat(g):
    """A rowing boat, keel up on two blocks."""
    st = ((-1.9, 0.02, 0.36), (-1.2, 0.46, 0.55), (-0.2, 0.64, 0.62), (0.9, 0.60, 0.60), (1.75, 0.44, 0.52))
    prof = lambda x, w, h: [(x, 0.16, -w), (x, 0.16 + 0.55 * h, -0.94 * w), (x, 0.16 + 0.95 * h, -0.5 * w), (x, 0.18 + h, 0.0), (x, 0.16 + 0.95 * h, 0.5 * w), (x, 0.16 + 0.55 * h, 0.94 * w), (x, 0.16, w)]
    R = [prof(*s) for s in st]
    for a, b in zip(R, R[1:]):
        for k in range(6):
            g.quad([a[k], a[k + 1], b[k + 1], b[k]], METAL, shade(WHITE, k, a[0][0], by=0.05))
    g.quad(R[-1], METAL, WHITE)
    g.rod((-1.86, 0.55, 0), (-0.2, 0.83, 0), 0.025, WOOD, DARK, 4)
    g.rod((-0.2, 0.83, 0), (1.75, 0.73, 0), 0.025, WOOD, DARK, 4)
    for x in (-1.1, 1.0):
        g.box(x - 0.1, -0.1, -0.7, x + 0.1, 0.155, 0.7, WOOD, DARK, skip='y')


def tractor(g):
    """A small tractor of a collective farm that ended in a yard; the front looks to -x."""
    g.box(-1.45, 0.62, -0.26, -0.15, 1.12, 0.26, METAL, WHITE)
    g.box(-1.47, 0.66, -0.20, -1.456, 1.06, 0.20, METAL, BLACK, skip='X')
    g.box(-1.30, 0.42, -0.16, 0.95, 0.615, 0.16, METAL, STEEL)
    g.rod((-0.75, 1.09, 0.12), (-0.75, 1.75, 0.12), 0.03, METAL, BLACK, 6)
    g.box(0.15, 0.62, -0.48, 1.00, 0.80, 0.48, METAL, WHITE)
    g.box(0.42, 0.80, -0.20, 0.80, 0.90, 0.20, METAL, BLACK, skip='y')
    g.box(0.74, 0.905, -0.20, 0.80, 1.18, 0.20, METAL, BLACK, skip='y')
    g.rod((0.02, 1.05, 0), (0.22, 1.28, 0), 0.015, METAL, BLACK, 4)
    n = 10
    ring = [(0.22 + 0.10 * math.cos(6.283 * k / n), 1.28 + 0.12 * math.cos(6.283 * k / n), 0.18 * math.sin(6.283 * k / n)) for k in range(n)]
    for a, b in zip(ring, ring[1:] + ring[:1]):
        g.rod(a, b, 0.011, METAL, BLACK, 3, cap=False)
    for sg in (-1, 1):
        g.wheel(0.62, 0.58, sg * 0.63 - 0.13, sg * 0.63 + 0.13, 0.60, METAL, BLACK, 16)
        g.wheel(-1.12, 0.33, sg * 0.55 - 0.08, sg * 0.55 + 0.08, 0.34, METAL, BLACK, 12)
        for x, y, r, w in ((0.62, 0.58, 0.33, 0.138), (-1.12, 0.33, 0.19, 0.088)):
            g.quad([(x + r * math.cos(6.283 * k / n), y + r * math.sin(6.283 * k / n), sg * (0.63 if x > 0 else 0.55) + sg * w) for k in range(n)], METAL, (0.55, 0.12, 0.05))
        a = [(0.62 + 0.70 * math.cos(t), 0.60 + 0.70 * math.sin(t)) for t in (0.5, 1.0, 1.57, 2.2, 2.8)]
        for p, q in zip(a, a[1:]):
            g.quad([(p[0], p[1], sg * 0.485), (q[0], q[1], sg * 0.485), (q[0], q[1], sg * 0.78), (p[0], p[1], sg * 0.78)], METAL, WHITE)


# ---- building material, junk, the household

def concrete_rings(g):
    n = 14
    for x, z, y in ((-0.58, 0.0, 0.0), (0.58, 0.04, 0.0), (-0.52, 0.02, 0.62)):
        c = lambda r, yy: [(x + r * math.cos(6.283 * k / n), yy, z + r * math.sin(6.283 * k / n)) for k in range(n)]
        lo, hi, li, hi2 = c(0.54, y - (0.1 if y == 0 else 0)), c(0.54, y + 0.60), c(0.45, y + 0.10), c(0.45, y + 0.60)
        for k in range(n):
            m = (k + 1) % n
            t = shade(GREY, x, k // 3, by=0.08)
            g.quad([lo[k], lo[m], hi[m], hi[k]], CONCRETE, t)
            g.quad([hi[k], hi[m], hi2[m], hi2[k]], CONCRETE, t)
            g.quad([li[k], li[m], hi2[m], hi2[k]], CONCRETE, tuple(0.7 * v for v in t))
        g.quad(li, CONCRETE, (0.22, 0.2, 0.18))


def brick_pile(g):
    for lay in range(6):
        y = 0.02 + 0.071 * lay
        nx, nz = (4, 4) if lay < 4 else (3 if lay == 4 else 2, 3)
        for i in range(nx):
            for k in range(nz):
                if lay == 3 and h01(i, k) < 0.3:
                    continue
                if lay < 2 and 0 < i < 3 and 0 < k < 3:                  # inside the pile
                    continue
                j = 0.012 * (h01(lay, i, k) - 0.5)
                g.box(-0.62 + 0.25 * i + j, y - (0.08 if lay == 0 else 0), -0.48 + 0.24 * k + j, -0.62 + 0.25 * i + 0.24 + j, y + 0.066, -0.48 + 0.24 * k + 0.225 + j, BRICK, shade((0.95, 0.90, 0.85), lay, i, k), skip='y')
    for q in range(3):
        g.box(-0.12, 0.0, -0.06, 0.12, 0.068, 0.06, BRICK, shade((0.9, 0.85, 0.8), 'l', q), at=(-0.35 + 0.42 * q, 0.0, 0.66, 1.1 * q + 0.3), skip='y')


def timber_pile(g):
    L = 4.0
    for x in (-1.3, 1.3):
        g.box(x - 0.06, -0.15, -0.55, x + 0.06, 0.10, 0.55, WOOD, DARK, skip='y')
    for lay in range(4):
        for k in range(5 - (lay > 2) * 2):
            z, d = -0.5 + 0.21 * k + 0.004 * lay, 0.10 * (h01(lay, k) - 0.5)
            y = 0.105 + 0.075 * lay
            g.box(-L / 2 + d, y, z, L / 2 + d, y + 0.06, z + 0.17, WOOD, shade((0.88, 0.76, 0.56) if lay else OLD, lay, k))
    y = 0.415
    a = [(-L / 2 - 0.1, y, -0.62), (0.3, y + 0.015, -0.62), (0.3, y + 0.015, 0.6), (-L / 2 - 0.1, y, 0.6)]
    g.quad(a, METAL, (0.30, 0.31, 0.32))
    g.quad([a[3], a[2], (0.3, y - 0.2, 0.66), (-L / 2 - 0.1, y - 0.24, 0.66)], METAL, (0.27, 0.28, 0.29))


def gas_tank(g):
    """The steel cupboard for two gas bottles at the wall of a kitchen."""
    L, W, h = 0.95, 0.5, 1.25
    g.box(-L / 2, -0.2, -W / 2, L / 2, 0.06, W / 2, CONCRETE, (0.7, 0.7, 0.68), skip='y')
    g.box(-L / 2 + 0.02, 0.06, -W / 2 + 0.02, L / 2 - 0.02, h, W / 2 - 0.02, METAL, WHITE, skip='y')
    for sg in (-1, 1):
        a, b = sorted((sg * 0.012, sg * (L / 2 - 0.04)))
        g.box(a, 0.10, W / 2 - 0.02, b, h - 0.05, W / 2 - 0.004, METAL, tuple(0.9 * c for c in WHITE), skip='z')
        for q in range(4):
            y = 0.22 + 0.06 * q
            g.quad([(a + 0.08, y, W / 2 + 0.002), (b - 0.08, y, W / 2 + 0.002), (b - 0.08, y + 0.025, W / 2 + 0.002), (a + 0.08, y + 0.025, W / 2 + 0.002)], METAL, BLACK)
    g.quad([(-0.12, 0.86, W / 2 + 0.003), (0.12, 0.86, W / 2 + 0.003), (0.12, 1.0, W / 2 + 0.003), (-0.12, 1.0, W / 2 + 0.003)], METAL, (0.5, 0.03, 0.02))
    g.box(-L / 2 - 0.02, h + 0.004, -W / 2 - 0.02, L / 2 + 0.02, h + 0.03, W / 2 + 0.03, METAL, (0.6, 0.6, 0.6))


def antenna_mast(g):
    g.rod((0, -0.4, 0), (0, 7.5, 0), 0.028, METAL, STEEL, 6)
    for a in (0.3, 2.4, 4.5):
        g.rod((0.0, 5.2, 0.0), (1.7 * math.cos(a), 0.0, 1.7 * math.sin(a)), 0.004, WIRE, (0.9, 0.9, 0.9), 3, cap=False)
        g.box(1.7 * math.cos(a) - 0.02, -0.2, 1.7 * math.sin(a) - 0.02, 1.7 * math.cos(a) + 0.02, 0.08, 1.7 * math.sin(a) + 0.02, METAL, STEEL, skip='y')
    g.rod((-0.75, 7.2, 0.035), (0.75, 7.2, 0.035), 0.012, METAL, ZINC, 4)
    for q in range(7):
        x, w = -0.7 + 0.23 * q, 0.62 - 0.05 * q
        g.rod((x, 7.215, 0.035 - w / 2), (x, 7.215, 0.035 + w / 2), 0.005, METAL, ZINC, 3)
    g.rod((-0.35, 6.5, 0.03), (0.35, 6.5, 0.03), 0.01, METAL, ZINC, 4)
    for q in range(4):
        g.rod((-0.3 + 0.2 * q, 6.51, -0.42), (-0.3 + 0.2 * q, 6.51, 0.48), 0.005, METAL, ZINC, 3)


def beehive(g):
    for x in (-0.18, 0.18):
        for z in (-0.18, 0.18):
            g.rod((x, -0.15, z), (x, 0.25, z), 0.02, WOOD, DARK, 4, cap=False)
    for k, (y0, y1) in enumerate(((0.25, 0.56), (0.565, 0.82))):
        a = 0.25 - 0.008 * k
        g.box(-a, y0, -a, a, y1, a, WOOD, shade(WHITE, 'hive', k, by=0.08))
    g.box(-0.29, 0.825, -0.29, 0.29, 0.90, 0.29, METAL, ZINC)
    g.box(-0.16, 0.262, 0.252, 0.16, 0.275, 0.34, WOOD, OLD, skip='z')
    g.quad([(-0.12, 0.285, 0.254), (0.12, 0.285, 0.254), (0.12, 0.305, 0.254), (-0.12, 0.305, 0.254)], METAL, BLACK)


def rabbit_hutch(g):
    L, W = 2.0, 0.75
    for x in (-L / 2 + 0.05, L / 2 - 0.05):
        for z in (-W / 2 + 0.05, W / 2 - 0.05):
            g.box(x - 0.035, -0.2, z - 0.035, x + 0.035, 1.45, z + 0.035, WOOD, DARK, skip='yY')
    for y in (0.45, 0.93):
        g.box(-L / 2 + 0.01, y, -W / 2 + 0.03, L / 2 - 0.01, y + 0.03, W / 2 - 0.01, WOOD, OLD)
        for k in range(3):
            a, b = -L / 2 + 0.1 + 0.6 * k, -L / 2 + 0.1 + 0.6 * (k + 1)
            z = W / 2 - 0.03
            g.quad([(a + 0.03, y + 0.05, z), (b - 0.03, y + 0.05, z), (b - 0.03, y + 0.42, z), (a + 0.03, y + 0.42, z)], MESH, (0.7, 0.7, 0.7))
            for p, q in (((a, y + 0.04), (b, y + 0.04)), ((a, y + 0.43), (b, y + 0.43)), ((a + 0.02, y + 0.04), (a + 0.02, y + 0.43)), ((b - 0.02, y + 0.04), (b - 0.02, y + 0.43))):
                g.rod((*p, z + 0.012), (*q, z + 0.012), 0.012, WOOD, OLD, 4, cap=False)
            if h01(y, k) < 0.7:
                fp._mound(g, 0.13, 0.10, 0.17, CONCRETE, ((0.75, 0.75, 0.72), (0.25, 0.20, 0.16), (0.06, 0.055, 0.05))[k], 7, y=y + 0.03, x=(a + b) / 2, z=0.05, seed=('rabbit', k, y))
    boards(g, -L / 2, L / 2, 0.45, 1.42, -W / 2 + 0.005, 8, OLD, 'hutch')
    for sg in (-1, 1):
        g.quad([(sg * L / 2, 0.45, -W / 2), (sg * L / 2, 0.45, W / 2), (sg * L / 2, 1.48, W / 2), (sg * L / 2, 1.40, -W / 2)], WOOD, OLD)
    top = [(-L / 2 - 0.1, 1.44, -W / 2 - 0.12), (L / 2 + 0.1, 1.44, -W / 2 - 0.12), (L / 2 + 0.1, 1.56, W / 2 + 0.2), (-L / 2 - 0.1, 1.56, W / 2 + 0.2)]
    g.quad(top[::-1], CONCRETE, (0.45, 0.45, 0.45))
    g.quad([(x, y - 0.02, z) for x, y, z in top], CONCRETE, (0.3, 0.3, 0.3))


def scrap(g):
    """What may still be of use: a stove, pipes, a basin, a bicycle frame, sheets."""
    g.box(-0.85, -0.05, -0.55, -0.35, 0.78, -0.05, METAL, (0.80, 0.80, 0.76), skip='y')
    g.box(-0.80, 0.18, -0.045, -0.40, 0.55, -0.032, METAL, (0.35, 0.35, 0.34), skip='z')
    for k in range(5):
        a = 0.10 * k
        g.rod((-0.7 + 0.13 * k, 0.03 + 0.045 * (k % 3), 0.45 + 0.07 * k), (0.95 - 0.1 * k, 0.08 + 0.05 * (k % 2), 0.15 + 0.10 * k + a), 0.026, RUST, shade((1, 0.95, 0.9), k), 6)
    g.quad([(0.05, 0.0, -0.6), (0.95, 0.02, -0.45), (0.80, 0.75, -0.72), (-0.05, 0.70, -0.85)], RUST, (1.0, 0.95, 0.9))
    g.quad([(0.12, 0.0, -0.45), (0.90, 0.0, -0.28), (0.88, 0.55, -0.60), (0.02, 0.58, -0.74)], METAL, (0.40, 0.43, 0.45))
    g.tube(0.25, 0.05, 0.02, 0.2, 0.16, 0.24, METAL, (0.75, 0.77, 0.78), 10, cap=False)
    g.quad([(0.25 + 0.155 * math.cos(0.628 * k), 0.03, 0.05 + 0.155 * math.sin(0.628 * k)) for k in range(10)], METAL, (0.7, 0.72, 0.73))
    fp.tyre(g, 0.02, 0.85, 0.35, 0.30)


def bath_tub(g):
    """An old bath as a water butt."""
    prof = lambda x, w, d: [(x, 0.56, -w), (x, 0.56 - 0.6 * d, -0.92 * w), (x, 0.56 - d, -0.55 * w), (x, 0.56 - d, 0.55 * w), (x, 0.56 - 0.6 * d, 0.92 * w), (x, 0.56, w)]
    st = ((-0.80, 0.24, 0.06), (-0.70, 0.33, 0.38), (0.45, 0.35, 0.42), (0.70, 0.34, 0.24), (0.80, 0.28, 0.06))
    R = [prof(*s) for s in st]
    for a, b in zip(R, R[1:]):
        for k in range(5):
            g.quad([a[k], a[k + 1], b[k + 1], b[k]], METAL, shade((0.82, 0.82, 0.78), k, a[0][0], by=0.05))
    g.quad(R[0], METAL, (0.8, 0.8, 0.76))
    g.quad(R[-1], METAL, (0.8, 0.8, 0.76))
    g.quad([(-0.72, 0.46, -0.26), (0.68, 0.46, -0.30), (0.68, 0.46, 0.30), (-0.72, 0.46, 0.26)], METAL, (0.03, 0.035, 0.03))
    for x in (-0.5, 0.42):
        g.box(x - 0.12, -0.1, -0.2, x + 0.12, 0.155, 0.2, BRICK, (0.85, 0.8, 0.75), skip='y')


def flower_tyre(g):
    """A tyre cut to a flower pot and painted; what stood in it is brown."""
    n = 14
    c = lambda k, r, y: (r * math.cos(6.283 * k / n), y, r * math.sin(6.283 * k / n))
    prof = ((0.24, -0.04), (0.35, 0.03), (0.36, 0.14), (0.27, 0.20))
    for (r0, y0), (r1, y1) in zip(prof, prof[1:]):
        for k in range(n):
            g.quad([c(k, r0, y0), c(k + 1, r0, y0), c(k + 1, r1, y1), c(k, r1, y1)], METAL, WHITE)
    for k in range(n):                                               # the cut petals
        g.quad([c(k, 0.27, 0.20), c(k + 1, 0.27, 0.20), c(k + 0.5, 0.41, 0.30)], METAL, tuple(0.8 * v for v in WHITE))
    g.quad([c(k, 0.26, 0.15) for k in range(n)], CONCRETE, (0.16, 0.12, 0.09))
    for q in range(9):
        a, r = 2.4 * q, 0.20 * math.sqrt(h01(q))
        p, t = (r * math.cos(a), 0.14, r * math.sin(a)), (1.7 * r * math.cos(a), 0.36 + 0.16 * h01(q, 'h'), 1.7 * r * math.sin(a))
        g.rod(p, t, 0.006, HAY, (0.6, 0.52, 0.4), 3, cap=False)
        s = 0.045
        g.quad([(t[0] - s, t[1], t[2]), (t[0], t[1] + 0.01, t[2] + s), (t[0] + s, t[1], t[2]), (t[0], t[1] - 0.01, t[2] - s)], CONCRETE, ((0.6, 0.28, 0.04), (0.18, 0.11, 0.06), (0.42, 0.14, 0.30))[q % 3])


def bird_house(g):
    g.rod((0, -0.4, 0), (0, 3.4, 0), 0.03, WOOD, OLD, 6)
    g.box(-0.09, 3.30, 0.032, 0.09, 3.62, 0.21, WOOD, WHITE)
    g.quad([(0.028 * math.cos(0.785 * k), 3.50 + 0.028 * math.sin(0.785 * k), 0.215) for k in range(8)], METAL, BLACK)
    g.box(-0.12, 3.625, 0.0, 0.12, 3.645, 0.27, WOOD, DARK)
    g.rod((0, 3.43, 0.21), (0, 3.43, 0.28), 0.007, WOOD, OLD, 4)


# ---- what is left in the beds

def _leaves(g, n, r0, r1, h, w, tints, key, mat=HAY):
    for q in range(n):
        a = 2.4 * q + h01(key, q)
        c, s = math.cos(a), math.sin(a)
        r, y = r0 + (r1 - r0) * h01(key, q, 'r'), h * (0.5 + 0.5 * h01(key, q, 'y'))
        g.quad([(0.02 * c, 0.015 + 0.007 * q, 0.02 * s), (0.55 * r * c - w * s, y, 0.55 * r * s + w * c), (r * c, 0.35 * y, r * s), (0.55 * r * c + w * s, y, 0.55 * r * s - w * c)], mat, tints[q % len(tints)])


def bed_haulm(g):
    _leaves(g, 7, 0.22, 0.38, 0.09, 0.05, ((0.55, 0.44, 0.30), (0.42, 0.33, 0.24), (0.70, 0.55, 0.35)), 'haulm')


def bed_cabbage(g):
    _leaves(g, 8, 0.20, 0.30, 0.16, 0.10, ((0.13, 0.22, 0.10), (0.20, 0.31, 0.14), (0.30, 0.32, 0.10)), 'cabbage', CONCRETE)
    fp._mound(g, 0.10, 0.10, 0.19, CONCRETE, (0.30, 0.42, 0.19), 8, y=0.02, seed='head')


def bed_stakes(g):
    g.rod((0, -0.2, 0), (0.03, 1.15, 0.02), 0.014, WOOD, OLD, 4)
    _leaves(g, 5, 0.10, 0.2, 0.7, 0.03, ((0.42, 0.33, 0.24), (0.55, 0.42, 0.28)), 'tomato')
    for q in range(5):
        a, y = 2.4 * q, 0.35 + 0.15 * q
        g.quad([(0.01, y, 0.01), (0.16 * math.cos(a), y - 0.09, 0.16 * math.sin(a)), (0.10 * math.cos(a + 0.7), y - 0.20, 0.10 * math.sin(a + 0.7))], HAY, (0.45, 0.34, 0.25))


def bed_dill(g):
    for q in range(6):
        a, r = 2.4 * q, 0.05 + 0.10 * h01(q)
        t = (2.0 * r * math.cos(a), 0.55 + 0.4 * h01(q, 'h') + 0.013 * q, 2.0 * r * math.sin(a))
        g.rod((r * math.cos(a), -0.02, r * math.sin(a)), t, 0.006, HAY, (0.75, 0.62, 0.42), 3, cap=False)
        for k in range(5):
            b = 1.257 * k + q
            g.quad([t, (t[0] + 0.07 * math.cos(b), t[1] + 0.05, t[2] + 0.07 * math.sin(b)), (t[0] + 0.07 * math.cos(b + 0.4), t[1] + 0.045, t[2] + 0.07 * math.sin(b + 0.4))], HAY, (0.55, 0.42, 0.28))


def bed_flowers(g):
    """Asters and marigolds after the first frost."""
    for q in range(9):
        a, r = 2.4 * q, 0.16 * math.sqrt(h01(q, 'r'))
        t = (1.5 * r * math.cos(a), 0.28 + 0.2 * h01(q, 'h') + 0.011 * q, 1.5 * r * math.sin(a))
        g.rod((r * math.cos(a), -0.02, r * math.sin(a)), t, 0.006, HAY, (0.45, 0.42, 0.28), 3, cap=False)
        c = ((0.36, 0.13, 0.42), (0.65, 0.36, 0.04), (0.18, 0.11, 0.06), (0.62, 0.56, 0.58))[q % 4]
        m = 6
        g.quad([(t[0] + 0.045 * math.cos(6.283 * k / m), t[1] + 0.008 * (k % 2), t[2] + 0.045 * math.sin(6.283 * k / m)) for k in range(m)], CONCRETE, c)
    _leaves(g, 6, 0.12, 0.2, 0.14, 0.03, ((0.5, 0.55, 0.3), (0.55, 0.42, 0.28)), 'fl')


THINGS = {'greenhouse': greenhouse, 'greenhouse_long': greenhouse_long, 'cold_frame': cold_frame, 'shed_small': shed_small, 'outhouse': outhouse, 'well': fp.well, 'woodpile': woodpile, 'compost': compost, 'barrel': fp.barrel,
          'dog_house': dog_house, 'bench': bench, 'table': table, 'swing': swing, 'clothes_line': clothes_line, 'sandpit': sandpit, 'car_lada': car_lada, 'car_old': car_old, 'trailer': trailer, 'boat': boat,
          'tractor': tractor, 'concrete_rings': concrete_rings, 'brick_pile': brick_pile, 'timber_pile': timber_pile, 'gas_tank': gas_tank, 'antenna_mast': antenna_mast, 'arbour': arbour, 'carport': carport,
          'cellar': cellar, 'beehive': beehive, 'rabbit_hutch': rabbit_hutch, 'scrap': scrap, 'bath_tub': bath_tub, 'grill': grill, 'flower_tyre': flower_tyre, 'bird_house': bird_house}
BEDS = {'haulm': bed_haulm, 'cabbage': bed_cabbage, 'stakes': bed_stakes, 'dill': bed_dill, 'flowers': bed_flowers}
PARTS = {f'yt_{k}': v for k, v in THINGS.items()} | {f'yb_{k}': v for k, v in BEDS.items()}
# (length, width) of the part on the ground
SIZE = {'greenhouse': (5.1, 2.9), 'greenhouse_long': (12.6, 2.9), 'cold_frame': (2.4, 1.25), 'shed_small': (3.1, 2.3), 'outhouse': (1.25, 1.35), 'well': (2.0, 1.4), 'woodpile': (3.1, 0.85), 'compost': (1.6, 1.4), 'barrel': (0.6, 0.6), 'dog_house': (1.45, 1.05),
        'bench': (1.6, 0.42), 'table': (1.4, 1.7), 'swing': (2.2, 1.3), 'clothes_line': (4.9, 0.95), 'sandpit': (1.8, 1.8), 'car_lada': (4.15, 1.65), 'car_old': (3.85, 1.6), 'trailer': (2.6, 1.6), 'boat': (3.8, 1.4), 'tractor': (2.9, 1.6),
        'concrete_rings': (2.3, 1.15), 'brick_pile': (1.4, 1.2), 'timber_pile': (4.1, 1.2), 'gas_tank': (1.0, 0.55), 'antenna_mast': (0.3, 0.3), 'arbour': (3.0, 3.0), 'carport': (5.7, 3.2), 'cellar': (3.1, 2.6), 'beehive': (0.6, 0.65),
        'rabbit_hutch': (2.1, 0.9), 'scrap': (2.0, 1.6), 'bath_tub': (1.65, 0.75), 'grill': (0.8, 0.5), 'flower_tyre': (0.8, 0.8), 'bird_house': (0.2, 0.3)}
# the paint when the yard file has none: one of these by the place
PAINT = {'shed_small': ('#6b4630', '#8d8678', '#47644a', '#7a5236'), 'outhouse': ('#8d8678', '#6b4630', '#5b7f94'), 'dog_house': ('#8a5a34', '#8d8678', '#47644a'), 'arbour': ('#47644a', '#d8d4c8', '#7a5236'),
         'bench': ('#47644a', '#5b7f94', '#8a5a34'), 'swing': ('#2f5f8a', '#8a2f2a', '#c8a83a'), 'car_lada': ('#7a2a22', '#c9c2a8', '#2f4a6a', '#e4e2da', '#4a6a3a'),
         'car_old': ('#8a7f5a', '#5a7a8a', '#6a6a62', '#a84a2a'), 'trailer': ('#5a6468', '#2f4f3a', '#6a6a62'), 'boat': ('#47644a', '#5b7f94', '#8d8678'), 'tractor': ('#2a4f8a', '#8a2f1f', '#47644a'), 'gas_tank': ('#c8c6bc', '#5b7f94', '#8d8678'),
         'beehive': ('#5b8fb0', '#d8c45a', '#6a9a6a', '#d8d4c8'), 'flower_tyre': ('#e4e2da', '#c84a3a', '#d8b43a', '#4a7ab0'), 'bird_house': ('#8a5a34', '#8d8678')}
PAINTED_ON = {'shed_small': WOOD, 'outhouse': WOOD, 'dog_house': WOOD, 'arbour': WOOD, 'bench': WOOD, 'beehive': WOOD, 'bird_house': WOOD}           # the others: METAL
# boxes in the measures of the part; what is not here a person walks through or steps over
COL = {'greenhouse': [(-2.55, 0, -1.46, 2.5, 1.7, -1.36), (-2.55, 0, 1.36, 2.5, 1.7, 1.46), (-2.6, 0, -1.4, -2.5, 2.1, 1.4), (2.48, 0, -1.4, 2.58, 2.0, -0.45), (2.48, 0, 0.45, 2.58, 2.0, 1.4)],
       'greenhouse_long': [(-6.3, 0, -1.46, 6.25, 1.7, -1.36), (-6.3, 0, 1.36, 6.25, 1.7, 1.46), (-6.35, 0, -1.4, -6.25, 2.1, 1.4), (6.23, 0, -1.4, 6.33, 2.0, -0.45), (6.23, 0, 0.45, 6.33, 2.0, 1.4)], 'cold_frame': [(-1.2, 0, -0.6, 1.2, 0.36, 0.6)],
       'shed_small': [(-1.5, 0, -1.1, 1.5, 2.1, 1.1)], 'outhouse': [(-0.58, 0, -0.63, 0.58, 2.0, 0.63)], 'well': fp.COL['well'], 'woodpile': [(-1.5, 0, -0.4, 1.5, 1.45, 0.4)], 'compost': [(-0.78, 0, -0.68, 0.78, 0.8, 0.68)],
       'barrel': fp.COL['barrel'], 'dog_house': [(-0.55, 0, -0.43, 0.55, 0.85, 0.43)], 'bench': [(-0.8, 0, -0.2, 0.8, 0.46, 0.2)], 'table': [(-0.7, 0, -0.4, 0.7, 0.74, 0.4), (-0.7, 0, 0.6, 0.7, 0.44, 0.84), (-0.7, 0, -0.84, 0.7, 0.44, -0.6)],
       'swing': [(-1.1, 0, -0.5, -1.0, 2.0, 0.5), (1.0, 0, -0.5, 1.1, 2.0, 0.5)], 'clothes_line': [(-2.45, 0, -0.05, -2.35, 2, 0.05), (2.35, 0, -0.05, 2.45, 2, 0.05)], 'car_lada': [(-2.0, 0, -0.8, 2.0, 0.88, 0.8), (-0.5, 0.88, -0.7, 1.0, 1.38, 0.7)],
       'car_old': [(-1.86, 0, -0.76, 1.86, 0.88, 0.76), (-0.5, 0.88, -0.66, 0.85, 1.36, 0.66)], 'trailer': [(-0.9, 0, -0.75, 0.9, 0.8, 0.75)], 'boat': [(-1.8, 0, -0.62, 1.75, 0.75, 0.62)], 'tractor': [(-1.45, 0, -0.6, 1.2, 1.15, 0.76)],
       'concrete_rings': [(-1.12, 0, -0.52, 0.02, 1.2, 0.55), (0.04, 0, -0.5, 1.12, 0.6, 0.58)], 'brick_pile': [(-0.62, 0, -0.48, 0.38, 0.4, 0.48)], 'timber_pile': [(-2.0, 0, -0.6, 2.0, 0.42, 0.6)], 'gas_tank': [(-0.47, 0, -0.25, 0.47, 1.27, 0.25)],
       'antenna_mast': [(-0.04, 0, -0.04, 0.04, 4, 0.04)], 'arbour': [(-1.4, -0.1, -1.4, 1.4, 0.12, 1.4), (-1.4, 0.12, -1.4, 1.4, 0.9, -1.3), (-1.4, 0.12, -1.3, -1.3, 0.9, 1.3), (1.3, 0.12, -1.3, 1.4, 0.9, 1.3), (-1.4, 0.12, 1.3, -0.48, 0.9, 1.4), (0.48, 0.12, 1.3, 1.4, 0.9, 1.4)],
       'carport': [(x - 0.05, 0, sg * 1.4 - 0.05, x + 0.05, 2.1, sg * 1.4 + 0.05) for x in (-2.6, 0.0, 2.6) for sg in (-1, 1)], 'cellar': [(-1.3, 0, -1.05, 1.3, 1.1, 1.05), (1.1, 0, -0.9, 1.36, 1.6, 0.9)], 'beehive': [(-0.27, 0, -0.27, 0.27, 0.9, 0.27)],
       'rabbit_hutch': [(-1.0, 0, -0.38, 1.0, 1.5, 0.38)], 'scrap': [(-0.85, 0, -0.75, 0.9, 0.5, 0.1)], 'bath_tub': [(-0.8, 0, -0.34, 0.8, 0.56, 0.34)], 'grill': [(-0.38, 0, -0.19, 0.38, 0.8, 0.19)], 'bird_house': [(-0.03, 0, -0.03, 0.03, 3, 0.03)]}
# straight walls stay upright and level on a slope, the others lie on it
LEVEL = {'greenhouse', 'greenhouse_long', 'shed_small', 'outhouse', 'arbour', 'carport', 'cellar', 'well', 'gas_tank', 'antenna_mast', 'bird_house', 'barrel', 'beehive'}
# nothing grows under these: trodden soil, this far beyond the outline
SOIL = {'greenhouse': 0.25, 'greenhouse_long': 0.25, 'arbour': 0.4, 'cold_frame': 0.2, 'compost': 0.35, 'woodpile': 0.4, 'carport': 0.2, 'sandpit': 0.25, 'well': 0.6, 'dog_house': 0.8, 'car_old': 0.1, 'table': 0.5, 'bench': 0.35,
        'swing': 0.3, 'shed_small': 0.3, 'outhouse': 0.3, 'grill': 0.5, 'brick_pile': 0.2, 'timber_pile': 0.2, 'scrap': 0.3, 'tractor': 0.2}
# things that a car or a roof can stand over: they need no free ground
OPEN = {'carport', 'antenna_mast', 'bird_house', 'clothes_line'}
