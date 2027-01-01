"""Build the hooded crow, the tabby and the yard dog. No input files.

    blender -b --factory-startup -P blender/build_life_animals.py -- build_life/animals.glb [build_life]

The drawings below use mm, +Y to the nose and +Z up. The GLB uses metres, -Z to the
nose and +Y up. Each node is one complete pose. The feet of a standing animal are
on the ground. In flight the origin stays below the body, also on the downstroke.

A ring is a section across a bone. Make and triangulate the skin only once, then
move the bones. In particular do not triangulate the bent elbow again in each pose.
The small crows have their own skins. Only the baked meshes go into the GLB.
"""
import math, os, sys
from math import cos, sin, pi, tau, atan2, radians as rad

import bmesh, bpy
import numpy as np
from mathutils import Matrix, Vector as V

X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))
SIDES = (-1, 1)


def move(x, y, z):
    return Matrix.Translation((x, y, z))


def rx(deg):
    return Matrix.Rotation(rad(deg), 4, 'X')


def rz(deg):
    return Matrix.Rotation(rad(deg), 4, 'Z')


def mix(a, b, t):
    return a + (b - a) * t


def ramp(a, b, x):
    t = min(1., max(0., (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def rgb(code):
    # The swatches in the drawings are sRGB. Store linear light at the points.
    return V(tuple(((i / 255 + .055) / 1.055) ** 2.4 if i > 10 else i / 3294.6
                   for i in bytes.fromhex(code)))


def material(name, rough):
    m = bpy.data.materials.new(name)
    if not m.use_nodes:
        m.use_nodes = True
    m.use_backface_culling = True
    nodes = m.node_tree.nodes
    bs = nodes.get('Principled BSDF')
    bs.inputs['Roughness'].default_value = rough
    col = nodes.new('ShaderNodeVertexColor')
    col.layer_name = 'Coat'
    m.node_tree.links.new(col.outputs['Color'], bs.inputs['Base Color'])
    return m


def link(name, data):
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    return ob


class Skin:
    def __init__(self, rest, mat, scale=1):
        self.rest, self.mat, self.scale = rest, mat, scale / 1000
        self.points, self.faces, self.cols, self.weights = [], [], [], []

    def point(self, key, p, col, blend=None):
        self.points.append(self.rest[key] @ V(p))
        self.cols.append((*col, 1.))
        w = dict(blend or ())
        w[key] = 1 - sum(w.values())
        self.weights.append(w)
        return len(self.points) - 1

    def ring(self, key, n, section, blend=None):
        return [self.point(key, *section(tau * j / n), blend) for j in range(n)]

    def join(self, a, b, skip=()):
        """Join two rings, also where the number of points changes."""
        i = j = 0
        while i < len(a) or j < len(b):
            d = (i + 1) * len(b) - (j + 1) * len(a)
            f = [a[i % len(a)], b[j % len(b)]]
            if d >= 0:
                j += 1
                f.append(b[j % len(b)])
            if d <= 0:
                i += 1
                f.append(a[i % len(a)])
            if (i - 1) % len(a) not in skip:
                self.faces.append(f)

    def loft(self, rings, start=True, end=True):
        if start:
            self.faces.append(rings[0])
        for a, b in zip(rings, rings[1:]):
            self.join(a, b)
        if end:
            self.faces.append(rings[-1])

    def profile(self, key, frame, rows, n=10):
        # Distance down the axis, height of the centre, two radii, colour.
        self.loft([self.ring(key, n, lambda a: (frame @ V((w*cos(a), y, z+h*sin(a))), col))
                   for y, z, w, h, col in rows])

    def bind(self):
        arm = link('controls', bpy.data.armatures.new('bones'))
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='EDIT')
        for k, frame in self.rest.items():
            b = arm.data.edit_bones.new(k)
            b.head = frame.translation
            b.tail = b.head + Y * 10
        bpy.ops.object.mode_set(mode='OBJECT')
        me = bpy.data.meshes.new('rest')
        me.from_pydata(self.points, [], self.faces)
        me.materials.append(self.mat)
        me.color_attributes.new(name='Coat', type='FLOAT_COLOR', domain='POINT').data.foreach_set(
            'color', np.array(self.cols, np.float32).ravel())
        ob = link('skin', me)
        groups = {k: ob.vertex_groups.new(name=k) for k in self.rest}
        for i, weights in enumerate(self.weights):
            for k, w in weights.items():
                groups[k].add([i], w, 'REPLACE')
        if 'tail0' in self.rest:
            ease = ob.vertex_groups.new(name='Shoulder and hip')
            for i, weights in enumerate(self.weights):
                k = max(weights, key=weights.get)
                if k.lstrip('-').isdigit():
                    amount = 1 if int(k) > 133 else .72
                elif k.startswith(('fore','hind')):
                    amount = [1,.72,.44,.28,.14,.22,.22,.12][int(k[-1])]
                elif k == 'head':
                    amount = ramp(10, -20, (self.rest[k].inverted() @ self.points[i]).y) if len(weights)>1 else 0
                else:
                    amount = .24 if k.startswith('tail') else 0
                if amount:
                    ease.add([i], amount, 'REPLACE')
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        bmesh.ops.triangulate(bm, faces=list(bm.faces), quad_method='FIXED')
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        if not all(e.is_contiguous for e in bm.edges):
            raise ValueError('Open seam or inconsistent winding in '+self.mat.name)
        for f in bm.faces:
            f.smooth = True
        bm.to_mesh(me)
        bm.free()
        me.uv_layers.new(name='UV', do_init=False)
        mod = ob.modifiers.new('Bend', 'ARMATURE')
        mod.object = arm
        if 'tail0' in self.rest:
            mod = ob.modifiers.new('Ease the joints', 'SMOOTH')
            mod.vertex_group = ease.name
            mod.factor, mod.iterations = .69, 6
        self.arm, self.ob = arm, ob

    def bake(self, name, pose, ground=True):
        for k, base in self.rest.items():
            bone = self.arm.pose.bones[k]
            bone.matrix = pose[k] @ base.inverted() @ bone.bone.matrix_local
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(self.ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        me.name = name
        low = min(v.co.z for v in me.vertices) if ground else 0
        me.transform(Matrix.Scale(self.scale, 4) @ move(0, 0, -low))
        me.update()
        ob = link(name, me)
        p = np.array([v.co[:] for v in me.vertices])
        p = p[:, [0, 2, 1]] * (1, 1, -1)
        lo, hi = p.min(axis=0), p.max(axis=0)
        print(f'{name:17s} {len(me.polygons):5d} tris   {lo.round(4)} .. {hi.round(4)} m')
        return ob

    def clear(self):
        for ob in (self.ob, self.arm):
            bpy.data.objects.remove(ob, do_unlink=True)


# ----------------------------------------------------------------------------- cat and dog
INK, CREAM, SNOW = map(rgb, ('201b1a', 'e4c59a', 'f4f0e2'))
SAND, SABLE, TAUPE, STRIPE = map(rgb, ('c18b51', '302622', '988575', '392f29'))


def coat(dog, y, a):
    """The saddle follows the shoulder. The tabby bars fork at the flank."""
    h = sin(a)
    # tufts of hair: short strokes along the body
    tuft = sin(.9*y + 5*sin(9*a)) * sin(31*a + .35*y) + .6*sin(2.3*y - 47*a)
    grain = .96 + .075 * sin(7.7*y + 62*a) + .05*cos(21*y - 17*a) + (.13 if dog else .05)*tuft
    if dog:
        edge = .06 + .34*cos((y+39)/58) - .55*ramp(64, 130, y) + .07*sin(.18*y+8*a)
        c = mix(SAND, SABLE, ramp(-.12, .14, h+edge))
        c = mix(c, CREAM, ramp(-.48, -.96, h))
    else:
        phase = .255*y + 1.8*h + 1.2*sin(.058*y+3*h) + .6*sin(8*a+.07*y)
        bar = ramp(.06, .83, cos(phase)) * ramp(-.68, -.14, h+.16*sin(.12*y))
        c = mix(TAUPE, STRIPE, max(bar, ramp(.92, 1, h)))
        c = mix(c, SNOW, ramp(-.62, -.9, h - .66*ramp(60, 142, y)))
    return c * (grain * (.9+.1*h))


# Sections from the root of the tail to the throat. y, z, half width, half height.
TRUNK = [(-187, 204, 22, 23), (-178, 191, 39, 43), (-158, 184, 55, 60),
         (-125, 184, 61, 69), (-86, 185, 56, 67), (-43, 184, 51, 60),
         (0, 182, 51, 62), (46, 179, 57, 70), (96, 176, 60, 74),
         (118, 178, 55, 69), (139, 187, 46, 58), (153, 205, 40, 45)]
YS = [-187, -178] + list(range(-168, 145, 6)) + [149, 153]
HIP, SHOULDER = -120, 96


def section(y):
    # Cubic Hermite curve with the tangent of the two adjacent sections.
    i = next(i for i in range(len(TRUNK)-1) if TRUNK[i+1][0] >= y)
    a, b, c, d = [V(TRUNK[j]) for j in (max(i-1, 0), i, i+1, min(i+2, len(TRUNK)-1))]
    t = (y-b.x)/(c.x-b.x)
    s = t*(1-t)*(c.x-b.x)
    return mix(b, c, t*t*(3-2*t)) + s*((1-t)*(c-a)/(c.x-a.x) - t*(d-b)/(d.x-b.x))


def curve(points, t):
    i = min(int(t), len(points)-2)
    a, b, c, d = [V(points[j]) for j in (max(i-1, 0), i, i+1, min(i+2, len(points)-1))]
    f = t-i
    return mix(b, c, f*f*(3-2*f)) + .5*f*(1-f)*((1-f)*(c-a)-f*(d-b))


def chain(frames, key, path, count):
    """Transport the first transverse axis along the tail without twist."""
    axis = X
    for i in range(count):
        t = i*(len(path)-1)/(count-1)
        tangent = (curve(path, min(t+.01, len(path)-1)) - curve(path, max(0, t-.01))).normalized()
        up = axis.cross(tangent).normalized()
        axis = tangent.cross(up)
        frames[key+str(i)] = Matrix((axis, tangent, up)).transposed().to_4x4()
        frames[key+str(i)].translation = curve(path, t)


# One stride. Each pair is (forward, up) relative to the hip or the shoulder.
# Elbow or stifle, wrist or hock, pad, turn of the paw. The forefeet land first.
FORE = [
    (24,-73, 110,-137, 160,-148, 40), (22,-87, 103,-157, 136,-185, 14),
    (6,-89, 49,-159, 61,-189, 0), (-31,-78, -31,-155, -26,-187, 0),
    (-64,-66, -102,-143, -108,-185, 4), (-70,-48, -71,-125, -105,-159,-68),
    (-64,-41, -16,-107, -52,-141,-106), (-48,-48, 30,-93, 10,-133,-90),
    (-27,-59, 54,-84, 55,-130,-72), (-8,-67, 74,-81, 92,-124,-47),
    (6,-64, 88,-86, 127,-105,-5), (18,-64, 102,-99, 151,-101, 28)]
HIND = [
    (-22,-67, -121,-92, -183,-133,-138), (-5,-73, -93,-116, -164,-148,-142),
    (34,-65, -44,-120, -114,-136,-136), (54,-49, -10,-108, -55,-145,-119),
    (66,-29, 34,-108, 27,-158,-59), (74,-20, 72,-102, 93,-164,-35),
    (80,-24, 86,-104, 132,-157,-4), (70,-43, 65,-127, 108,-189, 0),
    (51,-63, 13,-119, 31,-188, 0), (12,-78, -51,-124, -55,-186, 0),
    (-20,-77, -99,-120, -137,-176,-85), (-32,-65, -131,-96, -190,-142,-125)]


def stride(keys, t):
    i = math.floor(t)
    return [mix(a, b, t-i) for a, b in zip(keys[i%12], keys[(i+1)%12])]


def leg_frames(f, front, side, sit, alert, t):
    key = ('fore' if front else 'hind') + str(side) + '.'
    root = f[str(SHOULDER if front else HIP)].translation
    x = (35 if front else 39)*side
    y, z = root.y, root.z
    if t is not None:
        p = stride(FORE if front else HIND, t + side*(.63 if front else -.72))
        k, l, w, h, u, v, angle = p
        k, l, w, h, u, v = y+k, z+l, y+w, z+h, y+u, max(14, z+v+14)
        if not front:
            x += side * 16 * ramp(0, 85, u-y)
    elif front:
        k, l, w, h, u, v, angle = y-24, 107, y+4, 39, y+14, 14, 0
        if alert:
            k, l, w, u = y-38, 89, y+19+side*22, y+30+side*22
    elif sit:
        x = side*52
        k, l, w, h, u, v, angle = y+74, 77, y-15, 21, y+60, 14, 0
    else:
        k, l, w, h, u, v, angle = y+40, 111, y-20, 68, y-6, 14, 0
        if alert:
            k, l, w, u = y+36, 92, y-39, y-32
    # A joint ring bisects the two shafts. Keep the pad flat in contact.
    a = V((x, y, z))
    b, c, d = V((x, k, l)), V((x, w, h)), V((x, u, v))
    def tilt(p, q):
        return math.degrees(atan2(q.y-p.y, p.z-q.z))
    ab, bc, cd = tilt(a,b), tilt(b,c), tilt(c,d)
    for i, (p, r) in enumerate(((mix(a,b,.47), .56*ab), (mix(a,b,.76), ab),
                                (b, (ab+bc)*.5), (mix(b,c,.28), bc), (mix(b,c,.78), bc),
                                (c, (bc+cd)*.5), (mix(c,d,.48), cd), (d, mix(angle, cd, .32)))):
        f[key+str(i)] = move(*p) @ rx(r)


def beast_pose(dog, mode, t=None):
    sit = mode.startswith('sit')
    alert, bark = mode == 'alert', mode == 'bark'
    phase = (t or 0)*tau/12
    flex = (1-cos(phase))*.5 if t is not None else float(alert)
    lift = 12*cos(phase*2) if t is not None else 0
    f = {}
    for y in YS:
        _, z, _, _ = section(y)
        if sit:
            m = move(0, -73, 79) @ rx(36) @ move(0, y-HIP, z-184)
        else:
            bend = 36*flex if not alert else 44
            h = lift + bend*(.4-(y/130)**2) + (9*sin(phase)*y/120 if t is not None else 0)
            m = move(0, y*(1-.12*flex), z+h) @ rx(-.55*bend*y/130)
        f[str(y)] = m
    pitch = 31 if bark else -9 if alert else -3
    yaw = -51 if mode == 'sit_1' else 0
    neck = f['153'].translation
    if sit:
        head = neck + V((0, 26, 48))
    elif bark:
        head = neck + V((0, 29, 67))
    else:
        head = neck + V((0, 46, 39 if t is None and not alert else 15+19*flex))
    f['head'] = move(*head) @ rz(yaw) @ rx(pitch)
    f['jaw'] = f['head'] @ move(0, 23, -25) @ rx(-31 if bark else 0)
    for s in SIDES:
        f['ear'+str(s)] = f['head'] @ move(32*s, -11, 33) @ rz(s*(65 if alert else 14)) @ rx(56 if alert else 9)
        for front in (False, True):
            leg_frames(f, front, s, sit, alert, t)
    base = f['-187'].translation
    if dog:
        wave = 15*sin(phase) if t is not None else 0
        path = [(0,0,0), (5,-55,19), (14,-87,69), (24,-65,122+wave),
                (36,-8,140+wave), (47,38,116+wave), (51,42,76+wave)]
    elif sit:
        path = [(0,0,0), (49,-9,-34), (93,36,-42), (95,111,-42), (68,167,-42), (13,186,-42)]
    else:
        path = [(0,0,0)] + [(14*sin(i*.7+phase)*i/4, -i*54,
                             -22*i+28*sin(i*.98) if t is None else 25*sin(phase-.7*i)-4*i) for i in range(1,6)]
    chain(f, 'tail', [base+V(p) for p in path], 26)
    return f


def soft(key, i, n, w=.13):
    return [(key+str(j), w) for j in (i-1, i+1) if 0 <= j < n]


def leg(skin, dog, front, side, body):
    y = SHOULDER if front else HIP
    key = ('fore' if front else 'hind') + str(side) + '.'
    def at(i, j):
        return body[y+i*6][(j if side > 0 else 16-j) % 32]
    rim = ([at(i,-1) for i in range(6)] + [at(6,j) for j in range(-1,-7,-1)] +
           [at(i,-7) for i in range(6,-6,-1)] + [at(-6,j) for j in range(-7,-1)] +
           [at(i,-1) for i in range(-6,0)])
    rings = [rim]
    widths = [(24,34), (20,27), (17,20), (14,16), (11,11), (12,12), (11,11)] if front else [
        (28,43), (25,37), (21,27), (19,25), (13,15), (13,15), (11,11)]
    for i, (w, h) in enumerate(widths):
        def cross(a):
            r = .94+.09*sin(3*a+5*i)
            if dog:
                c = mix(SAND, CREAM, ramp(2, 6, i-.5*sin(a)))
            else:
                c = mix(TAUPE, STRIPE, .85*ramp(.3, .92, cos(4*i+1.5*sin(a))))
                c = mix(c, SNOW, ramp(4.5, 6, i+.5*cos(a)))
            return (side*w*cos(a), h*sin(a), 0), c*r
        rings.append(skin.ring(key+str(i), 18 if i < 3 else 12, cross, soft(key, i, 8)))
    # The foot widens over the toes. Shallow grooves separate the four pads.
    for z, w, h, offset in [(8,14,16,2), (3,17,23,6), (-4,18,24,7), (-11,17,22,7), (-14,14,19,7)]:
        def pad(a):
            u = cos(a)
            cut = max(0, cos(u*pi*2))**4 * max(0, sin(a))
            c = CREAM if dog else SNOW
            return (side*w*u, offset+h*sin(a)-3*cut, z), c*(.91-.33*cut if z > -11 else .57)
        rings.append(skin.ring(key+'7', 24, pad))
    skin.loft(rings, start=False)


def eye(skin, s, dog):
    # The dark lid, iris, pupil and catch light are rings on the same cornea.
    frame = move(s*(31 if dog else 29), 44 if dog else 45, 4) @ rz(-s*29)
    iris = rgb('995122' if dog else 'a7ae55')
    black = rgb('100e11')
    rings = []
    for y, w, h, col in [(-8,14,11,INK), (0,12,8,INK), (2,10,7,black), (3,8.5,6.1,iris),
                          (4,6,5,iris*.68), (4.4,4 if dog else 2.4,5,black), (5,1.3,1,black)]:
        def lens(a):
            x = w*cos(a)
            return frame @ V((x,y,h*sin(a)*(.8+.2*abs(sin(a)))+.2*s*x)), col
        rings.append(skin.ring('head', 16, lens))
    skin.loft(rings)
    skin.profile('head', frame @ move(-2,4,2), [(-1,0,1,1,INK),(1,0,1.5,1.5,SNOW),(1.6,0,.8,.8,SNOW)], 6)


def ear(skin, s, dog):
    # Across the pinna: rolled edge, hollow and short bright hairs at the root.
    rings = []
    for z, x, r, depth in [(-19,-3,23,11), (0,0,24,12), (13,3,21,10), (29,8,14,6),
                            (43,11,7,3), (51,12,1.4,1)]:
        def shell(a):
            u, v = cos(a), sin(a)
            c = SABLE if dog else STRIPE
            if v > 0:
                c = mix(CREAM if dog else TAUPE, rgb('513127' if dog else 'b17369'), ramp(.12,.58,v))
                if z < 12:
                    c = mix(c, CREAM, .36+.3*cos(18*a))
                v *= (1.45-1.6*v*v)
            return (s*(x+u*r), depth*v+z*.06, z*(.84 if dog else .8)), c
        rings.append(skin.ring('ear'+str(s), 20, shell))
    skin.loft(rings)


def face(skin, dog, root):
    rows = [(-27,0,45,46), (-16,1,54,51), (0,1,57,53), (15,0,55,51), (28,-3,49,45),
            (38,-7,42,37), (44,-11,35,30), (49,-14,31,24)]
    if dog:
        rows.extend([(59,-15,28,21), (77,-17,25,18), (92,-18,22,16), (99,-18,17,12)])
    else:
        rows.extend([(55,-15,28,21), (61,-19,23,15), (66,-20,16,10)])
    rings = [root]
    for i, (y,z,w,h) in enumerate(rows):
        def skull(a):
            u, v = abs(cos(a)), sin(a)
            xx, zz = w*cos(a), z+h*v
            if dog:
                c = mix(SAND, SABLE, ramp(.47,.98,v)*.62 + .18*u)
                c = mix(c, INK, ramp(22,51,y-10*v))
                c = mix(c, CREAM, ramp(.3,.85,v)*ramp(22,40,y)*u)
            else:
                # The forehead M and the two lines out from each eye.
                bar = ramp(.32,.89,cos(.42*xx+2*cos(.14*y))) if v > .34 else ramp(.25,.91,cos(.42*zz-.12*y))
                c = mix(TAUPE, STRIPE, bar*ramp(53,28,y))
                c = mix(c, SNOW, max(ramp(-.36,-.71,v), ramp(48,64,y)))
            return (xx,y,zz), c*(.96+.06*cos(28*a+i*7))
        rings.append(skin.ring('head', 32, skull, [('153', .38 if i == 0 else .09)] if i < 2 else None))
    skin.loft(rings, start=False)
    for s in SIDES:
        eye(skin, s, dog)
        ear(skin, s, dog)
        if not dog:
            skin.profile('head', move(12*s,52,-21), [(-9,0,12,10,TAUPE),(1,0,16,13,SNOW),
                         (12,0,13,11,SNOW),(17,0,6,6,SNOW)], 14)
    # Nose leather with a tapered underside and the two nares.
    nose = move(0, 98 if dog else 68, -13)
    rings = []
    for y, w, h, col in [(-7,1,.9,INK), (0,1,1,rgb('30292b' if dog else 'a46561')), (5,.75,.7,INK)]:
        def leather(a):
            return nose @ V((w*(16 if dog else 9)*cos(a)*(.85+.26*sin(a)), y, h*(10 if dog else 6)*sin(a))), col
        rings.append(skin.ring('head', 14, leather))
    skin.loft(rings)
    if dog:
        for s in SIDES:
            skin.profile('head', nose @ move(s*7,4,1), [(-3,0,4,3,INK),(1.3,0,3,2,rgb('090809'))], 8)
        skin.profile('jaw', Matrix.Identity(4), [(-9,-7,28,14,SABLE),(13,-11,28,12,SABLE),
                     (43,-13,23,9,INK),(63,-12,18,8,INK),(72,-11,9,6,INK)], 16)
        skin.profile('jaw', move(0,13,-4), [(0,0,14,5,INK),(21,0,17,5,rgb('9b4a52')),
                     (40,0,13,4,rgb('d57672')),(46,0,8,3,rgb('b24d59'))])
        for s in SIDES:
            skin.profile('head', move(s*16,80,-30) @ rx(-90), [(-4,0,4,4,CREAM),(3,0,3,3,SNOW),(12,1,1,1,SNOW)], 7)
    else:
        skin.profile('head', move(0,45,-31), [(-8,0,22,12,TAUPE),(9,0,18,11,SNOW),(19,0,9,6,SNOW)])


def beast(dog):
    name = 'dog' if dog else 'cat'
    skin = Skin(beast_pose(dog, 'stand'), material(name, .79 if dog else .82), 1.92 if dog else 1)
    body = {}
    prev = None
    for i, y in enumerate(YS):
        _, _, w, h = section(y)
        blend = [(str(YS[j]), .18) for j in (i-1,i+1) if 0 <= j < len(YS)]
        body[y] = skin.ring(str(y), 32, lambda a: ((w*cos(a), 0, h*sin(a)), coat(dog,y,a)), blend)
        if prev is not None:
            hole = any(c-36 <= prev < c+36 for c in (HIP, SHOULDER))
            skin.join(body[prev], body[y], [*range(25,31), *range(17,23)] if hole else ())
        prev = y
    for front in (False, True):
        for s in SIDES:
            leg(skin, dog, front, s, body)
    face(skin, dog, body[153])
    rings = [body[-187]]
    for i in range(26):
        t = i/25
        r = (12+10*sin(pi*t) if dog else 13+3*(1-t))*(1-.82*ramp(.82,1,t))
        def tail(a):
            c = mix(SABLE, CREAM, max(ramp(.05,.81,sin(a)),ramp(.68,.95,t))) if dog else (
                mix(TAUPE, STRIPE, max(ramp(.01,.8,cos(1.69*i+.4*sin(a))), ramp(.83,.94,t))))
            return (r*cos(a),0,r*sin(a)), c
        rings.append(skin.ring('tail'+str(i), 16, tail, soft('tail',i,26)))
    skin.loft(rings, start=False)
    skin.bind()
    poses = [('run_%02d'%i, i) for i in range(12)]
    poses += [(k,None) for k in (['sit_0','sit_1','bark','stand'] if dog else ['sit_0','sit_1','alert'])]
    out = [skin.bake(name+'_'+k, beast_pose(dog,k,t)) for k, t in poses]
    skin.clear()
    return out


# ----------------------------------------------------------------------------- inspection

def studio():
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 8
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 1600, 1200
    sc.render.resolution_percentage = 100
    sc.world = bpy.data.worlds.new('Studio')
    sc.world.color = (.42,.46,.51)
    cam = link('camera', bpy.data.cameras.new('camera'))
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = 16
    cam.location.z = 35
    sc.camera = cam
    for p, power, colour in [((4,7,5), 3.2, (1,.94,.84)), ((-6,4,-3), 4, (.8,.89,1))]:
        sun = link('light', bpy.data.lights.new('day', 'SUN'))
        sun.data.energy = power
        sun.data.color = colour
        sun.data.angle = .34
        sun.rotation_euler = V(p).to_track_quat('Z','Y').to_euler()


def sheet(folder, name, objects, close):
    sc = bpy.context.scene
    crow = name == 'crow'
    nx, ny = (6,6) if crow else (5,4)
    w, h = 16/nx, 12/ny
    copies = []
    def show(ob, x, y, width, height, side=False):
        view = (rx(-90+(4 if side else 23 if crow else 12)) @ rz(-90 if side else -124))
        pts = np.array([tuple(view @ v.co) for v in ob.data.vertices])
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        size = min((width-.18)/(hi[0]-lo[0]), (height-.38)/(hi[1]-lo[1]))
        c = link('view', ob.data)
        c.matrix_world = move(x,y+.09,0) @ Matrix.Scale(size,4) @ move(*(-(lo+hi)*.5)) @ view
        label = link('name', bpy.data.curves.new('name','FONT'))
        label.data.body = ob.name + ('   /   side' if side else '')
        label.data.align_x = 'CENTER'
        label.data.size = .145 if crow else .17
        label.data.materials.append(type_mat)
        label.location = (x,y-height*.5+.09,6)
        copies.extend([c,label])
    type_mat = bpy.data.materials.new('print')
    type_mat.diffuse_color = (.024,.03,.04,1)
    cols, rows = (3,2) if crow else (2,2)
    cells = [(i,j) for j in range(ny) for i in range(nx) if i >= cols or j >= rows]
    show(objects[close], -8+cols*w/2, 6-rows*h/2, cols*w, rows*h, True)
    for (i,j), ob in zip(cells,objects):
        show(ob, -8+w*(i+.5), 6-h*(j+.5), w,h)
    sc.render.filepath = os.path.join(folder, name+'.png')
    bpy.ops.render.render(write_still=True)
    for ob in copies:
        bpy.data.objects.remove(ob, do_unlink=True)


# ----------------------------------------------------------------------------- hooded crow

ASH, HOOD, BLUE, QUILL, HORN = map(rgb, ('979694','191b21','2d3240','181b24','343338'))
SPAN = (29, 82, 136, 190, 246, 309)
CHORD = (115, 160, 186, 190, 180, 161)


def wings(f, s, fold, phase, glide):
    """The elbow trails the shoulder. On recovery it draws the wrist in.
    At rest the coverts lie down the flank, the primaries along the tail.
    """
    up = max(0, -sin(phase)) if not glide else 0
    arm = 8 if glide else 51*cos(phase)+9
    wrist = 0 if glide else 59*cos(phase-.48)-23*up
    hand = -7 if glide else 65*cos(phase-.74)-40*up
    root = f['body']
    p = V((29*s,0,20))
    for i, x in enumerate(SPAN):
        k = 'wing'+str(s)+'.'+str(i)
        angle = [arm,arm,arm,wrist,wrist,hand][i]
        if i:
            p += V((s*cos(rad(angle)),0,sin(rad(angle))))*((x-SPAN[i-1])*(1-.38*up))
        p.y = [6, 4, -10-48*up, 8-24*up, 24, 21-27*up][i]
        fly = move(*p) @ Matrix.Rotation(rad(-s*angle),4,'Y') @ rx(-11*up)
        # Local X goes to the tip, Y across the feathers.
        rest = move(s*[31,54,67,70,66,54][i], 80-31*i, [10,11,8,7,10,14][i])
        rest @= rz(-90*s) @ rx(90)
        mat = fly.lerp(rest, fold)
        mat @= Matrix.Diagonal((1, mix(1,.52 if i < 4 else .39,fold),1,1))
        f[k] = root @ mat
    for j in range(7):
        reach = [119,153,166,161,146,117,82][j]
        delta = [39,26,10,-10,-26,-39,-47][j]
        for l, t in enumerate((.63,1.)):
            k = 'finger%d.%d.%d'%(s,j,l)
            dx = reach*mix(1-.22*up,.69,fold)
            dy = (3-j)*23 + mix(delta,-(3-j)*15,fold)*t
            f[k] = f['wing'+str(s)+'.5'] @ move(s*dx*t, dy, -6*t*t) @ Matrix.Diagonal((1,1-.6*fold*t,1,1))


def crow_pose(mode, phase=0):
    fly = mode in ('fly','glide')
    peck, caw, low = mode == 'sit_3', mode == 'caw', mode == 'crouch'
    angle = 0 if fly else -7 if peck else 13 if low else 24 if caw else 39
    lift = 156-12*cos(phase) if fly else 114 if low else 161
    body = move(0,0,lift) @ rx(angle)
    yaw = 59 if mode == 'sit_1' else -56 if mode == 'sit_2' else 0
    pitch = -61 if peck else -28 if mode == 'sit_2' else 16 if caw else -5
    head = body @ move(0,132 if fly or peck else 118, -4 if peck else 31 if fly else 46)
    head @= rx(-angle) @ rz(yaw) @ rx(pitch)
    f = {'body':body, 'head':head, 'jaw':head @ move(0,29,-9) @ rx(-28 if caw else 0),
         'bib':body @ move(0,84,5) @ Matrix.Diagonal((1.13 if caw else 1,1,1.34 if caw else 1,1)),
         'tail':body @ move(0,-95,5) @ rx(3 if fly else -8) @ Matrix.Diagonal((1 if fly else .55,1,1,1))}
    for s in SIDES:
        wings(f,s,0 if fly else .47 if low else 1,phase,mode != 'fly')
        knee = body @ V((s*24,-17,-32))
        heel = V((s*30,-74,lift-62)) if fly else V((s*30,-34,47 if low else 66))
        foot = V((s*29,-126,lift-53)) if fly else V((s*30,5,8))
        for i, p in enumerate((knee, heel, foot)):
            f['leg%d.%d'%(s,i)] = move(*p) @ rx(-83 if fly else 0)
        f['toe'+str(s)] = move(*foot) @ rx(-165 if fly else 0)
    return f


def feathers(skin, s):
    # The two skins of each primary are 1 mm apart. Close the thin edge too.
    rows = []
    for i, chord in enumerate(CHORD):
        row = []
        for j in range(8):
            u = j/7
            height = sin(pi*u)**.7 * (16-3*i)
            y = (.5-u)*chord
            thick = .5 + (1-u)**1.4 * (10-2*i)
            col = mix(BLUE, QUILL, u)*(.86+.14*((i+j)%2))
            key = 'wing'+str(s)+'.'
            row.append([skin.point(key+str(i), (0,y,height+d*thick), col*(1 if d>0 else .76),
                                   soft(key,i,6,.085) if 0 < i < 5 else None) for d in SIDES])
        rows.append(row)
    def strip(a, b, j, last, first):
        # The four corners of a box across the wing.
        l, r = a[j:j+2]
        p, q = b[j:j+2]
        for d in (0,1):
            skin.faces.append([l[d],r[d],q[d],p[d]])
        if first:
            skin.faces.append(l+p[::-1])
        if last:
            skin.faces.append(r+q[::-1])
    for i in range(5):
        for j in range(7):
            strip(rows[i],rows[i+1],j,j==6,j==0)
            if not i:
                skin.faces.append(rows[0][j]+rows[0][j+1][::-1])
    for j in range(7):
        prev = rows[-1][j:j+2]
        for l, w in enumerate((9,3.8)):
            key = 'finger%d.%d.%d'%(s,j,l)
            row = [[skin.point(key, (0,a*w,d*.5), QUILL*(1.3 if a>0 else .72)) for d in SIDES] for a in (1,-1)]
            strip(prev,row,0,True,True)
            prev = row
        skin.faces.append(row[0]+row[1][::-1])


def bird(skin):
    rings = []
    for y,z,w,h in [(-127,5,22,17),(-100,0,38,34),(-63,-3,54,51),(-14,-4,64,63),
                    (24,-3,61,64),(55,-1,53,56),(73,4,46,49)]:
        def chest(a):
            c = ASH*(.94+.14*sin(a)+.11*sin(9*a+y))
            if y > 0 and sin(a)<-.3 and y > 52+23*sin(a):
                c = HOOD
            return (w*cos(a),y,z+h*sin(a)),c
        rings.append(skin.ring('body',12,chest,[('bib',.35)] if y == 73 else None))
    rings.append(skin.ring('bib',12,lambda a: ((46*cos(a),0,49*sin(a)),HOOD if sin(a)<.3 else ASH*.79),
                           [('body',.15),('head',.24)]))
    for y,z,w,h in [(-34,-4,40,43),(-15,0,45,46),(7,1,44,45),(26,0,37,36),(38,-4,26,24),(44,-7,14,15)]:
        rings.append(skin.ring('head',12,lambda a: ((w*cos(a),y,z+h*sin(a)),HOOD*(1.06+.28*sin(a))),
                               [('bib',.35)] if y == -34 else None))
    skin.loft(rings)
    # Convex culmen, fine dark line where the mandibles meet.
    skin.profile('head', Matrix.Identity(4), [(28,-1,21,15,HORN),(48,-1,17,13,HOOD),(71,-3,12,10,INK),
                 (89,-8,6,6,HOOD),(98,-15,1,1,HORN)], 8)
    skin.profile('jaw', Matrix.Identity(4), [(-5,-7,17,9,HOOD),(21,-9,14,7,HORN),
                 (49,-7,8,4,HOOD),(65,-6,1,1,INK)], 7)
    for s in SIDES:
        eye_frame = move(36*s,20,7) @ rz(-s*58)
        skin.profile('head', eye_frame, [(-6,0,10,9,HORN),(2,0,8,7,rgb('090809')),
                     (5,0,5,5,rgb('07070a')),(6,2,1.4,1.4,SNOW)], 7)
        rings = []
        for i, r in enumerate((10,5,4)):
            rings.append(skin.ring('leg%d.%d'%(s,i), 5, lambda a: ((r*cos(a),r*sin(a),0),HORN)))
        skin.loft(rings)
        for turn, length in [(-33,34),(0,44),(33,34),(175,26)]:
            skin.profile('toe'+str(s), rz(turn), [(-2,0,3.3,3.4,HORN),(length*.63,-1,2.4,2.6,HORN),
                         (length,-7,.7,.7,HOOD)],4)
        feathers(skin,s)
    # Fan with a rounded edge, lowest pair of rectrices below the others.
    rings = []
    for y,w,h in [(0,28,8),(-70,58,5),(-130,79,3),(-155,81,1)]:
        def fan(a):
            u = cos(a)
            return (w*u,y*(1-.13*u*u),h*sin(a)-6*u*u), mix(QUILL,BLUE,.45+.44*sin(16*a))
        rings.append(skin.ring('tail',16,fan))
    skin.loft(rings)


def far_bird(skin, sit):
    rings = []
    for key,y,z,w,h in [('tail',-154,0,56,4),('body',-58,0,53,53),('body',46,0,60,67),
                         ('head',4,0,44,50),('head',97,-12,3,3)]:
        rings.append(skin.ring(key,4,lambda a: ((w*cos(a),y,z+h*sin(a)),ASH if key=='body' else HOOD)))
    skin.loft(rings)
    if sit:
        for s in SIDES:
            root = skin.ring('leg%d.0'%s, 3, lambda a: ((8*cos(a),10*sin(a),0),HORN))
            tip = skin.point('leg%d.2'%s, (0,0,-8),HORN)
            skin.faces.append(root)
            for i in range(3):
                skin.faces.append([root[i-1],root[i],tip])
        return
    for s in SIDES:
        rings = []
        for i in (0,4,5):
            k = 'finger%d.2.1'%s if i==5 else 'wing%d.%d'%(s,i)
            w = 34 if i==5 else 95
            rings.append([skin.point(k,(0,y,z),BLUE) for y,z in ((w*.7,1),(-w,1),(0,14))])
        skin.loft(rings)


def crows():
    mat = material('crow',.55)
    out = []
    for level in range(3):
        skin = Skin(crow_pose('sit_0' if level==2 else 'glide'),mat)
        if level:
            far_bird(skin,level==2)
        else:
            bird(skin)
        skin.bind()
        if level != 2:
            count = 4 if level else 16
            for i in range(count):
                key = 'far_%d'%i if level else 'fly_%02d'%i
                out.append(skin.bake('crow_'+key,crow_pose('fly',tau*i/count),False))
        if level != 1:
            for k in (['sit_0'] if level else ['glide','sit_0','sit_1','sit_2','sit_3','caw','crouch']):
                out.append(skin.bake('crow_'+('far_sit' if level else k), crow_pose(k), k!='glide'))
        skin.clear()
    return out


def main():
    args = sys.argv[sys.argv.index('--')+1:]
    out = os.path.abspath(args[0])
    os.makedirs(os.path.dirname(out),exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    groups = {'crow':crows(), 'cat':beast(False), 'dog':beast(True)}
    # the shader of the game reads the colours of the points as sRGB
    linear = {}
    for me in bpy.data.meshes:
        data = me.color_attributes['Coat'].data
        c = np.empty(len(data)*4, 'f')
        data.foreach_get('color', c)
        linear[me.name] = c.copy()
        rgba = c.reshape(-1, 4)
        v = np.clip(rgba[:, :3], 0, 1)
        rgba[:, :3] = np.where(v > .0031308, 1.055*v**(1/2.4)-.055, 12.92*v)
        data.foreach_set('color', c)
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_yup=True, export_animations=False,
                              export_skins=False, export_vertex_color='ACTIVE', export_all_vertex_colors=False)
    for me in bpy.data.meshes:
        me.color_attributes['Coat'].data.foreach_set('color', linear[me.name])
    if len(args)>1:
        folder = os.path.abspath(args[1])
        os.makedirs(folder,exist_ok=True)
        studio()
        for objects in groups.values():
            for ob in objects:
                ob.hide_render = True
        for name, objects in groups.items():
            sheet(folder,name,objects,dict(crow=17,cat=0,dog=-1)[name])


if __name__ == '__main__':
    main()
