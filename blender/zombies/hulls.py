"""The outer shape of the vehicles of the game in the space of a vehicle (x right, y up, -z ahead), from car.glb and btr.glb: the clips of the dead on
a vehicle (on_cars.py) lay their hands and feet on it. The files are unpacked with tools/unpack.mjs of Kalkune, in data/glb/cars."""
import os

import numpy as np

from .glb import Glb
from . import quat as Q

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'data', 'glb', 'cars')
STEP = .02           # m


class Hull:
    """The triangles of a vehicle. `skip` = parts of names of nodes that are inside or that turn away."""

    def __init__(self, name, skip=()):
        g = Glb(os.path.join(DIR, name + '.glb'))
        tris = []

        def walk(i, R, at):
            n = g.nodes[i]
            q = np.array(n.get('rotation', (0, 0, 0, 1)), float)
            w = np.array([q[3], q[0], q[1], q[2]])
            R2 = Q.mul(R, w)
            at2 = at + Q.rot(R, np.array(n.get('translation', (0, 0, 0)), float))
            if 'mesh' in n and not any(s in n.get('name', '') for s in skip):
                for p in g.j['meshes'][n['mesh']]['primitives']:
                    v = np.asarray(g.array(p['attributes']['POSITION']), float) * np.array(n.get('scale', (1, 1, 1)), float)
                    v = Q.rot(np.broadcast_to(R2, (len(v), 4)), v) + at2
                    f = g.array(p['indices']).reshape(-1, 3) if 'indices' in p else np.arange(len(v)).reshape(-1, 3)
                    tris.append(v[f])
            for c in n.get('children', ()):
                walk(c, R2, at2)
        kids = {c for n in g.nodes for c in n.get('children', ())}
        for i in range(len(g.nodes)):
            if i not in kids:
                walk(i, np.array([1., 0, 0, 0]), np.zeros(3))
        self.t = np.concatenate(tris)
        self.lo, self.hi = self.t.min((0, 1)), self.t.max((0, 1))
        self._top = self._map = self._shell = None

    def hits(self, o, d):
        """The distances at which the ray from `o` along `d` meets the triangles, the nearest first."""
        a, b, c = self.t[:, 0], self.t[:, 1], self.t[:, 2]
        e1, e2 = b - a, c - a
        p = np.cross(d, e2)
        det = (e1 * p).sum(1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
        s = o - a
        u = (s * p).sum(1) * inv
        q = np.cross(s, e1)
        v = (q @ d) * inv
        t = (e2 * q).sum(1) * inv
        return np.sort(t[ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t > 1e-6)])

    def top(self, x, z, below=9.0):
        """The highest surface over (x, z), or under the height `below`; nan = none."""
        if below > self.hi[1]:
            if self._map is None:
                self._map = self.heights(np.arange(self.lo[0] - .02, self.hi[0] + .03, .01), np.arange(self.lo[2] - .02, self.hi[2] + .03, .01))
            i, k = round((x - self.lo[0] + .02) * 100), round((z - self.lo[2] + .02) * 100)
            return self._map[i, k] if 0 <= i < self._map.shape[0] and 0 <= k < self._map.shape[1] else np.nan
        t = self.hits(np.array([x, below, z], float), np.array([0., -1, 0]))
        return below - t[0] if len(t) else np.nan

    def heights(self, xs, zs):
        """The highest surface over each point of a grid."""
        top = np.full((len(xs), len(zs)), np.nan)
        n = np.cross(self.t[:, 1] - self.t[:, 0], self.t[:, 2] - self.t[:, 0])
        for i in np.nonzero(np.abs(n[:, 1]) > 1e-9)[0]:
            p = self.t[i]
            x0, x1 = np.searchsorted(xs, (p[:, 0].min(), p[:, 0].max()))
            z0, z1 = np.searchsorted(zs, (p[:, 2].min(), p[:, 2].max()))
            if x0 == x1 or z0 == z1:
                continue
            X, Z = np.meshgrid(xs[x0:x1], zs[z0:z1], indexing='ij')
            u = ((p[2, 0] - p[1, 0]) * (Z - p[1, 2]) - (p[2, 2] - p[1, 2]) * (X - p[1, 0]))
            v = ((p[0, 0] - p[2, 0]) * (Z - p[2, 2]) - (p[0, 2] - p[2, 2]) * (X - p[2, 0]))
            w = ((p[1, 0] - p[0, 0]) * (Z - p[0, 2]) - (p[1, 2] - p[0, 2]) * (X - p[0, 0]))
            ok = ((u >= 0) & (v >= 0) & (w >= 0)) | ((u <= 0) & (v <= 0) & (w <= 0))
            Y = p[0, 1] - (n[i, 0] * (X - p[0, 0]) + n[i, 2] * (Z - p[0, 2])) / n[i, 1]
            top[x0:x1, z0:z1] = np.where(ok, np.fmax(top[x0:x1, z0:z1], Y), top[x0:x1, z0:z1])
        return top

    def solid(self, cell=.03):
        """The closed body as distances: `depth(points)` = m that a point is inside of it (0 = outside)."""
        from scipy import ndimage
        if self._top is None:
            pad = .3
            xs, zs = np.arange(self.lo[0] - pad, self.hi[0] + pad, cell), np.arange(self.lo[2] - pad, self.hi[2] + pad, cell)
            ys = np.arange(-.3, 3.2, cell)
            top = self.heights(xs, zs)
            self.xs, self.zs, self.ys = xs, zs, ys
            self._top = top
            inside = np.nan_to_num(top, nan=-9.)[:, :, None] > ys
            self._depth = ndimage.distance_transform_edt(inside, sampling=cell) - .5 * cell * inside
            self._cell = cell
        return self

    def depth(self, p):
        from scipy import ndimage
        self.solid()
        q = np.stack([(p[..., 0] - self.xs[0]) / self._cell, (p[..., 2] - self.zs[0]) / self._cell, (p[..., 1] - self.ys[0]) / self._cell])
        return ndimage.map_coordinates(self._depth, q.reshape(3, -1), order=1, mode='constant').reshape(p.shape[:-1])

    def shell(self, p, cell=.03):
        """As `depth`, but what is under the sills and the plates is free: a column is full from its lowest surface to its highest one."""
        from scipy import ndimage
        self.solid()
        if self._shell is None:
            t = self.t
            self.t = t * (1, -1, 1)
            low = -self.heights(self.xs, self.zs)
            self.t = t
            full = (np.nan_to_num(self._top, nan=-9.)[:, :, None] > self.ys) & (np.nan_to_num(low, nan=9.)[:, :, None] < self.ys)
            self._shell = ndimage.distance_transform_edt(full, sampling=cell) - .5 * cell * full
        q = np.stack([(p[..., 0] - self.xs[0]) / cell, (p[..., 2] - self.zs[0]) / cell, (p[..., 1] - self.ys[0]) / cell])
        return ndimage.map_coordinates(self._shell, q.reshape(3, -1), order=1, mode='constant').reshape(p.shape[:-1])

    def out(self, p, e=.03):
        """The way out of the body at each point, a unit vector."""
        g = np.stack([self.depth(p - np.eye(3)[k] * e) - self.depth(p + np.eye(3)[k] * e) for k in range(3)], -1)
        return Q.unit(g)
