"""The kindergarten beside Ķieģeļu iela 15, house 7398, by hand from the photos of September 2011 and the laser scan: three blocks of
two storeys and a low link that joins them.

A `House` of build_detail.py is one rectangle. Each block and each piece of the link is a `House` of its own here (`Wing`): its
walls, plan, lamps and doors are made and checked as those of any house. `Kita` puts them together to one house with one list of
rooms, panes and doors. Two wings that meet have both their walls, 15 mm apart, and a doorway at the same place in both.

Frame: a = metres to the north, b = metres to the west, from the south-east corner of the bounding rectangle; the "street" side of
each wing is the east side. What only a photo knows is marked `photo`; what no photo shows is made after the parts that they show.
"""
import math
from collections import defaultdict

import detail_furn as furn
import detail_plans as plans
import detail_tex as tex
import numpy as np
from detail_geo import ROOF_T, SIDES, TUCK, DGeo, Side, k16, union

BID = 7398
MOUND = 4432                # the cadastre has the earth cellar as a building: its mound is in the ground, `yard` adds the brick entrance
HAND = {MOUND}
SHEDS = {4397: dict(wall=dict(mat='silicate', colour='#cfccc4', colour2=None, wear=3), roof=dict(shape='shed', mat='felt', colour='#8a6f66', ridge='along', chimneys=0))}     # photo: white brick, torn red felt

A = tex.alias
C0, ANGLE = (523.74, -270.87), -2.9041                  # the middle and the direction of the land register; the scan fits it to 5 cm
A0, B0 = -17.5, -22.6                                   # the corner of the frame in (v, u) of that rectangle
SH, EAVE, SLOPE = 2.95, 5.85, 0.075                     # scan: 6.3 m at the eave, 6.7 m in the middle
LOW = 3.02                                              # the link: 3.5 m
GAP = 0.015
WHITE, GREY = '#e6e5e0', '#8d9194'
YELLOW, RED, BLUE, GREEN, LIME = '#d2c23a', '#a52a36', '#2b4d8a', '#1f6b46', '#cdc648'

W15, W07 = 1.5, 0.7


def win(side, at, colour, floors=(0, 1), w=W15, sill=0.78, h=1.45):
    return [dict(side=side, at=at, floor=f, w=w, sill=sill, h=h, colour=colour[f] if isinstance(colour, tuple) else colour) for f in floors]


def strip(side, at, colour, w=1.05, floors=(0, 1)):
    """A painted band from the ground to the eave with a small window on each floor."""
    return dict(side=side, at=at, w=w, colour=colour), win(side, at, None, floors, W07, 1.15, 0.75)


def turned(rooms, L):
    """The plan seen in a mirror: the stair at the south end."""
    return [(n, k, round(L - a1, 3), b0, round(L - a0, 3), b1) for n, k, a0, b0, a1, b1 in rooms]


def block(name, a0, b0, L, W, link, at, ground, upper, wins, bands, cornice, gable=None):
    return dict(name=name, a0=a0, b0=b0, L=L, W=W, floors=2, eave=EAVE, t=0.30, doors=[(link, at, 'pass', False)], rooms=[ground, upper], wins=wins, bands=bands, cornice=cornice, gable=gable)


def cell(group, sleep, locker, office, wc='Туалетная'):
    """The rooms of one group: locker room, playroom, bedroom, washroom, one small room; the stair beside the locker room."""
    return [(office, 'office', 0.30, 0.30, 4.30, 5.36), (wc, 'bath', 4.42, 0.30, 6.50, 5.36), (group, 'living', 6.62, 0.30, 13.60, 5.36), ('Лестница', 'stair', 13.72, 0.30, 17.25, 5.36),
            (sleep, 'bed', 0.30, 5.48, 9.30, 10.85), (locker, 'hall', 9.42, 5.48, 17.25, 10.85)]


CELL_DOORS = [(5, -1), (5, 3), (5, 2), (2, 1), (2, 4), (4, 0)]
HALL = [('Музыкальный зал', 'living', 0.30, 0.30, 9.30, 10.85), ('Кабинет музработника', 'office', 9.42, 0.30, 13.60, 5.36), ('Лестница', 'stair', 13.72, 0.30, 17.25, 5.36), ('Фойе', 'hall', 9.42, 5.48, 17.25, 10.85)]
HALL_DOORS = [(3, 2), (3, 1), (3, 0)]


def _bands(*rows):
    return [q[0] for q in rows], [w for q in rows for w in q[1]]


def wings():
    LB = 17.75
    out = []
    # A: photo: from the south a yellow window, a lime band, a red window; the gable over the link has a small window under a red panel
    bands, small = _bands(strip('street', 5.55, LIME), strip('street', 16.0, LIME), strip('back', 16.2, LIME))
    w = [*win('street', 3.05, YELLOW), *win('street', 7.65, RED), *win('street', 10.1, YELLOW), *win('street', 12.55, RED),
         *win('back', 1.8, RED), *win('back', 4.6, YELLOW), *win('back', 7.4, RED), *win('back', 11.0, YELLOW), *win('back', 13.6, RED), *win('right', 7.1, None, (1,), 1.0, 1.05, 0.75)]
    out.append(block('A', 0.0, 0.0, 17.55, 11.15, 'right', 6.6, cell('Группа «Солнышко»', 'Спальня', 'Раздевалка', 'Кабинет логопеда'), cell('Группа «Пчёлки»', 'Спальня', 'Раздевалка', 'Методкабинет'),
                     w + small, bands, '#d9a93c', dict(side='right', at=7.1, w=1.0, colour=RED)))
    # B: photo: from the south red, a green band, blue, green, two hidden by thujas, a lime band at the north corner; the north gable is
    # blank, under the blue cornice a door with steel stairs
    bands, small = _bands(strip('street', 3.45, GREEN, floors=()), strip('street', 16.45, LIME), strip('back', 16.45, LIME))
    w = [*win('street', 1.3, RED, (1,)), *win('street', 5.75, (BLUE, BLUE)), *win('street', 8.2, (GREEN, GREEN)), *win('street', 10.85, (BLUE, RED)), *win('street', 13.55, (GREEN, BLUE)),
         *win('back', 1.6, BLUE, (1,)), *win('back', 5.8, GREEN), *win('back', 9.8, BLUE), *win('back', 12.4, RED), *win('back', 14.6, GREEN, w=1.3)]
    cb = lambda *n: [(q[0], q[1], *q[2:]) for q in turned([(n[3], 'office', 2.55, 0.30, 5.40, 5.36), (n[4], 'bath', 0.30, 0.30, 2.43, 5.36), (n[0], 'living', 5.52, 0.30, 13.40, 5.36), ('Лестница', 'stair', 13.52, 0.30, 17.45, 5.36),
                                                           (n[1], 'bed', 0.30, 5.48, 9.30, 10.95), (n[2], 'hall', 9.42, 5.48, 17.45, 10.95)], LB)]
    B = block('B', 19.10, 17.85, LB, 11.25, 'left', 6.4, cb('Группа «Колокольчик»', 'Спальня', 'Раздевалка', 'Изолятор', 'Туалетная'), cb('Группа «Ромашка»', 'Спальня', 'Раздевалка', 'Кабинет психолога', 'Туалетная'),
              w + small, bands, '#2f62ad')
    B['links'] = [(5, -1), (5, 3), (5, 2), (2, 0), (4, 1), (2, 4)]
    out.append(B)
    # C: no photo: after A and B
    bands, small = _bands(strip('street', 5.55, GREEN), strip('street', 16.0, GREEN), strip('back', 16.2, GREEN))
    w = [*win('street', 3.05, BLUE), *win('street', 7.65, GREEN), *win('street', 10.1, RED), *win('street', 12.55, BLUE),
         *win('back', 1.8, GREEN), *win('back', 4.6, BLUE), *win('back', 7.4, RED), *win('back', 11.0, GREEN), *win('back', 13.6, BLUE), *win('right', 7.1, None, (1,), 1.0, 1.05, 0.75)]
    c = block('C', 0.0, 32.25, 17.60, 11.15, 'right', 6.6, cell('Группа «Теремок»', 'Спальня', 'Раздевалка', 'Бельевая'), HALL, w + small, bands, '#a8323c', dict(side='right', at=7.1, w=1.0, colour=GREEN))
    for q in c['rooms']:
        q[:] = [(n, k, a0, b0, 17.30 if a1 == 17.25 else a1, b1) for n, k, a0, b0, a1, b1 in q]
    out.append(c)
    # the link. Photo: the blue door beside the white east end, then a yellow, a red and a blue window
    low = dict(floors=1, eave=LOW, t=0.20, bands=[], cornice=None, gable=None)
    LA = dict(low, name='LA', a0=17.565, b0=1.6, L=5.635, W=16.235, doors=[('right', 2.8, 'glazed', False), ('left', 5.0, 'pass', False), ('back', 0.76, 'pass', False)],
              wins=[*win('right', 7.7, YELLOW, (0,)), *win('right', 10.75, RED, (0,)), *win('right', 13.75, BLUE, (0,))],
              rooms=[[('Коридор', 'corridor', 0.20, 0.20, 1.50, 16.035), ('Вестибюль', 'hall', 1.62, 0.20, 5.435, 4.60), ('Кухня', 'kitchen', 1.62, 4.72, 5.435, 11.80), ('Медкабинет', 'office', 1.62, 11.92, 5.435, 16.035)]],
              links=[(1, -1), (0, -1), (0, 1), (0, 2), (0, 3)])
    LC = dict(low, name='LC', a0=16.95, b0=17.85, L=2.135, W=11.25, doors=[('left', 8.4, 'glazed', False), ('street', 1.375, 'pass', False), ('right', 6.4, 'pass', False), ('back', 1.40, 'pass', False)],
              wins=[*win('left', 2.2, YELLOW, (0,)), *win('left', 5.0, RED, (0,)), *win('left', 10.3, BLUE, (0,), 1.0)], rooms=[[('Галерея', 'corridor', 0.20, 0.20, 1.935, 11.05)]], links=[(0, -1)])
    LL = dict(low, name='LB', a0=17.615, b0=29.115, L=5.585, W=11.385, doors=[('street', 0.735, 'pass', False), ('left', 9.735, 'pass', False)],
              wins=[*win('right', 2.1, YELLOW, (0,)), *win('right', 5.8, RED, (0,)), *win('right', 9.4, BLUE, (0,)), *win('back', 3.4, GREEN, (0,))],
              rooms=[[('Коридор', 'corridor', 0.20, 0.20, 1.50, 11.185), ('Прачечная', 'store', 1.62, 0.20, 5.385, 3.90), ('Кабинет заведующей', 'office', 1.62, 4.02, 5.385, 7.60), ('Комната персонала', 'office', 1.62, 7.72, 5.385, 11.185)]],
              links=[(0, -1), (0, 1), (0, 2), (0, 3)])
    return out + [LA, LC, LL]


def _spec(q):
    floors = []
    for k, rows in enumerate(q['rooms']):
        doors = HALL_DOORS if rows is HALL or rows[0][0] == 'Музыкальный зал' else q.get('links', CELL_DOORS)
        floors.append(dict(level=k, rooms=[dict(name=n, kind=kd, u0=a0, v0=b0, u1=a1, v1=b1, flat=0) for n, kd, a0, b0, a1, b1 in rows], doors=[d for d in doors if k == 0 or min(d) >= 0]))
    return dict(id=BID, addr=None, inferred=False, road=None, street_normal=[-math.cos(ANGLE), -math.sin(ANGLE)], length=q['L'], width=q['W'], visible=True, confidence=1.0, kind='public', storeys=q['floors'],
                attic=False, wall=dict(mat='plaster', colour=WHITE, colour2=None, wear=1), plinth_h=0.35, roof=dict(shape='gable' if q['floors'] > 1 else 'shed', mat='felt', colour=GREY, ridge='along', chimneys=0),
                frame_colour='#f1f1ee', nalichnik=False, features=[], fence=None, plants=[], entrances=1, gable=None, parts=[], bare=[], notes=[], photos=[],
                facades=[dict(side=n, win=[], door=dict(u=0.5, style='glazed', canopy=False, colour=BLUE) if any(d[0] == n for d in q['doors']) else None, balcony=[], inferred=False) for n in SIDES],
                layout=dict(floors=floors))


def _panel(g, sd, a0, a1, y0, y1, holes, mat, e):
    """A flat board of the thickness e on a wall with openings [(a0, a1, y0, y1)]."""
    hs = [h for h in holes if h[0] < a1 and h[1] > a0 and h[2] < y1 and h[3] > y0]
    ac = sorted({a0, a1, *(c for h in hs for c in h[:2] if a0 < c < a1)})
    yc = sorted({y0, y1, *(c for h in hs for c in h[2:] if y0 < c < y1)})
    bx = [(*sd.b6(p, q, -e, 0, r, s), mat) for p, q in zip(ac, ac[1:]) for r, s in zip(yc, yc[1:]) if not any(h[0] < (p + q) / 2 < h[1] and h[2] < (r + s) / 2 < h[3] for h in hs)]
    union(g, bx, [sd.b6(sd.lo - 1, sd.hi + 1, 0, 0.2, y0 - 1, y1 + 1)])


_CLASS = {}


def _wing_class(House):
    if House in _CLASS:
        return _CLASS[House]

    class Wing(House):
        floor0 = None                       # the height of the floor of all wings
        t = property(lambda self: self.q['t'], lambda self, v: None)           # the link has thin walls: known before the plan is made

        def __init__(self, q, ground):
            self.q, self.porch = q, []
            c, s = math.cos(ANGLE), math.sin(ANGLE)
            u, v = q['b0'] + q['W'] / 2 + B0, q['a0'] + q['L'] / 2 + A0
            x, z = C0[0] + u * c - v * s, C0[1] + u * s + v * c
            ring = [[x + p * c - r * s, z + p * s + r * c] for p, r in ((-q['W'] / 2, -q['L'] / 2), (q['W'] / 2, -q['L'] / 2), (q['W'] / 2, q['L'] / 2), (-q['W'] / 2, q['L'] / 2))]
            super().__init__(dict(id=BID, pts=ring, rect=[x, z, ANGLE, q['W'], q['L']], area=q['W'] * q['L'], h=None, type='public', levels=q['floors'], roof='flat', style='wall_plaster', spec_=_spec(q)), ground)
            self.enter, self.style = True, 'soviet'

        def _heights(self, ground):
            super()._heights(ground)
            if self.floor0 is not None:
                self.y0 = self.floor0
            self.sh, self.eave, self.ridge_along = SH, self.q['eave'], True

        def _rooms_taken(self):
            return False

        def _near_rings(self):              # the land register has this house twice, and the wings touch each other
            return []

        def openings(self):
            W, sides = [], {n: Side(n, (0, 0, self.L, self.W)) for n in SIDES}
            for w in self.q['wins']:
                sd = sides[w['side']]
                W.append((plans.Win(w['side'], w['floor'], round(w['at'] - w['w'] / 2, 3), round(w['at'] + w['w'] / 2, 3), w['sill'], w['h']), 'plastic' if w['w'] > 0.8 else 'one_sash'))
                assert sd.lo < w['at'] < sd.hi
            return W, list(self.q['doors']), []

        def build(self):
            super().build()
            if not self.plan or self.plan.template != 'HERO':
                raise ValueError(f'house {BID}: the plan of wing {self.q["name"]} does not work: {self.notes}')
            self._paint()
            return self

        # ---- the shell
        def _depths(self, h):
            if h['kind'] == 'door' and h['style'] == 'pass':
                return 0.0, 0.0                     # the whole depth is seen from inside
            return super()._depths(h)

        def _shell(self, rect, holes, attic=(), **kw):
            if self.storeys > 1:
                planes, out = [(self.eave, 0.0, SLOPE), (self.eave + SLOPE * self.W, 0.0, -SLOPE)], dict(street=0.13, back=0.13, left=0.06, right=0.06)
            else:                                   # falls to the north; at a joint its edge ends in the wall of the block
                n = self.q['name']
                e = self.eave - (0.045 if n == 'LC' else 0.0)
                planes, out = [(e + 0.02 * self.L, -0.02, 0.0)], dict(left=0.10, right=0.12, street=0.12, back=0.12)
                out.update({'LA': dict(back=0.004), 'LB': dict(street=0.004), 'LC': dict(right=0.08)}[n])
            super()._shell(rect, holes, (), plinth_out={'LA': 0.031, 'LC': 0.008, 'LB': 0.022}.get(self.q['name'], 0.04), foot={'LA': -0.062, 'LC': -0.074, 'LB': -0.086}.get(self.q['name'], -0.05), roof=dict(shape='gable', planes=planes, out=out))
            self.planes, self.main_planes, self.dormers, self.chim = planes, {}, [], []

        def _pitched(self, rect, planes, roof):
            o = roof['out']
            u0, v0, u1, v1 = rect
            self._roof_pieces([(u0 - o['left'], v0 - o['street']), (u1 + o['right'], v0 - o['street']), (u1 + o['right'], v1 + o['back']), (u0 - o['left'], v1 + o['back'])], planes, A('ex_roof_felt', GREY))

        def _door(self, sd, h):
            if h['style'] != 'pass':
                return super()._door(sd, h)
            d, b, t = self.geo['deco'], 0.05, self.t
            a0, a1, y0, y1 = h['a0'], h['a1'], h['y0'], h['y1']
            mine = self.q['floors'] > 1 or self.q['name'] == 'LC' and h['side'] != 'right'             # one of the two walls has the leaf and the lining
            if not mine:
                return
            self._lattice(d, sd, [(a0, a0 + b, y0, y1), (a1 - b, a1, y0, y1), (a0 + b, a1 - b, y1 - b, y1)], -0.022, t + 0.012, A('in_enamel', '#e4e1d6'), (a0, a1, y0, y1))
            sd.box(d, a0 + b, a1 - b, -0.022, 0.03, y0 + 0.0, y0 + 0.014, A('in_wood_dark', '#5e3820'), skip=('-z', 'lo', 'hi'))
            dr = h['door']
            s = dr.hinge
            hinge = (dr.u if dr.axis == 'u' else dr.v) + s * (b + 0.004)
            end = hinge + s * (dr.w - 2 * b - 0.008)
            line = sd.P(0, t - 0.02, 0)[1 if sd.along_u else 0]
            self._leaf(sd.along_u, hinge, end, line, y0 + 0.02, y1 - y0 - b - 0.026, 0.038, sd.inw, 'inner_glazed', '#e6e2d6', 'wood', self.rooms[h['room']]['c'], [h['room'], -1], False)

        def _features(self, holes):
            pass

        def _paint(self):
            """Painted boards round the windows and bands on the facade, the cornices, rain pipes, the vents on the ridge."""
            d = self.geo['deco']
            d.part = 0
            q, g = self.q, self.geo['solid']
            colours = {(w['side'], w['floor'], round(w['at'], 2)): w['colour'] for w in q['wins']}
            for n in SIDES:
                sd = Side(n, self.rect)
                hs = [(h['a0'], h['a1'], h['y0'], h['y1']) for h in self.holes if h['side'] == n]
                for h in self.holes:
                    c = colours.get((n, h.get('floor'), round((h['a0'] + h['a1']) / 2, 2))) if h['side'] == n and h['kind'] == 'win' else None
                    if c:
                        e = 0.17
                        _panel(d, sd, h['a0'] - e, h['a1'] + e, h['y0'] - e, h['y1'] + e, hs, A('ex_trim', c), 0.03)
                for z in q['bands']:
                    if z['side'] == n:
                        top = self._under(self.planes, *sd.P(z['at'], 0, 0)[:2]) - 0.03
                        low = LOW + 0.35 if q['name'] == 'B' and z['at'] < 5.0 else 0.0
                        _panel(d, sd, z['at'] - z['w'] / 2, z['at'] + z['w'] / 2, low, top, hs, A('ex_trim', z['colour']), 0.012)
            z = q['gable']
            if z:                                                       # photo: the red panel from the small window to the cornice
                sd = Side(z['side'], self.rect)
                h = next(h for h in self.holes if h['side'] == z['side'] and h['kind'] == 'win')
                _panel(d, sd, h['a0'] - 0.05, h['a1'] + 0.05, h['y1'], self._under(self.planes, *sd.P(z['at'], 0, 0)[:2]) - 0.12, [], A('ex_trim', z['colour']), 0.02)
            if q['name'] == 'LA':                                       # photo: a red board under the roof of the white end
                sd = Side('street', self.rect)
                _panel(d, sd, sd.lo + 0.02, sd.hi - 0.02, LOW - 0.30, LOW - 0.10, [], A('ex_trim', RED), 0.02)
            if q['cornice']:
                m = A('ex_metal', q['cornice'])
                for n in ('left', 'right'):
                    sd = Side(n, self.rect)
                    rim = [(v, self._under(self.planes, 0, v)) for v in (-0.16, self.W / 2, self.W + 0.16)]
                    P = lambda q, k, dy: sd.P(q[0], -k, q[1] + dy)
                    lo, hi, near, far = -0.10, ROOF_T + 0.04, 0.066, 0.092
                    for p_, q_ in zip(rim, rim[1:]):
                        d.poly([P(p_, far, lo), P(q_, far, lo), P(q_, far, hi), P(p_, far, hi)], m, sd.n)
                        d.poly([P(p_, near, lo), P(q_, near, lo), P(q_, near, hi), P(p_, near, hi)], m, tuple(-c for c in sd.n))
                        for dy, nz in ((lo, -1), (hi, 1)):
                            d.poly([P(p_, near, dy), P(q_, near, dy), P(q_, far, dy), P(p_, far, dy)], m, (0, 0, nz))
                    for e, nv in ((rim[0], -1), (rim[-1], 1)):
                        d.poly([P(e, near, lo), P(e, far, lo), P(e, far, hi), P(e, near, hi)], m, (0, nv, 0))
                pipe = A('ex_metal', '#a9adae')
                for n, at in (('street', 6.42 if q['name'] != 'B' else 4.28), ('back', 15.3)):         # photo: a pipe beside the band
                    sd = Side(n, self.rect)
                    yb = self.ground_at(*sd.P(at, -0.1, 0)[:2]) + 0.2 if not (q['name'] == 'B' and at < 4.5) else LOW + 0.35
                    p = sd.P(at, -0.095, 0)
                    k16.cylinder(d, p[0], p[1], yb, self.eave - 0.02, 0.045, pipe, 8)
                    for y in (yb + 0.5, self.eave - 0.8):
                        sd.box(d, at - 0.06, at + 0.06, -0.06, 0, y, y + 0.03, pipe, skip=('in',))
                for t in (0.22, 0.5, 0.78):                             # scan, orthophoto: boxes of the vents along the ridge
                    a, r = self.L * t, self._under(self.planes, 0, self.W / 2)
                    union(g, [(a - 0.35, a + 0.35, self.W / 2 - 0.22, self.W / 2 + 0.22, r - 0.2, r + 0.55, A('ex_plaster', '#d9d8d2')), (a - 0.41, a + 0.41, self.W / 2 - 0.28, self.W / 2 + 0.28, r + 0.55, r + 0.60, A('ex_metal', GREY))],
                          [(a - 1, a + 1, 0, self.W, r - 1, r - 0.1)])

        # ---- the rooms
        def _curtains(self, sd, h, f1):
            r = self.rooms[h['room']]
            if r.get('kind') in ('living', 'bed', 'office', 'kitchen') and h['a1'] - h['a0'] > 0.9:
                self.kind = 'house'                 # curtains as in a flat
                super()._curtains(sd, h, f1)
                self.kind = 'public'

        def _finish(self, r):
            pick = lambda what, seq: seq[int(furn.h01(BID, self.q['name'], r.name, r.kind, what) * len(seq)) % len(seq)]
            white = A('in_whitewash', '#e9e6dc')
            if r.name == 'Музыкальный зал':
                return A('in_paint', '#d8c79a'), white, 1.25, 'dt_in_floor_parquet', white
            if r.kind == 'living':
                return A('in_paint', pick('g', ('#e2c869', '#a9c98a', '#8fbcd0', '#e0a98a'))), white, 1.25, A('in_floor_planks', '#a8703c'), white
            if r.kind == 'bed':
                return A('in_wall_floral', pick('b', ('#cfdce0', '#e2d7bf', '#d6dfc6'))), None, 0, A('in_floor_planks', '#94602f'), white
            if r.kind == 'bath' or r.kind == 'kitchen' or r.name in ('Прачечная', 'Медкабинет', 'Изолятор'):
                return A('in_tile', pick('t', ('#dfe9ea', '#dbe6d6', '#ece4cf'))), white, 1.55, 'dt_in_floor_tile', white
            if r.kind == 'office':
                return A('in_wall_stripe', pick('o', ('#dbd3bb', '#cfd6c8'))), None, 0, 'dt_in_floor_lino_brown', white
            if r.kind == 'stair':
                return A('in_paint', '#8fb0a0'), white, 1.5, A('in_concrete', '#96928a'), white
            return A('in_paint', '#c9b878' if r.kind == 'hall' else '#a7c0b4'), white, 1.35, 'dt_in_floor_lino', white

        def _room(self, fl, i, r, *a):
            room = super()._room(fl, i, r, *a)
            if r.kind in ('living', 'bed', 'hall'):
                room['k'] = 'fluor_flat' if r.kind == 'living' else 'plafond'
            return room

        def _furnish(self, fl, i, r, room, y, hc, opens_dn):
            if r.kind not in ('living', 'bed', 'hall', 'bath'):
                return super()._furnish(fl, i, r, room, y, hc, opens_dn)
            kind, r.kind = r.kind, 'loggia'         # only the description of the room, no pieces of a flat
            super()._furnish(fl, i, r, room, y, hc, opens_dn)
            r.kind = kind
            G = self.chunks[r.chunk]
            for g in (G['deco'], G['col']):
                g.part, g.keep = self.rid[(fl.level, i)], 0
            Pieces(self, r, room, y).fill(kind)

    _CLASS[House] = Wing
    return Wing


# ----------------------------------------------------------------------------- the furniture of small people

BRIGHT = ('#c9463c', '#e0b93a', '#4f8f4c', '#3f74ad', '#d9803a', '#8a62a0')
LIGHT_WOOD = '#c99a5c'


class Pieces:
    """Places by rule in one room: nothing before a door, nothing high before a window, 0.7 m between the rows."""

    def __init__(self, h, r, room, y):
        self.h, self.r, self.y, self.room = h, r, y, room
        self.d, self.col = h.chunks[r.chunk]['deco'], h.chunks[r.chunk]['col']
        self.rnd = np.random.default_rng(int(furn.h01(BID, h.q['name'], r.name, round(y, 1)) * 1e9))
        self.taken = []
        R = room['furn']
        for q in R.openings:
            lo, hi, a, b = q['lo'] - 0.12, q['hi'] + 0.12, *sorted((q['line'], q['line'] + q['sign'] * 1.05))
            self.taken.append((lo, a, hi, b) if q['axis'] == 1 else (a, lo, b, hi))
        self.windows = [((q['lo'] - 0.05, q['hi'] + 0.05), q['axis'], q['line'], q['sill']) for q in R.windows]

    def free(self, u0, v0, u1, v1, top=0.6, gap=0.0):
        r = self.r
        if u0 < r.u0 + 0.015 or v0 < r.v0 + 0.015 or u1 > r.u1 - 0.015 or v1 > r.v1 - 0.015:
            return False
        for (lo, hi), axis, line, sill in self.windows:
            q = (lo, line - 0.5, hi, line + 0.5) if axis == 1 else (line - 0.5, lo, line + 0.5, hi)
            if top > sill + 0.05 and u0 < q[2] and u1 > q[0] and v0 < q[3] and v1 > q[1]:
                return False
        return not any(u0 - gap < q[2] and u1 + gap > q[0] and v0 - gap < q[3] and v1 + gap > q[1] for q in self.taken)

    def box(self, u0, u1, v0, v1, z0, z1, mat, skip=()):
        k16.box(self.d, u0, u1, v0, v1, self.y + z0, self.y + z1, mat, skip=skip)

    def solid(self, u0, v0, u1, v1, top):
        self.taken.append((u0, v0, u1, v1))
        k16.box(self.col, u0, u1, v0, v1, self.y, self.y + top, 'dt_in_wood')

    def walls(self, w, dep, top, step=0.1):
        """The free places along the walls: (side, a, rectangle)."""
        for n in self.order:
            sd = Side(n, (self.r.u0, self.r.v0, self.r.u1, self.r.v1))
            a = sd.lo + 0.03
            while a + w < sd.hi - 0.02:
                q = sd.b6(a, a + w, 0.02, 0.02 + dep, 0, 1)
                if self.free(q[0], q[2], q[1], q[3], top):
                    yield sd, a, (q[0], q[2], q[1], q[3])
                    a += w
                else:
                    a += step

    order = SIDES

    def along(self, w, dep, top, most, make, col=None):
        n = 0
        for sd, a, q in self.walls(w, dep, top):
            if n >= most:
                break
            if not self.free(*q, top):
                continue
            make(sd, a, n)
            self.solid(*q, col or top)
            n += 1
        return n

    # the pieces
    def table(self, u, v, colour):
        """A low table with four small chairs: 1.5 x 1.35 m."""
        top, leg = A('in_enamel', '#e8dcb8'), A('in_metal', '#b9bcbc')
        self.box(u - 0.5, u + 0.5, v - 0.3, v + 0.3, 0.49, 0.515, top)
        for du in (-0.46, 0.43):
            for dv in (-0.26, 0.23):
                self.box(u + du, u + du + 0.03, v + dv, v + dv + 0.03, 0, 0.49, leg, ('-z', '+z'))
        for du in (-0.24, 0.24):
            for s in (-1, 1):
                self.chair(u + du, v + s * 0.47, s, colour)
        self.taken.append((u - 0.6, v - 0.68, u + 0.6, v + 0.68))
        k16.box(self.col, u - 0.5, u + 0.5, v - 0.55, v + 0.55, self.y, self.y + 0.515, 'dt_in_wood')

    def chair(self, u, v, s, colour):
        m = A('in_enamel', colour)
        self.box(u - 0.14, u + 0.14, v - 0.14, v + 0.14, 0.28, 0.30, m)
        b = sorted((v + s * 0.125, v + s * 0.14))
        self.box(u - 0.14, u + 0.14, *b, 0.42, 0.56, m)
        for du in (-0.13, 0.11):
            for dv in (-0.13, 0.11):
                back = (dv > 0) == (s > 0)
                self.box(u + du, u + du + 0.02, v + dv + 0.002, v + dv + 0.017, 0, 0.42 if back else 0.28, A('in_metal', '#8d9090'), ('-z', '+z'))

    def bed(self, u, v, n):
        """A bed of 1.4 x 0.62 m along u with its blanket."""
        w = A('in_wood', LIGHT_WOOD)
        self.box(u, u + 0.03, v, v + 0.62, 0, 0.62, w, ('-z',))
        self.box(u + 1.37, u + 1.40, v, v + 0.62, 0, 0.48, w, ('-z',))
        for dv in (0.0, 0.6):
            self.box(u + 0.03, u + 1.37, v + dv, v + dv + 0.02, 0.18, 0.30, w, ('-x', '+x'))
        self.box(u + 0.03, u + 1.37, v + 0.02, v + 0.60, 0.20, 0.36, A('in_fabric', '#dfe3e6'), ('-x', '+x'))
        self.box(u + 0.45, u + 1.35, v + 0.012, v + 0.608, 0.36, 0.385, A('in_fabric', ('#c98a78', '#8fa8c0', '#a9b98a', '#d8c48a')[n % 4]), ('-z',))
        self.box(u + 0.08, u + 0.38, v + 0.10, v + 0.52, 0.36, 0.44, A('in_fabric', '#f0efe9'), ('-z',))
        self.solid(u, v, u + 1.4, v + 0.62, 0.45)

    def shelf(self, sd, a, n):
        """A low open shelf with toys: 1.2 m."""
        w = A('in_wood', LIGHT_WOOD)
        y = self.y
        for x0, x1 in ((0.0, 0.02), (0.59, 0.61), (1.18, 1.20)):
            sd.box(self.d, a + x0, a + x1, 0.035, 0.33, y, y + 0.60, w, skip=('-z', '+z'))
        sd.box(self.d, a, a + 1.2, 0.02, 0.035, y, y + 0.60, w, skip=('out', '-z', '+z'))
        sd.box(self.d, a, a + 1.2, 0.02, 0.33, y + 0.60, y + 0.62, w, skip=('out',))
        for x0, x1 in ((0.02, 0.59), (0.61, 1.18)):
            for z in (0.06, 0.32):
                sd.box(self.d, a + x0, a + x1, 0.035, 0.32, y + z, y + z + 0.015, w, skip=('lo', 'hi', 'out'))
                x = x0 + 0.03
                while x < x1 - 0.14:
                    q = 0.08 + 0.09 * self.rnd.random()
                    sd.box(self.d, a + x, a + x + q, 0.08, 0.08 + q, y + z + 0.015, y + z + 0.015 + q, A('in_misc', BRIGHT[int(self.rnd.integers(6))]), skip=('-z',))
                    x += q + 0.03 + 0.06 * self.rnd.random()

    def locker(self, sd, a, n):
        """Five narrow lockers with a bench before them."""
        y = self.y
        sd.box(self.d, a, a + 1.5, 0.02, 0.34, y + 0.30, y + 1.38, A('in_wood', LIGHT_WOOD), skip=('out',))
        for k in range(5):
            x = a + 0.3 * k
            sd.box(self.d, x + 0.012, x + 0.288, 0.34, 0.352, y + 0.32, y + 1.10, A('in_enamel', BRIGHT[(n + k) % 6]), skip=('out',))
            sd.box(self.d, x + 0.245, x + 0.262, 0.352, 0.37, y + 0.70, y + 0.76, A('in_metal', '#9ea2a3'), skip=('out',))
            sd.box(self.d, x + 0.11, x + 0.19, 0.352, 0.355, y + 0.92, y + 1.00, A('in_misc', '#efe9d8'), skip=('out',))
        sd.box(self.d, a, a + 1.5, 0.02, 0.56, y + 0.26, y + 0.29, A('in_wood', '#b98848'), skip=('out',))
        for x in (0.04, 1.42):
            sd.box(self.d, a + x, a + x + 0.04, 0.50, 0.54, y, y + 0.26, A('in_wood', '#b98848'), skip=('-z', '+z'))
            sd.box(self.d, a + x, a + x + 0.04, 0.04, 0.08, y, y + 0.26, A('in_wood', '#b98848'), skip=('-z', '+z'))

    def basin(self, sd, a, n):
        y, m = self.y, A('in_enamel', '#eef0ee')
        sd.box(self.d, a + 0.03, a + 0.42, 0.02, 0.34, y + 0.42, y + 0.55, m, skip=('out', '+z'))
        sd.box(self.d, a + 0.03, a + 0.42, 0.02, 0.07, y + 0.55, y + 0.58, m, skip=('out', '-z'))
        sd.quad(self.d, a + 0.03, a + 0.42, 0.34, y + 0.55, y + 0.56, m, out=False)
        self.d.poly([sd.P(a + p, q, y + 0.55) for p, q in ((0.03, 0.07), (0.42, 0.07), (0.42, 0.34), (0.03, 0.34))], A('in_enamel', '#cfd6d6'), (0, 0, 1))
        sd.box(self.d, a + 0.20, a + 0.25, 0.07, 0.17, y + 0.66, y + 0.69, A('in_metal', '#b9bfc2'), skip=())
        sd.box(self.d, a + 0.20, a + 0.25, 0.02, 0.07, y + 0.60, y + 0.69, A('in_metal', '#b9bfc2'), skip=('out',))
        sd.box(self.d, a + 0.19, a + 0.26, 0.06, 0.12, y, y + 0.42, m, skip=('-z', '+z'))
        sd.box(self.d, a + 0.08, a + 0.37, 0.02, 0.028, y + 0.85, y + 1.25, A('in_metal', '#c4ced2'), skip=('out',))          # the mirror

    def toilet(self, sd, a, n):
        y, m = self.y, A('in_enamel', '#eef0ee')
        sd.box(self.d, a + 0.14, a + 0.42, 0.20, 0.56, y, y + 0.30, m, skip=('-z',))
        sd.box(self.d, a + 0.12, a + 0.44, 0.19, 0.58, y + 0.30, y + 0.325, A('in_misc', BRIGHT[n % 6]))
        sd.box(self.d, a + 0.12, a + 0.44, 0.02, 0.17, y + 0.36, y + 0.68, m, skip=('out',))
        sd.box(self.d, a + 0.24, a + 0.32, 0.05, 0.12, y, y + 0.36, m, skip=('-z', '+z'))
        sd.box(self.d, a + 0.54, a + 0.56, 0.02, 0.75, y + 0.12, y + 1.0, A('in_enamel', '#9fc3c8'), skip=('out',))         # the low screen

    def bench(self, sd, a, n):
        y, m = self.y, A('in_wood', '#b98848')
        sd.box(self.d, a, a + 1.6, 0.05, 0.33, y + 0.28, y + 0.31, m)
        for x in (0.1, 1.44):
            sd.box(self.d, a + x, a + x + 0.06, 0.09, 0.29, y, y + 0.28, m, skip=('-z', '+z'))

    def piano(self, sd, a, n):
        y, m = self.y, A('in_wood_dark', '#3a2416')
        sd.box(self.d, a, a + 1.45, 0.03, 0.36, y, y + 1.22, m, skip=('-z', 'out'))
        sd.box(self.d, a + 0.04, a + 1.41, 0.36, 0.60, y + 0.60, y + 0.72, m, skip=('out',))
        sd.box(self.d, a + 0.10, a + 1.35, 0.44, 0.58, y + 0.72, y + 0.735, A('in_misc', '#ece8da'), skip=('-z',))
        for x in (0.06, 1.33):
            sd.box(self.d, a + x, a + x + 0.06, 0.50, 0.56, y, y + 0.60, m, skip=('-z', '+z'))

    def carpet(self, u0, v0, u1, v1):
        z = self.y + 0.012
        self.d.poly([(u0, v0, z), (u1, v0, z), (u1, v1, z), (u0, v1, z)], 'dt_in_carpet', (0, 0, 1), [(0, 0), (1, 0), (1, 1), (0, 1)])

    def fill(self, kind):
        r = self.r
        if kind == 'living' and r.name == 'Музыкальный зал':
            self.order = ('left', 'back', 'street', 'right')
            self.along(1.45, 0.62, 1.25, 1, self.piano)
            self.order = ('street', 'back', 'right')
            self.along(1.60, 0.36, 0.33, 8, self.bench)
            u = (r.u0 + r.u1) / 2 + 0.9
            for i in range(3):                                          # chairs of the parents' meeting, the stage is at the south end
                for k in range(9):
                    v = r.v0 + 2.2 + 0.62 * k
                    if self.free(u + 0.8 * i - 0.2, v - 0.2, u + 0.8 * i + 0.2, v + 0.2):
                        self.seat(u + 0.8 * i, v, BRIGHT[(i + k) % 6])
            self.carpet(r.u0 + 1.0, r.v0 + 3.0, r.u0 + 3.6, r.v1 - 3.0)
            self.pictures(('left', 'right'), 12)
            return
        if kind == 'living':
            self.order = ('street', 'left', 'right', 'back')
            self.along(1.20, 0.34, 0.62, 4, self.shelf)
            n = 0
            side = r.u1 - 2.6                                           # the carpet lies at the north end, the tables stand at the light
            for u in np.arange(r.u0 + 0.75, side - 0.6, 1.62):
                for v in (r.v0 + 1.12, r.v0 + 2.85):
                    if self.free(u - 0.62, v - 0.69, u + 0.62, v + 0.69):
                        self.table(float(u), float(v), BRIGHT[n % 6])
                        n += 1
            if self.free(r.u1 - 2.45, r.v0 + 1.3, r.u1 - 0.65, r.v0 + 3.7, 0.02):
                self.carpet(r.u1 - 2.45, r.v0 + 1.3, r.u1 - 0.65, r.v0 + 3.7)
                self.cubes(r.u1 - 1.6, r.v0 + 2.5)
            self.pictures(('back', 'left', 'right'), 8)
        elif kind == 'bed':
            n = 0
            for u in np.arange(r.u0 + 0.25, r.u1 - 1.6, 1.4 + 0.72):
                for k, v in enumerate(np.arange(r.v0 + 0.12, r.v1 - 0.7, 0.62 + 0.42)):
                    if self.free(float(u), float(v), float(u) + 1.4, float(v) + 0.62, gap=0.02):
                        self.bed(float(u), float(v), n + k)
                        n += 1
        elif kind == 'hall':
            self.order = ('left', 'right', 'street') if r.name != 'Вестибюль' else ('street',)
            self.along(1.50, 0.58, 1.38, 6 if r.name == 'Раздевалка' else 1, self.locker)
            if r.name != 'Вестибюль':
                self.order = ('back', 'street')
                self.along(1.60, 0.36, 0.33, 2, self.bench)
            self.pictures(('left', 'street', 'back', 'right'), 10)
        elif kind == 'bath':
            self.order = ('right', 'left')
            self.along(0.45, 0.36, 0.58, 4, self.basin)
            self.along(0.57, 0.76, 1.0, 3, self.toilet)

    def cubes(self, u, v):
        """Building blocks on the carpet."""
        for k in range(9):
            a, q = 2.4 * k, 0.06 + 0.05 * self.rnd.random()
            x, y = u + (0.18 + 0.055 * k) * math.cos(a), v + (0.18 + 0.09 * k) * math.sin(a)
            self.box(x - q, x + q, y - q, y + q, 0.013, 0.013 + 2 * q, A('in_misc', BRIGHT[k % 6]), ('-z',))

    def pictures(self, order, most):
        """Drawings of the children in rows on the walls, over the furniture, not over a window or a door."""
        n = 0
        for name in order:
            sd = Side(name, (self.r.u0, self.r.v0, self.r.u1, self.r.v1))
            hs = self.room['sides'][name][1]
            a = sd.lo + 0.5
            while a + 0.42 < sd.hi - 0.4 and n < most:
                if not any(q[0] - 0.3 < a + 0.42 and q[1] + 0.3 > a for q in hs):
                    y = self.y + 1.52
                    sd.box(self.d, a, a + 0.42, 0, 0.006, y, y + 0.30, A('in_misc', ('#f2e3a4', '#cfe2ec', '#f0cfc4')[n % 3]), skip=('out',))
                    for k in range(3):
                        u, w, z = a + 0.03 + 0.12 * k + 0.03 * self.rnd.random(), 0.05 + 0.05 * self.rnd.random(), y + 0.03 + 0.10 * self.rnd.random()
                        sd.box(self.d, u, u + w, 0.006, 0.0095 + 0.0035 * k, z, z + 0.07 + 0.06 * self.rnd.random(), A('in_misc', BRIGHT[int(self.rnd.integers(6))]), skip=('out',))
                    n += 1
                a += 0.62

    def seat(self, u, v, colour):
        """A small chair that looks to the south."""
        m = A('in_enamel', colour)
        self.box(u - 0.14, u + 0.14, v - 0.14, v + 0.14, 0.28, 0.30, m)
        self.box(u + 0.125, u + 0.14, v - 0.14, v + 0.14, 0.42, 0.56, m)
        for du in (-0.13, 0.11):
            for dv in (-0.13, 0.11):
                self.box(u + du + 0.002, u + du + 0.017, v + dv, v + dv + 0.02, 0, 0.42 if du > 0 else 0.28, A('in_metal', '#8d9090'), ('-z', '+z'))
        self.solid(u - 0.14, v - 0.14, u + 0.14, v + 0.14, 0.5)


# ----------------------------------------------------------------------------- one house

def _moved(g, da, db, part):
    """The faces of a DGeo at their place in the frame of the whole, their numbers moved by `part`."""
    r = DGeo()
    r.V = [(x + da, y + db, z) for x, y, z in g.V]
    r.F, r.UV, r.M, r.N = list(g.F), list(g.UV), list(g.M), dict(g.N)
    r.A = [(p + part, k) for p, k in g.A]
    return r


def _add(to, g):
    b = len(to.V)
    to.V += g.V
    to.F += [tuple(b + i for i in f) for f in g.F]
    to.UV += g.UV
    to.M += g.M
    to.A += g.A
    to.N.update({b + i: n for i, n in g.N.items()})


def house(House, b, ground):
    """The kindergarten as one `House` with the number BID. `wings`: the parts, for the checks that look at one rectangle."""
    Wing = _wing_class(House)
    Q = wings()
    Wing.floor0 = None
    Wing.floor0 = max(Wing(q, ground).y0 for q in Q)
    W = [Wing(q, ground).build() for q in Q]
    for w in W:                             # as houses that touch each other (check_detail.gaps)
        w.next = [o for o in W if o is not w]
    h = House.__new__(House)
    first = W[0]
    h.__dict__.update({k: first.__dict__[k] for k in ('b', 'bid', 'spec', 'U', 'Vd', 'y0', 'kind', 'style', 'plan', 'enter', 'storeys', 'sh', 'eave', 'wood', 'arched', 'gmin', 'planes', 'main_planes')})
    h.t = first.t
    h.b = b
    h.wings, h.O = W, first.O
    h.L, h.W = max(q['a0'] + q['L'] for q in Q), max(q['b0'] + q['W'] for q in Q)
    h.rect = (0.0, 0.0, h.L, h.W)
    h.g = ground.sampler(*(f(p[i] for w in W for p in w.b['pts']) + e for f, i, e in ((min, 0, -16), (min, 1, -16), (max, 0, 16), (max, 1, 16))))
    h.geo = {n: DGeo() for n in ('solid', 'deco', 'glass', 'blind', 'col')}
    h.chunks, h.rooms, h.panes, h.doors, h.inst, h.notes = {}, [], [], [], defaultdict(list), []
    h.annex, h.bays, h.part_at, h.dormers, h.chim, h.fronts, h.near = [], [], {}, [], [], [], []
    h.bodies, h.porch, h.flights, h.rails, h.holes = [], [], [], [], []
    ex = dict(rooms=[], chunks=[], box=[], parts=[])
    passes = []
    for c, w in enumerate(W):
        da, db, r0 = w.q['a0'], w.q['b0'], len(h.rooms)
        w.r0 = r0
        assert set(w.chunks) == {0}
        for n, g in w.geo.items():
            _add(h.geo[n], _moved(g, da, db, len(h.panes) if n == 'glass' else r0))
        h.chunks[c] = {n: _moved(g, da, db, r0) for n, g in w.chunks[0].items()}
        x = w.extras()
        for q in x['rooms']:
            if q['c'] >= 0:
                q['c'] = c
                r = q['r']
                dl, dw = da + w.L / 2 - h.L / 2, h.W / 2 - db - w.W / 2
                q['r'] = [round(v, 3) for v in (r[0] + dl, r[1] + dw, r[2] + dl, r[3] + dw)]
        ex['rooms'] += x['rooms']
        ex['chunks'] += [dict(q, c=c) for q in x['chunks']]
        ex['box'].append((*x['box'], x['top']))
        ex['parts'].append([*x['rect'], x['ye']])
        h.rooms += [dict(q, c=c if q['c'] >= 0 else -1) for q in w.rooms]
        h.panes += [dict(q, room=q['room'] + r0) for q in w.panes]
        for d in w.doors:
            d = dict(d, c=c, rooms=[q + r0 if q >= 0 else -1 for q in d['rooms']])
            if not d['ext'] and -1 in d['rooms']:
                passes.append(d)
            h.doors.append(d)
        to = lambda sd: Side(sd.name, (sd.rect[0] + da, sd.rect[1] + db, sd.rect[2] + da, sd.rect[3] + db))
        for sd, a0, a1, e, dep, run, sides, ahead in w.flights:
            s = da if sd.along_u else db
            h.flights.append((to(sd), a0 + s, a1 + s, (e[0] + s, e[1] + s), dep, run, sides, ahead))
        h.porch += [(q[0] + da, q[1] + da, q[2] + db, q[3] + db, *q[4:]) for q in w.porch]
        h.rails += [tuple((p[0] + da, p[1] + db) for p in q) for q in w.rails]
        h.bodies += [((q[0] + da, q[1] + db, q[2] + da, q[3] + db), [(n, k + n[0] * da + n[1] * db) for n, k in half]) for q, half in w.bodies]
        h.holes += [dict(q, side=f'{c}:{q["side"]}') for q in w.holes]
    # a passage is two holes in two walls: each has its partner before it
    holes = [(w, Side(q['side'], w.rect).P((q['a0'] + q['a1']) / 2, 0.0, 0.0), q['side']) for w in W for q in w.holes if q.get('style') == 'pass']
    at = [(w.q['name'], p[0] + w.q['a0'], p[1] + w.q['b0'], side) for w, p, side in holes]
    for n, a, b_, side in at:
        if not any(m != n and abs(a - c) < 0.03 and abs(b_ - e) < 0.03 for m, c, e, _ in at):
            raise ValueError(f'house {BID}: the passage of wing {n} on {side} at {a:.2f}, {b_:.2f} meets a wall: {at}')
    # the room on the other side of a passage: 0.4 m behind the doorway
    for d in passes:
        i = next(q for q in d['rooms'] if q >= 0)
        x, z = d['at'][0] + math.cos(d['yaw']) * d['w'] / 2, d['at'][2] - math.sin(d['yaw']) * d['w'] / 2
        p = ((x - h.O[0]) * h.U[0] + (z - h.O[1]) * h.U[1], (x - h.O[0]) * h.Vd[0] + (z - h.O[1]) * h.Vd[1])
        got = min(((max(r.u0 + w.q['a0'] - p[0], p[0] - r.u1 - w.q['a0'], 0) + max(r.v0 + w.q['b0'] - p[1], p[1] - r.v1 - w.q['b0'], 0), w.r0 + k)
                   for w in W for k, q in enumerate(w.rooms) if q['c'] >= 0 and w.r0 + k != i and q['level'] == 0 for r in [q['room']]))
        if got[0] > 0.6:
            raise ValueError(f'house {BID}: a passage leads to no room: {p}, {got}')
        d['rooms'] = [i, got[1]]
    box = np.array(ex['box'])
    c = h.world((h.L / 2, h.W / 2, 0))
    ex = dict(id=BID, kind='public', y0=round(h.y0, 3), ye=round(h.y0 + EAVE, 3), top=float(box[:, 4].max()), box=[float(v) for v in (*box[:, :2].min(0), *box[:, 2:4].max(0))],
              rect=[round(c[0], 3), round(c[2], 3), round(h.yaw((1, 0)), 5), round(h.L, 3), round(h.W, 3)], parts=ex['parts'], rooms=ex['rooms'], panes=h.panes, doors=h.doors, chunks=ex['chunks'])
    rings = [w.outline()[0] for w in W]
    h.extras = lambda: ex
    h.outline = lambda: rings + h.yard_rings
    h.clear = lambda: [q for w in W for q in w.clear()]
    h.yard_rings = []
    _outside(h, *W)
    return h


def _outside(h, wa, wb, wc, la, lc, lb):
    """What belongs to no wing: the steel stairs, the duct, the canopy, the entrance of the cellar, the thujas."""
    d, g, col = h.geo['deco'], h.geo['solid'], h.geo['col']
    for q in (d, g, col):
        q.part, q.keep = 0, 1
    ground = lambda a, b: h.ground_at(a, b)
    steel, dark = A('ex_metal', '#8c9296'), A('ex_metal', '#55595c')
    # photo: the door in the blank north gable of B, a landing with rails, the stairs down to the west
    a, b = wb.q['a0'] + wb.L, wb.q['b0']
    x0, x1, y = b + 6.75, b + 9.15, SH - 0.25
    sd = Side('right', (0.0, 0.0, a, h.W))
    sd.box(d, x0 + 0.35, x0 + 1.15, -0.03, 0, y, y + 1.95, A('ex_trim', '#cfd2d1'), skip=('in',))
    sd.box(d, x0 + 1.03, x0 + 1.06, -0.07, -0.03, y + 1.0, y + 1.13, dark, skip=('in',))
    sd.box(d, x0, x1, -1.0, -0.04, y - 0.05, y, steel)
    k16.box(col, *sd.b6(x0, x1, -1.0, 0, y - 0.05, y), 'dt_ex_metal')
    for q in (x0 + 0.05, x1 - 0.05):
        k16.beam(d, sd.P(q, -0.95, y - 0.05), sd.P(q, -0.05, y - 0.85), 0.06, 0.06, dark)
    end, foot = x1 + 1.95, ground(a + 0.5, x1 + 1.95)
    for q in (-0.98, -0.22):
        k16.beam(d, sd.P(x1, q, y - 0.08), sd.P(end, q, foot + 0.02), 0.07, 0.16, dark)
        k16.beam(d, sd.P(x1 - 0.03, q, y + 1.0), sd.P(end, q, foot + 1.0), 0.06, 0.04, dark)
        k16.beam(d, sd.P(end, q, foot - 0.2), sd.P(end, q, foot + 1.03), 0.084, 0.066, dark)
    n = 13
    for k in range(1, n):
        t = k / n
        sd.box(d, x1 + 1.95 * t - 0.09, x1 + 1.95 * t + 0.12, -0.93, -0.27, y + (foot - y) * t - 0.02, y + (foot - y) * t, steel)
        k16.box(col, *sd.b6(x1 + 1.95 * t - 0.09, x1 + 1.95 * t + 0.12, -0.93, -0.27, y + (foot - y) * t - 0.02, y + (foot - y) * t), 'dt_ex_metal')
    rail = [(x0, -0.98), (x0, -0.06)], [(x0, -0.98), (x1, -0.98)]
    for p, q in rail:
        for z in (0.5, 1.0):
            z += 0.008 * (p[0] == q[0])
            k16.beam(d, sd.P(p[0], p[1], y + z), sd.P(q[0], q[1], y + z), 0.035, 0.035, dark)
    for q in np.linspace(x0, x1, 5):
        sd.box(d, float(q) - 0.025, float(q) + 0.025, -1.005, -0.955, y, y + 1.0, dark, skip=('-z',))
    k16.box(col, *sd.b6(x0, x1, -1.0, -0.96, y, y + 1.0), 'dt_ex_metal')
    k16.box(col, *sd.b6(x0 - 0.02, x0 + 0.02, -1.0, 0, y, y + 1.0), 'dt_ex_metal')
    # photo: a grey duct of the kitchen on the gable of A
    sd = Side('right', (0.0, 0.0, wa.q['a0'] + wa.L, h.W))
    at = 8.75
    union(d, [(*sd.b6(at, at + 0.34, -0.42, -0.04, LOW + 0.42, LOW + 1.75), dark), (*sd.b6(at - 0.10, at + 0.44, -0.62, -0.04, LOW + 0.50, LOW + 0.98), steel), (*sd.b6(at - 0.04, at + 0.38, -0.72, -0.04, LOW + 1.75, LOW + 1.95), dark)])
    # scan: a roof of 6.8 x 1.0 m over the door to the court
    a, b0, b1 = lc.q['a0'], lc.q['b0'] + 4.45, lc.q['b0'] + 11.2
    k16.box(g, a - 1.05, a - 0.16, b0, b1, 2.70, 2.82, A('ex_concrete', '#9a978f'), skip=('+z',))
    k16.box(d, a - 1.07, a - 0.14, b0 - 0.02, b1 + 0.02, 2.82, 2.85, A('ex_roof_felt', GREY), skip=('-z',))
    for q in (b0 + 0.15, (b0 + b1) / 2, b1 - 0.25):
        z = ground(a - 0.95, q) - 0.3
        k16.box(g, a - 1.0, a - 0.9, q, q + 0.10, z, 2.70, A('ex_metal', '#7f8a86'), skip=('-z', '+z'))
        k16.box(col, a - 1.0, a - 0.9, q, q + 0.10, z, 2.70, 'dt_ex_metal')
    _cellar(h, ground)
    # photo and scan: eight thujas in two groups at the entrance, two at the north corner of B
    for k, (u, v, high, r) in enumerate(THUJAS):
        thuja(h, v - A0, u - B0, high, r, k)
    for q in (d, g, col):
        q.keep = 0


THUJAS = [(-25.6, -1.1, 7.8, 0.95), (-24.9, 0.6, 10.5, 1.10), (-23.9, 2.0, 8.6, 0.85), (-22.9, 3.4, 10.5, 1.05), (-19.6, 7.7, 11.0, 0.95), (-18.3, 7.9, 10.6, 1.05), (-15.9, 7.8, 9.7, 0.95), (-14.4, 7.6, 9.8, 0.95),
          (-7.1, 18.2, 9.4, 0.95), (-7.3, 15.9, 9.7, 0.95), (-7.2, 12.2, 8.2, 0.90)]


def _cellar(h, ground):
    """Photo: the brick entrance at the south end of the mound, felt on its roof, a rusty pipe with a cap on the top."""
    d, g, col = h.geo['deco'], h.geo['solid'], h.geo['col']
    a0, a1, b0, b1 = 9.75 - A0, 11.2 - A0, -33.95 - B0, -32.5 - B0
    low = min(ground(a, b) for a in (a0, a1) for b in (b0, b1)) - 0.4
    fl = max(ground(a0, b) for b in (b0, b1)) + 0.02
    top = fl + 1.62
    red, felt = A('ex_brick_red', '#a06a56'), A('ex_roof_felt', '#2f2c2b')
    p, q = b0 + 0.28, b1 - 0.28
    union(g, [(a0, a0 + 0.25, b0, p, low, top, red), (a0, a0 + 0.25, q, b1, low, top, red), (a0, a0 + 0.25, p, q, fl + 1.40, top, red), (a0 + 0.25, a1, b0, b0 + 0.25, low, top, red), (a0 + 0.25, a1, b1 - 0.25, b1, low, top, red),
              (a1 - 0.25, a1, b0, b1, top, top + 0.24, red), (a0 + 0.14, a0 + 0.18, p, q, low, fl + 1.40, A('ex_boards_v', '#3d3530')), (a0 - 0.10, a1 - 0.25, b0 - 0.08, b1 + 0.08, top, top + 0.06, felt)])
    k16.box(col, a0, a1, b0, b1, low, top, 'dt_ex_brick_red')
    u, v = -31.2, 14.7
    z = ground(v - A0, u - B0)
    k16.cylinder(d, v - A0, u - B0, z - 0.3, z + 0.62, 0.10, A('ex_metal', '#6a4238'), 10)
    k16.cylinder(d, v - A0, u - B0, z + 0.57, z + 0.80, 0.16, A('ex_brick_red', '#a8604a'), 10)
    w = lambda a, b: h.world((a, b, 0))[::2]
    h.yard_rings.append([w(a0, b0), w(a1, b0), w(a1, b1), w(a0, b1)])


def thuja(h, a, b, high, r, seed):
    """A column of flat sprays round a dark core, bare stem below: green inside, rusty brown at the ends as in September."""
    d, col = h.geo['deco'], h.geo['col']
    rnd = np.random.default_rng(700 + seed)
    y = h.ground_at(a, b) - 0.05
    leaf = [A('st_shrub', c) for c in ('#474522', '#574725', '#654727', '#704a29', '#3f4120')]
    k16.cylinder(d, a, b, y - 0.2, y + 1.2, 0.09, A('st_wood', '#6d5a49'), 7)
    k16.box(col, a - 0.12, a + 0.12, b - 0.12, b + 0.12, y, y + 2.2, 'dt_st_wood')
    wide = lambda t: r * min(1.0, 0.45 + 3.2 * t) * (1 - max(0.0, t - 0.42) / 0.58) ** 0.70 + 0.03
    # the core: no light comes through a thuja
    n, core = 9, A('st_hay', '#4a4024')
    rings = [(t, 0.84 * wide(t)) for t in (0.0, 0.10, 0.30, 0.55, 0.80, 0.97)]
    f = lambda t: y + 0.55 + (high - 0.55) * t
    for (t0, r0), (t1, r1) in zip(rings, rings[1:]):
        for k in range(n):
            q = [2 * math.pi * (k + e) / n for e in (0, 1)]
            P = [(a + r0 * math.cos(q[0]), b + r0 * math.sin(q[0]), f(t0)), (a + r0 * math.cos(q[1]), b + r0 * math.sin(q[1]), f(t0)), (a + r1 * math.cos(q[1]), b + r1 * math.sin(q[1]), f(t1)), (a + r1 * math.cos(q[0]), b + r1 * math.sin(q[0]), f(t1))]
            N = [(math.cos(e), math.sin(e), 0.15) for e in (q[0], q[1], q[1], q[0])]
            d.poly(P, core, None, None, N)
    m = int(620 * high / 10 * r)
    for k in range(m):
        t = (k + rnd.random()) / m
        w = 2.399963 * k + rnd.normal(0, 0.3)
        out = wide(t) * rnd.uniform(0.80, 1.06)
        c = np.array((a + out * math.cos(w), b + out * math.sin(w), f(t)))
        n_ = np.array((math.cos(w), math.sin(w), 0.0))
        side = np.array((-math.sin(w), math.cos(w), 0.0))
        side = side * math.cos(0.5 * rnd.normal()) + n_ * math.sin(0.5 * rnd.normal())
        side /= np.linalg.norm(side)
        up = np.array((0, 0, 1.0)) * 0.95 + n_ * rnd.uniform(-0.25, 0.30)
        up /= np.linalg.norm(up)
        s = rnd.uniform(0.115, 0.19) * (0.65 + 0.5 * wide(t) / r)
        P = [tuple(float(v) for v in c + side * s * p + up * 1.35 * s * q) for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        u0, v0, u1, v1 = LEAVES[int(rnd.integers(len(LEAVES)))]
        N = [tuple(float(v) for v in (n_ + 0.35 * side * p + np.array((0, 0, 0.25))) / 1.15) for p in (-1, 1, 1, -1)]
        tone = leaf[int(rnd.choice(5, p=(0.26, 0.24, 0.20, 0.16, 0.14)))]
        d.poly(P, tone, None, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], N)


LEAVES = ((0.51, 0.16, 0.95, 0.68), (0.16, 0.15, 0.42, 0.70), (0.68, 0.17, 0.95, 0.62))           # pieces of the picture `st_shrub` with leaves
