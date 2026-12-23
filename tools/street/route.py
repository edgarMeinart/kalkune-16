#!/usr/bin/env python3
"""Divides the territory into blocks of work, `data/detail/blocks.json`, and plans the photos of one block.

    uv run --no-project --with shapely --with jsonschema --with numpy python tools/street/route.py             writes blocks.json
    uv run --no-project --with shapely --with jsonschema --with numpy python tools/street/route.py --views z1-h01
                                                             writes <workspace>/.street/plan/z1-h01.json for capture.js

The zones stand in the order of the owner. In a zone the house blocks (at most HOUSES enterable houses, whole tiles
where possible) come first, then the field blocks (the land without houses, tile by tile). `status`, `pr` and `cost`
of the blocks that stay equal survive a new run.
"""
import argparse, collections, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'blender')]
from geo import Frame, GridIndex, bbox, inside, ring_dist, seg_dist, segs_cross  # noqa: E402
import kv_site as KV  # noqa: E402  the buildings of the quarter
import schema  # noqa: E402

BLOCKS = os.path.join(ROOT, 'data', 'detail', 'blocks.json')
PLANS = os.path.join(os.path.dirname(ROOT), '.street', 'plan')
SPINE = 1298791183                          # Kalkūnes iela: zone 1 goes along it
SANDS = (1090, -470, 1290, -250)           # the sands too (AGENTS.md 2q)
LAKE = (1650, -20, 2300, 455)               # the lake and its dachas are made by hand (AGENTS.md 2o)
ZONES = ['Kalkūni', 'Nīderkūni', 'Lower Kalkūni', 'Randene and Muitas', 'Grīva', 'north']
ENTER = {'house': 'house', 'apartments': 'flats', 'public': 'public', 'retail': 'public', 'church': 'public', 'industrial': 'industrial'}
HOUSES, ROAD_FAR, FIELD_MIN, FIELD_TILES = 25, 45.0, 2500.0, 4
STEP = 25.0                                 # a road segment, and the distance of two points of view


def load(path):
    return json.load(open(os.path.join(ROOT, path), encoding='utf-8'))


class Town:
    def __init__(self):
        t = load('data/town/town.json')
        self.t, self.houses, self.addr = t, t['buildings'], t['addresses']
        self.site, self.fence, self.tiles = t['site'], t['polygon'], t['tiles']
        self.roads = {r['id']: r for r in t['roads']}
        self.near_road = GridIndex(100)
        for r in t['roads']:
            if r['cls'] != 'path':
                self.near_road.add(r, bbox(r['pts']))

    def place(self, b):
        return self.addr[b['addr']]['place'] if b['addr'] is not None else None

    def street(self, b):
        return self.addr[b['addr']]['street'] if b['addr'] is not None else None

    def tile(self, x, z):
        return int((x - self.tiles['x0']) // 256), int((z - self.tiles['z0']) // 256)

    def road_of(self, b, far=60.0):
        """(distance from the outline to the axis, road) of the street of the address, else of the nearest road; None: no road."""
        x0, z0, x1, z1 = bbox(b['pts'])
        near = []
        for r in self.near_road.near(x0 - far, z0 - far, x1 + far, z1 + far):
            d = min(min(ring_dist(r['pts'], x, z, False) for x, z in b['pts']), min(ring_dist(b['pts'], x, z) for x, z in r['pts']))
            near.append((d, r['id'], r))
        near.sort(key=lambda v: v[:2])
        if not near:
            return None
        own = [v for v in near if v[2]['name'] and v[2]['name'] == self.street(b) and v[0] <= far]
        d, _, r = (own or near)[0]
        return d, r


def along(pts, x, z):
    """(arc length, distance) of the point of the polyline nearest to (x, z)."""
    best, s = (math.inf, 0.0), 0.0
    for a, b in zip(pts, pts[1:]):
        ln = math.dist(a, b)
        d, t = seg_dist(x, z, *a, *b)
        best = min(best, (d, s + t * ln))
        s += ln
    return best[1], best[0]


def at(pts, s):
    """The point of the polyline at the arc length s, and the unit direction there."""
    s = max(0.0, s)
    for a, b in zip(pts, pts[1:]):
        ln = math.dist(a, b)
        if ln > 0 and (s <= ln or b is pts[-1]):
            t = min(1.0, s / ln)
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), ((b[0] - a[0]) / ln, (b[1] - a[1]) / ln)
        s -= ln
    return tuple(pts[-1]), (1.0, 0.0)


def length(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def street_side(b, road):
    """The facade that faces the road: (outward normal, length of that facade, depth of the house, its centre)."""
    cx, cz, ang, lo, sh = b['rect']
    s, _ = along(road['pts'], cx, cz)
    (px, pz), _ = at(road['pts'], s)
    ax, az = math.cos(ang), math.sin(ang)
    sides = [((ax, az), sh, lo), ((-ax, -az), sh, lo), ((-az, ax), lo, sh), ((az, -ax), lo, sh)]
    n, ln, depth = max(sides, key=lambda v: v[0][0] * (px - cx) + v[0][1] * (pz - cz))
    return n, ln, depth, (cx + n[0] * depth / 2, cz + n[1] * depth / 2)


def zone_of(town, b, known):
    """1..6 in the order of the owner, or None. `known`: GridIndex of the centres of houses with a place."""
    x, z = b['rect'][:2]
    place, street = town.place(b), town.street(b)
    if place is None:
        near = [((x - p[0]) ** 2 + (z - p[1]) ** 2, q) for p, q in known.near(x - 150, z - 150, x + 150, z + 150)]
        place = min(near)[1] if near else None
    if place in ('Kalkūni', None, 'Kalkūnes pagasts') and (street == 'Ķieģeļu iela' or (420 <= x <= 1200 and -620 <= z <= 0)):
        return 3
    if place == 'Kalkūni' or (place in (None, 'Kalkūnes pagasts') and -300 <= x <= 800 and -600 <= z <= 700):
        return 1
    if -1250 <= x <= -250 and -1000 <= z <= -150 and place != 'Randene':
        return 2
    if place in ('Randene', 'Muitas'):
        return 4
    if x < -3000:
        return 6
    return 5 if place == 'Daugavpils' else None


def chain(cells, start):
    """The tiles as a walk: always on to the nearest tile that is left."""
    left, out, here = set(cells), [], start
    while left:
        here = min(left, key=lambda c: (math.dist(c, here), c))
        left.discard(here)
        out.append(here)
    return out


def fields_of(town):
    """{tile: [(shapely polygon)]}: the land inside the fence that no house, road, railway, water or wood takes."""
    from shapely.geometry import LineString, Polygon, box
    from shapely.strtree import STRtree
    solid = [box(*town.site), box(*LAKE), box(*SANDS)]
    ring = lambda r: Polygon(r).buffer(0)
    solid += [ring(h['p']) for h in ({'p': [(p[k] / 10, p[k + 1] / 10) for k in range(0, len(p), 2)]}
                                     for p in (h['p'] for h in load('web/public/town_meta.json')['houses'])) if len(h['p']) > 2]
    solid += [ring(KV.corners(p)) for p in KV.PADS + KV.CLEAR]
    solid[3:] = [p.buffer(20 if p.area > 40 else 8, join_style='mitre') for p in solid[3:]]
    solid.append(ring(KV.COURT).buffer(4))
    t = town.t
    solid += [LineString(r['pts']).buffer(r['width'] / 2 + 1.5) for r in t['roads']]
    solid += [LineString(r['pts']).buffer(r['width'] / 2 + 3) for r in t['rails']]
    solid += [LineString(r['pts']).buffer(r['width'] / 2 + 1) for r in t['streams']]
    solid += [ring(r).buffer(1) for w in t['water'] + t['forest'] for r in w['rings']]
    tree, fence, out = STRtree(solid), Polygon(town.fence).buffer(-6), {}
    for i, j in town.tiles['built']:
        x0, z0 = town.tiles['x0'] + 256 * i, town.tiles['z0'] + 256 * j
        land = box(x0, z0, x0 + 256, z0 + 256).intersection(fence)
        for k in tree.query(land):
            land = land.difference(solid[k])
        land = land.buffer(-5).buffer(5).simplify(0.5)          # no strips narrower than 10 m
        parts = [p for p in getattr(land, 'geoms', [land]) if p.area >= FIELD_MIN]
        if parts:
            out[i, j] = parts
    return out


def round_ring(r):
    return [[round(x, 1), round(z, 1)] for x, z in list(r.coords)[:-1]]


def build(town):
    known = GridIndex(100)
    for b in town.houses:
        if b['addr'] is not None:
            x, z = b['rect'][:2]
            known.add(((x, z), town.place(b)), (x, z, x, z))
    rest, per_zone, centres = collections.defaultdict(list), collections.defaultdict(dict), GridIndex(256)
    x0, z0, x1, z1 = town.site
    for b in town.houses:
        x, z = b['rect'][:2]
        if b['type'] not in ENTER or not inside(town.fence, x, z) or (x0 <= x <= x1 and z0 <= z <= z1):
            continue
        if b['id'] in KV.REMOVED:          # a hand-made model stands there (AGENTS.md sections 2p, 2r): never a second house
            rest['a model of its own'].append(b['id'])
            continue
        n = zone_of(town, b, known)
        road = town.road_of(b)
        if n:
            centres.add(((x, z), n), (x, z, x, z))
        if town.place(b) == 'Mičurinietis' or (LAKE[0] <= x <= LAKE[2] and LAKE[1] <= z <= LAKE[3]):
            rest['dacha village (AGENTS.md 2o)'].append(b['id'])
        elif not road or road[0] > ROAD_FAR:
            rest['no road within 45 m'].append(b['id'])
        elif not n:
            rest['outside the 6 zones'].append(b['id'])
        else:
            per_zone[n].setdefault(town.tile(x, z), []).append((b, road[1]))
    fields = collections.defaultdict(dict)
    for (i, j), parts in fields_of(town).items():
        cx, cz = town.tiles['x0'] + 256 * i + 128, town.tiles['z0'] + 256 * j + 128
        near = [(math.dist(p, (cx, cz)), n) for p, n in centres.near(cx - 5000, cz - 5000, cx + 5000, cz + 5000)]
        fields[min(near)[1]][i, j] = parts
    spine = town.roads[SPINE]['pts']
    blocks, zones, here = [], [], town.tile(0, 0)
    for n, name in enumerate(ZONES, 1):
        tiles = per_zone[n]
        if n == 1:                                              # from the site outward along Kalkūnes iela
            mid = along(spine, 32, 5)[0]
            order = sorted(tiles, key=lambda c: abs(along(spine, *town_centre(tiles[c]))[0] - mid) + along(spine, *town_centre(tiles[c]))[1])
        else:
            order = chain(tiles, here)
        here = order[-1]
        groups = []
        for c in order:
            rows = sorted(tiles[c], key=lambda v: (v[1]['name'] or '~', v[1]['id'], along(v[1]['pts'], *v[0]['rect'][:2])[0]))
            ids = [b['id'] for b, _ in rows]
            if groups and len(groups[-1][1]) + len(ids) <= HOUSES and any(max(abs(c[0] - o[0]), abs(c[1] - o[1])) <= 1 for o in groups[-1][0]):
                groups[-1][0].append(c)
                groups[-1][1].extend(ids)
                continue
            parts = math.ceil(len(ids) / HOUSES)
            for k in range(parts):
                groups.append(([c], ids[k * len(ids) // parts:(k + 1) * len(ids) // parts]))
        blocks += [dict(id=f'z{n}-h{k:02}', zone=n, kind='houses', tiles=cs, houses=ids, fields=[]) for k, (cs, ids) in enumerate(groups, 1)]
        land = chain(fields[n], order[0])
        for k in range(0, len(land), FIELD_TILES):
            cs = land[k:k + FIELD_TILES]
            blocks.append(dict(id=f'z{n}-f{k // FIELD_TILES + 1:02}', zone=n, kind='fields', tiles=cs, houses=[], fields=[
                dict(tile=c, area=round(p.area), ring=round_ring(p.exterior), holes=[round_ring(h) for h in p.interiors if len(h.coords) > 3])
                for c in cs for p in fields[n][c]]))
        area = [p.area for c in land for p in fields[n][c]]
        zones.append(dict(n=n, name=name, houses=sum(len(v) for v in tiles.values()),
                          flats=sum(b['type'] == 'apartments' for v in tiles.values() for b, _ in v),
                          blocks=sum(b['zone'] == n for b in blocks), fields=len(area), field_ha=round(sum(area) / 1e4, 1)))
    return dict(zones=zones, blocks=blocks, rest=rest)


def town_centre(rows):
    return sum(b['rect'][0] for b, _ in rows) / len(rows), sum(b['rect'][1] for b, _ in rows) / len(rows)


def bearing(frame, a, b):
    """The compass bearing (degrees) from the game point a to b."""
    (la, lo), (lb, mo) = frame.game_to_wgs(*a), frame.game_to_wgs(*b)
    return math.degrees(math.atan2((mo - lo) * math.cos(math.radians(la)), lb - la)) % 360


def segments_of(town, block):
    """The 25 m road segments beside the houses of the block: [(road, k)], in walking order."""
    cells = collections.defaultdict(set)
    for bid in block['houses']:
        b = town.houses[bid]
        hit = town.road_of(b)
        _, ln, _, front = street_side(b, hit[1])
        s = along(hit[1]['pts'], *front)[0]
        last = math.ceil(length(hit[1]['pts']) / STEP) - 1
        for k in range(int((s - ln / 2 - 5) // STEP), int((s + ln / 2 + 5) // STEP) + 1):
            if 0 <= k <= last:
                cells[hit[1]['id']].add(k)
    return [(town.roads[r], k) for r in cells for k in sorted(cells[r])]


def round_views(town, block, have, here, most=5, apart=32.0, far=48.0):
    """The walk round each house: from all streets, lanes and tracks near it the points that see another side of it and of its
    yard, at least `apart` degrees from each other, with no building between. `have` = {bid: points that are planned}."""
    out = []
    walls = [b for b in town.houses if b['area'] > 20]
    for bid in block['houses']:
        b = town.houses[bid]
        cx, cz = b['rect'][:2]
        size = max(b['rect'][3:5])
        turn_ = lambda p: math.degrees(math.atan2(p[1] - cz, p[0] - cx))
        gap = lambda p, q: abs((turn_(p) - turn_(q) + 180) % 360 - 180)
        points = []
        reach = far + size / 2
        for r in town.near_road.near(cx - reach, cz - reach, cx + reach, cz + reach):
            for k in range(int(length(r['pts']) // 5) + 1):
                p, _ = at(r['pts'], k * 5.0)
                d = ring_dist(b['pts'], *p)
                if 5 < d < far:
                    points.append((d, p))
        near = [w for w in walls if w is not b and math.dist(w['rect'][:2], (cx, cz)) < reach + 30]
        clear = lambda p: any(not any(segs_cross(p, q, c, d) for w in near for c, d in zip(w['pts'], w['pts'][1:] + w['pts'][:1]))
                              for q in ((cx, cz), *[((c[0] + d[0]) / 2, (c[1] + d[1]) / 2) for c, d in zip(b['pts'], b['pts'][1:] + b['pts'][:1])]))
        seen = list(have.get(bid, []))
        for d, p in sorted(points):
            if len(seen) >= most:
                break
            if all(gap(p, q) >= apart for q in seen) and clear(p):
                out.append(dict(name=f'{bid}_w{len(seen)}', bid=bid, at=here(p), look=here((cx, cz)), pitch=3, wide=round(size + 14, 1)))      # wider: the yard too
                seen.append(p)
    return out


def views(town, block):
    """The photos that the block needs. Points are WGS-84; `look` is the target, so capture.js can correct the bearing."""
    frame, out = Frame(), []
    here = lambda p: [round(v, 7) for v in frame.game_to_wgs(*p)]
    for bid in block['houses']:
        b = town.houses[bid]
        d, road = town.road_of(b)
        n, ln, depth, front = street_side(b, road)
        s = along(road['pts'], *front)[0]
        big = ENTER[b['type']] != 'house'
        if math.dist(at(road['pts'], s)[0], front) < 6:         # the wall would fill the photo: from beside the house
            s += (ln / 2 + 6) * (1 if s + ln / 2 + 6 <= length(road['pts']) else -1)
        spots = [(road, s)]
        if big:                                                 # a long front: also from both ends
            spots += [(road, s - ln / 2 - 12), (road, s + ln / 2 + 12)]
        else:                                                   # a corner house: also from the other street
            cx, cz = b['rect'][:2]
            for r in town.near_road.near(cx - 40, cz - 40, cx + 40, cz + 40):
                s2, d2 = along(r['pts'], cx, cz)
                p2, dir2 = at(r['pts'], s2)
                if r['id'] != road['id'] and r['cls'] in ('main', 'street') and d2 < 30 and abs(dir2[0] * n[0] + dir2[1] * n[1]) > 0.7:
                    spots.append((r, s2))
                    break
        seen = []
        for k, (r, q) in enumerate(spots):
            p, _ = at(r['pts'], q)
            if any(math.dist(p, o) < 8 for o in seen):
                continue
            seen.append(p)
            look = front if k == 0 else b['rect'][:2]
            wide = ln if k == 0 and not big else max(ln, depth)
            out.append(dict(name=f'{bid}_{k}', bid=bid, at=here(p), look=here(look), pitch=5 if not big else 10, wide=round(wide, 1)))
    out += round_views(town, block, {v['bid']: [frame.wgs_to_game(*w['at']) for w in out if w['bid'] == v['bid']] for v in out if 'bid' in v}, here)
    for n, area in enumerate(block['fields']):                  # the land from the nearest road, when there is one beside it
        near = []
        for x, z in area['ring']:
            for r in town.near_road.near(x - 25, z - 25, x + 25, z + 25):
                s, d = along(r['pts'], x, z)
                near.append((d, s, r['id'], (x, z)))
        if near and min(near)[0] < 25:
            _, s, rid, edge = min(near)
            p, _ = at(town.roads[rid]['pts'], s)
            mid = tuple(sum(q[i] for q in area['ring']) / len(area['ring']) for i in (0, 1))
            reach = max(1.0, math.dist(p, mid))
            look = tuple(p[i] + (mid[i] - p[i]) / reach * 25 for i in (0, 1))
            out.append(dict(name=f'f{block["id"]}_{n}', field=n, at=here(p), look=here(look), pitch=0, fov=60))
    for r, k in segments_of(town, block):
        ln = length(r['pts'])
        p, (dx, dz) = at(r['pts'], min(ln, (k + 0.5) * STEP))
        for way, sign in (('f', 1), ('b', -1)):
            q = (p[0] + dx * 20 * sign, p[1] + dz * 20 * sign)
            out.append(dict(name=f'r{r["id"]}_{k}{way}', road=r['id'], k=k, way=way, at=here(p), dir=round(bearing(frame, p, q), 1), pitch=-12, fov=65))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--views', metavar='BLOCK')
    a = ap.parse_args()
    town = Town()
    if a.views:
        block = next(b for b in load('data/detail/blocks.json')['blocks'] if b['id'] == a.views)
        os.makedirs(PLANS, exist_ok=True)
        out = os.path.join(PLANS, f'{a.views}.json')
        v = views(town, block)
        json.dump(v, open(out, 'w', encoding='utf-8'), indent=0)
        print(f'{len(v)} views ({sum("bid" in q for q in v)} of {len(block["houses"])} houses) -> {out}')
        return
    doc = build(town)
    old = {}
    if os.path.exists(BLOCKS):
        old = {(b['id'], tuple(b['houses']), sum(f['area'] for f in b['fields'])): b for b in load('data/detail/blocks.json')['blocks']}
    for b in doc['blocks']:
        was = old.get((b['id'], tuple(b['houses']), sum(f['area'] for f in b['fields'])), {})
        b.update(status=was.get('status', 'todo'), pr=was.get('pr'), cost=was.get('cost', 0))
    doc = json.loads(json.dumps(doc))
    if bad := schema.errors(doc, schema.BLOCKS):
        sys.exit('\n'.join(bad))
    lost = [k[0] for k, b in old.items() if b['status'] == 'done' and not any(n['id'] == k[0] and n['status'] == 'done' for n in doc['blocks'])]
    if lost:
        sys.exit(f'done blocks would change: {lost}')
    os.makedirs(os.path.dirname(BLOCKS), exist_ok=True)
    with open(BLOCKS, 'w', encoding='utf-8') as f:              # one block per line: a small diff when a status changes
        row = lambda v: json.dumps(v, ensure_ascii=False, separators=(',', ':'))
        f.write('{"zones":[\n' + ',\n'.join(map(row, doc['zones'])) + '\n],"blocks":[\n' + ',\n'.join(map(row, doc['blocks']))
                + '\n],"rest":' + row(doc['rest']) + '}\n')
    for z in doc['zones']:
        hb = sum(b['zone'] == z['n'] and b['kind'] == 'houses' for b in doc['blocks'])
        print(f'{z["n"]} {z["name"]:20} {z["houses"]:5} enterable ({z["flats"]} flats) in {hb:3} blocks; '
              f'{z["fields"]:4} fields, {z["field_ha"]:6} ha in {z["blocks"] - hb:3} blocks')
    print(f'{len(doc["blocks"])} blocks -> {BLOCKS}; left out: ' + ', '.join(f'{k}: {len(v)}' for k, v in doc['rest'].items()))


if __name__ == '__main__':
    main()
