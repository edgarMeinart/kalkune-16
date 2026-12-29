"""The MakeHuman base of the people of the menu in numpy: the body of build_chars.py with all its helper points, the UV, the weights of
the published skeleton, and the shape targets of MPFB as arrays. `dump` runs in Blender once; the rest needs only numpy."""
import gzip
import os
import subprocess
import sys

import numpy as np

if not __package__ or 'zombies' not in sys.modules:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zombies.glb import Glb

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, 'data', 'glb', 'faces')          # stages of the build, not in git
EXT = os.path.join(ROOT, '.blender-user', 'extensions')
MPFB = os.path.join(EXT, 'user_default', 'mpfb', 'data')
ASSETS = os.path.join(EXT, '.user', 'user_default', 'mpfb', 'data')
ART = os.environ.get('KALKUNE_ART') or os.path.join(os.path.dirname(ROOT), 'Kalkune', 'game', 'menu', 'art')      # the portraits: the repository of the page
OPEN = {b: os.path.join(CACHE, f'open_{b}.glb') for b in 'mf'}
BODY = 13380                 # the points of the body; behind them are the helpers


def dump(path, body):
    """Points (all 19158, metres of the game), faces and UV of the body."""
    import build_chars as C
    from zombies.human import create, get_co, services, shape_co
    C.clear_scene()
    HS, TS, HOP, _ = services()
    cfg = C.BODIES[body]
    macro = TS.get_default_macro_info_dict()
    keys = {k: cfg[k] for k in ('gender', 'muscle', 'weight', 'height')}
    macro.update(keys)
    macro['race'] = {'caucasian': 1.0, 'african': 0.0, 'asian': 0.0}
    bm = HS.create_human(macro_detail_dict=macro)
    for k, v in keys.items():
        HOP.set_value(k, v, entity_reference=bm)
    TS.reapply_macro_details(bm)
    raw = shape_co(bm)
    me = bm.data
    quads, uvs = [], []
    lay = me.uv_layers[0].data
    for p in me.polygons:
        if max(p.vertices) < BODY:
            quads.append(list(p.vertices) if len(p.vertices) == 4 else [*p.vertices, -1])
            uv = [tuple(lay[i].uv) for i in p.loop_indices]
            uvs.append(uv if len(uv) == 4 else [*uv, (0, 0)])
    np.savez(path, raw=raw, quads=np.array(quads), uvs=np.array(uvs, np.float32), size=cfg['size'])


def target(name):
    """(points, moves) of a target in the raw units of the base (Blender axes)."""
    path = os.path.join(MPFB, 'targets', name + '.target.gz')
    idx, d = [], []
    with gzip.open(path, 'rt') as f:
        for ln in f:
            q = ln.split()
            if len(q) == 4 and not ln.startswith('#'):
                idx.append(int(q[0]))
                x, y, z = map(float, q[1:])
                d.append((x * .1, -z * .1, y * .1))
    return np.array(idx), np.array(d)


def proxy(name, kind):
    """An asset (.mhclo): the binding of its points and its faces with the UV."""
    folder = os.path.join(ASSETS, kind, name)
    bind, scale, sec, obj = [], {}, None, None
    with open(os.path.join(folder, name + '.mhclo')) as f:
        for ln in f:
            q = ln.split()
            if not q or q[0].startswith('#'):
                continue
            if q[0] == 'obj_file':
                obj = q[1]
            elif q[0] in ('x_scale', 'y_scale', 'z_scale'):
                scale[q[0][0]] = (int(q[1]), int(q[2]), float(q[3]))
            elif q[0] == 'verts':
                sec = 'v'
            elif q[0] in ('weights', 'delete_verts'):
                sec = None
            elif sec == 'v' and not q[0][0].isalpha():
                if len(q) == 1:
                    bind.append((int(q[0]),) * 3 + (1., 0., 0., 0., 0., 0.))
                else:
                    bind.append(tuple(map(int, q[:3])) + tuple(map(float, q[3:9])))
    vt, fs, fu = [], [], []
    with open(os.path.join(folder, obj)) as f:
        for ln in f:
            q = ln.split()
            if ln.startswith('vt '):
                vt.append((float(q[1]), float(q[2])))
            elif ln.startswith('f '):
                c = [x.split('/') for x in q[1:]]
                for k in range(1, len(c) - 1):
                    fs.append([int(c[i][0]) - 1 for i in (0, k, k + 1)])
                    fu.append([int(c[i][1]) - 1 for i in (0, k, k + 1)])
    return dict(bind=np.array(bind), scale=scale, f=np.array(fs), uv=np.array(vt)[np.array(fu)])


def fit(prox, raw):
    """The points of an asset on the base `raw`."""
    b = prox['bind']
    i = b[:, :3].astype(int)
    p = (raw[i] * b[:, 3:6, None]).sum(1)
    s = {}
    for a, c in (('x', 0), ('y', 2), ('z', 1)):          # the axes of the file: y up
        u = prox['scale'].get(a)
        s[a] = abs(raw[u[0], c] - raw[u[1], c]) / u[2] if u else 1.0
    return p + np.stack([b[:, 6] * s['x'], -b[:, 8] * s['z'], b[:, 7] * s['y']], 1)


class Human:
    """The shape of a man or a woman: `raw` + the targets, in metres of the published body file."""

    def __init__(self, body='m'):
        d = np.load(os.path.join(CACHE, f'base_{body}.npz'))
        self.body = body
        self.raw, self.quads, self.uvs = d['raw'], d['quads'], d['uvs']
        b = self.raw[:BODY]
        self.k = float(d['size']) / np.ptp(b[:, 2])
        # the soles of the shoes stand on the floor (scale_character of build_chars.py): the published body tells how high
        self.off = np.array([0, 0, published(body)['mesh']('body')['p'][:, 2].min() - b[:, 2].min() * self.k])
        eyes = fit(proxy('low-poly', 'eyes'), self.raw)
        self.up = float(eyes[:, 2].mean()) - 1.68789          # how much higher her eyes are than his (raw)

    def shaped(self, weights):
        """`weights` = {target: amount}; `*` in a name = both sides, a signed pair `name-decr|incr` = minus or plus."""
        raw = self.raw.copy()
        for name, w in weights.items():
            for n, a in names(name, w):
                i, d = target(n)
                raw[i] += d * a
        return raw

    def place(self, raw):
        return raw * self.k + self.off


def names(name, w):
    """The files of one signed amount."""
    if '|' in name:
        a, plus = name.split('|')
        a, minus = a.rsplit('-', 1)
        name, w = f'{a}-{plus if w > 0 else minus}', abs(w)
    return [(name.replace('*', s), w) for s in 'lr'] if '*' in name else [(name, w)]


_open = {}


def published(body='m'):
    """A body file without its compression (tools: gltfpack), by the name of the mesh, in Blender axes."""
    if body not in _open:
        if not os.path.exists(OPEN[body]):
            from elders.merge import PACK, PUB
            subprocess.run([PACK, '-i', os.path.join(PUB, f'chars_{body}.glb'), '-o', OPEN[body], '-kn', '-km', '-ke', '-kv', '-noq', '-ac', '-af', '0'], check=True)
        g = Glb(OPEN[body])
        node = {n.get('name'): i for i, n in enumerate(g.nodes)}
        joints = [g.nodes[i]['name'] for i in g.j['skins'][0]['joints']]

        def mesh(name):
            p = g.j['meshes'][g.nodes[node[name]]['mesh']]['primitives'][0]
            a = p['attributes']
            W = np.zeros((g.j['accessors'][a['POSITION']]['count'], len(joints)))
            j, w = g.array(a['JOINTS_0']).astype(int), g.array(a['WEIGHTS_0']).astype(float)
            np.add.at(W, (np.arange(len(W))[:, None], j), w)
            up = lambda v: np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1).astype(float)
            return dict(p=up(g.array(a['POSITION'])), n=up(g.array(a['NORMAL'])), uv=g.array(a['TEXCOORD_0']).astype(float), w=W, m=g.array(a['_FEATURE_ID_0'])[:, 0].astype(int),
                        f=g.array(p['indices']).reshape(-1, 3).astype(int))
        _, T = g.world()
        _open[body] = dict(mesh=mesh, joints=joints, glb=g, head={b: T[node[b]][0] for b in joints})
    return _open[body]
