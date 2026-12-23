"""The furniture of the detailed houses: the catalogue and the placement of build_furniture.py (`furnish`) with the
pieces of a Latvian village house of 2011 that kept its Soviet things (AGENTS.md, detail layer).

`setup(k, tex)` adds the pieces to the catalogue of the loaded build_furniture module; `furnish(...)` furnishes one room
of a plan. Styles of a house: `soviet` (wall unit, carpet on the wall, tube TV), `mixed` (a PC with a tube monitor, a
calendar of 2011), `granny` (brick stove, iron bed, buffet, sewing machine, runners).
"""
import math
import os
import random
import zlib

import bpy
import numpy as np

F = None            # the module build_furniture.py of the loaded build_k16.py
k = None
tex = None
MODELS = {}         # Poly Haven model -> (vertices (a, d, z), triangles, uvs, normals), decimated

STYLES = (('soviet', 0.60), ('mixed', 0.25), ('granny', 0.15))
WOOD = {'soviet': ('#6b3d20', '#7a4826', '#5a3320'), 'mixed': ('#8a5c34', '#6b3d20', '#9c7446'), 'granny': ('#5a3a22', '#704a2c', '#4c2f1c')}
FABRIC = ('#8a4b2a', '#6b5a3a', '#7a2f2a', '#4a5a4a', '#8c6a35', '#5b4a63')
BEDDING = ('#b8a98c', '#8f9aa6', '#a87a6a', '#9aa184', '#c2b59a')
FRONTS = ('#e6dcc0', '#d8dfd6', '#dcd3bd', '#c8d4d6')


def h01(*parts):
    return zlib.crc32(':'.join(str(p) for p in parts).encode()) / 2 ** 32


def style_of(bid):
    h, acc = h01(bid, 'style'), 0.0
    for name, w in STYLES:
        acc += w
        if h < acc:
            return name
    return STYLES[-1][0]


def setup(k16, tex_mod):
    global F, k, tex
    k, tex, F = k16, tex_mod, k16.FURN
    F.plan_list = lambda room: list(room.pieces)
    F.Way.flood = staticmethod(_flood)
    branch, plan, furnish_, nodes = F.BRANCH, F._plan, F.furnish, [0]

    def bounded(*a):            # a room with too many places: after 200 steps the search looks at two places of each piece only
        nodes[0] += 1
        F.BRANCH = branch if nodes[0] < 200 else 2
        return plan(*a)

    def furnish_room(*a):
        nodes[0], F.BRANCH = 0, branch
        return furnish_(*a)
    F._plan, F.furnish = bounded, furnish_room
    F.MUST = tuple(F.MUST) + ('iron_bed', 'brick_stove')
    P = F.PIECES
    P['iron_bed'] = dict(options=[(0.92, 2.02, 'single')], ext=lambda p: [(0, p.w, 0, p.dep, 0, 1.05)], cols=lambda p: [(0, p.w, 0, p.dep, 0, 0.52)],
                         colmat='furn_metal', front_rects=F._bed_front, cost=F._bed_cost, build=_iron_bed, face_ok=lambda r, f, c: not F._windows_on(r, f))
    P['brick_stove'] = dict(options=lambda r, c: [(1.30, 0.75, 'cook'), (0.95, 0.70, 'heat')] if r.kind == 'kitchen' else [(0.95, 0.70, 'heat'), (0.75, 0.60, 'heat')],
                            ext=lambda p: [(0, p.w, 0, p.dep, 0, p.room.hc)], cols=_stove_cols, colmat='dt_in_whitewash', front=0.45,
                            cost=lambda r, p, c: F._corner(p) + (3.0 if F._windows_on(r, p.face) else 0.0) + (2.0 if _outer(r, p) else 0.0), build=_brick_stove)
    P['buffet'] = dict(options=[(1.10, 0.50, None), (0.85, 0.50, None)], ext=F._whole(1.95), cols=lambda p: [(0, p.w, 0, 0.48, 0, 0.88), (0, p.w, 0, 0.30, 0.88, 1.95)],
                       colmat='furn_veneer', front=0.45, cost=lambda r, p, c: F._corner(p), build=_buffet)
    P['gas'] = dict(options=[(0.34, 0.34, None)], ext=F._whole(1.02), cols=lambda p: [(0.03, 0.31, 0.03, 0.31, 0, 0.95)], colmat='furn_metal',
                    cost=_near_run, build=_gas)
    P['sewing'] = dict(options=[(0.86, 0.46, None)], ext=F._whole(1.10), cols=lambda p: [(0, p.w, 0, 0.44, 0, 0.76)], colmat='furn_veneer', front=0.50,
                       cost=lambda r, p, c: 0.0 if F._under_window(r, p) else 0.6, build=_sewing)
    P['pc_desk'] = dict(P['desk'], ext=lambda p: F._desk_ext(p) + [(0.25, 0.75, 0.04, 0.55, 0.75, 1.20)], build=_pc_desk)
    P['rack'] = dict(options=[(1.80, 0.42, None), (1.20, 0.42, None), (0.90, 0.42, None)], ext=F._whole(1.95), cols=lambda p: [(0, p.w, 0, 0.40, 0, 1.90)],
                     colmat='furn_metal', front=0.70, cost=lambda r, p, c: F._corner(p), build=_rack)
    P['bench_work'] = dict(options=[(2.00, 0.70, None), (1.40, 0.70, None)], ext=F._whole(1.20), cols=lambda p: [(0, p.w, 0, 0.68, 0, 0.86)],
                           colmat='furn_veneer', front=0.70, cost=lambda r, p, c: 0.0 if F._under_window(r, p) else 0.5, build=_bench_work)
    P['chairs'] = dict(options=[(1.55, 0.50, 3), (1.03, 0.50, 2)], ext=F._whole(0.90), cols=lambda p: [(0, p.w, 0, 0.46, 0, 0.46)], colmat='furn_veneer',
                       cost=lambda r, p, c: 0.0, build=_chairs)
    P['barrels'] = dict(options=[(1.90, 0.66, 3), (1.28, 0.66, 2)], ext=F._whole(0.92), cols=lambda p: [(0, p.w, 0, 0.62, 0, 0.88)], colmat='furn_metal',
                        cost=lambda r, p, c: F._corner(p), build=_barrels)
    P['tyres'] = dict(options=[(1.45, 0.72, 2), (0.72, 0.72, 1)], ext=F._whole(1.0), cols=lambda p: [(0, p.w, 0, 0.70, 0, 0.80)], colmat='furn_dark',
                      cost=lambda r, p, c: F._corner(p), build=_tyres)
    P['crates'] = dict(options=[(1.70, 0.62, None), (1.10, 0.62, None)], ext=F._whole(1.45), cols=lambda p: [(0, p.w, 0, 0.60, 0, 1.35)], colmat='furn_veneer',
                       cost=lambda r, p, c: 0.0, build=_crates)
    P['lathe'] = dict(options=[(2.10, 0.80, None)], ext=F._whole(1.45), cols=lambda p: [(0, p.w, 0, 0.75, 0, 1.10)], colmat='furn_metal', front=0.80,
                      cost=lambda r, p, c: 0.0, build=_lathe)
    for n in ('barrels', 'tyres', 'crates', 'lathe', 'iron_bed', 'brick_stove', 'buffet', 'gas', 'sewing', 'pc_desk', 'rack', 'bench_work', 'chairs'):
        F.BUILD[n] = P[n]['build']
    F.BUILD['tv_stand'] = _tv_stand


def _flood(free, seed):
    """`Way.flood` of build_furniture.py by whole runs of free cells: a hall of 40 m has some hundred steps of one cell."""
    runs = []
    for a in (free, free.T):
        ids = np.cumsum(~np.pad(a, ((0, 0), (0, 1)))).reshape(a.shape[0], -1)[:, :-1]       # each run of free cells has one number
        runs.append((ids, int(ids.max()) + 1))
    r = np.zeros_like(free)
    r[seed] = True
    if not free[seed]:          # the seed stands in the way: the neighbours start
        i, j = seed
        r[max(0, i - 1):i + 2, j] = r[i, max(0, j - 1):j + 2] = True
        r &= free
    n = 1
    while True:
        for k, (ids, size) in enumerate(runs):
            m = r.T if k else r
            hit = np.zeros(size, bool)
            hit[ids[m]] = True
            m = hit[ids] & (free.T if k else free)
            r = m.T if k else m
        c = int(r.sum())
        if c == n:
            return r
        n = c


def _outer(room, p):
    return any(f[:3] == p.face[:3] for f in room.outer_faces)


def _near_run(room, p, ctx):
    run = ctx.get('kitchen_run')
    return F._dist(p.centre(), run.centre()) if run else F._corner(p)


# ----------------------------------------------------------------------------- the pieces

def _stove_cols(p):
    if p.var == 'cook':
        return [(0, 0.80, 0, p.dep, 0, 0.80), (0.80, p.w, 0, p.dep, 0, p.room.hc - 0.02)]
    return [(0, p.w, 0, p.dep, 0, p.room.hc - 0.02)]


def _brick_stove(kk, fr, p, o):
    """Печь: whitewashed brick with iron doors; `cook`: a low part with a cast-iron plate beside the tall part."""
    w, D, H = p.w, p.dep, p.room.hc - F.LIFT + 0.01      # the top runs 1 cm into the ceiling
    m, dark = 'dt_in_whitewash', 'furn_dark'
    a0 = 0.0
    if p.var == 'cook':
        a0 = 0.80
        o.box(p, 0, 0.80, 0, D, 0, 0.80, m, skip=('back', '-z', 'hi'))
        o.box(p, 0.08, 0.72, 0.10, D - 0.08, 0.80, 0.815, dark, skip=('-z',))
        for a in (0.24, 0.56):
            o.cylinder(p, a, D / 2, 0.815, 0.823, 0.10, dark, 12)
        o.box(p, 0.10, 0.34, D, D + 0.012, 0.44, 0.62, dark, skip=('back',))
        o.box(p, 0.10, 0.34, D, D + 0.012, 0.16, 0.28, dark, skip=('back',))
        o.box(p, 0.42, 0.72, D, D + 0.012, 0.34, 0.62, dark, skip=('back',))
        # the side of the tall part above the plate; below it the two parts are one body
        o.box(p, a0, w, 0, D, 0.80, H, m, skip=('back', '-z', '+z'))
        o.box(p, a0, w, 0, D, 0, 0.80, m, skip=('back', '-z', '+z', 'lo'))
    else:
        o.box(p, 0, w, 0, D, 0, H, m, skip=('back', '-z', '+z'))
        o.box(p, w / 2 - 0.14, w / 2 + 0.14, D, D + 0.012, 0.40, 0.62, dark, skip=('back',))
        o.box(p, w / 2 - 0.14, w / 2 + 0.14, D, D + 0.012, 0.18, 0.30, dark, skip=('back',))
    o.box(p, a0 + 0.10, a0 + 0.24, D, D + 0.010, 1.55, 1.67, dark, skip=('back',))
    o.box(p, a0 + (0 if a0 else 0.0), w, D, D + 0.03, 1.95, 2.02, m, skip=('back',))


def _iron_bed(kk, fr, p, o):
    w, L = p.w, p.dep
    for d, h in ((0.02, 1.05), (L - 0.05, 0.85)):
        for a in (0.0, w - 0.035):
            o.box(p, a, a + 0.035, d, d + 0.035, 0, h, 'furn_metal', skip=('-z',))
        for z in (0.32, h - 0.09):
            o.box(p, 0.035, w - 0.035, d + 0.005, d + 0.030, z, z + 0.025, 'furn_metal', skip=('lo', 'hi'))
        for i in range(1, 7):
            a = i * w / 7
            o.box(p, a - 0.007, a + 0.007, d + 0.011, d + 0.025, 0.345, h - 0.09, 'furn_metal', skip=('-z', '+z'))
    for a in (0.01, w - 0.035):
        o.box(p, a, a + 0.025, 0.055, L - 0.05, 0.30, 0.34, 'furn_metal', skip=('back', 'front'))
    o.box(p, 0.04, w - 0.04, 0.065, L - 0.06, 0.34, 0.52, 'furn_bedding', skip=())
    for i, s in enumerate((0.60, 0.46)):        # two pillows, the smaller on the larger one
        o.box(p, (w - s) / 2, (w + s) / 2, 0.10 + i * 0.03, 0.46 - i * 0.03, 0.52 + i * 0.11, 0.63 + i * 0.09, 'dt_in_fabric', skip=('-z',))


def _buffet(kk, fr, p, o):
    w = p.w
    o.box(p, 0, w, 0, 0.48, 0.05, 0.88, 'furn_veneer', skip=('back',))
    o.box(p, 0.02, w - 0.02, 0, 0.45, 0, 0.05, 'furn_veneer', skip=('back', '-z', '+z'))
    F._doors2(o, p, 0, w, 0.48, 0.08, 0.62, 'furn_veneer', 0.50)
    F._door1(o, p, 0, w / 2, 0.48, 0.66, 0.84, 'furn_veneer', 0.75)
    F._door1(o, p, w / 2, w, 0.48, 0.66, 0.84, 'furn_veneer', 0.75)
    for a in (0.0, w - 0.03):
        o.box(p, a, a + 0.03, 0, 0.30, 0.88, 1.15, 'furn_veneer', skip=('back', '-z', '+z'))
    o.box(p, 0, w, 0, 0.30, 1.15, 1.92, 'furn_veneer', skip=('back',))
    o.box(p, -0.0, w, 0.30, 0.33, 1.88, 1.95, 'furn_veneer')
    for a0, a1 in ((0.04, w / 2 - 0.02), (w / 2 + 0.02, w - 0.04)):
        o.box(p, a0, a1, 0.30, 0.306, 1.20, 1.84, 'furn_dark')


def _gas(kk, fr, p, o):
    """Газовый баллон: 50 l, red, with its valve and the hose stub."""
    red = tex.alias('in_enamel', '#a8322a')
    o.cylinder(p, 0.17, 0.17, 0, 0.82, 0.14, red, 12)
    o.cylinder(p, 0.17, 0.17, 0.82, 0.88, 0.095, red, 12)
    o.cylinder(p, 0.17, 0.17, 0.88, 0.97, 0.03, 'furn_metal', 8)
    o.box(p, 0.13, 0.21, 0.155, 0.185, 0.955, 0.985, 'furn_metal', skip=())


def _sewing(kk, fr, p, o):
    """Ножная швейная машинка: iron side frames, a treadle, the table, the black machine."""
    w = p.w
    o.box(p, 0, w, 0, 0.44, 0.72, 0.76, 'furn_veneer', skip=())
    for a in (0.10, w - 0.13):
        o.box(p, a, a + 0.03, 0.05, 0.08, 0, 0.72, 'furn_dark', skip=('-z', '+z'))
        o.box(p, a, a + 0.03, 0.34, 0.37, 0, 0.72, 'furn_dark', skip=('-z', '+z'))
        for z in (0.10, 0.40):
            o.box(p, a + 0.005, a + 0.025, 0.08, 0.34, z, z + 0.03, 'furn_dark', skip=('back', 'front'))
    o.box(p, 0.13, w - 0.13, 0.12, 0.30, 0.13, 0.15, 'furn_dark', skip=('lo', 'hi'))
    o.box(p, 0.20, 0.62, 0.13, 0.31, 0.76, 0.80, 'furn_veneer', skip=('-z',))
    o.box(p, 0.50, 0.58, 0.18, 0.26, 0.80, 1.05, 'furn_dark', skip=('-z',))
    o.box(p, 0.26, 0.50, 0.19, 0.25, 0.97, 1.04, 'furn_dark', skip=('hi',))
    o.box(p, 0.24, 0.29, 0.185, 0.255, 0.86, 0.965, 'furn_dark', skip=())


def _pc_desk(kk, fr, p, o):
    F.build_desk(kk, fr, p, o)
    grey = tex.alias('in_misc', '#cfcab8')
    o.box(p, 0.30, 0.70, 0.22, 0.44, 0.75, 0.77, grey, skip=('-z',))
    o.box(p, 0.31, 0.69, 0.10, 0.42, 0.78, 1.12, grey, skip=())
    o.box(p, 0.35, 0.65, 0.42, 0.426, 0.84, 1.08, 'furn_dark')
    o.box(p, 0.28, 0.72, 0.46, 0.59, 0.75, 0.775, grey, skip=('-z',))
    o.box(p, 0.09, 0.27, 0.10, 0.50, 0.012, 0.42, grey, skip=())


def _tv_stand(kk, fr, p, o):
    o.box(p, 0, 0.80, 0, 0.45, 0, 0.55, 'furn_veneer')
    F._doors2(o, p, 0, 0.80, 0.45, 0.04, 0.50, 'furn_veneer', 0.42)
    model(o, p, 'Television_01', 0.40, 0.275, 0.546, 'dt_in_props')


def _rack(kk, fr, p, o):
    w = p.w
    for a in (0.0, w - 0.035):
        for d in (0.0, 0.365):
            o.box(p, a, a + 0.035, d, d + 0.035, 0, 1.90, 'furn_metal', skip=('-z',))
    rnd = random.Random(f'{p.room.apt}:{p.room.name}:{p.a0:.2f}')
    cols = ('#7a5a3a', '#8b8b86', '#5f6b52', '#9c8a62', '#6b4a3a')
    for z in (0.15, 0.62, 1.09, 1.56):
        o.box(p, 0.035, w - 0.035, 0.002, 0.398, z, z + 0.025, 'furn_metal', skip=('lo', 'hi'))
        a = 0.08
        while a < w - 0.4:
            bw, bh = rnd.uniform(0.18, 0.34), rnd.uniform(0.14, 0.32)
            if rnd.random() < 0.8:
                o.box(p, a, a + bw, 0.05, 0.05 + rnd.uniform(0.2, 0.3), z + 0.025, z + 0.025 + bh, tex.alias('in_misc', rnd.choice(cols)), skip=('-z',))
            a += bw + rnd.uniform(0.03, 0.15)


def _bench_work(kk, fr, p, o):
    w = p.w
    o.box(p, 0, w, 0, 0.68, 0.80, 0.86, 'furn_veneer', skip=())
    for a in (0.04, w - 0.12):
        for d in (0.04, 0.56):
            o.box(p, a, a + 0.08, d, d + 0.08, 0, 0.80, 'furn_veneer', skip=('-z', '+z'))
    o.box(p, 0.12, w - 0.12, 0.10, 0.60, 0.24, 0.27, 'furn_veneer', skip=())
    iron = tex.alias('in_metal', '#4c5a62')
    o.box(p, 0.22, 0.42, 0.40, 0.62, 0.86, 0.94, iron, skip=('-z',))
    o.box(p, 0.25, 0.39, 0.44, 0.50, 0.94, 1.06, iron, skip=('-z',))
    o.box(p, 0.25, 0.39, 0.56, 0.60, 0.94, 1.06, iron, skip=('-z',))
    o.box(p, w - 0.60, w - 0.15, 0.08, 0.30, 0.86, 1.08, tex.alias('in_misc', '#8a2f26'), skip=('-z',))


def _chairs(kk, fr, p, o):
    for i in range(p.var):
        a = i * 0.52
        o.box(p, a + 0.03, a + 0.45, 0.03, 0.46, 0.42, 0.45, 'furn_veneer', skip=())
        o.box(p, a + 0.05, a + 0.43, 0.03, 0.06, 0.60, 0.88, 'furn_veneer', skip=())
        for da in (0.04, 0.41):
            o.box(p, a + da, a + da + 0.03, 0.40, 0.43, 0, 0.42, 'furn_metal', skip=('-z', '+z'))
            o.box(p, a + da, a + da + 0.03, 0.065, 0.095, 0, 0.42, 'furn_metal', skip=('-z', '+z'))
            o.box(p, a + da + 0.01, a + da + 0.02, 0.035, 0.055, 0.45, 0.60, 'furn_metal', skip=('-z', '+z'))


def _barrels(kk, fr, p, o):
    """Бочки: 200 l oil drums, some rusty."""
    rnd = random.Random(f'{p.room.apt}:{p.room.name}:{p.a0:.2f}')
    for i in range(p.var):
        a, m = 0.32 + i * 0.62, tex.alias('in_enamel', rnd.choice(('#4a5f78', '#6b4a36', '#5d6b4c', '#7a3a2c')))
        o.cylinder(p, a, 0.33, 0, 0.88, 0.285, m, 12)
        for z in (0.29, 0.58):
            o.cylinder(p, a, 0.33, z, z + 0.02, 0.297, m, 12)
        o.cylinder(p, a + 0.15, 0.33, 0.88, 0.90, 0.03, 'furn_metal', 6)


def _tyres(kk, fr, p, o):
    """Truck wheels in stacks: the tyre and its disc."""
    rnd = random.Random(f'{p.room.apt}:{p.room.name}:{p.a0:.2f}:t')
    rubber = tex.alias('in_misc', '#26272a')
    for i in range(p.var):
        n = rnd.choice((2, 3, 4)) if p.var > 1 else 3
        for j in range(n):
            a = 0.36 + i * 0.73
            o.cylinder(p, a, 0.36, j * 0.215, j * 0.215 + 0.205, 0.34, rubber, 14)
            o.cylinder(p, a, 0.36, j * 0.215 + 0.205, (j + 1) * 0.215, 0.20, tex.alias('in_enamel', '#7c5a3c'), 10)


def _crates(kk, fr, p, o):
    """Wooden boxes with battens, two or three high."""
    rnd = random.Random(f'{p.room.apt}:{p.room.name}:{p.a0:.2f}:c')
    a = 0.02
    while a < p.w - 0.45:
        w, z = min(rnd.uniform(0.62, 0.80), p.w - a - 0.02), 0.0
        for j in range(rnd.choice((1, 2, 3))):
            h = 0.42 - 0.03 * j
            m = tex.alias('in_wood', rnd.choice(('#a98a5c', '#957547', '#8b7a5c')))
            e = 0.02 * j
            o.box(p, a + e, a + w - e, 0.03 + e, 0.57 - e, z, z + h, m, skip=('-z',))
            for q in (0.04, h - 0.11):
                o.box(p, a + e, a + w - e, 0.57 - e, 0.59 - e, z + q, z + q + 0.07, m, skip=('back',))
            z += h
        a += w + 0.05


def _lathe(kk, fr, p, o):
    """Токарный станок 1К62: bed on two cabinets, headstock, saddle, tailstock."""
    green, iron, dark = tex.alias('in_enamel', '#6f8a78'), tex.alias('in_metal', '#8a9092'), 'furn_dark'
    o.box(p, 0.02, 0.62, 0.08, 0.68, 0, 0.72, green, skip=('-z',))
    o.box(p, 1.62, 2.06, 0.08, 0.68, 0, 0.72, green, skip=('-z',))
    o.box(p, 0.62, 1.62, 0.12, 0.64, 0.42, 0.48, dark, skip=('lo', 'hi'))       # the chip tray
    o.box(p, 0.02, 2.06, 0.18, 0.56, 0.72, 0.90, iron, skip=())
    o.box(p, 0.02, 0.64, 0.12, 0.62, 0.90, 1.28, green, skip=('-z',))
    o.box(p, 0.64, 0.74, 0.27, 0.47, 0.99, 1.19, iron, skip=('lo',))                # the chuck
    o.box(p, 1.00, 1.26, 0.10, 0.68, 0.90, 0.98, iron, skip=('-z',))
    o.box(p, 1.06, 1.18, 0.30, 0.44, 0.98, 1.10, iron, skip=('-z',))
    o.box(p, 1.70, 1.96, 0.24, 0.50, 0.90, 1.16, green, skip=('-z',))
    for a, z in ((0.14, 1.16), (0.32, 1.16), (0.50, 1.02)):
        o.knob(p, a, z, 0.62, 0.66, 0.035, dark)
    o.box(p, 0.20, 0.24, 0.30, 0.34, 1.28, 1.42, iron, skip=('-z',))


def pallet(gd, gc, r, rnd):
    """A pallet with crates or sacks in the middle of a hall; r = (x0, y0, x1, y1) on the floor."""
    x0, y0, x1, y1 = r
    k.box(gc, x0, x1, y0, y1, 0.0, 0.95, 'dt_in_wood', skip=('-z',))
    wood = tex.alias('in_wood', '#96815e')
    z = F.LIFT
    for i in range(3):
        a = x0 + (x1 - x0 - 0.1) * i / 2
        k.box(gd, a, a + 0.1, y0, y1, z, z + 0.10, wood, skip=('-z', '+z'))
    k.box(gd, x0, x1, y0, y1, z + 0.10, z + 0.13, wood)
    z += 0.13
    if rnd.random() < 0.5:
        nx, ny = (2, 1) if x1 - x0 > y1 - y0 else (1, 2)
        for i in range(nx):
            for j in range(ny):
                q = (x0 + (x1 - x0) * i / nx + 0.03, x0 + (x1 - x0) * (i + 1) / nx - 0.03, y0 + (y1 - y0) * j / ny + 0.03, y0 + (y1 - y0) * (j + 1) / ny - 0.03)
                k.box(gd, *q, z, z + rnd.uniform(0.45, 0.78), tex.alias('in_wood', rnd.choice(('#a98a5c', '#957547'))), skip=('-z',))
    else:
        for j in range(4):
            e = 0.03 + 0.035 * (j % 2) + 0.01 * j
            k.box(gd, x0 + e, x1 - e, y0 + e, y1 - e, z + j * 0.17, z + j * 0.17 + 0.16, tex.alias('in_fabric', ('#b8b0a0', '#a89f8c')[j % 2]))


# ----------------------------------------------------------------------------- Poly Haven models as static geometry

def load_model(name, tris):
    """The model decimated to `tris` triangles: (vertices (x right, y front, z up), triangles, corner uvs, corner
    normals). The uvs are in the cell of the model in its atlas (detail_tex.ATLAS)."""
    if name in MODELS:
        return MODELS[name]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(k.PH, 'models', name, f'{name}_1k.gltf'))
    new = [ob for ob in bpy.data.objects if ob not in before]
    src = [ob for ob in new if ob.type == 'MESH' and not any('glass' in (m.name if m else '') for m in ob.data.materials)]
    total = sum(len(ob.data.loop_triangles) or sum(len(q.vertices) - 2 for q in ob.data.polygons) for ob in src)
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in src:
        if total > tris:
            m = ob.modifiers.new('dec', 'DECIMATE')
            m.ratio = tris / total
    dg.update()
    V, T, UV, N = [], [], [], []
    cell = next((c[name] for c in tex.ATLAS.values() if name in c), None)
    for ob in src:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        M = ob.matrix_world
        R = M.to_3x3().inverted().transposed()
        b = len(V)
        for v in me.vertices:
            q = M @ v.co
            V.append((-q.x, -q.y, q.z))             # the front of a glTF model is +z = Blender -y; seen from the room: right = -x
        uvl = me.uv_layers.active.data
        for t in me.loop_triangles:
            T.append([b + i for i in t.vertices])
            uv = [tuple(uvl[l].uv) for l in t.loops]
            if cell:
                uv = [(((u % 1 if not 0 <= u <= 1 else u) + cell[0]) / 2, ((v % 1 if not 0 <= v <= 1 else v) + cell[1]) / 2) for u, v in uv]
            UV.append(uv)
            n = [(R @ me.corner_normals[l].vector).normalized() for l in t.loops]
            N.append([(-q.x, -q.y, q.z) for q in n])
        ev.to_mesh_clear()
    for ob in new:
        bpy.data.objects.remove(ob, do_unlink=True)
    MODELS[name] = (V, T, UV, N)
    return MODELS[name]


def model(o, p, name, a, d, z, mat, tris=500):
    """A model on a place: its origin at (a, d, z), its front away from the wall."""
    V, T, UV, N = load_model(name, tris)
    sgn = _turn_sign(p)
    pts = [o.world(p, a + sgn * v[0], d + v[1], z + v[2]) for v in V]
    e = [o.world(p, 0, 0, 0)]
    ax = [np.subtract(o.world(p, *q), e[0]) for q in ((sgn, 0, 0), (0, 1, 0), (0, 0, 1))]
    for t, uv, n in zip(T, UV, N):
        ln = [tuple(ax[0] * q[0] + ax[1] * q[1] + ax[2] * q[2]) for q in n]
        o.gd.poly([pts[i] for i in t], mat, None, uv=uv, ln=ln)


def _turn_sign(p):
    """+1 when (along the face, into the room, up) is a right-handed frame, else -1: a model must not be mirrored."""
    e = np.subtract(p.xy(1, 0), p.xy(0, 0))
    n = np.subtract(p.xy(0, 1), p.xy(0, 0))
    return 1 if e[0] * n[1] - e[1] * n[0] > 0 else -1


# ----------------------------------------------------------------------------- one room

BATHS = ('Ванная', 'Санузел', 'Туалет', 'Душ')


def pieces(room, style, kind):
    """The pieces of a room by its kind and the style of the house, in the order of priority."""
    r = room.rnd
    if kind == 'living':
        out = {'soviet': ['wall_unit', 'sofa', 'wall_carpet', 'coffee_table', 'armchair', 'armchair', 'tv_stand', 'rug'],
               'mixed': ['wall_unit', 'sofa', 'coffee_table', 'armchair', 'tv_stand', 'pc_desk', 'rug'],
               'granny': ['sofa', 'dresser', 'tv_stand', 'wall_carpet', 'sewing', 'armchair', 'rug']}[style]
        if room.stove:
            out = ['brick_stove'] + out
        return out + (['wardrobe', 'iron_bed'] if room.one_room else [])
    if kind == 'bed':
        out = {'soviet': ['bed', 'wardrobe', 'nightstand', 'wall_carpet', 'dresser', 'desk'], 'mixed': ['bed', 'wardrobe', 'nightstand', 'pc_desk'],
               'granny': ['iron_bed', 'wardrobe', 'dresser', 'sewing', 'runner']}[style]
        return out[:4] if r.random() < 0.5 else out
    if kind == 'kitchen':
        out = (['brick_stove'] if room.stove else []) + ['kitchen_run', 'fridge', 'dining']
        return out + (['gas'] if room.flat < 0 or style == 'granny' else []) + (['buffet'] if style == 'granny' or r.random() < 0.35 else [])
    if kind == 'bath':
        return {'Ванная': ['bath', 'basin'], 'Туалет': ['toilet'], 'Душ': ['tray', 'basin']}.get(room.name, ['bath', 'toilet', 'basin'])
    if kind in ('hall', 'corridor') and room.private:
        return ['coat_rack', 'runner']
    if kind == 'office':
        return ['desk', 'wardrobe', 'chairs', 'desk']
    if kind == 'store':
        return ['rack', 'rack', 'rack']
    if kind == 'shop':
        return ['rack', 'rack', 'rack', 'desk', 'chairs']
    if kind == 'depot':
        out = ['lathe', 'bench_work', 'rack', 'rack', 'barrels', 'tyres', 'crates', 'rack', 'crates', 'barrels', 'rack', 'bench_work', 'crates', 'tyres', 'rack', 'barrels']
        return out if r.random() < 0.6 else ['rack', 'rack', 'crates', 'crates', 'bench_work', 'tyres', 'barrels', 'rack', 'crates', 'lathe', 'rack', 'crates', 'barrels', 'rack', 'crates']
    if kind == 'garage':
        return ['bench_work', 'tyres', 'barrels', 'rack', 'crates', 'tyres', 'rack', 'barrels', 'crates', 'rack']
    if kind == 'workshop':
        return ['bench_work', 'rack', 'rack', 'bench_work', 'rack']
    return []


def palette(bid, flat, style):
    """The colours of the furniture of one flat: the aliases of the 8 materials of build_furniture.py."""
    pick = lambda what, seq: seq[int(h01(bid, flat, what) * len(seq)) % len(seq)]
    return {'furn_veneer': tex.alias('in_wood_dark', pick('wood', WOOD[style])), 'furn_laminate': tex.alias('in_misc', pick('front', FRONTS)),
            'furn_fabric': tex.alias('in_fabric', pick('fabric', FABRIC)), 'furn_bedding': tex.alias('in_fabric', pick('bedding', BEDDING)),
            'furn_carpet': 'dt_in_carpet', 'furn_carpet_wall': 'dt_in_carpet_wall', 'furn_enamel': tex.alias('in_enamel', '#eceae0'), 'furn_metal': tex.alias('in_metal', '#a7acaf'),
            'furn_dark': tex.alias('in_misc', '#17191b')}


def furnish(fr, room, kind, style, gd, gc):
    """`room`: a Room of build_furniture.py with `flat`, `private` (not a common stair hall), `stove`, `hc` (clear
    height), `outer_faces`. Returns the number of pieces."""
    room.pieces = pieces(room, style, kind)
    runner = 'runner' in room.pieces
    room.pieces = [q for q in room.pieces if q != 'runner']
    if not room.pieces and not runner:
        return []
    if room.kind == 'bath' and room.name not in BATHS:
        room.name = 'Санузел'
    res = F.furnish(k, fr, room, gd, gc)
    placed = [e for e in res['entries'] if 'ext' in e]
    zones = F.base_zones(room)
    o = F.Out(k, fr, gd, gc)
    if runner:
        _runner(room, zones, placed, o)
    hang = lambda *a: _hang(room, zones, placed, *a)
    if kind == 'kitchen':
        p = hang(0.34, 0.06, 1.75, 2.10)
        if p:
            model(o, p, 'wall_clock', 0.17, 0.004, 1.92, 'dt_in_props', 300)
        p = hang(0.26, 0.09, 1.50, 1.68)
        if p and style != 'mixed':          # радиоточка
            o.box(p, 0, 0.26, 0, 0.08, 1.50, 1.68, tex.alias('in_misc', '#d8cfb4'), skip=('back',))
            o.box(p, 0.02, 0.24, 0.08, 0.085, 1.53, 1.65, tex.alias('in_fabric', '#9a8a68'), skip=('back',))
            o.knob(p, 0.225, 1.515, 0.08, 0.095, 0.010, 'furn_dark')
    if kind in ('kitchen', 'hall', 'office') and (style == 'mixed' or h01(room.apt, room.name, 'cal') < 0.5):
        p = hang(0.30, 0.02, 1.30, 1.75)    # календарь 2011
        if p:
            o.box(p, 0, 0.30, 0, 0.006, 1.30, 1.53, tex.alias('in_misc', '#e9e6dc'), skip=('back', '+z'))
            o.box(p, 0, 0.30, 0, 0.006, 1.53, 1.75, tex.alias('in_misc', '#5b86a8'), skip=('back', '-z'))
            for i in range(5):
                o.box(p, 0.03, 0.27, 0.006, 0.0095, 1.335 + i * 0.036, 1.349 + i * 0.036, tex.alias('in_misc', '#8c8c8c' if i % 2 else '#a63a30'), skip=('back',))
    if kind in ('living', 'bed') and h01(room.apt, room.name, 'pic') < 0.6:
        p = hang(0.62, 0.03, 1.45, 1.90)    # a picture in a frame
        if p:
            c = ('#6f8466', '#8a9aa6', '#a88f62')[int(h01(room.apt, room.name, 'pc') * 3)]
            o.box(p, 0, 0.62, 0, 0.018, 1.45, 1.90, 'furn_veneer', skip=('back',))
            o.box(p, 0.05, 0.57, 0.018, 0.0215, 1.50, 1.85, tex.alias('in_fabric', c), skip=('back',))
    return res['entries']


def _hang(room, zones, placed, w, dep, z0, z1):
    """A free place on a wall for a flat thing, not over a window or a door, away from the furniture."""
    best = None
    for f in room.faces:
        lo, hi = f[3] + 0.12, f[4] - 0.12
        if hi - lo < w:
            continue
        for i in range(int((hi - lo - w) / 0.1) + 1):
            p = F.Place(room, f, lo + i * 0.1, w, dep, 0.004)
            box = [(-0.06, w + 0.06, 0, dep, z0 - 0.05, z1 + 0.05)]
            if any(q['axis'] == f[0] and q['sign'] == f[1] and abs(q['line'] - f[2]) < 0.03 and q['lo'] - 0.1 < p.a0 + w and p.a0 < q['hi'] + 0.1 for q in room.windows):
                continue
            if F._wall_piece(room, p, box, placed, zones):
                c = abs(p.a0 + w / 2 - (f[3] + f[4]) / 2) + room.rnd.random()
                if best is None or c < best[0]:
                    best = (c, p, box)
    if best is None:
        return None
    placed.append(dict(piece='hung', P=best[1], ext=F._rects(best[1], best[2]), cols=[]))
    return best[1]


def _runner(room, zones, placed, o):
    """Половик: a strip along the long axis of the room, clear of the doors that swing in and of the furniture."""
    x0, y0, x1, y1 = room.main
    along = x1 - x0 >= y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if min(x1 - x0, y1 - y0) < 1.0:
        return
    L = min(max(x1 - x0, y1 - y0) - 0.5, 2.6)
    while L >= 1.2:
        hx, hy = (L / 2, 0.33) if along else (0.33, L / 2)
        r = (cx - hx, cy - hy, cx + hx, cy + hy)
        free = not any(F._overlap(q, r) for q in room.obstacles) and not any(F._overlap(e[0], r) and e[1] < 0.1 for p in placed for e in p['ext'])
        if free:
            o.floor_quad(room, r, F.LIFT + 0.004, 'furn_carpet')
            return
        L -= 0.4
