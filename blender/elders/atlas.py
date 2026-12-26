"""Two atlases for an old person: A = the skin, the eyes and what is on the head, B = the clothes. The build of the game keeps
256 px of each (web/sharedTextures.js), so the face takes the largest part of A. Makes the near mesh, its UV and the maps for
paint.py."""
import json
import math
import os

import bmesh
import bpy
import numpy as np
from bpy_extras import mesh_utils

import build_chars as C
from zombies.bake import device, materials, part_of, shoot
from zombies.human import get_co, get_weights, log
from zombies.stage import decimate, tidy

from .body import CACHE

RES = 2048
# texel density against the area of the skin; the head and the hands count more
DENSITY = {'eyes': 3.6, 'glasses': .6, 'scarf': .85, 'cap': .95, 'hat': .95, 'hairshell': 1.05, 'beard': 1.0, 'bun': 1.0, 'buttons': 1.2, 'skirt': .75, 'trousers': .7, 'boots': .85,
           'collar': 1.2, 'shawl': 1.1}
ON_HEAD = ('scarf', 'cap', 'hat', 'hairshell', 'bun', 'beard', 'glasses')
GROUP = lambda k: 'skin' if k == 'body' else 'eyes' if k == 'eyes' else 'head' if k in ON_HEAD else 'cloth'
SHEET = lambda k: 'B' if GROUP(k) == 'cloth' else 'A'
HEAD, HAND, LEG = 3.0, 1.35, .4


def low(st):
    """The near level: every part cut to its number of triangles, without the skin under the clothes, in one mesh."""
    budget = st.look['budget']
    st.order = [k for k in st.parts if st.show[k]]
    out = []
    for i, k in enumerate(st.order):
        src = st.parts[k]
        ob = src.copy()
        ob.data = src.data.copy()
        bpy.context.scene.collection.objects.link(ob)
        drop = st.covered() if k == 'body' else np.zeros(len(st.co[k]), bool)
        for fn in st.hide.get(k, ()) if k != 'body' else ():
            drop |= fn(st.co[k])
        if drop.any():
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            bm.verts.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(drop[v.index] for v in f.verts)], context='FACES')
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
            bm.to_mesh(ob.data)
            bm.free()
        weight = None
        if k == 'body':
            W = get_weights(ob, st.bones)
            pick = lambda *n: sum(W[:, j] for j, b in enumerate(st.bones) if b.startswith(n))
            weight = np.clip(pick('head') * .85 + pick('hand', 'thumb', 'index', 'middle', 'ring', 'pinky') * .55, 0, .85)
        decimate(ob, budget.get(k, 1500), weight)
        a = ob.data.attributes.new('part', 'INT', 'FACE')
        a.data.foreach_set('value', np.full(len(ob.data.polygons), i, np.int32))
        for n in [n.name for n in ob.data.attributes if n.name in ('mask', 'extra', 'sharp_edge', 'sharp_face')]:
            ob.data.attributes.remove(ob.data.attributes[n])
        ob.data.uv_layers[0].name = 'UVMap'
        ob.data.materials.clear()
        out.append(ob)
        log(st.look['id'], k, 'tris', C.tri_count(ob))
    C.activate(out, out[0])
    bpy.ops.object.join()
    ob = out[0]
    ob.name = ob.data.name = 'low_' + st.look['id']
    ob.data.shade_smooth()
    tidy(ob)
    C.weights_cleanup(ob)
    part = part_of(ob.data)
    sheets = {}
    for s in 'AB':
        o = ob.copy()
        o.data = ob.data.copy()
        bpy.context.scene.collection.objects.link(o)
        only(o, [i for i, k in enumerate(st.order) if SHEET(k) == s], part)
        sheets[s] = o
    bpy.data.objects.remove(ob, do_unlink=True)
    return sheets


def only(ob, parts, part):
    """Keeps the faces of these parts."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if part[f.index] not in parts], context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()


def pack(ob, st):
    me = ob.data
    part = part_of(me)
    uv = np.zeros(len(me.loops) * 2, np.float32)
    lay = me.uv_layers[0]
    lay.data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2).astype(np.float64)
    W = get_weights(ob, st.bones)
    of = lambda *n: sum(W[:, i] for i, b in enumerate(st.bones) if b.startswith(n))
    head, hands, legs = of('head'), of('hand', 'thumb', 'index', 'middle', 'ring', 'pinky'), of('calf', 'thigh', 'foot', 'ball')
    lv = np.zeros(len(me.loops), np.int32)
    me.loops.foreach_get('vertex_index', lv)
    for no, isl in enumerate(mesh_utils.mesh_linked_uv_islands(me)):
        loops = np.concatenate([np.arange(me.polygons[f].loop_start, me.polygons[f].loop_start + me.polygons[f].loop_total) for f in isl])
        a3 = sum(me.polygons[f].area for f in isl)
        p = uv[loops].reshape(-1, 3, 2)
        d = p - p[:, :1]
        a2 = np.abs(d[:, 1, 0] * d[:, 2, 1] - d[:, 1, 1] * d[:, 2, 0]).sum() / 2
        name = st.order[part[isl[0]]]
        k = DENSITY.get(name, 1.0)
        if st.kind[name] == 'skin':
            v = lv[loops]
            k = 1 + (HEAD - 1) * head[v].mean() + (HAND - 1) * hands[v].mean() + (LEG - 1) * legs[v].mean()
        s = math.sqrt(a3 / a2) * k if a2 > 1e-12 else 1.0
        c = uv[loops].mean(0)
        uv[loops] = (uv[loops] - c) * s + (no * 4 + 40, 40)
    lay.data.foreach_set('uv', uv.astype(np.float32).ravel())
    C.activate([ob])
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=True, rotate_method='CARDINAL', scale=True, margin_method='FRACTION', margin=11.0 / RES, shape_method='CONCAVE')
    bpy.ops.object.mode_set(mode='OBJECT')


def bake(ob, st, sheet):
    log('bake on', device(), sheet)
    scn = bpy.context.scene
    scn.world = scn.world or bpy.data.worlds.new('w')
    scn.world.light_settings.distance = .10
    mats = materials()
    img = bpy.data.images.new('bake', RES, RES, alpha=False, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'
    lm = bpy.data.materials.new('low')
    t = lm.node_tree.nodes.new('ShaderNodeTexImage')
    t.image = img
    lm.node_tree.nodes.active = t
    part = part_of(ob.data)
    maps = dict(part=np.full((RES, RES), -1, np.int8), pos=np.zeros((RES, RES, 3), np.float32), uv=np.zeros((RES, RES, 2), np.float32),
                nrm=np.zeros((RES, RES, 3), np.float32), ao=np.ones((RES, RES), np.float32))
    ob.hide_render = True
    for o in bpy.context.scene.objects:
        o.hide_render = True
    for k in st.order:
        st.parts[k].hide_render = False
    ray = {'body': .010, 'eyes': .003, 'buttons': .002, 'glasses': .0012, 'cap': .004, 'scarf': .004, 'hat': .006, 'collar': .005, 'bun': .006, 'shawl': .007, 'apron': .005, 'hairshell': .005, 'beard': .006}
    for i, k in enumerate(st.order):
        if SHEET(k) != sheet:
            continue
        high = st.parts[k]
        lo = ob.copy()
        lo.data = ob.data.copy()
        bpy.context.scene.collection.objects.link(lo)
        lo.hide_render = False
        only(lo, [i], part)
        lo.data.materials.clear()
        lo.data.materials.append(lm)
        r = ray.get(k, .009)
        pos = shoot(lo, high, img, 'EMIT', mats['pos'], r)
        on = pos[..., 0] > 5
        maps['part'][on] = i
        maps['pos'][on] = pos[on] - 10
        maps['uv'][on] = shoot(lo, high, img, 'EMIT', mats['uv'], r)[on][:, :2]
        maps['nrm'][on] = shoot(lo, high, img, 'NORMAL', mats['plain'], r)[on]
        maps['ao'][on] = shoot(lo, high, img, 'AO', mats['plain'], r)[on][:, 0]
        bpy.data.objects.remove(lo, do_unlink=True)
    log(st.look['id'], 'atlas', sheet, 'used', round(float((maps['part'] >= 0).mean()), 2))
    return maps


def arrays(ob, st):
    """{mesh: points, normals, uv, triangles, weights} of the near mesh of one atlas."""
    me = ob.data
    part = part_of(me)
    W = get_weights(ob, st.bones)
    co = get_co(ob)
    nr = np.zeros(len(co) * 3, np.float32)
    me.vertices.foreach_get('normal', nr)
    nr = nr.reshape(-1, 3)
    lv = np.zeros(len(me.loops), np.int32)
    me.loops.foreach_get('vertex_index', lv)
    uv = np.zeros(len(me.loops) * 2, np.float32)
    me.uv_layers[0].data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2)
    tri = np.arange(len(lv)).reshape(-1, 3)
    out = {}
    for g in ('skin', 'head', 'eyes', 'cloth'):
        f = tri[np.isin(part, [i for i, k in enumerate(st.order) if GROUP(k) == g])]
        if not len(f):
            continue
        key = np.c_[lv[f.ravel()], np.round(uv[f.ravel()] * 65536).astype(int)]
        u, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        i = f.ravel()[first]
        out[g] = dict(p=co[lv[i]], n=nr[lv[i]], uv=uv[i], f=inv.reshape(-1, 3), w=W[lv[i]])
    return out


def save(st, sheets):
    """`sheets` = {atlas: (near mesh, maps)}."""
    i = st.look['id']
    d = {}
    for ob, _ in sheets.values():
        d.update(arrays(ob, st))
    h = {k: [] for k in ('p', 'n', 'uv', 'f', 'w')}
    n = 0
    for c in st.hair:
        for k in h:
            h[k].append(c[k] + n if k == 'f' else c[k])
        n += len(c['p'])
    d['hair'] = {k: np.concatenate(v) for k, v in h.items()}
    np.savez_compressed(os.path.join(CACHE, f'{i}_mesh.npz'), **{f'{g}_{k}': v.astype(np.float32) if v.dtype.kind == 'f' else v for g, x in d.items() for k, v in x.items()})
    for s, (_, maps) in sheets.items():
        np.savez_compressed(os.path.join(CACHE, f'{i}_maps{s}.npz'), **{k: v.astype(np.float16) if v.dtype == np.float32 and k != 'pos' else v for k, v in maps.items()})
    H = st.H
    info = dict(id=i, order=st.order, files={k: st.files.get(k) for k in ('body', 'eyes')}, S=st.S, seed=st.look['seed'], face=st.marks_of_face(), bones=st.bones,
                H={k: list(map(float, v)) for k, v in H.items()}, eye={k: v.tolist() for k, v in st.eye.items()}, er=st.er, lips=st.lips.tolist(), nose=st.nose.tolist(), chin=st.chin.tolist(),
                hair=st.look['hair'], hat=getattr(st, 'hat_line', None), bun=st.bun_at.tolist() if hasattr(st, 'bun_at') else None, body=st.look['body'], no=st.look['no'],
                boot=float(get_co(st.parts['boots'])[:, 2].max()))
    with open(os.path.join(CACHE, f'{i}.json'), 'w') as f:
        json.dump(info, f)
    log(i, {g: (len(x['p']), len(x['f'])) for g, x in d.items()})
