#!/usr/bin/env python3
"""Every tree, bush and hedge of the territory, measured in the airborne laser scan of Latvia (LGIA, open data, CC BY 4.0):
data/detail/greenery/<i>_<j>.json for each tile with houses or fields.

    uv run --no-project --with numpy --with scipy --with shapely --with jsonschema python tools/street/greenery.py [--tiles i,j[;...]]

The scan gives the place, the height and the crown; the kind comes later from the photos (yards.py). A row:
    trees  [x, z, height, crown radius]    from TREE metres on
    shrubs [x, z, height, radius]          lower
    hedges {line [[x, z], ...], h, w}      a low, narrow, long strip of green
"""
import argparse, collections, concurrent.futures, json, math, os, sys, urllib.request
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import route  # noqa: E402
from geo import Frame  # noqa: E402

LAS = os.path.join(os.path.dirname(ROOT), '.street', 'las')
URL = 'https://s3.storage.pub.lvdc.gov.lv/lgia-opendata/las/2443/{}.las'
OUT = os.path.join(ROOT, 'data', 'detail', 'greenery')
CELL, TREE, LOW = 0.5, 2.6, 0.7           # m: a cell of the canopy; from here on it is a tree; below it is grass
PAD = 12.0                                # m round a tile, so that a crown at its edge is whole


def sheets():
    """name -> LKS-92 box (1 x 1 km) of each scan file of the map sheet 2443."""
    from extract_town_ground import las_header
    cache = os.path.join(LAS, 'extents.json')
    if os.path.exists(cache):
        return json.load(open(cache))
    def probe(n):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL.format(n), headers={'Range': 'bytes=0-374'}), timeout=60) as r:
                return n, las_header(r.read())['box']
        except urllib.error.HTTPError:
            return n, None
    names = [f'2443-{a}{b}-{c}{d}' for a in range(1, 6) for b in range(1, 6) for c in range(1, 6) for d in range(1, 6)]
    with concurrent.futures.ThreadPoolExecutor(16) as ex:
        box = {n: b for n, b in ex.map(probe, names) if b}
    os.makedirs(LAS, exist_ok=True)
    json.dump(box, open(cache, 'w'))
    return box


def points(name, frame):
    """(x, z, height above the sea, class) in the game frame: ground and green (3-5)."""
    from extract_town_ground import las_header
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
    x0, z0 = frame.to_game(0, 0)
    (ax, az), (bx, bz) = frame.to_game(1, 0), frame.to_game(0, 1)
    ox, oz = frame.to_game(650000.0, 190000.0)          # the frame is a turn and a shift: exact near its middle
    out = []
    for i in range(0, len(p), 2_000_000):                 # in parts: a file is 6 million points, the machine has other work
        q = np.array(p[i:i + 2_000_000])
        c = q['c'] if new else q['c'] & 0x1f
        k = (c >= 2) & (c <= 5)
        q, c = q[k], c[k]
        dE, dN = q['x'] * h['scale'][0] + h['off'][0] - 650000.0, q['y'] * h['scale'][1] + h['off'][1] - 190000.0
        out.append((ox + dE * (ax - x0) + dN * (bx - x0), oz + dE * (az - z0) + dN * (bz - z0), q['z'] * h['scale'][2] + h['off'][2], c))
    return tuple(np.concatenate([o[k] for o in out]).astype(np.uint8 if k == 3 else np.float32) for k in range(4))


def canopy(x, z, y, c, box):
    """(height of the green above the ground, height of its lowest beam) in cells of CELL."""
    from scipy import ndimage as nd
    nx, nz = int((box[2] - box[0]) / CELL), int((box[3] - box[1]) / CELL)
    ix, iz = ((x - box[0]) / CELL).astype(int), ((z - box[1]) / CELL).astype(int)
    k = (ix >= 0) & (iz >= 0) & (ix < nx) & (iz < nz)
    ix, iz, y, c = ix[k], iz[k], y[k], c[k]
    g = np.full((nz, nx), np.inf)
    np.minimum.at(g, (iz[c == 2], ix[c == 2]), y[c == 2])
    if not np.isfinite(g).any():
        return np.zeros((nz, nx)), np.zeros((nz, nx))
    near = nd.distance_transform_edt(~np.isfinite(g), return_distances=False, return_indices=True)
    g = nd.gaussian_filter(g[tuple(near)], 2)
    top = np.zeros((nz, nx))
    v = c > 2
    np.maximum.at(top, (iz[v], ix[v]), y[v] - g[iz[v], ix[v]])
    low = np.full((nz, nx), 99.0)
    up = v & (y - g[iz, ix] > 0.5)                 # grass under a wire is no crown
    np.minimum.at(low, (iz[up], ix[up]), y[up] - g[iz[up], ix[up]])
    top[top > 45] = 0                              # a bird, a wire
    holes = nd.median_filter(top, 3)               # a cell between two beams
    return np.where(top == 0, holes, top), low


def mask(town, box):
    """True where a building, a carriageway or water is: no green begins there."""
    from PIL import Image, ImageDraw
    nx, nz = int((box[2] - box[0]) / CELL), int((box[3] - box[1]) / CELL)
    im = Image.new('1', (nx, nz))
    d = ImageDraw.Draw(im)
    T = lambda p: ((p[0] - box[0]) / CELL, (p[1] - box[1]) / CELL)
    for b in town.near_house.near(*box):
        d.polygon([T(p) for p in b['pts']], fill=1, outline=1)
    for r in town.near_road.near(*box):
        d.line([T(p) for p in r['pts']], fill=1, width=max(1, int((r['width'] - 1) / CELL)))
    return np.array(im)


def find(top, low_beam, busy, box):
    from scipy import ndimage as nd
    from shapely.geometry import MultiPoint
    at = lambda j, i: (box[0] + (i + 0.5) * CELL, box[1] + (j + 0.5) * CELL)
    soft = nd.gaussian_filter(top, 1.0)
    # tree tops: the highest cell in a window that grows with the height
    trees, tops = [], np.zeros(top.shape, bool)
    for lo, hi, win in ((TREE, 5, 2.0), (5, 9, 3.0), (9, 15, 4.2), (15, 50, 5.4)):
        n = int(win / CELL) | 1
        tops |= (soft == nd.maximum_filter(soft, footprint=disk(n))) & (nd.maximum_filter(top, 3) >= lo) & (nd.maximum_filter(top, 3) < hi)
    tops &= ~busy
    mark, n = nd.label(tops)
    if n:
        J, I = np.nonzero(tops)
        high = nd.maximum_filter(top, 3)[J, I]
        # each cell of the crowns belongs to its nearest top
        dist, (nj, ni) = nd.distance_transform_edt(~tops, sampling=CELL, return_indices=True)
        own = (top > np.maximum(TREE * 0.6, 0.35 * nd.maximum_filter(top, 3)[nj, ni])) & (dist < 7)
        foot = nd.minimum_filter(low_beam, 5)[J, I]
        size = collections.Counter((nj[own] * top.shape[1] + ni[own]).tolist())
        for j, i, h, f in zip(J, I, high, foot):
            a = size.get(int(j) * top.shape[1] + int(i), 0) * CELL * CELL
            # a single beam is a pole; nothing under a top below 11 m is a wire or the edge of a roof, not a crown
            r = math.sqrt(a / math.pi)
            if a >= 1.5 and not (f > 0.5 * h and (h < 11 or r < 2)) and not (h > 6 and r < 1.3):
                trees.append((*at(j, i), float(h), float(np.clip(math.sqrt(a / math.pi), 0.7, 7))))
        crown = own | (dist < 1.0)
    else:
        crown = np.zeros(top.shape, bool)
    low = (top > LOW) & (top < TREE + 0.6) & ~crown & ~busy
    low = nd.binary_opening(nd.binary_closing(low, iterations=1), iterations=1) | (low & (nd.uniform_filter(low.astype(float), 3) > 0.45))
    lab, n = nd.label(low, np.ones((3, 3)))
    shrubs, hedges = [], []
    for k, sl in enumerate(nd.find_objects(lab), 1):
        part = lab[sl] == k
        area = part.sum() * CELL * CELL
        if area < 0.75:
            continue
        J, I = np.nonzero(part)
        J, I = J + sl[0].start, I + sl[1].start
        P = np.array([at(j, i) for j, i in zip(J, I)])
        h = float(np.percentile(top[J, I], 80))
        rect = MultiPoint(P).minimum_rotated_rectangle.buffer(CELL / 2, join_style=2)
        q = list(rect.exterior.coords)
        a, b = sorted((math.dist(q[0], q[1]), math.dist(q[1], q[2])))
        if b >= 5 and a <= 2.4 and area > 0.45 * a * b:            # long and narrow
            long = 0 if math.dist(q[0], q[1]) > math.dist(q[1], q[2]) else 1
            m = lambda u, v: ((u[0] + v[0]) / 2, (u[1] + v[1]) / 2)
            ends = (m(q[3], q[0]), m(q[1], q[2])) if long == 0 else (m(q[0], q[1]), m(q[2], q[3]))
            hedges.append(dict(line=[[round(v, 1) for v in e] for e in ends], h=round(h, 1), w=round(max(0.6, area / b), 1)))
            continue
        left = np.ones(len(P), bool)                                # bushes of at most 1.6 m fill the patch
        H = top[J, I]
        while left.any():
            t = np.flatnonzero(left)[np.argmax(H[left])]
            near = left & (np.hypot(*(P - P[t]).T) < 1.6)
            if near.sum() >= 2:
                shrubs.append((*P[near].mean(0), float(H[t]), float(np.clip(math.sqrt(near.sum() * CELL * CELL / math.pi), 0.4, 1.6))))
            left &= ~near
    return trees, shrubs, hedges


def disk(n):
    r = np.arange(n) - n // 2
    return np.hypot(*np.meshgrid(r, r)) <= n / 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tiles')
    a = ap.parse_args()
    town, frame, box = route.Town(), Frame(), sheets()
    town.near_house = route.GridIndex(50)
    for b in town.houses:
        town.near_house.add(b, route.bbox(b['pts']))
    x0, z0 = town.tiles['x0'], town.tiles['z0']
    todo = [tuple(map(int, t.split(','))) for t in a.tiles.split(';')] if a.tiles else sorted({tuple(t) for b in json.load(open(route.BLOCKS, encoding='utf-8'))['blocks'] for t in b['tiles']})
    os.makedirs(OUT, exist_ok=True)
    keep, total = collections.OrderedDict(), collections.Counter()
    for i, j in todo:
        r = (x0 + i * 256, z0 + j * 256, x0 + (i + 1) * 256, z0 + (j + 1) * 256)
        w = (r[0] - PAD, r[1] - PAD, r[2] + PAD, r[3] + PAD)
        E, N = zip(*[frame.to_lks(x, z) for x in w[::2] for z in w[1::2]])
        parts = []
        for n, b in box.items():
            if b[0] < max(E) and b[2] > min(E) and b[1] < max(N) and b[3] > min(N):
                if n in keep:
                    keep.move_to_end(n)
                else:
                    keep[n] = points(n, frame)
                    while len(keep) > 2:                        # a file is 6 million points
                        keep.popitem(last=False)
                x, z, y, c = keep[n]
                k = (x > w[0]) & (x < w[2]) & (z > w[1]) & (z < w[3])
                parts.append((x[k], z[k], y[k], c[k]))
        if not parts:
            print(f'{i},{j}: no scan')
            continue
        top, low = canopy(*(np.concatenate(v) for v in zip(*parts)), w)
        trees, shrubs, hedges = find(top, low, mask(town, w), w)
        here = lambda p: r[0] <= p[0] < r[2] and r[1] <= p[1] < r[3]
        row = lambda q: [round(q[0], 1), round(q[1], 1), round(q[2], 1), round(q[3], 1)]
        doc = dict(tile=[i, j], trees=[row(t) for t in trees if here(t)], shrubs=[row(t) for t in shrubs if here(t)],
                   hedges=[h for h in hedges if here([sum(p[q] for p in h['line']) / 2 for q in (0, 1)])])
        json.dump(doc, open(os.path.join(OUT, f'{i}_{j}.json'), 'w'), separators=(',', ':'))
        for q in ('trees', 'shrubs', 'hedges'):
            total[q] += len(doc[q])
        print(f'{i},{j}: {len(doc["trees"])} trees, {len(doc["shrubs"])} shrubs, {len(doc["hedges"])} hedges', flush=True)
    print(f'{len(todo)} tiles: {dict(total)}')


if __name__ == '__main__':
    main()
