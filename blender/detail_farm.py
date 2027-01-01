"""The yard of the collective farm at Dārza iela, Randene, in the state of September 2011. By hand, a place to fight.
Place, turn, outline and heights of the 5 buildings come from the laser scan and the orthophoto; all that is in them is invented.

    barn1       the cow barn (house 6731): stalls at a feed passage, a hay loft over bays 4 to 10             measured, inside invented
    barn2       the calf barn that became a store (house 6851): bays 7 to 11 without roof, a deck over 9 to 11 measured, inside invented
    hangar      the arched hangar of corrugated steel (house 6950): grain heap, auger, scale, gallery          measured, inside invented
    clamp       the silage clamp (house 6824): L panels of concrete, the heap under torn film                  measured, inside invented
    pump        the pump house with the tank on its roof (house 7008), its round plot                          measured, inside invented
    the yard    manure heap, troughs, diesel store, implements, pipes, cattle ramp, notice board, bales       invented

The story, told by things: the herd is gone. All stalls of the cow barn are empty and swept but one, with fresh straw, a full
bucket, a name board and a bell. Beside it hang 5 halters; the 6th hook is empty.

Frame of a building: a along its long side, b across it (b+ = the direction (-uz, ux)), heights over its floor. In both barns
b+ is the south-east: for the cow barn the side of the court, for the calf barn the side of the lane.
No two faces in one plane: see detail_brick.py. `build` is called for each tile; a part belongs to the tile of its centre.
A part has the form f(kit, fr=None): the test bench gives a frame, the part takes its own.
"""
import math

import numpy as np

import detail_brick as db
from detail_brick import CONCRETE, RUST, SHEET, SILICATE, ST, Frame, bar, drum, grey, h01, hexa, obox, quad, rail, stairs, tone

WOOD, HAY, METAL, LAMP = (ST + n for n in ('wood', 'hay', 'metal', 'lamp'))
SLATE, BOARDS = 'k16_dt_ex_roof_slate', 'k16_dt_ex_boards_v'
# Materials: 9 in `solid` (CONCRETE, SILICATE, SHEET, SLATE, BOARDS, WOOD, HAY, RUST, METAL), 4 in `deco` (RUST, METAL, WOOD, LAMP).
# Rubber, film, sacks, glass and paint are METAL with a colour.
HAND = frozenset({6731, 6851, 6950, 6824, 7008, 6612})
RECT = (-1310.0, 840.0, -1120.0, 1080.0)
AT = dict(barn1=(-1239.4, 905.0, 0.764, -0.645), barn2=(-1222.6, 925.3, 0.764, -0.645), hangar=(-1218.6, 986.3, 0.763, 0.647),
          clamp=(-1198.9, 963.7, 0.763, 0.647), pump=(-1191.5, 881.0, 0.764, -0.645), diesel=(-1262.0, 965.0, -0.404, 0.915))
L, W, T = 66.0, 12.2, 0.38                    # both barns: length, width, brick wall
HL = 2.95                                     # the floor of the hay loft
BALES = ((-1190.0, 945.8, 0.3), (-1193.6, 941.8, 1.9), (-1192.6, 955.0, 1.2), (-1171.8, 949.0, 0.1), (-1171.2, 956.6, 2.4), (-1171.6, 941.6, 1.5))     # x, z, turn
PIPES, BOARD = (-1171.0, 905.0), (-1189.3, 957.8)


class Kit(db.Kit):
    RECT = RECT

    def __init__(self, ij, ground, Shape):
        super().__init__(ij, ground, Shape)
        (x0, z0, x1, z1), R = ground.rect, self.RECT
        self._h = ground.sampler(max(R[0], x0 - 60), max(R[1], z0 - 60), min(R[2], x1 + 60), min(R[3], z1 + 60))
        self.plain, self.lights = Shape(), []

    def light(self, fr, a, b, h, kind='sodium'):
        """A light of the night (`extras.lit`): the page takes the nearest 8 of these and of the street lamps."""
        self.lights.append([*(round(v, 2) for v in fr.P(a, b, h)), kind])


def _own(kit):
    """A kit of another module (the test bench) gets `floor`, `ramp` and `light` of this one."""
    if not isinstance(kit, Kit):
        kit.__class__ = type('Bench', (type(kit), Kit), {})
        kit.__dict__.setdefault('lights', [])
    return kit


# ----------------------------------------------------------------------------- tools

def turned(fr, a, b, da, db_, y=None):
    """A frame at the point (a, b) of `fr`; its a axis is the direction (da, db_) of `fr`."""
    return Frame(*fr.xz(a, b), *fr.dir(da, db_)[[0, 2]], fr.y if y is None else y)


def ground(kit, fr, a, b):
    """The ground at a point of the frame, over its floor."""
    y = kit.h(*fr.xz(a, b))
    return (fr.y if y is None else y) - fr.y


def face(sh, pts, mid, mat, tint, low=None):
    """A face that looks away from `mid`. low = (y, k): its corners at the height y or lower are darker by k (damp, dirt)."""
    db._out(sh, pts, mid, mat, tint)
    if low:
        g = sh.by[mat]
        for i in range(len(g['V']) - len(pts), len(g['V'])):
            if g['V'][i][1] <= low[0]:
                g['col'][i] = tuple(c * low[1] for c in tint)


def flat(sh, fr, a0, a1, b0, b1, h, mat, tint, up=1):
    """A level rectangle that looks up (or down: up = -1)."""
    face(sh, [fr.P(a0, b0, h), fr.P(a1, b0, h), fr.P(a1, b1, h), fr.P(a0, b1, h)], fr.P((a0 + a1) / 2, (b0 + b1) / 2, h - up), mat, tint)


def _minus(A, B):
    """The parts of the spans A that are in no span of B."""
    out = []
    for lo, hi in A:
        for l, h in sorted(B):
            if h > lo and l < hi:
                if l > lo + 1e-6:
                    out.append((lo, l))
                lo = max(lo, h)
        if hi > lo + 1e-6:
            out.append((lo, hi))
    return out


def wall(sh, fr, a0, a1, b0, b1, y0, y1, holes=(), mat=SILICATE, tint=None, cut=3.0, skip='', foot=0.9, dirt=0.55, lime=None):
    """A wall along a between the faces b0 and b1 with holes (a0, a1, y0, y1): only the faces that one sees. Each piece of
    `cut` m has its own tint(a); the lowest `foot` m get darker to the ground. skip: 'Y' the top, '3' the end at a0, '1' at a1.
    lime = (b, tint(a)): the face at this b is the inside of a room, with its own colour."""
    tint = tint or (lambda a: (1, 1, 1))
    xs = sorted({a0, a1, *(min(max(v, a0), a1) for h in holes for v in h[:2])})
    cols, bm = [], (b0 + b1) / 2
    for p, q in zip(xs, xs[1:]):
        over = [h[2:] for h in holes if h[0] <= p + 1e-6 and q <= h[1] + 1e-6]
        n = 1 if over else max(1, round((q - p) / cut))
        cols += [(p + (q - p) * i / n, p + (q - p) * (i + 1) / n, _minus([(y0, y1)], over)) for i in range(n)]
    for p, q, spans in cols:
        t = tint(round(p, 2))
        for lo, hi in spans:
            mid = fr.P((p + q) / 2, bm, (lo + hi) / 2)
            base = foot and lo <= y0 + 1e-6
            rows = [lo] + ([y0 + foot] if base and hi > y0 + foot + 0.05 else []) + [hi]
            k = 0.86 if hi < y1 - 1e-6 else 1.0                 # under a window the rain left its streaks
            for u, v in zip(rows, rows[1:]):
                for b in (b0, b1):
                    c = lime[1](round(p, 2)) if lime and abs(b - lime[0]) < 1e-6 else t
                    face(sh, [fr.P(p, b, u), fr.P(q, b, u), fr.P(q, b, v), fr.P(p, b, v)], mid, mat, tuple(x * k for x in c), (fr.y + y0 + 0.01, dirt) if base and u == lo else None)
            for y in ([hi] if hi < y1 - 1e-6 or 'Y' not in skip else []) + ([lo] if lo > y0 + 1e-6 else []):
                face(sh, [fr.P(p, b0, y), fr.P(q, b0, y), fr.P(q, b1, y), fr.P(p, b1, y)], mid, mat, t)
    edges = [(a0, [], cols[0][2], '3')] + [(q, A, B, '') for (_, q, A), (_, _, B) in zip(cols, cols[1:])] + [(a1, cols[-1][2], [], '1')]
    for a, A, B, end in edges:                                 # the ends and the sides of the holes: where only one of two pieces is there
        if end and end in skip:
            continue
        for (lo, hi), e in [(s, 1) for s in _minus(A, B)] + [(s, -1) for s in _minus(B, A)]:
            face(sh, [fr.P(a, b0, lo), fr.P(a, b1, lo), fr.P(a, b1, hi), fr.P(a, b0, hi)], fr.P(a - e, bm, lo), mat, tint(round(a - e * 0.01, 2)))


def field(sh, fr, A, B, H, mat, col):
    """A heap as a height field on the grid A x B: H(a, b) = its height (None: nothing there), col(a, b, material) = the colour of a node,
    mat = the material, or mat(i, j) of a cell. Triangles with smooth colours; closed where its foot is in the floor."""
    Z = [[H(a, b) for b in B] for a in A]
    for i in range(len(A) - 1):
        for j in range(len(B) - 1):
            q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            if any(Z[x][y] is None for x, y in q):
                continue
            m = mat(i, j) if callable(mat) else mat
            for t in ((0, 1, 2), (0, 2, 3)) if abs(Z[i][j] - Z[i + 1][j + 1]) < abs(Z[i + 1][j] - Z[i][j + 1]) else ((0, 1, 3), (1, 2, 3)):
                if max(Z[q[k][0]][q[k][1]] for k in t) <= 1e-6:
                    continue
                pts = [fr.P(A[q[k][0]], B[q[k][1]], Z[q[k][0]][q[k][1]]) for k in t]
                if np.cross(np.subtract(pts[1], pts[0]), np.subtract(pts[2], pts[0]))[1] < 0:
                    pts, t = pts[::-1], t[::-1]
                quad(sh, pts, m, (1, 1, 1))
                sh.by[m]['col'][-3:] = [tuple(col(A[q[k][0]], B[q[k][1]], m)) for k in t]
    return Z


def mound(sh, fr, a, b, ra, rb, h, key, mat, tint, n=7, rings=((1.0, 0.0), (0.74, 0.55), (0.36, 1.0)), lean=(0.0, 0.0), sink=0.12):
    """A heap of loose stuff: rings of n corners, each corner a little in or out; closed at its top, its foot in the ground."""
    j = [0.84 + 0.32 * h01(key, k) for k in range(n)]
    t0 = 6.28 * h01(key, 't')
    R = [[fr.P(a + lean[0] * f + ra * r * j[k] * math.cos(t0 + 2 * math.pi * k / n), b + lean[1] * f + rb * r * j[k] * math.sin(t0 + 2 * math.pi * k / n), h * f - (0.0 if f else sink))
          for k in range(n)] for r, f in rings]
    mid = fr.P(a + lean[0] * 0.4, b + lean[1] * 0.4, h * 0.3)
    for i in range(len(R) - 1):
        for k in range(n):
            face(sh, [R[i][k], R[i][(k + 1) % n], R[i + 1][(k + 1) % n], R[i + 1][k]], mid, mat, tuple(c * (0.82 + 0.3 * h01(key, i, k)) for c in tint))
    face(sh, R[-1], mid, mat, tint)


RUBBER = (0.05, 0.05, 0.055)


def tyres(sh, fr, a, b, y, n=1, key=0, r=0.5, w=0.23):
    """n old tyres, one on the other: the treads, the upper side of the top one, the wall of the hole."""
    c = np.array(fr.P(a, b, y))
    for i in range(n):
        o = [0.06 * (h01(key, i, q) - 0.5) for q in (0, 1)] if i else (0.0, 0.0)
        drum(sh, fr, a + o[0], b + o[1], r, r, y + w * i - (0.05 if i == 0 else 0.0), y + w * (i + 1), METAL, tuple(v * (0.8 + 0.5 * h01(key, i)) for v in RUBBER), 8)
    a, b = a + o[0], b + o[1]
    out, inn, low = (db.ring(fr, a, b, q, y + h, 8) for q, h in ((r, w * n), (r * 0.58, w * n), (r * 0.58, 0.0)))
    for k in range(8):
        m = (k + 1) % 8
        face(sh, [out[k], out[m], inn[m], inn[k]], c, METAL, RUBBER)
        mid = (np.array(inn[k]) + inn[m]) / 2
        face(sh, [low[k], low[m], inn[m], inn[k]], 2 * mid - np.array(fr.P(a, b, mid[1] - fr.y)), METAL, (0.03, 0.03, 0.03))


def pipe(sh, p, q, r0, r1, mat, tint, n=10):
    """A hollow cylinder from p to q that lies on one of its n sides: one can go through it."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    d = (q - p) / np.linalg.norm(q - p)
    u = np.cross(d, (0.0, 1.0, 0.0))
    u /= np.linalg.norm(u)
    v = np.cross(u, d)
    ring = lambda c, r: [c + r * (math.cos(t) * u + math.sin(t) * v) for t in (math.pi * (2 * k + 1) / n - math.pi / 2 for k in range(n))]
    O, I, mid = (ring(p, r0), ring(q, r0)), (ring(p, r1), ring(q, r1)), (p + q) / 2
    for k in range(n):
        m = (k + 1) % n
        t = tuple(c * (0.8 + 0.35 * h01('pipe', *np.round(p, 1), k)) for c in tint)
        face(sh, [O[0][k], O[0][m], O[1][m], O[1][k]], mid, mat, t)
        c = (I[0][k] + I[0][m] + I[1][k] + I[1][m]) / 4
        face(sh, [I[0][k], I[0][m], I[1][m], I[1][k]], 2 * c - mid, mat, tuple(x * 0.55 for x in t))
        for e in (0, 1):
            face(sh, [O[e][k], O[e][m], I[e][m], I[e][k]], mid, mat, t)


def trough(sh, fr, a0, a1, b0, b1, y0, y1, t, mat, tint, depth=None, fill=None):
    """An open box with walls of t m: a feed trough, a crate. fill = (material, tint) of what is in it, to 5 cm under the rim."""
    d = y1 - (depth or (y1 - y0 - t))
    mid = fr.P((a0 + a1) / 2, (b0 + b1) / 2, (y0 + y1) / 2)
    O, I = [(a0, b0), (a1, b0), (a1, b1), (a0, b1)], [(a0 + t, b0 + t), (a1 - t, b0 + t), (a1 - t, b1 - t), (a0 + t, b1 - t)]
    for k in range(4):
        m = (k + 1) % 4
        k2 = tuple(c * (0.85 + 0.25 * h01('tr', a0, b0, k)) for c in tint)
        face(sh, [fr.P(*O[k], y0), fr.P(*O[m], y0), fr.P(*O[m], y1), fr.P(*O[k], y1)], mid, mat, k2, (fr.y + y0 + 0.01, 0.7))
        face(sh, [fr.P(*O[k], y1), fr.P(*O[m], y1), fr.P(*I[m], y1), fr.P(*I[k], y1)], fr.P(0, 0, -9), mat, tint)
        c = np.array(fr.P((I[k][0] + I[m][0]) / 2, (I[k][1] + I[m][1]) / 2, (d + y1) / 2))
        face(sh, [fr.P(*I[k], d), fr.P(*I[m], d), fr.P(*I[m], y1), fr.P(*I[k], y1)], 2 * c - np.array(mid), mat, tuple(x * 0.6 for x in tint))
    if fill:
        face(sh, [fr.P(*p, y1 - 0.05) for p in I], mid, *fill)
    else:
        face(sh, [fr.P(*p, d) for p in I], fr.P(0, 0, -9), mat, tuple(x * 0.5 for x in tint))


def lamp(kit, fr, a, b, h, at, kind='sodium'):
    """A lamp with an enamel shade on its cord or arm from the point `at`, and its light of the night."""
    de = kit.deco
    de.rod(fr.P(*at), fr.P(a, b, h + 0.1), 0.014, RUST, (0.4, 0.35, 0.3), 3, cap=False)
    drum(de, fr, a, b, 0.2, 0.06, h, h + 0.13, METAL, tone(METAL, '#34443a'), 6, 'yY')
    drum(de, fr, a, b, 0.04, 0.055, h - 0.09, h, LAMP, (1.0, 0.86, 0.6), 5, 'y')
    kit.light(fr, a, b, h - 0.1, kind)


def flight(kit, fr, a1, b0, b1, y0, y1, run=0.27):
    """Wooden stairs along +a up to the edge (a1, y1) of a deck: treads on 2 strings, a rail at each side. A ramp under the
    treads carries the player. Returns the a of its foot."""
    de = kit.deco
    n = max(1, round((y1 - y0) / db.STEP))
    st, a0 = (y1 - y0) / n, a1 - n * run
    for q in range(n - 1):                                     # the deck is the last tread
        obox(de, fr, a0 + q * run, a0 + (q + 1) * run + 0.025, b0 + 0.03, b1 - 0.03, y0 + (q + 1) * st - 0.045, y0 + (q + 1) * st, WOOD, tone(WOOD, '#7b6a55', 0.75 + 0.4 * h01('fl', a1, q)), '02')
    for b in (b0 + 0.025, b1 - 0.025):
        bar(de, fr.P(a0 - 0.15, b, y0 - 0.29), fr.P(a1 - 0.05, b, y1 - 0.2), fr.dir(0, 1), 0.05, 0.24, WOOD, tone(WOOD, '#54463a'))
        rail(kit, fr, [(a0, b, y0), (a1, b, y1)])
    c = [fr.P(a0, b0, y0 - 0.02), fr.P(a1, b0, y1 - 0.02), fr.P(a1, b1, y1 - 0.02), fr.P(a0, b1, y0 - 0.02)]
    hexa(kit.col, c + [np.add(p, (0, 0.02, 0)) for p in c], CONCRETE, (1, 1, 1))
    return a0


def bales(sh, fr, a0, a1, b0, b1, y, n, key, layer=0.4):
    """Bales of hay in n layers: only the faces that one sees, each of the size of a bale and of its own tone; each layer is a
    little out of line."""
    for i in range(n):
        j = [0.05 * (h01(key, i, q) - 0.5) for q in range(4)]
        p0, p1, q0, q1, u, v = a0 + j[0], a1 + j[1], b0 + j[2], b1 + j[3], y + layer * i, y + layer * (i + 1)
        mid = fr.P((p0 + p1) / 2, (q0 + q1) / 2, (u + v) / 2)
        hay = lambda *k: tuple(c * (0.66 + 0.34 * h01(key, i, *k)) for c in (1.0, 0.96, 0.88))
        na, nb = max(1, round((p1 - p0) / 0.9)), max(1, round((q1 - q0) / 0.45))
        for k in range(na):
            c0, c1 = p0 + (p1 - p0) * k / na, p0 + (p1 - p0) * (k + 1) / na
            for b in (q0, q1):
                face(sh, [fr.P(c0, b, u), fr.P(c1, b, u), fr.P(c1, b, v), fr.P(c0, b, v)], mid, HAY, hay('a', k, b))
        for k in range(nb):
            c0, c1 = q0 + (q1 - q0) * k / nb, q0 + (q1 - q0) * (k + 1) / nb
            for a in (p0, p1):
                face(sh, [fr.P(a, c0, u), fr.P(a, c1, u), fr.P(a, c1, v), fr.P(a, c0, v)], mid, HAY, hay('b', k, a))
            if i == n - 1:
                flat(sh, fr, p0, p1, c0, c1, v, HAY, hay('t', k))
        if i < n - 1:                                          # the rim of the layer that the next one leaves free
            flat(sh, fr, p0, p1, q0, q1, v - 0.006, HAY, (0.5, 0.46, 0.4))


def sacks(sh, fr, a, b, turn, n, key, y=0.0, pal=True, tint='#b9b4a2'):
    """A pallet with n layers of sacks: each layer of 0.22 m sags over the one under it."""
    f = turned(fr, a, b, math.cos(turn), math.sin(turn))
    if pal:
        obox(sh, f, -0.6, 0.6, -0.42, 0.42, y, y + 0.14, WOOD, tone(WOOD, '#6b5a47', 0.8 + 0.3 * h01(key)), 'y')
        y += 0.14
    for i in range(n):
        o = [0.05 * (h01(key, i, q) - 0.5) for q in (0, 1)]
        c = [(o[0] + i_ * 0.57, o[1] + j_ * 0.4) for i_, j_ in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        hexa(sh, [f.P(p, q, y + 0.22 * i) for p, q in c] + [f.P(p * 0.93, q * 0.9, y + 0.22 * (i + 1)) for p, q in c], METAL, tone(METAL, tint, 0.7 + 0.45 * h01(key, i, 't')), 'y' + ('Y' if i < n - 1 else ''))


def tubes(sh, pts, r, tint, mat=RUST, n=4):
    """A bent tube through the points."""
    for p, q in zip(pts, pts[1:]):
        sh.rod(p, q, r, mat, tint, n, cap=False)


def rodx(sh, p, q, r, mat, tint, n=10, turn=0.5):
    """A round body from p to q (a tank, a bale, a wheel): `turn` = 0.5 puts a side on the ground. Closed at both ends."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    d = (q - p) / np.linalg.norm(q - p)
    u = np.cross(d, (0.0, 1.0, 0.0) if abs(d[1]) < 0.9 else (1.0, 0.0, 0.0))
    u /= np.linalg.norm(u)
    v = np.cross(u, d)
    ring = lambda c: [c + r * (math.cos(t) * u + math.sin(t) * v) for t in (2 * math.pi * (k + turn) / n - math.pi / 2 for k in range(n))]
    A, B, mid = ring(p), ring(q), (p + q) / 2
    for k in range(n):
        face(sh, [A[k], A[(k + 1) % n], B[(k + 1) % n], B[k]], mid, mat, tuple(c * (0.85 + 0.3 * h01('rodx', *np.round(p, 1), k)) for c in tint))
    face(sh, A, mid, mat, tint)
    face(sh, B, mid, mat, tint)


# ----------------------------------------------------------------------------- the body of a barn

def window(kit, fr, a, b0, b1, y, w, h, kind, key):
    """What is in a window of the band (b0 = the outer face of the wall): the cross of its rusty frame and what is left of the
    glass, boards before it, or the bricks that closed it."""
    de, o = kit.deco, (1 if b0 > b1 else -1)
    if kind == 'brick':
        obox(kit.solid, fr, a - w / 2, a + w / 2, *sorted((b0 - o * 0.05, b1 + o * 0.04)), y, y + h, SILICATE, tone(SILICATE, '#a39788', 0.75 + 0.35 * h01(key)), '13yY')
        return
    m, rust = b0 - o * 0.09, tuple(v * (0.8 + 0.3 * h01(key, 'fr')) for v in (0.75, 0.6, 0.5))
    obox(de, fr, a - 0.02, a + 0.02, m - 0.022, m + 0.022, y, y + h, RUST, rust, 'yY')
    obox(de, fr, a - w / 2, a + w / 2, m - 0.016, m + 0.016, y + h * 0.5 - 0.02, y + h * 0.5 + 0.02, RUST, rust, '13')
    for p, q, sk in ((a - w / 2, a - w / 2 + 0.035, '3yY'), (a + w / 2 - 0.035, a + w / 2, '1yY')):        # the frame in the opening
        obox(de, fr, p, q, m - 0.024, m + 0.024, y, y + h, RUST, rust, sk)
    for u, v, sk in ((y, y + 0.035, 'y13'), (y + h - 0.035, y + h, 'Y13')):
        obox(de, fr, a - w / 2, a + w / 2, m - 0.031, m + 0.031, u, v, RUST, rust, sk)
    if kind == 'glass':
        for i, (p, q) in enumerate(((a - w / 2, a - 0.02), (a + 0.02, a + w / 2))):
            for j, (u, v) in enumerate(((y, y + h * 0.5 - 0.02), (y + h * 0.5 + 0.02, y + h))):
                if h01(key, 'pane', i, j) < 0.55:
                    obox(de, fr, p, q, m - 0.004, m + 0.004, u, v, METAL, tone(METAL, '#56666b', 0.6 + 0.5 * h01(key, 'gl', i, j)), '13yY')
    elif kind == 'boards':
        for i in range(3):
            u = y + 0.04 + h * 0.33 * i + 0.05 * h01(key, 'bd', i)
            obox(de, fr, a - w / 2 - 0.08 - 0.1 * h01(key, 'bl', i), a + w / 2 + 0.08 + 0.1 * h01(key, 'br', i), *sorted((b0 + o * 0.006, b0 + o * 0.03)), u, u + 0.19, WOOD, tone(WOOD, '#7d7161', 0.7 + 0.4 * h01(key, 'bt', i)))


def truss(sh, fr, a, E, hu, half, tint):
    """A wooden truss across the barn in the plane a: tie beam, 2 rafters, king post, 2 struts."""
    s = fr.dir(1, 0)
    bar(sh, fr.P(a, -half, E - 0.09), fr.P(a, half, E - 0.09), s, 0.14, 0.18, WOOD, tint, '13')
    for e in (-1, 1):                                          # the 2 rafters cross at the ridge: they are not equally thick
        bar(sh, fr.P(a, e * half, hu(half) - 0.14), fr.P(a, 0.0, hu(0) - 0.14), s, 0.1 + 0.006 * e, 0.16, WOOD, tint, '13')
        bar(sh, fr.P(a, e * 0.5, E - 0.02), fr.P(a, e * 3.3, hu(3.3) - 0.2), s, 0.08, 0.09, WOOD, tint, '13')
    bar(sh, fr.P(a, 0.0, E - 0.02), fr.P(a, 0.0, hu(0) - 0.18), s, 0.12, 0.12, WOOD, tint, '13')


def shell(kit, fr, tag, E, R, doors, more, bare=None, gone=(), tri=(BOARDS, SILICATE), slide=(1, 1), rate=(0.2, 0.42, 0.7)):
    """The body of a barn of 66 x 12.2 m: slab with plinth, brick walls with the band of windows, gables with sliding gates,
    a roof of slate on wooden trusses. doors = (side, a, width); more = the other holes of a wall {-1, 1: the long sides, 'w',
    'e': the gables, in b of the barn}; bare = from this a on there is no roof; gone = the cells (a0, a1, row, side) that fell
    out of the roof; tri = the material over the eave of each gable (None: broken off); slide = where each gate leaf stands;
    rate = the shares of the windows with bricks, with boards, with glass. Returns hu(b), the height of the roof from below."""
    so, de = kit.solid, kit.deco
    i0, i1, sl = L / 2 - T, W / 2 - T, (R - E) / (W / 2)
    hu = lambda b: R - abs(b) * sl
    end = i0 if bare is None else bare
    brick = lambda *k: tone(SILICATE, ('#bfb198', '#b2a389', '#c6b99f', '#a5977f')[int(4 * h01(tag, 'hue', *k))], 0.68 + 0.36 * h01(tag, *k))
    white = lambda *k: tone(SILICATE, '#cdcabd', 0.72 + 0.3 * h01(tag, 'lime', *k))       # the inside: what is left of the whitewash
    obox(so, fr, -L / 2 - 0.1, L / 2 + 0.1, -W / 2 - 0.1, W / 2 + 0.1, -1.9, 0.0, CONCRETE, grey(0.55, 0.2), 'Y')
    for q in ((-L / 2 - 0.1, L / 2 + 0.1, -W / 2 - 0.1, -i1), (-L / 2 - 0.1, L / 2 + 0.1, i1, W / 2 + 0.1), (-L / 2 - 0.1, -i0, -i1, i1), (i0, L / 2 + 0.1, -i1, i1)):
        flat(so, fr, *q, 0.0, CONCRETE, grey(0.6))
    for s in (-1, 1):                                          # the long walls
        fixed = [(a - w / 2, a + w / 2, 0.0, 2.1) for sd, a, w in doors if sd == s] + list(more.get(s, ()))
        holes = list(fixed)
        for i in range(22):
            a = -31.5 + 3.0 * i
            if any(h[0] - (0.2 if h[2] <= 0 else 0.05) < a + 0.6 and a - 0.6 < h[1] + (0.2 if h[2] <= 0 else 0.05) for h in fixed):
                continue
            r = h01(tag, 'win', s, i)
            holes.append((a - 0.6, a + 0.6, 1.5, 2.4))
            window(kit, fr, a, s * W / 2, s * i1, 1.5, 1.2, 0.9, 'brick' if r < rate[0] else 'boards' if r < rate[1] else 'glass' if r < rate[2] else 'open', (tag, s, i))
        for a0, a1, sk in [(-i0, end, '13Y')] + ([(end, i0, '13')] if bare is not None else []):
            wall(so, fr, a0, a1, s * i1, s * W / 2, 0.0, E, [h for h in holes if a0 - 1e-6 <= h[0] and h[1] <= a1 + 1e-6], SILICATE, lambda a, s=s: brick(s, a), 3.0, sk, lime=(s * i1, lambda a, s=s: white(s, a)))
        obox(de, fr, -i0, end, *sorted((s * (i1 + 0.03), s * (i1 + 0.25))), E, E + 0.11, WOOD, tone(WOOD, '#54463a'), 'y13')      # the wall plate
    for n, e in enumerate((-1, 1)):                            # the gables: G.a = e x b of the barn, G.b = -T / 2 is the outer face
        G = turned(fr, e * (L / 2 - T / 2), 0.0, 0.0, e)
        holes = [(-1.5, 1.5, 0.0, 3.0)] + [(min(e * h[0], e * h[1]), max(e * h[0], e * h[1]), h[2], h[3]) for h in more.get('we'[n], ())]
        wall(so, G, -W / 2, W / 2, -T / 2, T / 2, 0.0, E, holes, SILICATE, lambda a, e=e: brick('g', e, a), 3.05, 'Y' if tri[n] else '', lime=(T / 2, lambda a, e=e: white('g', e, a)))
        if tri[n]:                                             # its top is in the roof
            for b in (-T / 2, T / 2):
                for q, (p0, p1) in enumerate(((-W / 2, 0.0), (0.0, W / 2))):
                    face(so, [G.P(p0, b, E), G.P(p1, b, E), G.P(0.0, b, hu(0) + 0.03)], G.P(0, 0, E + 0.5), tri[n], tone(tri[n], '#8b8477' if tri[n] == BOARDS else '#b5b0a3', 0.75 + 0.3 * h01(tag, 'tri', e, q)))
        d = slide[n]                                           # the leaf of planks on its rail, pushed open
        obox(so, G, *sorted((d * 1.62, d * 4.74)), -T / 2 - 0.13, -T / 2 - 0.06, 0.05, 3.12, BOARDS, tone(BOARDS, '#7d7466', 0.8 + 0.25 * h01(tag, 'leaf', e)))
        for y in (0.5, 2.6):
            obox(de, G, *sorted((d * 1.66, d * 4.7)), -T / 2 - 0.17, -T / 2 - 0.125, y, y + 0.14, WOOD, tone(WOOD, '#5f5244'), '2')
        obox(de, G, *sorted((-d * 1.75, d * 4.95)), -T / 2 - 0.18, -T / 2 - 0.02, 3.14, 3.22, RUST, (0.62, 0.48, 0.4))
    A = sorted({-L / 2 - 0.45, *(-27.0 + 6 * i for i in range(10)), L / 2 + 0.45, *(v for g in gone for v in g[:2])})
    if bare is not None:
        A = [a for a in A if a < bare - 1e-6] + [bare]
    K = (0.0, 2.2, 4.4, W / 2 + 0.55)
    there = lambda i, k, s: 0 <= i < len(A) - 1 and 0 <= k < 3 and not any(g[0] - 1e-6 <= A[i] and A[i + 1] <= g[1] + 1e-6 and g[2] == k and g[3] == s for g in gone)
    for s in (-1, 1):                                          # the roof: cells of slate on battens, 9 cm; a cell that is gone leaves edges
        for i in range(len(A) - 1):
            for k in range(3):
                if not there(i, k, s):
                    continue
                lo = [fr.P(a, b, hu(b)) for a, b in ((A[i], s * K[k]), (A[i + 1], s * K[k]), (A[i + 1], s * K[k + 1]), (A[i], s * K[k + 1]))]
                c = lo + [np.add(p, (0, 0.09, 0)) for p in lo]
                m = 0.68 + 0.42 * h01(tag, 'roof', s, i, k)
                hexa(so, c, SLATE, tone(SLATE, ('#8f918a', '#858a7e', '#777e6d')[k], m), 'y0123')
                hexa(so, c, SLATE, tone(SLATE, '#5b5b55', m), 'Y0123')
                side = ('0' if there(i, k - 1, s) or (k == 0 and there(i, 0, -s)) else '') + ('1' if there(i + 1, k, s) else '') + ('2' if there(i, k + 1, s) else '') + ('3' if there(i - 1, k, s) else '')
                if len(side) < 4:
                    hexa(so, c, SLATE, tone(SLATE, '#6e6f69', m), 'yY' + side)
    obox(de, fr, A[0] + 0.04, A[-1] - 0.04, -0.17, 0.17, hu(0) + 0.06, hu(0) + 0.125, RUST, (0.72, 0.62, 0.56), 'y')
    dark = lambda *k: tone(WOOD, '#5a4c3d', 0.7 + 0.45 * h01(tag, 'tr', *k))
    for i in range(10):
        if -27.0 + 6 * i < end + 0.1:
            truss(de, fr, -27.0 + 6 * i, E, hu, i1, dark(i))
    for s in (-1, 1):
        for b in (2.2, 4.4):
            bar(de, fr.P(-i0, s * b, hu(b) - 0.05), fr.P(end, s * b, hu(b) - 0.05), fr.dir(0, 1), 0.09, 0.09, WOOD, dark('p', s, b), '3' + ('1' if bare is None else ''))
    return hu


# ----------------------------------------------------------------------------- the cow barn

def barn1(kit, fr=None):
    """House 6731. Inside, from the north-west wall to the court: walk, dung channel, stand, manger, feed passage of 2.6 m,
    manger, stand, dung channel, walk. Ways in: 2 gates, 2 doors to the court, 1 door to the field; up to the loft: the wooden
    stairs in bay 3, the steel stairs to the hay door in the east gable, the drop at the west edge of the loft."""
    kit, fr = _own(kit), Frame(*AT['barn1'])
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    g = kit.floor(fr, -L / 2, L / 2, -W / 2, W / 2, 12, 0.5)
    fr.y = kit.floor(fr, -L / 2, L / 2, -W / 2, W / 2, 12, 0.9) + 0.05
    E, R = g + 5.6 - fr.y, g + 7.1 - fr.y                       # eave and ridge of the scan, over the floor
    i0, i1, LA0, LA1 = L / 2 - T, W / 2 - T, -15.1, 27.1
    doors = ((1, -21.4, 1.3), (1, 15.0, 1.3), (-1, 15.0, 1.3))
    slot = lambda a: (a - 0.45, a + 0.45, HL + 0.85, HL + 1.45)  # hatches of the loft: lines of fire to the court and to the field
    more = {1: [slot(-6.0), slot(12.0), slot(24.0)], -1: [slot(-9.0), slot(6.0)], 'e': [(2.9, 4.5, HL, HL + 2.0)]}
    hu = shell(kit, fr, 'b1', E, R, doors, more, gone=((-3.0, 0.0, 1, 1), (-24.0, -21.5, 1, -1)), slide=(1, -1))
    for e in (-1, 1):
        kit.ramp(fr, e * (L / 2 + 0.1), 0.0, e, 0, 3.6)
        kit.free(fr, *sorted((e * L / 2, e * (L / 2 + 9.0))), -2.2, 2.2)
    for s, a, w in doors:
        kit.ramp(fr, a, s * (W / 2 + 0.1), 0, s, w + 0.5)
        kit.free(fr, a - 1.2, a + 1.2, *sorted((s * W / 2, s * (W / 2 + 4.0))))
        f = turned(fr, a + 0.65, s * (W / 2 + 0.02), 0.25, s)      # the leaf stands open at the wall
        obox(so, f, 0.0, 1.28, -0.025, 0.025, 0.03, 2.08, BOARDS, tone(BOARDS, '#74695b', 0.8 + 0.3 * h01('b1door', a, s)))
    kit.free(fr, -L / 2, L / 2, -W / 2 - 0.6, W / 2 + 0.6, 3.0)
    wood = lambda *k: tone(WOOD, '#7b6a55', 0.7 + 0.45 * h01('b1w', *k))
    dark = lambda *k: tone(WOOD, '#54463a', 0.75 + 0.4 * h01('b1d', *k))
    rust = lambda *k: tuple(v * (0.75 + 0.3 * h01('b1r', *k)) for v in (0.85, 0.68, 0.56))
    # the floor: walk, channel with its grating, stand, passage
    A, B = [-i0] + [-27.0 + 6 * i for i in range(10)] + [i0], (-i1, -4.35, -3.85, -1.3, 1.3, 3.85, 4.35, i1)
    for i, (a0, a1) in enumerate(zip(A, A[1:])):
        for k, (b0, b1) in enumerate(zip(B, B[1:])):
            kind = (0, 1, 2, 3, 2, 1, 0)[k]
            flat(so, fr, a0, a1, b0, b1, 0.0, *((RUST, tuple(v * (0.45 + 0.25 * h01('b1ch', i, k)) for v in (0.9, 0.85, 0.8))) if kind == 1 else
                                                (CONCRETE, grey((0.58, 0, 0.47, 0.72)[kind] + 0.12 * h01('b1fl', i, k), 0.35 if kind == 2 else 0.05))))
    # columns, loft beams, joists, the deck of planks
    for i in range(1, 11):
        a = -L / 2 + 6.0 * i
        loft = -15.01 < a < 27.01
        for s in (-1, 1):
            obox(so, fr, a - 0.15, a + 0.15, s * 1.45 - 0.15, s * 1.45 + 0.15, 0.0, 2.44 if loft else E - 0.18, CONCRETE, grey(0.82 + 0.25 * h01('b1c', i, s), 0.4 * h01('b1cw', i, s)), 'Y')
            if loft:
                obox(so, fr, a - 0.08, a + 0.08, s * 1.45 - 0.08, s * 1.45 + 0.08, HL, E - 0.18, WOOD, dark('post', i, s), 'yY')
        if loft:
            bar(de, fr.P(a, -i1, 2.59), fr.P(a, i1, 2.59), fr.dir(1, 0), 0.2, 0.3, WOOD, dark('beam', i), '13')
    for k, b in enumerate((-5.0, -3.3, -1.75, 0.0, 1.75, 3.3, 5.0)):
        bar(de, fr.P(LA0 + 0.02, b, 2.8175), fr.P(LA1 - 0.02, b, 2.8175), fr.dir(0, 1), 0.1, 0.165, WOOD, dark('joist', k))
    for i in range(7):
        a0, a1 = (LA0 if i == 0 else -15.0 + 6.0 * i), (LA1 if i == 6 else -9.0 + 6.0 * i)
        for k, (b0, b1) in enumerate(((-i1, -1.9), (-1.9, 1.9), (1.9, i1))):
            flat(so, fr, a0, a1, b0, b1, HL, WOOD, wood('deck', i, k))
            flat(so, fr, a0, a1, b0, b1, HL - 0.06, WOOD, dark('under', i, k), -1)
    for a, e in ((LA0, -1), (LA1, 1)):
        face(so, [fr.P(a, -i1, HL - 0.06), fr.P(a, i1, HL - 0.06), fr.P(a, i1, HL), fr.P(a, -i1, HL)], fr.P(a - e, 0, HL), WOOD, dark('edge', e))
    obox(so, fr, LA1, i0, 2.8, 4.6, HL - 0.06, HL, WOOD, wood('gang'), '13')                 # the gangway to the hay door in the gable
    for b in (3.0, 4.4):
        bar(de, fr.P(LA1 - 0.4, b, HL - 0.125), fr.P(i0, b, HL - 0.125), fr.dir(0, 1), 0.1, 0.14, WOOD, dark('gb', b), '1')
    for pts in ([(LA1 - 0.03, -i1 + 0.03, HL), (LA1 - 0.03, 2.83, HL), (i0 - 0.03, 2.83, HL)], [(i0 - 0.03, 4.57, HL), (LA1 - 0.03, 4.57, HL), (LA1 - 0.03, i1 - 0.03, HL)],
                [(LA0 + 0.03, -i1 + 0.03, HL), (LA0 + 0.03, -3.8, HL)], [(LA0 + 0.03, -2.0, HL), (LA0 + 0.03, 2.4, HL)], [(LA0 + 0.03, 4.6, HL), (LA0 + 0.03, i1 - 0.03, HL)]):
        rail(kit, fr, pts)
    flight(kit, fr, LA0, -3.7, -2.1, 0.0, HL)
    G = turned(fr, L / 2 - T / 2, 0.0, 0.0, 1)
    obox(so, G, 4.53, 6.08, -T / 2 - 0.075, -T / 2 - 0.02, HL + 0.03, HL + 1.97, BOARDS, tone(BOARDS, '#7d7466', 0.85))     # the leaf of the hay door, open at the wall
    n = max(1, round((HL - ground(kit, fr, L / 2 + 6.0, 4.0)) / db.STEP))                          # the steel stairs to the hay door
    S = turned(fr, L / 2 + n * 0.27 + 1.12, 4.0, -1, 0)
    y0 = min(max(ground(kit, S, 0.0, 0.0), HL - (n + 0.45) * db.STEP), HL - (n - 0.45) * db.STEP)
    stairs(kit, S, 0.0, 0.0, y0, HL, flight=40)
    rail(kit, S, [(n * 0.27, 0.52, HL), (n * 0.27, 1.67, HL), (n * 0.27 + 1.1, 1.67, HL)])
    kit.free(S, -3.0, n * 0.27 + 1.1, -1.0, 2.2)
    # mangers, stands with their tube partitions, neck rail, milk pipe and vacuum line
    ways = ((-22.6, -20.2), (13.8, 16.2))                       # the cross ways at the doors
    runs = [(-30.6, ways[0][0]), (ways[0][1], ways[1][0]), (ways[1][1], 30.6)]
    story = (-9.6, -8.4)
    for s in (-1, 1):
        for r0, r1 in runs:
            cuts = [r0] + [a for a in A[1:-1] if r0 + 1.0 < a < r1 - 1.0] + [r1]
            for i, (a0, a1) in enumerate(zip(cuts, cuts[1:])):
                sk = ('3' if i else '') + ('1' if i < len(cuts) - 2 else '')
                k = grey(0.7 + 0.25 * h01('b1m', s, a0), 0.2)
                obox(so, fr, a0, a1, *sorted((s * 1.32, s * 1.44)), 0.0, 0.5, CONCRETE, k, sk)
                obox(so, fr, a0, a1, *sorted((s * 1.44, s * 1.84)), 0.0, 0.16, CONCRETE, tuple(v * 0.75 for v in k), sk + '02')
                obox(so, fr, a0, a1, *sorted((s * 1.84, s * 1.96)), 0.0, 0.3, CONCRETE, k, sk)
            de.rod(fr.P(r0 + 0.5, s * 1.99, 1.15), fr.P(r1 - 0.5, s * 1.99, 1.15), 0.026, RUST, rust('neck', s, r0), 4, cap=False)
        for k in range(51):
            a = -30.0 + 1.2 * k
            if any(w0 - 0.35 < a < w1 + 0.35 for w0, w1 in ways) or (s < 0 and -20.3 < a < -14.5):
                continue
            mine = s > 0 and story[0] - 0.01 < a < story[1] + 0.01
            if not mine and h01('b1st', s, k) > 0.62:
                continue
            bend = 0.0 if mine else 0.5 * max(0.0, h01('b1bend', s, k) - 0.8)      # some were bent by a cow or a tractor
            tubes(de, [fr.P(a, s * 1.99, 0.0), fr.P(a, s * 1.99, 1.16), fr.P(a + bend, s * 3.2, 1.16 - bend), fr.P(a + bend * 1.3, s * 3.72, 0.0)], 0.026, rust('st', s, k))
            bar(kit.col, fr.P(a, s * 1.99, 0.58), fr.P(a, s * 3.3, 0.58), fr.dir(1, 0), 0.05, 1.16, CONCRETE)
            if k % 3 == 0 or mine:
                obox(de, fr, a - 0.08, a + 0.08, *sorted((s * 2.03, s * 2.2)), 0.58, 0.66, METAL, tone(METAL, '#3a403e'))      # a water bowl
        de.rod(fr.P(-30.0, s * 2.6, 2.05), fr.P(30.0, s * 2.6, 2.05), 0.03, METAL, tone(METAL, '#9ea3a1'), 5, cap=False)          # the milk pipe
        de.rod(fr.P(-30.0, s * 2.42, 2.22), fr.P(30.0, s * 2.42, 2.22), 0.024, RUST, rust('vac', s), 4, cap=False)                # the vacuum line
        for a in np.arange(-27.0, 27.1, 6.0):
            top = 2.74 if LA0 < a < LA1 else E - 0.18
            for b, h in ((2.6, 2.05), (2.42, 2.22)):
                de.rod(fr.P(a + 0.25, s * b, h), fr.P(a + 0.25, s * b, top), 0.008, RUST, rust('hang'), 3, cap=False)
    for a, s in ((-22.75, 1), (-20.05, 1), (-22.75, -1), (13.65, 1), (16.35, 1), (13.65, -1), (16.35, -1)):      # low walls at the cross ways: cover of 1.1 m
        obox(so, fr, a - 0.12, a + 0.12, *sorted((s * 1.28, s * 3.84)), 0.0, 1.1, SILICATE, tone(SILICATE, '#b3ad9f', 0.7 + 0.3 * h01('b1lw', a, s)))
    # the one stall that is still kept: straw, bucket, name board, bell; behind it a stool and a milk can; on the wall 5 halters on 6 hooks
    sa = (story[0] + story[1]) / 2
    mound(so, fr, sa, 2.9, 0.62, 0.95, 0.07, 'straw', HAY, (1.0, 1.0, 0.95), 7, ((1.0, 0.0), (0.8, 1.0)), sink=0.0)
    for k in range(9):
        t, c = 6.28 * h01('sw', k), (sa - 0.5 + h01('swa', k), 2.2 + 1.5 * h01('swb', k))
        bar(de, fr.P(c[0], c[1], 0.09), fr.P(c[0] + 0.3 * math.cos(t), c[1] + 0.3 * math.sin(t), 0.12), (0, 1, 0), 0.012, 0.012, WOOD, (1.0, 0.95, 0.7))
    drum(de, fr, sa + 0.35, 2.2, 0.13, 0.16, 0.0, 0.3, METAL, tone(METAL, '#6e777a'), 8)                       # the bucket, full
    de.quad(db.ring(fr, sa + 0.35, 2.2, 0.15, 0.27, 8)[::-1], METAL, tone(METAL, '#3d4d52'))
    obox(de, fr, sa - 0.3, sa + 0.3, 1.965, 1.985, 1.25, 1.45, WOOD, tone(WOOD, '#8a7556'))                    # the name board on the neck rail
    obox(de, fr, sa - 0.22, sa + 0.22, 1.955, 1.965, 1.31, 1.39, METAL, tone(METAL, '#d8d4c4'))               # the chalk of the name
    for a in (sa - 0.25, sa + 0.25):
        de.rod(fr.P(a, 1.99, 1.16), fr.P(a, 1.975, 1.3), 0.006, RUST, (0.4, 0.3, 0.25), 3, cap=False)
    de.rod(fr.P(story[1], 2.05, 1.16), fr.P(story[1], 2.05, 1.0), 0.004, RUST, (0.3, 0.25, 0.2), 3, cap=False)  # the bell on its strap
    drum(de, fr, story[1], 2.05, 0.055, 0.03, 0.86, 1.0, METAL, tone(METAL, '#8a6a2c'), 6, 'yY')
    f = turned(fr, sa - 0.1, 4.95, 0.9, 0.44)
    obox(de, f, -0.17, 0.17, -0.14, 0.14, 0.38, 0.42, WOOD, tone(WOOD, '#8a7556'))                             # the stool
    for a, b in ((-0.12, -0.09), (0.12, -0.09), (0.0, 0.1)):
        de.rod(f.P(a * 1.3, b * 1.3, 0.0), f.P(a, b, 0.39), 0.018, WOOD, tone(WOOD, '#6b5a47'), 4, cap=False)
    drum(de, fr, sa + 0.75, 5.1, 0.17, 0.17, 0.0, 0.42, METAL, tone(METAL, '#9fa4a2'), 8)                      # the milk can
    drum(de, fr, sa + 0.75, 5.1, 0.17, 0.09, 0.42, 0.52, METAL, tone(METAL, '#8d9290'), 8)
    drum(de, fr, sa + 0.75, 5.1, 0.11, 0.11, 0.52, 0.6, METAL, tone(METAL, '#a9aeac'), 8, 'Y')
    obox(de, fr, -9.8, -8.2, i1 - 0.035, i1 - 0.006, 1.62, 1.74, WOOD, tone(WOOD, '#6b5a47'), '2')             # the board of the halters, on the pier beside the stall
    for k in range(6):
        a = -9.68 + 0.27 * k
        de.rod(fr.P(a, i1 - 0.035, 1.68), fr.P(a, i1 - 0.09, 1.7), 0.007, RUST, (0.5, 0.4, 0.33), 3)
        if k != 4:                                              # the 5th hook is empty
            c = tone(METAL, ('#6a4a30', '#3c3a36', '#7a5a3a', '#54483a', '#4a3a2c', '#6a5038')[k])
            tubes(de, [fr.P(a - 0.05, i1 - 0.075, 1.68), fr.P(a - 0.1 - 0.03 * h01('hl', k), i1 - 0.06, 1.12 + 0.1 * h01('hy', k)), fr.P(a + 0.09, i1 - 0.06, 1.05 + 0.12 * h01('hz', k)), fr.P(a + 0.05, i1 - 0.075, 1.68)], 0.011, c, METAL, 3)
    # cover in the passage and in the walks: a feed trolley, cans, bales, a barrow
    f = turned(fr, -27.4, 0.62, 1, 0.08)
    obox(so, f, -0.75, 0.75, -0.4, 0.4, 0.28, 1.0, METAL, tone(METAL, '#5a6b5c', 0.8))
    obox(de, f, -0.7, 0.7, -0.35, 0.35, 0.98, 1.006, WOOD, (0.8, 0.75, 0.6), 'y')
    for a in (-0.5, 0.5):
        de.rod(f.P(a, -0.44, 0.14), f.P(a, 0.44, 0.14), 0.14, RUST, (0.3, 0.3, 0.3), 7)
    tubes(de, [f.P(-0.75, -0.3, 0.9), f.P(-1.05, -0.3, 1.05), f.P(-1.05, 0.3, 1.05), f.P(-0.75, 0.3, 0.9)], 0.02, rust('trolley'))
    for a, b, n in ((-12.6, -0.55, 3), (3.4, 0.6, 2), (9.2, -0.5, 3), (21.5, 0.55, 3), (28.6, -4.9, 3), (-29.0, 4.9, 2), (4.8, 4.95, 3), (-4.2, -5.0, 2)):
        f = turned(fr, a, b, 1, 0.3 * (h01('b1bt', a) - 0.5))
        bales(so, f, -0.5, 0.5, -0.46, 0.46, 0.0, n, ('b1b', a))
    for k, (a, b) in enumerate(((16.9, 4.9), (17.35, 5.2), (17.5, 4.7), (-19.6, 5.1))):
        drum(so, fr, a, b, 0.17, 0.17, 0.0, 0.45, METAL, tone(METAL, '#9fa4a2', 0.6 + 0.4 * h01('can', k)), 7)
        drum(so, fr, a, b, 0.17, 0.1, 0.45, 0.6, METAL, tone(METAL, '#8d9290', 0.6 + 0.4 * h01('can', k)), 7, 'Y')
    # hay in the loft: a stack under the hole of the roof with a slope of loose hay up to it, stacks as cover, heaps at the eaves
    top = max(0.8, hu(4.4) - 1.36 - HL)                         # from its top one looks out of the hole over the court
    nl = max(2, round(top / 0.4))
    bales(so, fr, -3.9, 0.0, 2.0, 5.5, HL, nl, 'stackA', top / nl)
    run = top / 0.47
    c = [(0.02, 2.3), (run, 2.55), (run, 4.45), (0.02, 4.8)]
    hexa(so, [fr.P(*p, HL) for p in c] + [fr.P(*p, HL + (top if p[0] < 1 else 0.02)) for p in c], HAY, (0.9, 0.86, 0.72), 'y3')
    for a0, a1, b0, b1, n in ((6.0, 8.8, -0.45, 0.45, 3), (8.8, 9.7, -0.45, 0.45, 2), (14.2, 15.1, -4.6, -1.9, 3), (15.1, 16.0, -3.7, -1.9, 1), (20.6, 24.2, 0.3, 1.2, 3), (24.2, 25.1, 0.3, 1.2, 1),
                               (-13.4, -12.5, -0.9, 1.8, 3), (-9.5, -7.7, -5.4, -4.5, 2), (21.5, 22.4, -5.3, -3.5, 2), (11.0, 11.9, 3.2, 5.0, 2)):
        bales(so, fr, a0, a1, b0, b1, HL, n, ('loft', a0, b0))
    for k, (a, b, t) in enumerate(((-11.0, 3.6, 0.4), (2.9, -2.6, 1.2), (17.6, 2.9, 2.0), (19.0, -1.2, 0.2), (-5.6, -2.2, 0.9), (25.4, -2.6, 1.7))):      # single bales
        f = turned(fr, a, b, math.cos(t), math.sin(t))
        obox(so, f, -0.45, 0.45, -0.23, 0.23, HL, HL + 0.38, HAY, tuple(v * (0.75 + 0.3 * h01('sb', k)) for v in (1.0, 0.96, 0.88)), 'y')
    for k, (a, s, r, h) in enumerate(((-12.0, -1, 2.2, 1.0), (-3.5, -1, 2.6, 1.25), (4.5, -1, 1.8, 0.8), (17.0, -1, 2.4, 1.1), (25.0, 1, 1.9, 0.9), (16.5, 1, 2.3, 1.15), (6.0, 1, 2.0, 0.85), (-11.5, 1, 1.7, 0.75))):
        mound(so, turned(fr, a, s * 4.75, 1, 0, fr.y + HL), 0.0, 0.0, r, 1.05, h, ('eave', k), HAY, (0.88, 0.84, 0.7), 7, lean=(0.0, s * 0.45), sink=0.0)
    for k in range(26):                                        # straws out of the stacks and over the edge of the loft
        a, b = LA0 + 0.2 + 41.0 * h01('stw', k), 5.2 * (2 * h01('stwb', k) - 1)
        t = 6.28 * h01('stwt', k)
        bar(de, fr.P(a, b, HL + 0.015), fr.P(a + 0.5 * math.cos(t), b + 0.5 * math.sin(t), HL + 0.05), (0, 1, 0), 0.014, 0.012, WOOD, (1.0, 0.95, 0.7))
    # light: over each gate, 2 in the passage, 1 over the stall
    for e in (-1, 1):
        f = turned(fr, e * L / 2, 0.0, e, 0)
        obox(de, f, 0.0, 0.08, -0.06, 0.06, 3.5, 3.9, RUST, (0.5, 0.42, 0.36), '3')
        lamp(kit, f, 0.6, 0.0, 3.62, (0.06, 0.0, 3.85))
    lamp(kit, fr, -27.0, 0.0, 3.1, (-27.0, 0.0, E - 0.18))
    lamp(kit, fr, 6.0, 0.0, 2.32, (6.0, 0.0, 2.74))
    lamp(kit, fr, sa, 2.85, 2.28, (sa, 2.85, 2.74))


# ----------------------------------------------------------------------------- the calf barn, a store with half a roof

def barn2(kit, fr=None):
    """House 6851. Bays 1 to 6 under the roof are the store. Bays 7 and 8 lost roof and ceiling: the slabs that fell are the ramp
    up to the deck of concrete slabs over bays 9 to 11, the raised position; its other way down is the wooden stairs through the
    hole of a slab in bay 10. Ways in: 2 gates, 2 doors to the court (north-west), the breach in the south-east wall."""
    kit, fr = _own(kit), Frame(*AT['barn2'])
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    g = kit.floor(fr, -L / 2, L / 2, -W / 2, W / 2, 12, 0.5)
    fr.y = kit.floor(fr, -L / 2, L / 2, -W / 2, W / 2, 12, 0.9) + 0.05
    E, R, D = max(3.45, g + 4.3 - fr.y), max(4.85, g + 5.7 - fr.y), 3.3        # D: the top of the deck
    i0, i1 = L / 2 - T, W / 2 - T
    doors = ((-1, -15.0, 1.3), (-1, 12.0, 1.3))
    more = {1: [(5.25, 6.0, 2.3, E), (6.0, 9.0, 0.0, E), (9.0, 9.6, 1.3, E), (9.6, 10.35, 2.7, E)], -1: [(3.25, 3.85, 2.9, E), (7.1, 8.3, 2.5, E)]}
    hu = shell(kit, fr, 'b2', E, R, doors, more, bare=3.0, tri=(SILICATE, None), slide=(-1, 1), rate=(0.45, 0.7, 0.85))
    for e in (-1, 1):
        kit.ramp(fr, e * (L / 2 + 0.1), 0.0, e, 0, 3.6)
        kit.free(fr, *sorted((e * L / 2, e * (L / 2 + 9.0))), -2.2, 2.2)
    for s, a, w in doors:
        kit.ramp(fr, a, s * (W / 2 + 0.1), 0, s, w + 0.5)
        kit.free(fr, a - 1.2, a + 1.2, *sorted((s * W / 2, s * (W / 2 + 4.0))))
    kit.ramp(fr, 7.9, W / 2 + 0.1, 0, 1, 2.0)
    kit.free(fr, 6.5, 9.5, W / 2, W / 2 + 6.0)
    kit.free(fr, -L / 2, L / 2, -W / 2 - 0.6, W / 2 + 0.6, 3.0)
    dark = lambda *k: tone(WOOD, '#54463a', 0.75 + 0.4 * h01('b2d', *k))
    A = [-i0] + [-27.0 + 6 * i for i in range(10)] + [i0]
    for i, (a0, a1) in enumerate(zip(A, A[1:])):               # the floor: under the open sky it is darker
        for k, (b0, b1) in enumerate(((-i1, -1.8), (-1.8, 1.8), (1.8, i1))):
            flat(so, fr, a0, a1, b0, b1, 0.0, CONCRETE, grey((0.5 if 6 <= i <= 7 else 0.66) + 0.12 * h01('b2fl', i, k), 0.25 * h01('b2fw', i, k)))
    for i in range(1, 11):                                     # columns; over bays 9 to 11 they carry the beams of the deck
        a = -L / 2 + 6.0 * i
        for s in (-1, 1):
            if a < 3.5 or a > 14.5:
                obox(so, fr, a - 0.15, a + 0.15, s * 1.6 - 0.15, s * 1.6 + 0.15, 0.0, D - 0.66 if a > 14.5 else E - 0.18, CONCRETE, grey(0.8 + 0.25 * h01('b2c', i, s), 0.4 * h01('b2cw', i, s)), 'Y')
            elif a < 9.5:                                      # the stumps of the 2 that broke
                obox(so, fr, a - 0.15, a + 0.15, s * 1.6 - 0.15, s * 1.6 + 0.15, 0.0, 0.5 + 1.6 * h01('b2stump', s), CONCRETE, grey(0.75, 0.3))
    for a in (15.0, 21.0, 27.0):
        bar(so, fr.P(a, -i1, D - 0.435), fr.P(a, i1, D - 0.435), fr.dir(1, 0), 0.3, 0.45, CONCRETE, grey(0.78, 0.2), '13')
    hole = (6, 1)                                              # the slab that is gone: bay 10, over the stairs
    S = [-i1 + (2 * i1) * k / 8 for k in range(9)]
    for i, (a0, a1) in enumerate(((14.8, 21.0), (21.0, 27.0), (27.0, i0))):
        for k, (b0, b1) in enumerate(zip(S, S[1:])):
            if (k, i) == hole:
                continue
            m = 0.55 + 0.25 * h01('b2slab', i, k)
            flat(so, fr, a0, a1, b0, b1, D, CONCRETE, grey(m, 0.1))
            flat(so, fr, a0, a1, b0, b1, D - 0.22, CONCRETE, grey(m + 0.2), -1)
            for a, e, nb in ((a0, -1, i - 1), (a1, 1, i + 1)):
                if (k, nb) == hole or (nb < 0 and e < 0):
                    face(so, [fr.P(a, b0, D - 0.22), fr.P(a, b1, D - 0.22), fr.P(a, b1, D), fr.P(a, b0, D)], fr.P(a - e, 0, D), CONCRETE, grey(0.6))
            for b, e, nb in ((b0, -1, k - 1), (b1, 1, k + 1)):
                if (nb, i) == hole:
                    face(so, [fr.P(a0, b, D - 0.22), fr.P(a1, b, D - 0.22), fr.P(a1, b, D), fr.P(a0, b, D)], fr.P(0, b - e, D), CONCRETE, grey(0.6))
    hb = (S[hole[0]], S[hole[0] + 1])
    flight(kit, fr, 26.4, hb[0] + 0.1, hb[1] - 0.1, 0.0, D)
    obox(so, fr, 26.4, 27.0, hb[0] + 0.006, hb[1] - 0.006, D - 0.06, D - 0.004, WOOD, tone(WOOD, '#7b6a55'), '1')        # planks from the last step to the deck
    rail(kit, fr, [(21.03, hb[0] - 0.03, D), (26.4, hb[0] - 0.03, D)])
    rail(kit, fr, [(21.03, hb[1] + 0.03, D), (26.4, hb[1] + 0.03, D)])
    rail(kit, fr, [(21.03, hb[0] - 0.03, D), (21.03, hb[1] + 0.03, D)])
    # the ramp: 3 ceiling slabs lean from the floor to the edge of the deck; trusses, slate and bricks lie round them
    for k, (b, lo, w) in enumerate(((-1.75, 9.35, 1.45), (-0.15, 9.0, 1.5), (1.45, 9.6, 1.42))):
        t = math.atan2(D + 0.12, 15.15 - lo)
        bar(so, fr.P(lo - 0.3, b, -0.1 - 0.3 * math.tan(t) + 0.0), fr.P(15.2, b, D + 0.03), fr.dir(0, 1), w, 0.22, CONCRETE, grey(0.62 + 0.2 * h01('b2ramp', k), 0.2))
    for k, (a, b, ra, rb, h) in enumerate(((8.4, -0.4, 1.9, 3.2, 0.5), (11.0, -3.6, 2.2, 1.5, 0.9), (11.6, 3.5, 2.0, 1.4, 1.0), (5.5, 4.5, 1.5, 1.2, 0.55), (5.9, 6.5, 1.1, 1.5, 0.6))):
        mound(so, fr, a, b, ra, rb, h, ('b2rub', k), SILICATE if k > 2 else CONCRETE, tone(SILICATE, '#9d968a') if k > 2 else grey(0.6, 0.2), 7)
    for k, (a, b, t, tilt) in enumerate(((5.2, -2.6, 0.5, 0.0), (10.4, 4.2, 1.9, 0.32), (12.6, -4.4, 1.3, 0.5))):     # pieces of the trusses
        v, c = np.array((math.cos(t), math.sin(t))), np.array((a, b))
        bar(so, fr.P(*(c - v * 2.4), 0.1), fr.P(*(c + v * 2.4), 0.12 + 4.8 * math.sin(tilt)), (0, 1, 0), 0.16, 0.14, WOOD, dark('ft', k))
        bar(de, fr.P(*(c - v * 1.5), 0.13), fr.P(*(c + v * 0.4 + np.array((-v[1], v[0])) * 1.3), 0.5 + 1.9 * math.sin(tilt)), (0, 1, 0), 0.12, 0.1, WOOD, dark('fu', k))
    for k in range(7):                                         # slate in pieces
        a, b, t = 4.0 + 9.0 * h01('sl', k), 5.0 * (2 * h01('slb', k) - 1), 3.1 * h01('slt', k)
        if abs(b) > 2.6 or a < 8.0:
            f = turned(fr, a, b, math.cos(t), math.sin(t))
            hexa(so, [f.P(*p, 0.0) for p in ((-0.55, -0.4), (0.55, -0.4), (0.55, 0.4), (-0.55, 0.4))] + [f.P(p, q, 0.03 + (0.25 if p > 0 else 0.0) * h01('slh', k)) for p, q in ((-0.55, -0.4), (0.55, -0.4), (0.55, 0.4), (-0.55, 0.4))],
                 SLATE, tone(SLATE, '#7d8177', 0.7 + 0.4 * h01('slk', k)), 'y')
    # on the deck: the parapet of sacks and bricks
    for k, (a, b, t, n) in enumerate(((15.55, -4.4, 1.57, 3), (15.55, -3.3, 1.57, 4), (15.6, 3.6, 1.57, 3), (15.55, 4.7, 1.57, 4), (19.0, -5.25, 0.0, 3), (24.5, -5.25, 0.0, 4), (30.0, -5.25, 0.0, 3),
                                     (18.2, 5.25, 0.0, 4), (29.3, 5.25, 0.0, 3), (31.9, 0.2, 1.57, 4), (31.9, -2.4, 1.57, 3), (23.0, 0.4, 0.3, 4), (24.1, 0.75, 0.3, 3))):
        sacks(so, fr, a, b, t, n, ('b2sk', k), D, False, ('#b9b4a2', '#8f99a4', '#a8a08c')[k % 3])
    for k, (a0, a1, b) in enumerate(((16.2, 18.4, -1.3), (16.2, 17.8, 1.1), (26.0, 28.2, -5.3), (20.5, 22.0, 5.3))):
        obox(so, fr, a0, a1, b - 0.13, b + 0.13, D, D + 0.45 + 0.3 * h01('b2br', k), SILICATE, tone(SILICATE, '#a9a294', 0.8 + 0.2 * h01('b2brk', k)), 'y')
    # the store: fertilizer on pallets, the seed cleaner, grain boxes, harrows at the wall, tyres
    for k, (a, b, t, n) in enumerate(((-26.0, -3.6, 0.0, 5), (-24.7, -3.55, 0.05, 4), (-26.0, -4.6, 0.0, 5), (-24.75, -4.6, 0.0, 2), (-19.5, 3.4, 1.57, 5), (-19.5, 4.7, 1.6, 5), (-18.55, 4.1, 1.5, 3),
                                     (-9.0, -0.6, 0.1, 5), (-7.7, -0.55, 0.0, 4), (-4.0, 4.5, 0.0, 5), (-2.7, 4.55, 0.0, 5), (-1.4, 4.5, 0.1, 3), (0.8, -4.4, 1.57, 4), (-13.0, 0.8, 1.5, 5),
                                     (18.5, -3.9, 0.0, 5), (19.8, -3.95, 0.0, 4), (24.5, -0.2, 1.57, 5), (29.5, 3.9, 0.0, 4), (29.5, 4.95, 0.0, 5))):
        sacks(so, fr, a, b, t, n, ('b2pal', k), tint=('#b9b4a2', '#8f99a4', '#a8a08c', '#b9b4a2')[k % 4])
    f = turned(fr, -13.5, -3.9, 1, 0.04)                       # the seed cleaner: sieve box on legs, hopper, fan, chute
    paint = lambda k=1.0: tone(METAL, '#4f6a58', k)
    obox(so, f, -1.3, 1.0, -0.55, 0.55, 0.55, 1.5, METAL, paint(0.9))
    hexa(so, [f.P(a, b, 1.5) for a, b in ((-1.1, -0.45), (-0.2, -0.45), (-0.2, 0.45), (-1.1, 0.45))] + [f.P(a, b, 2.05) for a, b in ((-1.35, -0.62), (0.05, -0.62), (0.05, 0.62), (-1.35, 0.62))], METAL, paint(0.75), 'y')
    rodx(so, f.P(1.0, -0.6, 0.95), f.P(1.0, 0.6, 0.95), 0.5, METAL, paint(1.1), 9)
    bar(so, f.P(1.3, 0.0, 0.75), f.P(2.3, 0.0, 0.25), f.dir(0, 1), 0.5, 0.12, METAL, paint(0.8))
    for a in (-1.2, 0.9):
        for b in (-0.5, 0.5):
            de.rod(f.P(a, b, 0.0), f.P(a, b, 0.56), 0.035, RUST, (0.5, 0.42, 0.36), 4, cap=False)
    de.rod(f.P(-0.4, 0.57, 1.05), f.P(-0.4, 0.66, 1.05), 0.3, RUST, (0.45, 0.4, 0.36), 8)
    obox(kit.col, f, -1.35, 2.3, -0.62, 0.62, 0.0, 1.5, CONCRETE)
    for k, (a, b, t, fill) in enumerate(((-29.5, 3.6, 0.0, 1), (-28.2, 3.7, 0.06, 0), (-29.4, 4.75, 0.0, 1), (-6.5, -4.6, 0.0, 1), (-5.2, -4.55, 0.0, 0), (19.6, 3.5, 1.57, 1))):      # grain boxes
        f = turned(fr, a, b, math.cos(t), math.sin(t))
        trough(so, f, -0.6, 0.6, -0.5, 0.5, 0.0, 0.92, 0.035, WOOD, tone(WOOD, '#7b6a55', 0.75 + 0.4 * h01('b2box', k)), fill=(HAY, (1.0, 0.92, 0.6)) if fill else None)
    for k, a in enumerate((-22.6, -21.0, 26.0)):               # tooth harrows lean at the wall
        f = turned(fr, a, i1 - 0.06 if k < 2 else -i1 + 0.06, 1, 0)
        s = 1 if k < 2 else -1
        P = lambda u, v: f.P(u, -s * (0.55 - 0.5 * v / 1.45), v)
        for u in (-0.55, -0.18, 0.18, 0.55):
            de.rod(P(u, 0.02), P(u, 1.45), 0.014, RUST, (0.6, 0.45, 0.36), 4, cap=False)
        for v in (0.1, 0.55, 1.0, 1.4):
            de.rod(P(-0.6, v), P(0.6, v), 0.014, RUST, (0.55, 0.42, 0.34), 4, cap=False)
            for u in (-0.55, -0.18, 0.18, 0.55):
                q = np.array(P(u, v))
                de.rod(q, q + f.dir(0, -s) * 0.15 - np.array((0, 0.05, 0)), 0.008, RUST, (0.45, 0.35, 0.3), 3, cap=False)
    for a, b, n, k in ((-31.2, -4.9, 4, 1), (-30.9, -3.7, 2, 2), (2.1, 5.0, 3, 3), (16.5, 5.0, 4, 4), (31.4, 4.6, 3, 5)):
        tyres(so, fr, a, b, 0.0, n, ('b2t', k))
    lamp(kit, fr, -15.0, 0.0, 3.0, (-15.0, 0.0, E - 0.18))
    return hu


# ----------------------------------------------------------------------------- the arched hangar

N, HW, FOOT, TOP, HLEN = 14, 9.1, 0.6, 10.3, 15.25              # facets, half width, the vertical foot, the top, half the length


def arch(t=0.0):
    """The section of the hangar, t m inside its skin: (b, h) from the foot at -b over the top to the foot at +b."""
    return [(t - HW, 0.0)] + [((t - HW) * math.cos(math.pi * k / N), FOOT + (TOP - FOOT - t) * math.sin(math.pi * k / N)) for k in range(N + 1)] + [(HW - t, 0.0)]


def under(P, b):
    """The height of the section P at b."""
    for (b0, y0), (b1, y1) in zip(P[1:-1], P[2:-1]):
        if b0 - 1e-9 <= b <= b1 + 1e-9:
            return y0 + (y1 - y0) * (b - b0) / (b1 - b0)
    return 0.0


def hangar(kit, fr=None):
    """House 6950: one arch of corrugated steel from the ground, 30.5 x 18.2 m, 10.3 m high. A gate of 5 x 4.6 m in each end, a
    wicket in each long side. The grain heap along the north-east side is the raised position; the gallery over the south-east
    gate has a slot to the yard."""
    kit, fr = _own(kit), Frame(*AT['hangar'])
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    fr.y = kit.floor(fr, -HLEN, HLEN, -HW, HW, 8, 0.9) + 0.05
    zinc = lambda *k: tone(SHEET, ('#9aa1a3', '#8f989b', '#a4a9a8', '#8e8578')[int(4 * h01('hz', *k) ** 1.6)], 0.72 + 0.3 * h01('hk', *k))
    obox(so, fr, -HLEN - 0.2, HLEN + 0.2, -HW - 0.2, HW + 0.2, -1.4, 0.0, CONCRETE, grey(0.55, 0.15), 'Y')
    PA, PB = [-HLEN - 0.2, -9.15, -3.05, 3.05, 9.15, HLEN + 0.2], (-HW - 0.2, -3.0, 3.0, HW + 0.2)
    for i, (a0, a1) in enumerate(zip(PA, PA[1:])):
        for k, (b0, b1) in enumerate(zip(PB, PB[1:])):
            flat(so, fr, a0, a1, b0, b1, 0.0, CONCRETE, grey(0.6 + 0.16 * h01('hfl', i, k), 0.1))
    for e in (-1, 1):
        kit.ramp(fr, e * (HLEN + 0.2), 0.0, e, 0, 5.4)
        kit.free(fr, *sorted((e * HLEN, e * (HLEN + 9.0))), -3.0, 3.0)
    O, I, J = arch(), arch(0.12), arch(0.24)
    PAN, WICK, DH = [-HLEN, -9.15, -3.05, 3.05, 9.15, HLEN], {-1: (7.9, 8.9), 1: (0.26, 1.26)}, 2.0
    cut = lambda p, q: (lambda lo, hi: (lo[0] + (hi[0] - lo[0]) * (DH - lo[1]) / (hi[1] - lo[1]), DH))(*sorted((p, q), key=lambda v: v[1]))       # the point of a facet at the head of the wicket
    for k in range(N + 2):                                     # the skin: outside and inside, each panel of its own zinc and rust
        s = -1 if k < 2 else 1 if k >= N else 0
        for a0, a1 in zip(*(lambda A: (A, A[1:]))(sorted({*PAN, *(WICK[s] if s else ())}))):
            door = s and WICK[s][0] - 1e-6 <= a0 and a1 <= WICK[s][1] + 1e-6
            if door and k in (0, N + 1):
                continue
            for P, inside in ((O, 0), (I, 1)):
                p, q = P[k], P[k + 1]
                if door:
                    p, q = (cut(p, q), q) if p[1] < q[1] else (p, cut(p, q))
                bm, hm = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
                t = zinc(k, a0)
                face(so, [fr.P(a0, *p), fr.P(a1, *p), fr.P(a1, *q), fr.P(a0, *q)], fr.P((a0 + a1) / 2, bm * 3, hm * 3) if inside else fr.P((a0 + a1) / 2, 0.0, 3.0), SHEET,
                     tuple(c * 0.62 for c in t) if inside else t, (fr.y + 0.01, 0.6) if k in (0, N + 1) else None)
    for e in (-1, 1):                                          # the rims of the skin at both ends
        for k in range(N + 2):
            face(so, [fr.P(e * HLEN, *O[k]), fr.P(e * HLEN, *O[k + 1]), fr.P(e * HLEN, *I[k + 1]), fr.P(e * HLEN, *I[k])], fr.P(0, 0, 3), SHEET, zinc('rim', e, k))
    for s, (w0, w1) in WICK.items():                           # the wickets: jambs, head, a steel frame, the leaf open outside
        k = 1 if s < 0 else N
        co, ci = cut(O[k], O[k + 1]), cut(I[k], I[k + 1])
        fo, fi = (s * HW, FOOT), (s * (HW - 0.12), FOOT)
        for a, e in ((w0, -1), (w1, 1)):
            for quad_ in ([(s * HW, 0.0), fo, fi, (s * (HW - 0.12), 0.0)], [fo, co, ci, fi]):
                face(so, [fr.P(a, *p) for p in quad_], fr.P(a + e, s * HW, 1.0), SHEET, zinc('jamb', s, e))
        face(so, [fr.P(w0, *co), fr.P(w1, *co), fr.P(w1, *ci), fr.P(w0, *ci)], fr.P((w0 + w1) / 2, s * HW, 3.0), SHEET, zinc('head', s))
        for a in (w0 + 0.025, w1 - 0.025):
            de.rod(fr.P(a, s * (HW - 0.06), 0.0), fr.P(a, s * (co[0] * s - 0.06), DH - 0.02), 0.03, RUST, (0.6, 0.48, 0.4), 4, cap=False)
        f = turned(fr, w1 + 0.03, s * (HW + 0.05), 0.35, s)
        obox(so, f, 0.0, 0.98, -0.02, 0.02, 0.04, 1.96, SHEET, tone(SHEET, '#6d7a72', 0.9))
        kit.ramp(fr, (w0 + w1) / 2, s * (HW + 0.2), 0, s, 1.6)
        kit.free(fr, w0 - 1.0, w1 + 1.0, *sorted((s * HW, s * (HW + 4.0))))
    for j in range(1, 20):                                     # the ribs inside: a fold of sheet each 1.5 m
        a = -HLEN + 1.525 * j
        t = tone(METAL, '#6f7476', 0.7 + 0.4 * h01('rib', j))
        for k in range(N + 2):
            for e in (-1, 1):
                p, q = I[k], I[k + 1]
                face(de, [fr.P(a + e * 0.07, *p), fr.P(a + e * 0.07, *q), fr.P(a, *J[k + 1]), fr.P(a, *J[k])], fr.P(a, (p[0] + q[0]) * 2, (p[1] + q[1]) * 2) if k not in (0, N + 1) else fr.P(a, p[0] * 3, 0.3), METAL, t)
    for e in (-1, 1):                                          # the end walls of sheet: strips under the arch, the gate, over the south-east gate the slot
        slot = (-2.0, 2.0, 5.45, 5.95) if e > 0 else None
        a0, a1 = sorted((e * (HLEN - 0.07), e * (HLEN - 0.01)))
        bs = sorted({*(p[0] for p in I[1:-1]), -2.5, 2.5, -2.0, 2.0})
        for b0, b1 in zip(bs, bs[1:]):
            if b1 - b0 < 1e-6:
                continue
            bm = (b0 + b1) / 2
            base = 4.6 if abs(bm) < 2.5 else 0.0
            pieces = [(base, slot[2], slot[2]), (slot[3], under(I, b0), under(I, b1))] if slot and slot[0] < bm < slot[1] else [(base, under(I, b0), under(I, b1))]
            for lo, t0, t1 in pieces:
                for a in (a0, a1):
                    c = [fr.P(a, b0, lo), fr.P(a, b1, lo), fr.P(a, b1, t1), fr.P(a, b0, t0)]
                    face(so, [p for p, keep in zip(c, (1, 1, t1 > lo + 1e-6, t0 > lo + 1e-6)) if keep], fr.P((a0 + a1) / 2, bm, lo + 0.1), SHEET, zinc('end', e, b0, lo), (fr.y + 0.01, 0.6) if lo == 0 else None)
        for b, s in ((-2.5, -1), (2.5, 1)):
            face(so, [fr.P(a0, b, 0.0), fr.P(a1, b, 0.0), fr.P(a1, b, 4.6), fr.P(a0, b, 4.6)], fr.P(0, b + s, 1), SHEET, zinc('gj', e, b))
        face(so, [fr.P(a0, -2.5, 4.6), fr.P(a1, -2.5, 4.6), fr.P(a1, 2.5, 4.6), fr.P(a0, 2.5, 4.6)], fr.P(0, 0, 6), SHEET, zinc('gh', e))
        if slot:
            for y, s in ((slot[2], -1), (slot[3], 1)):
                face(so, [fr.P(a0, slot[0], y), fr.P(a1, slot[0], y), fr.P(a1, slot[1], y), fr.P(a0, slot[1], y)], fr.P(0, 0, y + s), SHEET, zinc('sl', y))
            for b, s in ((slot[0], -1), (slot[1], 1)):
                face(so, [fr.P(a0, b, slot[2]), fr.P(a1, b, slot[2]), fr.P(a1, b, slot[3]), fr.P(a0, b, slot[3])], fr.P(0, b + s, 5), SHEET, zinc('sj', b))
        for s, ang in ((-1, 1.75), (1, 0.8 if e > 0 else 1.9)):  # the leaves: 2.5 x 4.6 m on their frames; one of the south-east gate is half closed
            h = np.array((e * (HLEN + 0.04), s * 2.5))
            v = np.array((e * math.sin(ang), -s * math.cos(ang)))
            bar(so, fr.P(*(h + v * 0.03), 2.33), fr.P(*(h + v * 2.5), 2.33), (0, 1, 0), 4.54, 0.05, SHEET, zinc('leaf', e, s))
            nrm = np.array((-v[1], v[0])) * 0.045
            for y in (0.3, 2.3, 4.3):
                de.rod(fr.P(*(h + v * 0.05 + nrm), y), fr.P(*(h + v * 2.45 + nrm), y), 0.03, RUST, (0.6, 0.48, 0.4), 4, cap=False)
                de.rod(fr.P(*(h + v * 0.05 - nrm), y), fr.P(*(h + v * 2.45 - nrm), y), 0.03, RUST, (0.6, 0.48, 0.4), 4, cap=False)
    # the grain heap: 8 x 20 m at the north-east side, 2.6 m high, slopes of 31 degrees
    rho, toe = 2.6 / 0.6, -0.96

    def grain(a, b):
        da, d_ = min(a + 13.5, 6.5 - a), toe - b
        d = max(0.0, rho - math.hypot(rho - da, rho - d_)) if da < rho and d_ < rho else min(da, d_)
        return (min(2.6, 0.6 * d) * (1 - 0.18 * max(0.0, (d_ - 5.6) / 2.4)) if d > 1e-6 else -0.02)
    field(so, fr, [-13.5, -12.06, -10.61, -9.17, -5.0, -1.5, 2.17, 3.61, 5.06, 6.5], [-HW + 0.14, -7.6, -6.5, toe - rho, -3.84, -2.39, toe], grain, HAY,
          lambda a, b, m: tuple(v * (0.82 + 0.25 * h01('grain', a, b)) for v in (1.0, 0.93, 0.68)))
    f = turned(fr, 9.6, -3.4, -0.96, -0.28)                     # the auger on its 2 wheels leans over the heap
    yel, red = tone(METAL, '#b8912a'), tone(METAL, '#8e3527')
    so.rod(f.P(-0.6, 0.0, 0.35), f.P(8.2, 0.0, 4.5), 0.14, METAL, yel, 8)
    hexa(so, [f.P(a, b, 0.0) for a, b in ((-1.0, -0.35), (-0.3, -0.35), (-0.3, 0.35), (-1.0, 0.35))] + [f.P(a, b, 0.7) for a, b in ((-1.25, -0.55), (-0.1, -0.55), (-0.1, 0.55), (-1.25, 0.55))], METAL, red, 'y')
    obox(so, f, 0.3, 1.0, -0.3, 0.3, 0.55, 1.05, METAL, red)
    for b in (-0.85, 0.85):
        rodx(so, f.P(3.0, b - 0.09, 0.36), f.P(3.0, b + 0.09, 0.36), 0.36, METAL, RUBBER, 8)
        tubes(de, [f.P(3.0, b, 0.36), f.P(4.6, 0.0, 2.75), f.P(1.6, 0.0, 1.45), f.P(3.0, b, 0.36)], 0.03, red, METAL)
    de.rod(f.P(3.0, -0.8, 0.36), f.P(3.0, 0.8, 0.36), 0.03, METAL, red, 4, cap=False)
    tubes(de, [f.P(8.2, 0.0, 4.5), f.P(8.5, 0.0, 4.2)], 0.12, yel, METAL, 6)
    # the scale: a low platform, its pillar and beam; pallets and sacks as a low wall to each gate
    f = turned(fr, -8.5, 5.6, 1, 0)
    obox(so, f, -1.1, 1.1, -0.8, 0.8, 0.0, 0.13, RUST, (0.55, 0.5, 0.47))
    obox(so, f, -0.14, 0.14, 0.86, 1.1, 0.0, 1.25, METAL, tone(METAL, '#3f5547'))
    obox(de, f, -0.55, 0.55, 0.93, 1.03, 1.25, 1.33, METAL, tone(METAL, '#2b2f2e'), 'y')
    de.rod(f.P(-0.5, 0.98, 1.4), f.P(0.5, 0.98, 1.4), 0.012, METAL, tone(METAL, '#b09a4a'), 4)
    drum(de, f, 0.32, 0.98, 0.05, 0.05, 1.33, 1.47, METAL, tone(METAL, '#2b2f2e'), 6, 'Y')
    for k, (a, b, t, n) in enumerate(((9.0, 3.4, 1.57, 4), (9.05, 4.75, 1.57, 5), (9.0, 6.05, 1.57, 3), (7.9, 5.3, 0.1, 2), (-11.2, 3.3, 1.57, 5), (-11.25, 4.6, 1.5, 4), (-11.2, 6.0, 1.57, 2),
                                     (-4.6, 7.0, 0.0, 3), (-3.3, 7.05, 0.0, 4), (3.6, 6.9, 0.0, 4))):
        sacks(so, fr, a, b, t, n, ('hsk', k), tint=('#b9b4a2', '#a8a08c', '#8f99a4')[k % 3])
    for k, (a, b, n) in enumerate(((10.2, 6.6, 7), (-12.6, 6.9, 5), (12.3, 6.3, 3))):                 # empty pallets in stacks
        for i in range(n):
            f = turned(fr, a, b, 1, 0.12 * (h01('hpal', k, i) - 0.5))
            obox(so, f, -0.6, 0.6, -0.42, 0.42, 0.145 * i, 0.145 * i + 0.1, WOOD, tone(WOOD, '#7b6a55', 0.7 + 0.45 * h01('hpt', k, i)), 'y' if i else '')
    # the gallery over the south-east gate: stairs in the north-east corner, a deck of plate along the end wall, the slot at the eye
    GY, ga = 4.2, HLEN - 0.1
    land = stairs(kit, fr, ga - 3.53, -6.8, 0.0, GY, ahead=False)
    obox(so, fr, land[0], land[1], -5.13, 4.2, GY - 0.05, GY, RUST, (0.72, 0.58, 0.48), '0')
    rail(kit, fr, [(land[0], -5.13, GY), (land[0], 4.2, GY), (land[1], 4.2, GY)])
    for b in (-2.9, 2.9, 4.1):
        obox(so, fr, land[0] + 0.02, land[0] + 0.14, b - 0.06, b + 0.06, 0.0, GY - 0.05, RUST, (0.5, 0.4, 0.34), 'Y')
        bar(de, fr.P(land[0] + 0.1, b, GY - 0.12), fr.P(land[1], b, GY - 0.12), fr.dir(0, 1), 0.06, 0.14, RUST, (0.5, 0.4, 0.34), '1')
    f = turned(fr, HLEN, 0.0, 1, 0)                             # light: over the south-east gate, and under the top
    obox(de, f, 0.0, 0.08, -0.06, 0.06, 4.75, 5.15, RUST, (0.5, 0.42, 0.36), '3')
    lamp(kit, f, 0.7, 0.0, 4.86, (0.06, 0.0, 5.1))
    lamp(kit, fr, 0.0, 0.0, 6.4, (0.0, 0.0, TOP - 0.24))


# ----------------------------------------------------------------------------- the silage clamp

def clamp(kit, fr=None):
    """House 6824: a floor of concrete between 2 walls of L panels, open at both ends. The heap is 1.7 m high; its slope at the
    yard end (south-east) and the slump beside its cut face let one run over it. A panel is gone in each wall: ways in."""
    kit, fr = _own(kit), Frame(*AT['clamp'])
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    HA, HB, PITCH = 15.2, 7.65, 3.04
    fr.y = kit.floor(fr, -HA, HA, -HB, HB, 8, 0.75) + 0.04
    obox(so, fr, -HA, HA, -HB, HB, -0.9, 0.0, CONCRETE, grey(0.55, 0.15), 'Y')
    FA, FB = [-HA + 2 * HA * i / 6 for i in range(7)], (-HB, -2.5, 2.5, HB)
    for i, (a0, a1) in enumerate(zip(FA, FA[1:])):
        for k, (b0, b1) in enumerate(zip(FB, FB[1:])):
            flat(so, fr, a0, a1, b0, b1, 0.0, CONCRETE, grey(0.52 + 0.2 * h01('cfl', i, k), 0.35 * h01('cfw', i, k)))
    for e in (-1, 1):
        kit.ramp(fr, e * HA, 0.0, e, 0, 8.0)
        kit.free(fr, *sorted((e * HA, e * (HA + 5.0))), -4.5, 4.5)
    gone = {(-1, 8), (1, 2)}
    for s in (-1, 1):                                          # the panels: each leans and stands a little out of line
        for i in range(10):
            if (s, i) in gone:
                kit.ramp(fr, -HA + PITCH * (i + 0.5), s * HB, 0, s, 2.6)
                kit.free(fr, -HA + PITCH * i, -HA + PITCH * (i + 1), *sorted((s * HB, s * (HB + 4.0))))
                continue
            a0, a1 = -HA + PITCH * i + 0.02, -HA + PITCH * (i + 1) - 0.02
            o, lean, yaw = 0.06 * (h01('cpo', s, i) - 0.5), 0.05 + 0.16 * h01('cpl', s, i), 0.05 * (h01('cpy', s, i) - 0.5)
            b = lambda a, y, t: s * (HB - 0.22 + o + yaw * (a - a0) + lean * y / 2.2 + t)
            c = [(a0, 0.0), (a1, 0.0), (a1, 0.2), (a0, 0.2)]
            hexa(so, [fr.P(a, b(a, -0.3, t), -0.3) for a, t in c] + [fr.P(a, b(a, 2.2, t * 0.8), 2.2) for a, t in c], CONCRETE, grey(0.7 + 0.3 * h01('cpt', s, i), 0.45 * h01('cpw', s, i)), 'y')
            if h01('cpb', s, i) < 0.5:                         # a buttress of the L behind it
                hexa(so, [fr.P(a, s * (HB - 0.03 + q), -0.3) for a, q in ((a0 + 1.3, 0.0), (a0 + 1.5, 0.0), (a0 + 1.5, 0.85), (a0 + 1.3, 0.85))] +
                     [fr.P(a, s * (HB - 0.03 + q), y) for a, q, y in ((a0 + 1.3, 0.0, 1.5), (a0 + 1.5, 0.0, 1.5), (a0 + 1.5, 0.85, 0.05), (a0 + 1.3, 0.85, 0.05))], CONCRETE, grey(0.65), 'y')
    # the heap: the cut face at a = -10, the slope to the yard from 7.1 to 10.6
    HA_, HB_ = [-10.0, -6.6, -3.2, 0.2, 3.6, 7.1, 8.85, 10.6], [-HB + 0.2, -5.0, -2.2, 0.4, 2.9, 5.2, HB - 0.2]
    top = lambda a, b: (1.5 + 0.28 * h01('silo', round(a, 1), round(b, 1)) - 0.25 * (b / HB) ** 2) * min(1.0, (10.6 - a) / 3.5) - (0.03 if a > 10.5 else 0.0)
    film = lambda i, j: METAL if HA_[i] > -6.0 and h01('film', i, j) < 0.78 else HAY
    Z = field(so, fr, HA_, HB_, top, film, lambda a, b, m: tuple(v * (0.8 + 0.4 * h01('filmc', round(a, 1), round(b, 1))) for v in ((0.055, 0.055, 0.06) if m == METAL else (0.5, 0.52, 0.34))))
    sil = (0.42, 0.45, 0.3)
    for j in range(len(HB_) - 1):                              # the cut face
        face(so, [fr.P(-10.0, HB_[j], -0.02), fr.P(-10.0, HB_[j + 1], -0.02), fr.P(-10.0, HB_[j + 1], Z[0][j + 1]), fr.P(-10.0, HB_[j], Z[0][j])], fr.P(0, 0, 1), HAY, tuple(v * (0.8 + 0.3 * h01('cut', j)) for v in sil), (fr.y + 0.01, 0.6))
    for j, s in ((0, -1), (len(HB_) - 1, 1)):                  # its sides at the panels
        for i in range(len(HA_) - 1):
            c = [fr.P(HA_[i], HB_[j], -0.02), fr.P(HA_[i + 1], HB_[j], -0.02), fr.P(HA_[i + 1], HB_[j], Z[i + 1][j]), fr.P(HA_[i], HB_[j], Z[i][j])]
            face(so, c[:3] if Z[i + 1][j] < 0.0 else c, fr.P(0, 0, 1), HAY, sil)
    c = [(-13.3, 2.2), (-10.01, 2.0), (-10.01, 6.3), (-13.3, 6.0)]                               # the slump: silage that slid from the face, a way up
    hexa(so, [fr.P(*p, -0.02) for p in c] + [fr.P(*p, 1.45 if p[0] > -11 else 0.02) for p in c], HAY, tuple(v * 1.1 for v in sil), 'y1')
    c = [(-9.0, HB - 0.21), (-6.2, HB - 0.21), (-6.5, HB + 3.0), (-8.7, HB + 3.0)]               # silage that ran out where the panel is gone: the way in over the heap
    hexa(so, [fr.P(*p, -0.1) for p in c] + [fr.P(*p, 1.3 if p[1] < HB else 0.0) for p in c], HAY, sil, 'y0')
    for k in range(7):                                         # flaps of the torn film over the walls: thin, with 2 sides
        a, s = -5.2 + 2.3 * k, (1 if k % 2 else -1)
        w, d = 1.0 + 1.1 * h01('flw', k), 0.5 + 0.9 * h01('fld', k)
        y = top(a + w / 2, s * (HB - 0.6)) + 0.04
        for c in ([(a, HB - 0.6, y), (a + w, HB - 0.6, y), (a + w * 0.9, HB + 0.14, 2.22), (a + w * 0.1, HB + 0.14, 2.22)],
                  [(a + w * 0.9, HB + 0.14, 2.22), (a + w * 0.1, HB + 0.14, 2.22), (a + w * 0.2, HB + 0.3, 2.2 - d), (a + w * 0.8, HB + 0.3, 2.2 - d)]):
            c = [np.array(fr.P(p, s * q, h)) for p, q, h in c]
            n = np.cross(c[1] - c[0], c[3] - c[0])
            hexa(de, c + [p + n / np.linalg.norm(n) * 0.008 for p in c], METAL, (0.05, 0.05, 0.055), '0123')
    for k, (a, b) in enumerate(((-4.6, -3.1), (-2.0, 2.4), (0.9, -5.0), (1.6, 0.2), (3.9, 4.6), (4.9, -2.2), (6.6, 1.7), (-0.6, 5.6), (7.4, -4.6), (-5.2, 4.0), (2.8, -1.9))):        # tyres hold the film
        tyres(de, fr, a, b, min(top(a + i, b + j) for i in (-0.5, 0.5) for j in (-0.5, 0.5)) - 0.03, 1, ('ct', k))
    for a, b, n, k in ((-12.6, -4.6, 4, 1), (-11.9, -5.6, 3, 2), (-13.6, 0.4, 4, 3), (12.4, 3.2, 4, 4), (13.3, 4.0, 3, 5), (12.8, -5.2, 4, 6), (-11.2, -1.6, 2, 7)):               # stacks of tyres: low cover at both ends
        tyres(so, fr, a, b, 0.0, n, ('cs', k))


# ----------------------------------------------------------------------------- the pump house

def pump(kit, fr=None):
    """House 7008: 4.2 x 4.0 m of silicate brick, 2.7 m high, the water tank on 2 saddles on its roof. Steel stairs go up to
    the roof at the north-west end. The plot round it is a circle of 7 m with what is left of a fence of pipes."""
    kit, fr = _own(kit), Frame(*AT['pump'])
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    fr.y = kit.floor(fr, -2.1, 2.1, -2.0, 2.0, 3, 0.8) + 0.12
    brick = lambda *k: tone(SILICATE, '#c0b39b', 0.74 + 0.3 * h01('pump', *k))
    H, t = 2.7, 0.25
    obox(so, fr, -2.2, 2.2, -2.1, 2.1, -1.0, 0.0, CONCRETE, grey(0.55, 0.2), 'Y')
    flat(so, fr, -2.2, 2.2, -2.1, 2.1, 0.0, CONCRETE, grey(0.5, 0.3))
    wall(so, fr, -2.1, 2.1, 2.0 - t, 2.0, 0.0, H, [(-1.5, -0.3, 0.0, 2.05)], SILICATE, lambda a: brick(1, a), 2.1, 'Y')                    # the door looks to the yard
    wall(so, fr, -2.1, 2.1, -2.0 + t, -2.0, 0.0, H, [(0.3, 1.2, 1.3, 1.95)], SILICATE, lambda a: brick(-1, a), 2.1, 'Y')
    for e in (-1, 1):
        wall(so, turned(fr, e * (2.1 - t / 2), 0.0, 0, e), -2.0 + t, 2.0 - t, -t / 2, t / 2, 0.0, H, (), SILICATE, lambda a, e=e: brick('e', e, a), 2.0, '13Y')
    window(kit, fr, 0.75, -2.0, -2.0 + t, 1.3, 0.9, 0.65, 'glass', 'pumpw')
    obox(so, fr, -2.32, 2.32, -2.22, 2.22, H, H + 0.16, CONCRETE, grey(0.5, 0.25))
    kit.ramp(fr, -0.9, 2.1, 0, 1, 1.7)
    kit.free(fr, -1.7, -0.1, 2.0, 7.0)
    f = turned(fr, -0.3, 2.03, 0.4, 1)                          # the steel leaf stands open
    bar(so, f.P(0.0, 0.0, 1.03), f.P(1.18, 0.0, 1.03), (0, 1, 0), 2.0, 0.04, RUST, (0.7, 0.55, 0.45))
    # the tank on its saddles; pipes go down through the roof
    rust = lambda *k: tuple(v * (0.8 + 0.35 * h01('tank', *k)) for v in (0.95, 0.75, 0.62))
    rodx(so, fr.P(-1.75, 0.45, H + 1.03), fr.P(1.75, 0.45, H + 1.03), 0.77, RUST, rust(), 12, 0.5)
    for a in (-1.1, 1.1):
        obox(so, fr, a - 0.2, a + 0.2, -0.28, 1.18, H + 0.16, H + 0.62, SILICATE, brick('saddle', a), 'y')
    de.rod(fr.P(0.3, 0.45, H + 1.79), fr.P(0.3, 0.45, H + 2.0), 0.16, RUST, rust('hatch'), 7)
    de.rod(fr.P(1.2, -0.31, H + 0.8), fr.P(1.2, -0.75, H + 0.8), 0.05, RUST, rust('p1'), 5)
    de.rod(fr.P(1.2, -0.75, H + 0.85), fr.P(1.2, -0.75, H + 0.16), 0.05, RUST, rust('p2'), 5)
    # inside: the pump on its block, the pipes with 2 valves, the switch box
    obox(so, fr, 0.3, 1.5, -1.2, -0.6, 0.0, 0.28, CONCRETE, grey(0.6, 0.4))
    rodx(so, fr.P(0.4, -0.9, 0.52), fr.P(0.95, -0.9, 0.52), 0.21, METAL, tone(METAL, '#3d5a6e'), 8)
    drum(so, fr, 1.2, -0.9, 0.24, 0.24, 0.28, 0.72, METAL, tone(METAL, '#34495a'), 8, 'Y')
    pipes = [fr.P(1.2, -0.9, 0.72), fr.P(1.2, -0.9, 1.5), fr.P(1.2, -0.75, 1.5), fr.P(1.2, -0.75, H)]
    tubes(de, pipes, 0.05, (0.7, 0.55, 0.45), RUST, 5)
    tubes(de, [fr.P(1.44, -0.9, 0.5), fr.P(1.72, -0.9, 0.5)], 0.05, (0.7, 0.55, 0.45), RUST, 5)
    tubes(de, [fr.P(1.2, -0.9, 1.5), fr.P(-0.6, -0.9, 1.5), fr.P(-0.6, -0.9, 0.0)], 0.04, (0.65, 0.5, 0.42), RUST, 5)
    for p, d in (((1.2, -0.9, 1.1), (1, 0)), ((0.2, -0.9, 1.5), (0, 1))):                       # the valves: a wheel on a stem
        c = np.array(fr.P(*p))
        v = fr.dir(*d)
        de.rod(c, c + v * 0.22, 0.012, RUST, (0.4, 0.3, 0.26), 3, cap=False)
        de.rod(c + v * 0.2, c + v * 0.23, 0.1, METAL, tone(METAL, '#7a2d22'), 7)
    obox(de, fr, -1.95, -1.55, 2.0 - t - 0.13, 2.0 - t - 0.006, 1.2, 1.7, METAL, tone(METAL, '#5e6664'), '2')
    tubes(de, [fr.P(-1.75, 2.0 - t - 0.04, 1.7), fr.P(-1.75, 2.0 - t - 0.04, 2.45)], 0.012, (0.5, 0.45, 0.4))
    f = turned(fr, -0.9, 2.0, 0, 1)                             # the lamp over the door
    obox(de, f, 0.0, 0.07, -0.05, 0.05, 2.2, 2.55, RUST, (0.5, 0.42, 0.36), '3')
    lamp(kit, f, 0.55, 0.0, 2.3, (0.05, 0.0, 2.5))
    # the stairs to the roof at the end -a: one flight, so that the head of a player is free; one leaves its landing at its side, onto the roof
    top = H + 0.16
    n = max(1, round((top - ground(kit, fr, -4.0, 4.0)) / db.STEP))
    S = turned(fr, -2.32 - 1.67, n * 0.27 - 0.42, 0, -1)
    g = ground(kit, S, 0.0, 0.0)
    stairs(kit, S, 0.0, 0.0, g, top, flight=40, ahead=False)
    kit.free(S, -2.0, n * 0.27 + 1.6, -1.5, 1.7)
    # the fence of pipes round the plot: 18 posts on a circle of 6.9 m; most rails are gone, some hang
    for k in range(18):
        t0, t1 = (2 * math.pi * q / 18 + 0.1 for q in (k, k + 1))
        p, q = (6.9 * math.cos(t0), 6.9 * math.sin(t0)), (6.9 * math.cos(t1), 6.9 * math.sin(t1))
        y0, y1 = ground(kit, fr, *p), ground(kit, fr, *q)
        r = h01('fence', k)
        c = (0.7 + 0.2 * r, 0.55 + 0.1 * r, 0.45)
        if r > 0.15:
            tilt = 0.25 * (h01('fpost', k) - 0.5)
            de.rod(fr.P(*p, y0 - 0.3), fr.P(p[0] * (1 + tilt * 0.1), p[1] * (1 + tilt * 0.1), y0 + 1.05), 0.03, RUST, c, 4)
        if 3 <= k <= 5 or r < 0.3:                              # the way to the door, and where a car took the fence
            continue
        for h in (1.0, 0.55):
            drop = 0.9 * h if h01('frail', k, h) < 0.3 else 0.0
            if h01('frail2', k, h) > 0.22:
                de.rod(fr.P(*p, y0 + h), fr.P(*q, y1 + h - drop), 0.022, RUST, c, 4, cap=False)
        if r > 0.45:
            d = np.array(fr.P(*q, y1)) - fr.P(*p, y0)
            bar(kit.col, np.add(fr.P(*p, y0 + 0.52), 0), np.add(fr.P(*q, y1 + 0.52), 0), np.cross(d, (0, 1, 0)), 0.04, 1.04, CONCRETE)


# ----------------------------------------------------------------------------- the yard

def manure(kit, fr=None):
    """The manure heap at the west end of the court, with the boards of the barrow up to its top."""
    kit, B = _own(kit), Frame(*AT['barn1'])
    fr = turned(B, -27.6, 13.2, 1, 0.12)
    if not kit.mine(*fr.o):
        return
    so = kit.solid
    fr.y = kit.floor(fr, -3.5, 3.5, -3.0, 3.0, 4, 0.5)

    def H(a, b):
        r = math.hypot(a / 3.6, b / 3.0)
        if r >= 0.999:
            return -0.08
        return 1.35 * min(1.0, (1 - r) / 0.62) * (0.9 + 0.2 * h01('dung', round(a, 1), round(b, 1)))
    field(so, fr, [-3.6, -2.7, -1.8, -0.9, 0.0, 0.9, 1.8, 2.7, 3.6], [-3.0, -2.2, -1.5, -0.75, 0.0, 0.75, 1.5, 2.2, 3.0], H, HAY, lambda a, b, m: tuple(v * (0.5 + 0.35 * h01('dungc', a, b)) for v in (0.42, 0.36, 0.3)))
    for k, b in enumerate((-0.32, 0.0, 0.32)):                 # 3 boards from the ground to the top: the way of the barrow
        bar(so, fr.P(4.6 + 0.2 * h01('mb', k), b, 0.03), fr.P(0.6 - 0.3 * h01('mc', k), b, 1.5), fr.dir(0, 1), 0.29, 0.05, WOOD, tone(WOOD, '#8a7a62', 0.8 + 0.25 * h01('mbt', k)))
    f = turned(fr, 5.3, -1.1, 0.3, 1)                           # the barrow
    hexa(so, [f.P(a, b, 0.32) for a, b in ((-0.35, -0.25), (0.35, -0.25), (0.35, 0.25), (-0.35, 0.25))] + [f.P(a, b, 0.62) for a, b in ((-0.55, -0.34), (0.5, -0.34), (0.5, 0.34), (-0.55, 0.34))], METAL, tone(METAL, '#4e5f55'))
    kit.deco.rod(f.P(0.62, -0.03, 0.18), f.P(0.62, 0.03, 0.18), 0.18, RUST, (0.3, 0.3, 0.3), 7)
    for b in (-0.27, 0.27):
        tubes(kit.deco, [f.P(0.62, b * 0.2, 0.18), f.P(-0.5, b, 0.4), f.P(-1.15, b, 0.58)], 0.016, (0.6, 0.5, 0.42))
        kit.deco.rod(f.P(-0.45, b, 0.38), f.P(-0.45, b, 0.0), 0.014, RUST, (0.6, 0.5, 0.42), 3, cap=False)
    kit.clear.append(fr.box(-4.0, 6.0, -3.4, 3.4))


def troughs(kit, fr=None):
    """Feed troughs of concrete in the court, in 2 lines out of step: low cover with ways of 3 m and more between them."""
    kit, B = _own(kit), Frame(*AT['barn1'])
    for k, (a, b, t) in enumerate(((-14.0, 11.0, 0.03), (-6.0, 15.4, -0.05), (2.0, 10.8, 0.0), (8.4, 15.5, 0.06), (21.5, 11.2, -0.04), (27.4, 15.2, 0.02))):
        fr = turned(B, a, b, 1, t)
        if not kit.mine(*fr.o):
            continue
        fr.y = kit.floor(fr, -1.5, 1.5, -0.5, 0.5, 3, 0.3) - 0.04
        trough(kit.solid, fr, -1.5, 1.5, -0.46, 0.46, -0.3, 0.92, 0.09, CONCRETE, grey(0.75 + 0.25 * h01('trg', k), 0.3 * h01('trw', k)), 0.45)
        for a_ in (-1.0, 1.0):
            obox(kit.solid, fr, a_ - 0.2, a_ + 0.2, -0.58, 0.58, -0.3, 0.3, CONCRETE, grey(0.6), 'y')
        kit.clear.append(fr.box(-1.7, 1.7, -0.7, 0.7))


def diesel(kit, fr=None):
    """The diesel store beside the lane: 2 tanks of 10 m3 on saddles of brick on a pad, a platform between them, the hand pump."""
    kit, fr = _own(kit), Frame(*AT['diesel'])
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    fr.y = kit.floor(fr, -3.0, 3.0, -2.6, 2.6, 4, 0.6) + 0.08
    obox(so, fr, -3.1, 3.1, -2.7, 2.7, -0.7, 0.0, CONCRETE, grey(0.5, 0.45), 'Y')
    for i, (a0, a1) in enumerate(((-3.1, 0.0), (0.0, 3.1))):
        for k, (b0, b1) in enumerate(((-2.7, 0.0), (0.0, 2.7))):
            flat(so, fr, a0, a1, b0, b1, 0.0, CONCRETE, grey(0.4 + 0.15 * h01('dpad', i, k), 0.5))
    kit.clear.append(fr.box(-3.4, 3.4, -3.0, 3.0))
    for s, c in ((-1, '#7c2f25'), (1, '#6e6a5c')):
        for a in (-1.1, 1.1):
            obox(so, fr, a - 0.19, a + 0.19, s * 1.4 - 0.8, s * 1.4 + 0.8, 0.0, 0.78, SILICATE, tone(SILICATE, '#8f5a48', 0.7 + 0.3 * h01('dsad', s, a)))
        rodx(so, fr.P(-1.85, s * 1.4, 1.56), fr.P(1.85, s * 1.4, 1.56), 0.96, METAL, tone(METAL, c, 0.8), 12, 0.5)
        de.rod(fr.P(0.6, s * 1.4, 2.5), fr.P(0.6, s * 1.4, 2.68), 0.2, RUST, (0.6, 0.5, 0.44), 7)
        tubes(de, [fr.P(-1.86, s * 1.4, 0.85), fr.P(-2.3, s * 1.4, 0.85), fr.P(-2.3, s * 0.45, 0.85)], 0.035, (0.6, 0.48, 0.4), RUST, 5)
    obox(so, fr, -0.6, 0.6, -0.42, 0.42, 1.55, 1.6, RUST, (0.7, 0.56, 0.47))                      # the platform between the tanks and its ladder
    for a in (-0.55, 0.55):
        for b in (-0.38, 0.38):
            de.rod(fr.P(a, b, 0.0), fr.P(a, b, 1.55), 0.025, RUST, (0.6, 0.48, 0.4), 4, cap=False)
    for y in np.arange(0.3, 1.5, 0.3):
        de.rod(fr.P(0.66, -0.25, y), fr.P(0.66, 0.25, y), 0.014, RUST, (0.6, 0.48, 0.4), 4, cap=False)
    for b in (-0.25, 0.25):
        de.rod(fr.P(0.66, b, 0.0), fr.P(0.66, b, 2.5), 0.018, RUST, (0.6, 0.48, 0.4), 4, cap=False)
    obox(so, fr, -2.55, -2.25, -0.16, 0.16, 0.0, 1.15, METAL, tone(METAL, '#8e3527', 0.8))       # the hand pump with its crank and hose
    tubes(de, [fr.P(-2.4, 0.17, 0.95), fr.P(-2.4, 0.4, 0.95), fr.P(-2.4, 0.4, 0.7)], 0.014, (0.4, 0.35, 0.3))
    tubes(de, [fr.P(-2.4, -0.17, 0.8), fr.P(-2.45, -0.5, 0.5), fr.P(-2.7, -0.8, 0.05), fr.P(-2.2, -1.25, 0.04)], 0.022, RUBBER, METAL, 4)
    for k, (a, b) in enumerate(((2.55, -0.5), (2.6, 0.25), (2.3, 2.2))):                         # drums of oil
        drum(so, fr, a, b, 0.29, 0.29, 0.0, 0.88, METAL, tone(METAL, ('#40586a', '#7a3526', '#5d5f4a')[k], 0.8), 9, 'Y')


def implements(kit, fr=None):
    """A plough, a disc harrow and a seed drill rust in the grass north-west of the cow barn."""
    kit, B = _own(kit), Frame(*AT['barn1'])
    so, de = kit.solid, kit.deco
    rust = lambda *k: tuple(v * (0.7 + 0.45 * h01('impl', *k)) for v in (0.95, 0.72, 0.58))
    fr = turned(B, -21.5, -12.6, 0.9, -0.44)                    # the plough: a beam, 3 bodies, a wheel
    if kit.mine(*fr.o):
        fr.y = kit.floor(fr, -1.5, 1.5, -1, 1, 3, 0.5)
        bar(so, fr.P(-1.7, -0.5, 0.75), fr.P(1.5, 0.5, 0.75), (0, 1, 0), 0.12, 0.12, RUST, rust('pb'))
        tubes(de, [fr.P(1.5, 0.5, 0.75), fr.P(2.1, 0.1, 0.55), fr.P(2.1, -0.3, 0.55)], 0.04, rust('ph'))
        for k in range(3):
            a, b = -1.3 + 1.05 * k, -0.38 + 0.33 * k
            de.rod(fr.P(a, b, 0.75), fr.P(a - 0.1, b, 0.25), 0.04, RUST, rust('pl', k), 4, cap=False)
            c = [fr.P(a + 0.3, b - 0.02, -0.05), fr.P(a - 0.55, b + 0.42, -0.05), fr.P(a - 0.495, b + 0.48, 0.45), fr.P(a + 0.1, b + 0.172, 0.45)]
            hexa(so, c + [np.add(p, fr.dir(0.3, 0.55) * 0.024) for p in c], RUST, rust('pm', k), '0123')
        rodx(so, fr.P(1.2, -0.75, 0.33), fr.P(1.2, -0.63, 0.33), 0.33, RUST, rust('pw'), 8)
        de.rod(fr.P(1.2, -0.63, 0.33), fr.P(1.2, 0.35, 0.72), 0.03, RUST, rust('pa'), 4, cap=False)
        obox(kit.col, fr, -1.9, 1.6, -0.6, 0.7, 0.0, 0.85, CONCRETE)
        kit.clear.append(fr.box(-2.2, 2.3, -1.0, 1.0))
    fr = turned(B, -16.6, -15.4, 1, 0.1)                        # the disc harrow: 2 gangs of discs in a V under a frame
    if kit.mine(*fr.o):
        fr.y = kit.floor(fr, -1.5, 1.5, -1, 1, 3, 0.5)
        for s in (-1, 1):
            p, q = fr.P(-0.5, s * 0.15, 0.3), fr.P(0.35, s * 1.75, 0.3)
            de.rod(p, q, 0.03, RUST, rust('da', s), 4, cap=False)
            d = (np.array(q) - p) / np.linalg.norm(np.array(q) - p)
            for k in range(6):
                c = np.array(p) + d * (0.16 + 0.29 * k)
                rodx(so, c - d * 0.012, c + d * 0.012, 0.3, RUST, rust('dd', s, k), 7)
            bar(so, np.add(p, (0, 0.42, 0)), np.add(q, (0, 0.42, 0)), (0, 1, 0), 0.09, 0.09, RUST, rust('df', s))
            for k in (0.12, 0.88):
                c = np.array(p) + (np.array(q) - p) * k
                de.rod(c, c + (0, 0.42, 0), 0.03, RUST, rust('dl', s, k), 4, cap=False)
        bar(so, fr.P(-0.5, -0.25, 0.75), fr.P(-0.5, 0.25, 0.75), (0, 1, 0), 0.1, 0.1, RUST, rust('dx'))
        tubes(de, [fr.P(-0.5, 0.0, 0.75), fr.P(-1.9, 0.0, 0.5)], 0.045, rust('dt'))
        obox(kit.col, fr, -0.7, 0.6, -1.8, 1.8, 0.0, 0.75, CONCRETE)
        kit.clear.append(fr.box(-2.1, 0.9, -2.0, 2.0))
    fr = turned(B, -26.5, -15.6, 0.35, 1)                       # the seed drill: a long box on 2 wheels, the coulters on their tubes
    if kit.mine(*fr.o):
        fr.y = kit.floor(fr, -1.5, 1.5, -1, 1, 3, 0.5)
        hexa(so, [fr.P(a, b, 0.72) for a, b in ((-1.7, -0.18), (1.7, -0.18), (1.7, 0.18), (-1.7, 0.18))] + [fr.P(a, b, 1.2) for a, b in ((-1.75, -0.36), (1.75, -0.36), (1.75, 0.36), (-1.75, 0.36))], METAL, tone(METAL, '#6a3a2c', 0.8))
        obox(de, fr, -1.78, 1.78, -0.39, 0.39, 1.2, 1.23, RUST, rust('sl'))
        for s in (-1, 1):
            rodx(so, fr.P(s * 1.86, 0.0, 0.58), fr.P(s * 1.98, 0.0, 0.58), 0.58, RUST, rust('sw', s), 9)
        de.rod(fr.P(-1.86, 0.0, 0.58), fr.P(1.86, 0.0, 0.58), 0.03, RUST, rust('sx'), 4, cap=False)
        for k in range(9):
            a = -1.5 + 0.375 * k
            tubes(de, [fr.P(a, 0.0, 0.74), fr.P(a, 0.55, 0.2), fr.P(a, 0.75, 0.0)], 0.022, rust('sc', k), RUST, 3)
        tubes(de, [fr.P(-0.5, -0.18, 0.8), fr.P(0.0, -1.7, 0.45), fr.P(0.5, -0.18, 0.8)], 0.035, rust('sd'))
        obox(kit.col, fr, -2.0, 2.0, -0.4, 0.75, 0.0, 1.2, CONCRETE)
        kit.clear.append(fr.box(-2.2, 2.2, -1.9, 1.0))


def pipes(kit, fr=None):
    """Concrete pipes of 1.4 m in a stack at the east edge of the big road: one crawls through the lower ones."""
    kit = _own(kit)
    fr = Frame(*PIPES, 1.0, 0.06)
    if not kit.mine(*fr.o):
        return
    so = kit.solid
    fr.y = kit.floor(fr, -1.5, 1.5, -2.5, 3.5, 4, 0.5)
    R0, R1, y = 0.7, 0.58, 0.7 * math.cos(math.pi / 10) - 0.025
    for k, (b, h, o, t) in enumerate(((-0.75, y, 0.0, 0.0), (0.72, y, 0.25, 0.0), (-0.02, y + 1.19, -0.1, 0.0), (3.3, y, 0.1, 0.22))):
        f = turned(fr, o, b, math.cos(t), math.sin(t))
        pipe(so, f.P(-1.5, 0.0, h), f.P(1.5, 0.0, h), R0, R1, CONCRETE, grey(0.85 + 0.2 * h01('cp', k), 0.2 * h01('cpw', k)))
    for b in (-1.55, 1.52):                                    # wedges of wood keep the stack
        for a in (-0.9, 0.9):
            obox(so, fr, a - 0.1, a + 0.1, b - 0.16, b + 0.16, -0.1, 0.16, WOOD, tone(WOOD, '#5f5244'), 'y')
    kit.clear.append(fr.box(-2.2, 2.2, -2.0, 4.6))


def cattle_ramp(kit, fr=None):
    """The loading ramp for cattle at the east gate of the cow barn: a slope of concrete between rails of pipe up to the height
    of a lorry bed. Cover, and a low raised place beside the gate."""
    kit, B = _own(kit), Frame(*AT['barn1'])
    fr = turned(B, L / 2 + 2.6, -4.9, 1, 0)
    if not kit.mine(*fr.o):
        return
    so = kit.solid
    fr.y = kit.floor(fr, 0.0, 6.5, -1.0, 1.0, 4, 0.4)
    c = [(0.0, -0.95), (4.6, -0.95), (4.6, 0.95), (0.0, 0.95)]
    hexa(so, [fr.P(*p, -0.5) for p in c] + [fr.P(*p, 1.1 if p[0] > 1 else 0.0) for p in c], CONCRETE, grey(0.62, 0.3), 'y1')
    obox(so, fr, 4.6, 6.4, -0.95, 0.95, -0.5, 1.1, CONCRETE, grey(0.7, 0.2), '3')
    for s in (-1, 1):
        rail(kit, fr, [(0.3, s * 0.9, 0.07), (4.6, s * 0.9, 1.1), (6.35, s * 0.9, 1.1)], 1.1, 1.5, RUST, (0.8, 0.62, 0.5))
    kit.clear.append(fr.box(-1.0, 8.0, -1.4, 1.4))


def poles(kit, fr=None):
    """2 wooden posts with a lamp: at the crossroads, and at the west end of the court. At night they show the way."""
    kit = _own(kit)
    for k, (x, z, ux, uz) in enumerate(((-1187.6, 961.2, 1.0, 0.1), (-1254.5, 926.5, 0.764, -0.645))):
        fr = Frame(x, z, ux, uz)
        if not kit.mine(x, z):
            continue
        fr.y = kit.h(x, z)
        kit.solid.rod(fr.P(0, 0, -0.6), fr.P(0.06, 0.04, 6.4), 0.11, WOOD, tone(WOOD, '#6d6252', 0.8 + 0.2 * k), 8)
        obox(kit.solid, fr, 0.1, 0.34, -0.13, 0.13, -0.5, 1.5, CONCRETE, grey(0.7), 'y')
        kit.deco.rod(fr.P(0.04, 0.0, 5.6), fr.P(1.0, 0.0, 6.1), 0.022, RUST, (0.5, 0.42, 0.36), 5)
        lamp(kit, fr, 1.0, 0.0, 5.75, (1.0, 0.0, 6.1))
        kit.clear.append([x - 0.8, z - 0.8, x + 0.8, z + 0.8])


def notice(kit, fr=None):
    """The notice board at the crossroads of the yard, grey from the wind: 2 posts, a small roof, what is left of the papers."""
    kit = _own(kit)
    fr = Frame(*BOARD, 0.25, 1.0)
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    fr.y = kit.floor(fr, -1, 1, -0.3, 0.3, 2, 0.5)
    grey_wood = lambda *k: tone(WOOD, '#8a8376', 0.7 + 0.35 * h01('nb', *k))
    for a in (-0.85, 0.85):
        obox(so, fr, a - 0.05, a + 0.05, -0.05, 0.05, -0.4, 2.3 + 0.05 * a, WOOD, grey_wood(a), 'y')
    obox(so, fr, -0.8, 0.8, -0.022, 0.022, 0.95, 2.05, WOOD, grey_wood('b'), '13')
    hexa(so, [fr.P(a, b, 2.24 + (0.06 if b > 0 else 0.0)) for a, b in ((-1.05, -0.28), (1.05, -0.28), (1.05, 0.22), (-1.05, 0.22))] +
         [fr.P(a, b, 2.28 + (0.06 if b > 0 else 0.0)) for a, b in ((-1.05, -0.28), (1.05, -0.28), (1.05, 0.22), (-1.05, 0.22))], WOOD, grey_wood('r'))
    for k, (a, y, w, h) in enumerate(((-0.55, 1.5, 0.3, 0.4), (-0.1, 1.35, 0.42, 0.55), (0.45, 1.6, 0.28, 0.2), (0.4, 1.12, 0.2, 0.28))):
        obox(de, fr, a - w / 2, a + w / 2, -0.034, -0.028, y, y + h, METAL, tone(METAL, ('#cfc9b4', '#bdb39a', '#d6d2c2', '#a59c86')[k]), '13yY2')
    kit.clear.append(fr.box(-1.3, 1.3, -0.8, 0.8))


def round_bales(kit, fr=None):
    """6 round bales of straw near the crossroads, off the lines of the roads: cover of 1.3 m with ways of 3 m between them."""
    kit = _own(kit)
    for k, (x, z, t) in enumerate(BALES):
        fr = Frame(x, z, math.cos(t), math.sin(t))
        if not kit.mine(x, z):
            continue
        fr.y = kit.floor(fr, -0.6, 0.6, -0.6, 0.6, 2, 0.4)
        rodx(kit.solid, fr.P(-0.6, 0.0, 0.62), fr.P(0.6, 0.0, 0.62), 0.66, HAY, tuple(v * (0.8 + 0.25 * h01('rb', k)) for v in (1.0, 0.97, 0.85)), 10, 0.5)
        kit.clear.append(fr.box(-0.9, 0.9, -0.9, 0.9))


PARTS = (barn1, barn2, hangar, clamp, pump, manure, troughs, diesel, implements, pipes, cattle_ramp, notice, round_bales, poles)


def yard(kit, fr=None):
    """All things of the yard (for the test bench)."""
    for part in PARTS[5:]:
        part(kit)


def outlines(x0, z0, x1, z1):
    """The ground plans of the parts and the ways before each gate and door, for build_detail.keep_clear: no plant of the scan
    and nothing of the street in them."""
    out = []

    def ring(fr, a0, a1, b0, b1):
        out.append([fr.xz(a0, b0), fr.xz(a1, b0), fr.xz(a1, b1), fr.xz(a0, b1)])
    for name, doors in (('barn1', ((1, -21.4), (1, 15.0), (-1, 15.0))), ('barn2', ((-1, -15.0), (-1, 12.0), (1, 7.5)))):
        fr = Frame(*AT[name])
        ring(fr, -L / 2 - 0.5, L / 2 + 0.5, -W / 2 - 0.7, W / 2 + 0.7)
        for e in (-1, 1):
            ring(fr, *sorted((e * L / 2, e * (L / 2 + 9.0))), -2.2, 2.2)      # the ways and ramps of the gates
        for s, a in doors:
            ring(fr, a - 1.6, a + 1.6, *sorted((s * W / 2, s * (W / 2 + 5.0))))
    fr = Frame(*AT['barn1'])
    ring(fr, L / 2, L / 2 + 8.5, 1.9, 5.2)                       # the steel stairs to the hay door
    ring(fr, L / 2 + 1.6, L / 2 + 10.6, -6.3, -3.5)              # the cattle ramp and the place of the lorry
    ring(fr, -31.6, -21.6, 9.8, 16.6)                            # the manure heap with its boards
    for a, b in ((-14.0, 11.0), (-6.0, 15.4), (2.0, 10.8), (8.4, 15.5), (21.5, 11.2), (27.4, 15.2)):
        ring(fr, a - 1.7, a + 1.7, b - 0.7, b + 0.7)
    ring(fr, -29.0, -14.0, -17.8, -10.6)                         # the implements
    fr = Frame(*AT['hangar'])
    ring(fr, -HLEN - 0.5, HLEN + 0.5, -HW - 0.5, HW + 0.5)
    for e in (-1, 1):
        ring(fr, *sorted((e * HLEN, e * (HLEN + 9.0))), -3.0, 3.0)
    ring(fr, 6.9, 9.9, -HW - 4.5, -HW)
    ring(fr, -0.8, 2.3, HW, HW + 4.5)
    fr = Frame(*AT['clamp'])
    ring(fr, -15.5, 15.5, -8.1, 8.1)
    for e in (-1, 1):
        ring(fr, *sorted((e * 15.2, e * 20.2)), -4.5, 4.5)
    ring(fr, -9.3, -5.9, 7.6, 11.8)                              # the ways through the 2 gaps of the walls
    ring(fr, 9.0, 12.3, -11.8, -7.6)
    fr = Frame(*AT['pump'])
    ring(fr, -2.5, 2.5, -2.4, 2.4)
    ring(fr, -1.8, 0.0, 2.0, 7.2)                                # the way from the gap of the fence to the door
    ring(fr, -6.2, -2.3, -2.6, 2.0)                              # the stairs to the roof
    fr = Frame(*AT['diesel'])
    ring(fr, -3.4, 3.4, -3.0, 3.0)
    for x, z, r in [(*PIPES, 3.4), (*BOARD, 1.4)] + [(x, z, 1.0) for x, z, _ in BALES]:
        out.append([(x - r, z - r), (x + r, z - r), (x + r, z + r), (x - r, z + r)])
    return [r for r in out if any(x0 - 40 < x < x1 + 40 and z0 - 40 < z < z1 + 40 for x, z in r)]


def build(i, j, ground_, add, Shape):
    """The parts of the farm in the tile (i, j) through `add`: the rectangles without trees and the lights, for the extras."""
    r = ground_.rect
    if r[0] >= RECT[2] or r[2] <= RECT[0] or r[1] >= RECT[3] or r[3] <= RECT[1]:
        return {}
    kit = Kit((i, j), ground_, Shape)
    for part in PARTS:
        part(kit)
    return db.emit(kit, 'fm', add)
