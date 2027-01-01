#!/usr/bin/env python3
"""The plots and yards of the houses that no photo shows: data/detail/gardens/<zone>.json.

    uv run --no-project --with pyshp --with shapely --with jsonschema --with numpy python tools/street/gardens.py east

The settlements of summer houses had a row of grey boxes on one lawn. The plots and their borders are real (the cadastre, as
plots.py); what is on them is a rule, each plot with its own numbers: the fence, a gate and a wicket to the road, the drive, the
path to the door, beds along the house, a greenhouse, a shed wall with wood, a table under the apple trees. About one plot in
seven is abandoned: tall weeds, gaps in the fence, no beds. Input: `settled` of data/detail/drone/<zone>.json, the tiles [i, j]
whose houses are detailed by rule (outbuildings() of build_detail.py). Output: {plots, borders, yards}, the forms of plots.json
and of yards/<plot>.json; detail_yard.land() adds them to those."""
import json, math, os, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import plots as cadastre  # noqa: E402
import route  # noqa: E402
from geo import Frame, inside  # noqa: E402

DETAIL = os.path.join(ROOT, 'data', 'detail')
ZONES = ['west', 'mid', 'centre', 'east']
LAND = 6000.0               # m2: a larger plot is a field
# thing -> (length, width): what stands on a plot (SIZE of detail_yard_props.py), how often, where: wall (along a house), back, near (the house), open
STOCK = [('greenhouse', 5.0, 2.9, 0.62, 'open'), ('woodpile', 3.1, 0.85, 0.6, 'wall'), ('table', 1.4, 1.7, 0.45, 'near'), ('compost', 1.6, 1.4, 0.6, 'back'), ('outhouse', 1.25, 1.35, 0.35, 'back'), ('barrel', 0.6, 0.6, 0.7, 'wall'),
         ('bench', 1.6, 0.42, 0.45, 'wall'), ('clothes_line', 4.9, 0.95, 0.4, 'near'), ('arbour', 3.0, 3.0, 0.16, 'near'), ('swing', 2.2, 1.3, 0.16, 'near'), ('cold_frame', 2.4, 1.25, 0.35, 'open'), ('sandpit', 1.8, 1.8, 0.10, 'near'),
         ('dog_house', 1.45, 1.05, 0.2, 'near'), ('rabbit_hutch', 2.1, 0.9, 0.12, 'back'), ('beehive', 0.6, 0.65, 0.10, 'back'), ('bath_tub', 1.65, 0.75, 0.25, 'open'), ('well', 2.0, 1.4, 0.15, 'near'), ('concrete_rings', 2.3, 1.15, 0.06, 'back'),
         ('boat', 3.8, 1.4, 0.06, 'back'), ('brick_pile', 1.4, 1.2, 0.12, 'back'), ('timber_pile', 4.1, 1.2, 0.10, 'back'), ('flower_tyre', 0.8, 0.8, 0.4, 'near'), ('grill', 0.8, 0.5, 0.2, 'near'), ('scrap', 2.0, 1.6, 0.14, 'back'),
         ('cellar', 3.1, 2.6, 0.08, 'back')]
WILD = {'scrap': 0.5, 'barrel': 0.5, 'bath_tub': 0.3, 'brick_pile': 0.4, 'timber_pile': 0.3, 'outhouse': 0.5, 'greenhouse': 0.15, 'concrete_rings': 0.2, 'boat': 0.1}


def h01(*p):
    v = zlib.crc32(':'.join(map(str, p)).encode())                 # the CRC alone gives neighbours nearly the same number
    for m in (0x85EBCA6B, 0xC2B2AE35):
        v = ((v ^ v >> 15) * m) & 0xFFFFFFFF
    return (v ^ v >> 16) / 2 ** 32


def yard(code, plot, borders, town, hard):
    """One yard by rule."""
    from shapely.geometry import LineString, Point, Polygon, box
    from shapely.affinity import rotate, translate
    from shapely.ops import nearest_points, unary_union
    h = lambda *k: h01(code, *k)
    P = Polygon(plot['ring']).buffer(0)
    homes = [town.houses[i] for i in plot['houses']]
    near = [b for b in town.houses if b.get('rect') and not b.get('gone') and P.distance(Point(*b['rect'][:2])) < 15]
    walls = unary_union([Polygon(b['pts']).buffer(0) for b in near])
    main = next((b for b in homes if b.get('type') not in ('shed', 'garage')), None)
    front = main or (homes[0] if homes else None)
    wild = h('wild') < 0.15
    out = dict(plot=code, fences=[], areas=[], lines=[], things=[], trees=[], hedges=[], drop=[], photos=[], inferred=True, rule=True)
    mine = [borders[i] for i in plot['borders']]
    # the entrance: the longest border at a road
    ways = [(LineString(b['line']).length, b['id']) for b in mine if b['kind'] == 'street']
    door = max(ways)[1] if ways else None
    look = h('look')
    kind = 'picket' if look < 0.52 else 'chainlink' if look < 0.80 else 'sheet' if look < 0.90 else 'wire' if look < 0.97 else 'brick_posts'
    paint = {'picket': ('#6b4630', '#47644a', '#8d8678', '#5b7f94', '#7a6a4a', '#8f8a80'), 'sheet': ('#2f4f3a', '#5a3626', '#8b9094'), 'chainlink': ('#77807a',), 'wire': ('#7a7a72',), 'brick_posts': ('#7a5236',)}[kind]
    gate = None
    for b in mine:
        ln = LineString(b['line'])
        f = dict(id=b['id'], type=kind, h=1.3, colour=paint[int(h('paint') * len(paint))], gate=None, wicket=None, gap=None, inferred=True)
        if b['kind'] != 'street':
            # one of two neighbours decides, the same for both
            key = min(b['a'], b['b'] or b['a'])
            t = h01(key, b['id'], 'side')
            f.update(type='chainlink' if t < 0.50 else 'wire' if t < 0.72 else 'picket' if t < 0.86 else 'none', colour='#8d8678' if 0.72 <= t < 0.86 else '#77807a')
            if b['a'] != code and b['b'] is not None:
                continue
        if b['id'] == door and ln.length > 5.5:
            # the gate beside the house, the wicket near it
            best = None
            for q in range(1, 20):
                s = ln.length * q / 20
                if min(s, ln.length - s) < 2.2:
                    continue
                p = ln.interpolate(s)
                a, c = ln.interpolate(max(0, s - 0.2)), ln.interpolate(min(ln.length, s + 0.2))
                n = ((c.y - a.y), -(c.x - a.x))
                k = math.hypot(*n) or 1
                n = (n[0] / k, n[1] / k)
                if not P.contains(Point(p.x + n[0], p.y + n[1])):
                    n = (-n[0], -n[1])
                free = next((d for d in (3, 5, 7, 9, 12, 15) if LineString([(p.x, p.y), (p.x + n[0] * d, p.y + n[1] * d)]).buffer(1.4).intersects(walls)), 18)
                score = min(free, 11) + 2 * h('gate', q) - 0.1 * (p.distance(Point(*front['rect'][:2])) if front else 0)
                if best is None or score > best[0]:
                    best = (score, s, p, n, free)
            if best:
                gate = best
                f['gate'] = round(best[1] / ln.length, 3)
                side = 1 if best[1] < ln.length / 2 else -1
                w = best[1] + side * (3.4 + 1.5 * h('wicket'))
                if 1.0 < w < ln.length - 1.0:
                    f['wicket'] = round(w / ln.length, 3)
        if wild and ln.length > 9 and h(b['id'], 'gap') < 0.6:
            a = 0.1 + 0.55 * h(b['id'], 'at')
            f['gap'] = [round(a, 3), round(a + 0.12 + 0.2 * h(b['id'], 'len'), 3)]
            if f['gate'] is not None and f['gap'][0] - 0.15 < f['gate'] < f['gap'][1] + 0.15 or f['wicket'] is not None and f['gap'][0] - 0.1 < f['wicket'] < f['gap'][1] + 0.1:
                f['gap'] = None
        out['fences'].append(f)
    r2 = lambda p: [round(float(p[0]), 2), round(float(p[1]), 2)]
    taken = [walls.buffer(0.9), *(g.intersection(P.buffer(3)) for g in hard)]
    target = Polygon(front['pts']).buffer(0) if front else None
    if gate:
        _, s, p, n, free = gate
        d = min(free - 1.0, 7.5)
        ln = LineString(borders[door]['line'])
        if d > 2.0 and not wild:
            e = (p.x + n[0] * d, p.y + n[1] * d)
            out['lines'].append(dict(kind=('drive_dirt', 'drive_gravel', 'drive_dirt')[int(3 * h('drive'))], pts=[r2((p.x, p.y)), r2(e)], w=2.5))
            taken.append(LineString([(p.x, p.y), e]).buffer(1.7))
        fence = next(f for f in out['fences'] if f['id'] == door)
        q = ln.interpolate(fence['wicket'] * ln.length) if fence['wicket'] else p
        if target:
            b = nearest_points(target, q)[0]
            line = LineString([q, b])
            if line.length > 1.2 and not line.buffer(0.3).intersection(walls.difference(target.buffer(0.2))).area > 0.2:
                out['lines'].append(dict(kind='path_dirt' if h('path') < 0.6 else 'path_slabs', pts=[r2((q.x, q.y)), r2((b.x, b.y))], w=0.8))
                taken.append(line.buffer(0.8))
    ang = front['rect'][2] if front else 0.0
    axis = math.degrees(ang)
    road = LineString(borders[door]['line']) if door is not None else None
    free = P.buffer(-0.9).difference(unary_union(taken))
    mid = P.representative_point() if free.is_empty else free.representative_point()

    def place(l, w, want, key, gap=0.5, turns=(0, 90), count=70):
        """The best free place of a rectangle l x w: (centre, angle in degrees)."""
        nonlocal free
        if free.is_empty:
            return None
        x0, z0, x1, z1 = free.bounds
        best = None
        for q in range(count):
            x, z = x0 + (x1 - x0) * h(key, q, 'x'), z0 + (z1 - z0) * h(key, q, 'z')
            if not free.contains(Point(x, z)):
                continue
            for t in turns:
                R = translate(rotate(box(-l / 2, -w / 2, l / 2, w / 2), axis + t, origin=(0, 0)), x, z)
                if not free.contains(R):
                    continue
                c = Point(x, z)
                s = {'wall': lambda: R.distance(walls) * 4, 'near': lambda: abs(R.distance(target) - 2.5) if target else 0, 'back': lambda: -(road.distance(c) if road else 0), 'open': lambda: -min(R.distance(walls), 6)}[want]() + h(key, q)
                if best is None or s < best[0]:
                    best = (s, x, z, axis + t, R)
        if best:
            free = free.difference(best[4].buffer(gap))
            return best[1:4]
    if want_beds := not wild and h('beds') < 0.88:
        most, area = (0.11 + 0.13 * h('share')) * P.area, 0.0
        for q in range(3):
            l, w = 5.5 + 7 * h('bl', q), 2.8 + 3.8 * h('bw', q)
            for shrink in (1.0, 0.7, 0.5):
                at = place(l * shrink, w * max(shrink, 0.6), 'open' if q else 'back', ('bed', q), 0.7)
                if at:
                    break
            if not at:
                break
            x, z, t = at
            a, l, w = math.radians(t), l * shrink, w * max(shrink, 0.6)
            out['areas'].append(dict(kind='vegetables', ring=[r2((x + math.cos(a) * u * l / 2 - math.sin(a) * v * w / 2, z + math.sin(a) * u * l / 2 + math.cos(a) * v * w / 2)) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]))
            area += l * w
            if area > most:
                break
    if h('flowers') < 0.5 and not wild and (at := place(2.6, 0.9, 'wall', 'flowers', 0.3)):
        x, z, t = at
        a = math.radians(t)
        out['areas'].append(dict(kind='flowerbed', ring=[r2((x + math.cos(a) * u * 1.3 - math.sin(a) * v * 0.45, z + math.sin(a) * u * 1.3 + math.cos(a) * v * 0.45)) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]))
    for name, l, w, often, want in STOCK:
        p = WILD.get(name, 0.0) if wild else often * min(1.0, P.area / 380)
        if name == 'greenhouse' and not wild and P.area > 420 and h('glass') < 0.25:
            p = 1.0
        if h(name) < p and (at := place(l, w, want, name)):
            x, z, t = at
            f = 0.85 + 0.35 * h(name, 'size') if name == 'greenhouse' else 1.0
            out['things'].append(dict(kind=name, x=round(x, 2), z=round(z, 2), yaw=round(-math.radians(t) + (math.pi if h(name, 'turn') < 0.5 else 0), 3), l=round(l * min(f, 1.0), 2), w=w, colour=None, inferred=True))
    for q in range(int((1 + 5 * h('apples')) * min(1.0, P.area / 500))):
        at = place(1.6, 1.6, 'open', ('apple', q), 0.8, (0,), 25)
        if at:
            out['trees'].append(dict(x=round(at[0], 2), z=round(at[1], 2), h=round(2.8 + 1.5 * h('ah', q), 1), r=round(1.2 + 0.5 * h('ar', q), 1), kind='apple'))
    return out


def off_the_road(plots, borders, data):
    """The cadastre and the map differ by some metres: a border that lies in a carriageway goes along its edge, and nothing stands in a water."""
    from shapely import STRtree, unary_union
    from shapely.geometry import LineString, Polygon
    from shapely.ops import linemerge
    roads = [LineString(r['pts']).buffer(r['width'] / 2 + 0.7, cap_style='flat') for r in data['roads'] if r['cls'] != 'path' and len(r['pts']) > 1]
    wet = [Polygon(w['rings'][0]).buffer(1.2) for w in data['water']] + [LineString(w['pts']).buffer(1.2) for w in data['streams'] if len(w['pts']) > 1]
    hard, no = STRtree(roads), STRtree(wet)
    longest = lambda g: max((q for q in getattr(linemerge(g) if g.geom_type == 'MultiLineString' else g, 'geoms', [linemerge(g) if g.geom_type == 'MultiLineString' else g]) if q.geom_type == 'LineString'), key=lambda q: q.length, default=None)
    largest = lambda g: max((q for q in getattr(g, 'geoms', [g]) if q.geom_type == 'Polygon'), key=lambda q: q.area, default=None)
    r2 = lambda c: [[round(v, 2) for v in p] for p in c]
    cut, used = {}, {}
    for c, p in plots.items():
        P = Polygon(p['ring']).buffer(0)
        R = unary_union([roads[k] for k in hard.query(P, 'intersects')])
        W = unary_union([wet[k] for k in no.query(P, 'intersects')])
        Q = largest(P.difference(R).difference(W).simplify(0.05))
        cut[c] = (P, R, W, Q)
        if Q is not None:
            p['ring'] = r2(Q.exterior.coords[:-1])
    for b in sorted(borders, key=lambda b: -LineString(b['line']).length):
        P, R, W, Q = cut.get(b['a']) or (None,) * 4
        ln = LineString(b['line'])
        out = None
        if Q is not None:
            left = ln.difference(R).difference(W) if not (R.is_empty and W.is_empty) else ln
            out = longest(left)
            if (out is None or out.length < 0.6 * ln.length) and not R.is_empty and b['b'] is None:
                edge = longest(Q.exterior.intersection(ln.buffer(7.0)).intersection(R.buffer(0.15)).difference(used.get(b['a'], LineString()).buffer(0.4)))           # the new edge of the plot at the road
                out = edge if edge is not None and (out is None or edge.length > out.length) else out
        if out is not None and out.length < 2.6:                  # no place for one panel
            out = None
        if out is not None:
            used[b['a']] = used.get(b['a'], LineString()).union(out)
        b['line'] = r2(out.simplify(0.06).coords) if out is not None else []
    gone = {b['id'] for b in borders if not b['line']}
    for c in [c for c in plots if cut[c][3] is None or cut[c][3].area < 60]:
        del plots[c]
    for p in plots.values():
        p['borders'] = [i for i in p['borders'] if i not in gone]
    return [b for b in borders if b['id'] not in gone and (b['a'] in plots or b['b'] in plots)], unary_union(roads), unary_union(wet)


def main(zone):
    drone = json.load(open(os.path.join(DETAIL, 'drone', f'{zone}.json'), encoding='utf-8'))
    town, frame = route.Town(), Frame()
    data = json.load(open(os.path.join(ROOT, 'data', 'town', 'town.json'), encoding='utf-8'))
    T, tiles = data['tiles'], {tuple(t) for t in drone['settled']}
    blocks = {i for b in json.load(open(route.BLOCKS, encoding='utf-8'))['blocks'] for i in b['houses']}
    hand = ((1090, -470, 1290, -250), (1650, -20, 2300, 455))          # HAND_MADE of build_detail.py: scenes with their own yards
    sx0, sz0, sx1, sz1 = data['site']
    ids = []
    for b in town.houses:
        if not b.get('rect') or b.get('gone') or b['id'] in blocks:
            continue
        x, z = b['rect'][:2]
        if (int((x - T['x0']) // T['size']), int((z - T['z0']) // T['size'])) in tiles and inside(data['polygon'], x, z) and not (sx0 <= x < sx1 and sz0 <= z < sz1) and not any(q[0] <= x <= q[2] and q[1] <= z <= q[3] for q in hand):
            ids.append(b['id'])
    taken = set(json.load(open(cadastre.OUT, encoding='utf-8'))['plots'])
    plots, borders, homes, lost = cadastre.network(frame, town, ids, taken, 20000 + 10000 * ZONES.index(zone), LAND)
    fence = data['polygon']
    plots = {c: p for c, p in plots.items() if p['ring'] and all(inside(fence, *q) for q in p['ring'])}
    borders, *hard = off_the_road(plots, borders, data)
    used = {i for p in plots.values() for i in p['borders']}
    borders = [b for b in borders if b['id'] in used]
    by = {b['id']: b for b in borders}
    yards = {c: yard(c, p, by, town, hard) for c, p in sorted(plots.items())}
    os.makedirs(os.path.join(DETAIL, 'gardens'), exist_ok=True)
    path = os.path.join(DETAIL, 'gardens', f'{zone}.json')
    rows = lambda it: ',\n'.join(json.dumps(v, separators=(',', ':'), ensure_ascii=False) for v in it)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('{"plots":{\n' + ',\n'.join(f'"{c}":' + json.dumps(p, separators=(',', ':')) for c, p in sorted(plots.items())) + '\n},"borders":[\n' + rows(borders) + '\n],"yards":[\n' + rows(yards.values()) + '\n]}\n')
    n = lambda k: sum(len(y[k]) for y in yards.values())
    print(f'{zone}: {len(ids)} houses, {lost} on no parcel, {len(plots)} plots, {len(borders)} borders, {n("areas")} beds, {n("things")} things, {n("trees")} apple trees, {os.path.getsize(path) // 1024} KiB')


if __name__ == '__main__':
    main(sys.argv[1])
