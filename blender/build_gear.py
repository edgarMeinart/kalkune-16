"""Build web/public/gear.glb: the Soviet hand grenades (F-1, RGD-5, RDG-2B) and the place of the arms dealer.

Run headless (does not touch the house scene or the Blender preferences):
    blender -b -P blender/build_gear.py

Environment switches for iteration:
    GEAR_ONLY=gr_f1,shop       only these roots (comma list): no web/public files
    GEAR_FAST=1                bakes with few samples
    GEAR_SHOTS=<directory>     pictures of the result (WebP)
    GEAR_BLEND=<file.blend>    saves the scene (for the QA scripts)

Conventions: metres; the code below works in Blender axes (+Z up, +Y forward, +X right), the GLB has the axes of the game
(+Y up, -Z forward): game (x, y, z) = Blender (x, z, -y). The grenades are modelled in millimetres with the tools of
blender/build_attachments.py; `finish` scales to metres.

Nodes:
    gr_f1, gr_rgd5   root empty at the centre of the body, the fuze up. Children <root>_body, <root>_pin (origin at the
                     pin hole, the game pulls it along local +X) and <root>_lever (origin at its hinge on the fuze; it
                     hangs on the game +Z side and flies off turning about local X)
    gr_rdg2          the same with gr_rdg2_body and gr_rdg2_cap (origin at the centre of its lower face)
    shop             origin on the ground, the customer on the game -Z side. Children shop_body (wood, canvas, props),
                     shop_glass (the lit glass of the lamp, material shop_glow) and the empties shop_dealer, shop_lamp,
                     shop_gun_0..3 (rack, barrel up) and shop_gun_4..7 (on the counter, left side up)

Textures: data/polyhaven (planks, linen; CC0) and bakes of procedural materials. The GLB holds them at 512 px at most.
Outputs: data/glb/gear.glb (raw) -> web/public/gear.glb (gltfpack, the options of tools/pack_glb.sh), web/public/gear_meta.json
"""
import json, math, os, random, shutil, subprocess, sys, tempfile, time
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Vector, noise as mnoise
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_A = os.path.join(ROOT, 'blender', 'build_attachments.py')
A = {'__file__': _A, '__name__': 'k16attach'}
exec(compile(open(_A).read(), _A, 'exec'), A)          # helpers only (its main() does not run)
P = A['P']
link, select_only, bbox, pixels, write_png = P['link'], P['select_only'], P['bbox'], P['pixels'], P['write_png']
fbm, height_to_normal = P['fbm'], P['height_to_normal']
solid, ext, box, cbox, cext, ccyl, lathe, cyl, screw, gear, loft, rrect, finish = (A[k] for k in (
    'solid', 'ext', 'box', 'cbox', 'cext', 'ccyl', 'lathe', 'cyl', 'screw', 'gear', 'loft', 'rrect', 'finish'))

ONLY = set(filter(None, os.environ.get('GEAR_ONLY', '').split(',')))
SHOTS = os.environ.get('GEAR_SHOTS')
P['FAST'] = os.environ.get('GEAR_FAST') == '1'
TMP = P['TEX'] = tempfile.mkdtemp(prefix='k16gear')
RES = (512, 512, 256)           # colour, normal, AO/roughness/metal
SIZE = 512
HAVEN = os.path.join(ROOT, 'data', 'polyhaven', 'textures')
META = {}

# ----------------------------------------------------------------------------- bake materials

CAST, BARE, CARD = (0.16, 0.15, 0.14), (0.45, 0.43, 0.40), (0.42, 0.31, 0.17)
A['MATS'].update({
    # name: colour, roughness, metallic, wear, colour of the worn edges, metallic of them, grain (bump, mm)
    'f1': ((0.050, 0.049, 0.022), 0.54, 0.0, 0.62, CAST, 0.7, 0.075),
    'f1p': ((0.060, 0.059, 0.026), 0.50, 0.0, 0.55, CAST, 0.7, 0.075),
    'rgdp': ((0.075, 0.080, 0.023), 0.36, 0.0, 0.45, CAST, 0.8, 0.014),
    'rgd': ((0.068, 0.070, 0.021), 0.36, 0.0, 0.45, (0.20, 0.19, 0.17), 0.8, 0.014),
    'zinc': ((0.43, 0.36, 0.21), 0.34, 1.0, 0.45, (0.52, 0.50, 0.46), 1.0, 0.010),
    'lever': ((0.40, 0.375, 0.29), 0.36, 1.0, 0.45, (0.55, 0.54, 0.51), 1.0, 0.012),
    'wire': ((0.46, 0.44, 0.40), 0.30, 1.0, 0.3, BARE, 1.0, 0.004),
    'card': ((0.285, 0.165, 0.050), 0.48, 0.0, 0.40, CARD, 0.0, 0.030),
    'lid': ((0.225, 0.125, 0.040), 0.55, 0.0, 0.45, CARD, 0.0, 0.030),
    'gauze': ((0.34, 0.285, 0.185), 0.95, 0.0, 0.0, CARD, 0.0, 0.140),
    'match': ((0.055, 0.030, 0.026), 0.90, 0.0, 0.0, CARD, 0.0, 0.120),
    'tin': ((0.36, 0.37, 0.36), 0.42, 0.85, 0.55, (0.55, 0.55, 0.53), 1.0, 0.030),
    'green': ((0.066, 0.070, 0.029), 0.48, 0.0, 0.95, (0.17, 0.10, 0.055), 0.4, 0.030),
    'iron': ((0.115, 0.095, 0.075), 0.62, 0.75, 0.7, (0.26, 0.24, 0.21), 0.9, 0.060),
    'bakelite': ((0.165, 0.036, 0.011), 0.30, 0.0, 0.55, (0.34, 0.11, 0.035), 0.0, 0.020),
    'enamelw': ((0.62, 0.61, 0.56), 0.24, 0.0, 0.55, (0.03, 0.035, 0.05), 0.0, 0.006),
    'enamelb': ((0.030, 0.060, 0.20), 0.24, 0.0, 0.2, (0.03, 0.03, 0.03), 0.0, 0.006),
    'carton': ((0.36, 0.245, 0.125), 0.82, 0.0, 0.5, (0.46, 0.34, 0.20), 0.0, 0.020),
    'copper': ((0.40, 0.19, 0.10), 0.36, 1.0, 0.3, (0.55, 0.30, 0.17), 1.0, 0.004),
    'lacquer': ((0.150, 0.130, 0.065), 0.32, 0.7, 0.4, (0.24, 0.22, 0.18), 1.0, 0.004),
    'black': ((0.022, 0.022, 0.022), 0.55, 0.0, 0.75, (0.20, 0.19, 0.17), 0.7, 0.080),
    'plug': ((0.17, 0.035, 0.018), 0.45, 0.0, 0.3, (0.24, 0.08, 0.05), 0.0, 0.010),
})


def text_tris(s, size, x, y, align='CENTER', squeeze=1.0, stencil=False):
    """Triangles (2D points) of the string in the font of Blender, `size` = the height of the capitals."""
    cu = bpy.data.curves.new('t', 'FONT')
    cu.body, cu.align_x, cu.size, cu.resolution_u = s, align, 1.0, 3
    ob = link(bpy.data.objects.new('t', cu))
    dg = bpy.context.evaluated_depsgraph_get()
    me = ob.evaluated_get(dg).to_mesh()
    me.calc_loop_triangles()
    v = np.array([p.co[:2] for p in me.vertices], np.float64).reshape(-1, 2)
    t = np.array([q.vertices[:] for q in me.loop_triangles], np.int64).reshape(-1, 3)
    ob.evaluated_get(dg).to_mesh_clear()
    bpy.data.objects.remove(ob, do_unlink=True)
    k = size / 0.729                                       # the capitals of the font are 0.729 high
    return (v * (k * squeeze, k) + (x, y))[t]


def raster(tris, w, h, k=3):
    """Coverage (h, w) of the triangles (pixels, y up); k x k samples per pixel."""
    m = np.zeros((h * k, w * k), bool)
    for a, b, c in np.asarray(tris) * k:
        d = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        x0, y0 = np.maximum(np.floor(np.minimum(np.minimum(a, b), c)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(np.maximum(np.maximum(a, b), c)).astype(int) + 1, (w * k, h * k))
        if abs(d) < 1e-9 or x1 <= x0 or y1 <= y0:
            continue
        X, Y = np.arange(x0, x1) + 0.5, (np.arange(y0, y1) + 0.5)[:, None]
        r = ((b[0] - X) * (c[1] - Y) - (b[1] - Y) * (c[0] - X)) / d
        t = ((c[0] - X) * (a[1] - Y) - (c[1] - Y) * (a[0] - X)) / d
        m[y0:y1, x0:x1] |= (r >= 0) & (t >= 0) & (r + t <= 1)
    return m.reshape(h, k, w, k).mean((1, 3)).astype(np.float32)


def text_mask(w, h, items, bridges=False):
    """Printed text: items = [(string, cap height, x, y, squeeze), ...] in pixels, y = the base line from below.
    `bridges` cuts the gaps of a stencil plate through the letters with a closed ring."""
    m = np.zeros((h, w), np.float32)
    for s, size, x, y, sq in items:
        one = raster(text_tris(s, size, x, y, squeeze=sq), w, h)
        if bridges:
            wide = lambda q: text_tris(q + '.', size, 0, 0, 'LEFT', sq)[..., 0].max() - dot
            dot = text_tris('.', size, 0, 0, 'LEFT', sq)[..., 0].max()
            left = x - wide(s) / 2
            for i, ch in enumerate(s):
                if ch in 'АОРБДФ0689':
                    c = left + (wide(s[:i]) + wide(s[:i + 1])) / 2 + size * (0.02 if ch != 'Ф' else 0.24)
                    g = max(1.0, size * 0.075)
                    one[int(y - 1):int(y + size + 2), int(round(c - g / 2)):int(round(c + g / 2))] = 0
        m = np.maximum(m, one)
    return m


def label_image(name, rgb, alpha):
    h, w = alpha.shape
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.alpha_mode = 'CHANNEL_PACKED'
    px = np.ones((h, w, 4), np.float32)
    px[..., :3], px[..., 3] = rgb, alpha
    img.pixels.foreach_set(px.ravel())
    img.pack()
    return img


def decal(mname, img, uv, wear=0.55, x0=0.0, depth=0.0):
    """Prints `img` on the bake material `mname`. uv = ('cyl', angle in degrees, z0 mm, width mm, height mm) round the
    Z axis at x = `x0` mm or ('plane', origin mm, u axis, v axis, width mm, height mm, normal); `depth` sinks the print."""
    for edge in (False, True):
        m = A['mat'](mname, edge)
        d = P['M'][m.name]
        nt = m.node_tree
        N, L = nt.nodes, nt.links

        def math_(op, a, b=None):
            n = N.new('ShaderNodeMath')
            n.operation = op
            for i, v in enumerate((a, b)):
                if isinstance(v, (int, float)):
                    n.inputs[i].default_value = v
                elif v is not None:
                    L.new(v, n.inputs[i])
            return n.outputs[0]

        def dot(sock, axis):
            n = N.new('ShaderNodeVectorMath')
            n.operation = 'DOT_PRODUCT'
            L.new(sock, n.inputs[0])
            n.inputs[1].default_value = axis
            return n.outputs['Value']
        co = N.new('ShaderNodeTexCoord').outputs['Object']
        if x0:
            sh = N.new('ShaderNodeVectorMath')
            L.new(co, sh.inputs[0])
            sh.inputs[1].default_value = (-x0 / 1000, 0, 0)
            co = sh.outputs[0]
        gate = 1.0
        if uv[0] == 'cyl':
            _, ang, z0, w, h, r = uv
            t = math.radians(ang)
            x, y = dot(co, (math.cos(t), math.sin(t), 0)), dot(co, (-math.sin(t), math.cos(t), 0))
            u = math_('MULTIPLY', math_('ARCTAN2', y, x), r / w)
            v = math_('DIVIDE', math_('SUBTRACT', dot(co, (0, 0, 1000)), z0), h)
        else:
            _, o, ua, va, w, h, nor = uv
            o = Vector(o)
            u = math_('DIVIDE', math_('SUBTRACT', dot(co, Vector(ua) * 1000), o.dot(Vector(ua))), w)
            v = math_('DIVIDE', math_('SUBTRACT', dot(co, Vector(va) * 1000), o.dot(Vector(va))), h)
            gate = math_('GREATER_THAN', dot(N.new('ShaderNodeNewGeometry').outputs['True Normal'], nor), 0.7)
        cv = N.new('ShaderNodeCombineXYZ')
        L.new(math_('ADD', u, 0.5), cv.inputs[0])
        L.new(math_('ADD', v, 0.5), cv.inputs[1])
        tx = N.new('ShaderNodeTexImage')
        tx.image, tx.extension = img, 'CLIP'
        L.new(cv.outputs[0], tx.inputs['Vector'])
        ns = N.new('ShaderNodeTexNoise')
        ns.inputs['Scale'].default_value, ns.inputs['Detail'].default_value = 420, 6
        L.new(co, ns.inputs['Vector'])
        worn = N.new('ShaderNodeMapRange')
        L.new(next(q for q in ns.outputs if q.type == 'VALUE'), worn.inputs['Value'])
        worn.inputs['From Min'].default_value, worn.inputs['From Max'].default_value = 0.60, 0.68
        a = math_('MULTIPLY', tx.outputs['Alpha'], math_('SUBTRACT', 1.0, math_('MULTIPLY', worn.outputs[0], wear)))
        if gate != 1.0:
            a = math_('MULTIPLY', a, gate)
        mx = N.new('ShaderNodeMixRGB')
        L.new(a, mx.inputs[0])
        L.new(d['col'], mx.inputs[1])
        L.new(tx.outputs['Color'], mx.inputs[2])
        d['col'] = mx.outputs[0]
        flat = N.new('ShaderNodeMixRGB')                     # paint and paper are no metal
        L.new(a, flat.inputs[0])
        L.new(d['metal'], flat.inputs[1])
        flat.inputs[2].default_value = (0, 0, 0, 1)
        d['metal'] = flat.outputs[0]
        if depth:
            b = N.new('ShaderNodeBump')
            b.invert = True
            b.inputs['Strength'].default_value, b.inputs['Distance'].default_value = 1.0, depth / 1000
            L.new(a, b.inputs['Height'])
            L.new(d['bsdf'].inputs['Normal'].links[0].from_socket, b.inputs['Normal'])
            L.new(b.outputs[0], d['bsdf'].inputs['Normal'])


def weather(mname, bump, scale, edge, amount, dirt=0.7, stain=0.3, radius=1.2, wear=0.34):
    """Second layer of a bake material for things at 30 cm from the eye: a cast or rolled relief (`bump` mm of a noise of
    `scale` per metre), paint rubbed off on the convex edges down to `edge` (colour, metallic), dirt in the grooves."""
    for v in (False, True):
        m = A['mat'](mname, v)
        d = P['M'][m.name]
        nt = m.node_tree
        N, L = nt.nodes, nt.links

        def node(kind, **inputs):
            n = N.new('ShaderNode' + kind)
            for k, q in inputs.items():
                s = n.inputs[k.replace('_', ' ')]
                if isinstance(q, (int, float, tuple)):
                    s.default_value = q
                else:
                    L.new(q, s)
            return n

        def math_(op, a, b):
            n = N.new('ShaderNodeMath')
            n.operation = op
            for i, q in enumerate((a, b)):
                if isinstance(q, (int, float)):
                    n.inputs[i].default_value = q
                else:
                    L.new(q, n.inputs[i])
            return n.outputs[0]

        def ramp(q, a, b, lo=0.0, hi=1.0):
            n = node('MapRange', Value=q, From_Min=a, From_Max=b, To_Min=lo, To_Max=hi)
            n.interpolation_type = 'SMOOTHSTEP'
            return n.outputs[0]

        def noise(sc, detail):
            n = node('TexNoise', Vector=co, Scale=sc, Detail=detail)
            return next(o for o in n.outputs if o.type == 'VALUE')

        def mix(f, a, b, mode='MIX'):
            n = N.new('ShaderNodeMixRGB')
            n.blend_type = mode
            for i, q in enumerate((f, a, b)):
                if isinstance(q, tuple):
                    n.inputs[i].default_value = (*q, 1)
                elif isinstance(q, float):
                    n.inputs[i].default_value = q
                else:
                    L.new(q, n.inputs[i])
            return n.outputs[0]
        co = N.new('ShaderNodeTexCoord').outputs['Object']
        bev = node('Bevel', Radius=radius / 1000)
        bev.samples = 12
        dot = N.new('ShaderNodeVectorMath')
        dot.operation = 'DOT_PRODUCT'
        L.new(bev.outputs[0], dot.inputs[0])
        L.new(N.new('ShaderNodeNewGeometry').outputs['True Normal'], dot.inputs[1])
        near = ramp(math_('SUBTRACT', 1.0, dot.outputs['Value']), 0.004, 0.10)
        ao = node('AmbientOcclusion', Distance=0.005)
        ao.samples, ao.only_local = 16, True
        open_ = ramp(ao.outputs['AO'], 0.55, 0.92)
        cav = math_('SUBTRACT', 1.0, ramp(ao.outputs['AO'], 0.35, 0.97))
        fine, big = noise(320, 9), noise(48, 5)
        val = math_('ADD', math_('MULTIPLY', math_('MULTIPLY', near, open_), 0.52), math_('MULTIPLY', math_('SUBTRACT', fine, 0.5), 1.5))
        mask = math_('MULTIPLY', ramp(val, wear, wear + 0.12), amount)
        col = mix(1.0, d['col'], node('CombineColor', Red=ramp(big, 0.3, 0.7, 1 - stain, 1 + stain), Green=ramp(big, 0.3, 0.7, 1 - stain, 1 + stain),
                                      Blue=ramp(big, 0.3, 0.7, 1 - stain * 1.2, 1 + stain * 0.7)).outputs[0], 'MULTIPLY')
        dust = math_('MULTIPLY', math_('MULTIPLY', cav, dirt), ramp(fine, 0.25, 0.6, 0.55, 1.0))
        d['col'] = mix(mask, mix(dust, col, (0.030, 0.024, 0.015)), edge[0])
        d['rough'] = mix(mask, mix(dust, math_('ADD', d['rough'], math_('MULTIPLY', math_('SUBTRACT', big, 0.5), 0.35)), (0.88, 0.88, 0.88)), (0.40, 0.40, 0.40))
        d['metal'] = mix(mask, d['metal'], (edge[1],) * 3)
        prev = d['bsdf'].inputs['Normal'].links[0].from_socket
        b = node('Bump', Strength=1.0, Distance=bump / 1000, Height=math_('ADD', noise(scale, 5), math_('MULTIPLY', mask, -0.25)), Normal=prev)
        L.new(b.outputs[0], d['bsdf'].inputs['Normal'])


INK = (0.018, 0.017, 0.016)


def srgb(c):
    c = np.asarray(c, np.float64)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - 0.055)


# ----------------------------------------------------------------------------- modelling helpers (mm)

def catmull(pts, n):
    """n points along a Catmull-Rom curve, even in length."""
    q = [Vector(p) for p in pts]
    q = [q[0] * 2 - q[1]] + q + [q[-1] * 2 - q[-2]]
    out = []
    for i in range(1, len(q) - 2):
        a, b, c, d = q[i - 1:i + 3]
        for k in range(12):
            t = k / 12
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    out.append(q[-2])
    s = [0.0]
    for a, b in zip(out, out[1:]):
        s.append(s[-1] + (b - a).length)
    res, j = [], 0
    for k in range(n):
        d = s[-1] * k / (n - 1)
        while j < len(s) - 2 and s[j + 1] < d:
            j += 1
        res.append(out[j].lerp(out[j + 1], (d - s[j]) / max(s[j + 1] - s[j], 1e-9)))
    return res


def frames(pts, closed=False):
    """A frame that does not twist along the points: [(point, side, up), ...]."""
    n = len(pts)
    tan = [((pts[(i + 1) % n] if closed or i < n - 1 else pts[i]) - (pts[i - 1] if closed or i else pts[i])).normalized() for i in range(n)]
    up = min((Vector(a) for a in ((1, 0, 0), (0, 1, 0), (0, 0, 1))), key=lambda a: abs(a.dot(tan[0])))
    out = []
    for p, t in zip(pts, tan):
        side = t.cross(up).normalized()
        up = side.cross(t).normalized()
        out.append((p, side, up))
    return out


def tube_bm(pts, r, n=6, closed=False, cap=True):
    bm = bmesh.new()
    pts = [Vector(p) for p in pts]
    rings = []
    for i, (p, s, u) in enumerate(frames(pts, closed)):
        q = r[i] if isinstance(r, (list, tuple)) else r
        rings.append([bm.verts.new(p + (s * math.cos(2 * math.pi * k / n) + u * math.sin(2 * math.pi * k / n)) * q) for k in range(n)])
    for Q, R in list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else []):
        for k in range(n):
            bm.faces.new((Q[k], Q[(k + 1) % n], R[(k + 1) % n], R[k]))
    if cap and not closed:
        bm.faces.new(rings[0])
        bm.faces.new(rings[-1])
    return bm


def tube(pts, r, m, n=6, closed=False, **kw):
    return solid(tube_bm(pts, r, n, closed), m, **kw)


def strip(path, sec, m, scale=None):
    """A sheet metal strip: the closed section [(x, d), ...] (d = along the normal of the strip) swept on (y, z) points."""
    bm = bmesh.new()
    pts = [Vector((0, *p)) for p in path]
    rings = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        nor = Vector((1, 0, 0)).cross(t)
        k = scale[i] if scale else 1
        rings.append([bm.verts.new(p + Vector((x * k, 0, 0)) + nor * d) for x, d in sec])
    n = len(sec)
    for Q, R in zip(rings, rings[1:]):
        for k in range(n):
            bm.faces.new((Q[k], Q[(k + 1) % n], R[(k + 1) % n], R[k]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    return solid(bm, m)


# ----------------------------------------------------------------------------- the fuze UZRGM (F-1, RGD-5)

def fuze_tube(zt):
    """The tube of the striker: its top at `zt`, 31 mm above the collar of the body; cut open on the side of the lever."""
    z0 = zt - 31
    lathe([(z0 - 2, 0), (z0 - 2, 8.6), (z0 + 1.0, 8.6), (z0 + 1.6, 8.0), (z0 + 1.6, 6.6), (z0 + 3.4, 6.4), (z0 + 3.4, 5.5), (zt - 0.7, 5.5), (zt, 4.9),
           (zt, 3.7), (zt - 9, 3.7), (zt - 9, 0)], 'zinc', 'Z', n=20,
          cuts=[cbox((-7, 7), (-8, -2.2), (zt - 6.5, zt + 2)), cbox((-7, 7), (-8, -4.1), (zt - 13, zt - 5.5)), ccyl('X', (0, 1.4, zt - 9.5), 1.25, 3, 8, 8)])
    lathe([(zt - 9.4, 0), (zt - 9.4, 2.7), (zt - 2.2, 2.7), (zt - 1.6, 2.1), (zt - 1.6, 0)], 'wire', 'Z', n=10)          # the striker
    return z0


def fuze_lever(zt, out, down):
    """The safety lever: a collar round the tube and the strip that goes out to radius `out` and down to z = `down`."""
    zr = zt - 21.5
    lathe([(zr - 3.2, 5.55), (zr - 3.2, 6.5), (zr + 3.2, 6.5), (zr + 3.2, 5.55)], 'lever', 'Z', n=20, closed=True)
    for s in (-1, 1):                                        # the ears that the pin goes through
        ext([(-4.6, zr - 3.0), (-9.0, zr - 2.6), (-9.0, zr + 3.4), (-4.6, zr + 3.6), (2.0, zr + 2.4), (2.0, zr - 2.4)], 'X', s * 5.7, s * 6.9, 'lever', 0)
    pts = catmull([(0, -6.0, zr + 1.2), (0, -11.5, zr + 3.4), (0, -17.5, zr + 1.6), (0, -out + 5.5, zr - 7.5), (0, -out + 0.6, zr - 15.5),
                   (0, -out, zr - 25), (0, -out - 0.2, (zr - 25 + down) / 2), (0, -out + 1.2, down)], 15)
    sec = [(-6.2, 1.5), (-5.6, 0.45), (0, 0.5), (5.6, 0.45), (6.2, 1.5), (6.9, 1.3), (6.1, -0.5), (0, -0.5), (-6.1, -0.5), (-6.9, 1.3)]
    strip([(p.y, p.z) for p in pts], sec, 'lever', [0.86, 0.86, 0.9] + [1.0] * 11 + [0.92])
    return zr


def fuze_pin(zr):
    """The cotter pin across the fuze and the split ring that hangs on its eye."""
    wire = [(-10.5, 1.9, zr + 1.6), (-9.0, 1.0, zr + 0.5), (-6, 0.45, zr), (8.4, 0.45, zr), (10.6, 1.5, zr), (12.6, 0.8, zr), (12.6, -0.8, zr),
            (10.6, -1.5, zr), (8.4, -0.45, zr), (-6, -0.45, zr), (-8.6, -0.9, zr - 0.6), (-9.8, -1.6, zr - 2.0)]
    tube(wire, 0.62, 'wire', 5)
    t, R = math.radians(24), 12.4
    c = Vector((11.2, 0, zr)) + Vector((math.sin(t), 0, -math.cos(t))) * (R - 0.4)
    a, b = Vector((0, 1, 0)), Vector((math.sin(t), 0, -math.cos(t)))
    nor = a.cross(b)
    k = 35
    tube([c + (a * math.cos(q) + b * math.sin(q)) * R + nor * (i / (k - 1) - 0.5) * 1.9
          for i in range(k) for q in [math.radians(150 + 455 * i / (k - 1))]], 0.72, 'wire', 5)


def grenade(root, zt, body, out, down):
    fuze_tube(zt)
    body()
    parts = [whole(lambda: finish(f'{root}_body', 'body'))]
    zr = fuze_lever(zt, out, down)
    parts.append(finish(f'{root}_lever', 'lever'))
    fuze_pin(zr)
    parts.append(finish(f'{root}_pin', 'pin'))
    return dict(parts=parts, origins={f'{root}_lever': (0, -6.0, zr + 1.2), f'{root}_pin': (5.5, 0, zr)})


F1_R = ([-36, -28, -20, -11, -3, 6, 14, 21, 26, 30], [17.6, 23.0, 26.0, 27.35, 27.5, 26.4, 23.6, 19.8, 16.2, 13.8])


def f1_body(cols=8, rows=(-36, -20.8, -5, 10.8, 25), depth=2.9):
    """The cast body: 32 blocks (4 rows of 8) between V grooves."""
    bm = bmesh.new()
    zs = []
    for a, b in zip(rows, rows[1:]):
        zs += [(a, 1.0, 0), (a + 2.1, 0, 0), ((a + b) / 2, 0, 1), (b - 2.1, 0, 0)]
    zs.append((rows[-1], 1.0, 0))
    rings = []
    for z, g, mid in zs:
        R = float(np.interp(z, *F1_R))
        ring = []
        for i in range(cols):
            w = 2.3 / R
            for da, gv, m in ((0, 1.0, 0), (w, 0, 0), (math.pi / cols, 0, 1), (2 * math.pi / cols - w, 0, 0)):
                t = 2 * math.pi * i / cols + da + math.pi / 8
                r = R - depth * max(g, gv) * min(1, R / 20) + (0.45 * mid + 0.5 * m) * (1 - max(g, gv))
                ring.append(bm.verts.new((r * math.cos(t), r * math.sin(t), z)))
        rings.append(ring)
    n = len(rings[0])
    for Q, R in zip(rings, rings[1:]):
        for k in range(n):
            bm.faces.new((Q[k], Q[(k + 1) % n], R[(k + 1) % n], R[k]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    solid(bm, 'f1')


def f1():
    f1_body()
    lathe([(-43, 0), (-43, 11.6), (-41.8, 12.6), (-37.4, 13.6), (-35, 15.2), (-34, 12)], 'f1', 'Z', n=20)
    lathe([(23, 13), (24.4, 14.6), (30.5, 13.9), (31.6, 12.7), (35.4, 12.3), (36.4, 13.0), (39.6, 12.8), (42.2, 11.6), (43, 10.4), (43, 0)], 'f1', 'Z', n=20)


def rgd5():
    R, H = 28.4, 38.0
    prof = [(-H, 0), (-H, 8.5)]
    for i in range(1, 9):                                    # a capsule: rounded ends, short straight walls
        t = math.pi / 2 * i / 8
        prof.append((-7.5 - (H - 7.5) * math.cos(t) * 0.995, max(8.5, R * math.sin(t) ** 0.86)))
    prof += [(-1.5, R), (-1.1, 29.9), (-0.4, 30.5), (0.6, 30.5), (1.3, 29.9), (1.7, R)]
    for i in range(8, 1, -1):
        t = math.pi / 2 * i / 8
        prof.append((7.5 + (33.5 - 7.5) * math.cos(t), R * math.sin(t) ** 0.86))
    prof += [(33.4, 11.4), (34.4, 10.6), (39.6, 10.4), (40.4, 9.6), (43.2, 9.5), (44.2, 8.9), (44.2, 0)]
    prof = [p for i, p in enumerate(prof) if i == 0 or math.dist(p, prof[i - 1]) > 0.05]
    lathe(prof, 'rgd', 'Z', n=28)


def rdg2():
    # the tube: rolled board with rims at both ends, a sunk disc below
    lathe([(-118.4, 0), (-118.4, 21.4), (-120.6, 21.5), (-121, 21.9), (-121, 22.7), (-120.4, 23), (120.2, 23), (120.8, 22.6), (120.8, 21.8), (120.3, 21.4),
           (108, 21.4), (108, 0)], 'card', 'Z', n=36)
    # under the cap: the paper diaphragm, the head of the igniter and the string of the striker
    lathe([(107.4, 0), (107.4, 13.5), (109.2, 13.2), (109.6, 12.4), (109.6, 7.4), (111.4, 7.0), (112.2, 5.4), (112.4, 0)], 'match', 'Z', n=20)
    tape = [(0, 15, -118.0), (0, 18.6, -119.4), (0, 21.0, -121.8), (0, 23.6, -121.9), (0, 24.0, -118.6), (0, 23.9, -108)]
    strip([(p.y, p.z) for p in catmull(tape, 9)], [(-7, 0), (-3, 0.35), (2, 0.1), (7, 0.3), (7, -0.45), (0, -0.4), (-7, -0.5)], 'gauze')
    body = finish('gr_rdg2_body', 'body')
    # the cap: a board disc with a turned rim and the gauze tape to pull it off
    lathe([(112.8, 0), (112.8, 20.6), (113.2, 21.2), (118.6, 21.2), (119.4, 20.6), (119.4, 19.6), (117.4, 19.0), (117.2, 0)], 'lid', 'Z', n=32)
    lathe([(116.8, 0), (116.8, 8.0), (118.0, 7.6), (118.4, 0)], 'match', 'Z', n=16)
    tape = [(0, 13, 117.9), (0, 2, 119.2), (0, -10, 118.9), (0, -17.8, 119.6), (0, -21.6, 122.6), (0, -25.6, 121.8), (0, -25.6, 115), (0, -24.4, 106), (0, -24.8, 99)]
    strip([(p.y, p.z) for p in catmull(tape, 16)], [(-8, 0.1), (-3, 0.5), (3, 0.0), (8, 0.4), (8, -0.4), (2, -0.7), (-8, -0.6)], 'gauze',
          [1 + 0.06 * math.sin(i * 2.1) for i in range(16)])
    return dict(parts=[body, finish('gr_rdg2_cap', 'cap')], origins={'gr_rdg2_cap': (0, 0, 112.8)})


def grenade_labels():
    weather('f1', 0.34, 620, ((0.105, 0.092, 0.076), 0.75), 0.88, 0.85, 0.30, 1.4, 0.25)
    weather('rgd', 0.045, 900, ((0.17, 0.155, 0.13), 0.80), 0.8, 0.6, 0.20, 1.0, 0.28)
    weather('zinc', 0.02, 1500, ((0.40, 0.39, 0.36), 1.0), 0.6, 0.75, 0.25, 0.7)
    weather('lever', 0.03, 1300, ((0.46, 0.45, 0.42), 1.0), 0.7, 0.55, 0.28, 0.8)
    weather('card', 0.10, 700, ((0.36, 0.27, 0.16), 0.0), 0.75, 0.6, 0.20, 1.6)
    weather('lid', 0.10, 700, ((0.34, 0.25, 0.15), 0.0), 0.75, 0.7, 0.20, 1.4)
    weather('gauze', 0.40, 1100, ((0.40, 0.35, 0.25), 0.0), 0.3, 0.6, 0.35, 0.6)
    m = text_mask(512, 256, [('А-145-74', 74, 256, 150, 0.88), ('Т', 74, 256, 18, 0.95)])
    decal('rgd', label_image('rgd5', INK, m), ('cyl', 90, 1, 62, 31, 28.4), 0.6)
    decal('lever', label_image('uzrgm', (0.10, 0.09, 0.07), np.rot90(text_mask(256, 128, [('УЗРГМ  386-81', 50, 128, 40, 0.46)]), 1)),
          ('plane', (0, 0, -4), (1, 0, 0), (0, 0, 1), 11, 40, (0, -1, 0)), 0.3)
    # the smoke grenade: the big stencil along the tube and the pasted instruction
    # the wound layers of the tube
    v, u = np.meshgrid((np.arange(768) + 0.5) / 768 * 242, (np.arange(512) + 0.5) / 512 * 144.5, indexing='ij')
    t = (v / 72 + u / 144.5) % 1.0 * 72
    seam = np.exp(-((t - 36) / 0.55) ** 2) * 0.75 + np.exp(-((t - 37.4) / 0.9) ** 2) * 0.25
    decal('card', label_image('wound', (0.085, 0.046, 0.018), seam.astype(np.float32)), ('cyl', 0, 0, 144.5, 242, 23), 0.2)
    m = np.rot90(text_mask(512, 128, [('РДГ-2Б', 88, 178, 22, 0.95), ('17-83-Т', 32, 446, 22, 0.9)]), 1)
    decal('card', label_image('rdg', INK, m), ('cyl', 200, 0, 30, 120, 23), 0.5)
    w, h = 384, 512
    red = np.zeros((h, w), np.float32)
    red[h - 104:h - 14, 14:w - 14] = 1
    head = text_mask(w, h, [('ДЫМОВАЯ', 34, w / 2, h - 56, 1.05), ('ГРАНАТА', 26, w / 2, h - 94, 1.05)])
    lines = [('РДГ-2Б', 66, w / 2, 322, 1.0), ('БЕЛЫЙ ДЫМ', 27, w / 2, 280, 1.0), ('1. СНЯТЬ КРЫШКУ', 19, w / 2, 222, 1.0), ('2. ЧИРКНУТЬ ТЁРКОЙ', 19, w / 2, 190, 1.0),
             ('ПО ГОЛОВКЕ ЗАПАЛА', 19, w / 2, 158, 1.0), ('3. БРОСИТЬ', 19, w / 2, 126, 1.0), ('ОСТОРОЖНО: ОГОНЬ!', 21, w / 2, 76, 1.0), ('ГОСТ В 11780-83  П. 17', 14, w / 2, 30, 1.0)]
    ink = text_mask(w, h, lines)
    ink[108:111, 30:w - 30] = ink[258:261, 30:w - 30] = 1
    paper = np.array((0.50, 0.42, 0.26)) * (0.82 + 0.3 * fbm(h, w, 5, 4, seed='gear:1'))[..., None]
    rgb = paper * (1 - red[..., None]) + np.array((0.36, 0.035, 0.018)) * red[..., None]
    rgb = rgb * (1 - ink[..., None] * 0.9) + np.array(INK) * ink[..., None] * 0.9
    rgb = rgb * (1 - head[..., None]) + np.array((0.52, 0.45, 0.30)) * head[..., None]
    decal('card', label_image('rdg_label', rgb, np.ones((h, w), np.float32)), ('cyl', 60, 14, 57, 76, 23), 0.35)
    # stains, thumb dirt and scuffs over everything
    f, g = fbm(768, 512, 4, 6, seed='gear:5'), fbm(768, 512, 8, 4, (1, 5), seed='gear:6')
    dirt = np.clip((f - 0.53) * 4, 0, 1) * 0.42 + np.clip((g - 0.63) * 6, 0, 1) * 0.22
    dirt += 0.55 * np.exp(-(v / 7)) + 0.55 * np.exp(-((242 - v) / 7))
    decal('card', label_image('stains', (0.060, 0.038, 0.020), np.clip(dirt, 0, 0.75).astype(np.float32)), ('cyl', 0, 0, 144.5, 242, 23), 0.0)


# ----------------------------------------------------------------------------- the atlas and the bake

def unwrap(parts, side, gap):
    """One atlas for all parts at one scale (the packer of build_attachments.py for a small map)."""
    todo = []
    for ob in parts:
        uvs = ob.data.uv_layers
        while len(uvs):
            uvs.remove(uvs[0])
        uvs.new(name='UVMap')
        todo += [(ob, loops, *A['flat_box'](p)) for loops, p in A['charts'](ob)]

    def boxes(scale):
        return [(int(math.ceil(d[0] * scale)) + gap, int(math.ceil(d[1] * scale)) + gap) for _, _, _, d in todo]
    lo, hi, at = 0.05, 8.0, None
    while hi - lo > 0.004 or at is None:
        mid = (lo + hi) / 2
        got = A['skyline'](boxes(mid), side - gap) if max(max(b) for b in boxes(mid)) < side else None
        if got:
            lo, at = mid, got
        else:
            hi = mid
    uv = {ob.name: np.zeros((len(ob.data.loops), 2), np.float32) for ob in parts}
    for (ob, loops, q, _), (x, y) in zip(todo, at):
        uv[ob.name][loops] = (q * lo + (x + gap, y + gap)) / side
    for ob in parts:
        ob.data.uv_layers[0].data.foreach_set('uv', uv[ob.name].ravel())
    print(f'UV atlas: {len(todo)} charts, {lo:.2f} px/mm', flush=True)


def bake_parts(parts, name, gap=2):
    """One atlas and one material for the parts (their places in the scene keep them apart in the bake)."""
    unwrap(parts, SIZE, gap)
    copies = []
    for ob in parts:
        c = link(ob.copy())
        c.data = ob.data.copy()
        copies.append(c)
    select_only(copies, copies[0])
    if len(copies) > 1:
        bpy.ops.object.join()
    one = bpy.context.view_layer.objects.active
    one.name = 'bake'
    paths = P['bake'](one, name, RES)
    bpy.data.objects.remove(one, do_unlink=True)
    m = P['export_material'](name, paths)
    for ob in parts:
        ob.data.materials.clear()
        ob.data.materials.append(m)
        ob.data.polygons.foreach_set('material_index', [0] * len(ob.data.polygons))
    return m


def whole(make):
    """Runs `make` without the search for hidden faces (it opens the deep corners of the grooves)."""
    keep, A['drop_hidden'] = A['drop_hidden'], lambda ob: 0
    out = make()
    A['drop_hidden'] = keep
    return out


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def build_grenades():
    grenade_labels()
    todo = {'gr_f1': lambda: grenade('gr_f1', 74.0, f1, 31.6, -26), 'gr_rgd5': lambda: grenade('gr_rgd5', 69.0 + 7, rgd5, 34.0, -24), 'gr_rdg2': rdg2}
    out = []
    for root, make in todo.items():
        if ONLY and root not in ONLY:
            continue
        r = make()
        bake_parts(r['parts'], 'gear_' + root[3:])
        rob = link(bpy.data.objects.new(root, None))
        rob.empty_display_size = 0.03
        for ob in r['parts']:
            o = Vector(r['origins'].get(ob.name, (0, 0, 0))) / 1000
            ob.data.transform(Matrix.Translation(-o))
            ob.location = o
            ob.parent = rob
        bpy.context.view_layer.update()
        n = sum(tri_count(ob) for ob in r['parts'])
        lo, hi = bbox(r['parts'][:1])
        print(f'{root}: {n} triangles, body {[round(v * 1000, 1) for v in hi - lo]} mm', flush=True)
        if n > 3000:
            raise SystemExit(f'{root}: more than 3000 triangles')
        META['grenades'] = META.get('grenades', {})
        META['grenades'][root] = dict(triangles=n, body=box_game(lo, hi), all=box_game(*bbox(r['parts'])),
                                      nodes={ob.name: vec_game(ob.location) for ob in r['parts']})
        out.append(dict(root=rob, parts=r['parts']))
    return out


def vec_game(v):
    return [round(v[0], 4) + 0.0, round(v[2], 4) + 0.0, round(-v[1], 4) + 0.0]


def box_game(lo, hi):
    a, b = vec_game(lo), vec_game(hi)
    return [a[0], a[1], b[2], b[0], b[1], a[2]]


# ----------------------------------------------------------------------------- the textures of the shop

def load_px(path):
    """(h, w, 3) as the file has it (sRGB or data), row 0 at the TOP."""
    img = bpy.data.images.load(path)
    a = pixels(img)[::-1, :, :3].astype(np.float64)
    bpy.data.images.remove(img)
    return a


def resize(a, h, w):
    """Area average (down) with a wrap-free linear step (up)."""
    def one(a, n):
        m = a.shape[0]
        c = np.concatenate([np.zeros((1, *a.shape[1:])), np.cumsum(a, 0)])
        e = np.linspace(0, m, n + 1)
        k = np.minimum(e.astype(int), m - 1)
        f = (e - k).reshape(-1, *[1] * (a.ndim - 1))
        q = c[k] * (1 - f) + c[k + 1] * f
        return (q[1:] - q[:-1]) * n / m
    return one(one(a, h).swapaxes(0, 1), w).swapaxes(0, 1)


# the trim sheet: strips along U (one tile = TILE metres of the grain), rows from the top in px
STRIPS = {'raw0': 64, 'raw1': 64, 'green': 84, 'f1': 84, 'ammo': 84, 'white': 76, 'straw': 36, 'rope': 20}
TILE = 0.815
_y = 0
SPAN = {}
for _k, _h in STRIPS.items():
    SPAN[_k] = (1 - (_y + _h - 1.5) / 512, 1 - (_y + 1.5) / 512)         # v of the lower and the upper edge
    _y += _h


def wood_maps():
    col, nrm, rgh = np.zeros((512, 512, 3)), np.zeros((512, 512, 3)), np.zeros((512, 512))
    hv = lambda n: load_px(os.path.join(HAVEN, n))
    pc, pn, pr = hv('brown_planks_03_diff_1k.jpg'), hv('brown_planks_03_nor_gl_1k.jpg'), hv('brown_planks_03_rough_1k.jpg')[..., 0]
    gc, gn, gr = hv('green_rough_planks_diff_1k.jpg'), hv('green_rough_planks_nor_gl_1k.jpg'), hv('green_rough_planks_rough_1k.jpg')[..., 0]

    def norm(a):
        a = a * 2 - 1
        return a / np.linalg.norm(a, axis=2, keepdims=True) * 0.5 + 0.5
    y = 0
    for name, h in STRIPS.items():
        s = slice(y, y + h)
        y += h
        if name in ('raw0', 'raw1'):
            x0, x1 = (131, 243) if name == 'raw0' else (578, 674)
            c = resize(np.rot90(pc[:, x0:x1]), h, 512)
            n = np.rot90(pn[:, x0:x1])
            n = np.dstack([1 - n[..., 1], n[..., 0], n[..., 2]])                # the picture turned 90 degrees
            lum = c.mean(2, keepdims=True)
            warm = np.array((1.22, 1.03, 0.80)) if name == 'raw0' else np.array((1.10, 0.92, 0.72))
            col[s] = np.clip((lum * 0.75 + c * 0.25) * warm * 1.12, 0, 1)
            nrm[s], rgh[s] = norm(resize(n, h, 512)), resize(np.rot90(pr[:, x0:x1]), h, 512)
        elif name in ('green', 'f1', 'ammo', 'white'):
            y0, y1 = dict(green=(348, 544), f1=(562, 752), ammo=(770, 962), white=(168, 330))[name]
            c = gc[y0:y1]
            paint = np.clip((c[..., 1] - c[..., 0] - 0.015) / 0.05, 0, 1)[..., None]
            lum = c.mean(2, keepdims=True)
            k = lum / np.median(lum)
            if name == 'white':
                painted, chip = np.array((0.83, 0.80, 0.70)) * k ** 0.5, np.array((0.44, 0.37, 0.29)) * (0.55 + lum * 0.6)
            else:
                painted, chip = np.array((0.345, 0.340, 0.222)) * k ** 0.8, np.array((0.60, 0.51, 0.38)) * (0.35 + lum * 0.75)
                paint = 1 - (1 - paint) * 0.72
            c = resize(painted * paint + chip * (1 - paint), h, 512)
            paint = resize(paint, h, 512)
            if name in ('f1', 'ammo'):
                items = [('Ф-1  20 ШТ.', 30, 200, 40, 0.92), ('УЗРГМ  БРУТТО 16 КГ', 14, 200, 13, 1.0), ('71-83', 24, 412, 27, 0.9)] if name == 'f1' else \
                        [('7,62  ПС гс', 30, 192, 40, 0.92), ('1320 ШТ.  539/04-86', 14, 192, 13, 1.0), ('Т', 40, 420, 24, 1.0)]
                ink = text_mask(512, h, items, True)[::-1, :, None] * (0.35 + 0.65 * paint) * 0.86
                c = c * (1 - ink) + np.array((0.075, 0.073, 0.068)) * ink
            col[s] = np.clip(c, 0, 1)
            nrm[s], rgh[s] = norm(resize(gn[y0:y1], h, 512)), np.clip(resize(gr[y0:y1], h, 512) * 0.9 + 0.12, 0, 1)
        elif name == 'straw':
            rng = np.random.default_rng(7)
            hm, tone = np.zeros((h * 3, 512)), np.zeros((h * 3, 512))
            for i in range(620):                                               # stalks over each other
                x, yy, l, sl = rng.integers(512), rng.uniform(0, h * 3), rng.integers(60, 230), rng.normal(0, 0.10)
                r, t = rng.uniform(1.2, 2.4), rng.uniform(0.55, 1.12)
                for dx in range(l):
                    q = yy + sl * dx
                    for d in range(-3, 4):
                        a = 1 - ((int(q) + d + 0.5 - q) / r) ** 2
                        if a > 0:
                            u, v = (x + dx) % 512, (int(q) + d) % (h * 3)
                            hm[v, u], tone[v, u] = i / 620 + a * 0.25, t * (0.55 + 0.45 * a)
            hm, tone = hm.reshape(h, 3, 512).mean(1), tone.reshape(h, 3, 512).mean(1)
            col[s] = np.clip(np.array((0.80, 0.66, 0.36)) * tone[..., None], 0, 1)
            nrm[s], rgh[s] = height_to_normal(hm, 5.0)[:, :, :3], 0.86
        else:
            u, v = np.meshgrid(np.arange(512), np.arange(h))
            a = np.sin((u / 512 * 32 + v / h * 1.0) * 2 * math.pi)              # three strand hemp rope
            f = fbm(h, 512, 6, 3, seed='gear:2')
            col[s] = np.clip(np.array((0.56, 0.47, 0.33)) * (0.72 + 0.28 * a + 0.35 * (f - 0.5))[..., None], 0, 1)
            nrm[s], rgh[s] = height_to_normal(a * 0.5, 1.6)[:, :, :3], 0.92
    return col, nrm, rgh


CANVAS = 0.9        # metres of one tile of the canvas


def canvas_maps():
    c = resize(load_px(os.path.join(HAVEN, 'rough_linen_diff_2k.jpg')), 512, 512).mean(2)
    n = resize(load_px(os.path.join(HAVEN, 'rough_linen_nor_gl_2k.jpg')), 512, 512) * 2 - 1
    d = (c - c.mean()) / c.std()
    big, mid = fbm(512, 512, 3, 5, seed='gear:3') - 0.5, fbm(512, 512, 12, 4, seed='gear:4') - 0.5
    t = 1 + 0.085 * d + 0.11 * big + 0.16 * mid
    col = np.array((0.520, 0.490, 0.350)) * t[..., None]
    fade = np.clip(big * 2.4 + 0.15, 0, 1)[..., None] * 0.25                 # sun bleached patches
    col = col * (1 - fade) + np.array((0.62, 0.58, 0.45)) * t[..., None] * fade
    hm = np.zeros((512, 512))
    x = np.arange(512)
    # the lapped seam between two widths of cloth: a step and two rows of stitches
    hm[:, 40:58] += 1.0
    for q in (43, 54):
        st = (np.sin(x / 512 * 2 * math.pi * 64) > -0.2).astype(float)
        hm[:, q] += st * 0.8
        col[:, q] *= (1 + 0.28 * st)[:, None]
        col[:, q + 1] *= 0.86
    col[:, 58:61] *= 0.72
    col[:, 38:40] *= 0.84
    n[..., :2] = n[..., :2] * 1.6 + (height_to_normal(hm, 1.1)[..., :2] * 2 - 1)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return np.clip(col, 0, 1), n * 0.5 + 0.5, np.clip(0.90 - 0.10 * big, 0, 1)


def map_material(name, col, nrm, rgh, half=256):
    paths = {k: os.path.join(TMP, f'{name}_{k}.png') for k in ('col', 'nrm', 'orm')}
    write_png(paths['col'], col[::-1].astype(np.float32))
    write_png(paths['nrm'], nrm[::-1].astype(np.float32))
    r = resize(rgh[..., None], half, half)[..., 0]
    write_png(paths['orm'], np.dstack([np.ones_like(r), r, np.zeros_like(r)])[::-1].astype(np.float32))
    return P['export_material'](name, paths)


# ----------------------------------------------------------------------------- the props of the shop (mm, one atlas)

def p_zinc():
    """A sealed zinc box of cartridges (5.45): seam round the top, pressed lid."""
    w, d, h = 166, 78, 98
    solid_box = rrect(0, 0, 2 * w, 2 * d, 22, 2)
    ext(solid_box, 'Z', 0, h - 5, 'tin', 0)
    ext(rrect(0, 0, 2 * w + 8, 2 * d + 8, 25, 2), 'Z', h - 6, h, 'tin', 0)
    ext(rrect(0, 0, 2 * w - 26, 2 * d - 26, 16, 2), 'Z', h - 2, h + 2.4, 'tin', 0)


def p_can():
    """The green box of a machine gun belt: hinged lid, clasp, wire handle."""
    ext(rrect(0, 0, 230, 92, 12, 2), 'Z', 0, 146, 'green', 0)
    ext(rrect(0, 0, 238, 100, 14, 2), 'Z', 144, 168, 'green', 2.4)
    box((-118.5, -112), (-26, 26), (40, 132), 'green', 0)
    box((114.5, 123), (-13, 13), (96, 160), 'iron', 0)
    tube([(121, -17, 128), (127, -17, 132), (127, 17, 132), (121, 17, 128)], 2.2, 'iron', 3)
    tube([(-46, 0, 167), (-44, 0, 186), (-32, 0, 194), (32, 0, 194), (44, 0, 186), (46, 0, 167)], 3.4, 'iron', 5)
    box((-90, 90), (47, 48.6), (24, 30), 'green', 0)
    box((-90, 90), (47, 48.6), (108, 114), 'green', 0)


def p_f1low():
    """An F-1 of the open crates: a plain oval, the grooves come from the picture (prop_labels)."""
    lathe([(-43, 0), (-43, 12.4), (-37, 14.6), (-34, 19.4), (-21, 25.8), (-5, 27.4), (10, 25.2), (21, 19.6), (25, 15.6), (27, 13.8), (43, 11.6), (43, 0)], 'f1p', 'Z', n=12)
    lathe([(42, 9), (52, 7.6), (52, 0)], 'plug', 'Z', n=8)


def p_rgdlow():
    lathe([(-38, 0), (-36, 12), (-26, 23), (-1.8, 28.4), (0, 30.6), (1.8, 28.4), (15, 26.6), (27, 18.6), (33, 11.0), (40, 10), (40, 0)], 'rgdp', 'Z', n=11)
    lathe([(39, 8.6), (48, 7.6), (48, 0)], 'plug', 'Z', n=8)


def p_round():
    lathe([(0, 0), (0, 5.6), (30, 5.1), (33, 4.3), (38.6, 4.2)], 'lacquer', 'Z', n=6)
    lathe([(38.4, 3.95), (48, 2.9), (56, 0)], 'copper', 'Z', n=6)


def p_mag():
    """An AK-74 magazine of brown plastic."""
    def sec(t):                                              # along the bend, from the mouth down
        a = 0.62 * t
        c = Vector((0, 78 * (1 - math.cos(a)) * 1.6, -178 * math.sin(a) / 0.62))
        return c, a
    bm = bmesh.new()
    rings = []
    for i in range(7):
        c, a = sec(i / 6)
        w, l = 11.5 + 0.6 * i / 6, 30.0
        ring = []
        for x, y in ((-w, -l + 4), (-w * 0.62, -l), (w * 0.62, -l), (w, -l + 4), (w, l - 6), (w * 0.8, l), (-w * 0.8, l), (-w, l - 6)):
            ring.append(bm.verts.new(c + Vector((x, y * math.cos(a), y * math.sin(a)))))
        rings.append(ring)
    for Q, R in zip(rings, rings[1:]):
        for k in range(8):
            bm.faces.new((Q[k], Q[(k + 1) % 8], R[(k + 1) % 8], R[k]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    solid(bm, 'bakelite')
    box((-9.5, 9.5), (-27, 26), (-2, 9), 'iron', 0)
    box((-12.6, 12.6), (-34, -26), (-14, 2), 'iron', 0)
    c, a = sec(1)
    box((-13.4, 13.4), (-33, 33), (-5, 2), 'bakelite', 0, xf=Matrix.Translation(c) @ Matrix.Rotation(a, 4, 'X'))
    for s in (-1, 1):                                        # ribs
        for y in (-10, 10):
            tube([sec(t)[0] + Vector((s * 11.8, y * math.cos(sec(t)[1]), y * math.sin(sec(t)[1]))) for t in (0.12, 0.5, 0.9)], 1.9, 'bakelite', 3)


def p_binoc():
    """Field glasses 8 x 30."""
    for s in (-1, 1):
        lathe([(-46, 0), (-46, 13), (-37, 13.4), (-33, 11), (-25, 11.5), (-23, 17), (22, 21), (24, 22.8), (46, 23), (46, 19.6), (41, 18.6), (41, 0)],
              'black', 'Z', (s * 31, 0, 0), 10)
        lathe([(40.6, 0), (40.6, 18.4), (42.2, 0)], 'glass', 'Z', (s * 31, 0, 0), 10)
        box((min(s * 6, s * 40), max(s * 6, s * 40)), (-14, 14), (-24, 10), 'black', 0)
    lathe([(-36, 0), (-36, 7), (-26, 7.4), (-25, 5), (28, 5), (29, 6.6), (35, 6.6), (35, 0)], 'iron', 'Z', (0, -2, 0), 8)
    for z in (-22, 22):
        box((-22, 22), (-7, 2.4), (z - 3, z + 3), 'black', 0)


def p_carton():
    box((-42, 42), (-29, 29), (0, 47), 'carton', 0.9)


def p_latch():
    """A clasp of a crate; it stands on the face y = 0."""
    box((-17, 17), (-1, 2.4), (-52, 16), 'iron', 0)
    ext([(2.2, -4), (6.4, -4), (8, 0), (6.4, 4), (2.2, 4)], 'X', -20, 20, 'iron', 0)
    box((-11, 11), (2, 5.4), (-40, -3), 'iron', 0)


def p_mug():
    lathe([(0, 0), (0, 36), (2, 39), (78, 41), (78, 40), (6, 37.4), (5, 0)], 'enamelw', 'Z', n=12)
    lathe([(76.4, 41), (78.6, 42.8), (79.4, 40.4)], 'enamelb', 'Z', n=12, closed=True)
    tube(catmull([(39.5, 0, 64), (58, 0, 66), (66, 0, 46), (56, 0, 24), (39, 0, 18)], 6), 4.0, 'enamelw', 5)


def p_ring():
    """A brass eyelet of the tarpaulin; it lies on z = 0."""
    lathe([(-1.5, 9), (-1.5, 17), (1.2, 17), (2.6, 14), (2.0, 9.6)], 'zinc', 'Z', n=8, closed=True)


def p_lamp():
    """A storm lantern: tank, burner, chimney, air tubes, the wire guard, the bail. Its glass is shop_glass."""
    lathe([(0, 0), (0, 66), (3, 70), (9, 70), (12, 67), (38, 67), (43, 64), (52, 46), (56, 30), (70, 29), (74, 44), (79, 44), (80, 0)], 'green', 'Z', n=16)
    lathe([(48, 6), (60, 14), (62, 14), (62, 0)], 'zinc', 'Z', (44, 0, 0), 8)
    lathe([(79, 0), (79, 24), (88, 23), (96, 14), (97, 0)], 'zinc', 'Z', n=12)                                    # the burner
    lathe([(180, 31), (181, 42), (188, 42), (192, 38), (206, 36), (208, 40), (212, 40), (222, 30), (226, 22), (242, 20), (246, 0)], 'green', 'Z', n=12)
    lathe([(176, 29), (180, 31), (184, 31), (184, 0)], 'green', 'Z', n=12)
    for s in (-1, 1):
        tube(catmull([(s * 58, 0, 40), (s * 72, 0, 62), (s * 76, 0, 120), (s * 74, 0, 180), (s * 58, 0, 214), (s * 32, 0, 218)], 8), 7.0, 'green', 6)
        tube(catmull([(0, s * 44, 78), (0, s * 53, 100), (0, s * 53, 150), (0, s * 41, 186)], 6), 1.3, 'iron', 3)
        lathe([(-3, 0), (-3, 6), (3, 6), (3, 0)], 'iron', 'X', (s * 80, 0, 196), 8)
    tube([(54 * math.cos(t), 54 * math.sin(t), 124) for t in [2 * math.pi * i / 20 for i in range(16)]], 1.3, 'iron', 3, closed=True)
    tube(catmull([(-80, 0, 196), (-84, 0, 236), (-52, 0, 286), (0, 0, 304), (52, 0, 286), (84, 0, 236), (80, 0, 196)], 13), 1.9, 'iron', 4)


PROTO = dict(zinc=p_zinc, can=p_can, f1low=p_f1low, rgdlow=p_rgdlow, round=p_round, mag=p_mag, binoc=p_binoc, carton=p_carton, latch=p_latch, mug=p_mug,
             ring=p_ring, lamp=p_lamp)


def prop_labels(at):
    # the grooves of the F-1 in the crates
    v, u = np.meshgrid((np.arange(192) + 0.5) / 192 * 64 - 38, (np.arange(384) + 0.5) / 384 * 8, indexing='ij')
    du = np.abs(u - np.round(u)) * 21.0 * np.interp(v, *F1_R) / 27.5
    dv = np.min([np.abs(v - g) for g in (-36, -20.8, -5, 10.8, 25)], axis=0)
    groove = np.clip(1.7 - np.minimum(du, dv) / 1.5, 0, 1) * (v < 26.5)
    decal('f1p', label_image('grooves', (0.012, 0.011, 0.007), (groove * 0.85).astype(np.float32)), ('cyl', 0, -6, 144.5, 64, 23), 0.0, at['f1low'], 2.0)
    m = text_mask(512, 160, [('5,45 ПС гс', 52, 256, 92, 1.0), ('1080 ШТ.   270-85', 28, 256, 40, 1.0), ('188', 20, 256, 8, 1.0)], True)
    for s in (1, -1):
        decal('tin', label_image('zinc', INK, m), ('plane', (at['zinc'], 78 * s, 47), (-s, 0, 0), (0, 0, 1), 230, 72, (0, s, 0)), 0.35)
    m = text_mask(512, 256, [('7,62 ЛПС', 70, 256, 130, 0.95), ('ЛЕНТА 100', 46, 256, 50, 0.95)], True)
    decal('green', label_image('can', (0.50, 0.47, 0.36), m), ('plane', (at['can'], 46, 70), (-1, 0, 0), (0, 0, 1), 150, 70, (0, 1, 0)), 0.5)
    w, h = 512, 280
    ink = text_mask(w, h, [('20 ПАТРОНОВ', 42, 256, 196, 1.0), ('7,62x39', 74, 256, 96, 1.0), ('ПС  539-86', 32, 256, 36, 1.0)])
    ink[176:181, 30:-30] = 1
    decal('carton', label_image('carton', (0.10, 0.045, 0.03), ink), ('plane', (at['carton'], 0, 47), (-1, 0, 0), (0, -1, 0), 74, 42, (0, 0, 1)), 0.3)
    decal('carton', label_image('carton2', (0.10, 0.045, 0.03), ink), ('plane', (at['carton'], 29, 23), (-1, 0, 0), (0, 0, 1), 74, 40, (0, 1, 0)), 0.3)


def build_props():
    """Bakes the props; returns their meshes (metres, local origin) and the material."""
    at = {k: i * 600 for i, k in enumerate(PROTO)}
    prop_labels(at)
    parts = {}
    for k, make in PROTO.items():
        make()
        parts[k] = finish('p_' + k, 'prop')
        parts[k].location.x = at[k] / 1000
    bpy.context.view_layer.update()
    m = bake_parts(list(parts.values()), 'shop_props')
    out = {}
    for k, ob in parts.items():
        me = ob.data
        uv = me.uv_layers[0].data
        out[k] = ([v.co.copy() for v in me.vertices], [(tuple(p.vertices), [tuple(uv[i].uv) for i in p.loop_indices]) for p in me.polygons])
        print(f'  prop {k}: {tri_count(ob)} triangles', flush=True)
        bpy.data.objects.remove(ob, do_unlink=True)
    return out, m


# ----------------------------------------------------------------------------- the shop (metres)

RNG = random.Random(16)
BUF = dict(v=[], f=[], uv=[], col=[], mat=[], smooth=[])
SOLIDS = []                      # collision boxes (game axes)
WOOD, CLOTH, PROPS = 0, 1, 2


def put(verts, faces, mat, tint=(1, 1, 1), xf=None, smooth=True):
    """faces = [(vertex indices, uv per corner[, tint]), ...]"""
    o = len(BUF['v'])
    BUF['v'] += [tuple(xf @ Vector(v)) if xf is not None else tuple(v) for v in verts]
    for f in faces:
        BUF['f'].append([o + i for i in f[0]])
        BUF['uv'].append(f[1])
        t = f[2] if len(f) > 2 else tint
        BUF['col'].append(t if isinstance(t, list) else [t] * len(f[0]))
        BUF['mat'].append(mat)
        BUF['smooth'].append(smooth)


def T(x=0, y=0, z=0, rx=0, ry=0, rz=0):
    r = lambda a, k: Matrix.Rotation(math.radians(a), 4, k)
    return Matrix.Translation((x, y, z)) @ r(rz, 'Z') @ r(ry, 'Y') @ r(rx, 'X')


def shade(lo=0.80, hi=1.0, hue=0.03):
    k = RNG.uniform(lo, hi)
    return tuple(min(1, k * (1 + RNG.uniform(-hue, hue))) for _ in range(3))


def board(l, w, t, xf, kind='raw0', tint=None, bevel=0.004, u0=None, skip=()):
    """A board: length along X, width along Z, thickness along Y, its centre at 0; the face +Y is the good side. The
    stencils of a printed strip read from +Y. `skip` = the local face normals to leave out ('+y', ...)."""
    tint = tint or shade()
    b = min(bevel, t * 0.32, w * 0.3)
    X, Y, Z = l / 2, t / 2, w / 2
    v0, v1 = SPAN[kind]
    printed = u0 is not None
    u0 = 0.5 if printed else RNG.random()
    kv = min(1.0, w / (STRIPS[kind] * TILE / 512))
    shift = 0 if printed else RNG.uniform(-1, 1) * (1 - kv) / 2

    def uv(p, n):
        across = p[2] / w if abs(n[1]) >= abs(n[2]) else p[1] / w + (0.12 if n[2] > 0 else -0.12)
        if abs(n[0]) > 0.7:                                  # the end grain: a short piece of the strip
            return (u0 + p[1] / TILE + 0.13, v0 + (v1 - v0) * (0.5 + shift + kv * p[2] / w * 0.98))
        s = -1 if n[1] > 0.3 else 1
        return (u0 + s * p[0] / TILE, v0 + (v1 - v0) * min(0.99, max(0.01, 0.5 + shift + kv * across * 0.98)))
    verts, faces = [], []
    if b < 0.0005 or bevel == 0:
        cs = [(sx * X, sy * Y, sz * Z) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
        for ax, sg, idx in ((0, -1, (0, 1, 3, 2)), (0, 1, (4, 6, 7, 5)), (1, -1, (0, 4, 5, 1)), (1, 1, (2, 3, 7, 6)), (2, -1, (0, 2, 6, 4)), (2, 1, (1, 5, 7, 3))):
            if ('+' if sg > 0 else '-') + 'xyz'[ax] in skip:
                continue
            n = [0, 0, 0]
            n[ax] = sg
            o = len(verts)
            verts += [cs[i] for i in idx]
            faces.append((range(o, o + 4), [uv(cs[i], n) for i in idx]))
        put(verts, faces, WOOD, tint, xf, False)
        return
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = (v.co.x * l, v.co.y * t, v.co.z * w)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=1, affect='EDGES', profile=0.5)
    bm.normal_update()
    bm.verts.index_update()
    lite = tuple(min(1, c * 1.22) for c in tint)             # the rubbed edges
    for f in bm.faces:
        n = f.normal
        if any(abs(n[a]) > 0.99 and ('+' if n[a] > 0 else '-') + 'xyz'[a] in skip for a in range(3)):
            continue
        faces.append(([v.index for v in f.verts], [uv(v.co, n) for v in f.verts], tint if max(map(abs, n)) > 0.99 else lite))
    put([v.co.copy() for v in bm.verts], faces, WOOD, tint, xf)
    bm.free()


def pole(p, q, r0, r1=None, n=10, kind='raw1', tint=None, wob=0.006, seg=4):
    """A rough round pole."""
    p, q = Vector(p), Vector(q)
    r1 = r1 or r0
    pts = [p.lerp(q, i / seg) + (Vector((RNG.uniform(-1, 1), RNG.uniform(-1, 1), RNG.uniform(-1, 1))) * wob if 0 < i < seg else Vector()) for i in range(seg + 1)]
    rope_like(pts, [r0 + (r1 - r0) * i / seg for i in range(seg + 1)], n, kind, tint or shade(0.72, 0.95), 1 / TILE)


def rope_like(pts, r, n, kind, tint, ku, closed=False):
    """A tube on the trim sheet: the strip goes up and back round the section, so it has no seam."""
    pts = [Vector(p) for p in pts]
    v0, v1 = SPAN[kind]
    verts, faces, u, us = [], [], RNG.random(), []
    fr = frames(pts, closed)
    for i, (p, s, up) in enumerate(fr):
        q = r[i] if isinstance(r, list) else r
        if i:
            u += (p - pts[i - 1]).length * ku
        us.append(u)
        verts += [p + (s * math.cos(2 * math.pi * k / n) + up * math.sin(2 * math.pi * k / n)) * q for k in range(n)]
    v = lambda k: v0 + (v1 - v0) * (1 - abs(2 * (k + 0.25 * (n % 2)) / n - 1))
    m = len(pts)
    pairs = [(i, i + 1) for i in range(m - 1)] + ([(m - 1, 0)] if closed else [])
    for i, j in pairs:
        ub = us[j] if j else us[i] + (pts[0] - pts[-1]).length * ku
        for k in range(n):
            w = (k + 1) % n
            faces.append(((i * n + k, i * n + w, j * n + w, j * n + k), [(us[i], v(k)), (us[i], v(k + 1)), (ub, v(k + 1)), (ub, v(k))]))
    if not closed:
        for i, order in ((0, range(n - 1, -1, -1)), (m - 1, range(n))):
            faces.append(([i * n + k for k in order], [(us[i] + 0.02 * math.cos(6.283 * k / n), (v0 + v1) / 2 + (v1 - v0) * 0.4 * math.sin(6.283 * k / n)) for k in order]))
    # `frames` gives side x up = -tangent: turn the faces outward
    c = (verts[faces[0][0][0]] + verts[faces[0][0][2]]) / 2 - (pts[0] + pts[1]) / 2
    a, b, d = (verts[i] for i in faces[0][0][:3])
    if (b - a).cross(d - a).dot(c) < 0:
        faces = [(list(f[0])[::-1], list(f[1])[::-1]) for f in faces]
    put(verts, faces, WOOD, tint)


def rope(pts, r=0.006, n=5, **kw):
    rope_like(pts, r, n, 'rope', shade(0.8, 1.0), 1 / 0.5, **kw)


def lashing(c, axis, r, turns=3, r0=0.006):
    """Turns of a rope round a pole."""
    a = Vector(axis).normalized()
    s = a.orthogonal().normalized()
    u = a.cross(s)
    k = turns * 7
    rope([Vector(c) + (s * math.cos(t) + u * math.sin(t)) * (r + r0 * 0.7) + a * (i / k - 0.5) * turns * r0 * 2.3
          for i in range(k + 1) for t in [2 * math.pi * i / 7]], r0, 3)


def prop(kind, xf, tint=None, keep=None):
    verts, polys = PROPMESH[kind]
    if keep:
        polys = [p for p in polys if any(keep(xf @ verts[i]) for i in p[0])]
    used = sorted({i for p in polys for i in p[0]})
    at = {i: k for k, i in enumerate(used)}
    put([verts[i] for i in used], [([at[i] for i in p[0]], p[1]) for p in polys], PROPS, tint or shade(0.85, 1.0, 0.015), xf)


CL, CW, CH, CT = 0.68, 0.42, 0.28, 0.018        # a crate: length, depth, height, thickness of its boards


def crate(xf, kind='ammo', lid=True, handles=(), covered=False):
    """A green army crate; its stencilled front looks to +Y, its floor on z = 0. `covered`: another one stands on it."""
    tone = shade(0.82, 1.0, 0.02)
    h2 = (CH - 0.004) / 2
    near = lambda: tuple(c * RNG.uniform(0.93, 1.0) for c in tone)
    for i in range(2):
        z = 0.001 + h2 / 2 + i * (h2 + 0.002)
        board(CL, h2, CT, xf @ T(0, CW / 2 - CT / 2, z), kind if i else 'green', near(), 0.003, u0=0.5 if i else None)
        board(CL, h2, CT, xf @ T(0, -CW / 2 + CT / 2, z, rz=180), 'green', near(), 0)
        for s in (-1, 1):
            board(CW - 2 * CT - 0.002, h2, CT, xf @ T(s * (CL / 2 - CT / 2 - 0.012), 0, z, rz=-90 * s), 'green', near(), 0)
    for s in (-1, 1):                                        # cleats on the ends, the posts of the front
        board(CW - 0.05, 0.05, 0.022, xf @ T(s * (CL / 2 - 0.001), 0, CH * 0.72, rz=-90 * s), 'green', near(), 0.003, skip=('-y',))
        if s in handles:
            pts = [(s * (CL / 2 + 0.010), -0.09, CH * 0.70), (s * (CL / 2 + 0.030), -0.075, CH * 0.60), (s * (CL / 2 + 0.036), 0, CH * 0.50),
                   (s * (CL / 2 + 0.030), 0.075, CH * 0.60), (s * (CL / 2 + 0.010), 0.09, CH * 0.70)]
            rope([xf @ Vector(p) for p in pts], 0.008, 4)
    if not lid:
        for i in range(2):
            board(CL - 0.03, CW / 2 - CT - 0.006, CT, xf @ T(0, (i - 0.5) * (CW / 2 - CT), CT, rx=90), 'raw1', None, 0)
        return
    for i in range(3):
        d = (CW + 0.012 - 0.004) / 3
        board(CL + 0.012, d, CT, xf @ T(0, (i - 1) * (d + 0.002), CH + CT / 2 + 0.001, rx=90), 'green', near(), 0 if covered else 0.003, skip=('-y',))
    for s in (-1, 1):
        prop('latch', xf @ T(s * CL * 0.36, CW / 2 + 0.0005, CH + 0.002))


TOPZ = 0.878                     # the top of the counter and of the table


def straw(xf, l, w, z, n):
    """A bed of straw with loose stalks."""
    nx, ny = 11, 7
    f = lambda x, y: z + 0.030 * mnoise.noise(Vector((x * 9 + z * 40, y * 9, z * 7))) + 0.012 * mnoise.noise(Vector((x * 31, y * 31, 5)))
    verts = [(-l / 2 + l * i / (nx - 1), -w / 2 + w * j / (ny - 1), f(-l / 2 + l * i / (nx - 1), -w / 2 + w * j / (ny - 1))) for j in range(ny) for i in range(nx)]
    v0, v1 = SPAN['straw']
    faces = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            u, k = 0.37 * j + i * 0.11, (v0, v1) if j % 2 else (v1, v0)
            q, c = (a, a + 1, a + nx + 1, a + nx), [(u, k[0]), (u + 0.11, k[0]), (u + 0.11, k[1]), (u, k[1])]
            faces += [([q[e] for e in o], [c[e] for e in o]) for o in ((0, 1, 2), (0, 2, 3))]
    put(verts, faces, WOOD, (0.86, 0.84, 0.80), xf)
    for i in range(n):
        x, y, a = RNG.uniform(-0.47, 0.47) * l, RNG.uniform(-0.46, 0.46) * w, RNG.uniform(0, math.pi)
        k = RNG.uniform(0.05, 0.12)
        d = Vector((math.cos(a), math.sin(a), RNG.uniform(-0.25, 0.32)))
        m = Vector((x, y, f(x, y) + 0.004))
        p, q = m - d * k, m + d * k
        for e in (p, q):                                     # the stalks stay inside the boards
            e.x, e.y = max(-l / 2, min(l / 2, e.x)), max(-w / 2, min(w / 2, e.y))
            e.z = max(e.z, z - 0.03)
        m.z += RNG.uniform(0.0, 0.014)
        side, tone, u = d.cross(Vector((0, 0, 1))).normalized() * 0.0021, shade(0.8, 1.0, 0.04), RNG.random()
        up = Vector((0, 0, 0.0030))
        vs = [c + o for c in (p, m, q) for o in (side, -side, up)]
        vm = v0 + (v1 - v0) * RNG.uniform(0.2, 0.8)
        fs = []
        for r in (0, 3):
            for s0, s1 in ((1, 2), (2, 0)):
                fs.append(((r + s0, r + s1, r + 3 + s1, r + 3 + s0), [(u, vm), (u, vm + 0.01), (u + 0.1, vm + 0.01), (u + 0.1, vm)]))
        e = fs[0][0]                                         # the first side looks to -side: turn all when it does not
        if (vs[e[1]] - vs[e[0]]).cross(vs[e[2]] - vs[e[0]]).dot(side) > 0:
            fs = [(f[::-1], c[::-1]) for f, c in fs]
        put(vs, fs, WOOD, tone, xf)


def open_crate(xf, kind, low, sit):
    """An open crate: straw with two rows of grenades, the lid leans on its hinges behind."""
    crate(xf, kind, lid=False, handles=(-1, 1))
    inner = xf @ T(0, 0, CH - 0.085)
    straw(inner, CL - 2 * CT - 0.024, CW - 2 * CT - 0.002, 0, 30)
    zc = CH - 0.085
    inv = xf.inverted()
    for j in range(2):
        for i in range(4):
            if (i, j) == (3, 1):
                continue                                     # one is sold
            m = xf @ T(-0.215 + i * 0.142 + RNG.uniform(-0.012, 0.012), (j - 0.5) * 0.175 + RNG.uniform(-0.012, 0.012), zc + sit,
                       rx=90 + RNG.uniform(-14, 6), rz=RNG.uniform(-24, 24) + (180 if j else 0)) @ Matrix.Rotation(RNG.uniform(0, 6), 4, 'Z')
            prop(low, m, keep=lambda p: (inv @ p).z > zc - 0.014)
    lean = xf @ T(0, -CW / 2 - 0.004, CH, rx=14)
    for i in range(3):
        d = CW / 3
        board(CL + 0.012, d - 0.002, CT, lean @ T(0, -CT / 2, d / 2 + i * d + 0.004), 'green', shade(0.8, 1.0, 0.02), 0.003)
    for s in (-1, 1):
        board(CW - 0.06, 0.055, 0.02, lean @ T(s * CL * 0.33, 0.0095, CW / 2, ry=90), 'raw0', None, 0.003, skip=('-y',))
        prop('latch', xf @ T(s * CL * 0.36, CW / 2 + 0.0005, CH - 0.03))


def sheet(rows, cols, fn, uv, flip=False):
    """A grid of canvas: fn(i, j) -> point, uv(i, j) -> metres; double sided material."""
    verts = [Vector(fn(i, j)) for j in range(rows) for i in range(cols)]
    tone = []
    for v in verts:
        k = 0.94 + 0.09 * mnoise.noise(v * 1.7) + 0.12 * mnoise.noise(v * 6.1)
        damp = max(0, min(1, 1 - v.z / 0.45))                # the hem is wet and dirty
        k *= 1 - 0.42 * damp
        tone.append((min(1, k), min(1, k * (1 - 0.03 * damp)), min(1, k * (1 - 0.10 * damp))))
    faces = []
    for j in range(rows - 1):
        for i in range(cols - 1):
            a = j * cols + i
            q = (a, a + 1, a + cols + 1, a + cols)
            c = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            if flip:
                q, c = q[::-1], c[::-1]
            faces.append((q, [tuple(k / CANVAS for k in uv(*ij)) for ij in c], [tone[k] for k in q]))
    put(verts, faces, CLOTH)


X0, YF, YB, ZF, ZB = 2.08, 1.28, -1.34, 2.44, 2.02          # the poles: half width, front and back row, height of the beams


def beam_z(y):
    return ZB + (ZF - ZB) * (y - YB) / (YF - YB)


def frame():
    r = 0.040
    for x in (-X0, X0):
        for y, z in ((YF, ZF), (YB, ZB)):
            pole((x + RNG.uniform(-0.02, 0.02), y, -0.35), (x, y, z + 0.09), r + 0.006, r - 0.002, 10)
            SOLIDS.append([x - 0.06, -0.35, -y - 0.06, x + 0.06, z, -y + 0.06])
        # the rafter lies inside of the poles
        s = 1 if x > 0 else -1
        pole((x - s * 0.076, YB - 0.01, beam_z(YB - 0.01) - 0.066), (x - s * 0.076, YF + 0.03, beam_z(YF + 0.03) - 0.066), 0.033, 0.030, 8)
        for y in (YF, YB):
            lashing((x, y, beam_z(y) - 0.02), (0.35, 0.2, 1), 0.052, 3, 0.0075)
    for y, z in ((YF - 0.084, ZF), (0.02, beam_z(0.02)), (YB + 0.084, ZB)):
        z = beam_z(y)
        pole((-X0 - 0.07, y, z), (X0 + 0.07, y, z + 0.004), 0.036, 0.032, 8, seg=5)
    for s in (-1, 1):                                        # guy ropes with their pegs
        a, b = Vector((s * X0, YF + 0.02, ZF + 0.03)), Vector((s * 2.24, YF + 0.62, 0.03))
        rope([a.lerp(b, i / 6) - Vector((0, 0, 0.05 * math.sin(math.pi * i / 6))) for i in range(7)], 0.0055, 5)
        lashing(a, (0, 0, 1), 0.044, 2)
        board(0.42, 0.034, 0.026, T(s * 2.25, YF + 0.65, -0.07, ry=90, rx=0) @ T(rz=12), 'raw1', None, 0.004)


def tent():
    """The tarpaulin: the roof with its front valance and side drops, the back wall and the two half open side walls."""
    top = 0.044
    xs = [-X0 - 0.22, -X0 - 0.195, -X0 - 0.15] + [-X0 + 2 * X0 * i / 16 for i in range(17)] + [X0 + 0.15, X0 + 0.195, X0 + 0.22]
    drop_x = [0.21, 0.10, 0.018] + [0] * 17 + [0.018, 0.10, 0.21]
    ys = [(YF + 0.115, 0.29), (YF + 0.105, 0.19), (YF + 0.085, 0.085), (YF + 0.045, 0.018), (YF - 0.084, 0)]
    ys += [(YF - 0.084 + (0.02 - YF + 0.084) * i / 4, 0) for i in range(1, 5)] + [(0.02 + (YB + 0.084 - 0.02) * i / 4, 0) for i in range(1, 5)]
    ys += [(YB - 0.075, 0.012), (YB - 0.13, 0.06), (YB - 0.145, 0.16)]
    sup = (YF - 0.084, 0.02, YB + 0.084)

    def pt(i, j):
        x, (y, dy) = xs[i], ys[j]
        dx = drop_x[i]
        yc = max(YB + 0.084, min(YF - 0.084, y))
        z = beam_z(yc) + top - max(dy, dx) - 0.25 * min(dy, dx)
        a, b = (sup[0], sup[1]) if yc > sup[1] else (sup[1], sup[2])
        k = (yc - b) / (a - b)
        span = min(1.0, max(0.0, 1 - (abs(x) / X0) ** 4)) if dx == 0 else 0
        z -= (0.085 * math.sin(math.pi * k) ** 2) * span * (0.8 + 0.5 * mnoise.noise(Vector((x * 1.4, y, 3))))
        w = mnoise.noise(Vector((x * 3.1, y * 2.6, 1.7)))
        if dy == 0 and dx == 0 and 0.05 < k < 0.95:
            z += 0.016 * w
        if dy > 0.08:                                         # the valance hangs in folds, its hem is uneven
            f = math.sin(x * 9.5 + 1.3 * mnoise.noise(Vector((x, 0, 9))))
            y += (0.026 * f if y > 0 else -0.02 * f) * min(1, dy / 0.2)
            z += 0.018 * mnoise.noise(Vector((x * 2.3, 7, 1)))
        if dx > 0.08:
            f = math.sin(y * 9.0 + 1.1)
            x += math.copysign(0.02 * f * min(1, dx / 0.2), x)
        return x, y, z
    ul = [0]
    for a, b in zip(ys, ys[1:]):
        ul.append(ul[-1] + math.hypot(a[0] - b[0], (beam_z(a[0]) if a[1] == 0 else ZF - a[1]) - (beam_z(b[0]) if b[1] == 0 else ZF - b[1])) if a[1] or b[1] else ul[-1] + abs(a[0] - b[0]))
    sheet(len(ys), len(xs), pt, lambda i, j: (xs[i] + math.copysign(drop_x[i] * 0.6, xs[i]), ul[j]), flip=True)

    def wall(p, q, z0, z1, cols, out, seed, fixed):
        """A hanging wall from p to q (x, y); `out` = the outward normal, `fixed` = the ends sewn to the next wall."""
        p, q, out = Vector(p), Vector(q), Vector(out)
        L = (q - p).length
        rows = 8

        def fn(i, j):
            s, t = i / (cols - 1), j / (rows - 1)
            top_ = z1(p.lerp(q, s))
            z = top_ + (z0 - top_) * t
            amp = 0.004 + 0.064 * t
            for e in fixed:
                amp *= min(1.0, abs(s - e) * L / 0.30)
            f = math.sin(s * L * 13 + seed + 1.6 * mnoise.noise(Vector((s * 3, seed, 0)))) + 0.6 * mnoise.noise(Vector((s * L * 3, t * 2, seed)))
            c = p.lerp(q, s)
            c = c + out * (amp * f)
            z += 0.02 * mnoise.noise(Vector((s * L * 2, seed, 4))) * t
            return c.x, c.y, z
        sheet(rows, cols, fn, lambda i, j: (i / (cols - 1) * L * 1.12, j / (rows - 1) * 2.0))
    hang = lambda c: beam_z(max(YB + 0.084, c.y)) + 0.022                    # just under the roof: no light through the gap
    yb = YB - 0.075
    xw = X0 + 0.085
    wall((xw, yb), (-xw, yb), -0.12, hang, 33, (0, -1), 2.0, (0, 1))
    wall((xw, 0.18), (xw, yb), -0.12, hang, 14, (1, 0), 5.0, (1,))
    wall((-xw, yb), (-xw, 0.18), -0.12, hang, 14, (-1, 0), 8.0, (0,))
    SOLIDS.append([-X0 - 0.10, -0.1, -YB - 0.02, X0 + 0.10, 1.95, -YB + 0.08])
    for s in (-1, 1):
        x = s * (X0 + 0.075)
        SOLIDS.append([x - 0.05, -0.1, -0.18, x + 0.05, 1.95, -YB])


def counter():
    """Crates with boards on the left of the customer, the plank table on his right."""
    # stacked crates
    for ix in range(2):
        for iz in range(3):
            kind = ('ammo', 'f1', 'green')[(ix * 2 + iz) % 3]
            crate(T(0.86 + ix * 0.70 + RNG.uniform(-0.008, 0.008), 0.68 + RNG.uniform(-0.012, 0.012), iz * (CH + CT + 0.0015) - 0.06, rz=RNG.uniform(-1.6, 1.6)), kind, handles=((-1, 1)[ix],) if iz else (), covered=True)
    y0, y1, t = 0.22, 0.95, 0.032
    # the boards of the top: over the crates and the trestles, the ends uneven
    n = 5
    d = (y1 - y0) / n
    for i in range(n):
        y = y0 + d * (i + 0.5)
        dz = RNG.uniform(-0.0015, 0.0015)
        cut = 0.44 + RNG.uniform(-0.02, 0.02)
        for a, b in ((-1.90 + RNG.uniform(-0.03, 0.03), cut - 0.004), (cut + 0.004, 1.95 + RNG.uniform(-0.03, 0.03))):
            board(b - a, d - 0.005, t, T((a + b) / 2, y, TOPZ - t / 2 + dz, rx=90), 'raw0' if (i + int(a > 0)) % 2 else 'raw1', shade(0.82, 1.0), 0.0045)
    # battens under the boards, the trestles
    for x in (-1.62, 0.20, 0.47):
        board(y1 - y0 - 0.06, 0.045, 0.045, T(x, (y0 + y1) / 2, TOPZ - t - 0.0218, rz=90), 'raw1', None, 0.003)
    for x in (-1.62, 0.20):
        for s in (-1, 1):
            a, b = Vector((x + 0.024 * s, 0.585 - s * 0.24, TOPZ - 0.080)), Vector((x + 0.024 * s, 0.585 + s * 0.31, -0.35))
            m = (a + b) / 2
            board((b - a).length, 0.07, 0.042, T(m.x, m.y, m.z) @ (Matrix.Rotation(math.pi / 2, 4, 'Z') @ Matrix.Rotation(math.atan2(-(b.z - a.z), (b.y - a.y)), 4, 'Y')), 'raw1', None, 0.004)
        board(0.50, 0.06, 0.03, T(x + 0.058, 0.585, 0.24, rz=90), 'raw0', None, 0.004)
    board(1.78, 0.075, 0.028, T(-0.71, 0.585, 0.315), 'raw0', None, 0.004)
    SOLIDS.append([-1.93, 0.0, -0.96, 1.98, TOPZ, -0.21])


def goods():
    """The things on the counter, under it, and the two open crates in front of it."""
    # a tarpaulin with small things: it lies on the table and hangs over the front edge
    xa, xb, zt = -1.86, -1.02, TOPZ + 0.0075
    prof = [(0.27, zt), (0.40, zt), (0.55, zt), (0.70, zt), (0.84, zt), (0.930, zt), (0.962, zt - 0.007), (0.972, zt - 0.045), (0.978, zt - 0.15), (0.985, zt - 0.27), (0.990, zt - 0.36)]
    nx = 11

    def fn(i, j):
        s = i / (nx - 1)
        y, z = prof[j]
        x = xa + (xb - xa) * s + 0.05 * (y - 0.6) * (1 if j < 6 else 1)
        if j < 6:
            z += 0.006 * max(0, mnoise.noise(Vector((x * 7, y * 7, 2))))
            y += 0.02 * mnoise.noise(Vector((s * 4, 1, 1))) * (j == 0)
        elif j > 7:
            k = (j - 7) / 3
            y += k * (0.022 + 0.020 * math.sin(s * 15 + 1))
            z += 0.03 * k * mnoise.noise(Vector((s * 3, 4, 4)))
        return x, y, z
    run = [0]
    for a, b in zip(prof, prof[1:]):
        run.append(run[-1] + math.dist(a, b))
    sheet(len(prof), nx, fn, lambda i, j: (0.12 + (xb - xa) * i / (nx - 1), run[j]))
    z = zt + 0.004
    flat = lambda x, y, a, zz: T(x, y, zz, rz=a) @ Matrix.Rotation(math.pi / 2, 4, 'Y')
    for x, y, a in ((-1.72, 0.66, 82), (-1.60, 0.67, 74), (-1.475, 0.665, 86)):
        prop('mag', flat(x, y, a, z + 0.0145) @ T(0, -0.02, 0.09))
    prop('binoc', T(-1.24, 0.40, z + 0.017, rz=24) @ T(rx=90))
    for x, y, a, zz in ((-1.74, 0.38, 8, 0), (-1.65, 0.385, -4, 0), (-1.70, 0.38, 14, 0.0475), (-1.545, 0.36, 30, 0)):
        prop('carton', T(x, y, z + zz, rz=a))
    for i in range(9):                                        # loose cartridges
        a = RNG.uniform(0, 360)
        prop('round', T(-1.27 + RNG.uniform(-0.09, 0.09) + 0.02 * (i % 3), 0.72 + (i - 4) * 0.024, z + 0.0055, rz=a) @ T(rx=90 + 0.6))
    for i in range(3):
        prop('round', T(-1.40 + i * 0.016, 0.44 + 0.004 * i, z, rz=i * 40))
    for s in (0.04, 0.96):
        prop('ring', T(*fn(int(s * (nx - 1) + 0.5), 9)) @ T(0.03 if s < 0.5 else -0.03, 0.008, -0.03, rx=-90))
    prop('mug', T(1.80, 0.36, TOPZ + 0.001, rz=140))
    # boxes on and under the counter
    prop('can', T(-0.62, 0.30, 0.0, rz=8) @ T(0, 0.05, 0.003))
    prop('can', T(-0.33, 0.33, 0.003, rz=-14))
    for i, (x, y, a) in enumerate(((-1.10, 0.56, 4), (-1.08, 0.57, -7))):
        prop('zinc', T(x, y, 0.002 + i * 0.1015, rz=a))
    # the open crates: F-1 on the ground, leaned to the customer on a block; RGD-5 on a closed crate
    a = T(1.24, 1.275, -0.012, rz=-7)
    open_crate(a @ T(0, 0, 0.055, rx=-9), 'f1', 'f1low', 0.012)
    board(0.60, 0.07, 0.09, a @ T(0, -0.13, 0.038), 'raw1', None, 0.005)
    SOLIDS.append([0.86, 0.0, -1.56, 1.62, 0.36, -1.02])
    b = T(-1.38, 1.285, -0.012, rz=8)
    open_crate(b @ T(0, 0, 0.055, rx=-9), 'green', 'rgdlow', 0.014)
    board(0.60, 0.07, 0.09, b @ T(0, -0.13, 0.038), 'raw1', None, 0.005)
    SOLIDS.append([-1.78, 0.0, -1.56, -1.00, 0.36, -1.02])
    # the back row at the dealer: crates with zinc boxes
    c = T(-1.36, -1.04, -0.03, rz=-2)
    crate(c, 'f1', covered=True)
    crate(c @ T(0.015, 0.01, CH + CT + 0.0015, rz=3), 'ammo', handles=(-1, 1))
    z = 2 * (CH + CT) - 0.03 + 0.003
    for x, y, a, k in ((-1.54, -1.03, 3, 0), (-1.17, -1.04, -8, 0), (-1.52, -1.05, -5, 1)):
        prop('zinc', T(x, y, z + k * 0.1015, rz=a))
    prop('can', T(-1.20, -1.05, z + 0.1025, rz=12))
    SOLIDS.append([-1.74, 0.0, 0.80, -0.98, 0.87, 1.28])
    stool(T(-0.55, -0.80, 0, rz=24))


def stool(xf):
    """A folding stool: two crossed frames, a canvas seat."""
    w, h = 0.36, 0.43
    for s in (-1, 1):
        for x in (-1, 1):
            a, b = Vector((x * (w / 2 - (0.012 if s > 0 else 0.040)), s * 0.17, h)), Vector((x * (w / 2 - (0.012 if s > 0 else 0.040)), -s * 0.20, -0.03))
            m, d = (a + b) / 2, b - a
            board(d.length, 0.036, 0.020, xf @ T(m.x, m.y, m.z) @ T(rz=90) @ Matrix.Rotation(math.atan2(-d.z, d.y), 4, 'Y'), 'raw0', None, 0.003)
        board(w, 0.034, 0.024, xf @ T(0, s * 0.172, h + 0.004, rx=90), 'raw0', None, 0.003)
        board(w - 0.034, 0.030, 0.018, xf @ T(0, s * 0.142, 0.045, rx=90), 'raw0', None, 0.003)
    rows, cols = 9, 5
    p = [(-0.190, 0.392), (-0.192, 0.426), (-0.172, 0.4425), (-0.09, 0.421), (0, 0.413), (0.09, 0.421), (0.172, 0.4425), (0.192, 0.426), (0.190, 0.392)]
    sheet(rows, cols, lambda i, j: tuple(xf @ Vector(((i / (cols - 1) - 0.5) * (w - 0.075), p[j][0], h - 0.43 + p[j][1] - 0.004 * math.sin(math.pi * i / 4) * (2 < j < 6)))),
          lambda i, j: (0.15 + i / 4 * 0.29, j * 0.055))


GUNS = []


def rack():
    """The rack: a shelf for the butts and a rail with pegs for the barrels; four places, the barrels up, leaning back."""
    x0, x1, yb, yt, zs, zr = -0.18, 1.80, -0.92, -1.075, 0.44, 1.28
    for x in (x0, x1):
        p, q = Vector((x, yb - 0.060, -0.35)), Vector((x, yt - 0.0735, 1.46))
        m, d = (p + q) / 2, q - p
        board(d.length, 0.085, 0.045, T(m.x, m.y, m.z) @ T(rz=90) @ Matrix.Rotation(math.atan2(-d.z, d.y), 4, 'Y') , 'raw1', None, 0.005)
        board(0.36, 0.06, 0.035, T(x + (0.038 if x < 0 else -0.038), yb - 0.03, zs - 0.058, rz=90), 'raw1', None, 0.004)
    L = x1 - x0 + 0.14
    for i in range(2):
        board(L, 0.115, 0.026, T((x0 + x1) / 2, yb + 0.062 - i * 0.119, zs - 0.0135, rx=90), 'raw0', None, 0.004)
    board(L, 0.05, 0.020, T((x0 + x1) / 2, yb + 0.1305, zs + 0.006), 'raw1', None, 0.004)
    lean = math.degrees(math.atan2(yb - yt, zr - zs))
    board(L, 0.10, 0.030, T((x0 + x1) / 2, yt - 0.052, zr, rx=lean), 'raw0', None, 0.005)
    board(L, 0.075, 0.024, T((x0 + x1) / 2, yb - 0.026 - 0.0785, 0.72, rx=lean), 'raw1', None, 0.004)
    for k in range(4):
        x = 0.16 + k * 0.44
        for s in (-1, 1):
            p = T(x + s * 0.058, yt - 0.037, zr, rx=lean)
            pole(tuple(p @ Vector((0, 0, 0))), tuple(p @ Vector((0, 0.090, 0.020))), 0.0105, 0.009, 6, 'raw0', None, 0, 1)
        fwd = (Vector((0, yt, zr)) - Vector((0, yb, zs))).normalized()
        up = Vector((-1, 0, 0))
        GUNS.append((Vector((x, yb, zs + 0.002)) + fwd * 0.42, fwd, up))
    SOLIDS.append([x0 - 0.08, 0.0, 0.74, x1 + 0.08, 1.46, 1.24])
    for x, y, a in ((-0.44, 0.735, -4), (0.98, 0.755, 3), (-0.47, 0.43, 3), (0.95, 0.44, -3)):
        q = math.radians(a)
        GUNS.append((Vector((x, y, TOPZ + 0.034)), Vector((math.cos(q), math.sin(q), 0)), Vector((math.sin(q), -math.cos(q), 0))))


# the strokes of the letters in a box 1 high (x to the right of the reader), hand painted with a flat brush
def letters():
    ov = lambda cx, cy, rx, ry, a0, a1, n: [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
    return [
        (0.74, [ov(0.37, 0.50, 0.285, 0.41, 75, 445, 18)]),                                                             # О
        (0.64, [[(0.10, 0.93), (0.09, 0.5), (0.11, 0.02)], [(0.05, 0.90), (0.30, 0.915)] + ov(0.32, 0.68, 0.22, 0.235, 78, -88, 9) + [(0.10, 0.455)]]),   # Р
        (0.70, [[(0.07, 0.96), (0.21, 0.70), (0.39, 0.42)], [(0.64, 0.97), (0.47, 0.60), (0.31, 0.22), (0.20, 0.085), (0.05, 0.075)]]),                 # У
        (0.98, [[(0.49, 0.96), (0.50, 0.5), (0.485, 0.02)], [(0.08, 0.94), (0.20, 0.74), (0.33, 0.545), (0.50, 0.515)], [(0.06, 0.03), (0.17, 0.30), (0.31, 0.475), (0.48, 0.51)],
                [(0.91, 0.95), (0.79, 0.74), (0.66, 0.545), (0.50, 0.515)], [(0.94, 0.02), (0.82, 0.30), (0.68, 0.475), (0.50, 0.51)]]),               # Ж
        (0.74, [[(0.10, 0.95), (0.09, 0.5), (0.105, 0.04)], [(0.64, 0.97), (0.65, 0.5), (0.635, 0.02)], [(0.11, 0.11), (0.38, 0.50), (0.635, 0.87)]]),        # И
        (0.62, [[(0.10, 0.95), (0.11, 0.5), (0.095, 0.04)], [(0.08, 0.905), (0.56, 0.925)], [(0.10, 0.50), (0.47, 0.515)], [(0.08, 0.075), (0.57, 0.065)]]),  # Е
    ]


def brush(path, w, n_px=0.045):
    """The outline of a stroke as quads (the polygons may overlap)."""
    pts = [Vector((*p, 0)) for p in path]
    if len(pts) == 2:
        pts = [pts[0], pts[0].lerp(pts[1], 0.5), pts[1]]
    if len(path) < 8:
        L = sum((b - a).length for a, b in zip(pts, pts[1:]))
        pts = catmull(pts, max(4, int(L / 0.16) + 1))
    out = []
    n = len(pts)
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        s = Vector((-t.y, t.x, 0))
        k = w / 2 * (1 + RNG.uniform(-0.10, 0.10))
        e = t * (0.022 * RNG.uniform(-1, 1)) if i in (0, n - 1) else Vector()
        out.append((p + s * k + e, p - s * k - e))
    return [[a[1], b[1], b[0], a[0]] for a, b in zip(out, out[1:])]


def sign():
    """The wooden sign over the front: three whitewashed boards, the word ОРУЖИЕ in red. The paint is cut into the faces of
    the boards (no second layer), so it wears with the wood."""
    W, H, n = 2.06, 0.147, 3
    xf = T(0.02, YF + 0.187, 2.47, rz=0) @ Matrix.Rotation(math.radians(-1.3), 4, 'Y') @ T(rx=-4)
    glyphs = letters()
    size, gap = 0.335, 0.062
    total = sum(g[0] for g in glyphs) * size + gap * (len(glyphs) - 1)
    x, quads = -total / 2, []
    for gw, strokes in glyphs:
        dy, k = RNG.uniform(-0.010, 0.010), RNG.uniform(0.96, 1.03)
        for st in strokes:
            quads += [[(x + p.x * size, (p.y - 0.5) * size * k + dy) for p in q] for q in brush(st, 0.172)]
        x += gw * size + gap
    for cx, y0, l in ((-0.735, -0.155, 0.06), (0.30, -0.150, 0.045), (0.83, -0.15, 0.07)):               # paint that ran
        quads.append([(cx - 0.004, y0 - l), (cx + 0.003, y0 - l), (cx + 0.007, y0 + 0.03), (cx - 0.007, y0 + 0.03)])
    red, white = (0.50, 0.040, 0.022), (0.94, 0.93, 0.90)
    v0, v1 = SPAN['white']
    for b in range(n):
        cz = (b - 1) * (H + 0.004)
        l, r, off = -W / 2 + RNG.uniform(-0.03, 0.03), W / 2 + RNG.uniform(-0.03, 0.03), RNG.uniform(-0.002, 0.002)
        tint = shade(0.86, 0.98, 0.015)
        board(r - l, H, 0.024, xf @ T(-(l + r) / 2, off - 0.012, cz), 'white', tint, 0.0035, skip=('+y',))
        # the front face: the board and the strokes in one plane triangulation (x to the right of the reader = -X)
        e = 0.0035
        rect = [(l + e, cz - H / 2 + e), (r - e, cz - H / 2 + e), (r - e, cz + H / 2 - e), (l + e, cz + H / 2 - e)]
        vs, fs = list(rect), [[0, 1, 2, 3]]
        for q in quads:
            if min(p[1] for p in q) < cz + H / 2 and max(p[1] for p in q) > cz - H / 2:
                fs.append(list(range(len(vs), len(vs) + 4)))
                vs += q
        co, _, tris, _, _, src = delaunay_2d_cdt([Vector(p) for p in vs], [], fs, 1, 1e-5)
        u0 = RNG.random()
        faces = []
        for t, s in zip(tris, src):
            if 0 not in s:
                continue
            c = [co[i] for i in t]
            if (c[1] - c[0]).cross(c[2] - c[0]) > 0:
                t, c = t[::-1], c[::-1]
            paint = red if len(s) > 1 else white
            faces.append((t[::-1], [(u0 + p.x / TILE, v0 + (v1 - v0) * min(0.99, max(0.01, (p.y - cz) / H + 0.5))) for p in c][::-1],
                          [tuple(a * k for a, k in zip(paint, tint)) for _ in t]))
        # reader coordinates -> the sign: x to -X
        put([(-p.x, off, p.y) for p in co], faces, WOOD, None, xf, False)
    for x in (-0.78, 0.78):                                  # battens behind, ropes over the beam
        board(0.46, 0.06, 0.022, xf @ T(x, -0.0375, 0, ry=90), 'raw1', None, 0.003)
        a = xf @ Vector((x, -0.040, 0.18))
        c = Vector((a.x, YF - 0.084, beam_z(YF - 0.084)))
        rope([a + Vector((0, 0.012, -0.02)), a + Vector((0, -0.012, 0.018)), Vector((a.x, YF + 0.02, c.z + 0.066)), c + Vector((0, 0, 0.056)), c + Vector((0, -0.056, 0.01)), c + Vector((0, -0.035, -0.045))], 0.0062, 5)


LAMP = Vector((-0.42, 0.02, 0))


def lamp(glow):
    zb = beam_z(0.02)
    z = zb - 0.036 - 0.040 - 0.304
    prop('lamp', T(LAMP.x, LAMP.y, z, rz=35), (1, 1, 1))
    # the wire hook round the beam
    c = Vector((LAMP.x, LAMP.y, zb))
    pts = [c + Vector((0.0, 0.041 * math.cos(t), 0.041 * math.sin(t))) for t in [math.radians(a) for a in range(-60, 241, 43)]] + \
          [Vector((LAMP.x, LAMP.y, zb - 0.052)), Vector((LAMP.x, LAMP.y - 0.004, z + 0.300)), Vector((LAMP.x, LAMP.y + 0.010, z + 0.296)), Vector((LAMP.x, LAMP.y + 0.012, z + 0.312))]
    rope_like(pts, 0.0024, 4, 'raw1', (0.35, 0.33, 0.30), 1 / TILE)
    prof = [(80, 25), (88, 38), (104, 47), (124, 48), (146, 42), (166, 33), (181, 29.5)]
    bm = bmesh.new()
    lay = bm.loops.layers.uv.new('UVMap')
    n = 20
    rings = [[bm.verts.new((r / 1000 * math.cos(2 * math.pi * k / n), r / 1000 * math.sin(2 * math.pi * k / n), h / 1000)) for k in range(n)] for h, r in prof]
    for j, (Q, R) in enumerate(zip(rings, rings[1:])):
        for k in range(n):
            f = bm.faces.new((Q[k], Q[(k + 1) % n], R[(k + 1) % n], R[k]))
            f.smooth = True
            for lp, (kk, jj) in zip(f.loops, ((k, j), (k + 1, j), (k + 1, j + 1), (k, j + 1))):
                lp[lay].uv = (kk / n, (prof[jj][0] - 80) / 101)
    me = bpy.data.meshes.new('shop_glass')
    bm.to_mesh(me)
    bm.free()
    me.transform(Matrix.Translation((LAMP.x, LAMP.y, z)))
    me.materials.append(glow)
    ob = link(bpy.data.objects.new('shop_glass', me))
    LAMP.z = z + 0.122
    return ob


def glow_material():
    """The lit glass: the flame shines through the soot (one picture for the colour and the light)."""
    h, w = 64, 64
    v, u = np.meshgrid((np.arange(h) + 0.5) / h, (np.arange(w) + 0.5) / w, indexing='ij')
    f = np.exp(-((v - 0.36) / 0.20) ** 2) * (0.92 + 0.08 * np.cos(u * 4 * math.pi)) + 0.20 * np.exp(-((v - 0.45) / 0.5) ** 2)
    soot = np.clip((v - 0.62) / 0.4, 0, 1)
    f = np.clip(f * (1 - 0.75 * soot), 0, 1)[..., None]
    px = np.array((1.0, 0.55, 0.16)) * f ** 0.8 * (1 - f) + np.array((1.0, 0.90, 0.62)) * f ** 1.2 * f ** 0.4
    path = os.path.join(TMP, 'shop_glow.png')
    write_png(path, np.clip(px, 0, 1).astype(np.float32))
    m = bpy.data.materials.new('shop_glow')
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    tx = nt.nodes.new('ShaderNodeTexImage')
    tx.image = bpy.data.images.load(path)
    nt.links.new(tx.outputs['Color'], b.inputs['Emission Color'])
    b.inputs['Emission Strength'].default_value = 1.0
    b.inputs['Base Color'].default_value = (0.30, 0.22, 0.12, 1)
    b.inputs['Roughness'].default_value = 0.12
    return m


def tinted(m):
    """The vertex colour multiplies the picture (glTF COLOR_0)."""
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    src = b.inputs['Base Color'].links[0].from_socket
    vc = nt.nodes.new('ShaderNodeVertexColor')
    vc.layer_name = 'Color'
    mx = nt.nodes.new('ShaderNodeMix')
    mx.data_type, mx.blend_type = 'RGBA', 'MULTIPLY'
    col = [s for s in mx.inputs if s.type == 'RGBA']
    next(s for s in mx.inputs if s.type == 'VALUE').default_value = 1.0
    nt.links.new(src, col[0])
    nt.links.new(vc.outputs['Color'], col[1])
    nt.links.new(next(s for s in mx.outputs if s.type == 'RGBA'), b.inputs['Base Color'])
    return m


def hidden_and_shade(extra):
    """Drops the faces that nothing can see and puts the ambient occlusion into the vertex colours."""
    V = [Vector(v) for v in BUF['v']]
    F = BUF['f']
    tree = BVHTree.FromPolygons([v[:] for v in V], F)
    g = math.pi * (3 - math.sqrt(5))
    ball = []
    for i in range(96):
        z = 1 - 2 * (i + 0.5) / 96
        q = math.sqrt(1 - z * z)
        ball.append(Vector((q * math.cos(g * i), q * math.sin(g * i), z)))
    keep, shades = [], []
    nors = []
    for f in F:
        n = Vector()
        for a, b in zip(f, f[1:] + f[:1]):
            n += V[a].cross(V[b])
        nors.append(n.normalized() if n.length > 1e-14 else None)
    cache = {}
    for i, f in enumerate(F):
        n = nors[i]
        if n is None:
            continue
        cloth = BUF['mat'][i] == CLOTH
        cos = [V[k] for k in f]
        c = sum(cos, Vector()) / len(cos)
        if not cloth:
            up = sorted((d for d in ball if d.dot(n) > 0.05), key=lambda d: -d.dot(n))
            pts = [c] + [p.lerp(c, 0.08) for p in cos] + [((p + cos[k - 1]) / 2).lerp(c, 0.12) for k, p in enumerate(cos)]
            if not any(tree.ray_cast(p + n * 0.0004, d, 3.0)[0] is None for p in pts for d in up):
                continue
        keep.append(i)
        sh = []
        for k, p in zip(f, cos):
            key = (k, round(n.x, 1), round(n.y, 1), round(n.z, 1))
            if key not in cache:
                hit = tot = 0
                q = p.lerp(c, min(0.25, 0.006 / max(1e-6, (p - c).length))) + n * 0.0015
                for d in ball:
                    w = d.dot(n)
                    if cloth:                                # both sides show: a softer shade of the lit side
                        w = abs(w)
                    if w <= 0.05:
                        continue
                    tot += w
                    loc, _, _, dist = tree.ray_cast(q - n * 0.003 if cloth and d.dot(n) < 0 else q, d, 0.45)
                    down = (q.z + 0.45 * d.z < 0) and (loc is None)
                    if loc is not None:
                        hit += w * (1 - dist / 0.45) ** 0.7
                    elif down and d.z < 0:
                        hit += w * 0.5 * (1 - max(0.0, min(1.0, q.z / 0.45)))
                cache[key] = 1 - (0.55 if cloth else 0.72) * hit / tot
            sh.append(cache[key])
        shades.append(sh)
    print(f'shop: {len(F) - len(keep)} hidden faces of {len(F)} dropped', flush=True)
    return keep, shades


PROPMESH = {}


def build_shop():
    props, m_props = build_props()
    PROPMESH.update(props)
    m_wood = map_material('shop_wood', *wood_maps())
    m_cloth = map_material('shop_canvas', *canvas_maps())
    m_cloth.use_backface_culling = False
    for m in (m_wood, m_props):
        m.use_backface_culling = True
    glow = glow_material()
    glow.use_backface_culling = True
    for m in (m_wood, m_cloth, m_props):
        tinted(m)
    frame()
    tent()
    counter()
    goods()
    rack()
    sign()
    glass = lamp(glow)
    keep, shades = hidden_and_shade(glass)
    me = bpy.data.meshes.new('shop_body')
    F = [BUF['f'][i] for i in keep]
    used = sorted({k for f in F for k in f})
    at = {k: i for i, k in enumerate(used)}
    me.from_pydata([BUF['v'][k] for k in used], [], [[at[k] for k in f] for f in F])
    for m in (m_wood, m_cloth, m_props):
        me.materials.append(m)
    me.polygons.foreach_set('material_index', [BUF['mat'][i] for i in keep])
    uv = me.uv_layers.new(name='UVMap')
    uv.data.foreach_set('uv', [c for i in keep for p in BUF['uv'][i] for c in p])
    ca = me.color_attributes.new('Color', 'BYTE_COLOR', 'CORNER')
    ca.data.foreach_set('color', [c for i, sh in zip(keep, shades) for t, s in zip(BUF['col'][i], sh) for c in (*(min(1.0, q * s) for q in t), 1.0)])
    me.color_attributes.active_color = ca
    me.color_attributes.render_color_index = 0
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(50))
    ob = link(bpy.data.objects.new('shop_body', me))
    md = ob.modifiers.new('wn', 'WEIGHTED_NORMAL')
    md.keep_sharp, md.weight = True, 60
    dg = bpy.context.evaluated_depsgraph_get()
    ob.data = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), depsgraph=dg)
    ob.modifiers.clear()
    ob.data.name = 'shop_body'
    root = link(bpy.data.objects.new('shop', None))
    parts = [ob, glass]
    for o in parts:
        o.parent = root
    empties = {}

    def empty(name, p, fwd=(0, 1, 0), up=(0, 0, 1)):
        e = link(bpy.data.objects.new(name, None))
        f, u = Vector(fwd).normalized(), Vector(up)
        u = (u - f * u.dot(f)).normalized()
        e.matrix_world = Matrix.Translation(p) @ Matrix((f.cross(u), f, u)).transposed().to_4x4()
        e.empty_display_size, e.empty_display_type = 0.15, 'ARROWS'
        e.parent = root
        g = lambda v: [round(v[0], 4) + 0.0, round(v[2], 4) + 0.0, round(-v[1], 4) + 0.0]
        # the quaternion in the axes of the game: the same turn seen in (x, z, -y)
        q = e.matrix_world.to_quaternion()
        empties[name] = dict(pos=vec_game(p), quat=[round(c, 5) + 0.0 for c in (q.x, q.z, -q.y, q.w)], barrel=g(f), up=g(u))
    empty('shop_dealer', Vector((0.12, -0.30, 0)))
    empty('shop_lamp', LAMP)
    for i, (p, f, u) in enumerate(GUNS):
        empty(f'shop_gun_{i}', p, f, u)
    bpy.context.view_layer.update()
    n = sum(tri_count(o) for o in parts)
    per = {}
    for p in ob.data.polygons:
        k = ob.data.materials[p.material_index].name
        per[k] = per.get(k, 0) + len(p.vertices) - 2
    lo, hi = bbox(parts)
    print(f'shop: {n} triangles {per}, size {[round(v, 2) for v in hi - lo]}', flush=True)
    META['boxes'] = [[round(c, 3) + 0.0 for c in b] for b in SOLIDS]           # the collision boxes in the frame of the shop
    META['shop'] = dict(triangles=n, box=box_game(lo, hi), empties=empties, gun_butt_to_shelf=0.42, counter_top=TOPZ)
    if n > 18000:
        print('BAD shop: more than 18000 triangles', flush=True)
    return [dict(root=root, parts=parts)]


# ----------------------------------------------------------------------------- pictures

def shots(results):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = P['cycles_device']()
    sc.cycles.samples, sc.cycles.use_denoising = 96, True
    sc.render.image_settings.file_format = 'WEBP'
    sc.render.image_settings.quality = 88
    sc.view_settings.view_transform = 'AgX'
    w = sc.world
    w.use_nodes = True
    N = w.node_tree.nodes
    N.clear()
    bg, out = N.new('ShaderNodeBackground'), N.new('ShaderNodeOutputWorld')
    grad, co, sep = N.new('ShaderNodeValToRGB'), N.new('ShaderNodeTexCoord'), N.new('ShaderNodeSeparateXYZ')
    L = w.node_tree.links
    L.new(co.outputs['Generated'], sep.inputs[0])
    L.new(sep.outputs['Z'], grad.inputs[0])
    grad.color_ramp.elements[0].color, grad.color_ramp.elements[1].color = (0.60, 0.60, 0.58, 1), (0.22, 0.34, 0.56, 1)
    L.new(grad.outputs[0], bg.inputs[0])
    L.new(bg.outputs[0], out.inputs[0])
    sun = link(bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')))
    sun.data.energy, sun.data.angle, sun.data.color = 3.6, 0.03, (1, 0.93, 0.82)
    cam = link(bpy.data.objects.new('cam', bpy.data.cameras.new('cam')))
    cam.data.clip_start = 0.01
    sc.camera = cam
    os.makedirs(SHOTS, exist_ok=True)
    mg = bpy.data.materials.new('ground')
    mg.use_nodes = True
    b = next(n for n in mg.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    ns, rp = mg.node_tree.nodes.new('ShaderNodeTexNoise'), mg.node_tree.nodes.new('ShaderNodeValToRGB')
    ns.inputs['Scale'].default_value, ns.inputs['Detail'].default_value = 1.4, 12
    rp.color_ramp.elements[0].color, rp.color_ramp.elements[1].color = (0.060, 0.055, 0.030, 1), (0.16, 0.13, 0.085, 1)
    mg.node_tree.links.new(ns.outputs[0], rp.inputs[0])
    mg.node_tree.links.new(rp.outputs[0], b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.95
    bpy.ops.mesh.primitive_plane_add(size=60)
    ground = bpy.context.object
    ground.data.materials.append(mg)

    def shot(name, eye, at, fov, only, res=(1280, 860), sun_dir=(-0.5, -0.9, -0.9), gz=0.0, strength=1.5):
        for o in sc.objects:
            if o.type == 'MESH':
                o.hide_render = not (o is ground or o in only)
        ground.location.z = gz
        cam.location = eye
        d = Vector(at) - Vector(eye)
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        cam.data.lens_unit, cam.data.angle = 'FOV', math.radians(fov)
        sun.rotation_euler = Vector(sun_dir).to_track_quat('-Z', 'Y').to_euler()
        bg.inputs['Strength'].default_value = strength
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.filepath = os.path.join(SHOTS, name + '.webp')
        bpy.ops.render.render(write_still=True)
        print('shot', name, flush=True)
    for r in results:
        name = r['root'].name
        if name != 'shop':
            z = 0.012 if name != 'gr_rdg2' else 0.0
            k = 1 if name != 'gr_rdg2' else 1.7
            gz = -0.0435 if name == 'gr_f1' else -0.0385 if name == 'gr_rgd5' else -0.1225
            a = (0.6, -0.4, -0.75)
            shot(name + '_a', (0.10 * k, -0.24 * k, 0.09 * k), (0, 0, z), 32, r['parts'], (900, 1000), (-0.7, 0.8, -0.8), gz)
            shot(name + '_b', (-0.16 * k, 0.19 * k, 0.07 * k), (0, 0, z), 32, r['parts'], (900, 1000), (0.9, -0.6, -0.8), gz)
            shot(name + '_top', (0.13 * k, 0.05 * k, 0.21 * k), (0, 0, z + 0.02 * k), 32, r['parts'], (900, 1000), (-0.5, 0.6, -0.9), gz)
            continue
        ob = r['parts']
        lp = link(bpy.data.objects.new('lp', bpy.data.lights.new('lp', 'POINT')))
        lp.location, lp.data.energy, lp.data.color, lp.data.shadow_soft_size = LAMP + Vector((0, 0.075, 0)), 9, (1, 0.62, 0.30), 0.03
        shot('shop_10m', (-3.2, 10.6, 1.65), (0, 0, 1.25), 38, ob, (1500, 900), (0.55, -0.85, -0.55))
        shot('shop_eye', (0.05, 2.75, 1.65), (0, 0, 1.12), 78, ob, (1500, 900), (0.55, -0.85, -0.55))
        shot('shop_left', (1.45, 2.05, 1.65), (0.75, 0.35, 0.72), 68, ob, (1500, 900), (0.55, -0.85, -0.55))
        shot('shop_right', (-1.35, 2.15, 1.65), (-1.30, 0.45, 0.72), 62, ob, (1500, 900), (0.55, -0.85, -0.55))
        shot('shop_crates', (0.95, 2.05, 1.60), (1.24, 1.26, 0.28), 42, ob, (1300, 900))
        shot('shop_crate2', (-1.25, 1.95, 1.60), (-1.38, 1.26, 0.28), 42, ob, (1300, 900))
        shot('shop_top', (3.0, 4.6, 4.2), (0, 0, 1.9), 50, ob, (1300, 900))
        shot('shop_lamp', (0.10, 0.95, 1.66), tuple(LAMP), 40, ob, (900, 900), (0.55, -0.85, -0.55))
        shot('shop_behind', (0.3, -1.05, 1.7), (-0.2, 1.0, 0.85), 80, ob, (1500, 900), (0.55, -0.85, -0.55))
        shot('shop_side', (5.2, -4.4, 1.9), (0, 0, 1.1), 45, ob, (1500, 900), (0.55, -0.85, -0.55))
        shot('shop_20m', (1.0, 20, 1.65), (0, 0, 1.6), 22, ob, (900, 600), (0.55, -0.85, -0.55))


def pack(raw, out):
    """gltfpack with the options of tools/pack_glb.sh."""
    exe = os.environ.get('GLTFPACK') or shutil.which('gltfpack') or os.path.expanduser('~/.local/bin/gltfpack')
    subprocess.run([exe, '-i', raw, '-o', out, '-kn', '-km', '-ke', '-kv', '-noq', '-cc', '-ce', 'ext', '-tc', '-tp', '-tu', 'normal,attrib'], check=True)
    n = os.path.getsize(out)
    print(f'{out}: {n / 1e6:.2f} MB', flush=True)
    if n > 4 * 1024 * 1024:
        raise SystemExit('gear.glb is larger than 4 MB')


def main():
    t0 = time.time()
    P['clear_scene']()
    sc = bpy.context.scene
    if sc.world is None:
        sc.world = bpy.data.worlds.new('World')
    results = []
    if not ONLY or any(k.startswith('gr_') for k in ONLY):
        results += build_grenades()
    if not ONLY or 'shop' in ONLY:
        results += build_shop()
    if os.environ.get('GEAR_BLEND'):
        bpy.ops.wm.save_as_mainfile(filepath=os.environ['GEAR_BLEND'], copy=True)
    if not ONLY:
        raw = P['export_glb'](results, 'gear.glb')
        pub = os.path.join(ROOT, 'web', 'public')
        pack(raw, os.path.join(pub, 'gear.glb'))
        with open(os.path.join(pub, 'gear_meta.json'), 'w') as f:
            json.dump(META, f, ensure_ascii=False, separators=(',', ':'))
    if SHOTS:
        shots(results)
    shutil.rmtree(TMP, ignore_errors=True)
    print(f'done in {time.time() - t0:.0f}s', flush=True)


if __name__ == '__main__':
    main()
