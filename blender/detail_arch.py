"""The arched hangar (roof.shape `arch`): half a barrel of corrugated steel on a low concrete base, the metal store or depot
of a Soviet yard. `Arch` is a base class of `House` in build_detail.py; `build` there calls `_arch` in the place of the
walls, the roof and the plan.

Frame: x = along the axis (the long side of the footprint, whatever `roof.ridge` says), s = across it. The base stands on
the footprint; the vault springs from its top, `INSET` behind its face, as half an ellipse up to the height of the scan.
The steel is a body: the outer sheet, the inner sheet `SKIN` under it, ribs and purlins inside. The two ends are flat walls
of sheet or masonry with the openings of the spec; the gate stands in the end that has the door of the spec.

The hall has no walls inside, but it is a row of rooms of one length for the client: a room has one lamp there, and at the
line between two equal rooms both lamps give the same light, so no edge shows.
"""
import math
import random
from bisect import bisect_left

import detail_furn as furn
import detail_plans as plans
import detail_tex as tex
import numpy as np
from detail_geo import PLINTH_OUT, PLINTH_TOP, SIDES, TUCK, DGeo, Side, k16, union

A = tex.alias
h01 = furn.h01

BASE_H = 0.75               # the top of the concrete base above the floor
BASE_T = 0.35
INSET = 0.08                # the foot of the vault behind the face of the base
SKIN = 0.10
N = 16                      # flat strips of the vault
RIB = 0.16                  # how far the ribs stand into the hall
SHEET_T = 0.12              # an end wall of sheet
BAY = 9.0                   # the length of a part of the hall with one lamp
GATE = (4.4, 3.7)           # width and height of the gate
LIGHT_STRIPS = (3, N - 4)   # strips of the vault with a row of yellowed plastic sheets
MASONRY = ('brick_red', 'silicate', 'plaster', 'panel')


def normal(spec):
    """An arch is always one hall: the fields that follow from the shape."""
    if spec['roof']['shape'] != 'arch':
        return spec
    along = spec['length'] >= spec['width']
    return {**spec, 'kind': 'industrial', 'storeys': 1, 'attic': False, 'entrances': 1, 'nalichnik': False, 'bays': [],
            'features': [f for f in spec['features'] if f['kind'] == 'lean_to'], 'roof': {**spec['roof'], 'ridge': 'along' if along else 'across', 'chimneys': 0}}


class Arch:
    # ---- the measures
    def _arch_heights(self, above):
        """Called by `_heights`: `above` = the measured top above the floor, or None."""
        self.axis_u = self.L >= self.W
        self.X, self.S = (self.L, self.W) if self.axis_u else (self.W, self.L)
        top = above or 0.45 * self.S
        self.crown = min(max(top, 0.32 * self.S, BASE_H + 2.2), 0.68 * self.S)
        self.sh = self.eave = round(self.crown - SKIN, 3)
        self.ridge_along, self.pitch = self.axis_u, 0.0

    def _arch_curve(self, inside=0.0):
        """[(s, y, normal s, normal y)] of the vault from the low s to the high s, `inside` = under the outer sheet."""
        a, b, m = self.S / 2 - INSET - inside, self.crown - BASE_H - inside, self.S / 2
        out = []
        for i in range(N + 1):
            t = math.pi * i / N
            c, q = -math.cos(t), math.sin(t)
            n = (c / a, q / b)
            ln = math.hypot(*n)
            out.append((m + a * c, BASE_H + b * q, n[0] / ln, n[1] / ln))
        return out

    def _arch_edge(self, y):
        """How far the outer sheet is behind the long face of the footprint at the height y."""
        a, b = self.S / 2 - INSET, self.crown - BASE_H
        r = min(1.0, max(0.0, (y - BASE_H) / b))
        return INSET + a * (1 - math.sqrt(1 - r * r))

    def _q(self, x, s, y):
        return (x, s, y) if self.axis_u else (s, x, y)

    # ---- all of it
    def _arch(self, wins, doors):
        """The hangar: outside in `geo`, the hall in chunk 0."""
        s = self.spec
        self.ends = ('left', 'right') if self.axis_u else ('street', 'back')
        self.planes, self.chim, self.main_planes, self.dormers = None, [], {}, []
        masonry = s['wall']['mat'] in MASONRY
        te = self.t = 0.30 if masonry else SHEET_T
        self.wood = not masonry             # thin walls: the windows stand near the face
        self.roof_mat = A('ex_roof_metal', s['roof']['colour'])
        end_mat = self.wall_mat if masonry else A('ex_roof_metal', s['wall']['colour'])
        inner = self.X - 2 * te
        n = max(2, round(inner / BAY)) if self.enter else 0
        zones = [te + inner * i / n for i in range(n + 1)] if n else [te, self.X - te]
        gate = self._arch_gate(doors)
        near = n - 1 if gate['side'] in ('right', 'back') else 0           # the zone behind the gate
        rects = []
        for i, (x0, x1) in enumerate(zip(zones, zones[1:]) if n else ()):
            p, q = self._q(x0, BASE_T, 0), self._q(x1, self.S - BASE_T, 0)
            r = plans.Room('Ангар', 'workshop', p[0], p[1], q[0], q[1])
            rects.append(r)
            self.rooms.append(dict(name=r.name, kind=r.kind, c=0, level=0, room=r))
        if n:
            self.plan = plans.Plan([plans.Floor(0, rects, [], [], [], [])], [], 'ARCH')
            self.chunks[0] = {q: DGeo() for q in ('solid', 'deco', 'col')}
            gate['room'] = near
        self.holes = holes = [gate] + self._arch_windows(wins, gate, near, n)
        self._plinth(self.rect, PLINTH_OUT, (), PLINTH_TOP)
        self._arch_skin(self.geo['solid'], [0.0, self.X * 0.17, self.X * 0.83, self.X], 0.0)
        for name in SIDES:
            sd = Side(name, self.rect)
            hs = [h for h in holes if h['side'] == name]
            if name not in self.ends:
                sd.quad(self.geo['solid'], sd.lo, sd.hi, 0, PLINTH_TOP, BASE_H, A('ex_concrete', '#9b9890'))
                self._q_quad(self.geo['solid'], (0, self.X), (0, INSET) if sd.inw > 0 else (self.S - INSET, self.S), BASE_H, A('ex_concrete', '#9b9890'))
                continue
            acuts, ycuts = self._arch_end(self.geo['solid'], sd, 0.0, 0.0, PLINTH_TOP, (0, self.S), hs, A('ex_concrete', '#9b9890'), end_mat, True)
            for h in hs:
                self._reveal(sd, h, acuts, ycuts, end_mat)
                (self._window if h['kind'] == 'win' else self._arch_gate_leaves)(sd, h)
            self._arch_trim(sd)
        self._arch_ramp(gate)
        if n:
            self._arch_hall(zones, holes, gate, near, masonry)
        c = self._arch_curve()
        self.bodies.append((self.rect, [(self._q(0, p[2] + q[2], p[3] + q[3]), (p[2] + q[2]) * p[0] + (p[3] + q[3]) * p[1] - 0.04) for p, q in zip(c, c[1:])]))
        self._annexes()

    def _arch_gate(self, doors):
        """The opening of the gate: in the end with the door of the spec, else in the end nearest to the street."""
        d = next((d for d in doors if d[0] in self.ends), None)
        name = d[0] if d else self.ends[0]
        sd = Side(name, self.rect)
        w = min(GATE[0], self.S * 0.36)
        # the head stays 0.35 m under the sheet over both corners
        a = min(max(d[1] if d else sd.at(0.5), self.S * 0.5 - self.S * 0.12), self.S * 0.62)
        free = min(self._arch_top(a - w / 2), self._arch_top(a + w / 2)) - SKIN - 0.35
        return dict(side=name, a0=round(a - w / 2, 3), a1=round(a + w / 2, 3), y0=0.0, y1=round(min(GATE[1], free), 3), kind='door', door=None, style='gate', canopy=False, room=-1)

    def _arch_top(self, s):
        """The height of the outer sheet at s (the flat strips, not the ellipse)."""
        c = self._arch_curve()
        i = min(N - 1, max(0, bisect_left([p[0] for p in c], s) - 1))
        p, q = c[i], c[i + 1]
        return p[1] + (q[1] - p[1]) * (s - p[0]) / (q[0] - p[0])

    def _arch_windows(self, wins, gate, near, n):
        out = []
        for w, ty in wins:
            if w.side not in self.ends:
                continue
            y0, y1 = w.sill, w.sill + w.h
            y0 += max(0.0, BASE_H + 0.12 - y0)
            a0, a1 = w.a0, w.a1
            free = min(self._arch_top(a0), self._arch_top(a1)) - SKIN - 0.25 if a0 > INSET + SKIN + 0.3 and a1 < self.S - INSET - SKIN - 0.3 else 0
            y1 = min(y1, free)
            if y1 - y0 < 0.4 or (w.side == gate['side'] and a0 < gate['a1'] + 0.5 and a1 > gate['a0'] - 0.5):
                self.notes.append(f'window on {w.side} dropped: no place in the end of the arch')
                continue
            room = (0 if w.side in ('left', 'street') else n - 1) if n else self.pseudo_room()
            out.append(dict(side=w.side, a0=a0, a1=a1, y0=round(y0, 3), y1=round(y1, 3), kind='win', type=ty, room=room, floor=0))
        return out

    # ---- the parts
    def _q_quad(self, g, xs, ss, y, mat, up=1):
        g.poly([self._q(xs[0], ss[0], y), self._q(xs[1], ss[0], y), self._q(xs[1], ss[1], y), self._q(xs[0], ss[1], y)], mat, (0, 0, up))

    def _arch_skin(self, g, xs, inside, part=None):
        """The sheet over the whole length: the corrugation runs across the axis. `part(x)`: the room of a piece."""
        c = self._arch_curve(inside)
        sg = -1 if inside else 1
        tile = tex.MATS['ex_roof_metal'][0][0]
        arc = 0.0
        for i, (p, q) in enumerate(zip(c, c[1:])):
            ln = math.dist(p[:2], q[:2])
            for j, (x0, x1) in enumerate(zip(xs, xs[1:])):
                strip = i in LIGHT_STRIPS and self.X * 0.16 < (x0 + x1) / 2 < self.X * 0.84
                if inside:
                    mat = A('in_enamel', '#c9b98e' if strip else '#8d9698')
                    g.part = part((x0 + x1) / 2)
                else:
                    mat = A('ex_roof_metal', ('#969080', '#8c8374')[h01(self.bid, 'strip') < 0.5]) if strip else self.roof_mat
                nr = [self._q(0, sg * v[2], sg * v[3]) for v in (p, p, q, q)]
                g.poly([self._q(x0, *p[:2]), self._q(x1, *p[:2]), self._q(x1, *q[:2]), self._q(x0, *q[:2])], mat, nr[0],
                       uv=[(x0 / tile, arc / tile), (x1 / tile, arc / tile), (x1 / tile, (arc + ln) / tile), (x0 / tile, (arc + ln) / tile)], ln=nr)
            arc += ln
        g.part = 0

    def _arch_end(self, g, sd, d, inside, foot, low, holes, base_mat, mat, out):
        """One face of an end wall at the depth d: the base from `foot` (over the span `low`), the wall up to the curve.
        Returns its cuts."""
        c = self._arch_curve(inside)
        prof = dict((round(p[0], 6), p[1]) for p in c)
        lo, hi = c[0][0], c[-1][0]

        def top(a):
            k = round(a, 6)
            if k in prof:
                return prof[k]
            i = next(i for i in range(N) if c[i][0] <= a <= c[i + 1][0])
            return c[i][1] + (c[i + 1][1] - c[i][1]) * (a - c[i][0]) / (c[i + 1][0] - c[i][0])
        edges = {round(h[e], 4) for h in holes for e in ('a0', 'a1')}
        # a hole beside a corner of the curve takes its place: no needles
        acuts = sorted(edges | {p[0] for p in c} | set(low))
        ycuts = sorted({foot, BASE_H} | {round(h[e], 4) for h in holes for e in ('y0', 'y1')})
        open_ = lambda a, y: any(h['a0'] < a < h['a1'] and h['y0'] < y < h['y1'] for h in holes)
        for a0, a1 in zip(acuts, acuts[1:]):
            m = (a0 + a1) / 2
            if low[0] < m < low[1]:
                for y0, y1 in zip(ycuts, ycuts[1:]):
                    if y1 <= BASE_H + 1e-6 and not open_(m, (y0 + y1) / 2):
                        sd.quad(g, a0, a1, d, y0, y1, base_mat, out=out)
            if not lo < m < hi:
                continue
            p0, p1 = top(a0), top(a1)
            ys = [y for y in ycuts if BASE_H - 1e-6 <= y < min(p0, p1) - 0.02] or [BASE_H]
            for y0, y1 in zip(ys, ys[1:]):
                if not open_(m, (y0 + y1) / 2):
                    sd.quad(g, a0, a1, d, y0, y1, mat, out=out)
            # the piece under the curve, with the corners of its neighbours on its edges
            y = ys[-1]
            ring = [sd.P(a0, d, y), sd.P(a1, d, y)] + [sd.P(a1, d, v) for v in ycuts if y < v < p1 - 1e-6] + [sd.P(a1, d, p1), sd.P(a0, d, p0)] + \
                   [sd.P(a0, d, v) for v in reversed(ycuts) if y < v < p0 - 1e-6]
            ring = [p for i, p in enumerate(ring) if math.dist(p, ring[i - 1]) > 1e-6]
            sg = 1 if out else -1
            g.poly(ring, mat, tuple(sg * v for v in sd.n))
        return acuts, ycuts

    def _arch_trim(self, sd):
        """The steel strip that covers the edge of the vault on the end wall."""
        g, m, e = self.geo['deco'], A('ex_metal', '#7b8284'), 0.02
        o, i = self._arch_curve(), self._arch_curve(0.09)
        for (p, q), (r, s) in zip(zip(o, o[1:]), zip(i, i[1:])):
            g.poly([sd.P(p[0], -e, p[1]), sd.P(q[0], -e, q[1]), sd.P(s[0], -e, s[1]), sd.P(r[0], -e, r[1])], m, sd.n)
            for a, b, sg in ((p, q, 1), (r, s, -1)):
                nr = self._q(0, sg * a[2], sg * a[3])
                g.poly([sd.P(a[0], -e, a[1]), sd.P(b[0], -e, b[1]), sd.P(b[0], 0, b[1]), sd.P(a[0], 0, a[1])], m, nr)
        for p, r in ((o[0], i[0]), (o[-1], i[-1])):
            g.poly([sd.P(p[0], -e, p[1]), sd.P(r[0], -e, r[1]), sd.P(r[0], 0, r[1]), sd.P(p[0], 0, p[1])], m, (0, 0, -1))

    def _arch_gate_leaves(self, sd, h):
        """The steel frame, two leaves that open outward, the old sliding rail over them."""
        d = self.geo['deco']
        a0, a1, y1 = h['a0'], h['a1'], h['y1']
        f0, f1 = 0.02, 0.10
        b, steel = 0.08, A('ex_metal', '#5c6466')
        self._lattice(d, sd, [(a0, a0 + b, 0, y1), (a1 - b, a1, 0, y1), (a0 + b, a1 - b, y1 - b, y1)], f0, f1, steel, (a0, a1, 0, y1))
        r0, r1 = a0 - 0.9, a1 + 0.9
        while min(self._arch_top(r0), self._arch_top(r1)) < y1 + 0.45 and r0 < a0 - 0.1:
            r0, r1 = r0 + 0.1, r1 - 0.1
        union(d, [(*sd.b6(r0, r1, -0.09, 0, y1 + 0.10, y1 + 0.22), steel), (*sd.b6(r0, r1, -0.09, -0.07, y1 + 0.04, y1 + 0.10), steel)], [sd.b6(0, self.S, 0, 1, 0, 20)])
        colour = ('#7d8486', '#7f6a5a', '#5f6b62', '#6f7d86')[int(h01(self.bid, 'gate') * 4)]
        m = (a0 + a1) / 2
        ht = y1 - b - 0.03
        for hinge, end in ((a0 + b + 0.004, m - 0.004), (a1 - b - 0.004, m + 0.004)):
            if self.enter:
                self._leaf(sd.along_u, hinge, end, sd.P(0, (f0 + f1) / 2, 0)[1 if sd.along_u else 0], 0.015, ht, 0.06, -sd.inw, 'gate', colour, 'metal', 0, [h['room'], -1], True)
            else:
                sd.quad(self.geo['solid'], *sorted((hinge, end)), (f0 + f1) / 2, 0, y1 - b, A('ex_roof_metal', colour))

    def _arch_ramp(self, h):
        """The concrete ramp from the ground to the sill of the gate."""
        sd = Side(h['side'], self.rect)
        a0, a1, top = h['a0'] - 0.25, h['a1'] + 0.25, PLINTH_TOP - 0.01
        out = 1.0
        for _ in range(12):
            gr = min(self.ground_at(*sd.P(a, -out, 0)[:2]) for a in np.linspace(a0, a1, 5))
            if top - gr <= out * 0.16:
                break
            out += 0.5
        low = gr - 0.06
        yb = low - 0.5
        g, m = self.geo['solid'], A('ex_concrete', '#a09d95')
        P = sd.P
        d0 = -PLINTH_OUT
        g.keep = 1
        # the strip over the plinth, the slope, the two cheeks
        g.poly([P(a0, 0, top + 0.008), P(a1, 0, top + 0.008), P(a1, d0, top), P(a0, d0, top)], m, (0, 0, 1))
        g.poly([P(a0, d0, top), P(a1, d0, top), P(a1, -out, low), P(a0, -out, low)], m, (0, 0, 1))
        for a, s in ((a0, -1), (a1, 1)):
            nr = (s, 0, 0) if sd.along_u else (0, s, 0)
            g.poly([P(a, d0, yb), P(a, -out, yb), P(a, -out, low), P(a, d0, top)], m, nr)
            g.poly([P(a, d0, PLINTH_TOP), P(a, 0, PLINTH_TOP), P(a, 0, top + 0.008), P(a, d0, top)][::1], m, nr) if top > PLINTH_TOP else None
        g.keep = 0
        self.porch.append(sd.b6(a0 - 0.2, a1 + 0.2, -out - 1.5, 0, 0, 1))

    # ---- the hall
    def _arch_hall(self, zones, holes, gate, near, masonry):
        G = self.chunks[0]
        g, d = G['solid'], G['deco']
        te, S, X = self.t, self.S, self.X
        zone = lambda x: min(len(zones) - 2, max(0, bisect_left(zones, x) - 1))
        xs = sorted(set(zones) | {X * 0.17, X * 0.83})
        self._arch_skin(g, xs, SKIN, zone)
        conc, floor = A('in_concrete', '#8b877f'), A('in_concrete', '#827e77')
        steel = A('in_enamel', '#66716f')
        foot = INSET + SKIN
        for i, (x0, x1) in enumerate(zip(zones, zones[1:])):
            g.part = i
            e0, e1 = x0 - (TUCK if i == 0 else 0), x1 + (TUCK if i == len(zones) - 2 else 0)
            self._q_quad(g, (e0, e1), (BASE_T - TUCK, S - BASE_T + TUCK), 0.0, floor)
            for s0, s1, line, n in ((foot, BASE_T, BASE_T, 1), (S - BASE_T, S - foot, S - BASE_T, -1)):
                self._q_quad(g, (x0, x1), (s0, s1), BASE_H, conc)
                q = [self._q(x0, line, 0), self._q(x1, line, 0), self._q(x1, line, BASE_H), self._q(x0, line, BASE_H)]
                g.poly(q, conc, self._q(0, n, 0))
        for name in self.ends:
            sd = Side(name, self.rect)
            g.part = 0 if sd.inw > 0 else len(zones) - 2
            hs = [h for h in holes if h['side'] == name]
            self._arch_end(g, sd, te, SKIN, 0.0, (BASE_T, S - BASE_T), hs, conc if not masonry else A('in_whitewash', '#c4c0b4'),
                           A('in_whitewash', '#c4c0b4') if masonry else A('in_enamel', '#879092'), False)
        y_lamp = round(min(5.0, self.sh - 0.9), 3)
        sg = Side(gate['side'], self.rect)
        for i, q in enumerate(self.rooms[:len(zones) - 1]):
            r = q['room']
            u, v = (r.u0 + r.u1) / 2, (r.v0 + r.v1) / 2
            strips = 2 * 1.3 * 0.66 * (zones[1] - zones[0]) * 0.35
            win = sum((h['a1'] - h['a0']) * (h['y1'] - h['y0']) for h in holes if h['kind'] == 'win' and h['room'] == i)
            q.update(lamp=(u, v, y_lamp), k='bell', sky=round(min(0.6, max(0.22, 4 * (win + strips) / r.area)), 3), y=0.0, h=self.sh, sides={})
            d.part = i
            self._arch_lamp(d, u, v, y_lamp, steel)
            # a row of switches at the gate, one for each lamp
            free = S - BASE_T - gate['a1'] > gate['a0'] - BASE_T
            a = gate['a1'] + 0.25 + 0.26 * i if free else gate['a0'] - 0.25 - 0.26 * i
            q['sw'] = (sg.P(a, te, 1.25), tuple(-v for v in sg.n), i)
        for i in range(len(zones) - 1):
            self._arch_furnish(i, near, gate, len(zones) - 1)
        self._arch_ribs(d, zones, zone, steel)              # last: no rib in the plane of a thing that stands there

    def _arch_ribs(self, d, zones, zone, mat):
        """Steel arches each 3 m on the ledge of the base, purlins along the hall."""
        S, te = self.S, self.t
        o, c = self._arch_curve(SKIN), self._arch_curve(SKIN + RIB)
        n = max(2, round((self.X - 2 * te) / 3.0))
        k = 0 if self.axis_u else 1
        planes = {round(d.V[f[0]][k], 4) for f in d.F if max(d.V[i][k] for i in f) - min(d.V[i][k] for i in f) < 1e-4}
        for j in range(1, n):
            x = te + (self.X - 2 * te) * j / n
            while any(abs(x + e - q) < 0.0035 for e in (-0.05, 0.05) for q in planes):
                x += 0.004
            d.part = zone(x)
            for (p, q), (r, s) in zip(zip(o, o[1:]), zip(c, c[1:])):
                for xs, sg in ((x - 0.05, -1), (x + 0.05, 1)):
                    d.poly([self._q(xs, *p[:2]), self._q(xs, *q[:2]), self._q(xs, *s[:2]), self._q(xs, *r[:2])], mat, self._q(sg, 0, 0))
                d.poly([self._q(x - 0.05, *r[:2]), self._q(x + 0.05, *r[:2]), self._q(x + 0.05, *s[:2]), self._q(x - 0.05, *s[:2])], mat, self._q(0, -r[2], -r[3]))
        for i in (2, 5, N // 2, N - 5, N - 2):
            s, y, ns, ny = o[i]
            t = (ny * 0.03, -ns * 0.03)
            P = lambda x, e, h: self._q(x, s + e * t[0] - ns * h, y + e * t[1] - ny * h)
            for x0, x1 in zip(zones, zones[1:]):
                d.part = zone((x0 + x1) / 2)
                d.poly([P(x0, -1, 0.07), P(x1, -1, 0.07), P(x1, 1, 0.07), P(x0, 1, 0.07)], mat, self._q(0, -ns, -ny))
                for e in (-1, 1):
                    d.poly([P(x0, e, 0), P(x1, e, 0), P(x1, e, 0.07), P(x0, e, 0.07)], mat, self._q(0, e * t[0], e * t[1]))

    def _arch_lamp(self, d, u, v, y, steel):
        """The rod from the crown and the steel shade; the client hangs the bulb at (u, v, y)."""
        k16.box(d, u - 0.012, u + 0.012, v - 0.012, v + 0.012, y, self.sh - 0.06, steel, skip=('+z', '-z'))
        n = 10
        shade, white = A('in_enamel', '#3f5a4c'), A('in_enamel', '#e6e3d8')
        ring = lambda r, z: [(u + r * math.cos(2 * math.pi * i / n), v + r * math.sin(2 * math.pi * i / n), z) for i in range(n)]
        up, dn, ui, di = ring(0.06, y - 0.12), ring(0.24, y - 0.30), ring(0.05, y - 0.13), ring(0.23, y - 0.30)
        d.poly(up, shade, (0, 0, 1))
        for i in range(n):
            j = (i + 1) % n
            m = (math.cos(2 * math.pi * (i + 0.5) / n), math.sin(2 * math.pi * (i + 0.5) / n))
            d.poly([up[i], up[j], dn[j], dn[i]], shade, (m[0], m[1], 1))
            d.poly([ui[i], ui[j], di[j], di[i]], white, (-m[0], -m[1], -1))

    def _arch_furnish(self, i, near, gate, n):
        """The things of a depot along the two bases and, away from the gate, on pallets in the middle."""
        F = k16.FURN
        room = self.rooms[i]
        r, te, S = room['room'], self.t, self.S
        x0, x1 = ((r.u0, r.u1) if self.axis_u else (r.v0, r.v1))
        off = BASE_T + 0.12                 # the ribs lean into the hall behind tall things
        p, q = self._q(x0, off, 0), self._q(x1, S - off, 0)
        rect = (p[0], p[1], q[0], q[1])
        R = F.Room(h=0, apt=f'{self.bid}:hall', name=f'{room["name"]} {i}', kind='depot', z0=0.0, main=rect, region=[rect], lvl=0)
        R.rnd = random.Random(f'{self.bid}:hall:{i}')
        R.hc, R.flat, R.private, R.one_room, R.stove = 4.0, -1, False, False, False
        R.openings, R.windows, R.faces, R.outer_faces, R.lamps = [], [], [], [], []
        ax = 1 if self.axis_u else 0        # the long faces look across the hall
        for sign, line in ((1, off), (-1, S - off)):
            R.faces.append((ax, sign, line, x0 + 0.05, x1 - 0.05, rect))
        for name in self.ends:
            sd = Side(name, self.rect)
            if i != (0 if sd.inw > 0 else n - 1):
                continue
            line, cuts, own = sd.line + sd.inw * te, [], gate['side'] == name
            if own:
                R.openings.append(dict(kind='open', axis=1 - ax, line=line, sign=sd.inw, lo=gate['a0'], hi=gate['a1'], leaf=0.0, swings_in=False, hinge_hi=False))
                cuts.append((gate['a0'] - 0.3, gate['a1'] + 0.3))
                sw = [self.rooms[k]['sw'][0][0 if sd.along_u else 1] for k in range(n)]
                cuts.append((min(sw) - 0.3, max(sw) + 0.3))
            cuts.append((-1, BASE_T + 1.0))     # the vault is low in the corners
            cuts.append((S - BASE_T - 1.0, S + 1))
            for a0, a1 in F.subtract([(off, S - off)], cuts):
                if a1 - a0 > 0.6:
                    R.faces.append((1 - ax, sd.inw, line + sd.inw * 0.02, a0, a1, rect))
        G = self.chunks[0]
        gd, gc = G['deco'], G['col']
        for g in (gd, gc):
            g.part, g.keep, g.map = i, 0, furn.palette(self.bid, 0, self.style)
        if i != near:
            for s in ((S * 0.40, S * 0.60) if h01(self.bid, 'pallets', i) < 0.6 else (S * 0.42,)):
                x = x0 + (x1 - x0) * (0.3 + 0.4 * h01(self.bid, i, round(s, 2)))
                a, b = self._q(x - 0.6, s - 0.5, 0), self._q(x + 0.6, s + 0.5, 0)
                furn.pallet(gd, gc, (a[0], a[1], b[0], b[1]), random.Random(f'{self.bid}:{i}:{s:.1f}'))
                R.obstacles.append((a[0], a[1], b[0], b[1]))
        room['pieces'] = furn.furnish(self.local, R, 'depot' if i != near else 'garage', self.style, gd, gc)
        room['furn'] = R
        for g in (gd, gc):
            g.map = {}
