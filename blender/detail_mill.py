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

from detail_mill_store import SKY, STORE, finish, roof_out, tones, trim  # noqa: F401

DATUM = 114.494
O, T, S = np.array((780.2, -773.0)), np.array((0.974, 0.2265)), np.array((-0.2265, 0.974))
COURSE = 74
HAND = frozenset({7183})             # houses of the map that are something else: a site wagon (`wagon`)
LOW, HIGH = 91.29, 92.53            # the water in the chambers and in the mouth of the culvert
SOUTH, EAST, NORTH = 6.2, 17.0, -1.5
MOUTH = (3.5, 5.1)                  # the culvert in the east wall
BRICK, CONCRETE, RUST, WOOD = 'k16_dt_ex_brick_old', *('k16_dt_st_' + n for n in ('concrete', 'rust', 'wood'))
MOSS = (0.20, 0.23, 0.10)
RED, PALE, STONE, OLD = (0.31, 0.160, 0.100), (0.42, 0.275, 0.20), (0.20, 0.185, 0.155), (0.34, 0.325, 0.30)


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
    new = [[807.6, -764.35, hi + 0.10, 0.75, 0.6, 0.28], [804.3, -765.05, hi + 0.05, 0.8, 0.8, 0.3], row(EAST + 0.02, 4.3, hi, 0.8, 0.3), row(EAST, 4.3, lo, 0.9, 0.35),
           row(13.1, 4.25, lo, 1.1, 0.24), row(9.0, 4.15, lo, 1.1, 0.24), row(4.5, 4.0, lo - 0.01, 1.4, 0.24), row(0.0, 3.8, lo - 0.05, 1.2, 0.3)]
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
    for name, v in (('sd', sd), ('level', np.full(len(m), LOW - DATUM)), ('depth', np.where(k == 2, 0.26, 0.24)), ('half', np.full(len(m), 1.6)), ('flow', -T[None] * calm[:, None]),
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
    a = np.where(e > 0, L - 0.24 * np.clip(e / 1.3, 0, 1) + rough * np.clip(e, 0, 1), np.maximum(scan, L + 0.10 + 0.5 * np.maximum(-e - 0.4, 0)) + 0.5 * rough)
    over = _ledge(P[m], W.scan)
    over = np.where(np.isfinite(over), over, b)
    bank = np.where(t[m] < 8.4, np.where(s[m] > SOUTH, over, np.where(e > -5.5, a, scan)), over)
    # silt: shallow at the walls and in the corners, a pool under the fall, here and there a bank of mud above the water
    bank_of = lambda t0, s0, h, r: h * np.exp(-((t[m] - t0) ** 2 + (s[m] - s0) ** 2) / r)
    silt = L - 0.10 + 0.5 * rough - bank_of(15.6, 4.3, 0.40, 1.3) + bank_of(11.0, -0.6, 0.24, 1.3) + bank_of(14.4, 0.2, 0.22, 1.0) + bank_of(12.2, 5.7, 0.20, 0.5)
    y = np.where(k == 2, silt, np.where(k == 1, a, bank))
    out = np.where(k > 0, 9.0, np.maximum.reduce([t[m] - EAST - 0.7, s[m] - SOUTH - 0.7, NORTH - 0.7 - s[m]]))
    f = np.where(k > 0, 1.0, np.where(out <= 0, 1.0, np.clip(rim[m] / 0.8, 0, 1)))           # to the ground that stays
    Y[m] = b + (y - b) * f
    return Y


def silt(P):
    """The factor of the colour of the bed: pale brown-green silt in the chambers."""
    return np.where((pit(P) == 2)[:, None], np.array((2.1, 1.9, 1.35)), 1.0)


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


def build(tile, solid, deco, boulder):
    """All of the ruin that stands in this tile."""
    x0, z0, x1, z1 = tile.rect
    mine = lambda x, z: x0 <= x < x1 and z0 <= z < z1
    if (x0, z0) in ((768.0, -768.0), (512.0, -768.0)):
        wagon(solid, tile, mine)
        a_pole(solid, deco, tile, mine)
    if not touches(tile.rect, 30):
        return
    wave = lambda tag, k=1.0: (lambda u: 0.16 * k * math.sin(u * 1.7 + 6 * h01(tag)) + 0.10 * k * math.sin(u * 4.1 + 6 * h01(tag, 2)))
    foot = LOW - 1.15
    w = [wave(n) for n in 'abcdefgh']
    # the direction of a wall is so that `d` goes out of the pit
    Wall(solid, (EAST + 0.7, SOUTH), (-1.2, SOUTH), -0.7, foot, lambda u: 94.62 - 0.035 * max(0, u - 5) + w[0](u) * (0.5 if u < 9 else 1.0), tag='S', mine=mine)
    span = EAST, NORTH, SOUTH
    Wall(solid, (span[0], NORTH), (span[0], SOUTH), -0.7, foot, lambda u: 94.80 + 0.4 * w[1](u), holes=[(MOUTH[0] - NORTH, MOUTH[1] - NORTH, HIGH - 0.42, HIGH + 0.55)], tag='E', mine=mine)
    Wall(solid, (8.65, NORTH), (EAST + 0.7, NORTH), -0.7, foot, lambda u: 94.86 + 0.5 * w[2](u), tag='N', mine=mine)
    Wall(solid, (8.65, NORTH), (8.65, SOUTH), -0.7, foot, lambda u: (93.95 if u < 1.9 else 94.68) + w[3](u) * 0.7, holes=[(4.7, 6.5, LOW - 0.9, LOW + 1.32)], tag='W1', mine=mine)
    Wall(solid, (12.75, NORTH), (12.75, SOUTH), -0.7, foot, lambda u: 95.15 + w[4](u) * 0.6, holes=[(4.8, 6.6, LOW - 0.9, LOW + 1.32), (1.0, 1.9, 92.0, 93.55)], tag='W2', mine=mine)
    Wall(solid, (9.35, 2.2), (12.75, 2.2), 0.5, foot, lambda u: 94.30 + w[5](u) * 0.7, holes=[(1.0, 2.3, LOW - 0.9, LOW + 1.40)], tag='B', mine=mine)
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
    fall(solid, boulder, on)
    masonry(solid, mine)
    _drift(deco, on, np.random.default_rng(1893 + int(x0) * 7 + int(z0)))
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
    _weather(solid, deco)


def _weather(solid, deco):
    """The brick has the picture of the store (2.6 x 2.08 m). All faces of the chambers are dark, wet and green over the water, the more
    the nearer to the fall."""
    import detail_street as ds
    mean = np.array(ds.mean_of(BRICK))
    for sh in (solid, deco):
        for mat in (BRICK, CONCRETE, RUST, WOOD):
            g = sh.by.get(mat)
            if not g:
                continue
            col = np.array(g['col'], float)
            if mat == BRICK:
                g['uv'] = [(u / 2.6, v / 2.08) for u, v in g['uv']]
                col = col / mean
            V = np.array(g['V'], float)
            t, s = local(V[:, [0, 2]])
            y = V[:, 1] + DATUM - LOW
            m = (t > -1.5) & (t < EAST + 0.05) & (s > NORTH - 0.05) & (s < SOUTH + 0.05) & (y < 3.0)
            spray = np.exp(-((t - EAST) ** 2 + (s - 4.3) ** 2) / 3.2)
            climb = 0.42 + 0.22 * np.sin(t * 1.9 + s * 2.3) + 0.12 * np.sin(t * 5.3 - s * 4.1) + 1.5 * spray
            k = np.clip((y - 0.10) / np.maximum(climb, 0.12), 0, 1)
            k = k * k * (3 - 2 * k)
            green = np.clip(np.exp(-((y - 0.30) / 0.28) ** 2) * (0.55 + 0.45 * np.sin(t * 3.3 + s * 1.7)), 0, 1)
            wet = (0.34 + 0.66 * k)[:, None] * (1 + green[:, None] * np.array((-0.10, 0.22, -0.18)))
            g['col'] = np.clip(np.where(m[:, None], col * wet, col), 0, 1).tolist()


def _drift(deco, on, rnd):
    """What the stream left in the chambers: branches in the silt."""
    for t, s, a, l in ((10.2, -0.4, 0.4, 2.3), (11.6, 0.3, 2.2, 1.6), (14.6, 0.4, 1.1, 2.6), (15.7, 1.2, 2.6, 1.7), (11.9, 5.2, 0.2, 2.0), (10.4, 4.9, 2.8, 1.4), (6.8, 4.9, 0.9, 2.8), (3.8, 4.4, 2.4, 2.2), (1.2, 4.0, 0.3, 1.9), (14.2, 5.4, 0.1, 1.8)):
        if not on(t, s):
            continue
        cell = (9.4, 12.7) if 9.35 < t < 12.75 else (13.5, EAST - 0.05) if t > 13.45 else (0.2, 8.6)
        p, h, d = np.array((t, s)), LOW - 0.10, np.array((math.cos(a), math.sin(a)))
        q = p + d * l
        q = np.array((min(max(q[0], cell[0] + 0.1), cell[1] - 0.1), min(max(q[1], NORTH + 0.2), SOUTH - 0.2)))
        r = rnd.uniform(0.022, 0.045)
        mid = (p + q) / 2 + np.array((-d[1], d[0])) * rnd.normal(0, 0.12)
        tone = tuple(np.array((0.17, 0.135, 0.095)) * rnd.uniform(0.7, 1.2))
        _bar(deco, (*p, h), (*mid, h + 0.10), r, WOOD, tone, 5)
        _bar(deco, (*mid, h + 0.10), (*q, h + rnd.uniform(0.05, 0.5)), r * 0.7, WOOD, tone, 5)
        for k in range(4):
            e = p + (q - p) * rnd.uniform(0.35, 0.95)
            b = a + rnd.choice((-1, 1)) * rnd.uniform(0.4, 1.0)
            f = (min(max(e[0] + math.cos(b) * 0.6, cell[0]), cell[1]), min(max(e[1] + math.sin(b) * 0.6, NORTH + 0.1), SOUTH - 0.1))
            _bar(deco, (*e, h + 0.12), (*f, h + rnd.uniform(0.1, 0.55)), r * 0.35, WOOD, tone, 4)


def masonry(sh, mine):
    """The faces of the lower walls: field stones of 20 to 60 cm side by side, 2 cm of mortar between them, up to 7 cm of relief. Each
    stone fills one cell of a net whose corners and edges were pushed about."""
    rnd = np.random.default_rng(55)
    for (t0, s0), (t1, s1), n, top, holes in FACES:
        L = math.hypot(t1 - t0, s1 - s0)
        u = np.array((t1 - t0, s1 - s0)) / L
        lo = LOW - 0.30
        rows = max(2, round((top - lo) / 0.30))
        ys = [lo + (top - lo) * r / rows + (rnd.normal(0, 0.03) if 0 < r < rows else 0) for r in range(rows + 1)]
        bend = [(rnd.uniform(0, 6.3), rnd.uniform(0, 6.3)) for _ in ys]          # the line between two courses is one bent line for both
        level = lambda r, a: ys[r] + (0.0 if r in (0, rows) else 0.045 * math.sin(a * 5.1 + bend[r][0]) + 0.025 * math.sin(a * 11.3 + bend[r][1]))
        for r in range(rows):
            joints = [0.0]
            while joints[-1] < L - 0.40:
                joints.append(joints[-1] + rnd.uniform(0.22, min(0.60, L - joints[-1] - 0.17)))
            joints.append(L)
            lean = [0.0] + [rnd.normal(0, 0.03) for _ in joints[1:-1]] + [0.0]
            for k in range(len(joints) - 1):
                a0, a1 = joints[k], joints[k + 1]
                if ys[r] < LOW + 1.9 or any(h1 - h0 < 0.6 for h0, h1 in holes):
                    a0, a1 = _beside(a0, a1, holes)
                    if a1 - a0 < 0.10:
                        continue
                if not mine(*at(*(np.array((t0, s0)) + u * (a0 + a1) / 2))):
                    continue
                g = 0.011
                p = lambda q: a0 + (a1 - a0) * q
                e0, e1 = lean[k] if a0 == joints[k] else 0.0, lean[k + 1] if a1 == joints[k + 1] else 0.0
                ring = [(p(0) - e0 + g, level(r, p(0)) + g), (p(0.5), level(r, p(0.5)) + g), (p(1) - e1 - g, level(r, p(1)) + g), (p(1) - g, (ys[r] + ys[r + 1]) / 2),
                        (p(1) + e1 - g, level(r + 1, p(1)) - g), (p(0.5), level(r + 1, p(0.5)) - g), (p(0) + e0 + g, level(r + 1, p(0)) - g), (p(0) + g, (ys[r] + ys[r + 1]) / 2)]
                _stone(sh, (t0, s0), u, n, ring, rnd)


def _beside(a0, a1, holes):
    """The larger part of a stone beside an opening."""
    for h0, h1 in holes:
        if a1 > h0 and a0 < h1:
            left, right = (a0, min(a1, h0)), (max(a0, h1), a1)
            a0, a1 = left if left[1] - left[0] > right[1] - right[0] else right
    return a0, a1


# (from, to, the free side, the top of the stone, the openings along it)
FACES = (((-1.2, SOUTH), (8.65, SOUTH), (0, -1), 93.1, ()), ((9.35, SOUTH), (12.75, SOUTH), (0, -1), 93.1, ()), ((13.45, SOUTH), (EAST, SOUTH), (0, -1), 93.1, ()),
         ((EAST, NORTH), (EAST, SOUTH), (-1, 0), 93.1, ((5.0, 6.6),)), ((9.35, NORTH), (12.75, NORTH), (0, 1), 93.1, ()), ((13.45, NORTH), (EAST, NORTH), (0, 1), 93.1, ()),
         ((8.65, 1.0), (8.65, SOUTH), (-1, 0), 93.1, ((2.2, 4.0),)), ((9.35, NORTH), (9.35, SOUTH), (1, 0), 93.1, ((4.7, 6.5), (3.7, 4.2))),
         ((12.75, NORTH), (12.75, SOUTH), (-1, 0), 93.1, ((4.8, 6.6), (1.0, 1.9), (3.7, 4.2))), ((13.45, NORTH), (13.45, SOUTH), (1, 0), 93.1, ((4.8, 6.6), (1.0, 1.9), (3.75, 4.2))),
         ((9.35, 2.2), (12.75, 2.2), (0, -1), 93.1, ((1.0, 2.3),)), ((9.35, 2.7), (12.75, 2.7), (0, 1), 93.1, ((1.0, 2.3),)),
         ((13.45, 2.25), (14.95, 2.25), (0, -1), 93.1, ()), ((13.45, 2.70), (14.95, 2.70), (0, 1), 93.1, ()), ((14.95, 2.25), (14.95, 2.70), (1, 0), 93.1, ()),
         ((2.6, 3.1), (2.6, SOUTH), (-1, 0), 92.4, ()), ((3.1, 3.1), (3.1, SOUTH), (1, 0), 92.4, ()), ((2.6, 3.1), (3.1, 3.1), (0, -1), 92.4, ()),
         ((4.75, 4.2), (4.75, SOUTH), (-1, 0), 92.4, ()), ((5.25, 4.2), (5.25, SOUTH), (1, 0), 92.4, ()), ((4.75, 4.2), (5.25, 4.2), (0, -1), 92.4, ()),
         ((-0.35, 0.4), (-0.35, 2.35), (-1, 0), 93.1, ()), ((0.35, 0.4), (0.35, 2.35), (1, 0), 93.1, ()), ((-0.35, 2.35), (0.35, 2.35), (0, 1), 93.1, ()),
         ((-0.35, 4.9), (-0.35, SOUTH), (-1, 0), 92.6, ()), ((0.35, 4.9), (0.35, SOUTH), (1, 0), 92.6, ()), ((-0.35, 4.9), (0.35, 4.9), (0, -1), 92.6, ()),
         ((8.65, NORTH), (8.65, 1.0), (-1, 0), 93.1, ()))


def _stone(sh, foot, u, n, ring, rnd):
    """One stone of the face: a round edge, then a dome that is not quite flat."""
    U, N = T * u[0] + S * u[1], T * n[0] + S * n[1]
    o = at(*foot)
    c = np.mean(ring, 0)
    d = rnd.uniform(0.025, 0.075)
    P = lambda q, e: (o[0] + U[0] * q[0] + N[0] * e, q[1] - DATUM, o[1] + U[1] * q[0] + N[1] * e)
    ring = [c + (np.array(p) - c) * (0.90 if k % 2 == 0 else 1.0) for k, p in enumerate(ring)]          # its corners are round
    cut = min(0.30, 0.07 / max(0.05, min(np.ptp([p[0] for p in ring]), np.ptp([p[1] for p in ring]))))
    rim = [c + (p - c) * (1 - cut * rnd.uniform(0.8, 1.6)) for p in ring]
    mid = [c + (p - c) * 0.50 for p in ring]
    e1, e2 = [d * rnd.uniform(0.55, 0.80) for _ in ring], [d * rnd.uniform(0.92, 1.12) for _ in ring]
    tint = tuple(np.array(((0.255, 0.235, 0.205), (0.30, 0.215, 0.18), (0.19, 0.195, 0.195), (0.33, 0.31, 0.27), (0.24, 0.20, 0.165), (0.21, 0.215, 0.19))[rnd.integers(6)]) * rnd.uniform(0.80, 1.35))
    g = np.array((N[0], 0.0, N[1]))
    m = len(ring)
    nx = lambda k: (k + 1) % m
    faces = [[P(ring[k], -0.004), P(ring[nx(k)], -0.004), P(rim[nx(k)], e1[nx(k)]), P(rim[k], e1[k])] for k in range(m)]
    faces += [[P(rim[k], e1[k]), P(rim[nx(k)], e1[nx(k)]), P(mid[nx(k)], e2[nx(k)]), P(mid[k], e2[k])] for k in range(m)]
    faces += [[P(mid[k], e2[k]), P(mid[nx(k)], e2[nx(k)]), P(c, d * 1.06)] for k in range(m)]
    for pts in faces:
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


def fall(solid, boulder, on):
    """The stones on which the water breaks that leaves the culvert in the east wall. The page draws the fall itself (falls.js)."""
    if not on(EAST - 0.6, 4.3):
        return
    c = (MOUTH[0] + MOUTH[1]) / 2
    rnd = np.random.default_rng(92)
    for _ in range(13):
        t, s = EAST - rnd.uniform(0.45, 2.0), c + rnd.normal(0, 0.8)
        if NORTH < s < SOUTH - 0.3:
            x, z = at(t, s)
            boulder(solid, x, LOW - DATUM - rnd.uniform(0.02, 0.22), z, rnd.uniform(0.16, 0.38), rnd)


def falls():
    """For the page: the middle of the edge, the way of the water, its width, its height, how far it flies."""
    x, z = at(EAST, (MOUTH[0] + MOUTH[1]) / 2)
    return [dict(x=round(float(x), 3), y=round(HIGH - DATUM, 3), z=round(float(z), 3), dx=round(float(-T[0]), 4), dz=round(float(-T[1]), 4), w=round(MOUTH[1] - MOUTH[0] - 0.06, 2), h=round(HIGH - LOW, 3), run=0.62)]


def flow():
    """The fall for the ears and the spray: a short fast course."""
    p = [(*at(EAST - 0.2, 4.3), HIGH - DATUM, 2.4), (*at(EAST - 1.6, 4.3), LOW - DATUM, 2.4)]
    return dict(kind='stream', name=None, p=[round(float(v), 2) for q in p for v in q])


# ----------------------------------------------------------------------------- the wood of 2011: that of the scan (2019) is much larger

STAND = (735.0, -845.0, 905.0, -655.0)


def _open_land(x, z):
    """The part of the place where in 2011 only the trees of data/detail/yards/mill_*.json stood (orthophoto of 2010-11, the photos)."""
    return STAND[0] < x < STAND[2] and STAND[1] < z < STAND[3] and not (x > 842 and z < -748 or z > -700 and x > 815 or x > 842 and z > -748)


def wood(rows):
    """The plants of the scan (x, z, height, radius, kind, bush): on the open land they go; round it they are lower, and no spruces."""
    out = []
    for x, z, h, r, kind, bush in rows:
        if STAND[0] < x < STAND[2] and STAND[1] < z < STAND[3]:
            if _open_land(x, z):
                continue
            if not bush:
                h, r = h * 0.9, r * 0.92
                kind = ('birch', 'willow', 'broadleaf', 'broadleaf')[int(h01('wood', round(x), round(z)) * 4)]
        out.append((x, z, h, r, kind, bush))
    return out


def _firs(t, kinds):
    return kinds[t[0]] in ('spruce', 'pine') and 735 < t[1] < 1024 and -1000 < t[3] < -600


def felled(base, kinds):
    """(kind, x, z) of the trees of a base tile that go."""
    return [(t[0], t[1], t[3]) for t in base if _open_land(t[1], t[3]) or _firs(t, kinds)]


def instead(base, kinds, meta):
    """No firs grew round the mill: birches, limes and aspens stand in their places (x, z, height, radius, kind)."""
    out = []
    for t in base:
        if _firs(t, kinds) and not _open_land(t[1], t[3]):
            h = min(17.0, meta[kinds[t[0]]]['h'] * t[5] * 0.75)
            out.append((t[1], t[3], h, 0.21 * h, ('birch', 'birch', 'linden', 'broadleaf')[int(h01('fir', round(t[1]), round(t[3])) * 4)]))
    return out


# the hollow of the mill pond at 94.5 m: a marsh since about 1980
HOLLOW = [(965.5, -765.5), (962, -745), (955, -739), (955, -719), (973, -701), (981, -696.5), (985.5, -684), (993, -672.5), (1010, -656.5), (1030.5, -653), (1051.5, -656), (1077, -668.5), (1087.5, -680), (1089, -690.5),
          (1092.5, -694.5), (1104, -692.5), (1113, -683), (1126.5, -682), (1129.5, -685), (1129.5, -688.5), (1126, -692), (1102, -706), (1099, -720), (1100.5, -733), (1095.5, -750.5), (1084.5, -759.5), (1086, -763), (1056.5, -787),
          (1047.5, -788.5), (1041.5, -793.5), (1038, -791.5), (1027.5, -798), (1021, -794.5), (1006, -806), (998.5, -797.5), (993, -801), (985.5, -795.5), (986.5, -790), (981, -784.5), (978.5, -776.5), (976, -774), (974, -775)]


def marsh(tile):
    """The plants of the hollow for reeds.js: (x from the corner of the tile, z from it, y, 4 x height in m + kind / 100). Stands of reed
    and cattail in the lowest places, sedge between them. The tile 20,5 also carries those of 21,5, which has no water file."""
    import detail_street as ds
    x0, z0, x1, z1 = tile.rect
    if (x0, z0) == (768.0, -1024.0):
        x1 += 256
    elif tuple(tile.ij) == (21, 5):
        return []
    a, b, c, d = max(x0, 955), max(z0, -806), min(x1, 1130), min(z1, -653)
    if a >= c or b >= d:
        return []
    rnd = np.random.default_rng(1928 + int(x0) + int(z0))
    n = int((c - a) * (d - b) * 1.5)
    x, z = rnd.uniform(a, c, n), rnd.uniform(b, d, n)
    m = np.array([_in(HOLLOW, p, q) for p, q in zip(x, z)])
    x, z = x[m], z[m]
    y = tile.height(x, z)
    deep = 94.10 - DATUM - y
    w = tile.W.near(np.stack([x, z], 1))
    bed, patch = ds.noise(x * 0.06, z * 0.06, seed=83), ds.noise(x * 0.4, z * 0.4, seed=84)
    u, ok = rnd.random(len(x)), np.isfinite(y) & (w['sd'] > 0.1)
    reed = ok & (deep > 0.0) & (bed > 0.40) & (u < 0.75)
    cat = ok & ~reed & (deep > 0.12) & (patch > 0.55) & (u < 0.5)
    sedge = ok & ~reed & ~cat & (deep > -0.25) & (u < 0.45)
    out = []
    for m, k, lo, hi in ((reed, 0, 1.4, 2.4), (cat, 1, 1.1, 1.7), (sedge, 2, 0.35, 0.8)):
        for i in np.nonzero(m)[0]:
            out.append((x[i] - x0, z[i] - z0, y[i] - 0.02, round(rnd.uniform(lo, hi) * 100) * 0.04 + k * 0.01))
    return out


# ----------------------------------------------------------------------------- by hand in the yard: the site wagon, the A-pole

def wagon(sh, tile, mine):
    """The red wagon of the garden (house 7183 of the map): 11 x 2.9 m, a round roof, on blocks."""
    c = np.array((816.2, -731.9))
    if not mine(*c):
        return
    u = np.array((0.337, -0.9415))
    v = np.array((-u[1], u[0]))
    L, W = 5.5, 1.45
    ends = np.array([c + u * a * L + v * b * W for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1), (0, 0))])
    y = tile.height(ends[:, 0], ends[:, 1])
    y0 = float(np.max(y)) + 0.42
    P = lambda a, b, h: (c[0] + u[0] * a + v[0] * b, y0 + h, c[1] + u[1] * a + v[1] * b)
    METAL, BOARD = 'k16_dt_ex_metal', 'k16_dt_ex_boards_v'
    import detail_street as ds
    k = lambda mat, hexa: tuple(np.clip(np.array([((int(hexa[i:i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (1, 3, 5)]) / np.array(ds.mean_of(mat)), 0, 1))
    red, dark, grey, glass = k(BOARD, '#6b3632'), k(BOARD, '#482523'), k(METAL, '#6c7070'), k(METAL, '#8e959a')

    def face(p, mat, tint, to):
        n = np.cross(np.subtract(p[1], p[0]), np.subtract(p[2], p[0]))
        p = p if n @ np.array(to) >= 0 else p[::-1]
        along = v if abs(to[1]) > 0.5 or abs(to[0] * u[0] + to[2] * u[1]) > 0.5 else u
        dot = lambda x, e: (x[0] - c[0]) * e[0] + (x[2] - c[1]) * e[1]
        m = 1.2 if mat == BOARD else 1.5
        sh.quad(p, mat, tint, uv=[(dot(x, along) / m, (dot(x, u) if abs(to[1]) > 0.5 else x[1]) / m) for x in p])
    out = lambda a, b: (u[0] * a + v[0] * b, 0.0, u[1] * a + v[1] * b)
    H = 2.15
    arc = [(W * 1.06 * math.sin(t), H - 0.02 + 0.42 * (math.cos(t) - math.cos(math.pi / 2)) ) for t in np.linspace(-math.pi / 2, math.pi / 2, 9)]
    for s in (-1, 1):
        face([P(-L, s * W, 0), P(L, s * W, 0), P(L, s * W, H), P(-L, s * W, H)], BOARD, red, out(0, s))
        face([P(s * L, -W, 0), P(s * L, W, 0), P(s * L, W, H), *[P(s * L, b * 0.94, h) for b, h in reversed(arc[1:-1])], P(s * L, -W, H)], BOARD, red, out(s, 0))
        for a in (-4.2, 0.6) if s < 0 else (-3.4, 3.4):                 # windows, some with a board
            shut = h01('wagon', a, s) < 0.35
            face([P(a - 0.42, s * (W + 0.012), 0.95), P(a + 0.42, s * (W + 0.012), 0.95), P(a + 0.42, s * (W + 0.012), 1.65), P(a - 0.42, s * (W + 0.012), 1.65)], BOARD if shut else METAL, dark if shut else glass, out(0, s))
            for a0, a1, h0, h1 in ((-0.50, 0.50, 0.87, 0.95), (-0.50, 0.50, 1.65, 1.73), (-0.50, -0.42, 0.95, 1.65), (0.42, 0.50, 0.95, 1.65)):
                face([P(a + a0, s * (W + 0.025), h0), P(a + a1, s * (W + 0.025), h0), P(a + a1, s * (W + 0.025), h1), P(a + a0, s * (W + 0.025), h1)], BOARD, k(BOARD, '#b9b2a4'), out(0, s))
    face([P(-0.45, W + 0.02, 0.05), P(0.45, W + 0.02, 0.05), P(0.45, W + 0.02, 1.95), P(-0.45, W + 0.02, 1.95)], BOARD, dark, out(0, 1))
    face([P(-L, -W, 0), P(L, -W, 0), P(L, W, 0), P(-L, W, 0)], BOARD, dark, (0, -1, 0))
    for (b0, h0), (b1, h1) in zip(arc, arc[1:]):
        for a0, a1 in ((-L - 0.12, 0), (0, L + 0.12)):
            face([P(a0, b0, h0), P(a1, b0, h0), P(a1, b1, h1), P(a0, b1, h1)], METAL, grey, (0, 1, 0))
            face([P(a0, b0 * 0.985, h0 - 0.02), P(a1, b0 * 0.985, h0 - 0.02), P(a1, b1 * 0.985, h1 - 0.02), P(a0, b1 * 0.985, h1 - 0.02)], METAL, k(METAL, '#4a4a48'), (0, -1, 0))
    for a in (-4.6, -1.6, 1.6, 4.6):
        for b in (-1.1, 1.1):
            p = P(a, b, 0)
            low = float(tile.height(np.array([p[0]]), np.array([p[2]]))[0]) - 0.15
            sh.box(p[0] - 0.2, low, p[2] - 0.2, p[0] + 0.2, y0 - 0.004, p[2] + 0.2, CONCRETE, (0.42, 0.41, 0.39), skip='yY')
    for k_, (d, h) in enumerate(((0.28, 0.36), (0.56, 0.16))):                 # two steps to the door
        p = P(0, W + d, 0)
        sh.box(p[0] - 0.3, float(np.min(y)) - 0.2, p[2] - 0.3, p[0] + 0.3, y0 - 0.42 + h - 0.04 * k_, p[2] + 0.3, CONCRETE, (0.40, 0.39, 0.37), skip='y')


def a_pole(sh, deco, tile, mine):
    """The wooden pole with a strut beside the store (photo 7223_w16), its wires go to the pole of the line."""
    x, z = 745.0, -694.0
    if not mine(x, z):
        return
    h = lambda a, b: float(tile.G.height(np.array([a]), np.array([b]))[0])
    y = h(x, z)
    tar = (0.10, 0.075, 0.055)
    U = np.array((0.08, 0.997))
    foot = (x + U[0] * 3.3, z + U[1] * 3.3)
    for (a, b), top, r in (((x, z), 9.0, 0.125), ((x - U[0] * 0.55, z - U[1] * 0.55), 8.8, 0.12), (foot, 8.6, 0.12)):
        lean = 0.0 if (a, b) != foot else 1.0
        sh.rod((a, h(a, b) - 0.6, b), (x + (a - x) * 0.12 * (1 if lean else 2), y + top, z + (b - z) * 0.12 * (1 if lean else 2)), r, WOOD, tar, 7)
    sh.rod((x - 0.5 * U[0], y + 2.2, z - 0.5 * U[1]), (x + 0.1 * U[0], y + 2.2, z + 0.1 * U[1]), 0.05, WOOD, tar, 5)
    P = np.array((x, y + 8.35, z))
    q = (748.01, -682.19)
    Q = np.array((q[0], h(*q) + 7.9, q[1]))
    for k in (-1, 0, 1):
        off = np.array((0.42 * k * U[1], 0.0, -0.42 * k * U[0]))
        prev = None
        for t in np.linspace(0, 1, 9):
            p = P + (Q - P) * t + off - np.array((0, 0.9 * t * (1 - t), 0))
            if prev is not None:
                deco.rod(tuple(prev), tuple(p), 0.007, 'k16_dt_st_metal', (0.10, 0.10, 0.10), 3, cap=False)
            prev = p
    deco.rod(tuple(P - 0.55 * np.array((U[1], 0, -U[0]))), tuple(P + 0.55 * np.array((U[1], 0, -U[0]))), 0.05, WOOD, tar, 5)
