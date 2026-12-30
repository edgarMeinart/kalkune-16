"""A damp loading bay for the camera studies. All distances are metres.

The actor and the lights travel together. The floor, steelwork and leaves
stay in world space so they give a point of reference for each step.
"""
import math
from random import Random

import bpy
import numpy as np
from mathutils import Vector

from zombies import review


def material(name, tint, roughness=.6, glow=None):
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*tint, 1)
    bsdf.inputs['Roughness'].default_value = roughness
    if glow:
        bsdf.inputs['Emission Color'].default_value = (*glow, 1)
        bsdf.inputs['Emission Strength'].default_value = 1.
    return mat


def concrete():
    mat = material('Rain on old concrete', (.08, .09, .09))
    tree = mat.node_tree
    def connect(a, b):
        tree.links.new(a, b)

    def noise(scale, detail):
        tex = tree.nodes.new('ShaderNodeTexNoise')
        tex.inputs['Scale'].default_value = scale
        tex.inputs['Detail'].default_value = detail
        connect(point, tex.inputs['Vector'])
        return tex.outputs[0]

    def ramp(signal, a, b, dark, pale):
        r = tree.nodes.new('ShaderNodeValToRGB')
        connect(signal, r.inputs[0])
        for e, value, colour in zip(r.color_ramp.elements, (a, b), (dark, pale), strict=True):
            e.position = value
            e.color = (*colour, 1.)
        return r.outputs[0]

    point = tree.nodes.new('ShaderNodeNewGeometry').outputs['Position']

    def number(op, a, b):
        node = tree.nodes.new('ShaderNodeMath')
        node.operation = op
        for socket, source in zip(node.inputs, (a, b), strict=False):
            if isinstance(source, float):
                socket.default_value = source
            else:
                connect(source, socket)
        return node.outputs[0]

    surface = tree.nodes.get('Principled BSDF').inputs
    surface['Specular IOR Level'].default_value = .31
    # The moving feet pass over broken expansion joints. Soil collects
    # in the joint and the raised edges stay drier than the depressions.
    xyz = tree.nodes.new('ShaderNodeSeparateXYZ')
    connect(point, xyz.inputs[0])
    erode = number('MULTIPLY', noise(29., 3), .018)
    across = number('PINGPONG', number('ADD', xyz.outputs[0], 1.53), 1.53)
    along = number('PINGPONG', number('ADD', xyz.outputs[1], .61), 1.26)
    joint = number('SUBTRACT', number('MINIMUM', across, along), erode)
    fill = number('MINIMUM', 1., number('MAXIMUM', .0, number('MULTIPLY', joint, 145.)))
    base = number('MULTIPLY', noise(6.5, 6), fill)
    worn = number('MULTIPLY', base, number('ADD', .70, number('MULTIPLY', noise(157, 2), .60)))
    connect(ramp(worn, .20, .84, (.006, .009, .011), (.085, .087, .083)), surface['Base Color'])
    rough = number('ADD', noise(1.48, 5), number('MULTIPLY', noise(28., 3), .10))
    connect(ramp(rough, .395, .664, (.215,) * 3, (.715,) * 3), surface['Roughness'])
    grit = tree.nodes.new('ShaderNodeBump')
    grit.inputs['Strength'].default_value = .63
    grit.inputs['Distance'].default_value = .004
    relief = number('ADD', fill, number('MULTIPLY', noise(102, 3), .64))
    connect(relief, grit.inputs['Height'])
    connect(grit.outputs[0], surface['Normal'])
    return mat


class Batch:
    """Collect the static small pieces into one mesh."""
    def __init__(self):
        self.vertices, self.faces, self.slot, self.materials = [], [], [], []

    def add(self, mat, points, faces):
        if mat not in self.materials:
            self.materials.append(mat)
        self.slot.extend([self.materials.index(mat)] * len(faces))
        index = len(self.vertices)
        self.vertices.extend(points)
        self.faces.extend(tuple(index + i for i in f) for f in faces)

    def box(self, mat, centre, spans):
        x, y, z = centre
        a, b, c = (r / 2 for r in spans)
        self.add(mat, [(x + i*a, y + j*b, z + k*c) for k in (-1, 1)
                       for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))],
                 [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
                  (2, 3, 7, 6), (3, 0, 4, 7)])

    def beam(self, mat, start, end, size):
        a, b = Vector(start), Vector(end)
        along = (b - a).normalized()
        u = along.orthogonal().normalized() * (size * .5)
        v = along.cross(u)
        self.add(mat, [tuple(p + i*u + j*v) for p in (a, b)
                       for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))],
                 [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
                  (2, 3, 7, 6), (3, 0, 4, 7)])

    def build(self, title):
        mesh = bpy.data.meshes.new(title)
        mesh.from_pydata(self.vertices, [], self.faces)
        for mat in self.materials:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set('material_index', np.asarray(self.slot, np.int32))
        mesh.update()
        obj = bpy.data.objects.new(title, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


BIRCH_SHADES = [(.24, .060, .014), (.13, .046, .012), (.28, .14, .021), (.117, .11, .016), (.065, .018, .008)]
BIRCH = [(-.6, 0., .09), (-.34, -.011, .02), (-.3, .011, .02), (-.21, -.18, .035),
         (.063, -.245, .055), (.48, .0, .13), (.04, .23, .065), (-.21, .155, .04), (0., .0, .0)]
BIRCH_FACES = [(0, 1, 2), (1, 3, 4, 8), (8, 4, 5), (8, 5, 6), (2, 8, 6, 7)]


def leaves(batch, rng):
    litter = [material('Birch', c, .52) for c in BIRCH_SHADES]
    for _ in range(1450):
        x, y = rng.uniform(-5., 5.), rng.uniform(-26., 26.)
        if abs(x) < .57:
            continue
        a, size = rng.uniform(.0, math.tau), rng.uniform(.038, .103)
        sn, cs = math.sin(a), math.cos(a)
        # One folded blade. The taper, stem and lifted tip cast their own shadows.
        points = [(x + (u * cs - v * sn) * size, y + (u * sn + v * cs) * size, .0005 + w * size)
                  for u, v, w in BIRCH]
        batch.add(rng.choice(litter), points, BIRCH_FACES)


def shed():
    rng = Random(274)
    b = Batch()
    b.box(concrete(), (0, 0, -.10), (40, 100, .20))
    steel = material('Old iron', (.013, .020, .022), .46)
    paint = material('Faded ochre', (.223, .096, .022), .58)
    rust = material('Oxide red', (.119, .042, .022), .63)
    cast = material('Window sill', (.063, .056, .041))
    wall = material('Distant wall', (.038, .056, .064), glow=(.004, .011, .016))
    glass = [material('Frosted glass', (.02, .03, .038), glow=(.32*k, .66*k, k))
             for k in (.015, .034, .043, .048, .058, .069, .08, .11)]
    bulb = material('Sodium', (.23, .115, .061), glow=(7., 2.24, .45))
    night = material('Beyond the loading doors', (.02, .04, .05), glow=(.025, .058, .081))
    b.box(steel, (0, 0, 8.52), (19., 92., .15))
    for side in (-1, 1):
        for i in range(-12, 12):
            y = (i + .5) * 3.8
            x = side * 8.4
            # A steel I-section, with a fatter foot and a faded warning stripe.
            b.box(steel, (x, y, 4.12), (.52, .095, 8.24))
            for u in (-.26, .26):
                b.box(steel, (x + u, y, 4.12), (.062, .36, 8.24))
            b.box(cast, (x, y, .21), (.71, .55, .42))
            b.box(paint, (x - side*.298, y, .74), (.012, .35, .154))
            b.box(wall, (side * 8.85, y, .65), (.31, 3.8, 1.30))
            b.box(wall, (side * 8.85, y, 6.05), (.31, 3.8, 4.9))
            b.box(cast, (side * 8.74, y, 1.294), (.50, 3.8, .075))
            b.box(steel, (side * 8.74, y, 3.59), (.30, 3.8, .065))
            if i % 4 == (2 if side > 0 else 0):
                # A closed roller shutter.
                b.box(wall, (x + side*.45, y + 1.9, 2.45), (.10, 3.8, 2.27))
                for j in range(13):
                    b.box(steel, (x + side*.384, y + 1.9, 1.39 + j*.175), (.028, 3.8, .026))
            else:
                for z in (1.71, 2.45, 3.19):
                    for j in range(6):
                        pane = rng.choice(glass)
                        b.box(pane, (side * 8.9, y + (j + .5) * 3.8 / 6, z), (.04, .596, .705))
                if i % 3 == 0:
                    b.beam(steel, (x, y, 1.31), (x, y+3.8, 3.58), .083)
            # Service lines and roof braces. The posts and rail stay
            # behind the player and camera for the entire length of a run.
            for u in (3.99, 4.16):
                b.box(rust if u > 4. else steel, (side * 8., y, u), (.112, 3.8, .108))
            b.beam(steel, (x, y, 5.2), (0, y, 8.39), .20)
            b.box(steel, (x * .5, y, 6.83), (abs(x), .16, .12))
            if i % 3 == (1 if side < 0 else 0):
                b.box(steel, (side * 8.05, y, 1.85), (.18, .24, .51))
                b.box(bulb, (side * 7.95, y, 1.85), (.09, .12, .36))
            b.box(steel, (side * 6.6, y, .47), (.085, .085, .94))
            b.box(steel, (side * 6.6, y, .915), (.066, 3.8, .067))
            if i % 3 == 1:
                b.box(paint, (side * 6.6, y+1.15, .915), (.068, .57, .07))
            b.box(paint, (side * 2.86, y, .0008), (.082, 2.9, .001))
        # A strip of cold light behind each pair of half-open end doors.
        end = side * 43.
        b.box(night, (0., end + side*2., 4.), (18., .16, 8.5))
        for sign in (-1, 1):
            b.box(wall, (sign*5.25, end, 3.8), (6.6, .24, 7.6))
            for j in range(16):
                b.box(steel, (sign*5.25, end-side*.16, j*.38), (6.62, .08, .034))
            b.box(steel, (sign*1.94, end-side*.16, 3.8), (.2, .14, 7.6))
            for j in range(4):
                b.box(bulb, (sign * 6.52, end-side*.28, 1. + j*.35), (.099, .10, .088))
        b.box(steel, (0., end, 6.05), (17., .54, .52))
    leaves(b, rng)
    b.build('Loading bay')


def haze():
    """Catch the strip lights in the rafters without losing teeth or eyes."""
    bpy.ops.mesh.primitive_cube_add(size=2., location=(0., 0., 4.))
    obj = bpy.context.object
    obj.scale = (9., 48., 5.)
    mat = bpy.data.materials.new('Cold air')
    tree = mat.node_tree
    tree.nodes.clear()
    volume = tree.nodes.new('ShaderNodeVolumeScatter')
    volume.inputs['Color'].default_value = (.51, .76, .98, 1.)
    volume.inputs['Density'].default_value = .0013
    volume.inputs['Anisotropy'].default_value = .31
    tree.links.new(volume.outputs[0], tree.nodes.new('ShaderNodeOutputMaterial').inputs['Volume'])
    obj.data.materials.append(mat)


def setup(scene, height, samples, size):
    for obj in list(scene.objects):
        if obj.type == 'LIGHT' or (obj.type == 'MESH' and not obj.parent and obj.name.startswith('Plane')):
            bpy.data.objects.remove(obj, do_unlink=True)
    bg = scene.world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value = (.20, .34, .44, 1.)
    bg.inputs[1].default_value = .14
    scene.render.resolution_x = size
    scene.render.resolution_y = 5 * size // 4
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.volume_bounces = 1
    scene.render.use_motion_blur = False
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 2
    scene.cycles.sample_clamp_indirect = 4.
    scene.cycles.use_animated_seed = False
    scene.render.image_settings.compression = 10
    scene.render.filepath = ''
    cam = scene.camera.data
    cam.sensor_fit, cam.sensor_height, cam.sensor_width = 'VERTICAL', 36, 36
    cam.clip_start, cam.clip_end = .035, 130.
    cam.dof.use_dof = True
    cam.dof.aperture_blades = 7
    cam.dof.aperture_fstop = 2.45
    shed()
    haze()
    # Broad soft key, narrow cool rim and a low sodium bounce on the far side.
    focus = Vector((0, -.1, height * .64))
    lamps = []
    for name, pos, power, width, colour in (
            ('Skylight', (-2.32, -3.2, 3.76), 505, 2.3, (1., .86, .71)),
            ('Clouds', (2., -2.91, 1.82), 172, 2.81, (.68, .84, 1.)),
            ('Strip', (2.31, 1.6, 2.96), 605, 1.57, (.45, .815, 1.)),
            ('Safety light', (-2.8, 2.52, 1.61), 267, 1.1, (1., .43, .16))):
        lamp = review.light(name, pos, focus, power, width, colour)
        lamps.append((lamp, lamp.location.copy()))
    return lamps
