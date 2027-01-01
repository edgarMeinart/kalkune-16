"""The typical project of Kalkūnes iela 16 for the detailed houses of the town (`typical` in a spec, AGENTS.md section 2s).

A house of this kind is a row of sections of one plan: the three flats of each landing, the stair hall, the two street doors
(left: down to the basement, right: up), the basement with its stores. The plan is the one of build_k16.py (`WEST_FLATS`,
`THREE_ROOM`, the stairs and the sheets of house 16), stretched to the outline that the cadastre gives; all else of a house
(the number of sections and storeys, the walls, the windows, the balconies, the roof) comes from its spec.

Frames. `x` and `b` = the section of build_k16.py: x 0..16 from its west edge, b 0..9.8 from the entrance facade. In the house u
runs from the left end of the entrance facade for a person on the street, so u grows against x. Heights are above the floor
of the 1st storey; the street doors are at ENTRY, the basement floor at CELLAR.

    "typical": {
      "balconies": [[1, 0], [0, 1], ...]   for each section from the left: a stack at its left | right end of the entrance facade
      "rear": [x, ...]                     the stacks of the rear facade: 1 = the 1-room flat, 2 = the 3-room flat
      "ends": [1, 1]                       a column of windows in the left | right end wall
      "stair": {"w": 1.16, "type": "two_sash", "flank": "insert" | "relief" | null, "strip": false}
      "skin": {...}                        the colours and the pattern of the walls (`_skin`)
      "fins": {"mat": [material, colour], "dep": 1.35}    brick piers beside the glazing of the stair halls
      "entrance": {...}                    the colours of the doors, the panel round them and the canopy
    }
"""
import math
import random
from types import SimpleNamespace
from zlib import crc32

import detail_plans as plans
import detail_tex as tex
from detail_geo import PARAPET, PLINTH_OUT, PLINTH_TOP, TUCK, DGeo, Side, clip_half, k16, union

A = tex.alias
SEC, DEEP, HALL = 16.0, 9.8, 3.2        # the section of the project, its stair hall
E = 0.15                                # the axis of an outer wall behind its face
ENTRY, CELLAR = -0.90, -2.40
CELLAR_H = 2.40 - plans.SLAB
DOOR_TOP = 1.15
V_MID, V_LOW, V_MAIN = 1.32, 2.06, 3.56         # b: the edge of the half landing, the foot of the lowest flight, the edge of the landing
BAND_L, BAND_R = (6.47, 7.74), (8.26, 9.53)     # a (from the left end of the section): the two flights
PART = (7.76, 7.86)                             # a: the wall between the stairs to the basement and the staircase
STAIR_DOOR, CELLAR_DOOR = (8.36, 9.36), (6.62, 7.52)
OUT, NEXT, BEAR, THIN = 0.15, 0.12, 0.07, 0.05  # half the thickness of a wall: outer, between sections, bearing, partition

# the rooms of a storey: key -> (name, kind, flat, x0, b0, x1, b1)
ROOMS = {
    'S': ('Лестница', 'stair', -1, 6.4, 0, 9.6, 4.9),
    'L1': ('Зал', 'living', 0, 0, 0, 3.2, 4.0), 'L2': ('Спальня', 'bed', 0, 0, 4.0, 3.2, 9.8), 'LK': ('Кухня', 'kitchen', 0, 3.2, 0, 6.4, 2.24),
    'LB': ('Санузел', 'bath', 0, 4.1, 2.24, 6.4, 3.7), 'LH': ('Прихожая', 'hall', 0, 3.2, 3.7, 6.4, 4.9), 'LG': ('Прихожая', 'corridor', 0, 3.2, 2.24, 4.1, 3.7),
    'M1': ('Комната', 'living', 1, 3.2, 4.9, 6.78, 9.8), 'MH': ('Прихожая', 'hall', 1, 6.78, 4.9, 9.6, 6.0), 'MG': ('Прихожая', 'corridor', 1, 6.78, 6.0, 7.7, 7.52),
    'MB': ('Санузел', 'bath', 1, 7.7, 6.0, 9.6, 7.52), 'MK': ('Кухня', 'kitchen', 1, 6.78, 7.52, 9.6, 9.8),
    'R1': ('Зал', 'living', 2, 9.6, 4.9, 13.15, 9.8), 'R2': ('Спальня', 'bed', 2, 13.15, 4.9, 16, 9.8), 'R3': ('Детская', 'bed', 2, 12.95, 0, 16, 4.9),
    'RK': ('Кухня', 'kitchen', 2, 9.6, 0, 12.95, 1.9), 'RT': ('Туалет', 'bath', 2, 9.6, 1.9, 10.85, 3.56), 'RS': ('Душ', 'bath', 2, 10.85, 1.9, 12.05, 3.56),
    'RH': ('Коридор', 'hall', 2, 9.6, 3.56, 12.95, 4.9), 'RG': ('Коридор', 'corridor', 2, 12.05, 1.9, 12.95, 3.56),
}
# (room, room, x0, b0, x1, b1, the end of the hinge along the line, the side it opens to, kind); hinge None = an opening without a leaf
DOORS = [
    ('S', 'LH', 6.4, 3.84, 6.4, 4.78, 'hi', -1, 'flat'), ('S', 'MH', 7.53, 4.9, 8.47, 4.9, 'hi', 1, 'flat'), ('S', 'RH', 9.6, 3.92, 9.6, 4.75, 'hi', 1, 'flat'),
    ('LG', 'LK', 3.28, 2.24, 4.03, 2.24, 'lo', -1, 'inner'), ('LH', 'LB', 4.18, 3.7, 4.93, 3.7, 'lo', -1, 'inner'), ('LG', 'L1', 3.2, 2.84, 3.2, 3.6, 'hi', -1, 'inner'),
    ('LH', 'L2', 3.2, 4.07, 3.2, 4.82, 'lo', -1, 'inner'), ('LH', 'LG', 3.27, 3.7, 4.03, 3.7, None, 0, 'inner'),
    ('MG', 'M1', 6.78, 6.1, 6.78, 6.9, 'lo', -1, 'inner'), ('MG', 'MB', 7.7, 6.12, 7.7, 6.88, 'lo', 1, 'inner'), ('MG', 'MK', 6.86, 7.52, 7.62, 7.52, 'lo', 1, 'inner'),
    ('MH', 'MG', 6.86, 6.0, 7.62, 6.0, None, 0, 'inner'),
    ('RH', 'RT', 9.98, 3.56, 10.75, 3.56, 'hi', -1, 'inner'), ('RH', 'RS', 11.17, 3.56, 11.94, 3.56, 'hi', -1, 'inner'), ('RG', 'RK', 12.12, 1.9, 12.86, 1.9, 'hi', -1, 'inner'),
    ('RH', 'R3', 12.95, 3.72, 12.95, 4.57, 'hi', 1, 'inner'), ('RH', 'R1', 12.1, 4.9, 12.9, 4.9, 'lo', 1, 'inner'), ('R1', 'R2', 13.15, 5.1, 13.15, 5.95, 'lo', 1, 'inner'),
    ('RH', 'RG', 12.12, 3.56, 12.88, 3.56, None, 0, 'inner'),
]
# the windows (x0, x1, type) by the ends of a section: with a stack of balconies, without one; the 1st storey of both
SILL, HEAD, LEAF0 = 0.87, 2.27, 0.10
FRONT_L = {'plain': [(0.81, 2.55, 'three_sash'), (4.38, 5.64, 'two_sash')], 'low': [(0.95, 2.63, 'three_sash'), (4.38, 5.64, 'two_sash')],
           'balcony': [(0.63, 1.43, 'balcony'), (1.50, 2.93, 'two_sash'), (4.38, 5.64, 'two_sash')]}
BALCONY_L = (0.17, 3.16)
# a house with brick panels between its windows (`fill`): the two windows of a flat stand nearer to each other
FRONT_L['fill'] = [(1.30, 3.04, 'three_sash'), (4.34, 5.60, 'two_sash')]
FRONT_R = {k: [(round(SEC - b, 2), round(SEC - a, 2), t) for a, b, t in v] for k, v in FRONT_L.items()}
REAR = {'low': [(0.83, 2.16, 'two_sash'), (4.07, 5.75, 'three_sash'), (7.56, 8.87, 'two_sash'), (10.53, 12.21, 'three_sash'), (13.86, 15.2, 'two_sash')],
        'fill': [(1.25, 2.58, 'two_sash'), (3.55, 5.2, 'three_sash'), (7.56, 8.87, 'two_sash'), (11.1, 12.75, 'three_sash'), (13.72, 15.05, 'two_sash')],
        1: [(3.76, 4.56, 'balcony'), (4.63, 6.05, 'two_sash')], 2: [(10.22, 11.02, 'balcony'), (11.09, 12.51, 'two_sash')]}
BALCONY_REAR = {1: (3.29, 6.33), 2: (9.75, 12.99)}
END_L, END_R = (4.66, 5.89), (5.3, 6.53)            # b: the window in the end wall of the 2-room | 3-room flat
INSERT_L = (3.47, 4.27)                             # x: the panel between the windows of a flat
# the basement: (name, kind, x0, b0, x1, b1), its doors, its windows at the two facades (x0, x1)
CELLAR_ROOMS = {'B1': (0, 0, 2.4, 4.9), 'B2': (2.4, 0, 4.4, 4.9), 'B3': (4.4, 0, 6.4, 4.9), 'B4': (9.6, 0, 11.2, 4.9), 'B5': (11.2, 0, 12.8, 4.9), 'B6': (12.8, 0, 14.4, 4.9), 'B7': (14.4, 0, 16, 4.9),
                'P': (0, 4.9, 16, 6.32), **{f'C{i}': (2.0 * i, 6.32, 2.0 * i + 2, 9.8) for i in range(8)}}
CELLAR_DOORS = {'B1': 0.78, 'B2': 2.98, 'B3': 4.97, 'B4': 9.98, 'B5': 11.57, 'B6': 13.17, 'B7': 14.77, **{f'C{i}': 2.0 * i + 0.58 for i in range(8)}}
CELLAR_WINDOWS = {'street': [(1.18, 1.93), (4.94, 5.69), (10.3, 11.05), (13.2, 13.95)], 'back': [(0.47, 1.22), (4.67, 5.42), (8.67, 9.42), (12.67, 13.42)]}
CELLAR_SILL, CELLAR_HEAD = -0.76, -0.44


def house(House, b, ground):
    """The house of a spec with `typical`: a House with the rooms, the stairs and the facades of this module."""
    cls = _CLS.get(House) or _CLS.setdefault(House, type('TypicalHouse', (Typical, House), {}))
    h = cls.__new__(cls)
    h.porch = []
    h.__init__(b, ground)
    return h


_CLS = {}


class Typical:
    # ---- the frame of a section
    def _setup(self):
        q = self.spec['typical']
        self.q = q
        self.n = len(q['balconies'])
        self.step = (self.L - 2 * E) / self.n                   # the length of a section
        self.ku, self.kv = (self.step - HALL) / (SEC - HALL), (self.W - 2 * E) / DEEP       # the stair hall keeps its width, the flats take the rest

    def ua(self, s, a):
        """u of the place a (from the left end) of section s."""
        q = a - 8.0
        mid = min(HALL / 2, max(-HALL / 2, q))
        return E + self.step * (s + 0.5) + mid + (q - mid) * self.ku

    def ux2(self, s, x0, x1):
        """(u0, u1) of a door or a window x0..x1: its middle moves with the section, its width stays."""
        u = self.ux(s, (x0 + x1) / 2)
        return u - (x1 - x0) / 2, u + (x1 - x0) / 2

    def ux(self, s, x):
        return self.ua(s, SEC - x)

    def vb(self, b):
        return E + b * self.kv

    def _half(self, s, axis, at, span):
        """Half the thickness of the wall on the line x = at (axis 0) or b = at (axis 1)."""
        if axis:
            return OUT if at in (0, DEEP) else BEAR if at == 4.9 else THIN
        if at in (0, SEC):
            last = s == self.n - 1 if at == 0 else s == 0
            return OUT if last else NEXT
        return BEAR if at in (6.4, 9.6) or at == 3.2 and span[1] > 4.95 else THIN

    def _rect(self, s, x0, b0, x1, b1):
        h = lambda axis, at, span: self._half(s, axis, at, span)
        return (self.ux(s, x1) + h(0, x1, (b0, b1)), self.vb(b0) + h(1, b0, (x0, x1)), self.ux(s, x0) - h(0, x0, (b0, b1)), self.vb(b1) - h(1, b1, (x0, x1)))

    # ---- heights: the floor stands over the ground at each street door
    def _heights(self, ground):
        self._setup()
        super()._heights(ground)
        sh = self.spec['typical'].get('storey', 2.8)
        y0 = self.y0
        self.y0 = 0.0
        at = [self.g(*self.world((self.ua(s, a), -d, 0))[::2]) for s in range(self.n) for a in (6.6, 8.0, 9.4) for d in (0.1, 1.2, 2.4)]
        at = sorted(q for q in at if q is not None)
        if at:
            y0 = max(at[len(at) // 2] + 0.06, at[-1] + 0.03) - ENTRY
        self.y0 = round(y0, 3)
        above = (self.b['h'] + self.gmin - self.y0) if self.b.get('h') else 0.0
        self.sh = sh
        self.eave = self.storeys * sh
        if self.spec['roof']['shape'] == 'flat':
            self.eave += min(1.25, max(0.35, above - PARAPET - self.eave))
        else:
            self.eave += 0.12
            span = self.W / 2
            self.pitch = min(0.7, max(0.25, (above - self.eave) / span))

    # ---- all of it
    def build(self):
        s = self.spec
        self.wood, self.t = False, 2 * E
        self.trim = A('ex_trim', s['frame_colour'])
        self.rect = (0.0, 0.0, self.L, self.W)
        self.wall_mat = self._wall('wall')
        self.trash = random.Random(self.bid)
        self._plan()
        self.types = []
        self._interior_rooms()
        self.holes = self._openings()
        self._shell(self.rect, self.holes, ())
        for fl in self.plan.floors:
            self._floor(fl)
        for q in self.rooms:                    # the lowest hall goes down to the street doors
            if q['kind'] == 'stair' and q['level'] >= 0:
                q['sky'] = 0.34                 # the day comes through the windows over the half landings
            if q['kind'] == 'stair' and q['level'] == 0:
                q['y'], q['h'] = ENTRY, q['h'] - ENTRY
        lin = tex.k.srgb_to_linear(tex.k.rgb('#6f5540')) / tex.np.array(tex.MEANS.get('ex_boards_v', (0.8, 0.8, 0.8)))
        for d in self.doors:                    # the stores of the basement have doors of boards
            if d['c'] >= self.n * self.storeys and not d['ext']:
                d.update(style='board', tint=[round(float(min(1, v)), 4) for v in lin])
        self._paint_halls()
        self._joints()
        self._balconies()
        self._entrances()
        self._roof_things()
        self._features(self.holes)
        return self._cleaned()

    # ---- the plan
    def _plan(self):
        floors = []
        for k in range(self.storeys):
            rooms, walls, doors, stairs, wins = [], [], [], [], []
            for s in range(self.n):
                c = s * self.storeys + k
                self._cells(s, c, k, {key: (*q[:2], q[2] + 3 * s if q[2] >= 0 else -1, *q[3:]) for key, q in ROOMS.items()}, DOORS, rooms, walls, doors)
                self._windows(s, k, rooms, wins)
                if k < self.storeys - 1:
                    stairs.append(self._pit(s, k, c))
            floors.append(plans.Floor(k, rooms, walls, doors, stairs, wins))
        rooms, walls, doors, stairs, wins = [], [], [], [], []
        for s in range(self.n):
            c = self.n * self.storeys + s
            cells = {key: ({'B1': 'Тех.', 'B7': 'Сети', 'P': 'Подвал'}.get(key, 'Кладовая'), 'corridor' if key == 'P' else 'store', -1, *q) for key, q in CELLAR_ROOMS.items()}
            ds = [('P', key, x, 4.9 if key[0] == 'B' else 6.32, x + 0.84, 4.9 if key[0] == 'B' else 6.32, 'lo', -1 if key[0] == 'B' else 1, 'inner') for key, x in CELLAR_DOORS.items()]
            n0 = len(rooms)
            self._cells(s, c, -1, cells, ds, rooms, walls, doors, void=(6.4, 0, 9.6, 4.9))
            # the foot of the stairs: between the west wall of the stair hall and the partition
            hall = self._rect(s, *ROOMS['S'][3:])
            p0, p1 = self.ua(s, PART[0]), self.ua(s, PART[1])
            rooms.append(plans.Room('Спуск', 'stair', hall[0], hall[1], p0, hall[3], -1, c))
            w = next(w for w in walls if w.chunk == c and w.axis == 'u' and w.u0 < hall[0] < w.u1 and abs((w.v0 + w.v1) / 2 - self.vb(4.9)) < 0.05)
            a0, a1 = round(hall[0] + 0.16, 4), round(p0 - 0.16, 4)
            w.holes.append((a0, a1, 2.05))
            stairs.append(self._pit(s, -1, c))
            # the way on to the next section
            if s:
                p = next(r for r in rooms[n0:] if r.name == 'Подвал')
                w = next(w for w in walls if w.axis == 'v' and w.chunk == c - 1 and w.v1 - w.v0 > 9 and abs((w.u0 + w.u1) / 2 - self.ua(s, 0)) < 0.05)
                m = (p.v0 + p.v1) / 2
                w.holes.append((round(m - 0.45, 4), round(m + 0.45, 4), 2.05))
            for side, rows in CELLAR_WINDOWS.items():
                for x0, x1 in rows:
                    u0, u1 = self.ux2(s, x0, x1)
                    i = next(i for i, r in enumerate(rooms) if i >= n0 and r.u0 < u0 and u1 < r.u1 and (r.v0 < self.t + 0.01 if side == 'street' else r.v1 > self.W - self.t - 0.01))
                    wins.append(plans.PWin(side, -1, round(u0, 4), round(u1, 4), CELLAR_SILL - CELLAR, CELLAR_HEAD - CELLAR_SILL, i, -1))
        floors.append(plans.Floor(-1, rooms, walls, doors, stairs, wins))
        self.plan = plans.Plan(floors, [], 'K16', [], [], [], [])

    def _cells(self, s, c, k, cells, ds, rooms, walls, doors, void=None):
        """The rooms of a section on one storey, the walls between them and their doors."""
        at, n0 = {}, len(rooms)
        for key, (name, kind, flat, *q) in cells.items():
            at[key] = len(rooms)
            rooms.append(plans.Room(name, kind, *(round(v, 4) for v in self._rect(s, *q)), flat, c))
        rects = [r.rect for r in rooms[n0:]] + ([self._rect(s, *void)] if void else [])
        box = tuple(f(q[i] for q in rects) for i, f in ((0, min), (1, min), (2, max), (3, max)))
        got, bad = plans._fill_walls(rects, box, 2 * NEXT)
        assert bad is None, f'house {self.bid}: {bad}'
        own = [plans.Wall(*q, [], axis, c) for q, axis in got]
        if s < self.n - 1:                      # the wall to the next section
            own.append(plans.Wall(box[2], box[1], self.ua(s, SEC) + NEXT, box[3], [], 'v', c))
        walls += own
        for a, b, x0, b0, x1, b1, hinge, swing, kind in ds:
            along_u = b0 == b1
            lo, hi = self.ux2(s, x0, x1) if along_u else (self.vb((b0 + b1) / 2) - (b1 - b0) / 2, self.vb((b0 + b1) / 2) + (b1 - b0) / 2)
            line = self.vb(b0) if along_u else self.ux(s, x0)
            w = next(w for w in own if (w.axis == 'u') == along_u and (w.v0 < line < w.v1 and w.u0 < lo and hi < w.u1 if along_u else w.u0 < line < w.u1 and w.v0 < lo and hi < w.v1))
            lo, hi = round(lo, 4), round(hi, 4)
            w.holes.append((lo, hi, 2.05))
            if hinge is None:
                continue
            first = (hinge == 'lo') != along_u          # the hinge at the low end of the line in the house
            mid = (w.v0 + w.v1) / 2 if along_u else (w.u0 + w.u1) / 2
            jamb = lo if first else hi
            u, v = (jamb, mid) if along_u else (mid, jamb)
            doors.append(plans.Door(k, u, v, 'u' if along_u else 'v', hi - lo, 2.05, at[a], at[b], swing if along_u else -swing, 1 if first else -1, kind, c))

    def _windows(self, s, k, rooms, wins):
        left, right = self.q['balconies'][s]
        fill = (self.q.get('skin') or {}).get('fill')
        how = lambda on: 'fill' if fill else 'plain' if not on else 'balcony' if k else 'low'
        rows = [('street', x0, x1, t) for x0, x1, t in (*FRONT_L[how(right)], *FRONT_R[how(left)])]
        rear = self.q.get('rear', [1, 2])
        low = REAR['fill' if fill else 'low']
        for i, q in enumerate(low):
            n = {1: 1, 3: 2}.get(i)
            rows += [('back', *r) for r in (REAR[n] if k and n in rear else [q])]
        for side, x0, x1, t in rows:
            u0, u1 = self.ux2(s, x0, x1)
            y0 = LEAF0 if t == 'balcony' else SILL
            self._win(rooms, wins, side, k, u0, u1, y0, t, lambda r: r.u0 < u0 and u1 < r.u1)
        for side, on, (b0, b1) in (('left', s == 0 and self.q.get('ends', [1, 1])[0], END_R), ('right', s == self.n - 1 and self.q.get('ends', [1, 1])[1], END_L)):
            if on:
                self._win(rooms, wins, side, k, self.vb(b0), self.vb(b1), SILL, 'two_sash', lambda r: r.v0 < self.vb(b0) and self.vb(b1) < r.v1)

    def _win(self, rooms, wins, side, k, a0, a1, y0, t, holds):
        on = {'street': lambda r: r.v0 < self.t + 0.01, 'back': lambda r: r.v1 > self.W - self.t - 0.01, 'left': lambda r: r.u0 < self.t + 0.01, 'right': lambda r: r.u1 > self.L - self.t - 0.01}[side]
        i = next(i for i, r in enumerate(rooms) if r.kind != 'stair' and on(r) and holds(r))
        w = plans.PWin(side, k, round(a0, 4), round(a1, 4), y0, HEAD - y0, i, -1)
        w.type = 'balcony_door' if t == 'balcony' else t
        wins.append(w)

    def _pit(self, s, k, c):
        """The flights of a storey and the opening in the slab over them: 3 cm into the walls, where the floors end (TUCK)."""
        h, e = self._rect(s, *ROOMS['S'][3:]), 0.03
        q = (h[0] - e, h[1] - e, h[2] + e, self.vb(V_MAIN))
        return plans.Stair(k, *q, 'v', 1, [], q, [], 'dogleg', c)

    # ---- the openings of the facades
    def _stair_windows(self, s):
        """[(a0, a1, y0, y1)] over the half landings."""
        q = self.q.get('stair') or {}
        w, half = q.get('w', 1.16) / 2, self.sh / 2
        m = self.ua(s, 8.0)
        return [(m - w, m + w, k * self.sh + half + q.get('sill', 0.73), k * self.sh + half + q.get('head', 2.10)) for k in range(self.storeys - 1)]

    def _openings(self):
        out = []
        for fl in self.plan.floors:
            y = CELLAR if fl.level < 0 else fl.level * self.sh
            for w in fl.windows:
                rid = self.rid[(fl.level, w.room)]
                out.append(dict(side=w.side, a0=w.a0, a1=w.a1, y0=y + w.sill, y1=y + w.sill + w.h, kind='win', type=getattr(w, 'type', 'one_sash'), room=rid, floor=fl.level,
                                pvc=self._dice('pvc', fl.level, fl.rooms[w.room].flat) < self.q.get('pvc', 0.5) and fl.level >= 0))
        for s in range(self.n):
            hall = next(self.rid[(0, i)] for i, r in enumerate(self.plan.floors[0].rooms) if r.kind == 'stair' and r.chunk == s * self.storeys)
            down = next(self.rid[(-1, i)] for i, r in enumerate(self.plan.floors[-1].rooms) if r.name == 'Спуск' and r.chunk == self.n * self.storeys + s)
            for k, (a0, a1, y0, y1) in enumerate(self._stair_windows(s)):
                out.append(dict(side='street', a0=a0, a1=a1, y0=y0, y1=y1, kind='win', type=(self.q.get('stair') or {}).get('type', 'two_sash'), room=self._hall_rid(s, k + 1), floor=k, stair=True, pvc=False))
            for (a0, a1), rid, right in ((CELLAR_DOOR, down, False), (STAIR_DOOR, hall, True)):
                u0, u1 = self.ua(s, a0), self.ua(s, a1)
                d = SimpleNamespace(axis='u', u=u1 if right else u0, v=E, w=u1 - u0, hinge=-1 if right else 1, swing=-1)
                out.append(dict(side='street', a0=u0, a1=u1, y0=ENTRY, y1=DOOR_TOP, kind='door', door=d, style='board', canopy=False, room=rid, street=s))
        return out

    def _hall_rid(self, s, k):
        return next(self.rid[(k, i)] for i, r in enumerate(self.plan.floors[k].rooms) if r.kind == 'stair' and r.chunk == s * self.storeys + k)

    def _dice(self, *key):
        return crc32(':'.join(map(str, (self.bid, *key))).encode()) % 1000 / 1000

    def _window(self, sd, h):
        style, self.style = self.style, 'mixed' if h.get('pvc') else 'soviet'
        try:
            super()._window(sd, h)
        finally:
            self.style = style
        if h['type'] == 'louvre':               # the glazing of a stair hall in rows of low panes
            f0, f1 = self._depths(h)
            n = max(2, round((h['y1'] - h['y0']) / 0.48))
            for i in range(1, n):
                y = h['y0'] + (h['y1'] - h['y0']) * i / n
                sd.box(self.geo['deco'], h['a0'] + 0.045, h['a1'] - 0.045, f0 - 0.012, f1 + 0.012, y - 0.045, y + 0.045, self.trim, skip=('lo', 'hi'))

    def _door(self, sd, h):
        q = self.q.get('entrance') or {}
        trim, self.trim = self.trim, A('ex_trim', q.get('frame', '#5a3b2e'))
        fs = self.spec['facades']
        self.spec['facades'] = [dict(side='street', door=dict(colour=q.get('door', '#4a2f28')))]
        try:
            super()._door(sd, h)
        finally:
            self.trim, self.spec['facades'] = trim, fs

    def _porch(self, sd, h):
        pass                                    # `_entrances` makes one slab and one canopy for both doors

    def _balcony(self, sd, h, fl):
        pass                                    # `_balconies`

    def _side_holes(self, fl, r, sd):
        out = super()._side_holes(fl, r, sd)
        if r.kind != 'stair' or sd.name != 'street':
            return out
        y, hc = (CELLAR, CELLAR_H) if fl.level < 0 else (fl.level * self.sh, self.sh - plans.SLAB)
        for h in self.holes_of_halls(r):
            y0, y1 = max(0.0, h[2] - y), min(hc, h[3] - y)
            if y1 - y0 > 0.02:
                out.append((h[0], h[1], y0, y1, None))
        return out

    def holes_of_halls(self, r):
        """The openings of the street wall of a stair hall: (a0, a1, y0, y1)."""
        return [(h['a0'], h['a1'], h['y0'], h['y1']) for h in self.holes if h['side'] == 'street' and (h['kind'] == 'door' or h.get('stair')) and r.u0 < (h['a0'] + h['a1']) / 2 < r.u1]

    # ---- the inside
    def _floor(self, fl):
        if fl.level >= 0:
            return super()._floor(fl)
        info = [self._room(fl, i, r, self.rid[(-1, i)], CELLAR, CELLAR_H, [], [s.opening for s in fl.stairs]) for i, r in enumerate(fl.rooms)]
        self._wall_holes(fl, CELLAR, info)
        for st in fl.stairs:
            self._stairs(fl, st, CELLAR)
        for i, r in enumerate(fl.rooms):
            self._furnish(fl, i, r, info[i], CELLAR, CELLAR_H, [])

    def _finish(self, r):
        if r.chunk >= self.n * self.storeys and r.kind != 'stair':
            return A('in_whitewash', '#bdb8aa'), None, 0, A('in_concrete', '#85817a'), A('in_whitewash', '#c6c2b6')
        if r.kind == 'stair':                   # `_paint_halls` paints it along the flights
            return A('in_whitewash', '#dedacf'), None, 0, A('in_concrete', '#96928a'), A('in_whitewash', '#e2dfd5')
        return super()._finish(r)

    def _paint_halls(self):
        """The oil paint of the stair halls: 1.5 m over each floor, each landing and along each flight."""
        white, paint = A('in_whitewash', '#dedacf'), A('in_paint', ('#6f8f8a', '#7d93a0', '#8f9c72', '#8a7a5c', '#7f9a86')[int(self._dice('stair') * 5)])
        half, n = self.sh / 2, self.storeys
        v1, vl, vm = self.vb(V_MID), self.vb(V_LOW), self.vb(V_MAIN)
        for c, G in self.chunks.items():
            deep = c >= n * self.n
            s, k = (c - n * self.n, -1) if deep else divmod(c, n)
            hall = self._rect(s, *ROOMS['S'][3:])
            p0, p1 = self.ua(s, PART[0]), self.ua(s, PART[1])
            # the lines of the floor beside a wall: (v from, v to, height there, height here)
            up = [(vm, v1, i * self.sh, i * self.sh + half) for i in range(-1, n - 1)]
            on = [(hall[1], v1, i * self.sh + half, i * self.sh + half) for i in range(-1, n - 1)]
            down = [(v1, vm, i * self.sh + half, (i + 1) * self.sh) for i in range(n - 1)]
            flat = [(vm, hall[3], i * self.sh, i * self.sh) for i in range(n)]
            cellar = [(vm, v1, CELLAR, ENTRY), (hall[1], v1, ENTRY, ENTRY), (vm, hall[3], CELLAR, CELLAR)]
            lobby = [(hall[1], vl, ENTRY, ENTRY), (vl, vm, ENTRY, 0.0)]
            rows = {'left': [q for q in up + on if q[2] >= 0] + flat + cellar, 'right': down + [q for q in on if q[2] >= 0] + flat + lobby, 'in': cellar, 'out': lobby}
            g = G['solid']
            new = DGeo()
            for fi, f in enumerate(g.F):
                P = [g.V[i] for i in f]
                new.part, new.keep = g.A[fi]
                side = None
                if g.M[fi] == white and hall[0] - 0.01 < P[0][0] < hall[2] + 0.01 and P[0][1] < hall[3] + 0.01:
                    us, vs = [p[0] for p in P], [p[1] for p in P]
                    if max(us) - min(us) < 1e-5:
                        side = next((m for m, u in (('left', hall[0]), ('right', hall[2]), ('in', p0), ('out', p1)) if abs(us[0] - u) < 1e-3), None)
                    elif max(vs) - min(vs) < 1e-5 and max(p[2] for p in P) - min(p[2] for p in P) > 1e-3:
                        side = 'front' if abs(vs[0] - hall[1]) < 1e-3 else 'wall' if abs(vs[0] - hall[3]) < 1e-3 else None
                if side is None:
                    a = self._uv_at(g, fi)
                    new.poly(P, g.M[fi], None, a, [g.N[i] for i in f] if f[0] in g.N else None)
                    continue
                nn = k16.newell(P)
                if side in ('front', 'wall'):
                    at = 0
                    lines = [(hall[0] - 1, hall[2] + 1, i * self.sh + half, i * self.sh + half) for i in range(n - 1)] + [(hall[0] - 1, hall[2] + 1, ENTRY, ENTRY)] if side == 'front' else \
                        [(hall[0] - 1, hall[2] + 1, i * self.sh, i * self.sh) for i in range(n)] + ([(hall[0] - 1, hall[2] + 1, CELLAR, CELLAR)] if deep else [])
                else:
                    at, lines = 1, rows[side]
                rest = [[(p[at], p[2]) for p in P]]
                done = []
                for a, b, ya, yb in lines:
                    a, b, ya, yb = (a, b, ya, yb) if a < b else (b, a, yb, ya)
                    m = (yb - ya) / (b - a)
                    cuts = [(-a, 1, 0), (b, -1, 0), (m * a - ya, -m, 1), (ya - m * a + 1.5, m, -1)]      # right of a, left of b, over the line, under the edge of the paint
                    left = []
                    for q in rest:
                        for c0, c1, c2 in cuts:
                            o = clip_half(q, -c0, -c1, -c2)
                            if len(o) > 2 and _area2(o) > 1e-6:
                                left.append(o)
                            q = clip_half(q, c0, c1, c2)
                            if len(q) < 3 or _area2(q) < 1e-6:
                                q = None
                                break
                        if q:
                            done.append(q)
                    rest = left
                for qs, mat in ((rest, white), (done, paint)):
                    for q in qs:
                        new.poly([(p[0], P[0][1], p[1]) if at == 0 else (P[0][0], p[0], p[1]) for p in q], mat, nn)
            g.V, g.F, g.UV, g.M, g.N, g.A = new.V, new.F, new.UV, new.M, new.N, new.A

    @staticmethod
    def _uv_at(g, fi):
        return [g.UV[i] for i in g.F[fi]]

    def _stairs(self, fl, st, y):
        """The flights of one storey of one section, with what stands between its ceiling and the floor above."""
        k = fl.level
        r = next(r for r in fl.rooms if r.kind == 'stair' and r.chunk == st.chunk)
        rid = self.rid[(k, fl.rooms.index(r))]
        G = self.chunks[st.chunk]
        g, d, col = G['solid'], G['deco'], G['col']
        s = st.chunk // self.storeys if k >= 0 else st.chunk - self.n * self.storeys
        g.part = d.part = col.part = rid
        g.keep = d.keep = 1
        ua = lambda a: self.ua(s, a)
        hall = self._rect(s, *ROOMS['S'][3:])
        v0, v1, vl, vm = hall[1], self.vb(V_MID), self.vb(V_LOW), self.vb(V_MAIN)
        L, R = (hall[0] + 0.005, ua(BAND_L[1])), (ua(BAND_R[0]), hall[2] - 0.005)       # a slit to the wall: no common plane
        low = self._finish(r)[0]
        conc, edge, top = A('in_concrete', '#8f8b84'), A('in_whitewash', '#d9d5c9'), A('in_concrete', '#7d7a74')
        half, slab = self.sh / 2, plans.SLAB

        def wall(line, ys, holes=()):
            """The parts of the three outer walls of the hall between two heights: `line` = [(side, a0, a1)]."""
            for name, a0, a1 in line:
                sd = Side(name, hall)
                hs = [h for h in holes if name == 'street' and h[1] > a0 and h[0] < a1 and h[3] > ys[0] + 1e-3 and h[2] < ys[1] - 1e-3]
                ac = self._thin(sorted({a0, a1, *(v for h in hs for v in h[:2])}))
                yc = self._thin(sorted({*ys, *(v for h in hs for v in h[2:] if ys[0] < v < ys[1])}))
                for p, q in zip(ac, ac[1:]):
                    for z0, z1 in zip(yc, yc[1:]):
                        if not any(h[0] < (p + q) / 2 < h[1] and h[2] < (z0 + z1) / 2 < h[3] for h in hs):
                            sd.quad(g, p, q, 0, z0, z1, low, out=False)

        def flight(band, va, za, vb_, zb, n, inner):
            run, sg = abs(vb_ - va) / (n - 1), 1 if vb_ > va else -1
            rise = (zb - za) / n
            pitch = lambda v: za + (v - va) * sg * (zb - za) / abs(vb_ - va)
            x0, x1 = band
            for i in range(1, n):
                a, b = va + sg * (i - 1) * run, va + sg * i * run
                z, sa, sb = za + i * rise, pitch(a) - 0.19, pitch(b) - 0.19
                c = [(x0, a, sa), (x1, a, sa), (x1, b, sb), (x0, b, sb), (x0, a, z), (x1, a, z), (x1, b, z), (x0, b, z)]
                k16.hexa(d, c, lambda key, fc, nh: top if nh[2] > 0.05 and abs(nh[1]) < 0.02 else conc)
            e = 0.06 * sg
            for (p, q), dz0, dz1 in ((band, -0.12, 0.0), ((inner - 0.02, inner + 0.02), 0.0, 1.1)):
                k16.hexa(col, [(p, va - e, za + dz0), (q, va - e, za + dz0), (q, vb_ + e, zb + dz0), (p, vb_ + e, zb + dz0), (p, va - e, za + dz1), (q, va - e, za + dz1), (q, vb_ + e, zb + dz1), (p, vb_ + e, zb + dz1)], 'dt_in_concrete')
            rail = A('in_wood_dark', '#6b4326')
            k16.beam(d, (inner, va, za + 0.94), (inner, vb_, zb + 0.94), 0.05, 0.05, rail)
            for i in range(1, n):
                v = va + sg * (i - 0.5) * run
                k16.box(d, inner - 0.009, inner + 0.009, v - 0.009, v + 0.009, za + i * rise, pitch(v) + 0.915, A('in_metal', '#5f6f6a'), skip=('-z', '+z'))

        def rail(a0, a1, v, z):
            k16.beam(d, (a0, v, z + 0.94), (a1, v, z + 0.94), 0.05, 0.05, A('in_wood_dark', '#6b4326'))
            for i in range(1, max(2, int((a1 - a0) / 0.15) + 1)):
                a = a0 + 0.15 * i - 0.05
                if a < a1 - 0.03:
                    k16.box(d, a - 0.009, a + 0.009, v - 0.009, v + 0.009, z, z + 0.915, A('in_metal', '#5f6f6a'), skip=('-z', '+z'))
            k16.box(col, a0, a1, v - 0.02, v + 0.02, z, z + 1.1, 'dt_in_concrete')

        def slabs(a0, a1, b1, z):
            """The floor and the underside of a half landing: 2 cm into the walls, no crack of light at the edges."""
            for y_, m, nz in ((z, conc, 1), (z - 0.2, edge, -1)):
                g.poly([(a0, v0 - TUCK, y_), (a1, v0 - TUCK, y_), (a1, b1, y_), (a0, b1, y_)], m, (0, 0, nz))

        holes = self.holes_of_halls(plans.Room('', 'stair', *hall))
        pit = lambda ys, hs=(): wall([('street', hall[0], hall[2]), ('left', v0, vm), ('right', v0, vm)], ys, hs)
        p0, p1 = ua(PART[0]), ua(PART[1])
        if k >= 0:
            pit((y + self.sh - slab, y + self.sh), holes)
            # the front of the landing above and of its slab
            g.poly([(hall[0], vm, y + self.sh - slab), (hall[2], vm, y + self.sh - slab), (hall[2], vm, y + self.sh), (hall[0], vm, y + self.sh)], edge, (0, -1, 0))
            flight(L, vm, y, v1, y + half, int(round(half / 0.1556)), L[1])
            flight(R, v1, y + half, vm, y + self.sh, int(round(half / 0.1556)), R[0])
            z = y + half
            slabs(hall[0] - TUCK, hall[2] + TUCK, v1, z)
            g.poly([(hall[0], v1, z - 0.2), (hall[2], v1, z - 0.2), (hall[2], v1, z), (hall[0], v1, z)], edge, (0, 1, 0))
            rail(L[1], R[0], vm, y)
            rail(L[1], R[0], v1, z)
            if k == self.storeys - 2:
                rail(hall[0] + 0.01, R[0], vm, y + self.sh)
        if k == 0:                              # the lowest flight, from the right street door
            wall([('street', p1, hall[2]), ('right', v0, vm)], (ENTRY, 0.0), holes)
            g.poly([(p1 - TUCK, v0 - TUCK, ENTRY), (hall[2] + TUCK, v0 - TUCK, ENTRY), (hall[2] + TUCK, vl, ENTRY), (p1 - TUCK, vl, ENTRY)], conc, (0, 0, 1))
            flight(R, vl, ENTRY, vm, 0.0, 6, R[0])
            g.poly([(p1, vl, ENTRY), (R[0], vl, ENTRY), (R[0], vm, 0.0), (p1, vm, 0.0)], conc, (0, 0, 1))
            # the partition over the stairs to the basement: under the half landing and along the flight
            g.poly([(p1, v0, ENTRY), (p1, v1, ENTRY), (p1, v1, half - 0.2), (p1, v0, half - 0.2)], low, (1, 0, 0))
            g.poly([(p1, v1, ENTRY), (p1, vl, ENTRY), (p1, vm, 0.0), (p1, v1, half)], low, (1, 0, 0))
            g.poly([(p0, v1, half), (p1, v1, half), (p1, vm, 0.0), (p0, vm, 0.0)], edge, (0, 0, 1))
            # the letter boxes of the post on the right wall, one for each flat
            for i in range(3 * self.storeys):
                v, z = v0 + 0.25 + 0.26 * (i % 5), ENTRY + 1.05 + 0.36 * (i // 5)
                k16.box(d, hall[2] - 0.13, hall[2], v, v + 0.25, z, z + 0.34, A('in_metal', ('#5b6c78', '#5b6c78', '#52616c', '#66767f')[int(self._dice('post', s, i) * 4)]), skip=('+x',))
                k16.box(d, hall[2] - 0.134, hall[2] - 0.13, v + 0.05, v + 0.20, z + 0.25, z + 0.27, A('in_misc', '#1f2224'), skip=('+x',))
        if k < 0:                               # from the left street door down
            front = [h for h in holes if h[1] < p1]
            wall([('street', hall[0], p0), ('left', v0, vm)], (-slab, 0.0), front)
            g.poly([(p0, v0, -slab), (p0, v1, -slab), (p0, v1, half - 0.2), (p0, v0, half - 0.2)], low, (-1, 0, 0))
            g.poly([(p0, v1, -slab), (p0, vm, -slab), (p0, vm, 0.0), (p0, v1, half)], low, (-1, 0, 0))
            g.poly([(hall[0], vm, -slab), (p0, vm, -slab), (p0, vm, 0.0), (hall[0], vm, 0.0)], edge, (0, -1, 0))
            n = 10
            flight((hall[0] + 0.005, p0 - 0.02), vm, CELLAR, v1, ENTRY, n, p0 - 0.07)
            z = ENTRY
            slabs(hall[0] - TUCK, p0 + TUCK, v1, z)
            g.poly([(hall[0], v1, z - 0.2), (p0, v1, z - 0.2), (p0, v1, z), (hall[0], v1, z)], edge, (0, 1, 0))
            # the pipes of the heating under the ceiling of the passage
            p = next(q for q in fl.rooms if q.name == 'Подвал' and q.chunk == st.chunk)
            d.part = self.rid[(k, fl.rooms.index(p))]
            for e, rad, c in ((0.10, 0.055, '#b9b3a3'), (0.24, 0.045, '#a8a294'), (0.34, 0.018, '#6a5a4e')):
                k16.beam(d, (p.u0 + 0.01, p.v1 - e, CELLAR + 2.11 - rad), (p.u1 - 0.01, p.v1 - e, CELLAR + 2.11 - rad), rad * 2, rad * 2, A('in_fabric', c) if rad > 0.03 else A('in_metal', c))
        g.keep = d.keep = 0

    # ---- the walls outside
    def _wall(self, key):
        """The material of a part of the walls: [material, colour] in `skin`, else the wall of the spec."""
        q = (self.q.get('skin') or {}).get(key)
        mats = {'brick_red': 'ex_brick_red', 'silicate': 'ex_brick_silicate', 'plaster': 'ex_plaster', 'panel': 'ex_panel'}
        w = self.spec['wall']
        return A(*q) if q else A(mats.get(w['mat'], 'ex_panel'), w['colour'])

    def _bands(self):
        """The heights where the painted band of a storey begins and ends."""
        q = (self.q.get('skin') or {}).get('band')
        return [(k * self.sh + q['y0'], k * self.sh + q['y1']) for k in range(self.storeys + 1)] if q else []

    def _banded(self):
        return ('street', 'back') if self.q['skin']['band'].get('back') else ('street',)

    def _skin_cuts(self, side):
        q = self.q.get('skin') or {}
        a = []
        if q.get('band') and side in self._banded():
            a = [x for s in range(self.n) for x in self._band_span(s)]
        if q.get('joint'):
            a = a + self._grid(side)
            return a, [y for b in self._bands() for y in b if y < self.eave] + [k * self.sh - 0.02 for k in range(1, self.storeys + 1)]
        return a, [y for b in self._bands() for y in b if y < self.eave]

    def _grid(self, side):
        """The vertical joints between the wall panels of a facade."""
        if side in ('street', 'back'):
            return [self.ua(s, a) for s in range(self.n) for a in (0.0, 3.2, 6.4, 9.6, 12.8)][1:]
        return [self.vb(3.3), self.vb(7.3)]

    def _tone(self, mat, side, a, y):
        """Each wall panel left the works in its own tone: three shades of the colour."""
        i = (sum(v < a for v in self._grid(side)), int((y + 0.02) // self.sh))
        name, colour = mat.split('|')
        f = (0.95, 1.0, 1.0, 1.05)[int(self._dice('tone', side, *i) * 4)]
        return mat if f == 1.0 else A(name[3:], '#' + ''.join(f'{min(255, round(int(colour[k:k + 2], 16) * f)):02x}' for k in (1, 3, 5)))

    def _band_span(self, s):
        q = self.q['skin']['band']
        left, right = self.q['balconies'][s]
        a0 = q['a0'] if left or s else 0.0
        a1 = SEC - q['a0'] if right or s < self.n - 1 else SEC
        return (self.ua(s, a0) if a0 else 0.0 if s == 0 else self.ua(s, 0), self.ua(s, a1) if a1 < SEC else self.L if s == self.n - 1 else self.ua(s, SEC))

    def _skin(self, side, a, y, mat):
        mat = self._cover(side, a, y, mat)
        return self._tone(mat, side, a, y) if (self.q.get('skin') or {}).get('joint') else mat

    def _cover(self, side, a, y, mat):
        q = self.q.get('skin') or {}
        if side in ('left', 'right') and q.get('end'):
            return self._wall('end')
        if q.get('band') and side in self._banded() and any(p < a < r for s in range(self.n) for p, r in [self._band_span(s)]) and any(p < y < r for p, r in self._bands()):
            return self._wall('paint')
        return mat

    def _plinth(self, rect, po, skip, foot):
        """The plinth with the windows of the basement; between the street doors the wall goes down to the porch."""
        g = self.geo['solid']
        g.keep = 1
        yb = self.gmin - self.y0 - 0.8
        mat = A('ex_plinth', (self.q.get('skin') or {}).get('plinth', '#8d8980'))
        out = (-po, -po, self.L + po, self.W + po)
        gates = [(self.ua(s, 6.45), self.ua(s, 9.55)) for s in range(self.n)]
        pan = self._wall('gate')
        for n in ('street', 'back', 'left', 'right'):
            so, si = Side(n, out), Side(n, rect)
            runs = [(so.lo, so.hi)]
            if n == 'street':
                for p, q in gates:
                    runs = [z for a, b in runs for z in ((a, min(b, p)), (max(a, q), b)) if z[1] - z[0] > 1e-3]
            wins = [h for h in self.holes if h['side'] == n and h['kind'] == 'win' and h['y1'] < foot]
            for a0, a1 in runs:
                hs = [h for h in wins if a0 < h['a0'] < a1]
                ac = [a0, *sorted(v for h in hs for v in (h['a0'], h['a1'])), a1]
                for p, q in zip(ac, ac[1:]):
                    h = next((h for h in hs if h['a0'] < (p + q) / 2 < h['a1']), None)
                    for z0, z1 in ((yb, h['y0']), (h['y1'], foot)) if h else ((yb, foot),):
                        so.quad(g, p, q, 0, z0, z1, mat)
                for h in hs:                    # the depth of the plinth before the wall
                    P = lambda a, d, y: si.P(a, d, y)
                    al = (1, 0, 0) if si.along_u else (0, 1, 0)
                    for a, sg in ((h['a0'], 1), (h['a1'], -1)):
                        g.poly([P(a, -po, h['y0']), P(a, 0, h['y0']), P(a, 0, h['y1']), P(a, -po, h['y1'])], mat, tuple(sg * v for v in al))
                    for y, z in ((h['y0'], 1), (h['y1'], -1)):
                        g.poly([P(h['a0'], -po, y), P(h['a1'], -po, y), P(h['a1'], 0, y), P(h['a0'], 0, y)], mat, (0, 0, z))
                i0, i1 = max(a0, si.lo) if a0 > so.lo + 1e-6 else si.lo, min(a1, si.hi) if a1 < so.hi - 1e-6 else si.hi
                g.poly([so.P(a0, 0, foot), so.P(a1, 0, foot), si.P(i1, 0, foot), si.P(i0, 0, foot)], mat, (0, 0, 1))
        # the earth round the basement: what one sees and stands on while the rooms are not loaded
        e, z0, z1 = PIT, CELLAR - 0.06, ENTRY - 0.22
        earth = A('ex_concrete', '#6f6a60')
        box = (e, e, self.L - e, self.W - e)
        g.poly([(box[0], box[1], z0), (box[2], box[1], z0), (box[2], box[3], z0), (box[0], box[3], z0)], earth, (0, 0, 1))
        for n in ('street', 'back', 'left', 'right'):
            si = Side(n, box)
            si.quad(g, si.lo, si.hi, 0, z0, z1, earth, out=False)
        sd = Side('street', rect)
        for s, (p, q) in enumerate(gates):
            ds = [h for h in self.holes if h['kind'] == 'door' and h['street'] == s]
            ac = [p, *sorted(v for h in ds for v in (h['a0'], h['a1'])), q]
            for a, b in zip(ac, ac[1:]):
                shut = not any(h['a0'] < (a + b) / 2 < h['a1'] for h in ds)
                sd.quad(g, a, b, 0, yb, foot if shut else ENTRY, pan)
            for a, sg in ((p, 1), (q, -1)):     # the ends of the plinth beside the doors
                g.poly([(a, -po, yb), (a, 0, yb), (a, 0, foot), (a, -po, foot)], mat, (sg, 0, 0))
        g.keep = 0

    def _joints(self):
        """The joints between the wall panels: strips of mortar, 6 mm before the wall; the inserts between the windows."""
        q = self.q.get('skin') or {}
        d = self.geo['deco']
        d.part = 0
        sd = Side('street', self.rect)
        taken = {n: [(h['a0'] - 0.03, h['a1'] + 0.03, h['y0'] - 0.03, h['y1'] + 0.03) for h in self.holes if h['side'] == n] for n in ('street', 'back', 'left', 'right')}
        taken['street'] += [(self.ua(s, 6.40), self.ua(s, 9.60), -3.0, DOOR_TOP + 0.16) for s in range(self.n)]
        flank = (self.q.get('stair') or {}).get('flank')
        for s in range(self.n):
            rows = []
            if q.get('insert'):
                for k in range(self.storeys):
                    y = k * self.sh
                    if q.get('fill'):
                        rows += self._between('street', s, k)
                    else:
                        rows += [(self.ua(s, a0), self.ua(s, a1), y + SILL, y + HEAD) for a0, a1 in (INSERT_L, (SEC - INSERT_L[1], SEC - INSERT_L[0]))]
            if flank:
                w = (self.q['stair']).get('flank_w', 0.72)
                rows += [(p, r, y0, y1) for a0, a1, y0, y1 in self._stair_windows(s) for p, r in ((a0 - 0.06 - w, a0 - 0.06), (a1 + 0.06, a1 + 0.06 + w))]
            for a0, a1, y0, y1 in rows:
                taken['street'].append((a0, a1, y0, y1))
                self._panel(d, sd, a0, a1, y0, y1, flank == 'relief')
            if q.get('fill') and q.get('insert'):
                for k in range(self.storeys):
                    for a0, a1, y0, y1 in self._between('back', s, k):
                        self._panel(d, Side('back', self.rect), a0, a1, y0, y1, False)
        if not q.get('joint'):
            return
        mat, w = A('ex_plaster', q['joint']), 0.016
        top = self.eave + PARAPET - 0.32
        for n in ('street', 'back', 'left', 'right'):
            sd = Side(n, self.rect)
            lines = self._grid(n)
            level = [k * self.sh - 0.02 for k in range(1, self.storeys + 1)]
            boxes = taken[n]
            strips = [(a - w, a + w, PLINTH_TOP + 0.02, top, 1) for a in lines] + [(sd.lo + 0.004, sd.hi - 0.004, y - w, y + w, 0) for y in level]
            for a0, a1, y0, y1, up in strips:
                runs = [(y0, y1)] if up else [(a0, a1)]
                for b in boxes:
                    if up and b[0] < a1 and b[1] > a0 or not up and b[2] < y1 and b[3] > y0:
                        c0, c1 = (b[2], b[3]) if up else (b[0], b[1])
                        runs = [z for p, r in runs for z in ((p, min(r, c0)), (max(p, c1), r)) if z[1] - z[0] > 0.02]
                if up:                          # the level ones go through
                    for y in level:
                        runs = [z for p, r in runs for z in ((p, min(r, y - w)), (max(p, y + w), r)) if z[1] - z[0] > 0.02]
                for p, r in runs:
                    sd.quad(d, *((a0, a1, -0.006, p, r) if up else (p, r, -0.006, y0, y1)), mat)

    def _between(self, side, s, k):
        """The panels between the two windows of a flat that stand nearest to each other: (a0, a1, y0, y1)."""
        y, out = k * self.sh, []
        lo, hi = self.ua(s, 0), self.ua(s, SEC)
        ws = sorted((h['a0'], h['a1']) for h in self.holes if h['side'] == side and h['kind'] == 'win' and h['floor'] == k and not h.get('stair') and h['y0'] > y and lo < h['a0'] < hi)
        for (_, a), (b, _) in zip(ws, ws[1:]):
            # a gap between two windows grows with the flats: 1.35 m and the part of the middles of the windows
            if 0.5 < b - a < 1.4 * self.ku + 1.5 * (self.ku - 1) and not a < self.ua(s, 8.0) < b:
                rows = [(a + 0.06, b - 0.06)] if b - a < 1.7 else [(a + 0.06, a + 0.86), (b - 0.86, b - 0.06)]
                out += [(p, r, y + SILL, y + HEAD) for p, r in rows]
        return out

    def _panel(self, d, sd, a0, a1, y0, y1, relief):
        """A panel between two windows: painted boards or sheet, or a concrete relief of pyramids."""
        q = self.q.get('skin') or {}
        if not relief:
            sd.box(d, a0, a1, -0.018, 0, y0, y1, A(*q['insert']) if isinstance(q.get('insert'), list) else A('ex_boards_v', q.get('insert') or '#c2a254'), skip=('in',))
            return
        mat = A('ex_concrete', q.get('relief', '#8b8a84'))
        sd.box(d, a0, a1, -0.03, 0, y0, y1, mat, skip=('in', 'out'))
        nx, ny = 4, max(3, round((y1 - y0) / (a1 - a0) * 4))
        P = lambda i, j, e: sd.P(a0 + (a1 - a0) * i / nx, -e, y0 + (y1 - y0) * j / ny)
        for i in range(nx):
            for j in range(ny):
                c, tip = [P(i, j, 0.03), P(i + 1, j, 0.03), P(i + 1, j + 1, 0.03), P(i, j + 1, 0.03)], P(i + 0.5, j + 0.5, 0.085)
                for m in range(4):
                    d.poly([c[m], c[(m + 1) % 4], tip], mat, sd.n)

    # ---- balconies
    def _balconies(self):
        if not any(h['type'] == 'balcony_door' for h in self.holes if h['kind'] == 'win'):
            return
        for s in range(self.n):
            left, right = self.q['balconies'][s]
            spans = [('street', SEC - BALCONY_L[1], SEC - BALCONY_L[0])] * left + [('street', *BALCONY_L)] * right
            spans += [('back', *BALCONY_REAR[i]) for i in self.q.get('rear', [1, 2])]
            for side, x0, x1 in spans:
                for k in range(1, self.storeys):
                    self._slab(Side(side, self.rect), *self.ux2(s, x0, x1), k * self.sh, self._dice('b', side, s, round(x0), k), self._dice('c', side, s, round(x0), k))

    def _slab(self, sd, a0, a1, z, dice, other):
        """A balcony: the slab on its support, steel posts, two screens with a gap, the rail; some are closed in."""
        g, d = self.geo['solid'], self.geo['deco']
        dep = 0.86
        wall = [sd.b6(sd.lo - 1, sd.hi + 1, 0, 1, z - 2, z + 3)]
        conc = A('ex_concrete', '#9c9990')
        union(g, [(*sd.b6(a0, a1, -dep, 0, z - 0.14, z - 0.04), conc), (*sd.b6(a0, a1, -dep * 0.22, 0, z - 0.30, z - 0.14), conc)], wall)
        metal = A('ex_metal', '#54575a')
        cols = self.q.get('screens') or ['#3f6f4c', '#8a8f8c', '#7d4a50', '#a7a08c', '#4b6f8a']
        sheet = A('ex_roof_metal' if other > 0.25 else 'ex_boards_v', cols[int(dice * len(cols)) % len(cols)])
        m, e, zr = (a0 + a1) / 2, 0.02, z + 0.99
        bx = [(*sd.b6(a - 0.025, a + 0.025, -dep - 0.025, -dep + 0.025, z - 0.04, zr), metal) for a in (a0 + 0.03, m, a1 - 0.03)]
        bx += [(*sd.b6(a0 + 0.055, m - 0.025, -dep - 0.025, -dep + 0.025, zr - 0.05, zr), metal), (*sd.b6(m + 0.025, a1 - 0.055, -dep - 0.025, -dep + 0.025, zr - 0.05, zr), metal)]
        bx += [(*sd.b6(a - 0.02, a + 0.02, -dep + 0.025, 0, zr - 0.045, zr - 0.005), metal) for a in (a0 + 0.03, a1 - 0.03)]
        for p, q in ((a0 + 0.005, m - 0.05), (m + 0.05, a1 - 0.005)):
            bx.append((*sd.b6(p, q, -dep - 0.045, -dep - 0.025, z + 0.03, z + 0.9), sheet))
        for a, o in ((a0 + 0.005, 0), (a1 - 0.005 - e, 0)):
            bx.append((*sd.b6(a, a + e, -dep + 0.025, -0.03, z + 0.03, z + 0.9), sheet))
        union(d, bx, wall + [sd.b6(a0, a1, -dep, 0, z - 0.14, z - 0.04)])
        if other < self.q.get('hoods', 0.12):   # a roof of sheet over it
            roof = A('ex_roof_metal', cols[int(other * 97) % len(cols)])
            P = sd.P
            k16.hexa(d, [P(a0, 0.02, z + 2.44), P(a1, 0.02, z + 2.44), P(a1, -dep - 0.12, z + 2.28), P(a0, -dep - 0.12, z + 2.28), P(a0, 0.02, z + 2.47), P(a1, 0.02, z + 2.47), P(a1, -dep - 0.12, z + 2.31), P(a0, -dep - 0.12, z + 2.31)], roof)
            for a in (a0 + 0.045, a1 - 0.045):
                k16.box(d, *sd.b6(a - 0.015, a + 0.015, -dep - 0.015, -dep + 0.015, zr, z + 2.285), metal, skip=('-z', '+z'))
        elif dice * 7 % 1 < 0.35:               # a box of flowers on the rail
            f0 = a0 + 0.25 + other * (a1 - a0 - 1.2)
            sd.box(d, f0, f0 + 0.6, -dep - 0.07, -dep + 0.07, zr + 0.001, zr + 0.14, A('ex_plaster', '#9a5a3c'), skip=('-z',))
            rnd = random.Random(int(dice * 1e4))
            for i in range(9):
                a, r = f0 + 0.05 + i * 0.0625, 0.05 + 0.03 * rnd.random()
                c, y = A('ex_trim', rnd.choice(('#b5324c', '#4d6b35', '#4d6b35', '#c65a86', '#d9d2c8'))), zr + 0.13 + 0.07 * rnd.random()
                o = -dep + rnd.uniform(-0.05, 0.05)
                k16.box(d, *sd.b6(a - r, a + r, o - r, o + r, y - r, y + r), c, skip=('-z',))
        col = self.geo.setdefault('col', DGeo())
        for p, q, s, t in ((a0, a1, dep + 0.02, dep - 0.02), (a0, a0 + 0.04, dep - 0.02, 0), (a1 - 0.04, a1, dep - 0.02, 0)):
            k16.box(col, *sd.b6(p, q, -s, -t, z - 0.04, z + 1.1), 'dt_ex_metal')

    # ---- the street doors: one porch, one canopy on two posts
    def _entrances(self):
        sd = Side('street', self.rect)
        g, d = self.geo['solid'], self.geo['deco']
        q = {'canopy': '#7f8b90', 'post': '#4a2c26', 'door': '#4a2f28', **(self.q.get('entrance') or {})}
        d.part = g.part = 0
        pan = self._wall('gate')
        for s in range(self.n):
            a0, a1 = self.ua(s, 6.35), self.ua(s, 9.65)
            face, top = 0.018, DOOR_TOP + 0.12
            ds = sorted((h for h in self.holes if h['kind'] == 'door' and h['street'] == s), key=lambda h: h['a0'])
            p, r = self.ua(s, 6.45), self.ua(s, 9.55)
            cuts = [p, *(v for h in ds for v in (h['a0'], h['a1'])), r]
            bx = [(*sd.b6(a, b, -face, 0, ENTRY, top), pan) for a, b in zip(cuts[::2], cuts[1::2])] + [(*sd.b6(h['a0'], h['a1'], -face, 0, DOOR_TOP, top), pan) for h in ds]
            union(g, bx, [(0, self.L, 0, self.W, -9, 50)])
            dep = q.get('dep', 2.5)
            self.fronts.append((sd.name, a0 - 0.05, a1 + 0.05, -9.0, 1.75))
            if ENTRY - min(self.ground_at(*sd.P(a, -b, 0)[:2]) for a in (a0, (a0 + a1) / 2, a1) for b in (0.3, dep)) > 0.02:
                self._flight(sd, a0, a1, dep, ENTRY - 0.01, A('ex_concrete', '#98948b'), (False, False), True)
            # the canopy falls a little to the front; its edge is sheet
            z, zf = 1.57, 1.45
            P = sd.P
            slab, rim = A('ex_concrete', '#8b8880'), A('ex_roof_metal', q['canopy'])
            c = [P(a0, 0.0, z), P(a1, 0.0, z), P(a1, -dep, zf), P(a0, -dep, zf)]
            k16.hexa(g, c + [(v[0], v[1], v[2] + 0.10) for v in c], lambda key, fc, nh: rim if abs(nh[1]) < 0.5 and abs(nh[0]) > 0.5 or nh[2] > 0.02 or nh[1] < -0.5 else slab if nh[2] < -0.02 else None)
            for a in (a0 + 0.14, a1 - 0.14) if q.get('posts', True) else ():
                y = ENTRY - 0.01
                lo = min(self.ground_at(a, -dep + 0.18), y) - 0.3 if not any(f[1] <= a <= f[2] for f in self.flights) else y
                k16.box(g, *sd.b6(a - 0.05, a + 0.05, -dep + 0.13, -dep + 0.23, lo, zf + 0.01), A('ex_metal', q['post']), skip=('-z', '+z'))
            # the plate with the numbers of the flats over the right door, the mat, the letter box of the post
            m = (ds[1]['a0'] + ds[1]['a1']) / 2
            sd.box(d, m - 0.16, m + 0.16, -face - 0.012, -face, DOOR_TOP + 0.03, DOOR_TOP + 0.10, A('ex_metal', '#23262a'), skip=('in',))
            self._bench(s, a1 + 0.5)
            self._fins(s)

    def _fins(self, s):
        """The two brick piers beside the glazing of a stair hall, from the ground to the roof, with slabs between them."""
        q = self.q.get('fins')
        if not q:
            return
        sd, g = Side('street', self.rect), self.geo['solid']
        dep, top = q.get('dep', 1.35), self.eave + PARAPET + 0.05
        lo = self.gmin - self.y0 - 0.8
        mat, slab = A(*q['mat']), A('ex_concrete', '#8d8b85')
        xs = ((self.ua(s, 5.92), self.ua(s, 6.28)), (self.ua(s, 9.72), self.ua(s, 10.08)))
        solid = [(0, self.L, 0, self.W, -9, 50), (-PLINTH_OUT, self.L + PLINTH_OUT, -PLINTH_OUT, self.W + PLINTH_OUT, -9, PLINTH_TOP)]
        bx = [(*sd.b6(a0, a1, -dep, 0, lo, top), mat) for a0, a1 in xs] + [(*sd.b6(xs[0][0] - 0.05, xs[1][1] + 0.05, -dep - 0.05, 0, top, top + 0.14), slab)]
        for k in range(1, self.storeys):
            y = k * self.sh - self.sh / 2
            bx.append((*sd.b6(xs[0][1], xs[1][0], -0.28, 0, y + 0.02, y + 0.5), slab))
            bx.append((*sd.b6(xs[0][1], xs[1][0], -0.28, 0, y + 1.4, y + 1.84), slab))
        union(g, bx, solid)
        b = sd.b6(xs[0][0], xs[1][1], -dep, 0, 0, 1)
        self.porch.append(b)

    def _bench(self, s, a):
        """A bench of three boards on two concrete blocks beside the porch."""
        sd = Side('street', self.rect)
        if self._dice('bench', s) > 0.7:
            return
        g = self.geo['solid']
        y = self.ground_at(a, -2.2)
        if abs(self.ground_at(a, -1.5) - y) > 0.06 or abs(self.ground_at(a, -2.9) - y) > 0.06:
            return
        for v in (1.55, 2.6):
            k16.box(g, a - 0.18, a + 0.18, -v - 0.25, -v, y - 0.2, y + 0.4, A('ex_concrete', '#a09d95'), skip=('-z',))
        for e in (-0.14, 0.0, 0.14):
            k16.box(g, a + e - 0.06, a + e + 0.06, -2.95, -1.45, y + 0.4, y + 0.44, A('ex_boards_h', '#6a3b2c'))
        self.porch.append((a - 0.2, a + 0.2, -3.0, -1.4, 0, 1))

    # ---- the roof
    def _roof_things(self):
        if self.spec['roof']['shape'] != 'flat':
            return
        g, d = self.geo['solid'], self.geo['deco']
        yd = self.eave + 0.1
        for s in range(self.n):
            for a, b in ((6.1, 2.4), (9.9, 2.4), (6.7, 7.3)):           # the shafts of the kitchens and baths
                u, v = self.ua(s, a), self.vb(b)
                union(g, [(u - 0.35, u + 0.35, v - 0.22, v + 0.22, yd, yd + 0.85, A('ex_brick_red', '#8b6a58')), (u - 0.41, u + 0.41, v - 0.28, v + 0.28, yd + 0.85, yd + 0.92, A('ex_concrete', '#8f8c85'))],
                      [(u - 0.41, u + 0.41, v - 0.28, v + 0.28, yd - 1, yd)])
            u, v = self.ua(s, 8.0), self.vb(4.2)                        # the hut of the roof hatch, an aerial
            union(g, [(u - 0.55, u + 0.55, v - 0.5, v + 0.5, yd, yd + 0.45, A('ex_roof_metal', '#6f7476'))], [(u - 0.55, u + 0.55, v - 0.5, v + 0.5, yd - 1, yd)])
            if s % 2 == 0:
                c, m = (self.ua(s, 11.5), self.vb(5.6)), A('ex_metal', '#9aa0a2')
                k16.cylinder(d, *c, yd - 0.02, yd + 3.0, 0.02, m, 6)        # its foot is under the felt
                k16.beam(d, (c[0] - 0.6, c[1] + 0.042, yd + 2.7), (c[0] + 0.7, c[1] + 0.042, yd + 2.7), 0.02, 0.02, m)
                for i in range(7):
                    x, l = c[0] - 0.55 + i * 0.19, 0.42 - i * 0.03
                    k16.beam(d, (x, c[1] + 0.042 - l, yd + 2.716), (x, c[1] + 0.042 + l, yd + 2.716), 0.010, 0.010, m)
        # the vents of the space under the roof
        y0 = self.storeys * self.sh + 0.05
        if self.eave - self.storeys * self.sh > 0.3:
            dark = A('ex_trim', '#2c2b29')
            for n in ('street', 'back'):
                sd = Side(n, self.rect)
                for s in range(self.n):
                    for a in (1.6, 4.8, 8.0, 11.2, 14.4):
                        u = self.ua(s, a)
                        sd.quad(d, u - 0.2, u + 0.2, -0.007, y0 + 0.04, y0 + 0.18, dark)


PIT = 0.2                               # the ground ends in the middle of the walls of a basement


def dig(ground, rings, gcut, add):
    """The ground in the `rings` (game x, z) of the houses with a basement goes: the whole triangles are cut (`gcut`), what of them lies outside of
    the walls comes back as new faces of the same material."""
    if not rings:
        return gcut
    for m in ground.data['meshes']:
        P, T = m['pos'], m['idx']
        cut = gcut.get(m['material']) or {}
        gone = set(cut.get('t') or ())
        mine, V, F, UV, C = set(), [], [], [], []
        for t in range(len(T) // 3):
            if t in gone:
                continue
            p = [tuple(P[3 * i:3 * i + 3]) for i in T[3 * t:3 * t + 3]]
            left = [p]
            for ring in rings:
                if max(q[0] for q in p) < min(r[0] for r in ring) or min(q[0] for q in p) > max(r[0] for r in ring) or max(q[2] for q in p) < min(r[1] for r in ring) or min(q[2] for q in p) > max(r[1] for r in ring):
                    continue
                left = [q for poly in left for q in _outside(poly, ring)]
            if len(left) == 1 and left[0] is p:
                continue
            mine.add(t)
            for poly in left:
                b = len(V)
                V += poly
                F += [(b, b + i, b + i + 1) for i in range(1, len(poly) - 1)]
                UV += [(q[0] / 2, q[2] / 2) for q in poly]
                C += [(1.0, 1.0, 1.0)] * len(poly)
        if mine:
            gcut[m['material']] = dict(n=len(T), t=sorted(gone | mine))
            fs = [f for f in F if _area(V, f) > 1e-5]
            if fs:
                add(f'solid__rd_dig_{ground.ij[0]}_{ground.ij[1]}', m['material'], V, fs, [UV[i] for f in fs for i in f], [C[i] for f in fs for i in f])
    return gcut


def spared(add, rings):
    """The `add` of a street that leaves the `rings` out: the new ground beside the roads goes through under a house as the old one
    did; in a basement it would be a lawn at the height of the windows."""
    boxes = [(min(p[0] for p in r), min(p[1] for p in r), max(p[0] for p in r), max(p[1] for p in r)) for r in rings]

    def put(name, material, verts, faces, uvs, colours, keep=1, normals=None):
        if not name.startswith('solid__rd_'):
            return add(name, material, verts, faces, uvs, colours, keep, normals)
        verts, F, UV, C, at = list(verts), [], [], [], 0
        normals = None if normals is None else list(normals)
        for f in faces:
            n, uv, col = len(f), uvs[at:at + len(f)], colours[at:at + len(f)]
            at += n
            p = [tuple(float(v) for v in verts[i]) for i in f]
            parts = [p]
            for ring, b in zip(rings, boxes):
                if max(q[0] for q in p) > b[0] and min(q[0] for q in p) < b[2] and max(q[2] for q in p) > b[1] and min(q[2] for q in p) < b[3]:
                    parts = [q for poly in parts for q in _outside(poly, ring)]
            if len(parts) == 1 and parts[0] is p:
                F.append(f)
                UV += list(uv)
                C += list(col)
                continue
            (ax, _, az), (bx, _, bz), (cx, _, cz) = p[:3]
            den = (bx - ax) * (cz - az) - (bz - az) * (cx - ax)
            for poly in parts:
                for k in range(1, len(poly) - 1):
                    t = [poly[0], poly[k], poly[k + 1]]
                    if _area(t, (0, 1, 2)) < 1e-5:
                        continue
                    m = len(verts)
                    F.append((m, m + 1, m + 2))
                    for q in t:
                        v, w = ((q[0] - ax) * (cz - az) - (q[2] - az) * (cx - ax)) / den, ((bx - ax) * (q[2] - az) - (bz - az) * (q[0] - ax)) / den
                        mix = lambda rows: tuple(x * (1 - v - w) + y * v + z * w for x, y, z in zip(*rows[:3]))
                        verts.append(q)
                        UV.append(mix(uv))
                        C.append(mix(col))
                        if normals is not None:
                            normals.append(mix([normals[i] for i in f]))
        add(name, material, verts, F, UV, C, keep, normals)
    return put


def _area2(q):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, q[1:] + q[:1]))) / 2


def _area(V, f):
    a, b, c = (V[i] for i in f)
    return abs((b[0] - a[0]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[0] - a[0])) / 2


def _outside(poly, ring):
    """The parts of the polygon (x, y, z) outside of the convex ring; the polygon itself when it does not meet it."""
    if len(poly) < 3:
        return []
    a, b, c = poly[0], poly[1], poly[2]
    den = (b[0] - a[0]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[0] - a[0])
    if abs(den) < 1e-9:
        return [poly]
    gx = ((b[1] - a[1]) * (c[2] - a[2]) - (c[1] - a[1]) * (b[2] - a[2])) / den
    gz = ((c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])) / den
    y = lambda q: a[1] + gx * (q[0] - a[0]) + gz * (q[1] - a[2])
    area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(ring, ring[1:] + ring[:1]))
    rest, out = [(q[0], q[2]) for q in poly], []
    for p, q in zip(ring, ring[1:] + ring[:1]):
        s = 1 if area > 0 else -1               # inside: cross(q - p, x - p) * s >= 0
        gx_, gz_ = -(q[1] - p[1]) * s, (q[0] - p[0]) * s
        k = -(gx_ * p[0] + gz_ * p[1])
        o = clip_half(rest, -k, -gx_, -gz_)
        if len(o) > 2:
            out.append(o)
        rest = clip_half(rest, k, gx_, gz_)
        if len(rest) < 3:
            return [poly]
    return [[(r[0], y(r), r[1]) for r in o] for o in out]
