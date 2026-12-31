"""Local secondary motion for the close views, timed from the exported hit.

The game uses its own billboards. Here the lights, droplets and dust are 3D,
so the moving camera can see them against either side of the actor.
"""
import math
import bpy
import numpy as np
from mathutils import Vector

from zombies import gallery_stage as stage

# From ZombieSpecialists.OUTLETS in Godot (X, up, forward).
PORT = {
    'chainsawhead': (.014, .356, .725),
    'gas': (-.006, -.05, .257),
    'vomit': (.018, -.095, .156),
    'sharkhead': (-.031, -.038, .35),
    'frog': (.008, -.094, .251),
}


def outlet(arm, who):
    bone = arm.pose.bones['head']
    bind = arm.matrix_world @ bone.bone.matrix_local
    now = arm.matrix_world @ bone.matrix
    x, y, z = PORT.get(who, (0., -.05, .142))
    point = bind.translation + Vector((x, -z, y))
    return np.array(now @ (bind.inverted() @ point))


def gas_volume():
    """Fade both the density and its gradients at the boundary of the plume."""
    bpy.ops.mesh.primitive_cube_add(size=2.)
    obj = bpy.context.object
    mat = bpy.data.materials.new('Fumes')
    tree = mat.node_tree
    tree.nodes.clear()
    link = tree.links.new
    make = tree.nodes.new
    end = make('ShaderNodeOutputMaterial')
    volume = make('ShaderNodeVolumePrincipled')
    link(volume.outputs[0], end.inputs['Volume'])
    volume.inputs['Color'].default_value = (.78, .82, .18, 1)
    volume.inputs['Anisotropy'].default_value = .18
    uv = make('ShaderNodeTexCoord').outputs['Generated']
    distance = make('ShaderNodeVectorMath')
    distance.operation = 'DISTANCE'
    link(uv, distance.inputs[0])
    distance.inputs[1].default_value = (.5, .5, .5)
    noise = make('ShaderNodeTexNoise')
    noise.noise_dimensions = '4D'
    link(uv, noise.inputs['Vector'])
    noise.inputs['Scale'].default_value = 4.5
    noise.inputs['Detail'].default_value = 3.5
    inner = make('ShaderNodeMath')
    inner.operation, inner.use_clamp = 'SUBTRACT', True
    inner.inputs[0].default_value = .49
    link(distance.outputs['Value'], inner.inputs[1])
    turbulence = make('ShaderNodeMath')
    turbulence.operation, turbulence.use_clamp = 'SUBTRACT', True
    link(noise.outputs['Fac'], turbulence.inputs[0])
    turbulence.inputs[1].default_value = .405
    falloff = make('ShaderNodeMath')
    falloff.operation = 'MULTIPLY'
    link(inner.outputs[0], falloff.inputs[0])
    link(turbulence.outputs[0], falloff.inputs[1])
    density = make('ShaderNodeMath')
    density.operation = 'MULTIPLY'
    link(falloff.outputs[0], density.inputs[0])
    link(density.outputs[0], volume.inputs['Density'])
    obj.data.materials.append(mat)

    def update(t, pos):
        obj.hide_render = t <= 0
        if t <= 0:
            return
        obj.location = pos + (0., -.22 - t*.94, -.12 - t*.46)
        obj.scale = (.16 + 1.12*t, .32 + 1.21*t, .15 + t)
        noise.inputs['W'].default_value = t * .9
        density.inputs[1].default_value = 175. * min(t * 14., 1.) / (1. + 2.4*t)

    return update


def jet(ports, hit, dt, mat, big):
    """Eject a core and two finer strands from the animated mouth.

    The first fluid follows ZombieBrain._spit. The pressure falls at the end
    of the contraction. A faster particle pulls the next one into a strand,
    conserving volume as it stretches. All variation travels with the fluid.
    """
    curve = bpy.data.curves.new('Jet', 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth, curve.bevel_resolution = 1., 3
    curve.materials.append(mat)
    obj = bpy.data.objects.new('Acid', curve)
    bpy.context.scene.collection.objects.link(obj)
    lines = []
    n = 181
    # More points near the tip for a rounded leading drop.
    u = np.linspace(0., 1., n)**1.1
    times = np.arange(len(ports)) * dt
    for side in (0, -1, 1):
        line = curve.splines.new('POLY')
        line.points.add(n - 1)
        line.use_smooth = True
        born = (.242 if not side else .19) * u - .008 + .008 * abs(side)
        outlet = np.stack([np.interp(hit + born, times, p) for p in ports.T], axis=1)
        flight = 1.05
        speed = (np.array((0., -7.8, .2)) - outlet) / flight
        speed[:, 2] += 9.81 * flight * .5
        speed *= (1. - .82 * u**3)[:, None] * (1. - abs(side) * .12)
        speed[:, 0] += .11 * np.sin(u * 15.) + side * (.26 + .20 * np.sin(28. * u))
        speed[:, 2] += .16 * np.sin(u * 27.) + .037 * np.sin(84. * u)
        speed[:, 2] += abs(side) * (-.44 + .34 * np.cos(u * 25. + side))
        lobes = 1. + .24 * np.cos(u*154. - side) + .27 * np.sin(u*62. + side)
        lobes *= 1. + .19 * np.cos(u*33. + side) + .14 * np.cos(u*358.)
        width = (.018 if big else .014) * lobes * np.sqrt(1. - u**3)
        if side:
            width *= .41 * np.clip(.46 + 1.15 * np.cos(u * 30. + side), 0., 1.)
        width *= np.sqrt(1. - np.maximum(0., 1. - u / .021)**2)
        lines.append((line, born, outlet, speed, width))

    def update(t):
        obj.hide_render = bool(t < -.008 or t > .49)
        if obj.hide_render:
            return
        for line, born, outlet, speed, width in lines:
            age = np.maximum(0., t - born)
            centre = outlet + age[:, None] * speed
            centre[:, 2] -= .5 * 9.81 * age**2
            live = np.count_nonzero(age > 0.)
            if live:
                centre[live:] = centre[live - 1]
            length = np.linalg.norm(np.gradient(centre, axis=0), axis=1)
            radius = width * np.minimum(1., np.sqrt(.009 / np.maximum(length, .001)))
            radius *= np.clip(260 * age, 0., 1.) * np.clip((.49 - t) * 7., 0., 1.)
            points = np.column_stack((centre, np.ones(n))).astype(np.float32)
            line.points.foreach_set('co', points.ravel())
            line.points.foreach_set('radius', radius.astype(np.float32))
        curve.update_tag()

    return update



def streaks(count, mat, wet):
    """One mesh of drops. Stretch each droplet along its own velocity."""
    batch = stage.Batch()
    if wet:
        import bmesh
        mesh = bmesh.new()
        bmesh.ops.create_icosphere(mesh, subdivisions=2, radius=1.)
        mesh.verts.index_update()
        sphere = np.array([v.co[:] for v in mesh.verts])
        faces = [tuple(v.index for v in f.verts) for f in mesh.faces]
        mesh.free()
    else:
        sphere = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, 0, 1), (0, -1, 0), (0, 0, -1)])
        faces = [(0, 2, 3), (0, 3, 4), (0, 4, 5), (0, 5, 2),
                 (1, 3, 2), (1, 4, 3), (1, 5, 4), (1, 2, 5)]
    for _ in range(count):
        batch.add(mat, [(0., 0., 0.)] * len(sphere), faces)
    obj = batch.build('Ejecta')
    for f in obj.data.polygons:
        f.use_smooth = True

    def update(pos, way, radius, length):
        obj.hide_render = not np.any(radius > .0001)
        if obj.hide_render:
            return
        direction = way / np.maximum(.001, np.linalg.norm(way, axis=1))[:, None]
        side = np.cross(direction, (1., 0., 0.))
        side /= np.maximum(.001, np.linalg.norm(side, axis=1))[:, None]
        other = np.cross(direction, side) * radius[:, None]
        side *= radius[:, None]
        front = direction * (length * radius)[:, None]
        p = sphere @ np.stack((front, side, other), axis=1) + pos[:, None, :]
        obj.data.vertices.foreach_set('co', p.astype(np.float32).ravel())
        obj.data.update()

    return update


def footfalls(actor, outlines, offsets, dt, leap):
    """Kick loose leaves with the actual descending heel or toe.

    A planted sole does not fire twice. The long shots have their own
    tracks, so the leaves are put away before cutting to the next take.
    """
    rng = np.random.default_rng(751 + sum(map(ord, actor.name)))
    groups = actor.vertex_groups
    bones = [groups[max(v.groups, key=lambda g: g.weight).group].name for v in actor.data.vertices]
    travel = np.stack(offsets)
    # A rush has a faster animation clock than the slow-motion jump.
    speed = np.max(np.abs(np.diff(travel[:, 1]))) / dt
    leaves = []
    for side, sign in [('l', 1.), ('r', -1.)]:
        sole = [i for i, b in enumerate(bones) if b in ('foot_' + side, 'ball_' + side)]
        if not sole:
            continue
        p = np.stack([r[sole] for r in outlines]) + travel[:, None, :]
        low = p[:, :, 2].min(axis=1)
        raised = False
        for i in range(1, len(low)):
            raised |= low[i-1] > .037
            if (not raised) or low[i] > .011:
                continue
            raised = False
            if not leap and rng.random() > .56:
                continue
            at = p[i, p[i, :, 2] <= low[i] + .02, :2].mean(axis=0)
            impact = max(0., (low[i-1] - low[i]) / dt)
            count = 3 if leap else int(rng.integers(1, 3))
            for _ in range(count):
                origin = at + (sign * rng.uniform(.066, .146), rng.uniform(-.135, -.035))
                az = rng.uniform(.15, 1.53)
                direction = np.array([sign * math.cos(az), -math.sin(az)])
                power = min(2.6, .69 + .33 * impact + .093 * speed) * rng.uniform(.65, 1.06)
                velocity = direction * (power * rng.uniform(.6, 1.74))
                leaves.append((i, origin, velocity, power, rng.uniform(-math.pi, math.pi),
                               rng.uniform(-5., 5.), rng.uniform(.055, .108)))
    if not leaves:
        return lambda frame: None

    batch = stage.Batch()
    shades = [stage.material('Birch', c, .52) for c in stage.BIRCH_SHADES]
    for _ in leaves:
        batch.add(shades[int(rng.integers(len(shades)))], stage.BIRCH, stage.BIRCH_FACES)
    obj = batch.build('Scuffed leaves')
    shape = np.array(stage.BIRCH)

    def update(frame):
        if frame is None:
            obj.hide_render = True
            return
        coords = []
        for start, origin, velocity, up, az, spin, size in leaves:
            t = max(0., (frame - start) * dt)
            # Ballistic rise and fall, then friction against wet concrete.
            end = 2. * up / 9.81
            air = min(t, end)
            phase = air / end
            lift = air * (up - 4.905 * air)
            slip = (1. - math.exp(-17. * (t - air))) / 17.
            xy = origin + velocity * (1. - math.exp(-2. * (air + slip))) * .5
            yaw = az + spin * (phase + slip)
            roll = 1.18 * math.sin(math.tau * phase)
            c, s = math.cos(yaw), math.sin(yaw)
            u, v, w = (shape * size).T
            cross = v * math.cos(roll) - w * math.sin(roll)
            z = w * math.cos(roll) + v * math.sin(roll)
            coords.append(np.column_stack((xy[0] + c*u - s*cross, xy[1] + s*u + c*cross,
                                           z - z.min() + lift + .0007)))
        obj.data.vertices.foreach_set('co', np.asarray(coords, np.float32).ravel())
        obj.data.update()

    return update



def impacts(actor, poses, dt, hit):
    """Track the plated fist and the supporting hand separately during a slam."""
    groups = actor.vertex_groups
    owners = [groups[max(v.groups, key=lambda g: g.weight).group].name for v in actor.data.vertices]
    points = np.stack(poses)
    for side in ('r', 'l'):
        fingers = ('hand', 'thumb', 'index', 'middle', 'ring', 'pinky')
        hand = [i for i, g in enumerate(owners) if g.endswith('_' + side) and g.startswith(fingers)]
        low = points[:, hand, 2]
        frame, index = np.unravel_index(low.argmin(), low.shape)
        p = points[frame, hand[index]].copy()
        if abs(frame * dt - hit) > .12 or p[2] > .04:
            raise ValueError(f'No ground contact for {side} hand: {p[2]:.3f} m at {frame * dt:.3f} s')
        p[2] = .009
        yield p, frame * dt - hit


def cue(who, clip, info, ports, dt, fists):
    acid = clip == 'Spit' and who != 'gas'
    fumes = clip == 'Spit' and who == 'gas'
    sparks = clip == 'Bite' and who == 'chainsawhead'
    bite = clip == 'Bite' and who in ('sharkhead', 'frog')
    ground = clip == 'Slam'
    rally = clip == 'Scream' and who in ('incubus', 'witch')
    drain = clip == 'Bite' and who == 'succubus'
    if not any((acid, fumes, sparks, bite, ground, rally, drain)):
        return lambda i: None
    hit = info['hit']
    centre = ports[round(hit / dt)].copy()
    if fumes:
        cloud = gas_volume()
        return lambda i: cloud(i * dt - hit, centre)
    count = 320 if acid else 40 if bite else 96
    rng = np.random.default_rng(42)
    angle = rng.uniform(-np.pi, np.pi, count)
    horizontal = np.stack((np.sin(angle), np.cos(angle), np.zeros(count)), axis=1)
    velocity = rng.normal(0., .66, (count, 3))
    start = np.zeros((count, 3)) + centre
    when = rng.uniform(-.02, .10, count)
    bright = None
    size, length, life = .008, 1.5, .45
    if sparks:
        colour, bright = (.99, .56, .06), (14., 5., .83)
        velocity += (-.6, -1.6, -.38)
        velocity *= rng.uniform(.72, 2.9, (count, 1))
        size, length, life = .0029, 8.5, .35
    elif acid or bite:
        colour = (.143, .169, .012) if acid else (.81, .78, .57)
        if acid:
            velocity += (0., -3.5, 1.06)
            velocity *= rng.uniform(.26, 1.43, (count, 1))
            # The fastest droplets leave the front and sides of the jet.
            velocity[::3] += (0., -3.4, 2.1)
            velocity[1::5] *= (.78, 1.46, 1.5)
            size, length, life = .006, 2.35, .56
            when = rng.uniform(-.01, .245, count)
        else:
            velocity += (0., -.95, .18)
            size, length, life = .004, 2.25, .26
    elif ground:
        colour = (.17, .126, .082)
        for side, (point, delay) in enumerate(fists):
            start[side::2] = point
            when[side::2] = delay + rng.uniform(0., .05, count // 2)
        velocity = horizontal * rng.uniform(.6, 2.9, (count, 1))
        velocity[:, 2] = rng.uniform(.3, 2.52, count)
        size = .014
    else:
        bright = (1.49, 5.2, 2.56) if who == 'witch' else (7., 2.34, .56)
        if drain:
            bright = (6., .36, .12)
        colour = tuple(c / 7. for c in bright)
        if rally:
            start += horizontal * rng.uniform(.12, .48, (count, 1))
            start[:, 2] -= rng.uniform(.12, 1.52, count)
            velocity = horizontal * rng.uniform(.2, 1.26, (count, 1))
            velocity[:, 2] = rng.uniform(.52, 2.1, count)
        else:
            velocity += (0., -2., 0.)
        size, length, life = .006, 2.2, .85 if rally else .46
        when = rng.uniform(-.18, .35, count)
    if sparks or acid or bite or drain:
        # A spray lasts several frames. Each droplet leaves its own position
        # on the moving jaw or blade. A drain follows the reverse path.
        times = np.arange(len(ports)) * dt
        for axis in range(3):
            start[:, axis] = np.interp(hit + when + (life if drain else 0.), times, ports[:, axis])
    if sparks or rally or drain:
        lamp = bpy.data.lights.new('Pulse', 'POINT')
        bulb = bpy.data.objects.new('Pulse', lamp)
        bpy.context.scene.collection.objects.link(bulb)
        bulb.location = centre + (0., -.26, -.12)
        lamp.color = tuple(c / max(bright) for c in bright)
        lamp.shadow_soft_size = .23
    mat = stage.material('Trace', colour, .13 if acid or bite else .25, bright)
    if acid or bite:
        bsdf = mat.node_tree.nodes.get('Principled BSDF').inputs
        bsdf['IOR'].default_value = 1.35
        bsdf['Coat Weight'].default_value = .46
        bsdf['Transmission Weight'].default_value = .26 if acid else .48
    pour = jet(ports, hit, dt, mat, who == 'glutton') if acid else None
    draw = streaks(count, mat, acid or bite)
    radii = rng.uniform(.25, 1.25, count) * size
    gravity = np.array([0., 0., -.78 if rally else -.04 if drain else -9.81])

    def step(i):
        t = i * dt - hit
        if pour:
            pour(t)
        if sparks or rally or drain:
            lamp.energy = (48 if rally else 26) * math.exp(-abs(t) * (3.4 if rally else 9.))
        age = t - when
        elapsed = (life - age if drain else age)[:, None]
        point = start + (velocity + .5 * gravity * elapsed) * elapsed
        visible = (age >= 0) & (age < life) & (point[:, 2] > 0.)
        extent = radii * visible * np.clip((life - age) * 7., 0., 1.)
        draw(point, velocity + gravity * elapsed, extent, length)

    return step
