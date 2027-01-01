"""Build the mine and the binoculars of the new game (Kalkune #282, #285): data/glb/field_kit.glb, then tools/pack_glb.sh field_kit.glb.

Run headless (it does not touch the house scene or the Blender preferences):
    blender -b --factory-startup --python-exit-code 1 -P blender/build_field_kit.py [-- options]

    --shots <directory>      pictures: six sides of each model, the text, the legs, the plugs, the eyepieces, the far mine
    --icons <directory>      claymore.png and binoculars.png in the light of the icons of the new game (1024 px, transparent)
    --blend <file.blend>     saves the scene (for the QA scripts)
    --fast                   bakes with few samples into a temporary directory, and no GLB

The M18A1: FM 23-23 and the photo of the US Army on Wikimedia Commons (US_M18a1_claymore_mine.jpg). The binoculars: the Soviet B8x30
(each eyepiece has its own focus, no wheel in the middle). All of it is modelled here.

Conventions: the code models in millimetres in the axes of Blender (+Y forward, +Z up); the GLB has metres and the axes of the game (-Z
forward). Each root is one mesh with one material:
    claymore         the origin is on the ground between the legs; the front looks forward, the feet are in the ground
    claymore_far     the same place, for more than 8 m; the same material
    binoculars       the origin is in the middle between the barrels, the objectives look forward. Its empty (extra role) eye = between the eyecups
"""
import argparse, math, os, sys, tempfile, time
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_T = os.path.join(ROOT, 'blender', 'build_turrets.py')
T = {'__file__': _T, '__name__': 'k16turrets'}
exec(compile(open(_T).read(), _T, 'exec'), T)          # its helpers only
A, P, OUT = T['A'], T['P'], T['OUT']
box, ext, cyl, lathe, solid, finish, link, turn, cbox, coin = (A[k] for k in ('box', 'ext', 'cyl', 'lathe', 'solid', 'finish', 'link', 'turn', 'cbox', 'coin'))
curve, tris = T['curve'], T['tris']

SIDE = 512                               # px of each map; the bake has twice as many
LIMITS = {'claymore': 3000, 'claymore_far': 300, 'binoculars': 3000}
LOW, TALL, HALF = 50, 83, 108            # mm: the underside of the body over the ground, its height, half of its width
EYE, FRONT = (34, 4), (57, -3.5)         # x, z: the axis of an eyepiece and of an objective

# ----------------------------------------------------------------------------- materials (bake sources)

ALU, PALE, GREY = (0.46, 0.45, 0.43), (0.225, 0.225, 0.135), (0.075, 0.073, 0.070)
# name: colour, roughness, metallic, wear at the edges, colour there, metallic there, grain (mm), dirt 0..1
MATS = {
    'case': ((0.090, 0.097, 0.044), 0.56, 0.0, 0.75, PALE, 0.0, 0.05, 0.95),
    'letter': ((0.122, 0.128, 0.066), 0.50, 0.0, 1.00, (0.290, 0.288, 0.190), 0.0, 0.03, 0.45),
    'plug': ((0.030, 0.034, 0.019), 0.48, 0.0, 0.70, (0.11, 0.115, 0.065), 0.0, 0.03, 0.60),
    'steel': ((0.150, 0.145, 0.118), 0.50, 0.70, 0.85, (0.42, 0.41, 0.38), 1.0, 0.05, 1.00),
    'brass': ((0.480, 0.330, 0.130), 0.36, 1.0, 0.20, (0.60, 0.44, 0.20), 1.0, 0.02, 0.55),
    'wire': ((0.115, 0.050, 0.030), 0.46, 0.0, 0.30, (0.20, 0.11, 0.07), 0.0, 0.0, 0.35),
    'leather': ((0.0125, 0.0125, 0.0130), 0.60, 0.0, 0.55, GREY, 0.0, 0.26, 0.28),
    'enamel': ((0.0150, 0.0150, 0.0160), 0.34, 0.0, 0.85, ALU, 1.0, 0.02, 0.40),
    'knurl': ((0.0140, 0.0140, 0.0150), 0.42, 0.0, 0.55, ALU, 1.0, 0.45, 0.40),
    'cup': ((0.0110, 0.0110, 0.0115), 0.44, 0.0, 0.45, GREY, 0.0, 0.02, 0.35),
    'dark': ((0.0040, 0.0040, 0.0042), 0.85, 0.0, 0.0, GREY, 0.0, 0.0, 0.0),
    'glass': ((0.030, 0.012, 0.042), 0.05, 0.35, 0.0, GREY, 0.0, 0.0, 0.0),
}
SOIL = (0.120, 0.088, 0.056)
# the icons have 48 px: one clear colour for each material, no wear
PLAIN = {'case': (0.070, 0.080, 0.040), 'letter': (0.780, 0.720, 0.480), 'plug': (0.050, 0.060, 0.040), 'steel': (0.330, 0.300, 0.250), 'brass': (0.700, 0.420, 0.120), 'wire': (0.450, 0.100, 0.060),
         'leather': (0.045, 0.050, 0.062), 'enamel': (0.150, 0.155, 0.170), 'knurl': (0.090, 0.095, 0.110), 'cup': (0.060, 0.065, 0.080), 'dark': (0.010, 0.010, 0.014), 'glass': (0.130, 0.260, 0.520)}
MARKS = {}           # material -> [(image, middle, way right, way up, width, height (m), colour)]


def make_material(name, edge):
    """A used surface: worn edges, fine scratches, dirt in the corners, the soil of the ground on the mine. No light is in it."""
    base, rough, metal, wear, under, umetal, grain, dirt = MATS[name]
    m = bpy.data.materials.new(name + ('_edge' if edge else ''))
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    bsdf = next(n for n in N if n.type == 'BSDF_PRINCIPLED')

    def put(v, s):
        if isinstance(v, tuple):
            s.default_value = (*v, 1) if len(s.default_value) == 4 else v
        elif isinstance(v, (int, float)):
            s.default_value = v
        else:
            L.new(v, s)

    def op(kind, *vs):
        n = N.new('ShaderNodeMath')
        n.operation = kind
        for s, v in zip(n.inputs, vs):
            put(v, s)
        return n.outputs[0]

    def vec(kind, a, b):
        n = N.new('ShaderNodeVectorMath')
        n.operation = kind
        put(a, n.inputs[0])
        put(b, n.inputs[1])
        return n.outputs['Value' if kind == 'DOT_PRODUCT' else 'Vector']

    def ramp(v, a, b):
        n = N.new('ShaderNodeMapRange')
        n.interpolation_type = 'SMOOTHSTEP'
        L.new(v, n.inputs['Value'])
        n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = a, b
        return n.outputs[0]

    def noise(scale, detail=4, stretch=None):
        n = N.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value, n.inputs['Detail'].default_value = scale, detail
        at = tc
        if stretch:
            mp = N.new('ShaderNodeMapping')
            mp.inputs['Rotation'].default_value, mp.inputs['Scale'].default_value = stretch
            L.new(tc, mp.inputs['Vector'])
            at = mp.outputs[0]
        L.new(at, n.inputs['Vector'])
        return next(o for o in n.outputs if o.type == 'VALUE')

    def mix(f, a, b):
        n = N.new('ShaderNodeMixRGB')
        for s, v in zip(n.inputs, (f, a, b)):
            put(v, s)
        return n.outputs[0]

    def bump(height, mm, nor):
        b = N.new('ShaderNodeBump')
        b.inputs['Distance'].default_value = mm * 0.001
        L.new(height, b.inputs['Height'])
        L.new(nor, b.inputs['Normal'])
        return b.outputs[0]

    tc = N.new('ShaderNodeTexCoord').outputs['Object']
    xyz = N.new('ShaderNodeSeparateXYZ')
    L.new(tc, xyz.inputs[0])
    x, y, z = xyz.outputs
    big, mid, fine = noise(26, 4), noise(120, 6), noise(900, 3)
    geo, bev = N.new('ShaderNodeNewGeometry'), N.new('ShaderNodeBevel')
    bev.samples = 8
    bev.inputs['Radius'].default_value = 0.0018
    near = ramp(op('SUBTRACT', 1.0, vec('DOT_PRODUCT', bev.outputs[0], geo.outputs['True Normal'])), 0.02, 0.20)
    ao = N.new('ShaderNodeAmbientOcclusion')
    ao.samples, ao.only_local = 8, True
    ao.inputs['Distance'].default_value = 0.007
    corner = op('SUBTRACT', 1.0, ramp(ao.outputs['AO'], 0.30, 0.85))
    # wear: the edges, broken by the noise, and scratches in two ways on the flat faces; none in the corners
    rub = op('ADD', op('MULTIPLY', op('MAXIMUM', near, 0.75 if edge else 0.0), 0.50), op('ADD', op('MULTIPLY', op('SUBTRACT', mid, 0.5), 0.95), op('MULTIPLY', op('SUBTRACT', fine, 0.5), 0.45)))
    lines = op('MAXIMUM', ramp(noise(1.0, 2, ((0.3, 0.5, 0.7), (60, 1500, 1500))), 0.70, 0.78), ramp(noise(1.0, 2, ((0.2, -0.6, -0.5), (1300, 70, 1300))), 0.71, 0.79))
    worn = op('MAXIMUM', ramp(rub, 0.27, 0.46), op('MULTIPLY', op('MULTIPLY', lines, ramp(big, 0.36, 0.56)), 0.75))
    worn = op('MULTIPLY', op('MULTIPLY', worn, wear), op('SUBTRACT', 1.0, corner))
    col = mix(op('MULTIPLY', ramp(mid, 0.3, 0.72), 0.45), base, tuple(c * 1.5 for c in base))
    if name in ('case', 'letter'):                   # the resin fades in the sun, and rubs to chalk in large places
        col = mix(op('MULTIPLY', ramp(op('ADD', op('MULTIPLY', big, 0.35), op('MULTIPLY', mid, 0.65)), 0.40, 0.66), 0.50), col, (0.150, 0.150, 0.088))
        smear = op('MULTIPLY', ramp(noise(1.0, 6, ((0.2, 0.7, 0.5), (70, 260, 260))), 0.52, 0.74), ramp(big, 0.40, 0.66))
        col = mix(op('MULTIPLY', smear, 0.50), col, (0.300, 0.295, 0.215))
    if name == 'leather':                            # the pebbles of the cloth are rubbed grey, dust lies between them
        v = N.new('ShaderNodeTexVoronoi')
        v.feature = 'SMOOTH_F1'
        v.inputs['Scale'].default_value = 430
        L.new(tc, v.inputs['Vector'])
        pebble = op('SUBTRACT', 1.0, v.outputs['Distance'])
        col = mix(op('MULTIPLY', ramp(pebble, 0.45, 0.85), op('ADD', 0.35, op('MULTIPLY', ramp(big, 0.4, 0.65), 0.65))), col, (0.034, 0.033, 0.032))
    if name == 'glass':                              # the coat: from amber to violet
        col = mix(ramp(op('ADD', z, op('MULTIPLY', x, 0.3)), -0.02, 0.03), (0.040, 0.016, 0.010), base)
    for image, middle, right, up, w, h, ink in MARKS.get(name, []):
        n = N.new('ShaderNodeTexImage')
        n.image, n.extension = image, 'CLIP'
        off = vec('SUBTRACT', tc, tuple(middle))
        uv = N.new('ShaderNodeCombineXYZ')
        L.new(op('ADD', op('DIVIDE', vec('DOT_PRODUCT', off, tuple(right)), w), 0.5), uv.inputs[0])
        L.new(op('ADD', op('DIVIDE', vec('DOT_PRODUCT', off, tuple(up)), h), 0.5), uv.inputs[1])
        L.new(uv.outputs[0], n.inputs['Vector'])
        face = op('GREATER_THAN', vec('DOT_PRODUCT', geo.outputs['True Normal'], tuple(Vector(right).cross(Vector(up)))), 0.8)
        col = mix(op('MULTIPLY', op('MULTIPLY', n.outputs['Color'], face), op('SUBTRACT', 0.95, op('MULTIPLY', ramp(mid, 0.45, 0.70), 0.5))), col, ink)
    col = mix(worn, col, under)
    # dirt: in the corners and in stains; on the mine also from the ground up
    soil = op('ADD', op('MULTIPLY', corner, 0.62), op('MULTIPLY', ramp(big, 0.46, 0.72), 0.34))
    if name in ('case', 'letter', 'steel', 'brass'):
        splash = op('MULTIPLY', ramp(op('ADD', op('MULTIPLY', z, -9.0), op('ADD', op('MULTIPLY', mid, 1.1), op('MULTIPLY', fine, 0.6))), 0.12, 0.62), 0.75)
        soil = op('MAXIMUM', soil, splash)
    soil = op('MULTIPLY', op('MULTIPLY', soil, op('ADD', 0.55, op('MULTIPLY', fine, 0.9))), dirt)
    soil = op('MINIMUM', soil, 0.92)
    L.new(mix(soil, col, SOIL), bsdf.inputs['Base Color'])
    r = op('ADD', rough, op('MULTIPLY', op('SUBTRACT', mid, 0.5), 0.0 if name == 'glass' else 0.34))
    r = op('ADD', r, op('MULTIPLY', worn, 0.36 - rough if umetal else 0.10))
    L.new(op('ADD', op('MULTIPLY', r, op('SUBTRACT', 1.0, soil)), op('MULTIPLY', soil, 0.90)), bsdf.inputs['Roughness'])
    k = op('ADD', metal, op('MULTIPLY', worn, umetal - metal))
    L.new(op('MULTIPLY', k, op('SUBTRACT', 1.0, soil)), bsdf.inputs['Metallic'])
    soft = N.new('ShaderNodeBevel')
    soft.samples = 16
    soft.inputs['Radius'].default_value = 0.0006
    nor = soft.outputs[0]
    if name == 'leather':
        nor = bump(pebble, grain * 2.2, nor)
    elif name == 'knurl':                            # the ribs of the ring round an eyepiece
        turn_ = op('ARCTAN2', op('SUBTRACT', z, EYE[1] / 1000), op('SUBTRACT', op('ABSOLUTE', x), EYE[0] / 1000))
        nor = bump(op('ADD', 0.5, op('MULTIPLY', op('SINE', op('MULTIPLY', turn_, 44.0)), 0.5)), grain, nor)
    elif grain:
        nor = bump(fine, grain, nor)
        nor = bump(op('SUBTRACT', 1.0, worn), 0.06, nor)
    L.new(nor, bsdf.inputs['Normal'])
    return m


A['MATS'].clear()
A['MATS'].update(MATS)
A['make_material'] = make_material


def thread(points, r, sides, m):
    """A wire along the points. Its section turns with the way (parallel transport): a fixed `up` would flip it where the wire hangs."""
    bm = bmesh.new()
    rings, side = [], None
    for i, p in enumerate(points):
        way = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        side = way.orthogonal().normalized() if side is None else (side - way * side.dot(way)).normalized()
        up = way.cross(side)
        rings.append([bm.verts.new(p + (side * math.cos(math.tau * k / sides) + up * math.sin(math.tau * k / sides)) * r) for k in range(sides)])
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    for a, b in zip(rings, rings[1:]):
        for k in range(sides):
            bm.faces.new((a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k]))
    return solid(bm, m)


def lathe_of(rows, axis, c, n):
    """A closed turned part of several materials: rows = (place, radius, material from here on)."""
    bm = A['lathe_bm']([(a, q) for a, q, _ in rows], axis, c, n)
    names = list(dict.fromkeys(m for *_, m in rows[:-1]))
    bm.faces.ensure_lookup_table()
    for i, f in enumerate(bm.faces):                 # n faces for each row, in their order
        f.material_index = {0: 0}.get(k := names.index(rows[i // n][2]), k + 1)
    ob = solid(bm, names[0])
    for m in names[1:]:
        ob.data.materials.append(A['mat'](m))
    return ob


# ----------------------------------------------------------------------------- letters

def letters(line, height):
    """A line of text as a flat mesh (bmesh): the middle at 0, the capitals `height` mm high."""
    cu = bpy.data.curves.new('text', 'FONT')
    cu.body, cu.resolution_u, cu.align_x, cu.size, cu.space_character = line, 2, 'CENTER', 1.0, 1.12
    ob = link(bpy.data.objects.new('text', cu))
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(ob, do_unlink=True)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    top = max(v.co.y for v in bm.verts)
    k = height / top
    for v in bm.verts:
        v.co = Vector((v.co.x * k, v.co.y * k - height / 2, 0))
    return bm


def raised(line, height, place, m='letter', low=-0.6, high=1.1, draft=0.42):
    """Letters of the mould: `place(u, v, h)` puts a point of the line on the body; their walls lean, as a mould needs it."""
    bm = letters(line, height)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(9), verts=bm.verts, edges=bm.edges)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    out = {}
    rim = [e for e in bm.edges if len(e.link_faces) == 1]
    for e in rim:
        loop = e.link_loops[0]
        a, b = loop.vert, loop.link_loop_next.vert                  # the face is on the left
        d = (b.co - a.co).normalized()
        for v in (a, b):
            out.setdefault(v, []).append(Vector((d.y, -d.x, 0)))
    feet = {}
    for v, ns in out.items():
        n = sum(ns, Vector()).normalized()
        feet[v] = (v.co + n * draft / max(0.5, n.dot(ns[0])))
    walls = [(e.link_loops[0].vert, e.link_loops[0].link_loop_next.vert) for e in rim]
    low_verts = {v: bm.verts.new(place(p.x, p.y, low)) for v, p in feet.items()}
    for v in list(bm.verts):
        if v not in low_verts.values():
            v.co = place(v.co.x, v.co.y, high)
    for a, b in walls:
        bm.faces.new((b, a, low_verts[a], low_verts[b]))
    # the walls lean outward: they look away from the letter and up
    bm.normal_update()
    way = place(0, 0, 1) - place(0, 0, 0)
    if sum(f.normal.dot(way) * f.calc_area() for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    return solid(bm, m, flat=True)


def printed(name, lines, height, gap, px=12):
    """Lines of ink as a picture (white on black), `height` mm for a capital; returns it with its size in mm."""
    parts = []
    for i, line in enumerate(lines):
        bm = letters(line, height)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        parts += [[(v.co.x, v.co.y - i * gap) for v in f.verts] for f in bm.faces]
        bm.free()
    t = np.array(parts)
    lo, hi = t.min((0, 1)) - 1, t.max((0, 1)) + 1
    w, h = np.ceil((hi - lo) * px).astype(int)
    ink = np.zeros((h, w), bool)
    for a, b, c in (t - lo) * px:
        x0, y0 = np.floor(np.minimum(np.minimum(a, b), c)).astype(int)
        x1, y1 = np.ceil(np.maximum(np.maximum(a, b), c)).astype(int)
        X, Y = np.arange(x0, x1) + 0.5, (np.arange(y0, y1) + 0.5)[:, None]
        d = [(q[0] - p[0]) * (Y - p[1]) - (q[1] - p[1]) * (X - p[0]) for p, q in ((a, b), (b, c), (c, a))]
        ink[y0:y1, x0:x1] |= ((d[0] >= 0) & (d[1] >= 0) & (d[2] >= 0)) | ((d[0] <= 0) & (d[1] <= 0) & (d[2] <= 0))
    img = bpy.data.images.new(name, int(w), int(h))
    img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(np.repeat(ink[..., None], 4, 2).astype(np.float32).ravel())
    img.update()
    img.pack()
    return img, w / px, h / px


def mark(m, lines, height, gap, middle, right, up, ink):
    img, w, h = printed('mark', lines, height, gap)
    MARKS.setdefault(m, []).append((img, Vector(middle) / 1000, right, up, w / 1000, h / 1000, ink))


# ----------------------------------------------------------------------------- the mine

def face(x):
    """y of the front of the body: convex to the enemy."""
    return 17.5 - 16.0 * (x / HALF) ** 2


def rear(x):
    return -10.5 - 7.0 * (x / HALF) ** 2


def body(columns, front, back, m='case'):
    """The body as a loft along x. columns: (x, rim 0..1, z of the lower and of the upper edge); rows: (z of TALL, out from the face, for the rim)."""
    bm = bmesh.new()
    rings = []
    for x, rim, z0, z1 in columns:
        ring = []
        for rows, at, s in ((front, face, 1), (back[::-1], rear, -1)):
            for z, d, r in rows:
                ring.append(bm.verts.new((x, at(x) + s * (d + (r - d) * rim), LOW + min(max(z, z0), z1))))
        rings.append(ring)
    n = len(rings[0])
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-3)
    return solid(bm, m)


def claymore():
    ends = [(108, 1, 6, 74), (107.2, 1, 3, 78), (104.5, 1, 0.8, 81.6), (101.5, 1, 0, TALL), (99.4, 0, 0, TALL)]
    columns = [(-x, *r) for x, *r in ends] + [(x, 0, 0, TALL) for x in (-80, -58, -35, -12, 12, 35, 58, 80)] + [(x, *r) for x, *r in ends[::-1]]
    # the lower lip and the rim stand out: the panel with the text lies between them
    front = [(0, -1.5, -1.5), (1.6, 0.0, 0.0), (7.5, 0.0, 0.0), (9.2, -2.2, 0.0), (76.5, -2.2, -0.2), (78, -0.6, -0.2), (81.6, -0.6, -0.6), (TALL, -2.4, -2.4)]
    back = [(0, -1.5, -1.5), (1.6, 0.0, 0.0), (6.5, 0.0, 0.0), (8.0, -1.8, 0.0), (75.5, -1.8, 0.0), (77, 0.0, 0.0), (81.6, 0.0, 0.0), (TALL, -1.6, -1.6)]
    body(columns, front, back)
    top = LOW + TALL
    on = lambda x: face(x) - 2.2
    raised('FRONT', 12.4, lambda u, v, h: Vector((-u, on(u) + h, LOW + 56.5 + v)))
    raised('TOWARD ENEMY', 12.4, lambda u, v, h: Vector((-u, on(u) + h, LOW + 34.0 + v)))
    raised('BACK', 11.0, lambda u, v, h: Vector((u, rear(u) + 1.8 - h, LOW + 57 + v)))
    # the sight: a block with a slit for the eye, open at the top; an arrow to the enemy at each side
    ext([(-11, top - 1.5), (12, top - 1.5), (11, top + 11), (6, top + 13), (-6, top + 13), (-10, top + 11)], 'X', -15, 15, 'case', 0.8,
        cuts=[cbox((-1.3, 1.3), (-30, 30), (top + 3, top + 30)), cbox((-7, 7), (-30, -7.4), (top + 5, top + 30))])
    for s in (-1, 1):
        x = 27 * s
        arrow = ext([(-1.3, -7), (1.3, -7), (1.3, 3), (4, 3), (0, 10), (-4, 3), (-1.3, 3)], 'Z', top - 1, top + 0.9, 'letter', 0)
        for v in arrow.data.vertices:                             # its walls lean, as those of the letters
            k = 1.15 if v.co.z < top else 1.0
            v.co = (x + v.co.x * k, 1.5 + (v.co.y - 1.5) * k, v.co.z)
        # the fuze well leans outward: a boss, the collar, the ribbed nut of the adapter
        at = (62 * s, -0.5, top)
        xf = turn('Y', 40 * s, at)
        ext([(45 * s, top - 1), (81 * s, top - 1), (73 * s, top + 6), (62 * s, top + 8), (52 * s, top + 4)], 'Y', -9.5, 9.5, 'case', 0)
        lathe([(-1, 8.6), (9, 8.6), (10, 7.6), (10, 6)], 'case', 'Z', at, 12, xf=xf)
        lathe([(9, 6.2), (13, 6.2), (13, 8.2), (14, 9.2), (22, 9.2), (23.2, 8.0), (23.2, 0)], 'plug', 'Z', at, 12, xf=xf)
        for i in range(9):                                        # ribs for the fingers
            a = math.tau * i / 9
            c = (at[0] + 9.0 * math.cos(a), at[1] + 9.0 * math.sin(a))
            r = [(c[0] + 1.1 * math.cos(a + q), c[1] + 1.1 * math.sin(a + q)) for q in (-2.1, 0, 2.1)]
            ext(r, 'Z', top + 14.4, top + 21.6, 'plug', 0, xf=xf)
        if s < 0:                                                 # the shipping plug: closed
            lathe([(23, 5.2), (29, 5.2), (30, 4.2), (30, 0)], 'plug', 'Z', at, 10, xf=xf)
        else:                                                     # the blasting cap is in: its sleeve and the wire
            lathe([(23, 4.4), (27, 4.4), (27, 3.3), (36, 3.3), (37, 2.4), (37, 0)], 'brass', 'Z', at, 8, xf=xf)
            tip, way = xf @ Vector((at[0], at[1], top + 36)), (xf.to_3x3() @ Vector((0, 0, 1)))
            p = [tip, tip + way * 9, tip + way * 15 + Vector((2, -9, -4)), Vector((96, -26, top + 8)), Vector((88, -24.5, top - 24))]
            for i in range(19):                                   # the curl hangs at the back; its turns differ, as a hand winds them
                a, q = 0.1 - math.tau * i / 8, 16.5 - 0.22 * i
                p.append(Vector((69 + 0.12 * i + q * math.cos(a), -20.0 - 0.22 * i, top - 36 + q * math.sin(a))))
            p += [Vector((58, -23.8, top - 58)), Vector((52, -21.5, top - 63))]
            thread(curve(p, 58), 1.3, 4, 'wire')
            box((44, 56), (-24.6, -17.5), (top - 66.5, top - 59.5), 'plug', 0.8)      # the shunt at its end
    # the scissor legs: two flat strips on one rivet, their points in the ground
    for s in (-1, 1):
        x, z = 63 * s, LOW - 5.5
        pivot = Matrix.Translation((x, -1, z)) @ Matrix.Rotation(math.radians(38 * s), 4, 'Z')
        box((-7, 7), (-4.6, 4.6), (4.2, 7.5), 'steel', 0, xf=pivot)
        for y in (-3.5, 2.7):
            ext([(-5.5, 6), (-5.5, -1.5), (-3, -5), (3, -5), (5.5, -1.5), (5.5, 6)], 'Y', y, y + 0.8, 'steel', 0, xf=pivot)
        for k, y in ((-1, -1.35), (1, 1.35)):
            leg = pivot @ Matrix.Rotation(math.radians(27 * k), 4, 'Y')
            pts = [(-4.6, 0), (-3.2, 3.4), (0, 4.6), (3.2, 3.4), (4.6, 0), (4.6, -80), (0, -96), (-4.6, -80)]
            ext(pts, 'Y', y - 0.9, y + 0.9, 'steel', 0, xf=leg)
        lathe([(-5.2, 0), (-5.0, 2.2), (-4.0, 3.0), (4.0, 3.0), (5.0, 2.2), (5.2, 0)], 'brass', 'Y', (0, 0, 0), 8, xf=pivot)


def claymore_far():
    columns = [(-108, 0, 2, 80), (-72, 0, 0, TALL), (-36, 0, 0, TALL), (0, 0, 0, TALL), (36, 0, 0, TALL), (72, 0, 0, TALL), (108, 0, 2, 80)]
    body(columns, [(0, 0, 0), (8, 0, 0), (9, -1.8, 0), (TALL, -1.0, 0)], [(0, 0, 0), (TALL, 0, 0)])
    top = LOW + TALL
    box((-15, 15), (-10, 11), (top - 1, top + 12), 'case', 0)
    for s in (-1, 1):
        at = (62 * s, -0.5, top)
        lathe([(-3, 8.8), (24, 8.8), (30, 0)], 'plug', 'Z', at, 6, xf=turn('Y', 40 * s, at))
        pivot = Matrix.Translation((63 * s, -1, LOW - 5.5)) @ Matrix.Rotation(math.radians(38 * s), 4, 'Z')
        for k in (-1, 1):
            leg = pivot @ Matrix.Rotation(math.radians(27 * k), 4, 'Y')
            ext([(-4.6, 2.2 * k - 2.0), (4.6, 2.2 * k - 2.0), (0, 2.2 * k + 2.0)], 'Z', -58, 7 + k, 'steel', 0, xf=leg)
    ring = [Vector((71 + 15 * math.cos(math.tau * i / 6), -20, top - 34 - 15 * math.sin(math.tau * i / 6))) for i in range(7)]      # on down from the plug: a hairpin would fold the wire
    tip = Vector((79, -0.5, top + 21))
    thread([tip, Vector((94, -24, top + 4))] + ring, 1.8, 3, 'wire')


# ----------------------------------------------------------------------------- the binoculars

def outline(s, out, n=24):
    """The section of a housing (x, z): the prisms behind the eyepiece and the barrel of the objective, with a waist between them; `out` mm larger."""
    circles = ((Vector(EYE), 18.3), (Vector(FRONT), 21.6))
    pts = []
    last = None
    for i in range(n + 1):
        d = Vector((math.cos(math.tau * i / n), math.sin(math.tau * i / n)))
        k = max((0, 1), key=lambda j: circles[j][0].dot(d) + circles[j][1])
        p = circles[k][0] + d * (circles[k][1] + out)
        if last is not None and k != last[0]:
            w = last[1].lerp(p, 0.5)
            pts.append(w - (w - (circles[0][0] + circles[1][0]) / 2).normalized() * 1.7)
        if i < n:
            pts.append(p)
        last = (k, p)
    return [(s * x, z) for x, z in pts]


def shell(s, rows, m, caps=(True, True)):
    """A housing as a loft along y: rows = (y, how much larger)."""
    bm = bmesh.new()
    rings = [[bm.verts.new((x, y, z)) for x, z in outline(s, o)] for y, o in rows]
    n = len(rings[0])
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    return solid(bm, m)


def binoculars():
    for s in (-1, 1):
        shell(s, [(-25, 0), (30, 0)], 'leather')
        shell(s, [(-24, 0.4), (-24, 1.4), (-28.2, 1.4), (-29.6, -0.2)], 'enamel')
        shell(s, [(29, 0.4), (29, 1.4), (33.2, 1.4), (34.6, -0.2)], 'enamel')
        e, f = (EYE[0] * s, 0, EYE[1]), (FRONT[0] * s, 0, FRONT[1])
        # the objective: the barrel, its ring, the black inside, the glass
        lathe_of([(33, 0, 'enamel'), (33, 19.8, 'enamel'), (43, 19.8, 'enamel'), (44.6, 20.9, 'enamel'), (58.8, 21.3, 'enamel'), (59.8, 20.3, 'enamel'), (59.6, 18.2, 'dark'),
                  (50.5, 16.2, 'glass'), (52.4, 9, 'glass'), (53.0, 0, 'glass')], 'Y', f, 22)
        # the eyepiece: the neck, the ribbed ring of the focus, the eyecup, the glass
        lathe_of([(-28, 0, 'enamel'), (-28, 16.2, 'enamel'), (-34.6, 15.2, 'enamel'), (-35.4, 17.2, 'knurl'), (-46.4, 17.2, 'enamel'), (-47.4, 15.9, 'cup'), (-48.8, 17.1, 'cup'),
                  (-60.5, 18.0, 'cup'), (-63.4, 17.0, 'cup'), (-63.4, 15.0, 'cup'), (-55.5, 10.0, 'glass'), (-56.8, 0, 'glass')], 'Y', e, 18)
        # two arms of the hinge at each side, the right pair before the left pair
        for y in ((-27.7, 18.3) if s > 0 else (-21.1, 24.9)):
            arc = [(8.6 * math.cos(math.radians(a)) * s, 8 + 8.6 * math.sin(math.radians(a))) for a in (62, 100, 140, 180, 220, 260, 298)]
            ext(arc + [(11 * s, -1), (21 * s, -9), (21 * s, 18), (11 * s, 15.6)], 'Y', y, y + 6.1, 'enamel', 0.5)
        ext([(77.0 * s, -16), (80.3 * s, -16), (80.3 * s, -21), (77.0 * s, -21), (77.0 * s, -22.6), (82.0 * s, -22.6), (82.0 * s, -14.4), (77.0 * s, -14.4)], 'Z', -5, 3, 'enamel', 0)      # for the strap
        for x, z in ((71 * s, 9), (43 * s, -16.5)):
            for y, h in ((-29.6, -0.7), (34.6, 0.7)):
                lathe([(-h, 2.0), (h, 1.7), (h, 0)], 'brass', 'Y', (x, y, z), 7)
    lathe([(-28.4, 0), (-28.4, 5.6), (-27.2, 7.2), (-14.5, 7.2), (-14, 5.4), (17.5, 5.4), (18, 7.2), (31.4, 7.2), (32.6, 5.6), (32.6, 0)], 'enamel', 'Y', (0, 0, 8), 12)
    coin('Y', (0, 32.6, 8), 3.6, 0.8, 'brass', 1.0, 10)
    coin('Y', (0, -28.4, 8), 3.6, -0.8, 'brass', 1.0, 10)


# ----------------------------------------------------------------------------- the atlas

def unwrap(parts, share):
    """One atlas for `parts`: share(object, material, normal) = how large a chart is; a letter is one chart, seen from its front."""
    todo = []
    for ob in parts:
        me = ob.data
        while len(me.uv_layers):
            me.uv_layers.remove(me.uv_layers[0])
        me.uv_layers.new(name='UVMap')
        name = lambda p: me.materials[p.material_index].name.removesuffix('_edge')
        flat = [p for p in me.polygons if name(p) == 'letter']
        owner = {i: p for p in me.polygons for i in p.loop_indices}
        for loops, pts in A['charts'](ob):
            p = max({owner[i].index: owner[i] for i in loops}.values(), key=lambda q: q.area)
            if name(p) != 'letter':
                todo.append((ob, loops, *A['flat_box'](pts), share(ob, name(p), p.normal)))
        # the letters, by their islands
        group = {}

        def root(v):
            while group.setdefault(v, v) != v:
                v = group[v]
            return v
        for p in flat:
            for v in p.vertices[1:]:
                group[root(v)] = root(p.vertices[0])
        lands = {}
        for p in flat:
            lands.setdefault(root(p.vertices[0]), []).append(p)
        for ps in lands.values():
            n = sum((p.normal * p.area for p in ps), Vector()).normalized()
            u = (Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((0, 1, 0))).cross(n).normalized()
            v = n.cross(u)
            loops = [i for p in ps for i in p.loop_indices]
            at = [me.vertices[me.loops[i].vertex_index].co * 1000 for i in loops]
            pts = np.array([(q.dot(u), q.dot(v)) for q in at])
            todo.append((ob, loops, pts - pts.min(0), np.ptp(pts, 0), share(ob, 'letter', n)))
    gap = 2

    def boxes(scale):
        return [(math.ceil(d[0] * scale * w) + gap, math.ceil(d[1] * scale * w) + gap) for _, _, _, d, w in todo]
    lo, hi, at = 0.1, 8.0, None
    while hi - lo > 0.005 or at is None:
        k = (lo + hi) / 2
        got = A['skyline'](boxes(k), SIDE - gap)
        lo, hi, at = (k, hi, got) if got else (lo, k, at)
    uv = {ob.name: np.zeros((len(ob.data.loops), 2), np.float32) for ob in parts}
    for (ob, loops, q, _, w), (x, y) in zip(todo, at):
        uv[ob.name][loops] = (q * lo * w + (x + gap, y + gap)) / SIDE
    for ob in parts:
        ob.data.uv_layers[0].data.foreach_set('uv', uv[ob.name].ravel())
    print(f'UV atlas {parts[0].name}: {len(todo)} charts, {lo:.2f} px/mm', flush=True)


def share_mine(ob, m, n):
    k = {'wire': 0.45, 'steel': 0.75, 'brass': 0.8, 'plug': 0.85}.get(m, 1.0)
    if m == 'case':
        k = 1.25 if n.y > 0.6 else 0.9 if n.y < -0.6 else 0.6 if n.z < -0.6 else 0.9
    return k * (0.32 if ob.name.endswith('_far') else 1.0)


def share_glass(ob, m, n):
    if m == 'enamel' and n.y < -0.9:
        return 1.35                       # the plate with the name, before the eye
    return {'dark': 0.35, 'leather': 0.95, 'knurl': 1.15, 'cup': 1.1}.get(m, 0.9)


def save_small(imgs, root, whole=P['save_maps']):
    for img in imgs.values():
        img.scale(SIDE, SIDE)
    return whole(imgs, root)


P['save_maps'] = save_small


# ----------------------------------------------------------------------------- checks and pictures

def turned(ob):
    """How many of 20000 rays from outside meet the back of a face first. A few pass where `finish` took a hidden face away."""
    me = ob.data
    tree = BVHTree.FromPolygons([v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
    c = sum((Vector(b) for b in ob.bound_box), Vector()) / 8
    r = ob.dimensions.length / 2
    rng = np.random.default_rng(16)
    bad = 0
    for d in rng.normal(size=(20000, 3)):
        d = Vector(d).normalized()
        side = Vector(rng.normal(size=3)).cross(d).normalized() * r * 0.8 * math.sqrt(rng.random())
        hit, n, _, _ = tree.ray_cast(c + d * r * 2 + side, -d)
        bad += hit is not None and n.dot(d) < -1e-3
    return bad


def camera():
    sc = bpy.context.scene
    cam = link(bpy.data.objects.new('cam', bpy.data.cameras.new('cam')))
    cam.data.clip_start, cam.data.clip_end, sc.camera = 0.01, 50, cam
    sc.render.engine = 'CYCLES'
    sc.cycles.device, sc.cycles.samples, sc.cycles.use_denoising = P['cycles_device'](), 64, True
    sc.render.image_settings.file_format = 'PNG'
    return cam


def look(cam, at, way, size=None, far=1.0):
    way = Vector(way).normalized()
    cam.location = Vector(at) + way * far
    up = 'Y'
    cam.rotation_euler = (-way).to_track_quat('-Z', up).to_euler()
    if size:
        cam.data.type, cam.data.ortho_scale = 'ORTHO', size
    else:
        cam.data.type = 'PERSP'


def shots(folder, by):
    os.makedirs(folder, exist_ok=True)
    sc, cam = bpy.context.scene, camera()
    sc.render.resolution_x, sc.render.resolution_y = 760, 560
    bg = next(n for n in sc.world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs[0].default_value, bg.inputs[1].default_value = (0.60, 0.66, 0.74, 1), 0.75
    lights = []
    for way, power, angle in (((0.5, 0.45, 0.8), 3.0, 0.05), ((-0.6, -0.5, 0.6), 1.5, 0.3)):
        sun = link(bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')))
        sun.data.energy, sun.data.angle = power, angle
        sun.rotation_euler = (-Vector(way)).to_track_quat('-Z', 'Y').to_euler()
        lights.append(sun)
    me = bpy.data.meshes.new('ground')
    me.from_pydata([(-3, -3, 0), (3, -3, 0), (3, 3, 0), (-3, 3, 0)], [], [(0, 1, 2, 3)])
    ground = link(bpy.data.objects.new('ground', me))
    ground.data.materials.append(bpy.data.materials.new('ground'))
    sides = {'front': (0, 1, 0), 'back': (0, -1, 0), 'right': (1, 0, 0), 'left': (-1, 0, 0), 'top': (0, 0.001, 1), 'under': (0, 0.001, -1)}
    Y = Vector((0, 1, 0))

    def take(name, model, at, way, size=None, far=1.0, lens=50, floor=False):
        for ob in by.values():
            ob.hide_render = ob is not by[model]
        ground.hide_render = not floor
        cam.data.lens = lens
        look(cam, at, way, size, far)
        sc.render.filepath = os.path.join(folder, f'{name}.png')
        bpy.ops.render.render(write_still=True)
    for model, mid, size in (('claymore', (0, 0, 0.065), 0.30), ('binoculars', (0, 0, 0), 0.215)):
        for side, way in sides.items():
            take(f'{model}_{side}', model, mid, way, size)
    mine, glass = 'claymore', 'binoculars'
    take('near_mine', mine, (0, 0, 0.075), (-0.55, 1, 0.45), far=0.43, floor=True)
    take('near_mine_back', mine, (0.01, 0, 0.08), (0.55, -1, 0.55), far=0.43, floor=True)
    take('near_text', mine, (0, 0.01, 0.095), (-0.25, 1, 0.12), far=0.30)
    take('near_legs', mine, (-0.06, 0, 0.03), (-0.5, 1, 0.25), far=0.26, floor=True)
    take('near_plugs', mine, (0.05, 0, 0.14), (0.35, -1, 0.65), far=0.30)
    take('near_far', 'claymore_far', (0, 0, 0.075), (-0.55, 1, 0.45), far=0.43, floor=True)
    take('near_glass', glass, (0, 0, 0), (-0.7, 1, 0.55), far=0.32)
    take('near_glass_back', glass, (0, 0, 0), (0.45, -1, 0.75), far=0.32)
    take('near_eyes', glass, (0.02, -0.04, 0), (0.15, -1, 0.35), far=0.24)
    for ob in lights + [ground, cam]:
        bpy.data.objects.remove(ob, do_unlink=True)


def icons(folder, by):
    """The light of game/weapons/gun_icons.gd: a low warm sun from the right, a cold sky from the left; the plain colours of the materials."""
    os.makedirs(folder, exist_ok=True)
    sc, cam = bpy.context.scene, camera()
    sc.render.film_transparent = True
    sc.render.resolution_x = sc.render.resolution_y = 1024
    sc.view_settings.view_transform = 'Standard'
    sc.render.image_settings.color_mode = 'RGBA'
    for name, way in (('claymore', (-0.42, 1, 0.55)), ('binoculars', (-0.42, 1, 0.80))):
        ob = by[name]
        for o in by.values():
            o.hide_render = o is not ob
        look(cam, (0, 0, 0), way, 1.0)
        bpy.context.view_layer.update()
        turn_ = cam.matrix_world.to_3x3()
        seen = [turn_.transposed() @ v.co for v in ob.data.vertices if name != 'claymore' or v.co.z > -0.012]
        lo, hi = (Vector(f(p[i] for p in seen) for i in range(3)) for f in (min, max))
        cam.location = turn_ @ Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, hi.z + 0.5))
        cam.data.ortho_scale = max(hi.x - lo.x, hi.y - lo.y) * 1.04
        m = bpy.data.materials.new('icon')
        m.use_nodes = True
        N, L = m.node_tree.nodes, m.node_tree.links
        N.clear()
        tex, geo, ao, out, glow = (N.new('ShaderNode' + k) for k in ('Attribute', 'NewGeometry', 'AmbientOcclusion', 'OutputMaterial', 'Emission'))
        tex.attribute_name = 'plain'
        ao.inputs['Distance'].default_value = 0.02

        def vec(op, a, b):
            n = N.new('ShaderNodeVectorMath')
            n.operation = op
            for s, v in zip(n.inputs, (a, b)):
                if isinstance(v, (tuple, Vector)):
                    s.default_value = tuple(v)
                else:
                    L.new(v, s)
            return n.outputs['Value' if op == 'DOT_PRODUCT' else 'Vector']

        def lamp(way, colour):
            n = N.new('ShaderNodeMath')
            n.operation = 'MAXIMUM'
            L.new(vec('DOT_PRODUCT', geo.outputs['Normal'], turn_ @ Vector(way).normalized()), n.inputs[0])
            return vec('MULTIPLY', n.outputs[0], colour)
        light = vec('ADD', vec('ADD', lamp((0.55, 0.62, 0.42), (1.25, 0.95, 0.69)), lamp((-0.5, 0.55, 0.5), (0.34, 0.41, 0.55))), (0.20, 0.21, 0.27))
        L.new(vec('MULTIPLY', vec('MULTIPLY', tex.outputs['Color'], light), ao.outputs['Color']), glow.inputs['Color'])
        L.new(glow.outputs[0], out.inputs['Surface'])
        old = ob.data.materials[0]
        ob.data.materials[0] = m
        hidden = None
        if name == 'claymore':                       # the points of the legs are in the ground
            cut = bmesh.new()
            cut.from_mesh(ob.data)
            hidden, ob.data = ob.data, ob.data.copy()
            bmesh.ops.bisect_plane(cut, geom=cut.verts[:] + cut.edges[:] + cut.faces[:], plane_co=(0, 0, -0.012), plane_no=(0, 0, -1), clear_outer=True)
            cut.to_mesh(ob.data)
            cut.free()
        sc.render.filepath = os.path.join(folder, name + '.png')
        bpy.ops.render.render(write_still=True)
        if hidden:
            ob.data = hidden
        ob.data.materials[0] = old
    bpy.data.objects.remove(cam, do_unlink=True)


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--shots')
    a.add_argument('--icons')
    a.add_argument('--blend')
    a.add_argument('--fast', action='store_true')
    o = a.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    t0 = time.time()
    P['clear_scene']()
    P['FAST'] = o.fast
    if o.fast:
        P['TEX'] = tempfile.mkdtemp(prefix='fieldkit')
    sc = bpy.context.scene
    sc.world = bpy.data.worlds.new('World')
    sc.world.use_nodes = True
    X, Z = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
    mark('case', ['MINE, APERS, M18A1', 'LOT LOP-3-87'], 6.0, 10.5, (0, rear(0), LOW + 28), X, Z, (0.012, 0.013, 0.010))
    mark('enamel', ['Б8×30'], 5.0, 8, (-63.5, -29.6, -5), X, Z, (0.62, 0.61, 0.56))
    mark('enamel', ['№ 781645'], 3.4, 8, (63.5, -29.6, -5), X, Z, (0.62, 0.61, 0.56))
    by, paths = {}, {}
    for root, makes, share in (('claymore', (claymore, claymore_far), share_mine), ('binoculars', (binoculars,), share_glass)):
        own = []
        for i, make in enumerate(makes):
            make()
            ob = finish(make.__name__, 'part')
            del ob['role']
            ob.location.x = i                        # beside each other: they must not darken each other in the bake
            own.append(ob)
            for left in [x for x in sc.objects if x not in own and x.name not in by]:      # `coin` makes a cutter for each axis and uses one
                bpy.data.objects.remove(left, do_unlink=True)
        unwrap(own, share)
        bpy.context.view_layer.update()
        paths[root] = P['bake'](own, root, (2 * SIDE,) * 3)
        m = P['export_material'](root, paths[root])
        for ob in own:
            plain = ob.data.attributes.new('plain', 'FLOAT_COLOR', 'FACE')
            plain.data.foreach_set('color', [v for q in ob.data.polygons for v in (*PLAIN[ob.data.materials[q.material_index].name.removesuffix('_edge')], 1.0)])
            ob.location.x = 0
            ob.data.materials.clear()
            ob.data.materials.append(m)
            ob.data.polygons.foreach_set('material_index', [0] * len(ob.data.polygons))
            by[ob.name] = ob
    eye = link(bpy.data.objects.new('eye', None))
    eye.location, eye['role'], eye.parent = (0, -0.0638, EYE[1] / 1000), 'eye', by['binoculars']
    bpy.context.view_layer.update()

    bad = []
    print('\nmesh            triangles    limit   size x, y, z (mm)         lowest (mm)   faces turned inside out')
    for name, ob in by.items():
        d, wrong = ob.dimensions * 1000, turned(ob)
        print(f'{name:14s} {tris(ob):10d} {LIMITS[name]:8d}   {d.x:6.1f} {d.y:6.1f} {d.z:6.1f} {min(v.co.z for v in ob.data.vertices) * 1000:15.1f} {wrong:14d}')
        if tris(ob) > LIMITS[name]:
            bad.append(f'{name}: too many triangles')
        if wrong > 5:
            bad.append(f'{name}: {wrong} rays meet the back of a face')
        if max(abs(v) for v in (*ob.location, *ob.rotation_euler)) > 0 or tuple(ob.scale) != (1, 1, 1):
            bad.append(f'{name}: its transform is not applied')
    for root, maps in paths.items():
        for path in maps.values():
            img = bpy.data.images.load(path, check_existing=True)
            print(f'{os.path.basename(path):24s} {img.size[0]} x {img.size[1]}')
            if tuple(img.size) != (SIDE, SIDE):
                bad.append(f'{path}: not {SIDE} px')
    if o.blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(o.blend))
    if o.shots:
        shots(o.shots, by)
    if o.icons:
        icons(o.icons, by)
    for ob in by.values():
        ob.hide_render = False
        ob.data.attributes.remove(ob.data.attributes['plain'])
    if not o.fast:
        path = os.path.join(P['RAW'], 'field_kit.glb')
        os.makedirs(P['RAW'], exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_extras=True, export_yup=True, export_apply=False, export_animations=False, export_tangents=False, export_image_format='AUTO')
        print(f'{path}: {os.path.getsize(path) / 1e6:.2f} MB')
    print(f'done in {time.time() - t0:.0f} s', flush=True)
    for b in bad:
        print('BAD', b)
    if bad:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
