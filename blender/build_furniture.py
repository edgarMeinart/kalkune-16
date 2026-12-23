"""Soviet furniture in the rooms, kitchens, bathrooms and halls of the flats of houses 16, 20, 18 and 14.

build_k16.py loads this file (`load_part`) and calls it with its own names (`k`, a namespace of build_k16.py):
- `MATDEF` and `textures(k, T)`: the 8 materials `furn_*` and their 5 textures;
- `house16(k)` after `place_lights()` (house 20 is a linked copy of house 16 and gets the same furniture);
- `house_grid(k, fr, mod, h)` from `build_k18.build` (h = 1) and `build_k14.build` (h = 3), after their `place_lights`.

The furniture is static geometry: the visible parts go to GEO['deco'] (no collision), simple hulls go to GEO['col']
(hidden, they collide and take bullets). It adds no door, pane, lamp, switch, panel or curtain: no number that goes to
the server changes. Each piece stands 0.010 m above the floor and 0.010 m from the wall face (the sofa 0.040, the
wall carpet 0.008), so that no face is coplanar with a face of the building. A piece is placed only where it keeps
each door free (its leaf and its swing), each window with its curtains and sill, each switch, the hanging lamps, the
item point of the server (houses 16 and 20) and a way of 0.6 m from each door of the room to each other door.

Coordinates: each room is in the frame of its house. House 16: the sheet coordinates of the section (Tr of
build_k16.py: x along the section, y = plan depth), z the Blender height. Houses 18 and 14: the sheet / package
coordinates (Frame of build_k18.py / build_k14.py), z the height of the sheet (the frame adds DZ).
A face is (axis, sign, line, lo, hi): axis 0 = the face is on x = line and goes along y from lo to hi; `sign` is its
normal into the room (the convention of `wall_faces` in build_k18.py).
"""
import itertools
import json
import math
import os
import random
import zlib
from collections import Counter, defaultdict
from types import SimpleNamespace

import numpy as np

LIFT = 0.010            # the bottom of a piece above the floor level (the floor finishes are 0.005..0.008 above it)
GAP = 0.010             # a piece and a wall face
S = 512                 # the size of the textures
RASTER = 0.10           # the cells of the way test (`passable`)
BODY = 0.30             # the radius of the player for the way test
EDGE = 0.25             # a free cell is at least this far from the edge of the room
DOOR_WAY = 0.85         # the free depth in front of a door: a player walks 0.5 m past the door plane (radius 0.3)
DOOR_WAY_BATH = 0.60    # … in a bathroom or a toilet (else the toilet or the bath does not fit in the small ones)
MUST = ('bed', 'wardrobe', 'sofa', 'wall_unit', 'kitchen_run', 'fridge', 'bath', 'toilet')
WIN_ROOM, WIN_KITCHEN = 'room', 'kitchen'
HUNG = ('chandelier', 'abazhur')       # lamps that hang into the room (down to 1.90 m)

# name: (texture key or hex colour, uv tile (m), roughness, metallic, normal key, alpha), as MATDEF in build_k16.py
MATDEF = {
    'furn_veneer': ('furn_veneer', (1.0, 1.0), 0.35, 0, None, None),       # walnut veneer: wall units, wardrobes, tables
    'furn_laminate': ('furn_laminate', (1.0, 1.0), 0.45, 0, None, None),   # cream formica: kitchen furniture
    'furn_fabric': ('furn_fabric', (0.5, 0.5), 0.95, 0, None, None),       # 1970s upholstery: sofa, armchairs
    'furn_bedding': ('furn_bedding', (0.8, 0.8), 0.9, 0, None, None),      # plaid bed cover, pillows, books
    'furn_carpet': ('furn_carpet', 'fit', 0.95, 0, None, None),            # the red carpet on the floor of a living room
    'furn_carpet_wall': ('furn_carpet_wall', 'fit', 0.95, 0, None, None),  # the burgundy carpet on the wall of a bedroom
    'furn_enamel': ('#eeede6', None, 0.25, 0, None, None),                 # stove, fridge, bath, basin, toilet
    'furn_metal': ('#a7acaf', None, 0.30, 0.8, None, None),                # handles, legs, sink top, taps
    'furn_dark': ('#15191b', None, 0.08, 0, None, None),                   # glass, screens, mirrors, burners
}


# ----------------------------------------------------------------------------- textures

def _norm(t):
    lo, hi = float(t.min()), float(t.max())
    return (t - lo) / ((hi - lo) or 1.0)


def textures(k, T):
    """The textures of the furniture (512 x 512, tileable apart from the carpet), with the seeds of build_k16.py."""
    u = (np.arange(S) + 0.5) / S
    U, V = np.meshgrid(u, u)
    # walnut veneer: streaks along v, a warped figure, fine pores
    grain = k.fbm(S, S, 2, 5, aniso=(1, 12), seed='furn_veneer:0')
    warp = k.fbm(S, S, 2, 4, seed='furn_veneer:1')
    figure = (0.5 + 0.5 * np.sin(2 * np.pi * (U * 16 + 2.5 * warp))) ** 3
    pores = k.fbm(S, S, 16, 3, aniso=(1, 8), seed='furn_veneer:2')
    t = _norm(0.55 * _norm(grain) + 0.3 * figure + 0.15 * _norm(pores))
    T['furn_veneer'] = k.save_image('furn_veneer', k.colorize(t, k.rgb('#4a2a17'), k.rgb('#7a4a2a')))
    # cream formica with a fine speckle
    base = _norm(k.fbm(S, S, 8, 4, seed='furn_laminate:0'))
    lam = k.colorize(base, k.rgb('#e9e2c8'), k.rgb('#f2ecd8'))
    sp = k.rng_for('furn_laminate').random((S, S))
    lam[sp < 0.012] *= 0.9
    lam[sp > 0.994] *= 0.8
    T['furn_laminate'] = k.save_image('furn_laminate', lam)
    # upholstery: rhombi of two browns (4 across a tile of 0.5 m) on a weave
    fu, fv = (U * 4) % 1, (V * 4) % 1
    dia = np.abs(fu - 0.5) + np.abs(fv - 0.5)
    t = np.where(dia < 0.30, 1.0, np.where(dia < 0.37, 0.05, np.where(dia < 0.44, 0.75, 0.2)))
    t = 0.85 * t + 0.15 * _norm(k.fbm(S, S, 8, 3, seed='furn_fabric:0'))
    ii, jj = np.mgrid[0:S, 0:S]
    weave = ((ii // 2 + jj // 2) % 2) * 0.07
    fab = k.colorize(t, k.rgb('#8a4b22'), k.rgb('#c27a3a')) * (1 - weave)[..., None]
    T['furn_fabric'] = k.save_image('furn_fabric', fab)
    # plaid: red bands on cream, darker where they cross, thin lines
    su = ((U * 6) % 1 < 0.28).astype(float)
    sv = ((V * 6) % 1 < 0.28).astype(float)
    band = 0.55 * su + 0.55 * sv
    thin = (((U * 24) % 1 < 0.12) | ((V * 24) % 1 < 0.12)) & (band == 0)
    t = np.clip(band + 0.3 * thin, 0, 1)
    bed = k.colorize(t, k.rgb('#d9c4a0'), k.rgb('#7b2d26'))
    bed *= (0.94 + 0.06 * _norm(k.fbm(S, S, 32, 2, seed='furn_bedding:0')))[..., None]
    T['furn_bedding'] = k.save_image('furn_bedding', bed)
    # the 2 Soviet carpets: pixel art (carpets.py), each pixel 4 x 4 texels: sharp near the eye, small in the GLB
    for name, art in (('furn_carpet', k.CARPETS.red()), ('furn_carpet_wall', k.CARPETS.burgundy())):
        T[name] = k.save_image(name, np.kron(art, np.ones((4, 4, 1))))


# ----------------------------------------------------------------------------- rooms

class Room:
    """One room to furnish, in the frame of its house. `main` (x0, y0, x1, y1) is the largest rectangle between the
    wall faces; `region` all its rectangles. `openings`: the doors and the open passages (dict kind, axis, line,
    sign, lo, hi, leaf, swings_in, hinge_hi: the hinge at `hi`); `windows`: dict(axis, line, sign, lo, hi, sill, kind).
    `faces`: (axis, sign, line, lo, hi, rectangle) on the walls; `switches`: (x, y, nx, ny) with the normal of the
    switch; `lamps`: (x, y, kind); `items`: the item points of the server; `obstacles`: rectangles."""

    def __init__(self, **kw):
        self.obstacles, self.switches, self.lamps, self.items, self.one_room = [], [], [], [], False
        self.__dict__.update(kw)

    @property
    def area(self):
        x0, y0, x1, y1 = self.main
        return (x1 - x0) * (y1 - y0)


def room_kind(name):
    if name.startswith('Комната'):
        return 'room'
    if name == 'Кухня':
        return 'kitchen'
    if name in ('Санузел', 'Ванная', 'Туалет', 'Душ'):
        return 'bath'
    if name in ('Прихожая', 'Коридор', 'Холл'):
        return 'hall'
    return None


def merge(iv, tol=0.02):
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1] + tol:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [tuple(v) for v in out]


def subtract(iv, cuts):
    out = list(iv)
    for c0, c1 in cuts:
        nxt = []
        for a, b in out:
            if c1 <= a or c0 >= b:
                nxt.append((a, b))
                continue
            if c0 > a:
                nxt.append((a, c0))
            if c1 < b:
                nxt.append((c1, b))
        out = nxt
    return [(a, b) for a, b in out if b - a > 0.05]


def rect_sides(r):
    """(axis, sign into the rectangle, line, lo, hi) of the 4 sides of (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = r
    return [(0, 1, x0, y0, y1), (0, -1, x1, y0, y1), (1, 1, y0, x0, x1), (1, -1, y1, x0, x1)]


def assign_kinds(rooms):
    """'living' for the largest room of a flat, 'bedroom' for the others; a flat with one room gets a wardrobe in it."""
    by_apt = defaultdict(list)
    for r in rooms:
        if r.kind == 'room':
            by_apt[(r.h, r.apt)].append(r)
    for rs in by_apt.values():
        rs.sort(key=lambda r: -r.area)
        for i, r in enumerate(rs):
            r.kind = 'living' if i == 0 else 'bedroom'
            r.one_room = len(rs) == 1


def rooms16(k):
    """The rooms of houses 16 (and 20) on F1..F5: [(Tr, Room)], from the plan data of build_k16.py."""
    out = []
    for sec, (off, sgn, src) in k.SECTIONS.items():
        t = k.Tr(off, sgn)
        for lvl in k.FLOORS:
            d = k.level_data(lvl, sec)
            rooms, _ = k.local_rooms(lvl, d, src)
            groups = defaultdict(list)
            for r in rooms:
                apt = k.world_apt(r['apt'], sec)
                if apt and room_kind(r['name']):
                    groups[(apt, r['name'])].append(r)
            z0 = k.EL[lvl]
            for (apt, name), rs in groups.items():
                raws = [(r['rect'][0], r['rect'][2], r['rect'][1], r['rect'][3]) for r in rs]
                raws.sort(key=lambda q: -(q[2] - q[0]) * (q[3] - q[1]))
                room = Room(h=0, apt=apt, name=name, kind=room_kind(name), z0=z0, lvl=lvl, sec=sec)
                _room16(k, t, d, room, raws)
                # the item points of the server (tools/points.py `k16_items`): the centre of each rectangle of
                # `levels[...].rooms` of a room `Комната…` or `Кухня` of a flat
                if name.startswith('Комната') or name == 'Кухня':
                    room.items = [((q[0] + q[2]) / 2, (q[1] + q[3]) / 2) for q in raws]
                _fixtures16(k, t, room, z0)
                out.append((t, room))
    assign_kinds([r for _, r in out])
    return out


def _side_walls(d, axis, line, lo, hi):
    out = []
    for w in d['walls']:
        x0, y0, x1, y1 = w['box']
        if axis == 0 and abs(x0 - x1) < 0.02 and abs(x0 - line) < 0.02:
            a, b = sorted((y0, y1))
        elif axis == 1 and abs(y0 - y1) < 0.02 and abs(y0 - line) < 0.02:
            a, b = sorted((x0, x1))
        else:
            continue
        if min(b, hi) - max(a, lo) > 0.05:
            out.append((a, b, w['t']))
    return out


def _side_openings(d, axis, line, lo, hi):
    out = []
    for o in d['openings']:
        x0, y0, x1, y1 = o['box']
        if axis == 0 and abs(x0 - line) < 0.02 and abs(x1 - line) < 0.02:
            a, b = sorted((y0, y1))
        elif axis == 1 and abs(y0 - line) < 0.02 and abs(y1 - line) < 0.02:
            a, b = sorted((x0, x1))
        else:
            continue
        if min(b, hi) - max(a, lo) > 0.05:
            out.append((o, a, b))
    return out


def _edge_line(k, axis, line):
    return abs(line) < 0.02 or abs(line - (16.0 if axis == 0 else k.DEPTH)) < 0.02


def _inset(k, d, side):
    axis, sign, line, lo, hi = side
    walls = _side_walls(d, axis, line, lo, hi)
    if walls:
        return max(t for _, _, t in walls) / 2
    return 0.15 if _edge_line(k, axis, line) else 0.0     # the party wall of the next sheet; an open side


def _inset_rect(k, d, raw):
    ins = [_inset(k, d, s) for s in rect_sides(raw)]
    x0, y0, x1, y1 = raw
    return (x0 + ins[0], y0 + ins[2], x1 - ins[1], y1 - ins[3]), ins


def _room16(k, t, d, room, raws):
    main, ins = _inset_rect(k, d, raws[0])
    room.main = main
    room.region = [main] + [_inset_rect(k, d, q)[0] for q in raws[1:]]
    win_kind = WIN_KITCHEN if room.kind == 'kitchen' else WIN_ROOM
    room.openings, room.windows, room.faces, seen = [], [], [], set()
    for raw in raws:
        _, rins = _inset_rect(k, d, raw)
        for (axis, sign, line, lo, hi), inset in zip(rect_sides(raw), rins):
            face = line + sign * inset
            for o, a, b in _side_openings(d, axis, line, lo, hi):
                key = tuple(round(v, 3) for v in o['box'])
                if key in seen:
                    continue
                seen.add(key)
                if o['kind'] == 'window':
                    room.windows.append(dict(axis=axis, line=face, sign=sign, lo=a, hi=b, sill=k.WIN_SILL, kind=win_kind))
                    continue
                sv = (sign, 0) if axis == 0 else (0, sign)
                swing = o.get('swing')
                swings_in = True if not swing else swing[0] * sv[0] + swing[1] * sv[1] > 0
                kind = 'balcony' if o['kind'] == 'ext_door' else o['kind']
                room.openings.append(dict(kind=kind, axis=axis, line=face, sign=sign, lo=a, hi=b, leaf=b - a - 0.06, swings_in=swings_in,
                                          hinge_hi=bool(o.get('hinge_end')) and kind != 'balcony'))
    # the faces of each rectangle: the walls on its sides (and the wall under the windows), not the doors. A face
    # is (axis, sign, line, lo, hi, rectangle between the wall faces): a piece on it stays in that rectangle.
    for raw in raws:
        rect, rins = _inset_rect(k, d, raw)
        for (axis, sign, line, lo, hi), inset in zip(rect_sides(raw), rins):
            if inset <= 0:
                continue
            lo2, hi2 = (rect[1], rect[3]) if axis == 0 else (rect[0], rect[2])
            walls = _side_walls(d, axis, line, lo, hi)
            iv = [(max(a, lo2), min(b, hi2)) for a, b, _ in walls] if walls else [(lo2, hi2)]
            ops = _side_openings(d, axis, line, lo, hi)
            iv += [(max(a, lo2), min(b, hi2)) for o, a, b in ops if o['kind'] == 'window']
            iv = subtract(merge([q for q in iv if q[1] > q[0]]), [(a - 0.01, b + 0.01) for o, a, b in ops if o['kind'] != 'window'])
            room.faces += [(axis, sign, line + sign * inset, a, b, rect) for a, b in iv]
    # shafts and wall stubs inside the room
    x0, y0, x1, y1 = main
    inner = (x0 + 0.02, y0 + 0.02, x1 - 0.02, y1 - 0.02)
    for sx0, sy0, sx1, sy1 in d['shafts']:
        q = (min(sx0, sx1), min(sy0, sy1), max(sx0, sx1), max(sy0, sy1))
        if _overlap(q, inner):
            room.obstacles.append(q)
    for w in d['walls']:
        bx0, by0, bx1, by1 = w['box']
        e = w['t'] / 2 + 0.01
        q = (min(bx0, bx1) - e, min(by0, by1) - e, max(bx0, bx1) + e, max(by0, by1) + e)
        if _overlap(q, inner):
            room.obstacles.append(q)


def _near(room, x, y, pad):
    return any(q[0] - pad <= x <= q[2] + pad and q[1] - pad <= y <= q[3] + pad for q in room.region)


def _fixtures16(k, t, room, z0):
    for s in k.SWITCHES:
        if 'h' in s or not z0 <= s['p'][1] < z0 + k.FH:
            continue
        x, y = t.inv(s['p'][0]), s['p'][2]
        if _near(room, x, y, 0.3):
            room.switches.append((x, y, t.sign * math.sin(s['r']), math.cos(s['r'])))
    for l in k.LAMPS:
        if 'h' in l or not z0 <= l['p'][1] < z0 + k.FH:
            continue
        x, y = t.inv(l['p'][0]), l['p'][2]
        if _near(room, x, y, 0.1):
            room.lamps.append((x, y, l['k']))


def rooms_grid(k, mod, h):
    """The rooms of a house on a cell grid (house 18: h = 1, house 14: h = 3): [(None, Room)], from mod.STATE."""
    K = k.K18
    out = []
    for lvl, (L, names) in mod.STATE['plan'].items():
        if lvl == 'B1':
            continue
        faces = K.wall_faces(k, L)
        for r, info in names.items():
            if not info.get('apt') or not room_kind(info['name']):
                continue
            rects = L.region_rects(r)
            room = Room(h=h, apt=info['apt'], name=info['name'], kind=room_kind(info['name']), z0=L.zb, lvl=lvl,
                        main=rects[0], region=rects)
            _room_grid(room, r, L, faces[r])
            zg0, zg1 = L.zb + mod.DZ - 0.05, L.zt + mod.DZ + 0.05
            for s in k.SWITCHES:
                if s.get('h') == h and zg0 <= s['p'][1] <= zg1:
                    x, y = s['p'][2] - mod.BZ, s['p'][0] - mod.AX
                    if _near(room, x, y, 0.3):
                        room.switches.append((x, y, math.cos(s['r']), math.sin(s['r'])))
            for l in k.LAMPS:
                if l.get('h') == h and zg0 <= l['p'][1] <= zg1:
                    x, y = l['p'][2] - mod.BZ, l['p'][0] - mod.AX
                    if _near(room, x, y, 0.1):
                        room.lamps.append((x, y, l['k']))
            out.append((None, room))
    assign_kinds([r for _, r in out])
    return out


def _room_grid(room, r, L, faces):
    win_kind = WIN_KITCHEN if room.kind == 'kitchen' else WIN_ROOM
    room.openings, room.windows = [], []
    raw = [(f, 0.005) for f in faces]
    for h in L.holes:
        if r not in h['sides'] or h['kind'] not in ('door', 'apt_door', 'balcony', 'open', 'window'):
            continue
        i = h['sides'].index(r)
        hx0, hy0, hx1, hy1 = h['rect']
        sign = 1 if i == 1 else -1
        if h['along_x']:
            axis, line, lo, hi = 1, (hy1 if i == 1 else hy0), hx0, hx1
        else:
            axis, line, lo, hi = 0, (hx1 if i == 1 else hx0), hy0, hy1
        if h['kind'] == 'window':
            raw.append(((axis, sign, line, lo, hi), 0.02))
            room.windows.append(dict(axis=axis, line=line, sign=sign, lo=lo, hi=hi, sill=h['z0'] - L.zb, kind=win_kind))
        else:
            # the game opens a leaf that is not fixed away from the player: it can swing into the room
            room.openings.append(dict(kind=h['kind'], axis=axis, line=line, sign=sign, lo=lo, hi=hi,
                                      leaf=hi - lo - 0.06 if h['kind'] != 'open' else 0.0, swings_in=h['kind'] != 'open',
                                      hinge_hi=bool(h.get('hinge_end'))))
    # the faces on the edges of each rectangle of the room (see _room16); a window is on the line of the wall face
    by_line = defaultdict(list)
    for q in room.region:
        for (axis, sign, line, lo, hi), tol in raw:
            edge = (q[0] if sign > 0 else q[2]) if axis == 0 else (q[1] if sign > 0 else q[3])
            span = (q[1], q[3]) if axis == 0 else (q[0], q[2])
            a, b = max(lo, span[0]), min(hi, span[1])
            if abs(line - edge) < tol and b > a:
                by_line[(axis, sign, edge, q)].append((a, b))
    for w in room.windows:
        for q in room.region:
            edge = (q[0] if w['sign'] > 0 else q[2]) if w['axis'] == 0 else (q[1] if w['sign'] > 0 else q[3])
            if abs(w['line'] - edge) < 0.02:
                w['line'] = edge
    room.faces = [(axis, sign, line, a, b, q) for (axis, sign, line, q), iv in by_line.items() for a, b in merge(iv, 0.005) if b - a > 0.05]


# ----------------------------------------------------------------------------- placement frame and geometry

def face_key(fr, nx, ny):
    """The world box face key ('+x', '-y', …) of the local horizontal direction (nx, ny) of the frame."""
    v = fr.V((nx, ny, 0))
    i = 0 if abs(v[0]) > 0.5 else 1
    return ('+' if v[i] > 0 else '-') + 'xy'[i]


class Place:
    """The placement frame P of a piece: on face `face`, from a0 along it, `off` from it. A piece point (a, d, z):
    a along the face from a0, d from the face plus `off` into the room, z above the floor plus LIFT."""

    def __init__(self, room, face, a0, w, dep, off, var=None):
        self.room, self.face, self.a0, self.w, self.dep, self.off, self.var = room, face, a0, w, dep, off, var
        self.axis, self.sign, self.line = face[0], face[1], face[2]

    def xy(self, a, d):
        n, u = self.line + self.sign * (self.off + d), self.a0 + a
        return (n, u) if self.axis == 0 else (u, n)

    def rect(self, a0, a1, d0, d1):
        (xa, ya), (xb, yb) = self.xy(a0, d0), self.xy(a1, d1)
        return (min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb))

    @property
    def normal(self):
        return (self.sign, 0) if self.axis == 0 else (0, self.sign)

    def centre(self):
        return self.xy(self.w / 2, self.dep / 2)


class Out:
    """Where a piece is built: the frame `fr`, the tools `k`, GEO['deco'] and GEO['col']; counts the boxes."""

    def __init__(self, k, fr, gd, gc):
        self.k, self.fr, self.gd, self.gc, self.cols = k, fr, gd, gc, 0

    def keys(self, P, skip):
        n, a = P.normal, ((0, 1) if P.axis == 0 else (1, 0))
        m = {'back': (-n[0], -n[1]), 'front': n, 'lo': (-a[0], -a[1]), 'hi': a}
        return tuple(s if s in ('+z', '-z') else face_key(self.fr, *m[s]) for s in skip)

    def box(self, P, a0, a1, d0, d1, z0, z1, mat, skip=('back', '-z'), g=None):
        x0, y0, x1, y1 = P.rect(a0, a1, d0, d1)
        zb = P.room.z0 + LIFT
        self.fr.box(g or self.gd, x0, x1, y0, y1, zb + z0, zb + z1, mat, skip=self.keys(P, skip))

    def col(self, P, a0, a1, d0, d1, z0, z1, mat):
        skip = (('-z',) if z0 <= 1e-6 else ()) + (('back',) if d0 <= 1e-6 else ())
        self.box(P, a0, a1, d0, d1, z0, z1, mat, skip, self.gc)
        self.cols += 1

    def world(self, P, a, d, z):
        x, y = P.xy(a, d)
        return self.fr.P(x, y, P.room.z0 + LIFT + z)

    def cylinder(self, P, a, d, z0, z1, r, mat, n=8):
        X, Y, Z0 = self.world(P, a, d, z0)
        self.k.cylinder(self.gd, X, Y, Z0, Z0 + (z1 - z0), r, mat, n)

    def knob(self, P, ac, zc, d0, d1, r, mat, n=6):
        """A prism of n sides along the normal of the face (a knob on a front)."""
        ring = [(ac + r * math.cos(2 * math.pi * i / n), zc + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        mid = self.world(P, ac, (d0 + d1) / 2, zc)
        for i in range(n):
            (a0, z0), (a1, z1) = ring[i], ring[(i + 1) % n]
            q = [self.world(P, a0, d0, z0), self.world(P, a1, d0, z1), self.world(P, a1, d1, z1), self.world(P, a0, d1, z0)]
            c = [sum(p[j] for p in q) / 4 - mid[j] for j in range(3)]
            self.gd.poly(q, mat, c)
        cap = [self.world(P, a, d1, z) for a, z in ring]
        f = self.world(P, ac, d1 + 1.0, zc)
        e = self.world(P, ac, d1, zc)
        self.gd.poly(cap, mat, tuple(f[j] - e[j] for j in range(3)))

    def floor_quad(self, room, rect, z, mat):
        x0, y0, x1, y1 = rect
        zz = room.z0 + z
        self.fr.poly(self.gd, [(x0, y0, zz), (x1, y0, zz), (x1, y1, zz), (x0, y1, zz)], mat, (0, 0, 1))


# ----------------------------------------------------------------------------- the pieces (builders)
# Each builder draws the visible parts in piece coordinates: a along the face 0..P.w, d into the room 0..P.dep,
# z above the floor (+ LIFT). The collision boxes come from the catalogue (`cols`) and are drawn by `furnish`.

def _doors2(o, P, a0, a1, d, z0, z1, mat, hz, handle=True):
    """Two doors 0.008 proud of a carcass front at d, with handles at the meeting edge."""
    m = (a0 + a1) / 2
    for b0, b1, h in ((a0 + 0.004, m - 0.002, m - 0.03), (m + 0.002, a1 - 0.004, m + 0.018)):
        o.box(P, b0, b1, d, d + 0.008, z0, z1, mat)
        if handle:
            o.box(P, h, h + 0.012, d + 0.008, d + 0.02, hz - 0.05, hz + 0.05, 'furn_metal')


def _door1(o, P, a0, a1, d, z0, z1, mat, hz):
    o.box(P, a0 + 0.004, a1 - 0.004, d, d + 0.008, z0, z1, mat)
    m = (a0 + a1) / 2
    o.box(P, m - 0.05, m + 0.05, d + 0.008, d + 0.02, hz - 0.006, hz + 0.006, 'furn_metal')


def _tv(o, P, a, d, z, w=0.56, dep=0.40, h=0.45):
    """A tube TV with its front at d + dep: veneer body, dark screen, two knobs."""
    o.box(P, a - w / 2, a + w / 2, d, d + dep, z, z + h, 'furn_veneer', skip=('back',))
    o.box(P, a - w / 2 + 0.04, a + w / 2 - 0.12, d + dep, d + dep + 0.006, z + 0.06, z + h - 0.06, 'furn_dark')
    for kz in (z + h * 0.62, z + h * 0.38):
        o.knob(P, a + w / 2 - 0.06, kz, d + dep, d + dep + 0.015, 0.014, 'furn_dark')


def build_wall_unit(k, fr, P, o):
    """Стенка: modules of 0.80 m with gaps of 0.02 m, each a wardrobe, a sideboard, a TV niche or shelves."""
    D, H = 0.45, 2.00
    for i, kind in enumerate(P.var):
        a0 = i * 0.82
        a1 = a0 + 0.80
        o.box(P, a0 + 0.02, a1 - 0.02, 0, D - 0.03, 0, 0.06, 'furn_veneer', skip=('back', '-z', '+z'))
        if kind in ('wardrobe', 'sideboard'):
            o.box(P, a0, a1, 0, D, 0.06, H, 'furn_veneer')
            if kind == 'wardrobe':
                _doors2(o, P, a0, a1, D, 0.08, H - 0.02, 'furn_veneer', 1.05)
            else:
                _doors2(o, P, a0, a1, D, 0.08, 0.83, 'furn_veneer', 0.72)
                o.box(P, a0 + 0.02, a1 - 0.02, D, D + 0.006, 0.87, 1.73, 'furn_dark')
                _door1(o, P, a0, a1, D, 1.77, H - 0.02, 'furn_veneer', 1.81)
            continue
        lo_top = 0.60 if kind == 'tv' else 0.85
        hi_bot = 1.40 if kind == 'tv' else H - 0.03
        o.box(P, a0, a1, 0, D, 0.06, lo_top, 'furn_veneer')
        o.box(P, a0, a1, 0, D, hi_bot, H, 'furn_veneer', skip=('back',))
        for s0 in (a0, a1 - 0.02):
            o.box(P, s0, s0 + 0.02, 0, D, lo_top, hi_bot, 'furn_veneer', skip=('back', '-z', '+z'))
        o.box(P, a0 + 0.02, a1 - 0.02, 0, 0.02, lo_top, hi_bot, 'furn_veneer', skip=('back', '-z', '+z', 'lo', 'hi'))
        _doors2(o, P, a0, a1, D, 0.08, lo_top - 0.02, 'furn_veneer', lo_top - 0.12)
        if kind == 'tv':
            _doors2(o, P, a0, a1, D, 1.42, H - 0.02, 'furn_veneer', 1.50)
            _tv(o, P, (a0 + a1) / 2, 0.03, lo_top, 0.56, 0.40, 0.45)
        else:
            for z in (1.22, 1.59):
                o.box(P, a0 + 0.02, a1 - 0.02, 0.02, D - 0.02, z, z + 0.02, 'furn_veneer', skip=('back', 'lo', 'hi'))
            rnd = random.Random(zlib.crc32(f'{P.room.apt}:{P.room.name}:{i}'.encode()))
            for z in (0.85, 1.24, 1.61):
                b0 = a0 + 0.04 + rnd.random() * 0.2
                o.box(P, b0, b0 + 0.18 + rnd.random() * 0.25, 0.08, 0.30, z, z + 0.20 + rnd.random() * 0.06,
                      rnd.choice(('furn_bedding', 'furn_fabric', 'furn_veneer')))


def build_sofa(k, fr, P, o):
    """Диван-книжка: base, seat cushion, back cushion, two arms, four legs."""
    w, D = P.w, P.dep
    o.box(P, 0.12, w - 0.12, 0, D, 0.06, 0.30, 'furn_fabric', skip=('back', '-z', 'lo', 'hi'))
    o.box(P, 0.12, w - 0.12, 0.22, D, 0.30, 0.42, 'furn_fabric', skip=('back', '-z', 'lo', 'hi'))
    o.box(P, 0.12, w - 0.12, 0, 0.22, 0.30, 0.85, 'furn_fabric', skip=('back', '-z', 'lo', 'hi'))
    for a0 in (0, w - 0.12):
        o.box(P, a0, a0 + 0.12, 0, D, 0.06, 0.60, 'furn_fabric')
    for a0 in (0.02, w - 0.06):
        for d0 in (0.03, D - 0.07):
            o.box(P, a0, a0 + 0.04, d0, d0 + 0.04, 0, 0.06, 'furn_veneer', skip=('-z', '+z'))


def build_armchair(k, fr, P, o):
    w, D = P.w, P.dep
    o.box(P, 0.10, w - 0.10, 0, D, 0.06, 0.28, 'furn_fabric', skip=('back', '-z', 'lo', 'hi'))
    o.box(P, 0.10, w - 0.10, 0.20, D, 0.28, 0.40, 'furn_fabric', skip=('back', '-z', 'lo', 'hi'))
    o.box(P, 0.10, w - 0.10, 0, 0.20, 0.28, 0.82, 'furn_fabric', skip=('-z', 'lo', 'hi'))
    for a0 in (0, w - 0.10):
        o.box(P, a0, a0 + 0.10, 0, D, 0.06, 0.58, 'furn_fabric', skip=('-z',))
    for a0 in (0.02, w - 0.06):
        for d0 in (0.03, D - 0.07):
            o.box(P, a0, a0 + 0.04, d0, d0 + 0.04, 0, 0.06, 'furn_veneer', skip=('-z', '+z'))


def build_wall_carpet(k, fr, P, o):
    o.box(P, 0, P.w, 0, P.dep, *P.var, 'furn_carpet_wall', skip=('back',))


def build_coffee_table(k, fr, P, o):
    w, D = P.w, P.dep
    o.box(P, 0, w, 0, D, 0.47, 0.50, 'furn_veneer', skip=())
    o.box(P, 0.06, w - 0.06, 0.06, D - 0.06, 0.12, 0.14, 'furn_veneer', skip=('-z',))
    for a0 in (0.02, w - 0.06):
        for d0 in (0.02, D - 0.06):
            o.box(P, a0, a0 + 0.04, d0, d0 + 0.04, 0, 0.47, 'furn_veneer', skip=('-z', '+z'))


def build_tv_stand(k, fr, P, o):
    o.box(P, 0, 0.80, 0, 0.45, 0, 0.55, 'furn_veneer')
    _doors2(o, P, 0, 0.80, 0.45, 0.04, 0.50, 'furn_veneer', 0.42)
    o.box(P, 0.09, 0.71, 0, 0.45, 0.55, 1.03, 'furn_veneer', skip=('-z',))
    o.box(P, 0.13, 0.57, 0.45, 0.456, 0.61, 0.97, 'furn_dark')
    for kz in (0.86, 0.72):
        o.knob(P, 0.64, kz, 0.45, 0.465, 0.014, 'furn_dark')


def build_rug(k, fr, room, rect, o):
    x0, y0, x1, y1 = rect
    zz = room.z0 + LIFT + 0.004
    uv = [(0, 0), (1, 0), (1, 1), (0, 1)] if x1 - x0 >= y1 - y0 else [(0, 0), (0, 1), (1, 1), (1, 0)]     # u along the long side
    fr.poly(o.gd, [(x0, y0, zz), (x1, y0, zz), (x1, y1, zz), (x0, y1, zz)], 'furn_carpet', (0, 0, 1), uv)


def build_bed(k, fr, P, o):
    """Кровать: frame, head- and footboard, mattress with its cover, pillows at the head (the wall)."""
    w, L = P.w, P.dep
    o.box(P, 0, w, 0.04, L - 0.04, 0, 0.30, 'furn_veneer', skip=('-z', 'back', 'front'))
    o.box(P, 0, w, 0, 0.04, 0, 1.00, 'furn_veneer')
    o.box(P, 0, w, L - 0.04, L, 0, 0.60, 'furn_veneer', skip=('-z',))
    o.box(P, 0.03, w - 0.03, 0.04, L - 0.04, 0.30, 0.50, 'furn_bedding', skip=('-z', 'back', 'front'))
    pil = [(0.12, 0.72), (w - 0.72, w - 0.12)] if w > 1.2 else [((w - 0.6) / 2, (w + 0.6) / 2)]
    for a0, a1 in pil:
        o.box(P, a0, a1, 0.10, 0.45, 0.50, 0.62, 'furn_bedding', skip=('-z',))


def build_wardrobe(k, fr, P, o):
    w, D = P.w, P.dep - 0.008
    o.box(P, 0, w, 0, D, 0.06, 2.00, 'furn_veneer')
    o.box(P, 0.02, w - 0.02, 0, D - 0.03, 0, 0.06, 'furn_veneer', skip=('back', '-z', '+z'))
    _doors2(o, P, 0, w, D, 0.08, 1.98, 'furn_veneer', 1.05)


def build_nightstand(k, fr, P, o):
    o.box(P, 0, 0.45, 0, 0.40, 0, 0.55, 'furn_veneer')
    _door1(o, P, 0, 0.45, 0.40, 0.04, 0.50, 'furn_veneer', 0.44)


def build_dresser(k, fr, P, o):
    o.box(P, 0, 1.00, 0, 0.45, 0, 0.75, 'furn_veneer')
    for z0, z1, hz in ((0.04, 0.27, 0.20), (0.28, 0.51, 0.44), (0.52, 0.71, 0.66)):
        _door1(o, P, 0, 1.00, 0.45, z0, z1, 'furn_veneer', hz)
    o.box(P, 0.15, 0.85, 0.02, 0.04, 0.75, 1.75, 'furn_dark', skip=('-z',))


def build_desk(k, fr, P, o):
    """Письменный стол with a pedestal of drawers on its high end, and a chair half under the top."""
    w = 1.20
    o.box(P, 0, w, 0, 0.60, 0.72, 0.75, 'furn_veneer', skip=())
    o.box(P, w - 0.40, w, 0, 0.60, 0, 0.72, 'furn_veneer', skip=('back', '-z', '+z'))
    for z0, z1, hz in ((0.04, 0.34, 0.26), (0.36, 0.52, 0.46), (0.54, 0.70, 0.64)):
        _door1(o, P, w - 0.40, w, 0.60, z0, z1, 'furn_veneer', hz)
    for d0 in (0.02, 0.54):
        o.box(P, 0.02, 0.06, d0, d0 + 0.04, 0, 0.72, 'furn_veneer', skip=('-z', '+z'))
    c = (w - 0.40) / 2
    o.box(P, c - 0.21, c + 0.21, 0.39, 0.81, 0.42, 0.45, 'furn_veneer', skip=())
    o.box(P, c - 0.20, c + 0.20, 0.77, 0.81, 0.45, 0.90, 'furn_veneer', skip=('-z',))
    for a in (c - 0.19, c + 0.17):
        for d0 in (0.41, 0.77):
            o.box(P, a, a + 0.02, d0, d0 + 0.02, 0, 0.42, 'furn_metal', skip=('-z', '+z'))


KITCHEN = {'stove': (0.50, 0.55), 'table': (0.60, 0.60), 'sink': (0.60, 0.60)}


def run_parts(var):
    a, out = 0.0, []
    for name in var:
        w, D = KITCHEN[name]
        out.append((name, a, a + w, D))
        a += w + 0.01
    return out


def build_kitchen_run(k, fr, P, o):
    """Плита, стол-тумба, мойка side by side (P.var: the order along the face)."""
    for name, a0, a1, D in run_parts(P.var):
        if name == 'stove':
            o.box(P, a0, a1, 0, D, 0, 0.85, 'furn_enamel')
            for ab in (0.13, 0.37):
                for db in (0.15, 0.40):
                    o.box(P, a0 + ab - 0.05, a0 + ab + 0.05, db - 0.05, db + 0.05, 0.85, 0.862, 'furn_dark', skip=('-z',))
            o.box(P, a0 + 0.10, a0 + 0.40, D, D + 0.006, 0.25, 0.45, 'furn_dark')
            for i in range(4):
                o.knob(P, a0 + 0.08 + i * 0.113, 0.74, D, D + 0.018, 0.018, 'furn_dark')
        elif name == 'table':
            o.box(P, a0, a1, 0, D, 0, 0.85, 'furn_laminate')
            _doors2(o, P, a0, a1, D, 0.06, 0.80, 'furn_laminate', 0.70)
        else:
            o.box(P, a0, a1, 0, D, 0, 0.82, 'furn_laminate', skip=('back', '-z', '+z'))
            _doors2(o, P, a0, a1, D, 0.06, 0.78, 'furn_laminate', 0.68)
            ha0, ha1, hd0, hd1 = a0 + 0.10, a1 - 0.10, 0.125, 0.475
            for b in ((a0, a1, 0, hd0), (a0, a1, hd1, D), (a0, ha0, hd0, hd1), (ha1, a1, hd0, hd1)):
                o.box(P, b[0], b[1], b[2], b[3], 0.82, 0.85, 'furn_metal', skip=('-z',) + (('back',) if b[2] <= 0 else ()))
            o.box(P, ha0, ha1, hd0, hd1, 0.70, 0.82, 'furn_metal', skip=('+z',))
            m = (a0 + a1) / 2
            o.box(P, m - 0.01, m + 0.01, 0.04, 0.06, 0.85, 1.10, 'furn_metal', skip=('-z',))
            o.box(P, m - 0.01, m + 0.01, 0.06, 0.22, 1.08, 1.10, 'furn_metal', skip=('back',))


def build_wall_cabinet(k, fr, P, o):
    o.box(P, 0, P.w, 0, 0.30, 1.45, 2.15, 'furn_laminate', skip=('back',))
    _doors2(o, P, 0, P.w, 0.30, 1.47, 2.13, 'furn_laminate', 1.55)


def build_fridge(k, fr, P, o):
    """Холодильник ЗИЛ: rounded enamel body (a box here), its door and the long chrome handle."""
    o.box(P, 0, 0.60, 0, 0.612, 0, 1.45, 'furn_enamel')
    o.box(P, 0.01, 0.59, 0.612, 0.62, 0.06, 1.43, 'furn_enamel', skip=('back',))
    o.box(P, 0.51, 0.54, 0.62, 0.645, 0.95, 1.25, 'furn_metal')


def build_dining(k, fr, P, o):
    """Обеденный стол with 2 or 3 stools (P.var), half under the top."""
    w = 0.90
    o.box(P, 0, w, 0, 0.60, 0.72, 0.75, 'furn_laminate', skip=())
    for a0 in (0.03, w - 0.06):
        for d0 in (0.03, 0.54):
            o.box(P, a0, a0 + 0.03, d0, d0 + 0.03, 0, 0.72, 'furn_metal', skip=('-z', '+z'))
    seats = [(0.08, 0.44), (0.50, 0.44)] + ([(w - 0.16, 0.14)] if P.var == 3 else [])
    for a0, d0 in seats:
        o.box(P, a0, a0 + 0.32, d0, d0 + 0.32, 0.42, 0.45, 'furn_laminate', skip=())
        for da in (0.02, 0.27):
            for dd in (0.02, 0.27):
                o.box(P, a0 + da, a0 + da + 0.03, d0 + dd, d0 + dd + 0.03, 0, 0.42, 'furn_veneer', skip=('-z', '+z'))


def build_bath(k, fr, P, o):
    """Ванна: a hollow tub, walls of 0.05 m, the floor at 0.15 m."""
    L, D = P.w, P.dep
    o.box(P, 0, L, 0, 0.05, 0, 0.58, 'furn_enamel')
    o.box(P, 0, L, D - 0.05, D, 0, 0.58, 'furn_enamel', skip=('-z',))
    for a0 in (0, L - 0.05):
        o.box(P, a0, a0 + 0.05, 0.05, D - 0.05, 0, 0.58, 'furn_enamel', skip=('-z', 'back', 'front'))
    o.box(P, 0.05, L - 0.05, 0.05, D - 0.05, 0, 0.15, 'furn_enamel', skip=('-z', 'back', 'front', 'lo', 'hi'))
    o.box(P, L - 0.20, L - 0.18, 0.05, 0.14, 0.42, 0.44, 'furn_metal', skip=('back',))


def build_tray(k, fr, P, o):
    o.box(P, 0, P.w, 0, P.dep, 0, 0.15, 'furn_enamel')
    o.box(P, P.w / 2 - 0.04, P.w / 2 + 0.04, P.dep / 2 - 0.04, P.dep / 2 + 0.04, 0.15, 0.156, 'furn_metal', skip=('-z',))      # 6 mm proud: no z-fighting
    o.box(P, 0.05, 0.07, 0, 0.02, 1.20, 2.00, 'furn_metal', skip=('back',))
    o.box(P, 0.05, 0.07, 0.02, 0.20, 1.98, 2.00, 'furn_metal', skip=('back',))


def build_basin(k, fr, P, o):
    """Раковина on a pedestal, with a tap and a mirror above it."""
    w = P.w
    o.box(P, 0, w, 0, P.dep, 0.65, 0.82, 'furn_enamel', skip=('back',))
    o.cylinder(P, w / 2, 0.16, 0, 0.65, 0.08, 'furn_enamel', 8)
    o.box(P, w / 2 - 0.01, w / 2 + 0.01, 0.04, 0.06, 0.82, 0.95, 'furn_metal', skip=('-z',))
    o.box(P, w / 2 - 0.01, w / 2 + 0.01, 0.06, 0.14, 0.93, 0.95, 'furn_metal', skip=('back',))
    o.box(P, w / 2 - 0.225, w / 2 + 0.225, 0, 0.01, 1.10, 1.70, 'furn_dark', skip=('back',))


def build_toilet(k, fr, P, o):
    """Унитаз-компакт: the cistern at the wall, the pipe, the pedestal, the bowl with its seat."""
    w, D, m = P.w, P.dep, P.w / 2
    o.box(P, 0, w, 0, 0.18, 0.40, 0.78, 'furn_enamel', skip=('back',))
    o.box(P, m - 0.04, m + 0.04, 0.05, 0.18, 0, 0.40, 'furn_enamel', skip=('back', '-z', '+z', 'front'))
    o.box(P, m - 0.10, m + 0.10, 0.18, D - 0.10, 0, 0.30, 'furn_enamel', skip=('-z',))
    o.box(P, 0.03, w - 0.03, 0.18, D, 0.30, 0.40, 'furn_enamel', skip=('back',))
    o.box(P, m - 0.02, m + 0.02, 0.06, 0.12, 0.78, 0.80, 'furn_metal', skip=('-z',))


def build_coat_rack(k, fr, P, o):
    """Вешалка with 4 hooks and a hat shelf, and a shoe stand under it."""
    o.box(P, 0, 0.80, 0, 0.02, 1.55, 1.80, 'furn_veneer', skip=('back',))
    for i in range(4):
        a = 0.12 + i * 0.187
        o.box(P, a, a + 0.02, 0.02, 0.08, 1.62, 1.64, 'furn_metal', skip=('back',))
    o.box(P, 0, 0.80, 0, 0.25, 1.85, 1.87, 'furn_veneer', skip=('back',))
    o.box(P, 0.10, 0.70, 0, 0.30, 0, 0.45, 'furn_veneer')
    o.box(P, 0.12, 0.68, 0.30, 0.305, 0.05, 0.40, 'furn_veneer', skip=('back',))


# ----------------------------------------------------------------------------- the catalogue
# options(room, ctx): [(w, dep, var)] in the order of priority (fallback sizes); ext(P), cols(P): boxes
# (a0, a1, d0, d1, z0, z1) of the whole piece and of its collision; colmat; front: the clear depth in front of it;
# offs: distances from the face; tags: the zones that the piece obeys; cost(room, P, ctx) (smaller is better);
# face_ok(room, face, ctx).

ALL_TAGS = frozenset(('door', 'window', 'switch', 'lamp', 'item', 'obst', 'front'))
WALL_TAGS = frozenset(('door', 'window', 'switch', 'lamp', 'obst'))


def _whole(h):
    return lambda P: [(0, P.w, 0, P.dep, 0, h)]


def _face_len(f):
    return f[4] - f[3]


def _corner(P):
    return min(P.a0 - P.face[3], P.face[4] - (P.a0 + P.w))


def _dist(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def _targets(room):
    return [t for t, _ in room.door_points]


def _nearest_door(room, p):
    ts = _targets(room)
    return min(ts, key=lambda t: _dist(t, p)) if ts else None


def _windows_on(room, f):
    return [w for w in room.windows if w['axis'] == f[0] and w['sign'] == f[1] and abs(w['line'] - f[2]) < 0.03]


def _opposite(P, Q):
    return P.axis == Q.axis and P.sign == -Q.sign


def _wall_unit_options(room, ctx):
    out = []
    for n in (4, 3, 2):
        kinds = [room.rnd.choice(('wardrobe', 'wardrobe', 'shelves')) for _ in range(n)]
        if n >= 3 and room.rnd.random() < 0.75:
            kinds[n // 2] = 'tv'
        if n >= 2:
            kinds[0 if kinds[0] != 'tv' else 1] = 'sideboard'
        out.append((n * 0.80 + (n - 1) * 0.02, 0.47, kinds))
    return out


def _sofa_cost(room, P, ctx):
    wu = ctx.get('wall_unit')
    if wu and _opposite(P, wu):
        return abs(P.a0 + P.w / 2 - (wu.a0 + wu.w / 2)) * 0.3
    return 2.0 - 0.1 * _face_len(P.face) + 0.2 * abs(P.a0 + P.w / 2 - (P.face[3] + P.face[4]) / 2)


def _chair_cost(room, P, ctx):
    c = P.centre()
    first = ctx.get('armchair')
    if first:
        return abs(_dist(c, first.centre()) - 1.2)
    sofa = ctx.get('sofa')
    return abs(_dist(c, sofa.centre()) - 1.6) * 0.5 if sofa else 0.0


def _tv_cost(room, P, ctx):
    sofa = ctx.get('sofa')
    return _corner(P) + (0.0 if sofa and _opposite(P, sofa) else 0.5)


def _bed_options(room, ctx):
    x0, y0, x1, y1 = room.main
    single = min(x1 - x0, y1 - y0) < 2.7 or room.area < 10.0
    return ([] if single else [(1.60, 2.05, 'double')]) + [(0.90, 2.00, 'single')]


def _bed_cost(room, P, ctx):
    t = _nearest_door(room, P.centre())
    return -_dist(P.centre(), t) if t else 0.0


def _bed_side(P, room):
    """The long side of the bed nearer to the door: -1 (a < 0) or +1 (a > w)."""
    t = _nearest_door(room, P.centre())
    if not t:
        return 1
    return -1 if _dist(P.xy(0, P.dep / 2), t) < _dist(P.xy(P.w, P.dep / 2), t) else 1


def _bed_front(P, cut=0.0):
    s = _bed_side(P, P.room)
    return [(-0.40 + cut, 0.0, 0.45, P.dep)] if s < 0 else [(P.w, P.w + 0.40 - cut, 0.45, P.dep)]


def _under_window(room, P):
    for w in _windows_on(room, P.face):
        if min(w['hi'], P.a0 + P.w) - max(w['lo'], P.a0) > 0.1:
            return True
    return False


def _toilet_cost(room, P, ctx):
    t = _nearest_door(room, P.centre())
    if not t:
        return 0.0
    c = P.centre()
    v = (t[0] - c[0], t[1] - c[1])
    n = math.hypot(*v) or 1.0
    return -(P.normal[0] * v[0] + P.normal[1] * v[1]) / n


def _fridge_cost(room, P, ctx):
    run = ctx.get('kitchen_run')
    if run and P.face == run.face:
        return min(abs(P.a0 - (run.a0 + run.w + 0.02)), abs(P.a0 + P.w - (run.a0 - 0.02)))
    return 1.0 + (0.1 * _dist(P.centre(), run.centre()) if run else 0.0)


def _hall_ok(room, f, ctx):
    x0, y0, x1, y1 = f[5] if len(f) > 5 else room.main
    across = (x1 - x0) if f[0] == 0 else (y1 - y0)
    return across - GAP - 0.30 >= 0.85


def _desk_ext(P):
    c = 0.40
    return [(0, 1.20, 0, 0.60, 0, 0.75), (c - 0.21, c + 0.21, 0.39, 0.81, 0, 0.90)]


def _dining_ext(P):
    out = [(0, 0.90, 0, 0.60, 0, 0.75), (0.08, 0.82, 0.44, 0.76, 0, 0.45)]
    if P.var == 3:
        out.append((0.74, 1.06, 0.14, 0.46, 0, 0.45))
    return out


def _run_cols(P):
    return [(a0, a1, 0, D, 0, 0.85, 'furn_enamel' if n == 'stove' else 'furn_laminate') for n, a0, a1, D in run_parts(P.var)]


def _run_options(room, ctx):
    out = []
    for var in (('stove', 'table', 'sink'), ('sink', 'table', 'stove'), ('stove', 'sink'), ('sink', 'stove')):
        parts = run_parts(var)
        out.append((parts[-1][2], 0.60, var))
    return out


PIECES = {
    'wall_unit': dict(options=_wall_unit_options, ext=_whole(2.00), cols=lambda P: [(0, P.w, 0, 0.458, 0, 2.00)], colmat='furn_veneer',
                      front=0.50, cost=lambda r, P, c: -_face_len(P.face) + 0.2 * abs(P.a0 + P.w / 2 - (P.face[3] + P.face[4]) / 2),
                      build=build_wall_unit),
    'sofa': dict(options=[(1.90, 0.88, None)], offs=(0.04,), ext=_whole(0.85),
                 cols=lambda P: [(0, P.w, 0, P.dep, 0, 0.42), (0, P.w, 0, 0.22, 0.42, 0.85)], colmat='furn_fabric', front=0.40,
                 cost=_sofa_cost, build=build_sofa),
    'armchair': dict(options=[(0.70, 0.78, None)], ext=_whole(0.82), cols=lambda P: [(0, P.w, 0, P.dep, 0, 0.82)], colmat='furn_fabric',
                     front=0.30, cost=_chair_cost, build=build_armchair),
    'tv_stand': dict(options=[(0.80, 0.465, None)], ext=_whole(1.03), cols=lambda P: [(0, 0.80, 0, 0.45, 0, 1.03)], colmat='furn_veneer',
                     front=0.80, cost=_tv_cost, build=build_tv_stand),
    'bed': dict(options=_bed_options, ext=lambda P: [(0, P.w, 0, 0.04, 0, 1.00), (0, P.w, 0.04, P.dep, 0, 0.62)],
                cols=lambda P: [(0, P.w, 0, P.dep, 0, 0.50), (0, P.w, 0, 0.04, 0.50, 1.00)],
                colmat='furn_bedding', front_rects=_bed_front, cost=_bed_cost, build=build_bed,
                face_ok=lambda r, f, c: not _windows_on(r, f)),
    'wardrobe': dict(options=[(1.20, 0.62, None), (0.80, 0.62, None)], ext=_whole(2.00), cols=lambda P: [(0, P.w, 0, 0.60, 0, 2.00)],
                     colmat='furn_veneer', front=0.55, cost=lambda r, P, c: _corner(P) - 0.1 * _face_len(P.face), build=build_wardrobe),
    'nightstand': dict(options=[(0.45, 0.415, None)], ext=_whole(0.55), cols=lambda P: [(0, 0.45, 0, 0.40, 0, 0.55)], colmat='furn_veneer',
                       build=build_nightstand),
    'dresser': dict(options=[(1.00, 0.465, None)], ext=lambda P: [(0, 1.0, 0, P.dep, 0, 0.75), (0.15, 0.85, 0, 0.04, 0.75, 1.75)],
                    cols=lambda P: [(0, 1.0, 0, 0.45, 0, 0.75)], colmat='furn_veneer', front=0.45, cost=lambda r, P, c: 0.0,
                    build=build_dresser),
    'desk': dict(options=[(1.20, 0.81, None)], offs=(0.01, 0.28), ext=_desk_ext,
                 cols=lambda P: [(0, 1.20, 0, 0.60, 0.72, 0.75), (0.80, 1.20, 0, 0.60, 0, 0.72)], colmat='furn_veneer', front=0.60,
                 cost=lambda r, P, c: (0.0 if _under_window(r, P) else 0.5) + 0.3 * (P.off > 0.1), build=build_desk),
    'kitchen_run': dict(options=_run_options, ext=lambda P: [(0, P.w, 0, 0.62, 0, 0.87), (0, P.w, 0, 0.30, 0.87, 1.10)], cols=_run_cols,
                        front=0.60, cost=lambda r, P, c: -_face_len(P.face) + 0.3 * _corner(P), build=build_kitchen_run),
    'fridge': dict(options=[(0.60, 0.645, None)], ext=_whole(1.45), cols=lambda P: [(0, 0.60, 0, 0.62, 0, 1.45)], colmat='furn_enamel',
                   front=0.50, cost=_fridge_cost, build=build_fridge),
    'dining': dict(options=lambda r, c: [(0.90, 0.76, r.rnd.choice((2, 2, 3)))], ext=_dining_ext,
                   cols=lambda P: [(0, 0.90, 0, 0.60, 0.72, 0.75)], colmat='furn_laminate',
                   cost=lambda r, P, c: (0.0 if _under_window(r, P) else 1.0), build=build_dining),
    'bath': dict(options=[(1.70, 0.70, None), (1.50, 0.70, None), (1.20, 0.70, None)], ext=_whole(0.58),
                 cols=lambda P: [(0, P.w, 0, 0.70, 0, 0.58)], colmat='furn_enamel', front=0.45, cost=lambda r, P, c: _corner(P),
                 build=build_bath),
    'tray': dict(options=[(0.80, 0.80, None), (0.70, 0.70, None)], ext=lambda P: [(0, P.w, 0, P.dep, 0, 0.15), (0.05, 0.07, 0, 0.2, 1.2, 2.0)],
                 cols=lambda P: [(0, P.w, 0, P.dep, 0, 0.15)], colmat='furn_enamel', cost=lambda r, P, c: _corner(P), build=build_tray),
    'basin': dict(options=[(0.55, 0.42, None), (0.45, 0.36, None)],
                  ext=lambda P: [(0, P.w, 0, P.dep, 0, 0.95), (P.w / 2 - 0.225, P.w / 2 + 0.225, 0, 0.01, 1.1, 1.7)],
                  cols=lambda P: [(0, P.w, 0, P.dep, 0.65, 0.82), (P.w / 2 - 0.08, P.w / 2 + 0.08, 0.08, 0.24, 0, 0.65)],
                  colmat='furn_enamel', front=0.45,
                  cost=lambda r, P, c: 0.0, build=build_basin),
    'toilet': dict(options=[(0.42, 0.68, None), (0.38, 0.64, None)], ext=_whole(0.80),
                   cols=lambda P: [(0.03, P.w - 0.03, 0.18, P.dep, 0, 0.40), (0, P.w, 0, 0.18, 0, 0.78)], colmat='furn_enamel', front=0.45,
                   cost=_toilet_cost, build=build_toilet),
    'coat_rack': dict(options=[(0.80, 0.30, None)], ext=lambda P: [(0.10, 0.70, 0, 0.305, 0, 0.45), (0, 0.80, 0, 0.25, 1.55, 1.87)],
                      cols=lambda P: [(0.10, 0.70, 0, 0.30, 0, 0.45)], colmat='furn_veneer', cost=lambda r, P, c: 0.0,
                      face_ok=_hall_ok, build=build_coat_rack),
}


def plan_list(room):
    """The pieces of a room, in the order of priority."""
    if room.kind == 'living':
        out = ['wall_unit', 'sofa'] + (['wardrobe'] if room.one_room else [])
        # the carpet lies on the floor of each living room; it hangs on the wall over the bed of a bedroom (owner), and
        # over the sofa in a flat with one room, where the sofa is the bed
        out += (['wall_carpet'] if room.one_room else []) + ['coffee_table', 'armchair']
        return out + (['armchair'] if room.rnd.random() >= 0.3 else []) + ['tv_stand', 'rug']
    if room.kind == 'bedroom':
        out = ['bed', 'wall_carpet', 'wardrobe', 'nightstand']
        out += ['dresser'] if room.rnd.random() < 0.5 else []
        return out + (['desk'] if room.name == 'Комната 3' or room.rnd.random() < 0.5 else [])
    if room.kind == 'kitchen':
        return ['kitchen_run', 'fridge', 'dining']
    if room.kind == 'bath':
        return {'Ванная': ['bath', 'basin'], 'Санузел': ['bath', 'toilet', 'basin'], 'Туалет': ['toilet'],
                'Душ': ['tray', 'basin']}[room.name]
    if room.kind == 'hall':
        return ['coat_rack']
    return []


# ----------------------------------------------------------------------------- zones and the way test

def _overlap(a, b, m=0.0):
    return a[0] < b[2] + m and b[0] < a[2] + m and a[1] < b[3] + m and b[1] < a[3] + m


def _hits(zone, rect):
    shape = zone[1]
    if shape[0] == 'r':
        return _overlap(shape[1], rect)
    if shape[0] == 'q':         # a disc inside a rectangle (the sweep of a door leaf)
        _, cx, cy, r, q = shape
        if not _overlap(q, rect):
            return False
        rect = (max(rect[0], q[0]), max(rect[1], q[1]), min(rect[2], q[2]), min(rect[3], q[3]))
    else:
        _, cx, cy, r = shape
    dx = max(rect[0] - cx, 0, cx - rect[2])
    dy = max(rect[1] - cy, 0, cy - rect[3])
    return dx * dx + dy * dy < r * r


def _strip(axis, sign, line, lo, hi, depth):
    n0, n1 = sorted((line, line + sign * depth))
    return (n0, lo, n1, hi) if axis == 0 else (lo, n0, hi, n1)


def base_zones(room):
    """(tag, shape, max_top): the parts of the room that a piece must keep free above max_top (above the floor)."""
    z = []
    way = DOOR_WAY_BATH if room.kind == 'bath' else DOOR_WAY
    for o in room.openings:
        # the way through the door (0.85 m: a player of radius 0.3 walks 0.5 m past the door plane, AGENTS.md
        # section 7), and the quarter disc that the leaf sweeps round its hinge (door_leaf: the leaf goes from 0.03 m
        # inside one jamb to 0.03 m inside the other)
        z.append(('door', ('r', _strip(o['axis'], o['sign'], o['line'], o['lo'] - 0.10, o['hi'] + 0.10, way)), 0.0))
        if o['swings_in'] and o['leaf'] > 0:
            r = o['leaf'] + 0.05
            u = o['hi'] - 0.03 if o['hinge_hi'] else o['lo'] + 0.03
            q = _strip(o['axis'], o['sign'], o['line'], *sorted((u, u - r if o['hinge_hi'] else u + r)), r)
            hx, hy = (o['line'], u) if o['axis'] == 0 else (u, o['line'])
            z.append(('door', ('q', hx, hy, r, q), 0.0))
    for w in room.windows:
        a, s, ln = w['axis'], w['sign'], w['line']
        if w['kind'] == WIN_KITCHEN:
            z.append(('window', ('r', _strip(a, s, ln, w['lo'] - 0.10, w['hi'] + 0.10, 1.00)), w['sill'] - 0.045))
        else:
            z.append(('window', ('r', _strip(a, s, ln, w['lo'] - 0.30, w['hi'] + 0.30, 0.27)), 0.0))
            z.append(('window', ('r', _strip(a, s, ln, w['lo'], w['hi'], 1.00)), w['sill'] - 0.05))
    for x, y, nx, ny in room.switches:
        if abs(nx) >= abs(ny):
            z.append(('switch', ('r', _strip(0, 1 if nx > 0 else -1, x, y - 0.15, y + 0.15, 0.70)), 0.0))
        else:
            z.append(('switch', ('r', _strip(1, 1 if ny > 0 else -1, y, x - 0.15, x + 0.15, 0.70)), 0.0))
    for x, y, kind in room.lamps:
        if kind in HUNG:
            z.append(('lamp', ('d', x, y, 0.50), 1.90))
    for x, y in room.items:
        z.append(('item', ('d', x, y, 0.45), 0.0))
    for q in room.obstacles:
        z.append(('obst', ('r', q), 0.0))
    return z


class Way:
    """The cells of the way test of one room: free = in the room, EDGE from its edge, BODY from each obstacle."""

    def __init__(self, room):
        xs = [q[0] for q in room.region] + [q[2] for q in room.region]
        ys = [q[1] for q in room.region] + [q[3] for q in room.region]
        self.x0, self.y0 = min(xs), min(ys)
        nx, ny = max(1, int(math.ceil((max(xs) - self.x0) / RASTER))), max(1, int(math.ceil((max(ys) - self.y0) / RASTER)))
        X = self.x0 + (np.arange(nx) + 0.5) * RASTER
        Y = self.y0 + (np.arange(ny) + 0.5) * RASTER
        self.X, self.Y = np.meshgrid(X, Y, indexing='ij')
        inside = np.zeros((nx, ny), bool)
        for q in room.region:
            inside |= (self.X > q[0]) & (self.X < q[2]) & (self.Y > q[1]) & (self.Y < q[3])
        free = inside.copy()
        R = int(math.ceil(EDGE / RASTER))
        pad = np.pad(inside, R)
        for di in range(-R, R + 1):
            for dj in range(-R, R + 1):
                if math.hypot(di, dj) * RASTER <= EDGE + 1e-6:
                    free &= pad[R + di:R + di + nx, R + dj:R + dj + ny]
        for q in room.obstacles:
            free &= ~self.near(q)
        self.free = free
        # the doors: a point 0.35 m into the room from the middle of each opening; only the doors that the empty room
        # connects are required
        cells = []
        for o in room.openings:
            m = (o['lo'] + o['hi']) / 2
            n = o['line'] + o['sign'] * 0.35
            p = (n, m) if o['axis'] == 0 else (m, n)
            c = self.cell(p)
            if c is not None:
                cells.append((p, c))
        self.cells = []
        if cells:
            base = self.flood(free, cells[0][1])
            self.cells = [(p, c) for p, c in cells if base[c]]
        room.door_points = self.cells or [(p, None) for p, _ in cells]

    def near(self, q, r=BODY):
        dx = np.maximum(np.maximum(q[0] - self.X, 0), self.X - q[2])
        dy = np.maximum(np.maximum(q[1] - self.Y, 0), self.Y - q[3])
        return dx * dx + dy * dy < r * r

    def cell(self, p):
        i, j = int((p[0] - self.x0) / RASTER), int((p[1] - self.y0) / RASTER)
        best, bd = None, 0.26
        for di in range(-3, 4):
            for dj in range(-3, 4):
                a, b = i + di, j + dj
                if 0 <= a < self.free.shape[0] and 0 <= b < self.free.shape[1] and self.free[a, b]:
                    d = math.hypot(self.X[a, b] - p[0], self.Y[a, b] - p[1])
                    if d < bd:
                        best, bd = (a, b), d
        return best

    @staticmethod
    def flood(free, seed):
        r = np.zeros_like(free)
        r[seed] = True
        while True:
            n = r.copy()
            n[1:] |= r[:-1]
            n[:-1] |= r[1:]
            n[:, 1:] |= r[:, :-1]
            n[:, :-1] |= r[:, 1:]
            n &= free
            if n.sum() == r.sum():
                return n
            r = n


def passable(room, placed):
    """True if each door of the room that the empty room connects is still connected to each other one for a player
    of 0.6 m: the collision footprints of `placed` (dicts with 'cols': rects) and BODY round them are not free."""
    way = room.way
    if len(way.cells) < 2:
        return True
    free = way.free.copy()
    for p in placed:
        for q in p['cols']:
            free &= ~way.near(q)
    if not all(free[c] for _, c in way.cells):
        return False
    reach = Way.flood(free, way.cells[0][1])
    return all(reach[c] for _, c in way.cells[1:])


# ----------------------------------------------------------------------------- placement

def _rects(P, boxes):
    return [(P.rect(b[0], b[1], b[2], b[3]), b[4], b[5]) for b in boxes]


def _inside(rect, region, margin):
    """The rectangle, grown by `margin`, is in the room (the rectangles of a room do not overlap)."""
    g = (rect[0] - margin + 1e-6, rect[1] - margin + 1e-6, rect[2] + margin - 1e-6, rect[3] + margin - 1e-6)
    s = 0.0
    for q in region:
        ix, iy = min(g[2], q[2]) - max(g[0], q[0]), min(g[3], q[3]) - max(g[1], q[1])
        if ix > 0 and iy > 0:
            s += ix * iy
    return s >= (g[2] - g[0]) * (g[3] - g[1]) - 1e-9


def _fits(room, P, ext, cols, placed, zones, tags, margin=GAP):
    """The tests of a candidate that need no way test."""
    for r, z0, z1 in ext:
        if not _inside(r, room.region, margin):
            return False
    for p in placed:
        for r, z0, z1 in ext:
            for q, w0, w1 in p['ext']:
                if _overlap(r, q, 0.01) and z0 < w1 and w0 < z1:
                    return False
    for zone in zones:
        tag, shape, top = zone[:3]
        if tag not in tags:
            continue
        for r, z0, z1 in (cols if tag == 'item' else ext):
            if z1 > top + 1e-6 and _hits((tag, shape), r):
                return False
    return True


def _candidates(room, spec, ctx, opts=None):
    if opts is None:
        opts = spec['options'](room, ctx) if callable(spec['options']) else spec['options']
    face_ok = spec.get('face_ok')
    for w, dep, var in opts:
        group = []
        for f in room.faces:
            if face_ok and not face_ok(room, f, ctx):
                continue
            lo, hi = f[3] + GAP, f[4] - GAP
            if hi - lo < w - 1e-9:
                continue
            pos = {round(lo + 0.05 * i, 4) for i in range(int((hi - lo - w) / 0.05) + 1)} | {lo, hi - w}
            for off in spec.get('offs', (GAP,)):
                group += [Place(room, f, a0, w, dep, off, var) for a0 in sorted(pos)]
        yield group


def place_iter(room, piece, placed, zones, ctx, cands=None, opts=None):
    """The candidates of the piece that fit, by cost: in the room, clear of the pieces placed before and of the
    zones, and the doors stay connected (pieces with collision). `cands`: the only candidates; `opts`: other options
    than those of the catalogue. Yields the entries for `placed`."""
    spec = PIECES[piece]
    tags = spec.get('tags', ALL_TAGS)
    cost = spec.get('cost', lambda r, P, c: 0.0)
    groups = [cands] if cands is not None else _candidates(room, spec, ctx, opts)
    for group in groups:
        scored = sorted(((cost(room, P, ctx) + room.rnd.uniform(-0.05, 0.05), i, P) for i, P in enumerate(group)), key=lambda t: t[:2])
        tries = 0
        for _, _, P in scored:
            ext = _rects(P, spec['ext'](P))
            colboxes = [b if len(b) > 6 else (*b, spec['colmat']) for b in spec['cols'](P)]
            cols = _rects(P, colboxes)
            if not _fits(room, P, ext, cols, placed, zones, tags):
                continue
            entry = dict(piece=piece, P=P, ext=ext, cols=[c[0] for c in cols], colboxes=colboxes)
            if cols:
                tries += 1
                if not passable(room, placed + [entry]):
                    if tries >= 40:
                        break
                    continue
            yield entry


def place(room, piece, placed, zones, ctx=None, cands=None, opts=None):
    """The best candidate of `place_iter`, or None."""
    return next(place_iter(room, piece, placed, zones, room.ctx if ctx is None else ctx, cands, opts), None)


RELAX = 0.10    # a must piece that does not fit sees the clear fronts of the other pieces this much shallower


def _front_rects(spec, P, cut=0.0):
    if spec.get('front_rects'):
        return [P.rect(*q) for q in spec['front_rects'](P, cut)]
    if spec.get('front'):
        exts = spec['ext'](P)
        a0, a1 = min(b[0] for b in exts), max(b[1] for b in exts)
        d1 = max(b[3] for b in exts)
        return [P.rect(a0, a1, d1, d1 + spec['front'] - cut)]
    return []


def _front_zones(spec, P):
    """The clear fronts of a piece: (tag, shape, max_top, shape when relaxed)."""
    return [('front', ('r', r), 0.0, ('r', q)) for r, q in zip(_front_rects(spec, P), _front_rects(spec, P, RELAX))]


def _relaxed(zones):
    return [(z[0], z[3], z[2]) if len(z) > 3 else z for z in zones]


def _wall_piece(room, P, boxes, placed, zones, tags=WALL_TAGS):
    """A piece on the wall that goes with a floor piece (wall carpet, wall cabinet): no way test."""
    ext = _rects(P, boxes)
    return _fits(room, P, ext, [], placed, zones, tags, margin=0.005)


def _carpet_places(room, ctx):
    """The places of the wall carpet, the best first: over the sofa; along the bed, else over its head."""
    sofa, bed = ctx.get('sofa'), ctx.get('bed')
    if sofa:
        w = min(2.0, sofa.w + 0.1)
        return [Place(room, sofa.face, sofa.a0 + (sofa.w - w) / 2, w, 0.008, 0.008, (0.80, 2.20))]
    out = []
    if bed:
        for f in rect_sides(room.main):
            # the wall beside the bed: it is at a right angle to the wall at the head
            if f[0] == bed.axis or min(abs(f[2] - bed.a0), abs(f[2] - bed.a0 - bed.w)) > 0.35:
                continue
            head = bed.line + bed.sign * 0.08
            for w, h in ((2.0, 1.40), (1.7, 1.20)):
                out.append(Place(room, f, head if bed.sign > 0 else head - w, w, 0.008, 0.008, (0.80, 0.80 + h)))
        for w, h in ((2.0, 1.36), (1.7, 1.20), (1.4, 1.0)):
            out.append(Place(room, bed.face, bed.a0 + (bed.w - w) / 2, w, 0.008, 0.008, (1.02, 1.02 + h)))
    return out


def _rug(room, ctx, zones):
    """The rug: between the sofa and the wall unit, else in the middle of the room; it keeps the doors free."""
    small = room.area < 12.0
    L, W = (1.6, 1.0) if small else (2.0, 1.4)
    sofa, wu = ctx.get('sofa'), ctx.get('wall_unit')
    x0, y0, x1, y1 = room.main
    if sofa:
        along = sofa.axis      # the rug lies with its long side along the face of the sofa
        if wu and _opposite(sofa, wu):
            n0 = sofa.line + sofa.sign * (sofa.off + sofa.dep)
            n1 = wu.line + wu.sign * (wu.off + wu.dep)
            nc = (n0 + n1) / 2
        else:
            nc = sofa.line + sofa.sign * (sofa.off + sofa.dep + W / 2 + 0.3)
        ac = sofa.a0 + sofa.w / 2
        c = (nc, ac) if sofa.axis == 0 else (ac, nc)
        hx, hy = (W / 2, L / 2) if along == 0 else (L / 2, W / 2)
    else:
        c = ((x0 + x1) / 2, (y0 + y1) / 2)
        hx, hy = (L / 2, W / 2) if x1 - x0 >= y1 - y0 else (W / 2, L / 2)
    r = (c[0] - hx, c[1] - hy, c[0] + hx, c[1] + hy)
    if r[0] < x0 + 0.01 or r[1] < y0 + 0.01 or r[2] > x1 - 0.01 or r[3] > y1 - 0.01:
        return None
    if any(z[0] == 'door' and _hits(z, r) for z in zones):
        return None
    return r


BRANCH = 10     # candidates of a must piece that the search tries before it gives the piece up
PER_OPTION = 4  # … of them with one size and variant


def _distinct(it):
    """The best candidate of each face, size and half metre along the face, at most PER_OPTION of one size and
    variant: the search tries different places and sizes, not the same place 5 cm apart."""
    seen, per = set(), Counter()
    for e in it:
        P = e['P']
        opt = (P.w, str(P.var))
        key = (P.face, opt, int((P.a0 - P.face[3]) // 0.5), P.off)
        if key not in seen and per[opt] < PER_OPTION:
            seen.add(key)
            per[opt] += 1
            yield e


def _choices(room, piece, placed, zones, ctx):
    """The ways to place a must piece, best first: lists of entries. A bath falls back to a shower tray; a kitchen
    run to the stove and the sink each alone."""
    n = 0
    for e in _distinct(place_iter(room, piece, placed, zones, ctx)):
        yield [e]
        n += 1
        if n >= BRANCH:
            break
    if piece == 'bath':
        for i, e in enumerate(_distinct(place_iter(room, 'tray', placed, zones, ctx))):
            if i >= BRANCH:
                break
            yield [e]
    elif piece == 'kitchen_run' and not n:
        stove = place(room, piece, placed, zones, ctx, opts=[(KITCHEN['stove'][0], 0.60, ('stove',))])
        more = [stove] if stove else []
        fz = _front_zones(PIECES[piece], stove['P']) if stove else []
        sink = place(room, piece, placed + more, zones + fz, ctx, opts=[(KITCHEN['sink'][0], 0.60, ('sink',))])
        got = more + ([sink] if sink else [])
        if got:
            yield got


def _is_must(piece):
    return piece in MUST or piece == 'tray'


def _loss(skip):
    """Skipped must pieces weigh 100, a shower tray in place of a bath 2 (`~tray`), other pieces 1."""
    return sum(100 if _is_must(p) else 2 if p == '~tray' else 1 for p in skip)


def _plan(room, pieces, placed, zones, ctx):
    """A search over the candidates of the searched pieces (in their order): (entries, skipped pieces), all of them
    placed if any combination of the first BRANCH candidates of each must piece (the first one of another piece)
    does it, else the plan that skips the fewest must pieces, then the fewest others."""
    if not pieces:
        return [], []
    piece, rest = pieces[0], pieces[1:]
    best = None
    it = _choices(room, piece, placed, zones, ctx)
    first = next(it, None)
    if first is None and _is_must(piece):   # the plan's fallback: the clear fronts of the other pieces RELAX shallower
        it = _choices(room, piece, placed, _relaxed(zones), ctx)
        first = next(it, None)
    if not _is_must(piece):
        it = iter(())
    for choice in (itertools.chain([first], it) if first else ()):
        z = zones + [fz for e in choice for fz in _front_zones(PIECES[e['piece']], e['P'])]
        c = dict(ctx)
        c.setdefault(choice[0]['piece'], choice[0]['P'])
        sub, skip = _plan(room, rest, placed + choice, z, c)
        if piece == 'bath' and choice[0]['piece'] == 'tray':
            skip = ['~tray'] + skip
        if not skip:
            return choice + sub, []
        if best is None or _loss(skip) < _loss(best[1]):
            best = (choice + sub, skip)
    sub, skip = _plan(room, rest, placed, zones, ctx)
    if best is None or _loss([piece] + skip) < _loss(best[1]):
        best = (sub, [piece] + skip)
    return best


BUILD = {**{n: s['build'] for n, s in PIECES.items()}, 'wall_carpet': build_wall_carpet, 'coffee_table': build_coffee_table,
         'wall_cabinet': build_wall_cabinet}


def furnish(k, fr, room, gd, gc):
    """Places and builds the pieces of one room: first the must pieces (with a search), then the others in their
    order, each where it fits. Returns dict(placed, skipped, tris, cols, entries)."""
    o = Out(k, fr, gd, gc)
    room.way = Way(room)
    zones = base_zones(room)
    pieces = plan_list(room)
    # the must pieces with a search; in a bathroom the washbasin too, so that the bath and the toilet leave it a place
    must = [p for p in pieces if _is_must(p) or (room.kind == 'bath' and p == 'basin')]
    entries, skipped = _plan(room, must, [], zones, {})
    skipped = [p for p in skipped if not p.startswith('~')]
    placed = list(entries)
    room.ctx = {}
    for e in entries:
        room.ctx.setdefault(e['piece'], e['P'])
        zones += _front_zones(PIECES[e['piece']], e['P'])
    for e in [e for e in entries if e['piece'] == 'kitchen_run']:
        placed += _wall_cabinets(room, e['P'], placed, zones)
    for piece in pieces:
        if piece in must:
            continue
        ctx = room.ctx
        e = None
        if piece == 'wall_carpet':
            for P in _carpet_places(room, ctx):
                box = [(0, P.w, 0, 0.008, *P.var)]
                if _wall_piece(room, P, box, placed, zones):
                    e = dict(piece=piece, P=P, ext=_rects(P, box), cols=[], colboxes=[])
                    break
        elif piece == 'coffee_table':
            sofa = ctx.get('sofa')
            if not sofa:
                continue
            # in front of the sofa, 0.40 m from it; moved along it when the middle is not free (the item point)
            for shift in (0.0, -0.3, 0.3, -0.6, 0.6):
                P = Place(room, sofa.face, sofa.a0 + (sofa.w - 1.0) / 2 + shift, 1.0, 0.55, sofa.off + sofa.dep + 0.40)
                e = _single(room, P, [(0, 1.0, 0, 0.55, 0, 0.50)], [(0, 1.0, 0, 0.55, 0.47, 0.50, 'furn_veneer')], placed, zones, piece)
                if e:
                    break
        elif piece == 'tv_stand' and 'tv' in (ctx['wall_unit'].var if 'wall_unit' in ctx else ()):
            continue
        elif piece == 'rug':
            r = _rug(room, ctx, zones)
            if r:
                entries.append(dict(piece=piece, rect=r, colboxes=[]))
            continue
        elif piece == 'nightstand':
            bed = ctx.get('bed')
            if not bed:
                continue
            n = 0
            for a0 in (bed.a0 - 0.47, bed.a0 + bed.w + 0.02):
                if n < (2 if bed.var == 'double' else 1):
                    e = place(room, piece, placed, zones, cands=[Place(room, bed.face, a0, 0.45, 0.415, GAP)])
                    if e:
                        entries.append(e)
                        placed.append(e)
                        n += 1
            if not n:
                skipped.append(piece)
            continue
        else:
            e = place(room, piece, placed, zones)
        if e is None:
            skipped.append(piece)
            continue
        entries.append(e)
        placed.append(e)
        ctx.setdefault(piece, e['P'])
        if piece in PIECES:
            zones += _front_zones(PIECES[piece], e['P'])
    for e in [e for e in placed if e['piece'] == 'wall_cabinet']:
        entries.append(e)
    # build
    f0 = len(gd.F)
    for e in entries:
        if e['piece'] == 'rug':
            build_rug(k, fr, room, e['rect'], o)
            continue
        P = e['P']
        x, y = P.centre()
        key = (k.HOUSES[room.h]['key'], room.apt, room.name, e['piece'], round(x, 4), round(y, 4))
        if key in REPLACEMENTS:
            # The client adds both the model and its box after house 20 is copied.
            # The planner keeps the full original envelope clear in both houses.
            REPLACEMENTS_FOUND.add(key)
            continue
        BUILD[e['piece']](k, fr, P, o)
        for b in e['colboxes']:
            o.col(P, *b)
    for piece in skipped:
        print(f'furniture: skipped {piece} {room.apt} {room.name}')
    tris = sum(len(f) - 2 for f in gd.F[f0:])
    return dict(placed=Counter(e['piece'] for e in entries), skipped=Counter(skipped), tris=tris, cols=o.cols, entries=entries)


def _wall_cabinets(room, P, placed, zones):
    """The wall cabinets over the worktable and the sink of a kitchen run: each one only where no zone stops it."""
    out = []
    for name, a0, a1, _ in run_parts(P.var):
        if name == 'stove':
            continue
        Q = Place(room, P.face, P.a0 + a0, a1 - a0, 0.32, GAP)
        box = [(0, a1 - a0, 0, 0.32, 1.45, 2.15)]
        if _wall_piece(room, Q, box, placed + out, zones):
            out.append(dict(piece='wall_cabinet', P=Q, ext=_rects(Q, box), cols=[], colboxes=[(0, a1 - a0, 0, 0.30, 1.45, 2.15, 'furn_laminate')]))
    return out


def _single(room, P, ext_boxes, col_boxes, placed, zones, piece):
    ext, cols = _rects(P, ext_boxes), _rects(P, col_boxes)
    if not _fits(room, P, ext, cols, placed, zones, ALL_TAGS):
        return None
    e = dict(piece=piece, P=P, ext=ext, cols=[c[0] for c in cols], colboxes=col_boxes)
    return e if passable(room, placed + [e]) else None


# ----------------------------------------------------------------------------- houses

# The file is part of the client. House 20 uses the same source cells as 16.
_FURNITURE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web', 'public', 'furniture.json')
with open(_FURNITURE_FILE, encoding='utf8') as _fp:
    _placements = json.load(_fp)['placements']
REPLACEMENTS = {(q['house'], q['flat'], q['room'], q['source_piece'], round(q['local_centre'][0], 4),
                 round(q['local_centre'][1], 4)) for q in _placements if q['action'] == 'substitute' and q['house'] != '20'}
REPLACEMENTS_FOUND = set()

def _seed(k, room):
    m = room.main
    return zlib.crc32(f'furn:{k.HOUSES[room.h]["key"]}:{room.apt}:{room.name}:{m[0]:.2f}:{m[1]:.2f}'.encode())


def _run(k, label, frames, fr_default, gd, gc):
    placed, skipped, tris, cols = Counter(), Counter(), 0, 0
    for fr, room in frames:
        room.rnd = random.Random(_seed(k, room))
        res = furnish(k, fr or fr_default, room, gd, gc)
        placed.update(res['placed'])
        skipped.update(res['skipped'])
        tris += res['tris']
        cols += res['cols']
    missing = {q for q in REPLACEMENTS if q[0] == label} - REPLACEMENTS_FOUND
    if missing:
        raise ValueError(f'Furniture replacements no longer match {label}: {sorted(missing)}')
    print(f'FURN {label}: placed {dict(sorted(placed.items()))}, skipped {dict(sorted(skipped.items()))}, deco tris {tris}, col boxes {cols}')
    return dict(placed=placed, skipped=skipped, tris=tris, cols=cols)


def house16(k):
    """The furniture of house 16 (house 20 is its linked copy): after place_lights, before the cells are made."""
    return _run(k, '16', rooms16(k), None, k.GEO['deco'], k.GEO['col'])


def house_grid(k, fr, mod, h):
    """The furniture of house 18 (h = 1) or 14 (h = 3): in the `build` of build_k18.py / build_k14.py after
    place_lights (k.GEO is then the geometry of that house). `mod`: that module, or its `globals()` (STATE, AX, BZ,
    DZ)."""
    if isinstance(mod, dict):
        mod = SimpleNamespace(**mod)
    return _run(k, k.HOUSES[h]['key'], rooms_grid(k, mod, h), fr, k.GEO['deco'], k.GEO['col'])
