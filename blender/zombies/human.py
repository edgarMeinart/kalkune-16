"""The body of a zombie: an MPFB human with its clothes, put on the skeleton of its rig (numpy on Blender meshes)."""
import json
import os

import bpy
import numpy as np

import build_chars as C
from . import quat as Q

ROOT = C.ROOT
CACHE = os.path.join(ROOT, 'data', 'glb', 'zombies')      # stages of the build, not in git
MPFB = os.path.join(ROOT, '.blender-user', 'extensions', 'user_default', 'mpfb', 'data')
LIMBS = ('clavicle', 'upperarm', 'lowerarm', 'hand', 'thigh', 'calf', 'foot', 'ball', 'thumb', 'index', 'middle', 'ring',
         'pinky')


def log(*a):
    print('[zombies]', *a, flush=True)


def base_weights(group, count):
    """The weights of a bone group of the MPFB default rig on the vertices of the body (0 .. 13379)."""
    with open(os.path.join(MPFB, 'rigs', 'standard', 'weights.default.json')) as f:
        rows = json.load(f)['weights'][group]
    out = np.zeros(count)
    for i, w in rows:
        if i < count:
            out[i] = w
    return out


def get_co(ob):
    return C.mesh_co(ob).astype(np.float64)


def set_co(ob, co):
    ob.data.vertices.foreach_set('co', np.ascontiguousarray(co, np.float32).ravel())
    ob.data.update()


def get_weights(ob, bones):
    """Weights (vertices, bones), each row has the sum 1."""
    idx = {g.index: bones.index(g.name) for g in ob.vertex_groups if g.name in bones}
    W = np.zeros((len(ob.data.vertices), len(bones)), np.float32)
    for v in ob.data.vertices:
        for g in v.groups:
            if g.group in idx:
                W[v.index, idx[g.group]] += g.weight
    s = W.sum(1, keepdims=True)
    W[s[:, 0] == 0, bones.index('pelvis')] = 1
    return W / np.where(s == 0, 1, s)


def set_weights(ob, W, bones, most=4):
    W = np.array(W, np.float32)
    if W.shape[1] > most:
        low = np.partition(W, -most, 1)[:, -most][:, None]
        W[W < low] = 0
    W[W < 0.01] = 0
    W /= W.sum(1, keepdims=True)
    ob.vertex_groups.clear()
    for b in np.nonzero(W.any(0))[0]:
        g = ob.vertex_groups.new(name=bones[b])
        for i in np.nonzero(W[:, b])[0]:
            g.add([int(i)], float(W[i, b]), 'REPLACE')


class Skeleton:
    """Heads and tails of the bones in the rest pose, metres, the character faces -Y."""

    def __init__(self, bones, parent, head, tail, roll):
        self.bones, self.parent, self.head, self.tail, self.roll = bones, parent, head, tail, roll

    @classmethod
    def of(cls, arm):
        def depth(b):
            return 0 if b.parent is None else 1 + depth(b.parent)
        bs = sorted(arm.data.bones, key=depth)
        W = arm.matrix_world
        return cls([b.name for b in bs], [b.parent.name if b.parent else None for b in bs],
                   {b.name: np.array(W @ b.head_local) for b in bs}, {b.name: np.array(W @ b.tail_local) for b in bs},
                   {b.name: np.array((W.to_3x3() @ b.matrix_local.to_3x3()).normalized()) for b in bs})

    def dump(self, path):
        with open(path, 'w') as f:
            json.dump(dict(bones=self.bones, parent=self.parent, head={k: list(v) for k, v in self.head.items()},
                           tail={k: list(v) for k, v in self.tail.items()},
                           roll={k: np.asarray(v).tolist() for k, v in self.roll.items()}), f)

    @classmethod
    def load(cls, path):
        with open(path) as f:
            d = json.load(f)
        a = lambda x: {k: np.array(v) for k, v in x.items()}
        return cls(d['bones'], d['parent'], a(d['head']), a(d['tail']), a(d['roll']))

    def armature(self, name='armature'):
        data = bpy.data.armatures.new(name)
        ob = bpy.data.objects.new(name, data)
        bpy.context.scene.collection.objects.link(ob)
        C.activate([ob])
        bpy.ops.object.mode_set(mode='EDIT')
        from mathutils import Matrix, Vector
        for b, p in zip(self.bones, self.parent):
            e = data.edit_bones.new(b)
            e.head, e.tail = Vector(self.head[b]), Vector(self.tail[b])
            e.align_roll(Matrix(self.roll[b].tolist()).col[2])
            if p:
                e.parent = data.edit_bones[p]
        bpy.ops.object.mode_set(mode='OBJECT')
        return ob

    def reshape(self, scale):
        """New skeleton and the map of the skin for `scale` = {bone or bone without its side: (girth, length)}.
        The size of a bone does not go to its children."""
        head, tail, maps = {}, {}, {}
        for b, p in zip(self.bones, self.parent):
            g, k = scale.get(b, scale.get(b.rsplit('_', 1)[0] if b[-2:] in ('_l', '_r') else b, (1, 1)))
            y = Q.unit(self.tail[b] - self.head[b])
            A = np.eye(3) * g + np.outer(y, y) * (k - g)
            head[b] = self.head[b] if p is None else head[p] + maps[p][0] @ (self.head[b] - self.head[p])
            tail[b] = head[b] + A @ (self.tail[b] - self.head[b])
            maps[b] = (A, self.head[b], head[b])
        return Skeleton(self.bones, self.parent, head, tail, self.roll), maps

    def onto(self, to):
        """The map of the skin from this skeleton to `to` (other lengths, a little other directions)."""
        maps = {}
        kids = {}
        for b, p in zip(self.bones, self.parent):
            kids.setdefault(p, []).append(b)
        for b in self.bones:
            end = {'spine_03': 'neck_01', 'pelvis': 'spine_01'}.get(b) or (kids[b][0] if len(kids.get(b, ())) == 1 else None)
            if b.startswith('hand'):
                end = f'middle_01_{b[-1]}'
            a0 = (self.head[end] if end else self.tail[b]) - self.head[b]
            a1 = (to.head[end] if end else to.tail[b]) - to.head[b]
            R = np.array([Q.rot(Q.between(a0, a1), v) for v in np.eye(3)]).T
            y = Q.unit(a0)
            k = np.linalg.norm(a1) / np.linalg.norm(a0)
            maps[b] = (R @ (np.eye(3) + np.outer(y, y) * (k - 1)), self.head[b], to.head[b])
        return maps


def warp(co, W, bones, maps):
    """Moves points by the blended bone maps."""
    out = np.zeros_like(co)
    for i, b in enumerate(bones):
        w = W[:, i]
        on = w > 0
        if on.any():
            A, h0, h1 = maps[b]
            out[on] += w[on, None] * ((co[on] - h0) @ A.T + h1)
    return out


def services():
    if C.PKG not in bpy.context.preferences.addons:
        bpy.ops.preferences.addon_enable(module=C.PKG)
    return [C.dynamic_import(m, n) for m, n in (
        ('services.humanservice', 'HumanService'), ('services.targetservice', 'TargetService'),
        ('entities.objectproperties', 'HumanObjectProperties'), ('services.exportservice', 'ExportService'))]


ASSETS = {'eyes': ('low-poly', 'eyes', 'Eyes'), 'teeth': ('teeth_base', 'teeth', 'Teeth'),
          'tongue': ('tongue01', 'tongue', 'Tongue')}


def create(cfg, look=None):
    """MPFB human of the macros of a rig (`cfg`) with the targets and the clothes of a look. Returns (Skeleton,
    {part: mesh object}, {part: (colour file, normal file or None)}); all metres of the rig, feet not yet on the floor."""
    HS, TS, HOP, ES = services()
    look = look or {}
    macro = TS.get_default_macro_info_dict()
    keys = {k: look.get(k, cfg[k]) for k in ('gender', 'muscle', 'weight', 'height')}
    macro.update(keys)
    macro['age'] = look.get('age', 0.5)
    macro['race'] = look.get('race', {'caucasian': 1.0, 'african': 0.0, 'asian': 0.0})
    bm = HS.create_human(macro_detail_dict=macro)
    for k, v in keys.items():
        HOP.set_value(k, v, entity_reference=bm)
    HOP.set_value('age', macro['age'], entity_reference=bm)
    TS.reapply_macro_details(bm)
    for name, w in look.get('targets', {}).items():
        path = os.path.join(MPFB, 'targets', name + '.target.gz')
        TS.load_target(bm, path, weight=w, name=name.split('/')[-1])
    files = {}
    if look:
        HS.set_character_skin(C.asset_path(look['skin'] + '.mhmat', 'skins'), bm, skin_type='GAMEENGINE')
        files['body'] = images(bm)
    rig = HS.add_builtin_rig(bm, 'game_engine')
    parts = {'body': bm}
    todo = dict(ASSETS) if look else {}
    for c in look.get('clothes', ()):
        todo[c] = (c, 'clothes', 'Clothes')
    if look.get('hair'):
        todo['hair'] = (look['hair'], 'hair', 'Hair')
    for key, (name, sub, kind) in todo.items():
        parts[key] = HS.add_mhclo_asset(C.asset_path(name + '.mhclo', sub), bm, asset_type=kind, material_type='GAMEENGINE')
        files[key] = images(parts[key])
    for m in list(bm.modifiers):
        if m.type == 'MASK':
            bm.modifiers.remove(m)
    helper = None
    if look.get('gown'):
        helper = shape_co(bm)
    names = {o.name + '_x': k for k, o in parts.items()}
    copy = ES.create_character_copy(rig, name_suffix='_x')
    xbm = next(o for o in copy.children if o.name == bm.name + '_x')
    ES.bake_modifiers_remove_helpers(xbm, bake_masks=False, bake_subdiv=False, remove_helpers=True, also_proxy=False)
    for o in list(rig.children) + [rig]:
        bpy.data.objects.remove(o, do_unlink=True)
    out = {}
    for o in list(copy.children):
        key = names[o.name]
        C.activate([o])
        if o.data.shape_keys:
            bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
        o.modifiers.clear()
        o.parent = None
        o.name = o.data.name = key
        out[key] = o
    skel = Skeleton.of(copy)
    body = get_co(out['body'])
    k = cfg['size'] / float(np.ptp(body[:, 2]))
    zero = np.array([0, 0, body[:, 2].min()])
    M = np.array(copy.matrix_world)
    assert np.allclose(M, np.eye(4), atol=1e-5), M
    bones = skel.bones
    for o in out.values():
        o.matrix_world = [[float(i == j) for j in range(4)] for i in range(4)]
        W = get_weights(o, bones)
        set_co(o, (get_co(o) - zero) * k)
        o.data.materials.clear()
        set_weights(o, W, bones)
    for d in (skel.head, skel.tail):
        for b in d:
            d[b] = (d[b] - zero) * k
    bpy.data.objects.remove(copy, do_unlink=True)
    if helper is not None:
        helper = (helper - zero) * k
    return skel, out, files, helper


def gown_faces():
    """Faces of the skirt and of the tights over the hips in the base mesh of MPFB (its helper points)."""
    out = []
    with open(os.path.join(MPFB, '3dobjs', 'base.obj')) as f:
        for ln in f:
            if ln.startswith('f '):
                v = [int(x.split('/')[0]) - 1 for x in ln.split()[1:]]
                if min(v) >= 15328 and max(v) <= 18721:
                    out.append(v)
    return out


def shape_co(ob):
    """The points of a mesh with its shape keys."""
    n = len(ob.data.vertices)
    out = np.zeros(n * 3, np.float32)
    ks = ob.data.shape_keys
    if not ks:
        return get_co(ob)
    base = np.zeros(n * 3, np.float32)
    ks.key_blocks[0].data.foreach_get('co', base)
    out[:] = base
    tmp = np.zeros(n * 3, np.float32)
    for kb in ks.key_blocks[1:]:
        kb.data.foreach_get('co', tmp)
        out += (tmp - base) * kb.value
    return out.reshape(-1, 3).astype(np.float64)


def images(ob):
    col = nrm = None
    for m in ob.data.materials:
        for n in m.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and n.image:
                p = bpy.path.abspath(n.image.filepath)
                if 'normal' in os.path.basename(p):
                    nrm = p
                else:
                    col = p
    return col, nrm


def rig_skeleton(rig, cfg):
    """The skeleton of a rig (made once, then from the cache)."""
    path = os.path.join(CACHE, f'rig_{rig}.json')
    if not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        C.clear_scene()
        skel, _, _, _ = create(cfg)
        ankle = skel.head['foot_l'][2]
        skel, _ = skel.reshape(cfg.get('bones', {}))
        # the sole of a shoe is 15 mm thick: the ankle keeps its height with and without shoes
        drop = skel.head['foot_l'][2] - ankle * cfg.get('bones', {}).get('foot', (1, 1))[0] - 0.015
        for d in (skel.head, skel.tail):
            for b in d:
                d[b] = d[b] - (0, 0, drop)
        skel.dump(path)
        log('rig', rig, 'ankle', round(skel.head['foot_l'][2], 3), 'hips', round(skel.head['thigh_l'][2], 3))
    return Skeleton.load(path)
