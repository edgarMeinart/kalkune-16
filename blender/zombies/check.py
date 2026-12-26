"""Checks the zombie files (no Blender needed): python3 blender/zombies/check.py
The structure on web/public (packed), the poses on data/glb (raw)."""
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zombies import clips as K, quat as Q     # noqa: E402
from zombies.glb import DOWN, Glb             # noqa: E402
from zombies.motion import Clip, FPS           # noqa: E402
from zombies.rigfile import PUB, RAW, Skin, rig_of     # noqa: E402

BUDGET = 45e6
GORE = {'gib_head', 'gib_arm', 'gib_leg', 'gib_chunk_0', 'gib_chunk_1', 'gib_chunk_2', 'gib_chunk_3', 'gib_rib', 'stump'}
bad = []


def ok(cond, *text):
    if not cond:
        bad.append(' '.join(map(str, text)))
        print('  FAIL', *text)


def head(path):
    with open(path, 'rb') as f:
        d = f.read(20)
        return json.loads(f.read(struct.unpack('<I', d[12:16])[0]))


def read_clip(g, rig, node, R, T, anim):
    """The clip of a raw file back as turns and pelvis shifts."""
    n = max(g.j['accessors'][s['input']]['count'] for s in anim['samplers'])
    c = Clip(rig, n)
    r, t = g.world(anim, np.arange(n) / FPS)
    for i, b in enumerate(rig.bones):
        c.G[:, i] = Q.mul(r[node[b]], Q.conj(R[node[b]]))
    c.P = t[node['pelvis']] - T[node['pelvis']]
    return c


def main():
    with open(os.path.join(PUB, 'zombies_meta.json')) as f:
        meta = json.load(f)
    rigs = sorted({k['rig'] for k in meta['looks']})
    total = 0
    kinds = {x for k in meta['looks'] for x in k['kinds']}
    ok(kinds == {'walker', 'runner', 'fat', 'crawler', 'maimed', 'lurker', 'screamer', 'brute', 'siren', 'glutton'}, 'kinds', kinds)
    for rig in rigs:
        path = os.path.join(PUB, f'zombies_{rig}.glb')
        size = os.path.getsize(path)
        total += size
        j = head(path)
        print(rig, f'{size / 1e6:.2f} MB')
        names = {n.get('name'): n for n in j['nodes']}
        for k in (k for k in meta['looks'] if k['rig'] == rig):
            mats = set()
            for i, s in enumerate(('', '_1', '_2')):
                n = names.get(f"z_{k['id']}{s}")
                ok(n is not None, 'node', k['id'] + s)
                if n is None:
                    continue
                pr = j['meshes'][n['mesh']]['primitives'] if 'mesh' in n else []
                ok(len(pr) == 1, k['id'] + s, 'primitives', len(pr))
                mats |= {p.get('material') for p in pr}
                ok(all('JOINTS_1' not in p['attributes'] for p in pr), k['id'], 'more than 4 influences')
                print('  ', k['id'] + s, [j['accessors'][p['indices']]['count'] // 3 for p in pr], 'triangles')
            ok(len(mats) == 1, k['id'], 'materials', mats)
        have = {a['name'] for a in j.get('animations', ())}
        want = set(K.COMMON + K.EXTRA.get(rig, ()))
        ok(want <= have, rig, 'clips missing', want - have)
        ok(want <= set(meta['clips'][rig]), rig, 'clips not in the meta', want - set(meta['clips'][rig]))
        # poses
        g = Glb(os.path.join(RAW, f'zombies_{rig}.glb'))
        r, node, R, T = rig_of(g)
        skin = Skin(g, r)
        ok(np.allclose(skin.w.sum(1), 1, atol=2e-3), rig, 'weights are not normal')
        walkers = [n for n in ('Idle1', 'Idle2', 'Walk1', 'Walk2', 'Walk3', 'BruteWalk', 'BellyWalk') if n in want]
        foot = np.isin(skin.j[np.arange(len(skin.j)), skin.w.argmax(1)], [r.idx[b] for b in ('foot_l', 'foot_r', 'ball_l', 'ball_r')])
        for a in g.j['animations']:
            c = read_clip(g, r, node, R, T, a)
            name = a['name']
            m = meta['clips'][rig][name]
            if m['loop']:
                d = np.degrees(2 * np.arccos(np.clip(np.abs((c.G[0] * c.G[-1]).sum(-1)), 0, 1))).max()
                ok(d < .5 and np.abs(c.P[0] - c.P[-1]).max() < 1e-3, rig, name, 'loop is open', round(float(d), 2))
            if name in walkers:
                z = skin.points(c)[:, foot, 2]
                low = np.partition(z, 3, 1)[:, 3]
                ok(np.abs(low).max() < .02, rig, name, 'soles at', low.min().round(3), low.max().round(3))
            if 'speed' in m and name != 'Crawl':        # the ball of the foot that is lower goes back with the speed
                H = c.heads()
                worst = []
                for s in 'lr':
                    b = H[:, r.idx[f'ball_{s}']]
                    v = np.gradient(b[:, 1]) * FPS
                    on = b[:, 2] < b[:, 2].min() + .004
                    on &= np.roll(on, 1) & np.roll(on, -1)
                    if on.sum() > 1:
                        worst.append(np.abs(v[on] - m['speed']).max())
                ok(worst and max(worst) < .12 * m['speed'] + .05, rig, name, 'the feet slide', np.round(worst, 2), 'of', m['speed'])
    p = os.path.join(PUB, 'zombies_gore.glb')
    if os.path.exists(p):
        j = head(p)
        total += os.path.getsize(p)
        names = {n.get('name'): n for n in j['nodes']}
        ok(GORE <= set(names), 'gore nodes', GORE - set(names))
        tris = sum(j['accessors'][p['indices']]['count'] // 3 for m in j['meshes'] for p in m['primitives'])
        ok(tris <= 6000, 'gore triangles', tris)
        ok(len(j['materials']) == 1, 'gore materials')
        print('gore', tris, 'triangles')
    else:
        ok(False, 'zombies_gore.glb is missing')
    print(f'total {total / 1e6:.1f} MB')
    ok(total <= BUDGET, 'over the budget of', BUDGET)
    print('FAILED' if bad else 'OK', len(bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
