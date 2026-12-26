"""Previews of the old people in the poses of the game, with the clips of the published body files and an AK-74M."""
import json
import os

import bpy
import numpy as np

import build_chars as C
from zombies import quat as Q
from zombies.glb import Glb

from . import merge, view as V
from .body import Base, up

CACHE = merge.CACHE
LEGS = ('pelvis', 'thigh', 'calf', 'foot', 'ball')
POSES = (('Idle', None, 0), ('Jog', None, .30), ('Idle', 'Aim_ak74m', 0), ('CrouchIdle', 'Aim_ak74m', 0), ('Sit', None, 0), ('ProneIdle', 'AimProne_ak74m', 0))


def clip_of(g, low, high):
    """The clip `low`, with the bones of the upper body from `high`."""
    by = {a['name']: a for a in g.j['animations']}
    a = by[low]
    if not high:
        return a
    b, n = by[high], len(a['samplers'])
    leg = lambda c: g.nodes[c['target']['node']]['name'].startswith(LEGS + ('Root',))
    return dict(samplers=a['samplers'] + b['samplers'], channels=[c for c in a['channels'] if leg(c)] + [dict(c, sampler=c['sampler'] + n) for c in b['channels'] if not leg(c)])


class Poser:
    def __init__(self, body):
        self.base = b = Base(body)
        self.R0, self.T0 = b.g.world()

    def pose(self, low, high=None, t=0.0):
        g = self.base.g
        c = clip_of(g, low, high)
        end = max(float(g.array(s['input']).max()) for s in c['samplers'][:3])
        R, T = g.world(c, np.array([t * end]))
        return {b: (Q.mul(R[i][0], Q.conj(self.R0[i][0])), self.T0[i][0], T[i][0]) for b, i in self.base.node.items() if b in self.base.joints}

    @staticmethod
    def skin(p, w, bones, P):
        out = np.zeros_like(p)
        for k, b in enumerate(bones):
            on = w[:, k] > 0
            if on.any():
                q, a, c = P[b]
                out[on] += w[on, k, None] * (Q.rot(q, p[on] - a) + c)
        return out


_gun = {}


def gun(name='w_ak74m'):
    """(points, triangles) of a weapon, glTF axes of its root."""
    if name not in _gun:
        path = os.path.join(CACHE, 'weapons_open.glb')
        if not os.path.exists(path):
            merge.subprocess.run([merge.PACK, '-i', os.path.join(merge.PUB, 'weapons.glb'), '-o', path, '-kn', '-km', '-ke', '-noq'], check=True)
        g = Glb(path)
        R, T = g.world()
        root = next(i for i, n in enumerate(g.nodes) if n.get('name') == name)
        ps, fs, n = [], [], 0
        todo = [root]
        while todo:
            i = todo.pop()
            todo += g.nodes[i].get('children', ())
            if 'mesh' not in g.nodes[i]:
                continue
            for p in g.j['meshes'][g.nodes[i]['mesh']]['primitives']:
                v = Q.rot(R[i][0], g.array(p['attributes']['POSITION']).astype(float)) + T[i][0]
                v = Q.rot(Q.conj(R[root][0]), v - T[root][0])
                ps.append(v)
                fs.append(g.array(p['indices']).reshape(-1, 3).astype(int) + n)
                n += len(v)
        _gun[name] = np.concatenate(ps), np.concatenate(fs)
    return _gun[name]


def place_gun(po, P, body):
    """Points of the gun in the hand, as attachWeapon of actors.js."""
    with open(os.path.join(merge.PUB, 'chars_meta.json')) as f:
        aim = json.load(f)['aim'][body]['ak74m']
    v, f = gun()
    q = np.array(aim['quat'])[[3, 0, 1, 2]]
    w = up(Q.rot(q, v) + np.array(aim['pos']))                 # in the aim pose
    A = po.pose('Idle', 'Aim_ak74m')['hand_r']
    rest = Q.rot(Q.conj(A[0]), w - A[2])
    return Q.rot(P['hand_r'][0], rest) + P['hand_r'][2], f


CAP = 256        # px: the build of the game (web/sharedTextures.js)


def actor(i, po, P, vest=False, weapon=False):
    with open(os.path.join(CACHE, f'{i}.json')) as f:
        info = json.load(f)
    d = np.load(os.path.join(CACHE, f'{i}_mesh.npz'))
    file = lambda g, k: os.path.join(CACHE, f'{i}{"B" if g == "cloth" else "A"}_{k}.png')
    out = []
    for g in ('skin', 'head', 'cloth', 'eyes', 'hair'):
        p = po.skin(d[f'{g}_p'].astype(float), d[f'{g}_w'], info['bones'], P)
        if g == 'hair':
            out.append(V.show('v_hair', p, d['hair_f'], d['hair_uv'], os.path.join(CACHE, 'hair.png'), alpha='blend', cap=CAP, rough=.62, tint=tuple(np.minimum(merge.linear(info['hair']) * 1.25, 1))))
        else:
            out.append(V.show('v_' + g, p, d[f'{g}_f'], d[f'{g}_uv'], file(g, 'col'), nrm=file(g, 'nrm'), orm=file(g, 'orm'), cap=CAP))
    if vest:
        for v, f, j, w in po.base.mesh('vest'):
            W = np.zeros((len(v), len(po.base.joints)))
            for k in range(4):
                np.add.at(W, (np.arange(len(v)), j[:, k]), w[:, k])
            out.append(V.show('v_vest', po.skin(v, W, po.base.joints, P), f, col=(.13, .15, .08), rough=.9))
    if weapon:
        v, f = place_gun(po, P, info['body'])
        out.append(V.show('v_gun', v, f, col=(.03, .03, .03), rough=.5, smooth=False))
    return out, info


def clear(obs):
    for o in obs:
        me, ms = o.data, list(o.data.materials)
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(me)
        for m in ms:
            bpy.data.materials.remove(m)


def sheet(i, name=None):
    os.makedirs(V.PREV, exist_ok=True)
    C.clear_scene()
    po = Poser(merge.LOOKS[i])
    cam = V.camera(560, 900, 24)
    bpy.context.scene.view_settings.view_transform = 'AgX'
    P = po.pose('Idle')
    obs, info = actor(i, po, P)
    h = info['S'] * .5
    row = [V.take(cam, (0, 0, h), w, info['S'] * 1.1, 560, 900) for w in ((0, -1, 0), (1, 0, 0), (0, 1, 0))]
    q, a, b = P['head']
    e = Q.rot(q, (np.array(info['eye']['l']) + info['eye']['r']) / 2 - a) + b + (0, .04, -.035)
    faces = [V.take(cam, e, w, .36, 900, 900) for w in ((0, -1, 0), (-.75, -1, .08), (1, 0, 0), (.5, 1, .2))]
    clear(obs)
    rows = [row + faces[:2], ]
    r2 = []
    for low, high, t in POSES:
        P = po.pose(low, high, t)
        obs, _ = actor(i, po, P, weapon=bool(high))
        flat = low == 'ProneIdle'
        c = (0, -.35, .2) if flat else (0, -.1 if low == 'Sit' else 0, h * (.93 if low != 'CrouchIdle' else .75))
        r2.append(V.take(cam, c, (-.9, -1, .25) if not flat else (-1, -.45, .35), 1.95 if flat else info['S'] * 1.12, 560, 900))
        clear(obs)
    P = po.pose('Idle', 'Aim_ak74m')
    obs, _ = actor(i, po, P, vest=True, weapon=True)
    r2.append(V.take(cam, (0, 0, h), (-.6, -1, .2), info['S'] * 1.1, 560, 900))
    r2.append(V.take(cam, (0, 0, h), (.5, 1, .2), info['S'] * 1.1, 560, 900))
    clear(obs)
    pad = lambda r, w: r + [np.full((900, w - sum(x.shape[1] for x in r), 4), .5, np.float32)] if sum(x.shape[1] for x in r) < w else r
    w = max(sum(x.shape[1] for x in r) for r in (rows[0], r2, faces[2:]))
    V.save([pad(rows[0], w), pad(r2, w), pad(faces[2:], w)], name or f'elder_{i}')
