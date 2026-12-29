"""Checks the zombie files (no Blender needed): python3 blender/zombies/check.py
For a raw preview run python3 blender/zombies/check.py --slice avg_worker.
The structure on web/public (packed), the poses on data/glb (raw)."""
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zombies import clips as K, quat as Q     # noqa: E402
from zombies.glb import Glb             # noqa: E402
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


def stance(c, side, contact, speed):
    """Excursion of the support in world XY, including a stance across the loop boundary."""
    r = c.rig
    a, b = 'foot_' + side, 'ball_' + side
    q = c.g(a)
    up = Q.rot(q, np.array([0., 0., 1.]))
    flat = Q.rot(q, np.array([1., 0., 0.]))
    yaw = Q.axis((0, 0, 1), np.degrees(np.arctan2(flat[:, 1], flat[:, 0])))
    heel = np.array([0, r.h(a)[1] - r.h(b)[1] + K.walker.HEEL_DEPTH * r.ankle, -r.h(b)[2]])
    pivot = c.heads()[:, r.idx[b]].copy()
    toes_up = up[:, 1] > 0
    pivot[toes_up] += (Q.rot(q, heel) - Q.rot(yaw, heel))[toes_up]
    start = np.flatnonzero(contact[:-1] & ~np.roll(contact[:-1], 1))
    assert len(start) == 1
    planted = np.roll(pivot[:-1], -start[0], axis=0)[:contact[:-1].sum(), :2].copy()
    planted[:, 1] -= np.arange(len(planted)) * speed / FPS
    return np.linalg.norm(planted[:, None] - planted[None, :], axis=2).max() * 1000


def sole_drift(points, contact, speed):
    """Largest horizontal step of the lowest skin vertex while its foot supports the body."""
    on = contact[:-1]
    use = np.flatnonzero(on & np.roll(on, -1))
    p = points[:-1]
    j = p[use, :, 2].argmin(1)
    shift = p[(use + 1) % len(on), j, :2] - p[use, j, :2]
    shift[:, 1] -= speed / FPS
    return np.linalg.norm(shift, axis=1).max() * 1000


def angle(a, b):
    return np.degrees(2 * np.arccos(np.clip(abs((Q.unit(a) * Q.unit(b)).sum(-1)), 0, 1))).max()


def geometry(d, look):
    g = d.g
    mats = set()
    for suf, budget in zip(('', '_1', '_2'), (14000, 3500, 1100)):
        name = 'z_' + look['id'] + suf
        node = g.nodes[d.node[name]]
        mesh = g.j['meshes'][node['mesh']]
        ok(mesh['name'] == name and node['skin'] == 0, name, 'mesh or skin')
        pr, = mesh['primitives']
        mats.add(pr['material'])
        count = len(g.array(pr['indices'])) // 3
        att = pr['attributes']
        w, j = (g.array(att[k]) for k in ('WEIGHTS_0', 'JOINTS_0'))
        pos = g.array(att['POSITION'])
        ok(0 < count <= budget, name, 'triangles', count)
        ok(w.shape == j.shape == (len(pos), 4) and j.max() < 53 and 'JOINTS_1' not in att and 'WEIGHTS_1' not in att,
           name, 'influences')
        ok(w.min() >= 0 and np.allclose(w.sum(1), 1, atol=.002), name, 'weight sums')
        if not suf:
            ok(round(float(pos[:, 1].max()), 2) == look['h'], name, 'height')
        print(name, count, 'triangles', len(pos), 'vertices, max weights', (w > 0).sum(1).max(),
              'height', round(float(pos[:, 1].max()), 5))
    mi, = mats
    mat = g.j['materials'][mi]
    pbr = mat['pbrMetallicRoughness']
    ok(mat['occlusionTexture'] == pbr['metallicRoughnessTexture'] and mat['alphaMode'] == 'MASK', 'ORM or cutoff')
    for key, tex in zip(('col', 'nrm', 'orm', 'emi'), (pbr['baseColorTexture'], mat['normalTexture'],
                                                       mat['occlusionTexture'], mat['emissiveTexture'])):
        image = g.j['images'][g.j['textures'][tex['index']]['source']]
        view = g.j['bufferViews'][image['bufferView']]
        dims = struct.unpack_from('>2I', g.bin, view.get('byteOffset', 0) + 16)
        ok(image['name'] == look['id'] + '_' + key and dims == ((256, 256) if key == 'emi' else (1024, 1024)), image['name'], dims)


def check_slice(look):
    from build_clips import Files, MOST_ROWS, old_rows
    with open(os.path.join(PUB, 'zombies_meta.json')) as f:
        meta = json.load(f)
    spec = next(a for a in meta['looks'] if a['id'] == look)
    rig = spec['rig']
    with open(os.path.join(RAW, 'zombies', 'slice_' + rig + '.json')) as f:
        generated = json.load(f)
    row = next(a for a in generated['looks'] if a['id'] == look)
    ok(all(spec[k] == row[k] for k in ('id', 'rig', 'kinds', 'h', 'r')), 'metadata', row)
    d, live = Files(RAW, rig), Files(os.path.join(RAW, 'zombies-live'), rig)
    r = d.r
    with open(os.path.join(PUB, f'clips_{rig}.bin'), 'rb') as f:
        extra = json.loads(f.read(struct.unpack('<I', f.read(4))[0]))
    def joints(g):
        return [g.nodes[i]['name'] for i in g.j['skins'][0]['joints']]
    ok(len(r.bones) == 53 and r.bones == live.r.bones == extra['bones'], 'clip bone order')
    ok(joints(d.g) == joints(live.g) and np.array_equal(r.par, live.r.par), 'skin order or hierarchy')
    bind = [g.array(g.j['skins'][0]['inverseBindMatrices']) for g in (d.g, live.g)]
    ok(np.allclose(*bind, atol=1e-6, rtol=0), 'inverse bind matrices')
    gap = max(np.linalg.norm(r.h(b) - live.r.h(b)) for b in r.bones) * 1000
    deg = max(angle(d.R[d.node[b]], live.R[live.node[b]]) for b in r.bones)
    print(len(r.bones), 'rest joints, max error %.6f mm %.6f deg' % (gap, deg))
    ok(gap <= .5 and deg < .01, 'rest pose', gap, deg)
    geometry(d, spec)
    rows = sum(a['rows'] for a in extra['clips'])
    total = old_rows(live) + rows
    print('rows with bin', old_rows(d) + rows, 'with full rig', total, 'of', MOST_ROWS)
    ok(max(total, old_rows(d) + rows) <= MOST_ROWS, 'clip budget')
    want = {k: meta['clips'][rig][k] for k in K.WALKER}
    ok(generated['clips'] == want and set(want) <= set(d.old), 'clip metadata')
    ok(len(d.g.j['animations']) == len(d.old), 'duplicate animation names')
    authored = K.Maker(r, rig).make(K.WALKER)
    idle = d.clip('Idle1')
    levels = []
    for suf in ('', '_1', '_2'):
        skin = Skin(d.g, r, mesh='z_' + look + suf)
        for bone in ('head', 'lowerarm_l', 'lowerarm_r', 'calf_l', 'calf_r'):
            share = (np.isin(skin.j, r.desc[bone]) * skin.w).sum(1)
            ok(np.any(share > .99) and np.any((share > .01) & (share < .99)), look + suf, 'cut weights', bone)
        strongest = skin.j[np.arange(len(skin.w)), skin.w.argmax(1)]
        keep = np.isin(strongest, [r.idx[b] for b in ('foot_l', 'foot_r', 'ball_l', 'ball_r')])
        skin.p, skin.w, skin.j = skin.p[keep], skin.w[keep], skin.j[keep]
        shoes = {s: np.isin(strongest[keep], [r.idx['foot_' + s], r.idx['ball_' + s]]) for s in 'lr'}
        levels.append((skin, shoes))
    for name, info in want.items():
        c = d.clip(name)
        duration = max(d.g.array(s['input']).max() for s in d.old[name]['samplers'])
        ok(abs(duration - info['dur']) < .00005 and c.n == authored[name].n == live.frames(name), name, 'duration')
        base = c if info['loop'] else idle
        deg = angle(c.G[[0, -1]], base.G[0])
        mm = np.linalg.norm(c.heads()[[0, -1]] - base.heads()[0], axis=2).max() * 1000
        ok(mm < .5 and deg < .1, name, 'endpoints')
        print(name, '%.4fs gap %.5f mm %.5f deg' % (duration, mm, deg))
        if 'speed' in info:
            drift = [stance(c, s, authored[name].contact[s], info['speed']) for s in 'lr']
            print('  stance L/R %.5f %.5f mm' % tuple(drift))
            ok(max(drift) < 3, name, 'foot slide')
        for level, (skin, shoes) in enumerate(levels):
            points = skin.points(c)
            z = points[:, :, 2] * 1000
            low = z.min(1)
            if level == 1:
                ok(np.abs(np.partition(z, 3, 1)[:, 3]).max() < 20, name, 'floor')
            if 'speed' in info:
                drift = [sole_drift(points[:, shoes[s]], authored[name].contact[s], info['speed']) for s in 'lr']
                print('  level', level, 'sole L/R %.3f %.3f mm per frame, floor %.1f..%.1f mm' %
                      (*drift, low.min(), low.max()))
                ok(max(drift) < 5, name, level, 'sole slide')
            ok(low.min() > -3, name, level, 'below floor', low.min())
        if 'hit' in info:
            bone = 'head' if name == 'Bite' else 'hand_r'
            point = c.heads()[:, r.idx[bone]].copy()
            if bone == 'head':
                point += Q.rot(c.g(bone), np.array([0, -.106, -.04]))
            frame = np.argmin(point[:, 1])
            joint = d.node[bone]
            rot, place = d.g.world(d.old[name], [info['hit']])
            event = place[joint][0].copy()
            if bone == 'head':
                event += Q.rot(Q.mul(rot[joint], Q.conj(d.R[joint]))[0], np.array([0, -.106, -.04]))
            distance = (event[1] - point[frame, 1]) * 1000
            print('  contact %s frame %d peak %.5f s event %.3f s reach difference %.3f mm' %
                  (bone, frame, frame / FPS, info['hit'], distance))
            ok(abs(frame / FPS - info['hit']) <= .5 / FPS and distance < 3, name, 'contact')
    print('FAILED' if bad else 'OK', len(bad))
    return int(bool(bad))


def main():
    if sys.argv[1:2] == ['--slice']:
        return check_slice(sys.argv[2])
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
            for s in ('', '_1', '_2'):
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
