#!/usr/bin/env python3
"""The Brute at a vehicle (Kalkune #233, zombies/heave.py), checked against the real shapes. The clips go into clips_brute.bin with build_clips.py.
    python3 blender/build_heave.py check <dir of zombies_*.glb> [clip...]             the hands at the vehicle that turns, the skin in it, the feet
    python3 blender/build_heave.py make <dir> <game/zombies/brute_clips.json>        places, times and the turn of the vehicle, for the game and the server
    python3 blender/build_heave.py sheets <dir> [clip...]                            blender/previews/cars_brute_<clip>.png"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_cars as C     # noqa: E402
import build_clips as B     # noqa: E402
from zombies import heave as V     # noqa: E402
from zombies import on_cars as K     # noqa: E402
from zombies import quat as Q     # noqa: E402

DEEP = .04          # m


def place(name):
    s = V.start(name)
    if isinstance(s, dict):                 # the barrel points to the left
        far, aside = s['gun']
        return K.Place(K.BTR, (-far, 0, K.TURRET[2] + aside), -90)
    return K.Place(V.CLIPS[name]['car'], (s[0], 0, s[1]), s[2])


def back(name, pts):
    """The points against the vehicle as it stands on its wheels, for the frames in which he has it in the hands."""
    c = V.CLIPS[name]
    if 'turn' not in c:
        return pts
    a = np.radians(V.roll(c, np.arange(len(pts)) / 30)).reshape(-1, *[1] * (pts.ndim - 2))
    x, y = c['pivot'] - pts[..., 0], pts[..., 1]
    return np.stack([c['pivot'] - (x * np.cos(a) + y * np.sin(a)), -x * np.sin(a) + y * np.cos(a), pts[..., 2]], -1)


def check(folder, only):
    d = B.Files(folder, V.RIG)
    m, r, bad = V.heaver(d), d.r, 0
    owner = d.skin.j[np.arange(d.skin.j.shape[0]), d.skin.w.argmax(1)]
    for name, c in ((k, f) for n in (only or V.CLIPS) for k, f in m.make([n]).items()):
        k, pl = V.CLIPS[name], place(name)
        H = c.heads()
        v, h = m.at(c, pl, d.skin.points(c)), m.at(c, pl, H)
        end = round(k['hands'][1] * 30) + 1 if 'hands' in k else round(k['hit'] * 30) + 1 if name == 'BruteSwing' else c.n
        dd = K.hull(pl.car).shell(back(name, v)[:end])
        hand = np.isin(owner, [i for i, b in enumerate(r.bones) if b.startswith(('hand', 'thumb', 'index', 'middle', 'ring', 'pinky'))])
        dd[:, hand] = 0          # the fingers go round a sill and round a barrel
        i = dd.max(1).argmax()
        far = np.full((c.n, 4), np.nan)
        for j, s in enumerate('lr'):
            palm = H[:, r.idx[f'hand_{s}']] + Q.rot(c.G[:, r.idx[f'hand_{s}']], m.palm[s])
            q = Q.rot(m.way_turn(c), palm) * (1, -1, 1) + c.way[:, :3]
            # The approach and release also interpolate through 0.9.
            # Test every requested grip even if IK lowered its weight.
            braced = m.braced[s] | (m.p[f'G{s}'] > .98)
            if 'hands' in k:
                a, b = k['hands']
                braced[round(30 * a):round(30 * b) + 1] = True
            far[:, j] = np.where(braced, np.linalg.norm(q - m.p[f'A{s}'], axis=1), np.nan)
            far[braced & ~np.isfinite(far[:, j]), j] = np.inf
            wants = far[:, j] > .04
            foot = Q.rot(m.way_turn(c), H[:, r.idx[f'foot_{s}']]) * (1, -1, 1) + c.way[:, :3]
            far[:, 2 + j] = np.where(m.p[f'W{s}'] > .98, np.linalg.norm((foot - m.p[f'F{s}'])[:, :2], axis=1), np.nan)
            if wants.any():
                print(f'     {name}: hand {s} out of reach at', np.round(np.nonzero(wants)[0] / 30, 2))
        speed = np.linalg.norm(np.diff(h, axis=0), axis=2) * 30
        j = np.unravel_index(speed.argmax(), speed.shape)
        off = np.nanmax(far[:, :2]) if np.isfinite(far[:, :2]).any(axis=0).all() else np.inf
        feet = np.nanmax(far[6:-12, 2:])
        wrong = off > .04 or dd.max() > .14 or v[..., 1].min() < -.07 or speed.max() > 26
        bad += wrong
        print('FAIL' if wrong else 'ok  ', f'{name:10} in the vehicle {dd.max():.3f} m at {i / 30:.2f} s ({r.bones[owner[dd[i].argmax()]]}), {100 * (dd > DEEP).mean(1).max():.1f} % over 4 cm; hands {off:.3f} m off ({np.nanargmax(np.nanmax(np.nan_to_num(far[:, :2]), 1)) / 30:.2f} s),'
              f' ankles {feet:.3f}; ground {v[..., 1].min():.3f} at {v[..., 1].min(1).argmin() / 30:.2f} s; quickest {speed.max():.1f} m/s ({r.bones[j[1]]} {j[0] / 30:.2f} s)')
    return bad


def make(folder, path):
    m = V.heaver(B.Files(folder, V.RIG))
    out = {}
    for name, c in m.make().items():
        k = V.CLIPS[name]
        row = dict(vehicle=k['car'], start=V.start(name), s=round((c.n - 1) / 30, 4), way=[[round(float(x), 3) for x in w] for w in c.way])
        if 'hit' in k:
            row['hit'] = round(k['hit'], 4)
        else:
            a, b = k['hands']
            row.update(hands=[round(a, 4), round(b, 4)], pivot=k['pivot'], roll=[round(float(x), 3) for x in V.roll(k, np.arange(round(a * 30), round(b * 30) + 1) / 30)])
        out[name] = row
    with open(path, 'w') as f:
        f.write('{\n' + ',\n'.join(f' {json.dumps(k)}: {json.dumps(v)}' for k, v in out.items()) + '\n}\n')


def sheets(folder, only, times=10):
    import subprocess
    d = B.Files(folder, V.RIG)
    m = V.heaver(d)
    say = lambda v: np.stack([v[..., 0], -v[..., 2], v[..., 1]], -1)
    names = [n['name'] for n in d.g.nodes if 'mesh' in n and n['name'].endswith('_1')]
    skin = B.Skin(d.g, d.r, names[1:])
    prim = d.g.j['meshes'][next(n for n in d.g.nodes if n.get('name') == names[0])['mesh']]['primitives'][0]
    out = dict(rig='brute', faces=d.g.array(prim['indices']).reshape(-1, 3), names=[], car=say(K.hull(0).t), btr=say(K.Hull('btr').t))
    for clip, c in m.make(only).items():
        k, pl = V.CLIPS[clip], place(clip)
        key = [0, k['hit']] if 'hit' in k else [0, *k['hands']]
        fr = np.unique(np.concatenate([np.linspace(0, c.n - 1, times - len(key) + 2), np.array(key) * 30]).round().astype(int))
        pts = say(m.at(c, pl, skin.points(c))[fr]).astype(np.float32)
        out['names'].append(clip)
        out[clip], out[clip + '.v'], out[clip + '.a'] = pts, pl.car, pl.yaw
        if 'turn' in k:
            out[clip + '.r'], out[clip + '.p'] = np.radians(V.roll(k, fr / 30)), k['pivot']
        if clip == 'BruteGun':
            out[clip + '.g'] = 1
    path = '/tmp/cars_brute.npz'
    np.savez(path, **out)
    subprocess.run(['blender', '-b', '--factory-startup', '-P', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build_cars.py'), '--', 'draw', path], check=True, stdout=subprocess.DEVNULL)
    os.remove(path)


if __name__ == '__main__':
    args = sys.argv[1:]
    if args[0] == 'make':
        make(*args[1:3])
    elif args[0] == 'sheets':
        sheets(args[1], args[2:])
    else:
        sys.exit(int(check(args[1], args[2:]) > 0))
