"""The clips of a dodge (zombies/dodge.py) for the game Kalkune (#191). No Blender needed.

  python3 blender/build_dodge.py numbers <dir of the unpacked zombies_<rig>.glb> <file>    dodge_clips.json: what the game and the server read
  python3 blender/build_dodge.py bodies <the same dir> <file>                              joints for the bots of the server
  python3 blender/build_dodge.py check <the same dir>                                      feet, hands, heads, rows
  python3 blender/build_dodge.py sheets <the same dir> <out dir> [rig:clip ...]             pictures: front, side, and from behind the shooter
The bodies come from the published files (unpack them with tools/unpack.mjs of Kalkune)."""
import json
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if 'bpy' not in sys.modules:
    try:
        import bpy     # noqa: F401
    except ImportError:         # rigfile needs it only for the bodies
        sys.modules['bpy'] = types.ModuleType('bpy')
import numpy as np     # noqa: E402

from zombies import dodge as K, quat as Q     # noqa: E402
from zombies.check import read_clip     # noqa: E402
from zombies.glb import Glb     # noqa: E402
from zombies.motion import FPS     # noqa: E402
from zombies.rigfile import Skin, rig_of     # noqa: E402


def load(d, rig):
    g = Glb(os.path.join(d, f'zombies_{rig}.glb'))
    r = rig_of(g)[0]
    names = [n['name'] for n in g.nodes if 'mesh' in n and n['name'].endswith('_1') and not any(x in n['name'] for x in ('crawler', 'maimed'))]
    skin = Skin(g, r, [n['name'] for n in g.nodes if 'mesh' in n and n['name'].endswith('_1') and n['name'] != names[0]])
    prim = g.j['meshes'][next(n for n in g.nodes if n.get('name') == names[0])['mesh']]['primitives'][0]
    return r, skin, g.array(prim['indices']).reshape(-1, 3).astype(int), K.Dodger(r, rig).make()


def numbers(d, to):
    """The length and the way of the root (cm to the left, ahead; 30 a second): the same for all skeletons."""
    out = {}
    for rig in K.CLIPS:
        for n, c in load(d, rig)[3].items():
            row = dict(s=round((c.n - 1) / FPS, 4), way=[[round(float(v) * 100) for v in p] for p in c.root])
            assert out.setdefault(n, row) == row, (rig, n, 'the root differs between the rigs')
    with open(to, 'w') as f:
        f.write('{\n' + ',\n'.join(f' {json.dumps(k)}: {json.dumps(v)}' for k, v in out.items()) + '\n}\n')


def bodies(d, to):
    """The skeleton `thin` for the bots of the server: head, neck, pelvis, knees, feet against the root in each frame, cm to the left, ahead, up."""
    names = ('head', 'neck_01', 'pelvis', 'calf_l', 'calf_r', 'foot_l', 'foot_r')
    r, _, _, clips = load(d, 'thin')
    g = Glb(os.path.join(d, 'zombies_thin.glb'))
    _, node, R, T = rig_of(g)
    for n in ('Run1', 'Walk1'):
        clips[n] = read_clip(g, r, node, R, T, next(a for a in g.j['animations'] if a['name'] == n))
    row = lambda c: [[[round(float(v) * 100) for v in (p[0], -p[1], p[2])] for p in h] for h in c.heads()[:, [r.idx[b] for b in names]]]
    with open(to, 'w') as f:
        f.write('{\n' + ',\n'.join(f' {json.dumps(k)}: {json.dumps(row(c), separators=(",", ":"))}' for k, c in clips.items()) + '\n}\n')


def check(d):
    bad = 0

    def ok(cond, *text):
        nonlocal bad
        bad += not cond
        print('  ok  ' if cond else '  FAIL', *text)
    for rig in K.CLIPS:
        r, skin, _, clips = load(d, rig)
        print(rig, sum(c.n for c in clips.values()), 'rows')
        for n, c in clips.items():
            H = c.heads()
            H[..., 0] += c.root[:, 0, None]
            H[..., 1] -= c.root[:, 1, None]
            slide = 0
            for s in 'lr':
                b = H[:, r.idx[f'ball_{s}'], :2]
                on = c.contact[s]
                runs = np.split(np.arange(c.n), np.where(np.diff(on.astype(int)))[0] + 1)
                slide = max([slide] + [np.ptp(b[x], axis=0).max() for x in runs if on[x[0]] and len(x) > 1])
            low = np.partition(skin.points(c)[..., 2], 6, 1)[:, 6]
            head = H[:, r.idx['head'], 2]
            jump = np.linalg.norm(np.diff(H, axis=0), axis=2).max() * FPS
            both = [t / FPS for t in range(c.n) if not c.contact['l'][t] and not c.contact['r'][t]]
            ok(slide < .02, n, f'feet drift {slide * 100:.1f} cm')
            ok(low.min() > -.03, n, f'the lowest skin {low.min() * 100:.1f} cm at {low.argmin() / FPS:.2f} s')
            ok(jump < 14, n, f'the fastest joint {jump:.1f} m/s')
            print(f'       head {head[0]:.2f} -> {head.min():.2f} m at {head.argmin() / FPS:.2f} s, way {c.root[-1].round(2)}, in the air {both}')
            for s, a, b in getattr(c, 'palms', ()):
                p = H[round(a * FPS):round(b * FPS) + 1, r.idx[f'hand_{s}']]
                ok(np.ptp(p, axis=0).max() < .02 and p[:, 2].max() < .10, n, f'the palm slides {np.ptp(p, axis=0).max() * 100:.1f} cm, {p[:, 2].max() * 100:.1f} cm high')
    print('FAILED' if bad else 'OK', bad)
    return bad > 0


VIEWS = {'front': (0, -4.2, 1.35), 'side': (4.2, 0, 1.1), 'three': (-2.7, -3.2, 1.6)}


def draw(P, faces, eye, aim, size=(330, 380), lens=1.95, grid=True):
    """One picture of the body with flat light: the far triangles first."""
    from PIL import Image, ImageDraw
    W, Hh = size[0] * 2, size[1] * 2
    eye, aim = np.asarray(eye, float), np.asarray(aim, float)
    f = Q.unit(aim - eye)
    rt = Q.unit(np.cross(f, [0, 0, 1.0]))
    up = np.cross(rt, f)
    img = Image.new('RGB', (W, Hh), (206, 200, 188))
    dr = ImageDraw.Draw(img)

    def to(p):
        d = np.asarray(p, float) - eye
        z = np.maximum(d @ f, .05)
        return np.stack([W / 2 + (d @ rt) / z * lens * Hh / 1.3, Hh / 2 - (d @ up) / z * lens * Hh / 1.3], -1), z
    if grid:
        for i in range(-8, 9):
            for a, b in (((i * .25, -2, 0), (i * .25, 2, 0)), ((-2, i * .25, 0), (2, i * .25, 0))):
                q, _ = to([a, b])
                dr.line([tuple(q[0]), tuple(q[1])], fill=(150, 140, 125) if i % 4 else (110, 90, 80), width=2 if i % 4 else 4)
    q, z = to(P)
    A = P[faces]
    n = np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    lit = np.clip(n @ Q.unit(np.array([-.5, -.6, .8])), 0, 1) * .62 + np.clip(n @ Q.unit(np.array([.9, .2, .1])), 0, 1) * .22 + .22
    # the shadow on the ground
    sh = P.copy()
    sh[:, 2] = .002
    qs, _ = to(sh)
    for t in qs[faces[::2]]:
        dr.polygon([tuple(v) for v in t], fill=(160, 152, 140))
    col = np.clip(lit[:, None] * np.array([190, 205, 175]), 0, 255).astype(int)
    for i in np.argsort(-z[faces].mean(1)):
        if (n[i] @ (eye - A[i, 0])) > 0:
            dr.polygon([tuple(v) for v in q[faces[i]]], fill=tuple(col[i]))
    return img.resize(size, Image.LANCZOS)


def sheets(d, out, only):
    from PIL import Image, ImageDraw
    os.makedirs(out, exist_ok=True)
    for rig in K.CLIPS:
        if only and not any(o.split(':')[0] == rig for o in only):
            continue
        r, skin, faces, clips = load(d, rig)
        for n, c in clips.items():
            if only and f'{rig}:{n}' not in only and rig not in only:
                continue
            fr = [round(f) for f in np.linspace(0, c.n - 1, 11)]
            pts = skin.points(c, fr)
            pts[..., 0] += c.root[fr, 0][:, None]
            pts[..., 1] -= c.root[fr, 1][:, None]
            mid = c.root.mean(0)
            rows = []
            for v in VIEWS.values():
                aim = np.array([mid[0], -mid[1], .82])
                rows.append([draw(p, faces, aim + np.array([v[0], v[1], v[2] - .82]), aim) for p in pts])
            w, h = rows[0][0].size
            sheet = Image.new('RGB', (w * len(fr), h * len(rows)))
            for y, row in enumerate(rows):
                for x, im in enumerate(row):
                    sheet.paste(im, (x * w, y * h))
            dr = ImageDraw.Draw(sheet)
            for x, f in enumerate(fr):
                dr.text((x * w + 8, 6), f'{f / FPS:.2f} s', fill=(20, 20, 20), font_size=22)
            sheet.save(os.path.join(out, f'{rig}_{n}.webp'), quality=84)
            print(rig, n, flush=True)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == 'numbers':
        numbers(a[1], a[2])
    elif a[0] == 'bodies':
        bodies(a[1], a[2])
    elif a[0] == 'check':
        sys.exit(check(a[1]))
    else:
        sheets(a[1], a[2], a[3:])
