"""The parts of a house that the photos show beside its main body: annexes, wings with a cross gable, garages, verandas on
posts, lower parts of a long house; and the doors that nobody opens: gates, a door over an outside stair.
`Parts` is a base class of `House` in build_detail.py. Nobody enters a part.

The heights count from the floor of the house. `t` is the slope of a roof, a plane is (c, gu, gv): h = c + gu * u + gv * v.
"""
import math

import detail_tex as tex
import numpy as np
from detail_geo import EAVE_OUT, PLINTH_OUT, PLINTH_TOP, ROOF_T, SIDES, Side, k16, union

A = tex.alias
WALL = {'brick_red': 'ex_brick_red', 'silicate': 'ex_brick_silicate', 'plaster': 'ex_plaster', 'panel': 'ex_panel', 'boards_h': 'ex_boards_h', 'boards_v': 'ex_boards_v',
        'log': 'ex_log', 'sheet': 'ex_roof_metal'}
OTHER = {'left': 'right', 'right': 'left', 'street': 'back', 'back': 'street'}
LEAF = {'board': 'ex_boards_v', 'panel': 'ex_boards_v', 'padded': 'ex_boards_v', 'glazed': 'ex_boards_v', 'metal': 'ex_metal', 'gate': 'ex_metal'}


def cover(q):
    """The material of a wall or a gable of the spec."""
    return A(WALL[q['mat']], q['colour'])


def body(rect, s):
    """The rectangle of the map without the lower parts that the spec puts inside it."""
    u0, v0, u1, v1 = rect
    for p in s.get('parts') or ():
        if p['inside']:
            along = p['side'] in ('left', 'right')
            d = min(p['d'], (u1 - u0 if along else v1 - v0) - 3.6)
            if d < 0.8:
                continue
            if p['side'] == 'left':
                u0 += d
            elif p['side'] == 'right':
                u1 -= d
            elif p['side'] == 'street':
                v0 += d
            else:
                v1 -= d
    return u0, v0, u1, v1


class Parts:
    def _find_parts(self):
        """The rectangles of `parts` go to the annexes; what the outline of the map has at their place goes. part_at: {annex: part}"""
        self.part_at = {}
        rect = (0.0, 0.0, self.L, self.W)
        bare = set(self.spec.get('bare') or ())
        rows = []
        for p in self.spec.get('parts') or ():
            if p['roof']['shape'] == 'none':
                continue
            sd = Side(p['side'], rect)
            w = min(p['w'], sd.len + (3.0 if p['inside'] else 0.0))
            a = min(max(sd.at(p['u']), sd.lo + w / 2), sd.hi - w / 2) if w <= sd.len else sd.at(0.5)
            d, on_road = p['d'], True
            while d > 0.99 and on_road:                         # its depth is a guess: it ends before the asphalt
                r = sd.b6(a - w / 2, a + w / 2, -d, 0, 0, 1)
                r = (r[0], r[2], r[1], r[3])
                on_road = self.ground.asphalt([self.world((u, v, 0))[::2] for u, v in ((r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3]))], [tuple(q) for q in self.b['pts']])
                d -= 0.25
            if on_road:
                self.notes.append(f'part on {p["side"]} dropped: it would stand on the road')
                continue
            at = [(u, v) for u in np.linspace(r[0] + 0.1, r[2] - 0.1, 5) for v in np.linspace(r[1] + 0.1, r[3] - 0.1, 5)]
            if not p['open'] and sum(self._at_neighbour([q], 0.0) for q in at) > 5 or any(q[0] + 0.05 < r[2] and r[0] + 0.05 < q[2] and q[1] + 0.05 < r[3] and r[1] + 0.05 < q[3] for q, _ in rows):
                self.notes.append(f'part on {p["side"]} dropped: no free place')
                continue
            rows.append((r, p))
        lower = any(p['inside'] for _, p in rows)
        gap = lambda q: {'left': -q[2], 'right': q[0] - self.L, 'street': -q[3], 'back': q[1] - self.W}
        keep = []
        for q in self.annex:
            side = max(gap(q), key=gap(q).get)
            if side in bare or any(q[0] < r[2] + 0.3 and r[0] - 0.3 < q[2] and q[1] < r[3] + 0.3 and r[1] - 0.3 < q[3] for r, _ in rows) or lower and self._within(q):
                continue
            keep.append(q)
        self.annex = keep
        for r, p in rows:
            self.part_at[len(self.annex)] = p
            self.annex.append(r)

    def _within(self, q):
        """The annex lies in the main body now, or in the place of a lower part."""
        return q[0] > -0.05 and q[1] > -0.05 and q[2] < self.L + 0.05 and q[3] < self.W + 0.05

    def _annex_top(self, i, depth):
        """The height of the roof of an annex at the wall of the house."""
        p = self.part_at.get(i)
        return (p['h'] + 0.36 * depth if p['roof']['shape'] != 'flat' else p['h'] + 0.3) if p else 2.45 + ROOF_T + 0.2 * depth

    def _part_limit(self, side, lo, hi):
        """How high a roof may come at the wall of the house between lo and hi: under the eave, or under the slopes of the end wall."""
        sd = Side(side, self.rect)
        if self.spec['roof']['shape'] == 'flat' or not self.planes:
            return self.eave - 0.2
        prof = min(self._under(self.planes, *sd.P(min(max(a, sd.lo), sd.hi), 0, 0)[:2]) for a in (lo, hi))
        return prof - 0.10 - (EAVE_OUT * self.slope_of(side) + 0.3 if side in self.main_planes else 0.0)

    def _part(self, i, rect, c, p):
        """An annex with the walls, the roof and the openings of the photo. c: its side against the house."""
        side = OTHER[c]
        u0, v0, u1, v1 = rect
        face = Side(side, rect)
        depth = (u1 - u0) if c in ('left', 'right') else (v1 - v0)
        wide = face.len
        lim = self._part_limit(side, face.lo, face.hi)
        shape, along = p['roof']['shape'], p['roof']['ridge'] == 'along'
        over = None
        slopes = lambda y, t: {'street': (y - t * v0, 0, t), 'back': (y + t * v1, 0, -t), 'left': (y - t * u0, t, 0), 'right': (y + t * u1, -t, 0)}
        ends = ('left', 'right') if side in ('street', 'back') else ('street', 'back')         # its two walls that run away from the house
        eaves = {side}
        if shape in ('shed', 'flat'):
            least = 0.03 if shape == 'flat' else 0.08
            ye = max(1.7, min(p['h'], lim - least * depth))
            t = least if shape == 'flat' else min(0.36, max(least, (lim - ye) / depth))
            planes = [slopes(ye, t)[side]]
        elif shape == 'gable' and along:
            t = min(0.85, max(0.35, self.pitch))
            ye = max(1.7, min(p['h'], lim - EAVE_OUT * t))
            S = slopes(ye, t)
            planes, eaves = [S[side], S[c]], {side, c}
        else:
            t = min(0.95, max(0.35, self.pitch))
            top = self.eave + self.slope_of(side) * self.run_of(side) if self.planes else self.eave
            ye = max(1.7, min(p['h'], self.eave))
            if side in self.main_planes and ye + t * wide / 2 > lim and self.pitch > 0.2:
                t = min(t, (top - 0.25 - ye) / (wide / 2))          # a cross gable: its ridge runs into the slope of the house
                over = self.main_planes[side] if ye + t * wide / 2 > self.eave + ROOF_T else None
            if over is None:
                if side in self.main_planes or not self.planes:
                    ye = min(ye, lim - 0.2 * wide / 2)
                    t = min(t, max(0.2, (lim - ye) / (wide / 2)))
                else:                                               # before the end wall: its ridge and its eaves stay under the slopes there
                    sd = Side(side, self.rect)
                    room = lambda a: self._under(self.planes, *sd.P(min(max(a, sd.lo), sd.hi), 0, 0)[:2]) - 0.12
                    ye = min(ye, room(face.lo), room(face.hi))
                    t = min(t, max(0.12, min((room(a) - ye) / max(1e-6, min(a - face.lo, face.hi - a)) for a in np.linspace(face.lo, face.hi, 9)[1:-1])))
            S = slopes(ye, t)
            planes, eaves = [S[n] for n in ends], set(ends)
            if shape == 'hip':
                planes.append(S[side])
                eaves.add(side)
        mat = cover(p['wall']) if p['wall'] else self.wall_mat
        out = {n: 0.30 for n in SIDES}
        # beside the house its end walls and its roof stay out of the planes of the walls there
        mr, k = self.rect, 0 if Side(c, rect).along_u else 1
        stubs = [(c, a, b) for a, b in ((rect[k], min(mr[k] + 0.01, rect[k + 2])), (max(mr[k + 2] - 0.01, rect[k]), rect[k + 2])) if b - a > 0.02]
        out[c] = 0.02 if stubs else -0.01
        roof = dict(shape=shape, planes=planes, out=out, over=over, side=c, reach=(ye + t * wide / 2 - self.eave) / max(self.slope_of(side), 0.2) + 0.4 if over else 0.0)
        if p['open']:
            self._open_part(rect, side, planes, roof)
            return
        prof = lambda sd, a: self._under(planes, *sd.P(a, 0, 0)[:2])
        holes, busy, attic = [], [], []
        d = p['door']
        end = p['face'] == 'street' and c in ('left', 'right')
        if end:                                             # its openings look to the street
            face, side = Side('street', rect), 'street'
            wide = face.len
        if d:
            w = min(2.5 if d['style'] == 'gate' else 0.95, wide - 0.4)
            a = min(max(face.at(d['u']), face.lo + w / 2 + 0.2), face.hi - w / 2 - 0.2)
            busy.append((a - w / 2 - 0.2, a + w / 2 + 0.2))
        for q in sorted(p['win'], key=lambda q: (q['floor'], q['u'])):
            w = min(q['w'], wide - 0.9)
            a = min(max(face.at(q['u']), face.lo + w / 2 + 0.4), face.hi - w / 2 - 0.4)
            y0 = q['floor'] * self.sh + q['sill']
            if y0 > ye - 0.05:                                  # in the gable, over the wall
                attic.append((side, a, q))
                continue
            y1 = min(y0 + q['h'], min(prof(face, a - w / 2), prof(face, a + w / 2)) - 0.18)
            if w < 0.4 or y1 - y0 < 0.35 or any(a - w / 2 < b1 and b0 < a + w / 2 for b0, b1 in busy) and q['floor'] == 0 or \
                    any(h['a0'] < a + w / 2 + 0.3 and a - w / 2 - 0.3 < h['a1'] and h['y0'] < y1 + 0.2 and y0 - 0.2 < h['y1'] for h in holes):
                self.notes.append(f'part on {side}: a window dropped')
                continue
            holes.append(dict(side=side, a0=a - w / 2, a1=a + w / 2, y0=y0, y1=y1, kind='win', type=q['type'] if q['type'] not in ('attic', 'balcony_door') else 'one_sash', room=self.pseudo_room(), floor=q['floor']))
        front = Side('street', rect)
        if c in ('left', 'right') and not end and front.len > 1.8 and not self._near_other(rect, i, front, (front.lo + front.hi) / 2):       # nobody said what its end to the street is like
            m = (front.lo + front.hi) / 2
            holes.append(dict(side='street', a0=m - 0.45, a1=m + 0.45, y0=0.95, y1=min(1.95, prof(front, m) - 0.2), kind='win', type='small_panes', room=self.pseudo_room(), floor=0))
        self._shell(rect, holes, attic, top=ye, roof=roof, plinth_out=PLINTH_OUT - 0.012 * (i % 3 + 1), skip=(c,), mat=mat, foot=PLINTH_TOP - 0.03 * (i + 1), stubs=stubs)
        if d:
            top = min(prof(face, a + e * w / 2) for e in (-1, 1)) - 0.2
            self._face_door(face, a, w, top, d['style'], d['colour'], low=PLINTH_TOP - 0.03 * (i + 1))

    def _open_part(self, rect, side, planes, roof):
        """A roof on posts before a facade."""
        rs = self.spec['roof']
        self._part_roof(rect, planes, A('ex_roof_' + (rs['mat'] if rs['mat'] != 'felt' else 'metal'), rs['colour']), roof)
        g, sd = self.geo['solid'], Side(side, rect)
        n = max(1, math.ceil((sd.len - 0.4) / 3.2))
        y = min(self._under(planes, *sd.P(a, 0.09, 0)[:2]) for a in (sd.lo + 0.2, sd.hi - 0.2)) - 0.02
        for q in range(n + 1):
            a = sd.lo + 0.2 + (sd.len - 0.4) * q / n
            yg = self.ground_at(*sd.P(a, 0.09, 0)[:2]) - 0.4
            sd.box(g, a - 0.06, a + 0.06, 0.03, 0.15, yg, y - 0.14, self.trim, skip=('-z', '+z'))
        sd.box(g, sd.lo + 0.05, sd.hi - 0.05, 0.04, 0.14, y - 0.14, y, self.trim)

    def _part_roof(self, rect, planes, mat, roof):
        o = roof['out']
        u0, v0, u1, v1 = rect
        ring = lambda e: [(u0 - e['left'], v0 - e['street']), (u1 + e['right'], v0 - e['street']), (u1 + e['right'], v1 + e['back']), (u0 - e['left'], v1 + e['back'])]
        edge = {'street': 0, 'right': 1, 'back': 2, 'left': 3}[roof['side']]
        if not roof.get('over'):
            self._roof_pieces(ring(o), planes, mat)
            return
        c, line = roof['side'], Side(OTHER[roof['side']], self.rect).line          # the wall of the house
        inw = Side(OTHER[c], self.rect).inw
        gap = {'left': u0 - line, 'right': line - u1, 'street': v0 - line, 'back': line - v1}[c]
        # before the wall the whole roof, behind it what stands over the slope of the house
        self._roof_pieces(ring({**o, c: gap}), planes, mat, bare={edge})
        R = ring({**o, c: gap + roof['reach']})
        k = 0 if c in ('left', 'right') else 1
        lo, hi = sorted((line, line + inw * roof['reach']))
        R = [tuple(min(max(q[m], lo), hi) if m == k else q[m] for m in (0, 1)) for q in R]
        self._roof_pieces(R, planes, mat, over=roof['over'], bare={0, 1, 2, 3})

    # ---- doors that nobody opens
    def _face_door(self, sd, a, w, top, style, colour, low=PLINTH_TOP):
        """Leaves on the face of a wall down to the ground: a garage gate, the door of an annex."""
        d = self.geo['deco']
        gate = style == 'gate'
        yb = max(self.ground_at(*sd.P(a + e * w / 2, -0.15, 0)[:2]) for e in (-1, 0, 1)) + 0.03
        yt = min(yb + (2.2 if gate else 2.0), top)
        if yt - yb < 1.3:
            self.notes.append(f'door on {sd.name} dropped: no room under the roof')
            return False
        face, out = A(LEAF[style], colour), PLINTH_OUT + 0.035
        for a0, a1 in ((a - w / 2, a - 0.006), (a + 0.006, a + w / 2)) if gate else ((a - w / 2, a + w / 2),):
            sd.box(d, a0, a1, -out, 0, yb, yt, face, skip=('in',))
            for y in (yb + 0.24, yt - 0.36):
                sd.box(d, a0 + 0.05, a1 - 0.05, -out - 0.018, -out, y, y + 0.10, face, skip=('in',))
        sd.box(d, a - w / 2 - 0.09, a + w / 2 + 0.09, -out - 0.008, 0, yt + 0.012, yt + 0.11, self.trim, skip=('in',))
        sd.box(d, a + (0.10 if gate else w / 2 - 0.16), a + (0.14 if gate else w / 2 - 0.12), -out - 0.045, -out, yb + 0.92, yb + 1.06, A('ex_metal', '#3a3733'), skip=('in',))
        return True

    def _stair_door(self, sd, u, colour, spots):
        """A door on the upper floor with a steel stair along the wall."""
        d, g = self.geo['deco'], self.geo['solid']
        y = self.sh if self.storeys > 1 else self.eave
        steel = A('ex_metal', '#5f6668')
        head = lambda a: self._under(self.planes, *sd.P(a, 0, 0)[:2]) - 0.15 if self.planes and sd.name not in self.main_planes else self.eave - 0.12
        best = None
        for a in np.arange(sd.lo + 0.75, sd.hi - 0.75 + 1e-6, 0.1):
            ht = min(1.95, min(head(a - 0.5), head(a + 0.5)) - y)
            if ht < 1.6 or any(a + 0.55 > q[0] and a - 0.55 < q[1] and y + ht > q[2] and y - 0.2 < q[3] for q in spots[sd.name]):
                continue
            if best is None or abs(a - sd.at(u)) < abs(best[0] - sd.at(u)):
                best = (float(a), ht)
        if best is None:
            self.notes.append(f'stair door on {sd.name} dropped: no room')
            return
        a, ht = best
        dep = 1.0
        steps = lambda s: [self.ground_at(*sd.P(a + s * q, -dep / 2 - 0.1, 0)[:2]) for q in np.linspace(0.6, 0.6 + 0.9 * y, 7)]
        near = 1 if sd.hi - a < a - sd.lo else -1                  # to the nearer end of the wall, the foot may stand a step beyond it
        s = near if (sd.hi - a if near > 0 else a - sd.lo) > 0.9 * y - 0.8 else -near
        for s in (s, -s):
            ends = sorted((a + s * 0.6, a + s * (0.6 + 0.9 * (y - min(steps(s))))))
            if not self._covered(sd, max(sd.lo, ends[0]), min(sd.hi, ends[1]), deep=dep + 0.2) and not any(q[0] < ends[1] and ends[0] < q[1] for q in self._door_ways(sd)):
                break
        else:
            self.notes.append(f'stair door on {sd.name} dropped: no room for the stair')
            return
        # the door
        for p, q, e0, z0, z1, m in ((a - 0.43, a + 0.43, 0.045, y + 0.02, y + ht - 0.07, A('ex_boards_v', colour)),
                                    (a - 0.50, a - 0.43, 0.06, y + 0.02, y + ht, self.trim), (a + 0.43, a + 0.50, 0.06, y + 0.02, y + ht, self.trim), (a - 0.43, a + 0.43, 0.06, y + ht - 0.07, y + ht, self.trim)):
            sd.box(d, p, q, -e0, 0, z0, z1, m, skip=('in',))
        # the landing on two brackets and its posts, the flight, the rail
        g.keep = 1
        sd.box(g, a - 0.6, a + 0.6, -dep, -0.004, y - 0.07, y - 0.01, steel)
        yg = min(steps(s))
        n = max(3, math.ceil((y - 0.01 - yg) / 0.21))
        run, rise = 0.9 * (y - yg) / n, (y - 0.01 - yg) / n
        for q in range(1, n):
            c = a + s * (0.6 + run * (q - 0.5))
            sd.box(g, c - run / 2 - 0.02, c + run / 2 + 0.02, -dep + 0.07, -0.12, y - 0.045 - rise * q, y - 0.01 - rise * q, steel)
        g.keep = 0
        foot = a + s * (0.6 + run * n)
        P = lambda x, e, z: sd.P(x, -e, z)
        for e in (0.085, dep - 0.035):
            k16.beam(d, P(a + s * 0.61, e, y - 0.125), P(foot, e, yg - 0.15), 0.05, 0.14, steel)
        for x in (a - 0.55, a + 0.55):
            k16.beam(d, P(x, dep - 0.055, y - 0.075), P(x, dep - 0.055, self.ground_at(*P(x, dep, 0)[:2]) - 0.3), 0.06, 0.06, steel)
            k16.beam(d, P(x, dep - 0.05, y - 0.015), P(x, dep - 0.05, y + 0.965), 0.032, 0.032, steel)
        k16.beam(d, P(a - 0.575, dep - 0.05, y + 0.99), P(a + 0.575, dep - 0.05, y + 0.99), 0.042, 0.042, steel)
        k16.beam(d, P(a + s * 0.58, dep - 0.033, y + 0.98), P(foot, dep - 0.033, yg + 0.95), 0.034, 0.034, steel)
        for q in (0.35, 0.7, 1.0):
            x = a + s * (0.6 + run * n * q)
            z = y + (yg - y) * q
            k16.beam(d, P(x, dep - 0.046, z - 0.04), P(x, dep - 0.046, z + 0.945), 0.020, 0.020, steel)
        x = a - s * 0.55
        k16.beam(d, P(x, dep - 0.05, y + 0.99), P(x, -0.02, y + 0.99), 0.03, 0.03, steel)
        spots[sd.name].append((a - 0.7, a + 0.7, y - 0.2, y + ht + 0.2))
        spots[sd.name].append((min(a - 0.7, foot), max(a + 0.7, foot), -3.0, y))
        self.porch.append(sd.b6(min(a - 0.65, foot - 0.1), max(a + 0.65, foot + 0.1), -dep - 0.1, 0, 0, 1))

    def _door_ways(self, sd):
        """The stretches of a facade where the way to a street door begins."""
        return [(h['a0'] - 0.4, h['a1'] + 0.4) for h in self.holes if h['kind'] == 'door' and h['side'] == sd.name]

    def _skylight(self, sd, u):
        """A window in the slope over a facade."""
        T, span = self.slope_of(sd.name), self.run_of(sd.name)
        if sd.name not in self.main_planes or T < 0.25:
            self.notes.append(f'skylight on {sd.name} dropped: no slope')
            return
        a = min(max(sd.at(u), sd.lo + 0.7), sd.hi - 0.7)
        k = 1 / math.hypot(1, T)
        q0 = 0.42 * span
        q1 = min(q0 + 1.15 * k, span - 0.35)
        if q1 - q0 < 0.4 or any(e[0] - 0.5 < p[0] < e[1] + 0.5 and e[2] - 0.5 < p[1] < e[3] + 0.5 for e in self.chim for p in [sd.P(a, (q0 + q1) / 2, 0)]) or \
                any(s == sd.name and x0 - 0.5 < a < x1 + 0.5 for s, x0, x1 in [*self.dormers, *((b['side'], b['a0'], b['a1']) for b in self.bays)]) or any(abs(a - x) < 1.0 for n, x in self._lights if n == sd.name):
            self.notes.append(f'skylight on {sd.name} dropped: no free place')
            return
        self._lights.append((sd.name, a))
        y = lambda q, z: self.eave + ROOF_T + T * q + z
        P = lambda x, q, z: sd.P(x, q, y(q, z))
        d = self.geo['deco']
        b, frame, pane = 0.07, A('ex_metal', '#4a4540'), A('ex_metal', '#1c2428')
        for x0, x1, r0, r1, z, m in ((a - 0.39, a + 0.39, q0, q1, 0.070, frame), (a - 0.39 + b, a + 0.39 - b, q0 + b * k, q1 - b * k, 0.085, pane)):
            low = -0.02 if m is frame else 0.05
            k16.hexa(d, [P(x0, r0, low), P(x1, r0, low), P(x1, r1, low), P(x0, r1, low), P(x0, r0, z), P(x1, r0, z), P(x1, r1, z), P(x0, r1, z)], lambda key, fc, nh, m=m: m)

    _lights = ()

    def _gable_dormer(self, sd, a0, a1, mat):
        """A dormer with a gable of its own over the wall of the facade: its ridge runs into the slope of the house."""
        g = self.geo['solid']
        T, span = self.slope_of(sd.name), self.run_of(sd.name)
        w, a = a1 - a0, (a0 + a1) / 2
        room = span * T - 0.3                               # the ridge stays under that of the house
        t = min(0.95, max(0.45, T), max(0.3, (room - 0.9) / (w / 2)))
        side = min(1.7, room - t * w / 2)                   # the height of its side walls over the eave
        if side < 0.35:
            self.notes.append(f'dormer on {sd.name} dropped: the roof is too low')
            return None
        ye = self.eave + side
        lo, hi = sd.P(a0, 0, 0)[:2], sd.P(a1, 0, 0)[:2]
        m = 0 if sd.along_u else 1
        s0, s1 = min(lo[m], hi[m]), max(lo[m], hi[m])
        planes = [((ye - t * s0, t, 0), (ye + t * s1, -t, 0)), ((ye - t * s0, 0, t), (ye + t * s1, 0, -t))][m]
        main = self.main_planes[sd.name]
        y0 = self.eave + 0.02
        top = lambda x: self._under(planes, *sd.P(x, 0, 0)[:2]) + 0.02
        g.poly([sd.P(a0, 0, y0), sd.P(a1, 0, y0), sd.P(a1, 0, top(a1)), sd.P(a, 0, top(a)), sd.P(a0, 0, top(a0))], mat, sd.n)
        for x, n in ((a0, -1), (a1, 1)):                    # the side walls down to the slope of the house
            dq = (side + 0.02) / T
            g.poly([sd.P(x, 0, y0), sd.P(x, dq, self.eave + T * dq), sd.P(x, 0, top(x))], mat, (n, 0, 0) if sd.along_u else (0, n, 0))
        rs = self.spec['roof']
        cm = A('ex_roof_' + (rs['mat'] if rs['mat'] != 'felt' else 'metal'), rs['colour'])
        e, reach = 0.28, (side + t * w / 2) / T + 0.4
        q = lambda x, z: sd.P(x, z, 0)[:2]
        ring = lambda z0, z1: [q(a0 - e, z0), q(a1 + e, z0), q(a1 + e, z1), q(a0 - e, z1)] if (sd.inw > 0) == sd.along_u else [q(a1 + e, z0), q(a0 - e, z0), q(a0 - e, z1), q(a1 + e, z1)]
        self._roof_pieces(ring(-e, 0.0), planes, cm, bare={2})
        self._roof_pieces(ring(0.0, reach), planes, cm, over=(main[0] + ROOF_T, main[1], main[2]), bare={0, 1, 2, 3})
        for x, n in ((a0, 1), (a1, -1)):                    # the ends of the eave of the house on both sides
            y = lambda z: self.eave + T * z
            g.poly([sd.P(x, -EAVE_OUT, y(-EAVE_OUT)), sd.P(x, 0, y(0)), sd.P(x, 0, y(0) + ROOF_T), sd.P(x, -EAVE_OUT, y(-EAVE_OUT) + ROOF_T)],
                   A('ex_trim', '#8a8274' if not self.wood else self.spec['frame_colour']), (n, 0, 0) if sd.along_u else (0, n, 0))
        return self.eave + 0.4, lambda x0, x1: min(top(x0), top(x1)) - 0.25
