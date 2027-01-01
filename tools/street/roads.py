#!/usr/bin/env python3
"""The roads of the territory as one map without overlaps: `data/detail/roads/<i>_<j>.json` for each tile (schema.ROADS).

    uv run --no-project --with numpy --with scipy --with shapely --with pillow --with jsonschema python tools/street/roads.py
        --tiles i,j[;...]   writes these tiles only (the map is made round them, so it is equal to that of a full run)
        --fresh             measures again (else <workspace>/.street/roads/strands.pkl)

Order of the evidence: the laser scan (strength of the echo: asphalt is dark; height: curbs, islands), the orthophotos
(green), the photos of the street that survey.py and survey_roads.py read (what a thing is), OpenStreetMap for what goes
where, and a rule with real widths where a tree hides the road (`quality.measured` false).
All outlines are noded together, also with the borders of the tiles, and each face goes to one area: neighbours share their
points exactly and nothing lies on something else.
"""
import argparse, collections, glob, json, math, os, sys, time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import road_measure as M  # noqa: E402
import road_rasters as R  # noqa: E402
import road_things as T  # noqa: E402
import road_verge as V  # noqa: E402
import schema  # noqa: E402
from road_map import CELL, late, length, Map, minus, spread, thin  # noqa: E402

DETAIL = os.path.join(ROOT, 'data', 'detail')
OUT = os.path.join(DETAIL, 'roads')
SEG = 25.0
GRID = 0.01
OSM_SURFACE = {'asphalt': 'asphalt', 'paved': 'asphalt', 'concrete': 'concrete_slab', 'concrete:plates': 'concrete_slab', 'paving_stones': 'paver', 'sett': 'sett',
               'unhewn_cobblestone': 'sett', 'cobblestone': 'sett', 'gravel': 'gravel', 'fine_gravel': 'gravel', 'pebblestone': 'gravel', 'compacted': 'gravel',
               'unpaved': 'gravel', 'ground': 'dirt', 'dirt': 'dirt', 'sand': 'dirt', 'grass': 'dirt_grass', 'earth': 'dirt'}
PRIORITY = {'bed': -1, 'island': 0, 'apron': 1, 'junction': 2, 'carriage': 3, 'path': 4, 'sidewalk': 5, 'parking': 6}


def tile_box(t):
    return R.X0 + t[0] * R.SIDE, R.Z0 + t[1] * R.SIDE, R.X0 + (t[0] + 1) * R.SIDE, R.Z0 + (t[1] + 1) * R.SIDE


# ---------------------------------------------------------------- what a surface is

class Photos:
    """What the photos said about a road: the segments of data/detail/street (survey.py) and of .../roads_photo (survey_roads.py)."""

    def __init__(self):
        self.rows = collections.defaultdict(dict)
        for f in sorted(glob.glob(os.path.join(DETAIL, 'street', '*.json'))):
            for s in json.load(open(f, encoding='utf-8'))['segments']:
                if s.get('photos'):
                    self.rows[s['id']][int(s['s0'] // SEG)] = s
        self.spots, self.things, self.drop = {}, [], []
        frame = R.Frame()
        self.eyes, index = {}, os.path.join(R.STREET, 'photos', 'index.json')      # photo -> where its camera stood
        if os.path.exists(index):
            with open(index, encoding='utf-8') as f:
                self.eyes = {v['file']: frame.wgs_to_game(*v['pos']) for v in json.load(f)['views'].values() if v.get('visible')}
        for f in sorted(glob.glob(os.path.join(DETAIL, 'roads_photo', '*.json'))):
            doc = json.load(open(f, encoding='utf-8'))
            for s in doc['segments']:
                k, old = int(s['s0'] // SEG), self.rows[s['id']].get(int(s['s0'] // SEG), {})
                row = {**s, 'features': old.get('features'), 'manholes': old.get('manholes')}
                row['road'] = {q: old.get('road', {}).get(q) if v is None else v for q, v in s['road'].items()}
                self.rows[s['id']][k] = row
            self.spots.update({q['id']: q for q in doc['junctions']})
            self.things += doc['things']
            self.drop += doc['drop']

    def of(self, road, s0, s1):
        return [r for k, r in sorted(self.rows.get(road, {}).items()) if r['s1'] > s0 + 1 and r['s0'] < s1 - 1]

    def surface(self, road, s0, s1):
        """(surface, how) of a part of a road, or None. how: `seen` on a photo of its time, `late` on a newer one only, `road` = no photo
        of this part, but the nearest ones before and after it on the same road say so."""
        rows = [r for r in self.of(road, s0, s1) if r['road']['surface']]
        for how in ('seen', 'late'):
            n = collections.Counter(r['road']['surface'] for r in rows if late(r) == (how == 'late'))
            if n:
                if how == 'late' and (near := self.beside(road, s0, s1)):
                    return near
                return max(sorted(n), key=lambda k: n[k]), how
        return self.beside(road, s0, s1)

    def beside(self, road, s0, s1):
        rows = [r for _, r in sorted(self.rows.get(road, {}).items()) if r['road']['surface'] and not late(r)]
        ends = [(s0 - r['s1'], r) for r in rows if r['s1'] <= s0 + 1][-1:] + [(r['s0'] - s1, r) for r in rows if r['s0'] >= s1 - 1][:1]
        ends = sorted((q for q in ends if q[0] < BETWEEN), key=lambda q: q[0])
        if not ends or ends[0][0] > (ALONG if len(ends) < 2 else BETWEEN):
            return None
        if len({r['road']['surface'] in LOOSE for _, r in ends}) > 1 and ends[0][0] > SEG:
            return None                                         # the road changes somewhere between them: the scan knows where
        return ends[0][1]['road']['surface'], 'road'


# m: so far a reading holds for its road, past the last photo and between two that agree. Tried on the photos of 2011 themselves, paved or
# not is right in 93 % at 100 m past one, in 97 % at 200 m between two.
ALONG, BETWEEN = 100.0, 200.0
LOOSE = ('gravel', 'dirt', 'dirt_grass')


def surface_of(link, veg, it, photo):
    """(surface, source): the photo, else the scan (asphalt is dark), else the map. `photo` is what Photos.surface says."""
    if link.tags.get('surface:2011'):
        return link.tags['surface:2011'], 'ortho'
    kind, how = photo or (None, None)
    if how == 'late' and kind not in LOOSE and it >= 98:
        kind = None                                             # paved after the scan of 2017
    if how == 'road' and kind == 'asphalt_patched' and it < 98 and veg < 0.12:
        kind = None                                             # how even it is, the scan sees better than a photo farther on
    if kind and not (kind in LOOSE and it < 80 and link.cls == 'main'):
        return kind, 'photo'
    tag = OSM_SURFACE.get(link.tags.get('surface'))
    if tag in ('sett', 'paver', 'concrete_slab'):
        return tag, 'osm'
    if it < 98 and veg < 0.12:
        return 'asphalt', 'lidar'
    if tag == 'asphalt' or link.cls == 'main' and not tag:
        return 'asphalt_patched', 'osm'
    if veg > 0.10 and link.cls != 'main':
        return 'dirt_grass', 'ortho'
    return ('dirt' if link.cls == 'track' or tag == 'dirt' else 'gravel'), 'ortho'


def curb_step(r, pts, side):
    """The height of the ground to the left (side 1) of a line over that to its right, without the slope: one value for each point."""
    p = np.asarray(pts, float)
    d = np.gradient(p, axis=0)
    d /= np.maximum(np.hypot(*d.T), 1e-9)[:, None]
    n = np.c_[d[:, 1], -d[:, 0]] * side
    h = lambda q: r.sample('high', p[:, 0] + n[:, 0] * q, p[:, 1] + n[:, 1] * q).astype(float)
    a, b, c, e = h(-1.6), h(-0.55), h(0.55), h(1.6)
    return (c - b) - np.clip(((b - a) + (e - c)) / 2, -0.06, 0.06)


# ---------------------------------------------------------------- the partition

class Source:
    __slots__ = ('kind', 'geom', 'level', 'data')

    def __init__(self, kind, geom, level=0, **data):
        self.kind, self.geom, self.level, self.data = kind, geom, level, data


FAMILY = {'asphalt': 'paved', 'asphalt_patched': 'paved', 'gravel': 'loose', 'dirt': 'loose', 'dirt_grass': 'loose'}


def recut(m, photos):
    """A carriage is one area only as far as it has one kind of surface: it is cut where the photos say that asphalt, slabs, setts or
    earth begin, there at the greatest step of the echo within 12 m."""
    import shapely
    from shapely.ops import split
    bodies = []
    for g, l, s0, s1 in m.bodies:
        r0, r1 = Writer.road_run(l, s0, s1)
        kinds = []                                          # [first metre on the road, family]
        for r in photos.of(l.road['id'], r0, r1):
            f = FAMILY.get(r['road']['surface'], r['road']['surface'])
            if f and not late(r):
                kinds.append((max(r0, r['s0']), min(r1, r['s1']), f))
        runs = []
        for a, b, f in kinds:
            if runs and runs[-1][2] == f:
                runs[-1][1] = b
            else:
                runs.append([a, b, f])
        # one photo alone needs the scan at its side
        def sure(q):
            it = Writer.look_of(m, l, s0 + q[0] - r0, s0 + q[1] - r0)[1]
            return q[1] - q[0] > 1.5 * SEG or q[2] not in ('paved', 'loose') or (it < 170 if q[2] == 'paved' else it > 130)
        runs = [q for q in runs if sure(q)]
        cuts = []
        for p, q in zip(runs, runs[1:]):
            if p[2] == q[2]:
                continue
            at, tries = (p[1] + q[0]) / 2, np.arange(-12.0, 12.1, 2.0)
            if {p[2], q[2]} == {'paved', 'loose'}:
                step = [Writer.look_of(m, l, s0 + at + d - r0 + 1, s0 + at + d - r0 + 7)[1] - Writer.look_of(m, l, s0 + at + d - r0 - 7, s0 + at + d - r0 - 1)[1] - 0.8 * abs(d) * (1 if q[2] == 'loose' else -1) for d in tries]
                step = np.array(step) * (1 if q[2] == 'loose' else -1)
                at += tries[int(np.argmax(step))] if step.max() > 20 else 0
            if at - r0 > 8 and r1 - at > 8:
                cuts.append(s0 + at - r0)
        parts, left = [(g, s0, s1)], s0
        for c in cuts if g.geom_type == 'Polygon' else []:
            L, Q = m.run(l, c, c + 0.5)
            a, b = L[0], Q[0]
            u = (b - a) / max(np.hypot(*(b - a)), 1e-6)
            whole, _, _ = parts.pop()
            two = split(whole, shapely.LineString([a - u * 4, b + u * 4]))
            ahead = (m.run(l, c + 2, c + 3)[0][0] + m.run(l, c + 2, c + 3)[1][0]) / 2 - (a + b) / 2
            side = lambda p: float(np.dot(np.array(p.representative_point().coords[0]) - (a + b) / 2, ahead)) > 0
            fore, back = [p for p in two.geoms if side(p)], [p for p in two.geoms if not side(p)]
            if not fore or not back:
                parts.append((whole, left, s1))
                continue
            parts += [(shapely.unary_union(back), left, c), (shapely.unary_union(fore), c, s1)]
            left = c
        bodies += [(p, l, a, b) for p, a, b in parts]
    if len(bodies) > len(m.bodies):
        print(f'  {len(bodies) - len(m.bodies)} carriages cut where the surface changes')
    m.bodies = bodies
    m.shapes()


def sources(m, photos):
    """All that wants a place in the map, with its attributes."""
    out = []
    count = collections.Counter()
    for g, l, s0, s1 in sorted(m.bodies, key=lambda b: (b[1].n, b[2])):
        k = m.place[l.n]
        count[l.n] += 1
        out.append(Source('carriage', g, l.level, id=f'r{l.road["id"]}_{k}' + ('' if count[l.n] == 1 else f'-{count[l.n]}'), link=l, s0=s0, s1=s1))
    for g, j in m.knots:
        out.append(Source('junction', g, max((a.link.level for a in j['arms']), key=abs, default=0) if all(a.link.level for a in j['arms']) else 0, id=f'jct:{j["at"][0]:.0f}_{j["at"][1]:.0f}', junction=j))
    for g, s, h in m.isles:
        c = g.centroid
        out.append(Source('island', g, 0, id=f'isl:{c.x:.0f}_{c.y:.0f}', surface=s, h=h))
    hand = os.path.join(DETAIL, 'roads_hand.json')          # what a person saw and no scan can tell
    for x, z, r in json.load(open(hand, encoding='utf-8'))['flowerbeds'] if os.path.exists(hand) else []:
        import shapely
        out.append(Source('bed', shapely.Point(x, z).buffer(r, quad_segs=10), 0, id=f'bed:{x:.0f}_{z:.0f}'))
    for g, s in m.aprons:
        c = g.centroid
        out.append(Source('apron', g, 0, id=f'apr:{c.x:.0f}_{c.y:.0f}', surface=s))
    for g, l in m.ways:
        k = m.place[l.n]
        out.append(Source('path', g, l.level, id=f'p{l.road["id"]}_{k}', link=l))
    return out


CURB_SEEN = 35.0                                # m: so far a photo tells whether the street has curbs
MOUTH = 110.0                                   # m2 at most: more is a square, not the mouth of a road
INNER, SHORT_LANE = 0.5, 25.0                    # share of the outline of a lane that lies against asphalt; m: so long at most


def one_floor(m, src, photos):
    """A short service lane inside or between paved places is a line in the map, no floor of its own: it goes into the largest place
    beside it, unless a photo or a tag says what it is. The ground under a canopy goes to the forecourt around it."""
    import shapely
    with open(os.path.join(DETAIL, 'roads_hand.json'), encoding='utf-8') as f:
        hand = json.load(f)
    house = {b['id']: shapely.Polygon(b['pts']) for b in m.town['buildings']}
    walls = shapely.unary_union([g.buffer(0.3, join_style='mitre') for n, g in house.items() if n not in hand['free_under'] and any(g.distance(house[k]) < 5 for k in hand['paved_under'])])
    isles = shapely.unary_union([s.geom for s in src if s.kind in ('island', 'bed')])
    for s in src:
        if s.kind == 'junction':
            for n in hand['paved_under']:
                if s.geom.intersects(house[n]):
                    s.geom = shapely.union_all([s.geom, house[n], *(shapely.Polygon(r) for p in shapely.get_parts(s.geom) for r in p.interiors if shapely.Polygon(r).intersects(house[n]))])
                    s.geom = s.geom.difference(walls).difference(isles)
    def loose(s):
        l, d = s.data['link'], s.data
        said = photos.surface(l.road['id'], *Writer.road_run(l, d['s0'], d['s1']))
        kind, by = surface_of(l, *Writer.look_of(m, l, d['s0'], d['s1']), said)
        return kind in LOOSE, by == 'photo' or l.tags.get('surface')
    state = {id(s): loose(s) for s in src if s.kind == 'carriage'}
    hard = [s for s in src if s.kind in ('carriage', 'junction') and s.geom is not None]
    solid = {id(s) for s in hard if s.kind == 'carriage' and not state[id(s)][0]}
    for s in hard:
        if s.kind == 'junction':
            arms = [a.link for a in s.data['junction']['arms']]
            top = min((list(M.RULE).index(l.cls) for l in arms), default=None)
            if any(id(c) in solid and c.data['link'] in arms and list(M.RULE).index(c.data['link'].cls) == top for c in hard if c.kind == 'carriage'):
                solid.add(id(s))
    lanes = [s for s in hard if s.kind == 'carriage' and not s.level and state[id(s)][0] and not state[id(s)][1]
             and s.data['link'].cls == 'service' and length(s.data['link'].road['pts']) <= SHORT_LANE]
    tree, gone, again = shapely.STRtree([s.geom for s in hard]), set(), True
    while again:                                            # a lane between two of them follows them
        again = False
        for s in lanes:
            if id(s) in gone:
                continue
            near = [q for q in (hard[k] for k in tree.query(s.geom.buffer(0.2), 'intersects')) if q is not s and id(q) not in gone and id(q) in solid]
            line = s.geom.boundary
            touch = [(line.intersection(q.geom.buffer(0.1)).length, q) for q in near if not q.level]
            if touch and line.intersection(shapely.unary_union([q.geom.buffer(0.1) for _, q in touch])).length >= INNER * line.length:
                q = max(touch, key=lambda v: v[0])[1]
                q.geom = shapely.union_all([q.geom, s.geom.buffer(0.05, join_style='mitre')]).buffer(0)
                gone.add(id(s))
                again = True
                tree = shapely.STRtree([q.geom for q in hard])
                print(f'  {s.data["id"]} is a part of the paved place around it')
    for s in src:                                           # no notches between what came together
        if s.kind == 'junction':
            for n in hand['paved_under']:
                if s.geom.intersects(house[n]):
                    s.geom = shapely.union_all([s.geom, s.geom.buffer(1.0).buffer(-1.0).intersection(house[n].buffer(8))]).difference(walls).difference(isles)
    return [s for s in src if id(s) not in gone]


def loose_bays(m, src, photos):
    """The bays of earth at junctions and before yards that the outlines of the asphalt took in, as sources that win over them."""
    import shapely
    from shapely.geometry import LineString
    paved, streets, lanes, half, arms, soil_seen, kinds = [], [], [], [], [], [], collections.defaultdict(set)
    with open(os.path.join(DETAIL, 'roads_hand.json'), encoding='utf-8') as f:
        hand = json.load(f)
    solid = lambda s: s not in LOOSE and s != 'sett'
    for g, l, s0, s1 in m.bodies:
        if l.level:
            continue
        kind, by = surface_of(l, *Writer.look_of(m, l, s0, s1), photos.surface(l.road['id'], *Writer.road_run(l, s0, s1)))
        kinds[l.n].add(solid(kind))
        if solid(kind):
            L, Q = m.run(l)                                 # the whole link: the lanes go on into its junctions
            wide = float(np.median(np.hypot(*(L - Q).T)))
            lanes.append(LineString((L + Q) / 2).buffer(max(wide * 0.40, 3.3 if l.cls == 'main' else 1.8), cap_style='flat'))
            half.append(max(0.0, wide * 0.10))              # from the lanes to the edge
            if l.cls != 'main':                             # a highway got new lanes after 2011: its own outline stays
                paved.append(g)
        else:
            arms.append((g, kind))
            if by == 'photo' or l.road['id'] in hand['mouths']:
                soil_seen.append(g)
    for g, j in m.knots:                                    # not the junctions of earth roads, not the roundabouts
        ends = [a.link for a in j['arms']]
        top = min((list(M.RULE).index(l.cls) for l in ends), default=None)
        if not any(l.level or l.ring for l in ends) and (any(True in kinds[l.n] for l in ends if list(M.RULE).index(l.cls) == top) or sum(True in kinds[l.n] for l in ends) > 1):
            paved.append(g)
            if sum(True in kinds[l.n] for l in ends) > 1:   # an asphalt street goes through
                streets.append(j)
    seen = shapely.MultiPoint(hand['bays'])                 # pavers and pale concrete have the echo of sand: a person looked at each on the pictures
    earth, hard, out = shapely.STRtree([g for g, _ in arms]), shapely.STRtree(m.hard), []
    whole, tree, asphalt = [], shapely.STRtree(lanes), shapely.MultiPoint(hand['no_mouth'])
    for g, j in m.knots:                                    # the mouth of an earth road that a photo shows is earth up to the edge of the street
        if j not in streets:
            continue
        for a in (a for a in soil_seen if a.distance(g) < 0.3):
            street = shapely.unary_union([lanes[k].buffer(half[k], cap_style='flat') for k in tree.query(g, 'intersects')])
            for q in shapely.get_parts(minus(g, street)).tolist():
                if q.area < MOUTH and q.intersection(a.buffer(0.3)).area > 0.6 and not any(q.intersects(w) for w in whole) and not q.intersects(asphalt) and V.echo(m, q) > V.EARTH - 10:
                    whole.append(q)
    for g in whole + [g for g in V.bays(m, paved, lanes, m.tiles) if g.intersects(seen) and not any(g.intersects(q) for q in whole)]:
        box = g.buffer(14)
        soil = shapely.unary_union([arms[k][0] for k in earth.query(box, 'intersects')])
        g = V.soft(g, shapely.unary_union([m.hard[k] for k in hard.query(box, 'intersects')]).difference(soil.buffer(0.02)).buffer(0), soil)
        if g is None or V.corner(g, soil) < 85:
            continue
        near = earth.query(g, 'dwithin', distance=1.5)
        c = g.representative_point()
        out.append(Source('apron', g, 0, id=f'bay:{c.x:.0f}_{c.y:.0f}', surface=arms[near[0]][1] if len(near) else 'dirt'))
    return out


def partition(m, src, tiles):
    """{(tile, source number): polygon}: noded on the grid of 1 cm."""
    import shapely
    from shapely import STRtree
    geoms = [s.geom for s in src]
    lines = [shapely.boundary(g) for g in geoms]
    xs, zs = sorted({R.X0 + i * R.SIDE for t in tiles for i in (t[0], t[0] + 1)}), sorted({R.Z0 + j * R.SIDE for t in tiles for j in (t[1], t[1] + 1)})
    lines += [shapely.LineString([(x, zs[0] - 1), (x, zs[-1] + 1)]) for x in xs] + [shapely.LineString([(xs[0] - 1, z), (xs[-1] + 1, z)]) for z in zs]
    net = shapely.unary_union(shapely.get_parts(np.array(lines, object)), grid_size=GRID)
    faces = shapely.get_parts(shapely.polygonize([net]))
    faces = faces[shapely.area(faces) > 0]
    spot = shapely.point_on_surface(faces)
    tree = STRtree(geoms)
    f, s = tree.query(spot, 'intersects')
    levels = sorted({q.level for q in src})
    owner = {v: np.full(len(faces), -1) for v in levels}
    rank = np.array([PRIORITY[q.kind] * 10000000 + k for k, q in enumerate(src)])
    lev = np.array([q.level for q in src])
    for a, b in zip(f, s):
        o = owner[lev[b]]
        if o[a] < 0 or rank[b] < rank[o[a]]:
            o[a] = b
    # a sliver goes to the neighbour with the longest common border
    area, per = shapely.area(faces), shapely.length(faces)
    slim = np.flatnonzero((area / per < 0.06) | (area < 0.15))
    ftree = STRtree(faces)
    for lv in levels:
        o = owner[lv]
        for k in [*slim[np.argsort(area[slim])], *(q for q in slim if o[q] < 0)]:       # the last ones once more, after their neighbours
            if lv and o[k] < 0:
                continue
            best = collections.Counter()
            for q in ftree.query(faces[k], 'touches'):
                if q not in slim or area[q] > area[k] or o[k] < 0 <= o[q]:
                    best[o[q]] += shapely.length(shapely.intersection(shapely.boundary(faces[k]), shapely.boundary(faces[q])))
            if o[k] < 0 and -1 in best and best[-1] < 0.6 * per[k]:        # a crack between two areas, not the ground beside them
                del best[-1]
            if best:
                w = max(best, key=lambda v: (best[v], v))
                if best[w] > 0.02:
                    o[k] = w
    # a scrap of a foot way goes to the way beside it
    walk = [k for k, q in enumerate(src) if q.kind in ('path', 'sidewalk', 'parking')]
    o = owner.get(0, np.zeros(0, int))
    mine = collections.defaultdict(list)
    for k in np.flatnonzero(np.isin(o, walk)):
        mine[int(o[k])].append(k)
    for w in sorted(mine):
        if sum(area[mine[w]]) > 5:
            continue
        best = collections.Counter()
        for k in mine[w]:
            for q in ftree.query(faces[k], 'touches'):
                if o[q] != w and o[q] in mine:
                    best[int(o[q])] += shapely.length(shapely.intersection(shapely.boundary(faces[k]), shapely.boundary(faces[q])))
        to = max(best, key=lambda v: (best[v], v)) if best and max(best.values()) > 0.4 else -1 if sum(area[mine[w]]) < 2 else w
        if to != w:
            o[mine[w]] = to
            if to >= 0:
                mine[to] += mine[w]
            mine[w] = []
    inside = np.floor((np.c_[shapely.get_x(spot), shapely.get_y(spot)] - [R.X0, R.Z0]) / R.SIDE).astype(int)
    group = collections.defaultdict(list)
    want = set(tiles)
    for lv in levels:
        for _ in range(3):                                  # a speck that hangs on nothing of its own goes to its neighbour too
            o, own = owner[lv], collections.defaultdict(list)
            for k in np.flatnonzero(o >= 0):
                own[int(inside[k][0]), int(inside[k][1]), int(o[k])].append(k)
            moved = 0
            for key, ks in own.items():
                if len(ks) < 2 and area[ks[0]] > 0.06:
                    continue
                parts = shapely.get_parts(shapely.coverage_union_all(faces[ks]))
                for p in parts[shapely.area(parts) <= 0.06]:
                    for k in ks:
                        if not p.covers(spot[k]):
                            continue
                        best = collections.Counter()
                        for q in ftree.query(faces[k], 'touches'):
                            if o[q] != o[k]:
                                best[int(o[q])] += shapely.length(shapely.intersection(shapely.boundary(faces[k]), shapely.boundary(faces[q])))
                        o[k] = max(best, key=lambda v: (best[v], v)) if best else -1
                        moved += 1
            if not moved:
                break
        for k in np.flatnonzero(owner[lv] >= 0):
            t = (int(inside[k][0]), int(inside[k][1]))
            if t in want:
                group[t, int(owner[lv][k])].append(faces[k])
    return {k: shapely.coverage_union_all(v) for k, v in group.items()}


def near_points(rings, least=0.05):
    """{point: point}: of points nearer than `least` all take the place of one (the same in every ring of the map)."""
    pts = sorted({p for r in rings for p in r})
    from scipy.spatial import cKDTree
    a = np.array(pts)
    to = {}
    # points on the border of a tile stay on it
    edge = lambda p: ((p[0] - R.X0) % R.SIDE < 1e-6) + ((p[1] - R.Z0) % R.SIDE < 1e-6)
    parent = list(range(len(pts)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, j in cKDTree(a).query_pairs(least - 1e-6):
        i, j = find(i), find(j)
        if i != j:
            if edge(pts[j]) > edge(pts[i]):
                i, j = j, i
            parent[j] = i
    for i, p in enumerate(pts):
        q = find(i)
        if q != i:
            to[p] = pts[q]
    return to


# ---------------------------------------------------------------- the files

class Writer:
    def __init__(self, m, src, faces, photos, tiles):
        self.m, self.src, self.photos, self.tiles = m, src, photos, tiles
        self.pieces = []                                    # (tile, source, exterior, holes)
        key = lambda c: [(round(x, 2) + 0.0, round(z, 2) + 0.0) for x, z in list(c)[:-1]]
        import shapely
        raw = []
        for (t, k), g in sorted(faces.items()):
            for p in sorted(shapely.get_parts(g), key=lambda p: -p.area):
                raw.append((t, k, key(p.exterior.coords), [key(h.coords) for h in p.interiors]))
        to = near_points([r for _, _, e, hs in raw for r in (e, *hs)])

        def clean(ring):
            out = []
            for p in ring:
                p = to.get(p, p)
                if not out or out[-1] != p:
                    out.append(p)
            while len(out) > 1 and out[0] == out[-1]:
                out.pop()
            return out
        for t, k, e, hs in raw:
            hs = [q for h in hs for q in loops(clean(h)) if len(q) > 2 and shapely.Polygon(q).area > 0.05]
            e = [q for q in loops(clean(e)) if len(q) > 2]
            way = turn(max(e, key=lambda q: abs(turn(q)))) if e else 0
            hs += [q for q in e if turn(q) * way < 0 and abs(turn(q)) > 0.1]        # the outline touches one of its holes
            for q in e:                                     # an outline that touches itself is two areas
                if turn(q) * way < 0:
                    continue
                if len(q) > 2 and shapely.Polygon(q).area > 0.05:
                    p = shapely.Polygon(q)
                    self.pieces.append((t, k, q, [h for h in hs if p.covers(shapely.Polygon(h).representative_point())]))
        self.close()
        self.fill()
        self.log = m.log

    def solid(self):
        """Where nobody may put a thing: the final carriageways and bays (a grass triangle in a junction is a hole in them); when only some
        tiles are made, the outlines beyond them too."""
        import shapely
        made = shapely.unary_union([shapely.box(*tile_box(t)) for t in self.tiles])
        return [g for g in ([] if self.m.whole else (minus(h, made) for h in self.m.hard)) if not g.is_empty] + [shapely.Polygon(e, hs) for _, k, e, hs in self.pieces if self.src[k].kind in ('carriage', 'junction', 'apron')]

    def fill(self, thin=0.03):
        """A gap of a few centimetres that areas enclose goes to the area with the longest line beside it."""
        import shapely
        groups = collections.defaultdict(list)
        for n, (t, k, _, _) in enumerate(self.pieces):
            groups[t, self.src[k].level].append(n)
        for rows in groups.values():
            shapes = [shapely.Polygon(self.pieces[n][2], self.pieces[n][3]) for n in rows]
            for h in [h for p in shapely.get_parts(shapely.coverage_union_all(shapes)) for h in p.interiors]:
                gap = shapely.Polygon(h)
                if gap.area / gap.length >= thin:
                    continue
                best = max(range(len(rows)), key=lambda q: shapes[q].boundary.intersection(h).length)
                one = shapely.make_valid(shapely.union(shapes[best], gap))
                if one.geom_type != 'Polygon':
                    continue
                shapes[best], line = one, lambda c: [(round(x, 2) + 0.0, round(z, 2) + 0.0) for x, z in list(c.coords)[:-1]]
                t, k, _, _ = self.pieces[rows[best]]
                self.pieces[rows[best]] = (t, k, line(one.exterior), [line(q) for q in one.interiors])

    def close(self, thin=0.05):
        """A crack of a few square centimetres: where one area has a point on the common line that the other has not, it gets it."""
        groups = collections.defaultdict(list)
        for t, k, e, hs in self.pieces:
            groups[t, self.src[k].level].extend(orient(r, n == 0) for n, r in enumerate((e, *hs)))
        for rings in groups.values():
            edges = {(a, b): r for r in rings for a, b in zip(r, r[1:] + r[:1])}
            free = collections.defaultdict(list)
            for (a, b), r in edges.items():
                if (b, a) not in edges:
                    free[a].append((b, r))
            for (a, b), r in list(edges.items()):
                if (b, a) in edges or math.dist(a, b) > 12:
                    continue
                chain, p = [], b                            # the other side goes from b to a by some more points
                while p != a and len(chain) < 5:
                    p = next((q for q, other in free.get(p, ()) if other is not r), None)
                    if p is None:
                        break
                    chain.append(p)
                if p != a or len(chain) < 2:
                    continue
                u = ((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b))
                if all(abs((q[0] - a[0]) * u[1] - (q[1] - a[1]) * u[0]) < thin for q in chain):
                    k = r.index(a)
                    r[k + 1:k + 1] = chain[:-1][::-1]

    def attributes(self, k):
        """The fields of an area that do not depend on the tile."""
        s = self.src[k]
        d = s.data
        if s.kind == 'island':
            return dict(id=d['id'], road=None, kind='island', surface=d['surface'], wear=0, h=d['h'], source='lidar')
        if s.kind == 'bed':
            return dict(id=d['id'], road=None, kind='island', surface='flowerbed', wear=0, h=0.2, source='photo')
        if s.kind == 'apron':
            return dict(id=d['id'], road=None, kind='carriage', surface=d['surface'], wear=0, source='lidar' if d['id'].startswith('bay:') else 'ortho')
        if s.kind in ('sidewalk', 'parking'):
            return dict(id=d['id'], road=None, kind=s.kind, surface=d['surface'], wear=1, source='ortho')
        if s.kind == 'junction':
            arms = d['junction']['arms']
            best = min(arms, key=lambda a: (list(M.RULE).index(a.link.cls), a.link.n)) if arms else None
            top = [self.arm(q) for q in arms if q.link.cls == best.link.cls] if best else [('asphalt', 'rule')]
            top = [q for q in top if q[1] in ('photo', 'lidar')] or top     # what is seen of an arm is more than what the map says of another
            if all(q[0] in LOOSE for q in top):                 # a paved street goes through where an earth road of a higher class ends
                every = [self.arm(q) for q in arms]
                paved = [q for q in every if q[0] not in LOOSE and q[1] in ('photo', 'lidar')]
                top = paved if len(paved) > 1 and len(paved) >= len(every) - len(paved) else top
            n = collections.Counter(q[0] for q in top)
            every = [self.arm(q) for q in arms]
            soil = [q for q in every if q[0] in LOOSE]
            if len(every) > 2 and len(soil) == len(every) - 1 and any(q[1] == 'photo' for q in soil):       # the asphalt ends here
                top = [q for q in top if q[0] in LOOSE] or soil
                n = collections.Counter(q[0] for q in top)
            a = max(top, key=lambda q: (n[q[0]], q[0].startswith('asphalt'), q[1] == 'photo', q[0]))
            axes = []
            for q in arms:
                P, _ = self.axis(q.link, *((0, q.cut) if q.end == 0 else (length(q.link.pts) - q.cut, length(q.link.pts))))
                axes.append(P)
            for n in d['junction']['inside']:
                axes.append(self.axis(self.m.by[n], 0, None)[0])
            return dict(id=d['id'], road=best.link.road['id'] if best else None, kind='carriage', surface=a[0], wear=self.wear(best.link, 0, 1e9) if best else 1, axes=[x for x in axes if len(x) > 1], source=a[1])
        l = d['link']
        if s.kind == 'path':
            veg, it = self.look(l, 0, None)
            tag = OSM_SURFACE.get(l.tags.get('surface'))
            surf = tag or ('asphalt' if it < 100 else 'dirt' if l.road['surface'] == 'dirt' or veg > 0.09 else 'paver')
            P, w = self.axis(l, 0, None)
            kind = 'sidewalk' if l.tags.get('footway') in ('sidewalk', 'crossing') or self.beside(s.geom) else 'path'
            return dict(id=d['id'], road=l.road['id'], kind=kind, surface=surf, wear=1, axis=P, width=w, source='osm' if tag else 'ortho', **({'level': s.level} if s.level else {}))
        P, w = self.axis(l, d['s0'], d['s1'])
        surf, source = surface_of(l, *self.look(l, d['s0'], d['s1']), self.photos.surface(l.road['id'], *self.road_run(l, d['s0'], d['s1'])))
        short = l.cls == 'service' and len(self.m.nodes[l.a]) * len(self.m.nodes[l.b]) in (1, 2, 3) and length(l.pts) < 45 and not l.road['name']
        return dict(id=d['id'], road=l.road['id'], kind='driveway' if short else 'carriage', surface=surf, wear=self.wear(l, d['s0'], d['s1']), axis=P, width=w,
                    source=source, **({'level': s.level} if s.level else {}))

    def beside(self, g):
        """True for a way that runs along a carriageway."""
        import shapely
        near = [self.m.hard[k] for k in self.m.htree.query(g.buffer(2))]
        return bool(near) and g.intersection(shapely.unary_union(near).buffer(2.5)).area > 0.6 * g.area

    def arm(self, a):
        l, ln = a.link, length(a.link.pts)
        s = min(a.cut + 5, ln / 2)
        s = s if a.end == 0 else ln - s
        return surface_of(l, *self.look(l, max(0, s - 4), min(ln, s + 4)), self.photos.surface(l.road['id'], *self.road_run(l, max(0, s - 20), min(ln, s + 20))))

    @staticmethod
    def road_run(l, s0, s1):
        """The arc lengths of a part of a link along its whole road (as in town.json and in the survey)."""
        pts = [M.key(p) for p in l.road['pts']]
        at, s = None, 0.0
        for k, p in enumerate(pts):
            if k:
                s += math.dist(pts[k - 1], p)
            if p == l.a and (len(l.pts) < 2 or (k + 1 < len(pts) and l.pts[1] in pts[k + 1:k + 3])):
                at = s
                break
        at = at or 0.0
        return at + s0, at + (length(l.pts) if s1 is None else s1)

    def look(self, l, s0, s1):
        return self.look_of(self.m, l, s0, s1)

    @staticmethod
    def look_of(map_, l, s0, s1):
        m, a, b, turned = map_.of[l.n]
        s1 = b - a if s1 is None else s1
        lo, hi = (b - s1, b - s0) if turned else (a + s0, a + s1)
        k = (m.t >= lo) & (m.t <= hi)
        if not k.any():
            k[int(np.argmin(np.abs(m.t - (lo + hi) / 2)))] = True
        return float(np.median(m.core['veg'][k])), float(np.median(m.core['it'][k]))

    def axis(self, l, s0, s1):
        L, Q = self.m.run(l, s0, s1)
        c = (L + Q) / 2
        keep = thin(np.c_[c, c], 0.06)
        return [[round(float(x), 2), round(float(z), 2)] for x, z in c[keep]], round(float(np.median(np.hypot(*(L - Q).T))), 2)

    def wear(self, l, s0, s1):
        w = [r['road']['wear'] for r in self.photos.of(l.road['id'], *self.road_run(l, s0, min(s1, length(l.pts)))) if r['road'].get('wear') is not None]
        return int(round(sum(w) / len(w))) if w else 1 if l.cls == 'main' else 2 if l.cls == 'street' else 2

    # ---- borders
    def edges(self):
        """{tile: [edge]}: the common lines of the areas of a tile, with their kind."""
        out = collections.defaultdict(list)
        attr = {}
        for t in self.tiles:
            side = collections.defaultdict(list)            # segment -> [(area number in the tile, forward)]
            rows = [(n, p) for n, p in enumerate(self.pieces) if p[0] == t]
            for n, (_, k, e, hs) in rows:
                for ring in (e, *hs):
                    for a, b in zip(ring, ring[1:] + ring[:1]):
                        side[(a, b) if a < b else (b, a)].append((n, a < b))
            x0, z0, x1, z1 = tile_box(t)
            chains = collections.defaultdict(list)
            for (a, b), own in side.items():
                if (a[0] == b[0] and a[0] in (x0, x1)) or (a[1] == b[1] and a[1] in (z0, z1)):
                    continue                                # the border of the tile is no edge
                own = sorted(own, key=lambda o: (PRIORITY[self.src[self.pieces[o[0]][1]].kind], o[0]))
                n = own[0][0]
                o = own[1][0] if len(own) > 1 else None
                kinds = {self.src[self.pieces[q][1]].kind for q in (n, o) if q is not None}
                if len(own) > 1 and kinds <= {'carriage', 'junction', 'apron'}:
                    continue                                # only the end of an arm
                # the island is lower in rank but it is the higher side: `a` is always the road
                if kinds <= {'bed', 'island'} and o is not None:
                    continue
                if o is not None and self.src[self.pieces[n][1]].kind in ('island', 'bed'):
                    n, o = o, n
                    own = own[::-1]
                chains[n, o].append((a, b) if own[0][1] else (b, a))
            for (n, o), segs in chains.items():
                for line in joined(segs):
                    out[t] += self.edge(n, o, line)
        return out

    def edge(self, n, o, line):
        """One common line cut where its kind changes; the area `n` lies at one side of it, `h` is the height of the other side."""
        a, b = self.pieces[n], self.pieces[o] if o is not None else None
        A, B = self.src[a[1]].kind, self.src[b[1]].kind if b else None
        name = lambda q: self.names[q] if q is not None else None
        pts = np.array(line)
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
        base = dict(a=name(n), b=name(o))
        P = [[round(float(x), 2), round(float(z), 2)] for x, z in line]
        if A in ('path', 'sidewalk', 'parking') and B in (None, 'path', 'sidewalk', 'parking'):
            return [dict(base, kind='flush', h=0.0, pts=P)] if d[-1] > 0.3 else []
        surf = self.surf[a[1]]
        hard = surf not in LOOSE
        if B == 'island':
            return [dict(base, kind='curb', h=self.src[b[1]].data['h'], pts=P) if hard else dict(base, kind='flush', h=0.0, pts=P)]
        if B == 'apron' or A == 'apron':
            return [dict(base, kind='flush', h=0.0, pts=P)]
        # the area `a` is at the left hand of its ring (x right, z down: ccw in x, z has it on the left when z grows down)
        s = np.arange(0.5, max(d[-1], 0.6), 1.0)
        q = np.c_[np.interp(s, d, pts[:, 0]), np.interp(s, d, pts[:, 1])]
        if len(q) < 2:
            q = np.array([pts[0], pts[-1]])
            s = np.array([0, d[-1]])
        import shapely
        poly = shapely.Polygon(a[2], a[3])
        u = q[-1] - q[0] if len(q) < 3 else q[1] - q[0]
        u = u / max(np.hypot(*u), 1e-9)
        left = shapely.contains_xy(poly, q[0][0] + u[1] * 0.12, q[0][1] - u[0] * 0.12)
        h = M.smooth(curb_step(self.m.r, q, -1 if left else 1), 2.0)
        kind = np.where(h >= 0.065, 2, np.where(h >= 0.035, 1, 0)) if hard else np.zeros(len(h), int)
        kind = steady(kind, 4)
        if b is None and kind.any():                        # the grown edge of a lawn has the step of a curb: the photo decides
            said = np.array([self.curbs(*x) for x in q])
            kind = np.where(said == 'yes', kind, np.where((said == 'no') | (kind == 1), 0, kind))
            kind = steady(kind, 8) if len(kind) > 8 else kind * (said == 'yes')
        soft = 'ragged' if B is None else 'flush'
        out = []
        cuts = [0] + [i for i in range(1, len(kind)) if kind[i] != kind[i - 1]] + [len(kind)]
        # the kind changes at a point of the ring, so an edge is always a part of it
        at = [0] + [int(np.argmin(np.abs(d - (s[i - 1] + s[i]) / 2))) for i in cuts[1:-1]] + [len(pts) - 1]
        for (i, j), (u0, u1) in zip(zip(cuts, cuts[1:]), zip(at, at[1:])):
            if u1 <= u0:
                continue
            k = kind[i]
            out.append(dict(base, kind=('curb', 'curb_low')[2 - k] if k else soft,
                            h=round(float(np.clip(np.median(h[i:j]) * 1.25, 0.09, 0.18)), 2) if k == 2 else 0.03 if k else 0.0, pts=P[u0:u1 + 1]))
        return out

    def curbs(self, x, z):
        """What the nearest photo within CURB_SEEN metres says about a curb: 'yes', 'no' or None."""
        import shapely
        if not hasattr(self, 'shoulders'):
            roads = {r['id']: shapely.LineString(r['pts']) for r in self.m.town['roads']}
            rows = [(roads[i].interpolate((r['s0'] + r['s1']) / 2), r['road']['shoulder']) for i, rs in sorted(self.photos.rows.items()) if i in roads for r in rs.values() if r['road'].get('shoulder')]
            with open(os.path.join(DETAIL, 'roads_hand.json'), encoding='utf-8') as f:
                rows += [(shapely.Point(p), 'curb') for p in json.load(f)['curbs']]
            self.shoulders = shapely.STRtree([p for p, _ in rows]), [s for _, s in rows]
        k = self.shoulders[0].query_nearest(shapely.Point(x, z), max_distance=CURB_SEEN)
        return ('yes' if any(self.shoulders[1][i] == 'curb' for i in k) else 'no') if len(k) else None

    # ---- all together
    def write(self, things):
        import shapely
        attr, self.surf, self.names = {}, {}, {}
        count = collections.Counter()
        for n, (t, k, e, hs) in enumerate(self.pieces):
            if k not in attr:
                attr[k] = self.attributes(k)
                self.surf[k] = attr[k]['surface']
            c = count[t, k]
            count[t, k] += 1
            self.names[n] = attr[k]['id'] + (f'.{c}' if c else '')
        edges = self.edges()
        quality = self.quality()
        os.makedirs(OUT, exist_ok=True)
        total = collections.Counter()
        for t in self.tiles:
            areas = []
            for n, (u, k, e, hs) in enumerate(self.pieces):
                if u == t:
                    a = dict(attr[k])
                    a['id'] = self.names[n]
                    areas.append(dict(a, ring=[list(p) for p in e], holes=[[list(p) for p in h] for h in hs]))
            path = os.path.join(OUT, f'{t[0]}_{t[1]}.json')
            if os.path.exists(path):                                # the yards drawn by hand stay
                with open(path, encoding='utf-8') as f:
                    areas += [a for a in json.load(f)['areas'] if a['id'].startswith('yard:')]
            if not areas:
                if os.path.exists(path):
                    os.remove(path)
                continue
            doc = dict(tile=list(t), areas=areas, edges=edges.get(t, []), marks=things.marks.get(t, []), things=things.things.get(t, []), quality=quality.get(t, []))
            if bad := schema.errors(json.loads(json.dumps(doc)), schema.ROADS):
                raise SystemExit(f'{path}:\n' + '\n'.join(bad[:20]))
            with open(path, 'w', encoding='utf-8') as f:
                row = lambda v: json.dumps(v, ensure_ascii=False, separators=(',', ':'))
                f.write('{"tile":' + row(doc['tile']) + ''.join(f',\n"{q}":[\n' + ',\n'.join(map(row, doc[q])) + '\n]' for q in ('areas', 'edges', 'marks', 'things', 'quality')) + '}\n')
            for q in ('areas', 'edges', 'marks', 'things'):
                total[q] += len(doc[q])
            total['files'] += 1
        return total

    def quality(self):
        """{tile: rows}: each 25 m of a road and each junction, with what is known about it."""
        out = collections.defaultdict(list)
        tile = lambda p: (int((p[0] - R.X0) // R.SIDE), int((p[1] - R.Z0) // R.SIDE))
        want = set(self.tiles)
        for s in self.src:
            if s.kind == 'junction':
                j = s.data['junction']
                t = tile(j['at'])
                if t in want:
                    photo = any(self.photos.of(a.link.road['id'], *self.road_run(a.link, *((0, a.cut + 5) if a.end == 0 else (length(a.link.pts) - a.cut - 5, None)))) for a in j['arms'])
                    ok = j.get('evidence', 0) > 0.35 and j.get('known', 0) > 0.5
                    top = min(j['arms'], key=lambda a: (list(M.RULE).index(a.link.cls), a.link.n), default=None)
                    out[t].append(dict(id=s.data['id'], at=[round(v, 2) for v in j['at']], measured=bool(ok), photo=photo, **(dict(road=top.link.road['id'], wear=max(1, self.wear(top.link, 0, 1e9))) if top else {}), **({} if ok else {'why': 'trees hide the ground' if j.get('known', 0) <= 0.5 else 'the ground beside looks like the road'})))
            if s.kind != 'carriage':
                continue
            l, s0, s1 = s.data['link'], s.data['s0'], s.data['s1']
            m, a, b, turned = self.m.of[l.n]
            r0, r1 = self.road_run(l, s0, s1)
            for k in range(int(r0 // SEG), int((r1 - 0.01) // SEG) + 1):
                u0, u1 = max(r0, k * SEG), min(r1, (k + 1) * SEG)
                if u1 - u0 < 2:
                    continue
                v0, v1 = s0 + u0 - r0, s0 + u1 - r0
                lo, hi = (b - v1, b - v0) if turned else (a + v0, a + v1)
                q = (m.t >= lo) & (m.t <= hi)
                con = [np.nan_to_num(m.con[e][q], nan=0).mean() if q.any() else 0 for e in 'lr']
                mid = m.c[q][len(m.c[q]) // 2] if q.any() else m.c[0]
                t = tile(mid)
                if t not in want:
                    continue
                ok = min(con) > M.UNSEEN
                row = dict(road=l.road['id'], s0=round(u0, 2), s1=round(u1, 2), measured=bool(ok), photo=False)
                if not ok:
                    row['why'] = 'one edge by rule' if max(con) > M.UNSEEN else 'both edges by rule'
                for r in self.photos.of(l.road['id'], u0, u1)[:1]:
                    row['photo'] = True
                    row['photos'] = [p['file'] for p in r.get('photos', [])][:4]
                    row.update({f: r['road'][f] for f in ('surface', 'wear', 'potholes', 'ruts', 'puddles', 'shoulder', 'loose_stone') if r['road'].get(f) is not None})
                if self.surf_of(l, s0, s1) not in LOOSE:    # beside the asphalt: one word for each side, better than the one of the photo
                    said, kind = row.get('shoulder'), V.bare_kind(self.photos, l)
                    two = V.verges(V.green(self.m, l, v0, v1), said, kind, V.highway(self.photos, l))
                    if all(two):
                        row['verges'] = two
                        if said != 'curb':
                            row['shoulder'] = two[0] if two[0] == two[1] else 'grass'
                out[t].append(row)
        return out

    def surf_of(self, l, s0, s1):
        return surface_of(l, *self.look(l, s0, s1), self.photos.surface(l.road['id'], *self.road_run(l, s0, s1)))[0]


def turn(ring):
    """Twice the area; its sign is the way round."""
    return sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(ring, ring[1:] + ring[:1]))


def loops(ring):
    """A ring that comes to one point twice, cut there into simple rings."""
    out, run, at = [], [], {}
    for p in ring:
        if p in at:
            k = at[p]
            out.append(run[k:])
            for q in run[k:]:
                at.pop(q, None)
            run = run[:k]
        at[p] = len(run)
        run.append(p)
    return out + [run]


def orient(ring, outer):
    """In place: an outline runs one way round, a hole the other way, so neighbours use a common edge in opposite directions."""
    if (turn(ring) > 0) != outer:
        ring.reverse()
    return ring


def joined(segs):
    """Directed segments -> the longest lines [[point...]]."""
    nxt, prev = collections.defaultdict(list), collections.Counter()
    for a, b in segs:
        nxt[a].append(b)
        prev[b] += 1
    out = []
    starts = [a for a in sorted(nxt) if prev[a] != 1 or len(nxt[a]) != 1] + sorted(nxt)
    for a in starts:
        while nxt[a]:
            line = [a]
            while nxt[line[-1]]:
                p = line[-1]
                line.append(nxt[p].pop())
                if prev[line[-1]] != 1 or len(nxt[line[-1]]) != 1:
                    break
            out.append(line)
    return out


def steady(kind, least):
    """Runs shorter than `least` take the kind of their longer neighbour."""
    kind = kind.copy()
    while True:
        cuts = [0] + [i for i in range(1, len(kind)) if kind[i] != kind[i - 1]] + [len(kind)]
        r = [(b - a, a, b) for a, b in zip(cuts, cuts[1:])]
        if len(r) < 2 or min(r)[0] >= least:
            return kind
        n, a, b = min(r)
        k = r.index((n, a, b))
        near = [r[q] for q in (k - 1, k + 1) if 0 <= q < len(r)]
        kind[a:b] = kind[max(near)[1]]


def grounds(m, src, tiles, photos):
    """The hard places beside the carriageways: sidewalks and parking places as more sources."""
    import shapely
    from shapely import STRtree
    r, out = m.r, []
    roads = STRtree(m.hard)
    looks = [surface_of(l, *Writer.look_of(m, l, a, b), photos.surface(l.road['id'], 0, 1e9))[0] for _, l, a, b in m.bodies]
    paved = {k for k, s in enumerate(looks) if s not in LOOSE} | set(range(len(m.bodies), len(m.hard)))
    for t, parts in zip(tiles, spread(m.paved, [(t,) for t in tiles])):
        box = shapely.box(*tile_box(t))
        parts += [q for g in m.strips for q in shapely.get_parts(g.intersection(box)) if q.geom_type == 'Polygon' and q.area > 1]
        if not parts:
            continue
        g = shapely.unary_union([p.buffer(0.02) for p in parts])
        g = g.buffer(0.5, quad_segs=2).buffer(-0.52, quad_segs=2)
        near = [m.hard[k] for k in roads.query(g)] + [m.ways[k][0] for k in (m.wtree.query(g) if m.ways else [])]
        g = m.beside(minus(g, shapely.unary_union(near)) if near else g, gap=0.5)
        if g is None:
            continue
        for p in shapely.get_parts(shapely.simplify(g.intersection(box), 0.06)):
            if p.geom_type != 'Polygon' or p.area < 4:
                continue
            x0, z0, x1, z1 = p.bounds
            q = np.random.default_rng(int(p.area)).uniform((x0, z0), (x1, z1), (600, 2))
            q = q[shapely.contains_xy(p, q)]
            if len(q) < 5:
                continue
            it = r.sample('inten', q[:, 0], q[:, 1]).astype(float)
            it = float(np.median(it[it > 0])) if (it > 0).any() else 130.0
            hard = shapely.unary_union([m.hard[k] for k in roads.query(p.buffer(1))]) if len(roads.query(p.buffer(1))) else None
            line = p.exterior.intersection(hard.buffer(0.15)) if hard is not None else None
            touch = line.length if line is not None else 0
            wide = 2 * p.area / p.length
            step = 0.0
            if touch > 2:
                c = [np.array(g.coords) for g in shapely.get_parts(shapely.line_merge(line) if line.geom_type == 'MultiLineString' else line) if g.geom_type == 'LineString' and g.length > 2]
                v = []
                for a in c:
                    ln = shapely.LineString(a)
                    s = np.array([ln.interpolate(d).coords[0] for d in np.arange(0.5, ln.length, 1.0)])
                    if len(s) > 1:
                        u = s[1] - s[0]
                        u /= max(np.hypot(*u), 1e-9)
                        inner = shapely.contains_xy(p, s[0][0] + u[1] * 0.2, s[0][1] - u[0] * 0.2)
                        v += list(curb_step(r, s, 1 if inner else -1))
                step = float(np.median(v)) if v else 0.0
            c = p.representative_point()
            name = f'{c.x:.0f}_{c.y:.0f}'
            ways = [m.ways[k][0] for k in m.wtree.query(p.buffer(0.3))] if m.ways else []
            if ways and wide < 1.7 and p.exterior.intersection(shapely.unary_union(ways).buffer(0.3)).length > 0.3 * p.length:
                continue                                    # the rim of a foot way that is there already
            if it < 100:
                if wide < 1.2:
                    continue                                # the ragged edge of the asphalt
                out.append(Source('parking' if wide > 3.2 else 'sidewalk', p, 0, id=('pk:' if wide > 3.2 else 'sw:') + name, surface='asphalt'))
            elif touch < 0.2 * p.length and not ways:       # a yard that only meets the road at its gate
                continue
            elif touch > 0.25 * p.length and step < 0.045:  # flush, light and beside the asphalt: the gravel shoulder
                continue
            else:
                # beside a road of gravel, or without a curb, a bare strip is a verge that cars and feet keep free
                near = [k for k in roads.query(p.buffer(5)) if k < len(m.bodies)]
                if near and max(near, key=lambda k: m.hard[k].buffer(4).intersection(p).area) not in paved or not (step >= 0.045 or wide > 2.5 or touch < 2):
                    continue
                out.append(Source('sidewalk', p, 0, id='sw:' + name, surface='paver'))
    return src + out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tiles')
    ap.add_argument('--fresh', action='store_true')
    a = ap.parse_args()
    t0 = time.time()
    say = lambda s: print(f'{time.time() - t0:6.0f} s  {s}', flush=True)
    m = Map([tuple(map(int, t.split(','))) for t in a.tiles.split(';')] if a.tiles else None, a.fresh, say)
    m.everything()
    photos = Photos()
    recut(m, photos)
    src = grounds(m, sources(m, photos), m.tiles, photos)
    src += loose_bays(m, src, photos)
    src = one_floor(m, src, photos)
    for q in src:                                          # foot ways and parking places keep off the houses as the carriages do
        if q.kind in ('path', 'sidewalk', 'parking', 'apron') and not q.level:
            q.geom = m.clear(q.geom, every=True)
    # a foot way or a slipway ends at the water: the map draws some on into it
    import shapely
    wet = shapely.STRtree([shapely.Polygon(max(w['rings'], key=len)).buffer(0) for w in m.town['water']])
    for q in src:
        if q.kind in ('path', 'carriage') and not q.level and q.geom is not None:
            pond = shapely.unary_union([wet.geometries[k] for k in wet.query(q.geom)])
            if q.geom.intersection(pond).area > 3:
                left = q.geom.difference(pond.buffer(0.3))
                q.geom = max(shapely.get_parts(left), key=lambda g: g.area, default=None)
    with open(os.path.join(DETAIL, 'roads_hand.json'), encoding='utf-8') as f:
        hand = json.load(f)
    works = hand['no_ground']                               # bare earth of the road works of 2016-2018, a pond: no sidewalk, no parking place
    works = shapely.union_all([shapely.MultiPoint(works).buffer(2), *m.town['works']])
    src = [q for q in src if q.geom is not None and not (q.data['id'][:3] in ('sw:', 'pk:') and q.geom.intersects(works))]
    seen = shapely.MultiPoint(hand['sidewalks'])            # of the bare strips beside the streets one in eight was a sidewalk in the photos of 2011
    src = [q for q in src if q.data['id'][:3] != 'sw:' or q.geom.distance(seen) < 0.5]
    soil = shapely.STRtree([g for g, l, a, b in m.bodies])
    def stands(g):                                          # an island of setts with a curb is not built on an earth road
        near = [m.bodies[k] for k in soil.query(g, 'dwithin', distance=6)]
        return not near or any(surface_of(l, *Writer.look_of(m, l, a, b), photos.surface(l.road['id'], *Writer.road_run(l, a, b)))[0] not in LOOSE for _, l, a, b in near)
    src = [q for q in src if q.kind != 'island' or q.data['surface'] != 'sett' or stands(q.geom)]
    say(f'{len(src)} outlines')
    faces = partition(m, src, m.tiles)
    say(f'{len(faces)} areas')
    w = Writer(m, src, faces, photos, m.tiles)
    things = T.Things(m, w, photos)
    say(f'{sum(map(len, things.things.values()))} things')
    total = w.write(things)
    say(', '.join(f'{v} {k}' for k, v in total.items()) + f' -> {OUT}')


if __name__ == '__main__':
    main()
