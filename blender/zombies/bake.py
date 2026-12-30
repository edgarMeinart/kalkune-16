"""One atlas per zombie: packs the UV of the near level, makes the far levels and bakes from the fine meshes what paint.py
needs: place, UV of the source texture, masks, normals, occlusion, the number of the part."""
import json
import math
import os

import bmesh
import bpy
import numpy as np
from bpy_extras import mesh_utils

import build_chars as C
from .human import CACHE, get_weights, log
from .stage import decimate, islands, tidy

EMIT = ('pos', 'uv', 'mask', 'extra')


def part_of(me):
    a = np.zeros(len(me.polygons), np.int32)
    me.attributes['part'].data.foreach_get('value', a)
    return a


def pack(ob, st, res):
    """Texel density by the worth of a part, the UV of an island keep their direction (the normal maps of the source
    textures stay right)."""
    me = ob.data
    part = part_of(me)
    uv = np.zeros(len(me.loops) * 2, np.float32)
    lay = me.uv_layers[0]
    lay.data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2).astype(np.float64)
    co = C.mesh_co(ob)
    head = np.zeros(len(co))
    W = get_weights(ob, st.bones)
    head = W[:, st.bones.index('head')]
    hands = sum(W[:, i] for i, b in enumerate(st.bones) if b.startswith(('hand', 'thumb', 'index', 'middle', 'ring', 'pinky')))
    lv = np.zeros(len(me.loops), np.int32)
    me.loops.foreach_get('vertex_index', lv)
    for no, isl in enumerate(mesh_utils.mesh_linked_uv_islands(me)):
        loops = np.concatenate([np.arange(me.polygons[f].loop_start, me.polygons[f].loop_start + me.polygons[f].loop_total)
                                for f in isl])
        a3 = sum(me.polygons[f].area for f in isl)
        p = uv[loops].reshape(-1, 3, 2)
        a2 = np.abs(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])).sum() / 2
        name = st.order[part[isl[0]]]
        kd = st.kind[name]
        k = {'eyes': 2.6, 'teeth': 1.0, 'tongue': 0.8, 'locks': 0.45, 'shoes': 0.75, 'flesh': 1.0, 'bone': 1.0,
             'gown': 0.8}.get(kd, 1.0)
        if kd == 'skin':
            vs = lv[loops]
            k = 1 + 0.9 * head[vs].mean() + 0.25 * hands[vs].mean()
        k *= st.look.get('density', {}).get(name, 1)
        s = math.sqrt(a3 / a2) * k if a2 > 1e-10 else 1.0
        if kd == 'locks':       # the strands share 8 places: the same size for all
            s = np.clip(st.lock_len[name] * 2.4, .115, .265)
        c = uv[loops].mean(0)
        uv[loops] = c + (uv[loops] - c) * s
        if kd != 'locks':       # only the strands may share a place (merge_overlap)
            uv[loops] += (no * 4 + 40, 40)
    lay.data.foreach_set('uv', uv.astype(np.float32).ravel())
    C.activate([ob])
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=False, scale=True, merge_overlap=True, margin_method='FRACTION', margin=3.0 / res, shape_method='CONCAVE')
    bpy.ops.object.mode_set(mode='OBJECT')
    # A ray from a lock can land on its neighbour, sampling a completely
    # different strand. Paint each shared rectangular island in its own UV.
    st.combs = {}
    part = part_of(me)
    uv = np.empty((len(me.loops), 2), np.float32)
    me.uv_layers[0].data.foreach_get('uv', uv.ravel())
    for island in mesh_utils.mesh_linked_uv_islands(me):
        name = st.order[part[island[0]]]
        if st.kind[name] != 'locks':
            continue
        coords = uv[[j for i in island for j in me.polygons[i].loop_indices]]
        rect = tuple(np.rint(np.r_[coords.min(0), coords.max(0)] * res - .5).astype(int))
        st.combs.setdefault(name, set()).add(rect)


def device():
    scn = bpy.context.scene
    scn.render.engine = 'CYCLES'
    pref = bpy.context.preferences.addons['cycles'].preferences
    for t in ('OPTIX', 'CUDA'):
        try:
            pref.compute_device_type = t
            pref.get_devices()
            if any(d.type == t for d in pref.devices):
                for d in pref.devices:
                    d.use = d.type == t
                scn.cycles.device = 'GPU'
                return t
        except TypeError:
            pass
    scn.cycles.device = 'CPU'
    return 'CPU'


def materials():
    """{what: material of the fine mesh} for the emission bakes."""
    out = {}
    for what in EMIT:
        m = bpy.data.materials.new('bake_' + what)
        nt = m.node_tree
        nt.nodes.clear()
        o = nt.nodes.new('ShaderNodeOutputMaterial')
        e = nt.nodes.new('ShaderNodeEmission')
        nt.links.new(e.outputs[0], o.inputs[0])
        if what == 'pos':
            g = nt.nodes.new('ShaderNodeNewGeometry')
            add = nt.nodes.new('ShaderNodeVectorMath')
            add.operation = 'ADD'
            add.inputs[1].default_value = (10, 10, 10)
            nt.links.new(g.outputs['Position'], add.inputs[0])
            nt.links.new(add.outputs[0], e.inputs['Color'])
        elif what == 'uv':
            g = nt.nodes.new('ShaderNodeUVMap')
            nt.links.new(g.outputs[0], e.inputs['Color'])
        else:
            g = nt.nodes.new('ShaderNodeAttribute')
            g.attribute_name = 'mask' if what == 'mask' else 'extra'
            nt.links.new(g.outputs['Color'], e.inputs['Color'])
        out[what] = m
    m = bpy.data.materials.new('bake_plain')
    out['plain'] = m
    return out


def shoot(low, high, img, kind, mat, ray):
    scn = bpy.context.scene
    if high:
        high.data.materials.clear()
        high.data.materials.append(mat)
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    high.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    b = scn.render.bake
    b.use_selected_to_active, b.use_clear, b.margin = True, True, 0
    b.cage_extrusion, b.max_ray_distance = ray, ray * 2.5
    b.normal_space = 'TANGENT'
    scn.cycles.samples = {'AO': 48, 'NORMAL': 8}.get(kind, 4)
    scn.cycles.use_denoising = False
    bpy.ops.object.bake(type=kind)
    px = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(px)
    return px.reshape(img.size[1], img.size[0], 4)[..., :3].copy()


def bake(ob, st, res):
    """Returns the maps of the atlas {name: array}."""
    log('bake on', device())
    scn = bpy.context.scene
    scn.world = scn.world or bpy.data.worlds.new('w')
    scn.world.light_settings.distance = 0.12
    mats = materials()
    img = bpy.data.images.new('bake', res, res, alpha=False, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'
    lm = bpy.data.materials.new('low')
    t = lm.node_tree.nodes.new('ShaderNodeTexImage')
    t.image = img
    lm.node_tree.nodes.active = t
    part = part_of(ob.data)
    maps = dict(part=np.full((res, res), -1, np.int8), pos=np.zeros((res, res, 3), np.float32),
                uv=np.zeros((res, res, 2), np.float32), mask=np.zeros((res, res, 4), np.float32),
                nrm=np.zeros((res, res, 3), np.float32), ao=np.zeros((res, res), np.float32))
    ob.hide_render = True
    for k in st.order:
        if st.kind[k] in ('cloth', 'gown'):
            st.cut(k, st.m[k][:, 2] > .02)
    for k, o in st.parts.items():
        o.hide_render = not st.show[k]
    for i, k in enumerate(st.order):
        if k in st.combs:
            for j, (x, y, right, top) in enumerate(sorted(st.combs[k])):
                if right <= x or top <= y:
                    continue
                v, u = np.mgrid[y:top + 1, x:right + 1]
                maps['part'][v, u] = i
                maps['uv'][v, u, 0] = j * 1.5 + (u - x) / (right - x)
                maps['uv'][v, u, 1] = (v - y) / (top - y)
                maps['mask'][v, u, 2] = 1
            continue
        high = st.parts[k]
        st.store(k)
        a = high.data.attributes.get('extra') or high.data.attributes.new('extra', 'FLOAT_COLOR', 'POINT')
        x = np.zeros((len(st.m[k]), 4), np.float32)
        x[:, 0], x[:, 1] = np.maximum(st.m[k][:, 3], 0), np.maximum(-st.m[k][:, 3], 0)      # dark, bare bone
        a.data.foreach_set('color', x.ravel())
        low = ob.copy()
        low.data = ob.data.copy()
        bpy.context.scene.collection.objects.link(low)
        low.hide_render = False
        bm = bmesh.new()
        bm.from_mesh(low.data)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if part[f.index] != i], context='FACES')
        bm.to_mesh(low.data)
        bm.free()
        low.data.materials.clear()
        low.data.materials.append(lm)
        ray = {'skin': 0.012, 'eyes': 0.003, 'teeth': 0.004, 'tongue': 0.004, 'locks': 0.0015, 'flesh': 0.006,
               'bone': 0.004}.get(st.kind[k], 0.01)
        pos = shoot(low, high, img, 'EMIT', mats['pos'], ray)
        on = pos[..., 0] > 5
        maps['part'][on] = i
        maps['pos'][on] = pos[on] - 10
        maps['uv'][on] = shoot(low, high, img, 'EMIT', mats['uv'], ray)[on][:, :2]
        maps['mask'][on, :3] = shoot(low, high, img, 'EMIT', mats['mask'], ray)[on]
        x = shoot(low, high, img, 'EMIT', mats['extra'], ray)[on]
        maps['mask'][on, 3] = x[:, 0] - x[:, 1]
        maps['nrm'][on] = shoot(low, high, img, 'NORMAL', mats['plain'], ray)[on]
        maps['ao'][on] = shoot(low, high, img, 'AO', mats['plain'], ray)[on][:, 0]
        bpy.data.objects.remove(low, do_unlink=True)
    log(st.look['id'], 'atlas used', round(float((maps['part'] >= 0).mean()), 2))
    return maps


def thin_locks(ob, st, far):
    """Keep complete tufts around the outline instead of collapsing every tuft to dust."""
    parts = {j for j, k in enumerate(st.order) if st.kind[k] == 'locks'}
    if not parts:
        return
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    part = bm.faces.layers.int['part']
    groups = [g for g in islands(ob.data) if bm.verts[g[0]].link_faces and bm.verts[g[0]].link_faces[0][part] in parts]
    if groups:
        pos = np.array([v.co[:] for v in bm.verts])
        # Farthest point sampling keeps the fringe, temples and crown.
        points = np.array([pos[g].mean(0) for g in groups])
        d = np.full(len(groups), np.inf)
        chosen = set()
        j = int(points[:, 2].argmax())
        limit = (125 if far else 420) * max(1, len(parts))
        full = st.look.get('full_fringe', False)
        if full:
            limit = 484 if far else 1340
        while limit > 0 and j not in chosen:
            chosen.add(j)
            limit -= len(groups[j]) + 4
            d = np.minimum(d, np.linalg.norm(points - points[j], axis=1))
            j = int(d.argmax())
        if full:
            # Replace adjacent strands with one thicker bundle. The two
            # vertices at each knot share the original centreline and UVs.
            # Only long strips have these paired rings. Leave short tufts alone.
            for j in chosen:
                g = groups[j]
                if len(g) < 12 or len(g) % 2:
                    continue
                ends = pos[g].reshape(-1, 2, 3)
                centre = ends.mean(1, keepdims=True)
                radius = ends - centre
                if np.max(np.linalg.norm(radius, axis=2)) > .022:
                    continue
                width = np.linspace(1., 3.9 if far else 2.45, len(ends))
                wider = centre + radius * width[:, None, None]
                for vertex, point in zip(g, wider.reshape(-1, 3)):
                    bm.verts[vertex].co = point
        drop = [bm.verts[i] for j, g in enumerate(groups) if j not in chosen for i in g]
        bmesh.ops.delete(bm, geom=drop, context='VERTS')
        bm.to_mesh(ob.data)
    bm.free()


def preserve(o, st, level):
    """Reserve the exact triangles of small disconnected silhouette pieces.

    A weighted collapse can still erase a long slender island entirely.
    Split complete islands, keep their original UVs and weights, and
    deduct the reserved triangles from the target before simplification.
    """
    names = st.look.get('silhouette', ((), ()))[level]
    if not names:
        return None
    ids = {st.order.index(name) for name in names}
    pins = o.copy()
    pins.data = o.data.copy()
    bpy.context.scene.collection.objects.link(pins)
    for obj, remove in ((o, True), (pins, False)):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        attr = bm.faces.layers.int['part']
        drop = [v for v in bm.verts if not v.link_faces or (v.link_faces[0][attr] in ids) == remove]
        bmesh.ops.delete(bm, geom=drop, context='VERTS')
        bm.to_mesh(obj.data)
        bm.free()
    return pins


def levels(ob, tris, st=None):
    out = [ob]
    for i, t in enumerate(tris):
        o = ob.copy()
        o.data = ob.data.copy()
        o.name = o.data.name = f'{ob.name}_{i + 1}'
        bpy.context.scene.collection.objects.link(o)
        kept = None
        if st is not None:
            thin_locks(o, st, i == 1)
            kept = preserve(o, st, i)
            if kept:
                t -= C.tri_count(kept)
                assert t > 0, (o.name, 'silhouette exceeds budget')
        bones = [g.name for g in o.vertex_groups]
        W = get_weights(o, bones) if 'pelvis' in bones else None
        w = None
        if W is not None and 'head' in bones:
            def influence(*prefix):
                return W[:, [b.startswith(prefix) for b in bones]].sum(1)
            w = np.maximum.reduce((influence('head') * .48, influence('foot', 'ball') * .84,
                                   influence('hand', 'thumb', 'index', 'middle', 'ring', 'pinky') * .60))
            if st is not None:
                # The incisors and the eye must survive as small, distinct islands.
                part = part_of(o.data)
                focus = {j for j, k in enumerate(st.order) if st.kind[k] in ('teeth', 'eyes')}
                hair = {j for j, k in enumerate(st.order) if st.kind[k] == 'locks'}
                for face in o.data.polygons:
                    if part[face.index] in focus:
                        w[list(face.vertices)] = .78
                    elif part[face.index] in hair:
                        w[list(face.vertices)] = 1.0
        decimate(o, t, w)
        tidy(o, 4)
        if kept:
            count = C.tri_count(kept)
            C.activate([o, kept], o)
            bpy.ops.object.join()
            ids = [st.order.index(name) for name in st.look['silhouette'][i]]
            assert np.isin(part_of(o.data), ids).sum() == count, (o.name, 'lost silhouette')
        C.weights_cleanup(o)
        out.append(o)
    return out


def save(st, obs, maps):
    os.makedirs(CACHE, exist_ok=True)
    i = st.look['id']
    np.savez_compressed(os.path.join(CACHE, f'{i}.npz'), **{k: v.astype(np.float16) if v.dtype == np.float32 and k != 'pos' else v
                                                            for k, v in maps.items()})
    info = dict(id=i, order=st.order, kind=st.kind, files={k: v for k, v in st.files.items() if k in st.order},
                marks=[[list(c), list(n), r, b] for c, n, r, b in st.marks], paint=st.look.get('paint', {}),
                seed=st.look['seed'], size=st.S, head=list(map(float, st.H['head'])),
                eyes=getattr(st, 'eyes_at', None), notes=getattr(st, 'notes', {}))
    with open(os.path.join(CACHE, f'{i}.json'), 'w') as f:
        json.dump(info, f, default=float)
    for o in obs:
        o.data.materials.clear()
        o.hide_render = False
        a = o.data.attributes.get('part')
        if a:
            o.data.attributes.remove(a)
    bpy.data.libraries.write(os.path.join(CACHE, f'{i}.blend'), set(obs), fake_user=True)
