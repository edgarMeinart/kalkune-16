"""The detail layer: houses of the real streets that a player can enter (AGENTS.md, detail layer). They replace the
placeholder houses of the tiles (blender/build_town.py) one by one; the tiles do not change.

    blender -b -P blender/build_detail.py -- --tiles i,j[;i,j...] [--houses id,...] [--parts] [--render DIR] [--cameras FILE] [--out DIR]

--tiles   the tiles to build: the houses with a spec (data/detail/spec/<bid>.json), the houses that the published file
          of the tile already has, and those of --houses (without a spec: made by rule from data/town/town.json)
--houses  more houses; without --tiles their tiles are built
--parts   detail_parts.glb: every material with its textures (blender/tex/detail), the door leaves, the props
--render  EEVEE pictures of each house of --houses: from the street and one for each room
--cameras FILE of `tools/street/review.py <block> --cameras`: no GLB, one picture for each photo from its point, <name>.jpg
          in the folder of --render
--specs   a folder with specs that go before those of data/detail/spec (trials)

Inputs: data/town/town.json, ../.street/tiles/g_<i>_<j>.json (tools/town_ground.mjs), blender/tex/detail/means.json.
Outputs (raw GLBs, tools/pack_detail.sh packs them): data/glb/detail/d_<i>_<j>.glb, n_<bid>_<c>.glb, detail_parts.glb.

A house is built in its own frame: u along the street facade from its left end (seen from the street), v into the
house, height above the floor of the first storey; (u, v, height) is right-handed, so the tools of build_k16.py work in
it, the textures have no skew, and the check of coplanar faces (tools/check_detail.py) sees axis-aligned planes. The
vertices turn into the game frame at the end.
"""
import functools
import glob
import importlib.util
import json
import math
import os
import random
import struct
import subprocess
import sys
import time
import zlib
from collections import defaultdict
from types import SimpleNamespace

import bpy
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'blender')]
from geo import bbox, inside, seg_dist  # noqa: E402

from detail_geo import EAVE_OUT, PARAPET, PLINTH_OUT, PLINTH_TOP, ROOF_T, SIDES, TUCK, DGeo, Side, clean, clip_half, k16, union  # noqa: E402
import detail_arch as arch  # noqa: E402
import detail_forms as forms  # noqa: E402
import detail_furn as furn  # noqa: E402
import detail_plans as plans  # noqa: E402
import detail_loggia as loggia  # noqa: E402
import detail_kita as kita  # noqa: E402
import detail_brick as brick  # noqa: E402
import detail_rail as rail  # noqa: E402
import detail_farm as farm  # noqa: E402
import build_selhoz as selhoz  # noqa: E402
import detail_mill as mill  # noqa: E402
import detail_parts as parts
import detail_sheds as sheds  # noqa: E402
import detail_typical as typical  # noqa: E402
import detail_tex as tex  # noqa: E402
import detail_yard  # noqa: E402

tex.init(k16)
furn.setup(k16, tex)
A = tex.alias
h01 = furn.h01


def detail_mix(*key):
    from detail_street import mix01
    return mix01(*key)


TOWN = json.load(open(os.path.join(ROOT, 'data', 'town', 'town.json'), encoding='utf-8'))
TX0, TZ0, TILE = TOWN['tiles']['x0'], TOWN['tiles']['z0'], TOWN['tiles']['size']
# in the map, but not there in 2011 (`gone` of town.json says why): only the box in the base tile must go, nothing keeps away from it
GONE = frozenset(b['id'] for b in TOWN['buildings'] if b.get('gone')) | mill.HAND | kita.HAND | brick.HAND | farm.HAND      # HAND: detail_mill.py, detail_kita.py and detail_brick.py make them another way
CENTRES = np.array([b['rect'][:2] if b.get('rect') and b['id'] not in GONE else (1e9, 1e9) for b in TOWN['buildings']])
STREET = os.path.join(os.path.dirname(ROOT), '.street')
SPEC_DIRS = [os.path.join(ROOT, 'data', 'detail', 'spec')]
PUB = os.path.join(ROOT, 'web', 'public', 'detail')
STREAMED = json.load(open(os.path.join(ROOT, 'web', 'tiles.json'), encoding='utf-8'))['files']      # tools/tiles.py
OUT = os.path.join(ROOT, 'data', 'glb', 'detail')

SLAB = plans.SLAB
KIND = {'house': 'house', 'apartments': 'flats', 'public': 'public', 'retail': 'public', 'church': 'public', 'industrial': 'industrial'}
UNLIT = dict(lamp=None, sw=None, sky=0.2)


# ----------------------------------------------------------------------------- the ground of a tile

class Ground:
    """The ground meshes of a base tile (tools/town_ground.mjs): the only source of heights."""

    def __init__(self, i, j):
        path = os.path.join(STREET, 'tiles', f'g_{i}_{j}.json')
        if not os.path.exists(path):
            sys.exit(f'build_detail.py: missing {path} (bun tools/town_ground.mjs {i},{j})')
        self.data = json.load(open(path, encoding='utf-8'))
        self.ij, self.more = (i, j), {}
        self.rect = (TX0 + TILE * i, TZ0 + TILE * j, TX0 + TILE * (i + 1), TZ0 + TILE * (j + 1))
        self._set(self._tris(self.data))

    @staticmethod
    def _tris(data):
        out = []
        for m in data['meshes']:
            p = np.array(m['pos'], np.float64).reshape(-1, 3)
            out.append(p[np.array(m['idx'], int).reshape(-1, 3)])
        return np.concatenate(out)

    def _set(self, T):
        self.T = T
        self.lo, self.hi = T[:, :, (0, 2)].min(1), T[:, :, (0, 2)].max(1)

    def _reach(self, x0, z0, x1, z1):
        """The ground of the tiles beside this one, for a house at the border (when their files exist)."""
        a, b, c, d = self.rect
        for di in {0, -1 if x0 < a else 0, 1 if x1 > c else 0}:
            for dj in {0, -1 if z0 < b else 0, 1 if z1 > d else 0}:
                q = (self.ij[0] + di, self.ij[1] + dj)
                if q == self.ij or q in self.more:
                    continue
                self.more[q] = path = os.path.join(STREET, 'tiles', f'g_{q[0]}_{q[1]}.json')
                if os.path.exists(path):
                    self._set(np.concatenate([self.T, self._tris(json.load(open(path, encoding='utf-8')))]))
                else:
                    print(f'ground: no {os.path.basename(path)} for a house at the border')

    def asphalt(self, ring, but):
        """Asphalt lies in the ring (x, z), 0.35 m or more outside of the ring `but` (check_detail.outside)."""
        if self.hard is None:
            self.hard = np.concatenate([np.zeros((0, 3, 3)), *(np.array(m['pos'], np.float64).reshape(-1, 3)[np.array(m['idx'], int).reshape(-1, 3)] for m in self.data['meshes'] if 'asphalt' in m['material'])])[:, :, (0, 2)].mean(1)
        lo, hi = np.min(ring, 0), np.max(ring, 0)
        P = self.hard[((self.hard > lo) & (self.hard < hi)).all(1)].tolist()
        return any(inside(ring, *p) and not inside(but, *p) and min(seg_dist(*p, *a, *b)[0] for a, b in zip(but, but[1:] + but[:1])) > 0.35 for p in P)

    hard = None

    def near(self, x0, z0, x1, z1):
        return self.T[(self.lo[:, 0] <= x1) & (self.hi[:, 0] >= x0) & (self.lo[:, 1] <= z1) & (self.hi[:, 1] >= z0)]

    def sampler(self, x0, z0, x1, z1):
        """A function (x, z) -> height or None over the given rectangle."""
        self._reach(x0, z0, x1, z1)
        T = self.near(x0, z0, x1, z1)
        a, b, c = T[:, 0], T[:, 1], T[:, 2]
        den = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
        # a triangle without an area would be under every point, with the height of its corner: the house would hang in the air
        ok = np.abs(den) > 1e-9
        a, b, c, den = a[ok], b[ok], c[ok], den[ok]

        def f(x, z):
            l0 = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / den
            l1 = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / den
            l2 = 1 - l0 - l1
            hit = (l0 > -1e-6) & (l1 > -1e-6) & (l2 > -1e-6)
            if not hit.any():
                return None
            return float((l0 * a[:, 1] + l1 * b[:, 1] + l2 * c[:, 1])[hit].max())
        return f


# ----------------------------------------------------------------------------- the frame, the outline and the spec of a house

def nearest_road(b):
    """The road of the address (else the nearest one) and its point nearest to the house."""
    cx, cz = b['rect'][:2]
    addr = TOWN['addresses'][b['addr']] if b.get('addr') is not None else {}
    best = None
    for r in TOWN['roads']:
        for (ax, az), (bx, bz) in zip(r['pts'], r['pts'][1:]):
            if min(abs(ax - cx), abs(bx - cx)) > 400 and min(abs(az - cz), abs(bz - cz)) > 400:
                continue
            d, t = seg_dist(cx, cz, ax, az, bx, bz)
            c = d - (60 if r.get('name') and r['name'] == addr.get('street') else 0)
            if d < 150 and (best is None or c < best[0]):
                best = (c, r, (ax + (bx - ax) * t, az + (bz - az) * t))
    return best


def rule_spec(b):
    """The spec of a house without photos, from the cadastre and the laser scan (the fields of tools/street/schema.py)."""
    bid = b['id']
    cx, cz, ang, ln, wd = b['rect']
    nr = nearest_road(b)
    axes = [(math.cos(ang), math.sin(ang)), (-math.cos(ang), -math.sin(ang)), (-math.sin(ang), math.cos(ang)), (math.sin(ang), -math.cos(ang))]
    to = (nr[2][0] - cx, nr[2][1] - cz) if nr else (0, 1)
    n = max(axes, key=lambda q: q[0] * to[0] + q[1] * to[1])
    L, W = (wd, ln) if n in axes[:2] else (ln, wd)
    kind = KIND.get(b['type'], 'house')
    flat = b['roof'] == 'flat'
    h = b.get('h') or {1: 4.2, 2: 7.0}.get(b['levels'], 3.0 * b['levels'])
    span = min(L, W) / 2
    pick = lambda what, seq: seq[int(h01(bid, what) * len(seq)) % len(seq)]
    storeys, plinth = b['levels'], 0.45 if kind != 'flats' else 0.65
    if not flat and kind == 'house':
        # the storeys that leave the roof the most usual pitch under the measured ridge
        storeys = min(range(1, max(2, b['levels'] + 1)), key=lambda s: abs((h - plinth - 2.7 * s) / span - 0.65))
    elif kind == 'industrial':
        storeys = 1
    mat = {'wall_brick': 'brick_red', 'wall_silicate': 'silicate', 'wall_plaster': 'plaster', 'wall_panel': 'panel'}.get(b['style']) or pick('mat', ('boards_h', 'boards_v', 'log', 'boards_h'))
    wood = mat in ('boards_h', 'boards_v', 'log')
    colour = {'brick_red': '#a4583a', 'silicate': '#d8d4c6', 'panel': '#b3b0a6', 'plaster': pick('col', ('#d9c89c', '#cfc4a8', '#c7b28a', '#b9bfa8', '#d8d2c0'))}.get(mat) or \
        pick('col', ('#8a6a3a', '#6d7a55', '#a8864a', '#7a4a32', '#8a8578', '#4f6a5c'))
    entr = max(1, round(L / 15)) if kind == 'flats' else 1
    ww, wh, pitch = {'flats': (1.4, 1.4, 2.9), 'house': (1.15, 1.35, 3.0), 'public': (1.8, 1.7, 3.2), 'industrial': (2.4, 1.6, 4.5)}[kind]
    facades = []
    attic = not flat and kind == 'house' and (h - plinth - 2.7 * storeys) > 2.4
    ridge = 'along' if L >= W else 'across'
    for side in ('street', 'left', 'right', 'back'):
        S = L if side in ('street', 'back') else W
        nw = max(1, int(round((S - 0.6) / pitch)))
        if kind == 'flats' and side in ('left', 'right'):
            nw = 1 if h01(bid, side) < 0.6 else 0
        if b['type'] in ('shed', 'garage'):
            nw = 1 if side == 'left' and b['area'] > 20 else 0
        us = [(i + 0.5) / nw for i in range(nw)]
        door = None
        if side == 'street':
            if kind == 'flats' or nw <= 1:
                du = 0.5
            else:
                du = us[nw // 2 if nw % 2 else (nw // 2 - (h01(bid, 'door') < 0.5))]
            door = dict(u=du, style='metal' if kind in ('flats', 'industrial') and h01(bid, 'ds') < 0.5 else pick('ds', ('board', 'panel', 'glazed')), canopy=True)
        win = []
        ents = [(i + 0.5) / entr for i in range(entr)] if kind == 'flats' and side == 'street' else [door['u']] if door else []
        for fl in range(storeys):
            for u in us:
                if fl == 0 and any(abs(u - e) * S < ww / 2 + 0.9 for e in ents):
                    continue
                win.append(dict(u=round(u, 4), floor=fl, w=ww, h=wh, sill=0.85 if kind != 'industrial' else 1.6, type='three_sash' if ww >= 1.4 else 'two_sash'))
        if kind == 'flats' and side == 'street':
            pass
        if attic and (side in ('left', 'right')) == (ridge == 'along'):
            win.append(dict(u=0.5, floor=storeys, w=0.9, h=1.0, sill=0.7, type='attic'))
        balcony = []
        if kind == 'flats' and side == 'back':
            balcony = [dict(u=round(u, 4), floor=fl) for fl in range(1, storeys) for i, u in enumerate(us) if i % 3 == 1]
        facades.append(dict(side=side, win=win, door=door, balcony=balcony, inferred=True))
    feats = [dict(kind='number_plate', side='street', u=0.9), dict(kind='downpipe', side='street', u=0.0), dict(kind='downpipe', side='back', u=0.0)]
    if kind == 'house':
        feats.append(dict(kind='antenna', side='street', u=0.7))
        if h01(bid, 'gas') < 0.4:
            feats.append(dict(kind='gas_pipe', side='right', u=0.5))
        if h01(bid, 'wood') < 0.5:
            feats.append(dict(kind='woodpile', side='left', u=0.6))
        if h01(bid, 'bench') < 0.6:
            feats.append(dict(kind='bench', side='street', u=0.2))
        feats.append(dict(kind='meter_box', side='street', u=0.06))
    if kind == 'flats':
        feats += [dict(kind='bench', side='street', u=min(0.95, (i + 0.5) / entr + 2.6 / L)) for i in range(entr)]
    rm = b.get('roof_mat', 'roof_slate').replace('roof_', '')
    rc = {'slate': '#8b8d8c', 'metal': pick('rc', ('#7a3b2c', '#5f6468', '#4d5d4c', '#84402f')), 'felt': '#33302d', 'tile': '#9a5a40'}[rm]
    return dict(id=bid, inferred=True, visible=True, confidence=0, kind=kind, storeys=storeys, attic=attic, wall=dict(mat=mat, colour=colour, colour2=None, wear=1 + (h01(bid, 'wear') < 0.4)),
                plinth_h=plinth, roof=dict(shape='flat' if flat else 'shed' if b['type'] in ('shed', 'garage') and h01(bid, 'shed') < 0.5 else 'gable' if h01(bid, 'hip') < 0.75 else 'half_hip', mat=rm, colour=rc,
                                           ridge=ridge, chimneys=0 if b['type'] in ('shed', 'garage') else 1 + (kind == 'flats')),
                frame_colour=pick('frame', ('#eeece4', '#eeece4', '#d8d4c4', '#7c5b3a')) if wood or kind == 'house' else '#e8e6de', nalichnik=wood, facades=facades, features=feats,
                fence=None, plants=[], entrances=entr, street_normal=list(n), length=L, width=W)


@functools.lru_cache(None)
def waiting():
    """The houses of the blocks whose turn has not come (data/detail/waiting.json, written by the harness before a build): their
    specs exist, but nobody compared them with the photos. They stay the simple houses of the base tile."""
    path = os.path.join(ROOT, 'data', 'detail', 'waiting.json')
    if not os.path.exists(path):
        return frozenset()
    ids = set(json.load(open(path, encoding='utf-8')))
    return frozenset(i for b in json.load(open(os.path.join(ROOT, 'data', 'detail', 'blocks.json'), encoding='utf-8'))['blocks'] if b['id'] in ids for i in b['houses'])


def spec_path(bid):
    if bid in waiting() or bid in GONE:
        return None
    return next((p for p in (os.path.join(d, f'{bid}.json') for d in SPEC_DIRS) if os.path.exists(p)), None)


def load_spec(b):
    if 'spec_' in b:                        # a wing of detail_kita.py
        return b['spec_']
    p = spec_path(b['id'])
    if p:
        return json.load(open(p, encoding='utf-8'))
    if b['id'] not in outbuildings():
        return rule_spec(b)
    if b['id'] in GONE:
        return {**sheds.spec_of(b, []), 'hidden': True}
    if b['id'] in ROOFS:
        x, z = b['rect'][:2]
        lanes = [r['pts'] for r in TOWN['roads'] if r['cls'] != 'path' and any(seg_dist(x, z, *p, *q)[0] < 20 for p, q in zip(r['pts'], r['pts'][1:]))]
        return {**sheds.spec_of(b, []), 'open': ROOFS[b['id']], 'lanes': lanes}
    if row_of_sheds(b) or b['type'] in KIND and b['rect'][3] * b['rect'][4] < 45 and spec_path(b['id']) is None and not near_detailed(b):
        b = {**b, 'type': 'garage' if row_of_sheds(b) else 'shed'}
    if b['type'] in KIND:                   # a house that is in no block: shut
        return {**rule_spec(b), 'visible': False}
    c = np.array(b['rect'][:2])
    around = np.nonzero(np.hypot(*(CENTRES - c).T) < 60)[0].tolist()
    if any(k in outbuildings() or spec_path(k) or TOWN['buildings'][k]['type'] in KIND and k not in GONE for k in around if k != b['id'] and holds(TOWN['buildings'][k], b, 0.5)):          # a shed that stands mostly in a house stood in its rooms
        return {**sheds.spec_of(b, []), 'hidden': True}
    near = [TOWN['buildings'][i] for i in np.nonzero(np.hypot(*(CENTRES - c).T) < 40)[0].tolist() if i != b['id']]
    return {**sheds.spec_of(b, [(q['pts'], q['type'] in KIND) for q in near]), **kita.SHEDS.get(b['id'], {})}


DOOR_ROOM = 1.2             # m: the least free depth before a street door, a person gets out between two walls
HAND_MADE = detail_yard.HAND_MADE        # the sands and the lake with its dachas (tools/street/route.py)
# `building=roof` of the map: a roof on posts, free under it. (roof, its colour, slope)
ROOFS = {2451: ('metal', '#8b989e', 0.03), 4496: ('slate', '#7d6660', 0.14)}
YARD = 30.0                 # m: how far from a detailed house its outbuildings are
TOUCH = 0.6


def holds(a, b, part=0.85):
    """The building b is a part of the larger building a (the cadastre has some houses twice): the model of a is all of it.
    `part`: how much of b must lie in a."""
    if (a['area'], -a['id']) <= (b['area'], -b['id']) or not a.get('rect'):
        return False
    x0, z0, x1, z1 = bbox(b['pts'])
    at = [(x, z) for x in np.linspace(x0, x1, 9) for z in np.linspace(z0, z1, 9) if inside(b['pts'], x, z)]
    return sum(inside(a['pts'], *p) or outline_dist([p], a['pts']) < 0.15 for p in at) > part * len(at)


def outline_dist(p, q):
    if any(inside(q, *a) for a in p) or any(inside(p, *a) for a in q):
        return 0.0
    return min(seg_dist(*a, *b, *c)[0] for r, s in ((p, q), (q, p)) for a in r for b, c in zip(s, s[1:] + s[:1]))


@functools.lru_cache(None)
def outbuildings():
    """The buildings without a spec that stand in the yards of the detailed houses: the sheds, the garages and the houses that are
    in no block, and all others of the `settled` tiles (detail_drone.py). They still have a box in the base tile; it goes, as those of the houses. What touches one of them comes too: a
    detailed wall and a box in one plane flicker."""
    import kv_site
    B = TOWN['buildings']
    boxes = {h['i'] for h in json.load(open(os.path.join(ROOT, 'web', 'public', 'town_meta.json'), encoding='utf-8'))['houses']}
    planned = {i for b in json.load(open(os.path.join(ROOT, 'data', 'detail', 'blocks.json'), encoding='utf-8'))['blocks'] for i in b['houses']}
    pads = [kv_site.corners(p) for p in kv_site.PADS + kv_site.CLEAR] + [kv_site.COURT]
    site, fence = TOWN['site'], TOWN['polygon']
    done = {b['id'] for b in B if spec_path(b['id'])}
    free = set()
    for b in B:
        i, (x, z) = b['id'], b['rect'][:2]
        if i not in boxes or i in done or i in planned or i in kv_site.REMOVED or not inside(fence, x, z):
            continue
        if any(q[0] <= x <= q[2] and q[1] <= z <= q[3] for q in (site, *HAND_MADE)) or any(outline_dist(b['pts'], p) < 1.0 for p in pads if math.dist(p[0], (x, z)) < 80):
            continue
        free.add(i)
    R = np.array([math.hypot(*b['rect'][3:]) / 2 for b in B])
    import detail_drone
    tiles = detail_drone.settled()                       # the tiles whose boxes all become houses by rule
    out = free & (set(ROOFS) | {i for i in free if tile_of(B[i]) in tiles})
    todo = [(i, YARD) for i in sorted(done)] + [(i, TOUCH) for i in sorted(out)]
    out |= {i for i in GONE & boxes if inside(fence, *B[i]['rect'][:2])}
    while todo:
        i, far = todo.pop()
        for k in np.nonzero(np.hypot(*(CENTRES - CENTRES[i]).T) < R + R[i] + far)[0].tolist():
            if k in free and k not in out and outline_dist(B[i]['pts'], B[k]['pts']) < far:
                out.add(k)
                todo.append((k, TOUCH))
    return frozenset(out | lone_sheds(free - out))


def near_detailed(b):
    c = np.array(b['rect'][:2])
    return any(spec_path(k) for k in np.nonzero(np.hypot(*(CENTRES - c).T) < YARD + 25)[0].tolist())


def lone_sheds(free):
    """Sheds and garages far from each detailed house: the base tile shows them as small houses with windows. `row`: the long rows of
    garages and wood sheds, which the cadastre calls dwelling houses."""
    return {i for i in free if TOWN['buildings'][i]['type'] in ('shed', 'garage') or row_of_sheds(TOWN['buildings'][i]) or TOWN['buildings'][i]['rect'][3] * TOWN['buildings'][i]['rect'][4] < 45}


def row_of_sheds(b):
    L, W = max(b['rect'][3:]), min(b['rect'][3:])
    return W <= 7.5 and L >= 4 * W


def long_front(s, b):
    """A block of flats that stands with its narrow end to the street: its stair halls are along a long side. That side
    becomes the front of the plan; the facades, features and bays keep their places."""
    (_, _, ang, ln, wd), n = b['rect'], s['street_normal']
    if s['kind'] != 'flats' or b['type'] not in KIND or max(ln, wd) < 1.4 * min(ln, wd):
        return s
    axes = [(math.cos(ang), math.sin(ang)), (-math.cos(ang), -math.sin(ang)), (-math.sin(ang), math.cos(ang)), (math.sin(ang), -math.cos(ang))]
    n = max(axes, key=lambda q: q[0] * n[0] + q[1] * n[1])
    if (wd if n in axes[:2] else ln) == max(ln, wd):
        return s
    right = (n[1], -n[0])
    door = {f['side'] for f in s['facades'] if f['door']}
    to = 'left' if 'left' in door and 'right' not in door else 'right'
    # the sides as seen from the new front: the old street side is at the left hand of the old right side
    name = {'right': dict(right='street', back='right', left='back', street='left'), 'left': dict(left='street', street='right', right='back', back='left')}[to]
    turn = lambda rows: [{**q, 'side': name[q['side']]} for q in rows]
    m = right if to == 'right' else (-right[0], -right[1])
    front = next((f['door'] for f in s['facades'] if f['side'] == to and f['door']), None) or next((f['door'] for f in s['facades'] if f['door']), None)
    fs = turn(s['facades'])
    for f in fs:
        f['door'] = (front or dict(u=0.5, style='board', canopy=True)) if f['side'] == 'street' else None
    ridge = {'along': 'across', 'across': 'along'}.get(s['roof'].get('ridge'))
    return {**s, 'street_normal': list(m), 'length': s['width'], 'width': s['length'], 'facades': fs, 'features': turn(s['features']), 'bays': turn(s.get('bays') or []),
            'roof': {**s['roof'], 'ridge': ridge}, 'entrances': max(s['entrances'], round(max(ln, wd) / 15))}


def largest_rect(m):
    """(i0, i1, j0, j1) of the largest rectangle of true cells."""
    best, h = (0, 0, 0, 0, 0), np.zeros(m.shape[1], int)
    for i in range(m.shape[0]):
        h = np.where(m[i], h + 1, 0)
        st = []
        for j in range(m.shape[1] + 1):
            c = h[j] if j < m.shape[1] else 0
            s = j
            while st and st[-1][1] >= c:
                s, q = st.pop()
                if q * (j - s) > best[0]:
                    best = (q * (j - s), i + 1 - q, i + 1, s, j)
            st.append((s, c))
    return best[1:]


def split_outline(ring, L, W):
    """The outline (u, v) as the main rectangle and the closed annexes: rectangles (u0, v0, u1, v1)."""
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2
    C = 0.2
    nu, nv = int(math.ceil(L / C)), int(math.ceil(W / C))
    m = np.array([[inside(ring, (i + 0.5) * C, (j + 0.5) * C) for j in range(nv)] for i in range(nu)])
    if area / (L * W) >= 0.93:
        # a skew outline: each wall in the middle of its line, so that the house does not grow into its neighbour
        def ends(q, top):
            q = q[q.any(1)]
            return float(np.mean(q.argmax(1))) * C, top - float(np.mean(q[:, ::-1].argmax(1))) * C
        (v0, v1), (u0, u1) = ends(m, nv * C), ends(m.T, nu * C)
        z = lambda a, lim: lim if abs(a - lim) < 0.12 else a
        return (z(u0, 0.0), z(v0, 0.0), z(u1, L), z(v1, W)), []
    snap = [sorted({p[a] for p in ring}) for a in (0, 1)]
    out = []
    while len(out) < 5:
        i0, i1, j0, j1 = largest_rect(m)
        if (i1 - i0) * C < 1.4 or (j1 - j0) * C < 1.4 or (i1 - i0) * (j1 - j0) * C * C < 3.5:
            break
        m[i0:i1, j0:j1] = False
        r = [i0 * C, j0 * C, min(L, i1 * C), min(W, j1 * C)]
        for q in range(4):
            c = min(snap[q % 2], key=lambda s: abs(s - r[q]))
            if abs(c - r[q]) < 0.35:
                r[q] = c
        out.append(tuple(r))
    return out[0], out[1:]


def footing(b, s):
    """The main rectangle of a house: (length, depth, direction of the front, direction into the house, its corner), the outline
    (u, v from the corner of the whole rectangle), the main rectangle in it and the annexes."""
    cx, cz, ang, ln, wd = b['rect']
    axes = [(math.cos(ang), math.sin(ang)), (-math.cos(ang), -math.sin(ang)), (-math.sin(ang), math.cos(ang)), (math.sin(ang), -math.cos(ang))]
    n = max(axes, key=lambda q: q[0] * s['street_normal'][0] + q[1] * s['street_normal'][1])
    L, W = (wd, ln) if n in axes[:2] else (ln, wd)
    f = (-n[0], -n[1])
    U = (-f[1], f[0])
    O = (cx - U[0] * L / 2 - f[0] * W / 2, cz - U[1] * L / 2 - f[1] * W / 2)
    ring = [((x - O[0]) * U[0] + (z - O[1]) * U[1], (x - O[0]) * f[0] + (z - O[1]) * f[1]) for x, z in b['pts']]
    cut = parts.body((0.0, 0.0, L, W), s)
    if cut != (0.0, 0.0, L, W):             # the lower parts first: the outline of the rest gives the main body
        q = [(x - cut[0], y - cut[1]) for x, y in ring]
        for lim, *n in ((0.0, 1, 0), (cut[2] - cut[0], -1, 0), (0.0, 0, 1), (cut[3] - cut[1], 0, -1)):
            q = clip_half(q, lim, *n)
        main, rest = split_outline(q, cut[2] - cut[0], cut[3] - cut[1])
        main, *rest = [(r[0] + cut[0], r[1] + cut[1], r[2] + cut[0], r[3] + cut[1]) for r in (main, *rest)]
    else:
        main, rest = split_outline(ring, L, W) if not s.get('layout') else ((0.0, 0.0, L, W), [])       # hero.py draws in the whole rectangle
    if s.get('typical'):                    # what stands before its walls are the canopies and the balconies of the project
        rest = []
    O = (O[0] + U[0] * main[0] + f[0] * main[1], O[1] + U[1] * main[0] + f[1] * main[1])
    return main[2] - main[0], main[3] - main[1], U, f, O, ring, main, rest


@functools.lru_cache(None)
def on_border(bid):
    """The concrete fence of the world goes through the house: it would stand in its rooms."""
    side = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    ring, fence = TOWN['buildings'][bid]['pts'], TOWN['polygon']
    return any(side(p, q, a) * side(p, q, c) < 0 and side(a, c, p) * side(a, c, q) < 0 for p, q in zip(fence, fence[1:] + fence[:1]) for a, c in zip(ring, ring[1:] + ring[:1]))


def can_enter(b, s, L, W):
    return s['visible'] and b['type'] in KIND and min(L, W) >= 3.4 and L * W >= 14 and not on_border(b['id'])


@functools.lru_cache(None)
def rooms_of(bid):
    """The rectangle (game x, z; without its walls) where a house with a spec has rooms, and its area; None: nobody enters it."""
    b = TOWN['buildings'][bid]
    if not spec_path(bid):
        return None
    s = long_front(arch.normal(load_spec(b)), b)
    L, W, U, f, O = footing(b, s)[:5]
    if not can_enter(b, s, L, W):
        return None
    return [(O[0] + U[0] * u + f[0] * v, O[1] + U[1] * u + f[1] * v) for u, v in ((0.28, 0.28), (L - 0.28, 0.28), (L - 0.28, W - 0.28), (0.28, W - 0.28))], L * W


# ----------------------------------------------------------------------------- the house

class House(forms.Forms, arch.Arch, sheds.Sheds, parts.Parts, loggia.Loggia):
    INNER = 0.15                # the floors start this far behind the face of the walls

    def __init__(self, b, ground):
        self.b, self.bid, self.spec = b, b['id'], long_front(arch.normal(load_spec(b)), b)
        self.arched = self.spec['roof']['shape'] == 'arch'
        s = self.spec
        self.L, self.W, self.U, self.Vd, self.O, ring, main, rest = footing(b, s)
        self.annex = [(r[0] - main[0], r[1] - main[1], r[2] - main[0], r[3] - main[1]) for r in rest]
        self.enter = can_enter(b, s, self.L, self.W) and not self._rooms_taken()
        self.kind = s['kind'] if b['type'] in KIND else 'house'
        self.style = furn.style_of(self.bid)
        self.geo = {n: DGeo() for n in ('solid', 'deco', 'glass', 'blind')}
        self.chunks = {}
        self.rooms, self.panes, self.doors, self.inst, self.notes = [], [], [], defaultdict(list), []
        self.ground = ground
        self._heights(ground)
        self.fronts = []                # what stands before the facades at the doors, canopies and porches: (side, a0, a1, y0, y1)
        self._lights = []
        self.bodies = []                # the closed volumes of the shells: (rectangle, half spaces of the roof)
        self.near = self._near_rings()
        self._find_bays([(q[0] - main[0], q[1] - main[1]) for q in ring])
        self._find_parts()
        self.annex += self._lean_tos()

    # ---- the frame
    def world(self, p):
        """(u, v, height) -> game (x, y, z)."""
        p = self._in(p)
        return (self.O[0] + self.U[0] * p[0] + self.Vd[0] * p[1], p[2] + self.y0, self.O[1] + self.U[1] * p[0] + self.Vd[1] * p[1])

    def dir(self, v):
        v = self._in_dir(v)
        return (self.U[0] * v[0] + self.Vd[0] * v[1], v[2] if len(v) > 2 else 0.0, self.U[1] * v[0] + self.Vd[1] * v[1])

    def wr(self, p, nd=3):
        return [round(float(q), nd) for q in self.world(p)]

    def yaw(self, d):
        """rotation.y that turns local +x to the local direction d."""
        x, _, z = self.dir(d)
        return math.atan2(-z, x)

    def _heights(self, ground):
        s, b = self.spec, self.b
        self.y0 = 0.0
        c = [self.world((u, v, 0)) for u in (-4, self.L + 4) for v in (-4, self.W + 4)] + [(p[0], 0, p[1]) for p in b['pts']]
        self.g = ground.sampler(min(p[0] for p in c) - 1, min(p[2] for p in c) - 1, max(p[0] for p in c) + 1, max(p[2] for p in c) + 1)
        hs = []
        for u in np.linspace(0, self.L, max(2, int(self.L) + 1)):
            for v in np.linspace(0, self.W, max(2, int(self.W) + 1)):
                p = self.world((u, v, 0))
                q = self.g(p[0], p[2])
                if q is not None:
                    hs.append(q)
        if not hs:
            raise ValueError(f'house {self.bid}: no ground under it')
        gmed, gmax, self.gmin = float(np.median(hs)), max(hs), min(hs)
        # the plinth has its measured height over the ground before the street facade; the ground must stay under the floor of the
        # rooms, and in a house that nobody enters 0.35 m under the windows
        front = [q for q in (self.g(*self.world((u, -0.6, 0))[::2]) for u in np.linspace(0.3, self.L - 0.3, 9)) if q is not None]
        t = self.INNER if self.enter else 0.0
        # the ground is flat between its corners: its highest point in the rectangle is a corner inside or a point of the edge
        x0, x1, z0, z1 = (f(p[i] for p in c) for i, f in ((0, min), (0, max), (2, min), (2, max)))
        P = ground.near(x0, z0, x1, z1).reshape(-1, 3)
        dx, dz = P[:, 0] - self.O[0], P[:, 2] - self.O[1]
        u, v = dx * self.U[0] + dz * self.U[1], dx * self.Vd[0] + dz * self.Vd[1]
        rim = [(a, e) for a in np.arange(t, self.L - t, 0.15) for e in (t, self.W - t)] + [(e, a) for a in np.arange(t, self.W - t, 0.15) for e in (t, self.L - t)]
        room = P[(u > t) & (u < self.L - t) & (v > t) & (v < self.W - t), 1].tolist() + [q for q in (self.g(*self.world((*p, 0))[::2]) for p in rim) if q is not None]
        room = room or [gmax]
        sills = [w['sill'] for f in s['facades'] for w in f['win'] if w['floor'] == 0 and w['type'] != 'balcony_door'] + [0.75]
        low = max(room) + 0.06 if self.enter else gmax - max(0.0, min(sills) - 0.35)
        self.y0 = round(max((float(np.median(front)) if front else gmed) + max(0.1, s['plinth_h']), low), 3)
        if s.get('outbuilding'):
            self.y0 = round(float(np.median(front)) if front else gmed, 3)
        self.storeys = max(1, s['storeys'])
        above = (b['h'] + gmed - self.y0) if b.get('h') else None       # the measured top above the floor
        above = s['roof'].get('top') or above
        if self.arched:
            self._arch_heights(above)
            return
        if s.get('outbuilding'):
            self._shed_heights(above)
            return
        flat = s['roof']['shape'] == 'flat'
        lo, hi = {'house': (2.6, 2.9), 'flats': (2.7, 3.0), 'public': (2.9, 3.6), 'industrial': (3.2, 6.5)}[self.kind]
        base = {'house': 2.7, 'flats': 2.8, 'public': 3.2, 'industrial': 4.0}[self.kind]
        if flat and above:
            base = (above - PARAPET - 0.1) / self.storeys
        elif self.kind == 'industrial' and above:
            base = above * 0.75 / self.storeys
        self.sh = round(min(hi, max(lo, base)), 3)
        self.eave = self.storeys * self.sh
        self.ridge_along = (s['roof'].get('ridge') or ('along' if self.L >= self.W else 'across')) == 'along'
        if s['roof']['shape'] == 'shed' and s['roof'].get('fall'):
            self.ridge_along = s['roof']['fall'] in ('street', 'back')
        span = (self.W if self.ridge_along else self.L) / 2
        self.pitch = 0.62 if not above else min(1.05, max(0.3, (above - self.eave - ROOF_T) / span))
        if s['roof']['shape'] == 'shed':           # one slope over the whole depth: a deep house would get a wall of 4 m on its high side
            self.pitch = 0.22 if not above else min(0.22, max(0.06, (above - self.eave - ROOF_T) / (2 * span)))

    def run_of(self, side):
        """How far the ridge lies behind a facade (`roof.peak`: a ridge out of the middle)."""
        whole = self.W if side in ('street', 'back') else self.L
        p = self.spec['roof'].get('peak') if self.spec['roof']['shape'] in ('gable', 'half_hip') and (side in ('street', 'back')) == self.ridge_along else None
        return whole / 2 if p is None else whole * (p if side in ('street', 'left') else 1 - p)

    def slope_of(self, side):
        """The slope of the roof over a facade: both sides of the ridge rise to one height."""
        whole = self.W if side in ('street', 'back') else self.L
        run = self.run_of(side)
        return self.pitch if run == whole / 2 else self.pitch * whole / 2 / run

    def ground_at(self, u, v):
        """The ground height at (u, v), in the frame of the house."""
        p = self.world((u, v, 0))
        h = self.g(p[0], p[2])
        return (self.gmin if h is None else h) - self.y0

    def _lean_tos(self):
        out = []
        for ft in self.spec['features']:
            if ft['kind'] not in ('veranda', 'lean_to') or ft['side'] in (self.spec.get('bare') or ()):
                continue
            sd = Side(ft['side'], (0, 0, self.L, self.W))
            w, d = min(3.6 if ft['kind'] == 'veranda' else 3.0, sd.len - 0.6), 1.9
            a = min(max(sd.at(ft['u']), sd.lo + w / 2 + 0.3), sd.hi - w / 2 - 0.3)
            r = sd.b6(a - w / 2, a + w / 2, -d, 0, 0, 1)
            r = (r[0], r[2], r[1], r[3])
            if self._at_neighbour([(u, v) for u in (r[0], (r[0] + r[2]) / 2, r[2]) for v in (r[1], (r[1] + r[3]) / 2, r[3])], 0.0) or any(r[0] < q[2] + 0.5 and q[0] < r[2] + 0.5 and r[1] < q[3] + 0.5 and q[1] < r[3] + 0.5 for q in [*self.annex, *(b['rect'] for b in self.bays)]):
                self.notes.append(f'{ft["kind"]} dropped: no free place')
                continue
            out.append(r)
        return out

    # ---- openings from the spec
    def _rooms_taken(self):
        """The outlines of the cadastre overlap in places: of two houses whose rooms would lie in each other the smaller one stays shut."""
        c = [self.O[k] + self.U[k] * self.L / 2 + self.Vd[k] * self.W / 2 for k in (0, 1)]
        own = [(0.28, 0.28), (self.L - 0.28, 0.28), (self.L - 0.28, self.W - 0.28), (0.28, self.W - 0.28)]
        for i in np.nonzero(np.hypot(*(CENTRES - c).T) < 60)[0].tolist():
            if i == self.bid:
                continue
            b = TOWN['buildings'][i]
            if b['area'] >= self.L * self.W:            # a house that stands in the outline of a larger one, open or shut
                at = [(self.O[0] + self.U[0] * u + self.Vd[0] * v, self.O[1] + self.U[1] * u + self.Vd[1] * v) for u in np.linspace(0.5, self.L - 0.5, 7) for v in np.linspace(0.5, self.W - 0.5, 7)]
                if sum(inside(b['pts'], *p) for p in at) > 7:
                    return True
            if not rooms_of(i):
                continue
            ring, area = rooms_of(i)
            if (area, -i) < (self.L * self.W, -self.bid):
                continue
            q = [((x - self.O[0]) * self.U[0] + (z - self.O[1]) * self.U[1], (x - self.O[0]) * self.Vd[0] + (z - self.O[1]) * self.Vd[1]) for x, z in ring]
            for n, lim in (((1, 0), -own[0][0]), ((-1, 0), own[1][0]), ((0, 1), -own[0][1]), ((0, -1), own[2][1])):
                q = clip_half(q, lim, *n) if len(q) > 2 else q
            if len(q) > 2:
                return True
        return False

    def _near_rings(self):
        """[(outline in the frame of this house, height)] of the houses whose outline comes within 1.5 m of its rectangle."""
        c = self.world((self.L / 2, self.W / 2, 0))
        out = []
        for i in np.nonzero(np.hypot(*(CENTRES - (c[0], c[2])).T) < 90)[0].tolist():
            b = TOWN['buildings'][i]
            if b['id'] == self.bid or not b.get('rect'):
                continue
            q = [((x - self.O[0]) * self.U[0] + (z - self.O[1]) * self.U[1], (x - self.O[0]) * self.Vd[0] + (z - self.O[1]) * self.Vd[1]) for x, z in b['pts']]
            if min(p[0] for p in q) < self.L + 1.5 and max(p[0] for p in q) > -1.5 and min(p[1] for p in q) < self.W + 1.5 and max(p[1] for p in q) > -1.5:
                # the wall of a house ends lower than its top; a shed has one slope: its high wall can be the near one
                out.append((q, 0.8 * (b.get('h') or 3.0 * b['levels']) if b['type'] in KIND else (b.get('h') or 3.3) + 0.1))
        return out

    def _at_neighbour(self, pts, y):
        """One of the points lies in the outline of another house that is there at the height y (its roof starts lower than its top)."""
        return any(y < h and any(inside(q, *p) for p in pts) for q, h in self.near)

    def _covered(self, sd, a0, a1, y=0.0, deep=0.6):
        """The part a0..a1 of a facade of the main house is behind an annex, a bay or (up to `deep` before it) another house. y: the height from which on it
        matters: an annex is one storey high (`_annexes`: its roof starts at 2.45 m and rises 0.2 for each metre)."""
        low = [q for i, q in enumerate(self.annex) if y < self._annex_top(i, q[2] - q[0] if not sd.along_u else q[3] - q[1]) + 0.15 and not (i in self.part_at and self.part_at[i]['open'])]
        for r in [*low, *(b['rect'] for b in self.bays)]:
            q = Side(sd.name, (0, 0, self.L, self.W)).b6(a0, a1, -0.6, 0, 0, 1)
            if q[0] < r[2] - 0.05 and r[0] < q[1] - 0.05 and q[2] < r[3] - 0.05 and r[1] < q[3] - 0.05:
                return True
        return bool(self.near) and self._at_neighbour([sd.P(a, -d, 0)[:2] for a in np.linspace(a0 - 0.12, a1 + 0.12, 7) for d in np.arange(0.1, deep + 0.01, 0.25)], y)

    def openings(self):
        """(windows, doors, attic windows): plans.Win rows with their type, [(side, a, style, canopy)]."""
        rect = (0, 0, self.L, self.W)
        head = self.sh - SLAB - 0.12
        wins, doors, attic = [], [], []
        n = self.spec['entrances'] if self.kind == 'flats' else 1
        for fc in self.spec['facades']:
            sd = Side(fc['side'], rect)
            d = fc['door']
            if not d:
                continue
            if n > 1:
                places = [sd.lo + (i + 0.5) * sd.len / n for i in range(n)]
            else:
                places = [sd.at(d['u'])]
            for a in places:
                a = min(max(a, sd.lo + 1.1), sd.hi - 1.1)
                if self._covered(sd, a - 0.8, a + 0.8, deep=DOOR_ROOM):
                    self.notes.append(f'door on {fc["side"]} is behind an annex or a neighbour')
                    continue
                doors.append((fc['side'], a, d['style'], d['canopy']))
        if not doors:
            # the street facade first, but not a facade where a photo shows that there is no door; the place that no annex covers
            shut = {f['side'] for f in self.spec['facades'] if not f.get('inferred') and not f['door']} if 'parts' in self.spec else set()
            for name in sorted(('street', 'left', 'right', 'back'), key=lambda n: n in shut):
                sd = Side(name, rect)
                for t in (0.5, 0.25, 0.75, 0.12, 0.88):
                    a = min(max(sd.at(t), sd.lo + 1.1), sd.hi - 1.1)
                    if not doors and sd.len > 2.4 and not self._covered(sd, a - 0.8, a + 0.8, deep=DOOR_ROOM):
                        doors.append((name, a, 'board', True))
        for fc in self.spec['facades']:
            sd = Side(fc['side'], rect)
            rows = defaultdict(list)
            for w in self._loggia_doors(sd, fc):
                if w['type'] == 'attic' or w['floor'] >= self.storeys:
                    if not any(q[0] == fc['side'] and abs(q[1] - sd.at(w['u'])) < (q[2]['w'] + w['w']) / 2 + 0.2 for q in attic):       # the gable has one row of them
                        attic.append((fc['side'], sd.at(w['u']), w))
                    continue
                wd = min(max(w['w'], 0.5 if self.enter else 0.0), sd.len - 1.4)          # a room takes no narrower one (`validate` of the plans)
                a = min(max(sd.at(w['u']), sd.lo + 0.65 + wd / 2), sd.hi - 0.65 - wd / 2)
                sill, h, ty = max(0.05, w['sill']), w['h'], w['type']
                if any(q['floor'] == w['floor'] and abs(sd.at(q['u']) - a) < 0.8 for q in fc['balcony']) and w['floor'] > 0:
                    sill, h, ty = 0.06, w['sill'] + w['h'] - 0.06, 'balcony_door'
                h = min(h, head - sill)
                if h < 0.3 or wd < 0.3 or self._covered(sd, a - wd / 2 - 0.15, a + wd / 2 + 0.15, w['floor'] * self.sh + sill - 0.15):
                    continue
                if w['floor'] == 0 and any(q[0] == fc['side'] and abs(q[1] - a) < wd / 2 + 0.75 for q in doors):
                    continue
                rows[w['floor']].append((a - wd / 2, a + wd / 2, sill, h, ty))
            for fl, ws in rows.items():
                end = -1e9
                for a0, a1, sill, h, ty in sorted(ws):
                    if a0 < end + 0.35:
                        continue
                    end = a1
                    wins.append((plans.Win(fc['side'], fl, round(a0, 3), round(a1, 3), round(sill, 3), round(h, 3)), ty))
        return wins, doors, attic

    # ---- all of it
    def build(self):
        s = self.spec
        if s.get('outbuilding'):
            return self._shed()
        wall = s['wall']
        wood = wall['mat'] in ('boards_h', 'boards_v', 'log')
        self.wood, self.t = wood, 0.20 if wood else 0.30
        mat = {'brick_red': 'ex_brick_red', 'silicate': 'ex_brick_silicate', 'plaster': 'ex_plaster', 'panel': 'ex_panel', 'boards_h': 'ex_boards_h', 'boards_v': 'ex_boards_v', 'log': 'ex_log', 'sheet': 'ex_roof_metal'}[wall['mat']]
        if wall['wear'] >= 3:
            mat = {'ex_plaster': 'ex_plaster_worn', 'ex_boards_v': 'ex_boards_peel'}.get(mat, mat)
        self.wall_mat = A(mat, wall['colour'])
        self.trim = A('ex_trim', s['frame_colour'])
        self.rect = (0.0, 0.0, self.L, self.W)
        wins, doors, attic = self.openings()
        plain = wins
        self.plan = None
        if self.arched:
            self.types = [t for _, t in wins]
            self._arch(wins, doors)
            return self._cleaned()
        if self.enter:
            # the plan does not know that a bay wants one large room behind it: the best of three
            best = None
            for width in (9.0, 2.4, 0.0) if self.bays else (0.0,):
                wins = (self._bay_wins(width) if width else []) + plain
                hin = plans.HouseIn(self.bid, self.L, self.W, self.t, self.kind, self.storeys, self.sh, [w for w, _ in wins], [(d[0], d[1]) for d in doors], s.get('layout'))
                plan = plans.make_plan(hin)
                bad = (plans.validate(plan, hin) or self._blind_doors(plan)) if plan.floors else plan.errors
                score = -1.0 if bad else self._bay_fit(plan)[0]
                if best is None or score > best[0]:
                    best = (score, plan, wins, hin, bad)
            if not s.get('layout') and self.kind != 'industrial':
                best = self._library_plan(best, plain, doors) or best
                if best[1].floors and self._stray_doors(best[1]) and self.kind == 'house':
                    best = self._other_door(best, plain, doors) or best
            _, self.plan, wins, hin, bad = best
            if bad and hin.layout:
                self.notes.append(f'layout of the spec dropped, template instead: {"; ".join(bad[:3])}')
                hin.layout = None
                self.plan = plans.make_plan(hin)
                bad = plans.validate(self.plan, hin)
            if bad:
                print(f'house {self.bid}: plan rejected: {bad[:4]}')
                self.notes += bad
                self.plan, self.enter = None, False
        self.types = [t for _, t in wins]
        self._loggias()
        self._interior_rooms()
        self.holes = holes = self._holes(wins, doors)
        self._shell(self.rect, holes, attic)
        self._bays(self.wall_mat)
        self._annexes()
        for fl in (self.plan.floors if self.plan else []):
            self._floor(fl)
        self._features(holes)
        mill.trim(self)
        return self._cleaned()

    def _blind_doors(self, plan):
        """The outside doors of a plan (it can have some that the spec does not know) that open against another building."""
        out = []
        for d in plan.floors[0].doors:
            if d.kind == 'outer':
                sd = Side(d.side, self.rect)
                a0, a1 = sorted(((d.u if sd.along_u else d.v) + e for e in (0.0, d.hinge * d.w)))
                if self._covered(sd, a0 - 0.1, a1 + 0.1, deep=DOOR_ROOM):
                    out.append(f'the street door on {d.side} is behind an annex or a neighbour')
        return out

    def _stray_doors(self, plan):
        """Street doors that the plan made by itself in a facade where a photo shows none."""
        seen = {f['side'] for f in self.spec['facades'] if not f.get('inferred')} if 'parts' in self.spec else ()
        return [d for d in plan.floors[0].doors if d.kind == 'outer' and d.src < 0 and d.side in seen]

    def _other_door(self, best, wins, doors):
        """The template plan with its street door at another place, until it needs none in a facade that has none on the photo."""
        seen = {f['side'] for f in self.spec['facades'] if not f.get('inferred')}
        rows = [(doors[0][0], t) for t in (0.5, 0.3, 0.7, 0.15, 0.85)] if doors else []
        rows += [(n, t) for n in ('back', 'right', 'left') if n not in seen for t in (0.5, 0.3, 0.7, 0.15, 0.85)]
        for name, t in rows:
            sd = Side(name, self.rect)
            a = min(max(sd.at(t), sd.lo + 1.1), sd.hi - 1.1)
            if sd.len < 2.4 or self._covered(sd, a - 0.8, a + 0.8, deep=DOOR_ROOM):
                continue
            to = [(name, a, *(doors[0][2:] if doors else ('board', True)))]
            hin = plans.HouseIn(self.bid, self.L, self.W, self.t, self.kind, self.storeys, self.sh, [w for w, _ in wins], [(d[0], d[1]) for d in to], None)
            plan = plans.make_plan(hin)
            if plan.floors and not plans.validate(plan, hin) and not self._blind_doors(plan) and not self._stray_doors(plan):
                if any(f['side'] == doors[0][0] and f['door'] and not f.get('inferred') for f in self.spec['facades']) if doors else False:        # a door that no photo shows may stand elsewhere
                    self.notes.append(f'street door on {name}: no plan with the door of the photo')
                doors[:] = to
                return 0.0, plan, wins, hin, []
        return None

    def _library_plan(self, best, wins, doors):
        """A real plan of the type of this house (tools/street/archive.py), stretched to its rooms, as it is or mirrored: the first
        that the validator accepts with the windows and doors of this house, or None."""
        lib = plan_library(plan_key(self.spec))
        for v in lib['layouts'] if lib else ():
            for layout in stretched(v, self.L, self.W):
                hin = plans.HouseIn(self.bid, self.L, self.W, self.t, self.kind, self.storeys, self.sh, [w for w, _ in wins], [(d[0], d[1]) for d in doors], layout)
                plan = plans.make_plan(hin)
                if plan.floors and not plans.validate(plan, hin) and not self._blind_doors(plan) and not self._stray_doors(plan):
                    print(f'house {self.bid}: plan of {lib["programme"]["title"]}')
                    return 0.0, plan, wins, hin, []
        return None

    def _cleaned(self):
        clean([self.geo['solid'], self.geo['deco']])
        clean([g[n] for g in self.chunks.values() for n in ('solid', 'deco')])      # all chunks at once: a rail meets the flight above
        for g in self.chunks.values():
            clean([g['col']])
        return self

    def _interior_rooms(self):
        """The room list of the house: its order gives the part numbers."""
        self.rid = {}
        if not self.plan:
            return
        for fl in self.plan.floors:
            for i, r in enumerate(fl.rooms):
                self.rid[(fl.level, i)] = len(self.rooms)
                self.rooms.append(dict(name=r.name, kind=r.kind, c=r.chunk, level=fl.level, room=r))
                self.chunks.setdefault(r.chunk, {n: DGeo() for n in ('solid', 'deco', 'col')})

    def pseudo_room(self):
        """A room behind windows that nobody enters: it only lights them."""
        if self._pseudo is None or self._pseudo[1] >= 3:
            self.rooms.append(dict(name='', c=-1))
            self._pseudo = [len(self.rooms) - 1, 0]
        self._pseudo[1] += 1
        return self._pseudo[0]

    _pseudo = None

    def _holes(self, wins, doors):
        """The openings of the outer walls: dicts(side, a0, a1, y0, y1, kind, ...)."""
        out = []
        if self.plan:
            self._open_bays()
            # a window that the plan added must not look into the wall of a neighbour
            blind = [w for w in self.plan.windows if w.src < 0 and self._covered(Side(w.side, self.rect), w.a0, w.a1, w.floor * self.sh + w.sill)]
            for ws in [self.plan.windows] + [f.windows for f in self.plan.floors]:
                ws[:] = [w for w in ws if w not in blind]
            for w in self.plan.windows:
                if w.src >= 0 and self.types[w.src].startswith('bay '):
                    continue
                ty = self.types[w.src] if w.src >= 0 else 'two_sash' if w.a1 - w.a0 > 0.8 else 'one_sash'
                y = w.floor * self.sh + w.sill
                out.append(dict(side=w.side, a0=w.a0, a1=w.a1, y0=y, y1=y + w.h, kind='win', type=ty, room=self.rid[(w.floor, w.room)], floor=w.floor))
            for fl in self.plan.floors:
                for d in fl.doors:
                    if d.kind != 'outer':
                        continue
                    a = d.u if d.axis == 'u' else d.v
                    a0, a1 = sorted((a, a + d.hinge * d.w))
                    y = fl.level * self.sh
                    src = doors[d.src] if 0 <= d.src < len(doors) else (d.side, 0, 'board', True)
                    out.append(dict(side=d.side, a0=a0, a1=a1, y0=y, y1=y + d.h, kind='door', door=d, style=src[2], canopy=src[3], room=self.rid[(fl.level, d.room_a)]))
            sealed = set(self.plan.sealed)
            wins = [(w, t) for w, t in wins if w.floor in sealed]
            dummies = [doors[i] for i in self.plan.closed_doors]
        else:
            dummies = doors
        for w, ty in wins:
            if ty.startswith('bay '):
                continue
            y = w.floor * self.sh + w.sill
            out.append(dict(side=w.side, a0=w.a0, a1=w.a1, y0=y, y1=y + w.h, kind='win', type=ty, room=self.pseudo_room(), floor=w.floor))
        for side, a, style, canopy in dummies:
            out.append(dict(side=side, a0=a - 0.45, a1=a + 0.45, y0=0.0, y1=2.08, kind='door', door=None, style=style, canopy=canopy, room=-1))
        return out

    # ---- the outer shell
    def _shell(self, rect, holes, attic=(), top=None, roof=None, plinth_out=PLINTH_OUT, skip=(), mat=None, foot=PLINTH_TOP, stubs=()):
        """Walls, reveals, windows, plinth and roof of a rectangle. `skip`: sides without a wall (against the main house),
        `stubs`: [(side, a0, a1)] the parts of such a side that stand free beside the main house."""
        g = self.geo['solid']
        mat = mat or self.wall_mat
        s = self.spec
        shape = s['roof']['shape'] if roof is None else roof['shape']
        eave = self.eave if top is None else top
        sides = {n: Side(n, rect) for n in SIDES if n not in skip}
        self._plinth(rect, plinth_out, skip, foot)
        planes = roof['planes'] if roof else self._planes(rect, shape, eave)
        flat = shape == 'flat'
        voids = []              # (side, a0, a1, top): the bays stand before these parts of the walls
        if roof is None:
            slopes = {q: n for n, q in self._slopes(rect, eave).items()}
            self.main_planes = {} if flat else {slopes[q]: q for q in planes if q in slopes}
            self.dormers = self._wall_dormers()
            voids = [(b['side'], b['a0'], b['a1'], 99.0 if b['n'] == self.storeys and b['side'] in self.main_planes else b['n'] * self.sh) for b in self.bays]
        self.bodies.append((rect, [((0, 0, 1), eave + 0.05)] if flat else [((-gu, -gv, 1), c + ROOF_T / 2) for c, gu, gv in planes]))
        base = eave + PARAPET if flat else min(self._under(planes, *sd.P(a, 0, 0)[:2]) for sd in sides.values() for a in (sd.lo, sd.hi))
        ycuts = sorted({foot, base} | {round(q[3], 4) for q in voids if q[3] < base} | {round(h[q], 4) for h in holes for q in ('y0', 'y1')})
        gable_mat = mat
        low = s['wall'].get('low') if roof is None else None
        if low:
            ycuts = sorted({*ycuts, round(min(low['h'], base - 0.1), 4)})
        more = {n: self._skin_cuts(n) for n in sides} if roof is None else {}
        ycuts = self._thin(sorted({*ycuts, *(round(y, 4) for _, ys in more.values() for y in ys if foot < y < base)}))
        if 'gable' in s:
            gable_mat = parts.cover(s['gable']) if s['gable'] and roof is None else mat
        elif s['wall'].get('colour2') and not flat and self.kind == 'house':       # boards in the gable: a works has its brick up to the roof
            gable_mat = A('ex_boards_v', s['wall']['colour2'])
        elif not flat and not self.wood and roof is None and h01(self.bid, 'gable') < 0.45:
            gable_mat = A('ex_boards_v', ('#7a6a50', '#6b5038', '#8a8272')[int(h01(self.bid, 'gc') * 3)])
        for n, sd in sides.items():
            hs = [h for h in holes if h['side'] == n]
            vs = [q[1:] for q in voids if q[0] == n]
            acuts = {sd.lo, sd.hi} | {round(a, 4) for a in more.get(n, ((),))[0] if sd.lo < a < sd.hi} | {round(q[e], 4) for q in vs for e in (0, 1)} | {round(h[q], 4) for h in hs for q in ('a0', 'a1')}
            prof = lambda a: self._under(planes, *sd.P(a, 0, 0)[:2])
            if not flat:
                acuts |= {a for a in self._breaks(planes, sd) if sd.lo < a < sd.hi}
            acuts = self._thin(sorted(acuts))
            for a0, a1 in zip(acuts, acuts[1:]):
                for y0, y1 in zip(ycuts, ycuts[1:]):
                    m = ((a0 + a1) / 2, (y0 + y1) / 2)
                    if not any(h['a0'] < m[0] < h['a1'] and h['y0'] < m[1] < h['y1'] for h in hs) and not any(q[0] < m[0] < q[1] and m[1] < q[2] for q in vs):
                        sd.quad(g, a0, a1, 0, y0, y1, parts.cover(low) if low and m[1] < low['h'] else self._skin(n, *m, mat) if roof is None else mat)
                if not flat and not any(q[0] < (a0 + a1) / 2 < q[1] and q[2] > 50 for q in vs):
                    # the part under the roof: 2 cm into its thickness
                    p0, p1 = prof(a0) + 0.02, prof(a1) + 0.02
                    g.poly([sd.P(a0, 0, base), sd.P(a1, 0, base), sd.P(a1, 0, p1), sd.P(a0, 0, p0)], gable_mat if max(p0, p1) > base + 0.3 else mat, sd.n)
            for h in hs:
                self._reveal(sd, h, acuts, ycuts, mat)
                (self._window if h['kind'] == 'win' else self._door)(sd, h)
        if flat:
            self._flat_roof(rect, eave, sides)
        else:
            self._pitched(rect, planes, roof)
            for side, a, w in attic:
                if roof is None and any(q[0] == side for q in self.dormers):
                    continue
                self._attic_window(sides.get(side), a, w, planes, eave)
        for n, a0, a1 in stubs:
            sd = Side(n, rect)
            sd.quad(g, a0, a1, 0, self.gmin - self.y0 - 0.8, foot, A('ex_plinth', '#7b786f'))
            cuts = [a0, *sorted(a for a in self._breaks(planes, sd) if a0 + 0.01 < a < a1 - 0.01), a1]
            g.poly([sd.P(a0, 0, foot), sd.P(a1, 0, foot)] + [sd.P(a, 0, self._under(planes, *sd.P(a, 0, 0)[:2]) + 0.02) for a in cuts[::-1]], mat, sd.n)
        if self.wood and roof is None:
            e, w, bx = 0.025, 0.12, []
            u0, v0, u1, v1 = rect
            for u, du in ((u0, 1), (u1, -1)):
                for v, dv in ((v0, 1), (v1, -1)):
                    top_y = self._under(planes, u, v) + 0.01
                    f = lambda p, q: tuple(sorted((p, q)))
                    bx += [(*f(u - du * e, u + du * w), *f(v - dv * e, v), PLINTH_TOP, top_y, self.trim), (*f(u - du * e, u), *f(v, v + dv * w), PLINTH_TOP, top_y, self.trim)]
            po = plinth_out
            for q in range(0, 8, 2):
                union(self.geo['deco'], bx[q:q + 2], [(u0, u1, v0, v1, -5, 50), (u0 - po, u1 + po, v0 - po, v1 + po, -5, PLINTH_TOP)])

    def _skin_cuts(self, side):
        """The places (along the facade, heights) where the wall of the main body changes its cover (`_skin`)."""
        return (), ()

    def _skin(self, side, a, y, mat):
        return mat

    @staticmethod
    def _thin(cuts):
        """Cuts closer than 5 mm are one."""
        out = cuts[:1]
        for c in cuts[1:]:
            if c - out[-1] > 0.005:
                out.append(c)
            elif c == cuts[-1]:
                out[-1] = c
        return out

    def _plinth(self, rect, po, skip, foot):
        g = self.geo['solid']
        g.keep = 1
        u0, v0, u1, v1 = rect
        yb = self.gmin - self.y0 - 0.8
        mat = A('ex_plinth', '#7b786f')
        out = (u0 - (po if 'left' not in skip else 0), v0 - (po if 'street' not in skip else 0), u1 + (po if 'right' not in skip else 0), v1 + (po if 'back' not in skip else 0))
        for n in SIDES:
            if n in skip:
                continue
            so, si = Side(n, out), Side(n, rect)
            so.quad(g, so.lo, so.hi, 0, yb, foot, mat)
            g.poly([so.P(so.lo, 0, foot), so.P(so.hi, 0, foot), si.P(si.hi, 0, foot), si.P(si.lo, 0, foot)], mat, (0, 0, 1))
        g.keep = 0

    # ---- the roof: the lower envelope of planes (x0, gradient): h = c + gu * u + gv * v
    def _slopes(self, rect, eave):
        """The slope that rises from the top of each facade."""
        u0, v0, u1, v1 = rect
        a, b, c, d = (self.slope_of(n) for n in ('street', 'back', 'left', 'right'))
        return {'street': (eave - a * v0, 0, a), 'back': (eave + b * v1, 0, -b), 'left': (eave - c * u0, c, 0), 'right': (eave + d * u1, -d, 0)}

    def _planes(self, rect, shape, eave):
        u0, v0, u1, v1 = rect
        t = self.pitch
        S = self._slopes(rect, eave)
        if shape == 'shed':
            return [S[self.spec['roof'].get('fall') or ('back' if self.ridge_along else 'left')]]
        long_, ends = (('street', 'back'), ('left', 'right')) if self.ridge_along else (('left', 'right'), ('street', 'back'))
        out = [S[n] for n in long_]
        if shape == 'hip':
            out += [S[n] for n in ends]
        elif shape == 'half_hip':
            rise = t * (v1 - v0 if self.ridge_along else u1 - u0) / 2 * 0.6
            out += [(S[n][0] + rise, S[n][1], S[n][2]) for n in ends]
        return out

    @staticmethod
    def _under(planes, u, v):
        return min(c + gu * u + gv * v for c, gu, gv in planes)

    def _breaks(self, planes, sd):
        """The places along a facade where the envelope changes its plane."""
        out = []
        for i, p in enumerate(planes):
            for q in planes[i + 1:]:
                a = sd.P(0, 0, 0)
                f0 = (p[0] - q[0]) + (p[1] - q[1]) * a[0] + (p[2] - q[2]) * a[1]
                gr = (p[1] - q[1]) if sd.along_u else (p[2] - q[2])
                if abs(gr) > 1e-9:
                    x = -f0 / gr
                    pt = sd.P(x, 0, 0)
                    if abs(p[0] + p[1] * pt[0] + p[2] * pt[1] - self._under(planes, pt[0], pt[1])) < 1e-6:
                        out.append(round(x, 4))
        return out

    def _pitched(self, rect, planes, roof):
        rs = self.spec['roof']
        mat = A('ex_roof_' + (rs['mat'] if rs['mat'] != 'felt' or roof is None else 'metal'), rs['colour'])
        o = roof['out'] if roof else mill.roof_out(self.bid, dict.fromkeys(SIDES, EAVE_OUT))
        u0, v0, u1, v1 = rect
        R = [(u0 - o['left'], v0 - o['street']), (u1 + o['right'], v0 - o['street']), (u1 + o['right'], v1 + o['back']), (u0 - o['left'], v1 + o['back'])]
        cuts = [(b['side'], b['a0'], b['a1']) for b in self.bays if b['n'] == self.storeys and b['side'] in self.main_planes] + self.dormers if roof is None else ()
        if roof is not None and 'side' in roof:
            self._part_roof(rect, planes, mat, roof)
            return
        self._roof_pieces(R, planes, mat, cuts=cuts)
        self.planes = planes if roof is None else self.planes
        if roof is None:
            self._ridge_and_chimneys(rect, planes)

    def _ridge_and_chimneys(self, rect, planes):
        d = self.geo['deco']
        u0, v0, u1, v1 = rect
        rs = self.spec['roof']
        if rs['shape'] in ('gable', 'half_hip', 'hip'):
            # the ridge cap: a small roof 25 mm over the large one
            a0, a1 = (u0, u1) if self.ridge_along else (v0, v1)
            m = v0 + self.run_of('street') if self.ridge_along else u0 + self.run_of('left')
            q = (lambda a, x: (a, x)) if self.ridge_along else (lambda a, x: (x, a))
            full = self._under(planes[:2], *q((a0 + a1) / 2, m))
            over = mill.roof_out(self.bid, dict(left=EAVE_OUT))['left']
            step, b0, b1 = 0.05, a0 - over - 0.02, a1 + over + 0.02
            while b0 < b1 and self._under(planes, *q(b0, m)) < full - 0.02:
                b0 += step
            while b1 > b0 and self._under(planes, *q(b1, m)) < full - 0.02:
                b1 -= step
            if b1 - b0 > 0.5:
                mat = A('ex_metal', rs['colour'])
                w = 0.16
                y = lambda x: self._under(planes[:2], *q(a0, x)) + ROOF_T + 0.025
                for s in (-1, 1):
                    d.poly([(*q(b0, m), y(m)), (*q(b1, m), y(m)), (*q(b1, m + s * w), y(m + s * w)), (*q(b0, m + s * w), y(m + s * w))], mat, (0, 0, 1))
                    nh = q(0, s)
                    d.poly([(*q(b0, m + s * w), y(m + s * w) - 0.05), (*q(b1, m + s * w), y(m + s * w) - 0.05), (*q(b1, m + s * w), y(m + s * w)), (*q(b0, m + s * w), y(m + s * w))], mat, (*nh, 0))
                    for b, sg in ((b0, -1), (b1, 1)):
                        d.poly([(*q(b, m), y(m) - 0.05), (*q(b, m), y(m)), (*q(b, m + s * w), y(m + s * w)), (*q(b, m + s * w), y(m + s * w) - 0.05)], mat, (*q(sg, 0), 0))
        self.chim = []
        n = rs['chimneys']
        g = self.geo['solid']
        for i in range(n):
            t = (i + 0.5) / n if n > 1 else (0.38 if h01(self.bid, 'ch') < 0.5 else 0.62)
            a = (u0 + (u1 - u0) * t, v0 + self.run_of('street') + 0.42) if self.ridge_along else (u0 + self.run_of('left') + 0.42, v0 + (v1 - v0) * t)
            if rs['shape'] == 'shed':
                a = ((u0 + u1) / 2, (v0 + v1) / 2)
            hw, hd = 0.30, 0.22
            c = [(a[0] + x * hw, a[1] + y * hd) for x in (-1, 1) for y in (-1, 1)]
            yb = min(self._under(planes, *q) for q in c) + 0.03
            yt = max(self._under(planes, u, v) for u in (u0, a[0], u0 + self.run_of('left'), u1) for v in (v0, a[1], v0 + self.run_of('street'), v1)) + ROOF_T + 0.55
            self._chimney(g, a, hw, hd, yb, yt)

    def _chimney(self, g, a, hw, hd, yb, yt):
        how = self.spec['roof'].get('chimney')
        br, cap = 'dt_ex_brick_red', A('ex_concrete', '#8f8c85')
        if how:
            if how['kind'] != 'pipe':
                br = A('ex_plaster' if how['kind'] == 'plaster' else 'ex_brick_red', how['colour'])
            if how['kind'] != 'plaster' and how['kind'] != 'brick':
                pipe = A('ex_metal', how['colour'] if how['kind'] == 'pipe' else '#74787a')
                y0, y1 = (yb - 0.02, yt + 0.35) if how['kind'] == 'pipe' else (yt + 0.10, yt + 0.95)
                k16.cylinder(self.geo['deco'], a[0], a[1], y0, y1, 0.075, pipe, 8)
                k16.cylinder(self.geo['deco'], a[0], a[1], y1 + 0.06, y1 + 0.10, 0.13, pipe, 8)
                k16.cylinder(self.geo['deco'], a[0], a[1], y1 - 0.005, y1 + 0.061, 0.02, pipe, 5)
                if how['kind'] == 'pipe':
                    self.chim.append((a[0] - 0.13, a[0] + 0.13, a[1] - 0.13, a[1] + 0.13))
                    return
        b = [(a[0] - hw, a[0] + hw, a[1] - hd, a[1] + hd, yb, yt, br), (a[0] - hw - 0.04, a[0] + hw + 0.04, a[1] - hd - 0.04, a[1] + hd + 0.04, yt, yt + 0.07, br),
             (a[0] - hw - 0.01, a[0] + hw + 0.01, a[1] - hd - 0.01, a[1] + hd + 0.01, yt + 0.07, yt + 0.11, cap)]
        union(g, b, [(a[0] - hw - 0.04, a[0] + hw + 0.04, a[1] - hd - 0.04, a[1] + hd + 0.04, yb - 1, yb)])
        self.chim.append((a[0] - hw, a[0] + hw, a[1] - hd, a[1] + hd))

    def _felt(self, g, u0, v0, u1, v1, y):
        """The felt of a flat roof. On a hall one picture of 2 m lay a thousand times side by side: there each repair has its own tone and its own turn
        of the picture, and ventilators stand in two rows."""
        L, W = u1 - u0, v1 - v0
        if L * W < 320:
            g.poly([(u0, v0, y), (u1, v0, y), (u1, v1, y), (u0, v1, y)], 'dt_ex_roof_felt', (0, 0, 1))
            return
        r = lambda *k: detail_mix(self.bid, 'felt', *k)
        nu, nv = (max(2, round(a / 5.0)) for a in (L, W))
        cut = lambda a, n, key: [0.0] + [a * (k + 0.5 * (r(key, k) - 0.5)) / n for k in range(1, n)] + [a]
        U, V = cut(L, nu, 'u'), cut(W, nv, 'v')
        tones = ('#3a3835', '#45433f', '#4f4c47', '#57544e', '#3f3d3b', '#4a4742', '#625e56')
        for i in range(nu):
            for j in range(nv):
                a, b, c, d = u0 + U[i], v0 + V[j], u0 + U[i + 1], v0 + V[j + 1]
                su, sv, ou, ov = (1 if r(i, j, 'a') < 0.5 else -1), (1 if r(i, j, 'b') < 0.5 else -1), r(i, j, 'c'), r(i, j, 'd')
                uv = [(ou + su * x / 2.0, ov + sv * z / 2.0) for x, z in ((a, b), (c, b), (c, d), (a, d))]
                wide = 0.62 * r('row', j) + 0.38 * r(i, j)                                             # a strip of one age along the roof, some patches in it
                g.poly([(a, b, y), (c, b, y), (c, d, y), (a, d, y)], A('ex_roof_felt', tones[int(wide * len(tones))]), (0, 0, 1), uv=[(p, q) for p, q in (uv if su * sv > 0 else [(q, p) for p, q in uv])])
        if self.kind == 'industrial':
            dark = A('ex_metal', '#6b6f70')
            for k in range(max(1, int(L // 14))):
                for w in (0.3, 0.7):
                    a, b = u0 + L * (k + 0.5) / max(1, int(L // 14)), v0 + W * w
                    if r('vent', k, w) < 0.8:
                        k16.cylinder(self.geo['deco'], a, b, y - 0.02, y + 0.75, 0.24, dark, 8)
                        k16.cylinder(self.geo['deco'], a, b, y + 0.80, y + 0.98, 0.42, dark, 8)
                        k16.cylinder(self.geo['deco'], a, b, y + 0.745, y + 0.805, 0.15, dark, 6)

    def _flat_roof(self, rect, eave, sides):
        g = self.geo['solid']
        u0, v0, u1, v1 = rect
        t, yd, yt = 0.25, eave + 0.1, eave + PARAPET
        q = t - TUCK
        self._felt(g, u0 + q, v0 + q, u1 - q, v1 - q, yd)
        inner = (u0 + t, v0 + t, u1 - t, v1 - t)
        for n in sides:
            si = Side(n, inner)
            si.quad(g, si.lo, si.hi, 0, yd, yt, self.wall_mat, out=False)
        e, m = 0.05, A('ex_metal', '#7f8484')
        ring = lambda a, b, y0, y1, *x: [(u0 - a, u1 + a, v0 - a, v0 + b, y0, y1, *x), (u0 - a, u1 + a, v1 - b, v1 + a, y0, y1, *x),
                                         (u0 - a, u0 + b, v0 + b, v1 - b, y0, y1, *x), (u1 - b, u1 + a, v0 + b, v1 - b, y0, y1, *x)]
        union(g, ring(e, t + e, yt, yt + 0.04, m), ring(0, t, yt - 0.3, yt))
        self.chim, self.planes = [], None
        for i in range(self.spec['roof']['chimneys']):
            a = (u0 + (u1 - u0) * (i + 0.5) / self.spec['roof']['chimneys'], v0 + (v1 - v0) * 0.6)
            union(g, [(a[0] - 0.6, a[0] + 0.6, a[1] - 0.25, a[1] + 0.25, yd, yd + 0.9, 'dt_ex_brick_red'), (a[0] - 0.66, a[0] + 0.66, a[1] - 0.31, a[1] + 0.31, yd + 0.9, yd + 0.98, A('ex_concrete', '#8f8c85'))],
                  [(a[0] - 0.66, a[0] + 0.66, a[1] - 0.31, a[1] + 0.31, yd - 1, yd)])

    # ---- windows and doors of the facades
    def _depths(self, h):
        """(front of the frame, back of the frame) in the wall."""
        if h['kind'] == 'win':
            if h['type'] == 'loggia':
                return self.t, self.t
            return (0.010, 0.060) if self.wood else (0.095, 0.145)
        d = h['door']
        inward = d is not None and d.swing * (Side(h['side'], self.rect).inw) > 0
        return (self.t - 0.09, self.t - 0.01) if inward else (0.02, 0.10)

    def _reveal(self, sd, h, acuts, ycuts, mat):
        g = self.geo['solid']
        f0, f1 = self._depths(h)
        a0, a1, y0, y1 = h['a0'], h['a1'], h['y0'], h['y1']
        ac = [a0] + [a for a in acuts if a0 + 1e-3 < a < a1 - 1e-3] + [a1]
        yc = [y0] + [y for y in ycuts if y0 + 1e-3 < y < y1 - 1e-3] + [y1]
        along = (1, 0, 0) if sd.along_u else (0, 1, 0)
        plain = 'dt_in_plaster' if h['kind'] == 'win' else A('in_plaster', '#cfcabb')
        for d0, d1, m, part in ((0.0, f0, mat, 0), (f1, self.t, plain, max(0, h['room']))):
            if d1 - d0 < 1e-3:
                continue
            geo = g
            geo.part = part
            for p, q in zip(yc, yc[1:]):
                for a, s in ((a0, 1), (a1, -1)):
                    geo.poly([sd.P(a, d0, p), sd.P(a, d1, p), sd.P(a, d1, q), sd.P(a, d0, q)], m, tuple(s * v for v in along))
            for p, q in zip(ac, ac[1:]):
                geo.poly([sd.P(p, d0, y1), sd.P(q, d0, y1), sd.P(q, d1, y1), sd.P(p, d1, y1)], m, (0, 0, -1))
                if h['kind'] == 'win':
                    geo.poly([sd.P(p, d0, y0), sd.P(q, d0, y0), sd.P(q, d1, y0), sd.P(p, d1, y0)], m, (0, 0, 1))
            geo.part = 0
        if h['kind'] == 'door':
            g.keep = 1
            sd_mat = A('ex_concrete', '#9a978f')
            for p, q in zip(ac, ac[1:]):
                g.poly([sd.P(p, 0, y0), sd.P(q, 0, y0), sd.P(q, self.t - TUCK, y0), sd.P(p, self.t - TUCK, y0)], sd_mat, (0, 0, 1))
            g.keep = 0

    def _lattice(self, g, sd, rects, d0, d1, mat, hole=None, axes='xyz'):
        """Bars (a0, a1, y0, y1) of one depth as one body; `hole`: the opening they stand in (no faces against it)."""
        solids = []
        if hole:
            a0, a1, y0, y1 = hole
            solids = [sd.b6(a0 - 1, a0, d0, d1, y0 - 1, y1 + 1), sd.b6(a1, a1 + 1, d0, d1, y0 - 1, y1 + 1), sd.b6(a0, a1, d0, d1, y1, y1 + 1), sd.b6(a0, a1, d0, d1, y0 - 1, y0)]
        union(g, [(*sd.b6(a0, a1, d0, d1, y0, y1), mat) for a0, a1, y0, y1 in rects], solids)

    def _casing(self, sd, a0, a1, y0, y1, w=0.10, e=0.025, bottom=True, top_extra=0.03):
        """Наличник: boards round an opening, `e` proud of the wall."""
        r = [(a0 - w, a0, y0 - (w if bottom else 0), y1 + w), (a1, a1 + w, y0 - (w if bottom else 0), y1 + w), (a0, a1, y1, y1 + w)]
        if bottom:
            r.append((a0, a1, y0 - w, y0))
        bx = [(*sd.b6(p, q, -e, 0, s, t), self.trim) for p, q, s, t in r]
        bx.append((*sd.b6(a0 - w - top_extra, a1 + w + top_extra, -e - 0.03, 0, y1 + w, y1 + w + 0.03), self.trim))
        union(self.geo['deco'], bx, [sd.b6(sd.lo - 1, sd.hi + 1, 0, 0.2, y0 - 2, y1 + 2)])

    def _window(self, sd, h):
        d = self.geo['deco']
        a0, a1, y0, y1, ty, room = h['a0'], h['a1'], h['y0'], h['y1'], h['type'], h['room']
        if ty == 'loggia':
            return self._loggia(sd, h)
        f0, f1 = self._depths(h)
        w, ht = a1 - a0, y1 - y0
        plastic = ty == 'plastic' or (self.style == 'mixed' and ty in ('two_sash', 'three_sash'))
        mat = A('ex_trim', '#f1f1ee') if plastic else self.trim
        b, m = (0.065, 0.075) if plastic else (0.05, 0.06)
        bars = [(a0, a0 + b, y0, y1), (a1 - b, a1, y0, y1), (a0 + b, a1 - b, y0, y0 + b), (a0 + b, a1 - b, y1 - b, y1)]
        v = lambda t, lo=y0, hi=y1: bars.append((a0 + w * t - m / 2, a0 + w * t + m / 2, lo + b, hi - b))
        hz = lambda t, p=0.0, q=1.0, mm=m: bars.append((max(a0 + b, a0 + w * p), min(a1 - b, a0 + w * q), y0 + ht * t - mm / 2, y0 + ht * t + mm / 2))
        if ty == 'balcony_door':
            bars.append((a0 + b, a0 + w * 0.5, y0 + b, y0 + 0.62))
            v(0.5)
            hz(0.93 / max(ht, 1.0), 0.5, 1.0)
        elif ty in ('three_sash', 'shop') and w > 1.0:
            v(0.27 if ty == 'three_sash' else 0.33)
            v(0.73 if ty == 'three_sash' else 0.67)
            if not plastic and ty == 'three_sash':
                hz(0.7, 0.27, 0.73)
        elif ty == 'small_panes':
            v(0.5)
            for t in (1 / 3, 2 / 3):
                hz(t, mm=0.03)
        elif ty == 'glass_block':
            for i in range(1, max(2, round(w / 0.2))):
                v(i / max(2, round(w / 0.2)))
            for i in range(1, max(2, round(ht / 0.2))):
                hz(i / max(2, round(ht / 0.2)))
        elif ty != 'one_sash' and w > 0.75:
            v(0.5)
            if not plastic:
                hz(0.7, 0.0, 0.5)               # форточка
        self._lattice(d, sd, bars, f0, f1, mat, (a0, a1, y0, y1))
        # the pane: one quad, 5 mm into the frame
        e = b - 0.005
        g = self.geo['glass']
        g.part = len(self.panes)
        q = (a0 + e, a1 - e) if sd.left_first() else (a1 - e, a0 + e)
        dg = (f0 + f1) / 2
        g.poly([sd.P(q[0], dg, y0 + e), sd.P(q[1], dg, y0 + e), sd.P(q[1], dg, y1 - e), sd.P(q[0], dg, y1 - e)], 'dt_glass', sd.n, uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
        u = self.dir((1, 0) if sd.along_u else (0, 1))
        s = 1 if sd.left_first() else -1
        self.panes.append(dict(c=self.wr(sd.P((a0 + a1) / 2, dg, (y0 + y1) / 2)), u=[round(s * c, 5) for c in u], w=round(w - 2 * e, 3), h=round(ht - 2 * e, 3), room=room))
        # the blind (drawn while the chunk of the room is not loaded) and the curtains, lit by the lamp of the room
        g = self.geo['blind']
        g.part = room
        c = ('#cfc6b2', '#b9ad94', '#c4b8a6', '#a9a392')[int(h01(self.bid, room, 'blind') * 4)]
        sd.quad(g, a0, a1, self.t - 0.02, y0, y1, A('blind', c))
        if ty != 'glass_block':
            self._curtains(sd, h, f1)
        # the tin sill outside
        if ty != 'balcony_door':
            d.part = 0
            sd.box(d, a0 - 0.04, a1 + 0.04, -0.05, f0, y0 - 0.015, y0 + 0.02, A('ex_metal', '#8d9192'), skip=('in',))
        if self.spec['nalichnik']:
            self._casing(sd, a0, a1, y0, y1)

    def _curtains(self, sd, h, f1):
        """Тюль and drapes in the reveal: folded sheets between the frame and the blind."""
        r = self.rooms[h['room']]
        kind = r.get('kind')
        if kind in ('stair', 'store', 'workshop', 'corridor') or (self.kind in ('public', 'industrial') and kind != 'office'):
            return
        d = self.geo['deco']
        d.part = h['room']
        a0, a1, y0, y1 = h['a0'] + 0.008, h['a1'] - 0.008, h['y0'] + 0.045, h['y1'] - 0.012
        w = a1 - a0
        dm = (f1 + self.t - 0.02) / 2
        key = (self.bid, h['room'])
        tul = A('in_fabric', ('#f0eee6', '#e9e3d2')[h01(*key, 't') < 0.4])
        pick = h01(*key, 'cur')
        col = ('#a8674a', '#8c8f5a', '#b59a5c', '#7d6a80', '#9a4a42', '#6f8590')[int(h01(*key, 'c') * 6)]
        if kind in ('kitchen', 'bath') or (kind is None and pick < 0.3):
            low = (y1 - y0) * (0.45 if kind != 'bath' else 0.72)
            if kind != 'bath':                          # a low window: one cloth, the two would hang in each other
                low = min(low, y1 - y0 - 0.26)
            if low > 0.1:
                self._cloth(d, sd, a0, a1, dm, y0, y0 + low, tul, 0.012)
            if kind != 'bath':
                self._cloth(d, sd, a0, a1, dm, y1 - 0.22, y1, tul if pick < 0.5 else A('in_fabric', col), 0.012)
            return
        if pick < 0.12:
            return
        self._cloth(d, sd, a0, a1, dm + 0.012, y1 - 0.24, y1, tul, 0.010)
        part = 0.17 + 0.1 * h01(*key, 'w')
        m = A('in_fabric', col) if pick > 0.4 else tul
        for q0, q1 in ((a0, a0 + w * part), (a1 - w * part, a1)):
            self._cloth(d, sd, q0, q1, dm - 0.018, y0, y1 - 0.02, m, 0.014)

    def _cloth(self, g, sd, a0, a1, d, y0, y1, mat, amp):
        n = max(2, int(round((a1 - a0) / 0.07)))
        pt = [(a0 + (a1 - a0) * i / n, d + (amp if i % 2 else -amp)) for i in range(n + 1)]
        s = 0.0
        for (p, dp), (q, dq) in zip(pt, pt[1:]):
            l = math.hypot(q - p, dq - dp)
            g.poly([sd.P(p, dp, y0), sd.P(q, dq, y0), sd.P(q, dq, y1), sd.P(p, dp, y1)], mat, sd.n, uv=self._cuv(sd, (s, s + l), (y0, y1), g, p, q))
            s += l

    @staticmethod
    def _cuv(sd, s, y, g, p, q):
        return [(s[0] / 0.5, y[0] / 0.5), (s[1] / 0.5, y[0] / 0.5), (s[1] / 0.5, y[1] / 0.5), (s[0] / 0.5, y[1] / 0.5)]

    def _attic_window(self, sd, a, w, planes, eave):
        """A window in the gable: nobody can enter the attic, its blind stays."""
        if sd is None:
            return
        y0 = eave + 0.45
        wd, ht = min(w['w'], 1.1), min(w['h'], 1.1)
        a = min(max(a, sd.lo + 0.6), sd.hi - 0.6)
        top = min(self._under(planes, *sd.P(q, 0, 0)[:2]) for q in (a - wd / 2 - 0.12, a + wd / 2 + 0.12))
        ht = min(ht, top - 0.2 - y0)
        if ht < 0.4:
            return
        if self._covered(sd, a - wd / 2, a + wd / 2, y0):
            return
        self._flat_window(sd, a, wd, y0, y0 + ht)

    def _flat_window(self, sd, a, wd, y0, y1):
        """A window that stands on the face of a wall: the wall has no hole."""
        d = self.geo['deco']
        a0, a1 = a - wd / 2, a + wd / 2
        # a shallow box on the wall: the gable has no hole
        self._casing(sd, a0, a1, y0, y1, w=0.08, e=0.045)
        room = self.pseudo_room()
        b = 0.04
        bars = [(a0, a0 + b, y0, y1), (a1 - b, a1, y0, y1), (a0 + b, a1 - b, y0, y0 + b), (a0 + b, a1 - b, y1 - b, y1), (a - 0.02, a + 0.02, y0 + b, y1 - b)]
        self._lattice(d, sd, bars, -0.035, -0.015, self.trim, (a0, a1, y0, y1))
        g = self.geo['blind']
        g.part = room
        sd.quad(g, a0, a1, -0.006, y0, y1, A('blind', '#8a8578'))
        g = self.geo['glass']
        g.part = len(self.panes)
        q = (a0 + b, a1 - b) if sd.left_first() else (a1 - b, a0 + b)
        g.poly([sd.P(q[0], -0.025, y0 + b), sd.P(q[1], -0.025, y0 + b), sd.P(q[1], -0.025, y1 - b), sd.P(q[0], -0.025, y1 - b)], 'dt_glass', sd.n, uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
        u = self.dir((1, 0) if sd.along_u else (0, 1))
        s = 1 if sd.left_first() else -1
        self.panes.append(dict(c=self.wr(sd.P(a, -0.025, (y0 + y1) / 2)), u=[round(s * c, 5) for c in u], w=round(wd - 2 * b, 3), h=round(y1 - y0 - 2 * b, 3), room=room))

    def _leaf(self, sd_u, hinge, end, line, y, h, t, swing, style, tint, kind, c, rooms, ext):
        """A door of the client: hinge and end = the two ends of the leaf along the wall (u or v), `line` = the plane of
        its middle, `swing` = +-1 the side of `line` that it opens to."""
        pt = (lambda a: (a, line, y)) if sd_u else (lambda a: (line, a, y))
        s = 1 if end > hinge else -1
        d = (s, 0) if sd_u else (0, s)
        th = self.yaw(d)
        n = self.dir((0, swing) if sd_u else (swing, 0))
        # rotation.y by +90 degrees turns (cos, -sin) to (-sin, -cos)
        plus = (-math.sin(th), -math.cos(th))
        sg = 1 if plus[0] * n[0] + plus[1] * n[2] > 0 else -1
        lin = tex.k.srgb_to_linear(tex.k.rgb(tint)) / np.array(tex.MEANS.get(LEAF_MAT[style], (0.8, 0.8, 0.8)))
        self.doors.append(dict(at=self.wr(pt(hinge)), yaw=round(th, 5), w=round(abs(end - hinge), 3), h=round(h, 3), t=t, style=style, tint=[round(float(min(1, v)), 4) for v in lin],
                               kind=kind, open=round(sg * math.radians(92), 4), c=c, ext=ext, rooms=rooms))

    def _door(self, sd, h):
        d = self.geo['deco']
        a0, a1, y0, y1 = h['a0'], h['a1'], h['y0'], h['y1']
        f0, f1 = self._depths(h)
        b = 0.05
        self._lattice(d, sd, [(a0, a0 + b, y0, y1), (a1 - b, a1, y0, y1), (a0 + b, a1 - b, y1 - b, y1)], f0, f1, self.trim, (a0, a1, y0, y1))
        if self.spec['nalichnik']:
            self._casing(sd, a0, a1, y0, y1, bottom=False)
        dr = h['door']
        colour = next((f['door'].get('colour') for f in self.spec['facades'] if f['side'] == sd.name and f['door']), None) or \
            ('#6b4a30', '#4f5d4a', '#7a5434', '#5b3a28', '#54616a')[int(h01(self.bid, 'door') * 5)]
        if dr is None:
            # a door that nobody opens: the leaf is part of the wall
            g = self.geo['solid']
            sd.quad(g, a0 + b, a1 - b, f0 + 0.03, y0, y1 - b, A('ex_boards_v', colour))
        else:
            hinge = dr.u if dr.axis == 'u' else dr.v
            s = dr.hinge
            hinge, end = hinge + s * (b + 0.004), hinge + s * (dr.w - b - 0.004)
            line = sd.P(0, (f0 + f1) / 2, 0)[1 if sd.along_u else 0]
            style = {'padded': 'panel'}.get(h['style'], h['style'])
            self._leaf(sd.along_u, hinge, end, line, y0 + 0.012, y1 - y0 - b - 0.016, 0.05, dr.swing, style, colour, 'metal' if style == 'metal' else 'wood', self.rooms[h['room']]['c'], [h['room'], -1], True)
        self._porch(sd, h)

    def _steps_to(self, sd, p0, p1, dep, top, others):
        """(sides, front) for `_flight`: the steps go straight on, but to the sides where a fence leaves no room for a person before them."""
        import detail_yard
        A, B = detail_yard.fence_lines()
        # a neighbour is in the way like a fence
        c = self.world((self.L / 2, self.W / 2, 0))
        S = [(p, q) for i in np.nonzero(np.hypot(*(CENTRES - (c[0], c[2])).T) < 40)[0].tolist() if i != self.bid for r in [TOWN['buildings'][i]['pts']] for p, q in zip(r, r[1:] + r[:1])]
        if S:
            S = np.array(S)
            A, B = np.concatenate([A.reshape(-1, 2), S[:, 0]]), np.concatenate([B.reshape(-1, 2), S[:, 1]])
        out = 0.30 * max(0, math.ceil((top - self.ground_at(*sd.P((p0 + p1) / 2, -dep - 0.6, 0)[:2])) / 0.17 - 1))
        if not len(A):
            return (False, False), True
        at = np.array([self.world(sd.P(a, -q, 0))[::2] for a in np.linspace(p0, p1, 5) for q in (dep, dep + out / 2, dep + out)])
        if detail_yard.seg_dist(at, A, B).min() > 0.95:
            return (False, False), True
        free = []
        for a, s in ((p0, -1), (p1, 1)):
            e = a + s * (out + 0.8)
            lo, hi = min(a, e), max(a, e)
            end = np.array([self.world(sd.P(q, -d, 0))[::2] for q in np.linspace(a, e, 5) for d in (0.6, dep)])
            free.append(not self._covered(sd, lo, hi, deep=dep) and not any(h_['a0'] < hi + 0.4 and lo - 0.4 < h_['a1'] for h_ in others) and detail_yard.seg_dist(end, A, B).min() > 0.3)
        if not any(free):
            return (False, False), True                                 # narrow, but the check of the ways says whether it is enough
        return tuple(free), False

    def _landing(self, sd, p0, p1, dep):
        """How deep a landing may be: in the gap between two houses a person still passes it, also when the neighbour has one there."""
        c = self.world((self.L / 2, self.W / 2, 0))
        rings = [TOWN['buildings'][i]['pts'] for i in np.nonzero(np.hypot(*(CENTRES - (c[0], c[2])).T) < 40)[0].tolist() if i != self.bid]
        for q in np.arange(0.9, 3.2, 0.1):
            if any(inside(r, *self.world(sd.P(a, -float(q), 0))[::2]) for r in rings for a in np.linspace(p0, p1, 5)):
                return min(dep, max(0.7, float(q) / 2 - 0.42))
        return dep

    def _porch(self, sd, h):
        """The slab and the steps before a street door, the canopy over it."""
        a0, a1 = h['a0'], h['a1']
        ac, w = (a0 + a1) / 2, max(1.5, a1 - a0 + 0.6)
        dep, top = 1.35, h['y0'] - 0.03
        p0, p1 = max(sd.lo - 0.3, ac - w / 2), min(sd.hi + 0.3, ac + w / 2)
        # two doors side by side: each porch and canopy ends before the middle of the wall between them
        others = [h_ for h_ in self.holes if h_ is not h and h_['kind'] == 'door' and h_['side'] == sd.name and abs(h_['y0'] - h['y0']) < 1.0]
        m0 = max([(h_['a1'] + a0) / 2 + 0.02 for h_ in others if h_['a1'] <= a0 + 0.001], default=-1e9)
        m1 = min([(h_['a0'] + a1) / 2 - 0.02 for h_ in others if h_['a0'] >= a1 - 0.001], default=1e9)
        p0, p1 = max(p0, m0), min(p1, m1)
        mat = A('ex_concrete', '#a09d95') if not self.wood else A('ex_boards_h', '#7d7462')
        dep = self._landing(sd, p0, p1, dep)
        if top - min(self.ground_at(*sd.P(a, -q, 0)[:2]) for a in (p0, ac, p1) for q in (0.3, dep)) > 0.04:
            sides, front = self._steps_to(sd, p0, p1, dep, top, others)
            if not front:
                dep = max(dep, 0.95)            # a person walks down between the wall and the rail
            self._flight(sd, p0, p1, dep, top, mat, sides, front)
            self.fronts.append((sd.name, self.flights[-1][3][0] - 0.05, self.flights[-1][3][1] + 0.05, -9.0, top + 0.05))
        roofed = any(p['open'] and Side(p['side'], self.rect).name == sd.name and (r[0] < ac < r[2] if sd.along_u else r[1] < ac < r[3]) for r, p in ((self.annex[i], p) for i, p in self.part_at.items()))
        if not h['canopy'] or roofed:
            return
        d = self.geo['deco']
        y = h['y1'] + 0.32
        cw = w / 2 + 0.12
        # its ends run into the wall: none of their faces in the plane of a reveal or a trim of the opening beside the door
        near = [q + s * e for h_ in self.holes if h_['side'] == sd.name for q, s in ((h_['a0'], -1), (h_['a1'], 1)) for e in (0.0, 0.04, 0.05, 0.10, 0.13, -0.05)] + [sd.lo, sd.hi]
        if self.wood:               # the corner boards
            near += [sd.lo - 0.025, sd.lo + 0.12, sd.hi - 0.12, sd.hi + 0.025]
        # nor its ends or its front in the plane of a wall or a roof edge of an annex or a bay
        rs = [(r, 0.25) for _, r, _, _ in self._annex_rects()] + [(b['rect'], 0.35) for b in self.bays]
        beside = lambda k: [q for r, e in rs for q in (r[k], r[k] - e, r[k + 2], r[k + 2] + e)]
        near += beside(0 if sd.along_u else 1) + [q for s, *ends in self.dormers if s == sd.name for q in ends]       # a wide dormer cuts the eave there
        m, front = 1 if sd.along_u else 0, 1.15
        while any(abs(sd.P(0, -front, 0)[m] - q) < 0.005 for q in beside(m)):
            front -= 0.007
        for i in range(40):
            c0, c1 = max(ac - cw, m0 + i * 0.007), min(ac + cw, m1 - i * 0.007)
            if all(abs(p + s * e - q) > 0.005 for p, s in ((c0, 1), (c1, -1)) for e in (0.0, 0.065, 0.115) for q in near):
                break
            cw += 0.007
        roof = self.spec['roof']
        cm = A('ex_roof_metal', roof['colour']) if roof['mat'] in ('metal', 'slate', 'tile') else A('ex_concrete', '#8f8c85')
        P = lambda a, q, z: sd.P(a, q, z)
        self.fronts.append((sd.name, c0 - 0.03, c1 + 0.03, y - 0.25, y + 0.09))
        und = A('ex_boards_h', '#8f8570')
        k16.hexa(d, [P(c0, 0.04, y), P(c1, 0.04, y), P(c1, -front, y - 0.22), P(c0, -front, y - 0.22), P(c0, 0.04, y + 0.05), P(c1, 0.04, y + 0.05), P(c1, -front, y - 0.17), P(c0, -front, y - 0.17)],
                 lambda key, fc, nh: cm if key == '+z' else und)
        for a in (c0 + 0.09, c1 - 0.09):
            k16.beam(d, P(a, 0.03, y - 0.75), P(a, -0.95, y - 0.17), 0.05, 0.05, self.trim)

    porch = None

    # ---- annexes: closed parts of the outline
    def _annex_rects(self):
        """The annexes as (number, rectangle, side against the main house or None, depth). `_annexes` and the outbuildings use it."""
        used = [[0.0, self.W], [0.0, self.L]]       # the planes of the walls: at a fixed v, at a fixed u
        for h in self.holes:
            used[h['side'] in ('street', 'back')] += [q + e * k for q, e in ((h['a0'], -1), (h['a1'], 1)) for k in ((0, 0.04, 0.10, 0.13) if self.spec['nalichnik'] else (0, 0.04))]       # with their trims
        if self.wood:               # the corner boards
            for k, m in enumerate((self.W, self.L)):
                used[k] += [-0.025, 0.12, m - 0.12, m + 0.025]
        for i, r in enumerate(self.annex):
            mr = self.rect
            # the side against the main house: the largest contact
            contact = {'left': (abs(r[0] - mr[2]), min(r[3], mr[3]) - max(r[1], mr[1])), 'right': (abs(r[2] - mr[0]), min(r[3], mr[3]) - max(r[1], mr[1])),
                       'street': (abs(r[1] - mr[3]), min(r[2], mr[2]) - max(r[0], mr[0])), 'back': (abs(r[3] - mr[1]), min(r[2], mr[2]) - max(r[0], mr[0]))}
            ok = [n for n, (gap, ln) in contact.items() if gap < 0.6 and ln > 0.8]
            c = max(ok, key=lambda n: contact[n][1]) if ok else None
            e = 0.035 * (i + 1)                          # its faces stay out of the planes of the main house
            q = {'left': r[0] + e, 'street': r[1] + e, 'right': r[2] - e, 'back': r[3] - e}
            if c:
                q[c] = {'left': mr[2] - 0.06, 'right': mr[0] + 0.06, 'street': mr[3] - 0.06, 'back': mr[1] + 0.06}[c]
            # no wall of an annex in the plane of another one
            for n in SIDES:
                k, s = n in ('left', 'right'), 1 if n in ('left', 'street') else -1
                for _ in range(40):
                    if not any(abs(p - v) < 0.008 for v in used[k] for p in (q[n], q[n] - s * 0.25)):          # its wall, the edge of its roof
                        break
                    q[n] += s * 0.011
                used[k] += [q[n], q[n] - s * 0.25]
            rect = (q['left'], q['street'], q['right'], q['back'])
            if rect[2] - rect[0] < 0.8 or rect[3] - rect[1] < 0.8:
                continue
            depth = (rect[2] - rect[0]) if c in ('left', 'right') else (rect[3] - rect[1])
            yield i, rect, c, depth

    def _annexes(self):
        mr = self.rect
        for i, rect, c, depth in self._annex_rects():
            if c and i in self.part_at and not self.arched:
                self._part(i, rect, c, self.part_at[i])
                continue
            q = dict(left=rect[0], street=rect[1], right=rect[2], back=rect[3])
            t = 0.2
            limit = self.eave - 0.45 - EAVE_OUT * (self.slope_of({'left': 'right', 'right': 'left', 'street': 'back', 'back': 'street'}[c]) if c else self.pitch) if self.spec['roof']['shape'] != 'flat' else self.eave - 0.2
            ye = min(2.45, limit - t * depth) - 0.07 * i
            vault = self.arched and c and c not in self.ends
            if vault:                                   # it has its own wall behind the face of the base; its roof runs into the sheet of the vault
                q[c] = {'left': mr[2] - 0.03, 'right': mr[0] + 0.03, 'street': mr[3] - 0.03, 'back': mr[1] + 0.03}[c]
                rect = (q['left'], q['street'], q['right'], q['back'])
            if self.arched and c in self.ends:          # the end wall leans back at its corners: the annex stays before it
                lo, hi = ('street', 'back') if self.axis_u else ('left', 'right')
                e = self._arch_edge(ye + t * depth + ROOF_T) + 0.03
                q[lo], q[hi] = max(q[lo], e), min(q[hi], self.S - e)
                rect = (q['left'], q['street'], q['right'], q['back'])
            if ye < 1.7:
                ye, t = 1.9 - 0.07 * i, 0.08
            far = {'left': 'right', 'right': 'left', 'street': 'back', 'back': 'street'}.get(c, 'back')
            u0, v0, u1, v1 = rect
            plane = {'street': (ye - t * v0, 0, t), 'back': (ye + t * v1, 0, -t), 'left': (ye - t * u0, t, 0), 'right': (ye + t * u1, -t, 0)}[far]
            out = {n: 0.25 for n in SIDES}
            if c:
                out[c] = -0.01 if not vault else self._arch_edge(ye + t * depth + ROOF_T)
            # an extension that is wider than its contact with the main house has a wall beside it; its roof ends in that wall
            stubs = []
            if c and not vault:
                k = 0 if Side(c, rect).along_u else 1
                stubs = [(c, p, q) for p, q in ((rect[k], min(mr[k] + 0.01, rect[k + 2])), (max(mr[k + 2] - 0.01, rect[k]), rect[k + 2])) if q - p > 0.02]
                if stubs:
                    out[c] = 0.02
            holes = []
            for n in SIDES:
                sd = Side(n, rect)
                a = (sd.lo + sd.hi) / 2
                if n == c or n not in (far, 'street') or sd.len < 1.8 or self._near_other(rect, i, sd, a):
                    continue
                holes.append(dict(side=n, a0=a - 0.45, a1=a + 0.45, y0=0.95, y1=min(1.95, ye - 0.15), kind='win', type='small_panes', room=self.pseudo_room(), floor=0))
            self._shell(rect, holes, top=ye, roof=dict(shape='shed', planes=[plane], out=out), plinth_out=PLINTH_OUT - 0.012 * (i % 3 + 1), skip=(c,) if c and not vault else (), foot=PLINTH_TOP - 0.03 * (i + 1), stubs=stubs)

    def _near_other(self, rect, i, sd, a):
        p = sd.P(a, -0.4, 0)
        return any(q[0] - 0.5 < p[0] < q[2] + 0.5 and q[1] - 0.5 < p[1] < q[3] + 0.5 for j, q in enumerate([*self.annex, self.rect]) if j != i)

    # ---- the rooms
    def _finish(self, r):
        """(lower wall material, upper wall material or None, height of the change, floor, ceiling)."""
        if self.bid == mill.STORE:
            return mill.finish(r, A)
        key = (self.bid, r.flat if self.kind == 'flats' else 0, r.name)
        pick = lambda what, seq: seq[int(h01(*key, what) * len(seq)) % len(seq)]
        white = A('in_whitewash', '#e2dfd5')
        if r.kind in ('living', 'bed'):
            paper = pick('paper', ('in_wall_stripe', 'in_wall_rhomb', 'in_wall_floral', 'in_wall_herring'))
            tint = pick('pt', ('#e3d6b8', '#d6cfb4', '#d9c3a4', '#c9cdb2', '#d8bfae'))
            fl = A('in_floor_planks', pick('fl', ('#7a4426', '#6b3a20', '#8a5228'))) if self.kind == 'house' or h01(*key, 'pq') < 0.4 else 'dt_in_floor_parquet'
            return A(paper, tint), None, 0, fl, white
        if r.kind == 'kitchen':
            fl = pick('fl', ('dt_in_floor_lino', 'dt_in_floor_lino_brown', A('in_floor_planks', '#7a4426')))
            return A('in_paint', pick('k', ('#9fb8a2', '#a9bcc4', '#d6cda4', '#b9c49a'))), white, 1.55, fl, white
        if r.kind == 'bath':
            return A('in_tile', pick('b', ('#d5e0e2', '#dfe6d8', '#e8dcc8'))), white, 1.8, 'dt_in_floor_tile', white
        if r.kind in ('hall', 'corridor') and (self.kind == 'house' or self.kind == 'flats' and r.flat >= 0):
            return A('in_wall_' + pick('h', ('stripe', 'herring')), pick('ht', ('#cbb98f', '#c9bfa0', '#bfae88'))), None, 0, pick('hf', ('dt_in_floor_lino_brown', 'dt_in_floor_lino')), white
        if r.kind in ('store', 'workshop', 'loggia'):
            return A('in_whitewash', '#c9c5b8'), None, 0, A('in_concrete', '#8f8b84'), white
        low = A('in_paint', ('#6f8f8a', '#7d93a0', '#8f9c72', '#8a7a5c')[int(h01(self.bid, 'stair') * 4)])
        return low, white, 1.5, A('in_concrete', '#96928a') if r.kind == 'stair' or self.kind == 'flats' else 'dt_in_floor_lino_brown', white

    def _room_doors(self, fl, i):
        return [d for d in fl.doors if i in (d.room_a, d.room_b)]

    def _floor(self, fl):
        y, hc = fl.level * self.sh, self.sh - SLAB
        below = next((f for f in self.plan.floors if f.level == fl.level - 1), None)
        opens_dn = [s.opening for s in (below.stairs if below else [])]        # holes in the floor of this level
        opens_up = [s.opening for s in fl.stairs]                              # holes in its ceiling
        info = []
        for i, r in enumerate(fl.rooms):
            rid = self.rid[(fl.level, i)]
            info.append(self._room(fl, i, r, rid, y, hc, opens_dn, opens_up))
        self._wall_holes(fl, y, info)
        for st in fl.stairs:
            self._stairs(fl, st, y)
        for i, r in enumerate(fl.rooms):
            self._furnish(fl, i, r, info[i], y, hc, opens_dn)

    def _side_holes(self, fl, r, sd):
        """The openings in one wall face of a room: (a0, a1, y0, y1 above the floor, what)."""
        out = []
        line = sd.line
        outer = {'street': self.t, 'back': self.W - self.t, 'left': self.t, 'right': self.L - self.t}[sd.name]
        on = abs(line - outer) < 0.03
        if on:
            for w in fl.windows:
                if w.side == sd.name and w.a1 > sd.lo and w.a0 < sd.hi:
                    out.append((w.a0, w.a1, w.sill, w.sill + w.h, w))
            for d in fl.doors:
                if d.kind == 'outer' and d.side == sd.name:
                    a = d.u if sd.along_u else d.v
                    a0, a1 = sorted((a, a + d.hinge * d.w))
                    if a1 > sd.lo and a0 < sd.hi:
                        out.append((a0, a1, 0.0, d.h, d))
        else:
            for w in fl.walls:
                wl = (w.v0, w.v1) if sd.along_u else (w.u0, w.u1)
                if (w.axis == 'u') != sd.along_u or min(abs(q - line) for q in wl) > 0.03:
                    continue
                if abs((wl[0] if sd.inw < 0 else wl[1]) - line) > 0.03:
                    continue
                for a0, a1, h in w.holes:
                    if a1 > sd.lo + 1e-3 and a0 < sd.hi - 1e-3:
                        out.append((a0, a1, 0.0, h, None))
        return out

    def _room(self, fl, i, r, rid, y, hc, opens_dn, opens_up):
        G = self.chunks[r.chunk]
        g, d = G['solid'], G['deco']
        g.part = d.part = rid
        low, up, yc, floor, ceil = self._finish(r)
        rect = (r.u0, r.v0, r.u1, r.v1)
        big = (r.u0 - TUCK, r.v0 - TUCK, r.u1 + TUCK, r.v1 + TUCK)
        for (h, m, nz, holes) in ((y, floor, 1, opens_dn), (y + hc, ceil, -1, opens_up)):
            hs = [q for q in holes if q[0] < r.u1 and q[2] > r.u0 and q[1] < r.v1 and q[3] > r.v0]
            us = self._thin(sorted({big[0], big[2]} | {v for q in hs for v in (q[0], q[2]) if big[0] < v < big[2]}))
            vs = self._thin(sorted({big[1], big[3]} | {v for q in hs for v in (q[1], q[3]) if big[1] < v < big[3]}))
            for u0, u1 in zip(us, us[1:]):
                for v0, v1 in zip(vs, vs[1:]):
                    mu, mv = (u0 + u1) / 2, (v0 + v1) / 2
                    if not any(q[0] < mu < q[2] and q[1] < mv < q[3] for q in hs):
                        g.poly([(u0, v0, h), (u1, v0, h), (u1, v1, h), (u0, v1, h)], m, (0, 0, nz))
        sides = {}
        allh = {n: self._side_holes(fl, r, Side(n, rect)) for n in SIDES}
        ycuts = {0.0, hc} | ({yc} if up else set()) | {round(q[e], 4) for hs in allh.values() for q in hs for e in (2, 3)}
        ycuts = self._thin(sorted(v for v in ycuts if 0 <= v <= hc))
        for n in SIDES:
            sd = Side(n, rect)
            hs = allh[n]
            ac = self._thin(sorted({sd.lo, sd.hi} | {round(v, 4) for q in hs for v in q[:2] if sd.lo < v < sd.hi}))
            for a0, a1 in zip(ac, ac[1:]):
                for y0, y1 in zip(ycuts, ycuts[1:]):
                    m = ((a0 + a1) / 2, (y0 + y1) / 2)
                    if not any(q[0] < m[0] < q[1] and q[2] < m[1] < q[3] for q in hs):
                        sd.quad(g, a0, a1, 0, y + y0, y + y1, up if up and m[1] > yc else low, out=False)
            # skirting board, 55 mm; the boards along v stop at the boards along u
            if r.kind not in ('bath', 'stair', 'store', 'workshop', 'shop', 'loggia'):
                free = [(sd.lo, sd.hi)]
                for q in hs:
                    if q[2] < 0.1:
                        free = [z for a0, a1 in free for z in ((a0, min(a1, q[0] - 0.062)), (max(a0, q[1] + 0.062), a1)) if z[1] - z[0] > 0.02]
                for a0, a1 in free:
                    if not sd.along_u:
                        a0, a1 = max(a0, sd.lo + 0.015), min(a1, sd.hi - 0.015)
                    if a1 - a0 > 0.02:
                        sd.box(d, a0, a1, 0, 0.015, y, y + 0.055, A('in_wood_dark', '#5e3820'), skip=('out', '-z'))
            sides[n] = (sd, hs)
        for w in fl.windows:            # the board inside each window
            if w.room == i and w.sill > 0.3 and r.kind != 'loggia':
                self._sill_board(Side(w.side, self.rect), d, w.a0, w.a1, y + w.sill)
        room = self.rooms[rid]
        win = sum((w.a1 - w.a0) * w.h for w in fl.windows if w.room == i)
        area = (r.u1 - r.u0) * (r.v1 - r.v0)
        u, v = self._lamp_place(r, [q for q in opens_up])
        kinds = {'living': 'chandelier', 'bed': 'abazhur' if h01(self.bid, rid) < 0.5 else 'chandelier', 'kitchen': 'plafond' if h01(self.bid, rid) < 0.6 else 'abazhur', 'office': 'fluor_flat', 'shop': 'fluor_flat',
                 'store': 'bulb_ceiling', 'workshop': 'fluor_flat'}
        room.update(lamp=(u, v, y + hc), k=kinds.get(r.kind, 'plafond' if r.kind == 'corridor' else 'bulb_ceiling'), sky=round(min(0.6, max(0.08, 1.6 * win / area)), 3), sides=sides, y=y, h=hc)
        if any(d.kind == 'inner' and 'loggia' in (fl.rooms[d.room_a].kind, fl.rooms[d.room_b].kind) for d in self._room_doors(fl, i)):
            room['sky'] = max(room['sky'], 0.22)                # the day comes through the glazed door of the loggia
        if self.bid == mill.STORE:
            room['sky'] = mill.SKY
        room['sw'] = self._switch(fl, i, r, sides)
        return room

    def _lamp_place(self, r, holes):
        """The middle of the ceiling, or its place farthest from the stair opening."""
        c = ((r.u0 + r.u1) / 2, (r.v0 + r.v1) / 2)
        hs = [q for q in holes if q[0] < r.u1 and q[2] > r.u0 and q[1] < r.v1 and q[3] > r.v0]
        if not hs:
            return c
        best = None
        for u in np.linspace(r.u0 + 0.3, r.u1 - 0.3, 13):
            for v in np.linspace(r.v0 + 0.3, r.v1 - 0.3, 13):
                d = min(math.hypot(max(q[0] - u, 0, u - q[2]), max(q[1] - v, 0, v - q[3])) for q in hs)
                s = min(d, 0.6) - 0.1 * math.dist((u, v), c)
                if best is None or s > best[0]:
                    best = (s, (float(u), float(v)))
        return best[1]

    def _switch(self, fl, i, r, sides):
        """(point, normal): 1.25 m high at the handle side of the door; the switch of a bathroom is outside."""
        ds = sorted(self._room_doors(fl, i), key=lambda d: (d.kind == 'inner', d.kind == 'flat') if r.kind != 'bath' else (d.kind != 'inner',))
        y = fl.level * self.sh + 1.25

        def free(p, nn):            # not on the switch of another room (a bathroom has its own beside that of the hall)
            return not any(q.get('sw') and math.dist(p, q['sw'][0]) < 0.13 and nn == q['sw'][1] for q in self.rooms)
        for d in ds:
            j = i
            if r.kind == 'bath':
                j = d.room_b if d.room_a == i else d.room_a
                if j < 0:
                    continue
            q = fl.rooms[j]
            for n in SIDES:
                sd = Side(n, (q.u0, q.v0, q.u1, q.v1))
                if sd.along_u != (d.axis == 'u') or abs(sd.line - (d.v if sd.along_u else d.u)) > self.t:
                    continue
                a = d.u if sd.along_u else d.v
                hs = self._side_holes(fl, q, sd)
                nn = tuple(-v for v in sd.n)
                for at in (a + d.hinge * (d.w + 0.17), a + d.hinge * (d.w + 0.12), a + d.hinge * (d.w + 0.31), a - d.hinge * 0.17, a - d.hinge * 0.31, a + d.hinge * (d.w + 0.35), a - d.hinge * 0.35):
                    if sd.lo + 0.07 < at < sd.hi - 0.07 and not any(h[0] - 0.10 < at < h[1] + 0.10 and h[2] < 1.4 for h in hs) and free(sd.P(at, 0, y), nn):
                        return (sd.P(at, 0, y), nn, j)
        q = r
        for n in SIDES:             # no wall beside the door: the free wall nearest to it
            sd = Side(n, (q.u0, q.v0, q.u1, q.v1))
            hs = self._side_holes(fl, q, sd)
            for at in np.arange(sd.lo + 0.2, sd.hi - 0.15, 0.1):
                nn = tuple(-v for v in sd.n)
                if not any(h[0] - 0.12 < at < h[1] + 0.12 for h in hs) and free(sd.P(float(at), 0, y), nn):
                    return (sd.P(float(at), 0, y), nn, i)
        return None

    def _wall_holes(self, fl, y, info):
        """The doorways of the partitions: lining, casings, threshold, leaf."""
        done = set()
        for w in fl.walls:
            along_u = w.axis == 'u'
            lo, hi = (w.v0, w.v1) if along_u else (w.u0, w.u1)
            for a0, a1, h in w.holes:
                key = (round(a0, 2), round(lo, 2), along_u)
                if key in done:
                    continue
                done.add(key)
                door = next((d for d in fl.doors if d.kind != 'outer' and (d.axis == 'u') == along_u and lo - 0.03 <= (d.v if along_u else d.u) <= hi + 0.03
                             and min(abs((d.u if along_u else d.v) - q) for q in (a0, a1)) < 0.03 and a0 - 0.03 <= (d.u if along_u else d.v) + d.hinge * d.w / 2 <= a1 + 0.03), None)
                find = lambda c: next((i for i, r in enumerate(fl.rooms) if r.u0 - 0.01 <= c[0] <= r.u1 + 0.01 and r.v0 - 0.01 <= c[1] <= r.v1 + 0.01), None)
                m = (a0 + a1) / 2
                sides = [find((m, lo - 0.05) if along_u else (lo - 0.05, m)), find((m, hi + 0.05) if along_u else (hi + 0.05, m))]
                rid = [self.rid[(fl.level, q)] if q is not None else -1 for q in sides]
                own = next((q for q in rid if q >= 0), 0)
                G = self.chunks[w.chunk if w.chunk in self.chunks else self.rooms[own]['c']]
                g, d = G['solid'], G['deco']
                sd = Side('street' if along_u else 'left', (w.u0, w.v0, w.u1, w.v1))
                T = hi - lo
                trim = A('in_enamel', '#ddd8c8') if h01(self.bid, 'dt') < 0.7 else A('in_wood_dark', '#6b4326')
                b, e, cw = 0.02, 0.014, 0.06
                # the casing reaches 1 mm into the outer wall: its face must not lie in the plane of a reveal there
                reveals = [h_[k] for h_ in self.holes if Side(h_['side'], self.rect).along_u != along_u for k in ('a0', 'a1')]
                while any(abs(p - q) < 0.0035 for q in reveals for p in (lo - e, hi + e)):
                    e += 0.004
                # one body: the lining in the hole and the casings on both faces
                spans = [(a0 - cw, a0 + b), (a1 - b, a1 + cw)]
                for q, (d0, d1) in ((0, (-e, 0.0)), (1, (T, T + e))):
                    if sides[q] is None:
                        continue
                    r = fl.rooms[sides[q]]
                    x0, x1 = (r.u0, r.u1) if along_u else (r.v0, r.v1)
                    c = [(max(p, x0 - 0.001), min(s, x1 + 0.001)) for p, s in spans]        # 1 mm into the side wall: no slit in the corner
                    d.part = max(0, rid[q])
                    bx = [(*sd.b6(p, s, d0, d1, y, y + h + cw), trim) for p, s in c if s - p > 0.004]
                    bx.append((*sd.b6(a0 + b, a1 - b, d0, d1, y + h - b, y + h + cw), trim))
                    union(d, bx, [sd.b6(a0 - 1, a0, 0, T, y, y + 3), sd.b6(a1, a1 + 1, 0, T, y, y + 3), sd.b6(a0, a1, 0, T, y + h, y + 3), sd.b6(a0 - 1, a1 + 1, -1, T + 1, y - 1, y)])
                g.part = d.part = own
                for a, s in ((a0 + b, 1), (a1 - b, -1)):
                    g.poly([sd.P(a, 0, y), sd.P(a, T, y), sd.P(a, T, y + h - b), sd.P(a, 0, y + h - b)], trim, (s, 0, 0) if along_u else (0, s, 0))
                g.poly([sd.P(a0 + b, 0, y + h - b), sd.P(a1 - b, 0, y + h - b), sd.P(a1 - b, T, y + h - b), sd.P(a0 + b, T, y + h - b)], trim, (0, 0, -1))
                sd.box(g, a0 + b, a1 - b, 0, T, y, y + 0.015, A('in_wood_dark', '#5e3820'), skip=('-z', 'lo', 'hi'))
                if door is None:
                    continue
                s = door.hinge
                a = door.u if along_u else door.v
                hinge, end = a + s * (b + 0.004), a + s * (door.w - b - 0.004)
                t = 0.045 if door.kind == 'flat' else 0.038
                line = (hi - t / 2 + 0.004) if door.swing > 0 else (lo + t / 2 - 0.004)
                kinds = [self.rooms[q].get('kind') for q in rid if q >= 0]
                if door.kind == 'flat':
                    style, tint = 'padded', ('#5b3328', '#3f3330', '#6a4a30')[int(h01(self.bid, fl.level, round(a, 1)) * 3)]
                else:
                    style = 'inner_glazed' if 'loggia' in kinds or ('kitchen' in kinds or 'living' in kinds) and h01(self.bid, fl.level, round(a, 1), 'g') < 0.7 else 'inner'
                    tint = '#e2ddcf' if h01(self.bid, 'dt') < 0.7 else '#7a4e2c'
                ra = [self.rid[(fl.level, q)] if q >= 0 else -1 for q in (door.room_a, door.room_b)]
                self._leaf(along_u, hinge, end, line, y + 0.02, h - b - 0.026, t, door.swing, style, tint, 'wood', door.chunk, ra, False)

    def _stairs(self, fl, st, y):
        r = next((q for q in fl.rooms if q.u0 - 0.05 <= (st.u0 + st.u1) / 2 <= q.u1 + 0.05 and q.v0 - 0.05 <= (st.v0 + st.v1) / 2 <= q.v1 + 0.05), None)
        if r is None:
            self.notes.append('stair outside of the rooms')
            return
        rid = self.rid[(fl.level, fl.rooms.index(r))]
        G = self.chunks[st.chunk if st.chunk in self.chunks else r.chunk]
        g, d, col = G['solid'], G['deco'], G['col']
        g.part = d.part = col.part = rid
        g.keep = 1
        house = self.kind == 'house'
        mat = A('in_floor_planks', '#7a4426') if house else A('in_concrete', '#8f8b84')
        y1 = y + self.sh
        bx = [(q[0], q[2], q[1], q[3], max(y, q[4] - 0.25), q[4], mat) for q in st.steps]
        o = st.opening
        big = (min(r.u0, o[0]) - 0.3, min(r.v0, o[1]) - 0.3, max(r.u1, o[2]) + 0.3, max(r.v1, o[3]) + 0.3)
        edge = A('in_whitewash', '#d9d5c9')
        ring = [(big[0], o[0], big[1], big[3]), (o[2], big[2], big[1], big[3]), (o[0], o[2], big[1], o[1]), (o[0], o[2], o[3], big[3])]
        bx += [(*q, y1 - SLAB, y1, edge, 'xy') for q in ring if q[1] - q[0] > 1e-4 and q[3] - q[2] > 1e-4]
        # the walls of the room and the floor hide what touches them
        W = [(big[0] - 1, r.u0, big[1] - 1, big[3] + 1), (r.u1, big[2] + 1, big[1] - 1, big[3] + 1), (big[0] - 1, big[2] + 1, big[1] - 1, r.v0), (big[0] - 1, big[2] + 1, r.v1, big[3] + 1)]
        solids = [(*q, y - 1, y1 + 1) for q in W] + [(big[0] - 1, big[2] + 1, big[1] - 1, big[3] + 1, y - 1, y)]
        union(g, bx, solids)
        low, up, _, _, _ = self._finish(r)
        for n in SIDES:                 # the wall beside the opening goes on through the thickness of the slab
            sd, so = Side(n, (r.u0, r.v0, r.u1, r.v1)), Side(n, o)
            if abs(sd.line - so.line) < 0.02:
                sd.quad(g, max(sd.lo, so.lo), min(sd.hi, so.hi), 0, y1 - SLAB, y1, up or low, out=False)
        g.keep = 0
        rail, post = A('in_wood_dark', '#6b4326'), A('in_metal', '#5f6f6a') if not house else A('in_wood_dark', '#6b4326')
        rb, posts = [], []
        for q in st.rails:
            u0, v0, u1, v1 = min(q[0], q[2]), min(q[1], q[3]), max(q[0], q[2]), max(q[1], q[3])
            al = u1 - u0 > v1 - v0
            ln = max(u1 - u0, v1 - v0)
            if ln < 0.1:
                continue
            f = (lambda a0, a1, c0, c1, z0, z1, m: (u0 + a0, u0 + a1, v0 + c0, v0 + c1, z0, z1, m)) if al else (lambda a0, a1, c0, c1, z0, z1, m: (u0 + c0, u0 + c1, v0 + a0, v0 + a1, z0, z1, m))
            rb.append(f(0.006, ln - 0.006, -0.03, 0.03, y1 + 0.887, y1 + 0.927, rail))
            n = max(1, int(ln / 0.14))
            for i in range(n + 1):
                a = min(max(0.018, i * ln / n), ln - 0.018)
                posts.append(f(a - 0.01, a + 0.01, -0.01, 0.01, y1, y1 + 0.887, post))
            k16.box(col, *f(0, ln, -0.03, 0.03, y1, y1 + 0.9, 'dt_in_metal')[:6], 'dt_in_metal')
        if rb:
            union(d, rb + posts, [(big[0] - 1, big[2] + 1, big[1] - 1, big[3] + 1, y1 - 1, y1)])
        self._hand_rail(d, st, r, y, rail, post)

    def _hand_rail(self, d, st, r, y, rail, post):
        """A sloping rail on the free side of each flight."""
        fl, cur = [], []
        for q in st.steps:
            du, dv = q[2] - q[0], q[3] - q[1]
            if cur and (min(du, dv) > 0.45 or self._band(cur[-1], q) is None or (len(cur) > 1 and self._band(cur[-1], q) != self._band(cur[-2], cur[-1]))):
                fl.append(cur)
                cur = []
            if min(du, dv) <= 0.45:
                cur.append(q)
        fl.append(cur)
        cu, cv = (st.u0 + st.u1) / 2, (st.v0 + st.v1) / 2
        for f in fl:
            if len(f) < 4:
                continue
            ax = self._band(f[0], f[1])
            c0, c1 = (f[0][1], f[0][3]) if ax == 'u' else (f[0][0], f[0][2])
            lo, hi = (r.v0, r.v1) if ax == 'u' else (r.u0, r.u1)
            free = [c for c, wall in ((c0 + 0.047, lo), (c1 - 0.047, hi)) if abs(c - wall) > 0.1]
            if not free:
                continue
            c = min(free, key=lambda q: abs(q - (cv if ax == 'u' else cu)))
            P = lambda q, z: ((q[0] + q[2]) / 2, c, q[4] + z) if ax == 'u' else (c, (q[1] + q[3]) / 2, q[4] + z)
            k16.beam(d, P(f[0], 0.86), P(f[-1], 0.86), 0.05, 0.04, rail)
            for q in f[::2] if len(f) % 2 else f[::2] + [f[-1]]:
                p = P(q, 0)
                k16.box(d, p[0] - 0.012, p[0] + 0.012, p[1] - 0.012, p[1] + 0.012, p[2], p[2] + 0.85, post, skip=('-z', '+z'))

    @staticmethod
    def _band(a, b):
        """The axis along which two steps follow each other with the same width."""
        if abs(a[1] - b[1]) < 0.02 and abs(a[3] - b[3]) < 0.02:
            return 'u'
        if abs(a[0] - b[0]) < 0.02 and abs(a[2] - b[2]) < 0.02:
            return 'v'
        return None

    def _furnish(self, fl, i, r, room, y, hc, opens_dn):
        F = k16.FURN
        rect = (r.u0, r.v0, r.u1, r.v1)
        kind = {'bed': 'bedroom', 'corridor': 'hall'}.get(r.kind, r.kind)
        key = f'{self.bid}:{fl.level}:{r.flat}'
        R = F.Room(h=0, apt=key, name=r.name, kind=kind, z0=y, main=rect, region=[rect], lvl=fl.level)
        R.rnd = random.Random(zlib.crc32(f'{self.bid}:{room["name"]}:{fl.level}:{i}'.encode()))
        R.hc, R.flat = hc, r.flat if self.kind == 'flats' else -1
        R.private = self.kind == 'house' or r.flat >= 0
        rooms = [q for q in fl.rooms if q.flat == r.flat and q.kind in ('living', 'bed')]
        R.one_room = self.kind in ('house', 'flats') and len(rooms) == 1
        R.openings, R.windows, R.faces, R.outer_faces = [], [], [], []
        for n, (sd, hs) in room['sides'].items():
            axis, sign, line = (1 if sd.along_u else 0), sd.inw, sd.line
            cuts = []
            for a0, a1, h0, h1, what in hs:
                if h0 > 0.03 or isinstance(what, plans.PWin):
                    R.windows.append(dict(axis=axis, line=line, sign=sign, lo=a0, hi=a1, sill=h0, kind='kitchen' if r.kind == 'kitchen' else 'room'))
                    continue
                cuts.append((a0 - 0.07, a1 + 0.07))
                d = next((q for q in self._room_doors(fl, i) if (q.axis == 'u') == sd.along_u and min(abs((q.u if sd.along_u else q.v) - z) for z in (a0, a1)) < 0.03
                          and abs((q.v if sd.along_u else q.u) - line) < 0.4), None)
                R.openings.append(dict(kind='door' if d else 'open', axis=axis, line=line, sign=sign, lo=a0, hi=a1, leaf=a1 - a0 - 0.05 if d else 0.0, swings_in=bool(d) and d.swing == sign,
                                       hinge_hi=bool(d) and d.hinge < 0))
            for a0, a1 in F.subtract([(sd.lo, sd.hi)], cuts):
                f = (axis, sign, line, a0, a1, rect)
                R.faces.append(f)
                if any(isinstance(q[4], plans.PWin) for q in hs) or abs(line - {'street': self.t, 'back': self.W - self.t, 'left': self.t, 'right': self.L - self.t}[n]) < 0.03:
                    R.outer_faces.append(f)
        for q in self.rooms:
            if q.get('sw') and q['sw'][2] == i and q['level'] == fl.level:
                p, nn, _ = q['sw']
                R.switches.append((p[0], p[1], nn[0], nn[1]))
        R.lamps = [(room['lamp'][0], room['lamp'][1], room['k'])]
        clip = lambda q: (max(q[0], r.u0), max(q[1], r.v0), min(q[2], r.u1), min(q[3], r.v1))
        for q in [(s.u0, s.v0, s.u1, s.v1) for s in fl.stairs] + list(opens_dn):
            c = clip(q)
            if c[2] - c[0] > 0.02 and c[3] - c[1] > 0.02:
                R.obstacles.append(c)
        firsts = [q.kind for q in fl.rooms]
        want = self.kind == 'house' and fl.level == 0 and (self.style == 'granny' or h01(self.bid, 'stove') < 0.35)
        R.stove = want and (r.kind == 'kitchen' or (r.kind == 'living' and 'kitchen' not in firsts))
        G = self.chunks[r.chunk]
        for g in (G['deco'], G['col']):
            g.part, g.keep = self.rid[(fl.level, i)], 0
            g.map = furn.palette(self.bid, r.flat, self.style)
        room['pieces'] = furn.furnish(LOCAL, R, r.kind, self.style, G['deco'], G['col']) if r.kind != 'loggia' and not (self.bid == mill.STORE and r.kind in ('store', 'workshop')) else []
        room['furn'] = R
        for g in (G['deco'], G['col']):
            g.map = {}

    # ---- things on the facades and round the house
    def _features(self, holes):
        d = self.geo['deco']
        d.part = 0
        rect = self.rect
        spots = defaultdict(list)       # taken stretches of the facades: (a0, a1, y0, y1)
        for h in holes:
            if h['side'] in SIDES:
                spots[h['side']].append((h['a0'] - 0.16, h['a1'] + 0.16, h['y0'] - 0.16, h['y1'] + 0.2 + (0.45 if h['kind'] == 'door' else 0)))

        for side, *q in self.fronts:
            spots[side].append(tuple(q))

        def place(side, u, w, y0, y1):
            """The free place for a thing of width w nearest to the wanted one."""
            sd = Side(side, rect)
            want = sd.at(u)
            best = None
            for a in np.arange(sd.lo + 0.18 + w / 2, sd.hi - 0.18 - w / 2 + 1e-6, 0.1):
                if any(a + w / 2 > q[0] and a - w / 2 < q[1] and y1 > q[2] and y0 < q[3] for q in spots[side]) or self._covered(sd, a - w / 2 - 0.3, a + w / 2 + 0.3):
                    continue
                if best is None or abs(a - want) < abs(best - want):
                    best = float(a)
            if best is not None:
                spots[side].append((best - w / 2 - 0.05, best + w / 2 + 0.05, y0, y1))
            return sd, best

        done = []
        for h in holes:                 # the plan can move a window: the balcony goes with it
            if h['kind'] == 'win' and h['type'] == 'balcony_door' and not any(q['side'] == h['side'] and q['floor'] == h['floor'] and abs(q['a0'] - h['a0']) < 3.2 for q in done):
                self._balcony(Side(h['side'], rect), h, h['floor'])
                done.append(h)
        flat = self.spec['roof']['shape'] == 'flat'
        self.taken = []
        for side, col in {f['side']: f.get('colour') for f in self.spec['features'] if f['kind'] == 'shutters'}.items():
            self._shutters(Side(side, rect), holes, col)
        for side, *q in self.taken:
            spots[side].append(tuple(q))
        self.taken = [(side, *q[:2]) for side, qs in spots.items() for q in qs]
        for ft in self.spec['features']:
            kind, side, u = ft['kind'], ft['side'], ft['u']
            if kind == 'number_plate':
                addr = TOWN['addresses'][self.b['addr']] if self.b.get('addr') is not None else {}
                sd, a = place(side, u, 0.42, 1.95, 2.25)
                if a is not None and addr.get('no'):
                    sd.box(d, a - 0.19, a + 0.19, -0.012, 0, 1.98, 2.22, A('ex_metal', '#24467e'), skip=('in',))
                    self._text(d, sd, a, 2.035, 0.13, str(addr['no']), A('ex_trim', '#f4f3ee'))
            elif kind == 'downpipe':
                self._downpipe(Side(side, rect), u, spots, flat)
            elif kind == 'gas_pipe':
                self._gas_pipe(Side(side, rect), spots)
            elif kind == 'antenna' and not flat:
                self._antenna(u)
            elif kind == 'steps':
                self._street_steps(Side(side, rect), u, spots)
            elif kind == 'dormer':
                self._dormer(Side(side, rect), u, ft.get('w'), ft.get('roof') == 'gable')
            elif kind == 'gate':
                w = min(ft.get('w') or 2.4, 3.4)
                sd, a = place(side, u, w + 0.2, -1.5, 2.1)
                if a is None or not self._face_door(sd, a, w, self.eave - 0.25, 'gate', ft.get('colour') or '#5b4636'):
                    self.notes.append(f'gate on {side} dropped: no free place')
            elif kind == 'stair_door':
                self._stair_door(Side(side, rect), u, ft.get('colour') or '#6b4a30', spots)
            elif kind == 'skylight':
                self._skylight(Side(side, rect), u)
            elif kind == 'ladder':
                self._ladder(Side(side, rect), u)
            elif kind == 'letterbox':
                sd, a = place(side, u, 0.36, 1.0, 1.5)
                if a is not None:
                    self._letterbox(sd, a)
            elif kind == 'woodpile':
                sd, a = place(side, u, 2.0, -1.0, 1.0)
                if a is not None:
                    self._woodpile(sd, a)
            elif kind in ('bench', 'meter_box', 'rain_barrel'):
                w = {'bench': 1.2, 'meter_box': 0.55, 'rain_barrel': 0.4}[kind]
                sd, a = place(side, u, w, -1.0, 0.5)
                if a is None:
                    continue
                off = {'bench': 0.42, 'meter_box': 0.32, 'rain_barrel': 0.36}[kind]
                p = sd.P(a, -off, 0)
                pw = self.world((p[0], p[1], self.ground_at(p[0], p[1])))
                n = self.dir(sd.n)
                name = {'bench': 'bench', 'meter_box': 'utility_box', 'rain_barrel': 'bucket'}[kind]
                self.inst[name].append([round(float(v), 3) for v in (*pw, math.atan2(n[0], n[2]), 1.0)])

    def _balcony(self, sd, h, fl):
        g, d = self.geo['solid'], self.geo['deco']
        y = fl * self.sh - 0.03
        say = next((q for f in self.spec['facades'] if f['side'] == sd.name for q in f['balcony'] if q['floor'] == fl and abs(sd.at(q['u']) - (h['a0'] + h['a1']) / 2) < 1.6), {})
        if say.get('inside') and (any(q is say for q in self.recessed) or self._arcade(sd, h, fl, say)):
            return
        more = max(0.55, (say.get('w', 0) - (h['a1'] - h['a0'])) / 2)
        a0, a1 = max(sd.lo + 0.05, h['a0'] - more), min(sd.hi - 0.05, h['a1'] + more)
        dep = 1.0
        house = [sd.b6(sd.lo - 1, sd.hi + 1, 0, 1, y - 1, y + 2)]
        union(g, [(*sd.b6(a0, a1, -dep, 0, y - 0.14, y), A('ex_concrete', '#a5a29a'))], house)
        metal, sheet = A('ex_metal', '#5d6266'), A('ex_metal', ('#8a9a86', '#9aa4a8', '#b0a184')[int(h01(self.bid, 'bal') * 3)])
        bx = []
        for a in (a0, a1 - 0.04):
            for q in (0.04, dep):
                bx.append((*sd.b6(a, a + 0.04, -q, -q + 0.04, y, y + 1.05), metal))
        bx += [(*sd.b6(a0 + 0.04, a1 - 0.04, -dep, -dep + 0.04, y + 1.01, y + 1.05), metal)] + [(*sd.b6(a, a + 0.04, -dep + 0.04, -0.04, y + 1.01, y + 1.05), metal) for a in (a0, a1 - 0.04)]
        if say.get('rail') == 'bars':
            k = max(4, round((a1 - a0) / 0.14))
            bx += [(*sd.b6(x - 0.008, x + 0.008, -dep + 0.012, -dep + 0.028, y + 0.08, y + 1.01), metal) for x in np.linspace(a0 + 0.14, a1 - 0.14, k)]
            bx += [(*sd.b6(a0 + 0.04, a1 - 0.04, -dep + 0.01, -dep + 0.03, y + 0.05, y + 0.08), metal)] + [(*sd.b6(a + 0.01, a + 0.03, -dep + 0.04, -0.04, y + 0.05, y + 0.08), metal) for a in (a0, a1 - 0.04)]
            bx += [(*sd.b6(a + 0.012, a + 0.028, -q - 0.016, -q, y + 0.08, y + 1.01), metal) for a in (a0, a1 - 0.04) for q in np.linspace(0.16, dep - 0.16, 6)]
        else:
            if say.get('rail') == 'wood':
                sheet = A('ex_boards_v', '#7d6a50')
            bx += [(*sd.b6(a0 + 0.04, a1 - 0.04, -dep + 0.012, -dep + 0.028, y + 0.08, y + 0.95), sheet)] + [(*sd.b6(a + 0.012, a + 0.028, -dep + 0.04, -0.04, y + 0.08, y + 0.95), sheet) for a in (a0, a1 - 0.04)]
        union(d, bx, house + [sd.b6(a0, a1, -dep, 0, y - 0.14, y)])
        for p, q, s, t in ((a0, a1, dep, dep - 0.04), (a0, a0 + 0.04, dep - 0.04, 0), (a1 - 0.04, a1, dep - 0.04, 0)):
            c = sd.b6(p, q, -s, -t, y, y + 1.05)
            k16.box(self.geo.setdefault('col', DGeo()), *c, 'dt_ex_metal')

    def _text(self, g, sd, a, y, size, s, mat, depth=-0.0155, width=0.32):
        cu = bpy.data.curves.new('no', 'FONT')
        cu.body, cu.size, cu.align_x, cu.resolution_u = s, size / 0.72, 'CENTER', 2
        ob = bpy.data.objects.new('no', cu)
        me = ob.to_mesh()
        me.calc_loop_triangles()
        w = max((abs(v.co.x) for v in me.vertices), default=0.1)
        sx = min(1.0, width / 2 / max(w, 1e-3))
        f = 1 if sd.left_first() else -1
        for t in me.loop_triangles:
            if t.area * sx < 2e-7:          # a splinter in the curve of a number
                continue
            g.poly([sd.P(a + f * me.vertices[i].co.x * sx, depth, y + me.vertices[i].co.y) for i in t.vertices], mat, sd.n)
        ob.to_mesh_clear()
        bpy.data.objects.remove(ob)
        bpy.data.curves.remove(cu)

    def _pipe_at(self, sd, wish, r, clear, spots):
        """The place of a pipe of the radius r: `wish`, or the other end of the facade when a canopy or a porch is in the way."""
        hit = lambda a, rows: any(q[0] < a + r and q[1] > a - r for q in rows)
        front = [q[1:] for q in self.fronts if q[0] == sd.name]
        for a in (wish, sd.lo + sd.hi - wish):
            if not self._covered(sd, a - clear, a + clear) and not hit(a, spots[sd.name]):
                return a
            if not hit(a, front):
                break
        return None

    def _downpipe(self, sd, u, spots, flat):
        """A pipe at a corner, from the gutter to 0.25 m over the ground; the gutter along an eave."""
        d = self.geo['deco']
        m = A('ex_metal', '#8d9192')
        a = self._pipe_at(sd, sd.lo + 0.22 if (u < 0.5) == sd.left_first() else sd.hi - 0.22, 0.06, 0.4, spots)
        if a is None:
            return
        off = PLINTH_OUT + 0.055            # it runs down 1 cm before the plinth: its lower end can be at the height of the plinth top
        yg = self.ground_at(*sd.P(a, -0.1, 0)[:2])
        eave_side = not flat and self.planes and abs(self._under(self.planes, *sd.P(sd.lo, 0, 0)[:2]) - self._under(self.planes, *sd.P((sd.lo + sd.hi) / 2, 0, 0)[:2])) < 1e-3
        if flat:
            top = self.eave + 0.1
        elif eave_side:
            dy = self._under(self.planes, *sd.P(a, -EAVE_OUT, 0)[:2])
            top = dy - 0.18
            # the gutter: an open box channel under the edge of the roof
            q0, q1 = -EAVE_OUT - 0.12, -EAVE_OUT - 0.005
            lo, hi = sd.lo - EAVE_OUT, sd.hi + EAVE_OUT
            if self.spec['roof']['shape'] != 'hip':
                runs = [(lo, hi)]
                stops = [(b['a0'] - 0.37, b['a1'] + 0.37) for b in self.bays if b['side'] == sd.name and b['n'] == self.storeys]        # their own roofs
                stops += [(a0 - 0.02, a1 + 0.02) for side, a0, a1 in self.dormers if side == sd.name]
                for c0, c1 in stops:
                    runs = [z for p, q in runs for z in ((p, min(q, c0)), (max(p, c1), q)) if z[1] - z[0] > 0.2]
                gu = [z for p, q in runs for z in ((*sd.b6(p, q, q0, q1, dy - 0.05, dy - 0.04), m), (*sd.b6(p, q, q0, q0 + 0.01, dy - 0.04, dy + 0.05), m), (*sd.b6(p, q, q1 - 0.01, q1, dy - 0.04, dy + 0.03), m))]
                union(d, gu)
                k16.beam(d, sd.P(a, (q0 + q1) / 2, dy - 0.045), sd.P(a, -off, top - 0.05), 0.07, 0.07, m)
        else:
            return
        p = sd.P(a, -off, 0)
        k16.cylinder(d, p[0], p[1], yg + 0.25, top, 0.045, m, 8)
        k16.beam(d, sd.P(a, -off, yg + 0.30), sd.P(a, -off - 0.165, yg + 0.14), 0.075, 0.075, m)
        spots[sd.name].append((a - 0.1, a + 0.1, -2, 50))

    def _gas_pipe(self, sd, spots):
        d = self.geo['deco']
        m = A('ex_metal', '#c9a227')
        a = self._pipe_at(sd, sd.hi - 0.45, 0.05, 0.3, spots)
        if a is None:
            return
        yg = self.ground_at(*sd.P(a, -0.1, 0)[:2])
        p = sd.P(a, -PLINTH_OUT - 0.028, 0)
        yt = self.sh - 0.28
        k16.cylinder(d, p[0], p[1], yg - 0.2, yt, 0.022, m, 8)
        b = sd.P(a, 0.03, yt - 0.03)
        k16.beam(d, sd.P(a, -PLINTH_OUT - 0.028, yt - 0.03), b, 0.036, 0.036, m)
        for y in (yg + 0.6, yt - 0.5):
            while min(abs(y - PLINTH_TOP), abs(y + 0.02 - PLINTH_TOP)) < 0.006:          # no bracket in the plane of the plinth top
                y += 0.012
            sd.box(d, a - 0.012, a + 0.012, -PLINTH_OUT - 0.02, 0, y, y + 0.02, m, skip=('in',))
        spots[sd.name].append((a - 0.08, a + 0.08, -2, 50))

    def _antenna(self, u):
        if self.planes is None:
            return
        d = self.geo['deco']
        m = A('ex_metal', '#9aa0a2')
        c = (self.L * u, self.run_of('street') + 0.25) if self.ridge_along else (self.run_of('left') + 0.25, self.W * u)
        if any(q[0] - 0.3 < c[0] < q[1] + 0.3 and q[2] - 0.3 < c[1] < q[3] + 0.3 for q in self.chim):
            c = (c[0] - 1.2, c[1]) if self.ridge_along else (c[0], c[1] - 1.2)
        yb = self._under(self.planes, *c) + 0.05
        k16.cylinder(d, c[0], c[1], yb, yb + 2.6, 0.018, m, 6)
        y = yb + 2.35
        k16.beam(d, (c[0] - 0.6, c[1] + 0.03, y), (c[0] + 0.7, c[1] + 0.03, y), 0.02, 0.02, m)
        for i in range(7):
            x, l = c[0] - 0.55 + i * 0.19, 0.42 - i * 0.03
            k16.beam(d, (x, c[1] + 0.03 - l, y + 0.016), (x, c[1] + 0.03 + l, y + 0.016), 0.010, 0.010, m)

    def _woodpile(self, sd, a):
        g, d = self.geo['solid'], self.geo['deco']
        g.keep = 1
        yg = min(self.ground_at(*sd.P(q, -0.3, 0)[:2]) for q in (a - 1, a, a + 1))
        top = yg + 1.25
        p0, p1 = -PLINTH_OUT - 0.06, -PLINTH_OUT - 0.46
        sd.box(g, a - 0.95, a + 0.95, p1, p0, yg - 0.1, top, A('ex_log', '#7a6a52'), skip=('-z',))
        g.keep = 0
        ends = [A('ex_trim', c) for c in ('#c9ae82', '#b89a6c', '#d2bb93')]
        rnd = random.Random(self.bid)
        out = [sd.n[0], sd.n[1], 0]
        for r in range(9):
            for i in range(13 - r % 2):
                x, y = a - 0.88 + i * 0.146 + (r % 2) * 0.073, yg + 0.08 + r * 0.132
                R = rnd.uniform(0.052, 0.068)
                ph = rnd.random()
                pts = [sd.P(x + R * math.cos((q + ph) * math.pi / 3), p1 - 0.006, y + R * math.sin((q + ph) * math.pi / 3)) for q in range(6)]
                d.poly(pts, rnd.choice(ends), out)
        c = [sd.P(a - 1.02, p0, top + 0.05), sd.P(a + 1.02, p0, top + 0.05), sd.P(a + 1.02, p1 - 0.12, top + 0.01), sd.P(a - 1.02, p1 - 0.12, top + 0.01)]
        k16.hexa(d, c + [(q[0], q[1], q[2] + 0.02) for q in c], A('ex_roof_metal', '#7d8080'))

    # ---- the row of detail_extras
    def extras(self):
        r = lambda v, n=3: round(float(v), n)
        rooms = []
        for q in self.rooms:
            if q['c'] < 0:
                rooms.append(dict(name='', c=-1, k='plafond', **UNLIT))
                continue
            p, room = q['lamp'], q['room']
            row = dict(name=q['name'], kind=q['kind'], c=q['c'], lamp=self.wr(p), k=q['k'], sw=None, sky=q['sky'],
                       r=[r(room.u0 - self.L / 2), r(self.W / 2 - room.v1), r(room.u1 - self.L / 2), r(self.W / 2 - room.v0)], y=r(q['y'] + self.y0), h=r(q['h']))
            if q['sw']:
                n = self.dir(q['sw'][1])
                row['sw'] = self.wr(q['sw'][0]) + [r(n[0], 4), r(n[2], 4)]
            rooms.append(row)
        pts = [self.world(v) for g in self.geo.values() for v in g.V]
        x, y, z = [[p[i] for p in pts] for i in range(3)]
        chunks = []
        for c, g in sorted(self.chunks.items()):
            q = np.array([self.world(v) for h in g.values() for v in h.V])
            chunks.append(dict(c=c, box=[r(v, 2) for v in (*q.min(0), *q.max(0))]))
        ctr = self.world((self.L / 2, self.W / 2, 0))
        return dict(id=self.bid, kind='hangar' if self.spec['roof']['shape'] == 'arch' else self.kind, y0=r(self.y0), ye=r(self.y0 + self.eave), top=r(max(y), 2), box=[r(v, 2) for v in (min(x), min(z), max(x), max(z))],
                    rect=[r(ctr[0]), r(ctr[2]), r(self.yaw((1, 0)), 5), r(self.L), r(self.W)], rooms=rooms, panes=self.panes, doors=self.doors, chunks=chunks)

    def clear(self):
        """The rectangles (game x, z) that lose the trees of the base tile."""
        rs = [self.rect, *self.annex, *(b['rect'] for b in self.bays), *((q[0], q[2], q[1], q[3]) for q in self.porch)]
        out = []
        for u0, v0, u1, v1 in rs:
            c = [self.world((u, v, 0)) for u in (u0 - 0.6, u1 + 0.6) for v in (v0 - 0.6, v1 + 0.6)]
            out.append([round(f(p[i] for p in c), 2) for f, i in ((min, 0), (min, 2), (max, 0), (max, 2))])
        return out

    def flight_rings(self):
        """The outlines (game x, z) of the steps before its doors, in the order of `flights`."""
        out = []
        for sd, a0, a1, e, dep, run, _, ahead in self.flights:
            f = -(dep + run * ahead)
            out.append([self.world((*sd.P(a, d, 0)[:2], 0))[::2] for a, d in ((e[0], 0.0), (e[1], 0.0), (e[1], f), (e[0], f))])
        return out

    def outline(self):
        """The rings (game x, z) of the house and its annexes."""
        if self.bid in GONE:
            return []
        return self._rings([self.rect, *self.annex, *(b['rect'] for b in self.bays)])

    def closed(self):
        """The rings of `outline` that have walls: a roof on posts is no wall, a door under it leads outside."""
        if self.bid in GONE:
            return []
        return self._rings([self.rect, *(q for i, q in enumerate(self.annex) if not (i in self.part_at and self.part_at[i]['open'])), *(b['rect'] for b in self.bays)])

    def _rings(self, rects):
        return [[self.world((u, v, 0))[::2] for u, v in ((q[0], q[1]), (q[2], q[1]), (q[2], q[3]), (q[0], q[3]))] for q in rects]


class _Local:
    """The frame of `furnish` (build_furniture.py): the frame of the house itself."""
    box = staticmethod(lambda g, x0, x1, y0, y1, z0, z1, mat, skip=(): k16.box(g, x0, x1, y0, y1, z0, z1, mat, skip=skip))
    poly = staticmethod(lambda g, pts, mat, nh=None, uv=None: g.poly(pts, mat, nh, uv))
    P = staticmethod(lambda x, y, z: (x, y, z))
    V = staticmethod(lambda v: v)


LOCAL = House.local = _Local()
LEAF_MAT = {'gate': 'ex_roof_metal', 'board': 'ex_boards_v', 'panel': 'ex_trim', 'glazed': 'ex_trim', 'metal': 'ex_metal', 'padded': 'in_fabric', 'inner': 'in_enamel', 'inner_glazed': 'in_enamel'}


# ----------------------------------------------------------------------------- meshes

class Mesh:
    """Faces of many houses with one prefix, in the game frame."""

    def __init__(self):
        self.V, self.F, self.UV, self.M, self.C, self.A, self.N = [], [], [], [], [], [], {}

    def add(self, g, h, bid):
        """The faces of a DGeo of house `h` (h None: they are in the game frame already, as Blender coordinates)."""
        b = len(self.V)
        if h:
            for p in g.V:
                x, y, z = h.world(p)
                self.V.append((x, -z, y))
            for i, n in g.N.items():
                x, y, z = h.dir(n)
                self.N[b + i] = (x, -z, y)
        else:
            self.V.extend(g.V)
            self.N.update({b + i: n for i, n in g.N.items()})
        for f, m, (part, keep) in zip(g.F, g.M, g.A):
            self.F.append(tuple(b + i for i in f))
            mat, col = tex.COLOURS[m]
            self.M.append(mat)
            self.C.extend(mill.tones(h, [g.V[i] for i in f], col) if h and h.bid == mill.STORE and mat == 'dt_ex_brick_old' else [col] * len(f))
            self.A.extend([(bid, part + 1024 * keep)] * len(f))
        self.UV.extend(g.UV)

    def object(self, name, coll, mats, ids=True):
        if not self.F:
            return None
        names = sorted(set(self.M))
        idx = {m: i for i, m in enumerate(names)}
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.V, [], self.F)
        me.uv_layers.new(name='UVMap').data.foreach_set('uv', np.array(self.UV, np.float32).ravel())
        me.polygons.foreach_set('material_index', np.array([idx[m] for m in self.M], np.int32))
        me.polygons.foreach_set('use_smooth', np.full(len(self.F), bool(self.N)))
        ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
        C = np.ones((len(self.V), 4), np.float32)
        C[:, :3] = self.C
        ca.data.foreach_set('color', C.ravel())
        me.color_attributes.active_color = ca
        if ids:
            a = np.array(self.A, np.float32)
            for i in (0, 1):
                me.attributes.new(f'_FEATURE_ID_{i}', 'FLOAT', 'POINT').data.foreach_set('value', a[:, i])
        for m in names:
            me.materials.append(mats[m])
        me.update()
        if self.N:
            loops = []
            for f in self.F:
                flat = None if f[0] in self.N else k16.newell([self.V[i] for i in f])
                loops += [self.N[i] if i in self.N else flat for i in f]
            me.normals_split_custom_set(loops)
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        return ob


class StreetAdd:
    """The `add` of detail_street.py: meshes in the game frame, one object for each node name with all its materials.
    The positions stay as they are (the border of a road surface must equal the base tile bit by bit)."""

    def __init__(self, coll, mats):
        self.coll, self.mats, self.nodes, self.objs = coll, mats, {}, []

    def __call__(self, node_name, material, verts, faces, uvs, colours, keep=1, normals=None):
        if faces:
            self.nodes.setdefault(node_name, []).append((material, verts, faces, uvs, colours, normals))

    def objects(self):
        for name, parts in self.nodes.items():
            V, F, UV, C, MI, N, mats = [], [], [], [], [], [], []
            smooth = any(p[5] is not None for p in parts)
            for material, verts, faces, uvs, colours, normals in parts:
                key = material[4:] if material.startswith('k16_') else material
                if key not in self.mats:
                    self.mats[key] = bpy.data.materials.get(material) or bpy.data.materials.new(material)
                if self.mats[key] not in mats:
                    mats.append(self.mats[key])
                b = len(V)
                V += [(x, -z, y) for x, y, z in verts]
                fs = [tuple(b + i for i in f) for f in faces]
                F += fs
                UV += list(uvs)
                C += list(colours)
                MI += [mats.index(self.mats[key])] * len(faces)
                if smooth:
                    for f, g in zip(faces, fs):
                        n = None if normals is not None else k16.newell([V[i] for i in g])
                        N += [n or (normals[i][0], -normals[i][2], normals[i][1]) for i in f]
            me = bpy.data.meshes.new(name)
            me.from_pydata(V, [], F)
            me.uv_layers.new(name='UVMap').data.foreach_set('uv', np.array(UV, np.float32).ravel())
            ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER')
            col = np.ones((len(C), 4), np.float32)
            col[:, :3] = np.array(C, np.float32).reshape(-1, 3)
            ca.data.foreach_set('color', col.ravel())
            me.color_attributes.active_color = ca
            for m in mats:
                me.materials.append(m)
            me.polygons.foreach_set('material_index', np.array(MI, np.int32))
            me.polygons.foreach_set('use_smooth', np.full(len(F), smooth))
            me.update()
            if smooth:
                me.normals_split_custom_set(N)
            ob = bpy.data.objects.new(name, me)
            self.coll.objects.link(ob)
            self.objs.append(ob)
        return self.objs


def export(path, objs, images=False):
    for ob in bpy.data.objects:
        ob.select_set(False)
    for ob in objs:
        ob.select_set(True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    op = bpy.ops.export_scene.gltf
    valid = set(op.get_rna_type().properties.keys())
    kw = dict(filepath=path, export_format='GLB', use_selection=True, export_extras=True, export_yup=True, export_apply=False, export_cameras=False,
              export_lights=False, export_vertex_color='ACTIVE', export_attributes=True, export_image_format='AUTO' if images else 'NONE', export_texcoords=True,
              export_normals=True, export_materials='EXPORT', export_animations=False)
    op(**{q: v for q, v in kw.items() if q in valid})


def drop(objs):
    for ob in objs:
        me = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if isinstance(me, bpy.types.Mesh) and me.users == 0:
            bpy.data.meshes.remove(me)


# ----------------------------------------------------------------------------- tiles

CENTRE = {h['i']: h['c'] for h in reversed(json.load(open(os.path.join(ROOT, 'web', 'public', 'town_meta.json'), encoding='utf-8'))['houses'])}


def plan_key(s):
    """The type of a house: its use, storeys and rounded size (also tools/street/archive.py)."""
    a, b = sorted((s['length'], s['width']))
    return f'{s["kind"]}-{s["storeys"]}{"a" if s["attic"] else ""}-{round(a / 2) * 2:.0f}x{round(b / 3) * 3:.0f}'


@functools.lru_cache(None)
def plan_library(key):
    path = os.path.join(ROOT, 'data', 'detail', 'plans', f'{key}.json')
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else None


def stretched(v, L, W):
    """The layout `v` ({length, width, layout}) in the size L x W, as it is and mirrored."""
    turned = (v['length'] >= v['width']) != (L >= W)
    for flip in (False, True):
        out = json.loads(json.dumps(v['layout']))
        for r in (r for fl in out['floors'] for r in fl['rooms']):
            u0, u1, v0, v1 = r['u0'] / v['length'], r['u1'] / v['length'], r['v0'] / v['width'], r['v1'] / v['width']
            if turned:
                u0, u1, v0, v1 = v0, v1, u0, u1
            if flip:
                u0, u1 = 1 - u1, 1 - u0
            r.update(u0=round(u0 * L, 3), u1=round(u1 * L, 3), v0=round(v0 * W, 3), v1=round(v1 * W, 3))
        yield out


def tile_of(b):
    """The tile that has the placeholder house: build_town.py goes by the centre of the outline, not of the rectangle."""
    x, z = CENTRE.get(b['id'], b['rect'][:2])
    return int((x - TX0) // TILE), int((z - TZ0) // TILE)


def glb_json(path):
    with open(path, 'rb') as f:
        head = f.read(20)
        return json.loads(f.read(struct.unpack_from('<I', head, 12)[0]))


def published(i, j):
    """The house ids of the published exterior file of a tile."""
    p = os.path.join(PUB, f'd_{i}_{j}.glb')
    if not os.path.exists(p):
        if f'detail/d_{i}_{j}.glb' in STREAMED:
            sys.exit(f'build_detail.py: d_{i}_{j}.glb is published, but not here: tools/tiles.py pull')
        return []
    ex = next((n['extras'] for n in glb_json(p)['nodes'] if n.get('name') == 'detail_extras'), None)
    return [h['id'] for h in json.loads(ex['json'])['houses']] if ex else []


def greenhouses():
    """The outbuildings that are greenhouses (detail_yard.py): they stand in the street part of the tile, not as houses."""
    import detail_yard
    return set(detail_yard.land()['glass'])


_FORCED = set()             # houses that are asked for without a spec


@functools.lru_cache(4)
def _ground_of(i, j):
    return Ground(i, j) if os.path.exists(os.path.join(STREET, 'tiles', f'g_{i}_{j}.json')) else None


_BUILT = {}                 # the houses that this run made


@functools.lru_cache(None)
def front_doors(bid):
    """[(foot, way, porches)] of the outside doors of a house that one can enter: the point before the steps, the points from the
    door to it, the outlines of all steps of the house. The same in the tile of the house and in the one beside it."""
    b = TOWN['buildings'][bid]
    if not b.get('rect') or b['type'] not in KIND or not (spec_path(bid) or bid in _FORCED):
        return []
    h = _BUILT.get(bid)
    if h is None:
        g = _ground_of(*tile_of(b))
        if g is None or bid not in houses_of(*tile_of(b)) and bid not in _FORCED:
            return []
        h = make_house(b, g)
    if not h.enter:
        return []
    at = lambda p: h.world((*p[:2], 0))[::2]
    porches, out = h.flight_rings(), []
    for d in h.doors:
        if not d['ext']:
            continue
        c, s = math.cos(d['yaw']), math.sin(d['yaw'])
        p = (d['at'][0] + c * d['w'] / 2, d['at'][2] - s * d['w'] / 2)
        n = next(((q * s, q * c) for q in (1, -1) if not any(inside(r, p[0] + q * s * 0.4, p[1] + q * c * 0.4) for r in h.closed())), None)
        if n is None:
            continue
        front = (p[0] + n[0] * 0.65, p[1] + n[1] * 0.65)
        fl = next((f for f, r in zip(h.flights, porches) if inside(r, *front)), None)
        if fl is None:
            out.append((front, [p], porches))
            continue
        sd, a0, a1, e, dep, run, sides, ahead = fl
        if ahead:
            foot, way = at(sd.P((a0 + a1) / 2, -(dep + run + 0.45), 0)), [p]
        else:
            k = 0 if sides[0] else 1
            foot, way = at(sd.P(e[k] + (0.45 if k else -0.45), -dep / 2, 0)), [p, at(sd.P((a0 + a1) / 2, -dep / 2, 0))]
        out.append((foot, way, porches))
    return out


def houses_of(i, j, extra=()):
    ids = {b['id'] for b in TOWN['buildings'] if b.get('rect') and tile_of(b) == (i, j) and (b['id'] in extra or spec_path(b['id']) or b['id'] in outbuildings())}
    return sorted((ids | {n for n in published(i, j) if tile_of(TOWN['buildings'][n]) == (i, j)}) - greenhouses() - waiting())


def make_house(b, ground):
    if b['id'] == kita.BID:
        _BUILT[b['id']] = kita.house(House, b, ground)
        return _BUILT[b['id']]
    if load_spec(b).get('typical'):
        h = typical.house(House, b, ground)
    else:
        h = House.__new__(House)
        h.porch = []
        h.__init__(b, ground)
    _BUILT[b['id']] = h.build()
    return _BUILT[b['id']]


def neighbours(houses, i, j):
    """The detailed houses of the tiles around that touch a house of this one, built from the ground of their own tile: they
    are the same as in the GLB of that tile."""
    have, out = {h.bid for h in houses}, []
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            q = (i + di, j + dj)
            if q == (i, j):
                continue
            boxes = [(h, bbox([p for r in h.outline() for p in r])) for h in houses if h.bid not in GONE]
            ids = []
            for bid in houses_of(*q):
                a = bbox(TOWN['buildings'][bid]['pts'])
                if bid not in have and any(a[0] < b[2] + 1.5 and b[0] < a[2] + 1.5 and a[1] < b[3] + 1.5 and b[1] < a[3] + 1.5 for _, b in boxes):
                    ids.append(bid)
            if ids:
                if not os.path.exists(os.path.join(STREET, 'tiles', f'g_{q[0]}_{q[1]}.json')):
                    subprocess.run(['bun', os.path.join(ROOT, 'tools', 'town_ground.mjs'), f'{q[0]},{q[1]}'], check=True)
                g = Ground(*q)
                out += [make_house(TOWN['buildings'][bid], g) for bid in ids]
                print(f'tile {i} {j}: at houses {ids} of the tile {q[0]} {q[1]}')
    return out


def build_houses(i, j, extra=()):
    ground = Ground(i, j)
    out = []
    for bid in houses_of(i, j, extra):
        t0 = time.time()
        h = make_house(TOWN['buildings'][bid], ground)
        out.append(h)
        tri = lambda g: sum(len(f) - 2 for f in g.F)
        print(f'house {bid}: {h.kind} {h.L:.1f} x {h.W:.1f} m, {h.storeys} storeys, style {h.style}, plan {h.plan.template if h.plan else "closed"}, {len(h.rooms)} rooms, {len(h.panes)} panes, '
              f'{len(h.doors)} doors, {len(h.annex)} annexes, {[(b["side"], len(b["open"]), b["n"]) for b in h.bays]} bays, tris outside {sum(tri(g) for g in h.geo.values())}, inside {[sum(tri(g) for g in c.values()) for c in h.chunks.values()]}, {time.time() - t0:.1f} s', flush=True)
        for n in h.notes:
            print(f'house {bid}: note: {n}')
    forms.part_houses(out, neighbours(out, i, j))
    return ground, out


def keep_clear(i, j, houses):
    """The outlines (game x, z) that the street must not touch: the detailed houses with their porches, the other houses."""
    own, glass = {h.bid for h in houses}, greenhouses() | GONE
    x0, z0 = TX0 + TILE * i, TZ0 + TILE * j
    out = [r for h in houses for r in h.outline()]
    for h in houses:
        for q in h.porch:
            out.append([h.world((u, v, 0))[::2] for u, v in ((q[0], q[2]), (q[1], q[2]), (q[1], q[3]), (q[0], q[3]))])
    for b in TOWN['buildings']:
        if b['id'] not in own and b['id'] not in glass and b.get('rect') and x0 - 40 < b['rect'][0] < x0 + TILE + 40 and z0 - 40 < b['rect'][1] < z0 + TILE + 40:
            out.append([tuple(p) for p in b['pts']])
    # the hand-made buildings of the quarter (AGENTS.md section 2p) and their court
    import kv_site
    near = lambda r: any(x0 - 40 < x < x0 + TILE + 40 and z0 - 40 < z < z0 + TILE + 40 for x, z in r)
    return out + [r for r in [kv_site.corners(p) for p in kv_site.PADS + kv_site.CLEAR] + [kv_site.COURT] if near(r)] + brick.outlines(x0, z0, x0 + TILE, z0 + TILE) + rail.outlines(x0, z0, x0 + TILE, z0 + TILE) + farm.outlines(x0, z0, x0 + TILE, z0 + TILE) + selhoz.outlines(x0, z0, x0 + TILE, z0 + TILE)


def has_street(i, j):
    """The tile has a survey of its streets (`street`), measured roads (`roads`) or a scene of detail_drone.py."""
    import detail_drone
    return detail_drone.in_tile(i, j) or any(os.path.exists(os.path.join(ROOT, 'data', 'detail', d, f'{i}_{j}.json')) for d in ('street', 'roads'))


def street_of(i, j, ground, houses, add, report=None):
    """The street of the tile through `add` (detail_street.py), when its builder and its data exist: its extras."""
    if not has_street(i, j):
        return {}
    path = os.path.join(ROOT, 'data', 'detail', 'street', f'{i}_{j}.json')
    import detail_street
    import detail_yard
    detail_yard.front_doors = front_doors
    detail_yard.built_rings = lambda bid: _BUILT[bid].closed()
    _FORCED.update(h.bid for h in houses if h.enter)
    holes, put = pits(i, j), add
    if holes:
        put = typical.spared(add, holes)
        if report is not None:                  # the checks of the street look at its meshes as they were made
            report['whole'], cut = [], put
            put = lambda *a, **k: (report['whole'].append((*a[:6], k.get('normals', a[7] if len(a) > 7 else None))), cut(*a, **k))[1]
    sx = detail_street.build_street((i, j), json.load(open(path, encoding='utf-8')) if os.path.exists(path) else None, ground.data, keep_clear(i, j, houses), put, report) or {}
    bare = brick.build(i, j, ground, add, detail_street.Shape)                # the brick works at Ķieģeļu iela
    bare = (bare or []) + selhoz.clear(TX0 + TILE * i, TZ0 + TILE * j, TX0 + TILE * (i + 1), TZ0 + TILE * (j + 1))      # Selhoztekhnika: its parts east of the site
    for place in (rail, farm):                                               # the places made by hand: the sleeper depot, the farm yard
        q = place.build(i, j, ground, add, detail_street.Shape)
        bare += q.get('clear', [])
        if q.get('lit'):
            sx['lit'] = sx.get('lit', []) + q['lit']
    if bare:
        sx['clear'] = sx.get('clear', []) + bare
    sx['gcut'] = typical.dig(ground, holes, sx.get('gcut') or {}, add)
    return sx


def pits(i, j):
    """The rings (game x, z) of the basements of the typical project that reach into the tile, also from a house of the tile beside it."""
    x0, z0, e, out = TX0 + TILE * i, TZ0 + TILE * j, typical.PIT, []
    for b in TOWN['buildings']:
        if not b.get('rect') or not (x0 - 60 < b['rect'][0] < x0 + TILE + 60 and z0 - 60 < b['rect'][1] < z0 + TILE + 60) or not spec_path(b['id']):
            continue
        s = load_spec(b)
        if s.get('typical'):
            L, W, U, f, O = footing(b, s)[:5]
            if can_enter(b, s, L, W):
                out.append([(O[0] + U[0] * u + f[0] * v, O[1] + U[1] * u + f[1] * v) for u, v in ((e, e), (L - e, e), (L - e, W - e), (e, W - e))])
    return out


def build_tile(i, j, extra, coll, mats, out_dir):
    ground, houses = build_houses(i, j, extra)
    if not houses and not has_street(i, j):
        print(f'tile {i} {j}: nothing to build')
        return []
    objs = []
    names = dict(solid='solid__dt', col='col__dt', deco='deco__dt', glass='glass__dt', blind='blind_')       # what collides comes first
    for kind, pre in names.items():
        m = Mesh()
        for h in houses:
            if kind in h.geo:
                m.add(h.geo[kind], h, h.bid)
        objs.append(m.object(f'{pre}_{i}_{j}', coll, mats))
    add = StreetAdd(coll, mats)
    sx = street_of(i, j, ground, houses, add)
    sobj = add.objects()
    ex = dict(houses=[h.extras() for h in houses], inst=defaultdict(list), trees=sx.get('trees', []), clear=[c for h in houses for c in h.clear()] + sx.get('clear', []), gcut=sx.get('gcut', {}),
              gone=sorted(b for b in greenhouses() if sx and tile_of(TOWN['buildings'][b]) == (i, j)))
    for src in [h.inst for h in houses] + [sx.get('inst', {})]:
        for n, rows in src.items():
            ex['inst'][n] += rows
    ex.update({q: sx[q] for q in ('icut', 'ccut', 'brk', 'spans', 'lit') if sx.get(q)})             # the measured roads (detail_pave.py, detail_things.py)
    e = bpy.data.objects.new('detail_extras', None)
    if ex['gcut']:
        import detail_street
        ex = detail_street.runs(ex)
    e['json'] = json.dumps(ex, ensure_ascii=False, separators=(',', ':'), allow_nan=False)          # the browser reads no NaN: the whole tile would stay without its detail
    coll.objects.link(e)
    objs = [o for o in objs + sobj if o] + [e]
    prims = sum(len(o.data.materials) for o in objs if o.data)
    if prims > 60:
        print(f'tile {i} {j}: {prims} nodes x materials, the limit is 60')
    path = os.path.join(out_dir, f'd_{i}_{j}.glb')
    export(path, objs)
    size = os.path.getsize(path)
    drop(objs)
    for old in [f for f in os.listdir(out_dir) if any(f.startswith(f'n_{h.bid}_') for h in houses)]:
        os.remove(os.path.join(out_dir, old))
    n = 0
    for h in houses:
        for c, g in sorted(h.chunks.items()):
            objs = []
            for kind in ('solid', 'col', 'deco'):
                m = Mesh()
                m.add(g[kind], h, h.bid)
                objs.append(m.object(f'{kind}__n_{h.bid}_{c}', coll, mats))
            objs = [o for o in objs if o]
            p = os.path.join(out_dir, f'n_{h.bid}_{c}.glb')
            export(p, objs)
            size += os.path.getsize(p)
            n += 1
            drop(objs)
    print(f'tile {i} {j}: {len(houses)} houses, {n} chunks, {prims} primitives outside, {size // 1024} KiB raw', flush=True)
    return houses


# ----------------------------------------------------------------------------- parts

def leaf(style):
    """A door leaf in the unit box: x from the hinge, y (here z) up, thickness -0.5..0.5; the handles stand out of it.
    The sizes are given for a leaf of 0.8 x 2.0 x 0.04 m."""
    g = DGeo()
    W, H, T = (0.8, 2.0, 0.04) if style != 'gate' else (2.1, 3.6, 0.06)
    m = 'dt_' + LEAF_MAT[style]
    iron = A('ex_metal' if style in ('board', 'panel', 'glazed', 'metal', 'gate') else 'in_metal', '#7d8183')
    dark = A('ex_metal' if style in ('board', 'panel', 'glazed', 'metal', 'gate') else 'in_misc', '#2b2d2e')
    glass = A('ex_trim' if style == 'glazed' else 'in_misc', '#8fa3a6')
    bx = lambda x0, x1, z0, z1, d0, d1, mat, skip=(): k16.box(g, x0, x1, d0, d1, z0, z1, mat, skip=skip)
    if style in ('glazed', 'inner_glazed'):
        gz0, gz1 = 0.95, 1.80
        r = [(0, W, 0, gz0), (0, W, gz1, H), (0, 0.12, gz0, gz1), (W - 0.12, W, gz0, gz1), (0.12, W - 0.12, 1.36, 1.39)]
        union(g, [(a, b, -T / 2, T / 2, c, d, m) for a, b, c, d in r])
        for q in ((0.12, W - 0.12, gz0, 1.36), (0.12, W - 0.12, 1.39, gz1)):
            for s in (-1, 1):
                g.poly([(q[0], s * 0.004, q[2]), (q[1], s * 0.004, q[2]), (q[1], s * 0.004, q[3]), (q[0], s * 0.004, q[3])], glass, (0, s, 0))
    else:
        bx(0, W, 0, H, -T / 2, T / 2, m)
    for s in (-1, 1):
        f = lambda x0, x1, z0, z1, d, mat: bx(x0, x1, z0, z1, *sorted((s * T / 2, s * (T / 2 + d))), mat, skip=('-y' if s > 0 else '+y',))
        if style in ('panel', 'inner', 'glazed', 'inner_glazed'):
            tops = [(0.15, 0.80)] if 'glazed' in style else [(0.15, 0.85), (1.05, 1.85)]
            for z0, z1 in tops:
                f(0.13, W - 0.13, z0, z1, 0.006, m)
        elif style == 'board':
            if s < 0:
                for z in (0.25, 1.65):
                    f(0.04, W - 0.04, z, z + 0.12, 0.022, m)
        elif style == 'gate' and s > 0:         # the frame of angle steel
            for q in ((0.0, W, 0.0, 0.08), (0.0, W, H - 0.08, H), (0.0, W, 1.7, 1.78), (0.0, 0.08, 0.08, 1.7), (W - 0.08, W, 0.08, 1.7), (0.0, 0.08, 1.78, H - 0.08), (W - 0.08, W, 1.78, H - 0.08)):
                f(*q, 0.02, iron)
        elif style == 'metal':
            f(0.05, W - 0.05, 0.05, H - 0.05, 0.004, m)
        elif style == 'padded':
            for x0, x1 in ((0.03, 0.05), (W - 0.05, W - 0.03)):
                f(x0, x1, 0.03, H - 0.03, 0.006, A('in_metal', '#b18a3e'))
            for i in range(1, 8):
                f(0.05, W - 0.05, i * H / 8 - 0.004, i * H / 8 + 0.004, 0.004, A('in_metal', '#b18a3e'))
        f(W - 0.085, W - 0.045, 0.98, 1.14, 0.009, iron)
        # the handle: a lever on a neck
        a, b = sorted((s * (T / 2 + 0.009), s * (T / 2 + 0.045)))
        bx(W - 0.072, W - 0.058, 1.06, 1.074, a, b, iron, skip=('-y' if s > 0 else '+y',))
        a, b = sorted((s * (T / 2 + 0.045), s * (T / 2 + 0.058)))
        bx(W - 0.17, W - 0.055, 1.057, 1.077, a, b, dark)
    clean([g])
    g.V = [(x / W, y / T, z / H) for x, y, z in g.V]
    return g


def shrub(seed, tris=700):
    """A bush of whole leaf cards of the Poly Haven shrub, thinned to `tris` triangles; the cards grow to keep it dense."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(k16.PH, 'models', 'shrub_02', 'shrub_02_1k.gltf'))
    new = [o for o in bpy.data.objects if o not in before]
    src = sorted((o for o in new if o.type == 'MESH'), key=lambda o: o.name)[(0, 2)[seed]]
    me = src.data
    M = src.matrix_world
    par = list(range(len(me.vertices)))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for e in me.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        par[a] = b
    isl = defaultdict(list)
    me.calc_loop_triangles()
    for t in me.loop_triangles:
        isl[find(t.vertices[0])].append(t)
    P = np.array([M @ v.co for v in me.vertices])
    rnd = random.Random(seed)
    cards = sorted(isl.values(), key=lambda c: -len(c))
    total = sum(len(c) for c in cards)
    rnd.shuffle(cards)
    keep, n = [], 0
    for c in cards:
        if n + len(c) <= tris and len(c) <= 60:
            keep.append(c)
            n += len(c)
    grow = min(2.6, math.sqrt(total / max(n, 1)) * 0.8)
    used = np.array([P[i] for c in keep for t in c for i in t.vertices])
    lo, hi = used.min(0), used.max(0)
    ctr = (lo + hi) / 2
    g = DGeo()
    uvl = me.uv_layers.active.data
    for c in keep:
        q = np.array([P[i] for t in c for i in t.vertices])
        m = q.mean(0)
        for t in c:
            pts = [(P[i] - m) * grow + m for i in t.vertices]
            pts = [(float(p[0] - ctr[0]), float(p[1] - ctr[1]), float(p[2] - lo[2] - 0.05)) for p in pts]
            nr = np.array(m) - np.array([ctr[0], ctr[1], lo[2] - 0.6])
            nr = tuple(float(v) for v in nr / np.linalg.norm(nr))
            g.poly(pts, 'dt_st_shrub', None, uv=[tuple(uvl[l].uv) for l in t.loops], ln=[nr] * 3)
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    return g


def prop(name, mat, tris=700):
    """A Poly Haven model as an instanced part: x right, front to -y (the game: +z), origin on the ground."""
    V, T, UV, N = furn.load_model(name, tris)
    z0 = min(v[2] for v in V)
    g = DGeo()
    for t, uv, n in zip(T, UV, N):
        g.poly([(-V[i][0], -V[i][1], V[i][2] - z0) for i in t], mat, None, uv=uv, ln=[(-q[0], -q[1], q[2]) for q in n])
    return g


def written_prop(path):
    """A prop that a model wrote (tools/street/prop.py): `build(g, k)` with the material names without `dt_`."""
    spec = importlib.util.spec_from_file_location(os.path.basename(path)[:-3], path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    g = DGeo()
    g.map = {n: 'dt_' + n for n in tex.MATS}
    for n in tex.MATS:                  # `box` and `poly` look up the size of the texture by the short name
        k16.MATDEF.setdefault(n, k16.MATDEF['dt_' + n])
    mod.build(g, k16)
    clean([g])
    return g


HOUSE_PROPS = {'utility_box': lambda: prop('utility_box_01', 'dt_ex_props'), 'bucket': lambda: prop('wooden_bucket_01', 'dt_ex_props'),
               'bench': lambda: prop('painted_wooden_bench', 'dt_ex_props'), 'shrub_01': lambda: shrub(0), 'shrub_02': lambda: shrub(1)}
for _p in sorted(glob.glob(os.path.join(ROOT, 'blender', 'detail_props', '*.py'))):
    HOUSE_PROPS[os.path.basename(_p)[:-3]] = functools.partial(written_prop, _p)


def build_parts(coll, out_dir):
    T = {}
    tex.textures(T)
    try:
        import detail_street
        arr = detail_street.decal_atlas(1024)
        tex.MEANS['decal'] = [1.0, 1.0, 1.0]
        old, k16.TEX_OUT = k16.TEX_OUT, tex.OUT
        T['decal'] = tex._save_rgba('dt_decal', np.asarray(arr), 1024)
        k16.TEX_OUT = old
    except (ImportError, AttributeError) as e:
        print(f'parts: no decal atlas ({e})')
        detail_street = None
    tex.atlases(T)
    json.dump(dict(sorted(tex.MEANS.items())), open(os.path.join(tex.OUT, 'means.json'), 'w'), indent=0)
    tex.COLOURS.clear()                 # the means are new
    tex.init(k16)
    mats = tex.materials(T)
    objs = []

    def put(name, g, ids=False):
        m = Mesh()
        m.add(g, None, 0)
        objs.append(m.object(name, coll, mats, ids))

    for n in tex.MATS:
        g = DGeo()
        g.poly([(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)], 'dt_' + n, (0, -1, 0), uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
        put(f'matquad_k16_dt_{n}', g, True)
    for s in LEAF_MAT:
        put(f'leaf_{s}', leaf(s))
    for n, make in HOUSE_PROPS.items():
        put(f'inst_{n}', make())
    if detail_street and hasattr(detail_street, 'build_parts'):
        add = StreetAdd(coll, mats)
        detail_street.build_parts(add)
        objs += add.objects()
    path = os.path.join(out_dir, 'detail_parts.glb')
    export(path, objs, images=True)
    for o in objs:
        if not o.name.startswith('matquad'):
            print(f'part {o.name}: {sum(len(p.vertices) - 2 for p in o.data.polygons)} triangles')
    print(f'parts: {len(objs)} objects, {os.path.getsize(path) // 1024} KiB -> {path}')
    drop(objs)


# ----------------------------------------------------------------------------- pictures

def render(ground, houses, ids, coll, out_dir, cameras=()):
    """One picture from the street and one from the back of each house, one of each room (the lamp on). With `cameras`
    (tools/street/review.py --cameras) only one picture for each photo, from its point, with the street of the tile."""
    os.makedirs(out_dir, exist_ok=True)
    T = {}
    tex.load(T)
    mats = tex.materials(T, vertex=True)
    import detail_street
    for n, m in mats.items():
        if 'dt_st_' in n and m.use_nodes:
            detail_street.object_colour(m)
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE'
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 960, 600, 100
    sc.render.image_settings.file_format = 'JPEG'
    sc.eevee.taa_render_samples = 16
    sc.view_settings.view_transform = 'AgX'
    world = bpy.data.worlds.new('sky')
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs['Color'].default_value = (0.62, 0.70, 0.82, 1)
    sc.world = world
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sun.data.energy, sun.data.angle = 3.0, 0.02
    coll.objects.link(sun)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    coll.objects.link(cam)
    sc.camera = cam
    gm = {}
    street = StreetAdd(coll, mats)
    sx = street_of(*ground.ij, ground, houses, street) if cameras else {}
    grounds = [(ground.data, sx.get('gcut', {}))]
    if cameras:
        for q in ((a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b):
            path = os.path.join(STREET, 'tiles', f'g_{ground.ij[0] + q[0]}_{ground.ij[1] + q[1]}.json')
            if os.path.exists(path):
                grounds.append((json.load(open(path, encoding='utf-8')), {}))
        street.nodes = {n: v for n, v in street.nodes.items() if not n.startswith('col__')}
        street.objects()
        _instances(coll, mats, [h.inst for h in houses] + [sx.get('inst', {})])
    ground_colour = lambda name: next((v for q, v in (('asphalt', '#5a5a5c'), ('dirt', '#8a7555'), ('pavement', '#a9a8a3'), ('ballast', '#7d7467')) if q in name), '#66793f')
    for mt in bpy.data.materials:                   # the ground that the street made again keeps the materials of the base tile
        if mt.name.startswith('k16_town_') and mt.name != 'k16_town_curb':
            mt.use_nodes = True
            next(n for n in mt.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color'].default_value = (*k16.srgb_to_linear(k16.rgb(ground_colour(mt.name))), 1)
    for m, cut in [(m, c.get(m['material'])) for d, c in grounds for m in d['meshes']]:
        c = ground_colour(m['material'])
        mt = gm[m['material']] = bpy.data.materials.new('g_' + m['material'])
        mt.use_nodes = True
        next(n for n in mt.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color'].default_value = (*k16.srgb_to_linear(k16.rgb(c)), 1)
        me = bpy.data.meshes.new('ground')
        p = np.array(m['pos']).reshape(-1, 3)
        me.from_pydata(np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1).tolist(), [], np.delete(np.array(m['idx']).reshape(-1, 3), cut['t'] if cut else [], 0).tolist())
        me.materials.append(mt)
        coll.objects.link(bpy.data.objects.new('ground', me))
    leaves = {}

    def shoot(at, to, lens, path):
        from mathutils import Vector
        a, b = Vector((at[0], -at[2], at[1])), Vector((to[0], -to[2], to[1]))
        cam.location = a
        cam.rotation_euler = (b - a).to_track_quat('-Z', 'Y').to_euler()
        cam.data.lens, cam.data.clip_start, cam.data.clip_end = lens, 0.02, 600
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)

    ext = {}
    for h in houses:
        for kind in ('solid', 'deco', 'glass', 'blind'):
            m = Mesh()
            m.add(h.geo[kind], h, h.bid)
            ob = m.object(f'{kind}_{h.bid}', coll, mats)
            if ob:
                ext[(h.bid, kind)] = ob
    for h in houses:
        for d in h.doors:
            key = (d['style'], tuple(d['tint']))
            if key not in leaves:
                g = leaf(d['style'])
                m = Mesh()
                m.add(g, None, 0)
                own = 'dt_' + LEAF_MAT[d['style']]
                C = []
                for f, mt, al in zip(g.F, m.M, g.M):
                    C += [d['tint'] if al == own else tex.COLOURS[al][1]] * len(f)
                m.C = C
                ob = m.object(f'leaf_{len(leaves)}', coll, mats)
                leaves[key] = ob.data
                bpy.data.objects.remove(ob, do_unlink=True)
            ob = bpy.data.objects.new('leaf', leaves[key])
            x, y, z = d['at']
            ob.location, ob.rotation_euler, ob.scale = (x, -z, y), (0, 0, d['yaw']), (d['w'], d['t'], d['h'])
            coll.objects.link(ob)
    for c in cameras:
        h = next(h for h in houses if h.bid == c['bid'])
        gy = ground.sampler(c['x'] - 2, c['z'] - 2, c['x'] + 2, c['z'] + 2)(c['x'], c['z'])
        if gy is None:
            print(f'camera {c["name"]}: no ground under it (tools/town_ground.mjs for its tile), the height of the house instead')
            gy = h.y0 - h.spec['plinth_h']
        n = h.dir((0, -1))
        sun.rotation_euler = (math.radians(48), 0, math.atan2(n[0], n[2]) + math.radians(38))
        bg.inputs['Strength'].default_value = 0.8
        w, ht = c['size']
        sc.render.resolution_x, sc.render.resolution_y = w, ht
        eye = (c['x'], gy + c['above_ground'], c['z'])
        t = math.radians(c['pitch'])
        to = (eye[0] + c['dir'][0] * math.cos(t), eye[1] + math.sin(t), eye[2] + c['dir'][1] * math.cos(t))
        cam.data.sensor_fit = 'VERTICAL'
        shoot(eye, to, cam.data.sensor_height / 2 / math.tan(math.radians(c['vfov']) / 2), os.path.join(out_dir, f'{c["name"]}.jpg'))
    if cameras:
        print(f'{len(cameras)} pictures from the points of the photos -> {out_dir}')
        return
    for h in houses:
        if h.bid not in ids:
            continue
        bg.inputs['Strength'].default_value = 0.8
        n = h.dir((0, -1))
        sun.rotation_euler = (math.radians(48), 0, math.atan2(n[0], n[2]) + math.radians(38))
        sun.data.energy = 3.0
        mid = h.world((h.L / 2, 0, h.eave / 2))
        dist = max(h.L * 0.95, 11.0) + 2
        for name, u, v in (('street', h.L * 0.18, -dist), ('back', h.L * 0.85, h.W + dist)):
            p = h.world((u, v, 0))
            gy = h.g(p[0], p[2])
            to = mid if name == 'street' else h.world((h.L / 2, h.W, h.eave / 2))
            shoot((p[0], (gy if gy is not None else to[1] - 1) + 2.2, p[2]), to, 26, os.path.join(out_dir, f'{h.bid}_0_{name}.jpg'))
        blind = ext.get((h.bid, 'blind'))
        if blind:
            blind.hide_render = True
        bg.inputs['Strength'].default_value = 0.5
        for c, g in sorted(h.chunks.items()):
            objs = []
            for kind in ('solid', 'deco'):
                m = Mesh()
                m.add(g[kind], h, h.bid)
                objs.append(m.object('in', coll, mats))
            objs = [o for o in objs if o]
            for i, q in enumerate(h.rooms):
                if q['c'] != c:
                    continue
                r = q['room']
                u, v, y = q['lamp']
                L = bpy.data.objects.new('lamp', bpy.data.lights.new('lamp', 'POINT'))
                L.data.energy, L.data.color, L.data.shadow_soft_size = 45 + 6 * (r.u1 - r.u0) * (r.v1 - r.v0), (1.0, 0.86, 0.66), 0.12
                p = h.world((u, v, y - 0.35))
                L.location = (p[0], -p[2], p[1])
                coll.objects.link(L)
                # the corner that sees the most of the room: beside a door
                best = max((((r.u0 + 0.18, r.v0 + 0.18), (r.u1 - 0.18, r.v1 - 0.18)), ((r.u1 - 0.18, r.v0 + 0.18), (r.u0 + 0.18, r.v1 - 0.18)), ((r.u0 + 0.18, r.v1 - 0.18), (r.u1 - 0.18, r.v0 + 0.18)),
                            ((r.u1 - 0.18, r.v1 - 0.18), (r.u0 + 0.18, r.v0 + 0.18))), key=lambda e: _open_view(q, e[0]))
                shoot(h.world((*best[0], q['y'] + 1.75)), h.world((*best[1], q['y'] + 0.75)), 15, os.path.join(out_dir, f'{h.bid}_{i + 1:02d}_{q["kind"]}.jpg'))
                bpy.data.objects.remove(L, do_unlink=True)
            drop(objs)
        if blind:
            blind.hide_render = False
    print(f'pictures -> {out_dir}')


def _instances(coll, mats, rows):
    """The instanced props of the street and the houses, for pictures."""
    parts = StreetAdd(coll, mats)
    import detail_street
    detail_street.build_parts(parts)
    want = {n for r in rows for n in r}
    parts.nodes = {n: v for n, v in parts.nodes.items() if n[5:] in want}
    meshes = {o.name.split('.')[0][5:]: o for o in parts.objects()}
    for n, make in HOUSE_PROPS.items():
        if n in want:
            m = Mesh()
            m.add(make(), None, 0)
            meshes[n] = m.object(f'inst_{n}', coll, mats)
    for r in rows:
        for n, places in r.items():
            src = meshes.get(n)
            for row in places if src else ():
                coll.objects.link(detail_street.placed(bpy, n, src.data, row))
    for o in meshes.values():
        bpy.data.objects.remove(o, do_unlink=True)


def _open_view(q, c):
    """How far the furniture is from a corner of the room (up to 1.5 m)."""
    d = 1.5
    for e in q.get('pieces') or []:
        for x in e.get('ext', []):
            if x[2] > 1.0:
                b = x[0]
                d = min(d, math.hypot(max(b[0] - c[0], 0, c[0] - b[2]), max(b[1] - c[1], 0, c[1] - b[3])))
    return d


# ----------------------------------------------------------------------------- main

def parse_args(argv=None):
    argv = argv if argv is not None else (sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    opt = SimpleNamespace(tiles=[], houses=[], parts=False, render=None, cameras=None, out=OUT)
    it = iter(argv)
    for a in it:
        if a == '--tiles':
            opt.tiles = [tuple(int(v) for v in t.split(',')) for t in next(it).split(';')]
        elif a == '--houses':
            opt.houses = [int(v) for v in next(it).split(',')]
        elif a == '--parts':
            opt.parts = True
        elif a == '--render':
            opt.render = next(it)
        elif a == '--cameras':
            opt.cameras = json.load(open(next(it), encoding='utf-8'))
        elif a == '--specs':
            SPEC_DIRS.insert(0, next(it))
        elif a == '--out':
            opt.out = next(it)
        else:
            sys.exit(f'unknown argument {a}')
    if not opt.tiles:
        opt.tiles = sorted({tile_of(TOWN['buildings'][i]) for i in opt.houses or [c['bid'] for c in opt.cameras or ()]})
    return opt


def main():
    opt = parse_args()
    k16.clear_scene()
    coll = bpy.data.collections.new('DETAIL')
    bpy.context.scene.collection.children.link(coll)
    os.makedirs(opt.out, exist_ok=True)
    if opt.parts:
        build_parts(coll, opt.out)
    if opt.tiles and not tex.MEANS:
        sys.exit('build_detail.py: no blender/tex/detail/means.json, run --parts first')
    bare = tex.materials({})
    for i, j in opt.tiles:
        if opt.cameras is not None:
            cams = [c for c in opt.cameras if tile_of(TOWN['buildings'][c['bid']]) == (i, j) and (not opt.houses or c['bid'] in opt.houses)]
            if cams:
                ground, houses = build_houses(i, j, {c['bid'] for c in cams} | set(opt.houses))
                sub = bpy.data.collections.new('RENDER')
                bpy.context.scene.collection.children.link(sub)
                render(ground, houses, set(), sub, opt.render or os.path.join(STREET, 'renders'), cams)
                drop(list(sub.objects))
                bpy.data.collections.remove(sub)
            continue
        houses = build_tile(i, j, opt.houses, coll, bare, opt.out)
        if opt.render:
            sub = bpy.data.collections.new('RENDER')
            bpy.context.scene.collection.children.link(sub)
            render(Ground(i, j), houses, set(opt.houses) or {h.bid for h in houses}, sub, opt.render)
            drop(list(sub.objects))
            bpy.data.collections.remove(sub)


if __name__ == '__main__':
    main()
