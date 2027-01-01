#!/usr/bin/env python3
"""The plots of land and their borders, from the open cadastre of Latvia (VZD, data.gov.lv, CC0): data/detail/plots.json.

    uv run --no-project --with pyshp --with shapely --with jsonschema --with numpy python tools/street/plots.py

Two neighbours share ONE border, so a fence stands on it once and goes on where the next plot begins. A border:
    {id, line [[x, z]...] in the game frame, a, b (codes of the plots at its two sides, b null: land without houses),
     kind: street (a road is beside it) | between (two plots with houses) | back (fields, woods, land without a house)}
A plot: {ring, houses [bid...] biggest first, borders [id...]}. Only plots with a street house of the pipeline.
"""
import collections, io, json, math, os, sys, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import route  # noqa: E402
from geo import Frame, bbox  # noqa: E402

CACHE = os.path.join(os.path.dirname(ROOT), '.street', 'cadastre')
BASE = 'https://data.gov.lv/dati/dataset/b28f0eed-73b0-4e44-94e7-b04b11bf0b69/resource/'
FILES = {'dvp.zip': BASE + 'a55953fb-b4ce-4c10-aa0d-c89119b3428f/download/0002000_kk_shp.zip',      # Daugavpils
         'aug.zip': BASE + 'bbbd655b-dc23-4b78-8cf9-1d6f4355a737/download/0022000_kk_shp.zip'}      # Augsdaugavas novads
OUT = os.path.join(ROOT, 'data', 'detail', 'plots.json')
BIG = 30000.0           # m2: from here on it is a field with a house, not a yard
SHORT = 1.0             # m: a shorter border is an error of the drawing


def parcels(frame, box):
    """(code, polygon in the game frame) of the parcels in an LKS-92 box."""
    import shapefile
    from shapely.geometry import Polygon
    os.makedirs(CACHE, exist_ok=True)
    seen = set()
    for name, url in FILES.items():
        path = os.path.join(CACHE, name)
        if not os.path.exists(path):
            urllib.request.urlretrieve(url, path)
        z = zipfile.ZipFile(path)
        for f in (n for n in z.namelist() if n.endswith('KKParcel.shp')):
            part = lambda ext: io.BytesIO(z.read(f[:-3] + ext))
            for sr in shapefile.Reader(shp=part('shp'), dbf=part('dbf'), shx=part('shx'), encoding='utf-8').iterShapeRecords():
                b, code = sr.shape.bbox, sr.record['CODE']
                if b[0] > box[2] or b[2] < box[0] or b[1] > box[3] or b[3] < box[1] or code in seen:
                    continue
                seen.add(code)
                pts, ps = sr.shape.points, list(sr.shape.parts) + [len(sr.shape.points)]
                rings = [[frame.to_game(*p[:2]) for p in pts[i:j]] for i, j in zip(ps, ps[1:])]
                yield code, Polygon(rings[0], rings[1:]).buffer(0)


def network(frame, town, street, taken=(), first=0, big=BIG):
    """({code: plot}, [border], plots x houses found, houses on no parcel) round the houses `street`. `taken`: the codes of plots that have
    their borders already (another file): what they share with a plot of this network is theirs. `first`: the first number of a border."""
    from shapely import STRtree, node, set_precision, unary_union
    from shapely.geometry import LineString, MultiLineString, Point
    from shapely.ops import linemerge
    E, N = zip(*[frame.to_lks(*town.houses[i]['rect'][:2]) for i in street])
    land = list(parcels(frame, (min(E) - 100, min(N) - 100, max(E) + 100, max(N) + 100)))
    codes, shapes = [c for c, _ in land], [set_precision(p, 0.05) for _, p in land]
    tree, homes = STRtree(shapes), collections.defaultdict(list)
    at = lambda x, z: next((k for k in tree.query(Point(x, z)) if shapes[k].contains(Point(x, z))), None)
    lost = 0
    for i in street:
        k = at(*town.houses[i]['rect'][:2])
        if k is None:
            lost += 1
        elif shapes[k].area < big and codes[k] not in taken:
            homes[k].append(i)
    # the network: the outlines of the yards and of all that touches them, cut at each corner
    near = sorted({q for k in homes for q in tree.query(shapes[k].buffer(0.3))})
    # corners of neighbours that differ by centimetres become one
    net = node(set_precision(unary_union([shapes[k].boundary for k in near]), 0.05))
    runs = collections.defaultdict(list)
    for ln in getattr(net, 'geoms', [net]):
        for a, b in zip(ln.coords, ln.coords[1:]):
            d = math.dist(a, b)
            if d < 0.05:
                continue
            m, n = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), ((b[1] - a[1]) / d * 0.2, (a[0] - b[0]) / d * 0.2)
            sides = {at(m[0] + n[0] * s, m[1] + n[1] * s) for s in (1, -1)}
            own = sorted(k for k in sides if k in homes)
            if own and len(sides) == 2 and not any(k is not None and codes[k] in taken for k in sides):
                other = next(iter(sides - {own[0]}))
                runs[own[0], other if other in homes else None, own[0] if other is None else other].append((a, b))
    borders, plots = [], {codes[k]: dict(ring=[[round(v, 2) for v in p] for p in shapes[k].simplify(0.05).exterior.coords[:-1]] if shapes[k].geom_type == 'Polygon' else [],
                                         houses=sorted(v, key=lambda i: -town.houses[i]['area']), borders=[]) for k, v in homes.items()}
    roads = lambda x, z: min((route.along(r['pts'], x, z)[1] - r['width'] / 2 for r in town.near_road.near(x - 14, z - 14, x + 14, z + 14)), default=99)
    for (a, b, other), segs in sorted(runs.items(), key=lambda kv: str(kv[0])):
        joined = linemerge(MultiLineString(segs)) if len(segs) > 1 else LineString(segs[0])
        for ln in getattr(joined, 'geoms', [joined]):
            pts = turn(ln)
            for run in pts:
                g = LineString(run).simplify(0.06)
                if g.length < SHORT:
                    continue
                mid = g.interpolate(0.5, normalized=True)
                kind = 'between' if b is not None else 'street' if min(roads(*g.interpolate(t, normalized=True).coords[0]) for t in (0.2, 0.5, 0.8)) < 9 else 'back'
                borders.append(dict(id=first + len(borders), line=[[round(v, 2) for v in p] for p in g.coords], a=codes[a], b=codes[b] if b is not None else None, kind=kind))
                for k in (a, b):
                    if k is not None:
                        plots[codes[k]]['borders'].append(borders[-1]['id'])
    return plots, borders, homes, lost


def save(path, plots, borders):
    with open(path, 'w', encoding='utf-8') as f:
        rows = lambda it: ',\n'.join(json.dumps(v, separators=(',', ':')) for v in it)
        f.write('{"plots":{\n' + ',\n'.join(f'"{c}":' + json.dumps(p, separators=(',', ':')) for c, p in sorted(plots.items())) + '\n},"borders":[\n' + rows(borders) + '\n]}\n')


def main():
    from shapely.geometry import LineString
    street = [i for b in json.load(open(route.BLOCKS, encoding='utf-8'))['blocks'] for i in b['houses']]
    plots, borders, homes, lost = network(Frame(), route.Town(), street)
    save(OUT, plots, borders)
    n = collections.Counter(b['kind'] for b in borders)
    print(f'{len(plots)} plots with {sum(map(len, homes.values()))} of {len(street)} houses ({lost} on no parcel), {len(borders)} borders {dict(n)}, '
          f'{sum(LineString(b["line"]).length for b in borders) / 1000:.1f} km, {os.path.getsize(OUT) / 1024:.0f} KiB')


def turn(line, sharp=35.0):
    """A border goes to the next corner: the pieces between two sharp turns."""
    pts = list(line.coords)
    out, run = [], [pts[0]]
    for i, p in enumerate(pts[1:], 1):
        run.append(p)
        if i + 1 < len(pts):
            u, v = (p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]), (pts[i + 1][0] - p[0], pts[i + 1][1] - p[1])
            if abs(math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))) > sharp:
                out.append(run)
                run = [p]
    return out + [run]


if __name__ == '__main__':
    main()
