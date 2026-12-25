#!/usr/bin/env python3
"""The true course, width, bed and water level of every river, stream, ditch and pond of the territory, measured in the
airborne laser scan of Latvia (LGIA, open data, CC BY 4.0): data/detail/water.json, for blender/detail_water.py.

    uv run --no-project --with numpy --with scipy --with shapely python tools/street/water.py [--scan] [--check]

    --scan    reads the sheets again (`.street/las`, a missing one is loaded) into the grids of `.street/water`: 30 s
    --check   only tests data/detail/water.json (the levels, the banks, the joints)

OpenStreetMap says which waters there are, how they join and which way they flow. The scan says the rest. A beam that
hits a bank or the bottom comes back, one that hits water comes back from its surface or not at all: so the lowest
returns of a channel are the level of its water, and the bed below them is not measured (`DEPTH`).

  courses  {id, osm, name, kind, wet, pts [[x, z, level, half width left, half width right, depth], ...] each 2 m with the
            flow, culverts [{s0, s1, road, cls, rail, shape: pipe|box|planks, w, h, deck}], into: the course or body at its end}
  bodies   {rings, parts [{id, name, rings, level, depth, lines: the courses whose level it has, at: its place in `water` of
            town_meta.json}], wall: lines in the Daugava that stop a swimmer}
Levels are game heights. `.street/water/h_<i>_<j>.npz` has the fine relief of the banks of a tile (0.5 m), for the builder.
"""
import argparse, ast, collections, glob, json, math, os, re, sys, urllib.request
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
from geo import Frame  # noqa: E402

STREET = os.path.join(os.path.dirname(ROOT), '.street')
LAS, GRID = os.path.join(STREET, 'las'), os.path.join(STREET, 'water')
URL = 'https://s3.storage.pub.lvdc.gov.lv/lgia-opendata/las/2443/{}.las'
OUT = os.path.join(ROOT, 'data', 'detail', 'water.json')
CELL = 0.5
DATUM = 114.494            # m above the sea of the game height 0 (the median of scan - tile on 4 tiles, +-1 mm)
STEP = 2.0                 # m between two stations of a course
# kind -> (search left and right of the line of the map, least and largest half width, depth below the measured level)
KIND = {'river': (3.0, 1.6, 14.0, 1.0), 'stream': (5.0, 0.45, 2.6, 0.32), 'drain': (5.0, 0.5, 2.6, 0.38), 'canal': (4.0, 0.8, 5.0, 0.6), 'ditch': (5.5, 0.35, 1.6, 0.22)}
WET = 0.32                 # m: a channel that is not deeper than this under its banks has no open water in October
LAKE = 23738147            # its shore, its bed and its water are a model of their own (blender/build_lake.py)
RIVER = 9299093            # the Daugava: a shore, no banks on both sides
LAUCESA = 17923557         # the mouth of the Laucesa: the outline of the map; its level comes from the course in it
HAND = (1844.94, 1723.74)  # the first x of the courses east of the fence that nobody can see (Laucesa upstream, Lauce)
PATHS = ('path',)
SITE = (-240.0, -240.0, 304.0, 240.0)              # extract_town.py: the modelled site keeps its own waters


def smoothstep(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


class Scan:
    """The returns of ground and water in cells of 0.5 m in the frame of the game: the lowest, the sum, the number."""

    def __init__(self, tiles, near):
        self.x0, self.z0 = tiles['x0'], tiles['z0']
        self.nx, self.nz = (int(tiles[k] * tiles['size'] / CELL) for k in ('cols', 'rows'))
        if not os.path.exists(os.path.join(GRID, 'cnt.npy')):
            self.read(near)
        self.low, self.sum, self.n = (np.load(os.path.join(GRID, n + '.npy'), mmap_mode='r') for n in ('gmin', 'gsum', 'cnt'))

    def read(self, near):
        from shapely.geometry import box
        from shapely.affinity import affine_transform
        from extract_town_ground import las_header
        import greenery
        os.makedirs(GRID, exist_ok=True)
        F = Frame()
        (E0, N0), (E1, N1), (E2, N2) = F.to_lks(0, 0), F.to_lks(1, 0), F.to_lks(0, 1)
        area = affine_transform(near, [E1 - E0, E2 - E0, N1 - N0, N2 - N0, E0, N0])
        grid = lambda n, dt, fill: np.lib.format.open_memmap(os.path.join(GRID, n + '.part.npy'), 'w+', dt, (self.nz, self.nx))
        low, total, count = grid('gmin', 'f4', 0), grid('gsum', 'f4', 0), grid('cnt', 'u1', 0)
        low[:] = np.inf
        for name in [n for n, b in greenery.sheets().items() if box(*b).intersection(area).area > 1000]:
            path = os.path.join(LAS, name + '.las')
            if not os.path.exists(path):
                print('download', name, flush=True)
                urllib.request.urlretrieve(URL.format(name), path + '.part')
                os.replace(path + '.part', path)
            with open(path, 'rb') as f:
                h = las_header(f.read(375))
            new = h['fmt'] >= 6
            dt = np.dtype({'names': ['x', 'y', 'z', 'c'], 'formats': ['<i4', '<i4', '<i4', 'u1'], 'offsets': [0, 4, 8, 16 if new else 15], 'itemsize': h['size']})
            p = np.memmap(path, dt, 'r', h['offset'], (h['count'],))
            for i in range(0, len(p), 2_000_000):
                q = np.array(p[i:i + 2_000_000])
                c = q['c'] if new else q['c'] & 31
                q = q[(c == 2) | (c == 9)]                 # ground, water
                y = (q['z'] * h['scale'][2] + h['off'][2]).astype('f4')
                x, z = F.to_game(q['x'] * h['scale'][0] + h['off'][0], q['y'] * h['scale'][1] + h['off'][1])
                ix, iz = np.floor((x - self.x0) / CELL).astype(np.int64), np.floor((z - self.z0) / CELL).astype(np.int64)
                k = (ix >= 0) & (iz >= 0) & (ix < self.nx) & (iz < self.nz)
                if not k.any():
                    continue
                ix, iz, y = ix[k], iz[k], y[k]
                a0, a1, b0, b1 = iz.min(), iz.max() + 1, ix.min(), ix.max() + 1
                W, m = b1 - b0, (a1 - a0) * (b1 - b0)
                key, shape = (iz - a0) * W + ix - b0, (a1 - a0, W)
                order = np.lexsort((y, key))
                first = np.r_[True, np.diff(key[order]) != 0]
                g = np.full(m, np.inf, 'f4')
                g[key[order][first]] = y[order][first]
                at = np.s_[a0:a1, b0:b1]
                low[at] = np.minimum(low[at], g.reshape(shape))
                total[at] += np.bincount(key, y - 100, m).reshape(shape)
                count[at] = np.minimum(255, count[at].astype(int) + np.bincount(key, minlength=m).reshape(shape))
        for n, a in (('gmin', low), ('gsum', total), ('cnt', count)):
            a.flush()
            os.replace(os.path.join(GRID, n + '.part.npy'), os.path.join(GRID, n + '.npy'))

    def at(self, x, z):
        """The lowest return (game height) in the cell of each point, nan: none."""
        i, k = np.clip(((z - self.z0) / CELL).astype(int), 0, self.nz - 1), np.clip(((x - self.x0) / CELL).astype(int), 0, self.nx - 1)
        return np.where(self.n[i, k] > 0, self.low[i, k] - DATUM, np.nan)

    def window(self, x0, z0, x1, z1):
        a0, b0 = max(0, int((z0 - self.z0) / CELL)), max(0, int((x0 - self.x0) / CELL))
        return np.s_[a0:min(self.nz, int(math.ceil((z1 - self.z0) / CELL))), b0:min(self.nx, int(math.ceil((x1 - self.x0) / CELL)))], self.x0 + b0 * CELL, self.z0 + a0 * CELL


class Patch:
    """The relief of a window (game heights): `h` smooth without holes, `low` the lowest return (nan = none)."""

    def __init__(self, scan, box):
        from scipy import ndimage as nd
        at, self.x0, self.z0 = scan.window(*box)
        n = np.array(scan.n[at])
        self.low = np.where(n > 0, np.array(scan.low[at]) - np.float32(DATUM), np.float32(np.nan))
        mean = np.where(n > 0, np.array(scan.sum[at]) / np.maximum(n, 1).astype('f4') + np.float32(100 - DATUM), np.float32(0))
        far, near = nd.distance_transform_edt(n == 0, sampling=CELL, return_indices=True)
        self.gap = far.astype('f4')                                  # m to the next return: water, a roof, a thicket
        w = (n > 0).astype('f4')
        s = nd.gaussian_filter(mean * w, 1.0), nd.gaussian_filter(w, 1.0)
        filled = mean[tuple(near)]
        self.h = np.where(s[1] > 0.05, s[0] / np.maximum(s[1], 1e-6), nd.gaussian_filter(filled, 1.5))

    def at(self, a, x, z):
        from scipy import ndimage as nd
        return nd.map_coordinates(a, [(np.asarray(z) - self.z0) / CELL - 0.5, (np.asarray(x) - self.x0) / CELL - 0.5], order=1, mode='nearest')

    def cell(self, a, x, z):
        i = np.clip(np.floor((np.asarray(z) - self.z0) / CELL).astype(int), 0, a.shape[0] - 1)
        return a[i, np.clip(np.floor((np.asarray(x) - self.x0) / CELL).astype(int), 0, a.shape[1] - 1)]


# ----------------------------------------------------------------------------- lines

def resample(pts, step):
    P = np.asarray(pts, float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    n = max(1, int(round(s[-1] / step)))
    t = np.linspace(0, s[-1], n + 1)
    return np.stack([np.interp(t, s, P[:, 0]), np.interp(t, s, P[:, 1])], 1)


def frame_of(P):
    """The unit normal (to the left of the way, seen with z down: (uz, -ux)) of each point."""
    d = np.gradient(P, axis=0)
    d /= np.maximum(np.hypot(*d.T), 1e-9)[:, None]
    return d, np.stack([d[:, 1], -d[:, 0]], 1)


def isotonic(y, w=None):
    """The nearest sequence that never rises (pool adjacent violators)."""
    out = []
    for v, k in zip(y, np.ones(len(y)) if w is None else w):
        out.append([v, k, 1])
        while len(out) > 1 and out[-2][0] < out[-1][0]:
            a, b = out[-2], out.pop()
            a[0], a[1], a[2] = (a[0] * a[1] + b[0] * b[1]) / (a[1] + b[1]), a[1] + b[1], a[2] + b[2]
    return np.concatenate([np.full(n, v) for v, _, n in out])


def chains(town, tags, built):
    """The ways of the map, joined where one ends and only one begins: [{osm, kind, name, pts, tunnels}]."""
    from shapely.geometry import LineString, Point, Polygon, box
    ways, site = [], box(*SITE).buffer(12)
    ponds = [p for w in town['water'] if (p := Polygon(w['rings'][0]).buffer(6)).intersects(box(*SITE))]        # the drains between them are theirs
    for s in town['streams']:
        t = tags.get(s['id'], {})
        if t.get('name') == 'Daugava' or not LineString(s['pts']).intersects(built):
            continue
        if (line := LineString(s['pts'])).intersection(site).length > 0.4 * line.length or any(p.contains(Point(s['pts'][k])) for p in ponds for k in (0, -1)):
            continue
        ways.append(dict(osm=[s['id']], kind=t['waterway'], name=t.get('name'), pts=[tuple(p) for p in s['pts']], tun=[t.get('tunnel')] * (len(s['pts']) - 1)))
    key = lambda p: (round(p[0], 1), round(p[1], 1))
    while True:
        begin, end, touch = collections.defaultdict(list), collections.defaultdict(list), collections.Counter()
        for w in ways:
            begin[key(w['pts'][0])].append(w)
            end[key(w['pts'][-1])].append(w)
            touch.update({key(p) for p in w['pts']})
        for k, a in end.items():
            b = begin.get(k, [])
            if len(a) == 1 and len(b) == 1 and a[0] is not b[0] and touch[k] == 2:
                a, b = a[0], b[0]
                a['osm'] += b['osm']
                long = max((a, b), key=lambda w: LineString(w['pts']).length)
                a.update(kind=long['kind'], name=a['name'] or b['name'], pts=a['pts'] + b['pts'][1:], tun=a['tun'] + b['tun'])
                ways = [w for w in ways if w is not b]
                break
        else:
            break
    out, land = [], built.buffer(8)
    for w in ways:
        w['tunnels'] = [LineString(w['pts'][i:i + 2]) for i, t in enumerate(w.pop('tun')) if t]
        part = LineString(w['pts']).intersection(land)              # beyond the tiles there is no scan
        out += [{**w, 'pts': list(p.coords)} for p in getattr(part, 'geoms', [part]) if p.length > 3]
    return out


def crossings(way, town):
    """[(s0, s1, road)] of the roads and railways that the line passes, in metres along it."""
    from shapely.geometry import LineString
    line, out = LineString(way['P']), []
    for kind in ('roads', 'rails'):
        for r in town[kind]:
            road = LineString(r['pts'])
            if not road.intersects(line):
                continue
            wide = r['width'] / 2 + (1.8 if r.get('sidewalk') else 0.25)
            at = line.intersection(road)
            for p in getattr(at, 'geoms', [at]):
                if p.geom_type != 'Point':
                    continue
                s = line.project(p)
                inside = line.intersection(road.buffer(wide, cap_style=2).intersection(p.buffer(2.6 * wide)))
                part = min(getattr(inside, 'geoms', [inside]), key=lambda q: q.distance(p))
                a, b = sorted(line.project(_point(q)) for q in (part.coords[0], part.coords[-1]))
                out.append((min(a, s - wide), max(b, s + wide), r, kind == 'rails'))
    return sorted(out, key=lambda q: q[0])


def measured(town, _areas={}):
    """The measured areas of the roads (roads.py) that lie on the ground, as an index: a slab over a river has a `level`."""
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree
    if not _areas:
        got = {}
        for path in sorted(glob.glob(os.path.join(ROOT, 'data', 'detail', 'roads', '*_*.json'))):
            for a in json.load(open(path, encoding='utf-8'))['areas']:
                if not a.get('level') and a['surface'] not in ('grass', 'flowerbed') and len(a['ring']) > 2:
                    got[str(a['ring'][0]) + str(a['id'])] = Polygon(a['ring'], [h for h in a.get('holes') or [] if len(h) > 2]).buffer(0)
        _areas['tree'] = STRtree(list(got.values()))
    return _areas['tree']


def shore(ring, town):
    """The ring of a pond without what the map draws into a road: the bank needs room beside it (`_owners` in detail_street.py)."""
    from shapely.ops import unary_union
    tree = measured(town)
    road = unary_union([g for g in tree.geometries[tree.query(ring.buffer(2))] if 2 * g.area / g.length > 2.0])       # no paths
    if ring.intersection(road.buffer(0.5)).area < 2:
        return ring
    left = ring.difference(road.buffer(2.8)).buffer(-0.5).buffer(0.5).simplify(0.1)
    return max(getattr(left, 'geoms', [left]), key=lambda g: g.area)


def covered(way, town):
    """[[a, b]] of the line under measured roads, with the ground that comes down beside them (detail_pave.py)."""
    from shapely.ops import unary_union
    tree, line = measured(town), way['line']
    hit = [tree.geometries[k] for k in tree.query(line.buffer(3)) if tree.geometries[k].distance(line) < 1.0]
    if not hit:
        return []
    # where it goes through one, not where it only runs along its edge
    part = line.intersection(unary_union(hit))
    out = sorted(sorted((line.project(_point(g.coords[0])), line.project(_point(g.coords[-1])))) for g in _lines(part) if g.length > 1.0)
    out = [(max(0.0, a - 0.75), min(line.length, b + 0.75)) for a, b in out]
    return [list(q) for q in out]


def _lines(g):
    return [p for p in getattr(g, 'geoms', [g]) if p.geom_type == 'LineString']


def _point(p):
    from shapely.geometry import Point
    return Point(p)


def follow(way, patch, busy):
    """The deepest line within reach of the line of the map: a cheapest path over the offsets."""
    from scipy import ndimage as nd
    reach = KIND[way['kind']][0]
    P = resample(way['pts'], 1.0)
    _, N = frame_of(P)
    o = np.arange(-reach, reach + 0.01, 0.25)
    X, Z = P[:, None, 0] + N[:, None, 0] * o, P[:, None, 1] + N[:, None, 1] * o
    h = patch.at(patch.h, X, Z) - 0.25 * np.clip(patch.at(patch.gap, X, Z) - 0.6, 0, 1)      # no return: water
    c = np.minimum((h - h.min(1, keepdims=True)) / 0.35, 3) + 0.25 * (o / reach) ** 2
    c[busy(P)] = 0.05 * o * o
    if way['kind'] == 'river':
        c *= 0.25
    best, back = c[0].copy(), []
    for row in c[1:]:
        side = np.stack([np.r_[np.inf, best[:-1]] + 0.12, best, np.r_[best[1:], np.inf] + 0.12])
        k = side.argmin(0)
        back.append(k)
        best = side.min(0) + row
    i = int(best.argmin())
    path = [i]
    for k in reversed(back):
        i += int(k[i]) - 1
        path.append(i)
    off = nd.gaussian_filter1d(o[path[::-1]], 4.0, mode='nearest')
    return P + N * off[:, None], off


def measure(way, patch, busy):
    """The level and the two half widths at each station; `bank` = how deep the channel lies under its lower bank."""
    from scipy import ndimage as nd
    _, least, most, depth = KIND[way['kind']]
    P = way['P']
    _, N = frame_of(P)
    o = np.arange(0, most + 5.51, 0.25)
    X, Z = (P[:, None, None, k] + np.array([1, -1])[None, :, None] * N[:, None, None, k] * o for k in (0, 1))
    low, h = patch.cell(patch.low, X, Z), patch.at(patch.h, X, Z)
    inner = o <= max(0.75, 0.6 * least)
    raw = np.array([np.nan if np.isnan(q).all() else np.nanpercentile(q, 15) for q in low[:, :, inner].reshape(len(P), -1)])
    wide = np.array([np.nan if np.isnan(q).all() else np.nanpercentile(q, 4) for q in low[:, :, o <= most].reshape(len(P), -1)])
    raw = np.where(np.isnan(raw), wide, raw)                    # open water sends nothing back: its edge does
    road = busy(P)
    raw[road] = np.nan
    ok = ~np.isnan(raw)
    if ok.sum() < 4:
        raw, ok = np.interp(np.arange(len(P)), [0, len(P)], [h[0].min(), h[-1].min()]), np.ones(len(P), bool)
    s = np.arange(len(P))
    raw = np.interp(s, s[ok], raw[ok])
    mid = nd.median_filter(raw, min(15, len(raw) | 1), mode='nearest')
    raw = np.clip(raw, mid - 0.12, mid + 0.06)                  # a pit, a heap of cut reed
    n = max(3, len(raw) // 6)
    if np.median(raw[:n]) < np.median(raw[-n:]) - 0.12 and not way['name']:
        way['turned'] = True
    return raw, h, o, ok


def levels(way, raw, h, o, ok):
    from scipy import ndimage as nd
    least, most = KIND[way['kind']][1:3]
    lev = nd.gaussian_filter1d(isotonic(raw, np.where(ok, 1.0, 0.05)), 5, mode='nearest')
    # the water stays below the lower bank: the highest ground within 2.5 m of the edge of the channel
    bank = np.minimum(*(h[:, k][:, (o >= least) & (o <= least + 3.0)].max(1) for k in (0, 1)))
    bank = np.where(ok, bank, np.inf)
    cap = nd.minimum_filter1d(bank, 5, mode='nearest') - 0.10
    lev = np.minimum.accumulate(np.minimum(lev, cap))
    return lev, bank


def widths(way, lev, h, gap, o, ok):
    from scipy import ndimage as nd
    least, most = KIND[way['kind']][1:3]
    out = []
    for k in (0, 1):
        dry = (h[:, k] > lev[:, None] + 0.10) & (gap[:, k] < 0.8)
        dry[:, o < least * 0.8] = False
        w = np.where(dry.any(1), o[dry.argmax(1)] - 0.12, most)
        if ok.any():
            w = np.interp(np.arange(len(w)), np.flatnonzero(ok), w[ok])
        w = nd.gaussian_filter1d(nd.median_filter(w, min(7, len(w) | 1), mode='nearest'), 2.5, mode='nearest')
        out.append(np.clip(w, least, most))
    return out


# ----------------------------------------------------------------------------- the passages under roads

def passages(way, town, patch, first, last):
    """The culverts: from one head wall to the other (between `first` and `last` along the line), their opening, and planks where
    only a path crosses a ditch."""
    s = way['s']
    out = []
    lev = lambda q: float(np.interp(q, s, way['lev']))
    ground = lambda q: float(patch.at(patch.h, [np.interp(q, s, way['P'][:, 0])], [np.interp(q, s, way['P'][:, 1])])[0])
    half = lambda q: float(np.interp(q, s, way['hl']) + np.interp(q, s, way['hr']))
    found = [[a, b, r, rail] for a, b, r, rail in crossings(way, town)]
    for line in way['tunnels']:
        a, b = sorted(way['line'].project(_point(p)) for p in (line.coords[0], line.coords[-1]))
        if b - a > 0.5 and not any(f[0] < b and f[1] > a for f in found):
            found.append([a, b, None, False])
    paved = covered(way, town)
    for a, b in paved:                                              # the measured road says where its edges are
        same = [f for f in found if f[0] < b and f[1] > a and not f[3]]
        for f in same[:1]:
            f[0], f[1] = min(a, f[0]) if a > f[0] - 6 else a, max(b, f[1]) if b < f[1] + 6 else b
        if not same and not any(f[0] - 0.5 < a and f[1] + 0.5 > b for f in found):
            found.append([a, b, None, False])
    found.sort(key=lambda f: f[0])
    for a, b, r, rail in found:
        cls = 'rail' if rail else r['cls'] if r else 'service'
        if way['kind'] == 'river' and way['name'] == 'Laucesa' and not rail:      # the decks of build_town.py are there
            continue
        top = max(ground(q) for q in np.linspace(a, b, 9))
        L = lev((a + b) / 2)
        room = top - L
        big = way['kind'] == 'river' or rail or way['name'] == 'Laucesa'
        if cls in PATHS and room < 1.8 and not big and b - a < 6 and not any(p[0] < b and p[1] > a for p in paved):
            out.append(dict(s0=a, s1=b, road=r['id'], cls=cls, rail=False, shape='planks', w=round(min(r['width'], 1.4), 2), h=0.0, deck=round(max(top, L + 0.35), 2)))
            continue
        if big:
            shape, w, h = 'box', max(2.2, min(9.0 if way['kind'] == 'river' else 3.0, half((a + b) / 2) + 0.5)), min(2.2, room - 0.7)
        else:
            shape, w = 'pipe', {'stream': 1.0, 'drain': 1.0, 'canal': 1.2}.get(way['kind'], 0.6 if cls in ('main', 'street') else 0.45)
            w = max(0.3, min(w, room - 0.15))
            h = w * 0.7                                             # the lower third of the pipe is in the water
        h = max(h, 0.2)
        ends = []
        for q, d in ((a, -1), (b, 1)):
            q += d * 0.55
            for _ in range(28):                                     # down the bank of the road until the opening is free
                if ground(q) < L + h + 0.45 or not first < q < last:
                    break
                q += d * 0.25
            ends.append(q)
        ends = [max(ends[0], min(a, first)), min(ends[1], max(b, last))]
        if out and out[-1]['shape'] != 'planks' and ends[0] < out[-1]['s1'] + 2.5:      # a track beside the railway: one passage
            p = out[-1]
            p.update(s1=round(max(p['s1'], ends[1]), 2), w=round(max(p['w'], w), 2), h=round(max(p['h'], h), 2), shape='box' if 'box' in (p['shape'], shape) else 'pipe', rail=p['rail'] or rail)
            continue
        out.append(dict(s0=round(max(0.0, ends[0]), 2), s1=round(float(min(s[-1], ends[1])), 2), road=r['id'] if r else None, cls=cls, rail=rail, shape=shape, w=round(w, 2), h=round(h, 2), deck=round(top, 2)))
    return out


# ----------------------------------------------------------------------------- all

def territory(town):
    """(the built tiles, the ground near a water in them)"""
    from shapely.geometry import LineString, Polygon, box
    from shapely.ops import unary_union
    T, S = town['tiles'], town['tiles']['size']
    built = unary_union([box(T['x0'] + S * i, T['z0'] + S * j, T['x0'] + S * i + S, T['z0'] + S * j + S) for i, j in T['built']])
    wet = [LineString(s['pts']) for s in town['streams']] + [Polygon(r).buffer(0) for w in town['water'] if w['id'] != LAKE for r in w['rings']]
    return built, unary_union([w.intersection(built).buffer(30) for w in wet if w.intersects(built)])


def build(town, osm, scan, built):
    from shapely import contains_xy
    from shapely.geometry import LineString, Point, Polygon, box
    from shapely.ops import unary_union
    from shapely.prepared import prep
    tags = {e['id']: e.get('tags') or {} for e in osm['elements'] if e['type'] == 'way'}
    roads = prep(unary_union([LineString(r['pts']).buffer(r['width'] / 2 + (2.2 if k == 'rails' else 0.8)) for k in ('roads', 'rails') for r in town[k] if len(r['pts']) > 1]))
    busy = lambda P: np.array([roads.intersects(Point(p)) for p in P])

    # ---- the bodies
    bodies = []
    for i, w in enumerate(town['water']):
        ring = Polygon(max(w['rings'], key=lambda r: Polygon(r).area)).buffer(0)
        if w['id'] == LAKE or not ring.intersects(built) or ring.intersects(box(*SITE)):
            continue
        if w['id'] != RIVER:
            ring = shore(ring, town)
        near = ring.intersection(built.buffer(60))
        X, Z = (np.random.default_rng(1).uniform(near.bounds[k], near.bounds[k + 2], 40000) for k in (0, 1))
        inn = contains_xy(near.buffer(0.5), X, Z)
        got = scan.at(X[inn], Z[inn])
        share = 1 - np.isnan(got).mean()
        got = got[~np.isnan(got)]
        lev = float(np.percentile(got, 8 if near.area > 2e4 else 20)) if len(got) > 12 else w['level']
        edge = np.concatenate([resample(p.coords, 1.0) for p in _lines(ring.buffer(1.5).exterior.intersection(built))] or [np.zeros((0, 2))])
        rim = scan.at(*edge.T)
        rim = rim[~np.isnan(rim)]
        if len(rim) > 12:                                           # what comes back is reed: the water is not above its lowest bank
            lev = min(lev, float(np.percentile(rim, 2)) - 0.05)
        if w['id'] in (RIVER, LAUCESA):                             # nothing comes back from them: the lowest returns of the shore line
            Q = np.concatenate([resample(p.coords, 2.0) for p in _lines(ring.exterior.intersection(built.buffer(-5)))])
            Q = Q[~contains_xy(near.buffer(-3), *Q.T)]
            got = np.stack([scan.at(Q[:, 0] + a, Q[:, 1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1)])
            got = np.where(np.isnan(got), 99, got).min(0)
            lev = float(np.percentile(got[got < 90], 4))
            if w['id'] == RIVER:                                    # the far layer and the city on the other bank have its level: 0.24 m lower
                lev = w['level']
        bodies.append(dict(id=w['id'], at=i, name=w.get('name'), poly=ring, area=near.area, level=round(lev, 2), was=w['level'], share=share))
    by = {b['id']: b for b in bodies}
    daugava = by[RIVER]

    # ---- the courses
    ways = [w for w in chains(town, tags, built) if not (w['name'] in ('Laucesa', 'Lauce') and round(w['pts'][0][0], 2) in HAND)]
    for w in ways:
        line = LineString(w['pts'])
        w['patch'] = patch = Patch(scan, [v + d for v, d in zip(line.bounds, (-22, -22, 22, 22))])
        w['P'], w['off'] = follow(w, patch, busy)
        raw = measure(w, patch, busy)
        if w.get('turned'):
            w['P'], w['off'] = w['P'][::-1], w['off'][::-1]
            raw = measure(w, patch, busy)
        # on stations of STEP m
        w['P'] = w['P'][::int(STEP)] if len(w['P']) > 4 and (len(w['P']) - 1) % int(STEP) == 0 else resample(w['P'], STEP)
        w['line'] = LineString(w['P'])
        w['s'] = np.r_[0, np.cumsum(np.hypot(*np.diff(w['P'], axis=0).T))]
    # ---- the joints: the end of a line goes to the nearest point of the water it runs into
    for w in ways:
        w['into'] = None
        for k, end in ((-1, 'mouth'), (0, 'spring')):
            p = Point(w['P'][k])
            hit = min(((q['line'].distance(p), i) for i, q in enumerate(ways) if q is not w), default=(9, None))
            if hit[0] < 3.2:
                q = ways[hit[1]]
                at = q['line'].project(p)
                target = np.array(q['line'].interpolate(at).coords[0])
                n = min(len(w['P']) - 1, 5)
                ease = smoothstep(1 - np.arange(n + 1) / n)[:, None]
                idx = np.arange(n + 1) if k == 0 else np.arange(len(w['P']) - 1, len(w['P']) - n - 2, -1)
                w['P'][idx] += (target - w['P'][k]) * ease
                w[end] = (hit[1], at)
        w['line'] = LineString(w['P'])
        w['s'] = np.r_[0, np.cumsum(np.hypot(*np.diff(w['P'], axis=0).T))]
    for w in ways:
        raw, h, o, ok = measure(w, w['patch'], busy)
        w['raw'] = raw
        _, N = frame_of(w['P'])
        X, Z = (w['P'][:, None, None, k] + np.array([1, -1])[None, :, None] * N[:, None, None, k] * o for k in (0, 1))
        w['cut'] = (h.astype('f4'), w['patch'].at(w['patch'].gap, X, Z).astype('f4'), o, ok)
        w['lev'], w['bank'] = levels(w, raw, h, o, ok)
    # ---- the network: water runs from a side stream into the main one, never up; still water backs up into it
    inside = [(b, prep(b['poly'])) for b in bodies if b['id'] != RIVER]
    for w in ways:
        w['lake'] = next((b for b, P in inside if P.contains(Point(w['P'][-1]))), None) or (daugava if daugava['poly'].distance(Point(w['P'][-1])) < 3 else None)
        if w['name'] == 'Laucesa' and 438536563 in w['osm'] and Point(w['P'][-1]).distance(daugava['poly']) < 40:
            w['lake'] = daugava
    for _ in range(6):
        for w in ways:
            floor = -np.inf
            if w.get('mouth'):
                i, at = w['mouth']
                floor = float(np.interp(at, ways[i]['s'], ways[i]['lev']))
            if w['lake']:
                floor = max(floor, w['lake']['level'])
            if np.isfinite(floor):
                w['lev'] = np.maximum(w['lev'], floor)
                # the last metres run down to it
                n = min(len(w['lev']), 8)
                t = smoothstep(np.arange(n) / max(n - 1, 1))
                w['lev'][-n:] += (floor - w['lev'][-1]) * t
                w['lev'] = np.minimum.accumulate(w['lev'])
            if w.get('spring'):                                          # it leaves another water: not above it
                i, at = w['spring']
                w['lev'] = np.minimum(w['lev'], float(np.interp(at, ways[i]['s'], ways[i]['lev'])))
    for w in ways:
        h, gap, o, ok = w['cut']
        w['hl'], w['hr'] = widths(w, w['lev'], h, gap, o, ok)
        rim = np.minimum(h[:, 0].max(1), h[:, 1].max(1)) - w['lev']
        w['deep'] = float(np.median(rim[ok])) if ok.any() else 0.0
        open_ = float((gap[ok][:, :, o < 0.6].max((1, 2)) > 0.7).mean()) if ok.any() else 0.0        # nothing comes back: water
        w['wet'] = w['kind'] != 'ditch' or w['deep'] >= WET or open_ > 0.35
    for w in ways:
        # a head wall stands on the bank of the water that the line runs into, not in it
        end = {}
        for k in ('spring', 'mouth'):
            if w.get(k):
                q, at = ways[w[k][0]], w[k][1]
                end[k] = 0.7 + max(float(np.interp(at, q['s'], q[h])) for h in ('hl', 'hr'))
        w['cul'] = passages(w, town, w['patch'], end.get('spring', 0.6), w['s'][-1] - end.get('mouth', 0.6))
    return ways, bodies


def rows(ways, bodies, built):
    out = []
    rnd = lambda v, n=2: round(float(v), n)
    for i, w in enumerate(ways):
        depth = KIND[w['kind']][3]
        s = w['s']
        # pools and shallows
        wave = 0.5 + 0.5 * np.sin(s / (9 + 3 * (w['hl'] + w['hr'])) + w['osm'][0] % 7) * np.cos(s / 47 + w['osm'][0] % 5)
        half = np.minimum(w['hl'], w['hr'])
        d = np.minimum(depth * (0.55 + 0.75 * wave), 0.15 + 0.5 * half)
        into = f'c{w["mouth"][0]}' if w.get('mouth') else f'b{w["lake"]["id"]}' if w['lake'] else None
        out.append(dict(id=i, osm=w['osm'], name=w['name'], kind=w['kind'], wet=bool(w['wet']), into=into,
                        pts=[[rnd(x), rnd(z), rnd(L, 3), rnd(a), rnd(b), rnd(q)] for (x, z), L, a, b, q in zip(w['P'], w['lev'], w['hl'], w['hr'], d)], culverts=w['cul']))
    return dict(datum=DATUM, courses=out, bodies=bodies_out(ways, bodies, built))


def bodies_out(ways, bodies, built):
    """The still waters and the two rivers: what touches is one shape (else a dam would stand at the border), with the level of
    each part: its own, or that of the courses in it."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    rnd = lambda ring: [[round(x, 2), round(z, 2)] for x, z in ring.coords[:-1]]
    land, left, out = built.buffer(40), list(bodies), []
    while left:
        group = [left.pop(0)]
        for g in group:
            more = [b for b in left if b['poly'].distance(g['poly']) < 0.5]
            left = [b for b in left if b not in more]
            group += more
        shape = unary_union([b['poly'].buffer(0.3 if len(group) > 1 else 0) for b in group]).intersection(land).simplify(0.12)
        parts = []
        for b in group:
            poly = b['poly'].intersection(land).simplify(0.12)
            inn = [i for i, w in enumerate(ways) if w['kind'] in ('river', 'canal') and b['id'] != RIVER and LineString(w['P']).intersection(poly).length > min(30, 0.5 * w['s'][-1])]
            depth = 4.0 if b['id'] == RIVER else 1.3 if inn else round(min(1.6, 0.45 + math.sqrt(b['area']) / 28), 2)
            parts.append(dict(id=b['id'], at=b['at'], name=b['name'], level=b['level'], was=b['was'], lines=inn, depth=depth, kind='river' if b['id'] == RIVER or inn else 'pond',
                              rings=[rnd(r) for p in getattr(poly, 'geoms', [poly]) for r in (p.exterior, *p.interiors)]))
        row = dict(rings=[rnd(r) for p in getattr(shape, 'geoms', [shape]) for r in (p.exterior, *p.interiors)], parts=parts)
        river = next((b for b in group if b['id'] == RIVER), None)
        if river:                          # nobody swims into the Daugava: the wall stands where the water is a metre deep
            edge = river['poly'].buffer(-5).simplify(0.3).boundary.intersection(built.buffer(4))
            row['wall'] = [[[round(x, 2), round(z, 2)] for x, z in p.coords] for p in _lines(edge)]
        out.append(row)
    return out


def city_tiles(town):
    """The tiles on the other bank of the Daugava: the city draws them (AGENTS.md section 2u), nobody comes there."""
    from shapely.geometry import Polygon, box
    src = open(os.path.join(ROOT, 'tools', 'build_city.py'), encoding='utf-8').read()
    river = ast.literal_eval(re.search(r'^RIVER = (\[.*?\])$', src, re.S | re.M)[1])
    side = Polygon(river + [(-9000, -200), (-9000, -9000), (300, -9000)])
    T, S = town['tiles'], town['tiles']['size']
    return {(i, j) for i, j in T['built'] if side.contains(box(T['x0'] + S * i, T['z0'] + S * j, T['x0'] + S * i + S, T['z0'] + S * j + S))}


def relief(doc, town, scan):
    """The fine relief beside the waters of each tile, on the nodes of 0.5 m (cm, with a margin of 8 m)."""
    T, S = town['tiles'], town['tiles']['size']
    use = collections.defaultdict(list)
    lines = [np.array(c['pts'])[:, :2] for c in doc['courses']] + [np.array(r) for b in doc['bodies'] for r in b['rings']]
    built = {tuple(t) for t in T['built']} - city_tiles(town)
    for P in lines:
        Q = resample(np.r_[P, P[:1]] if len(P) > 2 else P, 8.0)
        for d in ((0, 0), (16, 16), (-16, 16), (16, -16), (-16, -16)):
            for t in {tuple(t) for t in np.floor((Q + d - (T['x0'], T['z0'])) / S).astype(int)} & built:
                use[t].append(1)
    for i, j in sorted(use):
        x0, z0 = T['x0'] + S * i, T['z0'] + S * j
        p = Patch(scan, (x0 - 20, z0 - 20, x0 + S + 20, z0 + S + 20))
        n = int(S / CELL) + 33
        X, Z = np.meshgrid(x0 - 8 + np.arange(n) * CELL, z0 - 8 + np.arange(n) * CELL)
        np.savez_compressed(os.path.join(GRID, f'h_{i}_{j}.npz'), h=np.rint(p.at(p.h, X, Z) * 100).astype('i2'), x0=x0 - 8, z0=z0 - 8, cell=CELL)
    return [[int(i), int(j)] for i, j in sorted(use)]


def check(doc):
    """What must never be: water that runs up, a culvert outside its line, a mouth that does not meet its water."""
    bad = []
    by, bodies = {c['id']: c for c in doc['courses']}, {p['id']: p for b in doc['bodies'] for p in b['parts']}
    for c in doc['courses']:
        P = np.array(c['pts'])
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(P[:, :2], axis=0).T))]
        up = np.diff(P[:, 2]).max(initial=0)
        if up > 1e-6:
            bad.append(f'course {c["id"]} {c["osm"]}: the water rises by {up:.3f} m')
        if (P[:, 3:5] <= 0).any() or (P[:, 5] <= 0).any():
            bad.append(f'course {c["id"]}: no width or depth')
        for q in c['culverts']:
            if not -0.01 <= q['s0'] < q['s1'] <= s[-1] + 0.01:
                bad.append(f'course {c["id"]}: a culvert at {q["s0"]}..{q["s1"]} of {s[-1]:.1f} m')
        if c['into']:
            if c['into'][0] == 'c':
                Q = np.array(by[int(c['into'][1:])]['pts'])
                k = np.hypot(*(Q[:, :2] - P[-1, :2]).T).argmin()
                want, d = Q[k, 2], np.hypot(*(Q[k, :2] - P[-1, :2]))
                if d > 2.1:
                    bad.append(f'course {c["id"]}: its mouth is {d:.1f} m from {c["into"]}')
            else:
                want = bodies[int(c['into'][1:])]['level']
            if abs(want - P[-1, 2]) > 0.12:
                bad.append(f'course {c["id"]}: its mouth at {P[-1, 2]:.2f}, the water of {c["into"]} at {want:.2f}')
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--scan', action='store_true')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    if not a.check:
        import road_map
        town, _ = road_map.load()                                    # the roads where the photos show them, not where the map has them
        osm = json.load(open(os.path.join(ROOT, 'data', 'town', 'osm.json'), encoding='utf-8'))
        if a.scan and os.path.exists(os.path.join(GRID, 'cnt.npy')):
            os.remove(os.path.join(GRID, 'cnt.npy'))
        built, near = territory(town)
        scan = Scan(town['tiles'], near)
        ways, bodies = build(town, osm, scan, built)
        doc = rows(ways, bodies, built)
        doc['tiles'] = relief(doc, town, scan)
        json.dump(doc, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print('course        m  shift p50  max   fall  width p50   banks  water  culverts')
        for i, w in sorted(enumerate(ways), key=lambda q: -q[1]['s'][-1]):
            off = np.abs(w['off'])
            print(f'c{i:<4}{w["kind"]:7}{w["s"][-1]:6.0f}  {np.median(off):5.2f} {off.max():5.2f} {w["lev"][0] - w["lev"][-1]:6.2f}  {np.median(w["hl"] + w["hr"]):5.1f}      {w["deep"]:5.2f}  {"yes" if w["wet"] else "damp"}   '
                  f'{[(q["shape"], q["cls"], q["w"], q["h"], round(q["s1"] - q["s0"], 1)) for q in w["cul"]] or ""} {w["name"] or ""}{" turned" if w.get("turned") else ""}')
        off = np.abs(np.concatenate([w['off'] for w in ways]))
        print(f'{len(ways)} courses, {sum(w["s"][-1] for w in ways) / 1000:.1f} km; from the line of the map: median {np.median(off):.2f} m, 95 % {np.percentile(off, 95):.2f} m, largest {off.max():.2f} m')
        for b in bodies:
            print(f'body {b["id"]:<11}{b["name"] or "":10} {b["area"]:9.0f} m2  level {b["level"]:7.2f} (tiles {b["was"]:.2f}, {b["level"] - b["was"]:+.2f})  returns on {100 * b["share"]:.0f} %')
        print(f'{len(doc["tiles"])} tiles, {os.path.getsize(OUT) // 1024} KiB')
    bad = check(json.load(open(OUT, encoding='utf-8')))
    print('\n'.join(bad) or 'water.json: no fault')
    sys.exit(bool(bad))


if __name__ == '__main__':
    main()
