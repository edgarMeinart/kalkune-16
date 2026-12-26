"""Previews of the raw rig files (blender/previews/zombie_*.png): each look from 3 sides and its face, each clip in 6 frames."""
import math
import os

import bpy
import numpy as np

import build_chars as C
from .rigfile import RAW

PREV = C.PREV


def setup(w, h, dark=False):
    scn = bpy.context.scene
    cam = C.setup_render(w, h)
    scn.eevee.taa_render_samples = 12
    bg = scn.world.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (.42, .45, .5, 1)
    bg.inputs['Strength'].default_value = .7
    if 'fill' not in bpy.data.objects:
        f = bpy.data.objects.new('fill', bpy.data.lights.new('fill', 'SUN'))
        f.data.energy = 1.2
        f.rotation_euler = (math.radians(60), 0, math.radians(120))
        scn.collection.objects.link(f)
        g = C.Geo()
        g.box((0, 0, -.01), (14, 14, .02), 0)
        m = bpy.data.materials.new('floor')
        next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color'].default_value = (.2, .2, .2, 1)
        g.to_object('floor', [m])
    return cam


def shot(size):
    p = os.path.join(PREV, '_z.png')
    C.render_to(p)
    img = bpy.data.images.load(p, check_existing=False)
    a = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(img.size[1], img.size[0], 4).copy()
    bpy.data.images.remove(img)
    return a


def save(rows, name):
    a = np.concatenate([np.concatenate(r, 1) for r in rows[::-1]], 0)
    img = bpy.data.images.new(name, a.shape[1], a.shape[0])
    img.pixels.foreach_set(a.ravel())
    img.filepath_raw = os.path.join(PREV, f'{name}.png')
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


def load(rig):
    C.clear_scene()
    bpy.context.scene.render.fps = 30
    bpy.ops.import_scene.gltf(filepath=os.path.join(RAW, f'zombies_{rig}.glb'))
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    me = {o.name: o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith('z_')}
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and o.name not in me:
            bpy.data.objects.remove(o, do_unlink=True)
    for t in list(arm.animation_data.nla_tracks) if arm.animation_data else []:
        arm.animation_data.nla_tracks.remove(t)
    return arm, me


def pose(arm, clip, k):
    act = bpy.data.actions[clip]
    arm.animation_data_create()
    arm.animation_data.action = act
    if arm.animation_data.action_slot is None:
        arm.animation_data.action_slot = act.slots[0]
    a, b = act.frame_range
    f = a + (b - a) * k
    bpy.context.scene.frame_set(int(f), subframe=f - int(f))


def looks(rig, only=None):
    os.makedirs(PREV, exist_ok=True)
    arm, me = load(rig)
    cam = setup(460, 940)
    for name, ob in me.items():
        if name[-2:] in ('_1', '_2') or (only and name[2:] not in only):
            continue
        for o in me.values():
            o.hide_render = o is not ob
        pose(arm, 'Idle1', 0)
        H = arm.matrix_world @ arm.pose.bones['head'].head
        h = max(H.z * 1.2, 1.2)
        cam.data.type = 'ORTHO'
        cam.data.ortho_scale = h * 1.08
        scn = bpy.context.scene
        scn.render.resolution_x, scn.render.resolution_y = 640, 940
        row = []
        for e in ((0, -8), (8, 0), (0, 8)):
            C.look_at(cam, (e[0], e[1], h / 2), (0, 0, h / 2))
            row.append(shot(0))
        scn.render.resolution_x = 940
        cam.data.ortho_scale = .52 * h / 1.8
        k = h / 1.8
        q = arm.matrix_world @ (arm.pose.bones['head'].head * .45 + arm.pose.bones['head'].tail * .55)
        C.look_at(cam, (q.x - .9 * k, q.y - 2.4 * k, q.z - .1 * k), q)
        row.append(shot(0))
        save([row], f'zombie_{name[2:]}')
        lv = []
        scn.render.resolution_x = 520
        cam.data.ortho_scale = h * 1.08
        for s in ('', '_1', '_2'):
            for o in me.values():
                o.hide_render = o is not me[name + s]
            C.look_at(cam, (4, -8, h / 2), (0, 0, h / 2))
            lv.append(shot(0))
        save([lv], f'zombie_{name[2:]}_levels')


def clips(rig, look=None, only=None, views=(((6, -3.5), .0),), tag=''):
    arm, me = load(rig)
    look = look or next(n for n in me if n[-2:] not in ('_1', '_2'))[2:]
    for o in me.values():
        o.hide_render = o.name != f'z_{look}'
    cam = setup(250, 230)
    bpy.context.scene.eevee.taa_render_samples = 4
    cam.data.type = 'ORTHO'
    H = arm.data.bones['head'].tail_local.z
    names = [a.name for a in bpy.data.actions if not only or a.name in only]
    page, rows = 0, []
    for i, n in enumerate(names):
        row = []
        for (e, _) in views:
            for k in range(6):
                pose(arm, n, k / 5 if n not in LOOP6 else k / 6)
                cam.data.ortho_scale = H * 1.55
                C.look_at(cam, (e[0], e[1], H * .5 + 1.2), (0, 0, H * .47))
                row.append(shot(0))
        rows.append(row)
        print('clip', page, len(rows), n, flush=True)
        if len(rows) == 8 or i == len(names) - 1:
            save(rows, f'zombie_clips_{rig}{tag}_{page}')
            page, rows = page + 1, []


LOOP6 = {'Walk1', 'Walk2', 'Walk3', 'Run1', 'Run2', 'Crawl', 'Bash', 'BruteWalk', 'Charge', 'SirenRun', 'BellyWalk'}
