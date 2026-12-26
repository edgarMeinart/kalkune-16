"""The water mill of Kalkūni in the state of 2011 (AGENTS.md section 2w, no. 10): the open foundation over the stream with its
chambers, the fall of the water, the rubble. By hand, from the laser scan (2.9 points on each 0.5 m), the orthophoto of 2010-2011
and the photos of the road. The buildings of the yard are houses with specs of their own; `trim` gives the brick store what no
other house has.

The frame of the ruin: t = along its long walls from the west end to the road, s = across them to the south, metres. Heights are
metres above the sea, as in the scan; the game has them `DATUM` lower.

    W0           W1    W2     E  road
     |            |     |     |
  A: open to   B: 2   C: 2         t 0 .. 17, s -1.5 .. 6.2
  the bank     rooms  rooms <= the mouth of the culvert
     |            |     |     |
    ------------ S -----------

detail_water.py calls `course` (the bed of the stream with its step), `near` and `ground` (the pit), `lines` (the ground steps
inside the walls) and `build`.
"""
import math

import numpy as np

DATUM = 114.494
O, T, S = np.array((780.2, -773.0)), np.array((0.974, 0.2265)), np.array((-0.2265, 0.974))
COURSE = 74
LOW, HIGH = 91.29, 92.53            # the water in the chambers and in the mouth of the culvert
SOUTH, EAST, NORTH = 6.2, 17.0, -1.5
MOUTH = (3.5, 5.1)                  # the culvert in the east wall
BRICK, CONCRETE, RUST, WOOD = 'k16_dt_ex_brick_red', *('k16_dt_st_' + n for n in ('concrete', 'rust', 'wood'))
MOSS = (0.20, 0.23, 0.10)
RED, PALE, STONE, OLD = (0.31, 0.160, 0.100), (0.42, 0.275, 0.20), (0.235, 0.22, 0.19), (0.34, 0.325, 0.30)


def at(t, s):
    return tuple(O + T * t + S * s)


def local(P):
    """(t, s) of game points."""
    d = np.asarray(P, float) - O
    return d @ T, d @ S


def h01(*k):
    import zlib
    return zlib.crc32(':'.join(map(str, k)).encode()) / 2 ** 32


# ----------------------------------------------------------------------------- the stream

def course(c):
    """The course through the mill: the culvert under the road ends in the east wall, there the water falls into the chambers."""
    if c['id'] != COURSE:
        return c
    P = c['pts']
    a = next(k for k, p in enumerate(P) if abs(p[0] - 811.14) < 0.02)
    b = next(k for k, p in enumerate(P) if abs(p[0] - 777.69) < 0.02)
    lo, hi = LOW - DATUM, HIGH - DATUM
    row = lambda t, s, y, w, d: [*np.round(at(t, s), 3).tolist(), y, w, w, d]
    new = [[807.6, -764.35, hi + 0.10, 0.75, 0.6, 0.28], [804.3, -765.05, hi + 0.05, 0.8, 0.8, 0.3], row(EAST + 0.02, 4.3, hi, 0.8, 0.3), row(EAST, 4.3, lo, 0.9, 0.5),
           row(13.1, 4.25, lo, 1.1, 0.5), row(9.0, 4.15, lo, 1.1, 0.45), row(4.5, 4.0, lo - 0.01, 1.4, 0.4), row(0.0, 3.8, lo - 0.05, 1.2, 0.3)]
    pts = P[:a + 1] + new + P[b:]
    s = lambda Q: np.r_[0, np.cumsum(np.hypot(*np.diff(np.array(Q)[:, :2], axis=0).T))]
    old, now = s(P), s(pts)
    move = float(now[-1] - old[-1])
    cul = []
    for q in c['culverts']:
        if q['s1'] < old[a]:
            cul.append(q)
        elif q['s0'] > old[b]:
            cul.append(dict(q, s0=q['s0'] + move, s1=q['s1'] + move))
        else:
            cul.append(dict(q, s0=float(now[a + 2]), s1=float(now[a + 3]), shape='box', rail=True, w=MOUTH[1] - MOUTH[0], h=1.05, bare=1))
    return dict(c, pts=pts, culverts=cul)


def _edge(t):
    """The shore of the open chamber A: the rubble of the north wall comes down to here."""
    return 2.3 + 0.55 * np.sin(t * 1.1 + 0.6) + 0.25 * np.sin(t * 2.7)


def pit(P):
    """0 outside, 1 = the chamber A, 2 = the closed ones."""
    t, s = local(P)
    deep = (s < SOUTH + 0.1) & (t < EAST + 0.1)
    return np.where(deep & (t > 9.0) & (s > NORTH - 0.1), 2, np.where(deep & (t > -0.3) & (t <= 9.0) & (s > _edge(t) - 0.4), 1, 0))


def touches(rect, pad=0.0):
    return rect[0] - pad < 800 and rect[2] + pad > 775 and rect[1] - pad < -758 and rect[3] + pad > -778


def near(P, out):
    """The answer of `Waters.near` in the pit: still water from wall to wall; just outside of it the ground belongs to the ruin."""
    t, s = local(P)
    m = np.nonzero((t > -0.5) & (t < EAST + 1.4) & (s > NORTH - 1.6) & (s < SOUTH + 1.6))[0]
    if not len(m):
        return
    k = pit(P[m])
    e = _edge(t[m])
    sd = np.where(k == 2, -1.5, np.where(k == 1, e - s[m], np.clip(np.abs(out['sd'][m]), 0.7, 2.0)))
    calm = np.where(k == 0, 0.0, 0.18)
    for name, v in (('sd', sd), ('level', np.full(len(m), LOW - DATUM)), ('depth', np.where(k == 2, 0.75, 0.42)), ('half', np.full(len(m), 1.6)), ('flow', -T[None] * calm[:, None]),
                    ('b0', np.full(len(m), 2.4)), ('b1', np.full(len(m), 5.0)), ('kind', 'stream'), ('of', COURSE), ('wet', True), ('rank', np.minimum(sd, 0.4))):
        out[name][m] = v


def _ledge(P, scan):
    """The ground that stands behind the walls: the scan beside them, not the mean of the bank and the pit."""
    t, s = local(P)
    out = np.full(len(P), -np.inf)
    for d in (0.0, 0.5, 1.0):
        q = np.stack([t + d * ((t > EAST - 0.2) & (s > NORTH) & (s < SOUTH)), np.where(s > SOUTH - 0.2, s + d, np.where((s < NORTH + 0.2) & (t > 8.4), s - d, s))], 1)
        out = np.fmax(out, scan(O + q[:, :1] * T + q[:, 1:] * S))
    return out


def ground(P, Y, base, W, rim):
    """The heights of the ground round and in the pit; `Y` = those of detail_water.py."""
    t, s = local(P)
    m = np.nonzero((t > -0.5) & (t < EAST + 1.4) & (s > NORTH - 1.6) & (s < SOUTH + 1.6))[0]
    if not len(m):
        return Y
    Y = Y.copy()
    k, L = pit(P[m]), LOW - DATUM
    rough = 0.10 * np.sin(P[m, 0] * 3.1) * np.cos(P[m, 1] * 2.7) + 0.05 * np.sin(P[m, 0] * 7.7 + P[m, 1] * 6.1)
    scan, b = W.scan(P[m]), base[m]
    scan = np.where(np.isfinite(scan), scan, b)
    e = s[m] - _edge(t[m])
    a = np.where(e > 0, L - 0.42 * np.clip(e / 1.3, 0, 1) + rough * np.clip(e, 0, 1), np.maximum(scan, L + 0.10 + 0.5 * np.maximum(-e - 0.4, 0)) + 0.5 * rough)
    over = _ledge(P[m], W.scan)
    over = np.where(np.isfinite(over), over, b)
    bank = np.where(t[m] < 8.4, np.where(s[m] > SOUTH, over, np.where(e > -5.5, a, scan)), over)
    y = np.where(k == 2, L - 0.72 + rough, np.where(k == 1, a, bank))
    out = np.where(k > 0, 9.0, np.maximum.reduce([t[m] - EAST - 0.7, s[m] - SOUTH - 0.7, NORTH - 0.7 - s[m]]))
    f = np.where(k > 0, 1.0, np.where(out <= 0, 1.0, np.clip(rim[m] / 0.8, 0, 1)))           # to the ground that stays
    Y[m] = b + (y - b) * f
    return Y


def net():
    """(points, edges) inside the outer walls: at the inner line the pit begins, at the outer one the bank stands. The mouth of the
    culvert has two edges across the wall."""
    pts, edges, seen = [], [], {}

    def node(p):
        k = (round(p[0], 3), round(p[1], 3))
        if k not in seen:
            seen[k] = len(pts)
            pts.append(at(*p))
        return seen[k]

    def chain(*corners):
        for p, q in zip(corners, corners[1:]):
            k = max(1, int(math.dist(p, q) / 0.9))
            row = [node((p[0] + (q[0] - p[0]) * i / k, p[1] + (q[1] - p[1]) * i / k)) for i in range(k + 1)]
            edges.extend(zip(row, row[1:]))
    a, b, (m0, m1) = 0.09, 0.55, (MOUTH[0] - 0.05, MOUTH[1] + 0.05)
    chain((-0.25, SOUTH + a), (EAST + a, SOUTH + a), (EAST + a, m1), (EAST + a, m0), (EAST + a, NORTH - a), (9.05, NORTH - a), (9.05, SOUTH - 0.25))
    chain((-0.25, SOUTH + b), (EAST + b, SOUTH + b), (EAST + b, m1), (EAST + b, m0), (EAST + b, NORTH - b), (8.9, NORTH - b))
    for m in (m0, m1):
        chain((EAST + a, m), (EAST + b, m))
    return pts, edges


def opened(P):
    """The points where the wall with the culvert is open: no ground there."""
    t, s = local(P)
    return (t > EAST + 0.09) & (t < EAST + 0.55) & (s > MOUTH[0] - 0.05) & (s < MOUTH[1] + 0.05)


def hidden(P):
    """The points inside the walls, where the edge of the water may end."""
    t, s = local(P)
    return (s > NORTH - 0.8) & (s < SOUTH + 0.8) & (t < EAST + 0.8) & ((np.abs(t - 9.0) < 0.6) | (s > SOUTH - 0.1) & (t > -1.3) | (t > EAST - 0.1))


# ----------------------------------------------------------------------------- the walls

class Wall:
    """An old wall from a to b (t, s), thickness d to the right of its direction. `top(u)`: the height of its broken edge.
    `holes`: [(u0, u1, foot, spring)] with an arch over them."""

    def __init__(self, sh, a, b, d, foot, top, holes=(), low=93.2, tag='', mine=None, skin=RED):
        self.sh, self.a, self.d, self.foot, self.low, self.tag, self.skin = sh, np.array(a, float), d, foot, low, tag, skin
        v = np.array(b, float) - self.a
        self.L = float(np.hypot(*v))
        self.u = v / self.L
        self.n = np.array((-self.u[1], self.u[0]))
        cuts = {0.0, self.L}
        x = 0.0
        while x < self.L - 0.35:
            x += 0.26 + 0.34 * h01(tag, round(x, 2))
            cuts.add(min(x, self.L))
        for u0, u1, *_ in holes:
            cuts |= set(np.linspace(u0, u1, 9).tolist())
        cuts = sorted(cuts)
        keep = [cuts[0]]
        firm = {round(q, 6) for h in holes for q in np.linspace(h[0], h[1], 9)} | {0.0, round(self.L, 6)}
        for c in cuts[1:]:
            if c - keep[-1] > 0.12 or round(c, 6) in firm:
                if round(c, 6) in firm and c - keep[-1] <= 0.12 and round(keep[-1], 6) not in firm:
                    keep.pop()
                keep.append(c)
        rows = []
        for u0, u1 in zip(keep, keep[1:]):
            m = (u0 + u1) / 2
            y = top(m)
            y = self.foot + round((y + 0.22 * (h01(tag, 'y', round(m, 2)) - 0.5) - self.foot) / 0.075) * 0.075          # courses of brick
            bot = None
            for h0, h1, sill, spring in holes:
                if h0 < m < h1:
                    r = (h1 - h0) / 2
                    arc = lambda u: spring + 0.62 * math.sqrt(max(0.0, r * r - (u - (h0 + h1) / 2) ** 2))
                    bot = (sill, arc(u0), arc(u1))
            rows.append((u0, u1, y, bot))
        for k, (u0, u1, y, bot) in enumerate(rows):
            c = self.a + self.u * (u0 + u1) / 2
            if mine and not mine(*at(*c)):
                continue
            left = rows[k - 1][2] if k else None
            right = rows[k + 1][2] if k + 1 < len(rows) else None
            self._column(u0, u1, y, bot, left, right, k == 0, k + 1 == len(rows), rows[k - 1][3] if k else None, rows[k + 1][3] if k + 1 < len(rows) else None)

    def P(self, u, o, y):
        x, z = at(*(self.a + self.u * u + self.n * o))
        return (x, y - DATUM, z)

    def _tint(self, *k):
        """Old brick: redder and paler patches, green where it is wet."""
        a, b = h01(self.tag, *k), h01(self.tag, 'w', *k)
        c = np.array(self.skin) * (1 - 0.45 * a) + np.array(PALE) * 0.45 * a
        return tuple(c * (0.78 + 0.34 * b))

    def _poly(self, pts, n, mat, tint):
        p = [q for k, q in enumerate(pts) if np.abs(np.subtract(q, pts[k - 1])).max() > 1e-4]
        if len(p) < 3:
            return
        w = np.array(n)
        g = np.array((*(T * w[0] + S * w[1]),))
        g = np.array((g[0], w[2], g[1]))
        f = np.cross(np.subtract(p[1], p[0]), np.subtract(p[2], p[0]))
        self.sh.quad(p if f @ g >= 0 else p[::-1], mat, tint)

    def _bands(self, y0, y1):
        """The wall is stone to `low`, brick over it, moss on its edge."""
        out = []
        for a, b, mat, tint in ((-99, LOW + 0.18, CONCRETE, (0.10, 0.105, 0.075)), (LOW + 0.18, self.low, CONCRETE, None), (self.low, 999, BRICK, None)):
            lo, hi = max(y0, a), min(y1, b)
            if hi - lo > 1e-3:
                out.append((lo, hi, mat, tint))
        return out

    def _patches(self, y0, y1, u, o):
        """The bands in pieces of 0.2 to 0.5 m, each with its own tone: washed out below, sooty and green in spots."""
        out = []
        for a, b, mat, tint in self._bands(y0, y1):
            cuts, y = [a], a
            while tint is None and y < b - 0.3:
                y += 0.2 + 0.3 * h01(self.tag, u, o, round(y, 2))
                if b - y > 0.12:
                    cuts.append(y)
            cuts.append(b)
            for c, d in zip(cuts, cuts[1:]):
                m = (c + d) / 2
                soft = 0.5 + 0.25 * math.sin(u * 1.3 + m * 2.1 + 6 * h01(self.tag, o)) + 0.25 * math.sin(u * 0.6 - m * 3.3)
                r = h01(self.tag, u, o, round(c, 2))
                base = np.array(self.skin if mat == BRICK else STONE)
                other = np.array(PALE if mat == BRICK else (0.17, 0.17, 0.115))
                q = base * (1 - 0.5 * soft) + other * 0.5 * soft
                out.append((c, d, mat, tint or tuple(q * (0.80 + 0.12 * soft + 0.22 * r) * (1 - 0.25 * max(0.0, 1 - (m - LOW) / 0.8)))))
        return out

    def _column(self, u0, u1, y, bot, left, right, first, last, hl, hr):
        d, sill = self.d, self.foot
        nn = (*(self.n * math.copysign(1, d)), 0.0)
        parts = [(self.foot, None, None)] if bot is None else [(self.foot, bot[0], 'sill'), (None, y, 'arch')]
        for lo, hi, kind in parts:
            y0 = lo if kind != 'arch' else min(bot[1], bot[2])
            y1 = y if kind != 'sill' else bot[0]
            for o, sg in ((0.0, -1), (d, 1)):
                f = tuple(sg * q for q in nn)
                for a, b, mat, tint in self._patches(y0, y1, round(u0, 2), o):
                    pts = [self.P(u0, o, a), self.P(u1, o, a), self.P(u1, o, b), self.P(u0, o, b)]
                    if kind == 'arch' and a < max(bot[1], bot[2]):
                        lo0, lo1 = max(a, min(b, bot[1])), max(a, min(b, bot[2]))
                        pts = [self.P(u0, o, lo0), self.P(u1, o, lo1), self.P(u1, o, b), self.P(u0, o, b)]
                    self._poly(pts, f, mat, tint)
            top_mat = BRICK if y1 > self.low else CONCRETE
            wet = h01(self.tag, 'm', round(u0 * 1.3))
            if kind != 'sill' or y1 > LOW:
                self._poly([self.P(u0, 0, y1), self.P(u1, 0, y1), self.P(u1, d, y1), self.P(u0, d, y1)], (0, 0, 1), top_mat, MOSS if wet < 0.55 else self._tint('t', round(u0, 2)))
            if kind == 'arch':
                self._poly([self.P(u0, 0, bot[1]), self.P(u1, 0, bot[2]), self.P(u1, d, bot[2]), self.P(u0, d, bot[1])], (0, 0, -1), BRICK, (0.26, 0.14, 0.09))
        for u, other, sg, end, hole in ((u0, left, -1, first, hl), (u1, right, 1, last, hr)):
            n = (*(sg * self.u), 0.0)
            y0 = self.foot if end else other
            if y0 is not None and y0 < y - 1e-3:
                for a, b, mat, tint in self._bands(y0, y):
                    self._poly([self.P(u, 0, a), self.P(u, d, a), self.P(u, d, b), self.P(u, 0, b)], n, mat, tint or (self._tint('e', round(u, 2)) if mat == BRICK else STONE))
            if hole is not None and bot is None:                          # the jamb
                for a, b, mat, tint in self._bands(hole[0], hole[1] if sg > 0 else hole[2]):
                    self._poly([self.P(u, 0, a), self.P(u, d, a), self.P(u, d, b), self.P(u, 0, b)], n, mat, tint or (self._tint('j', round(u, 2)) if mat == BRICK else STONE))


def _bar(sh, p, q, r, mat, tint, n=6):
    a, b = ((*at(*v[:2]),) for v in (p, q))
    sh.rod((a[0], p[2] - DATUM, a[1]), (b[0], q[2] - DATUM, b[1]), r, mat, tint, n=n)


def _beam(sh, p, q, h=0.20, w=0.10, tint=(0.62, 0.40, 0.28)):
    """A rusty I beam from p to q (t, s, height of its top)."""
    a, b = (np.array((*at(*v[:2]), v[2] - DATUM)) for v in (p, q))
    u = (b - a)[:2] / np.hypot(*(b - a)[:2])
    n = np.array((-u[1], u[0]))
    P = lambda e, o, y: (*(e[:2] + n * o)[:1], e[2] + y, *(e[:2] + n * o)[1:])
    for o0, o1, y0, y1 in ((-w / 2, w / 2, -0.014, 0.0), (-0.006, 0.006, -h + 0.014, -0.014), (-w / 2, w / 2, -h, -h + 0.014)):
        c = [P(e, o, y) for e in (a, b) for o, y in ((o0, y0), (o1, y0), (o1, y1), (o0, y1))]
        mid = np.mean(c, 0)
        for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            p4 = [c[k] for k in f]
            g = np.cross(np.subtract(p4[1], p4[0]), np.subtract(p4[2], p4[0]))
            sh.quad(p4 if g @ (np.mean(p4, 0) - mid) >= 0 else p4[::-1], RUST, tint)


def _brick(sh, x, y, z, rnd, big=1.0):
    """A loose brick, or a lump of masonry (`big`)."""
    l, w, h = 0.125 * big, 0.06 * big, 0.0375 * big
    R = np.linalg.qr(np.eye(3) + 0.9 * rnd.normal(size=(3, 3)) * (0.6, 0.35, 0.6))[0]
    a = rnd.uniform(0, 6.28)
    Q = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]]) @ (R if rnd.random() < 0.6 else np.eye(3))
    if np.linalg.det(Q) < 0:
        Q[:, 1] *= -1
    c = [Q @ (sx * l * (1 if big < 2 else rnd.uniform(0.75, 1.1)), sy * h, sz * w) + (x, y, z) for sx, sy, sz in ((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1), (-1, 1, -1), (1, 1, -1), (1, 1, 1), (-1, 1, 1))]
    k = rnd.uniform(0.7, 1.15)
    tint = tuple(np.array(RED if rnd.random() < 0.65 else PALE) * k)
    for f in ((4, 7, 6, 5), (0, 1, 2, 3), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
        p = [c[q] for q in f]
        n = np.cross(np.subtract(p[1], p[0]), np.subtract(p[2], p[0]))
        sh.quad(p if n @ (np.mean(p, 0) - (x, y, z)) >= 0 else p[::-1], BRICK, tint)


def _in(ring, x, z):
    hit = False
    for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]):
        if (b > z) != (d > z) and x < a + (z - b) / (d - b) * (c - a):
            hit = not hit
    return hit


HEAPS = (([(773, -795), (778, -793), (783, -788), (783, -779), (779, -777), (773, -779)], 420, 12), ([(784, -782), (791, -782), (791, -776.5), (783, -776.5)], 90, 3))
FOOT = [((784.8, -801.2), (781.9, -789.0)), ((785.6, -800.6), (799.2, -797.8)), ((766.6, -759.9), (790.6, -754.6))]          # what is left of the outer walls over the ground


def build(tile, solid, deco, water, boulder):
    """All of the ruin that stands in this tile."""
    x0, z0, x1, z1 = tile.rect
    if not touches(tile.rect, 30):
        return
    mine = lambda x, z: x0 <= x < x1 and z0 <= z < z1
    wave = lambda tag, k=1.0: (lambda u: 0.16 * k * math.sin(u * 1.7 + 6 * h01(tag)) + 0.10 * k * math.sin(u * 4.1 + 6 * h01(tag, 2)))
    foot = LOW - 1.15
    w = [wave(n) for n in 'abcdefgh']
    # the direction of a wall is so that `d` goes out of the pit
    Wall(solid, (EAST + 0.7, SOUTH), (-1.2, SOUTH), -0.7, foot, lambda u: 94.62 - 0.035 * max(0, u - 5) + w[0](u) * (0.5 if u < 9 else 1.0), tag='S', mine=mine)
    span = EAST, NORTH, SOUTH
    Wall(solid, (span[0], NORTH), (span[0], SOUTH), -0.7, foot, lambda u: 94.80 + 0.4 * w[1](u), holes=[(MOUTH[0] - NORTH, MOUTH[1] - NORTH, HIGH - 0.42, HIGH + 0.55)], tag='E', mine=mine)
    Wall(solid, (8.65, NORTH), (EAST + 0.7, NORTH), -0.7, foot, lambda u: 94.86 + 0.5 * w[2](u), tag='N', mine=mine)
    Wall(solid, (8.65, NORTH), (8.65, SOUTH), -0.7, foot, lambda u: (93.95 if u < 1.9 else 94.68) + w[3](u) * 0.7, holes=[(4.7, 6.5, LOW - 0.9, LOW + 0.55)], tag='W1', mine=mine)
    Wall(solid, (12.75, NORTH), (12.75, SOUTH), -0.7, foot, lambda u: 95.15 + w[4](u) * 0.6, holes=[(4.8, 6.6, LOW - 0.9, LOW + 0.55), (1.0, 1.9, 92.0, 93.55)], tag='W2', mine=mine)
    Wall(solid, (9.35, 2.2), (12.75, 2.2), 0.5, foot, lambda u: 94.30 + w[5](u) * 0.7, holes=[(1.0, 2.3, LOW - 0.9, LOW + 0.45)], tag='B', mine=mine)
    Wall(solid, (13.45, 2.25), (14.95 , 2.25), 0.45, foot, lambda u: 94.0 - 0.55 * u + w[6](u) * 0.6, tag='C', mine=mine)
    # the west end is broken: two stumps with the bed of the stream between them
    Wall(solid, (-0.35, 0.4), (-0.35, 2.35), -0.7, foot, lambda u: 93.35 + w[7](u) * 0.8 - 0.35 * max(0, u - 1.3), tag='W0a', mine=mine, skin=PALE)
    Wall(solid, (-0.35, 4.9), (-0.35, SOUTH), -0.7, foot, lambda u: 92.75 + 0.7 * u, tag='W0b', mine=mine, skin=PALE)
    # the piers of the floor in the open chamber
    Wall(solid, (2.6, 3.1), (2.6, SOUTH), -0.5, foot, lambda u: 92.75 + 0.16 * u + w[1](u) * 0.8, tag='P1', mine=mine, low=92.4)
    Wall(solid, (4.75, 4.2), (4.75, SOUTH), -0.5, foot, lambda u: 92.85 + 0.12 * u + w[2](u) * 0.8, tag='P2', mine=mine, low=92.4)
    on = lambda t, s: mine(*at(t, s))
    if on(15, 2):                                    # the iron of the floor that lay over the chamber at the road
        _beam(solid, (13.3, 0.4, 94.72), (17.2, 0.4, 94.66))
        _beam(solid, (13.2, 2.9, 94.55), (17.2, 3.1, 93.35))
        _beam(solid, (13.3, 5.7, 94.70), (17.2, 5.7, 94.62))
    if on(11, 1):
        _beam(solid, (9.2, 0.6, 94.0), (12.9, 0.5, 94.62))
        _bar(solid, (9.3, 4.7, 93.9), (12.9, 4.4, 94.1), 0.055, RUST, (0.60, 0.36, 0.24), 8)              # a shaft
        _bar(deco, (10.4, 5.4, 91.0), (11.5, 4.9, 93.9), 0.02, RUST, (0.55, 0.32, 0.22))
        _wheel(solid, 10.9, 4.55, 94.0, 0.62, (0.58, 0.36, 0.25))
    if on(3, 5):
        _beam(solid, (5.9, 3.2, 91.75), (8.75, 5.2, 93.4))
        _bar(deco, (1.2, 2.6, 91.3), (2.2, 4.2, 92.9), 0.03, RUST, (0.55, 0.32, 0.22))
        for k in range(3):                                       # boards that fell in
            a = (6.2 + 0.5 * k, 2.6 + 0.3 * k, 91.65 - 0.1 * k)
            _board(solid, a, (a[0] + 1.6, a[1] + 1.9 - 0.4 * k, a[2] + 0.35 * k - 0.25))
    fall(solid, water, deco, boulder, on)
    fieldstones(solid, mine)
    rnd = np.random.default_rng(1936 + int(x0) * 7 + int(z0))
    # stones and masonry at the foot of the bank and under the fall
    for k in range(150):
        t, s = rnd.uniform(0.2, 8.4), 0.0
        s = _edge(t) + rnd.normal(-0.7, 1.3)
        if not (-1.8 < s < 5.6) or not on(t, s):
            continue
        x, z = at(t, s)
        y = float(tile.height(np.array([x]), np.array([z]))[0])
        if rnd.random() < 0.16:
            boulder(solid, x, y + 0.03, z, rnd.uniform(0.12, 0.34), rnd)
        else:
            _brick(solid if rnd.random() < 0.2 else deco, x, y + 0.03, z, rnd, rnd.choice((1.0, 1.0, 1.0, 1.7, 3.2)))
    for ring, n, lumps in HEAPS:
        xs, zs = zip(*ring)
        for k in range(n):
            x, z = rnd.uniform(min(xs), max(xs)), rnd.uniform(min(zs), max(zs))
            if not _in(ring, x, z) or not mine(x, z) or pit(np.array([(x, z)]))[0]:
                continue
            y = float(tile.height(np.array([x]), np.array([z]))[0])
            if not math.isfinite(y):
                continue
            _brick(deco if k >= lumps else solid, x, y + (0.02 if k >= lumps else 0.06), z, rnd, 1.0 if k >= lumps else rnd.uniform(3, 6))
    for k, (a, b) in enumerate(FOOT):
        _stub(solid, tile, a, b, mine, f'F{k}')
    # the brick of the houses: its picture is 1.56 x 1.39 m, the tones above are the colours that one sees
    import detail_street as ds
    mean = np.array(ds.mean_of(BRICK))
    for sh in (solid, deco):
        g = sh.by.get(BRICK)
        if g:
            g['uv'] = [(u / 1.56, v / 1.386) for u, v in g['uv']]
            g['col'] = np.clip(np.array(g['col']) / mean, 0, 1).tolist()


def fieldstones(sh, mine):
    """The stones in the faces of the lower walls: (start, end, the side that one sees)."""
    rnd = np.random.default_rng(55)
    for (t0, s0), (t1, s1), n, top, holes in FACES:
        L = math.hypot(t1 - t0, s1 - s0)
        u = np.array((t1 - t0, s1 - s0)) / L
        rows = int((top - LOW) / 0.30)
        for r in range(rows):
            a = 0.1 + 0.2 * (r % 2)
            while a < L - 0.1:
                w = rnd.uniform(0.13, 0.22)
                p = np.array((t0, s0)) + u * (a + w)
                y = LOW + 0.08 + 0.30 * r + rnd.normal(0, 0.03)
                if not any(h0 - 0.12 < a + w < h1 + 0.12 for h0, h1 in holes) and rnd.random() < 0.8:
                    x, z = at(*p)
                    if mine(x, z):
                        _stone(sh, x, y - DATUM, z, w, u, n, rnd)
                a += 2 * w + rnd.uniform(0.02, 0.10)


# (from, to, the free side, the top of the stone, the openings along it)
FACES = (((-1.2, SOUTH), (8.65, SOUTH), (0, -1), 93.1, ()), ((9.35, SOUTH), (12.75, SOUTH), (0, -1), 93.1, ()), ((13.45, SOUTH), (EAST, SOUTH), (0, -1), 93.1, ()),
         ((EAST, NORTH), (EAST, SOUTH), (-1, 0), 93.1, ((5.0, 6.6),)), ((9.35, NORTH), (12.75, NORTH), (0, 1), 93.1, ()), ((13.45, NORTH), (EAST, NORTH), (0, 1), 93.1, ()),
         ((8.65, 1.0), (8.65, SOUTH), (-1, 0), 93.1, ((2.2, 4.0),)), ((9.35, NORTH), (9.35, SOUTH), (1, 0), 93.1, ((4.7, 6.5), (3.7, 4.2))),
         ((12.75, NORTH), (12.75, SOUTH), (-1, 0), 93.1, ((4.8, 6.6), (1.0, 1.9), (3.7, 4.2))), ((13.45, NORTH), (13.45, SOUTH), (1, 0), 93.1, ((4.8, 6.6), (1.0, 1.9), (3.75, 4.2))))


def _stone(sh, x, y, z, w, u, n, rnd):
    """A field stone in the mortar: a flat dome of 9 faces on the face of the wall."""
    U, N = T * u[0] + S * u[1], T * n[0] + S * n[1]
    h, d = rnd.uniform(0.10, 0.145), rnd.uniform(0.035, 0.08)
    ring = []
    for k in range(7):
        a = 2 * math.pi * (k + rnd.uniform(-0.25, 0.25)) / 7
        ring.append((math.cos(a) * w * rnd.uniform(0.85, 1.05), math.sin(a) * h * rnd.uniform(0.85, 1.05)))
    P = lambda a, b, o: (x + U[0] * a + N[0] * o, y + b, z + U[1] * a + N[1] * o)
    v = rnd.uniform(0.6, 1.25)
    tint = tuple(np.array(((0.27, 0.25, 0.22), (0.30, 0.215, 0.18), (0.20, 0.205, 0.20), (0.33, 0.31, 0.27))[rnd.integers(4)]) * v)
    top = [(a * 0.62, b * 0.62) for a, b in ring]
    g = np.array((N[0], 0, N[1]))
    for pts in [[P(*ring[k], -0.01), P(*ring[(k + 1) % 7], -0.01), P(*top[(k + 1) % 7], d), P(*top[k], d)] for k in range(7)] + [[P(*q, d) for q in top]]:
        nr = np.cross(np.subtract(pts[1], pts[0]), np.subtract(pts[2], pts[0]))
        sh.quad(pts if nr @ g >= 0 else pts[::-1], CONCRETE, tint)


def _wheel(sh, t, s, y, r, tint):
    """A belt pulley on the shaft, half of it is broken off."""
    x, z = at(t, s)
    for k in range(13):
        a0, a1 = (2 * math.pi * (k + q) / 18 for q in (0, 1))
        for r0, r1, w in ((r - 0.02, r, 0.09),):
            c = []
            for a in (a0, a1):
                for q in (r0, r1):
                    for o in (-w, w):
                        d = S * math.cos(a) * q + T * o
                        c.append((x + d[0], y - DATUM + math.sin(a) * q, z + d[1]))
            mid = np.mean(c, 0)
            for f in ((0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)):
                p = [c[q] for q in f]
                n = np.cross(np.subtract(p[1], p[0]), np.subtract(p[2], p[0]))
                sh.quad(p if n @ (np.mean(p, 0) - mid) >= 0 else p[::-1], RUST, tint)
        if k % 3 == 0:
            p = (x + S[0] * math.cos(a0) * r, y - DATUM + math.sin(a0) * r, z + S[1] * math.cos(a0) * r)
            sh.rod((x, y - DATUM, z), p, 0.022, RUST, tint, n=5, cap=False)


def _board(sh, p, q, w=0.09, h=0.022):
    a, b = (np.array((*at(*v[:2]), v[2] - DATUM)) for v in (p, q))
    u = (b - a)[:2] / np.hypot(*(b - a)[:2])
    n = np.array((-u[1], u[0])) * w
    c = [(e[0] + n[0] * o, e[2] + y, e[1] + n[1] * o) for e in (a, b) for o, y in ((-1, -h), (1, -h), (1, h), (-1, h))]
    mid = np.mean(c, 0)
    for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        p4 = [c[k] for k in f]
        g = np.cross(np.subtract(p4[1], p4[0]), np.subtract(p4[2], p4[0]))
        sh.quad(p4 if g @ (np.mean(p4, 0) - mid) >= 0 else p4[::-1], WOOD, (0.36, 0.32, 0.26))


def _stub(sh, tile, a, b, mine, tag):
    """What is left of an outer wall: 0.1 to 0.5 m over the ground, with gaps."""
    a, b = np.array(a), np.array(b)
    L = float(np.hypot(*(b - a)))
    u = (b - a) / L
    n = np.array((-u[1], u[0])) * 0.3
    k, s = 0, 0.0
    while s < L:
        ln = 0.5 + 0.7 * h01(tag, k)
        e = min(L, s + ln)
        m = a + u * (s + e) / 2
        up = 0.10 + 0.42 * h01(tag, 'h', k // 2)
        if h01(tag, 'gap', k // 3) > 0.28 and mine(*m) and e - s > 0.2:
            c = [a + u * q + n * o for q in (s, e) for o in (-1, 1)]
            y = [float(tile.height(np.array([p[0]]), np.array([p[1]]))[0]) for p in c]
            if all(map(math.isfinite, y)):
                lo, hi = min(y) - 0.35, max(y) + up
                q = [(p[0], h, p[1]) for h in (lo, hi) for p in c]
                mid = np.mean(q, 0)
                tint = tuple(np.array(RED if h01(tag, 'c', k) < 0.6 else OLD) * (0.8 + 0.3 * h01(tag, 'v', k)))
                mat = BRICK if h01(tag, 'c', k) < 0.6 else CONCRETE
                for f in ((0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5), (4, 5, 7, 6)):
                    p4 = [q[v] for v in f]
                    g = np.cross(np.subtract(p4[1], p4[0]), np.subtract(p4[2], p4[0]))
                    sh.quad(p4 if g @ (np.mean(p4, 0) - mid) >= 0 else p4[::-1], mat, MOSS if f == (4, 5, 7, 6) and h01(tag, 'm', k) < 0.6 else tint)
        s, k = e + 0.003, k + 1


def fall(solid, water, deco, boulder, on):
    """The water leaves the culvert in the east wall and falls 1.2 m into the chamber, over a sill and some stones."""
    if not on(EAST - 0.6, 4.3):
        return
    import detail_water as dw
    c, half = (MOUTH[0] + MOUTH[1]) / 2, (MOUTH[1] - MOUTH[0]) / 2 - 0.02
    # the sheet: a parabola from the sill to the pool
    drop = HIGH - LOW
    n = 7
    prof = [(EAST - 0.62 * (k / n), HIGH - 0.01 - (drop - 0.03) * (k / n) ** 2 - 0.0) for k in range(n + 1)]
    for (t0, y0), (t1, y1) in zip(prof, prof[1:]):
        for j in range(4):
            s0, s1 = (c - half + 2 * half * (j + q) / 4 for q in (0, 1))
            wob = lambda s, t: 0.05 * math.sin(s * 9 + t * 5)
            pts = [(*(at(t, s)[:1]), y - DATUM, *(at(t, s)[1:])) for t, s, y in ((t0 - wob(s0, 0) * (EAST - t0), s0, y0), (t0 - wob(s1, 0) * (EAST - t0), s1, y0),
                                                                                  (t1 - wob(s1, 0) * (EAST - t1), s1, y1), (t1 - wob(s0, 0) * (EAST - t1), s0, y1))]
            nr = np.cross(np.subtract(pts[1], pts[0]), np.subtract(pts[2], pts[0]))
            if nr[1] < 0 or (abs(nr[1]) < 1e-9 and nr @ (-T[0], 0, -T[1]) < 0):
                pts = pts[::-1]
            v = -T * 0.95
            water.quad(pts, dw.WATER, (0.03, 0.5 + v[0] / 2, 0.5 + v[1] / 2), uv=[(p[0], p[2]) for p in pts])
    rnd = np.random.default_rng(92)
    for k in range(11):                                         # what the water breaks on
        t, s = EAST - rnd.uniform(0.5, 1.9), c + rnd.normal(0, 0.8)
        if NORTH < s < SOUTH - 0.3:
            x, z = at(t, s)
            boulder(solid, x, LOW - DATUM - rnd.uniform(0.02, 0.22), z, rnd.uniform(0.16, 0.36), rnd)


def flow():
    """The fall for the ears and the spray: a short fast course."""
    p = [(*at(EAST - 0.2, 4.3), HIGH - DATUM, 2.4), (*at(EAST - 1.6, 4.3), LOW - DATUM, 2.4)]
    return dict(kind='stream', name=None, p=[round(float(v), 2) for q in p for v in q])


# ----------------------------------------------------------------------------- the brick store of the mill, house 7223

STORE = 7223


def roof_out(bid, out):
    """How far the roof stands out: the gables of the store rise over it."""
    return dict(out, left=-0.05, right=-0.05) if bid == STORE else out


def trim(h):
    """The brick store: pilasters, a dentil cornice, gables that rise over the roof with a shoulder at each eave, the chimney on the
    gable at the lane with the scar of its flue, rusty sheet over the yard side, a base of field stones, timber posts inside."""
    if h.bid != STORE:
        return
    import detail_tex as tex
    from detail_geo import PLINTH_OUT, ROOF_T, SIDES, Side, k16, union
    A, L, W, eave = tex.alias, h.L, h.W, h.eave
    g, d = h.geo['solid'], h.geo['deco']
    brick = [A('ex_brick_red', c) for c in ('#a47a62', '#9b6f58', '#ae866e', '#8e614c')]
    tin, rust = A('ex_metal', '#8d9496'), A('ex_roof_metal', '#7a4433')
    body = [(0.0, L, 0.0, W, -5.0, eave)]
    front, back = h.main_planes['street'], h.main_planes['back']
    under = lambda v: min(p[0] + p[2] * v for p in (front, back))
    ridge = under(W / 2)
    rnd = np.random.default_rng(STORE)

    def slab(gg, sd_u, out, v0, v1, y0, y1, mat, top=None):
        """A prism under a slope: u from sd_u to out, its lower edge y0(v), its upper edge y1(v)."""
        a, b = sorted((sd_u, out))
        q = [(v0, y0(v0)), (v1, y0(v1)), (v1, y1(v1)), (v0, y1(v0))]
        gg.poly([(b, *p) for p in q], mat, (1, 0, 0))
        gg.poly([(a, *p) for p in q], mat, (-1, 0, 0))
        gg.poly([(a, *q[3]), (b, *q[3]), (b, *q[2]), (a, *q[2])], top or mat, (0, 0, 1))
        gg.poly([(a, *q[0]), (b, *q[0]), (b, *q[1]), (a, *q[1])], mat, (0, 0, -1))
        gg.poly([(a, *q[0]), (b, *q[0]), (b, *q[3]), (a, *q[3])], mat, (0, -1, 0))
        gg.poly([(a, *q[1]), (b, *q[1]), (b, *q[2]), (a, *q[2])], mat, (0, 1, 0))

    g.keep = 1
    # the gables over the roof, a cover of sheet on them
    for u, out in ((0.40, -0.05), (L - 0.40, L + 0.05)):
        for v0, v1 in ((-0.02, W / 2), (W / 2, W + 0.02)):
            slab(g, u, out, v0, v1, lambda v: under(v) - 0.16, lambda v: under(v) + ROOF_T + 0.30, brick[0])
            s = 0.065 if out > u else -0.065
            slab(d, u - s, out + s, v0, v1, lambda v: under(v) + ROOF_T + 0.31, lambda v: under(v) + ROOF_T + 0.335, tin)
        a, b = sorted((u, out))
        # the shoulders: a pier on three corbels at each eave
        for v, s in ((0.0, -1), (W, 1)):
            f = lambda o0, o1: tuple(sorted((v + s * o0, v + s * o1)))
            e = c = 0.04
            top = eave + 0.78
            bx = [(a - c, b + e, *f(-0.30, 0.44), eave - 0.18, top, brick[0]), (a - c - 0.04, b + e + 0.04, *f(-0.34, 0.50), top - 0.24, top - 0.10, brick[2]), (a - c - 0.05, b + e + 0.05, *f(-0.35, 0.51), top, top + 0.035, tin)]
            bx += [(a - c, b + e, *f(-0.02, o), eave - 0.18 - 0.09 * (k + 1), eave - 0.18 - 0.09 * k, brick[k % 3]) for k, o in enumerate((0.34, 0.24, 0.14))]
            union(g, bx, body)
    # the chimney on the gable at the lane
    cy = ridge + ROOF_T
    m = W / 2
    top = cy + 1.75
    bx = [(L - 0.60, L + 0.10, m - 0.33, m + 0.33, ridge - 0.35, top, brick[0]), (L - 0.66, L + 0.16, m - 0.39, m + 0.39, cy + 0.40, cy + 0.50, brick[2]),
          (L - 0.66, L + 0.16, m - 0.39, m + 0.39, top - 0.36, top - 0.24, brick[2]), (L - 0.70, L + 0.20, m - 0.43, m + 0.43, top - 0.12, top, brick[1]), (L - 0.62, L + 0.12, m - 0.35, m + 0.35, top, top + 0.05, A('ex_concrete', '#4a4744'))]
    union(g, bx, [(0.0, L, 0.0, W, -5.0, ridge - 0.35)])
    # pilasters and the cornice: on the street and the yard side, and the band at the height of the eaves on the gables
    lay = {n: Side(n, h.rect) for n in SIDES}
    for n, sd in lay.items():
        long = n in ('street', 'back')
        at_ = [sd.lo + 0.24, *(sd.lo + sd.len * k / 4 for k in (1, 2, 3)), sd.hi - 0.24] if long else [sd.lo + 0.24, sd.lo + sd.len / 2, sd.hi - 0.24]
        free = [q for q in h.holes if q['side'] == n]
        rows = []
        for k, a in enumerate(at_):
            w = 0.24 if k in (0, len(at_) - 1) else 0.17
            y0 = 4.55 if n == 'right' and k == 1 else 0.06
            y1 = eave - 0.42 if long or k != 1 else under(m) - 0.2 if n == 'right' else eave - 0.42
            if any(q['a0'] < a + w and q['a1'] > a - w and q['y1'] > y0 and q['y0'] < y1 for q in free):
                continue
            rows.append((a, w, y0, y1))
            sd.box(g, a - w, a + w, -0.10, 0, y0, y1, brick[k % 2], skip=('in',))
        y = eave - (0.42 if long else 0.40)
        hi = eave - 0.10 if long else eave - 0.12
        lo0, hi0 = (sd.lo + 0.02, sd.hi - 0.02)
        for k, (o, a, b) in enumerate(((0.10, y, y + 0.08), (0.17, y + 0.20, hi))):
            if long:
                a0, a1 = lo0 + 0.0, hi0
            else:
                a0, a1 = lo0, hi0
            sd.box(g, a0, a1, -o - 0.004 * k, 0, a, b, brick[2 if k else 1], skip=('in',))
        x = lo0 + 0.10
        while x < hi0 - 0.2:
            sd.box(d, x, x + 0.115, -0.135, 0, y + 0.081, y + 0.199, brick[int(rnd.integers(4))], skip=('in',))
            x += 0.235
    # the scar of the flue under the chimney: bricks were broken out
    sd = lay['right']
    y = 0.15
    while y < 4.5:
        w = 0.17 + 0.09 * rnd.random()
        c = m + rnd.normal(0, 0.02)
        sd.box(d, c - w, c + w, -0.012 - 0.05 * rnd.random(), 0, y, y + 0.074, A('ex_brick_red', ('#c09c88', '#84594a', '#c9b0a2', '#97705f')[int(rnd.integers(4))]), skip=('in',))
        y += 0.15 if rnd.random() < 0.7 else 0.075
    # the rusty sheet over the slate on the yard side, with its seams
    c0, c1, u0, u1 = back[0], back[2], 0.29 * L, L - 0.42
    y = lambda v: c0 + c1 * v + ROOF_T
    v0, v1 = W / 2 + 0.05, W + 0.43
    tones = [A('ex_roof_metal', c) for c in ('#7a4433', '#84503b', '#6d3d30', '#8a5a44')]
    x = u0
    while x < u1 - 0.05:
        e = min(u1, x + 0.62)
        t = tones[int(rnd.integers(4))]
        g.poly([(x, v0, y(v0) + 0.03), (e, v0, y(v0) + 0.03), (e, v1, y(v1) + 0.03), (x, v1, y(v1) + 0.03)], t, (0, 0, 1))
        g.poly([(x, v1, y(v1) - 0.03), (e, v1, y(v1) - 0.03), (e, v1, y(v1) + 0.03), (x, v1, y(v1) + 0.03)], t, (0, 1, 0))
        if x > u0:
            for a, b, n in ((x - 0.012, x - 0.012, (-1, 0, 0)), (x + 0.012, x + 0.012, (1, 0, 0))):
                d.poly([(a, v0, y(v0) + 0.03), (a, v1, y(v1) + 0.03), (a, v1, y(v1) + 0.065), (a, v0, y(v0) + 0.065)], tones[2], n)
            d.poly([(x - 0.012, v0, y(v0) + 0.065), (x + 0.012, v0, y(v0) + 0.065), (x + 0.012, v1, y(v1) + 0.065), (x - 0.012, v1, y(v1) + 0.065)], tones[2], (0, 0, 1))
        x = e
    for u, n in ((u0, (-1, 0, 0)), (u1, (1, 0, 0))):
        g.poly([(u, v0, y(v0) - 0.02), (u, v1, y(v1) - 0.02), (u, v1, y(v1) + 0.03), (u, v0, y(v0) + 0.03)], rust, n)
    g.keep = 0
    # the windows are boarded up
    plank = [A('ex_boards_v', c) for c in ('#3b302a', '#463a31', '#332a26')]
    slots = [(lay[q['side']], q['a0'], q['a1'], q['y0'], q['y1'], 0.05) for q in h.holes if q['kind'] == 'win' and q['side'] in lay]
    for f in h.spec['facades']:
        for w in f['win']:
            if w['floor'] >= h.storeys:
                a, y = lay[f['side']].at(w['u']), h.storeys * h.sh + w['sill']
                slots.append((lay[f['side']], a - w['w'] / 2 - 0.02, a + w['w'] / 2 + 0.02, y - 0.02, y + w['h'] + 0.02, -0.075))
    for sd, a0, a1, y0, y1, dep in slots:
        n = max(2, round((a1 - a0) / 0.17))
        for k in range(n):
            x0, x1 = (a0 + (a1 - a0) * (k + q) / n for q in (0.03, 0.97))
            lift = 0.012 * rnd.random()
            sd.box(d, x0, x1, dep - lift - 0.022, dep - lift, y0 + 0.02 * rnd.random(), y1 - 0.03 * rnd.random(), plank[int(rnd.integers(3))])
    # the base of field stones
    for n in ('right',):
        sd = lay[n]
        a, n_ = sd.lo + 0.1, 0
        while a < sd.hi - 0.2:
            w = rnd.uniform(0.14, 0.27)
            gy = h.ground_at(*sd.P(a + w, -0.1, 0)[:2])
            for row, y in enumerate(np.arange(gy + 0.02, -0.02, 0.24)):
                if not any(q[0] < a + 2 * w and a < q[1] for q in h._door_ways(sd)):
                    _base_stone(d, sd, a + w, min(y + 0.1, -0.09), w, PLINTH_OUT, A, rnd, (3 * row + n_) % 8)
            a, n_ = a + 2 * w + rnd.uniform(0.01, 0.06), n_ + 1
    _lean_to(h, A, k16, slab, rnd)
    _timber(h, A, k16, rnd)


def _base_stone(d, sd, a, y, w, out, A, rnd, step):
    c = A('ex_plinth', ('#8b857b', '#9a8f80', '#7b7a76', '#a39c8f')[int(rnd.integers(4))])
    ht, dep = rnd.uniform(0.09, 0.115), 0.018 + 0.0045 * step
    ring = [(a + math.cos(2 * math.pi * (k + rnd.uniform(-0.2, 0.2)) / 7) * w * 0.97, y + math.sin(2 * math.pi * k / 7) * ht) for k in range(7)]
    top = [(a + (p - a) * 0.65, y + (q - y) * 0.65) for p, q in ring]
    for k in range(7):
        e = (k + 1) % 7
        mid = ((ring[k][0] + ring[e][0]) / 2 - a, (ring[k][1] + ring[e][1]) / 2 - y)
        n = np.array(sd.P(a + mid[0], -out - w, y + mid[1])) - np.array(sd.P(a, -out, y))
        pts = [np.array(q, float) for q in (sd.P(ring[k][0], -out + 0.004, ring[k][1]), sd.P(ring[e][0], -out + 0.004, ring[e][1]), sd.P(top[e][0], -out - dep, top[e][1]), sd.P(top[k][0], -out - dep, top[k][1]))]
        x = (pts[1] - pts[0]) / np.linalg.norm(pts[1] - pts[0])
        z = pts[3] - pts[0] - x * ((pts[3] - pts[0]) @ x)
        z /= np.linalg.norm(z)
        d.poly([tuple(q) for q in pts], c, tuple(n), [(float((q - pts[0]) @ x) / 2.5, float((q - pts[0]) @ z) / 2.5) for q in pts])
    d.poly([sd.P(p, -out - dep, q) for p, q in top], c, sd.n, [(p / 2.5, q / 2.5) for p, q in top])


def _timber(h, A, k16, rnd):
    """Posts and beams in the large rooms."""
    if not h.plan:
        return
    wood = A('in_wood_dark', '#5a4330')
    for fl in h.plan.floors:
        for i, r in enumerate(fl.rooms):
            if (r.u1 - r.u0) * (r.v1 - r.v0) < 80:
                continue
            q = h.rooms[h.rid[(fl.level, i)]]
            y0, top = q['y'], q['y'] + q['h']
            g = h.chunks[r.chunk]['solid']
            v = (r.v0 + r.v1) / 2
            k16.box(g, r.u0, r.u1, v - 0.12, v + 0.12, top - 0.30, top - 0.002, wood, skip=())
            n = max(1, round((r.u1 - r.u0) / 3.9) - 1)
            for k in range(n):
                u = r.u0 + (r.u1 - r.u0) * (k + 1) / (n + 1)
                k16.box(g, u - 0.12, u + 0.12, v - 0.115, v + 0.115, y0 - 0.002, top - 0.30, wood, skip=())
                for s in (-1, 1):
                    k16.beam(g, (u + s * 0.10, v, top - 1.05), (u + s * 0.80, v, top - 0.28), 0.12, 0.12, wood)


def _lean_to(h, A, k16, slab, rnd):
    """The silicate lean-to along the yard side and the shed of corrugated sheet at its end by the lane. The cadastre has it as a
    part of the building 7174. Nobody enters them."""
    g, d, L, W = h.geo['solid'], h.geo['deco'], h.L, h.W
    wall, slate = A('ex_brick_silicate', '#b0a596'), A('ex_roof_slate', '#7d807e')
    old = [A('ex_plaster_worn', c) for c in ('#a89a88', '#b3a694', '#998b7a')]
    dark, trim, beam = A('ex_metal', '#17181a'), A('ex_trim', '#cfcabd'), A('ex_boards_v', '#3d352d')
    u0, u1, v1, y0, y1 = 9.6, L - 0.55, W + 6.0, 4.35, 2.85
    top = lambda v: y0 + (y1 - y0) * (v - W) / (v1 - W)
    foot = lambda u, v: h.ground_at(u, v) - 0.45
    low = min(foot(u, v) for u in np.linspace(u0, u1, 9) for v in (W + 1, v1 + 0.2))
    # the two ends and the front to the yard; the wall of the store is their back
    for u, s in ((u0, -1), (u1, 1)):
        g.poly([(u, W, low), (u, v1, low), (u, v1, top(v1)), (u, W, top(W))], wall, (s, 0, 0))
    x, k = u0, 0
    while x < u1 - 1e-6:
        e = min(u1, x + 2.1)
        g.poly([(x, v1, low), (e, v1, low), (e, v1, top(v1)), (x, v1, top(v1))], old[k % 3], (0, 1, 0))
        x, k = e, k + 1
    k16.box(d, u0 + 0.02, u1 - 0.02, v1, v1 + 0.05, y1 - 0.24, y1 - 0.13, beam, skip=('-y',))
    slab(g, u0 - 0.15, u1 + 0.12, W + 0.004, v1 + 0.42, lambda v: top(v) + 0.012, lambda v: top(v) + 0.10, slate)
    # holes without frames, a gate that is gone, brick piers between them
    yard = lambda u: h.ground_at(u, v1 + 0.3)
    for u, w, y, ht, kind in ((12.4, 0.95, 0.95, 0.85, 'win'), (15.6, 1.7, 0.0, 2.15, 'gate'), (19.2, 1.5, 1.0, 0.95, 'hole'), (23.2, 1.7, 0.0, 2.1, 'gate'), (27.6, 1.6, 0.95, 0.95, 'hole')):
        b = yard(u) + (y or 0.02)
        k16.box(d, u - w / 2, u + w / 2, v1, v1 + 0.012, b, b + ht, dark, skip=('-y',))
        if kind == 'win':
            for a0, a1, b0, b1 in ((u - w / 2 - 0.05, u + w / 2 + 0.05, b + ht, b + ht + 0.06), (u - w / 2 - 0.05, u + w / 2 + 0.05, b - 0.06, b), (u - w / 2 - 0.05, u - w / 2, b, b + ht), (u + w / 2, u + w / 2 + 0.05, b, b + ht), (u - 0.025, u + 0.025, b, b + ht)):
                k16.box(d, a0, a1, v1, v1 + 0.04, b0, b1, trim, skip=('-y',))
        else:
            k16.box(d, u - w / 2 - 0.14, u + w / 2 + 0.14, v1, v1 + 0.03, b + ht, b + ht + 0.17, A('ex_concrete', '#8b877d'), skip=('-y',))
        if kind == 'gate':
            for q in (-1, 1):
                c = u + q * (w / 2 + 0.13)
                k16.box(d, c - 0.13, c + 0.13, v1, v1 + 0.025, b, b + ht - 0.002, A('ex_brick_red', '#8f5644'), skip=('-y',))
    # the shed: posts, sheets to the lane, a roof on beams, open to the yard
    a, b, c, e = L - 6.0, L - 0.62, v1 + 0.05, v1 + 5.6
    roof = lambda v: 2.62 - 0.06 * (v - c)
    grey = [A('ex_roof_slate', q) for q in ('#8d8f8c', '#7b7d79', '#9b9c97', '#6d6f6b')]
    for u in (a + 0.1, (a + b) / 2, b - 0.12):
        for v in (c + 0.12, (c + e) / 2, e - 0.12):
            k16.box(g, u - 0.07, u + 0.07, v - 0.07, v + 0.07, foot(u, v), roof(v) - 0.17, beam, skip=())
    for u in (a + 0.1, (a + b) / 2, b - 0.12):
        k16.beam(g, (u, c + 0.01, roof(c) - 0.085), (u, e + 0.55, roof(e + 0.55) - 0.085), 0.10, 0.15, beam)
    slab(g, a - 0.2, b + 0.25, c, e + 0.45, lambda v: roof(v), lambda v: roof(v) + 0.05, A('ex_roof_slate', '#6f716e'))
    v = c + 0.02
    while v < e - 0.1:
        q = min(e, v + 0.98)
        t = roof(q) - 0.18 - 0.05 * rnd.random()
        off = 0.012 * (int(v * 10) % 2)
        k16.box(g, b - 0.045 + off, b - 0.02 + off, v + 0.004, q - 0.004, h.ground_at(b, v) + 0.03 + 0.06 * rnd.random(), t, grey[int(rnd.integers(4))], skip=())
        v = q
    for p in ((u0, W, u1, v1), (a, v1, b, e)):
        h.annex.append(p)
