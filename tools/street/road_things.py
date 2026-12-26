"""Marks and things of the roads: zebras and lines, lamps, poles, signs, railings.

The scan says WHERE a thing stands: an echo at a height where nothing else is (a lamp head 8-12 m over the edge of the road, a
column under wires, a plate that throws the light back at 2-4 m). The photos say WHAT it is (survey_roads.py). A place that
the scan shows and that no photo named yet goes to `<workspace>/.street/roads/candidates.json`: capture views for route.py.
A `Things` has `marks` and `things` as {tile: [row]}.
"""
import collections, json, math, os, sys, zlib

import warnings

import numpy as np

warnings.filterwarnings("ignore", message="Mean of empty|All-NaN")

import road_place
import road_measure as M
import road_rasters as R
from road_map import late, length, runs

WHITE = '#e6e6e0'
CANDIDATES = os.path.join(R.OUT, 'candidates.json')
KEEP = 0.35                                 # m: nothing stands nearer to the carriageway


FILL = 30.0                 # m: how far the word of a photo about the painted lines reaches beyond its 25 m


def tile_of(p):
    return int((p[0] - R.X0) // R.SIDE), int((p[1] - R.Z0) // R.SIDE)


def yaw_of(dx, dz):
    return round(math.degrees(math.atan2(dx, dz)) % 360, 1) % 360


def chance(*key):
    return (zlib.crc32(':'.join(map(str, key)).encode()) & 0xffffffff) / 2 ** 32


class Things:
    def __init__(self, m, w, photos):
        import shapely
        import shapely.ops  # noqa: F401
        from shapely import STRtree
        self.m, self.w, self.photos, self.r = m, w, photos, m.r
        self.marks, self.things, self.spare = (collections.defaultdict(list) for _ in range(3))
        self.want = set(m.tiles)
        self.isles = [g for g, *_ in m.isles]
        self.itree = STRtree(self.isles)
        self.house = m.looks.solid
        self.used = {}                                      # id -> row
        self.lines()
        self.named()
        for t in m.tiles:
            self.scan(t)
        self.railings()
        self.photo_rails()
        self.features()
        for rows in self.things.values():
            rows.sort(key=lambda q: q['id'])
        if m.whole:
            with open(CANDIDATES, 'w', encoding='utf-8') as f:
                json.dump({f'{i}_{j}': v for (i, j), v in sorted(self.spare.items())}, f)

    # ---------------------------------------------------------------- marks
    def mark(self, kind, wear, source, pts=None, ring=None, w=None, **more):
        q = np.array(pts if pts is not None else ring, float)
        t = tile_of(q.mean(0))
        if t not in self.want:
            return
        r2 = lambda a: [[round(float(x), 2), round(float(z), 2)] for x, z in a]
        self.marks[t].append(dict(kind=kind, **({'pts': r2(q)} if pts is not None else {'ring': r2(q)}), **({'w': w} if w else {}), wear=wear, source=source, **more))

    def line(self, kind, wear, source, pts, w):
        """A line is cut at the borders of the tiles."""
        import shapely
        g = shapely.LineString(pts)
        if g.length < 0.5:
            return
        x0, z0, x1, z1 = g.bounds
        for i in range(tile_of((x0, z0))[0], tile_of((x1, z1))[0] + 1):
            for j in range(tile_of((x0, z0))[1], tile_of((x1, z1))[1] + 1):
                a, b = R.X0 + i * R.SIDE, R.Z0 + j * R.SIDE
                for p in shapely.get_parts(g.intersection(shapely.box(a, b, a + R.SIDE, b + R.SIDE))):
                    if p.geom_type == 'LineString' and p.length > 0.5:
                        self.mark(kind, wear, source, pts=np.array(p.simplify(0.03).coords), w=w)

    def lines(self):
        import shapely
        self.zebras = []
        with open(os.path.join(road_place.DETAIL, 'roads_hand.json'), encoding='utf-8') as f:
            self.crossings = shapely.MultiPoint(json.load(f)['zebras'])
        foot = [l for l in self.m.links if l.cls == 'path' and l.tags.get('footway') == 'crossing']
        ftree, painted = shapely.STRtree([shapely.LineString(l.pts) for l in foot]), []
        for l in self.m.links:
            if l.cls not in ('main', 'street') or l.n not in self.m.of or not self.m.near(l.pts):
                continue
            m, s0, s1, turned = self.m.of[l.n]
            k = np.flatnonzero((m.t >= s0) & (m.t <= s1))
            if len(k) < 8:
                continue
            paved = np.median(m.core['it'][k]) < 105
            if not paved:
                continue
            half = (m.l - m.r)[k] / 2
            mid = ((m.l + m.r) / 2)[k]
            u = np.linspace(-0.8, 0.8, 17)
            off = mid[:, None] + half[:, None] * u
            X, Z = m.c[k, :1] + m.norm[k, :1] * off, m.c[k, 1:] + m.norm[k, 1:] * off
            self.r.along(m.c[k], 12)
            L = self.m.looks.at(X, Z)
            it, light = L['it'], L['light'].copy()
            isles = self.itree.query(shapely.points(X.ravel(), Z.ravel()), 'intersects')[0]
            it.ravel()[isles], light.ravel()[isles] = np.nan, np.nan
            self.zebra(l, m, k, it, light, mid, half, ftree)
            if not l.level:
                painted.append((l, m, k, mid, half))
        self.seen_crossings()
        for q in painted:                                   # the lines stop at the crossings
            self.centre(*q)
        for x, z, r in self.m.rounds:
            self.ring(x, z, r)

    def ring(self, x, z, r):
        """The lines of a roundabout at the mouths of its arms (solid before the splitter island, broken at both sides) and the striped plates on its island."""
        import shapely
        p = shapely.Point(x, z)
        g = next((g for g, _ in self.m.knots if g.contains(p)), None)
        if g is None:
            return
        n = 720
        a = np.arange(n) * 2 * math.pi / n
        out = np.full(n, 60.0)
        for i, t in enumerate(a):                           # the free distance from the middle to the outline
            hit = shapely.LineString([(x + math.cos(t) * r, z + math.sin(t) * r), (x + math.cos(t) * 60, z + math.sin(t) * 60)]).intersection(g.boundary)
            if not hit.is_empty:
                out[i] = p.distance(hit)
        edge = float(np.percentile(out, 15))
        roll = int(np.argmin(out))
        out, a = np.roll(out, -roll), np.roll(a, -roll)
        at = lambda i, q: (x + math.cos(a[i]) * q, z + math.sin(a[i]) * q)
        isle = np.array([self.island(*at(i, edge + 2.0)) is not None for i in range(n)])
        for i, j in runs(out > edge + 1.2):
            if (j - i) * edge * 2 * math.pi / n < 4:
                continue
            on = np.flatnonzero(isle[i:j]) + i
            b, c = (int(on[0]), int(on[-1]) + 1) if len(on) else ((i + j) // 2,) * 2
            arc = lambda u, v: [at(k, edge - 0.1) for k in (*range(u, v, 4), v - 1)]
            # traffic keeps to the right: it comes in at the side of the smaller angle (x right, z down) and leaves at the other one
            for kind, u, v, w in (('give_way', i, b, 0.3), ('edge', b, c, 0.12), ('lane', c, j, 0.12)):
                if (v - u) * edge * 2 * math.pi / n > 1.0:
                    self.line(kind, 1, 'rule', arc(u, v), w)
            if b - i > 8:
                k = (i + b) // 2
                self.put('sign', *at(k, r - 0.8), yaw_of(math.cos(a[k]), math.sin(a[k])), 1.1, 'rule', code='906', dir='r', post='steel')

    def zebra(self, l, m, k, it, light, mid, half, ftree):
        """A band of 4 m across the road that is much brighter, in the scan and in the photo."""
        import shapely
        from scipy.ndimage import median_filter, uniform_filter1d
        n = len(k)
        if n < 12 or not np.isfinite(it).any():
            return
        row = lambda v: np.nan_to_num(np.nanmean(v, 1), nan=float(np.nanmedian(v)))
        a, b = row(it), row(light)
        A = uniform_filter1d(a, 3, mode='nearest') - median_filter(a, min(n, 31), mode='nearest')
        B = uniform_filter1d(b, 3, mode='nearest') - median_filter(b, min(n, 31), mode='nearest')
        score = np.clip(A / 24, -1, 2) + 0.5 * np.clip(B / 14, -1, 2)
        near = np.zeros(n)
        P = m.c[k]
        for q, i in enumerate(P):
            if len(ftree.query(shapely.Point(i).buffer(3.0), 'intersects')):
                near[q] = 0.8
        score = score + near
        s = m.t[k] - m.t[k[0]]                              # not in the middle of a junction
        e0, e1 = (self.m.ends[l.n, e].cut * 0.45 for e in ((1, 0) if self.m.of[l.n][3] else (0, 1)))
        score[(s < e0) | (s > s[-1] - e1)] = -1
        done = np.zeros(n, bool)
        for q in np.argsort(-score):
            if score[q] < 1.55 or done[q] or q < 2 or q > n - 3:
                continue
            # as wide as the road: a car or a patch lies on one lane only
            wide = np.nanmean(it[max(0, q - 1):q + 2] - np.nanmedian(it, 0), 0) if np.isfinite(it).any() else np.zeros(17)
            if np.mean(np.nan_to_num(wide) > 8) < 0.6 and near[q] == 0:
                continue
            done[max(0, q - 14):q + 15] = True
            c, nn, d = m.c[k[q]], m.norm[k[q]], m.dir[k[q]]
            if self.crossings.distance(shapely.Point(c)) > 8:     # the scan is years younger, and sun between trees looks the same: a photo must show it
                continue
            self.cross(l, c, nn, d, mid[q], half[q], 'lidar')

    def seen_crossings(self):
        """The crossings that a photo shows and the scan does not: across the nearest street."""
        import shapely
        for p in shapely.get_parts(self.crossings):
            at, best = (p.x, p.y), (6.0,)
            if any(math.dist(at, z[0]) < 8.5 for z in self.zebras):
                continue
            for l in self.m.links:
                if l.cls not in ('main', 'street') or l.level or l.n not in self.m.of or not self.m.near(l.pts):
                    continue
                m, s0, s1, _ = self.m.of[l.n]
                k = np.flatnonzero((m.t >= s0) & (m.t <= s1))
                if len(k):
                    far = np.hypot(*(m.c[k] - at).T)
                    q = int(np.argmin(far))
                    best = min(best, (float(far[q]), l.n, l, m, k[q]), key=lambda v: v[:2])
            if len(best) > 1:
                _, _, l, m, q = best
                self.cross(l, m.c[q], m.norm[q], m.dir[q], (m.l[q] + m.r[q]) / 2, (m.l[q] - m.r[q]) / 2, 'photo')

    def cross(self, l, c, nn, d, mid, half, source):
        import shapely
        lo, hi = mid - half + 0.35, mid + half - 0.35
        band = shapely.Polygon([c + nn * hi - d * 2, c + nn * hi + d * 2, c + nn * lo + d * 2, c + nn * lo - d * 2])
        isles = [self.isles[i].buffer(0.2) for i in self.itree.query(band, 'intersects')]
        axis = lambda o: c + nn * o
        free = shapely.LineString([axis(hi), axis(lo)])
        if isles:
            free = free.difference(shapely.unary_union(isles))
        for g in shapely.get_parts(free):
            if g.length < 2.2:
                continue
            e = [np.array(p) for p in (g.coords[0], g.coords[-1])]
            ring = [e[0] - d * 2, e[0] + d * 2, e[1] + d * 2, e[1] - d * 2]
            self.mark('zebra', 1, source, ring=ring)
        self.zebras.append((c, l, d, nn, lo, hi))

    def painted(self, l, m, k):
        """What the photos say about the lines at the stations k of a link: (centre, left edge, right edge), left and right as in the profile.
        '' = no photo tells. A gap of at most FILL metres between two photos takes the word of the nearer one."""
        at, _ = self.w.road_run(l, 0, None)
        _, s0, s1, turned = self.m.of[l.n]
        s = at + (s1 - m.t[k] if turned else m.t[k] - s0)
        rows = [r for r in self.photos.rows.get(l.road['id'], {}).values() if r.get('centre') or r.get('edges') or r['road'].get('marking')]
        fill = [FILL, FILL]
        if l.cls == 'main':                                 # a main road that has the same lines at most of its photos has them between the photos too
            for n, key in enumerate(('centre', 'edges')):
                n_ = collections.Counter(r[key] for r in rows if r.get(key))
                if sum(n_.values()) > 2 and max(n_.values()) >= 0.7 * sum(n_.values()):
                    fill[n] = 1e9
        out = np.full((3, len(k)), '', dtype='U6')
        far = np.full((2, len(k)), np.inf)
        for r in rows:
            d = np.maximum(np.maximum(r['s0'] - s, s - r['s1']), 0)
            mark = r['road'].get('marking')
            line = r.get('centre') or {'centre_dashed': 'dashed', 'centre_solid': 'solid', 'none': 'none', 'zebra': None}.get(mark)
            edge = r.get('edges') or ('both' if mark == 'edge_lines' else None)
            if line:
                q = (d < far[0]) & (d <= fill[0])
                out[0, q], far[0, q] = line, d[q]
            if edge:
                q = (d < far[1]) & (d <= fill[1])
                left, right = edge in ('left', 'both'), edge in ('right', 'both')
                out[1, q], out[2, q], far[1, q] = 'yes' if (right if turned else left) else 'no', 'yes' if (left if turned else right) else 'no', d[q]
        return out

    def goes_on(self, l, end):
        """Does the road pass its node at this end, with nothing but smaller side roads there?"""
        rank = ('main', 'street', 'service', 'track')
        arms = [(o, e) for o, e in self.m.nodes[l.a if end == 0 else l.b] if (o.n, e) != (l.n, end)]
        mine = self.m.of[l.n][0]
        on = [o for o, _ in arms if o.n in self.m.of and self.m.of[o.n][0] is mine and not o.ring]
        other = [o for o, _ in arms if not (o.n in self.m.of and self.m.of[o.n][0] is mine)]
        return len(on) == 1 and all(o.cls in rank and rank.index(o.cls) > rank.index(l.cls) or o.cls == 'street' == l.cls and not o.road['name'] for o in other)

    def centre(self, l, m, k, mid, half):
        """The lines along the road. The photos of 2011 say which there are, the picture from above (where it shows a bright ridge) where the middle one runs."""
        width = float(np.median(half) * 2)
        said, left, right = self.painted(l, m, k)
        u = np.arange(-1.6, 1.61, 0.2)
        a, b = self.m.ends[l.n, 0].cut, self.m.ends[l.n, 1].cut
        s = m.t[k] - m.t[k[0]]
        ln = s[-1]
        a, b = (b, a) if self.m.of[l.n][3] else (a, b)
        on = (s > a) & (s < ln - b)
        if on.sum() < 6:
            return
        go = [self.goes_on(l, e) for e in ((1, 0) if self.m.of[l.n][3] else (0, 1))]
        run = (s > (-1 if go[0] else a)) & (s < (ln + 1 if go[1] else ln - b))     # the middle line passes the mouth of a side road
        stop = np.zeros(len(k), bool)
        near = np.zeros(len(k), bool)
        for z, zl, *_ in self.zebras:
            if zl is l:
                gap = np.hypot(*(m.c[k] + m.norm[k] * mid[:, None] - z).T)
                stop |= gap < 2.6
                near |= gap < 18
        for sg, side in ((1, left), (-1, right)):
            e = m.c[k] + m.norm[k] * (mid + sg * (half - 0.35))[:, None]
            for p, q in runs(on & ~stop & (side == 'yes')):
                if q - p > 3:
                    self.line('edge', 1, 'photo', e[p:q], 0.12)
        if l.oneway or width < (5.0 if np.isin(said, ('dashed', 'solid')).any() else 5.6):
            return
        off = mid[:, None] + u
        X, Z = m.c[k, :1] + m.norm[k, :1] * off, m.c[k, 1:] + m.norm[k, 1:] * off
        v = M.smooth(np.nan_to_num(self.m.looks.at(X, Z)['light']).astype(np.float32), 5)
        ridge = v - (np.roll(v, 3, 1) + np.roll(v, -3, 1)) / 2
        best = np.argmax(np.median(ridge[on][:, 3:-3], 0)) + 3
        lift = float(np.median(ridge[on][:, best]))
        seen = lift >= 2.2 and on.sum() >= 12
        if not seen and not np.isin(said, ('dashed', 'solid')).any():
            return
        c = m.c[k] + m.norm[k] * (mid + (u[best] if seen else 0))[:, None]
        solid = near.copy()
        if ln > 60 and l.cls == 'main':
            solid |= (s < a + 18) & (not go[0]) | (s > ln - b - 18) & (not go[1])
        solid = (solid & (said != 'dashed')) | (said == 'solid') | (near & (said == 'dashed'))
        draw = run & ((said == 'dashed') | (said == 'solid') | ((said == '') & seen))
        for kind, sel in (('centre_solid', draw & solid & ~stop), ('centre_dash', draw & ~solid & ~stop)):
            for p, q in runs(sel):
                if q - p > 3:
                    self.line(kind, 2 if seen and lift < 6 else 1, 'photo' if (said[p:q] != '').any() else 'ortho', c[p:q], 0.12)

    # ---------------------------------------------------------------- things
    def put(self, kind, x, z, yaw, h, source, **more):
        t = tile_of((x, z))
        q = f'{kind}:{x:.0f}_{z:.0f}'
        if kind not in ('manhole', 'drain', 'railing', 'guardrail') and self.on_road(x, z):
            return None
        if t not in self.want or q in self.used:
            return None
        row = dict(id=q, kind=kind, x=round(float(x), 2), z=round(float(z), 2), yaw=yaw, h=round(float(h), 1), source=source, **more)
        self.used[q] = row
        self.things[t].append(row)
        return row

    def on_road(self, x, z):
        import shapely
        p = shapely.Point(x, z)
        return len(self.m.htree.query(p.buffer(0.15), 'intersects')) > 0 and self.island(x, z) is None

    def nearest(self, x, z, far=12.0):
        """(distance to the carriageway, negative on it; the nearest point of its edge; the number of the shape)."""
        import shapely
        p = shapely.Point(x, z)
        best = None
        for k in self.m.htree.query(p.buffer(far)):
            if self.m.rank[k] in ('service', 'track') and best and best[0] < 6:
                continue
            g = self.m.hard[k]
            d = g.boundary.distance(p)
            inside = g.contains(p)
            d = -d if inside else d
            if best is None or d < best[0]:
                best = (d, k)
        if best is None:
            return None
        e = shapely.ops.nearest_points(self.m.hard[best[1]].boundary, p)[0]
        return best[0], (e.x, e.y), best[1]

    def island(self, x, z):
        import shapely
        return next((self.isles[k] for k in self.itree.query(shapely.Point(x, z), 'intersects')), None)

    def beside(self, x, z, gap=0.6):
        """The place beside the carriageway for a thing that the scan puts over it; None when it is too far on the road."""
        import shapely
        if self.island(x, z) is not None:
            return x, z
        for _ in range(4):
            q = self.nearest(x, z)
            if q is None or q[0] >= KEEP:
                return x, z
            (ex, ez), d = q[1], q[0]
            if d < -4.5:
                return None
            ux, uz = (ex - x, ez - z) if d < 0 else (x - ex, z - ez)
            n = math.hypot(ux, uz)
            if n < 1e-6:
                return None
            x, z = ex + ux / n * gap, ez + uz / n * gap
        q = self.nearest(x, z)
        return (x, z) if q is None or q[0] >= KEEP else None

    def way(self, x, z, far=25.0):
        """(link, direction of the road there, 1 = the thing stands to its left)."""
        import shapely
        best = None
        if not hasattr(self, 'ways'):
            self.ways = [l for l in self.m.links if l.cls != 'path' and l.n in self.m.of]
            self.wtree = shapely.STRtree([shapely.LineString(l.pts) for l in self.ways])
        for i in self.wtree.query(shapely.Point(x, z).buffer(far)):
            l = self.ways[i]
            m, s0, s1, turned = self.m.of[l.n]
            k = np.flatnonzero((m.t >= s0) & (m.t <= s1))
            if not len(k):
                continue
            c = m.c[k]
            d = np.hypot(c[:, 0] - x, c[:, 1] - z)
            i = int(np.argmin(d))
            v = d[i] + {'main': 0, 'street': 1, 'service': 4, 'track': 5}[l.cls]
            if best is None or v < best[0]:
                sg = (x - c[i, 0]) * m.norm[k[i], 0] + (z - c[i, 1]) * m.norm[k[i], 1]
                best = (v, l, m.dir[k[i]], 1 if sg > 0 else -1)
        return best[1:] if best else None

    def named(self):
        """What survey_roads.py read from the photos, at the places that the scan gave it; the scan does not put them again."""
        self.said = [tuple(q) for q in self.photos.drop]
        lamps = collections.Counter()
        with open(os.path.join(road_place.DETAIL, 'roads_hand.json'), encoding='utf-8') as f:
            allow = {(a['photo'], a['code']) for a in json.load(f)['allow']}
        self.place = road_place.Place([b['pts'] for b in self.m.town['buildings']], road_place.fences(), self.w.solid(), [l.pts for l in self.m.links if l.cls != 'path'])
        for t in self.alone(self.photos.things):
            at = self.beside(t['x'], t['z'], gap=0.6)
            free = (t.get('photos') or [''])[0], t.get('code')
            code = None if free in allow else t.get('code')     # a person saw that it stands so: it may look away from the traffic of the map
            spot = at and self.place(t['kind'], *at, t['yaw'], code, road=self.island(*at) is None)
            eye = self.photos.eyes.get(t['photos'][0]) if len(t.get('photos', [])) == 1 else None      # more photos: the scan gave the place
            if not spot and eye:
                spot = self.place.along(eye, t['kind'], t['x'], t['z'], t['yaw'], code)
                if spot:
                    print(f'  {t["id"]} moved {math.dist(spot[:2], (t["x"], t["z"])):.1f} m along its line of sight')
            if not spot:
                print(f'  no free place for {t["id"]}')
                continue
            at, yaw = spot[:2], spot[2]
            row = {k: v for k, v in t.items() if k not in ('id', 'kind', 'x', 'z', 'yaw', 'h', 'source')}
            if self.put(t['kind'], *at, yaw, t['h'], t['source'], **row):
                self.said.append((t['x'], t['z']))
            if t['kind'] == 'lamp':
                w = self.way(*at)
                lamps[w[0].road['id'] if w else None, t['post'], t['arms'], t['head']] += 1
        self.lamps = {}                                     # one street has one kind of lamp
        for (rid, *kind), n in sorted(lamps.items(), key=lambda v: (v[1], str(v[0]))):
            self.lamps[rid] = kind

    @staticmethod
    def alone(things):
        """Without the second word on one sign: the rays of two photos end some metres from each other. The sign that more photos saw stays."""
        kept = []
        for t in sorted(things, key=lambda t: (len(t.get('photos', [])) < 2, t['id'])):
            twin = t['kind'] == 'sign' and len(t['photos']) == 1 and any(
                o['kind'] == 'sign' and o.get('code') == t.get('code') and math.dist((t['x'], t['z']), (o['x'], o['z'])) < 7 and not set(t['photos']) & set(o['photos']) for o in kept)
            if not twin:
                kept.append(t)
        return kept

    def post_near(self, x, z):
        """The poles of one line are alike: the word of the nearest pole that a photo showed."""
        d, post = min(((math.dist((x, z), (t['x'], t['z'])), t['post']) for t in self.photos.things if t['kind'] == 'pole' and t.get('post') in ('wood', 'concrete')), default=(1e9, None))
        return post if d < 150 else None

    def scan(self, t):
        import shapely
        from scipy.ndimage import label
        from scipy.spatial import cKDTree
        x0, z0 = R.X0 + t[0] * R.SIDE, R.Z0 + t[1] * R.SIDE
        o = self.r.loose(x0 - 16, z0 - 16, x0 + R.SIDE + 16, z0 + R.SIDE + 16)
        low = o[(o['h'] > 0.3) & (o['h'] <= 1.4)]
        o = o[(o['h'] > 1.4) & (o['h'] < 20)]
        if len(o) < 3:
            return
        P, h = np.c_[o['x'], o['z']], o['h']
        T, G = cKDTree(P), cKDTree(np.c_[low['x'], low['z']]) if len(low) else None
        cells = np.zeros((2 * (R.SIDE + 32),) * 2, bool)    # what stands together: echoes in neighbouring cells of 0.5 m
        i, j = ((P[:, 1] - z0 + 16) * 2).astype(int), ((P[:, 0] - x0 + 16) * 2).astype(int)
        cells[i, j] = True
        lab, n = label(cells, np.ones((3, 3)))
        lab = lab[i, j] - 1
        size = np.bincount(lab)
        order = np.argsort(lab, kind='stable')
        cut = np.r_[0, np.cumsum(size)]
        spots = []
        for c in range(n):
            if size[c] > 70:
                continue
            a = order[cut[c]:cut[c + 1]]
            if np.ptp(P[a], 0).max() < 3.4:
                spots.append((P[a].mean(0), float(h[a].max()), a))
        if spots:                                           # only what stands beside a road
            by_road = np.unique(self.m.htree.query(shapely.points([s[0] for s in spots]), 'dwithin', distance=11.0)[0])
        if not spots or not len(by_road):
            return
        C, H = np.array([s[0] for s in spots]), np.array([s[1] for s in spots])
        near = cKDTree(C)
        tall = cKDTree(P[(h > 3)]) if (h > 3).any() else None
        poles = []
        for c, top, a in (spots[k] for k in by_road):
            if not (x0 <= c[0] < x0 + R.SIDE and z0 <= c[1] < z0 + R.SIDE):
                continue
            q = self.nearest(*c)
            if q is None or q[0] > 11 or any(math.dist(c, p) < 2.5 for p in self.said):
                continue
            island = self.island(*c)
            hh = h[a]
            # a column: echoes one above the other
            foot = a[hh < top - 1.2]
            column = top > 5 and top - hh.min() > 2.2 and len(foot) >= 2 and np.ptp(P[foot], 0).max() < 1.1
            near_ = [k for k in near.query_ball_point(c, 16) if abs(H[k] - top) < 1.0 and math.dist(C[k], c) > 1.2]
            v = [(C[k] - c) / max(math.dist(C[k], c), 1e-6) for k in near_]
            wire = any(float(p @ q_) < -0.985 for i, p in enumerate(v) for q_ in v[i + 1:]) or (o['c'][a] == 14).mean() > 0.4
            green = len(T.query_ball_point(c, 3.0)) - len(a)
            main = self.m.rank[q[2]]
            if 5.8 < top < 13.5 and (column or not wire) and green < 10 and q[0] < 6:
                base = P[foot].mean(0) if column else c
                lamp = main == 'main' and not wire
                if not column and not (lamp and -4.5 < q[0] < 2.5 and (len(a) >= 2 or o['i'][a].max() > 60)):
                    continue
                if island is None:
                    base = self.beside(*base)
                if base is None or self.house(np.array([base[0]]), np.array([base[1]]))[0]:
                    continue
                e = q[1]
                yaw = yaw_of(e[0] - base[0], e[1] - base[1]) if island is None else 0
                if lamp:
                    tip = P[a][hh > top - 0.8]
                    reach = float(np.clip(np.hypot(*(tip - np.array(base)).T).max(), 0.6, 3.0))
                    w = self.way(*base)
                    post, arms, head = self.lamps.get(w[0].road['id'] if w else None, ('steel' if top > 8.5 else 'concrete', 1, 'sodium'))
                    self.put('lamp', *base, yaw, max(6.0, top), 'lidar', post=post, arms=arms, reach=round(reach, 1), head=head, lit=head != 'none')
                else:
                    row = self.put('pole', *base, yaw, top, 'lidar', post=self.post_near(*base) or ('wood' if chance('pole', round(base[0]), round(base[1])) < 0.6 else 'concrete'), wires=[])
                    if row:
                        poles.append(row)
            elif 1.9 < top < 4.7 and np.ptp(P[a], 0).max() < 1.3 and len(a) <= 14 and green < 3 and (q[0] < 4.5 or island is not None):
                bush = len(G.query_ball_point(c, 0.9)) if G else 0
                strong = float(np.median(o['i'][a])) > 95
                lone = not (strong or len(a) >= 2)          # one weak echo beside the curb: a place to look at, no sign yet
                if bush > 3 or lone and (bush or green or main != 'main' or abs(q[0]) > 1.6 and island is None) or self.house(np.array([c[0]]), np.array([c[1]]))[0]:
                    continue
                at = c if island is not None else self.beside(*c, gap=0.5)
                if at is None or q[0] < -1.0 and island is None:
                    continue
                if lone:
                    w = self.way(*at)
                    self.spare[tile_of(at)].append(dict(kind='sign', x=round(float(at[0]), 2), z=round(float(at[1]), 2), h=round(top, 1), strong=False, yaw=yaw_of(*(w[1] * w[2])) if w else 0.0))
                    continue
                self.sign(at, top, strong, island)
        self.wires(poles, o)

    def sign(self, at, top, strong, island):
        """A plate on a post. Its number comes from a photo, else from what stands here by the rules."""
        x, z = map(float, at)
        w = self.way(x, z)
        if not w:
            return
        if island is not None and any(math.dist((x, z), q[:2]) < q[2] for q in self.m.rounds):
            return                                          # the plates on the round island stand already (`ring`)
        l, d, left = w
        face = d if left > 0 else -d                        # traffic keeps to the right: the plate looks at who comes on this side
        yaw, code, second = yaw_of(*face), None, None
        for c, zl, zd, nn, lo, hi in self.zebras:
            if math.dist((x, z), c + nn * (lo if left < 0 else hi)) < 5.0 or island is not None and math.dist((x, z), c) < 5:
                code = '535'
        if code is None and island is not None and island.area < 150:
            code, second = '412', '906'                     # the nose of a splitter island: pass on either side
        if code is None and island is None and self.m.nodes:
            for e, node in ((0, l.a), (1, l.b)):
                if any(a.ring for a, _ in self.m.nodes[node]) and not l.ring and math.dist((x, z), node) < self.m.ends[l.n, e].cut + 8:
                    towards = M.heading(l, e)
                    if face[0] * towards[0] + face[1] * towards[1] > 0.5:
                        code, second = '206', '409'
        if code:
            self.put('sign', x, z, yaw, max(2.2, min(top, 3.8)), 'lidar', code=code, post='steel', **({'second': second} if second else {}))
        else:
            self.spare[tile_of((x, z))].append(dict(kind='sign', x=round(x, 2), z=round(z, 2), h=round(top, 1), strong=bool(strong), yaw=yaw))

    def wires(self, poles, o):
        """Wires between two poles where the scan has echoes on the line between them."""
        w = o[(o['h'] > 4.5) & (o['h'] < 13)]
        if len(poles) < 2 or len(w) < 3:
            return
        W = np.c_[w['x'], w['z']]
        for i, a in enumerate(poles):
            for b in poles[i + 1:]:
                p, q = np.array([a['x'], a['z']]), np.array([b['x'], b['z']])
                ln = math.dist(p, q)
                if not 14 < ln < 62:
                    continue
                u = (q - p) / ln
                s = (W - p) @ u
                off = np.abs((W - p) @ np.array([u[1], -u[0]]))
                hit = (s > 1.5) & (s < ln - 1.5) & (off < 0.7)
                parts = np.unique((s[hit] / (ln / 6)).astype(int))
                if len(parts) >= 3:
                    a['wires'].append(b['id'])
                    b['wires'].append(a['id'])
        for a in poles:
            a['wires'] = sorted(a['wires'])[:12]

    def railings(self):
        """Low rows of echoes along the curb of a main road."""
        import shapely
        for k, g in enumerate(self.m.hard):
            if self.m.rank[k] != 'main' or g.is_empty:
                continue
            for part in shapely.get_parts(g):
                ring = part.exterior
                x0, z0, x1, z1 = ring.bounds
                if not any((i, j) in self.want for i in range(tile_of((x0, z0))[0], tile_of((x1, z1))[0] + 1) for j in range(tile_of((x0, z0))[1], tile_of((x1, z1))[1] + 1)):
                    continue
                o = self.r.loose(x0 - 3, z0 - 3, x1 + 3, z1 + 3)
                o = o[(o['h'] > 0.35) & (o['h'] < 1.35)]
                if len(o) < 8:
                    continue
                pts = shapely.points(o['x'], o['z'])
                d = shapely.distance(ring, pts)
                sel = (d > 0.15) & (d < 2.4) & ~shapely.contains_xy(part, o['x'], o['z'])
                if sel.sum() < 8:
                    continue
                o, d, s = o[sel], d[sel], shapely.line_locate_point(ring, pts[sel])
                n = int(ring.length) + 1
                D = np.arange(0.2, 2.3, 0.2)
                hit = np.zeros((n, len(D)))
                for q, e in enumerate(D):
                    b = np.abs(d - e) < 0.28
                    hit[:, q] = np.bincount(s[b].astype(int), minlength=n)[:n] > 0
                from scipy.ndimage import uniform_filter1d
                j = M.viterbi(-(uniform_filter1d(hit, 5, axis=0, mode='wrap')), 0.5, 1)
                dense = uniform_filter1d(hit[np.arange(n), j], 9, mode='wrap')
                wild = uniform_filter1d(np.bincount(s.astype(int), minlength=n)[:n].astype(float), 9, mode='wrap')      # a hedge has far more echoes
                on = (dense > 0.45) & (wild < 5)
                for a, b in runs(~on):                      # a car or a bush hides a part of it
                    if a and b < n and b - a < 9 and (wild[a:b] < 9).all():
                        on[a:b] = True
                for a, b in runs(on):
                    if b - a < 9:
                        continue
                    at = np.arange(a, b)
                    E = np.array([ring.interpolate(float(v)).coords[0] for v in at])
                    e = M.smooth(D[j[a:b]], 3)
                    T = np.gradient(E, axis=0)
                    T /= np.maximum(np.hypot(*T.T), 1e-9)[:, None]
                    N = np.c_[T[:, 1], -T[:, 0]]
                    if part.contains(shapely.Point(E[len(E) // 2] + N[len(E) // 2] * 0.2)):
                        N = -N
                    Q = E + N * np.maximum(e, 0.3)[:, None]
                    Q = np.c_[M.smooth(Q[:, 0], 1.5), M.smooth(Q[:, 1], 1.5)]
                    line = shapely.LineString(Q).simplify(0.08)
                    c = line.interpolate(0.5, normalized=True)
                    if self.house(np.array([c.x]), np.array([c.y]))[0]:
                        continue
                    from roads import curb_step
                    low = np.median(curb_step(self.r, E, 1 if part.contains(shapely.Point(E[len(E) // 2] + np.c_[-T[:, 1], T[:, 0]][len(E) // 2] * 0.2)) else -1)) < 0.05
                    self.put('guardrail' if low else 'railing', c.x, c.y, 0, 0.75 if low else 1.0, 'lidar', pts=[[round(x, 2), round(z, 2)] for x, z in line.coords], colour='#9aa0a2' if low else WHITE)

    def photo_rails(self):
        """The railings that a photo showed: 0.45 m behind the curb, open where a foot way, a yard or another road meets it."""
        import shapely
        with open(os.path.join(road_place.DETAIL, 'roads_hand.json'), encoding='utf-8') as f:
            self.barriers = set(json.load(f)['guardrails'])         # roads whose photos show a steel crash barrier, not the rail of a sidewalk
        for g, j in self.m.knots:
            q = self.photos.spots.get(f'jct:{j["at"][0]:.0f}_{j["at"][1]:.0f}')
            if not q or 'railing' not in q['marks'] or g.geom_type != 'Polygon':
                continue
            self.rail(shapely.LineString(g.exterior.coords), [g], q['photos'][:2])
        for l in self.m.links:
            if l.n not in self.m.of or l.cls == 'path' or l.level or not self.m.near(l.pts):      # a bridge has its rail outside its sidewalks
                continue
            own = [g for g, q, *_ in self.m.bodies if q is l]
            for r in self.photos.of(l.road['id'], *self.w.road_run(l, 0, None)):
                side = r.get('rail')
                if side in (None, 'none') or late(r):       # the main roads got their barriers after 2014
                    continue
                at, _ = self.w.road_run(l, 0, None)
                L, Q = self.m.run(l, max(0.0, r['s0'] - at), min(length(l.pts), r['s1'] - at))
                for name, line in (('left', L), ('right', Q)):
                    if side in (name, 'both') and len(line) > 1:
                        self.rail(shapely.LineString(line), own, [p['file'] for p in r['photos']][:2], l.road['id'] in self.barriers)

    def rail(self, line, own, files, barrier=False):
        import shapely
        c = line.interpolate(0.5, normalized=True)
        near = [self.m.hard[k] for k in self.m.htree.query(line.buffer(3)) if not any(self.m.hard[k] is g for g in own)]
        open_ = [g.buffer(0.7) for g in near] + [self.m.ways[k][0].buffer(0.3) for k in self.m.wtree.query(line.buffer(2)) if length(self.m.ways[k][1].pts) < 12 or self.m.ways[k][1].tags.get('footway') == 'crossing']
        zebra = [shapely.LineString([c_ + nn * (lo - 3), c_ + nn * (hi + 3)]).buffer(2.4, cap_style='flat') for c_, _, _, nn, lo, hi in self.zebras]
        for side in (0.45, -0.45):
            off = shapely.offset_curve(line, side, quad_segs=6)
            road = shapely.unary_union([*own, *near])
            if off.is_empty or road.contains(off.interpolate(0.5, normalized=True)):
                continue
            free = off.difference(shapely.unary_union([road.buffer(0.2), *open_, *zebra]))
            for p in shapely.get_parts(shapely.line_merge(free) if free.geom_type == 'MultiLineString' else free):
                if p.geom_type != 'LineString' or p.length < 5:
                    continue
                m = p.interpolate(0.5, normalized=True)
                if any(t['kind'] in ('railing', 'guardrail') and math.dist((t['x'], t['z']), (m.x, m.y)) < 6 for t in self.things.get(tile_of((m.x, m.y)), [])):
                    continue
                self.put('guardrail' if barrier else 'railing', m.x, m.y, 0, 0.75 if barrier else 0.9, 'photo', pts=[[round(x, 2), round(z, 2)] for x, z in p.simplify(0.05).coords], colour='#9aa0a2' if barrier else WHITE, photos=files)

    def features(self):
        """Bus stops of the map, and the small things that survey.py saw."""
        path = os.path.join(R.STREET, 'roads_osm.json')
        nodes = json.load(open(path, encoding='utf-8'))['elements'] if os.path.exists(path) else []
        for e in nodes:
            tag = e.get('tags', {})
            if e['type'] != 'node' or tag.get('highway') != 'bus_stop':
                continue
            x, z = self.r.frame.wgs_to_game(e['lat'], e['lon'])
            if tile_of((x, z)) not in self.want:
                continue
            at, w = self.beside(x, z, gap=0.9), self.way(x, z)
            if at is None or w is None:
                continue
            if any(q['kind'] == 'sign' and q.get('code') == '541' and q['source'] == 'photo' and math.dist((q['x'], q['z']), at) < 25 for t in list(self.things) for q in self.things[t]):
                continue                                    # a photo showed where the plate of this stop stands
            _, d, left = w
            face = d if left > 0 else -d
            if tag.get('shelter') == 'yes':
                q = self.nearest(*at)
                away = np.array(at) - np.array(q[1]) if q else np.array([0, 1.0])
                away = away / max(np.hypot(*away), 1e-6)
                p = np.array(at) + away * 2.2
                self.put('bus_shelter', *p, yaw_of(*-away), 2.5, 'osm', l=4.0, w=1.6, **({'name': tag['name']} if tag.get('name') else {}))
            self.put('sign', *at, yaw_of(*face), 2.8, 'osm', code='541', post='steel', **({'text': tag['name']} if tag.get('name') else {}))
        small = {'bench': 0.8, 'bin': 0.9, 'hydrant': 0.8}
        roads = {l.road['id']: l.road for l in self.m.links}
        import route
        for rid, rows in self.photos.rows.items():
            if rid not in roads or not self.m.near(roads[rid]['pts']):
                continue
            pts = roads[rid]['pts']
            for s in rows.values():
                files = [p['file'] for p in s.get('photos', [])][:2]
                for f in s.get('features') or []:
                    if f['kind'] not in small:
                        continue
                    p, d = route.at(pts, f['s'])
                    n = (d[1], -d[0]) if f['side'] == 'left' else (-d[1], d[0])
                    at = self.beside(p[0] + n[0] * f['d'], p[1] + n[1] * f['d'], gap=1.0)
                    spot = at and self.place(f['kind'], *at, 0, road=self.island(*at) is None)
                    if spot and tile_of(spot) in self.want:
                        self.put(f['kind'], *spot[:2], yaw_of(-n[0], -n[1]), small[f['kind']], 'photo', photos=files)
                for k in range(min(2, s.get('manholes') or 0)):
                    a = s['s0'] + (s['s1'] - s['s0']) * chance('manhole', rid, s['s0'], k)
                    p, d = route.at(pts, a)
                    o = (chance('side', rid, s['s0'], k) - 0.5) * 2.4
                    self.put('manhole', p[0] + d[1] * o, p[1] - d[0] * o, 0, 0, 'photo', photos=files)
