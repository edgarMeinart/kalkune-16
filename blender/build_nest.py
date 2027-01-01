"""Build the NSV-12.7 of the sandbag nest: data/glb/nest.glb.

Run headless:
    blender -b --factory-startup --python-exit-code 1 -P blender/build_nest.py -- [options]
    --shots <directory>     seven pictures of the assembled gun
    --fast                  small bakes with few samples

The code uses mm in Blender (+Y forward, +Z up). The GLB uses m in the game (-Z forward).
Each root is one mesh at its pivot. The extra at gives the pivot in its parent, in game axes.
    nest_mount     stands on the ground, with two cans
    nest_cradle   turns on the mount, with the shield
    nest_gun      turns in the fork, on the bore axis
    nest_lid      opens up round X at its front hinge
    nest_bolt     slides back 0.18 m along game +Z
    nest_box, nest_belt   parts of nest_gun
The empties of nest_gun have a role: muzzle, case, eye, grip_l or grip_r.
From 9 m use the three roots with _1. From 25 m use far_nest_mount and far_nest_top.
All levels use one atlas and one material, nest.
"""
import argparse
import math
import os
import sys
import tempfile
import time

import bpy
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_A = os.path.join(ROOT, 'blender', 'build_attachments.py')
A = {'__file__': _A, '__name__': 'k16attach'}
with open(_A) as src:
    exec(compile(src.read(), _A, 'exec'), A)
P, OUT = A['P'], A['OUT']
box, ext, lathe, finish, link, cbox, ccyl = (A[k] for k in ('box', 'ext', 'lathe', 'finish', 'link', 'cbox', 'ccyl'))

LIMITS = (16000, 5000, 900)
AT = dict(mount=(0, 0, 0), cradle=(0, 0, 1180), gun=(0, 0, 100),
          lid=(0, -75, 58), bolt=(62, -157, -6), box=(-185, -211, -6), belt=(-204, -211, -3))
ROLES = dict(muzzle=(0, 1040, 0), case=(72, -63, 12), eye=(0, -560, 118),
             grip_l=(-95, -501, -4), grip_r=(95, -501, -4))
SIDES = (-1, 1)

# ----------------------------------------------------------------------------- materials (bake sources)

STEEL = (0.30, 0.29, 0.28)
# name: colour, roughness, metallic, wear at the edges, colour under the paint, metallic of it, rust 0..1, grain (mm), dents (mm)
MATS = {
    'iron': ((0.070, 0.064, 0.060), 0.60, 0.75, 0.55, STEEL, 1.0, 0.80, 0.10, 0.0),
    'weld': ((0.120, 0.105, 0.095), 0.48, 0.85, 0.30, STEEL, 1.0, 0.45, 0.35, 0.0),
    'olive': ((0.072, 0.082, 0.040), 0.62, 0.0, 0.80, STEEL, 1.0, 0.44, 0.05, 0.35),
    'gear': ((0.130, 0.122, 0.112), 0.38, 0.95, 0.80, (0.46, 0.45, 0.43), 1.0, 0.36, 0.04, 0.0),
    'red': ((0.330, 0.018, 0.012), 0.48, 0.0, 0.50, STEEL, 1.0, 0.10, 0.04, 0.0),
    'cream': ((0.560, 0.520, 0.400), 0.66, 0.0, 0.85, (0.072, 0.082, 0.040), 0.0, 0.10, 0.05, 0.0),
    'barrel': ((0.042, 0.047, 0.053), 0.44, 0.79, 0.67, STEEL, 1.0, 0.10, 0.02, 0.0),
    'bright': ((0.420, 0.410, 0.400), 0.30, 1.0, 0.20, STEEL, 1.0, 0.10, 0.02, 0.0),
    'wood': ((0.200, 0.105, 0.045), 0.62, 0.0, 0.55, (0.30, 0.19, 0.10), 0.0, 0.0, 0.10, 0.0),
    'brass': ((0.480, 0.300, 0.095), 0.34, 1.0, 0.10, STEEL, 1.0, 0.0, 0.02, 0.0),
    'blue': ((0.036, 0.049, 0.080), 0.35, 0.86, 0.62, STEEL, 1.0, 0.0, 0.02, 0.0),
    'grip': ((0.020, 0.012, 0.010), 0.26, 0.0, 0.20, (0.084, 0.040, 0.024), 0.0, 0.0, 0.03, 0.0),
    'copper': ((0.45, 0.17, 0.065), 0.33, 0.92, 0.1, STEEL, 1.0, 0.0, 0.02, 0.0),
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
    if edge:
        chips = op('MAXIMUM', chips, op('MULTIPLY', ramp(mid, 0.32, 0.64), wear * 0.68))
    # rust: a wider zone round the chips, in the corners, and in large spots
    zone = op('ADD', op('MULTIPLY', ramp(chip, 0.05, 0.32), 0.62), op('ADD', op('MULTIPLY', corner, 0.40), op('MULTIPLY', ramp(big, 0.45, 0.75), 0.60)))
    rusty = op('MULTIPLY', ramp(op('MULTIPLY', zone, op('ADD', op('MULTIPLY', fine, 0.5), 0.75)), 1.02 - 0.95 * rust, 1.30 - 0.95 * rust), 1.0 if rust else 0.0)
    pale = tuple(min(1.0, c * 1.45) for c in base)
    col = mix(op('MULTIPLY', ramp(mid, 0.3, 0.75), 0.5), base, pale)
    if name == 'wood':
        stretch = N.new('ShaderNodeMapping')
        stretch.inputs['Scale'].default_value = (14, 1, 14)
        L.new(tc, stretch.inputs['Vector'])
        tc = stretch.outputs[0]
        col = mix(ramp(noise(21, 3), 0.32, 0.67), (0.058, 0.017, 0.008), (0.35, 0.132, 0.035))
    col = mix(chips, col, under)
    red_rust = mix(ramp(fine, 0.26, 0.72), (0.042, 0.018, 0.010), (0.25, 0.086, 0.026))
    col = mix(rusty, col, red_rust)
    dust = op('MULTIPLY', corner, 0.0 if name in ('grip', 'dark', 'brass', 'copper') else 0.35)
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


def rect(w, h):
    return [(x * w / 2, z * h / 2) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def circle(r, n):
    return [(r * math.cos(math.tau * i / n), r * math.sin(math.tau * i / n)) for i in range(n)]


def move(start, xf):
    for ob in OUT[start:]:
        ob.data.transform(xf)


def pin(axis, c, r, h, m='gear', n=6):
    s = 1 if h > 0 else -1
    lathe([(-s, 0), (-s, r), (h, r * 0.94), (h, 0)], m, axis, c, n)


def pair(s, a, b):
    return (a, b) if s > 0 else (-b, -a)


def can(level, y, angle):
    start = len(OUT)
    box((-75, 75), (-150, 150), (0, 210 if level == 2 else 193), 'olive', 0 if level else 4)
    if level == 2:
        box((-13, 13), (-58, 58), (205, 230), 'iron', 0)
    else:
        box((-78, 78), (-153, 153), (190, 210), 'olive', 0 if level else 2)
        ext([(-66, 208), (-57, 234), (57, 234), (66, 208), (53, 208), (48, 224),
             (-48, 224), (-53, 208)], 'X', -12, 12, 'iron', 0)
        box((-76, -73), (-88, 88), (82, 116), 'cream', 0)
        for s in SIDES:
            box((-22, 22), pair(s, 149, 160), (151, 204), 'iron', 0)
            if level == 0:
                pin('X', (-26, 157 * s, 180), 5, 52)
                box((-77, 77), pair(s, 103, 116), (16, 182), 'olive', 0)
                box((-21, 21), (58 * s - 8, 58 * s + 8), (209, 218), 'gear', 0)
        if level == 0:
            box((-77, 77), (-152, 152), (3, 14), 'olive', 0)
            for k in (-66, -53, -31, 32, 63):
                box((-77, -75.5), (k, k + 6), (86, 112), 'olive', 0)
    move(start, Matrix.Translation((-430, y, 0)) @ Matrix.Rotation(angle, 4, 'Z'))


def mount(level):
    n = (24, 12, 8)[level]
    lathe([(0, 0), (0, 210), (16, 210), (16, 0)], 'olive', 'Z', n=n)
    lathe([(12, 0), (12, 45), (1180, 45), (1180, 0)], 'olive', 'Z', n=n)
    for i in range(3):
        start = len(OUT)
        # Cut the tube ends parallel to the foot.
        pts = [(480 + 35 * x, 30 * y) for x, y in circle(1, (12, 8, 5)[level])]
        bm = A['ext_bm'](pts, 'Z', 9, 756)
        for v in bm.verts:
            if v.co.z > 700:
                v.co.x -= 440
        A['solid'](bm, 'olive')
        box((422, 538), (-54, 54), (0, 13), 'olive', 0 if level else 2)
        if level != 2:
            ext([(38, 15), (172, 15), (39, 201)], 'Y', -7, 7, 'olive', 0)
            ext([(40, 588), (115, 608), (41, 721)], 'Y', -9, 9, 'iron', 0)
            for s in SIDES:
                pin('Z', (513, s * 34, 13), 9, 8)
                pin('Z', (169, s * 55, 16), 11, 10)
                if level == 0:
                    bar((47, s * 9, 18), (155, s * 9, 18), circle(5, 5), 'weld')
                    bar((51, s * 10, 671), (84, s * 10, 617), circle(5, 5), 'weld')
        move(start, Matrix.Rotation(math.tau * i / 3, 4, 'Z'))
    if level != 2:
        for z, h, r in ((15, 32, 63), (733, 46, 60), (1082, 75, 61), (1155, 24, 76)):
            lathe([(z, 0), (z, r), (z + h, r), (z + h, 0)], 'iron', 'Z', n=n)
        box((50, 94), (-21, 21), (1098, 1146), 'olive', 0 if level else 2)
        pin('Y', (79, -19, 1122), 10, -31)
        bar((79, -43, 1122), (195, -65, 1070), circle(7, 8), 'gear')
        bar((161, -58.5, 1085), (213, -68, 1062), circle(13, 9), 'grip')
    can(level, -170, 0)
    can(level, 176, -0.16)


def shield(level, s):
    # The bend is in one sheet. Both edges meet the mitre.
    a = math.radians(18)
    wing = Matrix.Translation((s * 172, 330, 0)) @ Matrix.Rotation(-s * a, 4, 'Z')
    pts = [(s * 65, 326), (s * (172 - 4 * math.tan(a / 2)), 326)]
    pts += [(v.x, v.y) for v in (wing @ Vector((s * 183, y, 0)) for y in (-4, 4))]
    pts += [(s * (172 + 4 * math.tan(a / 2)), 334), (s * 65, 334)]
    cuts = [A['cext']([(s * 109, 311), (s * 200, 221), (s * 200, 330), (s * 109, 330)],
                      'Y', -16, 16, xf=wing),
            A['cext']([(s * 57, 277), (s * 101, 321), (s * 57, 321)], 'Y', 310, 350)]
    if not level:
        # A shallow cup on the front and a blister on the back of each hit.
        hits = [(51, 190, 12), (80, 214, 8), (135, 95, 10)] if s < 0 else [(102, 156, 13), (43, 258, 9)]
        for x, z, r in hits:
            c = (s * x, 0, z)
            cuts.append(lathe([(-1, 0), (0, r * .48), (4.4, r), (9, r), (9, 0)], None, 'Y', c, 10, keep=False, xf=wing))
            lathe([(-2, 0), (-2, 1.2 * r), (-5, r), (-8, r * .45), (-8.5, 0)], 'olive', 'Y', c, 9, xf=wing)
            lathe([(-2.5, 0), (-2.5, r * .55), (0.45, r * .48), (-0.45, 0)], 'iron', 'Y', c, 9, xf=wing)
    ext(pts, 'Z', -10, 310, 'olive', 0 if level else 1.3, cuts=cuts)
    bar((s * 72, 26, 43), (s * 143, 328, 53), rect(20, 32), 'olive')
    if level != 2:
        box(pair(s, 109, 163), (312, 327), (12, 240), 'olive', 0 if level else 2)
        bar((s * 111, 190, 52), (s * 135, 319, 194), rect(13, 21), 'iron')
        for z in (31, 118, 218):
            pin('Y', (s * 135, 334, z), 11, 8)
            pin('Y', (s * 135, 312, z), 10, -9)
        if not level:
            for x in (110, 162):
                bar((s * x, 325, 17), (s * x, 325, 236), circle(4, 5), 'weld', (0, 1, 0))
            for z in (27, 119):
                pin('Y', (s * 88, 334, z), 8, 6)


def cradle(level):
    lathe([(-2, 0), (-2, 71), (11, 71), (11, 0)], 'gear', 'Z', n=(18, 12, 7)[level])
    box((-86, 86), (-53, 53), (9, 22), 'olive', 0 if level else 2)
    box((-104, 104), (319, 329), (-9, 19), 'olive', 0 if level else 1.5)
    for s in SIDES:
        cuts = [] if level else [ccyl('X', (0, y, 50), 13, -90, 90, 10) for y in (-23, 19)]
        ext([(-51, 19), (51, 19), (34, 115), (19, 134), (-19, 134), (-34, 115)],
            'X', *pair(s, 65, 79), 'olive', 0 if level else 1.4, cuts=cuts)
        pin('X', (s * 37, 0, 100), 22, s * 47, 'iron', (16, 10, 6)[level])
        if level != 2:
            pin('X', (s * 84, 0, 100), 14, s * 11)
        shield(level, s)
    if level == 2:
        return
    pin('Y', (0, -46, 14), 12, -48)
    bar((0, -84, 14), (-135, -151, -14), circle(7, 8), 'gear')
    bar((-104, -136, -8), (-154, -161, -18), circle(12, 8), 'grip')
    # The quadrant and its index.
    arc = [(r * math.cos(i * .14), 100 + r * math.sin(i * .14)) for r, steps in
           ((110, range(-10, 3)), (85, range(2, -11, -1))) for i in steps]
    ext(arc, 'X', 85, 95, 'gear', 0)
    bar((75, 23, 28), (90, 49, 16), rect(14, 16), 'iron')
    bar((85, 0, 100), (93, 101, 100), rect(10, 17), 'iron')
    pin('X', (95, 98, 100), 9, 18)
    if not level:
        for i in range(-9, 3):
            a = i * .14
            bar((95, 88 * math.cos(a), 100 + 88 * math.sin(a)),
                (95, 103 * math.cos(a), 100 + 103 * math.sin(a)), rect(1.7, 2), 'iron', (1, 0, 0))


def barrel(level):
    n = (24, 12, 7)[level]
    lathe([(-60, 0), (-60, 23), (813, 18), (813, 0)], 'barrel', n=n)
    lathe([(811, 0), (811, 18), (935, 18), (935, 0)], 'blue', n=n)
    if level == 2:
        lathe([(926, 0), (926, 20), (1040, 36), (1040, 0)], 'barrel', n=n)
    else:
        cuts = []
        if not level:
            for i in range(3):
                cuts.append(cbox((-4, 4), (967, 1026), (-42, 42), Matrix.Rotation(i * math.pi / 3, 4, 'Y')))
        lathe([(927, 0), (927, 23), (949, 23), (1034, 35), (1040, 35), (1040, 30),
               (951, 14), (941, 7), (941, 0)], 'blue', n=n, black=(5, 6, 7), cuts=cuts)
        for y, h, r in ((-40, 59, 33), (28, 12, 26), (566, 24, 23), (903, 12, 21)):
            lathe([(y, 0), (y, r), (y + h, r), (y + h, 0)], 'barrel', n=n)
    pin('Y', (0, -40, -48), 14, 640, 'barrel', (14, 9, 5)[level])
    ext([(544, -55), (592, -55), (587, 11), (557, 11)], 'X', -16, 16, 'barrel', 0 if level else 2)
    if level != 2:
        for y in (16, 60, 528, 588):
            pin('Y', (0, y, -48), 17, 15, 'gear', 12)
        pin('Y', (0, 602, -48), 11, 13)
        pin('X', (15, 569, -26), 8, 8)
    if not level:
        # The folded handle is clear of the sight line.
        for y in (45, 202):
            bar((-12, y, 8), (-45, y, 71), rect(13, 9), 'gear', (0, 1, 0))
            pin('X', (-16, y, 10), 8, -14)
        lathe([(40, 0), (40, 10), (207, 10), (207, 0)], 'iron', c=(-45, 0, 70), n=10)
        lathe([(54, 0), (54, 14), (64, 16), (182, 16), (193, 14), (193, 0)], 'wood', c=(-45, 0, 70), n=14)
    elif level == 1:
        for y in (52, 191):
            bar((-12, y, 7), (-45, y, 71), rect(13, 9), 'gear', (0, 1, 0))
        pin('Y', (-45, 46, 70), 15, 151, 'wood', 8)


def sights(level):
    ext([(119, 8), (178, 8), (166, 42), (157, 97), (136, 97), (134, 43)],
        'X', -12, 12, 'barrel', 0 if level else 1.6)
    if level == 2:
        box((-14, 14), (134, 157), (93, 123), 'barrel', 0)
        box((-17, 17), (-425, -331), (51, 117), 'barrel', 0)
        return
    if level == 1:
        lathe([(136, 18), (157, 18), (157, 14), (136, 14)], 'barrel', c=(0, 0, 118), n=10, closed=True)
        box((-4, 4), (140, 153), (94, 118), 'iron', 0)
        box((-17, 17), (-425, -331), (51, 108), 'barrel', 0)
        box((-19, 19), (-431, -421), (106, 122), 'barrel', 0)
        return
    pin('Y', (0, 124, 0), 27, 44, 'barrel', 16)
    pin('X', (-17, 147, 30), 6, 34)
    # Front hood and post. The tip is on the bore centre line in plan.
    lathe([(136, 18), (157, 18), (157, 15), (136, 15)], 'barrel', c=(0, 0, 118), n=20, closed=True)
    box((-9, 9), (139, 154), (95, 105), 'barrel', 1)
    lathe([(104, 0), (104, 3.6), (109, 3.6), (109, 1.45), (118, 1.45), (118, 0)],
          'iron', 'Z', (0, 146, 0), 8)
    # Rear ramp, tangent leaf, sliding collar and notch.
    ext([(-428, 51), (-322, 51), (-322, 97), (-352, 97), (-411, 86), (-428, 86)],
        'X', -18, 18, 'barrel', 1.5)
    for s in SIDES:
        ext([(-422, 82), (-326, 90), (-326, 109), (-363, 108), (-422, 96)],
            'X', *pair(s, 12, 17), 'gear', .7)
    box((-13, 13), (-430, -323), (104, 111), 'barrel', .8)
    pin('X', (-21, -337, 105), 5, 42, 'gear', 10)
    box((-22, 22), (-393, -380), (96, 114), 'gear', 1.4)
    ext([(-19, 107), (19, 107), (19, 124), (3, 124), (2, 118), (-2, 118), (-3, 124), (-19, 124)],
        'Y', -431, -424, 'barrel', .5)
    for s in SIDES:
        box(pair(s, 5, 13), (-431.4, -430), (119, 120.5), 'cream', 0)
        for i in range(8):
            y = -418 + i * 10
            if not -395 < y < -379:
                box(pair(s, 3 if i % 2 else 6, 11), (y, y + 1.3), (110, 111.45), 'cream', 0)
        for y in (-391, -388, -385, -382):
            box(pair(s, 21, 23), (y, y + 1.5), (99, 111), 'iron', 0)


def grips(level):
    box((-60, 60), (-469, -447), (-67, 59), 'barrel', 0 if level else 3)
    for s in SIDES:
        x = 95 * s
        for z in (-62, 54):
            ext([(s * 33, -460), (s * 57, -455), (s * 110, -484), (s * 111, -509),
                 (s * 81, -514), (s * 76, -495), (s * 34, -478)], 'Z', z - 7, z + 7, 'barrel', 0 if level else 2)
        if level:
            pin('Z', (x, -501, -57), 19, 106, 'grip', 9 if level == 1 else 5)
            continue
        lathe([(-56.5, 0), (-56.5, 17), (-53, 19), (-46, 19), (-42, 16), (-32, 16),
               (3, 18), (29, 17), (37, 16), (41, 19), (46, 19), (48.5, 17), (48.5, 0)],
              'grip', 'Z', (x, -501, 0), 16)
        for z, d in ((61, 1), (-69, -1)):
            pin('Z', (x, -501, z), 11, 4 * d, 'gear', 12)
            pin('Z', (x, -501, z + 4 * d), 7, 3 * d)
            pin('Y', (s * 43, -472, z - d * 14), 7, -9)
        for z in (-37, -31, -25, -19):
            lathe([(z, 15), (z, 17.5), (z + 2, 17.5), (z + 2, 15)], 'grip', 'Z',
                  (x, -501, 0), 12, closed=True)
    if level == 2:
        return
    pin('Y', (0, -467, -12), 31, -15, 'gear', 16)
    pin('Y', (0, -482, -12), 21, -6, 'barrel', 12)
    pin('Y', (0, -488, -12), 13, -5)
    box((-15, 15), (-489, -465), (15, 47), 'iron', 0 if level else 2)
    ext([(-471, 32), (-482, 25), (-506, 33), (-506, 48), (-494, 48)], 'X', -24, 24, 'gear', 0 if level else 2)
    if not level:
        pin('X', (-27, -479, 34), 5, 54, 'bright', 9)
        for x in range(-18, 19, 4):
            box((x - 1, x + 1), (-507, -505), (36, 45), 'barrel', 0)


def gun(level):
    barrel(level)
    # The trunnion block joins the receiver to the pins of the fork.
    ext([(-37, -37), (11, -37), (24, -23), (24, 23), (10, 32), (-37, 32)],
        'X', -44, 44, 'barrel', 0 if level else 2.4)
    grips(level)
    sights(level)
    box((-55, 55), (-459, -29), (-65, 27), 'barrel', 0 if level else 3.5)
    for y0, y1 in ((-450, -309), (-102, -32)):
        box((-53, 53), (y0, y1), (23, 55), 'barrel', 0 if level else 3)
    if level == 2:
        return
    for s in SIDES:
        box(pair(s, 51, 61), (-440, -44), (-57, -43), 'gear', 0 if level else 1.5)
        for y in (-435, -360, -292, -124, -66):
            box(pair(s, 52, 59), (y, y + 14), (-48, 23 if s < 0 else -23), 'barrel', 0 if level else 1)
        if not level:
            for y in (-424, -369, -330, -291, -258, -135, -88, -52):
                pin('X', (54 * s, y, 15), 5, s * 6, 'gear', 8)
            for y in (-387, -76):
                pin('X', (60 * s, y, -50), 5, s * 5)
    # Bolt track and ejection chute.
    box((53, 59), (-404, -124), (-19, 6), 'dark', 0)
    for z in (-20, 7):
        box((54, 64), (-405, -125), (z - 3, z + 3), 'gear', 0 if level else .8)
    box((51, 74), (-120, -72), (8, 28), 'barrel', 0 if level else 2)
    lathe([(-122, 0), (-122, 16), (-63, 16), (-63, 12), (-114, 12), (-114, 0)],
          'barrel', 'Y', (72, 0, 12), 8 if level else 14, black=(3, 4))
    # Feed tray. The lips guide the links under the cover.
    box((-68, 61), (-302, -110), (24, 30), 'gear', 0 if level else 1)
    if not level:
        for y in (-295, -126):
            box((-71, 54), (y, y + 8), (28, 43), 'barrel', .8)
        for y in (-265, -206, -177):
            ext([(-10, 29), (32, 29), (29, 44), (16, 48), (13, 38), (3, 38)],
                'Y', y, y + 14, 'bright', 1)
            pin('Y', (23, y - 3, 36), 4, 20, 'iron', 8)
        box((37, 51), (-285, -124), (28, 48), 'barrel', 1)
        for s in SIDES:
            box(pair(s, 37, 51), (-89, -61), (52, 63), 'gear', 1)


def lid(level):
    if level:
        ext([(-57, 53), (57, 53), (57, 67), (42, 78), (-42, 78), (-57, 67)],
            'Y', -320, -74, 'barrel', 0)
        if level == 1:
            for s in SIDES:
                box(pair(s, 22, 36), (-293, -114), (77, 84), 'gear', 0)
            pin('X', (-59, -75, 58), 8, 118, 'gear', 8)
        return
    ext([(-57, 55), (-57, 68), (-42, 80), (42, 80), (57, 68), (57, 48),
         (50, 48), (50, 64), (39, 73), (-39, 73), (-50, 64), (-50, 55)],
        'Y', -317, -85, 'barrel', 1.4)
    for y in (-316, -101):
        box((-50, 50), (y, y + 15), (50, 71), 'barrel', 1.7)
    for s in SIDES:
        box(pair(s, 23, 35), (-291, -116), (78, 84), 'barrel', 2)
        for y in (-298, -143, -111):
            pin('Z', (s * 16, y, 80), 4, 2, 'gear', 9)
        for y in (-278, -250, -166, -138):
            pin('X', (s * 57, y, 60), 4.5, 3 * s, 'gear', 8)
    box((-23, 23), (-98, -71), (54, 74), 'barrel', 1.5)
    pin('X', (-55, -75, 58), 7, 110, 'gear', 14)
    pin('X', (-33, -75, 58), 10, 66, 'barrel', 14)
    box((-19, 19), (-330, -296), (67, 83), 'gear', 2)
    for y in range(-325, -302, 5):
        box((-15, 15), (y, y + 2), (82, 84), 'iron', 0)
    # The roller and lever show when the cover opens.
    box((-14, 11), (-277, -124), (62, 75), 'iron', 1)
    for y in (-251, -162):
        pin('X', (-23, y, 62), 8, 48, 'gear', 12)


def bolt(level):
    box((57, 68), (-192, -132), (-18, 5), 'gear', 0 if level else 1.6)
    if level:
        pin('X', (64, -157, -6), 10, 69, 'iron', 7)
        return
    lathe([(64, 0), (64, 10), (77, 9), (82, 6), (107, 6), (110, 11), (129, 12),
           (133, 9), (133, 0)], 'gear', 'X', (0, -157, -6), 14)
    for x in (113, 118, 123):
        pin('X', (x, -157, -6), 12.5, 2, 'barrel', 12)


def ammo_box(level):
    box((-271, -99), (-308, -114), (-215, -6), 'olive', 0 if level else 2,
        cuts=[] if level else [cbox((-266, -104), (-303, -119), (-126, 4))])
    box((-275, -50), (-286, -136), (-222, -213), 'iron', 0)
    for y in (-276, -151):
        ext([(-121, -215), (-63, -218), (-49, -30), (-79, -31), (-87, -176)],
            'Y', y, y + 11, 'gear', 0 if level else 1)
    # The cover folds back over the outer wall.
    xf = Matrix.Translation((-271, -211, -8)) @ Matrix.Rotation(.15, 4, 'Y')
    box((-9, 1), (-99, 99), (-176, 1), 'olive', 0 if level else 1.6, xf=xf)
    if level == 2:
        return
    pin('Y', (-273, -293, -9), 7, 167, 'gear', 8)
    for y in (-308, -114):
        for z in (-171, -64):
            box((-251, -119), (y - 4, y + 4), (z, z + 13), 'olive', 0 if level else 2)
    if not level:
        for i in range(6):
            pin('Y', (-246 + 24 * i, -286, -125), 10, 146, 'brass', 7)
        box((-236, -132), (-310, -306), (-133, -103), 'cream', 0)
        for x in (-237, -179, -166, -141):
            box((x, x + 5), (-311, -309), (-131, -105), 'olive', 0)
        box((-211, -161), (-320, -306), (-49, -14), 'gear', 1)
        pin('X', (-215, -319, -25), 6, 58)
        for y in (-68, 63):
            box((-14, -7), (y, y + 12), (-154, -21), 'olive', 1, xf=xf)
        box((-20, -8), (-22, 22), (-177, -151), 'gear', 1, xf=xf)


def belt(level):
    path = [(-204, -3), (-201, 22), (-190, 45), (-170, 61), (-145, 66), (-120, 63),
            (-95, 55), (-70, 44), (-45, 41)]
    # Continuous link strip. The lower end goes down into the box.
    way = [Vector(v) for v in [(-204, -123)] + path]
    if level == 2:
        way = way[::2] + [way[-1]]
    sides = []
    for i, p in enumerate(way):
        dx, dz = (way[min(len(way) - 1, i + 1)] - way[max(0, i - 1)]).normalized()
        w = Vector((-dz, dx)) * (10 if level == 2 else 6)
        sides.append((p - w, p + w))
    outline = [a for a, _ in sides] + [b for _, b in reversed(sides)]
    if level == 2:
        ext(outline, 'Y', -275, -148, 'brass', 0)
        return
    ext(outline, 'Y', -245, -210, 'gear', 0)
    for i, (x, z) in enumerate(path):
        c = (x, -211, z)
        if level:
            lathe([(-73, 0), (-73, 10), (18, 9.5), (32, 6), (50, 6), (73, 0)], 'brass', 'Y', c, 7)
            pin('Y', (x, -250, z), 12, 35, 'barrel', 7)
        else:
            profile = [(-74, 0), (-74, 10), (-70, 10), (-69, 8.6), (-66, 8.6), (-65, 10),
                       (16, 9.5), (24, 7.1), (34, 7.1), (34, 6.4), (50, 6.4),
                       (56, 5.7), (60, 5), (71, 1.5), (73, 0)]
            ob = lathe(profile, 'brass', 'Y', c, 9)
            # One shell, with a copper jacket, a paint band and a black tip.
            for m in ('copper', 'olive' if i % 3 == 0 else 'red', 'dark'):
                ob.data.materials.append(A['mat'](m))
            for f in ob.data.polygons:
                k = f.index // 9
                f.material_index = 4 if k >= 12 else 3 if k == 11 else 2 if k >= 9 else 0
            pin('Y', (x, -285, z), 3.8, -1, 'copper', 7)
            for y in (-254, -218):
                pin('Y', (x, y, z), 12, 14, 'barrel', 9)


def meshes():
    by = {}
    levels = [[], [], []]

    def part(level, name, at, origin):
        ob = finish(name, 'part')
        del ob['role']
        ob.data.transform(Matrix.Translation(-Vector(origin) / 1000))
        x, y, z = at
        ob['at'] = [x / 1000, z / 1000, -y / 1000]
        by[name] = ob
        levels[level].append(name)
        print(f'{name:20s} {sum(len(f.vertices) - 2 for f in ob.data.polygons):6d} triangles', flush=True)

    for level in range(3):
        suffix = '_1' if level == 1 else ''
        mount(level)
        part(level, 'far_nest_mount' if level == 2 else 'nest_mount' + suffix, AT['mount'], AT['mount'])
        cradle(level)
        if level != 2:
            part(level, 'nest_cradle' + suffix, AT['cradle'], AT['mount'])
        start = len(OUT)
        gun(level)
        if level == 0:
            part(0, 'nest_gun', AT['gun'], AT['mount'])
        for key, make in (('lid', lid), ('bolt', bolt), ('box', ammo_box), ('belt', belt)):
            make(level)
            if level == 0:
                part(0, 'nest_' + key, AT[key], AT[key])
        if level == 1:
            part(1, 'nest_gun_1', AT['gun'], AT['mount'])
        if level == 2:
            move(start, Matrix.Translation(AT['gun']))
            part(2, 'far_nest_top', AT['cradle'], AT['mount'])
    for i, names in enumerate(levels):
        count = sum(len(by[name].data.loop_triangles) for name in names)
        print(f'Level {i}: {count} of {LIMITS[i]}', flush=True)
        assert count <= LIMITS[i], (i, count)
    bpy.context.view_layer.update()
    gun_y = [v.co.y for v in by['nest_gun'].data.vertices]
    assert abs(max(gun_y) - 1.04) < .0001 and abs(min(gun_y) + .52) < .001
    assert abs(by['nest_mount'].dimensions.z - 1.18) < .001
    return by, levels


def atlas(by, levels, fast):
    # Give more pixels to the surfaces near the eye.
    scales = dict(nest_mount=.52, nest_cradle=.9, nest_box=1.1, nest_belt=1.8)
    scales.update(dict.fromkeys(levels[1], .36))
    scales.update(dict.fromkeys(levels[2], .21))
    charts = A['charts']
    A['charts'] = lambda ob: [(loops, xy * scales.get(ob.name, 1.8)) for loops, xy in charts(ob)]
    A['unwrap'](by.values())
    A['charts'] = charts

    # Bake the parts apart so that moving parts do not cast permanent shadows.
    copies = []
    for i, ob in enumerate(by.values()):
        c = link(ob.copy())
        c.data = ob.data.copy()
        c.location.x = 2 * i
        copies.append(c)
    bpy.context.view_layer.update()
    P['select_only'](copies, copies[0])
    bpy.ops.object.join()
    one = copies[0]
    paths = P['bake'](one, 'nest', (512, 512, 256) if fast else (2048, 2048, 1024))
    bpy.data.objects.remove(one, do_unlink=True)
    material = P['export_material']('nest', paths)
    for ob in by.values():
        ob.data.materials.clear()
        ob.data.materials.append(material)
        ob.data.polygons.foreach_set('material_index', [0] * len(ob.data.polygons))


def shots(folder, by, levels):
    os.makedirs(folder, exist_ok=True)
    sc = bpy.context.scene
    for ob in sc.objects:
        ob.hide_render = True
    sc.render.engine = 'CYCLES'
    sc.cycles.device, sc.cycles.samples, sc.cycles.use_denoising = 'CPU', 32, True
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1400, 900, 100
    sc.render.image_settings.file_format = 'PNG'
    sc.world.use_nodes = True
    bg = next(n for n in sc.world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs[0].default_value, bg.inputs[1].default_value = (.58, .69, .85, 1), .78
    sun = link(bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')))
    sun.data.energy, sun.data.angle, sun.rotation_euler = 3.2, .14, (.88, 0, -.77)
    sun.data.color = (1, .9, .76)
    floor = bpy.data.meshes.new('floor')
    floor.from_pydata([(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [], [(0, 1, 2, 3)])
    link(bpy.data.objects.new('floor', floor))
    mat = bpy.data.materials.new('floor')
    mat.diffuse_color = (.19, .21, .24, 1)
    floor.materials.append(mat)
    cam = link(bpy.data.objects.new('cam', bpy.data.cameras.new('cam')))
    sc.camera = cam
    cam.data.clip_start = .01

    def stand(level, x, turn=0):
        pos = []
        rot = Matrix.Rotation(turn, 4, 'Z')
        for i, name in enumerate(levels[level]):
            ob = by[name]
            u, h, v = ob['at']
            at = Vector((u, -v, h))
            if i:
                at += pos[min(i - 1, 2)]
            pos.append(at)
            c = link(ob.copy())
            c.hide_render = False
            c.matrix_world = Matrix.Translation((x, 0, 0)) @ rot @ Matrix.Translation(at)
            yield c

    def take(name, eye, at, lens):
        cam.data.lens = lens
        cam.location = eye
        cam.rotation_euler = (Vector(at) - Vector(eye)).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(folder, name + '.png')
        bpy.ops.render.render(write_still=True)

    made = list(stand(0, 0))
    take('back', (0, -.95, 1.62), (0, 0, 1.21), 27)
    take('receiver', (-.59, -.60, 1.82), (-.078, -.23, 1.30), 43)
    take('grips', (.15, -.96, 1.48), (0, -.46, 1.29), 52)
    take('front', (1.92, 3.85, 1.96), (0, .13, .85), 50)
    take('right', (4.1, -.82, 1.93), (0, .18, .83), 50)
    take('left', (-3.95, .75, 1.97), (0, .16, .83), 48)
    for c in made:
        bpy.data.objects.remove(c, do_unlink=True)
    made = [c for i in range(3) for c in stand(i, (i - 1) * 1.72, -.82)]
    take('levels', (0, -7, 2.67), (0, 0, .81), 48)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--shots')
    parser.add_argument('--fast', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    t0 = time.time()
    P['clear_scene']()
    P['FAST'] = args.fast
    sc = bpy.context.scene
    sc.world = bpy.data.worlds.new('World')
    by, levels = meshes()
    with tempfile.TemporaryDirectory() as folder:
        P['TEX'] = folder
        atlas(by, levels, args.fast)
        for role, at in ROLES.items():
            ob = link(bpy.data.objects.new(role, None))
            ob.parent = by['nest_gun']
            ob.location = Vector(at) / 1000
            ob['role'] = role
        path = os.path.join(ROOT, 'data', 'glb', 'nest.glb')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        result = bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_extras=True,
                                          export_yup=True, export_apply=False, export_animations=False,
                                          export_tangents=False, export_image_format='AUTO')
        assert result == {'FINISHED'}
        print(f'{path}: {os.path.getsize(path) / 1e6:.2f} MB in {time.time() - t0:.0f} s', flush=True)
        if args.shots:
            shots(args.shots, by, levels)


if __name__ == '__main__':
    main()
