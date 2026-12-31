"""The quarter in the game: builds build_kvartal.py with the options of the game and writes data/glb/kvartal.glb (raw; then
`tools/pack_glb.sh kvartal.glb`) and web/public/kvartal.json. It is a file of its own: k16.glb and k16_meta.json do not
change with the quarter, only their ground does (kv_site.py).

Run: Blender -b --factory-startup -P blender/export_kvartal.py

Nodes (Blender world = game x, -game z, game y): `solid__V<nn>_L<r>` (visible, collides), `deco__V<nn>_L<r>` (visible only),
`col__V` (collides only), `door_V<nn>_<i>`, `pane__v<i>` (web/src/kvartal.js gives the panes and the doors their numbers after those of
k16_meta.json). <nn> = the building, <r> = its storey: a cell for the culling.
kvartal.json: `parts` = the buildings with their frames (as house 20: origin x, y, z and turn `yaw`; the axes x and z of a
frame are the axes x and y of build_kvartal.py), rooms and plans; `zones` = the grids of the lamps (web/src/lights.js);
lamps, switches, panes and ladders.
"""
import json, math, os, sys
from collections import defaultdict
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import kv_lib, kv_site
kv_lib.BASE, kv_lib.GAME = kv_site.F1, True
import build_kvartal as K

TEX = os.path.join(HERE, 'tex')
# a material of the model -> the same material of k16.glb (the client takes it by its name)
SAME = dict(slab='curb', plinth='curb', post_conc='curb', door_in='door_white', stairpaint='stairpaint', parquet='parquet', linoleum='linoleum',
            tile_floor='tile_floor', terrazzo='terrazzo', whitewash='whitewash', plaster='plaster', tile='tile_wall', wp1='wallpaper',
            wphall='wallpaper_hall', kitpaint='kitchen_paint', door_flat='door_leather', wood='boards', wood_grey='boards', mesh='wt_mesh',
            steel_rust='wt_rust', tower_conc='wt_concrete', furn='furn_veneer', fabric='furn_fabric', bedding='furn_bedding', carpet='furn_carpet',
            carpet_wall='furn_carpet_wall', enamel='furn_enamel', ivy='moss', glass='glass')
# the texture of a material of k16.glb or of town_parts.glb (`k16_share`) in the colour of the model (`k16_tint`)
SHARE = {'town_wall_plaster.jpg': 'town_wall_plaster', 'town_wall_panel.jpg': 'town_wall_panel', 'town_wall_silicate.jpg': 'town_wall_silicate',
         'town_wall_brick.jpg': 'town_wall_brick', 'town_roof_slate.jpg': 'town_roof_slate', 'town_roof_metal.jpg': 'town_roof_metal',
         'town_roof_felt.jpg': 'town_roof_felt', 'paint.png': 'plaster', 'wallpaper.png': 'wallpaper', 'door_planks.jpg': 'door_planks',
         'wt_rust.jpg': 'wt_rust', 'wt_concrete.jpg': 'wt_concrete', 'wt_tank.jpg': 'wt_booth', 'porch.jpg': 'porch', 'dirt.jpg': 'dirt', 'wt_mesh.png': 'wt_mesh', 'k14_panel.png': 'k14_panel', 'asphalt.jpg': 'asphalt'}
SRC = {'wt_tank.jpg': 'wt_booth.jpg'}
SMALL = {'goods1', 'goods2', 'goods3', 'goods4', 'paper', 'casing', 'metal', 'black', 'screen', 'white', 'opal', 'coal'}      # hidden far away (main.js SMALL)
TREES = os.path.join(ROOT, 'data', 'yards.json')          # the trees of the yards (tools/extract_yards.py)
TREES2 = os.path.join(ROOT, 'data', 'selhoz.json')        # those of the yard of Selhoztekhnika (tools/extract_selhoz.py): after the others
KIND = dict(street='street', shade='abazhur', bulb='bulb_ceiling', tablet='plafond', tube='fluor_flat', bell='bell', wall='bulb_wall')
DOOR = dict(room='door', apt='apt_door', blast='door', shed='door', entrance='entrance', gate='gate', balcony='balcony')
srgb = lambda c: np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
hexc = lambda h: np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])

PAL = sorted(n for n, d in K.MAT.items() if not d[0] and n not in SAME and n != 'col')
CELL = {n: ((i % 8 + .5) / 8, (i // 8 + .5) / 8) for i, n in enumerate(PAL)}
assert len(PAL) <= 64


def target(n):
    """(name of the material in the GLB, uv of the palette or None)"""
    if n in SAME: return SAME[n], None
    if n in CELL: return ('kv_small' if n in SMALL else 'kv_metal' if K.MAT[n][4] >= .3 else 'kv_paint'), CELL[n]
    return 'kv_' + n, None


def image(name, a):
    im = bpy.data.images.new(name, a.shape[1], a.shape[0], alpha=False); im.pixels.foreach_set(np.dstack([a, np.ones(a.shape[:2])]).astype(np.float32).ravel()); im.pack(); return im


def bare(name):
    m = bpy.data.materials.new('k16_' + name); m.use_nodes = True; return m, m.node_tree, m.node_tree.nodes['Principled BSDF']


def materials(used):
    from kv_boulder import boulder
    M, mean = {}, {}
    pal = np.zeros((64, 64, 3))
    for n, (u, v) in CELL.items(): x, y = int(u * 8) * 8, int(v * 8) * 8; pal[y:y + 8, x:x + 8] = hexc(K.MAT[n][2])
    pim, bim = image('kv_palette', pal), image('kv_boulder', boulder())
    for n, (tex, _, tint, rough, metal) in K.MAT.items():
        name, cell = target(n)
        if name in M or n not in used or n == 'col': continue
        m, nt, bs = bare(name); M[name] = m
        if n in SAME: continue
        bs.inputs['Roughness'].default_value, bs.inputs['Metallic'].default_value = rough, metal
        if cell or n == 'boulder':
            t = nt.nodes.new('ShaderNodeTexImage'); t.image = pim if cell else bim; t.interpolation = 'Closest' if cell else 'Linear'; nt.links.new(t.outputs[0], bs.inputs['Base Color'])
            if cell: bs.inputs['Roughness'].default_value, bs.inputs['Metallic'].default_value = {'kv_metal': (.45, .55), 'kv_small': (.5, .05)}.get(name, (.6, 0))
        elif n == 'glass_dirty':
            bs.inputs['Base Color'].default_value = (.16, .17, .13, 1); bs.inputs['Alpha'].default_value = .5; bs.inputs['Roughness'].default_value = .3; m.surface_render_method = 'BLENDED'
            m.use_backface_culling = False
        else:
            src = SRC.get(tex, tex)
            if src not in mean:
                im = bpy.data.images.load(os.path.join(TEX, src)); px = np.empty(len(im.pixels), np.float32); im.pixels.foreach_get(px); mean[src] = srgb(px.reshape(-1, 4)[::7, :3]).mean(0); bpy.data.images.remove(im)
            m['k16_share'] = 'k16_' + SHARE[tex]
            m['k16_tint'] = [round(float(min(6, v)), 4) for v in srgb(hexc(tint)) / np.maximum(mean[src], .02)]
        m.use_backface_culling = n != 'glass_dirty'
    M['col'] = bpy.data.materials.new('k16_kv_col')
    return M


def obj(name, faces, M, matrix=None, props=None):
    """An object of the faces (points, uv, smooth, material); `matrix`: the points are already in its frame."""
    if not faces: return None
    v, f, uv, mi, sm, slots = [], [], [], [], [], {}
    for pts, u, smooth, n in faces:
        t, cell = ('col', None) if n == 'col' else target(n)
        f.append(range(len(v), len(v) + len(pts))); v += pts; uv += [cell] * len(pts) if cell else u; mi.append(slots.setdefault(t, len(slots))); sm.append(smooth)
    me = bpy.data.meshes.new(name); me.from_pydata(v, [], [list(q) for q in f])
    me.uv_layers.new(name='UVMap').data.foreach_set('uv', np.array(uv, np.float32).ravel()); me.polygons.foreach_set('material_index', mi); me.polygons.foreach_set('use_smooth', sm)
    for t in slots: me.materials.append(M[t])
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    if any(sm):
        import bmesh
        b = bmesh.new(); b.from_mesh(me); bmesh.ops.remove_doubles(b, verts=[q for q in b.verts if any(p.smooth for p in q.link_faces)], dist=2e-4); b.to_mesh(me); b.free(); me.set_sharp_from_angle(angle=math.radians(40))
    if matrix: o.matrix_world = matrix
    for k, q in (props or {}).items(): o[k] = q
    return o


def flat(mesh): return [(p, u, s, m) for m, fs in mesh.faces.items() for p, u, s in fs]


FONTS = ('/System/Library/Fonts/Supplemental/Arial Bold.ttf', '/usr/share/fonts/liberation/LiberationSans-Bold.ttf', '/usr/share/fonts/TTF/LiberationSans-Bold.ttf',
         '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf')      # Liberation Sans has the widths of Arial


def text_faces(b):
    out = []
    a, n = b.f.V((1, 0, 0)), b.f.V((0, 1, 0))
    todo = [(t, b.f.P(x, y, z), s, m, a, n) for t, x, y, z, s, m in getattr(b, 'texts', [])]
    for t, x, z, h, s, m, dx, dz in b.signs:                    # a board in the game frame along (dx, dz): the text on both sides
        L = math.hypot(dx, dz)
        for q in (1, -1): u, v = q * dx / L, q * dz / L; todo.append((t, (x - v * .025, -(z + u * .025), h), s, m, (u, -v, 0), (-v, -u, 0)))
    for t, at, s, m, a, n in todo:
        cu = bpy.data.curves.new('text', 'FONT'); cu.body, cu.size, cu.align_x, cu.align_y, cu.extrude, cu.resolution_u = t, s, 'CENTER', 'CENTER', .01, 2
        fnt = next((f for f in FONTS if os.path.exists(f)), None)
        if fnt: cu.font = bpy.data.fonts.load(fnt, check_existing=True)
        o = bpy.data.objects.new('text', cu); bpy.context.scene.collection.objects.link(o); bpy.context.view_layer.update()
        me = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        W = Matrix.Translation(at) @ Matrix(((a[0], 0, n[0]), (a[1], 0, n[1]), (0, 1, 0))).to_4x4()
        for p in me.polygons: out.append(([tuple(W @ me.vertices[i].co) for i in p.vertices], [(0, 0)] * len(p.vertices), False, m))
        bpy.data.objects.remove(o)
    return out


def levels(b):
    """The storeys of the plan: walls cut 1 m above the floor, rooms, coloured rectangles (as `levels` of k16_meta.json)."""
    out = []
    ext = b.extent or (b.rects and (min(r[0] for r in b.rects), min(r[1] for r in b.rects), max(r[2] for r in b.rects), max(r[3] for r in b.rects)))
    for i, f in enumerate(b.floors):
        z, top = f + 1.0, b.floors[i + 1] if i + 1 < len(b.floors) else 99
        walls, rooms, fills = [], [], []
        for along, c, t, a0, a1, z0, z1, holes in b.walls:
            if not z0 < z < z1: continue
            cuts = sorted({a0, a1, *[min(max(v, a0), a1) for h in holes if h[2] < z < h[3] for v in h[:2]]})
            for p, q in zip(cuts, cuts[1:]):
                if q - p > .02 and not any(h[0] < (p + q) / 2 < h[1] and h[2] < z < h[3] for h in holes): walls.append([round(v, 2) for v in ((p, c, q, c, t) if along == 'x' else (c, p, c, q, t))])
        for r in b.rooms:
            x0, y0, x1, y1 = r['rect']
            if not r['z'][0] - .3 < z < r['z'][1] or r['z'][0] >= top - .5: continue
            q = dict(X0=round(x0, 2), Y0=round(y0, 2), X1=round(x1, 2), Y1=round(y1, 2)); rooms.append(dict(name=r['name'], apt=r['flat'] or None, **q))
            n = r['name']; fills.append(dict(color='#cfe0ea' if 'Санузел' in n else '#f3e2b8' if 'Кухня' in n else '#e7d3c0' if n.startswith('Комната') else '#e4e4dc', **q))
        out.append(dict(z=f, rooms=rooms, fills=fills, walls=walls))
    return out, ext


def solids(b):
    """The solid parts of the walls for the broken edges of a hole (web/src/plans.js): [x0, y0, x1, y1, thickness, bottom, top, 1 = brick, 2 = boards]."""
    out = []
    for (along, c, t, a0, a1, z0, z1, holes), kind in zip(b.walls, b.kinds):
        k = 1 if 'brick' in kind else 2 if 'wood' in kind else 0
        A = sorted({a0, a1, *[min(max(v, a0), a1) for h in holes for v in h[:2]]})
        cols = []
        for p, q in zip(A, A[1:]):
            if q - p < .02: continue
            z, free = z0, []
            for h in sorted((h for h in holes if h[0] < (p + q) / 2 < h[1]), key=lambda h: h[2]):
                if h[2] - z > .05: free.append((z, h[2]))
                z = max(z, h[3])
            if z1 - z > .05: free.append((z, z1))
            if cols and cols[-1][2] == free and abs(cols[-1][1] - p) < 1e-6: cols[-1][1] = q
            else: cols.append([p, q, free])
        for p, q, free in cols:
            for lo, hi in free:
                if hi > b.cut + .05: out.append([round(v, 3) for v in (*((p, c, q, c) if along == 'x' else (c, p, c, q)), t, max(lo, b.cut), hi)] + [k])
    return out


def game_ground():
    """The ground of the game on the site (build_site.py `levels`), as an absolute height."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('build_k16', os.path.join(HERE, 'build_k16.py')); k16 = importlib.util.module_from_spec(spec); spec.loader.exec_module(k16)
    S = k16.SITE; S.levels(k16, k16.K18, k16.K14, k16.WT, k16.K22)
    return lambda x, z: float(S.height(x, z)) + kv_site.F1


def trees(ground):
    """The trees of the yards as rows of k16_meta.json `trees` with the name of the kind; `clear` = no random tree there."""
    import random
    src = json.load(open(TREES)); more = json.load(open(TREES2))
    def inside(ring, x, z):
        hit = False
        for (ax, az), (bx, bz) in zip(ring, ring[1:] + ring[:1]):
            if (az > z) != (bz > z) and x < ax + (z - az) / (bz - az) * (bx - ax): hit = not hit
        return hit
    # in the place of the second file its trees stand alone: the first one is older than the buildings there
    src = dict(clear=src['clear'] + more['clear'], trees=[t for t in src['trees'] if not any(inside(r, t[0], t[1]) for r in more['clear'])] + more['trees']); table = json.load(open(os.path.join(ROOT, 'web', 'public', 'trees', 'trees.json')))['kinds']; rnd = random.Random(2011); rows = []
    for x, z, h, c in src['trees']:
        pick = lambda *k: rnd.choices([n for n, _ in k], [w for _, w in k])[0]
        n = {'w': 'willow', 'b': 'birch', 'm': 'maple', 'e': 'spruce', 'l': 'linden', 's': pick(('lilac', 5), ('sallow', 3), ('cherry', 2), ('rowan', 1))}.get(c) or (pick(('linden', 5), ('maple', 4), ('birch', 1)) if h > 9 else pick(('maple', 3), ('rowan', 2), ('cherry', 3), ('boxelder', 2)))
        rows.append([n, x, round(ground(x, z) - kv_site.F1 - .1, 2), z, round(rnd.uniform(0, 6.283), 3), round(min(1.7, max(.35, h / table[n]['h'])), 3)])
    return dict(clear=src['clear'], list=rows)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ground = game_ground()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    made = K.build_all(kv_site.ground, ground)
    M = materials({m for b in made for q in [b.m, b.d, *[d['mesh'] for d in b.doors if d['mesh']]] for m in q.faces} | {'glass', 'glass_dirty', 'letters'})
    parts, zones, lamps, switches, panes, ladders, col, solid = [], [], [], [], [], [], [], []
    doors, tris = 0, 0
    r3 = lambda *v: [round(float(q), 3) for q in v]
    for bi, b in enumerate(made):
        cut = b.zones[0][4][0] if b.zones and b.zones[0][4] else 1e9
        zb = b.f.g - kv_lib.BASE
        yaw = -math.atan2(b.f.s, b.f.c)
        for base, faces in (('solid', flat(b.m)), ('deco', flat(b.d) + text_faces(b))):
            cells = defaultdict(list)
            for q in faces: cells[int(sum(p[2] for p in q[0]) / len(q[0]) - zb > cut)].append(q)
            for r, fs in sorted(cells.items()): obj(f'{base}__V{bi:02d}_L{r}', fs, M); tris += sum(len(q[0]) - 2 for q in fs)
        col += flat(b.col); solid += flat(b.m)
        lv, ext = levels(b)
        parts.append(dict(id=b.name, title=b.title, x=b.f.cx, y=round(zb, 3), z=b.f.cz, yaw=round(yaw, 6), rects=[r3(*r) for r in b.rects], levels=lv, extent=ext and r3(*ext)))
        if b.cut is not None: parts[-1]['cut'] = dict(floor=b.cut, keep=[r3(*r) for r in b.keep], slabs=[r3(*r) for r in b.slabs], walls=solids(b))
        if b.yard: parts[-1].update(yard=True, box=r3(*(f(p[i] for m in (b.m, b.d) for fs in m.faces.values() for q in fs for p in q[0]) * (1 if i == 0 else -1) for f, i in ((min, 0), (max, 1), (max, 0), (min, 1)))))
        if b.near is not None: parts[-1]['near'] = b.near
        # doors
        rot = Matrix([[*q] for q in zip(b.f.V((1, 0, 0)), b.f.V((0, 1, 0)), (0, 0, 1))])
        names = {}
        for i, d in enumerate(b.doors):
            if not d['mesh']: continue
            x, y = (d['a'], d['c']) if d['along'] == 'x' else (d['c'], d['a'])
            u = rot @ Vector((d['dir'], 0, 0) if d['along'] == 'x' else (0, d['dir'], 0)); s = rot @ Vector((0, d['swing'], 0) if d['along'] == 'x' else (d['swing'], 0, 0))
            mt = Matrix.Translation(b.f.P(x, y, d['z'])) @ Matrix(((u.x, -u.y, 0), (u.y, u.x, 0), (0, 0, 1))).to_4x4()
            fs = flat(d['mesh']) + flat(b.m.__class__(b.m.tile))
            o = obj(f'door_V{bi:02d}_{i:03d}', fs, M, mt, dict(open=math.copysign(math.pi / 2 * .94, u.x * s.y - u.y * s.x), kind=DOOR[d['kind']], n=doors, **({} if d['kind'] == 'room' else {'fixed': 1}))); doors += 1
            if d['pane']:
                q = [(p[0], 0.0, p[2]) for p in d['pane']]; pane(panes, q, 'glass', M, o)
        for q, g in b.panes: pane(panes, q, g, M)
        # lamps: the room of a lamp, its switch
        inroom = lambda r, x, y, z: r['rect'][0] - .05 < x < r['rect'][2] + .05 and r['rect'][1] - .05 < y < r['rect'][3] + .05 and r['z'][0] - .1 < z < r['z'][1] + .4
        area = lambda r: (r['rect'][2] - r['rect'][0]) * (r['rect'][3] - r['rect'][1])
        rooms = sorted(b.rooms, key=area); first, sfirst = len(lamps), len(switches)
        def room_of(x, y, z): return next((i for i, r in enumerate(rooms) if inroom(r, x, y, z)), -1)
        for l in b.lamps:
            k = room_of(l['x'], l['y'], l['z'] - .1); r = rooms[k] if k >= 0 else None; px, py, pz = b.f.P(l['x'], l['y'], l['z'] - (.44 if l['kind'] == 'bell' else 0))
            zi = next((j for j, z in enumerate(b.zones) if z[0] - .01 < l['x'] < z[2] + .01 and z[1] - .01 < l['y'] < z[3] + .01), -1)
            out = r is None; ry = yaw
            if l['kind'] == 'wall': n = b.f.V((0, -1, 0)); ry = math.atan2(n[0], -n[1])
            ry = l.get('turn', ry)
            row = 0 if zi < 0 else sum(l['z'] - .15 > c for c in b.zones[zi][4])
            lamps.append(dict(k=('bulkhead' if out and l['kind'] == 'tablet' else KIND[l['kind']]), p=r3(px, pz, -py), r=round(ry, 5), lvl='B1' if b.name == 'BUNKER' else f'L{row}', apt=(r and r['flat']) or None, name=r['name'] if r else l['room'], rooms=[], sw=-1,
                              **({} if out else dict(size=r3(r['rect'][2] - r['rect'][0], r['rect'][3] - r['rect'][1]))), **({'out': True} if out else {}), _=(bi, zi, k, l['x'], l['y'], l['z'])))
        for s in b.switches:
            own = first + s['lamp'] if 'lamp' in s else None; n = b.f.V((*s['n'], 0)); pt = b.f.P(s['x'], s['y'], s['z'])
            if s['room'] == '*': ids = [i for i in range(first, len(lamps)) if lamps[i]['sw'] < 0]
            else:
                k = lamps[own]['_'][2] if own is not None else room_of(s['x'] + s['n'][0] * .3, s['y'] + s['n'][1] * .3, s['z'])
                ids = [i for i in range(first, len(lamps)) if lamps[i]['sw'] < 0 and (i == own or (k >= 0 and lamps[i]['_'][2] == k and not any('lamp' in t and first + t['lamp'] == i for t in b.switches)))]
            ids += [first + j for j in s.get('also', []) if lamps[first + j]['sw'] < 0 and first + j not in ids]   # lamps of other rooms on the same switch
            assert ids, (b.name, s)
            for i in ids: lamps[i]['sw'] = len(switches)
            switches.append(dict(p=r3(pt[0], pt[2], -pt[1]), r=round(math.atan2(n[0], -n[1]), 5), lamps=ids))
        # the lamp grids: the rooms of each zone with their lamps
        for j, (x0, y0, x1, y1, cuts, cell) in enumerate(b.zones):
            rs = []
            for i, r in enumerate(rooms):
                q = r['rect']; cx, cy = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2
                if not (x0 < cx < x1 and y0 < cy < y1): continue
                ids = [k for k in range(first, len(lamps)) if lamps[k]['_'][2] == i]
                if not ids and r['name'].startswith('Сарай'): ids = [first]
                if not ids and r['flat']: ids = [k for k in range(first, len(lamps)) if lamps[k]['apt'] == r['flat'] and lamps[k]['name'] == r['name']]      # the second rectangle of a room
                if r['name'] in ('Лестница', 'Площадка') and b.name[0] == 'H' or r['name'] == 'Лестница': ids = [k for k in range(first, len(lamps)) if lamps[k]['_'][2] >= 0 and rooms[lamps[k]['_'][2]]['name'] in ('Лестница', 'Площадка') and lamps[k]['_'][1] == j]
                if not ids: print('KV dark room', b.name, r['name']); continue
                rs.append(dict(r=r3(*q), z=r3(*r['z']), l=ids))
            zones.append(dict(part=bi, box=r3(x0, y0, x1, y1), cuts=cuts, cell=cell, rooms=rs, top=round(max(r['z'][1] for r in rooms) + .35, 2)))
        for l in b.ladders:
            if not l['title']: continue
            nx, ny = -l['look'][0], -l['look'][1]; o, w, d = l.get('off', .18), .3, .62
            q = [(l['x'] - ny * s + nx * e, l['y'] + nx * s + ny * e) for s in (-w, w) for e in (o, o + d)]
            ladders.append(dict(part=bi, X0=round(min(p[0] for p in q), 3), X1=round(max(p[0] for p in q), 3), Y0=round(min(p[1] for p in q), 3), Y1=round(max(p[1] for p in q), 3), Z0=l['z0'], Z1=l['z1'] + .45, look=round(math.atan2(-l['look'][0], -l['look'][1]), 5), title=l['title']))
    obj('col__V', col, M)
    # the sky factor of the room of each lamp (build_k16.py sky_factors): the model alone, without the ground
    vs, ps = [], []
    for pts, *_ in solid: ps.append(range(len(vs), len(vs) + len(pts))); vs += pts
    bvh = BVHTree.FromPolygons(vs, [list(p) for p in ps]); dirs = []
    for k in range(32): z = 1 - (k + .5) / 32; a = k * 2.399963; q = math.sqrt(1 - z * z); dirs.append(Vector((q * math.cos(a), q * math.sin(a), z)))
    for l in lamps:
        bi, zi, k, x, y, z = l.pop('_')
        if k < 0: continue
        b = made[bi]; r = sorted(b.rooms, key=lambda r: (r['rect'][2] - r['rect'][0]) * (r['rect'][3] - r['rect'][1]))[k]; q = r['rect']; n0, n1 = min(8, max(1, round(q[2] - q[0]))), min(8, max(1, round(q[3] - q[1]))); free = tot = 0
        for i in range(n0):
            for j in range(n1):
                o = Vector(b.f.P(q[0] + (i + .5) * (q[2] - q[0]) / n0, q[1] + (j + .5) * (q[3] - q[1]) / n1, r['z'][0] + 1.2))
                for d in dirs: tot += 1; free += bvh.ray_cast(o, d, 300)[0] is None
        l['sky'] = round(min(1, .12 + 4 * free / tot), 2)
    meta = dict(name='Квартал у Jubilejas iela', parts=parts, zones=zones, lamps=lamps, switches=switches, panes=panes, ladders=ladders, trees=trees(ground),
                houses=dict(key='KV', doors=doors, panes=len(panes), lamps=len(lamps), switches=len(switches), panels=0, meters=0, curtains=0))
    json.dump(meta, open(os.path.join(ROOT, 'web', 'public', 'kvartal.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    os.makedirs(os.path.join(ROOT, 'data', 'glb'), exist_ok=True); out = os.path.join(ROOT, 'data', 'glb', 'kvartal.glb')
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=False, export_extras=True, export_yup=True, export_apply=False, export_cameras=False, export_lights=False)
    print(f'KV {len(made)} buildings, {tris} triangles, {doors} doors, {len(panes)} panes, {len(lamps)} lamps, {len(switches)} switches, {len(ladders)} ladders, {len(zones)} zones -> {out} {os.path.getsize(out) // 1024} KiB')


def pane(panes, q, g, M, door=None):
    """A breakable pane as in build_k16.py `pane_meta`: corner o, edge u (along the sill), edge v (up)."""
    conv = lambda p: [round(p[0], 4), round(p[2], 4), round(-p[1], 4)]
    o, u, v = conv(q[0]), [q[1][i] - q[0][i] for i in range(3)], [q[3][i] - q[0][i] for i in range(3)]
    ob = obj(f'pane__v{len(panes)}', [(q, [(0, 0), (1, 0), (1, 1), (0, 1)], False, g)], M)
    if door: ob.parent = door
    panes.append(dict(o=o, u=conv(u), v=conv(v), m=target(g)[0], door=door.name if door else None, uv=[0, 1]))


if __name__ == '__main__':
    main()
