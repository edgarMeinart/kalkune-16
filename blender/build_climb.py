"""The numbers, the check and the pictures of the climb (zombies/climb.py), for the game Kalkune (#118). build_clips.py makes the file of the
clips. Only the sheets need Blender.

  python3 blender/build_climb.py make <dir of the unpacked zombies_<rig>.glb>      -> data/glb/climb.json (the numbers of the pieces)
  python3 blender/build_climb.py check <the same dir>                             measures palms, joints, walls of the hole
  blender -b --factory-startup -P blender/build_climb.py -- sheets <the same dir> [rig ...]    -> blender/previews/climb_<rig>.png
Unpack with `tools/unpack.mjs` of Kalkune.
The skeletons and the pose at the end of a climb come from the published files (blender/build_zombies.py), so nothing of them is built again.
"""
import json
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if 'bpy' not in sys.modules:
    try:
        import bpy     # noqa: F401
    except ImportError:         # rigfile and the clips need only numpy
        sys.modules['bpy'] = types.ModuleType('bpy')
import numpy as np     # noqa: E402

from zombies import climb as K, quat as Q     # noqa: E402
from zombies.check import read_clip     # noqa: E402
from zombies.glb import Glb     # noqa: E402
from zombies.motion import FPS     # noqa: E402
from zombies.rigfile import RAW, Skin, rig_of     # noqa: E402

LARGE = ['pelvis', 'spine_01', 'spine_02', 'spine_03', 'neck_01', 'head', 'upperarm_l', 'lowerarm_l', 'hand_l', 'upperarm_r', 'lowerarm_r',
         'hand_r', 'thigh_l', 'calf_l', 'foot_l', 'thigh_r', 'calf_r', 'foot_r']
HELD = {'BreakA': (0, 1), 'BreakB': (0, 1), 'FatBreak': (0, 1), 'FatStuck': (0, 1), 'BigLift': (0, 1), 'HangDead': (0, 1), 'HaulA': (0, .5),
        'HaulB': (0, .5), 'CrawlOut': (0, .5), 'FatHaul': (0, .5), 'BigHaul': (0, .5), 'ReachA': (1, 1), 'ReachB': (1, 1), 'BigReach': (1, 1)}
CHAINS = {'walks': [(a, b, c) for a in ('ReachA', 'ReachB') for b in ('BreakA', 'BreakB') for c in ('HaulA', 'HaulB', 'CrawlOut')],
          'fat': [('ReachA', 'FatBreak', 'FatStuck', 'FatStuck', 'FatHaul')], 'big': [('BigReach', 'BigLift', 'BigHaul')]}


def maker(d, rig):
    g = Glb(os.path.join(d, f'zombies_{rig}.glb'))
    r, node, R, T = rig_of(g)
    old = {a['name']: a for a in g.j['animations']}
    end = {k: read_clip(g, r, node, R, T, old[k]) for k in ('Idle1', 'CrawlIdle')}
    skin = Skin(g, r, ('siren_hair',))
    return g, r, node, R, T, old, K.Climber(r, rig, skin, end['Idle1'], end['CrawlIdle'])


def make(d):
    pieces = {}
    for rig in K.PIECES:
        g, r, node, R, T, old, m = maker(d, rig)
        clips = m.make()
        pieces[rig] = {k: dict(s=round((c.n - 1) / FPS, 4), out=[round(float(x), 4) for x in c.root]) for k, c in clips.items()}
        print(rig, len(clips), 'pieces', sum(c.n for c in clips.values()), 'rows')
    same = {}
    for rig, ps in pieces.items():
        for k, p in ps.items():
            assert same.setdefault(k, p) == p, (rig, k, 'the length or the root differs between the rigs')
    for k, p in same.items():
        p['phase'] = K.PHASE[k]
        if not any(p['out']):
            del p['out']
    head = dict(rim=K.RIM, big_rim=K.BIG_RIM, deep=K.DEEP, big_deep=K.BIG_DEEP, wait=K.WAIT, rate=K.RATE, late=K.LATE)
    line = lambda k, v: f' {json.dumps(k)}: {json.dumps(v)}'
    part = lambda k, d: f' {json.dumps(k)}: {{\n' + ',\n'.join(' ' + line(*x) for x in d.items()) + '\n }'
    with open(os.path.join(RAW, 'climb.json'), 'w') as f:
        f.write('{\n' + ',\n'.join([line(*x) for x in head.items()] + [part('chains', K.CHAINS), part('pieces', same)]) + '\n}\n')


def check(d):
    bad = []

    def ok(cond, *text):
        if not cond:
            bad.append(' '.join(map(str, text)))
            print('  FAIL', *text)
    for rig in K.PIECES:
        g, r, node, R, T, old, m = maker(d, rig)
        clips = m.make()
        world = {}
        for k, c in clips.items():
            H = c.heads()
            H[..., 1] -= c.root[:, None]
            world[k] = H
            if k in HELD:
                a, b = (round(x * (c.n - 1)) for x in HELD[k])
                gap, slide = 0, 0
                for s in 'lr':
                    p = H[a:b + 1, r.idx[f'hand_{s}']] + Q.rot(c.g(f'hand_{s}')[a:b + 1], m.palm[s])
                    gap = max(gap, np.hypot(np.hypot(p[:, 0], p[:, 1]) - m.rim, p[:, 2]).max())
                    slide = max(slide, np.linalg.norm(np.diff(p, axis=0), axis=1).max(initial=0))
                ok(gap < .02 and slide < .01, rig, k, 'palms: gap', round(float(gap), 3), 'slide', round(float(slide), 4))
            # the hole: under the ground a knee or an ankle is in it, not in its wall
            walls = 0.0
            for b in ('calf_l', 'calf_r', 'foot_l', 'foot_r'):
                p = H[:, r.idx[b]]
                deep = -p[:, 2]
                seen = (deep > .02) & (deep < (K.BIG_DEEP if m.big else K.DEEP))
                if k not in ('Shake', 'SirenRise'):
                    walls = max(walls, np.where(seen, np.minimum(np.hypot(p[:, 0], p[:, 1]) - m.rim, deep), 0).max())
            ok(walls < .05, rig, k, 'a leg is in the wall by', round(float(walls), 3))
            if c.root.any() and k not in ('CrawlOut', 'SirenRise'):
                S = m.skin.points(c)
                S[..., 1] -= c.root[:, None, None][..., 0]
                out = np.hypot(S[..., 0], S[..., 1]) > m.rim + .10
                low = np.where(out, S[..., 2], 9).min(1)
                half = c.n // 2
                ok(low[half:].min() > -.12, rig, k, 'the skin is under the ground by', (-low[half:].min()).round(3), 'at', half + low[half:].argmin())
            still = [np.linalg.norm(np.diff(H[:, r.idx[f'foot_{s}']], axis=0), axis=1) for s in 'lr']
            if k in ('HaulA', 'HaulB', 'FatHaul', 'Burst', 'BigHaul', 'Shake'):
                ok(max(x[-2:].max() for x in still) < .01, rig, k, 'a foot slides at the end', [x[-4:].round(3) for x in still])
        for name, want in CHAINS.items():
            for chain in want:
                if not all(p in clips for p in chain):
                    continue
                for a, b in zip(chain, chain[1:]):
                    i = [r.idx[x] for x in LARGE]
                    d_ = np.linalg.norm(world[a][-1][i] - world[b][0][i], axis=1)
                    ok(d_.max() < .03, rig, a, '->', b, LARGE[d_.argmax()], d_.max().round(3))
        for k in ('HaulA', 'HaulB', 'FatHaul', 'Burst', 'BigHaul', 'SirenRise', 'Shake', 'CrawlOut'):
            if k in clips:
                e = m.lies if k == 'CrawlOut' else m.base
                d_ = np.linalg.norm(clips[k].heads()[-1] - e.heads()[0], axis=1)[[r.idx[x] for x in LARGE]]
                ok(d_.max() < .03, rig, k, '-> the last pose', LARGE[d_.argmax()], d_.max().round(3))
    print('FAILED' if bad else 'OK', len(bad))
    return len(bad) > 0


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if args[0] == 'sheets':
        from zombies import climb_sheets
        climb_sheets.sheets(args[1], args[2:])
    else:
        sys.exit({'make': make, 'check': check}[args[0]](args[1]))
