"""The rig files: the levels of all looks of a rig on one armature, exported by Blender, then the clips as tracks."""
import json
import os

import numpy as np

from . import clips as K, quat as Q
from .glb import DOWN, Glb
from .motion import FPS, Rig, ease, smooth, widen

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, 'data', 'glb', 'zombies')
RAW = os.path.join(ROOT, 'data', 'glb')
EYES = .035          # how much the milky eyes shine
PUB = os.path.join(ROOT, 'web', 'public')


def material(name, files):
    """Colour with alpha, normal and ORM of an atlas."""
    import bpy
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    tex = {}
    for k in ('col', 'nrm', 'orm', 'emi'):
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = bpy.data.images.load(files[k])
        t.image.colorspace_settings.name = 'sRGB' if k in ('col', 'emi') else 'Non-Color'
        tex[k] = t
    nt.links.new(tex['col'].outputs['Color'], b.inputs['Base Color'])
    nt.links.new(tex['col'].outputs['Alpha'], b.inputs['Alpha'])
    s = nt.nodes.new('ShaderNodeSeparateColor')
    nt.links.new(tex['orm'].outputs['Color'], s.inputs['Color'])
    nt.links.new(s.outputs['Green'], b.inputs['Roughness'])
    nt.links.new(s.outputs['Blue'], b.inputs['Metallic'])
    n = nt.nodes.new('ShaderNodeNormalMap')
    nt.links.new(tex['nrm'].outputs['Color'], n.inputs['Color'])
    nt.links.new(n.outputs['Normal'], b.inputs['Normal'])
    nt.links.new(tex['emi'].outputs['Color'], b.inputs['Emission Color'])
    b.inputs['Emission Strength'].default_value = EYES
    m.use_backface_culling = False
    return m


def load_levels(look):
    import bpy
    with bpy.data.libraries.load(os.path.join(CACHE, f'{look}.blend')) as (src, dst):
        dst.objects = list(src.objects)
    out = sorted(dst.objects, key=lambda o: o.name)
    m = material(f'z_{look}', {k: os.path.join(CACHE, f'{look}_{k}.png') for k in ('col', 'nrm', 'orm', 'emi')})
    for o in out:
        bpy.context.scene.collection.objects.link(o)
        o.data.materials.clear()
        o.data.materials.append(m)
        o.modifiers.clear()
        o.hide_render = False
    return out


def export(path, obs, active):
    import bpy

    import build_chars as C
    C.activate(obs, active)
    bpy.ops.export_scene.gltf(
        filepath=path, export_format='GLB', use_selection=True, export_animations=False, export_skins=True, export_attributes=False,
        export_morph=False, export_yup=True, export_image_format='AUTO', export_extras=False, export_apply=False, export_def_bones=False,
        export_rest_position_armature=True, export_texcoords=True, export_normals=True, export_tangents=False,
        export_materials='EXPORT', export_all_influences=False)


def patch(g):
    """What the exporter cannot say: cut-out alpha, both sides, the occlusion in the red of the ORM map."""
    for m in g.j['materials']:
        m['alphaMode'], m['alphaCutoff'], m['doubleSided'] = 'MASK', .5, True
        m['occlusionTexture'] = dict(index=m['pbrMetallicRoughness']['metallicRoughnessTexture']['index'])


class Skin:
    """Points of the middle levels or a named mesh, to find the lowest one in a pose."""

    def __init__(self, g, rig, skip=(), mesh=None, soles=False):
        self.rig = rig
        P, J, W = [], [], []
        up = Q.conj(DOWN)
        for n in g.nodes:
            if 'mesh' not in n or any(s in n['name'] for s in skip):
                continue
            match = n['name'] == mesh if mesh else n['name'].endswith('_1')
            if soles:
                match = not n['name'].endswith(('_1', '_2', '_crawler'))
            if not match:
                continue
            a = g.j['meshes'][n['mesh']]['primitives'][0]['attributes']
            names = [g.nodes[j]['name'] for j in g.j['skins'][n['skin']]['joints']]
            P.append(Q.rot(up, g.array(a['POSITION'])))
            J.append(np.array([rig.idx[x] for x in names])[g.array(a['JOINTS_0']).astype(int)])
            W.append(g.array(a['WEIGHTS_0']))
        self.p, self.j, self.w = np.concatenate(P), np.concatenate(J), np.concatenate(W)
        if soles:
            strongest = self.j[np.arange(len(self.w)), self.w.argmax(1)]
            keep = np.isin(strongest, [rig.idx[k] for k in ('foot_l', 'ball_l', 'foot_r', 'ball_r')])
            self.p, self.j, self.w = self.p[keep], self.j[keep], self.w[keep]

    def points(self, c, frames=None):
        H = c.heads()
        fr = range(c.n) if frames is None else frames
        out = np.zeros((len(fr), len(self.p), 3))
        off = self.p[:, None] - self.rig.head[self.j]
        for i, f in enumerate(fr):
            out[i] = ((H[f][self.j] + Q.rot(c.G[f][self.j], off)) * self.w[..., None]).sum(1)
        return out

    def lowest(self, c, skip=None, only=None):
        """The height of the lowest points in each frame, without the skin of the bones `skip` or with that of `only`."""
        z = self.points(c)[..., 2]
        if skip or only:
            top = self.j[np.arange(len(self.j)), self.w.argmax(1)]
            z = z[:, np.isin(top, [i for i, b in enumerate(self.rig.bones) if b.startswith(only or skip)]) == bool(only)]
        return np.partition(z, 6, 1)[:, 6]


def rig_of(g):
    node = {n['name']: i for i, n in enumerate(g.nodes) if 'name' in n}
    skin = g.j['skins'][0]['joints']
    order = [i for i in g.order() if i in skin]
    R, T = g.world()
    bones = [g.nodes[i]['name'] for i in order]
    par = [g.nodes[g.parent[i]]['name'] if g.parent.get(i) in skin else None for i in order]
    pos = {b: T[node[b]][0] for b in bones}
    return Rig(bones, par, pos, pos), node, R, T


def tracks(g, c, rig, node, R, T):
    """The turns of the bones as the nodes of the file have them [frames, bones, xyzw], and the place of the pelvis [frames, 3]."""
    world = {b: Q.mul(c.G[:, i], R[node[b]]) for i, b in enumerate(rig.bones)}
    H, turns, place = c.heads(), [], None
    for i, b in enumerate(rig.bones):
        p = g.parent.get(node[b])
        P = world.get(g.nodes[p]['name']) if p is not None else None
        if P is None:
            P = R[p] if p is not None else Q.conj(DOWN)[None]
        turns.append(Q.steady(Q.unit(Q.mul(Q.conj(P), world[b])))[:, [1, 2, 3, 0]])
        if b == 'pelvis':
            base = T[p] if rig.par[i] < 0 else H[:, rig.par[i]]
            place = Q.rot(Q.conj(P), H[:, i] - base)
    return np.stack(turns, 1), place


def inject(g, clips, rig, node, R, T):
    anims = []
    times = {}
    for name, c in clips.items():
        if c.n not in times:
            times[c.n] = g.add(np.arange(c.n)[:, None] / FPS, 'SCALAR')
        an = dict(name=name, channels=[], samplers=[])

        def track(bone, path, arr, kind):
            an['samplers'].append(dict(input=times[c.n], interpolation='LINEAR', output=g.add(arr, kind)))
            an['channels'].append(dict(sampler=len(an['samplers']) - 1, target=dict(node=node[bone], path=path)))
        turns, place = tracks(g, c, rig, node, R, T)
        for i, b in enumerate(rig.bones):
            if b != 'Root':
                track(b, 'rotation', turns[:, i], 'VEC4')
            if b == 'pelvis':
                track(b, 'translation', place, 'VEC3')
        anims.append(an)
    g.j['animations'] = anims


def meshes(rig, looks, *, cache_as=None):
    """Exports the meshes of a rig (in Blender) to <cache>/mesh_<rig>.glb."""
    import bpy

    import build_chars as C
    from .human import Skeleton
    C.clear_scene()
    arm = Skeleton.load(os.path.join(CACHE, f'rig_{rig}.json')).armature()
    obs = [arm]
    for i in looks:
        for o in load_levels(i):
            o.parent = arm
            o.modifiers.new('armature', 'ARMATURE').object = arm
            obs.append(o)
    path = os.path.join(CACHE, f'mesh_{cache_as or rig}.glb')
    export(path, obs, arm)
    for b in (bpy.data.images, bpy.data.materials):
        for d in list(b):
            b.remove(d)
    return path


def ground(g, r, clips):
    """Match the near boot surface during transitions solved from the coarser body.

    In a prone pose the side of a boot can reach farther than the proxy.
    Ease into the extra clearance before contact and leave planted gaits alone.
    """
    moves = {'LieFront', 'LieBack', 'Crawl', 'CrawlIdle', 'CrawlAttack', 'Eat',
             'GetUpFront', 'GetUpBack', 'LeapLand', 'FallCrawl'}
    if not moves.intersection(clips):
        return
    soles = Skin(g, r, soles=True)
    for name in moves.intersection(clips):
        c = clips[name]
        gap = np.maximum(0., .00042 - soles.points(c)[..., 2].min(1))
        c.P[:, 2] += np.maximum(gap, smooth(widen(gap, 2, c.loop), 1.15, c.loop))
        if c.loop:
            c.close()
    # Do this after grounding. A floor correction must not open the seam
    # to the next action. Use local rotations to preserve bone lengths.
    for name, start, end in (('GetUpBack', 'LieBack', 'Idle1'), ('GetUpFront', 'LieFront', 'Idle1'),
                             ('DigOut', None, 'Idle1'), ('LeapLand', None, 'Idle1'),
                             ('FallCrawl', 'Idle1', 'CrawlIdle'), ('CrawlAttack', 'CrawlIdle', 'CrawlIdle')):
        if name not in clips:
            continue
        c = clips[name]
        for target, t in ((start, c.t), (end, 1 - c.t)):
            if target in clips:
                c.blend(clips[target].frame(0, c.n), 1 - ease(t / .076))
        if name != 'DigOut':
            c.P[:, 2] += np.maximum(0., .00040 - soles.points(c)[..., 2].min(1))


def animate(rig, only=(), *, name=None, adjust=None, output=RAW):
    """Adds the clips to the exported meshes (no Blender needed). Returns the part of zombies_meta.json."""
    name = name or rig
    g = Glb(os.path.join(CACHE, f'mesh_{name}.glb'))
    patch(g)
    r, node, R, T = rig_of(g)
    skin = Skin(g, r, ('siren_hair',))
    maker = K.Maker(r, rig, skin)
    clips = maker.make(only)
    if adjust:
        adjust(maker, clips)
    ground(g, r, clips)
    inject(g, clips, r, node, R, T)
    g.save(os.path.join(output, f'zombies_{name}.glb'))
    top = {}
    for n in g.nodes:
        if 'mesh' in n:
            pr = g.j['meshes'][n['mesh']]['primitives'][0]
            top[n['name']] = (g.array(pr['attributes']['POSITION'])[:, 1].max(), g.j['accessors'][pr['indices']]['count'] // 3)
    return K.meta(clips), top


def write_meta(looks, rigs, done):
    """`done` = {rig: (clips, {node: (height, triangles)})}; the other rigs keep their entries."""
    path = os.path.join(PUB, 'zombies_meta.json')
    old = {'looks': [], 'clips': {}}
    if os.path.exists(path):
        with open(path) as f:
            old = json.load(f)
    rows = {k['id']: k for k in old['looks']}
    for i, lk in looks.items():
        if lk['rig'] in done:
            top = done[lk['rig']][1]
            t = [top[f'z_{i}{s}'][1] for s in ('', '_1', '_2')]
            rows[i] = dict(id=i, rig=lk['rig'], kinds=lk['kinds'], h=round(float(top[f'z_{i}'][0]), 2), tris=t, r=rigs[lk['rig']]['r'])
    out = dict(looks=[rows[i] for i in looks if i in rows], clips={**old['clips'], **{r: d[0] for r, d in done.items()}})
    with open(path, 'w') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
