"""The yards at Kalkūnes iela 10–19 (AGENTS.md section 2r): the farmstead Kalkūnes iela 10 (house, long barn, wooden barn, shed),
the 3-storey house 12, the transformer substation 14A, house 17 with its shed, the workshop 19 with the gate house, and what
stands in the yards. They are parts of the quarter: build_kvartal.py `build_all` calls `build`, export_kvartal.py exports them.

Sources: the laser scan (places, turns, eaves, ridges, dormers: the numbers of each building below are read from its roof
points in 1 m cells), the cadastre (group 44600040394 = the farmstead), Google Street View of September 2011 (walls, doors,
windows, fences, the gas store, the sign), the satellite image (the garden, the parking places). The insides are a design: no
public source shows them.

A building of this file can be destroyed: `b.cut` = its height below which a hole takes nothing (frame of the building),
`b.keep` = rectangles that no hole cuts up to a height (stair halls: x0, y0, x1, y1, top), `b.slabs` = (x0, y0, x1, y1, bottom, top) for the broken edges of the
slabs, `b.wood` = its walls are boards. `web/src/plans.js` `planKV` reads them.
"""
import json, math, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# material: as MAT of build_kvartal.py; a 4th number of the tile = the texture lies (the boards run along the wall)
MAT = {
    'asphalt_lot': ('asphalt.jpg', (3.1, 3.1), '#6e6a63', .98, 0), 'wood_old': ('door_planks.jpg', (1.3, 1.3), '#8a7c6b', .9, 0), 'wood_log': ('door_planks.jpg', (1.7, 1.5, 0, 1), '#7b6d5e', .9, 0), 'wood_brown': ('door_planks.jpg', (1.3, 1.3), '#6a4a35', .85, 0),
    'wood_green': ('door_planks.jpg', (1.3, 1.3), '#3f4f42', .85, 0), 'wood_pale': ('door_planks.jpg', (1.3, 1.3), '#a9b3a0', .85, 0),
    'brick_yellow': ('town_wall_brick.jpg', (2, 2), '#b58c62', .9, 0), 'brick_old': ('town_wall_brick.jpg', (2, 2), '#a3503c', .9, 0),
    'plaster_beige': ('town_wall_plaster.jpg', (2.5, 2.5), '#cbb698', .92, 0), 'plaster_lime': ('town_wall_plaster.jpg', (2.5, 2.5), '#e4e1d8', .92, 0),
    'pebble': ('k14_panel.png', (2.4, 2.4), '#b2a18b', .95, 0), 'pebble_dark': ('k14_panel.png', (2.4, 2.4), '#94867a', .95, 0), 'panel_grey': ('town_wall_panel.jpg', (3, 3), '#b0a698', .95, 0),
    'slate_old': ('town_roof_slate.jpg', (1.2, 1.2), '#96938a', .9, 0), 'slate_dark': ('town_roof_slate.jpg', (1.2, 1.2), '#77736b', .9, 0),
    'door_sub': ('wt_rust.jpg', (2, 2), '#74838a', .7, .3), 'soil': ('dirt.jpg', (2.4, 2.4), '#584434', 1, 0), 'hay': ('dirt.jpg', (1, 1), '#b79c5c', 1, 0), 'manure': ('dirt.jpg', (1.4, 1.4), '#6a4c33', 1, 0),
    'track': ('dirt.jpg', (3, 3), '#8a7a66', 1, 0),
    'loggia_green': (None, 0, '#4b5c4c', .7, 0), 'door_dark': (None, 0, '#4a2621', .5, .1), 'gate_red': (None, 0, '#6b2c26', .6, .3), 'frame_teal': (None, 0, '#3f7f7c', .6, 0), 'frame_brown': (None, 0, '#4d3527', .7, 0),
    'film': (None, 0, '#a9c2b3', .5, 0), 'tank_green': (None, 0, '#9fb8a4', .5, 0), 'rubber': (None, 0, '#1e1e20', .9, 0), 'tyre_red': (None, 0, '#a5312b', .7, 0), 'tyre_white': (None, 0, '#d8d6cf', .7, 0),
    'bin_blue': (None, 0, '#1f5fa8', .5, 0), 'bin_yellow': (None, 0, '#d9b02a', .5, 0), 'slide': (None, 0, '#dfb226', .4, 0), 'bench_red': (None, 0, '#7e3229', .7, 0), 'sign_blue': (None, 0, '#1d4f9c', .4, .1),
    'board_white': (None, 0, '#e6e4dc', .6, 0), 'gate_white': (None, 0, '#d9dad4', .5, .3), 'copper': (None, 0, '#9c5a34', .4, .8), 'porcelain': (None, 0, '#7a3f28', .3, 0), 'transformer': (None, 0, '#6f7a72', .5, .4),
}
T_IN = .12


def build(K, ground):
    """`K` = the module build_kvartal (its tools); `ground(x, z)` = the absolute height of the ground of the game."""
    from kv_lib import Side
    new, table, chair, bed, sofa = K.new, K.table, K.chair, K.bed, K.sofa

    def part(name, cx, cz, deg, g, title, cut, keep=(), slabs=(), wood=False):
        b = new(name, cx, cz, deg, g, title)
        b.cut, b.keep, b.slabs, b.wood = cut, list(keep), list(slabs), wood

        def apron(along, w0, w1, edge, s, z, drop=.85):
            """The way up to a threshold that one can see: a slope of rammed earth or concrete. The high end of the ground hides it."""
            w0, w1, e = w0 - .15, w1 + .15, edge + s * 2.1 * drop
            q = lambda w, a, h: (w, a, h) if along == 'x' else (a, w, h)
            m = 'slab' if name in ('H12', 'SUB', 'GATE19', 'H17') else 'track'
            b.poly([q(w0, edge, z - .01), q(w1, edge, z - .01), q(w1, e, z - drop), q(w0, e, z - drop)], m, (0, 0, 1))
            for w, k in ((w0, -1), (w1, 1)): b.poly([q(w, edge, z - .01), q(w, e, z - drop), q(w, edge, z - drop)], m, (k, 0, 0) if along == 'x' else (0, k, 0))
        b.apron = apron
        return b

    # ---------------------------------------------------------------- tools
    def slope(b, x0, x1, a, c, top, under='wood_old', t=.05, edge='wood_old'):
        """One side of a roof along x: from a = (y, z) to c = (y, z), with its underside and its edges."""
        (ya, za), (yb, zb) = a, c
        n = (0, za - zb, abs(yb - ya)) if yb > ya else (0, zb - za, abs(yb - ya))
        b.poly([(x0, ya, za + t), (x1, ya, za + t), (x1, yb, zb + t), (x0, yb, zb + t)], top, n)
        b.poly([(x0, ya, za), (x1, ya, za), (x1, yb, zb), (x0, yb, zb)], under, tuple(-q for q in n))
        for x, s in ((x0, -1), (x1, 1)):
            b.poly([(x, ya, za - .1), (x, ya, za + t), (x, yb, zb + t), (x, yb, zb - .1)], edge, (s, 0, 0))
        y, z = (ya, za) if za < zb else (yb, zb)
        b.poly([(x0, y, z - .02), (x1, y, z - .02), (x1, y, z + t), (x0, y, z + t)], edge, (0, -1 if (y == min(ya, yb)) else 1, 0))

    def gable(b, x, t, prof, z0, out, inn, s):
        """The end wall above z0 at x (its middle), thickness t: the outline `prof` [(y, z), …] above it; s = its outer side."""
        pts = [(prof[0][0], z0)] + [(y, z) for y, z in prof if z > z0 + .01] + [(prof[-1][0], z0)]
        for d, m, q in ((x + s * t / 2, out, s), (x - s * t / 2, inn, -s)):
            if m: b.poly([(d, y, z) for y, z in pts], m, (q, 0, 0))

    def leaf(b, along, c, a0, a1, z0, z1, hinge, swing, mat='wood_old', kind='entrance', **k):
        b.door(along, c, a0, a1, z0, z1, hinge, swing, mat, kind, **k)

    def rough_floor(b, x0, y0, x1, y1, z, name, top, mat='conc_floor', flat=''):
        """A floor without a ceiling: the roof is seen from below."""
        b.poly([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], mat, (0, 0, 1))
        b.rooms.append(dict(name=name, flat=flat, rect=[x0, y0, x1, y1], z=[z, top], area=round((x1 - x0) * (y1 - y0), 1)))

    def heap(b, x, y, z, r, h, mat, n=11, seed=1):
        rnd = random.Random(seed)
        ring = [(x + r * rnd.uniform(.8, 1.1) * math.cos(2 * math.pi * i / n), y + r * rnd.uniform(.8, 1.1) * math.sin(2 * math.pi * i / n)) for i in range(n)]
        mid = [(x + (p[0] - x) * .5, y + (p[1] - y) * .5, z + h * rnd.uniform(.65, .9)) for p in ring]
        for i in range(n):
            p, q, u, v = ring[i], ring[(i + 1) % n], mid[(i + 1) % n], mid[i]
            o = (p[0] - x, p[1] - y, r * .8)
            b.poly([(*p, z - .1), (*q, z - .1), u], mat, o, smooth=True); b.poly([(*p, z - .1), u, v], mat, o, smooth=True)
            b.poly([v, u, (x, y, z + h)], mat, (0, 0, 1), smooth=True)

    def logs(b, x, y, z, L, rows, r=.11, along='x', mat='wood_old', seed=2):
        rnd = random.Random(seed)
        for j in range(rows):
            for i in range(rows - j):
                a, w = (i - (rows - j - 1) / 2) * 2 * r, z + r + j * r * 1.75
                d = rnd.uniform(-.15, .15)
                p, q = ((x - L / 2 + d, y + a, w), (x + L / 2 + d, y + a, w)) if along == 'x' else ((x + a, y - L / 2 + d, w), (x + a, y + L / 2 + d, w))
                b.rod(p, q, r * rnd.uniform(.8, 1), mat, 7)

    def tools_wall(b, x, y0, z, s):
        """Garden tools on a wall x (s = the side of the room)."""
        with b.deco():
            for i in range(4):
                y = y0 + i * .28
                b.rod((x + s * .05, y, z + .05), (x + s * .04, y, z + 1.55), .014, 'wood_pale', 5)
                b.box(*sorted((x + s * .03, x + s * .07)), y - .09, y + .09, z + .02, z + (.28 if i % 2 else .1), 'metal_dark')

    def shelf(b, x0, x1, y0, y1, z, h, n, seed=3):
        rnd = random.Random(seed)
        b.block(x0, x1, y0, y1, z, z + h)
        with b.deco():
            for x in (x0, x1 - .04):
                for y in (y0, y1 - .04): b.box(x, x + .04, y, y + .04, z, z + h, 'wood_old')
            for j in range(n + 1): b.box(x0, x1, y0, y1, z + .1 + (h - .14) * j / n, z + .13 + (h - .14) * j / n, 'wood_old')
            along = x1 - x0 > y1 - y0
            for j in range(n):
                p, e = ((x0 if along else y0) + .08, (x1 if along else y1) - .25)
                while p < e:
                    w, hh = rnd.uniform(.09, .22), rnd.uniform(.12, (h - .14) / n - .1)
                    zz = z + .13 + (h - .14) * j / n
                    m = rnd.choice(('goods1', 'goods2', 'goods3', 'goods4', 'metal_dark', 'paper', 'rubber'))
                    b.box(*((p, p + w, y0 + .06, y1 - .06) if along else (x0 + .06, x1 - .06, p, p + w)), zz, zz + hh, m)
                    p += w + rnd.uniform(.03, .2)

    # ================================================================ the wooden barn (the scan: the roof 13.9 x 8.2 m, ridge 7.4 m, eaves 4.5 m; the lean-to 4.9 m)
    b = part('BARN', 99.4, -27.9, 101.3, 113.97, 'Kalkūnes iela 10 — деревянный амбар', .16, wood=True)
    X0, X1, Y, F, T = -8.75, 4.55, 3.7, .15, .12
    ze, zr = 4.62, 7.35
    zt = lambda y: zr - (zr - ze) * abs(y) / Y
    gate, wicket = (-2.0, .8, F, 3.0), (2.4, 3.3, F, 2.1)
    log = Side('wood_log', (-20, 20, -1, .35, 'boulder'))
    b.wall('x', Y - T / 2, T, X0, X1, -.95, ze, 'wood_old', log, [gate, wicket], edge='wood_log')                      # to the yard of the farm
    b.wall('x', -Y + T / 2, T, X0, X1, -.95, ze, log, 'wood_old', [(-6.4, -5.9, 2.6, 3.0), (-.2, .3, 2.6, 3.0)], edge='wood_log')
    for x, s in ((X0 + T / 2, -1), (X1 - T / 2, 1)):
        h = [(-.8, .3, F, 2.05)] if s > 0 else []
        b.wall('y', x, T, -Y + T, Y - T, -.95, ze, *((log, 'wood_old') if s < 0 else ('wood_old', 'wood_log')), h, edge='wood_log', ends=False)
        gable(b, x, T, [(-Y, ze), (0, zr), (Y, ze)], ze, 'wood_log', 'wood_old', s)
        b.box(*sorted((x + s * .06, x + s * .1)), -.5, .4, 5.3, 6.35, 'wood_old')                                    # the hatch of the hay loft
        for q in (-.5, .36): b.box(*sorted((x + s * .1, x + s * .12)), q, q + .04, 5.25, 6.4, 'wood_brown')
    leaf(b, 'x', Y - T / 2, gate[0], (gate[0] + gate[1]) / 2, F, 3.0, 'lo', 1, kind='gate', open=95); leaf(b, 'x', Y - T / 2, (gate[0] + gate[1]) / 2, gate[1], F, 3.0, 'hi', 1, kind='gate', open=95)
    leaf(b, 'x', Y - T / 2, *wicket, 'lo', 1); leaf(b, 'y', X1 - T / 2, -.8, .3, F, 2.05, 'lo', 1)
    b.apron('x', gate[0], gate[1], Y, 1, F); b.apron('x', wicket[0], wicket[1], Y, 1, F)
    for s in (-1, 1): slope(b, X0 - .3, X1 + .3, (s * (Y + .45), zt(Y + .45)), (0, zr), 'slate_dark')
    b.beam((X0 - .3, 0, zr + .06), (X1 + .3, 0, zr + .06), .3, .05, 'slate_dark')
    # inside: the threshing floor, 2 bays, the loft with hay over the north bay, posts and beams
    rough_floor(b, X0 + T, -Y + T, -2.6, Y - T, F, 'Сеновал', 6.8, 'soil'); rough_floor(b, -2.6, -Y + T, X1 - T, Y - T, F, 'Амбар', 6.8, 'soil')
    for x in (-5.6, -2.6, 1.0):
        for y in (-2.2, 2.2): b.box(x - .09, x + .09, y - .09, y + .09, F, zt(y) - .05, 'wood_brown')
        b.beam((x, -Y + T, 3.55), (x, Y - T, 3.55), .16, .2, 'wood_brown'); b.beam((x, -2.2, zt(2.2) - .15), (x, 2.2, zt(2.2) - .15), .14, .16, 'wood_brown')
    b.box(X0 + T, -2.6, -Y + T, Y - T, 3.65, 3.7, 'wood_old'); b.ladder(-2.5, -1.0, F, 4.0, 1, 0)
    b.ladders[-1].update(title='Сеновал', z1=3.7)
    heap(b, -6.6, -1.2, 3.7, 1.9, 1.5, 'hay', seed=5); heap(b, -5.0, 1.8, 3.7, 1.5, 1.0, 'hay', seed=6); heap(b, -6.8, .4, F, 1.7, 1.3, 'hay', seed=7)
    for i, (x, y, z) in enumerate(((3.2, -2.7, 0), (3.2, -1.9, 0), (3.2, -2.3, .46), (2.0, -2.8, 0))): b.box(x - .5, x + .5, y - .37, y + .37, F + z, F + z + .45, 'hay')
    b.lamp(-1.0, 0, 3.45, 'Амбар', 'bulb', 60, (1.05, Y - T, 0, -1, F)); b.lamp(-5.6, 0, 3.45, 'Сеновал', 'bulb', 40)
    b.box(-1.9, .1, -3.5, -2.5, F, F + .5, 'wood_brown'); b.box(-1.7, -.1, -3.3, -2.7, F + .5, F + .85, 'wood_old')         # a cart body
    for x in (-1.6, -.2): b.rod((x, -2.45, F + .4), (x, -2.37, F + .4), .4, 'rubber', 16)
    tools_wall(b, X1 - T, 1.2, F, -1); logs(b, -.4, 4.9, 0, 2.6, 4, .06, 'x', seed=4)
    with b.deco():                                                                                                   # the poles that lean on the wall
        for i in range(9): b.rod((-7.4 + i * .32, 5.1 + .1 * (i % 3), .02), (-7.0 + i * .3, Y + .05, 3.4 + .25 * (i % 2)), .045, 'wood_old', 6)
        for i in range(6): b.rod((2.0 + i * .22, 4.7 + .1 * (i % 2), .02), (1.8 + i * .2, Y + .05, 2.9 + .2 * (i % 3)), .04, 'wood_old', 6)
    # the lean-to at the parking place: standing boards, one slope along the barn
    LX, LY0, LY1 = 9.35, -3.75, 2.95
    zl = lambda x: 3.98 - (x - X1) * .3
    b.wall('y', LX - .05, .1, LY0, LY1, -.95, zl(LX) - .08, 'wood_old', 'wood_old', edge='wood_old')
    lg = (5.1, 7.6, F, 2.35)
    for y, s in ((LY0 + .05, -1), (LY1 - .05, 1)):
        b.wall('x', y, .1, X1, LX - .1, -.95, 2.4, 'wood_old', 'wood_old', [lg] if s > 0 else [], edge='wood_old', ends=False, top=False)
        for d, q in ((s * .05, s), (-s * .05, -s)): b.poly([(X1, y + d, 2.4), (LX - .1, y + d, 2.4), (LX - .1, y + d, zl(LX) - .06), (X1, y + d, zl(X1) - .06)], 'wood_old', (0, q, 0))
    leaf(b, 'x', LY1 - .05, lg[0], 6.35, F, 2.35, 'lo', 1, kind='gate'); leaf(b, 'x', LY1 - .05, 6.35, lg[1], F, 2.35, 'hi', 1, kind='gate'); b.apron('x', lg[0], lg[1], LY1, 1, F)
    for dz, sg, m in ((.05, 1, 'slate_old'), (0, -1, 'wood_old')):
        b.poly([(X1, LY0 - .25, zl(X1) + dz), (LX + .35, LY0 - .25, zl(LX + .35) + dz), (LX + .35, LY1 + .25, zl(LX + .35) + dz), (X1, LY1 + .25, zl(X1) + dz)], m, (.3 * sg, 0, sg))
    for y, s in ((LY0 - .25, -1), (LY1 + .25, 1)): b.poly([(X1, y, zl(X1) - .08), (LX + .35, y, zl(LX + .35) - .08), (LX + .35, y, zl(LX + .35) + .05), (X1, y, zl(X1) + .05)], 'wood_old', (0, s, 0))
    rough_floor(b, X1, LY0 + .1, LX - .1, LY1 - .1, F, 'Навес', 3.6, 'soil'); b.lamp(6.8, -.4, 3.1, 'Навес', 'bulb', 45, (X1, .7, 1, 0, F))
    logs(b, 8.4, -1.4, F, 3.4, 7, .1, 'y', 'wood_pale', 8); shelf(b, 5.0, 6.8, LY0 + .12, LY0 + .55, F, 1.9, 4, 9)
    b.rects, b.zones, b.floors = [(X0, -Y, X1, Y, 5.6), (X1, LY0, LX, LY1, 2.5)], [(X0, LY0, LX, Y, [], .12)], [F]

    # ================================================================ the long barn (main part 16 x 8.2 m, ridge 5.65; the east wing, one slope; the shed at the west end)
    b = part('LONG', 76.6, -40.4, 11.3, 113.79, 'Kalkūnes iela 10 — длинный сарай', .16)
    X0, X1, Y0, Y1, F, T = -10.8, 4.9, -4.2, 3.7, .15, .3
    yr, zr, ze = -.4, 5.6, 2.5
    k = (zr - ze) / (Y1 + .2 - yr)
    zt = lambda y: zr - k * abs(y - yr)
    WT = 2.3
    pale = Side('plaster_lime', (-20, 20, -1, .35, 'plinth')); south = Side('wood_pale', (-20, 20, -1, .4, 'plinth'))
    wins = [(-8.6, -7.6), (-3.6, -2.6), (1.8, 2.8)]
    nd = [(-9.6, -8.6, F, 2.1), (-6.2, -4.0, F, 2.2), (.6, 1.6, F, 2.1)]
    b.wall('x', Y1 - T / 2, T, X0, X1, -.95, WT, 'whitewash', south, [(a, c, 1.0, 1.7) for a, c in wins], edge='wood_pale', out=1)
    b.wall('x', Y0 + T / 2, T, X0, X1, -.95, WT, pale, 'whitewash', nd, edge='plaster_lime', out=-1)
    for a, c in wins: b.window('x', Y1 - T / 2, T, a, c, 1.0, 1.7, 1, 2, 'frame_brown', 'glass_dirty')
    leaf(b, 'x', Y0 + .1, *nd[0], 'lo', -1, 'door_green'); leaf(b, 'x', Y0 + .1, nd[1][0], -5.1, F, 2.2, 'lo', -1, kind='gate'); leaf(b, 'x', Y0 + .1, -5.1, nd[1][1], F, 2.2, 'hi', -1, kind='gate'); leaf(b, 'x', Y0 + .1, *nd[2], 'lo', -1, 'door_green')
    for d in nd: b.apron('x', d[0], d[1], Y0, -1, F)
    for x, s in ((X0 + T / 2, -1), (X1 - T / 2, 1)):
        hs = [(-1.0, 0, F, 2.1)] if s > 0 else []
        b.wall('y', x, T, Y0 + T, Y1 - T, -.95, WT, *(('plaster_beige', 'whitewash') if s < 0 else ('whitewash', 'plaster_beige')), hs, edge='plaster_beige', ends=False, top=False)
        for yy in (Y0, Y1 - T): b.poly([(s * 0 + (X0 if s < 0 else X1) + s * .002, yy, -.95), ((X0 if s < 0 else X1) + s * .002, yy + T, -.95), ((X0 if s < 0 else X1) + s * .002, yy + T, WT), ((X0 if s < 0 else X1) + s * .002, yy, WT)], 'plaster_beige', (s, 0, 0))
        up = .28 if s > 0 else -.02                                       # the plastered east gable stands over the roof, its top is round
        prof = [(Y0, zt(Y0) + up), (yr - 1.0, zt(yr - 1.0) + up), (yr - .4, zr + up * .75), (yr + .4, zr + up * .75), (yr + 1.0, zt(yr + 1.0) + up), (Y1, zt(Y1) + up)]
        gable(b, x, T, prof, WT, 'plaster_beige', 'whitewash', s)
        if s > 0:
            for (ya, za), (yb, zb) in zip(prof, prof[1:]): b.poly([(x - T / 2, ya, za), (x + T / 2, ya, za), (x + T / 2, yb, zb), (x - T / 2, yb, zb)], 'plaster_beige', (0, 0, 1))
            b.box(x + T / 2, x + T / 2 + .02, yr - .22, yr + .22, 4.35, 4.95, 'black')
    for s, y in ((-1, Y0 - .3), (1, Y1 + .3)): slope(b, X0 - .35, X1 - T, (y, zt(y)), (yr, zr), 'slate_old')
    for y in (Y0 + .06, Y1 - .06): b.wall('x', y, .06, X0 + T, X1 - T, WT, zt(y) - .04, 'wood_pale', 'wood_pale', edge='wood_pale', ends=False)      # boards from the walls up to the roof
    b.beam((X0 - .35, yr, zr + .06), (X1 - T, yr, zr + .06), .3, .05, 'slate_old')
    # the dormer of the hay loft on the yard side (scan: 4.8 m at u -5)
    b.wall('x', -3.6, .1, -6.2, -4.0, zt(-3.6) - .1, 4.7, 'wood_old', 'wood_old', [(-5.6, -4.6, 3.4, 4.5)], edge='wood_old', top=False); leaf(b, 'x', -3.6, -5.6, -4.6, 3.4, 4.5, 'lo', -1, kind='shed')
    for x, s in ((-6.2, -1), (-4.0, 1)): [b.poly([(x + d, -3.65, zt(-3.65)), (x + d, -3.65, 4.72), (x + d, -1.55, 4.86)], 'wood_old', (q, 0, 0)) for d, q in ((0, s), (-s * .04, -s))]
    for dz, sg, m in ((.05, 1, 'slate_old'), (0, -1, 'wood_old')): b.poly([(-6.45, -4.0, 4.7 + dz), (-3.75, -4.0, 4.7 + dz), (-3.75, -1.4, 4.88 + dz), (-6.45, -1.4, 4.88 + dz)], m, (0, 0, sg))
    b.chimney_stack(4.0, -.9, 4.6, 6.3, .5, .5, 'brick_old')
    xi0, xi1, yi0, yi1, C = X0 + T, X1 - T, Y0 + T, Y1 - T, 2.3
    b.box(xi0, xi1, yi0, yi1, C, C + .06, 'wood_old')                                                              # the boards of the loft
    for x in range(-10, 5, 2): b.beam((x, yi0, C - .09), (x, yi1, C - .09), .14, .18, 'wood_brown')
    for x, d in ((-6.6, (-2.0, -1.1)), (-.4, (-1.6, -.7))):
        b.wall('y', x, .2, yi0, yi1, 0, C, 'whitewash', 'whitewash', [(*d, F, 2.05)], edge='plaster', ends=False); leaf(b, 'y', x, *d, F, 2.05, 'lo', 1, 'wood_old', 'shed')
    rough_floor(b, xi0, yi0, -6.7, yi1, F, 'Хлев', C, 'conc_floor'); rough_floor(b, -6.5, yi0, -.5, yi1, F, 'Мастерская', C, 'conc_floor'); rough_floor(b, -.3, yi0, xi1, yi1, F, 'Кормокухня', C, 'conc_floor')
    b.rooms.append(dict(name='Чердак', flat='', rect=[xi0, yi0, xi1, yi1], z=[C + .06, 5.3], area=110.0))
    for x, n, y, sw in ((-8.6, 'Хлев', 0, (-8.45, yi0, 0, 1, F)), (-5.2, 'Мастерская', .6, (-3.85, yi0, 0, 1, F)), (-2.0, 'Мастерская', .6, None), (2.1, 'Кормокухня', 0, (1.75, yi0, 0, 1, F))): b.lamp(x, y, C - .02, n, 'bulb', 45, sw)
    b.lamp(-3.0, -.4, 5.2, 'Чердак', 'bulb', 30)
    for y in (.3, 1.9): b.box(xi0, -8.0, y - .04, y + .04, F, F + 1.15, 'wood_old')                                 # the stalls
    b.box(xi0, xi0 + .55, .4, 3.3, F, F + .55, 'wood_brown'); b.box(xi0 + .04, xi0 + .5, .45, 3.25, F + .3, F + .58, 'hay'); heap(b, -7.8, 2.6, F, .8, .55, 'hay', seed=11)
    table(b, -6.3, -3.4, yi1 - .85, yi1 - .1, F, .88, 'wood_brown'); b.box(-5.9, -5.5, yi1 - .7, yi1 - .35, F + .88, F + 1.12, 'metal_dark'); b.rod((-4.4, yi1 - .45, F + .88), (-4.4, yi1 - .45, F + 1.2), .09, 'pipe_green', 10); shelf(b, -1.2, -.55, .6, 3.2, F, 1.95, 4, 12)
    b.box(-6.2, -5.2, -3.6, -3.0, F, F + .8, 'metal_grey'); b.rod((-2.6, -2.9, F), (-2.6, -2.9, F + .9), .3, 'pipe_blue', 14); tools_wall(b, -6.5, .2, F, 1)
    b.box(3.2, 4.4, -1.4, -.4, F, F + 1.0, 'brick_old'); b.box(3.4, 4.2, -1.3, -.5, F + 1.0, F + 1.03, 'metal_dark'); b.rod((3.8, -.9, F + 1.03), (3.8, -.9, F + 1.35), .33, 'enamel', 14); table(b, .1, 1.5, 2.5, 3.3, F, .8, 'wood_brown'); b.box(2.4, 3.4, 2.4, 3.3, F, F + .8, 'wood_old')
    heap(b, -7.5, -.4, C + .06, 2.2, 1.5, 'hay', seed=13); heap(b, .8, -.6, C + .06, 1.8, 1.3, 'hay', seed=14)
    b.ladder(-6.45, 2.95, F, C, 1, 0)
    # the east wing: the middle part and the hut of silicate brick, one slope to the south
    E1, E2 = 10.95, 14.85
    ze2 = lambda y: 3.5 - (y - Y0) * .095
    zh = lambda y: 3.05 - (y - Y0) * .06
    for xa, xb, z, out, dn, hs_s, hs_n in ((X1, E1, ze2, 'plaster_lime', 'Дровяник', [], [(6.4, 8.8, F, 2.3)]), (E1, E2, zh, 'brick_white', 'Гараж', [], [])):
        top = z(Y1) - .1
        b.wall('x', Y1 - .15, .3, xa, xb, -.95, top, 'whitewash', Side(out, (-30, 30, -1, .3, 'plinth')), hs_s, edge=out)
        b.wall('x', Y0 + .15, .3, xa, xb, -.95, top, Side(out, (-30, 30, -1, .3, 'plinth')), 'whitewash', hs_n, edge=out)
        hx = [(-2.6, .4, F, 2.35)] if xb == E2 else [(1.6, 2.5, F, 2.05)]
        b.wall('y', xb - .15, .3, Y0 + .3, Y1 - .3, -.95, top, 'whitewash', out, hx, edge=out, ends=False, top=False)
        for d, m, q in ((xb, out, 1), (xb - .3, 'whitewash', -1)): b.poly([(d, Y0, top), (d, Y1, top), (d, Y1, z(Y1)), (d, Y0, z(Y0))], m, (q, 0, 0))
        for yy in (Y0, Y1 - .3): b.poly([(xb + .002, yy, -.95), (xb + .002, yy + .3, -.95), (xb + .002, yy + .3, top), (xb + .002, yy, top)], out, (1, 0, 0))
        for d, q in ((Y0, -1), (Y0 + .3, 1)): b.poly([(xa, d, top), (xb, d, top), (xb, d, z(Y0) - .01), (xa, d, z(Y0) - .01)], out if q < 0 else 'whitewash', (0, q, 0))
        slope(b, xa + (.02 if xa == X1 else 0), xb + (.3 if xb == E2 else 0), (Y1 + .3, z(Y1 + .3)), (Y0 - .3, z(Y0 - .3)), 'slate_old')
        rough_floor(b, xa + (0 if xa == X1 else 0), Y0 + .3, xb - .3, Y1 - .3, F, dn, 2.9, 'conc_floor')
        b.lamp((xa + xb) / 2, -.4, 2.68 if xb == E2 else 2.9, dn, 'bulb', 45, (xb - .3, .8 if xb == E2 else 1.3, -1, 0, F))
    leaf(b, 'x', Y0 + .1, 6.4, 7.6, F, 2.3, 'lo', -1, kind='gate'); leaf(b, 'x', Y0 + .1, 7.6, 8.8, F, 2.3, 'hi', -1, kind='gate'); b.apron('x', 6.4, 8.8, Y0, -1, F)
    leaf(b, 'y', E1 - .15, 1.6, 2.5, F, 2.05, 'lo', -1, 'wood_old', 'shed'); leaf(b, 'y', X1 - T / 2, -1.0, 0, F, 2.1, 'lo', 1, 'wood_old', 'shed')
    leaf(b, 'y', E2 - .1, -2.6, -1.1, F, 2.35, 'lo', 1, 'door_rust', 'gate'); leaf(b, 'y', E2 - .1, -1.1, .4, F, 2.35, 'hi', 1, 'door_rust', 'gate'); b.apron('y', -2.6, .4, E2, 1, F)
    for i in range(3): logs(b, 6.6 + i * 1.5, 2.4, F, 1.2, 7, .085, 'y', 'wood_pale', 20 + i)
    b.box(11.6, 12.1, 2.6, 3.3, F, F + .9, 'wood_brown'); [b.rod((13.2, 2.9, F + .2 * i), (13.2, 2.9, F + .2 * i + .19), .32, 'rubber', 16) for i in range(4)]; shelf(b, 11.1, 11.5, -3.6, .8, F, 1.8, 3, 24)
    logs(b, 16.3, 2.4, 0, 2.6, 6, .1, 'y', seed=25); logs(b, 17.3, 1.6, 0, 1.8, 4, .09, 'x', seed=26)              # the wood heap at the end (photo)
    # the shed of boards at the west end, its roof falls to the west; behind it stands the round tank
    WX = -14.8
    zw = lambda x: 2.75 - (X0 - x) * .26
    b.wall('y', WX + .05, .1, -3.7, 3.4, -.95, zw(WX) - .05, 'wood_old', 'wood_old', edge='wood_old')
    for y, s in ((-3.65, -1), (3.35, 1)):
        hs = [(-12.6, -11.6, F, 1.9)] if s < 0 else []
        b.wall('x', y, .1, WX + .1, X0, -.95, 1.62, 'wood_old', 'wood_old', [(-12.6, -11.6, F, 1.62)] if s < 0 else [], edge='wood_old', ends=False, top=False)
        for d, q in ((s * .05, s), (-s * .05, -s)):
            for xa, xb in ((WX + .1, -12.6), (-11.6, X0)) if s < 0 else ((WX + .1, X0),): b.poly([(xa, y + d, 1.62), (xb, y + d, 1.62), (xb, y + d, zw(xb) - .05), (xa, y + d, zw(xa) - .05)], 'wood_old', (0, q, 0))
            if s < 0: b.poly([(-12.6, y + d, 1.9), (-11.6, y + d, 1.9), (-11.6, y + d, zw(-11.6) - .05), (-12.6, y + d, zw(-12.6) - .05)], 'wood_old', (0, q, 0))
        for d in hs: leaf(b, 'x', y, *d, 'lo', -1, kind='shed'); b.apron('x', d[0], d[1], -3.7, -1, F)
    for dz, sg, m in ((.05, 1, 'slate_dark'), (0, -1, 'wood_old')): b.poly([(WX - .25, -3.95, zw(WX - .25) + dz), (X0, -3.95, zw(X0) + dz), (X0, 3.65, zw(X0) + dz), (WX - .25, 3.65, zw(WX - .25) + dz)], m, (-.26 * sg, 0, sg))
    rough_floor(b, WX + .1, -3.6, X0, 3.3, F, 'Курятник', 2.2, 'soil'); b.lamp(-12.6, 0, 2.1, 'Курятник', 'bulb', 30, (-11.4, -3.6, 0, 1, F))
    for i in range(3): b.box(-14.6, -14.0, -1.0 + i * .7, -.4 + i * .7, F + .5, F + .85, 'wood_brown'); b.box(-14.55, -14.05, -.95 + i * .7, -.45 + i * .7, F + .7, F + .87, 'hay')
    b.rod((-14.3, 1.4, F + .9), (-11.2, 1.4, F + .9), .03, 'wood_pale', 6); b.rod((-14.3, 2.1, F + 1.2), (-11.2, 2.1, F + 1.2), .03, 'wood_pale', 6)
    b.rod((-13.3, -5.4, .9), (-11.6, -5.4, .9), .8, 'tank_green', 22); [b.box(x - .1, x + .1, -5.9, -4.9, -.2, .35, 'brick_old') for x in (-13.0, -11.9)]
    b.rects, b.zones, b.floors = [(X0, Y0, X1, Y1, 2.5), (X1, Y0, E2, Y1, 2.6), (WX, -3.7, X0, 3.4, 1.7)], [(X0, Y0, X1, Y1, [C + .03], .12), (X1, Y0, E2, Y1, [], .12), (WX, -3.7, X0, 3.4, [], .12)], [F]

    # ================================================================ the house of the farmstead, Kalkūnes iela 10
    b = part('H10', 77.5, -60, 12.4, 113.62, 'Kalkūnes iela 10 (хутор)', .46)
    X0, X1, Y, F, C, T = -8.6, 7.7, 5.65, .45, 3.05, .35
    zr, k = 7.5, .69
    zt = lambda y: zr - k * abs(y)
    WTOP = zt(Y) - .02
    xi0, xi1, yi, xm0, xm1, ym = X0 + T, X1 - T, Y - T, X0 + T / 2, X1 - T / 2, Y - T / 2
    z0, z1 = F + .8, F + 2.1
    ext = lambda: Side('plaster_beige', (-30, 30, -1, .35, 'plinth'))
    inn = lambda *r: Side('wp1', (-30, 30, -1, F - .01, 'slab'), *r)
    nw, sw_, ew = [(-6.8, -5.5), (3.9, 5.3)], [(-7.4, -6.1), (-4.8, -3.5), (3.0, 4.3), (5.4, 6.7)], [(-3.6, -2.4), (2.2, 3.5)]
    hole = lambda ws: [(a, c, z0, z1) for a, c in ws]
    fd, sd = (-1.0, -.05, F, 2.55), (-1.4, -.45, F, 2.55)
    b.wall('x', -ym, T, X0, X1, -.95, WTOP, ext(), inn((-9, -3.2, F, 9, 'kitpaint'), (-3.2, 1.6, F, 9, 'wphall'), (1.6, 9, F, 9, 'wp2')), hole(nw) + [fd], edge='plaster_beige', out=-1)
    b.wall('x', ym, T, X0, X1, -.95, WTOP, inn((.5, 9, F, 9, 'wp2')), ext(), hole(sw_) + [sd], edge='plaster_beige', out=1)
    for a, c in nw: b.window('x', -ym, T, a, c, z0, z1, -1, 2)
    for a, c in sw_: b.window('x', ym, T, a, c, z0, z1, 1, 2)
    for x, s in ((xm0, -1), (xm1, 1)):
        hs = hole(ew) if s > 0 else [(-4.4, -3.3, z0, z1)] if s < 0 else []
        o = ext()
        b.wall('y', x, T, -yi, yi, -.95, WTOP, *((o, inn((-9, 0, F, 9, 'kitpaint'))) if s < 0 else (inn((-9, 0, F, 9, 'wp2'), (0, 9, F, 9, 'wp2')), o)), hs, edge='plaster_beige', ends=False, out=s)
        for q in (-1, 1):
            a, c = sorted((q * yi, q * Y))
            for lo, hi, m in ((-.95, .35, 'plinth'), (.35, WTOP, 'plaster_beige')): b.poly([(s * abs(X0 if s < 0 else X1), a, lo), (s * abs(X0 if s < 0 else X1), c, lo), (s * abs(X0 if s < 0 else X1), c, hi), (s * abs(X0 if s < 0 else X1), a, hi)], m, (s, 0, 0))
        for a, c in ew if s > 0 else [(-4.4, -3.3)]: b.window('y', x, T, a, c, z0, z1, s, 2)
        gable(b, x, T, [(-Y, WTOP), (0, zr - .03), (Y, WTOP)], WTOP, 'wood_brown', 'wood_old', s)
        b.box(*sorted((x + s * T / 2, x + s * (T / 2 + .03))), -.45, .45, 4.8, 5.7, 'frame'); b.box(*sorted((x + s * (T / 2 + .03), x + s * (T / 2 + .04))), -.37, .37, 4.88, 5.62, 'screen')
    for s in (-1, 1): slope(b, X0 - .4, X1 + .4, (s * (Y + .55), zt(Y + .55)), (0, zr), 'slate_old')
    b.beam((X0 - .4, 0, zr + .06), (X1 + .4, 0, zr + .06), .3, .05, 'slate_old')
    b.chimney_stack(-2.6, .9, 6.0, 8.5, .55, .75, 'brick_old'); b.chimney_stack(2.6, -1.2, 5.8, 8.1, .5, .5, 'brick_old')
    # inside: the bearing wall along the house, the hall behind the veranda
    dl, d3 = (-.9, -.05), (.75, 1.55)
    b.wall('x', 0, .25, xi0, xi1, F, C, Side('wphall', (-9, -3.15, F, 9, 'kitpaint'), (1.65, 9, F, 9, 'wp2')), Side('wp1', (.6, 9, F, 9, 'wp2')), [(*dl, F, 2.5), (*d3, F, 2.5)], edge='plaster', ends=False)
    b.door('x', 0, *dl, F, 2.5, 'lo', 1, open=70, casing=.25); b.door('x', 0, *d3, F, 2.5, 'hi', 1, open=70, casing=.25)
    b.wall('y', -3.15, T_IN, -yi, -.125, F, C, 'kitpaint', 'wphall', [(-4.6, -3.8, F, 2.5)], ends=False); b.door('y', -3.15, -4.6, -3.8, F, 2.5, 'lo', -1, open=80, casing=T_IN)
    b.wall('y', 1.65, T_IN, -yi, -.125, F, C, 'wphall', 'wp2', [(-4.6, -3.8, F, 2.5)], ends=False); b.door('y', 1.65, -4.6, -3.8, F, 2.5, 'lo', 1, open=75, casing=T_IN)
    b.wall('y', .6, T_IN, .125, yi, F, C, 'wp1', 'wp2', ends=False)
    b.wall('y', -1.25, T_IN, -2.6, -.125, F, C, 'tile', 'wphall', [(-1.75, -1.05, F, 2.45)], ends=False); b.door('y', -1.25, -1.75, -1.05, F, 2.45, 'lo', 1, open=30, casing=T_IN)
    b.wall('x', -2.66, T_IN, -3.09, -1.19, F, C, 'wphall', 'tile', ends=False)
    apt = 'Kalkūnes iela 10 – 1'
    b.room('Кухня', xi0, -yi, -3.21, -.125, F, C, 'linoleum', flat=apt); b.room('Прихожая', -3.09, -yi, 1.59, -2.72, F, C, 'linoleum', flat=apt); b.room('Прихожая', -1.19, -2.72, 1.59, -.125, F, C, 'linoleum', flat=apt)
    b.room('Санузел', -3.09, -2.6, -1.31, -.125, F, C, 'tile_floor', flat=apt); b.room('Спальня', 1.71, -yi, xi1, -.125, F, C, 'parquet', flat=apt); b.room('Комната 1', xi0, .125, .54, yi, F, C, 'parquet', flat=apt); b.room('Комната 2', .66, .125, xi1, yi, F, C, 'parquet', flat=apt)
    b.lamp(-5.7, -2.7, C, apt, 'tablet', 45, (-3.21, -3.6, -1, 0, F)); b.lamp(-.2, -4.0, C, apt, 'bulb', 30, (.25, -yi, 0, 1, F)); b.lamp(-2.2, -1.4, C, apt, 'tablet', 25, (-1.19, -.85, 1, 0, F)); b.lamp(4.4, -2.7, C, apt, 'shade', 50, (1.71, -3.6, 1, 0, F)); b.lamp(-3.9, 2.7, C, apt, 'shade', 60, (.1, .125, 0, 1, F)); b.lamp(4.0, 2.7, C, apt, 'shade', 60, (1.75, .125, 0, 1, F))
    b.box(-4.6, -3.3, -1.5, -.2, F, F + 1.0, 'tile'); b.box(-4.4, -3.5, -1.4, -.4, F + 1.0, F + 1.03, 'metal_dark'); b.box(-3.9, -3.3, -.8, -.2, F + 1.0, C, 'whitewash'); K.stove(b, -7.9, -.6, F); K.basin(b, -8.2, -7.6, -2.2, -1.6, F); b.box(-8.2, -7.6, -3.1, -2.5, F, F + 1.5, 'enamel')
    table(b, -6.9, -5.7, -4.6, -3.8, F); chair(b, -7.2, -4.2, F); chair(b, -5.4, -4.2, F); chair(b, -6.3, -3.5, F); b.box(-5.0, -4.0, -5.25, -4.85, F, F + 1.9, 'furn')
    K.toilet(b, -2.7, -.6, F, 0, -1); K.basin(b, -1.8, -1.35, -2.5, -2.0, F, .82); b.box(-3.05, -2.4, -2.55, -1.2, F, F + .55, 'enamel')
    bed(b, 5.6, 7.25, -3.0, -1.1, F); b.box(1.8, 2.4, -2.9, -1.0, F, F + 2.0, 'furn'); K.wall_carpet(b, xi1, -3.1, -1.0, F + .8, F + 2.1, -1); table(b, 3.4, 4.6, -5.15, -4.6, F); chair(b, 4.0, -4.3, F)
    sofa(b, -8.2, -7.35, 1.0, 3.0, F, 'w'); K.carpet(b, -7.0, -3.6, 1.5, 3.7, F); table(b, -5.6, -4.6, 2.3, 3.0, F, .5); b.box(-3.2, -.6, .15, .6, F, F + 1.9, 'furn'); b.box(-2.4, -1.5, .6, .62, F + .75, F + 1.35, 'screen'); b.box(-.1, .5, 2.0, 3.0, F, C, 'tile')
    bed(b, 5.7, 7.3, .6, 2.5, F); table(b, 2.9, 4.2, 4.5, 5.2, F); chair(b, 3.5, 4.2, F, -1); b.box(.75, 1.3, 2.4, 4.2, F, F + 2.0, 'furn'); K.carpet(b, 2.4, 5.0, 1.6, 3.6, F)
    b.poly([(xi0, -yi, C + .2), (xi1, -yi, C + .2), (xi1, yi, C + .2), (xi0, yi, C + .2)], 'insul', (0, 0, 1))
    b.door('x', -Y + .18, *fd, 'lo', 1, 'door_brown', 'apt', open=75, casing=0); b.door('x', Y - .18, *sd, 'lo', 1, 'door_brown', 'apt', open=60)
    # the veranda on the north side with its gable, the porch to the garden, the wood shed at the west end
    vx0, vx1, vy = -2.0, 1.1, -8.4
    vt = lambda x: 4.35 - .55 * abs(x + .45)
    glaz = [(vx0 + .2, -1.15), (.25, vx1 - .2)]
    b.wall('x', vy + .06, .12, vx0, vx1, -.95, 3.3, Side('wood_brown', (-9, 9, -1, .3, 'plinth')), 'wood_pale', [(-.95, -.05, F, 2.5)] + [(a, c, 1.3, 2.5) for a, c in glaz], edge='wood_brown', out=-1)
    for a, c in glaz: b.window('x', vy + .06, .12, a, c, 1.3, 2.5, -1, 2, set_back=.05)
    for s in (-1, 1):
        x = vx0 + .06 if s < 0 else vx1 - .06
        b.wall('y', x, .12, vy + .12, -Y, -.95, zt(Y) - .35, *((Side('wood_brown', (-9, 9, -1, .3, 'plinth')), 'wood_pale') if s < 0 else ('wood_pale', Side('wood_brown', (-9, 9, -1, .3, 'plinth')))), [(-7.9, -6.1, 1.3, 2.5)], edge='wood_brown', ends=False, out=s); b.window('y', x, .12, -7.9, -6.1, 1.3, 2.5, s, 3, set_back=.05)
    for y, q in ((vy, -1), (vy + .12, 1)): b.poly([(vx0, y, 3.3), (vx1, y, 3.3), (vx1, y, vt(vx1)), (-.45, y, 4.35), (vx0, y, vt(vx0))], 'wood_brown', (0, q, 0))
    for s in (-1, 1):
        xe = -.45 + s * 1.85
        for dz, sg, m in ((.05, 1, 'slate_old'), (0, -1, 'wood_old')): b.poly([(-.45, vy - .3, 4.4 + dz), (xe, vy - .3, vt(xe) + .05 + dz), (xe, -5.7, vt(xe) + .05 + dz), (-.45, -4.45, 4.4 + dz)], m, (.55 * s * sg, 0, sg))
    b.door('x', vy + .06, -.95, -.05, F, 2.5, 'lo', -1, 'door_brown', 'entrance', open=70); b.box(-1.3, .3, vy - .9, vy, -.3, F, 'slab'); b.apron('x', -1.3, .3, vy - .9, -1, F)
    b.room('Веранда', vx0 + .12, vy + .12, vx1 - .12, -Y, F, 3.0, 'linoleum', 'wood_pale'); b.lamp(-.45, -7.0, 3.0, 'Веранда', 'tablet', 35, (.1, vy + .12, 0, 1, F)); b.box(-1.8, -1.2, -7.6, -6.2, F, F + .45, 'wood_brown')
    px0, px1, py = -2.1, 1.9, 7.9
    b.box(px0, px1, Y, py, -.4, F, 'slab', skip='s'); b.apron('x', -1.5, .1, py, 1, F)
    for x in (px0 + .1, -.6 + .75, px1 - .1): b.box(x - .06, x + .06, py - .12, py, F, 3.0, 'wood_brown')
    b.rail([(px0 + .1, Y + .1, F), (px0 + .1, py - .06, F), (-1.5, py - .06, F)], .9, 'wood_pale', 2, .4, .02); b.rail([(.15, py - .06, F), (px1 - .1, py - .06, F), (px1 - .1, Y + .1, F)], .9, 'wood_pale', 2, .4, .02)
    for dz, sg, m in ((.05, 1, 'slate_old'), (0, -1, 'wood_old')): b.poly([(px0 - .2, Y, 3.32 + dz), (px1 + .2, Y, 3.32 + dz), (px1 + .2, py + .3, 3.02 + dz), (px0 - .2, py + .3, 3.02 + dz)], m, (0, .1 * sg, sg))
    b.lamp(-.1, 6.7, 3.1, 'Крыльцо', 'tablet', 30)
    lx, ly0, ly1 = -11.9, -4.8, 2.9
    zl = lambda x: 3.55 - (X0 - x) * .27
    b.wall('y', lx + .05, .1, ly0, ly1, -.95, zl(lx) - .05, 'wood_old', 'wood_old', edge='wood_old')
    for y, s in ((ly0 + .05, -1), (ly1 - .05, 1)):
        b.wall('x', y, .1, lx + .1, X0, -.95, 2.55, 'wood_old', 'wood_old', [(-10.8, -9.8, .1, 2.1)] if s > 0 else [], edge='wood_old', ends=False, top=False)
        for d, q in ((s * .05, s), (-s * .05, -s)): b.poly([(lx + .1, y + d, 2.55), (X0, y + d, 2.55), (X0, y + d, zl(X0) - .05), (lx + .1, y + d, zl(lx) - .05)], 'wood_old', (0, q, 0))
    b.door('x', ly1 - .05, -10.8, -9.8, .1, 2.1, 'lo', 1, 'wood_old', 'shed'); b.apron('x', -10.8, -9.8, ly1, 1, .1)
    for dz, sg, m in ((.05, 1, 'slate_dark'), (0, -1, 'wood_old')): b.poly([(lx - .3, ly0 - .25, zl(lx - .3) + dz), (X0, ly0 - .25, zl(X0) + dz), (X0, ly1 + .25, zl(X0) + dz), (lx - .3, ly1 + .25, zl(lx - .3) + dz)], m, (-.27 * sg, 0, sg))
    rough_floor(b, lx + .1, ly0 + .1, X0, ly1 - .1, .1, 'Дровник', 2.9, 'soil'); b.lamp(-10.2, -1, 2.7, 'Дровник', 'bulb', 30, (-9.6, ly1 - .1, 0, -1, .1)); [logs(b, -9.4 - i * .0, -4.0 + i * 1.3, .1, 1.1, 6, .08, 'x', 'wood_pale', 30 + i) for i in range(4)]
    b.rects, b.zones, b.floors = [(X0, -Y, X1, Y, 3.4), (vx0, vy, vx1, -Y, 3.1), (px0, Y, px1, py, 3.0), (lx, ly0, X0, ly1, 2.6)], [(X0, vy, X1, Y, [], .1), (lx, ly0, X0, ly1, [], .12)], [F]
    b.slabs = [(xi0, -yi, xi1, yi, C, C + .2)]

    # ================================================================ the shed with 2 gates (9.6 x 8.4 m, ridge 5.0, eaves 2.4)
    b = part('SHED10', 103.4, -55.9, 101.8, 113.77, 'Kalkūnes iela 10 — сарай', .13, wood=True)
    X, Y, F, T, yr, zr, ze = 4.6, 3.8, .12, .12, -.3, 4.95, 2.55
    zt = lambda y: zr - (zr - ze) * abs(y - yr) / (3.5 if y < yr else 4.1)
    gates = [(-3.9, -1.5, F, 2.3), (.4, 2.8, F, 2.3)]
    wl = Side('wood_old', (-20, 20, -1, .3, 'plinth'))
    b.wall('x', Y - T / 2, T, -X, X, -.95, 2.42, 'wood_old', wl, gates, edge='wood_old'); b.wall('x', -Y + T / 2, T, -X, X, -.95, 2.5, wl, 'wood_old', edge='wood_old')
    for g in gates: m = (g[0] + g[1]) / 2; leaf(b, 'x', Y - T / 2, g[0], m, F, 2.3, 'lo', 1, 'wood_green', 'gate'); leaf(b, 'x', Y - T / 2, m, g[1], F, 2.3, 'hi', 1, 'wood_green', 'gate'); b.apron('x', g[0], g[1], Y, 1, F)
    for x, s in ((-X + T / 2, -1), (X - T / 2, 1)):
        b.wall('y', x, T, -Y + T, Y - T, -.95, 2.42, *((wl, 'wood_old') if s < 0 else ('wood_old', wl)), edge='wood_old', ends=False, top=False); gable(b, x, T, [(-Y, zt(-Y)), (yr, zr - .03), (Y, zt(Y))], 2.42, 'wood_old', 'wood_old', s)
    for y in (-Y - .4, Y + .4): slope(b, -X - .3, X + .3, (y, zt(y)), (yr, zr), 'slate_old')
    b.wall('y', -.6, .1, -Y + T, Y - T, 0, 2.42, 'wood_old', 'wood_old', [(-3.0, -2.1, F, 2.05)], edge='wood_old', ends=False); leaf(b, 'y', -.6, -3.0, -2.1, F, 2.05, 'lo', 1, 'wood_old', 'shed')
    rough_floor(b, -X + T, -Y + T, -.65, Y - T, F, 'Гараж', 4.5, 'conc_floor'); rough_floor(b, -.55, -Y + T, X - T, Y - T, F, 'Инструментальная', 4.5, 'conc_floor')
    for x in (-3.4, -.6, 2.2): b.beam((x, -Y + T, 2.55), (x, Y - T, 2.55), .12, .16, 'wood_brown')
    b.lamp(-2.6, 0, 2.5, 'Гараж', 'bulb', 45, (-1.35, Y - T, 0, -1, F)); b.lamp(2.0, 0, 2.5, 'Инструментальная', 'bulb', 45, (3.0, Y - T, 0, -1, F))
    table(b, .2, 3.6, -3.55, -2.8, F, .88, 'wood_brown'); shelf(b, 4.0, 4.4, -2.2, 2.0, F, 2.0, 4, 41); b.box(1.2, 1.6, -3.4, -3.05, F + .88, F + 1.1, 'metal_dark'); tools_wall(b, -.55, .2, F, 1); [b.rod((-4.1, -3.0 + .7 * i, F + .32), (-3.9, -3.0 + .7 * i, F + .32), .32, 'rubber', 16) for i in range(3)]
    b.rects, b.zones, b.floors = [(-X, -Y, X, Y, 2.6)], [(-X, -Y, X, Y, [], .12)], [F]

    # ================================================================ Kalkūnes iela 12: 3 storeys, 2 stair halls, 12 flats
    b = part('H12', 14.5, -92.3, 140, 112.6, 'Kalkūnes iela 12', .92)
    X0, X1, Y, T, H = -17.2, 16.2, 6.0, .3, 2.5
    F = (.9, 3.7, 6.5)
    TOP, ROOF = 10.55, 10.8
    xi0, xi1, yi, ym = X0 + T, X1 - T, Y - T, Y - T / 2
    secs = (-8.85, 7.85)
    E, SW = .15, 1.35
    fw = [(c + s * q, 1.25) for c in secs for s in (-1, 1) for q in (2.95, 6.35)]
    wz = lambda f: (f + .85, f + 2.25)
    strips = [(c - .75, c + .75, z, z + .45) for c in secs for z in (3.05, 4.4, 5.75, 7.1, 8.45)]
    vents = [(c + d - .55, c + d + .55, 9.75, 10.1) for c in secs for d in (-4.6, 4.6)]
    doors_ = [d for c in secs for d in ((c + .2, c + 1.15, E, 2.2), (c - 1.15, c - .2, E, 2.2))]
    peb = Side('pebble', (-30, 30, -1, .55, 'plinth'), *[(c - 1.45, c + 1.45, .55, 99, 'pebble_dark') for c in secs])
    paper = [('wp1', 'wp2')[i % 2] for i in range(8)]
    fr_in = Side('kitpaint', (-30, 30, -1, F[0] - .01, 'slab'), *[(c - SW, c + SW, -1, 99, 'stairpaint') for c in secs], *[(*sorted((c + s * 4.35, c + s * 8.35)), F[0], 99, 'wp1' if s < 0 else 'wp2') for c in secs for s in (-1, 1)])
    b.wall('x', ym, T, X0, X1, -.95, ROOF, fr_in, peb, [(x - w / 2, x + w / 2, *wz(f)) for f in F for x, w in fw] + strips + vents + doors_, edge=lambda a, z: peb(a, z), out=1)
    for f in F:
        for x, w in fw: b.window('x', ym, T, x - w / 2, x + w / 2, *wz(f), 1, 2)
    for a, c, lo, hi in strips: b.window('x', ym, T, a, c, lo, hi, 1, 2, sill=False)
    for a, c, lo, hi in vents: b.box(a, c, ym - .02, ym + .02, lo, hi, 'black')
    for c in secs:                                                         # the ribbed fields between the strips
        for z in (3.62, 4.97, 6.32, 7.67):
            for q in range(4): b.box(c - .8, c + .8, Y, Y + .025, z + q * .18, z + .1 + q * .18, 'panel_grey')
    # the garden side: the rear rooms behind the loggias
    rooms_ = [r for c in secs for r in ((c - 8.2, c - 4.1, -2), (c - 4.0, c - .1, -1), (c + .1, c + 4.0, 1), (c + 4.1, c + 8.2, 2))]
    LG = 7.85                                                              # the loggias end here; the last 2 rooms have a window only
    rear, rw = [], []
    for i, (a, c, _) in enumerate(rooms_):
        m = (a + c) / 2
        if m < LG: rear += [('d', m - 1.15, m - .35), ('w', m - .3, m + 1.0)]
        else: rear += [('w', m - .65, m + .65)]
    rh = [(a, c, f + .02 if q == 'd' else f + .85, f + 2.25) for f in F for q, a, c in rear]
    rv = Side('pebble', (-30, 30, -1, .55, 'plinth'))
    b.wall('x', -ym, T, X0, X1, -.95, ROOF, rv, Side('wp1', (-30, 30, -1, F[0] - .01, 'slab'), *[(a - .1, c + .05, F[0], 99, paper[i]) for i, (a, c, _) in enumerate(rooms_)]), rh, edge='pebble', out=-1)
    for f in F:
        for q, a, c in rear:
            if q == 'w': b.window('x', -ym, T, a, c, f + .85, f + 2.25, -1, 2)
            else: b.door('x', -ym - .02, a, c, f + .02, f + 2.25, 'lo', 1, 'frame', 'balcony', glass=True)
    # the ends: the west one (x+) has the 3 balconies, the east one is blank
    bd, bw = (-3.9, -3.1), (-3.05, -1.75)
    b.wall('y', X0 + T / 2, T, -yi, yi, -.95, ROOF, Side('panel_grey', (-30, 30, -1, .55, 'plinth')), Side('wp1', (.2, 9, -1, 99, 'wp1'), (-30, 30, -1, F[0] - .01, 'slab')), edge='panel_grey', ends=False, out=-1)
    b.wall('y', X1 - T / 2, T, -yi, yi, -.95, ROOF, Side('wp2', (-30, 30, -1, F[0] - .01, 'slab')), Side('panel_grey', (-30, 30, -1, .55, 'plinth')), [h for f in F for h in ((*bd, f + .02, f + 2.25), (*bw, f + .85, f + 2.25))], edge='panel_grey', ends=False, out=1)
    for x, s in ((X0, -1), (X1, 1)):
        for a in (-Y, yi): [b.poly([(x + s * .002, a, lo), (x + s * .002, a + T, lo), (x + s * .002, a + T, hi), (x + s * .002, a, hi)], m, (s, 0, 0)) for lo, hi, m in ((-.5, .55, 'plinth'), (.55, ROOF, 'panel_grey'))]
    with b.deco():                                                         # the joints of the panels
        for z in (3.35, 6.15, 8.95):
            b.box(X0 - .012, X1 + .012, Y, Y + .012, z - .02, z + .02, 'slab'); b.box(X0 - .012, X0, -Y, Y, z - .02, z + .02, 'slab'); b.box(X1, X1 + .012, .95, Y, z - .02, z + .02, 'slab')
        for x in [c + s * q for c in secs for s in (-1, 1) for q in (1.45, 4.65)] + [-.5]: b.box(x - .02, x + .02, Y, Y + .012, .55, ROOF, 'slab')
    PX, PY = X1 + 1.3, (-5.9, .9)
    for i, f in enumerate(F):
        b.door('y', X1 - T / 2 + .02, *bd, f + .02, f + 2.25, 'lo', -1, 'frame', 'balcony', glass=True); b.window('y', X1 - T / 2, T, *bw, f + .85, f + 2.25, 1, 2)
        b.box(X1, PX, *PY, f - .18, f, 'slab')
        b.box(PX - .06, PX, PY[0] + .16, PY[1] - .16, f + .08, f + 1.1, 'loggia_green')
        if i == 0:                                                         # the balcony of the 1st floor is glazed with wood
            for y in [PY[0] + .16 + q * (PY[1] - PY[0] - .32) / 9 for q in range(10)]: b.box(PX - .06, PX, y - .025, y + .025, f + 1.1, f + 2.45, 'frame_brown')
            for z in (f + 1.75, f + 2.42): b.box(PX - .055, PX - .005, PY[0] + .16, PY[1] - .16, z - .025, z + .025, 'frame_brown')
            y0_, y1_ = PY[0] + .2, PY[1] - .2
            for q in range(3): a, c = y0_ + q * (y1_ - y0_) / 3 + .02, y0_ + (q + 1) * (y1_ - y0_) / 3 - .02; b.panes.append(([b.f.P(PX - .03, a, f + 1.12), b.f.P(PX - .03, c, f + 1.12), b.f.P(PX - .03, c, f + 2.4), b.f.P(PX - .03, a, f + 2.4)], 'glass_dirty')) if K.kv_lib.GAME else None
    for y in (PY[0], PY[1] - .16): b.box(X1, PX, y, y + .16, -.5, 9.6, 'panel_grey')
    b.box(X1, PX + .1, PY[0] - .05, PY[1] + .05, 9.55, 9.7, 'slab')
    # the loggias: slabs, walls between them, green screens; the closed bay at the end with its window
    LY = -7.35
    seps = [X0 + .08, secs[0] - 4.05, secs[0], secs[0] + 4.05, -.5, secs[1] - 4.05, LG]
    for x in seps: b.box(x - .08, x + .08, LY, -Y, -.5, 9.6, 'panel_grey')
    for i, f in enumerate(F):
        b.box(X0, LG + 1.2, LY, -Y, f - .18, f, 'slab')
        for j, (a, c) in enumerate(zip(seps, seps[1:])):
            b.box(a + .08, c - .08, LY, LY + .05, f + .08, f + 1.08, 'loggia_green')
            if (i * 5 + j * 3) % 4 == 0:                                    # some are glazed
                for q in range(4): x = a + .12 + q * (c - a - .24) / 3; b.box(x - .025, x + .025, LY, LY + .05, f + 1.08, f + 2.45, 'frame_brown' if j % 2 else 'frame')
                b.box(a + .08, c - .08, LY, LY + .05, f + 2.42, f + 2.48, 'frame_brown' if j % 2 else 'frame')
                if K.kv_lib.GAME: b.panes.append(([b.f.P(x, LY + .025, z) for x, z in ((a + .12, f + 1.1), (c - .12, f + 1.1), (c - .12, f + 2.4), (a + .12, f + 2.4))], 'glass'))
            elif (i + j) % 3 == 1:                                          # washing on a line
                with b.deco(): [b.box(a + .4 + q * .55, a + .8 + q * .55, LY + .3, LY + .31, f + 1.35, f + 2.0, ('goods1', 'goods4', 'white', 'goods3')[(q + i) % 4]) for q in range(5)]; b.rod((a + .1, LY + .305, f + 2.02), (c - .1, LY + .305, f + 2.02), .004, 'black', 4)
    b.box(X0, LG + 1.3, LY - .1, -Y, 9.55, 9.7, 'slab')
    b.wall('x', LY + .1, .2, LG + .08, LG + 1.2, -.95, 9.55, 'pebble', 'whitewash', [(LG + .3, LG + .95, *wz(f)) for f in F], edge='pebble', out=-1); b.wall('y', LG + 1.1, .2, LY + .2, -Y, -.95, 9.55, 'whitewash', 'pebble', edge='pebble', ends=False)
    for f in F: b.window('x', LY + .1, .2, LG + .3, LG + .95, *wz(f), -1, 1, set_back=.1)
    b.box(X1 - 6.8, X1 - 6.2, -Y - .35, -Y, .2, 1.3, 'metal_grey')                                                      # the electric cabinet (photo)
    # the roof with its railing, the aerials
    b.box(xi0, xi1, -yi, yi, TOP, ROOF - .06, 'felt', skip='ewns'); b.box(X0, X1, -Y, Y, 9.0, 9.2, 'slab', skip='ewnst')
    for a, c, e, d in ((X0, X1, -Y, -Y + .25), (X0, X1, Y - .25, Y), (X0, X0 + .25, -Y + .25, Y - .25), (X1 - .25, X1, -Y + .25, Y - .25)): b.box(a, c, e, d, ROOF, ROOF + .2, 'slab', skip='b')
    b.rail([(X0 + .1, -Y + .1, ROOF + .2), (X1 - .1, -Y + .1, ROOF + .2), (X1 - .1, Y - .1, ROOF + .2), (X0 + .1, Y - .1, ROOF + .2), (X0 + .1, -Y + .1, ROOF + .2)], .55, 'steel_rust', 2, 2.4, .012)
    for x, y, h in ((-12, 1, 2.6), (3, -2, 2.2), (11, 2, 2.8)): b.rod((x, y, ROOF), (x, y, ROOF + h), .02, 'metal_dark', 6); [b.rod((x - .5, y, ROOF + h - q), (x + .5, y, ROOF + h - q), .008, 'metal_dark', 4) for q in (.05, .3, .55)]
    for c in secs: b.box(c - 5.4, c - 4.6, -.6, .6, ROOF - .06, ROOF + .9, 'brick_white', skip='b'); b.box(c + 4.6, c + 5.4, -.6, .6, ROOF - .06, ROOF + .9, 'brick_white', skip='b')
    # ---- the stair halls and the flats
    YL, YM = 2.3, 4.6                                                      # the edge of the landings, the edge of the mid landings
    for si, c in enumerate(secs):
        L, R = c - SW, c + SW
        addr = f'Kalkūnes iela 12 · подъезд {si + 1}'
        for x, s in ((L - .08, -1), (R + .08, 1)):
            d = [(.95, 1.8, f, f + 2.05) for f in F]
            fl = Side('kitpaint', (.1, 1.95, -1, 99, 'wphall'))
            b.wall('y', x, .16, .25, yi, 0, 9.0, *((fl, 'stairpaint') if s < 0 else ('stairpaint', fl)), d, edge='plaster', ends=False)
            for i, f in enumerate(F): b.door('y', x + s * .02, .95, 1.8, f, f + 2.05, 'lo' if s > 0 else 'hi', s, 'door_flat' if (i + si) % 3 else 'door_brown', 'apt', casing=.2)
        b.poly([(L, YL, E), (R, YL, E), (R, yi, E), (L, yi, E)], 'terrazzo', (0, 0, 1))
        n = 5; t = .28; r = (F[0] - E) / n
        b.ramp('y', L, c - .05, YL + n * t, E, YL, F[0]); b.soft += 1
        for j in range(n): b.box(L, c - .05, YL, YL + t * (n - j), E + r * j, E + r * (j + 1), 'terrazzo')
        b.soft -= 1
        b.wall('x', YL, .02, c - .05, R, E, F[0] - .02, 'stairpaint', 'stairpaint', ends=False, top=False)
        b.wall('y', c, .1, 3.9, yi, E, 2.1, 'stairpaint', 'whitewash', ends=False); b.wall('x', 3.9, .1, c + .05, R, E, 1.6, 'whitewash', 'whitewash', ends=False)
        b.rooms.append(dict(name='Колясочная', flat='', rect=[c + .05, 3.95, R, yi], z=[E, 2.1], area=2.2)); b.lamp(c + .7, 5.2, 2.12, 'Колясочная', 'bulb', 25)
        for i, f in enumerate(F):
            b.box(L, R, .25, YL, f - .2, f, 'terrazzo'); b.rooms.append(dict(name='Площадка', flat='', rect=[L, .25, R, YL], z=[f, f + 2.6], area=5.5)); b.lamp(c, 1.2, f + 2.58 if i < 2 else 8.98, f'{addr} · {i + 1}-й этаж', 'bulb', 40, (L, 2.15, 1, 0, f))
            b.box(c - .35, c + .35, .25, .4, f + .9, f + 1.7, 'metal_grey')                                              # the electric panel
            if i < 2:
                m = f + 1.4
                K.flight(b, c + .05, R, YL, f, YM, m, 9); b.box(L, R, YM, yi, m - .15, m, 'terrazzo'); K.flight(b, L, c - .05, YM, m, YL, F[i + 1], 9)
                b.rail([(c, YL, f), (c, YM, m), (c, YL, F[i + 1])], .92, 'metal_dark', 1, .3, .014)
        b.rail([(c, YL, F[2]), (R, YL, F[2])], .92, 'metal_dark', 1, .3, .014)
        b.rooms.append(dict(name='Лестница', flat='', rect=[L, YL, R, yi], z=[E, 9.0], area=9.2)); b.lamp(c - .7, 5.2, 2.13, f'{addr} · вход', 'tablet', 25)
        b.poly([(L, .25, 9.0), (R, .25, 9.0), (R, yi, 9.0), (L, yi, 9.0)], 'whitewash', (0, 0, -1))
        b.box(L, L + .15, 4.7, 5.6, 1.25, 1.7, 'metal_grey'); [b.box(L + .15, L + .155, 4.72 + .15 * q, 4.85 + .15 * q, 1.28 + .2 * w, 1.46 + .2 * w, 'pipe_blue') for q in range(6) for w in range(2)]
        # the portal: the canopy on white posts, 2 dark doors
        b.box(c - 1.7, c + 1.7, Y, Y + 1.9, 2.5, 2.66, 'slab'); b.box(c - 1.6, c + 1.6, Y, Y + 1.8, -.4, E - .02, 'slab', skip='b'); b.apron('x', c - 1.5, c + 1.5, Y + 1.8, 1, E - .02)
        for x in (c - 1.5, c, c + 1.5): b.box(x - .1, x + .1, Y + 1.45, Y + 1.65, E - .02, 2.5, 'plaster_white')
        for s in (-1, 1): b.box(*sorted((c + s * 1.55, c + s * 1.35)), Y, Y + .5, E - .02, 2.5, 'plaster_white')
        b.door('x', Y - .2, c + .2, c + 1.15, E, 2.2, 'hi', 1, 'door_dark', 'entrance', open=0); b.door('x', Y - .2, c - 1.15, c - .2, E, 2.2, 'lo', 1, 'door_dark', 'entrance', open=80)
        b.lamp(c, Y + 1.0, 2.5, 'Козырёк', 'tablet', 40)
        b.box(c + 2.1, c + 3.7, Y + .5, Y + .9, .38, .43, 'bench_red'); [b.box(x, x + .1, Y + .52, Y + .88, -.1, .38, 'slab') for x in (c + 2.25, c + 3.45)]
        for i, f in enumerate(F):
            ce = f + H
            b.wall('y', c, .2, -yi, .05, f, ce, paper[si * 4 + 1], paper[si * 4 + 2], edge='plaster', ends=False)
            for s in (-1, 1):
                q = lambda a, d: tuple(sorted((c + s * a, c + s * d)))
                no = i * 2 + (1 if s < 0 else 2) + si * 6
                apt = f'Kalkūnes iela 12 – {no}'
                P1, P2, P3 = paper[si * 4 + (0 if s < 0 else 3)], paper[si * 4 + (1 if s < 0 else 2)], 'wp1' if s < 0 else 'wp2'
                pw = lambda n, p: (n, p) if s > 0 else (p, n)
                da, db, dk, dr = q(2.2, 3.0), q(4.5, 5.3), q(2.3, 3.1), q(4.75, 5.55)
                b.wall('x', .15, .2, *q(.1, 8.05), f, ce, Side(P2, (*q(4.05, 8.4), -1, 99, P1)), Side('wphall', (*q(6.2, 8.4), -1, 99, 'tile'), (*q(0, SW), -1, 99, 'stairpaint')), [(*da, f, f + 2.05), (*db, f, f + 2.05)], edge='plaster', ends=False)
                b.wall('x', 2.0, .1, *q(SW + .16, 8.05), f, ce, Side('wphall', (*q(6.2, 8.4), -1, 99, 'tile')), Side('kitpaint', (*q(4.35, 8.4), -1, 99, P3)), [(*dk, f, f + 2.05), (*dr, f, f + 2.05)], ends=False)
                b.wall('y', c + s * 4.05, .1, -yi, .05, f, ce, *pw(P2, P1), ends=False); b.wall('y', c + s * 4.35, .1, 2.05, yi, f, ce, *pw('kitpaint', P3), ends=False)
                b.wall('y', c + s * 6.15, .1, .25, 1.95, f, ce, *pw('wphall', 'tile'), [(.66, 1.46, f, f + 2.0)], ends=False)
                lo, hi = ('lo', 'hi') if s > 0 else ('hi', 'lo')
                b.door('x', .15, *da, f, f + 2.05, lo, -1, open=70, casing=.2); b.door('x', .15, *db, f, f + 2.05, lo, -1, open=20, casing=.2); b.door('x', 2.0, *dk, f, f + 2.05, hi, 1, open=80, casing=.1); b.door('x', 2.0, *dr, f, f + 2.05, lo, 1, open=70, casing=.1); b.door('y', c + s * 6.15, .66, 1.46, f, f + 2.0, 'lo', -s, open=15, casing=.1)
                b.room('Прихожая', q(SW + .16, 6.1)[0], .25, q(SW + .16, 6.1)[1], 1.95, f, ce, 'linoleum', flat=apt); b.room('Санузел', q(6.2, 8.05)[0], .25, q(6.2, 8.05)[1], 1.95, f, ce, 'tile_floor', flat=apt)
                b.room('Кухня', q(SW + .16, 4.3)[0], 2.05, q(SW + .16, 4.3)[1], yi, f, ce, 'linoleum', flat=apt); b.room('Комната 1', q(4.4, 8.05)[0], 2.05, q(4.4, 8.05)[1], yi, f, ce, 'parquet', flat=apt)
                b.room('Комната 2', q(.1, 4.0)[0], -yi, q(.1, 4.0)[1], .05, f, ce, 'parquet', flat=apt); b.room('Комната 3', q(4.1, 8.05)[0], -yi, q(4.1, 8.05)[1], .05, f, ce, 'parquet', flat=apt)
                X = lambda a: c + s * a
                b.lamp(X(3.6), 1.1, ce, apt, 'bulb', 30, (X(SW + .16), 2.0 - .13, s, 0, f)); b.lamp(X(7.1), 1.1, ce, apt, 'tablet', 25, (X(6.1), 1.6, -s, 0, f)); b.lamp(X(2.9), 3.9, ce, apt, 'tablet', 45, (X(3.3), 2.05, 0, 1, f))
                b.lamp(X(6.2), 3.9, ce, apt, 'shade', 60, (X(5.75), 2.05, 0, 1, f)); b.lamp(X(2.05), -2.8, ce, apt, 'shade', 60, (X(3.2), .05, 0, -1, f)); b.lamp(X(6.1), -2.8, ce, apt, 'shade', 50, (X(5.5), .05, 0, -1, f))
                K.stove(b, X(1.85), 4.9, f); K.basin(b, *q(1.55, 2.1), 3.7, 4.3, f); b.box(*q(3.65, 4.25), 2.2, 2.8, f, f + 1.6, 'enamel'); table(b, *q(3.4, 4.2), 4.2, 5.2, f); chair(b, X(3.1), 4.7, f)
                K.toilet(b, X(7.7), 1.5, f, -s, 0); b.box(*q(7.0, 8.0), .3, .9, f, f + .55, 'enamel'); K.basin(b, *q(6.3, 6.7), 1.6, 1.93, f, .82)
                for x, y in ((X(2.95), yi - .1), (X(6.35), yi - .1)): K.radiator(b, x - .45, x + .45, y - .05, y + .07, f)
                bed(b, *q(6.4, 8.0), 2.2, 4.1, f); K.wall_carpet(b, X(8.05), 2.1, 4.2, f + .8, f + 2.1, -s); table(b, *q(4.5, 5.6), 5.0, 5.6, f)
                sofa(b, *q(.15, 1.0), -4.4, -2.4, f, 'w' if s > 0 else 'e'); K.carpet(b, *q(1.2, 3.1), -4.6, -1.8, f); b.box(*q(3.5, 3.95), -4.6, -1.6, f, f + 1.95, 'furn'); b.box(*q(3.48, 3.5), -3.6, -2.7, f + .75, f + 1.3, 'screen')
                bed(b, *q(6.2, 8.0), -2.3, -.4, f); b.box(*q(4.15, 4.7), -4.8, -3.0, f, f + 2.0, 'furn'); table(b, *q(7.0, 8.0), -5.4, -4.4, f)
    a, c = secs[0] + 8.05, secs[1] - 8.05                                   # the wall between the 2 stair halls
    for f in F:
        b.wall('y', (a + c) / 2, c - a, -yi, yi, f, f + H, Side(paper[3], (.25, 1.95, -1, 99, 'tile'), (2.0, 9, -1, 99, 'wp2')), Side(paper[4], (.25, 1.95, -1, 99, 'tile'), (2.0, 9, -1, 99, 'wp1')), edge='plaster', ends=False)
    b.keep = [(c - SW + .02, .27, c + SW - .02, yi - .02, 8.99) for c in secs]
    b.slabs = [(X0 + T, -yi, xi1, .15, z0_, z1_) for z0_, z1_ in ((3.4, 3.7), (6.2, 6.5), (9.0, 9.2), (TOP, ROOF - .06))] + [(a, .15, c2, yi, z0_, z1_) for a, c2 in ((X0 + T, secs[0] - 1.5), (secs[0] + 1.5, secs[1] - 1.5), (secs[1] + 1.5, xi1)) for z0_, z1_ in ((3.4, 3.7), (6.2, 6.5), (9.0, 9.2))]
    b.rects, b.zones, b.floors = [(X0, -Y, X1, Y, 10.4), (X0, LY, LG + 1.2, -Y, 9.5), (X1, PY[0], PX, PY[1], 9.5)], [(X0, -Y, X1, Y, [3.55, 6.35], .15)], list(F)
    b.extent = (X0 - .5, LY - .5, PX + .5, Y + 2)

    # ================================================================ the substation 14A: silicate brick, a flat roof with a fall
    b = part('SUB', -35.9, -32.1, 1.3, 112.88, 'Kalkūnes iela 14A — трансформаторная подстанция', .16)
    X, Y0, Y1, T, F = 3.95, -3.45, 3.5, .38, .15
    dr = (-1.55, .15, F, 2.45); d2 = (1.3, 2.3, F, 2.3)
    br = Side('brick_white', (-20, 20, -1, .2, 'plinth'))
    b.wall('y', X - T / 2, T, Y0, Y1, -.95, 3.85, 'whitewash', br, [dr], edge='brick_white'); b.wall('y', -X + T / 2, T, Y0, Y1, -.95, 3.85, br, 'whitewash', [d2, (-2.6, -1.6, 2.6, 3.1)], edge='brick_white')
    for y, s in ((Y0 + T / 2, -1), (Y1 - T / 2, 1)): b.wall('x', y, T, -X + T, X - T, -.95, 3.85, *((br, 'whitewash') if s < 0 else ('whitewash', br)), [(1.2, 2.2, 2.7, 3.2), (-2.2, -1.2, 2.7, 3.2)], edge='brick_white', ends=False)
    for y, s in ((Y0 + .06, -1), (Y1 - .06, 1)):
        for a in (1.2, -2.2): [b.box(a, a + 1.0, y - .02, y + .02, 2.72 + .1 * q, 2.77 + .1 * q, 'metal_grey') for q in range(5)]
    b.box(-X + .02, -X + .06, -2.6, -1.6, 2.6, 3.1, 'metal_grey')
    leaf(b, 'y', X - .1, dr[0], (dr[0] + dr[1]) / 2, F, 2.45, 'lo', 1, 'door_sub', 'gate'); leaf(b, 'y', X - .1, (dr[0] + dr[1]) / 2, dr[1], F, 2.45, 'hi', 1, 'door_sub', 'gate'); leaf(b, 'y', -X + .1, *d2, 'lo', -1, 'door_sub'); b.apron('y', dr[0], dr[1], X, 1, F); b.apron('y', d2[0], d2[1], -X, -1, F)
    for dz, sg, m in ((.16, 1, 'felt'), (0, -1, 'concrete')): b.poly([(-X - .15, Y0 - .15, 3.85 + dz), (X + .15, Y0 - .15, 3.85 + dz), (X + .15, Y1 + .15, 4.1 + dz), (-X - .15, Y1 + .15, 4.1 + dz)], m, (0, 0, sg))
    for a, c, n in ((((-X - .15, Y0 - .15, 3.85)), ((X + .15, Y0 - .15, 3.85)), (0, -1, 0)), (((X + .15, Y0 - .15, 3.85)), ((X + .15, Y1 + .15, 4.1)), (1, 0, 0)), (((X + .15, Y1 + .15, 4.1)), ((-X - .15, Y1 + .15, 4.1)), (0, 1, 0)), (((-X - .15, Y1 + .15, 4.1)), ((-X - .15, Y0 - .15, 3.85)), (-1, 0, 0))): b.poly([a, c, (*c[:2], c[2] + .16), (*a[:2], a[2] + .16)], 'slab', n)
    for y, s in ((Y1, 1), (Y1 - T, -1)): b.poly([(-X, y, 3.85), (X, y, 3.85), (X, y, 4.09), (-X, y, 4.09)], 'brick_white' if s > 0 else 'whitewash', (0, s, 0))
    for x, m, k in ((X, 'brick_white', 1), (-X, 'brick_white', -1), (X - T, 'whitewash', -1), (-X + T, 'whitewash', 1)): b.poly([(x, Y0, 3.85), (x, Y1, 3.85), (x, Y1, 4.09)], m, (k, 0, 0))
    b.wall('x', .75, .12, -X + T, X - T, F, 3.85, 'whitewash', 'whitewash', [(1.6, 2.5, F, 2.2)], ends=False, top=False); leaf(b, 'x', .75, 1.6, 2.5, F, 2.2, 'lo', 1, 'door_sub', 'shed')
    rough_floor(b, -X + T, Y0 + T, X - T, .69, F, 'Трансформатор 10/0,4 кВ', 3.8, 'conc_floor'); rough_floor(b, -X + T, .81, X - T, Y1 - T, F, 'РУ-0,4 кВ', 3.8, 'conc_floor')
    b.box(-1.9, .5, -2.4, -.7, F, F + .25, 'concrete'); b.box(-1.7, .3, -2.2, -.9, F + .25, F + 1.6, 'transformer'); [b.box(-1.6 + .2 * i, -1.52 + .2 * i, -2.45 + .0, -2.2, F + .4, F + 1.45, 'transformer') for i in range(9)]; [b.box(-1.6 + .2 * i, -1.52 + .2 * i, -.9, -.65, F + .4, F + 1.45, 'transformer') for i in range(9)]
    b.rod((-1.5, -1.55, F + 1.95), (.1, -1.55, F + 1.95), .2, 'transformer', 14)
    for x in (-1.3, -.7, -.1): b.rod((x, -1.15, F + 1.6), (x, -1.15, F + 1.95), .06, 'porcelain', 10, r1=.03); b.rod((x, -1.15, F + 1.95), (x, .69, F + 2.7), .012, 'copper', 5)
    for i in range(5): b.box(-3.4 + i * .85, -2.6 + i * .85, 2.35, 3.1, F, F + 2.0, 'metal_grey'); b.box(-3.3 + i * .85, -2.7 + i * .85, 2.33, 2.35, F + 1.2, F + 1.75, 'black'); b.rod((-3.0 + i * .85, 2.3, F + .9), (-3.0 + i * .85, 2.35, F + .9), .05, 'pipe_red', 8)
    b.lamp(1.8, -1.4, 3.6, 'Трансформатор', 'bulb', 45, (X - T, .4, -1, 0, F)); b.lamp(0, 1.6, 3.6, 'РУ-0,4 кВ', 'bulb', 45, (-X + T, 2.5, 1, 0, F))
    with b.deco():
        b.box(X, X + .012, .6, .95, 1.5, 1.8, 'bin_yellow'); b.rod((X + .03, -.7, 2.5), (X + .03, -.7, 3.8), .02, 'metal_dark', 6)
    b.rects, b.zones, b.floors = [(-X, Y0, X, Y1, 3.7)], [(-X, Y0, X, Y1, [], .1)], [F]

    # ================================================================ Kalkūnes iela 19: the workshop of red brick, 38 x 11.3 m
    b = part('H19', 171.1, -87, 49.6, 113.17, 'Kalkūnes iela 19 — столярный цех (Tilžni P)', .16)
    X, Y, T, F, C = 18.9, 5.5, .4, .15, 2.95
    yr, zr, ze = .15, 6.0, 3.05
    zt = lambda y: zr - (zr - ze) * abs(y - yr) / 5.6
    WTOP = zt(Y) - .04
    ws = [(-17.2 + 3.72 * i, -15.8 + 3.72 * i) for i in range(10)]
    brick = lambda: Side('brick_old', (-30, 30, -1, .3, 'plinth'))
    inn = lambda: Side('paint_green', (-30, 30, 1.5, 99, 'whitewash'))
    back = [(-17.0, -15.6), (-9.4, -8.0), (-5.6, -4.2), (3.0, 4.4), (6.8, 8.2)]
    bdoor = [(-13.2, -12.2, F, 2.2), (-1.6, 1.2, F, 2.75), (13.6, 16.4, F, 2.75)]
    b.wall('x', Y - T / 2, T, -X, X, -.95, WTOP, inn(), brick(), [(a, c, .95, 2.1) for a, c in ws], edge='brick_old', out=1); b.wall('x', -Y + T / 2, T, -X, X, -.95, WTOP, brick(), inn(), [(a, c, .95, 2.1) for a, c in back] + bdoor, edge='brick_old', out=-1)
    for i, (a, c) in enumerate(ws): b.window('x', Y - T / 2, T, a, c, .95, 2.1, 1, 3 if i % 4 else 2, 'frame_brown', 'glass_dirty', transom=True)
    for a, c in back: b.window('x', -Y + T / 2, T, a, c, .95, 2.1, -1, 3, 'frame_brown', 'glass_dirty', transom=True)
    leaf(b, 'x', -Y + .15, *bdoor[0], 'lo', -1, 'door_brown')
    for g in bdoor[1:]: m = (g[0] + g[1]) / 2; leaf(b, 'x', -Y + .15, g[0], m, F, 2.75, 'lo', -1, 'door_rust', 'gate'); leaf(b, 'x', -Y + .15, m, g[1], F, 2.75, 'hi', -1, 'door_rust', 'gate')
    for g in bdoor: b.apron('x', g[0], g[1], -Y, -1, F)
    for x, s in ((-X + T / 2, -1), (X - T / 2, 1)):
        b.wall('y', x, T, -Y + T, Y - T, -.95, WTOP, *((brick(), inn()) if s < 0 else (inn(), brick())), [(-1.0, .4, .95, 2.1)], edge='brick_old', ends=False, top=False, out=s); b.window('y', x, T, -1.0, .4, .95, 2.1, s, 2, 'frame_brown', 'glass_dirty')
        for a in (-Y, Y - T): b.poly([(x + s * (T / 2 + .002), a, -.95), (x + s * (T / 2 + .002), a + T, -.95), (x + s * (T / 2 + .002), a + T, WTOP), (x + s * (T / 2 + .002), a, WTOP)], 'brick_old', (s, 0, 0))
        gable(b, x, T, [(-Y, zt(-Y) - .03), (yr, zr - .03), (Y, zt(Y) - .03)], WTOP, 'brick_old', 'whitewash', s)
    for y in (-Y - .45, Y + .45): slope(b, -X - .3, X + .3, (y, zt(y)), (yr, zr), 'slate_old')
    b.beam((-X - .3, yr, zr + .06), (X + .3, yr, zr + .06), .3, .05, 'slate_old')
    def dormer(x, s, w=1.35):
        """A dormer of the scan: 3 m wide, its flat roof at 5.25 m."""
        y0, y1 = yr + s * 3.7, yr + s * 1.3
        b.wall('x', y0, .1, x - w, x + w, zt(y0) - .05, 5.1, *(('wood_old', 'wood_old')), [(x - .55, x + .55, zt(y0) + .25, 4.95)], edge='wood_old', top=False); b.window('x', y0, .1, x - .55, x + .55, zt(y0) + .25, 4.95, s, 2, 'frame_brown', 'glass_dirty', sill=False, set_back=.05)
        for d in (-w, w): [b.poly([(x + d + e, y0, zt(y0)), (x + d + e, y0, 5.12), (x + d + e, y1, 5.34)], 'wood_old', (q, 0, 0)) for e, q in ((0, 1 if d > 0 else -1), (-.04 if d > 0 else .04, -1 if d > 0 else 1))]
        for dz, sg, m in ((.05, 1, 'slate_old'), (0, -1, 'wood_old')): b.poly([(x - w - .3, y0 + s * .4, 5.12 + dz), (x + w + .3, y0 + s * .4, 5.12 + dz), (x + w + .3, y1, 5.36 + dz), (x - w - .3, y1, 5.36 + dz)], m, (0, 0, sg))
    dormer(-7.5, 1); dormer(7.5, 1); dormer(-.4, -1)
    for x in (-13.6, -13.0): b.rod((x, -1.2, 5.0), (x, -1.2, 7.6), .1, 'steel_rust', 10)
    xi, yi = X - T, Y - T
    b.box(-xi, xi, -yi, yi, C, C + .12, 'wood_old')
    for x in range(-18, 19, 3): b.beam((x, -yi, C - .12), (x, yi, C - .12), .18, .24, 'wood_brown')
    b.wall('y', -11.4, .25, -yi, yi, 0, C, 'paint_office', inn(), [(-2.4, -1.4, F, 2.15)], ends=False); b.door('y', -11.4, -2.4, -1.4, F, 2.15, 'lo', -1, 'door_brown', 'shed', casing=.25)
    b.wall('y', 10.9, .25, -yi, yi, 0, C, inn(), inn(), [(-3.6, -1.2, F, 2.5)], edge='plaster', ends=False); leaf(b, 'y', 10.9, -3.6, -2.4, F, 2.5, 'lo', 1, 'wood_brown', 'gate'); leaf(b, 'y', 10.9, -2.4, -1.2, F, 2.5, 'hi', 1, 'wood_brown', 'gate')
    b.wall('x', .5, .12, -xi, -11.525, 0, C, 'paint_office', 'paint_office', [(-14.2, -13.3, F, 2.15)], ends=False); b.door('x', .5, -14.2, -13.3, F, 2.15, 'lo', 1, open=70, casing=.12)
    rough_floor(b, -11.275, -yi, 10.775, yi, F, 'Столярный цех', C, 'conc_floor'); rough_floor(b, 11.025, -yi, xi, yi, F, 'Склад досок', C, 'conc_floor'); rough_floor(b, -xi, .56, -11.525, yi, F, 'Контора', C, 'linoleum'); rough_floor(b, -xi, -yi, -11.525, .44, F, 'Раздевалка', C, 'linoleum')
    b.rooms.append(dict(name='Чердак', flat='', rect=[-xi, -yi, xi, yi], z=[C + .12, 5.8], area=350.0))
    for i, x in enumerate((-8.5, -3.6, 1.3, 6.2)):
        for y in (-2.6, 2.6): b.lamp(x, y, C - .02, 'Столярный цех', 'tube', 60, (-11.275, -.9, 1, 0, F) if (i, y) == (0, -2.6) else None)
    for y in (-2.6, 2.6): b.lamp(15, y, C - .02, 'Склад досок', 'tube', 60, (11.025, -.7, 1, 0, F) if y < 0 else None)
    b.lamp(-15, 2.9, C - .02, 'Контора', 'tube', 50, (-13.0, .56, 0, 1, F)); b.lamp(-15, -2.4, C - .02, 'Раздевалка', 'tablet', 45, (-11.95, -yi, 0, 1, F)); b.lamp(0, .15, 5.6, 'Чердак', 'bulb', 40)
    def bench(x, y):
        b.box(x - 1.0, x + 1.0, y - .4, y + .4, F + .78, F + .88, 'wood_pale'); [b.box(x + a - .05, x + a + .05, y + d - .05, y + d + .05, F, F + .78, 'wood_brown') for a in (-.85, .85) for d in (-.3, .3)]; b.box(x - 1.12, x - 1.0, y - .2, y + .2, F + .6, F + .88, 'metal_dark'); b.box(x + .2, x + .8, y - .15, y + .1, F + .88, F + .93, 'chips')
    for x, y in ((-9, 4.2), (-5.4, 4.2), (-1.8, 4.2), (-9, -4.2)): bench(x, y)
    b.box(2.4, 4.6, 1.0, 2.3, F, F + .85, 'pipe_green'); b.rod((3.5, 1.65, F + .7), (3.5, 1.68, F + .7), .32, 'metal', 24); b.box(6.8, 7.7, 2.6, 3.6, F, F + 1.1, 'metal_grey'); b.box(6.95, 7.55, 2.8, 3.4, F + 1.1, F + 2.0, 'pipe_green'); b.box(-3.0, -1.4, -.6, .4, F, F + .9, 'metal_grey'); b.box(-3.6, -.8, -.5, .3, F + .9, F + .95, 'metal'); b.rod((8.8, -4.4, F), (8.8, -4.4, F + 2.1), .45, 'sheet_old', 16); b.rod((8.8, -4.4, F + 2.1), (4.0, -1.0, C - .35), .1, 'sheet_old', 10)
    heap(b, 4.9, 3.0, F, .9, .35, 'chips', seed=51); heap(b, -.6, -1.0, F, .7, .25, 'chips', seed=52)
    rnd = random.Random(9)
    for j, y in enumerate((-4.3, -.2, 1.5, 3.4)):
        for q in range(9): b.box(11.6, 17.9 - rnd.uniform(0, 1.1), y - .55, y + .55, F + .12 + .11 * q, F + .19 + .11 * q, 'wood_pale' if (q + j) % 3 else 'chips')
        for x in (12.2, 16.2): b.box(x - .05, x + .05, y - .6, y + .6, F, F + .12, 'wood_brown')
    table(b, -17.8, -16.3, 3.6, 4.4, F); chair(b, -17.0, 3.2, F, -1); b.box(-17.7, -17.3, 3.7, 4.1, F + .75, F + 1.1, 'screen'); shelf(b, -12.0, -11.6, 1.2, 4.6, F, 2.0, 4, 53); [b.box(-18.4, -17.9, -4.9 + .62 * i, -4.32 + .62 * i, F, F + 1.9, 'metal_grey') for i in range(7)]; b.box(-16.6, -13.0, -4.9, -4.5, F, F + .45, 'wood_brown')
    logs(b, 5.0, -7.6, 0, 5.0, 5, .16, 'x', 'wood_old', 54); logs(b, -6.6, -7.4, 0, 3.6, 4, .15, 'x', 'wood_old', 55)
    b.rects, b.zones, b.floors = [(-X, -Y, X, Y, 3.0)], [(-X, -Y, X, Y, [C + .06], .15)], [F]
    b.slabs = [(-xi, -yi, xi, yi, C, C + .12)]

    # ================================================================ the gate house at the factory: red brick piers, a white wall with a wide window
    b = part('GATE19', 173.5, -60.6, 51.8, 113.62, 'Kalkūnes iela 19 — проходная', .16)
    X0, X1, Y0, Y1, T, F, C = -4.5, 4.4, -2.05, 1.95, .35, .15, 2.9
    win, sd = (-2.9, -.2, 1.15, 2.45), (3.0, 3.9, F, 2.25)
    front = Side('brick_old', (-3.75, 1.75, .25, 3.85, 'plaster_lime'))
    b.wall('x', Y1 - T / 2, T, X0, X1, -.95, 4.45, 'paint_office', front, [win, sd, (2.0, 2.6, 1.3, 2.3)], edge='brick_old', out=1); b.wall('x', Y0 + T / 2, T, X0, X1, -.95, 4.6, 'brick_old', 'paint_office', [(-3.2, -1.8, 1.15, 2.35), (1.6, 2.5, F, 2.2)], edge='brick_old', out=-1)
    for x, s in ((X0 + T / 2, -1), (X1 - T / 2, 1)): b.wall('y', x, T, Y0 + T, Y1 - T, -.95, 4.5, *(('brick_old', 'paint_office') if s < 0 else ('paint_office', 'brick_old')), [(-.7, .5, 1.15, 2.35)], edge='brick_old', ends=False, out=s); b.window('y', x, T, -.7, .5, 1.15, 2.35, s, 2, 'frame_brown')
    for x in (X0, X1):
        for y in (Y0, Y1 - T): b.poly([(x + (.002 if x > 0 else -.002), y, -.95), (x + (.002 if x > 0 else -.002), y + T, -.95), (x + (.002 if x > 0 else -.002), y + T, 4.5), (x + (.002 if x > 0 else -.002), y, 4.5)], 'brick_old', (1 if x > 0 else -1, 0, 0))
    for x in (X0, 1.75): b.box(x, x + .6, Y1, Y1 + .22, -.95, 4.85, 'brick_old')
    b.box(X0 - .05, 2.4, Y1 - .1, Y1 + .12, 3.85, 4.2, 'brick_old')
    b.window('x', Y1 - T / 2, T, *win, 1, 3, 'frame_brown'); b.window('x', Y1 - T / 2, T, 2.0, 2.6, 1.3, 2.3, 1, 1, 'frame_brown'); b.window('x', Y0 + T / 2, T, -3.2, -1.8, 1.15, 2.35, -1, 2, 'frame_brown')
    b.door('x', Y1 - .15, *sd, 'lo', 1, 'door_brown', 'entrance'); b.door('x', Y0 + .15, 1.6, 2.5, F, 2.2, 'lo', -1, 'door_brown', 'entrance'); b.apron('x', 3.0, 3.9, Y1 + .9, 1, F); b.box(2.7, 4.3, Y1, Y1 + .9, -.4, F, 'slab', skip='b'); b.apron('x', 1.6, 2.5, Y0, -1, F)
    for dz, sg, m in ((.05, 1, 'slate_old'), (0, -1, 'wood_old')): b.poly([(2.4, Y1, 2.75 + dz), (4.6, Y1, 2.75 + dz), (4.6, Y1 + 1.15, 2.5 + dz), (2.4, Y1 + 1.15, 2.5 + dz)], m, (0, .2 * sg, sg))
    b.box(X0 + T, X1 - T, Y0 + T, Y1 - T, 4.2, 4.36, 'felt'); b.box(X0 - .06, X1 + .06, Y0 - .06, Y0 + T, 4.6, 4.7, 'slab')
    b.wall('y', 1.3, .12, Y0 + T, Y1 - T, F, C, 'paint_office', 'paint_office', [(-.9, -.1, F, 2.15)], ends=False); b.door('y', 1.3, -.9, -.1, F, 2.15, 'lo', -1, open=70, casing=.12)
    b.room('Вахтёрская', X0 + T, Y0 + T, 1.24, Y1 - T, F, C, 'linoleum'); b.room('Проходная', 1.36, Y0 + T, X1 - T, Y1 - T, F, C, 'conc_floor'); b.lamp(-1.6, 0, C, 'Вахтёрская', 'tube', 50, (1.24, .25, -1, 0, F)); b.lamp(2.7, 0, C, 'Проходная', 'tablet', 40, (1.36, .25, 1, 0, F)); b.lamp(3.4, Y1 + .55, 2.5, 'Вход', 'tablet', 30)
    table(b, -2.7, -.6, .85, 1.5, F); chair(b, -1.6, .5, F, -1); b.box(-2.4, -2.0, 1.0, 1.3, F + .75, F + 1.05, 'screen'); sofa(b, -4.1, -3.3, -1.5, .4, F, 'w'); b.box(.4, 1.0, -1.65, -1.2, F, F + 1.8, 'metal_grey'); b.rod((2.75, -.6, F), (2.75, -.6, F + 1.0), .05, 'metal_grey', 8); [b.rod((2.75, -.6, F + .95), (2.75 + .5 * math.cos(q), -.6 + .5 * math.sin(q), F + .8), .018, 'metal_grey', 6) for q in (0, 2.1, 4.2)]
    b.box(-3.35, -2.95, Y1 + .001, Y1 + .02, 2.75, 3.25, 'bin_yellow'); b.box(.35, .75, Y1 + .001, Y1 + .02, 1.5, 1.95, 'tyre_red')
    b.rects, b.zones, b.floors = [(X0, Y0, X1, Y1, 4.1)], [(X0, Y0, X1, Y1, [], .1)], [F]

    # ================================================================ Kalkūnes iela 17: the brick house with a hipped roof and a cross gable
    b = part('H17', 135.8, -131.8, 48.1, 112.05, 'Kalkūnes iela 17', .62)
    X0, X1, Y0, Y1, T, F, C = -11.2, 10.3, -5.7, 6.0, .45, .6, 3.3
    ze, zr, WTOP = 3.85, 7.3, 3.75
    xi0, xi1, yi0, yi1 = X0 + T, X1 - T, Y0 + T, Y1 - T
    z0, z1 = F + .8, F + 2.3
    sw_ = [(-10.0, -8.9), (-7.4, -6.3), (-4.6, -3.5), (1.2, 2.3), (4.0, 5.1), (7.6, 8.7)]
    nw = [(-9.6, -8.5), (-6.6, -5.5), (5.0, 6.1), (7.9, 9.0)]
    y_ = lambda: Side('brick_yellow', (-30, 30, -1, .5, 'plinth'))
    fd, yd = (-1.4, -.4, F, 2.75), (1.3, 2.3, F, 2.7)
    hole = lambda ws: [(a, c, z0, z1) for a, c in ws]
    b.wall('x', Y1 - T / 2, T, X0, X1, -.95, WTOP, Side('wp1', (-30, 30, -1, F - .01, 'slab'), (-2.7, .6, F, 9, 'wphall'), (.6, 5.6, F, 9, 'wp2')), y_(), hole(sw_) + [fd], edge='brick_yellow', out=1)
    b.wall('x', Y0 + T / 2, T, X0, X1, -.95, WTOP, y_(), Side('kitpaint', (-30, 30, -1, F - .01, 'slab'), (-3.9, 3.0, F, 9, 'wphall')), hole(nw) + [yd], edge='brick_yellow', out=-1)
    for i, (a, c) in enumerate(sw_): b.window('x', Y1 - T / 2, T, a, c, z0, z1, 1, 2, 'frame' if i > 1 else 'frame_teal', transom=True)
    for a, c in nw: b.window('x', Y0 + T / 2, T, a, c, z0, z1, -1, 2, 'frame', transom=True)
    for x, s in ((X0 + T / 2, -1), (X1 - T / 2, 1)):
        w = [(-3.4, -2.3), (2.4, 3.5)]
        b.wall('y', x, T, yi0, yi1, -.95, WTOP, *((y_(), Side('wp1', (-30, 30, -1, F - .01, 'slab'), (-9, .2, F, 9, 'kitpaint'))) if s < 0 else (Side('wp1', (-30, 30, -1, F - .01, 'slab'), (-9, .2, F, 9, 'kitpaint')), y_())), hole(w), edge='brick_yellow', ends=False, out=s)
        for a, c in w: b.window('y', x, T, a, c, z0, z1, s, 2, 'frame_teal' if s < 0 else 'frame', transom=True)
        for a in (Y0, yi1):
            for lo, hi, m in ((-.95, .5, 'plinth'), (.5, WTOP, 'brick_yellow')): b.poly([(x + s * (T / 2 + .002), a, lo), (x + s * (T / 2 + .002), a + T, lo), (x + s * (T / 2 + .002), a + T, hi), (x + s * (T / 2 + .002), a, hi)], m, (s, 0, 0))
    b.hip(X0, X1, Y0, Y1, ze, zr, 'slate_dark', .5, inset=5.6)
    b.poly([(xi0, yi0, C + .25), (xi1, yi0, C + .25), (xi1, yi1, C + .25), (xi0, yi1, C + .25)], 'insul', (0, 0, 1))
    # the cross gable to the yard (scan: ridge 6.5 m at u -0.7) over the porch wing
    gx0, gx1, gy = -3.9, 2.9, -7.0
    gt = lambda x: 6.45 - .8 * abs(x + .5)
    b.wall('x', gy + .15, .3, gx0, gx1, -.95, 3.4, y_(), 'paint_office', [(-1.0, 0, F, 2.7), (-3.2, -2.2, z0, z1), (1.2, 2.2, z0, z1)], edge='brick_yellow', out=-1)
    for a in (-3.2, 1.2): b.window('x', gy + .15, .3, a, a + 1.0, z0, z1, -1, 2)
    for x, s in ((gx0 + .15, -1), (gx1 - .15, 1)): b.wall('y', x, .3, gy + .3, Y0, -.95, 3.4, *((y_(), 'paint_office') if s < 0 else ('paint_office', y_())), edge='brick_yellow', ends=False)
    for y, q, m in ((gy, -1, 'brick_yellow'), (gy + .3, 1, 'whitewash')): b.poly([(gx0, y, 3.4), (gx1, y, 3.4), (gx1, y, gt(gx1)), (-.5, y, 6.45), (gx0, y, gt(gx0))], m, (0, q, 0))
    b.window('x', gy + .06, .1, -1.0, 0, 4.2, 5.2, -1, 2, sill=False, set_back=.0)
    for s in (-1, 1):
        xe = -.5 + s * 3.9
        for dz, sg, m in ((.05, 1, 'slate_dark'), (0, -1, 'wood_old')): b.poly([(-.5, gy - .4, 6.5 + dz), (xe, gy - .4, gt(xe) + .05 + dz), (xe, Y0 - .45, gt(xe) + .05 + dz), (-.5, -.7, 6.5 + dz)], m, (.8 * s * sg, 0, sg))
    b.door('x', gy + .15, -1.0, 0, F, 2.7, 'lo', -1, 'door_brown', 'entrance', open=70); b.box(-1.5, .5, gy - 1.0, gy, -.4, F, 'slab', skip='b'); b.apron('x', -1.5, .5, gy - 1.0, -1, F); b.door('x', Y0 + .2, *yd, 'lo', 1, 'door_brown', 'apt', casing=0)
    b.room('Сени', gx0 + .3, gy + .3, gx1 - .3, Y0, F, 3.2, 'linoleum'); b.lamp(-.5, -6.2, 3.2, 'Сени', 'tablet', 30, (.2, gy + .3, 0, 1, F))
    # the porch to the street: a small roof on posts
    b.box(-2.1, .3, Y1, Y1 + 1.5, -.4, F, 'slab', skip='b'); b.apron('x', -1.7, -.1, Y1 + 1.5, 1, F); [b.box(x - .06, x + .06, Y1 + 1.36, Y1 + 1.48, F, 3.0, 'frame_brown') for x in (-1.95, .15)]
    for dz, sg, m in ((.05, 1, 'slate_dark'), (0, -1, 'wood_old')): b.poly([(-2.3, Y1, 3.45 + dz), (.5, Y1, 3.45 + dz), (.5, Y1 + 1.75, 2.95 + dz), (-2.3, Y1 + 1.75, 2.95 + dz)], m, (0, .3 * sg, sg))
    b.door('x', Y1 - .2, *fd, 'lo', 1, 'door_brown', 'entrance', open=60); b.lamp(-.9, Y1 + .8, 3.05, 'Крыльцо', 'tablet', 30)
    for x, y in ((-6.4, .3), (3.4, .5), (6.6, -.6)): b.chimney_stack(x, y, 6.2, 8.4, .5, .8, 'brick_old')
    # inside: 2 flats of 2 rooms, the hall between them goes through the house
    for si, s in enumerate((-1, 1)):
        far = X0 + T if s < 0 else X1 - T
        hx = -2.65 if s < 0 else .55
        q = lambda a, d: tuple(sorted((a, d)))
        apt = f'Kalkūnes iela 17 – {si + 1}'
        pw = lambda n, p: (n, p) if s > 0 else (p, n)
        P1, P2 = ('wp1', 'wp1') if s < 0 else ('wp2', 'wp1')
        b.wall('y', hx, .2, yi0, yi1, F, C, *pw('wphall', Side(P1, (-9, .2, F, 9, 'wphall'))), [(-1.6, -.7, F, 2.65)], edge='plaster', ends=False); b.door('y', hx, -1.6, -.7, F, 2.65, 'lo' if s > 0 else 'hi', s, 'door_flat', 'apt', casing=.2)
        ex, mx = hx + s * 2.0, hx + s * 5.0
        b.wall('x', .25, .2, *q(hx + s * .1, far), F, C, Side('kitpaint', (*q(hx, ex), F, 9, 'wphall')), P1, [(*q(hx + s * .5, hx + s * 1.3), F, 2.65), (*q(mx + s * .5, mx + s * 1.3), F, 2.65)], edge='plaster', ends=False)
        b.door('x', .25, *q(hx + s * .5, hx + s * 1.3), F, 2.65, 'lo' if s > 0 else 'hi', 1, open=70, casing=.2); b.door('x', .25, *q(mx + s * .5, mx + s * 1.3), F, 2.65, 'hi' if s > 0 else 'lo', 1, open=70, casing=.2)
        b.wall('y', ex, .12, yi0, .15, F, C, *pw('wphall', 'kitpaint'), [(-1.6, -.8, F, 2.6)], ends=False); b.door('y', ex, -1.6, -.8, F, 2.6, 'lo', s, open=80, casing=.12)
        b.wall('x', -2.6, .12, *q(hx + s * .1, ex - s * .06), F, C, 'tile', 'wphall', [(*q(hx + s * .9, hx + s * 1.6), F, 2.6)], ends=False); b.door('x', -2.6, *q(hx + s * .9, hx + s * 1.6), F, 2.6, 'lo', 1, open=15, casing=.12)
        b.wall('y', mx, .12, .35, yi1, F, C, P1, P1, ends=False)
        X = lambda a: hx + s * a
        L = abs(far - hx)
        b.room('Прихожая', q(X(.1), ex)[0], -2.54, q(X(.1), ex - s * .06)[1], .15, F, C, 'linoleum', flat=apt); b.room('Санузел', q(X(.1), ex)[0], yi0, q(X(.1), ex - s * .06)[1], -2.66, F, C, 'tile_floor', flat=apt); b.room('Кухня', *(q(ex + s * .06, far)[0], yi0, q(ex + s * .06, far)[1], .15), F, C, 'linoleum', flat=apt)
        b.room('Комната 1', q(X(.1), mx - s * .06)[0], .35, q(X(.1), mx - s * .06)[1], yi1, F, C, 'parquet', flat=apt); b.room('Комната 2', q(mx + s * .06, far)[0], .35, q(mx + s * .06, far)[1], yi1, F, C, 'parquet', flat=apt)
        b.lamp(X(1.0), -1.2, C, apt, 'bulb', 30, (X(.1), -.5, s, 0, F)); b.lamp(X(1.0), -4.0, C, apt, 'tablet', 25, (X(.6), -2.54, 0, 1, F)); b.lamp((ex + far) / 2, -2.5, C, apt, 'tablet', 45, (ex + s * .06, -.6, s, 0, F)); b.lamp(X(2.5), 3.0, C, apt, 'shade', 60, (X(1.5), .35, 0, 1, F)); b.lamp((mx + far) / 2, 3.0, C, apt, 'shade', 55, (mx + s * 1.5, .35, 0, 1, F))
        K.stove(b, far - s * .4, -.4, F); K.basin(b, *q(far - s * .1, far - s * .7), -1.9, -1.3, F); table(b, *q(ex + s * 2.0, ex + s * 3.0), -4.4, -3.6, F); chair(b, ex + s * 2.5, -3.3, F); b.box(*q(ex + s * .1, ex + s * .7), -5.2, -4.0, F, F + 1.9, 'furn'); K.toilet(b, X(1.6), -4.9, F, 0, 1); b.box(*q(X(.15), X(.8)), -5.2, -3.7, F, F + .55, 'enamel')
        sofa(b, *q(X(.15), X(1.0)), 3.0, 4.9, F, 'w' if s > 0 else 'e'); K.carpet(b, *q(X(1.4), X(3.6)), 2.0, 4.8, F); b.box(*q(mx - s * .1, mx - s * .55), 1.0, 3.6, F, F + 1.95, 'furn'); b.box(*q(X(2.3), X(3.1)), .37, .9, F, C, 'tile')
        bed(b, *q(far - s * .1, far - s * 1.7), 3.6, 5.5, F); b.box(*q(mx + s * .1, mx + s * .65), 1.6, 3.4, F, F + 2.0, 'furn'); K.radiator(b, X(2.5) - .4, X(2.5) + .4, yi1 - .12, yi1 - .03, F)
    b.room('Коридор', -2.55, yi0, .45, yi1, F, C, 'linoleum'); b.lamp(-1.0, -3.0, C, 'Коридор', 'bulb', 30, (.45, -4.6, -1, 0, F)); b.lamp(-1.0, 3.2, C, 'Коридор', 'bulb', 30)
    b.rects, b.zones, b.floors = [(X0, Y0, X1, Y1, 3.8), (gx0, gy, gx1, Y0, 3.4)], [(X0, gy, X1, Y1, [], .12)], [F]
    b.slabs = [(xi0, yi0, xi1, yi1, C, C + .25)]

    # the sheds of house 17 at the street: green boards, the ridge across
    b = part('S17', 136.1, -113.7, 40.1, 112.45, 'Kalkūnes iela 17 — сарай', .11, wood=True)
    X, Y, F, T, xr, zr = 3.8, 2.8, .1, .1, .5, 2.85
    zt = lambda x: zr - .24 * abs(x - xr)
    for y, s in ((-Y + T / 2, -1), (Y - T / 2, 1)):
        ds = [(-2.9, -2.0, F, 1.95), (1.4, 2.3, F, 1.95)] if s < 0 else []
        b.wall('x', y, T, -X, X, -.95, 1.95, 'wood_green', 'wood_green', ds, edge='wood_green', top=False)
        for d, q in ((s * T / 2, s), (-s * T / 2, -s)): b.poly([(-X, y + d, 1.95), (X, y + d, 1.95), (X, y + d, zt(X)), (xr, y + d, zr), (-X, y + d, zt(-X))], 'wood_green', (0, q, 0))
        for d in ds: leaf(b, 'x', y, *d, 'lo', -1, 'wood_old', 'shed'); b.apron('x', d[0], d[1], -Y, -1, F)
    for x in (-X + T / 2, X - T / 2): b.wall('y', x, T, -Y + T, Y - T, -.95, zt(X if x > 0 else -X) - .02, 'wood_green', 'wood_green', edge='wood_green', ends=False)
    b.wall('y', -.4, .1, -Y + T, Y - T, F, zt(-.4) - .02, 'wood_old', 'wood_old', ends=False)
    for s in (-1, 1):
        xe = s * (X + .3)
        for dz, sg, m in ((.05, 1, 'slate_dark'), (0, -1, 'wood_old')): b.poly([(xr, -Y - .3, zr + dz), (xe, -Y - .3, zt(xe) + dz), (xe, Y + .3, zt(xe) + dz), (xr, Y + .3, zr + dz)], m, (.24 * s * sg, 0, sg))
    rough_floor(b, -X + T, -Y + T, -.45, Y - T, F, 'Дровяник', 2.5, 'soil'); rough_floor(b, -.35, -Y + T, X - T, Y - T, F, 'Кладовая', 2.5, 'soil'); b.lamp(-2.2, 0, 2.2, 'Дровяник', 'bulb', 25, (-1.8, -Y + T, 0, 1, F)); b.lamp(1.6, 0, 2.5, 'Кладовая', 'bulb', 25, (2.5, -Y + T, 0, 1, F))
    [logs(b, -3.0 + i * 1.3, 1.9, F, 1.2, 6, .08, 'y', 'wood_pale', 60 + i) for i in range(2)]; shelf(b, 3.2, 3.6, -1.6, 2.2, F, 1.6, 3, 62)
    b.rects, b.zones, b.floors = [(-X, -Y, X, Y, 1.95)], [(-X, -Y, X, Y, [], .12)], [F]

    yards(K, ground)


# ==================================================================================================================== the yards

def yards(K, ground):
    """What stands and lies outside: 3 parts of the quarter without a room (`rects` empty). Their frame is the game frame moved to
    the middle of the yard; their heights are game heights. They do not break."""
    BASE = K.kv_lib.BASE
    LIFT = .05                                                             # the layers on the ground: above the mesh of the ground, whose nodes are 1 and 2 m apart

    def yard(name, x, z, title):
        b = K.new(name, x, z, 0, BASE, title)
        b.yard = True
        return b, (lambda px, pz: ground(px, pz) - BASE)

    def quad(b, p, mat, dz=LIFT, step=1.0, bump=None):
        """A layer over the 4 game points `p` (in turn), on the ground."""
        ox, oz = b.f.cx, b.f.cz
        n = max(1, math.ceil(max(math.dist(p[0], p[1]), math.dist(p[3], p[2])) / step)); m = max(1, math.ceil(max(math.dist(p[0], p[3]), math.dist(p[1], p[2])) / step))
        G = []
        for i in range(n + 1):
            row = []
            for j in range(m + 1):
                s, t = i / n, j / m
                x = (p[0][0] * (1 - s) + p[1][0] * s) * (1 - t) + (p[3][0] * (1 - s) + p[2][0] * s) * t
                z = (p[0][1] * (1 - s) + p[1][1] * s) * (1 - t) + (p[3][1] * (1 - s) + p[2][1] * s) * t
                row.append((x - ox, z - oz, ground(x, z) - BASE + dz + (bump(i, j) if bump else 0)))
            G.append(row)
        for i in range(n):
            for j in range(m): b.poly([G[i][j], G[i + 1][j], G[i + 1][j + 1], G[i][j + 1]], mat, (0, 0, 1), smooth=True)

    def strip(b, pts, w, mat, dz=LIFT):
        """A way of the width `w` over the game points."""
        P = [pts[0]]
        for a, c in zip(pts, pts[1:]):
            k = max(1, round(math.dist(a, c) / 1.2)); P += [(a[0] + (c[0] - a[0]) * i / k, a[1] + (c[1] - a[1]) * i / k) for i in range(1, k + 1)]
        for _ in range(3): P = [P[0]] + [((a[0] + 2 * q[0] + c[0]) / 4, (a[1] + 2 * q[1] + c[1]) / 4) for a, q, c in zip(P, P[1:], P[2:])] + [P[-1]]
        E = []
        for i, q in enumerate(P):
            a, c = P[max(i - 1, 0)], P[min(i + 1, len(P) - 1)]; L = math.dist(a, c); n = (-(c[1] - a[1]) / L * w / 2, (c[0] - a[0]) / L * w / 2)
            E.append(((q[0] + n[0], q[1] + n[1]), (q[0] - n[0], q[1] - n[1])))
        for (a, c), (d, e) in zip(E, E[1:]): quad(b, [a, d, e, c], mat, dz, 1.3)

    def at(b, x, z): return x - b.f.cx, z - b.f.cz

    def curb(b, a, c, gz):
        n = max(1, round(math.dist(a, c) / 1.5))
        for i in range(n):
            p, q = [(a[0] + (c[0] - a[0]) * k / n, a[1] + (c[1] - a[1]) * k / n) for k in (i, i + 1)]
            b.beam((*at(b, *p), gz(*p) + .06), (*at(b, *q), gz(*q) + .06), .15, .3, 'slab')

    def lamp_post(b, x, z, gz, dx, dz):
        """A street lamp of the game (lights.glb), its arm toward (dx, dz)."""
        b.lamp(*at(b, x, z), gz(x, z), 'Фонарь', 'street', 60); b.lamps[-1]['turn'] = math.atan2(dx, dz)
        if not K.kv_lib.GAME: b.rod((*at(b, x, z), gz(x, z)), (*at(b, x, z), gz(x, z) + 7), .08, 'post_conc', 8)

    def tyre(b, x, z, gz, mat, r=.42, flowers=True):
        u, v = at(b, x, z); g = gz(x, z)
        n = 14
        for i in range(n):
            a, c = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            p = lambda t, q, h: (u + q * math.cos(t), v + q * math.sin(t), g + h)
            m = (a + c) / 2; o = (math.cos(m), math.sin(m), 0)
            b.poly([p(a, r, -.05), p(c, r, -.05), p(c, r, .2), p(a, r, .2)], mat, o, smooth=True); b.poly([p(a, r, .2), p(c, r, .2), p(c, r * .62, .24), p(a, r * .62, .24)], mat, (0, 0, 1), smooth=True)
        b.rod((u, v, g), (u, v, g + .17), r * .63, 'soil', 12)
        if flowers:
            rnd = random.Random(x * 7 + z)
            with b.deco():
                for i in range(11):
                    a, q = rnd.uniform(0, 6.28), rnd.uniform(0, r * .5); h = rnd.uniform(.18, .5) + .17; s = .045
                    X, Y = u + q * math.cos(a), v + q * math.sin(a)
                    b.box(X - .008, X + .008, Y - .008, Y + .008, g + .15, g + h, 'ivy'); b.box(X - s, X + s, Y - s, Y + s, g + h, g + h + .05, rnd.choice(('goods1', 'goods1', 'white', 'goods2')))

    def bench(b, x, z, gz, a, mat='bench_red'):
        u, v = at(b, x, z); g = gz(x, z); c, s = math.cos(a), math.sin(a)
        for d in (-.12, .12): b.beam((u - c * .85 - s * d, v - s * .85 + c * d, g + .45), (u + c * .85 - s * d, v + s * .85 + c * d, g + .45), .2, .05, mat)
        for e in (-.65, .65): b.box(u + c * e - .09, u + c * e + .09, v + s * e - .09, v + s * e + .09, g - .1, g + .42, 'slab')

    def net(b, pts, h, mesh, post, gz, step=2.6, ox=0):
        K.fence(b, [at(b, *p) for p in pts], h, mesh, post, step, ground=lambda u, v: gz(u + b.f.cx, v + b.f.cz))

    def hedge(b, pts, gz, h=.65, w=.6):
        rnd = random.Random(pts[0][0])
        for a, c in zip(pts, pts[1:]):
            n = max(1, round(math.dist(a, c) / .8))
            for i in range(n):
                p, q = [(a[0] + (c[0] - a[0]) * k / n, a[1] + (c[1] - a[1]) * k / n) for k in (i, i + 1)]
                b.beam((*at(b, *p), gz(*p) + h / 2), (*at(b, *q), gz(*q) + h / 2), w * rnd.uniform(.85, 1.1), h * rnd.uniform(.9, 1.15), 'ivy')

    # ---------------------------------------------------------------- the farmstead and the parking places
    b, gz = yard('YFARM', 88, -35, 'Хутор Kalkūnes iela 10 — двор')
    quad(b, [(45.6, -21.2), (65.0, -21.2), (65.0, -11.6), (45.6, -11.6)], 'asphalt_lot'); quad(b, [(72.4, -18.4), (122.2, -18.4), (122.2, -11.6), (72.4, -11.6)], 'asphalt_lot')
    # the ways in from the drive, over the kerb of the model of house 16 (its top stands up to 0.4 m above the drive)
    def way(x0, x1, line):
        n = max(1, round((x1 - x0) / 4)); X = [x0 + (x1 - x0) * i / n for i in range(n + 1)]; P = [[(*at(b, x, z), h(x) if callable(h) else h) for z, h in line] for x in X]
        for a, c in zip(P, P[1:]):
            for j in range(len(line) - 1): b.poly([a[j], c[j], c[j + 1], a[j + 1]], 'asphalt_lot', (0, 0, 1), smooth=True)
        for a, k in ((P[0], -1), (P[-1], 1)): b.poly(a + [(a[-1][0], a[-1][1], -1.2), (a[0][0], a[0][1], -1.2)], 'slab', (k, 0, 0))
    lerp = lambda T: (lambda x: next(h + (g - h) * (x - a) / (c - a) for (a, h), (c, g) in zip(T, T[1:]) if x <= c + 1e-6))
    way(50.0, 60.0, [(-15.2, lambda x: gz(x, -15.2) + .055), (-12.1, -.53), (-11.2, -.53), (-9.6, -.94)])
    way(76.4, 121.6, [(-12.6, lambda x: gz(x, -12.6) + .055), (-11.9, lambda x: gz(x, -11.9) + .06), (-10.6, lerp([(76, -.32), (80, -.29), (84, -.275), (92, -.265), (108, -.245), (116, -.28), (124, -.355)]))])
    for a, c in (((45.5, -11.8), (45.5, -21.3)), ((45.5, -21.3), (65.1, -21.3)), ((65.1, -21.3), (65.1, -11.8)), ((72.3, -11.8), (72.3, -18.5)), ((72.3, -18.5), (95.6, -18.5))): curb(b, a, c, gz)
    for s in (-.85, .85): strip(b, [(93.7 + s, -138.2), (92.7 + s, -112), (92.7 + s, -83.5), (93.2 + s, -64), (92.4 + s, -52)], .55, 'track')
    quad(b, [(82.5, -52.6), (97.5, -52.6), (97.8, -40.5), (91.5, -37.5)], 'track'); strip(b, [(94.6, -40), (95.2, -30), (94.6, -21.5)], 2.0, 'track')
    # the garden: rows of dug soil, a part with cabbage
    quad(b, [(107.5, -58.6), (144.2, -57.4), (143.2, -21.6), (107.0, -21.4)], 'soil', .06, .62, bump=lambda i, j: .07 if j % 2 else 0)
    rnd = random.Random(12)
    with b.deco():
        for i in range(11):
            for j in range(5):
                x, z = 109.5 + i * .75, -25.2 + j * .75; u, v = at(b, x, z); g = gz(x, z) + .08; r = rnd.uniform(.14, .22)
                b.rod((u, v, g), (u, v, g + r), r, 'ivy', 7, r1=r * .5)
    # the greenhouse of film on arches (photo: pale green, 1.9 m high)
    cx, cz, a = 58.5, -50.5, math.radians(11.3); L, w = 5.6, 1.9; C, S = math.cos(a), math.sin(a); n = 10
    g = max(gz(cx + e * L * C, cz + e * L * S) for e in (-1, 0, 1)) - .02
    P = lambda l, t: (cx + l * C - w * math.cos(t) * S - b.f.cx, cz + l * S + w * math.cos(t) * C - b.f.cz, g - .1 + 2.05 * math.sin(t))
    for k in range(7):
        for i in range(n):
            t0, t1 = math.pi * i / n, math.pi * (i + 1) / n; l0, l1 = -L + 2 * L * k / 7, -L + 2 * L * (k + 1) / 7
            m = (t0 + t1) / 2; o = (-math.cos(m) * S, math.cos(m) * C, math.sin(m))
            for q in (1, -1): b.poly([P(l0, t0), P(l1, t0), P(l1, t1), P(l0, t1)], 'film', tuple(q * e for e in o), smooth=True)
        with b.deco():
            for i in range(n): b.rod(P(-L + 2 * L * k / 7, math.pi * i / n), P(-L + 2 * L * k / 7, math.pi * (i + 1) / n), .018, 'metal_grey', 5)
    for q in (1, -1): b.poly([P(-L, math.pi * i / n) for i in range(n + 1)], 'film', (-q * C, -q * S, 0))
    quad(b, [(cx - L * C + 1.6 * S, cz - L * S - 1.6 * C), (cx + L * C + 1.6 * S, cz + L * S - 1.6 * C), (cx + L * C - 1.6 * S, cz + L * S + 1.6 * C), (cx - L * C - 1.6 * S, cz - L * S + 1.6 * C)], 'soil')
    # fences: old posts with wire at the parking place, the netting round the garden
    for x, z in ((93.0, -19.6), (90.2, -20.2), (87.4, -20.6), (84.4, -21.0), (110.4, -20.6), (116.5, -20.7), (122.6, -20.8), (128.8, -20.9), (135, -21.0), (141.4, -21.1)):
        u, v = at(b, x, z); g = gz(x, z); b.box(u - .07, u + .07, v - .07, v + .07, g - .3, g + 1.25, 'wood_old')
    for A in ([(93.0, -19.6), (90.2, -20.2), (87.4, -20.6), (84.4, -21.0)], [(110.4, -20.6), (116.5, -20.7), (122.6, -20.8), (128.8, -20.9), (135, -21.0), (141.4, -21.1)]):
        for p, q in zip(A, A[1:]):
            for h in (.5, 1.05): b.rod((*at(b, *p), gz(*p) + h), (*at(b, *q), gz(*q) + h), .004, 'steel_rust', 4, caps=False)
    net(b, [(144.6, -21.4), (145.4, -57.8), (125.0, -59.4), (107.2, -60.2)], 1.3, 'mesh', 'steel_rust', gz)
    # a dung heap at the garden (photo), a well, the dog house, the washing line, the lamp posts, the tyres with flowers, the bench
    K_heap = [(118.0, -62.0, 2.6, .9, 71), (120.8, -61.4, 1.9, .7, 72)]
    for x, z, r, h, s in K_heap:
        u, v = at(b, x, z); g = gz(x, z); rnd = random.Random(s); m = 12
        R = [(u + r * rnd.uniform(.8, 1.15) * math.cos(6.283 * i / m), v + r * rnd.uniform(.8, 1.15) * math.sin(6.283 * i / m), g - .15) for i in range(m)]; M = [(u + (p[0] - u) * .5, v + (p[1] - v) * .5, g + h * rnd.uniform(.6, .9)) for p in R]
        for i in range(m): j = (i + 1) % m; o = (R[i][0] - u, R[i][1] - v, r); b.poly([R[i], R[j], M[j], M[i]][:3], 'manure', o, smooth=True); b.poly([R[i], M[j], M[i]], 'manure', o, smooth=True); b.poly([M[i], M[j], (u, v, g + h)], 'manure', (0, 0, 1), smooth=True)
    x, z = 86.2, -48.6; u, v = at(b, x, z); g = gz(x, z); b.rod((u, v, g - .3), (u, v, g + .85), .55, 'concrete', 18, caps=False); b.rod((u, v, g + .8), (u, v, g + .86), .58, 'wood_old', 18); [b.box(u + d - .05, u + d + .05, v - .05, v + .05, g, g + 1.9, 'wood_old') for d in (-.65, .65)]; b.rod((u - .7, v, g + 1.45), (u + .75, v, g + 1.45), .07, 'wood_pale', 8)
    for s in (-1, 1): b.poly([(u - .85, v, g + 2.25), (u + .85, v, g + 2.25), (u + .85, v + s * .8, g + 1.75), (u - .85, v + s * .8, g + 1.75)], 'slate_old', (0, s * .5, 1)); b.poly([(u - .85, v, g + 2.22), (u + .85, v, g + 2.22), (u + .85, v + s * .8, g + 1.72), (u - .85, v + s * .8, g + 1.72)], 'wood_old', (0, -s * .5, -1))
    x, z = 90.6, -56.5; u, v = at(b, x, z); g = gz(x, z); b.box(u - .4, u + .4, v - .5, v + .5, g, g + .6, 'wood_brown'); [b.poly([(u, v - .6, g + .9), (u, v + .6, g + .9), (u + s * .55, v + .6, g + .55), (u + s * .55, v - .6, g + .55)], 'slate_dark', (s, 0, 1)) for s in (-1, 1)]; b.box(u - .16, u + .16, v + .5, v + .51, g + .05, g + .45, 'black')
    for p in ((84.6, -66.6), (90.0, -66.0)): u, v = at(b, *p); g = gz(*p); b.rod((u, v, g - .3), (u, v, g + 2.0), .04, 'steel_rust', 8); b.beam((u, v - .5, g + 1.95), (u, v + .5, g + 1.95), .04, .04, 'steel_rust')
    with b.deco():
        for d in (-.4, 0, .4): b.rod((84.6 - b.f.cx, -66.6 - b.f.cz + d, gz(84.6, -66.6) + 1.97), (90.0 - b.f.cx, -66.0 - b.f.cz + d, gz(90, -66) + 1.97), .004, 'black', 4)
        for i, m in enumerate(('white', 'goods4', 'white', 'goods1', 'white')): u, v = at(b, 85.3 + i * .85, -66.5 + i * .09); g = gz(87, -66.3); b.box(u, u + .6, v - .005, v + .005, g + 1.2, g + 1.95, m)
    lamp_post(b, 66.6, -12.7, gz, .2, 1); lamp_post(b, 124.4, -13.0, gz, -.2, 1)
    tyre(b, 67.9, -13.6, gz, 'tyre_red', .5); tyre(b, 68.9, -13.0, gz, 'tyre_white', .4); tyre(b, 70.2, -13.4, gz, 'tyre_white', .4); tyre(b, 70.7, -16.4, gz, 'rubber', .36, False); bench(b, 68.6, -15.2, gz, .1)
    b.near = 5

    # ---------------------------------------------------------------- house 12, the playground, the gas store, the substation
    b, gz = yard('Y12', 2, -72, 'Двор домов 12 и 14')
    from kv_lib import Frame
    f12 = Frame(14.5, -92.3, 140, 0)
    w12 = lambda u, v: f12.game(u, v)
    for c in (-8.85, 7.85):
        quad(b, [w12(c - 1.6, 7.7), w12(c + 1.6, 7.7), w12(c + 1.9, 15.6), w12(c - 1.9, 15.6)], 'asphalt_lot')
        for s in (-1, 1): hedge(b, [w12(c + s * 2.5, 8.6), w12(c + s * 2.9, 15.0)], gz)
        hedge(b, [w12(c - 6.4, 15.6), w12(c - 2.9, 15.0)], gz); hedge(b, [w12(c + 2.9, 15.0), w12(c + 5.6, 15.6)], gz)
    x, z = w12(-1.0, 15.8); lamp_post(b, x, z, gz, *(w12(-1, 17)[i] - w12(-1, 16)[i] for i in (0, 1)))
    # the store of the liquid gas: concrete posts with netting, red steel gates, 4 housings of the regulators, the fill pipes
    A, B, C_, D = (10.9, -66.6), (19.2, -70.4), (24.6, -60.0), (16.6, -55.4)
    net(b, [(13.0, -67.55), A, D, C_, B, (16.6, -69.2)], 1.45, 'mesh', 'post_conc', gz)
    p, q = (13.0, -67.55), (16.6, -69.2)
    for e in (p, q): u, v = at(b, *e); b.box(u - .08, u + .08, v - .08, v + .08, gz(*e) - .3, gz(*e) + 1.6, 'gate_red')
    for a0, a1 in ((.02, .49), (.51, .98)):
        s, e = [(p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k) for k in (a0, a1)]; us, ue = at(b, *s), at(b, *e); g = gz(14.8, -68.4)
        for n_ in (1, -1): b.poly([(*us, g + .1), (*ue, g + .1), (*ue, g + .75), (*us, g + .75)], 'gate_red', (n_ * (q[1] - p[1]), -n_ * (q[0] - p[0]), 0))
        for h in (.1, .75, 1.45): b.rod((*us, g + h), (*ue, g + h), .02, 'gate_red', 6)
        for k in range(8): m = [us[i] + (ue[i] - us[i]) * k / 7 for i in (0, 1)]; b.rod((*m, g + .75), (*m, g + 1.45), .008, 'gate_red', 4)
    for i, (x, z) in enumerate(((14.6, -63.6), (17.0, -64.7), (19.6, -62.2), (17.4, -59.6))):
        u, v = at(b, x, z); g = gz(x, z)
        [b.box(u + a - .03, u + a + .03, v + c - .03, v + c + .03, g - .1, g + .35, 'steel_rust') for a in (-.35, .35) for c in (-.25, .25)]; b.box(u - .45, u + .45, v - .35, v + .35, g + .35, g + 1.05, 'board_white')
        for s, e in (((-.5, -.4), (.5, -.4)), ((.5, -.4), (.5, .4)), ((.5, .4), (-.5, .4)), ((-.5, .4), (-.5, -.4))): b.poly([(u + s[0], v + s[1], g + 1.05), (u + e[0], v + e[1], g + 1.05), (u, v, g + 1.3)], 'board_white', (s[0] + e[0], s[1] + e[1], .8))
        b.rod((u + .6, v, g - .1), (u + .6, v, g + .6), .04, 'pipe_red' if i % 2 else 'pipe_blue', 8); b.rod((u + .6, v, g + .6), (u + .45, v, g + .6), .04, 'metal_grey', 8); b.rod((u, v + .7, g - .1), (u, v + .7, g + .25), .32, 'concrete', 14)
    u, v = at(b, 14.1, -68.15); b.box(u - .25, u + .25, v - .06, v - .04, gz(14.1, -68.2) + .9, gz(14.1, -68.2) + 1.2, 'tyre_red')
    # the playground behind house 14: the frame of logs with a yellow slide, a swing, the sand box, benches, the frame for the carpets
    x, z = 10.6, -45.0; u, v = at(b, x, z); g = gz(x, z)
    for a in (-.9, .9):
        for s in (-1, 1): b.rod((u + s * 1.15, v + a, g - .2), (u + s * .12, v + a, g + 2.5), .07, 'wood_brown', 8)
        b.rod((u - .85, v + a, g + .7), (u + .85, v + a, g + .7), .05, 'wood_brown', 7)
    b.rod((u, v - 1.0, g + 2.45), (u, v + 1.0, g + 2.45), .07, 'wood_brown', 8); b.box(u - .6, u + .6, v - .9, v + .9, g + 1.2, g + 1.27, 'wood_brown')
    for h in (.35, .75): b.rod((u + 1.0 - h * .42, v - .9, g + h), (u + 1.0 - h * .42, v + .9, g + h), .035, 'wood_brown', 6)
    N = 8
    for i in range(N):
        t0, t1 = i / N, (i + 1) / N; Z = lambda t: g + .22 + 1.05 * (1 - t) ** 1.25 + .0; X = lambda t: u - .6 - 2.5 * t
        for q_, n_ in ((0, (0, 0, 1)), (-.03, (0, 0, -1))): b.poly([(X(t0), v - .25, Z(t0) + q_), (X(t1), v - .25, Z(t1) + q_), (X(t1), v + .25, Z(t1) + q_), (X(t0), v + .25, Z(t0) + q_)], 'slide', n_, smooth=True)
        for s in (-1, 1): [b.poly([(X(t0), v + s * .25, Z(t0) - .03), (X(t1), v + s * .25, Z(t1) - .03), (X(t1), v + s * .25, Z(t1) + .16), (X(t0), v + s * .25, Z(t0) + .16)], 'slide', (0, n_, 0)) for n_ in (1, -1)]
    x, z = 11.4, -36.0; u, v = at(b, x, z); g = gz(x, z)
    for a in (-1.6, 1.6): [b.rod((u + a, v + s * .9, g - .2), (u + a, v, g + 2.2), .035, 'pipe_blue', 8) for s in (-1, 1)]
    b.rod((u - 1.7, v, g + 2.2), (u + 1.7, v, g + 2.2), .04, 'pipe_blue', 8)
    for a in (-.75, .75): [b.rod((u + a + s * .2, v, g + 2.2), (u + a + s * .2, v, g + .5), .006, 'metal_dark', 4) for s in (-1, 1)]; b.box(u + a - .24, u + a + .24, v - .1, v + .1, g + .46, g + .5, 'bench_red')
    x, z = 14.6, -50.0; u, v = at(b, x, z); g = gz(x, z); [b.box(*r, g - .15, g + .28, 'wood_pale') for r in ((u - 1.3, u + 1.3, v - 1.3, v - 1.2), (u - 1.3, u + 1.3, v + 1.2, v + 1.3), (u - 1.3, u - 1.2, v - 1.2, v + 1.2), (u + 1.2, u + 1.3, v - 1.2, v + 1.2))]; b.poly([(u - 1.2, v - 1.2, g + .14), (u + 1.2, v - 1.2, g + .14), (u + 1.2, v + 1.2, g + .14), (u - 1.2, v + 1.2, g + .14)], 'sand', (0, 0, 1))
    quad(b, [(8.6, -47.5), (12.8, -47.5), (12.8, -42.0), (8.6, -42.0)], 'track')
    for x, z, a in ((13.9, -42.6, 1.5), (8.6, -39.0, 1.6), (16.8, -52.6, .5)): bench(b, x, z, gz, a)
    for x0, z0, x1, z1 in ((14.8, -53.6, 16.8, -52.4), (-36.4, -13.6, -32.4, -13.6)):                                   # a carpet frame, the frame at house 16 (photo)
        for e in ((x0, z0), (x1, z1)): b.rod((*at(b, *e), gz(*e) - .3), (*at(b, *e), gz(*e) + 1.75), .04, 'steel_rust', 8)
        b.rod((*at(b, x0, z0), gz(x0, z0) + 1.75), (*at(b, x1, z1), gz(x1, z1) + 1.75), .04, 'steel_rust', 8)
    # the containers at the end of the parking place of house 14, the heap of red bricks and the slab at the substation
    for i, m in enumerate(('bin_blue', 'bin_blue', 'bin_yellow', 'bin_blue', 'bin_blue')):
        x, z = -34.6 + i * 1.5, -57.4; u, v = at(b, x, z); g = gz(x, z)
        b.box(u - .62, u + .62, v - .5, v + .5, g + .18, g + 1.15, m); b.box(u - .66, u + .66, v - .55, v + .54, g + 1.15, g + 1.25, m); b.box(u - .6, u + .6, v + .5, v + .54, g + 1.0, g + 1.06, 'metal_dark'); [b.rod((u + a, v + c - .03, g + .09), (u + a, v + c + .03, g + .09), .09, 'rubber', 8) for a in (-.5, .5) for c in (-.4, .4)]
    quad(b, [(-35.6, -58.4), (-27.6, -58.4), (-27.6, -56.2), (-35.6, -56.2)], 'asphalt_lot')
    x, z = -39.5, -24.6; u, v = at(b, x, z); g = gz(x, z)
    for j in range(5):
        for i in range(20 - j): b.box(u - 2.6 + i * .26 + (.13 if j % 2 else 0), u - 2.6 + i * .26 + .25 + (.13 if j % 2 else 0), v - .3, v + .3 - .06 * (i % 3 == 0), g + j * .13, g + j * .13 + .12, 'brick_red')
    b.box(u + 3.2, u + 5.2, v - .5, v + .1, g - .02, g + .16, 'slab')
    x, z = -31.4, -46.6; u, v = at(b, x, z); g = gz(x, z); b.box(u - .11, u + .11, v - .11, v + .11, g - .4, g + 8.2, 'post_conc'); b.beam((u - .5, v, g + 7.8), (u + .5, v, g + 7.8), .06, .06, 'steel_rust'); [b.rod((u + a, v, g + 7.83), (u + a, v, g + 7.98), .04, 'porcelain', 8) for a in (-.45, 0, .45)]
    b.near = 0

    # ---------------------------------------------------------------- the street side: house 17, the workshop 19 with its fence, the gate of the factory
    b, gz = yard('YSTREET', 158, -82, 'Kalkūnes iela — двор столярного цеха')
    f19, g19 = Frame(171.1, -87, 49.6, 0), Frame(173.5, -60.6, 51.8, 0)
    w = f19.game
    quad(b, [w(-20.6, 6.0), w(14.2, 6.0), w(14.2, 13.6), w(-20.6, 13.6)], 'asphalt_lot')
    net(b, [w(-21.0, 5.6), w(-21.0, 14.0), w(14.6, 14.0)], 1.7, 'mesh', 'steel_rust', gz, 2.9)
    for a, c in ((w(-21.0, 14.0), w(14.6, 14.0)),):
        for h in (.85, 1.68): n = 12; [b.rod((*at(b, *[a[i] + (c[i] - a[i]) * k / n for i in (0, 1)]), gz(*[a[i] + (c[i] - a[i]) * k / n for i in (0, 1)]) + h), (*at(b, *[a[i] + (c[i] - a[i]) * (k + 1) / n for i in (0, 1)]), gz(*[a[i] + (c[i] - a[i]) * (k + 1) / n for i in (0, 1)]) + h), .025, 'steel_rust', 6) for k in range(n)]
    # the parking place at the north end with a heap of rubble
    quad(b, [w(-33.0, 5.0), w(-21.6, 5.0), w(-21.6, 15.5), w(-33.0, 15.5)], 'asphalt_lot')
    rnd = random.Random(5)
    for i in range(26):
        x, z = w(-22.6 - rnd.uniform(0, 5), 3.6 + rnd.uniform(-1.2, 1.2)); u, v = at(b, x, z); g = gz(x, z); s = rnd.uniform(.1, .32); b.box(u - s, u + s, v - s * .7, v + s * .7, g - .05, g + rnd.uniform(.1, .5), rnd.choice(('brick_red', 'concrete', 'brick_old', 'wood_old')))
    # the gate of the factory: white steel leaves with a pattern, then the concrete fence along the street
    p0, p1 = g19.game(5.2, .6), g19.game(11.4, .6)
    for e in (p0, p1): u, v = at(b, *e); b.box(u - .2, u + .2, v - .2, v + .2, gz(*e) - .4, gz(*e) + 2.1, 'brick_old')
    for k0, k1, turn in ((.05, .49, -100), (.95, .51, 78)):               # the leaves stand open into the yard: each one turned about its post
        s, e = [[p0[i] + (p1[i] - p0[i]) * k for i in (0, 1)] for k in (k0, k1)]; q = math.radians(turn); d = (e[0] - s[0], e[1] - s[1]); e = [s[0] + d[0] * math.cos(q) - d[1] * math.sin(q), s[1] + d[0] * math.sin(q) + d[1] * math.cos(q)]
        us, ue = at(b, *s), at(b, *e); g = gz(*s); nn = ((ue[1] - us[1]), -(ue[0] - us[0]), 0)
        for h in (.15, .95, 1.75): b.rod((*us, g + h), (*ue, g + h), .025, 'gate_white', 6)
        for k in range(10): m = [us[i] + (ue[i] - us[i]) * k / 9 for i in (0, 1)]; b.rod((*m, g + .15), (*m, g + 1.75 + .15 * math.sin(math.pi * k / 9)), .014, 'gate_white', 5)
        for h0, h1 in ((.95, 1.75), (1.75, .95)): b.rod((*us, g + h0), (*ue, g + h1), .014, 'gate_white', 5)
        for q_ in (1, -1): b.col.add(b.f, [(*us, g), (*ue, g), (*ue, g + 1.8), (*us, g + 1.8)], 'col', tuple(q_ * c for c in nn))
    fence_ = [g19.game(11.9, .6), g19.game(24.0, .4)]
    a, c = fence_; n = 6
    for k in range(n):
        s, e = [[a[i] + (c[i] - a[i]) * j / n for i in (0, 1)] for j in (k, k + 1)]; g = min(gz(*s), gz(*e)); b.beam((*at(b, *s), g + .85), (*at(b, *e), g + .85), .12, 1.9, 'panel_grey'); u, v = at(b, *s); b.box(u - .1, u + .1, v - .1, v + .1, g - .3, g + 2.0, 'post_conc')
        with b.deco():
            for r_ in range(1, 4): b.beam((*at(b, *s), g + .3 + r_ * .4), (*at(b, *e), g + .3 + r_ * .4), .16, .1, 'panel_grey')
    # the sign of the workshop on the lawn at the junction (photo)
    x, z = 156.4, -53.8; dx, dz = .66, .75; g = gz(x, z)
    for s in (-1, 1): u, v = at(b, x + dx * s * 1.1, z + dz * s * 1.1); b.box(u - .03, u + .03, v - .03, v + .03, g - .3, g + 1.75, 'metal_grey')
    e0, e1 = at(b, x - dx * 1.25, z - dz * 1.25), at(b, x + dx * 1.25, z + dz * 1.25)
    b.beam((*e0, g + 1.3), (*e1, g + 1.3), .04, .8, 'board_white')
    b.signs = [('TILŽŅI P', x, z, g + 1.5, .24, 'goods3', dx, dz), ('KOKAPSTRĀDES CEHS', x, z, g + 1.16, .2, 'black', dx, dz)]
    # the bus stop at house 11, the green shed fence of house 17, a well
    x, z = 72.2, -157.6; u, v = at(b, x, z); g = gz(x, z); b.rod((u, v, g - .3), (u, v, g + 2.7), .03, 'metal_grey', 8); b.box(u - .25, u + .25, v - .02, v + .02, g + 1.75, g + 2.65, 'sign_blue'); [b.box(u - .17, u + .17, v + s * .021 - .001, v + s * .021 + .001, g + 2.2, g + 2.5, 'board_white') for s in (-1, 1)]
    f17 = Frame(135.8, -131.8, 48.1, 0).game
    A = [f17(-14, 11.0), f17(-4.0, 11.2)]; B_ = [f17(1.5, 11.2), f17(14.0, 11.0)]
    for a, c in (A, B_):
        n = max(1, round(math.dist(a, c) / .16))
        with b.deco():
            for k in range(n): x, z = [a[i] + (c[i] - a[i]) * (k + .5) / n for i in (0, 1)]; u, v = at(b, x, z); g = gz(x, z); b.box(u - .045, u + .045, v - .045, v + .045, g + .1, g + 1.15 + .04 * (k % 2), 'wood_old')
            for h in (.35, .9): b.beam((*at(b, *a), gz(*a) + h), (*at(b, *c), gz(*c) + h), .05, .08, 'wood_old')
        nn = (c[1] - a[1], -(c[0] - a[0]), 0)
        for q_ in (1, -1): b.col.add(b.f, [(*at(b, *a), gz(*a)), (*at(b, *c), gz(*c)), (*at(b, *c), gz(*c) + 1.2), (*at(b, *a), gz(*a) + 1.2)], 'col', tuple(q_ * e for e in nn))
    strip(b, [f17(-.9, 8.4), f17(-1.2, 14.5)], 1.5, 'track'); strip(b, [f17(-.5, -8.6), f17(-1.5, -12), f17(-13, -10), f17(-15.5, 12)], 2.2, 'track')
    b.near = 5
