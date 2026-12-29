"""Builds the player characters (MakeHuman/MPFB2, CC0) with clothes, a plate carrier, retargeted Quaternius UAL
animations (CC0), the prone clips and two aim poses per weapon (standing, prone). Writes data/glb/chars_m.glb,
chars_f.glb, web/public/chars_meta.json, weapon_anims.json and the previews blender/previews/look_<n>.png,
aim_<w>_<body>.png, prone_<w>_<body>.png, prone_crawl_<body>.png. Needs data/glb/weapons.glb and arsenal.glb
(blender/build_props.py) and blender/weapons/w_<w>_fp.json of each weapon.

Run headless with the project Blender profile (MPFB is installed there by tools/setup_mpfb.sh):
  BLENDER_USER_RESOURCES=$PWD/.blender-user /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/build_chars.py

Environment: K16_BODIES=m|f|m,f (default both), K16_NO_LOOKS=1 skips the look previews (faster iteration),
K16_FP=pm,ak74m bakes the first-person clips of these weapons only (default: all weapons),
CHARS_ONLY=pm,ak74m builds these weapons only (for tests: the game needs all of them). A weapon of this list that is not in
the raw GLBs gets the grips of GRIPS_PLAN and a box; without CHARS_ONLY a missing weapon or clip file stops the build.

The first-person clips of the weapons (blender/weapons/w_<w>_fp.json, see blender/weapons/README.md) become the actions
FP_<w>_<clip> of the upper body; their magazine and bolt motion goes to web/public/weapon_anims.json; previews
blender/previews/fp_<w>_<clip>_<body>.png.

Conventions: metres, the character faces -Y (three.js +Z), feet (shoe soles) at z = 0, armature at the origin with an
identity transform. Bones use the MPFB `game_engine` names.
"""
import importlib
import json
import math
import os
import re
import sys
import tempfile
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUB = os.path.join(ROOT, 'web', 'public')
PREV = os.path.join(ROOT, 'blender', 'previews')
TMP = os.path.join(tempfile.gettempdir(), 'k16_chars_tex')  # re-encoded textures; the glb embeds them
UAL = os.path.join(ROOT, 'data', 'ual', 'AnimationLibrary_Godot_Standard.gltf')
RAW = os.path.join(ROOT, 'data', 'glb')      # raw GLBs (not in git); tools/pack_glb.sh writes the game GLBs
# the raw files: the importer cannot read meshopt buffers
WEAPON_GLBS = (os.path.join(RAW, 'weapons.glb'), os.path.join(RAW, 'arsenal.glb'))
LINEN = os.path.join(ROOT, 'data', 'polyhaven', 'textures', 'rough_linen_{}_2k.jpg')
PKG = 'bl_ext.user_default.mpfb'
FPS = 30
FPBIT = 15

# Wire `look` index -> body and assets (plan step 5). Labels go to the start panel. The looks 8 .. 11: build_elders.py;
# the faces of the menu: build_faces.py.
LOOKS = [
    ('m', 'Мужчина · куртка', 'male_casualsuit05', 'shoes03', 'short02'),
    ('m', 'Мужчина · рубашка', 'male_casualsuit03', 'shoes02', 'short04'),
    ('m', 'Мужчина · джинсовая рубашка', 'male_casualsuit01', 'shoes01', 'short01'),
    ('m', 'Мужчина · футболка', 'male_casualsuit06', 'shoes05', 'short03'),
    ('m', 'Мужчина · спецовка', 'male_worksuit01', 'shoes03', 'short02'),
    ('f', 'Женщина · блузка и юбка', 'female_elegantsuit01', 'shoes04', 'ponytail01'),
    ('f', 'Женщина · футболка и джинсы', 'female_casualsuit01', 'shoes06', 'bob02'),
    ('f', 'Женщина · спорт', 'female_sportsuit01', 'shoes05', 'ponytail01'),
]
# prone = the height of the pelvis bone when the character lies on its belly (prone_base), m.
BODIES = {
    'm': dict(gender=1.0, muscle=0.6, weight=0.55, height=0.55, skin='young_caucasian_male.mhmat', size=1.78,
              prone=0.158),
    'f': dict(gender=0.0, muscle=0.5, weight=0.5, height=0.45, skin='young_caucasian_female.mhmat', size=1.66,
              prone=0.127),
}

# UAL (Rigify DEF) -> MPFB game_engine bone names.
BONE_MAP = {'DEF-hips': 'pelvis', 'DEF-spine.001': 'spine_01', 'DEF-spine.002': 'spine_02',
            'DEF-spine.003': 'spine_03', 'DEF-neck': 'neck_01', 'DEF-head': 'head'}
for _s, _t in (('L', 'l'), ('R', 'r')):
    BONE_MAP.update({f'DEF-shoulder.{_s}': f'clavicle_{_t}', f'DEF-upper_arm.{_s}': f'upperarm_{_t}',
                     f'DEF-forearm.{_s}': f'lowerarm_{_t}', f'DEF-hand.{_s}': f'hand_{_t}',
                     f'DEF-thigh.{_s}': f'thigh_{_t}', f'DEF-shin.{_s}': f'calf_{_t}',
                     f'DEF-foot.{_s}': f'foot_{_t}', f'DEF-toe.{_s}': f'ball_{_t}'})
    for _n in (1, 2, 3):
        BONE_MAP[f'DEF-thumb.0{_n}.{_s}'] = f'thumb_0{_n}_{_t}'
        for _f, _g in (('f_index', 'index'), ('f_middle', 'middle'), ('f_ring', 'ring'), ('f_pinky', 'pinky')):
            BONE_MAP[f'DEF-{_f}.0{_n}.{_s}'] = f'{_g}_0{_n}_{_t}'
CLIPS = [('Idle', 'Idle_Loop'), ('Walk', 'Walk_Loop'), ('Jog', 'Jog_Fwd_Loop'), ('Sprint', 'Sprint_Loop'),
         ('CrouchIdle', 'Crouch_Idle_Loop'), ('CrouchWalk', 'Crouch_Fwd_Loop'), ('Jump', 'Jump_Loop'),
         ('HitChest', 'Hit_Chest'), ('HitHead', 'Hit_Head'), ('Sit', 'Sitting_Idle_Loop'), ('Drive', 'Driving_Loop')]
SPEED_CLIPS = ('Walk', 'Jog', 'Sprint', 'CrouchWalk')

# The held weapons with their class (pistol, rifle, heavy, launcher), in the order of the wire numbers.
with open(os.path.join(ROOT, 'web', 'src', 'arsenal.json'), encoding='utf-8') as _f:
    CLS = {g['id']: g['cls'] for g in json.load(_f)['guns'] if g['cls'] != 'charge'}
ONLY = set(filter(None, os.environ.get('CHARS_ONLY', '').split(',')))
assert ONLY <= set(CLS), f'CHARS_ONLY: unknown weapons {sorted(ONLY - set(CLS))}'
WEAPONS = tuple(w for w in CLS if not ONLY or w in ONLY)
# Weapon root offset from the eye, in character axes (right, forward, up), for clips without a camera: by class or weapon.
FP_OFFSET = {'pistol': (0.15, 0.40, -0.16), 'rifle': (0.13, 0.28, -0.15), 'heavy': (0.13, 0.28, -0.17),
             'launcher': (0.19, 0.10, -0.06), 'svd': (0.13, 0.30, -0.15)}


def _n(*v):
    return tuple(Vector(v).normalized())


# Plan grip table (weapon frame) by class or weapon: pos, fwd (wrist -> knuckles), palm (palm normal). Only for a weapon of
# CHARS_ONLY that is not in the raw GLBs.
GRIPS_PLAN = {
    'pistol': {'grip_r': ((0.022, -0.03, -0.05), _n(0, 0.6, -0.8), (-1, 0, 0)),
               'grip_l': ((-0.03, -0.01, -0.07), _n(0.3, 0.6, -0.74), _n(1, 0, 0.3))},
    'rifle': {'grip_r': ((0.02, -0.06, -0.075), _n(0, 0.5, -0.87), (-1, 0, 0)),
              'grip_l': ((-0.01, 0.30, -0.045), _n(0.55, 0.8, 0.2), _n(0.3, 0, 1))},
    'svd': {'grip_r': ((0.02, -0.09, -0.07), _n(0, 0.5, -0.87), (-1, 0, 0)),
            'grip_l': ((0.0, 0.32, -0.04), _n(0.55, 0.8, 0.2), _n(0.3, 0, 1))},
    'launcher': {'grip_r': ((0.02, 0.0, -0.11), _n(0, 0.5, -0.87), (-1, 0, 0)),
                 'grip_l': ((0.0, 0.18, -0.11), _n(0, 0.5, -0.87), (1, 0, 0))},
}
GRIPS_PLAN['heavy'] = GRIPS_PLAN['rifle']


def of_class(table, w):
    """The entry of weapon `w` in a table by weapon or class."""
    return table[w] if w in table else table[CLS[w]]


def dynamic_import(module, name):
    return getattr(importlib.import_module(f'{PKG}.{module}'), name)


def log(*a):
    print('[chars]', *a, flush=True)


def clear_scene():
    RIG.clear()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.armatures, bpy.data.actions, bpy.data.materials, bpy.data.images,
                 bpy.data.node_groups, bpy.data.cameras, bpy.data.lights):
        for d in list(coll):
            coll.remove(d)


def activate(obs, active=None):
    bpy.ops.object.mode_set(mode='OBJECT') if bpy.context.object and bpy.context.object.mode != 'OBJECT' else None
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or obs[0]


# ---------------------------------------------------------------------------------------------------------------------
# 1-5: human, clothes, masks, export copy, scale

def asset_path(name, subdir):
    AS = dynamic_import('services.assetservice', 'AssetService')
    p = AS.find_asset_absolute_path(name, asset_subdir=subdir)
    assert p, f'MPFB asset not found: {subdir}/{name}'
    return p


def build_human(body):
    HS = dynamic_import('services.humanservice', 'HumanService')
    TS = dynamic_import('services.targetservice', 'TargetService')
    HOP = dynamic_import('entities.objectproperties', 'HumanObjectProperties')
    ES = dynamic_import('services.exportservice', 'ExportService')
    cfg = BODIES[body]
    macro = TS.get_default_macro_info_dict()
    macro.update(gender=cfg['gender'], muscle=cfg['muscle'], weight=cfg['weight'], height=cfg['height'])
    macro['race'] = {'caucasian': 1.0, 'african': 0.0, 'asian': 0.0}
    bm = HS.create_human(macro_detail_dict=macro)
    for k in ('gender', 'muscle', 'weight', 'height'):
        HOP.set_value(k, cfg[k], entity_reference=bm)
    TS.reapply_macro_details(bm)
    HS.set_character_skin(asset_path(cfg['skin'], 'skins'), bm, skin_type='GAMEENGINE')
    rig = HS.add_builtin_rig(bm, 'game_engine')
    parts = {}
    for name, sub, atype, key in (('low-poly.mhclo', 'eyes', 'Eyes', 'eyes'),
                                  ('eyebrow001.mhclo', 'eyebrows', 'Eyebrows', 'eyebrows'),
                                  ('eyelashes01.mhclo', 'eyelashes', 'Eyelashes', 'eyelashes')):
        parts[key] = HS.add_mhclo_asset(asset_path(name, sub), bm, asset_type=atype, material_type='GAMEENGINE')
    looks = [i for i, lk in enumerate(LOOKS) if lk[0] == body]
    for i in looks:
        for name, sub, atype in ((LOOKS[i][2], 'clothes', 'Clothes'), (LOOKS[i][3], 'clothes', 'Clothes'),
                                 (LOOKS[i][4], 'hair', 'Hair')):
            if name not in parts:
                parts[name] = HS.add_mhclo_asset(asset_path(name + '.mhclo', sub), bm, asset_type=atype,
                                                 material_type='GAMEENGINE')
    masks = [(m.name, m.vertex_group, m.invert_vertex_group) for m in bm.modifiers if m.type == 'MASK']
    log(body, 'mask modifiers', masks)

    # Cover sets: body vertices that each clothing asset hides (MPFB delete group of the asset).
    nv = len(bm.data.vertices)
    cover = {}
    for i in looks:
        for name in LOOKS[i][2:4]:
            if name in cover:
                continue
            mod = next((m for m in bm.modifiers if m.type == 'MASK' and m.vertex_group == f'Delete.{name}'), None)
            sel = np.zeros(nv, bool)
            if mod is not None:
                gi = bm.vertex_groups[mod.vertex_group].index
                for v in bm.data.vertices:
                    if any(g.group == gi and g.weight > 0.5 for g in v.groups):
                        sel[v.index] = True
            else:
                sel = cover_by_distance(bm, parts[name])
                log(body, name, 'no mask modifier: distance cover')
            cover[name] = sel
            log(body, name, 'covers', int(sel.sum()), 'body vertices')
    mask = np.zeros(nv, np.int64)
    for i in looks:
        mask |= (cover[LOOKS[i][2]] | cover[LOOKS[i][3]]).astype(np.int64) << i
    for m in list(bm.modifiers):
        if m.type == 'MASK' and m.vertex_group.startswith('Delete.'):
            bm.modifiers.remove(m)
    set_attr(bm, mask)

    copy = ES.create_character_copy(rig, name_suffix='_x')
    xbm = next(o for o in copy.children if o.name == bm.name + '_x')
    ES.bake_modifiers_remove_helpers(xbm, bake_masks=False, bake_subdiv=False, remove_helpers=True, also_proxy=False)
    names = {bm.name + '_x': 'body'}
    names.update({o.name + '_x': k for k, o in parts.items()})
    for o in list(rig.children) + [rig]:
        bpy.data.objects.remove(o, do_unlink=True)
    copy.name = copy.data.name = 'armature'
    meshes = {}
    for o in list(copy.children):
        key = names[o.name]
        o.name = o.data.name = key
        meshes[key] = o
        activate([o])
        if o.data.shape_keys:
            bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
        for m in list(o.modifiers):
            if m.type != 'ARMATURE':
                o.modifiers.remove(m)
        for g in list(o.vertex_groups):
            if g.name not in copy.data.bones:
                o.vertex_groups.remove(g)
        if '_FEATURE_ID_0' not in o.data.attributes:
            set_attr(o, np.zeros(len(o.data.vertices), np.int64))
    for i in looks:
        hide_inside(meshes[LOOKS[i][3]], meshes[LOOKS[i][2]], i)
    scale_character(copy, meshes, BODIES[body]['size'])
    return copy, meshes


def hide_inside(inner, outer, look):
    """Sets bit `look` of `_FEATURE_ID_0` on vertices of `inner` (shoes with their sock tubes) that are more than 15 mm above
    the local lower edge of the suit `outer` (lowest suit vertex within 7 cm horizontally), so a sock never pokes
    through tight trousers. A skirt or a loose hem keeps the shoe visible below its edge."""
    sco = mesh_co(outer)
    sco = sco[sco[:, 2] < 0.7]
    co = mesh_co(inner)
    m = get_attr(inner)
    hidden = np.zeros(len(co), bool)
    if len(sco):
        for i in range(0, len(co), 512):
            c = co[i:i + 512]
            d2 = ((c[:, None, :2] - sco[None, :, :2]) ** 2).sum(2)
            near = d2 < 0.07 ** 2
            hem = np.where(near, sco[None, :, 2], np.inf).min(1)
            hidden[i:i + 512] = c[:, 2] > hem + 0.015
    m[hidden] |= 1 << look
    set_attr(inner, m)
    log(LOOKS[look][3], 'vertices under', LOOKS[look][2], int(hidden.sum()))


def cover_by_distance(bm, cloth):
    """Fallback cover: body vertex within 2 cm of the clothing surface, not in front of it."""
    dg = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(cloth, dg)
    sel = np.zeros(len(bm.data.vertices), bool)
    for v in bm.data.vertices:
        hit, nrm, idx, d = tree.find_nearest(v.co, 0.02)
        if hit is not None and (hit - v.co).dot(v.normal) >= -0.005:
            sel[v.index] = True
    return sel


def set_attr(ob, values):
    a = ob.data.attributes.get('_FEATURE_ID_0') or ob.data.attributes.new('_FEATURE_ID_0', 'FLOAT', 'POINT')
    a.data.foreach_set('value', np.asarray(values, np.float32))


def get_attr(ob):
    a = ob.data.attributes['_FEATURE_ID_0']
    out = np.zeros(len(a.data), np.float32)
    a.data.foreach_get('value', out)
    return out.astype(np.int64)


def mesh_co(ob):
    co = np.zeros(len(ob.data.vertices) * 3, np.float32)
    ob.data.vertices.foreach_get('co', co)
    return co.reshape(-1, 3)


def scale_character(arm, meshes, size):
    """Scales the armature and meshes so the body is `size` tall; puts the shoe soles at z = 0."""
    co = mesh_co(meshes['body'])
    k = size / float(co[:, 2].max() - co[:, 2].min())
    arm.scale = (k, k, k)
    activate([arm] + list(meshes.values()), arm)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    soles = min(float(mesh_co(o)[:, 2].min()) for o in meshes.values())
    arm.location.z -= soles
    activate([arm] + list(meshes.values()), arm)
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    co = mesh_co(meshes['body'])
    log('scale', round(k, 4), 'body height', round(float(co[:, 2].max() - co[:, 2].min()), 4),
        'body min z', round(float(co[:, 2].min()), 4), 'arm loc', tuple(arm.location), 'arm scale', tuple(arm.scale))




ARM_PREFIX = ('upperarm_', 'lowerarm_', 'hand_', 'thumb_', 'index_', 'middle_', 'ring_', 'pinky_')


def weights_cleanup(ob):
    """Normalises the bone weights and keeps the 4 largest influences."""
    activate([ob])
    bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
    bpy.ops.object.vertex_group_clean(group_select_mode='ALL', limit=0.0001)


def max_influences(ob):
    return max((sum(1 for g in v.groups if g.weight > 0) for v in ob.data.vertices), default=0)


def arm_region(ob, prefixes=ARM_PREFIX, limit=0.5):
    """Vertices whose summed weight of the bones named with `prefixes` is >= limit."""
    groups = {g.index for g in ob.vertex_groups if g.name.startswith(prefixes)}
    out = np.zeros(len(ob.data.vertices), bool)
    for v in ob.data.vertices:
        out[v.index] = sum(g.weight for g in v.groups if g.group in groups) >= limit
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 5b: first-person arms

# The arms of the first-person view: hands and jacket sleeves of the Sketchfab model "AK74U | FREE ANIMATION"
# (Alexander_Ovelar, CC BY; the Mixamo character Ch08). `fit_fp_arms` moves them onto the bones of the body: each
# source bone segment goes onto its MPFB bone (head on head, length on length, roll from the hand), and the mesh is
# unposed by the inverse of the blended bone maps, so that the source skin weights stay.
FP_ARMS = os.path.join(ROOT, 'data', 'sketchfab', 'arms_ovelar', 'model.glb')
FP_MESHES = {'Ch08_body': 'fp_skin', 'Ch08_body1': 'fp_sleeve'}      # source material -> mesh of the body file
FP_FINGERS = (('thumb', 'Thumb'), ('index', 'Index'), ('middle', 'Middle'), ('ring', 'Ring'), ('pinky', 'Pinky'))


def fp_segments(side, S):
    """(MPFB bone, Mixamo bone, MPFB end, Mixamo end) of one arm; an end is a bone whose head ends the segment, or
    None: the segment of the last phalanx keeps the stretch of the phalanx before it."""
    segs = [(f'clavicle_{side}', f'{S}Shoulder', f'upperarm_{side}', f'{S}Arm'),
            (f'upperarm_{side}', f'{S}Arm', f'lowerarm_{side}', f'{S}ForeArm'),
            (f'lowerarm_{side}', f'{S}ForeArm', f'hand_{side}', f'{S}Hand'),
            (f'hand_{side}', f'{S}Hand', f'middle_01_{side}', f'{S}HandMiddle1')]
    for f, F in FP_FINGERS:
        for k in (1, 2, 3):
            end = (f'{f}_0{k + 1}_{side}', f'{S}Hand{F}{k + 1}') if k < 3 else (None, None)
            segs.append((f'{f}_0{k}_{side}', f'{S}Hand{F}{k}') + end)
    return segs


def fit_fp_arms(arm):
    """Imports FP_ARMS and returns {name: mesh} skinned to `arm` (rest pose = the source arms on the MPFB bones)."""
    old_obs, old_acts = set(bpy.data.objects), set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=FP_ARMS)
    new_obs = [o for o in bpy.data.objects if o not in old_obs]
    src = next(o for o in new_obs if o.type == 'ARMATURE')
    src.data.pose_position = 'REST'      # the bind pose: a T-pose with straight fingers
    bpy.context.view_layer.update()
    key = lambda n: re.sub(r'_\d+$', '', re.sub(r'^mixamorig\d*:', '', n))
    sb = {key(b.name): b for b in src.data.bones}
    SW = src.matrix_world
    s_head = lambda n: SW @ sb[n].head_local
    mb = arm.data.bones
    m_head = lambda n: arm.matrix_world @ mb[n].head_local

    def frame(y, ref):
        y = y.normalized()
        x = (ref - y * ref.dot(y)).normalized()
        return Matrix((x, y, x.cross(y))).transposed()

    maps = {}       # MPFB bone -> 4 x 4 map of the MPFB rest into the source rest (the inverse of the fit)
    for side, S in (('l', 'Left'), ('r', 'Right')):
        ref_m = m_head(f'index_01_{side}') - m_head(f'pinky_01_{side}')
        ref_s = s_head(f'{S}HandIndex1') - s_head(f'{S}HandPinky1')
        seg_len = lambda a, b, h: (h(b) - h(a)).length
        girth = {'arm': (seg_len(f'upperarm_{side}', f'hand_{side}', m_head)) / seg_len(f'{S}Arm', f'{S}Hand', s_head),
                 'hand': seg_len(f'hand_{side}', f'middle_01_{side}', m_head) / seg_len(f'{S}Hand', f'{S}HandMiddle1', s_head)}
        stretch = 1.0
        for m, s, m_end, s_end in fp_segments(side, S):
            if m_end:
                dm, ds = m_head(m_end) - m_head(m), s_head(s_end) - s_head(s)
                stretch = dm.length / ds.length
            else:       # last phalanx: the direction of its bone
                dm = arm.matrix_world.to_3x3() @ (mb[m].tail_local - mb[m].head_local)
                ds = SW.to_3x3() @ (sb[s].tail_local - sb[s].head_local)
            g = girth['arm' if m.split('_')[0] in ('clavicle', 'upperarm', 'lowerarm') else 'hand']
            Fm, Fs = frame(dm, ref_m), frame(ds, ref_s)
            A = (Matrix.Translation(m_head(m)) @ (Fm @ Matrix.Diagonal((g, stretch, g)) @ Fs.transposed()).to_4x4()
                 @ Matrix.Translation(-s_head(s)))
            maps[m] = (A.inverted(), s)
        log('fp arms', side, 'girth', {k: round(v, 3) for k, v in girth.items()})
    to_m = {s: m for m, (_, s) in maps.items()}
    M = np.array([np.array(maps[m][0]) for m in maps])
    names = list(maps)

    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for ob in new_obs:
        if ob.type != 'MESH' or not ob.data.materials or ob.data.materials[0].name not in FP_MESHES:
            continue
        name = FP_MESHES[ob.data.materials[0].name]
        ev = ob.evaluated_get(dg).to_mesh()
        co = np.array([tuple(ob.matrix_world @ v.co) for v in ev.vertices])
        ob.evaluated_get(dg).to_mesh_clear()
        gi = {g.index: names.index(to_m[key(g.name)]) for g in ob.vertex_groups if key(g.name) in to_m}
        W = np.zeros((len(co), len(names)))
        for v in ob.data.vertices:
            for g in v.groups:
                if g.group in gi:
                    W[v.index, gi[g.group]] += g.weight
        assert (W.sum(1) > 0.5).all(), f'{name}: vertices outside the arm bones'
        W /= W.sum(1, keepdims=True)
        Mv = np.einsum('nb,bij->nij', W, M)
        rest = np.linalg.solve(Mv, np.c_[co, np.ones(len(co))][:, :, None])[:, :3, 0]
        me = ob.data.copy()
        me.vertices.foreach_set('co', rest.astype(np.float32).ravel())
        for uv in list(me.uv_layers)[1:]:
            me.uv_layers.remove(uv)
        if 'custom_normal' in me.attributes:
            me.attributes.remove(me.attributes['custom_normal'])
        me.shade_smooth()
        o = bpy.data.objects.new(name, me)
        o.data.name = name
        bpy.context.scene.collection.objects.link(o)
        # the copied mesh keeps the weights of the source groups: removing all groups frees them
        for g in ob.vertex_groups:
            o.vertex_groups.new(name=g.name)
        activate([o])
        bpy.ops.object.vertex_group_remove(all=True)
        groups = [o.vertex_groups.new(name=n) for n in names]
        for b, g in enumerate(groups):
            idx = np.nonzero(W[:, b] > 1e-4)[0]
            for i in idx:
                g.add([int(i)], float(W[i, b]), 'REPLACE')
        o.parent = arm
        o.modifiers.new('armature', 'ARMATURE').object = arm
        set_attr(o, np.zeros(len(me.vertices), np.int64))
        out[name] = o
        log('fp arms', name, 'vertices', len(me.vertices), 'tris', tri_count(o))
    for o in new_obs:
        bpy.data.objects.remove(o, do_unlink=True)
    for a in set(bpy.data.actions) - old_acts:
        bpy.data.actions.remove(a)
    assert set(out) == set(FP_MESHES.values()), f'{FP_ARMS}: meshes {sorted(out)}'
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 6: plate carrier

def support(pts2, centre, angles):
    """Support function of a 2D point set around `centre` for each angle (distance of the supporting line)."""
    d = np.stack([np.cos(angles), np.sin(angles)], 1)
    return ((pts2 - centre) @ d.T).max(0)


def smooth_circ(a, n=2, axis=-1):
    for _ in range(n):
        a = (np.roll(a, 1, axis) + 2 * a + np.roll(a, -1, axis)) / 4
    return a


class Geo:
    def __init__(self):
        self.v, self.f, self.m = [], [], []

    def add(self, pts):
        i = len(self.v)
        self.v.extend(tuple(map(float, p)) for p in pts)
        return i

    def face(self, idx, mat):
        self.f.append(tuple(idx))
        self.m.append(mat)

    def slab(self, inner, outer, mat, close_u=False):
        """Closed solid between two grids inner[k][j], outer[k][j] (k rows, j columns)."""
        K, J = len(inner), len(inner[0])
        a = self.add([p for row in inner for p in row])
        b = self.add([p for row in outer for p in row])
        I = lambda k, j: a + k * J + (j % J)
        O = lambda k, j: b + k * J + (j % J)
        jr = J if close_u else J - 1
        for k in range(K - 1):
            for j in range(jr):
                self.face((O(k, j), O(k, j + 1), O(k + 1, j + 1), O(k + 1, j)), mat)
                self.face((I(k, j), I(k + 1, j), I(k + 1, j + 1), I(k, j + 1)), mat)
        for j in range(jr):
            self.face((I(0, j), I(0, j + 1), O(0, j + 1), O(0, j)), mat)
            self.face((O(K - 1, j), O(K - 1, j + 1), I(K - 1, j + 1), I(K - 1, j)), mat)
        if not close_u:
            for k in range(K - 1):
                self.face((I(k, 0), O(k, 0), O(k + 1, 0), I(k + 1, 0)), mat)
                self.face((O(k, J - 1), I(k, J - 1), I(k + 1, J - 1), O(k + 1, J - 1)), mat)

    def sweep(self, path, side, normal, w, t, mat):
        """Rectangular strip w (along side) x t (along normal) swept along path; normal points outward."""
        inner, outer = [], []
        for p, s, n in zip(path, side, normal):
            p, s, n = Vector(p), Vector(s).normalized(), Vector(n).normalized()
            inner.append([p - s * w / 2, p + s * w / 2])
            outer.append([p - s * w / 2 + n * t, p + s * w / 2 + n * t])
        # slab over a 2-column grid: rows = path samples
        self.slab(inner, outer, mat)

    def box(self, c, size, mat, rot=None):
        c, (sx, sy, sz) = Vector(c), size
        R = rot or Matrix.Identity(3)
        pts = [c + R @ Vector((x * sx / 2, y * sy / 2, z * sz / 2)) for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)]
        i = self.add(pts)
        for q in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)):
            self.face([i + x for x in q], mat)

    def to_object(self, name, mats):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        for m in mats:
            me.materials.append(m)
        me.polygons.foreach_set('material_index', self.m)
        me.validate()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def load_np_image(path, size, colorspace='sRGB'):
    img = bpy.data.images.load(path, check_existing=False)
    img.colorspace_settings.name = colorspace
    img.scale(size, size)
    px = np.empty(size * size * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(size, size, 4)


def np_image(name, arr, path, fmt='JPEG', colorspace='sRGB'):
    h, w = arr.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(np.ascontiguousarray(arr, np.float32).ravel())
    img.filepath_raw = path
    img.file_format = fmt
    img.save(filepath=path, quality=88) if fmt == 'JPEG' else img.save(filepath=path)
    img.source = 'FILE'
    img.reload()
    return img


def vest_materials():
    """vest_cordura / vest_webbing: tiling rough_linen (Poly Haven, CC0), tinted; shared roughness and normal maps."""
    if 'vest_cordura' in bpy.data.materials:
        return bpy.data.materials['vest_cordura'], bpy.data.materials['vest_webbing']
    os.makedirs(TMP, exist_ok=True)
    S = 1024
    diff = load_np_image(LINEN.format('diff'), S)
    arm = load_np_image(LINEN.format('arm'), S, 'Non-Color')
    lum = diff[..., :3].mean(2)
    lum = lum / lum.mean()
    imgs = {}
    for key, hexc in (('cordura', '4d523a'), ('webbing', '3f4330')):
        tint = np.array([int(hexc[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)
        col = np.ones((S, S, 4), np.float32)  # byte images: `pixels` hold the stored (sRGB) values
        col[..., :3] = np.clip(lum[..., None] * tint, 0, 1)
        imgs[key] = np_image(f'vest_{key}_color', col, os.path.join(TMP, f'vest_{key}_color.jpg'))
    rough = np.zeros((S, S, 4), np.float32)
    rough[..., 0] = 1.0
    rough[..., 1] = np.clip(arm[..., 1] * 1.1, 0, 1)
    rough[..., 3] = 1.0
    imgs['rough'] = np_image('vest_rough', rough, os.path.join(TMP, 'vest_rough.jpg'), colorspace='Non-Color')
    nrm = np_image('vest_normal', load_np_image(LINEN.format('nor_gl'), S, 'Non-Color'), os.path.join(TMP, 'vest_normal.jpg'),
                   colorspace='Non-Color')
    out = []
    for key in ('cordura', 'webbing'):
        m = bpy.data.materials.new(f'vest_{key}')
        nt = m.node_tree
        bsdf = nt.nodes['Principled BSDF']
        bsdf.inputs['Metallic'].default_value = 0.0
        tc = nt.nodes.new('ShaderNodeTexImage')
        tc.image = imgs[key]
        nt.links.new(tc.outputs['Color'], bsdf.inputs['Base Color'])
        tr = nt.nodes.new('ShaderNodeTexImage')
        tr.image = imgs['rough']
        sep = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(tr.outputs['Color'], sep.inputs['Color'])
        nt.links.new(sep.outputs['Green'], bsdf.inputs['Roughness'])
        tn = nt.nodes.new('ShaderNodeTexImage')
        tn.image = nrm
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nm.inputs['Strength'].default_value = 0.8
        nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
        out.append(m)
    return out


def build_vest(body, arm, meshes):
    H = BODIES[body]['size']
    suits = sorted({lk[2] for lk in LOOKS if lk[0] == body})
    pts = []
    for key in ['body'] + suits:
        ob = meshes[key]
        co = mesh_co(ob)
        keep = ~arm_region(ob) & ~arm_region(ob, ('head', 'neck_01'), 0.3)
        pts.append(co[keep])
    bco = pts[0]
    sco = np.concatenate(pts[1:])
    N = 64
    th = np.linspace(0, 2 * np.pi, N, endpoint=False)
    zs = np.linspace(0.58 * H, 0.78 * H, 8)
    cy = float(np.median(bco[(np.abs(bco[:, 2] - 0.68 * H) < 0.01), 1]))
    centre = np.array([0.0, cy])
    R = np.zeros((len(zs), N))
    for k, z in enumerate(zs):
        b = bco[np.abs(bco[:, 2] - z) < 0.01][:, :2]
        s = sco[np.abs(sco[:, 2] - z) < 0.01][:, :2]
        rb = support(b, centre, th) + 0.035
        rs = support(s, centre, th) + 0.012 if len(s) else rb
        R[k] = np.maximum(rb, rs)
    R = smooth_circ(R, 3)
    for k in range(1, len(zs) - 1):
        R[k] = np.maximum(R[k], (R[k - 1] + R[k + 1]) / 2 * 0.98)

    Rp = smooth_circ(R.max(0), 4)  # rigid plates: one profile for all heights

    def ring_pt(k_or_z, ang, off, plate=False):
        """Point on the shell at height z (interpolated between slices), angle `ang`, radial offset `off`."""
        z = k_or_z
        if plate:
            a = (ang % (2 * np.pi)) / (2 * np.pi) * N
            j0, g = int(a) % N, a - int(a)
            r = Rp[j0] * (1 - g) + Rp[(j0 + 1) % N] * g + off
            return Vector((centre[0] + r * math.cos(ang), centre[1] + r * math.sin(ang), z))
        kf = np.clip((z - zs[0]) / (zs[-1] - zs[0]) * (len(zs) - 1), 0, len(zs) - 1)
        k0 = int(min(kf, len(zs) - 2))
        f = kf - k0
        a = (ang % (2 * np.pi)) / (2 * np.pi) * N
        j0 = int(a) % N
        g = a - int(a)
        r0 = R[k0, j0] * (1 - g) + R[k0, (j0 + 1) % N] * g
        r1 = R[k0 + 1, j0] * (1 - g) + R[k0 + 1, (j0 + 1) % N] * g
        r = r0 * (1 - f) + r1 * f + off
        return Vector((centre[0] + r * math.cos(ang), centre[1] + r * math.sin(ang), z))

    g = Geo()
    C, W = 0, 1  # material slots: cordura, webbing
    front, back = -math.pi / 2, math.pi / 2
    arc = math.radians(50)
    PZ = np.linspace(zs[0], zs[-1], 9)
    plate = {}
    for name, a0 in (('front', front), ('back', back)):
        angs = np.linspace(a0 - arc, a0 + arc, 15)
        inner = [[ring_pt(z, a, 0.004, True) for a in angs] for z in PZ]
        outer = [[ring_pt(z, a, 0.034, True) for a in angs] for z in PZ]
        g.slab(inner, outer, C)
        plate[name] = (angs, outer)
    # Cummerbund: full ring 0.58-0.68 H, 12 mm.
    cz = np.linspace(0.58 * H, 0.68 * H, 4)
    angs = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    g.slab([[ring_pt(z, a, -0.004) for a in angs] for z in cz], [[ring_pt(z, a, 0.008) for a in angs] for z in cz],
           C, close_u=True)
    # Shoulder straps in the planes x = +-0.09: follow the body/suit surface + 12 mm.
    allp = np.concatenate([bco, sco])
    ztop = zs[-1]
    for sx in (-0.09, 0.09):
        sel = allp[(np.abs(allp[:, 0] - sx) < 0.015) & (allp[:, 2] > ztop - 0.12)]
        cyz = np.array([cy, ztop - 0.06])
        phis = np.linspace(0.0, np.pi, 41)
        dirs = np.stack([-np.cos(phis), np.sin(phis)], 1)
        rho = ((sel[:, 1:] - cyz) @ dirs.T).max(0)
        rho = np.convolve(np.pad(rho, 3, mode='edge'), np.ones(7) / 7, 'valid')
        path, side, nrm = [], [], []
        for phi, d, r in zip(phis, dirs, rho):
            y, z = cyz + d * (r + 0.012)
            if z < ztop - 0.05:
                continue
            path.append((sx, y, z))
            side.append((1, 0, 0))
            nrm.append((0, d[0], d[1]))
        g.sweep(path, side, nrm, 0.05, 0.01, W)
    # Magazine pouches on the lower front.
    f_angs, f_outer = plate['front']
    fo = np.array([[tuple(p) for p in row] for row in f_outer])  # (rows, cols, 3)

    def front_y(x, z):
        k = int(np.argmin(np.abs(PZ - z)))
        row = fo[k]
        j = int(np.argmin(np.abs(row[:, 0] - x)))
        return float(row[j, 1])

    pz0 = 0.595 * H
    for px in (-0.09, 0.0, 0.09):
        yb = min(front_y(px - 0.04, pz0 + 0.06), front_y(px + 0.04, pz0 + 0.06), front_y(px, pz0 + 0.06)) + 0.004
        g.box((px, yb - 0.0175, pz0 + 0.06), (0.085, 0.035, 0.12), C)
        g.box((px, yb - 0.0175, pz0 + 0.125), (0.089, 0.039, 0.01), W)          # flap top
        g.box((px, yb - 0.0395, pz0 + 0.1), (0.089, 0.006, 0.06), W)            # flap front
    # MOLLE rows: 25 mm strips every 38 mm on the front plate above the pouches and on the cummerbund sides.
    def band(z0, a0, a1, off, n=12, plate=False):
        angs = np.linspace(a0, a1, n)
        inner = [[ring_pt(z, a, off, plate) for a in angs] for z in (z0, z0 + 0.025)]
        outer = [[ring_pt(z, a, off + 0.003, plate) for a in angs] for z in (z0, z0 + 0.025)]
        g.slab(inner, outer, W)

    z = pz0 + 0.14
    while z + 0.025 < zs[-1] - 0.015:
        band(z, front - arc + 0.08, front + arc - 0.08, 0.036, plate=True)
        z += 0.038
    for z in (0.58 * H + 0.02, 0.58 * H + 0.058):
        band(z, front + arc + 0.05, back - arc - 0.05, 0.010)
        band(z, back + arc + 0.05, front - arc - 0.05 + 2 * np.pi, 0.010)
    # Drag handle on the back top.
    b_angs, b_outer = plate['back']
    yb = max(p.y for p in b_outer[-1])
    path, side, nrm = [], [], []
    for t in np.linspace(0, np.pi, 13):
        path.append((0.05 * math.cos(t), yb + 0.004, zs[-1] - 0.03 + 0.05 * math.sin(t)))
        side.append((0, 1, 0))
        nrm.append((math.cos(t), 0, math.sin(t)))
    g.sweep(path, side, nrm, 0.025, 0.004, W)

    mats = vest_materials()
    ob = g.to_object('vest', mats)
    activate([ob])
    bev = ob.modifiers.new('bevel', 'BEVEL')
    bev.width = 0.003
    bev.segments = 1
    bev.limit_method = 'ANGLE'
    bev.angle_limit = math.radians(30)
    bev.use_clamp_overlap = True
    bpy.ops.object.modifier_apply(modifier=bev.name)
    bpy.ops.object.shade_smooth()
    vest_uv(ob)
    # Skin weights from the body.
    ob.parent = arm
    body_ob = meshes['body']
    for vg in body_ob.vertex_groups:
        ob.vertex_groups.new(name=vg.name)
    dt = ob.modifiers.new('weights', 'DATA_TRANSFER')
    dt.object = body_ob
    dt.use_vert_data = True
    dt.data_types_verts = {'VGROUP_WEIGHTS'}
    dt.vert_mapping = 'POLYINTERP_NEAREST'
    dt.layers_vgroup_select_src = 'ALL'
    dt.layers_vgroup_select_dst = 'NAME'
    bpy.ops.object.modifier_apply(modifier=dt.name)
    weights_cleanup(ob)
    am = ob.modifiers.new('Armature', 'ARMATURE')
    am.object = arm
    set_attr(ob, np.full(len(ob.data.vertices), 1 << FPBIT))
    meshes['vest'] = ob
    return ob


def vest_uv(ob):
    """Planar UVs by the dominant normal axis, 1 UV unit = 0.35 m (webbing x3)."""
    me = ob.data
    uv = me.uv_layers.new(name='UVMap')
    for poly in me.polygons:
        n = poly.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        k = 3.0 if poly.material_index == 1 else 1.0
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            u, v = [co[i] for i in range(3) if i != ax]
            uv.data[li].uv = (u / 0.35 * k, v / 0.35 * k)


def make_vest_item(vest):
    ob = vest.copy()
    ob.data = vest.data.copy()
    ob.name = ob.data.name = 'vest_item'
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = None
    ob.modifiers.clear()
    ob.vertex_groups.clear()
    ob.matrix_world = Matrix.Identity(4)
    ob.data.transform(Matrix.Rotation(-math.pi / 2, 4, 'X'))
    co = mesh_co(ob)
    lo = co.min(0)
    hi = co.max(0)
    ob.data.transform(Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])))
    return ob


# ---------------------------------------------------------------------------------------------------------------------
# 7: animations

RIG = {}        # the cache of rig_rest; clear_scene empties it


def rig_rest(arm):
    """[(bone, parent or None, rest matrix from the parent (the root: from the armature), its inverse)], parents first."""
    if not RIG:
        def depth(b):
            return 0 if b.parent is None else 1 + depth(b.parent)
        RIG['rest'] = out = []
        for b in sorted(arm.data.bones, key=depth):
            R = b.parent.matrix_local.inverted() @ b.matrix_local if b.parent else b.matrix_local.copy()
            out.append((b.name, b.parent.name if b.parent else None, R, R.inverted()))
    return RIG['rest']


def fk(arm, basis):
    """Armature-space pose matrices for a {bone: basis Matrix} dict (missing = identity)."""
    M = {}
    for name, parent, R, _ in rig_rest(arm):
        P = M[parent] @ R if parent else R
        M[name] = P @ basis[name] if name in basis else P.copy()
    return M


def basis_from(arm, M):
    return {name: Ri @ M[parent].inverted() @ M[name] if parent else Ri @ M[name]
            for name, parent, _, Ri in rig_rest(arm) if name in M}


def import_ual():
    bpy.context.scene.render.fps = FPS
    bpy.context.scene.render.fps_base = 1
    before = set(bpy.data.objects)
    acts_before = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=UAL)
    new = [o for o in bpy.data.objects if o not in before]
    src = next(o for o in new if o.type == 'ARMATURE')
    for o in new:
        if o is not src:
            bpy.data.objects.remove(o, do_unlink=True)
    assert src.matrix_world == Matrix.Identity(4), src.matrix_world
    acts = {a.name: a for a in bpy.data.actions if a not in acts_before}
    return src, acts


def write_action(arm, name, frames, loc_bones=('pelvis',)):
    """frames: list of {bone: basis Matrix}. Keys rotation (and location for loc_bones) at frames 0..n-1."""
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    bones = list(frames[0].keys())
    n = len(frames)
    xs = np.arange(n, dtype=np.float32)
    for bn in bones:
        pb = arm.pose.bones[bn]
        pb.rotation_mode = 'QUATERNION'
        qs = []
        prev = None
        for fr in frames:
            q = fr[bn].to_quaternion()
            if prev is not None and q.dot(prev) < 0:
                q = -q
            qs.append(q)
            prev = q
        chans = [(f'pose.bones["{bn}"].rotation_quaternion', [[q[i] for q in qs] for i in range(4)])]
        if bn in loc_bones:
            chans.append((f'pose.bones["{bn}"].location', [[fr[bn].translation[i] for fr in frames] for i in range(3)]))
        for path, comps in chans:
            for i, vals in enumerate(comps):
                fc = act.fcurve_ensure_for_datablock(arm, path, index=i, group_name=bn)
                fc.keyframe_points.add(n)
                co = np.empty(n * 2, np.float32)
                co[0::2] = xs
                co[1::2] = vals
                fc.keyframe_points.foreach_set('co', co)
                for kp in fc.keyframe_points:
                    kp.interpolation = 'LINEAR'
                fc.update()
    arm.animation_data.action = None
    return act


def retarget(src, arm, src_act, name, loop):
    scn = bpy.context.scene
    src.animation_data_create()
    src.animation_data.action = src_act
    if src.animation_data.action_slot is None and len(src_act.slots):
        src.animation_data.action_slot = src_act.slots[0]
    f0, f1 = (int(round(x)) for x in src_act.frame_range)
    inv = {t: s for s, t in BONE_MAP.items()}
    S0 = {s: src.data.bones[s].matrix_local.to_quaternion() for s in BONE_MAP}
    T0, Cq = {}, {}
    for s, t in BONE_MAP.items():
        sb, tb = src.data.bones[s], arm.data.bones[t]
        T0[t] = tb.matrix_local.to_quaternion()
        Cq[t] = (tb.tail_local - tb.head_local).normalized().rotation_difference(
            (sb.tail_local - sb.head_local).normalized())
    hips_rest = src.data.bones['DEF-hips'].head_local.copy()
    pel_rest = arm.data.bones['pelvis'].head_local.copy()
    ratio = pel_rest.z / hips_rest.z
    order = rig_rest(arm)
    frames, foot = [], []
    for f in range(f0, f1 + 1):
        scn.frame_set(f)
        M = {}
        for tn, parent, Rrel, _ in order:
            base = (M[parent] @ Rrel) if parent else Rrel
            if tn in inv:
                spb = src.pose.bones[inv[tn]]
                q = spb.matrix.to_quaternion() @ S0[inv[tn]].inverted() @ Cq[tn] @ T0[tn]
            else:
                q = base.to_quaternion()
            if tn == 'pelvis':
                head = pel_rest + (src.pose.bones['DEF-hips'].matrix.translation - hips_rest) * ratio
            else:
                head = base.translation
            M[tn] = Matrix.LocRotScale(head, q, None)
        B = basis_from(arm, M)
        B.pop('Root', None)
        frames.append(B)
        foot.append(-M['foot_l'].translation.y)
    if loop:
        frames[-1] = frames[0]
    act = write_action(arm, name, frames)
    dur = (len(frames) - 1) / FPS
    speed = 2 * (max(foot) - min(foot)) / dur if dur > 0 else 0
    return act, frames, speed


# ---------------------------------------------------------------------------------------------------------------------
# 8: aim poses

def load_weapons():
    """Returns ({w: grips}, {w: root object}). Grips in the weapon frame: {grip: (pos, fwd, palm)}."""
    grips, roots = {}, {}
    before = set(bpy.data.objects)
    for path in WEAPON_GLBS:
        if os.path.exists(path):
            bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    for w in WEAPONS:
        root = next((o for o in new if o.name.split('.')[0] == f'w_{w}'), None)
        if root is None:
            assert ONLY, f'no w_{w} in {WEAPON_GLBS} (run blender/build_props.py)'
            grips[w], roots[w] = of_class(GRIPS_PLAN, w), standin(w)
            log(f'w_{w} is not in the raw GLBs: grip table and stand-in')
            continue
        roots[w] = root
        inv = root.matrix_world.inverted()
        gw = {}
        for o in root.children_recursive:
            key = o.get('role', o.name.split('.')[0])
            if key in ('grip_r', 'grip_l'):
                gw[key] = (tuple(inv @ o.matrix_world.translation), _n(*o['fwd']), _n(*o['palm']))
        assert len(gw) == 2, f'w_{w}: grips {sorted(gw)}'
        grips[w] = gw
    keep = {o for r in roots.values() for o in (r, *r.children_recursive)}
    for o in keep:
        o.hide_render = True
    for o in new:
        if o not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
    return grips, roots


def standin(w):
    """Simple box stand-in of a weapon that is not in the raw GLBs (only for previews)."""
    L = {'pistol': (0.03, 0.16, 0.03, -0.05), 'rifle': (0.05, 0.94, 0.06, 0.2), 'heavy': (0.06, 1.1, 0.08, 0.2),
         'launcher': (0.04, 0.95, 0.04, 0.0)}[CLS[w]]
    g = Geo()
    g.box((0, L[3], 0.0), L[:3], 0)
    g.box((0, -0.03 if w != 'rpg7' else 0.0, -0.06), (0.028, 0.035, 0.11), 0)
    m = bpy.data.materials.get('standin') or bpy.data.materials.new('standin')
    m.diffuse_color = (0.05, 0.05, 0.05, 1)
    ob = g.to_object(f'standin_{w}', [m])
    root = bpy.data.objects.new(f'w_{w}', None)
    bpy.context.scene.collection.objects.link(root)
    ob.parent = root
    return root


def eval_bbox_centre(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', co)
    ev.to_mesh_clear()
    co = co.reshape(-1, 3) @ np.array(ob.matrix_world.to_3x3()).T + np.array(ob.matrix_world.translation)
    return Vector(((co.min(0) + co.max(0)) / 2).tolist())


def apply_pose(arm, basis):
    for pb in arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.matrix_basis = basis.get(pb.name, Matrix.Identity(4))
    bpy.context.view_layer.update()


def hand_frame(arm, side, body_ob):
    """Rest data of a hand: rotation, fwd (wrist -> knuckles), palm normal, palm-centre offset in bone space."""
    bones = arm.data.bones
    h = bones[f'hand_{side}']
    head = h.head_local
    fwd = (bones[f'middle_01_{side}'].head_local - head).normalized()
    across = bones[f'index_01_{side}'].head_local - bones[f'pinky_01_{side}'].head_local
    n = fwd.cross(across).normalized()
    # Fingers curl toward the palm: the finger tips deviate from the first-phalanx line toward the palm side.
    dev = Vector()
    for f in ('index', 'middle', 'ring', 'pinky'):
        b1, b3 = bones[f'{f}_01_{side}'], bones[f'{f}_03_{side}']
        d1 = (b1.tail_local - b1.head_local).normalized()
        tip = b3.tail_local - b1.head_local
        dev += tip - d1 * tip.dot(d1)
    if dev.dot(n) < 0:
        n = -n
    mid = head + (bones[f'middle_01_{side}'].head_local - head) * 0.5
    # Palm surface: ray from the axis point along the palm normal to the skin.
    dg = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(body_ob, dg)
    hit = tree.ray_cast(mid, n, 0.1)
    depth = (hit[0] - mid).length if hit[0] is not None else 0.012
    palm = mid + n * depth
    Rh = h.matrix_local.to_3x3()
    return dict(Rh=Rh, fwd=fwd, n=n, palm_bone=Rh.inverted() @ (palm - head), depth=depth)


def frame3(a, b):
    """Rotation matrix whose columns are a, b' (b orthogonalised to a), a x b'."""
    a = a.normalized()
    b = (b - a * b.dot(a)).normalized()
    return Matrix((a, b, a.cross(b))).transposed()


def limb_ik(M, arm, upper, lower, target, pole, hinge_r=None):
    """Analytic 2-bone IK: turns the bones `upper` and `lower` in M so that the end of `lower` comes to `target`. They
    keep their hinge (`hinge_r`, rest pose; default: the bend of the rest pose). `pole` = the point toward which the
    joint goes, or a function (start, target, length 1, length 2) that gives it. Returns (joint, end)."""
    bones = arm.data.bones
    ub, lb = bones[upper], bones[lower]
    L1, L2 = ub.length, lb.length
    # Rest hinge axis and rest triads.
    du_r = (ub.tail_local - ub.head_local).normalized()
    dl_r = (lb.tail_local - lb.head_local).normalized()
    if hinge_r is None:
        hinge_r = du_r.cross(dl_r).normalized()
    S = M[upper].translation
    if callable(pole):
        pole = pole(S, target, L1, L2)
    D = target - S
    dist = min(D.length, (L1 + L2) * 0.9999)
    u = D.normalized()
    v = (pole - S) - u * (pole - S).dot(u)
    v.normalize()
    a = (L1 * L1 - L2 * L2 + dist * dist) / (2 * dist)
    hh = math.sqrt(max(L1 * L1 - a * a, 0))
    joint = S + u * a + v * hh
    end = S + u * dist
    du, dl = (joint - S).normalized(), (end - joint).normalized()
    hinge = du.cross(dl).normalized()
    for b, d_r, d in ((ub, du_r, du), (lb, dl_r, dl)):
        Rr = b.matrix_local.to_3x3()
        Q = frame3(d, hinge) @ frame3(d_r, hinge_r).inverted() @ Rr
        head = S if b is ub else joint
        M[b.name] = Matrix.LocRotScale(head, Q.to_quaternion(), None)
    return joint, end


def two_bone(M, arm, side, wrist, pole, Hrot):
    """The IK of an arm (limb_ik); the hand gets the world rotation Hrot."""
    lower = f'lowerarm_{side}'
    elbow, wr = limb_ik(M, arm, f'upperarm_{side}', lower, wrist, pole)
    # Hand: wrist twist split 50/50 between lowerarm and hand.
    Ql = M[lower].to_quaternion()
    rel = Ql.inverted() @ Hrot.to_quaternion()
    swing, twist = swing_twist_y(rel)
    half = Quaternion((0, 1, 0), twist * 0.5)
    M[lower] = Matrix.LocRotScale(elbow, Ql @ half, None)
    M[f'hand_{side}'] = Matrix.LocRotScale(wr, Hrot.to_quaternion(), None)


def swing_twist_y(q):
    tw = Quaternion((q.w, 0, q.y, 0))
    if tw.magnitude < 1e-9:
        return q, 0.0
    tw.normalize()
    ang = 2 * math.atan2(tw.y, tw.w)
    return q @ tw.inverted(), ang


def descendants(arm, name):
    out = []
    stack = [arm.data.bones[name]]
    while stack:
        b = stack.pop()
        out.append(b.name)
        stack.extend(b.children)
    return out


def finger_flex(side):
    if side == 'r':
        f = {'index': (15, 20, 10), 'middle': (60, 75, 45), 'ring': (60, 75, 45), 'pinky': (60, 75, 45),
             'thumb': (25, 20, 15)}
    else:
        f = {'index': (50, 65, 40), 'middle': (50, 65, 40), 'ring': (50, 65, 40), 'pinky': (50, 65, 40),
             'thumb': (30, 20, 10)}
    return {f'{k}_0{i + 1}_{side}': a for k, v in f.items() for i, a in enumerate(v)}


def flex_basis(arm, bone, n_palm, deg):
    """Basis rotation that curls a finger bone toward the palm by `deg`: axis = bone Y x palm normal (rest)."""
    R = arm.data.bones[bone].matrix_local.to_3x3()
    axis = R.col[1].cross(n_palm).normalized()
    return Matrix.Rotation(math.radians(deg), 4, R.inverted() @ axis)


def rotate_world(arm, B, bone, q):
    """Pre-multiplies the world rotation of `bone` by q (about its head); children follow."""
    M = fk(arm, B)
    m = M[bone]
    M[bone] = Matrix.LocRotScale(m.translation, q @ m.to_quaternion(), None)
    B[bone] = basis_from(arm, M)[bone]


def set_world_rot(arm, B, bone, q):
    M = fk(arm, B)
    M[bone] = Matrix.LocRotScale(M[bone].translation, q, None)
    B[bone] = basis_from(arm, M)[bone]


AIM_TWIST = math.radians(-35)
AIM_LEAN = math.radians(8)  # torso leans forward into the weapon  # bladed stance: the torso turns right, the left shoulder comes forward


def aim_base(arm, idle0):
    """Idle frame 0 below the spine; the upper body from the neutral MPFB rest pose, turned for a bladed stance
    (spine 1/3 of the turn per bone, clavicles with the chest), neck and head upright and facing forward."""
    B = dict(idle0)
    turn = {'spine_01': AIM_TWIST / 3, 'spine_02': AIM_TWIST * 2 / 3, 'spine_03': AIM_TWIST,
            'clavicle_l': AIM_TWIST, 'clavicle_r': AIM_TWIST, 'neck_01': 0.0, 'head': 0.0}
    lean = {'spine_01': AIM_LEAN / 3, 'spine_02': AIM_LEAN * 2 / 3}
    for bn, a in turn.items():
        q = Quaternion((1, 0, 0), lean.get(bn, AIM_LEAN if bn.startswith(('spine', 'clav')) else 0.0))
        set_world_rot(arm, B, bn, q @ Quaternion((0, 0, 1), a) @ arm.data.bones[bn].matrix_local.to_quaternion())
    return B


def solve_hand(arm, B, side, G, fwd_c, palm_c, h, pole):
    """IK of one arm: the palm centre of hand `side` (hand frame `h`, see hand_frame) to the point G, the hand turned to
    fwd_c / palm_c. While the wrist is out of reach the clavicle comes forward (1 degree steps, at most 30). Changes B."""
    Q = frame3(fwd_c, palm_c) @ frame3(h['fwd'], h['n']).inverted()
    Hrot = Q @ h['Rh']
    wrist = G - Hrot @ h['palm_bone']
    cl = f'clavicle_{side}'
    ub, lb = arm.data.bones[f'upperarm_{side}'], arm.data.bones[f'lowerarm_{side}']
    reach = (ub.length + lb.length) * 0.995
    for _ in range(30):
        M = fk(arm, B)
        S = M[f'upperarm_{side}'].translation
        if (wrist - S).length <= reach:
            break
        C = M[cl].translation
        step = (S - C).normalized().rotation_difference((wrist - C).normalized())
        ax, ang = step.to_axis_angle()
        rotate_world(arm, B, cl, Quaternion(ax, min(ang, math.radians(1.0))))
    M = fk(arm, B)
    two_bone(M, arm, side, wrist, pole, Hrot)
    B.update(basis_from(arm, M))


# The view of the first-person camera in the character frame (the character faces -Y): camera x (right) -> -X,
# camera y (up) -> +Z, camera z (back) -> +Y.
CAM_AXES = Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


# Camera axes (right, up, back), metres, by class: a pack that holds its weapon on the line of the sights at idle (the PM
# pack; the clips of the other pistols come from it) gets this shift down and to the right, so that the hip view keeps the
# middle of the screen free.
HIP_SHIFT = {'pistol': (0.09, -0.09, 0.0), 'm249': (0.01, -0.03, -0.08)}      # by class or weapon


def fp_place(fp, w):
    """The weapon at the hip in the frame of the source camera (camera^-1 · w of idle frame 0), or None."""
    if not fp or 'camera' not in fp:
        return None
    P = rows(fp['camera']).inverted() @ rows(fp['clips']['idle']['frames'][0]['w'])
    return Matrix.LocRotScale(P.translation + Vector(HIP_SHIFT.get(w, HIP_SHIFT.get(CLS[w], (0, 0, 0)))), P.to_quaternion(), None)


def aim_pose(arm, hf, base, E0, w, grips, extra=0.0, fwd_scale=1.0, slide=0.0, place=None, prone=False):
    """Returns (basis dict of the upper body, weapon root world matrix, residuals mm, eye point).
    `extra` (degrees) turns the chest (spine_03) further right (and leans it forward by extra/2) for a long reach; neck and head keep facing forward.
    The weapon stays at the eye point E0 of the base pose (the first-person camera uses E0); E = the moved eye.
    `place` (fp_place): the weapon where the source pack holds it before its camera, else FP_OFFSET, level.
    `hf`: the hand_frame of both hands. `prone`: `base` lies on the floor (prone_base): the chest turns without the lean
    and the elbows go to the floor."""
    B = dict(base)
    M0 = fk(arm, B)
    if extra:
        rotate_world(arm, B, 'spine_03', Quaternion((1, 0, 0), 0.0 if prone else math.radians(extra) * 0.5) @
                     Quaternion((0, 0, 1), -math.radians(extra)))
        for bn in ('neck_01', 'head'):
            set_world_rot(arm, B, bn, M0[bn].to_quaternion())
    M1 = fk(arm, B)
    E = M1['head'] @ M0['head'].inverted() @ E0
    Rw = Matrix.Rotation(math.pi, 4, 'Z')  # weapon +Y -> -Y, +X -> -X, +Z -> +Z
    if place is not None:
        P = place.copy()
        P.translation = Vector((P.translation.x, P.translation.y, P.translation.z * fwd_scale))
        W = Matrix.Translation(E0) @ CAM_AXES @ P
    else:
        off = Vector(of_class(FP_OFFSET, w))
        off.y *= fwd_scale
        W = Matrix.Translation(E0 + Rw.to_3x3() @ off) @ Rw
    res = {}
    for side in ('r', 'l'):
        pos, fwd, palm = grips[w][f'grip_{side}']
        pos = Vector(pos) - Vector((0, slide if side == 'l' else 0.0, 0))  # support hand slides back on the handguard
        G = W @ pos
        fwd_c = W.to_3x3() @ Vector(fwd)
        palm_c = W.to_3x3() @ Vector(palm)
        h = hf[side]
        solve_hand(arm, B, side, G, fwd_c, palm_c, h, floor_pole(side) if prone else arm_pole(E, side))
        for bn, deg in finger_flex(side).items():
            B[bn] = flex_basis(arm, bn, h['n'], deg)
        M = fk(arm, B)
        palm_now = M[f'hand_{side}'] @ h['palm_bone']
        res[side] = (palm_now - G).length * 1000
    upper = set(descendants(arm, 'spine_01'))
    return {k: v for k, v in B.items() if k in upper}, W, res, E


def arm_pole(E, side):
    """The pole of the elbow of an arm in the aim pose (character frame: the character faces -Y)."""
    sgn = 1 if side == 'r' else -1
    return E + Matrix.Rotation(math.pi, 3, 'Z') @ Vector((0.45 * sgn, 0.0 if side == 'r' else 0.1, -0.6))


def best_aim(arm, hf, base, E0, w, grips, place, prone=False):
    """The first aim_pose with both palms on the grips (< 3 mm): (upper, W, res, E), (fwd_scale, slide, extra).
    Out of reach (short arms): turn/lean the chest (<= 24 deg), slide the support hand back on the handguard (<= 3 cm,
    as the plan allows for a grip), pull the weapon closer to the eye (forward offset x 1 .. 0.86). `prone`: the support
    hand can slide 10 cm (it stays 16 cm ahead of the trigger), and the elbows must be at most PRONE_ELBOW above the floor; without such a pose the one with
    the lowest elbows wins."""
    most = 0 if CLS[w] == 'pistol' else 3
    if prone and most:
        most = max(0, min(10, round((grips[w]['grip_l'][0][1] - 0.16) * 100)))
    slides = [i / 100 for i in range(most + 1)]
    cands = [(fs, sl, ex) for fs in (1.0, 0.96, 0.92, 0.88, 0.86) for sl in slides
             for ex in range(0, 13 if prone else 25, 2)]
    cands.sort(key=lambda c: (1 - c[0]) / 0.04 + c[1] / 0.01 + c[2] / 6)
    best = None
    for how in cands:
        fs, slide, extra = how
        pose = aim_pose(arm, hf, base, E0, w, grips, extra, fs, slide, place, prone)
        miss = max(pose[2].values())
        up = 0.0
        if prone and miss < 3:
            M = fk(arm, {**base, **pose[0]})
            up = max(M[f'lowerarm_{s}'].translation.z for s in 'rl')
        score = (max(miss, 3), max(up, PRONE_ELBOW))
        if best is None or score < best[0]:
            best = score, pose, how
        if score == (3, PRONE_ELBOW):
            break
    return best[1], best[2]


# ---------------------------------------------------------------------------------------------------------------------
# 8a: prone (the character lies on its belly, the pelvis above the origin, the head toward -Y)

# The pitch of the bones from upright toward -Y, degrees. The small of the back lifts the ribs with the pouches of the
# vest off the floor, the chest is almost flat (the elbows reach the floor), the head looks ahead.
PRONE_PITCH = {'pelvis': 66, 'spine_01': 40, 'spine_02': 78, 'spine_03': 85, 'clavicle_l': 85, 'clavicle_r': 85,
               'neck_01': 24, 'head': 0}
PRONE_JOINT = 0.072         # the height of a knee or an elbow that lies on the floor
PRONE_ELBOW = 0.11          # an elbow at most this high touches the floor with the sleeve (best_aim)
PRONE_ANKLE = 0.062
PRONE_SPLAY = 12            # degrees: the legs apart
# With a weapon, degrees about the vertical axis: the left side ahead, both shoulders pushed forward (the clavicles).
PRONE_TURN = {'spine_02': -12, 'spine_03': -28, 'clavicle_l': -56, 'clavicle_r': -2}
PRONE_BACK = 0.16           # m: the weapon nearer to the shoulder than when he stands: the stock goes into the shoulder
PRONE_UP = {'launcher': 0.07}       # m, by class: the tube lies on the shoulder
CRAWL_STRIDE = 0.35         # m at a leg of LEG_M; 2 strides in a loop of 1 s = 0.7 m/s
LEG_M = 0.86


def floor_pole(side):
    """A pole for limb_ik: the joint lies on the floor (PRONE_JOINT) on the outer side of the limb, or as low as the limb
    permits."""
    out = Vector((-1 if side == 'r' else 1, 0, 0))

    def pole(S, T, L1, L2):
        D = T - S
        dist = min(D.length, (L1 + L2) * 0.9999)
        u = D.normalized()
        a = (L1 * L1 - L2 * L2 + dist * dist) / (2 * dist)
        r = math.sqrt(max(L1 * L1 - a * a, 0))
        C = S + u * a
        flat = u.cross(Vector((0, 0, 1))).normalized()
        if flat.dot(out) < 0:
            flat = -flat
        down = u.cross(flat).normalized()
        if down.z > 0:
            down = -down
        c = min(1.0, max(-1.0, (PRONE_JOINT - C.z) / min(r * down.z, -1e-6)))
        return C + down * (r * c) + flat * (r * math.sqrt(1 - c * c))
    return pole


def prone_base(arm, idle0, z, turn=None, yaw=0.0, lift=0.0):
    """The body on the floor without the legs and the arms: all bones of idle0, straight (rest pose) and pitched by
    PRONE_PITCH, the pelvis bone at the height `z`. `turn`: degrees about the vertical axis by bone; `yaw`, `lift`: the sway of the pelvis in the crawl."""
    B = {bn: Matrix.Identity(4) for bn in idle0}
    M = fk(arm, B)
    rest = arm.data.bones['pelvis'].matrix_local
    Q = Quaternion((0, 0, 1), math.radians(yaw)) @ Quaternion((1, 0, 0), math.radians(PRONE_PITCH['pelvis']))
    M['pelvis'] = Matrix.LocRotScale(Vector((0, 0, z + lift)), Q @ rest.to_quaternion(), None)
    B['pelvis'] = basis_from(arm, M)['pelvis']
    for bn, deg in PRONE_PITCH.items():
        if bn != 'pelvis':
            q = Quaternion((0, 0, 1), math.radians((turn or {}).get(bn, 0))) @ Quaternion((1, 0, 0), math.radians(deg))
            set_world_rot(arm, B, bn, q @ arm.data.bones[bn].matrix_local.to_quaternion())
    return B


def leg_scale(arm):
    return (arm.data.bones['thigh_l'].length + arm.data.bones['calf_l'].length) / LEG_M


def prone_leg(arm, B, side, forward=0.0, lift=0.0):
    """Puts a leg on the floor, turned out: the ankle `forward` metres ahead of the straight leg and `lift` above the
    floor, the knee on the floor outside, the foot on its inner edge. Changes B."""
    out = -1 if side == 'r' else 1
    M = fk(arm, B)
    bones = arm.data.bones
    H = M[f'thigh_{side}'].translation
    L = (bones[f'thigh_{side}'].length + bones[f'calf_{side}'].length) * 0.985
    a = math.radians(PRONE_SPLAY)
    ankle = Vector((H.x + out * L * math.sin(a), H.y + L * math.cos(a) - forward, PRONE_ANKLE + lift))
    knee, end = limb_ik(M, arm, f'thigh_{side}', f'calf_{side}', ankle, floor_pole(side), Vector((1, 0, 0)))
    shin = end - knee
    shin.z = 0
    toe = Quaternion((0, 0, 1), -out * math.radians(50)) @ shin.normalized()
    foot = bones[f'foot_{side}'].matrix_local.to_3x3()
    Q = frame3(toe, Vector((0, 0, out))) @ frame3(Vector((0, -1, 0)), Vector((1, 0, 0))).inverted() @ foot
    M[f'foot_{side}'] = Matrix.LocRotScale(end, Q.to_quaternion(), None)
    now = basis_from(arm, M)
    for bn in ('thigh', 'calf', 'foot'):
        B[f'{bn}_{side}'] = now[f'{bn}_{side}']


def prone_arm(arm, B, hf, side, reach, lift=0.0):
    """Puts an empty hand on the floor, palm down, `reach` metres ahead of the shoulder, the elbow on the floor."""
    out = -1 if side == 'r' else 1
    S = fk(arm, B)[f'upperarm_{side}'].translation
    G = Vector((S.x + out * 0.02, S.y - reach, 0.022 + lift))
    solve_hand(arm, B, side, G, Vector((-out * 0.35, -1, 0)).normalized(), Vector((0, 0, -1)), hf[side], floor_pole(side))
    for bn in finger_flex(side):
        B[bn] = flex_basis(arm, bn, hf[side]['n'], 8)


def prone_idle(arm, idle0, hf, z, turn=None):
    B = prone_base(arm, idle0, z, turn)
    for side in ('l', 'r'):
        prone_leg(arm, B, side)
        prone_arm(arm, B, hf, side, 0.36)
    return B


def prone_crawl(arm, idle0, hf, z):
    """The frames of the crawl, a loop of 1 s: a leg pushes back on the floor for half of it, then it comes forward; the
    arm of the other side moves with it. The upper body keeps its pose on the pelvis: a weapon pose goes over it."""
    stride = CRAWL_STRIDE * leg_scale(arm)
    frames = []
    for i in range(FPS):
        t = i / FPS
        B = prone_base(arm, idle0, z, yaw=3 * math.sin(2 * math.pi * t), lift=0.006 * abs(math.sin(2 * math.pi * t)))

        def step(p):
            """(the way ahead 0 .. 1, the lift 0 .. 1) of a limb at phase p: the push, then the return"""
            p %= 1.0
            if p < 0.5:
                return 1 - 2 * p, 0.0
            q = 2 * p - 1
            return q * q * (3 - 2 * q), math.sin(math.pi * q)
        for side, off in (('l', 0.0), ('r', 0.5)):
            k, up = step(t + off)
            prone_leg(arm, B, side, k * stride, 0.03 * up)
            k, up = step(t + off + 0.5)
            prone_arm(arm, B, hf, side, 0.12 + k * stride, 0.04 * up)
        frames.append(B)
    return frames + frames[:1]


def bipod_height(root):
    """The height of the bore above the feet of the opened bipod of a weapon, or None."""
    part = next((o for o in root.children_recursive if o.get('role') == 'bipod' and o.type == 'MESH'), None)
    if part is None:
        return None
    M = root.matrix_world.inverted() @ part.matrix_world
    return -min((M @ v.co).z for v in part.data.vertices)


def eye_ahead(arm, B, E):
    """How far the eye E is ahead of the right shoulder joint in a pose."""
    return fk(arm, B)['upperarm_r'].translation.y - E.y


def prone_place(place, w, E, root, back):
    """Where the weapon is before the eye E of the prone pose, in the axes of the camera: as at the hip (`place`,
    FP_OFFSET), but level, `back` metres nearer (the head of a lying man is ahead of his shoulders: the stock stays at
    the shoulder), and with a bipod so high that its feet stand on the floor."""
    if place is not None:
        T = place.translation.copy()
    else:
        x, y, z = of_class(FP_OFFSET, w)
        T = Vector((x, z, -y))
    T += Vector((0, PRONE_UP.get(CLS[w], 0), back + PRONE_BACK))
    h = bipod_height(root)
    if h is not None:
        T.y = h - E.z
    return Matrix.Translation(T) @ CAM_AXES.inverted().to_3x3().to_4x4() @ Matrix.Rotation(math.pi, 4, 'Z')


# ---------------------------------------------------------------------------------------------------------------------
# 8b: first-person clips (blender/weapons/<root>_fp.json, see blender/weapons/README.md)

FP_DIR = os.path.join(ROOT, 'blender', 'weapons')
FINGERS = ('thumb', 'index', 'middle', 'ring', 'pinky')
PARTS = ('mag', 'bolt', 'cover')       # the moving parts of a weapon in the clips


def rows(a):
    return Matrix((a[0:4], a[4:8], a[8:12], a[12:16]))


def load_fp():
    """{w: data of blender/weapons/w_<w>_fp.json}."""
    out = {}
    only = set(filter(None, os.environ.get('K16_FP', '').split(',')))
    for w in WEAPONS:
        p = os.path.join(FP_DIR, f'w_{w}_fp.json')
        if only and w not in only:
            continue
        if ONLY and not os.path.exists(p):
            log(f'no {p}')
            continue
        with open(p) as f:
            out[w] = json.load(f)
        assert out[w]['fps'] == FPS, (p, out[w]['fps'])
    return out


FP_MISS = 15.0          # mm: a clip in which a palm misses its place by more gets the weapon nearer (reach_shift)
FP_SHIFT = 0.09         # m: the weapon moves at most so far


def ease(k):
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


def reach_shift(shift, miss):
    """Adds to `shift` (the way of the weapon in each frame, character frame) what the short arms miss: `miss` = the vectors
    from the place of a palm to the palm. The largest miss within 0.25 s plus 5 mm, smoothed; no way at the
    first and the last frame, so that the clip starts and ends in the idle pose."""
    n, r = len(miss), round(0.25 * FPS)
    need = [v * (1 + 0.005 / v.length) if v.length > 0.0005 else Vector() for v in miss]
    wide = [max(need[max(0, i - r):i + r + 1], key=lambda v: v.length) for i in range(n)]
    bell = [math.exp(-0.5 * (j / (r / 2.5)) ** 2) for j in range(-r, r + 1)]
    out = []
    for i in range(n):
        v = sum((wide[min(n - 1, max(0, i + j))] * bell[j + r] for j in range(-r, r + 1)), Vector()) / sum(bell)
        v = shift[i] + v * ease(min(i, n - 1 - i) / r)
        out.append(v * min(1.0, FP_SHIFT / v.length) if v.length > 0 else v)
    return out


def fp_clips(arm, w, aim_w, grips, fp, hf, base, slide=0.0):
    """Puts the first-person clips of weapon `w` on the arms: actions FP_<w>_<clip> with all bones of the upper body.
    The weapon moves from the rest of the aim pose as the source weapon moves from the first frame of its idle clip; the
    right hand stays on grip_r, the left hand and the fingers follow the source. Returns {clip: ([basis], [W], worst
    palm residual mm)}. `base` = the pose below the upper body (aim_base).
    Short arms (a miss over FP_MISS): when the idle clip misses, the left hand holds the handguard `slide` metres further
    back, as in the aim pose; in the other clips the weapon comes nearer to the shoulder (reach_shift)."""
    upper, W, _, E = aim_w
    keep = set(upper)
    start = {**base, **upper}
    W0inv = rows(fp['clips']['idle']['frames'][0]['w']).inverted()
    out = {}
    gr = [Vector(v) for v in grips[w]['grip_r']]
    gl = Vector(grips[w]['grip_l'][0])

    def pose(fr, shift, slide):
        """(basis, weapon matrix, the miss of each palm, how far the right hand is off the grip 0 .. 1)"""
        Wt = Matrix.Translation(shift) @ W @ (W0inv @ rows(fr['w'])) if shift.length else W @ (W0inv @ rows(fr['w']))
        R3 = Wt.to_3x3()
        B = dict(start)
        miss = {}
        free = 0.0
        for side in ('r', 'l'):
            if side == 'l':
                pos, fwd, palm = fr['l']
                if slide:       # only while the hand is at the handguard
                    pos = Vector(pos)
                    pos.y -= slide * (1 - ease(((pos - gl).length - 0.03) / 0.07))
            else:
                # the right hand stays on grip_r; it follows the source only where that hand leaves the grip
                # (2 .. 5 cm away: the bolt of a rifle)
                src = [Vector(v) for v in fr['r']]
                free = ease(((src[0] - gr[0]).length - 0.02) / 0.03)
                pos, fwd, palm = (gr[i].lerp(src[i], free) for i in range(3))
            G = Wt @ Vector(pos)
            h = hf[side]
            solve_hand(arm, B, side, G, R3 @ Vector(fwd), R3 @ Vector(palm), h, arm_pole(E, side))
            for f in FINGERS:
                for i, deg in enumerate(fr[side + 'f'][f]):
                    bn = f'{f}_0{i + 1}_{side}'
                    B[bn] = flex_basis(arm, bn, h['n'], deg)
            miss[side] = fk(arm, B)[f'hand_{side}'] @ h['palm_bone'] - G
        return B, Wt, miss, free

    def run(clip, shift, slide):
        ps = [pose(fr, v, slide) for fr, v in zip(clip['frames'], shift)]
        return ps, max(v.length for p in ps for v in p[2].values()) * 1000

    still = lambda clip: [Vector()] * len(clip['frames'])
    if slide and run(fp['clips']['idle'], still(fp['clips']['idle']), 0.0)[1] <= FP_MISS:
        slide = 0.0
    for name, clip in fp['clips'].items():
        shift = still(clip)
        ps, worst = run(clip, shift, slide)
        if worst > FP_MISS:
            first = worst
            for _ in range(4):
                shift = reach_shift(shift, [p[2]['l'] + p[2]['r'] for p in ps])
                ps, worst = run(clip, shift, slide)
                if worst < 3:
                    break
            log(f'FP_{w}_{name}: palm miss {first:.1f} mm, weapon moved up to '
                f'{max(v.length for v in shift) * 1000:.0f} mm: {worst:.1f} mm')
        frames = [{k: v for k, v in p[0].items() if k in keep} for p in ps]
        write_action(arm, f'FP_{w}_{name}', frames, loc_bones=())
        out[name] = (frames, [p[1] for p in ps], worst, any(p[3] > 0 for p in ps))
    return out


# {w: {clip: {body: {p, q}}}}: the weapon root in the character frame (three.js axes) of each frame of a clip in which
# the right hand leaves the grip (fp_clips): the game then moves the weapon by this track, not with the hand.
FREE_W = {}


def weapon_anims(fp):
    """The part motion of the clips for web/public/weapon_anims.json (three.js axes, local to the weapon root):
    {w: {fps, clips: {clip: {duration, loop, events, mag: {p, q}, bolt: {p, q}, cover: {p, q}}}}}."""
    out = {}
    for w, d in fp.items():
        clips = {}
        for name, clip in d['clips'].items():
            frs = clip['frames']
            c = dict(duration=round((len(frs) - 1) / FPS, 4), loop=clip['loop'], events=clip.get('events', []))
            if FREE_W.get(w, {}).get(name):
                c['W'] = FREE_W[w][name]
            for part in PARTS:
                if part in frs[0]:
                    ps, qs = [], []
                    for fr in frs:
                        T = mat_to_three(rows(fr[part]))
                        ps += T['pos']
                        qs += T['quat']
                    c[part] = dict(p=ps, q=qs)
            clips[name] = c
        out[w] = dict(fps=FPS, clips=clips)
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 9-11: export, previews

def prepare_materials(meshes):
    alpha_keys = {'eyebrows', 'eyelashes'} | {lk[4] for lk in LOOKS}
    done = set()
    for key, ob in meshes.items():
        for m in ob.data.materials:
            if m is None or m.name in done or not m.use_nodes:
                continue
            done.add(m.name)
            nt = m.node_tree
            am = nt.nodes.get('AlphaMapTexture')
            bsdf = nt.nodes.get('Principled BSDF')
            if am is not None:
                nt.nodes.remove(am)
            if key in alpha_keys and bsdf is not None and nt.nodes.get('DiffuseTexture'):
                nt.links.new(nt.nodes['DiffuseTexture'].outputs['Alpha'], bsdf.inputs['Alpha'])
                m.blend_method = 'HASHED' if hasattr(m, 'blend_method') else None
            for n in nt.nodes:
                if n.type != 'TEX_IMAGE' or n.image is None:
                    continue
                img = n.image
                if img.name in done:
                    continue
                done.add(img.name)
                if img.filepath.startswith(TMP):
                    continue
                size = 2048 if (key == 'body' and n.name == 'DiffuseTexture') else 1024
                w, h = img.size
                if max(w, h) > size:
                    img.scale(min(w, size), min(h, size))
                os.makedirs(TMP, exist_ok=True)
                alpha = key in alpha_keys and n.name == 'DiffuseTexture'
                if not alpha and n.name == 'DiffuseTexture' and img.channels == 4:
                    # Opaque export: fill transparent texels (cut-outs) with the mean opaque colour.
                    px = np.empty(img.size[0] * img.size[1] * 4, np.float32)
                    img.pixels.foreach_get(px)
                    px = px.reshape(-1, 4)
                    cut = px[:, 3] < 0.5
                    if cut.any() and (~cut).any():
                        px[cut, :3] = px[~cut, :3].mean(0)
                        px[:, 3] = 1.0
                        img.pixels.foreach_set(px.ravel())
                data = img.colorspace_settings.name == 'Non-Color'      # data maps stay lossless (BasisU input)
                png = alpha or data
                ext = 'png' if png else 'jpg'
                p = os.path.join(TMP, f'{key}_{n.name}_{bpy.path.clean_name(img.name)}.{ext}')
                img.filepath_raw = p
                img.file_format = 'PNG' if png else 'JPEG'
                img.save(filepath=p, quality=88) if not png else img.save(filepath=p)
                img.reload()


def export(body, arm, meshes):
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, f'chars_{body}.glb')
    activate([arm] + list(meshes.values()), arm)
    bpy.ops.export_scene.gltf(
        filepath=path, export_format='GLB', use_selection=True, export_animation_mode='ACTIONS',
        export_animations=True, export_skins=True, export_attributes=True, export_morph=False, export_yup=True,
        export_image_format='AUTO', export_jpeg_quality=88, export_image_quality=88, export_extras=False,
        export_apply=False, export_force_sampling=True, export_optimize_animation_size=False,
        export_optimize_animation_keep_anim_armature=False, export_def_bones=False, export_rest_position_armature=True,
        export_texcoords=True, export_normals=True, export_tangents=False, export_materials='EXPORT',
        export_all_influences=False)
    return path


def setup_render(w, h):
    scn = bpy.context.scene
    scn.render.engine = 'BLENDER_EEVEE'
    scn.render.resolution_x, scn.render.resolution_y = w, h
    scn.render.resolution_percentage = 100
    scn.render.film_transparent = False
    scn.render.image_settings.file_format = 'PNG'
    if scn.world is None:
        scn.world = bpy.data.worlds.new('w')
    scn.world.use_nodes = True
    bg = scn.world.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0.55, 0.57, 0.6, 1)
    bg.inputs['Strength'].default_value = 0.8
    if 'prev_sun' not in bpy.data.objects:
        sun = bpy.data.objects.new('prev_sun', bpy.data.lights.new('prev_sun', 'SUN'))
        sun.data.energy = 3.0
        sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
        scn.collection.objects.link(sun)
        cam = bpy.data.objects.new('prev_cam', bpy.data.cameras.new('prev_cam'))
        scn.collection.objects.link(cam)
        scn.camera = cam
    return bpy.data.objects['prev_cam']


def look_at(cam, eye, target):
    cam.location = eye
    d = Vector(target) - Vector(eye)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def render_to(path):
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def combine(paths, out):
    imgs = [bpy.data.images.load(p, check_existing=False) for p in paths]
    arrs = []
    for im in imgs:
        a = np.empty(im.size[0] * im.size[1] * 4, np.float32)
        im.pixels.foreach_get(a)
        arrs.append(a.reshape(im.size[1], im.size[0], 4))
    full = np.concatenate(arrs, 1)
    img = bpy.data.images.new(os.path.basename(out), full.shape[1], full.shape[0])
    img.pixels.foreach_set(full.ravel())
    img.filepath_raw = out
    img.file_format = 'PNG'
    img.save()
    for im in imgs + [img]:
        bpy.data.images.remove(im)
    for p in paths:
        os.remove(p)


def show_look(meshes, look, vest=False, fp=False):
    """Preview visibility: hides body vertices of the look (_FEATURE_ID_0 bit) with a temporary Mask modifier."""
    suit, shoes, hair = LOOKS[look][2:5] if look is not None else (None, None, None)
    for key, ob in meshes.items():
        vis = key in ('body', 'eyes', 'eyebrows', 'eyelashes', suit, shoes, hair) or (key == 'vest' and vest)
        if fp:
            vis = key in FP_MESHES.values()
        if key == 'vest_item':
            vis = False
        ob.hide_render = not vis
        for m in list(ob.modifiers):
            if m.type == 'MASK':
                ob.modifiers.remove(m)
        if vis and look is not None and '_FEATURE_ID_0' in ob.data.attributes:
            bits = (1 << look) | ((1 << FPBIT) if fp else 0)
            hide = (get_attr(ob) & bits) != 0
            if not hide.any():
                continue
            vg = ob.vertex_groups.get('_prev') or ob.vertex_groups.new(name='_prev')
            vg.remove(list(range(len(ob.data.vertices))))
            vg.add([int(i) for i in np.nonzero(hide)[0]], 1.0, 'REPLACE')
            mm = ob.modifiers.new('_prev', 'MASK')
            mm.vertex_group = '_prev'
            mm.invert_vertex_group = True
            # mask before the armature: modifier order is irrelevant for vertex selection
    bpy.context.view_layer.update()


def clear_preview(meshes):
    for ob in meshes.values():
        for m in list(ob.modifiers):
            if m.type == 'MASK':
                ob.modifiers.remove(m)
        vg = ob.vertex_groups.get('_prev')
        if vg:
            ob.vertex_groups.remove(vg)
        ob.hide_render = False


def preview_looks(body, arm, meshes, pose):
    os.makedirs(PREV, exist_ok=True)
    cam = setup_render(600, 1600)
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = 2.0
    apply_pose(arm, pose)
    for look, lk in enumerate(LOOKS):
        if lk[0] != body:
            continue
        show_look(meshes, look)
        parts = []
        for tag, eye in (('front', (0, -6, 0.95)), ('side', (6, 0, 0.95))):
            look_at(cam, eye, (0, 0, 0.95))
            p = os.path.join(PREV, f'_look_{look}_{tag}.png')
            render_to(p)
            parts.append(p)
        combine(parts, os.path.join(PREV, f'look_{look}.png'))
    look = next(i for i, lk in enumerate(LOOKS) if lk[0] == body)
    show_look(meshes, look, vest=True)
    parts = []
    for tag, eye in (('front', (0, -6, 0.95)), ('side', (6, 0, 0.95)), ('back', (0, 6, 0.95))):
        look_at(cam, eye, (0, 0, 0.95))
        p = os.path.join(PREV, f'_vest_{tag}.png')
        render_to(p)
        parts.append(p)
    combine(parts, os.path.join(PREV, f'vest_{body}.png'))
    clear_preview(meshes)


def preview_aim(body, arm, meshes, w, basis, W, roots, E):
    cam = setup_render(600, 700)
    cam.data.type = 'PERSP'
    cam.data.lens = 50
    look = next(i for i, lk in enumerate(LOOKS) if lk[0] == body)
    show_look(meshes, look)
    apply_pose(arm, basis)
    root = roots[w]
    root.matrix_world = W
    for o in [root] + list(root.children_recursive):
        o.hide_render = False
    bpy.context.view_layer.update()
    M = fk(arm, basis)
    tgt = (M['hand_r'].translation + M['hand_l'].translation) / 2
    parts = []
    for tag, off in (('r', (-0.55, -0.55, 0.15)), ('l', (0.6, -0.5, 0.1)), ('top', (-0.25, -0.3, 0.75)),
                     ('side', (-1.6, 0.0, 0.05))):
        look_at(cam, tgt + Vector(off), tgt)
        p = os.path.join(PREV, f'_aim_{w}_{body}_{tag}.png')
        render_to(p)
        parts.append(p)
    combine(parts, os.path.join(PREV, f'aim_{w}_{body}.png'))
    for o in [root] + list(root.children_recursive):
        o.hide_render = True
    clear_preview(meshes)


def preview_prone(body, arm, meshes, name, shots, root):
    """One row of blender/previews/<name>_<body>.png: `shots` = [(pose, weapon matrix or None, view)], view = 'side',
    'front' or 'quarter'. A thin plate shows the floor."""
    cam = setup_render(900, 560)
    cam.data.type = 'ORTHO'
    floor = bpy.data.objects.get('prev_floor')
    if floor is None:
        g = Geo()
        g.box((0, 0.2, -0.005), (3, 4, 0.01), 0)
        floor = g.to_object('prev_floor', [])
    look = next(i for i, lk in enumerate(LOOKS) if lk[0] == body)
    show_look(meshes, look, vest=True)
    floor.hide_render = False
    parts = []
    for i, (pose, W, view) in enumerate(shots):
        apply_pose(arm, pose)
        for o in ([root] + list(root.children_recursive)) if root else []:
            o.hide_render = W is None
        if W is not None:
            root.matrix_world = W
        bpy.context.view_layer.update()
        tgt, off, cam.data.ortho_scale = {'side': ((0, -0.15, 0.35), (-5, 0, 0.2), 2.7),
                                          'front': ((0, -0.3, 0.35), (0, -5, 0.35), 1.5),
                                          'quarter': ((0, 0, 0.2), (2.5, -3.2, 2.2), 2.3)}[view]
        look_at(cam, Vector(tgt) + Vector(off), tgt)
        p = os.path.join(PREV, f'_{name}_{body}_{i}.png')
        render_to(p)
        parts.append(p)
    combine(parts, os.path.join(PREV, f'{name}_{body}.png'))
    floor.hide_render = True
    for o in ([root] + list(root.children_recursive)) if root else []:
        o.hide_render = True
    clear_preview(meshes)


def lowest(arm, meshes, pose):
    """The lowest point of the clothes, the vest and the hair in a pose, mm: {mesh: z}."""
    apply_pose(arm, pose)
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for key, ob in meshes.items():
        if key in ('body', 'vest_item') or key in FP_MESHES.values():      # the body is inside the clothes
            continue
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get('co', co)
        ev.to_mesh_clear()
        out[key] = round(float(co.reshape(-1, 3)[:, 2].min()) * 1000)
    return out


def preview_fp(body, arm, meshes, w, clip, frames, Ws, roots, fp):
    """4 frames of a first-person clip with the weapon and its magazine (blender/previews/fp_<w>_<clip>_<body>.png)."""
    root = roots[w]
    cam = setup_render(600, 700)
    cam.data.type = 'PERSP'
    cam.data.lens = 40
    look = next(i for i, lk in enumerate(LOOKS) if lk[0] == body)
    show_look(meshes, look, fp=True)
    for o in [root] + list(root.children_recursive):
        o.hide_render = False
    parts = {o.get('role'): o for o in root.children_recursive}
    src = fp['clips'][clip]['frames']
    shots = []
    for k in range(4):
        i = round(k * (len(frames) - 1) / 3)
        full = dict(frames[i])
        apply_pose(arm, full)
        root.matrix_world = Ws[i]
        for part in PARTS:
            if part in parts and part in src[i]:
                parts[part].matrix_basis = rows(src[i][part])
        bpy.context.view_layer.update()
        M = fk(arm, full)
        tgt = (M['hand_r'].translation + M['hand_l'].translation) / 2
        look_at(cam, tgt + Vector((-0.5, -0.45, 0.3)), tgt)
        p = os.path.join(PREV, f'_fp_{w}_{body}_{k}.png')
        render_to(p)
        shots.append(p)
    combine(shots, os.path.join(PREV, f'fp_{w}_{clip}_{body}.png'))
    for part in parts.values():
        part.matrix_basis = Matrix.Identity(4)
    for o in [root] + list(root.children_recursive):
        o.hide_render = True
    clear_preview(meshes)


def to_three(v):
    return [round(float(v[0]), 4), round(float(v[2]), 4), round(float(-v[1]), 4)]


def mat_to_three(W):
    Cm = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
    T = Cm @ W @ Cm.inverted()
    q = T.to_quaternion()
    return dict(pos=[round(x, 5) for x in T.translation], quat=[round(q.x, 6), round(q.y, 6), round(q.z, 6), round(q.w, 6)])


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def preview_prones(body, arm, meshes, prone, crawl, base, aim, aim_prone, roots):
    """The previews of the prone poses, the lowest points of the body and the check of the right hand: attachWeapon of
    the game has one transform hand -> weapon for Aim_<w> and AimProne_<w>."""
    low = lambda pose: {k: v for k, v in sorted(lowest(arm, meshes, pose).items(), key=lambda kv: kv[1])[:4]}
    log(body, 'ProneIdle lowest points mm', low(prone))
    log(body, 'ProneCrawl lowest points mm', [low(crawl[i]) for i in (0, 7, 15, 22)])
    preview_prone(body, arm, meshes, 'prone_empty', [(prone, None, v) for v in ('side', 'front', 'quarter')], None)
    steps = (0, 7, 15, 22)
    preview_prone(body, arm, meshes, 'prone_crawl_empty', [(crawl[i], None, 'quarter') for i in steps], None)
    for n, w in enumerate(WEAPONS):
        upper, W, _, _ = aim_prone[w]
        full = {**prone, **upper}
        P = fk(arm, full)
        hold = [m['hand_r'].inverted() @ x for m, x in ((fk(arm, {**base, **aim[w][0]}), aim[w][1]), (P, W))]
        off = hold[0].inverted() @ hold[1]
        root = roots[w]
        log(body, f'AimProne_{w}', 'weapon height mm', round(W.translation.z * 1000), 'elbows mm',
            [round(P[f'lowerarm_{s}'].translation.z * 1000) for s in 'rl'], 'hand r to Aim mm, deg',
            round(off.translation.length * 1000, 2), round(math.degrees(off.to_quaternion().angle), 2), 'lowest mm', low(full))
        preview_prone(body, arm, meshes, f'prone_{w}', [(full, W, v) for v in ('side', 'front', 'quarter')], root)
        if n == 0:
            shots = []
            for i in steps:
                pose = {**crawl[i], **upper}
                shots.append((pose, fk(arm, pose)['hand_r'] @ P['hand_r'].inverted() @ W, 'quarter'))
            preview_prone(body, arm, meshes, 'prone_crawl', shots, root)


def build_body(body, grips, roots, meta):
    t0 = time.time()
    arm, meshes = build_human(body)
    meshes.update(fit_fp_arms(arm))
    for key, ob in meshes.items():
        weights_cleanup(ob)
    build_vest(body, arm, meshes)
    if body == 'm':
        meshes['vest_item'] = make_vest_item(meshes['vest'])
    prepare_materials(meshes)
    log(body, 'meshes', f'{time.time() - t0:.1f}s')

    src, acts = import_ual()
    speeds, clip_frames = {}, {}
    for name, sname in CLIPS:
        act, frames, speed = retarget(src, arm, acts[sname], name, loop=sname.endswith('_Loop'))
        clip_frames[name] = frames
        if name in SPEED_CLIPS:
            speeds[name] = round(speed, 4)
        log(body, 'clip', name, '<-', sname, 'frames', len(frames), 'speed' if name in SPEED_CLIPS else '',
            round(speed, 3) if name in SPEED_CLIPS else '')
    bpy.data.objects.remove(src, do_unlink=True)
    for a in acts.values():
        bpy.data.actions.remove(a)
    log(body, 'retarget', f'{time.time() - t0:.1f}s')

    idle0 = clip_frames['Idle'][0]
    base = aim_base(arm, idle0)
    apply_pose(arm, base)
    eye = eval_bbox_centre(meshes['eyes'])
    aim, aim_prone, slides = {}, {}, {}
    fp = load_fp()
    hf = {s: hand_frame(arm, s, meshes['fp_skin']) for s in ('r', 'l')}
    low = BODIES[body]['prone']
    prone, crawl = prone_idle(arm, idle0, hf, low), prone_crawl(arm, idle0, hf, low)
    write_action(arm, 'ProneIdle', [prone, prone])
    write_action(arm, 'ProneCrawl', crawl)
    speeds['ProneCrawl'] = round(2 * CRAWL_STRIDE * leg_scale(arm), 4)
    # the base of the prone aim poses: the pelvis and the legs of ProneIdle, the chest turned
    pbase = prone_idle(arm, idle0, hf, low, PRONE_TURN)
    peye = fk(arm, pbase)['head'] @ fk(arm, base)['head'].inverted() @ eye
    back = eye_ahead(arm, pbase, peye) - eye_ahead(arm, base, eye)
    for w in WEAPONS:
        place = fp_place(fp.get(w), w)
        aim[w], how = best_aim(arm, hf, base, eye, w, grips, place)
        slides[w] = how[1]
        aim_prone[w], how_p = best_aim(arm, hf, pbase, peye, w, grips, prone_place(place, w, peye, roots[w], back),
                                        True)
        for name, (upper, _, res, E), (fs, slide, extra), e0 in ((f'Aim_{w}', aim[w], how, eye),
                                                                (f'AimProne_{w}', aim_prone[w], how_p, peye)):
            write_action(arm, name, [upper, upper], loc_bones=())
            log(body, name, 'grip residual mm r', round(res['r'], 2), 'l', round(res['l'], 2),
                'OK' if max(res.values()) < 3 else 'FAIL', 'forward offset x', round(fs, 2), 'grip_l slide mm',
                round(slide * 1000), 'extra chest turn', extra, 'deg, head eye shift mm', round((E - e0).length * 1000, 1))
    meta['eye'][body] = to_three(eye)
    meta['prone_eye'][body] = to_three(peye)
    if not ONLY:
        meta['aim'][body] = {}
    meta['aim'].setdefault(body, {}).update({w: mat_to_three(aim[w][1]) for w in WEAPONS})
    log(body, 'eye (three.js)', meta['eye'][body], 'prone', meta['prone_eye'][body], 'crawl speed', speeds['ProneCrawl'])

    # First-person clips of the weapons (also the clips of the other players).
    fp_out = {}
    for w, data in fp.items():
        t = time.time()
        fp_out[w] = fp_clips(arm, w, aim[w], grips, data, hf, base, slides[w])
        log(body, f'FP_{w}', {k: (len(v[0]), round(v[2], 1), 'free' if v[3] else '') for k, v in fp_out[w].items()},
            '(frames, worst palm mm, right hand off the grip)', f'{time.time() - t:.1f}s')
        for name, (_, Ws, _, free) in fp_out[w].items():
            if free:
                ps, qs = [], []
                for Wt in Ws:
                    T = mat_to_three(Wt)
                    ps += T['pos']
                    qs += T['quat']
                FREE_W.setdefault(w, {}).setdefault(name, {})[body] = dict(p=ps, q=qs)

    # Previews (Idle frame 0 for looks; aim poses with the weapon).
    if not os.environ.get('K16_NO_LOOKS'):
        preview_looks(body, arm, meshes, idle0)
    for w in WEAPONS:
        full = dict(idle0)
        full.update(aim[w][0])
        preview_aim(body, arm, meshes, w, full, aim[w][1], roots, eye)
    preview_prones(body, arm, meshes, prone, crawl, base, aim, aim_prone, roots)
    for w, clips in fp_out.items():
        for clip in ('reload', 'reload_empty'):
            if clip in clips:
                frames = [{**idle0, **f} for f in clips[clip][0]]
                preview_fp(body, arm, meshes, w, clip, frames, clips[clip][1], roots, fp[w])
    apply_pose(arm, {})
    log(body, 'previews', f'{time.time() - t0:.1f}s')

    for ob in meshes.values():
        if ob.name != 'vest_item':
            ob.parent = arm
    acts = sorted(a.name for a in bpy.data.actions if a.use_fake_user)
    log(body, 'clips', len(acts), acts)
    for key, ob in sorted(meshes.items()):
        log(body, 'mesh', key, 'tris', tri_count(ob), 'max influences', max_influences(ob) if ob.vertex_groups else 0)
    meta['clips'].update({k: meta['clips'].get(k, {}) for k in speeds})
    for k, v in speeds.items():
        meta['clips'][k][body] = v
        if body == 'm':
            meta['clips'][k]['speed'] = v
    path = export(body, arm, meshes)
    log(body, 'export', path, f'{os.path.getsize(path) / 1e6:.2f} MB', f'{time.time() - t0:.1f}s')


def main():
    if not os.environ.get('BLENDER_USER_RESOURCES'):
        sys.exit('BLENDER_USER_RESOURCES is not set: this would change the Blender profile of the owner')
    if PKG not in bpy.context.preferences.addons:
        bpy.ops.preferences.addon_enable(module=PKG)
    bodies = os.environ.get('K16_BODIES', 'm,f').split(',')
    meta_path = os.path.join(PUB, 'chars_meta.json')
    meta = {'looks': [dict(body=lk[0], name=lk[1], meshes=list(lk[2:5])) for lk in LOOKS],
            'clips': {}, 'eye': {}, 'prone_eye': {}, 'aim': {}}
    if os.path.exists(meta_path):
        old = json.load(open(meta_path))
        for k in ('clips', 'eye', 'prone_eye', 'aim'):
            meta[k] = old.get(k, {})
        meta['looks'] += [lk for lk in old['looks'] if lk.get('own')]       # the old people of build_elders.py
    for body in bodies:
        clear_scene()
        grips, roots = load_weapons()
        build_body(body, grips, roots, meta)
    with open(meta_path, 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    log('meta', meta_path)
    anims_path = os.path.join(PUB, 'weapon_anims.json')
    with open(anims_path, 'w', encoding='utf-8') as f:
        json.dump(weapon_anims(load_fp()), f, separators=(',', ':'))
    log('weapon anims', anims_path, f'{os.path.getsize(anims_path) / 1e3:.0f} kB')


if __name__ == '__main__':
    main()
