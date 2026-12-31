"""Make a silent multiview camera study of a real zombie model and its clips.

Run this from the repository root in Blender. See zreport/gallery.md.
A film has a full-body orbit, an optional leap or charge and a closer action.
Every view uses the exported, skinned LOD 0 mesh.
"""
import argparse
from dataclasses import dataclass
import hashlib
import json
from math import cos, radians, sin, sqrt
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_chars as C
from zombies import bake, gallery_effects, gallery_stage, review
from zombies.motion import FPS
from zombies.sheets import pose
from zombies.specialists import chain, jaws

# Gait, action, camera angle at contact (positive = from the actor's left).
CAST = {
    'avg_worker': ('Walk1', 'Bite', 14),
    'avg_jacket': ('Walk2', 'AttackR', -28),
    'avg_vest': ('Walk3', 'AttackL', 43),
    'avg_suit': ('Walk1', 'AttackBoth', 14),
    'avg_maimed': ('Walk2', 'AttackR', 31),
    'avg_crawler': ('Crawl', 'CrawlAttack', -30),
    'thin_ribs': ('Run1', 'AttackR', -36),
    'thin_jaw': ('Run2', 'AttackL', 27),
    'thin_lurker': ('Run2', 'AttackBoth', -15),
    'fem_blouse': ('Walk3', 'AttackL', -30),
    'fem_sport': ('Run2', 'AttackR', 35),
    'fem_scream': ('Walk3', 'Scream', -21),
    'fat_shirt': ('BellyWalk', 'AttackR', -30),
    'fat_bare': ('BellyWalk', 'AttackBoth', 38),
    'brute': ('BruteWalk', 'Slam', -39),
    'siren': ('SirenRun', 'Scream', -21),
    'glutton': ('BellyWalk', 'Spit', 49),
    'sprinter': ('Run1', 'AttackR', -32),
    'jumper': ('Run2', 'AttackBoth', 33),
    'frog': ('Run1', 'Bite', 14),
    'vomit': ('BellyWalk', 'Spit', -55),
    'gas': ('BellyWalk', 'Spit', 33),
    'sharkhead': ('Run1', 'Bite', 51),
    'chainsawhead': ('Walk2', 'Bite', 62),
    'pinhead': ('BruteWalk', 'Slam', 42),
    'succubus': ('Run2', 'Bite', 14),
    'incubus': ('Walk3', 'Scream', 23),
    'witch': ('Walk1', 'Scream', -26),
}


@dataclass
class Take:
    clip: str
    seconds: float
    view: str
    speed: float = 1.

    @property
    def length(self):
        return round(self.seconds * FPS / self.speed)


def takes(who, clips):
    gait, attack, _ = CAST[who]
    yield Take(gait, 5., 'orbit')
    if who in ('brute', 'pinhead'):
        # The slam needs a wide view all the way to the ground. Catch
        # the giant's face from the opposite shoulder before the attack.
        yield Take('Roar', clips['Roar']['dur'], 'portrait')
    if who in ('frog', 'jumper', 'thin_lurker'):
        rise, _, _ = leap(who)
        # A short slow-motion tracking shot through the entire jump.
        yield Take('Leap', (.635 if who == 'thin_lurker' else sqrt(8 * rise / 9.81)) + .47, 'leap', .75)
    if who in ('sprinter', 'sharkhead', 'pinhead'):
        clip = 'Charge' if who == 'pinhead' else 'Run2'
        speed = {'sprinter': 9.2, 'sharkhead': 6.8, 'pinhead': 9.4}[who]
        yield Take(clip, 1.33 * speed / clips[clip]['speed'], 'rush', speed / clips[clip]['speed'])
    yield Take(attack, clips[attack]['dur'], 'action', min(.93, clips[attack]['dur'] / 1.9))


def leap(who):
    # Height, forward travel and camera azimuth.
    return {'jumper': (1.85, 7.6, 66), 'frog': (.89, 3.9, -72), 'thin_lurker': (.55, 5., 74)}[who]


def sample(take, i, who, clips):
    """Time on the actual animation and world-space root translation."""
    t = i / FPS * take.speed
    clip = take.clip
    offset = np.zeros(3)
    if take.view == 'leap':
        rise, length, _ = leap(who)
        duration = .635 if who == 'thin_lurker' else sqrt(8 * rise / 9.81)
        phase = min(t / duration, 1.)
        offset[1:] = length * (.5 - phase), 4. * rise * phase * (1. - phase)
        if t < duration:
            return clip, phase, offset
        t, clip = t - duration, 'LeapLand'
    info = clips[clip]
    if 'speed' in info:
        offset[1] = (take.seconds / 2. - t) * info['speed']
    u = t / info['dur']
    return clip, u % 1 if info['loop'] else min(u, 1.), offset


def smooth(rows, radius):
    """Symmetric camera damping without a lag on the descending arm."""
    w = np.hanning(radius * 2 + 3)[1:-1]
    padded = np.pad(rows, ((radius, radius), (0, 0)), mode='edge')
    return np.stack([np.convolve(r, w / w.sum(), mode='valid') for r in padded.T], axis=1)


def skin(actor, graph):
    obj = actor.evaluated_get(graph)
    mesh = obj.data
    coords = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get('co', coords)
    matrix = np.array(obj.matrix_world)
    return coords.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def pose_bounds(arm, actor, clip, u, graph):
    pose(arm, clip, u)
    vertices = skin(actor, graph)
    face = np.array(arm.matrix_world @ arm.pose.bones['head'].head)
    chest = np.array(arm.matrix_world @ arm.pose.bones['spine_03'].head)
    return vertices, face, chest


def ground_track(arm, actor, graph):
    """Match the contact patch of the crowd shader, including between keys.

    Cycles interpolates *rotations* down a chain of joints. The game blends
    two final skin matrices. During a sprint this moves a sole by up to 2 cm.
    For the gallery keep the smooth articulated pose and translate the whole
    body so that its support follows the two keyed soles, also mid-exposure.
    """
    cache = {}

    def key(clip, n, steps):
        if (clip, n) not in cache:
            cache[clip, n] = pose_bounds(arm, actor, clip, n / steps, graph)[0]
        return cache[clip, n]

    def align(clip, u, current=None):
        steps = round(np.ptp(bpy.data.actions[clip].frame_range))
        f = np.clip(u, 0., 1.) * steps
        n = int(f)
        k = f - n
        if min(k, 1. - k) < 1e-6:
            return np.zeros(3)
        if current is None:
            current = pose_bounds(arm, actor, clip, f / steps, graph)[0]
        a, b = key(clip, n, steps), key(clip, n + 1, steps)
        z = (1. - k) * a[:, 2] + k * b[:, 2]
        low, actual = z.min(), current[:, 2].min()
        # Ease out over 3 cm as the last toe leaves the floor.
        weight = np.clip((.036 - min(low, actual)) / .03, 0., 1.)
        if weight == 0.:
            return np.zeros(3)
        patch = z < low + .006
        shift = ((1. - k) * a[patch] + k * b[patch] - current[patch]).mean(axis=0)
        shift[2] = low - actual
        return shift * weight * weight * (3. - 2. * weight)

    return align


def clip_duration(clip, who, clips):
    if clip == 'Leap':
        rise, _, _ = leap(who)
        return .635 if who == 'thin_lurker' else sqrt(8. * rise / 9.81)
    return clips[clip]['dur']


def axes(angle, elevation):
    az, tilt = radians(angle), radians(elevation)
    right = np.array([cos(az), sin(az), 0.])
    eye = np.array([sin(az) * cos(tilt), -cos(az) * cos(tilt), sin(tilt)])
    return right, np.cross(eye, right), eye


def required_distance(points, centre, frame, lens, fill):
    # Closest perspective camera including the projecting arms and weapon.
    x, y, depth = (points - centre).dot(np.asarray(frame).T).T
    return (depth + np.maximum(abs(x) * 1.25, abs(y)) * lens / (18. * fill)).max()


def close_shot(take):
    return take.view == 'portrait' or (take.view == 'action' and take.clip != 'Slam')


def skull(actor):
    head = actor.vertex_groups['head'].index
    vertices = [v.index for v in actor.data.vertices
                if any(g.group == head and g.weight > .45 for g in v.groups)]
    if not vertices:
        raise ValueError(f'No weighted head on {actor.name}')
    return vertices


def lens_plan(who, h, take, i, points, face, chest):
    t = i / (take.length - 1)
    view = take.view
    crawl = who == 'avg_crawler'
    if close_shot(take):
        side = CAST[who][2]
        angle = side + (1. - 2*t) * (18 if side >= 0 else -18)
        elevation = -6. + t * 9. if not crawl else 11.
        if take.clip == 'Bite' and who != 'chainsawhead':
            # See the jaw close over the near forearm.
            elevation += 13. if who == 'sharkhead' else 7.
        centre = face * .64 + chest * .36
        centre[1] -= .094
        height = h * .526
        if who in ('chainsawhead', 'sharkhead', 'frog'):
            centre[1] -= .23 if who == 'chainsawhead' else .08
            height *= 1.35 if who == 'chainsawhead' else 1.12
        if who in ('succubus', 'incubus', 'witch'):
            height *= 1.35
            centre[2] += .065
        if crawl:
            centre[2] += .02
            height = .84
        if view == 'portrait':
            angle = (27. - t * 38.) * (1 if who == 'brute' else -1)
            elevation = -10. + t * 16.
            centre = face * .71 + chest * .29
            height = h * (.52 if who == 'pinhead' else .43)
        if take.clip == 'Spit':
            centre[1] -= .12
            height *= 1.40
        lens = 56.
        distance = height * (1.04 - t * .11) * lens / 36.
    else:
        centre = (points.max(0) + points.min(0)) / 2.
        if view == 'orbit':
            sign = 1 if CAST[who][2] > 0 else -1
            angle = sign * (-24. + 360. * t - 20. * sin(t * 6.283))
            elevation = 6.5 + 9.5 * sin(t * 6.283 - .7) if not crawl else 21. + 12. * sin(t * 6.283)
            lens = 63.
        elif view == 'leap':
            angle = leap(who)[2] * (1.24 - .85 * t)
            elevation = 5. - sin(t * 3.1416) * 12.
            lens = 43.
        elif view == 'rush':
            angle = (83. - t * 62.) * (-1 if who == 'sprinter' else 1)
            elevation = -7. + t * 8.
            lens = 42.
        else:  # Both hands and the floor must stay in the picture at impact.
            angle = CAST[who][2] * (1.22 - .52 * t)
            elevation = 2. + sin(t * 3.1416) * 8.
            lens = 48.
        distance = required_distance(points, centre, axes(angle, elevation), lens, .865)
    return [*centre, distance, angle, elevation, lens, *face]


def plan(arm, actor, who, size, take, clips, bind):
    """Inspect every pose first, then fit a smooth dolly to the projection."""
    arm.matrix_world = bind
    graph = bpy.context.evaluated_depsgraph_get()
    align = ground_track(arm, actor, graph)
    rows, outlines, ports, offsets = [], [], [], []
    shifts = np.zeros((take.length, 3, 3))
    for i in range(take.length):
        clip, u, offset = sample(take, i, who, clips)
        points, face, chest = pose_bounds(arm, actor, clip, u, graph)
        rows.append(lens_plan(who, size, take, i, points, face, chest))
        outlines.append(points)
        port = gallery_effects.outlet(arm, who)
        shifts[i, 1] = align(clip, u, points)
        offsets.append(offset + shifts[i, 1])
        ports.append(port + offsets[-1])
    data = np.asarray(rows)
    close = close_shot(take)
    data[:, :3] = smooth(data[:, :3], 8 if close else 18)
    if close:
        # Keep projecting parts of the skull, including the moving saw, inside
        # the close shot. The bone itself can be 80 cm behind the blade tip.
        vertices = skull(actor)
        outlines = [p[vertices] for p in outlines]
        mid = np.array([(p.max(0) + p.min(0)) * .5 for p in outlines])
        gear = who in ('chainsawhead', 'sharkhead', 'frog')
        weight = .68 if gear else .27
        data[:, :3] += (smooth(mid, 9) - data[:, :3]) * weight
        data[:, 7:] += (mid - data[:, 7:]) * (.64 if gear else .4)
    for i, row in enumerate(data):
        tight = required_distance(outlines[i], row[:3], axes(*row[4:6]), row[6], .81 if close else .865)
        row[3] = max(row[3], tight) if close else tight
    # Every sample of the smoothed envelope includes the original distance.
    # A hand can swing forward and back in less time than the lens can zoom.
    dist = data[:, 3]
    envelope = np.array([max(dist[max(0, i-14):i+15]) for i in range(len(dist))])
    data[:, 3] = smooth(envelope[:, None], 14)[:, 0]
    dt = take.speed / FPS
    info = clips[take.clip]
    exposure = shutters(data)
    for i, shutter in enumerate(exposure):
        clip, u, _ = sample(take, i, who, clips)
        step = shutter * .5 * dt / clip_duration(clip, who, clips)
        shifts[i, 0] = align(clip, u - step)
        shifts[i, 2] = align(clip, u + step)
    fists = []
    if take.clip == 'Slam':
        world = [p + off for p, off in zip(outlines, offsets, strict=True)]
        fists = list(gallery_effects.impacts(actor, world, dt, info['hit']))
    cues = gallery_effects.cue(who, take.clip, info, np.stack(ports), dt, fists)
    litter = None
    if who != 'avg_crawler' and take.view in ('orbit', 'rush', 'leap'):
        litter = gallery_effects.footfalls(actor, outlines, offsets, dt, take.view == 'leap')
    return data, cues, litter, shifts, exposure


def shutters(rows):
    """Use a short tracking exposure. Shorten it on a fast turn of the head.

    Estimate head travel in units of picture height, independent of resolution.
    A symmetric three-frame peak avoids a slow shutter just before an impact.
    """
    face = []
    for row in rows:
        delta = row[-3:] - row[:3]
        right, up, eye = axes(*row[4:6])
        scale = row[6] / (36. * max(.01, row[3] - delta.dot(eye)))
        face.append(np.array([delta.dot(right), delta.dot(up)]) * scale)
    speed = np.linalg.norm(np.diff(face, axis=0), axis=1)
    peak = np.maximum(np.r_[speed, 0.], np.r_[0., speed])
    # About three pixels at 1080 x 1350. The orbit has time to streak
    # the railings while the eye and the outline of the jaw stay sharp.
    return np.minimum(.24, .0023 / np.maximum(.001, peak))


def render_frame(scene, arm, take, who, clips, i, shutter, track, file):
    """Expose the real moving scene, including the camera and local effects.

    Cycles evaluates the armature before and after the current time on its
    own clock. Translate those times back to frames of this take so that
    root travel, focus, chain links and droplets follow the same shutter.
    """
    clip, phase, _ = sample(take, i, who, clips)
    pose(arm, clip, phase)
    start, end = bpy.data.actions[clip].frame_range
    rate = (end - start) * take.speed / (FPS * clip_duration(clip, who, clips))
    middle = scene.frame_current_final
    scene.render.use_motion_blur = bool(shutter > 0.)
    scene.render.motion_blur_shutter = max(.001, rate * shutter)

    def advance(current):
        step = (current.frame_current_final - middle) / rate
        track(i + step)

    track(float(i))
    handlers = bpy.app.handlers.frame_change_pre
    handlers.append(advance)
    try:
        # A stopped render must leave the frame eligible for --resume.
        pending = file.with_suffix('.partial.png')
        scene.render.filepath = str(pending.resolve())
        bpy.ops.render.render(write_still=True)
        pending.replace(file)
    finally:
        handlers.remove(advance)


def expose(scene, lights, arm, take, who, clips, bind, i, row, turn, jaw, clock, shift):
    clip, _, offset = sample(take, i, who, clips)
    offset += shift
    arm.matrix_world = Matrix.Translation(Vector(offset)) @ bind
    t = i / FPS * take.speed
    if jaw:
        jaw(t - clips[clip]['hit'] if clip == 'Bite' else -1.)
    if turn:
        turn(clock + t)
    cam = scene.camera
    centre, distance, angle, elevation, lens, head = row[:3], row[3], row[4], row[5], row[6], row[-3:]
    target = centre + offset
    view = axes(angle, elevation)[2]
    C.look_at(cam, target + view * distance, target)
    cam.data.lens = lens
    focus = distance - float((head - centre).dot(view))
    cam.data.dof.focus_distance = focus
    cam.data.dof.aperture_fstop = 4.0 if take.view == 'action' else 2.15
    for lamp, home in lights:
        lamp.location = home + Vector(offset * (1., 1., .42))


def audit(scene, actor, arm, take, who, clips, frames, exposure, track):
    """Check the moving mesh and the camera at shutter open, middle and close."""
    graph = bpy.context.evaluated_depsgraph_get()
    visible = skull(actor) if close_shot(take) else slice(None)
    floor, edge = float('inf'), 0.
    for i in frames:
        clip, u, _ = sample(take, i, who, clips)
        rate = take.speed / (FPS * clip_duration(clip, who, clips))
        for dt in (-.5 * exposure[i], 0., .5 * exposure[i]):
            pose(arm, clip, np.clip(u + dt * rate, 0., 1.))
            track(float(i + dt))
            bpy.context.view_layer.update()
            points = skin(actor, graph)
            camera = scene.camera
            view = np.array(camera.matrix_world.inverted())
            p = points[visible] @ view[:3, :3].T + view[:3, 3]
            scale = camera.data.lens / camera.data.sensor_height
            plane = np.abs(p[:, :2] * [1.25, 1.]) * (2. * scale / -p[:, 2:])
            if not (p[:, 2].max() < 0. and plane.max() < .95 and points[:, 2].min() >= 0.):
                raise ValueError(f'{who} {take.view} {i + dt:.3f}: '
                                 f'edge {plane.max():.4f}, floor {points[:, 2].min():.6f} m')
            edge = max(edge, plane.max())
            floor = min(floor, points[:, 2].min())
    print(f'{who} {take.view}: {len(frames)} frames, floor {floor * 1000:.3f} mm, '
          f'edge {edge:.4f}', flush=True)


def production_id():
    """Keep a resumed orbit in the same scene and under the same lighting."""
    digest = hashlib.sha256()
    for path in (__file__, gallery_stage.__file__, gallery_effects.__file__, review.__file__,
                 chain.__file__, jaws.__file__):
        digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def study(who, dest, options, entry, clips):
    special = 'source' in entry
    raw = options.raw / ('specialists' if special else '') / ('zombies_' + entry['rig'] + '.glb')
    scene, arm = review.setup(str(raw.resolve()), who, False)
    if bake.device() == 'OPTIX':
        scene.cycles.denoiser = 'OPTIX'
        scene.cycles.denoising_use_gpu = True
    actor = scene.objects['z_' + who]
    lamps = gallery_stage.setup(scene, entry['h'], options.samples, options.width)
    bind = arm.matrix_world.copy()
    turn = chain.preview(actor.data) if who == 'chainsawhead' else None
    jaw = jaws.preview(actor.data, who == 'frog') if who in ('frog', 'sharkhead') else None
    dest.mkdir(exist_ok=True, parents=True)
    index, manifest = 0, []
    shots = list(takes(who, clips))
    for take in shots:
        item = dict(clip=take.clip, view=take.view, first=index, frames=take.length, speed=take.speed)
        if 'hit' in clips[take.clip]:
            item['contact'] = index + round(clips[take.clip]['hit'] / take.speed * FPS)
        manifest.append(item)
        index += take.length
    info = dict(id=who, width=options.width, height=options.width * 5 // 4, fps=FPS, frames=index,
                samples=options.samples, blur=not options.sharp, shots=manifest,
                source=hashlib.sha256(raw.read_bytes()).hexdigest(),
                scene=production_id(), blender=bpy.app.version_string)
    sheet = dest / 'camera.json'
    if any(dest.glob('[0-9]*.png')):
        if not sheet.is_file() or json.loads(sheet.read_text()) != info:
            raise ValueError(f'Unmatched frames in {dest}. Use a fresh output folder.')
    else:
        pending = sheet.with_suffix('.partial.json')
        pending.write_text(json.dumps(info, indent=2) + '\n')
        pending.replace(sheet)

    def shoot(take, index, frames):
        if turn:
            turn(index / FPS)
        if jaw:
            jaw(-1.)
        rows, cue, litter, shifts, exposure = plan(arm, actor, who, entry['h'], take, clips, bind)

        def track(frame):
            at = min(len(rows) - 1, max(0, round(frame)))
            dx = np.clip(2. * (frame - at) / exposure[at], -1., 1.)
            shift = shifts[at, 1] * (1. - abs(dx)) + shifts[at, 2 if dx >= 0. else 0] * abs(dx)
            frame = min(len(rows) - 1., max(0., frame))
            lo = int(frame)
            hi = min(lo + 1, len(rows) - 1)
            row = rows[lo] + (frame - lo) * (rows[hi] - rows[lo])
            expose(scene, lamps, arm, take, who, clips, bind, frame, row, turn, jaw, index / FPS, shift)
            cue(frame)
            if litter:
                litter(frame)

        if options.audit:
            widths = np.zeros_like(exposure) if options.sharp else exposure
            audit(scene, actor, arm, take, who, clips, frames, widths, track)
        else:
            for i in frames:
                render_frame(scene, arm, take, who, clips, i, 0. if options.sharp else exposure[i],
                             track, dest / f'{index+i:04}.png')
        if litter:
            litter(None)

    for take, item in zip(shots, manifest, strict=True):
        index = item['first']
        chosen = range(take.length)
        if options.contact:
            chosen = {round(q * (take.length - 1) / 5.) for q in range(6)}
            if 'contact' in item:
                chosen.add(item['contact'] - index)
            chosen = sorted(chosen)
        frames = [n for n in chosen if (not options.only or index+n in options.only)
                  and (not options.resume or not (dest / f'{index+n:04}.png').is_file())]
        if frames:
            shoot(take, index, frames)
    print(f"{who}: {info['frames']} frames, {len(manifest)} camera angles", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('actors', nargs='*')
    parser.add_argument('--width', type=int, default=1080)
    parser.add_argument('--samples', type=int, default=64)
    parser.add_argument('--contact', action='store_true', help='render each hit and six frames of each shot')
    parser.add_argument('--only', type=int, nargs='+')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--audit', action='store_true', help='check framing and ground contact without rendering')
    parser.add_argument('--sharp', action='store_true', help='disable the tracking shutter')
    parser.add_argument('--raw', type=Path, default=Path('data/glb'))
    options = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    if options.resume and options.audit:
        parser.error('Use --audit separately so it also checks frames already rendered')
    if options.width <= 0 or options.width % 8 or options.samples <= 0:
        parser.error('Use a positive width divisible by eight and a positive sample count')
    for name in options.actors:
        if name not in CAST:
            parser.error('Unknown actor: ' + name)
    base = json.loads(Path('web/public/zombies_meta.json').read_text())
    extra = json.loads((options.raw / 'specialists/pack/specialists.json').read_text())
    looks = {i['id']: i for i in base['looks'] + extra['looks']}
    clips = {**base['clips'], **extra['clips']}
    assert looks.keys() == CAST.keys()
    for who in options.actors or CAST:
        study(who, options.out / who, options, looks[who], clips[looks[who]['rig']])


if __name__ == '__main__':
    main()
