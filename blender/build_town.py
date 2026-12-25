"""The territory round the site (AGENTS.md section 2j): the ground, roads, railways, level crossings, water, the fence
on the owner's polygon, placeholder houses and trees, in streamed tiles of 256 m; the far layer (house boxes, fence
quads, tree lines, a 16 m ground) that is always loaded; and the parts (fence panel, pillar, sleeper, pole, sign,
barrier) with the real materials.

    Blender -b -P blender/build_town.py -- [--tiles i0-i1[,j0-j1]] [--far] [--parts] [--render DIR] [--out data/glb/town]

Inputs: data/town/town.json (tools/extract_town.py, extract_town_ground.py, classify_town.py), data/town/ground.json
+ ground.bin (the 1 m grid of the laser scan, not in git), web/public/trees/trees.json (build_trees.py).
Outputs (raw GLBs, tools/pack_town.sh packs them): data/glb/town/t_<i>_<j>.glb, town_far.glb, town_parts.glb, and
web/public/town_meta.json (with --far).

The tiles and the far layer carry no textures: their materials are bare materials with the names of the game
(`k16_town_*`, `k16_pond_water`); the client takes the material instances of town_parts.glb. Only --parts makes the
textures (the pipeline of build_k16.py: blender/tex, KTX2 by pack_town.sh).

Coordinates: the game frame (x, z) of AGENTS.md; Blender X = x, Y = -z, Z = game height. The tile (i, j) covers
x = TX0 + 256 i .. +256, z = TZ0 + 256 j .. +256.
"""
import hashlib, importlib.util, json, math, os, sys, time, types, zlib

import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt
from mathutils.kdtree import KDTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'blender'))
from geo import GridIndex, bbox, ccw, centroid, grow, inside, min_rect, ring_dist, seg_dist, simplify  # noqa: E402

TOWN_DIR = os.path.join(ROOT, 'data', 'town')
TOWN = json.load(open(os.path.join(TOWN_DIR, 'town.json'), encoding='utf-8'))
import kv_site as KV                       # the quarter at Jubilejas iela: models in place of 3 placeholder houses
TOWN['buildings'] = [b for b in TOWN['buildings'] if b['id'] not in KV.REMOVED and not b.get('gone')]
GJ = json.load(open(os.path.join(TOWN_DIR, 'ground.json'), encoding='utf-8'))
TREES_JSON = json.load(open(os.path.join(ROOT, 'web', 'public', 'trees', 'trees.json'), encoding='utf-8'))
TREE_KINDS = list(TREES_JSON['kinds'])
OUT_DEFAULT = os.path.join(ROOT, 'data', 'glb', 'town')

TILES = TOWN['tiles']
TX0, TZ0, TILE = TILES['x0'], TILES['z0'], TILES['size']
SITE = tuple(TOWN['site'])
POLY = [tuple(p) for p in TOWN['polygon']]
FENCE_H, PANEL = 2.0, 2.5
PILLAR_W = 0.22

# ---- the toolkit of build_k16.py (and its parts: build_site.py gives the heights of the site at the seam)
_spec = importlib.util.spec_from_file_location('build_k16', os.path.join(ROOT, 'blender', 'build_k16.py'))
k16 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(k16)
k = types.SimpleNamespace(**vars(k16))
S = k16.SITE
# the lake Mičurinieša ezers and the dachas round it (AGENTS.md section 2o)
_spec = importlib.util.spec_from_file_location('build_lake', os.path.join(ROOT, 'blender', 'build_lake.py'))
LAKE = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LAKE)

# the sands: the piers of the bridge that was never finished and the sand pit (AGENTS.md section 2q)
_spec = importlib.util.spec_from_file_location('build_sands', os.path.join(ROOT, 'blender', 'build_sands.py'))
SANDS = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SANDS)

# ---- materials of the territory: name -> (texture key or colour, tile, roughness, metallic, normal key, alpha)
# (the row format of MATDEF in build_k16.py). The names of the game are 'k16_' + name.
MATDEF = {
    'town_wall_brick': ('town_wall_brick', (2.0, 2.0), 0.85, 0, 'town_wall_brick_n', None),
    'town_wall_silicate': ('town_wall_silicate', (2.0, 2.0), 0.85, 0, 'town_wall_silicate_n', None),
    'town_wall_plaster': ('town_wall_plaster', (2.5, 2.5), 0.9, 0, 'town_wall_plaster_n', None),
    'town_wall_panel': ('town_wall_panel', (3.0, 3.0), 0.9, 0, 'town_wall_panel_n', None),
    'town_wall_wood': ('door_planks', (1.3, 1.3), 0.75, 0, 'door_planks_n', None),
    'town_roof_metal': ('town_roof_metal', (1.2, 1.2), 0.5, 0.6, 'town_roof_metal_n', None),
    'town_roof_slate': ('town_roof_slate', (1.2, 1.2), 0.85, 0, 'town_roof_slate_n', None),
    'town_roof_felt': ('town_roof_felt', (2.0, 2.0), 0.95, 0, 'town_roof_felt_n', None),
    'town_plinth': ('curb', (2.5, 2.5), 0.9, 0, 'curb_n', None),
    'town_door': ('door_planks', (1.0, 2.2), 0.6, 0, 'door_planks_n', None),
    'town_window': ('#8aa0a8', None, 0.05, 0, None, 0.3),
    'town_fence': ('town_fence', (1.0, 1.0), 0.9, 0, 'town_fence_n', None),
    'town_fence_far': ('town_fence', (PANEL, FENCE_H), 0.9, 0, 'town_fence_far_n', None),
    'town_pavement': ('porch', (1.0, 1.0), 0.9, 0, 'porch_n', None),
    'town_ballast': ('town_ballast', (1.8, 1.8), 1.0, 0, 'town_ballast_n', None),
    'town_rail': ('#6b4a3a', None, 0.85, 0.0, None, None),
    'town_rail_top': ('#8d8078', None, 0.45, 0.35, None, None),
    'town_sleeper': ('curb', (2.6, 0.5), 0.9, 0, 'curb_n', None),
    'town_pole': ('curb', (1.0, 3.0), 0.85, 0, 'curb_n', None),
    'town_lamp': ('#f2e6c8', None, 0.4, 0, None, None),
    'town_sign': ('town_sign', 'fit', 0.5, 0.2, None, None),
    'town_barrier': ('town_barrier', (1.0, 1.0), 0.5, 0.3, None, None),
    'town_cabinet': ('#6f7478', None, 0.5, 0.5, None, None),
    'town_far': ('#cfc3a6', None, 0.9, 0, None, None),
    'town_shore': ('#2a3a40', None, 1.0, 0, None, None),
    'town_grass': ('grass', (2.5, 2.5), 1.0, 0, 'grass_n', None),
    'town_asphalt': ('asphalt', (2.1, 2.1), 0.95, 0, 'asphalt_n', None),
    'town_dirt': ('dirt', (3.0, 3.0), 1.0, 0, 'dirt_n', None),
    'town_curb': ('curb', (2.5, 2.5), 0.9, 0, 'curb_n', None),
    'town_wallpaper': ('wallpaper', (0.53, 0.53), 0.9, 0, 'wallpaper_n', None),
    'town_ceiling': ('paint', (2.0, 2.0), 0.95, 0, 'paint_n', None),
    'town_linoleum': ('linoleum', (1.0, 1.0), 0.5, 0, 'linoleum_n', None),
    'town_frame': ('#eeeeea', None, 0.5, 0, None, None),
    'treeline': ('treeline', 'fit', 0.9, 0, None, 'clip'),
    'pond_water': ('#3b5566', None, 0.1, 0, None, 0.8),
}
TINT = {
    'town_wall_wood': ('door_planks', '#7a6a52'),
    'town_door': ('door_planks', '#4a3326'),
    'town_pavement': ('porch', '#a9a8a3'),
    'town_sleeper': ('curb', '#8b8a84'),
    'town_ceiling': ('paint', ('#e9e7e1', '#f6f5f1')),
}
MATDEF.update(LAKE.MATDEF)
MATDEF.update(SANDS.MATDEF)
TINT.update(LAKE.TINT)
k16.MATDEF.update(MATDEF)
k16.TINT.update(TINT)
# the materials whose textures are those of a material of k16.glb: town_parts.glb carries 4 x 4 px stand-ins for
# them (the extra `k16_share` names the source; town.js copies the maps), not the photo textures a second time
SHARE = {'town_grass': 'k16_grass', 'town_asphalt': 'k16_asphalt', 'town_dirt': 'k16_dirt', 'town_curb': 'k16_curb',
         'town_plinth': 'k16_curb', 'town_sleeper': 'k16_curb', 'town_pole': 'k16_curb', 'town_pavement': 'k16_porch',
         'town_door': 'k16_door_planks', 'town_wall_wood': 'k16_door_planks', 'town_wallpaper': 'k16_wallpaper',
         'town_ceiling': 'k16_ceiling', 'town_linoleum': 'k16_linoleum', **LAKE.SHARE}
# the flat colours of the QA renders (the tiles have bare materials)
QA_COLOUR = {'town_grass': '#5c7a3a', 'town_asphalt': '#5a5a5c', 'town_dirt': '#8a7555', 'town_pavement': '#a9a8a3',
             'town_ballast': '#7d7467', 'town_curb': '#b8b6ae', 'town_roof_slate': '#6e6f70', 'town_roof_metal': '#7b7e80',
             'town_roof_felt': '#2b2926', 'town_wall_brick': '#a2654a', 'town_wall_silicate': '#d9d2b8', 'town_wall_plaster': '#cfc3a6',
             'town_wall_panel': '#b5b3ad', 'town_wall_wood': '#7a6a52', 'town_plinth': '#8e8c86', 'town_door': '#4a3326',
             'town_window': '#8aa0a8', 'town_rail': '#3d3a37', 'town_rail_top': '#9a9a96', 'pond_water': '#3b5566',
             'town_wallpaper': '#d8c9a8', 'town_ceiling': '#f0eee8', 'town_linoleum': '#8c6b4a', 'town_frame': '#eeeeea',
             'town_far': '#cfc3a6', 'town_fence_far': '#9c9a93', 'treeline': '#2f4a2a', 'town_shore': '#2a3a40', **LAKE.QA_COLOUR, **SANDS.QA_COLOUR}

STOREY = {'apartments': 2.8, 'house': 2.7, 'shed': 2.7, 'garage': 2.7, 'industrial': 4.0, 'public': 4.0, 'retail': 4.0, 'church': 4.0}
PITCH = {'apartments': 3.0, 'house': 2.8, 'industrial': 4.5, 'public': 4.5, 'retail': 4.5, 'church': 4.5}
WIN = {'apartments': (1.3, 1.4), 'house': (1.2, 1.3), 'industrial': (2.4, 1.8), 'public': (2.4, 1.8), 'retail': (2.4, 1.8), 'church': (2.4, 1.8)}
WALL_T = 0.3

# ---- the ground grid of the territory (game heights after `levels`)
GRID = None
F1 = None


def BL(x, y, z):
    """Game (x, height, z) -> Blender."""
    return (x, -z, y)


def gy(x, z):
    """The game height of the ground of the territory (bilinear on the 1 m grid; numpy or numbers)."""
    fx = np.clip((np.asarray(x, np.float64) - GJ['x0']), 0, GJ['nx'] - 1.000001)
    fz = np.clip((np.asarray(z, np.float64) - GJ['z0']), 0, GJ['nz'] - 1.000001)
    i, kk = np.floor(fx).astype(int), np.floor(fz).astype(int)
    tx, tz = fx - i, fz - kk
    g = GRID
    return SANDS.refine(x, z, (g[kk, i] * (1 - tx) + g[kk, i + 1] * tx) * (1 - tz) + (g[kk + 1, i] * (1 - tx) + g[kk + 1, i + 1] * tx) * tz)


def setup_heights():
    global GRID, F1
    S.levels(k, k16.K18, k16.K14, k16.WT, k16.K22)
    F1 = S.LEVELS['f1']
    raw = np.fromfile(os.path.join(TOWN_DIR, GJ['file']), '<i2').reshape(GJ['nz'], GJ['nx']).astype(np.float64)
    GRID = raw / 100.0 + GJ['base'] - F1
    # the spawn of house 16: the two grids must agree
    a, b = float(gy(24, -9)), S.height(24, -9)
    print(f'ground: town grid at (24, -9) {a:.3f}, site {b:.3f} (platform of house 16 at {S.STREET16})')


# ---- the roads on the relief (blender/roads.py): the profiles, the nodes, the fillets, the decks
RM = S.ROADS_MOD
ROADS = None


def in_site(X, Z):
    return (np.asarray(X) > SITE[0]) & (np.asarray(X) < SITE[2]) & (np.asarray(Z) > SITE[1]) & (np.asarray(Z) < SITE[3])


def site_crossings(pts):
    """[(s, x, z)] where the polyline crosses the border of the site rectangle."""
    x0, z0, x1, z1 = SITE
    sides = [((x0, z0), (x1, z0)), ((x1, z0), (x1, z1)), ((x1, z1), (x0, z1)), ((x0, z1), (x0, z0))]
    out = []
    s = 0.0
    for (ax, az), (bx, bz) in zip(pts, pts[1:]):
        ln = math.hypot(bx - ax, bz - az)
        for (cx, cz), (dx, dz) in sides:
            den = (bx - ax) * (dz - cz) - (bz - az) * (dx - cx)
            if abs(den) < 1e-12:
                continue
            t = ((cx - ax) * (dz - cz) - (cz - az) * (dx - cx)) / den
            u = ((cx - ax) * (bz - az) - (cz - az) * (bx - ax)) / den
            if 0 <= t <= 1 and 0 <= u <= 1:
                out.append((s + t * ln, ax + (bx - ax) * t, az + (bz - az) * t))
        s += ln
    return out


def setup_roads():
    """The road model of the territory: one Way per road and railway of town.json, the heights of the site mesh at
    the border of the site (fixed), the level crossings, the water rings (the ground under a deck stays)."""
    global ROADS
    # the side 'right' of a sidewalk in the sign of the cross product of the direction and the vector to the point
    rx, rz = right_of(1.0, 0.0)
    right = 1 if rz > 0 else -1
    ways, fixed = [], []
    for r in TOWN['roads']:
        walk = (right, -right) if r['sidewalk'] == 'both' else (right,) if r['sidewalk'] == 'right' else (-right,) if r['sidewalk'] == 'left' else ()
        w = RM.Way(r['pts'], r['width'], r['cls'], r['surface'], walk=walk, curb=r['curb'], ref=r, name=r.get('name') or str(r['id']))
        r['way'] = w
        ways.append(w)
        for s, x, z in site_crossings(w.pts):
            h = border_height(x, z)
            if h is not None:
                fixed.append((w, s, h))
    for r in TOWN['rails']:
        w = RM.Way(r['pts'], r['width'], 'rail' if r['kind'] == 'rail' else 'old', 'ballast' if r['kind'] == 'rail' else 'dirt', name=str(r['id']))
        r['way'] = w
        ways.append(w)
    rails_at = []
    for c in TOWN['crossings']:
        rw, rl = TOWN['roads'][c['road']]['way'], TOWN['rails'][c['rail']]['way']
        rails_at.append((rw, rw.project(c['x'], c['z'])[0], rl, rl.project(c['x'], c['z'])[0]))
    water = [ring for w in TOWN['water'] for ring in w['rings']]
    t0 = time.time()
    ROADS = RM.RoadModel(ways, terrain=gy, fixed=fixed, rails_at=rails_at, water=water, skip=in_site)
    print(f'roads: model of {len(ways)} ways, {len(fixed)} fixed border points, {len(rails_at)} crossings, '
          f'{len(ROADS.fillets)} fillets, {len(ROADS.decks)} decks in {time.time() - t0:.0f} s')


def hmod(x, z, decks=False):
    """The game height of the ground of the territory with the roads on it (numpy or numbers). Inside the site
    rectangle: the ground of the site mesh (the curbs and the poles of a town road that goes on into the site).
    With `decks` a point on the slab of a deck gets the top of the slab (the curbs, poles and signs of a bridge)."""
    X, Z = np.asarray(x, np.float64), np.asarray(z, np.float64)
    out = ROADS.height(X, Z, gy(X, Z), decks=decks)
    m = in_site(X, Z)
    if np.any(m):
        out = np.where(m, S.bilinear(S.H, X, Z), out)
    return float(out) if np.ndim(out) == 0 else out


# ---- the frame: left and right of a traveller in the real world (the game frame is a reflection of E, N)
FR = TOWN['frame']


def right_of(ux, uz):
    """The unit vector on the right hand of a traveller who moves along (ux, uz) in the game frame."""
    ex, ez = FR['ex'], FR['ez']
    vE, vN = ux * ex[0] + uz * ez[0], ux * ex[1] + uz * ez[1]
    rE, rN = vN, -vE
    return rE * ex[0] + rN * ex[1], rE * ez[0] + rN * ez[1]


# ---- 2D helpers

def offset_line(pts, d):
    """The polyline moved by d to the right of its direction (d < 0: left), mitred at the bends."""
    out = []
    n = len(pts)
    dirs = []
    for (ax, az), (bx, bz) in zip(pts, pts[1:]):
        ln = math.hypot(bx - ax, bz - az) or 1e-9
        dirs.append(((bx - ax) / ln, (bz - az) / ln))
    for i in range(n):
        d0 = dirs[max(0, i - 1)]
        d1 = dirs[min(n - 2, i)]
        rx0, rz0 = right_of(*d0)
        rx1, rz1 = right_of(*d1)
        mx, mz = rx0 + rx1, rz0 + rz1
        ml = math.hypot(mx, mz) or 1e-9
        mx, mz = mx / ml, mz / ml
        cosh = max(0.35, mx * rx1 + mz * rz1)
        out.append((pts[i][0] + mx * d / cosh, pts[i][1] + mz * d / cosh))
    return out


def clip_rect(ring, rect):
    """Sutherland-Hodgman: the polygon clipped to the rectangle (x0, z0, x1, z1)."""
    x0, z0, x1, z1 = rect
    out = list(ring)
    for side in range(4):
        if not out:
            return []
        inp, out = out, []
        if side == 0:
            keep, cross = (lambda p: p[0] >= x0), lambda a, b: (x0, a[1] + (b[1] - a[1]) * (x0 - a[0]) / (b[0] - a[0]))
        elif side == 1:
            keep, cross = (lambda p: p[0] <= x1), lambda a, b: (x1, a[1] + (b[1] - a[1]) * (x1 - a[0]) / (b[0] - a[0]))
        elif side == 2:
            keep, cross = (lambda p: p[1] >= z0), lambda a, b: (a[0] + (b[0] - a[0]) * (z0 - a[1]) / (b[1] - a[1]), z0)
        else:
            keep, cross = (lambda p: p[1] <= z1), lambda a, b: (a[0] + (b[0] - a[0]) * (z1 - a[1]) / (b[1] - a[1]), z1)
        for a, b in zip(inp, inp[1:] + inp[:1]):
            ka, kb = keep(a), keep(b)
            if ka:
                out.append(a)
                if not kb:
                    out.append(cross(a, b))
            elif kb:
                out.append(cross(a, b))
    return out


def clip_line(pts, rect, pad=0.0):
    """The parts of the polyline inside the rectangle (grown by pad): a list of polylines, with the distance s0 of
    the first point of each part from the start of the polyline."""
    x0, z0, x1, z1 = rect[0] - pad, rect[1] - pad, rect[2] + pad, rect[3] + pad
    ins = lambda p: x0 <= p[0] <= x1 and z0 <= p[1] <= z1
    out, cur, s = [], [], 0.0
    cur_s0 = 0.0
    for (ax, az), (bx, bz) in zip(pts, pts[1:]):
        seg = [(ax, az), (bx, bz)]
        ln = math.hypot(bx - ax, bz - az)
        # clip the segment by the Liang-Barsky parameters
        t0, t1 = 0.0, 1.0
        ok = True
        for p, q in ((-(bx - ax), ax - x0), (bx - ax, x1 - ax), (-(bz - az), az - z0), (bz - az, z1 - az)):
            if p == 0:
                if q < 0:
                    ok = False
                    break
                continue
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
        if ok and t0 <= t1:
            pa = (ax + (bx - ax) * t0, az + (bz - az) * t0)
            pb = (ax + (bx - ax) * t1, az + (bz - az) * t1)
            if not cur or (t0 > 0 and cur[-1] != pa):
                if cur:
                    out.append((cur_s0, cur))
                cur, cur_s0 = [pa], s + ln * t0
            cur.append(pb)
            if t1 < 1:
                out.append((cur_s0, cur))
                cur = []
        else:
            if cur:
                out.append((cur_s0, cur))
                cur = []
        s += ln
    if cur:
        out.append((cur_s0, cur))
    return [(s0, [p for i, p in enumerate(ps) if i == 0 or p != ps[i - 1]]) for s0, ps in out if len(ps) >= 2]


def resample(pts, step, start=0.0):
    """Points along the polyline every `step` metres from `start`, with their direction."""
    out = []
    s_next, s = start, 0.0
    for (ax, az), (bx, bz) in zip(pts, pts[1:]):
        ln = math.hypot(bx - ax, bz - az)
        if ln < 1e-6:
            continue
        ux, uz = (bx - ax) / ln, (bz - az) / ln
        while s_next <= s + ln:
            t = s_next - s
            out.append((ax + ux * t, az + uz * t, ux, uz))
            s_next += step
        s += ln
    return out


def np_ring_dist(ring, px, pz):
    best = np.full(px.shape, np.inf)
    for (ax, az), (bx, bz) in zip(ring, ring[1:] + ring[:1]):
        dx, dz = bx - ax, bz - az
        l2 = dx * dx + dz * dz or 1e-12
        t = np.clip(((px - ax) * dx + (pz - az) * dz) / l2, 0, 1)
        best = np.minimum(best, np.hypot(px - ax - t * dx, pz - az - t * dz))
    return best


def np_line_dist(pts, px, pz):
    best = np.full(px.shape, np.inf)
    for (ax, az), (bx, bz) in zip(pts, pts[1:]):
        dx, dz = bx - ax, bz - az
        l2 = dx * dx + dz * dz or 1e-12
        t = np.clip(((px - ax) * dx + (pz - az) * dz) / l2, 0, 1)
        best = np.minimum(best, np.hypot(px - ax - t * dx, pz - az - t * dz))
    return best


def h01(*parts):
    return zlib.crc32(':'.join(str(p) for p in parts).encode()) / 2 ** 32


# ---- indexes of the features

class Features:
    def __init__(self):
        self.roads = GridIndex(256)
        self.rails = GridIndex(256)
        self.water = GridIndex(256)
        self.streams = GridIndex(256)
        self.forest = GridIndex(256)
        self.scrub = GridIndex(256)
        self.rows = GridIndex(256)
        self.blds = GridIndex(128)
        for r in TOWN['roads']:
            r['pts'] = [tuple(p) for p in r['pts']]
            self.roads.add(r, bbox(r['pts']))
        for r in TOWN['rails']:
            r['pts'] = [tuple(p) for p in r['pts']]
            self.rails.add(r, bbox(r['pts']))
        for w in TOWN['water']:
            w['rings'] = [ccw([tuple(p) for p in ring]) for ring in w['rings']]
            for ring in w['rings']:
                self.water.add((w, ring), bbox(ring))
        for s in TOWN['streams']:
            s['pts'] = [tuple(p) for p in s['pts']]
            self.streams.add(s, bbox(s['pts']))
        for f in TOWN['forest']:
            for ring in f['rings']:
                ring = ccw([tuple(p) for p in ring])
                self.forest.add(ring, bbox(ring))
        for f in TOWN['scrub']:
            for ring in f['rings']:
                ring = ccw([tuple(p) for p in ring])
                self.scrub.add(ring, bbox(ring))
        for r in TOWN['tree_rows']:
            r['pts'] = [tuple(p) for p in r['pts']]
            self.rows.add(r, bbox(r['pts']))
        for b in TOWN['buildings']:
            b['pts'] = ccw([tuple(p) for p in b['pts']])
            b['c'] = centroid(b['pts'])
            self.blds.add(b, bbox(b['pts']))
        # the ground of each building: the median of the corrected ground at its outline (game height)
        counts = [len(b['pts']) for b in TOWN['buildings']]
        xs = np.array([p[0] for b in TOWN['buildings'] for p in b['pts']])
        zs = np.array([p[1] for b in TOWN['buildings'] for p in b['pts']])
        hs = np.empty(len(xs))
        for a in range(0, len(xs), 20000):
            hs[a:a + 20000] = hmod(xs[a:a + 20000], zs[a:a + 20000])
        pos = 0
        for b, n_ in zip(TOWN['buildings'], counts):
            b['yg'] = float(np.median(hs[pos:pos + n_]))
            pos += n_
        self.trees_osm = GridIndex(256)
        for p in TOWN['trees_osm']:
            self.trees_osm.add(tuple(p), (p[0], p[1], p[0], p[1]))
        self.crossings = TOWN['crossings']

    def near(self, idx, rect, pad):
        return idx.near(rect[0] - pad, rect[1] - pad, rect[2] + pad, rect[3] + pad)


FEAT = None


def water_levels():
    """The level of each water body (written back into town.json): the median of the ground along its outer ring
    minus 0.25 m; the Daugava (a ring over 100 000 m²) the 20th percentile of its ring heights minus 0.25."""
    from geo import signed_area
    gx0, gz0 = GJ['x0'], GJ['z0']
    gx1, gz1 = gx0 + GJ['nx'] - 1, gz0 + GJ['nz'] - 1
    for w in TOWN['water']:
        if w.get('fixed'):          # the lake: the level of the scan (build_lake.py)
            continue
        ring = max(w['rings'], key=lambda r: abs(signed_area(r)))
        # only the vertices on the ground grid: the ring of the Daugava goes 40 km beyond it
        pts = [p for p in ring if gx0 <= p[0] <= gx1 and gz0 <= p[1] <= gz1] or ring
        hs = gy(np.array([p[0] for p in pts]), np.array([p[1] for p in pts]))
        big = abs(signed_area(ring)) > 1e5
        # the river: its ring runs over the low floodplain in places, so a low percentile of the bank heights
        w['level'] = round(float(np.percentile(hs, 5) - 0.3 if big else np.median(hs) - 0.25), 2)


# ---- the border of the site mesh (build_site.py `ground`): the 4 sides of GROUND split where a site polygon
# crosses them, heights of the site there, straight in between (the CDT of the site has no other vertices there)

def site_border():
    x0, z0, x1, z1 = SITE
    sides = [((x0, z0), (x1, z0)), ((x1, z0), (x1, z1)), ((x1, z1), (x0, z1)), ((x0, z1), (x0, z0))]
    polys = S.roads(k16.K18, k16.K14) + S.tracks(k16.WT, k16.K22) + k.POND.paths(k) + [k.POND.mud_poly(k)] + k.PARK.floor()
    out = []
    for (ax, az), (bx, bz) in sides:
        L = math.hypot(bx - ax, bz - az)
        ux, uz = (bx - ax) / L, (bz - az) / L
        ts = {0.0, L}
        for poly in polys:
            for (cx, cz), (dx, dz) in zip(poly, poly[1:] + poly[:1]):
                # the intersection of segment c-d with the side a-b
                den = (dx - cx) * uz - (dz - cz) * ux
                for (px, pz) in ((cx, cz), (dx, dz)):
                    t = (px - ax) * ux + (pz - az) * uz
                    if abs((px - ax) * uz - (pz - az) * ux) < 1e-6 and 0 <= t <= L:
                        ts.add(t)
                if abs(den) < 1e-12:
                    continue
                s = ((ax - cx) * uz - (az - cz) * ux) / den
                if 0 < s < 1:
                    px, pz = cx + (dx - cx) * s, cz + (dz - cz) * s
                    t = (px - ax) * ux + (pz - az) * uz
                    if 0 < t < L:
                        ts.add(t)
        prof = [(t, S.height(ax + ux * t, az + uz * t)) for t in sorted(ts)]
        out.append(((ax, az), (ux, uz), L, prof))
    return out


BORDER = None


def border_height(x, z):
    """The height of the site mesh at a point on the border of the site rectangle, or None."""
    for (ax, az), (ux, uz), L, prof in BORDER:
        if abs((x - ax) * uz - (z - az) * ux) < 1e-6:
            t = (x - ax) * ux + (z - az) * uz
            if -1e-6 <= t <= L + 1e-6:
                for (t0, h0), (t1, h1) in zip(prof, prof[1:]):
                    if t0 - 1e-9 <= t <= t1 + 1e-9:
                        f = 0 if t1 == t0 else (t - t0) / (t1 - t0)
                        return h0 + (h1 - h0) * f
    return None


# ---- geometry with per-vertex ids

class TGeo(k16.Geo):
    """A Geo with a per-vertex feature id (bid) and a second id (window index), exported as _FEATURE_ID_0/1."""

    def __init__(self):
        super().__init__()
        self.A0, self.A1 = [], []
        self.UV1, self.UV2 = None, None

    def poly(self, pts, mat, nh=None, uv=None, ln=None, a0=0.0, a1=0.0, uv1=None, uv2=None):
        n0 = len(self.V)
        super().poly(pts, mat, nh, uv, ln)
        n = len(self.V) - n0
        self.A0.extend([a0] * n)
        self.A1.extend([a1] * n)
        if uv1 is not None:
            if self.UV1 is None:
                self.UV1, self.UV2 = [(0.0, 0.0)] * n0, [(0.0, 0.0)] * n0
            if len(self.V) - n0 == len(uv1) and self.V[n0:] != list(pts):
                uv1, uv2 = uv1[::-1], uv2[::-1]
            self.UV1.extend(uv1)
            self.UV2.extend(uv2)
        elif self.UV1 is not None:
            self.UV1.extend([(0.0, 0.0)] * n)
            self.UV2.extend([(0.0, 0.0)] * n)


def make_object(name, g, coll, mats, props=None):
    ob = k16.make_object(name, g, coll, mats, (0, 0, 0), props)
    if ob is None:
        return None
    me = ob.data
    if isinstance(g, TGeo):
        if any(v != 0.0 for v in g.A0):
            a = me.attributes.new('_FEATURE_ID_0', 'FLOAT', 'POINT')
            a.data.foreach_set('value', np.asarray(g.A0, np.float32))
        if any(v != 0.0 for v in g.A1):
            a = me.attributes.new('_FEATURE_ID_1', 'FLOAT', 'POINT')
            a.data.foreach_set('value', np.asarray(g.A1, np.float32))
        if g.UV1 is not None:
            for nm, data in (('UV1', g.UV1), ('UV2', g.UV2)):
                layer = me.uv_layers.new(name=nm)
                layer.data.foreach_set('uv', np.array(data, np.float32).ravel())
    return ob


def bare_materials(names):
    mats = {}
    for name in names:
        m = bpy.data.materials.get('k16_' + name) or bpy.data.materials.new('k16_' + name)
        c = QA_COLOUR.get(name)
        if c:
            m.use_nodes = True
            bsdf = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
            bsdf.inputs['Base Color'].default_value = (*k16.srgb_to_linear(k16.rgb(c)), 1.0)
            m.diffuse_color = (*k16.srgb_to_linear(k16.rgb(c)), 1.0)
        mats[name] = m
    return mats


def quad(g, a, b, c, d, mat, nh, **kw):
    g.poly([BL(*a), BL(*b), BL(*c), BL(*d)], mat, BL(nh[0], nh[1], nh[2]) if nh else None, **kw)


def fquad(g, a, b, c, d, mat, nh, s0, s1, y0, y1, **kw):
    """A facade quad with its texture along the facade (s = metres along, y = height): no stretch on a turned wall."""
    tile = k16.MATDEF[mat][1]
    su, sv = tile[:2] if isinstance(tile, tuple) else (1.0, 1.0)
    uv = [(s0 / su, y0 / sv), (s1 / su, y0 / sv), (s1 / su, y1 / sv), (s0 / su, y1 / sv)]
    g.poly([BL(*a), BL(*b), BL(*c), BL(*d)], mat, BL(nh[0], nh[1], nh[2]) if nh else None, uv=uv, **kw)


# ============================================================================= tiles

def tile_rect(i, j):
    return (TX0 + TILE * i, TZ0 + TILE * j, TX0 + TILE * (i + 1), TZ0 + TILE * (j + 1))


def road_polys(roads, rect):
    """(asphalt, pavement, dirt, sidewalk) polygons of the roads near the tile, in game coordinates."""
    asphalt, pave, dirt, walk = [], [], [], []
    for r in roads:
        for s0, part in clip_line(r['pts'], rect, 24):
            polys = S.strip(part, r['width'])
            (asphalt if r['surface'] == 'asphalt' else pave if r['surface'] == 'pavement' else dirt).extend(polys)
            if r['sidewalk']:
                off = r['width'] / 2 + 0.75
                for side in ((1, -1) if r['sidewalk'] == 'both' else (1,) if r['sidewalk'] == 'right' else (-1,)):
                    walk.extend(S.strip(offset_line(part, side * off), 1.5))
    return asphalt, pave, dirt, walk


NAMES = ['town_asphalt', 'town_pavement', 'town_ballast', 'town_dirt', 'town_grass', 'lake_sand', 'lake_soil', 'lake_bed', 'lake_gravel',
         'sands_sand', 'sands_turf', 'sands_cliff', 'sands_road']


def build_ground(i, j, rect, geo, extras, ctx):
    """The ground of the tile: a CDT over the tile (the site rectangle is a hole) with the strips of the roads, the
    sidewalks, the rails, the streams and the water rings as constraints; the material by the face centroid."""
    x0, z0, x1, z1 = rect
    pad = 2.0
    bl_ = lambda poly: [(x, -z) for x, z in poly]
    grown = (x0 - pad, z0 - pad, x1 + pad, z1 + pad)
    roads = FEAT.near(FEAT.roads, rect, 24)
    rails = [r for r in FEAT.near(FEAT.rails, rect, 24)]
    asphalt, pave, dirt, walk = road_polys(roads, rect)
    ballast, oldrail = [], []
    for r in rails:
        for s0, part in clip_line(r['pts'], rect, 24):
            (ballast if r['kind'] == 'rail' else oldrail).extend(S.strip(part, r['width']))
    for s in FEAT.near(FEAT.streams, rect, 24):
        for s0, part in clip_line(s['pts'], rect, 24):
            dirt.extend(S.strip(part, s['width']))
    discs = []
    for c in FEAT.crossings:
        if x0 - 20 <= c['x'] <= x1 + 20 and z0 - 20 <= c['z'] <= z1 + 20 and not c['foot']:
            r = TOWN['roads'][c['road']]['width'] / 2 + 2
            discs.append([(c['x'] + r * math.cos(t * math.pi / 8), c['z'] + r * math.sin(t * math.pi / 8)) for t in range(16)])
    water = [(w, ring) for w, ring in FEAT.near(FEAT.water, rect, 4)]
    lake = [([bl_(clip_rect(p, grown)) for p in polys], mat) for polys, mat in LAKE.classes(rect) + SANDS.classes(rect)]
    site_hole = S.rect(*SITE) if not (SITE[2] < x0 or SITE[0] > x1 or SITE[3] < z0 or SITE[1] > z1) else None
    # the fillets of the junction mouths (roads.py), by their surface
    fillets = [f for f in ROADS.fillets if x0 - 24 <= f['node'][0] <= x1 + 24 and z0 - 24 <= f['node'][1] <= z1 + 24]
    fil = {'asphalt': [], 'pavement': [], 'dirt': []}
    for f in fillets:
        fil.get(f['surface'], fil['dirt']).append(f['poly'])
    if x0 < 110 and x1 > 30 and z0 < -240 and z1 > -350:
        asphalt = asphalt + [KV.COURT] + [q for pts, w in KV.TOWN_PATHS for q in S.strip(pts, w)]
    ctx['fillets'] = fillets
    ctx['decks'] = [d for d in ROADS.decks if any(x0 - 24 <= x <= x1 + 24 and z0 - 24 <= z <= z1 + 24 for x, z in d['axis'])]
    deck_polys = [ROADS.deck_poly(d) for d in ctx['decks']]
    ctx['asphalt'], ctx['pave'], ctx['ballast'], ctx['dirt'], ctx['walk'] = asphalt + fil['asphalt'], pave + fil['pavement'], ballast, dirt + oldrail + fil['dirt'], walk

    # the constraints, clipped to the grown tile, in Blender 2D (x, -z)
    bl = lambda poly: [(x, -z) for x, z in poly]
    loops = [bl(S.rect(*grown)), bl(S.rect(*rect))]
    if site_hole:
        loops.append(bl(clip_rect(site_hole, grown)))
    classes = []       # (polygons in Blender 2D, class) in the order of priority
    for polys, cls in ((asphalt + discs + fil['asphalt'], 'asphalt'), (pave + walk + fil['pavement'], 'pavement'), (ballast, 'ballast'), (dirt + oldrail + fil['dirt'], 'dirt')):
        cl = [bl(clip_rect(p, grown)) for p in polys]
        cl = [p for p in cl if len(p) >= 3]
        classes.append((cl, cls))
        loops += cl
    kv_holes = [bl(c) for c in (clip_rect(p, grown) for p in KV.holes()) if len(c) >= 3]      # open under the floors of the quarter
    loops += kv_holes
    for polys, _ in lake:
        loops += [p for p in polys if len(p) >= 3]
    wrings = []
    for w, ring in water:
        c = clip_rect(ring, grown)
        if len(c) >= 3:
            c = simplify(c, 0.05)
            wrings.append((w, bl(c)))
            loops.append(bl(c))
    verts, faces = [], []
    for poly in loops:
        pts = [Vector(p) for p in poly]
        if len(pts) < 3:
            continue
        if sum(a.x * b.y - b.x * a.y for a, b in zip(pts, pts[1:] + pts[:1])) < 0:
            pts.reverse()
        faces.append(list(range(len(verts), len(verts) + len(pts))))
        verts += pts
    # the free vertices: 2 m nodes (integer multiples of 2), 1 m nodes within the blend band of a road or a railway
    xs = np.arange(x0, x1 + 0.5, 1.0)
    zs = np.arange(z0, z1 + 0.5, 1.0)
    X, Z = np.meshgrid(xs, zs)
    keep = (np.rint(X).astype(int) % 2 == 0) & (np.rint(Z).astype(int) % 2 == 0)
    for r in roads + FEAT.near(FEAT.rails, rect, 10):
        w = r['way']
        for s0, part in clip_line(r['pts'], rect, 12):
            keep |= np_line_dist(part, X, Z) < w.reach()
    if lake:
        keep |= LAKE.fine(X, Z) | SANDS.fine(X, Z)
    if site_hole:
        keep &= ~((X > SITE[0]) & (X < SITE[2]) & (Z > SITE[1]) & (Z < SITE[3]))
    for x, z in zip(X[keep], Z[keep]):
        verts.append(Vector((float(x), -float(z))))
    verts += [Vector((x, -z)) for x, z in SANDS.nodes(rect)]
    # the vertices of the site border inside the tile (the seam with the site mesh)
    if site_hole:
        for (ax, az), (ux, uz), L, prof in BORDER:
            for t, h in prof:
                px, pz = ax + ux * t, az + uz * t
                if x0 - 1e-6 <= px <= x1 + 1e-6 and z0 - 1e-6 <= pz <= z1 + 1e-6:
                    verts.append(Vector((px, -pz)))
    out_verts, _, out_faces, *_ = delaunay_2d_cdt(verts, [], faces, 1, 1e-5)
    V = np.array([(v.x, v.y) for v in out_verts])
    if not len(out_faces):
        return
    gx, gz = V[:, 0], -V[:, 1]
    Hv = hmod(gx, gz)
    if site_hole:
        on = (np.abs(gx - SITE[0]) < 1e-5) | (np.abs(gx - SITE[2]) < 1e-5) | (np.abs(gz - SITE[1]) < 1e-5) | (np.abs(gz - SITE[3]) < 1e-5)
        on &= (gx >= SITE[0] - 1e-5) & (gx <= SITE[2] + 1e-5) & (gz >= SITE[1] - 1e-5) & (gz <= SITE[3] + 1e-5)
        for vi in np.nonzero(on)[0]:
            h = border_height(float(gx[vi]), float(gz[vi]))
            if h is not None:
                Hv[vi] = h
    cx = np.array([V[f, 0].mean() for f in out_faces])
    cy = np.array([V[f, 1].mean() for f in out_faces])
    inside_tile = (cx > x0) & (cx < x1) & (-cy > z0) & (-cy < z1)
    if site_hole:
        inside_tile &= ~((cx > SITE[0]) & (cx < SITE[2]) & (-cy > SITE[1]) & (-cy < SITE[3]))
    if kv_holes:
        inside_tile &= ~S._in_any(kv_holes, cx, cy)
    cls = np.full(len(out_faces), 4, int)        # 0 asphalt, 1 pavement, 2 ballast, 3 dirt, 4 grass
    for ci, (polys, _) in reversed(list(enumerate(classes))):
        if polys:
            cls[S._in_any(polys, cx, cy)] = ci
    for polys, mat in lake:
        m = S._in_any([p for p in polys if len(p) >= 3], cx, cy) if any(len(p) >= 3 for p in polys) else np.zeros(len(cls), bool)
        cls[m & (cls == 4)] = NAMES.index(mat)
    if lake:                        # the streets of the village: light gravel
        cls[(cls == 3) & (cx > LAKE.BOX[0]) & (cx < LAKE.BOX[2]) & (-cy > LAKE.BOX[1]) & (-cy < LAKE.BOX[3])] = NAMES.index('lake_gravel')
    in_water = np.zeros(len(out_faces), bool)
    in_lake = np.zeros(len(out_faces), bool)
    wlevel = np.zeros(len(out_faces))
    for w, ring in wrings:
        m = S._inside(ring, cx, cy)
        if LAKE.is_lake(w):         # its bed is in the ground grid
            in_lake |= m
            continue
        in_water |= m
        wlevel[m] = w['level']
    cls[in_water] = 4
    cls[in_lake] = NAMES.index('lake_bed')
    if in_lake.any():               # the sand goes on under the water and up to it
        cls[(in_lake | ((cls == 4) & (LAKE.shore(0, cx, -cy)[0] < 5))) & LAKE.sandy(cx, -cy)] = NAMES.index('lake_sand')
    SANDS.finish(cls, V, Hv, out_faces, cx, cy, NAMES)
    # vertices whose faces are all water faces go down to level - 0.5
    deep = np.ones(len(V), bool)
    lowest = np.full(len(V), np.inf)
    for fi in np.nonzero(inside_tile)[0]:
        f = out_faces[fi]
        if in_water[fi]:
            lowest[list(f)] = np.minimum(lowest[list(f)], wlevel[fi] - 0.5)
        else:
            deep[list(f)] = False
    sel = deep & np.isfinite(lowest)
    Hv[sel] = np.minimum(Hv[sel], lowest[sel])
    # the vertex colour: distance to the nearest border between two surface classes
    edge = {}
    group = [NAMES.index('sands_sand') if n.startswith('sands_') else c for c, n in enumerate(NAMES)]      # sand, heath and scarp: no verge between them
    for fi in np.nonzero(inside_tile)[0]:
        f = list(out_faces[fi])
        for a, b in zip(f, f[1:] + f[:1]):
            edge.setdefault((min(a, b), max(a, b)), set()).add(group[cls[fi]])
    samples = []
    for (a, b), s_ in edge.items():
        if len(s_) > 1:
            n = max(1, int(math.ceil(math.hypot(*(V[b] - V[a])) / 0.25)))
            samples.extend(V[a] + (V[b] - V[a]) * (t / n) for t in range(n + 1))
    dist = np.full(len(V), 2.0)
    if samples:
        tree = KDTree(len(samples))
        for n_, p in enumerate(samples):
            tree.insert((p[0], p[1], 0.0), n_)
        tree.balance()
        for vi in range(len(V)):
            dist[vi] = tree.find((V[vi, 0], V[vi, 1], 0.0))[2]
    dist = SANDS.verge(dist, gx, gz)
    mown = LAKE.lots(gx, gz) if lake else None        # the blue of the vertex colour: grass.js
    g = TGeo()
    g.smooth = True
    g.C = []
    index = {}
    for fi in np.nonzero(inside_tile)[0]:
        f = list(out_faces[fi])
        if (V[f[1], 0] - V[f[0], 0]) * (V[f[2], 1] - V[f[0], 1]) - (V[f[2], 0] - V[f[0], 0]) * (V[f[1], 1] - V[f[0], 1]) < 0:
            f.reverse()
        mat = NAMES[cls[fi]]
        pts = [(V[q, 0], V[q, 1], Hv[q]) for q in f]
        for q, p in zip(f, pts):
            if q not in index:
                index[q] = len(g.V)
                g.V.append(p)
                c = min(dist[q] / 2.0, 1.0)
                g.C.append((c, c, 0.0 if mown[q] else c) if lake else c)
                g.A0.append(0.0)
                g.A1.append(0.0)
        g.F.append(tuple(index[q] for q in f))
        g.UV.extend(SANDS.scarp_uv(pts) if mat == 'sands_cliff' else k16.auto_uv(pts, (0, 0, 1), mat))
        g.M.append(mat)
    geo[f'solid__W_{i}_{j}_ground'] = g
    ctx['classes'] = {NAMES[c][5:]: int(((cls == c) & inside_tile).sum()) for c in range(len(NAMES))}
    # water: the ring polygons at their level, clipped to the tile; the shore wall in the collision object
    for w, ring in water:
        if LAKE.is_lake(w):
            LAKE.water(geo, i, j, rect, w)
            LAKE.wall(geo, i, j, rect, w)
            extras['water'].append(dict(id=w['id'], level=w['level'], name=w.get('name')))
            continue
        c = clip_rect(ring, rect)
        if len(c) < 3:
            continue
        wg = geo.setdefault(f'water__W_{i}_{j}', TGeo())
        pts = [Vector((x, -z)) for x, z in c]
        if sum(a.x * b.y - b.x * a.y for a, b in zip(pts, pts[1:] + pts[:1])) < 0:
            pts.reverse()
        inner = []
        for x in np.arange(math.ceil(min(p[0] for p in c) / 8) * 8, max(p[0] for p in c), 8.0):
            for z in np.arange(math.ceil(min(p[1] for p in c) / 8) * 8, max(p[1] for p in c), 8.0):
                if inside(c, x, z) and ring_dist(c, x, z) > 1.0:
                    inner.append(Vector((x, -z)))
        wv, _, wf, *_ = delaunay_2d_cdt(pts + inner, [], [list(range(len(pts)))], 1, 1e-5)
        WV = [(v.x, v.y, w['level']) for v in wv]
        for f in wf:
            f = list(f)
            if (WV[f[1]][0] - WV[f[0]][0]) * (WV[f[2]][1] - WV[f[0]][1]) - (WV[f[2]][0] - WV[f[0]][0]) * (WV[f[1]][1] - WV[f[0]][1]) < 0:
                f.reverse()
            wg.poly([WV[q] for q in f], 'pond_water', (0, 0, 1))
        extras['water'].append(dict(id=w['id'], level=w['level'], name=w.get('name')))
        col = geo.setdefault(f'col__W_{i}_{j}', TGeo())
        for s0, part in clip_line(ring + ring[:1], rect, 0.0):
            # pieces of 2 m or less: the test of the midpoint against a deck holds for each piece
            pieces = []
            for (ax, az), (bx, bz) in zip(part, part[1:]):
                n_ = max(1, int(math.ceil(math.hypot(bx - ax, bz - az) / 2.0)))
                pieces += [((ax + (bx - ax) * q / n_, az + (bz - az) * q / n_), (ax + (bx - ax) * (q + 1) / n_, az + (bz - az) * (q + 1) / n_)) for q in range(n_)]
            for (ax, az), (bx, bz) in pieces:
                nh = (bz - az, 0, -(bx - ax))
                # from under the ground of the shore (the floodplain can lie below the level) to 3 m over the water
                ya, yb = min(w['level'] - 1, float(gy(ax, az)) - 1.5), min(w['level'] - 1, float(gy(bx, bz)) - 1.5)
                top = w['level'] + 3
                # under a deck the wall stops 0.3 m below the slab (the road goes over the water)
                mx, mz = (ax + bx) / 2, (az + bz) / 2
                for dk, poly in zip(ctx['decks'], deck_polys):
                    if inside(poly, mx, mz):
                        dw = dk['way']
                        top = min(top, float(dw.at(dw.project(mx, mz)[0])) + RM.DECK_TOP - RM.DECK_THICK - 0.3)
                if top < w['level'] - 1:
                    continue
                quad(col, (ax, ya, az), (bx, yb, bz), (bx, top, bz), (ax, top, az), 'town_shore', nh)
    return


def build_decks(i, j, rect, geo):
    """The decks of the roads over water (roads.py `decks`): a concrete slab (the width of the deck, top 0.05 m over
    the profile, 0.6 m thick) with a parapet of 0.25 x 1.0 m on each edge, in parts of 2 m along the axis."""
    g = TGeo()
    x0, z0, x1, z1 = rect
    for dk in ROADS.decks:
        axis = dk['axis']
        hw = dk['half']
        for q in range(len(axis) - 1):
            (ax, az), (bx, bz) = axis[q], axis[q + 1]
            mx, mz = (ax + bx) / 2, (az + bz) / 2
            if not (x0 <= mx < x1 and z0 <= mz < z1):
                continue
            ha, hb = dk['h'][q] + RM.DECK_TOP, dk['h'][q + 1] + RM.DECK_TOP
            # the directions at the two ends (the mean of the neighbouring parts: the parts meet without a gap)
            def side(qq):
                a_, b_ = axis[max(0, qq - 1)], axis[min(len(axis) - 1, qq + 1)]
                ux, uz = b_[0] - a_[0], b_[1] - a_[1]
                ln = math.hypot(ux, uz) or 1.0
                return -uz / ln, ux / ln
            na, nb = side(q), side(q + 1)
            def box(o0, o1, y0, y1):
                c = [BL(ax + na[0] * o1, ha + y0, az + na[1] * o1), BL(bx + nb[0] * o1, hb + y0, bz + nb[1] * o1),
                     BL(bx + nb[0] * o0, hb + y0, bz + nb[1] * o0), BL(ax + na[0] * o0, ha + y0, az + na[1] * o0),
                     BL(ax + na[0] * o1, ha + y1, az + na[1] * o1), BL(bx + nb[0] * o1, hb + y1, bz + nb[1] * o1),
                     BL(bx + nb[0] * o0, hb + y1, bz + nb[1] * o0), BL(ax + na[0] * o0, ha + y1, az + na[1] * o0)]
                k16.hexa(g, c, lambda key, fc, nh: 'town_curb')
            box(-hw, hw, -RM.DECK_THICK, 0.0)            # the slab
            box(hw - 0.25, hw, 0.0, 1.0)                 # the parapets
            box(-hw, -hw + 0.25, 0.0, 1.0)
    if g.F:
        geo[f'solid__W_{i}_{j}_decks'] = g


def build_curbs(i, j, rect, geo, ctx):
    """Curbs along the roads with a curb: 0.15 m wide, 0.12 m above the road, in parts of 2 m on the ground; a part
    whose middle is inside another road or a rail strip is left out (junctions and crossings stay open)."""
    roads = FEAT.near(FEAT.roads, rect, 8)
    others = ctx['asphalt'] + ctx['pave'] + ctx['ballast'] + ctx['dirt'] + [grow(f['poly'], 0.3) for f in ctx['fillets']]
    decks = [ROADS.deck_poly(d) for d in ctx['decks']]        # on a deck the curb stays (the stream strip is in `dirt`)
    g = TGeo()
    x0, z0, x1, z1 = rect

    parts = []

    def curb_part(ax, az, bx, bz, ux, uz):
        parts.append((ax, az, bx, bz, ux, uz))

    # the curbs along the arcs of the fillets between two roads with curbs
    for f in ctx['fillets']:
        if not f['curb']:
            continue
        (ox, oz), R, t0, t1 = f['arc']
        pts = [(ox + R * math.cos(t0 + (t1 - t0) * q / 8), oz + R * math.sin(t0 + (t1 - t0) * q / 8)) for q in range(9)]
        for (ax, az), (bx, bz) in zip(pts, pts[1:]):
            mx, mz = (ax + bx) / 2, (az + bz) / 2
            if not (x0 <= mx < x1 and z0 <= mz < z1):
                continue
            ln = math.hypot(bx - ax, bz - az) or 1.0
            curb_part(ax, az, bx, bz, (bx - ax) / ln, (bz - az) / ln)
    for r in roads:
        if not r['curb']:
            continue
        own = S.strip(r['pts'], r['width'])
        other = [p for p in others if p not in own]
        for side in (1, -1):
            for s0, part in clip_line(r['pts'], rect, 1.0):
                line = offset_line(part, side * (r['width'] / 2 + 0.075))
                for (ax, az, ux, uz), (bx, bz, _, _) in zip(resample(line, 2.0), resample(line, 2.0)[1:]):
                    mx, mz = (ax + bx) / 2, (az + bz) / 2
                    if not (x0 <= mx < x1 and z0 <= mz < z1):
                        continue
                    pm = np.array([mx]), np.array([mz])
                    if other and S._in_any(other, *pm)[0] and not any(inside(p, mx, mz) for p in decks):
                        continue
                    curb_part(ax, az, bx, bz, ux, uz)
    if parts:
        # the heights of all part ends in one call of the road model
        hs = hmod(np.array([v for p_ in parts for v in (p_[0], p_[2])]), np.array([v for p_ in parts for v in (p_[1], p_[3])]), decks=True)
        for n_, (ax, az, bx, bz, ux, uz) in enumerate(parts):
            rx, rz = right_of(ux, uz)
            ha, hb = float(hs[2 * n_]), float(hs[2 * n_ + 1])
            w = 0.075
            c = [BL(ax + rx * w, ha - 0.05, az + rz * w), BL(bx + rx * w, hb - 0.05, bz + rz * w),
                 BL(bx - rx * w, hb - 0.05, bz - rz * w), BL(ax - rx * w, ha - 0.05, az - rz * w),
                 BL(ax + rx * w, ha + 0.12, az + rz * w), BL(bx + rx * w, hb + 0.12, bz + rz * w),
                 BL(bx - rx * w, hb + 0.12, bz - rz * w), BL(ax - rx * w, ha + 0.12, az - rz * w)]
            k16.hexa(g, c, lambda key, fc, nh: None if key == '-z' else 'town_curb')
    if g.F:
        geo[f'solid__W_{i}_{j}_curbs'] = g


def build_rails(i, j, rect, geo, extras):
    """Two rails at the gauge of 1.52 m on each railway: boxes of 0.072 x 0.15 m that follow the ground every 2 m.
    The sleepers are instances (the worker makes them from `rails` of the extras)."""
    g = TGeo()
    x0, z0, x1, z1 = rect
    for r in FEAT.near(FEAT.rails, rect, 4):
        if r['kind'] != 'rail':
            continue
        for s0, part in clip_line(r['pts'], rect, 0.0):
            extras['rails'].append(dict(pts=[[round(x, 2), round(z, 2)] for x, z in part], s0=round(s0, 2), width=r['width']))
            samples = resample(part, 2.0)
            hs = hmod(np.array([q[0] for q in samples]), np.array([q[1] for q in samples]), decks=True) + 0.08 if samples else []
            for n_, ((ax, az, ux, uz), (bx, bz, vx, vz)) in enumerate(zip(samples, samples[1:])):
                ha, hb = float(hs[n_]), float(hs[n_ + 1])
                for side in (-0.76, 0.76):
                    rx, rz = -uz, ux
                    w = 0.036
                    o = lambda px, pz, s: (px + rx * s, pz + rz * s)
                    a0, a1 = o(ax, az, side - w), o(ax, az, side + w)
                    b0, b1 = o(bx, bz, side - w), o(bx, bz, side + w)
                    c = [BL(a0[0], ha, a0[1]), BL(b0[0], hb, b0[1]), BL(b1[0], hb, b1[1]), BL(a1[0], ha, a1[1]),
                         BL(a0[0], ha + 0.15, a0[1]), BL(b0[0], hb + 0.15, b0[1]), BL(b1[0], hb + 0.15, b1[1]), BL(a1[0], ha + 0.15, a1[1])]
                    k16.hexa(g, c, lambda key, fc, nh: None if key == '-z' else 'town_rail_top' if key == '+z' else 'town_rail')
    if g.F:
        geo[f'deco__W_{i}_{j}_rails'] = g


def nearest_road(c, maxd=80.0):
    """(distance, road, nearest point) of the road nearest to the point."""
    best = (maxd, None, None)
    for r in FEAT.roads.near(c[0] - maxd, c[1] - maxd, c[0] + maxd, c[1] + maxd):
        for (ax, az), (bx, bz) in zip(r['pts'], r['pts'][1:]):
            d, t = seg_dist(c[0], c[1], ax, az, bx, bz)
            if d < best[0]:
                best = (d, r, (ax + (bx - ax) * t, az + (bz - az) * t))
    return best


def house_y(b):
    """(y0, ye): the foot of the walls (0.3 m under the ground of the building) and the eave."""
    y0 = b['yg'] - 0.3
    if 'eave' in b:             # the roofs of the scan (build_lake.py)
        return y0, b['yg'] + b['eave']
    return y0, y0 + 0.3 + b['levels'] * STOREY[b['type']]


def gen_house(b, solid, deco, glass):
    """A placeholder house: walls with window reveals, a plinth, a flat or gabled roof, panes with the window index,
    a door toward the nearest road, floor slabs and 2 partitions inside."""
    bid = b['id']
    t = b['type']
    ring = b['pts']
    n = len(ring)
    levels = b['levels']
    sh = STOREY[t]
    y0, ye = house_y(b)
    yf = y0 + 0.3                      # the floor of the 1st storey
    wall = 'town_' + b['style']
    inner = grow(ring, -WALL_T)
    if len(inner) != n:
        inner = [(x - 0.0, z) for x, z in ring]
    # the facade of the door: the edge nearest to the nearest road
    d_road, road, rp = nearest_road(b['c'])
    door_edge = -1
    if road is not None:
        best = 1e9
        for e in range(n):
            ax, az = ring[e]
            bx, bz = ring[(e + 1) % n]
            if math.hypot(bx - ax, bz - az) < 2.4:
                continue
            d = math.hypot((ax + bx) / 2 - rp[0], (az + bz) / 2 - rp[1])
            if d < best:
                best, door_edge = d, e
    pitch = PITCH.get(t)
    ww, wh = WIN.get(t, (0, 0))
    wi = 0          # the window counter of the house
    for e in range(n):
        ax, az = ring[e]
        bx, bz = ring[(e + 1) % n]
        ia, ib = inner[e], inner[(e + 1) % n]
        L = math.hypot(bx - ax, bz - az)
        if L < 0.05:
            continue
        ux, uz = (bx - ax) / L, (bz - az) / L
        nx, nz = uz, -ux                            # outward normal of a CCW ring in (x, z)
        nh = (nx, 0, nz)
        at = lambda s, y, d=0.0: (ax + ux * s - nx * d, y, az + uz * s - nz * d)      # s along, d into the wall
        iat = lambda s, y: (ia[0] + (ib[0] - ia[0]) * s / L, y, ia[1] + (ib[1] - ia[1]) * s / L)
        # the plinth: a band of 0.6 m, 2 cm proud of the wall
        fquad(solid, at(0, y0, -0.02), at(L, y0, -0.02), at(L, y0 + 0.6, -0.02), at(0, y0 + 0.6, -0.02), 'town_plinth', nh, 0, L, y0, y0 + 0.6, a0=bid)
        quad(solid, at(0, y0 + 0.6, -0.02), at(L, y0 + 0.6, -0.02), at(L, y0 + 0.6, 0), at(0, y0 + 0.6, 0), 'town_plinth', (0, 1, 0), a0=bid)
        bays = 0
        if pitch and L >= 2.4 and t not in ('shed', 'garage'):
            bays = max(1, int(round(L / pitch)))
        door_here = e == door_edge and t != 'shed'
        if t == 'garage':
            bays = 0
        if bays == 0 and not door_here:
            fquad(solid, at(0, y0), at(L, y0), at(L, ye), at(0, ye), wall, nh, 0, L, y0, ye, a0=bid)
            fquad(deco, iat(0, yf), iat(L, yf), iat(L, ye), iat(0, ye), 'town_wallpaper', (-nx, 0, -nz), 0, L, yf, ye, a0=bid)
            continue
        bw = L / max(bays, 1)
        # openings: (s0, s1, y_bottom, y_top, depth, kind, index)
        opens = []
        dbay = int(bays / 2) if bays else 0
        for s in range(levels):
            for bi in range(bays):
                if s == 0 and door_here and bi == dbay:
                    continue
                c = (bi + 0.5) * bw
                yb = yf + s * sh + 0.9
                opens.append((c - ww / 2, c + ww / 2, yb, yb + wh, WALL_T, 'win', wi + bi + 64 * s))
        if door_here:
            c = (dbay + 0.5) * bw if bays else L / 2
            dw, dh = (2.4, 2.0) if t == 'garage' else (0.9, 2.1)
            opens.append((c - dw / 2, c + dw / 2, yf, yf + dh, 0.1, 'door', 0))
        wi += bays
        # the wall between the openings: columns at the opening sides
        cuts = sorted({0.0, L} | {o[0] for o in opens} | {o[1] for o in opens})
        for c0, c1 in zip(cuts, cuts[1:]):
            if c1 - c0 < 1e-4:
                continue
            col = [o for o in opens if o[0] <= c0 + 1e-6 and o[1] >= c1 - 1e-6]
            ys = sorted({y0, ye} | {o[2] for o in col} | {o[3] for o in col})
            for ya, yb in zip(ys, ys[1:]):
                if any(o[2] <= ya + 1e-6 and o[3] >= yb - 1e-6 for o in col):
                    continue
                fquad(solid, at(c0, ya), at(c1, ya), at(c1, yb), at(c0, yb), wall, nh, c0, c1, ya, yb, a0=bid)
                if yb > yf:
                    fquad(deco, iat(c0, max(ya, yf)), iat(c1, max(ya, yf)), iat(c1, yb), iat(c0, yb), 'town_wallpaper', (-nx, 0, -nz), c0, c1, max(ya, yf), yb, a0=bid)
        for s0, s1, yb, yt, depth, kind, idx in opens:
            # the reveal: sill, head, 2 jambs
            quad(solid, at(s0, yb), at(s1, yb), at(s1, yb, depth), at(s0, yb, depth), wall, (0, 1, 0), a0=bid)
            quad(solid, at(s0, yt, depth), at(s1, yt, depth), at(s1, yt), at(s0, yt), wall, (0, -1, 0), a0=bid)
            quad(solid, at(s0, yb, depth), at(s0, yt, depth), at(s0, yt), at(s0, yb), wall, (ux, 0, uz), a0=bid)
            quad(solid, at(s1, yb), at(s1, yt), at(s1, yt, depth), at(s1, yb, depth), wall, (-ux, 0, -uz), a0=bid)
            if kind == 'door':
                # the leaf closes the house (owner: the placeholder houses are closed): it collides, in solid
                fquad(solid, at(s0, yb, depth), at(s1, yb, depth), at(s1, yt, depth), at(s0, yt, depth), 'town_door', nh, 0, s1 - s0, 0, yt - yb, a0=bid)
            else:
                f = 0.06
                fd = 0.12
                for (p0, p1, p2, p3) in ((at(s0, yb, fd), at(s1, yb, fd), at(s1, yb + f, fd), at(s0, yb + f, fd)),
                                         (at(s0, yt - f, fd), at(s1, yt - f, fd), at(s1, yt, fd), at(s0, yt, fd)),
                                         (at(s0, yb + f, fd), at(s0 + f, yb + f, fd), at(s0 + f, yt - f, fd), at(s0, yt - f, fd)),
                                         (at(s1 - f, yb + f, fd), at(s1, yb + f, fd), at(s1, yt - f, fd), at(s1 - f, yt - f, fd))):
                    quad(deco, p0, p1, p2, p3, 'town_frame', nh, a0=bid)
                quad(glass, at(s0, yb, 0.15), at(s1, yb, 0.15), at(s1, yt, 0.15), at(s0, yt, 0.15), 'town_window', nh, a0=bid, a1=idx,
                     uv=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])        # town.js: the curtain gradient of a lit window
    # floors, ceilings, partitions
    poly_in = [BL(x, 0, z) for x, z in inner]
    for s in range(levels):
        yfl = yf + s * sh
        top = [(p[0], p[1], yfl) for p in poly_in]
        deco.poly(top, 'town_linoleum', (0, 0, 1), a0=bid)
        if s > 0:
            deco.poly([(p[0], p[1], yfl - 0.2) for p in poly_in], 'town_ceiling', (0, 0, -1), a0=bid)
            for (x, z), (x2, z2) in zip(inner, inner[1:] + inner[:1]):
                deco.poly([BL(x, yfl - 0.2, z), BL(x2, yfl - 0.2, z2), BL(x2, yfl, z2), BL(x, yfl, z)], 'town_ceiling', None, a0=bid)
    deco.poly([(p[0], p[1], ye - 0.02) for p in poly_in], 'town_ceiling', (0, 0, -1), a0=bid)
    cx, cz, ang, lo, shv = b['rect']
    ca, sa = math.cos(ang), math.sin(ang)
    U = lambda u, v: (cx + u * ca - v * sa, cz + u * sa + v * ca)
    if lo > 4 and shv > 4 and t != 'shed':
        for (u0, u1, v0, v1) in ((lo * -0.05, lo * -0.05 + 0.1, -shv / 2 + 0.5, shv / 2 - 0.5),
                                 (-lo / 2 + 0.5, lo / 2 - 0.5, shv * 0.05, shv * 0.05 + 0.1)):
            c = [U(u0, v0), U(u1, v0), U(u1, v1), U(u0, v1)]
            for (p, q) in zip(c, c[1:] + c[:1]):
                deco.poly([BL(p[0], yf, p[1]), BL(q[0], yf, q[1]), BL(q[0], ye - 0.02, q[1]), BL(p[0], ye - 0.02, p[1])], 'town_wallpaper', None, a0=bid)
    # the roof
    poly_out = [BL(x, 0, z) for x, z in ring]
    if b['roof'] == 'flat' or t == 'garage':
        solid.poly([(p[0], p[1], ye + 0.1) for p in poly_in], 'town_roof_felt', (0, 0, 1), a0=bid)
        for (x, z), (x2, z2) in zip(ring, ring[1:] + ring[:1]):
            ux, uz = x2 - x, z2 - z
            nh = (uz, 0, -ux)
            fquad(solid, (x, ye, z), (x2, ye, z2), (x2, ye + 0.5, z2), (x, ye + 0.5, z), wall, nh, 0, math.hypot(ux, uz), ye, ye + 0.5, a0=bid)
        for (x, z), (x2, z2) in zip(inner, inner[1:] + inner[:1]):
            ux, uz = x2 - x, z2 - z
            quad(solid, (x, ye + 0.1, z), (x2, ye + 0.1, z2), (x2, ye + 0.5, z2), (x, ye + 0.5, z), wall, (-uz, 0, ux), a0=bid)
        cap = [(p[0], p[1], ye + 0.5) for p in poly_out]
        for (pa, pb), (qa, qb) in zip(zip(poly_out, poly_out[1:] + poly_out[:1]), zip(poly_in, poly_in[1:] + poly_in[:1])):
            solid.poly([(pa[0], pa[1], ye + 0.5), (pb[0], pb[1], ye + 0.5), (qb[0], qb[1], ye + 0.5), (qa[0], qa[1], ye + 0.5)], wall, (0, 0, 1), a0=bid)
    else:
        slope = math.radians(20 if t == 'shed' else 30)
        L2, W2 = lo / 2 + 0.4, shv / 2 + 0.4
        yr = ye + W2 * math.tan(slope)
        rm = b['roof_mat']
        c00, c01, c10, c11 = U(-L2, -W2), U(-L2, W2), U(L2, -W2), U(L2, W2)
        r0, r1 = U(-L2, 0), U(L2, 0)
        quad(solid, (c00[0], ye, c00[1]), (c10[0], ye, c10[1]), (r1[0], yr, r1[1]), (r0[0], yr, r0[1]), 'town_' + rm, (0, 1, 0), a0=bid)
        quad(solid, (c11[0], ye, c11[1]), (c01[0], ye, c01[1]), (r0[0], yr, r0[1]), (r1[0], yr, r1[1]), 'town_' + rm, (0, 1, 0), a0=bid)
        solid.poly([BL(c00[0], ye, c00[1]), BL(r0[0], yr, r0[1]), BL(c01[0], ye, c01[1])], wall, BL(-ca, 0, -sa), a0=bid)
        solid.poly([BL(c10[0], ye, c10[1]), BL(c11[0], ye, c11[1]), BL(r1[0], yr, r1[1])], wall, BL(ca, 0, sa), a0=bid)
        solid.poly([BL(c00[0], ye, c00[1]), BL(c01[0], ye, c01[1]), BL(c11[0], ye, c11[1]), BL(c10[0], ye, c10[1])], 'town_ceiling', (0, 0, -1), a0=bid)
        if t == 'church':
            # a tower of 2 x 2 m at the end nearest the road, with a pyramid roof
            end = -1 if road is None or math.hypot(r0[0] - rp[0], r0[1] - rp[1]) < math.hypot(r1[0] - rp[0], r1[1] - rp[1]) else 1
            tc = U(end * (lo / 2 - 1.2), 0)
            yt = yr + 5.0
            cs = [U(end * (lo / 2 - 1.2) + du, dv) for du, dv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            for p, q in zip(cs, cs[1:] + cs[:1]):
                mx, mz = (p[0] + q[0]) / 2 - tc[0], (p[1] + q[1]) / 2 - tc[1]
                quad(solid, (p[0], ye - 0.5, p[1]), (q[0], ye - 0.5, q[1]), (q[0], yt, q[1]), (p[0], yt, p[1]), wall, (mx, 0, mz), a0=bid)
                solid.poly([BL(p[0], yt, p[1]), BL(q[0], yt, q[1]), BL(tc[0], yt + 3.0, tc[1])], 'town_roof_metal', BL(mx, 0.5, mz), a0=bid)


def tile_trees(i, j, rect, extras, rng):
    """The trees of the tile: forests, scrub, the band outside the fence, tree rows, single trees, garden trees."""
    x0, z0, x1, z1 = rect
    rows = []
    taken = {}
    blds = FEAT.near(FEAT.blds, rect, 4)
    bidx = GridIndex(32)
    for b in blds:
        bidx.add(b, bbox(b['pts']))
    roads = FEAT.near(FEAT.roads, rect, 8)
    rails = FEAT.near(FEAT.rails, rect, 8)
    water = FEAT.near(FEAT.water, rect, 8)
    kind_i = {kd: n_ for n_, kd in enumerate(TREE_KINDS)}

    def free(x, z, gap):
        if SITE[0] - 2 <= x <= SITE[2] + 2 and SITE[1] - 2 <= z <= SITE[3] + 2:
            return False
        if KV.keep_out(x, z, 3.0) or inside(KV.COURT, x, z):
            return False
        key = (int(x // 3), int(z // 3))
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for px, pz in taken.get((key[0] + di, key[1] + dj), ()):
                    if math.hypot(px - x, pz - z) < gap:
                        return False
        for b in bidx.near(x - 3, z - 3, x + 3, z + 3):
            if inside(b['pts'], x, z) or ring_dist(b['pts'], x, z) < 3.0:
                return False
        for r in roads:
            if ring_dist(r['pts'], x, z, False) < r['width'] / 2 + 2.5:
                return False
        for r in rails:
            if ring_dist(r['pts'], x, z, False) < r['width'] / 2 + 2.5:
                return False
        if ring_dist(POLY, x, z) < 2.5:
            return False
        for w, ring in water:
            if inside(ring, x, z):
                return False
        return True

    def put(kind, x, z, scale=None, gap=3.0):
        if not (x0 <= x < x1 and z0 <= z < z1) or LAKE.covers(x, z) or SANDS.covers(x, z) or not free(x, z, gap):
            return
        taken.setdefault((int(x // 3), int(z // 3)), []).append((x, z))
        rows.append([kind_i[kind], round(x, 2), 0.0, round(z, 2), round(rng.uniform(0, 2 * math.pi), 3),
                     round(scale if scale else rng.uniform(0.8, 1.2), 2)])

    def pick(table):
        r = rng.random()
        acc = 0.0
        for kd, w in table:
            acc += w
            if r <= acc:
                return kd
        return table[-1][0]

    FOREST = (('spruce', .35), ('pine', .25), ('birch', .30), ('linden', .10))
    area = TILE * TILE
    for ring in FEAT.near(FEAT.forest, rect, 0):
        c = clip_rect(ring, rect)
        if len(c) < 3:
            continue
        from geo import signed_area
        a = abs(signed_area(c))
        bx0, bz0, bx1, bz1 = bbox(c)
        for _ in range(int(a / 35)):
            x, z = rng.uniform(bx0, bx1), rng.uniform(bz0, bz1)
            if inside(c, x, z):
                put(pick(FOREST), x, z)
    for ring in FEAT.near(FEAT.scrub, rect, 0):
        c = clip_rect(ring, rect)
        if len(c) < 3:
            continue
        from geo import signed_area
        a = abs(signed_area(c))
        bx0, bz0, bx1, bz1 = bbox(c)
        for _ in range(int(a / 60)):
            x, z = rng.uniform(bx0, bx1), rng.uniform(bz0, bz1)
            if inside(c, x, z):
                put('rowan' if rng.random() < 0.5 else 'birch', x, z, 0.6)
    # the band 8..300 m outside the fence
    if not all(inside(POLY, x, z) for x, z in ((x0, z0), (x1, z0), (x1, z1), (x0, z1))):
        nb = int(area / 40)
        xs, zs = rng.uniform(x0, x1, nb), rng.uniform(z0, z1, nb)
        dd = np_ring_dist(POLY, xs, zs)
        for x, z, d in zip(xs, zs, dd):
            if 8 <= d <= 300 and not inside(POLY, x, z):
                put(pick(FOREST), float(x), float(z))
    for r in FEAT.near(FEAT.rows, rect, 0):
        for x, z, _, _ in resample(r['pts'], 8.0):
            put(pick((('linden', .5), ('birch', .3), ('maple', .2))), x, z)
    for x, z in FEAT.near(FEAT.trees_osm, rect, 0):
        put('linden', x, z, gap=1.0)
    for b in blds:
        if b['type'] == 'house' and h01(b['id'], 'garden') < 0.5:
            d_road, road, rp = nearest_road(b['c'])
            if road is None:
                continue
            cx, cz = b['c']
            dx, dz = cx - rp[0], cz - rp[1]
            ln = math.hypot(dx, dz) or 1
            ux, uz = dx / ln, dz / ln
            # 5 m behind the wall opposite the road
            far = max(((px - cx) * ux + (pz - cz) * uz) for px, pz in b['pts'])
            put(pick((('rowan', .5), ('maple', .3), ('birch', .2))), cx + ux * (far + 5), cz + uz * (far + 5), gap=2.0)
    if rows:
        hs = hmod(np.array([r_[1] for r_ in rows]), np.array([r_[3] for r_ in rows]))
        for r_, h in zip(rows, hs):
            r_[2] = round(float(h) - 0.15, 2)
    # the trees of the scan and the reeds round the lake
    own, reeds = LAKE.rows(rect, TREES_JSON['kinds'], kind_i)
    plants, clumps = SANDS.rows(rect, TREES_JSON['kinds'], kind_i)
    extras['trees'] = rows + own + plants
    reeds += clumps
    if reeds:
        extras['reeds'] = reeds


def tile_fence(rect, extras):
    x0, z0, x1, z1 = rect
    for (ax, az), (bx, bz) in zip(POLY, POLY[1:] + POLY[:1]):
        for s0, part in clip_line([(ax, az), (bx, bz)], rect, 0.0):
            end = math.hypot(part[-1][0] - bx, part[-1][1] - bz) < 1e-6         # the part ends at the polygon vertex
            extras['fence'].append(dict(a=[round(part[0][0], 3), round(part[0][1], 3)], b=[round(part[-1][0], 3), round(part[-1][1], 3)], s0=round(s0, 3), end=end))


def tile_poles_signs(rect, extras):
    x0, z0, x1, z1 = rect
    for r in FEAT.near(FEAT.roads, rect, 0):
        if not r['lit']:
            continue
        for s0, part in clip_line(r['pts'], rect, 0.0):
            first = (35.0 - s0 % 35.0) % 35.0
            for x, z, ux, uz in resample(part, 35.0, first):
                rx, rz = right_of(ux, uz)
                px, pz = x + rx * (r['width'] / 2 + 1.2), z + rz * (r['width'] / 2 + 1.2)
                if x0 <= px < x1 and z0 <= pz < z1 and not SANDS.covers(px, pz):      # no lamps on the panoramas there
                    # the arm (local +x) points to the road: three.js rotation.y maps +x to (cos, -sin)
                    extras['inst']['pole'].append([round(px, 2), round(hmod(px, pz, decks=True), 2), round(pz, 2), round(math.atan2(rz, -rx), 3)])
    for c in FEAT.crossings:
        if not (x0 <= c['x'] < x1 and z0 <= c['z'] < z1) or c['foot']:
            continue
        road = TOWN['roads'][c['road']]
        # the direction of the road at the crossing
        best = (1e9, (1.0, 0.0))
        for (ax, az), (bx, bz) in zip(road['pts'], road['pts'][1:]):
            d, t = seg_dist(c['x'], c['z'], ax, az, bx, bz)
            if d < best[0]:
                ln = math.hypot(bx - ax, bz - az) or 1
                best = (d, ((bx - ax) / ln, (bz - az) / ln))
        ux, uz = best[1]
        for sgn in (1, -1):
            # the sign 10 m before the rail for the traveller who comes along -sgn*u, on the right hand
            vx, vz = sgn * ux, sgn * uz           # the traveller moves along v toward the crossing from the point
            rx, rz = right_of(vx, vz)
            px, pz = c['x'] - vx * 10 + rx * (road['width'] / 2 + 1.0), c['z'] - vz * 10 + rz * (road['width'] / 2 + 1.0)
            yaw = round(math.atan2(vx, vz), 3)
            extras['inst']['sign'].append([round(px, 2), round(hmod(px, pz, decks=True), 2), round(pz, 2), yaw])
            if c['barrier']:
                qx, qz = c['x'] - vx * 6 + rx * (road['width'] / 2 + 0.6), c['z'] - vz * 6 + rz * (road['width'] / 2 + 0.6)
                extras['inst']['barrier'].append([round(qx, 2), round(hmod(qx, qz, decks=True), 2), round(qz, 2), round(math.atan2(-rz, rx), 3)])


def build_tile(i, j, coll, mats, out_dir, render_dir):
    t0 = time.time()
    rect = tile_rect(i, j)
    geo = {}
    extras = dict(i=i, j=j, fence=[], rails=[], inst=dict(pole=[], sign=[], barrier=[]), trees=[], water=[], houses=[])
    ctx = {}
    build_ground(i, j, rect, geo, extras, ctx)
    if f'solid__W_{i}_{j}_ground' not in geo:
        print(f'tile {i} {j}: no ground (outside the grid?)')
        return None
    build_curbs(i, j, rect, geo, ctx)
    build_decks(i, j, rect, geo)
    build_rails(i, j, rect, geo, extras)
    solid, deco, glass = TGeo(), TGeo(), TGeo()
    dacha = LAKE.CGeo(), LAKE.CGeo(), TGeo()
    LAKE.lattice(rect)
    x0, z0, x1, z1 = rect
    houses = [b for b in FEAT.near(FEAT.blds, rect, 0) if x0 <= b['c'][0] < x1 and z0 <= b['c'][1] < z1 and b['type']]
    for b in houses:
        if b.get('lake'):
            LAKE.gen_dacha(b, *dacha)
        else:
            gen_house(b, solid, deco, glass)
        extras['houses'].append(b['id'])
    if solid.F:
        geo[f'solid__W_{i}_{j}_houses'] = solid
    if deco.F:
        geo[f'deco__W_{i}_{j}_houses'] = deco
    if glass.F:
        geo[f'glass__W_{i}_{j}_houses'] = glass
    for kind, g in zip(('solid', 'deco', 'glass'), dacha):
        if g.F:
            geo[f'{kind}__W_{i}_{j}_dachas'] = g
    LAKE.details(i, j, rect, geo)
    SANDS.details(i, j, rect, geo)
    tile_fence(rect, extras)
    tile_poles_signs(rect, extras)
    tile_trees(i, j, rect, extras, np.random.default_rng(zlib.crc32(f'town:{i}:{j}'.encode())))
    objs = []
    for name, g in geo.items():
        ob = make_object(name, g, coll, mats)
        if ob is not None:
            if name.startswith('col__'):
                ob.hide_render = True
            objs.append(ob)
    ex = bpy.data.objects.new('town_extras', None)
    ex['json'] = json.dumps(extras, separators=(',', ':'))
    coll.objects.link(ex)
    objs.append(ex)
    tris = sum(sum(len(f) - 2 for f in g.F) for g in geo.values())
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f't_{i}_{j}.glb')
    export(path, objs)
    if render_dir:
        render_top(rect, os.path.join(render_dir, f't_{i}_{j}.png'))
    for ob in objs:
        me = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if me is not None:
            bpy.data.meshes.remove(me)
    print(f'tile {i} {j}: houses {len(houses)}, tris {tris}, trees {len(extras["trees"])}, ground {ctx["classes"]}, '
          f'{os.path.getsize(path) // 1024} KiB, {time.time() - t0:.1f} s', flush=True)
    return path


def export(path, objs, normals=True):
    for ob in bpy.data.objects:
        ob.select_set(False)
    for ob in objs:
        ob.select_set(True)
    op = bpy.ops.export_scene.gltf
    valid = set(op.get_rna_type().properties.keys())
    kw = dict(filepath=path, export_format='GLB', use_selection=True, export_extras=True, export_yup=True, export_apply=False,
              export_cameras=False, export_lights=False, export_vertex_color='ACTIVE', export_attributes=True,
              export_image_format='AUTO', export_texcoords=True, export_normals=normals, export_materials='EXPORT')
    op(**{kk: v for kk, v in kw.items() if kk in valid})


def render_top(rect, path):
    x0, z0, x1, z1 = rect
    scene = bpy.context.scene
    engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
    scene.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in engines else 'BLENDER_EEVEE'
    scene.render.resolution_x = scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    if scene.world is None:
        world = bpy.data.worlds.new('sky')
        world.use_nodes = True
        world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.6, 0.65, 0.75, 1)
        scene.world = world
    sun = bpy.data.objects.get('qa_sun')
    if sun is None:
        sun = bpy.data.objects.new('qa_sun', bpy.data.lights.new('qa_sun', 'SUN'))
        sun.data.energy = 3.0
        sun.rotation_euler = (math.radians(45), 0, math.radians(30))
        scene.collection.objects.link(sun)
    cam = bpy.data.objects.get('qa_cam')
    if cam is None:
        cam = bpy.data.objects.new('qa_cam', bpy.data.cameras.new('qa_cam'))
        cam.data.type = 'ORTHO'
        cam.data.clip_end = 2000
        scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.ortho_scale = TILE
    h = hmod((x0 + x1) / 2, (z0 + z1) / 2)
    cam.location = ((x0 + x1) / 2, -(z0 + z1) / 2, h + 400)
    cam.rotation_euler = (0, 0, 0)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


# ============================================================================= far layer

def far_layer(coll, mats, out_dir):
    objs = []
    built = [tuple(t) for t in TILES['built']]
    for (i, j) in built:
        rect = tile_rect(i, j)
        x0, z0, x1, z1 = rect
        # ground 16 m
        g = TGeo()
        g.smooth = True
        n = int(TILE // 16) + 1
        xs = x0 + np.arange(n) * 16.0
        zs = z0 + np.arange(n) * 16.0
        X, Z = np.meshgrid(xs, zs)
        Hh = hmod(X, Z)
        if LAKE.classes(rect):      # the far ground does not show the bed of the lake
            Hh = np.where(RM.poly_inside(LAKE.RING, X, Z), LAKE.LEVEL - 0.6, Hh)
        # shared vertices (a quarter of the data of separate quads); the uv of the grass tile
        vid = {}
        def vert(aa, bb):
            key = (aa, bb)
            if key not in vid:
                vid[key] = len(g.V)
                g.V.append(BL(X[aa, bb], Hh[aa, bb], Z[aa, bb]))
                g.A0.append(0.0)
                g.A1.append(0.0)
            return vid[key]
        for a in range(n - 1):
            for b_ in range(n - 1):
                cx, cz = (xs[b_] + xs[b_ + 1]) / 2, (zs[a] + zs[a + 1]) / 2
                if SITE[0] < cx < SITE[2] and SITE[1] < cz < SITE[3]:
                    continue
                corners = [(a, b_), (a, b_ + 1), (a + 1, b_ + 1), (a + 1, b_)]
                f = [vert(*c) for c in corners]
                pts = [g.V[q] for q in f]
                if k16.newell(pts)[2] < 0:
                    f.reverse()
                    pts.reverse()
                g.F.append(tuple(f))
                g.UV.extend(k16.auto_uv(pts, (0, 0, 1), 'town_grass'))
                g.M.append('town_grass')
        objs.append(make_object(f'far_ground_{i}_{j}', g, coll, mats))
        # houses
        g = TGeo()
        for b in FEAT.near(FEAT.blds, rect, 0):
            if not (x0 <= b['c'][0] < x1 and z0 <= b['c'][1] < z1) or not b['type']:
                continue
            bid = b['id']
            y0, ye = house_y(b)
            t = b['type']
            sh = STOREY[t]
            pitch = PITCH.get(t, 0.0) if t not in ('shed', 'garage') else 0.0
            ring = b['pts']
            for (ax, az), (bx, bz) in zip(ring, ring[1:] + ring[:1]):
                L = math.hypot(bx - ax, bz - az)
                if L < 0.05:
                    continue
                nh = BL(bz - az, 0, -(bx - ax))
                uv1 = [(L, pitch)] * 4
                uv2 = [(sh, float(b['levels']))] * 4
                g.poly([BL(ax, y0, az), BL(bx, y0, bz), BL(bx, ye, bz), BL(ax, ye, az)], 'town_far', nh,
                       uv=[(0, 0), (L, 0), (L, ye - y0), (0, ye - y0)], a0=bid, uv1=uv1, uv2=uv2)
            if b['roof'] == 'gabled' and t != 'garage':
                cx, cz, ang, lo, shv = b['rect']
                ca, sa = math.cos(ang), math.sin(ang)
                U = lambda u, v: (cx + u * ca - v * sa, cz + u * sa + v * ca)
                slope = math.radians(20 if t == 'shed' else 30)
                L2, W2 = lo / 2, shv / 2
                yr = ye + W2 * math.tan(slope)
                c00, c01, c10, c11 = U(-L2, -W2), U(-L2, W2), U(L2, -W2), U(L2, W2)
                r0, r1 = U(-L2, 0), U(L2, 0)
                rm = 'town_' + b['roof_mat']
                for pts in (((c00, ye), (c10, ye), (r1, yr), (r0, yr)), ((c11, ye), (c01, ye), (r0, yr), (r1, yr))):
                    g.poly([BL(p[0], y, p[1]) for p, y in pts], rm, None, uv=[(0, 0), (1, 0), (1, 1), (0, 1)], a0=bid)
                g.poly([BL(c00[0], ye, c00[1]), BL(r0[0], yr, r0[1]), BL(c01[0], ye, c01[1])], 'town_far', BL(-ca, 0, -sa), uv=[(0, 0), (1, 0), (0, 1)], a0=bid, uv1=[(0, 0)] * 3, uv2=[(sh, 0)] * 3)
                g.poly([BL(c10[0], ye, c10[1]), BL(c11[0], ye, c11[1]), BL(r1[0], yr, r1[1])], 'town_far', BL(ca, 0, sa), uv=[(0, 0), (1, 0), (0, 1)], a0=bid, uv1=[(0, 0)] * 3, uv2=[(sh, 0)] * 3)
            else:
                g.poly([BL(x, ye, z) for x, z in ring], 'town_roof_felt', (0, 0, 1), a0=bid)
        for ring in (LAKE.RING, LAKE.PRING):
            c = clip_rect(ring, rect)
            if len(c) >= 3:         # the lake from afar: one polygon
                lev = LAKE.LEVEL if ring is LAKE.RING else LAKE.POND
                g.poly([BL(x, lev, z) for x, z in simplify(c, 0.4)], 'pond_water', (0, 0, 1))
        if g.F:
            objs.append(make_object(f'far_houses_{i}_{j}', g, coll, mats))
        # fence quads
        g = TGeo()
        for (ax, az), (bx, bz) in zip(POLY, POLY[1:] + POLY[:1]):
            for s0, part in clip_line([(ax, az), (bx, bz)], rect, 0.0):
                (px, pz), (qx, qz) = part[0], part[-1]
                L = math.hypot(qx - px, qz - pz)
                ux, uz = (qx - px) / L, (qz - pz) / L
                s = 0.0
                ph = (PANEL - s0 % PANEL) % PANEL
                edges = [0.0] + [v for v in np.arange(ph, L, PANEL)] + [L]
                for e0, e1 in zip(edges, edges[1:]):
                    if e1 - e0 < 0.3:
                        continue
                    a = (px + ux * e0, pz + uz * e0)
                    b_ = (px + ux * e1, pz + uz * e1)
                    ya, yb = hmod(*a) - 0.1, hmod(*b_) - 0.1
                    pts = [BL(a[0], ya, a[1]), BL(b_[0], yb, b_[1]), BL(b_[0], yb + FENCE_H, b_[1]), BL(a[0], ya + FENCE_H, a[1])]
                    uv = [(0, 0), ((e1 - e0) / PANEL, 0), ((e1 - e0) / PANEL, 1), (0, 1)]
                    g.poly(pts, 'town_fence_far', BL(uz, 0, -ux), uv=uv)
                    g.poly(pts[::-1], 'town_fence_far', BL(-uz, 0, ux), uv=uv[::-1])
        if g.F:
            objs.append(make_object(f'far_fence_{i}_{j}', g, coll, mats))
        # tree lines
        g = TGeo()
        tl = TREES_JSON.get('treeline', {'w': 64.0, 'h': 20.0})
        lines = []
        for off in (20.0, 45.0):
            gp = grow(POLY, off)
            lines.append(gp + gp[:1])
        for ring in FEAT.near(FEAT.forest, rect, 60):
            gp = grow(ring, 2.0)
            lines.append(gp + gp[:1])
            cx, cz, ang, lo, shv = min_rect(ring)
            ca, sa = math.cos(ang), math.sin(ang)
            for v in np.arange(-shv / 2 + 24, shv / 2 - 10, 48.0):
                a = (cx - lo / 2 * ca - v * sa, cz - lo / 2 * sa + v * ca)
                b_ = (cx + lo / 2 * ca - v * sa, cz + lo / 2 * sa + v * ca)
                seg = clip_line([a, b_], bbox(ring), 0.0)
                for s0, part in seg:
                    if all(inside(ring, x, z) for x, z in part):
                        lines.append(part)
        for line in lines:
            for s0, part in clip_line(line, rect, 0.0):
                for (ax, az, ux, uz), (bx, bz, _, _) in zip(resample(part, tl['w']), resample(part, tl['w'])[1:]):
                    L = math.hypot(bx - ax, bz - az)
                    ya, yb = hmod(ax, az) - 0.5, hmod(bx, bz) - 0.5
                    pts = [BL(ax, ya, az), BL(bx, yb, bz), BL(bx, yb + tl['h'], bz), BL(ax, ya + tl['h'], az)]
                    uv = [(0, 0), (L / tl['w'], 0), (L / tl['w'], 1), (0, 1)]
                    g.poly(pts, 'treeline', BL(uz, 0, -ux), uv=uv)
                    g.poly(pts[::-1], 'treeline', BL(-uz, 0, ux), uv=uv[::-1])
        if g.F:
            objs.append(make_object(f'far_treeline_{i}_{j}', g, coll, mats))
    objs = [o for o in objs if o is not None]
    path = os.path.join(out_dir, 'town_far.glb')
    export(path, objs, normals=False)      # town.js computes the normals (flat facades, a smooth 16 m ground)
    tris = sum(len(o.data.polygons) for o in objs)
    print(f'far layer: {len(objs)} objects, {tris} faces, {os.path.getsize(path) // 1024} KiB -> {path}')


def write_meta():
    addrs = TOWN['addresses']
    addr_text = []
    addr_index = {}
    houses = []
    places = {}
    for a_i, a in enumerate(addrs):
        txt = (f"{a['street']} {a['no']}" if a['street'] else a['no']) + (f", {a['place']}" if a['place'] else '')
        addr_index[a_i] = len(addr_text)
        addr_text.append(txt)
        p = places.setdefault(a['place'], [0.0, 0.0, 0])
        p[0] += a['x']
        p[1] += a['z']
        p[2] += 1
    dm = lambda v: int(round(v * 10))
    for b in TOWN['buildings']:
        if not b['type']:
            continue
        cx, cz = b['c']
        r = max(math.hypot(x - cx, z - cz) for x, z in b['pts'])
        y0, ye = house_y(b)
        # `i` = the id in the feature ids of the tiles; the place in this list is another number (houses are left out)
        houses.append(dict(i=b['id'], a=addr_index.get(b['addr'], -1) if b['addr'] is not None else -1, c=[round(cx, 1), round(cz, 1)], r=round(r, 1),
                           t=b['type'][:1], y=[round(y0, 2), round(ye, 2)], p=[v for x, z in b['pts'] for v in (dm(x), dm(z))]))
    meta = dict(
        version='dev',
        tiles=dict(x0=TX0, z0=TZ0, size=TILE, cols=TILES['cols'], rows=TILES['rows'], built=TILES['built']),
        site=list(SITE), polygon=[[round(x, 2), round(z, 2)] for x, z in POLY], fence=[[round(x, 2), round(z, 2)] for x, z in POLY],
        houses=houses, addr=addr_text, addrXZ=[[round(a['x'], 1), round(a['z'], 1)] for a in addrs],
        addrStreet=[a['street'] or '' for a in addrs], addrPlace=[a['place'] or '' for a in addrs],
        places=[dict(name=nm, x=round(p[0] / p[2], 1), z=round(p[1] / p[2], 1), n=p[2]) for nm, p in places.items() if nm],
        spots=[SANDS.spot()],
        roads=[dict(cls=r['cls'], w=r['width'], pts=[v for x, z in r['pts'] for v in (dm(x), dm(z))]) for r in TOWN['roads']],
        rails=[dict(pts=[v for x, z in r['pts'] for v in (dm(x), dm(z))]) for r in TOWN['rails'] if r['kind'] == 'rail'],
        water=[dict(name=w.get('name'), level=w['level'], rings=[[v for x, z in ring for v in (dm(x), dm(z))] for ring in w['rings']]) for w in TOWN['water']],
        crossings=[[round(c['x'], 1), round(c['z'], 1)] for c in TOWN['crossings']],
    )
    path = os.path.join(ROOT, 'web', 'public', 'town_meta.json')
    json.dump(meta, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f'meta: {len(houses)} houses, {len(addr_text)} addresses, {len(meta["places"])} places, {os.path.getsize(path) // 1024} KiB -> {path}')


# ============================================================================= parts and textures

def textures(T):
    """The textures of the territory (photo textures of Poly Haven, tinted; procedural slate, felt, ballast, sign,
    barrier; the normal map of the fence panel from its relief)."""
    def photo(pid):
        _, px = k16.load_pixels(os.path.join(k16.PH, 'textures', f'{pid}_diff_1k.jpg'))
        _, pn = k16.load_pixels(os.path.join(k16.PH, 'textures', f'{pid}_nor_gl_1k.jpg'))
        return px[..., :3].copy(), pn[..., :3].copy()

    def tint(px, colour):
        return px * (k16.rgb(colour) / px.reshape(-1, 3).mean(0))[None, None, :]

    def put(key, px, pn, size=512):          # 512 px: the placeholder houses are not looked at closely (town_parts.glb stays small)
        T[key] = k16.save_image(key, px, jpeg=size)
        if pn is not None:
            T[key + '_n'] = k16.save_image(key + '_normal', pn, True, size=size)

    have = lambda pid: os.path.exists(os.path.join(k16.PH, 'textures', f'{pid}_diff_1k.jpg'))
    px, pn = photo('brick_wall_09')
    put('town_wall_brick', px, pn)
    if have('brick_wall_006'):
        px, pn = photo('brick_wall_006')
        put('town_wall_silicate', px, pn)
    else:
        px, pn = photo('brick_wall_09')
        put('town_wall_silicate', tint(px, '#d9d2b8'), pn)
    if have('painted_plaster_wall'):
        px, pn = photo('painted_plaster_wall')
        put('town_wall_plaster', px, pn)
    else:
        C = 1024
        f = k16.fbm(C, C, 3, 6, seed='town_plaster:1')
        g2 = k16.fbm(C, C, 24, 3, seed='town_plaster:2')
        px = k16.colorize(0.5 + (f - 0.5) * 0.6 + (g2 - 0.5) * 0.25, k16.rgb('#b9ae92'), k16.rgb('#e0d6bc'))
        put('town_wall_plaster', px, k16.height_to_normal(g2 * 0.6 + f * 0.4, 2.0))
    px, pn = photo('concrete_wall_008')
    put('town_wall_panel', px, pn)
    px, pn = photo('worn_corrugated_iron')
    put('town_roof_metal', px, pn)
    # slate: grey asbestos-cement waves, period 0.2 m on a 1.2 m tile, dirt and moss
    C = 1024
    yy, xx = np.mgrid[0:C, 0:C] / C
    wave = 0.5 + 0.5 * np.cos(xx * 2 * math.pi * 6)
    dirt = k16.fbm(C, C, 3, 6, seed='town_slate:1')
    moss = np.clip((k16.fbm(C, C, 2, 5, seed='town_slate:2') - 0.58) * 5, 0, 1) * (1 - wave) ** 0.5
    grey = k16.colorize(0.35 + 0.3 * wave + (dirt - 0.5) * 0.35, k16.rgb('#55575a'), k16.rgb('#9a9c9c'))
    grey = grey * (1 - moss[..., None] * 0.6) + moss[..., None] * k16.rgb('#4b5a2c')[None, None, :] * 0.6
    rows_ = np.clip(1 - np.abs(((yy * 1.2) % 1.2) - 0.0) / 0.01, 0, 1)
    grey *= (1 - 0.35 * rows_)[..., None]
    put('town_roof_slate', grey, k16.height_to_normal(wave * 0.02 + dirt * 0.004, 60.0))
    felt = k16.colorize(k16.fbm(C, C, 6, 5, seed='town_felt:1'), k16.rgb('#1f1d1b'), k16.rgb('#3a3733'))
    put('town_roof_felt', felt, k16.height_to_normal(k16.fbm(C, C, 48, 3, seed='town_felt:2'), 1.5))
    # ballast: crushed granite, with the rust of the rails
    px, pn = photo('gravel_stones')
    g2 = px.mean(2, keepdims=True)
    g2 = np.clip(g2 / g2.mean() * 0.52, 0, 1) ** 0.68
    stone = k16.fbm(1024, 1024, 24, 3, seed='town_ballast:2')[..., None]
    put('town_ballast', np.clip(g2 * (k16.rgb('#a59f99') * (1 - stone) + k16.rgb('#b39a86') * stone), 0, 1), pn)
    px, pn = photo('concrete_wall_006') if have('concrete_wall_006') else photo('concrete_wall_008')
    put('town_fence', tint(px, '#9c9a93'), pn)
    # the normal map of the far fence quad: the relief of the panel (4 rows of 8 truncated pyramids)
    W_, H_ = 1024, 1024
    u = (np.arange(W_) + 0.5) / W_ * PANEL
    v = (np.arange(H_) + 0.5) / H_ * FENCE_H
    U_, V_ = np.meshgrid(u, v)
    hm = panel_relief(U_, V_)
    put('town_fence_far', tint(px, '#9c9a93'), None)
    T['town_fence_far_n'] = k16.save_image('town_fence_far_normal', k16.height_to_normal(hm, 160.0), True, size=512)
    # the sign: a white plate with the red cross
    C = 512
    yy, xx = np.mgrid[0:C, 0:C] / C
    cross = (np.abs(xx - yy) < 0.075) | (np.abs(xx + yy - 1) < 0.075)
    sign = np.where(cross[..., None], k16.rgb('#c41e2a')[None, None, :], k16.rgb('#f2f2ee')[None, None, :]) * np.ones((C, C, 3))
    T['town_sign'] = k16.save_image('town_sign', sign, size=512)
    bar = np.where(((xx * 4) % 1 < 0.5)[..., None], k16.rgb('#d6242f')[None, None, :], k16.rgb('#f0efe8')[None, None, :]) * np.ones((C, C, 3))
    T['town_barrier'] = k16.save_image('town_barrier', bar, size=256)
    LAKE.textures(T, photo, put)
    SANDS.textures(T, photo, put)
    T['treeline'] = bpy.data.images.load(os.path.join(ROOT, 'web', 'public', 'trees', 'treeline.png'), check_existing=True)


def panel_relief(U, V):
    """The height (m) of the relief of the fence panel at (u along, v up): 4 rows x 8 truncated pyramids of pitch
    0.3 m (base 0.28, top 0.14, height 0.04) between a band of 0.37 m at the foot and 0.35 m at the top."""
    rows, cols = 4, 8
    v0 = 0.37
    pitch = 0.3
    h = np.zeros(np.shape(U))
    cu = PANEL / 2 - cols * pitch / 2
    for r in range(rows):
        for c in range(cols):
            du = np.abs(U - (cu + (c + 0.5) * pitch))
            dv = np.abs(V - (v0 + (r + 0.5) * pitch))
            d = np.maximum(du, dv)
            h = np.maximum(h, np.clip((0.14 - d) / 0.07, 0, 1) * 0.04)
    return h


def part_fence_panel(g):
    rows, cols, pitch = 4, 8, 0.3
    v0 = 0.37
    cu = PANEL / 2 - cols * pitch / 2
    for side, zf in ((1, 0.06), (-1, -0.06)):
        nh = (0, -side, 0)      # Blender: the face normal (+x along, z up, y = -game z)
        # a flat face with the pyramid bases cut out is more work than a face behind them: the panel face is
        # one quad, the pyramids stand on it (0.5 mm proud: no z-fighting on their base)
        g.poly([(0, -side * 0.06, 0), (PANEL, -side * 0.06, 0), (PANEL, -side * 0.06, FENCE_H), (0, -side * 0.06, FENCE_H)], 'town_fence', (0, -side, 0))
        for r in range(rows):
            for c in range(cols):
                u, v = cu + (c + 0.5) * pitch, v0 + (r + 0.5) * pitch
                b, t, hgt = 0.14, 0.07, 0.04
                y = -side * 0.06
                yt = y - side * hgt
                base = [(u - b, y, v - b), (u + b, y, v - b), (u + b, y, v + b), (u - b, y, v + b)]
                top = [(u - t, yt, v - t), (u + t, yt, v - t), (u + t, yt, v + t), (u - t, yt, v + t)]
                g.poly(top, 'town_fence', (0, -side, 0))
                for q in range(4):
                    a, b2 = base[q], base[(q + 1) % 4]
                    c2, d2 = top[(q + 1) % 4], top[q]
                    mx, mz = (a[0] + b2[0]) / 2 - u, (a[2] + b2[2]) / 2 - v
                    g.poly([a, b2, c2, d2], 'town_fence', (mx, -side * 0.5, mz))
    # the edges of the panel
    g.poly([(0, -0.06, 0), (0, 0.06, 0), (0, 0.06, FENCE_H), (0, -0.06, FENCE_H)], 'town_fence', (-1, 0, 0))
    g.poly([(PANEL, -0.06, 0), (PANEL, 0.06, 0), (PANEL, 0.06, FENCE_H), (PANEL, -0.06, FENCE_H)], 'town_fence', (1, 0, 0))
    g.poly([(0, -0.06, FENCE_H), (PANEL, -0.06, FENCE_H), (PANEL, 0.06, FENCE_H), (0, 0.06, FENCE_H)], 'town_fence', (0, 0, 1))
    # two lifting hooks
    for u in (0.5, PANEL - 0.5):
        for a in range(8):
            t0, t1 = math.pi * a / 8, math.pi * (a + 1) / 8
            r = 0.05
            p = lambda t: (u + r * math.cos(t), 0.0, FENCE_H + r * math.sin(t))
            a0, a1 = p(t0), p(t1)
            g.poly([(a0[0], -0.006, a0[2]), (a1[0], -0.006, a1[2]), (a1[0], 0.006, a1[2]), (a0[0], 0.006, a0[2])], 'town_rail', (math.cos((t0 + t1) / 2), 0, math.sin((t0 + t1) / 2)))


def parts(coll, mats, out_dir):
    # the shared textures: stand-ins of 4 x 4 px (the tints were computed from the real images by make_materials)
    stand = {}
    for name, src in SHARE.items():
        m = mats[name]
        m['k16_share'] = src
        for node in m.node_tree.nodes:
            if node.type != 'TEX_IMAGE' or node.image is None:
                continue
            img = node.image
            if img.name not in stand:
                tiny = bpy.data.images.new('tiny_' + img.name, 4, 4, alpha=False)
                tiny.pixels.foreach_set(np.tile(np.array([0.5, 0.5, 1.0 if 'normal' in img.name else 0.5, 1.0], np.float32), 16))
                tiny.colorspace_settings.name = img.colorspace_settings.name
                stand[img.name] = tiny
            node.image = stand[img.name]
    objs = []
    g = TGeo()
    part_fence_panel(g)
    objs.append(make_object('fence_panel', g, coll, mats))
    g = TGeo()
    w = PILLAR_W / 2
    k16.box(g, -w, w, -w, w, -0.7, FENCE_H + 0.31, 'town_fence')
    k16.hexa(g, [(-w, -w, FENCE_H + 0.31), (w, -w, FENCE_H + 0.31), (w, w, FENCE_H + 0.31), (-w, w, FENCE_H + 0.31),
                 (-w + 0.04, -w + 0.04, FENCE_H + 0.35), (w - 0.04, -w + 0.04, FENCE_H + 0.35), (w - 0.04, w - 0.04, FENCE_H + 0.35), (-w + 0.04, w - 0.04, FENCE_H + 0.35)], 'town_fence')
    objs.append(make_object('fence_pillar', g, coll, mats))
    g = TGeo()
    k16.box(g, -0.125, 0.125, -1.3, 1.3, 0.0, 0.16, 'town_sleeper', skip=('-z',))
    objs.append(make_object('sleeper', g, coll, mats))
    g = TGeo()
    # the pole: an octagon, r 0.16 at the foot, 0.1 at 9 m; an arm of 1.5 m at 8.5 m; the lamp head
    n = 8
    ring = lambda r, z: [(r * math.cos(2 * math.pi * q / n), r * math.sin(2 * math.pi * q / n), z) for q in range(n)]
    lo_, hi_ = ring(0.16, -0.3), ring(0.1, 9.0)
    for q in range(n):
        a, b2 = lo_[q], lo_[(q + 1) % n]
        c2, d2 = hi_[(q + 1) % n], hi_[q]
        g.poly([a, b2, c2, d2], 'town_pole', ((a[0] + b2[0]) / 2, (a[1] + b2[1]) / 2, 0))
    g.poly(hi_[::-1], 'town_pole', (0, 0, 1))
    k16.beam(g, (0.0, 0.0, 8.5), (1.5, 0.0, 8.9), 0.08, 0.08, 'town_pole')
    k16.box(g, 1.2, 1.8, -0.1, 0.1, 8.6, 8.9, lambda key, fc, nh: 'town_lamp' if key == '-z' else 'town_cabinet')
    objs.append(make_object('pole', g, coll, mats))
    g = TGeo()
    k16.cylinder(g, 0, 0, -0.2, 2.6, 0.04, 'town_frame', 8)
    # the plate: a square of 0.9 m on its corner (a St Andrew's cross), facing -z of the game = +y of Blender
    s = 0.45
    g.poly([(-s, 0.05, 2.0 - s), (s, 0.05, 2.0 - s), (s, 0.05, 2.0 + s), (-s, 0.05, 2.0 + s)], 'town_sign', (0, 1, 0), uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
    g.poly([(-s, 0.04, 2.0 - s), (s, 0.04, 2.0 - s), (s, 0.04, 2.0 + s), (-s, 0.04, 2.0 + s)], 'town_cabinet', (0, -1, 0))
    objs.append(make_object('sign', g, coll, mats))
    g = TGeo()
    k16.box(g, -0.2, 0.2, -0.2, 0.2, 0.0, 1.1, 'town_cabinet')
    k16.cylinder(g, 0, 0, 1.0, 6.0, 0.05, 'town_barrier', 8)
    objs.append(make_object('barrier', g, coll, mats))
    # the warm-up quads: one per material of the territory
    for n_, name in enumerate(sorted(MATDEF)):
        if name in ('town_shore',):
            continue
        g = TGeo()
        g.poly([(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)], name, (0, -1, 0), a0=1.0, a1=1.0, uv1=[(4.0, 2.0)] * 4, uv2=[(2.8, 2.0)] * 4)
        objs.append(make_object(f'warm_quad_{name}', g, coll, mats))
    objs = [o for o in objs if o is not None]
    path = os.path.join(out_dir, 'town_parts.glb')
    export(path, objs)
    print(f'parts: {len(objs)} objects, {os.path.getsize(path) // 1024} KiB -> {path}')


# ============================================================================= main

def parse_args():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    opt = dict(tiles=None, far=False, parts=False, render=None, out=OUT_DEFAULT, check=False)
    it = iter(argv)
    for a in it:
        if a == '--tiles':
            opt['tiles'] = next(it)
        elif a == '--check':
            opt['check'] = True
        elif a == '--far':
            opt['far'] = True
        elif a == '--parts':
            opt['parts'] = True
        elif a == '--render':
            opt['render'] = next(it)
        elif a == '--out':
            opt['out'] = next(it)
        else:
            sys.exit(f'unknown argument {a}')
    return opt


def tile_list(spec):
    built = {tuple(t) for t in TILES['built']}
    if not spec:
        return sorted(built)
    parts_ = spec.split(',')
    i0, i1 = (int(v) for v in parts_[0].split('-')) if '-' in parts_[0] else (int(parts_[0]), int(parts_[0]))
    if len(parts_) > 1:
        j0, j1 = (int(v) for v in parts_[1].split('-')) if '-' in parts_[1] else (int(parts_[1]), int(parts_[1]))
    else:
        j0, j1 = 0, TILES['rows'] - 1
    return sorted(t for t in built if i0 <= t[0] <= i1 and j0 <= t[1] <= j1)


def main():
    global FEAT, BORDER
    opt = parse_args()
    k16.clear_scene()
    coll = bpy.data.collections.new('TOWN')
    bpy.context.scene.collection.children.link(coll)
    setup_heights()
    LAKE.apply(TOWN, sys.modules[__name__] if __name__ in sys.modules else types.SimpleNamespace(**globals()))
    LAKE.init_geo()
    SANDS.init(sys.modules[__name__] if __name__ in sys.modules else types.SimpleNamespace(**globals()))
    BORDER = site_border()
    setup_roads()
    if opt['check']:
        # the statistics of the road model inside the polygon of the owner (AGENTS.md 2j: --check)
        ROADS.report(region=lambda X, Z: RM.poly_inside(POLY, X, Z) & ~in_site(X, Z), title='roads')
        return
    FEAT = Features()
    water_levels()
    for b in TOWN['buildings']:
        if b['type'] and 'rect' not in b:
            b['rect'] = list(min_rect(b['pts']))
    os.makedirs(opt['out'], exist_ok=True)
    if opt['parts']:
        T = k16.make_textures()
        textures(T)
        full = dict(k16.MATDEF)
        k16.MATDEF.clear()
        k16.MATDEF.update({n_: full[n_] for n_ in MATDEF})
        mats = k16.make_materials(T)
        k16.MATDEF.update(full)
        parts(coll, mats, opt['out'])
        for m in list(mats.values()):
            bpy.data.materials.remove(m)
    mats = bare_materials(MATDEF)
    tiles = tile_list(opt['tiles']) if opt['tiles'] else ([] if (opt['far'] or opt['parts']) else tile_list(None))
    t0 = time.time()
    for (i, j) in tiles:
        build_tile(i, j, coll, mats, opt['out'], opt['render'])
    if tiles:
        print(f'{len(tiles)} tiles in {time.time() - t0:.0f} s')
    if opt['far']:
        far_layer(coll, mats, opt['out'])
        write_meta()
        # the water levels go back to town.json
        fresh = json.load(open(os.path.join(TOWN_DIR, 'town.json'), encoding='utf-8'))
        lv = {w['id']: w['level'] for w in TOWN['water']}
        for w in fresh['water']:
            w['level'] = lv.get(w['id'])
        json.dump(fresh, open(os.path.join(TOWN_DIR, 'town.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
