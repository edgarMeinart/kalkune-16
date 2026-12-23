"""The site of Kalkūnes iela 14, 16, 18, 20 and 22 for build_k16.py: the ground, the roads and house 20.

Coordinates: the game frame of AGENTS.md (x along house 16, z = plan depth). Blender X = x, Blender Y = -z.

Sources: OpenStreetMap (data/k18/osm_buildings.json, osm_site.json), the Esri World Imagery tiles of zoom 20
(the satellite image) and the laser scan of LĢIA (data/ground.json, tools/extract_ground.py). The numbers of the
roads are read from the satellite image, in metres.

The ground (`levels`, `ground`). The laser scan gives the height of the ground at each metre of the site. Each house
stands at the height of the scan at the pads in front of its porches: the street level of house 16 is the mean
height of the scan at its 4 pads, and game y 0 (the 1st floor of house 16) is 0.96 m above it. Near a house (its
`platform`) the ground is the street level of the house, as its build script makes it (porches, pads, aprons, light
wells, benches). Within BLEND metres round a platform the ground goes over to the scan.

House 20 has the project of house 16 (owner). The build makes no new mesh for it: each object of house 16 gets a
linked copy (the same mesh, thus no more data in k16.glb) with the transform of house 20 (`matrix`). The static cells
of the copy have the block names K6..K9 for the sections A..D (solid__K6_F2, ...): the game handles them as the cells
of house 18 (no holes, no collapse).
"""
import json
import math
import os
import re

import importlib.util

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.geometry import delaunay_2d_cdt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# the road model (profiles, nodes, fillets, decks) that the site and the town share (blender/roads.py)
_spec = importlib.util.spec_from_file_location('roads', os.path.join(ROOT, 'blender', 'roads.py'))
ROADS_MOD = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ROADS_MOD)
# the ground of the quarter at Jubilejas iela (kv_site.py)
_spec = importlib.util.spec_from_file_location('kv_site', os.path.join(ROOT, 'blender', 'kv_site.py'))
KV = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(KV)

# House 20. A point of house 16 (x_w along the house from the end of section A, plan y from the entrance facade, height)
# is at the game point (K20_X, K20_Y, K20_Z) + the same vector turned by K20_YAW about the vertical axis (three.js
# rotation.y, Blender rotation about Z).
# The satellite image shows the 4 entrance canopies of house 20 on its north-east side, 16 m apart. Their centres
# (x_w 8, 24, 40, 56; 1.3 m in front of the facade) give the place and the angle. The footprint of OpenStreetMap has
# the same angle (41.1°), 2 to 3 m from this place: it follows the roof, and the image shows a roof displaced.
# K20_Y comes from the laser scan (`levels`).
K20_X, K20_Z = 100.6, 115.5
K20_Y = 0.0
K20_YAW = math.radians(41.0)
K20_BLOCK = {'A': 'K6', 'B': 'K7', 'C': 'K8', 'D': 'K9'}

GROUND = (-240.0, -240.0, 304.0, 240.0)      # game x0, z0, x1, z1
HOUSE = (-0.3, -0.3, 64.3, 10.1)             # the ground is open over the basement of house 16 (and of house 20)

# The ground of the laser scan (tools/extract_ground.py): absolute heights on a grid of the game frame.
SCAN = json.load(open(os.path.join(ROOT, 'data', 'ground.json'), encoding='utf-8'))
STREET16 = -0.96            # the street level of house 16 (EL['ground'])
# The platform of house 16 and of house 20, in the frame of the house: the apron, the porches, the pads, the drive
# and the street lamps behind it (plan y -12.6).
PLATFORM16 = (-1.5, -13.3, 65.5, 11.3)
BLEND = 8.0                 # metres from a platform to the ground of the scan
# The grid nodes that the game gets (k16_meta.json `ground`): the crater map of terrain.js (X0, Z0, NX × CELL,
# NZ × CELL). The server has a copy (data/ground.json of the server).
CRATER_MAP = (-100, -92, 192, 164)      # the whole site: craters at the 5 houses (house 22 at x -86..-42)
# Distance between the vertices of the ground mesh: 1 m on the crater map (the crater mesh of the game meets the
# ground there), 2 m in the rectangles of NEAR (the houses; the water tower of Randene, build_randene.py
# GROUND_GRID), 8 m beyond.
NEAR = [(-110.0, -130.0, 200.0, 170.0), (-200.0, 110.0, -130.0, 180.0), (-114.0, -238.0, 56.0, -90.0), (56.0, -238.0, 302.0, -130.0)]
# The dirt track from the road in front of house 14 to the gate of the water tower (OpenStreetMap, data/randene/
# osm_tower.json): track 716932385 from the road, track 716932426 to the junction north-west of the tower, the drive
# 716932427 to the tower; its last point is the gate (build_randene.py).
TRACK_WT = [(-21.16, -10.1), (-45.45, -10.03), (-74.73, -13.97), (-81.87, -13.08), (-86.25, -9.54), (-90.49, 15.97),
            (-99.19, 35.16), (-102.65, 47.48), (-102.69, 62.78), (-102.37, 78.39), (-120.31, 155.05), (-115.46, 161.61),
            (-142.57, 158.08)]
TRACK_W = 3.5
# The dirt road south of the park behind house 16 (OpenStreetMap track 716932426, the east branch from the junction
# north-west of the water tower to the border of the site; its last point is 0.1 m outside the site on the line to
# (129.01, 265.74), as the first point of Kalkūnes iela) and the path from the north-west end of the parking place of
# house 20 (the end of TRACK) along the south edge of the park to this road (the satellite image). Section 2k.
TRACK_PARK = [(-115.46, 161.61), (-87.64, 167.56), (7.59, 169.70), (25.82, 176.38), (40.39, 186.33), (100.33, 240.10)]
PATH_PARK = [(67.0, 134.5), (56.4, 151.5), (47.1, 170.8), (40.39, 186.33)]
TILE = 64.0                 # the ground goes to the game in tiles of this size (frustum culling)

H = None                    # the ground of the game: game heights on the nodes of the scan grid (`levels`)
LEVELS = {}
MODEL = None                # the road model of the site (`levels`): its fillets go into the ground mesh
WAYS = None                 # [(pts, width, cls, surface)] of the roads of the site that are lines (`ways`; `levels` fills it)

# The parking place in front of house 20 and the track from its north-west end, in the frame of house 20
# (x along the house, plan depth z; z < 0 is in front of the entrance facade).
LOT = [(-1.0, -10.0), (-1.0, -16.0), (3.0, -17.2), (11.0, -18.5), (19.0, -19.8), (24.5, -22.0), (33.3, -23.8), (41.4, -27.2),
       (51.2, -30.8), (55.8, -27.6), (63.8, -26.9), (64.5, -19.5), (65.5, -10.0)]
TRACK = [(-37.0, -13.0), (-24.0, -13.0), (-24.0, -10.75), (0.0, -10.75), (0.0, -5.75), (-24.0, -5.75), (-24.0, -2.5), (-37.0, -2.5)]


def matrix():
    """House 16 -> house 20, in Blender coordinates."""
    return Matrix.Translation((K20_X, -K20_Z, K20_Y)) @ Matrix.Rotation(K20_YAW, 4, 'Z')


def at20(x, z):
    """A point of the frame of house 20 -> game (x, z)."""
    c, s = math.cos(K20_YAW), math.sin(K20_YAW)
    return (K20_X + x * c + z * s, K20_Z - x * s + z * c)


def local20(x, z):
    """Game (x, z) -> the frame of house 20 (numpy arrays or numbers)."""
    c, s = math.cos(K20_YAW), math.sin(K20_YAW)
    dx, dz = x - K20_X, z - K20_Z
    return dx * c - dz * s, dx * s + dz * c


def rect(x0, z0, x1, z1):
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


# ----------------------------------------------------------------------------- ground heights

def bilinear(grid, x, z):
    """The grid (heights on the nodes of the scan grid) at game points (x, z): bilinear, clamped at the edges. The game
    (terrain.js `baseY`) and the server (`ground_y`) sample k16_meta.json `ground` in the same way."""
    fx = np.clip((np.asarray(x, np.float64) - SCAN['x0']) / SCAN['cell'], 0, SCAN['nx'] - 1.000001)
    fz = np.clip((np.asarray(z, np.float64) - SCAN['z0']) / SCAN['cell'], 0, SCAN['nz'] - 1.000001)
    i, k = np.floor(fx).astype(int), np.floor(fz).astype(int)
    tx, tz = fx - i, fz - k
    return (grid[k, i] * (1 - tx) + grid[k, i + 1] * tx) * (1 - tz) + (grid[k + 1, i] * (1 - tx) + grid[k + 1, i + 1] * tx) * tz


def height(x, z):
    """The ground of the game at a game point (x, z), after `levels`."""
    return float(bilinear(H, x, z))


def _rect_dist(rects, x, z):
    d = np.full(np.shape(x), np.inf)
    for x0, z0, x1, z1 in rects:
        d = np.minimum(d, np.hypot(np.maximum(np.maximum(x0 - x, 0), x - x1), np.maximum(np.maximum(z0 - z, 0), z - z1)))
    return d


def _weight(d):
    t = np.clip(d / BLEND, 0, 1)
    return 1 - t * t * (3 - 2 * t)


def levels(k, k18, k14, wt, k22):
    """Puts the 5 houses and the water tower on the ground of the laser scan and makes the ground of the game (H).
    Sets K20_Y (the game height of the 1st floor of house 20), k18.DZ (the game height of the level 0.00 of house 18),
    k14.DZ (the game height of the 1st floor of house 14), wt.DY (the game height of the ground of the water tower:
    the median of the scan in its fenced yard) and k22.DY (the game height of the ground at the street doors of house
    22)."""
    global H, K20_Y, MODEL
    raw = np.fromfile(os.path.join(ROOT, 'data', SCAN['file']), '<i2').reshape(SCAN['nz'], SCAN['nx']) / 1000.0 + SCAN['base']

    def ground_at(rects, to_world=None):
        """Median height of the scan on each rectangle (game, or the frame of `to_world`)."""
        out = []
        for x0, z0, x1, z1 in rects:
            xs, zs = np.meshgrid(np.arange(x0 + 0.1, x1, 0.25), np.arange(z0 + 0.1, z1, 0.25))
            if to_world:
                xs, zs = to_world(xs, zs)
            out.append(float(np.median(bilinear(raw, xs, zs))))
        return out

    pads16 = []
    for sec in k.SECTIONS:
        X0, X1, Y0, Y1 = k.entrance_pad(sec)
        pads16.append((X0, -Y1, X1, -Y0))
    c, s = math.cos(K20_YAW), math.sin(K20_YAW)
    on16 = ground_at(pads16)
    on20 = ground_at(pads16, lambda x, z: (K20_X + x * c + z * s, K20_Z - x * s + z * c))
    on18 = ground_at([(X0, -Y1, X1, -Y0) for X0, X1, Y0, Y1 in k18.pads()])
    on14 = ground_at([(X0, -Y1, X1, -Y0) for X0, X1, Y0, Y1 in k14.pads()])
    onwt = ground_at([tuple(wt.FENCE)])
    on22 = ground_at(k22.pads())
    street16, street20, street18, street14, street22 = (sum(v) / len(v) for v in (on16, on20, on18, on14, on22))
    f1 = street16 - STREET16                    # the absolute height of game y 0
    assert abs(f1 - KV.F1) < 0.006, f'kv_site.py F1 {KV.F1}, now {f1:.3f}'
    K20_Y = round(street20 - street16, 3)
    k18.DZ = round(street18 - f1 - k18.GROUND, 3)
    k14.DZ = round(street14 - f1 - k14.GROUND, 3)
    wt.DY = round(onwt[0] - f1, 3)
    k22.DY = round(street22 - f1, 3)
    LEVELS.update(f1=round(f1, 3), k20=K20_Y, k18=k18.DZ, k14=k14.DZ, wt=wt.DY, k22=k22.DY)
    fmt = lambda v: ' '.join(f'{x:.2f}' for x in v)
    print(f'ground: house 16 pads {fmt(on16)}; 1st floor of house 16 at {f1:.2f} m (LAS-2000.5)')
    print(f'ground: house 20 pads {fmt(on20)}; its 1st floor at game y {K20_Y:+.2f}')
    print(f'ground: house 18 pads {fmt(on18)}; its level 0.00 at game y {k18.DZ:+.2f} (1st floor {k18.FLOOR["F1"] + k18.DZ:+.2f})')
    print(f'ground: house 14 pads {fmt(on14)}; its 1st floor at game y {k14.DZ:+.2f} (roof {k14.ROOF_TOP + k14.DZ + f1:.2f} m)')
    print(f'ground: water tower yard {fmt(onwt)}; its ground at game y {wt.DY:+.2f} (top of the concrete {wt.HOOD[4] + wt.DY + f1:.2f} m)')
    print(f'ground: house 22 street doors {fmt(on22)}; its ground at game y {k22.DY:+.2f} (roof {k22.G.ROOF + k22.DY + f1:.2f} m)')

    xs = SCAN['x0'] + np.arange(SCAN['nx']) * SCAN['cell']
    zs = SCAN['z0'] + np.arange(SCAN['nz']) * SCAN['cell']
    X, Z = np.meshgrid(xs, zs)
    T = raw - f1
    lx, lz = local20(X, Z)
    houses = [(_weight(_rect_dist([PLATFORM16], X, Z)), STREET16),
              (_weight(_rect_dist([PLATFORM16], lx, lz)), K20_Y + STREET16),
              (_weight(_rect_dist(k18.platform(), X, Z)), k18.GROUND + k18.DZ),
              (_weight(_rect_dist(k14.platform(), X, Z)), k14.GROUND + k14.DZ),
              (_weight(_rect_dist(wt.platform(), X, Z)), wt.DY),
              (_weight(_rect_dist(k22.platform(), X, Z)), k22.DY)]
    W = sum(w for w, _ in houses)
    grid = T + sum(w * (p - T) for w, p in houses) / np.maximum(1.0, W)
    # the roads of the site on the relief (roads.py): a smooth profile along each road, flat across, the ground
    # beside it blends to the terrain; the platforms of the houses are in `grid` already
    R = ROADS_MOD
    model_ways = [R.Way(pts, width, cls, surface, name=f'{cls} {pts[0]}') for pts, width, cls, surface in ways(k18, k14, wt, k22)]
    MODEL = R.RoadModel(model_ways, terrain=lambda px, pz: bilinear(grid, px, pz))
    grid = MODEL.height(X, Z, grid)
    MODEL.report(title='site roads')
    grid = k.GAR.level(grid, X, Z)              # the ground under the floors of the garages (build_garages.py)
    grid = k.POND.carve(grid, X, Z)            # the basin of the pond in the yard of house 16 (build_pond.py)
    H = np.round(grid * 1000) / 1000           # mm, as in k16_meta.json


def ground_meta():
    """The ground of the game on the crater map (k16_meta.json `ground`): `h` = heights in mm, one row of nx values
    for each z; `f1` = the absolute height (LAS-2000.5) of game y 0."""
    x0, z0, x1, z1 = CRATER_MAP
    i0, k0 = round((x0 - SCAN['x0']) / SCAN['cell']), round((z0 - SCAN['z0']) / SCAN['cell'])
    nx, nz = round((x1 - x0) / SCAN['cell']) + 1, round((z1 - z0) / SCAN['cell']) + 1
    sub = H[k0:k0 + nz, i0:i0 + nx]
    return dict(x0=x0, z0=z0, cell=SCAN['cell'], nx=nx, nz=nz, f1=LEVELS['f1'],
                h=[int(v) for v in np.round(sub * 1000).ravel()])


def ground_grid(rect, cell):
    """The ground of the game on a game rectangle (x0, z0, x1, z1), in the form of `ground_meta` (heights in mm, one row
    of nx values for each z), with nodes `cell` metres apart."""
    x0, z0, x1, z1 = rect
    nx, nz = round((x1 - x0) / cell) + 1, round((z1 - z0) / cell) + 1
    xs, zs = np.meshgrid(x0 + np.arange(nx) * cell, z0 + np.arange(nz) * cell)
    return dict(x0=x0, z0=z0, cell=cell, nx=nx, nz=nz, h=[int(v) for v in np.round(bilinear(H, xs, zs) * 1000).ravel()])


# ----------------------------------------------------------------------------- roads and ground mesh

def strip(points, width):
    """A road of this width along a line: one quad for each part of the line and a 12-sided disc at each bend."""
    h = width / 2
    out = []
    for (ax, az), (bx, bz) in zip(points, points[1:]):
        l = math.hypot(bx - ax, bz - az)
        nx, nz = (az - bz) / l * h, (bx - ax) / l * h
        out.append([(ax + nx, az + nz), (bx + nx, bz + nz), (bx - nx, bz - nz), (ax - nx, az - nz)])
    r = h / math.cos(math.pi / 12)
    for x, z in points[1:-1]:
        out.append([(x + r * math.cos(i * math.pi / 6), z + r * math.sin(i * math.pi / 6)) for i in range(12)])
    return out


def roads_k14(k14, z0, z1):
    """The roads at house 14. From OpenStreetMap (data/k18/osm_site.json): the road in front of its entrances, from
    the drive of house 16 to the junction at its north end (way 716932374); from the junction the road to Kalkūnes
    iela (way 716932373), the road to the garages (ways 716932386, 716932423), the road to the west (way 1299059456)
    and the drive past the end of the house to house 12 (way 716932420); the path behind the house (way 716932422).
    From the satellite image: the round corner at the drive of house 16, the parking place on the west side of the
    road and the wide asphalt of the junction."""
    a, b = k14.ROAD
    corner = (b + 6.0, z0 - 6.0)
    out = [
        rect(a, -82.0, b, z1),
        [(b, z0)] + [(corner[0] + 6.0 * math.cos(math.radians(t)), corner[1] + 6.0 * math.sin(math.radians(t))) for t in range(90, 181, 15)],
        [(a, -64.0), (-31.0, -60.0), (-31.5, -42.0), (-28.0, -38.0), (a, -36.0)],
        [(b, -82.0), (-17.0, -70.0), (a, -66.0), (-40.0, -69.0), (-46.0, -73.0), (-46.0, -80.0), (-30.0, -82.0)],
    ]
    return out


def ways(k18, k14, wt, k22):
    """The roads of the site that are lines: [(game points, width, class of roads.py PROFILE, surface)]. The asphalt:
    the roads at house 14 (see roads_k14), the road from the parking place of house 20 to the junction (way
    716932375), the road from the junction to the street (way 716932374) and Kalkūnes iela (way 1298791183; its first
    point is 0.1 m outside the site, on the line of the road: the town road meets it at the border). The dirt: the
    track to the water tower (TRACK_WT, to its gate), the paths in its fenced yard (build_randene.py `paths`), the
    paths from the track to house 22 (build_k22.py `paths`), the dirt road south of the park behind house 16
    (TRACK_PARK) and the path from the parking place of house 20 to it (PATH_PARK)."""
    global WAYS
    if WAYS is not None:
        return WAYS
    z0 = -k18.DRIVE[1]
    gx, gz = wt.GATE_MID
    A, D = 'asphalt', 'dirt'
    WAYS = [
        ([(-21.3, -81.6), (-2.4, -113.0), (29.3, -158.1), (37.3, -167.4), (45.9, -176.0), (55.9, -185.2)], 5.0, 'street', A),
        ([(-46.0, -76.5), (-58.4, -77.8), (-96.8, -84.4)], 4.5, 'service', A),
        ([(-17.0, -75.0), (7.0, -71.6), (12.0, -70.8), (33.9, -87.0)], 4.0, 'service', A),
        ([(7.0, -71.6), (6.4, -40.0), (5.6, z0)], 1.5, 'path', A),
        ([at20(53.0, -28.0), (145.2, -9.1)], 4.5, 'service', A),
        ([(145.2, -9.1), (173.4, -45.0)], 5.0, 'street', A),
        ([(10.2, -240.1), (12.8, -236.9), (56.4, -184.9), (94.1, -139.7), (173.4, -45.0), (265.0, 62.8), (318.6, 128.4)], 6.5, 'main', A),
        (TRACK_WT + [(gx + 0.6, gz)], TRACK_W, 'track', D),
        (TRACK_PARK, TRACK_W, 'track', D),
        (PATH_PARK, 1.4, 'path', D),
    ]
    WAYS += KV.SITE_WAYS                        # the quarter at Jubilejas iela (kv_site.py)
    WAYS += [(line, 1.4, 'path', D) for line in wt.paths()]
    WAYS += [(line, width, 'track' if width >= 3 else 'path', D) for line, width in k22.paths()]
    return WAYS


def roads(k18, k14):
    """The asphalt of the site: polygons of game (x, z). They can overlap."""
    z0, z1 = -k18.DRIVE[1], -k18.DRIVE[0]
    r0, r1 = k18.ROAD
    out = roads_k14(k14, z0, z1) + [
        rect(k14.ROAD[0], z0, 148.0, z1),           # the drive in front of house 16, on to the junction (way 716932374)
        rect(r0, z1 - 0.5, r1, 86.0),               # the road between houses 16 and 18 (way 716932375)
        rect(64.5, 59.0, r0 + 0.5, 86.0),           # the parking place at the end of this road
        rect(r1 - 0.5, 82.0, 107.0, 85.0),          # the path past the end of house 18 to the parking place of house 20
        [at20(*p) for p in rect(-1.0, -11.75, 65.5, -5.75)],     # the drive in front of house 20, as at house 16
        [at20(*p) for p in LOT],
        [at20(*p) for p in TRACK],
    ]
    for pts, width, cls, surface in WAYS:
        if surface == 'asphalt':
            out += strip(pts, width)
    return out


def tracks(wt, k22):
    """The dirt of the site: polygons of game (x, z). The track to the water tower (TRACK_WT, to its gate), the
    paths in its fenced yard (build_randene.py `paths`), the paths from the track to house 22 (build_k22.py
    `paths`), the road south of the park (TRACK_PARK) and the path to it (PATH_PARK)."""
    out = []
    for pts, width, cls, surface in WAYS:
        if surface == 'dirt':
            out += strip(pts, width)
    return out


def _inside(poly, x, y):
    """Points (numpy arrays x, y) inside the polygon."""
    hit = np.zeros(np.shape(x), bool)
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        if ay == by:
            continue
        cross = ((ay > y) != (by > y)) & (x < ax + (y - ay) / (by - ay) * (bx - ax))
        hit ^= cross
    return hit


def _in_any(polys, x, y):
    out = np.zeros(np.shape(x), bool)
    for p in polys:
        px, py = [q[0] for q in p], [q[1] for q in p]
        near = (x >= min(px)) & (x <= max(px)) & (y >= min(py)) & (y <= max(py))
        if near.any():
            out[near] |= _inside(p, x[near], y[near])
    return out


def _mesh_points(holes):
    """Blender (X, Y) of the grid nodes that become vertices of the ground mesh."""
    xs = SCAN['x0'] + np.arange(SCAN['nx']) * SCAN['cell']
    zs = SCAN['z0'] + np.arange(SCAN['nz']) * SCAN['cell']
    X, Z = np.meshgrid(xs, zs)
    within = lambda r: (X >= r[0]) & (X <= r[2]) & (Z >= r[1]) & (Z <= r[3])
    xi, zi = np.round(X).astype(int), np.round(Z).astype(int)
    near = np.zeros(X.shape, bool)
    for r in NEAR:
        near |= within(r)
    step = np.where(within(CRATER_MAP), 1, np.where(near, 2, 8))
    keep = (xi % step == 0) & (zi % step == 0)
    keep &= (X > GROUND[0]) & (X < GROUND[2]) & (Z > GROUND[1]) & (Z < GROUND[3])
    bx, by = X[keep], -Z[keep]
    keep2 = ~_in_any(holes, bx, by)
    return [Vector((x, y)) for x, y in zip(bx[keep2], by[keep2])]


# The bay edges and returns in views 7 and 17–18. Keep the 1 m height field
# intact. The paving is an input to the ground triangulation, never a decal.
def _arc(x, z, r, a, b):
    return [(x + r * math.cos(t), z + r * math.sin(t))
            for t in (math.radians(a + (b - a) * i / 8) for i in range(9))]


# From the west turn to the lawn at D, then around the end of the house.
_WEST = [(-24.3, -5.75), (-18.0, -0.75)] + _arc(-5.3, -1.65, 0.9, 90, 0) + [(-4.4, -4.95)]
_WEST += _arc(-3.6, -4.95, 0.8, 180, 270)[1:]
_END = _arc(68.0, -1.75, 4.0, -90, 0) + [(72.0, 9.55)] + _arc(70.8, 9.55, 1.2, 0, 90)[1:]
_END += _arc(67.75, 11.6, 0.85, -90, -180) + [(66.9, 58.2), (64.5, 59.0), (64.5, 86.0)]
_WALK = _arc(80.5, -3.25, 2.5, -90, -180) + [(78.0, 80.0)]


def _drive_paving():
    return [_WEST, _END[:9] + [(72.0, -5.75)], _END[9:] + [(72.0, 86.0)], _WALK + [(79.45, 80.0), (79.45, -2.0), (82.0, -5.75)]]


def _stones(k, g, path, gaps=()):
    """Short concrete units with open joints. Mitre the ends at bends."""
    line = np.asarray(path)
    delta = np.diff(line, axis=0)
    lengths = np.linalg.norm(delta, axis=1)
    sides = delta[:, ::-1] * [-1, 1] / lengths[:, None]
    bisector = (sides[1:] + sides[:-1]) / 2
    offsets = np.vstack((sides[0], bisector / (bisector ** 2).sum(axis=1)[:, None], sides[-1])) * 0.072
    for i, length in enumerate(lengths):
        count = max(1, round(length))
        for j in range(count):
            center = line[i] + delta[i] * ((j + 0.5) / count)
            if any(lo - 0.5 <= center[1] <= hi + 0.5 for lo, hi in gaps):
                continue
            # A few settled stones and chipped ends, a maximum upstand of 5 cm.
            seed = math.sin(42.4 * center[0] + 8.2 * center[1])
            top = 0.047 - 0.018 * max(0, seed) ** 6
            ends = []
            for t in (j / count + 0.009 / length, (j + 1) / count - 0.009 / length):
                p = line[i] + delta[i] * t
                n = offsets[i] * (1 - t) + offsets[i + 1] * t
                ends.append([p - n, p + n])
            corners = [ends[0][0], ends[1][0], ends[1][1], ends[0][1]]
            k.hexa(g, [(x, -z, height(x, z) + h) for h in (-0.08, top) for x, z in corners], 'curb')


def ground(k, k18, k14, wt, k22):
    """The ground of the site: grass, asphalt, dirt, the mud of the pond and the leaf litter of the park (build_park.py)
    in one surface on the heights of `levels`, without overlaps (two faces in one plane flicker), open over the
    basements of the 4 houses, in tiles of TILE metres (solid__K0_<i>_<j>). The curbs of the two drives stand on it
    (in the last tile object)."""
    blender = lambda poly: [(x, -z) for x, z in poly]
    holes = [rect(*HOUSE)] + [rect(X0, -Y1, X1, -Y0) for X0, X1, Y0, Y1 in k18.ground_holes()] + [[at20(*p) for p in rect(*HOUSE)]]
    holes = [blender(p) for p in holes + k14.ground_holes() + k22.ground_holes() + KV.holes()]
    paved = [blender(p) for p in roads(k18, k14) + _drive_paving() + [f['poly'] for f in MODEL.fillets if f['surface'] == 'asphalt']]
    dirty = [blender(p) for p in tracks(wt, k22) + [KV.YARD] + k.POND.paths(k) + [f['poly'] for f in MODEL.fillets if f['surface'] != 'asphalt']]
    muddy = [blender(k.POND.mud_poly(k))]          # the floor of the pond basin: mud and fallen leaves (build_pond.py)
    bare = [blender(p) for p in k.GAR.dirt()]      # the trodden soil between the garages (build_garages.py)
    leafy = [blender(p) for p in k.PARK.floor()]   # the leaf litter under the canopy of the park (build_park.py)
    outer = blender(rect(*GROUND))
    verts, faces = [], []
    for poly in [outer] + holes + paved + dirty + muddy + leafy + bare:
        pts = [Vector(p) for p in poly]
        if sum(a.x * b.y - b.x * a.y for a, b in zip(pts, pts[1:] + pts[:1])) < 0:
            pts.reverse()
        faces.append(list(range(len(verts), len(verts) + len(pts))))
        verts += pts
    verts += _mesh_points(holes)
    out_verts, _, out_faces, *_ = delaunay_2d_cdt(verts, [], faces, 1, 1e-4)
    V = np.array([(v.x, v.y) for v in out_verts])
    Hv = bilinear(H, V[:, 0], -V[:, 1])
    cx = np.array([V[f, 0].mean() for f in out_faces])
    cy = np.array([V[f, 1].mean() for f in out_faces])
    keep = _inside(outer, cx, cy) & ~_in_any(holes, cx, cy)
    asphalt = _in_any(paved, cx, cy)
    dirt = _in_any(dirty, cx, cy)
    mud = ~asphalt & ~dirt & _in_any(muddy, cx, cy)
    litter = ~asphalt & ~dirt & ~mud & _in_any(leafy, cx, cy)
    soil = ~asphalt & ~dirt & _in_any(bare, cx, cy)
    # distance of each vertex to the nearest border of two surfaces (grass / asphalt / dirt / mud / litter), in the
    # vertex colour: min(d / 2 m, 1). autumn.js blends a soft verge there. Border points each 0.2 m in a KD tree.
    from mathutils.kdtree import KDTree
    mid = np.where(asphalt, 0, np.where(dirt, 1, np.where(mud, 3, np.where(litter, 4, np.where(soil, 5, 2)))))
    edge = {}
    for fi in np.nonzero(keep)[0]:
        f = list(out_faces[fi])
        for a, b in zip(f, f[1:] + f[:1]):
            edge.setdefault((min(a, b), max(a, b)), set()).add(int(mid[fi]))
    samples = []
    for (a, b), s in edge.items():
        if len(s) > 1:
            n = max(1, int(math.ceil(math.hypot(*(V[b] - V[a])) / 0.2)))
            samples.extend(V[a] + (V[b] - V[a]) * (t / n) for t in range(n + 1))
    dist = np.full(len(V), 2.0)
    if samples:
        tree = KDTree(len(samples))
        for i, p in enumerate(samples):
            tree.insert((p[0], p[1], 0.0), i)
        tree.balance()
        for i in range(len(V)):
            dist[i] = tree.find((V[i, 0], V[i, 1], 0.0))[2]
    tiles = {}
    for fi in np.nonzero(keep)[0]:
        f = list(out_faces[fi])
        if (V[f[1], 0] - V[f[0], 0]) * (V[f[2], 1] - V[f[0], 1]) - (V[f[2], 0] - V[f[0], 0]) * (V[f[1], 1] - V[f[0], 1]) < 0:
            f.reverse()
        key = (int((cx[fi] - GROUND[0]) // TILE), int((-cy[fi] - GROUND[1]) // TILE))
        if key not in tiles:
            g = k.Geo()
            g.smooth = True
            g.C = []
            tiles[key] = (g, {})
        g, index = tiles[key]
        mat = 'asphalt' if asphalt[fi] else 'dirt' if dirt[fi] else 'pond_mud' if mud[fi] else 'park_floor' if litter[fi] else 'gar_dirt' if soil[fi] else 'grass'
        pts = [(V[i, 0], V[i, 1], Hv[i]) for i in f]
        for i, p in zip(f, pts):
            if i not in index:
                index[i] = len(g.V)
                g.V.append(p)
                g.C.append(min(dist[i] / 2.0, 1.0))
        g.F.append(tuple(index[i] for i in f))
        g.UV.extend(k.auto_uv(pts, (0, 0, 1), mat))
        g.M.append(mat)
    out = [(f'solid__K0_{i}_{j}', g) for (i, j), (g, _) in sorted(tiles.items())]
    # the curbs between the pads of the entrances and the drives
    curbs = k.Geo()
    d = k18.DRIVE[0]
    _stones(k, curbs, _WEST + _END)
    _stones(k, curbs, _WALK, [(-y1, -y0) for x0, _, y0, y1 in k18.pads() if x0 == k18.ROAD[1]])
    _stones(k, curbs, _arc(-12.3, -17.75, 6, 180, 90) + [(4.8, -11.75)])
    _stones(k, curbs, [(6.4, -11.75), (64.0, -11.75)])
    M = matrix()
    G = STREET16
    k.hexa(curbs, [tuple(M @ Vector((x, y, z))) for z in (G - 0.05, G + 0.05) for x, y in ((-1.0, d - 0.15), (65.5, d - 0.15), (65.5, d), (-1.0, d))], 'curb')
    out.append(('solid__K0_curbs', curbs))
    print('ground', len(out) - 1, 'tiles,', sum(len(g.F) for _, g in out), 'faces')
    return out


# ----------------------------------------------------------------------------- house 20

def copy_house(k, coll, cells, doors, panes, props):
    """House 20: a linked copy of each object of house 16. `cells` = its static objects, `doors` = its door objects,
    `panes` = the number of its panes (the first entries of k.PANES; their objects are pane__<i>), `props` = its
    Poly Haven models. The panes of the copy go to the end of k.PANES."""
    M = matrix()
    door_name = lambda name: 'door_K20_' + name[len('door_'):]

    def copy(src, name, parent=None):
        ob = bpy.data.objects.new(name, src.data)
        for key in src.keys():
            ob[key] = src[key]
        if parent is None:
            ob.matrix_world = M @ src.matrix_basis
        else:
            ob.parent = parent      # the pane of a door leaf: at the hinge, as in house 16
        ob.hide_render = src.hide_render
        coll.objects.link(ob)
        return ob

    for ob in cells:
        copy(ob, 'col__K20' if ob.name == 'col' else re.sub(r'__([A-D])_', lambda m: f'__{K20_BLOCK[m.group(1)]}_', ob.name))
    twin = {ob.name: copy(ob, door_name(ob.name)) for ob in doors}
    for i in range(panes):
        pane = k.PANES[i]
        src = bpy.data.objects[f'pane__{i}']
        name = f'pane__{len(k.PANES)}'
        if pane['door']:
            k.DOOR_HINGE[door_name(pane['door'])] = k.DOOR_HINGE[pane['door']]      # pane_meta: the pane in the frame of its door
            k.PANES.append(dict(pane, door=door_name(pane['door'])))
            copy(src, name, twin[pane['door']])
        else:
            k.PANES.append(dict(pane, pts=[tuple(M @ Vector(p)) for p in pane['pts']]))
            copy(src, name)
    for ob in props:
        copy(ob, 'prop_K20_' + ob.name[len('prop_'):])


def meta():
    """Data of house 20 for the game (k16_meta.json, key `k20`): the game point of the corner (x_w 0, plan y 0, 1st
    floor) of section A and the turn about the vertical axis. All other data of the house are the data of house 16."""
    return dict(name='Kalkūnes iela 20', x=K20_X, y=K20_Y, z=K20_Z, yaw=round(K20_YAW, 5))


# ----------------------------------------------------------------------------- trees

# The spawn bands of the server (kalkune-16-server src/game.rs `YARD`: game x0, z0, x1, z1; a player starts on a 3 m
# grid in them). No tree stands within 1.5 m of them.
SPAWN_BANDS = [(-10.0, -18.0, 74.0, -7.0), (-10.0, 16.0, 74.0, 24.0), (-14.0, -6.0, -7.0, 15.0), (71.0, -6.0, 78.0, 15.0)]
# The 2 zones of the trees: [area (game x0, z0, x1, z1), area left out, least distance between 2 trees (m), period
# of the noise (m), noise threshold, most trees, sink into the ground (m), the weights of the kinds]
TREE_ZONES = {
    'yard': (CRATER_MAP, None, 6.0, 40.0, 0.40, 160, 0.10,
             dict(birch=0.35, linden=0.25, maple=0.20, rowan=0.10, spruce=0.10)),
    'horizon': ((GROUND[0] + 4, GROUND[1] + 4, GROUND[2] - 4, GROUND[3] - 4),
                (CRATER_MAP[0] - 12, CRATER_MAP[1] - 12, CRATER_MAP[2] + 12, CRATER_MAP[3] + 12), 4.5, 70.0, 0.45, 1400, 0.30,
                dict(spruce=0.35, pine=0.25, birch=0.30, linden=0.10)),
}
TREES = dict(kinds=[], list=[])


# June 2026 views 9 and 10 show a rounded flowering crown by the D end,
# and 9 shows a young upright tree in front of the adjacent first-floor window.
# View 16 shows a divided flowering crown beside the last entrance of house 18.
# The kinds represent the visible shapes in October. Species and roots are inferred.
# The random yard generator excludes these strips. Keep the existing low shrub at D.
# Stable ID: kind, game X, game Z, yaw, scale, and optional shape
# (east and north lean per metre of height, crown width and height factors).
# The birch foot is estimated from views 10 and 18; the fit uncertainty is
# several metres. It lies on the grass just east of the drive.
ENTRANCE_TREES = {
    '16_D_corner': ('cherry', 64.52, -1.56, 2.967, .480),
    '16_D_sapling': ('aspen', 60.92, -1.24, 2.094, .290, -.015, .015, .78, 1.02),
    '18_B4_lilac': ('lilac', 81.80, 71.06, 1.920, 1.38, -.055, .025, 1.0, 1.0),
    '18_B5_birch': ('birch', 90.50, -5.20, .460, 1.10, -.035, -.10, 1.0, 1.0),
}


def add_entrance_trees(rows, names, ground):
    """Append landmark instances after the other rows to retain their IDs."""
    for ident, (kind, x, z, yaw, scale, *shape) in ENTRANCE_TREES.items():
        if any((row[1] - x) ** 2 + (row[3] - z) ** 2 < 1.5 ** 2 for row in rows):
            raise ValueError(f'{ident}: check for a duplicate tree')
        rows.append([names.index(kind), x, round(ground(x, z) - .06, 2), z, yaw, scale, *shape])


def _value_noise(rng, area, period):
    """Value noise on a lattice of `period` metres over the game rectangle `area`: (x, z) arrays -> 0..1."""
    x0, z0, x1, z1 = area
    lat = rng.random((int((z1 - z0) / period) + 2, int((x1 - x0) / period) + 2))

    def f(x, z):
        fx, fz = (x - x0) / period, (z - z0) / period
        i, k = np.floor(fx).astype(int), np.floor(fz).astype(int)
        tx, tz = fx - i, fz - k
        tx, tz = tx * tx * (3 - 2 * tx), tz * tz * (3 - 2 * tz)
        return (lat[k, i] * (1 - tx) + lat[k, i + 1] * tx) * (1 - tz) + (lat[k + 1, i] * (1 - tx) + lat[k + 1, i + 1] * tx) * tz
    return f


def place_trees(k, k18, k14, wt, k22):
    """The billboard trees of the site (web/src/trees.js; k16_meta.json `trees`, `trees_meta`). After `levels`: the
    trees stand on the ground of the game. Two zones: the yard (the crater map) and the horizon (the rest of the ground,
    12 m and more from the crater map). Random places with a least distance, where a value noise is high (groups and
    gaps), not within BLEND of a platform (10 m at the water tower; this also keeps the trees from the heaps of a
    collapse), 2.5 m of the asphalt, 2.0 m of the dirt tracks and 1.5 m of the spawn bands of the server, and not in
    the park behind house 16: its trees come from the laser scan (build_park.py `trees`, the zone `park`). The kinds
    are those of web/public/trees/trees.json (blender/build_trees.py), in its order."""
    path = os.path.join(ROOT, 'web', 'public', 'trees', 'trees.json')
    if not os.path.exists(path):
        raise SystemExit(f'{path} is missing: run blender/build_trees.py first')
    if H is None:
        raise RuntimeError('place_trees: call levels() first')
    kinds_table = json.load(open(path, encoding='utf-8'))['kinds']
    names = list(kinds_table)
    rng = np.random.default_rng(2016)
    plats = [PLATFORM16] + [tuple(r) for r in k18.platform() + k14.platform() + k22.platform()]
    wt_plats = [tuple(r) for r in wt.platform()]
    paved, dirty = roads(k18, k14), tracks(wt, k22) + k.POND.paths(k)
    ring = [(0.0, 0.0)] + [(math.cos(a), math.sin(a)) for a in np.arange(8) * math.pi / 4]
    park = k.PARK.clear()

    def free(x, z, zone=True):
        """`zone`: the rules of the 2 random zones (the pond with its willows at 2 m, out of the park); without it the
        rules of the site only (the park trees have their own distance to the willows)."""
        x, z = np.asarray(x, float), np.asarray(z, float)
        ok = _rect_dist(plats, x, z) >= BLEND
        ok &= _rect_dist([PLATFORM16], *local20(x, z)) >= BLEND
        ok &= _rect_dist(wt_plats, x, z) >= 10.0
        ok &= _rect_dist(SPAWN_BANDS, x, z) >= 1.5
        ok &= ~KV.keep_out(x, z, 3.0, 5.0)             # the quarter at Jubilejas iela
        if zone:
            ok &= k.POND.clear_of(x, z, 2.0)      # the pond and its willows (build_pond.py)
            ok &= ~_inside(park, x, z)
        for cx, cz in ring:
            ok &= ~_in_any(paved, x + 2.5 * cx, z + 2.5 * cz)
            ok &= ~_in_any(dirty, x + 2.0 * cx, z + 2.0 * cz)
        return ok

    rows, counts = [], {}
    for zone, (area, hole, gap, period, low, cap, sink, weights) in TREE_ZONES.items():
        noise = _value_noise(rng, area, period)
        x0, z0, x1, z1 = area
        n = int((x1 - x0) * (z1 - z0) / (gap * gap) * 4)
        x, z = rng.uniform(x0, x1, n), rng.uniform(z0, z1, n)
        keep = rng.random(n) < np.clip((noise(x, z) - low) / 0.3, 0, 1)
        if hole:
            keep &= ~((x > hole[0]) & (x < hole[2]) & (z > hole[1]) & (z < hole[3]))
        x, z = x[keep], z[keep]
        ok = free(x, z)
        x, z = x[ok], z[ok]
        kinds = [names.index(name) for name in weights]
        p = np.array(list(weights.values()))
        grid, placed = {}, []
        for px, pz in zip(x, z):
            gi, gk = int(px // gap), int(pz // gap)
            if any((px - qx) ** 2 + (pz - qz) ** 2 < gap * gap for a in (-1, 0, 1) for b in (-1, 0, 1)
                   for qx, qz in grid.get((gi + a, gk + b), ())):
                continue
            grid.setdefault((gi, gk), []).append((px, pz))
            placed.append((px, pz))
            if len(placed) == cap:
                break
        made = {}
        for px, pz in placed:
            kind = kinds[rng.choice(len(kinds), p=p / p.sum())]
            made[names[kind]] = made.get(names[kind], 0) + 1
            rows.append([kind, round(float(px), 2), round(height(px, pz) - sink, 2), round(float(pz), 2),
                         round(float(rng.uniform(0, 2 * math.pi)), 3), round(float(rng.uniform(0.8, 1.2)), 3)])
        counts[zone] = (len(placed), made)
    for px, pz, scale in k14.bushes():
        rows.append([names.index('lilac'), px, round(height(px, pz) - 0.05, 2), pz, round(float(rng.uniform(0, 2 * math.pi)), 3), scale])
    prow, made = k.PARK.trees(k, names, kinds_table, height, lambda x, z: bool(free(np.array([x]), np.array([z]), False)[0]))
    rows += prow
    counts['park'] = (len(prow), made)
    # the garages: no random tree stands among them; the trees of the laser scan do (build_garages.py `trees`)
    keep = [(p[0], p[1]) for p in k.GAR.KEEP]
    inside = _inside(keep, np.array([r[1] for r in rows], float), np.array([r[3] for r in rows], float))
    rows = [r for r, hit in zip(rows, inside) if not hit]
    for x, z, h, name in k.GAR.trees():
        rows.append([names.index(name), x, round(height(x, z) - 0.1, 2), z, round(float(rng.uniform(0, 2 * math.pi)), 3),
                     round(min(1.7, max(0.4, h / kinds_table[name]['h'])), 3)])
    counts['garages'] = (len(k.GAR.TREES), {})
    # Move the one generated birch under the new bays back onto the grass.
    # Filtering before sampling would change the entire seeded tree population.
    for row in rows:
        if 66.9 <= row[1] < 72 and 10.75 < row[3] < 59:
            row[1] = 64.35
            row[2] = round(height(row[1], row[3]) - 0.1, 2)
    add_entrance_trees(rows, names, height)
    TREES.update(kinds=names, list=rows)
    for zone, (n, made) in counts.items():
        print(f'trees: {zone} {n} ({", ".join(f"{a} {b}" for a, b in sorted(made.items()))})')


def trees_meta():
    """k16_meta.json `trees`: {kinds: [names of trees.json], list: [[kind index, x, y, z, yaw, scale], ...]} (game
    frame; y = the foot of the trunk, sunk a little into the ground)."""
    return dict(kinds=TREES['kinds'], list=TREES['list'])
