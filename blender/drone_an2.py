"""Three large things of a collective farm that is gone, late October 2011: the wreck of a crop duster, an army field
kitchen and the wagon of a field crew. PARTS = {name: build(g)} (game frame: y up, metres, the origin on the ground,
the front looks to +z), g = detail_street.Shape. COL = the boxes that stop a person (x0, y0, z0, x1, y1, z1): the cabin
of the aeroplane and the wagon are hollow. RADIUS = the free ground that a part needs.
Everything is invented: no real number, maker or name.
"""
import math

import numpy as np

from detail_field_props import METAL, RUST, WOOD, h01, lin, shade
from detail_yard_props import FILM

SKIN, ROOF, BOARDS, CLOTH = 'k16_dt_ex_metal', 'k16_dt_ex_roof_metal', 'k16_dt_ex_boards_v', 'k16_dt_ex_plaster'     # the tint multiplies their pictures
BLACK, SOOT, STEEL, ZINC = (0.035, 0.035, 0.035), (0.02, 0.018, 0.016), (0.30, 0.31, 0.32), (0.50, 0.52, 0.52)


# ============================================================================= tools

def _rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def _ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


class Frame:
    """A Shape whose faces go through a turn R and a shift t; box, tube, rod and wheel of the Shape work in the frame."""

    def __init__(self, g, R=None, t=(0.0, 0.0, 0.0)):
        self.g, self.R, self.t = g, np.eye(3) if R is None else np.asarray(R, np.float64), np.asarray(t, np.float64)
        base = g
        while isinstance(base, Frame):
            base = base.g
        for name in ('box', 'tube', 'rod', 'wheel'):
            setattr(self, name, getattr(type(base), name).__get__(self))

    def at(self, p):
        return tuple(float(v) for v in self.R @ np.asarray(p, np.float64) + self.t)

    def quad(self, pts, mat, tint=(1, 1, 1), uv=None):
        self.g.quad([self.at(p) for p in pts], mat, tint, uv)


def _normal(pts):
    P = np.asarray(pts, np.float64)
    Q = np.roll(P, -1, 0)
    return np.array([((P[:, 1] - Q[:, 1]) * (P[:, 2] + Q[:, 2])).sum(), ((P[:, 2] - Q[:, 2]) * (P[:, 0] + Q[:, 0])).sum(), ((P[:, 0] - Q[:, 0]) * (P[:, 1] + Q[:, 1])).sum()])


def _mid(a, b, t=0.5):
    return tuple(float(p + (q - p) * t) for p, q in zip(a, b))


def face(g, pts, away, mat, tint, to=False):
    """A face that looks away from the point `away` (to: at it). Points that come twice are left out."""
    pts = [tuple(float(v) for v in p) for p in pts]
    pts = [p for k, p in enumerate(pts) if p != pts[k - 1]]
    if len(pts) < 3:
        return
    if (float(np.dot(_normal(pts), np.mean(pts, 0) - np.asarray(away, np.float64))) < 0) != to:
        pts = pts[::-1]
    g.quad(pts, mat, tint)


def loft(g, rings, mat, tint, inside=False, closed=True, skip=()):
    """The skin between rings of the same number of points. mat(k, q) and tint(k, q) can be functions; mat None = no face."""
    for k, (a, b) in enumerate(zip(rings, rings[1:])):
        c = (np.mean(a, 0) + np.mean(b, 0)) / 2
        n = len(a)
        for q in range(n if closed else n - 1):
            m = mat(k, q) if callable(mat) else mat
            if (k, q) in skip or m is None:
                continue
            face(g, [a[q], a[(q + 1) % n], b[(q + 1) % n], b[q]], c, m, tint(k, q) if callable(tint) else tint, inside)


def sheet(g, pts, mat, tint, t=0.012, back=None):
    """A thin sheet: two faces, t apart."""
    n = _normal(pts)
    n = n / np.linalg.norm(n) * t / 2
    g.quad([tuple(np.add(p, n)) for p in pts], mat, tint)
    g.quad([tuple(np.subtract(p, n)) for p in pts][::-1], mat, back or tint)


def lathe(g, a, b, prof, n, mat, tint):
    """The outline prof [(t, r)] (t metres from a towards b) turned round the axis a -> b. The outside is on the left hand of
    the way along prof: list it from the end at a over the outside to the end at b. tint(k, q) can be a function."""
    A = np.asarray(a, np.float64)
    d = np.asarray(b, np.float64) - A
    d /= np.linalg.norm(d)
    u = np.cross(d, (0.0, 1.0, 0.0) if abs(d[1]) < 0.9 else (1.0, 0.0, 0.0))
    u /= np.linalg.norm(u)
    v = np.cross(d, u)
    ring = lambda t, r: [tuple(A + t * d + r * (math.cos(2 * math.pi * q / n) * u + math.sin(2 * math.pi * q / n) * v)) for q in range(n)]
    for k, ((t0, r0), (t1, r1)) in enumerate(zip(prof, prof[1:])):
        p, e = ring(t0, r0), ring(t1, r1)
        col = lambda q: tint(k, q) if callable(tint) else tint
        if t0 == t1 and r0 == 0:
            g.quad(e[::-1], mat, col(0))
        elif t0 == t1 and r1 == 0:
            g.quad(p, mat, col(0))
        else:
            for q in range(n):
                m = (q + 1) % n
                g.quad([p[q], e[m], e[q]] if r0 == 0 else [p[q], p[m], e[q]] if r1 == 0 else [p[q], p[m], e[m], e[q]], mat, col(q))


def beam(g, a, b, w, t, mat, tint, skip=''):
    """A bar of w x t from a to b; its top is the face that looks up."""
    A, B = np.asarray(a, np.float64), np.asarray(b, np.float64)
    L = float(np.linalg.norm(B - A))
    d = (B - A) / L
    x = np.cross((0.0, 1.0, 0.0), d)
    x /= np.linalg.norm(x)
    Frame(g, np.stack([x, np.cross(d, x), d], 1), A).box(-w / 2, -t / 2, 0, w / 2, t / 2, L, mat, tint, skip=skip)


def tyre(g, c, axis, r, w, n=12, hub=(0.3, 0.3, 0.28), rubber=BLACK, flat=1.0):
    """A wheel with a rubber tyre; its middle is c."""
    d = np.asarray(axis, np.float64)
    d /= np.linalg.norm(d)
    a = np.asarray(c, np.float64) - d * w / 2
    prof = [(0.10 * w, 0), (0.10 * w, 0.55 * r), (0, 0.68 * r), (0.2 * w, r * flat), (0.8 * w, r * flat), (w, 0.68 * r), (0.90 * w, 0.55 * r), (0.90 * w, 0)]
    lathe(g, a, a + d, prof, n, METAL, lambda k, q: hub if k in (0, 6) else tuple(0.6 * v for v in hub) if k in (1, 5) else shade(rubber, k, by=0.2))


def iron_wheel(g, c, r, rust, w=0.09, n=10, spokes=5):
    """A small spoked iron wheel with its axle along z."""
    a = np.asarray(c, np.float64)
    lathe(g, a, a + (0, 0, 1), [(-w / 2, r - 0.03), (-w / 2, r), (w / 2, r), (w / 2, r - 0.03), (-w / 2, r - 0.03)], n, RUST, lambda k, q: shade(rust, k, q // 3, by=0.12))
    lathe(g, a, a + (0, 0, 1), [(-0.07, 0), (-0.07, 0.04), (0.07, 0.04), (0.07, 0)], 6, RUST, rust)
    for q in range(spokes):
        t = 2 * math.pi * (q + 0.25) / spokes
        g.rod((c[0] + 0.035 * math.cos(t), c[1] + 0.035 * math.sin(t), c[2]), (c[0] + (r - 0.02) * math.cos(t), c[1] + (r - 0.02) * math.sin(t), c[2]), 0.013, RUST, rust, 3, cap=False)


def wbox(g, P, a0, v0, d0, a1, v1, d1, mat, tint, skip=()):
    """A box in the measures of a wall: P(a, v, d) = along, up, into the wall. skip: faces of 'a0 a1 v0 v1 d0 d1'."""
    c = P((a0 + a1) / 2, (v0 + v1) / 2, (d0 + d1) / 2)
    F = {'a0': [(a0, v0, d0), (a0, v1, d0), (a0, v1, d1), (a0, v0, d1)], 'a1': [(a1, v0, d0), (a1, v1, d0), (a1, v1, d1), (a1, v0, d1)],
         'v0': [(a0, v0, d0), (a1, v0, d0), (a1, v0, d1), (a0, v0, d1)], 'v1': [(a0, v1, d0), (a1, v1, d0), (a1, v1, d1), (a0, v1, d1)],
         'd0': [(a0, v0, d0), (a1, v0, d0), (a1, v1, d0), (a0, v1, d0)], 'd1': [(a0, v0, d1), (a1, v0, d1), (a1, v1, d1), (a0, v1, d1)]}
    for k, pts in F.items():
        if k not in skip:
            face(g, [P(*p) for p in pts], c, mat, tint)


def wall(g, P, a0, a1, y0, y1, yi0, yi1, holes, t, out, inn, rows=(), reveal=(BOARDS, (0.8, 0.8, 0.76))):
    """A wall with holes (a0, a1, v0, v1): the outer face from y0 to y1 at d = 0, the inner one from yi0 to yi1 at d = t,
    the sides of the holes. out, inn = (material, tint(a, y)); rows: heights where the outer face is cut for another tint."""
    cuts = sorted({a0, a1} | {h[k] for h in holes for k in (0, 1)})
    for ca, cb in zip(cuts, cuts[1:]):
        hs = sorted((h[2], h[3]) for h in holes if h[0] <= ca and cb <= h[1])
        for (lo, hi), d, (mat, tint), rs in (((y0, y1), 0.0, out, rows), ((yi0, yi1), t, inn, ())):
            spans, y = [], lo
            for v0, v1 in hs:
                if v0 > y:
                    spans.append((y, min(v0, hi)))
                y = max(y, v1)
            if y < hi:
                spans.append((y, hi))
            for sa, sb in spans:
                ys = [sa] + [r for r in rs if sa < r < sb] + [sb]
                for ya, yb in zip(ys, ys[1:]):
                    face(g, [P(ca, ya, d), P(cb, ya, d), P(cb, yb, d), P(ca, yb, d)], P((ca + cb) / 2, (ya + yb) / 2, t - d), mat, tint((ca + cb) / 2, (ya + yb) / 2))
    for h0, h1, v0, v1 in holes:
        top = min(v1, y1)
        c = P((h0 + h1) / 2, (v0 + top) / 2, t / 2)
        sides = [[(h0, v0), (h0, top)], [(h1, v0), (h1, top)], [(h0, v0), (h1, v0)]] + ([[(h0, v1), (h1, v1)]] if v1 < y1 else [])
        for (p, q) in sides:
            face(g, [P(*p, 0.0), P(*q, 0.0), P(*q, t), P(*p, t)], c, reveal[0], reveal[1], to=True)


def cells(F, x0, y0, z0, x1, y1, z1, nx=1, ny=1, nz=1, walk=False):
    """The upright boxes round a block that stands in the frame F, cut into cells so that its lean stays small.
    walk: a floor, from the ground to the mean height of the top of each cell."""
    out = []
    for i in range(nx):
        for j in range(ny):
            for k in range(nz):
                a = [x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny, z0 + (z1 - z0) * k / nz]
                b = [x0 + (x1 - x0) * (i + 1) / nx, y0 + (y1 - y0) * (j + 1) / ny, z0 + (z1 - z0) * (k + 1) / nz]
                C = np.array([F.at((x, y, z)) for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])])
                lo, hi = C.min(0), C.max(0)
                if walk:
                    lo[1], hi[1] = min(0.0, lo[1]), C[[2, 3, 6, 7], 1].mean()
                if hi[1] > 0.05:
                    out.append(tuple(round(float(v), 2) for v in (*lo[:1], max(lo[1], -0.3), lo[2], *hi)))
    return out


# ============================================================================= the crop duster
#
# The aircraft frame: x to the left wing, y up from the belly of the cabin, s metres behind the tip of the nose (z = -s).
# AN2 puts it on the field: the tail wheel and the right wheel stand, the left leg is gone and the left lower wing tip lies
# on the ground. The big door is on the left: it looks to +x of the part.

A_WHITE, A_YELLOW, A_GREEN, A_UNDER = (0.95, 0.93, 0.86), (1.0, 0.72, 0.20), (0.22, 0.36, 0.22), (0.78, 0.79, 0.76)
DURAL, PRIMER, GLASS = (0.46, 0.48, 0.48), (0.38, 0.43, 0.25), (0.62, 0.74, 0.76)
PITCH, ROLL = math.radians(8.60), math.radians(12.20)
AN2_R, AN2_T = _rx(-PITCH) @ _rz(-ROLL), (-0.6, 1.277, 6.25)
BROKEN = (_ry(0.62) @ _rz(0.05), (5.3, 0.045, -1.6))                 # the upper left wing on the ground: its broken end, the nose to the front
CU, CL, SU, SL = 2.45, 2.0, 2.75, 3.45                                 # the chords of the upper and the lower wing, their noses
# half of the outline of the hull, bottom to top: the cabin and a circle; index 3 = the floor, 5..6 = the stripe, 8 = the head of the door
BOXY = ((0, 0), (.42, .018), (.74, .070), (.90, .138), (.985, .28), (1.0, .40), (1.0, .50), (.975, .70), (.86, .875), (.50, .975), (0, 1))
ROUND = ((0, 0), (.309, .024), (.588, .095), (.809, .206), (.951, .345), (1, .5), (.951, .655), (.809, .794), (.588, .905), (.309, .976), (0, 1))
# s, half width, bottom, top, roundness
HULL = ((1.25, 0.67, 0.37, 1.71, 0.95), (1.95, 0.80, 0.16, 1.86, 0.45), (2.45, 0.86, 0.07, 1.98, 0.2), (3.45, 0.90, 0.0, 2.18, 0.0), (6.15, 0.90, 0.0, 2.18, 0.0),
        (7.55, 0.90, 0.0, 2.18, 0.0), (7.65, 0.90, 0.0, 2.18, 0.0), (9.0, 0.62, 0.40, 2.12, 0.15), (10.4, 0.36, 0.78, 2.02, 0.3), (11.5, 0.10, 1.12, 1.80, 0.5))
CABIN = (3.45, 6.15, 7.55, 7.65)                                       # the cabin, with the door between 6.15 and 7.55
FOIL = ((0.0, 0.012), (0.06, 0.066), (0.30, 0.105), (0.66, 0.066), (1.0, 0.004), (0.66, -0.022), (0.30, -0.040), (0.06, -0.034))
TAIL_FOIL = ((0.0, 0.0), (0.3, 0.045), (0.6, 0.04), (1.0, 0.0), (0.6, -0.04), (0.3, -0.045))


def _P(x, y, s):
    return (x, y, -s)


def _bx(f, x0, y0, s0, x1, y1, s1, mat, tint, skip=''):
    """A box in the aircraft frame; in skip 'z' is the face to the tail, 'Z' the one to the nose."""
    f.box(x0, y0, -s1, x1, y1, -s0, mat, tint, skip=skip)


def _ring(s, w, y0, y1, rnd=0.0):
    half = [((1 - rnd) * a[0] + rnd * b[0], (1 - rnd) * a[1] + rnd * b[1]) for a, b in zip(BOXY, ROUND)]
    pts = [(w * u, y0 + (y1 - y0) * v) for u, v in half]
    return [_P(x, y, s) for x, y in pts + [(-x, y) for x, y in pts[-2:0:-1]]]


def _inner(s):
    return _ring(s, 0.865, 0.035, 2.145)


def _yu(x):
    return 2.27 + 0.052 * abs(x)


def _yl(x):
    return 0.36 + 0.075 * (abs(x) - 0.84)


def _ru(x, k=1.0, t=1.0):
    """A rib of the upper wing at x; k < 1: a rib of the round tip."""
    return (x, _yu(x) + (1 - k) * 0.03, SU + CU * (1 - k) * 0.35, CU * k, t)


def _rl(x, k=1.0, t=1.0):
    return (x, _yl(x) + (1 - k) * 0.03, SL + CL * (1 - k) * 0.35, CL * k, t)


def _foil(x, y, s, c, t=1.0):
    return [_P(x, y + c * t * v, s + c * u) for u, v in FOIL]


def _wing(f, ribs, key, ends=(True, True)):
    """A closed piece of a wing over its ribs: yellow above, pale below, the ends shut by a rib."""
    R = [_foil(*r) for r in ribs]
    loft(f, R, SKIN, lambda k, q: shade(A_YELLOW if q < 3 else tuple(0.9 * v for v in A_YELLOW) if q == 3 else A_UNDER, key, k, q, by=0.07))
    for on, a, b in ((ends[0], R[0], R[1]), (ends[1], R[-1], R[-2])):
        if on:
            face(f, a, np.mean(b, 0), METAL, shade(PRIMER, key, 'end'))
    return R


def _rib(f, r, span, key):
    """A bare rib behind the nose of the wing: a plate of 2 cm."""
    R = _foil(*r)[1:]
    d = np.asarray(span, np.float64)
    d = d / np.linalg.norm(d) * 0.01
    a, b = [tuple(np.subtract(p, d)) for p in R], [tuple(np.add(p, d)) for p in R]
    tint = shade(DURAL, key, by=0.12)
    loft(f, [a, b], METAL, tint, closed=False)               # its front end stands on the web
    face(f, a, np.mean(R, 0), METAL, tint)
    face(f, b, np.mean(R, 0), METAL, tint)


def _rag(f, a, b, drop, key, tint=A_UNDER):
    """Torn cloth that hangs from the edge a - b."""
    m = tuple(np.add(_mid(a, b, 0.35 + 0.3 * h01(key)), drop))
    sheet(f, [tuple(a), tuple(b), m], SKIN, shade(tint, key, by=0.1), 0.012)


def _bay(f, ra, rb, mids, key, hang=1.0):
    """A piece of a wing without its cloth: the metal nose with its web, bare ribs, the rear spar, the trailing edge, rags."""
    A, B = _foil(*ra), _foil(*rb)
    c = (np.mean(A, 0) + np.mean(B, 0)) / 2
    for q in (7, 0):
        face(f, [A[q], A[(q + 1) % 8], B[(q + 1) % 8], B[q]], c, SKIN, shade(A_YELLOW if q == 0 else A_UNDER, key, q, by=0.07))
    face(f, [A[1], B[1], B[7], A[7]], _mid(A[0], B[0]), METAL, shade(PRIMER, key, 'web'))
    span = np.subtract(B[0], A[0])
    for t in mids:
        _rib(f, tuple(a + (b - a) * t for a, b in zip(ra, rb)), span, (key, t))
    f.rod(_mid(A[3], A[5]), _mid(B[3], B[5]), 0.028, METAL, shade(DURAL, key, 'spar'), 4, cap=False)
    f.rod(A[4], B[4], 0.014, METAL, DURAL, 3, cap=False)
    _rag(f, A[2], A[3], np.multiply(span, 0.22) + (0, -0.32 * hang, 0), (key, 1), A_YELLOW)
    _rag(f, B[5], B[6], np.multiply(span, -0.18) + (0, -0.38 * hang, 0), (key, 2))
    _rag(f, _mid(A[4], B[4], 0.3), _mid(A[4], B[4], 0.8), (0, -0.30 * hang, -0.12), (key, 3), A_YELLOW)
    return A, B


def _stump(f, A, out, key, hang=1.0):
    """The broken end of a wing at the rib A: the ends of the spars, a loose rib, rags. out: the way along the span."""
    out = np.asarray(out, np.float64)
    a, b = _mid(A[1], A[7]), _mid(A[3], A[5])
    f.rod(a, tuple(np.add(a, out * 0.55 + (0, -0.13 * hang, 0))), 0.034, METAL, shade(DURAL, key, 1), 4)
    f.rod(b, tuple(np.add(b, out * 0.32 + (0, -0.22 * hang, 0.06))), 0.028, METAL, shade(DURAL, key, 2), 4)
    f.rod(A[4], tuple(np.add(A[4], out * 0.75 + (0, -0.45 * hang, 0.25))), 0.014, METAL, DURAL, 3)
    _rag(f, A[2], A[3], out * 0.34 + (0, -0.36 * hang, 0), (key, 3), A_YELLOW)
    _rag(f, A[5], A[6], out * 0.22 + (0, -0.48 * hang, 0), (key, 4))
    _rag(f, A[1], A[2], out * 0.26 + (0, -0.10 * hang, 0), (key, 5), A_YELLOW)


def _port(f, p0, p1, s, key, inside=False):
    """A window of the cabin on the face of the hull between p0 and p1 (two points of one frame): a low bulge, 18 mm."""
    a, b = np.asarray(p0, np.float64), np.asarray(p1, np.float64)
    e = (b - a) / np.linalg.norm(b - a)
    c = (a + b) / 2
    c[2] = -s
    n = np.cross(e, (0.0, 0.0, -1.0))
    n = n if (n[0] * c[0] > 0) != inside else -n
    hu, hs, ch = 0.17, 0.20, 0.06
    o = [(hu - ch, -hs), (hu, -hs + ch), (hu, hs - ch), (hu - ch, hs), (-hu + ch, hs), (-hu, hs - ch), (-hu, -hs + ch), (-hu + ch, -hs)]
    base = [tuple(c + u * e + (0.0, 0.0, -v)) for u, v in o]
    top = [tuple(c + 0.86 * u * e + (0.0, 0.0, -0.86 * v) + 0.018 * n) for u, v in o]
    back = c - n
    for q in range(8):
        face(f, [base[q], base[(q + 1) % 8], top[(q + 1) % 8], top[q]], back, METAL, shade(DURAL if inside else (0.62, 0.62, 0.58), key, by=0.08))
    face(f, top, back, METAL, shade((0.50, 0.58, 0.62) if inside else (0.045, 0.06, 0.07), key, by=0.15))


def _an2_hull(f):
    R = [_ring(*h) for h in HULL]

    def tint(k, q):
        b = q if q < 10 else 19 - q
        c = A_GREEN if b == 5 else A_WHITE if b > 5 else A_YELLOW
        if b < 3:                                                   # oil and soil under the belly
            c = tuple(v * (0.5 + 0.12 * b) for v in c)
        return shade(c, 'hull', k, q, by=0.06)
    # no roof under the glass of the cockpit, no wall in the door
    loft(f, R, SKIN, tint, skip={(k, q) for k in (1, 2) for q in range(7, 13)} | {(4, q) for q in range(3, 8)})
    face(f, R[0], np.mean(R[1], 0), METAL, (0.06, 0.06, 0.06))
    face(f, R[-1], np.mean(R[-2], 0), SKIN, A_WHITE)
    for sg, qs in ((1, (3.95, 4.95)), (-1, (3.95, 4.95, 5.95, 6.95))):
        for s in qs:
            k = 6 if sg > 0 else 13
            _port(f, R[3][k], R[3][k + 1], s, (sg, s))
            I = _inner(3.45)
            _port(f, I[k], I[k + 1], s, (sg, s, 'in'), inside=True)
    return R


def _an2_cabin(f, R):
    """The inside of the cabin: the skin, the floor of boards, the two end walls, the frame of the door."""
    I = [_inner(s) for s in CABIN]
    loft(f, [r[3:18] for r in I], METAL, lambda k, q: shade(PRIMER, 'in', k, q, by=0.10), inside=True, closed=False, skip={(1, q) for q in range(5)})
    mid = _P(0, 1.2, 5.5)
    for k, r in ((0, I[0]), (1, I[3])):
        face(f, r[3:18], mid, METAL, shade(PRIMER, 'wall', k, by=0.05), to=True)
    xf, yf = I[0][3][0], I[0][3][1]
    n = 7
    for q in range(n):                                              # the boards run along the hull
        a, b = -xf + 2 * xf * q / n, -xf + 2 * xf * (q + 1) / n
        f.quad([_P(a, yf, 3.45), _P(b, yf, 3.45), _P(b, yf, 7.65), _P(a, yf, 7.65)], WOOD, shade((0.62, 0.56, 0.48), 'floor', q, by=0.16), uv=[(a, 0), (b, 0), (b, 4.2), (a, 4.2)])
    door = _P(0.86, 1.1, 6.85)
    for o, i in ((R[4], I[1]), (R[5], I[2])):
        for q in range(3, 8):
            face(f, [o[q], o[q + 1], i[q + 1], i[q]], door, METAL, shade(DURAL, 'jamb', q), to=True)
    face(f, [R[4][3], R[5][3], I[2][3], I[1][3]], _P(0.8, -2, 6.85), METAL, DURAL)
    face(f, [R[4][8], R[5][8], I[2][8], I[1][8]], _P(0.8, 4, 6.85), METAL, DURAL)
    for q in (5, 8, 12, 15):                                        # stringers
        f.rod(I[0][q], I[1 if q == 5 else 3][q], 0.016, METAL, shade(PRIMER, 'str', q, by=0.1), 3, cap=False)
    # the doors in the end walls: to the cockpit, to the tail
    _bx(f, -0.30, yf + 0.12, 3.45, 0.30, 1.72, 3.468, METAL, shade(DURAL, 'cd'), skip='Zy')
    _bx(f, -0.28, yf + 0.25, 7.632, 0.28, 1.45, 7.65, METAL, shade(DURAL, 'td'), skip='zy')
    return xf, yf


def _an2_inside(f, xf, yf):
    """What is in the cabin: the hopper for the chemicals, a bench, and the bed of somebody who hid here."""
    sq = lambda a, y, s: [_P(-a, y, s - a), _P(a, y, s - a), _P(a, y, s + a), _P(-a, y, s + a)]
    hop = [sq(0.20, yf, 4.15), sq(0.52, 0.98, 4.15), sq(0.52, 1.66, 4.15), sq(0.26, 1.96, 4.15), sq(0.26, 2.135, 4.15)]
    loft(f, hop, METAL, lambda k, q: shade((0.30, 0.27, 0.22) if k == 0 else ZINC, 'hop', k, q, by=0.12))
    _bx(f, -0.56, 1.30, 3.59, 0.56, 1.36, 4.71, METAL, (0.16, 0.15, 0.13))               # its band
    for sg in (-1, 1):
        f.rod(_P(sg * 0.5, yf, 3.68), _P(sg * 0.5, 1.0, 3.68), 0.02, METAL, STEEL, 4, cap=False)
        f.rod(_P(sg * 0.5, yf, 4.62), _P(sg * 0.5, 1.0, 4.62), 0.02, METAL, STEEL, 4, cap=False)
    # the bench at the left wall
    _bx(f, 0.46, yf + 0.40, 4.85, 0.845, yf + 0.44, 6.05, WOOD, shade((0.55, 0.5, 0.42), 'bench'))
    for s in (4.93, 5.93):
        _bx(f, 0.49, yf, s, 0.53, yf + 0.40, s + 0.05, WOOD, (0.4, 0.36, 0.3), skip='yY')
    # the bed at the right wall: a mattress, a blanket, a pillow; a crate as a table, a candle, tins, a rucksack
    _bx(f, -0.74, yf, 5.12, -0.14, yf + 0.09, 6.97, CLOTH, (0.62, 0.55, 0.50), skip='y')
    _bx(f, -0.748, yf + 0.04, 5.75, -0.132, yf + 0.13, 6.978, CLOTH, (0.30, 0.36, 0.26), skip='y')
    _bx(f, -0.67, yf + 0.09, 5.16, -0.27, yf + 0.18, 5.48, CLOTH, (0.80, 0.78, 0.70), skip='y')
    _bx(f, -0.72, yf, 4.74, -0.34, yf + 0.32, 5.08, WOOD, shade((0.7, 0.62, 0.5), 'crate'), skip='y')
    f.tube(-0.6, -4.84, yf + 0.32, yf + 0.40, 0.014, 0.012, METAL, (0.62, 0.60, 0.50), 5)
    f.tube(-0.45, -4.95, yf + 0.32, yf + 0.43, 0.04, 0.04, METAL, (0.40, 0.42, 0.40), 6)
    f.tube(-0.52, -4.82, yf + 0.32, yf + 0.38, 0.05, 0.05, RUST, (1, 1, 1), 6)
    for q, (x, s) in enumerate(((0.1, 6.55), (0.22, 6.68), (-0.02, 6.75))):
        f.tube(x, -s, yf, yf + 0.11, 0.038, 0.038, METAL if q else RUST, shade((0.45, 0.46, 0.44), q), 6)
    bag = [[_P(x, y, s) for x, s in ((-0.62, 7.28), (-0.22, 7.28), (-0.22, 7.6), (-0.62, 7.6))] for y in (yf, yf + 0.3)] + [[_P(x, yf + 0.52, s) for x, s in ((-0.55, 7.36), (-0.29, 7.36), (-0.29, 7.58), (-0.55, 7.58))]]
    loft(f, bag, CLOTH, lambda k, q: shade((0.26, 0.30, 0.20), 'bag', k, q, by=0.12))
    face(f, bag[2], _P(-0.4, 0.4, 7.45), CLOTH, (0.22, 0.26, 0.17))


def _an2_cockpit(f, R):
    """The glass house of the pilots, its frames, and what is seen through it."""
    st = (1.95, 2.45, 3.45)

    def sill(s):
        k = 0 if s <= st[1] else 1
        p = _mid(R[1 + k][7], R[2 + k][7], (s - st[k]) / (st[k + 1] - st[k]))
        return p[0], p[1]

    def ring(s):
        xs, ys = sill(s)
        top = 2.44 + 0.02 * min(1.0, (s - 2.45) / 0.5)
        half = [(xs, ys), (xs + 0.13, ys + 0.05), (xs + 0.12, ys + 0.50), (0.52, top - 0.07), (0.0, top)]
        return [_P(x, y, s) for x, y in half] + [_P(-x, y, s) for x, y in half[-2::-1]]
    h = R[1]
    C = [[h[7], h[7], h[8], h[9], h[10], h[11], h[12], h[13], h[13]], ring(2.45), ring(2.95), ring(3.45)]
    gone = {(0, 2), (1, 5), (2, 1)}                                  # panes that are out

    def mat(k, q):
        return SKIN if q in (0, 7) or (k == 2 and q in (3, 4)) else None if (k, q) in gone else FILM
    loft(f, C, mat, lambda k, q: shade(GLASS if mat(k, q) == FILM else A_WHITE, 'can', k, q, by=0.08), closed=False)
    # the frames of the glass
    bar = lambda a, b, key: f.rod(a, b, 0.017, METAL, shade((0.66, 0.65, 0.60), 'bar', key, by=0.10), 3, cap=False)
    for k, r in enumerate(C):
        for q in range(1, 7) if k in (1, 2) else range(2, 6) if k == 0 else (1, 6):
            bar(r[q], r[q + 1], (k, q))
    for k, (a, b) in enumerate(zip(C, C[1:])):
        for q in range(1, 8):
            if not (k == 2 and q in (3, 4, 5)):
                bar(a[q], b[q], (k, q, 'l'))
    # the step between the glass and the roof of the cabin
    e, r3 = C[3], R[3]
    for sg, (E, H) in ((1, (e[:5], r3[7:11])), (-1, (e[:3:-1], r3[13:9:-1]))):
        for q in range(4):
            pts = [E[q], E[q + 1], H[q], H[q]] if q == 0 else [E[q], E[q + 1], H[q], H[q - 1]]
            face(f, pts, _P(0, 2, 2.8), SKIN, shade(A_WHITE, 'step', sg, q, by=0.05))
    # the tub: floor, walls, the wall to the engine, the wall to the cabin
    yc, ss = 0.95, (1.95, 2.45, 3.43)
    S = [[_P(sg * sill(s)[0], sill(s)[1], s) for s in ss] for sg in (1, -1)]
    B = [[_P(sg * (sill(s)[0] - 0.06), yc, s) for s in ss] for sg in (1, -1)]
    dark = (0.16, 0.19, 0.17)
    for k in (0, 1):
        for sd in (0, 1):
            face(f, [B[sd][k], B[sd][k + 1], S[sd][k + 1], S[sd][k]], _P(0, 1.3, 2.7), METAL, shade(dark, 'tub', k, sd), to=True)
        face(f, [B[0][k], B[1][k], B[1][k + 1], B[0][k + 1]], _P(0, -1, 2.7), METAL, (0.10, 0.10, 0.10))
    face(f, [B[0][0], h[7], h[8], h[9], h[10], h[11], h[12], h[13], B[1][0]], _P(0, 1.4, 2.7), METAL, dark, to=True)
    w = [_P(x, y, 3.43) for x, y, _ in ring(3.43)]
    face(f, [B[0][2]] + w + [B[1][2]], _P(0, 1.4, 2.7), METAL, shade(PRIMER, 'cw'), to=True)
    # the panel, two seats, two yokes
    _bx(f, -0.58, 1.14, 2.0, 0.58, 1.60, 2.10, METAL, (0.045, 0.045, 0.05))
    for sg in (-1, 1):
        x0, x1 = sorted((sg * 0.18, sg * 0.60))
        _bx(f, x0, yc, 2.78, x1, 1.20, 3.16, METAL, shade((0.16, 0.12, 0.08), 'seat', sg), skip='y')
        _bx(f, x0, 1.20, 3.08, x1, 1.86, 3.17, METAL, shade((0.16, 0.12, 0.08), 'back', sg), skip='y')
        f.rod(_P(sg * 0.39, yc, 2.30), _P(sg * 0.39, 1.46, 2.52), 0.018, METAL, STEEL, 3, cap=False)
        f.rod(_P(sg * 0.25, 1.46, 2.52), _P(sg * 0.53, 1.46, 2.52), 0.018, METAL, BLACK, 3)


def _an2_engine(f):
    """The cowling with its gills, the nine cylinders in it, the gear case, the exhaust, the oil cooler."""
    a, b = _P(0, 1.04, 0.30), _P(0, 1.04, 1.5)

    def cowl(k, q):
        if k in (0, 5):
            return (0.05, 0.05, 0.05)
        if k == 4:                                                   # the gills: bare, burnt, some bent
            return shade((0.40, 0.38, 0.34), 'gill', q, by=0.35)
        c = A_GREEN if k == 1 else A_YELLOW
        return shade(tuple(v * (0.55 if q in (11, 12, 13) and k > 1 else 1) for v in c), 'cowl', k, q, by=0.07)
    lathe(f, a, b, [(0.30, 0.67), (0.0, 0.54), (0.06, 0.665), (0.42, 0.725), (0.98, 0.72), (1.10, 0.75), (1.0, 0.62)], 16, SKIN, cowl)
    lathe(f, a, b, [(0.30, 0.0), (0.30, 0.67)], 16, RUST, (0.5, 0.5, 0.5))
    lathe(f, a, b, [(-0.16, 0.0), (-0.16, 0.06), (-0.02, 0.09), (0.02, 0.21), (0.16, 0.27), (0.30, 0.27)], 9, METAL, lambda k, q: shade((0.20, 0.21, 0.22), 'case', k, q, by=0.15))
    for k in range(9):
        t = 2 * math.pi * k / 9 + math.pi / 2
        c, s = math.cos(t), math.sin(t)
        f.rod(_P(0.24 * c, 1.04 + 0.24 * s, 0.44), _P(0.61 * c, 1.04 + 0.61 * s, 0.44), 0.088, METAL, shade((0.10, 0.10, 0.10), 'cyl', k, by=0.3), 5, cap=False)
        f.rod(_P(0.26 * c, 1.04 + 0.26 * s, 0.33), _P(0.56 * c, 1.04 + 0.56 * s, 0.37), 0.014, METAL, STEEL, 3, cap=False)
    f.rod(_P(-0.52, 0.56, 1.25), _P(-0.80, 0.42, 2.25), 0.055, RUST, (1, 1, 1), 6)
    _bx(f, -0.20, 0.14, 1.02, 0.20, 0.42, 1.66, SKIN, shade(tuple(0.6 * v for v in A_YELLOW), 'oil'))


def _an2_prop(f):
    """Four blades of 1.8 m: the two that met the ground are bent back."""
    hub = np.array(_P(0, 1.04, 0.13))
    lathe(f, _P(0, 1.04, 0.02), _P(0, 1.04, 0.3), [(0, 0), (0, 0.09), (0.05, 0.14), (0.20, 0.14)], 8, METAL, (0.14, 0.14, 0.15))
    aft = np.array((0.0, 0.0, -1.0))
    for q, (ang, bend) in enumerate(((50, 0.0), (140, 0.25), (230, 1.25), (320, 0.85))):
        t = math.radians(ang)
        er, et = np.array((math.cos(t), math.sin(t), 0.0)), np.array((-math.sin(t), math.cos(t), 0.0))
        p, rings = hub + 0.11 * er, []
        for k, (l, ch, th, bk, pitch) in enumerate(((0.0, 0.11, 0.09, 0, 0.9), (0.42, 0.27, 0.05, 0, 0.6), (0.50, 0.29, 0.035, 0.3, 0.45), (0.42, 0.24, 0.026, 0.7, 0.35), (0.35, 0.09, 0.015, 1.0, 0.3))):
            d = math.cos(bend * bk) * er + math.sin(bend * bk) * aft
            p = p + l * d
            cv = math.cos(pitch) * et - math.sin(pitch) * aft
            nv = np.cross(d, cv)
            nv /= np.linalg.norm(nv)
            rings.append([tuple(p + ch / 2 * cv), tuple(p + th / 2 * nv), tuple(p - ch / 2 * cv), tuple(p - th / 2 * nv)])
        loft(f, rings, METAL, lambda k, j: shade((0.55, 0.42, 0.10) if k == 3 else (0.07, 0.07, 0.075), 'blade', q, k, j, by=0.15))
        face(f, rings[-1], np.mean(rings[-2], 0), METAL, (0.5, 0.4, 0.1))


def _strut(f, sg):
    """The strut between the wings: a plate that is narrow in the middle. And the wires."""
    x = sg * 4.55
    yl, yu = _yl(x) + 0.10, _yu(x) - 0.04
    ym = (yl + yu) / 2
    tint = shade((0.55, 0.43, 0.16), 'strut', sg, by=0.08)
    for T in ([(3.75, yl), (4.75, yl), (4.40, ym), (3.95, ym)], [(3.95, ym), (4.40, ym), (4.35, yu), (3.15, yu)]):
        pa, pb = [_P(x - 0.035, y, s) for s, y in T], [_P(x + 0.035, y, s) for s, y in T]
        c = np.mean(pa + pb, 0)
        face(f, pa, c, METAL, tint)
        face(f, pb, c, METAL, tint)
        for e in (1, 3):
            face(f, [pa[e], pa[(e + 1) % 4], pb[(e + 1) % 4], pb[e]], c, METAL, tint)
    wire = lambda a, b: f.rod(a, b, 0.011, METAL, (0.34, 0.35, 0.36), 3, cap=False)
    wire(_P(sg * 0.89, 0.56, 3.78), _P(sg * 4.47, yu + 0.02, 3.45))
    wire(_P(sg * 0.89, 0.54, 4.66), _P(sg * 4.47, yu + 0.02, 4.25))
    wire(_P(sg * 0.92, 2.17, 3.55), _P(sg * 4.47, yl - 0.02, 4.05))


def _an2_wings(f):
    """The upper wing (its left part ends behind the strut), the two lower wings, the struts, the wires, the spray pipe."""
    U = _wing(f, [_ru(4.95), _ru(0.0), _ru(-5.7)], 'u1')
    _stump(f, U[0], (1, 0, 0), 'us')
    _rib(f, (5.26, _yu(5.26) - 0.07, SU + 0.06, CU * 0.97), (1, 0, 0), 'ur')
    _bay(f, _ru(-5.7), _ru(-6.9), (0.5,), 'ub')
    _wing(f, [_ru(-6.9), _ru(-8.3), _ru(-8.78, 0.84), _ru(-9.1, 0.42, 0.6)], 'u2')
    _wing(f, [_rl(-0.84), _rl(-3.6), _rl(-6.4), _rl(-6.85, 0.84), _rl(-7.1, 0.42, 0.6)], 'l1')
    _wing(f, [_rl(0.84), _rl(2.9), _rl(4.9)], 'l2')
    _bay(f, _rl(4.9), _rl(6.1), (0.5,), 'lb', hang=0.4)
    _wing(f, [_rl(6.1), _rl(6.5), _rl(6.85, 0.84), _rl(7.1, 0.42, 0.6)], 'l3')
    for sg in (-1, 1):
        _strut(f, sg)
        # the spray pipe under the trailing edge, on its hangers; the left one is torn off half way
        y = lambda x: _yl(x) - 0.19
        end = 6.7 if sg < 0 else 3.9
        f.rod(_P(sg * 0.95, y(0.95), 5.22), _P(sg * end, y(end), 5.22), 0.018, METAL, shade(ZINC, 'pipe', sg), 4)
        for x in (1.3, 2.6, 3.8, 5.2, 6.5):
            if x < end:
                f.rod(_P(sg * x, y(x) + 0.11, 5.22), _P(sg * x, y(x), 5.22), 0.01, METAL, STEEL, 3, cap=False)
    f.rod(_P(3.9, _yl(3.9) - 0.19, 5.22), _P(5.1, _yl(5.1) - 0.27, 5.5), 0.018, METAL, shade(ZINC, 'pipe', 2), 4)


def _an2_tail(f):
    """The fin, the rudder with most of its cloth gone, the tailplane on its struts."""
    lv = ((1.74, 9.45, 0.075), (3.0, 10.25, 0.06), (3.75, 10.82, 0.045), (4.0, 11.05, 0.03))
    hinge = 11.40
    fin = [[_P(0, y, le), _P(t, y, le + 0.45 * (hinge - le)), _P(0.022, y, hinge), _P(-0.022, y, hinge), _P(-t, y, le + 0.45 * (hinge - le))] for y, le, t in lv]
    loft(f, fin, SKIN, lambda k, q: shade(A_YELLOW if k == 2 else A_GREEN if k == 1 and q in (0, 4) and False else A_WHITE, 'fin', k, q, by=0.06))
    face(f, fin[-1], np.mean(fin[-2], 0), SKIN, A_YELLOW)
    # the rudder, turned to the left
    c, s = math.cos(0.42), math.sin(0.42)
    Q = lambda u, y: _P(u * s, y, hinge + 0.02 + u * c)
    edge = [(0.0, 1.15), (0.74, 1.20), (0.97, 1.9), (1.0, 2.7), (0.86, 3.5), (0.5, 3.95), (0.0, 4.0)]
    f.rod(Q(0, 1.15), Q(0, 4.03), 0.03, METAL, shade(DURAL, 'post'), 5)
    for k, (a, b) in enumerate(zip(edge, edge[1:])):
        f.rod(Q(*a), Q(*b), 0.02, METAL, shade(DURAL, 'edge', k), 4, cap=False)

    def reach(y):
        for (ua, ya), (ub, yb) in zip(edge[1:], edge[2:]):
            if ya <= y <= yb:
                return ua + (ub - ua) * (y - ya) / (yb - ya)
    ribs = (1.55, 1.95, 2.35, 2.75, 3.15, 3.55)
    for y in ribs:
        f.rod(Q(0, y), Q(reach(y), y), 0.012, METAL, DURAL, 3, cap=False)
    ys = (1.2,) + ribs
    for k, (ya, yb) in enumerate(zip(ys, ys[1:])):                   # the cloth that is left
        if k in (0, 1):
            sheet(f, [Q(0.03, ya), Q(reach(ya) - 0.02, ya), Q(reach(yb) - 0.02, yb), Q(0.03, yb)], SKIN, shade(A_YELLOW, 'rud', k, by=0.08), 0.03)
        elif k in (3, 5):
            sheet(f, [Q(0.03, ya), Q(reach(ya) * (0.75 if k == 3 else 0.4), ya), Q(0.03, yb)], SKIN, shade(A_YELLOW, 'rud', k, by=0.08), 0.03)
    # the tailplane: one piece through the fin
    def tp(x, le, ch, th):
        return [_P(x, 2.02 + ch * th * v, le + ch * u) for u, v in TAIL_FOIL]
    T = [tp(3.6, 10.45, 0.62, 0.7), tp(3.2, 9.98, 1.32, 1.0), tp(0.0, 9.58, 1.86, 1.0), tp(-3.2, 9.98, 1.32, 1.0), tp(-3.6, 10.45, 0.62, 0.7)]
    loft(f, T, SKIN, lambda k, q: shade(A_YELLOW if q in (2, 3) else A_WHITE if q < 2 else A_UNDER, 'tp', k, q, by=0.06))
    face(f, T[0], np.mean(T[1], 0), SKIN, A_WHITE)
    face(f, T[-1], np.mean(T[-2], 0), SKIN, A_WHITE)
    for sg in (-1, 1):
        f.rod(_P(sg * 0.30, 1.02, 10.5), _P(sg * 1.75, 1.975, 10.5), 0.022, METAL, shade((0.55, 0.43, 0.16), 'ts', sg), 4, cap=False)


def _an2_gear(f, g):
    """The right leg stands. The left one broke off: its wheel lies under the nose of the lower wing. The tail wheel."""
    leg = (0.55, 0.43, 0.16)
    hub = _P(-1.50, -0.95, 2.5)
    tyre(f, _P(-1.68, -0.95, 2.5), (1, 0, 0), 0.40, 0.26, 12, hub=(0.32, 0.30, 0.22))
    f.rod(_P(-0.78, 0.42, 3.0), hub, 0.05, METAL, shade(leg, 'leg', 1), 6, cap=False)
    f.rod(_P(-0.12, 0.10, 2.15), hub, 0.035, METAL, shade(leg, 'leg', 2), 5, cap=False)
    f.rod(_P(-0.12, 0.06, 2.95), hub, 0.035, METAL, shade(leg, 'leg', 3), 5, cap=False)
    f.rod(hub, _P(-1.58, -0.95, 2.5), 0.06, METAL, STEEL, 6, cap=False)
    # the tail wheel in its fork
    tyre(f, _P(0, 0.55, 10.85), (1, 0, 0), 0.235, 0.16, 10, hub=(0.32, 0.30, 0.22))
    for sg in (-1, 1):
        f.rod(_P(sg * 0.11, 0.92, 10.6), _P(sg * 0.11, 0.55, 10.85), 0.022, METAL, STEEL, 4, cap=False)
    # the broken leg, in the measures of the field
    a1, a2, a3 = f.at(_P(0.78, 0.42, 3.0)), f.at(_P(0.12, 0.10, 2.15)), f.at(_P(0.12, 0.06, 2.95))
    w = (a1[0] + 1.28, 0.27, a1[2] + 0.42)
    ax = np.array((0.42, 0.88, 0.16))
    ax /= np.linalg.norm(ax)
    tyre(g, w, ax, 0.40, 0.26, 12, hub=(0.32, 0.30, 0.22), flat=0.96)
    top = tuple(np.add(w, ax * 0.2))
    knee = (a1[0] + 0.55, a1[1] - 0.25, a1[2] + 0.3)
    g.rod(a1, knee, 0.05, METAL, shade(leg, 'leg', 4), 6)
    g.rod(knee, top, 0.045, METAL, shade(STEEL, 'leg', 5), 6)
    g.rod(a2, (a2[0] + 0.75, a2[1] - 0.5, a2[2] + 0.1), 0.035, METAL, shade(leg, 'leg', 6), 5)
    g.rod(a3, top, 0.035, METAL, shade(leg, 'leg', 7), 5)


def _an2_belly(f):
    """The spreader of the hopper under the belly."""
    M = [[_P(x, y, s) for x, s in ((-a, s0), (a, s0), (a, s1), (-a, s1))] for a, y, s0, s1 in ((0.30, 0.03, 4.0, 4.5), (0.42, -0.14, 3.95, 4.9), (0.56, -0.22, 4.6, 5.55))]
    loft(f, M, METAL, lambda k, q: shade(ZINC, 'spr', k, q, by=0.12))
    face(f, M[2], np.mean(M[1], 0), METAL, (0.05, 0.05, 0.05))


def _an2_field(g, f):
    """Beside the wreck: the upper left wing, the door of the cabin, two boards up to the sill, two drums of the chemical."""
    b = Frame(g, *BROKEN)
    # in the frame of the wing piece: x along the span from the break, s to the tail from its nose
    rb = lambda x, k=1.0, t=1.0: (x, 0.10 + (1 - k) * 0.03, CU * (1 - k) * 0.35, CU * k, t)
    A = _wing(b, [rb(0.32), rb(1.25)], 'b1')
    _stump(b, A[0], (-1, 0, 0), 'bs', hang=0.2)
    _bay(b, rb(1.25), rb(2.45), (0.5,), 'bb', hang=0.2)
    _wing(b, [rb(2.45), rb(3.35), rb(3.83, 0.84), rb(4.15, 0.42, 0.6)], 'b2')
    # the door: it lies with its outside up, a window in it
    d = Frame(g, _ry(-0.5) @ _rx(0.03), (3.55, 0.0, -3.1))
    for k, (z0, z1, c) in enumerate(((-0.78, -0.27, A_YELLOW), (-0.27, -0.03, A_GREEN), (-0.03, 0.78, A_WHITE))):
        d.box(-0.72, -0.03, z0, 0.72, 0.045, z1, SKIN, shade(c, 'door', k, by=0.06), skip='y' + ('Z' if k < 2 else '') + ('z' if k else ''))
    o = [(0.17 * math.cos(t), 0.20 * math.sin(t) + 0.32) for t in (math.pi / 4 * q + math.pi / 8 for q in range(8))]
    lo, hi = [(x, 0.045, z) for x, z in o], [(0.86 * x, 0.063, 0.86 * (z - 0.32) + 0.32) for x, z in o]
    loft(d, [lo, hi], METAL, (0.62, 0.62, 0.58))
    face(d, hi, (0, -1, 0.32), METAL, (0.045, 0.06, 0.07))
    # two boards from the grass up to the sill of the door
    s0, s1 = f.at(_P(0.83, 0.285, 6.45)), f.at(_P(0.83, 0.285, 6.85))
    for k, p in enumerate((s0, s1)):
        beam(g, (p[0] + 1.75, -0.12, p[2] - 0.12 + 0.1 * k), (p[0] - 0.02, p[1] - 0.02, p[2]), 0.24, 0.04, WOOD, shade((0.62, 0.56, 0.48), 'ramp', k))
    # the drums
    for k, (x, z, lie) in enumerate(((3.1, 1.25, False), (3.9, 1.1, True))):
        a, e = ((x, -0.12, z), (x, 1, z)) if not lie else ((x, 0.24, z), (x + 0.6, 0.27, z + 0.75))
        lathe(g, a, e, [(0, 0), (0, 0.285), (0.40, 0.285), (0.42, 0.30), (0.44, 0.285), (0.98, 0.285), (0.98, 0.27), (0.96, 0)], 10, RUST if k else METAL,
              (lambda j, q: shade((1, 1, 1), 'dr', j, q, by=0.2)) if k else (lambda j, q: shade((0.10, 0.19, 0.24) if q % 5 else (0.16, 0.10, 0.06), 'dr', j, q, by=0.15)))


def an2(g):
    """The wreck of the farm's crop duster in a fallow field: 12.4 m long, 18.2 m over the upper wing. The left leg broke,
    it leans on its left lower wing; the outer part of the upper left wing lies beside it. Somebody slept in the cabin."""
    f = Frame(g, AN2_R, AN2_T)
    R = _an2_hull(f)
    xf, yf = _an2_cabin(f, R)
    _an2_inside(f, xf, yf)
    _an2_cockpit(f, R)
    _an2_engine(f)
    _an2_prop(f)
    _an2_wings(f)
    _an2_tail(f)
    _an2_gear(f, g)
    _an2_belly(f)
    _an2_field(g, f)


def _an2_col():
    f = _Pose(AN2_R, AN2_T)
    c = lambda x0, y0, s0, x1, y1, s1, **k: cells(f, x0, y0, -s1, x1, y1, -s0, **k)
    yf = _inner(3.45)[3][1]
    out = c(-0.78, yf - 0.3, 3.45, 0.86, yf, 7.65, nx=3, nz=7, walk=True)                       # the floor of the cabin
    out += c(-0.95, yf, 3.45, -0.84, 2.45, 7.65, ny=3, nz=2) + c(0.84, yf, 3.45, 0.95, 2.45, 6.15, ny=3)     # its walls; the door is open
    out += c(-0.9, yf, 3.3, 0.9, 2.45, 3.45, ny=2) + c(-0.9, yf, 7.65, 0.9, 2.45, 7.8, ny=2)
    out += c(-0.7, 2.45, 3.3, 0.7, 2.6, 7.8, nx=2, nz=5)                                       # a lid, higher than the real roof
    out += c(-0.55, yf, 3.6, 0.55, 1.7, 4.7) + c(0.46, yf, 4.85, 0.84, yf + 0.44, 6.05, nz=2) + c(-0.72, yf, 4.74, -0.34, yf + 0.32, 5.08)
    out += c(-0.72, 0.3, 0.3, 0.72, 1.8, 1.5) + c(-0.9, 0.1, 1.5, 0.9, 2.45, 3.3, nz=2)            # the engine, the cockpit
    out += c(-0.7, 0.3, 7.8, 0.7, 2.15, 9.0) + c(-0.5, 0.6, 9.0, 0.5, 2.1, 10.4) + c(-0.12, 1.0, 10.4, 0.25, 4.0, 12.4, ny=3)
    for k in range(6):                                                                         # the left lower wing goes down to the ground
        a, b = 0.9 + k * 1.03, 0.9 + (k + 1) * 1.03
        out += c(a, _yl(a) - 1.5, SL, b, _yl(b) + 0.2, SL + CL)
    for k in range(3):                                                                         # the right one: its inner half is lower than a head
        a, b = -0.9 - (k + 1) * 0.9, -0.9 - k * 0.9
        out += c(a, _yl(b) - 0.1, SL, b, _yl(b) + 0.2, SL + CL)
    out += c(4.5, 0.7, 3.5, 4.6, 2.45, 4.75, ny=3)                                              # the left strut
    out += c(0.2, 1.9, 9.7, 3.5, 2.1, 11.4, nx=3) + c(-3.5, 1.9, 9.7, -0.2, 2.1, 11.4, nx=3)       # the tailplane
    out += c(-1.85, -1.35, 2.1, -1.45, -0.4, 2.9) + c(-1.45, -0.9, 2.2, -0.1, 0.3, 3.0, nx=2)     # the right leg
    w = f.at(_P(0.78, 0.42, 3.0))
    out += [tuple(round(v, 2) for v in (w[0] + 0.8, 0, w[2], w[0] + 1.75, 0.55, w[2] + 0.85))]
    out += cells(_Pose(*BROKEN), 0.3, -0.2, -CU, 4.1, 0.28, 0.0, nx=4, walk=True)
    out += [(2.8, 0, 0.95, 3.4, 0.86, 1.55), (3.75, 0, 0.95, 4.7, 0.56, 2.0)]
    # the boards up to the sill
    s0 = f.at(_P(0.83, 0.285, 6.65))
    for k in range(3):
        out.append(tuple(round(v, 2) for v in (s0[0] + 0.55 * k, 0, s0[2] - 0.4, s0[0] + 0.55 * (k + 1) + 0.02, max(0.06, s0[1] * (1 - (k + 0.5) / 3.2)), s0[2] + 0.45)))
    return out


class _Pose:
    def __init__(self, R, t):
        self.R, self.t = np.asarray(R, np.float64), np.asarray(t, np.float64)

    def at(self, p):
        return tuple(float(v) for v in self.R @ np.asarray(p, np.float64) + self.t)


# ============================================================================= the field kitchen

OLIVE = (0.105, 0.125, 0.065)


def field_kitchen(g):
    """An army field kitchen on one axle: four boilers under round lids, a fire door under each, the folding chimney up,
    the tow bar on its leg. Split wood, a block with an axe, a pail; the ladle lies on the deck."""
    f = Frame(g, t=(0, -0.05, 0))                                    # the wheels stand 5 cm in the soft ground
    for sg in (-1, 1):
        tyre(f, (sg * 0.80, 0.42, 0), (sg, 0, 0), 0.42, 0.21, 12, hub=shade(OLIVE, 'hub', sg))
        f.box(sg * 0.5 - 0.03, 0.44, -0.45, sg * 0.5 + 0.03, 0.50, 0.45, RUST, (1, 1, 1), skip='Y')    # the spring
        f.box(sg * 0.52 - 0.04, 0.50, -1.05, sg * 0.52 + 0.04, 0.58, 1.05, RUST, (0.8, 0.8, 0.8), skip='Y')
        # the mudguard: a bent sheet
        pts = [(0.47 * math.cos(t), 0.42 + 0.47 * math.sin(t)) for t in (math.radians(15 + 30 * q) for q in range(6))]
        for k, ((za, ya), (zb, yb)) in enumerate(zip(pts, pts[1:])):
            x0, x1 = sorted((sg * 0.66, sg * 0.93))
            sheet(f, [(x0, ya, za), (x1, ya, za), (x1, yb, zb), (x0, yb, zb)], METAL, shade(OLIVE, 'mud', sg, k, by=0.1), 0.014)
    f.rod((-0.70, 0.42, 0), (0.70, 0.42, 0), 0.035, RUST, (1, 1, 1), 6, cap=False)
    for z in (-1.0, 1.0):
        f.box(-0.48, 0.50, z - 0.04, 0.48, 0.58, z + 0.04, RUST, (0.8, 0.8, 0.8), skip='xXY')
    # the body: soot over the fire doors
    X, Z, y0, y1, y2 = 0.62, 0.98, 0.58, 1.22, 1.26
    rect = lambda x, z, y: [(-x, y, -z), (x, y, -z), (x, y, z), (-x, y, z)]
    B = [rect(X, Z, y0), rect(X, Z, y1), rect(X - 0.04, Z - 0.04, y2)]
    loft(f, B, METAL, lambda k, q: shade(OLIVE, 'body', k, q, by=0.08), skip={(0, 1), (0, 3)})
    face(f, B[2], (0, 0, 0), METAL, shade(OLIVE, 'deck', by=0.05))
    face(f, B[0], (0, 1, 0), METAL, (0.03, 0.03, 0.03))
    zs, ys, fires = (-0.98, -0.72, -0.32, -0.08, 0.32, 0.98), (y0, 0.90, 1.07, y1), (-0.52, 0.12)
    for sg in (-1, 1):
        for i, (za, zb) in enumerate(zip(zs, zs[1:])):
            for j, (ya, yb) in enumerate(zip(ys, ys[1:])):
                k = (1.0, 0.30, 0.55)[j] if i in (1, 3) else (1.0, 0.8, 0.9)[j]
                face(f, [(sg * X, ya, za), (sg * X, ya, zb), (sg * X, yb, zb), (sg * X, yb, za)], (0, 1, 0), METAL, shade(tuple(v * k for v in OLIVE), 'side', sg, i, j, by=0.08))
        for k, zc in enumerate(fires):
            x0, x1 = sorted((sg * X, sg * (X + 0.025)))
            ajar = sg > 0 and k == 1
            if ajar:                                                 # one door stands open: black inside
                x0, x1 = sorted((sg * X, sg * (X + 0.006)))
                f.box(x0, 0.655, zc - 0.135, x1, 0.845, zc + 0.135, METAL, SOOT, skip='x')
                f.box(0, 0.64, 0, 0.30, 0.86, 0.022, RUST, (0.45, 0.45, 0.45), at=(X + 0.008, 0, zc - 0.155, 0.45))
            else:
                f.box(x0, 0.64, zc - 0.15, x1, 0.86, zc + 0.15, RUST, (0.5, 0.5, 0.5), skip='X' if sg < 0 else 'x')
                a0, a1 = sorted((sg * (X + 0.025), sg * (X + 0.05)))
                f.box(a0, 0.735, zc + 0.07, a1, 0.765, zc + 0.14, METAL, STEEL, skip='X' if sg < 0 else 'x')
            a0, a1 = sorted((sg * X, sg * (X + 0.02)))
            f.box(a0, 0.595, zc - 0.11, a1, 0.625, zc + 0.11, RUST, (0.35, 0.35, 0.35), skip='X' if sg < 0 else 'x')      # the ash slide
    # the boilers: three lids shut with their screws, one lid up
    lid = [(0, 0.27), (0.04, 0.265), (0.085, 0.20), (0.11, 0.09), (0.115, 0)]
    alu = (0.40, 0.41, 0.39)
    for k, (x, z) in enumerate(((-0.30, -0.52), (0.30, -0.52), (-0.30, 0.12), (0.30, 0.12))):
        if k == 0:
            lathe(f, (x, y2, z), (x, 2, z), [(0, 0.27), (0.05, 0.27), (0.05, 0.235), (0.02, 0.235), (0.02, 0)], 10, METAL, lambda j, q: SOOT if j == 3 else (0.12, 0.12, 0.11) if j == 2 else shade(alu, 'rim', q, by=0.1))
            c = (x - 0.33, y2 + 0.30, z)
            lathe(f, c, (c[0] - 0.985, c[1] - 0.17, z), [(0, 0)] + lid, 10, METAL, lambda j, q: (0.16, 0.16, 0.15) if j == 0 else shade(alu, 'lid', k, j, q, by=0.1))
            continue
        lathe(f, (x, y2, z), (x, 2, z), lid, 10, METAL, lambda j, q: shade(tuple(v * 0.8 for v in OLIVE) if j == 0 else alu, 'lid', k, j, q, by=0.1))
        f.box(x - 0.07, y2 + 0.113, z - 0.012, x + 0.07, y2 + 0.145, z + 0.012, METAL, STEEL, skip='y')
        for sg in (-1, 1):
            f.box(x - 0.02, y2, z + sg * 0.285 - 0.02, x + 0.02, y2 + 0.07, z + sg * 0.285 + 0.02, METAL, STEEL, skip='y')
    # the chimney: a sleeve with a hinge, the pipe, its hat; a stay
    f.box(-0.13, y2, 0.66, 0.13, y2 + 0.07, 0.92, METAL, shade(tuple(v * 0.6 for v in OLIVE), 'cb'), skip='y')
    lathe(f, (0, y2 + 0.07, 0.79), (0.035, 3.33, 0.77), [(0, 0.092), (0.32, 0.092), (0.32, 0.075), (1.83, 0.075), (1.83, 0.12), (1.93, 0)], 8, RUST,
          lambda j, q: (0.45, 0.45, 0.45) if j < 2 else tuple(v * (0.9 - 0.12 * (j - 2)) for v in (0.8, 0.8, 0.8)))
    f.rod((0.03, 2.45, 0.71), (0.45, y2, 0.30), 0.009, METAL, STEEL, 3, cap=False)
    # the box of the cook in front, the step board behind
    f.box(-0.46, 0.62, 0.98, 0.46, 0.96, 1.27, METAL, shade(OLIVE, 'box', by=0.06), skip='z')
    f.box(-0.48, 0.96, 0.975, 0.48, 0.985, 1.29, METAL, shade(tuple(v * 0.8 for v in OLIVE), 'boxlid'), skip='y')
    f.box(-0.60, 0.43, -1.33, 0.60, 0.465, -1.03, WOOD, shade((0.55, 0.5, 0.42), 'step'))
    for x in (-0.5, 0.5):
        f.rod((x, 0.52, -1.0), (x, 0.43, -1.3), 0.018, RUST, (1, 1, 1), 3, cap=False)
        g.rod((x, 0.47, -1.02), (x * 1.12, -0.18, -1.16), 0.024, RUST, (1, 1, 1), 4, cap=False)              # the rear props
    # the tow bar, its eye, its leg
    for sg in (-1, 1):
        beam(f, (sg * 0.50, 0.54, 0.98), (sg * 0.04, 0.56, 2.28), 0.07, 0.07, RUST, (0.9, 0.9, 0.9))
    beam(f, (0, 0.56, 2.12), (0, 0.56, 2.40), 0.10, 0.06, RUST, (0.8, 0.8, 0.8))
    for q in range(6):
        a, b = math.pi / 3 * q, math.pi / 3 * (q + 1)
        f.rod((0.07 * math.cos(a), 0.56, 2.46 + 0.07 * math.sin(a)), (0.07 * math.cos(b), 0.56, 2.46 + 0.07 * math.sin(b)), 0.017, RUST, (0.7, 0.7, 0.7), 3, cap=False)
    g.rod((0, 0.0, 1.98), (0, 0.49, 1.98), 0.03, RUST, (1, 1, 1), 5, cap=False)
    g.box(-0.10, -0.15, 1.88, 0.10, 0.03, 2.08, RUST, (0.8, 0.8, 0.8), skip='y')
    # the ladle on the deck
    lathe(f, (0, y2, -0.2), (0, 2, -0.2), [(0, 0.03), (0.05, 0.078), (0.05, 0.064), (0.035, 0.0)], 6, METAL, lambda j, q: (0.18, 0.18, 0.17) if j == 2 else alu)
    f.rod((0.07, y2 + 0.046, -0.2), (0.50, y2 + 0.10, -0.31), 0.008, METAL, alu, 3)
    # split birch by the wheel, some in a heap; the block with the axe; a pail
    k = 0
    for row, n in enumerate((4, 3, 2)):
        for q in range(n):
            x = -1.62 + 0.15 * q + 0.075 * row
            g.rod((x, 0.0 + 0.125 * row, -0.55 + 0.05 * h01(k)), (x + 0.03 * (h01(k, 1) - 0.5), 0.0 + 0.125 * row, -0.02 + 0.05 * h01(k, 2)), 0.07, WOOD, shade((0.86, 0.80, 0.70) if h01(k, 3) < 0.6 else (0.62, 0.45, 0.32), k), 5)
            k += 1
    for q, (a, b) in enumerate((((-1.25, 0.03, 0.25), (-1.0, 0.03, 0.68)), ((-1.5, 0.03, 0.3), (-1.42, 0.05, 0.8)), ((-1.75, 0.02, 0.1), (-1.25, 0.16, 0.45)))):
        g.rod(a, b, 0.065, WOOD, shade((0.8, 0.72, 0.6), 'log', q), 5)
    g.tube(-1.55, -1.25, -0.15, 0.42, 0.21, 0.20, WOOD, (0.55, 0.47, 0.38), 8)
    g.rod((-1.52, 0.50, -1.22), (-1.12, 0.78, -1.05), 0.016, WOOD, (0.7, 0.6, 0.45), 4)
    g.box(0, -0.06, -0.012, 0.09, 0.07, 0.012, METAL, STEEL, at=(-1.58, 0.44, -1.25, -0.4))
    lathe(g, (1.35, -0.12, -0.75), (1.35, 1, -0.75), [(0, 0.105), (0.40, 0.15), (0.40, 0.138), (0.16, 0.11), (0.16, 0)], 8, METAL, lambda j, q: (0.1, 0.1, 0.1) if j == 3 else shade(ZINC, 'pail', j, q, by=0.1))


# ============================================================================= the wagon of a field crew

W_X, W_Z, W_T, W_FLOOR = 3.0, 1.2, 0.06, 0.42
W_R, W_YC, W_OVER = 2.41, 0.11, 1.32                                  # the roof: a part of a circle, 12 cm over the long walls
W_DOOR, W_WIN, W_WINY = (1.0, 1.8), ((-2.2, -1.4), (-0.6, 0.2)), (1.22, 1.92)


def _arc(r, n=10):
    t = math.asin(W_OVER / W_R)
    return [(r * math.sin(-t + 2 * t * k / n), W_YC + r * math.cos(-t + 2 * t * k / n)) for k in range(n + 1)]


def _under(z):
    """The height of the underside of the roof at z."""
    a = _arc(W_R)
    for (za, ya), (zb, yb) in zip(a, a[1:]):
        if za <= z <= zb:
            return ya + (yb - ya) * (z - za) / (zb - za)


def _window(g, P, a0, a1, v0, v1, key, broken=False):
    """The trim outside, the glass with a bar; a broken one has splinters and a board nailed over it."""
    trim = shade((0.80, 0.78, 0.70), 'trim', key, by=0.06)
    wbox(g, P, a0 - 0.05, v1, -0.018, a1 + 0.05, v1 + 0.05, 0.0, BOARDS, trim, ('d1',))
    wbox(g, P, a0 - 0.07, v0 - 0.05, -0.04, a1 + 0.07, v0, 0.0, BOARDS, trim, ('d1',))
    wbox(g, P, a0 - 0.05, v0, -0.018, a0, v1, 0.0, BOARDS, trim, ('d1', 'v0', 'v1'))
    wbox(g, P, a1, v0, -0.018, a1 + 0.05, v1, 0.0, BOARDS, trim, ('d1', 'v0', 'v1'))
    am = (a0 + a1) / 2
    wbox(g, P, am - 0.02, v0, 0.012, am + 0.02, v1, 0.048, BOARDS, trim, ('v0', 'v1'))
    if not broken:
        for a, b in ((a0, am - 0.02), (am + 0.02, a1)):
            g.quad([P(a, v0, 0.03), P(b, v0, 0.03), P(b, v1, 0.03), P(a, v1, 0.03)], FILM, shade(GLASS, 'glass', key, a, by=0.08))
        return
    for pts in ([(a0, v0), (a0 + 0.22, v0), (a0, v0 + 0.3)], [(am - 0.02, v1), (am - 0.02, v1 - 0.34), (am - 0.2, v1)], [(a1, v0), (a1, v0 + 0.16), (a1 - 0.3, v0)], [(am + 0.02, v1), (a1, v1), (am + 0.02, v1 - 0.2)]):
        g.quad([P(a, v, 0.03) for a, v in pts], FILM, GLASS)
    wbox(g, P, a0 - 0.12, v0 + 0.30, -0.05, a1 + 0.10, v0 + 0.42, -0.025, BOARDS, (0.62, 0.60, 0.55), ('d1',))


def wagon(g):
    """The living wagon of a field crew: 6 x 2.4 m on four small iron wheels, sheet metal on the long walls, boards at the
    ends, a round roof. The door in the front wall is open; inside two bunks, a table, a round stove with its pipe."""
    X, Z, T, yf, yb = W_X, W_Z, W_T, W_FLOOR, W_FLOOR - 0.04
    yo, yi = _under(Z), _under(Z - T)
    blue, red, ply = (0.34, 0.52, 0.50), (0.78, 0.40, 0.28), (0.98, 0.88, 0.68)
    out = (SKIN, lambda a, y: shade(tuple(v * (0.72 if y < 0.95 else 1) for v in blue), 'w', round(a, 1), y < 0.95, by=0.07))
    inn = (BOARDS, lambda a, y: shade(ply, 'i', round(a, 1), by=0.05))
    # the long walls: windows at the bunks and at the table, the door in the front one
    front = lambda a, y, d: (a, y, Z - d)
    back = lambda a, y, d: (a, y, -Z + d)
    win = [(a, b, *W_WINY) for a, b in W_WIN]
    wall(g, front, -X, X, yb, yo, yf, yi, win + [(*W_DOOR, yf, 9.0)], T, out, inn, rows=(0.95,))
    wall(g, back, -X, X, yb, yo, yf, yi, win, T, out, inn, rows=(0.95,))
    for k, (P, key) in enumerate(((front, 'f'), (back, 'b'))):
        for q, (a, b) in enumerate(W_WIN):
            _window(g, P, a, b, *W_WINY, (key, q), broken=(k, q) == (0, 1))
    # the ends: boards, up to the round roof
    a_in = _arc(W_R)
    for sg in (-1, 1):
        top = lambda z: [(zz, y) for zz, y in a_in if abs(zz) < z][::-1]
        o = [(-Z, 0.95), (Z, 0.95), (Z, yo)] + top(Z) + [(-Z, yo)]
        face(g, [(sg * X, y, z) for z, y in o], (0, 1, 0), BOARDS, shade(red, 'end', sg, by=0.05))
        face(g, [(sg * X, y, z) for z, y in ((-Z, yb), (Z, yb), (Z, 0.95), (-Z, 0.95))], (0, 1, 0), BOARDS, shade(tuple(0.8 * v for v in red), 'end', sg, 1, by=0.05))
        i = [(-Z + T, yf), (Z - T, yf), (Z - T, yi)] + top(Z - T) + [(-Z + T, yi)]
        face(g, [(sg * (X - T), y, z) for z, y in i], (0, 1, 0), BOARDS, shade(ply, 'endi', sg, by=0.05), to=True)
    # the roof: sheet iron over boards
    a_out = _arc(W_R + 0.04)
    xr = X + 0.12
    for k in range(10):
        (za, ya), (zb, yb_), (zc, yc), (zd, yd) = a_out[k], a_out[k + 1], a_in[k], a_in[k + 1]
        g.quad([(-xr, ya, za), (-xr, yb_, zb), (xr, yb_, zb), (xr, ya, za)], ROOF, shade((1.0, 0.86, 0.76) if k in (2, 6, 7) else (1, 1, 1), 'roof', k, by=0.08))
        g.quad([(-xr, yc, zc), (xr, yc, zc), (xr, yd, zd), (-xr, yd, zd)], BOARDS, shade((0.95, 0.93, 0.85), 'ceil', k, by=0.04))
        for sg in (-1, 1):
            face(g, [(sg * xr, ya, za), (sg * xr, yb_, zb), (sg * xr, yd, zd), (sg * xr, yc, zc)], (0, 2, 0), BOARDS, (0.55, 0.5, 0.45))
    for k in (0, 10):
        face(g, [(-xr, *a_out[k][::-1]), (xr, *a_out[k][::-1]), (xr, *a_in[k][::-1]), (-xr, *a_in[k][::-1])], (0, 2.3, 0), BOARDS, (0.55, 0.5, 0.45))
    # the floor, the frame, the wheels, the tow bar
    g.quad([(-X + T, yf, -Z + T), (-X + T, yf, Z - T), (X - T, yf, Z - T), (X - T, yf, -Z + T)], BOARDS, (0.50, 0.36, 0.25))
    g.quad([(-X, yb, -Z), (X, yb, -Z), (X, yb, Z), (-X, yb, Z)], BOARDS, (0.16, 0.14, 0.12))
    rust = (0.9, 0.85, 0.8)
    for z in (-0.75, 0.75):
        g.box(-2.95, 0.24, z - 0.04, 2.95, yb, z + 0.04, RUST, rust, skip='Y')
    for x in (-2.0, 2.0):
        g.box(x - 0.04, 0.24, -0.71, x + 0.04, yb, 0.71, RUST, rust, skip='YzZ')
        g.rod((x, 0.145, -1.02), (x, 0.145, 1.02), 0.028, RUST, rust, 5, cap=False)
        for z in (-0.75, 0.75):
            g.box(x - 0.03, 0.145, z - 0.03, x + 0.03, 0.24, z + 0.03, RUST, rust, skip='yY')
        for z in (-0.96, 0.96):
            iron_wheel(g, (x, 0.145, z), 0.185, shade(rust, 'wh', x, z, by=0.1))
    for sg in (-1, 1):
        beam(g, (2.95, 0.30, sg * 0.62), (4.18, 0.02, sg * 0.03), 0.06, 0.06, RUST, rust)
    for q in range(6):
        a, b = math.pi / 3 * q, math.pi / 3 * (q + 1)
        g.rod((4.27 + 0.08 * math.cos(a), 0.02, 0.08 * math.sin(a)), (4.27 + 0.08 * math.cos(b), 0.02, 0.08 * math.sin(b)), 0.02, RUST, rust, 3, cap=False)
    # the steps and the door, open against the wall
    d0, d1 = W_DOOR
    for x in (d0 + 0.02, d1 - 0.02):
        beam(g, (x, yf - 0.03, Z + 0.03), (x, -0.16, Z + 0.68), 0.03, 0.07, RUST, rust)
    g.box(d0 + 0.035, 0.11, Z + 0.30, d1 - 0.035, 0.14, Z + 0.56, BOARDS, (0.62, 0.58, 0.5), skip='xX')
    g.box(d0 + 0.035, 0.25, Z + 0.04, d1 - 0.035, 0.28, Z + 0.30, BOARDS, (0.58, 0.55, 0.48), skip='xX')
    hinge = (d1, 0, Z + 0.005, math.radians(112))
    g.box(-0.79, yf + 0.02, 0, 0, yo - 0.04, 0.04, BOARDS, shade(red, 'leaf', by=0.05), at=hinge)
    for z0, z1 in ((-0.03, 0.0), (0.04, 0.07)):
        g.box(-0.73, 1.28, z0, -0.69, 1.40, z1, RUST, (0.5, 0.5, 0.5), at=hinge, skip='Z' if z0 < 0 else 'z')
    # two bunks at the left end
    for sg in (-1, 1):
        zr = lambda a, b: sorted((sg * a, sg * b))
        (z0, z1), (z2, z3), (z4, z5), (z6, z7), (z8, z9) = zr(1.16, 0.45), zr(0.48, 0.45), zr(1.10, 0.49), zr(1.108, 0.482), zr(1.02, 0.58)
        wood = shade((0.80, 0.72, 0.55), 'bunk', sg, by=0.06)
        g.box(-2.96, 0.86, z0, -1.02, 0.90, z1, BOARDS, wood, skip='x')
        g.box(-2.90, yf, z2, -1.05, 0.86, z3, BOARDS, wood, skip='yYX')
        g.box(-1.05, yf, z0, -1.02, 0.86, z1, BOARDS, wood, skip='yY')
        g.box(-2.90, 0.90, z4, -1.06, 0.99, z5, CLOTH, (0.62, 0.55, 0.50), skip='y')
        a, b = (-2.05, -1.052) if sg < 0 else (-2.5, -1.052)
        g.box(a, 0.95, z6, b, 1.025 if sg < 0 else 1.04, z7, CLOTH, (0.42, 0.26, 0.20) if sg < 0 else (0.24, 0.30, 0.40), skip='y')
        g.box(-2.86, 0.99, z8, -2.52, 1.07, z9, CLOTH, (0.80, 0.78, 0.72), skip='y')
    # the table under the back window, a bench, a lamp, a mug, a bottle
    wood = shade((0.74, 0.66, 0.50), 'table', by=0.05)
    g.box(-0.60, 1.14, -1.16, 0.45, 1.18, -0.52, BOARDS, wood, skip='z')
    for x in (-0.57, 0.38):
        g.box(x, yf, -0.57, x + 0.04, 1.14, -0.53, BOARDS, wood, skip='yY')
    g.box(-0.50, 0.84, -0.42, 0.35, 0.88, -0.14, BOARDS, wood)
    for x in (-0.46, 0.28):
        g.box(x, yf, -0.40, x + 0.03, 0.84, -0.16, BOARDS, wood, skip='yY')
    lathe(g, (-0.2, 1.18, -0.85), (-0.2, 2, -0.85), [(0, 0.06), (0.05, 0.06), (0.07, 0.025), (0.09, 0.03)], 6, RUST, (0.9, 0.9, 0.9))
    lathe(g, (-0.2, 1.27, -0.85), (-0.2, 2, -0.85), [(0, 0.03), (0.07, 0.045), (0.15, 0.025)], 6, FILM, (0.8, 0.85, 0.8))
    lathe(g, (-0.2, 1.42, -0.85), (-0.2, 2, -0.85), [(0, 0.025), (0.02, 0.04), (0.05, 0.0)], 6, RUST, (0.8, 0.8, 0.8))
    g.tube(0.15, -0.78, 1.18, 1.27, 0.04, 0.042, SKIN, (0.9, 0.9, 0.85), 6)
    lathe(g, (0.02, 1.18, -0.98), (0.02, 2, -0.98), [(0, 0.035), (0.16, 0.035), (0.21, 0.013), (0.27, 0.013), (0.27, 0)], 6, FILM, (0.25, 0.5, 0.25))
    # the stove on its sheet, the pipe through the roof, its hat; wood for it
    sx, sz = 2.32, -0.58
    g.box(1.92, yf, -1.02, 2.76, yf + 0.006, -0.14, SKIN, (0.25, 0.25, 0.24), skip='y')
    iron = lambda j, q: shade((0.42, 0.40, 0.40), 'stove', j, q // 2, by=0.12)
    lathe(g, (sx, yf, sz), (sx, 3, sz), [(0.12, 0), (0.12, 0.16), (0.30, 0.25), (0.60, 0.21), (0.72, 0.16), (0.76, 0.20), (0.76, 0)], 8, RUST, iron)
    for q in range(3):
        t = 2.1 * q + 0.5
        g.rod((sx + 0.2 * math.cos(t), yf, sz + 0.2 * math.sin(t)), (sx + 0.13 * math.cos(t), yf + 0.16, sz + 0.13 * math.sin(t)), 0.016, RUST, (0.5, 0.5, 0.5), 3, cap=False)
    g.box(sx - 0.29, yf + 0.24, sz - 0.09, sx - 0.20, yf + 0.42, sz + 0.09, RUST, (0.25, 0.25, 0.25))
    lathe(g, (sx + 0.06, yf + 0.76, sz - 0.05), (sx + 0.06, 5, sz - 0.05), [(0, 0.055), (1.72, 0.055), (1.72, 0.11), (1.80, 0)], 6, RUST, lambda j, q: (0.6, 0.6, 0.6) if j == 0 else (0.35, 0.35, 0.35))
    for q, (a, b) in enumerate((((1.96, yf + 0.05, -0.32), (2.42, yf + 0.05, -0.28)), ((2.0, yf + 0.05, -0.2), (2.45, yf + 0.06, -0.17)), ((2.05, yf + 0.14, -0.27), (2.5, yf + 0.14, -0.22)))):
        g.rod(a, b, 0.05, BOARDS, shade((0.9, 0.85, 0.75), 'fw', q), 5)
    # a shelf with tins, a jacket on the end wall, a pail under the eave
    g.box(1.0, 1.50, -1.16, 1.9, 1.53, -0.93, BOARDS, wood, skip='z')
    for q, x in enumerate((1.15, 1.32, 1.7)):
        g.tube(x, -1.02, 1.53, 1.65 + 0.04 * q, 0.045, 0.045, RUST if q == 1 else SKIN, (0.8, 0.8, 0.8) if q == 1 else shade((0.6, 0.55, 0.4), 'tin', q), 6)
    g.box(2.85, 1.0, 0.32, 2.93, 1.72, 0.72, CLOTH, (0.20, 0.22, 0.16), skip='X')
    lathe(g, (2.3, -0.12, 1.62), (2.3, 1, 1.62), [(0, 0.12), (0.42, 0.16), (0.42, 0.148), (0.18, 0.12), (0.18, 0)], 8, RUST, lambda j, q: (0.1, 0.1, 0.1) if j == 3 else (0.9, 0.9, 0.9))


def _wagon_col():
    X, Z, T, yf = W_X, W_Z, W_T, W_FLOOR
    d0, d1 = W_DOOR
    top = 2.62
    return [(-X, 0, -Z, X, yf, Z),                                                                  # the floor
            (-X, yf, -Z, X, top, -Z + T), (-X, yf, Z - T, d0, top, Z), (d1, yf, Z - T, X, top, Z),      # the long walls, the door open
            (-X, yf, -Z + T, -X + T, top, Z - T), (X - T, yf, -Z + T, X, top, Z - T),
            (-X - 0.12, 2.30, -W_OVER, X + 0.12, top, W_OVER),                                       # the roof, over a head at the walls
            (d0, 0, Z, d1, 0.28, Z + 0.30), (d0, 0, Z + 0.30, d1, 0.14, Z + 0.58),                    # the steps
            (d1, yf, Z, d1 + 0.12, 2.2, Z + 0.78),                                                    # the open door
            (-2.94, yf, -1.14, -1.02, 0.99, -0.45), (-2.94, yf, 0.45, -1.02, 0.99, 1.14),             # the bunks
            (-0.60, yf, -1.14, 0.45, 1.18, -0.52), (-0.50, yf, -0.42, 0.35, 0.88, -0.14),             # the table, the bench
            (2.05, yf, -0.85, 2.6, 1.2, -0.3), (2.95, 0, -0.65, 4.35, 0.36, 0.65)]                    # the stove, the tow bar


PARTS = {'dc_an2': an2, 'dc_field_kitchen': field_kitchen, 'dc_wagon': wagon}
COL = {'dc_an2': _an2_col(),
       'dc_field_kitchen': [(-0.93, 0, -1.05, 0.93, 1.4, 1.3), (-0.14, 1.4, 0.66, 0.14, 3.3, 0.92), (-0.5, 0, 1.3, 0.5, 0.62, 2.55), (-0.62, 0, -1.35, 0.62, 0.45, -1.05),
                            (-1.8, 0, -0.6, -1.0, 0.4, 0.85), (-1.78, 0, -1.47, -1.33, 0.45, -1.03)],
       'dc_wagon': _wagon_col()}
RADIUS = {'dc_an2': 11.0, 'dc_field_kitchen': 2.7, 'dc_wagon': 4.5}
