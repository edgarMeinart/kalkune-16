"""The outbuildings of the yards: sheds and garages of a Latvian yard of 2011 that still looks as in the USSR. They take the
place of the boxes of the base tile round the detailed houses. `Sheds` is a base class of `House` in build_detail.py.

Nobody enters them: walls to the ground, a roof, plank doors or garage leaves on the face of the wall, at most one small
window with a dark pane that is a part of the wall (no pane and no room for the client). Everything is chosen by a hash of
the id. The aim is 100 to 300 triangles: there are thousands of them.
"""
import math
import random

import detail_furn as furn
import detail_tex as tex
import numpy as np
from detail_geo import ROOF_T, SIDES, Side, k16, union
from geo import inside

A = tex.alias
h01 = furn.h01

OUT = 0.22                  # the overhang of the roof
OLD_WOOD = ('#857c6f', '#776d60', '#6a6054', '#8f8472', '#7b6b56')
OLD_PAINT = ('#5f6b52', '#7a4a36', '#6b6f5c', '#7d6a45', '#686c67')
DOOR = ('#5a6b55', '#6e4a34', '#7a7466', '#646b69', '#75493c', '#6b6455')


def spec_of(b, near):
    """The fields that `House` needs. near: [(outline, true for a house)] of the buildings round it."""
    bid = b['id']
    pick = lambda what, seq: seq[int(h01(bid, what) * len(seq)) % len(seq)]
    cx, cz, ang, ln, wd = b['rect']
    garage = b['type'] == 'garage'
    axes = [(math.cos(ang), math.sin(ang)), (-math.cos(ang), -math.sin(ang)), (-math.sin(ang), math.cos(ang)), (math.sin(ang), -math.cos(ang))]
    house = min((math.dist((cx, cz), np.mean(q, 0)), *np.mean(q, 0)) for q, h in near if h) if any(h for _, h in near) else (1, cx, cz + 1)
    best = None
    for k, n in enumerate(axes):
        dep, wide = (ln, wd) if k < 2 else (wd, ln)
        t = (-n[1], n[0])
        pts = [(cx + n[0] * (dep / 2 + d) + t[0] * wide * s, cz + n[1] * (dep / 2 + d) + t[1] * wide * s) for d in (0.4, 1.1) for s in (-0.3, 0.0, 0.3)]
        shut = sum(any(inside(q, *p) for q, _ in near) for p in pts)
        along = wide / (wide + dep)
        want = (1 - along if garage and max(ln, wd) < 9 else along)      # one garage has its leaves in the gable; a row along the front
        face = ((house[1] - cx) * n[0] + (house[2] - cz) * n[1]) / max(house[0], 1e-6)
        c = shut * 2 - want * 1.5 - face * 0.5 + 0.3 * h01(bid, 'front', k)
        if best is None or c < best[0]:
            best = (c, n, wide, dep)
    _, n, L, W = best
    r = h01(bid, 'wall')
    if b['style'] in ('wall_silicate', 'wall_panel') or garage:
        mat = 'silicate' if r < 0.55 else 'brick_red' if r < 0.78 else 'sheet' if r < 0.88 else 'boards_v'
    else:
        mat = 'boards_v' if r < 0.55 else 'boards_h' if r < 0.80 else 'tar' if r < 0.92 else 'sheet' if r < 0.96 else 'silicate'
    colour = {'silicate': pick('c', ('#cfcabb', '#c2bdae', '#d6d1c4')), 'brick_red': pick('c', ('#9a5442', '#8d4a3b', '#a4604a')), 'tar': '#35302b',
              'sheet': pick('c', ('#7e8683', '#7a5f4e', '#66705f'))}.get(mat) or (pick('c', OLD_WOOD) if h01(bid, 'paint') < 0.7 else pick('c', OLD_PAINT))
    flat = b['roof'] == 'flat'
    shape = 'shed' if flat or h01(bid, 'shape') < (0.55 if min(L, W) < 4.5 else 0.2) else 'gable'
    r = h01(bid, 'roof')
    roof = 'felt' if flat and r < 0.7 else 'slate' if r < 0.58 else 'felt' if r < 0.82 else 'metal'
    rc = {'slate': pick('rc', ('#8e908c', '#7f827d', '#9a9b95')), 'felt': pick('rc', ('#3b3835', '#4a453f')), 'metal': pick('rc', ('#7d5743', '#8a6a55', '#6f6a62'))}[roof]
    return dict(id=bid, outbuilding=True, inferred=True, visible=False, kind='house', storeys=1, attic=False, wall=dict(mat=mat, colour=colour, colour2=None, wear=3), plinth_h=0.0,
                roof=dict(shape=shape, mat=roof, colour=rc, ridge='along' if L >= W else 'across', chimneys=0), frame_colour=pick('frame', ('#b9b4a6', '#8a8274', '#6a5f50')),
                nalichnik=False, facades=[dict(side=s, win=[], door=None, balcony=[], inferred=True) for s in SIDES], features=[], fence=None, plants=[], entrances=1,
                street_normal=list(n), length=L, width=W)


def _dist(p, a, b):
    d = (b[0] - a[0], b[1] - a[1])
    t = min(1.0, max(0.0, ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / max(1e-9, d[0] ** 2 + d[1] ** 2)))
    return math.dist(p, (a[0] + t * d[0], a[1] + t * d[1]))


class Sheds:
    def _shed_heights(self, above):
        """The eave and the slope from the measured height (`above` the ground at the front), else a usual one."""
        s, bid = self.spec, self.bid
        self.ridge_along = s['roof']['ridge'] == 'along'
        if s.get('open'):
            self.ridge_along, self.pitch = True, s['open'][2]
            self.sh = self.eave = round((above or 4.5) - ROOF_T - self.pitch * self.W, 3)
            return
        most = 2.4 + 0.45 * min(self.L, self.W)         # the scan of a small shed often has the crown of a tree over it
        top = min(above, most, 7.0) if above and above > 1.9 else 2.75 + 0.6 * h01(bid, 'top')
        low = 1.95 if self.b['type'] == 'shed' else 2.1
        if s['roof']['shape'] == 'shed':
            self.pitch = 0.07 if self.b['roof'] == 'flat' else 0.10 + 0.10 * h01(bid, 'pitch')
            run = self.W                    # it rises to the front: `_planes` with a ridge along
            self.ridge_along = True
        else:
            self.pitch = 0.42 + 0.25 * h01(bid, 'pitch')
            run = (self.W if self.ridge_along else self.L) / 2
        self.eave = top - ROOF_T - self.pitch * run
        if self.eave < low:
            self.pitch = max(0.05, (top - ROOF_T - low) / run)
            self.eave = low
        self.sh = self.eave = round(self.eave, 3)

    def _shed(self):
        s = self.spec
        wall = s['wall']
        self.t, self.plan, self.types, self.holes = 0.12, None, [], []
        self.planes, self.chim, self.main_planes, self.dormers, self.rid = None, [], {}, [], {}
        self.wood = wall['mat'] in ('boards_v', 'boards_h', 'tar')
        mat = {'silicate': 'ex_brick_silicate', 'brick_red': 'ex_brick_red', 'sheet': 'ex_roof_metal', 'tar': 'ex_boards_v'}.get(wall['mat']) or 'ex_' + wall['mat']
        if mat == 'ex_boards_v' and wall['mat'] != 'tar' and h01(self.bid, 'peel') < 0.35:
            mat = 'ex_boards_peel'
        self.wall_mat, self.trim = A(mat, wall['colour']), A('ex_trim', s['frame_colour'])
        self.rect = (0.0, 0.0, self.L, self.W)
        if s.get('hidden'):                 # a part of another house: only its box in the base tile must go
            y = self.gmin - self.y0 - 1.0
            self.geo['solid'].poly([(0.3, 0.3, y), (0.6, 0.3, y), (0.6, 0.6, y), (0.3, 0.6, y)], 'dt_ex_concrete', (0, 0, 1))
            self.annex = []
            return self
        if s.get('open'):
            return self._open_roof()
        planes = self._planes(self.rect, s['roof']['shape'], self.eave)
        self._shed_body(self.rect, planes, dict.fromkeys(SIDES, OUT), ())
        for i, rect, c, depth in self._annex_rects():
            t = 0.16
            ye = max(1.6, min(self.eave - 0.10, self._under(planes, *Side(c or 'back', self.rect).P(0.0, -OUT, 0)[:2]) - 0.05) - t * depth - ROOF_T - 0.07 * i)
            u0, v0, u1, v1 = rect
            far = {'left': 'right', 'right': 'left', 'street': 'back', 'back': 'street'}.get(c, 'back')
            plane = {'street': (ye - t * v0, 0, t), 'back': (ye + t * v1, 0, -t), 'left': (ye - t * u0, t, 0), 'right': (ye + t * u1, -t, 0)}[far]
            # a wing that is wider than the contact with the main body has a wall there too: the rest of it lies in that body
            k = 1 if c in ('left', 'right') else 0
            wide = c and (rect[k] < self.rect[k] - 0.01 or rect[k + 2] > self.rect[k + 2] + 0.01)
            self._shed_body(rect, [plane], {n: (0.02 if wide else -0.01) if n == c else 0.16 + 0.011 * i for n in SIDES}, (c,) if c and not wide else ())
        self._shed_front(planes)
        return self._cleaned()

    def _open_roof(self):
        """A roof on steel posts along its two long sides. No post in a lane that runs under it."""
        self.annex = []
        g, steel = self.geo['solid'], A('ex_metal', '#6d7376')
        kind, colour, _ = self.spec['open']
        u0, v0, u1, v1 = self.rect
        planes = self._planes(self.rect, 'shed', self.eave)
        self._roof_pieces([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], planes, A('ex_roof_' + kind, colour))
        at = lambda x, z: tuple((x - self.O[0]) * q[0] + (z - self.O[1]) * q[1] for q in (self.U, self.Vd))
        lanes = [[at(*p) for p in r] for r in self.spec['lanes']]
        n = max(1, math.ceil((self.L - 0.6) / 5.0))
        for v in (v0 + 0.3, v1 - 0.3):
            spots = []
            for i in range(n + 1):
                u = u0 + 0.3 + (self.L - 0.6) * i / n
                free = lambda x: min((_dist((x, v), a, b) for r in lanes for a, b in zip(r, r[1:])), default=9.0)
                x = max((min(max(u + 0.2 * k, u0 + 0.3), u1 - 0.3) for k in range(-8, 9)), key=lambda x: min(free(x), 2.4) - 0.05 * abs(x - u))
                if all(abs(x - q) > 1.0 for _, q in spots):
                    spots.append((free(x), x))
            keep = [x for f, x in spots if f > 1.4]
            y = self._under(planes, (u0 + u1) / 2, v) - 0.02
            for x in keep if len(keep) > 1 else [x for _, x in spots]:
                k16.box(g, x - 0.08, x + 0.08, v - 0.08, v + 0.08, self.ground_at(x, v) - 0.4, y - 0.18, steel, skip=('-z', '+z'))
            k16.box(g, u0 + 0.05, u1 - 0.05, v - 0.06, v + 0.06, y - 0.18, y, steel)
        return self._cleaned()

    def _shed_body(self, rect, planes, out, skip):
        g = self.geo['solid']
        rs = self.spec['roof']
        foot = self.gmin - self.y0 - 0.5
        self.bodies.append((rect, [((-gu, -gv, 1), c + ROOF_T / 2) for c, gu, gv in planes]))
        gable = None
        if len(planes) > 1 and not self.wood and h01(self.bid, 'gable') < 0.5:
            gable = A('ex_boards_v', OLD_WOOD[int(h01(self.bid, 'gc') * len(OLD_WOOD))])
        for n in SIDES:
            if n in skip:
                continue
            sd = Side(n, rect)
            cuts = [sd.lo] + sorted(a for a in self._breaks(planes, sd) if sd.lo + 0.01 < a < sd.hi - 0.01) + [sd.hi]
            top = [sd.P(a, 0, self._under(planes, *sd.P(a, 0, 0)[:2]) + 0.02) for a in cuts]
            if gable and len(cuts) > 2:
                y = min(p[2] for p in top) - 0.02
                sd.quad(g, sd.lo, sd.hi, 0, foot, y, self.wall_mat)
                g.poly([sd.P(sd.lo, 0, y), sd.P(sd.hi, 0, y)] + top[::-1], gable, sd.n)
            else:
                g.poly([sd.P(sd.lo, 0, foot), sd.P(sd.hi, 0, foot)] + top[::-1], self.wall_mat, sd.n)
        u0, v0, u1, v1 = rect
        R = [(u0 - out['left'], v0 - out['street']), (u1 + out['right'], v0 - out['street']), (u1 + out['right'], v1 + out['back']), (u0 - out['left'], v1 + out['back'])]
        mat = A('ex_roof_' + rs['mat'], rs['colour'])
        self._roof_pieces(R, planes, mat)
        if len(planes) > 1:                 # two strips over the ridge
            along = self.ridge_along
            q = (lambda a, x: (a, x)) if along else (lambda a, x: (x, a))
            a0, a1, m = (R[0][0], R[1][0], (v0 + v1) / 2) if along else (R[0][1], R[2][1], (u0 + u1) / 2)
            cap = A('ex_metal', '#77736b')
            y = lambda x: self._under(planes, *q((a0 + a1) / 2, x)) + ROOF_T + 0.02
            for s in (-1, 1):
                self.geo['deco'].poly([(*q(a0 - 0.02, m), y(m)), (*q(a1 + 0.02, m), y(m)), (*q(a1 + 0.02, m + s * 0.14), y(m + s * 0.14)), (*q(a0 - 0.02, m + s * 0.14), y(m + s * 0.14))], cap, (0, 0, 1))

    def _shed_front(self, planes):
        """Doors, a window, and what stands about."""
        d, bid = self.geo['deco'], self.bid
        rnd = random.Random(bid * 7 + 1)
        sd = Side('street', self.rect)
        garage = self.b['type'] == 'garage'
        head = min(self._under(planes, u, 0.0) for u in (0.3, self.L / 2, self.L - 0.3)) - 0.16
        w = min(2.5 if garage else 0.95, self.L - 0.5)
        ht = min(2.15 if garage else 1.85, head)
        # a long one is a row of stalls
        step = 3.6 if garage else 3.0
        n = max(1, min(8, int(self.L / step))) if self.L > 2 * step else 1
        places = [self.L * (i + 0.5) / n for i in range(n)] if n > 1 or garage or self.L < 2.4 else [self.L * rnd.choice((0.3, 0.5, 0.7))]
        busy = []
        for a in places:
            a = min(max(a, w / 2 + 0.2), self.L - w / 2 - 0.2)
            if self._covered(sd, a - w / 2, a + w / 2):
                continue
            yb = max(0.02, max(self.ground_at(a + e * w / 2, -0.1) for e in (-1, 0, 1)) + 0.03)
            if ht - yb < 1.2:
                continue
            busy.append((a - w / 2 - 0.1, a + w / 2 + 0.1))
            m = rnd.choice(DOOR)
            steel = garage and rnd.random() < 0.5
            face, bat = A('ex_metal' if steel else 'ex_boards_v', m), A('ex_metal' if steel else 'ex_trim', m)
            parts = [(a - w / 2, a - 0.006), (a + 0.006, a + w / 2)] if garage else [(a - w / 2, a + w / 2)]
            for a0, a1 in parts:
                sd.box(d, a0, a1, -0.04, 0, yb, ht, face, skip=('in',))
                for y in (yb + 0.22, ht - 0.34):
                    sd.box(d, a0 + 0.05, a1 - 0.05, -0.058, -0.04, y, y + 0.11, bat, skip=('in',))
            sd.box(d, a - w / 2 - 0.1, a + w / 2 + 0.1, -0.05, 0, ht + 0.012, ht + 0.11, self.trim, skip=('in',))
            if not steel:                   # the hasp with its lock
                q = a if garage else a + w / 2 - 0.12
                sd.box(d, q - 0.05, q + 0.05, -0.066, -0.04, yb + 0.86, yb + 0.95, A('ex_metal', '#3a3733'), skip=('in',))
        if not garage and rnd.random() < 0.55:
            self._shed_window(rnd, busy)
        x = rnd.random()
        if x < 0.16:                        # firewood under the eave of the back
            sb = Side('back', self.rect)
            a = self.L * rnd.uniform(0.35, 0.65)
            ln = min(2.4, self.L - 0.6)
            if not self._covered(sb, a - ln / 2, a + ln / 2):
                yg = min(self.ground_at(*sb.P(a + e * ln / 2, -0.3, 0)[:2]) for e in (-1, 1))
                self.geo['solid'].keep = 1
                sb.box(self.geo['solid'], a - ln / 2, a + ln / 2, -0.42, -0.03, yg - 0.1, yg + rnd.uniform(0.7, 1.3), A('ex_log', '#8a7658'), skip=('-z',))
                self.geo['solid'].keep = 0
        elif x < 0.30:                      # an iron stove pipe
            u, v = self.L * rnd.choice((0.27, 0.73)), self.W * rnd.choice((0.3, 0.7))
            y = self._under(planes, u, v)
            k16.cylinder(d, u, v, y - 0.05, y + ROOF_T + rnd.uniform(0.6, 1.0), 0.06, A('ex_metal', '#5a4a40'), 6)
        elif x < 0.50:                      # a sheet of tin nailed over a hole
            sb = Side(rnd.choice(('left', 'right')), self.rect)
            a = sb.lo + sb.len * rnd.uniform(0.35, 0.65)
            if sb.len > 2 and not self._covered(sb, a - 0.5, a + 0.5):
                y = rnd.uniform(0.35, 0.7)
                sb.box(d, a - rnd.uniform(0.3, 0.45), a + 0.4, -0.012, 0, y, y + rnd.uniform(0.5, 0.8), A('ex_roof_metal', rnd.choice(('#7d5743', '#8b8f8d'))), skip=('in',))

    def _shed_window(self, rnd, busy):
        d = self.geo['deco']
        sides = [n for n in ('left', 'right', 'street') if Side(n, self.rect).len > 1.8]
        rnd.shuffle(sides)
        for n in sides:
            sd = Side(n, self.rect)
            a, w, y0, y1 = (sd.lo + sd.hi) / 2 + rnd.uniform(-0.2, 0.2), 0.62, 1.05, 1.55
            if y1 + 0.15 > self.eave or self._covered(sd, a - 0.5, a + 0.5) or (n == 'street' and any(q[0] < a + 0.5 and a - 0.5 < q[1] for q in busy)):
                continue
            a0, a1, b = a - w / 2, a + w / 2, 0.055
            wallbox = [sd.b6(sd.lo - 1, sd.hi + 1, 0, 1, 0, 9)]
            bars = [(a0 - b, a0, y0 - b, y1 + b), (a1, a1 + b, y0 - b, y1 + b), (a0, a1, y1, y1 + b), (a0, a1, y0 - b, y0)]
            union(d, [(*sd.b6(p, q, -0.035, 0, s, t), self.trim) for p, q, s, t in bars], wallbox)
            if rnd.random() < 0.3:          # nailed up with boards
                for i in range(2):
                    sd.box(d, a0 - 0.08, a1 + 0.08, -0.055, -0.035, y0 + 0.04 + i * 0.25, y0 + 0.20 + i * 0.25, A('ex_boards_h', '#857c6f'), skip=('in',))
            else:
                sd.box(d, a - 0.02, a + 0.02, -0.03, -0.012, y0, y1, self.trim, skip=('in', '-z', '+z'))
            sd.quad(d, a0, a1, -0.012, y0, y1, A('ex_metal', '#15191b'))
            return
