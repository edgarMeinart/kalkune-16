"""The outlines of the roads from the evidence: carriages, junctions with their real corners, islands, foot ways, sidewalks.

`Map` uses road_measure.py for the edges along a road. Round a junction the outline is cut from the evidence itself
(`segment`: the region with the most evidence and a short outline), so a corner has its real radius and a splitter island its
real form. roads.py makes the files from it.
"""
import collections, json, math, os, pickle, sys, time, zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import road_measure as M  # noqa: E402
import road_rasters as R  # noqa: E402

CELL = 0.25
RADIUS = {'main': 10.0, 'street': 7.0, 'service': 4.5, 'track': 4.5, 'path': 1.5}     # m: the corner when nothing is measured


def load():
    """town.json with the roads where the photos show them (data/detail/road_axes.json), and the tags of OpenStreetMap."""
    town = json.load(open(os.path.join(ROOT, 'data', 'town', 'town.json'), encoding='utf-8'))
    raw = json.load(open(os.path.join(ROOT, 'data', 'town', 'osm.json'), encoding='utf-8'))['elements']
    tags = {e['id']: e.get('tags', {}) for e in raw if e['type'] == 'way'}
    path, town['past'], town['works'] = os.path.join(ROOT, 'data', 'detail', 'road_axes.json'), [], []
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            true = json.load(f)
        town['roads'] = [dict(r, pts=pts) for r in town['roads'] for pts in true['roads'].get(str(r['id']), [r['pts']])]
        for k, w in true['width'].items():
            tags[int(k)] = dict(tags.get(int(k), {}), width=str(w))
        for k in true['calm']:
            tags[k] = {**tags.get(k, {}), 'calm': 'yes'}
        for k, kind in true['surface'].items():
            tags[int(k)] = {**tags.get(int(k), {}), 'surface:2011': kind}
        from shapely import box
        from shapely.geometry import LineString
        town['works'] = [LineString(r['pts']).buffer(true['past']['roads'][str(r['id'])], cap_style='flat')
                                                                   for r in town['roads'] if str(r['id']) in true['past']['roads']]
        town['past'] = [box(*b) for b in true['past']['boxes']] + town['works']
    return town, tags


# ---------------------------------------------------------------- junctions

class Arm:
    """One end of a link at a node: how far the junction goes into it."""
    def __init__(self, link, end):
        self.link, self.end, self.cut = link, end, 0.0


def reach_of(arms):
    """The distance from the node at which an arm is free of all others, from the nominal widths."""
    for a in arms:
        u, w, far = M.heading(a.link, a.end), a.link.width(), 0.0
        for b in arms:
            if a is b:
                continue
            v, x = M.heading(b.link, b.end), b.link.width()
            cos = max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))
            ang = math.acos(cos)
            if ang > math.radians(155) and len(arms) == 2:
                continue
            ang = max(ang, math.radians(14))
            r = min(RADIUS[a.link.cls], RADIUS[b.link.cls])
            if ang > math.radians(150):
                continue
            # the point where the corner circle of radius r touches the edge of a
            d = (x / 2 + r + (w / 2 + r) * math.cos(ang)) / math.sin(ang)
            far = max(far, d)
        a.cut = min(32.0, far + (10.0 if any(b.link.ring for b in arms) and not a.link.ring else 0.0))         # the splitter island of a roundabout


def clusters(links, nodes):
    """The junctions: [{nodes, arms}] with near ones made one."""
    ends, parent = {}, {}

    def find(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n
    for n, arms in nodes.items():
        parent[n] = n
        L = [Arm(l, e) for l, e in arms]
        reach_of(L)
        for a in L:
            ends[a.link.n, a.end] = a
    real = {n for n, arms in nodes.items() if len(arms) > 2}
    for l in links:
        if (l.n, 0) not in ends or l.a == l.b:
            continue
        ln = length(l.pts)
        a, b = ends[l.n, 0], ends[l.n, 1]
        if l.a in real and l.b in real and (l.ring or a.cut + b.cut + 5 > ln):
            parent[find(l.a)] = find(l.b)
        else:
            if l.b not in real:
                b.cut = 0.0
            if l.a not in real:
                a.cut = 0.0
            if a.cut + b.cut > max(0.0, ln - 2):
                k = max(0.0, ln - 2) / (a.cut + b.cut)
                a.cut, b.cut = a.cut * k, b.cut * k
    group = collections.defaultdict(list)
    for n in real:
        group[find(n)].append(n)
    out = []
    for g in group.values():
        g = sorted(g)
        inside, arms = set(), []
        for n in g:
            for l, e in nodes[n]:
                other = l.b if e == 0 else l.a
                if other in g and find(other) == find(n) and (l.ring or ends[l.n, 0].cut + ends[l.n, 1].cut + 5 > length(l.pts) or l.a == l.b):
                    inside.add(l.n)
                else:
                    arms.append(ends[l.n, e])
        out.append(dict(nodes=g, inside=sorted(inside), arms=arms, at=[sum(p[k] for p in g) / len(g) for k in (0, 1)]))
    return out, ends


def length(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


# ---------------------------------------------------------------- outlines from the evidence

def segment(gain, turns=160):
    """The region u (0..1) with the most evidence and a short outline: min |grad u| - sum(gain * u) (Chambolle, Pock)."""
    u = (gain > 0).astype(np.float32)
    bar, px, pz = u.copy(), np.zeros_like(u), np.zeros_like(u)
    s = 0.35
    for _ in range(turns):
        px[:, :-1] += s * (bar[:, 1:] - bar[:, :-1])
        pz[:-1] += s * (bar[1:] - bar[:-1])
        q = np.maximum(1.0, np.hypot(px, pz))
        px /= q
        pz /= q
        div = px + pz
        div[:, 1:] -= px[:, :-1]
        div[1:] -= pz[:-1]
        new = np.clip(u + s * (div + gain), 0, 1)
        bar = 2 * new - u
        u = new
    return u


def contours(u, x0, z0, cell=CELL, sigma=2.0, least=3.0, tol=0.12):
    """Shapely polygons of u > 0.5 with smooth outlines."""
    from scipy import ndimage as nd
    from shapely.geometry import Polygon
    from shapely import make_valid
    v = np.pad(nd.gaussian_filter(u.astype(np.float32), 0.8), 1)
    rings = []
    for r in march(v, 0.5):
        r = (r - 0.5) * cell                                # row, column of the padded grid -> metres
        if len(r) < 8:
            continue
        pts = np.c_[x0 + r[:, 1], z0 + r[:, 0]]
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(np.r_[pts, pts[:1]], axis=0).T))]
        n = max(8, int(d[-1] / 0.25))
        t = np.linspace(0, d[-1], n, endpoint=False)
        q = np.r_[pts, pts[:1]]
        pts = np.c_[np.interp(t, d, q[:, 0]), np.interp(t, d, q[:, 1])]
        soft = np.c_[nd.gaussian_filter1d(pts[:, 0], sigma, mode='wrap'), nd.gaussian_filter1d(pts[:, 1], sigma, mode='wrap')]
        rings.append(M.fair(soft, None, tol, ring=True, step=d[-1] / n))
    polys = [make_valid(Polygon(r)) for r in rings]
    order = sorted((p for p in polys if p.area >= least), key=lambda p: -p.area)
    shape = None
    for p in order:                                         # even-odd: a ring inside the shape is a hole
        shape = p if shape is None else shape.symmetric_difference(p)
    return shape.simplify(0.03) if shape is not None else Polygon()


def march(v, level):
    """The closed contour lines of v at `level` (marching squares): [(row, column) arrays]."""
    b = v > level
    H, W = v.shape
    code = b[:-1, :-1] * 1 + b[:-1, 1:] * 2 + b[1:, 1:] * 4 + b[1:, :-1] * 8
    # edges of a cell: 0 top, 1 right, 2 bottom, 3 left; the shape stays at the right hand
    seg = {1: [(3, 0)], 2: [(0, 1)], 3: [(3, 1)], 4: [(1, 2)], 5: [(3, 0), (1, 2)], 6: [(0, 2)], 7: [(3, 2)], 8: [(2, 3)], 9: [(2, 0)],
           10: [(0, 1), (2, 3)], 11: [(2, 1)], 12: [(1, 3)], 13: [(1, 0)], 14: [(0, 3)]}
    nxt = {}
    name = lambda r, c, e: (r, c, 0) if e == 0 else (r, c + 1, 1) if e == 1 else (r + 1, c, 0) if e == 2 else (r, c, 1)
    for r, c in zip(*np.nonzero((code > 0) & (code < 15))):
        for a, z in seg[int(code[r, c])]:
            nxt[name(r, c, a)] = name(r, c, z)

    def point(k):
        r, c, up = k
        a, z = v[r, c], v[r + 1, c] if up else v[r, c + 1]
        t = (level - a) / (z - a)
        return (r + t, c) if up else (r, c + t)
    out = []
    while nxt:
        k, _ = next(iter(nxt.items()))
        ring = []
        while k in nxt:
            ring.append(point(k))
            k = nxt.pop(k)
        out.append(np.array(ring, float))
    return out


# ---------------------------------------------------------------- the map

_WORK = None


def minus(a, b):
    """a without b; two lines that are nearly one make GEOS give up, a grid of 1 mm helps it."""
    import shapely
    try:
        return a.difference(b)
    except shapely.errors.GEOSException:
        return shapely.difference(shapely.make_valid(a), shapely.make_valid(b), grid_size=0.001)


def _call(args):
    return _WORK(*args)


def spread(f, rows, workers=4):
    """[f(*row)] with some processes: they share the memory of this one, and the order stays."""
    global _WORK
    if len(rows) < 24:
        return [f(*r) for r in rows]
    import multiprocessing as mp
    _WORK = f
    with mp.get_context('fork').Pool(workers) as p:
        return p.map(_call, rows, chunksize=4)


class Map:
    def __init__(self, tiles=None, fresh=False, log=print):
        self.town, self.osm = load()
        self.r = R.Rasters()
        self.looks = M.Looks(self.r, M.solid_layer(self.town, self.r), self.town['past'])
        self.links, self.nodes, self.feet = M.network(self.town, self.osm)
        self.log = log
        from shapely import STRtree
        from shapely.geometry import Polygon
        plots = json.load(open(os.path.join(ROOT, 'data', 'detail', 'plots.json'), encoding='utf-8'))['plots'].values()
        self.plots = [Polygon(p['ring']).buffer(0) for p in plots if len(p['ring']) > 2]
        self.ptree = STRtree(self.plots)
        self.by, self.place, seen = {l.n: l for l in self.links}, {}, collections.Counter()      # the number of a link in its road
        for l in self.links:
            self.place[l.n] = seen[l.road['id']]
            seen[l.road['id']] += 1
        built = [tuple(t) for t in self.town['tiles']['built']]
        self.tiles = sorted(tiles or built)
        self.want = set(built) if tiles is None else {t for t in built if any(max(abs(t[0] - a), abs(t[1] - b)) <= 1 for a, b in tiles)}
        self.whole = tiles is None
        self.fresh, self.cache = fresh, os.path.join(R.OUT, 'strands.pkl')

    def near(self, pts):
        return any((int((x - R.X0) // R.SIDE), int((z - R.Z0) // R.SIDE)) in self.want for x, z in pts)

    # ---- the strands
    def measure(self):
        self.junctions, self.ends = clusters(self.links, self.nodes)
        with open(M.__file__, 'rb') as f:                 # another way to measure: all new
            stamp = zlib.crc32(f.read() + repr([g.wkt for g in self.town['past']]).encode())
        known = {} if self.fresh or not os.path.exists(self.cache) else pickle.load(open(self.cache, 'rb'))
        if known.get('stamp') != stamp:
            known = {'stamp': stamp}
        chains = M.strands(self.links, self.nodes)
        self.of, t0, n = {}, time.time(), 0                 # link number -> (Measured, first station, last station, turned)
        for chain in chains:
            for part in self.parts(chain):
                k = tuple((l.road['id'], l.a, l.b, t, zlib.crc32(repr((l.pts, l.width(), l.tags.get('calm'))).encode())) for l, t in part)
                m = known.get(k)
                if m is None:
                    m = known[k] = self.strand(part)
                    n += 1
                m.chain = part                              # the numbers of the links are those of this run
                s0 = 0.0
                for l, turned in part:
                    s1 = s0 + length(l.pts)
                    self.of[l.n] = (m, s0, s1, turned)
                    s0 = s1
        self.known = known
        if n and not self.whole:
            pickle.dump(known, open(self.cache, 'wb'))
        self.log(f'{n} strands measured in {time.time() - t0:.0f} s, {len(self.of)} links')

    def parts(self, chain):
        """A strand is measured whole, also when only a part of it lies in the wanted tiles: the result does not depend on them."""
        if any(self.near(l.pts) for l, _ in chain):
            yield chain

    def strand(self, chain):
        blind = []
        for l, turned in chain:
            for end, node in ((0, l.a), (1, l.b)):
                arms = self.nodes[node]
                if len(arms) < 3:
                    continue
                mine = {(q.n, e) for q, _ in chain for e in (0, 1)}
                for o, e in arms:
                    if (o.n, e) in mine:
                        continue
                    blind.append((node, (self.ends[l.n, end].cut, M.heading(o, e), False)))
                if not any((o.n, e) in mine and o.n != l.n for o, e in arms):        # the strand ends here: both sides open
                    blind.append((node, (self.ends[l.n, end].cut, (0, 0), True)))
        return M.measure(chain, self.looks, blind)

    def run(self, link, s0=0.0, s1=None):
        """(left, right) edge points of the link between two distances from its first point, in its own direction."""
        m, a, b, turned = self.of[link.n]
        ln = b - a
        s1 = ln if s1 is None else s1
        lo, hi = (b - s1, b - s0) if turned else (a + s0, a + s1)
        t = m.t[(m.t > lo + 0.3) & (m.t < hi - 0.3)]
        t = np.r_[lo, t, hi]
        f = lambda v: np.interp(t, m.t, v)
        cx, cz, nx, nz = f(m.c[:, 0]), f(m.c[:, 1]), f(m.norm[:, 0]), f(m.norm[:, 1])
        q = np.maximum(np.hypot(nx, nz), 1e-9)
        nx, nz, l, r = nx / q, nz / q, f(m.l), f(m.r)
        L, Q = np.c_[cx + nx * l, cz + nz * l], np.c_[cx + nx * r, cz + nz * r]
        return (Q[::-1], L[::-1]) if turned else (L, Q)

    def ribbon(self, link, s0=0.0, s1=None):
        """The polygon of the link between its measured edges."""
        import shapely
        from shapely.geometry import LineString, Polygon
        L, Q = self.run(link, s0, s1)
        keep = thin(np.c_[L, Q])
        L, Q = L[keep], Q[keep]
        whole = Polygon(np.r_[L, Q[::-1]])
        if whole.is_valid:
            return whole
        quads = [Polygon([L[k], L[k + 1], Q[k + 1], Q[k]]) for k in range(len(L) - 1)]          # a sharp bend: the inner edge folds
        quads += [Polygon([L[k], L[k + 1], Q[k], Q[k + 1]]).convex_hull for k in range(len(L) - 1) if not quads[k].is_valid]
        g = shapely.unary_union([shapely.make_valid(q) for q in quads])
        return max(shapely.get_parts(shapely.make_valid(g.buffer(0.01).buffer(-0.01))), key=lambda p: p.area)

    # ---- the carriages
    def everything(self):
        self.measure()
        self.carriages()
        self.islands()
        self.foot()
        self.sidewalks()
        return self

    def carriages(self):
        from shapely import STRtree, unary_union
        from shapely.geometry import LineString
        self.bodies, self.knots = [], []                    # (polygon, link, s0, s1), (polygon, junction)
        inner = {n for j in self.junctions for n in j['inside']}
        for l in self.links:
            if l.cls == 'path' or l.n not in self.of or l.n in inner or not self.near(l.pts):
                continue
            a, b = self.ends[l.n, 0].cut, length(l.pts) - self.ends[l.n, 1].cut
            if b - a > 0.5:
                g = self.ribbon(l, a, b)
                if g.area > 0.5:
                    self.bodies.append((g, l, a, b))
        body = {l.n: g for g, l, _, _ in self.bodies}
        self.tree = STRtree([g for g, *_ in self.bodies])
        for j in self.junctions:
            if not self.near(j['nodes']) or not all(a.link.n in self.of for a in j['arms']):
                continue
            g = self.junction(j, body)
            if g is not None and g.area > 1:
                self.knots.append((g, j))
        self.bodies = [(self.clear(g, LineString(l.pts)), l, a, b) if not l.level else (g, l, a, b) for g, l, a, b in self.bodies]
        self.knots = [(g if any(a.link.level for a in j['arms']) else self.clear(g), j) for g, j in self.knots]
        self.bodies, self.knots = [q for q in self.bodies if q[0] is not None], [q for q in self.knots if q[0] is not None]
        self.tree = STRtree([g for g, *_ in self.bodies])
        self.log(f'{len(self.bodies)} carriages, {len(self.knots)} junctions')

    def solid(self):
        """What no carriage goes through: the houses with 0.3 m around them, the ballast of a railway and the ditches (where no road crosses them)."""
        import shapely
        from shapely import STRtree
        from shapely.geometry import LineString, Polygon
        with open(os.path.join(ROOT, 'data', 'detail', 'roads_hand.json'), encoding='utf-8') as f:
            hand = json.load(f)
        free = {*hand['free_under'], *hand['no_building']}
        out = [Polygon(b['pts']).buffer(0).buffer(0.3, join_style='mitre') for b in self.town['buildings'] if b['id'] not in free and len(b['pts']) > 2]
        path = os.path.join(ROOT, 'data', 'detail', 'water.json')
        if os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                water = json.load(f)['courses']
            roads = STRtree([LineString(l.pts) for l in self.links])
            for c in water:
                if c['kind'] not in ('ditch', 'drain', 'stream'):
                    continue
                g = LineString([q[:2] for q in c['pts']])
                over = [p.buffer(12) for k in roads.query(g, predicate='intersects') for p in shapely.get_parts(roads.geometries[k].intersection(g))]
                over += [shapely.LineString([c['pts'][i][:2] for i in range(len(c['pts'])) if u['s0'] - 4 <= 2 * i <= u['s1'] + 4] or [c['pts'][0][:2]] * 2).buffer(6) for u in c.get('culverts', [])]
                wide = float(np.median([max(q[3:5]) for q in c['pts']])) + 0.5
                out += [p for p in shapely.get_parts(minus(g.buffer(wide, cap_style='flat'), shapely.unary_union(over))) if p.geom_type == 'Polygon' and p.area > 1]
        return STRtree(out + M.ballast(self.town))

    def clear(self, g, axis=None, every=False):
        """The part of a carriage that no house takes: without the slivers beside the house, and without what is cut off."""
        import shapely
        if not hasattr(self, 'walls'):
            self.walls = self.solid()
        near = [self.walls.geometries[k] for k in self.walls.query(g, predicate='intersects')]
        if not near:
            return g
        wall = shapely.unary_union(near)
        left = minus(g, wall)
        thin = minus(left, left.buffer(-0.45, join_style='mitre').buffer(0.46, join_style='mitre')).intersection(wall.buffer(2.5))
        parts = [p for p in shapely.get_parts(minus(left, thin)) if p.geom_type == 'Polygon' and p.area > 1]
        if not parts:
            return None
        if every:
            return shapely.unary_union(parts)
        on = [p for p in parts if axis is not None and axis.intersection(p).length > 1.5]
        parts = on or [max(parts, key=lambda p: p.area)]
        return parts[0] if len(parts) == 1 else shapely.MultiPolygon(parts)

    def junction(self, j, body):
        """The outline of a junction from the evidence, between the ends of its arms."""
        import shapely
        from scipy import ndimage as nd
        from shapely.geometry import Point, Polygon
        by = self.by
        parts, cores, tails, corners = [], [], [], []
        for a in j['arms']:
            l, ln = a.link, length(a.link.pts)
            m, s0, s1, turned = self.of[l.n]
            far = min(ln, a.cut + 6)
            s = (0.0, far) if a.end == 0 else (ln - far, ln)
            parts.append(self.ribbon(l, *s))
            at = min(a.cut + 3, ln / 2)
            t = (s0 + at) if (a.end == 0) != turned else (s1 - at)
            cores.append((float(np.interp(t, m.t, m.core['veg'])), float(np.interp(t, m.t, m.core['it']))))
            if l.n in body:
                tails.append(body[l.n])
                e = self.run(l, *((a.cut, a.cut + 1) if a.end == 0 else (ln - a.cut - 1, ln - a.cut)))
                k = 0 if a.end == 0 else -1
                corners += [tuple(e[0][k]), tuple(e[1][k])]
        for n in j['inside']:
            l = by[n]
            if n not in self.of:
                continue
            m, s0, s1, _ = self.of[n]
            parts.append(self.ribbon(l))
            cores.append((float(np.interp((s0 + s1) / 2, m.t, m.core['veg'])), float(np.interp((s0 + s1) / 2, m.t, m.core['it']))))
        base = shapely.unary_union([shapely.make_valid(p) for p in parts])
        # the corners at each node by itself: two roads side by side do not close the strip of grass between them
        corners_ = []
        for p in j['nodes']:
            arms = self.nodes[p]
            r = sorted(RADIUS[l.cls] for l, _ in arms)[len(arms) // 2 - 1 if len(arms) > 2 else 0] * 0.8
            near = base.intersection(Point(p).buffer(max(self.ends[l.n, e].cut for l, e in arms) + 4))
            corners_.append(near.buffer(r, quad_segs=6).buffer(-r, quad_segs=6))
        base = shapely.unary_union([base, *corners_])
        x0, z0, x1, z1 = base.bounds
        x0, z0 = math.floor(x0 - 6), math.floor(z0 - 6)
        w, h = int((x1 + 6 - x0) / CELL), int((z1 + 6 - z0) / CELL)
        X, Z = np.meshgrid(x0 + (np.arange(w) + 0.5) * CELL, z0 + (np.arange(h) + 0.5) * CELL)
        self.r.box(x0, z0, x1 + 6, z1 + 6)
        L = self.looks.at(X, Z)
        dis = np.min([M.unlike(L, *c) for c in sorted(set((round(v, 2), round(i / 8) * 8) for v, i in cores))], axis=0)
        known = ~(np.isnan(L['veg']) & np.isnan(L['it']))
        dis = nd.gaussian_filter(np.where(known, dis, 0.5), 0.8)
        inside = draw(base, x0, z0, w, h)
        sd = (nd.distance_transform_edt(inside) - nd.distance_transform_edt(~inside)) * CELL
        # the evidence, and the shape of the map where there is none; far outside nothing belongs to the junction
        end = np.full(sd.shape, 99.0)                       # toward the end of an arm its measured edge counts more and more
        for c in corners:
            end = np.minimum(end, np.hypot(X - c[0], Z - c[1]))
        gain = 2.2 * (0.5 - dis) * np.clip(end / 7, 0.15, 1) + (0.10 + 0.5 * np.clip(1 - end / 7, 0, 1)) * np.clip(sd, -2, 2) - 0.6 * np.clip(-sd - 5, 0, 3)
        gain = np.where(sd > 1.5, np.maximum(gain, 0.5), gain)      # an island in the middle is found by `islands`
        hold = draw(shapely.unary_union(tails), x0, z0, w, h) if tails else np.zeros_like(inside)
        gain = np.where(hold, 8.0, gain)
        beside = draw(shapely.unary_union([t.buffer(4, cap_style='flat') for t in tails]), x0, z0, w, h) & ~hold & ~draw(shapely.unary_union([Point(p).buffer(1.2) for p in corners]), x0, z0, w, h) if tails else hold
        gain = np.where(beside & (sd < 0), np.minimum(gain, -1.0), gain)
        u = segment(gain)
        shape = contours(u, x0, z0)
        parts = [p for p in shapely.get_parts(shapely.make_valid(shape)) if p.geom_type == 'Polygon']
        parts = [p for p in parts if any(p.distance(Point(n)) < 6 for n in j['nodes'])] or parts
        if not parts:
            return base
        g = max(parts, key=lambda p: p.area)
        # a hole is an island only when the scan shows it: `islands` looks for them
        g = Polygon(g.exterior)
        j['evidence'] = float(np.abs(0.5 - dis)[inside].mean() * 2)
        j['known'] = float(known[inside].mean())
        # the corners of the arms are points of the outline
        ring = snap_corners(list(g.exterior.coords)[:-1], corners)
        g = shapely.make_valid(Polygon(ring))
        cut = minus(g, shapely.unary_union(tails).buffer(0.0)) if tails else g
        cut = minus(cut.buffer(1.5, quad_segs=6).buffer(-1.5, quad_segs=6), shapely.unary_union(tails)) if tails else cut     # no slots
        # what lies beyond the end of an arm, beside it, is no junction
        polys = [p for p in shapely.get_parts(cut) if p.geom_type == 'Polygon']
        core = [p for p in polys if any(p.distance(Point(n)) < 0.5 for n in j['nodes'])] or [max(polys, key=lambda p: p.area)]
        return shapely.unary_union(core).buffer(-0.5, join_style='mitre').buffer(0.5, join_style='mitre')


    # ---- islands
    def islands(self):
        """Raised or green spots inside the carriageway: [(polygon, surface, height)]."""
        import shapely
        from scipy import ndimage as nd
        self.isles, self.rims, jobs = [], [], []
        for g, what in [(g, j) for g, j in self.knots] + [(b[0], None) for b in self.bodies if b[1].cls in ('main', 'street') and not b[1].level]:
            if g.area < 60:
                continue
            x0, z0, x1, z1 = g.bounds
            for a in np.arange(x0, x1, 120):                # a long road in windows
                for b in np.arange(z0, z1, 120):
                    win = shapely.box(a, b, min(x1, a + 140), min(z1, b + 140))
                    part = g.intersection(win)
                    if part.area > 20:
                        jobs.append((part, g.buffer(-0.5), a, b))
        for found in spread(self.spots, jobs):
            for p, s, h in found:
                (self.rims if s == 'rim' else self.isles).append(p if s == 'rim' else (p, s, h))
        out = []                                            # windows overlap: each island once
        for p, s, h in sorted(self.isles, key=lambda v: -v[0].area):
            if not any(p.intersects(q) for q, *_ in out):
                out.append((p, s, h))
        if self.rims:
            for k, (g, j) in enumerate(self.knots):
                bad = [r for r in self.rims if r.intersects(g)]
                if bad:
                    left = [p for p in shapely.get_parts(g.difference(shapely.unary_union(bad)).buffer(-0.8).buffer(0.8)) if p.area > 0.3 * g.area]
                    if left:
                        self.knots[k] = (shapely.unary_union(left).intersection(g), j)
        self.rounds = []                                    # (centre, radius of the island) of each roundabout
        self.isles, self.aprons = [], []                    # the paved ring of a roundabout round its island: (ring polygon, surface)
        rings = [n for j in self.junctions for n in j['nodes'] if any(l.ring for l, _ in self.nodes[n])]
        for p, s, h in out:
            c = p.centroid
            if p.area > 40 and 4 * math.pi * p.area / p.length ** 2 > 0.88 and any(math.hypot(c.x - q[0], c.y - q[1]) < 45 for q in rings):
                p, apron = self.round_island(c.x, c.y, math.sqrt(p.area / math.pi))
                s = 'grass'
                self.rounds.append((p.centroid.x, p.centroid.y, math.sqrt(p.area / math.pi)))
                if apron:
                    self.aprons.append(apron)
            self.isles.append((p, s, h))
        self.log(f'{len(out)} islands, {len(self.aprons)} aprons')

    def round_island(self, cx, cz, r0):
        """The island of a roundabout is a circle: its green part, and the paved ring round it when it has another colour."""
        from shapely.geometry import Point
        rad, ang = np.arange(0.3, r0 + 5, 0.15), np.linspace(0, 2 * math.pi, 180, endpoint=False)
        best = None
        for dx in np.arange(-1.5, 1.6, 0.5):                # the centre: where the green ends all round at the same radius
            for dz in np.arange(-1.5, 1.6, 0.5):
                X, Z = cx + dx + np.cos(ang)[:, None] * rad, cz + dz + np.sin(ang)[:, None] * rad
                L = self.looks.at(X, Z)
                v = np.nanmean(np.where(np.isnan(L['veg']), np.nan, L['veg']), 0)
                drop = v[:-8] - v[8:]
                k = int(np.argmax(np.where(np.abs(rad[4:-4] - r0) < 3.5, drop, -9)))
                if best is None or drop[k] > best[0]:
                    best = (float(drop[k]), float(rad[k + 4]), cx + dx, cz + dz)
        _, r, cx, cz = best
        X, Z = cx + np.cos(ang)[:, None] * rad, cz + np.sin(ang)[:, None] * rad
        c = np.median(self.r.sample('rgb', X, Z).astype(float), 0)
        red = (c[:, 0] - c[:, 2]) / np.maximum(c.sum(1), 1)
        out = rad > r + 0.6
        far = np.median(red[rad > r0 + 3.5]) if (rad > r0 + 3.5).any() else 0
        hot = out & (red > far + 0.035)
        ring = lambda q: Point(cx, cz).buffer(q, quad_segs=max(8, int(q * 1.6)))
        if hot.sum() >= 5:
            q = float(rad[hot].max()) + 0.1
            return ring(r), (ring(q).difference(ring(r)), 'paver_red')
        return ring(r), None

    def spots(self, part, body, wx, wz):
        import shapely
        from scipy import ndimage as nd
        x0, z0, x1, z1 = part.bounds
        x0, z0 = math.floor(x0 - 2), math.floor(z0 - 2)
        w, h = int((x1 + 2 - x0) / CELL), int((z1 + 2 - z0) / CELL)
        inside = draw(part, x0, z0, w, h)
        X, Z = np.meshgrid(x0 + (np.arange(w) + 0.5) * CELL, z0 + (np.arange(h) + 0.5) * CELL)
        L = self.looks.at(X, Z)
        far = nd.distance_transform_edt(inside) * CELL
        base = inside & (far > 0.4)
        it = np.where(np.isnan(L['it']), 0, L['it'])
        ok = base & (it > 0)
        if ok.sum() < 200:
            return []
        dark = float(np.percentile(it[ok], 25))
        road = ok & (it < dark + 25)
        if road.sum() < 100:
            return []
        level = nd.gaussian_filter(np.where(road, L['high'], 0.0).astype(np.float64), 14) / np.maximum(nd.gaussian_filter(road.astype(np.float64), 14), 1e-4)
        up = np.where(L['over'] > 1.0, 0, L['high'] - level)
        veg = np.nan_to_num(L['veg'], nan=0.05)
        # raised by a curb and unlike the asphalt, or green
        gain = np.clip((up - 0.05) / 0.08, -0.8, 0.8) + np.clip((it - dark - 40) / 40, -0.8, 0.8) * (it > 0) + np.clip((veg - 0.15) / 0.10, -0.2, 0.8)
        gain = np.where(base & (far > 0.6), nd.gaussian_filter(gain, 0.8) * 0.8, -4.0)
        out = []
        if (gain > 0).sum() * CELL ** 2 < 2:
            return out
        for p in shapely.get_parts(shapely.make_valid(contours(segment(gain), x0, z0, least=2.5))):
            if p.geom_type != 'Polygon' or p.area < 2.5 or p.buffer(-0.45).is_empty:
                continue
            p = shapely.Polygon(p.exterior)
            m = draw(p, x0, z0, w, h)
            rim = draw(p.buffer(1.0), x0, z0, w, h) & ~draw(p.buffer(0.3), x0, z0, w, h) & inside
            if not m.any() or rim.sum() < 10:
                continue
            step = float(np.median(L['high'][m]) - np.median(L['high'][rim]))
            green = float(np.nanmedian(L['veg'][m])) if (~np.isnan(L['veg'][m])).any() else 0.0
            if step < 0.05 and green < 0.15:
                continue
            if step < 0.05 and body.boundary.distance(p) < 1.5:       # the rim of the road is not where it seemed: no island
                out.append((p.buffer(1.0), 'rim', 0))
                continue
            out.append((p, 'grass' if green > 0.14 else 'sett', round(min(0.2, max(0.05, step)), 2)))
        return out


    # ---- all that lies beside the carriageway
    def field(self, box, cores=None):
        """(x0, z0, w, h, looks) of a window."""
        x0, z0 = math.floor(box[0]), math.floor(box[1])
        w, h = int((box[2] - x0) / CELL), int((box[3] - z0) / CELL)
        X, Z = np.meshgrid(x0 + (np.arange(w) + 0.5) * CELL, z0 + (np.arange(h) + 0.5) * CELL)
        self.r.box(x0, z0, box[2], box[3])
        return x0, z0, w, h, self.looks.at(X, Z)

    def shapes(self):
        """The carriages and the junctions as one list, in this order, with their level and class."""
        from shapely import STRtree
        self.hard = [g for g, *_ in self.bodies] + [g for g, _ in self.knots]
        self.htree = STRtree(self.hard)
        self.level = [b[1].level for b in self.bodies] + [j['arms'][0].link.level if j['arms'] else 0 for _, j in self.knots]
        self.rank = [b[1].cls for b in self.bodies] + [min((a.link.cls for a in j['arms']), key=list(M.RULE).index, default='service') for _, j in self.knots]

    def foot(self):
        """The foot ways of the map with their measured width: [(polygon, link)]; those beside a curb go on to it."""
        import shapely
        from shapely import STRtree
        self.shapes()
        self.ways = []
        for chain in M.strands(self.links, self.feet):
            for part in self.parts(chain):
                k = ('foot', *((l.road['id'], l.a, l.b, t) for l, t in part))
                m = self.known.get(k) or self.strand_path(part)
                if self.whole:                 # beside a carriageway that is not made in this run it would differ
                    self.known[k] = m
                s0 = 0.0
                for l, turned in part:
                    s1 = s0 + length(l.pts)
                    self.of[l.n] = (m, s0, s1, turned)
                    s0 = s1
                    if not self.near(l.pts):
                        continue
                    g = self.beside(self.ribbon(l))
                    if g is not None:
                        self.ways.append((g, l))
        self.wtree = STRtree([g for g, _ in self.ways])
        if self.whole:
            pickle.dump(self.known, open(self.cache, 'wb'))
        self.log(f'{len(self.ways)} foot ways')

    def beside(self, g, gap=0.6, least=0.35):
        """A strip without what the carriageway takes; a gap of less than `gap` between the two closes."""
        import shapely
        near = [self.hard[k] for k in self.htree.query(g.buffer(1))]
        if near:
            road = shapely.unary_union(near)
            g = minus(g.union(road.buffer(gap, quad_segs=3).intersection(g.buffer(gap, cap_style='flat', join_style='mitre'))), road)
        g = shapely.make_valid(g.buffer(-least, join_style='mitre').buffer(least, join_style='mitre'))
        parts = [p for p in shapely.get_parts(g) if p.geom_type == 'Polygon' and p.area > 1.5]
        if near:
            parts = [q for p in parts for q in shapely.get_parts(minus(p, road)) if q.geom_type == 'Polygon' and q.area > 1.0]
        return shapely.MultiPolygon(parts) if parts else None

    def strand_path(self, part):
        """As a road, but the carriageway beside it is no foot way."""
        old = self.looks.solid
        from shapely import STRtree, contains_xy

        def solid(X, Z):
            hit = old(X, Z)
            box = shapely.box(X.min(), Z.min(), X.max(), Z.max())
            for k in self.htree.query(box):
                hit |= contains_xy(self.hard[k], X, Z)
            return hit
        import shapely
        self.looks.solid = solid
        try:
            return self.strand_foot(part)
        finally:
            self.looks.solid = old

    def strand_foot(self, part):
        blind = []
        for l, _ in part:
            for node in (l.a, l.b):
                if len(self.feet[node]) > 2:
                    blind.append((node, (3.0, (0, 0), True)))
        return M.measure(part, self.looks, blind)

    def sidewalks(self):
        """Hard strips beside the streets that the map does not have: [(polygon, link, surface)]. Measured, never supposed."""
        import shapely
        from shapely import STRtree
        from shapely.geometry import Polygon
        self.strips = []
        taken = [g for g, _ in self.ways]
        tree = STRtree(taken) if taken else None
        for l in self.links:
            if l.cls not in ('main', 'street') or l.n not in self.of or l.level or not self.near(l.pts):
                continue
            m, s0, s1, _ = self.of[l.n]
            c0, c1 = self.ends[l.n, 0].cut, self.ends[l.n, 1].cut
            c0, c1 = (c1, c0) if self.of[l.n][3] else (c0, c1)
            a, b = int(np.searchsorted(m.t, s0 + c0)), int(np.searchsorted(m.t, s1 - c1))
            if b - a < 16:
                continue
            for sg, edge in ((1, m.l), (-1, m.r)):
                d = np.arange(0, 9.0, CELL)
                off = edge[a:b, None] + sg * d
                X, Z = m.c[a:b, :1] + m.norm[a:b, :1] * off, m.c[a:b, 1:] + m.norm[a:b, 1:] * off
                self.looks.r.along(np.c_[X[:, -1], Z[:, -1]], 1)
                L = self.looks.at(X, Z)
                # hard = not green, and not as dark as asphalt unless it stands on a curb
                grey = np.clip(1.0 - (np.nan_to_num(L['veg'], nan=0.11) - 0.03) / 0.16, 0, 1) - 0.5
                grey = np.where(L['wall'], -0.5, grey)
                if tree is not None:
                    pts = shapely.points(X.ravel(), Z.ravel())
                    hit = np.zeros(pts.size, bool)
                    q, _ = tree.query(pts, 'intersects')
                    hit[q] = True
                    grey = np.where(hit.reshape(X.shape), -0.8, grey)
                grey = M.smooth(grey, 3)
                run = np.cumsum(np.c_[np.zeros(len(X)), grey], 1) * CELL
                cell = lambda v: int(round(v / CELL))
                S = [(i, w) for i in range(0, cell(5.0), 1) for w in range(cell(1.0), cell(3.6), 1) if i + w + cell(1.0) < len(d)]
                I, W = np.array([s[0] for s in S]), np.array([s[1] for s in S])
                # green on both sides (or the curb), hard inside
                inner = np.where(I < 3, 0.12, -(run[:, I] - run[:, np.maximum(I - 4, 0)]))
                val = (run[:, I + W] - run[:, I]) + inner - (run[:, np.minimum(I + W + 4, len(d))] - run[:, I + W]) - 0.35
                # the state of the strip: (start, width) with a cost for a change, and "none"
                k, n = len(S), len(X)
                cost = -val
                order = np.lexsort((W, I))
                best, back = np.r_[cost[0], 0.0], np.zeros((n, k + 1), int)
                near = {s: q for q, s in enumerate(S)}
                moves = [np.array([near.get((i + di, w + dw), -1) for i, w in S]) for di, dw in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, -1), (-1, 1))]
                for r in range(1, n):
                    c = np.stack([np.where(q >= 0, best[np.maximum(q, 0)], np.inf) + (0.25 if z else 0) for z, q in enumerate(moves)] + [np.full(k, best[k] + 4.0)])
                    arg = np.argmin(c, 0)
                    frm = np.where(arg == len(moves), k, np.stack(moves + [np.full(k, k)])[arg, np.arange(k)])
                    off_ = min((best[k], k), (float(best[:k].min()) + 4.0, int(np.argmin(best[:k]))))
                    back[r, :k], back[r, k] = frm, off_[1]
                    best = np.r_[c[arg, np.arange(k)] + cost[r], off_[0]]
                q = int(np.argmin(best))
                path = np.zeros(n, int)
                for r in range(n - 1, -1, -1):
                    path[r] = q
                    q = back[r, q]
                on = path < k
                for u, v in runs(on):
                    if v - u < 14:
                        continue
                    st = np.array([S[z] for z in path[u:v]]) * CELL
                    lo, hi = M.smooth(st[:, 0], 3), M.smooth(st[:, 0] + st[:, 1], 3)
                    e = edge[a + u:a + v]
                    c, nn = m.c[a + u:a + v], m.norm[a + u:a + v]
                    P, Q = c + nn * (e + sg * lo)[:, None], c + nn * (e + sg * hi)[:, None]
                    keep = thin(np.c_[P, Q])
                    g = shapely.make_valid(Polygon(np.r_[P[keep], Q[keep][::-1]]))
                    g = self.beside(g)
                    if g is None:
                        continue
                    self.strips.append(g)
        self.log(f'{len(self.strips)} strips beside the streets')

    def paved(self, t, wide=7.0):
        """The hard ground beside the carriageways of a tile, with no name yet: places before shops, corners, bus stops."""
        import shapely
        from scipy import ndimage as nd
        x0, z0 = R.X0 + t[0] * R.SIDE, R.Z0 + t[1] * R.SIDE
        pad = 12
        here = shapely.box(x0 - pad, z0 - pad, x0 + R.SIDE + pad, z0 + R.SIDE + pad)
        big = [self.hard[k] for k in self.htree.query(here) if self.level[k] == 0 and self.rank[k] != 'track']
        if not big:
            return []
        road = shapely.unary_union([g.intersection(here) for g in big])
        fx, fz, w, h, L = self.field(here.bounds)
        on = draw(road, fx, fz, w, h)
        far = nd.distance_transform_edt(~on) * CELL
        other = [self.ways[k][0] for k in self.wtree.query(here)] if self.ways else []
        taken = draw(shapely.unary_union(other), fx, fz, w, h) if other else np.zeros_like(on)
        green = np.nan_to_num(L['veg'], nan=0.11)
        it = np.nan_to_num(L['it'], nan=130)
        gain = np.clip((0.09 - green) / 0.08, -1, 1) - 0.12 * np.maximum(far - wide, 0)
        gain = np.where(it < 95, np.maximum(gain, 0.5) - 0.12 * np.maximum(far - 14, 0), gain)
        gain = np.where(L['wall'] | (far > 24), -3.0, gain)
        plots = [self.plots[k] for k in self.ptree.query(here)]
        if plots:                                           # the yard of a house belongs to the yards (yards.py)
            gain = np.where(draw(shapely.unary_union(plots), fx, fz, w, h), -2.0, gain)
        gain = np.where(on | taken, 0.3, gain)
        gain = nd.gaussian_filter(gain, 1.0)
        shape = contours(segment(gain.astype(np.float32) * 0.8, 90), fx, fz, least=8)
        shape = minus(shapely.make_valid(shape), road)
        if other:
            shape = minus(shape, shapely.unary_union(other))
        tile = shapely.box(x0, z0, x0 + R.SIDE, z0 + R.SIDE)
        g = self.beside(shape, least=0.45)
        if g is None:
            return []
        reach = road.buffer(0.7)
        return [q for p in shapely.get_parts(g) if p.intersects(reach) for q in shapely.get_parts(p.intersection(tile)) if q.geom_type == 'Polygon' and q.area > 3]


def late(row):
    """True for a segment that only photos of 2014 or later show: a photo has its date in a field or at the end of the file name."""
    days = [p['date'][:4] if isinstance(p, dict) else p.rsplit('_', 1)[-1][:4] for p in row['photos']]
    return bool(days) and min(days) >= '2014'


def runs(on):
    """[(first, end)] of the runs of True."""
    d = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
    return list(zip(d[::2], d[1::2]))


def draw(g, x0, z0, w, h, cell=CELL):
    from PIL import Image, ImageDraw
    import shapely
    im = Image.new('1', (w, h))
    d = ImageDraw.Draw(im)
    for p in shapely.get_parts(g):
        if p.geom_type != 'Polygon' or p.is_empty:
            continue
        if not p.interiors:
            d.polygon([((x - x0) / cell - 0.5, (z - z0) / cell - 0.5) for x, z in p.exterior.coords], fill=1)
            continue
        one = Image.new('1', (w, h))
        e = ImageDraw.Draw(one)
        e.polygon([((x - x0) / cell - 0.5, (z - z0) / cell - 0.5) for x, z in p.exterior.coords], fill=1)
        for q in p.interiors:
            e.polygon([((x - x0) / cell - 0.5, (z - z0) / cell - 0.5) for x, z in q.coords], fill=0)
        im.paste(1, (0, 0), one)
    return np.array(im)


def snap_corners(ring, corners, far=1.6):
    """The outline goes through the corners: its points nearer than `far` to one give way to it."""
    pts = np.array(ring, float)
    for c in corners:
        d = np.hypot(pts[:, 0] - c[0], pts[:, 1] - c[1])
        k = int(np.argmin(d))
        if d[k] > 3.5:                                      # maybe a long straight edge passes: the nearest point of it
            continue
        near = d < far
        near[k] = True
        pts = np.roll(pts, -k, axis=0)
        near = np.roll(near, -k)
        lo = 1
        while lo < len(pts) and near[lo]:
            lo += 1
        hi = len(pts)
        while hi > lo and near[hi - 1]:
            hi -= 1
        pts = np.r_[[c], pts[lo:hi]]
    return pts


def thin(rows, tol=0.035):
    """The indices of the stations that are needed (Douglas-Peucker on both edges at once)."""
    n = len(rows)
    keep, todo = {0, n - 1}, [(0, n - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        t = (np.arange(a + 1, b) - a) / (b - a)
        worst, at = 0.0, None
        for q in (rows[:, :2], rows[:, 2:]):
            u = q[b] - q[a]
            ln = np.hypot(*u)
            v = q[a + 1:b] - q[a]
            d = np.abs(v[:, 0] * u[1] - v[:, 1] * u[0]) / ln if ln > 1e-6 else np.hypot(*v.T)
            k = int(np.argmax(d))
            if d[k] > worst:
                worst, at = d[k], a + 1 + k
        if worst > tol:
            keep.add(at)
            todo += [(a, at), (at, b)]
    return np.array(sorted(keep))
