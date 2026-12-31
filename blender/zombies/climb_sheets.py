"""Previews of the climb (blender/previews/climb_<rig>.png): each piece at 8 times from the front and from the side, with the hole."""
import os

import bpy
import numpy as np

from . import climb as K
from .rigfile import Skin

PREV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'previews')
TIMES = 8


def ground(big):
    """The soil with the hole: the same profile as in the game."""
    r, deep = (K.BIG_RIM, K.BIG_DEEP) if big else (K.RIM, K.DEEP)
    rings = [(0, -deep), (r * .8, -deep), (r * .93, -deep * .5), (r, 0), (r + .25, .10), (r + .6, 0), (9, 0)]
    N = 48
    vs = [(a * np.sin(2 * np.pi * i / N), a * np.cos(2 * np.pi * i / N), z) for a, z in rings for i in range(N)]
    fs = [(k * N + i, k * N + (i + 1) % N, (k + 1) * N + (i + 1) % N, (k + 1) * N + i) for k in range(len(rings) - 1) for i in range(N)]
    return thing('ground', vs, fs, (.62, .50, .38, 1))


def thing(name, vs, fs, color):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in vs], [], [tuple(int(i) for i in f) for f in fs])
    ob = bpy.data.objects.new(name, me)
    ob.color = color
    bpy.context.scene.collection.objects.link(ob)
    return ob


def sheets(d, rigs):
    from build_climb import maker
    os.makedirs(PREV, exist_ok=True)
    for rig in rigs or K.PIECES:
        g, r, *_, m = maker(d, rig)
        name = next(n['name'] for n in g.nodes if n.get('name', '').endswith('_1') and 'mesh' in n)
        skin = Skin(g, r, [n['name'] for n in g.nodes if 'mesh' in n and n['name'].endswith('_1') and n['name'] != name])
        prim = g.j['meshes'][next(n for n in g.nodes if n.get('name') == name)['mesh']]['primitives'][0]
        faces = g.array(prim['indices']).reshape(-1, 3)
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        ground(m.big)
        body = thing('body', skin.p, faces, (.80, .86, .74, 1))
        body.data.shade_smooth()
        scn = bpy.context.scene
        scn.render.engine = 'BLENDER_WORKBENCH'
        scn.display.shading.light = 'STUDIO'
        scn.display.shading.color_type = 'OBJECT'
        scn.display.shading.show_cavity = scn.display.shading.show_shadows = True
        scn.view_settings.view_transform = 'Standard'
        scn.render.resolution_x, scn.render.resolution_y, scn.render.resolution_percentage = 240, 270, 100
        scn.render.image_settings.file_format = 'PNG'
        cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
        scn.collection.objects.link(cam)
        scn.camera = cam
        k = 1.9 if m.big else 1.0
        cam.data.lens = 62
        views = ((-1.0 * k, -3.9 * k, 1.5 * k), (4.1 * k, -.6 * k, .9 * k))
        lines = []
        for piece, c in m.make().items():
            fr = np.linspace(0, c.n - 1, TIMES).round().astype(int)
            pts = skin.points(c, fr)
            pts[..., 1] -= m.far if piece == 'Shake' else c.root[fr][:, None]
            for at in views:
                aim = np.array([0, -.5 * k, .55 * k])
                import mathutils
                cam.location = at
                cam.rotation_euler = (mathutils.Vector(aim) - cam.location).to_track_quat('-Z', 'Y').to_euler()
                line = []
                for p in pts:
                    body.data.vertices.foreach_set('co', p.astype(np.float32).ravel())
                    body.data.update()
                    line.append(shot())
                lines.append(np.concatenate(line, 1))
            print(rig, piece, len(lines), flush=True)
        a = np.concatenate(lines[::-1], 0)
        img = bpy.data.images.new(rig, a.shape[1], a.shape[0])
        img.pixels.foreach_set(a.ravel())
        img.filepath_raw = os.path.join(PREV, f'climb_{rig}.png')
        img.file_format = 'PNG'
        img.save()


def shot():
    path = os.path.join(PREV, '_climb.png')
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path, check_existing=False)
    a = np.empty(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(img.size[1], img.size[0], 4).copy()
    bpy.data.images.remove(img)
    os.remove(path)
    return a
