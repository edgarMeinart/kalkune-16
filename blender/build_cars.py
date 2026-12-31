"""The check and the pictures of the clips on a car and the BTR (zombies/on_cars.py), for the game Kalkune (#224). build_clips.py makes the file.
The vehicles are unpacked in data/glb/cars: `bun tools/unpack.mjs models/car.glb data/glb/cars/car.glb` of Kalkune, the same for btr.glb.

  python3 blender/build_cars.py make <dir of the unpacked zombies_<rig>.glb> <game/zombies/car_clips.json of Kalkune>
  python3 blender/build_cars.py check <the same dir> [rig ...] [clip ...]
  python3 blender/build_cars.py sheets <the same dir> <rig> [clip ...]    -> blender/previews/cars_<rig>_<clip>.png
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_clips as B     # noqa: E402
from zombies import on_cars as K     # noqa: E402

DEEP = .04          # m


def places(name):
    """The spaces in which a clip has to be clean: its start, or each slot that it plays in."""
    if name in K.CLIMBS:
        return [(name, K.start_place(K.CLIMBS[name]))]
    if name == 'TopSight':
        return [('sight', K.slot_place(K.BTR, 5))]
    return [(f'{("car", "btr")[c]} {i}', K.slot_place(c, i)) for c in (0, 1) for i, s in enumerate(K.SLOTS[c]) if 'turret' not in s]


def tilt(c, place, name):
    """In a slot the root has the slope of the plate."""
    if name in K.CLIMBS or name == 'TopSight':
        return c.way
    way = c.way.copy()
    car = place.car
    way[:, 4] = next(s['up'] for s in K.SLOTS[car] if 'at' in s and abs(s['at'][0] - place.at[0]) < .01 and abs(s['at'][1] - place.at[2]) < .01)
    if name.startswith('TopSlide'):          # the game moves the root to the edge
        side = {'L': 1, 'R': -1, 'B': 0}[name[-1]]
        a = place.M @ np.array([side, 0, 1.0 if not side else 0.0])
        t = np.arange(c.n) / 30
        go = (edge(place, (a[0], a[2])) + .12) * np.clip(t / K.LEAVES, 0, 1) ** 1.6
        way[:, 0 if side else 1] += go * (side or -1)
    return way


def check(folder, only):
    bad = 0
    rigs = [r for r in K.RIGS if r in only] or K.RIGS
    names = [k for k in only if k not in K.RIGS]
    for rig in rigs:
        d = B.Files(folder, rig)
        m = K.rider(d)
        for name, c in m.make(names).items():
            pts, H = d.skin.points(c), c.heads()
            owner = d.skin.j[np.arange(d.skin.j.shape[0]), d.skin.w.argmax(1)]
            for title, pl in places(name):
                keep, c.way = c.way, tilt(c, pl, name)
                fall = name.startswith('TopSlide') or name == 'TopThrown'
                end = round(K.LEAVES * 30) if fall else c.n
                v, h = m.at(c, pl, pts)[:end], m.at(c, pl, H)[:end]
                dd = K.hull(pl.car).depth(v)
                deep = dd.max()
                part = 100 * (dd > DEEP).mean(1).max()
                i = dd.max(1).argmax()
                v_max = np.linalg.norm(np.diff(h, axis=0), axis=2)
                jump = v_max.max() * 30 if end > 1 else 0
                j = np.unravel_index(v_max.argmax(), v_max.shape)
                gap = contact(m, c, pl, name, d)[:end]
                if fall:
                    gap = gap[:2]
                g = np.nanmax(np.abs(gap)) if np.isfinite(gap).any() else 0
                free = np.isnan(gap).all(1)[round(.45 * c.n):].mean() if name in K.CLIMBS and name != 'BtrTurret' else 0       # nothing holds it
                wrong = part > 1.5 or deep > .13 or g > .055 or jump > (15 if name in K.CLIMBS else 17) or free > .12 or (name in K.CLIMBS and v[..., 1].min() < -.08)
                bad += wrong
                print('FAIL' if wrong else 'ok  ', f'{rig:4} {name:9} {title:9} in the vehicle {deep:.3f} m at {i / 30:.2f} s ({d.r.bones[owner[dd[i].argmax()]]}), {part:.1f} % over 4 cm; hands and feet {g:.3f} m off'
                      f' ({np.nanargmax(np.abs(gap)) // gap.shape[1] / 30 if g else 0:.2f} s); free {free:.2f}; ground {v[..., 1].min():.3f}; quickest {jump:.1f} m/s ({d.r.bones[j[1]]} {j[0] / 30:.2f} s)')
                c.way = keep
    return bad


def contact(m, c, pl, name, d):
    """m from the plate to each palm and each ankle that holds a place, for each frame: (n, 4), nan = it holds none."""
    r = d.r
    out = np.full((c.n, 4), np.nan)
    H = c.heads()
    p = c.holds
    from zombies import quat as Q
    for i, s in enumerate('lr'):
        palm = H[:, r.idx[f'hand_{s}']] + Q.rot(c.G[:, r.idx[f'hand_{s}']], m.palm[s])
        v = m.at(c, pl, palm[:, None])[:, 0]
        on = p[f'G{s}'] > .98
        for k in np.nonzero(on)[0]:
            out[k, i] = near(pl, v[k])
        a = m.at(c, pl, H[:, r.idx[f'foot_{s}']][:, None])[:, 0]
        on = (p[f'W{s}'] > .98) & (p[f't{s}'] > 163)
        for k in np.nonzero(on)[0]:
            e = near(pl, a[k] - (0, .075, 0))
            out[k, 2 + i] = e if abs(e) < .3 else np.nan           # past the edge of the plate
    return out


def near(pl, v):
    """How far the point is over or under the plate, along the normal."""
    o, f, z = pl.into(v)
    return (z - pl.top(o, f)) * pl.normal(o, f)[2]


def make(folder, path):
    """{clips: {name: {vehicle, slot, from, start: [x, z, yaw], s, way: [[o, f, z, yaw, up] of each frame at 30 a second]}}, slots: [car, btr], ...}"""
    clips = {}
    for rig in K.RIGS:
        for name, c in K.rider(B.Files(folder, rig)).make(K.CLIMBS).items():
            k = K.CLIMBS[name]
            now = dict(vehicle=k['car'], slot=k['slot'], by=k['by'], s=round((c.n - 1) / 30, 4), way=[[round(float(x), 3) for x in w] for w in c.way])
            now['start'] = [round(float(x), 3) for x in k['start']] if isinstance(k['start'], tuple) else k['start']
            assert clips.setdefault(name, now) == now, (rig, name)
    slots = []
    for car in (0, 1):
        rows = []
        for i, s in enumerate(K.SLOTS[car]):
            pl = K.slot_place(car, i)
            row = dict(at=[round(float(x), 3) for x in pl.at], yaw=s['yaw'], up=round(s["up"], 3))
            if 'turret' in s:
                row = dict(turret=[round(float(x), 3) for x in s['turret']], yaw=s['yaw'], up=round(s["up"], 3))
            else:
                row['edge'] = {t: edge(pl, w) for t, w in dict(left=(-1, 0), right=(1, 0), back=(0, 1), front=(0, -1)).items()}
            rows.append(row)
        slots.append(rows)
    tops = dict(TopBeat=dict(s=1.4, hits=[K.HIT]), TopFists=dict(s=round(32 / 30, 4), hits=list(K.HITS)), TopHold=dict(s=1.6), TopSight=dict(s=1.6), TopSlideL=dict(s=1.0), TopSlideR=dict(s=1.0), TopSlideB=dict(s=1.0), TopThrown=dict(s=1.0))
    with open(path, 'w') as f:
        rows = lambda a: ',\n'.join(f'  {json.dumps(k)}: {json.dumps(v)}' for k, v in a.items())
        f.write('{\n "leaves": %s,\n "slots": [\n%s\n ],\n "tops": {\n%s\n },\n "climbs": {\n%s\n }\n}\n' % (K.LEAVES, ',\n'.join('  ' + json.dumps(r) for r in slots), rows(tops), rows(clips)))


def edge(pl, way):
    """m from the root of a slot to the edge of its plate, in the axes of the vehicle (x, z)."""
    h, y = K.hull(pl.car), pl.at[1]
    for d in np.arange(.1, 4, .02):
        t = h.top(pl.at[0] + way[0] * d, pl.at[2] + way[1] * d, 9.0)
        if np.isnan(t) or t < y - .25:
            return round(float(d), 2)
    return 4.0


def sheets(folder, rig, names, times=10):
    """Computes the bodies and gives them to Blender, whose Python has no scipy."""
    import subprocess
    d = B.Files(folder, rig)
    m = K.rider(d)
    name = next(n['name'] for n in d.g.nodes if n.get('name', '').endswith('_1') and 'mesh' in n)
    skin = B.Skin(d.g, d.r, [n['name'] for n in d.g.nodes if 'mesh' in n and n['name'].endswith('_1') and n['name'] != name])
    prim = d.g.j['meshes'][next(n for n in d.g.nodes if n.get('name') == name)['mesh']]['primitives'][0]
    say = lambda v: np.stack([v[..., 0], -v[..., 2], v[..., 1]], -1)            # the vehicle -> Blender
    out = dict(rig=rig, faces=d.g.array(prim['indices']).reshape(-1, 3), names=[], car=say(K.hull(0).t), btr=say(K.Hull('btr').t))
    for clip, c in m.make(names).items():
        for title, pl in [q for q in places(clip) if clip in K.CLIMBS or q[0] in ('car 1', 'btr 2', 'sight')]:
            c.way, keep = tilt(c, pl, clip), c.way
            fr = np.linspace(0, c.n - 1, times).round().astype(int)
            k = f'{clip}_{title.replace(" ", "")}' if clip not in K.CLIMBS else clip
            out['names'].append(k)
            out[k] = say(m.at(c, pl, skin.points(c))[fr]).astype(np.float32)
            out[k + '.v'], out[k + '.a'] = pl.car, pl.yaw + c.way[-1, 3] * .5
            c.way = keep
    path = f'/tmp/cars_{rig}.npz'
    np.savez(path, **out)
    subprocess.run(['blender', '-b', '--factory-startup', '-P', os.path.abspath(__file__), '--', 'draw', path], check=True, stdout=subprocess.DEVNULL)
    os.remove(path)


def draw(path):
    import bpy
    import mathutils
    from zombies.climb_sheets import PREV, shot, thing
    os.makedirs(PREV, exist_ok=True)
    f = np.load(path)
    for clip in f['names']:
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        thing('ground', [(-9, -9, 0), (9, -9, 0), (9, 9, 0), (-9, 9, 0)], [(0, 1, 2, 3)], (.45, .52, .36, 1))
        t = f['btr' if f[clip + '.v'] else 'car']
        car = thing('vehicle', t.reshape(-1, 3), np.arange(len(t) * 3).reshape(-1, 3), (.42, .47, .34, 1) if f[clip + '.v'] else (.66, .60, .46, 1))
        pts = f[clip]
        body = thing('body', pts[0], f['faces'], (.72, .82, .80, 1))
        body.data.shade_smooth()
        scn = bpy.context.scene
        scn.render.engine = 'BLENDER_WORKBENCH'
        scn.display.shading.light, scn.display.shading.color_type = 'STUDIO', 'OBJECT'
        scn.display.shading.show_cavity = scn.display.shading.show_shadows = True
        scn.view_settings.view_transform = 'Standard'
        scn.render.resolution_x, scn.render.resolution_y, scn.render.resolution_percentage = 300, 280, 100
        scn.render.image_settings.file_format = 'PNG'
        cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
        scn.collection.objects.link(cam)
        scn.camera, cam.data.lens = cam, 46
        lines = []
        for a, high in ((75, .7), (-35, 1.6)):
            line = []
            for i, p in enumerate(pts):
                if clip + '.r' in f:             # the Brute turns it round the line under its far wheels
                    x = float(f[clip + '.p'])
                    car.matrix_world = mathutils.Matrix.Translation((x, 0, 0)) @ mathutils.Matrix.Rotation(float(f[clip + '.r'][i]), 4, 'Y') @ mathutils.Matrix.Translation((-x, 0, 0))
                mid = mathutils.Vector(p.mean(0))
                w = np.radians(float(f[clip + '.a']) + a)
                far = 6.5 if f['rig'] == 'brute' else 3.6
                cam.location = mid + mathutils.Vector((-np.sin(w) * far, np.cos(w) * far, high))
                cam.rotation_euler = (mid - cam.location).to_track_quat('-Z', 'Y').to_euler()
                body.data.vertices.foreach_set('co', p.ravel())
                body.data.update()
                line.append(shot())
            lines.append(np.concatenate(line, 1))
        a = np.concatenate(lines[::-1], 0)
        img = bpy.data.images.new(str(clip), a.shape[1], a.shape[0])
        img.pixels.foreach_set(a.ravel())
        img.filepath_raw = os.path.join(PREV, f'cars_{f["rig"]}_{clip}.png')
        img.file_format = 'PNG'
        img.save()


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if args[0] == 'sheets':
        sheets(args[1], args[2], args[3:])
    elif args[0] == 'draw':
        draw(args[1])
    elif args[0] == 'make':
        make(*args[1:3])
    else:
        sys.exit(int(check(args[1], args[2:]) > 0))
