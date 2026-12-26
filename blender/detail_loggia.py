"""Loggias of a house: an open room of an upper floor (`balcony` with `inside` in the spec).

The strip behind the facade is taken from the room there and becomes a room of its own: a partition with a door, a lamp, a
switch, and an opening in the outer wall without a window, with a parapet, bars or boards, straight or with arches. Where the plan has a stair, a
bath or a narrow hall there, the loggia stands before the wall like a balcony (`_arcade`): piers, parapet, arches, a cover."""
import math

import detail_plans as plans
import detail_tex as tex
import numpy as np
from detail_geo import DGeo, Side, k16, union

A = tex.alias
DEEP, WALL, LEFT = 1.15, 0.12, 2.3      # depth of the strip, its partition, the least depth of the room behind it


class Loggia:
    loggia, recessed = {}, ()

    def _loggia_doors(self, sd, fc):
        """The windows of a facade, with one in the middle of each loggia (it becomes its door)."""
        win = fc['win']
        for q in fc['balcony']:
            at = sd.at(q['u'])
            if q.get('inside') and not any(w['floor'] == q['floor'] and abs(sd.at(w['u']) - at) < 0.8 for w in win):
                win = [w for w in win if w['floor'] != q['floor'] or abs(sd.at(w['u']) - at) > 0.85 + w['w'] / 2 + 0.3]
                win = [*win, dict(u=q['u'], floor=q['floor'], w=1.3, h=1.4, sill=0.85, type='two_sash')]
        return win

    def _loggias(self):
        """Change the plan: the strip, its wall and its door; the windows of the room in this facade go."""
        self.loggia, self.recessed = {}, []
        if not self.plan or self.kind != 'house':
            return
        for fc in self.spec['facades']:
            for q in fc['balcony']:
                if not q.get('inside'):
                    continue
                fl = next((f for f in self.plan.floors if f.level == q['floor']), None)
                if fl and fl.level and self._loggia_room(Side(fc['side'], self.rect), fl, q):
                    self.recessed.append(q)

    def _loggia_room(self, sd, fl, q):
        at, side = sd.at(q['u']), sd.name
        k = 1 if sd.along_u else 0                                          # the axis into the house
        face = sd.line + sd.inw * self.t
        span = lambda r: (r.u0, r.u1) if sd.along_u else (r.v0, r.v1)
        deep = lambda r: (r.v0, r.v1) if sd.along_u else (r.u0, r.u1)
        i = next((i for i, r in enumerate(fl.rooms) if abs(deep(r)[0 if sd.inw > 0 else 1] - face) < 0.03 and span(r)[0] < at < span(r)[1]), None)
        if i is None or fl.rooms[i].kind in ('bath', 'stair', 'loggia'):
            return False
        r = fl.rooms[i]
        lo, hi = span(r)
        size = deep(r)[1] - deep(r)[0]
        dep = min(DEEP, size - WALL - LEFT)
        if dep < 0.85 or hi - lo < 1.7:
            return False
        a, b = face + sd.inw * dep, face + sd.inw * (dep + WALL)            # the faces of the partition
        reach = lambda x: (x - face) * sd.inw                               # how deep a thing lies in the room
        box = (min(face, b), max(face, b))
        for d in fl.doors:                                                  # a door of the room in the strip
            if i in (d.room_a, d.room_b):
                p = [d.span[0], d.span[1]] if (d.axis == 'u') != sd.along_u else [d.v if sd.along_u else d.u]
                if min(reach(x) for x in p) < dep + WALL + 0.12:
                    return False
        for s in [*fl.stairs, *(s for f in self.plan.floors if f.level == fl.level - 1 for s in f.stairs)]:
            for c in ((s.u0, s.v0, s.u1, s.v1), s.opening):
                if c[1 - k] < hi and lo < c[3 - k] and c[k] < box[1] + 0.6 and box[0] - 0.6 < c[k + 2]:
                    return False
        # the windows: those of this facade give way, those at its ends when the partition would meet them
        for ws in (fl.windows, self.plan.windows):
            ws[:] = [w for w in ws if not (w.floor == fl.level and w.room == i and (w.side == side or self._cross(w, reach, dep)))]
        new = len(fl.rooms)
        cut = lambda x0, x1: dict(u0=lo, v0=x0, u1=hi, v1=x1) if sd.along_u else dict(u0=x0, v0=lo, u1=x1, v1=hi)
        fl.rooms.append(plans.Room('Лоджия', 'loggia', flat=r.flat, chunk=r.chunk, **cut(min(face, a), max(face, a))))
        far = deep(r)[1 if sd.inw > 0 else 0]
        for n, v in cut(min(b, far), max(b, far)).items():
            setattr(r, n, v)
        # the door at the end that is farther from the bed and the window side doors: beside the end of the wall
        w, h = 0.8, 2.0
        c0 = lo + 0.25 if hi - lo < 2.6 else min(max(at - w / 2, lo + 0.3), hi - w - 0.3)
        fl.walls.append(plans.Wall(holes=[(c0, c0 + w, h)], axis='u' if sd.along_u else 'v', chunk=r.chunk, **cut(min(a, b), max(a, b))))
        mid = (a + b) / 2
        fl.doors.append(plans.Door(fl.level, *((c0, mid) if sd.along_u else (mid, c0)), 'u' if sd.along_u else 'v', w, h, i, new, -sd.inw, 1, 'inner', r.chunk))
        for row in self.plan.chunks:
            if row[0] == r.chunk and (fl.level, i) in row[2]:
                row[2].append((fl.level, new))
        # the opening
        wide = min(q.get('w') or hi - lo, hi - lo - 0.24)
        m = min(max(at, lo + 0.12 + wide / 2), hi - 0.12 - wide / 2)
        rail = q.get('rail', 'sheet')
        sill = 0.92 if rail == 'sheet' else 0.05
        win = plans.PWin(side, fl.level, round(m - wide / 2, 3), round(m + wide / 2, 3), sill, 2.28 - sill, new, len(self.types))
        self.types.append('loggia')
        self.loggia[(side, fl.level, win.a0)] = (q.get('arches') or 0, rail)
        fl.windows.append(win)
        if self.plan.windows is not fl.windows:
            self.plan.windows.append(win)
        return True

    @staticmethod
    def _cross(w, reach, dep):
        """A window in an end wall of the strip that reaches into it."""
        return min(reach(w.a0), reach(w.a1)) < dep + WALL + 0.12

    def _loggia(self, sd, h):
        """The opening: its arches, its rail and the dark plane that stands there until the rooms are loaded."""
        a0, a1, y0, y1, t = h['a0'], h['a1'], h['y0'], h['y1'], self.t
        n, rail = self.loggia[(h['side'], h['floor'], a0)]
        g, d = self.geo['solid'], self.geo['deco']
        g.part = d.part = 0
        if n:
            self._arches(sd, a0, a1, y1, n, 0.0, t, y0)
        if rail != 'sheet':
            y = y0 - 0.05
            m = A('ex_metal', '#4c5154') if rail == 'bars' else A('ex_boards_v', '#7d6a50')
            wide, gap = (0.018, 0.13) if rail == 'bars' else (0.09, 0.12)
            k = max(3, round((a1 - a0) / gap))
            bx = [(*sd.b6(c - wide / 2, c + wide / 2, 0.10, 0.118, y0 + 0.06, y + 0.98), m) for c in np.linspace(a0, a1, k + 1)[1:-1]]
            bx += [(*sd.b6(a0, a1, 0.085, 0.133, *z), m) for z in ((y + 0.98, y + 1.03), (y0 + 0.02, y0 + 0.06))]
            union(d, bx, [sd.b6(a0 - 1, a0, 0, t, y, y + 2), sd.b6(a1, a1 + 1, 0, t, y, y + 2)])
            k16.box(self.geo.setdefault('col', DGeo()), *sd.b6(a0, a1, 0.085, 0.133, y0, y + 1.03), 'dt_ex_metal')
        g = self.geo['blind']
        g.part = h['room']
        sd.quad(g, a0, a1, t - 0.02, y0, y1, A('blind', '#5f5a50'))

    def _arches(self, sd, a0, a1, y1, n, front, back, y0, pier=0.26):
        """The wall over n arches between a0 and a1 under the height y1, from the depth `front` to `back`, and the piers between them."""
        g, mat = self.geo['solid'], self.wall_mat
        along = (1, 0) if sd.along_u else (0, 1)
        pier = pier if n > 1 else 0.0
        w = (a1 - a0 - pier * (n - 1)) / n
        up = min(w / 2, 0.55)
        for j in range(n):
            b0 = a0 + j * (w + pier)
            P = [(b0 + w / 2 + float(s) * w / 2, y1 - 0.05 - up + up * math.sqrt(max(0.0, 1 - s * s))) for s in np.sin(np.linspace(-math.pi / 2, math.pi / 2, 11))]
            for (p, py), (q, qy) in zip(P, P[1:]):
                for dep, nrm in ((front, sd.n), (back, tuple(-v for v in sd.n))):
                    g.poly([sd.P(p, dep, py), sd.P(q, dep, qy), sd.P(q, dep, y1), sd.P(p, dep, y1)], mat, nrm)
                e, ln = (qy - py, p - q), math.hypot(qy - py, q - p)        # the normal under the curve
                g.poly([sd.P(p, front, py), sd.P(q, front, qy), sd.P(q, back, qy), sd.P(p, back, py)], mat, tuple(v * e[0] / ln for v in along) + (e[1] / ln,))
            if j:
                sd.box(g, b0 - pier, b0, front, back, y0, y1, mat, skip=('-z', '+z'))

    def _arcade(self, sd, h, fl, say):
        """A loggia before the wall."""
        g, d = self.geo['solid'], self.geo['deco']
        g.part = d.part = 0
        dep, t, y = 1.05, 0.16, fl * self.sh - 0.03
        at, wide = sd.at(say['u']), min(say.get('w') or 3.6, sd.len - 0.16)
        at = min(max(at, sd.lo + 0.08 + wide / 2), sd.hi - 0.08 - wide / 2)
        a0, a1 = round(min(at - wide / 2, h['a0'] - 0.3), 3), round(max(at + wide / 2, h['a1'] + 0.3), 3)
        a0, a1 = max(a0, sd.lo + 0.08), min(a1, sd.hi - 0.08)
        lid = y + 2.46
        if self.planes and sd.name in self.main_planes:                     # under the eave
            lid = min(lid, self.eave - 0.42 * self.slope_of(sd.name) - 0.16)
        elif self.planes:                                                   # its cover ends under the slopes of the gable
            lid = min([lid] + [self._under(self.planes, *sd.P(a, 0, 0)[:2]) - 0.32 for a in (a0 - 0.1, a1 + 0.1)])
        if lid < y + 1.75 or self._covered(sd, a0, a1, y, deep=dep + 0.3):
            return False
        n, rail, mat = say.get('arches') or 0, say.get('rail', 'sheet'), self.wall_mat
        low = lid - 0.22                                                    # the under side of the beams
        c, front = 0.24, -dep
        bx = [(*sd.b6(a0, a1, front, 0, y - 0.16, y), A('ex_concrete', '#a5a29a'))]
        for p in (a0, a1 - c):
            bx.append((*sd.b6(p, p + c, front, front + c, y, lid), mat))    # the corners
        bx.append((*sd.b6(a0 + c, a1 - c, front + 0.01, front + t, low, lid), mat))
        for p, q in ((a0 + 0.01, a0 + t), (a1 - t, a1 - 0.01)):
            bx.append((*sd.b6(p, q, front + c, 0, low, lid), mat))
        bx.append((*sd.b6(a0 - 0.1, a1 + 0.1, front - 0.1, 0, lid, lid + 0.07), A('ex_roof_metal', self.spec['roof']['colour'])))
        if rail == 'sheet':
            bx.append((*sd.b6(a0 + c, a1 - c, front + 0.01, front + t, y, y + 0.95), mat))
            for p, q in ((a0 + 0.01, a0 + t), (a1 - t, a1 - 0.01)):
                bx.append((*sd.b6(p, q, front + c, 0, y, y + 0.95), mat))
        # its feet, where no door and no gate is under them
        ways = [(q['a0'] - 0.35, q['a1'] + 0.35) for q in self.holes if q['side'] == sd.name and q['kind'] == 'door' or q['side'] == sd.name and q['y0'] < y - 0.3]
        ways += [(sd.at(f['u']) - (f.get('w') or 2.4) / 2 - 0.15, sd.at(f['u']) + (f.get('w') or 2.4) / 2 + 0.15) for f in self.spec['features'] if f['kind'] == 'gate' and f['side'] == sd.name]
        for p in (a0, a1 - c):
            if not any(p < q1 and q0 < p + c for q0, q1 in ways):
                foot = self.ground_at(*sd.P(p + c / 2, front + c / 2, 0)[:2]) - 0.4
                bx.append((*sd.b6(p + 0.01, p + c - 0.01, front + 0.01, front + c - 0.01, foot, y - 0.16), mat))
        union(g, bx, [sd.b6(sd.lo - 1, sd.hi + 1, 0, 1, y - 9, y + 9)])
        if n:
            self._arches(sd, a0 + c, a1 - c, low, n, front + 0.01, front + t, y + 0.95 if rail == 'sheet' else y)
        elif wide > 4.2:                                                    # a long opening has a post in the middle
            m = (a0 + a1) / 2
            sd.box(g, m - 0.08, m + 0.08, front + 0.02, front + t - 0.01, y + 0.95 if rail == 'sheet' else y, low, mat, skip=('-z', '+z'))
        if rail != 'sheet':
            m = A('ex_metal', '#4c5154') if rail == 'bars' else A('ex_boards_v', '#7d6a50')
            w, gap = (0.018, 0.13) if rail == 'bars' else (0.09, 0.12)
            e0, e1 = front + 0.05, front + 0.098
            rows = [(lambda s, q, *z: sd.b6(s, q, e0 + z[2], e1 - z[2], z[0], z[1]), a0 + c, a1 - c)]
            for p in (a0 + 0.05, a1 - 0.098):
                rows.append((lambda s, q, *z, p=p: sd.b6(p + z[2], p + 0.048 - z[2], s, q, z[0], z[1]), front + c, 0.0))
            for f, s0, s1 in rows:
                k = max(3, round((s1 - s0) / gap))
                b = [(*f(s - w / 2, s + w / 2, y + 0.10, y + 0.94, 0.012), m) for s in np.linspace(s0, s1, k + 1)[1:-1]]
                union(d, b + [(*f(s0, s1, z, z + 0.05, 0.0), m) for z in (y + 0.06, y + 0.93)], [sd.b6(a0, a0 + c, front, front + c, y, y + 2), sd.b6(a1 - c, a1, front, front + c, y, y + 2), sd.b6(sd.lo - 1, sd.hi + 1, 0, 1, y - 1, y + 3)])
                k16.box(self.geo.setdefault('col', DGeo()), *f(s0, s1, y, y + 0.98, 0.0), 'dt_ex_metal')
        return True
