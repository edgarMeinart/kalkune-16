"""The brick works of Kalkūni at Ķieģeļu iela in the state of September 2011 (AGENTS.md section 2s, no. 15; issue Kalkune#303).
By hand, from the laser scan (place, turn, size and height of each part), the orthophoto of 2010-2011 and the photos of the roads.

    hall     the west hall: 7 bays of 6 m, concrete bowstring trusses of 18 m, most of the roof slabs gone      measured + seen
    long     the long hall of 2 naves: frame, roof, bands of wall panels, no glass                             measured + seen
    kiln     the tunnel kiln in the long hall, its cars, the pallets                                           invented
    bins     2 groups of 2 round concrete bins, the shed between them                                          measured + seen
    tower    4 high round bins at the siding                                                                   measured + seen
    stairs   the steel stairs to the top of the west bins                                                      invented
    block    the high canopy on columns at the yard                                                            measured + seen
    ruin     what is left of the chambers between the halls: brick walls of 1 to 4.5 m                         measured (heights), invented (plan)
    trestle  the trestle on H frames in the south yard, its stairs                                             measured + seen
    towers   the 2 water towers west of the works: concrete with a round tank, red brick of 1958               measured + seen

No two faces in one plane (requirement 71): a box on a floor has no bottom face, a part that lies on another part is 6 mm over it
or 1 cm in it, and `tidy` removes each face that lies wholly in another one and prints the pairs that are left (must be none).

`build` is called by build_detail.street_of for each tile; a part belongs to the tile of its `at` point. Frames: a = along the
long side, b = across it, metres from the centre; heights are metres over the floor of the part.
"""
import math
import os
import zlib

import numpy as np

import detail_tex as tex

ST = 'k16_dt_st_'
CONCRETE, RUST = ST + 'concrete', ST + 'rust'
SILICATE, OLD, PANEL, SHEET = ('k16_dt_ex_' + n for n in ('brick_silicate', 'brick_old', 'panel', 'roof_metal'))
# A tile may have 60 nodes x materials (build_detail.build_tile): the works use 6 materials in `solid` and only RUST in `deco`.
# Paint and wood are SHEET with a colour; small dark things are RUST.
HAND = frozenset({7396, 7397, 4460})          # houses of the map that are parts of the ruin: the west hall, the long hall, the bins
RECT = (470.0, -480.0, 790.0, -220.0)
STEP = 0.17                                   # a riser of the steel stairs
# The frames of the parts: x, z of the centre, the direction of the long side (measured on the scan, see each part)
AT = dict(hall=(498.6, -398.7, -0.283, 0.959), long=(548.8, -397.1, 0.959, 0.285), binsW=(492.1, -446.7, 0.974, 0.225), binsE=(509.9, -442.8, 0.970, 0.243),
          shed=(501.0, -443.3, -0.177, 0.984), tower=(541.3, -458.0, 0.974, 0.225), block=(647.6, -428.8, -0.306, 0.952), chambers=(618.0, -381.4, 0.959, 0.285),
          trestle=(713.25, -405.0, -23.5, 86.0), booth=(742.0, -433.5, 0.978, 0.207))
LEVEL = -15.5                                 # the floor of the 2 halls (game y): 5 cm over the highest ground in the long hall. They are one room:
                                              # the long hall ends in the east side of the west hall, 1 to 19 m from its north end


def h01(*k):
    return zlib.crc32(':'.join(map(str, k)).encode()) / 2 ** 32


def tone(mat, hexa, k=1.0):
    """The vertex colour that gives the material this colour."""
    import detail_street as ds
    c = np.array([((int(hexa[i:i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (1, 3, 5)])
    return tuple(np.clip(c * k / (ds.GROUNDS.get(mat) or ds.mean_of(mat)[:3]), 0, 1))


def grey(k, warm=0.0):
    """Concrete after 40 years of rain: 1 = a clean wall of 2011; `warm` > 0 = rust water ran over it."""
    k *= 0.8
    return (k * (1 + 0.25 * warm), k * (1 + 0.05 * warm), k * (1 - 0.18 * warm))


class Frame:
    def __init__(self, x, z, ux, uz, y=0.0):
        n = math.hypot(ux, uz)
        self.o, self.u, self.y = np.array((x, z), float), np.array((ux, uz)) / n, y
        self.n = np.array((-self.u[1], self.u[0]))

    def P(self, a, b, h):
        x, z = self.o + self.u * a + self.n * b
        return (float(x), self.y + h, float(z))

    def xz(self, a, b):
        return tuple(self.o + self.u * a + self.n * b)

    def dir(self, a, b):
        """A direction of the frame as a vector of the game."""
        x, z = self.u * a + self.n * b
        return np.array((x, 0.0, z))

    def box(self, a0, a1, b0, b1):
        P = [self.xz(a, b) for a in (a0, a1) for b in (b0, b1)]
        return [min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P)]


def quad(sh, pts, mat, tint):
    """A face with the UVs in metres of its material; v goes up on a wall."""
    if mat.startswith(ST):
        return sh.quad(pts, mat, tint)
    su, sv = tex.MATS[mat[7:]][0]
    P = np.asarray(pts, float)
    a = P[1] - P[0]
    a = a / (np.linalg.norm(a) or 1)
    b = np.cross(np.cross(a, P[-1] - P[0]), a)
    b = b / (np.linalg.norm(b) or 1)
    if abs(a[1]) > abs(b[1]):
        a, b = b, a
    if b[1] < 0:
        b = -b
    sh.quad(pts, mat, tint, [(float(p @ a) / su, float(p @ b) / sv) for p in P])


def _out(sh, p, mid, mat, tint):
    n = np.cross(np.subtract(p[1], p[0]), np.subtract(p[2], p[0]))
    quad(sh, p if n @ (np.mean(p, 0) - mid) >= 0 else p[::-1], mat, tint)


def hexa(sh, c, mat, tint, skip=''):
    """A body of 8 corners: 4 below, then the 4 over them. skip: 'y' the bottom, 'Y' the top."""
    mid = np.mean(c, 0)
    for k, f in (('y', (0, 1, 2, 3)), ('Y', (4, 5, 6, 7)), ('0', (0, 1, 5, 4)), ('1', (1, 2, 6, 5)), ('2', (2, 3, 7, 6)), ('3', (3, 0, 4, 7))):
        if k not in skip:
            _out(sh, [c[i] for i in f], mid, mat, tint)


def obox(sh, fr, a0, a1, b0, b1, y0, y1, mat, tint=(1, 1, 1), skip=''):
    """A box in the frame. One that stands on the floor or in the ground has no bottom face: it would lie in the face under it."""
    skip += 'y' if y0 <= 1e-6 else ''
    hexa(sh, [fr.P(a, b, y) for y in (y0, y1) for a, b in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))], mat, tint, skip)


def bar(sh, p, q, side, w, h, mat, tint=(1, 1, 1), skip=''):
    """A beam from p to q: `w` thick along `side`, `h` across it. skip: '3' the end at p, '1' the end at q."""
    p, q, s = np.asarray(p, float), np.asarray(q, float), np.asarray(side, float)
    d = (q - p) / np.linalg.norm(q - p)
    s = s - d * (s @ d)
    s = s / np.linalg.norm(s) * w / 2
    up = np.cross(s, d)
    up = up / np.linalg.norm(up) * h / 2
    hexa(sh, [e + i * s + j * up for j in (-1, 1) for e, i in ((p, -1), (q, -1), (q, 1), (p, 1))], mat, tint, skip)


def ring(fr, a, b, r, h, n, turn=0.0):
    return [fr.P(a + r * math.cos(turn + 2 * math.pi * k / n), b + r * math.sin(turn + 2 * math.pi * k / n), h) for k in range(n)]


def drum(sh, fr, a, b, r0, r1, h0, h1, mat, tint, n=20, cap='', streak=None):
    """A round wall from h0 to h1; cap: 'Y' closes the top, 'y' the bottom; streak(k) = how dark the water made the face k."""
    lo, hi = ring(fr, a, b, r0, h0, n), ring(fr, a, b, r1, h1, n)
    mid = np.array(fr.P(a, b, (h0 + h1) / 2))
    for k in range(n):
        _out(sh, [lo[k], lo[(k + 1) % n], hi[(k + 1) % n], hi[k]], mid, mat, tuple(c * streak(k) for c in tint) if streak else tint)
    if 'Y' in cap:
        _out(sh, hi, mid, mat, tint)
    if 'y' in cap:
        _out(sh, lo, mid, mat, tint)


def rail(kit, fr, pts, h=1.05, posts=1.6, mat=RUST, tint=(0.75, 0.6, 0.5)):
    """A railing of angle steel along the points (a, b, height): what the eye sees, and a thin wall that holds the player."""
    for (a0, b0, y0), (a1, b1, y1) in zip(pts, pts[1:]):
        L = math.hypot(a1 - a0, b1 - b0)
        if L < 0.05:
            continue
        for q in (h, h * 0.52):
            kit.deco.rod(fr.P(a0, b0, y0 + q), fr.P(a1, b1, y1 + q), 0.02, mat, tint, 4, cap=False)
        for k in range(max(1, round(L / posts)) + 1):
            t = k / max(1, round(L / posts))
            a, b, y = a0 + (a1 - a0) * t, b0 + (b1 - b0) * t, y0 + (y1 - y0) * t
            kit.deco.rod(fr.P(a, b, y), fr.P(a, b, y + h), 0.018, mat, tint, 4, cap=False)
        side = fr.dir(-(b1 - b0) / L, (a1 - a0) / L)
        bar(kit.col, np.add(fr.P(a0, b0, y0), (0, h / 2, 0)), np.add(fr.P(a1, b1, y1), (0, h / 2, 0)), side, 0.04, h, CONCRETE)


def stairs(kit, fr, a, b, y0, y1, width=1.0, run=0.27, lane=1.15, flight=17, ahead=True):
    """Steel stairs from y0 to y1: flights along +a from (a, b) and back, in 2 lanes beside each other (b and b + lane), a
    landing at each end. The count of the flights is odd: the last landing is at the far end; one leaves it at its end (`ahead`)
    or at its side b + lane. Returns its (a0, a1, height).
    The treads are open gratings; a ramp under them carries the player."""
    rise = y1 - y0
    n = max(1, round(rise / STEP))
    st = rise / n
    flights = -(-n // flight)
    flights += 1 - flights % 2
    tint, dark = (0.72, 0.55, 0.45), (0.5, 0.4, 0.34)
    y, k, d, pos, land = y0, 0, 1, a, (a, a)
    posts = set()
    for f in range(flights):
        m = n // flights + (1 if f < n % flights else 0)
        bb = b + lane * (f % 2)
        s0 = pos
        for q in range(m):
            aa = s0 + d * q * run
            obox(kit.deco, fr, min(aa, aa + d * run), max(aa, aa + d * run), bb - width / 2, bb + width / 2, y + (q + 1) * st - 0.035, y + (q + 1) * st, RUST, tint)
        e = s0 + d * m * run
        top = y + m * st
        # the ramp, the strings and the railings of the flight
        c = [fr.P(s0, bb - width / 2, y - 0.02), fr.P(e, bb - width / 2, top - 0.02), fr.P(e, bb + width / 2, top - 0.02), fr.P(s0, bb + width / 2, y - 0.02)]
        hexa(kit.col, c + [np.add(p, (0, 0.02, 0)) for p in c], CONCRETE, (1, 1, 1))
        for o in (-1, 1):
            bar(kit.deco, fr.P(s0, bb + o * width / 2, y), fr.P(e, bb + o * width / 2, top), fr.dir(0, 1), 0.012, 0.18, RUST, dark)
            rail(kit, fr, [(s0, bb + o * (width / 2 + 0.02), y), (e, bb + o * (width / 2 + 0.02), top)])
        k += m
        y = top
        far = e + d * 1.1                                       # the landing at the end of the flight, over both lanes
        obox(kit.solid, fr, min(e, far), max(e, far), b - width / 2, b + lane + width / 2, y - 0.05, y, RUST, tint)
        rail(kit, fr, [(e, b - width / 2 - 0.02, y), (far, b - width / 2 - 0.02, y), (far, b + lane + width / 2 + 0.02, y), (e, b + lane + width / 2 + 0.02, y)] if f + 1 < flights else
             [(e, b - width / 2 - 0.02, y), (far, b - width / 2 - 0.02, y)] + ([] if ahead else [(far, b + lane + width / 2 + 0.02, y)]))
        for o in (b - width / 2, b + lane + width / 2):
            posts.add((round(far, 2), round(o, 2), round(y, 2)))
        land, pos, d = (min(e, far), max(e, far), y), e, -d
    high = {}
    for pa, pb, py in posts:
        high[(pa, pb)] = max(py, high.get((pa, pb), py))
    for (pa, pb), py in sorted(high.items()):                     # the posts of the landings go to the ground
        obox(kit.solid, fr, pa - 0.06, pa + 0.06, pb - 0.06, pb + 0.06, y0 - 1.0, py - 0.05, RUST, dark, 'yY')
    return land


class Kit:
    """The sinks of one tile, the ground and the test `mine`."""

    def __init__(self, ij, ground, Shape):
        self.ij, self.G = ij, ground
        self.solid, self.deco, self.col = Shape(), Shape(), Shape()
        x0, z0, x1, z1 = ground.rect
        self.mine = lambda x, z: x0 <= x < x1 and z0 <= z < z1
        self._h = ground.sampler(max(RECT[0], x0 - 60), max(RECT[1], z0 - 60), min(RECT[2], x1 + 60), min(RECT[3], z1 + 60))
        self.clear = []

    def h(self, x, z):
        y = self._h(x, z)
        return float(y) if y is not None and math.isfinite(y) else None

    def floor(self, fr, a0, a1, b0, b1, n=6, q=1.0):
        """The ground under a rectangle of the frame: the highest one (a floor there has no ground over it), or the share `q`
        of it. The ground of the map runs as a slope through a hall, because the scan has no ground under a roof: a floor at
        the top of the slope would stand on a wall of 1.8 m at its foot."""
        ys = [self.h(*fr.xz(a, b)) for a in np.linspace(a0, a1, n) for b in np.linspace(b0, b1, max(2, n // 2))]
        ys = [y for y in ys if y is not None]
        return float(np.quantile(ys, q)) if ys else 0.0

    def free(self, fr, a0, a1, b0, b1, step=5.0):
        """No tree and no bush of the scan in this strip of the frame: a way stays a way. In pieces, because a rectangle of
        `clear` lies along the axes of the game."""
        n = max(1, math.ceil((a1 - a0) / step))
        for k in range(n):
            self.clear.append(fr.box(a0 + (a1 - a0) * k / n, a0 + (a1 - a0) * (k + 1) / n, b0, b1))

    def ramp(self, fr, a, b, da, db, width):
        """A wedge of concrete from the edge of a floor (a, b) out along (da, db) down to the ground, not steeper than 1 in 5:
        the way in where the floor is over the ground."""
        t = next((t for t in np.arange(1.0, 14.1, 0.5) if (self.h(*fr.xz(a + da * t, b + db * t)) or 9e9) - fr.y >= -t / 5), None)
        if t is None or t <= 1.0 and (self.h(*fr.xz(a + da, b + db)) or 0.0) - fr.y > -0.12:
            return
        g = (self.h(*fr.xz(a + da * t, b + db * t)) or fr.y) - fr.y
        la, lb = -db * width / 2, da * width / 2
        self.free(Frame(*fr.xz(a, b), *fr.dir(da, db)[[0, 2]]), -1.0, t + 4.0, -width / 2, width / 2)
        near, far = [(a - la, b - lb), (a + la, b + lb)], [(a + da * t + la, b + db * t + lb), (a + da * t - la, b + db * t - lb)]
        low = min(g, -t / 5) - 0.6
        hexa(self.solid, [fr.P(*near[0], low), fr.P(*near[1], low), fr.P(*far[0], low), fr.P(*far[1], low),
                          fr.P(*near[0], 0.0), fr.P(*near[1], 0.0), fr.P(*far[0], g - 0.02), fr.P(*far[1], g - 0.02)], CONCRETE, grey(0.55, 0.2), 'y0')


# ----------------------------------------------------------------------------- the west hall

def truss(sh, pt, side, S=17.9, n=8, low=0.75, high=2.9, tint=(1, 1, 1)):
    """A concrete bowstring truss: pt(b, h) = the point of its plane, `side` = the normal of the plane. It lies 6 mm over its
    seat, and its members are 240, 230, 200 and 250 mm thick: no two faces of it are in one plane."""
    top = lambda b: low + (high - low) * (1 - (2 * b / S) ** 2)
    B = [-S / 2 + S * k / n for k in range(n + 1)]
    lift = 0.006
    bar(sh, pt(-S / 2, 0.14 + lift), pt(S / 2, 0.14 + lift), side, 0.24, 0.28, CONCRETE, tint)
    s = np.asarray(side, float)
    s = s / np.linalg.norm(s) * 0.115
    for k, (b0, b1) in enumerate(zip(B, B[1:])):                 # the top chord: pieces with common ends
        c = [np.array(pt(b, top(b) - 0.26)) + o * s for b, o in ((b0, -1), (b0, 1), (b1, 1), (b1, -1))]
        hexa(sh, c + [np.array(pt(b, top(b))) + o * s for b, o in ((b0, -1), (b0, 1), (b1, 1), (b1, -1))], CONCRETE, tint, ('' if k == 0 else '0') + ('' if k == n - 1 else '2'))
    for b in B[1:-1]:
        bar(sh, pt(b, 0.28 + lift), pt(b, top(b) - 0.26), side, 0.2, 0.14, CONCRETE, tint, '13')
    for e in (-1, 1):
        bar(sh, pt(e * (S / 2 - 0.16), 0.28 + lift), pt(e * (S / 2 - 0.16), low - 0.26), side, 0.25, 0.3, CONCRETE, tint, '13')
    return top, B


TRUSSES = (1, 1, 0, 0, 0, 0, 1, 1)             # photo b01: 2 trusses at each end carry slabs, the middle of the roof is gone
SLABS = (0.85, 0.0, 0.0, 0.0, 0.0, 0.0, 0.8)   # the share of the roof slabs that is left in each bay


def hall(kit):
    fr = Frame(*AT['hall'])
    if not kit.mine(*fr.o):
        return
    L, S, seat = 42.0, 17.9, 11.6
    fr.y = LEVEL                                                               # the bank of the road lies in the west side of the ruin, up to 1.3 m over the floor
    so, de = kit.solid, kit.deco
    obox(so, fr, -L / 2 - 0.5, L / 2 + 0.5, -S / 2 - 0.5, S / 2 + 0.5, -1.6, 0.0, CONCRETE, grey(0.62), 'y')           # the floor slab
    kit.ramp(fr, -L / 2 - 0.5, 0.0, -1, 0, 5.6)
    kit.ramp(fr, L / 2 + 0.5, 0.0, 1, 0, 4.4)
    kit.free(fr, -L / 2 - 8.0, L / 2 + 8.0, -2.6, 2.6)                          # the line of the track through both gates
    A = [-L / 2 + 6.0 * i for i in range(8)]
    for i, a in enumerate(A):
        for s in (-1, 1):
            k = 0.9 + 0.25 * h01('hc', i, s)
            obox(so, fr, a - 0.2, a + 0.2, s * S / 2 - 0.3, s * S / 2 + 0.3, -1.2, seat, CONCRETE, grey(k, 0.5 * h01('hw', i, s)), 'yY')
            obox(so, fr, a - 0.2, a + 0.2, s * (S / 2 - 0.75), s * (S / 2 - 0.3), 7.5, 8.2, CONCRETE, grey(k), 'Y')      # the bracket of the crane beam
    for s in (-1, 1):
        obox(so, fr, -L / 2 - 0.2, L / 2 + 0.2, s * S / 2 - 0.15, s * S / 2 + 0.15, seat - 0.45, seat, CONCRETE, grey(0.95))
        obox(so, fr, -L / 2, L / 2, s * (S / 2 - 0.55) - 0.17, s * (S / 2 - 0.55) + 0.17, 8.2, 9.0, CONCRETE, grey(0.85, 0.3))   # the crane beam
        de.rod(fr.P(-L / 2, s * (S / 2 - 0.55), 9.06), fr.P(L / 2, s * (S / 2 - 0.55), 9.06), 0.05, RUST, (0.8, 0.6, 0.5), 4)
    side = fr.dir(1, 0)
    top = B = None
    for i, a in enumerate(A):
        if TRUSSES[i]:
            top, B = truss(so, lambda b, h, a=a: fr.P(a, b, seat + h), side, S, tint=grey(0.92 + 0.2 * h01('tr', i), 0.35 * h01('trw', i)))
    for i in range(7):                                             # the roof slabs: 6 m long, on 2 trusses
        if not (TRUSSES[i] and TRUSSES[i + 1]):
            continue
        for k, (b0, b1) in enumerate(zip(B, B[1:])):
            if h01('slab', i, k) > SLABS[i]:
                continue
            c = [fr.P(A[i] + 0.02, b0, seat + top(b0) + 0.006), fr.P(A[i + 1] - 0.02, b0, seat + top(b0) + 0.006), fr.P(A[i + 1] - 0.02, b1, seat + top(b1) + 0.006), fr.P(A[i] + 0.02, b1, seat + top(b1) + 0.006)]
            hexa(so, c + [np.add(p, (0, 0.3, 0)) for p in c], CONCRETE, grey(0.42 + 0.2 * h01('sl', i, k)))
    # the crane that stayed in the middle of the hall: 2 girders, the trolley, the hook on its chain
    for o in (-1.1, 1.1):
        bar(so, fr.P(2.0 + o, -S / 2 + 0.55, 9.75), fr.P(2.0 + o, S / 2 - 0.55, 9.75), side, 0.32, 1.1, RUST, (0.62, 0.52, 0.2))
    obox(so, fr, 0.6, 3.4, 2.2, 4.4, 10.306, 11.1, RUST, (0.55, 0.42, 0.3))
    de.rod(fr.P(2.0, 3.3, 10.3), fr.P(2.0, 3.3, 5.4), 0.015, RUST, (0.3, 0.25, 0.2), 4)
    obox(de, fr, 1.85, 2.15, 3.2, 3.4, 4.9, 5.4, RUST, (0.3, 0.25, 0.2))
    # the walls: strips of panel of 1.2 m between the columns. The lower ones stand, the higher the fewer; the bands of the windows are open
    for s in (-1, 1):
        for i in range(7):
            for r in range(9):
                p = (0.9, 0.9, 0.2, 0.15, 0.75, 0.6, 0.1, 0.35, 0.3)[r]
                if h01('wall', s, i, r) > p or (s < 0 and i < 3):                             # 3 bays of the east side are the mouth of the long hall
                    continue
                k = 0.85 + 0.3 * h01('wk', s, i, r)
                obox(so, fr, A[i] + 0.2, A[i + 1] - 0.2, s * (S / 2 + 0.3), s * (S / 2 + 0.54), 1.2 * r, 1.2 * (r + 1) - 0.02, PANEL, tone(PANEL, '#a9a69d', k))
    for e in (-1, 1):                                            # the end walls of silicate brick, broken at their tops; a gate in each: the track went through the hall
        for b0, b1, y1 in ((-S / 2, -2.4, 6.0 + 2.0 * h01('end', e, 0)), (2.4, S / 2, 4.4 + 3.0 * h01('end', e, 1))) if e > 0 else ((-S / 2, -3.0, 7.2), (3.0, S / 2, 5.0)):
            obox(so, fr, e * (L / 2 + 0.3), e * (L / 2 + 0.68), b0, b1, 0.0, y1, SILICATE, tone(SILICATE, '#bdb8ab', 0.9 + 0.2 * h01('ek', e, b0)))
    # 2 trusses came down: one lies flat, one leans on the crane beam
    flat = lambda b, h: fr.P(-2.4 - 0.985 * h, b + 5.5, 0.14 + 0.17 * h)                          # a piece of 7 m, beside the track
    truss(so, flat, fr.dir(0.17, 0) + np.array((0, 0.985, 0)), S * 0.4, n=4, tint=grey(0.8, 0.2))
    lean = lambda b, h: fr.P(8.6 + 0.5 * h, b * 0.9 - 0.1, 0.2 + (b + S / 2) * 0.42 + 0.8 * h)      # over the track it is 4 m up
    truss(so, lean, fr.dir(0.85, 0) + np.array((0, -0.5, 0)), S, tint=grey(0.85, 0.4))
    broke = lambda b, h: fr.P(-11.5 + 0.2 * b - 0.97 * h, b - 5.5, 0.14 + 0.2 * h)                 # another piece, turned
    truss(so, broke, fr.dir(0.2, 0) + np.array((0, 0.97, 0)), S * 0.4, n=4, tint=grey(0.75, 0.3))
    rnd = np.random.default_rng(1958)
    for k in range(26):                                          # the slabs that fell: flat, on edge, one on the other
        a, b = rnd.uniform(-L / 2 + 2, L / 2 - 2), rnd.uniform(-S / 2 + 1.5, S / 2 - 1.5)
        if abs(b) < 3.4:                                         # the line of the track stays free: a way through the ruin
            continue
        t, tilt, w = rnd.uniform(0, math.pi), rnd.choice((0.0, 0.0, 0.12, 0.45, 0.9)), rnd.uniform(1.2, 3.0)
        u, v = np.array((math.cos(t), math.sin(t))), np.array((-math.sin(t), math.cos(t)))
        c = []
        for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            q = (a + u[0] * i * w + v[0] * j * 0.75 * math.cos(tilt), b + u[1] * i * w + v[1] * j * 0.75 * math.cos(tilt))
            c.append(np.array(fr.P(q[0], q[1], 0.02 + (j + 1) * 0.75 * math.sin(tilt))))
        nrm = np.cross(c[1] - c[0], c[3] - c[0])
        nrm = nrm / np.linalg.norm(nrm) * (0.3 if nrm[1] > 0 else -0.3)
        hexa(so, c + [p + nrm for p in c], CONCRETE, grey(rnd.uniform(0.4, 0.75)))
    for o in (-0.76, 0.76):                                      # the track of the works comes in through the gate and ends at a heap
        de.rod(fr.P(L / 2 + 6.0, o, 0.07), fr.P(4.0, o, 0.07), 0.035, RUST, (0.55, 0.4, 0.3), 4)
    for k in range(5):                                           # the bars of the broken trusses
        b = -S / 2 * 0.4 + 0.3 * k
        de.rod(fr.P(-11.6 - 0.1 * k, b * 0.2 - 8.6, 0.3), fr.P(-11.9 - 0.25 * k, b * 0.2 - 9.1 - 0.1 * k, 0.5 + 0.22 * k), 0.008, RUST, (0.5, 0.35, 0.28), 3, cap=False)
    annex(kit, fr, S)


def annex(kit, fr, S):
    """The white annex with one window at the west side of the hall, and the 2 square bins beside it."""
    so, de = kit.solid, kit.deco
    a0, a1, b0, b1, H, T = -9.6, -3.4, S / 2 + 0.6, S / 2 + 5.8, 7.4, 0.38
    fr = Frame(*fr.o, *fr.u, kit.floor(fr, -17.4, a1, b0, b1) + 0.06)          # they stand on the bank, over the floor of the hall
    kit.ramp(fr, a1, b0 + 1.7, 1, 0, 1.6)
    white = lambda *k: tone(SILICATE, '#c9c5ba', 0.9 + 0.18 * h01('an', *k))
    obox(so, fr, a0, a1, b0, b1, -3.2, 0.0, CONCRETE, grey(0.7), 'y')
    walls = [(a0, a0 + T, b0, b1, 0, H), (a0 + T, a1 - T, b0, b0 + T, 0, H),                                         # north, to the hall
             (a1 - T, a1, b0, b0 + 1.2, 0, H), (a1 - T, a1, b0 + 2.2, b1, 0, H), (a1 - T, a1, b0 + 1.2, b0 + 2.2, 2.1, H),          # south, round the door
             (a0 + T, -7.3, b1 - T, b1, 0, H), (-5.7, a1 - T, b1 - T, b1, 0, H), (-7.3, -5.7, b1 - T, b1, 0, 3.6), (-7.3, -5.7, b1 - T, b1, 5.3, H)]   # the west wall round the window
    for k, w in enumerate(walls):
        obox(so, fr, *w, SILICATE, white(k))
    obox(so, fr, a0 - 0.25, a1 + 0.25, b0 - 0.1, b1 + 0.25, H, H + 0.22, CONCRETE, grey(0.7))
    obox(so, fr, a0 + T + 0.006, a1 - T - 0.006, b0 + T + 0.006, b1 - T - 0.006, 3.55, 3.7, CONCRETE, grey(0.8))              # the floor of the upper room
    for h in (3.62, 4.45, 5.28):                                                                                              # the frame of the window
        obox(de, fr, -7.3, -5.7, b1 - 0.2, b1 - 0.14, h, h + 0.05, RUST, (0.9, 0.8, 0.7))
    for a in (-7.296, -6.52, -5.754):
        obox(de, fr, a, a + 0.05, b1 - 0.194, b1 - 0.146, 3.6, 5.3, RUST, (0.9, 0.8, 0.7))
    for k, a in enumerate((-17.4, -13.6)):                                                                                    # the bins: blocks of concrete with a cap
        obox(so, fr, a, a + 3.3, S / 2 + 0.9, S / 2 + 4.2, -3.2, 8.6 - 0.4 * k, CONCRETE, grey(1.0 + 0.15 * k, 0.2), 'y')
        obox(so, fr, a - 0.25, a + 3.55, S / 2 + 0.65, S / 2 + 4.45, 8.6 - 0.4 * k, 8.85 - 0.4 * k, CONCRETE, grey(0.75))


# ----------------------------------------------------------------------------- the long hall and its kiln

def long_hall(kit):
    fr = Frame(*AT['long'], LEVEL)                                           # the scan: 546.9, -397.7; 2 m to the east, so that its west end is the column row of the west hall
    if not kit.mine(*fr.o):
        return
    L, W = 78.0, 18.6                                                           # level with the yard in the south, 0.9 m over the ground in the north
    so, de = kit.solid, kit.deco
    kit.clear.append(fr.box(-L / 2, L / 2, -W / 2, W / 2))
    obox(so, fr, -L / 2 - 0.4, L / 2 + 0.4, -W / 2 - 0.4, W / 2 + 0.4, -2.2, 0.0, CONCRETE, grey(0.6), 'y')
    kit.ramp(fr, L / 2 + 0.58, -4.7, 1, 0, 2.6)                              # the ramps of the gates; the north one goes down into the passage of the chambers
    kit.ramp(fr, L / 2 + 0.58, 4.0, 1, 0, 3.6)
    kit.ramp(fr, 0.0, -W / 2 - 0.44, 0, -1, 5.2)
    for a in (-24.0, 18.0):
        kit.ramp(fr, a, W / 2 + 0.44, 0, 1, 5.2)
    A = [-L / 2 + 6.0 * i for i in range(14)]
    north, south = (lambda b: 12.3 + 0.022 * (b + W / 2)), (lambda b: 11.3 - 0.055 * b)      # the scan: the north nave is 1 m higher
    roof = lambda b: north(b) if b < 0 else south(b)
    for i, a in enumerate(A):
        for b in (-W / 2, 0.0, W / 2):
            top = max(roof(b - 0.01), roof(b + 0.01)) - 0.35
            obox(so, fr, a - 0.2, a + 0.2, b - 0.2, b + 0.2, -1.2, top, CONCRETE, grey(0.9 + 0.25 * h01('lc', i, b), 0.4 * h01('lw', i, b)), 'yY')
    for b0, b1, up in ((-W / 2, 0.0, lambda b: north(b) + 0.006), (0.0, W / 2, lambda b: south(b) + 0.006)):       # the beams and the roof slabs (6 mm over them); some slabs are gone
        for i, a in enumerate(A):
            bar(so, fr.P(a, b0, roof(b0 + 0.01) - 0.3), fr.P(a, b1, roof(b1 - 0.01) - 0.3), fr.dir(1, 0), 0.3, 0.6, CONCRETE, grey(0.9))
        for i in range(13):
            for k in range(3):
                if h01('lr', i, k, b0) < 0.13:
                    continue
                c0, c1 = b0 + (b1 - b0) * k / 3, b0 + (b1 - b0) * (k + 1) / 3
                c = [fr.P(A[i] + 0.01, c0, up(c0)), fr.P(A[i + 1] - 0.01, c0, up(c0)), fr.P(A[i + 1] - 0.01, c1, up(c1)), fr.P(A[i] + 0.01, c1, up(c1))]
                hexa(so, c + [np.add(p, (0, 0.3, 0)) for p in c], CONCRETE, grey(0.38 + 0.12 * h01('lk', i, k, b0)))
    # the walls: a plinth, an open band, a strip, the band of the windows (no glass), the top
    BANDS = ((0.0, 1.2, 0.92), (3.6, 4.8, 0.85), (7.2, 99.0, 0.8))
    for s in (-1, 1):
        for i in range(13):
            gate = (s > 0 and i in (2, 9)) or (s < 0 and i == 6)            # ways in for a lorry
            for y0, y1, p in BANDS:
                if h01('lwall', s, i, y0) > p or (gate and y0 < 4):
                    continue
                y1 = min(y1, roof(s * W / 2 * 0.999) - 0.02)
                obox(so, fr, A[i] + 0.2, A[i + 1] - 0.2, s * (W / 2 + 0.2), s * (W / 2 + 0.44), y0, y1, PANEL, tone(PANEL, '#a9a69d', 0.8 + 0.3 * h01('lt', s, i, y0)))
            for y in (2.4, 6.0):                                              # what is left of the window frames
                if h01('lfr', s, i, y) < 0.5 and not gate:
                    for q in range(1, 4):
                        de.rod(fr.P(A[i] + 1.5 * q, s * (W / 2 + 0.32), y - 1.2), fr.P(A[i] + 1.5 * q, s * (W / 2 + 0.32), y + 1.2), 0.025, RUST, (0.6, 0.45, 0.36), 4, cap=False)
                    de.rod(fr.P(A[i] + 0.2, s * (W / 2 + 0.32), y), fr.P(A[i + 1] - 0.2, s * (W / 2 + 0.32), y), 0.025, RUST, (0.6, 0.45, 0.36), 4, cap=False)
    for e in (1,):                                                            # the east end: brick to 4.8 m with 2 gates, panels over it. The west end is open to the west hall
        for b0, b1 in ((-W / 2, -6.6), (-2.6, 2.0), (6.0, W / 2)):
            obox(so, fr, e * (L / 2 + 0.21), e * (L / 2 + 0.58), b0, b1, 0.0, 4.8, SILICATE, tone(SILICATE, '#bdb8ab', 0.85 + 0.2 * h01('le', e, b0)))
        for b0, b1 in ((-6.6, -2.6), (2.0, 6.0)):
            obox(so, fr, e * (L / 2 + 0.21), e * (L / 2 + 0.58), b0, b1, 3.9, 4.8, CONCRETE, grey(0.9))
        for nave, (b0, b1) in enumerate(((-W / 2, 0.0), (0.0, W / 2))):
            if h01('ltop', e, nave) < 0.75:
                obox(so, fr, e * (L / 2 + 0.21), e * (L / 2 + 0.44), b0, b1, 7.2, min(roof(b0 + 0.01), roof(b1 - 0.01)), PANEL, tone(PANEL, '#a9a69d', 0.9))
    kiln(kit, fr)
    press(kit, fr, W)


def kiln(kit, fr):
    """Invented: the tunnel kiln in the north nave. 60 m of brick with a vault, 2.4 m wide inside, a door in the side every 12 m,
    the track of the kiln cars through it. No photo shows the inside of the hall."""
    so, de = kit.solid, kit.deco
    a0, a1, c, T = -30.0, 30.0, -4.7, 0.9
    red = lambda *k: tone(OLD, '#7d4a3a', 0.85 + 0.3 * h01('kiln', *k))
    doors = [-24.0, -12.0, 0.0, 12.0, 24.0]
    for s in (-1, 1):
        cuts = [a0] + [q for d in doors for q in (d - 0.5, d + 0.5)] + [a1]
        for k in range(0, len(cuts), 2):
            obox(so, fr, cuts[k], cuts[k + 1], c + s * 1.2, c + s * (1.2 + T), 0.0, 2.3, OLD, red(s, k))
        for d in doors:                                              # over each door: the lintel of steel, brick on it
            obox(so, fr, d - 0.5, d + 0.5, c + s * 1.2, c + s * (1.2 + T), 1.95, 2.3, OLD, red(s, d, 'l'))
            obox(de, fr, d - 0.62, d + 0.62, c + s * 1.19, c + s * (1.21 + T), 1.9, 1.95, RUST, (0.5, 0.38, 0.3))
        for a in np.arange(a0 + 3, a1, 6.0):                         # the buttresses and the tie rods over the vault
            obox(so, fr, a - 0.3, a + 0.3, c + s * (1.19 + T), c + s * (1.5 + T), 0.0, 2.9, OLD, red(s, a, 'b'))
    inn = ((-1.2, 2.3), (-0.6, 2.62), (0.0, 2.75), (0.6, 2.62), (1.2, 2.3))             # the vault: 4 pieces from wall to wall, no face between them
    out = ((-2.1, 2.3), (-1.2, 2.9), (0.0, 3.1), (1.2, 2.9), (2.1, 2.3))
    for k in range(4):
        lo = [fr.P(a, c + inn[q][0], inn[q][1]) for a, q in ((a0, k), (a1, k), (a1, k + 1), (a0, k + 1))]
        hi = [fr.P(a, c + out[q][0], out[q][1]) for a, q in ((a0, k), (a1, k), (a1, k + 1), (a0, k + 1))]
        hexa(so, lo + hi, OLD, red('v', k), '02')
    for a in np.arange(a0 + 3, a1, 6.0):
        de.rod(fr.P(a, c - 2.3, 2.95), fr.P(a, c + 2.3, 2.95), 0.02, RUST, (0.45, 0.33, 0.26), 4, cap=False)
    for o in (-0.5, 0.5):                                             # the track, through the kiln and 7 m out of each end
        de.rod(fr.P(a0 - 7, c + o, 0.06), fr.P(a1 + 7, c + o, 0.06), 0.035, RUST, (0.55, 0.4, 0.3), 4)
    for k, a in enumerate((-36.2, -21.0, -18.6, 3.5, 33.0, 35.5)):   # the cars: a steel deck on 4 wheels, bricks on some
        obox(so, fr, a - 1.1, a + 1.1, c - 0.95, c + 0.95, 0.32, 0.5, RUST, (0.5, 0.38, 0.3))
        for wa in (-0.7, 0.7):
            for o in (-0.5, 0.5):
                de.rod(fr.P(a + wa, c + o - 0.06, 0.2), fr.P(a + wa, c + o + 0.06, 0.2), 0.16, RUST, (0.35, 0.28, 0.24), 8)
        n = (5, 0, 7, 3, 0, 6)[k]
        for q in range(n):                                            # unfired bricks are grey-brown, fired ones red: the last charge never went in
            fired = a > 0
            hgt = 0.5 + 0.13 * (1 + q % 4) + (0.52 if q >= 4 else 0)
            b = c - 0.88 + 0.45 * (q % 4)
            obox(so, fr, a - 0.95, a + 0.95, b, b + 0.4, 0.5 + (0.52 if q >= 4 else 0), hgt + 0.39 * (0 if q % 4 else 1),
                 OLD, tone(OLD, '#8a4a36' if fired else '#7a6a58', 0.9 + 0.2 * h01('car', k, q)))


def press(kit, fr, W):
    """Invented: the south nave. Foundations of the presses with their bolts, a belt conveyor, pallets of bricks under the dust."""
    so, de = kit.solid, kit.deco
    for k, (a, b) in enumerate(((-27.0, 5.0), (-15.0, 4.2), (-3.5, 5.6))):
        obox(so, fr, a - 1.7, a + 1.7, b - 1.2, b + 1.2, 0.0, 0.55 + 0.25 * h01('pf', k), CONCRETE, grey(0.8, 0.5))
        for i in (-1.3, 1.3):
            for j in (-0.8, 0.8):
                de.rod(fr.P(a + i, b + j, 0.5), fr.P(a + i, b + j, 1.05), 0.02, RUST, (0.5, 0.36, 0.28), 5)
    # the conveyor: a frame of angle steel that climbs to the west, its drum, the belt gone
    p0, p1 = (6.0, 4.6, 0.7), (25.0, 4.6, 3.4)
    for o in (-0.35, 0.35):
        bar(so, fr.P(p0[0], p0[1] + o, p0[2]), fr.P(p1[0], p1[1] + o, p1[2]), fr.dir(0, 1), 0.06, 0.14, RUST, (0.55, 0.42, 0.3))
    for t in np.linspace(0, 1, 7):
        a, y = p0[0] + (p1[0] - p0[0]) * t, p0[2] + (p1[2] - p0[2]) * t
        de.rod(fr.P(a, p0[1] - 0.35, y), fr.P(a, p0[1] + 0.35, y), 0.045, RUST, (0.4, 0.33, 0.28), 6)
        for o in (-0.35, 0.35):
            de.rod(fr.P(a, p0[1] + o, 0.0), fr.P(a, p0[1] + o, y), 0.025, RUST, (0.5, 0.38, 0.3), 4, cap=False)
    rnd = np.random.default_rng(303)
    for k in range(14):                                               # the pallets: 3 rows near the east gate, each stack of its own height
        a, b = 27.0 + 1.5 * (k % 5) + rnd.uniform(-0.12, 0.12), 2.2 + 1.45 * (k // 5) + rnd.uniform(-0.1, 0.1)
        if a > 36.5:
            continue
        obox(so, fr, a - 0.6, a + 0.6, b - 0.5, b + 0.5, 0.0, 0.14, SHEET, tone(SHEET, '#8a7556'))
        n = int(rnd.integers(0, 6))
        if n:
            obox(so, fr, a - 0.56, a + 0.56, b - 0.46, b + 0.46, 0.14, 0.14 + 0.2 * n, OLD, tone(OLD, '#8a4a36', rnd.uniform(0.8, 1.15)))
    forklift(kit, Frame(*fr.xz(22.6, 6.3), *(fr.u * 0.97 + fr.n * 0.24), fr.y))


def forklift(kit, fr):
    """Invented, the quiet story of the hall: the last pallet was never loaded. The truck stands before the stacks with a pallet
    on its forks; its left front tyre is flat, the jack and the wheel brace lie beside it."""
    so, de = kit.solid, kit.deco
    paint, iron, dark = tone(SHEET, '#b8862b'), tone(SHEET, '#3a3836'), (0.45, 0.45, 0.45)
    obox(so, fr, -1.25, 0.35, -0.55, 0.55, 0.28, 1.05, SHEET, paint)                       # the body and the counterweight
    obox(so, fr, -1.45, -1.25, -0.5, 0.5, 0.3, 0.95, SHEET, iron)
    obox(de, fr, -0.75, -0.3, -0.28, 0.28, 1.05, 1.2, RUST, dark)                          # the seat
    de.rod(fr.P(0.05, 0.0, 1.05), fr.P(-0.12, 0.0, 1.5), 0.02, RUST, dark, 5)             # the steering column and the wheel
    de.rod(fr.P(-0.12, -0.17, 1.5), fr.P(-0.12, 0.17, 1.5), 0.02, RUST, dark, 5)
    for a in (-1.1, 0.25):                                                                  # the guard over the driver
        for b in (-0.5, 0.5):
            de.rod(fr.P(a, b, 1.05), fr.P(a + (0.1 if a < 0 else -0.1), b, 2.05), 0.025, RUST, (1.0, 1.0, 0.7), 5, cap=False)
    obox(so, fr, -1.05, 0.2, -0.55, 0.55, 2.05, 2.1, SHEET, paint)
    for b in (-0.36, 0.36):                                                                 # the mast and the forks
        obox(so, fr, 0.38, 0.5, b - 0.06, b + 0.06, 0.12, 2.25, SHEET, iron)
        obox(so, fr, 0.56, 1.6, b - 0.05, b + 0.05, 0.52, 0.57, SHEET, iron)
    obox(so, fr, 0.506, 0.56, -0.5, 0.5, 0.5, 1.2, SHEET, iron)
    for a, b, r in ((0.05, -0.5, 0.21), (0.05, 0.5, 0.3), (-1.0, -0.45, 0.24), (-1.0, 0.45, 0.24)):      # the left front tyre is flat
        de.rod(fr.P(a, b - 0.09, r), fr.P(a, b + 0.09, r), r, RUST, (0.3, 0.32, 0.35), 10)
    obox(so, fr, 0.566, 1.75, -0.5, 0.5, 0.576, 0.71, SHEET, tone(SHEET, '#8a7556'))             # the pallet on the forks: 3 layers of bricks
    obox(so, fr, 0.6, 1.7, -0.46, 0.46, 0.71, 1.31, OLD, tone(OLD, '#8a4a36', 1.0))
    obox(de, fr, -0.2, 0.0, -1.05, -0.85, 0.0, 0.28, RUST, (0.5, 0.38, 0.3))               # the jack
    de.rod(fr.P(-0.5, -1.2, 0.02), fr.P(0.1, -1.0, 0.02), 0.015, RUST, (0.4, 0.3, 0.25), 4)


def booth(kit):
    """The guard's booth at the south gate (photo bs1): white brick, one window to the road, a flat roof."""
    fr = Frame(*AT['booth'])
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    fr.y = kit.floor(fr, -1.3, 1.3, -1.3, 1.3, 2) + 0.12
    w = lambda *k: tone(SILICATE, '#d3d0c6', 0.9 + 0.15 * h01('booth', *k))
    T, H = 0.25, 2.45
    obox(so, fr, -1.35, 1.35, -1.35, 1.35, -0.8, 0.0, CONCRETE, grey(0.7), 'y')
    for k, q in enumerate(((-1.3, -1.3 + T, -1.3, 1.3, 0, H), (-1.3 + T, 1.3 - T, 1.3 - T, 1.3, 0, H),                                           # 2 full walls
                           (1.3 - T, 1.3, -1.3, -0.2, 0, H), (1.3 - T, 1.3, 0.7, 1.3, 0, H), (1.3 - T, 1.3, -0.2, 0.7, 2.0, H),                  # the side to the gate: the door
                           (-1.3 + T, -0.6, -1.3, -1.3 + T, 0, H), (0.6, 1.3 - T, -1.3, -1.3 + T, 0, H),                                          # the road side: the window
                           (-0.6, 0.6, -1.3, -1.3 + T, 0, 0.95), (-0.6, 0.6, -1.3, -1.3 + T, 2.0, H))):
        obox(so, fr, *q, SILICATE, w(k))
    obox(so, fr, -1.5, 1.5, -1.6, 1.5, H, H + 0.14, CONCRETE, grey(0.6))
    obox(so, fr, 1.3, 2.15, -0.24, -0.2, 0.0, 1.98, SHEET, tone(SHEET, '#5d6b78'))             # the leaf stands open
    obox(so, fr, -0.35, 0.35, 0.2, 0.8, 0.0, 0.75, SHEET, tone(SHEET, '#7a654c'))               # the table with the book of the loads
    obox(so, fr, -0.2, 0.15, 0.3, 0.6, 0.75, 0.78, SHEET, tone(SHEET, '#d8d4c4'))


# ----------------------------------------------------------------------------- the bins and the tower

def bins(kit):
    so, de = kit.solid, kit.deco
    groups = (('W', *AT['binsW'], 15.1), ('E', *AT['binsE'], 15.0))
    if not kit.mine(groups[0][1], groups[0][2]):
        return
    for name, x, z, ux, uz, H in groups:
        fr = Frame(x, z, ux, uz)
        fr.y = min(y for y in (kit.h(*fr.xz(a, b)) for a in (-6, 0, 6) for b in (-3, 3)) if y is not None)
        kit.clear.append(fr.box(-6.8, 6.8, -3.6, 3.6))
        for k, a in enumerate((-3.25, 3.25)):
            y = -0.8
            while y < H - 0.01:                                       # the rings of the formwork: each pour has its own grey
                y1 = min(H, y + 1.25 if y >= 0 else 0.0)
                drum(so, fr, a, 0.0, 3.1, 3.1, y, y1, CONCRETE, grey(0.8 + 0.25 * h01('bin', name, k, round(y, 1)), 0.35 * h01('binw', name, k, round(y, 1))), 20,
                     streak=lambda q, k=k: 1.0 - 0.45 * (h01('bins', name, k, q) < 0.3) * (0.5 + 0.5 * h01('bind', name, k, q)))      # the streaks go down the whole bin
                y = y1
            de.rod(fr.P(a + 0.6, -3.12, 2.0), fr.P(a + 0.6, -3.12, 2.9), 0.28, RUST, (0.45, 0.33, 0.26), 8)             # the hatch of the outlet
        obox(so, fr, -6.9, 6.9, -3.6, 3.6, H, H + 0.22, CONCRETE, grey(0.62))                                               # the deck over both bins
        rail(kit, fr, [(-6.85, -3.55, H + 0.22), (6.85, -3.55, H + 0.22), (6.85, 3.55, H + 0.22), (-6.85, 3.55, H + 0.22)] + ([(-6.85, -1.0, H + 0.22)] if name == 'W' else [(-6.85, -3.55, H + 0.22)]))
        obox(so, fr, -1.3, 1.3, -1.0, 1.0, H + 0.22, H + 2.3, SHEET, tone(SHEET, '#6d5a4c'))                                # the head of the elevator
        obox(so, fr, -1.5, 1.5, -1.2, 1.2, H + 2.3, H + 2.38, SHEET, tone(SHEET, '#4a403a'))
        de.rod(fr.P(4.5, 2.6, H + 0.22), fr.P(4.5, 2.6, H + 3.4), 0.03, RUST, (0.5, 0.4, 0.33), 5)                           # a mast
        if name == 'W':                                                # invented: the stairs at the west end, the way up for a player
            base = max(y for y in (kit.h(*fr.xz(a, b)) for a in (-13, -8) for b in (-3.5, -1)) if y is not None) - fr.y
            l0, l1, top = stairs(kit, fr, -12.6, -2.6, base, H + 0.22)
            kit.free(fr, -17.0, -6.9, -4.6, 0.4)
            obox(so, fr, l1, -6.9, -3.1, -0.95, H + 0.17, H + 0.22, RUST, (0.72, 0.55, 0.45))
    # the shed between the groups: silicate brick, a flat roof, open to the north and to the south
    fr = Frame(*AT['shed'])
    fr.y = kit.floor(fr, -5.8, 5.8, -2.9, 2.9) + 0.05
    w = lambda *k: tone(SILICATE, '#bdb8ab', 0.8 + 0.25 * h01('shed', *k))
    obox(so, fr, -5.9, 5.9, -3.0, 3.0, -1.2, 0.0, CONCRETE, grey(0.6), 'y')
    kit.free(fr, -11.0, 11.0, -1.4, 1.4)
    for e in (-1, 1):
        kit.ramp(fr, e * 5.9, 0.0, e, 0, 2.2)
    for s in (-1, 1):
        obox(so, fr, -5.85, 5.85, s * 2.55, s * 2.9, 0.0, 4.2, SILICATE, w(s))
        obox(so, fr, s * 5.5, s * 5.85, -2.55, -1.2, 0.0, 4.2, SILICATE, w(s, 'a'))
        obox(so, fr, s * 5.5, s * 5.85, 1.2, 2.55, 0.0, 4.2, SILICATE, w(s, 'b'))
        obox(so, fr, s * 5.5, s * 5.85, -1.2, 1.2, 2.6, 4.2, SILICATE, w(s, 'c'))
    obox(so, fr, -6.1, 6.1, -3.15, 3.15, 4.2, 4.42, CONCRETE, grey(0.6))
    for o in (-0.45, 0.45):                                            # the screw conveyor in a trough along the shed
        bar(so, fr.P(-4.6, o, 0.75), fr.P(4.6, o, 0.75), fr.dir(0, 1), 0.05, 0.5, RUST, (0.5, 0.4, 0.3))
    obox(so, fr, -4.59, 4.59, -0.42, 0.42, 0.48, 0.53, RUST, (0.42, 0.34, 0.27))


def tower(kit):
    fr = Frame(*AT['tower'])
    if not kit.mine(*fr.o):
        return
    so = kit.solid
    H = 15.9
    fr.y = min(y for y in (kit.h(*fr.xz(a, b)) for a in (-4, 4) for b in (-4, 4)) if y is not None)
    kit.clear.append(fr.box(-4.3, 4.3, -4.3, 4.3))
    for i, a in enumerate((-2.02, 2.02)):
        for j, b in enumerate((-2.02, 2.02)):
            y = -0.8
            while y < H - 0.01:
                y1 = min(H, y + 1.5 if y >= 0 else 0.0)
                drum(so, fr, a, b, 2.0, 2.0, y, y1, CONCRETE, grey(0.9 + 0.22 * h01('tw', i, j, round(y, 1)), 0.25 * h01('tww', i, j, round(y, 1))), 16,
                     streak=lambda q, i=i, j=j: 1.0 - 0.4 * (h01('tws', i, j, q) < 0.3) * (0.5 + 0.5 * h01('twd', i, j, q)))
                y = y1
    obox(so, fr, -4.15, 4.15, -4.15, 4.15, H, H + 0.2, CONCRETE, grey(0.7))
    rail(kit, fr, [(-4.1, -4.1, H + 0.2), (4.1, -4.1, H + 0.2), (4.1, 4.1, H + 0.2), (-4.1, 4.1, H + 0.2), (-4.1, -4.1, H + 0.2)], h=1.2)
    for k in range(int(H / 0.3)):                                      # the ladder in its cage (nobody climbs it: the first 3 m are cut off)
        y = 3.0 + 0.3 * k
        if y < H + 1.0:
            kit.deco.rod(fr.P(-0.25, -4.25, y), fr.P(0.25, -4.25, y), 0.012, RUST, (0.55, 0.42, 0.34), 4, cap=False)
    for o in (-0.25, 0.25):
        kit.deco.rod(fr.P(o, -4.25, 3.0), fr.P(o, -4.25, H + 1.2), 0.02, RUST, (0.55, 0.42, 0.34), 4, cap=False)


# ----------------------------------------------------------------------------- the yard: the canopy, the chambers, the buffer

def block(kit):
    fr = Frame(*AT['block'])
    if not kit.mine(*fr.o):
        return
    so = kit.solid
    L, W, H = 18.0, 12.0, 11.2
    fr.y = kit.floor(fr, -L / 2, L / 2, -W / 2, W / 2, 6, 0.6) + 0.05
    obox(so, fr, -L / 2 - 0.3, L / 2 + 0.3, -W / 2 - 0.3, W / 2 + 0.3, -1.4, 0.0, CONCRETE, grey(0.6), 'y')
    for e in (-1, 1):
        kit.ramp(fr, e * (L / 2 + 0.3), 0.0, e, 0, 6.0)
    for i in range(4):
        for j in range(3):
            a, b = -L / 2 + 0.3 + (L - 0.6) * i / 3, -W / 2 + 0.3 + (W - 0.6) * j / 2
            obox(so, fr, a - 0.25, a + 0.25, b - 0.25, b + 0.25, -1.0, H - 0.6, CONCRETE, grey(0.9 + 0.2 * h01('bc', i, j), 0.3 * h01('bw', i, j)), 'yY')
    obox(so, fr, -L / 2 - 0.4, L / 2 + 0.4, -W / 2 - 0.4, W / 2 + 0.4, H - 0.6, H, CONCRETE, grey(0.5))
    for s in (-1, 1):                                                  # the upper walls of the long sides: the bunker over the ramp
        obox(so, fr, -L / 2, L / 2, s * (W / 2 - 0.04), s * (W / 2 + 0.2), 7.4, H - 0.606, PANEL, tone(PANEL, '#a9a69d', 0.85))
    obox(so, fr, -L / 2 - 0.2, -L / 2 + 0.04, -W / 2 + 0.046, W / 2 - 0.046, 7.4, H - 0.612, PANEL, tone(PANEL, '#a9a69d', 0.95))
    obox(so, fr, -L / 2 + 0.046, L / 2, -W / 2 + 0.046, W / 2 - 0.046, 7.4, 7.6, CONCRETE, grey(0.7))                         # its floor, between the walls


def chambers(kit):
    """Between the halls the scan has walls of 0.7 to 5 m on 63 x 30 m (centre 617.8, -383), the orthophoto grey rubble: the old
    chamber kiln without its roof. The plan is invented: 2 rows of 8 chambers at a middle passage, each with a door to the passage
    and one to the yard. It stands in the grid of the long hall, and its passage is the line of the track out of the tunnel kiln."""
    fr = Frame(*AT['chambers'])
    if not kit.mine(*fr.o):
        return
    so = kit.solid
    L, W = 60.0, 27.0
    fr.y = kit.floor(fr, -L / 2, L / 2, -W / 2, W / 2, 10) - 0.25
    red = lambda *k: tone(OLD, '#7d4a3a', 0.75 + 0.4 * h01('ch', *k))

    def wall(a0, b0, a1, b1, tag, t=0.75, low=1.0, high=4.4, gaps=(), wide=0.7):
        """A broken wall: pieces of 1.5 m, each with its own height; the neighbours differ by a metre at most. Two pieces have
        one face between them: only its part over the lower piece is there."""
        D = math.hypot(a1 - a0, b1 - b0)
        n = max(1, round(D / 1.5))
        u = np.array((a1 - a0, b1 - b0)) / D
        v = np.array((-u[1], u[0])) * t / 2
        y = low + (high - low) * h01(tag, 's')
        rows = []
        for k in range(n):
            y = min(high, max(low, y + (h01(tag, k) - 0.5) * 2.0))
            p, q = np.array((a0, b0)) + u * D * k / n, np.array((a0, b0)) + u * D * (k + 1) / n
            m = (p + q) / 2
            if any(abs(m @ u - g) < wide for g in gaps):
                rows.append(None)
                continue
            g = min(kit.h(*fr.xz(*m)) or fr.y, fr.y + 0.6) - fr.y - 0.5
            rows.append((p, q, g, round(y / 0.077) * 0.077 + 0.0101 * (k % 3) + (0.0047 if tag[0] == 'x' else 0.0)))          # courses of brick; no 2 tops of crossing walls in one plane
        for k, r in enumerate(rows):
            if r is None:
                continue
            p, q, g, top = r
            tint = red(tag, k)
            mid = np.array(fr.P(*((p + q) / 2), (g + top) / 2))
            P = lambda e, o, h: fr.P(*(e + o * v), h)
            _out(so, [P(p, -1, top), P(q, -1, top), P(q, 1, top), P(p, 1, top)], mid, OLD, tint)
            for o in (-1, 1):
                _out(so, [P(p, o, g), P(q, o, g), P(q, o, top), P(p, o, top)], mid, OLD, tint)
            for e, other in ((p, rows[k - 1] if k else None), (q, rows[k + 1] if k + 1 < n else None)):
                foot = g if other is None else other[3]
                if foot < top - 1e-6:
                    _out(so, [P(e, -1, foot), P(e, 1, foot), P(e, 1, top), P(e, -1, top)], mid, OLD, tint)

    kit.free(fr, -L / 2 - 4.0, L / 2 + 4.0, -1.5, 1.5)
    for s in (-1, 1):
        wall(-L / 2, s * W / 2, L / 2, s * W / 2, f'out{s}', 0.9, 0.8, 4.6, gaps=[np.array((-L / 2 + 7.5 * i + 3.75, s * W / 2)) @ np.array((1.0, 0.0)) for i in range(8)])
        wall(-L / 2, s * 2.0, L / 2, s * 2.0, f'in{s}', 0.9, 1.6, 4.8, gaps=[-L / 2 + 7.5 * i + 3.75 for i in range(8)])
        for i in range(9):
            a = -L / 2 + 7.5 * i
            wall(a, s * 2.44, a, s * (W / 2 - 0.44), f'x{s}{i}', 0.75, 0.9, 4.2, gaps=[8.7] if (s, i) == (1, 0) else (), wide=1.9)        # 1 cm into the long walls: no face in a face. The gap (its b): the south gate of the hall opens into the first chamber
    rnd = np.random.default_rng(1868)
    for k in range(40):                                                # lumps of the fallen vaults
        a, b = rnd.uniform(-L / 2 + 1, L / 2 - 1), rnd.uniform(-W / 2 + 1, W / 2 - 1)
        if abs(b) < 1.6:
            continue
        y = (kit.h(*fr.xz(a, b)) or fr.y) - fr.y
        r, t = rnd.uniform(0.4, 1.1), rnd.uniform(0, math.pi)
        f2 = Frame(*fr.xz(a, b), math.cos(t), math.sin(t), fr.y)
        obox(so, f2, -r, r, -r * 0.6, r * 0.6, y - 0.3, y + rnd.uniform(0.25, 0.7), OLD, red('lump', k), 'y')


def buffer(kit):
    """The end of the siding in the grass: a block of concrete with 2 horns (photo b08)."""
    fr = Frame(574.0, -455.5, 0.953, 0.302)
    if not kit.mine(*fr.o):
        return
    fr.y = kit.floor(fr, -1, 1, -1, 1, 2)
    obox(kit.solid, fr, -0.5, 0.5, -1.2, 1.2, -0.6, 0.75, CONCRETE, grey(1.1), 'y')
    for o in (-0.8, 0.8):
        obox(kit.solid, fr, -0.5, 0.1, o - 0.22, o + 0.22, 0.75, 1.25, CONCRETE, grey(1.1))


# ----------------------------------------------------------------------------- the south yard

def trestle(kit):
    fr = Frame(*AT['trestle'])                                         # from 725, -448 at the street to 701.5, -362
    if not kit.mine(*fr.o):
        return
    so, de = kit.solid, kit.deco
    L = 89.15
    ys = [kit.h(*fr.xz(a, 0)) for a in np.linspace(-L / 2, L / 2, 9)]
    fr.y = float(np.median([y for y in ys if y is not None]))
    H = 9.3
    n = 8
    for i in range(n + 1):
        a = -L / 2 + 0.6 + (L - 1.2) * i / n
        g = (kit.h(*fr.xz(a, 0)) or fr.y) - fr.y
        k = grey(0.95 + 0.2 * h01('tf', i), 0.4 * h01('tfw', i))
        for s in (-1, 1):
            obox(so, fr, a - 0.28, a + 0.28, s * 1.5 - 0.25, s * 1.5 + 0.25, g - 1.0, H - 0.9, CONCRETE, k, 'yY')
        for y in (4.2, H - 1.5):
            obox(so, fr, a - 0.22, a + 0.22, -1.25, 1.25, y, y + 0.5, CONCRETE, k)
    obox(so, fr, -L / 2, L / 2, -1.75, 1.75, H - 0.9, H - 0.1, CONCRETE, grey(0.85, 0.3))                                   # the deck: a trough of concrete
    obox(so, fr, -L / 2, L / 2, -1.2, 1.2, H - 0.1, H, CONCRETE, grey(0.6))
    for o in (-0.6, 0.25):                                              # 2 pipes in their lagging
        so.rod(fr.P(-L / 2, o, H + 0.3), fr.P(L / 2, o, H + 0.3), 0.22, SHEET, tone(SHEET, '#8a8a84'), 8)
    g = (kit.h(*fr.xz(-12.6, -3.3)) or fr.y) - fr.y
    l0, l1, top = stairs(kit, fr, -12.6, -3.9, g, H - 0.1, ahead=False)           # the steel stairs of photo b10
    obox(so, fr, l0, l1, -2.25, -1.75, H - 0.15, H - 0.1, RUST, (0.72, 0.55, 0.45))
    rail(kit, fr, [(-L / 2, 1.7, H - 0.1), (L / 2, 1.7, H - 0.1)])
    rail(kit, fr, [(-L / 2, -1.7, H - 0.1), (l0, -1.7, H - 0.1)])
    rail(kit, fr, [(l1, -1.7, H - 0.1), (L / 2, -1.7, H - 0.1)])
    for a in (-L / 2, L / 2):
        rail(kit, fr, [(a, -1.7, H - 0.1), (a, 1.7, H - 0.1)])
    # the short trestle beside it and the gallery of the belt to the hall
    f2 = Frame(723.0, -377.0, -0.207, 0.978, fr.y)
    for a in (-5.0, 5.0):
        for s in (-1, 1):
            obox(so, f2, a - 0.28, a + 0.28, s * 1.5 - 0.25, s * 1.5 + 0.25, -1.5, 8.4, CONCRETE, grey(1.0), 'yY')
    obox(so, f2, -6.0, 6.0, -1.75, 1.75, 8.4, 9.2, CONCRETE, grey(0.85, 0.3))
    q0, q1 = np.array((706.0, -374.6)), np.array((685.0, -378.6))
    f3 = Frame(*((q0 + q1) / 2), *(q1 - q0), fr.y)
    G = float(np.linalg.norm(q1 - q0))
    obox(so, f3, -G / 2, G / 2, -1.3, 1.3, 7.0, 9.6, SHEET, tone(SHEET, '#7c7468'))
    for a in (-G / 2 + 1.5, G / 2 - 6.0):
        for s in (-1, 1):
            obox(so, f3, a - 0.2, a + 0.2, s * 1.1 - 0.2, s * 1.1 + 0.2, -1.5, 7.0, CONCRETE, grey(1.0), 'yY')


# ----------------------------------------------------------------------------- the water towers

def water_towers(kit):
    so, de = kit.solid, kit.deco
    if kit.mine(726.6, -238.5):                                        # concrete: a shaft of rings, the tank as a bowl with a flat cone
        fr = Frame(726.6, -238.5, 1, 0)
        fr.y = kit.h(726.6, -238.5) or 0.0
        y = -1.0
        while y < 28.0:
            y1 = min(28.0, y + 1.6 if y >= 0 else 0.0)
            drum(so, fr, 0, 0, 1.75, 1.75, y, y1, CONCRETE, grey(1.15 + 0.2 * h01('wt', round(y, 1)), 0.15 * h01('wtw', round(y, 1))), 16)
            y = y1
        drum(so, fr, 0, 0, 1.75, 3.75, 28.0, 30.4, CONCRETE, grey(1.0), 16, 'y')
        drum(so, fr, 0, 0, 3.75, 3.75, 30.4, 33.3, CONCRETE, grey(1.1, 0.25), 16)
        drum(so, fr, 0, 0, 3.75, 0.5, 33.3, 34.3, CONCRETE, grey(0.7), 16, 'Y')
        de.rod(fr.P(0, 0, 34.3), fr.P(0, 0, 36.0), 0.03, RUST, (0.5, 0.4, 0.33), 5)
        obox(de, fr, -0.5, 0.5, -1.82, -1.72, 0.0, 2.0, RUST, (0.42, 0.33, 0.27))                                            # the steel door
        kit.clear.append(fr.box(-2.2, 2.2, -2.2, 2.2))
    if kit.mine(699.8, -278.1):                                        # red brick of the works, 1958: shaft, a wider tank on a corbel, a cone of sheet
        fr = Frame(699.8, -278.1, 0.96, 0.28)
        fr.y = kit.h(699.8, -278.1) or 0.0
        red = lambda *k: tone(OLD, '#8d4a3b', 0.85 + 0.25 * h01('wb', *k))
        for k, (y0, y1) in enumerate(((-1.0, 0.0), (0.0, 4.4), (4.4, 8.8), (8.8, 12.6))):
            drum(so, fr, 0, 0, 2.6 - 0.04 * k, 2.56 - 0.04 * k, y0, y1, OLD, red(k), 16)
        drum(so, fr, 0, 0, 2.44, 3.05, 12.6, 13.4, OLD, red('c'), 16, 'y')
        drum(so, fr, 0, 0, 3.05, 3.05, 13.4, 17.6, OLD, red('t'), 16)
        drum(so, fr, 0, 0, 3.25, 0.2, 17.6, 19.8, SHEET, tone(SHEET, '#5a4a40'), 16, 'yY')
        for t, y in ((0.3, 5.5), (2.4, 9.5), (4.4, 14.6), (1.2, 14.6)):                                                         # the dark openings
            r = 2.62 if y < 12 else 3.07
            f2 = Frame(*fr.xz(r * math.cos(t), r * math.sin(t)), -math.sin(t), math.cos(t), fr.y)
            obox(de, f2, -0.35, 0.35, -0.03, 0.03, y, y + 1.1, RUST, (0.2, 0.25, 0.3))
        f2 = Frame(*fr.xz(0, -2.62), 1, 0, fr.y)
        obox(de, f2, -0.5, 0.5, -0.03, 0.03, 0.0, 2.0, RUST, (0.15, 0.2, 0.25))                                                     # the door is gone
        kit.clear.append(fr.box(-3.3, 3.3, -3.3, 3.3))


PARTS = (hall, long_hall, bins, tower, block, chambers, buffer, trestle, booth, water_towers)


def outlines(x0, z0, x1, z1):
    """What the street and the plants of the scan must not touch (build_detail.keep_clear): the parts and the ways into them, as
    rings (game x, z). A bush of the scan in a gate closes it for the bot and for a player who does not jump."""
    S, W = 17.9, 18.6
    out = []

    def ring(name, a0, a1, b0, b1):
        fr = Frame(*AT[name])
        out.append([fr.xz(a0, b0), fr.xz(a1, b0), fr.xz(a1, b1), fr.xz(a0, b1)])
    ring('hall', -33.0, 30.0, -2.8, 2.8)                        # the line of the track through both gates and their ramps
    ring('hall', -17.8, -3.0, S / 2 + 0.3, S / 2 + 6.2)         # the annex and the square bins, the way to its door
    ring('hall', -3.4, 1.0, S / 2 + 1.4, S / 2 + 3.4)
    ring('long', -39.4, 39.8, -W / 2 - 0.5, W / 2 + 0.5)
    ring('long', -2.8, 2.8, -W / 2 - 8.0, -W / 2)               # the ramp of the north gate
    for a in (-24.0, 18.0):
        ring('long', a - 2.8, a + 2.8, W / 2, W / 2 + 3.0)
    for name in ('binsW', 'binsE'):
        ring(name, -7.0, 7.0, -3.7, 3.7)
    ring('binsW', -17.0, -6.9, -4.6, 0.4)                       # the stairs and the ground before them
    ring('shed', -11.0, 11.0, -3.1, 3.1)
    out.append([(498.6, -437.9), (501.6, -437.2), (509.0, -426.4), (503.6, -424.8)])       # from the shed to the ramp of the hall
    ring('tower', -4.4, 4.4, -4.4, 4.4)
    ring('block', -15.5, 15.5, -6.4, 6.4)
    ring('chambers', -34.0, 34.0, -1.5, 1.5)                    # the passage; the plants of the scan stay in the chambers
    ring('chambers', -31.5, -22.0, 1.5, 13.0)                   # the chamber at the south gate of the hall
    ring('trestle', -17.5, -5.0, -5.2, -1.6)                    # its stairs
    ring('booth', -1.5, 3.0, -1.7, 1.6)
    out += [[(x - r, z - r), (x + r, z - r), (x + r, z + r), (x - r, z + r)] for x, z, r in ((726.6, -238.5, 4.2), (699.8, -278.1, 3.4))]
    return [r for r in out if any(x0 - 40 < x < x1 + 40 and z0 - 40 < z < z1 + 40 for x, z in r)]


TOL, AREA = 0.003, 1e-4          # those of tools/check_detail.py


def _clip(poly, a, b):
    out = []
    f = lambda p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
    for p, q in zip(poly, poly[1:] + poly[:1]):
        s, t = f(p), f(q)
        if s >= 0:
            out.append(p)
        if (s > 0 > t) or (s < 0 < t):
            w = s / (s - t)
            out.append((p[0] + (q[0] - p[0]) * w, p[1] + (q[1] - p[1]) * w))
    return out


def _area(p):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) / 2


def tidy(shapes):
    """No two faces in one plane (requirement 71; `coplanar` of tools/check_detail.py is the judge). The parts are boxes that
    stand on and against each other: where a face lies wholly in another one, nobody sees it, and it goes. Returns the pairs
    that only share a part of a face, [(area, material, material, place)]: the parts must be moved to make them go."""
    faces = []
    for sh in shapes:
        for mat, g in sh.by.items():
            V = np.asarray(g['V'], float)
            for k, f in enumerate(g['F']):
                P = V[f]
                n = np.zeros(3)
                for a, b in zip(P, np.roll(P, -1, 0)):                # Newell
                    n += np.cross(a, b)
                L = np.linalg.norm(n)
                if L < 1e-12:
                    continue
                n /= L
                if n[int(np.argmax(np.abs(n) > 0.3))] < 0:
                    n = -n
                faces.append((float(np.mean(P @ n)), n, P, g, k, mat))
    groups = {}
    for f in faces:
        groups.setdefault(tuple(np.round(f[1], 2) + 0.0), []).append(f)
    dead, part = set(), []
    for fs in groups.values():
        fs.sort(key=lambda f: f[0])
        n = fs[0][1]
        ax = np.cross(n, (1.0, 0.0, 0.0) if abs(n[0]) < 0.9 else (0.0, 1.0, 0.0))
        ax /= np.linalg.norm(ax)
        ay = np.cross(n, ax)
        P2 = []
        for f in fs:
            q = [(float(p @ ax), float(p @ ay)) for p in f[2]]
            P2.append(q if _area(q) > 0 else q[::-1])
        bb = [(min(p[0] for p in q), max(p[0] for p in q), min(p[1] for p in q), max(p[1] for p in q)) for q in P2]
        A = [_area(q) for q in P2]
        for i, f in enumerate(fs):
            for j in range(i + 1, len(fs)):
                if fs[j][0] - f[0] >= TOL + 0.02:
                    break
                if bb[i][0] >= bb[j][1] or bb[j][0] >= bb[i][1] or bb[i][2] >= bb[j][3] or bb[j][2] >= bb[i][3] or f[1] @ fs[j][1] < 0.99999:
                    continue
                c = P2[i]
                for a, b in zip(P2[j], P2[j][1:] + P2[j][:1]):
                    c = _clip(c, a, b)
                    if not c:
                        break
                sq = _area(c) if len(c) > 2 else 0
                if sq <= AREA:
                    continue
                m = n * f[0] + ax * (sum(p[0] for p in c) / len(c)) + ay * (sum(p[1] for p in c) / len(c))
                if abs(f[1] @ (m - f[2][0]) - fs[j][1] @ (m - fs[j][2][0])) >= TOL:
                    continue
                ki, kj = (id(f[3]), f[4]), (id(fs[j][3]), fs[j][4])
                if ki in dead or kj in dead:
                    continue
                if sq >= A[j] - AREA / 2 and A[j] <= A[i]:
                    dead.add(kj)
                elif sq >= A[i] - AREA / 2:
                    dead.add(ki)
                else:
                    part.append((round(sq, 3), f[5][7:], fs[j][5][7:], [round(float(v), 2) for v in m]))
    part = [q for q in part]
    for sh in shapes:
        for mat, g in list(sh.by.items()):
            keep = [k for k in range(len(g['F'])) if (id(g), k) not in dead]
            if len(keep) == len(g['F']):
                continue
            V, F, uv, col = [], [], [], []
            for k in keep:
                f = g['F'][k]
                F.append(list(range(len(V), len(V) + len(f))))
                V += [g['V'][i] for i in f]
                uv += [g['uv'][i] for i in f]
                col += [g['col'][i] for i in f]
            g.update(V=V, F=F, uv=uv, col=col)
    return len(dead), part


def touches(rect):
    return rect[0] < RECT[2] and rect[2] > RECT[0] and rect[1] < RECT[3] and rect[3] > RECT[1]


def emit(kit, key, add):
    """The meshes of a place made by hand (`solid__<key>_<i>_<j>` …) without doubled faces. Returns its part of the extras."""
    i, j = kit.ij
    gone, part = tidy((kit.solid, kit.deco))
    if part:
        print(f'{key} {i} {j}: {len(part)} pairs of faces share a part of one plane, {sum(q[0] for q in part):.2f} m2: ' + '; '.join(f'{q[1]} | {q[2]} {q[0]} m2 at {q[3]}' for q in sorted(part, reverse=True)[:int(os.environ.get('K16_BRICK_PAIRS', 12))]))
    for name, sh in (('solid', kit.solid), ('deco', kit.deco), ('deco', getattr(kit, 'plain', None)), ('col', kit.col)):
        if sh:
            sh.emit(f'{name}__{key}_{i}_{j}', add)
    return dict(clear=[[round(float(v), 2) for v in r] for r in kit.clear], lit=getattr(kit, 'lights', []))


def build(i, j, ground, add, Shape, only=None):
    """The parts of the works in the tile (i, j) through `add`. Returns the rectangles (x0, z0, x1, z1) without trees."""
    if not touches(ground.rect):
        return []
    kit = Kit((i, j), ground, Shape)
    for part in PARTS:
        if only is None or part.__name__ in only:
            part(kit)
    return [[round(float(v), 2) for v in r] for r in emit(kit, 'bw', add)['clear']]
