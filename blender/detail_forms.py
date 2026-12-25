"""The forms of the detailed houses that are more than a box with a roof: bays, street steps, dormers, shutters, roof
ladders, letterboxes. `Forms` is the base class of `House` in build_detail.py.

A bay (эркер) is a chain of flat walls (facets) before a facade. Each facet is built in a frame of its own (`_facet`), as
a street facade at v = 0: the windows, reveals and textures of build_detail.py work there without skew. The walls,
the floors and the roof of the bay take the place of the part of the facade behind them; that part is not drawn. Where
the plan has one room behind the bay (its opening goes to the plan as a window from the floor), the bay is a part of
that room; else its windows get blinds, as each window that nobody can enter.
"""
import math
from contextlib import contextmanager

import detail_furn as furn
import detail_plans as plans
import detail_tex as tex
import numpy as np
from detail_geo import EAVE_OUT, PLINTH_OUT, PLINTH_TOP, ROOF_T, TUCK, DGeo, Side, clean, clip_half, k16, union

A = tex.alias
h01 = furn.h01
SLAB = plans.SLAB
LINTEL = 0.18               # the beam over the opening of a bay, under the ceiling
FOOT = PLINTH_TOP - 0.03    # the walls of a bay and an annex start lower than those of the house: no common plane


def cross_lines(p, d, q, e):
    """The point of the lines p + s d and q + t e."""
    den = d[0] * e[1] - d[1] * e[0]
    s = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return (p[0] + d[0] * s, p[1] + d[1] * s)


def offset_chain(chain, t):
    """The chain moved by t to its left (into the bay); its ends stay on the line through its first and last point."""
    ds = [((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)) for a, b in zip(chain, chain[1:])]
    ls = [((p[0] - d[1] * t, p[1] + d[0] * t), d) for p, d in zip(chain, ds)]
    base = (chain[0], (chain[-1][0] - chain[0][0], chain[-1][1] - chain[0][1]))
    return [cross_lines(*ls[0], *base)] + [cross_lines(*a, *b) for a, b in zip(ls, ls[1:])] + [cross_lines(*ls[-1], *base)]


# ----------------------------------------------------------------------------- houses that touch
APART = 0.004               # two planes of two houses that are nearer than this are one
TILT = math.cos(math.radians(3.0))
TINY = 2e-5                 # m2


def _area(p):
    a = np.array([v[:3] for v in p])
    return float(np.linalg.norm(np.cross(a[1:-1] - a[0], a[2:] - a[0]).sum(0))) / 2 if len(p) > 2 else 0.0


def _split(p, n, c):
    """(the part of the polygon with n x <= c, the part beyond): the numbers of a corner after its place go along."""
    d = [n[0] * v[0] + n[1] * v[1] + n[2] * v[2] - c for v in p]
    if max(d) <= 1e-7:
        return p, []
    if min(d) >= -1e-7:
        return [], p
    a, b = [], []
    for i, v in enumerate(p):
        w, e = p[i - 1], d[i - 1]
        if (e < 0 < d[i]) or (d[i] < 0 < e):
            t = e / (e - d[i])
            m = tuple(x + (y - x) * t for x, y in zip(w, v))
            a.append(m)
            b.append(m)
        if d[i] <= 0:
            a.append(v)
        if d[i] >= 0:
            b.append(v)
    return a, b


def _without(p, spaces):
    """The convex polygon without its part in the common body of the half spaces [(n, c)]: convex pieces, or None when it has
    no part in it."""
    out, rest = [], p
    for n, c in spaces:
        rest, off = _split(rest, n, c)
        if len(rest) < 3 or _area(rest) < TINY:
            return None
        if len(off) > 2 and _area(off) > TINY / 4:
            out.append(off)
    return out


def _solid_of(h, margin):
    """The volumes of the shells of a house, their walls moved in by `margin`."""
    return [[((-1, 0, 0), -(u0 + margin)), ((1, 0, 0), u1 - margin), ((0, -1, 0), -(v0 + margin)), ((0, 1, 0), v1 - margin), *roof] for (u0, v0, u1, v1), roof in h.bodies]


def _faces_near(h, geos, to, box):
    """[(geo number, face number, corners in the frame of `to`)] of the faces that reach into `box` (of that frame)."""
    out = []
    for gi, g in enumerate(geos):
        if not g.F:
            continue
        P = np.array(g.V)
        x, z = [h.O[k] + h.U[k] * P[:, 0] + h.Vd[k] * P[:, 1] for k in (0, 1)]
        Q = np.stack([(x - to.O[0]) * to.U[0] + (z - to.O[1]) * to.U[1], (x - to.O[0]) * to.Vd[0] + (z - to.O[1]) * to.Vd[1], P[:, 2] + h.y0 - to.y0], 1)
        out += [(gi, fi, Q[list(f)]) for fi, f in enumerate(g.F) if (Q[list(f)].min(0) <= box[1]).all() and (Q[list(f)].max(0) >= box[0]).all()]
    return out


def part_houses(houses, more=()):
    """Houses that touch: what of one house stands in the walls or the roof space of the other goes (the plinth, the eave, the
    trim, the wall itself: the other house hides it), and where two faces lie in one plane the house with the higher number
    loses its part. Both houses are taken as they were built, so each tile gets the same result alone."""
    for h in (h for h in [*houses, *more] if h.spec.get('hidden')):         # a part of another house (detail_sheds.py)
        h.next, h.low = [], min(v[2] for v in h.geo['solid'].V)
    pool = [h for h in [*houses, *more] if not h.spec.get('hidden')]
    own = lambda h: [h.geo['solid'], h.geo['deco']]
    hull = lambda h, m: (np.min([v for g in own(h) if g.V for v in g.V], 0) - m, np.max([v for g in own(h) if g.V for v in g.V], 0) + m)
    hulls = {h.bid: hull(h, 0.01) for h in pool}
    corners = {i: np.array([h.world((u, v, 0))[::2] for u in (a[0], b[0]) for v in (a[1], b[1])]) for i, h, (a, b) in ((h.bid, h, hulls[h.bid]) for h in pool)}
    made = {}
    for h in pool:
        h.low = float(hulls[h.bid][0][2]) + 0.01
        h.next = [o for o in pool if o is not h and (corners[o.bid].min(0) < corners[h.bid].max(0)).all() and (corners[h.bid].min(0) < corners[o.bid].max(0)).all()]
    for h in pool:
        if not h.next:
            continue
        sets = [own(h)] + [[c['solid'], c['deco']] for c in h.chunks.values()]
        for k, geos in enumerate(sets):
            pieces = {}                 # (geo, face) -> its pieces: corners (place, u, v, normal)
            for o in h.next:
                if k and (o.bid > h.bid or not o.chunks):       # rooms that overlap: the house with the higher number gives way; a closed house has none
                    continue
                near = _faces_near(h, geos, o, hulls[o.bid])
                solids = _solid_of(o, 0.02 if not k else 0.32)
                planes = []
                if o.bid < h.bid:
                    lo, hi = (np.min([q[2].min(0) for q in near], 0) - 0.01, np.max([q[2].max(0) for q in near], 0) + 0.01) if near else (None, None)
                    for _, _, q in _faces_near(o, own(o), o, (lo, hi)) if near else ():
                        n = np.array(k16.newell(q.tolist()))
                        e = [(np.cross(b - a, n), a) for a, b in zip(q, np.roll(q, -1, 0)) if np.linalg.norm(b - a) > 1e-5]
                        e = [(m / np.linalg.norm(m), a) for m, a in e]
                        c = float(np.mean(q @ n))
                        planes.append((n, q.min(0) - APART, q.max(0) + APART, [(tuple(n), c + APART), (tuple(-n), -c + APART)] + [(tuple(m), float(m @ a) + 5e-4) for m, a in e]))
                N = np.array([p[0] for p in planes]) if planes else None
                LO, HI = (np.array([p[1] for p in planes]), np.array([p[2] for p in planes])) if planes else (None, None)
                for gi, fi, q in near:
                    g = geos[gi]
                    n = np.array(k16.newell(q.tolist()))
                    cuts = list(solids)
                    if planes:
                        m = (np.abs(N @ n) > TILT) & (LO <= q.max(0)).all(1) & (HI >= q.min(0)).all(1)
                        cuts += [planes[i][3] for i in np.nonzero(m)[0].tolist()]
                    if not cuts:
                        continue
                    if (gi, fi) not in pieces:
                        f = g.F[fi]
                        pieces[(gi, fi)] = [[(*g.V[i], *g.UV[i], *g.N.get(i, (0, 0, 0))) for i in f]]
                    todo = []
                    for p in pieces[(gi, fi)]:
                        a = [h.world(v[:3]) for v in p]
                        t = [((x - o.O[0]) * o.U[0] + (z - o.O[1]) * o.U[1], (x - o.O[0]) * o.Vd[0] + (z - o.O[1]) * o.Vd[1], y - o.y0) for x, y, z in a]
                        todo.append([(*b, *v) for b, v in zip(t, p)])
                    for c in cuts:
                        nxt = []
                        for p in todo:
                            r = _without(p, c)
                            nxt += [p] if r is None else r
                        todo = nxt
                    pieces[(gi, fi)] = [[v[3:] for v in p] for p in todo]
            for gi, g in enumerate(geos):
                fd = {fi: ps for (q, fi), ps in pieces.items() if q == gi and not (len(ps) == 1 and len(ps[0]) == len(g.F[fi]) and all(math.dist(v[:3], g.V[i]) < 1e-9 for v, i in zip(ps[0], g.F[fi])))}
                if not fd:
                    continue
                r = DGeo()
                for fi, f in enumerate(g.F):
                    r.part, r.keep = g.A[fi]
                    smooth = f[0] in g.N
                    if fi not in fd:
                        r.poly([g.V[i] for i in f], g.M[fi], None, [g.UV[i] for i in f], [g.N[i] for i in f] if smooth else None)
                        continue
                    for p in fd[fi]:
                        p = [v for i, v in enumerate(p) if math.dist(v[:3], p[i - 1][:3]) > 1e-6]
                        if len(p) > 2 and _area(p) > 1e-6:
                            r.poly([v[:3] for v in p], g.M[fi], None, [v[3:5] for v in p], [v[5:8] for v in p] if smooth else None)
                made[(h.bid, k, gi)] = (g, r)
    for g, r in made.values():              # after all of them: each cut was made with the houses as they were built
        g.V, g.F, g.UV, g.M, g.N, g.A = r.V, r.F, r.UV, r.M, r.N, r.A
    return pool


SIDE_STEP = 0.14            # m: the player gets over a higher edge only when he walks straight at a flight of steps
RISE_MAX = 0.18
ONE_EDGE = 0.12             # m: the highest edge before a door without a flight


class Forms:
    xf = None               # the frame of the facet that is being built: (origin, direction) in the frame of the house

    # ---- frames
    def _in(self, p):
        """A point of the facet -> the frame of the house."""
        if self.xf is None:
            return p
        o, e = self.xf
        return (o[0] + e[0] * p[0] - e[1] * p[1], o[1] + e[1] * p[0] + e[0] * p[1], *p[2:])

    def _in_dir(self, v):
        if self.xf is None:
            return v
        e = self.xf[1]
        return (e[0] * v[0] - e[1] * v[1], e[1] * v[0] + e[0] * v[1], *v[2:])

    @contextmanager
    def _facet(self, p, q, room=None):
        """Build in the frame of the wall p -> q (left to right for a person outside). `room`: the geometries of the chunk."""
        ln = math.dist(p, q)
        self.xf = (p, ((q[0] - p[0]) / ln, (q[1] - p[1]) / ln))
        geo, self.geo = self.geo, {n: DGeo() for n in ('solid', 'deco', 'glass', 'blind')}
        own = {n: DGeo() for n in ('solid', 'deco')}
        try:
            yield Side('street', (0.0, 0.0, ln, 1.0)), own
            clean([self.geo['solid'], self.geo['deco']])
            clean(list(own.values()))
            for src, dst in ((self.geo, geo), (own, room or {})):
                for n, g in src.items():
                    if g.F:
                        self._move(g, dst[n])
        finally:
            self.geo, self.xf = geo, None

    def _move(self, g, to):
        b = len(to.V)
        to.V += [self._in(v) for v in g.V]
        to.N.update({b + i: self._in_dir(n) for i, n in g.N.items()})
        to.F += [tuple(b + i for i in f) for f in g.F]
        to.UV += g.UV
        to.M += g.M
        to.A += g.A

    # ---- bays: where they stand
    def _find_bays(self, ring):
        """The bays of the spec, else those that the outline and the photo show: a part before a facade with windows on
        more than one storey. Sets self.bays; the annexes in their place go."""
        rect = (0.0, 0.0, self.L, self.W)
        rows = list(self.spec.get('bays') or [])
        if 'bays' not in self.spec:
            for r in self.annex:
                for fc in self.spec['facades']:
                    sd = Side(fc['side'], rect)
                    lo, hi = (r[0], r[2]) if sd.along_u else (r[1], r[3])
                    near, far = {'street': (r[3], -r[1]), 'back': (r[1], r[3] - self.W), 'left': (r[2], -r[0]), 'right': (r[0], r[2] - self.L)}[fc['side']]
                    if abs(near - sd.line) > 0.6 or not 0.5 < far < 3.2 or not 1.6 < hi - lo < min(6.5, 0.75 * sd.len):
                        continue
                    seen = [w for w in fc['win'] if not fc.get('inferred') and w['type'] != 'attic' and lo < sd.at(w['u']) < hi]
                    if any(w['floor'] > 0 for w in seen):
                        slope = any(0.35 < abs(math.atan2(b[1] - a[1], b[0] - a[0])) % (math.pi / 2) < 1.22 and math.dist(a, b) > 0.5
                                    and lo - 0.2 < (a[0] if sd.along_u else a[1]) < hi + 0.2 for a, b in zip(ring, ring[1:] + ring[:1]))
                        m = ((lo + hi) / 2 - sd.lo) / sd.len
                        rows.append(dict(side=fc['side'], u=m if sd.left_first() else 1 - m, w=hi - lo, d=far, chamfer=min(0.9, far - 0.5) if slope else 0,
                                         storeys=1 + max(w['floor'] for w in seen)))
        self.bays = []
        for q in rows:
            sd = Side(q['side'], rect)
            w = min(q['w'], sd.len - 1.0)
            mid = min(max(sd.at(q['u']), sd.lo + w / 2 + 0.3), sd.hi - w / 2 - 0.3)
            d = q['d']
            c = min(q.get('chamfer') or 0.0, w / 2 - 0.5, max(0.0, d - EAVE_OUT - 0.1))
            c = c if c > 0.25 else 0.0
            a = (lambda s: mid - w / 2 + s) if sd.left_first() else (lambda s: mid + w / 2 - s)
            pts = [(0, 0), (0, d - c), *([(c, d)] if c else []), *([(w - c, d)] if c else []), (w, d - c), (w, 0)]
            chain = [sd.P(a(s), -z, 0)[:2] for s, z in pts]
            box = sd.b6(mid - w / 2, mid + w / 2, -d, 0, 0, 1)
            bay = dict(side=q['side'], a0=mid - w / 2, a1=mid + w / 2, w=w, d=d, c=c, chain=chain, n=min(self.storeys, q['storeys']), rect=(box[0], box[2], box[1], box[3]), open={})
            self.bays.append(bay)
            r = bay['rect']
            # what the cadastre has beside the bay on this facade are its steps
            self.annex = [x for x in self.annex if x[2] < r[0] - 0.3 or x[0] > r[2] + 0.3 or x[3] < r[1] - 0.3 or x[1] > r[3] + 0.3]

    def _bay_windows(self, bay):
        """The windows of the survey in the bay: [(facet, centre along the facet as 0..1 of the facade, row)]."""
        fc = next(f for f in self.spec['facades'] if f['side'] == bay['side'])
        sd = Side(bay['side'], (0.0, 0.0, self.L, self.W))
        s_of = lambda w: (sd.at(w['u']) - bay['a0']) if sd.left_first() else (bay['a1'] - sd.at(w['u']))
        out = []
        k = len(bay['chain']) - 1
        for fl in range(bay['n']):
            ws = sorted((w for w in fc['win'] if w['floor'] == fl and w['type'] != 'attic' and -0.3 < s_of(w) < bay['w'] + 0.3), key=s_of)
            if not ws:
                ws = [dict(u=0, w=min(1.4, bay['w'] - 2 * bay['c'] - 0.9), h=1.4, sill=0.9, type='two_sash', mid=True)]
            if bay['c'] and not any(bay['c'] + 0.35 <= s_of(w) <= bay['w'] - bay['c'] - 0.35 for w in ws if not w.get('mid')) and not any(w.get('mid') for w in ws):
                ws.append(dict(ws[0], w=min(1.3, bay['w'] - 2 * bay['c'] - 0.8), type='two_sash', mid=True))       # its broad wall has one
            for w in ws:
                s = bay['w'] / 2 if w.get('mid') else s_of(w)
                if bay['c'] and s < bay['c'] + 0.35:
                    out.append((fl, 1, 0.5, w['w'] * 1.3, w))
                elif bay['c'] and s > bay['w'] - bay['c'] - 0.35:
                    out.append((fl, k - 2, 0.5, w['w'] * 1.3, w))
                else:
                    f = bay['w'] - 2 * bay['c']
                    out.append((fl, 2 if bay['c'] else 1, min(1.0, max(0.0, (s - bay['c']) / f)), w['w'], w))
        return out

    def _bay_wins(self, width):
        """The bays for the plan: windows from the floor to the lintel, at most `width` wide."""
        out = []
        for n, bay in enumerate(self.bays):
            for fl in range(bay['n']):
                m = max(self.t + 0.12, (bay['w'] - width) / 2)
                out.append((plans.Win(bay['side'], fl, round(bay['a0'] + m, 3), round(bay['a1'] - m, 3), 0.0, round(self.sh - SLAB - LINTEL, 3)), f'bay {n}'))
        return out

    def _bay_fit(self, plan):
        """(score, [(bay, level, a0, a1, room)]): each storey of a bay opens to the room that has the widest free wall behind it. The plan knows the bay as a
        window: where no single room fits its width, the opening is as wide as the best one."""
        rank = {'living': 2.0, 'kitchen': 1.2, 'bed': 1.2, 'shop': 2.0, 'office': 1.2, 'hall': 1.0, 'corridor': 0.6}
        out, score = [], 0.0
        for fl in plan.floors:
            below = [s.opening for f in plan.floors if f.level == fl.level - 1 for s in f.stairs]
            for bay in self.bays:
                if fl.level >= bay['n']:
                    continue
                sd = Side(bay['side'], (self.t, self.t, self.L - self.t, self.W - self.t))
                best = None
                for i, q in enumerate(fl.rooms):
                    line, lo, hi = {'street': (q.v0, q.u0, q.u1), 'back': (q.v1, q.u0, q.u1), 'left': (q.u0, q.v0, q.v1), 'right': (q.u1, q.v0, q.v1)}[bay['side']]
                    if q.kind not in rank or abs(line - sd.line) > 0.03:
                        continue
                    free = [(max(lo + 0.15, bay['a0'] + self.t + 0.12), min(hi - 0.15, bay['a1'] - self.t - 0.12))]
                    stop = [(w.a0 - 0.2, w.a1 + 0.2) for w in fl.windows if w.side == bay['side'] and w.sill > 0]
                    for z in [(s.u0, s.v0, s.u1, s.v1) for s in fl.stairs] + below:         # no stair before the opening
                        near = {'street': z[1] - line, 'back': line - z[3], 'left': z[0] - line, 'right': line - z[2]}[bay['side']]
                        if near < 0.9:
                            stop.append((z[0] - 0.1, z[2] + 0.1) if sd.along_u else (z[1] - 0.1, z[3] + 0.1))
                    for a, b in k16.FURN.subtract(free, stop):
                        if b - a >= 1.0 and (best is None or (b - a) * rank[q.kind] > best[0]):
                            best = ((b - a) * rank[q.kind], a, b, i)
                if best:
                    score += min(best[0], 6.0)
                    out.append((bay, fl.level, round(best[1], 3), round(best[2], 3), best[3]))
        return score, out

    def _open_bays(self):
        """Puts the openings of the bays into the plan."""
        for fl in self.plan.floors:
            fl.windows[:] = [w for w in fl.windows if w.sill > 0]
        for bay, level, a, b, i in self._bay_fit(self.plan)[1]:
            fl = next(f for f in self.plan.floors if f.level == level)
            q = fl.rooms[i]
            fl.windows.append(plans.PWin(bay['side'], level, a, b, 0.0, round(self.sh - SLAB - LINTEL, 3), i, -1))
            bay['open'][level] = dict(a0=a, a1=b, rid=self.rid[(level, i)], room=q, geo=self.chunks[q.chunk])

    # ---- bays: their build
    def _bays(self, mat):
        for bay in self.bays:
            self._bay(bay, mat)

    def _bay(self, bay, mat):
        chain, t = bay['chain'], self.t
        inner = offset_chain(chain, t)
        ye = bay['n'] * self.sh
        head = self.sh - SLAB - 0.12
        wins = self._bay_windows(bay)
        k = len(chain) - 1
        holes = {i: [] for i in range(k)}
        for fl, i, at, w, row in wins:
            ln = math.dist(chain[i], chain[i + 1])
            loc = lambda p: (p[0] - chain[i][0]) * (chain[i + 1][0] - chain[i][0]) / ln + (p[1] - chain[i][1]) * (chain[i + 1][1] - chain[i][1]) / ln
            lo, hi = loc(inner[i]) + 0.12, loc(inner[i + 1]) - 0.12
            w = min(w, hi - lo)
            h = min(row['h'], head - row['sill'])
            if w < 0.35 or h < 0.3:
                continue
            c = min(max(at * ln, lo + w / 2), hi - w / 2)
            if any(q['floor'] == fl and q['a0'] < c + w / 2 + 0.2 and c - w / 2 < q['a1'] + 0.2 for q in holes[i]):
                continue
            op = bay['open'].get(fl)
            y = fl * self.sh + row['sill']
            ty = row['type'] if w > 0.75 or row['type'] == 'plastic' else 'one_sash'
            holes[i].append(dict(side='street', a0=c - w / 2, a1=c + w / 2, y0=y, y1=y + h, kind='win', type=ty, room=op['rid'] if op else self.pseudo_room(), floor=fl))
        ycuts = sorted({FOOT, ye} | {round(h[q], 4) for hs in holes.values() for h in hs for q in ('y0', 'y1')})
        yb = min([self.ground_at(*p) for p in chain] + [self.gmin - self.y0]) - 0.8
        foot = offset_chain(chain, -PLINTH_OUT)
        for i in range(k):
            hs = holes[i]
            with self._facet(chain[i], chain[i + 1]) as (sd, _):
                g = self.geo['solid']
                ac = self._thin(sorted({sd.lo, sd.hi} | {round(h[q], 4) for h in hs for q in ('a0', 'a1')}))
                for a0, a1 in zip(ac, ac[1:]):
                    for y0, y1 in zip(ycuts, ycuts[1:]):
                        m = ((a0 + a1) / 2, (y0 + y1) / 2)
                        if not any(h['a0'] < m[0] < h['a1'] and h['y0'] < m[1] < h['y1'] for h in hs):
                            sd.quad(g, a0, a1, 0, y0, y1 + (0.02 if y1 == ye else 0), mat)
                for h in hs:
                    self._reveal(sd, h, ac, ycuts, mat)
                    self._window(sd, h)
                f0, f1 = [self._to_facet(p) for p in (foot[i], foot[i + 1])]
                g.keep = 1
                pm = A('ex_plinth', '#8d8a82')
                g.poly([(f0[0], f0[1], yb), (f1[0], f1[1], yb), (f1[0], f1[1], FOOT), (f0[0], f0[1], FOOT)], pm, (0, -1, 0))
                g.poly([(f0[0], f0[1], FOOT), (f1[0], f1[1], FOOT), (sd.hi, 0, FOOT), (sd.lo, 0, FOOT)], pm, (0, 0, 1))
                g.keep = 0
        for fl, op in bay['open'].items():
            self._bay_room(bay, fl, op, inner, holes)
        self._bay_roof(bay, ye)

    def _to_facet(self, p):
        o, e = self.xf
        d = (p[0] - o[0], p[1] - o[1])
        return (d[0] * e[0] + d[1] * e[1], d[1] * e[0] - d[0] * e[1])

    def _bay_room(self, bay, fl, op, inner, holes):
        """The inside of an open bay on one storey: a part of the room behind it."""
        r, G, rid = op['room'], op['geo'], op['rid']
        low, up, yc, floor, ceil = self._finish(r)
        y, hc = fl * self.sh, self.sh - SLAB
        ho = hc - LINTEL
        sd = Side(bay['side'], (0.0, 0.0, self.L, self.W))
        g = G['solid']
        g.part = G['deco'].part = rid
        yk = lambda rows: self._thin(sorted({y, y + hc} | ({y + yc} if up else set()) | {round(q, 4) for q in rows if y < q < y + hc}))
        walls = yk([h[q] for hs in holes.values() for h in hs if h['floor'] == fl for q in ('y0', 'y1')] + [y + ho])
        paint = lambda m: up if up and m > y + yc else low
        # floor and ceiling: a little under the walls
        tuck = offset_chain(bay['chain'], self.t - TUCK)
        depth = lambda p, d: (p[0], sd.line + sd.inw * d) if sd.along_u else (sd.line + sd.inw * d, p[1])
        ring = [depth(tuck[0], TUCK)] + tuck[1:-1] + [depth(tuck[-1], TUCK)]
        for h, m, nz in ((y, floor, 1), (y + hc, ceil, -1)):
            g.poly([(*p, h) for p in ring], m, (0, 0, nz))
        h0, h1 = op['a0'], op['a1']
        g.poly([sd.P(h0, TUCK, y), sd.P(h1, TUCK, y), sd.P(h1, self.t - TUCK, y), sd.P(h0, self.t - TUCK, y)], floor, (0, 0, 1))
        # the opening in the wall of the house, and what stays of that wall
        along = (1, 0, 0) if sd.along_u else (0, 1, 0)
        for a, s in ((h0, 1), (h1, -1)):
            for p, q in zip(walls, walls[1:]):
                if q <= y + ho + 1e-6:
                    g.poly([sd.P(a, 0, p), sd.P(a, self.t, p), sd.P(a, self.t, q), sd.P(a, 0, q)], paint((p + q) / 2), tuple(s * v for v in along))
        g.poly([sd.P(h0, 0, y + ho), sd.P(h1, 0, y + ho), sd.P(h1, self.t, y + ho), sd.P(h0, self.t, y + ho)], up or low, (0, 0, -1))
        i0, i1 = sorted(p[0] if sd.along_u else p[1] for p in (inner[0], inner[-1]))
        for a0, a1 in ((i0, h0), (h0, h1), (h1, i1)):
            for p, q in zip(walls, walls[1:]):
                if a1 - a0 > 0.005 and not (a0 == h0 and q <= y + ho + 1e-6):
                    sd.quad(g, a0, a1, 0, p, q, paint((p + q) / 2))
        # the walls of the bay from inside, the window boards, the skirting boards
        chain = bay['chain']
        front = offset_chain(chain, self.t + 0.015)
        for i in range(len(chain) - 1):
            hs = [h for h in holes[i] if h['floor'] == fl]
            with self._facet(chain[i], chain[i + 1], G) as (sf, own):
                s, d = own['solid'], own['deco']
                s.part = d.part = rid
                e0, e1 = self._to_facet(inner[i])[0], self._to_facet(inner[i + 1])[0]
                ac = self._thin(sorted({e0, e1} | {round(h[q], 4) for h in hs for q in ('a0', 'a1')}))
                for a0, a1 in zip(ac, ac[1:]):
                    for y0, y1 in zip(walls, walls[1:]):
                        m = ((a0 + a1) / 2, (y0 + y1) / 2)
                        if not any(h['a0'] < m[0] < h['a1'] and h['y0'] < m[1] < h['y1'] for h in hs):
                            sf.quad(s, a0, a1, self.t, y0, y1, paint(m[1]), out=False)
                for h in hs:
                    self._sill_board(sf, d, h['a0'], h['a1'], h['y0'])
                b0, b1 = self._to_facet(front[i])[0], self._to_facet(front[i + 1])[0]
                sf.box(d, b0, b1, self.t, self.t + 0.015, y, y + 0.055, A('in_wood_dark', '#5e3820'), skip=('out', '-z', 'lo', 'hi'))

    def _sill_board(self, sd, d, a0, a1, y):
        """The board inside a window."""
        fb = 0.060 if self.wood else 0.145
        m = A('in_enamel', '#e9e6dc')
        sd.box(d, a0, a1, fb, self.t + 0.001, y - 0.01, y + 0.025, m, skip=('out', 'in', 'lo', 'hi', '-z'))
        sd.box(d, a0 - 0.05, a1 + 0.05, self.t + 0.001, self.t + 0.13, y - 0.01, y + 0.025, m, skip=('out',))

    def _bay_roof(self, bay, ye):
        """A hipped roof: one slope over each wall of the bay, up to the slope or the wall of the house behind it."""
        chain = bay['chain']
        sd = Side(bay['side'], (0.0, 0.0, self.L, self.W))
        main = self.main_planes.get(bay['side']) if bay['n'] == self.storeys else None     # the slope of the house over this facade
        half = bay['w'] / 2
        if main:
            T = self.slope_of(sd.name)
            t = min(T, (T * self.run_of(sd.name) - 0.35) / half)
            reach = t * half / T + 0.3
        else:
            t, reach = min(0.45, 0.62 / half) if bay['n'] < self.storeys else 0.3, 0.06
        planes = []
        for p, q in zip(chain, chain[1:]):
            ln = math.dist(p, q)
            n = (-(q[1] - p[1]) / ln, (q[0] - p[0]) / ln)
            planes.append((ye - t * (n[0] * p[0] + n[1] * p[1]), t * n[0], t * n[1]))
        o = offset_chain(chain, -0.35)
        dp = lambda p: (p[0], sd.line + sd.inw * reach) if sd.along_u else (sd.line + sd.inw * reach, p[1])
        R = [dp(o[0])] + o[1:-1] + [dp(o[-1])]
        rs = self.spec['roof']
        self._roof_pieces(R, planes, A('ex_roof_' + (rs['mat'] if rs['mat'] != 'felt' else 'metal'), rs['colour']), over=main, bare={len(R) - 1})

    def _roof_pieces(self, R, planes, mat, over=None, bare=(), cuts=()):
        """The slopes over the ring R (counter-clockwise): where each plane is the lowest. over: only the part above this
        plane; bare: edges of R without a board; cuts: (side, a0, a1): no eave before this stretch of a facade (a bay)."""
        g = self.geo['solid']
        under, edge = A('ex_boards_h', '#8f8570'), A('ex_trim', '#8a8274' if not self.wood else self.spec['frame_colour'])
        tile = tex.MATS[tex.COLOURS[mat][0][3:]][0]
        for i, p in enumerate(planes):
            ring = R
            for j, q in enumerate(planes):
                if j != i:
                    ring = clip_half(ring, q[0] - p[0], q[1] - p[1], q[2] - p[2])
            if over and len(ring) > 2:
                ring = clip_half(ring, p[0] - over[0], p[1] - over[1], p[2] - over[2])
            rings = [ring] if len(ring) > 2 else []
            for side, a0, a1 in cuts:
                sd = Side(side, (0.0, 0.0, self.L, self.W))
                al = (lambda c, s: (c, s, 0)) if sd.along_u else (lambda c, s: (c, 0, s))
                dep = (-sd.line * sd.inw, 0, sd.inw) if sd.along_u else (-sd.line * sd.inw, sd.inw, 0)
                out = []
                for q in rings:
                    before = clip_half(clip_half(clip_half(q, *al(-a0, 1)), *al(a1, -1)), *(-v for v in dep))
                    if len(before) < 3:
                        out.append(q)
                        continue
                    out += [z for z in (clip_half(q, *al(a0, -1)), clip_half(q, *al(-a1, 1)), clip_half(clip_half(clip_half(q, *al(-a0, 1)), *al(a1, -1)), *dep)) if len(z) > 2]
                rings = out
            h = lambda c: p[0] + p[1] * c[0] + p[2] * c[1]
            gl = math.hypot(p[1], p[2])
            d = (p[1] / gl, p[2] / gl)
            cosr = math.cos(math.atan(gl))
            for ring in rings:
                m = [(-c[0] * d[1] + c[1] * d[0], (c[0] * d[0] + c[1] * d[1]) / cosr) for c in ring]
                g.poly([(*c, h(c) + ROOF_T) for c in ring], mat, (0, 0, 1), uv=[(a / tile[0], b / tile[1]) for a, b in m])
                g.poly([(*c, h(c)) for c in ring], under, (0, 0, -1), uv=[(a / 1.2, b / 1.2) for a, b in m])
                for a, b in zip(ring, ring[1:] + ring[:1]):
                    if math.dist(a, b) < 1e-4:
                        continue
                    for j, (e0, e1) in enumerate(zip(R, R[1:] + R[:1])):
                        ln = math.dist(e0, e1)
                        n = ((e1[1] - e0[1]) / ln, -(e1[0] - e0[0]) / ln)
                        if j not in bare and all(abs((c[0] - e0[0]) * n[0] + (c[1] - e0[1]) * n[1]) < 1e-6 for c in (a, b)):
                            u = [(c[0] - e0[0]) * -n[1] + (c[1] - e0[1]) * n[0] for c in (a, b)]
                            pts = [(*a, h(a)), (*b, h(b)), (*b, h(b) + ROOF_T), (*a, h(a) + ROOF_T)]
                            g.poly(pts, edge, (*n, 0), uv=[(u[0], pts[0][2]), (u[1], pts[1][2]), (u[1], pts[2][2]), (u[0], pts[3][2])])

    # ---- steps before a facade
    rails, flights = (), ()

    def _flight(self, sd, a0, a1, dep, top, mat, sides=(False, False), front=True):
        """A landing at the facade and steps down to the ground before it (`sides`: also to its low and high end; without
        `front` only there: a fence stands before it). The
        number of steps follows from the ground where the last one stands. Returns the outer depth."""
        n, tread = 0, 0.30
        while n < 26:
            z = dep + tread * n * front
            e = [tread * n * s for s in sides]
            at = [(a, q) for q in (z + 0.05, z + 0.25) for a in np.linspace(a0 - e[0], a1 + e[1], 5)] if front else \
                [(a, q) for k, a in enumerate((a0 - e[0], a1 + e[1])) if sides[k] for a in (a + (2 * k - 1) * 0.05, a + (2 * k - 1) * 0.25) for q in np.linspace(0.2, dep, 4)]
            gr = [self.ground_at(*sd.P(a, -q, 0)[:2]) for a, q in at]
            # the ground before the last step is not level: each point of it must be in reach (one edge alone is no flight)
            if top - (0.17 * (n + 1) if n else ONE_EDGE) <= max(gr) + 0.02 and (top - min(gr) <= RISE_MAX * (n + 1) + 0.005 if n else top - float(np.percentile(gr, 25)) <= ONE_EDGE + 0.02):
                break
            n += 1
        drop = top - min(gr) if n else top - float(np.median(gr))
        rise = min(RISE_MAX, max(0.08, drop / (n + 1)))
        yb = min(gr + [self.ground_at(*sd.P(a, -0.2, 0)[:2]) for a in (a0, a1)]) - 0.8
        # no step in the plane of the plinth top of a bay or an annex
        feet = [PLINTH_TOP - 0.03 * (i + 1) for i in range(max(1, len(self.annex)))]
        tops = [next((f - 0.01 for f in feet if abs(z - f) < 0.005), z) for z in (top - rise * i for i in range(n + 1))]
        bx = [(*sd.b6(a0 - tread * i * sides[0], a1 + tread * i * sides[1], -dep - tread * i * front, 0, yb, z), mat) for i, z in enumerate(tops)]
        g = self.geo['solid']
        g.keep = 1
        po = PLINTH_OUT
        u0, v0, u1, v1 = self.rect
        union(g, bx, [(u0, u1, v0, v1, yb - 1, 50), (u0 - po, u1 + po, v0 - po, v1 + po, yb - 1, PLINTH_TOP),
                      (min(b[0] for b in bx), max(b[1] for b in bx), min(b[2] for b in bx), max(b[3] for b in bx), yb - 1, yb)])
        g.keep = 0
        out = tread * n
        # the edges that nobody gets over: the sides of the steps, the front of a landing without steps there (detail_yard.no_way)
        e, f = [a0 - out * sides[0], a1 + out * sides[1]], dep + out * front
        self.flights = [*self.flights, (sd, a0, a1, e, dep, out, sides, front)]
        if (rise if n else drop) > SIDE_STEP:
            self.rails = [*self.rails] + [(sd.P(e[k], 0.0, 0)[:2], sd.P(e[k], -f, 0)[:2]) for k in (0, 1) if not sides[k]] + ([] if front else [(sd.P(e[0], -f, 0)[:2], sd.P(e[1], -f, 0)[:2])])
        self.porch.append(sd.b6(a0 - out * sides[0], a1 + out * sides[1], -dep - out * front - 0.1, 0, 0, 1))
        return dep + out * front

    def _street_steps(self, sd, u, spots):
        """Broad steps that lead to a facade, on three sides where they are free."""
        w, a = 2.2, sd.at(u)
        lo, hi = a - w / 2, a + w / 2
        free = [True, True]
        for b in self.bays:
            if b['side'] == sd.name:            # they run 2 cm into the wall of the bay
                if b['a0'] >= a:
                    hi = min(hi, b['a0'] + 0.02) if hi > b['a0'] - 1.2 else hi
                    free[1] = free[1] and hi < b['a0'] - 1.2
                    hi = b['a0'] + 0.02 if not free[1] else hi
                elif b['a1'] <= a:
                    free[0] = lo > b['a1'] + 1.2
                    lo = b['a1'] - 0.02 if not free[0] else lo
        lo, hi = max(lo, sd.lo + 0.05), min(hi, sd.hi - 0.05)
        if hi - lo < 0.8:
            return
        # near a corner of the house there are no steps to that end: they would go round it
        free = [free[0] and lo > sd.lo + 1.2, free[1] and hi < sd.hi - 1.2]
        self._flight(sd, lo, hi, 1.0, PLINTH_TOP - 0.06, A('ex_concrete', '#a09d95'), tuple(free))
        spots[sd.name].append((lo - 0.3, hi + 0.3, -3, 0.0))

    # ---- things of the survey
    def _wall_dormers(self):
        """The wide dormers of the spec: (side, a0, a1): their wall goes on from the facade, the eave stops before them."""
        out = []
        for ft in self.spec['features']:
            w = ft.get('w') or 0
            sd = Side(ft['side'], self.rect)
            if ft['kind'] == 'dormer' and w >= 2.0 and ft['side'] in self.main_planes and self.slope_of(ft['side']) >= 0.35:
                w = min(w, sd.len - 1.0)
                a = min(max(sd.at(ft['u']), sd.lo + w / 2 + 0.4), sd.hi - w / 2 - 0.4)
                if not any(s == ft['side'] and a0 < a + w / 2 + 0.3 and a - w / 2 < a1 + 0.3 for s, a0, a1 in out + [(b['side'], b['a0'], b['a1']) for b in self.bays]):
                    out.append((ft['side'], a - w / 2, a + w / 2))
        return out

    def _dormer(self, sd, u, w, gable=False):
        """A dormer in the slope over a facade: a wall with windows under a lean-to roof; nobody enters the attic."""
        T, span = self.slope_of(sd.name), self.run_of(sd.name)
        if sd.name not in self.main_planes or T < 0.35:
            self.notes.append(f'dormer on {sd.name} dropped: no steep slope')
            return
        big = next((q for q in self.dormers if q[0] == sd.name and q[1] < sd.at(u) < q[2]), None)
        t2 = 0.14
        if big:
            a0, a1, d0, ht = big[1], big[2], 0.0, min(2.35, (span - 0.3) * (T - t2) - 0.05)
        elif w and w >= 2.0:
            self.notes.append(f'dormer on {sd.name} dropped: no free place')
            return
        else:
            w = w or 1.5
            a = min(max(sd.at(u), sd.lo + w / 2 + 0.45), sd.hi - w / 2 - 0.45)
            a0, a1, d0, ht = a - w / 2, a + w / 2, 0.55, 1.25
        a, w = (a0 + a1) / 2, a1 - a0
        ys = self.eave + ROOF_T + T * d0                    # the slope of the house at the wall of the dormer
        ht = min(ht, (span - 0.25 - d0) * (T - t2))
        top, d1 = ys + ht, d0 + ht / (T - t2)               # d1: where the roofs meet
        if ht < 0.75 or any(q[0] - 0.4 < p[0] < q[1] + 0.4 and q[2] - 0.4 < p[1] < q[3] + 0.4 for q in self.chim for d in np.linspace(d0, d1, 4) for x in np.linspace(a0, a1, 4) for p in [sd.P(x, d, 0)]) \
                or any(b['side'] == sd.name and b['a0'] - 0.6 < a1 and a0 < b['a1'] + 0.6 for b in self.bays):
            self.notes.append(f'dormer on {sd.name} dropped: no free place')
            return
        g = self.geo['solid']
        mat = self.wall_mat if self.wood or big else A('ex_boards_v', self.spec['wall'].get('colour2') or '#8a7a60')
        if big and gable:
            made = self._gable_dormer(sd, a0, a1, mat)
            if made:
                lo, room = made
                fc = next(f for f in self.spec['facades'] if f['side'] == sd.name)
                end = a0 + 0.12
                for c, q, h in sorted((sd.at(q['u']), q['w'], q['h']) for q in fc['win'] if (q['type'] == 'attic' or q['floor'] >= self.storeys) and a0 + 0.3 < sd.at(q['u']) < a1 - 0.3) or [(a, min(1.3, w - 0.8), 1.2)]:
                    q = min(q, w - 0.6)
                    c = min(max(c, a0 + q / 2 + 0.25), a1 - q / 2 - 0.25)
                    y1 = min(lo + h, room(c - q / 2, c + q / 2))
                    if c - q / 2 > end and y1 - lo > 0.4:
                        self._flat_window(sd, c, q, lo, y1)
                        end = c + q / 2 + 0.25
                return
        s = 0.06                                            # the walls stand in the roof
        y0 = self.eave + 0.02 if big else ys - s            # the wall of the facade ends 2 cm over the eave
        sd.quad(g, a0, a1, d0, y0, top + 0.02, mat)
        slope = lambda q: self.eave + ROOF_T + T * q
        if big:                         # the ends of the eave on both sides
            for x, n in ((a0, 1), (a1, -1)):
                q = -EAVE_OUT
                pts = [sd.P(x, q, slope(q) - ROOF_T), sd.P(x, 0, slope(0) - ROOF_T), sd.P(x, 0, slope(0)), sd.P(x, q, slope(q))]
                g.poly(pts, A('ex_trim', '#8a8274' if not self.wood else self.spec['frame_colour']), (n, 0, 0) if sd.along_u else (0, n, 0))
        for x, n in ((a0, -1), (a1, 1)):
            pts = [sd.P(x, d0, y0), sd.P(x, d1, slope(d1) - s), sd.P(x, d1, top + t2 * (d1 - d0) + 0.02), sd.P(x, d0, top + 0.02)]
            g.poly(pts, mat, (n, 0, 0) if sd.along_u else (0, n, 0))
        e, th, d2 = 0.30 if big else 0.14, 0.07, d1 + 0.12
        r = lambda x, q, z: sd.P(x, q, top + t2 * (q - d0) + z)
        rs = self.spec['roof']
        cm, un = A('ex_roof_' + (rs['mat'] if rs['mat'] in ('metal', 'slate') else 'metal'), rs['colour']), A('ex_boards_h', '#8f8570')
        k16.hexa(g, [r(a0 - e, d0 - e, 0), r(a1 + e, d0 - e, 0), r(a1 + e, d2, 0), r(a0 - e, d2, 0), r(a0 - e, d0 - e, th), r(a1 + e, d0 - e, th), r(a1 + e, d2, th), r(a0 - e, d2, th)],
                 lambda key, fc, nh: cm if key == '+z' else un)
        u0, v0, u1, v1 = self.rect
        wall = {'street': (u0, v0 + d0, u1, v1), 'back': (u0, v0, u1, v1 - d0), 'left': (u0 + d0, v0, u1, v1), 'right': (u0, v0, u1 - d0, v1)}[sd.name]
        face = Side(sd.name, wall)
        lo, hi = (self.eave + 0.4, top - 0.35) if big else (ys + 0.16, top - 0.14)
        fc = next(f for f in self.spec['facades'] if f['side'] == sd.name)
        ws = [q for q in fc['win'] if (q['type'] == 'attic' or q['floor'] >= self.storeys) and a0 + 0.3 < sd.at(q['u']) < a1 - 0.3] if big else []
        end = a0 + 0.12
        for c, q, h in sorted((sd.at(q['u']), q['w'], q['h']) for q in ws) or [(a, 0.95 if not big else min(1.3, w - 0.8), 1.3)]:
            q = min(q, w - 0.5)
            c = min(max(c, a0 + q / 2 + 0.22), a1 - q / 2 - 0.22)
            if c - q / 2 > end:
                self._flat_window(face, c, q, max(lo, hi - h), hi)
                end = c + q / 2 + 0.25
        if big and any(q['floor'] >= self.storeys and a0 < sd.at(q['u']) < a1 for q in fc['balcony']) and w > 2.4:
            self._balcony(sd, dict(a0=a - 0.6, a1=a + 0.6), self.storeys)

    def _shutters(self, sd, holes, colour=None):
        """Board shutters beside the windows of a facade, open; none where another opening or the corner is near."""
        d = self.geo['deco']
        hs = [h for h in holes if h['side'] == sd.name]
        col = colour
        if not col:             # as the frames; white frames in a wooden wall: the wall, darker
            col = self.spec['frame_colour']
            if self.wood and min(int(col[i:i + 2], 16) for i in (1, 3, 5)) > 200:
                col = '#' + ''.join(f'{int(int(self.spec["wall"]["colour"][i:i + 2], 16) * 0.8):02x}' for i in (1, 3, 5))
        m, bat = A('ex_boards_v', col), A('ex_trim', col)
        for h in hs:
            if h['kind'] != 'win' or h['type'] in ('balcony_door', 'glass_block', 'shop'):
                continue
            w = min(0.62, (h['a1'] - h['a0']) / 2)
            e = 0.115 if self.spec['nalichnik'] else 0.02
            for s, a in ((-1, h['a0'] - e), (1, h['a1'] + e)):
                a0, a1 = sorted((a, a + s * w))
                if a0 < sd.lo + 0.16 or a1 > sd.hi - 0.16 or self._covered(sd, a0, a1) or \
                        any(q is not h and q['a0'] - e - 0.03 < a1 and a0 < q['a1'] + e + 0.03 and q['y0'] < h['y1'] and h['y0'] < q['y1'] for q in hs):
                    continue
                sd.box(d, a0, a1, -0.03, 0, h['y0'], h['y1'], m, skip=('in',))
                for y in (h['y0'] + 0.18, h['y1'] - 0.28):
                    sd.box(d, a0 + 0.02, a1 - 0.02, -0.048, -0.03, y, y + 0.1, bat, skip=('in',))
                self.taken.append((sd.name, a0, a1, h['y0'], h['y1']))

    def _ladder(self, sd, u):
        """A ladder for the chimney sweep on the slope over the facade, else a ladder on the wall up to the eave."""
        d = self.geo['deco']
        m = A('ex_metal', '#6d7072')
        main = self.main_planes.get(sd.name)
        a = min(max(sd.at(u), sd.lo + 0.7), sd.hi - 0.7)
        if main:
            T, span = self.slope_of(sd.name), self.run_of(sd.name)
            y = lambda q: self.eave + ROOF_T + T * q + 0.09
            ch = [(q[0] + q[1]) / 2 if sd.along_u else (q[2] + q[3]) / 2 for q in self.chim]
            if ch:                              # it leads to the chimney
                a = min(ch, key=lambda c: abs(c - a)) + 0.62
            if any(b['side'] == sd.name and b['a0'] - 0.8 < a < b['a1'] + 0.8 for b in self.bays) or a > sd.hi - 0.4:
                self.notes.append(f'ladder on {sd.name} dropped: no free place')
                return
            q0, q1 = -EAVE_OUT + 0.05, span - 0.22
            for x in (a - 0.2, a + 0.2):
                k16.beam(d, sd.P(x, q0, y(q0)), sd.P(x, q1, y(q1)), 0.035, 0.05, m)
                for q in (q0 + 0.3, q1 - 0.3):  # the feet on the slope
                    k16.beam(d, sd.P(x, q, y(q) - 0.02), sd.P(x, q, y(q) - 0.12), 0.024, 0.024, m)
            n = int((q1 - q0) * math.hypot(1, T) / 0.32)
            for i in range(1, n):
                q = q0 + (q1 - q0) * i / n
                k16.beam(d, sd.P(a - 0.2, q, y(q)), sd.P(a + 0.2, q, y(q)), 0.022, 0.022, m)
            return
        top = self._under(self.planes, *sd.P(a, 0, 0)[:2]) - 0.15 if self.planes else self.eave + 0.9
        if any(q[0] == sd.name and q[1] < a + 0.35 and a - 0.35 < q[2] for q in self.taken) or self._covered(sd, a - 0.4, a + 0.4):
            self.notes.append(f'ladder on {sd.name} dropped: no free place')
            return
        yg = self.ground_at(*sd.P(a, -0.2, 0)[:2]) + 1.6
        dp = -0.18
        for x in (a - 0.22, a + 0.22):
            sd.box(d, x - 0.018, x + 0.018, dp - 0.018, dp + 0.018, yg, top, m)
            for y in np.arange(yg + 0.3, top - 0.2, 1.4):
                sd.box(d, x - 0.012, x + 0.012, dp + 0.018, 0, float(y), float(y) + 0.024, m, skip=('in', 'out'))
        for y in np.arange(yg + 0.15, top - 0.1, 0.3):
            sd.box(d, a - 0.202, a + 0.202, dp - 0.011, dp + 0.011, float(y), float(y) + 0.022, m, skip=('lo', 'hi'))

    def _letterbox(self, sd, a):
        d = self.geo['deco']
        col = A('ex_metal', ('#3a5a78', '#4f6a4a', '#7a3a2e')[int(h01(self.bid, 'post') * 3)])
        y = 1.05
        sd.box(d, a - 0.16, a + 0.16, -0.10, 0, y, y + 0.36, col, skip=('in',))
        sd.box(d, a - 0.17, a + 0.17, -0.115, 0, y + 0.36, y + 0.385, col, skip=('in',))
        sd.box(d, a - 0.11, a + 0.11, -0.104, -0.10, y + 0.27, y + 0.295, A('ex_metal', '#1e2224'), skip=('in',))
        self._text(d, sd, a, y + 0.10, 0.10, 'PASTS', A('ex_trim', '#f0eee4'), depth=-0.1035, width=0.22)
