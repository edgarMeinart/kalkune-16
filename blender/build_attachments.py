"""Build the weapon modules (sights, suppressors, grips, bipod, laser, light) of web/public/attachments.glb. All of them
are modelled here; one atlas and one material (`k16_attach`) for all.

Run headless (does not touch the house scene or the Blender preferences):
    /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/build_attachments.py

Environment switches for iteration:
    ATTACH_ONLY=a_kobra,a_supp_rifle   only these roots (comma list): previews, no GLB, textures in the temp directory
    ATTACH_FAST=1                      512 px bakes with few samples

Conventions (blender/weapons/README.md): metres; +Y forward along the bore, +Z up, +X to the right of the shooter;
origin of a root = the mount point of the weapon (empties mount_* of weapons.glb and arsenal.glb):
    sights          the top centre of the receiver; the base (base_rail or base_dovetail) fills z = 0 .. 12 mm, the
                    sight body starts at 12 mm; a_rmr stands on the slide without a base
    muzzle modules  the end of the barrel, the body goes to +Y
    under modules   the underside of the handguard, the body hangs to -Z
    side modules    the left face of the handguard, the body goes to -X
Each root empty has the mesh child <root>_body (extra role) and a_bipod also <root>_legs (extras hinge = [x, y, z] in the
frame of the root, fold = degrees about +X from the opened to the folded legs). Empties (extra role): window (centre of
the glass of a reflex sight, extras w, h; the game draws the glass), lens (centre of the eye lens of a scope, extra r;
the game draws the picture there), sight and eye (two points on the optical axis: x = 0, parallel to Y), tip (the front
end of a suppressor or a compensator), beam (the front centre of a laser or a light).

The code below models in millimetres; `finish` scales to metres.

Outputs:
    blender/tex/props/attachments_color.jpg, attachments_orm.png (R AO, G roughness, B metallic), attachments_normal.png
    data/glb/attachments.glb (tools/pack_glb.sh attachments.glb: web/public/)
    blender/previews/attach_<id>.png (from behind, from the front, from the eye or from the side)
"""
import bpy, bmesh, math, os, sys, tempfile, time
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_P = os.path.join(ROOT, 'blender', 'build_props.py')
P = {'__file__': _P, '__name__': 'k16props'}
exec(compile(open(_P).read(), _P, 'exec'), P)          # helpers only (its main() does not run)
link, select_only, bbox, pixels, write_png = P['link'], P['select_only'], P['bbox'], P['pixels'], P['write_png']

FAST = os.environ.get('ATTACH_FAST') == '1'
ONLY = set(filter(None, os.environ.get('ATTACH_ONLY', '').split(',')))
RES = (512, 512, 256) if FAST else (2048, 2048, 512)   # colour, normal, AO/roughness/metal
if ONLY:
    P['TEX'] = tempfile.mkdtemp()
P['FAST'] = FAST
BASE = 12.0          # mm, the height of the bases: the underside of every sight body but a_rmr

# ----------------------------------------------------------------------------- materials (bake sources)

STEEL, ALU, GREY = (0.42, 0.41, 0.39), (0.56, 0.56, 0.57), (0.10, 0.10, 0.10)
# name: colour, roughness, metallic, wear (0..1), colour of the worn edges, metallic of them, grain (bump, mm)
MATS = {
    'anod': ((0.030, 0.031, 0.034), 0.46, 0.75, 0.85, ALU, 1.0, 0.010),
    'anod2': ((0.052, 0.053, 0.056), 0.40, 0.80, 0.80, ALU, 1.0, 0.008),
    'steel': ((0.060, 0.058, 0.056), 0.42, 0.90, 0.90, STEEL, 1.0, 0.008),
    'bare': ((0.34, 0.33, 0.32), 0.34, 1.00, 0.30, STEEL, 1.0, 0.006),
    'enamel': ((0.040, 0.042, 0.040), 0.44, 0.10, 0.90, STEEL, 1.0, 0.012),
    'hammer': ((0.075, 0.090, 0.066), 0.42, 0.10, 0.90, STEEL, 1.0, 0.060),
    'polymer': ((0.026, 0.026, 0.027), 0.62, 0.00, 0.45, GREY, 0.0, 0.030),
    'grip': ((0.022, 0.022, 0.022), 0.74, 0.00, 0.35, GREY, 0.0, 0.110),
    'rubber': ((0.016, 0.016, 0.016), 0.84, 0.00, 0.25, (0.05, 0.05, 0.048), 0.0, 0.035),
    'dark': ((0.004, 0.004, 0.004), 0.90, 0.00, 0.00, GREY, 0.0, 0.0),
    'glass': ((0.035, 0.018, 0.075), 0.07, 0.85, 0.00, GREY, 0.0, 0.0),
    'amber': ((0.075, 0.022, 0.012), 0.08, 0.80, 0.00, GREY, 0.0, 0.0),
    'mirror': ((0.78, 0.77, 0.74), 0.14, 1.00, 0.00, GREY, 0.0, 0.0),
    'led': ((0.85, 0.62, 0.10), 0.35, 0.00, 0.00, GREY, 0.0, 0.0),
    'white': ((0.55, 0.55, 0.52), 0.60, 0.00, 0.00, GREY, 0.0, 0.0),
    'red': ((0.55, 0.018, 0.010), 0.38, 0.00, 0.00, GREY, 0.0, 0.0),
    'brass': ((0.50, 0.33, 0.12), 0.32, 1.00, 0.00, GREY, 0.0, 0.0),
}


def make_material(name, edge):
    """A worn painted or anodised surface. `edge` = the variant for the bevel faces: there the bare metal shows."""
    base, rough, metal, wear, wcol, wmetal, grain = MATS[name]
    m = bpy.data.materials.new(name + ('_edge' if edge else ''))
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    bsdf = next(n for n in N if n.type == 'BSDF_PRINCIPLED')

    def math_(op, a, b=None, c=None):
        n = N.new('ShaderNodeMath')
        n.operation = op
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    def ramp(v, a, b):                              # smoothstep
        n = N.new('ShaderNodeMapRange')
        n.interpolation_type = 'SMOOTHSTEP'
        L.new(v, n.inputs['Value'])
        n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = a, b
        return n.outputs[0]

    def noise(scale, detail, stretch=None):
        n = N.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail
        co = tc
        if stretch:
            mp = N.new('ShaderNodeMapping')
            mp.inputs['Rotation'].default_value = stretch[1]
            mp.inputs['Scale'].default_value = stretch[0]
            L.new(tc, mp.inputs['Vector'])
            co = mp.outputs[0]
        L.new(co, n.inputs['Vector'])
        return next(o for o in n.outputs if o.type == 'VALUE')

    def mix(f, a, b):
        n = N.new('ShaderNodeMixRGB')
        L.new(f, n.inputs[0])
        for i, v in ((1, a), (2, b)):
            if isinstance(v, tuple):
                n.inputs[i].default_value = (*v, 1)
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    tc = N.new('ShaderNodeTexCoord').outputs['Object']
    n1, n2 = noise(140, 6), noise(1100, 4)
    geo = N.new('ShaderNodeNewGeometry')
    bev = N.new('ShaderNodeBevel')
    bev.samples = 8
    bev.inputs['Radius'].default_value = 0.0010
    dot = N.new('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    L.new(bev.outputs[0], dot.inputs[0])
    L.new(geo.outputs['True Normal'], dot.inputs[1])
    near = ramp(math_('SUBTRACT', 1.0, dot.outputs['Value']), 0.03, 0.22)
    e = math_('MAXIMUM', math_('MULTIPLY', near, 0.45), 0.72 if edge else 0.0)
    ao = N.new('ShaderNodeAmbientOcclusion')
    ao.samples = 8
    ao.only_local = True
    ao.inputs['Distance'].default_value = 0.004
    cav = math_('SUBTRACT', 1.0, ramp(ao.outputs['AO'], 0.25, 0.85))
    # wear: at the edges, broken up by the noise; long fine scratches on the flat faces; none in the corners
    v = math_('ADD', math_('MULTIPLY', e, 0.5),
              math_('ADD', math_('MULTIPLY', math_('SUBTRACT', n1, 0.5), 0.85),
                    math_('MULTIPLY', math_('SUBTRACT', n2, 0.5), 0.5)))
    scr = noise(1.0, 3, ((2600, 90, 2600), (0.5, 0.3, 0.6)))
    scr = math_('MULTIPLY', ramp(scr, 0.70, 0.76), math_('MULTIPLY', ramp(n1, 0.45, 0.6), 0.35))
    mask = math_('MAXIMUM', ramp(v, 0.37, 0.52), scr)
    mask = math_('MULTIPLY', math_('MULTIPLY', mask, wear), math_('SUBTRACT', 1.0, cav))
    col = mix(math_('MULTIPLY', ramp(n1, 0.3, 0.7), 0.35), base, tuple(c * 1.7 for c in base))
    dusty = 0.0 if name in ('glass', 'amber', 'mirror', 'led', 'dark') else 0.30
    col = mix(math_('MULTIPLY', cav, dusty), col, (0.060, 0.053, 0.043))
    L.new(mix(mask, col, wcol), bsdf.inputs['Base Color'])
    r = math_('ADD', rough, math_('ADD', math_('MULTIPLY', math_('SUBTRACT', n1, 0.5), 0.30 * bool(grain)),
                                  math_('MULTIPLY', cav, 0.6 * dusty)))
    L.new(math_('ADD', r, math_('MULTIPLY', mask, 0.36 - rough)), bsdf.inputs['Roughness'])
    L.new(math_('ADD', metal, math_('MULTIPLY', mask, wmetal - metal)), bsdf.inputs['Metallic'])
    soft = N.new('ShaderNodeBevel')
    soft.samples = 16
    soft.inputs['Radius'].default_value = 0.00045
    nor = soft.outputs[0]
    if grain:
        b = N.new('ShaderNodeBump')
        b.inputs['Strength'].default_value = 1.0
        b.inputs['Distance'].default_value = grain * 0.001
        big = noise(420 if name == 'hammer' else 1500, 2)
        L.new(big if name in ('hammer', 'grip', 'polymer', 'rubber') else n2, b.inputs['Height'])
        L.new(nor, b.inputs['Normal'])
        nor = b.outputs[0]
    L.new(nor, bsdf.inputs['Normal'])
    return m


_MAT = {}


def mat(name, edge=False):
    k = (name, edge)
    if k not in _MAT:
        _MAT[k] = make_material(name, edge)
        P['adopt_material'](_MAT[k])
    return _MAT[k]


# ----------------------------------------------------------------------------- modelling (mm)

OUT = []        # the objects of the part under construction


def solid(bm, m, b=0.0, seg=1, cuts=(), xf=None, keep=True, limit=32, inside=None, flat=False):
    """bmesh -> object with the material `m`: cut by `cuts`, then bevelled by `b` mm (the bevel faces get the worn
    variant of the material), then moved by `xf`."""
    if not flat:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('part')
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new('part', me))
    if m:
        me.materials.append(mat(m))
        me.materials.append(mat(m, True))
    if inside:
        me.materials.append(mat(inside))
    for c in cuts:
        md = ob.modifiers.new('cut', 'BOOLEAN')
        md.operation, md.solver, md.object = 'DIFFERENCE', 'MANIFOLD', c
    if b:
        md = ob.modifiers.new('bevel', 'BEVEL')
        md.width, md.segments, md.limit_method = b, seg, 'ANGLE'
        md.angle_limit = math.radians(limit)
        md.material = 1
        md.use_clamp_overlap = True
    if cuts or b:
        dg = bpy.context.evaluated_depsgraph_get()
        me2 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), depsgraph=dg)
        ob.modifiers.clear()
        ob.data = me2
        for c in cuts:
            bpy.data.objects.remove(c, do_unlink=True)
    if xf is not None:
        ob.data.transform(xf)
    if keep:
        OUT.append(ob)
    return ob


def ext_bm(pts, axis, a0, a1):
    """A polygon extruded along `axis` from a0 to a1; pts: X (y, z), Y (x, z), Z (x, y)."""
    bm = bmesh.new()
    put = {'X': lambda p, a: (a, p[0], p[1]), 'Y': lambda p, a: (p[0], a, p[1]), 'Z': lambda p, a: (p[0], p[1], a)}[axis]
    r0, r1 = ([bm.verts.new(put(p, a)) for p in pts] for a in (a0, a1))
    n = len(pts)
    bm.faces.new(r0)
    bm.faces.new(r1)
    for i in range(n):
        bm.faces.new((r0[i], r0[(i + 1) % n], r1[(i + 1) % n], r1[i]))
    return bm


def ext(pts, axis, a0, a1, m, b=0.6, **kw):
    return solid(ext_bm(pts, axis, a0, a1), m, b, **kw)


def box(x, y, z, m, b=0.6, **kw):
    return ext([(x[0], y[0]), (x[1], y[0]), (x[1], y[1]), (x[0], y[1])], 'Z', z[0], z[1], m, b, **kw)


def cbox(x, y, z, xf=None):
    return box(x, y, z, None, 0, keep=False, xf=xf)


def cext(pts, axis, a0, a1, xf=None):
    return ext(pts, axis, a0, a1, None, 0, keep=False, xf=xf)


def lathe_bm(prof, axis='Y', c=(0, 0, 0), n=40, closed=False, hexr=None, black=()):
    """prof = [(a, r), ...] turned about `axis` through c; r = 0 closes an end; `hexr` = the index of the points with a
    hexagonal section (a socket); `black` = the segments of the profile that get the material slot 2."""
    bm = bmesh.new()
    rings = []
    for k, (a, r) in enumerate(prof):
        ring = []
        for i in range(1 if r == 0 else n):
            t = 2 * math.pi * (i + 0.5) / n
            q = r
            if hexr and k in hexr:
                s = (t + math.pi / 6) % (math.pi / 3) - math.pi / 6
                q = r * math.cos(math.pi / 6) / math.cos(s)
            u, v = q * math.cos(t), q * math.sin(t)
            p = {'X': (a, u, v), 'Y': (u, a, v), 'Z': (u, v, a)}[axis]
            ring.append(bm.verts.new((p[0] + c[0], p[1] + c[1], p[2] + c[2])))
        rings.append(ring)
    pairs = list(zip(range(len(prof)), range(1, len(prof))))
    if closed:
        pairs.append((len(prof) - 1, 0))
    for i, j in pairs:
        A, B = rings[i], rings[j]
        if len(A) == 1 and len(B) == 1:
            continue
        da, dr = abs(prof[i][0] - prof[j][0]), abs(prof[i][1] - prof[j][1])
        worn = 0.1 < min(da, dr) and math.hypot(da, dr) < 1.8          # a chamfer
        for q in range(n):
            w = (q + 1) % n
            f = ([A[0], B[q], B[w]] if len(A) == 1 else [A[q], A[w], B[0]] if len(B) == 1 else [A[q], A[w], B[w], B[q]])
            bm.faces.new(f).material_index = 2 if i in black else int(worn)
    return bm


def lathe(prof, m, axis='Y', c=(0, 0, 0), n=40, closed=False, hexr=None, black=(), **kw):
    return solid(lathe_bm(prof, axis, c, n, closed, hexr, black), m, inside='dark' if black else None, **kw)


def cview(w, h, r, cz, wy, y0, y1, n=4, top_only=False):
    """The cutter of a sight window: it widens with the distance from the eye (100 mm behind the glass at wy), so the
    frame hides nothing of the glass."""
    bm = bmesh.new()
    rings = []
    for y in (y0, wy, y1):
        k = max(1.0, (y - wy + 100) / 100)
        rings.append([bm.verts.new((x * k, y, cz + z * k)) for x, z in rrect(0, 0, w, h, r, n, top_only)])
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    q = len(rings[0])
    for A, B in zip(rings, rings[1:]):
        for i in range(q):
            bm.faces.new((A[i], A[(i + 1) % q], B[(i + 1) % q], B[i]))
    return solid(bm, None, keep=False)


def ccyl(axis, c, r, a0, a1, n=24):
    return lathe([(a0, 0), (a0, r), (a1, r), (a1, 0)], None, axis, c, n, keep=False)


def cyl(axis, c, r, a0, a1, m, ch=0.6, n=32):
    """A cylinder with chamfered ends."""
    s = 1 if a1 > a0 else -1
    return lathe([(a0, 0), (a0, r - ch), (a0 + s * ch, r), (a1 - s * ch, r), (a1, r - ch), (a1, 0)], m, axis, c, n)


def screw(axis, c, r, h, m='steel', n=12):
    """A socket head screw: `c` = the centre of its seat, the head stands `h` (signed) along the axis."""
    s = 1 if h > 0 else -1
    ch = 0.18 * r
    return lathe([(-s * 0.6, r), (h - s * ch, r), (h, r - ch), (h, 0.55 * r), (h - s * min(1.4, abs(h)), 0.55 * r),
                  (h - s * min(1.4, abs(h)), 0)], m, axis, c, n, hexr=(3, 4))


def coin(axis, c, r, h, m='anod2', w=1.2, n=16, seat=0.8):
    """A cap with a coin slot."""
    s = 1 if h > 0 else -1
    lo, hi = sorted((h - s * 1.3, h + s))
    cut = {'X': cbox((c[0] + lo, c[0] + hi), (c[1] - w / 2, c[1] + w / 2), (c[2] - r - 1, c[2] + r + 1)),
           'Y': cbox((c[0] - r - 1, c[0] + r + 1), (c[1] + lo, c[1] + hi), (c[2] - w / 2, c[2] + w / 2)),
           'Z': cbox((c[0] - r - 1, c[0] + r + 1), (c[1] - w / 2, c[1] + w / 2), (c[2] + lo, c[2] + hi))}[axis]
    return lathe([(-s * seat, 0), (-s * seat, r), (h - s * 0.7, r), (h, r - 0.7), (h, 0)], m, axis, c, n, cuts=[cut])


def gear(axis, c, r, a0, a1, m, teeth=24, depth=0.8, ch=0.7, bore=None):
    """A knurled ring or knob: longitudinal ribs with chamfered ends; `bore` = the radius of its hole."""
    bm = bmesh.new()
    s = 1 if a1 > a0 else -1
    prof = [(a0, -ch), (a0 + s * ch, 0), (a1 - s * ch, 0), (a1, -ch)]
    rings = []
    for a, dr in prof:
        ring = []
        for i in range(teeth):
            for f, d in ((0.0, depth), (0.28, 0), (0.68, 0)):
                t = 2 * math.pi * (i + f) / teeth
                q = min(r - d, r + dr)
                u, v = q * math.cos(t), q * math.sin(t)
                p = {'X': (a, u, v), 'Y': (u, a, v), 'Z': (u, v, a)}[axis]
                ring.append(bm.verts.new((p[0] + c[0], p[1] + c[1], p[2] + c[2])))
        rings.append(ring)
    n = teeth * 3
    for A, B in zip(rings, rings[1:]):
        for q in range(n):
            bm.faces.new((A[q], A[(q + 1) % n], B[(q + 1) % n], B[q]))
    for ring, a in ((rings[0], a0), (rings[-1], a1)):
        if not bore:
            bm.faces.new(ring)
            continue
        hole = []
        for i in range(n):
            t = 2 * math.pi * i / n
            u, v = bore * math.cos(t), bore * math.sin(t)
            p = {'X': (a, u, v), 'Y': (u, a, v), 'Z': (u, v, a)}[axis]
            hole.append(bm.verts.new((p[0] + c[0], p[1] + c[1], p[2] + c[2])))
        for q in range(n):
            bm.faces.new((ring[q], ring[(q + 1) % n], hole[(q + 1) % n], hole[q]))
    return solid(bm, m)


def loft(secs, m, n=32, b=0.0, **kw):
    """secs = [(z, cx, cy, rx, ry, p), ...]: superellipse sections (p = 2 ellipse, larger = more square)."""
    bm = bmesh.new()
    rings = []
    for z, cx, cy, rx, ry, p in secs:
        ring = []
        for i in range(n):
            t = 2 * math.pi * (i + 0.5) / n
            co, si = math.cos(t), math.sin(t)
            ring.append(bm.verts.new((cx + rx * math.copysign(abs(co) ** (2 / p), co), cy + ry * math.copysign(abs(si) ** (2 / p), si), z)))
        rings.append(ring)
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    for A, B in zip(rings, rings[1:]):
        for q in range(n):
            bm.faces.new((A[q], A[(q + 1) % n], B[(q + 1) % n], B[q]))
    return solid(bm, m, b, **kw)


def rrect(cx, cz, w, h, r, n=4, top_only=False):
    """A rounded rectangle; `top_only` rounds the two upper corners only."""
    pts = []
    for sx, sz, a0 in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
        if top_only and sz < 0:
            pts.append((cx + sx * w / 2, cz + sz * h / 2))
            continue
        for i in range(n + 1):
            t = math.radians(a0 + 90 * i / n)
            pts.append((cx + sx * (w / 2 - r) + r * math.cos(t), cz + sz * (h / 2 - r) + r * math.sin(t)))
    return pts


def turn(axis, deg, at=(0, 0, 0)):
    at = Vector(at)
    return Matrix.Translation(at) @ Matrix.Rotation(math.radians(deg), 4, axis) @ Matrix.Translation(-at)


def ticks(axis, c, r, a0, a1, count, m='white', w=0.5, long_=0, start=0, step=None):
    """Painted marks on a drum of radius r, along the axis from a0 to a1 (every `long_`-th is longer)."""
    step = step or 360 / count
    for i in range(count):
        a = a1 if not long_ or i % long_ == 0 else a0 + (a1 - a0) * 0.55
        xf = Matrix.Translation(Vector(c)) @ Matrix.Rotation(math.radians(start + i * step), 4, axis)
        q = r + 0.06
        bm = bmesh.new()
        bm.faces.new([bm.verts.new((u, w * k, q) if axis == 'X' else (q, u, w * k) if axis == 'Y' else (q, w * k, u))
                      for u, k in ((a0, -0.5), (a, -0.5), (a, 0.5), (a0, 0.5))])
        bm.normal_update()
        if bm.faces[:][0].normal[2 if axis == 'X' else 0] < 0:
            bm.faces[:][0].normal_flip()
        solid(bm, m, xf=xf, flat=True)


def finish(name, role):
    """Joins the collected objects into the mesh <name> in metres."""
    obs = OUT[:]
    OUT.clear()
    select_only(obs, obs[0])
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = name
    me = ob.data
    used = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get('material_index', used)
    empty = [i for i in np.unique(used) if i >= len(me.materials) or me.materials[i] is None]
    if empty:
        raise SystemExit(f'{name}: faces without a material, slots {empty}')
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(0.8), verts=bm.verts, edges=bm.edges, delimit={'MATERIAL'})
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bmesh.ops.dissolve_degenerate(bm, dist=2e-3, edges=bm.edges)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(me)
    bm.free()
    drop_hidden(ob)
    me.transform(Matrix.Scale(0.001, 4))
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(50))
    md = ob.modifiers.new('wn', 'WEIGHTED_NORMAL')
    md.keep_sharp, md.weight = True, 60
    dg = bpy.context.evaluated_depsgraph_get()
    me2 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), depsgraph=dg)
    ob.modifiers.clear()
    ob.data = me2
    me2.name = name
    ob['role'] = role
    return ob


def drop_hidden(ob):
    """Deletes the triangles that no ray leaves (the insides of overlapping solids): `ob` in mm."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    tree = BVHTree.FromBMesh(bm)
    g = math.pi * (3 - math.sqrt(5))
    dirs = []
    for i in range(48):
        z = 1 - 2 * (i + 0.5) / 48
        q = math.sqrt(1 - z * z)
        dirs.append(Vector((q * math.cos(g * i), q * math.sin(g * i), z)))
    dead = []
    for f in bm.faces:
        cos = [v.co for v in f.verts]
        c = f.calc_center_median()
        pts = [c] + [p.lerp(c, 0.06) for p in cos] + [((p + cos[i - 1]) / 2).lerp(c, 0.1) for i, p in enumerate(cos)]
        up = [d for d in dirs if d.dot(f.normal) > 0.05]
        up.sort(key=lambda d: -d.dot(f.normal))
        if not any(tree.ray_cast(p + f.normal * 0.02, d)[0] is None for p in pts for d in up):
            dead.append(f)
    bmesh.ops.delete(bm, geom=dead, context='FACES')
    bm.to_mesh(me)
    bm.free()
    return len(dead)


# ----------------------------------------------------------------------------- the modules

def foot(x, y0, y1, z1, m='anod', cuts=()):
    """The foot of a sight on its base (z = BASE) with two cross bolts."""
    ext([(-x, BASE), (x, BASE), (x, z1 - 2), (x - 2, z1), (-x + 2, z1), (-x, z1 - 2)], 'Y', y0, y1, m, 0.6, cuts=list(cuts))
    for y in (y0 + 8, y1 - 8):
        screw('X', (x, y, BASE + 4.5), 2.6, 1.6)
        lathe([(0.5, 0), (0.5, 3.4), (-1.6, 3.4), (-2.2, 2.8), (-2.2, 0)], 'steel', 'X', (-x, y, BASE + 4.5), 6)


def a_kobra():
    ax, wy = 38, 32
    # the long housing with the emitter at its rear
    ext([(-16, 13.5), (-14.5, BASE), (14.5, BASE), (16, 13.5), (16, 21.2), (12.5, 25.0), (-12.5, 25.0), (-16, 21.2)], 'Y', -55, 49,
        'enamel', 0.7, cuts=[
            cbox((-20, -15.2), (-18, 44), (15.5, 19.8)), cbox((15.2, 20), (2, 44), (15.5, 19.8)),
            cbox((-7.5, 7.5), (-36, 12), (24.0, 30))])
    for i in range(5):                                      # ribs of the deck between the emitter and the hood
        box((-7, 7), (-14 + i * 5, -11.8 + i * 5), (23.6, 24.8), 'enamel', 0.3)
    ext([(-46, 25), (-46, 27.2), (-40, 28.6), (-31, 28.6), (-29, 25)], 'X', -9, 9, 'enamel', 0.5, cuts=[cbox((-3, 3), (-32.5, -20), (26, 28))])
    box((-2.8, 2.8), (-33, -32.3), (26, 28), 'amber', 0)
    # the hood round the window: longer at the top, open to the front
    ext([(12, 24), (18, 53), (49, 53), (49, 47), (46, 24)], 'X', -14.6, 14.6, 'enamel', 0.9, seg=2, cuts=[
        cview(22.6, 22.6, 0.8, ax, wy, 0, 70), cext([(4, 57), (24, 57), (13.5, 34), (4, 34)], 'X', -20, -10.5),
        cext([(4, 57), (24, 57), (13.5, 34), (4, 34)], 'X', 10.5, 20)])
    for y in (30.2, 33.8):                                   # the retaining frame of the glass
        ext(rrect(0, ax, 23.4, 23.4, 1), 'Y', y - 0.6, y + 0.6, 'dark', 0, cuts=[cext(rrect(0, ax, 22.0, 22.0, 0.6), 'Y', y - 3, y + 3)])
    for x, s in ((14.6, 1), (-14.6, -1)):
        for y, z in ((26, 30), (42, 30), (42, 48), (28, 48)):
            screw('X', (x, y, z), 1.7, 0.8 * s)
    # zero adjustment, brightness knob, battery cap, the keys on the rear deck
    coin('Z', (0, 41, 53), 4.4, 1.8, 'steel')
    coin('X', (14.6, 36, 39), 4.4, 2.0, 'steel')
    cyl('X', (0, -20, 19), 8.6, 14, 17.6, 'enamel')
    gear('X', (0, -20, 19), 7.6, 17, 24.5, 'polymer', 18, 0.9)
    cyl('X', (0, -20, 19), 5.4, 24, 25.0, 'enamel', 0.4)
    box((24.6, 25.15), (-20.5, -19.5), (20, 24), 'white', 0)
    cyl('X', (0, -38, 18.8), 6.6, -15, -18, 'enamel')
    gear('X', (0, -38, 18.8), 6.0, -17.5, -23, 'enamel', 14, 0.9)
    coin('X', (-22.6, -38, 18.8), 4.0, -1.0, 'enamel')
    for x in (-5, 5):
        box((x - 3.4, x + 3.4), (-53.6, -47.6), (25, 26.6), 'rubber', 0.6, seg=2)
    for x in (-11.5, 11.5):
        for y in (-51, 8):
            screw('Z', (x, y, 24.8), 1.7, 0.7)
    lathe([(-55.6, 0), (-55.6, 2.6), (-54.9, 3.2), (-54, 3.2), (-54, 0)], 'steel', 'Y', (9, 0, 18.5), 18)
    box((-9, 2), (-55.2, -54), (15.6, 21), 'anod2', 0.2)                 # rating plate
    for i, w in enumerate((8.6, 6.2, 7.4)):
        box((-8.2, -8.2 + w), (-55.26, -55), (19.4 - i * 1.4, 19.9 - i * 1.4), 'white', 0)
    return dict(window=((0, wy, ax), 22, 22))


def a_okp7():
    ax, wy = 35, 22
    ext([(-15.5, 13.5), (-14, BASE), (14, BASE), (15.5, 13.5), (15.5, 19), (13, 21.4), (-13, 21.4), (-15.5, 19)], 'Y', -28, 34,
        'anod', 0.7, seg=2, cuts=[cbox((-6.5, 6.5), (-15, 12), (20, 26)), cbox((-18, -14.6), (-8, 24), (14.5, 17.5)),
                                  cbox((14.6, 18), (-8, 24), (14.5, 17.5))])
    # the open frame: a thin arc round the glass with side ribs down to the body
    ext(rrect(0, 33.9, 33.0, 30.6, 7.2, 6, True), 'Y', wy - 4.2, wy + 4.2, 'anod', 0.7, seg=2,
        cuts=[cview(28.4, 24.4, 4.4, ax, wy, 0, 50, 5, True)])
    for s in (-1, 1):
        ext([(-13, 20), (17.8, 20), (17.8, 41), (12.5, 36)], 'X', s * 14.3, s * 16.4, 'anod', 0.6,
            cuts=[cext([(0, 23.6), (12.8, 23.6), (12.8, 32.6)], 'X', s * 10, s * 20)])
        for z in (26, 42):
            screw('X', (s * 16.4, wy, z), 1.6, 0.6 * s)
    ext(rrect(0, ax, 28.8, 24.8, 4.6, 5, True), 'Y', wy - 0.5, wy + 0.5, 'dark', 0, cuts=[cext(rrect(0, ax, 27.8, 23.8, 4.0, 5, True), 'Y', 0, 50)])
    # the emitter arm
    ext([(-30, 20), (-30, 23.5), (-26, 25), (-19, 25), (-17, 20)], 'X', -6, 6, 'anod', 0.5, cuts=[cbox((-2.4, 2.4), (-20.5, -10), (22, 24.3))])
    box((-2.2, 2.2), (-21, -20.3), (22, 24.3), 'amber', 0)
    # battery tube across the rear, with its cap; switch
    lathe([(-20, 0), (-20, 6.4), (-19, 7.2), (17, 7.2), (17, 0)], 'anod', 'X', (0, -29, 18.4), 32)
    gear('X', (0, -29, 18.4), 7.6, 17, 24, 'anod2', 20, 0.8)
    coin('X', (23.6, -29, 18.4), 5.2, 1.0, 'anod2')
    cyl('X', (0, -29, 18.4), 5.0, -19.5, -21.6, 'rubber', 0.9)
    lathe([(-20.4, 5.2), (-20.4, 6.0), (-19.4, 6.0), (-19.4, 5.2)], 'bare', 'X', (0, -29, 18.4), 24, closed=True)
    coin('Z', (0, 30, 21.1), 3.0, 0.5, 'steel')
    coin('X', (15.5, 29, 16.6), 3.0, 1.4, 'steel')
    for x in (-10.5, 10.5):
        for y in (-12, 8):
            screw('Z', (x, y, 21.2), 1.8, 0.7)
    ticks('Z', (0, 30, 21.36), 5.0, 0, 0.1, 8, w=0.5)
    return dict(window=((0, wy, ax), 28, 24))


def a_holo():
    ax, wy = 40, 20
    # the electronics: the low body, the battery box across the front
    ext([(-22, 14), (-20, BASE), (20, BASE), (22, 14), (22, 22), (18.5, 26.0), (-18.5, 26.0), (-22, 22)], 'Y', -47, 32, 'anod', 0.9, seg=2,
        cuts=[cbox((-9, 9), (-34, -8), (25.2, 30)), cbox((-25, -21), (-30, 6), (15.5, 19.5)), cbox((21, 25), (-30, 6), (15.5, 19.5)),
              cbox((-14.5, 14.5), (-50, -46.2), (14.2, 23.8))])
    ext([(31, 13), (31, 22.2), (33, 23.6), (44, 23.6), (48, 20), (48, 14.5), (45.5, BASE), (32, BASE)], 'X', -21, 21, 'polymer', 0.9, seg=2)
    for x in (-15, -9, -3, 3, 9, 15):
        box((x - 1.1, x + 1.1), (45, 48.5), (14.5, 21), 'polymer', 0.4)
    coin('X', (21, 39.5, 18.4), 4.8, 2.2, 'anod2')
    lathe([(-20.5, 0), (-20.5, 4.6), (-23.2, 4.6), (-23.2, 0)], 'anod2', 'X', (0, 39.5, 18.4), 6)
    # the rubber keys on the rear face
    box((-14.2, 14.2), (-46.6, -45.8), (14.4, 23.6), 'rubber', 0)
    for x in (-9.2, 0, 9.2):
        box((x - 3.7, x + 3.7), (-48.2, -46.2), (15.4, 22.6), 'rubber', 0.8, seg=2)
    for x, s in ((-9.2, 1), (9.2, -1)):
        ext([(x - 1.8, 19 - 1.3 * s), (x + 1.8, 19 - 1.3 * s), (x, 19 + 1.7 * s)], 'Y', -48.26, -48, 'white', 0)
    # the inner frame of the glass, then the metal hood over it
    ext(rrect(0, 41, 37, 34, 2.5), 'Y', wy - 14, wy + 8, 'polymer', 0.7, cuts=[cview(32.6, 25.6, 1.4, ax, wy, -10, 60)])
    ext(rrect(0, ax, 33.6, 26.6, 1.8), 'Y', wy - 0.6, wy + 0.6, 'dark', 0, cuts=[cext(rrect(0, ax, 31.8, 24.8, 1.0), 'Y', 0, 50)])
    ext([(-12, 14), (-12, 33), (3, 60), (31, 60), (31, 50), (26, 26), (26, 14)], 'X', -22.5, 22.5, 'anod2', 1.0, seg=2, cuts=[
        cext([(-19.8, 0), (19.8, 0), (19.8, 54.5), (16.6, 57.6), (-16.6, 57.6), (-19.8, 54.5)], 'Y', -30, 60),
        cext([(4, 33), (20, 33), (21.5, 49), (12.5, 49)], 'X', -30, 30),
        cbox((-11, 11), (12, 22), (55, 65))])
    for s in (-1, 1):
        for y, z in ((-6, 19), (20, 19), (-2, 31)):
            screw('X', (s * 22.5, y, z), 2.3, 1.0 * s)
    coin('X', (22.0, -36, 18.0), 3.2, 1.0, 'steel')
    coin('X', (22.0, -26, 18.0), 3.2, 1.0, 'steel')
    for x in (-13.5, 13.5):
        for y in (-40, -18):
            screw('Z', (x, y, 25.8), 1.9, 0.8)
    for i in range(4):
        box((-8.6, 8.6), (-31 + i * 6, -28 + i * 6), (25.0, 26.2), 'anod', 0.35)
    return dict(window=((0, wy, ax), 32, 25))


def a_rmr():
    ax, wy = 14, 14
    # one milled block: the deck, the hood with its two "ears"
    prof = [(-14, 0), (14, 0), (14, 20.5), (11.4, 25), (6.5, 25), (3.6, 23.7), (-3.6, 23.7), (-6.5, 25), (-11.4, 25), (-14, 20.5)]
    ext(prof, 'Y', -22.5, 22.5, 'anod', 0.6, seg=2, cuts=[
        cext([(-30, 5.9), (0.5, 5.9), (3, 8), (8.6, 24.0), (8.6, 40), (-30, 40)], 'X', -30, 30),
        cext([(19.2, 40), (19.2, 16), (22.0, 5.5), (30, 5.5), (30, 40)], 'X', -30, 30),
        cview(20.3, 15.3, 1.6, ax, wy, 0, 40),
        cbox((-4.5, 4.5), (-21, -3), (4.6, 10)), cbox((-1.6, 1.6), (-30, -19), (4.2, 10))])
    ext(rrect(0, ax, 21.4, 16.4, 2), 'Y', wy - 0.5, wy + 0.5, 'dark', 0, cuts=[cext(rrect(0, ax, 19.8, 14.8, 1.4), 'Y', 0, 40)])
    # emitter and its flex cover in the deck
    ext([(-15, 4), (-15, 5.6), (-12, 6.6), (-8.5, 6.6), (-7.5, 4)], 'X', -3.4, 3.4, 'polymer', 0.4)
    box((-1.3, 1.3), (-7.9, -7.3), (4.9, 6.1), 'amber', 0)
    for s in (-1, 1):                                        # the keys in the sides, the screws, the adjusters
        lathe([(13, 0), (13, 4.0), (14.2, 4.0), (14.2, 3.4), (15.0, 2.8), (15.0, 0)] if s > 0 else
              [(-13, 0), (-13, 4.0), (-14.2, 4.0), (-14.2, 3.4), (-15.0, 2.8), (-15.0, 0)], 'rubber', 'X', (0, 5, 9.6), 24)
        lathe([(13, 0), (13, 4.7), (14.35, 4.7), (14.35, 4.0), (13.2, 4.0)] if s > 0 else
              [(-13, 0), (-13, 4.7), (-14.35, 4.7), (-14.35, 4.0), (-13.2, 4.0)], 'anod2', 'X', (0, 5, 9.6), 24)
        screw('Z', (s * 9.4, -8, 5.8), 3.0, 0.9)
        for i in range(5):
            box((s * 13.4, s * 14.35), (-20.6 + i * 2.6, -19.2 + i * 2.6), (1.2, 5.0), 'anod', 0.2)
    coin('X', (14, 17, 16), 2.4, 0.6, 'steel', 0.8, 20)
    coin('Z', (0, 13.5, 23.5), 2.2, 0.6, 'steel', 0.8, 20)
    box((-14.06, -13.5), (-2.4, 0.4), (2.0, 2.6), 'white', 0)
    box((13.5, 14.06), (-2.4, 0.4), (2.0, 2.6), 'white', 0)
    return dict(window=((0, wy, ax), 20, 15))


def a_acog():
    ax, ly, r = 38, -68, 11
    c = (0, 0, ax)
    # eyepiece, body tube, objective: one casting; both ends hollow
    lathe([(ly + 2.5, 0), (ly + 2.5, r + 0.7), (-75, r + 1.9), (-75, 14.8), (-74.2, 15.6), (-69.5, 15.6), (-69.5, 14.9), (-68, 14.9),
           (-68, 15.6), (-50, 15.6), (-47, 15.0), (-34, 13.0), (-20, 13.0), (20, 13.0), (30, 13.4), (40, 16.6), (43, 17.4), (63, 17.4),
           (63, 16.7), (65, 16.7), (65, 17.4), (74.2, 17.4), (75, 16.6), (75, 14.8), (66, 14.4), (66, 0)], 'anod', 'Y', c, 38, black=(0, 1, 23, 24))
    lathe([(ly + 1.2, 0), (ly + 1.2, r + 0.5), (ly + 2.7, r + 0.5), (ly + 2.7, 0)], 'glass', 'Y', c, 32)
    lathe([(66.4, 0), (66.4, 5), (66.1, 10), (65.6, 14.3), (65, 14.3), (65, 0)][::-1], 'glass', 'Y', c, 36)
    lathe([(-75.8, r + 2.3), (-75.8, 14.0), (-74.4, 15.0), (-73.4, 15.0), (-73.4, r + 2.3)], 'rubber', 'Y', c, 36, closed=True)
    # the prism housing in the middle with flat sides
    ext([(-10, 24.5), (10, 24.5), (15.2, 30), (15.2, 45), (10, 51.6), (-10, 51.6), (-15.2, 45), (-15.2, 30)], 'Y', -31, 24, 'anod', 1.4, seg=3,
        cuts=[cbox((-18, -14.6), (-24, 17), (33, 42.5)), cbox((-3.4, 3.4), (1, 30), (50.4, 60))])
    ext([(-26, 33.6), (15, 33.6), (15, 41.8), (-26, 41.8)][::-1], 'X', -14.9, -14.3, 'anod2', 0)
    for y, z in ((-21, 36), (-21, 39.5)):
        box((-15.0, -14.6), (y, y + 26), (z - 0.4, z + 0.4), 'white', 0)
    # the light collector: the red fibre in its channel to the objective
    lathe([(2, 0), (2, 1.9), (2.6, 2.4), (40, 2.4), (40.6, 1.9), (40.6, 0)], 'red', 'Y', (0, 0, 52.2), 14)
    for y in (1.5, 21.5, 38.6):
        ext(rrect(0, 52.0, 8.4, 7.2, 2.6, 4, True), 'Y', y, y + 3, 'anod', 0.4)
    ext([(18, 47), (18, 51.2), (42, 53.6), (42, 47)], 'X', -3.6, 3.6, 'anod', 0.5)
    # adjusters under caps, on their bosses
    for ax_, cc in (('Z', (0, -14, 51)), ('X', (14.6, -10, ax))):
        h = 4 if ax_ == 'Z' else 3
        lathe([(-2, 0), (-2, 8.6), (h - 1.4, 8.6), (h - 0.6, 7.8), (h - 0.6, 0)], 'anod', ax_, cc, 32)
        i = 2 if ax_ == 'Z' else 0
        gear(ax_, cc, 7.4, h - 1, h + 5.6, 'anod2', 18, 0.7)
        q = list(cc)
        q[i] += h + 5.2
        coin(ax_, tuple(q), 5.6, 1.2, 'anod2', 1.4)
    foot(9.5, -29, 23, 27, cuts=[cbox((-20, 20), (-9, 3), (15.5, 21.5))])
    for s in (-1, 1):
        for y in (-27, 20):
            screw('X', (s * 15.0, y, 46 if s > 0 else 47), 1.7, 0.7 * s)
    return dict(lens=((0, ly, ax), r), relief=40)


def a_pso1():
    ax, ly, r = 42, -92, 14
    c = (0, 0, ax)
    lathe([(ly + 2.5, 0), (ly + 2.5, r + 0.8), (-97, r + 1.4), (-97, 19.0), (-96, 19.8), (-78, 19.8), (-76.4, 19.0), (-74.8, 19.8),
           (-62, 19.8), (-60, 19.2), (-46, 14.4), (-44, 14.0), (52, 14.0), (56, 14.6), (76, 17.6), (78, 18.2), (112, 18.2), (113, 17.5),
           (114, 18.2), (134, 18.2), (135, 17.4), (135, 15.8), (100, 15.2), (100, 0)], 'enamel', 'Y', c, 32, black=(0, 1, 21, 22))
    lathe([(ly + 1.2, 0), (ly + 1.2, r + 0.6), (ly + 2.7, r + 0.6), (ly + 2.7, 0)], 'glass', 'Y', c, 32)
    lathe([(99, 0), (99, 15.1), (100.4, 15.1), (101.4, 8), (101.7, 0)], 'glass', 'Y', c, 32)
    lathe([(134, 15.6), (134, 17.8), (149.3, 18.6), (150, 18.0), (150, 16.0)], 'enamel', 'Y', c, 32, closed=True, black=(4,))   # sun hood
    # the rubber eyecup: bellows that widen to the eye; hollow
    lathe([(-86, 19.6), (-86, 21.4), (-97, 21.6), (-99.5, 20.3), (-104.5, 22.4), (-108, 20.6), (-112.5, 22.8),
           (-116, 21.3), (-124, 24.0), (-130, 25.2), (-131.2, 24.6), (-131.2, 23.2), (-125, 21.8), (-116, 18.6),
           (-97, 17.0), (-97, 19.6)], 'rubber', 'Y', c, 34, closed=True)
    # the turret block
    ext([(-12, 25.5), (12, 25.5), (17, 32), (17, 50), (12, 56.4), (-12, 56.4), (-17, 50), (-17, 32)], 'Y', -30, 26, 'enamel', 1.8)
    for y in (-33.5, 27):
        lathe([(y, 13.8), (y + 0.8, 16.8), (y + 5.7, 16.8), (y + 6.5, 13.8)], 'enamel', 'Y', c, 32, closed=True)
    for ax_, cc in (('Z', (0, -3, 56)), ('X', (16.6, -3, ax))):       # elevation and windage drums with their scales
        i = 2 if ax_ == 'Z' else 0

        def at(d):
            q = list(cc)
            q[i] += d
            return tuple(q)
        lathe([(-1, 0), (-1, 14.0), (2.2, 14.0), (3, 13.2), (3, 0)], 'enamel', ax_, cc, 24)
        lathe([(2.5, 0), (2.5, 12.4), (8.6, 12.4), (9.2, 11.8), (9.2, 0)], 'enamel', ax_, cc, 24)
        ticks(ax_, at(3.4), 12.4, 0, 3.4, 18, w=0.42, long_=5)
        gear(ax_, at(0), 12.9, 9.0, 14.6, 'enamel', 16, 0.9)
        lathe([(14, 0), (14, 9.6), (15.8, 9.0), (15.8, 0)], 'enamel', ax_, cc, 24)
        coin(ax_, at(15.4), 3.2, 1.0, 'bare')
        for k in range(3):
            t = math.radians(90 + k * 120)
            q = list(at(15.6))
            j, l = (0, 1) if ax_ == 'Z' else (1, 2)
            q[j] += 6.6 * math.cos(t)
            q[l] += 6.6 * math.sin(t)
            lathe([(-0.5, 1.3), (0.5, 1.3), (0.5, 0)], 'bare', ax_, tuple(q), 9)
    # the lamp of the reticle: battery cap forward, toggle switch, cable box on the left
    ext([(-26, 30), (-17, 27), (-14, 30), (-14, 45), (-26, 43)], 'Y', -24, 14, 'enamel', 1.0)
    cyl('Y', (-19.5, 0, 36), 7.4, 13, 24, 'enamel', n=24)
    gear('Y', (-19.5, 0, 36), 7.9, 23, 36, 'enamel', 12, 0.9)
    coin('Y', (-19.5, 35.6, 36), 5.4, 1.0, 'enamel')
    cyl('X', (0, -13, 37), 4.4, -25.5, -28, 'bare', 0.5, 16)
    lathe([(-27.5, 0), (-27.5, 1.5), (-35, 2.1), (-36.4, 1.4), (-36.4, 0)], 'bare', 'X', (0, -13, 37), 10, xf=turn('Y', 14, (-27, -13, 37)))
    for y in (-20, 2, 10):
        screw('X', (-25.8, y, 33), 1.6, -0.8)
    lathe([(-4, 0), (-4, 5.2), (3, 5.2), (3.6, 4.6), (3.6, 0)], 'enamel', 'Z', (-10.5, -52, 57), 24, xf=turn('Y', -32, (0, 0, ax)))   # filter lever
    # the foot on the base
    ext([(-11, BASE), (11, BASE), (11, 18), (13.5, 30), (-13.5, 30), (-11, 18)], 'Y', -30, 26, 'enamel', 0.9,
        cuts=[ccyl('X', (0, -2, 20.5), 5, -30, 30, 14)])
    for y in (-21, 17):
        screw('X', (11, y, BASE + 4), 2.8, 1.6)
        lathe([(0.5, 0), (0.5, 3.6), (-1.8, 3.6), (-2.4, 3.0), (-2.4, 0)], 'steel', 'X', (-11, y, BASE + 4), 6)
    box((-7, 7), (-61.5, -49), (59.4, 62.4), 'enamel', 0.5)
    return dict(lens=((0, ly, ax), r), relief=68)


def a_nspu():
    ax, ly, r = 55, -70, 16
    c = (0, 0, ax)
    lathe([(ly + 2.5, 0), (ly + 2.5, r + 0.8), (-76, r + 1.6), (-76, 21.6), (-75, 22.4), (-56, 22.4), (-54, 23.4), (-46.5, 27.8),
           (30, 27.8), (32, 28.6), (36, 30), (93.5, 30), (95, 28.4), (95, 26.6), (70, 25.4), (70, 0)], 'hammer', 'Y', c, 40, black=(0, 1, 13, 14))
    lathe([(ly + 1.2, 0), (ly + 1.2, r + 0.6), (ly + 2.7, r + 0.6), (ly + 2.7, 0)], 'glass', 'Y', c, 36)
    lathe([(69, 0), (69, 25.3), (70.6, 25.3), (73.6, 15), (74.8, 0)], 'glass', 'Y', c, 38)
    # soft eyecup, focus ring of the eyepiece, focus ring of the objective
    lathe([(-73, 21.8), (-73, 23.6), (-80, 24.0), (-82, 22.8), (-84.5, 22.8), (-87, 25.0), (-94, 28.0), (-95.2, 27.4), (-95.2, 25.8), (-88, 22.4),
           (-81, 19.4), (-76.5, 18.4), (-76.5, 21.8)], 'rubber', 'Y', c, 32, closed=True)
    gear('Y', c, 24.6, -69, -58, 'enamel', 18, 1.2, 0.8, bore=21)
    gear('Y', c, 31.4, 44, 58, 'enamel', 24, 1.2, 0.9, bore=28)
    ticks('Y', c, 30.0, 61, 65, 9, w=0.7, long_=4, start=-140, step=10)
    lathe([(83, 29), (83.6, 31.8), (90.4, 31.8), (91, 29)], 'enamel', 'Y', c, 36, closed=True)
    # the bands that hold the tube on the bracket
    for y in (-34, 16):
        lathe([(y, 27), (y + 0.7, 29.6), (y + 8.3, 29.6), (y + 9, 27)], 'enamel', 'Y', c, 32, closed=True)
        for s in (-1, 1):
            box((s * 21, s * 31.5), (y + 0.4, y + 8.6), (39.5, 44.5), 'enamel', 0.8)
            screw('Z', (s * 27.8, y + 4.5, 44.4), 2.6, 1.8)
    ext([(-12, BASE), (12, BASE), (13, 20), (24, 41), (-24, 41), (-13, 20)], 'Y', -36, 27, 'enamel', 1.0, cuts=[
        ccyl('Y', c, 27.4, -60, 60, 36), cbox((-40, 40), (-20, 11), (16.5, 24))])
    for y in (-29, 20):
        screw('X', (12.2, y, BASE + 4), 2.8, 1.8)
        lathe([(0.5, 0), (0.5, 3.6), (-1.8, 3.6), (-2.4, 3.0), (-2.4, 0)], 'steel', 'X', (-12.2, y, BASE + 4), 6)
    # the power pack below left: battery tube with its cap, the switch on the right
    ext(rrect(-31, 49, 17, 26, 5, 4), 'Y', -30, 14, 'hammer', 1.0)
    cyl('Y', (-32, 0, 43), 8.6, 13, 20, 'hammer', n=20)
    gear('Y', (-32, 0, 43), 9.2, 19, 30, 'enamel', 13, 1.0)
    coin('Y', (-32, 29.6, 43), 6.0, 1.2, 'enamel', 1.6)
    lathe([(29, 0), (29, 1.2), (30, 1.2), (30, 0)], 'bare', 'Y', (-32, 0.4, 51.4), 12)
    cyl('X', (0, -8, ax), 9.6, 25, 30.5, 'hammer', n=22)
    gear('X', (0, -8, ax), 8.6, 30, 38.5, 'enamel', 13, 1.0)
    box((38.0, 39.4), (-9.4, -6.6), (48, 62), 'enamel', 0.6)
    box((39.0, 39.5), (-8.5, -7.5), (57, 61), 'white', 0)
    box((-39.62, -39), (-24, 2), (44, 55), 'bare', 0.2)                # rating plate
    for z in (46.5, 49.5, 52.5):
        box((-39.7, -39.4), (-21, -1 - (z - 46)), (z - 0.4, z + 0.4), 'dark', 0)
    for y in (-26, 8):
        for z in (40, 58):
            screw('X', (-39.4, y, z), 1.7, -0.8)
    coin('Z', (0, -14, 82), 6.0, 3.4, 'enamel', 1.4)
    coin('Z', (0, 4, 82), 6.0, 3.4, 'enamel', 1.4)
    box((-10, 10), (-24, 12), (79, 83), 'hammer', 1.0)
    return dict(lens=((0, ly, ax), r), relief=45)


def base_rail():
    """A low rail on the receiver with the clamp of the sight on it (z -3.5 .. 12)."""
    ext([(-9.4, -3.5), (9.4, -3.5), (9.4, 1.4), (10.6, 2.6), (10.6, 4.2), (7.9, 6.9), (-7.9, 6.9), (-10.6, 4.2), (-10.6, 2.6), (-9.4, 1.4)], 'Y',
        -45, 45, 'anod', 0.45, cuts=[cbox((-15, 15), (y, y + 5.2), (3.9, 10)) for y in (-42.6, -32.6, 27.4, 37.4)])
    ext([(-13.6, 0.9), (-10.9, 0.9), (-10.0, 2.4), (-11.0, 3.2), (-11.0, 4.6), (-8.4, 7.2), (8.4, 7.2), (11.0, 4.6), (11.0, 3.2), (10.0, 2.4),
         (10.9, 0.9), (13.6, 0.9), (13.6, 9.4), (11.4, BASE), (-11.4, BASE), (-13.6, 9.4)], 'Y', -26, 26, 'anod2', 0.6,
        cuts=[cbox((11.9, 20), (-7, 7), (0, 9)), cbox((-20, -11.9), (-9, 9), (0, 9))])
    # the jaw with its two nuts on the right, the locking lever on the left
    for y in (-17, 17):
        lathe([(0, 0), (0, 4.4), (2.8, 4.4), (3.4, 3.8), (3.4, 0)], 'steel', 'X', (13.4, y, 5), 6)
        lathe([(3, 0), (3, 2.2), (4.8, 2.0), (4.8, 0)], 'bare', 'X', (13.4, y, 5), 14)
        cyl('X', (0, y, 5), 4.2, -13.2, -15.4, 'steel', 0.5, 24)
    ext([(-20, 2.2), (-13, 1.2), (16, 2.6), (19.5, 4.0), (19.5, 6.4), (16, 7.4), (-13, 9.0), (-20, 8.0)], 'X', -15.2, -18.0, 'steel', 0.6, seg=2)
    screw('X', (-17.9, -17, 5), 2.4, -1.0, 'bare')
    for i in range(4):
        box((-18.5, -17.6), (4 + i * 3, 5.4 + i * 3), (3.6, 6.6), 'steel', 0)


def base_dovetail():
    """The side bracket of the Soviet sights: it clamps on the dovetail plate at the left side of the receiver, comes up and
    goes over the cover to the centre (z -45 .. 12)."""
    # the arm: from the clamp up the left side and over to the middle, with two windows
    ext([(-23.5, -30), (-17, -30), (-17, -2), (-13.5, 3.6), (12.5, 3.6), (13.5, 4.8), (13.5, 10.6), (12, BASE), (-15.5, BASE), (-20, 9.5), (-23.5, 3)],
        'Y', -30, 30, 'enamel', 0.9, seg=2, cuts=[
            cext(rrect(-15, -13, 16, 15, 4), 'X', -40, -10), cext(rrect(13, -13, 20, 15, 4), 'X', -40, -10),
            cbox((-5, 5), (-14, 14), (0, 20))])
    # the clamp body with its dovetail groove, the lever and the nut
    ext([(-28, -29), (-26, -27), (-17, -27), (-17, -31), (-19.5, -33), (-19.5, -40), (-17, -42), (-17, -45), (-26, -45), (-28, -43)], 'Y',
        -38, 38, 'enamel', 0.8, seg=2, cuts=[cbox((-32, -26.6), (-12, 10), (-41, -31))])
    ext([(-33, -39.4), (-29, -40), (22, -38.6), (31, -36.5), (31, -33.5), (22, -32.6), (-22, -32), (-29, -30), (-33, -31)], 'X', -28, -31, 'steel', 0.8,
        seg=2)
    lathe([(-26, 0), (-26, 6.4), (-28.4, 6.4), (-28.4, 0)], 'steel', 'X', (0, -20, -36), 28)
    lathe([(-30.6, 0), (-30.6, 5.6), (-33.6, 5.6), (-34.4, 4.8), (-34.4, 0)], 'steel', 'X', (0, -20, -36), 6)
    lathe([(-34, 0), (-34, 2.6), (-36.0, 2.3), (-36.0, 0)], 'bare', 'X', (0, -20, -36), 14)
    for i in range(5):
        box((-31.6, -30.6), (14 + i * 3, 15.5 + i * 3), (-37.0, -34.0), 'steel', 0.25)
    for y in (-32, 32):
        screw('X', (-27.8, y, -36), 2.6, -1.4)
        screw('Z', (8, y * 0.72, 11.8), 2.4, 0.3, 'bare')
    for y in (-26, 26):
        screw('X', (-23.4, y, -22), 2.2, -1.2)
    box((-23.56, -23), (-8, -3), (3, 3.6), 'white', 0)


def knurl_band(y0, y1, r, m='steel', teeth=40, depth=0.8, bore=5):
    gear('Y', (0, 0, 0), r, y0, y1, m, teeth, depth, 0.8, bore=bore)


def front_cap(y, r, bore, m='steel', holes=6):
    """The front end of a suppressor: a dished cap with spanner holes and the bore."""
    cuts = [ccyl('Y', (r * 0.66 * math.cos(2 * math.pi * k / holes), 0, r * 0.66 * math.sin(2 * math.pi * k / holes)), r * 0.105, y - 4, y + 3, 10)
            for k in range(holes)]
    lathe([(y - 6, 0), (y - 6, r), (y - 1.2, r), (y, r - 1.2), (y, r * 0.42), (y - 1.6, r * 0.36), (y - 1.6, bore + 0.8), (y - 0.9, bore),
           (y - 5.4, bore), (y - 5.4, 0)], m, 'Y', n=36, cuts=cuts)
    lathe([(y - 5.6, 0), (y - 5.2, bore + 0.1), (y - 5.2, 0)], 'dark', 'Y', n=16)


def a_supp_pistol():
    L, r = 130, 16
    lathe([(-2, 0), (-2, 11.2), (-1.2, 12), (7, 12), (7, r - 1.2), (8.2, r), (24, r)], 'steel', 'Y', n=36)
    knurl_band(-0.5, 6.5, 13.0, 'steel', 22, 0.8)
    lathe([(23, 0), (23, 15.3), (25, 15.3), (25, 15.6), (25.4, r), (103, r), (103.4, 15.6), (103.4, 15.2), (105, 15.2), (105, 0)], 'anod', 'Y', n=36)
    lathe([(104.6, 15.2), (104.6, 15.6), (105.1, r), (L - 6, r), (L - 6, 0)], 'steel', 'Y', n=36)
    front_cap(L, r, 5.2, 'steel')
    knurl_band(108, 118, r + 0.3, 'steel', 30, 0.7, 14)
    knurl_band(11, 21, r + 0.3, 'steel', 30, 0.7, 14)
    for k in range(3):                                      # shallow rings of the tube
        y = 34 + k * 3.2
        lathe([(y, r - 0.4), (y, r + 0.2), (y + 0.3, r + 0.45), (y + 1.1, r + 0.45), (y + 1.4, r + 0.2), (y + 1.4, r - 0.4)], 'anod', 'Y', n=36, closed=True)
    ticks('Y', (0, 0, 0), r, 97, 101, 1, w=1.0, start=-90)
    return dict(tip=L)


def a_supp_rifle():
    L, r = 200, 20
    flutes = [cext(rrect(0, 0, 4.4, 86, 2.15, 4), 'Z', r - 1.3, r + 6, xf=Matrix.Rotation(math.radians(k * 45 + 22.5), 4, 'Y') @
                   Matrix.Translation((0, 118, 0))) for k in range(8)]
    lathe([(-3, 0), (-3, 12.6), (-2, 13.6), (14, 13.6), (16, 14.4), (26, 18.6), (27, 19.2), (34, 19.2), (34, 18.2), (36, 18.2), (36, 0)], 'steel', 'Y',
          n=36, cuts=[cbox((s * 11.9, s * 30), (1, 11), (-20, 20)) for s in (-1, 1)])
    lathe([(35, 0), (35, 19.0), (36, r), (60, r), (60, 19.2), (62, 19.2), (62, r), (66, r), (66, 19.2), (68, 19.2), (68, r), (168, r), (168, 19.2),
           (170, 19.2), (170, r), (187, r), (188, 19.0), (188, 0)], 'anod', 'Y', n=40, cuts=flutes)
    knurl_band(38, 57, r + 0.3, 'steel', 36, 0.8, 18)
    front_cap(L, r - 1.2, 4.6, 'steel', 8)
    lathe([(188, 0), (188, 18.2), (190, 18.2), (190, 0)], 'steel', 'Y', n=36)
    # the lock lever of the quick mount
    ext([(-4, -5), (-4, 5), (10, 3.6), (14, 0), (10, -3.6)], 'Z', 13.0, 16.4, 'steel', 0.6, seg=2, xf=turn('Y', -90) @ Matrix.Translation((0, 12, 0))
        @ turn('Z', 90))
    screw('X', (-16.2, 13, 0), 2.0, -0.9, 'bare')
    ticks('Y', (0, 0, 0), r, 175, 183, 1, w=1.2, start=-90)
    return dict(tip=L)


def a_supp_heavy():
    L, r = 260, 24
    # the inner tube, then the slotted heat shield round it
    lathe([(-3, 0), (-3, 15), (-2, 16), (16, 16), (18, 17), (30, 21.6), (31, 22.4), (46, 22.4), (47, 21), (238, 21), (238, 22.4), (250, 22.4), (250, 0)],
          'steel', 'Y', n=36, cuts=[cbox((s * 14.0, s * 30), (1, 13), (-20, 20)) for s in (-1, 1)])
    slots = []
    for row, y in enumerate(range(64, 228, 31)):
        for k in range(4):
            slots.append(cext(rrect(0, 0, 5.4, 22, 2.6, 2), 'Z', -40, 40, xf=Matrix.Rotation(math.radians(k * 45 + (row % 2) * 22.5), 4, 'Y') @
                              Matrix.Translation((0, y, 0))))
    lathe([(48, 22.6), (48, 23.2), (48.8, r), (233.2, r), (234, 23.2), (234, 22.6)], 'anod', 'Y', n=36, closed=True, cuts=slots)
    for y in (44, 231):                                     # clamp bands with their screws
        lathe([(y, 22), (y, 24.0), (y + 0.8, 24.8), (y + 7.2, 24.8), (y + 8, 24.0), (y + 8, 22)], 'steel', 'Y', n=40, closed=True)
        for s in (-1, 1):
            box((s * 1.6, s * 5.2), (y + 0.6, y + 7.4), (23.8, 29.4), 'steel', 0.6, xf=turn('Y', 90))
        lathe([(5.0, 0), (5.0, 2.4), (6.8, 2.4), (7.2, 2.0), (7.2, 0)], 'bare', 'Z', (26.8, y + 4, 0), 16)
        lathe([(-5.0, 0), (-5.0, 2.5), (-6.8, 2.5), (-6.8, 0)], 'bare', 'Z', (26.8, y + 4, 0), 6)
    knurl_band(33, 43, 23.0, 'steel', 28, 0.8, 21)
    front_cap(L, 22.4, 5.4, 'steel', 8)
    return dict(tip=L)


def a_comp():
    L, r = 60, 13
    cuts = [ccyl('Y', (0, 0, 0), 8.2, 18, 51, 24), ccyl('Y', (0, 0, 0), 4.6, -10, 80, 20), ccyl('Y', (0, 0, 0), 7.0, 56, 80, 24)]
    for y in (20.5, 30, 39.5):                               # side ports that lean back, vents at the top
        cuts.append(cext([(-6.6, y), (6.6, y), (6.6, y + 6), (-6.6, y + 6)], 'Z', -30, 30, xf=turn('Y', 90)))
    for y in (24, 33.5, 43):
        cuts.append(ccyl('Z', (0, y, 0), 2.0, 5, 30, 16))
    for k in range(4):                                      # the crown at the front
        cuts.append(cbox((-2.4, 2.4), (55.5, 70), (5, 30), xf=Matrix.Rotation(math.radians(45 + 90 * k), 4, 'Y')))
    lathe([(-2, 0), (-2, 11), (-1, 12), (3, 12), (4, r), (14, r), (14, 12), (16, 12), (16, r), (L - 1, r), (L, r - 1), (L, 0)], 'steel', 'Y', n=40,
          cuts=cuts, b=0.35, limit=40)
    lathe([(17.4, 0), (17.4, 8.1), (18.2, 8.1), (18.2, 0)], 'dark', 'Y', n=24)
    knurl_band(4.6, 13.4, 13.3, 'steel', 26, 0.7, 10)
    return dict(tip=L)


def rail_clamp(y0, y1, z, side=1, m='polymer'):
    """A short rail plate against the handguard with the jaws round it, down to z (< 0)."""
    ext([(-10.4, 2.0), (10.4, 2.0), (10.4, -3.0), (8, -5.6), (-8, -5.6), (-10.4, -3.0)], 'Y', y0 - 4, y1 + 4, 'anod', 0.5)
    ext([(-14, -1.4), (-10.8, -1.4), (-10.8, -3.2), (-8.2, -5.8), (8.2, -5.8), (10.8, -3.2), (10.8, -1.4), (14, -1.4), (14, z + 2), (12, z), (-12, z),
         (-14, z + 2)], 'Y', y0, y1, m, 0.7, seg=2)


def a_vgrip():
    rail_clamp(-19, 19, -13)
    secs = [(-11, 0, 0, 13.5, 18.5, 4), (-15, 0, 0, 13.6, 18.0, 3.4), (-19, 0, 0, 13.0, 16.0, 2.8)]
    z = -22
    while z > -80:                                           # finger grooves
        secs += [(z, 0, 0, 13.6, 16.4, 2.5), (z - 1.2, 0, 0, 12.7, 15.4, 2.5), (z - 3.0, 0, 0, 12.7, 15.4, 2.5), (z - 4.2, 0, 0, 13.6, 16.4, 2.5)]
        z -= 7.4
    secs += [(-82.5, 0, 0, 14.0, 16.8, 2.5), (-86, 0, 0, 15.0, 17.8, 2.5)]
    loft(secs, 'grip', 36)
    loft([(-86, 0, 0, 14.2, 17.0, 2.5), (-87, 0, 0, 14.2, 17.0, 2.5), (-87, 0, 0, 15.2, 18.0, 2.5), (-93.6, 0, 0, 15.2, 18.0, 2.5), (-95, 0, 0, 13.8, 16.6, 2.5)],
         'polymer', 36)
    coin('Z', (0, 0, -94.8), 8.0, -0.9, 'polymer', 2.0)
    for s in (-1, 1):                                       # the smooth panels of the sides with the bolt
        ext(rrect(0, -9.4, 26, 5.4, 1.6), 'X', s * 13.6, s * 14.7, 'polymer', 0.4)
    screw('X', (14.5, 0, -9.4), 3.0, 1.8)
    lathe([(0.5, 0), (0.5, 3.8), (-2.0, 3.8), (-2.6, 3.2), (-2.6, 0)], 'steel', 'X', (-14.5, 0, -9.4), 6)


def a_agrip():
    rail_clamp(-52, 52, -9)
    pts = [(60, -3), (60, -9), (56, -12.5), (44, -16), (24, -24), (6, -33.5), (-4, -38.5), (-14, -40), (-22, -38), (-28, -32), (-36, -22), (-46, -14), (-58, -10.5),
           (-60, -8), (-60, -3)]
    ext(pts, 'X', -14.5, 14.5, 'polymer', 3.4, seg=3, limit=60,
        cuts=[cext([(16, -15.5), (-26, -15.5), (-20, -28), (-13, -31.5), (-5, -30.5)], 'X', s * 10.5, s * 30) for s in (-1, 1)] +
             [cext([(-10.4, 5), (10.4, 5), (10.4, -5.6), (-10.4, -5.6)], 'Y', -80, 80)])
    # stippled pads: the ramp of the fingers in front, the sides
    for s in (-1, 1):
        ext([(13, -16.8), (-23, -16.8), (-18.5, -27), (-12.6, -30), (-6, -29)], 'X', s * 10.4, s * 11.6, 'grip', 0.5)
    a, b = Vector((0, 50, -14.2)), Vector((0, 2, -35.9))
    d = (b - a) / 11
    ang = math.degrees(math.atan2(d.z, d.y))
    for i in range(12):
        p = a + d * i
        if 0 < i < 4:
            p.z += 0.6
        box((-9.5, 9.5), (-1.3, 1.3), (-1.0, 1.4), 'grip', 0.5, xf=Matrix.Translation(p) @ Matrix.Rotation(math.radians(ang), 4, 'X'))
    for y in (-46, 46):
        screw('X', (13.9, y, -6.4), 2.6, 1.6)
        lathe([(0.5, 0), (0.5, 3.4), (-1.8, 3.4), (-2.4, 2.8), (-2.4, 0)], 'steel', 'X', (-13.9, y, -6.4), 6)


BIPOD_HINGE = (0, 6, -19)


def a_bipod():
    rail_clamp(-20, 20, -11, m='anod')
    _, hy, hz = BIPOD_HINGE
    ext([(-22, -10), (22, -10), (22, -13), (13, -14.5), (12, -17), (-10, -17), (-22, -13)], 'X', -12, 12, 'anod', 0.8, seg=2)
    for s in (-1, 1):                                       # the cheeks of the hinge
        ext([(hy - 9, -10), (hy + 9, -10), (hy + 7, hz - 1), (hy + 4, hz - 6), (hy - 4, hz - 6), (hy - 7, hz - 1)], 'X', s * 12, s * 16.4, 'anod', 0.7)
        lathe([(s * 16, 0), (s * 16, 5.0), (s * 18.2, 5.0), (s * 18.8, 4.4), (s * 18.8, 0)], 'steel', 'X', (0, hy, hz), 6)
    gear('X', (0, 0, -7), 6.4, 13.5, 21, 'steel', 16, 0.9)       # the clamp nut
    lathe([(-13.6, 0), (-13.6, 4.6), (-16.4, 4.6), (-17, 4.0), (-17, 0)], 'steel', 'X', (0, 0, -7), 6)
    lathe([(-16, 0), (-16, 3.4), (-17.5, 3.4), (-17.5, 0)], 'steel', 'Z', (0, -14, 0), 20)


def a_bipod_legs():
    _, hy, hz = BIPOD_HINGE
    cyl('X', (0, hy, hz), 7.2, -11.6, 11.6, 'steel', 0.8, 28)
    ext([(-11.4, -1), (11.4, -1), (11.4, -12), (8, -15), (-8, -15), (-11.4, -12)], 'Y', hy - 6.5, hy + 6.5, 'anod', 0.9, seg=2, xf=Matrix.Translation((0, 0, hz)))
    for s in (-1, 1):
        xf = Matrix.Translation((s * 7.5, hy, hz - 8)) @ Matrix.Rotation(math.radians(-18 * s), 4, 'Y')
        # each leg goes to local -Z: the outer tube with its clamp, the inner tube with the detents, the rubber foot

        def ring(prof, m, n=24, **kw):
            return lathe(prof, m, 'Z', n=n, xf=xf, **kw)
        ring([(2, 0), (2, 6.6), (0.8, 7.8), (-112, 7.8), (-113, 6.8), (-113, 0)], 'anod', cuts=[
            cext(rrect(0, -62, 3.6, 70, 1.7, 3), 'Y', 6.4, 12), cext(rrect(0, -62, 3.6, 70, 1.7, 3), 'Y', -12, -6.4)])
        ring([(-6, 7.4), (-6, 9.0), (-6.8, 9.6), (-15.2, 9.6), (-16, 9.0), (-16, 7.4)], 'steel', closed=True)
        ring([(-104, 7.4), (-104, 9.4), (-105, 10.2), (-119, 10.2), (-120, 9.4), (-120, 5)], 'polymer')
        inner = [(-110, 0), (-110, 5.4)]
        for k in range(5):
            z = -134 - k * 12
            inner += [(z, 5.4), (z - 1.5, 4.5), (z - 3.0, 5.4)]
        ring(inner + [(-206, 5.4), (-206, 0)], 'bare', 16)
        ring([(-196, 0), (-196, 6.4), (-198, 8.0), (-203, 8.0), (-204, 9.4), (-207, 9.4), (-208, 8.8), (-210, 8.8), (-211, 9.8), (-214, 9.8), (-215, 9.0),
              (-217, 9.0), (-219.5, 7.0), (-220.5, 0)], 'rubber', 22)
        t = xf
        # lock lever of the extension and the return spring outside the outer tube
        ext([(-2.8, -106), (2.8, -106), (2.8, -117), (0, -119.4), (-2.8, -117)], 'Y', -9.8, -13.6, 'steel', 0.5, xf=t)
        x = s * 10.2
        coil = [(-21.5 - k * 1.25, 2.4 - 0.75 * (k % 2)) for k in range(19)]
        lathe([(-21.4, 0)] + coil + [(-44.2, 0)], 'bare', 'Z', (x, 0, 0), 10, xf=t)
        box((x - 1.6, x + 1.6), (-1.6, 1.6), (-22, -13), 'steel', 0.4, xf=t)
        box((x - 1.6, x + 1.6), (-1.6, 1.6), (-54, -44), 'steel', 0.4, xf=t)


def side_clamp(y0, y1, z=8.5, m='anod'):
    """The clamp of a side module: a rail plate against the handguard (x = 0) and the jaws round it."""
    ext([(2.0, -z + 1.6), (2.0, z - 1.6), (-2.6, z - 1.6), (-4.2, z - 3.6), (-4.2, -z + 3.6), (-2.6, -z + 1.6)], 'Y', y0 - 3, y1 + 3, 'anod', 0.4)
    ext([(-1.0, -z - 2.2), (-1.0, -z + 1.2), (-2.8, -z + 1.2), (-4.4, -z + 3.4), (-4.4, z - 3.4), (-2.8, z - 1.2), (-1.0, z - 1.2), (-1.0, z + 2.2),
         (-7.0, z + 2.2), (-8.4, z + 0.8), (-8.4, -z - 0.8), (-7.0, -z - 2.2)], 'Y', y0, y1, m, 0.6)


def a_laser():
    side_clamp(-16, 16)
    X = -15.5
    ext([(-7.4, -12.4), (-6.0, -14), (-23, -14), (-25, -12), (-25, 11), (-22, 14), (-9, 14), (-7.4, 12.4)], 'Y', -29, 27, 'anod', 0.8, seg=2, cuts=[
        cbox((-30, -24.2), (-20, 12), (-7, 6)), ccyl('Y', (X, 0, 4), 5.4, 25.6, 40, 28), ccyl('Y', (X - 3.4, 0, -7.6), 3.0, 25.6, 40, 20)])
    box((-24.9, -24.0), (-19.4, 11.4), (-6.4, 5.4), 'polymer', 0.3)
    for i in range(6):
        box((-25.3, -24.6), (-17 + i * 4.6, -14.8 + i * 4.6), (-4.8, 3.8), 'polymer', 0.3)
    # the aperture of the laser with its glass, the smaller one of the diode light
    lathe([(24, 0), (24, 5.0), (29.2, 5.0), (30, 4.2), (30, 3.0), (27.2, 2.4), (27.2, 0)], 'anod2', 'Y', (X, 0, 4), 30)
    lathe([(27.1, 0), (27.1, 2.5), (27.7, 0)], 'amber', 'Y', (X, 0, 4), 20)
    lathe([(24, 0), (24, 2.8), (27.6, 2.8), (28.0, 2.4), (28.0, 1.7), (26.6, 1.4), (26.6, 0)], 'anod2', 'Y', (X - 3.4, 0, -7.6), 22)
    lathe([(26.5, 0), (26.5, 1.5), (26.9, 0)], 'glass', 'Y', (X - 3.4, 0, -7.6), 16)
    # battery cap and cable plug at the rear, the key on the top, the adjusters
    gear('Y', (X, 0, 3.6), 8.2, -28.5, -33, 'anod2', 20, 0.8)
    coin('Y', (X, -32.6, 3.6), 5.8, -0.9, 'anod2')
    cyl('Y', (X - 3, 0, -9), 3.0, -28.5, -32, 'rubber', 0.6, 20)
    box((X - 5, X + 5), (-20, -6), (13.4, 15.2), 'rubber', 0.7, seg=2)
    box((X - 1.0, X + 1.0), (-14, -12), (15.0, 15.3), 'red', 0)
    coin('Z', (X, 16, 13.8), 3.2, 0.9, 'steel', 0.9)
    coin('X', (-24.8, 19, 4), 3.2, -0.9, 'steel', 0.9)
    for y, z in ((-25.5, 9.6), (-25.5, -10.4), (23.5, -10.4)):
        screw('X', (-24.8, y, z), 1.6, -0.7, n=14)
    box((-25.1, -24.7), (-4, 10), (-11.4, -8.4), 'led', 0)
    for i in range(3):
        box((-25.16, -24.9), (-2.6, 8.4 - i * 2), (-9.2 - i * 0.8, -8.9 - i * 0.8), 'dark', 0)
    screw('Z', (-6.4, 0, 10.4), 2.6, 1.4)
    return dict(beam=(X, 30, 4))


def a_light():
    X = -20
    c = (X, 0, 0)
    side_clamp(-14, 14, m='polymer')
    # the head with its reflector, the body, the tail cap with the key
    crown = [cext(rrect(0, 0, 5, 4.4, 1.2, 2), 'Z', 5, 20, xf=Matrix.Translation((X, 45, 0)) @ Matrix.Rotation(math.radians(60 * k), 4, 'Y')) for k in range(6)]
    lathe([(36, 0), (43.4, 11.2), (45, 11.4), (45, 12.4), (44.4, 13), (30, 13), (29, 12.4), (27.6, 12.4), (26.6, 13), (22, 13), (20, 12.4), (15, 10.8),
           (12, 10.6), (12, 0)], 'anod', 'Y', c, 38, cuts=crown)
    lathe([(35.0, 2.6), (36.6, 5.2), (38.6, 7.6), (41, 9.8), (42.6, 11.0), (43.0, 11.0), (43.0, 11.6), (35.0, 11.6)][::-1], 'mirror', 'Y', c, 36, closed=True)
    lathe([(34.6, 0), (34.6, 3.0), (35.6, 3.0), (35.6, 1.9), (36.2, 1.6), (36.2, 0)], 'white', 'Y', c, 20)
    box((X - 1.0, X + 1.0), (36, 36.5), (-1.0, 1.0), 'led', 0)
    for k in range(2):                                      # cooling fins
        y = 14.5 + k * 3
        lathe([(y, 10), (y, 12.4), (y + 0.4, 12.8), (y + 1.2, 12.8), (y + 1.6, 12.4), (y + 1.6, 10)], 'anod', 'Y', c, 40, closed=True)
    lathe([(13, 0), (13, 10.6), (-13, 10.6), (-14, 9.8), (-16, 9.8), (-16, 0)], 'anod', 'Y', c, 40)
    lathe([(-15.4, 9.6), (-15.4, 10.2), (-14.4, 10.2), (-14.4, 9.6)], 'red', 'Y', c, 32, closed=True)
    gear('Y', c, 11.6, -36, -16, 'anod2', 28, 0.9, 0.8)
    lathe([(-35.6, 0), (-35.6, 11.0), (-41, 11.0), (-42, 10.2), (-42, 8.4), (-38, 8.2), (-38, 0)], 'anod2', 'Y', c, 36,
          cuts=[cbox((X - 20, X + 20), (-46, -39.4), (-4.4, 4.4))])
    lathe([(-37, 0), (-37, 7.8), (-40.6, 7.4), (-42.6, 5.6), (-43.4, 2.6), (-43.5, 0)], 'rubber', 'Y', c, 28)
    # the ring that holds the tube
    lathe([(-9, 10.2), (-9, 12.4), (-8.2, 13.2), (8.2, 13.2), (9, 12.4), (9, 10.2)], 'polymer', 'Y', c, 40, closed=True)
    ext([(-6.4, -8), (-6.4, 8), (-12.5, 9.5), (-12.5, -9.5)], 'Y', -9, 9, 'polymer', 0.8, seg=2)
    box((X - 6, X + 6), (-8, 8), (11.4, 15.0), 'polymer', 0.8, seg=2)
    for y in (-4.4, 4.4):
        screw('Z', (X, y, 14.9), 2.2, 1.0)
    screw('Z', (-6.0, 0, 10.4), 2.4, 1.4)
    return dict(beam=(X, 45, 0))


ROOTS = ['a_kobra', 'a_okp7', 'a_holo', 'a_rmr', 'a_acog', 'a_pso1', 'a_nspu', 'base_dovetail', 'base_rail', 'a_supp_pistol', 'a_supp_rifle',
         'a_supp_heavy', 'a_comp', 'a_vgrip', 'a_agrip', 'a_bipod', 'a_laser', 'a_light']

# ----------------------------------------------------------------------------- assembly


def build(root):
    info = globals()[root]() or {}
    parts = [finish(f'{root}_body', 'body')]
    if root == 'a_bipod':
        a_bipod_legs()
        legs = finish(f'{root}_legs', 'legs')
        legs['hinge'] = [round(v / 1000, 5) for v in BIPOD_HINGE]
        legs['fold'] = 88.0
        parts.append(legs)
    rob = link(bpy.data.objects.new(root, None))
    rob.empty_display_size = 0.02
    empties = {}
    if 'window' in info:
        p, w, h = info['window']
        empties = dict(window=(p, dict(w=w / 1000, h=h / 1000)), sight=((0, p[1] + 100, p[2]), {}), eye=((0, p[1] - 100, p[2]), {}))
    elif 'lens' in info:
        p, r = info['lens']
        empties = dict(lens=(p, dict(r=r / 1000)), sight=((0, p[1] + 300, p[2]), {}), eye=((0, p[1] - info['relief'], p[2]), {}))
    elif 'tip' in info:
        empties = dict(tip=((0, info['tip'], 0), {}))
    elif 'beam' in info:
        empties = dict(beam=(info['beam'], {}))
    for name, (p, extras) in empties.items():
        e = link(bpy.data.objects.new(name, None))
        e.location = Vector(p) / 1000
        e.empty_display_size = 0.01
        e['role'] = name
        for k, v in extras.items():
            e[k] = round(v, 5)
        e.parent = rob
    for ob in parts:
        ob.parent = rob
    tris = sum(len(p.vertices) - 2 for ob in parts for p in ob.data.polygons)
    return dict(root=rob, parts=parts, tris=tris, empties={k: v[0] for k, v in empties.items()}, info=info)


def check_view(r, bases):
    """Rays from the eye: through the window to 0.6 m ahead, or to the lens. Returns the share of blocked rays."""
    info = r['info']
    if 'window' not in info and 'lens' not in info:
        return None
    trees = []
    for ob in r['parts'] + bases:
        me = ob.data
        trees.append(BVHTree.FromPolygons([v.co[:] for v in me.vertices], [p.vertices[:] for p in me.polygons]))
    eye = Vector(r['empties']['eye']) / 1000
    bad = n = 0
    for i in range(41):
        for j in range(41):
            u, v = i / 20 - 1, j / 20 - 1
            if 'window' in info:
                p, w, h = info['window']
                if abs(u) * abs(v) > 0.72:                   # the rounded corners of the frames
                    continue
                t = Vector((p[0] + u * w * 0.485, p[1], p[2] + v * h * 0.485)) / 1000
                far = 0.6
            else:
                p, rad = info['lens']
                if u * u + v * v > 1:
                    continue
                t = Vector((p[0] + u * rad, p[1], p[2] + v * rad)) / 1000
                far = (t - eye).length - 0.0002
            d = (t - eye).normalized()
            n += 1
            bad += any(tr.ray_cast(eye, d, far)[0] is not None for tr in trees)
    return bad / n


def charts(ob, step=0):
    """Cuts a mesh into charts (faces that look at most 52 degrees away from the first, largest face) and projects each on
    the plane of its mean normal. Returns [(loop indices, their 2D points in mm), ...]. `step`: no chart goes over a plane
    y = n * step (mm), so that a long barrel does not set the scale of the atlas."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    nor = [f.normal.copy() for f in bm.faces]
    area = [f.calc_area() * 1e6 for f in bm.faces]
    zone = [math.floor(f.calc_center_median().y * 1000 / step) if step else 0 for f in bm.faces]
    chart = [-1] * len(nor)
    out = []
    lim = math.cos(math.radians(52))
    for seed in sorted(range(len(nor)), key=lambda k: -area[k]):
        if chart[seed] >= 0:
            continue
        todo, faces = [bm.faces[seed]], []
        chart[seed] = len(out)
        while todo:
            f = todo.pop()
            faces.append(f.index)
            for e in f.edges:
                for g in e.link_faces:
                    if chart[g.index] < 0 and zone[g.index] == zone[seed] and nor[g.index].dot(nor[seed]) > lim:
                        chart[g.index] = len(out)
                        todo.append(g)
        out.append(faces)
    # the small charts between two others go to a neighbour that can still see them
    mean = [sum((nor[k] * area[k] for k in fs), Vector()).normalized() for fs in out]
    size = [sum(area[k] for k in fs) for fs in out]
    for c in sorted(range(len(out)), key=lambda c: size[c]):
        if size[c] > 12:
            break
        border = {}
        for k in out[c]:
            for e in bm.faces[k].edges:
                for g in e.link_faces:
                    if chart[g.index] != c:
                        border[chart[g.index]] = border.get(chart[g.index], 0) + e.calc_length()
        for d in sorted(border, key=lambda d: -border[d]):
            if size[d] >= size[c] and all(nor[k].dot(mean[d]) > 0.34 for k in out[c]):
                for k in out[c]:
                    chart[k] = d
                out[d] += out[c]
                size[d] += size[c]
                out[c] = []
                break
    def flat(fs):
        n = sum((nor[k] * area[k] for k in fs), Vector())
        n = n.normalized() if n.length > 0 else nor[fs[0]]
        q = n.to_track_quat('Z', 'Y').to_matrix()
        u, v = q.col[0], q.col[1]
        return [np.array([(l.vert.co.dot(u), l.vert.co.dot(v)) for l in bm.faces[k].loops]) * 1000 for k in fs]

    def pieces(fs, deg):
        """The connected pieces of a chart whose faces differ at most `deg` from their first face."""
        left, cos_, got = set(fs), math.cos(math.radians(deg)), []
        while left:
            seed = max(left, key=lambda k: area[k])
            left.discard(seed)
            todo, one = [seed], []
            while todo:
                k = todo.pop()
                one.append(k)
                for e in bm.faces[k].edges:
                    for g in e.link_faces:
                        if g.index in left and nor[g.index].dot(nor[seed]) > cos_:
                            left.discard(g.index)
                            todo.append(g.index)
            got.append(one)
        return got

    res = []
    todo = [(fs, 25) for fs in out if fs]
    while todo:
        fs, deg = todo.pop()
        polys = flat(fs)
        if len(fs) > 1 and deg > 0.1 and folded(polys):      # two layers over each other: smaller charts
            todo += [(one, deg / 5) for one in pieces(fs, deg)]
            continue
        res.append(([l.index for k in fs for l in bm.faces[k].loops], np.concatenate(polys)))
    bm.free()
    return res


def folded(polys, px=6.0):
    """True when polygons (points in mm) lie over each other: counted on a grid of `px` cells per mm."""
    pts = np.concatenate(polys)
    lo = pts.min(0)
    w, h = (np.ceil((pts.max(0) - lo) * px).astype(int) + 1)
    seen = np.zeros((h, w), np.uint8)
    for poly in polys:
        poly = (poly - lo) * px
        for i in range(1, len(poly) - 1):
            a, b, c = poly[0], poly[i], poly[i + 1]
            d = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if abs(d) < 1e-6:
                continue
            x0, y0 = np.floor(np.minimum(np.minimum(a, b), c)).astype(int)
            x1, y1 = np.ceil(np.maximum(np.maximum(a, b), c)).astype(int)
            X, Y = np.arange(x0, x1) + 0.5, (np.arange(y0, y1) + 0.5)[:, None]
            r = ((b[0] - X) * (c[1] - Y) - (b[1] - Y) * (c[0] - X)) / d
            t = ((c[0] - X) * (a[1] - Y) - (c[1] - Y) * (a[0] - X)) / d
            seen[y0:y1, x0:x1] += (r > 1e-3) & (t > 1e-3) & (1 - r - t > 1e-3)
    return bool((seen > 1).sum() > 2)


def flat_box(p):
    """Turns the points of a chart to their smallest box, the longer side along x, the corner at 0."""
    best = None
    for k in range(0, 90, 3):
        t = math.radians(k)
        q = p @ np.array(((math.cos(t), -math.sin(t)), (math.sin(t), math.cos(t))))
        d = q.max(0) - q.min(0)
        if best is None or d[0] * d[1] < best[0] - 1e-9:
            best = (d[0] * d[1], q - q.min(0), d)
    _, q, d = best
    if d[1] > d[0]:
        q = np.stack((d[1] - q[:, 1], q[:, 0]), 1)
        d = d[::-1]
    return q, d


def skyline(sizes, side):
    """Packs the boxes (width, height), the highest first, into a square. Returns their corners, or None."""
    sky = [(0, 0, side)]                                     # x, y, width
    at = [None] * len(sizes)
    for k in sorted(range(len(sizes)), key=lambda k: (-sizes[k][1], -sizes[k][0])):
        w, h = sizes[k]
        best = None
        for i, (x, _, _) in enumerate(sky):
            if x + w > side:
                break
            y, left, m = 0, w, i
            while left > 0:
                y = max(y, sky[m][1])
                left -= sky[m][2]
                m += 1
            if y + h <= side and (best is None or y < best[0]):
                best = (y, x, i)
        if best is None:
            return None
        y, x, i = best
        at[k] = (x, y)
        new, end = [(x, y + h, w)], x + w
        for a, b, c in sky[i:]:
            if a + c > end:
                new.append((max(a, end), b, a + c - max(a, end)))
        sky = sky[:i] + new
    return at


def unwrap(parts, step=0, gap=3):
    """One atlas for all parts at one scale, with gaps of `gap` px (of the colour map)."""
    todo = []
    for ob in parts:
        uvs = ob.data.uv_layers
        while len(uvs):
            uvs.remove(uvs[0])
        uvs.new(name='UVMap')
        todo += [(ob, loops, *flat_box(p)) for loops, p in charts(ob, step)]
    side = 2048

    def boxes(scale):
        return [(int(math.ceil(d[0] * scale)) + gap, int(math.ceil(d[1] * scale)) + gap) for _, _, _, d in todo]
    lo, hi, at = 0.2, 8.0, None
    while hi - lo > 0.01 or at is None:
        mid = (lo + hi) / 2
        got = skyline(boxes(mid), side - gap)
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


# ----------------------------------------------------------------------------- previews

def preview(results):
    """Three pictures of each module: from behind at the left (the shooter), from the front at the right, from the eye
    (sights, with a green disc at the lens or a red dot in the window) or from the side."""
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE'
    sc.eevee.taa_render_samples = 32
    sc.render.resolution_x, sc.render.resolution_y = 860, 760
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    P['setup_preview_world']()
    next(n for n in sc.world.node_tree.nodes if n.type == 'BACKGROUND').inputs['Strength'].default_value = 0.9
    cam = link(bpy.data.objects.new('cam', bpy.data.cameras.new('cam')))
    cam.data.clip_start, cam.data.clip_end = 0.004, 20
    sc.camera = cam
    lights = []
    for loc, pw, sz in (((1.2, -1.2, 1.8), 210, 1.0), ((-1.6, -0.6, 0.8), 90, 1.6), ((0.3, 1.8, 1.0), 170, 0.8), ((0.4, 0.2, -1.6), 25, 2.0)):
        ld = bpy.data.lights.new('l', 'AREA')
        lights.append((link(bpy.data.objects.new('l', ld)), Vector(loc), pw, sz))

    def glow(col):
        m = bpy.data.materials.new('mark')
        m.use_nodes = True
        N = m.node_tree.nodes
        N.clear()
        e, o = N.new('ShaderNodeEmission'), N.new('ShaderNodeOutputMaterial')
        e.inputs[0].default_value = (*col, 1)
        m.node_tree.links.new(e.outputs[0], o.inputs[0])
        return m
    by = {r['root'].name: r for r in results}
    for r in results:
        name = r['root'].name
        shown = list(r['parts'])
        optic = 'window' in r['info'] or 'lens' in r['info']
        if optic and name != 'a_rmr':
            b = by.get('base_dovetail' if name in ('a_kobra', 'a_pso1', 'a_nspu') else 'base_rail')
            shown += b['parts'] if b else []
        for o in sc.objects:
            if o.type == 'MESH':
                o.hide_render = o not in shown
        lo, hi = bbox(shown)
        c, R = (lo + hi) / 2, (hi - lo).length / 2
        for lo_, loc, pw, sz in lights:
            lo_.location = c + loc * R * 2.4
            lo_.rotation_euler = (c - lo_.location).to_track_quat('-Z', 'Y').to_euler()
            lo_.data.energy, lo_.data.size = pw * (R * 2.4) ** 2 * 0.42, sz * R * 2.4
        shots = []
        under = name in ('a_vgrip', 'a_agrip', 'a_bipod')
        views = [Vector((-0.75, -1.0, -0.25 if under else 0.62)), Vector((0.85, 0.95, 0.4))]
        if name in ('a_laser', 'a_light'):
            views[1] = Vector((-0.8, 1.0, 0.35))
        views.append('eye' if optic else Vector((-1, 0.0, 0.0)))
        marks = []
        for v in views:
            if v == 'eye':
                e = Vector(r['empties']['eye']) / 1000
                if 'lens' in r['info']:
                    (p, rad) = r['info']['lens']
                    bpy.ops.mesh.primitive_circle_add(vertices=48, radius=rad / 1000, fill_type='NGON', location=Vector(p) / 1000, rotation=(math.pi / 2, 0, 0))
                    marks.append(bpy.context.object)
                    marks[-1].data.materials.append(glow((0.02, 0.35, 0.05)))
                else:
                    p = r['info']['window'][0]
                    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.0004, location=Vector(p) / 1000)
                    marks.append(bpy.context.object)
                    marks[-1].data.materials.append(glow((3, 0.05, 0.03)))
                cam.location = e
                cam.rotation_euler = Vector((0, 1, 0)).to_track_quat('-Z', 'Y').to_euler()
                cam.data.lens_unit, cam.data.angle = 'FOV', math.radians(55)
            else:
                d = v.normalized()
                cam.data.lens_unit = 'FOV'
                cam.data.angle = math.radians(24)
                cam.location = c + d * R / math.sin(math.radians(24 / 2)) * (0.94 if R < 0.09 and not under else 1.0)
                cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
            path = os.path.join(P['PREV'], f'_tmp_attach_{os.getpid()}.png')
            sc.render.filepath = path
            bpy.ops.render.render(write_still=True)
            img = bpy.data.images.load(path)
            shots.append(pixels(img)[..., :3].copy())
            bpy.data.images.remove(img)
            os.remove(path)
        for m in marks:
            bpy.data.objects.remove(m, do_unlink=True)
        write_png(os.path.join(P['PREV'], f'attach_{name[2:] if name.startswith("a_") else name}.png'), np.concatenate(shots, 1))
    for o in sc.objects:
        o.hide_render = False
    for lo_, *_ in lights:
        bpy.data.objects.remove(lo_, do_unlink=True)
    bpy.data.objects.remove(cam, do_unlink=True)


# ----------------------------------------------------------------------------- main

def main():
    t0 = time.time()
    P['clear_scene']()
    sc = bpy.context.scene
    if sc.world is None:
        sc.world = bpy.data.worlds.new('World')
    results = [build(r) for r in ROOTS if not ONLY or r in ONLY]
    by = {r['root'].name: r for r in results}
    print(f'modelled in {time.time() - t0:.0f}s\n\nroot              triangles   size (mm)              view blocked')
    bad = []
    for r in results:
        name = r['root'].name
        lo, hi = bbox(r['parts'])
        d = (hi - lo) * 1000
        share = [check_view(r, by[b]['parts'] if b in by and name != 'a_rmr' else []) for b in ('base_dovetail', 'base_rail')]
        print(f'{name:16s} {r["tris"]:10d}   {d.x:5.1f} x {d.y:5.1f} x {d.z:5.1f}   ' + ('' if share[0] is None else f'{max(share) * 100:.1f} %'))
        if not 500 <= r['tris'] <= 6000:
            bad.append(f'{name}: {r["tris"]} triangles')
        if share[0]:
            bad.append(f'{name}: the view is blocked')
    parts = [p for r in results for p in r['parts']]
    unwrap(parts)
    # side by side for the bake: the modules share their origin and must not darken each other
    for i, r in enumerate(results):
        r['root'].location.x = i * 0.6
    bpy.context.view_layer.update()
    # one joined copy: Blender lays the margin of each baked object over the charts of the others
    copies = []
    for ob in parts:
        c = link(ob.copy())
        c.data = ob.data.copy()
        c.parent = None
        c.matrix_world = ob.matrix_world.copy()
        copies.append(c)
    select_only(copies, copies[0])
    bpy.ops.object.join()
    one = bpy.context.view_layer.objects.active
    paths = P['bake'](one, 'attachments', RES)
    bpy.data.objects.remove(one, do_unlink=True)
    m = P['export_material']('k16_attach', paths)
    for r in results:
        r['root'].location.x = 0
    for ob in parts:
        ob.data.materials.clear()
        ob.data.materials.append(m)
        ob.data.polygons.foreach_set('material_index', [0] * len(ob.data.polygons))
    bpy.context.view_layer.update()
    preview(results)
    if not ONLY:
        p = P['export_glb'](results, 'attachments.glb')
        print(f'{p}: {os.path.getsize(p) / 1e6:.2f} MB, {sum(r["tris"] for r in results)} triangles')
    for b in bad:
        print('BAD', b)
    print(f'done in {time.time() - t0:.0f}s', flush=True)


if __name__ == '__main__':
    main()
