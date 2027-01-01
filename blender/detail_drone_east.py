"""The parts of the zone in the east (tiles i >= 17, the land round the site) for detail_drone.py: a Soviet playground, the
cordon of the army at the roads that leave the territory, the camps of the refugees, the allotments. Late October 2011, two
weeks after the outbreak. Everything is invented: no real unit, maker or person. The scenes are in data/detail/drone/east.json.
The game frame: y up, the foot at y = 0, the front looks to +z. Colours: `paint` for METAL, `cloth` for CONCRETE (its fine
grain reads as canvas and plaster), `wood` for WOOD."""
import math

import numpy as np

import detail_things as things
from detail_field_props import h01, lin, shade
from detail_street import BRICK, CONCRETE, METAL, ST, WOOD

HAY, RUST, LAMP = ST + 'hay', ST + 'rust', ST + 'lamp'
paint = lin
cloth = lambda c: tuple(v / 0.262 for v in lin(c))
wood = lambda c: tuple(v / 0.29 for v in lin(c))
STONE = (0.95, 0.94, 0.90)
TYRE, IRON, ZINC = (0.045, 0.045, 0.048), (0.16, 0.165, 0.17), (0.44, 0.45, 0.46)
OLIVE, BLANKET, BOARD = cloth('#565a3c'), cloth('#6b3a30'), wood('#8d8271')
BLUE, RED, YELLOW, GREEN = paint('#33607f'), paint('#8d3329'), paint('#b98f35'), paint('#3f6a4a')


def sheet(g, pts, mat, tint, t=0.012, under=None):
    """A thin skin that is seen from both sides: two faces t apart."""
    P = np.asarray(pts, np.float64)
    n = np.cross(P[1] - P[0], P[2] - P[0])
    n *= t / np.linalg.norm(n)
    g.quad(P, mat, tint)
    g.quad((P - n)[::-1], mat, under or tuple(0.8 * c for c in tint))


def pipe(g, pts, r, mat, tint, n=6):
    """A bent round bar: the pieces share their rings, so nothing overlaps in the bends."""
    P = np.asarray(pts, np.float64)
    D = np.diff(P, axis=0)
    D /= np.linalg.norm(D, axis=1)[:, None]
    u = np.cross(D[0], (0.0, 1.0, 0.0) if abs(D[0][1]) < 0.9 else (1.0, 0.0, 0.0))
    u /= np.linalg.norm(u)
    rings = []
    for k, p in enumerate(P):
        a, b = D[max(0, k - 1)], D[min(k, len(D) - 1)]
        m = (a + b) / np.linalg.norm(a + b)
        v = np.cross(a, u)
        ring = [r * (math.cos(6.2832 * q / n) * u + math.sin(6.2832 * q / n) * v) for q in range(n)]
        rings.append([p + w - a * ((w @ m) / (a @ m)) for w in ring])        # on the plane between the two pieces
        u = u - (a + b) * ((u @ b) / (1 + a @ b))                      # turns with the bend
    for a, b in zip(rings, rings[1:]):
        for q in range(n):
            g.quad([a[q], a[(q + 1) % n], b[(q + 1) % n], b[q]], mat, tint)
    g.quad(rings[0][::-1], mat, tint)
    g.quad(rings[-1], mat, tint)


def lump(g, x, y, z, rx, ry, rz, mat, tint, seed, n=8):
    """A soft heap: a bundle, a bag, a filled sack; flat below."""
    rows = ((1.0, 0.0), (1.06, 0.38), (0.72, 0.82))
    p = lambda k, q: (x + rx * rows[k][0] * (0.9 + 0.2 * h01(seed, k, q % n)) * math.cos(6.2832 * q / n), y + ry * rows[k][1], z - rz * rows[k][0] * (0.9 + 0.2 * h01(seed, k, q % n, 'z')) * math.sin(6.2832 * q / n))
    for k in range(2):
        for q in range(n):
            g.quad([p(k, q), p(k, q + 1), p(k + 1, q + 1), p(k + 1, q)], mat, shade(tint, seed, k, q, by=0.10))
    for q in range(n):
        g.quad([p(2, q), p(2, q + 1), (x + 0.1 * rx * (h01(seed) - 0.5), y + ry, z)], mat, shade(tint, seed, 't', q, by=0.10))


# ----------------------------------------------------------------------------- the playground

def slide(g):
    """A steel slide of 1978: a ladder, a platform with rails, the chute polished by trousers. Goes down to +z."""
    for x in (-0.28, 0.28):
        pipe(g, [(x, -0.3, -1.25), (x, 1.75, -0.62), (x, 2.45, -0.62), (x, 2.45, 0.05), (x, 1.75, 0.05)], 0.021, METAL, BLUE)
        g.rod((x, -0.3, 0.0), (x, 1.74, 0.0), 0.024, METAL, BLUE)
    for q in range(6):
        t = 0.16 + 0.145 * q
        g.rod((-0.28, -0.3 + 2.05 * t, -1.25 + 0.63 * t), (0.28, -0.3 + 2.05 * t, -1.25 + 0.63 * t), 0.016, METAL, shade(BLUE, q))
    g.box(-0.27, 1.72, -0.64, 0.27, 1.755, 0.06, METAL, paint('#70685c'))
    c = [(1.755, 0.05), (1.52, 0.42), (0.62, 1.95), (0.36, 2.45), (0.33, 2.95)]
    for (ya, za), (yb, zb) in zip(c, c[1:]):
        sheet(g, [(-0.24, yb, zb), (0.24, yb, zb), (0.24, ya, za), (-0.24, ya, za)], METAL, (0.58, 0.59, 0.60), 0.006, (0.24, 0.20, 0.17))
        for x in (-0.25, 0.25):
            sheet(g, [(x, ya + 0.15, za), (x, yb + 0.15, zb), (x, yb, zb), (x, ya, za)], METAL, shade(RED, x, ya), 0.006)
    for x in (-0.22, 0.22):
        g.rod((x, -0.3, 2.5), (x, 0.34, 2.5), 0.02, METAL, IRON)
        g.rod((x, -0.3, 1.2), (x, 1.03, 1.2), 0.02, METAL, IRON)


def seesaw(g):
    """A plank on a steel stand; one end lies on half a tyre."""
    for z in (-0.2, 0.2):
        for x in (-0.32, 0.32):
            g.rod((x, -0.25, z), (0.0, 0.56, z), 0.024, METAL, YELLOW)
    g.rod((0, 0.56, -0.24), (0, 0.56, 0.24), 0.028, METAL, IRON)
    a = 0.19
    f = lambda s, h, z: (s * math.cos(a) - h * math.sin(a), 0.60 + s * math.sin(a) + h * math.cos(a), z)
    for lo, hi, s0, s1, w, tint in ((0.0, 0.05, -1.5, 1.5, 0.12, wood('#7d5a43')),):
        P = {(i, j, k): f((s0, s1)[i], (lo, hi)[j], (-w, w)[k]) for i in (0, 1) for j in (0, 1) for k in (0, 1)}
        for q in ([(0, 1, 1), (1, 1, 1), (1, 1, 0), (0, 1, 0)], [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)], [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)], [(1, 0, 0), (0, 0, 0), (0, 1, 0), (1, 1, 0)],
                  [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)], [(1, 0, 1), (1, 0, 0), (1, 1, 0), (1, 1, 1)]):
            g.quad([P[v] for v in q], WOOD, tint)
    for s in (-1.05, 1.05):
        pipe(g, [f(s, 0.01, -0.137), f(s, 0.34, -0.137), f(s, 0.34, 0.137), f(s, 0.01, 0.137)], 0.014, METAL, RED, 5)
    for s in (-1.42,):                                              # the half tyre in the sand
        for q in range(5):
            b, c = math.pi * q / 5, math.pi * (q + 1) / 5
            x = s * math.cos(a)
            p = lambda t, r, z: (x + r * math.cos(t), -0.06 + r * math.sin(t), z)
            for r, sg in ((0.30, 1), (0.20, -1)):
                v = [p(b, r, 0.09), p(b, r, -0.09), p(c, r, -0.09), p(c, r, 0.09)]
                g.quad(v if sg > 0 else v[::-1], METAL, TYRE)
            for z, sg in ((0.09, 1), (-0.09, -1)):
                v = [p(b, 0.20, z), p(b, 0.30, z), p(c, 0.30, z), p(c, 0.20, z)]
                g.quad(v if sg > 0 else v[::-1], METAL, TYRE)


def climb_arc(g):
    """A climbing arch, 2.6 m wide and 1.9 m high, each bar in another colour that peels."""
    R, n = 1.45, 9
    at = lambda t, x: (x, -0.15 + 2.0 * math.sin(t), -R * math.cos(t))
    for x in (-0.42, 0.42):
        pipe(g, [at(math.pi * q / 12, x) for q in range(13)], 0.021, METAL, GREEN)
    for q in range(1, n + 1):
        t = math.pi * q / (n + 1)
        g.rod(at(t, -0.42), at(t, 0.42), 0.017, METAL, shade((BLUE, RED, YELLOW)[q % 3], q))


def swings(g):
    """Two swings on an A-frame of pipe; one seat hangs on one chain."""
    H = 2.25
    for x in (-1.75, 1.75):
        for z in (-0.85, 0.85):
            g.rod((x * 1.06, -0.3, z), (x, H, 0), 0.032, METAL, GREEN, 8)
        g.rod((x * 1.035, 0.75, -0.50), (x * 1.035, 0.75, 0.50), 0.020, METAL, GREEN)
    g.rod((-1.82, H, 0), (1.82, H, 0), 0.036, METAL, GREEN, 8)
    for x, yaw, loose in ((-0.85, 0.06, False), (0.85, 0.0, True)):
        for s in (-0.22, 0.22):
            if loose and s > 0:
                g.rod((x + s, H, 0), (x + s + 0.01, 1.42, 0.02), 0.008, METAL, IRON, 4)
                continue
            g.rod((x + s, H, 0), (x + s, 0.47 if not loose else 0.62, yaw), 0.008, METAL, IRON, 4)
        if loose:
            sheet(g, [(x - 0.30, 0.64, 0.10), (x - 0.30, 0.64, -0.10), (x - 0.02, 0.18, -0.10), (x - 0.02, 0.18, 0.10)][::-1], WOOD, wood('#8a5a34'), 0.03)
        else:
            g.box(x - 0.27, 0.44, yaw - 0.10, x + 0.27, 0.475, yaw + 0.10, WOOD, wood('#8a5a34'))


def mushroom(g):
    """A sandpit of boards under a mushroom of sheet steel, red with white spots."""
    for k in range(4):
        g.box(-1.35, -0.1, 1.25, 1.25, 0.24, 1.35, WOOD, shade(wood('#9a7a4a'), k), at=(0, 0, 0, k * math.pi / 2), skip='yX')
    g.quad([(-1.25, 0.10, 1.25), (1.25, 0.10, 1.25), (1.25, 0.10, -1.25), (-1.25, 0.10, -1.25)], HAY, (1.25, 1.15, 1.0))
    lump(g, 0.55, 0.09, 0.5, 0.45, 0.22, 0.4, HAY, (1.3, 1.2, 1.05), 'sand')
    g.tube(0, 0, 0.0, 2.05, 0.055, 0.055, METAL, (0.62, 0.60, 0.54), 8, cap=False)
    n, prof = 12, ((1.25, 1.90), (0.98, 2.16), (0.52, 2.37), (0.0, 2.45))
    p = lambda r, y, q: (r * math.cos(6.2832 * q / n), y, -r * math.sin(6.2832 * q / n))
    for k, ((r0, y0), (r1, y1)) in enumerate(zip(prof, prof[1:])):
        for q in range(n):
            f = [p(r0, y0, q), p(r0, y0, q + 1), p(r1, y1, q + 1), p(r1, y1, q)][:4 if r1 else 3]
            spot = (q * 5 + k * 2) % 7 == 0
            g.quad(f, METAL, (0.62, 0.60, 0.55) if spot else shade(RED, q, k, by=0.12))
            g.quad([(a, b - 0.015, c) for a, b, c in f][::-1], METAL, (0.42, 0.38, 0.33))


def carpet_rack(g):
    """The frame for beating carpets that stands in each yard; a carpet still hangs on it."""
    for x in (-1.3, 1.3):
        pipe(g, [(x, -0.3, -0.55), (x, 1.55, -0.55), (x, 1.55, 0.55), (x, -0.3, 0.55)], 0.03, METAL, paint('#4b5a50'))
    for z in (-0.55, 0.55):
        g.rod((-1.34, 1.55, z), (1.34, 1.55, z), 0.03, METAL, paint('#4b5a50'))
    red, edge = cloth('#6e2b26'), cloth('#b09a6c')
    for z0, z1, y0, y1, out in ((0.588, 0.64, 1.59, 0.45, 1), (0.512, 0.47, 1.59, 0.85, -1)):
        for x0, x1, tint in ((-0.95, -0.82, edge), (-0.82, 0.52, red), (0.52, 0.65, edge)):
            f = [(x0, y1, z1), (x1, y1, z1), (x1, y0, z0), (x0, y0, z0)]
            sheet(g, f if out > 0 else f[::-1], CONCRETE, tint, 0.008)
    g.quad([(-0.95, 1.592, 0.59), (0.65, 1.592, 0.59), (0.65, 1.592, 0.51), (-0.95, 1.592, 0.51)], CONCRETE, red)


# ----------------------------------------------------------------------------- the village

def milk_stand(g):
    """The platform at the road where the farms left their milk cans for the lorry; a tin roof, three cans."""
    for x in (-0.95, 0.95):
        for z in (-0.45, 0.45):
            g.box(x - 0.05, -0.3, z - 0.05, x + 0.05, 1.98 + 0.12 * (z < 0), z + 0.05, WOOD, shade(wood('#6c5f50'), x, z), skip='y')
    for q in range(6):
        g.box(-1.1, 0.72, -0.55 + q * 0.185, 1.1, 0.76, -0.38 + q * 0.185, WOOD, shade(BOARD, q))
    for z in (-0.45, 0.45):
        g.box(-0.91, 0.63, z - 0.03, 0.91, 0.72, z + 0.03, WOOD, wood('#6c5f50'), skip='YxX')
    g.box(-1.1, 0.0, 0.62, 0.1, 0.33, 0.92, WOOD, BOARD)
    sheet(g, [(-1.25, 1.97, 0.75), (1.25, 1.97, 0.75), (1.25, 2.20, -0.75), (-1.25, 2.20, -0.75)], METAL, (0.33, 0.30, 0.27), 0.02)
    for q, (x, z, lie) in enumerate(((-0.62, -0.1, False), (-0.22, 0.05, False), (0.55, 0.12, True))):
        prof = ((0.155, 0.0), (0.165, 0.05), (0.165, 0.36), (0.10, 0.46), (0.10, 0.53), (0.125, 0.54), (0.125, 0.59))
        for (r0, h0), (r1, h1) in zip(prof, prof[1:]):
            for k in range(10):
                p = lambda r, h, k: (x + r * math.cos(0.6283 * k), 0.762 + h, z - r * math.sin(0.6283 * k)) if not lie else (x - 0.3 + h, 0.93 + r * math.cos(0.6283 * k), z - r * math.sin(0.6283 * k))
                f = [p(r0, h0, k), p(r0, h0, k + 1), p(r1, h1, k + 1), p(r1, h1, k)]
                g.quad(f if not lie else f[::-1], METAL, shade((0.50, 0.51, 0.52), q, k, by=0.08))
        top = [(x + 0.125 * math.cos(0.6283 * k), 0.762 + 0.59, z - 0.125 * math.sin(0.6283 * k)) for k in range(10)] if not lie else [(x + 0.29, 0.93 + 0.125 * math.cos(0.6283 * k), z - 0.125 * math.sin(0.6283 * k)) for k in range(10)][::-1]
        g.quad(top, METAL, (0.40, 0.41, 0.42))


def raised_bed(g):
    """A bed of the yard in a frame of boards, 3.2 x 1.3 m: cabbage, leek and carrots that somebody guards."""
    for z in (-0.65, 0.62):
        g.box(-1.6, -0.15, z, 1.6, 0.34, z + 0.03, WOOD, shade(BOARD, z), skip='y')
    for x in (-1.6, 1.57):
        g.box(x, -0.15, -0.62, x + 0.03, 0.33, 0.62, WOOD, shade(BOARD, x, 'e'), skip='yzZ')
    for x in (-1.5, 1.5):
        for z in (-0.57, 0.57):
            g.box(x - 0.03, -0.2, z - 0.03, x + 0.03, 0.42, z + 0.03, WOOD, BOARD, skip='y')
    g.quad([(-1.57, 0.27, 0.62), (1.57, 0.27, 0.62), (1.57, 0.27, -0.62), (-1.57, 0.27, -0.62)], HAY, (0.34, 0.26, 0.24))
    for q in range(8):                                                # cabbages, three are cut
        x, z = -1.3 + 0.36 * (q // 2), -0.32 + 0.60 * (q % 2)
        if q in (3, 6):
            g.tube(x, z, 0.26, 0.34, 0.03, 0.025, HAY, (0.5, 0.62, 0.3), 5)
            continue
        lump(g, x, 0.27, z, 0.12, 0.19, 0.12, HAY, (0.55, 0.85, 0.45), ('head', q), 7)
        for k in range(6):
            a = 1.0472 * k + q
            c, n = math.cos(a), math.sin(a)
            f = [(x + 0.06 * c, 0.28, z - 0.06 * n), (x + 0.20 * c + 0.08 * n, 0.33, z - 0.20 * n + 0.08 * c), (x + 0.26 * c, 0.37 + 0.03 * h01(q, k), z - 0.26 * n), (x + 0.20 * c - 0.08 * n, 0.33, z - 0.20 * n - 0.08 * c)]
            sheet(g, f, HAY, shade((0.45, 0.72, 0.40), q, k), 0.005)
    for q in range(14):                                               # leek in two rows
        x, z = 0.25 + 0.20 * (q // 2), -0.28 + 0.52 * (q % 2)
        for k in range(3):
            a = 2.0944 * k + q
            c, n = 0.10 * math.cos(a), 0.10 * math.sin(a)
            sheet(g, [(x - 0.25 * n, 0.26, z - 0.25 * c), (x + 0.25 * n, 0.26, z + 0.25 * c), (x + c, 0.56 + 0.05 * h01(q, k), z - n)], HAY, shade((0.40, 0.75, 0.48), q, k), 0.006)


def grave(g):
    """A fresh grave: the mound, a cross of two boards with a name, a red candle, spruce twigs."""
    rows = ((1.0, 0.0), (0.92, 0.16), (0.60, 0.30), (0.0, 0.33))
    n = 12
    p = lambda k, q: (0.46 * rows[k][0] * (0.9 + 0.2 * h01('m', k, q % n)) * math.cos(6.2832 * q / n), rows[k][1] - 0.03 * (k == 0), -1.0 * rows[k][0] * (0.92 + 0.16 * h01('l', k, q % n)) * math.sin(6.2832 * q / n))
    for k in range(3):
        for q in range(n):
            g.quad([p(k, q), p(k, q + 1), p(k + 1, q + 1), p(k + 1, q)][:4 if k < 2 else 3], HAY, shade((0.52, 0.36, 0.28), k, q, by=0.15))
    g.box(-0.045, -0.3, -1.16, 0.045, 1.25, -1.13, WOOD, BOARD, skip='y')
    g.box(-0.34, 0.84, -1.136, 0.34, 0.94, -1.105, WOOD, shade(BOARD, 2))
    g.quad([(-0.26, 0.868, -1.099), (0.26, 0.868, -1.099), (0.26, 0.912, -1.099), (-0.26, 0.912, -1.099)], METAL, (0.12, 0.10, 0.09))
    g.tube(0.24, 0.72, 0.0, 0.19, 0.04, 0.04, METAL, (0.5, 0.04, 0.03), 7)
    for q in range(5):
        a = 0.6 * q - 1.2
        sheet(g, [(-0.05, 0.31, 0.1), (0.05, 0.31, 0.1), (0.10 + 0.42 * math.sin(a), 0.20, 0.10 + 0.5 * math.cos(a)), (0.42 * math.sin(a), 0.21, 0.10 + 0.5 * math.cos(a))], HAY, shade((0.16, 0.34, 0.16), q), 0.006)


def pipe_gate(g):
    """The heating main goes over a way: two lagged pipes on posts of steel, 7 m from foot to foot, 4.2 m free below."""
    lag, band = (0.50, 0.50, 0.49), (0.24, 0.20, 0.17)
    for z, r in ((-0.33, 0.20), (0.33, 0.17)):
        P = [(-5.2, 0.75, z), (-3.5, 0.75, z), (-3.5, 4.45, z), (3.5, 4.45, z), (3.5, 0.75, z), (5.2, 0.75, z)]
        pipe(g, P, r, METAL, lag, 10)
        for a, b in zip(P, P[1:]):
            A, B = np.array(a), np.array(b)
            L = np.linalg.norm(B - A)
            for q in range(1, int(L // 1.1) + 1):
                c = A + (B - A) * (q * 1.1 / L)
                if q * 1.1 < L - 0.25:
                    u = (B - A) / L * 0.03
                    g.rod(c - u, c + u, r + 0.008, METAL, band, 10)
    # torn lagging: glass wool hangs out, the black pipe below it
    for q in range(4):
        x = 0.7 + 0.3 * q
        sheet(g, [(x, 3.80 + 0.12 * h01(q), 0.50), (x + 0.28, 3.88 + 0.1 * h01(q, 1), 0.52), (x + 0.28, 4.40, 0.507), (x, 4.40, 0.507)], HAY, (1.5, 1.35, 0.9), 0.02)
    for x in (-3.95, 3.95, -2.6, 2.6):
        top = 0.50 if abs(x) > 3 else 4.20
        for z in (-0.33, 0.33):
            g.box(x - 0.05, -0.4, z - 0.05, x + 0.05, top, z + 0.05, METAL, IRON, skip='yY')
        g.box(x - 0.06, top, -0.58, x + 0.06, top + 0.05, 0.58, METAL, IRON)
        if top > 1:
            for s in (1, -1):
                g.rod((x, 0.2 if s > 0 else 2.2, -0.33), (x, 2.2 if s > 0 else 4.1, 0.33), 0.018, METAL, IRON, 5)


def pipe_run(g):
    """6 m of the heating main on low supports of concrete, along x; it continues the pipes of `de_pipe_gate`."""
    for z, r in ((-0.33, 0.20), (0.33, 0.17)):
        g.rod((-3.0, 0.75, z), (3.0, 0.75, z), r, METAL, (0.50, 0.50, 0.49), 10, cap=False)
        for q in range(5):
            x = -2.4 + 1.2 * q + 0.1 * z
            g.rod((x - 0.03, 0.75, z), (x + 0.03, 0.75, z), r + 0.008, METAL, (0.24, 0.20, 0.17), 10)
    for x in (-1.5, 1.5):
        g.box(x - 0.14, -0.3, -0.62, x + 0.14, 0.50, 0.62, CONCRETE, STONE, skip='y')
        for z, r in ((-0.33, 0.20), (0.33, 0.17)):
            g.box(x - 0.09, 0.50, z - 0.12, x + 0.09, 0.75 - 0.55 * r, z + 0.12, METAL, IRON, skip='y')


def memorial(g):
    """The stone for the fallen of the village, 1941 to 1945: a stele with a star on three steps, chains, new candles."""
    for q, (a, b) in enumerate(((1.9, 1.5), (1.45, 1.1), (1.0, 0.72))):
        g.box(-a, 0.15 * q - (0.3 if not q else 0), -b, a, 0.15 * (q + 1), b, CONCRETE, shade(STONE, q), skip='y')
    w0, w1, d0, d1, y0, y1 = 0.55, 0.38, 0.26, 0.18, 0.45, 3.25
    c = [(-1, 1), (1, 1), (1, -1), (-1, -1)]
    lo, hi = [(x * w0, y0, z * d0) for x, z in c], [(x * w1, y1, z * d1) for x, z in c]
    grey = (0.62, 0.60, 0.58)
    for q in range(4):
        g.quad([lo[q], lo[(q + 1) % 4], hi[(q + 1) % 4], hi[q]], CONCRETE, grey)
    for q in range(4):
        g.quad([hi[q], hi[(q + 1) % 4], (0, 3.5, 0)], CONCRETE, grey)
    slope = (d0 - d1) / (y1 - y0)
    front = lambda x, y, e: (x, y, d0 - slope * (y - y0) + e)
    star = [(0.21 * (1 if k % 2 == 0 else 0.40) * math.sin(k * math.pi / 5), 2.80 + 0.21 * (1 if k % 2 == 0 else 0.40) * math.cos(k * math.pi / 5)) for k in range(10)]
    for k in range(10):
        a, b = star[k], star[(k + 1) % 10]
        g.quad([front(*b, 0.008), front(*a, 0.008), front(0, 2.80, 0.05)], METAL, RED if k % 2 else paint('#a8453a'))
    for q in range(7):                                                # the lines of names, cut and gilded
        y, w = 2.25 - q * 0.17, 0.27 + 0.06 * h01('name', q)
        g.quad([front(-w, y, 0.006), front(w, y, 0.006), front(w, y + 0.045, 0.006), front(-w, y + 0.045, 0.006)], METAL, paint('#a58f55'))
    for x in (-2.3, 2.3):
        for z in (-1.9, 0.0, 1.9):
            g.box(x - 0.09, -0.3, z - 0.09, x + 0.09, 0.62, z + 0.09, CONCRETE, STONE, skip='y')
        for a, b in ((-1.9, 0.0), (0.0, 1.9)):
            pipe(g, [(x, 0.54, a + 0.08), (x, 0.38, a + 0.6), (x, 0.33, a + 0.95), (x, 0.38, a + 1.3), (x, 0.54, b - 0.08)], 0.014, METAL, TYRE, 4)
    for q in range(9):                                                # grave candles: red and white glass
        x, z = -0.85 + 0.21 * q + 0.05 * h01('c', q), 0.86 + 0.14 * h01('cz', q)
        g.tube(x, z, 0.30, 0.44 + 0.03 * h01(q), 0.035, 0.035, METAL, (0.55, 0.05, 0.04) if q % 3 else (0.7, 0.68, 0.6), 6)
    for q, x in enumerate((-0.35, 0.38)):                             # wreaths of spruce
        for k in range(10):
            a, b = 0.6283 * k, 0.6283 * (k + 1)
            p = lambda t, r, e: (x + r * math.cos(t), 0.80 + r * math.sin(t), 0.40 + e - 0.12 * math.sin(t))
            g.quad([p(a, 0.17, 0.0), p(a, 0.30, 0.0), p(b, 0.30, 0.0), p(b, 0.17, 0.0)], HAY, shade((0.10, 0.22, 0.10), q, k))
            g.quad([p(a, 0.17, -0.05), p(a, 0.30, -0.05), p(b, 0.30, -0.05), p(b, 0.17, -0.05)][::-1], HAY, (0.06, 0.12, 0.06))


def hand_pump(g):
    """The water pump of a street on its slab, with a bucket under the spout."""
    g.box(-0.6, -0.2, -0.5, 0.6, 0.10, 0.75, CONCRETE, STONE, skip='y')
    g.tube(0, 0, 0.10, 0.95, 0.10, 0.085, METAL, BLUE, 10)
    g.tube(0, 0, 0.95, 1.08, 0.115, 0.06, METAL, BLUE, 10)
    pipe(g, [(0, 0.72, 0.06), (0, 0.74, 0.26), (0, 0.62, 0.34)], 0.032, METAL, BLUE, 8)
    pipe(g, [(0, 1.02, 0.05), (0, 1.16, -0.05), (0, 1.02, -0.62), (0, 0.80, -0.85)], 0.016, METAL, IRON, 6)
    for (r0, y0), (r1, y1) in (((0.11, 0.105), (0.15, 0.38)),):
        g.tube(0.02, 0.36, y0, y1, r0, r1, METAL, ZINC, 12, cap=False)
        ring = [(0.02 + 0.135 * math.cos(0.5236 * q), 0.33, 0.36 - 0.135 * math.sin(0.5236 * q)) for q in range(12)]
        g.quad(ring, METAL, (0.05, 0.07, 0.08))


def phone_box(g):
    """A telephone box of Lattelekom's old days: steel frame, half of the glass is gone, the handset hangs."""
    c = paint('#3d6f8e')
    for x in (-0.45, 0.45):
        for z in (-0.45, 0.45):
            g.box(x - 0.03, -0.1, z - 0.03, x + 0.03, 2.25, z + 0.03, METAL, c, skip='yY')
    g.box(-0.52, 2.25, -0.52, 0.52, 2.33, 0.52, METAL, shade(c, 1))
    g.box(-0.54, -0.1, -0.54, 0.54, 0.06, 0.54, CONCRETE, STONE, skip='y')
    for k, (glass0, glass1) in enumerate(((0, 0), (1, 0), (1, 1))):          # back, left, right; the front is open: its door lies beside it
        at = (0, 0, 0, (math.pi, -math.pi / 2, math.pi / 2)[k])
        g.box(-0.42, 0.10, 0.44, 0.42, 0.75, 0.46, METAL, shade(c, k), at=at, skip='xX')
        g.box(-0.42, 1.42, 0.437, 0.42, 1.47, 0.463, METAL, c, at=at, skip='xX')
        for on, y0, y1 in ((glass0, 0.75, 1.42), (glass1, 1.47, 2.25)):
            if on:
                a = at[3]
                f = [(-0.42, y0, 0.45), (0.42, y0, 0.45), (0.42, y1, 0.45), (-0.42, y1, 0.45)]
                f = [(math.cos(a) * x + math.sin(a) * z, y, -math.sin(a) * x + math.cos(a) * z) for x, y, z in f]
                sheet(g, f, ST + 'film', (0.62, 0.70, 0.72), 0.006)
    g.box(-0.17, 1.05, -0.43, 0.17, 1.55, -0.28, METAL, (0.10, 0.10, 0.11))
    g.box(-0.10, 1.32, -0.28, 0.10, 1.46, -0.27, METAL, (0.42, 0.42, 0.40), skip='z')
    pipe(g, [(-0.12, 1.2, -0.28), (-0.10, 0.75, -0.2), (-0.04, 0.55, -0.12)], 0.007, METAL, TYRE, 4)
    g.box(-0.07, 0.36, -0.14, -0.01, 0.56, -0.09, METAL, TYRE)
    g.box(-0.44, 0.0, 0.0, 0.44, 0.035, 2.1, METAL, shade(c, 9), at=(0.85, 0.0, 0.35, 0.4), skip='y')


def bins(g):
    """A place for the rubbish of the flats: a slab, a wall on three sides, three steel containers that overflow."""
    g.box(-2.7, -0.25, -1.1, 2.7, 0.08, 1.3, CONCRETE, STONE, skip='y')
    g.box(-2.7, 0.08, -1.1, 2.7, 1.45, -0.98, CONCRETE, shade(STONE, 3), skip='y')
    for x0, x1 in ((-2.7, -2.58), (2.58, 2.7)):
        g.box(x0, 0.08, -0.98, x1, 1.45, 0.9, CONCRETE, shade(STONE, x0), skip='yz')
    for q, (x, turn, tint) in enumerate(((-1.72, 0.05, GREEN), (-0.1, -0.08, GREEN), (1.62, 0.22, BLUE))):
        at = (x, 0, -0.15 + 0.1 * q, turn)
        a, b, c, s = 0.60, 0.47, math.cos(turn), math.sin(turn)
        w = lambda u, y, v: (x + c * u + s * v, y, at[2] - s * u + c * v)
        lo, hi = [(-a * 0.86, 0.20, b * 0.86), (a * 0.86, 0.20, b * 0.86), (a * 0.86, 0.20, -b * 0.86), (-a * 0.86, 0.20, -b * 0.86)], [(-a, 1.15, b), (a, 1.15, b), (a, 1.15, -b), (-a, 1.15, -b)]
        for k in range(4):
            f = [lo[k], lo[(k + 1) % 4], hi[(k + 1) % 4], hi[k]]
            g.quad([w(*p) for p in f], METAL, shade(tint, q, k))
            g.quad([w(p[0] * 0.97, p[1], p[2] * 0.96) for p in f][::-1], METAL, (0.12, 0.10, 0.09))
        g.quad([w(*p) for p in lo[::-1]], METAL, IRON)
        g.box(-a - 0.02, 1.13, -b - 0.02, a + 0.02, 1.17, -b + 0.04, METAL, shade(tint, q), at=at)
        for u in (-0.40, 0.40):
            for v in (-0.3, 0.3):
                g.box(u - 0.04, 0.08, v - 0.04, u + 0.04, 0.20, v + 0.04, METAL, TYRE, at=at, skip='yY')
        for k in range(5):                                            # bags to the brim and over it
            u, v = -0.36 + 0.18 * k, 0.18 * (-1) ** k
            p = w(u, 0.98, v)
            lump(g, *p, 0.24, 0.30 + 0.12 * h01(q, k), 0.20, METAL, ((0.03, 0.03, 0.035), (0.30, 0.31, 0.33), (0.05, 0.10, 0.20))[(q + k) % 3], (q, k), 7)
    for k in range(7):
        lump(g, -2.0 + 0.68 * k, 0.08, 0.75 + 0.35 * h01('f', k), 0.27, 0.36, 0.24, METAL, ((0.03, 0.03, 0.035), (0.34, 0.34, 0.35), (0.20, 0.17, 0.09))[k % 3], ('f', k), 7)


def garden_arch(g):
    """The arch over the way into the garden society, its leaves of pipe stand open; a chain and a sheet of tin say: closed."""
    c = paint('#4f6f57')
    for x in (-2.6, 2.6):
        g.box(x - 0.09, -0.4, -0.09, x + 0.09, 3.9, 0.09, METAL, c, skip='y')
        s = 1 if x < 0 else -1
        a = s * 1.15
        for y in (0.25, 1.35):
            g.rod((x + s * 0.09, y, 0), (x + s * 0.09 + 2.3 * math.cos(a) * s, y - 0.03, -2.3 * abs(math.sin(a))), 0.024, METAL, c)
        for q in range(9):
            t = 0.06 + 0.27 * q
            px, pz = x + s * 0.09 + t * math.cos(a) * s, -t * abs(math.sin(a))
            g.rod((px, 0.22, pz), (px, 1.55 - 0.1 * (q % 2), pz), 0.011, METAL, c, 5)
    for z in (-0.05, 0.05):
        g.rod((-2.6, 3.85, z), (2.6, 3.85, z), 0.025, METAL, c)
        g.rod((-2.6, 3.25, z), (2.6, 3.25, z), 0.025, METAL, c)
    things._name_plate(g, 'DĀRZKOPĪBAS SABIEDRĪBA', 3.55, 0.36, 'town', 0.06)


def notice(g):
    """A board at the road with the order of the quarantine, a list of names and torn paper."""
    for x in (-0.85, 0.85):
        g.box(x - 0.045, -0.4, -0.045, x + 0.045, 2.15, 0.045, WOOD, wood('#5f5142'), skip='y')
    g.box(-0.80, 0.85, -0.03, 0.80, 2.0, 0.02, WOOD, BOARD)
    sheet(g, [(-1.0, 2.13, 0.26), (1.0, 2.13, 0.26), (1.0, 2.26, -0.20), (-1.0, 2.26, -0.20)], METAL, (0.30, 0.22, 0.17), 0.015)
    things._name_plate(g, 'KARANTĪNA', 1.80, 0.24, 'town', 0.032)
    for q, (x, y, w, h, t) in enumerate(((-0.52, 1.28, 0.21, 0.29, 0.03), (-0.20, 1.22, 0.15, 0.21, -0.04), (0.10, 1.30, 0.21, 0.29, 0.0), (0.36, 1.12, 0.15, 0.21, 0.10), (0.60, 1.34, 0.15, 0.21, -0.07), (-0.05, 0.98, 0.15, 0.10, 0.05))):
        a, b = math.cos(t), math.sin(t)
        g.quad([(x + a * u * w / 2 - b * v * h / 2, y + b * u * w / 2 + a * v * h / 2, 0.026 + 0.004 * (q % 2)) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))], METAL, shade((0.66, 0.65, 0.60), q, by=0.1))
        for k in range(int(h // 0.045) - 1):                            # the lines of print
            yy = h / 2 - 0.04 * (k + 1)
            g.quad([(x + a * u * w * 0.4 - b * v, y + b * u * w * 0.4 + a * v, 0.034 + 0.004 * (q % 2)) for u, v in ((-1, yy - 0.012), (1 - 0.5 * h01(q, k), yy - 0.012), (1 - 0.5 * h01(q, k), yy), (-1, yy))], METAL, (0.20, 0.20, 0.20))


# ----------------------------------------------------------------------------- the army

def army_tent(g):
    """A large tent of the army, 4.8 x 7.2 m, open at the front (+z): one walks in. Ropes, pegs, a stove pipe."""
    W, L, H, R = 2.4, 3.6, 1.55, 2.85
    for sg in (-1, 1):
        for k in range(3):                                            # the sides, a window flap in the middle
            a, b = -L + 2.4 * k, -L + 2.4 * (k + 1)
            f = [(sg * W, 0.0, a), (sg * W, 0.0, b), (sg * W, H, b), (sg * W, H, a)]
            sheet(g, f if sg < 0 else f[::-1], CONCRETE, shade(OLIVE, sg, k, by=0.08))
            w = [(sg * (W + 0.014), 0.75, a + 0.8), (sg * (W + 0.014), 0.75, a + 1.6), (sg * (W + 0.014), 1.25, a + 1.6), (sg * (W + 0.014), 1.25, a + 0.8)]
            g.quad(w if sg < 0 else w[::-1], CONCRETE, cloth('#3d402b'))
            # the roof sags between its poles
            e, s = sg * (W + 0.28), 0.10
            m = (a + b) / 2
            for z0, z1, h0, h1 in ((a, m, 0.0, -s), (m, b, -s, 0.0)):
                f = [(e, H - 0.12, z0), (e, H - 0.12, z1), (0, R + h1, z1), (0, R + h0, z0)]
                sheet(g, f if sg < 0 else f[::-1], CONCRETE, shade(OLIVE, sg, k, 'r', by=0.08), 0.014)
            g.rod((e, H - 0.12, b - 1.2), (sg * (W + 1.7), 0.02, b - 1.2), 0.008, METAL, (0.42, 0.38, 0.28), 4)
            g.rod((sg * (W + 1.68), -0.15, b - 1.2), (sg * (W + 1.78), 0.18, b - 1.2), 0.016, WOOD, BOARD, 4)
    for z, out in ((-L, -1), (L, 1)):
        parts = [[(-W, 0, z), (W, 0, z), (W, H, z), (-W, H, z)], [(-W, H, z), (W, H, z), (0, R - 0.02, z)]] if out < 0 else [[(-W, 0, z), (-0.95, 0, z), (-0.95, H, z), (-W, H, z)], [(0.95, 0, z), (W, 0, z), (W, H, z), (0.95, H, z)], [(-W, H, z), (W, H, z), (0, R - 0.02, z)]]
        for k, f in enumerate(parts):
            sheet(g, f if out > 0 else f[::-1], CONCRETE, shade(OLIVE, z, k, by=0.08))
    sheet(g, [(0.95, 0.0, L + 0.03), (1.35, 0.0, L + 0.50), (1.35, H - 0.1, L + 0.50), (0.95, H, L + 0.03)], CONCRETE, cloth('#4d5136'))          # the flap
    for z in (-L + 0.06, 0.0, L - 0.06):
        g.rod((0, -0.1, z), (0, R - 0.03, z), 0.035, WOOD, BOARD, 6)
    g.rod((-1.3, 0.0, -2.6), (-1.3, 3.1, -2.6), 0.055, METAL, IRON, 8)
    g.tube(-1.3, -2.6, 0.0, 0.75, 0.24, 0.24, METAL, (0.10, 0.09, 0.09), 10)
    for q, z in enumerate((-1.9, 0.3)):                                # two camp beds
        g.box(0.95, 0.36, z - 0.95, 1.75, 0.42, z + 0.95, CONCRETE, shade(OLIVE, 'bed', q))
        for a in (-0.85, 0.85):
            g.rod((0.95, 0.0, z + a), (1.75, 0.36, z + a), 0.014, METAL, IRON, 4)
            g.rod((1.75, 0.0, z + a), (0.95, 0.36, z + a), 0.014, METAL, IRON, 4)
        lump(g, 1.35, 0.42, z + 0.2, 0.38, 0.16, 0.6, CONCRETE, BLANKET if q else cloth('#4a4f57'), ('bl', q))


def floodlight(g):
    """A mast with two searchlights on a trailer-like frame, a generator at its foot."""
    for a in range(4):
        t = a * math.pi / 2 + math.pi / 4
        g.rod((1.3 * math.cos(t), 0.0, 1.3 * math.sin(t)), (0.05 * math.cos(t), 0.95, 0.05 * math.sin(t)), 0.03, METAL, paint('#4c5138'))
        g.box(1.3 * math.cos(t) - 0.13, 0.0, 1.3 * math.sin(t) - 0.13, 1.3 * math.cos(t) + 0.13, 0.03, 1.3 * math.sin(t) + 0.13, METAL, IRON, skip='y')
    g.tube(0, 0, 0.25, 3.2, 0.06, 0.06, METAL, paint('#4c5138'), 8)
    g.tube(0, 0, 3.2, 6.06, 0.04, 0.04, METAL, ZINC, 8)
    g.box(-0.75, 6.02, -0.04, 0.75, 6.10, 0.04, METAL, IRON)
    for x in (-0.55, 0.55):
        g.box(x - 0.24, 6.14, -0.02, x + 0.24, 6.50, 0.16, METAL, (0.09, 0.09, 0.10))
        g.quad([(x - 0.21, 6.17, 0.166), (x + 0.21, 6.17, 0.166), (x + 0.21, 6.47, 0.166), (x - 0.21, 6.47, 0.166)], METAL, (0.55, 0.57, 0.58))
    pipe(g, [(0.05, 3.2, 0.06), (0.12, 1.2, 0.12), (0.55, 0.08, 0.9), (1.0, 0.10, 1.35)], 0.012, METAL, TYRE, 5)
    g.box(0.75, 0.08, 1.15, 1.55, 0.62, 1.65, METAL, paint('#55593a'), skip='y')
    g.box(0.80, 0.62, 1.20, 1.25, 0.80, 1.60, METAL, (0.09, 0.09, 0.09), skip='y')
    for x in (0.72, 1.58):
        pipe(g, [(x, 0.0, 1.12), (x, 0.86, 1.12), (x, 0.86, 1.68), (x, 0.0, 1.68)], 0.016, METAL, IRON, 5)


def decon(g):
    """The washing gate of the cordon: a frame of pipe with nozzles over a trough of lime, plastic film on its sides."""
    for z in (-1.3, 1.3):
        pipe(g, [(-1.6, -0.1, z), (-1.6, 2.6, z), (1.6, 2.6, z), (1.6, -0.1, z)], 0.03, METAL, (0.52, 0.52, 0.50), 6)
        for q in range(5):
            g.rod((-1.2 + 0.6 * q, 2.6, z), (-1.2 + 0.6 * q, 2.48, z), 0.02, METAL, IRON, 5)
    for x in (-1.6, 1.6):
        g.rod((x, 2.6, -1.28), (x, 2.6, 1.28), 0.025, METAL, (0.52, 0.52, 0.50))
        g.rod((x, 0.9, -1.3), (x, 0.9, 1.3), 0.02, METAL, (0.52, 0.52, 0.50))
        for q in range(4):                                            # the film hangs in strips
            a, b, y = -1.25 + 0.64 * q, -0.67 + 0.64 * q, 0.15 + 0.7 * h01(x, q)
            s = 1 if x > 0 else -1
            f = [(x + s * 0.04, y, b), (x + s * 0.04, y + 0.1, a), (x + s * 0.035, 2.58, a), (x + s * 0.035, 2.58, b)]
            sheet(g, f if s > 0 else f[::-1], ST + 'film', (0.70, 0.72, 0.72), 0.008)
    for x0, x1 in ((-1.45, -1.37), (1.37, 1.45)):
        g.box(x0, -0.1, -1.6, x1, 0.10, 1.6, WOOD, BOARD, skip='y')
    g.quad([(-1.37, 0.035, 1.6), (1.37, 0.035, 1.6), (1.37, 0.035, -1.6), (-1.37, 0.035, -1.6)], CONCRETE, (2.3, 2.3, 2.2))
    for q, (x, z) in enumerate(((2.15, 0.9), (2.2, 0.25), (2.72, 0.66))):     # the drums of chlorine
        g.tube(x, z, 0.0, 0.86, 0.285, 0.285, METAL, (paint('#2c5f8c'), paint('#c8c4b6'), paint('#2c5f8c'))[q], 12)
    pipe(g, [(2.15, 0.8, 0.9), (2.1, 1.5, 1.1), (1.62, 2.45, 1.3)], 0.015, METAL, TYRE, 5)


def latrine(g):
    """Three field toilets in a row, boards and canvas."""
    for k in range(3):
        x = -1.15 + 1.15 * k
        for a in (x - 0.55, x + 0.55) if k == 2 else (x - 0.55,):
            for z in (-0.55, 0.55):
                g.box(a - 0.035, -0.3, z - 0.035, a + 0.035, 2.05, z + 0.035, WOOD, shade(BOARD, a, z), skip='y')
            f = [(a + 0.0, 0.05, -0.515), (a + 0.0, 0.05, 0.515), (a + 0.0, 1.95, 0.515), (a + 0.0, 1.95, -0.515)]
            sheet(g, f[::-1], CONCRETE, shade(OLIVE, a))
        sheet(g, [(x - 0.515, 0.05, -0.555), (x + 0.515, 0.05, -0.555), (x + 0.515, 1.95, -0.555), (x - 0.515, 1.95, -0.555)][::-1], CONCRETE, shade(OLIVE, k))
        g.box(x - 0.51, 0.0, -0.53, x + 0.51, 0.40, 0.05, WOOD, shade(BOARD, k))
        if k != 1:
            sheet(g, [(x - 0.50, 0.18, 0.56), (x + 0.45, 0.22, 0.60), (x + 0.50, 1.92, 0.56), (x - 0.50, 1.92, 0.56)], CONCRETE, shade(OLIVE, k, 'd'))
    sheet(g, [(-1.85, 2.00, 0.75), (1.85, 2.00, 0.75), (1.85, 2.20, -0.75), (-1.85, 2.20, -0.75)], METAL, (0.30, 0.27, 0.24), 0.02)


def chicane(g):
    """Sandbags before a concrete slab that stands on its edge: cover for three people, 3.2 m, with a slit to shoot through."""
    g.box(-1.6, -0.1, -0.10, 1.6, 1.15, 0.08, CONCRETE, STONE, skip='y')
    for row in range(4):
        n = 7 - row // 2
        for q in range(n):
            x = -1.45 + (q + 0.5 * (row % 2)) * 2.9 / 6
            if row == 3 and q in (2, 3):
                continue
            lump(g, x, 0.19 * row - 0.02, 0.34 - 0.03 * row, 0.27, 0.23, 0.19, CONCRETE, shade(cloth('#8c8160'), row, q, by=0.12), ('bag', row, q), 7)
    for q in range(4):
        lump(g, -1.2 + 0.62 * q + (0.35 if q > 1 else 0), 1.14, -0.01, 0.28, 0.20, 0.17, CONCRETE, shade(cloth('#8c8160'), 'top', q), ('top', q), 7)


def block(g):
    """A foundation block of a house (ФБС), 2.4 x 0.6 x 0.6 m, a red and white band on it, a chipped corner, lifting loops."""
    a, h, d = 1.19, 0.58, 0.30
    ring = [(-a, -d), (a - 0.16, -d), (a, -d + 0.13), (a, d), (-a, d)]                   # from above, the chipped corner at +x -z
    for (x0, z0), (x1, z1) in zip(ring, ring[1:] + ring[:1]):
        g.quad([(x1, -0.1, z1), (x0, -0.1, z0), (x0, h, z0), (x1, h, z1)], CONCRETE, shade(STONE, x0, z0, by=0.08))
    g.quad([(x, h, z) for x, z in ring[::-1]], CONCRETE, shade(STONE, 'top', by=0.05))
    for q in range(6):
        x = -1.17 + 0.39 * q
        for z, sg in ((d + 0.006, 1), (-d - 0.006, -1)):
            if sg < 0 and q == 5:
                continue
            f = [(x, 0.36, z), (x + 0.39, 0.36, z), (x + 0.39, 0.53, z), (x, 0.53, z)]
            g.quad(f if sg > 0 else f[::-1], METAL, shade((0.50, 0.06, 0.045) if q % 2 == 0 else (0.62, 0.60, 0.56), q, sg, by=0.14))
    for x in (-0.75, 0.75):
        pipe(g, [(x - 0.09, h - 0.02, 0), (x - 0.05, h + 0.07, 0), (x + 0.05, h + 0.07, 0), (x + 0.09, h - 0.02, 0)], 0.009, RUST, (1, 0.9, 0.8), 5)


def hedgehog(g):
    """Three lengths of rail welded into a tank obstacle, 1.3 m high, with barbed wire round it."""
    c, L = np.array((0.0, 0.62, 0.0)), 0.95
    for k in range(3):
        t = 2.0944 * k + 0.3
        d = np.array((math.cos(t) * 0.75, 0.66 + 0.035 * k, math.sin(t) * 0.75))
        u = np.cross(d, (0, 1, 0))
        u /= np.linalg.norm(u)
        v = np.cross(u, d)
        for w, h, o, e in ((0.065, 0.016, -0.065, 1.0), (0.010, 0.057, 0.0, 0.985), (0.032, 0.020, 0.065, 1.0)):        # foot, web and head of the rail
            off = c + v * o + u * 0.05 * (k - 1) * 1.3
            P = [[off + s * e * L * d + i * w * u + j * h * v for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for s in (-1, 1)]
            for q in range(4):
                g.quad([P[0][q], P[0][(q + 1) % 4], P[1][(q + 1) % 4], P[1][q]][::-1], RUST, shade((0.95, 0.85, 0.75), k, q))
            g.quad(P[0], RUST, (0.8, 0.7, 0.6))
            g.quad(P[1][::-1], RUST, (0.8, 0.7, 0.6))
    pts = [(0.55 * math.cos(0.9 * q), 0.55 + 0.25 * math.sin(2.3 * q), 0.55 * math.sin(0.9 * q)) for q in range(15)]
    pipe(g, pts, 0.005, METAL, IRON, 3)


def boom(g):
    """A barrier of pipe across half of a road, 4.6 m, up at a slant: somebody drove through without waiting. The pivot is at x = 0."""
    g.box(-0.22, -0.1, -0.20, 0.22, 0.10, 0.20, CONCRETE, STONE, skip='y')
    g.box(-0.09, 0.10, -0.10, 0.09, 1.02, 0.10, METAL, paint('#a9a69c'), skip='y')
    a = 0.20
    p = lambda s: np.array((s * math.cos(a), 0.94 + s * math.sin(a), 0.14))
    for q in range(8):
        g.rod(p(-0.5 + 0.63 * q), p(0.13 + 0.63 * q), 0.038, METAL, (0.50, 0.06, 0.045) if q % 2 else (0.62, 0.60, 0.56), 8, cap=q in (0, 7))
    g.box(-0.72, 0.62, 0.02, -0.42, 0.90, 0.26, CONCRETE, STONE)


def fire_drum(g):
    """A drum cut open as a stove: holes round its foot, charred planks stand out of it."""
    g.tube(0, 0, 0.0, 0.62, 0.285, 0.285, RUST, (0.85, 0.72, 0.62), 12, cap=False)
    ring = [(0.27 * math.cos(0.5236 * q), 0.45, -0.27 * math.sin(0.5236 * q)) for q in range(12)]
    g.quad(ring, HAY, (0.10, 0.09, 0.09))
    for q in range(12):
        a, b = 0.5236 * q, 0.5236 * (q + 1)
        g.quad([(0.265 * math.cos(b), 0.45, -0.265 * math.sin(b)), (0.265 * math.cos(a), 0.45, -0.265 * math.sin(a)), (0.265 * math.cos(a), 0.62, -0.265 * math.sin(a)), (0.265 * math.cos(b), 0.62, -0.265 * math.sin(b))], RUST, (0.25, 0.20, 0.18))
    for q in range(6):
        a = 1.05 * q
        g.rod((0.10 * math.cos(a), 0.40, 0.10 * math.sin(a)), (0.24 * math.cos(a + 0.4), 0.82 + 0.25 * h01('d', q), 0.24 * math.sin(a + 0.4)), 0.026, WOOD, shade((0.14, 0.12, 0.11), q), 4)
    for q in range(5):
        t = 1.2566 * q
        g.box(-0.035, 0.08, 0.279, 0.035, 0.15, 0.292, METAL, (0.02, 0.02, 0.02), at=(0, 0, 0, t), skip='z')


# ----------------------------------------------------------------------------- the refugees

def bags(g):
    """Cases and bundles that were too heavy: two stand, one lies open with clothes."""
    for q, (x, z, w, h, d, turn, c) in enumerate(((-0.55, 0.0, 0.62, 0.44, 0.20, 0.25, '#5a3a26'), (-0.30, 0.38, 0.50, 0.36, 0.17, -0.5, '#3a4b5c'), (-0.92, -0.35, 0.55, 0.40, 0.18, 0.9, '#6b2f2a'))):
        at = (x, 0.0, z, turn)
        g.box(-w / 2, 0.0, -d / 2, w / 2, h, d / 2, CONCRETE, cloth(c), at=at, skip='y')
        for u in (-0.3, 0.3):
            g.box(u * w - 0.02, 0.0, -d / 2 - 0.005, u * w + 0.02, h + 0.005, d / 2 + 0.005, METAL, (0.20, 0.13, 0.08), at=at, skip='y')
        g.box(-0.07, h + 0.02, -0.014, 0.07, h + 0.045, 0.014, METAL, TYRE, at=at)
    at = (0.55, 0.0, 0.1, -0.3)
    g.box(-0.36, 0.0, -0.25, 0.36, 0.12, 0.25, CONCRETE, cloth('#7a6242'), at=at, skip='y')
    g.box(-0.36, 0.11, -0.34, 0.36, 0.52, -0.27, CONCRETE, cloth('#7a6242'), at=at)
    for q, (x, z, c) in enumerate(((0.42, 0.12, '#8a8f98'), (0.70, 0.02, '#a8553f'), (0.55, 0.25, '#4d5f4a'), (0.95, 0.55, '#b7ae98'), (0.15, 0.72, '#3f4f6a'))):
        lump(g, x, 0.10 if q < 3 else 0.0, z, 0.20, 0.10, 0.16, CONCRETE, cloth(c), ('cl', q), 7)
    lump(g, -0.05, 0.0, -0.42, 0.34, 0.42, 0.30, CONCRETE, cloth('#8f866c'), 'bundle')


def shelter_sheet(g):
    """A tarpaulin between two poles and the ground: three mattresses, blankets, a pot. Open to +z."""
    for x in (-1.7, 0.0, 1.7):
        g.rod((x, -0.3, 0.9), (x, 1.75 - 0.12 * abs(x), 0.9), 0.03, WOOD, BOARD, 5)
    rows = [(0.95, 1.72), (0.0, 1.16), (-1.0, 0.56), (-1.75, 0.02)]
    for k in range(4):
        x0, x1 = -2.0 + k, -1.0 + k
        for (za, ya), (zb, yb) in zip(rows, rows[1:]):
            s = lambda x, y: y - 0.10 * abs(x) * (y > 0.1) - (0.07 if k % 2 == 0 and x == x1 or k % 2 and x == x0 else 0.0) * (0.1 < y < 1.5)
            sheet(g, [(x0, s(x0, ya), za), (x1, s(x1, ya), za), (x1, s(x1, yb), zb), (x0, s(x0, yb), zb)], CONCRETE, shade(cloth('#3e5c78'), k, za, by=0.07), 0.01)
    for q, (x, c) in enumerate(((-1.2, '#b0a58c'), (0.0, '#8f9aa6'), (1.15, '#b0a58c'))):
        g.box(x - 0.42, 0.0, -0.95, x + 0.42, 0.12, 0.88, CONCRETE, cloth(c), skip='y')
        lump(g, x + 0.05, 0.12, -0.1 + 0.2 * q, 0.38, 0.15, 0.62, CONCRETE, (BLANKET, cloth('#4f5a48'), cloth('#5d5470'))[q], ('bl', q))
        lump(g, x, 0.12, 0.68, 0.26, 0.10, 0.15, CONCRETE, cloth('#c9c2b0'), ('pil', q), 7)
    g.tube(0.62, 1.35, 0.0, 0.20, 0.14, 0.15, METAL, ZINC, 9)


def pram(g):
    """A deep pram of the 1980s, alone."""
    for x in (-0.25, 0.25):
        for z in (-0.28, 0.30):
            for e, s in ((0.012, 1), (-0.012, -1)):
                ring = [(x + e, 0.13 + 0.13 * math.sin(0.628 * q), z + 0.13 * math.cos(0.628 * q)) for q in range(10)]
                g.quad(ring[::-1] if s > 0 else ring, METAL, TYRE)
        pipe(g, [(x * 0.9, 0.13, 0.30), (x * 0.9, 0.44, -0.20), (x * 0.9, 0.98, -0.62)], 0.011, METAL, ZINC, 5)
        g.rod((x * 0.9, 0.13, -0.28), (x * 0.9, 0.44, 0.25), 0.011, METAL, ZINC, 5)
    g.rod((-0.225, 0.98, -0.62), (0.225, 0.98, -0.62), 0.014, METAL, TYRE, 5)
    blue = cloth('#2f4a63')
    lo, hi = [(-0.18, 0.44, 0.30), (0.18, 0.44, 0.30), (0.18, 0.44, -0.30), (-0.18, 0.44, -0.30)], [(-0.24, 0.74, 0.42), (0.24, 0.74, 0.42), (0.24, 0.74, -0.38), (-0.24, 0.74, -0.38)]
    for q in range(4):
        sheet(g, [lo[q], lo[(q + 1) % 4], hi[(q + 1) % 4], hi[q]], CONCRETE, shade(blue, q, by=0.06), 0.012)
    g.quad(lo[::-1], CONCRETE, blue)
    arc = [(0.74 + 0.40 * math.sin(t), 0.06 + 0.36 * math.cos(t)) for t in (0.0, 0.5, 1.0, 1.57)]
    for (ya, za), (yb, zb) in zip(arc, arc[1:]):                       # the hood
        sheet(g, [(-0.245, ya, za), (0.245, ya, za), (0.245, yb, zb), (-0.245, yb, zb)], CONCRETE, shade(blue, za), 0.012)
    sheet(g, [(-0.245, 1.14, 0.06), (0.245, 1.14, 0.06), (0.245, 0.74, -0.38), (-0.245, 0.74, -0.38)], CONCRETE, blue, 0.012)
    lump(g, 0.0, 0.62, 0.05, 0.19, 0.14, 0.30, CONCRETE, cloth('#c8b8b0'), 'quilt')

def dome_tent(g):
    """A small tourist tent of two colours, its entrance (+z) open."""
    a, b, h, n = 1.25, 1.55, 1.25, 10
    rows = ((1.0, 0.0), (0.93, 0.42), (0.66, 0.82), (0.0, 1.0))
    p = lambda k, q: (a * rows[k][0] * math.cos(6.2832 * (q + 0.5) / n), h * rows[k][1], -b * rows[k][0] * math.sin(6.2832 * (q + 0.5) / n))
    for k in range(3):
        for q in range(n):
            f = [p(k, q), p(k, q + 1), p(k + 1, q + 1), p(k + 1, q)][:4 if k < 2 else 3]
            if k < 2 and q == 7 - 0:                                  # the panel to +z
                continue
            sheet(g, f, CONCRETE, shade(cloth('#2f5b66') if k else cloth('#8a5b33'), k, q, by=0.06), 0.01)
    lump(g, 0.1, 0.0, 0.3, 0.55, 0.22, 0.85, CONCRETE, cloth('#5d3442'), 'bag')
    sheet(g, [(0.15, 0.01, 1.62), (0.85, 0.01, 2.05), (0.50, 0.95, 1.10)], CONCRETE, cloth('#2f5b66'), 0.01)
    for x, z in ((-1.5, 1.3), (1.5, 1.3), (-1.5, -1.3), (1.5, -1.3)):
        g.rod((x * 0.62, 0.72, z * 0.62), (x * 1.12, 0.02, z * 1.12), 0.006, METAL, (0.45, 0.42, 0.30), 4)


def cart(g):
    """A garden barrow with two wheels, loaded with all that a family could carry; a lamp and a kettle hang on it."""
    for x in (-0.44, 0.44):
        for q in range(10):                                            # the wheels: rim and tyre
            a, b = 0.6283 * q, 0.6283 * (q + 1)
            p = lambda t, r, e: (x + e, 0.33 + r * math.sin(t), 0.1 + r * math.cos(t))
            g.quad([p(a, 0.33, -0.025), p(a, 0.33, 0.025), p(b, 0.33, 0.025), p(b, 0.33, -0.025)], METAL, TYRE)
            for e, s in ((0.025, 1), (-0.025, -1)):
                f = [p(a, 0.26, e), p(b, 0.26, e), p(b, 0.33, e), p(a, 0.33, e)]
                g.quad(f if s < 0 else f[::-1], METAL, TYRE)
        for q in range(3):
            t = 1.0472 * q
            g.rod((x, 0.33 + 0.28 * math.sin(t), 0.1 + 0.28 * math.cos(t)), (x, 0.33 - 0.28 * math.sin(t), 0.1 - 0.28 * math.cos(t)), 0.008, METAL, ZINC, 4)
    g.rod((-0.46, 0.33, 0.1), (0.46, 0.33, 0.1), 0.014, METAL, IRON, 5)
    g.box(-0.38, 0.40, -0.62, 0.38, 0.44, 0.62, WOOD, BOARD)
    for x in (-0.38, 0.35):
        g.box(x, 0.44, -0.62, x + 0.03, 0.66, 0.62, WOOD, shade(BOARD, x), skip='y')
    for x in (-0.30, 0.30):
        g.rod((x, 0.43, -0.5), (x, 0.06, -1.55), 0.018, METAL, IRON, 5)
    g.rod((-0.30, 0.08, -1.52), (0.30, 0.08, -1.52), 0.018, METAL, IRON, 5)
    lump(g, -0.05, 0.44, 0.25, 0.36, 0.42, 0.34, CONCRETE, cloth('#7a6a8a'), 'b1')
    lump(g, 0.08, 0.44, -0.30, 0.32, 0.50, 0.30, CONCRETE, cloth('#9a8f78'), 'b2')
    g.box(-0.30, 0.86, -0.28, 0.34, 1.06, 0.20, METAL, paint('#5a3a26'))
    g.box(-0.31, 0.95, -0.29, 0.35, 0.97, 0.21, METAL, IRON, skip='yY')
    g.rod((-0.36, 1.10, -0.10), (0.38, 1.13, 0.02), 0.09, CONCRETE, BLANKET, 8)
    for q, x in enumerate((0.43, )):
        g.tube(x + 0.06, 0.45, 0.40, 0.56, 0.085, 0.07, METAL, paint('#a04436'), 8)


def washing(g):
    """A line between two trees or posts, 5 m: bed sheets with the letters SOS, the other washing froze on it."""
    for x in (-2.5, 2.5):
        g.rod((x, -0.3, 0), (x * 1.01, 2.25, 0.02), 0.04, WOOD, wood('#6c5f50'), 6)
    pts = [(-2.5, 2.15, 0), (-1.2, 2.02, 0), (0, 1.98, 0), (1.2, 2.02, 0), (2.5, 2.15, 0)]
    pipe(g, pts, 0.005, METAL, (0.35, 0.33, 0.27), 4)
    y = lambda x: 1.98 + 0.17 * (x / 2.5) ** 2
    white = (2.35, 2.3, 2.15)
    sheet(g, [(-1.75, 0.52, 0.05), (0.25, 0.46, 0.06), (0.25, y(0.25), 0), (-1.75, y(1.75), 0)], CONCRETE, white)
    for k, strokes in enumerate((((0, 1, 1, 1), (0, 0.5, 0, 1), (0, 0.5, 1, 0.5), (1, 0, 1, 0.5), (0, 0, 1, 0)), ((0, 0, 0, 1), (1, 0, 1, 1), (0, 1, 1, 1), (0, 0, 1, 0)), ((0, 1, 1, 1), (0, 0.5, 0, 1), (0, 0.5, 1, 0.5), (1, 0, 1, 0.5), (0, 0, 1, 0)))):
        for a, b, c, d in strokes:                                       # S O S in red paint
            X = lambda u: -1.55 + 0.60 * k + 0.38 * u
            Y = lambda v: 0.86 + 0.72 * v
            e, z = 0.045, 0.066
            x0, x1, y0, y1 = X(a) - e, X(c) + e, Y(min(b, d)) - e, Y(max(b, d)) + e
            zz = lambda yy: 0.05 * (2.0 - yy) / 1.5 + 0.012 + 0.004 * (a == c)
            g.quad([(x0, y0, zz(y0)), (x1, y0, zz(y0)), (x1, y1, zz(y1)), (x0, y1, zz(y1))], METAL, (0.34, 0.03, 0.025))
    for q, (x, w, h, c) in enumerate(((0.55, 0.42, 0.62, '#4f6b86'), (1.10, 0.38, 0.85, '#3b3f45'), (1.58, 0.30, 0.40, '#a08a92'), (1.95, 0.26, 0.38, '#8a3f38'))):
        sheet(g, [(x, y(x) - h, 0.03), (x + w, y(x + w) - h, 0.03), (x + w, y(x + w) - 0.004, 0), (x, y(x) - 0.004, 0)], CONCRETE, cloth(c))


def lookout(g):
    """A watch post of the residents between three trees: a floor of planks 3.1 m up, a ladder, a tarpaulin, a church bell of a gas bottle."""
    H = 3.1
    for x, z in ((-1.1, -1.0), (1.1, -1.0), (1.1, 1.0), (-1.1, 1.0)):
        g.rod((x * 1.12, -0.4, z * 1.12), (x, H + 2.05, z), 0.075, WOOD, shade(wood('#6c5a48'), x, z), 7)
    for z in (-1.0, 1.0):
        g.box(-1.25, H - 0.16, z - 0.05, 1.25, H - 0.02, z + 0.05, WOOD, wood('#6c5a48'))
    for q in range(9):
        if q == 7:
            g.box(-1.3 + 0.29 * q, H, -1.15, -1.3 + 0.29 * q + 0.27, H + 0.04, 0.25, WOOD, shade(BOARD, q))
            continue
        g.box(-1.3 + 0.29 * q, H, -1.15, -1.3 + 0.29 * q + 0.27, H + 0.04, 1.15, WOOD, shade(BOARD, q))
    for k, (x0, z0, x1, z1) in enumerate(((-1.08, -1.0, 1.08, -1.0), (1.02, -0.9, 1.02, 0.9), (-1.02, -0.9, -1.02, 0.9))):
        for y in (0.45, 0.95):
            g.rod((x0, H + y, z0), (x1, H + y, z1), 0.03, WOOD, shade(BOARD, k, y), 5)
    sheet(g, [(-1.5, H + 1.85, 1.4), (1.5, H + 1.75, 1.4), (1.5, H + 2.2, -1.4), (-1.5, H + 2.12, -1.4)], CONCRETE, cloth('#4d5f6e'))
    sheet(g, [(-1.06, H + 0.1, -1.1), (1.06, H + 0.14, -1.1), (1.06, H + 1.0, -1.08), (-1.06, H + 1.0, -1.08)][::-1], CONCRETE, OLIVE)
    for x in (0.62, 1.02):
        g.rod((x, -0.1, 2.15), (x, H + 0.5, 1.13), 0.03, WOOD, BOARD, 5)
    for q in range(9):
        t = (q + 0.7) / 10.4
        g.rod((0.60, -0.1 + (H + 0.6) * t, 2.15 - 1.02 * t), (1.04, -0.1 + (H + 0.6) * t, 2.15 - 1.02 * t), 0.018, WOOD, shade(BOARD, q), 5)
    g.rod((-1.0, H + 1.9, 1.05), (-1.0, H + 1.45, 1.05), 0.006, METAL, IRON, 4)
    g.tube(-1.0, 1.05, H + 0.95, H + 1.45, 0.12, 0.10, METAL, RED, 9)


# ----------------------------------------------------------------------------- the fields

def sprinkler(g):
    """One length of a wheel line that watered the fields of the kolkhoz, 12.6 m along x: the pipe is the axle of a wheel of 1.9 m."""
    R, y = 0.95, 0.93
    alu, rim = (0.46, 0.47, 0.47), (0.36, 0.33, 0.29)
    g.rod((-6.293, y, 0), (6.293, y, 0), 0.065, METAL, alu, 8)
    n = 14
    for x in (0.0,):
        for q in range(n):
            a, b = 2 * math.pi * q / n, 2 * math.pi * (q + 1) / n
            p = lambda t, r, e: (x + e, y + r * math.sin(t), r * math.cos(t))
            for r, sg in ((R, 1), (R - 0.03, -1)):
                f = [p(a, r, -0.07), p(a, r, 0.07), p(b, r, 0.07), p(b, r, -0.07)]
                g.quad(f if sg > 0 else f[::-1], METAL, shade(rim, q, sg))
            for e, sg in ((0.07, 1), (-0.07, -1)):
                f = [p(a, R - 0.03, e), p(b, R - 0.03, e), p(b, R, e), p(a, R, e)]
                g.quad(f[::-1] if sg > 0 else f, METAL, rim)
            if q % 2 == 0:
                g.rod((x, y + 0.06 * math.sin(a), 0.06 * math.cos(a)), (x, y + (R - 0.02) * math.sin(a), (R - 0.02) * math.cos(a)), 0.012, METAL, rim, 4, cap=False)
                f = [p(a - 0.03, R, -0.07), p(a - 0.03, R, 0.07), p(a - 0.03, R + 0.06, 0.07), p(a - 0.03, R + 0.06, -0.07)]
                sheet(g, f, METAL, rim, 0.008)
    for x in (-4.2, 4.2):                                            # the nozzles hang on weights
        g.rod((x, y + 0.05, 0), (x, y + 0.34, 0), 0.016, METAL, alu, 5)
        g.rod((x - 0.10, y + 0.352, 0), (x + 0.10, y + 0.352, 0), 0.022, METAL, paint('#a58f55'), 6)
    g.rod((6.23, y, 0), (6.37, y, 0), 0.095, METAL, rim, 8)            # the coupling to the next length


def windsock(g):
    """A pole of 5.5 m with a striped sock: somebody landed small aeroplanes here."""
    g.tube(0, 0, -0.5, 5.5, 0.05, 0.035, METAL, (0.55, 0.55, 0.53), 8)
    n, L = 8, 2.3
    ring = lambda k: [(0.10 + L * k / 5 * math.cos(0.5), 5.25 - L * k / 5 * math.sin(0.5) + (0.24 - 0.022 * k) * math.sin(2 * math.pi * q / n), (0.24 - 0.022 * k) * math.cos(2 * math.pi * q / n)) for q in range(n)]
    for k in range(5):
        a, b = ring(k), ring(k + 1)
        c = cloth('#b9452f') if k % 2 == 0 else (2.2, 2.15, 2.0)
        for q in range(n):
            f = [a[q], b[q], b[(q + 1) % n], a[(q + 1) % n]]
            g.quad(f, CONCRETE, shade(c, k, q, by=0.06))
            g.quad([tuple(np.array(v) * (1, 1, 0.96) - (0, 0.006, 0)) for v in f[::-1]], CONCRETE, [0.6 * v for v in c])
    pipe(g, ring(0) + ring(0)[:1], 0.012, METAL, IRON, 4)


def mortar_pit(g):
    """A round position of sandbags, 4.4 m wide, its way in at the back (-z); a base plate, boxes of bombs, no mortar: they took it with them."""
    for row in range(3):
        for q in range(22):
            a = 2 * math.pi * (q + 0.5 * (row % 2)) / 22
            if abs(a - 1.5 * math.pi) < 0.34:
                continue
            x, z = (2.05 - 0.05 * row) * math.cos(a), (2.05 - 0.05 * row) * math.sin(a)
            if row == 2 and h01('fall', q) < 0.2:
                continue
            lump(g, x, 0.20 * row - 0.03, z, 0.30, 0.24, 0.26, CONCRETE, shade(cloth('#8c8160'), row, q, by=0.12), ('mp', row, q), 7)
    g.tube(0.1, 0.25, -0.05, 0.06, 0.42, 0.38, METAL, paint('#3e4431'), 12)
    for q, (x, z, t, open_) in enumerate(((-1.15, 0.5, 0.3, False), (-1.0, -0.35, -0.2, True), (1.15, 0.75, 1.3, False))):
        at = (x, 0.0, z, t)
        g.box(-0.42, 0.0, -0.20, 0.42, 0.24 if not open_ else 0.20, 0.20, WOOD, wood('#5c6140'), at=at, skip='y' if open_ else 'yY')
        if open_:
            g.box(-0.42, 0.10, -0.50, 0.42, 0.13, -0.22, WOOD, wood('#666b48'), at=at)
            for k in range(3):
                c, n_ = math.cos(t), math.sin(t)
                u = -0.25 + 0.25 * k
                A, B = (x + c * u - n_ * 0.15, 0.235, z - n_ * u - c * 0.15), (x + c * u + n_ * 0.15, 0.235, z - n_ * u + c * 0.15)
                g.rod(A, B, 0.045, METAL, paint('#4a5138'), 7)
        else:
            g.box(-0.43, 0.24, -0.21, 0.43, 0.265, 0.21, WOOD, wood('#666b48'), at=at)
    for q in range(6):
        g.rod((0.9 + 0.1 * h01(q), 0.03, -0.7 + 0.09 * q), (1.25 + 0.1 * h01(q, 1), 0.03, -0.72 + 0.09 * q), 0.032, CONCRETE, cloth('#8a7a55'), 6)


def old_cross(g):
    """The cross of the Old Believers with its eight ends, larch gone grey, 2.1 m, a small roof over it."""
    c = wood('#77716a')
    g.box(-0.07, -0.4, -0.045, 0.07, 2.02, 0.045, WOOD, c, skip='y')
    for y, w in ((1.62, 0.30), (1.28, 0.52)):
        g.box(-w, y, -0.030, -0.07, y + 0.12, 0.030, WOOD, shade(c, y), skip='X')
        g.box(0.07, y, -0.030, w, y + 0.12, 0.030, WOOD, shade(c, y, 1), skip='x')
    for sg in (-1, 1):                                               # the slanted bar for the feet, the end to the right of Christ is up
        f = lambda x, h, z: (x, 0.66 - 0.35 * x + h, z)
        x0, x1 = (-0.34, -0.07) if sg < 0 else (0.07, 0.34)
        for z, t in ((0.030, 1), (-0.030, -1)):
            q = [f(x0, 0, z), f(x1, 0, z), f(x1, 0.11, z), f(x0, 0.11, z)]
            g.quad(q if t > 0 else q[::-1], WOOD, c)
        g.quad([f(x0, 0.11, 0.03), f(x1, 0.11, 0.03), f(x1, 0.11, -0.03), f(x0, 0.11, -0.03)], WOOD, c)
        g.quad([f(x0, 0, -0.03), f(x1, 0, -0.03), f(x1, 0, 0.03), f(x0, 0, 0.03)], WOOD, c)
        e = x0 if sg < 0 else x1
        q = [f(e, 0, -0.03), f(e, 0, 0.03), f(e, 0.11, 0.03), f(e, 0.11, -0.03)]
        g.quad(q if sg < 0 else q[::-1], WOOD, c)
        sheet(g, [(0, 2.16, 0.11), (0, 2.16, -0.11), (sg * 0.34, 1.90, -0.11), (sg * 0.34, 1.90, 0.11)][::sg], WOOD, shade(c, sg), 0.018)


def trig_tower(g):
    """A geodetic signal of 1958: four legs of logs that lean together, 11 m, a platform at 6.4 m, a barrel of slats on top; its ladder lost its lower rungs."""
    H, a0, a1 = 9.6, 2.5, 0.42
    c = wood('#7b7368')
    at = lambda k, y: ((a0 + (a1 - a0) * y / H) * (1, -1, -1, 1)[k], y, (a0 + (a1 - a0) * y / H) * (1, 1, -1, -1)[k])
    for k in range(4):
        A, B = np.array(at(k, -0.5)), np.array(at(k, H))
        g.rod(A, B, 0.10, WOOD, shade(c, k), 7)
    for lv, (y0, y1) in enumerate(((0.9, 3.2), (3.4, 5.9), (6.5, 8.8))):
        for k in range(4):
            a, b, d, e = at(k, y0), at((k + 1) % 4, y1), at(k, y1), at((k + 1) % 4, y1)
            g.rod(a, b, 0.045, WOOD, shade(c, lv, k), 5)
            g.rod(d, e, 0.05, WOOD, shade(c, lv, k, 'h'), 5)
    w = a0 + (a1 - a0) * 6.4 / H + 0.25
    for q in range(8):
        if q == 5:
            continue
        x = -w + 2 * w * q / 8
        g.box(x, 6.40, -w, x + 2 * w / 8 - 0.03, 6.45, w, WOOD, shade(BOARD, q))
    g.rod((0, H - 0.6, 0), (0, 11.2, 0), 0.06, WOOD, c, 7)
    for q in range(12):                                               # the barrel that the instrument saw from 20 km
        t = math.pi * q / 6
        g.box(-0.05, 10.0, 0.40, 0.05, 11.0, 0.42, WOOD, (0.25, 0.22, 0.2), at=(0, 0, 0, t))
    for y in (10.15, 10.8):
        for k in range(2):
            t = k * math.pi / 2
            g.rod((-0.39 * math.cos(t), y + 0.07 * k, 0.39 * math.sin(t)), (0.39 * math.cos(t), y + 0.07 * k, -0.39 * math.sin(t)), 0.025, WOOD, c, 4)
    for x in (-0.24, 0.24):
        g.rod((x, 0.3, 2.62), (x, 6.9, 1.05), 0.035, WOOD, BOARD, 5)
    for q in range(5, 18):
        y = 0.5 + 0.35 * q
        z = 2.62 - (y - 0.3) * 1.57 / 6.6
        g.rod((-0.24, y, z), (0.24, y, z), 0.018, WOOD, shade(BOARD, q), 4)


PARTS = {f'de_{n}': f for n, f in dict(slide=slide, seesaw=seesaw, climb_arc=climb_arc, swings=swings, mushroom=mushroom, carpet_rack=carpet_rack, milk_stand=milk_stand, pipe_gate=pipe_gate, pipe_run=pipe_run,
                                       memorial=memorial, hand_pump=hand_pump, phone_box=phone_box, bins=bins, garden_arch=garden_arch, notice=notice, army_tent=army_tent, floodlight=floodlight, decon=decon,
                                       latrine=latrine, chicane=chicane, dome_tent=dome_tent, cart=cart, washing=washing, lookout=lookout, block=block, hedgehog=hedgehog, boom=boom, fire_drum=fire_drum,
                                       sprinkler=sprinkler, windsock=windsock, mortar_pit=mortar_pit, old_cross=old_cross, trig_tower=trig_tower, raised_bed=raised_bed, grave=grave, bags=bags, shelter_sheet=shelter_sheet, pram=pram).items()}
COL = {'de_sprinkler': [(-6.3, 0.85, -0.07, 6.3, 1.0, 0.07), (-0.08, 0, -0.9, 0.08, 1.85, 0.9)], 'de_windsock': [(-0.05, 0, -0.05, 0.05, 5.4, 0.05)], 'de_old_cross': [(-0.07, 0, -0.05, 0.07, 2.1, 0.05)],
       'de_mortar_pit': [(-2.3, 0, 1.1, 2.3, 0.6, 2.3), (-2.3, 0, -1.2, -1.45, 0.6, 1.1), (1.45, 0, -1.2, 2.3, 0.6, 1.1), (-1.9, 0, -2.2, -0.75, 0.6, -1.2), (0.75, 0, -2.2, 1.9, 0.6, -1.2)],
       'de_trig_tower': [(x - 0.2, 0, z - 0.2, x + 0.2, 2.6, z + 0.2) for x in (-2.25, 2.25) for z in (-2.25, 2.25)],
       'de_raised_bed': [(-1.6, 0, -0.65, 1.6, 0.36, 0.65)], 'de_grave': [(-0.4, 0, -0.9, 0.4, 0.28, 0.9)],
    'de_block': [(-1.2, 0, -0.31, 1.2, 0.6, 0.31)], 'de_hedgehog': [(-0.5, 0, -0.5, 0.5, 1.0, 0.5)], 'de_boom': [(-0.72, 0, -0.2, 0.22, 1.05, 0.26)], 'de_fire_drum': [(-0.28, 0, -0.28, 0.28, 0.65, 0.28)],
    'de_shelter_sheet': [(-2.0, 0, -1.75, 2.0, 0.7, -1.0)], 'de_pram': [(-0.25, 0, -0.38, 0.25, 0.95, 0.42)], 'de_bags': [(-1.0, 0, -0.2, -0.05, 0.4, 0.45)],
    'de_slide': [(-0.3, 0, -1.25, 0.3, 1.75, 0.05), (-0.25, 0, 0.05, 0.25, 1.3, 0.9), (-0.25, 0, 0.9, 0.25, 0.8, 1.9), (-0.25, 0, 1.9, 0.25, 0.35, 2.95)], 'de_seesaw': [(-0.35, 0, -0.25, 0.35, 0.6, 0.25)],
    'de_climb_arc': [(-0.45, 0, -1.5, 0.45, 0.9, -1.25), (-0.45, 0, 1.25, 0.45, 0.9, 1.5), (-0.45, 1.75, -0.6, 0.45, 1.9, 0.6)], 'de_swings': [(-1.9, 0, -0.9, -1.72, 2.2, 0.9), (1.72, 0, -0.9, 1.9, 2.2, 0.9)],
    'de_mushroom': [(-0.07, 0, -0.07, 0.07, 1.95, 0.07)], 'de_carpet_rack': [(-1.34, 0, 0.45, 1.34, 1.6, 0.62), (-1.34, 0, -0.6, -1.26, 1.6, 0.45), (1.26, 0, -0.6, 1.34, 1.6, 0.45)],
    'de_milk_stand': [(-1.1, 0, -0.55, 1.1, 0.76, 0.58), (-0.85, 0.76, -0.25, 0.0, 1.35, 0.25)], 'de_pipe_gate': [(-5.2, 0, -0.6, -3.3, 0.96, 0.55), (3.3, 0, -0.6, 5.2, 0.96, 0.55), (-3.72, 0.96, -0.55, -3.28, 4.7, 0.52), (3.28, 0.96, -0.55, 3.72, 4.7, 0.52), (-3.3, 4.2, -0.55, 3.3, 4.7, 0.52),
                                                                                                        (-2.66, 0, -0.4, -2.54, 4.2, 0.4), (2.54, 0, -0.4, 2.66, 4.2, 0.4)],
    'de_pipe_run': [(-3.0, 0.5, -0.55, 3.0, 0.96, 0.52), (-1.65, 0, -0.62, -1.35, 0.5, 0.62), (1.35, 0, -0.62, 1.65, 0.5, 0.62)], 'de_memorial': [(-1.9, 0, -1.5, 1.9, 0.15, 1.5), (-1.45, 0.15, -1.1, 1.45, 0.3, 1.1), (-1.0, 0.3, -0.72, 1.0, 0.45, 0.72), (-0.5, 0.45, -0.24, 0.5, 3.3, 0.24)],
    'de_hand_pump': [(-0.6, 0, -0.5, 0.6, 0.1, 0.75), (-0.12, 0.1, -0.12, 0.12, 1.1, 0.12)], 'de_phone_box': [(-0.48, 0, -0.48, 0.48, 2.3, -0.4), (-0.48, 0, -0.4, -0.42, 2.3, 0.48), (0.42, 0, -0.4, 0.48, 2.3, 0.48)],
    'de_bins': [(-2.7, 0, -1.1, 2.7, 1.45, -0.98), (-2.7, 0, -0.98, -2.58, 1.45, 0.9), (2.58, 0, -0.98, 2.7, 1.45, 0.9), (-2.4, 0, -0.7, -1.05, 1.15, 0.42), (-0.75, 0, -0.6, 0.55, 1.15, 0.5), (0.95, 0, -0.5, 2.3, 1.15, 0.65)],
    'de_garden_arch': [(-2.7, 0, -0.1, -2.5, 3.9, 0.1), (2.5, 0, -0.1, 2.7, 3.9, 0.1)], 'de_notice': [(-0.9, 0.8, -0.05, 0.9, 2.2, 0.05), (-0.9, 0, -0.05, -0.8, 0.8, 0.05), (0.8, 0, -0.05, 0.9, 0.8, 0.05)],
    'de_army_tent': [(-2.46, 0, -3.6, -2.36, 1.6, 3.6), (2.36, 0, -3.6, 2.46, 1.6, 3.6), (-2.36, 0, -3.65, 2.36, 2.3, -3.55), (-2.36, 0, 3.55, -0.95, 1.6, 3.65), (0.95, 0, 3.55, 2.36, 1.6, 3.65), (0.95, 0, -2.9, 1.75, 0.5, 1.25), (-1.55, 0, -2.85, -1.05, 0.8, -2.35)],
    'de_floodlight': [(-0.08, 0, -0.08, 0.08, 6.0, 0.08), (0.72, 0, 1.1, 1.58, 0.85, 1.7)], 'de_decon': [(-1.65, 0, -1.35, -1.55, 2.6, 1.35), (1.55, 0, -1.35, 1.65, 2.6, 1.35), (1.85, 0, -0.05, 2.9, 0.86, 1.2)],
    'de_latrine': [(-1.75, 0, -0.6, 1.75, 2.0, -0.5), (-1.72, 0, -0.5, 1.72, 0.4, 0.05), (-1.73, 0, -0.5, -1.67, 2, 0.55), (-0.6, 0, -0.5, -0.54, 2, 0.55), (0.54, 0, -0.5, 0.6, 2, 0.55), (1.67, 0, -0.5, 1.73, 2, 0.55)],
    'de_chicane': [(-1.6, 0, -0.1, 1.6, 1.3, 0.12), (-1.6, 0, 0.12, 1.6, 0.72, 0.5)], 'de_dome_tent': [(-1.1, 0, -1.4, 1.1, 0.75, 1.1)], 'de_cart': [(-0.5, 0, -0.65, 0.5, 1.1, 0.65)], 'de_washing': [(-2.55, 0, -0.05, -2.45, 2.2, 0.05), (2.45, 0, -0.05, 2.55, 2.2, 0.05)],
    'de_lookout': [(x - 0.08, 0, z - 0.08, x + 0.08, 5.1, z + 0.08) for x in (-1.16, 1.16) for z in (-1.06, 1.06)] + [(-1.3, 3.0, -1.15, 1.3, 3.14, 1.15), (-1.1, 3.14, -1.12, 1.1, 4.1, -1.0)]}
RADIUS = {'de_sprinkler': 3.0, 'de_windsock': 0.6, 'de_old_cross': 0.7, 'de_mortar_pit': 2.6, 'de_trig_tower': 3.4, 'de_raised_bed': 1.7, 'de_grave': 1.2, 'de_block': 1.3, 'de_hedgehog': 0.9, 'de_boom': 0.8, 'de_bags': 1.2, 'de_shelter_sheet': 2.3, 'de_slide': 2.0, 'de_seesaw': 1.7, 'de_climb_arc': 1.6, 'de_swings': 2.2, 'de_mushroom': 1.9, 'de_carpet_rack': 1.5, 'de_milk_stand': 1.5, 'de_pipe_gate': 4.0, 'de_pipe_run': 3.0, 'de_memorial': 3.2, 'de_hand_pump': 1.0, 'de_phone_box': 1.5, 'de_bins': 2.9,
          'de_garden_arch': 2.9, 'de_notice': 1.1, 'de_army_tent': 4.6, 'de_floodlight': 1.9, 'de_decon': 2.6, 'de_latrine': 2.0, 'de_chicane': 1.9, 'de_dome_tent': 1.9, 'de_cart': 1.1, 'de_washing': 2.6, 'de_lookout': 2.2}
