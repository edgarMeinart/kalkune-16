"""CPU review renders of a raw zombie rig. Arguments after -- are file, look, output directory and shot groups."""
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zombies.sheets import pose
from zombies.motion import FPS
import build_chars as C


def light(name, p, aim, power, size, colour, kind='AREA'):
    lamp = bpy.data.lights.new(name, kind)
    o = bpy.data.objects.new(name, lamp)
    bpy.context.scene.collection.objects.link(o)
    C.look_at(o, p, aim)
    lamp.energy, lamp.color = power, colour
    if kind == 'AREA':
        lamp.shape, lamp.size = 'DISK', size
    else:
        lamp.shadow_soft_size = size
    return o


def setup(path, look, dark):
    C.clear_scene()
    sc = bpy.context.scene
    sc.render.fps = FPS
    bpy.ops.import_scene.gltf(filepath=path)
    arm = next(o for o in sc.objects if o.type == 'ARMATURE')
    for t in list(arm.animation_data.nla_tracks):
        arm.animation_data.nla_tracks.remove(t)
    for o in sc.objects:
        if o.type == 'MESH':
            o.hide_render = o.name != 'z_' + look
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 2
    sc.cycles.transparent_max_bounces = 24
    sc.render.use_persistent_data = True
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.world = bpy.data.worlds.new('Studio')
    bg = sc.world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value = (.31, .37, .44, 1)
    bg.inputs[1].default_value = .005 if dark else .57
    bpy.ops.mesh.primitive_plane_add(size=200)
    floor = bpy.context.object
    mat = bpy.data.materials.new('Slate')
    mat.node_tree.nodes.get('Principled BSDF').inputs[0].default_value = (.13, .15, .16, 1)
    floor.data.materials.append(mat)
    if dark:
        light('Torch', (0, -3, 1.53), (0, 0, 1), 335, .06, (1, .84, .64), 'POINT')
    else:
        light('Key', (-2.4, -3.2, 3.8), (0, 0, 1), 460, 2.2, (1, .9, .8))
        light('Edge', (1.7, 1, 2.7), (0, 0, 1.2), 340, 1.4, (.68, .84, 1))
        light('Fill', (2, -3, 1.6), (0, 0, 1), 130, 2.5, (.76, .87, 1))
    bpy.ops.object.camera_add()
    sc.camera = bpy.context.object
    return sc, arm


def specimen(sc, arm, look, shot):
    """Match the camera to the silhouette including spines, jaw, wings and tools."""
    import numpy as np
    graph = bpy.context.evaluated_depsgraph_get()
    body = bpy.data.objects['z_' + look]
    posed = body.evaluated_get(graph)
    vertices = np.empty((len(posed.data.vertices), 3), np.float32)
    posed.data.vertices.foreach_get('co', vertices.ravel())
    matrix = np.array(posed.matrix_world)
    vertices = vertices @ matrix[:3, :3].T + matrix[:3, 3]
    head = body.vertex_groups['head'].index
    mask = [any(g.group == head and g.weight > .7 for g in v.groups) for v in body.data.vertices]

    def fit(name, direction, points, width, height, samples, inset=1.09):
        toward = np.array(direction, float)
        toward /= np.linalg.norm(toward)
        horizontal = np.cross([0, 0, 1], toward)
        horizontal /= np.linalg.norm(horizontal)
        vertical = np.cross(toward, horizontal)
        plane = np.array([horizontal, vertical, toward])
        extent = points @ plane.T
        low, high = extent.min(0), extent.max(0)
        x, y = (high - low)[:2]
        aim = (high + low) * .5 @ plane
        span = max(x * max(1., height / width), y * max(1., width / height))
        shot(name, tuple(aim + toward * 6), tuple(aim), width, height, span * inset, samples)

    for i, direction in enumerate(((-.19, -1, .085), (1, -.15, .12), (.24, 1, .055))):
        fit('view%d' % i, direction, vertices, 728, 988, 13)
    fit('view3', (-.65, -1, .09), vertices[mask], 988, 988, 18, 1.24)
    for i, suf in enumerate(('', '_1', '_2')):
        for o in sc.objects:
            if o.name.startswith('z_'):
                o.hide_render = o.name != 'z_' + look + suf
        fit('level%d' % i, (.52, -1, .14), vertices, 620, 820, 8)


def render(path, look, folder, groups):
    os.makedirs(folder, exist_ok=True)
    dark = 'dark' in groups
    sc, arm = setup(path, look, dark)
    cam = sc.camera
    if 'gpu' in groups:
        from zombies import bake
        if bake.device() == 'OPTIX':
            sc.cycles.denoiser = 'OPTIX'
            sc.cycles.denoising_use_gpu = True
    ratio = {'brute': 2.44, 'glutton': 2.07, 'siren': 2.12}.get(look, 1.80) / 1.80

    def shot(name, eye, aim, width, height, span, samples, lens=47):
        C.look_at(cam, eye, aim)
        cam.data.type = 'ORTHO' if span else 'PERSP'
        cam.data.ortho_scale = span or 1
        cam.data.lens = lens
        sc.render.resolution_x, sc.render.resolution_y = width, height
        sc.cycles.samples = samples
        sc.render.filepath = os.path.join(folder, name + '.png')
        bpy.ops.render.render(write_still=True)

    pose(arm, 'Idle1', 0)
    if 'specimen' in groups:
        return specimen(sc, arm, look, shot)
    if dark:
        shot('dark_after', (0, -3, 1.53), (0, -.10, .93), 900, 1080, None, 12)
        return
    if 'body' in groups or 'draft' in groups:
        size = 900 if 'body' in groups else 520
        for i, (x, y) in enumerate(((0, -8), (8, 0), (0, 8))):
            shot('view%d' % i, (x, y, 1.02 * ratio), (0, -.08, .89 * ratio),
                 int(size * (.85 if look in ('brute', 'glutton') else .58)), size, 1.94 * ratio, 8)
        head = arm.matrix_world @ arm.pose.bones['head'].head
        q = head + Vector((0, -.045, .023))
        shot('view3', q + Vector((-.72, -2.4, -.16)), q, size, size, .37 * ratio, 12)
    if 'levels' in groups:
        for i, suf in enumerate(('', '_1', '_2')):
            for o in sc.objects:
                if o.name.startswith('z_'):
                    o.hide_render = o.name != 'z_' + look + suf
            shot('level%d' % i, (-3, -8, 1.32), (0, -.1, .89 * ratio), 660, 900, 1.94 * ratio, 8)
            if i != 1:
                distance = 1.5 if i == 0 else 15
                shot('range%d' % i, (0, -distance, 1.56), (0, 0, .98), 960, 720, None, 6, 18)
        for o in sc.objects:
            if o.name.startswith('z_'):
                o.hide_render = o.name != 'z_' + look
    for name in ('Walk1', 'Walk2', 'Walk3', 'AttackR', 'Bite', 'HitChest', 'Stagger', 'Idle1'):
        if name not in groups and 'all' not in groups:
            continue
        loop = name.startswith(('Walk', 'Idle'))
        if 'strip' in groups:
            times = np.linspace(0, 1, 8, not loop)
            if name in ('Bite', 'AttackR'):
                times[3] = .62 / (40 / FPS) if name == 'Bite' else .5
            for i, t in enumerate(times):
                pose(arm, name, t)
                width = 392 if name in ('AttackR', 'Bite') else 310
                shot(f'{name}-{i}', (-8, -.2, 1.23), (0, -.20, .91), width, 384, 2.12, 4)
        if 'movie' in groups:
            count = np.clip(round(np.ptp(bpy.data.actions[name].frame_range)), 24, 60)
            for i, t in enumerate(np.linspace(0, 1, count, not loop)):
                pose(arm, name, t)
                shot(f'{name}_{i:02}', (-3.9, -6.5, 1.62), (0, -.18, .90), 480, 480, 2.12, 4)


if __name__ == '__main__':
    file, who, output, *todo = sys.argv[sys.argv.index('--') + 1:]
    render(os.path.abspath(file), who, os.path.abspath(output), todo)
