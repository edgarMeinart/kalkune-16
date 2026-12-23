"""The things on the fields round the streets (blender/detail_street.py): the leftovers of a collective farm, late
October 2011. PARTS = {name: build(g)}: meshes of the instanced parts `inst_<name>` (<= 800 triangles, game frame:
y up, the origin on the ground, the front looks to +z); g = detail_street.Shape. COL = the collision boxes of the
large ones (x0, y0, z0, x1, y1, z1). `field_textures` = the pictures of the fields' own materials.
Everything here is invented: no real maker, number or name.
"""
import math
import zlib

import numpy as np

ST = 'k16_dt_st_'
WOOD, METAL, CONCRETE, BRICK, MESH, WIRE, HAY, RUST = (ST + n for n in ('wood', 'metal', 'concrete', 'brick', 'mesh', 'wire', 'hay', 'rust'))


def h01(*parts):
    return zlib.crc32(':'.join(str(p) for p in parts).encode()) / 2 ** 32


def lin(h):
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (int(h[k:k + 2], 16) / 255 for k in (1, 3, 5)))


OLD, DARK, GREY = (0.62, 0.58, 0.52), (0.22, 0.19, 0.16), (0.75, 0.75, 0.73)      # weathered wood, dark wood, concrete
BLACK = (0.05, 0.05, 0.05)


def shade(c, *seed, by=0.18):
    f = 1 - by + 2 * by * h01(*seed)
    return tuple(min(1.0, v * f) for v in c)


def hay_roll(g):
    """A round bale of 1.35 m, 1.25 m long, on its side; the ends show the wound layers."""
    R, W, n = 0.68, 0.62, 12
    ring = lambda r, z: [(r * (1 + 0.025 * h01(q % n, 'r')) * math.cos(2 * math.pi * q / n), R - 0.05 + r * (0.97 + 0.03 * h01(q % n)) * math.sin(2 * math.pi * q / n), z) for q in range(n)]
    a, b = ring(R, -W), ring(R, W)
    for q in range(n):
        m = (q + 1) % n
        g.quad([a[q], a[m], b[m], b[q]], HAY, shade((0.86, 0.80, 0.66), 'side', q, by=0.08))
    for sg in (1, -1):
        p, q_, c = ring(R, sg * W), ring(0.40, sg * (W + 0.045)), ring(0.12, sg * (W + 0.01))
        for u, v, k in ((p, q_, 0), (q_, c, 1)):
            for q in range(n):
                m = (q + 1) % n
                f = [u[q], u[m], v[m], v[q]]
                g.quad(f if sg > 0 else f[::-1], HAY, shade((0.80, 0.70, 0.50), k, q // 3, by=0.22))
        g.quad(c if sg > 0 else c[::-1], HAY, (0.45, 0.38, 0.26))


def haystack(g):
    """A stack round a pole, built by hand, with branches laid over it."""
    n, prof = 14, ((1.55, -0.1), (1.75, 0.5), (1.65, 1.2), (1.25, 1.9), (0.70, 2.5), (0.22, 2.9))
    rings = [[(r * (1 + 0.10 * (h01(k, q % n) - 0.5)) * math.cos(2 * math.pi * q / n), y + (0.12 * h01(q % n, k, 'y') if k else 0.0), -r * (1 + 0.10 * (h01(k, q % n) - 0.5)) * math.sin(2 * math.pi * q / n)) for q in range(n)] for k, (r, y) in enumerate(prof)]
    for k, (a, b) in enumerate(zip(rings, rings[1:])):
        for q in range(n):
            m = (q + 1) % n
            g.quad([a[q], a[m], b[m], b[q]], HAY, shade((0.80, 0.72, 0.55), k, q, by=0.12))
    g.quad(rings[-1], HAY, (0.7, 0.62, 0.45))
    g.tube(0, 0, 2.7, 3.6, 0.045, 0.03, WOOD, DARK, 6)
    for q in range(5):
        a = 1.25 * q + 0.3
        c, s = math.cos(a), math.sin(a)
        g.rod((0.25 * c, 3.06, 0.25 * s), (1.98 * c, 0.75, 1.98 * s), 0.028, WOOD, DARK, 4)


def _wheel(g, x, y, z, r, w, tyre=BLACK, hub=(0.5, 0.42, 0.35), spokes=False):
    g.wheel(x, y, z - w / 2, z + w / 2, r, METAL, tyre, 14)
    for sg in (-1, 1):
        n = 10
        ring = [(x + 0.55 * r * math.cos(2 * math.pi * q / n), y + 0.55 * r * math.sin(2 * math.pi * q / n), z + sg * (w / 2 + 0.006)) for q in range(n)]
        g.quad(ring if sg > 0 else ring[::-1], RUST, hub)


def _iron_wheel(g, x, y, z, r, rust):
    """A spoked iron wheel."""
    n = 14
    for q in range(n):
        a, b = 2 * math.pi * q / n, 2 * math.pi * (q + 1) / n
        p = lambda t, rr, dz: (x + rr * math.cos(t), y + rr * math.sin(t), z + dz)
        g.quad([p(a, r, -0.05), p(b, r, -0.05), p(b, r, 0.05), p(a, r, 0.05)][::-1], RUST, rust)
        g.quad([p(a, r - 0.02, -0.05), p(b, r - 0.02, -0.05), p(b, r - 0.02, 0.05), p(a, r - 0.02, 0.05)], RUST, rust)
        for dz in (-0.05, 0.05):
            f = [p(a, r - 0.02, dz), p(b, r - 0.02, dz), p(b, r, dz), p(a, r, dz)]
            g.quad(f[::-1] if dz > 0 else f, RUST, rust)
    for q in range(7):
        a = 2 * math.pi * q / 7
        g.rod((x + 0.052 * math.cos(a), y + 0.052 * math.sin(a), z), (x + (r - 0.01) * math.cos(a), y + (r - 0.01) * math.sin(a), z), 0.014, RUST, rust, 3, cap=False)
    g.wheel(x, y, z - 0.08, z + 0.08, 0.06, RUST, rust, 8)


def seeder(g):
    """An abandoned grain drill: a box of 3.6 m on two iron wheels, the coulters below, the tow bar in the grass."""
    red, rust = lin('#7a3b2c'), (0.9, 0.85, 0.8)
    g.quad([(-1.8, 0.85, 0.12), (1.8, 0.85, 0.12), (1.8, 1.25, 0.30), (-1.8, 1.25, 0.30)], METAL, red)
    g.quad([(1.8, 0.85, -0.12), (-1.8, 0.85, -0.12), (-1.8, 1.25, -0.30), (1.8, 1.25, -0.30)], METAL, shade(red, 1))
    g.quad([(-1.8, 0.85, -0.12), (1.8, 0.85, -0.12), (1.8, 0.85, 0.12), (-1.8, 0.85, 0.12)], METAL, red)
    for x, sg in ((1.8, 1), (-1.8, -1)):
        f = [(x, 0.85, 0.12), (x, 0.85, -0.12), (x, 1.25, -0.30), (x, 1.25, 0.30)]
        g.quad(f if sg > 0 else f[::-1], METAL, red)
    g.box(-1.84, 1.25, -0.33, 0.35, 1.28, 0.33, METAL, shade(red, 2))                 # half of the lid
    g.quad([(0.36, 1.262, 0.30), (0.36, 1.262, -0.30), (1.8, 1.262, -0.30), (1.8, 1.262, 0.30)][::-1], RUST, (0.25, 0.22, 0.2))
    g.box(-1.75, 0.55, -0.45, 1.75, 0.62, -0.38, RUST, rust)
    g.box(-1.75, 0.55, 0.38, 1.75, 0.62, 0.45, RUST, rust)
    for x in (-1.7, 0.0, 1.7):
        g.box(x - 0.04, 0.551, -0.38, x + 0.04, 0.86, 0.38, RUST, rust, skip='zZ')
    for q in range(12):
        x = -1.6 + q * 0.29
        g.rod((x, 0.84, 0.0), (x + 0.03, 0.02, 0.42 + 0.12 * h01(q)), 0.018, RUST, shade(rust, q), 4)
    for x in (-1.98, 1.98):
        _iron_wheel_x(g, x, 0.62, 0.0, 0.64, rust)
    g.rod((-0.6, 0.58, -0.42), (0, 0.10, -1.9), 0.035, RUST, rust, 5)
    g.rod((0.6, 0.58, -0.42), (0, 0.10, -1.9), 0.035, RUST, rust, 5)


def _iron_wheel_x(g, x, y, z, r, rust):
    """The spoked wheel with its axle along x."""
    class Turn:
        def quad(self, pts, mat, tint=(1, 1, 1), uv=None):
            g.quad([(p[2] - z + x, p[1], -(p[0] - x) + z) for p in pts], mat, tint, uv)
    t = Turn()
    for name in ('rod', 'wheel', 'box', 'tube'):
        setattr(t, name, getattr(type(g), name).__get__(t))
    _iron_wheel(t, x, y, z, r, rust)


def harrow(g):
    """Three frames of a tooth harrow, one lifted against the others."""
    rust = (0.95, 0.88, 0.82)
    for k, (ox, tilt) in enumerate(((-1.15, 0.0), (0.0, 0.0), (1.12, 0.38))):
        y = lambda x: 0.16 + max(0.0, (x + 0.5)) * tilt
        P = lambda x, z: (ox + x, y(x), z)
        for x in (-0.5, -0.17, 0.17, 0.5):
            g.rod(P(x, -0.65), P(x, 0.65), 0.020, RUST, shade(rust, k, x), 4)
        for z in (-0.55, 0.0, 0.55):
            g.rod(P(-0.52, z), P(0.52, z), 0.018, RUST, shade(rust, k, z), 4)
            for x in (-0.5, -0.17, 0.17, 0.5):
                a = P(x, z)
                g.rod(a, (a[0] + 0.03, a[1] - 0.19, a[2] + 0.02), 0.011, RUST, rust, 3)
    g.rod((-1.7, 0.2, -0.85), (1.6, 0.24, -0.8), 0.04, RUST, rust, 6)


def tractor_wreck(g):
    """The hulk of a wheeled tractor: no engine cover on one side, no glass, one front wheel gone."""
    blue, rust = lin('#5d7f93'), (0.95, 0.85, 0.78)
    g.box(-0.24, 0.62, -0.2, 0.24, 1.0, 2.12, RUST, (0.55, 0.5, 0.46))                                  # the frame and the engine
    g.box(-0.18, 1.0, 0.7, 0.18, 1.34, 1.85, RUST, (0.4, 0.36, 0.33), skip='y')
    for q in range(4):
        g.box(-0.20, 1.10, 0.80 + q * 0.26, -0.181, 1.28, 0.95 + q * 0.26, RUST, (0.3, 0.27, 0.25), skip='X')
    g.box(-0.34, 1.36, 0.55, 0.34, 1.44, 2.15, METAL, blue)                                              # the bonnet
    g.quad([(0.342, 0.98, 0.6), (0.342, 0.98, 2.1), (0.342, 1.36, 2.1), (0.342, 1.36, 0.6)][::-1], METAL, shade(blue, 1))
    g.quad([(0.338, 0.98, 0.6), (0.338, 0.98, 2.1), (0.338, 1.36, 2.1), (0.338, 1.36, 0.6)], RUST, rust)
    g.box(-0.335, 0.8, 2.1, 0.335, 1.36, 2.18, RUST, (0.5, 0.45, 0.4), skip='Y')                                   # the radiator
    g.tube(0.12, 1.2, 1.44, 2.1, 0.035, 0.03, RUST, rust, 7)
    # the cab: floor, four posts, roof, the lower panels
    g.box(-0.72, 0.95, -0.95, 0.72, 1.02, 0.5, RUST, rust)
    for x in (-0.70, 0.64):
        for z in (-0.93, 0.42):
            g.box(x, 1.02, z, x + 0.06, 2.36, z + 0.06, METAL, blue, skip='yY')
    g.box(-0.80, 2.36, -1.02, 0.80, 2.43, 0.56, METAL, shade((0.8, 0.8, 0.76), 3))
    g.box(-0.69, 1.02, -0.95, 0.69, 1.55, -0.92, METAL, blue, skip='y')
    g.box(-0.69, 1.02, 0.44, 0.69, 1.50, 0.47, METAL, blue, skip='y')
    g.box(0.68, 1.02, -0.86, 0.71, 1.46, 0.05, METAL, shade(blue, 5), skip='y')
    g.box(-0.25, 1.02, -0.75, 0.25, 1.35, -0.35, RUST, (0.35, 0.3, 0.27), skip='y')                       # what is left of the seat
    g.rod((0, 1.03, 0.36), (0, 1.62, 0.10), 0.02, RUST, rust, 5)
    for q in range(8):
        a, b = 2 * math.pi * q / 8, 2 * math.pi * (q + 1) / 8
        p = lambda t: (0.19 * math.cos(t), 1.62 + 0.08 * math.sin(t), 0.10 + 0.17 * math.sin(t))
        g.rod(p(a), p(b), 0.012, METAL, BLACK, 3)
    for x in (-0.86, 0.86):
        _wheel_x(g, x, 0.74, -0.35, 0.78, 0.36)
        g.box(x - 0.2, 1.56, -1.0, x + 0.2, 1.60, 0.3, METAL, shade(blue, x))
    _wheel_x(g, 0.68, 0.40, 1.75, 0.42, 0.2)
    g.rod((-0.75, 0.38, 1.75), (0.6, 0.42, 1.75), 0.05, RUST, rust, 6)
    g.box(-0.95, -0.05, 1.5, -0.55, 0.33, 1.95, WOOD, OLD, skip='y')                                     # logs in place of a wheel


def _wheel_x(g, x, y, z, r, w):
    n = 14
    ring = lambda rr, xx: [(xx, y + rr * math.sin(2 * math.pi * q / n), z + rr * math.cos(2 * math.pi * q / n)) for q in range(n)]
    a, b = ring(r, x - w / 2), ring(r, x + w / 2)
    for q in range(n):
        m = (q + 1) % n
        g.quad([a[q], a[m], b[m], b[q]][::-1], METAL, BLACK)
    for sg, side in ((-1, a), (1, b)):
        c = ring(0.52 * r, x + sg * (w / 2 - 0.05))
        for q in range(n):
            m = (q + 1) % n
            f = [side[q], side[m], c[m], c[q]]
            g.quad(f if sg < 0 else f[::-1], METAL, (0.07, 0.07, 0.07))
        g.quad(c if sg < 0 else c[::-1], RUST, (0.75, 0.62, 0.5))


def trailer_wreck(g):
    """A tractor trailer with a broken side, nose down, on two axles."""
    green, rust = lin('#56705a'), (0.9, 0.82, 0.75)
    for x in (-0.5, 0.42):
        g.box(x, 0.72, -2.0, x + 0.08, 0.86, 2.0, RUST, rust)
    for q in range(10):
        if q == 6:                                                                                    # a plank is gone
            continue
        g.box(-1.1 + 0.22 * q, 0.865, -2.05, -0.892 + 0.22 * q, 0.90, 2.05, WOOD, shade(OLD, q))
    for sg, rows in ((-1, 3), (1, 1)):
        for r in range(rows):
            x = sg * 1.13
            g.box(x - 0.02, 0.88 + r * 0.19, -2.05, x + 0.02, 1.06 + r * 0.19, 2.05 if sg < 0 or r else 0.4, WOOD, shade(green, sg, r))
        for z in (-1.8, 0.0, 1.8):
            g.box(sg * 1.175 - 0.02, 0.75, z - 0.03, sg * 1.175 + 0.02, 1.46 if sg < 0 else 1.1, z + 0.03, RUST, rust)
    g.box(-1.1, 0.901, -2.09, 1.1, 1.42, -2.055, WOOD, green)
    g.quad([(1.35, 0.05, -1.6), (1.35, 0.05, 1.3), (1.75, 0.02, 1.35), (1.72, 0.02, -1.62)], WOOD, shade(green, 9))      # the fallen side
    for x in (-0.95, 0.95):
        _wheel_x(g, x, 0.40, -1.25, 0.43, 0.2)
        _wheel_x(g, x, 0.40, 1.25, 0.43, 0.2)
    for z in (-1.25, 1.25):
        g.box(-0.84, 0.35, z - 0.05, 0.84, 0.45, z + 0.05, RUST, rust, skip='xX')
        g.box(-0.4, 0.45, z - 0.2, 0.4, 0.72, z + 0.2, RUST, rust, skip='y')
    g.rod((-0.4, 0.6, 2.0), (0, 0.06, 3.5), 0.04, RUST, rust, 5)
    g.rod((0.4, 0.6, 2.0), (0, 0.06, 3.5), 0.04, RUST, rust, 5)


def concrete_ring(g):
    """A well ring of 1 m that never went into the ground, another one on its side, half sunk."""
    def ring(P, h, r, t, tint):
        n = 16
        for q in range(n):
            a, b = 2 * math.pi * q / n, 2 * math.pi * (q + 1) / n
            c0, s0, c1, s1 = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
            g.quad([P(r * c0, 0, -r * s0), P(r * c1, 0, -r * s1), P(r * c1, h, -r * s1), P(r * c0, h, -r * s0)], CONCRETE, tint)
            i = r - t
            g.quad([P(i * c1, 0, -i * s1), P(i * c0, 0, -i * s0), P(i * c0, h, -i * s0), P(i * c1, h, -i * s1)], CONCRETE, shade(tint, 1))
            g.quad([P(r * c0, h, -r * s0), P(r * c1, h, -r * s1), P(i * c1, h, -i * s1), P(i * c0, h, -i * s0)], CONCRETE, tint)
            g.quad([P(i * c0, 0, -i * s0), P(i * c1, 0, -i * s1), P(r * c1, 0, -r * s1), P(r * c0, 0, -r * s0)], CONCRETE, tint)
    ring(lambda x, y, z: (x, y - 0.06, z), 0.9, 0.58, 0.08, GREY)
    c, s = math.cos(0.5), math.sin(0.5)
    ring(lambda x, y, z: (1.65 + (y - 0.45) * c + z * s, 0.42 - x, 0.3 - (y - 0.45) * s + z * c), 0.9, 0.58, 0.08, shade(GREY, 5))


def hunting_tower(g):
    """A hunter's high seat: four poles, a cabin of planks with slits, a ladder."""
    H = 3.3
    foot, top = 1.15, 0.78
    c = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for x, z in c:
        g.rod((x * foot, -0.4, z * foot), (x * top, H, z * top), 0.065, WOOD, DARK, 6)
    for y, k in ((1.1, 0), (2.2, 1)):
        w = foot + (top - foot) * (y + 0.4) / (H + 0.4)
        for (ax, az), (bx, bz) in zip(c, c[1:] + c[:1]):
            g.rod((ax * w, y, az * w), (bx * w, y + 0.02 * k, bz * w), 0.035, WOOD, DARK, 4)
    for (ax, az), (bx, bz) in ((c[0], c[1]), (c[1], c[2]), (c[3], c[0])):
        g.rod((ax * 1.08, 0.2, az * 1.08), (bx * 0.80, H - 0.2, bz * 0.80), 0.03, WOOD, DARK, 4)
    g.box(-0.95, H, -0.95, 0.95, H + 0.06, 0.95, WOOD, shade(OLD, 1))
    y0, y1 = H + 0.06, H + 2.0
    for k in range(4):                                       # the walls: planks up to the slit, a strip over it
        a = k * math.pi / 2
        for q in range(7):
            x0 = -0.85 + q * 0.243
            if k == 0 and q in (4, 5):                       # the door, over the ladder
                continue
            g.box(x0, y0, 0.86, x0 + 0.232, y0 + 0.95, 0.885, WOOD, shade(OLD, k, q), at=(0, 0, 0, a), skip='y')
        g.box(-0.85, y1 - 0.42, 0.86, 0.85, y1, 0.885, WOOD, shade(OLD, k, 'top'), at=(0, 0, 0, a))
        g.box(0.857, y0, 0.857, 0.93, y1, 0.93, WOOD, DARK, at=(0, 0, 0, a), skip='yY')
    g.quad([(-1.1, y1 + 0.28, 1.15), (1.1, y1 + 0.28, 1.15), (1.1, y1 + 0.02, -1.15), (-1.1, y1 + 0.02, -1.15)], METAL, (0.16, 0.16, 0.15))
    g.quad([(-1.1, y1 + 0.24, 1.15), (1.1, y1 + 0.24, 1.15), (1.1, y1 - 0.02, -1.15), (-1.1, y1 - 0.02, -1.15)][::-1], WOOD, OLD)
    g.quad([(-1.1, y1 + 0.24, 1.15), (1.1, y1 + 0.24, 1.15), (1.1, y1 + 0.28, 1.15), (-1.1, y1 + 0.28, 1.15)], WOOD, OLD)
    for x in (0.12, 0.62):
        g.rod((x, -0.1, 2.0), (x, H + 0.9, 0.95), 0.03, WOOD, OLD, 4)
    for q in range(11):
        t = (q + 0.8) / 13.2
        g.rod((0.10, -0.1 + (H + 1.0) * t, 2.0 - 1.05 * t), (0.64, -0.1 + (H + 1.0) * t, 2.0 - 1.05 * t), 0.02, WOOD, shade(OLD, q), 4)


def silage_pit(g):
    """The clamp of a former farm: two leaning rows of slabs, 12 x 5 m, a rest of the black silage and old tyres."""
    for sg in (-1, 1):
        for q in range(6):
            z0, z1 = -6 + q * 2.0, -4.03 + q * 2.0
            h = 1.55 - 0.12 * h01(sg, q) - (0.5 if q == 5 else 0)
            lean = 0.12 + 0.12 * h01(q, sg)
            a, b = sg * 2.5, sg * (2.5 + lean)
            t = sg * 0.14
            tint = shade(GREY, sg, q)
            inner = [(a, -0.6, z0), (a, -0.6, z1), (b, h, z1), (b, h, z0)]
            outer = [(x + t, y, z) for x, y, z in inner]
            f = (lambda p: p) if sg > 0 else (lambda p: p[::-1])
            g.quad(f(inner), CONCRETE, tint)
            g.quad(f(outer[::-1]), CONCRETE, tint)
            g.quad(f([inner[3], inner[2], outer[2], outer[3]]), CONCRETE, tint)
            g.quad(f([inner[2], inner[1], outer[1], outer[2]]), CONCRETE, tint)
            g.quad(f([inner[0], inner[3], outer[3], outer[0]]), CONCRETE, tint)
    # the heap at the closed end, under a torn black sheet
    n = 6
    ys = [[max(-0.15, (1.25 - 0.055 * (3 * k) ** 1.6) * (1 - 0.25 * abs(i / n * 2 - 1) ** 2) + 0.16 * h01(i, k)) for i in range(n + 1)] for k in range(5)]
    P = lambda i, k: (-2.42 + 4.84 * i / n, ys[k][i] if k < 4 else -0.2, -5.9 + 1.35 * k)
    for k in range(4):
        for i in range(n):
            g.quad([P(i, k + 1), P(i + 1, k + 1), P(i + 1, k), P(i, k)], HAY if k > 1 else METAL, (0.22, 0.17, 0.11) if k > 1 else (0.045, 0.045, 0.05))
    for q, (x, z) in enumerate(((-1.2, -4.9), (0.5, -5.1), (1.5, -4.4), (-0.3, -4.2))):
        i, k = (x + 2.42) / 4.84 * n, (z + 5.9) / 1.35
        y = ys[min(3, int(k))][min(n, int(round(i)))]
        m = 8
        for w in range(m):                                   # a tyre lies on the sheet
            a, b = 2 * math.pi * w / m, 2 * math.pi * (w + 1) / m
            p = lambda t, r, dy: (x + r * math.cos(t), y + dy, z - r * math.sin(t))
            g.quad([p(a, 0.42, 0.0), p(b, 0.42, 0.0), p(b, 0.38, 0.2), p(a, 0.38, 0.2)], METAL, BLACK)
            g.quad([p(a, 0.38, 0.2), p(b, 0.38, 0.2), p(b, 0.22, 0.17), p(a, 0.22, 0.17)], METAL, BLACK)


def old_pole(g):
    """A leaning wooden pole of a dead line on a concrete stub, two arms, broken insulators."""
    g.box(-0.13, -0.5, 0.13, 0.13, 1.3, 0.33, CONCRETE, shade(GREY, 1), skip='y')
    g.rod((0, 0.05, 0), (0.28, 7.4, -0.1), 0.115, WOOD, DARK, 8)
    for y in (0.45, 1.05):
        g.box(-0.14, y, -0.14, 0.14, y + 0.05, 0.35, RUST, (0.8, 0.72, 0.66))
    for y, w in ((6.9, 0.85), (6.35, 0.7)):
        x = 0.28 * y / 7.4
        g.box(x - w, y, 0.03, x + w, y + 0.1, 0.13, WOOD, DARK)
        for q, dx in enumerate((-w + 0.1, -0.35, 0.35, w - 0.1)):
            if h01(y, q) < 0.7:
                g.tube(x + dx, 0.08, y + 0.1, y + 0.22, 0.012, 0.012, RUST, (0.6, 0.55, 0.5), 4, cap=False)
                g.tube(x + dx, 0.08, y + 0.2, y + 0.31, 0.045, 0.03, METAL, (0.85, 0.88, 0.85), 6)


def pasture_fence(g):
    """6 m of a cattle fence: three posts, two poles, one of them fallen at an end, a wire."""
    for q, x in enumerate((-3.0, 0.0, 3.0)):
        g.rod((x, -0.4, 0), (x + 0.06 * (h01(q) - 0.5), 1.25 + 0.1 * h01(q, 1), 0.05 * (h01(q, 2) - 0.5)), 0.06, WOOD, shade(DARK, q), 6)
    g.rod((-3.1, 1.02, 0.075), (0.15, 0.98, 0.075), 0.04, WOOD, shade(OLD, 1), 5)
    g.rod((-0.1, 1.06, 0.08), (3.1, 1.0, 0.08), 0.04, WOOD, shade(OLD, 2), 5)
    g.rod((-3.1, 0.58, 0.075), (0.12, 0.55, 0.075), 0.036, WOOD, shade(OLD, 3), 5)
    g.rod((-0.08, 0.60, 0.075), (2.9, 0.06, 0.2), 0.036, WOOD, shade(OLD, 4), 5)
    g.rod((-3.0, 0.80, -0.062), (3.0, 0.80, -0.062), 0.006, WIRE, (0.25, 0.2, 0.17), 3)


def trough(g):
    """A drinking trough: half of a steel tank on logs, with water."""
    rust = (0.9, 0.8, 0.72)
    n, L, r = 8, 1.1, 0.42
    pt = lambda q, x, rr: (x, 0.62 - rr * math.sin(math.pi * q / n), rr * math.cos(math.pi * q / n))
    for q in range(n):
        g.quad([pt(q, -L, r), pt(q, L, r), pt(q + 1, L, r), pt(q + 1, -L, r)][::-1], RUST, rust)
        if q in (0, 1, n - 2, n - 1):
            g.quad([pt(q, -L, r - 0.012), pt(q, L, r - 0.012), pt(q + 1, L, r - 0.012), pt(q + 1, -L, r - 0.012)], RUST, shade(rust, q))
    for sg in (-1, 1):
        f = [pt(q, sg * L, r) for q in range(n + 1)]
        g.quad(f if sg < 0 else f[::-1], RUST, rust)
        f = [pt(q, sg * (L - 0.012), r - 0.012) for q in range(n + 1)]
        g.quad(f[::-1] if sg < 0 else f, RUST, rust)
    g.quad([(-L + 0.012, 0.52, 0.40), (L - 0.012, 0.52, 0.40), (L - 0.012, 0.52, -0.40), (-L + 0.012, 0.52, -0.40)], METAL, (0.03, 0.04, 0.04))
    for x in (-0.75, 0.75):
        g.box(x - 0.09, -0.1, -0.5, x + 0.09, 0.215, 0.5, WOOD, DARK, skip='y')


def scarecrow(g):
    """A cross of poles in an old quilted jacket, a bucket for a head."""
    g.rod((0, -0.4, 0), (0.03, 1.95, 0), 0.028, WOOD, DARK, 5)
    g.rod((-0.78, 1.42, 0), (0.78, 1.50, 0), 0.024, WOOD, DARK, 5)
    coat = lin('#4d5648')
    prof = ((0.30, 0.17, 0.72), (0.25, 0.14, 1.05), (0.27, 0.13, 1.40), (0.12, 0.08, 1.58))
    n = 8
    rings = [[(rx * math.cos(2 * math.pi * q / n), y + 0.05 * h01(q, k) * (k == 0), -rz * math.sin(2 * math.pi * q / n)) for q in range(n)] for k, (rx, rz, y) in enumerate(prof)]
    for k, (a, b) in enumerate(zip(rings, rings[1:])):
        for q in range(n):
            g.quad([a[q], a[(q + 1) % n], b[(q + 1) % n], b[q]], HAY, shade(coat, q, k))
    g.quad(rings[-1], HAY, coat)
    for sg in (-1, 1):                                       # the sleeves, straw in the cuffs
        g.rod((sg * 0.18, 1.44, 0), (sg * 0.62, 1.30, 0.02), 0.075, HAY, coat, 6)
        g.rod((sg * 0.62, 1.30, 0.02), (sg * 0.74, 1.22, 0.03), 0.045, HAY, (0.75, 0.62, 0.38), 5)
    g.tube(0.02, 0, 1.62, 1.90, 0.115, 0.15, METAL, (0.55, 0.57, 0.58), 10)
    g.box(-0.05, 1.70, 0.128, -0.01, 1.76, 0.150, METAL, BLACK)
    g.box(0.06, 1.70, 0.128, 0.10, 1.76, 0.150, METAL, BLACK)


def campfire(g):
    """A cold fire: a ring of stones, charred logs, ash, two log seats and a bottle crate."""
    n = 10
    ring = [(0.48 * math.cos(2 * math.pi * q / n), 0.02 + 0.02 * h01(q), -0.48 * math.sin(2 * math.pi * q / n)) for q in range(n)]
    for a, b in zip(ring, ring[1:] + ring[:1]):
        g.quad([a, b, (0, 0.06, 0)], CONCRETE, (0.12, 0.115, 0.11))
    for q in range(n):
        a = 2 * math.pi * (q + 0.5) / n
        x, z, r = 0.56 * math.cos(a), -0.56 * math.sin(a), 0.09 + 0.05 * h01(q, 's')
        g.box(x - r, -0.05, z - r * 0.8, x + r, r * 1.2, z + r * 0.8, CONCRETE, shade((0.6, 0.58, 0.55), q), at=None, skip='y')
    for q in range(4):
        a = 0.8 * q + 0.2
        g.rod((0.42 * math.cos(a), 0.06, 0.42 * math.sin(a)), (-0.25 * math.cos(a), 0.16 + 0.04 * q, -0.25 * math.sin(a)), 0.045, WOOD, (0.05, 0.045, 0.04), 6)
    g.rod((-1.0, 0.13, 1.25), (0.9, 0.13, 1.45), 0.15, WOOD, DARK, 8)
    g.rod((-1.45, 0.12, -0.9), (-1.35, 0.12, 0.6), 0.14, WOOD, DARK, 8)
    g.box(1.1, 0.0, -0.5, 1.5, 0.27, -0.2, WOOD, shade(OLD, 4), skip='y')


def goal(g):
    """A home-made goal of poles, 3 x 2 m."""
    for x in (-1.5, 1.5):
        g.rod((x, -0.5, 0), (x * 1.01, 2.0, 0.02), 0.05, WOOD, OLD, 7)
        g.rod((x, 1.75, 0), (x, -0.1, -0.95), 0.03, WOOD, DARK, 5)
    g.rod((-1.62, 2.0, 0.02), (1.62, 2.03, 0.02), 0.045, WOOD, OLD, 7)


def foundation(g):
    """What is left of a farm house: a footing of 8 x 6 m with gaps, a corner of the wall, the stump of the stove."""
    stone = (0.70, 0.67, 0.62)
    # (x0, z0, x1, z1, height, the end that stands against another part)
    for q, (x0, z0, x1, z1, h, hid) in enumerate(((-4, -3, 1.2, -2.6, 0.42, ''), (2.3, -3, 4, -2.6, 0.30, ''), (-4, -2.6, -3.6, 3, 0.36, 'z'), (-3.6, 2.6, 0.4, 3, 0.26, 'x'),
                                                  (3.6, -2.6, 4, 1.1, 0.28, 'z'), (2.0, 2.6, 4, 3, 0.22, ''), (-0.2, -2.6, 0.1, 0.8, 0.15, 'z'))):
        g.box(x0, -0.7, z0, x1, h, z1, CONCRETE, shade(stone, q), skip='y' + hid)
    g.box(-4 + 0.03, 0.42, -2.97, -2.6, 1.35, -2.63, BRICK, (0.9, 0.85, 0.8), skip='y')
    g.box(-3.97, 0.36, -2.629, -3.63, 1.0, -1.5, BRICK, (0.85, 0.8, 0.78), skip='yz')
    g.box(0.25, -0.5, -0.9, 1.45, 0.9, 0.3, BRICK, (0.95, 0.9, 0.86), skip='y')
    g.box(0.45, 0.9, -0.7, 0.95, 1.75, -0.2, BRICK, (0.85, 0.8, 0.75), skip='y')
    for q in range(9):                                       # fallen bricks
        x, z, a = 1.6 + 1.6 * h01(q), -0.9 + 2.2 * h01(q, 1), 6 * h01(q, 2)
        g.box(-0.125, 0, -0.06, 0.125, 0.065, 0.06, BRICK, shade((0.95, 0.88, 0.82), q), at=(x, -0.02 * h01(q, 3) - 0.005 * q, z, a), skip='y')
    g.rod((-2.6, 0.5, -2.7), (1.7, 0.12, 1.9), 0.08, WOOD, (0.14, 0.12, 0.11), 6)


def well(g):
    """A village well: a log frame, a roof on two posts, the winch and a bucket."""
    for k in range(5):
        for a in range(4):
            y = 0.02 + k * 0.17 + (0.085 if a % 2 else 0)
            g.box(-0.68, y - (0.3 if k == 0 else 0), 0.46, 0.68, y + 0.165, 0.60, WOOD, shade(OLD, k, a), at=(0, 0, 0, a * math.pi / 2))
    g.quad([(-0.46, 0.55, 0.46), (0.46, 0.55, 0.46), (0.46, 0.55, -0.46), (-0.46, 0.55, -0.46)], METAL, (0.012, 0.014, 0.015))
    for x in (-0.80, 0.80):
        g.box(x - 0.06, -0.4, -0.06, x + 0.06, 2.0, 0.06, WOOD, DARK, skip='y')
    g.rod((-0.85, 1.30, 0), (0.85, 1.30, 0), 0.075, WOOD, OLD, 8)
    g.rod((0.84, 1.30, 0), (0.98, 1.30, 0), 0.015, RUST, (0.8, 0.7, 0.6), 4)
    g.rod((0.97, 1.30, 0), (0.97, 1.02, 0.12), 0.015, RUST, (0.8, 0.7, 0.6), 4)
    g.rod((0.96, 1.03, 0.12), (1.16, 1.03, 0.12), 0.018, WOOD, OLD, 5)
    g.rod((0.1, 1.24, 0.05), (0.1, 0.98, 0.05), 0.008, WIRE, (0.3, 0.3, 0.3), 3)
    g.tube(0.1, 0.05, 0.72, 0.98, 0.10, 0.135, METAL, (0.6, 0.62, 0.63), 9)
    for sg in (-1, 1):
        a, b = (0, 2.45), (sg * 0.85, 1.92)
        top = [(-1.05, a[1], a[0]), (1.05, a[1], a[0]), (1.05, b[1], b[0]), (-1.05, b[1], b[0])]
        g.quad(top if sg < 0 else top[::-1], WOOD, shade(DARK, sg))
        low = [(x, y - 0.035, z) for x, y, z in top]
        g.quad(low[::-1] if sg < 0 else low, WOOD, DARK)
        e = [(-1.05, b[1] - 0.035, b[0]), (1.05, b[1] - 0.035, b[0]), (1.05, b[1], b[0]), (-1.05, b[1], b[0])]
        g.quad(e if sg > 0 else e[::-1], WOOD, DARK)
    for x in (-0.80, 0.80):
        for sg in (-1, 1):
            f = [(x + sg * 0.03, 1.94, -0.72), (x + sg * 0.03, 1.94, 0.72), (x + sg * 0.03, 2.39, 0.0)]
            g.quad(f[::-1] if sg > 0 else f, WOOD, OLD)


def trig_sign(g):
    """A triangulation pyramid: three steel legs, a cylinder on the top, the concrete mark below."""
    rust = (0.75, 0.7, 0.66)
    top = (0, 4.6, 0)
    legs = [(1.5 * math.cos(a), -0.3, 1.5 * math.sin(a)) for a in (0.3, 0.3 + 2.094, 0.3 + 4.189)]
    at = lambda p, t: tuple(a + (b - a) * t for a, b in zip(p, top))
    for p in legs:
        g.rod(p, top, 0.03, RUST, rust, 5)
    for t in (0.32, 0.64):
        for a, b in zip(legs, legs[1:] + legs[:1]):
            g.rod(at(a, t), at(b, t), 0.018, RUST, rust, 4)
    g.tube(0, 0, 4.5, 5.35, 0.11, 0.11, METAL, BLACK, 9)
    g.rod((0, 5.33, 0), (0, 5.7, 0), 0.02, RUST, rust, 4)
    g.box(-0.13, -0.3, -0.13, 0.13, 0.22, 0.13, CONCRETE, GREY, skip='y')


def bin_(g):
    """A concrete street bin of the eighties with a steel insert."""
    n = 6
    ring = lambda r, y: [(r * math.cos(2 * math.pi * q / n), y, -r * math.sin(2 * math.pi * q / n)) for q in range(n)]
    a, b, c, d = ring(0.20, -0.05), ring(0.27, 0.62), ring(0.22, 0.62), ring(0.20, 0.40)
    for q in range(n):
        m = (q + 1) % n
        g.quad([a[q], a[m], b[m], b[q]], CONCRETE, shade(GREY, q))
        g.quad([b[q], b[m], c[m], c[q]], CONCRETE, GREY)
        g.quad([c[q], c[m], d[m], d[q]], RUST, (0.5, 0.45, 0.4))
    g.quad(d, HAY, (0.3, 0.28, 0.25))


def road_sign(g):
    """A post with a round sign (red rim, white field)."""
    g.tube(0, 0, -0.4, 2.75, 0.03, 0.03, METAL, (0.55, 0.56, 0.56), 7)
    n = 18
    disc = lambda r, z: [(r * math.cos(2 * math.pi * q / n), 2.4 + r * math.sin(2 * math.pi * q / n), z) for q in range(n)]
    out, inn = disc(0.33, 0.044), disc(0.245, 0.046)
    for q in range(n):
        m = (q + 1) % n
        g.quad([out[q], out[m], inn[m], inn[q]], METAL, (0.60, 0.03, 0.03))
        g.quad([disc(0.33, 0.034)[m], disc(0.33, 0.034)[q], out[q], out[m]][::-1], METAL, (0.5, 0.5, 0.5))
    g.quad(inn, METAL, (0.85, 0.85, 0.83))
    g.quad(disc(0.33, 0.034)[::-1], METAL, (0.35, 0.36, 0.36))


def culvert(g):
    """The end of a concrete pipe under the road, in a head wall; the pipe opens to +z."""
    n, r = 14, 0.32
    g.box(-1.1, -0.6, -0.25, -0.40, 0.42, 0.0, CONCRETE, GREY, skip='y')
    g.box(0.40, -0.6, -0.25, 1.1, 0.42, 0.0, CONCRETE, GREY, skip='y')
    g.box(-0.40, 0.281, -0.25, 0.40, 0.42, 0.0, CONCRETE, GREY, skip='xX')
    c = lambda rr, q, z: (rr * math.cos(2 * math.pi * q / n), -0.10 + rr * math.sin(2 * math.pi * q / n), z)
    for q in range(n):
        m = q + 1
        g.quad([c(0.38, m, -0.4), c(0.38, q, -0.4), c(0.38, q, 0.14), c(0.38, m, 0.14)][::-1], CONCRETE, shade(GREY, 1))
        g.quad([c(r, q, -0.4), c(r, m, -0.4), c(r, m, 0.14), c(r, q, 0.14)][::-1], CONCRETE, (0.3, 0.3, 0.29))
        g.quad([c(0.38, q, 0.14), c(0.38, m, 0.14), c(r, m, 0.14), c(r, q, 0.14)], CONCRETE, GREY)
    g.quad([c(r, q, -0.39) for q in range(n)], METAL, (0.01, 0.01, 0.01))


def transformer(g):
    """A kiosk substation: a steel box of 2.2 x 1.8 m on a plinth with louvred doors."""
    grey = lin('#8a938c')
    g.box(-1.2, -0.4, -1.0, 1.2, 0.28, 1.0, CONCRETE, GREY, skip='y')
    g.box(-1.1, 0.28, -0.9, 1.1, 2.4, 0.9, METAL, grey, skip='yY')
    g.box(-1.2, 2.4, -1.0, 1.2, 2.5, 1.0, METAL, shade(grey, 1))
    for x0, x1 in ((-1.02, -0.02), (0.02, 1.02)):
        g.box(x0, 0.36, 0.9, x1, 2.28, 0.93, METAL, shade(grey, x0), skip='z')
        for q in range(5):
            g.box(x0 + 0.18, 1.75 + q * 0.08, 0.93, x1 - 0.18, 1.79 + q * 0.08, 0.95, METAL, (0.12, 0.13, 0.13), skip='z')
        g.box(x1 - 0.12 if x0 < 0 else x0 + 0.06, 1.2, 0.93, x1 - 0.06 if x0 < 0 else x0 + 0.12, 1.36, 0.96, METAL, BLACK, skip='z')
    g.quad([(-0.72, 1.35, 0.936), (-0.32, 1.35, 0.936), (-0.52, 1.68, 0.936)], METAL, (0.75, 0.55, 0.03))
    for x in (-0.6, 0.0, 0.6):
        g.tube(x, -0.4, 2.5, 2.78, 0.07, 0.045, METAL, (0.30, 0.14, 0.09), 7)


def hydrant(g):
    """The hood of an underground fire hydrant: a red pyramid with a plate on a post."""
    red = (0.45, 0.04, 0.03)
    b, t = 0.42, 0.10
    for k in range(4):
        a = k * math.pi / 2
        c, s = math.cos(a), math.sin(a)
        P = lambda x, y, z: (c * x + s * z, y, -s * x + c * z)
        g.quad([P(-b, -0.05, b), P(b, -0.05, b), P(t, 0.62, t), P(-t, 0.62, t)], METAL, shade(red, k))
    g.quad([(-t, 0.62, t), (t, 0.62, t), (t, 0.62, -t), (-t, 0.62, -t)], METAL, red)
    g.box(-0.015, 0.62, -0.015, 0.015, 1.5, 0.015, METAL, (0.5, 0.5, 0.5), skip='yY')
    g.box(-0.16, 1.5, -0.01, 0.16, 1.72, 0.01, METAL, red)


# ---- the small things of the scenes

def cart(g):
    """A horse cart on rubber tyres, its shafts on the ground, some hay left in it."""
    for q in range(6):
        g.box(-0.72 + q * 0.245, 0.62, -1.3, -0.49 + q * 0.245, 0.66, 1.3, WOOD, shade(OLD, q))
    for sg in (-1, 1):
        g.quad([(sg * 0.76, 0.665, -1.3), (sg * 0.76, 0.665, 1.3), (sg * 1.0, 1.05, 1.35), (sg * 1.0, 1.05, -1.35)][::-1 if sg > 0 else 1], WOOD, shade(OLD, sg))
        g.quad([(sg * 0.785, 0.65, -1.3), (sg * 0.785, 0.65, 1.3), (sg * 1.025, 1.04, 1.35), (sg * 1.025, 1.04, -1.35)][::1 if sg > 0 else -1], WOOD, shade(DARK, sg))
        for z in (-1.1, 0.0, 1.1):
            g.rod((sg * 0.74, 0.55, z), (sg * 1.05, 1.12, z), 0.03, WOOD, DARK, 4)
        _wheel_x(g, sg * 0.98, 0.33, -0.1, 0.35, 0.16)
        g.rod((sg * 0.42, 0.56, 1.2), (sg * 0.36, 0.07, 3.3), 0.032, WOOD, shade(OLD, 7), 5)
    g.box(-0.9, 0.29, -0.15, 0.9, 0.37, -0.05, RUST, (0.8, 0.8, 0.8), skip='xX')
    g.box(-0.55, 0.37, -0.2, -0.45, 0.62, 0.0, WOOD, DARK, skip='yY')
    g.box(0.45, 0.37, -0.2, 0.55, 0.62, 0.0, WOOD, DARK, skip='yY')
    _mound(g, 0.62, 0.95, 0.28, HAY, (0.8, 0.72, 0.52), 9, y=0.64, z=-0.25)


def _mound(g, rx, rz, h, mat, tint, n=10, y=0.0, x=0.0, z=0.0, seed='m'):
    """A low heap: two rings and a top."""
    r = lambda k, q: 0.82 + 0.36 * h01(seed, k, q)
    a = [(x + rx * r(0, q) * math.cos(2 * math.pi * q / n), y - 0.04, z - rz * r(0, q) * math.sin(2 * math.pi * q / n)) for q in range(n)]
    b = [(x + 0.55 * rx * r(1, q) * math.cos(2 * math.pi * q / n), y + h * (0.55 + 0.3 * h01(seed, q)), z - 0.55 * rz * r(1, q) * math.sin(2 * math.pi * q / n)) for q in range(n)]
    for q in range(n):
        m = (q + 1) % n
        g.quad([a[q], a[m], b[m]], mat, shade(tint, seed, q))
        g.quad([a[q], b[m], b[q]], mat, shade(tint, seed, q, 1))
        g.quad([b[q], b[m], (x, y + h, z)], mat, shade(tint, seed, q, 2, by=0.1))


def fork(g):
    """A hay fork stuck into the ground."""
    g.rod((0, 0.24, 0), (0.16, 1.55, 0.10), 0.017, WOOD, OLD, 5)
    g.rod((-0.10, 0.22, 0.02), (0.10, 0.23, -0.02), 0.009, RUST, (1, 1, 1), 4)
    for x in (-0.10, 0.0, 0.10):
        g.rod((x, 0.22, 0), (x - 0.03, -0.08, -0.03), 0.007, RUST, (1, 1, 1), 3)


def straw_spill(g):
    """Straw that fell from the fork: flat heaps."""
    _mound(g, 0.95, 0.75, 0.13, HAY, (0.92, 0.84, 0.62), 11, seed='s1')
    _mound(g, 0.45, 0.38, 0.09, HAY, (0.85, 0.78, 0.58), 8, x=1.25, z=0.5, seed='s2')
    _mound(g, 0.34, 0.42, 0.07, HAY, (0.80, 0.72, 0.52), 7, x=-1.05, z=0.75, seed='s3')


def _stone(g, x, y, z, r, seed, tint):
    n = 6
    a = [(x + r * (0.8 + 0.4 * h01(seed, q)) * math.cos(1.047 * q), y - 0.25 * r, z - r * (0.8 + 0.4 * h01(seed, q)) * math.sin(1.047 * q)) for q in range(n)]
    b = [(x + r * (0.62 + 0.3 * h01(seed, q, 1)) * math.cos(1.047 * q + 0.3), y + r * (0.45 + 0.35 * h01(seed, q, 2)), z - r * (0.62 + 0.3 * h01(seed, q, 1)) * math.sin(1.047 * q + 0.3)) for q in range(n)]
    for q in range(n):
        m = (q + 1) % n
        g.quad([a[q], a[m], b[q]], CONCRETE, shade(tint, seed, q))
        g.quad([a[m], b[m], b[q]], CONCRETE, shade(tint, seed, q, 3))
        g.quad([b[q], b[m], (x, y + r * 0.85, z)], CONCRETE, shade(tint, seed, q, 4))


def stone_pile(g):
    """Field stones, carried to the corner of the field for a hundred years."""
    k = 0
    for ring, (n, r, y) in enumerate(((8, 1.15, 0.05), (5, 0.55, 0.32), (2, 0.18, 0.62))):
        for q in range(n):
            a = 2 * math.pi * (q + 0.4 * h01(ring, q)) / n
            _stone(g, r * math.cos(a), y, 0.8 * r * math.sin(a), 0.24 + 0.17 * h01(ring, q, 'r'), k, ((0.52, 0.50, 0.47), (0.50, 0.42, 0.38), (0.40, 0.40, 0.41))[k % 3])
            k += 1


def _leaf(g, base, tip, w, tint):
    """A leaf folded along its middle: it has two sides that do not touch."""
    b, t = np.array(base, float), np.array(tip, float)
    d = t - b
    side = np.cross(d, (0, 1, 0))
    side = side / (np.linalg.norm(side) or 1) * w
    mid = b + d * 0.45 + (0, 0.12 * np.linalg.norm(d), 0)
    for sg in (1, -1):
        f = [b, mid + sg * side - (0, 0.03, 0), t, mid]
        g.quad(f if sg > 0 else f[::-1], HAY, tint)
        g.quad([p - (0, 0.006, 0) for p in (f[::-1] if sg > 0 else f)], HAY, shade(tint, 1))


def weed_tall(g):
    """Dry tansy and wormwood: brown stems with flat heads."""
    for q in range(5):
        a, r, h = 2.4 * q + 0.4 * h01(q), 0.22 * h01(q, 1), 0.75 + 0.6 * h01(q, 2) + 0.023 * q
        x, z = r * math.cos(a), r * math.sin(a)
        t = (x * 1.9 + 0.05, h, z * 1.9)
        c = shade((0.55, 0.45, 0.42), q)
        g.rod((x, -0.05, z), t, 0.008, HAY, c, 3, cap=False)
        m = 5
        ring = [(t[0] + 0.065 * math.cos(6.283 * k / m), h + 0.012, t[2] - 0.065 * math.sin(6.283 * k / m)) for k in range(m)]
        g.quad(ring, HAY, shade((0.42, 0.32, 0.25), q))
        for k in range(m):
            g.quad([ring[(k + 1) % m], ring[k], (t[0], h - 0.05, t[2])], HAY, shade((0.35, 0.27, 0.22), q, k))


def weed_burdock(g):
    """Burdock: large leaves that lie down in October, two stems with burs."""
    for q in range(6):
        a, r = 6.283 * (q + 0.4 * h01(q)) / 6, 0.34 + 0.24 * h01(q, 1)
        _leaf(g, (0.03 * math.cos(a), 0.0, 0.03 * math.sin(a)), (r * math.cos(a), 0.05 + 0.2 * h01(q, 2), r * math.sin(a)), 0.12 + 0.06 * h01(q, 3), shade((0.42, 0.50, 0.42), q))
    for q in range(2):
        t = (0.12 - 0.3 * q, 0.95 + 0.2 * q, 0.1 * q)
        g.rod((0.02 * q, 0, 0), t, 0.012, HAY, (0.45, 0.36, 0.33), 3, cap=False)
        for k in range(3):
            p = (t[0] * (0.7 + 0.15 * k) + 0.05 * (k - 1), t[1] * (0.7 + 0.15 * k), 0.05 * (k % 2))
            g.box(p[0] - 0.022, p[1], p[2] - 0.022, p[0] + 0.022, p[1] + 0.04, p[2] + 0.022, HAY, (0.34, 0.25, 0.22), skip='y')


def weed_grass(g):
    """A tuft of tall dead grass that the first rains bent."""
    n = 9
    for q in range(n):
        a, r, h = 2.4 * q + 0.4 * h01(q, 'a'), 0.12 * h01(q, 'r'), 0.45 + 0.4 * h01(q, 'h')          # 2.4 rad: no two blades one way
        x, z, c, s = r * math.cos(a), r * math.sin(a), math.cos(a), math.sin(a)
        bend = 0.12 + 0.3 * h01(q, 'b')
        w = 0.014
        p = [(x, 0, z), (x + 0.35 * bend * c, 0.62 * h, z + 0.35 * bend * s), (x + bend * c, h * 0.93, z + bend * s)]
        tint = shade((0.95, 0.90, 0.72), q)
        off = [(-w * s, 0, w * c), (w * s, 0, -w * c), (w * c, 0, w * s)]
        for k in range(3):                                    # a blade with three sides: no face lies on another
            u, v = off[k], off[(k + 1) % 3]
            add = lambda P, o, f=1.0: tuple(i + j * f for i, j in zip(P, o))
            f = [add(p[0], u), add(p[0], v), add(p[1], v, 0.8), add(p[1], u, 0.8)]
            g.quad(f[::-1], HAY, tint)
            g.quad([add(p[1], u, 0.8), add(p[1], v, 0.8), p[2]][::-1], HAY, tint)


def tyre(g, y=0.0, x=0.0, z=0.0, r=0.42):
    """An old tyre, flat on the ground."""
    n = 12
    c = lambda q, rr, yy: (x + rr * math.cos(2 * math.pi * q / n), y + yy, z - rr * math.sin(2 * math.pi * q / n))
    prof = ((r * 0.55, 0.03), (r * 0.86, -0.02), (r, 0.05), (r, 0.15), (r * 0.86, 0.21), (r * 0.55, 0.17))
    for (r0, y0), (r1, y1) in zip(prof[1:], prof[2:] + prof[:1]):
        for q in range(n):
            g.quad([c(q, r0, y0), c(q + 1, r0, y0), c(q + 1, r1, y1), c(q, r1, y1)], METAL, (0.055, 0.055, 0.055) if r0 != r1 else (0.035, 0.035, 0.035))


def tyres(g):
    """Two tyres on each other and a third that leans on them."""
    tyre(g)
    tyre(g, 0.215, 0.07, 0.05, 0.40)
    tyre(g, 0.0, 0.95, 0.35, 0.38)


def engine_cover(g):
    """The torn off cover of an engine and a grille in the grass."""
    blue, rust = lin('#5d7f93'), (0.95, 0.85, 0.78)
    p = [(-0.62, 0.02), (-0.55, 0.24), (-0.2, 0.33), (0.25, 0.30), (0.6, 0.05)]
    for k, ((a, ya), (b, yb)) in enumerate(zip(p, p[1:])):
        g.quad([(a, ya, 0.5), (b, yb, 0.5), (b, yb, -0.55), (a, ya, -0.55)], METAL, shade(blue, k))
        g.quad([(a, ya - 0.012, -0.55), (b, yb - 0.012, -0.55), (b, yb - 0.012, 0.5), (a, ya - 0.012, 0.5)], RUST, rust)
    g.box(0.85, 0.0, -0.3, 1.35, 0.05, 0.35, RUST, rust, skip='y')
    for q in range(5):
        g.box(0.9 + q * 0.09, 0.05, -0.25, 0.93 + q * 0.09, 0.075, 0.3, RUST, (0.6, 0.55, 0.5), skip='y')


def gearbox(g):
    """Cast iron: a gearbox with a flange and a shaft."""
    c = (0.7, 0.62, 0.55)
    g.box(-0.3, -0.03, -0.2, 0.3, 0.32, 0.2, RUST, c, skip='y')
    g.box(-0.2, 0.32, -0.13, 0.2, 0.38, 0.13, RUST, shade(c, 1), skip='y')
    g.rod((0.29, 0.17, 0), (0.42, 0.17, 0), 0.19, RUST, shade(c, 2), 10)
    g.rod((0.42, 0.17, 0), (0.75, 0.15, 0.03), 0.035, RUST, c, 6)
    g.rod((-0.62, 0.05, 0.45), (0.2, 0.03, 0.62), 0.03, RUST, c, 5)


def barrel(g):
    """A steel drum, dented, half blue and half rust."""
    n = 12
    ring = lambda r, y: [(r * math.cos(2 * math.pi * q / n), y, -r * math.sin(2 * math.pi * q / n)) for q in range(n)]
    hs = ((0.285, -0.04), (0.285, 0.28), (0.30, 0.30), (0.285, 0.32), (0.285, 0.57), (0.30, 0.59), (0.285, 0.61), (0.285, 0.87))
    for k, ((r0, y0), (r1, y1)) in enumerate(zip(hs, hs[1:])):
        a, b = ring(r0, y0), ring(r1, y1)
        for q in range(n):
            m = (q + 1) % n
            rusty = h01(q // 3, k // 3) < 0.45
            g.quad([a[q], a[m], b[m], b[q]], RUST if rusty else METAL, (1, 0.95, 0.9) if rusty else shade((0.09, 0.17, 0.25), q))
    g.quad(ring(0.27, 0.855), RUST, (0.8, 0.75, 0.7))


def crate(g):
    """Slatted boxes for apples and potatoes: two on each other, one turned over."""
    def one(at, seed):
        for z in (-0.19, 0.19):
            for q in range(3):
                g.box(-0.3, 0.015 + q * 0.09, z - 0.008, 0.3, 0.085 + q * 0.09, z + 0.008, WOOD, shade(OLD, seed, q, z), at=at)
        for x in (-0.292, 0.292):
            g.box(x - 0.008, 0.012, -0.181, x + 0.008, 0.28, 0.181, WOOD, shade(OLD, seed, x), at=at, skip='zZ')
        g.box(-0.283, 0.02, -0.181, 0.283, 0.035, 0.181, WOOD, shade(DARK, seed), at=at, skip='xXzZ')
    one((0, 0, 0, 0.1), 1)
    one((0.03, 0.285, 0.01, -0.12), 2)
    one((0.78, 0, 0.3, 0.9), 3)


def planks(g):
    """A stack of old boards on two sleepers, some slid off."""
    for x in (-0.8, 0.8):
        g.box(x - 0.08, -0.04, -0.4, x + 0.08, 0.10, 0.4, WOOD, DARK, skip='y')
    for q in range(9):
        k, r = q % 3, q // 3
        z = -0.3 + k * 0.24
        g.box(-1.25 + 0.2 * h01(q), 0.104 + r * 0.043, z, 1.15 + 0.25 * h01(q, 1), 0.142 + r * 0.043, z + 0.2, WOOD, shade(OLD, q))
    g.box(-1.0, 0.0, -0.1, 1.3, 0.035, 0.09, WOOD, shade(OLD, 'x'), at=(0.1, 0.0, 0.72, 0.13), skip='y')


def potato_heap(g):
    """Potatoes under straw and earth: the store of the winter, open at one end."""
    _mound(g, 1.7, 0.95, 0.72, HAY, (0.62, 0.52, 0.42), 13, seed='p')
    for q in range(16):
        a, r = 6.283 * h01(q, 'a'), 0.38 * math.sqrt(h01(q, 'r'))
        _spud(g, 1.55 + r * math.cos(a), 0.05 + 0.10 * (1 - r / 0.4), 0.15 + r * math.sin(a), 0.045 + 0.02 * h01(q, 's'), q)


def _spud(g, x, y, z, r, seed):
    n = 4
    ring = [(x + 1.25 * r * math.cos(1.571 * q + seed), y, z - r * math.sin(1.571 * q + seed)) for q in range(n)]
    for q in range(n):
        g.quad([ring[q], ring[(q + 1) % n], (x, y + 0.8 * r, z)], HAY, shade((0.75, 0.62, 0.75), seed, q))
        g.quad([ring[(q + 1) % n], ring[q], (x, y - 0.8 * r, z)], HAY, (0.4, 0.35, 0.4))


def sacks(g):
    """Three filled sacks, one of them fallen."""
    def sack(x, z, h, seed, lie=None):
        n = 8
        prof = ((0.20, 0.0), (0.25, 0.18), (0.23, 0.45), (0.10, 0.62), (0.13, 0.70))
        P = lambda r, y, q: ((x + r * math.cos(6.283 * q / n), y * h, z - 0.8 * r * math.sin(6.283 * q / n)) if lie is None else
                             (x + y * h * math.cos(lie) + r * math.sin(6.283 * q / n) * math.sin(lie), 0.19 + r * 0.75 * math.cos(6.283 * q / n), z - y * h * math.sin(lie) + r * math.sin(6.283 * q / n) * math.cos(lie)))
        for (r0, y0), (r1, y1) in zip(prof, prof[1:]):
            for q in range(n):
                f = [P(r0, y0, q), P(r0, y0, q + 1), P(r1, y1, q + 1), P(r1, y1, q)]
                g.quad(f if lie is None else f[::-1], HAY, shade((0.95, 0.85, 0.80), seed, q, by=0.1))
        if lie is not None:
            g.quad([P(0.20, 0.0, q) for q in range(n)], HAY, (0.75, 0.68, 0.62))
    sack(0, 0, 1.0, 1)
    sack(0.52, 0.12, 0.92, 2)
    sack(-0.45, 0.45, 1.0, 3, lie=0.6)


def bench_log(g):
    """Half of a log on two stumps."""
    n = 7
    a = [(0.17 * math.cos(math.pi * q / (n - 1)), 0.42 - 0.17 * math.sin(math.pi * q / (n - 1))) for q in range(n)]
    for (za, ya), (zb, yb) in zip(a, a[1:]):
        g.quad([(-1.1, ya, za), (1.1, ya, za), (1.1, yb, zb), (-1.1, yb, zb)][::-1], WOOD, DARK)
    g.quad([(-1.1, 0.42, 0.17), (1.1, 0.42, 0.17), (1.1, 0.42, -0.17), (-1.1, 0.42, -0.17)], WOOD, OLD)
    for x, sg in ((-1.1, -1), (1.1, 1)):
        f = [(x, y, z) for z, y in a]
        g.quad(f if sg > 0 else f[::-1], WOOD, OLD)
    for x in (-0.75, 0.75):
        g.tube(x, 0, -0.1, 0.27, 0.14, 0.13, WOOD, DARK, 8, cap=False)


def feeder(g):
    """A feeding rack for deer: a roof of boards on four poles, hay in the rack."""
    for x in (-0.9, 0.9):
        for z in (-0.45, 0.45):
            g.rod((x, -0.4, z), (x, 1.75, z), 0.05, WOOD, DARK, 5)
    for sg in (-1, 1):
        top = [(-1.2, 2.15, 0), (1.2, 2.15, 0), (1.2, 1.68, sg * 0.85), (-1.2, 1.68, sg * 0.85)]
        g.quad(top if sg < 0 else top[::-1], WOOD, shade(OLD, sg))
        low = [(x, y - 0.035, z) for x, y, z in top]
        g.quad(low[::-1] if sg < 0 else low, WOOD, DARK)
        e = [(-1.2, 1.645, sg * 0.85), (1.2, 1.645, sg * 0.85), (1.2, 1.68, sg * 0.85), (-1.2, 1.68, sg * 0.85)]
        g.quad(e if sg > 0 else e[::-1], WOOD, OLD)
        for q in range(7):
            x = -0.78 + q * 0.26
            g.rod((x, 0.55, 0.02 * sg), (x, 1.28, sg * 0.40), 0.018, WOOD, shade(OLD, q), 4)
    for y, z in ((1.28, 0.42), (1.28, -0.42), (0.55, 0.0)):
        g.rod((-0.9, y, z), (0.9, y, z), 0.028, WOOD, DARK, 5)
    _mound(g, 0.75, 0.26, 0.55, HAY, (0.8, 0.72, 0.5), 9, y=0.75)


def rubble_heap(g):
    """Bricks, lumps of concrete and a bent bar: what was left of a shed."""
    _mound(g, 1.5, 1.1, 0.5, CONCRETE, (0.42, 0.36, 0.32), 11, seed='r')
    for q in range(17):
        a, r = 6.283 * h01(q, 'a'), 1.45 * math.sqrt(h01(q, 'r'))
        y = 0.46 * max(0.0, 1 - r / 1.45) + 0.02 + 0.0127 * q
        g.box(-0.125, -0.04, -0.06, 0.125, 0.045, 0.06, BRICK, shade((0.95, 0.88, 0.82), q), at=(r * math.cos(a), y, 0.75 * r * math.sin(a), 6.283 * h01(q, 'y')), skip='y')
    for q in range(3):
        _stone(g, -0.9 + 0.9 * q, 0.15 + 0.1 * (q % 2), 0.45 - 0.5 * (q % 2), 0.27, ('c', q), (0.62, 0.61, 0.58))
    g.rod((-0.5, 0.3, -0.2), (0.35, 0.85, 0.1), 0.012, RUST, (1, 1, 1), 4)
    g.rod((0.35, 0.85, 0.1), (0.85, 0.7, 0.35), 0.012, RUST, (1, 1, 1), 4)


def stump(g):
    """The stump of a large tree and a cut round beside it."""
    n = 11
    ring = lambda r, y, s, x=0.0, z=0.0: [(x + r * (0.9 + 0.2 * h01(s, q)) * math.cos(2 * math.pi * q / n), y, z - r * (0.9 + 0.2 * h01(s, q)) * math.sin(2 * math.pi * q / n)) for q in range(n)]
    for (a, b), x, z in (((ring(0.48, -0.1, 1), ring(0.33, 0.38, 1)), 0, 0), ((ring(0.26, -0.03, 2, 0.95, 0.35), ring(0.26, 0.30, 2, 0.95, 0.35)), 0, 0)):
        for q in range(n):
            g.quad([a[q], a[(q + 1) % n], b[(q + 1) % n], b[q]], WOOD, shade((0.25, 0.22, 0.19), q))
        g.quad(b, WOOD, (0.8, 0.68, 0.5))


def pasture_gate(g):
    """The gate of a pasture: five poles in a frame, 3 m, half open on its post."""
    g.rod((0, -0.5, 0), (0, 1.45, 0), 0.085, WOOD, DARK, 7)
    g.rod((3.1, -0.5, 0), (3.1, 1.4, 0), 0.085, WOOD, DARK, 7)
    c, s = math.cos(0.9), math.sin(0.9)
    P = lambda t, y: (0.1 + t * c, y, 0.1 + t * s)
    for y in (0.25, 0.5, 0.75, 1.0, 1.22):
        g.rod(P(0.0, y), P(2.8, y - 0.05), 0.026, WOOD, shade(OLD, y), 5)
    for t in (0.08, 2.7):
        g.rod(P(t, 0.14), P(t, 1.3), 0.034, WOOD, OLD, 5)
    g.rod(P(0.1, 0.25), P(2.7, 1.15), 0.024, WOOD, OLD, 4)


def ball(g):
    """A football that somebody forgot."""
    r, n, m = 0.11, 8, 5
    P = lambda i, k: (r * math.sin(math.pi * k / m) * math.cos(2 * math.pi * i / n), r - 0.01 + r * math.cos(math.pi * k / m), -r * math.sin(math.pi * k / m) * math.sin(2 * math.pi * i / n))
    for k in range(m):
        for i in range(n):
            f = [P(i, k + 1), P(i + 1, k + 1), P(i + 1, k), P(i, k)]
            f = f[:3] if k == 0 else [f[0], f[2], f[3]] if k == m - 1 else f
            g.quad(f, METAL, (0.05, 0.05, 0.05) if (i + 2 * k) % 5 == 0 else (0.62, 0.60, 0.55))


def log_pile(g):
    """Alder logs for the stove, 1 m long, between two stakes."""
    k = 0
    for row in range(4):
        for q in range(7 - (row % 2)):
            x = -0.78 + 0.26 * q + 0.13 * (row % 2)
            r = 0.105 + 0.022 * h01(row, q)
            g.rod((x, 0.10 + row * 0.215, -0.5 + 0.06 * h01(k)), (x, 0.10 + row * 0.215, 0.5 + 0.06 * h01(k, 1)), r, WOOD, shade((0.62, 0.45, 0.32), k), 6)
            k += 1
    for x in (-0.97, 0.97):
        g.rod((x, -0.3, 0), (x * 1.04, 1.1, 0), 0.035, WOOD, DARK, 5)


PARTS = {'hay_roll': hay_roll, 'haystack': haystack, 'seeder': seeder, 'harrow': harrow, 'tractor_wreck': tractor_wreck, 'trailer_wreck': trailer_wreck,
         'concrete_ring': concrete_ring, 'hunting_tower': hunting_tower, 'silage_pit': silage_pit, 'old_pole': old_pole, 'pasture_fence': pasture_fence,
         'trough': trough, 'scarecrow': scarecrow, 'campfire': campfire, 'goal': goal, 'foundation': foundation, 'well': well, 'trig_sign': trig_sign,
         'bin': bin_, 'road_sign': road_sign, 'culvert': culvert, 'transformer': transformer, 'hydrant': hydrant,
         'cart': cart, 'fork': fork, 'straw_spill': straw_spill, 'stone_pile': stone_pile, 'weed_tall': weed_tall, 'weed_burdock': weed_burdock, 'weed_grass': weed_grass,
         'tyres': tyres, 'engine_cover': engine_cover, 'gearbox': gearbox, 'barrel': barrel, 'crate': crate, 'planks': planks, 'potato_heap': potato_heap, 'sacks': sacks,
         'bench_log': bench_log, 'feeder': feeder, 'rubble_heap': rubble_heap, 'stump': stump, 'pasture_gate': pasture_gate, 'ball': ball, 'log_pile': log_pile}
# what stops a player or a car: boxes (x0, y0, z0, x1, y1, z1); the other parts are small, or a car runs them over
COL = {'hay_roll': [(-0.6, 0, -0.62, 0.6, 1.3, 0.62)], 'haystack': [(-1.35, 0, -1.35, 1.35, 2.2, 1.35)], 'seeder': [(-2.05, 0, -0.45, 2.05, 1.27, 0.45)],
       'tractor_wreck': [(-1.05, 0, -1.1, 1.05, 2.4, 0.5), (-0.8, 0, 0.5, 0.8, 1.44, 2.2)], 'trailer_wreck': [(-1.2, 0, -2.1, 1.2, 1.45, 2.05)],
       'concrete_ring': [(-0.55, 0, -0.55, 0.55, 0.84, 0.55), (1.1, 0, -0.35, 2.2, 1.0, 0.9)],
       'hunting_tower': [(x - 0.08, 0, z - 0.08, x + 0.08, 3.3, z + 0.08) for x in (-0.95, 0.95) for z in (-0.95, 0.95)] + [(-0.95, 3.3, -0.95, 0.95, 5.3, 0.95)],
       'silage_pit': [(-2.85, -0.3, -6, -2.5, 1.5, 6), (2.5, -0.3, -6, 2.85, 1.5, 6), (-2.5, -0.3, -5.9, 2.5, 0.9, -3.4)], 'old_pole': [(-0.14, 0, -0.12, 0.14, 7.4, 0.33)],
       'pasture_fence': [(-3.05, 0, -0.08, 3.05, 1.2, 0.12)], 'trough': [(-1.1, 0, -0.42, 1.1, 0.62, 0.42)], 'goal': [(-1.56, 0, -0.06, -1.45, 2, 0.06), (1.45, 0, -0.06, 1.56, 2, 0.06)],
       'foundation': [(-4, -0.3, -3, 1.2, 0.42, -2.6), (-4, -0.3, -2.6, -3.6, 0.36, 3), (-3.6, -0.3, 2.6, 0.4, 0.26, 3), (3.6, -0.3, -2.6, 4, 0.34, 1.1), (0.25, -0.3, -0.9, 1.45, 0.9, 0.3), (-4, 0.4, -3, -2.6, 1.35, -2.6)],
       'well': [(-0.7, 0, -0.7, 0.7, 0.95, 0.7), (-0.86, 0, -0.06, -0.74, 2, 0.06), (0.74, 0, -0.06, 0.86, 2, 0.06)], 'trig_sign': [(-0.13, 0, -0.13, 0.13, 0.22, 0.13)],
       'bin': [(-0.25, 0, -0.25, 0.25, 0.62, 0.25)], 'road_sign': [(-0.03, 0, -0.03, 0.03, 2.7, 0.03)], 'transformer': [(-1.2, 0, -1, 1.2, 2.5, 1)], 'hydrant': [(-0.4, 0, -0.4, 0.4, 0.62, 0.4)],
       'cart': [(-1.05, 0, -1.35, 1.05, 1.05, 1.35)], 'stone_pile': [(-1.2, 0, -0.9, 1.2, 0.45, 0.9), (-0.7, 0.4, -0.5, 0.7, 0.8, 0.5)], 'potato_heap': [(-1.3, 0, -0.65, 1.3, 0.5, 0.65)],
       'feeder': [(-0.95, 0, -0.5, 0.95, 1.6, 0.5)], 'rubble_heap': [(-1.1, 0, -0.75, 1.1, 0.35, 0.75)], 'stump': [(-0.35, 0, -0.35, 0.35, 0.38, 0.35)], 'barrel': [(-0.27, 0, -0.27, 0.27, 0.87, 0.27)],
       'pasture_gate': [(-0.08, 0, -0.08, 0.08, 1.4, 0.08), (3.02, 0, -0.08, 3.18, 1.4, 0.08)], 'log_pile': [(-1.0, 0, -0.5, 1.0, 0.85, 0.5)], 'planks': [(-1.2, 0, -0.35, 1.2, 0.22, 0.4)]}
# the free radius round the origin that a part needs
RADIUS = {'hay_roll': 0.9, 'haystack': 1.9, 'seeder': 2.2, 'harrow': 1.8, 'tractor_wreck': 2.4, 'trailer_wreck': 3.6, 'concrete_ring': 2.3, 'hunting_tower': 2.2, 'silage_pit': 6.6, 'old_pole': 0.5,
          'pasture_fence': 3.2, 'cart': 1.6, 'stone_pile': 1.4, 'potato_heap': 1.8, 'feeder': 1.2, 'rubble_heap': 1.6, 'log_pile': 1.1, 'planks': 1.3, 'trough': 1.2, 'scarecrow': 0.8, 'campfire': 1.7, 'goal': 1.8, 'foundation': 5.0, 'well': 1.2, 'trig_sign': 1.6, 'bin': 0.3, 'road_sign': 0.35, 'culvert': 0.6, 'transformer': 1.6, 'hydrant': 0.6}


# ============================================================================= the scenes of a field
#
# A scene is a small story in a local frame: the front, where people come from, looks to +z. SCENES[name](h) gives
#   r       the free radius it needs
#   items   [(part, x, z, yaw[, scale[, dy]])]
#   mud     [(x, z, rx, rz, yaw, kind)] trodden ground: kind 'mud' (wet, with puddles), 'dirt' (worn), 'straw'
#   ruts    [[(x, z), ...]] tyre marks, the last point is the one in the scene;  paths  the same for feet
#   trees   [(kind, x, z, height m)]
#   weeds   [(x, z, r, n)] n weeds within r
# h(*key) = a number 0..1 of this field: every field gets its own version.

def scene_wreck(h):
    m = 1 if h('side') < 0.5 else -1
    out = dict(r=9.0, items=[('tractor_wreck', 0, 0, 0.5 * m + 0.4 * (h('y') - 0.5)), ('engine_cover', 2.5 * m, 2.3, 5 * h('c')), ('gearbox', -2.4 * m, 1.6, 6 * h('g')),
                             ('tyres', 3.4 * m, -0.9, 6 * h('t')), ('barrel', -2.2 * m, -1.7, 1.0), ('planks', -3.6 * m, 3.4, 0.7 * m)],
               mud=[(0.2 * m, 0.7, 4.0, 3.1, 0.3 * m, 'mud'), (3.2 * m, 3.6, 2.1, 1.5, 0.2, 'mud')],
               ruts=[[(7.0 * m, 9.0), (4.6 * m, 6.2), (2.4 * m, 3.4), (0.6 * m, 1.8)], [(-5.5 * m, 8.5), (-3.2 * m, 5.2), (-0.6 * m, 2.6)]],
               trees=[('lilac', -4.6 * m, -3.6, 2.6), ('lilac', -3.4 * m, -4.6, 2.1), ('birch', 4.8 * m, -4.4, 6.5 + 2 * h('b'))], weeds=[(0, -2.7, 1.6, 5), (-4.2 * m, -2.2, 1.6, 4), (4.4 * m, -2.4, 1.2, 3)])
    if h('fire') < 0.5:
        out['items'].append(('campfire', 5.2 * m, 5.4, h('f') * 6))
        out['mud'].append((5.2 * m, 5.4, 1.7, 1.5, 0, 'dirt'))
    else:
        out['items'] += [('crate', 1.2 * m, 4.4, h('k')), ('sacks', 4.6 * m, 4.6, 2.0)]
    return out


def scene_ruin(h):
    m = 1 if h('side') < 0.5 else -1
    trees = [('rowan', (-8.5 - 5.5 * (q % 3) + 1.4 * h(q, 'x')) * m, -2.5 - 6.0 * (q // 3) + 1.4 * h(q, 'z'), 3.0 + 1.3 * h(q)) for q in range(9) if h(q, 'dead') < 0.8]
    return dict(r=15.0, items=[('foundation', 0, 0, 0.0), ('well', 8.2 * m, 4.4, -0.5 * m), ('rubble_heap', 5.8 * m, -4.4, 6 * h('r')), ('barrel', 5.2 * m, 2.4, 0), ('stump', -6.6 * m, 4.4, h('s')),
                               ('bench_log', 3.6 * m, 5.4, 0.2), ('log_pile', -5.8 * m, 0.5, 1.4), ('crate', -7.6 * m, -3.2, 1.0)],
                mud=[(8.2 * m, 4.6, 2.0, 1.7, 0, 'mud'), (2.6 * m, 4.4, 2.2, 1.4, 0, 'dirt')], ruts=[], paths=[[(8.0 * m, 4.6), (5.4 * m, 5.0), (2.6 * m, 4.4), (1.8 * m, 2.2)], [(4.0 * m, 14.0), (3.4 * m, 9.0), (2.6 * m, 4.6)]],
                trees=trees + [('lilac', -5.4 * m, -4.4, 3.0), ('lilac', -4.2 * m, -5.4, 2.6), ('lilac', -6.6 * m, -3.0, 2.2), ('lilac', 5.6 * m, -1.4, 2.4), ('linden', 11.5 * m, -6.0, 12.0 + 2.5 * h('l'))],
                weeds=[(-1.5, 0.6, 1.8, 5), (2.8 * m, -1.4, 1.4, 4), (-5.0 * m, 3.0, 1.0, 3), (7.4 * m, -4.6, 1.3, 3)])


def scene_pasture(h):
    m = 1 if h('side') < 0.5 else -1
    items = [('pasture_fence', (-9.2 + 6.0 * q) * m, -6.0, 0.0 if m > 0 else math.pi) for q in range(4)] + [('pasture_fence', -12.2 * m, -3.0 + 6.0 * q, math.pi / 2) for q in range(2)]
    items += [('pasture_gate', -12.2 * m, 9.1, -math.pi / 2 if m > 0 else math.pi / 2), ('trough', -6.2 * m, -2.6, 0.15), ('tyres', -9.6 * m, -3.6, h('t') * 6), ('barrel', -4.2 * m, -3.6, 0), ('stump', 4.6 * m, 1.6, 0),
              ('hay_roll', 1.6 * m, -2.6, 0.5)]
    return dict(r=16.0, items=items + [('straw_spill', 2.2 * m, -1.0, 1.0)], mud=[(-6.2 * m, -2.2, 3.4, 2.3, 0, 'mud'), (1.7 * m, -1.8, 2.5, 1.9, 0, 'mud'), (-11.4 * m, 7.4, 1.7, 2.3, 0, 'mud')], ruts=[],
                paths=[[(-11.2 * m, 7.6), (-9.8 * m, 3.6), (-6.4 * m, -0.6)], [(-5.0 * m, -1.6), (-1.6 * m, -0.6), (1.4 * m, -0.6)], [(1.6 * m, -0.8), (4.6 * m, 4.0), (5.8 * m, 11.0)]],
                trees=[('birch', 8.4 * m, -8.0, 11 + 3 * h('b')), ('rowan', -14.6 * m, -8.4, 4.2), ('lilac', -10.6 * m, -8.2, 2.4), ('lilac', 3.0 * m, -8.4, 2.2)], weeds=[(-9.0 * m, -6.7, 2.2, 5), (-1.0 * m, -6.7, 2.6, 5), (8.4 * m, -6.6, 1.4, 3)])


def scene_haystacks(h):
    m = 1 if h('side') < 0.5 else -1
    return dict(r=10.5, items=[('haystack', 0, 0, 6 * h(1)), ('haystack', 5.0 * m, -2.0, 6 * h(2), 0.82), ('haystack', -4.6 * m, -2.6, 6 * h(3), 0.92), ('fork', 1.7 * m, 1.7, 6 * h('f')), ('cart', -3.0 * m, 3.6, 0.5 * m + math.pi * (h('c') < 0.5)),
                               ('straw_spill', 0.6 * m, 2.4, 1.0), ('straw_spill', -1.6 * m, 4.6, 2.5), ('straw_spill', 4.4 * m, 0.6, 4.0), ('bench_log', 4.4 * m, 3.6, -0.5 * m), ('sacks', -5.4 * m, 0.8, 1.0)],
                mud=[(0.3 * m, 2.2, 4.4, 2.6, 0.15, 'straw'), (-2.8 * m, 4.8, 2.4, 1.7, 0.4, 'dirt')], ruts=[[(-7.0 * m, 10.0), (-5.0 * m, 7.4), (-3.2 * m, 5.0)]],
                trees=[('lilac', 7.2 * m, -5.0, 2.5), ('birch', -7.6 * m, -6.0, 10 + 3 * h('b')), ('rowan', 8.6 * m, -3.6, 3.6)], weeds=[(6.8 * m, -3.4, 1.5, 4), (-6.6 * m, -3.8, 1.3, 3)])


def scene_pitch(h):
    return dict(r=16.0, items=[('goal', -11.5, -1.0, math.pi / 2), ('goal', 11.5, -1.0, -math.pi / 2), ('bench_log', -2.6, 6.6, math.pi), ('bench_log', 1.6, 6.9, math.pi + 0.1), ('crate', 3.9, 7.0, 1.0), ('ball', 3.5 - 6 * h('b'), 1.8, 0),
                               ('tyres', -5.6, 7.2, 2.0), ('tyres', -7.4, 6.6, 4.0), ('stump', 6.0, 7.4, 0), ('barrel', 7.6, 6.8, 0), ('campfire', -9.6, 9.0, 1.0)],
                mud=[(-10.0, -1.0, 1.7, 2.3, 0, 'mud'), (10.0, -1.0, 1.7, 2.3, 0, 'mud'), (0, -1.0, 2.8, 2.3, 0.2, 'dirt'), (-0.4, 5.4, 4.8, 1.0, 0, 'dirt'), (5.4 - 3 * h('p'), -4.0, 1.7, 1.1, 0.6, 'dirt'), (-9.6, 9.0, 1.8, 1.6, 0, 'dirt')], ruts=[],
                paths=[[(-0.8, 15.5), (-0.4, 10.0), (-0.4, 5.8)], [(-1.8, 5.4), (-5.6, 5.6), (-9.0, 8.4)]], trees=[('lilac', -12.0, 10.0, 2.7), ('birch', 8.6, 9.6, 9.5), ('birch', 10.4, 8.6, 7.5), ('rowan', -14.0, 5.4, 4.0), ('linden', 1.0, -13.0, 12.0), ('lilac', -5.0, -12.6, 2.6), ('lilac', 6.6, -12.0, 2.3), ('birch', -9.5, -11.0, 8.0)],
                weeds=[(-12.9, -4.6, 1.2, 4), (12.9, 3.4, 1.2, 4), (-6.4, 8.4, 1.3, 4), (6.6, 8.6, 1.3, 4)])


def scene_silage(h):
    m = 1 if h('side') < 0.5 else -1
    return dict(r=12.5, items=[('silage_pit', 0, -2.0, 0.0), ('tyres', 3.9 * m, 4.6, h('t') * 6), ('tyres', 4.6 * m, 2.2, 2 + h('t')), ('barrel', -3.8 * m, 5.2, 0), ('fork', 1.2 * m, -2.6, 1.0), ('concrete_ring', -5.4 * m, 0.4, 1.4), ('planks', 5.2 * m, -2.4, 1.5)],
                mud=[(0, 1.2, 2.2, 4.2, 0, 'mud'), (0.4 * m, 6.6, 3.8, 2.2, 0, 'mud')], ruts=[[(3.0 * m, 12.5), (1.6 * m, 9.6), (0.4 * m, 6.4), (0, 1.6)]],
                trees=[('birch', -5.8 * m, -7.2, 6.5), ('birch', -7.0 * m, -5.4, 5.0), ('rowan', 5.6 * m, -7.0, 3.8), ('lilac', 6.8 * m, -5.2, 2.2)], weeds=[(3.9 * m, -4.6, 1.2, 4), (-4.2 * m, -4.0, 1.2, 4), (-5.4 * m, 2.6, 1.0, 3)])


def scene_hunting(h):
    m = 1 if h('side') < 0.5 else -1
    return dict(r=13.5, items=[('hunting_tower', 0, -2.0, 0.0), ('feeder', 6.2 * m, 5.6, 0.7 * m), ('stump', -3.0 * m, 1.6, h('s') * 3), ('log_pile', -4.6 * m, -2.0, 0.3), ('bench_log', 2.6 * m, 0.6, 0.6)],
                mud=[(6.2 * m, 5.6, 2.4, 1.9, 0.5, 'mud')], ruts=[], paths=[[(6.0 * m, 5.4), (3.2 * m, 2.8), (0.4, 0.9)], [(-3.0 * m, 13.5), (-1.6 * m, 7.0), (0.3, 1.0)]],
                trees=[('spruce', -5.4 * m, -6.4, 12.0), ('spruce', -2.2 * m, -7.4, 9.0), ('birch', 3.4 * m, -6.8, 11.0), ('spruce', -8.0 * m, -4.4, 6.0), ('rowan', 5.6 * m, -5.4, 4.0), ('pine', 7.4 * m, -7.8, 10.0)], weeds=[(1.0, -4.2, 1.6, 4), (8.4 * m, 4.2, 1.0, 3)])


def scene_seeder(h):
    m = 1 if h('side') < 0.5 else -1
    return dict(r=9.5, items=[('seeder', 0, 0, 0.25 * m), ('harrow', 4.6 * m, -1.6, 0.8), ('sacks', -3.2 * m, 1.6, h('s') * 6), ('barrel', -3.8 * m, -0.2, 0), ('stone_pile', -5.6 * m, -3.6, h('p') * 6), ('crate', 2.4 * m, 2.8, 0.5)],
                mud=[(0.2 * m, 0.4, 3.6, 2.1, 0.2, 'mud')], ruts=[[(5.0 * m, 9.5), (2.8 * m, 6.0), (0.8 * m, 2.6), (0.2 * m, 0.8)]],
                trees=[('lilac', -6.8 * m, -5.2, 2.6), ('rowan', -4.2 * m, -5.6, 4.0), ('lilac', 6.2 * m, -4.6, 2.0)], weeds=[(0, -1.6, 1.8, 5), (4.6 * m, -2.8, 1.3, 4), (-5.6 * m, -2.0, 1.4, 4)])


def scene_potato(h):
    m = 1 if h('side') < 0.5 else -1
    return dict(r=9.5, items=[('scarecrow', 0.6 * m, -2.6, 0.3 * m), ('potato_heap', -2.4 * m, 0.4, 0.3 * m), ('sacks', 1.4 * m, 1.6, 6 * h('s')), ('crate', 3.2 * m, 0.8, 1.2), ('crate', 0.6 * m, 3.0, 2.8), ('fork', -0.2 * m, 1.0, 2.0), ('campfire', 5.0 * m, 3.8, 0), ('cart', -4.8 * m, 4.0, 0.9 * m)],
                mud=[(0.2 * m, 1.6, 4.0, 2.2, 0, 'mud'), (5.0 * m, 3.8, 1.9, 1.7, 0, 'dirt')], ruts=[[(-7.5 * m, 9.0), (-5.8 * m, 6.4), (-3.6 * m, 3.4)]], paths=[[(5.0 * m, 3.8), (3.0 * m, 2.6), (1.6 * m, 2.0)]],
                trees=[('rowan', 6.8 * m, -3.6, 3.8), ('lilac', 5.4 * m, -4.8, 2.3)], weeds=[(5.8 * m, -2.4, 1.3, 4), (-5.2 * m, -1.8, 1.4, 4)])


def scene_trailer(h):
    m = 1 if h('side') < 0.5 else -1
    return dict(r=9.5, items=[('trailer_wreck', 0, 0, 0.9 * m), ('planks', 3.6 * m, 1.6, 0.4), ('tyres', -3.2 * m, 2.0, h('t') * 6), ('hay_roll', -4.4 * m, -1.6, 0.5), ('hay_roll', -5.6 * m, -0.2, 1.1), ('straw_spill', -3.6 * m, -0.4, 2.0), ('barrel', 2.8 * m, -2.4, 0), ('fork', -2.6 * m, 0.4, 1.0)],
                mud=[(0, 1.0, 3.6, 2.8, 0.4 * m, 'mud')], ruts=[[(4.0 * m, 9.5), (2.8 * m, 6.4), (1.0 * m, 3.4), (0.2 * m, 1.4)]],
                trees=[('lilac', 4.8 * m, -4.2, 2.6), ('birch', -6.4 * m, -4.8, 7.5), ('birch', -7.4 * m, -3.4, 5.5)], weeds=[(1.2 * m, -2.6, 1.6, 5), (3.8 * m, -2.8, 1.2, 3)])


# ---- the secondary groups

def scene_fire(h):
    return dict(r=5.0, items=[('campfire', 0, 0, 6 * h('y')), ('bench_log', -0.4, -2.2, 0.1), ('log_pile', 2.8, -1.6, 0.6), ('crate', 1.9, 1.3, 1.0)], mud=[(0, 0, 2.3, 2.0, 0, 'dirt')], ruts=[], trees=[('birch', -2.8, -3.0, 9 + 3 * h('b')), ('lilac', 3.6, -3.0, 2.2)], weeds=[(3.2, -2.6, 0.9, 3)])


def scene_stones(h):
    return dict(r=4.5, items=[('stone_pile', 0, 0, 6 * h('y')), ('stone_pile', 1.9, -0.9, 6 * h('z'), 0.7)], mud=[], ruts=[], trees=[('lilac', -1.8, -1.6, 2.5), ('rowan', 0.6, -2.4, 4.2), ('lilac', 2.9, -2.0, 2.0)], weeds=[(0, -0.6, 1.9, 6)])


def scene_bales(h):
    s = 1.37
    items = [('hay_roll', -s, 0, 0), ('hay_roll', 0, 0, 0), ('hay_roll', s, 0, 0), ('hay_roll', -s / 2, 0.02, 0, 1.0, 1.17), ('hay_roll', s / 2, -0.03, 0, 1.0, 1.17)]
    return dict(r=5.0, items=items[:3 + int(3 * h('n'))] + [('hay_roll', 3.6, 1.6, 1.2), ('straw_spill', -0.8, 1.7, 1.0), ('fork', 2.3, 0.9, 2.0)], mud=[(0.2, 1.4, 2.9, 1.4, 0, 'straw')], ruts=[], trees=[], weeds=[(-2.6, -0.8, 0.8, 2)])


def scene_rings(h):
    return dict(r=5.5, items=[('concrete_ring', 0, 0, 6 * h('y')), ('concrete_ring', -2.4, -2.2, 6 * h('z')), ('rubble_heap', 3.2, -1.8, 6 * h('r')), ('barrel', -1.8, 1.0, 0)], mud=[(0.4, 0.9, 2.2, 1.4, 0, 'mud')], ruts=[], trees=[('birch', 3.8, -3.6, 4.5), ('birch', 2.4, -3.9, 3.6)], weeds=[(-1.0, -1.2, 1.4, 5), (3.4, -0.2, 1.0, 3)])


def scene_harrow(h):
    return dict(r=4.5, items=[('harrow', 0, 0, 6 * h('y')), ('tyres', 2.4, 1.0, 1.0), ('planks', -2.6, -0.6, 1.4)], mud=[], ruts=[], trees=[('rowan', -1.6, -2.6, 3.6), ('lilac', 1.4, -2.6, 2.2)], weeds=[(0, 0.2, 1.7, 7), (2.2, 0.0, 0.8, 2)])


def scene_lonetree(h):
    kind, height = (('birch', 15.0), ('linden', 14.0), ('maple', 11.5))[int(3 * h('kind'))]
    return dict(r=5.0, items=[('bench_log', 1.3, 1.5, 0.3), ('stump', -2.4, 0.8, h('s') * 3), ('stone_pile', -1.4, -1.5, 1.0, 0.7)], mud=[(1.2, 2.0, 1.7, 1.0, 0.3, 'dirt')], ruts=[], trees=[(kind, 0, 0, height * (0.85 + 0.2 * h('h'))), ('lilac', 2.7, -1.9, 2.2)], weeds=[(-0.8, -0.8, 1.2, 4)])


def scene_feeder(h):
    return dict(r=5.0, items=[('feeder', 0, 0, 0.3), ('stump', 2.2, 1.2, 0), ('straw_spill', -1.4, 1.0, 1.0, 0.8)], mud=[(0, 0.2, 2.5, 1.9, 0, 'mud')], ruts=[], trees=[('spruce', -2.8, -2.8, 7.5), ('spruce', 2.2, -3.4, 9.5), ('birch', 3.8, -2.0, 6.5)], weeds=[(-2.6, -1.0, 1.0, 3)])


def scene_barrels(h):
    return dict(r=4.0, items=[('barrel', 0, 0, 0), ('barrel', 0.62, -0.35, 1.0), ('tyres', -1.6, 0.5, 6 * h('t')), ('crate', 1.5, 0.9, 2.0), ('gearbox', -0.4, 1.4, 1.0)], mud=[(0, 0.6, 1.9, 1.3, 0, 'mud')], ruts=[], trees=[('lilac', -1.2, -2.0, 2.3), ('birch', 1.6, -2.4, 5.0)], weeds=[(0, -1.0, 1.4, 5)])


def scene_wood(h):
    return dict(r=4.5, items=[('log_pile', 0, 0, 0.2), ('log_pile', 2.2, -0.5, 0.35), ('stump', -2.0, 1.0, 0), ('planks', 1.0, 1.9, 0.3)], mud=[(0.2, 1.3, 2.3, 1.1, 0, 'dirt')], ruts=[], trees=[('birch', -2.4, -2.4, 11.0), ('birch', -0.6, -3.0, 9.0), ('rowan', 3.2, -2.4, 4.0)], weeds=[(1.0, -1.4, 1.4, 4)])


SCENES = {k[6:]: v for k, v in list(globals().items()) if k.startswith('scene_')}
# the kinds of fields: the scenes that can be the main one, those that can stand further away
STAGE = {'stubble': (('haystacks', 'trailer', 'wreck'), ('bales', 'stones', 'lonetree', 'harrow', 'feeder', 'rings')), 'ploughed': (('seeder', 'wreck'), ('stones', 'harrow', 'lonetree', 'rings', 'barrels', 'wood')),
         'meadow': (('pasture', 'pitch'), ('lonetree', 'fire', 'bales', 'wood', 'stones', 'barrels')), 'hay': (('haystacks', 'trailer'), ('bales', 'lonetree', 'harrow', 'wood', 'fire', 'stones')),
         'winter_crop': (('hunting',), ('feeder', 'stones', 'lonetree', 'wood', 'harrow', 'rings')), 'fallow': (('wreck', 'hunting', 'trailer'), ('rings', 'barrels', 'fire', 'harrow', 'lonetree', 'stones')),
         'potato': (('potato',), ('fire', 'barrels', 'stones', 'harrow', 'lonetree', 'wood')), 'orchard': (('ruin',), ('barrels', 'fire', 'wood', 'rings', 'lonetree', 'stones')),
         'wasteland': (('ruin', 'silage', 'wreck'), ('rings', 'barrels', 'fire', 'wood', 'stones', 'lonetree'))}
# a thing that the survey put on the field -> the scene that grows round it
SCENE_OF = {'tractor_wreck': 'wreck', 'trailer_wreck': 'trailer', 'foundation': 'ruin', 'well': 'ruin', 'trough': 'pasture', 'pasture_fence': 'pasture', 'haystack': 'haystacks', 'goal': 'pitch', 'silage_pit': 'silage',
            'hunting_tower': 'hunting', 'seeder': 'seeder', 'scarecrow': 'potato', 'harrow': 'harrow', 'campfire': 'fire', 'concrete_ring': 'rings'}
# words of the story -> the main scene
WORDS = (('футбол', 'pitch'), ('ворот', 'pitch'), ('остов', 'wreck'), ('ржав', 'wreck'), ('брошен', 'wreck'), ('прицеп', 'trailer'), ('хутор', 'ruin'), ('фундамент', 'ruin'), ('усадьб', 'ruin'), ('коров', 'pasture'), ('пастбищ', 'pasture'), ('пасли', 'pasture'), ('стог', 'haystacks'), ('скирд', 'haystacks'),
         ('силос', 'silage'), ('охот', 'hunting'), ('вышк', 'hunting'), ('кабан', 'hunting'), ('сеялк', 'seeder'), ('пугал', 'potato'), ('картоф', 'potato'))


def field_textures(size=512):
    """{material: (colour H x W x 3 sRGB, height H x W 0..1, metres per repeat, roughness)}, the first row at the
    bottom. The rows of the crop run along u. All pictures repeat."""
    n = size
    Y, X = np.mgrid[0:n, 0:n] / n

    def val(cx, cy, seed):
        rng = np.random.default_rng(seed)
        g = rng.random((cy, cx))
        fx, fy = X * cx, Y * cy
        i, k = fx.astype(int), fy.astype(int)
        tx, ty = fx - i, fy - k
        tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
        a, b = g[k % cy, i % cx], g[k % cy, (i + 1) % cx]
        c, d = g[(k + 1) % cy, i % cx], g[(k + 1) % cy, (i + 1) % cx]
        return (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty

    def fbm(cx, cy, seed, o=4):
        return sum(val(cx * 2 ** q, cy * 2 ** q, seed + q) * 0.5 ** q for q in range(o)) / sum(0.5 ** q for q in range(o))

    def mix(a, b, t):
        t = np.clip(t, 0, 1)[..., None]
        return np.array(a) * (1 - t) + np.array(b) * t
    soil = fbm(8, 8, 1, 5)
    clods = np.maximum(0, val(48, 48, 7) - 0.35) * 1.5
    base = mix((0.20, 0.155, 0.115), (0.38, 0.31, 0.24), 0.65 * soil + 0.5 * (clods - 0.3))
    out = {}

    def strokes(col, h, count, seed, colours, length, width, rows, spread, lean):
        """Straws and leaves: short strokes on the picture, dense along the rows."""
        rng = np.random.default_rng(seed)
        for _ in range(count):
            r = rng.integers(rows)
            cy = (r + 0.5 + rng.normal(0, spread)) / rows * n
            cx = rng.random() * n
            a = rng.normal(0, lean) if rng.random() < 0.6 else rng.random() * math.pi
            ln, wd = length * rng.uniform(0.5, 1.2), max(1.0, width * rng.uniform(0.6, 1.3))
            m = int(ln / 2 + 2)
            ys, xs = np.mgrid[-m:m + 1, -m:m + 1]
            u, v = xs * math.cos(a) + ys * math.sin(a), ys * math.cos(a) - xs * math.sin(a)
            al = np.clip(1.2 - np.abs(v) / (wd / 2), 0, 1) * np.clip((ln / 2 - np.abs(u)) / 2, 0, 1)
            iy, ix = (ys + int(cy)) % n, (xs + int(cx)) % n
            c = np.array(colours[rng.integers(len(colours))]) * rng.uniform(0.75, 1.1)
            col[iy, ix] = col[iy, ix] * (1 - al[..., None]) + c * al[..., None]
            h[iy, ix] = np.maximum(h[iy, ix], (0.45 + 0.5 * rng.random()) * al)
    # stubble: rows of cut straw 0.15 m apart, chaff and weeds between them
    col, h = base * 1.05, 0.25 * soil
    strokes(col, h, 4200, 3, ((0.72, 0.62, 0.40), (0.62, 0.52, 0.32), (0.80, 0.71, 0.49), (0.50, 0.42, 0.27)), 20, 2.6, 10, 0.16, 0.9)
    strokes(col, h, 2600, 4, ((0.70, 0.60, 0.39), (0.58, 0.48, 0.30)), 30, 2.2, 10, 0.5, 0.35)
    strokes(col, h, 350, 5, ((0.30, 0.37, 0.16), (0.36, 0.40, 0.20)), 13, 4.0, 10, 0.5, 1.5)
    out['k16_dt_rd_stubble'] = (col, h, 1.5, 0.95)
    # ploughed: two furrows in the picture (0.7 m each), the crest at v = 0 and 0.5
    ridge = 0.5 + 0.5 * np.cos(4 * np.pi * Y + 1.1 * (val(6, 4, 11) - 0.5))
    h = 0.55 * ridge + 0.30 * clods + 0.15 * soil
    col = mix((0.125, 0.092, 0.068), (0.345, 0.27, 0.20), 0.45 * ridge + 0.35 * clods + 0.3 * soil)
    strokes(col, h, 260, 12, ((0.45, 0.38, 0.25), (0.36, 0.30, 0.2)), 17, 2.2, 4, 0.5, 1.2)
    out['k16_dt_rd_ploughed'] = (col, h, 1.4, 0.97)
    # winter crop: rows of young blades 0.15 m apart on fine soil
    col, h = base * 0.95, 0.2 * soil
    strokes(col, h, 9000, 21, ((0.20, 0.33, 0.10), (0.27, 0.41, 0.14), (0.33, 0.47, 0.18), (0.16, 0.27, 0.09)), 24, 3.0, 10, 0.17, 0.7)
    out['k16_dt_rd_winter'] = (col, h, 1.5, 0.95)
    # hay: a mat of fine stalks
    col, h = mix((0.36, 0.29, 0.17), (0.55, 0.46, 0.28), soil), 0.3 * soil
    strokes(col, h, 9000, 31, ((0.70, 0.60, 0.38), (0.60, 0.51, 0.31), (0.78, 0.69, 0.46), (0.47, 0.39, 0.23), (0.50, 0.49, 0.29)), 46, 2.2, 8, 0.6, 0.45)
    out[HAY] = (col, h, 1.0, 1.0)
    # rust: brown steel with darker streaks and rests of paint grain
    a, b = fbm(6, 6, 41, 5), val(24, 5, 47)
    col = mix((0.24, 0.12, 0.07), (0.52, 0.30, 0.17), 1.5 * a - 0.35)
    col = col * (1 - 0.35 * np.clip((b - 0.5) * 2, 0, 1))[..., None]
    out[RUST] = (col, 0.6 * a + 0.4 * val(96, 96, 49), 1.0, 0.85)
    return {k: (np.clip(c, 0, 1).astype(np.float32), np.clip(h, 0, 1).astype(np.float32), t, r) for k, (c, h, t, r) in out.items()}
