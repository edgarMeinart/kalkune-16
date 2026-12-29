"""Build the turrets of the war (Kalkune #138): data/glb/turrets.glb, then tools/pack_glb.sh turrets.glb.

Run headless (it does not touch the house scene or the Blender preferences):
    blender -b --factory-startup --python-exit-code 1 -P blender/build_turrets.py -- --guns <directory> [options]

    --guns <directory>       build/flat of the game Kalkune (tools/models.mjs native): arsenal.glb and weapons.glb. The machine gun and the
                             marksman turret have the PKP and the SVD of the game, with fewer triangles, without the stock
    --shots <directory>      pictures of the three turrets at the end
    --fast                   small bakes with few samples

A turret of parts from a garage: a tripod of angle iron, a ring gear with the motor of a windscreen wiper, a yoke of flat steel, a camera in
a dented steel box, the battery of a Moskvich between the legs, an ammunition box on the left. The machine gun, the Broom (two short
barrels in a steel frame) and the marksman rifle go into the same cradle.

Conventions: the code models in millimetres in the axes of Blender (+Y forward, +Z up); the GLB has metres and the axes of the game (-Z
forward). Each root of the GLB is one mesh at its own pivot; the extra `at` = the place of this pivot in its parent (game axes, m):
    tur_base     the tripod that stands: tur_hub and three tur_leg in one mesh; the origin is on the ground
    tur_hub      the tube, the ring gear, the battery; tur_leg = one leg at its hinge (it folds out, and it breaks)
    tur_head     what turns: tur_yaw (the yoke, the motor, the box without its lid) and tur_lid in one mesh; tur_lid opens round z
    tur_pitch    the cradle, the camera, the laser; its axis is the pitch
    tur_lamp     the dome of the lamp on the camera, in the axes of tur_pitch
    tur_gun_mg, tur_gun_broom, tur_gun_mk     the gun in the axes of tur_pitch, the bore is BORE over the axis
    far_base, far_mg, far_broom, far_mk       from 25 m on: the tripod, and the head with its gun in one mesh
A name with `_1` at its end is the middle level. Empties under tur_pitch, tur_head and the guns (extra `role`): muzzle, case, lamp, laser, label.
Materials: turret (one atlas), gun_pkp and gun_svd (no texture in this file: the game gives them the material of its gun).
"""
import argparse, json, math, os, struct, sys, time
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_A = os.path.join(ROOT, 'blender', 'build_attachments.py')
A = {'__file__': _A, '__name__': 'k16attach'}
exec(compile(open(_A).read(), _A, 'exec'), A)          # its helpers only
P, OUT = A['P'], A['OUT']
box, ext, cyl, lathe, solid, ext_bm, finish, link = (A[k] for k in ('box', 'ext', 'cyl', 'lathe', 'solid', 'ext_bm', 'finish', 'link'))
HAVEN = os.path.join(ROOT, 'data', 'polyhaven', 'textures')

TOP = 890            # mm: the turntable over the ground
AXIS = 365           # the pitch axis over the turntable
BORE = 45            # the bore over the axis: 890 + 365 + 45 = 1300
HINGE = (0, 72, 846)                     # of the leg that looks forward
FOOT = 560                               # mm from the middle to a foot
LID = (-272, 0, 347)                     # the hinge of the lid, in the axes of tur_yaw
GUN_Y = 150                              # the axis is so far before the grip of a gun
GUNS = {'mg': ('arsenal', 'w_pkp', ('body', 'bolt', 'cover'), -105, 3700, 'gun_pkp'), 'mk': ('weapons', 'w_svd', ('body', 'bolt', 'mag', 'scope'), -98, 3900, 'gun_svd')}
LIMITS = (9000, 2500, 700)               # triangles of a whole turret in each level

# ----------------------------------------------------------------------------- materials (bake sources)

STEEL = (0.30, 0.29, 0.28)
# name: colour, roughness, metallic, wear at the edges, colour under the paint, metallic of it, rust 0..1, grain (mm), dents (mm)
MATS = {
    'iron': ((0.070, 0.064, 0.060), 0.60, 0.75, 0.55, STEEL, 1.0, 0.80, 0.10, 0.0),
    'weld': ((0.120, 0.105, 0.095), 0.48, 0.85, 0.30, STEEL, 1.0, 0.45, 0.35, 0.0),
    'olive': ((0.072, 0.082, 0.040), 0.62, 0.0, 0.80, STEEL, 1.0, 0.56, 0.05, 0.35),
    'grey': ((0.170, 0.190, 0.200), 0.50, 0.0, 0.90, STEEL, 1.0, 0.52, 0.06, 2.6),
    'gear': ((0.130, 0.122, 0.112), 0.38, 0.95, 0.80, (0.46, 0.45, 0.43), 1.0, 0.36, 0.04, 0.0),
    'galv': ((0.330, 0.340, 0.345), 0.46, 0.85, 0.30, STEEL, 1.0, 0.36, 0.05, 0.0),
    'black': ((0.022, 0.022, 0.023), 0.56, 0.0, 0.25, (0.07, 0.07, 0.07), 0.0, 0.0, 0.08, 0.0),
    'rubber': ((0.016, 0.016, 0.016), 0.82, 0.0, 0.20, (0.05, 0.05, 0.05), 0.0, 0.0, 0.05, 0.0),
    'lead': ((0.260, 0.260, 0.270), 0.50, 0.9, 0.30, STEEL, 1.0, 0.0, 0.08, 0.0),
    'red': ((0.330, 0.018, 0.012), 0.48, 0.0, 0.50, STEEL, 1.0, 0.10, 0.04, 0.0),
    'cream': ((0.560, 0.520, 0.400), 0.66, 0.0, 0.85, (0.072, 0.082, 0.040), 0.0, 0.10, 0.05, 0.0),
    'barrel': ((0.034, 0.034, 0.037), 0.40, 0.92, 0.90, STEEL, 1.0, 0.10, 0.02, 0.0),
    'bright': ((0.420, 0.410, 0.400), 0.30, 1.0, 0.20, STEEL, 1.0, 0.10, 0.02, 0.0),
    'wood': ((0.200, 0.105, 0.045), 0.62, 0.0, 0.55, (0.30, 0.19, 0.10), 0.0, 0.0, 0.10, 0.0),
    'brass': ((0.480, 0.300, 0.095), 0.34, 1.0, 0.10, STEEL, 1.0, 0.0, 0.02, 0.0),
    'glass': ((0.010, 0.014, 0.022), 0.06, 0.30, 0.0, STEEL, 0.0, 0.0, 0.0, 0.0),
    'dark': ((0.006, 0.006, 0.006), 0.90, 0.0, 0.0, STEEL, 0.0, 0.0, 0.0, 0.0),
}


def make_material(name, edge):
    """A painted or a bare surface of old steel: chips at the edges, rust round them and in the corners, dust. `edge` as in build_attachments."""
    base, rough, metal, wear, under, umetal, rust, grain, dents = MATS[name]
    m = bpy.data.materials.new(name + ('_edge' if edge else ''))
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    bsdf = next(n for n in N if n.type == 'BSDF_PRINCIPLED')

    def op(kind, a, b=None):
        n = N.new('ShaderNodeMath')
        n.operation = kind
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            elif v is not None:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    def ramp(v, a, b):
        n = N.new('ShaderNodeMapRange')
        n.interpolation_type = 'SMOOTHSTEP'
        L.new(v, n.inputs['Value'])
        n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = a, b
        return n.outputs[0]

    def noise(scale, detail=5):
        n = N.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value, n.inputs['Detail'].default_value = scale, detail
        L.new(tc, n.inputs['Vector'])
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

    def picture(file, size, data):
        n = N.new('ShaderNodeTexImage')
        n.image = bpy.data.images.load(os.path.join(HAVEN, file), check_existing=True)
        if data:
            n.image.colorspace_settings.name = 'Non-Color'
        n.projection, n.projection_blend = 'BOX', 0.3
        mp = N.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (1 / size,) * 3
        L.new(tc, mp.inputs['Vector'])
        L.new(mp.outputs[0], n.inputs['Vector'])
        return n.outputs['Color']

    tc = N.new('ShaderNodeTexCoord').outputs['Object']
    big, mid, fine = noise(9, 4), noise(38, 6), noise(420, 4)
    geo, bev, dot = N.new('ShaderNodeNewGeometry'), N.new('ShaderNodeBevel'), N.new('ShaderNodeVectorMath')
    bev.samples, dot.operation = 8, 'DOT_PRODUCT'
    bev.inputs['Radius'].default_value = 0.0026
    L.new(bev.outputs[0], dot.inputs[0])
    L.new(geo.outputs['True Normal'], dot.inputs[1])
    near = ramp(op('SUBTRACT', 1.0, dot.outputs['Value']), 0.01, 0.16)
    ao = N.new('ShaderNodeAmbientOcclusion')
    ao.samples, ao.only_local = 8, True
    ao.inputs['Distance'].default_value = 0.03
    corner = op('SUBTRACT', 1.0, ramp(ao.outputs['AO'], 0.35, 0.9))
    # chips: at the edges and in some places of the flat faces
    chip = op('ADD', op('MULTIPLY', near, 0.55), op('ADD', op('MULTIPLY', op('SUBTRACT', mid, 0.5), 0.95), op('MULTIPLY', op('SUBTRACT', fine, 0.5), 0.35)))
    chips = op('MULTIPLY', ramp(chip, 0.23, 0.34), min(1.0, wear))
    # rust: a wider zone round the chips, in the corners, and in large spots
    zone = op('ADD', op('MULTIPLY', ramp(chip, 0.05, 0.32), 0.62), op('ADD', op('MULTIPLY', corner, 0.40), op('MULTIPLY', ramp(big, 0.45, 0.75), 0.60)))
    rusty = op('MULTIPLY', ramp(op('MULTIPLY', zone, op('ADD', op('MULTIPLY', fine, 0.5), 0.75)), 1.02 - 0.95 * rust, 1.30 - 0.95 * rust), 1.0 if rust else 0.0)
    pale = tuple(min(1.0, c * 1.45) for c in base)
    col = mix(op('MULTIPLY', ramp(mid, 0.3, 0.75), 0.5), base, pale)
    if name == 'wood':
        col = mix(op('MULTIPLY', ramp(mid, 0.2, 0.8), 0.35), picture('old_wooden_floor_01_diff_1k.jpg', 0.5, False), base)
    col = mix(chips, col, under)
    red_rust = picture('rust_coarse_01_diff_1k.jpg', 0.32, False)
    col = mix(rusty, col, red_rust)
    dust = op('MULTIPLY', corner, 0.0 if name in ('glass', 'dark', 'brass') else 0.35)
    col = mix(dust, col, (0.085, 0.072, 0.052))
    L.new(col, bsdf.inputs['Base Color'])
    r = op('ADD', rough, op('MULTIPLY', op('SUBTRACT', mid, 0.5), 0.30 if grain else 0.0))
    r = op('ADD', op('MULTIPLY', r, op('SUBTRACT', 1.0, chips)), op('MULTIPLY', chips, 0.40))
    r = op('ADD', op('MULTIPLY', r, op('SUBTRACT', 1.0, rusty)), op('MULTIPLY', rusty, 0.88))
    L.new(op('MAXIMUM', r, op('MULTIPLY', dust, 0.9)), bsdf.inputs['Roughness'])
    k = op('ADD', op('MULTIPLY', op('SUBTRACT', 1.0, chips), metal), op('MULTIPLY', chips, umetal))
    L.new(op('MULTIPLY', k, op('SUBTRACT', 1.0, op('MAXIMUM', rusty, dust))), bsdf.inputs['Metallic'])
    soft = N.new('ShaderNodeBevel')
    soft.samples = 16
    soft.inputs['Radius'].default_value = 0.0016
    nor = soft.outputs[0]

    def bump(height, mm, nor):
        b = N.new('ShaderNodeBump')
        b.inputs['Distance'].default_value = mm * 0.001
        L.new(height, b.inputs['Height'])
        L.new(nor, b.inputs['Normal'])
        return b.outputs[0]
    if dents:
        nor = bump(noise(16, 1), dents, nor)
    if grain:
        nor = bump(fine, grain, nor)
        nor = bump(op('MULTIPLY', op('SUBTRACT', 1.0, chips), 1.0), 0.12, nor)      # the paint is thicker than nothing
    if rust:
        nor = bump(op('MULTIPLY', rusty, fine), 0.5, nor)
    L.new(nor, bsdf.inputs['Normal'])
    return m


A['MATS'].clear()
A['MATS'].update(MATS)
A['make_material'] = make_material


# ----------------------------------------------------------------------------- forms (mm)

def frame(p0, p1, up=(0, 0, 1)):
    """The matrix that lays +Z along p0 -> p1, with +Y as near as possible to `up`."""
    p0, p1 = Vector(p0), Vector(p1)
    z = (p1 - p0).normalized()
    y = (Vector(up) - z * z.dot(Vector(up))).normalized()
    x = y.cross(z)
    return Matrix.Translation(p0) @ Matrix((x, y, z)).transposed().to_4x4()


def bar(p0, p1, pts, m, up=(0, 0, 1)):
    """A bar with the section `pts` (x, y; y looks `up`)."""
    return ext(pts, 'Z', 0, (Vector(p1) - Vector(p0)).length, m, 0, xf=frame(p0, p1, up))


def angle(w, t):
    """The section of an angle iron, its corner up."""
    s = [(0, 0), (w, 0), (w, t), (t, t), (t, w), (0, w)]
    c, k = math.cos(math.radians(225)), math.sin(math.radians(225))
    return [(x * c - y * k, x * k + y * c) for x, y in s]


def flat(w, t):
    return [(-w / 2, -t / 2), (w / 2, -t / 2), (w / 2, t / 2), (-w / 2, t / 2)]


def curve(points, n):
    """n + 1 points of a smooth line through `points` (Catmull-Rom)."""
    p = [Vector(q) for q in points]
    p = [p[0] * 2 - p[1]] + p + [p[-1] * 2 - p[-2]]
    out = []
    for i in range(n + 1):
        t = i / n * (len(p) - 3)
        k = min(int(t), len(p) - 4)
        t -= k
        a, b, c, d = p[k:k + 4]
        out.append(((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3) / 2)
    return out


def sweep(points, section, m, up=(0, 0, 1)):
    """The section along a line of points."""
    bm = bmesh.new()
    rings = []
    for i, p in enumerate(points):
        way = points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]
        f = frame(p, p + way, up)
        rings.append([bm.verts.new(f @ Vector((x, y, 0))) for x, y in section])
    n = len(section)
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    return solid(bm, m)


def cable(points, r, n=8, sides=5, m='rubber'):
    return sweep(curve(points, n), [(r * math.cos(math.tau * i / sides), r * math.sin(math.tau * i / sides)) for i in range(sides)], m, (0.13, 0.31, 0.94))


def bolt(axis, c, r, h, n=6, m='gear'):
    """A hexagonal head; it begins 1 mm in the steel."""
    s = 1 if h > 0 else -1
    return lathe([(-s, r), (h, r * 0.94), (h, 0)], m, axis, c, n)


def bead(p0, p1, r=5, m='weld'):
    """A weld by hand."""
    p0, p1 = Vector(p0), Vector(p1)
    n = max(3, int((p1 - p0).length / 16))
    pts = [p0.lerp(p1, i / n) + Vector((0, 0, r * 0.25 * (i % 2))) for i in range(n + 1)]
    return sweep(pts, [(r * math.cos(a), r * math.sin(a)) for a in (0.3, 1.9, 3.4, 5.0)], m, (0.3, 0.2, 0.93))


# ----------------------------------------------------------------------------- the parts

def hub():
    """The origin is on the ground."""
    cyl('Z', (0, 0, 0), 54, 760, 868, 'iron', 2, 14)
    lathe([(864, 0), (864, 96), (878, 96), (878, 0)], 'olive', 'Z', n=18)
    teeth = 30                                                   # the ring gear of a flywheel
    pts = []
    for i in range(teeth):
        for f, r in ((0.0, 118), (0.30, 128), (0.55, 128), (0.85, 118)):
            t = math.tau * (i + f) / teeth
            pts.append((r * math.cos(t), r * math.sin(t)))
    ext(pts, 'Z', 876, 888, 'gear', 0)
    for i in range(3):
        a = math.radians(30 + 120 * i)
        bolt('Z', (82 * math.cos(a), 82 * math.sin(a), 864), 9, -8)
    for i in range(3):                                           # the lugs of the legs
        xf = Matrix.Rotation(math.radians(120 * i), 4, 'Z')
        for x in (-34, 28):
            ext([(48, 800), (92, 832), (92, 862), (48, 866)], 'X', x, x + 6, 'iron', 0, xf=xf)
        bead(*(xf @ Vector((-31, 52, z)) for z in (800, 860)))
    # the battery of a Moskvich on a tray of flat steel that hangs on four rods
    box((-128, 128), (-96, 96), (300, 306), 'iron', 0)
    box((-118, 118), (-86, 86), (306, 468), 'black', 0)
    box((-121, 121), (-89, 89), (468, 480), 'black', 0)
    for i in range(6):
        lathe([(479, 11), (488, 10), (488, 0)], 'red' if i in (1, 4) else 'black', 'Z', (-85 + 34 * i, 18, 0), 7)
    for x, m in ((-92, 'red'), (92, 'lead')):
        cyl('Z', (x, -52, 0), 11, 479, 500, 'lead', 2, 8)
        box((x - 17, x + 17), (-68, -36), (486, 495), m, 0)
    for x in (-60, 60):                                          # two bands of steel over it
        box((x - 13, x + 13), (-91.5, 91.5), (300, 483), 'galv', 0)
    for x in (-118, 118):
        for y in (-86, 86):
            bar((x, y, 302), (0.34 * x, 0.42 * y, 780), [(5 * math.cos(a), 5 * math.sin(a)) for a in (0.4, 1.66, 2.9, 4.2, 5.4)], 'iron', (0, 1, 0))
    cable([(-92, -52, 498), (-120, -100, 560), (-96, -112, 690), (-70, -92, 772), (-30, -40, 792)], 7, 9)
    cable([(92, -52, 498), (76, -112, 570), (30, -118, 680), (24, -86, 772), (10, -44, 794)], 6, 9)


def leg(light=False):
    """The leg that looks forward; the origin is its hinge."""
    h = Vector(HINGE)
    top, foot = Vector((0, 0, 0)), Vector((0, FOOT, 14)) - h
    out = (0, 0.8, 0.6)
    if light:
        bar(top, foot, [(-25, -15), (25, -15), (0, 14)], 'iron', out)
        box((-52, 52), (foot.y - 48, foot.y + 48), (foot.z - 14, foot.z - 4), 'iron', 0)
        return
    bar(top + (foot - top).normalized() * -18, foot, angle(40, 5), 'iron', out)
    cyl('X', (0, 0, -8), 8, -42, 42, 'gear', 2, 7)
    f = foot.z
    ext([(-46, foot.y - 52), (52, foot.y - 46), (46, foot.y + 54), (-52, foot.y + 48)], 'Z', f - 14, f - 6, 'iron', 0)
    lathe([(f - 6, 0), (f - 6, 8), (f + 30, 7), (f + 36, 0)], 'gear', 'Z', (28, foot.y + 28, 0), 6)      # a spike of reinforcement through the plate
    for s in (-1, 1):
        bead((s * 24, foot.y - 14, f - 2), (s * 4, foot.y + 18, f - 2))
    k = top.lerp(foot, 0.52)                                     # the strut to the middle
    end = Vector((0, 62, 640)) - h
    bar(k, end, flat(28, 5), 'iron', (0, 0.6, 0.8))
    bolt('X', (-14, k.y, k.z), 8, -12)
    bead((-16, k.y - 6, k.z + 6), (16, k.y - 6, k.z + 6))
    box((-9, 9), (end.y - 14, end.y + 4), (end.z - 20, end.z + 160), 'iron', 0)


def yaw():
    """The origin is the middle of the turntable."""
    lathe([(1, 0), (1, 104), (13, 104), (13, 0)], 'gear', 'Z', n=18)
    box((-126, 110), (-44, 44), (12, 22), 'iron', 0)
    for s in (-1, 1):                                            # the yoke
        x = (72, 80) if s > 0 else (-80, -72)
        ext([(-44, 14), (44, 14), (31, 372), (18, 396), (-18, 396), (-31, 372)], 'X', *x, 'olive', 0)
        ext([(72 * s, 100), (72 * s, 22), (20 * s, 22)], 'Y', -5, 5, 'iron', 0)
        bead((x[0] if s < 0 else x[1], -42, 24), (x[0] if s < 0 else x[1], 42, 24), 6)
        bolt('X', (x[1] if s > 0 else x[0], 0, AXIS), 17, 11 * s)
        for z in (52, 86):
            bolt('X', (x[1] if s > 0 else x[0], 0, z), 7, 6 * s)
    # the motor of a windscreen wiper: gearbox, motor, pinion
    box((-34, 36), (100, 172), (14, 24), 'iron', 0)
    ext([(-30, 106), (26, 106), (36, 122), (36, 158), (22, 170), (-24, 170), (-34, 152), (-34, 120)], 'Z', 24, 58, 'galv', 0)
    lathe([(34, 24), (44, 31), (128, 31), (136, 24), (136, 0)], 'black', 'X', (0, 138, 44), 12)
    lathe([(60, 31.8), (70, 31.8)], 'red', 'X', (0, 138, 44), 12)
    cyl('Z', (0, 139, 0), 13, -14, 16, 'gear', 2, 9)
    for x, y in ((-24, 114), (24, 162)):
        bolt('Z', (x, y, 58), 5, 5)
    cable([(134, 138, 44), (150, 100, 60), (128, 20, 100), (110, 0, 122)], 5, 7)
    # relay box with its switch
    box((80, 124), (-42, 42), (118, 232), 'grey', 0)
    box((124, 127), (-34, 34), (126, 224), 'grey', 0)
    cyl('X', (0, -14, 196), 7, 126, 133, 'gear', 1, 8)
    bar((131, -14, 196), (152, -14, 206), [(3.5 * math.cos(a), 3.5 * math.sin(a)) for a in (0, 1.5, 3, 4.6)], 'bright', (0, 1, 0))
    lathe([(126, 9), (134, 8), (134, 0)], 'red', 'X', (0, 18, 196), 8)
    cable([(-40, -70, 8), (30, -88, 46), (96, -62, 80), (102, -30, 120)], 7, 8)
    cable([(104, -20, 230), (116, -34, 292), (108, -30, 350), (84, -24, 372)], 6, 7)
    # the ammunition box on its bracket
    box((-272, -80), (-34, 34), (128, 136), 'iron', 0)
    ext([(-82, 134), (-82, 40), (-88, 40), (-190, 128), (-190, 134)], 'Y', -5, 5, 'iron', 0)
    x0, x1, y0, y1, z0, z1 = -270, -102, -124, 124, 136, 344
    cut = A['cbox']((x0 + 4, x1 - 4), (y0 + 4, y1 - 4), (z0 + 120, z1 + 10))
    box((x0, x1), (y0, y1), (z0, z1), 'olive', 0, cuts=[cut])
    for z in (188, 262):                                         # the ribs of the sheet
        for x, d in ((x0, -4), (x1, 4)):
            ext([(y0 + 22, z - 12), (y1 - 22, z - 12), (y1 - 28, z + 12), (y0 + 28, z + 12)], 'X', *sorted((x - d * 0.2, x + d)), 'olive', 0)
    box((x0 - 1.6, x0 + 1), (-84, 84), (206, 246), 'cream', 0)   # the strip with the name of the owner
    box((-222, -150), (y0 - 7, y0 + 1), (222, 232), 'gear', 0)   # the handle
    box((-160, -128), (y1 - 1, y1 + 9), (300, 330), 'gear', 0)
    for i in range(9):                                           # the belt in it
        cyl('X', (0, -96 + 24 * i, 262 + 5 * (i % 2)), 9, -258, -114, 'brass', 2, 5)


def lid():
    """The origin is its hinge at the outer edge; it opens round the Y axis."""
    box((-1, 172), (-127, 127), (-14, 3), 'olive', 0, cuts=[A['cbox']((2, 169), (-124, 124), (-20, 0))])
    ext([(-100, 24), (100, 24), (92, 146), (-92, 146)], 'Z', 2, 6, 'olive', 0, xf=Matrix(((0, 1, 0, 0), (1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))))
    cyl('Y', (-1, 0, -1), 6, -110, 110, 'gear', 1, 6)
    box((166, 178), (-14, 14), (-24, -2), 'gear', 0)


def pitch():
    """The origin is on the axis."""
    for s in (-1, 1):
        ext([(-196, -14), (186, -14), (186, 14), (30, 14), (24, 24), (-24, 24), (-30, 14), (-196, 14)], 'X', *sorted((36 * s, 42 * s)), 'iron', 0)
        cyl('X', (0, 0, 0), 15, 40 * s, 71 * s, 'gear', 1, 10)
    ext([(-42, -14), (42, -14), (42, 76), (-42, 76)], 'Y', -196, -188, 'olive', 0)
    ext([(-46, -16), (46, -16), (46, 52), (128, 52), (128, 60), (54, 60), (42, 86), (-42, 86), (-46, 70)], 'Y', 178, 188, 'olive', 0)
    for x in (-36, 36):
        bolt('Y', (x, 188, 72), 6, 7)
        bolt('Y', (x, -196, 64), 6, -7)
    box((-20, 20), (-150, -92), (-66, -14), 'galv', 0)           # the magnet that pulls the trigger
    cyl('Y', (0, 0, -40), 5, -186, -150, 'bright', 1, 6)
    cable([(0, -110, -64), (40, -120, -90), (64, -90, -70), (70, -40, -20)], 5, 6)
    # the camera: a box of thick sheet with a visor
    ext([(56, 62), (126, 62), (126, 128), (118, 134), (64, 134), (56, 128)], 'Y', 96, 214, 'grey', 0)
    ext([(52, 124), (130, 124), (130, 131), (121, 138), (61, 138), (52, 131)], 'Y', 92, 248, 'grey', 0)
    lathe([(212, 27), (226, 27), (226, 22), (219, 19), (219, 0)], 'black', 'Y', (91, 0, 97), 12)
    lathe([(219.6, 18.5), (222.5, 12), (223.5, 0)], 'glass', 'Y', (91, 0, 97), 12)
    for x, z in ((62, 70), (120, 70), (62, 122), (120, 122)):
        bolt('Y', (x, 214, z), 4, 3)
    cable([(91, 98, 96), (88, 50, 104), (94, 0, 66), (96, -16, 26), (84, -24, 7)], 6, 7)
    lathe([(150, 0), (150, 11), (236, 11), (236, 7), (230, 6), (230, 0)], 'barrel', 'Y', (112, 0, 38), 9)      # the laser
    box((104, 120), (170, 184), (44, 56), 'gear', 0)
    lathe([(137, 17), (145, 17), (145, 0)], 'black', 'Z', (91, 150, 0), 10)      # the socket of the lamp
    # the chute of the belt: from the box over the yoke to the gun
    way = curve([(-186, 5, -14), (-186, 5, 46), (-150, 5, 92), (-92, 5, 92), (-34, 5, 58)], 10)
    sweep(way, flat(15, 80), 'gear', (0, 1, 0))
    for i in range(1, 10):
        f = frame(way[i], way[i] + (way[i + 1] - way[i - 1]), (0, 1, 0))
        ext(flat(21, 86), 'Z', -6, 6, 'barrel', 0, xf=f)


def lamp():
    lathe([(144, 14), (156, 13.5), (164, 9), (167, 0)], 'red', 'Z', (91, 150, 0), 10)


def broom():
    """Two short barrels in a frame of square pipe, with a lock that a rod works."""
    z = BORE
    for x in (-14, 14):
        lathe([(20, 0), (20, 13.4), (120, 12.6), (424, 11.8), (430, 11.4), (430, 9.2), (380, 9.2), (380, 0)], 'barrel', 'Y', (x, 0, z), 12)
    box((-3, 3), (30, 424), (z + 6, z + 13), 'barrel', 0)
    ext([(-31, z - 26), (31, z - 26), (31, z + 18), (22, z + 28), (-22, z + 28), (-31, z + 18)], 'Y', -120, 36, 'barrel', 0)
    box((-24, 24), (-112, -30), (z + 27, z + 34), 'bright', 0)   # the slide that throws the cases out
    box((29, 35), (-84, -14), (z - 8, z + 14), 'dark', 0)
    ext([(-32, z - 32), (32, z - 32), (32, z - 12), (24, z - 4), (-24, z - 4), (-32, z - 12)], 'Y', 196, 330, 'wood', 0)
    for y in (214, 306):                                         # hose clamps round the wood
        ext([(-34, z - 34), (34, z - 34), (34, z + 8), (26, z + 16), (-26, z + 16), (-34, z + 8)], 'Y', y, y + 13, 'galv', 0)
        box((24, 40), (y + 1, y + 12), (z + 6, z + 18), 'gear', 0)
    for x in (-44, 44):                                          # the frame
        box((x - 6, x + 6), (180, 400), (z - 6, z + 6), 'olive', 0)
    ext([(-50, z - 20), (50, z - 20), (50, z + 20), (-50, z + 20)], 'Y', 392, 402, 'olive', 0)
    cyl('Y', (0, 0, z + 2), 9, -184, -118, 'bright', 1, 8)
    box((-16, 16), (-186, -150), (z - 14, z + 18), 'galv', 0)


def rifle():
    """The marksman rifle from far away, in the axes of tur_pitch: the scope of the real one has too many small faces for a far level."""
    z = BORE
    for a0, a1, r, h in ((90, 725, 9, z), (-330, 60, 17, z + 66)):
        lathe([(a0, 0), (a0, r), (a1, r), (a1, 0)], 'barrel', 'Y', (0, 0, h), 6)
    box((-22, 22), (-245, 70), (z - 34, z + 26), 'barrel', 0)
    box((-22, 22), (70, 340), (z - 26, z + 28), 'barrel', 0)
    box((-14, 12), (-60, 38), (z - 140, z - 30), 'barrel', 0)
    ext([(-190, z - 120), (-150, z - 120), (-140, z - 30), (-200, z - 30)], 'X', -14, 14, 'barrel', 0)
    box((-5, 5), (-120, -60), (z + 20, z + 56), 'barrel', 0)


def patch():
    """A piece of gun steel: the far guns have its colour."""
    box((-20, 20), (-20, 20), (0, 1), 'barrel', 0)


# ----------------------------------------------------------------------------- the guns of the game

def read_flat(path):
    data = open(path, 'rb').read()
    size = struct.unpack('<I', data[12:16])[0]
    doc, start = json.loads(data[20:20 + size]), 28 + size

    def run(i, n, kind='<f4'):
        at, count = doc['runs'][str(i)]
        return np.frombuffer(data, kind, count * n, start + at).reshape(count, n)
    return doc, run


def drop_small(bm, least):
    """Away with the screws and pins: the loose pieces that are smaller than `least` m."""
    left = set(bm.verts)
    while left:
        todo = [left.pop()]
        piece = []
        while todo:
            v = todo.pop()
            piece.append(v)
            for e in v.link_edges:
                w = e.other_vert(v)
                if w in left:
                    left.discard(w)
                    todo.append(w)
        size = max(max(v.co[i] for v in piece) - min(v.co[i] for v in piece) for i in range(3))
        if size < least:
            bmesh.ops.delete(bm, geom=piece, context='VERTS')


def reduce(ob, target, rough=False):
    """Fewer triangles; the seams of the UV stay, but not for a `rough` one: a scope has more seams than a far level has triangles."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    if rough:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0015)
        drop_small(bm, 0.035)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    have = len(bm.faces)
    bm.free()
    if have <= target:
        return ob
    md = ob.modifiers.new('less', 'DECIMATE')
    md.ratio, md.use_collapse_triangulate, md.delimit = target / have, True, set() if rough else {'UV'}
    apply(ob)
    return ob


def apply(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), depsgraph=dg)
    ob.modifiers.clear()
    old, ob.data = ob.data, me
    name = old.name
    bpy.data.meshes.remove(old)
    me.name = name
    me.validate()


def smooth(ob, deg=42):
    me = ob.data
    if me.has_custom_normals:
        with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob], mesh=me):
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(deg))
    md = ob.modifiers.new('wn', 'WEIGHTED_NORMAL')
    md.keep_sharp, md.weight = True, 60
    apply(ob)
    return ob


def gun(kind, folder):
    """The gun of the game in the axes of tur_pitch (m), its stock sawn off, with the UV of its own texture."""
    file, root, parts, cut, target, title = GUNS[kind]
    doc, run = read_flat(os.path.join(folder, file + '.glb'))
    top = next(n for n in doc['nodes'] if n['name'] == root)
    m = bpy.data.materials.new(title)
    obs = []
    for c in top['children']:
        node = doc['nodes'][c]
        if 'mesh' not in node or node['name'].removeprefix(root + '_') not in parts:
            continue
        p = doc['meshes'][node['mesh']]['primitives'][0]
        at, uv = run(p['attributes']['POSITION'], 3), run(p['attributes']['TEXCOORD_0'], 2)
        tris = run(p['indices'], 1, '<u4').reshape(-1, 3)[:, [0, 2, 1]]
        me = bpy.data.meshes.new(node['name'])
        me.from_pydata(np.stack([at[:, 0], -at[:, 2], at[:, 1]], 1).tolist(), [], tris.tolist())
        me.uv_layers.new(name='UVMap').data.foreach_set('uv', np.stack([uv[:, 0], 1 - uv[:, 1]], 1)[tris.ravel()].ravel())
        me.materials.append(m)
        ob = link(bpy.data.objects.new(node['name'], me))
        obs.append((ob, len(tris)))
    total = sum(n for _, n in obs)
    for ob, n in obs:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        got = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, cut / 1000, 0), plane_no=(0, -1, 0), clear_outer=True)
        edges = [e for e in got['geom_cut'] if isinstance(e, bmesh.types.BMEdge)]
        if edges:
            bmesh.ops.holes_fill(bm, edges=edges)
        # a gun of the hands has parts inside that nobody sees here
        bm.to_mesh(ob.data)
        bm.free()
        print(f'  {ob.name}: {n} -> {len(ob.data.polygons)} without the stock, {A["drop_hidden_m"](ob)} hidden', flush=True)
    left = sum(len(ob.data.polygons) for ob, _ in obs)
    for ob, _ in obs:
        reduce(ob, max(60, round(target * len(ob.data.polygons) / left)))
    ob = join([o for o, _ in obs], f'tur_gun_{kind}')
    ob.data.transform(Matrix.Translation((0, -GUN_Y / 1000, BORE / 1000)))
    smooth(ob)
    muzzle = next(doc['nodes'][c] for c in top['children'] if doc['nodes'][c].get('extras', {}).get('role') == 'muzzle')['translation']
    ob['muzzle'] = [0.0, -muzzle[2] - GUN_Y / 1000, muzzle[1] + BORE / 1000]
    return ob


def drop_hidden_m(ob):
    """drop_hidden works in mm."""
    ob.data.transform(Matrix.Scale(1000, 4))
    n = A['drop_hidden'](ob)
    ob.data.transform(Matrix.Scale(0.001, 4))
    return n


A['drop_hidden_m'] = drop_hidden_m


# ----------------------------------------------------------------------------- assembly

def copy(ob, xf=None, name=None):
    c = link(ob.copy())
    c.data = ob.data.copy()
    for k in list(c.keys()):
        del c[k]
    if xf is not None:
        c.data.transform(xf)
    if name:
        c.name = c.data.name = name
    return c


def join(obs, name):
    P['select_only'](obs, obs[0])
    if len(obs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = name
    return ob


def shift(v):
    return Matrix.Translation(Vector(v) / 1000)


def legs_of(one):
    return [copy(one, Matrix.Rotation(math.radians(120 * i), 4, 'Z') @ shift(HINGE)) for i in range(3)]


def tris(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def to_patch(ob, at):
    """All its UV in one point of the atlas."""
    n = len(ob.data.loops)
    ob.data.uv_layers[0].data.foreach_set('uv', np.tile(np.float32(at), n))


def empty(parent, role, at):
    e = link(bpy.data.objects.new(role, None))
    e.location = at
    e['role'] = role
    e.parent = parent


def shots(folder, by):
    """The three turrets as they stand, from the front at the left, from behind, and from 9 m."""
    os.makedirs(folder, exist_ok=True)
    sc = bpy.context.scene
    for ob in sc.objects:
        ob.hide_render = True
    sc.render.engine = 'CYCLES'
    sc.cycles.device, sc.cycles.samples, sc.cycles.use_denoising = P['cycles_device'](), 48, True
    sc.render.resolution_x, sc.render.resolution_y = 1500, 1100
    sc.world.use_nodes = True
    bg = next(n for n in sc.world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs[0].default_value, bg.inputs[1].default_value = (0.55, 0.62, 0.72, 1), 0.7
    sun = link(bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')))
    sun.data.energy, sun.data.angle, sun.rotation_euler = 3.2, 0.03, (0.85, 0.1, 2.3)
    floor = bpy.data.meshes.new('floor')
    floor.from_pydata([(-9, -9, 0), (9, -9, 0), (9, 9, 0), (-9, 9, 0)], [], [(0, 1, 2, 3)])
    link(bpy.data.objects.new('floor', floor))
    cam = link(bpy.data.objects.new('cam', bpy.data.cameras.new('cam')))
    sc.camera, cam.data.lens = cam, 50
    head = shift((0, 0, TOP))
    up = head @ shift((0, 0, AXIS))

    def stand(level, kind, x, turn=0.0):
        t = Matrix.Translation((x, 0, 0))
        r = Matrix.Rotation(turn, 4, 'Z')
        if level == 2:
            rows = [('far_base', t), (f'far_{kind}', t @ head @ r)]
        else:
            s = '_1' if level else ''
            rows = [('tur_base' + s, t), ('tur_head' + s, t @ head @ r), ('tur_pitch' + s, t @ r @ up), (f'tur_gun_{kind}' + s, t @ r @ up), ('tur_lamp', t @ r @ up)]
        out = []
        for name, xf in rows:
            c = link(by[name].copy())
            c.parent, c.hide_render = None, False
            c.matrix_world = xf
            out.append(c)
        return out

    def take(name, eye, at):
        cam.location = eye
        cam.rotation_euler = (Vector(at) - Vector(eye)).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(folder, name + '.png')
        bpy.ops.render.render(write_still=True)
    for level in range(3):
        made = [c for i, k in enumerate(('mg', 'broom', 'mk')) for c in stand(level, k, 1.5 * i - 1.5, 0.35)]
        take(f'front_{level}', (-2.6, 5.0, 2.0), (0, 0, 0.72))
        if level == 0:
            take('back', (2.8, -4.6, 2.1), (0, 0, 0.72))
            for i, k in enumerate(('mg', 'broom', 'mk')):
                x = 1.5 * i - 1.5
                take(f'near_{k}', (x - 1.25, 1.15, 1.75), (x - 0.02, 0.0, 1.12))
                take(f'right_{k}', (x + 1.15, 0.9, 1.55), (x + 0.02, 0.0, 1.1))
            take('feet', (-3.0, 1.6, 1.0), (-1.5, 0.0, 0.45))
        for c in made:
            bpy.data.objects.remove(c, do_unlink=True)


def main():
    a = argparse.ArgumentParser()
    a.add_argument('--guns', required=True)
    a.add_argument('--shots')
    a.add_argument('--fast', action='store_true')
    o = a.parse_args(sys.argv[sys.argv.index('--') + 1:])
    t0 = time.time()
    P['clear_scene']()
    P['FAST'] = o.fast
    sc = bpy.context.scene
    if sc.world is None:
        sc.world = bpy.data.worlds.new('World')
    by = {}
    for make in (hub, leg, yaw, lid, pitch, lamp, broom, patch, rifle):
        make()
        name = {'broom': 'tur_gun_broom'}.get(make.__name__, f'tur_{make.__name__}')
        by[name] = finish(name, 'part')
        del by[name]['role']
    leg(light=True)
    by['light_leg'] = finish('light_leg', 'part')
    own = list(by.values())
    A['unwrap'](own)
    # one copy of all for the bake, the parts beside each other: they must not darken each other
    copies = []
    for i, ob in enumerate(own):
        c = copy(ob)
        c.location.x = 1.5 * i
        copies.append(c)
    bpy.context.view_layer.update()
    one = join(copies, 'bake')
    paths = P['bake'](one, 'turrets', (512, 512, 256) if o.fast else (1024, 512, 1024))
    bpy.data.objects.remove(one, do_unlink=True)
    m = P['export_material']('turret', paths)
    for ob in own:
        ob.data.materials.clear()
        ob.data.materials.append(m)
        ob.data.polygons.foreach_set('material_index', [0] * len(ob.data.polygons))
    uv = np.empty(2 * len(by['tur_patch'].data.loops), np.float32)
    by['tur_patch'].data.uv_layers[0].data.foreach_get('uv', uv)
    top = max(by['tur_patch'].data.polygons, key=lambda p: p.area)
    steel = uv.reshape(-1, 2)[list(top.loop_indices)].mean(0)

    by['tur_gun_mg'], by['tur_gun_mk'] = gun('mg', o.guns), gun('mk', o.guns)
    by['tur_base'] = join([copy(by['tur_hub'])] + legs_of(by['tur_leg']), 'tur_base')
    by['tur_head'] = join([copy(by['tur_yaw']), copy(by['tur_lid'], shift(LID))], 'tur_head')
    # the middle level
    for name, n in (('tur_base', 620), ('tur_head', 560), ('tur_pitch', 420), ('tur_gun_mg', 780), ('tur_gun_mk', 700), ('tur_gun_broom', 260)):
        by[name + '_1'] = smooth(reduce(copy(by[name], name=name + '_1'), n, name == 'tur_gun_mk'), 50)
    # far away: a light tripod, and the head with its gun in one mesh
    by['far_base'] = join([reduce(copy(by['tur_hub']), 96)] + legs_of(by['light_leg']), 'far_base')
    for kind in ('mg', 'broom', 'mk'):
        body = copy(by['tur_rifle' if kind == 'mk' else f'tur_gun_{kind}'])
        body.data.materials.clear()
        body.data.materials.append(m)
        if kind != 'broom':
            to_patch(body, steel)
        parts = [reduce(copy(by['tur_head']), 190), reduce(copy(by['tur_pitch'], shift((0, 0, AXIS))), 130)]
        body = reduce(body, 190)
        body.data.transform(shift((0, 0, AXIS)))
        by[f'far_{kind}'] = smooth(join(parts + [body], f'far_{kind}'), 60)
    for name in ('tur_patch', 'tur_rifle', 'light_leg'):
        bpy.data.objects.remove(by.pop(name), do_unlink=True)

    flip = lambda p: [round(p[0], 4), round(p[2], 4), round(-p[1], 4)]      # to the axes of the game
    pivot = {'tur_leg': Vector(HINGE) / 1000, 'tur_yaw': Vector((0, 0, TOP)) / 1000, 'tur_head': Vector((0, 0, TOP)) / 1000, 'tur_lid': Vector(LID) / 1000, 'tur_pitch': Vector((0, 0, AXIS)) / 1000}
    for name, at in pivot.items():
        by[name]['at'] = flip(at)
    empty(by['tur_pitch'], 'laser', (0.112, 0.236, 0.038))
    empty(by['tur_pitch'], 'lamp', (0.091, 0.150, 0.160))
    empty(by['tur_pitch'], 'eye', (0.091, 0.226, 0.097))
    empty(by['tur_head'], 'label', (-0.2724, 0.0, 0.226))
    for kind in ('mg', 'mk'):
        empty(by[f'tur_gun_{kind}'], 'muzzle', by[f'tur_gun_{kind}']['muzzle'])
        del by[f'tur_gun_{kind}']['muzzle']
        empty(by[f'tur_gun_{kind}'], 'case', (0.045, -0.06, BORE / 1000))
    empty(by['tur_gun_broom'], 'muzzle', (0, 0.430, BORE / 1000))
    empty(by['tur_gun_broom'], 'case', (0.045, -0.05, BORE / 1000))

    print('\nmesh                 triangles   size (m)')
    for name, ob in by.items():
        d = ob.dimensions
        print(f'{name:20s} {tris(ob):9d}   {d.x:.3f} x {d.y:.3f} x {d.z:.3f}')
    bad = []
    for kind in ('mg', 'broom', 'mk'):
        rows = [sum(tris(by[n]) for n in ('tur_base', 'tur_head', 'tur_pitch', 'tur_lamp', f'tur_gun_{kind}')),
                sum(tris(by[n]) for n in ('tur_base_1', 'tur_head_1', 'tur_pitch_1', 'tur_lamp', f'tur_gun_{kind}_1')), sum(tris(by[n]) for n in ('far_base', f'far_{kind}'))]
        print(f'{kind:8s} {rows} of {LIMITS}')
        bad += [f'{kind}: {n} triangles in level {i}' for i, n in enumerate(rows) if n > LIMITS[i]]
    wide = by['tur_base'].dimensions.x
    if not 1.0 <= wide <= 1.16:
        bad.append(f'the feet are {wide:.2f} m wide')
    if o.shots:
        shots(o.shots, by)
    path = os.path.join(ROOT, 'data', 'glb', 'turrets.glb')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    keep = set(by.values()) | {c for ob in by.values() for c in ob.children}
    for ob in list(sc.objects):
        if ob not in keep:
            bpy.data.objects.remove(ob, do_unlink=True)
    for ob in keep:
        ob.hide_render = False
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_extras=True, export_yup=True, export_apply=False, export_animations=False, export_tangents=False, export_image_format='AUTO')
    print(f'{path}: {os.path.getsize(path) / 1e6:.2f} MB, done in {time.time() - t0:.0f} s', flush=True)
    for b in bad:
        print('BAD', b)
    if bad:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
