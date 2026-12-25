#!/usr/bin/env python3
"""The blocks of the roads and the photos that they need.

    uv run --no-project --with shapely --with jsonschema --with numpy python tools/street/road_views.py --blocks   writes road_blocks.json
                                                                                        --count    the views for each zone, stored and to do
                                                                                        --views z1-r01   writes <workspace>/.street/plan/z1-r01.json for capture.js

A road block is a tile or some tiles side by side. Its views: every road each 25 m forward and back (the names of route.py, so a
stored photo counts), every junction from each arm toward its middle and from its middle in 4 directions, and a near view of
each place where the scan shows a plate that no photo named. A stored photo that LOOKS at the place (not only stands near it)
is taken again for free: only the gaps are planned.
"""
import argparse, collections, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import route, schema  # noqa: E402
from geo import Frame, GridIndex  # noqa: E402

STREET = os.path.join(os.path.dirname(ROOT), '.street')
ROADS = os.path.join(ROOT, 'data', 'detail', 'roads')
BLOCKS = os.path.join(ROOT, 'data', 'detail', 'road_blocks.json')
WIDE = 1365 / 768                                   # a photo is so much wider than high; `fov` is its vertical angle
METRES, TILES = 2600.0, 4                           # at most in one block
CLASSES = ('main', 'street', 'service', 'track')


def load(path, other=None):
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else other


def width_of(fov):
    """The horizontal angle of a photo from its vertical one, degrees."""
    return 2 * math.degrees(math.atan(math.tan(math.radians(fov / 2)) * WIDE))


class Photos:
    """The stored photos in the game frame, with what they look at."""

    def __init__(self, frame, views):
        self.frame, self.grid = frame, GridIndex(50)
        lat, lon = frame.game_to_wgs(0, 0)
        a, b = frame.wgs_to_game(lat, lon), frame.wgs_to_game(lat + 1e-3, lon)
        self.north = (b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)
        self.all = {}
        for name, v in views.items():
            if v.get('visible'):
                x, z = frame.wgs_to_game(*v['pos'])
                p = dict(v, name=name, x=x, z=z)
                self.all[name] = p
                self.grid.add(p, (x, z, x, z))

    def bearing(self, dx, dz):
        """The compass bearing of a direction of the game frame (x right, z down, so east is a quarter turn right of north)."""
        n = self.north
        return math.degrees(math.atan2(dx * -n[1] + dz * n[0], dx * n[0] + dz * n[1])) % 360

    def where(self, p, x, z):
        """(place across the photo 0..1000, distance) of a point; the place is outside 0..1000 when the photo does not show it."""
        dx, dz = x - p['x'], z - p['z']
        a = (self.bearing(dx, dz) - p['heading'] + 180) % 360 - 180
        half = width_of(p['fov']) / 2
        if abs(a) > 80:
            return (-9999 if a < 0 else 9999), math.hypot(dx, dz)
        return 500 + 500 * math.tan(math.radians(a)) / math.tan(math.radians(half)), math.hypot(dx, dz)

    def looks_at(self, x, z, near=2.0, far=40.0, edge=120):
        """The photos that show the point: [(distance, place across, photo)], the nearest first."""
        out = []
        for p in self.grid.near(x - far, z - far, x + far, z + far):
            u, d = self.where(p, x, z)
            if near <= d <= far and edge <= u <= 1000 - edge:
                out.append((d, u, p))
        return sorted(out, key=lambda v: (v[0], v[2]['name']))


def tile_docs():
    out = {}
    for f in sorted(os.listdir(ROADS)) if os.path.isdir(ROADS) else []:
        if f.endswith('.json'):
            out[tuple(map(int, f[:-5].split('_')))] = load(os.path.join(ROADS, f))
    return out


def segments(town):
    """{tile: [(road, k)]}: each 25 m of the roads, in the tile of its middle."""
    out = collections.defaultdict(list)
    for r in town.t['roads']:
        if r['cls'] not in CLASSES:
            continue
        ln = route.length(r['pts'])
        for k in range(max(1, math.ceil(ln / route.STEP - 0.2))):
            p, _ = route.at(r['pts'], min(ln, (k + 0.5) * route.STEP))
            out[town.tile(*p)].append((r, k))
    return out


def junctions(docs):
    """{tile: [(id, middle, [axis of an arm, from the middle outward])]}, each junction in the tile of its middle."""
    out = collections.defaultdict(list)
    for t, d in docs.items():
        spots = {q['id']: q['at'] for q in d['quality'] if q.get('id', '').startswith('jct:')}
        seen = set()
        for a in d['areas']:
            n = a['id'].split('.')[0]
            if n in spots and n not in seen and len(a.get('axes', [])) > 2:
                seen.add(n)
                at = spots[n]
                arms = [ax if math.dist(ax[0], at) < math.dist(ax[-1], at) else ax[::-1] for ax in a['axes']]
                out[t].append((n, at, [ax for ax in arms if math.dist(ax[-1], at) > 4]))
    return out


def blocks(town, docs):
    """The road blocks: tiles side by side with at most METRES of road, zone 1 first, from the site outward."""
    size = {t: len(s) * route.STEP for t, s in segments(town).items() if t in docs}
    centres = GridIndex(256)
    for b in load(route.BLOCKS)['blocks']:
        for bid in b['houses']:
            x, z = town.houses[bid]['rect'][:2]
            centres.add(((x, z), b['zone']), (x, z, x, z))
    zone = {}
    for i, j in size:
        c = town.tiles['x0'] + 256 * i + 128, town.tiles['z0'] + 256 * j + 128
        near = centres.near(c[0] - 700, c[1] - 700, c[0] + 700, c[1] + 700) or centres.near(c[0] - 5000, c[1] - 5000, c[0] + 5000, c[1] + 5000)
        zone[i, j] = min((math.dist(p, c), n) for p, n in near)[1]
    out, here = [], town.tile(0, 0)
    for n in range(1, len(route.ZONES) + 1):
        order = route.chain([t for t in size if zone[t] == n], here)
        groups = []
        for t in order:
            g = groups[-1] if groups else None
            if g and len(g) < TILES and sum(size[q] for q in g) + size[t] <= METRES and any(max(abs(t[0] - q[0]), abs(t[1] - q[1])) <= 1 for q in g):
                g.append(t)
            else:
                groups.append([t])
        if order:
            here = order[-1]
        out += [dict(id=f'z{n}-r{k:02}', zone=n, kind='roads', tiles=[list(t) for t in g], houses=[], fields=[], status='todo', pr=None, cost=0) for k, g in enumerate(groups, 1)]
    return out


def write_blocks(town, docs):
    old = {b['id']: b for b in load(BLOCKS, {'blocks': []})['blocks']}
    new = blocks(town, docs)
    for b in new:
        was = old.get(b['id'])
        if was and was['tiles'] == b['tiles']:
            b.update({k: was[k] for k in ('status', 'pr', 'cost')})
        elif was and was['status'] == 'done':
            raise SystemExit(f'a done block would change: {b["id"]}')
    if bad := schema.errors({'blocks': new}, schema.ROAD_BLOCKS):
        raise SystemExit('\n'.join(bad[:9]))
    with open(BLOCKS, 'w', encoding='utf-8') as f:          # one block for each line, as in blocks.json
        f.write('{"blocks":[\n' + ',\n'.join(json.dumps(b, separators=(',', ':')) for b in new) + '\n]}\n')
    return new


def views(town, tiles, photos, docs, spare, classes=CLASSES):
    """(views of the plan, how many are there already by kind)."""
    frame = photos.frame
    here = lambda p: [round(v, 7) for v in frame.game_to_wgs(*p)]
    out, have = [], collections.Counter()
    planned = []                                            # (x, z, bearing) of the views of this plan: no place is asked for twice
    tiles = [tuple(t) for t in tiles]
    segs, spots = segments(town), junctions({t: docs[t] for t in tiles if t in docs})
    seen = photos.all

    def add(kind, v, at, bear):
        planned.append((*at, bear))
        out.append(dict(v, at=here(at), kind=kind))
    for t in tiles:
        for r, k in segs.get(t, []):
            if r['cls'] not in classes:
                continue
            ln = route.length(r['pts'])
            p, (dx, dz) = route.at(r['pts'], min(ln, (k + 0.5) * route.STEP))
            for way, sign in (('f', 1), ('b', -1)):
                name = f'r{r["id"]}_{k}{way}'
                if name in seen:
                    have['segment'] += 1
                    planned.append((*p, photos.bearing(dx * sign, dz * sign)))
                    continue
                b = photos.bearing(dx * sign, dz * sign)
                add('segment', dict(name=name, road=r['id'], k=k, way=way, dir=round(b, 1), pitch=-12, fov=65), p, b)
    turn = lambda a, b: abs((a - b + 180) % 360 - 180)
    for t in tiles:
        for jid, at, arms in spots.get(t, []):
            name = 'j' + jid[4:]
            for n, ax in enumerate(arms):                   # from each arm, 12 to 18 m before the middle or at the end of the arm
                s = min(route.length(ax), 18.0)
                p, _ = route.at(ax, s)
                look = photos.bearing(at[0] - p[0], at[1] - p[1])
                arm = photos.bearing(p[0] - at[0], p[1] - at[1])
                ok = any(turn(photos.bearing(q['x'] - at[0], q['z'] - at[1]), arm) < 40 for _, _, q in photos.looks_at(*at, near=5, far=38, edge=250))
                ok = ok or any(math.dist((x, z), p) < 14 and turn(b, look) < 25 for x, z, b in planned)
                if ok:
                    have['junction arm'] += 1
                else:
                    add('junction arm', dict(name=f'{name}_a{n}', look=here(at), pitch=-10, fov=65), p, look)
            for n in range(4):                              # from the middle: the first direction goes along the first arm
                b = (photos.bearing(arms[0][-1][0] - at[0], arms[0][-1][1] - at[1]) + 90 * n) % 360 if arms else 90.0 * n
                near = [(q['x'], q['z'], q['heading']) for q in photos.grid.near(at[0] - 12, at[1] - 12, at[0] + 12, at[1] + 12)] + planned
                if any(math.dist((x, z), at) < 12 and turn(h, b) < 42 for x, z, h in near):
                    have['junction middle'] += 1
                else:
                    add('junction middle', dict(name=f'{name}_m{n}', dir=round(b, 1), pitch=-10, fov=70), at, b)
        for c in spare.get(f'{t[0]}_{t[1]}', []):
            if photos.looks_at(c['x'], c['z'], near=3, far=26, edge=60):
                have['plate'] += 1
                continue
            a = math.radians(c['yaw'])
            best = None
            for r in town.near_road.near(c['x'] - 30, c['z'] - 30, c['x'] + 30, c['z'] + 30):
                s, _ = route.along(r['pts'], c['x'] + math.sin(a) * 11, c['z'] + math.cos(a) * 11)
                p, _ = route.at(r['pts'], s)
                d = math.dist(p, (c['x'], c['z']))
                if d < 26 and (best is None or abs(d - 11) < best[0]):
                    best = (abs(d - 11), p)
            if best is None:
                have['plate without a road'] += 1
                continue
            p = best[1]
            add('plate', dict(name=f'p{c["x"]:.0f}_{c["z"]:.0f}', look=here((c['x'], c['z'])), pitch=2, fov=32), p, photos.bearing(c['x'] - p[0], c['z'] - p[1]))
    return out, have


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--blocks', action='store_true')
    ap.add_argument('--count', action='store_true')
    ap.add_argument('--views', metavar='BLOCK')
    ap.add_argument('--classes', default=','.join(CLASSES), help='the roads that get a view each 25 m: main,street,service,track')
    a = ap.parse_args()
    town, docs = route.Town(), tile_docs()
    if a.blocks:
        new = write_blocks(town, docs)
        n = collections.Counter(b['zone'] for b in new)
        print(f'{len(new)} road blocks: ' + ', '.join(f'zone {z} {c}' for z, c in sorted(n.items())))
        return
    index = load(os.path.join(STREET, 'photos', 'index.json'), {'views': {}})['views']
    photos, spare = Photos(Frame(), index), load(os.path.join(STREET, 'roads', 'candidates.json'), {})
    todo = [b for b in load(BLOCKS, {'blocks': []})['blocks'] if a.views in (None, b['id'])]
    if not todo:
        raise SystemExit('no such road block (road_views.py --blocks makes them)')
    total, kept = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for b in todo:
        v, have = views(town, b['tiles'], photos, docs, spare, a.classes.split(','))
        gone = [q for q in v if q['name'] in index]         # asked before, and there is no panorama
        for q in v:
            total[b['zone']]['no panorama' if q['name'] in index else q['kind']] += 1
        kept[b['zone']] += have
        if a.views:
            os.makedirs(route.PLANS, exist_ok=True)
            json.dump(v, open(os.path.join(route.PLANS, f'{b["id"]}.json'), 'w', encoding='utf-8'), indent=0)
            print(f'{len(v) - len(gone)} views to do, {sum(have.values())} there already -> {b["id"]}')
    if a.count:
        kinds = ['segment', 'junction arm', 'junction middle', 'plate']
        print('zone | to do: ' + ', '.join(kinds) + ' | sum | known to have no panorama | reused from the store')
        for z in sorted(total):
            t = total[z]
            print(f'{z} | ' + ', '.join(str(t[k]) for k in kinds) + f' | {sum(t[k] for k in kinds)} | {t["no panorama"]} | {sum(kept[z].values())}')
        n = sum(sum(t[k] for k in kinds) for t in total.values())
        print(f'all: {n} views to do, about {n * 13 / 3600:.0f} h at the pace of capture.js')


if __name__ == '__main__':
    main()
