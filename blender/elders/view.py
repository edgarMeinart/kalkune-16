"""Plain previews of points and triangles while a look is made."""
import bpy
import numpy as np

import build_chars as C
from zombies.sheets import save, setup, shot  # noqa: F401 (save: sheets.py)

PREV = C.PREV


def show(name, p, f, uv=None, img=None, col=(.6, .6, .6), smooth=True, alpha=False, rough=.6, nrm=None, orm=None, tint=None, cap=None):
    """A static mesh from arrays: triangles f, uv of the points."""
    me = bpy.data.meshes.new(name)
    me.from_pydata(p.tolist(), [], f.tolist())
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Roughness'].default_value = rough
    if uv is not None:
        lay = me.uv_layers.new(name='UVMap')
        i = np.zeros(len(me.loops), np.int32)
        me.loops.foreach_get('vertex_index', i)
        lay.data.foreach_set('uv', uv[i].astype(np.float32).ravel())
    def tex(path, data):
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = bpy.data.images.load(path)
        t.image.colorspace_settings.name = 'Non-Color' if data else 'sRGB'
        if cap and t.image.size[0] > cap:        # as the player sees it
            t.image.scale(cap, cap)
            t.interpolation = 'Closest'
        return t
    if img:
        t = tex(img, False)
        out = t.outputs['Color']
        if tint is not None:
            x = nt.nodes.new('ShaderNodeVectorMath')
            x.operation = 'MULTIPLY'
            x.inputs[1].default_value = tint
            nt.links.new(out, x.inputs[0])
            out = x.outputs[0]
        nt.links.new(out, b.inputs['Base Color'])
        if alpha:
            nt.links.new(t.outputs['Alpha'], b.inputs['Alpha'])
            m.surface_render_method = 'BLENDED' if alpha == 'blend' else 'DITHERED'
    if nrm:
        n = nt.nodes.new('ShaderNodeNormalMap')
        nt.links.new(tex(nrm, True).outputs['Color'], n.inputs['Color'])
        nt.links.new(n.outputs['Normal'], b.inputs['Normal'])
    if orm:
        s = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(tex(orm, True).outputs['Color'], s.inputs['Color'])
        nt.links.new(s.outputs['Green'], b.inputs['Roughness'])
    me.materials.append(m)
    if smooth:
        me.shade_smooth()
    return ob


def camera(w, h, samples=16):
    cam = setup(w, h)
    bpy.context.scene.eevee.taa_render_samples = samples
    cam.data.type = 'ORTHO'
    return cam


def take(cam, at, way, size, w=None, h=None):
    if w:
        bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = w, h
    cam.data.ortho_scale = size
    way = np.array(way, float)
    C.look_at(cam, tuple(np.array(at) + way / np.linalg.norm(way) * 6), tuple(at))
    return shot()
