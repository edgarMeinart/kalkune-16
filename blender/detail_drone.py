"""The scenes that the flights over the map added (bus stops, road blocks, camps, gardens, landings): the common hook of
`detail_street.build_street` for the files of the zones. It works for the tiles and for the site (build_site_roads.py).

blender/detail_drone_<zone>.py, each name is optional:
    PARTS = {name: build(g)}      g = detail_street.Shape, the game frame: y up, the foot at y = 0, the front looks to +z
    COL = {name: [(x0, y0, z0, x1, y1, z1), ...]}      what stops a player, a bullet or a car
    RADIUS = {name: m}            the free radius round it for the weeds, bushes and things that come later (default 0.6)
    build(c)                      free geometry; c: see `build` below
data/detail/drone/<zone>.json, each key is optional:
    things  [{"kind", "x", "z", "yaw" (degrees, 0 looks to +z, as the other files), "s" (scale), "dy" (m over the ground), "y" (the height itself: on the water), "rx", "rz" (degrees: it
             lies or leans), "bake" (bool), "tint" (colour of the paint: a yard part, or any baked part, which it multiplies)}]
    trees   [[kind, x, z, height m]]
    decals  [{"cell": a name of ds.CELLS, "x", "z", "w", "h", "yaw"} or {"row": a name of ds.ROWS, "pts": [[x, z], ...], "w"}], "tint": [r, g, b]
    ground  [{"kind": "mud" | "dirt" | "straw", "x", "z", "rx", "rz", "yaw"}: trodden ground under the things, or {"kind": "wheels" | "foot", "pts": [[x, z], ...],
             "fade": [m, m] (the length over which each end runs out, 0 = it joins something), "wet": bool (black mud, not soil)}]: a part of the field of the tile (detail_field.py)
    scenes  [{"name", "x", "z", "yaw", and the other lists in the frame of the scene: x to the right, +z to its front}]: moves as one piece
    settled [[i, j]]              the tiles where each box of the base tile becomes a closed house by rule, with its plot (tools/street/gardens.py <zone>)
    wipe    [{"x", "z", "r"}]     what the generator put there goes: trees, weeds, things (not fences, not the scenes)

The parts of these files are baked into the meshes of the tile, so detail_parts.glb stays as it is: no download for the tiles
without them, no draw call for each part. A `kind` that detail_parts.glb has becomes an instance, which can fall as the
others; with "bake" (use it on a carriageway, where the check lets no instance stand) it is baked too. A kind is unique over all zones.
"""
import glob
import importlib
import json
import math
import os
import re
from types import SimpleNamespace

import numpy as np

import detail_street as ds

DATA = os.path.join(ds.ROOT, 'data', 'detail', 'drone')
PROPS = {'bench', 'bus_stop', 'bucket', 'utility_box', 'shrub_01', 'shrub_02'}           # other instances of detail_parts.glb (HOUSE_PROPS of build_detail.py)
_CACHE = {}


def modules():
    """The modules of the zones, in the order of their names."""
    if 'modules' not in _CACHE:
        _CACHE['modules'] = [importlib.import_module(os.path.basename(p)[:-3]) for p in sorted(glob.glob(os.path.join(ds.ROOT, 'blender', 'detail_drone_*.py')))]
    return _CACHE['modules']


def parts():
    """{name: (build, boxes, radius, own)} of the zones and of the parts that other files make with the same `Shape`."""
    if 'parts' not in _CACHE:
        import detail_field_props as field
        import detail_things
        import detail_yard_props as yard
        out = {n: (b, field.COL.get(n, []), field.RADIUS.get(n, 0.6), False) for n, b in field.PARTS.items()}
        out.update({n: (b, detail_things.SOLID.get(n, []), 0.6, False) for n, b in detail_things.parts().items()})
        out.update({n: (b, yard.COL.get(n[3:], []), 0.55 * max(yard.SIZE.get(n[3:], (0.9, 0.9))), False) for n, b in yard.PARTS.items()})
        for m in modules():
            for n, b in getattr(m, 'PARTS', {}).items():
                if n in out:
                    raise ValueError(f'{m.__name__}: a part with the name {n} exists')
                out[n] = (b, getattr(m, 'COL', {}).get(n, []), getattr(m, 'RADIUS', {}).get(n, 0.6), True)
        _CACHE['parts'] = out
    return _CACHE['parts']


def _placed(sc):
    """(key, row) in the game frame of all that a scene has: its own frame has x to the right and +z to the front; yaw as a thing."""
    turn = sc.get('yaw') or 0.0
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    at = lambda x, z: (round(sc['x'] + c * x + s * z, 3), round(sc['z'] - s * x + c * z, 3))
    for t in sc.get('things') or []:
        x, z = at(t['x'], t['z'])
        yield 'things', dict(t, x=x, z=z, yaw=(t.get('yaw') or 0.0) + turn)
    for t in sc.get('trees') or []:
        yield 'trees', [t[0], *at(t[1], t[2]), t[3]]
    for d in sc.get('decals') or []:
        if 'pts' in d:
            yield 'decals', dict(d, pts=[at(*p) for p in d['pts']])
        else:
            x, z = at(d['x'], d['z'])
            yield 'decals', dict(d, x=x, z=z, yaw=(d.get('yaw') or 0.0) + turn)
    for key in ('wipe', 'ground'):
        for w in sc.get(key) or []:
            if 'pts' in w:
                yield key, dict(w, pts=[at(*p) for p in w['pts']])
            else:
                x, z = at(w['x'], w['z'])
                yield key, dict(w, x=x, z=z, yaw=(w.get('yaw') or 0.0) + turn)


def rows(tile):
    """{things, trees, decals, wipe} of all zones whose place is in the tile."""
    if 'rows' not in _CACHE:
        from detail_things import cell_of
        _CACHE['rows'] = by = {}
        for p in sorted(glob.glob(os.path.join(DATA, '*.json'))):
            data = json.load(open(p, encoding='utf-8'))
            loose = dict(data, x=0.0, z=0.0, yaw=0.0)
            for sc in [loose, *(data.get('scenes') or [])]:
                for key, r in _placed(sc):
                    x, z = r[1:3] if key == 'trees' else r['pts'][0] if 'pts' in r else (r['x'], r['z'])
                    # a track goes through all the tiles on its way, trodden ground at a border belongs to both sides
                    over = [(x, z)] if key != 'ground' else r['pts'] if 'pts' in r else [(x + a * r['rx'], z + b * r['rx']) for a in (-1, 0, 1) for b in (-1, 0, 1)]
                    for c in {cell_of(*p) for p in over}:
                        by.setdefault(c, {}).setdefault(key, []).append(r)
    return _CACHE['rows'].get(tuple(tile), {})


def settled():
    return {tuple(t) for p in glob.glob(os.path.join(DATA, '*.json')) for t in json.load(open(p, encoding='utf-8')).get('settled') or []}


def fields(tile, have):
    """The fields of the survey of a tile with the `ground` of the files in the first one; a tile without a field gets a field that is only this."""
    more = rows(tile).get('ground')
    if not more:
        return have
    if not have:
        x, z = more[0]['pts'][0] if 'pts' in more[0] else (more[0]['x'], more[0]['z'])
        have = [dict(kind='meadow', ring=[[x, z], [x + 0.6, z], [x + 0.6, z + 0.6], [x, z + 0.6]], story='drone')]
    return [dict(have[0], ground=more), *have[1:]]


def field_boxes():
    import detail_field_props
    return detail_field_props.COL


def _turn(t):
    """3x3 of a thing: first the lean (rx, rz), then the yaw."""
    a, b, c = (math.radians(t.get(k) or 0.0) for k in ('rx', 'rz', 'yaw'))
    X = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Z = np.array([[math.cos(b), -math.sin(b), 0], [math.sin(b), math.cos(b), 0], [0, 0, 1]])
    Y = np.array([[math.cos(c), 0, math.sin(c)], [0, 1, 0], [-math.sin(c), 0, math.cos(c)]])
    return Y @ X @ Z


def bake(shape, name, T, at, tint=(1.0, 1.0, 1.0)):
    """The faces of a part through x -> T x + at into `shape`; the tint multiplies its colours."""
    if ('mesh', name) not in _CACHE:
        g = ds.Shape()
        parts()[name][0](g)
        _CACHE['mesh', name] = g.by
    for mat, m in _CACHE['mesh', name].items():
        g = shape.by.setdefault(mat, dict(V=[], F=[], uv=[], col=[]))
        n = len(g['V'])
        g['V'] += list(map(tuple, (np.array(m['V']) @ T.T + at).tolist()))
        g['F'] += [[n + q for q in f] for f in m['F']]
        g['uv'] += m['uv']
        g['col'] += [tuple(a * b for a, b in zip(c, tint)) for c in m['col']]


def decals(tile, F):
    """The decals of the files on the final ground: they go before those of the roads. None: there are none."""
    have = rows(tile).get('decals')
    if not have:
        return None
    D, lost = ds.Decals(F, 12000), 0
    every = lambda m: True
    for d in have:
        tint = tuple(d.get('tint') or (1, 1, 1))
        if 'cell' in d:
            a, (u0, v0, u1, v1) = math.radians(d.get('yaw') or 0.0), ds.cell_uv(d['cell'])
            ux, uz, w, h = math.cos(a), -math.sin(a), d['w'] / 2, d['h'] / 2
            p = [(d['x'] + ux * s * w - uz * t * h, d['z'] + uz * s * w + ux * t * h) for s, t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            lost += not D.put(p, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], every, tint)
        else:
            way = ds.Way(dict(id='drone', cls='path', surface='dirt', curb=False, lit=False, width=d['w'], sidewalk=None, pts=d['pts']))
            D.strip(way, 0.0, way.L, -d['w'] / 2, d['w'] / 2, d['row'], every, tint)
    if lost:
        print(f'drone {tile}: {lost} decals lie on another one or off the ground')
    return D


def build(tile, R, F, keep, inst, trees, clear, solid, deco, col):
    """Puts the things of the files and of the modules on the final ground F. A module gets c = the arguments and
    rect   (x0, z0, x1, z1) of the tile: a module builds only what stands in it
    y(x, z)                                 the height of the ground (nan: none)
    put(kind, x, z, yaw=0, **more)          as a row of `things`
    wiped  a list for more rows of `wipe`
    soil                                    a Shape for trodden ground that lies 2 to 5 cm over the grass: no blade grows through it"""
    c = SimpleNamespace(tile=tuple(tile), R=R, F=F, keep=keep, inst=inst, trees=trees, clear=clear, solid=solid, deco=deco, col=col, rect=R.rect, own=set(), faults=[], wiped=[], soil=ds.Shape())
    c.y = lambda x, z: float(F.height([x], [z])[0])
    known = parts()

    def put(kind, x, z, yaw=0.0, **more):
        t = dict(more, kind=kind, x=x, z=z, yaw=yaw)
        part = known.get(kind)
        if not part and kind not in PROPS:
            c.faults.append(f'no part {kind}')
            return None
        r, s = (part[2] if part else 0.6), float(t.get('s') or 1.0)
        q = np.arange(6) * math.pi / 3
        ring = min(0.6 * r * s, 3.0) if r > 0.9 else 0.0
        y = F.height(np.concatenate([[x], x + ring * np.cos(q)]), np.concatenate([[z], z + ring * np.sin(q)]))
        if np.isnan(y[0]):
            c.faults.append(f'{kind}: no ground at {x:.1f}, {z:.1f}')
            return None
        y = float(t['y'] if t.get('y') is not None else np.nanmedian(y)) + float(t.get('dy') or 0.0)
        keep.points.append((x, z, r * s))
        leans = bool(t.get('rx') or t.get('rz'))
        if part and (part[3] or t.get('bake') or leans):
            at, T = np.array([x, y, z]), _turn(t)
            bake(deco, kind, T * s, at, ds.lin(t['tint']) if t.get('tint') else (1.0, 1.0, 1.0))
            for b in part[1]:
                if leans:
                    corners = np.array([(b[i], b[1 + j], b[2 + k]) for i in (0, 3) for j in (0, 3) for k in (0, 3)]) * s @ _lean(t).T
                    lo, hi = corners.min(0), corners.max(0)
                    b = [*lo, *hi]
                else:
                    b = [v * s for v in b]
                col.box(*b, ds.METAL, at=(x, y, z, math.radians(yaw)))
            return y
        row = [round(x, 3), round(y, 3), round(z, 3), round(math.radians(yaw), 4), round(s, 3)]
        if kind.startswith('yt_'):
            import detail_yard
            import detail_yard_props as yard
            paint = yard.PAINT.get(kind[3:])
            ink = t.get('tint') or paint and paint[int(ds.h01(x, z, 'paint') * len(paint))]
            if ink:
                row += [1.0, 1.0, 1.0, 0.0, *detail_yard.Yards.paint(kind[3:], ink)]
        inst.setdefault(kind, []).append(row)
        c.own.add(id(row))
        if kind not in field_boxes():                            # _collide of detail_street.py makes the boxes of the fields' parts
            for b in part[1] if part else ():
                col.box(*[v * s for v in b], ds.METAL, at=(x, y, z, math.radians(yaw)), skip='y')
        return y
    c.put = put
    have = rows(tile)
    for t in have.get('things') or []:
        put(**t)
    kinds = R.town['kinds']
    if have.get('trees'):
        meta = json.load(open(os.path.join(ds.ROOT, 'web', 'public', 'trees', 'trees.json'), encoding='utf-8'))['kinds']
        for kind, x, z, h in have['trees']:
            y = c.y(x, z)
            if y == y:
                row = [kinds.index(kind), round(x, 2), round(y - 0.1, 2), round(z, 2), round(6.283 * ds.h01(x, z, 'yaw'), 3), round(min(1.25, max(0.12, h / meta[kind]['h'])), 2)]
                trees.append(row)
                c.own.add(id(row))
                keep.points.append((x, z, 0.6))
    for m in modules():
        if hasattr(m, 'build'):
            m.build(c)
    if c.faults:
        print(f'drone {tile}: {len(c.faults)} faults: {c.faults[:8]}')
    return c


def _lean(t):
    """The lean of a thing without its yaw: its box turns with the yaw later."""
    return _turn(dict(t, yaw=0.0))


def wipe(c, ground):
    """After the yards, fields and plants: takes away what the files name. `c`: the answer of `build`."""
    spots = (rows(c.tile).get('wipe') or []) + c.wiped
    if not spots:
        return
    P = np.array([[w['x'], w['z'], w['r']] for w in spots], np.float64)
    hit = lambda x, z: bool((np.hypot(P[:, 0] - x, P[:, 1] - z) < P[:, 2]).any())
    fixed = re.compile(r'fence_|post_|gate_|wicket_|y[fgwp]_|lamp_|pole_|sign_|tl_|rail')
    for name, have in c.inst.items():
        if not fixed.match(name):
            have[:] = [r for r in have if id(r) in c.own or not hit(r[0], r[2])]
    for name in [n for n, have in c.inst.items() if not have]:
        del c.inst[name]
    c.trees[:] = [t for t in c.trees if id(t) in c.own or not hit(t[1], t[3])]
    for t in ground.get('trees') or []:
        if hit(t[1], t[3]):
            c.clear.append([round(t[1] - 0.1, 2), round(t[3] - 0.1, 2), round(t[1] + 0.1, 2), round(t[3] + 0.1, 2)])


def in_tile(i, j):
    """The files have something in the tile."""
    return bool(rows((i, j)))


def check(tile):
    """Faces in one plane inside of the baked parts of the tile: they would flicker."""
    err, known = [], parts()
    for name in sorted({t['kind'] for t in rows(tile).get('things') or [] if known.get(t['kind'], (0, 0, 0, False))[3]}):
        g = ds.Shape()
        known[name][0](g)
        bad = ds.coplanar([(mat, [m['V'][q] for q in f]) for mat, m in g.by.items() for f in m['F']], 0.003)
        if bad:
            err.append(f'{name}: {len(bad)} pairs of faces in one plane, e.g. at {bad[0][2]}')
    return err
