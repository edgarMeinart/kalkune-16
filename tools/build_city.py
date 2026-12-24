#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "shapely", "pillow", "mapbox-earcut"]
# ///
"""The city on the other bank of the Daugava (section 2u): what a player sees beyond the river, outside the territory.

    uv run tools/build_city.py [--refresh] [--check DIR]      then tools/pack_glb.sh city.glb

Sources (open data, not in git): OpenStreetMap through Overpass (the outlines, the roads, the bridges;
`data/city/osm.json`), the laser scan of LĢIA (`data/lidar/*.las`: the ground, each roof, the crowns of the trees, the
bridges, the towers), the orthophoto 2016-2018 of LĢIA (`data/ortho/`: the colour of each roof and of the ground).
Street View of Google and photos of Wikimedia Commons were looked at for the colours of the facades and the shape of the
landmarks; no pixel of them is in the output.

Output: `data/glb/city.glb` (chunks of 600 m, one material: vertex colour, windows by rule in the shader of city.js),
`web/public/city/ground.webp`, `web/public/city/city.bin` + `city.json` (lamps and trees).
The frame is the game frame. Heights: LAS-2000.5 minus F1.
"""
import base64, glob, json, math, os, struct, sys, time, urllib.parse, urllib.request, zlib

import numpy as np
import mapbox_earcut
from PIL import Image
from scipy import ndimage
from shapely.geometry import MultiPolygon, Point, Polygon, box as sbox
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geo import Frame, GridIndex, bbox, min_rect  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OSM = os.path.join(ROOT, 'data', 'city', 'osm.json')
LIDAR, ORTHO = os.path.join(ROOT, 'data', 'lidar'), os.path.join(ROOT, 'data', 'ortho')
OUT = os.path.join(ROOT, 'web', 'public', 'city')
GLB = os.path.join(ROOT, 'data', 'glb', 'city.glb')
OVERPASS = ('https://overpass-api.de/api/interpreter', 'https://overpass.private.coffee/api/interpreter')
WGS = (55.850, 26.440, 55.905, 26.590)
F1 = 114.79                                   # the floor of house 16 (LEVELS['f1'] of build_site.py)
X0, Z0, X1, Z1 = -5300, -5400, -200, -700     # the box of the city in the game frame
WATER = -26.94                                # the level of the Daugava (town_meta.json)
CHUNK = 600.0
STOREY = 2.9
F = Frame()
T = json.load(open(os.path.join(ROOT, 'data', 'town', 'town.json'), encoding='utf-8'))
FENCE = Polygon(T['polygon'])
# the middle of the river, upstream first: beyond it the city owns the ground, the houses and the trees (city.js SIDE)
RIVER = [(300, -4150), (-250, -3780), (-726, -3324), (-1100, -2830), (-1489, -2369), (-1738, -2081), (-1985, -1870), (-2380, -1735), (-2935, -1802), (-3315, -1725),
         (-3644, -1499), (-3894, -1230), (-4113, -793), (-4300, -200)]
CITY_SIDE = Polygon(RIVER + [(-9000, -200), (-9000, -9000), (300, -9000)])


def rgb(h):
    """'#rrggbb' as linear 0..1."""
    v = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255.0
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def h01(*a):
    return (zlib.crc32(repr(a).encode()) & 0xffffff) / 0x1000000


def pick(colours, *seed):
    return rgb(colours[int(h01(*seed) * len(colours))])


# ---------------------------------------------------------------- the sources

def load_osm(refresh):
    if os.path.exists(OSM) and not refresh:
        return json.load(open(OSM, encoding='utf-8'))
    s, w, n, e = WGS
    q = (f'[out:json][timeout:180][bbox:{s},{w},{n},{e}];(way["building"];relation["building"];way["man_made"];node["man_made"];way["railway"="rail"];'
         'way["highway"~"motorway|trunk|primary|secondary|tertiary|residential|unclassified"];relation["natural"="water"];way["natural"="water"];);out geom;')
    for _ in range(4):
        for url in OVERPASS:
            try:
                req = urllib.request.Request(url, data=('data=' + urllib.parse.quote(q)).encode(), headers={'User-Agent': 'k16-town/1.0'})
                d = json.loads(urllib.request.urlopen(req, timeout=240).read())
                if d.get('elements') and not d.get('remark'):
                    os.makedirs(os.path.dirname(OSM), exist_ok=True)
                    json.dump(d, open(OSM, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
                    return d
            except Exception as err:  # noqa: BLE001
                print('overpass', url, err)
        time.sleep(15)
    sys.exit('Overpass gave no data: try again later')


def las_tiles():
    """(path, header) of the scan files that reach the box."""
    from extract_town_ground import las_header
    out = []
    for p in sorted(glob.glob(os.path.join(LIDAR, '*.las'))):
        with open(p, 'rb') as fh:
            h = las_header(fh.read(375))
        a, b, c, d = h['box']
        g = [F.to_game(a + (c - a) * i / 6, b + (d - b) * j / 6) for i in range(7) for j in range(7)]
        if any(X0 < x < X1 and Z0 < z < Z1 for x, z in g):
            out.append((p, h))
    return out


def las_points(p, h):
    cb = 16 if h['fmt'] >= 6 else 15
    dt = np.dtype({'names': ['x', 'y', 'z', 'c'], 'formats': ['<i4', '<i4', '<i4', 'u1'], 'offsets': [0, 4, 8, cb], 'itemsize': h['size']})
    r = np.memmap(p, dtype=dt, mode='r', offset=h['offset'], shape=(h['count'],))
    c = np.array(r['c']) if h['fmt'] >= 6 else np.array(r['c']) & 31
    dE, dN = r['x'] * h['scale'][0] + h['off'][0] - F.E, r['y'] * h['scale'][1] + h['off'][1] - F.N
    x, z = F.x + dE * F.ex[0] + dN * F.ex[1], F.z + dE * F.ez[0] + dN * F.ez[1]
    m = (x > X0) & (x < X1) & (z > Z0) & (z < Z1)
    return x[m], z[m], (r['z'][m] * h['scale'][2] + h['off'][2] - F1), c[m]


class Scan:
    """The laser scan in grids: the ground 4 m, the roofs 1 m (the mean of the class building), the crowns 4 m."""

    def __init__(self):
        cache = os.path.join(ROOT, 'data', 'city', 'scan.npz')
        self.g, self.v = 4, 4
        files = las_tiles()
        key = ','.join(os.path.basename(p) for p, _ in files) + f'|{X0},{Z0},{X1},{Z1}'
        if os.path.exists(cache):
            d = np.load(cache)
            if str(d['key']) == key:
                self.ground, self.known, self.roof, self.crown = d['ground'], d['known'], d['roof'], d['crown']
                return
        W, H = X1 - X0, Z1 - Z0
        gn = (H // 4, W // 4)
        gs, gc = np.zeros(gn[0] * gn[1]), np.zeros(gn[0] * gn[1])
        rs, rc = np.zeros(H * W, np.float32), np.zeros(H * W, np.uint16)
        cr = np.full(gn[0] * gn[1], -999.0)
        for p, h in files:
            x, z, y, c = las_points(p, h)
            i4 = ((z - Z0) // 4).astype(int) * gn[1] + ((x - X0) // 4).astype(int)
            m = c == 2
            gs += np.bincount(i4[m], y[m], gs.size)
            gc += np.bincount(i4[m], minlength=gs.size)
            m = c == 6
            i1 = (z[m] - Z0).astype(int) * W + (x[m] - X0).astype(int)
            rs += np.bincount(i1, y[m], rs.size).astype(np.float32)
            rc += np.bincount(i1, minlength=rs.size).astype(np.uint16)
            m = c == 5
            np.maximum.at(cr, i4[m], y[m])
            print('scan', os.path.basename(p), len(x), flush=True)
        known = (gc > 0).reshape(gn)
        g = np.where(known, (gs / np.maximum(gc, 1)).reshape(gn), 0.0)
        near = ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True)
        self.ground = ndimage.gaussian_filter(g[tuple(near)], 0.7).astype(np.float32)
        self.known = known
        self.roof = np.where(rc > 0, rs / np.maximum(rc, 1), np.nan).reshape(H, W).astype(np.float32)
        self.crown = cr.reshape(gn).astype(np.float32)
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        np.savez(cache, key=key, ground=self.ground, known=self.known, roof=self.roof, crown=self.crown)

    def gy(self, x, z):
        return ndimage.map_coordinates(self.ground, [(np.atleast_1d(z) - Z0) / 4 - 0.5, (np.atleast_1d(x) - X0) / 4 - 0.5], order=1, mode='nearest')

    def roofs(self, poly):
        """(x, z, y) of the roof cells inside the outline, 0.6 m from its edge where there is room."""
        a, b, c, d = poly.bounds
        i0, i1, j0, j1 = max(0, int(a - X0)), min(X1 - X0, int(c - X0) + 1), max(0, int(b - Z0)), min(Z1 - Z0, int(d - Z0) + 1)
        if i1 <= i0 or j1 <= j0:
            return np.zeros((0, 3))
        x, z = np.meshgrid(np.arange(i0, i1) + X0 + 0.5, np.arange(j0, j1) + Z0 + 0.5)
        y = self.roof[j0:j1, i0:i1]
        inner = poly.buffer(-0.6)
        m = in_poly(inner if not inner.is_empty else poly, x, z) & ~np.isnan(y)
        return np.c_[x[m], z[m], y[m]]


def in_poly(poly, x, z):
    hit = np.zeros(x.shape, bool)
    for p in getattr(poly, 'geoms', [poly]):
        for r in [p.exterior, *p.interiors]:
            q = np.array(r.coords)
            for (ax, az), (bx, bz) in zip(q[:-1], q[1:]):
                if az != bz:
                    hit ^= ((az > z) != (bz > z)) & (x < ax + (z - az) / (bz - az) * (bx - ax))
    return hit


class Photo:
    """The orthophoto (0.25 m, sheets of 2.5 km, each with its .tfw) as a colour at a game point."""

    def __init__(self):
        Image.MAX_IMAGE_PIXELS = None
        self.sheets = []
        for p in sorted(glob.glob(os.path.join(ORTHO, 'v6-*.tfw'))):
            px, _, _, _, e, n = (float(v) for v in open(p).read().split())
            e, n = e - px / 2, n + px / 2
            with Image.open(p[:-3] + 'tif') as im:
                small = np.asarray(im.reduce(4).convert('RGB'))      # 1 m
            self.sheets.append((e, n, px * 4, small))
            print('photo', os.path.basename(p), e, n, small.shape, flush=True)

    def at(self, x, z):
        x, z = np.asarray(x, float), np.asarray(z, float)
        E = F.E + (x - F.x) * F.ex[0] + (z - F.z) * F.ez[0]
        N = F.N + (x - F.x) * F.ex[1] + (z - F.z) * F.ez[1]
        out = np.full(x.shape + (3,), np.nan)
        for e, n, px, a in self.sheets:
            c, r = ((E - e) / px).astype(int), ((n - N) / px).astype(int)
            m = (c >= 0) & (r >= 0) & (c < a.shape[1]) & (r < a.shape[0])
            out[m] = a[r[m], c[m]] / 255.0
        return out


# ---------------------------------------------------------------- the mesh

class Mesh:
    """Quads and triangles with a vertex colour; per chunk one buffer."""

    def __init__(self):
        self.chunks = {}

    def poly(self, tris, pts, colour, glow=0.0, uv=None, facade=(0, 0, 0, 0), bid=0, normal=None):
        """`pts` = [(x, y, z)], `tris` = index triples, the front is counter-clockwise seen from outside."""
        p = np.asarray(pts, float)
        if normal is None:
            a, b, c = (p[i] for i in tris[0])
            normal = np.cross(b - a, c - a)
            normal = normal / (np.linalg.norm(normal) or 1)
        k = (int((p[0, 0] - X0) // CHUNK), int((p[0, 2] - Z0) // CHUNK))
        C = self.chunks.setdefault(k, dict(n=0, P=[], N=[], C=[], U=[], U1=[], U2=[], B=[], I=[]))
        m = len(p)
        C['P'].append(p)
        C['N'].append(np.asarray(normal, float) if np.ndim(normal) == 2 else np.tile(normal, (m, 1)))
        C['C'].append(np.tile((*colour, glow), (m, 1)))
        C['U'].append(np.asarray(uv, float) if uv is not None else np.zeros((m, 2)))
        C['U1'].append(np.tile(facade[:2], (m, 1)))
        C['U2'].append(np.tile(facade[2:], (m, 1)))
        C['B'].append(np.full(m, float(bid)))
        C['I'].append(np.asarray(tris, int) + C['n'])
        C['n'] += m

    def quad(self, a, b, c, d, colour, glow=0.0, **k):
        self.poly([(0, 1, 2), (0, 2, 3)], [a, b, c, d], colour, glow, **k)

    # ---- the parts of a building
    def walls(self, ring, y0, y1, colour, glow=0.0, pitch=0.0, storey=STOREY, levels=0, bid=0):
        """The faces of a closed ring [(x, z)]; `y0`, `y1` numbers or a function of the point."""
        Y0, Y1 = (y if callable(y) else (lambda p, y=y: y) for y in (y0, y1))
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))
        if area < 0:
            ring = ring[::-1]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if L < 0.05:
                continue
            # a ring with a positive area in (x, z) runs clockwise seen from above: outside is on the right hand of a -> b
            lo, hi, ho, h1 = Y0(a), Y0(b), Y1(b), Y1(a)
            n = ((b[1] - a[1]) / L, 0.0, -(b[0] - a[0]) / L)
            self.poly([(0, 2, 1), (0, 3, 2)], [(a[0], lo, a[1]), (b[0], hi, b[1]), (b[0], ho, b[1]), (a[0], h1, a[1])], colour, glow,
                      uv=[(0, 0), (L, hi - lo), (L, ho - lo), (0, h1 - lo)], facade=(L, pitch if L > 2.2 else 0.0, storey, levels), bid=bid, normal=n)

    def lid(self, poly, y, colour, glow=0.0):
        """A level or bent roof over a shapely polygon; `y` a number or a function (x, z)."""
        for p in getattr(poly, 'geoms', [poly]):
            if p.is_empty or p.area < 0.05:
                continue
            rings = [list(p.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in p.interiors]
            v = np.array([q for r in rings for q in r])[:, :2]
            t = mapbox_earcut.triangulate_float64(v, np.cumsum([len(r) for r in rings]).astype(np.uint32)).reshape(-1, 3)
            Y = np.array([y(*q) for q in v]) if callable(y) else np.full(len(v), y)
            P = np.c_[v[:, 0], Y, v[:, 1]]
            for tri in t:
                a, b, c = P[tri]
                if np.cross(b - a, c - a)[1] < 0:
                    tri = tri[::-1]
                self.poly([(0, 1, 2)], P[tri], colour, glow)

    def box(self, cx, cz, ang, L, W, y0, y1, colour, glow=0.0, top=None, **k):
        r = rect(cx, cz, ang, L, W)
        self.walls(r, y0, y1, colour, glow, **k)
        self.lid(Polygon(r), y1, colour if top is None else top, glow)

    def gable(self, cx, cz, ang, L, W, eave, ridge, wall, roof, glow=0.0, over=0.3, hip=(False, False)):
        """A gabled or hipped roof along the long side `L`."""
        U = lambda u, v, y: (*(lambda q: (q[0], y, q[1]))(loc(cx, cz, ang, u, v)),)
        a, b = L / 2 + over * 0.6, W / 2 + over
        e = eave - over * (ridge - eave) / (W / 2)
        r0, r1 = (-a + (W / 2 if hip[0] else 0)), (a - (W / 2 if hip[1] else 0))
        if r0 > r1:
            r0 = r1 = (r0 + r1) / 2
        A, B, C, D, R0, R1 = U(-a, -b, e), U(a, -b, e), U(a, b, e), U(-a, b, e), U(r0, 0, ridge), U(r1, 0, ridge)
        up(self, [A, B, R1, R0], roof, glow)
        up(self, [C, D, R0, R1], roof, glow)
        for h, tri in ((hip[0], [D, A, R0]), (hip[1], [B, C, R1])):
            if h:
                up(self, tri, roof, glow)
            else:
                s = -1 if tri[2] is R0 else 1
                d = loc(0, 0, ang, s, 0)
                both(self, tri, wall, glow, (d[0], 0, d[1]))

    def lathe(self, x, z, prof, n, colour, glow=0.0, turn=0.0, smooth=True):
        """A turned body: `prof` = [(radius, y)] from below."""
        a = [turn + 2 * math.pi * k / n for k in range(n)]
        for (r0, y0), (r1, y1) in zip(prof, prof[1:]):
            s = math.atan2(r0 - r1, y1 - y0)
            for k in range(n):
                a0, a1 = a[k], a[(k + 1) % n]
                P = [(x + r0 * math.cos(a0), y0, z + r0 * math.sin(a0)), (x + r0 * math.cos(a1), y0, z + r0 * math.sin(a1)),
                     (x + r1 * math.cos(a1), y1, z + r1 * math.sin(a1)), (x + r1 * math.cos(a0), y1, z + r1 * math.sin(a0))]
                m = (a0 + (a1 if a1 > a0 else a1 + 2 * math.pi)) / 2
                nn = [(math.cos(q) * math.cos(s), math.sin(s), math.sin(q) * math.cos(s)) for q in ((a0, a1, a1, a0) if smooth else (m, m, m, m))]
                self.poly([(0, 2, 1), (0, 3, 2)], P, colour, glow, normal=np.array(nn))

    def beam(self, p, q, w, colour, glow=0.0):
        """A square bar from p to q."""
        p, q = np.asarray(p, float), np.asarray(q, float)
        d = (q - p) / np.linalg.norm(q - p)
        s = np.cross(d, (0, 1, 0) if abs(d[1]) < 0.95 else (1, 0, 0))
        s = s / np.linalg.norm(s) * w / 2
        t = np.cross(s, d)
        c = [s + t, -s + t, -s - t, s - t]
        for k in range(4):
            a, b = c[k], c[(k + 1) % 4]
            both(self, [p + a, p + b, q + b, q + a], colour, glow, (a + b))


def loc(cx, cz, a, u, v):
    return cx + u * math.cos(a) - v * math.sin(a), cz + u * math.sin(a) + v * math.cos(a)


def rect(cx, cz, a, L, W):
    return [loc(cx, cz, a, u, v) for u, v in ((-L / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2), (-L / 2, W / 2))]


def both(M, pts, colour, glow, out):
    """A flat face whose front looks along `out`."""
    p = np.asarray(pts, float)
    n = np.cross(p[1] - p[0], p[2] - p[0])
    if np.dot(n, out) < 0:
        p = p[::-1]
    M.poly([(0, i, i + 1) for i in range(1, len(p) - 1)], p, colour, glow)


def up(M, pts, colour, glow=0.0):
    both(M, pts, colour, glow, (0, 1, 0))


# ---------------------------------------------------------------- the houses

BRICK, SILICATE, PANEL = ['#8a4a38', '#7d4232', '#93563f'], ['#b9b3a4', '#c1bcae', '#aaa598'], ['#a5a39c', '#b3afa5', '#989a99']
PLASTER = ['#c9b283', '#d2c096', '#bfa477', '#cdb9a0', '#b99b84', '#d8cfb8', '#a9a394', '#c7a88b']
WOOD = ['#8b7450', '#6f6a4a', '#a58d5c', '#77604a', '#b9ad90', '#8d9a7e']
# the first row at the river and the known houses, by their OSM id or a point in them: the colours of Street View (the first
# match wins): (x, z, colour, windows from pitch, None = by rule)
KNOWN = json.load(open(os.path.join(ROOT, 'data', 'city', 'known.json'), encoding='utf-8'))


def outlines(osm):
    """(osm id, tags, shapely polygon) of each building of the box that the territory does not own."""
    own, idx = {b['osm'] for b in T['buildings'] if b.get('osm')}, GridIndex(60)
    for b in T['buildings']:
        idx.add(b, bbox(b['pts']))
    seen, out = set(), []
    for e in osm['elements']:
        t = e.get('tags', {})
        if 'building' not in t or e['type'] == 'node' or t['building'] in ('roof', 'ruins', 'greenhouse', 'bunker'):
            continue
        g = lambda w: [F.wgs_to_game(q['lat'], q['lon']) for q in w.get('geometry') or [] if q]
        try:
            if e['type'] == 'way':
                p = Polygon(g(e))
            else:
                shells = [Polygon(r).buffer(0) for m in e["members"] if m.get("role") == "outer" and len(r := g(m)) > 3]
                holes = [Polygon(r).buffer(0) for m in e["members"] if m.get("role") == "inner" and len(r := g(m)) > 3]
                p = unary_union(shells).difference(unary_union(holes)) if shells else Polygon()
        except ValueError:
            continue
        p = p.buffer(0).simplify(0.35)
        for q in getattr(p, 'geoms', [p]):
            if q.is_empty or q.area < 16:
                continue
            c = q.representative_point()
            if not (X0 + 30 < c.x < X1 - 30 and Z0 + 30 < c.y < Z1 - 30) or FENCE.distance(c) == 0:
                continue
            k = (round(c.x), round(c.y))
            if k in seen:
                continue
            seen.add(k)
            # the territory has tiles 320 m beyond its fence: on this bank they keep their houses
            if not CITY_SIDE.contains(c) and (e['id'] in own or any(Polygon(b['pts']).buffer(0).contains(c) for b in idx.near(c.x, c.y))):
                continue
            out.append((e['id'], t, q))
    return out


def house(M, scan, photo, oid, tags, poly):
    ring = [tuple(q) for q in list(poly.exterior.coords)[:-1]]
    holes = [[tuple(q) for q in list(r.coords)[:-1]] for r in poly.interiors]
    c = poly.representative_point()
    pts = np.array(ring)
    base = float(np.min(scan.gy(pts[:, 0], pts[:, 1])))
    R = scan.roofs(poly)
    cx, cz, ang, L, W = min_rect(ring)
    fill = poly.area / max(L * W, 1)
    kind = tags['building']
    small = poly.area < 60 or kind in ('garages', 'garage', 'shed', 'hut', 'carport')
    lv = float(tags.get('building:levels', '0').split(';')[0].replace(',', '.') or 0) if tags.get('building:levels', '0').replace('.', '').isdigit() else 0
    top = np.percentile(R[:, 2], 50) - base if len(R) > 5 else (lv * STOREY + 1 if lv else 2.6 if small else 5.5)
    if top < 1.8:
        if len(R) > 5 and not lv:
            return None                       # nothing stands there any more in the scan
        top = lv * STOREY + 1 if lv else 2.6
    # the colour of the roof from the photo, a little darker: the photo has the sun of summer
    s = R if len(R) > 5 else np.c_[pts, pts[:, :1]]
    q = photo.at(s[:, 0], s[:, 1])
    q = q[~np.isnan(q[:, 0])]
    roof = np.median(q, 0) ** 2.2 * 0.8 if len(q) else rgb('#6d6a66')
    # the shape of the roof
    eave, ridge, hip, shape, uppers = top, top, (False, False), 'flat', []
    if len(R) > 12:
        y = R[:, 2] - base
        best = None
        if fill > 0.78:
            for turn, (l, w) in ((0.0, (L, W)), (math.pi / 2, (W, L))):
                a = ang + turn
                u, v = (R[:, 0] - cx) * math.cos(a) + (R[:, 1] - cz) * math.sin(a), -(R[:, 0] - cx) * math.sin(a) + (R[:, 1] - cz) * math.cos(a)
                A = np.c_[np.abs(v), np.ones(len(v))]
                (k, y0), *_ = np.linalg.lstsq(A, y, rcond=None)
                r2 = 1 - np.var(y - A @ (k, y0)) / max(np.var(y), 1e-6)
                rise = -k * w / 2
                if rise > 0.9 and r2 > 0.45 and (best is None or r2 > best[0]):
                    ends = [y[(s_ * u > l / 2 - min(w, l) * 0.18) & (np.abs(v) < w * 0.15)] for s_ in (-1, 1)]
                    best = (r2, a, l, w, y0 - rise, y0, tuple(len(z_) > 0 and np.median(z_) < y0 - 0.55 * rise for z_ in ends))
        if best:
            shape = 'gable'
            _, ang, L, W, eave, ridge, hip = best
        else:
            lo, hi = np.percentile(y, 12), np.percentile(y, 90)
            # the lowest level that covers a good part; what stands higher on it is a part of its own
            levels = np.sort(y)
            cand = [v for v in np.arange(lo, hi + 0.5, 0.5) if np.mean(np.abs(levels - v) < 1.0) > 0.2]
            main = cand[0] if cand else np.median(y)
            tilted = np.percentile(np.abs(np.gradient(np.sort(y))), 50) if len(y) > 40 else 0
            if hi - lo > 1.4 and np.mean(np.abs(y - main) < 0.8) < 0.5 and hi - lo < 6.5 and tilted is not None:
                shape, eave, ridge = 'hipped', np.percentile(y, 8), np.percentile(y, 96)
            else:
                eave = ridge = max(2.2, float(np.median(y[np.abs(y - main) < 1.0])))
                gi, gk = (R[:, 0] - R[:, 0].min()).astype(int), (R[:, 1] - R[:, 1].min()).astype(int)
                g = np.zeros((gk.max() + 1, gi.max() + 1), bool)
                H = np.zeros(g.shape)
                H[gk, gi] = y
                g[gk, gi] = y > eave + 2.0
                lab, n = ndimage.label(ndimage.binary_closing(g))
                for j in range(1, n + 1):
                    kk, ii = np.nonzero((lab == j) & (H > 0))
                    if len(kk) < 10:
                        continue
                    a = np.c_[ii + R[:, 0].min(), kk + R[:, 1].min()]
                    u, v = (a[:, 0] - cx) * math.cos(ang) + (a[:, 1] - cz) * math.sin(ang), -(a[:, 0] - cx) * math.sin(ang) + (a[:, 1] - cz) * math.cos(ang)
                    u0, u1, v0, v1 = u.min() - 0.5, u.max() + 0.5, v.min() - 0.5, v.max() + 0.5
                    if len(kk) < 0.45 * (u1 - u0) * (v1 - v0):
                        continue
                    x_, z_ = loc(cx, cz, ang, (u0 + u1) / 2, (v0 + v1) / 2)
                    uppers.append((x_, z_, u1 - u0, v1 - v0, float(np.percentile(H[kk, ii], 60)), len(kk)))
    eave = max(2.0, float(eave))
    ridge = max(eave, float(ridge))
    levels = int(lv) if lv and abs(lv * STOREY - eave) < 4 else max(1, round((eave - 0.4) / STOREY))
    works = kind in ('industrial', 'warehouse', 'service', 'storage_tank', 'hangar', 'manufacture')
    # the colour of the wall
    if kind == 'storage_tank' or tags.get('man_made') == 'storage_tank':
        r = math.sqrt(poly.area / math.pi)
        M.lathe(c.x, c.y, [(r, base - 1), (r, base + top)], 20, rgb('#b8bab8'))
        M.lathe(c.x, c.y, [(r, base + top), (0.01, base + top + r * 0.15)], 20, rgb('#a5a7a5'))
        return dict(h=top)
    if small:
        wall, pitch = pick(BRICK[:1] + SILICATE + ['#7b7a74', '#5f5a50'], oid), 0.0
    elif works:
        wall, pitch = pick(SILICATE + PANEL + BRICK[:2], oid), 5.0
    elif shape == 'flat' and levels >= 4:
        wall, pitch = pick(SILICATE * 2 + PANEL * 2 + BRICK[:1] + ['#c6b78f'], oid), 3.1
    elif levels >= 2:
        wall, pitch = pick(PLASTER + BRICK * 2, oid), 3.0
    else:
        wall, pitch = pick(WOOD + PLASTER[:4] + SILICATE[:1], oid), 3.0
    storey = max(2.6, min(4.2, (eave - 0.4) / levels))
    for k in KNOWN:
        if poly.contains(Point(k['at'])) or poly.distance(Point(k['at'])) < 3:
            wall, pitch, storey = rgb(k['wall']), k.get('pitch', pitch), k.get('storey', storey)
            levels = max(1, round((eave - 0.4) / storey))
            if 'roof' in k:
                roof = rgb(k['roof'])
            break
    bid = oid % 4093
    f = dict(pitch=pitch, storey=storey, bid=bid)
    y0 = base - 2.0
    # the uv starts at the foot of the wall: the shader takes 2 m off (`FOOT` in city.js)
    if shape == 'gable':
        r = rect(cx, cz, ang, L, W)
        M.walls(r, y0, base + eave, wall, levels=levels, **f)
        M.gable(cx, cz, ang, L, W, base + eave, base + ridge, wall, roof, hip=hip)
    else:
        M.walls(ring, y0, base + eave, wall, levels=levels, **f)
        for h in holes:
            M.walls(h[::-1], y0, base + eave, wall, levels=0, bid=bid)
        if shape == 'hipped':
            d = 1.0
            while not poly.buffer(-d - 0.5).is_empty and d < 9:
                d += 0.5
            d = max(0.5, d - 0.5)
            inner = poly.buffer(-d, join_style='mitre')
            rim = poly.difference(inner)
            on = inner.boundary
            M.lid(rim, lambda x, z: base + (ridge if on.distance(Point(x, z)) < 0.05 else eave), roof)
            M.lid(inner, base + ridge, roof)
        else:
            M.lid(poly, base + eave, roof)
            if poly.area > 150:          # a low parapet: the edge of the roof has a line
                M.walls(ring, base + eave - 0.02, base + eave + 0.35, wall * 0.75)
        for x_, z_, a_, b_, h_, n_ in uppers:
            M.walls(rect(x_, z_, ang, a_, b_), base + eave - 0.1, base + h_, wall, levels=max(0, round((h_ - eave) / storey)) if n_ > 60 else 0, **f)
            M.lid(Polygon(rect(x_, z_, ang, a_, b_)), base + h_, roof)
    return dict(h=eave, shape=shape)


# ---------------------------------------------------------------- the landmarks (sizes from the laser scan, looks from photos)

GOLD, WHITE = rgb('#c8962e'), rgb('#e4e2da')


def onion(M, x, z, y, r, colour, glow, cross=True):
    """A dome in the shape of an onion on a drum: `y` = its foot, `r` = its largest radius."""
    M.lathe(x, z, [(0.62 * r, y), (0.95 * r, y + 0.35 * r), (r, y + 0.75 * r), (0.8 * r, y + 1.25 * r), (0.38 * r, y + 1.7 * r), (0.1 * r, y + 2.15 * r), (0.05 * r, y + 2.5 * r)], 14, colour, glow)
    if cross:
        h = 1.9 * r
        t = y + 2.4 * r
        M.beam((x, t, z), (x, t + h, z), 0.16, colour, glow)
        for k, w in ((0.72, 0.62), (0.5, 0.4)):
            d = 0.5 * h * w
            M.beam((x - d * 0.7, t + k * h, z - d * 0.7), (x + d * 0.7, t + k * h, z + d * 0.7), 0.14, colour, glow)


def boris(M):
    """The cathedral of Boris and Gleb (1905): white and light blue, 10 golden domes."""
    cx, cz, a, g = -1709.9, -3921.7, 2.534, -8.4
    wall, blue, roof, gl = rgb('#e6e4e2'), rgb('#9fb9cc'), rgb('#77848c'), 0.55
    P = lambda u, v: loc(cx, cz, a, u, v + 2)
    foot = rgb('#7a6a5e')
    def part(u0, u1, v0, v1, y0, y1, c=wall, **k):
        x, z = P((u0 + u1) / 2, (v0 + v1) / 2)
        M.walls(rect(x, z, a, u1 - u0, v1 - v0), y0, y1, c, gl, **k)
        return x, z, u1 - u0, v1 - v0
    # the aisles, the apse, the west porch; the plinth
    part(-24, 22, -12.2, 12.2, g - 2, g + 1.2, foot)
    x, z, L, W = part(-24, 22, -12, 12, g + 1.2, 1.8, pitch=4.4, storey=9.0, levels=1, bid=1)
    part(-24.1, 22.1, -12.15, 12.15, 1.2, 1.9, blue)
    for s in (-1, 1):                          # the lean-to roofs of the aisles
        A, B, C, D = P(-24, s * 12.2), P(22, s * 12.2), P(22, s * 6), P(-24, s * 6)
        up(M, [(A[0], 1.8, A[1]), (B[0], 1.8, B[1]), (C[0], 3.2, C[1]), (D[0], 3.2, D[1])], roof, 0.2)
    x, z, L, W = part(-29, -24, -6, 6, g - 1, 1.6, pitch=4.0, storey=9.0, levels=1, bid=2)
    x, z = P(-26.5, 0)
    M.gable(x, z, a, 6, 12, 1.6, 2.7, wall, roof, 0.2, hip=(True, False))
    # the nave
    x, z, L, W = part(-17, 17, -6, 6, 1.8, 7.3, pitch=3.0, storey=5.2, levels=1, bid=3)
    M.gable(x, z, a, L, W, 7.3, 9.0, wall, roof, 0.2)
    # the cube over the altar with 5 domes
    x, z, L, W = part(-25, -15.5, -5.5, 5.5, 1.8, 9.6, pitch=4.8, storey=7.0, levels=1, bid=4)
    part(-25.2, -15.3, -5.7, 5.7, 8.8, 9.7, blue)
    M.gable(x, z, a, L, W, 9.6, 10.8, wall, roof, 0.2, hip=(True, True))
    for u, v, r, y in ((-20.2, 0, 1.7, 13.0), (-23.2, -3.9, 1.15, 11.4), (-17.2, -3.9, 1.15, 11.4), (-23.2, 3.9, 1.15, 11.4), (-17.2, 3.9, 1.15, 11.4)):
        x, z = P(u, v)
        M.lathe(x, z, [(0.75 * r, 9.4), (0.7 * r, y)], 10, wall, gl)
        onion(M, x, z, y, r, GOLD, 0.9)
    # the 4 corners: a tent with a small dome
    for u, v in ((-20.5, -9), (-20.5, 9), (19, -9), (19, 9)):
        x, z = P(u, v)
        M.box(x, z, a, 6.4, 6.4, 1.8, 3.2, wall, gl)
        M.lathe(x, z, [(2.6, 3.2), (0.75, 7.0), (0.75, 8.4)], 8, blue, gl, smooth=False)
        onion(M, x, z, 8.4, 1.0, GOLD, 0.9)
    # the bell tower
    x, z = P(19, 0)
    M.box(x, z, a, 8.4, 8.4, 1.8, 8.8, wall, gl, pitch=4.2, storey=6.5, levels=1, bid=5)
    M.lathe(x, z, [(4.0, 8.8), (4.0, 14.2)], 8, wall, gl, turn=a + math.pi / 8, smooth=False)
    for k in range(8):                         # the openings of the bells
        q = a + math.pi / 4 * k
        d = (math.cos(q), math.sin(q))
        c = (x + d[0] * 3.72, z + d[1] * 3.72)
        s = (-d[1] * 0.75, d[0] * 0.75)
        both(M, [(c[0] - s[0], 10.0, c[1] - s[1]), (c[0] + s[0], 10.0, c[1] + s[1]), (c[0] + s[0], 13.0, c[1] + s[1]), (c[0], 13.7, c[1]), (c[0] - s[0], 13.0, c[1] - s[1])], rgb('#2c3338'), 0.05, (d[0], 0, d[1]))
    M.lathe(x, z, [(4.3, 14.2), (4.3, 14.7), (3.2, 16.2), (1.05, 23.4)], 8, blue, gl, turn=a + math.pi / 8, smooth=False)
    M.lathe(x, z, [(0.95, 23.4), (0.95, 25.2)], 8, wall, gl)
    onion(M, x, z, 25.2, 1.45, GOLD, 1.0)


def luther(M):
    """The cathedral of Martin Luther (1893): red brick, a slender spire of sheet metal."""
    cx, cz, a, g = -1666.2, -4098.1, 2.598, -8.9
    brick, zinc, gl = rgb('#96472f'), rgb('#7f8b95'), 0.4
    P = lambda u, v: loc(cx, cz, a, u, v)
    x, z = P(4.5, 2)
    M.walls(rect(x, z, a, 25, 12.5), g - 2, 3.7, brick, gl, pitch=4.2, storey=11, levels=1, bid=11)
    M.gable(x, z, a, 25, 12.5, 3.7, 11, brick, zinc, gl)
    for u in (-4, 1.5, 7):                     # the cross roofs of the aisle
        x, z = P(u, -5.5)
        M.walls(rect(x, z, a, 5.4, 6), g - 2, 3.7, brick, gl, pitch=4.0, storey=11, levels=1, bid=12)
        M.gable(*P(u, -4.5), a + math.pi / 2, 8, 5.4, 3.7, 7.7, brick, zinc, gl)
    x, z = P(-13, 2)
    M.walls(rect(x, z, a, 10, 10.5), g - 2, 3.7, brick, gl, pitch=3.6, storey=11, levels=1, bid=13)
    M.gable(x, z, a, 10, 10.5, 3.7, 9.3, brick, zinc, gl, hip=(True, False))
    for v, w in ((-7.5, 7.5), (9, 5)):
        x, z = P(-12, v)
        M.walls(rect(x, z, a, 7, w), g - 2, -3.6, brick, gl)
        M.gable(x, z, a, 7, w, -3.6, 0.4, brick, zinc, gl, hip=(True, True))
    x, z = P(12.5, -5)                         # the tower
    M.walls(rect(x, z, a, 6.8, 6.8), g - 2, 15.6, brick, gl, pitch=3.4, storey=8.2, levels=3, bid=14)
    for t in (0, math.pi / 2):
        M.gable(x, z, a + t, 6.8, 6.8, 15.6, 20.6, brick, zinc, gl, over=0.1)
    M.lathe(x, z, [(3.0, 17.5), (1.9, 24.0), (0.12, 38.6)], 8, zinc, 0.55, smooth=False)
    M.beam((x, 38.4, z), (x, 41.2, z), 0.2, GOLD, 0.6)
    M.beam((x - 0.7, 40.2, z), (x + 0.7, 40.2, z), 0.18, GOLD, 0.6)


def catholic(M):
    """The church of the Virgin Mary (1905): white, two towers with black tops."""
    cx, cz, a, g = -1645.3, -4223.4, -0.548, -6.0
    wall, roof, black, gl = rgb('#e8e8e6'), rgb('#7c858c'), rgb('#22262a'), 0.55
    P = lambda u, v: loc(cx, cz, a, u, v)
    x, z = P(-0.5, 0)
    M.walls(rect(x, z, a, 27, 26), g - 2, 3.9, wall, gl, pitch=5.2, storey=8.4, levels=1, bid=21)
    for s in (-1, 1):
        A, B, C, D = P(-14, s * 13.3), P(13, s * 13.3), P(13, s * 7.6), P(-14, s * 7.6)
        up(M, [(A[0], 3.9, A[1]), (B[0], 3.9, B[1]), (C[0], 6.6, C[1]), (D[0], 6.6, D[1])], roof, 0.2)
    x, z = P(-2.5, 0)
    M.walls(rect(x, z, a, 35, 15.4), g - 2, 11.2, wall, gl, pitch=5.2, storey=14, levels=1, bid=22)
    M.gable(x, z, a, 35, 15.4, 11.2, 16.0, wall, roof, gl)
    x, z = P(15.5, 0)                          # the apse with its half dome
    M.lathe(x, z, [(5.9, g - 2), (5.9, 6.8)], 16, wall, gl)
    M.lathe(x, z, [(6.1, 6.8), (5.6, 8.8), (4.3, 10.6), (2.3, 11.8), (0.05, 12.3)], 16, roof, 0.3)
    x, z = P(14, 0)
    M.lathe(x, z, [(0.9, 16), (0.9, 18), (0.05, 19.3)], 8, wall, gl)
    for v in (-8.9, 8.9):
        x, z = P(-18, v)
        M.walls(rect(x, z, a, 7.6, 7.6), g - 2, 28.5, wall, gl, pitch=3.8, storey=9.6, levels=3, bid=23)
        for y, d in ((11.0, 8.4), (19.4, 8.4), (28.4, 8.2)):
            M.box(x, z, a, d, d, y, y + 0.7, wall, gl)
        M.box(x, z, a, 6.6, 6.6, 29.1, 31.0, wall, gl)
        M.lathe(x, z, [(3.6, 31.0), (1.5, 33.0), (1.0, 34.4), (1.5, 35.6), (0.9, 37.0), (0.3, 39.6), (0.08, 41.5)], 10, black, 0.12)
        M.beam((x, 41.0, z), (x, 45.0, z), 0.16, black, 0.1)
        M.beam((x - 0.6, 43.6, z), (x + 0.6, 43.6, z), 0.14, black, 0.1)


def believers(M):
    """The church of the Old Believers in Jaunbūve: brick, a cupola over the hall and a bell tower."""
    cx, cz, a, g = -1931.6, -4096.5, 2.6, -4.4
    wall, roof, gl = rgb('#a45a3f'), rgb('#6f8a76'), 0.35
    P = lambda u, v: loc(cx, cz, a, u, v)
    x, z = P(-3.5, 0)
    M.walls(rect(x, z, a, 26, 20), g - 2, 9.2, wall, gl, pitch=3.8, storey=6.4, levels=2, bid=31)
    M.gable(x, z, a, 26, 20, 9.2, 13.4, wall, roof, 0.2, hip=(True, True))
    x, z = P(-6.8, 0)
    M.lathe(x, z, [(3.0, 11.5), (3.0, 17.6)], 8, wall, gl, turn=a + math.pi / 8, smooth=False)
    M.lathe(x, z, [(3.4, 17.6), (0.6, 19.6), (0.6, 20.4)], 8, roof, 0.2, turn=a + math.pi / 8, smooth=False)
    onion(M, x, z, 20.4, 0.95, GOLD, 0.8)
    x, z = P(12.5, 0)
    M.walls(rect(x, z, a, 8.2, 7.2), g - 2, 18.0, wall, gl, pitch=3.8, storey=6.8, levels=3, bid=32)
    M.lathe(x, z, [(5.4, 18.0), (0.8, 20.2), (0.8, 21.2)], 4, roof, 0.2, turn=a + math.pi / 4, smooth=False)
    onion(M, x, z, 21.2, 1.1, GOLD, 0.9)


def chimney(M, x, z, g, h, r0, r1, colour, bands=False):
    n = 9
    for k in range(n):
        y0, y1 = g + h * k / n, g + h * (k + 1) / n
        a, b = r0 + (r1 - r0) * k / n, r0 + (r1 - r0) * (k + 1) / n
        M.lathe(x, z, [(a, y0 - (2 if k == 0 else 0)), (b, y1)], 14, rgb('#a33a2c') if bands and k >= n - 5 and (n - k) % 2 else rgb('#d6d3cc') if bands and k >= n - 5 else colour)
    M.lathe(x, z, [(r1, g + h), (0.05, g + h)], 14, rgb('#151413'))


def tv_tower(M):
    """The radio and TV tower (205 m): a lattice in red and white, guy-less, with a platform at 90 m."""
    cx, cz, a, g = -1982.4, -3704.6, 2.886, -7.8
    prof = [(0, 9.0), (18, 7.0), (40, 4.9), (64, 3.3), (90, 2.2), (120, 1.6), (161, 1.0)]
    for k, ((h0, w0), (h1, w1)) in enumerate(zip(prof, prof[1:])):
        n = max(2, round((h1 - h0) / (3.0 * (w0 + w1) / 2 + 3)))
        for j in range(n):
            f0, f1 = j / n, (j + 1) / n
            y0, y1 = g + h0 + (h1 - h0) * f0, g + h0 + (h1 - h0) * f1
            a0, a1 = w0 + (w1 - w0) * f0, w0 + (w1 - w0) * f1
            c = rgb('#b23a2a') if int((y0 - g) // 23) % 2 == 0 else rgb('#dedbd4')
            A, B = ([loc(cx, cz, a, s * w, t * w) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for w in (a0, a1))
            t = 0.55 if h0 < 60 else 0.36
            for q in range(4):
                p = (q + 1) % 4
                M.beam((A[q][0], y0, A[q][1]), (B[q][0], y1, B[q][1]), t, c)
                M.beam((A[q][0], y0, A[q][1]), (B[p][0], y1, B[p][1]), t * 0.6, c)
                M.beam((A[p][0], y0, A[p][1]), (B[q][0], y1, B[q][1]), t * 0.6, c)
                M.beam((B[q][0], y1, B[q][1]), (B[p][0], y1, B[p][1]), t * 0.6, c)
    M.box(cx, cz, a, 7.5, 7.5, g + 89, g + 91.5, rgb('#c9c6be'))
    M.lathe(cx, cz, [(0.7, g + 161), (0.55, g + 180), (0.25, g + 205)], 8, rgb('#b23a2a'))
    return [(cx, g + h, cz) for h in (205, 161, 91, 45)]


def rail_bridge(M):
    """The railway bridge at the fortress: 3 through trusses with crossed diagonals on 2 stone piers."""
    cx, cz, a = -3279.5, -1721.1, 1.169
    grey, stone = rgb('#a3abb0'), rgb('#8b8379')
    P = lambda u, v, y: (*(lambda q: (q[0], y, q[1]))(loc(cx, cz, a, u, v)),)
    LOW, HIGH = -15.0, -1.8
    for u0, u1, n in ((-141.0, -43.4, 9), (-42.6, 47.6, 8), (48.4, 127.0, 7)):
        d = (u1 - u0) / n
        for v in (-3.3, 3.0):
            M.beam(P(u0, v, LOW), P(u1, v, LOW), 0.75, grey)
            M.beam(P(u0, v, HIGH), P(u1, v, HIGH), 0.7, grey)
            for u in (u0, u1):
                M.beam(P(u, v, LOW), P(u, v, HIGH), 0.6, grey)
            for k in range(n):
                p, q = u0 + d * k, u0 + d * (k + 1)
                M.beam(P(p, v, LOW), P(q, v, HIGH), 0.42, grey)
                M.beam(P(p, v, HIGH), P(q, v, LOW), 0.42, grey)
                m = (p + q) / 2
                M.beam(P(m, v, (LOW + HIGH) / 2), P(m, v, HIGH), 0.26, grey)
                M.beam(P(m, v, (LOW + HIGH) / 2), P(m, v, LOW), 0.26, grey)
        for k in range(n + 1):                 # the cross beams, above and below
            u = u0 + d * k
            M.beam(P(u, -3.3, LOW), P(u, 3.0, LOW), 0.45, grey)
            M.beam(P(u, -3.3, HIGH), P(u, 3.0, HIGH), 0.35, grey)
            if k in (0, n):
                M.beam(P(u, -3.3, -8), P(u, 3.0, HIGH), 0.3, grey)
                M.beam(P(u, 3.0, -8), P(u, -3.3, HIGH), 0.3, grey)
                M.beam(P(u, -3.3, -8), P(u, 3.0, -8), 0.35, grey)
        x, _, z = P((u0 + u1) / 2, -0.15, 0)
        M.box(x, z, a, u1 - u0, 5.2, -14.9, -14.5, rgb('#4b423a'))
        for v in (-0.91, 0.61):
            M.beam(P(u0, v, -14.35), P(u1, v, -14.35), 0.12, rgb('#7a5b48'))
    for u in (-43, 48):
        x, _, z = P(u, -0.2, 0)
        M.box(x, z, a, 5.2, 12.5, -31, -16.2, stone)
        for s in (-1, 1):
            x, _, z = P(u, -0.2 + s * 6.2, 0)
            M.lathe(x, z, [(2.7, -31), (2.6, -17.0), (0.05, -16.6)], 10, stone)
    for u, w in ((-145.5, 9), (131.5, 9)):
        x, _, z = P(u, -0.2, 0)
        M.box(x, z, a, w, 9, -28, -15.4, stone)


def road_bridge(M):
    """Vienības tilts: 4 spans of steel girders on 3 stone piers, a curved deck, a lamp each 38 m on both sides."""
    cx, cz, a = -1618.8, -2213.2, 0.629
    steel, edge, stone = rgb('#93a0a8'), rgb('#b9b5a8'), rgb('#7d6c58')
    P = lambda u, v, y: (*(lambda q: (q[0], y, q[1]))(loc(cx, cz, a, u, v)),)
    top = lambda u: -12.1 - 3.3 * (abs(u) / 165) ** 1.9
    piers = (-78, 0, 77)
    US = np.linspace(-166, 164, 56)
    deep = lambda u: 1.9 + 1.1 * max(0.0, 1 - min(abs(u - p) for p in piers) / 26)
    for u0, u1 in zip(US, US[1:]):
        y0, y1 = top(u0), top(u1)
        up(M, [P(u0, -7.6, y0), P(u1, -7.6, y1), P(u1, 7.6, y1), P(u0, 7.6, y0)], rgb('#4d4d4c'))
        for s in (-1, 1):
            o = (*(lambda q: (q[0], 0, q[1]))(loc(0, 0, a, 0, s)),)
            both(M, [P(u0, s * 7.75, y0 - 0.75), P(u1, s * 7.75, y1 - 0.75), P(u1, s * 7.75, y1 + 0.12), P(u0, s * 7.75, y0 + 0.12)], edge, 0.0, o)
            both(M, [P(u0, s * 6.4, y0 - 0.7 - deep(u0)), P(u1, s * 6.4, y1 - 0.7 - deep(u1)), P(u1, s * 6.4, y1 - 0.7), P(u0, s * 6.4, y0 - 0.7)], steel, 0.0, o)
            # the railing: its top and a post each 1.5 m
            M.beam(P(u0, s * 7.6, y0 + 1.15), P(u1, s * 7.6, y1 + 1.15), 0.12, steel)
            M.beam(P(u0, s * 7.6, y0 + 0.3), P(u1, s * 7.6, y1 + 0.3), 0.08, steel)
            for k in range(4):
                u = u0 + (u1 - u0) * k / 4
                M.beam(P(u, s * 7.6, top(u) + 0.1), P(u, s * 7.6, top(u) + 1.15), 0.09, steel)
        both(M, [P(u0, -6.4, y0 - 0.7 - deep(u0)), P(u1, -6.4, y1 - 0.7 - deep(u1)), P(u1, 6.4, y1 - 0.7 - deep(u1)), P(u0, 6.4, y0 - 0.7 - deep(u0))], steel * 0.6, 0.0, (0, -1, 0))
    for p in piers:
        x, _, z = P(p, 0, 0)
        M.box(x, z, a, 4.6, 17, -31, top(p) - 3.75, stone)
        for s in (-1, 1):
            x, _, z = P(p, s * 8.5, 0)
            M.lathe(x, z, [(3.1, -31), (2.3, top(p) - 3.75), (0.05, top(p) - 3.7)], 10, stone)
    for u, w in ((-168, 6), (166, 6)):
        x, _, z = P(u, 0, 0)
        M.box(x, z, a, w, 15.4, -27, top(u), edge)
    lamps = []
    for u in (-152, -115, -78, -40, -1, 38, 77, 114, 150):
        for s in (-1, 1):
            y = top(u)
            M.beam(P(u, s * 7.3, y), P(u, s * 7.3, y + 8.8), 0.18, steel)
            M.beam(P(u, s * 7.3, y + 8.8), P(u, s * 5.2, y + 9.8), 0.14, steel)
            lamps.append(P(u, s * 5.2, y + 9.7))
    return lamps


# OSM ids of the outlines that a model of its own replaces
MODELS = {88592954: boris, 88592806: luther, 88592868: catholic, 129571412: believers}
SKIP = {778910828}


# ---------------------------------------------------------------- the output

def write_glb(M, ground, path):
    gltf = dict(asset=dict(version='2.0', generator='build_city.py'), scene=0, scenes=[dict(nodes=[])], nodes=[], meshes=[], accessors=[], bufferViews=[],
                materials=[dict(name='city'), dict(name='city_ground')], buffers=[])
    data = bytearray()

    def acc(a, kind, target, norm=False):
        a = np.ascontiguousarray(a)
        ct = {np.dtype('f4'): 5126, np.dtype('u4'): 5125, np.dtype('i1'): 5120, np.dtype('u1'): 5121}[a.dtype]
        while len(data) % 4:
            data.append(0)
        gltf['bufferViews'].append(dict(buffer=0, byteOffset=len(data), byteLength=a.nbytes, target=target))
        data.extend(a.tobytes())
        d = dict(bufferView=len(gltf['bufferViews']) - 1, componentType=ct, count=len(a) if kind != 'SCALAR' else a.size, type=kind)
        if norm:
            d['normalized'] = True
        if kind == 'VEC3' and ct == 5126:
            d['min'], d['max'] = a.min(0).tolist(), a.max(0).tolist()
        gltf['accessors'].append(d)
        return len(gltf['accessors']) - 1

    def add(name, material, attrs, idx):
        gltf['meshes'].append(dict(name=name, primitives=[dict(attributes=attrs, indices=acc(idx.astype('<u4').ravel(), 'SCALAR', 34963), material=material)]))
        gltf['nodes'].append(dict(name=name, mesh=len(gltf['meshes']) - 1))
        gltf['scenes'][0]['nodes'].append(len(gltf['nodes']) - 1)

    f4 = lambda v: np.concatenate(v).astype('<f4')
    tris = 0
    for (i, j), C in sorted(M.chunks.items()):
        N = np.concatenate(C['N'])
        I = np.concatenate(C['I'])
        tris += len(I)
        add(f'city_{i}_{j}', 0, dict(POSITION=acc(f4(C['P']), 'VEC3', 34962), NORMAL=acc(N.astype('<f4'), 'VEC3', 34962), COLOR_0=acc(f4(C['C']), 'VEC4', 34962),
            TEXCOORD_0=acc(f4(C['U']), 'VEC2', 34962), TEXCOORD_1=acc(f4(C['U1']), 'VEC2', 34962), TEXCOORD_2=acc(f4(C['U2']), 'VEC2', 34962),
            _FEATURE_ID_0=acc(f4(C['B']), 'SCALAR', 34962)), I)
    P, N, U, I = ground
    add('ground', 1, dict(POSITION=acc(P.astype('<f4'), 'VEC3', 34962), NORMAL=acc(N.astype('<f4'), 'VEC3', 34962), TEXCOORD_0=acc(U.astype('<f4'), 'VEC2', 34962)), I)
    gltf['buffers'] = [dict(byteLength=len(data))]
    js = json.dumps(gltf, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    data.extend(b'\0' * (-len(data) % 4))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as fh:
        fh.write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(data)) + struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(data), 0x004E4942) + data)
    print(f'{path}: {len(M.chunks)} chunks, {tris} triangles, ground {len(I)}, {os.path.getsize(path) // 1024} KiB')


def river_ring(osm):
    """The water of the box (shapely), from the multipolygons and the ways of OSM."""
    from extract_town import chain_rings
    out = []
    for e in osm['elements']:
        if e.get('tags', {}).get('natural') != 'water':
            continue
        if e['type'] == 'way':
            r = [F.wgs_to_game(q['lat'], q['lon']) for q in e['geometry']]
            if len(r) > 3:
                out.append(Polygon(r).buffer(0))
        elif e['type'] == 'relation':
            shells = [Polygon(r).buffer(0) for r in chain_rings([m for m in e['members'] if m.get('role') == 'outer'])]
            holes = [Polygon(r).buffer(0) for r in chain_rings([m for m in e['members'] if m.get('role') == 'inner'])]
            if shells:
                out.append(unary_union(shells).difference(unary_union(holes)))
    return unary_union(out).intersection(sbox(X0, Z0, X1, Z1))


def ground_mesh(scan, water):
    """A grid of 20 m where the territory has no tiles or the city owns the bank; the river bed lies under the water."""
    S = 20
    xs, zs = np.arange(X0, X1 + 1, S, float), np.arange(Z0, Z1 + 1, S, float)
    X, Z = np.meshgrid(xs, zs)
    Y = scan.gy(X.ravel(), Z.ravel()).reshape(X.shape)
    big = MultiPolygon([p for p in getattr(water, 'geoms', [water]) if p.area > 200000])
    wet = in_poly(big, X, Z)
    Y = np.where(wet, WATER - 2.5, np.maximum(Y, WATER + 0.25))
    keep = lambda p: CITY_SIDE.contains(p) or FENCE.distance(p) > 300
    I, n = [], len(xs)
    for k in range(len(zs) - 1):
        for i in range(n - 1):
            if keep(Point(xs[i] + S / 2, zs[k] + S / 2)):
                a, b, c, d = k * n + i, k * n + i + 1, (k + 1) * n + i + 1, (k + 1) * n + i
                I += [(a, d, c), (a, c, b)]
    gz, gx = np.gradient(Y, S)
    N = np.dstack([-gx, np.ones_like(gx), -gz])
    N /= np.linalg.norm(N, axis=2, keepdims=True)
    U = np.dstack([(X - X0) / (X1 - X0), (Z - Z0) / (Z1 - Z0)])
    I = np.array(I)
    used, inv = np.unique(I, return_inverse=True)
    return np.dstack([X, Y, Z]).reshape(-1, 3)[used], N.reshape(-1, 3)[used], U.reshape(-1, 2)[used], inv.reshape(-1, 3), big


def trees(scan, solid, water):
    """[(x, z, y, height)]: the highest crown of each patch, the patches as wide as the tree is high."""
    g = np.kron(scan.ground, np.ones((1, 1)))
    h = np.where(scan.crown > -900, scan.crown - g, 0)
    order = np.argsort(-h, axis=None)
    taken = np.zeros(h.shape, bool)
    out = []
    for q in order:
        k, i = divmod(int(q), h.shape[1])
        H = h[k, i]
        if H < 4.5:
            break
        if taken[k, i] or H > 38:
            continue
        r = 1 if H < 11 else 2
        x, z = X0 + 4 * i + 2 + 1.6 * (h01(q, 1) - 0.5), Z0 + 4 * k + 2 + 1.6 * (h01(q, 2) - 0.5)
        p = Point(x, z)
        if FENCE.distance(p) == 0:
            continue
        near = solid.near(x, z)
        if any(s.contains(p) for s in near):
            continue
        taken[max(0, k - r):k + r + 1, max(0, i - r):i + r + 1] = True
        out.append((x, z, g[k, i], H))
    return out


def lamps(osm, scan):
    """The street lamps by rule: one side of each street, each 36 m."""
    out = []
    for e in osm['elements']:
        hw = e.get('tags', {}).get('highway')
        if e['type'] != 'way' or not hw or e['tags'].get('bridge'):
            continue
        gap = 34 if hw in ('primary', 'secondary', 'tertiary', 'trunk', 'motorway') else 48
        pts = [F.wgs_to_game(q['lat'], q['lon']) for q in e['geometry']]
        s = gap * h01(e['id'])
        for a, b in zip(pts, pts[1:]):
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            while s < L:
                t = s / L
                x, z = a[0] + (b[0] - a[0]) * t - (b[1] - a[1]) / L * 4.5, a[1] + (b[1] - a[1]) * t + (b[0] - a[0]) / L * 4.5
                p = Point(x, z)
                if X0 < x < X1 and Z0 < z < Z1 and (CITY_SIDE.contains(p) or FENCE.distance(p) > 320):
                    out.append((x, float(scan.gy(x, z)[0]) + (9.0 if gap == 34 else 7.0), z, 1.0 if gap == 34 else 0.6))
                s += gap
            s -= L
    return out


def main():
    osm = load_osm('--refresh' in sys.argv)
    scan, photo = Scan(), Photo()
    M = Mesh()
    solid = GridIndex(80)
    n, shapes = 0, {}
    for oid, tags, poly in outlines(osm):
        solid.add(poly.buffer(1.5), poly.bounds)
        if oid in SKIP:
            continue
        if oid in MODELS:
            MODELS[oid](M)
            continue
        r = house(M, scan, photo, oid, tags, poly)
        if r:
            n += 1
            shapes[r.get('shape', 'tank')] = shapes.get(r.get('shape', 'tank'), 0) + 1
    print(f'houses {n}: {shapes}')
    red = tv_tower(M)
    # the chimneys of OSM, with the height of the scan where it saw them
    for e in osm['elements']:
        t = e.get('tags', {})
        if t.get('man_made') != 'chimney' or e['type'] != 'node':
            continue
        x, z = F.wgs_to_game(e['lat'], e['lon'])
        if not (X0 < x < X1 and Z0 < z < Z1):
            continue
        g = float(scan.gy(x, z)[0])
        k, i = int((z - Z0) // 4), int((x - X0) // 4)
        seen = scan.crown[max(0, k - 2):k + 3, max(0, i - 2):i + 3].max() - g
        h = max(seen, float(t.get('height', 0)) * 0.95, 14)
        big = h > 60
        chimney(M, x, z, g, h, 3.6 if big else 1.2, 2.2 if big else 0.8, rgb('#a39a8c') if big else rgb('#8a4a38'), bands=big)
        if big:
            red += [(x, g + h + 0.5, z), (x, g + h * 0.6, z)]
    rail_bridge(M)
    bridge = road_bridge(M)
    water = river_ring(osm)
    P, N, U, I, big = ground_mesh(scan, water)
    write_glb(M, (P, N, U, I), GLB)
    os.makedirs(OUT, exist_ok=True)
    # the ground from above, 2.5 m a texel, in the colours of October (the photo is from a summer)
    W, H = 2048, round(2048 * (Z1 - Z0) / (X1 - X0))
    x, z = np.meshgrid(X0 + (np.arange(W) + 0.5) * (X1 - X0) / W, Z0 + (np.arange(H) + 0.5) * (Z1 - Z0) / H)
    c = sum(np.nan_to_num(photo.at(x + dx, z + dz), nan=0.33) for dx in (-0.8, 0.8) for dz in (-0.8, 0.8)) / 4
    green = np.clip((c[..., 1] - (c[..., 0] + c[..., 2]) / 2) * 9, 0, 1)[..., None]
    c = c * (1 - green) + green * (c.mean(2, keepdims=True) * np.array([0.98, 0.92, 0.46]))
    Image.fromarray((np.clip(c, 0, 1) * 255).astype(np.uint8)).save(os.path.join(OUT, 'ground.webp'), quality=72)
    TR = trees(scan, solid, water)
    LP = [(*p, 1.0) for p in bridge] + lamps(osm, scan)
    rows = [np.array([(x, y, z, h) for x, z, y, h in TR]), np.array(LP), np.array([(*p, 1.0) for p in red])]
    with open(os.path.join(OUT, 'city.bin'), 'wb') as fh:
        for r in rows:                         # x, y, z in decimetres, the height or the strength in 1/10
            fh.write(np.rint(r * 10).astype('<i4').clip(-65535, 65535).astype('<i4').tobytes())
    hull = lambda p: [[round(v, 1) for v in q] for q in p]
    json.dump(dict(trees=len(TR), lamps=len(LP), beacons=len(red), box=[X0, Z0, X1, Z1], water=WATER, river=hull(RIVER),
                   rings=[[round(v, 1) for q in list(p.simplify(3).exterior.coords)[:-1] for v in q] for p in big.geoms]),
              open(os.path.join(OUT, 'city.json'), 'w'), separators=(',', ':'))
    print(f'trees {len(TR)}, lamps {len(LP)}, beacons {len(red)}')


if __name__ == '__main__':
    main()
