"""The yard of Selhoztekhnika at Kalkūnes iela 19 as it was in September 2011 (AGENTS.md section 2r, no. 8): parts of the
quarter, called last by build_kvartal.py. Places, turns, sizes and roof heights come from the laser scan and the
orthophoto of 2010-2011; the faces come from photos of the roads (a reference only). All insides are inventions.

Parts: `SH_MAIN` (the repair works: the nave, the office block, the shops), `SH_WING` (the brick shell of 2 storeys that
nobody finished), `SH_NORTH` (the garages and the stores at the north side), `SH_STORE`, `SH_SE` (2 store halls),
`SH_YARD` (the fence, the columns of the hall without walls, the gravel, the machines).
A frame: x along the long side (the bearing of Kalkūnes iela), y to the street. Heights are above the ground height of the part.
"""
import math, random

import kv_site

MAT = {
    'gravel': ('dirt.jpg', (3.4, 3.4), '#a29c92', 1, 0), 'gravel_dark': ('dirt.jpg', (2.6, 2.6), '#77726a', 1, 0), 'oil': ('asphalt.jpg', (2.2, 2.2), '#3b3a38', .7, 0),
    'brick_sil': ('town_wall_silicate.jpg', (2, 2), '#cfccc2', .9, 0), 'brick_sil_old': ('town_wall_silicate.jpg', (2, 2), '#b3aea2', .9, 0),
    'brick_shell': ('town_wall_brick.jpg', (2, 2), '#9c5a45', .9, 0), 'conc_col': ('wt_concrete.jpg', (1.6, 2.4), '#9a968c', .95, 0),
    'panel_fence': ('town_wall_panel.jpg', (2.5, 2.2), '#9c988e', .95, 0), 'felt_old': ('town_roof_felt.jpg', (2, 2), '#5d5b57', .95, 0),
    'gate_brown': (None, 0, '#5a4034', .6, .2), 'machine_red': (None, 0, '#a3402f', .6, .3), 'machine_blue': (None, 0, '#3f6f96', .6, .3), 'machine_green': (None, 0, '#4f7a4a', .6, .3),
    'machine_yellow': (None, 0, '#c9a23a', .6, .3), 'tarp': (None, 0, '#c9cdd0', .8, 0), 'pit': (None, 0, '#24221f', .9, 0),
}
F1 = kv_site.F1
T, TI = .5, .2
OUT, INN = 'brick_sil', 'whitewash'


EAST = [(309.7, -46.2, 48.75, -30.0, 26.5, -13.0, 19.0),         # the hall of 2 heights and the slopes at its gates
        (299.8, -101.5, 51.5, -24.5, 20.0, -10.0, 11.0),         # the store
        (257, -34, 48.75, 34.0, 60.5, -4.0, 20.0)]               # the east part of the shell with its 4 gates


def _corners(cx, cz, deg, a0, a1, b0, b1):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [(cx + a * c - b * s, cz + a * s + b * c) for a, b in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))]


def outlines(x0, z0, x1, z1):
    """What the plants of the scan must not touch in a tile of the town (build_detail.keep_clear): the buildings that stand east of
    the site border, with the ways to their gates. Rings of (game x, z)."""
    return [r for r in (_corners(*e) for e in EAST) if max(p[0] for p in r) > x0 and min(p[0] for p in r) < x1 and max(p[1] for p in r) > z0 and min(p[1] for p in r) < z1]


def clear(x0, z0, x1, z1, cell=5.0):
    """The same places as boxes [x0, z0, x1, z1] for `clear` of a tile (no tree of the base tile there): a turned rectangle in cells."""
    out = []
    for cx, cz, deg, a0, a1, b0, b1 in EAST:
        n, m = math.ceil((a1 - a0) / cell), math.ceil((b1 - b0) / cell)
        for i in range(n):
            for j in range(m):
                r = _corners(cx, cz, deg, a0 + (a1 - a0) * i / n, a0 + (a1 - a0) * (i + 1) / n, b0 + (b1 - b0) * j / m, b0 + (b1 - b0) * (j + 1) / m)
                q = [round(min(p[0] for p in r), 1), round(min(p[1] for p in r), 1), round(max(p[0] for p in r), 1), round(max(p[1] for p in r), 1)]
                if q[2] > x0 and q[0] < x1 and q[3] > z0 and q[1] < z1: out.append(q)
    return out


def build(K, ground):
    """`K` = the module build_kvartal (its tools); `ground(x, z)` = the absolute height of the ground of the game."""
    from kv_lib import Side, Frame
    table, chair = K.table, K.chair

    # ---------------------------------------------------------------- tools
    def part(name, cx, cz, deg, y, title, cut):
        """`y` = the game height of the ground of the part."""
        b = K.new(name, cx, cz, deg, F1 + y, title)
        b.cut, b.keep, b.slabs, b.wood = cut, [], [], False
        b.gz = lambda u, v: ground(*b.f.game(u, v)) - b.f.g          # the ground in the frame of the part
        return b

    def out(m=OUT, F=0.0):
        return Side(m, (-999, 999, -9, F, 'plinth'))

    def inn(F=0.0, band=1.7, m=INN, low='paint_green'):
        return Side(m, (-999, 999, -9, F + band, low))

    def wall(b, along, c, t, a0, a1, z1, neg, pos, ops=(), F=0.0, o=0, z0=-.95, frame='frame', glass='glass_dirty', ends=True, edge=None, top=True):
        """A wall with its openings. `ops`: ('w', a0, a1, z0, z1, sash) a window; ('g', a0, a1, z1[, mat]) a gate of 2 leaves from the floor;
        ('d', a0, a1[, z1, hinge, kind, mat, swing]) a door; ('o', a0, a1, z0, z1) a plain opening. Heights of the openings are above the floor F."""
        holes = []
        for q in ops:
            k = q[0]
            if k == 'w': holes.append((q[1], q[2], F + q[3], F + q[4]))
            elif k == 'g': holes.append((q[1], q[2], F, F + q[3]))
            elif k == 'd': holes.append((q[1], q[2], F, F + (q[3] if len(q) > 3 else 2.1)))
            else: holes.append((q[1], q[2], F + q[3], F + q[4]))
        em = edge or next((m.default if hasattr(m, 'default') else m for m in ((pos, neg) if o > 0 else (neg, pos)) if m), OUT)
        b.wall(along, c, t, a0, a1, z0, z1, neg, pos, holes, edge=em, ends=ends, top=top, out=o)
        for q in ops:
            k = q[0]
            if k == 'w':
                w = q[2] - q[1]
                b.window(along, c, t, q[1], q[2], F + q[3], F + q[4], o or 1, q[5] if len(q) > 5 else max(1, round(w / .75)), frame, glass, sill=bool(o), set_back=min(.14, t / 2 - .02), transom=(q[4] - q[3]) > 1.6)
            elif k == 'g':
                m = (q[1] + q[2]) / 2; mt = q[4] if len(q) > 4 else 'gate_brown'; s = o or 1
                b.door(along, c, q[1], m, F, F + q[3], 'lo', s, mt, 'gate', t=.07); b.door(along, c, m, q[2], F, F + q[3], 'hi', s, mt, 'gate', t=.07)
            elif k == 'd':
                z1d = q[3] if len(q) > 3 else 2.1; hinge = q[4] if len(q) > 4 else 'lo'; kind = q[5] if len(q) > 5 else ('entrance' if o else 'room')
                mt = q[6] if len(q) > 6 else ('door_brown' if o else 'door_in'); s = q[7] if len(q) > 7 else (o or 1)
                b.door(along, c, q[1], q[2], F, F + z1d, hinge, s, mt, kind, casing=0 if o else t)

    def ramp(b, along, w0, w1, edge, s, F, slope=5.0, mat='slab'):
        """A slope of concrete from the ground up to a threshold. `along` = the axis of the wall, `edge` = its outer face, `s` = the way out."""
        mid = (w0 + w1) / 2
        g = lambda d: b.gz(*((mid, edge + s * d) if along == 'x' else (edge + s * d, mid)))
        run = 1.2
        for _ in range(4): run = max(1.2, (F - g(run) + .12) * slope)
        e, z = edge + s * run, min(g(run), g(run * .6)) - .12
        q = (lambda w, a, h: (w, a, h)) if along == 'x' else (lambda w, a, h: (a, w, h))
        w0, w1 = w0 - .25, w1 + .25
        b.poly([q(w0, edge, F - .01), q(w1, edge, F - .01), q(w1, e, z), q(w0, e, z)], mat, (0, 0, 1))
        for w, k in ((w0, -1), (w1, 1)): b.poly([q(w, edge, F - .01), q(w, e, z), q(w, edge, z)], mat, (k, 0, 0) if along == 'x' else (0, k, 0))

    def floor(b, x0, y0, x1, y1, z, name, top, mat='conc_floor', ceil=None):
        """A floor; `ceil` = the material of a flat ceiling at `top`, else the roof is seen from below."""
        b.poly([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], mat, (0, 0, 1))
        if ceil: b.poly([(x0, y0, top), (x1, y0, top), (x1, y1, top), (x0, y1, top)], ceil, (0, 0, -1))
        b.rooms.append(dict(name=name, flat='', rect=[x0, y0, x1, y1], z=[z, top], area=round((x1 - x0) * (y1 - y0), 1)))

    def slab(b, x0, x1, y0, y1, z, t=.25, top='felt_old', body='slab', par='', ph=.35, under=True):
        """A flat roof: its underside at z. `par`: the sides (e w n s) with a parapet."""
        b.box(x0, x1, y0, y1, z, z + t, body, skip='t' + ('' if under else 'b'))
        b.poly([(x0, y0, z + t), (x1, y0, z + t), (x1, y1, z + t), (x0, y1, z + t)], top, (0, 0, 1))
        for s in par:
            r = dict(e=(x1 - .25, x1, y0, y1), w=(x0, x0 + .25, y0, y1), n=(x0, x1, y1 - .25, y1), s=(x0, x1, y0, y0 + .25))[s]
            b.box(*r, z + t, z + t + ph, body, skip='b')

    def gable(b, axis, lo, hi, e0, e1, r, ze, zr, top='felt_old', under='slab', t=.22, over=.35, ze1=None, beams=6.0, beam='conc_col'):
        """A roof of 2 slopes: the ridge runs along `axis` from lo to hi at the cross place r; the eaves at e0 (height ze) and e1 (ze1)."""
        ze1 = ze if ze1 is None else ze1
        P = (lambda a, c, z: (a, c, z)) if axis == 'x' else (lambda a, c, z: (c, a, z))
        N = (lambda c, z: (0, c, z)) if axis == 'x' else (lambda c, z: (c, 0, z))
        for e, z, s in ((e0, ze, -1), (e1, ze1, 1)):
            k = (zr - z) / abs(r - e); eo, zo = e + s * over, z - k * over
            n = N(s * k, 1)
            b.poly([P(lo - over, eo, zo + t), P(hi + over, eo, zo + t), P(hi + over, r, zr + t), P(lo - over, r, zr + t)], top, n)
            b.poly([P(lo - over, eo, zo), P(hi + over, eo, zo), P(hi + over, r, zr), P(lo - over, r, zr)], under, tuple(-q for q in n))
            b.poly([P(lo - over, eo, zo), P(hi + over, eo, zo), P(hi + over, eo, zo + t), P(lo - over, eo, zo + t)], 'slab', N(s, 0))
            for a, q in ((lo - over, -1), (hi + over, 1)):
                b.poly([P(a, eo, zo), P(a, r, zr), P(a, r, zr + t), P(a, eo, zo + t)], 'slab', (q, 0, 0) if axis == 'x' else (0, q, 0))
            if beams:
                n_ = max(1, round((hi - lo) / beams))
                for i in range(1, n_):
                    a = lo + (hi - lo) * i / n_
                    b.beam(P(a, e - s * .45, z - .32 + k * .45), P(a, r, zr - .32), .3, .55, beam)

    def pediment(b, along, c, t, e0, e1, r, ze, zr, om, im, s, ze1=None):
        """The wall of a gable end above the eaves: a triangle on the wall (c, t); s = its outer side."""
        ze1 = ze if ze1 is None else ze1
        P = (lambda a, d, z: (a, d, z)) if along == 'x' else (lambda a, d, z: (d, a, z))
        for d, m, q in ((c + s * t / 2, om, s), (c - s * t / 2, im, -s)):
            b.poly([P(e0, d, ze), P(e1, d, ze1), P(r, d, zr)], m, (0, q, 0) if along == 'x' else (q, 0, 0))

    def lamps(b, name, pts, z, kind='tube', watts=60, sw=None):
        for i, (x, y) in enumerate(pts): b.lamp(x, y, z, name, kind, watts, sw if i == 0 else None)

    def grid(x0, x1, nx, y0, y1, ny):
        return [(x0 + (x1 - x0) * (i + .5) / nx, y0 + (y1 - y0) * (j + .5) / ny) for i in range(nx) for j in range(ny)]

    # ---------------------------------------------------------------- things
    def bench(b, x0, x1, y0, y1, z, vice=True):
        b.box(x0, x1, y0, y1, z + .8, z + .87, 'wood_old'); b.block(x0, x1, y0, y1, z, z + .87)
        with b.deco():
            for x in (x0 + .05, x1 - .11):
                for y in (y0 + .05, y1 - .11): b.box(x, x + .06, y, y + .06, z, z + .8, 'metal_dark')
            b.box(x0 + .05, x1 - .05, y0 + .05, y1 - .05, z + .25, z + .28, 'metal_dark')
            if vice: b.box(x0 + .25, x0 + .45, (y0 + y1) / 2 - .08, (y0 + y1) / 2 + .08, z + .87, z + 1.05, 'metal_grey')

    def drum(b, x, y, z, mat='machine_blue', h=.88, r=.29):
        b.rod((x, y, z), (x, y, z + h), r, mat, 12)

    def tyres(b, x, y, z, n=3, r=.52, lie=True):
        for i in range(n):
            if lie: b.rod((x + .03 * (i % 2), y, z + .28 * i), (x + .03 * (i % 2), y, z + .28 * i + .26), r, 'rubber', 12)
            else: b.rod((x + .3 * i, y, z + r), (x + .3 * i + .26, y, z + r), r, 'rubber', 12)

    def cabinet(b, x0, x1, y0, y1, z, h=1.9, mat='metal_grey'):
        b.box(x0, x1, y0, y1, z, z + h, mat)

    def crate(b, x0, x1, y0, y1, z, h=.6, mat='wood_pale'):
        b.box(x0, x1, y0, y1, z, z + h, mat)
        with b.deco():
            for q in (.08, h - .14): b.box(x0 - .012, x1 + .012, y0 - .012, y1 + .012, z + q, z + q + .07, 'wood_old')

    def engine(b, x, y, z):
        """An engine block on a stand."""
        b.box(x - .45, x + .45, y - .3, y + .3, z + .45, z + 1.0, 'metal_dark'); b.box(x - .3, x + .3, y - .22, y + .22, z + 1.0, z + 1.18, 'metal_grey')
        with b.deco():
            for u in (-.4, .4):
                for v in (-.25, .25): b.box(x + u - .03, x + u + .03, y + v - .03, y + v + .03, z, z + .45, 'steel_rust')
            b.rod((x + .45, y, z + .7), (x + .62, y, z + .7), .16, 'metal_grey', 10)
        b.block(x - .45, x + .45, y - .3, y + .3, z, z + .45)

    def lathe(b, x, y, z, along='x', L=2.4):
        q = (lambda u, v: (x + u, y + v)) if along == 'x' else (lambda u, v: (x + v, y + u))
        def bx(u0, u1, v0, v1, z0, z1, m):
            (a0, c0), (a1, c1) = q(u0, v0), q(u1, v1); b.box(min(a0, a1), max(a0, a1), min(c0, c1), max(c0, c1), z + z0, z + z1, m)
        bx(-L / 2, -L / 2 + .5, -.35, .35, 0, .8, 'machine_green'); bx(L / 2 - .4, L / 2, -.3, .3, 0, .8, 'machine_green'); bx(-L / 2, L / 2, -.22, .22, .8, .95, 'metal_grey')
        bx(-L / 2, -L / 2 + .6, -.32, .32, .95, 1.4, 'machine_green'); bx(L / 2 - .45, L / 2 - .1, -.15, .15, .95, 1.25, 'machine_green'); bx(-.2, .2, -.3, .3, .95, 1.15, 'metal_dark')
        (a0, c0), (a1, c1) = q(-L / 2 + .6, 0), q(-L / 2 + .85, 0); b.rod((a0, c0, z + 1.2), (a1, c1, z + 1.2), .13, 'metal', 10)

    def wheel(b, x, y, z, r, w, ax):
        d = (w / 2, 0) if ax == 'x' else (0, w / 2)
        b.rod((x - d[0], y - d[1], z), (x + d[0], y + d[1], z), r, 'rubber', 12); b.rod((x - d[0] * 1.04, y - d[1] * 1.04, z), (x + d[0] * 1.04, y + d[1] * 1.04, z), r * .5, 'metal_grey', 8)

    def obox(b, x, y, a, u0, u1, v0, v1, z0, z1, mat):
        """A box turned by the angle `a` round (x, y): u along, v across."""
        c, s = math.cos(a), math.sin(a)
        p = [(x + u * c - v * s, y + u * s + v * c) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        lo, hi = [(*q, z0) for q in p], [(*q, z1) for q in p]
        b.poly(hi, mat, (0, 0, 1)); b.poly(lo, mat, (0, 0, -1))
        for i in range(4):
            j = (i + 1) % 4; n = (p[j][1] - p[i][1], -(p[j][0] - p[i][0]), 0)
            b.poly([lo[i], lo[j], hi[j], hi[i]], mat, n)

    def owheel(b, x, y, a, u, v, z, r, w):
        c, s = math.cos(a), math.sin(a)
        p = lambda vv: (x + u * c - vv * s, y + u * s + vv * c, z)
        b.rod(p(v - w / 2), p(v + w / 2), r, 'rubber', 12)
        with b.deco(): b.rod(p(v - w / 2 - .01), p(v + w / 2 + .01), r * .5, 'metal_grey', 8)

    def tractor(b, x, y, z, a, mat='machine_red', wheels=True):
        """A tractor of the kind MTZ; without the front wheels it stands on blocks."""
        obox(b, x, y, a, -.2, 1.9, -.35, .35, z + .75, z + 1.45, mat); obox(b, x, y, a, -1.5, -.1, -.75, .75, z + 1.05, z + 1.2, 'metal_dark')
        obox(b, x, y, a, -1.5, -.15, -.7, .7, z + 1.2, z + 2.45, mat)
        with b.deco():
            obox(b, x, y, a, -1.52, -1.5, -.62, .62, z + 1.6, z + 2.35, 'glass_dirty'); obox(b, x, y, a, -.15, -.13, -.62, .62, z + 1.6, z + 2.35, 'glass_dirty')
            obox(b, x, y, a, 1.25, 1.35, .2, .3, z + 1.45, z + 2.3, 'steel_rust')
        obox(b, x, y, a, -1.4, 1.8, -.25, .25, z + .45, z + .75, 'metal_dark')
        for v in (-.85, .85): owheel(b, x, y, a, -.85, v, z + .78, .78, .42)
        if wheels:
            for v in (-.7, .7): owheel(b, x, y, a, 1.55, v, z + .42, .42, .24)
        else:
            for v in (-.45, .45): obox(b, x, y, a, 1.35, 1.75, v - .18, v + .18, z, z + .45, 'wood_old')

    def truck(b, x, y, z, a, cab='machine_blue', body='wood_old', L=6.4):
        """A lorry of the kind GAZ-53 with a wooden body."""
        obox(b, x, y, a, -L / 2, L / 2, -.42, .42, z + .7, z + .9, 'metal_dark')
        obox(b, x, y, a, L / 2 - 1.5, L / 2, -1.0, 1.0, z + .9, z + 1.55, cab); obox(b, x, y, a, L / 2 - 2.7, L / 2 - 1.3, -1.05, 1.05, z + .9, z + 2.4, cab)
        with b.deco():
            obox(b, x, y, a, L / 2 - 1.32, L / 2 - 1.28, -.9, .9, z + 1.65, z + 2.25, 'glass_dirty')
            for v in (-.75, .75): obox(b, x, y, a, L / 2 - .02, L / 2 + .02, v - .12, v + .12, z + 1.15, z + 1.4, 'white')
        obox(b, x, y, a, -L / 2, L / 2 - 2.8, -1.15, 1.15, z + 1.15, z + 1.25, body)
        for u0, u1, v0, v1 in ((-L / 2, L / 2 - 2.8, -1.15, -1.1), (-L / 2, L / 2 - 2.8, 1.1, 1.15), (-L / 2, -L / 2 + .05, -1.15, 1.15), (L / 2 - 2.85, L / 2 - 2.8, -1.15, 1.15)):
            obox(b, x, y, a, u0, u1, v0, v1, z + 1.25, z + 1.85, body)
        for u in (L / 2 - .9, -L / 2 + 1.4):
            for v in (-.9, .9): owheel(b, x, y, a, u, v, z + .48, .48, .3)

    def trailer(b, x, y, z, a, L=6.0, mat='machine_green', flat=False):
        """A tractor trailer 2PTS-4; `flat`: without its wheels, on the ground."""
        h = .35 if flat else .95
        obox(b, x, y, a, -L / 2, L / 2, -1.1, 1.1, z + h, z + h + .1, 'wood_old')
        for u0, u1, v0, v1 in ((-L / 2, L / 2, -1.1, -1.05), (-L / 2, L / 2, 1.05, 1.1), (-L / 2, -L / 2 + .05, -1.1, 1.1), (L / 2 - .05, L / 2, -1.1, 1.1)):
            obox(b, x, y, a, u0, u1, v0, v1, z + h + .1, z + h + .7, mat)
        if not flat:
            obox(b, x, y, a, -L / 2 + .3, L / 2 - .3, -.4, .4, z + .7, z + h, 'metal_dark')
            for u in (-L / 2 + 1.1, L / 2 - 1.1):
                for v in (-.95, .95): owheel(b, x, y, a, u, v, z + .45, .45, .26)
            with b.deco(): obox(b, x, y, a, L / 2, L / 2 + 1.5, -.05, .05, z + .6, z + .68, 'steel_rust')
        else:
            for u in (-L / 2 + .8, L / 2 - .8): obox(b, x, y, a, u - .15, u + .15, -.9, .9, z, z + h, 'wood_old')

    def plough(b, x, y, z, a):
        obox(b, x, y, a, -1.4, 1.4, -.06, .06, z + .65, z + .75, 'machine_red')
        for i in range(4):
            u = -1.1 + i * .7
            obox(b, x, y, a, u - .05, u + .05, -.05 + i * .25 - .4, .05 + i * .25 - .4, z + .1, z + .7, 'steel_rust'); obox(b, x, y, a, u - .3, u + .1, i * .25 - .5, i * .25 - .3, z, z + .28, 'steel_rust')
        owheel(b, x, y, a, 1.2, .5, z + .32, .32, .12)

    def seeder(b, x, y, z, a):
        obox(b, x, y, a, -.35, .35, -1.8, 1.8, z + .75, z + 1.25, 'machine_red'); obox(b, x, y, a, -.45, .45, -1.85, 1.85, z + 1.25, z + 1.3, 'steel_rust')
        with b.deco():
            for i in range(12): obox(b, x, y, a, -.6, -.3, -1.65 + i * .3 - .02, -1.65 + i * .3 + .02, z + .1, z + .75, 'steel_rust')
        for v in (-1.95, 1.95): owheel(b, x, y, a, 0, v, z + .55, .55, .14)

    def combine(b, x, y, z, a, mat='machine_red'):
        """A combine harvester of the kind Niva SK-5, without its header."""
        obox(b, x, y, a, -2.6, 1.6, -1.2, 1.2, z + 1.0, z + 2.5, mat); obox(b, x, y, a, -3.4, -2.6, -1.0, 1.0, z + 1.3, z + 2.3, mat)
        obox(b, x, y, a, -.6, 1.4, -1.0, 1.0, z + 2.5, z + 3.3, mat); obox(b, x, y, a, 1.6, 2.8, -.7, .7, z + 1.9, z + 3.3, 'metal_dark')
        with b.deco():
            obox(b, x, y, a, 2.8, 2.83, -.62, .62, z + 2.3, z + 3.2, 'glass_dirty'); obox(b, x, y, a, -1.2, -1.0, 1.2, 3.0, z + 3.0, z + 3.3, 'steel_rust')
        obox(b, x, y, a, 2.0, 3.6, -.5, .5, z + .6, z + 1.2, 'steel_rust')
        for v in (-1.35, 1.35): owheel(b, x, y, a, 1.2, v, z + .75, .75, .45); owheel(b, x, y, a, -2.6, v * .8, z + .45, .45, .25)

    def pallet_stack(b, x, y, z, n, w=1.2, d=.8):
        for i in range(n): b.box(x - w / 2, x + w / 2, y - d / 2, y + d / 2, z + i * .15, z + i * .15 + .13, 'wood_pale')

    # ================================================================ the repair works: 45 x 86 m, the nave along the yard road
    b = part('SH_MAIN', 257, -34, 48.75, -.65, 'Сельхозтехника — ремонтные мастерские', .86)
    F = .85
    XW, XN, XA, XE, XAE, XM, XM2, XL = -51.5, -35.5, -32.0, -6.5, -9.5, -25.0, -19.0, -11.0
    YN, YA, YM2, YL, Y4, Y18, Y23, YS = -44.5, -20.0, -12.0, -2.0, 4.0, 18.0, 23.5, 41.5
    NZE, NZR, XR = 8.8, 9.7, -43.5                                    # the nave: eaves, ridge, the place of the ridge
    MIDH, LOWH, PASSH, LT2H = 8.2, 4.3, 8.4, 6.7
    WZE, WZR, WYR = 7.3, 8.1, 11.0                                    # the smithy: eaves, ridge
    SZE, SZR, SYR = 8.7, 9.3, 32.5                                    # the machine shop
    AF = [F, F + 3.3, F + 6.6]; AC = [f + 3.05 for f in AF]; ATOP = AC[2] + .25      # the office block: floors, ceilings, the top of its roof
    o_, i_ = out(F=F), inn(F)
    BAY = [-40.5 + 6 * i for i in range(14)]
    GATES = (2, 6, 10)
    # ---- the nave
    ops = []
    for i, y in enumerate(BAY):
        if i in GATES: ops.append(('g', y - 2.0, y + 2.0, 4.2))
        else: ops += [('w', y - 2.2, y + 2.2, 1.2, 3.6), ('w', y - 2.2, y + 2.2, 5.2, 6.6)]
    wall(b, 'y', XW + T / 2, T, YN, YS, NZE, o_, i_, ops, F, -1)
    for i in GATES: ramp(b, 'y', BAY[i] - 2.0, BAY[i] + 2.0, XW, -1, F)
    wall(b, 'x', YN + T / 2, T, XW + T, XN, NZE, o_, i_, [('g', XR - 2.0, XR + 2.0, 4.2), ('w', -50.2, -46.6, 5.2, 6.6), ('w', -40.4, -36.8, 5.2, 6.6)], F, -1, ends=False)
    ramp(b, 'x', XR - 2.0, XR + 2.0, YN, -1, F)
    pediment(b, 'x', YN + T / 2, T, XW, XN, XR, NZE, NZR, OUT, INN, -1)
    wall(b, 'x', YS - T / 2, T, XW + T, XN, NZE, i_, o_, [('w', -49.9, -45.5, 1.2, 3.6), ('w', -41.5, -37.1, 1.2, 3.6), ('w', -49.9, -45.5, 5.2, 6.6), ('w', -41.5, -37.1, 5.2, 6.6)], F, 1, ends=False)
    pediment(b, 'x', YS - T / 2, T, XW, XN, XR, NZE, NZR, OUT, INN, 1)
    with b.deco(): b.box(XR - 3.0, XR + .6, YS - .02, YS + .03, NZE + .1, NZR - .25, 'felt_old')      # the gable has lost its boards
    gable(b, 'y', YN, YS, XW, XN, XR, NZE, NZR)
    # the east wall of the nave: to the engine shop, the passage and the machine shop
    east = Side(INN, (-999, 999, -9, F + 1.7, 'paint_green'), (YA, YL, MIDH + .25, 99, OUT), (YL, Y23, PASSH + .25, 99, OUT))
    wall(b, 'y', XN - T / 2, T, YA, YS - T, NZE, i_, east, [('o', -13.0, -8.0, 0, 4.6), ('o', 5.0, 10.0, 0, 4.2), ('o', 29.0, 34.0, 0, 4.4)], F, 0, ends=False, edge=OUT)
    # the aisle at the office block: columns under a flat roof
    wall(b, 'x', YN + T / 2, T, XN, XA, NZE + .6, o_, i_, [('d', -34.3, -33.3, 2.1)], F, -1, ends=False)
    ramp(b, 'x', -34.3, -33.3, YN, -1, F, 3.0)
    slab(b, XN, XA, YN, YA, NZE, par='n')
    for y in (-38.5, -32.5, -26.5, -20.5): b.box(XN - .25, XN + .25, y - .25, y + .25, F, NZE - .6, 'conc_col')
    b.box(XN - .25, XN + .25, YN + T, YA, NZE - .6, NZE, 'conc_col')
    wall(b, 'x', YA + .19, .38, XN, XA, NZE, i_, i_, [('d', -34.4, -33.2, 2.4, 'lo', 'shed', 'door_rust')], F, 0, ends=False)
    floor(b, XW + T, YN + T, XN - T, YS - T, F, 'Ремонтный цех', NZE)
    floor(b, XN - T, YN + T, XA, YA, F, 'Проход', NZE); lamps(b, 'Проход', [(-33.8, -38.0), (-33.8, -26.0)], NZE, 'bell', 150, (XA, -30.6, -1, 0, F))
    # the columns of the crane, its rails and the bridge
    for y in BAY + [BAY[-1] + 6]:
        for x in (XW + T, XN - T - .45):
            if not (x > XN - 2 and y - 3 < YA): b.box(x, x + .45, y - 3.25, y - 2.75, F, 6.4, 'conc_col')
    for x in (XW + T + .1, XN - T - .35): b.box(x, x + .25, YN + T + .3, YS - T - .3, 6.4, 6.75, 'steel_rust')
    cy = 13.0
    b.box(XW + T + .1, XN - T - .1, cy - .5, cy - .2, 6.75, 7.5, 'machine_yellow'); b.box(XW + T + .1, XN - T - .1, cy + .2, cy + .5, 6.75, 7.5, 'machine_yellow')
    b.box(-46.0, -45.0, cy - .6, cy + .6, 6.6, 7.2, 'metal_dark')
    with b.deco(): b.rod((-45.5, cy, 6.6), (-45.5, cy, 3.6), .02, 'metal_dark', 5); b.box(-45.65, -45.35, cy - .1, cy + .1, 3.3, 3.6, 'machine_yellow')
    lamps(b, 'Ремонтный цех', grid(XW + 4, XN - 4, 2, YN + 3, YS - 3, 8), NZE - .6, 'bell', 250, (XW + T, BAY[2] + 2.5, 1, 0, F))
    # the things of the nave: 3 repair places at the gates, benches at the wall between them
    tractor(b, -44.5, BAY[2] + .4, F, math.radians(182), 'machine_red', wheels=False)
    engine(b, -40.6, BAY[2] - 2.6, F); crate(b, -39.4, -38.2, BAY[2] + 2.0, BAY[2] + 2.9, F, .7)
    # the tractor waits for a part since 1991: the order lies on the bench beside it, the part is in the store of the office block, its crate never opened
    bench(b, -49.6, -48.8, BAY[2] + 2.3, BAY[2] + 4.3, F, False)
    with b.deco(): b.box(-49.45, -49.15, BAY[2] + 2.9, BAY[2] + 3.32, F + .87, F + .874, 'paper'); b.box(-49.3, -49.0, BAY[2] + 3.5, BAY[2] + 3.62, F + .87, F + .9, 'metal_dark')
    b.poly([(-47.5, BAY[6] - 1.0, F + .012), (-39.5, BAY[6] - 1.0, F + .012), (-39.5, BAY[6] + 1.0, F + .012), (-47.5, BAY[6] + 1.0, F + .012)], 'pit', (0, 0, 1))      # the inspection pit under its boards
    for i in range(7): b.box(-47.4 + i * 1.14, -46.4 + i * 1.14, BAY[6] - 1.05, BAY[6] + 1.05, F + .012, F + .06, 'wood_old')
    truck(b, -43.6, BAY[10] + .2, F, math.radians(180), 'machine_blue')
    for y0 in (BAY[0] - 1.5, BAY[4] - 1.5, BAY[8] - 1.5, BAY[12] - 1.5): bench(b, XW + T + .5, XW + T + 1.3, y0, y0 + 2.6, F)
    for i, (x, y) in enumerate(((-36.9, -8.0), (-37.0, -7.2), (-36.8, 2.0), (-37.2, 16.5), (-36.9, 17.4), (-36.9, 26.0))): drum(b, x, y, F, ('machine_blue', 'steel_rust', 'machine_green')[i % 3])
    tyres(b, -37.1, 22.0, F, 4); tyres(b, -37.0, 23.4, F, 2); tyres(b, -50.3, 38.5, F, 3, .62); tyres(b, -49.0, 39.6, F, 2, .62)
    pallet_stack(b, -37.2, 38.0, F, 6); crate(b, -50.4, -49.2, -43.4, -42.2, F, .9); crate(b, -50.3, -49.3, -42.0, -41.0, F, .6)
    engine(b, -38.0, 5.0, F); cabinet(b, -36.6, -36.05, 13.5, 15.5, F); cabinet(b, -36.6, -36.05, -4.4, -2.6, F, 1.7, 'machine_green')
    with b.deco(): b.box(XW + T + .01, XW + T + .03, BAY[4] - 1.6, BAY[4] + 1.6, F + 1.9, F + 2.9, 'goods1'); b.box(XW + T + .012, XW + T + .034, BAY[8] - 1.4, BAY[8] + 1.4, F + 2.0, F + 2.8, 'paper')
    # ---- the office block: 3 storeys, a corridor through each, the stair at the yard corner
    aw = Side(INN, (-999, 999, -9, F + 1.7, 'paint_green'), (-999, 999, NZE + .25, 99, OUT))
    io = lambda f: Side('paint_office', (-999, 999, -9, f, 'slab'))
    north, eastw, south = [], [], []
    for k, f in enumerate(AF):
        d = f - F
        north += [('w', -29.6, -27.4, d + .9, d + 2.4), ('w', -23.2, -21.0, d + .9, d + 2.4), ('w', -17.8, -15.8, d + .9, d + 2.4), ('w', -12.9, -11.5, d + 2.0 if k < 2 else d + .9, d + 3.2 if k < 2 else d + 2.4)]
        eastw += [('w', -28.0, -25.8, d + .9, d + 2.4), ('w', -24.0, -21.8, d + .9, d + 2.4)] + ([('d', -32.55, -31.45, 2.15)] if k == 0 else [('w', -32.8, -31.2, d + .9, d + 2.4)]) + [('w', -42.4, -40.6, d + .9, d + 2.4)] * (k > 0)
        if k: south += [('w', -18.2, -16.2, d + .9, d + 2.4), ('w', -14.3, -12.3, d + .9, d + 2.4)]
    wall(b, 'x', YN + T / 2, T, XA, XAE, ATOP + .35, o_, 'paint_office', north, F, -1)
    wall(b, 'y', XAE - T / 2, T, YN + T, YA - T, ATOP + .35, 'paint_office', o_, eastw, F, 1, ends=False)
    ramp(b, 'y', -32.55, -31.45, XAE, 1, F, 3.0)
    sside = Side(OUT, (XA, XM2, -9, MIDH, INN), (XM2, XL, -9, LOWH, INN), (-999, 999, -9, F, 'plinth'))
    wall(b, 'x', YA - T / 2, T, XA, XAE, ATOP + .35, 'paint_office', sside, south + [('d', -29.5, -28.4, 2.1, 'lo', 'shed', 'door_rust', 1)], F, 1)
    wall(b, 'y', XA + T / 2, T, YN + T, YA - T, ATOP + .35, aw, 'paint_office', [('d', -32.6, -31.4, 2.15, 'lo', 'shed', 'door_brown', -1), ('w', -42.6, -39.4, 1.0, 2.3, 3), ('d', -26.6, -25.2, 2.15, 'hi', 'shed', 'door_rust', -1)], F, 0, ends=False, edge=OUT)
    xi0, xi1, yi0, yi1 = XA + T, XAE - T, YN + T, YA - T
    CY0, CY1, SX = -33.1, -30.9, -14.5                                   # the corridor between 2 walls, the wall of the stair hall
    NAMES = [(('Диспетчерская', 'Раздевалка', 'Душевая'), ('Инструментальная', 'Столовая', 'Склад запчастей')),
             (('Бухгалтерия', 'Кабинет начальника', 'Приёмная'), ('Красный уголок', 'Отдел кадров', 'Архив')),
             (('Чертёжная', 'Радиоузел', 'Кладовая'), ('Актовый зал', 'Профком', 'Комната отдыха'))]
    NX, SXs = [xi0, -25.0, -19.0, SX], [xi0, -22.0, -15.0, xi1]
    for k, f in enumerate(AF):
        c = AC[k]; d = f - F
        dn = [('d', -28.9, -28.0, 2.1), ('d', -22.6, -21.7, 2.1), ('d', -17.4, -16.5, 2.1), ('o', -13.6, -11.0, 0, 2.4)]
        ds = [('d', -27.3, -26.4, 2.1), ('d', -19.0, -18.1, 2.1), ('d', -13.2, -12.3, 2.1)]
        wall(b, 'x', CY0, TI, xi0, xi1, c, 'paint_office', 'paint_office', dn, f, 0, z0=f, ends=False, edge='plaster')
        wall(b, 'x', CY1, TI, xi0, xi1, c, 'paint_office', 'paint_office', ds, f, 0, z0=f, ends=False, edge='plaster')
        for x in NX[1:]: wall(b, 'y', x, TI, yi0, CY0 - TI / 2, c, 'paint_office', 'paint_office', (), f, 0, z0=f, ends=False, edge='plaster')
        for x in SXs[1:-1]: wall(b, 'y', x, TI, CY1 + TI / 2, yi1, c, 'paint_office', 'paint_office', (), f, 0, z0=f, ends=False, edge='plaster')
        b.room('Коридор', xi0, CY0 + TI / 2, xi1, CY1 - TI / 2, f, c, 'linoleum')
        lamps(b, 'Коридор', [(-27.0, -32.0), (-16.0, -32.0)], c, 'tablet', 40, (xi0 + 1.6, CY0 + TI / 2, 0, 1, f))
        for j in range(3):
            n, s = NAMES[k][0][j], NAMES[k][1][j]
            x0, x1 = NX[j] + (TI / 2 if j else 0), NX[j + 1] - TI / 2
            b.room(n, x0, yi0, x1, CY0 - TI / 2, f, c, 'tile_floor' if n == 'Душевая' else 'linoleum')
            lamps(b, n, [((x0 + x1) / 2, -38.6)], c, 'tube', 50, (dn[j][2] + .35, CY0 - TI / 2, 0, -1, f))
            x0, x1 = SXs[j] + (TI / 2 if j else 0), SXs[j + 1] - (TI / 2 if j < 2 else 0)
            b.room(s, x0, CY1 + TI / 2, x1, yi1, f, c, 'conc_floor' if 'клад' in s.lower() or 'Склад' in s else 'linoleum')
            lamps(b, s, [((x0 + x1) / 2, -25.6)] + ([((x0 + x1) / 2 + 2.4, -25.6)] if x1 - x0 > 8 else []), c, 'tube', 50, (ds[j][2] + .35, CY1 + TI / 2, 0, 1, f))
        # the stair hall: 2 flights of 11 risers and a landing at the yard wall
        sx0, sx1, sm = SX + TI / 2, xi1, (SX + TI / 2 + xi1) / 2
        b.room('Лестница', sx0, -34.6, sx1, CY0 - TI / 2, f, c, 'terrazzo', 'whitewash')
        b.rooms.append(dict(name='Площадка', flat='', rect=[sx0, yi0, sx1, -34.6], z=[f, c], area=round((sx1 - sx0) * (-34.6 - yi0), 1)))
        b.poly([(sx0, yi0, c), (sx1, yi0, c), (sx1, -34.6, c), (sx0, -34.6, c)], 'whitewash', (0, 0, -1)) if k == 2 else None
        b.lamp(sm, -36.4, c, 'Лестница', 'tablet', 40, (sx0 + 1.2, CY0 - TI / 2, 0, -1, f) if k == 0 else None)
        if K.kv_lib.GAME:                         # one switch at the foot of the stair for the lamps of the 3 storeys
            if k == 0: stair_sw = b.switches[-1]
            else: stair_sw.setdefault('also', []).append(len(b.lamps) - 1)
        if k < 2:
            K.flight(b, sx0, sm - .08, -34.9, f, -38.2, f + 1.65, 11); K.flight(b, sm + .08, sx1, -37.9, f + 1.65, -34.6, f + 3.3, 11)
            b.box(sx0, sx1, yi0, -38.2, f + 1.5, f + 1.65, 'terrazzo')
            b.rail([(sm, -34.9, f), (sm, -38.2, f + 1.65)], .95, 'metal_dark'); b.rail([(sm, -38.2, f + 1.65), (sm, -34.6, f + 3.3)], .95, 'metal_dark')
        if k == 2: b.rail([(sx0, -34.6, f), (sm + .08, -34.6, f)], .95, 'metal_dark')
        if k == 0: b.poly([(sx0, yi0, f), (sx1, yi0, f), (sx1, -34.6, f), (sx0, -34.6, f)], 'terrazzo', (0, 0, 1))
        if k < 2: b.slabs.append((xi0, yi0, xi1, yi1, c, c + .25))
    for k in (0, 1):                                                       # the edges of the stair opening in the slabs
        c = AC[k]; b.box(SX + TI / 2, xi1, -34.6, -34.5, c, c + .25, 'slab', skip='tb')
    slab(b, XA, XAE, YN, YA, AC[2], par='', under=False)
    # the furniture of the offices
    f0, f1, f2 = AF
    table(b, -30.8, -29.2, -42.8, -42.0, f0); chair(b, -30.0, -41.5, f0, -1); cabinet(b, -26.2, -25.3, -43.8, -43.3, f0, 1.2, 'wood_brown')
    with b.deco():
        b.box(-27.6, -25.6, yi0 + .01, yi0 + .03, f0 + 1.2, f0 + 2.0, 'wood_pale')        # the board of the keys
        for i in range(12): b.box(-27.45 + i * .16, -27.4 + i * .16, yi0 + .03, yi0 + .04, f0 + 1.45, f0 + 1.6, 'metal')
        b.box(xi0 + .01, xi0 + .03, -37.0, -35.0, f0 + 1.3, f0 + 2.2, 'paper')
    for i in range(8): cabinet(b, -24.7 + i * .62, -24.12 + i * .62, -43.9, -43.4, f0, 1.85, 'metal_grey' if i % 3 else 'machine_green')
    b.box(-24.6, -19.6, -39.6, -39.2, f0, f0 + .45, 'wood_brown')
    for x in (-18.2, -16.6): b.box(x - .05, x + .05, -43.9, -41.0, f0, f0 + 2.1, 'tile')
    for y in (-30.4, -28.6, -24.6, -22.8): cabinet(b, -31.3, -30.7, y, y + 1.6, f0, 2.0, 'steel_rust')       # not behind the door from the nave
    for i in range(3): cabinet(b, -27.6, -27.0, -29.8 + i * 3.0, -27.4 + i * 3.0, f0, 2.0, 'steel_rust'); crate(b, -24.6 + i * .2, -23.6 + i * .2, -22.0 - i * 1.4, -21.0 - i * 1.4, f0, .5)
    for i in range(3): table(b, -21.2 + i * 2.1, -19.9 + i * 2.1, -27.0, -26.2, f0); chair(b, -20.55 + i * 2.1, -25.7, f0, 1); chair(b, -20.55 + i * 2.1, -27.5, f0, -1)
    K.stove(b, -15.6, -21.0, f0); K.basin(b, -17.4, -16.6, -21.1, -20.6, f0)
    for i in range(4): crate(b, -14.6 + (i % 2) * 1.4, -13.6 + (i % 2) * 1.4, -27.4 + (i // 2) * 1.5, -26.4 + (i // 2) * 1.5, f0, .7 + .2 * (i % 2)); cabinet(b, -10.7, -10.1, -30.2 + i * 2.3, -28.4 + i * 2.3, f0, 2.0, 'steel_rust')
    crate(b, -14.0, -12.6, -23.4, -22.4, f0, .8, 'wood_old')                 # the crate with the part for the tractor
    with b.deco(): b.box(-13.7, -13.0, -22.4, -22.39, f0 + .35, f0 + .62, 'paper'); b.box(-13.6, -13.1, -23.1, -22.7, f0 + .8, f0 + .804, 'machine_red')
    # floor 2: the accounts with a safe, the director, the red corner
    for i in range(3): table(b, -30.6 + i * 1.9, -29.3 + i * 1.9, -41.5, -40.7, f1); chair(b, -29.95 + i * 1.9, -40.2, f1, 1)
    b.box(-31.3, -30.6, -35.0, -34.2, f1, f1 + 1.3, 'metal_dark'); cabinet(b, -26.0, -25.2, -43.9, -43.4, f1, 1.9, 'wood_brown')
    table(b, -23.6, -21.6, -41.4, -40.4, f1); chair(b, -22.6, -42.0, f1, -1); K.sofa(b, -24.8, -24.0, -38.6, -36.0, f1, 'w'); K.carpet(b, -23.6, -20.4, -39.6, -34.6, f1)
    table(b, -18.0, -16.6, -40.6, -39.8, f1); chair(b, -17.3, -41.2, f1, -1); cabinet(b, -15.3, -14.7, -43.8, -41.6, f1, 1.9, 'wood_brown')
    for i in range(4):
        for j in range(2): b.box(-30.6 + i * 2.0, -29.2 + i * 2.0, -28.6 + j * 3.4, -28.2 + j * 3.4, f1, f1 + .45, 'wood_brown')
    table(b, -30.4, -27.0, -22.0, -21.2, f1)
    with b.deco():
        for i, m in enumerate(('goods1', 'goods3', 'goods4', 'goods2', 'goods1')): b.box(-30.6 + i * 1.7, -29.4 + i * 1.7, yi1 - .03, yi1 - .01, f1 + 1.2, f1 + 2.1, m)
        b.box(-22.2, -22.18, -29.0, -26.0, f1 + 1.3, f1 + 2.2, 'goods1')
    table(b, -20.6, -19.0, -26.0, -25.2, f1); chair(b, -19.8, -24.7, f1, 1); cabinet(b, -15.8, -15.2, -30.0, -26.0, f1, 1.9, 'metal_grey')
    for i in range(5): cabinet(b, -14.6 + i * .9, -13.8 + i * .9, -21.2, -20.6, f1, 1.9, 'metal_grey')
    # floor 3: the drawing office, the hall with rows of seats
    for i in range(2): table(b, -30.4 + i * 2.6, -28.6 + i * 2.6, -41.8, -40.6, f2, .95, 'wood_pale'); cabinet(b, -31.3, -30.7, -38.0 + i * 1.4, -36.8 + i * 1.4, f2, 1.2, 'wood_brown')
    table(b, -23.4, -21.8, -42.6, -41.8, f2); b.box(-23.0, -22.3, -42.5, -42.0, f2 + .75, f2 + 1.05, 'metal_dark'); chair(b, -22.6, -41.3, f2, 1)
    for i in range(5):
        for j in range(3): b.box(-30.4 + j * 2.6, -28.4 + j * 2.6, -29.4 + i * 1.5, -29.0 + i * 1.5, f2, f2 + .45, 'wood_brown')
    b.box(-31.3, -22.4, -21.6, -20.7, f2, f2 + .3, 'wood_brown'); table(b, -28.6, -25.6, -21.4, -20.8, f2 + .3)
    with b.deco(): b.box(-29.4, -24.6, yi1 - .03, yi1 - .01, f2 + 1.5, f2 + 2.5, 'goods1')
    table(b, -20.4, -18.4, -26.4, -25.4, f2); [chair(b, -19.4 + s * .8, -25.9 + q * 1.1, f2, q) for s in (-1, 1) for q in (-1, 1)]
    K.sofa(b, -14.6, -13.8, -29.6, -27.2, f2, 'w'); K.sofa(b, -13.0, -10.6, -21.4, -20.6, f2, 'n'); table(b, -12.6, -11.4, -25.6, -24.6, f2, .5)
    # ---- the engine shop and the battery room under one flat roof
    wall(b, 'y', XM2 - T / 2, T, YA, YM2, MIDH + .6, i_, Side(OUT, (-999, 999, -9, LOWH, INN)), [('d', -17.0, -15.9, 2.1, 'lo', 'shed', 'door_rust', 1)], F, 0, ends=False, edge=OUT)
    wall(b, 'x', YM2 - T / 2, T, XM, XM2, MIDH + .6, i_, o_, [('w', -23.6, -20.6, 1.2, 3.0)], F, 1)
    wall(b, 'y', XM - T / 2, T, YM2, YL, MIDH + .6, i_, o_, [('g', -9.2, -5.2, 4.0)], F, 1, ends=False)
    ramp(b, 'y', -9.2, -5.2, XM, 1, F)
    wall(b, 'x', YL - T / 2, T, XA, XM, MIDH + .6, i_, Side(OUT, (-999, 999, -9, LOWH, INN)), [('d', -30.2, -29.1, 2.1, 'lo', 'shed', 'door_rust', 1)], F, 0, edge=OUT)
    wall(b, 'y', XM, .38, YA, YM2 - T, MIDH, i_, 'tile', [('d', -17.4, -16.2, 2.2, 'lo', 'shed', 'door_rust', 1)], F, 0, z0=F, ends=False, edge='plaster')
    slab(b, XN, XM2, YA, YM2, MIDH, par='e'); slab(b, XN, XM, YM2, YL, MIDH, par='e')
    floor(b, XN, YA + .38, XM - .19, YL - T, F, 'Моторный участок', MIDH); floor(b, XM + .19, YA, XM2 - T, YM2 - T, F, 'Аккумуляторная', MIDH, 'tile_floor')
    lamps(b, 'Моторный участок', grid(XN + 1, XM - 1, 2, YA + 1, YL - 1, 3), MIDH, 'bell', 200, (XN, -9.0, 1, 0, F))
    lamps(b, 'Аккумуляторная', [(-22.0, -16.0)], MIDH, 'bell', 150, (XM + .19, -15.6, 1, 0, F))
    for i in range(4): engine(b, -33.6 + (i % 2) * 3.2, -17.0 + (i // 2) * 4.0, F)
    bench(b, -34.9, -34.1, -8.6, -4.6, F); bench(b, -28.6, -25.9, -19.2, -18.4, F); cabinet(b, -26.2, -25.5, -11.0, -9.6, F); drum(b, -34.6, -3.2, F, 'steel_rust'); drum(b, -33.9, -3.0, F)
    b.box(-32.2, -31.2, -11.6, -9.6, F, F + 2.3, 'machine_green'); b.box(-32.0, -31.4, -11.0, -10.2, F + 2.3, F + 2.9, 'metal_dark')      # a press
    for y in (-19.6, -15.4, -14.2): b.box(-24.4, -23.6, y, y + 1.0, F, F + .9, 'wood_old'); [b.box(-24.3 + q * .36, -24.0 + q * .36, y + .1, y + .9, F + .9, F + 1.15, 'black') for q in range(2)]
    b.box(-20.4, -19.6, -19.4, -17.0, F, F + 1.2, 'machine_blue'); drum(b, -20.0, -13.4, F, 'tyre_white', .7, .25)
    # the compressor house: a low annex in the corner
    wall(b, 'y', XL - T / 2, T, YA, YM2, LOWH + .55, i_, o_, [('w', -17.4, -15.4, 1.3, 2.5)], F, 1, ends=False)
    wall(b, 'x', YM2 - T / 2, T, XM2, XL, LOWH + .55, i_, o_, [('d', -15.6, -14.4, 2.2, 'lo', 'shed', 'door_rust', 1)], F, 1)
    ramp(b, 'x', -15.6, -14.4, YM2, 1, F, 3.0)
    slab(b, XM2, XL, YA, YM2, LOWH, par='es')
    floor(b, XM2, YA, XL - T, YM2 - T, F, 'Компрессорная', LOWH); lamps(b, 'Компрессорная', [(-15.0, -16.0)], LOWH, 'tube', 60, (-14.1, YM2 - T, 0, -1, F))
    b.rod((-17.8, -18.4, F + .55), (-15.2, -18.4, F + .55), .5, 'machine_blue', 14); b.box(-17.4, -15.6, -18.7, -18.1, F, F + .1, 'metal_dark'); b.box(-13.9, -12.6, -18.9, -17.9, F, F + 1.1, 'machine_green')
    with b.deco(): b.rod((-16.5, -18.4, F + 1.05), (-16.5, -18.4, LOWH), .04, 'steel_rust', 6); b.rod((-16.5, -19.4, F + 2.6), (-12.0, -19.4, F + 2.6), .04, 'steel_rust', 6)
    # ---- the passage, the oil store, the smithy, the tool room
    pe = Side(INN, (-999, 999, -9, F + 1.7, 'paint_green'), (YL, Y4, LOWH + .25, 99, OUT), (Y4, Y18, WZE, 99, OUT), (Y18, Y23, LT2H + .25, 99, OUT))
    wall(b, 'y', XA + .19, .38, YL, Y23, PASSH + .6, i_, pe, [('d', .4, 1.6, 2.2, 'lo', 'shed', 'door_rust', 1), ('o', 8.6, 13.0, 0, 4.0), ('d', 20.0, 21.2, 2.2, 'lo', 'shed', 'door_rust', 1)], F, 0, ends=False, edge=OUT)
    slab(b, XN, XA + .38, YL, Y23, PASSH)
    floor(b, XN, YL - T, XA, Y23, F, 'Проезд', PASSH); lamps(b, 'Проезд', [(-33.8, 3.0), (-33.8, 12.0), (-33.8, 20.0)], PASSH, 'bell', 150, (XN, 6.6, 1, 0, F))
    # the oil store: a lean-to at the inner yard
    wall(b, 'x', YL + T / 2, T, XM, XE, LOWH + .55, o_, i_, [('g', -17.6, -14.0, 3.2), ('w', -23.0, -20.6, 1.3, 2.5), ('w', -11.6, -9.2, 1.3, 2.5)], F, -1)
    ramp(b, 'x', -17.6, -14.0, YL, -1, F)
    wall(b, 'y', XE - T / 2, T, YL + T, Y4, LOWH + .55, i_, o_, (), F, 1, ends=False)
    wn = Side(INN, (-999, 999, -9, F + 1.7, 'paint_green'), (-999, 999, LOWH + .25, 99, OUT))
    wall(b, 'x', Y4, .38, XA + .38, XE - T, WZE, wn, i_, [('d', -20.6, -19.4, 2.2, 'lo', 'shed', 'door_rust', 1)], F, 0, ends=False, edge=OUT)
    slab(b, XA + .38, XE, YL, Y4 - .19, LOWH, par='ne')
    floor(b, XA + .38, YL, XE - T, Y4 - .19, F, 'Склад масел', LOWH); lamps(b, 'Склад масел', [(-25.0, 1.0), (-13.0, 1.0)], LOWH, 'tube', 60, (-16.0 + 2.4, YL + T, 0, 1, F))
    for i in range(9): drum(b, -30.4 + (i % 5) * .7, 2.6 + (i // 5) * .7, F, ('machine_blue', 'steel_rust', 'machine_green')[i % 3])
    b.rod((-9.0, 2.2, F + .9), (-12.4, 2.2, F + .9), .75, 'tank_green', 14); [b.box(x - .1, x + .1, 1.5, 2.9, F, F + .5, 'slab') for x in (-9.6, -11.8)]
    b.poly([(-26.0, -.6, F + .011), (-22.4, -.6, F + .011), (-22.0, 2.4, F + .011), (-26.4, 2.0, F + .011)], 'oil', (0, 0, 1))
    # the smithy and the welding place
    wall(b, 'y', XE - T / 2, T, Y4, Y18, WZE, i_, 'brick_shell', (), F, 0, ends=False, edge='brick_shell')
    pediment(b, 'y', XE - T / 2, T, Y4 - .19, Y18 + .19, WYR, WZE, WZR, 'brick_shell', INN, 1)
    pediment(b, 'y', XA + .19, .38, Y4 - .19, Y18 + .19, WYR, WZE, WZR, INN, OUT, 1)
    ws = Side(INN, (-999, 999, -9, F + 1.7, 'paint_green'), (-999, 999, LT2H + .25, 99, OUT))
    wall(b, 'x', Y18, .38, XA + .38, XE - T, WZE, i_, ws, [('d', -27.0, -25.8, 2.2, 'lo', 'shed', 'door_rust', 1)], F, 0, ends=False, edge=OUT)
    gable(b, 'x', XA + .38, XE, Y4 - .19, Y18 + .19, WYR, WZE, WZR, over=.0)
    floor(b, XA + .38, Y4 + .19, XE - T, Y18 - .19, F, 'Кузница', WZE)
    lamps(b, 'Кузница', grid(XA + 2, XE - 2, 3, Y4 + 1, Y18 - 1, 2), WZE - .5, 'bell', 200, (XA + .38, 7.6, 1, 0, F))
    b.box(-10.6, -8.4, 5.2, 7.2, F, F + .9, 'brick_old'); b.box(-10.2, -8.8, 5.6, 6.8, F + .9, F + .95, 'coal'); b.box(-10.4, -8.6, 5.4, 7.0, F + 2.0, F + 2.9, 'steel_rust')
    b.rod((-9.5, 6.2, F + 2.9), (-9.5, 6.2, WZR + 1.4), .22, 'steel_rust', 10)
    b.rod((-12.6, 8.6, F), (-12.6, 8.6, F + .55), .28, 'wood_old', 10); b.box(-12.95, -12.25, 8.45, 8.75, F + .55, F + .8, 'metal_dark')      # the anvil on its block
    bench(b, -24.0, -21.0, 16.6, 17.4, F); bench(b, -17.0, -14.0, 16.6, 17.4, F, False)
    for x, m in ((-29.6, 'machine_blue'), (-29.1, 'bin_yellow')): b.rod((x, 16.8, F), (x, 16.8, F + 1.4), .12, m, 8)
    b.box(-28.4, -27.4, 5.0, 5.8, F, F + .9, 'machine_green'); b.box(-19.6, -18.0, 9.6, 12.4, F + .75, F + .8, 'steel_rust'); [b.box(-19.5 + q * 1.3, -19.4 + q * 1.3, 9.7 + r * 2.5, 9.8 + r * 2.5, F, F + .75, 'steel_rust') for q in range(2) for r in range(2)]
    plough(b, -24.5, 10.5, F, math.radians(20))
    # the tool room at the street side of the smithy
    wall(b, 'y', XE - T / 2, T, Y18, Y23, LT2H + .55, i_, o_, [('d', 20.2, 21.3, 2.1)], F, 1, ends=False)
    ramp(b, 'y', 20.2, 21.3, XE, 1, F, 3.0)
    slab(b, XA + .38, XE, Y18 + .19, Y23, LT2H, par='e')
    floor(b, XA + .38, Y18 + .19, XE - T, Y23, F, 'Слесарная', LT2H); lamps(b, 'Слесарная', [(-26.0, 20.8), (-13.0, 20.8)], LT2H, 'tube', 60, (XA + .38, 21.8, 1, 0, F))
    for i in range(6): cabinet(b, -30.6 + i * 3.6, -28.0 + i * 3.6, 22.7, 23.3, F, 2.0, 'steel_rust' if i % 2 else 'metal_grey')
    bench(b, -22.0, -18.6, 18.5, 19.3, F); lathe(b, -11.5, 19.6, F, 'x', 2.0)
    # ---- the machine shop: lathes in 2 rows, windows to the street
    sn = Side(INN, (-999, 999, -9, F + 1.7, 'paint_green'), (XN, XA, PASSH + .25, 99, OUT), (XA, XE, LT2H + .25, 99, OUT))
    wall(b, 'x', Y23 + T / 2, T, XN, XE, SZE, sn, i_, [('o', -35.2, -32.6, 0, 3.6)], F, 0, edge=OUT)
    wall(b, 'x', YS - T / 2, T, XN, XE, SZE, i_, o_, [q for x in (-31.5, -25.5, -19.5, -13.5) for q in (('w', x - 2.2, x + 2.2, 1.2, 3.6), ('w', x - 2.2, x + 2.2, 5.0, 6.4))], F, 1)
    wall(b, 'y', XE - T / 2, T, Y23 + T, YS - T, SZE, i_, o_, [('g', 30.5, 34.5, 4.2), ('w', 36.2, 39.6, 1.2, 3.6), ('w', 25.4, 28.8, 1.2, 3.6)], F, 1, ends=False)
    ramp(b, 'y', 30.5, 34.5, XE, 1, F)
    pediment(b, 'y', XE - T / 2, T, Y23, YS, SYR, SZE, SZR, OUT, INN, 1)
    gable(b, 'x', XN, XE, Y23, YS, SYR, SZE, SZR)
    floor(b, XN, Y23 + T, XE - T, YS - T, F, 'Механический цех', SZE)
    lamps(b, 'Механический цех', grid(XN + 2, XE - 2, 3, Y23 + 2, YS - 2, 2), SZE - .5, 'bell', 200, (XN, 28.0, 1, 0, F))
    for i in range(4): lathe(b, -31.0 + i * 5.6, 37.2, F, 'x', 2.6); lathe(b, -30.0 + i * 5.6, 27.0, F, 'x', 2.2) if i < 3 else None
    b.box(-9.4, -7.6, 36.6, 38.4, F, F + 1.7, 'machine_green'); b.box(-9.0, -8.0, 37.0, 38.0, F + 1.7, F + 2.6, 'metal_dark')      # a drill press
    for i in range(3): crate(b, -34.6, -33.4, 36.0 + i * 1.5, 37.2 + i * 1.5, F, .5 + .2 * (i % 2))
    pallet_stack(b, -9.0, 25.4, F, 4); bench(b, -20.0, -16.0, 31.6, 32.5, F)
    # the rain: a rectangle has the height of its highest roof (the game has a limit for their number)
    b.rects = [(XW, YN, XN, YS, NZE - .1), (XN, YN, XAE, YA, ATOP - .3), (XN, YA, XL, YM2, MIDH - .1), (XN, YM2, XM, YL, MIDH - .1), (XN, YL, XE, Y23, PASSH - .1), (XN, Y23, XE, YS, SZE - .1)]
    b.zones = [(XA, YN, XAE, YA, [AC[0] + .12, AC[1] + .12], .2), (XW, YN, XN - T, YS, [], .5), (XN - T, YN, XA, YA, [], .4), (XN, YA, XL, YL, [], .4), (XN, YL, XE, Y23, [], .4), (XN, Y23, XE, YS, [], .4)]
    b.floors = AF
    b.keep = [(SX + TI / 2, YN + T, XAE - T, CY0 - TI / 2)]

    # ================================================================ the brick shell of 2 storeys that nobody finished: no windows, no doors, the middle without a roof
    b = part('SH_WING', 257, -34, 48.75, -.3, 'Сельхозтехника — недостроенный корпус', .51)
    F, C, F2, ZE, ZR = .5, 4.0, 4.25, 7.4, 8.2
    X0, X1, X2, X3, Y0, Y1, YD = -6.5, 18.0, 36.0, 54.5, 4.0, 18.0, -2.0
    BR = 'brick_shell'
    band = lambda: Side(BR, (-999, 999, 3.75, 4.3, 'brick_sil_old'), (-999, 999, ZE - .3, 99, 'brick_sil_old'))
    up = lambda xs, w=1.0: [('o', x - w, x + w, F2 - F + .9, F2 - F + 2.5) for x in xs]
    WX = [-4.5 + 3.0 * i for i in range(8)]                                 # the windows to the street: every 3 m
    # the west part with a roof: 4 boxes for lorries below, a hall above
    GX = (-3.5, 2.5, 8.5, 14.5)
    wall(b, 'x', Y0 + T / 2, T, X0, X1, ZE, band(), BR, [('o', x - 1.7, x + 1.7, 0, 3.2) for x in GX] + up(GX), F, 0, edge=BR)
    wall(b, 'x', Y1 - T / 2, T, X0, X1, ZE, BR, band(), [('o', x - .9, x + .9, 1.1, 2.9) for x in WX] + up(WX, .9), F, 0, edge=BR)
    wall(b, 'y', X1 - T / 2, T, Y0 + T, Y1 - T, ZE, BR, band(), [('o', 9.6, 11.0, 0, 2.3), ('o', 9.6, 11.0, F2 - F, F2 - F + 2.3)], F, 0, ends=False, edge=BR)
    pediment(b, 'y', X1 - T / 2, T, Y0, Y1, 11.0, ZE, ZR, 'brick_sil_old', BR, 1)
    for x in (-.5, 5.5, 11.5): wall(b, 'y', x, .38, Y0 + T, Y1 - T, C, BR, BR, [('o', 14.6, 16.0, 0, 2.2)], F, 0, z0=F, ends=False, edge=BR)
    for i, (xa, xb) in enumerate(((X0, -.69), (-.31, 5.31), (5.69, 11.31), (11.69, X1 - T))):
        floor(b, xa, Y0 + T, xb, Y1 - T, F, f'Гараж {i + 1}', C); b.lamp((xa + xb) / 2, 11.0, C, f'Гараж {i + 1}', 'bulb', 40)
    hx, hy0, hy1 = -5.1, 8.7, 15.2                                       # the opening of the stair in the slab
    K.flight(b, X0, hx, 15.0, F, 8.7, F2, 22, 'slab'); b.rail([(hx, hy1, F2), (hx, hy0, F2)], .95, 'steel_rust'); b.rail([(X0, hy1, F2), (hx, hy1, F2)], .95, 'steel_rust')
    for r in ((X0, X1 - T, Y0 + T, hy0), (X0, X1 - T, hy1, Y1 - T), (hx, X1 - T, hy0, hy1)): b.box(*r, C, F2, 'concrete'); b.slabs.append((r[0], r[2], r[1], r[3], C, F2))
    wall(b, 'y', 5.5, .38, Y0 + T, Y1 - T, ZE, BR, BR, [('o', 9.0, 12.5, 0, 2.6)], F2, 0, z0=F2, ends=False, edge=BR)
    b.rooms.append(dict(name='Помещение 1', flat='', rect=[X0, Y0 + T, 5.31, Y1 - T], z=[F2, ZE], area=150.0)); b.rooms.append(dict(name='Помещение 2', flat='', rect=[5.69, Y0 + T, X1 - T, Y1 - T], z=[F2, ZE], area=150.0))
    b.lamp(0, 11.0, ZE, 'Помещение 1', 'bulb', 40); b.lamp(12, 11.0, ZE, 'Помещение 2', 'bulb', 40)
    gable(b, 'x', X0, X1, Y0, Y1, 11.0, ZE, ZR, top='slab', over=.25)
    # the middle: walls of one storey, their tops broken, weeds inside
    rnd = random.Random(19)
    for i in range(3):
        xa, xb = X1 + i * 6, X1 + (i + 1) * 6
        wall(b, 'x', Y0 + T / 2, T, xa, xb, 3.9 + rnd.uniform(0, .9), BR, BR, [('o', xa + 1.3, xa + 4.7, 0, 3.2)], F, 0, edge=BR)
        wall(b, 'x', Y1 - T / 2, T, xa, xb, 3.6 + rnd.uniform(0, 1.1), BR, BR, [('o', xa + .6, xa + 2.4, 1.1, 2.9), ('o', xa + 3.6, xa + 5.4, 1.1, 2.9)], F, 0, edge=BR)
    for x in (24.0, 30.0): wall(b, 'y', x, .38, Y0 + T, Y1 - T, 2.2 + rnd.uniform(0, 1.2), BR, BR, [('o', 9.5, 12.5, 0, 9)], F, 0, edge=BR)
    for i in range(46):
        x, y, s = rnd.uniform(X1 + .5, X2 - .5), rnd.uniform(Y0 + .8, Y1 - .8), rnd.uniform(.12, .4); g = b.gz(x, y)
        b.box(x - s, x + s, y - s * .7, y + s * .7, g - .1, g + rnd.uniform(.08, .45), rnd.choice((BR, BR, 'concrete', 'brick_sil_old')))
    for i in range(30):                                                   # the heap of broken bricks at the yard side (the scan has it)
        x, y, s = rnd.gauss(9.0, 1.6), rnd.gauss(4.6, .9), rnd.uniform(.15, .45); g = b.gz(x, y)
        b.box(x - s, x + s, y - s * .7, y + s * .7, g - .1, g + rnd.uniform(.1, .4), rnd.choice((BR, 'concrete')))
    # the east part: 3 boxes with their gates to the side road, rooms above
    GY = (.5, 5.5, 10.5, 15.5)
    wall(b, 'y', X2 + T / 2, T, YD, Y1, ZE, band(), BR, [('o', 9.6, 11.0, 0, 2.3), ('o', 9.6, 11.0, F2 - F, F2 - F + 2.3)] + up((1.0,)), F, 0, edge=BR)
    wall(b, 'x', YD + T / 2, T, X2 + T, X3, ZE, band(), BR, [('o', x - .9, x + .9, 1.1, 2.9) for x in (39.5, 42.5, 45.5, 48.5, 51.5)] + up((39.5, 42.5, 45.5, 48.5, 51.5), .9), F, 0, ends=False, edge=BR)
    wall(b, 'x', Y1 - T / 2, T, X2 + T, X3, ZE, BR, band(), [('o', x - .9, x + .9, 1.1, 2.9) for x in (39.5, 42.5, 45.5, 48.5, 51.5)] + up((39.5, 42.5, 45.5, 48.5, 51.5), .9), F, 0, ends=False, edge=BR)
    wall(b, 'y', X3 - T / 2, T, YD + T, Y1 - T, ZE, BR, band(), [('g', GY[0] - 1.7, GY[0] + 1.7, 3.3, 'door_rust')] + [('o', y - 1.7, y + 1.7, 0, 3.3) for y in GY[1:]] + up(GY), F, 0, ends=False, edge=BR)
    for y in GY: ramp(b, 'y', y - 1.7, y + 1.7, X3, 1, F, 4.0)
    for x, s in ((X2 + T / 2, -1), (X3 - T / 2, 1)): pediment(b, 'y', x, T, YD, Y1, 9.0, ZE, ZR, 'brick_sil_old', BR, s)
    for y in (3.0, 8.0): wall(b, 'x', y, .38, X2 + T, X3 - T, C, BR, BR, [('o', 37.6, 39.0, 0, 2.2)], F, 0, z0=F, ends=False, edge=BR)
    for i, (ya, yb) in enumerate(((YD + T, 2.81), (3.19, 7.81), (8.19, Y1 - T))):
        n = ('Гараж 5', 'Гараж 6', 'Мастерская')[i]
        floor(b, X2 + T, ya, X3 - T, yb, F, n, C); b.lamp(45.0, (ya + yb) / 2, C, n, 'bulb', 40)
    sx0, sx1, sy0, sy1 = X2 + T, X2 + T + 1.4, 10.5, 17.0
    K.flight(b, sx0, sx1, 16.8, F, 10.5, F2, 22, 'slab'); b.rail([(sx1, sy1, F2), (sx1, sy0, F2)], .95, 'steel_rust'); b.rail([(sx0, sy1, F2), (sx1, sy1, F2)], .95, 'steel_rust')
    for r in ((X2 + T, X3 - T, YD + T, sy0), (X2 + T, X3 - T, sy1, Y1 - T), (sx1, X3 - T, sy0, sy1)): b.box(*r, C, F2, 'concrete'); b.slabs.append((r[0], r[2], r[1], r[3], C, F2))
    wall(b, 'x', 8.0, .38, X2 + T, X3 - T, ZE, BR, BR, [('o', 44.0, 47.0, 0, 2.6)], F2, 0, z0=F2, ends=False, edge=BR)
    b.rooms.append(dict(name='Помещение 3', flat='', rect=[X2 + T, YD + T, X3 - T, 7.81], z=[F2, ZE], area=170.0)); b.rooms.append(dict(name='Помещение 4', flat='', rect=[X2 + T, 8.19, X3 - T, Y1 - T], z=[F2, ZE], area=170.0))
    b.lamp(45, 3.0, ZE, 'Помещение 3', 'bulb', 40); b.lamp(45, 13.0, ZE, 'Помещение 4', 'bulb', 40)
    gable(b, 'x', X2, X3, YD, Y1, 9.0, ZE, ZR, top='slab', over=.25)
    # what the builders left: a mixer, boards, pallets of bricks, a lorry without wheels in the workshop
    b.rod((1.6, 9.0, F + .9), (2.6, 9.6, F + 1.5), .55, 'machine_yellow', 10); b.box(1.2, 2.8, 8.6, 9.9, F, F + .5, 'steel_rust')
    for i in range(3): pallet_stack(b, 7.4 + i * 1.6, 15.8, F, 1); b.box(6.85 + i * 1.6, 7.95 + i * 1.6, 15.45, 16.15, F + .15, F + .15 + .3 * (3 - i), BR)
    for i in range(6): b.box(12.2, 16.8, 6.0 + i * .22, 6.18 + i * .22, F, F + .05, 'wood_pale')
    truck(b, 46.0, 13.0, F - .3, math.radians(0), 'machine_green'); tyres(b, 39.6, 9.4, F, 3); drum(b, 53.0, 9.2, F, 'steel_rust'); bench(b, 40.0, 43.0, 16.6, 17.4, F)
    crate(b, 38.0, 39.2, 4.2, 5.4, F, .8); crate(b, 50.8, 52.2, -1.2, .2, F, .6); pallet_stack(b, 1.0, 12.0, F2, 3); crate(b, 13.0, 14.4, 15.6, 16.8, F2, .7)
    b.rects = [(X0, Y0, X1, Y1, ZE - .1), (X2, YD, X3, Y1, ZE - .1)]
    b.zones = [(X0, Y0, X1, Y1, [C + .12], .3), (X2, YD, X3, Y1, [C + .12], .3)]
    b.floors = [F, F2]

    # ================================================================ the north side of the yard: a store with a slate roof, a hall for combines, a row of garages
    b = part('SH_NORTH', 195.6, -146.5, 136.75, -1.95, 'Сельхозтехника — гаражи и склады', .16)
    F = .15
    YF, YB = -10.0, 9.5                                                    # the yard side, the back
    red, redi = out('brick_old', F), inn(F, 1.6, 'whitewash', 'brick_old')
    # the garages: 5 boxes of white brick with red piers, a long store behind them
    GH, GC = 4.6, 4.35
    XS = [-1.0 + 7.2 * i for i in range(6)]
    piers = Side(OUT, *[(x - .45, x + .45, -9, 99, 'brick_old') for x in XS], (-999, 999, -9, F, 'plinth'), (-999, 999, GH - .1, 99, 'brick_old'))
    wall(b, 'x', YF + T / 2, T, XS[0], XS[-1], GH + .5, piers, i_, [('g', (XS[i] + XS[i + 1]) / 2 - 1.8, (XS[i] + XS[i + 1]) / 2 + 1.8, 3.7, 'gate_brown' if i % 2 else 'door_rust') for i in range(5)], F, -1)
    for i in range(5): ramp(b, 'x', (XS[i] + XS[i + 1]) / 2 - 1.8, (XS[i] + XS[i + 1]) / 2 + 1.8, YF, -1, F, 4.0)
    wall(b, 'x', YB - T / 2, T, XS[0], XS[-1], GH + .5, i_, o_, [('w', x - 1.0, x + 1.0, 2.2, 3.2) for x in (4.0, 14.0, 24.0, 31.0)] + [('d', 17.4, 18.5, 2.1)], F, 1)
    ramp(b, 'x', 17.4, 18.5, YB, 1, F, 3.0)
    for x, s in ((XS[0] + T / 2, -1), (XS[-1] - T / 2, 1)): wall(b, 'y', x, T, YF + T, YB - T, GH + .5, *((o_, i_) if s < 0 else (i_, o_)), (), F, s, ends=False)
    for x in XS[1:-1]: wall(b, 'y', x, .38, YF + T, 2.0, GC, i_, i_, (), F, 0, z0=F, ends=False, edge='plaster')
    wall(b, 'x', 2.19, .38, XS[0] + T, XS[-1] - T, GC, i_, i_, [('d', 1.6, 2.7, 2.1, 'lo', 'shed', 'door_rust', 1), ('d', 30.6, 31.7, 2.1, 'lo', 'shed', 'door_rust', 1)], F, 0, z0=F, ends=False, edge='plaster')
    slab(b, XS[0], XS[-1], YF, YB, GC, par='')
    for i in range(5):
        xa, xb = XS[i] + (T if i == 0 else .19), XS[i + 1] - (T if i == 4 else .19); n = f'Гараж {i + 1}'
        floor(b, xa, YF + T, xb, 2.0, F, n, GC); lamps(b, n, [((xa + xb) / 2, -6.5), ((xa + xb) / 2, -1.5)], GC, 'tube', 60, (xa + .9, YF + T, 0, 1, F))
    floor(b, XS[0] + T, 2.38, XS[-1] - T, YB - T, F, 'Склад', GC); lamps(b, 'Склад', [(4.0, 5.6), (13.0, 5.6), (22.0, 5.6), (31.0, 5.6)], GC, 'tube', 60, (3.0, 2.38, 0, 1, F))
    truck(b, 2.6, -4.2, F, math.radians(-90), 'machine_green'); truck(b, 17.0, -4.4, F, math.radians(-90), 'machine_blue', L=6.8); tractor(b, 24.2, -4.6, F, math.radians(-90), 'machine_blue')
    b.poly([(8.2, -8.2, F + .012), (10.4, -8.2, F + .012), (10.4, -1.0, F + .012), (8.2, -1.0, F + .012)], 'pit', (0, 0, 1)); [b.box(8.15, 10.45, -8.2 + i * 1.03, -7.3 + i * 1.03, F + .012, F + .06, 'wood_old') for i in range(7)]
    bench(b, 28.4, 29.2, -8.6, -5.6, F); drum(b, 33.6, -8.8, F); drum(b, 33.5, -8.0, F, 'steel_rust'); tyres(b, 33.4, 1.0, F, 4); tyres(b, 11.6, 1.2, F, 2); cabinet(b, 12.8, 13.4, -2.4, -.6, F)
    for i in (0, 1, 2, 4, 5): cabinet(b, .2 + i * 5.6, 3.6 + i * 5.6, 8.3, 8.9, F, 2.1, 'steel_rust'); crate(b, 4.0 + i * 5.2, 5.2 + i * 5.2, 3.0, 4.0, F, .5 + .15 * (i % 3))
    # the hall for combines (red brick), a boiler and a store at its back
    BX0, BX1, BH, BL = -25.0, -1.0, 5.9, 4.4
    wall(b, 'x', YF + T / 2, T, BX0, BX1, BH + .6, red, redi, [('g', -20.5, -16.5, 4.3), ('g', -9.5, -5.5, 4.3), ('w', -14.5, -11.5, 1.4, 3.4)], F, -1)
    for x in (-18.5, -7.5): ramp(b, 'x', x - 2.0, x + 2.0, YF, -1, F)
    bn = Side(INN, (-999, 999, -9, F + 1.6, 'brick_old'), (-999, 999, BL + .25, 99, 'brick_old'))
    wall(b, 'x', 3.0, T, BX0 + T, BX1, BH + .6, redi, bn, [('d', -21.0, -19.9, 2.1, 'lo', 'shed', 'door_rust', 1), ('d', -8.0, -6.9, 2.1, 'lo', 'shed', 'door_rust', 1)], F, 0, ends=False, edge='brick_old')
    wall(b, 'y', BX0 + T / 2, T, YF + T, YB, BH + .6, red, redi, [('w', -5.0, -2.0, 1.4, 3.4)], F, -1, ends=True)
    wall(b, 'x', YB - T / 2, T, BX0 + T, BX1, BL + .5, redi, red, [('w', -19.0, -17.4, 1.4, 2.6), ('w', -7.0, -5.4, 1.4, 2.6), ('d', -13.6, -12.5, 2.1)], F, 1, ends=False)
    ramp(b, 'x', -13.6, -12.5, YB, 1, F, 3.0)
    wall(b, 'y', -12.0, .38, 3.25, YB - T, BL, redi, redi, (), F, 0, z0=F, ends=False, edge='plaster')
    slab(b, BX0, BX1 - T, YF, 3.25, BH, par='ns'); slab(b, BX0, BX1 - T, 3.25, YB, BL, par='n')
    floor(b, BX0 + T, YF + T, BX1 - T, 2.75, F, 'Цех ремонта комбайнов', BH); lamps(b, 'Цех ремонта комбайнов', grid(BX0 + 2, BX1 - 2, 3, YF + 2, 2.5, 2), BH, 'bell', 200, (-15.4, YF + T, 0, 1, F))
    floor(b, BX0 + T, 3.25, -12.19, YB - T, F, 'Котельная', BL); floor(b, -11.81, 3.25, BX1 - T, YB - T, F, 'Кладовая', BL)
    lamps(b, 'Котельная', [(-18.5, 6.2)], BL, 'tube', 60, (-19.4, 3.25, 0, 1, F)); lamps(b, 'Кладовая', [(-6.5, 6.2)], BL, 'tube', 60, (-6.4, 3.25, 0, 1, F))
    combine(b, -18.4, -3.6, F, math.radians(-90))
    b.box(-23.8, -21.4, 4.2, 6.2, F, F + 2.2, 'boiler'); b.rod((-22.6, 5.2, F + 2.2), (-22.6, 5.2, BL + 3.2), .2, 'steel_rust', 10); heapc = [(-16.0, 7.4), (-15.2, 6.6), (-14.6, 7.8)]
    for x, y in heapc: b.rod((x, y, F), (x, y, F + .5), .7, 'coal', 9, r1=.1)
    for i in range(4): cabinet(b, -11.2 + i * 2.5, -9.2 + i * 2.5, 8.3, 8.9, F, 2.0, 'steel_rust'); crate(b, -6.2 + i * 1.3, -5.1 + i * 1.3, 4.0 + .9 * (i % 2), 5.0 + .9 * (i % 2), F, .6)
    bench(b, -3.2, -2.4, -8.6, -4.6, F); tyres(b, -23.4, -8.6, F, 3, .7); seeder(b, -6.6, -2.6, F, math.radians(90)); engine(b, -12.8, -1.0, F)
    # the store with a slate roof at the east end: its gable to the yard
    AX0, AX1, AR, AZE, AZR = -42.0, -30.0, -36.0, 4.9, 6.6
    wall(b, 'x', YF + T / 2, T, AX0, AX1, AZE, red, redi, [('g', AR - 1.8, AR + 1.8, 3.6, 'door_rust')], F, -1)
    ramp(b, 'x', AR - 1.8, AR + 1.8, YF, -1, F, 4.0)
    wall(b, 'x', YB - T / 2, T, AX0, AX1, AZE, redi, red, [('w', AR - 1.0, AR + 1.0, 1.6, 2.8)], F, 1)
    for s, y in ((-1, YF + T / 2), (1, YB - T / 2)): pediment(b, 'x', y, T, AX0, AX1, AR, AZE, AZR, 'brick_old', INN, s)
    for x, s in ((AX0 + T / 2, -1), (AX1 - T / 2, 1)): wall(b, 'y', x, T, YF + T, YB - T, AZE, *((red, redi) if s < 0 else (redi, red)), [('w', -4.0, -2.4, 1.8, 2.8), ('w', 3.0, 4.6, 1.8, 2.8)], F, s, ends=False)
    gable(b, 'y', YF, YB, AX0, AX1, AR, AZE, AZR, top='slate_old', under='wood_old', beam='wood_old', beams=3.9)
    floor(b, AX0 + T, YF + T, AX1 - T, YB - T, F, 'Материальный склад', AZE); lamps(b, 'Материальный склад', [(AR, -5.0), (AR, 4.5)], AZE, 'bulb', 60, (AR + 2.4, YF + T, 0, 1, F))
    for i in range(5): cabinet(b, AX0 + T + .1, AX0 + T + .8, -8.6 + i * 3.4, -6.0 + i * 3.4, F, 2.2, 'wood_old'); crate(b, -32.2, -31.0, -8.4 + i * 3.2, -7.2 + i * 3.2, F, .5 + .2 * (i % 2))
    pallet_stack(b, -36.0, 6.0, F, 5); drum(b, -33.0, 8.4, F, 'machine_green'); drum(b, -33.8, 8.2, F)
    # an open shed at the west end: posts, a roof of sheet
    for x in (36.0, 41.5):
        for y in (-9.0, -3.0): b.box(x - .1, x + .1, y - .1, y + .1, -.3, 3.0, 'wood_old')
    b.poly([(35.4, -9.6, 3.2), (42.1, -9.6, 3.2), (42.1, -2.4, 2.8), (35.4, -2.4, 2.8)], 'sheet_old', (0, .06, 1)); b.poly([(35.4, -9.6, 3.15), (42.1, -9.6, 3.15), (42.1, -2.4, 2.75), (35.4, -2.4, 2.75)], 'wood_old', (0, -.06, -1))
    trailer(b, 38.8, -6.0, b.gz(38.8, -6.0), math.radians(90), 5.2, 'machine_blue')
    b.rects = [(XS[0], YF, XS[-1], YB, GC - .1), (BX0, YF, BX1, YB, BH - .1), (AX0, YF, AX1, YB, AZE - .1)]
    b.zones = [(XS[0], YF, XS[-1], YB, [], .3), (BX0, YF, XS[0], YB, [], .3), (AX0, YF, AX1, YB, [], .3)]
    b.floors = [F]

    # ================================================================ the store at the east side: white brick, a slate roof, the ridge nearer to the back
    b = part('SH_STORE', 299.8, -101.5, 51.5, -2.0, 'Сельхозтехника — склад', .41)
    F = .4
    X0, X1, Y0, Y1, YR, ZB, ZF, ZR = -22.5, 16.5, -8.0, 5.0, -2.0, 5.1, 4.9, 6.6
    o_, i_ = out(F=F), inn(F)
    wall(b, 'x', Y1 - T / 2, T, X0, X1, ZF, i_, o_, [('g', -15.8, -12.2, 3.6), ('g', 4.2, 7.8, 3.6, 'door_rust'), ('w', -7.0, -4.6, 2.2, 3.4), ('w', -1.4, 1.0, 2.2, 3.4), ('w', 11.4, 13.8, 2.2, 3.4)], F, 1)
    for x in (-14.0, 6.0): ramp(b, 'x', x - 1.8, x + 1.8, Y1, 1, F, 4.0)
    wall(b, 'x', Y0 + T / 2, T, X0, X1, ZB, o_, i_, [('w', x - 1.0, x + 1.0, 2.4, 3.4) for x in (-16.0, -8.0, 0.0, 9.0)], F, -1)
    for x, s in ((X0 + T / 2, -1), (X1 - T / 2, 1)):
        wall(b, 'y', x, T, Y0 + T, Y1 - T, ZF, *((o_, i_) if s < 0 else (i_, o_)), [('d', 1.6, 2.7, 2.1)] if s > 0 else (), F, s, ends=False)
        pediment(b, 'y', x, T, Y0, Y1, YR, ZB, ZR, OUT, INN, s, ZF)
        if ZB > ZF: b.poly([(x + s * T / 2, Y0, ZF), (x + s * T / 2, Y0 + T, ZF), (x + s * T / 2, Y0 + T, ZB), (x + s * T / 2, Y0, ZB)], OUT, (s, 0, 0))
    ramp(b, 'y', 1.6, 2.7, X1, 1, F, 3.0)
    gable(b, 'x', X0, X1, Y0, Y1, YR, ZB, ZR, top='slate_old', under='wood_old', beam='wood_old', beams=3.9, ze1=ZF)
    wall(b, 'y', -3.0, .38, Y0 + T, Y1 - T, ZF, i_, i_, [('d', 1.0, 2.2, 2.2, 'lo', 'shed', 'door_rust', 1)], F, 0, z0=F, ends=False, edge='plaster')
    floor(b, X0 + T, Y0 + T, -3.19, Y1 - T, F, 'Склад запчастей', ZF); floor(b, -2.81, Y0 + T, X1 - T, Y1 - T, F, 'Склад резины', ZF)
    lamps(b, 'Склад запчастей', grid(X0 + 2, -4, 3, Y0 + 1, Y1 - 1, 1), ZF, 'bulb', 60, (-11.4, Y1 - T, 0, -1, F)); lamps(b, 'Склад резины', grid(-2, X1 - 2, 3, Y0 + 1, Y1 - 1, 1), ZF, 'bulb', 60, (8.6, Y1 - T, 0, -1, F))
    for i in range(5): cabinet(b, X0 + 1.0 + i * 3.5, X0 + 3.6 + i * 3.5, Y0 + T + .1, Y0 + T + .8, F, 2.3, 'steel_rust'); cabinet(b, X0 + 1.0 + i * 3.5, X0 + 3.6 + i * 3.5, -2.6, -1.9, F, 2.3, 'wood_old')
    for i in range(4): crate(b, -20.6 + i * 2.6, -19.2 + i * 2.6, 1.2, 2.4, F, .6 + .2 * (i % 2))
    for i in range(7): tyres(b, -1.4 + (i % 4) * 1.5, -6.6 + (i // 4) * 1.4, F, 5 - i % 3, .55)
    for i in range(4): tyres(b, 9.0 + i * 1.6, -6.4, F, 3, .8)
    tyres(b, 11.0, 2.6, F, 4, .62, False); drum(b, 15.2, -6.8, F); pallet_stack(b, 13.0, -1.0, F, 4)
    b.rects = [(X0, Y0, X1, Y1, ZF - .1)]; b.zones = [(X0, Y0, X1, Y1, [], .3)]; b.floors = [F]

    # ================================================================ the hall of 2 heights beside the office block: white brick, stepped gables
    b = part('SH_SE', 309.7, -46.2, 48.75, -.9, 'Сельхозтехника — сборочный цех', .51)
    F = .5
    X0, XM_, X1, Y0, Y1, YR = -24.0, 5.0, 24.5, -6.5, 15.0, 4.25
    ZE, ZR, ZE2, ZR2 = 7.1, 8.6, 5.9, 6.9
    o_, i_ = out(F=F), inn(F)
    def steps(x, s, ze, zr):
        """A stepped gable: the wall goes over the roof in 3 steps."""
        for k, (w, h) in enumerate(((10.75, .5), (7.0, zr - ze + .1), (3.2, zr - ze + .75))):
            b.box(*sorted((x, x - s * T)), YR - w, YR + w, ze if k == 0 else ze + .5, ze + h, OUT, skip='b')
    wall(b, 'x', Y0 + T / 2, T, X0, XM_, ZE, o_, i_, [('g', -19.0, -15.0, 4.4), ('g', -7.0, -3.0, 4.4), ('w', -13.0, -9.0, 1.3, 3.6), ('w', -22.6, -20.4, 4.6, 5.8), ('w', -1.6, 2.6, 4.6, 5.8)], F, -1)
    wall(b, 'x', Y0 + T / 2, T, XM_, X1, ZE2, o_, i_, [('g', 12.6, 16.4, 4.0, 'door_rust'), ('w', 7.0, 10.6, 1.3, 3.4), ('w', 18.4, 22.0, 1.3, 3.4)], F, -1)
    for x in (-17.0, -5.0, 14.5): ramp(b, 'x', x - 2.0, x + 2.0, Y0, -1, F)
    wall(b, 'x', Y1 - T / 2, T, X0, XM_, ZE, i_, o_, [('w', x - 2.0, x + 2.0, 1.3, 3.6) for x in (-19.0, -12.0, -5.0, 1.0)] + [('w', x - 2.0, x + 2.0, 4.6, 5.8) for x in (-19.0, -12.0, -5.0)], F, 1)
    wall(b, 'x', Y1 - T / 2, T, XM_, X1, ZE2, i_, o_, [('w', 7.6, 11.2, 1.3, 3.4), ('d', 14.0, 15.1, 2.1), ('w', 18.0, 21.6, 1.3, 3.4)], F, 1)
    ramp(b, 'x', 14.0, 15.1, Y1, 1, F, 3.0)
    wall(b, 'y', X0 + T / 2, T, Y0 + T, Y1 - T, ZE, o_, i_, [('g', 2.25, 6.25, 4.4)], F, -1, ends=False); ramp(b, 'y', 2.25, 6.25, X0, -1, F)
    wall(b, 'y', X1 - T / 2, T, Y0 + T, Y1 - T, ZE2, i_, o_, [('w', 1.0, 4.0, 1.3, 3.4), ('w', 8.0, 11.0, 1.3, 3.4)], F, 1, ends=False)
    mid = Side(INN, (-999, 999, -9, F + 1.7, 'paint_green'), (-999, 999, ZE2, 99, OUT))
    wall(b, 'y', XM_, T, Y0 + T, Y1 - T, ZE, i_, mid, [('g', 2.25, 6.25, 4.0, 'door_rust')], F, 0, ends=False, edge=OUT)
    pediment(b, 'y', X0 + T / 2, T, Y0, Y1, YR, ZE, ZR, OUT, INN, -1); pediment(b, 'y', XM_, T, Y0, Y1, YR, ZE, ZR, OUT, INN, 1); pediment(b, 'y', X1 - T / 2, T, Y0, Y1, YR, ZE2, ZR2, OUT, INN, 1)
    pediment(b, 'y', XM_ + T / 2 + .001, .002, Y0, Y1, YR, ZE2, ZR2, INN, INN, -1)
    steps(X0, -1, ZE, ZR); steps(X1, 1, ZE2, ZR2)
    gable(b, 'x', X0 + T, XM_ + T / 2, Y0, Y1, YR, ZE, ZR, over=.0); gable(b, 'x', XM_ + T / 2, X1 - T, Y0, Y1, YR, ZE2, ZR2, over=.0)
    floor(b, X0 + T, Y0 + T, XM_ - T / 2, Y1 - T, F, 'Сборочный цех', ZE); floor(b, XM_ + T / 2, Y0 + T, X1 - T, Y1 - T, F, 'Покрасочная', ZE2)
    lamps(b, 'Сборочный цех', grid(X0 + 2, XM_ - 2, 3, Y0 + 2, Y1 - 2, 2), ZE - .4, 'bell', 250, (-14.4, Y0 + T, 0, 1, F)); lamps(b, 'Покрасочная', grid(XM_ + 2, X1 - 2, 2, Y0 + 2, Y1 - 2, 2), ZE2 - .4, 'bell', 200, (11.8, Y0 + T, 0, 1, F))
    for y in (-.5, 9.0): b.box(X0 + T, XM_ - T / 2, y - .15, y + .15, ZE - .9, ZE - .5, 'steel_rust')
    b.box(-12.0, -11.4, -.6, 9.1, ZE - 1.5, ZE - .9, 'machine_yellow')
    combine(b, -10.0, 9.4, F, math.radians(180)); seeder(b, -18.0, 0.0, F, math.radians(0)); trailer(b, -2.0, .2, F, math.radians(8), 5.4, 'machine_red')
    bench(b, -23.0, -22.2, 8.4, 12.4, F); bench(b, -8.0, -4.0, 13.4, 14.2, F); drum(b, 3.6, 13.6, F); drum(b, 3.5, 12.7, F, 'machine_green'); tyres(b, -22.6, -4.8, F, 3, .8); engine(b, -1.0, 12.6, F)
    plough(b, 14.0, 4.0, F, math.radians(100)); [drum(b, 22.6, 6.0 + i * .7, F, ('machine_red', 'machine_green', 'machine_blue', 'bin_yellow')[i]) for i in range(4)]; cabinet(b, 23.0, 23.7, -4.0, -1.6, F, 2.0)
    b.box(8.0, 11.5, 11.0, 13.6, F, F + .05, 'tarp'); b.box(18.0, 19.6, -5.2, -3.8, F, F + 1.2, 'machine_blue')
    b.rod((22.8, 13.2, ZE2 - .5), (22.8, 13.2, ZR2 + 3.2), .16, 'steel_rust', 10)
    b.rects = [(X0, Y0, X1, Y1, ZE - .1)]; b.zones = [(X0, Y0, X1, Y1, [], .4)]; b.floors = [F]

    # ================================================================ what stands and lies outside: the fence, the columns of the hall that nobody built, the gravel, the machines
    BASE = K.kv_lib.BASE
    M = Frame(257, -34, 48.75, 0)
    TURN = math.radians(48.75)
    b = K.new('SH_YARD', 230, -60, 0, BASE, 'Сельхозтехника — двор')
    b.yard, b.near = True, 3
    Y = lambda u, v: (M.game(u, v)[0] - b.f.cx, M.game(u, v)[1] - b.f.cz)            # a point of the frame of the works in the frame of the yard
    H = lambda u, v: ground(*M.game(u, v)) - BASE
    HL = lambda u, v: max(H(u + du, v + dv) for du, dv in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))      # for a layer: the mesh of the ground has nodes 1 and 2 m apart

    def layer(q, mat, step=1.0, dz=.07):
        """A layer on the ground over 4 points of the frame of the works."""
        n = max(1, math.ceil(max(math.dist(q[0], q[1]), math.dist(q[3], q[2])) / step)); m = max(1, math.ceil(max(math.dist(q[0], q[3]), math.dist(q[1], q[2])) / step))
        G = [[None] * (m + 1) for _ in range(n + 1)]
        for i in range(n + 1):
            for j in range(m + 1):
                s, t = i / n, j / m
                u = (q[0][0] * (1 - s) + q[1][0] * s) * (1 - t) + (q[3][0] * (1 - s) + q[2][0] * s) * t
                v = (q[0][1] * (1 - s) + q[1][1] * s) * (1 - t) + (q[3][1] * (1 - s) + q[2][1] * s) * t
                G[i][j] = (*Y(u, v), HL(u, v) + dz)
        for i in range(n):
            for j in range(m): b.poly([G[i][j], G[i + 1][j], G[i + 1][j + 1], G[i][j + 1]], mat, (0, 0, 1), smooth=True)

    def fence(pts, skip=()):
        """Panels of concrete, 3 m long, between posts: over the points of the frame of the works."""
        k = 0
        for p, q in zip(pts, pts[1:]):
            n = max(1, round(math.dist(p, q) / 3.0))
            for i in range(n):
                s, e = [(p[0] + (q[0] - p[0]) * j / n, p[1] + (q[1] - p[1]) * j / n) for j in (i, i + 1)]; k += 1
                g = min(H(*s), H(*e)); u, v = Y(*s)
                b.box(u - .1, u + .1, v - .1, v + .1, g - .3, g + 2.05, 'post_conc')
                if k in skip: continue                                    # a panel that fell
                b.beam((*Y(*s), g + .88), (*Y(*e), g + .88), .12, 1.95, 'panel_grey')
                with b.deco():
                    for r in range(1, 4): b.beam((*Y(*s), g + .3 + r * .4), (*Y(*e), g + .3 + r * .4), .16, .1, 'panel_grey')
        u, v = Y(*pts[-1]); g = H(*pts[-1]); b.box(u - .1, u + .1, v - .1, v + .1, g - .3, g + 2.05, 'post_conc')

    # the gravel of the yard, dark where the water stands
    layer([(-76, -70), (-51.8, -70), (-51.8, 45.5), (-76, 45.5)], 'gravel'); layer([(-113, -30), (-76, -30), (-76, 22), (-113, 22)], 'gravel'); layer([(-51.8, -70), (1, -70), (1, -45), (-51.8, -45)], 'gravel')
    rnd = random.Random(304)
    for _ in range(26):
        u, v, r = rnd.uniform(-108, -4), rnd.uniform(-66, 40), rnd.uniform(.7, 2.2)
        if (u > -52 and v > -45.5) or (u < -77 and not -29 < v < 21): continue
        q = [(u + r * rnd.uniform(.7, 1.2) * c, v + r * rnd.uniform(.5, 1.0) * s) for c, s in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        layer(q, 'gravel_dark', 1.0, .075)
    # the fence along the street from the gate to the corner, then along the side road
    e0 = (-51.1, 46.9)
    fence([e0, (71.5, 47.3), (71.5, 1.0)], skip=(19, 33))
    for k, (u, v) in enumerate(((5.6, 46.4), (47.6, 46.3))):                 # the 2 panels that fell lie in the grass
        b.beam((*Y(u, v), H(u, v) + .1), (*Y(u + 2.9, v - .5 - k * .4), H(u + 2.9, v - .6) + .12), 1.9, .12, 'panel_grey')
    # the columns: 4 rows of 10, each with a bracket for the rail of a crane; some of them are shorter
    for j, v in enumerate((27.0, 33.0, 39.0, 45.0)):
        for i in range(10):
            u = 0.5 + 6.0 * i
            if (i, j) in ((3, 0), (7, 2)): continue
            g = H(u, v); h = rnd.choice((9.2, 9.2, 9.0, 9.2, 6.9, 9.2, 8.6)) if (i + j) % 4 else 9.2; x, y = Y(u, v)
            obox(b, x, y, TURN, -.25, .25, -.25, .25, g - .4, g + min(h, 6.9), 'conc_col')
            if h > 6.9:
                obox(b, x, y, TURN, -.2, .2, -.2, .2, g + 6.9, g + h, 'conc_col'); s = 1 if j % 2 else -1
                obox(b, x, y, TURN, -.2, .2, min(0, s * .55), max(0, s * .55), g + 6.45, g + 6.9, 'conc_col')
            with b.deco():
                for q in (-.12, .12): b.rod((x + q, y, g + min(h, 9.2)), (x + q * 1.6, y + q, g + min(h, 9.2) + rnd.uniform(.3, .7)), .012, 'steel_rust', 4)
    for k in range(3):                                                       # beams that nobody lifted
        u, v = 14.0 + k * .9, 35.4 + k * .5; b.beam((*Y(u, v), H(u, v) + .35 + k * .0), (*Y(u + 5.8, v + .6), H(u + 5.8, v + .6) + .35), .4, .7, 'conc_col')
    for k in range(5): u, v = 40.5, 29.6; x, y = Y(u, v); obox(b, x, y, TURN + .05 * k, -1.5, 1.5, -.75 - .03 * k, .75, H(u, v) + .02 + k * .24, H(u, v) + .22 + k * .24, 'concrete')
    # lorries and trailers at the garages, old machines in the weeds behind the joinery
    def put(fn, u, v, a, *k, **kw): x, y = Y(u, v); fn(b, x, y, H(u, v), TURN + math.radians(a), *k, **kw)
    put(truck, -104.5, 0.5, 8, 'machine_blue'); put(truck, -104.0, -6.0, 3, 'machine_green', L=6.8)
    put(trailer, -105.0, -14.0, -4, 6.0, 'machine_green'); put(trailer, -104.4, -19.6, 6, 6.0, 'machine_blue'); put(trailer, -86.0, 15.5, 96, 5.2, 'machine_red', True)
    put(seeder, -106.0, 17.0, 12); put(plough, -98.6, 17.6, -20); put(plough, -94.2, 18.4, 35); put(tractor, -80.0, 18.6, 200, 'machine_blue', False); put(combine, -108.0, -36.5, 75, 'machine_yellow')
    # the ramp for repairs: 2 tracks of concrete
    for d in (-.9, .9):
        u0, v0, v1 = -86.0 + d, -44.0, -36.0; g = min(H(u0, v0), H(u0, v1))
        x, y = Y(u0, (v0 + v1) / 2); obox(b, x, y, TURN + math.pi / 2, -4.0, 4.0, -.35, .35, g - .2, g + 1.0, 'slab')
        p = [Y(u0 - .35, v1), Y(u0 + .35, v1), Y(u0 + .35, v1 + 5.0), Y(u0 - .35, v1 + 5.0)]; gl = H(u0, v1 + 5.0)
        b.poly([(*p[0], g + 1.0), (*p[1], g + 1.0), (*p[2], gl - .05), (*p[3], gl - .05)], 'slab', (0, 0, 1))
        for q0, q1, s in ((p[0], p[3], -1), (p[1], p[2], 1)): b.poly([(*q0, g + 1.0), (*q1, gl - .05), (*q0, gl - .05)], 'slab', (s * math.cos(TURN), s * math.sin(TURN), 0))
    # the fuel point: a tank on 2 walls, a pump, a spill of oil
    u, v = -22.0, -61.0; g = H(u, v); x, y = Y(u, v); c, s = math.cos(TURN), math.sin(TURN)
    b.rod((x - 2.1 * c, y - 2.1 * s, g + 2.2), (x + 2.1 * c, y + 2.1 * s, g + 2.2), .85, 'tank_green', 14)
    for d in (-1.4, 1.4): obox(b, x, y, TURN, d - .15, d + .15, -.8, .8, g - .2, g + 1.6, 'slab')
    obox(b, x, y, TURN, 3.0, 3.5, -.2, .2, g, g + 1.5, 'machine_red'); layer([(u - 3, v - 2.4), (u + 4.4, v - 2.4), (u + 4.4, v + 2.4), (u - 3, v + 2.4)], 'oil', 1.0, .085)
    with b.deco(): b.rod((x + 2.1 * c, y + 2.1 * s, g + 1.5), (x + 3.2 * c, y + 3.2 * s, g + 1.4), .03, 'black', 5)
    # the tyre on the manhole, heaps of tyres, drums at the wall
    u, v = -62.0, 17.0; x, y = Y(u, v); g = H(u, v); b.rod((x, y, g + .02), (x, y, g + .09), .42, 'metal_dark', 12); b.rod((x + .1, y, g + .09), (x + .1, y, g + .35), .55, 'rubber', 12)
    for u, v, n in ((-54.0, -47.5, 4), (-55.3, -48.0, 2), (-112.0, 20.0, 3), (-74.5, -52.0, 3)): x, y = Y(u, v); tyres(b, x, y, H(u, v), n, .6)
    for i, (u, v) in enumerate(((-53.2, 24.0), (-53.3, 24.8), (-53.1, 26.0), (-10.0, -46.5), (-9.2, -46.4))): x, y = Y(u, v); drum(b, x, y, H(u, v), ('steel_rust', 'machine_blue', 'machine_green')[i % 3])
    # the lamps of the yard
    for u, v, du, dv in ((-71.0, 38.0, 1, 0), (-77.0, -30.0, 1, 0), (-30.0, -47.5, 0, -1), (-112.0, -4.0, 1, 0)):
        x, y = Y(u, v); b.lamp(x, y, H(u, v), 'Фонарь', 'street', 60); b.lamps[-1]['turn'] = math.atan2(du * c - dv * s, du * s + dv * c)
        if not K.kv_lib.GAME: b.rod((x, y, H(u, v)), (x, y, H(u, v) + 7), .08, 'post_conc', 8)
