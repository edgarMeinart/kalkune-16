"""The street of a detail tile (AGENTS.md section 2s): the real road surface (ruts, potholes, gravel, slabs, puddles),
the road decals, the fences, the bushes, the wires and the things along the railway. build_detail.py calls
`build_street` for each tile and `build_parts` / `decal_atlas` for detail_parts.glb. Input: the ground of the published
tile (tools/town_ground.mjs), data/town/town.json, data/detail/street/<i>_<j>.json, data/detail/spec/<bid>.json.

The road surface. The triangles of the base ground that belong to a road segment with a surface of its own go (`gcut`),
a finer mesh takes their place. Its outer border has exactly the vertices of the base ground: the relief fades to 0
there, so there is neither a gap nor a step. The faces of one region never lie over each other: a puddle, a pothole or
the grass between two ruts is a part of the one surface with another material, not a face on top of it. Only decals
lie on the ground; no two of them overlap.

All coordinates are in the game frame (x, y up, z). Self-check and pictures of tiles:
  blender -b -P blender/detail_street.py -- [--render DIR] [--street FILE] i,j [i,j ...]
"""
import json
import math
import os
import sys
import zlib
from collections import defaultdict
from types import SimpleNamespace

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STREET = os.path.join(os.path.dirname(ROOT), '.street')
BUDGET = 100000                 # triangles of the street of a tile: roads, fields, yards
DETAIL = 60000                  # what the decals share with the rest: a tile does not get more of them
RELIEF = 0.12                   # the largest difference to the base ground
DITCH = 0.50                    # the depth of a ditch in a field
CLEAR = 0.12                    # no new vertex nearer to the border of a region
CROSS, ALONG = 0.25, 0.5        # the grid of a road with relief; a road without relief: twice as wide
SEG = 25.0
GRASS, ASPHALT, DIRT = 'k16_town_grass', 'k16_town_asphalt', 'k16_town_dirt'
RD, ST, DECAL = 'k16_dt_rd_', 'k16_dt_st_', 'k16_dt_decal'
# metres per repeat of the texture of a material
TILE_M = {'st_film': 1.0, 'asphalt': 2.1, 'asphalt_old': 2.5, 'gravel': 2.0, 'dirt': 3.0, 'mud': 2.0, 'concrete_slab': 2.0, 'sett': 1.5, 'puddle': 4.0, 'paver': 1.6, 'curb': 1.0, 'tar': 2.0,
          'st_wood': 1.0, 'st_metal': 1.0, 'st_concrete': 2.0, 'st_brick': 1.0, 'st_mesh': 0.5, 'st_wire': 1.0,
          'k16_dt_ex_brick_old': 1.0, 'k16_dt_ex_boards_v': 1.2, 'k16_dt_ex_metal': 1.5, 'st_hay': 1.0, 'st_rust': 1.0, 'st_sign': 1.0, 'st_lamp': 1.0, 'stubble': 1.5, 'ploughed': 1.4, 'winter': 1.5,
          GRASS: 2.5, ASPHALT: 2.1, DIRT: 3.0, 'k16_town_pavement': 1.0, 'k16_town_ballast': 1.5, 'k16_town_curb': 2.5,
          'k16_sands_road': 2.6, 'k16_sands_turf': 3.0, 'k16_sands_cliff': 2.6, 'k16_sands_sand': 4.2}
PRIORITY = {'main': 4, 'street': 3, 'service': 2, 'track': 1, 'path': 0}
# the linear colours of the new surfaces in damp October light; the vertex colour = colour / mean of the picture
TONE = {'asphalt': (0.085, 0.080, 0.075), 'asphalt_old': (0.125, 0.120, 0.112), 'gravel': (0.215, 0.195, 0.165), 'dirt': (0.150, 0.112, 0.076), 'mud': (0.085, 0.063, 0.044),
        'concrete_slab': (0.330, 0.315, 0.290), 'sett': (0.170, 0.160, 0.150), 'puddle': (0.030, 0.030, 0.028)}
# the loose roads as the photos of 2011 show them: dry sand, warm and lighter than the grass (the sky of the game makes them bluer)
LOOSE = {'gravel': (0.465, 0.312, 0.176), 'dirt': (0.385, 0.224, 0.112)}
EDGE = (0.128, 0.115, 0.062)    # grass that ends in soil: what autumn.js makes of the grass at the border of two materials
SOFT = (RD_DIRT, RD_MUD, RD_GRAVEL) = tuple('k16_dt_rd_' + n for n in ('dirt', 'mud', 'gravel'))
PAVED = -3                      # the tag of the ground that detail_pave.py makes
LAID = -4                       # the same triangles in another material, cut along a line (detail_drone_west.lay)
VERGE = 0.24                    # m: the strip where the ground of a road changes into grass
# the tag `surface` of OpenStreetMap -> the surface of a road without a photo
OSM_SURFACE = {'asphalt': 'asphalt', 'paved': 'asphalt', 'gravel': 'gravel', 'fine_gravel': 'gravel', 'compacted': 'gravel', 'pebblestone': 'gravel',
               'dirt': 'dirt', 'ground': 'dirt', 'sand': 'dirt', 'grass': 'dirt_grass', 'sett': 'sett', 'unhewn_cobblestone': 'sett',
               'concrete': 'concrete_slab', 'concrete:plates': 'concrete_slab'}
SLAB = 3.0                      # the length of a road slab; two slabs lie side by side


# ============================================================================= helpers

def h01(*parts):
    return zlib.crc32(':'.join(str(p) for p in parts).encode()) / 2 ** 32


def mix01(*parts):
    """As h01, for a row of things. The CRC alone gives (…, 1, 'x'), (…, 2, 'x'), (…, 3, 'x') nearly the same number."""
    v = zlib.crc32(':'.join(str(p) for p in parts).encode())
    for m in (0x85EBCA6B, 0xC2B2AE35):
        v = ((v ^ v >> 15) * m) & 0xFFFFFFFF
    return (v ^ v >> 16) / 2 ** 32


_means = {}


def mean_of(material):
    """The mean linear colour of the picture of a k16_dt_* material (detail_tex.py writes the list)."""
    path = os.path.join(ROOT, 'blender', 'tex', 'detail', 'means.json')
    stamp = os.path.getmtime(path) if os.path.exists(path) else 0
    if _means.get('stamp') != stamp:
        _means.clear()
        _means.update(json.load(open(path)) if stamp else {}, stamp=stamp)
    return np.array(_means.get(material.replace('k16_dt_', ''), (0.5, 0.5, 0.5)), np.float64)


def pool_ring(x, z, ux, uz, a, b, seed):
    """The outline of a puddle: a round, uneven shape with half axes a along (ux, uz) and b across."""
    n = max(14, int(2 * math.pi * math.sqrt((a * a + b * b) / 2) / 0.2))
    out = []
    for q in range(n):
        t = 2 * math.pi * q / n
        k = 0.86 + 0.09 * math.sin(2 * t + 6.28 * h01(seed, 1)) + 0.05 * math.sin(3 * t + 6.28 * h01(seed, 2))
        c, d = a * k * math.cos(t), b * k * math.sin(t)
        out.append((x + ux * c - uz * d, z + uz * c + ux * d))
    return out


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _hash2(ix, iz, seed):
    h = (ix.astype(np.int64) * 374761393 + iz.astype(np.int64) * 668265263 + seed * 2147483647) & 0xffffffff
    h = ((h ^ (h >> 13)) * 1274126177) & 0xffffffff
    return ((h ^ (h >> 16)) & 0xffffffff) / 2 ** 32


def noise(x, z=0.0, seed=0):
    """Value noise 0..1 with a cell of 1."""
    x, z = np.broadcast_arrays(np.asarray(x, np.float64), np.asarray(z, np.float64))
    ix, iz = np.floor(x), np.floor(z)
    tx, tz = smooth(x - ix), smooth(z - iz)
    a, b = _hash2(ix, iz, seed), _hash2(ix + 1, iz, seed)
    c, d = _hash2(ix, iz + 1, seed), _hash2(ix + 1, iz + 1, seed)
    return (a * (1 - tx) + b * tx) * (1 - tz) + (c * (1 - tx) + d * tx) * tz


def in_poly(poly, x, z):
    x, z = np.asarray(x, np.float64), np.asarray(z, np.float64)
    hit = np.zeros(np.broadcast(x, z).shape, bool)
    for (ax, az), (bx, bz) in zip(poly, list(poly[1:]) + [poly[0]]):
        if az != bz:
            hit ^= ((az > z) != (bz > z)) & (x < ax + (z - az) / (bz - az) * (bx - ax))
    return hit


def seg_dist(P, A, B, reach=None):
    """The distance of each point to the nearest of the segments A-B; reach: distances from there on are all `reach`."""
    best = np.full(len(P), np.inf if reach is None else reach)
    if not len(A) or not len(P):
        return best
    if reach is not None and len(P) * len(A) > 30000:
        # by squares of 8 m: only the segments that can be near enough
        lo, hi = np.minimum(A, B) - reach, np.maximum(A, B) + reach
        cell = np.floor(P / 8.0).astype(np.int64)
        key = cell[:, 0] * 1000003 + cell[:, 1]
        order = np.argsort(key, kind='stable')
        starts = np.nonzero(np.diff(key[order], prepend=key[order[0]] - 1))[0]
        for a, b in zip(starts, np.append(starts[1:], len(order))):
            idx = order[a:b]
            c = cell[idx[0]] * 8.0
            m = (lo[:, 0] < c[0] + 8) & (hi[:, 0] > c[0]) & (lo[:, 1] < c[1] + 8) & (hi[:, 1] > c[1])
            if m.any():
                best[idx] = np.minimum(seg_dist(P[idx], A[m], B[m]), reach)
        return best
    D = B - A
    L2 = np.maximum((D * D).sum(1), 1e-18)
    for a in range(0, len(P), 2000):
        Q = P[a:a + 2000, None, :] - A[None]
        t = np.clip((Q * D[None]).sum(2) / L2, 0, 1)
        E = Q - t[..., None] * D[None]
        best[a:a + 2000] = np.sqrt((E * E).sum(2).min(1))
    return best


def ring_segs(ring):
    R = np.asarray(ring, np.float64)
    return R, np.roll(R, -1, 0)


def convex_overlap(p, q, slack=1e-4):
    """Two convex polygons share an area (a common edge does not count)."""
    for a, b in ((p, q), (q, p)):
        for (x0, z0), (x1, z1) in zip(a, list(a[1:]) + [a[0]]):
            nx, nz = z1 - z0, x0 - x1
            ln = math.hypot(nx, nz)
            if ln < 1e-9:
                continue
            pa = [(x * nx + z * nz) / ln for x, z in a]
            pb = [(x * nx + z * nz) / ln for x, z in b]
            if min(max(pa), max(pb)) - max(min(pa), min(pb)) <= slack:
                return False
    return True


def clip_convex(poly, clip):
    """Sutherland-Hodgman: a polygon of points (x, z) clipped by a convex counter-clockwise (in x, z) polygon."""
    out = poly
    for (ax, az), (bx, bz) in zip(clip, clip[1:] + clip[:1]):
        if not out:
            return []
        inp, out = out, []
        side = [(bx - ax) * (p[1] - az) - (bz - az) * (p[0] - ax) for p in inp]
        for k, p in enumerate(inp):
            q, sp, sq = inp[(k + 1) % len(inp)], side[k], side[(k + 1) % len(inp)]
            if sp >= 0:
                out.append(p)
            if (sp > 0 and sq < 0) or (sp < 0 and sq > 0):
                t = sp / (sp - sq)
                out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


def area2(p):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))


# ============================================================================= the town

class Way:
    """A road of town.json: the arc length S of its points, the projection of points, and its segments."""

    def __init__(self, r):
        self.id, self.cls, self.surface, self.curb, self.lit = r['id'], r['cls'], r['surface'], r['curb'], r['lit']
        self.half, self.walk = r['width'] / 2, r['sidewalk']
        P = np.asarray(r['pts'], np.float64)
        keep = np.concatenate([[True], np.hypot(*np.diff(P, axis=0).T) > 1e-6])
        self.P = P = P[keep]
        D = np.diff(P, axis=0)
        self.ln = np.hypot(D[:, 0], D[:, 1])
        self.U = D / self.ln[:, None]
        self.S = np.concatenate([[0.0], np.cumsum(self.ln)])
        self.L = float(self.S[-1])
        self.seed = zlib.crc32(str(self.id).encode()) & 0xffff
        self.box = (*P.min(0), *P.max(0))
        self.segs = []

    def project(self, x, z):
        """(o, s): the signed distance to the axis (+ on the side of the normal (-uz, ux)) and the arc length."""
        x, z = np.asarray(x, np.float64), np.asarray(z, np.float64)
        best, o, s = np.full(x.shape, np.inf), np.zeros(x.shape), np.zeros(x.shape)
        for k in range(len(self.ln)):
            dx, dz = x - self.P[k, 0], z - self.P[k, 1]
            t = np.clip(dx * self.U[k, 0] + dz * self.U[k, 1], 0, self.ln[k])
            ex, ez = dx - t * self.U[k, 0], dz - t * self.U[k, 1]
            d = np.hypot(ex, ez)
            m = d < best - 1e-12
            sg = np.where(self.U[k, 0] * dz - self.U[k, 1] * dx >= 0, 1.0, -1.0)
            best, o, s = np.where(m, d, best), np.where(m, d * sg, o), np.where(m, self.S[k] + t, s)
        return o, s

    def at(self, s, o=0.0):
        """The point at arc length s and offset o, and the direction there."""
        k = int(np.clip(np.searchsorted(self.S, s, side='right') - 1, 0, len(self.ln) - 1))
        (ux, uz), t = self.U[k], s - self.S[k]
        return self.P[k, 0] + ux * t - uz * o, self.P[k, 1] + uz * t + ux * o, ux, uz

    def stations(self, s0, s1, step):
        """Rows across the road: (s, x, z, nx, nz) every `step` metres and a fan of rows at each bend."""
        rows = []
        n = max(1, int(round((s1 - s0) / step)))
        for s in np.linspace(s0, s1, n + 1):
            x, z, ux, uz = self.at(s)
            rows.append((float(s), x, z, -uz, ux))
        for k in range(1, len(self.ln)):
            s = float(self.S[k])
            if not s0 < s < s1:
                continue
            a0 = math.atan2(self.U[k - 1, 1], self.U[k - 1, 0])
            turn = (math.atan2(self.U[k, 1], self.U[k, 0]) - a0 + math.pi) % (2 * math.pi) - math.pi
            m = max(1, int(math.ceil(abs(turn) * self.half / step)))
            rows = [r for r in rows if abs(r[0] - s) > 0.3 * step or r[0] in (s0, s1)]
            for q in range(m + 1):
                a = a0 + turn * q / m
                # a little apart in the order only: the same s for all rows of the fan
                rows.append((s + (q - m / 2) * 1e-7, *self.P[k], -math.sin(a), math.cos(a)))
        rows.sort()
        return np.array(rows)

    def seg(self, s):
        """The number of the segment at arc length s (array)."""
        ends = np.array([g['s1'] for g in self.segs[:-1]])
        return np.searchsorted(ends, np.asarray(s, np.float64), side='right')

    def param(self, s, key, blend=1.5):
        """A number of the segments along the road, without steps at their ends."""
        v = np.array([g[key] for g in self.segs], np.float64)
        s = np.asarray(s, np.float64)
        k = self.seg(s)
        out = v[k]
        for q, g in enumerate(self.segs[:-1]):
            t = np.clip((s - g['s1']) / (2 * blend) + 0.5, 0, 1)
            m = np.abs(s - g['s1']) < blend
            out = np.where(m, v[q] * (1 - t) + v[q + 1] * t, out)
        return out


class Town:
    """town.json, read once. (build_town.py reads files that are not in git at import: it cannot be used here.)"""
    data = None

    @classmethod
    def get(cls):
        if cls.data is None:
            T = json.load(open(os.path.join(ROOT, 'data', 'town', 'town.json'), encoding='utf-8'))
            osm = json.load(open(os.path.join(ROOT, 'data', 'town', 'osm.json'), encoding='utf-8'))
            T['osm_surface'] = {e['id']: e['tags'].get('surface') for e in osm['elements'] if e['type'] == 'way' and 'tags' in e}
            T['kinds'] = list(json.load(open(os.path.join(ROOT, 'web', 'public', 'trees', 'trees.json'), encoding='utf-8'))['kinds'])
            f = T['frame']
            ex, ez = f['ex'], f['ez']
            # +1 when the normal (-uz, ux) of Way points to the right of a traveller (the game frame is a reflection)
            vE, vN = ex[0], ex[1]                                  # the direction (1, 0) in (E, N)
            T['right'] = 1 if vN * ez[0] - vE * ez[1] > 0 else -1  # z of the right-hand direction (N, -E)
            cls.data = T
        return cls.data


def near(items, box, pad):
    x0, z0, x1, z1 = box
    out = []
    for r in items:
        P = np.asarray(r['pts'], np.float64)
        if len(P) > 1 and P[:, 0].max() >= x0 - pad and P[:, 0].min() <= x1 + pad and P[:, 1].max() >= z0 - pad and P[:, 1].min() <= z1 + pad:
            out.append(r)
    return out


# ============================================================================= the state of a road

def default_state(way, town, k):
    """The surface of segment k of a road that no photo shows: by the tag of the map, then by the class."""
    tag = town['osm_surface'].get(way.id)
    x0, z0, x1, z1 = town['site']
    # a drive that goes on into the site is asphalt there
    at_site = any(x0 - 1 <= x <= x1 + 1 and z0 - 1 <= z <= z1 + 1 for x, z in way.P)
    kind = OSM_SURFACE.get(tag)
    if kind is None:
        kind = {'main': 'asphalt', 'street': 'asphalt', 'service': 'gravel', 'track': 'dirt_grass', 'path': 'asphalt'}[way.cls]
        if way.surface == 'dirt' and kind == 'asphalt':
            kind = 'gravel'
        if way.cls == 'service' and at_site and way.surface == 'asphalt':
            kind = 'asphalt'
    r = h01(way.id, k)
    st = dict(surface=kind, wear=1, potholes=0, ruts=None, puddles=0, shoulder='curb' if way.curb else 'grass', loose_stone=0, marking='none')
    if kind == 'asphalt':
        st['marking'] = 'centre_dashed' if way.cls == 'main' else 'none'
    elif kind == 'gravel':
        st.update(wear=2, potholes=1 if r < 0.6 else 2, ruts=dict(depth=0.035, gauge=1.55, grass_mid=False), puddles=1 if r > 0.5 else 0, shoulder='gravel', loose_stone=1)
    elif kind.startswith('dirt'):
        st.update(wear=2, potholes=1, ruts=dict(depth=0.06 + 0.03 * r, gauge=1.5, grass_mid=way.cls == 'track' or kind == 'dirt_grass'), puddles=1 if r < 0.6 else 2, shoulder='dirt')
    return st


def segment(way, s0, s1, st, manholes=0):
    ruts = st.get('ruts') or {}
    surface = st['surface']
    depth = float(np.clip(ruts.get('depth') or 0.0, 0.0, 0.10))
    gauge = float(np.clip(ruts.get('gauge') or 1.5, 1.2, 1.9))
    if way.half < gauge / 2 + 0.55:                          # no room for two ruts
        depth = 0.0
    grass = surface == 'dirt_grass' or bool(ruts.get('grass_mid'))
    curb = way.curb or st.get('shoulder') == 'curb'
    wear = int(st.get('wear') or 0)
    broken = surface.startswith('asphalt') and wear >= 2 and not curb
    pot = int(st.get('potholes') or 0)
    return dict(s0=s0, s1=s1, surface=surface, wear=wear, potholes=pot, depth=depth, gauge=gauge, grass=1.0 if grass and depth and not surface.startswith('asphalt') else 0.0,
                puddles=int(st.get('puddles') or 0), curb=curb, shoulder=st.get('shoulder') or 'grass', stone=int(st.get('loose_stone') or 0), marking=st.get('marking') or 'none',
                broken=1.0 if broken else 0.0, manholes=int(manholes or 0),
                mesh=not surface.startswith('asphalt') or pot > 0 or depth > 0 or broken)


def set_segments(way, town, rows):
    """The segments of a road: those of the street file, the default in between."""
    n = max(1, int(round(way.L / SEG)))
    cuts = {round(way.L * k / n, 3) for k in range(n + 1)}
    rows = sorted(((max(0.0, r['s0']), min(way.L, r['s1']), r) for r in rows if r.get('road') and r['s1'] > r['s0'] + 0.5), key=lambda r: r[0])
    for a, b, _ in rows:
        cuts = {c for c in cuts if not a < c < b} | {round(a, 3), round(b, 3)}
    cuts = sorted(cuts)
    cuts = [c for k, c in enumerate(cuts) if k == 0 or c - cuts[k - 1] > 0.5 or c == cuts[-1]]
    cuts[0], cuts[-1] = 0.0, way.L
    for k, (a, b) in enumerate(zip(cuts, cuts[1:])):
        st = default_state(way, town, k)
        hit = next((r for r0, r1, r in rows if r0 <= (a + b) / 2 <= r1), None)
        if hit:
            road = {q: v for q, v in hit['road'].items() if v is not None}
            if 'surface' in road and road['surface'] != st['surface']:
                # what the photo does not tell about another surface: a plain road of that kind
                st = dict(surface=road['surface'], wear=1, potholes=0, puddles=0, shoulder=st['shoulder'], loose_stone=0, marking='none',
                          ruts=dict(depth=0.05, gauge=1.5, grass_mid=road['surface'] == 'dirt_grass') if road['surface'].startswith('dirt') else None)
            st.update(road)
            if 'ruts' in hit['road'] and hit['road']['ruts'] is None and not st['surface'].startswith('dirt'):
                # loose stone always shows where the wheels run
                st['ruts'] = dict(depth=0.02, gauge=1.55, grass_mid=False) if st['surface'] == 'gravel' else None
        way.segs.append(segment(way, a, b, st, hit.get('manholes') if hit else 0))


# ============================================================================= the ground of the tile

class Ground:
    """The triangles of the ground: positions, material, number in its mesh; the lookup of the triangle at a point."""
    CELL = 2.0

    def __init__(self, V, T, mat):
        self.V, self.T, self.mat = V, T, mat
        lo = V[:, [0, 2]].min(0) - 1e-3
        self.lo = lo
        self.nx = int((V[:, 0].max() - lo[0]) / self.CELL) + 2
        X, Z = V[T, 0], V[T, 2]
        i0, i1 = ((X.min(1) - 1e-6 - lo[0]) // self.CELL).astype(int), ((X.max(1) + 1e-6 - lo[0]) // self.CELL).astype(int)
        k0, k1 = ((Z.min(1) - 1e-6 - lo[1]) // self.CELL).astype(int), ((Z.max(1) + 1e-6 - lo[1]) // self.CELL).astype(int)
        cells = {}
        for t, (a, b, c, d) in enumerate(zip(i0.tolist(), i1.tolist(), k0.tolist(), k1.tolist())):
            for i in range(a, b + 1):
                for k in range(c, d + 1):
                    cells.setdefault(k * self.nx + i, []).append(t)
        self.cells = {c: np.array(v) for c, v in cells.items()}

    def locate(self, x, z):
        """(triangle or -1, barycentric coordinates) of each point."""
        x, z = np.atleast_1d(np.asarray(x, np.float64)), np.atleast_1d(np.asarray(z, np.float64))
        tri, bar = np.full(len(x), -1), np.zeros((len(x), 3))
        key = ((z - self.lo[1]) // self.CELL).astype(int) * self.nx + ((x - self.lo[0]) // self.CELL).astype(int)
        order = np.argsort(key, kind='stable')
        starts = np.nonzero(np.diff(key[order], prepend=-10 ** 9))[0]
        for a, b in zip(starts, np.append(starts[1:], len(order))):
            pts = order[a:b]
            ts = self.cells.get(int(key[pts[0]]))
            if ts is None:
                continue
            A, B, C = (self.V[self.T[ts, q]][:, [0, 2]] for q in range(3))
            d = (B[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (A[:, 1] - C[:, 1])
            d = np.where(np.abs(d) < 1e-12, np.inf, d)
            px, pz = x[pts, None] - C[None, :, 0], z[pts, None] - C[None, :, 1]
            l0 = ((B[:, 1] - C[:, 1]) * px + (C[:, 0] - B[:, 0]) * pz) / d
            l1 = ((C[:, 1] - A[:, 1]) * px + (A[:, 0] - C[:, 0]) * pz) / d
            l2 = np.where(np.isinf(d), -1.0, 1 - l0 - l1)
            m = np.minimum(np.minimum(l0, l1), l2)
            best = m.argmax(1)
            row = np.arange(len(pts))
            ok = m[row, best] > -1e-5
            tri[pts[ok]] = ts[best[ok]]
            bar[pts] = np.stack([l0[row, best], l1[row, best], l2[row, best]], 1)
        return tri, bar

    def height(self, x, z):
        t, b = self.locate(x, z)
        return np.where(t >= 0, (self.V[self.T[np.maximum(t, 0)], 1] * b).sum(1), np.nan)

    def heights(self, x, z):
        """The heights of all faces over the point (more than one where the base is folded)."""
        P = self.V[self.T[self.near(x, z, x, z)]]
        D, E = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
        det = D[:, 0] * E[:, 2] - E[:, 0] * D[:, 2]
        P, D, E, det = (q[np.abs(det) > 1e-9] for q in (P, D, E, det))
        dx, dz = x - P[:, 0, 0], z - P[:, 0, 2]
        a, b = (dx * E[:, 2] - E[:, 0] * dz) / det, (D[:, 0] * dz - dx * D[:, 2]) / det
        on = (a > -1e-3) & (b > -1e-3) & (a + b < 1.001)
        return (P[:, 0, 1] + a * D[:, 1] + b * E[:, 1])[on] if on.any() else np.array([np.inf])

    def near(self, x0, z0, x1, z1):
        out = set()
        for k in range(int((z0 - self.lo[1]) // self.CELL), int((z1 - self.lo[1]) // self.CELL) + 1):
            for i in range(max(0, int((x0 - self.lo[0]) // self.CELL)), min(self.nx - 1, int((x1 - self.lo[0]) // self.CELL)) + 1):
                v = self.cells.get(k * self.nx + i)
                if v is not None:
                    out.update(v.tolist())
        return sorted(out)


def read_ground(g):
    """The meshes of tools/town_ground.mjs as one surface: vertices with the same position become one."""
    index, V, N, C, T, mat, num, key, counts = {}, [], [], [], [], [], [], [], {}
    for m in g['meshes']:
        pos, nor, col = np.asarray(m['pos'], np.float64).reshape(-1, 3), np.asarray(m['nor']).reshape(-1, 3), m['col']
        remap = []
        for p, n, c in zip(map(tuple, pos.tolist()), nor, col):
            q = index.setdefault(p, len(V))
            if q == len(V):
                V.append(p)
                N.append(n)
                C.append(c)
            remap.append(q)
        tri = np.asarray(remap)[np.asarray(m['idx']).reshape(-1, 3)]
        own = m.get('key') or m['material']                       # the site has its material in many meshes
        counts[own] = 3 * len(tri)
        key += [own] * len(tri)
        T.append(tri)
        mat += [m['material']] * len(tri)
        num += range(len(tri))
    G = Ground(np.array(V), np.concatenate(T), np.array(mat, object))
    G.N, G.C, G.num, G.key, G.counts = np.array(N), np.array(C), np.array(num), np.array(key, object), counts
    return G


# ============================================================================= the road surface

class BadBorder(Exception):
    def __init__(self, G, vertices):
        super().__init__(f'{len(vertices)} vertices')
        self.vertices, self.points = sorted(vertices), G.V[sorted(vertices)][:, [0, 2]].round(2).tolist()


class Roads:
    def __init__(self, tile, G, g, town, street, houses=(), neighbours=None):
        self.tile, self.G, self.town, self.kept, self.fold, self.stay = tile, G, town, [], set(), set()
        t = g['tile']
        self.rect = (t['x0'], t['z0'], t['x0'] + t['size'], t['z0'] + t.get('depth', t['size']))        # the site is no square
        rows = {}
        for r in (street or {}).get('segments') or []:
            rows.setdefault(r['id'], []).append(r)
        self.ways = [Way(r) for r in near(town['roads'], self.rect, 30)]
        for w in self.ways:
            set_segments(w, town, rows.get(w.id, []))
        self.ways.sort(key=lambda w: (-PRIORITY[w.cls], -w.half, w.id))
        self.rails = near(town['rails'], self.rect, 10)
        self.decks = [np.asarray(d) for d in g.get('decks') or []]
        # the measured roads (detail_pave.py) take the place of the roads of the map that they cover
        import detail_pave
        self.pave = detail_pave.Pave(self) if tile == detail_pave.SITE or os.path.exists(detail_pave.path_of(*tile)) else None
        self.paved = {w.id for w in self.ways if w.id in detail_pave.moved_roads() or self.pave.covers_way(w)} if self.pave else set()
        for w in self.ways:
            if w.id in self.paved:
                for q in w.segs:
                    q.update(mesh=False, marking='none', manholes=0)
        self.keep = Keep(self, houses, g)
        from detail_water import Waters
        self.waters = Waters(self.rect)               # the beds of the waters are a layer of their own (detail_water.py)
        self.fields = []
        import detail_drone
        fields = detail_drone.fields(tile, (street or {}).get('fields') or [])
        if fields:
            from detail_field import Field
            self.fields = [Field(self, k, f, neighbours or {}) for k, f in enumerate(fields)]
        self.beds = None
        # the yards: their fences, plants and things (detail_yard.py), their beds and paths as one more field
        from detail_yard import YardGround, Yards
        self.yards = Yards(self, town, tile, houses, g)
        self.beds = YardGround(self, len(self.fields), self.yards)
        if self.beds.beds:
            self.fields.append(self.beds)
        self._owners()

    @property
    def farms(self):
        return [f for f in self.fields if f.kind != 'yards']

    def rail_dist(self, P):
        best = np.full(len(P), np.inf)
        for r in self.rails:
            R = np.asarray(r['pts'], np.float64)
            best = np.minimum(best, seg_dist(P, R[:-1], R[1:]))
        return best

    def _owners(self):
        """The road of each ground triangle (-1: none), and the triangles to replace."""
        import detail_pave
        G = self.G
        M = G.V[G.T].mean(1)[:, [0, 2]]
        self.mid = M
        n = len(G.T)
        self.owner = owner = np.full(n, -1)
        fits = lambda w, m: m == ASPHALT if w.surface == 'asphalt' else np.isin(m, (DIRT, 'k16_lake_gravel')) if w.surface == 'dirt' else m == 'k16_town_pavement'
        far = {}
        for k, w in enumerate(self.ways):
            sel = np.nonzero(fits(w, G.mat) & (M[:, 0] > w.box[0] - 14) & (M[:, 0] < w.box[2] + 14) & (M[:, 1] > w.box[1] - 14) & (M[:, 1] < w.box[3] + 14))[0]
            if not len(sel):
                continue
            o, s = w.project(M[sel, 0], M[sel, 1])
            over = np.abs(o) - w.half
            m = (over < 0.04 * w.half + 0.03) & (owner[sel] < 0)
            owner[sel[m]] = k
            if w.cls != 'path':
                far[k] = (sel, over)
        # the fillets of a junction mouth belong to the lesser road: so its surface ends at the straight edge of the
        # greater one. A stream or an old railway is no road
        stream = np.zeros(n, bool)
        for r in near(self.town['streams'], self.rect, 10) + [r for r in self.rails if r['kind'] != 'rail']:
            R = np.asarray(r['pts'], np.float64)
            m = np.nonzero(np.isin(G.mat, (DIRT,)))[0]
            stream[m] |= seg_dist(M[m], R[:-1], R[1:]) < r['width'] / 2 * 1.04 + 0.03
        free = (owner < 0) & ~stream
        for k, (sel, over) in sorted(far.items()):
            owner[sel[free[sel] & (over < 5.5)]] = k
        # the triangles to replace: the segments with a surface of their own and 3 m of the road beyond their ends (the
        # zigzag border of the base triangles must not be the border of two surfaces)
        self.cut = cut = np.zeros(n, bool)
        for k, w in enumerate(self.ways):
            if w.cls == 'path':
                continue
            sel = np.nonzero(owner == k)[0]
            if not len(sel):
                continue
            s = w.project(M[sel, 0], M[sel, 1])[1]
            for g in w.segs:
                if g['mesh']:
                    cut[sel[(s > g['s0'] - 3) & (s < g['s1'] + 3)]] = True
        from detail_water import claims
        self.wet = claims(G, self.rect, self.waters)         # the ground of the waters (detail_water.py)
        take = np.zeros(n, bool)
        if self.pave:
            # the areas, the ground beside them, and what is left of the old roads under them
            gone = np.array([w.id in self.paved for w in self.ways] + [False])
            take = self.pave.take(G, M) | gone[owner]
            take |= np.isin(G.mat, ('k16_town_pavement', ASPHALT)) & (owner < 0) & (seg_dist(M, self.pave.A, self.pave.B, 8.0) < 6)
            # the sidewalks of a road that is not there
            walk = np.nonzero((G.mat == 'k16_town_pavement') & ~take)[0]
            for w in self.ways:
                if len(walk) and w.id in detail_pave.moved_roads():
                    o, s = w.project(M[walk, 0], M[walk, 1])
                    take[walk[(np.abs(o) < w.half + 4) & (s > -1) & (s < w.L + 1)]] = True
            # the base grass is bare (colour 0 to 1) for 3 m beside its road: where the road goes, those triangles go too,
            # else two strips of earth stay in the meadow
            thin, grass = G.C < 0.95, G.mat == GRASS
            bare, stays = np.zeros(len(G.V), bool), np.zeros(len(G.V), bool)
            bare[G.T[take]] = True
            stays[G.T[~take & ~grass]] = True                      # the border of a road or a path that stays is its own
            # (also where the road itself lies in the next tile, or does not reach the grass)
            side = np.nonzero(grass & ~take & thin[G.T].any(1) & ~stays[G.T].any(1))[0]
            for w in self.ways:
                if len(side) and w.id in self.paved:
                    o, s = w.project(M[side, 0], M[side, 1])
                    take[side[(np.abs(o) < w.half + 3.5) & (s > -3) & (s < w.L + 3)]] = True
            bare[G.T[take]] = True
            for _ in range(8):
                more = grass & ~take & (bare & thin)[G.T].any(1) & ~stays[G.T].any(1)
                if not more.any():
                    break
                take |= more
                bare[G.T[more]] = True
            # the water keeps the grass that is its own, but not close to an area: there the pave comes down to the ground
            wet = np.nonzero(take & self.wet)[0]
            if len(wet):
                ok = ~self.pave.near(M[wet], 0.5)
                for a, b in ((self.pave.CA, self.pave.CB), self.pave._tall()):
                    ok &= seg_dist(M[wet], a, b, 3.0) > 1.5
                take[wet[ok]] = False
            owner[take] = -1
        # a paved foot way is a sidewalk of the base, not a road: where a region takes a part of it, it stays what it is
        owner[G.mat == 'k16_town_pavement'] = -1
        self._widen(cut)
        cut |= take
        # the lake and the sand pit are made by hand: their ground stays
        self.made = np.array([m.startswith(('k16_lake', 'k16_sands', 'k16_pond', 'k16_park')) for m in G.mat.tolist()], bool)
        if self.pave:
            self.made |= self.pave.old_at(M)
        self.made |= self.wet & ~take
        cut &= ~self.made
        cut &= (np.sort(G.T, 1)[:, :-1] != np.sort(G.T, 1)[:, 1:]).all(1)
        cut &= self.rail_dist(M) > 3.5                # the rails and the sleepers of a level crossing lie on the base ground
        for d in self.decks:
            x0, z0, x1, z1 = *d.min(0), *d.max(0)
            m = np.nonzero(cut & (M[:, 0] > x0 - 1) & (M[:, 0] < x1 + 1) & (M[:, 1] > z0 - 1) & (M[:, 1] < z1 + 1))[0]
            cut[m] = False                            # a bridge: the road is the slab
        self.tag = np.where(cut, np.where(take, PAVED, -1), -2)      # -1 a road, PAVED a measured one, k >= 0 the field k, -2 the base ground
        for k, f in enumerate(self.fields):
            m = (self.tag == -2) & (G.mat == GRASS) & f.covers(G, M) & (np.sort(G.T, 1)[:, :-1] != np.sort(G.T, 1)[:, 1:]).all(1)
            m &= (self.rail_dist(M) > 4.5) & ~self.made
            cut |= m
            self.tag[m] = k
        self._slivers()
        self._long_edges()
        self._components()

    def soft_edges(self, tris):
        """The edges between a road of loose ground and the grass, among the triangles `tris` (all: None): arrays of
        their ends (the road on the right hand) and the road."""
        G = self.G
        half = {}
        for t in tris:
            f = G.T[t].tolist()
            for e in zip(f, f[1:] + f[:1]) if len(set(f)) == 3 else ():
                half[e] = t
        rows, looks = [], {}
        for (a, b), t in half.items():
            u = half.get((b, a))
            k = self.owner[t]
            if u is None or k < 0 or self.owner[u] >= 0 or G.mat[u] != GRASS or not self.cut[t]:
                continue
            m = (G.V[a] + G.V[b]) / 2
            w = self.ways[k]
            g = w.segs[int(w.seg(w.project(m[:1], m[2:3])[1])[0])]
            if g['mesh'] and not g['curb'] and self.look(g) in SOFT:
                rows.append((a, b, k))
        return rows

    def _widen(self, cut):
        """The region of a road of loose ground takes 1.5 m of the grass beside it: the border of the ground can wander."""
        G = self.G
        self.cut = cut
        ks = [k for k, w in enumerate(self.ways) if w.cls != 'path' and any(g['mesh'] and not g['curb'] and self.look(g) in SOFT for g in w.segs)]
        near_ = np.zeros(len(G.T), bool)
        for k in ks:
            w = self.ways[k]
            sel = np.nonzero((self.mid[:, 0] > w.box[0] - 12) & (self.mid[:, 0] < w.box[2] + 12) & (self.mid[:, 1] > w.box[1] - 12) & (self.mid[:, 1] < w.box[3] + 12))[0]
            if len(sel):
                near_[sel] |= np.abs(w.project(self.mid[sel, 0], self.mid[sel, 1])[0]) < w.half + 9
        rows = self.soft_edges(np.nonzero(near_)[0].tolist())
        if not rows:
            return
        A, B = (G.V[[r[q] for r in rows]][:, [0, 2]] for q in (0, 1))
        sel = np.nonzero(near_ & ~cut & (G.mat == GRASS) & (self.owner < 0) & ~self.beds.covers(G, self.mid, 0.4))[0]          # a drive comes up to the road
        cut[sel[seg_dist(self.mid[sel], A, B, 4.0) < 1.5]] = True

    @staticmethod
    def wander(P):
        """How far (m) the ground of a road goes beyond its border there (negative: the grass comes in)."""
        x, z = P[..., 0], P[..., 1]
        return 0.46 * (noise(x * 0.5, z * 0.5, 71) - 0.42) + 0.22 * (noise(x * 2.1, z * 2.1, 72) - 0.5)

    def verge(self, reg, P, road):
        """(how far inside the ground of a road of loose ground each point lies, that road); `road`: the points on the base
        triangles of a road."""
        A, B, K = self.soft[reg]
        d, k = np.full(len(P), 9.0), np.full(len(P), -1)
        if not len(A):
            return np.where(road, 9.0, -9.0), k
        D = B - A
        L2 = np.maximum((D * D).sum(1), 1e-18)
        d[:] = np.where(road, 9.0, -9.0)
        close = np.nonzero(seg_dist(P, A, B, 3.0) < 3.0)[0]
        cell = np.floor(P[close] / 8.0).astype(np.int64)
        key = cell[:, 0] * 1000003 + cell[:, 1]
        lo, hi = np.minimum(A, B) - 3.0, np.maximum(A, B) + 3.0
        for c in np.unique(key):
            idx = close[key == c]
            q0 = np.floor(P[idx[0]] / 8.0) * 8.0
            m = np.nonzero((lo[:, 0] < q0[0] + 8) & (hi[:, 0] > q0[0]) & (lo[:, 1] < q0[1] + 8) & (hi[:, 1] > q0[1]))[0]
            Q = P[idx, None] - A[None, m]
            t = np.clip((Q * D[None, m]).sum(2) / L2[m], 0, 1)
            C = A[None, m] + t[..., None] * D[None, m]
            e = np.hypot(P[idx, None, 0] - C[..., 0], P[idx, None, 1] - C[..., 1])
            q = e.argmin(1)
            row = np.arange(len(q))
            d[idx] = np.where(road[idx], 1.0, -1.0) * e[row, q] + self.wander(C[row, q])
            k[idx] = K[m[q]]
        # one edge of the base can run past the end of the loose ground: beside the hard surface nothing wanders
        for n in np.unique(k[k >= 0]):
            m = np.nonzero(k == n)[0]
            hard = m[~self.is_soft(self.ways[n], P[m, 0], P[m, 1])]
            d[hard], k[hard] = np.where(road[hard], 9.0, -9.0), -1
        m = np.nonzero((k >= 0) & self.beds.covers(None, P, 0.3))[0] if self.beds.beds else []           # nor where a drive of a yard comes in
        if len(m):
            d[m], k[m] = np.where(road[m], 9.0, -9.0), -1
        return d, k

    def is_soft(self, w, x, z):
        o, s = w.project(x, z)
        return np.array([g['mesh'] and not g['curb'] and self.look(g) in SOFT for g in w.segs])[self.seg_at(w, s, o)]

    def _long_edges(self):
        """The base draws the edge of a straight road as one line of up to 80 m between the 1 m vertices on both sides:
        the ground makes a wall there where it is not straight. The region takes the thin triangles beside such a line,
        so its border runs over the 1 m vertices."""
        G = self.G
        half = {}
        for t, f in enumerate(G.T.tolist()):
            for e in zip(f, f[1:] + f[:1]) if len(set(f)) == 3 else ():
                half[e] = t
        X = G.V[:, [0, 2]]
        area = self.size_of()
        stack = [(t, e) for t in np.nonzero(self.cut)[0].tolist() for e in zip(G.T[t].tolist(), np.roll(G.T[t], -1).tolist())]
        while stack:
            t, (a, b) = stack.pop()
            u = half.get((b, a))
            if u is None or self.cut[u] or u in self.fold or self.made[u]:
                continue
            ln = math.hypot(*(X[a] - X[b]))
            if ln > 3.0 and 2 * area[u] / ln < 1.2:
                self.cut[u] = True
                self.tag[u] = self.tag[t]
                stack += [(u, e) for e in zip(G.T[u].tolist(), np.roll(G.T[u], -1).tolist())]
        P = X[G.T]
        ln = np.max([np.hypot(*(P[:, q] - P[:, q - 1]).T) for q in range(3)], 0)
        self.long, self.span, self.width = ln > 3.0, ln, 2 * area / np.maximum(ln, 1e-9)

    def base_at(self, X, vt, vb, value):
        """A value of the base vertices at points of the ground. In a triangle of a long line: from the vertices round
        the point, not along the line."""
        G = self.G
        out = (value[G.T[np.maximum(vt, 0)]] * vb).sum(1)
        for v in np.nonzero((vt >= 0) & self.long[np.maximum(vt, 0)])[0].tolist():
            f = G.T[vt[v]]
            # a needle hangs in the air wherever the ground is not straight; a wider triangle can be a bank: there only the
            # vertices of its own level count, when there are any
            needle = self.width[vt[v]] < max(0.3, 0.012 * self.span[vt[v]])
            for reach in (1.8, 2.8):
                near_ = np.unique(G.T[G.near(X[v, 0] - reach, X[v, 1] - reach, X[v, 0] + reach, X[v, 1] + reach)])
                d = np.hypot(G.V[near_, 0] - X[v, 0], G.V[near_, 2] - X[v, 1])
                m = (d < reach) & (np.abs(G.V[near_, 1] - (G.V[f, 1] * vb[v]).sum()) < 0.5)
                if needle or not m.any():
                    m = d < reach
                if m.sum() >= 3:
                    w = 1 / (d[m] + 0.02) ** 2 * (1 - d[m] / reach) ** 2
                    if abs((G.V[near_[m], 1] * w).sum() / w.sum() - (G.V[f, 1] * vb[v]).sum()) < (4.0 if needle else 2.5):         # more is a cliff
                        out[v] = (value[near_[m]] * w).sum() / w.sum()
                    break
                if not needle:
                    break
        return out

    def _slivers(self):
        """The base ground has needles of no width (float32 turned some of them over). One between two cut triangles
        goes with them whatever its material is, else the border of the region would run along both sides of it."""
        G = self.G
        X, Z = G.V[G.T, 0], G.V[G.T, 2]
        cr = np.abs((X[:, 1] - X[:, 0]) * (Z[:, 2] - Z[:, 0]) - (X[:, 2] - X[:, 0]) * (Z[:, 1] - Z[:, 0]))
        long_ = np.max([np.hypot(X[:, q] - X[:, q - 1], Z[:, q] - Z[:, q - 1]) for q in range(3)], 0)
        thin = np.nonzero(~self.made & (cr < 0.004 * np.maximum(long_, 1e-9)) & (np.sort(G.T, 1)[:, :-1] != np.sort(G.T, 1)[:, 1:]).all(1))[0]
        edge = {}
        for t, f in enumerate(G.T.tolist()):
            for a, b in zip(f, f[1:] + f[:1]) if len(set(f)) == 3 else ():
                edge.setdefault((a, b) if a < b else (b, a), []).append(t)
        # where two triangles lie on the same side of an edge the mesh is folded: these stay
        half, fold = {}, self.fold
        for t, f in enumerate(G.T.tolist()):
            if len(set(f)) < 3:                  # a point or a line: nothing is drawn
                continue
            for e in zip(f, f[1:] + f[:1]):
                fold |= {t, half[e]} if e in half else set()
                half[e] = t
        if fold:
            bad = np.isin(G.T, np.unique(G.T[sorted(fold)])).any(1) & (self.size_of() < 0.5)
            bad[sorted(fold)] = True
            fold |= set(np.nonzero(bad)[0].tolist())
            if self.pave:                          # it takes them all, but for those where it found no way round
                bad &= self.tag != PAVED
                bad[sorted(self.stay)] = True
            self.cut &= ~bad
            thin = thin[~bad[thin]]
        beside = {t: [u for a, b in zip(G.T[t].tolist(), np.roll(G.T[t], -1).tolist()) for u in edge[(a, b) if a < b else (b, a)] if u != t] for t in thin.tolist()}
        for _ in range(4):
            for t, near_ in beside.items():
                self.cut[t] = sum(self.cut[u] for u in near_) >= 2
                if self.cut[t]:
                    self.tag[t] = next(self.tag[u] for u in near_ if self.cut[u])

    def size_of(self):
        A = self.G.V[self.G.T]
        return np.abs((A[:, 1, 0] - A[:, 0, 0]) * (A[:, 2, 2] - A[:, 0, 2]) - (A[:, 2, 0] - A[:, 0, 0]) * (A[:, 1, 2] - A[:, 0, 2])) / 2

    def _components(self):
        G, cut = self.G, self.cut
        tris = np.nonzero(cut)[0]
        edge = {}
        for t in tris.tolist():
            a, b, c = G.T[t].tolist()
            for e in ((a, b), (b, c), (c, a)):
                edge.setdefault((min(e), max(e)), []).append(t)
        parent = {t: t for t in tris.tolist()}

        def root(t):
            while parent[t] != t:
                parent[t] = parent[parent[t]]
                t = parent[t]
            return t
        for ts in edge.values():
            for t in ts[1:]:
                if self.tag[t] == self.tag[ts[0]]:
                    parent[root(t)] = root(ts[0])
        groups = {}
        for t in tris.tolist():
            groups.setdefault(root(t), []).append(t)
        size = self.size_of()
        self.regions = []
        self.comp = np.full(len(G.T), -1)
        for ts in sorted(groups.values()):
            if size[ts].sum() < 4.0:
                cut[ts] = False
                continue
            self.comp[ts] = len(self.regions)
            self.regions.append(np.array(ts))
        self.size = size

    # ---- the shape of a road: relief and materials as functions of (s, o)

    def crest(self, w, s, side):
        """Half the width of the grass between the ruts, on one side of the axis."""
        n = lambda f, q: np.where(np.asarray(side) > 0, noise(s * f, seed=w.seed + q), noise(s * f, seed=w.seed + q + 1))
        return (0.17 + 0.17 * n(0.6, 30) + 0.12 * (n(2.4, 32) - 0.5)) * np.where(w.param(s, 'grass', 0.8) > 0.5, 1, 0)

    def crumble(self, w, s, side):
        """How far from its edge the asphalt is broken off."""
        return np.where(w.param(s, 'broken', 0.01) > 0.5, 0.14 + 0.36 * noise(s * 0.8, seed=w.seed + (2 if side > 0 else 3)) ** 2, 0.0)

    def joint(self, w, k, o):
        """The ragged line where segment k ends."""
        return w.segs[k]['s1'] + 0.7 * (noise(np.asarray(o) * 1.4 + 40, seed=w.seed + 10 + k) - 0.5)

    def seg_at(self, w, s, o):
        k = w.seg(s)
        out = k.copy()
        for q in range(len(w.segs) - 1):
            if self.look(w.segs[q]) != self.look(w.segs[q + 1]):
                m = np.abs(s - w.segs[q]['s1']) < 0.5
                out = np.where(m, np.where(s < self.joint(w, q, o), q, q + 1), out)
        return out

    @staticmethod
    def look(g):
        """The material of a segment."""
        s = g['surface']
        if s.startswith('asphalt'):
            return ASPHALT if g['wear'] < 2 else RD + 'asphalt_old'
        if s.startswith('dirt'):
            return RD + ('mud' if g['puddles'] >= 3 else 'dirt')
        return RD + s

    def relief(self, w, s, o):
        """The relief of the road at (s, o) before it fades at the border."""
        d, g = w.param(s, 'depth'), w.param(s, 'gauge')
        soft = w.param(s, 'loose')
        depth = d * (0.65 + 0.5 * noise(s * 0.22, seed=w.seed + 4))
        r = np.abs(o - self.sway(w, s)) - g / 2
        rut = smooth((0.36 - np.abs(r)) / 0.24)
        out = -depth * rut
        out += np.where(d > 0, 0.30 * d * np.exp(-((r - 0.42) / 0.13) ** 2), 0.0)                # the mud pushed out of the rut
        out += np.where(np.abs(o) < g / 2, 0.35 * d * np.cos(np.clip(o / (g / 2), -1, 1) * math.pi / 2), 0.0)      # the crest
        out += soft * 0.022 * (noise(s * 1.7, o * 1.7, seed=w.seed + 5) - 0.5)
        for (ps, po, rad, dep, hard, _) in w.holes:
            if not hard:
                q = ((s - ps) ** 2 + ((o - po) * 1.15) ** 2) / rad ** 2
                out = np.where(q < 1, np.minimum(out, out * 0.5 - dep * (1 - q) ** 2), out)
        slab = w.param(s, 'slab', 0.01) > 0.5
        if slab.any():
            row, side = np.floor(s / SLAB), (o > 0)
            tilt = 0.022 * (_hash2(row, side * 1.0, w.seed) - 0.5)
            js, jo = np.abs((s + SLAB / 2) % SLAB - SLAB / 2), np.abs(o)
            out = np.where(slab, np.where(np.minimum(js, jo) < 0.012, -0.028, tilt), out)
        return out

    def sway(self, w, s):
        """The ruts do not run straight."""
        room = np.clip(w.half - w.param(s, 'gauge') / 2 - 0.55, 0.0, 0.25)
        return 2 * room * (noise(s * 0.09, seed=w.seed + 6) - 0.5)

    def _holes(self, w):
        """The potholes of a road: (s, offset, radius, depth, sharp edge)."""
        w.holes = []
        for k, g in enumerate(w.segs):
            hard = g['surface'].startswith('asphalt')
            n = ([0, 3, 7, 12] if hard else [0, 2, 5, 9])[min(3, g['potholes'])] * (g['s1'] - g['s0']) / SEG
            n = int(n + h01(w.id, k, 'n') * (g['potholes'] > 0))
            for q in range(n):
                for tri in range(6):
                    r = lambda *a: h01(w.id, k, q, tri, *a)
                    rad = 0.26 + 0.55 * r('r') ** 1.6 if hard else (0.24 + 0.42 * r('r')) * 1.15
                    s = g['s0'] + 0.8 + r('s') * (g['s1'] - g['s0'] - 1.6)
                    room = w.half - rad - (0.75 if g['broken'] else 0.45)
                    if g['s1'] - g['s0'] < 2 or room < 0:
                        continue
                    # the wheels make them: most lie in the wheel tracks
                    o = (1 if r('o') < 0.5 else -1) * min(room, g['gauge'] / 2 + 0.5 * (r('p') - 0.5)) if r('t') < 0.7 or not hard else (2 * r('o') - 1) * room
                    if w.surface == 'asphalt' and w.half > 2.7 and hard:
                        o = (1 if r('l') < 0.5 else -1) * min(room, w.half / 2 + (1 if r('m') < 0.5 else -1) * 0.75)
                    if hard and w.holes and w.holes[-1][4] and r('row') < 0.6 and tri < 3:      # the next one breaks out behind the last
                        s, o = w.holes[-1][0] + w.holes[-1][2] + rad + 0.35 + 0.9 * r('gap'), w.holes[-1][1] + 0.5 * (r('off') - 0.5)
                        if s > g['s1'] - 0.8 or abs(o) > room:
                            continue
                    if all(math.hypot(s - a, o - b) > rad + c + (0.25 if hard else 0.5) for a, b, c, *_ in w.holes):
                        w.holes.append((s, o, rad, (0.055 + 0.035 * r('d')) if hard else 0.04 + 0.04 * r('d'), hard, r('wet') < max(0.33 * g['puddles'], 0.45 if hard else 0.0)))
                        break

    def _plan_pools(self, w):
        """The outlines of the puddles: in the soft potholes first, then in the ruts."""
        w.pools, at = [], []
        for k, g in enumerate(w.segs):
            L = g['s1'] - g['s0']
            want = int([0, 1, 3, 5][min(3, g['puddles'])] * L / SEG + h01(w.id, k, 'pud'))
            if g['surface'].startswith('asphalt') or g['slab']:
                continue
            spots = [(s, o, 0.72 * rad, 0.60 * rad) for s, o, rad, dep, hard, _ in w.holes if g['s0'] < s < g['s1'] and not hard]
            if g['depth'] > 0.03 and L > 4:
                for q in range(3 * want):
                    r = lambda *a: h01(w.id, k, 'pool', q, *a)
                    s = g['s0'] + 1.5 + r('s') * (L - 3)
                    spots.append((s, float(self.sway(w, np.array([s]))[0]) + (1 if r('o') < 0.5 else -1) * g['gauge'] / 2, 0.5 + 0.9 * r('a'), 0.20 + 0.09 * r('b')))
            for n, (s, o, a, b) in enumerate(spots):
                if want <= 0:
                    break
                if all(abs(s - c) > a + d + 0.8 or abs(o - e) > 0.9 for c, e, d in at) and all(math.hypot(s - c[0], o - c[1]) > a + c[2] or (c[0], c[1]) == (s, o) for c in w.holes):
                    x, z, ux, uz = w.at(s, o)
                    w.pools.append(pool_ring(x, z, ux, uz, a, b, zlib.crc32(f'{w.id}:{k}:{n}'.encode()) & 0xffff))
                    at.append((s, o, a))
                    want -= 1

    def hole_ring(self, w, hole, f):
        s, o, rad, *_ = hole
        x, z, ux, uz = w.at(s, o)
        n = max(12, int(rad * 30))
        out = []
        for q in range(n):
            a = 2 * math.pi * q / n
            t = float(noise(q * (1.9 if hole[4] else 0.9), seed=int(s * 100) & 0xffff))
            r = rad * f * (0.50 + 0.30 * t + 0.32 * h01(int(s * 100), q, 'rag') if hole[4] else 0.82 + 0.30 * t)      # asphalt breaks out in corners
            c, d = r * math.cos(a), r * 0.85 * math.sin(a)
            out.append((x + ux * c - uz * d, z + uz * c + ux * d))
        return out

    # ---- the new mesh

    def build(self, scale):
        """The new faces of all regions: self.F = dict of arrays, or a larger `scale` is needed (too many)."""
        for w in self.ways:
            for g in w.segs:
                g['loose'] = 0.0 if g['surface'].startswith('asphalt') or g['surface'] == 'concrete_slab' else 1.0
                g['slab'] = 1.0 if g['surface'] == 'concrete_slab' else 0.0
            self._holes(w)
            self._plan_pools(w)
        self.soft = {}
        if self.pave:
            self.pave.prepare(scale)
        tries = 0
        for _ in range(16):
            try:
                return [self.pave.region(k, ts, scale) if self.tag[ts[0]] == PAVED else self._region(k, ts, scale) for k, ts in enumerate(self.regions)]
            except BadBorder as e:
                # the base mesh is folded there: the measured ground takes what touches the fold too, so that its border lies
                # beside it. Where that does not help, the triangles stay
                at = np.isin(self.G.T, e.vertices).any(1)
                more = at & ~self.cut & ~self.made & (self.rail_dist(self.mid) > 3.5) & (np.sort(self.G.T, 1)[:, :-1] != np.sort(self.G.T, 1)[:, 1:]).all(1)
                if self.pave and tries < 6 and (self.tag[at] == PAVED).any() and more.any():
                    tries += 1
                    self.cut |= more
                    self.tag[more], self.owner[more] = PAVED, -1
                    self._components()
                    continue
                self.kept.append(e.points)
                self.fold |= set(np.nonzero(np.isin(self.G.T, e.vertices).any(1))[0].tolist())
                self.stay |= set(np.nonzero(np.isin(self.G.T, e.vertices).any(1))[0].tolist())
                self._slivers()
                self._long_edges()
                self._components()
        raise RuntimeError(f'tile {self.tile}: no clean border, {self.kept}')

    def _points(self, reg, ts, scale, border):
        """The vertices inside the region and the lines that must be edges of the mesh."""
        G = self.G
        A, B = border
        used = [k for k in np.unique(self.owner[ts]) if k >= 0]
        lines, grid, rings = [], [], []
        self.seams = []
        # the edge of the road where the region goes beyond it
        soft = self.soft_edges(ts.tolist())
        self.soft[reg] = tuple(G.V[[r[q] for r in soft]][:, [0, 2]] if soft else np.zeros((0, 2)) for q in (0, 1)) + (np.array([r[2] for r in soft], int),)
        loose = {(a, b) for a, b, _ in soft}
        half = {}
        for t in ts.tolist():
            f = G.T[t].tolist()
            for e in zip(f, f[1:] + f[:1]):
                half[e] = t
        for (a, b), t in half.items():
            u = half.get((b, a))
            if u is None or (b, a) in loose:
                continue
            if (a, b) in loose:                                # its part beside a hard surface
                p, q = G.V[a][[0, 2]], G.V[b][[0, 2]]
                T = np.linspace(0, 1, max(2, int(math.ceil(math.hypot(*(q - p)))) + 1))[:, None]
                L = p * (1 - T) + q * T
                hard = ~self.is_soft(self.ways[self.owner[t]], L[:, 0], L[:, 1])
                for part in np.split(np.arange(len(L)), np.nonzero(np.diff(hard.astype(int)))[0] + 1):
                    if hard[part[0]] and len(part) > 1:
                        self.seams.append((a if part[0] == 0 else -1, b if part[-1] == len(L) - 1 else -1, L[part]))
                continue
            # the edge of a road, of another road, of another ground: without a line there the new faces cross it in teeth
            if self.owner[t] > self.owner[u] or self.owner[t] == self.owner[u] and a < b and G.mat[t] != G.mat[u]:
                p, q = G.V[a][[0, 2]], G.V[b][[0, 2]]
                T = np.linspace(0, 1, max(2, int(math.ceil(math.hypot(*(q - p)))) + 1))[:, None]
                self.seams.append((a, b, p * (1 - T) + q * T))
        # loose ground: the border wanders, a second line inside it bounds the mixed strip
        after = dict(loose)
        starts = [a for a in after if a not in set(after.values())]
        while after:
            a = starts.pop() if starts else next(iter(after))
            run = [a]
            while run[-1] in after:
                run.append(after.pop(run[-1]))
            P = G.V[run][:, [0, 2]]
            S = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(P, axis=0).T))])
            if S[-1] < 0.5:
                continue
            q = np.linspace(0, S[-1], max(2, int(S[-1] / (0.35 * scale)) + 1))
            C = np.stack([np.interp(q, S, P[:, 0]), np.interp(q, S, P[:, 1])], 1)
            D = np.stack([np.interp(q + 0.25, S, P[:, 0]) - np.interp(q - 0.25, S, P[:, 0]), np.interp(q + 0.25, S, P[:, 1]) - np.interp(q - 0.25, S, P[:, 1])], 1)
            N = np.stack([-D[:, 1], D[:, 0]], 1) / np.maximum(np.linalg.norm(D, axis=1), 1e-9)[:, None]
            for back in (0.0, VERGE):
                L = C + N * (self.wander(C) - back)[:, None]
                t, _ = G.locate(L[:, 0], L[:, 1])
                ok = (t >= 0) & (self.comp[np.maximum(t, 0)] == reg)
                ok[ok] = seg_dist(L[ok], A, B, 4.0) > CLEAR
                for part in np.split(np.arange(len(L)), np.nonzero(~ok)[0]):
                    part = part[ok[part]]
                    if len(part) > 1:
                        lines.append(L[part])

        def inside(P, gap):
            P = np.asarray(P, np.float64).reshape(-1, 2)
            t, _ = G.locate(P[:, 0], P[:, 1])
            ok = (t >= 0) & (self.comp[np.maximum(t, 0)] == reg)
            ok[ok] = seg_dist(P[ok], A, B, 4.0) > gap
            return ok, t

        def owned(P, k, gap):
            """Inside the region, on the road k itself (not on a road that goes over it), true to its (s, o)."""
            ok, t = inside(P[:, :2], gap)
            ok &= self.owner[np.maximum(t, 0)] == k
            o, s = self.ways[k].project(P[:, 0], P[:, 1])
            return ok & (np.abs(o - P[:, 3]) < 0.03) & (np.abs(s - P[:, 2]) < 0.03)

        def polyline(k, rows):
            """A chain of rows (x, z, s, o): its valid vertices, an edge between two neighbours unless it leaves the
            road (at the inner side of a bend some rows in between are not valid)."""
            P = np.asarray(rows)
            P = P[owned(P, k, CLEAR)]
            if len(P) < 2:
                return
            ln = np.hypot(*np.diff(P[:, :2], axis=0).T)
            P = P[np.concatenate([[True], ln > 0.03])]
            mid = (P[1:, :2] + P[:-1, :2]) / 2
            em, t = inside(mid, CLEAR * 0.6)
            em &= (self.owner[np.maximum(t, 0)] == k) & (np.hypot(*np.diff(P[:, :2], axis=0).T) < 3.5)
            for part in np.split(P[:, :2], np.nonzero(~em)[0] + 1):
                if len(part) > 1:
                    lines.append(part)

        for k in used:
            w = self.ways[k]
            s = w.project(self.mid[ts[self.owner[ts] == k], 0], self.mid[ts[self.owner[ts] == k], 1])[1]
            a, b = max(0.0, s.min() - 1.5), min(w.L, s.max() + 1.5)
            for q, g in enumerate(w.segs):
                s0, s1 = max(a, g['s0']), min(b, g['s1'])
                if s1 - s0 < 0.05:
                    continue
                fine = g['depth'] > 0 or (g['potholes'] > 0 and not g['surface'].startswith('asphalt'))
                cross, along = (CROSS, ALONG * scale) if fine else (2 * CROSS, 2 * ALONG * scale)
                if g['slab']:
                    cross, along = w.half / 2, 1.5
                elif not g['mesh'] or not fine and g['surface'].startswith('asphalt'):
                    cross, along = 1.0, 1.5
                st = w.stations(s0, s1, along)
                sway = self.sway(w, st[:, 0]) if g['depth'] else np.zeros(len(st))
                m = int(math.ceil(w.half / cross))
                off = [cross * j for j in range(-m, m + 1)]
                row = lambda o: np.stack([st[:, 1] + st[:, 3] * o, st[:, 2] + st[:, 4] * o, st[:, 0], o], 1)
                for j, o in enumerate(off):
                    if g['slab'] and abs(o) < 1e-9:
                        continue
                    P = row(sway + o)
                    grid.append(P[owned(P, k, CLEAR)][:, :2])
                if g['grass']:
                    keep_st, st = st, w.stations(s0, s1, 0.35 * scale)
                    sw = self.sway(w, st[:, 0])
                    polyline(k, row(sw))                         # a vertex amid the grass: it is green there
                    for sg in (-1, 1):
                        c = self.crest(w, st[:, 0], sg)
                        polyline(k, row(sw + sg * c))
                        polyline(k, row(sw + sg * (c + 0.15)))
                    st = keep_st
                if g['broken']:
                    for sg in (-1, 1):
                        polyline(k, row(sg * (w.half - self.crumble(w, st[:, 0], sg))))
                if g['slab']:
                    for o in (-0.03, 0.0, 0.03):
                        polyline(k, row(np.full(len(st), o)))
                    for r in range(int(math.ceil(s0 / SLAB)), int(s1 / SLAB) + 1):
                        for ds in (-0.03, 0.0, 0.03):
                            if s0 < r * SLAB + ds < s1:
                                x, z, ux, uz = w.at(r * SLAB + ds)
                                for sg in (-1, 1):
                                    os_ = sg * np.linspace(0.03, w.half - CLEAR - 0.01, 4)
                                    polyline(k, np.stack([x - uz * os_, z + ux * os_, np.full(4, r * SLAB + ds), os_], 1))
                if q + 1 < len(w.segs) and self.look(g) != self.look(w.segs[q + 1]) and a < g['s1'] < b:
                    os_ = np.arange(-w.half + CLEAR + 0.01, w.half - CLEAR, 0.35)
                    js = self.joint(w, q, os_)
                    P = []
                    for o, s_ in zip(os_, js):
                        x, z, *_ = w.at(s_, o)
                        P.append((x, z, s_, o))
                    polyline(k, P)
            for hole in w.holes:
                if not (a < hole[0] < b):
                    continue
                if hole[4]:
                    outer, inner = self.hole_ring(w, hole, 1.0), self.hole_ring(w, hole, 0.74)
                    P = np.array(outer)
                    ok, t = inside(P, 0.2)
                    if ok.all() and (self.owner[t] == k).all():
                        rings.append((hole, outer, inner))
        return lines, grid, rings, [p for k in used for p in self.ways[k].pools if (lambda q: q[0].all() and (self.owner[q[1]] == k).all())(inside(np.array(p), 0.3))]

    def _region(self, reg, ts, scale):
        from mathutils import Vector
        from mathutils.geometry import delaunay_2d_cdt
        G = self.G
        half = {e for a, b, c in G.T[ts].tolist() for e in ((a, b), (b, c), (c, a))}
        directed = [e for e in sorted(half) if (e[1], e[0]) not in half]
        edges = [(min(e), max(e)) for e in directed]
        XZ = G.V[:, [0, 2]]
        border = XZ[[e[0] for e in edges]], XZ[[e[1] for e in edges]]
        field = self.fields[self.tag[ts[0]]] if self.tag[ts[0]] >= 0 else None
        self.seams = []
        lines, grid, rings, pools = field.points(self, reg, border) if field else self._points(reg, ts, scale, border)
        # the vertices in the order of their rank: border, holes, lines, grid; a later one too near to an earlier one goes
        org = np.array(self.rect[:2])
        P, E, taken, nb = [], [], {}, 0
        ids = {}

        def put(p, gap, use=False, rim=False):
            """The number of the new vertex at p; a vertex nearer than gap: None, or its number with `use`."""
            p = np.float64(np.float32(p))
            c = (int(p[0] // 0.25), int(p[1] // 0.25))
            for i in range(c[0] - 1, c[0] + 2):
                for k in range(c[1] - 1, c[1] + 2):
                    for q in taken.get((i, k), ()):
                        if math.hypot(P[q][0] - p[0], P[q][1] - p[1]) < gap:
                            return q if rim or use and q >= nb else None
            P.append((float(p[0]), float(p[1])))
            taken.setdefault(c, []).append(len(P) - 1)
            return len(P) - 1
        for e in edges:
            for v in e:
                if v not in ids:
                    ids[v] = len(P)
                    P.append((float(XZ[v, 0]), float(XZ[v, 1])))
                    taken.setdefault((int(XZ[v, 0] // 0.25), int(XZ[v, 1] // 0.25)), []).append(ids[v])
            E.append((ids[e[0]], ids[e[1]]))
        nb = len(P)
        # the vertices of the base inside the region keep its shape
        old = np.setdiff1d(np.unique(G.T[ts]), np.array(list(ids)))
        if len(old):
            for p in XZ[old[seg_dist(XZ[old], *border, reach=4.0) > 0.02]]:
                put(p, 0.02)
        self_holes = []
        walls = [(border[0], border[1])]
        for hole, outer, inner in rings:
            for ring in (outer, inner):
                q = [put(p, 0.0) for p in ring]
                E += list(zip(q, q[1:] + q[:1]))
                walls.append(ring_segs(ring))
            c = np.mean(inner, 0)
            put(c, 0.0)
            self_holes.append((hole, outer, inner))
        shores = []
        for ring in pools:
            if any(seg_dist(np.array(ring), *w_).min() < 0.12 for w_ in walls):
                continue
            q = [put(p, 0.0) for p in ring]
            E += list(zip(q, q[1:] + q[:1]))
            walls.append(ring_segs(ring))
            put(np.mean(ring, 0), 0.05)
            shores.append((ring, q, np.mean(ring, 0), max(math.dist(p, np.mean(ring, 0)) for p in ring)))

        def blocked(Q, f):
            """The points inside a hole or a puddle, or nearer to it than f."""
            m = np.zeros(len(Q), bool)
            for h, o_, _ in self_holes:
                m |= np.hypot(*(Q - np.mean(o_, 0)).T) < h[2] * 1.15 + f
            for ring, _, c, big in shores:
                n_ = np.nonzero(np.hypot(*(Q - c).T) < big + f)[0]
                if len(n_):
                    m[n_] |= in_poly(ring, Q[n_, 0], Q[n_, 1]) | (seg_dist(Q[n_], *ring_segs(ring)) < f)
            return m
        rim_p, rim_q = np.array(P[:nb]), np.array(E[:len(edges)])

        def on_rim(v):
            """The vertex of the border for the base vertex v: itself, or the one it nearly touches (v is not in the mesh then)."""
            if v < 0 or v in ids:
                return ids.get(v)
            d = np.hypot(*(rim_p - XZ[v]).T)
            return int(d.argmin()) if d.min() < 0.05 else None

        def seam(q, r, depth=0):
            """The edge q-r through the vertices of the border that lie on it (2 mm), none where it crosses the border."""
            a, b = np.array(P[q]), np.array(P[r])
            lo, hi = np.minimum(a, b) - 0.01, np.maximum(a, b) + 0.01
            v = np.nonzero((rim_p > lo).all(1) & (rim_p < hi).all(1))[0]
            twin = np.concatenate([[q, r], v[np.minimum(np.hypot(*(rim_p[v] - a).T), np.hypot(*(rim_p[v] - b).T)) < 2e-3]])
            v = v[~np.isin(v, twin)]
            v = v[seg_dist(rim_p[v], a[None], b[None]) < 2e-3]
            if len(v):
                k = int(v[np.argmin(np.hypot(*(rim_p[v] - a).T))])
                return seam(q, k, depth + 1) + seam(k, r, depth + 1) if depth < 60 else []
            c, d = rim_p[rim_q[:, 0]], rim_p[rim_q[:, 1]]
            m = (np.maximum(c, d) > lo).all(1) & (np.minimum(c, d) < hi).all(1) & ~np.isin(rim_q, twin).any(1)
            c, d = c[m], d[m]
            side = lambda p, u, w: (u[..., 0] - p[..., 0]) * (w[..., 1] - p[..., 1]) - (u[..., 1] - p[..., 1]) * (w[..., 0] - p[..., 0])
            return [] if ((side(a, b, c) * side(a, b, d) < 0) & (side(c, d, a) * side(c, d, b) < 0)).any() else [(q, r)]
        # an edge of the base between two surfaces: it may meet the border in its ends, and only there
        for a, b, ln in self.seams:
            chain = [q for q in [on_rim(a)] if q is not None]
            far = seg_dist(ln, *border, reach=4.0) > 0.03
            for p in ln[far & ~blocked(ln, 0.1)]:
                q = put(p, 0.05, rim=True)
                if not chain or chain[-1] != q:
                    chain.append(q)
            if on_rim(b) is not None:
                chain.append(on_rim(b))
            for q, r in zip(chain, chain[1:]):
                if q != r:
                    E += seam(q, r)
            walls.append((ln[:-1], ln[1:]))
        for ln in lines:
            # no line may touch the border: it would split an edge of it
            T = np.linspace(0, 1, 7)[:, None, None]
            near_ = seg_dist((ln[None, :-1] * (1 - T) + ln[None, 1:] * T).reshape(-1, 2), *border, reach=4.0).reshape(7, -1).min(0) < 0.06
            prev = None
            on = (seg_dist(ln, *border, reach=4.0) > 0.03) & ~blocked(ln, 0.1)
            for n_, p in enumerate(ln):
                if not on[n_]:
                    prev = None
                    continue
                if n_ and near_[n_ - 1]:
                    prev = None
                q = put(p, 0.05, use=True)
                if q is not None and prev is not None and q != prev:
                    E.append((prev, q))
                prev = q
            walls.append((ln[:-1], ln[1:]))
        WA, WB = np.concatenate([w_[0] for w_ in walls[1:]] or [np.zeros((0, 2))]), np.concatenate([w_[1] for w_ in walls[1:]] or [np.zeros((0, 2))])
        for pts in grid:
            if not len(pts):
                continue
            for p in pts[(seg_dist(pts, WA, WB, 2.0) > 0.07) & ~blocked(pts, 0.0)]:
                put(p, 0.11)
        res = delaunay_2d_cdt([Vector((x - org[0], z - org[1])) for x, z in P], E, [], 0, 1e-6)
        rv, faces, orig = res[0], res[2], res[3]
        if len(rv) != len(P) or any(len(o) != 1 for o in orig):
            # a crossing of two lines or a merged vertex: only allowed away from the border
            for o in orig:
                if len([q for q in o if q < nb]) > 1:
                    raise BadBorder(G, {v for v, q in ids.items() if q in o})
        X = np.array([P[min(o)] if o else tuple(np.float64(np.float32((v.x + org[0], v.y + org[1])))) for v, o in zip(rv, orig)])
        base = np.array([min(o) if o and min(o) < nb else -1 for o in orig])
        F = np.array([f for f in faces if len(f) == 3])
        F = F[:, ::-1]                               # up in the game frame: clockwise in (x, z)
        # inside = from the faces on the inner side of a border edge to all faces that no border edge parts from them
        # (the place of the middle of a sliver at the border tells nothing)
        num = {b_: v for v, b_ in enumerate(base.tolist()) if b_ >= 0}
        rim = {(num[ids[a_]], num[ids[b_]]) for a_, b_ in directed}
        half = {}
        for f, (a_, b_, c_) in enumerate(F.tolist()):
            half[a_, b_], half[b_, c_], half[c_, a_] = f, f, f
        stack = [half[e] for e in rim if e in half]
        seen = set(stack)
        while stack:
            a_, b_, c_ = F[stack.pop()].tolist()
            for e in ((a_, b_), (b_, c_), (c_, a_)):
                q = half.get((e[1], e[0]))
                if e not in rim and q is not None and q not in seen:
                    seen.add(q)
                    stack.append(q)
        F = F[sorted(seen)]
        M = X[F].mean(1)
        t = G.locate(M[:, 0], M[:, 1])[0]
        off = (t < 0) | (self.comp[np.maximum(t, 0)] != reg)      # such a sliver: the triangle beside it
        if off.any():
            own_ = np.asarray(ts)
            t[off] = own_[np.argmin(((M[off][:, None] - self.mid[own_][None]) ** 2).sum(2), 1)]
        # the border of the new faces is the border of the old ones
        back = {q: v for v, q in ids.items()}
        count = {}
        for f in F.tolist():
            for a, b in zip(f, f[1:] + f[:1]):
                key = (min(a, b), max(a, b))
                count[key] = count.get(key, 0) + 1
        new = {tuple(sorted((back.get(int(base[a]), -1 - a), back.get(int(base[b]), -1 - b)))) for (a, b), n in count.items() if n == 1}
        if new != set(edges):
            raise BadBorder(G, {v for e in new ^ set(edges) for v in e if v >= 0})
        # heights
        vt, vb = G.locate(X[:, 0], X[:, 1])
        for v in np.nonzero(vt < 0)[0]:
            if base[v] < 0:
                raise RuntimeError(f'tile {self.tile}: a vertex off the ground')
        y0 = self.base_at(X, vt, vb, G.V[:, 1])
        dist = seg_dist(X, *border, reach=4.0)
        rel = field.relief(X, dist) if field else self._relief(X, vt, dist)
        for hole, outer, inner in self_holes:
            m = in_poly(inner, X[:, 0], X[:, 1])
            for p in inner:
                m |= np.hypot(X[:, 0] - np.float32(p[0]), X[:, 1] - np.float32(p[1])) < 1e-3
            rel[m] = np.minimum(rel[m], -hole[3] * (0.85 + 0.3 * noise(X[m, 0] * 5, X[m, 1] * 5, seed=9)))
        # between its vertices the new mesh can lie 1 .. 2 cm under a bump of the base: the limit holds there too
        rel = np.clip(rel, -DITCH + 0.002 if field else -RELIEF + 0.02, RELIEF)
        y = y0 + rel
        for q in np.nonzero(base >= 0)[0]:
            y[q] = G.V[back[int(base[q])], 1]
        kind, own = field.classes(M) if field else self._classes(reg, X, F, M, t, self_holes)
        # the water: a flat face at one level inside its outline
        where = {min(o): v for v, o in enumerate(orig) if o}
        for ring, ids_, c, big in shores:
            sh = np.array([where[q] for q in ids_])
            m = (np.hypot(X[:, 0] - c[0], X[:, 1] - c[1]) < big + 0.01) & in_poly(ring, X[:, 0], X[:, 1])
            m[sh] = True
            level = float(np.float32(y[sh].min() - 0.004))
            if np.ptp(y[sh]) > 0.075 or (base[m] >= 0).any() or dist[sh].min() < 0.2 or level < (y0[m] - RELIEF).max() + 0.015:
                continue
            y[m] = level
            by = ~m & (base < 0) & (np.hypot(X[:, 0] - c[0], X[:, 1] - c[1]) < big + 0.6) & (y < level + 0.003)
            y[by] = level + 0.003
            kind[in_poly(ring, M[:, 0], M[:, 1])] = RD + 'puddle'
        for hole, outer, inner in self_holes:
            if hole[5]:
                m = in_poly(inner, X[:, 0], X[:, 1])
                for p in inner:
                    m |= np.hypot(X[:, 0] - np.float32(p[0]), X[:, 1] - np.float32(p[1])) < 1e-3
                level = float(np.float32(min(y[m].min() + 0.45 * hole[3], (y0[m] - 0.008).min())))
                if level < (y0[m] - RELIEF).max() + 0.005:           # on a slope a hole holds no water
                    continue
                y[m] = level
                kind[kind == 'pit'] = np.where(in_poly(inner, M[kind == 'pit'][:, 0], M[kind == 'pit'][:, 1]), RD + 'puddle', 'pit')
        # how much of its own colour the ground has beside the grass
        loose = np.zeros(len(X), bool)
        if field:
            mix = field.mix(X)
        else:
            v, _ = self.verge(reg, X, (vt >= 0) & (self.owner[np.maximum(vt, 0)] >= 0))
            mix, loose = np.clip(v / VERGE, 0, 1), np.abs(v) < 8
            for k in np.unique(own[own >= 0]):
                w = self.ways[k]
                if any(g['grass'] for g in w.segs):
                    o, s_ = w.project(X[:, 0], X[:, 1])
                    o = o - self.sway(w, s_)
                    c = self.crest(w, s_, np.sign(o))
                    mix = np.where((c > 0) & (np.abs(o) < w.half), np.minimum(mix, np.clip((np.abs(o) - c) / 0.15, 0, 1)), mix)
        out = dict(V=np.stack([X[:, 0], y, X[:, 1]], 1), F=F, mat=kind, own=own, y0=y0, base=np.array([back.get(int(b), -1) for b in base]), dist=dist, holes=self_holes, field=field, mix=mix, loose=loose, pools=len(shores))
        return out

    def _relief(self, X, vt, dist):
        rel, left = np.zeros(len(X)), np.ones(len(X))
        for k, w in enumerate(self.ways):
            if w.cls == 'path':
                continue
            o, s = w.project(X[:, 0], X[:, 1])
            on = smooth((w.half + 0.05 - np.abs(o)) / 0.5) * smooth(np.minimum(s, w.L - s) / 1.5 + 0.02)
            m = on > 0
            if not m.any():
                continue
            rel[m] += (self.relief(w, s[m], o[m]) * on[m] * left[m])
            left *= 1 - on
        return rel * smooth((dist - 0.04) / 0.42)

    def _classes(self, reg, X, F, M, t, holes):
        """The material of each new face and its road."""
        own = self.owner[t].copy()
        mat = self.G.mat[t].copy()
        d, k = self.verge(reg, M, own >= 0)
        near_ = (k >= 0) & (np.abs(d) < 8)
        gone = near_ & (d <= 0) & (own >= 0)
        mat[gone], own[gone] = GRASS, -1
        come = near_ & (d > 0) & (own < 0) & (mat == GRASS)              # not over a sidewalk or a road that another tool made
        own[come] = k[come]
        for k in [k for k in np.unique(own) if k >= 0]:
            m = np.nonzero(own == k)[0]
            w = self.ways[k]
            o, s = w.project(M[m, 0], M[m, 1])
            q = self.seg_at(w, s, o)
            mat[m] = np.array([self.look(g) for g in w.segs], object)[q]
            plain = m[np.array([not g['mesh'] for g in w.segs])[q]]
            mat[plain] = self.G.mat[t[plain]]
            grass = np.array([g['grass'] for g in w.segs])[q] > 0
            c = o - self.sway(w, s)
            mat[m[grass & (np.abs(c) < self.crest(w, s, np.sign(c)))]] = 'crest'
            broken = np.array([g['broken'] for g in w.segs])[q] > 0
            e = np.where(o > 0, self.crumble(w, s, 1), self.crumble(w, s, -1))
            mat[m[broken & (np.abs(o) > w.half - e)]] = RD + 'gravel'
            slab = np.array([g['slab'] for g in w.segs])[q] > 0
            if slab.any():
                # a joint: all three vertices on its lines
                f = F[m[slab]]
                fo, fs = w.project(X[f, 0], X[f, 1])
                js = np.abs((fs + SLAB / 2) % SLAB - SLAB / 2)
                mat[m[slab][(js < 0.034).all(1) | (np.abs(fo) < 0.034).all(1)]] = RD + 'mud'
        for hole, outer, inner in holes:
            mat[in_poly(outer, M[:, 0], M[:, 1])] = 'rim'
            mat[in_poly(inner, M[:, 0], M[:, 1])] = 'pit'
        return mat, own

    # ---- output

    def emit(self, regions, add):
        """The meshes, one per material. The pits and the water have their own normals: their edges are sharp."""
        i, j = self.tile
        G = self.G
        groups = {}
        for r in regions:
            if r.get('pave'):
                continue
            V, F, mat = r['V'], r['F'], r['mat']
            A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
            fn = np.cross(B - A, C - A)
            long_ = np.max([np.linalg.norm(q, axis=1) for q in (B - A, C - B, A - C)], 0)
            fn[np.linalg.norm(fn, axis=1) < 0.03 * long_] = 0            # a needle turns the normals of the vertices beside it
            soft = ~np.isin(mat, ('rim', 'pit', RD + 'puddle'))
            N = np.zeros((2, len(V), 3))
            for q in range(3):
                np.add.at(N[0], F[soft, q], fn[soft])
                np.add.at(N[1], F[~soft, q], fn[~soft])
            N[1][np.abs(N[1]).sum(1) == 0] = (0, 1, 0)
            has = r['base'] >= 0
            N /= np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-12)
            old = G.N[r['base'][has]]
            # the normal of the base, so the light has no seam; not where a needle of the base spoiled it
            N[0][has] = np.where(((old * N[0][has]).sum(1) > 0.94)[:, None] | (np.abs(N[0][has]).sum(1) == 0)[:, None], old, N[0][has])
            N[0][N[0][:, 1] < 0.8] = (0, 1, 0)                          # the wall of 1 .. 5 cm along such a needle
            tint, edge = self._tints(r)
            for m in sorted(set(mat.tolist())):
                sel = np.nonzero(mat == m)[0]
                name = {'rim': RD + 'asphalt_old', 'pit': RD + 'gravel', 'crest': GRASS}.get(m, m)
                g = groups.setdefault(name, dict(V=[], F=[], uv=[], col=[], N=[], n=0))
                f = F[sel]
                used, back = np.unique(f, return_inverse=True)
                P = V[used]
                g['F'].append(back.reshape(-1, 3) + g['n'])
                g['n'] += len(used)
                g['V'].append(P)
                g['N'].append(np.tile((0.0, 1.0, 0.0), (len(used), 1)) if name == RD + 'puddle' else N[1 if m in ('rim', 'pit') else 0][used])
                g['uv'].append(r['field'].uv(name, V, f) if r['field'] else self._uv(name, V, f, r['own'][sel]))
                if m in edge:                               # the material of the base ground: the distance to its border (autumn.js)
                    c = np.repeat(edge[m][f][..., None], 3, 2)
                else:
                    k = {'rim': 0.55, 'pit': 0.62}.get(m, 1.0)
                    own_ = np.array({**TONE, **LOOSE}.get(name.replace(RD, ''), mean_of(name)))
                    mix, bg = r['mix'], np.array(EDGE)
                    if r['field']:
                        bare, rim, crop = mix
                        ground_ = r['field'].crop
                        if ground_:
                            bg = np.where(crop[:, None], mean_of(ground_) * tint * r['field'].stain(V[:, 0], V[:, 2])[:, None], np.array(EDGE))
                        mix = rim if name == ground_ else bare
                    colour = own_ * tint * (r['field'].stain(V[:, 0], V[:, 2])[:, None] if r['field'] and name == r['field'].crop else 1.0)
                    if m in ('rim', 'pit', RD + 'puddle'):
                        mix = np.ones(len(V))
                    colour = colour * mix[:, None] + bg * (1 - mix[:, None])
                    c = (colour * k / mean_of(name))[f]
                g['col'].append(np.clip(c, 0, 1))
        total = 0
        for name, g in sorted(groups.items()):
            F = np.concatenate(g['F'])
            total += len(F)
            add(f"solid__rd_{i}_{j}_{name.replace('k16_dt_rd_', '').replace('k16_', '')}", name, np.concatenate(g['V']).tolist(), F.tolist(),
                np.concatenate(g['uv']).reshape(-1, 2).tolist(), np.concatenate(g['col']).reshape(-1, 3).tolist(), normals=np.concatenate(g['N']).tolist())
        return total + (self.pave.emit([r for r in regions if r.get('pave')], add) if self.pave else 0)

    def _uv(self, name, V, f, own):
        t = TILE_M[name if name in TILE_M else name.replace(RD, '')]
        x, z = V[f, 0], V[f, 2]
        if name in (RD + 'sett', RD + 'concrete_slab'):         # laid along the road: the direction at the middle of the face
            uv = np.zeros((*f.shape, 2))
            for k in np.unique(own):
                m = own == k
                w = self.ways[k]
                q = np.clip(np.searchsorted(w.S, w.project(x[m].mean(1), z[m].mean(1))[1], side='right') - 1, 0, len(w.ln) - 1)
                U, P, S = w.U[q][:, None], w.P[q][:, None], w.S[q][:, None]
                dx, dz = x[m] - P[..., 0], z[m] - P[..., 1]
                uv[m] = np.stack([(S + dx * U[..., 0] + dz * U[..., 1]) / t, (dz * U[..., 0] - dx * U[..., 1]) / t], 2)
            return uv
        return np.stack([x / t, -z / t], 2)

    def _tints(self, r):
        """(the colour of each vertex for the new materials, {base material: distance value})."""
        V = r['V']
        x, z = V[:, 0], V[:, 2]
        big, small = noise(x * 0.35, z * 0.35, seed=21), noise(x * 2.3, z * 2.3, seed=22)
        v = 0.86 + 0.18 * big + 0.12 * small
        low = np.clip((r['y0'] - V[:, 1]) / 0.07, -0.6, 1.0)
        v = v * (1 - 0.34 * np.maximum(low, 0)) * (1 + 0.10 * np.maximum(-low, 0))         # damp in the ruts, dry on the crest
        warm = 0.03 * (big - 0.5)
        tint = np.stack([v * (1 + warm), v, v * (1 - warm)], 1)
        edge = {}
        for m in [m for m in set(r['mat'].tolist()) if m == 'crest' or m.startswith('k16_') and not m.startswith('k16_dt_')]:
            f = r['mat'] == m
            d = np.full(len(V), 1.0)
            other = np.unique(r['F'][~f])
            mine = np.unique(r['F'][f])
            shared = np.intersect1d(mine, other)
            to = self._to(V, mine, shared) if len(shared) else np.full(len(mine), 9.0)
            if m == 'crest':
                # the narrow strip between the ruts: 0 at its edge and rising fast (grass.js grows blades from 0.1 on)
                d[mine] = np.minimum(1.0, 2.4 * to)
            else:
                t, b = self.G.locate(x[mine], z[mine])
                old = self.base_at(np.stack([x[mine], z[mine]], 1), t, b, self.G.C)
                if m == GRASS:
                    # beside a border of its own the grass is bare over 0.2 m; the value of the base (its border was elsewhere)
                    # counts at the rim of the region and beside hard roads
                    own_ = (r['base'][mine] < 0) & ((to < 2.5) if r['field'] else r['loose'][mine])
                    d[mine] = np.where(own_, np.minimum(1.0, 1.5 * to), np.minimum(old, 1.5 * to))
                else:
                    d[mine] = np.minimum(old, 0.25 + to / 2)
            edge[m] = d
        return tint, edge

    @staticmethod
    def _to(V, a, b):
        if len(b) > 600:                              # far more than the nearest one matters: by blocks of 16 m
            out = np.full(len(a), 9.0)
            ka, kb = (V[a][:, [0, 2]] // 16).astype(int), (V[b][:, [0, 2]] // 16).astype(int)
            for c in np.unique(ka, axis=0):
                m = np.nonzero((ka == c).all(1))[0]
                q = b[(np.abs(kb - c) <= 1).all(1)]
                if len(q):
                    out[m] = Roads._to(V, a[m], q) if len(q) <= 600 else np.min([Roads._to(V, a[m], q[z:z + 600]) for z in range(0, len(q), 600)], 0)
            return out
        out = np.empty(len(a))
        for q in range(0, len(a), 2000):
            A = V[a[q:q + 2000]][:, None, [0, 2]] - V[b][None][:, :, [0, 2]]
            out[q:q + 2000] = np.sqrt((A * A).sum(2).min(1))
        return out

    def gcut(self):
        out = {}
        for m in sorted(set(self.G.key[self.cut].tolist())):
            sel = self.cut & (self.G.key == m)
            out[m] = dict(n=int(self.G.counts[m]), t=sorted(self.G.num[sel].tolist()))
        return out


def runs(extras):
    """The extras of a file with the lists of its cut triangles as runs `r` = [first, how many, ...]: a tenth of the text."""
    def short(cut):
        r = []
        for t in cut['t']:
            if r and r[-2] + r[-1] == t:
                r[-1] += 1
            else:
                r += [t, 1]
        return dict(n=cut['n'], r=r)
    out = dict(extras)
    if out.get('gcut'):
        out['gcut'] = {m: short(c) for m, c in out['gcut'].items()}
    if out.get('ccut'):
        out['ccut'] = short(out['ccut'])
    return out


def final_ground(R, regions):
    """The surface that a player sees: the base ground without the cut triangles, and the new faces."""
    G = R.G
    keep = np.nonzero(~R.cut)[0]
    V, T, mat = [G.V], [G.T[keep]], [G.mat[keep]]
    n = len(G.V)
    for r in regions:
        V.append(r['V'])
        T.append(r['F'] + n)
        mat.append(r['mat'])
        n += len(r['V'])
    return Ground(np.concatenate(V), np.concatenate(T), np.concatenate(mat))


# ============================================================================= decals

# the picture of k16_dt_decal: rows over the whole width (the texture repeats along u), then square cells.
# name -> (v0, v1 in 1/1024 from the bottom, metres of the width, metres of one repeat along u)
ROWS = {'crack': (900, 1020, 0.70, 5.6), 'gravel': (772, 892, 0.70, 5.6), 'mud': (644, 764, 0.70, 5.6), 'line': (580, 636, 0.14, 2.56), 'tar': (516, 572, 0.16, 2.93)}
CELLS = {'patch_a': (0, 0), 'patch_b': (1, 0), 'web': (2, 0), 'manhole': (3, 0), 'grate': (0, 1), 'oil': (1, 1), 'star': (2, 1), 'leaves': (3, 1)}


def cell_uv(name):
    c, r = CELLS[name]
    p = 6
    return (c * 256 + p) / 1024, (r * 256 + p) / 1024, ((c + 1) * 256 - p) / 1024, ((r + 1) * 256 - p) / 1024




class Decals:
    """Rectangles on the ground, cut by the triangles they lie on. A rectangle that overlaps an earlier one is refused."""

    def __init__(self, ground, budget):
        self.g, self.budget = ground, budget
        self.V, self.F, self.uv, self.col = [], [], [], []
        self.polys, self.cells = [], {}

    def free(self, poly):
        xs, zs = [p[0] for p in poly], [p[1] for p in poly]
        cells = [(i, k) for i in range(int(min(xs) // 4), int(max(xs) // 4) + 1) for k in range(int(min(zs) // 4), int(max(zs) // 4) + 1)]
        for c in cells:
            for q in self.cells.get(c, ()):
                if convex_overlap(poly, self.polys[q]):
                    return None
        return cells

    def put(self, poly, uv, on, tint=(1, 1, 1), whole=False):
        """poly: 4 points (x, z) of a convex quad; on(material) -> bool: the faces that may carry it; whole: only when
        all of it lies on such faces."""
        if len(self.F) > self.budget:
            return False
        cells = self.free(poly)
        if cells is None:
            return False
        xs, zs = [p[0] for p in poly], [p[1] for p in poly]
        V, T = self.g.V, self.g.T
        faces, got = [], 0.0
        want = abs(area2(list(poly))) / 2
        near_ = self.g.near(min(xs), min(zs), max(xs), max(zs))
        for a, b, c in ((0, 1, 2), (0, 2, 3)):
            tri = [poly[a], poly[b], poly[c]]
            q = [uv[a], uv[b], uv[c]]
            if area2(tri) < 0:
                tri.reverse()
                q.reverse()
            (x0, z0), (x1, z1), (x2, z2) = tri
            det = (x1 - x0) * (z2 - z0) - (x2 - x0) * (z1 - z0)
            if det < 1e-9:
                continue
            for t in near_:
                if not on(self.g.mat[t]):
                    continue
                P = V[T[t]]
                G = [(p[0], p[2]) for p in P.tolist()]
                if max(p[0] for p in G) < min(x0, x1, x2) or min(p[0] for p in G) > max(x0, x1, x2) or max(p[1] for p in G) < min(z0, z1, z2) or min(p[1] for p in G) > max(z0, z1, z2):
                    continue
                out = clip_convex(G, tri)
                if len(out) < 3:
                    continue
                ar = abs(area2(out)) / 2
                if ar < 2e-5:
                    continue
                got += ar
                # the height on the plane of the ground triangle
                e1, e2 = P[1] - P[0], P[2] - P[0]
                nx, ny, nz = np.cross(e1, e2)
                if ny < 0.03 * max(np.linalg.norm(e1), np.linalg.norm(e2)):          # a needle of the base: a wall, not ground
                    continue
                pts, tex = [], []
                for x, z in out:
                    y = P[0][1] - (nx * (x - P[0][0]) + nz * (z - P[0][2])) / ny
                    l1 = ((x - x0) * (z2 - z0) - (x2 - x0) * (z - z0)) / det
                    l2 = ((x1 - x0) * (z - z0) - (x - x0) * (z1 - z0)) / det
                    pts.append((float(x), float(y), float(z)))
                    tex.append(tuple(q[0][k] * (1 - l1 - l2) + q[1][k] * l1 + q[2][k] * l2 for k in (0, 1)))
                if area2(out) > 0:                  # up: clockwise in (x, z)
                    pts.reverse()
                    tex.reverse()
                faces.append((pts, tex))
        if not faces or (whole and got < 0.995 * want):
            return False
        for pts, tex in faces:
            n = len(self.V)
            self.V += pts
            for k in range(1, len(pts) - 1):
                self.F.append([n, n + k, n + k + 1])
                self.uv += [tex[0], tex[k], tex[k + 1]]
                self.col += [tint] * 3
        for c in cells:
            self.cells.setdefault(c, []).append(len(self.polys))
        self.polys.append([tuple(p) for p in poly])
        return True

    def strip(self, way, s0, s1, o0, o1, row, on, tint=(1, 1, 1), step=3.0, whole=False):
        """A band along the road between two offsets (numbers or functions of s); o0 is the lower edge of the row."""
        v0, v1, _, rep = ROWS[row]
        f = lambda o, s: o(s) if callable(o) else o
        cuts = sorted({s0, s1, *[float(s) for s in way.S if s0 < s < s1], *np.arange(s0 + step, s1 - 0.3 * step, step).tolist()})
        for a, b in zip(cuts, cuts[1:]):
            if b - a < 0.05:
                continue
            quad = []
            for s, eps in ((a, 1e-6), (b, -1e-6)):
                x, z, ux, uz = way.at(s + eps)
                # on a bend both pieces end on the line between their normals
                k = int(np.argmin(np.abs(way.S - s)))
                m = 1.0
                nx, nz = -uz, ux
                if abs(way.S[k] - s) < 1e-3 and 0 < k < len(way.ln):
                    n0, n1 = way.U[k - 1], way.U[k]
                    nx, nz = -(n0[1] + n1[1]), n0[0] + n1[0]
                    ln = math.hypot(nx, nz) or 1.0
                    nx, nz = nx / ln, nz / ln
                    m = 1 / max(0.5, nx * -uz + nz * ux)
                for o in (f(o0, s), f(o1, s)):
                    quad.append((x + nx * o * m, z + nz * o * m, s, 0 if o is None else 1))
            p = [quad[0], quad[2], quad[3], quad[1]]
            pts = [(q[0], q[1]) for q in p]
            if any((pts[k - 1][0] - pts[k][0]) * (pts[(k + 1) % 4][1] - pts[k][1]) - (pts[k - 1][1] - pts[k][1]) * (pts[(k + 1) % 4][0] - pts[k][0]) == 0 for k in range(4)):
                continue
            self.put(pts, [(a / rep, v0 / 1024), (b / rep, v0 / 1024), (b / rep, v1 / 1024), (a / rep, v1 / 1024)], on, tint, whole)

    def cell(self, way, s, o, w, h, name, on, turn=0.0, tint=(1, 1, 1), whole=True):
        x, z, ux, uz = way.at(s, o)
        c, d = math.cos(turn), math.sin(turn)
        ux, uz = ux * c - uz * d, ux * d + uz * c
        u0, v0, u1, v1 = cell_uv(name)
        p = [(x + ux * a * w / 2 - uz * b * h / 2, z + uz * a * w / 2 + ux * b * h / 2) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        return self.put(p, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], on, tint, whole)


def road_decals(R, ground, budget):
    D = Decals(ground, budget)
    x0, z0, x1, z1 = R.rect
    inside = lambda w, s: (lambda p: x0 - 2 < p[0] < x1 + 2 and z0 - 2 < p[1] < z1 + 2)(w.at(s))
    rail = lambda w, s: R.rail_dist(np.array([w.at(s)[:2]]))[0] < 5
    asphalt = lambda m: m in (ASPHALT, RD + 'asphalt', RD + 'asphalt_old')
    segs = [(w, k, g) for w in R.ways if w.cls != 'path' for k, g in enumerate(w.segs) if any(inside(w, s) for s in np.linspace(g['s0'], g['s1'], 6))]
    segs = [q for q in segs if not rail(q[0], (q[2]['s0'] + q[2]['s1']) / 2)]

    def inner(w, s0, s1):
        """Not in the mouth of a road that goes over this one."""
        k = R.ways.index(w)
        for v in R.ways[:k]:
            for s in np.linspace(s0, s1, 4):
                x, z, *_ = w.at(s)
                if abs(v.project(np.array([x]), np.array([z]))[0][0]) < v.half + 0.6:
                    return False
        return True
    # what is a thing of the road first, the dirt last
    for w, k, g in segs:
        for q in range(g['manholes']):
            s = g['s0'] + (q + 0.5) * (g['s1'] - g['s0']) / g['manholes']
            D.cell(w, s, 0.45 * w.half * (1 if q % 2 else -1), 0.86, 0.86, 'manhole', asphalt, tint=(0.8, 0.8, 0.8))
        if not g['surface'].startswith('asphalt'):
            continue
        L, r = g['s1'] - g['s0'], lambda *a: h01(w.id, k, *a)
        white = (0.78, 0.78, 0.74)
        if g['marking'] in ('centre_dashed', 'centre_solid', 'edge_lines') and L > 8:
            n = int(L // 8)
            for q in range(n):
                a = g['s0'] + (q + 0.3) * L / n
                b = a + (2.0 if g['marking'] != 'centre_solid' else L / n)
                if g['marking'] == 'centre_solid':
                    a, b = a - 0.3 * L / n, b - 0.3 * L / n
                if inner(w, a, b):
                    D.strip(w, a, b, -0.07, 0.07, 'line', asphalt, white, 8.0)
            if g['marking'] == 'edge_lines':
                for sg in (-1, 1):
                    D.strip(w, g['s0'], g['s1'], sg * (w.half - 0.35) - 0.07, sg * (w.half - 0.35) + 0.07, 'line', asphalt, white, 8.0)
        elif g['marking'] == 'zebra':
            for q in range(int((2 * w.half - 0.6) // 0.9)):
                o = -w.half + 0.55 + q * 0.9
                s = (g['s0'] + g['s1']) / 2
                D.strip(w, s - 2, s + 2, o, o + 0.45, 'line', asphalt, white, 8.0)
        for q in range([0, 0, 1, 2][min(3, g['wear'])] + (3 if g['surface'] == 'asphalt_patched' else 0)):
            pw, ph = 1.0 + 1.6 * r('pw', q), 0.8 + 0.9 * r('ph', q)
            for tri in range(4):
                s, o = g['s0'] + 1.4 + r('ps', q, tri) * max(0.1, L - 2.8), (2 * r('po', q, tri) - 1) * max(0.0, w.half - ph / 2 - 0.55)
                if D.cell(w, s, o, pw, ph, 'patch_a' if r('pk', q) < 0.5 else 'patch_b', asphalt, turn=0.06 * (r('pt', q) - 0.5), tint=(0.9, 0.9, 0.9)):
                    break
        for q in range([0, 0, 1, 3][min(3, g['wear'])]):
            size = 1.1 + 0.9 * r('ws', q)
            D.cell(w, g['s0'] + 1.5 + r('w', q) * max(0.1, L - 3), (1 if r('wo', q) < 0.5 else -1) * max(0.0, min(w.half - size / 2 - 0.5, w.half * 0.5)), size, size, 'web' if r('wk', q) < 0.6 else 'star', asphalt, turn=r('wt', q) * 6.28)
        for q in range([0, 1, 2, 4][min(3, g['wear'])]):
            # across the road, from the edge to the middle or beyond
            s = g['s0'] + 1 + r('t', q) * max(0.1, L - 2)
            x, z, ux, uz = w.at(s)
            a, b = -w.half + 0.55, (w.half - 0.55) * (1 if r('tl', q) < 0.4 else 0.1 + 0.6 * r('tm', q))
            sk = 0.5 * (r('tk', q) - 0.5)
            v0, v1, wd, rep = ROWS['crack']
            p = [(x + ux * (e + sk * o) - uz * o, z + uz * (e + sk * o) + ux * o) for o, e in ((a, -wd / 2), (b, -wd / 2), (b, wd / 2), (a, wd / 2))]
            u = r('tu', q)
            D.put(p, [(u, v0 / 1024), (u + (b - a) / rep, v0 / 1024), (u + (b - a) / rep, v1 / 1024), (u, v1 / 1024)], asphalt)
        for q in range([0, 1, 1, 2][min(3, g['wear'])]):
            ln = 4 + 7 * r('ll', q)
            s = g['s0'] + r('ls', q) * max(0.0, L - ln)
            o = (1 if r('lo', q) < 0.5 else -1) * w.half * (0.35 + 0.3 * r('lp', q))
            tar = g['surface'] == 'asphalt_patched' and r('lt', q) < 0.6
            D.strip(w, s, min(s + ln, g['s1']), o - (0.08 if tar else 0.35), o + (0.08 if tar else 0.35), 'tar' if tar else 'crack', asphalt, step=4.0)
        if r('oil') < 0.25:
            D.cell(w, g['s0'] + 2 + r('os') * max(0.1, L - 4), 0.5 * w.half * (1 if r('oo') < 0.5 else -1), 0.9, 0.9, 'oil', asphalt, turn=r('ot') * 6)
    for w, k, g in segs:
        s0, s1 = g['s0'], g['s1']
        on_road = g['surface'].startswith('asphalt')
        for sg in (-1, 1):
            if on_road:
                # sand and mud in the gutter; the lower edge of the row is opaque
                D.strip(w, s0, s1, sg * w.half, sg * (w.half - 0.42), 'gravel' if g['shoulder'] == 'gravel' else 'mud', asphalt, (0.8, 0.8, 0.8), 6.0)
            if not g['curb'] and R.look(g) not in (RD_DIRT, RD_MUD) and (not on_road or g['shoulder'] in ('gravel', 'dirt') or g['wear'] >= 2):
                row = 'gravel' if g['surface'] == 'gravel' or on_road and g['shoulder'] != 'dirt' else 'mud'
                D.strip(w, s0, s1, sg * w.half, sg * (w.half + 0.7), row, lambda m: m == GRASS, (0.85, 0.85, 0.85), 6.0)
    # the ballast that rolled off the railway
    for r in R.rails:
        if r['kind'] != 'rail':
            continue
        w = Way(dict(id=r['id'], cls='track', surface='ballast', curb=False, lit=False, width=r['width'], sidewalk=None, pts=r['pts']))
        for s in np.arange(0, w.L, 10.0):
            if inside(w, s) and inside(w, min(w.L, s + 10)):
                for sg in (-1, 1):
                    D.strip(w, s, min(w.L, s + 10), sg * w.half, sg * (w.half + 0.7), 'gravel', lambda m: m == GRASS, (0.75, 0.72, 0.7), 10.0)
    return D


def decal_atlas(size=1024):
    """The picture of k16_dt_decal: H x W x 4, sRGB 0..1 and alpha, the first row at the bottom (Blender)."""
    n = 1024
    out = np.zeros((n, n, 4), np.float32)
    X, Y = np.meshgrid(np.arange(n), np.arange(n))

    def wrap(x, y, cell, seed, cells=None):
        """Noise that repeats over the width of the picture."""
        c = n // cell
        fx, fy = x / cell, y / cell
        ix, iy = np.floor(fx), np.floor(fy)
        tx, ty = smooth(fx - ix), smooth(fy - iy)
        h = lambda a, b: _hash2(np.mod(a, c), b, seed)
        return (h(ix, iy) * (1 - tx) + h(ix + 1, iy) * tx) * (1 - ty) + (h(ix, iy + 1) * (1 - tx) + h(ix + 1, iy + 1) * tx) * ty

    fine = 0.5 * wrap(X, Y, 4, 1) + 0.3 * wrap(X, Y, 2, 2) + 0.2 * wrap(X, Y, 16, 3)

    def row(name):
        v0, v1, *_ = ROWS[name]
        s = slice(v0, v1)
        return s, (Y[s] - v0) / (v1 - v0), X[s], Y[s]
    # a crack: a dark line that wanders, with side branches and crumbled edges
    s, t, x, y = row('crack')
    a = np.zeros(t.shape)
    for q, (amp, width, seed) in enumerate(((0.26, 0.022, 11), (0.40, 0.010, 12), (0.40, 0.009, 13))):
        c = 0.5 + amp * (2 * (0.6 * wrap(x, 0 * y, 128, seed) + 0.28 * wrap(x, 0 * y, 32, seed + 3) + 0.12 * wrap(x, 0 * y, 8, seed + 6)) - 1)
        wd = width * (0.3 + 1.4 * wrap(x, 0 * y, 64, seed + 9))
        keep = 1.0 if q == 0 else smooth((wrap(x, 0 * y, 128, seed + 12) - 0.5) * 6)
        a = np.maximum(a, keep * smooth((wd - np.abs(t - c)) / 0.012 + 0.5))
        a = np.maximum(a, 0.28 * keep * smooth(1 - np.abs(t - c) / (0.05 + 0.05 * fine[s])) * smooth((fine[s] - 0.45) * 8))
    out[s] = np.stack([0.09 + 0 * a, 0.085 + 0 * a, 0.08 + 0 * a, a * smooth(np.minimum(t, 1 - t) * 12)], 2)
    # loose stones and mud: dense at the lower edge, single ones at the upper edge
    for name, seed, c0, c1 in (('gravel', 31, (0.36, 0.34, 0.31), (0.66, 0.63, 0.58)), ('mud', 41, (0.20, 0.165, 0.125), (0.34, 0.28, 0.21))):
        s, t, x, y = row(name)
        big = 0.5 * wrap(x, y, 64, seed) + 0.5 * wrap(x, y, 16, seed + 1)
        if name == 'gravel':
            grain = np.zeros(t.shape)
            shade = np.zeros(t.shape)
            for cell, sd in ((8, seed + 2), (16, seed + 4), (4, seed + 6)):
                gx, gy = np.floor(x / cell), np.floor(y / cell)
                cx, cy = _hash2(np.mod(gx, n // cell), gy, sd), _hash2(np.mod(gx, n // cell), gy, sd + 1)
                rad = 0.22 + 0.22 * cy
                d = np.hypot(x / cell - gx - 0.3 - 0.4 * cx, (y / cell - gy - 0.3 - 0.4 * cy) * (0.8 + 0.5 * cx))
                on = smooth((rad - d) * cell + 0.5) * (_hash2(np.mod(gx, n // cell), gy, sd + 2) < 1.15 - 1.15 * t - 0.35 * (big - 0.5))
                shade = np.where(on > grain, 0.35 + 0.65 * cx - 0.5 * d, shade)
                grain = np.maximum(grain, on)
            bed = smooth((0.42 - t + 0.7 * (big - 0.5)) * 5) * 0.75
            a, k = np.maximum(grain, bed), np.where(grain > 0.2, shade, 0.12 + 0.3 * fine[s])
        else:
            a = smooth((0.62 - t + 1.3 * (big - 0.5) + 0.35 * (fine[s] - 0.5)) * 2.4) * 0.92
            k = fine[s]
        a = a * smooth((1 - t) * 10)
        k = np.clip(k, 0, 1)[..., None]
        out[s] = np.concatenate([np.array(c0) * (1 - k) + np.array(c1) * k, a[..., None]], 2)
    # worn paint
    s, t, x, y = row('line')
    a = smooth(np.minimum(t, 1 - t) * 14) * (0.66 + 0.34 * smooth((0.55 * fine[s] + 0.45 * wrap(x, y, 32, 51) - 0.36) * 6))
    out[s] = np.stack([0.86 + 0 * a, 0.86 + 0 * a, 0.82 + 0 * a, a], 2)
    # a joint sealed with tar
    s, t, x, y = row('tar')
    c = 0.5 + 0.22 * (wrap(x, 0 * y, 64, 61) - 0.5) * 2
    a = smooth((0.21 + 0.10 * wrap(x, 0 * y, 16, 62) - np.abs(t - c)) * 14)
    k = 0.055 + 0.05 * fine[s]
    out[s] = np.stack([k, k, k * 1.04, 0.95 * a], 2)

    def cell(name):
        c, r = CELLS[name]
        sl = (slice(r * 256, r * 256 + 256), slice(c * 256, c * 256 + 256))
        u, v = (X[sl] - c * 256 - 127.5) / 122, (Y[sl] - r * 256 - 127.5) / 122
        return sl, u, v, fine[sl]
    # asphalt thrown into a hole and rolled flat: a lump with a ragged edge that thins out, stones on top, a piece of an
    # open joint. Never a rectangle with one tone: that looks like a square puddle (owner, 2026-12-24).
    for name, k0, seed in (('patch_a', 0.22, 71), ('patch_b', 0.27, 72)):
        sl, u, v, f = cell(name)
        big, mid = noise(u * 1.7 + 7, v * 1.7 + 3, seed), noise(u * 5 + 7, v * 5 + 3, seed + 1)
        e = (np.abs(u) ** 2.6 + np.abs(v) ** 2.6) ** (1 / 2.6) + 0.42 * big + 0.20 * mid + 0.16 * (f - 0.5)
        body = smooth((0.98 - e) * 5)
        crumbs = smooth((f - 0.66) * 14) * smooth((1.12 - e) * 5)
        joint = smooth(1 - np.abs(e - 0.90) / 0.035) * smooth((noise(u * 2.3 + 1, v * 2.3 + 5, seed + 2) - 0.52) * 9)
        a = np.maximum(np.maximum(0.62 * body * (0.75 + 0.5 * mid), 0.5 * crumbs), 0.8 * joint)
        a = a * smooth((0.99 - np.maximum(np.abs(u), np.abs(v))) * 12)
        k = k0 + 0.22 * (f - 0.5) + 0.07 * (big - 0.5) + 0.10 * crumbs * (1 - body) - 0.15 * joint
        out[sl] = np.stack([k * 1.01, k, k * 0.97, np.clip(a, 0, 1)], 2)
    # the net of cracks: the borders of Voronoi cells
    for name, cells_, seed in (('web', 9, 81), ('star', 5, 82)):
        sl, u, v, f = cell(name)
        px, py = (u + 1) / 2 * cells_ + 0.25 * noise(u * 6, v * 6, seed), (v + 1) / 2 * cells_ + 0.25 * noise(u * 6 + 9, v * 6, seed)
        d = np.full((2, *u.shape), 9.0)
        for i in range(-1, 2):
            for k in range(-1, 2):
                gx, gy = np.floor(px) + i, np.floor(py) + k
                q = np.hypot(gx + 0.15 + 0.7 * _hash2(gx, gy, seed) - px, gy + 0.15 + 0.7 * _hash2(gx, gy, seed + 1) - py)
                d = np.sort(np.concatenate([d, q[None]]), 0)[:2]
        a = smooth((0.085 - (d[1] - d[0])) * 18) * smooth((0.98 - np.hypot(u, v) - 0.4 * noise(u * 3 + 5, v * 3, seed + 2)) * 5)
        out[sl] = np.stack([0.10 + 0 * a, 0.095 + 0 * a, 0.09 + 0 * a, 0.9 * a], 2)
    # the cover of a manhole (0.62 m) in its ring, with the raised squares of the cast iron
    sl, u, v, f = cell('manhole')
    r = np.hypot(u, v)
    sq = (np.abs(((u * 9) % 1) - 0.5) < 0.32) & (np.abs(((v * 9) % 1) - 0.5) < 0.32)
    k = np.where(r < 0.70, 0.17 + 0.12 * sq, np.where(r < 0.745, 0.05, np.where(r < 0.90, 0.24, 0.30))) + 0.10 * (f - 0.5)
    out[sl] = np.stack([k * 1.08, k, k * 0.92, smooth((0.97 + 0.03 * f - r) * 40)], 2)
    sl, u, v, f = cell('grate')
    bar = (np.abs(((u * 6) % 1) - 0.5) < 0.26) & (np.abs(u) < 0.84) & (np.abs(v) < 0.84)
    k = np.where(bar, 0.015, 0.20) + 0.08 * (f - 0.5) * ~bar
    out[sl] = np.stack([k * 1.1, k, k * 0.9, 1.0 * (np.maximum(np.abs(u), np.abs(v)) < 0.96)], 2)
    sl, u, v, f = cell('oil')
    a = 0.6 * smooth((0.80 - np.hypot(u, v * 1.2) - 0.7 * (noise(u * 3, v * 3, 91) - 0.4)) * 2.5)
    out[sl] = np.stack([0.05 + 0 * a, 0.045 + 0 * a, 0.045 + 0 * a, a], 2)
    # wet leaves in the gutter
    sl, u, v, f = cell('leaves')
    img = np.zeros((256, 256, 4))
    img[..., :3] = (0.30, 0.17, 0.06)
    rng = np.random.default_rng(5)
    for _ in range(240):
        cx, cy, ang, sz = rng.uniform(-0.85, 0.85), rng.uniform(-0.85, 0.85), rng.uniform(0, 6.28), rng.uniform(0.05, 0.09)
        if math.hypot(cx, cy) > 0.85 * rng.uniform(0.5, 1) ** 0.5:
            continue
        p, q = (u - cx) * math.cos(ang) + (v - cy) * math.sin(ang), (v - cy) * math.cos(ang) - (u - cx) * math.sin(ang)
        a = smooth((1 - np.hypot(p / sz, q / (sz * 0.6))) * 6)
        c = np.array(((0.50, 0.30, 0.07), (0.36, 0.17, 0.05), (0.58, 0.43, 0.12), (0.24, 0.14, 0.07))[rng.integers(4)]) * rng.uniform(0.8, 1.1)
        img[..., :3] = img[..., :3] * (1 - a[..., None]) + c * a[..., None]
        img[..., 3] = np.maximum(img[..., 3], a)
    out[sl] = img
    if size != n:
        k = n // size
        out = out.reshape(size, k, size, k, 4).mean((1, 3))
    return np.clip(out, 0, 1).astype(np.float32)


# ============================================================================= meshes of boxes

# The colours of the parts are meant on these grounds: metal on white, the others on the picture they were made with
GROUNDS = {ST + 'metal': (1.0, 1.0, 1.0), ST + 'concrete': (0.27, 0.26, 0.24), ST + 'wood': (0.33, 0.29, 0.24), ST + 'brick': (0.38, 0.17, 0.11), ST + 'mesh': (0.8, 0.8, 0.8), ST + 'wire': (0.13, 0.13, 0.13),
          ST + 'hay': (0.31, 0.25, 0.15), ST + 'rust': (0.15, 0.07, 0.04)}


class Shape:
    """Faces by material; the UVs in repeats of the texture along the edges of each face."""

    def __init__(self):
        self.by = {}

    def quad(self, pts, mat, tint=(1, 1, 1), uv=None):
        g = self.by.setdefault(mat, dict(V=[], F=[], uv=[], col=[]))
        n = len(g['V'])
        g['V'] += [tuple(map(float, p)) for p in pts]
        g['F'].append(list(range(n, n + len(pts))))
        if uv is None:
            P = np.asarray(pts, np.float64)
            t = TILE_M['st_' + mat.replace(ST, '')] if mat.startswith(ST) else TILE_M.get(mat, 1.0)
            a = P[1] - P[0]
            a = a / (np.linalg.norm(a) or 1)
            nr = np.cross(a, P[-1] - P[0])
            b = np.cross(nr, a)
            b = b / (np.linalg.norm(b) or 1)
            # the grain runs along v: up for a wall
            if abs(a[1]) > abs(b[1]):
                a, b = b, a
            uv = [(float((p @ a) / t), float((p @ b) / t)) for p in P]
        g['uv'] += [tuple(q) for q in uv]
        g['col'] += [tuple(tint)] * len(pts)

    def box(self, x0, y0, z0, x1, y1, z1, mat, tint=(1, 1, 1), skip='', at=None):
        """skip: the faces to leave out, of 'xXyYzZ' (small letter: the low side); at: (x, y, z, yaw) of the frame."""
        p = lambda x, y, z: (x, y, z)
        if at:
            ox, oy, oz, yaw = at
            c, s = math.cos(yaw), math.sin(yaw)
            p = lambda x, y, z: (ox + c * x + s * z, oy + y, oz - s * x + c * z)
        faces = {'z': [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)], 'Z': [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
                 'x': [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)], 'X': [(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)],
                 'Y': [(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)], 'y': [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]}
        for k, f in faces.items():
            if k not in skip:
                self.quad([p(*q) for q in f], mat, tint)

    def tube(self, x, z, y0, y1, r0, r1, mat, tint=(1, 1, 1), n=8, cap=True):
        ring = lambda r, y: [(x + r * math.cos(2 * math.pi * q / n), y, z - r * math.sin(2 * math.pi * q / n)) for q in range(n)]
        a, b = ring(r0, y0), ring(r1, y1)
        for q in range(n):
            self.quad([a[q], a[(q + 1) % n], b[(q + 1) % n], b[q]], mat, tint)
        if cap:
            self.quad(b, mat, tint)

    def rod(self, a, b, r, mat, tint=(1, 1, 1), n=6, cap=True):
        """A round bar from a to b."""
        A, B = np.asarray(a, np.float64), np.asarray(b, np.float64)
        d = (B - A) / np.linalg.norm(B - A)
        u = np.cross(d, (0.0, 1.0, 0.0) if abs(d[1]) < 0.9 else (1.0, 0.0, 0.0))
        u /= np.linalg.norm(u)
        v = np.cross(d, u)
        ring = lambda c: [c + r * (math.cos(2 * math.pi * q / n) * u + math.sin(2 * math.pi * q / n) * v) for q in range(n)]
        p, q_ = ring(A), ring(B)
        for q in range(n):
            self.quad([p[q], p[(q + 1) % n], q_[(q + 1) % n], q_[q]], mat, tint)
        if cap:
            self.quad(p[::-1], mat, tint)
            self.quad(q_, mat, tint)

    def wheel(self, x, y, z0, z1, r, mat, tint, n=14):
        """A cylinder along z."""
        ring = lambda z: [(x + r * math.cos(2 * math.pi * q / n), y + r * math.sin(2 * math.pi * q / n), z) for q in range(n)]
        a, b = ring(z0), ring(z1)
        for q in range(n):
            self.quad([a[(q + 1) % n], a[q], b[q], b[(q + 1) % n]], mat, tint)
        self.quad(b, mat, tint)
        self.quad(a[::-1], mat, tint)

    def emit(self, name, add):
        for mat, g in sorted(self.by.items()):
            k = GROUNDS.get(mat)
            k = np.array(k) / mean_of(mat) if k else np.ones(3)
            add(name, mat, g['V'], g['F'], g['uv'], np.clip(np.array(g['col']) * k, 0, 1).tolist())


def lin(h):
    """'#rrggbb' -> linear RGB."""
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (int(h[k:k + 2], 16) / 255 for k in (1, 3, 5)))


# ============================================================================= the parts of detail_parts.glb

WOOD, METAL, CONCRETE, BRICK, MESH, WIRE = (ST + n for n in ('wood', 'metal', 'concrete', 'brick', 'mesh', 'wire'))
POST_FRONT = {'picket': 0.055, 'sheet': 0.058, 'chainlink': 0.018}
PANEL = 2.5
# style -> (material, height, colour): the panels of the fences
FENCES = {
    'picket_brown': ('picket', 1.3, '#6b4630'), 'picket_green': ('picket', 1.3, '#47644a'), 'picket_grey': ('picket', 1.3, '#8d8678'), 'picket_blue': ('picket', 1.3, '#5b7f94'),
    'sheet_green': ('sheet', 1.8, '#2f4f3a'), 'sheet_brown': ('sheet', 1.8, '#5a3626'), 'sheet_grey': ('sheet', 1.8, '#8b9094'),
    'chainlink': ('chainlink', 1.5, '#77807a'), 'concrete': ('concrete', 2.0, '#b9b6ad'), 'brick_posts': ('brick_posts', 1.5, '#7a5236'),
}
GATE, WICKET = 3.2, 1.0


def _infill(g, kind, x0, x1, h, tint, dz=0.0, skip=''):
    """The filling of a fence between two posts."""
    if kind in ('picket', 'brick_posts'):
        n = max(2, int(round((x1 - x0) / 0.165)))
        p = (x1 - x0) / n
        for y in (0.32, h - 0.32):
            g.box(x0, y, dz + 0.018, x1, y + 0.07, dz + 0.054, WOOD, [c * 0.8 for c in tint], skip=skip)
        for q in range(n):
            a = x0 + (q + 0.5) * p
            v = 0.86 + 0.14 * h01(kind, q)
            top = h - 0.05 + 0.03 * h01(q, 't')
            g.box(a - 0.048, 0.07, dz - 0.012, a + 0.048, top, dz + 0.012, WOOD, [c * v for c in tint], skip='yY')
            # the pointed head
            for z, nz in ((dz - 0.012, -1), (dz + 0.012, 1)):
                tri = [(a - 0.048, top, z), (a + 0.048, top, z), (a, top + 0.06, z)]
                g.quad(tri if nz > 0 else tri[::-1], WOOD, [c * v for c in tint])
            for sg in (-1, 1):
                f = [(a + sg * 0.048, top, dz + sg * 0.012), (a + sg * 0.048, top, dz - sg * 0.012), (a, top + 0.06, dz - sg * 0.012), (a, top + 0.06, dz + sg * 0.012)]
                g.quad(f, WOOD, tint)
    elif kind == 'sheet':
        n = max(2, int(round((x1 - x0) / 0.25)))
        p = (x1 - x0) / n
        for y in (0.35, h - 0.35):
            # no face towards the sheet: it would lie 2 mm behind its ridges and nobody sees it
            g.box(x0, y, dz + 0.026, x1, y + 0.04, dz + 0.055, METAL, (0.35, 0.35, 0.35), skip='z' + skip)
        prof = []
        for q in range(n):
            a = x0 + q * p
            prof += [(a, 0.018), (a + 0.35 * p, 0.018), (a + 0.5 * p, -0.018), (a + 0.85 * p, -0.018)]
        prof.append((x1, 0.018))
        # two faces 8 mm apart (5 mm across the slanted parts): both are drawn from both sides
        for sg in (1, -1):
            for (a, za), (b, zb) in zip(prof, prof[1:]):
                f = [(a, 0.05, dz + za + sg * 0.004), (b, 0.05, dz + zb + sg * 0.004), (b, h, dz + zb + sg * 0.004), (a, h, dz + za + sg * 0.004)]
                g.quad(f if sg > 0 else [f[1], f[0], f[3], f[2]], METAL, tint)
    elif kind == 'chainlink':
        g.quad([(x0, 0.06, dz), (x1, 0.06, dz), (x1, h - 0.04, dz), (x0, h - 0.04, dz)], MESH, tint)
        for y in (0.05, h - 0.05):
            g.box(x0, y - 0.006, dz + 0.006, x1, y + 0.006, dz + 0.018, METAL, tint, skip=skip)
    else:
        g.box(x0, -0.25, dz - 0.05, x1, h, dz + 0.05, CONCRETE, tint, skip='y')
        n = max(1, int(round((x1 - x0) / 0.62)))
        p = (x1 - x0) / n
        for q in range(n):                               # the raised pyramids of the Soviet panel
            for r in range(3):
                a, b, c, d = x0 + q * p + 0.04, x0 + (q + 1) * p - 0.04, 0.12 + r * 0.6, 0.12 + (r + 1) * 0.6 - 0.04
                m = ((a + b) / 2, (c + d) / 2)
                for sg in (-1, 1):
                    z0, z1 = dz + sg * 0.0505, dz + sg * 0.095
                    k = [(a, c), (b, c), (b, d), (a, d)]
                    for (ax, ay), (bx, by) in zip(k, k[1:] + k[:1]):
                        f = [(ax, ay, z0), (bx, by, z0), (*m, z1)]
                        g.quad(f if sg > 0 else f[::-1], CONCRETE, tint)


def _post(g, kind, x, h, tint):
    if kind == 'picket':
        g.box(x - 0.05, -0.5, 0.055, x + 0.05, h - 0.02, 0.155, WOOD, [c * 0.75 for c in tint], skip='y')
    elif kind in ('sheet', 'chainlink'):
        g.box(x - 0.03, -0.5, 0.058 if kind == 'sheet' else 0.018, x + 0.03, h + 0.03, 0.118 if kind == 'sheet' else 0.078, METAL, (0.30, 0.31, 0.30), skip='y')
    elif kind == 'concrete':
        g.box(x - 0.09, -0.5, -0.11, x + 0.09, h + 0.06, 0.11, CONCRETE, [c * 0.92 for c in tint], skip='y')
    else:
        g.box(x - 0.19, -0.5, -0.19, x + 0.19, h + 0.12, 0.19, BRICK, (0.85, 0.85, 0.85), skip='yY')
        g.box(x - 0.23, h + 0.12, -0.23, x + 0.23, h + 0.19, 0.23, CONCRETE, (0.8, 0.8, 0.8))


def _leaf(g, kind, x0, x1, h, tint):
    """A leaf of a gate: a frame of steel tube and the filling of the fence."""
    k = {'brick_posts': 'picket', 'concrete': 'sheet'}.get(kind, kind)
    for a in (x0 + 0.02, x1 - 0.06):
        g.box(a, 0.10, 0.060, a + 0.04, h - 0.1, 0.095, METAL, (0.25, 0.26, 0.25))
    _infill(g, k, x0 + 0.01, x1 - 0.01, h, tint)


def build_parts(add):
    """The instanced parts of the street: inst_<name>, the origin on the ground, <= 800 triangles each."""
    for name, (kind, h, colour) in FENCES.items():
        tint = lin(colour) if kind != 'concrete' else (0.8, 0.8, 0.78)
        if kind in ('picket', 'brick_posts'):
            tint = tuple(min(1.0, 2.2 * c) for c in tint)        # the tint multiplies the picture of the boards
        gap = {'brick_posts': 0.19, 'concrete': 0.09}.get(kind, 0.0)
        g = Shape()
        # the ends of two panels do not touch; at a thick post they end inside of it
        end = {'brick_posts': 0.12, 'concrete': 0.06}.get(kind, 0.004)
        _infill(g, kind, end, PANEL - end, h, tint, skip='xX')
        g.emit(f'inst_fence_{name}', add)
        g = Shape()
        _post(g, kind, 0.0, h, tint)
        g.emit(f'inst_post_{name}', add)
        g = Shape()
        _leaf(g, kind, 0.05, WICKET - 0.03, h, tint)
        g.emit(f'inst_wicket_{name}', add)
        g = Shape()
        _leaf(g, kind, 0.05 + gap, GATE / 2 - 0.01, h, tint)
        _leaf(g, kind, GATE / 2 + 0.01, GATE - 0.05 - gap, h, tint)
        g.emit(f'inst_gate_{name}', add)
    # three stones of the road
    g = Shape()
    for q, (cx, cz, r) in enumerate(((0, 0, 0.040), (0.16, 0.07, 0.026), (-0.09, 0.15, 0.020))):
        top = (cx + 0.01, r * 0.95, cz)
        ring = [(cx + r * (0.8 + 0.35 * h01(q, k)) * math.cos(k * 1.047), r * (0.1 + 0.35 * h01(q, k, 'y')), cz - r * (0.8 + 0.35 * h01(q, k)) * math.sin(k * 1.047)) for k in range(6)]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            g.quad([a, b, top], CONCRETE, (1.0, 0.96, 0.90))
            g.quad([(a[0], -0.02, a[2]), (b[0], -0.02, b[2]), b, a], CONCRETE, (0.75, 0.72, 0.67))
    g.emit('inst_stone', add)
    _rail_parts(add)
    import detail_field_props
    for name, build in detail_field_props.PARTS.items():
        g = Shape()
        build(g)
        g.emit(f'inst_{name}', add)
    import detail_yard
    detail_yard.build_parts(add)
    import detail_things
    detail_things.build_parts(add)


def _rail_parts(add):
    white, black, red, brown, grey = (0.75, 0.75, 0.72), (0.03, 0.03, 0.03), (0.45, 0.03, 0.02), lin('#5d2f22'), (0.30, 0.31, 0.32)
    g = Shape()                                              # a post with two number plates, 100 m apart
    g.box(-0.07, -0.4, -0.07, 0.07, 0.25, 0.07, CONCRETE, black, skip='yY')
    g.box(-0.07, 0.25, -0.07, 0.07, 1.6, 0.07, CONCRETE, white, skip='y')
    for sg in (-1, 1):
        g.box(-0.16, 1.22, sg * 0.085 - 0.012, 0.16, 1.52, sg * 0.085 + 0.012, METAL, white)
    g.emit('inst_km_post', add)
    g = Shape()                                              # a colour light signal on a mast; it faces +z
    g.box(-0.3, -0.4, -0.3, 0.3, 0.12, 0.3, CONCRETE, (0.7, 0.7, 0.7), skip='y')
    g.tube(0, 0, 0.12, 4.9, 0.075, 0.06, METAL, grey)
    g.box(-0.22, 3.3, 0.08, 0.22, 4.5, 0.26, METAL, black)
    for y, c in ((4.27, (0.05, 0.22, 0.08)), (3.9, red), (3.53, (0.42, 0.28, 0.02))):
        n = 10
        ring = [(0.11 * math.cos(2 * math.pi * q / n), y + 0.11 * math.sin(2 * math.pi * q / n)) for q in range(n)]
        g.quad([(a, b, 0.267) for a, b in ring], METAL, c)
        for (ax, ay), (bx, by) in list(zip(ring, ring[1:]))[:5]:                  # the hood
            f = [(ax, ay, 0.26), (ax, ay, 0.44), (bx, by, 0.44), (bx, by, 0.26)]
            g.quad(f, METAL, black)
            g.quad([(x * 0.96, y + (yy - y) * 0.96, z) for x, yy, z in f[::-1]], METAL, black)
    g.box(-0.14, 2.6, 0.08, 0.14, 2.95, 0.1, METAL, white)
    for x in (-0.18, 0.18):                                  # the ladder behind the mast
        g.box(x - 0.015, 0.15, -0.36, x + 0.015, 4.6, -0.33, METAL, grey)
    for q in range(14):
        g.box(-0.165, 0.45 + q * 0.3, -0.355, 0.165, 0.47 + q * 0.3, -0.335, METAL, grey, skip='xX')
    for y in (1.6, 4.4):
        g.box(-0.02, y, -0.33, 0.02, y + 0.03, -0.06, METAL, grey)
    g.emit('inst_signal', add)
    g = Shape()                                              # the stand of a switch with its lever and lamp
    g.box(-0.45, -0.1, -0.13, 0.45, 0.14, 0.13, WOOD, (0.25, 0.2, 0.16), skip='y')
    g.box(-0.14, 0.14, -0.10, 0.14, 0.42, 0.10, METAL, grey, skip='y')
    g.tube(0, 0, 0.42, 1.05, 0.025, 0.025, METAL, black, n=6, cap=False)
    g.box(-0.10, 1.05, -0.10, 0.10, 1.28, 0.10, METAL, white)
    g.box(-0.06, 1.28, -0.06, 0.06, 1.33, 0.06, METAL, black, skip='y')
    g.box(0.13, 0.2, -0.02, 0.63, 0.24, 0.02, METAL, grey, skip='xX')
    g.box(0.62, 0.13, -0.09, 0.80, 0.31, 0.09, METAL, black)
    g.emit('inst_switch', add)
    g = Shape()                                              # the hut of the crossing keeper, 3 x 2.4 m, door on +z
    g.box(-1.5, -0.4, -1.2, 1.5, 0.35, 1.2, CONCRETE, (0.6, 0.6, 0.58), skip='yY')
    brick, trim = (0.9, 0.88, 0.82), lin('#4a6a70')
    for x0, x1, y0, y1 in ((-1.5, -0.95, 0.35, 2.75), (-0.05, 0.35, 0.35, 2.75), (1.25, 1.5, 0.35, 2.75), (-0.95, -0.05, 2.4, 2.75), (0.35, 1.25, 0.35, 1.2), (0.35, 1.25, 2.2, 2.75)):
        g.quad([(x0, y0, 1.2), (x1, y0, 1.2), (x1, y1, 1.2), (x0, y1, 1.2)], BRICK, brick)
    g.quad([(1.5, 0.35, 1.2), (1.5, 0.35, -1.2), (1.5, 2.75, -1.2), (1.5, 2.75, 1.2)], BRICK, brick)
    g.quad([(-1.5, 0.35, -1.2), (-1.5, 0.35, 1.2), (-1.5, 2.75, 1.2), (-1.5, 2.75, -1.2)], BRICK, brick)
    g.quad([(1.5, 0.35, -1.2), (-1.5, 0.35, -1.2), (-1.5, 2.75, -1.2), (1.5, 2.75, -1.2)], BRICK, brick)
    for x0, x1, y0, y1, m, c in ((-0.95, -0.05, 0.35, 2.4, WOOD, trim), (0.35, 1.25, 1.2, 2.2, METAL, (0.05, 0.07, 0.08))):
        d = 1.08
        g.quad([(x0, y0, d), (x1, y0, d), (x1, y1, d), (x0, y1, d)], m, c)
        g.quad([(x0, y0, 1.2), (x0, y0, d), (x0, y1, d), (x0, y1, 1.2)], BRICK, brick)
        g.quad([(x1, y0, d), (x1, y0, 1.2), (x1, y1, 1.2), (x1, y1, d)], BRICK, brick)
        g.quad([(x0, y1, d), (x1, y1, d), (x1, y1, 1.2), (x0, y1, 1.2)], BRICK, brick)
        g.quad([(x0, y0, 1.2), (x1, y0, 1.2), (x1, y0, d), (x0, y0, d)], CONCRETE, (0.6, 0.6, 0.58))
    for a, b in ((0.355, 0.41), (0.77, 0.83), (1.19, 1.245)):
        g.box(a, 1.2, 1.08, b, 2.2, 1.12, WOOD, white, skip='zyY')
    g.box(-1.8, 2.75, -1.5, 1.8, 2.9, 1.6, CONCRETE, (0.35, 0.34, 0.33))
    g.box(-1.0, 0.05, 1.2, 0.0, 0.33, 1.7, CONCRETE, (0.6, 0.6, 0.58), skip='yz')
    g.tube(-0.9, -0.6, 2.9, 3.7, 0.06, 0.06, METAL, grey)
    g.emit('inst_hut', add)
    g = Shape()                                              # a covered goods wagon, 13.8 m, along x; y = 0 on the ground of the track
    L, W, lo, hi = 6.9, 1.38, 1.45, 4.05
    g.box(-L, lo - 0.02, -W + 0.12, L, lo, W - 0.12, METAL, black)
    for z in (-0.35, 0.25):
        g.box(-L, lo - 0.32, z, L, lo - 0.02, z + 0.1, METAL, black, skip='Y')
    for sg in (-1, 1):
        a = (lambda f: f) if sg > 0 else (lambda f: f[::-1])
        n = 10                                               # the ribbed side
        xs = np.linspace(-L, L, n + 1)
        for q in range(n):
            x0, x1 = xs[q], xs[q + 1]
            m = x0 + 0.8 * (x1 - x0)
            z0, z1 = sg * W, sg * (W + 0.035)
            v = [c * (0.88 + 0.2 * h01(q, sg)) for c in brown]
            g.quad(a([(x0, lo, z0), (m, lo, z0), (m, hi, z0), (x0, hi, z0)]), METAL, v)
            for p, r_ in (((m, z0), (m + 0.02, z1)), ((m + 0.02, z1), (x1 - 0.02, z1)), ((x1 - 0.02, z1), (x1, z0))):
                g.quad(a([(p[0], lo, p[1]), (r_[0], lo, r_[1]), (r_[0], hi, r_[1]), (p[0], hi, p[1])]), METAL, v)
        g.box(-1.05, lo + 0.05, sg * (W + 0.08) - 0.03, 1.05, hi - 0.12, sg * (W + 0.08) + 0.03, METAL, [c * 1.15 for c in brown])
        for y in (lo + 0.0, hi - 0.1):
            g.box(-2.6, y, sg * (W + 0.065) - 0.025, 2.6, y + 0.045, sg * (W + 0.065) + 0.025, METAL, black)
        g.box(-0.75, lo + 1.2, sg * (W + 0.115) - 0.004, -0.55, lo + 1.7, sg * (W + 0.115) + 0.004, METAL, white, skip='z' if sg > 0 else 'Z')
        g.quad([(sg * L, lo, sg * W), (sg * L, lo, -sg * W), (sg * L, hi, -sg * W), (sg * L, hi, sg * W)], METAL, brown)
    arc = [(W + 0.06) * math.cos(math.pi * q / 8) for q in range(9)]
    ys = [hi + 0.55 * math.sin(math.pi * q / 8) for q in range(9)]
    for q in range(8):
        g.quad([(-L - 0.05, ys[q], arc[q]), (L + 0.05, ys[q], arc[q]), (L + 0.05, ys[q + 1], arc[q + 1]), (-L - 0.05, ys[q + 1], arc[q + 1])], METAL, (0.22, 0.22, 0.22))
    for sg in (-1, 1):
        f = [(sg * L, y, z) for y, z in zip(ys, arc)]
        g.quad(f if sg > 0 else f[::-1], METAL, brown)
        g.box(sg * (L + 0.28) - 0.28, 1.05, -0.12, sg * (L + 0.28) + 0.28, 1.27, 0.12, METAL, black)
        for wx in (sg * 4.9 - 0.92, sg * 4.9 + 0.92):
            for wz in (-0.79, 0.79):
                g.wheel(wx, 0.23 + 0.475, wz - 0.065, wz + 0.065, 0.475, METAL, (0.10, 0.09, 0.09), 8)
            g.box(wx - 0.07, 0.635, -0.72, wx + 0.07, 0.775, 0.72, METAL, black, skip='zZ')
        for wz in (-1.02, 1.02):
            g.box(sg * 4.9 - 1.25, 0.6, wz - 0.06, sg * 4.9 + 1.25, 0.86, wz + 0.06, METAL, black)
        g.box(sg * 4.9 - 0.2, 0.6, -0.95, sg * 4.9 + 0.2, 1.12, 0.95, METAL, black, skip='zZ')
    g.emit('inst_wagon', add)


# ============================================================================= fences, bushes, wires, the railway

class Keep:
    """Where nothing may stand: house outlines, carriageways, rails, poles, things that stand already."""

    def __init__(self, R, houses, g):
        self.R = R
        self.houses = [(np.asarray(h, np.float64), ring_segs(h)) for h in houses if len(h) >= 3]
        self.points = [(p[0], p[2], 0.35) for kind in ('pole', 'sign', 'barrier') for p in (g.get('inst') or {}).get(kind, ())]
        self.lines, self.posts = [], []
        self.lanes = np.zeros((0, 2, 2))          # from the doors over their steps to the ground before them

    def lane(self, P):
        """How far the points are from the way over the steps of a door."""
        return seg_dist(P, self.lanes[:, 0], self.lanes[:, 1]) if len(self.lanes) else np.full(len(P), 1e9)

    def house(self, P, gap):
        bad = np.zeros(len(P), bool)
        for H, (A, B) in self.houses:
            lo, hi = H.min(0) - gap - 0.1, H.max(0) + gap + 0.1
            m = np.nonzero((P[:, 0] > lo[0]) & (P[:, 0] < hi[0]) & (P[:, 1] > lo[1]) & (P[:, 1] < hi[1]))[0]
            if len(m):
                bad[m] |= in_poly(H.tolist(), P[m, 0], P[m, 1]) | (seg_dist(P[m], A, B) < gap)
        return bad

    def road(self, P, gap):
        bad = self.R.rail_dist(P) < 3.0 + gap
        if self.R.pave:
            bad |= self.R.pave.near(P, gap)
        for w in [w for w in self.R.ways if w.id not in self.R.paved]:
            g = gap if w.cls != 'path' else min(gap, 0.1)
            bad |= np.abs(w.project(P[:, 0], P[:, 1])[0]) < w.half * 1.04 + (1.5 if w.walk else 0.0) + g
        # the round corners of the junctions, the sidewalks: whatever is not grass
        t, _ = self.R.G.locate(P[:, 0], P[:, 1])
        bad |= (t < 0) | (self.R.G.mat[np.maximum(t, 0)] != GRASS) & (self.R.tag[np.maximum(t, 0)] != PAVED)
        return bad

    def near(self, P, gap):
        bad = np.zeros(len(P), bool)
        for x, z, r in self.points:
            bad |= np.hypot(P[:, 0] - x, P[:, 1] - z) < r + gap
        if self.lines:
            L = np.array(self.lines)
            bad |= seg_dist(P, L[:, 0], L[:, 1]) < gap + 0.1
        return bad | (self.lane(P) < gap + 0.45) | (self.R.waters.near(np.asarray(P, np.float64).reshape(-1, 2))['sd'] < min(gap, 0.6) + 0.25)


def spec_of(bid):
    path = os.path.join(ROOT, 'data', 'detail', 'spec', f'{bid}.json')  # the waiting ones too: only their fence and plants
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else None


def fence_style(fence, bid):
    kind = {'picket': 'picket', 'sheet': 'sheet', 'chainlink': 'chainlink', 'concrete': 'concrete', 'brick_posts': 'brick_posts'}.get(fence.get('type'), 'picket')
    c = fence.get('colour')
    options = [n for n, f in FENCES.items() if f[0] == kind]
    if not c:
        return options[int(h01(bid, 'colour') * len(options))]
    rgb = lin(c) if isinstance(c, str) else tuple((v / 255) ** 2.2 for v in c)
    return min(options, key=lambda n: sum((a - b) ** 2 for a, b in zip(lin(FENCES[n][2]), rgb)))


def fronts(R, town):
    """The houses of the tile with the road of their address: (building, way, s, side), sorted along each road."""
    x0, z0, x1, z1 = R.rect
    names = {}
    for r in town['roads']:
        names[r['id']] = r.get('name')
    out = {}
    for b in town['buildings']:
        if not b.get('type') or b['type'] in ('shed', 'garage') or b.get('lake') or b.get('gone'):
            continue
        cx, cz = b['rect'][0], b['rect'][1]
        deep, wide = sorted(b['rect'][3:5])
        if not (x0 - 60 - wide / 2 <= cx < x1 + 60 + wide / 2 and z0 - 60 - wide / 2 <= cz < z1 + 60 + wide / 2):
            continue
        a = b.get('addr')
        street = town['addresses'][a]['street'] if a is not None else None
        seen = (spec_of(b['id']) or {}).get('road')            # the road of the photo wins: a corner house has the address of the other one
        best = None
        for w in R.ways:
            if w.cls in ('path', 'track'):
                continue
            o, s = (float(v[0]) for v in w.project(np.array([cx]), np.array([cz])))
            d = abs(o) - w.half - (50 if w.id == seen else 0) + (0 if street and names[w.id] == street else 25)
            if abs(o) < 40 + deep / 2 and (          # from the front of the house: a works stands far back
                    best is None or d < best[0]):
                best = (d, w, s, 1 if o > 0 else -1, abs(o))
        if best and 0.5 < best[2] < best[1].L - 0.5:
            out.setdefault((best[1].id, best[3]), []).append((best[2], b, best[1], best[4]))
    return {k: sorted(v, key=lambda q: q[0]) for k, v in out.items()}


def fences(R, town, G, keep, inst, col, clear, trees, done=()):
    """The fence of each plot at its measured distance from the carriageway, to the middle between the neighbours. done: the
    houses whose yard has fences on the borders of the cadastre (detail_yard.py)."""
    x0, z0, x1, z1 = R.rect
    for (wid, side), row in sorted(fronts(R, town).items()):
        for k, (s, b, w, off) in enumerate(row):
            if b['id'] in done:
                continue
            spec = spec_of(b['id'])
            if spec is not None:
                fence = spec.get('fence')
            else:
                # no photo: the private houses of these streets have a fence
                fence = dict(type='picket' if h01(b['id'], 'ft') < 0.6 else 'chainlink' if h01(b['id'], 'ft') < 0.85 else 'sheet') if b['type'] == 'house' and h01(b['id'], 'fence') < 0.8 else None
            if not fence:
                continue
            style = fence_style(fence, b['id'])
            kind, h, _ = FENCES[style]
            setback = float(fence.get('setback') or (2.6 if w.curb else 2.0)) + (1.6 if w.walk else 0.0)
            o = side * (w.half + max(1.3 if not w.walk else 2.0, min(setback, off - w.half - 1.0)))
            half = max(b['rect'][3], b['rect'][4]) / 2 + 7
            half = min(half, 18) if b['type'] == 'house' else half
            a = max((row[k - 1][0] + s) / 2 if k else -1e9, s - half, 0.0)
            e = min((row[k + 1][0] + s) / 2 if k + 1 < len(row) else 1e9, s + half, w.L)
            if e - a < 6:
                continue
            # u of the gate runs from left to right for a person who looks at the house from the road
            u = fence.get('gate_u')
            u = 0.3 + 0.4 * h01(b['id'], 'gate') if u is None else float(np.clip(u, -0.2, 1.2))
            gate = s - side * town['right'] * (u - 0.5) * b['rect'][3]
            gate = min(max(gate, a + 1.2), e - WICKET - GATE - 1.5)
            pieces = [('fence', a, gate), ('wicket', gate, gate + WICKET), ('fence', gate + WICKET, gate + WICKET + 0.6), ('gate', gate + WICKET + 0.6, gate + WICKET + 0.6 + GATE), ('fence', gate + WICKET + 0.6 + GATE, e)]
            for what, p, q in pieces:
                if q - p < 0.35:
                    continue
                _fence_run(R, w, o, p, q, what, style, G, keep, inst, col, side)
    seat_posts(inst)
    # a tree of the base tile in a fence goes
    if keep.lines and trees:
        P = np.array([[t[1], t[3]] for t in trees])
        L = np.array(keep.lines)
        for x, z in P[seg_dist(P, L[:, 0], L[:, 1]) < 0.7].tolist():
            clear.append([round(x - 0.1, 2), round(z - 0.1, 2), round(x + 0.1, 2), round(z + 0.1, 2)])


RAIL_BACK = {'picket': 0.054, 'sheet': 0.055, 'chainlink': 0.018}          # z of the back of the rails


def seat_posts(inst):
    """A panel is stretched to its length in all directions, so its rails end at different depths: each post moves back
    behind the rails that meet it."""
    ends = []
    for style, (kind, _, _) in FENCES.items():
        for x, y, z, yaw, s in inst.get(f'fence_{style}', ()) if kind in RAIL_BACK else ():
            ends += [(x, z, s, kind), (x + PANEL * s * math.cos(yaw), z - PANEL * s * math.sin(yaw), s, kind)]
    if not ends:
        return
    E = np.array([[e[0], e[1]] for e in ends])
    for style, (kind, _, _) in FENCES.items():
        for row in inst.get(f'post_{style}', ()) if kind in RAIL_BACK else ():
            near_ = np.nonzero(np.hypot(E[:, 0] - row[0], E[:, 1] - row[2]) < 0.3)[0]
            back = max([RAIL_BACK[ends[k][3]] * ends[k][2] for k in near_], default=0.0) + 0.006 - POST_FRONT[kind]
            if back > 0:
                row[0], row[2] = round(row[0] + back * math.sin(row[3]), 3), round(row[2] + back * math.cos(row[3]), 3)


def _fence_run(R, w, o, p, q, what, style, G, keep, inst, col, side):
    kind, h, _ = FENCES[style]
    x0, z0, x1, z1 = R.rect
    n = max(1, int(round((q - p) / PANEL))) if what == 'fence' else 1
    pts = [w.at(p + (q - p) * k / n, o)[:2] for k in range(n + 1)]
    others = [ln for ln in keep.lines if ln[2] != (w.id, side)]
    A, B = np.array([ln[0] for ln in others]).reshape(-1, 2), np.array([ln[1] for ln in others]).reshape(-1, 2)
    for (ax, az), (bx, bz) in zip(pts, pts[1:]):
        ln = math.hypot(bx - ax, bz - az)
        T = np.linspace(0, 1, max(3, int(ln / 0.2) + 1))[:, None]
        P = np.array([[ax, az]]) * (1 - T) + np.array([[bx, bz]]) * T
        if ln < 0.3 or P[:, 0].min() < x0 + 0.1 or P[:, 0].max() > x1 - 0.1 or P[:, 1].min() < z0 + 0.1 or P[:, 1].max() > z1 - 0.1:
            continue
        bad = keep.house(P, 0.35) | keep.road(P, 0.35) | (seg_dist(P, A, B) < 0.35)
        for x, z, r in keep.points:
            bad |= np.hypot(P[:, 0] - x, P[:, 1] - z) < 0.45
        if what != 'wicket':
            bad |= keep.lane(P) < 0.75                                 # the steps of a door reach the fence: it is open there
        if bad.any():
            continue
        y = G.height([ax, bx], [az, bz])
        yaw = math.atan2(-(bz - az), bx - ax)
        # +z of a part, the side of the posts and the rails, looks into the yard
        sx, sz, syaw = (ax, az, yaw) if side > 0 else (bx, bz, yaw + math.pi)
        for x, z in ((ax, az), (bx, bz)):
            if all(math.hypot(x - a, z - b) > 0.25 for a, b in keep.posts):
                keep.posts.append((x, z))
                inst.setdefault(f'post_{style}', []).append([round(x, 3), round(float(G.height([x], [z])[0]), 3), round(z, 3), round(syaw, 4), 1.0])
        keep.lines.append(((ax, az), (bx, bz), (w.id, side)))
        if what == 'fence' and ln < 1.6:                               # too short for a panel: a gap between two posts
            continue
        s = ln / (PANEL if what == 'fence' else WICKET if what == 'wicket' else GATE)
        ym = float(y.mean())                                           # the panel is level, at the mean height of its ends
        # a wicket stands open into the yard
        inst.setdefault(f'{what}_{style}', []).append([round(sx, 3), round(ym, 3), round(sz, 3), round(syaw - (1.35 if what == 'wicket' else 0.0), 4), round(s, 4)])
        if what != 'wicket':
            t = 0.06 if kind != 'concrete' else 0.1
            col.box(0, -0.3, -t, ln, h * s, t + 0.05, WOOD if kind == 'picket' else CONCRETE if kind == 'concrete' else METAL, at=(sx, ym, sz, syaw), skip='y')


def plants(R, town, G, keep, inst, trees, done=()):
    """Bushes at the houses: the kinds of the photos, else a few lilacs and shrubs along the fence."""
    kinds = town['kinds']
    x0, z0, x1, z1 = R.rect
    tree = {'lilac': 'lilac', 'rowan': 'rowan', 'birch': 'birch', 'pine': 'pine', 'fir': 'spruce', 'apple': 'rowan'}
    tall = {'lilac': 3.5, 'rowan': 6.0, 'birch': 16.0, 'pine': 16.0, 'spruce': 18.0}
    meta = json.load(open(os.path.join(ROOT, 'web', 'public', 'trees', 'trees.json'), encoding='utf-8'))['kinds']
    for (wid, side), row in sorted(fronts(R, town).items()):
        for s, b, w, off in row:
            if b['id'] in done:
                continue
            spec = spec_of(b['id'])
            L, front = b['rect'][3], off - min(b['rect'][3], b['rect'][4]) / 2
            if spec is not None:
                rows = [(p.get('kind'), p.get('u') if p.get('u') is not None else 0.5, p.get('dist') if p.get('dist') is not None else 2.0, p.get('h')) for p in spec.get('plants') or []]
            elif b['type'] == 'house':
                rows = [(['lilac', 'shrub', 'shrub', 'rowan'][int(4 * h01(b['id'], q, 'k'))], 1.4 * h01(b['id'], q, 'u') - 0.2, 1.2 + 3 * h01(b['id'], q, 'd'), None) for q in range(int(4 * h01(b['id'], 'plants')))]
            else:
                rows = []
            for q, (kind, u, dist, h) in enumerate(rows):
                run = [0.0] if kind != 'hedge' else np.arange(-2.4, 2.5, 0.8).tolist()
                for ds in run:
                    ss = s - side * town['right'] * (u - 0.5) * L + ds
                    if not 0 < ss < w.L:
                        continue
                    x, z, *_ = w.at(ss, side * max(w.half + 1.2, front - dist))
                    P = np.array([[x, z]])
                    size = float(h or 1.2)
                    if not (x0 + 1 < x < x1 - 1 and z0 + 1 < z < z1 - 1) or keep.house(P, 0.9)[0] or keep.road(P, 0.8)[0] or keep.near(P, 0.55)[0]:
                        continue
                    yaw = round(6.283 * h01(b['id'], q, ds, 'y'), 3)
                    y = float(G.height([x], [z])[0])
                    if kind in tree:
                        t = tree[kind]
                        h_ = h or tall[t] * (0.55 + 0.35 * h01(b['id'], q, 'h'))
                        trees.append([kinds.index(t), round(x, 2), round(y - 0.1, 2), round(z, 2), yaw, round(float(np.clip(h_ / meta[t]['h'], 0.25, 1.2)), 2)])
                    else:
                        inst.setdefault('shrub_01' if h01(b['id'], q, ds) < 0.5 else 'shrub_02', []).append([round(x, 2), round(y - 0.03, 3), round(z, 2), yaw, round(float(np.clip(size / 1.2, 0.4, 1.6)), 2)])
                    keep.points.append((x, z, 0.5))


def stones(R, regions, inst):
    """Loose stones on gravel and dirt, most of them beside the wheel tracks."""
    rows = []
    for r in regions:
        if r.get('pave'):
            continue
        F, V = r['F'], r['V']
        ok = np.isin(r['mat'], (RD + 'gravel', RD + 'dirt', RD + 'mud', 'pit'))
        M = V[F].mean(1)
        for k in np.unique(r['own'][ok & (r['own'] >= 0)]):
            w = R.ways[k]
            sel = np.nonzero(ok & (r['own'] == k))[0]
            o, s = w.project(M[sel, 0], M[sel, 2])
            lev = np.array([g['stone'] + (0.4 if g['surface'] == 'gravel' else 0) for g in w.segs])[w.seg(s)]
            roll = _hash2(np.round(M[sel, 0] * 50), np.round(M[sel, 2] * 50), 77)
            beside = np.where(np.abs(np.abs(o) - 0.75) < 0.3, 0.25, 1.0)
            for t in sel[roll < 0.018 * lev * beside].tolist():
                x, y, z = M[t]
                q = h01(round(x, 2), round(z, 2))
                rows.append((q, [round(x, 3), round(y - 0.008, 3), round(z, 3), round(q * 6.28, 3), round(0.6 + 0.8 * h01(q), 2)]))
    rows.sort(key=lambda r: r[0])
    if rows:
        inst['stone'] = [r for _, r in rows[:400]]


def wires(g, sh):
    """Two wires from lamp post to lamp post of the base tile (posts of 9 m, 35 m apart), with a sag of 2 %."""
    P = (g.get('inst') or {}).get('pole') or []
    for (ax, ay, az, ya), (bx, by, bz, yb) in zip(P, P[1:]):
        L = math.hypot(bx - ax, bz - az)
        if not 30 < L < 36:
            continue
        ux, uz = (bx - ax) / L, (bz - az) / L
        for dy, off in ((8.72, 0.12), (8.42, 0.12)):
            n = 10
            q = [(ax + ux * L * t - uz * off, ay + dy + (by - ay) * t - 0.02 * L * 4 * t * (1 - t), az + uz * L * t + ux * off) for t in np.linspace(0, 1, n + 1)]
            r = 0.007
            ring = [(0.0, r), (0.866 * r, -r / 2), (-0.866 * r, -r / 2)]                  # (across, up)
            for a, b in zip(q, q[1:]):
                for (c0, h0), (c1, h1) in zip(ring, ring[1:] + ring[:1]):
                    f = lambda p, c, h: (p[0] - uz * c, p[1] + h, p[2] + ux * c)
                    sh.quad([f(a, c1, h1), f(a, c0, h0), f(b, c0, h0), f(b, c1, h1)], WIRE, (0.05, 0.05, 0.05))


def railway(R, town, G, keep, inst, solid, col, street):
    x0, z0, x1, z1 = R.rect
    inside = lambda x, z, p=0.5: x0 + p < x < x1 - p and z0 + p < z < z1 - p
    rails = [(r, Way(dict(id=r['id'], cls='track', surface='ballast', curb=False, lit=False, width=r['width'], sidewalk=None, pts=r['pts']))) for r in R.rails if r['kind'] == 'rail']
    free = lambda x, z, gap: not (keep.house(np.array([[x, z]]), gap)[0] or keep.near(np.array([[x, z]]), gap)[0])
    clear_road = lambda x, z, gap: all(abs(float(w.project(np.array([x]), np.array([z]))[0][0])) > w.half + gap for w in R.ways)
    clear_rail = lambda x, z, gap: R.rail_dist(np.array([[x, z]]))[0] > gap

    def place(name, x, z, yaw, gap, rail_gap, road_gap=0.8, y=None):
        if R.pave and R.pave.near(np.array([[x, z]]), gap, low=True)[0]:
            return False                                             # a measured road crosses here
        if not inside(x, z) or not free(x, z, gap) or not clear_rail(x, z, rail_gap) or not clear_road(x, z, road_gap + gap):
            return False
        inst.setdefault(name, []).append([round(x, 3), round(float(G.height([x], [z])[0]) if y is None else y, 3), round(z, 3), round(yaw, 4), 1.0])
        keep.points.append((x, z, gap))
        return True
    main = max(rails, key=lambda q: q[1].L, default=(None, None))[1]
    for r, w in rails:
        if w is main:
            for s in np.arange(50.0, w.L, 100.0):
                for sg in (1, -1):
                    x, z, ux, uz = w.at(s, sg * 2.9)
                    if place('km_post', x, z, math.atan2(ux, uz), 0.1, 2.3):
                        break
        # the stand of a switch where the end of a track lies on another one
        for s, d in ((0.0, 6.0), (w.L, w.L - 6.0)):
            x, z, *_ = w.at(s)
            if any(v is not w and abs(float(v.project(np.array([x]), np.array([z]))[0][0])) < 0.3 for _, v in rails) and 0 < d < w.L:
                for sg in (1, -1):
                    qx, qz, ux, uz = w.at(d, sg * 2.1)
                    if place('switch', qx, qz, math.atan2(-uz, ux), 0.2, 1.8):
                        break
    for seg in (street or {}).get('segments') or []:
        w = next((w for w in R.ways if w.id == seg['id']), None)
        for f in (seg.get('features') or []) if w else []:
            x, z, ux, uz = w.at(float(np.clip(f.get('s') or 0, 0, w.L)), (1 if f.get('side') == 'right' else -1) * town['right'] * float(f.get('d') or w.half + 2))
            near_ = min(((abs(float(v.project(np.array([x]), np.array([z]))[0][0])), v) for _, v in rails), key=lambda q: q[0], default=None)
            if f['kind'] in ('signal', 'km_post', 'switch', 'hut') and near_ and near_[0] < 30:
                s = float(near_[1].project(np.array([x]), np.array([z]))[1][0])
                _, _, vx, vz = near_[1].at(s)
                place(f['kind'], x, z, math.atan2(vx, vz) if f['kind'] != 'switch' else math.atan2(-vz, vx), 1.6 if f['kind'] == 'hut' else 0.3, 1.8 if f['kind'] != 'hut' else 3.4)
    for c in town['crossings']:
        road = next((w for w in R.ways if w.id == town['roads'][c['road']]['id']), None)
        w = next((v for r, v in rails if r is town['rails'][c['rail']]), None)
        if c['foot'] or road is None or w is None or not inside(c['x'], c['z'], 4.0):
            continue
        # the deck of the crossing between and beside the rails (their top is 0.23 m above the ground), with ramps
        _, sr = road.project(np.array([c['x']]), np.array([c['z']]))
        ow, sw = (float(v[0]) for v in w.project(np.array([c['x']]), np.array([c['z']])))
        _, _, ux, uz = w.at(sw)
        _, _, vx, vz = road.at(float(sr[0]))
        half = min(road.half + 0.6, 6.0) / max(0.5, abs(ux * vz - uz * vx))
        twin = [v for _, v in rails if v is not w and 0.2 < abs(float(v.project(np.array([c['x']]), np.array([c['z']]))[0][0])) < 5.2]
        n = max(1, int(round(2 * half / 1.5)))
        tint = (0.42, 0.36, 0.30)
        for q in range(n):
            a, b = -half + 2 * half * q / n, -half + 2 * half * (q + 1) / n - 0.015
            row = []
            for o0, o1, t0, t1 in ((-0.64, 0.64, 0.215, 0.215), (0.80, 1.36, 0.215, 0.205), (-1.36, -0.80, 0.205, 0.215)) + (((1.36, 2.35, 0.205, -0.03), (-2.35, -1.36, -0.03, 0.205)) if not twin else ()):
                P = [(w.at(sw)[0] + ux * s - uz * o, w.at(sw)[1] + uz * s + ux * o, t) for s, o, t in ((a, o0, t0), (b, o0, t0), (b, o1, t1), (a, o1, t1))]
                ys = G.height([p[0] for p in P], [p[1] for p in P])
                if not np.isnan(ys).any():
                    row.append((o0, o1, P, ys))
            sides = [o for o0, o1, *_ in row for o in (o0, o1)]
            for o0, o1, P, ys in row:
                hidden = [sides.count(o0) > 1, False, sides.count(o1) > 1, False]          # where a plank meets its ramp there is no face
                top = [(p[0], float(y) + p[2], p[1]) for p, y in zip(P, ys)]
                low = [(p[0], float(y) - 0.12, p[1]) for p, y in zip(P, ys)]
                if (top[1][0] - top[0][0]) * (top[2][2] - top[0][2]) - (top[2][0] - top[0][0]) * (top[1][2] - top[0][2]) > 0:
                    top, low, hidden = top[::-1], low[::-1], [hidden[2], hidden[1], hidden[0], hidden[3]]
                v = [t * (0.85 + 0.3 * h01(c['x'], q, o0)) for t in tint]
                solid.quad(top, WOOD, v)
                for k in range(4):
                    m = (k + 1) % 4
                    if hidden[k]:
                        continue
                    solid.quad([low[k], low[m], top[m], top[k]], WOOD, [t * 0.7 for t in v])
        if c['barrier']:
            for so, sg in ((8, 1), (8, -1), (-8, 1), (-8, -1)):
                x, z, *_ = road.at(float(np.clip(sr[0] + so, 0, road.L)), sg * (road.half + 4.0))
                dx, dz = c['x'] - x, c['z'] - z
                if place('hut', x, z, math.atan2(dx, dz), 1.9, 4.0, 0.3):
                    break
    # covered wagons on the outermost track of a yard (Nīderkūni)
    n_side = {}
    for r, w in rails:
        L = [s for s in np.arange(8.0, w.L - 8.0, 4.0) if inside(*w.at(s)[:2], 8.0)]
        if len(L) * 4 < 90:
            continue
        x, z, ux, uz = w.at(L[len(L) // 2])
        others = [float(v.project(np.array([x]), np.array([z]))[0][0]) for _, v in rails if v is not w]
        close = [abs(o) for o in others if 3.5 < abs(o) < 40]
        if len(close) >= 3:
            n_side[w.id] = (sum(close), w, L)
    if n_side:
        _, w, L = max(n_side.values(), key=lambda q: q[0])
        s, put = L[len(L) // 3], 0
        cross = [np.array([c['x'], c['z']]) for c in town['crossings']]
        while put < 4 and s + 14.94 < L[-1]:
            mid = s + 7.47
            x, z, ux, uz = w.at(mid)
            _, _, ax, az = w.at(mid - 7)
            _, _, bx, bz = w.at(mid + 7)
            straight = ax * bx + az * bz > 0.9995
            alone = all(abs(float(v.project(np.array([x + ux * d]), np.array([z + uz * d]))[0][0])) > 3.4 for _, v in rails if v is not w for d in (-7, 0, 7))
            if straight and alone and all(np.hypot(*(p - (x, z))) > 16 for p in cross) and not keep.house(np.array([[x + ux * d, z + uz * d] for d in (-7, 0, 7)]), 1.8).any():
                y = float(np.mean(G.height([x - ux * 5, x + ux * 5], [z - uz * 5, z + uz * 5])))
                yaw = math.atan2(-uz, ux)
                inst.setdefault('wagon', []).append([round(x, 3), round(y, 3), round(z, 3), round(yaw, 4), 1.0])
                col.box(-6.95, 0.6, -1.46, 6.95, 4.5, 1.46, METAL, at=(x, y, z, yaw))
                put += 1
                s += 14.94                      # the couplers of two wagons touch, they do not lie in each other
            else:
                s += 4.0
    for name, (a, b, h) in {'signal': (0.3, 0.3, 4.9), 'hut': (1.5, 1.2, 2.9), 'km_post': (0.08, 0.08, 1.6), 'switch': (0.45, 0.13, 0.42)}.items():
        for x, y, z, yaw, _ in inst.get(name, []):
            col.box(-a, -0.3, -b, a, h, b, METAL, at=(x, y, z, yaw), skip='y')


def _stand(R, G, keep, inst, name, x, z, yaw, r, gap=0.0, road=0.6):
    """Puts a part on the ground when nothing is within its radius r."""
    x0, z0, x1, z1 = R.rect
    q = np.arange(8) * math.pi / 4
    P = np.concatenate([[[x, z]], np.stack([x + r * np.cos(q), z + r * np.sin(q)], 1)])
    if P[:, 0].min() < x0 + 0.2 or P[:, 0].max() > x1 - 0.2 or P[:, 1].min() < z0 + 0.2 or P[:, 1].max() > z1 - 0.2:
        return False
    if keep.house(P, 0.4).any() or keep.road(P, road).any() or keep.near(P[:1], r + gap)[0]:
        return False
    sx0, sz0, sx1, sz1 = R.town['site']
    if ((P[:, 0] > sx0) & (P[:, 0] < sx1) & (P[:, 1] > sz0) & (P[:, 1] < sz1)).any():
        return False
    y = G.height(P[:, 0], P[:, 1])
    if np.isnan(y).any() or y.max() - y.min() > 0.25 + 0.35 * r:              # too steep for it
        return False
    inst.setdefault(name, []).append([round(x, 3), round(float(np.median(y)), 3), round(z, 3), round(yaw, 4), 1.0])
    keep.points.append((x, z, r))
    return True


def roadside(R, town, G, keep, inst, street):
    """The things beside the road that the photos show. Their front looks at the road."""
    from detail_field_props import RADIUS
    size = {**RADIUS, 'bus_stop': 2.3, 'bench': 0.9}
    for seg in (street or {}).get('segments') or []:
        w = next((w for w in R.ways if w.id == seg['id']), None)
        for f in (seg.get('features') or []) if w else []:
            r = size.get(f['kind'])
            if r is None:
                continue
            s = float(np.clip(f.get('s') if f.get('s') is not None else seg['s0'], 0, w.L))
            side = (1 if f.get('side') == 'right' else -1) * town['right']
            least = w.half + (1.5 if w.walk else 0.0) + (min(r, 1.7) if f['kind'] == 'bus_stop' else r) + 0.45
            for d in np.arange(max(least, float(f.get('d') or 0)), least + 6, 0.4):
                x, z, ux, uz = w.at(s, side * d)
                if _stand(R, G, keep, inst, f['kind'], x, z, math.atan2(uz * side, -ux * side), r if f['kind'] != 'bus_stop' else 1.7, road=0.05):
                    break


def inst_frame(row):
    """(3x3, offset) of an instance row [x, y, z, yaw, scale, then optional: length, height, depth (more scale along its own
    axes), rise per metre along x, r, g, b]; the client makes the same matrix (detail.js)."""
    x, y, z, yaw, s = row[:5]
    sx, sy, sz, rise = row[5:9] if len(row) > 5 else (1.0, 1.0, 1.0, 0.0)
    c, n = math.cos(yaw), math.sin(yaw)
    return np.array([[c, 0, n], [0, 1, 0], [-n, 0, c]]) @ np.array([[s * sx, 0, 0], [rise * s * sx, s * sy, 0], [0, 0, s * sz]]), np.array([x, y, z], np.float64)


def _collide(inst, col):
    from detail_field_props import COL
    for name, boxes in COL.items():
        for x, y, z, yaw, s, *_ in inst.get(name, []):
            for b in boxes:
                col.box(*[v * s for v in b], METAL, at=(x, y, z, yaw), skip='y')


# ============================================================================= the tile

def neighbours_of(i, j):
    """The field tracks of the four tiles beside this one: {(di, dj): [[[x, z], ...], ...]}."""
    out = {}
    for d in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        path = os.path.join(ROOT, 'data', 'detail', 'street', f'{i + d[0]}_{j + d[1]}.json')
        if os.path.exists(path):
            out[d] = [t for f in json.load(open(path, encoding='utf-8')).get('fields') or [] for t in f.get('tracks') or [] if len(t) > 1]
    return out


def standing(tile, ground):
    """The ground data without the posts that the game leaves out (tools/base_things.py): no wire hangs on them."""
    off = json.load(open(os.path.join(ROOT, 'web', 'src', 'townOff.json'), encoding='utf-8'))
    gone = off['tiles'].get(f'{tile[0]},{tile[1]}') if off['version'] == ground['version'] else None
    if not gone:
        return ground
    return {**ground, 'inst': {k: [r for n, r in enumerate(rows) if n not in gone.get(k, ())] for k, rows in ground['inst'].items()}}


def build_street(tile, street, ground, houses, add, report=None):
    """The street of a tile. street: data/detail/street/<i>_<j>.json or None; ground: g_<i>_<j>.json; houses: outlines
    [[x, z], ...] to keep clear of; add(node, material, verts, faces, uvs, colours, keep=1, normals=None) collects the
    meshes. Returns {inst, trees, clear, gcut} of the detail_extras. `report`: a dict that gets the inner state (checks)."""
    town = Town.get()
    i, j = tile
    ground = standing(tile, ground)
    G = read_ground(ground)
    R = Roads((i, j), G, ground, town, street, houses, neighbours_of(i, j))
    scale, regions = 1.0, []
    quick = bool(report) and report.get('only') == 'ways'          # only what stands and collides
    added = defaultdict(int)
    while R.regions and not quick:
        regions = R.build(scale)
        # a field takes the place of base triangles: only what it adds counts
        added = {f.k: -int((R.tag[R.cut] == f.k).sum()) for f in R.fields}
        for r in regions:
            if r.get('pave'):
                continue
            if r['field']:
                added[r['field'].k] += len(r['F'])
        # a measured road takes the place of base triangles too
        n = sum(len(r['F']) for r in regions if not r['field']) - int((R.tag[R.cut] == PAVED).sum())
        most = min(15000, int(0.8 * DETAIL / max(1, len(added))))
        limit = lambda f: 0.4 * BUDGET if f.kind == 'yards' else most        # the yards of a tile are many small beds, their outlines do not get coarser
        wide = [f for f in R.fields if added[f.k] > limit(f)]
        # a tile with 5 km of loose roads: the base alone has a third of the budget there; the decals get less
        full = n + sum(added.values()) > BUDGET - 7000                # the rest is for decals, poles, wires
        if n <= (0.62 if scale < 3 else 0.75) * BUDGET and not wide and not full:
            break
        if full and not wide and n <= (0.62 if scale < 3 else 0.75) * BUDGET:
            scale *= 1.15
            wide = [f for f in R.fields if added[f.k] > 4000]
        elif n > (0.62 if scale < 3 else 0.75) * BUDGET:
            scale *= max(1.15, n / (0.58 * BUDGET))
        for f in wide:
            q = added[f.k] / (0.9 * limit(f))
            f.scale, f.width = f.scale * min(1.35, max(1.1, q)), max(2.5, f.width / max(1.15, q))
        if scale > 8 or any(f.scale > 6 for f in R.fields):
            print(f'tile {tile}: {n} triangles of roads, {added} of fields: over the budget, fewer decals and plants')
            break
    tris = dict(road=R.emit(regions, add) if regions else 0)
    if R.fields:
        tris['replaced'] = -int((R.tag[R.cut] >= 0).sum())
    F = R.final = final_ground(R, regions) if not quick else G
    D = SimpleNamespace(F=[]) if quick else road_decals(R, F, max(4000, DETAIL - sum(tris.values()) - 6000))
    if R.pave and not quick:
        more = R.pave.decals(F, 26000)
        D = _join(D, more)
    import detail_drone
    drone_decals = None if quick else detail_drone.decals(tile, F)
    if drone_decals:
        D = _join(D, drone_decals) if D.F else drone_decals
    if D.F:
        add(f'deco__decal_{i}_{j}', DECAL, D.V, D.F, D.uv, D.col, normals=_decal_normals(D))
    tris['decals'] = len(D.F)
    inst, trees, clear = {}, [], []
    keep = R.keep
    keep.lanes = R.yards.lanes(town)
    solid, deco, col = Shape(), Shape(), Shape()
    railway(R, town, F, keep, inst, solid, col, street)
    more = {}
    if R.pave:
        import detail_things
        report_ = detail_things.place(R, F, keep, inst, deco, col, more)
        if report is not None:
            report['no_part'] = report_
    else:
        roadside(R, town, F, keep, inst, street)
    drone = detail_drone.build(tile, R, F, keep, inst, trees, clear, solid, deco, col)
    drone.soil.emit(f'solid__rd_{i}_{j}_soil', add)
    if R.farms:
        from detail_field import field_things
        field_things(R, town, F, keep, inst, trees, added)
    yards = R.yards
    yards.G = F
    yards.fences(keep, inst, col)
    yards.things(inst, col)
    yards.tops(keep, inst, sum(tris.values()) > BUDGET - 8000)
    fences(R, town, F, keep, inst, col, clear, ground.get('trees'), yards.houses)
    yards.greenery(keep, trees, clear, col)
    if yards.green is None:                                    # the scan shows what grows there better than the photo of the street
        plants(R, town, F, keep, inst, trees, yards.houses)
    stones(R, regions, inst)
    if R.pave and not quick:
        inst['stone'] = inst.get('stone', []) + R.pave.stones([r for r in regions if r.get('pave')])
        if not inst['stone']:
            del inst['stone']
    detail_drone.wipe(drone, ground)
    if not quick:
        settle(inst)
    if not R.pave:                                             # the measured poles have wires of their own
        wires(ground, deco)
    _collide(inst, col)
    solid.emit(f'solid__st_{i}_{j}', add)
    deco.emit(f'deco__st_{i}_{j}', add)
    col.emit(f'col__st_{i}_{j}', add)
    filled, tris['curb'] = curbs(R, ground.get('curbs') or [], add) if not quick and not R.pave else ([], 0)
    count = lambda sh: sum(sum(len(f) - 2 for f in g['F']) for g in sh.by.values())
    tris.update(solid=count(solid), deco=count(deco), col=count(col))
    if report is not None:
        report.update(R=R, regions=regions, F=F, D=D, keep=keep, tris=tris, scale=scale, curbs=filled, yards=yards)
    if R.pave:                                                 # nothing grows on a road, a path, an island of stone
        free = lambda rows: ~R.pave.paved(np.array([[t[1], t[3]] for t in rows]).reshape(-1, 2), 0.35)
        trees = [t for t, ok in zip(trees, free(trees)) if ok]
        base = ground.get('trees') or []
        clear += [[round(t[1] - 0.1, 2), round(t[3] - 0.1, 2), round(t[1] + 0.1, 2), round(t[3] + 0.1, 2)] for t, ok in zip(base, free(base)) if not ok]
    # the base trees on a crop, a track or a ditch
    for t in ground.get('trees') or []:
        x, z = np.array([t[1]]), np.array([t[3]])
        if any((f.crop and f.inside(x, z)[0]) or f.bare(x, z)[0] > -0.8 or any(abs(w.project(x, z)[0][0]) < 1.9 for w in f.ditches) or any(math.hypot(t[1] - s['x'], t[3] - s['z']) < 0.7 * s['r'] for s in f.scenes) for f in R.farms):
            clear.append([round(t[1] - 0.1, 2), round(t[3] - 0.1, 2), round(t[1] + 0.1, 2), round(t[3] + 0.1, 2)])
        elif len(keep.lanes) and keep.lane(np.array([[t[1], t[3]]]))[0] < 0.7:          # a trunk before a door
            clear.append([round(t[1] - 0.1, 2), round(t[3] - 0.1, 2), round(t[1] + 0.1, 2), round(t[3] + 0.1, 2)])
    out = dict(inst=inst, trees=trees, clear=clear, gcut=R.gcut() if not quick else {}, **more)
    if R.pave:
        # what the base tile has there and the measured road replaces: its poles and signs, its curbs
        out['icut'] = ['pole', 'sign']
        out['ccut'] = R.pave.old_curbs(ground)
    return out


def _join(D, E):
    """Two sets of decals as one; of two that overlap the one of E stays."""
    if not D.polys:
        return E
    out = Decals(D.g, 0)
    keep = [E.free(p) is not None for p in D.polys]
    out.V, out.F, out.uv, out.col, out.polys, out.cells = E.V, E.F, E.uv, E.col, E.polys, E.cells
    if all(keep):
        n, m = len(out.V), len(out.polys)
        out.V += D.V
        out.F += [[a + n, b + n, c + n] for a, b, c in D.F]
        out.uv += D.uv
        out.col += D.col
        out.polys += D.polys
        for c, ps in D.cells.items():
            out.cells.setdefault(c, []).extend(q + m for q in ps)
    return out


def curb_gaps(R, parts):
    """The stretches of the road edges where the base tile left the curb out though nobody crosses there: where a foot way
    runs along the road (build_town.py takes its strip for a crossing), and at the border of two tiles.
    [(way, side, s0, s1, (part end at s0 or None), (part end at s1 or None))]; the ends are (x, y, z)."""
    P = np.asarray(parts, np.float64).reshape(-1, 2, 3)
    out = []
    x0, z0, x1, z1 = R.rect
    for w in R.ways:
        if not w.curb or not len(P):
            continue
        o, s = w.project(P[..., 0], P[..., 2])
        for side in (1, -1):
            on = np.abs(o * side - w.half - 0.075).max(1) < 0.03
            rows = sorted((min(a), max(a), *((p, q) if a[0] < a[1] else (q, p))) for a, (p, q) in zip(s[on].tolist(), P[on].tolist()) if abs(a[0] - a[1]) > 0.01)
            for a, b in zip(rows, rows[1:]):
                if b[0] - a[1] < 0.05:
                    continue
                q = np.linspace(a[1], b[0], max(2, int(math.ceil((b[0] - a[1]) / 0.1))) + 1)
                E = np.array([w.at(v, side * (w.half + 0.075)) for v in q])
                if not ((E[:, 0] >= x0) & (E[:, 0] < x1) & (E[:, 1] >= z0) & (E[:, 1] < z1)).all():
                    continue                                       # it belongs to the other tile, or no tile knows all of it
                free, along = np.ones(len(q), bool), np.zeros(len(q), bool)
                for v in R.ways:
                    if v is w:
                        continue
                    po, ps = v.project(E[:, 0], E[:, 1])
                    under = (np.abs(po) < v.half + (0.02 if v.cls == 'path' else 0.3)) & (ps > 0) & (ps < v.L)
                    if v.cls != 'path':
                        free &= ~under
                        continue
                    k = np.clip(np.searchsorted(v.S, ps, side='right') - 1, 0, len(v.U) - 1)
                    same = np.abs((v.U[k] * E[:, 2:4]).sum(1)) > 0.87          # within 30 degrees
                    along |= under & same
                    free &= ~(under & ~same)
                # beside the road there is a sidewalk or grass, not a drive
                t, _ = R.G.locate(E[:, 0] - side * E[:, 3] * 0.25, E[:, 1] + side * E[:, 2] * 0.25)
                free &= (t >= 0) & np.isin(R.G.mat[np.maximum(t, 0)], ('k16_town_pavement', GRASS)) & (R.rail_dist(E[:, :2]) > 3.0)
                border = min(np.abs(E[:, 0] - x0).min(), np.abs(E[:, 0] - x1).min(), np.abs(E[:, 1] - z0).min(), np.abs(E[:, 1] - z1).min()) < 2.1
                if not (along.any() or border and q[-1] - q[0] < 2.1):
                    continue
                for run in np.split(np.arange(len(q)), np.nonzero(np.diff(free.astype(int)))[0] + 1):
                    if free[run[0]] and q[run[-1]] - q[run[0]] > 0.3:
                        out.append((w, side, float(q[run[0]]), float(q[run[-1]]), tuple(a[3]) if run[0] == 0 else None, tuple(b[2]) if run[-1] == len(q) - 1 else None))
    return out


def curbs(R, parts, add):
    """The missing parts of the curbs in the measures of the base (0.15 m wide, 0.12 m high, 2 m long). They begin and end at
    the faces of the parts that are there; those end faces are not made twice."""
    V, F, UV = [], [], []
    t = TILE_M['k16_town_curb']
    rows = curb_gaps(R, parts)
    for w, side, s0, s1, a, b in rows:
        st = np.linspace(s0, s1, max(1, int(round((s1 - s0) / 2.0))) + 1)
        C = np.array([w.at(s, side * (w.half + 0.075)) for s in st])
        q, bar = R.G.locate(C[:, 0], C[:, 1])
        y = R.base_at(C[:, :2], q, bar, R.G.V[:, 1]) + 0.12
        # the height of the neighbour at the ends, fading into that of the ground
        da, db = (a[1] - y[0] if a else 0.0), (b[1] - y[-1] if b else 0.0)
        u = (st - s0) / (s1 - s0)
        y = y + da * (1 - u) + db * u
        for end, k in ((a, 0), (b, -1)):
            if end:
                C[k, :2] = end[0], end[2]
        n0 = len(V)
        for (x, z, ux, uz), h in zip(C.tolist(), y.tolist()):
            for off, dy in ((-0.075, -0.17), (-0.075, 0.0), (0.075, 0.0), (0.075, -0.17)):
                V.append((x - uz * off, h + dy, z + ux * off))
        def quad(ids, uv):
            F.append(ids[::-1])                      # counted from the road over the top: the other way round they look out
            UV.extend(uv[::-1])
        for k in range(len(st) - 1):
            i, j = n0 + 4 * k, n0 + 4 * k + 4
            u0, u1 = (st[k] - s0) / t, (st[k + 1] - s0) / t
            for m, wide in ((0, 0.17), (1, 0.15), (2, 0.17)):
                v0, v1 = 0.17 * min(m, 1) + 0.15 * max(m - 1, 0), 0.17 * min(m, 1) + 0.15 * max(m - 1, 0) + wide
                quad((i + m, j + m, j + m + 1, i + m + 1), ((u0, v0 / t), (u1, v0 / t), (u1, v1 / t), (u0, v1 / t)))
        caps = ((0.0, 0.0), (0.0, 0.17 / t), (0.15 / t, 0.17 / t), (0.15 / t, 0.0))
        if not a:
            quad((n0, n0 + 1, n0 + 2, n0 + 3), caps)
        if not b:
            e = len(V) - 4
            quad((e + 3, e + 2, e + 1, e), caps)
    if F:
        # flat faces: each has its own vertices
        add(f'solid__curb_{R.tile[0]}_{R.tile[1]}', 'k16_town_curb', [V[q] for f in F for q in f], [tuple(range(4 * k, 4 * k + 4)) for k in range(len(F))], UV, [(1.0, 1.0, 1.0)] * len(UV))
    return rows, 2 * len(F)


def _decal_normals(D):
    N = np.zeros((len(D.V), 3))
    V, F = np.array(D.V), np.array(D.F)
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    for q in range(3):
        np.add.at(N, F[:, q], n)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    N[N[:, 1] <= 0.7] = (0, 1, 0)
    return N.tolist()


# ============================================================================= checks and pictures

def check(tile, ground, houses, meshes, extras, rep):
    """The errors of the street of a tile ([] = good). `meshes`: the calls of `add`."""
    R, G, D, F = rep['R'], rep['R'].G, rep['D'], rep['F']
    err = []
    # the border: the edges of the new meshes with one face = the edges between the cut and the left base triangles
    ids, P = {}, []
    faces = []
    for name, mat, V, T, *_ in meshes:
        if name.startswith('solid__rd_') and '_pv_' not in name and '_dig_' not in name and not name.endswith('_soil'):      # the measured roads have checks of their own; `_dig_`: the ground round a basement (detail_typical.py); the soil of a scene lies on the ground
            f32 = np.asarray(V, np.float32)
            n = [ids.setdefault(tuple(v), len(ids)) for v in f32.tolist()]
            faces += [[n[q] for q in f] for f in T]
    P = np.array(list(ids), np.float64).reshape(-1, 3)
    faces = np.array(faces).reshape(-1, 3).astype(int)
    faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]

    def rim(T, pos):
        count = {}
        for f in T.tolist():
            for a, b in zip(f, f[1:] + f[:1]):
                k = (a, b) if a < b else (b, a)
                count[k] = count.get(k, 0) + 1
        if any(c > 2 for c in count.values()):
            err.append(f'an edge with more than two faces: {[(pos[a], pos[b]) for (a, b), c in count.items() if c > 2][:3]}')
        return {tuple(sorted((pos[a], pos[b]))) for (a, b), c in count.items() if c == 1}
    mine = R.cut & (R.tag != PAVED) & (R.tag != LAID)
    old = rim(G.T[mine], [tuple(np.float32(v).tolist()) for v in G.V])
    new = rim(faces, list(ids))
    if old != new:
        err.append(f'border: {len(old ^ new)} of {len(old)} edges differ')
    # no overlap in plan: the same border, all faces up, the same area
    if len(faces):
        A, B, C = (P[faces[:, q]] for q in range(3))
        up = np.cross(B - A, C - A)[:, 1] / 2
        cut = float(R.size[mine].sum())
        long_ = np.max([np.linalg.norm(q, axis=1) for q in (B - A, C - B, A - C)], 0)
        down = up < np.minimum(-1e-5, -3e-4 * long_)            # a needle can lose its width in float32: the step is 0.25 mm at x = 2.5 km
        if down.any():
            err.append(f'{int(down.sum())} faces look down')
        if abs(up.sum() - cut) > 1e-4 * cut:
            err.append(f'area {up.sum():.4f}, cut {cut:.4f}')
        # not in the needles: the base has some of 70 m along a road, their middle hangs beside the ground
        long_ = np.max([np.linalg.norm(q, axis=1) for q in (B - A, C - B, A - C)], 0)
        wide = 2 * up > np.where(long_ > 6, 0.15, 0.05) * long_
        M = np.concatenate([P, ((A + B + C) / 3)[wide]])
        t, bar = G.locate(M[:, 0], M[:, 2])
        d = M[:, 1] - np.where(t >= 0, R.base_at(M[:, [0, 2]], t, bar, G.V[:, 1]), np.nan)
        # a long triangle of the base that stays as it is: it hangs over the ground beside it, as in the base
        as_was = M[:, 1] - np.where(t >= 0, (G.V[G.T[np.maximum(t, 0)], 1] * bar).sum(1), np.nan)
        d = np.where((np.arange(len(M)) >= len(P)) & (np.abs(as_was) < np.abs(d)), as_was, d)
        n = np.cross(B - A, C - A)
        steep = wide & (n[:, 1] < 0.6 * np.linalg.norm(n, axis=1))
        rep['steep'] = [int(steep.sum()), M[len(P):][steep[wide]][:3].round(1).tolist()]
        rep['relief'] = (round(float(np.nanmin(d)), 4), round(float(np.nanmax(d)), 4))
        ditch = np.zeros(len(M), bool)
        for f in R.fields:
            for w in f.ditches:
                ditch |= np.abs(w.project(M[:, 0], M[:, 2])[0]) < 1.4
        # independent of base_at: no new vertex is below or above all vertices of the base round it (a hole, a spike)
        lost = []
        for k in np.nonzero((t[:len(P)] >= 0) & R.long[np.maximum(t[:len(P)], 0)])[0].tolist():
            v = np.unique(G.T[G.near(P[k, 0] - 2.5, P[k, 2] - 2.5, P[k, 0] + 2.5, P[k, 2] + 2.5)])
            y = G.V[v[np.hypot(G.V[v, 0] - P[k, 0], G.V[v, 2] - P[k, 2]) < 2.5], 1]
            room = 0.2 if R.tag[t[k]] == -1 else DITCH + 0.05
            if len(y) > 2 and not y.min() - room < P[k, 1] < y.max() + room:
                lost.append(P[k].round(2).tolist())
        if lost:
            err.append(f'{len(lost)} vertices in a hole or on a spike, e.g. {lost[:2]}')
        # the limit holds at the vertices; between them the new mesh can take the other diagonal of a bump of the base
        mid = np.arange(len(M)) >= len(P)
        in_field = mid & (t >= 0) & (R.tag[np.maximum(t, 0)] >= 0)
        # (on a bank or at a wall of the base the ground is good anywhere between its foot and its top)
        # (a vertex only at a cliff: there 0.1 mm decides which level is the base)
        for k in np.nonzero(mid & ~in_field & (np.abs(d) > RELIEF + 0.05) | (np.abs(d) > DITCH))[0].tolist():
            x, z = M[k, 0], M[k, 2]
            v = np.unique(G.T[G.near(x - 2.5, z - 2.5, x + 2.5, z + 2.5)])
            y = np.append(G.V[v[np.hypot(G.V[v, 0] - x, G.V[v, 2] - z) < 2.5], 1], M[k, 1] - as_was[k])
            if np.ptp(y) > (0.4 if mid[k] else 2.5) and y.min() - 0.05 < M[k, 1] < y.max() + 0.05:
                d[k] = 0.0
        rep['worst'] = M[np.nanargmax(np.abs(np.where(ditch, 0, d)))].round(2).tolist()
        if np.isnan(d).any() or np.abs(d[~ditch & ~mid]).max() > RELIEF + 0.002 or np.abs(d[~ditch & ~in_field]).max() > RELIEF + 0.05 or np.abs(d).max() > DITCH + 0.002:
            err.append(f"relief {np.nanmin(d):.3f} .. {np.nanmax(d):.3f} at {rep['worst']}")
    # the new ground must not bury the curbs of the base (0.12 m high)
    C = np.asarray(ground.get('curbs') or [], np.float64).reshape(-1, 2, 3)
    if len(C):
        u = np.linspace(0.05, 0.95, 8)[None, :, None]
        Q = (C[:, None, 0] * (1 - u) + C[:, None, 1] * u).reshape(-1, 3)
        t, _ = G.locate(Q[:, 0], Q[:, 2])
        Q = Q[(t >= 0) & mine[np.maximum(t, 0)]]
        now, was = Q[:, 1] - F.height(Q[:, 0], Q[:, 2]), Q[:, 1] - G.height(Q[:, 0], Q[:, 2])
        bad = (now < 0.03) & (was > 0.03)
        if bad.sum() > 2:                           # a needle over the curb is a point or two
            err.append(f'{int(bad.sum())} points of the curbs are under the new ground, most near {Q[np.nanargmin(np.where(bad, now, np.nan))].round(1).tolist()}')
    # decals: no two overlap, all lie on the ground
    pairs = 0
    for ps in D.cells.values():
        for a in range(len(ps)):
            for b in range(a):
                pairs += convex_overlap(D.polys[ps[a]], D.polys[ps[b]], 2e-3)
    if pairs:
        err.append(f'{pairs} pairs of decals overlap')
    if D.F:
        V, T = np.array(D.V), np.array(D.F)
        M = V[T].mean(1)
        gap = np.abs(M[:, 1] - F.height(M[:, 0], M[:, 2]))
        for k in np.nonzero(gap > 0.002)[0].tolist():            # needles of the base lie over other faces: on one of them is good
            gap[k] = min(gap[k], *np.abs(M[k, 1] - F.heights(M[k, 0], M[k, 2])))
        rep['decal_gap'] = float(np.nanmax(gap))
        if np.isnan(gap).any() or gap.max() > 0.002:
            err.append(f'a decal {np.nanmax(gap):.4f} m off the ground')
    # what stands: not in a house, not on a road
    keep = Keep(R, houses, ground)
    foot = []
    for name, rows in extras['inst'].items():
        L = GATE if name.startswith('gate_') else PANEL if name.startswith('fence_') else 0.0
        for x, y, z, yaw, s, *_ in rows:
            if name == 'stone' or name[:3] in ('yf_', 'yg_', 'yw_', 'yp_', 'yt_', 'yb_'):          # yards.check looks at these
                continue
            n = 14 if L else 1
            for t in np.linspace(0, L * s, n):
                foot.append((name, x + math.cos(yaw) * t, z - math.sin(yaw) * t, y))
    foot += [('tree', t[1], t[3], t[2]) for t in extras['trees']]
    if foot:
        Q = np.array([[f[1], f[2]] for f in foot])
        for what, bad in (('in a house', keep.house(Q, 0.05)), ('on a road', np.array([False] * len(Q)) | _on_road(R, Q, True))):
            bad = [f[0] for f, b in zip(foot, bad) if b and not (f[0] == 'wagon' and what == 'on a road')]
            if bad:
                err.append(f'{len(bad)} points {what}: {sorted(set(bad))}')
    err += check_parts(extras['inst'])
    if R.pave:
        err += R.pave.check(meshes, extras, rep['regions'], F)
        strips = bare_strips(R)
        if strips:
            err.append(f'{sum(q[0] for q in strips):.0f} m2 of bare strips in the grass beside {len(strips)} roads that went, e.g. {max(strips)[0]:.0f} m2 at {list(max(strips)[1:])}')
        left = curbs_left(R, ground, extras.get('ccut'))
        if len(left):
            err.append(f'{len(left)} triangles of old curbs on a new carriageway or beside a road that is not there, e.g. at {left[0].round(1).tolist()}')
    err += rep['yards'].check(extras['inst'], extras['trees'])
    import detail_drone
    err += detail_drone.check(tile)
    n = sum(v for k, v in rep['tris'].items() if k != 'col')               # what is drawn
    if n > 2 * BUDGET:                                           # the build thins what it can; far beyond that something is wrong
        err.append(f'{n} triangles')
    return err


def coplanar(faces, tol=0.002, area=1e-4):
    """Pairs of faces [(material, points)] of one plane that share an area: they would flicker."""
    rows = {}
    out = []
    for k, (_, P) in enumerate(faces):
        P = np.asarray(P, np.float64)
        n = sum(np.cross(P[q] - P[0], P[q + 1] - P[0]) for q in range(1, len(P) - 1))
        ln = np.linalg.norm(n)
        if ln < 2 * area:
            continue
        n = n / ln
        if n[np.argmax(np.abs(n))] < 0:
            n = -n
        d = float(n @ P[0])
        for q in rows.get(tuple(np.round(n * 20).astype(int)), ()):
            m, e, Q = q[1], q[2], q[3]
            if n @ m < 0.99999 or abs(d - e) > tol:
                continue
            u = np.cross(n, (0, 1, 0) if abs(n[1]) < 0.9 else (1, 0, 0))
            u /= np.linalg.norm(u)
            v = np.cross(n, u)
            a, b = [(p @ u, p @ v) for p in P], [(p @ u, p @ v) for p in Q]
            a, b = (a if area2(a) > 0 else a[::-1]), (b if area2(b) > 0 else b[::-1])
            c = clip_convex(a, b)
            if len(c) > 2 and abs(area2(c)) / 2 > area:
                out.append((q[0], k, P.mean(0).round(3).tolist()))
        for dn in {tuple(np.round((n + o) * 20).astype(int)) for o in ((0, 0, 0), (0.02, 0.02, 0.02), (-0.02, -0.02, -0.02), (0.02, -0.02, 0), (-0.02, 0.02, 0))}:
            rows.setdefault(dn, []).append((k, n, d, P))
    return out


_PARTS = {}


def part_faces():
    """{name: [(material, points, normal)]} of the instanced parts, their faults, and their radii."""
    if not _PARTS:
        raw = {}
        build_parts(lambda name, mat, V, F, *a, **k: raw.setdefault(name[5:], []).extend((mat, np.array([V[q] for q in f], np.float64)) for f in F))
        for name, faces in raw.items():
            N = [sum(np.cross(P[q] - P[0], P[q + 1] - P[0]) for q in range(1, len(P) - 1)) for _, P in faces]
            keep = [k for k, n in enumerate(N) if np.linalg.norm(n) > 2e-4]
            _PARTS[name] = ([faces[k][0] for k in keep], [faces[k][1] for k in keep], np.array([N[k] / np.linalg.norm(N[k]) for k in keep]).reshape(-1, 3),
                            max(np.hypot(P[:, 0], P[:, 2]).max() for _, P in faces))
    return _PARTS


def _boxes(F):
    """(low, high) of each face of (materials, points, normals[, low, high])."""
    if len(F) > 3:
        return F[3], F[4]
    at = np.cumsum([0, *(len(P) for P in F[1][:-1])])
    V = np.concatenate(F[1])
    return np.minimum.reduceat(V, at), np.maximum.reduceat(V, at)


def flat_pairs(A, B, tol=0.003, area=1e-4):
    """The places where a face of A and a face of B, (materials, points, normals), lie in one plane over each other."""
    # only faces whose boxes meet
    (la, ha), (lb, hb) = (_boxes(q) for q in (A, B))
    ia = np.nonzero((la < hb.max(0) + 0.03).all(1) & (ha > lb.min(0) - 0.03).all(1))[0]
    ib = np.nonzero((lb < ha.max(0) + 0.03).all(1) & (hb > la.min(0) - 0.03).all(1))[0]
    if not len(ia) or not len(ib):
        return []
    same = A[1] is B[1]
    A, B = [([q[0][i] for i in k], [q[1][i] for i in k], q[2][k]) for q, k in ((A, ia), (B, ib))]
    da, db = np.array([n @ P[0] for n, P in zip(A[2], A[1])]), np.array([n @ P[0] for n, P in zip(B[2], B[1])])
    dot = A[2] @ B[2].T
    near_ = (np.abs(dot) > 0.9998) & (np.abs(da[:, None] - np.sign(dot) * db[None]) < 0.02)
    if same:
        near_ = np.triu(near_, 1)
    if near_.any():
        near_ &= ((la[ia][:, None] < hb[ib][None] + 0.03) & (ha[ia][:, None] > lb[ib][None] - 0.03)).all(2)
    out = []
    for i, k in zip(*np.nonzero(near_)):
        n, P, Q = A[2][i], A[1][i], B[1][k]
        u = np.cross(n, (0, 1, 0) if abs(n[1]) < 0.9 else (1, 0, 0))
        u /= np.linalg.norm(u)
        v = np.cross(n, u)
        a, b = [(p @ u, p @ v) for p in P], [(p @ u, p @ v) for p in Q]
        a, b = (a if area2(a) > 0 else a[::-1]), (b if area2(b) > 0 else b[::-1])
        c = clip_convex(a, b)
        if len(c) > 2 and abs(area2(c)) / 2 > area:
            m = np.mean(c, 0)                                  # the distance of the two planes in the middle of the shared part
            x = u * m[0] + v * m[1] + n * da[i]
            if abs((x - Q[0]) @ B[2][k]) < tol:
                out.append((A[0][i], B[0][k], x))
    return out


def touching(inst, names):
    """Pairs of instances with faces in one plane: [((name, number), (name, number), (material, material, point))]."""
    parts, out = part_faces(), []
    at = [(name, k) for name in inst if name in parts and names(name) for k in range(len(inst[name]))]
    rows = [(name, *map(float, inst[name][k])) for name, k in at]
    if len(rows) < 2:
        return out
    X, reach = np.array([[r[1], r[3]] for r in rows]), np.array([parts[r[0]][3] * r[5] * (max(r[6], r[8]) if len(r) > 6 else 1.0) for r in rows])

    flat = {}

    def placed(r):
        mats, P, N, _ = parts[r[0]]
        T, at_ = inst_frame(r[1:])
        n = N @ np.linalg.inv(T)
        if r[0] not in flat:
            flat[r[0]] = np.concatenate(P), np.cumsum([0, *(len(q) for q in P[:-1])])
        V, at0 = flat[r[0]]
        V = V @ T.T + at_ - base                                       # near the origin: the distances of the planes stay exact
        return mats, np.split(V, at0[1:]), n / np.linalg.norm(n, axis=1)[:, None], np.minimum.reduceat(V, at0), np.maximum.reduceat(V, at0)
    for k in range(len(rows)):
        near_ = np.nonzero(np.hypot(*(X[k + 1:] - X[k]).T) < reach[k + 1:] + reach[k])[0] + k + 1
        if at[k][0].startswith('yb_'):                                  # leaves among leaves of a bed, each turned another way
            near_ = near_[[not at[m][0].startswith('yb_') for m in near_]]
        base = np.array(rows[k][1:4])
        A = placed(rows[k]) if len(near_) else None
        for m in near_.tolist():
            bad = flat_pairs(A, placed(rows[m]))
            if bad:
                out.append((at[k], at[m], (bad[0][0], bad[0][1], (bad[0][2] + base).round(2).tolist())))
    return out


def settle(inst):
    """Two instances with faces in one plane would flicker: a weed that stands in something goes, of two other things one
    (a post before a panel) moves by a centimetre."""
    for turn in range(6):
        pairs = touching(inst, lambda n: n != 'stone')
        if not pairs:
            return
        gone, moved = {}, set()
        for a, b, _ in pairs:
            weed = next((q for q in (b, a) if q[0].startswith('weed')), None)
            if weed:
                if not any(q[1] in gone.get(q[0], ()) for q in (a, b)):
                    gone.setdefault(weed[0], set()).add(weed[1])
                continue
            q = a if a[0].startswith(('post_', 'yp_')) else b
            if q not in moved:
                moved.add(q)
                r = inst[q[0]][q[1]]
                r[0], r[1], r[2] = round(r[0] + 0.011 + 0.006 * turn, 3), round(r[1] - 0.006 - 0.002 * turn, 3), round(r[2] + 0.007 + 0.009 * turn, 3)
        for name, ks in gone.items():
            inst[name] = [r for k, r in enumerate(inst[name]) if k not in ks]


def check_parts(inst):
    """Faces that would flicker: in each part, and between two instances that touch."""
    parts, err, found = part_faces(), [], {}
    for name in sorted(set(inst) & set(parts)):
        bad = flat_pairs(parts[name][:3], parts[name][:3])
        if bad:
            err.append(f'inst_{name}: {len(bad)} pairs of faces in one plane, e.g. {bad[0][0]} | {bad[0][1]} at {bad[0][2].round(3).tolist()}')
    for a, b, (m0, m1, p) in touching(inst, lambda n: n != 'stone'):
        found.setdefault(tuple(sorted((a[0], b[0]))), [0, p, (m0, m1)])[0] += 1
    return err + [f'inst_{a} and inst_{b}: faces in one plane in {n} places ({m[0]} | {m[1]}), e.g. at {at}' for (a, b), (n, at, m) in found.items()]


def bare_strips(R):
    """The base grass that is still bare beside a road of the map that went: [(m2, x, z)] by road. A water, a road or a path of the
    base that stays, and a new area have a bare border of their own."""
    G, out = R.G, []
    stays = np.zeros(len(G.V), bool)
    stays[G.T[~R.cut & (G.mat != GRASS)]] = True
    t = np.nonzero(~R.cut & ~R.made & (G.mat == GRASS) & (G.C[G.T].mean(1) < 0.75) & ~stays[G.T].any(1))[0]
    t = t[seg_dist(R.mid[t], R.pave.A, R.pave.B, 4.0) > 2.0]
    t = t[(R.rail_dist(R.mid[t]) > 3.6) & ~np.isin(t, list(R.stay))]                # the ground of a railway, and of a region without a clean border (`kept`), stays
    P = G.V[G.T[t]][:, :, [0, 2]]
    a, b = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
    size = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2
    for w in R.ways:
        if w.id in R.paved:
            o, s = w.project(R.mid[t, 0], R.mid[t, 1])
            m = (np.abs(o) < w.half + 3) & (s > 0) & (s < w.L)
            if size[m].sum() > 3:
                out.append((float(size[m].sum()), *R.mid[t[m][0]].round(1).tolist()))
    return out


def curbs_left(R, ground, cut):
    """The middles of the triangles of the base curbs that stay although their road went."""
    import detail_pave
    C = ground.get('curb_mesh')
    if not C or R.tile == detail_pave.SITE:
        return np.zeros((0, 2))
    T = np.asarray(C['idx']).reshape(-1, 3)
    P = np.asarray(C['pos'], np.float64).reshape(-1, 3)[T].mean(1)[:, [0, 2]]
    stay = np.ones(len(T), bool)
    stay[cut['t'] if cut else []] = False
    P = P[stay]
    bad = R.pave.near(P, 0.0, low=True) & ~R.pave.by_hand(P)
    for w in R.ways:
        if w.id in detail_pave.moved_roads():
            o, s = w.project(P[:, 0], P[:, 1])
            m = np.nonzero((np.abs(np.abs(o) - w.half) < 0.4) & (s > 0) & (s < w.L))[0]
            others = [v for v in R.ways if v.id not in R.paved and v.cls != 'path']
            bad[m] |= ~np.any([np.abs(np.abs(v.project(P[m, 0], P[m, 1])[0]) - v.half) < 1.0 for v in others], 0) if others else True
    return P[bad]


def _on_road(R, Q, low=False):
    bad = np.zeros(len(Q), bool)
    for w in R.ways:
        if w.cls != 'path' and w.id not in R.paved:
            bad |= np.abs(w.project(Q[:, 0], Q[:, 1])[0]) < w.half
    if R.pave:                                                 # low: only where the wheels run
        import detail_pave
        if low and bad.any():                                  # beside a measured carriageway its edge counts, not the width of the map
            bad &= ~R.pave.near(Q, 1.5, low=True)
        bad |= detail_pave.measured(Q, 0.0, True) if low else R.pave.paved(Q, 0.0)
    return bad


def _qa_material(bpy, name, atlas):
    """A stand-in for the material of the game: its real picture, and for the grass the ragged brown border that autumn.js
    draws from the vertex colour."""
    tex = os.path.join(ROOT, 'blender', 'tex')
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    new, link = nt.nodes.new, nt.links.new
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Roughness'].default_value = 0.06 if name == RD + 'puddle' else 0.95

    def mixer(kind, a, c, fac=1.0):
        q = new('ShaderNodeMix')
        q.data_type, q.blend_type = 'RGBA', kind
        q.inputs[0].default_value = fac
        rgba = [s for s in q.inputs if s.type == 'RGBA']
        for s, v in zip(rgba, (a, c)):
            if isinstance(v, tuple):
                s.default_value = (*v, 1.0)
            else:
                link(v, s)
        return q, next(s for s in q.outputs if s.type == 'RGBA')
    col = new('ShaderNodeVertexColor')
    col.layer_name = 'Col'
    short = name.replace('k16_dt_', '').replace('k16_town_', '')
    base = not name.startswith('k16_dt_')
    pic = os.path.join(tex, 'detail', f'dt_{short}.jpg') if not base else os.path.join(tex, {'pavement': 'curb', 'ballast': 'curb', 'curb': 'curb'}.get(short, short) + '.jpg')
    if name == DECAL and atlas is not None:
        t = new('ShaderNodeTexImage')
        t.image = atlas
        out = mixer('MULTIPLY', t.outputs[0], col.outputs[0])[1]
        link(t.outputs[1], b.inputs['Alpha'])
    elif os.path.exists(pic):
        t = new('ShaderNodeTexImage')
        t.image = bpy.data.images.load(pic, check_existing=True)
        out = mixer('MULTIPLY', t.outputs[0], (1.0, 1.0, 1.0) if base else col.outputs[0])[1]
        if name == GRASS:
            out = mixer('MULTIPLY', out, (0.74, 0.72, 0.46))[1]
            out = mixer('MIX', out, (0.20, 0.16, 0.055), 0.25)[1]
            geo = new('ShaderNodeNewGeometry')
            rag = new('ShaderNodeTexNoise')
            rag.inputs['Scale'].default_value = 4.7
            link(geo.outputs['Position'], rag.inputs['Vector'])
            edge = new('ShaderNodeMapRange')
            edge.inputs[2].default_value, edge.inputs[3].default_value, edge.inputs[4].default_value = 0.3, 1.0, 0.0
            edge.interpolation_type = 'SMOOTHSTEP'
            link(col.outputs[0], edge.inputs[0])
            su = new('ShaderNodeMath')
            su.operation = 'MULTIPLY_ADD'
            su.inputs[1].default_value = 0.9
            link(edge.outputs[0], su.inputs[0])
            rg = new('ShaderNodeMath')
            rg.operation = 'MULTIPLY_ADD'
            rg.inputs[1].default_value, rg.inputs[2].default_value = 0.9, -0.45
            link(rag.outputs[0], rg.inputs[0])
            link(rg.outputs[0], su.inputs[2])
            st = new('ShaderNodeMapRange')
            st.inputs[1].default_value, st.inputs[2].default_value, st.inputs[4].default_value = 0.35, 0.65, 0.8
            st.interpolation_type = 'SMOOTHSTEP'
            link(su.outputs[0], st.inputs[0])
            q, out = mixer('MIX', out, (0.13, 0.11, 0.08))
            link(st.outputs[0], q.inputs[0])
    else:
        c = {'st_metal': (0.68,) * 3, 'st_mesh': (0.8,) * 3, 'st_wire': (0.13,) * 3, 'rd_puddle': (0.03,) * 3}.get(short, (0.5, 0.48, 0.45))
        out = mixer('MULTIPLY', c, (1.0, 1.0, 1.0) if base else col.outputs[0])[1]
    nor = os.path.join(tex, 'detail', f'dt_{short}_normal.png')
    if not base and os.path.exists(nor):
        t = new('ShaderNodeTexImage')
        t.image = bpy.data.images.load(nor, check_existing=True)
        t.image.colorspace_settings.name = 'Non-Color'
        nm = new('ShaderNodeNormalMap')
        se, co = new('ShaderNodeSeparateColor'), new('ShaderNodeCombineColor')           # blue holds the roughness (autumn.js)
        link(t.outputs[0], se.inputs[0])
        link(se.outputs[0], co.inputs[0])
        link(se.outputs[1], co.inputs[1])
        co.inputs[2].default_value = 1.0
        link(co.outputs[0], nm.inputs['Color'])
        link(nm.outputs[0], b.inputs['Normal'])
    link(out, b.inputs['Base Color'])
    if short in ('st_film', 'st_mesh'):
        b.inputs['Alpha'].default_value = 0.42
    if name.startswith(ST):
        object_colour(m)
    return m


def object_colour(m):
    """The base colour of a material times the colour of the object: in the game the colour of the instance."""
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color']
    info, mix = nt.nodes.new('ShaderNodeObjectInfo'), nt.nodes.new('ShaderNodeMix')
    mix.data_type, mix.blend_type = 'RGBA', 'MULTIPLY'
    mix.inputs[0].default_value = 1.0
    x, y = [s for s in mix.inputs if s.type == 'RGBA']
    if b.links:
        nt.links.new(b.links[0].from_socket, x)
    else:
        x.default_value = b.default_value
    nt.links.new(info.outputs['Color'], y)
    nt.links.new(next(s for s in mix.outputs if s.type == 'RGBA'), b)


def placed(bpy, name, me, row):
    """An object with the mesh `me` (Blender axes) at an instance row; its colour is the colour of the object."""
    from mathutils import Matrix
    T, at = inst_frame(row)
    S = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])                 # Blender (x, y, z) -> game (x, z, -y)
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = S.T @ T @ S, S.T @ at
    ob = bpy.data.objects.new(name, me)
    ob.matrix_world = Matrix(M.tolist())
    if len(row) > 9:
        ob.color = (*row[9:12], 1.0)
    return ob


def _qa_trees(bpy, obj, link, rows, kinds, meta):
    """Stand-ins for the trees and bushes of the game: a trunk and a crown of tufts in the colours of October."""
    look = {'birch': ((0.50, 0.33, 0.05), (0.62, 0.60, 0.55)), 'linden': ((0.40, 0.30, 0.06), (0.12, 0.10, 0.08)), 'maple': ((0.48, 0.20, 0.03), (0.13, 0.11, 0.09)), 'rowan': ((0.33, 0.13, 0.04), (0.16, 0.14, 0.12)),
            'lilac': ((0.13, 0.15, 0.05), (0.12, 0.10, 0.08)), 'spruce': ((0.025, 0.045, 0.022), (0.10, 0.08, 0.06)), 'pine': ((0.045, 0.065, 0.03), (0.25, 0.13, 0.07)), 'willow': ((0.2, 0.2, 0.06), (0.12, 0.1, 0.08)),
            'cherry': ((0.30, 0.17, 0.04), (0.13, 0.09, 0.07)), 'briar': ((0.25, 0.12, 0.04), (0.15, 0.08, 0.05)), 'buckthorn': ((0.20, 0.19, 0.06), (0.12, 0.1, 0.08)), 'pinelet': ((0.04, 0.06, 0.03), (0.2, 0.12, 0.07))}
    rng = np.random.default_rng(3)
    made = {}
    for k in {r[0] for r in rows}:
        name = kinds[k]
        H, W = meta[name]['h'], meta[name]['w'] / 2
        leaf, bark = look.get(name, look['birch'])
        V, F, C = [], [], []

        def face(P, c):
            F.append(list(range(len(V), len(V) + len(P))))
            V.extend(P)
            C.extend([c] * len(P))
        tr = max(0.04, meta[name].get('trunk', 0.1))
        ring = lambda r, y: [(r * math.cos(q * 1.0472), y, r * math.sin(q * 1.0472)) for q in range(6)]
        for q in range(6):
            a, b = ring(tr, 0), ring(tr * 0.4, H * 0.85)
            face([a[q], b[q], b[(q + 1) % 6], a[(q + 1) % 6]], bark)
        conifer = name in ('spruce', 'pine', 'pinelet')
        low = {'spruce': 0.08, 'pine': 0.5, 'lilac': 0.05, 'rowan': 0.2, 'buckthorn': 0.05, 'briar': 0.04, 'sallow': 0.05, 'pinelet': 0.05, 'cherry': 0.12, 'wormwood': 0.1}.get(name, 0.25)
        for _ in range(5200 if not conifer else 5200):
            y = low + (1 - low) * rng.random()
            rr = W * ((1.05 - y) / (1.05 - low) if name == 'spruce' else math.sqrt(max(0.02, 1 - ((y - 0.58) / 0.47) ** 2)))
            r, a = rr * rng.random() ** 0.45, 6.283 * rng.random()
            c = np.array([r * math.cos(a), y * H, r * math.sin(a)])
            u, v = rng.normal(size=3), rng.normal(size=3)
            sz = (0.24 if not conifer else 0.26) * (H / 15) ** 0.5
            u, v = u / np.linalg.norm(u) * sz, v / np.linalg.norm(v) * sz
            face([tuple(c - u), tuple(c + v), tuple(c + u)], tuple(np.array(leaf) * rng.uniform(0.5, 1.35)))
        me = obj('tree_' + name, 'k16_dt_qa_tree', V, F, None, np.array(C)).data
        made[k] = me
    for k, x, y, z, yaw, sc, *shape in rows:
        w, h = shape[2:] if shape else (1.0, 1.0)
        ob = bpy.data.objects.new('tree', made[k])
        ob.location, ob.rotation_euler, ob.scale = (x, -z, y), (0, 0, yaw), (sc * w, sc * w, sc * h)
        link(ob)


def qa_scene(tile, ground, houses, meshes, extras, rep):
    """The tile in Blender with stand-in materials: the base ground that is left, the street, blocks for the houses."""
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    n = 1024
    atlas = bpy.data.images.new('decal', n, n, alpha=True)
    atlas.pixels.foreach_set(decal_atlas(n).ravel())
    atlas.pack()
    mats, R, G = {}, rep['R'], rep['R'].G

    def obj(name, mat, V, F, uv=None, col=None, normals=None):
        me = bpy.data.meshes.new(name)
        me.from_pydata([(x, -z, y) for x, y, z in V], [], [tuple(f) for f in F])
        if uv is not None:
            me.uv_layers.new(name='UVMap').data.foreach_set('uv', np.asarray(uv, np.float32).ravel())
        c = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER')
        c.data.foreach_set('color', np.c_[np.asarray(col if col is not None else np.ones((len(me.loops), 3)), np.float32), np.ones(len(me.loops), np.float32)].ravel())
        if mat not in mats:
            mats[mat] = _qa_material(bpy, mat, atlas)
        me.materials.append(mats[mat])
        if normals is not None:
            me.polygons.foreach_set('use_smooth', np.ones(len(F), bool))
            if me.validate():
                print('repaired', name)
            me.normals_split_custom_set_from_vertices([(x, -z, y) for x, y, z in normals])
        ob = bpy.data.objects.new(name, me)
        return ob
    link = sc.collection.objects.link
    for m in sorted(set(G.mat.tolist())):
        T = G.T[(G.mat == m) & ~R.cut]
        if len(T):
            used, back = np.unique(T, return_inverse=True)
            t = TILE_M.get(m, 2.0)
            link(obj('base_' + m, m, G.V[used].tolist(), back.reshape(-1, 3).tolist(), np.stack([G.V[T, 0] / t, -G.V[T, 2] / t], 2), np.repeat(G.C[T].reshape(-1, 1), 3, 1), normals=G.N[used].tolist()))
    for name, mat, V, F, uv, col, normals in meshes:
        if not name.startswith('col__'):
            ob = obj(name, mat, V, F, uv, col, normals)
            if mat == DECAL:
                ob.location.z = 0.002
            link(ob)
    parts = {}

    def part(name, mat, V, F, uv, col, keep=1, normals=None):
        parts.setdefault(name[5:], []).append(obj(name, mat, V, F, uv, col).data)
    build_parts(part)
    for name, rows in extras['inst'].items():
        for row in rows:
            for me in parts.get(name, ()):
                link(placed(bpy, name, me, row))
    kinds = Town.get()['kinds']
    meta = json.load(open(os.path.join(ROOT, 'web', 'public', 'trees', 'trees.json'), encoding='utf-8'))['kinds']
    cleared = lambda t: any(c[0] < t[1] < c[2] and c[1] < t[3] < c[3] for c in extras['clear'])
    _qa_trees(bpy, obj, link, extras['trees'] + [t for t in ground.get('trees') or [] if not cleared(t)], kinds, meta)
    V, F = [], []
    for h in houses:
        y = float(np.nanmean(G.height([p[0] for p in h], [p[1] for p in h]))) if len(h) > 2 else float('nan')
        if y == y:
            k = len(V)
            V += [(p[0], y - 0.5, p[1]) for p in h] + [(p[0], y + 3.5, p[1]) for p in h]
            m = len(h)
            F += [[k + q, k + (q + 1) % m, k + m + (q + 1) % m, k + m + q] for q in range(m)] + [[k + m + q for q in range(m)]]
    if V:
        link(obj('houses', 'k16_town_house', V, F))
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sun.data.energy, sun.data.angle = 3.0, 0.02
    sun.rotation_euler = (math.radians(58), 0, math.radians(35))
    link(sun)
    sc.world = bpy.data.worlds.new('w')
    sc.world.use_nodes = True
    bg = next(q for q in sc.world.node_tree.nodes if q.type == 'BACKGROUND')
    bg.inputs[0].default_value, bg.inputs[1].default_value = (0.55, 0.66, 0.80, 1), 0.7
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    cam.data.lens, cam.data.clip_end = 24, 600
    link(cam)
    sc.camera = cam
    sc.render.engine = 'BLENDER_EEVEE'
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    sc.view_settings.view_transform = 'AgX'
    return sc, cam


def shoot(sc, cam, eye, target, path):
    import bpy
    from mathutils import Vector
    a, b = Vector((eye[0], -eye[2], eye[1])), Vector((target[0], -target[2], target[1]))
    cam.location, cam.rotation_euler = a, (b - a).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print('render', path)


def run(tile, street=None):
    """(ground, houses, meshes, extras, report) of a tile, with the inputs that build_detail.py gives."""
    i, j = tile
    ground = json.load(open(os.path.join(STREET, 'tiles', f'g_{i}_{j}.json')))
    if street is None:
        path = os.path.join(ROOT, 'data', 'detail', 'street', f'{i}_{j}.json')
        street = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else None
    t = ground['tile']
    box = (t['x0'], t['z0'], t['x0'] + t['size'], t['z0'] + t['size'])
    from detail_yard import land
    houses = [b['pts'] for b in near(Town.get()['buildings'], box, 5) if b['id'] not in land()['glass']]
    meshes, rep = [], {}

    def add(name, mat, verts, faces, uvs, colours, keep=1, normals=None):
        assert len(uvs) == len(colours) == sum(len(f) for f in faces), name
        meshes.append((name, mat, verts, faces, uvs, colours, normals))
    extras = build_street((i, j), street, ground, houses, add, rep)
    return ground, houses, meshes, extras, rep


def main(argv):
    import time
    render = argv[argv.index('--render') + 1] if '--render' in argv else None
    street = json.load(open(argv[argv.index('--street') + 1])) if '--street' in argv else None
    bad = 0
    for i, j in [tuple(map(int, a.split(','))) for a in argv if a[0].isdigit() and ',' in a]:
        t0 = time.time()
        ground, houses, meshes, extras, rep = run((i, j), (street or {}).get(f'{i},{j}') if street else None)
        err = check((i, j), ground, houses, meshes, extras, rep)
        bad += len(err)
        print(f"tile {i},{j}: {'OK' if not err else 'FAILED'} {err or ''} triangles {rep['tris']}, cut {int(rep['R'].cut.sum())}, base kept at {[p[0] for p in rep['R'].kept]}, regions {len(rep['regions'])}, "
              f"relief {rep.get('relief')}, steep {rep.get('steep')}, decal gap {rep.get('decal_gap')}, decals {len(rep['D'].polys)}, fields {[(f.kind, [q['name'] for q in f.scenes], len(f.marks), len(f.pools), getattr(f, 'spent', 0)) for f in rep['R'].fields]}, pools {sum(r['pools'] for r in rep['regions'])}, inst { {k: len(v) for k, v in extras['inst'].items()} }, trees {len(extras['trees'])}, {time.time() - t0:.1f} s", flush=True)
        if render:
            os.makedirs(render, exist_ok=True)
            sc, cam = qa_scene((i, j), ground, houses, meshes, extras, rep)
            views(sc, cam, (i, j), rep, extras, render)
    return bad


def G_or(F, x, z):
    y = float(F.height([x], [z])[0])
    return y if y == y else 0.0


def views(sc, cam, tile, rep, extras, out):
    """One picture along the most telling segment of each surface of the tile, one of each kind of thing."""
    R, F = rep['R'], rep['F']
    seen = set()
    for name, rows in sorted(extras['inst'].items()):
        kind = 'gate' if name.startswith('gate_') else name
        if kind in seen or name.startswith(('fence_', 'post_', 'wicket_', 'shrub', 'stone', 'weed')) or R.fields:
            continue
        seen.add(kind)
        x, y, z, yaw, s = rows[len(rows) // 2]
        d = {'wagon': 13.0, 'gate': 6.0, 'hut': 7.0, 'signal': 7.0}.get(kind, 3.5)
        vx, vz = math.sin(yaw) + 0.6 * math.cos(yaw), math.cos(yaw) - 0.6 * math.sin(yaw)
        side = 1 if kind != 'gate' else -1                          # the front of a gate is its -z
        ex, ez = x + side * vx * d, z + side * vz * d
        ey = float(rep['F'].height([ex], [ez])[0])
        if ey == ey:
            shoot(sc, cam, (ex, ey + 1.7, ez), (x, y + (2.0 if d > 6.5 else 0.8), z), os.path.join(out, f'{tile[0]}_{tile[1]}_inst_{kind}.png'))
    best = {}
    x0, z0, x1, z1 = R.rect
    for f in R.farms:
        name = os.path.join(out, f'{tile[0]}_{tile[1]}_field{f.k}_{f.kind}')
        at = lambda x, z, h: (float(x), G_or(F, x, z) + h, float(z))
        for n, q in enumerate(f.scenes[:3]):
            # where a person first sees the scene: outside its front, at eye height
            for d in (q['r'] + 7, q['r'] + 4, q['r'] + 1):
                a = q['yaw'] + 0.35
                ex, ez = q['x'] + d * math.sin(a), q['z'] + d * math.cos(a)
                if x0 < ex < x1 and z0 < ez < z1:
                    break
            shoot(sc, cam, at(ex, ez, 1.6), at(q['x'], q['z'], 1.1), f"{name}_{'main' if q['main'] else 'more%d' % n}_{q['name']}.png")
        if f.scenes:                                    # from the edge of the field
            q = f.scenes[0]
            d = np.hypot(f.E[:, 0] - q['x'], f.E[:, 1] - q['z'])
            e = f.E[int(np.argmin(np.abs(d - q['r'] - 26)))]
            shoot(sc, cam, at(*(e + (np.array([q['x'], q['z']]) - e) * 0.03), 1.6), at(q['x'], q['z'], 1.0), name + '_edge.png')
        ends = [(m, k) for m in f.marks for k in (0, 1) if (m.f1 if k else m.f0) > 0 and m.kind == 'wheels'] or [(m, k) for m in f.marks for k in (0, 1) if (m.f1 if k else m.f0) > 0]
        for m, k in ends[:1]:
            s = m.w.L if k else 0.0
            back = -1 if k else 1
            e, t = m.w.at(float(np.clip(s + back * 14, 0, m.w.L)), 0.6), m.w.at(s)
            shoot(sc, cam, at(e[0], e[1], 1.6), at(t[0], t[1], 0.0), name + '_track_end.png')
    for c in Town.get()['crossings']:
        if x0 + 12 < c['x'] < x1 - 12 and z0 + 12 < c['z'] < z1 - 12 and not c['foot']:
            w = next(w for w in R.ways if w.id == Town.get()['roads'][c['road']]['id'])
            s = float(w.project(np.array([c['x']]), np.array([c['z']]))[1][0])
            ex, ez, *_ = w.at(max(0, s - 7), 2.0)
            y = F.height([ex, c['x']], [ez, c['z']])
            shoot(sc, cam, (ex, y[0] + 1.7, ez), (c['x'], y[1], c['z']), os.path.join(out, f'{tile[0]}_{tile[1]}_crossing.png'))
    for w in R.ways:
        for g in w.segs:
            x, z, ux, uz = w.at((g['s0'] + g['s1']) / 2)
            if w.cls == 'path' or not (x0 + 15 < x < x1 - 15 and z0 + 15 < z < z1 - 15) or not np.isfinite(F.height([x], [z])[0]):
                continue
            score = g['potholes'] + g['puddles'] + 10 * g['depth'] + 0.3 * g['wear'] + 0.1 * h01(w.id, g['s0'])
            if score > best.get(g['surface'], (0,))[0]:
                best[g['surface']] = (score, w, g)
    for name, (_, w, g) in best.items():
        a, b = g['s0'], min(w.L, g['s0'] + 9)
        ex, ez, *_ = w.at(max(0, a - 1.0), 0.35)
        tx, tz, *_ = w.at(b)
        ey, ty = F.height([ex, tx], [ez, tz])
        if ey == ey and ty == ty:
            shoot(sc, cam, (ex, ey + 1.65, ez), (tx, ty, tz), os.path.join(out, f'{tile[0]}_{tile[1]}_{name}.png'))


if __name__ == '__main__':
    sys.path.insert(0, os.path.join(ROOT, 'blender'))
    sys.modules['detail_street'] = sys.modules['__main__']          # detail_field.py uses this very module
    n_bad = main(sys.argv[sys.argv.index('--') + 1:])
    sys.stdout.flush()
    os._exit(1 if n_bad else 0)
