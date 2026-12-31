"""The clips of the dead who break a door (zombies/doors.py), without Blender:

  python3 blender/build_doors.py check <dir of the unpacked zombies_<rig>.glb>          measures contacts, feet, seams
  python3 blender/build_doors.py sheets <the same dir> [rig ...] [clip ...]     -> blender/previews/doors_<rig>.png
"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if 'bpy' not in sys.modules:
    try:
        import bpy     # noqa: F401
    except ImportError:
        sys.modules['bpy'] = types.ModuleType('bpy')
import numpy as np     # noqa: E402

from zombies import doors as K, quat as Q     # noqa: E402
from zombies.motion import FPS     # noqa: E402
from zombies.rigfile import Skin     # noqa: E402
from build_clips import Files     # noqa: E402

PREV = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'previews')
LARGE = ['pelvis', 'spine_03', 'head', 'lowerarm_l', 'hand_l', 'lowerarm_r', 'hand_r', 'calf_l', 'foot_l', 'calf_r', 'foot_r']


def maker(d, rig):
    f = Files(d, rig)
    return f.g, f.r, K.Door(f)


def mesh(g, r):
    """The points of the middle level of a look that has all its limbs, and its faces."""
    name = next(n['name'] for n in g.nodes if n.get('name', '').endswith('_1') and 'mesh' in n and not any(x in n['name'] for x in ('crawler', 'maimed')))
    skin = Skin(g, r, [n['name'] for n in g.nodes if 'mesh' in n and n['name'].endswith('_1') and n['name'] != name])
    prim = g.j['meshes'][next(n for n in g.nodes if n.get('name') == name)['mesh']]['primitives'][0]
    return skin, g.array(prim['indices']).reshape(-1, 3).astype(int)


def sheets(d, words):
    from zombies.quick import Camera, box, draw, sheet
    os.makedirs(PREV, exist_ok=True)
    rigs = [w for w in words if w in K.CLIPS] or list(K.CLIPS)
    only = [w for w in words if w not in K.CLIPS]
    for rig in rigs:
        g, r, m = maker(d, rig)
        skin, F = mesh(g, r)
        big = 1.35 if rig in ('brute', 'glutton') else 1.0
        rows, labels = [], []
        for name, c in m.make().items():
            if only and name not in only:
                continue
            at = np.linspace(0, c.n - 1, 10).round().astype(int).tolist()
            if name in K.CONTACT:
                hit = round(K.CONTACT[name] * FPS)
                at = [hit + i for i in (-12, -9, -6, -4, -2, 0, 1, 3, 6, 9)] if name != 'DoorRam' else [hit + i for i in (-27, -18, -12, -8, -5, -2, 0, 3, 6, 12)]
                at = [min(max(i, 0), c.n - 1) for i in at]
            far = K.LOW if name == 'DoorLow' else m.far + (K.BACK if 'Press' in name else 0)
            pts = skin.points(c, at)
            leaf = box((-.45, -far - .04, 0), (.45, -far, 2.0))
            floor = (np.array([(-2, -3, 0), (2, -3, 0), (2, 2, 0), (-2, 2, 0)], float), np.array([(0, 1, 2), (0, 2, 3)]))
            for eye in ((3.0 * big, -far * .4, 1.3 * big), (-1.5 * big, -3.0 * big, 1.5 * big)):
                cam = Camera(eye, (0, -.35 * big, .92 * big), 2.3, (260, 300))
                line = []
                for i, p in zip(at, pts):
                    root = np.array([0, c.root[i], 0])
                    things = [(floor[0] + root, floor[1], (.55, .52, .48), 1), (p, F, (.55, .60, .50), 1)]
                    if name != 'DoorEnter' and not (name == 'DoorRam' and i > round(K.RAM * FPS)):
                        things.append((leaf[0], leaf[1], (.80, .55, .30), 0))
                    line.append(draw(cam, things))
                rows.append(line)
                labels.append(f'{rig} {name} ' + ' '.join(f'{i / FPS:.2f}' for i in at))
        sheet(rows, os.path.join(PREV, f'doors_{rig}{"_" + only[0] if only else ""}.png'), labels)
        print(rig, len(rows) // 2, 'clips')


def check(d):
    bad = []

    def ok(cond, *text):
        if not cond:
            bad.append(1)
            print('  FAIL', *text)
    for rig in K.CLIPS:
        g, r, m = maker(d, rig)
        clips = m.make()
        skin, _ = mesh(g, r)
        ix = [r.idx[b] for b in LARGE]
        print(rig, sum(c.n for c in clips.values()), 'rows')
        H = {k: c.heads() for k, c in clips.items()}
        touch = lambda k, s, i, fist: H[k][i, r.idx[f'hand_{s}']] + Q.rot(clips[k].g(f'hand_{s}')[i], (m.fist if fist else m.palm)[s])
        for s, o in ('rl', 'lr'):
            S = s.upper()
            if f'DoorHit{S}' not in clips:
                continue
            k, i = f'DoorHit{S}', round(K.HIT * FPS)
            p = touch(k, s, i, True)
            ok(abs(p[1] + m.far) < .012 and abs(p[2] - K.UP) < .03 and abs(p[0]) < .12, rig, k, 'the knuckles are at', p.round(3))
            for j in range(0, i + 1):
                q = touch(k, o, j, False)
                ok(abs(q[1] + m.far) < .015, rig, k, 'the palm leaves the leaf at', j, q.round(3))
            slide = np.linalg.norm(np.diff([touch(k, s, j, True) for j in (i, i + 1, i + 2)], axis=0), axis=1).max()
            ok(slide < .012, rig, k, 'the knuckles slide', slide.round(3))
            # before the contact nothing goes through the leaf
            deep = -(skin.points(clips[k])[..., 1].min(1) + m.far)
            ok(deep.max() < .042, rig, k, 'the skin is in the leaf by', deep.max().round(3), 'at', deep.argmax())
            a, b = H[k][-1][ix], H[f'DoorHit{o.upper()}'][0][ix]
            ok(np.linalg.norm(a - b, axis=1).max() < .03, rig, k, 'the seam', np.linalg.norm(a - b, axis=1).max().round(3))
            a, b = H[f'DoorReach{S}'][-1][ix], H[f'DoorHit{o.upper()}'][0][ix]
            ok(np.linalg.norm(a - b, axis=1).max() < .03, rig, 'DoorReach' + S, 'the seam', np.linalg.norm(a - b, axis=1).max().round(3))
            p = touch(f'DoorReach{S}', s, 6, False)
            ok(p[1] < -m.far - .2, rig, 'DoorReach' + S, 'the hand is in the room by', round(-float(p[1]) - m.far, 3))
        for k, c in clips.items():
            z = skin.lowest(c)
            ok(z.min() > -.035 and (k == 'DoorLow' or z.max() < .05), rig, k, 'the soles are at', z.min().round(3), z.max().round(3))
            for s in 'lr':
                b = H[k][:, r.idx[f'ball_{s}']].copy()
                b[:, 1] -= c.root
                low = b[:, 2] < b[:, 2].min() + .006
                on = low[1:] & low[:-1]
                v = np.linalg.norm(np.diff(b[:, :2], axis=0), axis=1)[on]
                ok(k == 'DoorLow' or v.max(initial=0) < .02, rig, k, s, 'the foot slides', v.max(initial=0).round(3))
            if k in K.SLOW:
                ok(np.linalg.norm(H[k][0][ix] - H[k][-1][ix], axis=1).max() < 1e-6, rig, k, 'the loop is open')
        if 'DoorRam' in clips:
            i = round(K.RAM * FPS)
            y = skin.points(clips['DoorRam'], [i])[0][:, 1].min()
            ok(abs(y + m.far) < .06, rig, 'DoorRam the body is', (y + m.far).round(3), 'm from the leaf')
        if 'DoorLow' in clips:
            y = skin.points(clips['DoorLow'], [round(K.HIT * FPS)])[0][:, 1].min()
            ok(abs(y + K.LOW) < .05, rig, 'DoorLow the body is', (y + K.LOW).round(3), 'm from the leaf')
    print('FAILED' if bad else 'OK', len(bad))
    return len(bad) > 0


if __name__ == '__main__':
    args = sys.argv[1:]
    sys.exit({'check': lambda: check(args[1]), 'sheets': lambda: sheets(args[1], args[2:])}[args[0]]())
