"""Floor plans of the enterable houses of the detail layer (AGENTS.md 2p). Pure Python, no bpy.

make_plan(HouseIn) -> Plan, validate(plan, house) -> [error]. All u, v are in the frame of the house (0..L along the
street facade, 0..W across, the outer walls included), heights are above the floor of storey 0, floor k is at
k * storey_h. The same bid gives the same plan.

How a plan is made. A `Region` (a private house, or one flat of a storey) is solved in its own frame: s along the wall
of the entrance, d away from it. One family of guillotine cuts covers the templates:

    d = D  +--------+-----------+-------+
           | back band, cut along s     |
           +--------+-----------+-------+     P1  hall + kitchen | room
           | cross corridor (optional)  |     P2  kitchen, hall, bath in front, living and bed behind
           +--------+-----------+-------+     P3  the same with the corridor
           | left   | tail      | right |
           | stack  +-----------+ stack |
           |        | HALL      |       |
    d = 0  +--------+--(door)---+-------+

Layouts are drawn at random (seeded by the house), scored, and the best are refined: each cut moves by steps of 5 % up
to 15 %, and to the edges of the windows. A house with several storeys first gets a stair zone that is the same on all
storeys: the hall is that zone. The section of an apartment house is the same picture with flats for rooms.
"""
import math
import random
from collections import Counter
from dataclasses import dataclass, field
from heapq import heappop, heappush
from zlib import crc32

T_IN = 0.12         # a partition
T_FLAT = 0.20       # between a flat and the stair or another flat
T_SEC = 0.24        # between two sections
SLAB = 0.22         # the slab between two storeys
FLIGHT_T = 0.25     # what a flight may take under its treads
HEAD = 2.0          # the least headroom over a tread
RISER = 0.19
WIN_GAP = 0.15      # from a partition to the opening of a window
JAMB = 0.05         # from a corner of a room to the opening of a door
PASS = 0.5          # the clear depth in front of a door
LEAN = 0.07         # from the hinge jamb of a door to a stair beside its open leaf
R_BODY = 0.3
DOOR = {'inner': (0.86, 2.05), 'bath': (0.80, 2.05), 'flat': (0.90, 2.05), 'outer': (0.96, 2.10)}
NEED = DOOR['inner'][0] + 2 * JAMB          # the shared wall that a door needs
MINIMA = {'living': (7.0, 2.2), 'bed': (7.0, 2.2), 'kitchen': (5.0, 1.8), 'office': (5.0, 1.8), 'shop': (7.0, 2.2),
          'workshop': (7.0, 2.2), 'bath': (2.4, 1.5), 'hall': (1.4, 1.2), 'corridor': (1.4, 1.2), 'stair': (1.4, 1.2),
          'store': (1.4, 1.0)}
DAYLIGHT = ('living', 'bed', 'kitchen', 'office', 'shop', 'workshop')
E = 1e-6
SIDES = ('street', 'back', 'left', 'right')


@dataclass
class Win:
    side: str
    floor: int
    a0: float
    a1: float
    sill: float
    h: float


@dataclass
class HouseIn:
    bid: int
    L: float
    W: float
    t_out: float
    kind: str               # house | flats | public | industrial
    storeys: int
    storey_h: float
    windows: list
    doors: list = field(default_factory=list)       # [(side, a_centre)], the first is the main one
    # hero: {'floors': [{'level', 'rooms': [{'name', 'kind', 'u0', 'v0', 'u1', 'v1', 'flat'}], 'doors': [[a, b], ...]}]},
    # b = -1 the street door; no 'doors' = the doors are found by rule. See `_hero`.
    layout: dict = None


@dataclass
class PWin(Win):
    """A window to build. `src`: its number in HouseIn.windows, -1 = added for daylight."""
    room: int = -1
    src: int = -1


@dataclass
class Room:
    name: str
    kind: str
    u0: float
    v0: float
    u1: float
    v1: float
    flat: int = 0           # -1: the common parts of an apartment house
    chunk: int = 0

    @property
    def rect(self):
        return self.u0, self.v0, self.u1, self.v1

    @property
    def area(self):
        return (self.u1 - self.u0) * (self.v1 - self.v0)


@dataclass
class Wall:
    u0: float
    v0: float
    u1: float
    v1: float
    holes: list = field(default_factory=list)       # [(a0, a1, height)] along `axis`
    axis: str = 'u'
    chunk: int = 0


@dataclass
class Door:
    """(u, v): the hinge jamb on the middle of the wall. The hole runs from it by `hinge` * w along `axis`; the leaf
    opens by 90 degrees to the `swing` side of the other axis."""
    level: int
    u: float
    v: float
    axis: str
    w: float
    h: float
    room_a: int
    room_b: int             # -1: outside
    swing: int
    hinge: int
    kind: str               # inner | flat | outer
    chunk: int = 0
    side: str = None
    src: int = -1           # outer: its number in HouseIn.doors, -1 = added

    @property
    def span(self):
        a = self.u if self.axis == 'u' else self.v
        b = a + self.hinge * self.w
        return (a, b) if a < b else (b, a)


@dataclass
class Stair:
    level: int              # goes to level + 1
    u0: float
    v0: float
    u1: float
    v1: float
    axis: str               # the first flight goes along it ...
    dir: int                # ... in this direction
    steps: list             # [(u0, v0, u1, v1, y of the tread above floor 0)], a half landing is one step
    opening: tuple          # the hole in the slab of level + 1
    rails: list             # segments (u0, v0, u1, v1) on level + 1
    kind: str = 'straight'  # straight | dogleg
    chunk: int = 0


@dataclass
class Floor:
    level: int
    rooms: list
    walls: list
    doors: list
    stairs: list
    windows: list


@dataclass
class Plan:
    floors: list
    errors: list
    template: str
    windows: list = field(default_factory=list)
    closed_doors: list = field(default_factory=list)    # numbers in HouseIn.doors that stay shut (no hole)
    sealed: list = field(default_factory=list)          # storeys with no interior: no stair fits the house
    chunks: list = field(default_factory=list)          # [(chunk, level or -1, [(level, room)])]


# ---- rectangles

def overlap(a, b, eps=E):
    return min(a[2], b[2]) - max(a[0], b[0]) > eps and min(a[3], b[3]) - max(a[1], b[1]) > eps


def cut_out(iv, holes):
    """The intervals `iv` without `holes`."""
    for h0, h1 in holes:
        nxt = []
        for a, b in iv:
            if h1 <= a or h0 >= b:
                nxt.append((a, b))
                continue
            if h0 > a:
                nxt.append((a, h0))
            if h1 < b:
                nxt.append((h1, b))
        iv = nxt
    return iv


def shared_wall(a, b):
    """(axis 0 = the wall runs along x | 1 = along y, line lo, line hi, sign from a to b, lo, hi) of the wall between
    the clear rectangles a and b, or None."""
    x0, x1 = max(a[0], b[0]), min(a[2], b[2])
    y0, y1 = max(a[1], b[1]), min(a[3], b[3])
    if x1 - x0 > 0.5:
        if 0.05 < b[1] - a[3] < 0.3:
            return 0, a[3], b[1], 1, x0, x1
        if 0.05 < a[1] - b[3] < 0.3:
            return 0, b[3], a[1], -1, x0, x1
    elif y1 - y0 > 0.5:
        if 0.05 < b[0] - a[2] < 0.3:
            return 1, a[2], b[0], 1, y0, y1
        if 0.05 < a[0] - b[2] < 0.3:
            return 1, b[2], a[0], -1, y0, y1
    return None


def door_room(a, b, blocked):
    """(shared wall, the free intervals for a door in it): a stair next to the wall takes its part away."""
    w = shared_wall(a, b)
    if not w:
        return None
    axis, l0, l1, _, lo, hi = w
    iv = [(lo, hi)]
    for q in blocked:
        if axis == 0:
            if q[1] < l1 + PASS - E and q[3] > l0 - PASS + E:
                iv = cut_out(iv, [(q[0], q[2])])
        elif q[0] < l1 + PASS - E and q[2] > l0 - PASS + E:
            iv = cut_out(iv, [(q[1], q[3])])
    iv = [q for q in iv if q[1] - q[0] >= NEED - E]
    return (w, iv) if iv else None


class Frame:
    """The frame (s, d) of a rectangle of the house, seen from its side `front`: s along that side, d away from it."""

    def __init__(self, rect, front):
        self.rect, self.front = rect, front
        u0, v0, u1, v1 = rect
        self.swap = front in ('left', 'right')
        self.S, self.D = (v1 - v0, u1 - u0) if self.swap else (u1 - u0, v1 - v0)
        self.sign = 1 if front in ('street', 'left') else -1
        self.back = {'street': 'back', 'back': 'street', 'left': 'right', 'right': 'left'}[front]
        self.lo, self.hi = ('street', 'back') if self.swap else ('left', 'right')

    def out(self, q):
        s0, d0, s1, d1 = q
        u0, v0, u1, v1 = self.rect
        if self.swap:
            return (u0 + d0, v0 + s0, u0 + d1, v0 + s1) if self.sign > 0 else (u1 - d1, v0 + s0, u1 - d0, v0 + s1)
        return (u0 + s0, v0 + d0, u0 + s1, v0 + d1) if self.sign > 0 else (u0 + s0, v1 - d1, u0 + s1, v1 - d0)

    def into(self, q):
        a0, b0, a1, b1 = q
        u0, v0, u1, v1 = self.rect
        if self.swap:
            return (b0 - v0, a0 - u0, b1 - v0, a1 - u0) if self.sign > 0 else (b0 - v0, u1 - a1, b1 - v0, u1 - a0)
        return (a0 - u0, b0 - v0, a1 - u0, b1 - v0) if self.sign > 0 else (a0 - u0, v1 - b1, a1 - u0, v1 - b0)

    def axis(self, along_s, sign):
        """(axis, direction) in the house of a direction of the frame."""
        if along_s:
            return ('v' if self.swap else 'u'), sign
        return ('u' if self.swap else 'v'), sign * self.sign


def touched(rect, inner):
    """The sides of the clear interior `inner` that `rect` lies on."""
    out = []
    if abs(rect[1] - inner[1]) < E:
        out.append('street')
    if abs(rect[3] - inner[3]) < E:
        out.append('back')
    if abs(rect[0] - inner[0]) < E:
        out.append('left')
    if abs(rect[2] - inner[2]) < E:
        out.append('right')
    return out


# ---- the solver of one region

class Region:
    """One house storey or one flat. `entry`: intervals of s for the door; `c`: the wished centres of it; `hall`: the
    fixed hall (s0, d0 = 0, s1, d1) of a house with a stair; `blocked`: the stair in it; `extra`: a room of the flat
    behind the wall of the entrance (beside the stair of the section)."""

    def __init__(self, rect, front, inner, wins, entry, c, prog, seed, hall=None, blocked=(), extra=None, deeper=True):
        self.f = Frame(rect, front)
        self.S, self.D = self.f.S, self.f.D
        self.prog, self.entry, self.c, self.hall, self.blocked = prog, entry, c, hall, list(blocked)
        self.extra, self.deeper = extra, deeper
        ext = touched(rect, inner)
        # canonical exterior sides: 0 front, 1 back, 2 lo, 3 hi
        names = (front, self.f.back, self.f.lo, self.f.hi)
        self.ext = [n in ext for n in names]
        self.wins = [[], [], [], []]
        for w in wins:
            for k, n in enumerate(names):
                if n != w.side or not self.ext[k]:
                    continue
                q = self.f.into((w.a0, 0, w.a1, 0) if n in ('street', 'back') else (0, w.a0, 0, w.a1))
                a, b = (q[0], q[2]) if k < 2 else (q[1], q[3])
                a, b = min(a, b), max(a, b)
                if b > 0 and a < (self.S if k < 2 else self.D):
                    self.wins[k].append((a, b, 12.0 if n == 'street' else 4.0))
        self.xlit = bool(extra and touched(self.f.out(extra), inner))
        self.rng = random.Random(seed)

    # -- drawing a layout. A layout: (st, p): st = (cw, tail, nL, nR, nB, row), p = [ha, hb, F, hd, L cuts, R cuts, B cuts];
    # row: the rooms at the sides of the hall stand along s (at a corridor, or one behind the other in a thin house)
    def split(self, X, scale):
        rng = self.rng
        n = max(1, int(round(X / (rng.choice((2.6, 3.4, 4.2, 5.2, 7.0)) * scale))))
        while n > 1 and (X - (n - 1) * T_IN) / n < 1.55:
            n -= 1
        small = rng.randrange(n) if n > 1 and rng.random() < 0.6 else -1
        free = X - (n - 1) * T_IN
        sm = rng.choice((1.6, 1.8, 2.0, 2.4))
        cuts, x = [], 0.0
        if small >= 0 and (free - sm) / (n - 1) >= 1.6:
            for i in range(n - 1):
                x += sm if i == small else (free - sm) / (n - 1)
                cuts.append(x)
                x += T_IN
        else:
            for i in range(n - 1):
                x += free / n
                cuts.append(x)
                x += T_IN
        return cuts

    def draw(self):
        rng, S, D = self.rng, self.S, self.D
        scale = self.prog['scale']
        if self.hall:
            ha, _, hb, hd0 = self.hall
        else:
            c = rng.choice(self.c)
            w = min(S, rng.choice((1.3, 1.5, 1.8, 2.2)))
            half = DOOR['outer'][0] / 2 + JAMB + 0.01
            lo, hi = max(0.0, c + half - w), min(S - w, c - half)
            if hi < lo:
                lo = hi = min(max(0.0, c - w / 2), S - w)
            ha = rng.choice((lo, hi, (lo + hi) / 2))
            hb = ha + w
            if ha < 1.5 + T_IN:
                ha = 0.0
            if S - hb < 1.5 + T_IN:
                hb = S
            if S < 4.6 and rng.random() < 0.4:
                ha, hb = 0.0, S
            hd0 = 1.25
        big = self.prog['R'] >= 5
        F, back, cw = D, False, 0.0
        if rng.random() < 0.7:
            cw = rng.choice((1.25, 1.4)) if rng.random() < (0.7 if big else 0.25) else 0.0
            F = hd0 if self.hall and rng.random() < 0.6 else max(hd0, D * rng.choice((0.18, 0.25, 0.33, 0.4, 0.45, 0.5, 0.55, 0.65)))
            if self.hall and not self.deeper and F - hd0 < 1.5 + T_IN:
                F = hd0
            rest = D - F - T_IN - (cw + T_IN if cw else 0)
            if rest >= 1.55:
                back = True
            else:
                F, cw = D, 0.0
        hd, tail = F, 0
        if self.hall:
            if F - hd0 >= 1.5 + T_IN:
                hd, tail = hd0, 1
            elif F > hd0 and not self.deeper:
                return None
        elif rng.random() < 0.6:
            q = rng.choice((1.3, 1.5, 1.9, 2.4))
            if F - q >= 1.5 + T_IN:
                hd, tail = q, 1
        row = cw > 0 or (D < 4.4 and rng.random() < 0.7)
        L = R = B = None
        if ha > 0:
            L = self.split(ha - T_IN if row else F, scale)
        if hb < S:
            R = self.split(S - hb - T_IN if row else F, scale)
        if back:
            B = self.split(S, scale)
        n = tail + sum(len(q) + 1 for q in (L, R, B) if q is not None) + (1 if self.extra else 0)
        if abs(n - self.prog['R']) > max(1, self.prog['R'] // 4):
            return None
        st = (cw, tail, -1 if L is None else len(L), -1 if R is None else len(R), -1 if B is None else len(B), row)
        return st, [ha, hb, F, hd] + (L or []) + (R or []) + (B or [])

    def rects(self, st, p):
        """(rooms: hall first, then the corridor; walls) in the frame, or None when a cut is out of its place."""
        cw, tail, nL, nR, nB, row = st
        S, D = self.S, self.D
        ha, hb, F, hd = p[:4]
        k = 4
        rooms = [(ha, 0.0, hb, hd)]
        walls = []
        if cw:
            rooms.append((0.0, F + T_IN, S, F + T_IN + cw))
        if tail:
            rooms.append((ha, hd + T_IN, hb, F))
            walls.append((ha, hd, hb, hd + T_IN))
        for n, a, b, w in ((nL, 0.0, ha - T_IN, ha - T_IN), (nR, hb + T_IN, S, hb)):
            if n < 0:
                continue
            walls.append((w, 0.0, w + T_IN, F))
            x = a if row else 0.0
            for c in p[k:k + n]:
                if row:
                    c += a
                    rooms.append((x, 0.0, c, F))
                    walls.append((c, 0.0, c + T_IN, F))
                else:
                    rooms.append((a, x, b, c))
                    walls.append((a, c, b, c + T_IN))
                x = c + T_IN
            rooms.append((x, 0.0, b, F) if row else (a, x, b, F))
            k += n
        if nB >= 0:
            walls.append((0.0, F, S, F + T_IN))
            b0 = F + T_IN
            if cw:
                b0 += cw + T_IN
                walls.append((0.0, b0 - T_IN, S, b0))
            x = 0.0
            for c in p[k:k + nB]:
                rooms.append((x, b0, c, D))
                walls.append((c, b0, c + T_IN, D))
                x = c + T_IN
            rooms.append((x, b0, S, D))
        for q in rooms:
            if q[2] - q[0] < 1.0 or q[3] - q[1] < 1.0:
                return None
        return rooms, walls

    # -- scoring
    def score(self, st, p, windows=False, full=False):
        """The cost of a layout, None = impossible; `full` gives (cost, rooms, codes, links, walls)."""
        got = self.rects(st, p)
        if not got:
            return None
        rooms, walls = got
        S, D, prog = self.S, self.D, self.prog
        nh = 2 if st[0] else 1
        if self.extra:
            rooms.append(self.extra)
        n = len(rooms)
        cost = 1.5 * abs(n - nh - prog['R'])
        h = rooms[0]
        if min(h[2] - h[0], h[3] - h[1]) < 1.2 - E:
            return None
        if not self.hall:
            c = h[0] + JAMB, h[2] - JAMB
            if not any(min(c[1], e[1]) - max(c[0], e[0]) >= DOOR['outer'][0] - E for e in self.entry):
                return None
            cost += 1.2 * max(0.0, (h[2] - h[0]) * (h[3] - h[1]) - 6.0)
        else:           # a hall deeper than its stair leaves the flight in the middle of the room
            cost += 1.5 * (h[2] - h[0]) * (h[3] - self.hall[3])
        # daylight
        lit, seen = [], []
        for i, q in enumerate(rooms):
            if self.extra and i == n - 1:
                lit.append(2.0 if self.xlit else 0.0)
                seen.append(1)
                continue
            best, cnt = 0.0, 0
            for k, on in enumerate(self.ext):
                if not on:
                    continue
                if (k == 0 and q[1] > E) or (k == 1 and q[3] < D - E) or (k == 2 and q[0] > E) or (k == 3 and q[2] < S - E):
                    continue
                a, b = (q[0], q[2]) if k < 2 else (q[1], q[3])
                best = max(best, b - a)
                if windows:
                    a, b = a + WIN_GAP - E, b - WIN_GAP + E
                    for w0, w1, wt in self.wins[k]:
                        if w0 >= a and w1 <= b:
                            cnt += 1
                        elif w1 > a and w0 < b:
                            cost += wt / 2
            lit.append(best)
            seen.append(cnt)
        # the shared walls
        near = [[] for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                if door_room(rooms[i], rooms[j], self.blocked if i == 0 else ()):
                    near[i].append(j)
                    near[j].append(i)
        if nh == 2 and 1 not in near[0]:
            return None
        hall = set(near[0]) | (set(near[1]) if nh == 2 else set())
        area = [(q[2] - q[0]) * (q[3] - q[1]) for q in rooms]
        side = [min(q[2] - q[0], q[3] - q[1]) for q in rooms]
        left = list(range(nh, n))
        fit = lambda i, k: area[i] >= MINIMA[k][0] and side[i] >= MINIMA[k][1] - E
        habit = [i for i in left if lit[i] >= 0.9 and fit(i, 'living')]
        if not habit:
            return None
        main = max(habit, key=lambda i: (area[i] - (0 if i in hall else 6)))
        left.remove(main)
        kitchen = -1
        if prog['kitchen']:
            ks = [i for i in left if lit[i] >= 0.9 and fit(i, 'kitchen')]
            if ks:
                i = min(ks, key=lambda i: abs(area[i] - 9) + (0 if i in hall else 5))
                kitchen = i
                left.remove(i)
                cost += min(12.0, 0.6 * abs(area[i] - 9 * prog['scale'])) + (0 if i in hall else 3)
            else:
                cost += 25
        # the best bath that does not cut the way to the other rooms
        baths = [(14.0, -1)]
        if prog['bath']:
            for i in left:
                if side[i] >= 1.5 - E and max(rooms[i][2] - rooms[i][0], rooms[i][3] - rooms[i][1]) >= 1.6 - E:
                    c = 2.0 * max(0.0, abs(area[i] - 4.5) - 1.5) + (1.5 if lit[i] >= 0.9 else 0) + (0 if i in hall else 6)
                    if c < 30:
                        baths.append((c, i))
            baths.sort()
        else:
            baths = [(0.0, -1)]
        for bath_cost, bath in baths:
            code = ['H', 'C'][:nh] + [None] * (n - nh)
            code[main] = 'M'
            if kitchen >= 0:
                code[kitchen] = 'K'
            if bath >= 0:
                code[bath] = 'B'
            for i in left:
                if i != bath:
                    code[i] = 'R' if lit[i] >= 0.9 and fit(i, 'bed') else 'S'
            tree = self.links(near, code)
            if tree:
                break
        else:
            return None
        cost += bath_cost + tree[0]
        links = tree[1]
        for i in left:
            if code[i] == 'R':
                cost += min(10.0, 0.25 * abs(area[i] - 13 * prog['scale']))
            elif code[i] == 'S':
                cost += 5 + 0.7 * max(0.0, area[i] - 3)
        cost += min(10.0, 0.25 * abs(area[main] - 19 * prog['scale']))
        for i in range(nh, n):
            long = max(rooms[i][2] - rooms[i][0], rooms[i][3] - rooms[i][1])
            cost += 4 * max(0.0, long / side[i] - 1.8)
            if windows and code[i] in 'MKR' and not seen[i]:
                cost += 6 if lit[i] >= 1.3 else 25
        if nh == 2:
            cost += 0.25 * area[1]
        return (cost, rooms, code, links, walls) if full else cost

    @staticmethod
    def links(near, code):
        """(cost, [(from, to)]): the doors, a tree from the hall; None when a room stays without one."""
        links, done, heap, cost = [], {0}, [], 0
        for j in near[0]:
            heappush(heap, (0, 0, j))
        while heap:
            c, i, j = heappop(heap)
            if j in done:
                continue
            done.add(j)
            cost += c
            links.append((i, j))
            for m in near[j]:
                if m not in done and code[m] in WAY[code[j]]:
                    heappush(heap, (WAY[code[j]][code[m]], j, m))
        return (cost, links) if len(done) == len(code) else None

    # -- the cuts of the best layouts move by 5 % steps and to the edges of the windows
    def refine(self, st, p):
        best = self.score(st, p, True)
        if best is None:
            return None
        cw, tail, nL, nR, nB, row = st
        p = list(p)
        movable = []
        if not self.hall:
            movable += [(0, True, 2.0)] if p[0] > 0 else []
            movable += [(1, True, 2.0)] if p[1] < self.S else []
        if nB >= 0 and (tail or self.deeper or not self.hall):
            movable.append((2, False, self.D))
        if tail and not self.hall:
            movable.append((3, False, p[2]))
        k = 4
        for n, side in ((nL, 0), (nR, 1), (nB, 2)):
            for i in range(max(0, n)):
                along_s = side == 2 or row
                span = {0: (p[0] if row else p[2]), 1: (self.S - p[1] if row else p[2]), 2: self.S}[side]
                movable.append((k, along_s, min(span, 14.0)))
                k += 1
        for _ in range(2):
            moved = False
            for i, along_s, span in movable:
                base = p[i]
                off = 0.0
                if row and 4 + max(0, nL) <= i < 4 + max(0, nL) + max(0, nR):
                    off = p[1] + T_IN
                tries = [base + s * 0.05 * span for s in (-3, -2, -1, 1, 2, 3)]
                for ws in (self.wins[:2] if along_s else self.wins[2:]):
                    for w0, w1, _ in ws:
                        w0, w1 = w0 - off, w1 - off
                        if w0 - 0.5 < base < w1 + 0.4:
                            tries += [w0 - WIN_GAP - T_IN - 0.001, w1 + WIN_GAP + 0.001]
                            if i == 0:
                                tries += [w0 - WIN_GAP - 0.001, w1 + WIN_GAP + T_IN + 0.001]
                keep = p[i], p[3]
                for x in tries:
                    p[i] = x
                    if i == 2 and not tail:         # the hall ends with the front part
                        if self.hall and x < self.hall[3]:
                            continue
                        p[3] = x
                    elif i == 2 and x < p[3] + 1.0:
                        continue
                    c = self.score(st, p, True)
                    if c is not None and c < best - 1e-9:
                        best, keep, moved = c, (p[i], p[3]), True
                p[i] = keep[0]
                if i == 2 or i == 3:
                    p[3] = keep[1] if i == 2 else keep[0]
            if not moved:
                break
        return best, st, p

    def solve(self, draws=700, top=6, hints=None):
        """Solutions [(cost, st, p)], the best first. `hints`: the layouts of another storey, only refined."""
        out = []
        if hints:
            for _, st, p in hints[:3]:
                got = self.refine(st, p)
                if got:
                    out.append(got)
            if out and min(o[0] for o in out) < hints[0][0] + 15:
                return sorted(out, key=lambda o: o[0])
        pool, seen = [], set()
        for i in range(draws * 8):
            if i >= draws and pool:
                break
            q = self.draw()
            if not q:
                continue
            key = (q[0], tuple(round(x, 2) for x in q[1]))
            if key in seen:
                continue
            seen.add(key)
            c = self.score(*q)
            if c is not None:
                pool.append((c + self.rng.random() * 2, len(pool), q))
        pool.sort()
        for _, _, (st, p) in pool[:top]:
            got = self.refine(st, p)
            if got:
                out.append(got)
        return sorted(out, key=lambda o: o[0])

    def best_raw(self, draws=150):
        """A quick estimate: the best cost of some layouts without their windows."""
        best = None
        for _ in range(draws):
            q = self.draw()
            c = self.score(*q) if q else None
            if c is not None and (best is None or c < best):
                best = c
        return best


# the cost of a door from the room on the left into the room on the right; no entry = never
WAY = {
    'C': {'M': 0, 'K': 0, 'R': 0, 'B': 0, 'S': 0},
    'M': {'R': 3, 'K': 3, 'S': 3, 'B': 14, 'C': 2},
    'K': {'M': 4, 'R': 9, 'S': 1, 'B': 6},
    'R': {'R': 12, 'S': 5, 'M': 12, 'K': 20},
    'S': {'S': 6, 'R': 16, 'M': 16, 'K': 16},
    'B': {},
}


# ---- stairs

def stair_zones(S, D, c, H, fw, pw, land, wmin, dmin):
    """The places of the stair hall at the front wall of S x D with the street door near c. Each is
    dict(hall=(ha, 0, hb, hd), fp: the footprint of the flights = the hole of the next slab, steps [(rect, y)], along_s,
    dir, kind, rails, pref). `wmin`, `dmin`: the least space worth a room at the sides and behind; less joins the hall."""
    out = []
    n = math.ceil(H / RISER - 1e-9)
    n2 = n + n % 2
    r, r2 = H / n, H / n2

    def side(a, w):
        a = min(max(0.0, a), S - w)
        b = a + w
        return (0.0 if a < wmin + T_FLAT else a), (S if S - b < wmin + T_FLAT else b)

    def deep(d):
        return D if D - d < dmin + T_FLAT else d

    def straight(x0, go, y0, y1, sign):
        run = (n - 1) * go
        steps = []
        for i in range(n - 1):
            a, b = (x0 + i * go, x0 + (i + 1) * go) if sign > 0 else (x0 + run - (i + 1) * go, x0 + run - i * go)
            steps.append((a, y0, b, y1, (i + 1) * r))
        return (x0, y0, x0 + run, y1), steps

    def dogleg(x0, go, hl, y0, w, sign):
        """The landing is before x0 (sign > 0) or after it."""
        m = n2 // 2
        X = lambda a, b: (x0 + a, x0 + b) if sign > 0 else (x0 - b, x0 - a)
        run = (m - 1) * go
        steps = []
        for i in range(m - 1):
            a, b = X(i * go, (i + 1) * go)
            steps.append((a, y0, b, y0 + w, (i + 1) * r2))
        a, b = X(run, run + hl)
        ye = y0 + 2 * w + 0.1
        steps.append((a, y0, b, ye, m * r2))
        for i in range(m - 1):
            a, b = X(run - (i + 1) * go, run - i * go)
            steps.append((a, ye - w, b, ye, (m + 1 + i) * r2))
        a, b = X(0, run + hl)
        return (a, y0, b, ye), steps

    def add(hall, fp, steps, along_s, sign, kind, pref):
        if along_s:
            rect = lambda q: (q[0], q[1], q[2], q[3])
        else:
            rect = lambda q: (q[1], q[0], q[3], q[2])
        x0, y0, x1, y1 = fp
        # rails: the sides of the hole that lie free in the hall, and its open end over the first treads
        across = (hall[0], hall[2]) if not along_s else (hall[1], hall[3])
        along = (hall[1], hall[3]) if not along_s else (hall[0], hall[2])
        rails = []
        for y, edge in ((y0, across[0]), (y1, across[1])):
            if abs(y - edge) > 0.02:
                rails.append((x0, y, x1, y))
        start, end = (x0, x1) if sign > 0 else (x1, x0)
        if kind == 'straight':
            rails.append((start, y0, start, y1))
        else:
            rails.append((start, y0, start, y0 + (y1 - y0 - 0.1) / 2))
            if min(abs(end - along[0]), abs(end - along[1])) > 0.02:
                rails.append((end, y0, end, y1))
        out.append(dict(hall=hall, fp=rect(fp), steps=[(rect(q[:4]), q[4]) for q in steps], along_s=along_s, dir=sign, kind=kind,
                        rails=[rect(q) for q in rails], pref=pref))

    # straight flights with a passage beside them
    for go in (0.26, 0.23):
        run = (n - 1) * go
        Ls = run + 2 * land
        got = len(out)
        if S >= fw + pw and D >= Ls:
            w = fw + pw
            for f in (0, 1):
                ha, hb = side(c - fw - pw / 2 if f == 0 else c - pw / 2, w)
                hd = deep(Ls)
                y0 = ha if f == 0 else hb - fw
                fp, steps = straight(land, go, y0, y0 + fw, 1)
                add((ha, 0.0, hb, hd), fp, steps, False, 1, 'straight', 0)
        if S >= Ls and D >= fw + pw:
            hd = deep(fw + pw)
            for a in (c - Ls / 2, c - land / 2, c - Ls + land / 2):
                ha, hb = side(a, Ls)
                for sg in (1, -1):
                    # flush with the far end: the free length is at the street door
                    x0 = hb - land - run if c < (ha + hb) / 2 else ha + land
                    fp, steps = straight(x0, go, hd - fw, hd, sg)
                    add((ha, 0.0, hb, hd), fp, steps, True, sg, 'straight', 1)
        if len(out) > got:
            break
    # flights with a half landing
    m = n2 // 2
    for go in (0.26, 0.22):
        run = (m - 1) * go
        got = len(out)
        for hl, ll in ((max(0.9, fw), max(land, 1.1)), (0.85, 1.0)):
            w = 2 * fw + 0.1
            Ld = ll + run + hl
            if S >= w and D >= Ld:
                hd = deep(Ld)
                for a in (c - w / 2, c - w + 0.55, c - 0.55):
                    ha, hb = side(a, w)
                    y0 = ha if abs(c - hb) < abs(c - ha) else hb - w
                    fp, steps = dogleg(hd - run - hl, go, hl, y0, fw, 1)
                    add((ha, 0.0, hb, hd), fp, steps, False, 1, 'dogleg', 5)
            if S >= Ld and D >= w:
                hd = deep(w)
                for sg in (1, -1):
                    ha, hb = side(c - ll / 2 if sg > 0 else c - Ld + ll / 2, Ld)
                    x0 = hb - run - hl if sg > 0 else ha + run + hl
                    fp, steps = dogleg(x0, go, hl, hd - w, fw, sg)
                    add((ha, 0.0, hb, hd), fp, steps, True, sg, 'dogleg', 6)
            if len(out) > got:
                break
        if len(out) > got:
            break
    uniq, seen = [], set()
    for z in out:
        key = tuple(round(x, 2) for x in z['hall'] + z['fp']) + (z['dir'],)
        if key not in seen:
            seen.add(key)
            uniq.append(z)
    return uniq


def clear_zone(z, S, wins, t, wmin):
    """Moves the side walls of a stair hall outwards (up to 0.9 m) so that they miss the windows of the front."""
    ha, d0, hb, hd = z['hall']

    def free(x):
        return not any(b + WIN_GAP > x and a - WIN_GAP < x + t for a, b in wins)
    steps = [i * 0.05 for i in range(19)]
    na = next((ha - e for e in steps if ha - t - e >= wmin and free(ha - t - e)), ha) if ha > 0 else ha
    nb = next((hb + e for e in steps if S - hb - t - e >= wmin and free(hb + e)), hb) if hb < S else hb
    if (na, nb) == (ha, hb):
        return z
    z = dict(z, hall=(na, d0, nb, hd))
    if z['fp']:
        fp = z['fp']
        ds = na - ha if abs(fp[0] - ha) < E else nb - hb if abs(fp[2] - hb) < E else 0.0
        move = lambda q: (q[0] + ds, q[1], q[2] + ds, q[3])
        z.update(fp=move(fp), steps=[(move(q), y) for q, y in z['steps']], rails=[move(q) for q in z['rails']])
    return z


def zone_entry(z):
    """The intervals of the front wall where the street door of a stair hall can be."""
    ha, _, hb, _ = z['hall']
    iv = [(ha + JAMB, hb - JAMB)]
    fp = z['fp']
    if fp and fp[1] < PASS:
        iv = cut_out(iv, [(fp[0], fp[2])])
    return [q for q in iv if q[1] - q[0] >= DOOR['outer'][0] - E]


def place_stair(z, fr, level, H, chunk):
    axis, sign = fr.axis(z['along_s'], z['dir'])
    y = level * H
    fp = fr.out(z['fp'])
    rails = []
    for q in z['rails']:
        a = fr.out(q)
        rails.append((min(a[0], a[2]), min(a[1], a[3]), max(a[0], a[2]), max(a[1], a[3])))
    return Stair(level, *fp, axis, sign, [fr.out(q) + (y + dy,) for q, dy in z['steps']], fp, rails, z['kind'], chunk)


# ---- programmes

def program(kind, A, level, units=1):
    """What to ask for in a region of A m2; `units`: the regions of the house (at most 1023 rooms in all)."""
    if kind == 'flat':
        R = 2 if A < 24 else 3 if A < 40 else 4 if A < 58 else 5 if A < 78 else 6 + int((A - 78) / 24)
        kitchen, bath = A >= 24, True
    elif kind == 'house':
        kitchen, bath = level == 0, A >= 34
        R = 1 if A < 14 else 2 if A < 34 else 3 if A < 42 else 4 if A < 75 else 5 + int((A - 60) / 24)
        if level:
            R = max(1, R - 1)
    else:
        kitchen, bath = level == 0, A >= 30
        R = 2 if A < 30 else 3 if A < 60 else 4 + int((A - 40) / 40)
    lim = max(3, min(24, 950 // units - 3))
    scale = 1.0
    if R > lim:
        scale, R = math.sqrt(R / lim), lim
    return dict(R=R, kitchen=kitchen, bath=bath, scale=scale)


def name_rooms(kind, code, area, level):
    """[(name, kind)] for the codes of the solver."""
    out = []
    order = {i: n for n, i in enumerate(sorted((i for i, c in enumerate(code) if c == 'R'), key=lambda i: -area[i]))}
    for i, c in enumerate(code):
        if kind in ('house', 'flat'):
            bed = ('Спальня', 'Детская', 'Комната', 'Кабинет')[min(order.get(i, 0), 3)] if order.get(i, 0) < 4 else 'Комната'
            nk = {'H': ('Прихожая', 'hall') if level == 0 or kind == 'flat' else ('Холл', 'hall'), 'C': ('Коридор', 'corridor'),
                  'K': ('Кухня', 'kitchen'), 'B': ('Санузел', 'bath'), 'R': (bed, 'bed'), 'S': ('Кладовая', 'store'),
                  'M': ('Зал', 'living') if level == 0 or kind == 'flat' else ('Комната', 'living')}[c]
        elif kind == 'public':
            nk = {'H': ('Вестибюль', 'hall') if level == 0 else ('Холл', 'hall'), 'C': ('Коридор', 'corridor'),
                  'K': ('Кабинет', 'office'), 'B': ('Санузел', 'bath'), 'S': ('Склад', 'store'), 'R': ('Кабинет', 'office'),
                  'M': ('Торговый зал', 'shop') if level == 0 else ('Зал', 'shop')}[c]
        else:
            nk = {'H': ('Тамбур', 'hall') if level == 0 else ('Холл', 'hall'), 'C': ('Коридор', 'corridor'),
                  'K': ('Бытовка', 'office'), 'B': ('Санузел', 'bath'), 'S': ('Склад', 'store'), 'R': ('Мастерская', 'workshop'),
                  'M': ('Цех', 'workshop')}[c]
        out.append(nk)
    return out


ONE = {'house': ('Комната', 'living'), 'flat': ('Комната', 'living'), 'public': ('Торговый зал', 'shop'), 'industrial': ('Цех', 'workshop')}


# ---- a storey in the frame of the house: rooms, walls, links -> doors and windows

class Storey:
    def __init__(self, h, level):
        self.h, self.level = h, level
        self.rooms, self.walls, self.links, self.blocked = [], [], [], []

    def room(self, rect, nk, flat, chunk):
        self.rooms.append(Room(nk[0], nk[1], *rect, flat, chunk))
        return len(self.rooms) - 1

    def wall(self, rect, axis, chunk):
        self.walls.append(Wall(*rect, [], axis, chunk))

    def link(self, a, b, kind, **kw):
        self.links.append(dict(a=a, b=b, kind=kind, **kw))

    def region(self, reg, sol, kind, flat, chunk):
        """Adds a solved region; returns the number of its hall."""
        cost, rects, code, links, walls = reg.score(sol[1], sol[2], True, True)
        f = reg.f
        base = len(self.rooms)
        area = [(q[2] - q[0]) * (q[3] - q[1]) for q in rects]
        for q, nk in zip(rects, name_rooms(kind, code, area, self.level)):
            self.room(f.out(q), nk, flat, chunk)
        for q in walls:
            along_s = abs(q[3] - q[1] - T_IN) < E and not abs(q[2] - q[0] - T_IN) < E
            self.wall(f.out(q), f.axis(along_s, 1)[0], chunk)
        for i, j in links:
            self.link(base + i, base + j, 'bath' if code[j] == 'B' else 'inner')
        return base

    # -- doors
    def options(self, k):
        """The ways to place the door of link k: [(cost, Door, sweep or None, pass rect)]."""
        l = self.links[k]
        w, hh = DOOR[l['kind']]
        A = self.rooms[l['a']]
        out = []
        if l['b'] < 0:
            side, h = l['side'], self.h
            axis = 0 if side in ('street', 'back') else 1
            lo, hi = (A.u0, A.u1) if axis == 0 else (A.v0, A.v1)
            line = {'street': h.t_out / 2, 'back': h.W - h.t_out / 2, 'left': h.t_out / 2, 'right': h.L - h.t_out / 2}[side]
            face = {'street': A.v0, 'back': A.v1, 'left': A.u0, 'right': A.u1}[side]
            inward = 1 if side in ('street', 'left') else -1
            iv = [(lo, hi)]
            for q in self.blocked:
                near = (q[1] - face, face - q[3])[inward < 0] if axis == 0 else (q[0] - face, face - q[2])[inward < 0]
                if -0.1 < near < PASS:
                    iv = cut_out(iv, [(q[0], q[2]) if axis == 0 else (q[1], q[3])])
            for a, b in iv:
                a, b = a + JAMB, b - JAMB
                if b - a < w - E:
                    continue
                want = min(max(l['c'] - w / 2, a), b - w)
                for d in (0, 0.1, -0.1, 0.25, -0.25, 0.5, -0.5):
                    x = want + d
                    if x < a - E or x + w > b + E:
                        continue
                    q = (x, min(face, face + inward * PASS), x + w, max(face, face + inward * PASS))
                    q = q if axis == 0 else (q[1], q[0], q[3], q[2])
                    out.append((abs(x + w / 2 - l['c']), (x, 1, -inward, axis, line, w, hh), None, q, None))
            return out
        B = self.rooms[l['b']]
        got = door_room(A.rect, B.rect, self.blocked)
        if not got:
            return out
        (axis, l0, l1, sg, _, _), iv = got
        # rooms by the sign of the side of the wall
        for a, b in iv:
            a, b = a + JAMB, b - JAMB
            n = max(1, int((b - w - a) / 0.1 + E))
            xs = {round(a, 4), round(b - w, 4)} | {round(a + i * 0.1, 4) for i in range(min(n, 12))} | {round(b - w - i * 0.1, 4) for i in range(min(n, 12))}
            for x in sorted(xs):
                if x < a - 1e-4 or x + w > b + 1e-4:
                    continue
                corner = min(x - a, b - w - x)
                q = (x, l0 - 0.35, x + w, l1 + 0.35)
                for swing in (sg, -sg):         # into the room behind the door first
                    for hinge in (1, -1):
                        jamb = x if hinge > 0 else x + w
                        sweep = (x, l1, x + w, l1 + w) if swing > 0 else (x, l0 - w, x + w, l0)
                        far = (x - a) if hinge > 0 else (b - w - x)
                        c = 0.4 * corner + (0 if swing == sg else 1.5) + 0.2 * min(2.0, far)
                        s2, q2 = (sweep, q) if axis == 0 else ((sweep[1], sweep[0], sweep[3], sweep[2]), (q[1], q[0], q[3], q[2]))
                        R = B if swing == sg else A
                        if s2[0] < R.u0 - E or s2[1] < R.v0 - E or s2[2] > R.u1 + E or s2[3] > R.v1 + E:
                            continue
                        # the leaf opens to 92 degrees: with its thickness it leans past the jamb, and the rail stands 0.03 m out of the stair
                        lean = (x - LEAN, x + w) if hinge > 0 else (x, x + w + LEAN)
                        s3 = (lean[0], sweep[1], lean[1], sweep[3])
                        s3 = s3 if axis == 0 else (s3[1], s3[0], s3[3], s3[2])
                        if any(overlap(s3, z) for z in self.blocked):
                            continue
                        # a narrow room: nobody passes the end of the open leaf, `shut` = the part of the room behind it
                        n0, n1, m0, m1 = (R.v0, R.v1, R.u0, R.u1) if axis == 0 else (R.u0, R.u1, R.v0, R.v1)
                        shut = None
                        if n1 - n0 - w < 2 * R_BODY + 0.1:
                            shut = (m0, n0, jamb, n1) if hinge > 0 else (jamb, n0, m1, n1)
                            shut = shut if axis == 0 else (shut[1], shut[0], shut[3], shut[2])
                        out.append((c, (jamb, hinge, swing, axis, (l0 + l1) / 2, w, hh), s2, q2, shut))
        out.sort(key=lambda o: o[0])
        return out

    def place_doors(self):
        """Places all doors so that no leaf meets another one; None when it cannot be done."""
        opts = [self.options(k) for k in range(len(self.links))]
        if any(not o for o in opts):
            return None
        ends = [{l['a'], l['b']} - {-1} for l in self.links]
        near = [[j for j in range(len(ends)) if j != i and ends[i] & ends[j]] for i in range(len(ends))]
        budget, strict = [3000], [True]

        def clash(o, p):
            """The leaves, the free places in front of the doors: a leaf meets none of them, and shuts none of them off (`strict`)."""
            return (o[2] and (overlap(o[2], p[3]) or p[2] and overlap(o[2], p[2])) or p[2] and overlap(p[2], o[3])
                    or (o[2] is None or p[2] is None) and overlap(o[3], p[3])
                    or strict[0] and (o[4] and overlap(o[4], p[3], 0.1) or p[4] and overlap(p[4], o[3], 0.1)))

        def go(opts, chosen):
            """The door with the fewest places left goes first; its choice strikes the places of its neighbours."""
            if len(chosen) == len(opts):
                return chosen
            k = min((k for k in range(len(opts)) if k not in chosen), key=lambda k: len(opts[k]))
            for o in opts[k]:
                budget[0] -= 1
                if budget[0] < 0:
                    return None
                nxt = list(opts)
                for j in near[k]:
                    if j not in chosen:
                        nxt[j] = [p for p in opts[j] if not clash(o, p)]
                        if not nxt[j]:
                            break
                else:
                    got = go(nxt, {**chosen, k: o})
                    if got:
                        return got
            return None

        used = go(opts, {})
        if used is None:            # no such places: an open leaf may shut a part of a narrow room
            strict[0], budget[0] = False, 3000
            used = go(opts, {})
        if used is None:
            return None
        doors = []
        for k, o in sorted(used.items()):
            l = self.links[k]
            jamb, hinge, swing, axis, line, w, hh = o[1]
            u, v = (jamb, line) if axis == 0 else (line, jamb)
            kind = 'inner' if l['kind'] == 'bath' else l['kind']
            d = Door(self.level, round(u, 4), round(v, 4), 'uv'[axis], w, hh, l['a'], l['b'], swing, hinge, kind,
                     self.rooms[l['b'] if l['b'] >= 0 else l['a']].chunk, l.get('side'), l.get('src', -1))
            doors.append(d)
            if l['b'] >= 0:
                a0, a1 = d.span
                for wl in self.walls:
                    p0, p1, q0, q1 = (wl.u0, wl.u1, wl.v0, wl.v1) if axis == 0 else (wl.v0, wl.v1, wl.u0, wl.u1)
                    if p0 - E <= a0 and a1 <= p1 + E and q0 - E <= line <= q1 + E:
                        wl.holes.append((a0, a1, hh))
                        wl.holes.sort()
                        break
                else:
                    return None
        return doors

    # -- windows
    def fit_windows(self, doors, inner):
        """The windows of the storey: each lies in one room, WIN_GAP from its corners. A window over a partition moves or
        gets narrower; a room with no window at all gets one."""
        h = self.h
        src = [(i, w) for i, w in enumerate(h.windows) if w.floor == self.level]
        used = {s: [] for s in SIDES}
        for d in doors:
            if d.kind == 'outer':
                a, b = d.span
                used[d.side].append((a - 0.12, b + 0.12))
        slots = {s: [] for s in SIDES}
        for i, r in enumerate(self.rooms):
            for s in touched(r.rect, inner):
                lo, hi = (r.u0, r.u1) if s in ('street', 'back') else (r.v0, r.v1)
                if hi - lo - 2 * WIN_GAP >= 0.5:
                    slots[s].append((lo + WIN_GAP, hi - WIN_GAP, i))
        out, wait = [], []
        count = Counter()

        def put(side, a0, a1, sill, hh, room, i):
            out.append(PWin(side, self.level, round(a0, 4), round(a1, 4), sill, hh, room, i))
            used[side].append((a0 - 0.2, a1 + 0.2))
            count[room] += 1

        for i, w in src:
            for lo, hi, r in slots[w.side]:
                if w.a0 >= lo - E and w.a1 <= hi + E and not any(w.a1 > a + E and w.a0 < b - E for a, b in used[w.side]):
                    put(w.side, w.a0, w.a1, w.sill, w.h, r, i)
                    break
            else:
                wait.append((i, w))
        for i, w in wait:
            best = None
            for lo, hi, r in slots[w.side]:
                needy = self.rooms[r].kind in DAYLIGHT and not count[r]
                for a, b in cut_out([(lo, hi)], used[w.side]):
                    wd = min(w.a1 - w.a0, b - a)
                    if wd < 0.5:
                        continue
                    x = min(max((w.a0 + w.a1 - wd) / 2, a), b - wd)
                    move = abs(x + wd / 2 - (w.a0 + w.a1) / 2)
                    if move > 1.2:
                        continue
                    c = move + (w.a1 - w.a0 - wd) - (1.0 if needy else 0)
                    if best is None or c < best[0]:
                        best = (c, x, wd, r)
            if best:
                put(w.side, best[1], best[1] + best[2], w.sill, w.h, best[3], i)
        # the usual window of this storey; not a balcony door or the opening of a bay, which start at the floor
        like = Counter((w.sill, w.h, round(w.a1 - w.a0, 2)) for _, w in src if w.sill >= 0.3).most_common(1)
        sill, hh, width = like[0][0] if like else (0.9, 1.3, 1.2)
        for r, room in enumerate(self.rooms):
            if room.kind not in DAYLIGHT or count[r]:
                continue
            best = None
            for s in ('back', 'left', 'right', 'street'):
                for lo, hi, q in slots[s]:
                    if q != r:
                        continue
                    for a, b in cut_out([(lo, hi)], used[s]):
                        wd = min(max(width, 0.9), b - a)
                        if wd >= 0.6 and (best is None or wd > best[0] + 0.2):
                            best = (wd, s, (a + b) / 2)
            if best:
                put(best[1], best[2] - best[0] / 2, best[2] + best[0] / 2, sill, hh, r, -1)
        out.sort(key=lambda w: (SIDES.index(w.side), w.a0))
        return out


# ---- private, public and industrial houses

def _seed(*a):
    return crc32(':'.join(str(x) for x in a).encode())


def _interior(h):
    t = h.t_out
    return t, t, h.L - t, h.W - t


def _front_doors(h):
    """[(side, centre along the front, number)] of the main entrance: the wish of the survey first."""
    out = [(s, a, i) for i, (s, a) in enumerate(h.doors[:1])]
    out += [('street', h.L / 2, -1), ('left', h.W / 2, -1), ('right', h.W / 2, -1), ('back', h.L / 2, -1)]
    return out


def _house_kind(h):
    return h.kind if h.kind in ('public', 'industrial') else 'house'


def _template(sol):
    n = sol[1][1] + sum(q + 1 for q in sol[1][2:5] if q >= 0)
    if sol[1][0]:
        return 'P3'
    return 'P1' if n <= 2 else 'P2' if n <= 5 else 'P3'


def _workshop(h, front, c, src, inner):
    """One storey of industry: the hall with a strip of service rooms (office, bath) at the end away from the door."""
    fr = Frame(inner, front)
    S, D = fr.S, fr.D
    if S < 7.5 or D < 4.6:
        return None
    st = Storey(h, 0)
    w = min(4.0, max(2.6, S * 0.2))
    far = c < S / 2
    x = S - w if far else w + T_IN          # the strip is [x, S] or [0, x - T_IN]
    a, b = (x, S) if far else (0.0, w)
    hall = (0.0, 0.0, x - T_IN, D) if far else (x, 0.0, S, D)
    m = st.room(fr.out(hall), ('Цех', 'workshop'), 0, 0)
    y = D - 1.9
    o = st.room(fr.out((a, 0.0, b, y - T_IN)), ('Бытовка', 'office'), 0, 0)
    q = st.room(fr.out((a, y, b, D)), ('Санузел', 'bath'), 0, 0)
    st.wall(fr.out((x - T_IN, 0.0, x, D)), fr.axis(False, 1)[0], 0)
    st.wall(fr.out((a, y - T_IN, b, y)), fr.axis(True, 1)[0], 0)
    st.link(m, o, 'inner')
    st.link(m, q, 'bath')
    org = fr.rect[1] if fr.swap else fr.rect[0]
    st.link(m, -1, 'outer', side=front, c=org + c, src=src)
    return [st], [], 'SHOP'


def _one(h, levels, front, c, src, inner, zone):
    """One room on each storey."""
    fr = Frame(inner, front)
    out, stairs = [], []
    for k in range(levels):
        st = Storey(h, k)
        r = st.room(inner, ONE[_house_kind(h)], 0, 0)
        if zone:
            st.blocked = [fr.out(zone['fp'])]
        if k == 0:
            st.link(r, -1, 'outer', side=front, c=(fr.rect[1] if fr.swap else fr.rect[0]) + c, src=src)
        if zone and k < levels - 1:
            stairs.append(place_stair(zone, fr, k, h.storey_h, 0))
        out.append(st)
    return out, stairs, 'ONE'


def _house_attempts(h, inner):
    """Plans to try, the best first: (storeys, stairs, template), lazily."""
    kind = _house_kind(h)
    A = (inner[2] - inner[0]) * (inner[3] - inner[1])
    for n_front, (front, a, src) in enumerate(_front_doors(h)):
        fr = Frame(inner, front)
        org = fr.rect[1] if fr.swap else fr.rect[0]
        c = min(max(a - org, 0.54), fr.S - 0.54)
        wins = [[w for w in h.windows if w.floor == k] for k in range(h.storeys)]
        if h.storeys == 1:
            if kind == 'industrial':
                got = _workshop(h, front, c, src, inner)
                if got:
                    yield got
            if A >= 16:
                prog = program(kind, A, 0)
                reg = Region(inner, front, inner, wins[0], [(0.0, fr.S)], [c], prog, _seed(h.bid, front))
                for sol in reg.solve():
                    st = Storey(h, 0)
                    b = st.region(reg, sol, kind, 0, 0)
                    st.link(b, -1, 'outer', side=front, c=org + c, src=src)
                    yield [st], [], _template(sol)
            if A < 20 or n_front >= 3:
                yield _one(h, 1, front, c, src, inner, None)
            continue
        fw, pw = (0.9, 1.05) if kind == 'house' else (1.1, 1.2)
        zones = stair_zones(fr.S, fr.D, c, h.storey_h, fw, pw, 0.9, 1.6, 1.6)
        if not zones and kind != 'house':
            zones = stair_zones(fr.S, fr.D, c, h.storey_h, 0.9, 1.05, 0.9, 1.6, 1.6)
        ranked, singles = [], []
        seen = [(w.a0 - org, w.a1 - org) for w in h.windows if w.side == front]
        for zi, z in enumerate(zones):
            z = clear_zone(z, fr.S, seen, T_IN, 1.6)
            entry = zone_entry(z)
            if not entry:
                continue
            half = DOOR['outer'][0] / 2
            cz = min((min(max(c, e0 + half), e1 - half) for e0, e1 in entry), key=lambda x: abs(x - c))
            pref = z['pref'] + 6 * abs(cz - c)
            hall = z['hall']
            if hall[0] == 0 and hall[2] == fr.S and hall[3] == fr.D:
                singles.append((pref, zi, z, cz))
                continue
            regs = [Region(inner, front, inner, wins[k], entry, [cz], program(kind, A - 9, k, h.storeys), _seed(h.bid, front, zi, k),
                           hall=hall, blocked=[z['fp']],
                           deeper=z['kind'] == 'straight' and not z['along_s']) for k in range(h.storeys)]
            est = [regs[0].best_raw(), regs[1].best_raw()]
            if None in est:
                est = [e if e is not None else 60 for e in est]
            ranked.append((pref + sum(est), zi, z, cz, regs))
        ranked.sort(key=lambda q: q[:2])
        singles.sort(key=lambda q: q[:2])
        found = 0
        for _, _, z, cz, regs in ranked:
            if found == 3:
                break
            ground = regs[0].solve(500, 5)
            upper = []
            for k in range(1, h.storeys):
                sols = regs[k].solve(500, 5, upper[0] if upper else None)
                if not sols:
                    break
                upper.append(sols)
            if not ground or len(upper) < h.storeys - 1:
                continue
            found += 1
            for i in range(3):
                out, stairs = [], []
                for k in range(h.storeys):
                    st = Storey(h, k)
                    st.blocked = [fr.out(z['fp'])]
                    sols = ground if k == 0 else upper[k - 1]
                    b = st.region(regs[k], sols[min(i, len(sols) - 1)], kind, 0, 0)
                    if k == 0:
                        st.link(b, -1, 'outer', side=front, c=org + cz, src=src)
                    if k < h.storeys - 1:
                        stairs.append(place_stair(z, fr, k, h.storey_h, 0))
                    out.append(st)
                yield out, stairs, _template(ground[min(i, len(ground) - 1)]) + '+S'
        for _, _, z, cz in singles[:3]:
            yield _one(h, h.storeys, front, cz, src, inner, z)


# ---- apartment houses

def _sections(h, inner):
    """[(u0, u1, door centre, number of the door)] and the facade of the entrances."""
    n_side = Counter(s for s, _ in h.doors if s in ('street', 'back'))
    front = 'back' if n_side['back'] > n_side['street'] else 'street'
    given = sorted((min(max(a, inner[0] + 0.6), inner[2] - 0.6), i) for i, (s, a) in enumerate(h.doors) if s == front)
    given = [g for k, g in enumerate(given) if k == 0 or g[0] - given[k - 1][0] >= 6.0]
    Li = inner[2] - inner[0]
    n = len(given)
    if n and 8.0 <= Li / n <= 26.0 or n == 1 and Li < 8:
        mids = [(p[0] + q[0]) / 2 for p, q in zip(given, given[1:])]
        cuts = [inner[0] - T_SEC / 2] + mids + [inner[2] + T_SEC / 2]
        return [(a + T_SEC / 2, b - T_SEC / 2, g[0], g[1]) for a, b, g in zip(cuts, cuts[1:], given)], front
    n = max(1, int(round(Li / 15.0)))
    step = (Li + T_SEC) / n
    out = []
    for i in range(n):
        a = inner[0] + i * step
        b = a + step - T_SEC
        here = [g for g in given if a + 0.55 <= g[0] <= b - 0.55]
        out.append((a, b) + (min(here, key=lambda g: abs(g[0] - (a + b) / 2)) if here else ((a + b) / 2, -1)))
    return out, front


def _core_zones(S, D, c, H, storeys):
    if storeys == 1:
        w = min(S, 2.4)
        hd = D if D < 7.5 else 5.0
        ha = min(max(0.0, c - w / 2), S - w)
        hb = ha + w
        ha, hb = (0.0 if ha < 3.2 else ha), (S if S - hb < 3.2 else hb)
        return [dict(hall=(ha, 0.0, hb, hd), fp=None, pref=0, along_s=False)]
    zones = stair_zones(S, D, c, H, 1.15, 1.35, 1.1, 3.0, 2.2)
    return zones or stair_zones(S, D, c, H, 0.9, 1.05, 0.95, 3.0, 2.2)


def _section(h, inner, sec, front, idx, cache, units):
    """The solutions of one section, the best first: (cost, number, zone, frame, door centre, parts). A part: (role
    'L' | 'R' | 'T' (behind the stair) = a flat, 'X' = a store; rectangle in the section; side of the stair; regions and
    solutions by level, None = too small for a layout)."""
    u0, u1, cu, src = sec
    rect = (u0, inner[1], u1, inner[3])
    fr = Frame(rect, front)
    H = h.storey_h
    out = []
    zones = _core_zones(fr.S, fr.D, cu - u0, H, h.storeys)
    ranked = []
    seen = [(w.a0 - u0, w.a1 - u0) for w in h.windows if w.side == front]
    for zi, z in enumerate(zones):
        z = clear_zone(z, fr.S, seen, T_FLAT, 3.0)
        entry = zone_entry(z)
        if not entry:
            continue
        half = DOOR['outer'][0] / 2
        c = cu - u0
        cz = min((min(max(c, e0 + half), e1 - half) for e0, e1 in entry), key=lambda x: abs(x - c))
        ha, _, hb, hd = z['hall']
        sides = (ha > 0) + (hb < fr.S)
        three = z['along_s'] and hd < fr.D
        # one storey after another; three flats when they fit, else two; the house decides between equals
        ranked.append((z['pref'] + 5 * abs(cz - c) + (0 if sides == 2 else 25 if sides else 60) + (-4 if three and fr.S >= 13 else 0)
                       + abs((ha + hb) / 2 - fr.S / 2) + (_seed(h.bid, z['along_s']) % 5), zi, z, cz))
    ranked.sort(key=lambda q: q[:2])
    for pref, zi, z, cz in ranked[:4]:
        ha, _, hb, hd = z['hall']
        S, D = fr.S, fr.D
        t = T_FLAT
        fp = [z['fp']] if z['fp'] else []
        spans = []          # (role, rectangle in the section, side of the stair)
        if ha > 0:
            spans.append(('L', (0.0, 0.0, ha - t, D), 'right'))
        if hb < S:
            spans.append(('R', (hb + t, 0.0, S, D), 'left'))
        tail = (ha, hd + t, hb, D) if hd < D else None
        cost = pref
        solved = []
        core = (ha, 0.0, hb, hd)
        if tail and z['along_s'] and (hb - ha) >= 4.4:
            spans.append(('T', tail, front))
            tail = None
        # the room behind the stair goes to the flat that can take it, else it is a store of the house
        for role, q, side in spans:
            regs, sols, best = _flat(h, inner, fr, q, side, core, fp, None, _seed(h.bid, role, zi, idx), cache, units)
            if tail and role in 'LR':
                r2, s2, b2 = _flat(h, inner, fr, q, side, core, fp, tail, _seed(h.bid, role, zi, idx, 'x'), cache, units)
                if b2 is not None and (best is None or b2 < best + 12):
                    regs, sols, best = r2, s2, b2
                    tail = None
            solved.append((role, q, side, regs, sols))
            cost += best if best is not None else 45
        if tail:
            solved.append(('X', tail, front, None, None))
            cost += 15
        out.append((cost, zi, z, fr, cz, solved))
    out.sort(key=lambda q: q[:2])
    return out


def _flat(h, inner, fr, q, side, core, fp, tail, seed, cache, units):
    """Solves a flat for all storeys: (regions, solutions by level, cost) or (.., None, None)."""
    rect = fr.out(q)
    f = Frame(rect, side)
    c = f.into(fr.out(core))
    blocked = [f.into(fr.out(b)) for b in fp]
    lo, hi = max(0.0, c[0]), min(f.S, c[2])
    iv = [(lo, hi)]
    for b in blocked:
        if b[3] > -T_FLAT - PASS:
            iv = cut_out(iv, [(b[0], b[2])])
    iv = [(a, b) for a, b in iv if b - a >= DOOR['outer'][0] + 2 * JAMB]
    if not iv:
        return None, None, None
    half = DOOR['outer'][0] / 2 + JAMB + 0.02
    cs = sorted({round(x, 3) for a, b in iv for x in (a + half, (a + b) / 2, b - half)})
    A = (f.S * f.D) + ((tail[2] - tail[0]) * (tail[3] - tail[1]) if tail else 0)
    if A < 20 or f.D < 2.6:
        return None, None, None
    extra = f.into(fr.out(tail)) if tail else None
    regs, sols, hints, worst = [], [], None, 0.0
    for k in range(h.storeys):
        wins = [w for w in h.windows if w.floor == k]
        reg = Region(rect, side, inner, wins, iv, cs, program('flat', A, k, units), seed, extra=extra)
        key = (seed, tuple(tuple(w) for w in reg.wins))
        got = cache.get(key)
        if got is None:
            got = reg.solve(600, 8, hints)
            good = []
            for sol in got:
                st = Storey(h, k)
                st.blocked = [fr.out(b) for b in fp]
                st.wall((-1e3, -1e3, 1e3, 1e3), 'u', 0)         # any hole is good here
                st.link(st.room(fr.out(core), ('', 'stair'), -1, 0), st.region(reg, sol, 'flat', 0, 0), 'flat')
                if st.place_doors() is not None:
                    good.append(sol)
                    if len(good) == 3:
                        break
            got = cache[key] = good
        if not got:
            return None, None, None
        hints = hints or got
        regs.append(reg)
        sols.append(got)
        worst += got[0][0]
    return regs, sols, worst / h.storeys


def _flats_attempts(h, inner):
    secs, front = _sections(h, inner)
    cache = {}
    units = len(secs) * h.storeys * 3
    solved = [_section(h, inner, s, front, i, cache, units) for i, s in enumerate(secs)]
    if any(not s for s in solved):
        # a section too short for its stair: one stair for all
        a, b = inner[0], inner[2]
        secs = [(a, b, secs[len(secs) // 2][2], secs[len(secs) // 2][3])]
        solved = [_section(h, inner, secs[0], front, 0, cache, units)]
        if not solved[0]:
            return
    for n in range(9):
        zone_n, sol_n = n // 3, n % 3
        storeys, stairs, kinds = [], [], Counter()
        for k in range(h.storeys):
            st = Storey(h, k)
            flat = 0
            for i, (sec, zones) in enumerate(zip(secs, solved)):
                chunk = i * h.storeys + k
                _, _, z, fr, cz, parts = zones[min(zone_n, len(zones) - 1)]
                if i:
                    st.wall((secs[i - 1][1], inner[1], sec[0], inner[3]), 'v', chunk - h.storeys)
                ha, _, hb, hd = z['hall']
                core = st.room(fr.out(z['hall']), ('Лестница', 'stair') if h.storeys > 1 else ('Подъезд', 'corridor'), -1, chunk)
                if z['fp']:
                    st.blocked.append(fr.out(z['fp']))
                    if k < h.storeys - 1:
                        stairs.append(place_stair(z, fr, k, h.storey_h, chunk))
                if k == 0:
                    st.link(core, -1, 'outer', side=front, c=sec[0] + cz, src=sec[3])
                if ha > 0:
                    st.wall(fr.out((ha - T_FLAT, 0.0, ha, fr.D)), 'v', chunk)
                if hb < fr.S:
                    st.wall(fr.out((hb, 0.0, hb + T_FLAT, fr.D)), 'v', chunk)
                if hd < fr.D:
                    st.wall(fr.out((ha, hd, hb, hd + T_FLAT)), 'u', chunk)
                for role, q, side, regs, sols in parts:
                    rect = fr.out(q)
                    if role == 'X':
                        r = st.room(rect, ('Кладовая', 'store'), -1, chunk)
                        st.link(core, r, 'inner')
                        continue
                    if regs is None:
                        # too small for a layout: a room with a door to the stair
                        w, d = q[2] - q[0], q[3] - q[1]
                        lit = min(w, d) >= 2.2 and w * d >= 7
                        r = st.room(rect, ONE['flat'] if lit else ('Кладовая', 'store'), flat if lit else -1, chunk)
                        st.link(core, r, 'flat' if lit else 'inner')
                        flat += lit
                        kinds['0'] += lit and k == 0
                        continue
                    r = st.region(regs[k], sols[k][min(sol_n, len(sols[k]) - 1)], 'flat', flat, chunk)
                    st.link(core, r, 'flat')
                    flat += 1
                    if k == 0:
                        kinds[str(sum(x.kind in ('living', 'bed') for x in st.rooms[r:]))] += 1
            storeys.append(st)
        if not any(r.flat >= 0 for st in storeys for r in st.rooms):
            return                      # no space for a flat: a private house
        yield storeys, stairs, 'F' + ''.join(f'-{v}x{n}r' for n, v in sorted(kinds.items()))


# ---- hero: explicit rooms

def _snap_axis(vals, lo, hi):
    """Maps the room edges of one axis to wall faces: a high edge and a low edge within 0.45 m are the two faces of one
    partition, an edge near the interior is its face."""
    pts = sorted(vals)                  # (value, 0 = a low edge | 1 = a high edge)
    groups = []
    for x, k in pts:
        if groups and x - groups[-1][0][0] <= 0.45:
            groups[-1].append((x, k))
        else:
            groups.append([(x, k)])
    out = {}
    for g in groups:
        m = sum(x for x, _ in g) / len(g)
        for x, k in g:
            if m - lo < 0.45:
                out[(x, k)] = lo
            elif hi - m < 0.45:
                out[(x, k)] = hi
            else:
                out[(x, k)] = round(m + (T_IN / 2 if k == 0 else -T_IN / 2), 4)
    return out


def _fill_walls(rooms, inner, most=T_IN):
    """The partitions between explicit rooms (at most `most` thick): the uncovered part of the interior in long rectangles; or an error."""
    us = sorted({inner[0], inner[2]} | {x for q in rooms for x in (q[0], q[2])})
    vs = sorted({inner[1], inner[3]} | {x for q in rooms for x in (q[1], q[3])})
    nu, nv = len(us) - 1, len(vs) - 1
    free = [[not any(q[0] < (us[i] + us[i + 1]) / 2 < q[2] and q[1] < (vs[j] + vs[j + 1]) / 2 < q[3] for q in rooms) for j in range(nv)] for i in range(nu)]
    out = []
    while True:
        best = None
        for i in range(nu):
            for j in range(nv):
                if not free[i][j]:
                    continue
                a = i
                while a < nu and free[a][j]:
                    a += 1
                b = j
                while b < nv and free[i][b]:
                    b += 1
                for q, axis in (((i, j, a, j + 1), 'u'), ((i, j, i + 1, b), 'v')):
                    r = us[q[0]], vs[q[1]], us[q[2]], vs[q[3]]
                    long = r[2] - r[0] if axis == 'u' else r[3] - r[1]
                    if best is None or long > best[0]:
                        best = (long, q, r, axis)
        if not best:
            return out, None
        _, q, r, axis = best
        if (r[3] - r[1] if axis == 'u' else r[2] - r[0]) > most + 0.01 and min(r[2] - r[0], r[3] - r[1]) > most + 0.01:
            return out, f'no room covers u {r[0]:.2f}..{r[2]:.2f}, v {r[1]:.2f}..{r[3]:.2f}'
        for i in range(q[0], q[2]):
            for j in range(q[1], q[3]):
                free[i][j] = False
        out.append((r, axis))


def _hero(h, inner):
    """A plan from h.layout. The rooms may be given with or without the walls between them (gaps up to 0.45 m); a room of
    kind 'stair' (or the hall) at the same place on all storeys gets the stair. Returns (attempt, errors)."""
    if h.storeys > 1 and len(h.layout['floors']) != h.storeys:
        return None, [f"layout has {len(h.layout['floors'])} floors, the house {h.storeys}"]
    storeys, stairs, errors = [], [], []
    zone = None
    for k, fl in enumerate(sorted(h.layout['floors'], key=lambda f: f['level'])):
        st = Storey(h, k)
        raw = [(r['u0'], r['v0'], r['u1'], r['v1']) for r in fl['rooms']]
        su = _snap_axis([(q[0], 0) for q in raw] + [(q[2], 1) for q in raw], inner[0], inner[2])
        sv = _snap_axis([(q[1], 0) for q in raw] + [(q[3], 1) for q in raw], inner[1], inner[3])
        rects = [(su[(q[0], 0)], sv[(q[1], 0)], su[(q[2], 1)], sv[(q[3], 1)]) for q in raw]
        for i, q in enumerate(rects):
            if q[2] - q[0] < 0.5 or q[3] - q[1] < 0.5:
                errors.append(f"level {k}: room {i} {fl['rooms'][i]['name']} is too small")
            for j in range(i):
                if overlap(q, rects[j], 1e-4):
                    errors.append(f"level {k}: rooms {j} and {i} overlap")
        if errors:
            return None, errors
        walls, bad = _fill_walls(rects, inner)
        if bad:
            return None, [f'level {k}: {bad}']
        chunk = [0] * len(rects)
        if h.kind == 'flats':
            chunk = [int(r.get('section', 0)) * h.storeys + k for r in fl['rooms']]
        for q, r, c in zip(rects, fl['rooms'], chunk):
            st.room(q, (r['name'], r['kind']), int(r.get('flat', 0)), c)
        for q, axis in walls:
            mid = ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2)
            near = min(range(len(rects)), key=lambda i: max(rects[i][0] - mid[0], mid[0] - rects[i][2], 0) + max(rects[i][1] - mid[1], mid[1] - rects[i][3], 0))
            st.wall(q, axis, chunk[near])
        if h.storeys > 1:
            halls = [i for i, r in enumerate(st.rooms) if r.kind == 'stair'] or [i for i, r in enumerate(st.rooms) if r.kind in ('hall', 'corridor')]
            if zone is None:
                zone = []
                fw = 1.1 if h.kind != 'house' else 0.9
                for i in halls:
                    for front in SIDES:
                        fr = Frame(st.rooms[i].rect, front)
                        zs = [z for z in stair_zones(fr.S, fr.D, fr.S / 2, h.storey_h, fw, 1.05, 0.95, 99, 99)
                              or stair_zones(fr.S, fr.D, fr.S / 2, h.storey_h, 0.9, 0.95, 0.9, 99, 99)]
                        zone += [(z['pref'], len(zone) + n, z, fr, st.rooms[i].chunk) for n, z in enumerate(zs)]
                zone.sort(key=lambda q: q[:2])
                if not zone:
                    return None, ['no stair fits a room of kind stair or hall']
                by_room = {}
                for q in zone:
                    by_room.setdefault(q[3].rect, q)
                zone = list(by_room.values()) if h.kind == 'flats' else zone[:1]
            for _, _, z, fr, c in zone:
                st.blocked.append(fr.out(z['fp']))
                if k < h.storeys - 1:
                    stairs.append(place_stair(z, fr, k, h.storey_h, c + k))
        pairs = [tuple(d[:2]) for d in fl.get('doors') or []]
        outer = [p for p in pairs if min(p) < 0]
        pairs = [p for p in pairs if min(p) >= 0]
        if not fl.get('doors'):
            order = {'stair': 'H', 'hall': 'H', 'corridor': 'C', 'living': 'M', 'shop': 'M', 'workshop': 'M', 'kitchen': 'K', 'office': 'R', 'bed': 'R',
                     'bath': 'B', 'store': 'S'}
            code = [order[r.kind] for r in st.rooms]
            starts = [i for i, r in enumerate(st.rooms) if r.kind == 'stair'] or [i for i, c in enumerate(code) if c == 'H'][:1] or [0]
            done, heap = set(starts), []
            way = lambda i, j: 0 if code[i] in 'HC' else WAY[code[i]].get(code[j])
            grow = lambda i: [heappush(heap, (way(i, j), i, j)) for j in range(len(code)) if j not in done and way(i, j) is not None
                              and door_room(st.rooms[i].rect, st.rooms[j].rect, st.blocked)]
            for i in starts:
                grow(i)
            while heap:
                _, i, j = heappop(heap)
                if j not in done:
                    done.add(j)
                    pairs.append((i, j))
                    grow(j)
        for a, b in pairs:
            if not door_room(st.rooms[a].rect, st.rooms[b].rect, st.blocked):
                return None, [f'level {k}: no place for a door between rooms {a} {st.rooms[a].name} and {b} {st.rooms[b].name}']
            apart = st.rooms[a].flat != st.rooms[b].flat
            st.link(a, b, 'flat' if apart else 'bath' if 'bath' in (st.rooms[a].kind, st.rooms[b].kind) else 'inner')
        if k == 0:
            for i, (side, a) in enumerate(h.doors):
                r = _room_at(st, side, a, inner)
                if r is not None and st.rooms[r].kind not in ('bath', 'bed', 'living') and (not outer or any(r in p for p in outer)):
                    st.link(r, -1, 'outer', side=side, c=a, src=i)
            if not any(l['b'] < 0 for l in st.links):
                rs = [max(p) for p in outer] or [i for i, r in enumerate(st.rooms) if r.kind in ('hall', 'stair', 'corridor', 'shop', 'workshop')]
                for r in rs:
                    s = touched(st.rooms[r].rect, inner)
                    if s:
                        q = st.rooms[r]
                        st.link(r, -1, 'outer', side=s[0], c=(q.u0 + q.u1) / 2 if s[0] in ('street', 'back') else (q.v0 + q.v1) / 2, src=-1)
                        break
                else:
                    return None, ['no hall at an outer wall for the street door']
        storeys.append(st)
    return (storeys, stairs, 'HERO'), []


# ---- the plan

def _room_at(st, side, a, inner):
    for i, r in enumerate(st.rooms):
        if side in touched(r.rect, inner):
            lo, hi = (r.u0, r.u1) if side in ('street', 'back') else (r.v0, r.v1)
            if lo <= a <= hi:
                return i
    return None


def _finish(h, attempt, sealed, inner):
    storeys, stairs, template = attempt
    # the other entrances open into the room behind them when it can have a street door
    ground = storeys[0]
    main = {l.get('src', -1) for l in ground.links if l['b'] < 0}
    closed = []
    for i, (side, a) in enumerate(h.doors):
        if i in main:
            continue
        r = _room_at(ground, side, a, inner)
        good = r is not None and ground.rooms[r].kind in ('hall', 'corridor', 'stair', 'kitchen', 'store', 'shop', 'workshop')
        if good and h.kind == 'flats' and ground.rooms[r].flat >= 0:
            good = False
        if good:
            ground.link(r, -1, 'outer', side=side, c=a, src=i)
            opt = [o for o in ground.options(len(ground.links) - 1) if o[0] <= 0.6]
            taken = [(l['side'], l['c']) for l in ground.links[:-1] if l['b'] < 0]
            if not opt or any(s == side and abs(c - a) < 1.6 for s, c in taken):
                ground.links.pop()
                good = False
        if not good:
            closed.append(i)
    floors, wins = [], []
    for st in storeys:
        doors = st.place_doors()
        if doors is None and any(l['b'] < 0 and l.get('src', -1) not in main for l in st.links):
            for l in [l for l in st.links if l['b'] < 0 and l.get('src', -1) not in main]:
                st.links.remove(l)
                closed.append(l['src'])
            for w in st.walls:
                w.holes = []
            doors = st.place_doors()
        if doors is None:
            return Plan([], [f'level {st.level}: no place for the doors'], template)
        w = st.fit_windows(doors, inner)
        floors.append(Floor(st.level, st.rooms, st.walls, doors, [s for s in stairs if s.level == st.level], w))
        wins += w
    chunks = {}
    for f in floors:
        for i, r in enumerate(f.rooms):
            chunks.setdefault(r.chunk, []).append((f.level, i))
    plan = Plan(floors, [], template, wins, sorted(closed), sealed,
                [(c, rs[0][0] if h.kind == 'flats' else -1, rs) for c, rs in sorted(chunks.items())])
    plan.errors = validate(plan, h)
    return plan


def make_plan(h):
    """The plan of a house. `errors` is empty, or it has what is wrong with the best plan found."""
    inner = _interior(h)
    if h.layout:
        got, errors = _hero(h, inner)
        return _finish(h, got, [], inner) if got else Plan([], errors, 'HERO')
    best = None
    for storeys in dict.fromkeys((h.storeys, 1)):       # a stair fits all storeys or none
        g = h if storeys == h.storeys else HouseIn(h.bid, h.L, h.W, h.t_out, h.kind, 1, h.storey_h, h.windows, h.doors)
        sealed = list(range(storeys, h.storeys))
        for make in ((_flats_attempts, _house_attempts) if h.kind == 'flats' else (_house_attempts,)):
            if make is _flats_attempts and storeys < h.storeys:
                continue
            for attempt in make(g, inner):
                plan = _finish(h, attempt, sealed, inner)
                if not plan.errors:
                    return plan
                if best is None or len(plan.errors) < len(best.errors) or not best.floors:
                    best = plan
        if best and best.floors:
            return best                 # a stair did fit: the errors are a bug to see, not a reason to seal
    return best or Plan([], ['no plan'], 'NONE')


# ---- the validator

def _raster(rects, x0, y0, nx, ny, step):
    """Rows of bits: the cells with their centre in one of the rectangles."""
    rows = [0] * ny
    for a0, b0, a1, b1 in rects:
        i0, i1 = max(0, math.ceil((a0 - x0) / step - 0.5 - 1e-6)), min(nx, math.ceil((a1 - x0) / step - 0.5 - 1e-6))
        j0, j1 = max(0, math.ceil((b0 - y0) / step - 0.5 - 1e-6)), min(ny, math.ceil((b1 - y0) / step - 0.5 - 1e-6))
        if i1 > i0:
            bits = ((1 << (i1 - i0)) - 1) << i0
            for j in range(j0, j1):
                rows[j] |= bits
    return rows


def _erode(rows, step):
    """The cells where a body of radius R_BODY fits."""
    n = int(round(R_BODY / step))
    spans = [(dy, int(math.sqrt(max(0, n * n - dy * dy)) + 1e-9)) for dy in range(-n, n + 1)]
    flat = {}
    for w in {w for _, w in spans}:
        out = []
        for r in rows:
            v = r
            for s in range(1, w + 1):
                v &= (r << s) & (r >> s)
            out.append(v)
        flat[w] = out
    res = []
    for j in range(len(rows)):
        v = -1
        for dy, w in spans:
            if not 0 <= j + dy < len(rows):
                v = 0
                break
            v &= flat[w][j + dy]
        res.append(v)
    return res


def _flood(free, seed):
    cur = [s & f for s, f in zip(seed, free)]
    dirty = True
    while dirty:
        dirty = False
        for order in (range(len(cur)), range(len(cur) - 1, -1, -1)):
            for j in order:
                v = cur[j]
                if j:
                    v |= cur[j - 1]
                if j + 1 < len(cur):
                    v |= cur[j + 1]
                v &= free[j]
                while v:
                    w = (v | v << 1 | v >> 1) & free[j]
                    if w == v:
                        break
                    v = w
                if v != cur[j]:
                    cur[j] = v
                    dirty = True
    return cur


def stair_pads(s):
    """(the floor before the first tread on `level`, the floor after the last one on level + 1)."""
    k = 0 if s.axis == 'u' else 1
    out = []
    for q, d in ((s.steps[0], -s.dir), (s.steps[-1], s.dir if s.kind == 'straight' else -s.dir)):
        q = list(q[:4])
        if d > 0:
            q[k], q[k + 2] = q[k + 2], q[k + 2] + 0.7
        else:
            q[k], q[k + 2] = q[k] - 0.7, q[k]
        out.append(tuple(q))
    return out


def validate(plan, h):
    """The errors of a plan: gaps and overlaps, sizes, doors, windows, stairs, and the way to each room."""
    err = []
    inner = _interior(h)
    H = h.storey_h
    if [f.level for f in plan.floors] + list(plan.sealed) != list(range(h.storeys)):
        err.append('storeys are missing')
    if not plan.floors:
        return err or ['no floors']
    if sum(len(f.rooms) for f in plan.floors) > 1023:
        err.append('more than 1023 rooms')
    step = 0.1
    x0, y0 = inner[0], inner[1]
    nx, ny = int((inner[2] - x0) / step + 1), int((inner[3] - y0) / step + 1)
    seeds = {}
    for n, f in enumerate(plan.floors):
        at = f'level {f.level}: '
        name = lambda i: f'{i} {f.rooms[i].name}'
        # rooms and walls tile the interior
        cells = [r.rect for r in f.rooms] + [(w.u0, w.v0, w.u1, w.v1) for w in f.walls]
        total = sum((q[2] - q[0]) * (q[3] - q[1]) for q in cells)
        if abs(total - (inner[2] - inner[0]) * (inner[3] - inner[1])) > 1e-3:
            err.append(at + f'the rooms and walls cover {total:.3f} m2 of {(inner[2] - inner[0]) * (inner[3] - inner[1]):.3f}')
        order = sorted(range(len(cells)), key=lambda i: cells[i][0])
        for i, a in enumerate(order):
            qa = cells[a]
            if qa[0] < inner[0] - E or qa[1] < inner[1] - E or qa[2] > inner[2] + E or qa[3] > inner[3] + E:
                err.append(at + f'cell {a} is out of the interior')
            for b in order[i + 1:]:
                if cells[b][0] >= qa[2] - 1e-5:
                    break
                if overlap(qa, cells[b], 1e-5):
                    err.append(at + f'cells {a} and {b} overlap')
        for i, r in enumerate(f.rooms):
            area, side = MINIMA[r.kind]
            if r.area < area - 1e-3 or min(r.u1 - r.u0, r.v1 - r.v0) < side - 1e-3:
                err.append(at + f'room {name(i)} is {r.u1 - r.u0:.2f} x {r.v1 - r.v0:.2f} m')
            if r.kind == 'bath' and max(r.u1 - r.u0, r.v1 - r.v0) < 1.6 - 1e-3:
                err.append(at + f'room {name(i)} is shorter than 1.6 m')
        below = plan.floors[n - 1].stairs if n else []
        solid = [(s.u0, s.v0, s.u1, s.v1) for s in f.stairs]
        block = solid + [s.opening for s in below]
        # doors
        sweeps = []
        for k, d in enumerate(f.doors):
            a0, a1 = d.span
            if d.w < 0.8 - E:
                err.append(at + f'door {k} is {d.w:.2f} m wide')
            if d.kind == 'outer':
                r = f.rooms[d.room_a]
                lo, hi = (r.u0, r.u1) if d.axis == 'u' else (r.v0, r.v1)
                if d.side not in touched(r.rect, inner) or a0 < lo or a1 > hi:
                    err.append(at + f'street door {k} is not in the wall of room {name(d.room_a)}')
                if r.kind in ('bath', 'bed') or r.kind == 'living' and len(f.rooms) > 1:
                    err.append(at + f'street door {k} goes to {name(d.room_a)}')
                if f.level:
                    err.append(at + f'street door {k} is over the ground')
                face = {'street': r.v0, 'back': r.v1, 'left': r.u0, 'right': r.u1}[d.side]
                q = (a0, face - 0.45, a1, face + 0.45)
                sweeps.append((k, None, q if d.axis == 'u' else (q[1], q[0], q[3], q[2])))
            else:
                holes = [w for w in f.walls if w.axis == d.axis and any(abs(a0 - x) < 1e-3 and abs(a1 - y) < 1e-3 for x, y, _ in w.holes)
                         and (w.v0 <= d.v <= w.v1 if d.axis == 'u' else w.u0 <= d.u <= w.u1)]
                if len(holes) != 1:
                    err.append(at + f'door {k} has {len(holes)} holes')
                    continue
                w = holes[0]
                l0, l1 = (w.v0, w.v1) if d.axis == 'u' else (w.u0, w.u1)
                side = [None, None]
                for i in (d.room_a, d.room_b):
                    r = f.rooms[i]
                    lo, hi, m0, m1 = (r.u0, r.u1, r.v0, r.v1) if d.axis == 'u' else (r.v0, r.v1, r.u0, r.u1)
                    if a0 >= lo - E and a1 <= hi + E and (abs(m1 - l0) < 1e-4 or abs(m0 - l1) < 1e-4):
                        side[0 if abs(m1 - l0) < 1e-4 else 1] = i
                if None in side:
                    err.append(at + f'door {k} is not between rooms {name(d.room_a)} and {name(d.room_b)}')
                    continue
                q = (a0, l1, a1, l1 + d.w) if d.swing > 0 else (a0, l0 - d.w, a1, l0)
                p = (a0, l0 - 0.35, a1, l1 + 0.35)
                if d.axis == 'v':
                    q, p = (q[1], q[0], q[3], q[2]), (p[1], p[0], p[3], p[2])
                r = f.rooms[side[1] if d.swing > 0 else side[0]]
                if q[0] < r.u0 - 1e-3 or q[1] < r.v0 - 1e-3 or q[2] > r.u1 + 1e-3 or q[3] > r.v1 + 1e-3:
                    err.append(at + f'the leaf of door {k} does not fit room {r.name}')
                sweeps.append((k, q, p))
                fa, fb = f.rooms[d.room_a].flat, f.rooms[d.room_b].flat
                if (fa != fb) != (d.kind == 'flat') and h.kind == 'flats':
                    err.append(at + f'door {k} between flats {fa} and {fb} is of kind {d.kind}')
                if fa != fb and min(fa, fb) >= 0:
                    err.append(at + f'door {k} joins two flats')
                if d.kind == 'flat':
                    r = f.rooms[d.room_a if fa >= 0 else d.room_b]
                    if r.kind not in ('hall', 'corridor') and sum(q.flat == r.flat for q in f.rooms) > 1:
                        err.append(at + f'the door of flat {r.flat} goes to {r.name}')
            for q in block:
                if overlap(sweeps[-1][2], q, 1e-3) or sweeps[-1][1] and overlap(sweeps[-1][1], q, 1e-3):
                    err.append(at + f'door {k} meets the stair')
        for i, (ka, sa, pa) in enumerate(sweeps):
            for kb, sb, pb in sweeps[:i]:
                if sa and sb and overlap(sa, sb, 1e-3) or sa and overlap(sa, pb, 1e-3) or sb and overlap(sb, pa, 1e-3):
                    err.append(at + f'doors {kb} and {ka} meet')
        if any(r.flat < 0 for r in f.rooms):
            for fl in {r.flat for r in f.rooms if r.flat >= 0}:
                if sum(d.kind == 'flat' and fl in (f.rooms[d.room_a].flat, f.rooms[d.room_b].flat) for d in f.doors) != 1:
                    err.append(at + f'flat {fl} has no single door')
        # windows
        have = Counter()
        on = {s: [(d.span, 'door') for d in f.doors if d.side == s] for s in SIDES}
        for w in f.windows:
            if w.a1 - w.a0 < 0.45:
                err.append(at + f'a window of {w.a1 - w.a0:.2f} m')
            r = f.rooms[w.room]
            lo, hi = (r.u0, r.u1) if w.side in ('street', 'back') else (r.v0, r.v1)
            if w.side not in touched(r.rect, inner) or w.a0 < lo + WIN_GAP - 1e-3 or w.a1 > hi - WIN_GAP + 1e-3:
                err.append(at + f'the window {w.side} {w.a0:.2f}..{w.a1:.2f} is not clear of the walls of {name(w.room)}')
            for (a, b), what in on[w.side]:
                if w.a1 > a and w.a0 < b:
                    err.append(at + f'the window {w.side} {w.a0:.2f}..{w.a1:.2f} meets a {what}')
            on[w.side].append(((w.a0, w.a1), 'window'))
            have[w.room] += 1
        for i, r in enumerate(f.rooms):
            if r.kind in DAYLIGHT and not have[i]:
                err.append(at + f'room {name(i)} has no window')
        # the way of a body with a radius of 0.3 m
        open_ = _raster([r.rect for r in f.rooms], x0, y0, nx, ny, step)
        holes = []
        for w in f.walls:
            for a, b, _ in w.holes:
                holes.append((a, w.v0 - 0.02, b, w.v1 + 0.02) if w.axis == 'u' else (w.u0 - 0.02, a, w.u1 + 0.02, b))
        shut = _raster(block, x0, y0, nx, ny, step)
        free = _erode([(o | q) & ~s for o, q, s in zip(open_, _raster(holes, x0, y0, nx, ny, step), shut)], step)
        if n == 0:
            start = []
            for d in f.doors:
                if d.kind == 'outer':
                    a0, a1 = d.span
                    r = f.rooms[d.room_a]
                    start.append({'street': (a0, r.v0, a1, r.v0 + 0.6), 'back': (a0, r.v1 - 0.6, a1, r.v1), 'left': (r.u0, a0, r.u0 + 0.6, a1),
                                  'right': (r.u1 - 0.6, a0, r.u1, a1)}[d.side])
            if not start:
                err.append('no street door')
            for i, q in enumerate(start):           # each street door leads into the same house
                got = _flood(free, _raster([q], x0, y0, nx, ny, step))
                if not any(got):
                    err.append(at + 'a street door is blocked')
                if i == 0:
                    reach = got
                elif h.kind == 'flats':
                    reach = [a | b for a, b in zip(reach, got)]
                elif got != reach:
                    err.append(at + 'the street doors lead to separate parts')
            if not start:
                continue
        else:
            reach = _flood(free, seeds.get(f.level, [0] * ny))
        for i, r in enumerate(f.rooms):
            if not any(a & b for a, b in zip(reach, _raster([r.rect], x0, y0, nx, ny, step))):
                err.append(at + f'no way to room {name(i)}')
        # stairs
        seed = [0] * ny
        above = plan.floors[n + 1] if n + 1 < len(plan.floors) else None
        for s in f.stairs:
            rect = (s.u0, s.v0, s.u1, s.v1)
            for fl in (f, above):
                if fl is None or not any(r.u0 - E <= rect[0] and r.v0 - E <= rect[1] and r.u1 + E >= rect[2] and r.v1 + E >= rect[3] for r in fl.rooms):
                    err.append(at + 'the stair is not inside one room on both storeys')
            y = f.level * H
            for q in s.steps:
                if q[4] - y > RISER + 1e-6 or q[4] <= y:
                    err.append(at + f'a riser of {q[4] - y:.3f} m')
                y = q[4]
                if not overlap(q[:4], s.opening) or q[0] < s.opening[0] - E or q[1] < s.opening[1] - E or q[2] > s.opening[2] + E or q[3] > s.opening[3] + E:
                    if (f.level + 1) * H - SLAB - y < HEAD:
                        err.append(at + f'{(f.level + 1) * H - SLAB - y:.2f} m over the tread at {y:.2f}')
                for t in above.stairs if above else ():
                    for p in t.steps:
                        if overlap(q[:4], p[:4], 1e-4) and p[4] - FLIGHT_T - y < HEAD:
                            err.append(at + f'{p[4] - FLIGHT_T - y:.2f} m between the flights over the tread at {y:.2f}')
            if abs((f.level + 1) * H - y) > RISER + 1e-6:
                err.append(at + 'the last riser is too high')
            a, b = stair_pads(s)
            if not any(p & q for p, q in zip(reach, _raster([a], x0, y0, nx, ny, step))):
                err.append(at + 'no way to the stair')
            else:
                seed = [p | q for p, q in zip(seed, _raster([b], x0, y0, nx, ny, step))]
        if above:
            if not f.stairs:
                err.append(at + 'no stair up')
            seeds[above.level] = seed
    return err
