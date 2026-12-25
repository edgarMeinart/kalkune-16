#!/usr/bin/env python3
"""The measured layers of the roads in the game frame: laser scan and orthophotos (LGIA, open data) as rasters on the disk.

    uv run --no-project --with numpy --with scipy --with pillow python tools/street/road_rasters.py [--tiles i,j[;...]]

They stay in <workspace>/.street/roads/ outside git. `Rasters().sample(layer, x, z)` reads them; a tile is made on the first
use. Layers, one byte for each cell if not said otherwise:
    rgb   0.25 m, 3 bands, 2016-2018        nir   0.25 m, near infrared of the same years (0 = no picture)
    inten 0.5 m, the mean strength of the laser echo of the ground, equal between the flight lines (0 = no echo)
    high  0.5 m, float32: the height of the ground above the sea
    over  0.5 m, decimetres of the highest echo above the ground (255 = 25.5 m or more)
`loose_<i>_<j>.npy`: the echoes that are neither ground nor house, for poles and wires.
"""
import argparse, collections, json, math, os, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
from geo import Frame  # noqa: E402

STREET = os.path.join(os.path.dirname(ROOT), '.street')
OUT, LAS, ORTHO = os.path.join(STREET, 'roads'), os.path.join(STREET, 'las'), os.path.join(STREET, 'ortho')
S3 = 'https://s3.storage.pub.lvdc.gov.lv/lgia-opendata/'
X0, Z0, COLS, ROWS, SIDE = -4352, -2304, 29, 22, 256
LAYERS = {'rgb': (0.25, np.uint8, 3), 'nir': (0.25, np.uint8, 1), 'inten': (0.5, np.uint8, 1), 'high': (0.5, np.float32, 1), 'over': (0.5, np.uint8, 1)}
LOOSE = np.dtype([('x', '<f4'), ('z', '<f4'), ('h', '<f4'), ('c', 'u1'), ('n', 'u1'), ('i', '<u2')])


def fetch(url, path):
    import urllib.request
    print('download', url, flush=True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part = f'{path}.{os.getpid()}.part'
    urllib.request.urlretrieve(url, part)
    os.replace(part, path)


def sheet(E, N):
    """The name of the 2.5 km orthophoto sheet: squares of 5 km from (650000, 175000), quarters SW, SE, NW, NE."""
    return f'2443-{int((N - 175000) // 5000) + 1}{int((E - 650000) // 5000) + 1}_{1 + int(E % 5000 >= 2500) + 2 * int(N % 5000 >= 2500)}'


class Sheets:
    """Orthophoto sheets of 10000 x 10000 pixels as memory maps: (height, width, 3) through the 512 px tiles of the file."""

    def __init__(self, prefix, folder):
        self.prefix, self.folder, self.open = prefix, folder, {}

    def get(self, name):
        if name not in self.open:
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = None
            path = os.path.join(ORTHO, f'{self.prefix}{name}.tif')
            if not os.path.exists(path):
                fetch(f'{S3}{self.folder}/2443/{name}.tif', path)
            with Image.open(path) as im:
                t = im.tag_v2
                if t.get(259, 1) != 1 or 324 not in t:
                    raise SystemExit(f'{path}: not an uncompressed tiled TIFF')
                self.open[name] = (np.memmap(path, np.uint8, 'r'), np.array(t[324]), t[322], t[323], im.width, im.height)
        return self.open[name]

    def pixels(self, E, N):
        """The bands at LKS-92 points (arrays): bilinear is not worth it at 0.25 m."""
        out = np.zeros((*E.shape, 3), np.uint8)
        key = (E // 2500).astype(int) * 10000 + (N // 2500).astype(int)
        for k in np.unique(key):
            m = key == k
            e0, n0 = (k // 10000) * 2500, (k % 10000) * 2500
            data, offs, tw, th, w, h = self.get(sheet(e0, n0))
            c, r = np.clip(((E[m] - e0) / 0.25).astype(int), 0, w - 1), np.clip(((n0 + 2500 - N[m]) / 0.25).astype(int), 0, h - 1)
            across = (w + tw - 1) // tw
            at = offs[(r // th) * across + c // tw] + ((r % th) * tw + c % tw) * 3
            out[m] = np.stack([data[at + b] for b in range(3)], -1)
        return out


def scan_sheets(frame, box):
    """The names of the scan files of a box of the game frame."""
    import greenery
    E, N = zip(*[frame.to_lks(x, z) for x in box[::2] for z in box[1::2]])
    return [n for n, b in greenery.sheets().items() if b[0] < max(E) and b[2] > min(E) and b[1] < max(N) and b[3] > min(N)]


class Scan:
    """The echoes of a scan file in the game frame: x, z, y (height above the sea), i (strength), c (class), n (number of echoes)."""
    keep = collections.OrderedDict()

    @classmethod
    def get(cls, name, frame):
        if name in cls.keep:
            cls.keep.move_to_end(name)
            return cls.keep[name]
        from extract_town_ground import las_header
        path = os.path.join(LAS, name + '.las')
        if not os.path.exists(path):
            fetch(f'{S3}las/2443/{name}.las', path)
        with open(path, 'rb') as f:
            h = las_header(f.read(375))
        new = h['fmt'] >= 6
        dt = np.dtype({'names': ['x', 'y', 'z', 'i', 'r', 'c', 's'], 'formats': ['<i4', '<i4', '<i4', '<u2', 'u1', 'u1', '<u2'],
                       'offsets': [0, 4, 8, 12, 14, 16 if new else 15, 20 if new else 18], 'itemsize': h['size']})
        q = np.memmap(path, dt, 'r', h['offset'], (h['count'],))
        x0, z0 = frame.to_game(0, 0)
        (ax, az), (bx, bz) = frame.to_game(1, 0), frame.to_game(0, 1)
        ox, oz = frame.to_game(650000.0, 190000.0)
        out = np.zeros(len(q), [('x', '<f4'), ('z', '<f4'), ('y', '<f4'), ('i', '<u2'), ('c', 'u1'), ('n', 'u1'), ('s', '<u2')])
        for k in range(0, len(q), 2_000_000):
            p, o = np.array(q[k:k + 2_000_000]), slice(k, k + 2_000_000)
            dE, dN = p['x'] * h['scale'][0] + h['off'][0] - 650000.0, p['y'] * h['scale'][1] + h['off'][1] - 190000.0
            out['x'][o], out['z'][o] = ox + dE * (ax - x0) + dN * (bx - x0), oz + dE * (az - z0) + dN * (bz - z0)
            out['y'][o], out['i'][o], out['s'][o] = p['z'] * h['scale'][2] + h['off'][2], p['i'], p['s']
            out['c'][o], out['n'][o] = p['c'] if new else p['c'] & 31, (p['r'] >> 4) & 15 if new else (p['r'] >> 3) & 7
        g = out['c'] == 2                                       # one strength for all flight lines: the median of the ground = 150
        gain = np.ones(65536, np.float32)
        for s in np.unique(out['s']):
            i = out['i'][g & (out['s'] == s)]
            if len(i) > 5000:
                gain[s] = 150 / max(1.0, float(np.median(i)))
        out['i'] = np.minimum(out['i'] * gain[out['s']], 65535)
        cls.keep[name] = out
        while len(cls.keep) > 2:
            cls.keep.popitem(last=False)
        return out


class Rasters:
    def __init__(self):
        os.makedirs(OUT, exist_ok=True)
        self.frame, self.map = Frame(), {}
        self.rgb, self.cir = Sheets('v6-', 'ortofoto_rgb_v6'), Sheets('cir6-', 'ortofoto_cir_v6')
        for n, (cell, kind, bands) in LAYERS.items():
            path, shape = os.path.join(OUT, n + '.bin'), (int(ROWS * SIDE / cell), int(COLS * SIDE / cell), *((bands,) if bands > 1 else ()))
            self.map[n] = np.memmap(path, kind, 'r+' if os.path.exists(path) else 'w+', shape=shape)
        self.built = {tuple(t) for t in json.load(open(os.path.join(ROOT, 'data', 'town', 'town.json'), encoding='utf-8'))['tiles']['built']}
        self.done = {f[5:-4] for f in os.listdir(OUT) if f.startswith('loose')}

    def tile(self, i, j):
        """Makes the layers of a tile, if they are not there."""
        if f'_{i}_{j}' in self.done or (i, j) not in self.built:        # beyond the territory nothing is known
            return
        from scipy import ndimage as nd
        print(f'layers of tile {i},{j}', flush=True)
        x0, z0 = X0 + i * SIDE, Z0 + j * SIDE
        # pictures
        n = SIDE * 4
        x, z = np.meshgrid(x0 + (np.arange(n) + 0.5) / 4, z0 + (np.arange(n) + 0.5) / 4)
        E, N = self.frame.to_lks(x, z)
        self.map['rgb'][j * n:(j + 1) * n, i * n:(i + 1) * n] = self.rgb.pixels(E, N)
        self.map['nir'][j * n:(j + 1) * n, i * n:(i + 1) * n] = self.cir.pixels(E, N)[..., 0]
        # scan, with 4 m of the neighbours for the filters
        box = (x0 - 4, z0 - 4, x0 + SIDE + 4, z0 + SIDE + 4)
        P = []
        for name in scan_sheets(self.frame, box):
            q = Scan.get(name, self.frame)
            P.append(q[(q['x'] > box[0]) & (q['x'] < box[2]) & (q['z'] > box[1]) & (q['z'] < box[3])])
        P = np.concatenate(P)
        m = int((SIDE + 8) * 2)
        cell = ((P['z'] - box[1]) * 2).astype(int).clip(0, m - 1) * m + ((P['x'] - box[0]) * 2).astype(int).clip(0, m - 1)
        g = (P['c'] == 2) | (P['c'] == 9)                       # 9: the deck of a bridge
        soft = lambda v, s: nd.gaussian_filter(v.reshape(m, m).astype(np.float64), s, truncate=3)
        cnt = np.bincount(cell[g], minlength=m * m)
        mean = lambda v, s: soft(np.bincount(cell[g], v[g], m * m), s) / np.maximum(soft(cnt, s), 1e-6)
        w = soft(cnt, 0.8)
        first = P['n'] <= 1                                     # one of several echoes is weaker: it says nothing about the ground
        g1 = g & first
        c1 = soft(np.bincount(cell[g1], minlength=m * m), 0.6)
        it = soft(np.bincount(cell[g1], np.minimum(P['i'][g1], 255), m * m), 0.6) / np.maximum(c1, 1e-6)
        hi = mean(P['y'], 0.8)
        far = nd.distance_transform_edt(w < 0.02, return_distances=False, return_indices=True)
        hi = hi[tuple(far)]
        over = np.zeros(m * m, np.float32)
        h = P['y'] - hi.ravel()[cell]
        np.maximum.at(over, cell, np.clip(h, 0, 25.5))
        cut = (slice(8, -8), slice(8, -8))
        s = SIDE * 2
        at = (slice(j * s, (j + 1) * s), slice(i * s, (i + 1) * s))
        self.map['inten'][at] = np.where(c1 > 0.03, np.clip(it, 1, 255), 0)[cut]
        self.map['high'][at], self.map['over'][at] = hi[cut], np.round(over.reshape(m, m) * 10)[cut]
        k = (P['c'] != 2) & (P['c'] != 9) & (P['c'] != 6) & (P['c'] != 7) & (h > 0.3) & (h < 30)
        k &= (P['x'] >= x0) & (P['x'] < x0 + SIDE) & (P['z'] >= z0) & (P['z'] < z0 + SIDE)
        L = np.zeros(k.sum(), LOOSE)
        L['x'], L['z'], L['h'], L['c'], L['n'], L['i'] = P['x'][k], P['z'][k], h[k], P['c'][k], P['n'][k], np.minimum(P['i'][k], 65535)
        path = os.path.join(OUT, f'loose_{i}_{j}.npy')
        for a in self.map.values():
            a.flush()
        np.save(path + '.part.npy', L)
        os.replace(path + '.part.npy', path)
        self.done.add(f'_{i}_{j}')

    def box(self, x0, z0, x1, z1):
        for i in range(int((x0 - X0) // SIDE), int((x1 - X0) // SIDE) + 1):
            for j in range(int((z0 - Z0) // SIDE), int((z1 - Z0) // SIDE) + 1):
                self.tile(i, j)

    def along(self, P, pad):
        """The tiles of a line (n, 2) and of `pad` metres on each side."""
        cells = set()
        for dx in (-pad, pad):
            for dz in (-pad, pad):
                cells |= set(zip(((P[:, 0] + dx - X0) // SIDE).astype(int).tolist(), ((P[:, 1] + dz - Z0) // SIDE).astype(int).tolist()))
        for t in order(cells):
            self.tile(*t)

    def sample(self, layer, x, z):
        """The values at points (arrays, inside the tile grid); `box` first."""
        a, cell = self.map[layer], LAYERS[layer][0]
        return a[np.clip(((np.asarray(z) - Z0) / cell).astype(int), 0, a.shape[0] - 1), np.clip(((np.asarray(x) - X0) / cell).astype(int), 0, a.shape[1] - 1)]

    def loose(self, x0, z0, x1, z1):
        out = [np.load(os.path.join(OUT, f'loose_{i}_{j}.npy')) for i in range(int((x0 - X0) // SIDE), int((x1 - X0) // SIDE) + 1)
               for j in range(int((z0 - Z0) // SIDE), int((z1 - Z0) // SIDE) + 1) if f'_{i}_{j}' in self.done]
        p = np.concatenate(out) if out else np.zeros(0, LOOSE)
        return p[(p['x'] >= x0) & (p['x'] < x1) & (p['z'] >= z0) & (p['z'] < z1)]


class Old:
    """The orthophoto of 2010-2011 (0.5 m) in the game frame, for all built tiles."""

    def __init__(self, r):
        n, path = SIDE * 2, os.path.join(OUT, 'old.bin')
        fresh = not os.path.exists(path)
        self.map = np.memmap(path, np.uint8, 'w+' if fresh else 'r', shape=(ROWS * n, COLS * n, 3))
        if not fresh:
            return
        name, sheet = None, None
        cells = []
        for i, j in r.built:
            x, z = np.meshgrid(X0 + i * SIDE + (np.arange(n) + 0.5) / 2, Z0 + j * SIDE + (np.arange(n) + 0.5) / 2)
            E, N = r.frame.to_lks(x, z)
            cells += [((int(e), int(q)), i, j) for e, q in {(e // 2500, q // 2500) for e, q in zip(E[::15, ::15].ravel(), N[::15, ::15].ravel())} | {(E[a, b] // 2500, N[a, b] // 2500) for a in (0, -1) for b in (0, -1)}]
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        for (e, q), i, j in sorted(set(cells)):
            if name != sheet(e * 2500, q * 2500):
                name = sheet(e * 2500, q * 2500)
                path = os.path.join(ORTHO, name + '.tif')
                if not os.path.exists(path):
                    fetch(f'{S3}ortofoto_rgb_v4/2443/{name}.tif', path)
                sheet = np.asarray(Image.open(path).convert('RGB'))
            x, z = np.meshgrid(X0 + i * SIDE + (np.arange(n) + 0.5) / 2, Z0 + j * SIDE + (np.arange(n) + 0.5) / 2)
            E, N = r.frame.to_lks(x, z)
            m = (E // 2500 == e) & (N // 2500 == q)
            row, col = ((q * 2500 + 2500 - N[m]) / 0.5).astype(int), ((E[m] - e * 2500) / 0.5).astype(int)
            self.map[j * n:(j + 1) * n, i * n:(i + 1) * n][m] = sheet[row.clip(0, 4999), col.clip(0, 4999)]
        self.map.flush()

    def sample(self, X, Z):
        a = self.map
        return a[((np.asarray(Z) - Z0) * 2).astype(int).clip(0, a.shape[0] - 1), ((np.asarray(X) - X0) * 2).astype(int).clip(0, a.shape[1] - 1)]


def order(tiles):
    """The tiles in rows of the scan files: a file is read once."""
    f = Frame()
    def key(t):
        E, N = f.to_lks(X0 + t[0] * SIDE + 128, Z0 + t[1] * SIDE + 128)
        return int(N // 1000), int(E // 1000) if int(N // 1000) % 2 else -int(E // 1000), t
    return sorted(tiles, key=key)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tiles')
    a = ap.parse_args()
    built = [tuple(t) for t in json.load(open(os.path.join(ROOT, 'data', 'town', 'town.json'), encoding='utf-8'))['tiles']['built']]
    todo = [tuple(map(int, t.split(','))) for t in a.tiles.split(';')] if a.tiles else built
    r = Rasters()
    for k, t in enumerate(order(todo)):
        r.tile(*t)
        print(f'{k + 1}/{len(todo)} {t[0]},{t[1]}', flush=True)


if __name__ == '__main__':
    main()
