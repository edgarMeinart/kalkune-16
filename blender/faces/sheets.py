"""Still pictures of the looks of the new body files beside their portraits of the menu, with the light of the portraits."""
import json
import math
import os
import subprocess

try:
    import bpy
except ImportError:         # `sheet` needs only Pillow
    bpy = None
import numpy as np

from zombies.glb import Glb

from . import base as B
from .looks import LOOKS

CHECK = os.path.join(B.CACHE, 'check')
CAP = 256               # px: the web build keeps this much of a texture and shows its texels (tools/textures.mjs)


def material(name, col, orm=None, alpha=False, rough=.8, cap=CAP, normal=None, tint=None):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Roughness'].default_value = rough

    def tex(path, data=False):
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = bpy.data.images.load(path)
        t.image.colorspace_settings.name = 'Non-Color' if data else 'sRGB'
        if max(t.image.size) > cap:
            t.image.scale(cap, cap)
        t.interpolation = 'Closest'
        return t
    t = tex(col)
    out = t.outputs['Color']
    if tint:
        x = nt.nodes.new('ShaderNodeVectorMath')
        x.operation, x.inputs[1].default_value = 'MULTIPLY', tint[:3]
        nt.links.new(out, x.inputs[0])
        out = x.outputs[0]
    nt.links.new(out, b.inputs['Base Color'])
    if alpha:
        nt.links.new(t.outputs['Alpha'], b.inputs['Alpha'])
        m.surface_render_method = 'BLENDED'
    if orm:
        s = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(tex(orm, True).outputs['Color'], s.inputs['Color'])
        nt.links.new(s.outputs['Green'], b.inputs['Roughness'])
    if normal:
        n = nt.nodes.new('ShaderNodeNormalMap')
        nt.links.new(tex(normal, True).outputs['Color'], n.inputs['Color'])
        nt.links.new(n.outputs['Normal'], b.inputs['Normal'])
    return m


def show(name, p, f, uv, mat, n=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(p.tolist(), [], f.tolist())
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if uv is not None:
        i = np.zeros(len(me.loops), np.int32)
        me.loops.foreach_get('vertex_index', i)
        me.uv_layers.new(name='UVMap').data.foreach_set('uv', uv[i].astype(np.float32).ravel())
    me.materials.append(mat)
    me.shade_smooth()
    if n is not None:
        me.normals_split_custom_set_from_vertices(n.tolist())
    return ob


def scene():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.lights, bpy.data.cameras):
        for d in list(coll):
            coll.remove(d)
    s = bpy.context.scene
    s.render.engine = 'BLENDER_EEVEE'
    s.eevee.taa_render_samples = 24
    s.view_settings.view_transform = 'Standard'
    s.render.image_settings.file_format = 'PNG'
    w = s.world = s.world or bpy.data.worlds.new('w')
    bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs[0].default_value, bg.inputs[1].default_value = (.30, .27, .26, 1), .55
    for at, e, col, size in (((-1.6, -2.2, 2.5), 75, (1, .80, .60), .9), ((2.0, -.6, 2.2), 16, (.55, .70, 1), .8), ((1.2, 1.8, 2.6), 40, (.55, .72, 1), .6), ((-1.6, 1.4, 2.4), 45, (1, .78, .5), .5)):
        d = bpy.data.lights.new('l', 'AREA')
        d.energy, d.color, d.size = e, col, size
        o = bpy.data.objects.new('l', d)
        o.location = at
        o.rotation_euler = (np.array((0, 0, 0)))
        from mathutils import Vector
        o.rotation_euler = (Vector((0, -.05, 1.62)) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        s.collection.objects.link(o)
    cam = bpy.data.objects.new('c', bpy.data.cameras.new('c'))
    s.collection.objects.link(cam)
    s.camera = cam
    cam.data.clip_start = .05
    return cam


def check():
    """The new body files without their compression, and their textures as PNG."""
    from elders.merge import PACK
    for b in 'mf':
        subprocess.run([PACK, '-i', os.path.join(B.CACHE, 'out', f'chars_{b}.glb'), '-o', os.path.join(CHECK, f'check_{b}.glb'), '-kn', '-km', '-ke', '-kv', '-noq', '-ac', '-af', '0'], check=True)
    with open(os.path.join(CHECK, 'project.godot'), 'w') as f:
        f.write('config_version=5\n')
    subprocess.run(['godot', '--headless', '--path', CHECK, '--script', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pictures.gd'), '--', CHECK], check=True)


def person(no, meta):
    """The look `no` as the page builds it: its meshes of the new file without what its mask hides."""
    look = meta['looks'][no]
    b = look['body']
    g = Glb(os.path.join(CHECK, f'check_{b}.glb'))
    j = g.j
    bit = look.get('mask', no)
    pic = lambda t: t and os.path.join(CHECK, f"{b}_{j['textures'][t['index']]['extensions']['KHR_texture_basisu']['source']}.png")
    up = lambda v: np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1).astype(float)
    tris = 0
    for name in ([] if look.get('own') else ['body', 'eyes', 'eyebrows', 'eyelashes']) + look['meshes']:
        node = next(n for n in g.nodes if n.get('name') == name)
        for p in j['meshes'][node['mesh']]['primitives']:
            at = p['attributes']
            f = g.array(p['indices']).reshape(-1, 3).astype(int)
            f = f[~((g.array(at['_FEATURE_ID_0'])[:, 0].astype(int)[f] >> bit) & 1).any(1)]
            m = j['materials'][p['material']]
            r = m['pbrMetallicRoughness']
            mat = material(name, pic(r['baseColorTexture']), pic(r.get('metallicRoughnessTexture')), m.get('alphaMode') == 'BLEND', r.get('roughnessFactor', 1), normal=pic(m.get('normalTexture')), tint=r.get('baseColorFactor'))
            show(name, up(g.array(at['POSITION'])), f, g.array(at['TEXCOORD_0']) * (1, -1) + (0, 1), mat, up(g.array(at['NORMAL'])))
            tris += len(f)
    print('[faces] look', no, name, 'triangles', tris, flush=True)
    return look


def shot(cam, path, w, h):
    s = bpy.context.scene
    s.render.resolution_x, s.render.resolution_y = w, h
    s.render.filepath = path
    bpy.ops.render.render(write_still=True)


def aim(cam, at, way, dist, size):
    from mathutils import Vector
    way = Vector(way).normalized()
    cam.data.shift_x = cam.data.shift_y = 0
    cam.data.type, cam.data.sensor_width = 'PERSP', 36
    cam.data.lens = 36 * dist / size
    cam.location = Vector(at) + way * dist
    cam.rotation_euler = (-way).to_track_quat('-Z', 'Y').to_euler()


def as_portrait(cam, d):
    """The camera that likeness.py found, for the standing body."""
    from mathutils import Matrix
    yaw, pitch, roll, s, cx, cy = d['cam']
    a, b, c = np.radians([yaw, pitch, roll])
    R = Matrix.Rotation(-c, 4, 'Y') @ Matrix.Rotation(b, 4, 'X') @ Matrix.Rotation(a, 4, 'Z')
    k = float(d['k'])
    M = R @ Matrix.Translation((0, .10, -1.66 - float(d['up']))) @ Matrix.Scale(1 / k, 4) @ Matrix.Translation(-d['off'])
    cam.data.type, cam.data.sensor_width = 'PERSP', 36
    cam.data.sensor_fit = 'HORIZONTAL'
    cam.data.lens = 36 * 1.3 * s / 90
    cam.data.shift_x, cam.data.shift_y = (44.5 - cx) / 90, -(44.5 - cy) / 90
    cam.matrix_world = M.inverted() @ Matrix.Translation((0, -1.3, 0)) @ Matrix.Rotation(math.pi / 2, 4, 'X')
    cam.scale = (1, 1, 1)


def views(numbers):
    """Renders the pictures of `sheet`: the view of the portrait, the front, from the side, the whole person."""
    with open(os.path.join(B.CACHE, 'out', 'chars_meta.json'), encoding='utf-8') as f:
        meta = json.load(f)
    ids = {d['no']: i for i, d in LOOKS.items()}
    for no in map(int, numbers):
        cam = scene()
        look = person(no, meta)
        file = lambda k: os.path.join(CHECK, f'view_{no}_{k}.png')
        tall = 1.665 if look['body'] == 'm' else 1.54
        if no in ids:
            as_portrait(cam, np.load(os.path.join(B.CACHE, f'{ids[no]}_mesh.npz')))
        else:
            aim(cam, (0, -.06, tall - .02), (.12, -1, -.02), 1.4, .40)
        shot(cam, file(0), 540, 540)
        for k, way in enumerate(((0, -1, 0), (-1, -.75, .05), (1, .35, .05))):
            aim(cam, (0, -.06, tall), way, 1.5, .42)
            shot(cam, file(k + 1), 540, 540)
        aim(cam, (0, 0, .93), (-.35, -1, .08), 5, 1.98)
        shot(cam, file(4), 540, 540)


def sheet(numbers, out):
    """Puts the views beside the portraits (Pillow, no Blender)."""
    from PIL import Image
    numbers = list(map(int, numbers))
    o = Image.new('RGB', (540 * 6, 540 * len(numbers)))
    for r, no in enumerate(numbers):
        p = Image.open(os.path.join(B.ART, f'look_{no}.webp')).convert('RGB')
        for k, im in enumerate([p] + [Image.open(os.path.join(CHECK, f'view_{no}_{k}.png')) for k in range(5)]):
            o.paste(im.convert('RGB').resize((540, 540), Image.NEAREST), (540 * k, 540 * r))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    o.save(out)
