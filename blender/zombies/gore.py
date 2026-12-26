"""zombies_gore.glb: a torn head, arm and leg, chunks of flesh, ribs, and the cap of a stump; one atlas."""
import math
import os

import numpy as np

import build_chars as C
from . import bake, noise as N, paint, quat as Q, rigfile
from .human import get_weights, log
from .looks import GAUNT, RIGS, bare_skull, both, mouth
from .stage import WOUND, Stage, X, Y, Z

LOOK = dict(id='gore', rig='avg', seed=97, skin='old_caucasian_male', age=.8, clothes=[], targets={**GAUNT, 'nose/nose-hump-incr': .8,
            **both('eyes/*eye-bag-incr', 1.0), 'asym/asym-jaw-1-l': 1.0},
            budget=dict(body=2650, eyes=100, teeth=350, tongue=50, flesh=2150, bone=650), tris=(),
            paint=dict(tone='grey', veins=.7, sores=.6, peel=.6, sockets=1.0, fresh=1.0, sink=.3))
CHUNKS = ((.085, .06, .05), (.06, .05, .055), (.11, .045, .04), (.05, .045, .035))


def blob(size, seed, c):
    K, J = 9, 14
    vs = [c + (0, 0, size[2])]
    for i in range(1, K):
        for j in range(J):
            a, b = math.pi * i / K, 2 * math.pi * j / J
            d = np.array([math.sin(a) * math.cos(b), math.sin(a) * math.sin(b), math.cos(a)])
            k = 1 + .55 * float(N.fbm(d[None], 1.6, seed, 3)[0])
            vs.append(c + d * size * k)
    vs.append(c - (0, 0, size[2]))
    I = lambda i, j: 1 + (i - 1) * J + j % J
    fs = [(0, I(1, j), I(1, j + 1)) for j in range(J)] + [(len(vs) - 1, I(K - 1, j + 1), I(K - 1, j)) for j in range(J)]
    fs += [(I(i, j), I(i + 1, j), I(i + 1, j + 1), I(i, j + 1)) for i in range(1, K - 1) for j in range(J)]
    return vs, fs


def build():
    import bpy
    st = Stage(LOOK, RIGS['avg'])
    st.jaw(15, 6)
    st.refine()
    tree = st.tree()
    co = st.co['body']
    neck, elbow, knee = (st.H['neck_01'] + st.H['head']) / 2, st.H['lowerarm_r'], st.H['calf_r']
    nx, ex, kx = Q.unit(st.H['neck_01'] - st.H['head']), Q.unit(elbow - st.H['hand_r']), Q.unit(knee - st.H['foot_r'])
    keep = np.zeros(len(co), bool)
    m = st.m['body']
    for c, ax, names, bone, bn, stick in ((neck, nx, ('neck', 'head', 'spine_03'), 'head', 1, .05),
                                          (elbow - ex * .03, ex, ('lowerarm_r', 'hand_r', 'thumb', 'index', 'middle', 'ring', 'pinky', 'upperarm_r'), 'lowerarm_r', 2, .05),
                                          (knee - kx * .04, kx, ('calf_r', 'foot_r', 'ball_r', 'thigh_r'), 'calf_r', 2, .06)):
        d = (co - c) @ ax + .02 * N.fbm(co, 28, 5, 4)
        on = st.weight('body', *names) > .5
        if bone == 'lowerarm_r':
            on &= co[:, 0] < 0
        keep |= on & (d < 0)
        m[on, WOUND] = np.maximum(m[on, WOUND], N.step(-.03, -.006, d[on]))
        m[on, 1] = np.maximum(m[on, 1], N.step(-.16, -.01, d[on]))
        st.end_cap(c, ax, bone, tree, 300 + len(bone), stick, 6, .08, bn)
    f, n = st.at('head', .6, (.7, -.4, .5), outside=True)
    bare_skull(st, f, n, .05, 301)
    f, n = st.at('head', .35, (-.75, -.6, 0), outside=True)
    st.crater(f, n, .035, .010, 302, limb='head')
    keep = keep if len(keep) == len(st.co['body']) else None
    st.cut('body', keep)
    st.push('body')
    for i, s in enumerate(CHUNKS):
        c = np.array([3.0 + i, 0, 0])
        vs, fs = blob(np.array(s), 310 + i, c)
        st.add('flesh', 'flesh', vs, fs, {'pelvis': 1.0})
        if i != 1:
            st.tube('bone', 'bone', [c + (-s[0] * 1.15, .01, .0), c + (-.02, .0, .01), c + (s[0] * (1.25 if i == 2 else .3), -.005, .012)],
                    np.array([.008, .012, .011]), {'pelvis': 1.0}, 320 + i, 7, .3)
    for k in range(4):          # ribs with the flesh between them
        t = np.linspace(0, 1, 9)
        path = np.stack([7 + .15 * np.sin(t * 2.2) - .08, -.12 * np.cos(t * 2.2), k * .032 - .05 - .05 * t], 1)
        st.tube('bone', 'bone', path[:9 - k % 2 * 2], .0068, {'pelvis': 1.0}, 330 + k, 6, .15, 1.5)
        if k < 3:
            st.tube('flesh', 'flesh', path[:7] + (-.004, 0, .016), np.array([.012, .013, .012, .010, .010, .008, .004]), {'pelvis': 1.0}, 340 + k, 6, .4, .35)
    st.end_cap(np.array([8.0, 0, 0]), Z, 'pelvis', None, 350, .035, 0, 0, 1, .055)
    ob = st.low(LOOK['budget'])
    bake.pack(ob, st, 1024)
    maps = bake.bake(ob, st, 1024)
    bake.save(st, [ob], maps)
    paint.paint('gore')
    split()


def split():
    import bmesh
    import bpy
    C.clear_scene()
    ob = rigfile.load_levels('gore')[0]
    bones = [g.name for g in ob.vertex_groups]
    W = get_weights(ob, bones)
    pick = lambda *n: sum(W[:, i] for i, b in enumerate(bones) if b.startswith(n)) > .5
    co = C.mesh_co(ob)
    far = co[:, 0] > 2
    zone = {'gib_head': pick('head', 'neck', 'spine') & ~far, 'gib_arm': pick('lowerarm', 'hand', 'thumb', 'index', 'middle', 'ring', 'pinky', 'upperarm') & ~far,
            'gib_leg': pick('calf', 'foot', 'ball', 'thigh') & ~far}
    for i, n in enumerate(['gib_chunk_0', 'gib_chunk_1', 'gib_chunk_2', 'gib_chunk_3', 'gib_rib', 'stump']):
        zone[n] = np.abs(co[:, 0] - 3 - i) < .5
    obs, total = [], 0
    for name, z in zone.items():
        o = ob.copy()
        o.data = ob.data.copy()
        o.name = o.data.name = name
        bpy.context.scene.collection.objects.link(o)
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not z[f.verts[0].index]], context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        bm.to_mesh(o.data)
        bm.free()
        o.vertex_groups.clear()
        p = C.mesh_co(o)
        if name == 'stump':     # radius 1, the axis is +Z here = +Y in the game
            p = (p - (8, 0, 0)) / .055
        else:
            p = p - (p.min(0) + p.max(0)) / 2
        o.data.vertices.foreach_set('co', p.astype(np.float32).ravel())
        o.data.update()
        total += C.tri_count(o)
        obs.append(o)
        log(name, C.tri_count(o), 'size', np.ptp(p, axis=0).round(2))
    log('gore tris', total)
    bpy.data.objects.remove(ob, do_unlink=True)
    os.makedirs(rigfile.RAW, exist_ok=True)
    path = os.path.join(rigfile.RAW, 'zombies_gore.glb')
    rigfile.export(path, obs, obs[0])
    from .glb import Glb
    g = Glb(path)
    rigfile.patch(g)
    g.save(path)
