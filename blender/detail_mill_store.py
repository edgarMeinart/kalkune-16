"""The brick store of the water mill, house 7223 (AGENTS.md section 2w, no. 10), by hand: what no other house has. build_detail.py
makes the walls, the plan, the doors and the lamps from the spec; `trim` adds the rest in the frame of the house (u, v, height).
"""
import math

import numpy as np

STORE = 7223
UPSTAIRS = ('Зерновой этаж', 'Склад мешков', 'Площадка')
SKY = 0.34                  # the daylight in its halls: the small windows, the gaps of the gates and the holes in the roof


def finish(r, A):
    """The rooms: old brick below, plaster over it, boards under the beams."""
    floor = A('in_floor_planks', '#94795a') if r.name in UPSTAIRS else A('in_plaster', '#83765f')
    if r.kind == 'stair':
        return A('in_plaster', '#958d7d'), A('in_plaster', '#b3ab9a'), 1.5, A('in_concrete', '#77726a'), A('in_whitewash', '#c2bcae')
    return 'dt_ex_brick_old', A('in_plaster', '#cbc2ae'), 1.25 if r.kind in ('store', 'workshop') else 1.55, floor, A('in_whitewash', '#958b78')


def _wave(a, b, seed=0.0):
    """A soft noise in -1..1."""
    return (math.sin(a * 0.61 + 1.2 * math.sin(b * 0.7 + seed) + seed) + math.sin(b * 0.9 - a * 0.23 + 2.1 * seed) + 0.5 * math.sin(a * 1.31 + b * 0.8 + 3 * seed)) / 2.5


def tones(h, pts, col):
    """The colour of old brick at each corner of a face: damp and dark at the ground, salt over the damp, soot under the eaves, rain."""
    out = []
    for u, v, y in pts:
        inside = 0.05 < u < h.L - 0.05 and 0.05 < v < h.W - 0.05
        a = u + 1.3 * v
        n = _wave(a, y * 1.4, 1.0)
        c = np.array((0.80, 0.61, 0.49)) * (1 + 0.10 * n)
        if inside:
            c = c * 0.82 + 0.10 * (0.5 + 0.5 * _wave(a, y, 2.0))
        else:
            g = max(-0.6, h.gmin - h.y0 + 0.2)
            damp = 0.75 + 0.55 * _wave(a * 0.8, 0.0, 3.0)                  # how high the wet climbs here
            t = min(1.0, max(0.0, (y - g) / max(damp, 0.15)))
            c = c * (0.60 + 0.40 * t * t * (3 - 2 * t)) * (np.array((1.02, 0.93, 0.88)) if t < 0.9 else 1.0)
            salt = max(0.0, 1 - abs(y - g - damp - 0.25) / 0.40) * max(0.0, _wave(a * 0.9, y * 0.5, 5.0) + 0.25)
            c = c + salt * np.array((0.10, 0.17, 0.20))
            soot = max(0.0, 1 - (h.eave - y) / 1.1) if y < h.eave else 0.0
            c = c * (1 - 0.22 * soot * (0.6 + 0.4 * _wave(a * 1.2, 0.0, 6.0)))
        out.append(tuple(np.clip(c * np.array(col), 0.05, 1.0)))
    return out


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
    brick = ['dt_ex_brick_old'] * 4
    _old_walls(h)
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
        sd.box(d, c - w, c + w, -0.012 - 0.05 * rnd.random(), 0, y, y + 0.074, A('ex_brick_red', ('#b59a88', '#7d5546', '#a8988c', '#8a6858')[int(rnd.integers(4))]), skip=('in',))
        y += 0.15 if rnd.random() < 0.7 else 0.075
    # the rusty sheet over the slate on the yard side, with its seams
    c0, c1, u0, u1 = back[0], back[2], 0.29 * L, L - 0.42
    y = lambda v: c0 + c1 * v + ROOF_T
    v0, v1 = W / 2 + 0.05, W + 0.43
    tins = [A('ex_roof_metal', c) for c in ('#7a4433', '#84503b', '#6d3d30', '#8a5a44')]
    x = u0
    while x < u1 - 0.05:
        e = min(u1, x + 0.62)
        t = tins[int(rnd.integers(4))]
        k = int(round((x - u0) / 0.62))
        gone = {4: (0.38, 0.62), 5: (0.45, 0.58), 13: (0.70, 0.90), 21: (0.10, 0.27), 22: (0.14, 0.33), 23: (0.12, 0.22)}.get(k)      # here the slate shows
        for q0, q1 in ((0.0, 1.0),) if gone is None else ((0.0, gone[0]), (gone[1], 1.0)):
            p, q = (v0 + (v1 - v0) * w for w in (q0, q1))
            g.poly([(x, p, y(p) + 0.03), (e, p, y(p) + 0.03), (e, q, y(q) + 0.03), (x, q, y(q) + 0.03)], t, (0, 0, 1))
        if gone:
            p, q = (v0 + (v1 - v0) * w for w in gone)
            d.poly([(x + 0.02, p, y(p) + 0.034), (e - 0.02, p, y(p) + 0.034), (e - 0.05, p - 0.30, y(p - 0.30) + 0.20), (x + 0.10, p - 0.34, y(p - 0.34) + 0.17)], tins[(k + 1) % 4], (0, 0, 1))        # turned up by the wind
            d.poly([(x + 0.02, p, y(p) + 0.033), (e - 0.02, p, y(p) + 0.033), (e - 0.05, p - 0.30, y(p - 0.30) + 0.199), (x + 0.10, p - 0.34, y(p - 0.34) + 0.169)], tins[k % 4], (0, 0, -1))
        g.poly([(x, v1, y(v1) - 0.03), (e, v1, y(v1) - 0.03), (e, v1, y(v1) + 0.03), (x, v1, y(v1) + 0.03)], t, (0, 1, 0))
        if x > u0:
            for a, b, n in ((x - 0.012, x - 0.012, (-1, 0, 0)), (x + 0.012, x + 0.012, (1, 0, 0))):
                d.poly([(a, v0, y(v0) + 0.03), (a, v1, y(v1) + 0.03), (a, v1, y(v1) + 0.065), (a, v0, y(v0) + 0.065)], tins[2], n)
            d.poly([(x - 0.012, v0, y(v0) + 0.065), (x + 0.012, v0, y(v0) + 0.065), (x + 0.012, v1, y(v1) + 0.065), (x - 0.012, v1, y(v1) + 0.065)], tins[2], (0, 0, 1))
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
    _gates(h, A, k16, rnd)
    _timber(h, A, k16, rnd)
    _halls(h, A, k16, rnd)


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


def _old_walls(h):
    """The faces of the outer walls in old brick, cut on one net of 0.5 m so that each corner has its own tone; repairs in other bricks."""
    g = h.geo['solid']
    walls = {h.wall_mat}
    net = 0.5
    # (side, from, to, foot, top, material): what a mason closed or mended later, on the net
    import detail_tex as tex
    red, pale = tex.alias('ex_brick_red', '#8d5a48'), tex.alias('ex_brick_silicate', '#a89a88')
    mended = [('street', 3.0, 4.5, 2.5, 3.0, red), ('street', 2.5, 3.0, 1.0, 2.5, red), ('street', 20.0, 21.5, 0.5, 1.5, pale), ('street', 20.5, 21.0, 1.5, 2.0, pale), ('street', 28.5, 29.5, 1.0, 2.0, red),
              ('street', 13.5, 14.0, 2.5, 4.0, red), ('street', 14.0, 14.5, 3.0, 3.5, red), ('left', 4.0, 5.0, 0.5, 1.5, red), ('left', 9.0, 10.5, 2.0, 3.0, pale), ('right', 2.5, 3.5, 1.0, 1.5, red), ('back', 6.0, 7.5, 1.0, 2.0, red)]
    todo, keep, at = [], [], 0
    for f, m, a in zip(g.F, g.M, g.A):
        n = len(f)
        pts = [g.V[i] for i in f]
        span = [max(p[k] for p in pts) - min(p[k] for p in pts) for k in range(3)]
        flat = span[2] > 1e-6 and min(span[:2]) < 1e-6
        (todo if m in walls and flat else keep).append((m, a, g.UV[at:at + n], pts, [g.N.get(i) for i in f]))
        at += n
    g.V, g.F, g.M, g.A, g.UV, g.N = [], [], [], [], [], {}
    for m, a, uv, pts, ns in keep:
        b = len(g.V)
        g.V += pts
        g.F.append(tuple(range(b, b + len(pts))))
        g.UV += uv
        g.M.append('dt_ex_brick_old' if m in walls else m)
        g.A.append(a)
        g.N.update({b + i: n for i, n in enumerate(ns) if n is not None})

    def cut(poly, k, v, sg):
        out = []
        for p, q in zip(poly, poly[1:] + poly[:1]):
            a, b = sg * (p[k] - v), sg * (q[k] - v)
            if a >= -1e-9:
                out.append(p)
            if (a > 1e-9 and b < -1e-9) or (a < -1e-9 and b > 1e-9):
                t = a / (a - b)
                r = [p[e] + (q[e] - p[e]) * t for e in range(3)]
                r[k] = v
                out.append(tuple(r))
        return out
    part, was = g.part, g.keep
    for m, a, uv, pts, _ in todo:
        k = 1 if max(p[0] for p in pts) - min(p[0] for p in pts) < 1e-6 else 0             # the coordinate along the wall
        line = pts[0][1 - k]
        side = ('left' if line < 1 else 'right') if k else ('street' if line < 1 else 'back')
        nn = np.cross(np.subtract(pts[1], pts[0]), np.subtract(pts[2], pts[0]))
        g.part, g.keep = a
        lo, hi = min(p[k] for p in pts), max(p[k] for p in pts)
        for i in range(math.floor(lo / net + 1e-6), math.ceil(hi / net - 1e-6)):
            strip = cut(cut(pts, k, i * net, 1), k, (i + 1) * net, -1)
            if len(strip) < 3:
                continue
            y0, y1 = min(p[2] for p in strip), max(p[2] for p in strip)
            for j in range(math.floor(y0 / net + 1e-6), math.ceil(y1 / net - 1e-6)):
                c = cut(cut(strip, 2, j * net, 1), 2, (j + 1) * net, -1)
                c = [p for q, p in enumerate(c) if math.dist(p, c[q - 1]) > 1e-6]
                if len(c) < 3 or np.linalg.norm(np.cross(np.subtract(c[1], c[0]), np.subtract(c[2], c[0]))) < 1e-9 and len(c) == 3:
                    continue
                am, ym = (i + 0.5) * net, (j + 0.5) * net
                mat = next((q[5] for q in mended if q[0] == side and q[1] < am < q[2] and q[3] < ym < q[4]), 'dt_ex_brick_old')
                g.poly(c, mat, tuple(nn))
    g.part, g.keep = part, was
    h.wall_mat = 'dt_ex_brick_old'


GATES = (('street', 0.12, 2.1, 2.05), ('street', 0.31, 2.0, 2.15), ('street', 0.875, 1.5, 1.95))


def _gates(h, A, k16, rnd):
    """The gates of the store: weathered boards with iron bands under an old beam. Nobody opens them."""
    from detail_geo import PLINTH_OUT, Side
    d = h.geo['deco']
    wood = [A('ex_boards_v', c) for c in ('#4b3129', '#573a2f', '#412c26', '#5f463a', '#54413a')]
    iron, black, beam = A('ex_metal', '#4e382d'), A('ex_metal', '#141312'), A('ex_boards_h', '#4a4038')
    for name, at, w, ht in GATES:
        sd = Side(name, h.rect)
        a = sd.at(at)
        yb = max(h.ground_at(*sd.P(a + e * w / 2, -0.2, 0)[:2]) for e in (-1, 0, 1)) + 0.02
        o = PLINTH_OUT + 0.012
        sd.box(d, a - w / 2 - 0.02, a + w / 2 + 0.02, -o, 0, yb, yb + ht + 0.02, black, skip=('in',))                     # the dark between the boards
        for s in (-1, 1):
            x0, x1 = sorted((a + s * 0.012, a + s * w / 2))
            n = max(3, round((x1 - x0) / 0.155))
            for k in range(n):
                p, q = (x0 + (x1 - x0) * (k + e) / n for e in (0.02, 0.98))
                foot = yb + 0.02 + 0.10 * rnd.random() ** 3
                sd.box(d, p, q, -o - 0.028 - 0.005 * (k % 3), -o - 0.001, foot, yb + ht - 0.01 - 0.02 * rnd.random(), wood[int(rnd.integers(5))], skip=('in',))
            for y in (0.34, ht - 0.38):
                e0, e1 = sorted((a + s * w / 2, a + s * 0.10))
                sd.box(d, e0, e1, -o - 0.050, -o - 0.0385, yb + y, yb + y + 0.055, iron, skip=('in',))
                for q in np.arange(e0 + 0.10, e1 - 0.05, 0.22):
                    sd.box(d, q, q + 0.022, -o - 0.058, -o - 0.050, yb + y + 0.016, yb + y + 0.038, iron, skip=('in',))
            sd.box(d, a + s * w / 2 - 0.03, a + s * w / 2 + 0.03, -o - 0.075, -o + 0.0005, yb + 0.30, yb + 0.44, iron, skip=('in',))
        sd.box(d, a - 0.16, a + 0.16, -o - 0.070, -o - 0.0515, yb + 1.02, yb + 1.08, iron, skip=('in',))                  # the bolt
        sd.box(d, a - w / 2 - 0.18, a + w / 2 + 0.18, -0.055, 0, yb + ht + 0.02, yb + ht + 0.20, beam, skip=('in',))


# ----------------------------------------------------------------------------- the halls: a mill that was cleared in haste

def _lying(g, c, r, half, ax, mat, n=14, hub=None):
    """A wheel or a drum: axis along u (0) or v (1) through c, radius r, half its width; smooth."""
    ring = [(math.cos(2 * math.pi * k / n) * r, math.sin(2 * math.pi * k / n) * r) for k in range(n)]
    P = lambda s, e: (c[0] + e, c[1] + s[0], c[2] + s[1]) if ax == 0 else (c[0] + s[0], c[1] + e, c[2] + s[1])
    N = lambda s: (0, s[0] / r, s[1] / r) if ax == 0 else (s[0] / r, 0, s[1] / r)
    for k in range(n):
        a, b = ring[k], ring[(k + 1) % n]
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        g.poly([P(a, -half), P(b, -half), P(b, half), P(a, half)], mat, N(m), ln=[N(a), N(b), N(b), N(a)])
    for e in (-half, half):
        g.poly([P(s, e) for s in ring], hub or mat, ((math.copysign(1, e), 0, 0) if ax == 0 else (0, math.copysign(1, e), 0)))


def _pulley(g, c, r, half, ax, mat, n=16):
    """A belt pulley with a rim and six spokes."""
    from detail_geo import k16
    P = lambda a, q, e: (c[0] + e, c[1] + math.cos(a) * q, c[2] + math.sin(a) * q) if ax == 0 else (c[0] + math.cos(a) * q, c[1] + e, c[2] + math.sin(a) * q)
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        am = (a0 + a1) / 2
        out = np.subtract(P(am, 1, 0), P(am, 0, 0))
        g.poly([P(a0, r, -half), P(a1, r, -half), P(a1, r, half), P(a0, r, half)], mat, tuple(out))
        g.poly([P(a0, r - 0.022, -half), P(a1, r - 0.022, -half), P(a1, r - 0.022, half), P(a0, r - 0.022, half)], mat, tuple(-out))
        for e in (-half, half):
            g.poly([P(a0, r - 0.022, e), P(a1, r - 0.022, e), P(a1, r, e), P(a0, r, e)], mat, (math.copysign(1, e), 0, 0) if ax == 0 else (0, math.copysign(1, e), 0))
    for k in range(6):
        k16.beam(g, P(math.pi * k / 3 + 0.3, 0.03, 0), P(math.pi * k / 3 + 0.3, r - 0.012, 0), min(0.045, 1.2 * half), 0.03, mat)


def _sack(g, c, yaw, mat, l=0.86, w=0.46, h=0.24, lean=0.0):
    """A full sack: a pillow with two ears."""
    import detail_tex as tex
    cu, su = math.cos(yaw), math.sin(yaw)
    rows = [(-1.0, 0.30, 0.25), (-0.86, 0.86, 0.80), (-0.35, 1.0, 1.0), (0.35, 0.98, 0.96), (0.84, 0.84, 0.74), (1.0, 0.26, 0.20)]
    sec = [(-1, 0), (-0.72, 0.72), (0, 1), (0.72, 0.72), (1, 0), (0.70, -0.62), (-0.70, -0.62)]
    def P(a, b, z):
        x, y = a * l / 2, b * w / 2
        return (c[0] + cu * x - su * y, c[1] + su * x + cu * y, c[2] + h * 0.42 + z * h * 0.52 + lean * a)
    R = [[P(a, b * sw, z * sh) for b, z in sec] for a, sw, sh in rows]
    mid = np.array((c[0], c[1], c[2] + h * 0.4))
    tile = tex.MATS['in_fabric'][0][0]

    def skin(p, out):
        a = np.subtract(p[1], p[0])
        n = np.cross(a, np.subtract(p[2], p[0]))
        if np.linalg.norm(n) < 1e-9:
            return
        a, n = a / np.linalg.norm(a), n / np.linalg.norm(n)
        b = np.cross(n, a)
        g.poly(p, mat, tuple(out), uv=[(float(np.dot(q, a)) / tile, float(np.dot(q, b)) / tile) for q in p])
    for A_, B_ in zip(R, R[1:]):
        for k in range(len(sec)):
            e = (k + 1) % len(sec)
            q = [A_[k], A_[e], B_[e], B_[k]]
            for tri in (q[:3], [q[0], q[2], q[3]]):
                skin(tri, np.mean(q, 0) - mid)
    for q, s in ((R[0], -1), (R[-1], 1)):
        skin(q, np.array((s * cu, s * su, 0.0)))


def _halls(h, A, k16, rnd):
    if not h.plan:
        return
    jute = [A('in_fabric', c) for c in ('#9c8a68', '#a89676', '#8d7b5b', '#b1a284')]
    wood = [A('in_wood', c) for c in ('#8a6f4f', '#7a6145', '#97805f')]
    old, iron, dark, green, rust = A('in_wood_dark', '#6b543c'), A('in_metal', '#5b5d5a'), A('in_metal', '#2f302f'), A('in_enamel', '#4f6153'), A('in_metal', '#6e4a36')
    stone, flour, belt, rope, paper = A('in_concrete', '#a9a294'), A('in_whitewash', '#d3ccbb'), A('in_misc', '#3a2c22'), A('in_fabric', '#8b7a5a'), A('in_misc', '#c9bd9c')
    halls = {}
    for fl in h.plan.floors:
        for i, r in enumerate(fl.rooms):
            if r.kind in ('store', 'workshop') and (r.u1 - r.u0) * (r.v1 - r.v0) > 60:
                halls[r.name] = (fl.level, h.rid[(fl.level, i)], r)
    def hall(name):
        lvl, rid, r = halls[name]
        G = h.chunks[r.chunk]
        for g in (G['solid'], G['deco'], G['col']):
            g.part, g.keep = rid, 0
        return G['solid'], G['deco'], r, h.rooms[rid]['y'] + 0.0045, h.rooms[rid]['h'] - 0.0045

    def heap(g, u, v, y, r, ht, mat, n=17):
        ring = [(u + math.cos(2 * math.pi * k / n) * r * rnd.uniform(0.8, 1.15), v + math.sin(2 * math.pi * k / n) * r * rnd.uniform(0.8, 1.15)) for k in range(n)]
        top = [(u + (a - u) * 0.45, v + (b - v) * 0.45) for a, b in ring]
        for k in range(n):
            e = (k + 1) % n
            g.poly([(*ring[k], y + 0.004), (*ring[e], y + 0.004), (*top[e], y + ht * 0.8), (*top[k], y + ht * 0.8)], mat, (ring[k][0] - u, ring[k][1] - v, 0.6))
            g.poly([(*top[k], y + ht * 0.8), (*top[e], y + ht * 0.8), (u, v, y + ht)], mat, (0, 0, 1))

    def pile(g, u, v, y, along, rows, yaw=0.0):
        """Sacks across each other; rows = how many in each layer."""
        z = y
        for k, n in enumerate(rows):
            for i in range(n):
                o = (i - (n - 1) / 2) * 0.50
                p = (u + (o if along == 0 else rnd.normal(0, 0.03)), v + (rnd.normal(0, 0.03) if along == 0 else o), z + 0.004)
                _sack(g, p, yaw + (math.pi / 2 if along == 0 else 0) + rnd.normal(0, 0.07), jute[int(rnd.integers(4))])
            z += 0.225

    def crate(g, u, v, y, l, w, ht, yaw=0.0):
        t = 0.018
        c, s = math.cos(yaw), math.sin(yaw)
        P = lambda a, b, z: (u + c * a - s * b, v + s * a + c * b, y + z)
        for q0, q1, b in ((-l / 2, l / 2, -w / 2), (-l / 2, l / 2, w / 2)):
            for z in np.arange(0.05, ht, 0.12):
                k16.beam(g, P(q0, b, z), P(q1, b, z), t, 0.095, wood[int(rnd.integers(3))])
        for a in (-l / 2 + 0.03, l / 2 - 0.03):
            for z in np.arange(0.05, ht, 0.12):
                k16.beam(g, P(a, -w / 2 + 0.02, z), P(a, w / 2 - 0.02, z), t, 0.095, wood[int(rnd.integers(3))])
        k16.beam(g, P(-l / 2 + 0.05, 0, 0.016), P(l / 2 - 0.05, 0, 0.016), w - 0.06, 0.018, old)

    # ---- the old grinding hall
    g, d, r, y, hc = hall('Старый размольный цех')
    u, v = 23.4, 9.9                                              # a roller mill, one side is open and its rolls are out
    k16.box(g, u - 0.75, u + 0.75, v - 0.50, v + 0.50, y + 0.0, y + 0.42, green)
    for s in (-1, 1):
        k16.box(g, u + s * 0.70 - 0.05, u + s * 0.70 + 0.05, v - 0.55, v + 0.55, y + 0.42, y + 1.22, green)
        _pulley(d, (u + s * 0.92, v + 0.12, y + 0.86), 0.36, 0.06, 0, rust)
        d_ = (u + s * 0.75, u + s * 1.02)
        _lying(d, ((d_[0] + d_[1]) / 2, v + 0.12, y + 0.86), 0.032, abs(d_[1] - d_[0]) / 2, 0, iron, 8)
    k16.box(g, u - 0.65, u + 0.65, v - 0.50, v - 0.44, y + 0.42, y + 1.10, green)
    _lying(d, (u, v - 0.16, y + 0.86), 0.125, 0.648, 0, iron)
    _lying(d, (u, v + 0.12, y + 0.80), 0.125, 0.648, 0, iron)
    k16.box(g, u - 0.80, u + 0.80, v - 0.60, v + 0.60, y + 1.22, y + 1.27, green)
    k16.hexa(g, [(u - 0.45, v - 0.24, y + 1.27), (u + 0.45, v - 0.24, y + 1.27), (u + 0.45, v + 0.24, y + 1.27), (u - 0.45, v + 0.24, y + 1.27),
                 (u - 0.62, v - 0.44, y + 1.78), (u + 0.62, v - 0.44, y + 1.78), (u + 0.62, v + 0.44, y + 1.78), (u - 0.62, v + 0.44, y + 1.78)], old)
    k16.beam(d, (u - 0.6, v + 0.98, y + 0.03), (u + 0.62, v + 0.80, y + 0.03), 0.62, 0.02, green)                             # its cover on the floor
    _lying(d, (u + 0.3, v + 1.62, y + 0.128), 0.125, 0.62, 0, iron)
    # the shaft under the beams, belts that hang
    sy, sv = y + hc - 0.62, v + 1.35
    _lying(d, ((r.u0 + r.u1) / 2, sv, sy), 0.035, (r.u1 - r.u0) / 2 - 0.02, 0, iron, 8)
    for q in (21.6, 25.6, 29.8):
        k16.box(d, q - 0.05, q + 0.05, sv - 0.04, sv + 0.04, sy, y + hc - 0.003, iron)
    for q, rad in ((22.48, 0.30), (24.32, 0.30), (27.6, 0.42), (28.3, 0.24)):
        _pulley(d, (q, sv, sy), rad, 0.07, 0, rust)
    for q, dv in ((24.32, 0.30), (27.6, 0.42)):
        for s in (-1, 1):
            a, b = (q, sv + s * dv, sy), ((24.32, v + 0.12 + s * 0.36, y + 0.86) if q < 25 else (q + 0.2 * s, sv + s * 0.25, y + 0.012))
            for e in (0.0, 0.005):
                k16.beam(d, a, b, 0.11, 0.006, belt) if e == 0 else None
    # millstones: two on each other, one at the wall, one in its casing with a hopper
    for z, rad in ((0.0, 0.66), (0.262, 0.64)):
        k16.cylinder(g, 28.9, 3.2, y + z, y + z + 0.26, rad, stone, 22)
    k16.cylinder(d, 28.9, 3.2, y + 0.510, y + 0.531, 0.13, dark, 12)
    for k in range(10):                                           # the furrows of the dress
        a = 2 * math.pi * k / 10
        k16.beam(d, (28.9 + 0.17 * math.cos(a), 3.2 + 0.17 * math.sin(a), y + 0.5245), (28.9 + 0.60 * math.cos(a + 0.35), 3.2 + 0.60 * math.sin(a + 0.35), y + 0.5245), 0.028, 0.013, dark)
    t = 0.30
    c = np.array((r.u1 - 0.42, 5.6, y + 0.62))
    ring = [(math.cos(2 * math.pi * k / 20) * 0.62, math.sin(2 * math.pi * k / 20) * 0.62) for k in range(20)]
    P = lambda a, b, e: (c[0] + e * math.cos(t) + b * math.sin(t), c[1] + a, c[2] + b * math.cos(t) - e * math.sin(t))
    for e, s in ((-0.11, -1), (0.11, 1)):
        g.poly([P(a, b, e) for a, b in ring], stone, (s * math.cos(t), 0, -s * math.sin(t)))
    for k in range(20):
        p, q = ring[k], ring[(k + 1) % 20]
        g.poly([P(*p, -0.11), P(*q, -0.11), P(*q, 0.11), P(*p, 0.11)], stone, (0.0, p[0] + q[0], p[1] + q[1]))
    u, v = 25.0, 3.6
    k16.box(g, u - 0.95, u + 0.95, v - 0.95, v + 0.95, y, y + 0.44, old)
    k16.cylinder(g, u, v, y + 0.44, y + 0.98, 0.80, wood[0], 18)
    for z in (0.52, 0.86):
        k16.cylinder(d, u, v, y + z, y + z + 0.04, 0.808, rust, 18)
    for a, b in ((-0.42, -0.42), (0.42, -0.42), (0.42, 0.42), (-0.42, 0.42)):
        k16.beam(d, (u + a, v + b, y + 0.985), (u + a, v + b, y + 1.52), 0.06, 0.06, old)
    k16.hexa(g, [(u - 0.12, v - 0.12, y + 1.10), (u + 0.12, v - 0.12, y + 1.10), (u + 0.12, v + 0.12, y + 1.10), (u - 0.12, v + 0.12, y + 1.10),
                 (u - 0.50, v - 0.50, y + 1.66), (u + 0.50, v - 0.50, y + 1.66), (u + 0.50, v + 0.50, y + 1.66), (u - 0.50, v + 0.50, y + 1.66)], wood[1])
    # the elevator: a wooden duct from the floor to the ceiling
    for q in (0.0, 0.42):
        k16.box(g, 21.35 + q, 21.65 + q, 12.55, 12.85, y + 0.55, y + hc - 0.003, old)
    k16.box(g, 21.28, 22.14, 12.45, 12.95, y, y + 0.55, wood[1])
    heap(d, 23.2, 11.6, y, 0.75, 0.10, flour)
    heap(d, 26.6, 9.0, y, 0.9, 0.05, flour)
    pile(g, 29.6, 11.9, y, 0, (4, 3))
    for k in range(9):                                            # boards at the wall
        k16.beam(d, (30.55 + 0.045 * k, 8.9 + 0.05 * k, y + 0.02), (30.95 + 0.03 * k, 8.8 + 0.03 * k, y + 2.55 - 0.1 * (k % 3)), 0.03, 0.14, wood[k % 3])

    # ---- the grain store
    g, d, r, y, hc = hall('Склад зерна')
    for k in range(3):                                            # bins of boards along the back wall
        a0, a1 = 1.0 + 3.3 * k, 4.1 + 3.3 * k
        for z in np.arange(0.08, 1.15 - 0.3 * (k == 1), 0.165):
            k16.box(g, a0, a1, 10.4, 10.43, y + z - 0.075, y + z + 0.075, wood[int(rnd.integers(3))])
            for a in (a0, a1 - 0.03):
                k16.box(g, a, a + 0.03, 10.43, r.v1 - 0.002, y + z - 0.075, y + z + 0.075, wood[int(rnd.integers(3))])
        for a in (a0 + 0.05, (a0 + a1) / 2, a1 - 0.05):
            k16.box(g, a - 0.05, a + 0.05, 10.32, 10.398, y, y + 1.30, old)
    heap(d, 2.6, 11.8, y, 1.15, 0.55, A('in_fabric', '#b0955c'))
    heap(d, 9.2, 12.0, y, 0.9, 0.16, A('in_fabric', '#9a8352'))
    pile(g, 3.4, 2.6, y, 0, (6, 5, 4, 2))
    pile(g, 3.4, 3.6, y, 0, (6, 4, 2))
    pile(g, 8.6, 1.6, y, 0, (4, 3))
    _sack(g, (6.4, 4.6, y + 0.004), 0.7, jute[1])
    u, v = 10.6, 5.2                                              # platform scales
    k16.box(g, u - 0.42, u + 0.42, v - 0.32, v + 0.32, y + 0.05, y + 0.17, green)
    for a in (-0.3, 0.3):
        for b in (-0.33, 0.33):
            _lying(d, (u + a, v + b, y + 0.06), 0.06, 0.018, 1, dark, 10)
    k16.box(g, u - 0.05, u + 0.05, v + 0.33, v + 0.42, y + 0.10, y + 1.18, green)
    k16.box(d, u - 0.40, u + 0.28, v + 0.36, v + 0.39, y + 1.19, y + 1.23, iron)
    k16.cylinder(d, u - 0.36, v + 0.375, y + 0.93, y + 1.00, 0.05, dark, 10)
    k16.cylinder(d, u - 0.36, v + 0.375, y + 1.00, y + 1.19, 0.006, dark, 5)
    k16.beam(d, (12.95, 0.62, y + 0.02), (13.45, 0.42, y + 1.45), 0.035, 0.035, wood[2])                                    # a wooden shovel
    k16.beam(d, (12.80, 0.68, y + 0.02), (12.95, 0.62, y + 0.42), 0.26, 0.018, wood[2])
    crate(g, 12.6, 8.6, y, 0.75, 0.5, 0.38, 0.25)
    crate(g, 12.4, 9.5, y, 0.75, 0.5, 0.38, -0.12)
    for k in range(3):                                            # a hand cart without its wheel
        k16.beam(g, (10.9 + 0.0 * k, 11.4 + 0.24 * k, y + 0.16), (12.9, 11.4 + 0.24 * k, y + 0.48), 0.2, 0.03, wood[k])
    _pulley(d, (11.6, 11.18, y + 0.24), 0.24, 0.025, 1, rust, 14)

    # ---- upstairs: the sacks and the bolter
    g, d, r, y, hc = hall('Склад мешков')
    u, v = 27.6, 9.6                                              # a plansifter that hangs on rods, askew
    for k in range(6):
        k16.box(g, u - 0.8, u + 0.8, v - 0.8, v + 0.8, y + 0.62 + 0.17 * k, y + 0.775 + 0.17 * k, wood[k % 3])
    for a in (-0.72, 0.72):
        for b in (-0.88, 0.88):
            k16.beam(d, (u + a, v + b, y + 0.55), (u + a, v + b, y + hc - 0.29), 0.03, 0.03, iron)
    for a in (-0.72, 0.72):
        k16.beam(d, (u + a, v - 0.90, y + 0.585), (u + a, v + 0.90, y + 0.585), 0.07, 0.06, iron)
    pile(g, 23.0, 2.4, y, 0, (4, 3, 2))
    pile(g, 25.6, 1.7, y, 0, (3, 2))
    for k in range(7):                                            # empty sacks, folded
        k16.box(d, 22.0 + 0.02 * (k % 3), 22.75 + 0.02 * (k % 2), 11.7 + 0.015 * (k % 2), 12.25 + 0.012 * (k % 3), y + 0.004 + 0.032 * k, y + 0.034 + 0.032 * k, jute[k % 4])
    crate(g, 29.8, 2.2, y, 0.8, 0.55, 0.4, 0.1)
    crate(g, 29.7, 2.25, y + 0.42, 0.8, 0.55, 0.4, -0.06)
    k16.cylinder(d, 30.2, 5.4, y, y + 0.11, 0.42, belt, 18)                                                                    # a belt in a coil
    k16.cylinder(d, 30.2, 5.4, y + 0.11, y + 0.116, 0.10, dark, 10)
    g, d, r, y, hc = hall('Зерновой этаж')
    k16.box(g, 6.3, 7.9, 9.6, 11.2, y, y + 0.05, old)                                                                         # the hatch over the store
    k16.beam(d, (7.1, 9.65, y + 0.075), (7.1, 9.95, y + 0.075), 0.03, 0.03, iron)
    k16.box(g, 6.94, 7.26, 6.9, r.v1 - 0.002, y + hc - 0.62, y + hc - 0.32, old)                                              # the beam of the hoist
    _pulley(d, (7.1, 10.4, y + hc - 0.86), 0.19, 0.045, 0, rust, 14)
    for s in (-1, 1):
        k16.beam(d, (7.1, 10.4 + s * 0.19, y + hc - 0.86), (7.1, 10.4 + s * 0.19, y + (0.9 if s < 0 else 1.6)), 0.018, 0.018, rope)
    k16.beam(d, (7.1, 10.21, y + 0.9), (7.1, 10.21, y + 0.74), 0.05, 0.05, iron)
    heap(d, 3.2, 3.4, y, 1.3, 0.35, A('in_fabric', '#b0955c'))
    heap(d, 10.9, 10.8, y, 0.8, 0.07, flour)
    pile(g, 11.4, 2.0, y, 0, (4, 2))
    pile(g, 2.2, 11.2, y, 1, (3, 2))
    for k in range(4):
        k16.beam(d, (0.42 + 0.05 * k, 7.4 + 0.2 * k, y + 0.02), (0.36 + 0.03 * k, 7.6 + 0.2 * k, y + 2.2), 0.03, 0.17, wood[k % 3])
    crate(g, 12.9, 6.4, y, 0.75, 0.5, 0.38, 0.5)
    # joists under the boards of all halls and planks on the upper floor
    for name in halls:
        g, d, r, y, hc = hall(name)
        n = max(2, round((r.u1 - r.u0) / 0.95))
        m = (r.v0 + r.v1) / 2
        for k in range(1, n):
            a = r.u0 + (r.u1 - r.u0) * k / n
            for b0, b1 in ((r.v0 - 0.01, m - 0.121), (m + 0.121, r.v1 + 0.01)):
                k16.box(d, a - 0.055, a + 0.055, b0, b1, y + hc - 0.17, y + hc + 0.01, old, skip=('+z',))
