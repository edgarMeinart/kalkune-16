"""The four profession garments (walker, electrician, poacher, feldsher) for both bodies, worn over all looks.

  ../.street/go.sh 4 blender -b --factory-startup --python-exit-code 1 -P blender/build_job_outfits.py -- [options]

Writes data/glb/job_outfits.glb (raw: armatures `m` and `f` with the bones, the rest pose and the joint order of
web/public/chars_<body>.glb, the meshes `<body>_<job>` skinned to them, one material and a 512 px colour / normal / ORM
atlas each, no animations) and a sheet of each garment on two looks to OUT.

The bodies are gltfpack files: ../Kalkune/tools/unpack.mjs (bun) decodes them once into OUT/cache. All geometry,
skinning, checks and the export are numpy code on the decoded files, so the same numbers come out in Blender and in a
plain `python3 blender/build_job_outfits.py --soft` (numpy + scipy; a small software rasteriser draws the sheets then:
the start of Blender can wait for minutes on a loaded machine). Blender draws the sheets with Cycles.

Options: --bodies m,f  --jobs walker,…  --looks <i,j>  --no-sheets  --soft (software sheets also in Blender)
         --no-export  --samples n  --px n (pixels of a metre on a sheet)

Axes: Blender (x = left of the character, -y = front, z = up), metres; the files are glTF (y up, +z front).
A garment lies on the envelope of ALL looks of its body with the plate carrier: `TorsoChart` and `SleeveChart` hold
the outermost radius of them round the spine and the arms, so the ease is larger where the widest clothes are.
"""
import argparse
import json
import math
import os
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

import numpy as np

try:
    import bpy
    from mathutils.bvhtree import BVHTree
except ImportError:
    bpy = None
    from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'web/public'
DEST = ROOT / 'data/glb/job_outfits.glb'
OUT = Path('/var/tmp/professions/outfit')
try:
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / '.w').write_text('')
    (OUT / '.w').unlink()
except OSError:
    OUT = ROOT / 'build_shots'
    OUT.mkdir(exist_ok=True)
CACHE = OUT / 'cache'
UNPACK = ROOT.parent / 'Kalkune/tools/unpack.mjs'

JOBS = dict(walker=1200, electrician=2500, poacher=3500, feldsher=3500)      # triangle limits
CLIPS = ('Idle', 'Sprint', 'CrouchWalk', 'ProneCrawl', 'Sit')
FRAMES = 6              # frames of each clip in the check
DEEP, SHARE = 0.015, 0.02     # a pose fails when more than SHARE of the vertices are deeper than DEEP in the clothes
SHEET = (('Idle', 0.0, 0), ('Idle', 0.0, 180), ('Idle', 0.0, 40), ('Sprint', 0.3, 50), ('CrouchWalk', 0.25, 40),
         ('Sit', 0.0, 50))      # clip, part of its length, turn of the figure in degrees
TEX = 512
AX = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)      # glTF -> Blender
AX4 = np.eye(4)
AX4[:3, :3] = AX
ARM = ('clavicle', 'upperarm', 'lowerarm', 'hand', 'index', 'middle', 'pinky', 'ring', 'thumb')
LIMB = ARM[1:]
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.1f}]', *a, flush=True)


# ------------------------------------------------------------------------------------------------ small maths

def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def smoothstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def quat_mat(q):
    x, y, z, w = np.moveaxis(np.asarray(q, float), -1, 0)
    m = np.empty(q.shape[:-1] + (3, 3))
    m[..., 0, 0] = 1 - 2 * (y * y + z * z)
    m[..., 0, 1] = 2 * (x * y - z * w)
    m[..., 0, 2] = 2 * (x * z + y * w)
    m[..., 1, 0] = 2 * (x * y + z * w)
    m[..., 1, 1] = 1 - 2 * (x * x + z * z)
    m[..., 1, 2] = 2 * (y * z - x * w)
    m[..., 2, 0] = 2 * (x * z - y * w)
    m[..., 2, 1] = 2 * (y * z + x * w)
    m[..., 2, 2] = 1 - 2 * (x * x + y * y)
    return m


def rot_axis(axis, ang):
    """3 x 3 rotation about `axis` by `ang` radians."""
    x, y, z = unit(np.asarray(axis, float))
    c, s = math.cos(ang), math.sin(ang)
    return np.array([[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
                     [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
                     [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]])


def face_normals(P, F):
    return unit(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]))


def weld(P, tol=1e-5):
    """Index of the first vertex at the place of each vertex."""
    _, first, inv = np.unique(np.round(P / tol).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    return first[inv.ravel()]


def vertex_normals(P, F, hard=None, w=None):
    """Smooth normals over the welded places; the vertices in `hard` keep the normals of their own triangles."""
    w = weld(P) if w is None else w
    if hard is not None:
        w = np.where(hard, np.arange(len(P)), w)
    n = np.zeros_like(P)
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    for k in range(3):
        np.add.at(n, w[F[:, k]], fn)
    return unit(n[w])


def lattice(n):
    return np.array([(i, j, n - i - j) for i in range(n + 1) for j in range(n + 1 - i)], float) / n


def pieces(n):
    """The centres of the n * n equal parts of a triangle, barycentric."""
    up = [((i + 1 / 3) / n, (j + 1 / 3) / n) for i in range(n) for j in range(n - i)]
    down = [((i + 2 / 3) / n, (j + 2 / 3) / n) for i in range(n - 1) for j in range(n - 1 - i)]
    uv = np.array(up + down)
    return np.concatenate([uv, 1 - uv.sum(1, keepdims=True)], 1)


def tri_samples(P, F, spacing, most=10):
    """Points on the triangles, about `spacing` apart, each for an equal part of its triangle:
    (bary (m, 3), triangle (m,), parts of that triangle (m,))."""
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    size = np.maximum(np.maximum(np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1)),
                      np.linalg.norm(a - c, axis=1))
    n = np.clip(np.ceil(size / spacing), 1, most).astype(int)
    bary, tri, parts = [], [], []
    for k in np.unique(n):
        idx = np.nonzero(n == k)[0]
        L = pieces(k)
        bary.append(np.tile(L, (len(idx), 1)))
        tri.append(np.repeat(idx, len(L)))
        parts.append(np.full(len(idx) * len(L), len(L)))
    return np.concatenate(bary), np.concatenate(tri), np.concatenate(parts)


def at_samples(P, F, bary, tri):
    return np.einsum('mk,mkj->mj', bary, P[F[tri]])


def closest_tri(p, a, b, c):
    """Closest point of triangles to points (Ericson): barycentric coordinates (n, 3)."""
    ab, ac = b - a, c - a
    ap, bp, cp = p - a, p - b, p - c
    d1, d2 = (ab * ap).sum(-1), (ac * ap).sum(-1)
    d3, d4 = (ab * bp).sum(-1), (ac * bp).sum(-1)
    d5, d6 = (ab * cp).sum(-1), (ac * cp).sum(-1)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    den = va + vb + vc
    den = np.where(np.abs(den) < 1e-30, 1, den)
    v, w = vb / den, vc / den
    with np.errstate(divide='ignore', invalid='ignore'):
        m = (va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0)
        t = np.nan_to_num((d4 - d3) / ((d4 - d3) + (d5 - d6)))
        v, w = np.where(m, 1 - t, v), np.where(m, t, w)
        m = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
        t = np.nan_to_num(d2 / (d2 - d6))
        v, w = np.where(m, 0, v), np.where(m, t, w)
        m = (d6 >= 0) & (d5 <= d6)
        v, w = np.where(m, 0, v), np.where(m, 1, w)
        m = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
        t = np.nan_to_num(d1 / (d1 - d3))
        v, w = np.where(m, t, v), np.where(m, 0, w)
        m = (d3 >= 0) & (d4 <= d3)
        v, w = np.where(m, 1, v), np.where(m, 0, w)
        m = (d1 <= 0) & (d2 <= 0)
        v, w = np.where(m, 0, v), np.where(m, 0, w)
    return np.stack([1 - v - w, v, w], -1)


class Surface:
    """Nearest point queries on a triangle mesh: the BVH of Blender, else a k-d tree of surface samples."""

    def __init__(self, P, F, w=None, samples=None, coarse=None):
        """w: the welded places of the vertices; samples, coarse: tri_samples of the rest pose at 8 and 20 mm
        (all three only save time)."""
        self.P, self.F = np.asarray(P, float), F
        cr = np.cross(self.P[F[:, 1]] - self.P[F[:, 0]], self.P[F[:, 2]] - self.P[F[:, 0]])
        self.area = np.linalg.norm(cr, axis=1) / 2
        self.N = cr / np.maximum(2 * self.area, 1e-12)[:, None]
        self.VN = vertex_normals(self.P, F, w=w)
        self.coarse = coarse
        if bpy:
            self.tree = BVHTree.FromPolygons(self.P.tolist(), F.tolist())
        else:
            bary, self.tri, _ = samples or tri_samples(self.P, F, 0.008)
            self.tree = cKDTree(at_samples(self.P, F, bary, self.tri))

    def wind(self, Q):
        """The winding number of the surface round each query (about 1 inside, 0 outside), from surface samples
        as dipoles. It does not depend on one face, so it is right beside rims, slits and double cloth; it is
        wrong nearer than the samples (20 mm) to the surface."""
        if self.coarse is None:
            self.coarse = tri_samples(self.P, self.F, 0.02)
        bary, tri, parts = self.coarse
        pts = at_samples(self.P, self.F, bary, tri).astype(np.float32)
        dip = (self.N[tri] * (self.area[tri] / parts / (4 * np.pi))[:, None]).astype(np.float32)
        out = np.empty(len(Q))
        Q = np.asarray(Q, np.float32)
        for i in range(0, len(Q), 48):
            v = pts[None] - Q[i:i + 48, None]
            d2 = np.maximum((v * v).sum(-1), 1e-8)
            out[i:i + 48] = ((v * dip[None]).sum(-1) / (d2 * np.sqrt(d2))).sum(1)
        return out

    def inside(self, Q, near=0.012):
        """(inside, distance to the surface, its normal there) of each query. Nearer than `near` the side of the
        nearest point decides, farther the winding number."""
        s, dist, n = self.side(Q)
        ins = s < 0
        far = ins & (dist > near)
        if far.any():
            ins[far] = self.wind(Q[far]) > 0.5
        return ins, dist, n, s

    def nearest(self, Q):
        """(triangle, barycentric, point, distance) of the nearest surface point of each query."""
        Q = np.asarray(Q, float)
        P, F = self.P, self.F
        if bpy:
            find = self.tree.find_nearest
            tri = np.array([find(q)[2] for q in Q.tolist()], int)
            bary = closest_tri(Q, P[F[tri, 0]], P[F[tri, 1]], P[F[tri, 2]])
        else:
            k = 12
            cand = self.tri[self.tree.query(Q, k)[1]]                       # (n, k)
            q = np.repeat(Q[:, None], k, 1)
            b = closest_tri(q, P[F[cand, 0]], P[F[cand, 1]], P[F[cand, 2]])
            pt = np.einsum('nkc,nkcj->nkj', b, P[F[cand]])
            best = np.argmin(((pt - q) ** 2).sum(-1), 1)
            rows = np.arange(len(Q))
            tri, bary = cand[rows, best], b[rows, best]
        pt = np.einsum('nc,ncj->nj', bary, P[F[tri]])
        return tri, bary, pt, np.linalg.norm(pt - Q, axis=1)

    def side(self, Q):
        """(height over the surface along its normal, distance, that normal) at the nearest point of each query.
        The normal is the smooth one: at a rim, where an outer and an inner face meet, a face normal tells nothing."""
        tri, bary, pt, dist = self.nearest(Q)
        n = np.einsum('nk,nkj->nj', bary, self.VN[self.F[tri]])
        flat = np.linalg.norm(n, axis=1) < 0.2
        n[flat] = self.N[tri[flat]]
        n = unit(n)
        return ((Q - pt) * n).sum(1), dist, n


# ------------------------------------------------------------------------------------------------ the body files

def read_glb(path):
    buf = path.read_bytes()
    size = struct.unpack_from('<I', buf, 12)[0]
    return json.loads(buf[20:20 + size]), buf[28 + size:]


DTYPES = {5120: 'i1', 5121: 'u1', 5122: '<i2', 5123: '<u2', 5125: '<u4', 5126: '<f4'}


def accessor(doc, blob, i):
    a = doc['accessors'][i]
    v = doc['bufferViews'][a['bufferView']]
    k = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4, MAT4=16)[a['type']]
    t = np.dtype(DTYPES[a['componentType']])
    data = np.ndarray((a['count'], k), t, blob, v.get('byteOffset', 0) + a.get('byteOffset', 0),
                      (v.get('byteStride', k * t.itemsize), t.itemsize))
    return data / np.iinfo(t).max if a.get('normalized') else np.array(data)


def kind_of(name):
    if name.startswith(('short', 'ponytail', 'bob', 'eyebrows', 'eyelashes')):
        return 'hair'
    if name.startswith('eyes'):
        return 'eyes'
    if name.startswith(('body', 'skin_', 'head_')):
        return 'skin'
    if name.startswith('shoes'):
        return 'shoes'
    return 'vest' if name == 'vest' else 'suit'


class Body:
    """One chars file: skeleton, clips, meshes and looks, in Blender axes."""

    def __init__(self, sex):
        self.sex = sex
        src, dst = PUBLIC / f'chars_{sex}.glb', CACHE / f'chars_{sex}.glb'
        if not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime:
            CACHE.mkdir(exist_ok=True, parents=True)
            subprocess.run(['bun', str(UNPACK), str(src), str(dst)], check=True)
        doc, blob = self.doc, self.blob = read_glb(dst)
        nodes = doc['nodes']
        skin = doc['skins'][0]
        self.ids = ids = skin['joints']
        self.names = [nodes[i]['name'] for i in ids]
        up = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}
        self.parent = [ids.index(up[i]) if up.get(i) in ids else -1 for i in ids]
        for i, p in zip(ids, self.parent):
            if p < 0:       # the armature node over the root bone has no transform
                assert not any(k in nodes[up[i]] for k in ('translation', 'rotation', 'scale', 'matrix'))
                self.holder = up[i]
        assert all(p < j for j, p in enumerate(self.parent)) or True
        self.order = sorted(range(len(ids)), key=lambda j: self.depth(j))
        self.rest = [np.array([nodes[i].get(k, d) for i in ids], float)
                     for k, d in (('translation', (0, 0, 0)), ('rotation', (0, 0, 0, 1)), ('scale', (1, 1, 1)))]
        self.ib = accessor(doc, blob, skin['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)
        bind = np.linalg.inv(self.ib)
        self.joint = {n: AX @ bind[j, :3, 3] for j, n in enumerate(self.names)}       # rest places of the joints
        err = np.abs(self.world(self.rest) @ self.ib - np.eye(4)).max()
        assert err < 1e-4, f'the rest pose of {sex} is not the bind pose ({err})'
        self.clips = {}
        for a in doc['animations']:
            if a['name'] not in CLIPS:
                continue
            tracks = []
            for ch in a['channels']:
                if ch['target']['node'] not in ids:
                    continue
                s = a['samplers'][ch['sampler']]
                assert s.get('interpolation', 'LINEAR') == 'LINEAR'
                tracks.append((ids.index(ch['target']['node']), 'trs'.index(ch['target']['path'][0]),
                               accessor(doc, blob, s['input'])[:, 0].astype(float),
                               accessor(doc, blob, s['output']).astype(float)))
            self.clips[a['name']] = (max(t[2][-1] for t in tracks), tracks)
        self.meshes = {}
        for n in nodes:
            if 'skin' not in n or n['name'].startswith('fp_'):
                continue
            prims = []
            for p in doc['meshes'][n['mesh']]['primitives']:
                at = p['attributes']
                W = accessor(doc, blob, at['WEIGHTS_0']).astype(float)
                prims.append(dict(P=accessor(doc, blob, at['POSITION']).astype(float) @ AX.T,
                                  F=accessor(doc, blob, p['indices']).reshape(-1, 3).astype(int),
                                  J=accessor(doc, blob, at['JOINTS_0']).astype(int), W=W / W.sum(1, keepdims=True),
                                  mask=accessor(doc, blob, at['_FEATURE_ID_0'])[:, 0].astype(np.int64)))
            self.meshes[n['name']] = prims
        meta = json.loads((PUBLIC / 'chars_meta.json').read_text())['looks']
        self.looks = {i: lk for i, lk in enumerate(meta) if lk['body'] == sex}
        self.H = float(self.meshes['body'][0]['P'][:, 2].max())
        self.k = self.H / 1.78
        self.geo = {}

    def after(self, name):
        """The next joint of the chain of a bone (its own name at the end of a chain)."""
        kids = [n for n, p in zip(self.names, self.parent) if p == self.names.index(name)]
        for want in ('spine_01', 'neck_01', 'middle_01'):
            kids = [n for n in kids if n.startswith(want)] or kids
        return kids[0] if kids else name

    def depth(self, j):
        return 0 if self.parent[j] < 0 else 1 + self.depth(self.parent[j])

    def world(self, local):
        t, q, s = local
        m = np.zeros((len(t), 4, 4))
        m[:, :3, :3] = quat_mat(q) * s[:, None, :]
        m[:, :3, 3] = t
        m[:, 3, 3] = 1
        out = np.empty_like(m)
        for j in self.order:
            out[j] = m[j] if self.parent[j] < 0 else out[self.parent[j]] @ m[j]
        return out

    def pose(self, clip=None, part=0.0):
        """Skin matrices (joint, 4, 4) in Blender axes of a clip at `part` of its length; None = the rest pose."""
        if clip is None:
            return np.tile(np.eye(4), (len(self.ids), 1, 1))
        length, tracks = self.clips[clip]
        local = [a.copy() for a in self.rest]
        for j, path, times, values in tracks:
            x = part * length
            i = int(np.clip(np.searchsorted(times, x) - 1, 0, len(times) - 2)) if len(times) > 1 else 0
            if len(times) == 1:
                v = values[0]
            else:
                f = float(np.clip((x - times[i]) / max(times[i + 1] - times[i], 1e-9), 0, 1))
                a, b = values[i], values[i + 1]
                if path == 1 and a @ b < 0:
                    b = -b
                v = a * (1 - f) + b * f
            local[path][j] = unit(v) if path == 1 else v
        return AX4 @ self.world(local) @ self.ib @ AX4.T

    def look(self, i):
        """The visible triangles of look `i` with the plate carrier: P, F, J, W, kind of each triangle."""
        if i not in self.geo:
            lk = self.looks[i]
            names = list(lk['meshes']) + ([] if lk.get('own') else ['body', 'eyes', 'eyebrows', 'eyelashes']) + ['vest']
            P, F, J, W, K = [], [], [], [], []
            n = 0
            for name in names:
                for p in self.meshes[name]:
                    shown = (p['mask'] >> i) & 1 == 0
                    f = p['F'][shown[p['F']].all(1)]
                    P.append(p['P'])
                    J.append(p['J'])
                    W.append(p['W'])
                    F.append(f + n)
                    K += [kind_of(name)] * len(f)
                    n += len(p['P'])
            self.geo[i] = dict(P=np.concatenate(P), F=np.concatenate(F), J=np.concatenate(J), W=np.concatenate(W),
                               kind=np.array(K))
        return self.geo[i]


def skin_points(P, J, W, S):
    M = (W[:, :, None, None] * S[J]).sum(1)
    return np.einsum('nij,nj->ni', M[:, :3, :3], P) + M[:, :3, 3]


def bone_share(body, J, W, prefixes, side=None):
    """Sum of the weights of each vertex on the bones whose names start with `prefixes` (of one side)."""
    sel = np.array([n.startswith(tuple(prefixes)) and (side is None or n.endswith('_' + side)) for n in body.names])
    return (W * sel[J]).sum(1)


# ------------------------------------------------------------------------------------------------ the envelopes

def shifted(R, di, dj):
    """R moved by (di, dj) cells: the rows repeat their edge, the columns wrap (the angle)."""
    out = np.roll(R, dj, 1)
    if di > 0:
        out = np.concatenate([np.repeat(out[:1], di, 0), out[:-di]])
    elif di < 0:
        out = np.concatenate([out[-di:], np.repeat(out[-1:], -di, 0)])
    return out


def fill_empty(R):
    R = R.copy()
    for _ in range(600):
        bad = np.isnan(R)
        if not bad.any():
            break
        nb = np.stack([shifted(R, 1, 0), shifted(R, -1, 0), shifted(R, 0, 1), shifted(R, 0, -1)])
        n = (~np.isnan(nb)).sum(0)
        mean = np.nansum(nb, 0) / np.maximum(n, 1)
        R[bad & (n > 0)] = mean[bad & (n > 0)]
    return R


def blur(R, n=1):
    for _ in range(n):
        R = (shifted(R, 1, 0) + 2 * R + shifted(R, -1, 0)) / 4
        R = (shifted(R, 0, 1) + 2 * R + shifted(R, 0, -1)) / 4
    return R


def envelope(R):
    """A smooth surface that is nowhere inside the measured one."""
    R = fill_empty(R)
    R = np.max([shifted(R, i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)], 0)
    S = np.maximum(blur(R, 3), R)
    return np.maximum(blur(S, 1), R)


def hull_radius(r, ang):
    """Radius of the convex hull of the closed polar curve r(ang) round its pole, at the same angles."""
    pts = np.stack([r * np.sin(ang), -r * np.cos(ang)], 1)
    order = np.lexsort((pts[:, 1], pts[:, 0]))

    def half(idx):
        out = []
        for i in idx:
            while len(out) > 1:
                a, b = pts[out[-2]], pts[out[-1]]
                if (b[0] - a[0]) * (pts[i][1] - a[1]) - (b[1] - a[1]) * (pts[i][0] - a[0]) > 0:
                    break
                out.pop()
            out.append(i)
        return out[:-1]

    hull = pts[half(order) + half(order[::-1])]             # counter-clockwise
    a, b = hull, np.roll(hull, -1, 0)
    nrm = np.stack([b[:, 1] - a[:, 1], a[:, 0] - b[:, 0]], 1)      # outward
    d = np.stack([np.sin(ang), -np.cos(ang)], 1)
    den = d @ nrm.T
    t = np.where(den > 1e-9, (a * nrm).sum(1)[None] / np.where(den > 1e-9, den, 1), np.inf)
    return t.min(1)


def upper_hull(x, y):
    """The upper convex hull of y(x) at each x (x rising)."""
    out = []
    for i in range(len(x)):
        while len(out) > 1:
            a, b = out[-2], out[-1]
            if (x[b] - x[a]) * (y[i] - y[a]) - (y[b] - y[a]) * (x[i] - x[a]) < 0:
                break
            out.pop()
        out.append(i)
    return np.interp(x, x[out], y[out])


def smooth_over(R, rounds=3, spread=3):
    """A smoother surface over R: blurred, then lifted by what stood out of the blur near each place."""
    S = blur(R, rounds)
    D = np.maximum(R - S, 0)
    for _ in range(spread):
        D = np.max([shifted(D, i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)], 0)
    return np.maximum(S + blur(D, spread), R)


class Chart:
    """A grid of radii over (along, angle); the angle wraps."""

    def sample(self, G, a, ang):
        x = np.clip((np.asarray(a, float) - self.a0) / self.da, 0, G.shape[0] - 1.001)
        i = np.floor(x).astype(int)
        f = x - i
        n = G.shape[1]
        y = (np.asarray(ang, float) % (2 * np.pi)) / (2 * np.pi) * n
        j = np.floor(y).astype(int) % n
        g = y - np.floor(y)
        k = (j + 1) % n
        return G[i, j] * (1 - f) * (1 - g) + G[i + 1, j] * f * (1 - g) + G[i, k] * (1 - f) * g + G[i + 1, k] * f * g

    def point(self, a, ang, ease=0.0, G=None):
        c, d = self.ray(a, ang)
        return c + d * (self.sample(self.R if G is None else G, a, ang) + ease)[..., None]

    def measure(self, shape, clouds):
        R = np.full(shape, np.nan)
        for P in clouds:
            a, ang, r = self.inverse(P)
            i = np.round((a - self.a0) / self.da).astype(int)
            j = np.round(ang / (2 * np.pi) * shape[1]).astype(int) % shape[1]
            ok = (i >= 0) & (i < shape[0])
            np.fmax.at(R, (i[ok], j[ok]), r[ok])
        return R


def look_cloud(body, i, keep, spacing=0.005):
    """Sample points of the triangles of look `i` that `keep(share of the arm bones l, r, of the head)` selects."""
    g = body.look(i)
    sel = g['kind'] != 'hair'
    sh = [bone_share(body, g['J'], g['W'], LIMB, s)[g['F']].mean(1) for s in 'lr']
    sh.append(bone_share(body, g['J'], g['W'], ('head',))[g['F']].mean(1))
    F = g['F'][sel & keep(*sh)]
    return at_samples(g['P'], F, *tri_samples(g['P'], F, spacing)[:2])


class TorsoChart(Chart):
    """Round the spine: `a` is the height up to the armpits (zc), above it an arc over the shoulders (a sphere round
    the chest point); the angle is 0 at the front and grows to the left hand. R = the envelope of all looks without
    arms and head, `hull` = each level convex (a skirt round both legs), `drop(...)` = cloth that hangs."""

    def __init__(self, body):
        k = body.k
        self.zc = body.joint['upperarm_l'][2] - 0.09 * k
        self.rc = 0.19 * k
        self.a0, self.da = 0.06, 0.0125
        self.a = np.arange(self.a0, self.zc + self.rc * math.radians(86), self.da)
        self.ang = np.arange(120) * 2 * np.pi / 120
        b = body.meshes['body'][0]
        P = b['P'][bone_share(body, b['J'], b['W'], LIMB) < 0.5]
        self.az = np.arange(0.05, self.zc + 0.03, 0.02)
        ay = []
        for z in self.az:
            y = P[np.abs(P[:, 2] - z) < 0.015, 1]
            ay.append((y.min() + y.max()) / 2 if len(y) else ay[-1])
        self.ay = np.convolve(np.pad(ay, 3, mode='edge'), np.ones(7) / 7, 'valid')
        clouds = [look_cloud(body, i, lambda l, r, h: (l < 0.5) & (r < 0.5) & (h < 0.5)) for i in body.looks]
        self.raw = self.measure((len(self.a), len(self.ang)), clouds)
        self.R = envelope(self.raw)
        self.S = smooth_over(self.R)            # for cloth: it does not show each pouch below it
        self.hull = self.S.copy()
        for i in np.nonzero(self.a <= self.zc)[0]:
            self.hull[i] = hull_radius(self.S[i], self.ang)
        self.hull = np.maximum(blur(self.hull, 1), self.hull)

    def ray(self, a, ang):
        a, ang = np.broadcast_arrays(np.asarray(a, float), np.asarray(ang, float))
        phi = np.maximum(a - self.zc, 0) / self.rc
        z = np.minimum(a, self.zc)
        c = np.stack([np.zeros_like(z), np.interp(z, self.az, self.ay), z], -1)
        d = np.stack([np.sin(ang) * np.cos(phi), -np.cos(ang) * np.cos(phi), np.sin(phi)], -1)
        return c, d

    def inverse(self, P):
        z = np.minimum(P[:, 2], self.zc)
        v = P - np.stack([np.zeros_like(z), np.interp(z, self.az, self.ay), z], -1)
        r = np.linalg.norm(v, axis=1)
        phi = np.arcsin(np.clip(v[:, 2] / np.maximum(r, 1e-9), -1, 1))
        return z + self.rc * phi, np.arctan2(v[:, 0], -v[:, 1]) % (2 * np.pi), r

    def drop(self, top, G=None):
        """G below the height `top` as cloth that hangs from what stands out above it."""
        G = (self.hull if G is None else G).copy()
        rows = np.nonzero(self.a <= top)[0]
        for j in range(G.shape[1]):
            G[rows, j] = upper_hull(self.a[rows], G[rows, j])
        return G


class SleeveChart(Chart):
    """Round an arm: `a` is the way from the shoulder joint along the upper arm and the forearm, the angle is 0 on
    the upper outer side."""

    def __init__(self, body, side):
        self.side = side
        self.S, self.E, self.W = (body.joint[f'{n}_{side}'] for n in ('upperarm', 'lowerarm', 'hand'))
        self.L1, self.L2 = np.linalg.norm(self.E - self.S), np.linalg.norm(self.W - self.E)
        self.t1, self.t2 = unit(self.E - self.S), unit(self.W - self.E)
        self.a0, self.da = -0.06, 0.01
        self.a = np.arange(self.a0, self.L1 + self.L2 + 0.04, self.da)
        self.ang = np.arange(48) * 2 * np.pi / 48
        k = body.k
        clouds = []
        for i in body.looks:
            clouds.append(look_cloud(body, i, (lambda l, r, h: l >= 0.5) if side == 'l' else (lambda l, r, h: r >= 0.5)))
            P = look_cloud(body, i, lambda l, r, h: (l < 0.5) & (r < 0.5) & (h < 0.5), 0.008)
            P = P[np.linalg.norm(P - self.S, axis=1) < 0.2]          # the shoulder cap that moves with the chest
            a, ang, r = self.inverse(P)
            clouds.append(P[(a > -0.03) & (a < 0.05) & (r < 0.13 * k) & (np.cos(ang) > -0.15)])
        self.raw = self.measure((len(self.a), len(self.ang)), clouds)
        self.R = envelope(self.raw)

    def frame(self, a):
        a = np.asarray(a, float)
        c = np.where((a <= self.L1)[..., None], self.S + a[..., None] * self.t1,
                     self.E + (a - self.L1)[..., None] * self.t2)
        w = smoothstep(self.L1 - 0.06, self.L1 + 0.06, a)[..., None]
        t = unit(self.t1 * (1 - w) + self.t2 * w)
        e1 = unit(np.array([0, 0, 1.0]) - t[..., 2:3] * t)
        return c, t, e1, np.cross(t, e1)

    def ray(self, a, ang):
        a, ang = np.broadcast_arrays(np.asarray(a, float), np.asarray(ang, float))
        c, _, e1, e2 = self.frame(a)
        return c, np.cos(ang)[..., None] * e1 + np.sin(ang)[..., None] * e2

    def inverse(self, P):
        a = (P - self.S) @ self.t1
        a = np.where(a > self.L1, self.L1 + (P - self.E) @ self.t2, a)
        for _ in range(8):
            c, t, e1, e2 = self.frame(a)
            a = a + np.clip(((P - c) * t).sum(1), -0.05, 0.05)
        c, t, e1, e2 = self.frame(a)
        v = P - c
        return a, np.arctan2((v * e2).sum(1), (v * e1).sum(1)) % (2 * np.pi), np.linalg.norm(v, axis=1)


# ------------------------------------------------------------------------------------------------ pictures

def png_bytes(img):
    """img (h, w, 3 or 4) of 0..1 floats or uint8 -> PNG."""
    a = np.asarray(img)
    if a.dtype != np.uint8:
        a = (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
    h, w, c = a.shape
    raw = np.concatenate([np.zeros((h, 1), np.uint8), a.reshape(h, w * c)], 1).tobytes()

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))

    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2 if c == 3 else 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


LIGHTS = ((unit(np.array([-0.45, -0.6, 0.66])), 0.8), (unit(np.array([0.75, -0.35, 0.15])), 0.22))
COLOURS = dict(skin=(0.62, 0.42, 0.33), suit=(0.25, 0.29, 0.36), shoes=(0.05, 0.045, 0.04), hair=(0.09, 0.06, 0.04),
               eyes=(0.8, 0.8, 0.8), vest=(0.09, 0.08, 0.13))
SUITS = ((0.25, 0.29, 0.36), (0.42, 0.40, 0.36), (0.18, 0.25, 0.38), (0.40, 0.30, 0.22), (0.20, 0.27, 0.22),
         (0.36, 0.22, 0.24))


class Canvas:
    """A software z-buffer: orthographic, the camera looks along +y, x to the right, z up. Linear colours."""

    def __init__(self, width, height, px, back=(0.55, 0.57, 0.6)):
        self.px = px * 2                    # 2 x 2 samples a pixel
        self.w, self.h = int(width * self.px), int(height * self.px)
        self.z = np.full(self.w * self.h, np.inf, np.float32)
        self.rgb = np.tile(np.array(back, np.float32) ** 2.2, (self.w * self.h, 1))

    def draw(self, P, F, colour=None, uv=None, tex=None, occ=None):
        """colour: (3,) or one for each triangle; or uv + tex (sRGB floats) with the occlusion map occ."""
        N = vertex_normals(P, F)
        sx, sy = P[:, 0] * self.px, self.h - P[:, 2] * self.px
        S = np.stack([sx, sy], 1)
        a, b, c = S[F[:, 0]], S[F[:, 1]], S[F[:, 2]]
        size = np.maximum(np.maximum(np.abs(b - a).max(1), np.abs(c - b).max(1)), np.abs(a - c).max(1))
        n = np.clip(np.ceil(size * 1.3), 1, 200).astype(int)
        for k in np.unique(n):
            for idx in np.array_split(np.nonzero(n == k)[0], max(1, (n == k).sum() * (k + 1) * (k + 2) // 6000000)):
                L = lattice(k).astype(np.float32)
                f = F[idx]
                pix = np.einsum('lk,nkj->nlj', L, S[f]).reshape(-1, 2)
                ix, iy = np.floor(pix[:, 0]).astype(int), np.floor(pix[:, 1]).astype(int)
                ok = (ix >= 0) & (ix < self.w) & (iy >= 0) & (iy < self.h)
                dep = np.einsum('lk,nk->nl', L, P[f][:, :, 1]).reshape(-1).astype(np.float32)
                cell = iy * self.w + ix
                ok &= dep < self.z[np.clip(cell, 0, len(self.z) - 1)]
                if not ok.any():
                    continue
                sel = np.nonzero(ok)[0]
                order = sel[np.lexsort((dep[sel], cell[sel]))]
                first = order[np.unique(cell[order], return_index=True)[1]]
                nrm = unit(np.einsum('lk,nkj->nlj', L, N[f]).reshape(-1, 3)[first])
                nrm[nrm[:, 1] > 0] *= -1
                light = 0.3 + 0.12 * nrm[:, 2]
                for d, power in LIGHTS:
                    light = light + power * np.maximum(nrm @ d, 0)
                if tex is not None:
                    t = np.einsum('lk,nkj->nlj', L, uv[f]).reshape(-1, 2)[first]
                    tx = np.clip((t[:, 0] * tex.shape[1]).astype(int), 0, tex.shape[1] - 1)
                    ty = np.clip(((1 - t[:, 1]) * tex.shape[0]).astype(int), 0, tex.shape[0] - 1)
                    base = tex[ty, tx, :3] ** 2.2 * (1 if occ is None else occ[ty, tx, None])
                else:
                    col = np.asarray(colour, np.float32)
                    base = col[None] if col.ndim == 1 else np.repeat(col[idx], len(L), 0)[first]
                self.z[cell[first]] = dep[first]
                self.rgb[cell[first]] = base * light[:, None]

    def image(self):
        img = self.rgb.reshape(self.h, self.w, 3)[:self.h // 2 * 2, :self.w // 2 * 2]
        img = img.reshape(self.h // 2, 2, self.w // 2, 2, 3).mean((1, 3))
        return np.clip(img, 0, 1) ** (1 / 2.2)


# ------------------------------------------------------------------------------------------------ the cloth builder

TORSO, ARM_L, ARM_R, LOOSE, HIPS = 0, 1, 2, 4, 5       # where a vertex takes its skin weights from


def boundary_edges(P, F):
    """The edges with one triangle: rows (a, b, c) = the edge a -> b of its triangle and the third vertex."""
    w = weld(P)
    e = np.concatenate([F[:, [0, 1, 2]], F[:, [1, 2, 0]], F[:, [2, 0, 1]]])
    n = int(w.max()) + 1
    key = w[e[:, 0]] * n + w[e[:, 1]]
    back = w[e[:, 1]] * n + w[e[:, 0]]
    return e[~np.isin(key, back)], w


def boundary_loops(P, F):
    """The boundary as closed chains of vertices (one of each welded place)."""
    e, w = boundary_edges(P, F)
    nxt = {int(w[a]): int(w[b]) for a, b, _ in e}
    loops = []
    while nxt:
        a = next(iter(nxt))
        loop = []
        while a in nxt:
            loop.append(a)
            a = nxt.pop(a)
        loops.append(np.array(loop))
    return loops


class Cloth:
    """The vertices and triangles of a garment while it is made."""

    def __init__(self):
        self.P, self.UV, self.F, self.src, self.grp, self.lean = [], [], [], [], [], []
        self.n = 0
        self.anchors = []

    def add(self, P, UV, src=TORSO, grp=-1):
        P = np.asarray(P, float).reshape(-1, 3)
        base = self.n
        self.P.append(P)
        self.UV.append(np.broadcast_to(np.asarray(UV, float), (len(P), 2)).copy())
        self.src.append(np.full(len(P), src))
        self.grp.append(np.full(len(P), grp))
        self.lean.append(np.zeros(len(P)))          # a skirt vertex follows the leg at x + lean
        self.n += len(P)
        return base + np.arange(len(P))

    def tris(self, F, out=None):
        """Triangles; with `out` (a direction, or one for each triangle) their normals turn to it."""
        F = np.asarray(F, int).reshape(-1, 3)
        if out is not None and len(F):
            P = np.concatenate(self.P)
            flip = (np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]) * out).sum(1) < 0
            F = np.where(flip[:, None], F[:, ::-1], F)
        self.F.append(F)
        return F

    def grid(self, P, UV, out, src=TORSO, keep=None, grp=-1):
        """Quads between the neighbours of a (rows, columns) block; `out` (rows, columns, 3) is the outer side."""
        r, c = P.shape[:2]
        ids = self.add(P, np.asarray(UV).reshape(-1, 2), src, grp).reshape(r, c)
        a, b, d, e = ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1]
        ok = np.ones(a.shape, bool) if keep is None else keep[:-1, :-1] & keep[:-1, 1:] & keep[1:, 1:] & keep[1:, :-1]
        o = (out[:-1, :-1] + out[1:, 1:])[ok]
        a, b, d, e = a[ok], b[ok], d[ok], e[ok]
        flat = np.concatenate(self.P)
        short = np.linalg.norm(flat[a] - flat[d], axis=1) <= np.linalg.norm(flat[b] - flat[e], axis=1)
        t1 = np.where(short[:, None], np.stack([a, b, d], 1), np.stack([a, b, e], 1))
        t2 = np.where(short[:, None], np.stack([a, d, e], 1), np.stack([b, d, e], 1))
        self.tris(np.concatenate([t1, t2]), np.concatenate([o, o]))
        return ids

    def strip(self, rows, uv_rows, out, src=TORSO, grp=-1):
        """A ribbon: rows (n, 2, 3) of its two edges."""
        rows = np.asarray(rows, float)
        return self.grid(rows, uv_rows, np.broadcast_to(np.asarray(out, float), rows.shape), src, grp=grp)

    def box(self, centre, axes, half, uv, grp, src=HIPS, open_top=False):
        """A box: axes (3, 3) rows = its directions, half (3,) sizes; uv (u0, v0, u1, v1) for each face."""
        axes = np.asarray(axes, float)
        faces = [(0, 1, 2, 1), (0, 1, 2, -1), (1, 2, 0, 1), (1, 2, 0, -1), (2, 0, 1, 1), (2, 0, 1, -1)]
        for a, b, n, s in faces:
            if open_top and n == 2 and s == 1:
                continue
            q = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], float)
            pts = centre + s * half[n] * axes[n] + q[:, :1] * half[a] * axes[a] + q[:, 1:] * half[b] * axes[b]
            u0, v0, u1, v1 = uv
            ids = self.add(pts, np.array([[u0, v0], [u1, v0], [u1, v1], [u0, v1]]), src, grp)
            self.tris([[ids[0], ids[1], ids[2]], [ids[0], ids[2], ids[3]]], s * axes[n])

    def tube(self, path, radius, sides, uv, src=TORSO, grp=-1, closed=False, up=None, flat=1.0, caps=False):
        """A tube along `path` (n, 3); uv (u0, v0, u1, v1): u along, v round. `flat` squeezes it along `up`."""
        path = np.asarray(path, float)
        n = len(path)
        t = unit(np.roll(path, -1, 0) - np.roll(path, 1, 0)) if closed else unit(np.gradient(path, axis=0))
        up = np.broadcast_to(np.array([0, 0, 1.0]) if up is None else np.asarray(up, float), path.shape)
        e1 = unit(up - (up * t).sum(1, keepdims=True) * t)
        e2 = np.cross(t, e1)
        ang = np.arange(sides + 1) * 2 * np.pi / sides + np.pi / sides
        ring = (np.cos(ang)[None, :, None] * e1[:, None] * flat + np.sin(ang)[None, :, None] * e2[:, None])
        rad = np.broadcast_to(np.asarray(radius, float), (n,))[:, None, None]
        P = path[:, None] + ring * rad
        if closed:
            P, ring = np.concatenate([P, P[:1]]), np.concatenate([ring, ring[:1]])
        u0, v0, u1, v1 = uv
        U = np.linspace(u0, u1, len(P))[:, None] + np.zeros(sides + 1)
        V = np.linspace(v0, v1, sides + 1)[None] + np.zeros((len(P), 1))
        ids = self.grid(P, np.stack([U, V], -1), ring, src, grp=grp)
        if caps:
            for row, sgn in ((0, -1), (-1, 1)):
                c = self.add(path[row], [(u0 + u1) / 2, (v0 + v1) / 2], src, grp)[0]
                r = ids[row, :-1]
                self.tris(np.stack([np.full(sides, c), r, np.roll(r, -1)], 1), sgn * t[row])
        return ids

    def arrays(self):
        return (np.concatenate(self.P), np.concatenate(self.UV), np.concatenate(self.F),
                np.concatenate(self.src), np.concatenate(self.grp))

    def rim(self, depth=0.007, width=0.009, where=None):
        """Turns the open edges in: a second row of vertices `depth` under the surface and `width` inside."""
        P, UV, F, src, grp = self.arrays()
        e, w = boundary_edges(P, F)
        if where is not None:
            e = e[where((P[e[:, 0]] + P[e[:, 1]]) / 2)]
        if not len(e):
            return
        N = vertex_normals(P, F)
        inw = np.zeros_like(P)
        d = unit(P[e[:, 1]] - P[e[:, 0]])
        v = P[e[:, 2]] - P[e[:, 0]]
        side = unit(v - (v * d).sum(1, keepdims=True) * d)
        for k in (0, 1):
            np.add.at(inw, w[e[:, k]], side)
        used = np.unique(w[e[:, :2]])
        new = np.full(len(P), -1)
        new[used] = self.add(P[used] + unit(inw[used]) * width - N[used] * depth, UV[used], 0)
        self.src[-1][:] = src[used]
        self.grp[-1][:] = grp[used]
        self.lean[-1][:] = np.concatenate(self.lean[:-1])[used]
        a, b = e[:, 0], e[:, 1]
        a2, b2 = new[w[a]], new[w[b]]
        out = -np.concatenate([side, side]) - np.concatenate([N[a], N[a]]) * 0.5
        self.tris(np.concatenate([np.stack([a, b, b2], 1), np.stack([a, b2, a2], 1)]), out)

    def finish(self):
        """Drops the unused vertices: P, UV, F, src, grp, anchors."""
        P, UV, F, src, grp = self.arrays()
        area = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1)
        F = F[area > 1e-10]
        used = np.unique(F)
        new = np.full(len(P), -1)
        new[used] = np.arange(len(used))
        return dict(P=P[used], UV=UV[used], F=new[F], src=src[used], grp=grp[used], anchors=np.array(self.anchors),
                    lean=np.concatenate(self.lean)[used])


def shell(cl, chart, rows, cols, edge, G, ease, uv, cuts=(), src=TORSO, closed=False, low=None):
    """A sheet on a chart: `rows` along it, `cols` vertices from edge(a) to 2 pi - edge(a); `cuts` are the holes
    (points -> inside), the vertices beside a hole move to its border. `low` (cols,) shifts the first row."""
    A = np.repeat(np.asarray(rows, float)[:, None], cols, 1)
    if low is not None:
        A[0] += low
    e = np.broadcast_to(np.asarray(edge(A), float), A.shape)
    TH = e + (2 * np.pi - 2 * e) * np.linspace(0, 1, cols)[None]

    def place(a, th):
        return chart.point(a, th, ease(a, th), G)

    def holes(p):
        out = np.zeros(p.shape[:-1], bool)
        for cut in cuts:
            out |= cut(p)
        return out

    P = place(A, TH)
    gone = holes(P)
    if gone.any():
        r, c = A.shape
        I, J = np.nonzero(~gone)
        va, vb, ta, tb = [], [], [], []
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                i2, j2 = I + di, J + dj
                ok = (i2 >= 0) & (i2 < r) & (j2 >= 0) & (j2 < c) & ((di != 0) | (dj != 0))
                if closed:
                    ok &= ~(((J == 0) | (J == c - 1)) & (dj != 0))
                ok[ok] = gone[i2[ok], j2[ok]]
                va.append(I[ok] * c + J[ok])
                vb.append(i2[ok] * c + j2[ok])
        va, vb = np.concatenate(va), np.concatenate(vb)
        a0, t0, a1, t1 = A.ravel()[va], TH.ravel()[va], A.ravel()[vb], TH.ravel()[vb]
        lo, hi = np.zeros(len(va)), np.ones(len(va))
        for _ in range(14):
            mid = (lo + hi) / 2
            ins = holes(place(a0 + (a1 - a0) * mid, t0 + (t1 - t0) * mid))
            lo, hi = np.where(ins, lo, mid), np.where(ins, mid, hi)
        da, dt, cnt = np.zeros(r * c), np.zeros(r * c), np.zeros(r * c)
        np.add.at(da, va, (a1 - a0) * lo)
        np.add.at(dt, va, (t1 - t0) * lo)
        np.add.at(cnt, va, 1)
        A = A + (da / np.maximum(cnt, 1)).reshape(r, c) * 0.97
        TH = TH + (dt / np.maximum(cnt, 1)).reshape(r, c) * 0.97
        P = place(A, TH)
    ids = cl.grid(P, np.stack(uv(A, TH), -1), chart.ray(A, TH)[1], src, keep=~gone)
    return dict(ids=ids, A=A, TH=TH, keep=~gone, P=P)


def slit(cl, sh, below, gap=0.004):
    """Cuts the sheet `sh` (the last part of the cloth) along its middle column below the height `below`."""
    ids, A = sh['ids'], sh['A']
    jc = ids.shape[1] // 2
    rows = np.nonzero(A[:, jc] < below)[0]
    old = ids[rows, jc]
    base = ids.min()
    P = cl.P[-1]
    new = cl.add(P[old - base] - [gap, 0, 0], cl.UV[-1][old - base], cl.src[-1][0])
    P[old - base] += [gap, 0, 0]
    F = cl.F[-1]
    other = np.isin(F, ids[:, jc + 1:]).any(1)
    swap = np.arange(cl.n)
    swap[old] = new
    F[other] = swap[F[other]]
    return new


def hole_loop(cl, ids, near):
    """The boundary loop of the part `ids` of the cloth that is nearest to the point `near`: vertex numbers."""
    P = np.concatenate(cl.P)
    F = np.concatenate(cl.F)
    F = F[np.isin(F, ids).all(1)]
    loops = boundary_loops(P, F)
    return min(loops, key=lambda lp: np.linalg.norm(P[lp].mean(0) - near))


def bridge(cl, loop, sleeve, ring, ring_ang, uv, src):
    """Joins a hole of the body part (its vertices get copies in the sleeve island) to the first ring of a sleeve.
    ring_ang: the angles of the ring vertices, rising from the seam over one turn."""
    P = np.concatenate(cl.P)
    a, ang, _ = sleeve.inverse(P[loop])
    off = (ang - ring_ang[0]) % (2 * np.pi)
    order = np.argsort(off)
    loop, a, off = loop[order], a[order], off[order]
    off = np.append(off, 2 * np.pi)                 # back at the first vertex
    a = np.append(a, a[0])
    pts = P[np.append(loop, loop[0])]
    new = cl.add(pts, np.stack(uv(a, np.clip(off, 0, 2 * np.pi) + ring_ang[0]), -1), src)
    boff = ring_ang - ring_ang[0]
    i = j = 0
    tris = []
    while i < len(new) - 1 or j < len(ring) - 1:
        if j == len(ring) - 1 or (i < len(new) - 1 and off[i + 1] <= boff[j + 1]):
            tris.append((new[i], new[i + 1], ring[j]))
            i += 1
        else:
            tris.append((new[i], ring[j + 1], ring[j]))
            j += 1
    tris = np.array(tris)
    flat = np.concatenate(cl.P)
    mid = flat[tris].mean(1)
    c = sleeve.frame(sleeve.inverse(mid)[0])[0]
    cl.tris(tris, mid - c)


def hit(chart, O, D, ease, G=None, far=0.7):
    """The points where rays from O along D (inside -> outside) leave the chart surface with `ease`."""
    O, D = np.broadcast_arrays(np.asarray(O, float), np.asarray(D, float))
    lo, hi = np.zeros(len(O)), np.full(len(O), far)
    G = chart.R if G is None else G
    for _ in range(28):
        mid = (lo + hi) / 2
        a, ang, r = chart.inverse(O + D * mid[:, None])
        out = r > chart.sample(G, a, ang) + ease
        lo, hi = np.where(out, lo, mid), np.where(out, mid, hi)
    return O + D * hi[:, None]


# ------------------------------------------------------------------------------------------------ skin weights

class Skinner:
    """The weights of the body skin at the nearest point of its surface."""

    def __init__(self, body):
        b = body.meshes['body'][0]
        P, F, J, W = b['P'], b['F'], b['J'], b['W']
        self.W = np.zeros((len(P), len(body.names)))
        np.add.at(self.W, (np.arange(len(P))[:, None], J), W)
        arm = bone_share(body, J, W, LIMB)[F].mean(1)
        self.surf = dict(torso=Surface(P, F[arm < 0.5]), all=Surface(P, F))
        for s in 'lr':
            leg = bone_share(body, J, W, ('thigh', 'calf', 'foot', 'ball'), s)[F].mean(1)
            self.surf[s] = Surface(P, F[leg >= 0.5])

    def at(self, key, Q):
        s = self.surf[key]
        tri, bary, _, _ = s.nearest(Q)
        return np.einsum('nk,nkj->nj', bary, self.W[s.F[tri]])


def skin_weights(body, sk, g, rounds=4, skirt_rounds=6):
    """Joints (n, 4) and weights (n, 4) of a garment: transfer from the body surface, smoothed over the cloth."""
    P, F, src, grp = g['P'], g['F'], g['src'], g['grp']
    k = body.k
    names = body.names
    W = np.zeros((len(P), len(names)))
    soft = (src != LOOSE) & (grp < 0)
    t = soft & np.isin(src, (TORSO, HIPS))
    W[t] = sk.at('torso', P[t])
    # below the crotch a skirt follows the leg in front of which it hangs, in the middle both
    zc = body.joint['thigh_l'][2] - 0.135 * k
    f = smoothstep(zc + 0.10 * k, zc - 0.03 * k, P[:, 2]) * (soft & (src == TORSO))
    idx = np.nonzero(f > 0)[0]
    if len(idx):
        s = smoothstep(-0.06, 0.06, P[idx, 0] + g['lean'][idx])[:, None]
        leg = s * sk.at('l', P[idx]) + (1 - s) * sk.at('r', P[idx])
        W[idx] = W[idx] * (1 - f[idx, None]) + leg * f[idx, None]
    arms = soft & np.isin(src, (ARM_L, ARM_R))
    W[arms] = sk.at('all', P[arms])
    for gi in np.unique(grp[grp >= 0]):
        W[grp == gi] = sk.at('torso', g['anchors'][gi][None])

    def bones(*prefix):
        return np.array([n.startswith(prefix) for n in names])

    W[:, bones('head', 'neck', 'hand', 'index', 'middle', 'pinky', 'ring', 'thumb', 'foot', 'ball')] = 0
    body_part = np.isin(src, (TORSO, HIPS))
    W[np.ix_(body_part, bones('lowerarm'))] = 0
    W[np.ix_(src == HIPS, bones('thigh', 'calf'))] = 0
    empty = W.sum(1) < 1e-6
    W[empty, names.index('pelvis')] = P[empty, 2] < body.joint['spine_02'][2]
    W[empty, names.index('spine_03')] = P[empty, 2] >= body.joint['spine_02'][2]
    W /= W.sum(1, keepdims=True)

    w = weld(P)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    e = np.unique(np.sort(w[e], 1), axis=0)
    e = e[soft[e].all(1) & (e[:, 0] != e[:, 1])]
    low = P[:, 2] < body.joint['thigh_l'][2]
    for it in range(rounds + skirt_rounds):
        s = np.zeros_like(W)
        n = np.zeros(len(P))
        for a, b in ((0, 1), (1, 0)):
            np.add.at(s, e[:, a], W[e[:, b]])
            np.add.at(n, e[:, a], 1)
        move = (n > 0) & (low if it >= rounds else True)
        W[move] = 0.5 * W[move] + 0.5 * s[move] / n[move, None]
        W = W[w]
    loose = np.nonzero(src == LOOSE)[0]
    if len(loose):
        base = np.nonzero(soft)[0]
        d = ((P[loose][:, None] - P[base][None]) ** 2).sum(-1)
        W[loose] = W[base[d.argmin(1)]]
    sums = np.zeros_like(W)
    cnt = np.zeros(len(P))
    np.add.at(sums, w, W)
    np.add.at(cnt, w, 1)
    W = (sums / np.maximum(cnt, 1)[:, None])[w]
    J4 = np.argsort(-W, 1)[:, :4]
    W4 = np.take_along_axis(W, J4, 1)
    W4 /= W4.sum(1, keepdims=True)
    J4[W4 == 0] = 0
    return J4, W4


# ------------------------------------------------------------------------------------------------ checks

def solid_surface(body, i, S=None):
    """Look `i` with the plate carrier, without hair and eyes, in the pose S."""
    g = body.look(i)
    if 'solid' not in g:
        # Without the faces of clothes that look at the body (linings, the inside of a hem or of a boot): beside
        # them a point outside the cloth is behind its nearest face.
        P, F = g['P'], g['F']
        c, n = P[F].mean(1), face_normals(P, F)
        bone = g['J'][F[:, 0], np.argmax(g['W'][F[:, 0]], 1)]
        a = np.array([body.joint[x] for x in body.names])
        b = np.array([body.joint[body.after(x)] for x in body.names])
        ab = (b - a)[bone]
        t = np.clip(((c - a[bone]) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-9), 0, 1)
        inner = ((n * unit(c - a[bone] - ab * t[:, None])).sum(1) < -0.3) & np.isin(g['kind'], ('suit', 'shoes'))
        g['solid'] = F[~np.isin(g['kind'], ('hair', 'eyes')) & ~inner]
        g['weld'] = weld(g['P'], 1e-4)
        g['samples'] = None if bpy else tri_samples(g['P'], g['solid'], 0.008)
        g['coarse'] = tri_samples(g['P'], g['solid'], 0.02)
    P = g['P'] if S is None else skin_points(g['P'], g['J'], g['W'], S)
    return Surface(P, g['solid'], g['weld'], g['samples'], g['coarse'])


def depth_in(surf, Q):
    """How deep each point is in the surface: its distance to it when it is inside, else 0."""
    ins, dist, _, _ = surf.inside(Q)
    return np.where(ins, dist, 0)


def settle(body, rest, g, clear):
    """Moves the vertices of a garment out of all looks in the rest pose, `clear` over them. Rigid things move whole."""
    P, grp = g['P'], g['grp']
    moved = 0
    for _ in range(6):
        again = False
        for surf in rest:
            ins, dist, nrm, s = surf.inside(P)
            need = (s < clear) & (dist < 0.08) & (ins | (s >= 0))
            if not need.any():
                continue
            again = True
            push = np.where(need[:, None], nrm * (clear - s)[:, None], 0)
            for gi in np.unique(grp[need & (grp >= 0)]):
                m = grp == gi
                push[m] = push[m][np.argmax(np.linalg.norm(push[m], axis=1))]
            P += push
            moved = max(moved, float(np.linalg.norm(push, axis=1).max()))
        if not again:
            break
    return moved


def check(body, rest, garments, log_to, frames=FRAMES):
    """share[job][pose] = the largest part of the vertices deeper than DEEP in a look; worst depth; rest: any depth."""
    poses = [('rest', None, 0.0)] + [(f'{c}{f}', c, f / frames) for c in CLIPS for f in range(frames)]
    res = {job: {} for job in garments}
    for i in body.looks:
        for name, clip, part in poses:
            S = body.pose(clip, part)
            surf = rest[list(body.looks).index(i)] if clip is None else solid_surface(body, i, S)
            for job, g in garments.items():
                Q = g['P'] if clip is None else skin_points(g['P'], g['J'], g['W'], S)
                d = depth_in(surf, Q)
                key = name if clip is None else clip
                share = float((d > (1e-4 if clip is None else DEEP)).mean())
                old = res[job].get(key, (0, 0, i, name))
                if share > old[0] or (share == old[0] and d.max() > old[1]):
                    res[job][key] = (share, float(d.max()), i, name)
                else:
                    res[job][key] = (old[0], max(old[1], float(d.max())), old[2], old[3])
    bad = []
    for job, r in res.items():
        for key, (share, deep, i, name) in r.items():
            limit = 0 if key == 'rest' else SHARE
            flag = '' if share <= limit else '   <-- FAILS'
            log_to(f'  check {body.sex}_{job:12s} {key:10s} {share * 100:5.2f} % of the vertices deeper than '
                   f'{0 if key == "rest" else DEEP * 1000:.0f} mm (look {i}, {name}), deepest {deep * 1000:5.1f} mm{flag}')
            if flag:
                bad.append(f'{body.sex}_{job} {key}')
    return bad


# ------------------------------------------------------------------------------------------------ export

def tangents(P, N, UV, F):
    """Tangent (xyz, w) of each vertex from the texture coordinates (v up)."""
    p, t = P[F], UV[F]
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    d1, d2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    den = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    den = np.where(np.abs(den) < 1e-12, 1e-12, den)
    tf = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / den[:, None]
    bf = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / den[:, None]
    T, B = np.zeros_like(P), np.zeros_like(P)
    for k in range(3):
        np.add.at(T, F[:, k], tf)
        np.add.at(B, F[:, k], bf)
    T = T - N * (T * N).sum(1, keepdims=True)
    bad = np.linalg.norm(T, axis=1) < 1e-9
    T[bad] = np.cross(N[bad], [0, 0, 1.0]) + 1e-6
    T = unit(T)
    w = np.where((np.cross(N, T) * B).sum(1) < 0, -1.0, 1.0)
    return np.concatenate([T, w[:, None]], 1)


class GlbWriter:
    def __init__(self):
        self.doc = dict(asset=dict(version='2.0', generator='build_job_outfits.py'), scene=0, scenes=[dict(nodes=[])],
                        nodes=[], meshes=[], skins=[], materials=[], textures=[], images=[],
                        samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=10497)],
                        accessors=[], bufferViews=[], buffers=[])
        self.blob = bytearray()

    def view(self, data, target=None):
        self.blob += b'\0' * (-len(self.blob) % 4)
        v = dict(buffer=0, byteOffset=len(self.blob), byteLength=len(data))
        if target:
            v['target'] = target
        self.blob += data
        self.doc['bufferViews'].append(v)
        return len(self.doc['bufferViews']) - 1

    def accessor(self, a, kind, ctype, target=None, bounds=False):
        a = np.ascontiguousarray(a, {5126: '<f4', 5123: '<u2', 5121: 'u1', 5125: '<u4'}[ctype])
        acc = dict(bufferView=self.view(a.tobytes(), target), componentType=ctype, count=len(a), type=kind)
        if bounds:
            acc['min'], acc['max'] = a.min(0).tolist(), a.max(0).tolist()
        self.doc['accessors'].append(acc)
        return len(self.doc['accessors']) - 1

    def texture(self, name, data):
        self.doc['images'].append(dict(name=name, mimeType='image/png', bufferView=self.view(data)))
        self.doc['textures'].append(dict(sampler=0, source=len(self.doc['images']) - 1, name=name))
        return dict(index=len(self.doc['textures']) - 1)

    def armature(self, body):
        """The bones of a chars file as they are there: names, order, rest pose, inverse bind matrices."""
        nodes = self.doc['nodes']
        base = len(nodes)
        for j, nid in enumerate(body.ids):
            src = body.doc['nodes'][nid]
            node = {k: src[k] for k in ('name', 'translation', 'rotation', 'scale') if k in src}
            kids = [base + c for c, p in enumerate(body.parent) if p == j]
            if kids:
                node['children'] = kids
            nodes.append(node)
        raw = accessor(body.doc, body.blob, body.doc['skins'][0]['inverseBindMatrices'])
        self.doc['skins'].append(dict(name=body.sex, joints=[base + j for j in range(len(body.ids))],
                                      inverseBindMatrices=self.accessor(raw, 'MAT4', 5126)))
        nodes.append(dict(name=body.sex, children=[base + j for j, p in enumerate(body.parent) if p < 0]))
        self.doc['scenes'][0]['nodes'].append(len(nodes) - 1)
        return len(nodes) - 1, len(self.doc['skins']) - 1

    def garment(self, holder, skin, name, g, tex):
        orm = self.texture(f'{name}_orm', tex['orm'])
        self.doc['materials'].append(dict(
            name=f'job_{name}', doubleSided=True, normalTexture=self.texture(f'{name}_normal', tex['normal']),
            occlusionTexture=orm, pbrMetallicRoughness=dict(baseColorTexture=self.texture(f'{name}_color', tex['color']),
                                                            metallicRoughnessTexture=orm, metallicFactor=1,
                                                            roughnessFactor=1)))
        uv = g['UV'] * [1, -1] + [0, 1]
        T = np.concatenate([g['T'][:, :3] @ AX, g['T'][:, 3:]], 1)
        attr = dict(POSITION=self.accessor(g['P'] @ AX, 'VEC3', 5126, 34962, True),
                    NORMAL=self.accessor(g['N'] @ AX, 'VEC3', 5126, 34962), TANGENT=self.accessor(T, 'VEC4', 5126, 34962),
                    TEXCOORD_0=self.accessor(uv, 'VEC2', 5126, 34962), JOINTS_0=self.accessor(g['J'], 'VEC4', 5121, 34962),
                    WEIGHTS_0=self.accessor(g['W'], 'VEC4', 5126, 34962))
        prim = dict(attributes=attr, indices=self.accessor(g['F'].reshape(-1, 1), 'SCALAR', 5123, 34963),
                    material=len(self.doc['materials']) - 1)
        self.doc['meshes'].append(dict(name=name, primitives=[prim]))
        self.doc['nodes'].append(dict(name=name, mesh=len(self.doc['meshes']) - 1, skin=skin))
        self.doc['nodes'][holder]['children'].append(len(self.doc['nodes']) - 1)

    def write(self, path):
        self.blob += b'\0' * (-len(self.blob) % 4)
        self.doc['buffers'] = [dict(byteLength=len(self.blob))]
        js = json.dumps(self.doc, separators=(',', ':')).encode()
        js += b' ' * (-len(js) % 4)
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(self.blob))
                         + struct.pack('<II', len(js), 0x4E4F534A) + js
                         + struct.pack('<II', len(self.blob), 0x004E4942) + bytes(self.blob))


def verify(path, bodies, garments):
    """Reads the file back: the bones of each armature are those of its chars file, each mesh is skinned and whole."""
    doc, blob = read_glb(path)
    nodes = doc['nodes']
    for sex, body in bodies.items():
        holder = next(n for n in nodes if n['name'] == sex and 'children' in n and 'mesh' not in n)
        skin = next(s for s in doc['skins'] if s['name'] == sex)
        assert [nodes[j]['name'] for j in skin['joints']] == body.names, 'the joint order changed'
        for j, nid in zip(skin['joints'], body.ids):
            for key in ('translation', 'rotation', 'scale'):
                assert nodes[j].get(key) == body.doc['nodes'][nid].get(key), f'rest pose of {nodes[j]["name"]}'
        ib = accessor(doc, blob, skin['inverseBindMatrices'])
        assert np.array_equal(ib, accessor(body.doc, body.blob, body.doc['skins'][0]['inverseBindMatrices']))
        for job in garments[sex]:
            node = next(n for n in nodes if n['name'] == f'{sex}_{job}')
            assert nodes.index(node) in holder['children'] and doc['skins'][node['skin']] is skin
            prim, = doc['meshes'][node['mesh']]['primitives']
            W = accessor(doc, blob, prim['attributes']['WEIGHTS_0'])
            J = accessor(doc, blob, prim['attributes']['JOINTS_0'])
            F = accessor(doc, blob, prim['indices'])
            assert np.abs(W.sum(1) - 1).max() < 1e-5 and W.min() >= 0 and J.max() < len(body.ids), 'weights'
            assert len(F) // 3 <= JOBS[job] and F.max() < len(W)
    assert not doc.get('animations')


# ------------------------------------------------------------------------------------------------ the garments

class Fit:
    """What the garments of one body share: the envelopes and the heights."""

    def __init__(self, body):
        self.body, self.k = body, body.k
        self.torso = TorsoChart(body)
        self.arm = {s: SleeveChart(body, s) for s in 'lr'}
        j = body.joint
        self.z_hip, self.z_knee, self.z_ankle = j['thigh_l'][2], j['calf_l'][2], j['foot_l'][2]
        self.z_waist = j['spine_01'][2] + 0.03 * self.k
        self.z_crotch = self.z_hip - 0.135 * self.k
        self.top = self.torso.zc + self.torso.rc * math.radians(84)
        self.neck = (j['neck_01'], unit(j['head'] - j['neck_01']))

    def holes(self, arm_r, arm_cut, neck_r):
        """The armholes and the neck hole as (predicates, distance to the nearest of them)."""
        k = self.k
        n0, t = self.neck

        def dist(p):
            d = np.linalg.norm(np.cross(p - n0, t), axis=-1) - neck_r * k - 0.6 * np.maximum(p[..., 2] - n0[2], 0)
            d = np.where(p[..., 2] > n0[2] - 0.16 * k, d, 1.0)
            for A in self.arm.values():
                v = p - A.S
                d = np.minimum(d, np.maximum(np.linalg.norm(np.cross(v, A.t1), axis=-1) - arm_r * k,
                                             -(v @ A.t1) - arm_cut * k))
            return d

        return (lambda p: dist(p) < 0,), dist

    def width(self, a, G):
        """Horizontal radius of the torso surface at the front, for an opening given as a length."""
        T = self.torso
        return np.maximum(T.sample(G, a, 0 * a) * np.cos(np.maximum(a - T.zc, 0) / T.rc), 0.05)

    def rows(self, low, n_low, n_cap):
        T = self.torso
        return np.concatenate([np.linspace(low, T.zc, n_low)[:-1], np.linspace(T.zc, self.top, n_cap)])

    def sleeve(self, cl, side, rows, n, ease, uv, low=None):
        """A tube round an arm, the seam below: the ids (rows, n + 1) and the angles of its columns. Its first ring
        is not flat: below the arm it starts under the armpit."""
        A = self.arm[side]
        ang = np.pi + np.linspace(0, 2 * np.pi, n + 1)
        a = np.repeat(np.asarray(rows, float)[:, None], n + 1, 1)
        start = rows[0] + 0.1 * self.k * ((1 - np.cos(ang)) / 2) ** 2
        a = start + (a - rows[0]) * (rows[-1] - start) / (rows[-1] - rows[0])
        if low is not None:
            a[-1] += np.append(low, low[0])
        b = np.repeat(ang[None], len(rows), 0)
        P = A.point(a, b, ease(a, b))
        return cl.grid(P, np.stack(uv(a, b), -1), A.ray(a, b)[1], ARM_L if side == 'l' else ARM_R), ang

    def frame(self, a, ang, ease, G=None, hang=0.0):
        """A point on the torso surface with its outward, sideways (rising angle) and up directions. With `hang`
        the frame leans as a thing of that length that hangs from the point and rests on the body below it."""
        T = self.torso
        p = T.point(a, ang, ease, G)
        out = T.ray(a, ang)[1]
        side = unit(np.cross([0, 0, 1.0], out))
        up = np.cross(out, side)
        if hang:
            low = np.array([T.point(a - hang * f, ang, ease, G) for f in (0.35, 0.7, 1.0)])
            lean = max(float(((q - p) @ out) / max(-(q - p) @ up, 1e-6)) for q in low)      # the part that stands out most
            up = unit(up - out * lean)
            out = np.cross(side, up)
        return p, out, side, up

    def loop(self, pa, pb, n):
        """A ring round the torso through the points pa and pb: its centre, its normal and n directions in it."""
        T = self.torso
        ey = np.array([0, 1.0, 0])
        e1 = pa - pb
        e1 = unit(e1 - e1[1] * ey)
        O = (pa + pb) / 2
        O[1] = np.interp(min(O[2], T.zc), T.az, T.ay)
        psi = np.arange(n) * 2 * np.pi / n
        return O, np.cross(e1, ey), np.cos(psi)[:, None] * e1 + np.sin(psi)[:, None] * ey, psi


def lin(x, x0, x1, y0, y1):
    return y0 + (np.asarray(x, float) - x0) / (x1 - x0) * (y1 - y0)


def make_walker(fit, rng):
    """The signal vest of a track walker: sleeveless, open at the front, two ties."""
    T, k = fit.torso, fit.k
    cl = Cloth()
    h0 = fit.z_hip - 0.07 * k
    G = np.maximum(blur(T.drop(T.zc - 0.10 * k), 1), T.S)
    gap = lambda a: (0.03 * k + 0.07 * k * smoothstep(T.zc - 0.10 * k, T.zc + T.rc * 0.95, a)) / fit.width(a, G)
    ease = lambda a, th: 0.011 + 0.008 * smoothstep(T.zc - 0.1 * k, h0, a)
    uv = lambda a, th: (lin(th, 0, 2 * np.pi, 0.02, 0.98), lin(a, h0 - 0.01, fit.top, 0.02, 0.84))
    cuts, dist = fit.holes(0.11, 0.05, 0.08)
    info = dict(h0=h0, G=G, gap=gap, ease=ease, dist=dist)
    shell(cl, T, fit.rows(h0, 10, 10), 29, gap, G, ease, uv, cuts)
    cl.rim(0.006, 0.008)
    front = np.array([0, -1.0, 0])
    for zt in (T.zc - 0.05 * k, fit.z_waist + 0.03 * k):
        e = float(gap(np.array(zt)))
        pl, pr = T.point(zt, e + 0.02, 0.016, G), T.point(zt, 2 * np.pi - e - 0.02, 0.016, G)
        t = np.linspace(0, 1, 5)[:, None]
        mid = pl + (pr - pl) * t + front * 0.008 * np.sin(np.pi * t) - [0, 0, 0.006] * np.sin(np.pi * t)
        rows = np.stack([mid + [0, 0, 0.007], mid - [0, 0, 0.007]], 1)
        uvr = np.stack([np.stack([lin(t[:, 0], 0, 1, 0.03, 0.45), np.full(5, v)], 1) for v in (0.95, 0.89)], 1)
        cl.strip(rows, uvr, front)
        c = mid[2] + front * 0.004
        for s in (-1, 1):
            pts = c + np.array([[0, 0, 0], [0.018 * s, -0.004, -0.034], [0.026 * s, 0.002, -0.07]])
            rows = np.stack([pts - [0.006, 0, 0], pts + [0.006, 0, 0]], 1)
            uvr = np.stack([np.stack([np.linspace(0.5, 0.8, 3), np.full(3, v)], 1) for v in (0.95, 0.89)], 1)
            cl.strip(rows, uvr, front)
        cl.box(c + front * 0.004, np.eye(3), np.array([0.011, 0.007, 0.009]), (0.84, 0.89, 0.96, 0.95), -1, TORSO)
    return cl.finish(), info


def make_feldsher(fit, rng):
    """The long grey coat of a rural paramedic: buttoned to the hips, belt, wide collar, sleeves, armband, strap."""
    T, k = fit.torso, fit.k
    cl = Cloth()
    h0 = (fit.z_knee + fit.z_ankle) / 2
    zw = fit.z_waist
    z_open = fit.z_crotch + 0.05 * k             # below it the fronts part, and the back has a vent
    a = T.a[:, None]
    m = 0.5 * smoothstep(zw, zw + 0.14 * k, a)
    G = np.where(a <= zw, T.drop(zw), T.S * (1 - m) + T.drop(T.zc - 0.06 * k) * m)
    G = np.maximum(blur(G, 1), T.S)
    ease = lambda a, th: 0.013 + 0.028 * k * smoothstep(fit.z_hip, h0, a)
    uv = lambda a, th: (lin(th, 0, 2 * np.pi, 0.005, 0.665), lin(a, h0, fit.top, 0.005, 0.995))
    cuts, dist = fit.holes(0.095, 0.03, 0.078)
    edge = lambda a: 0.012 * smoothstep(z_open, z_open - 0.12 * k, a) / fit.width(a, G)
    info = dict(h0=h0, G=G, ease=ease, dist=dist, zw=zw, z_open=z_open)
    cols = 35
    sh = shell(cl, T, fit.rows(h0, 22, 9), cols, edge, G, ease, uv, cuts, closed=True)
    back = slit(cl, sh, z_open - 0.02 * k)
    part = smoothstep(z_open + 0.02 * k, z_open - 0.12 * k, sh['A'])        # each half follows its own leg
    cl.lean[-2][sh['ids'] - sh['ids'].min()] = np.where(sh['TH'] <= np.pi, 0.09, -0.09) * part
    cl.lean[-1][:] = -0.09 * part[:len(back), cols // 2]
    # sleeves
    info['sleeve'] = {}
    for side, u0, u1 in (('l', 0.675, 0.835), ('r', 0.84, 0.995)):
        A = fit.arm[side]
        end = A.L1 + A.L2 - 0.005
        se = lambda a, b, end=end: 0.009 + 0.006 * (1 + np.cos(b)) / 2 + 0.005 * smoothstep(end - 0.1, end, a)
        suv = lambda a, b, u0=u0, u1=u1, end=end: (lin(b, np.pi, 3 * np.pi, u0, u1), lin(a, -0.07, end, 0.60, 0.005))
        ids, ang = fit.sleeve(cl, side, np.linspace(0.03, end, 10), 12, se, suv)
        bridge(cl, hole_loop(cl, sh['ids'], A.S), A, ids[0], ang, suv, ARM_L if side == 'l' else ARM_R)
        info['sleeve'][side] = dict(ease=se, end=end)
    # belt
    th = np.linspace(0, 2 * np.pi, cols)
    rows = np.array([zw - 0.024 * k, zw + 0.024 * k])[:, None] + 0 * th
    tt = th[None] + 0 * rows
    cl.grid(T.point(rows, tt, ease(rows, tt) + 0.007, G), np.stack([lin(tt, 0, 2 * np.pi, 0.675, 0.995),
            lin(rows, zw - 0.024 * k, zw + 0.024 * k, 0.715, 0.75)], -1), T.ray(rows, tt)[1])
    # the white band on the left upper arm
    A = fit.arm['l']
    ang = np.pi + np.linspace(0, 2 * np.pi, 13)
    rows = np.array([0.095 * k, 0.18 * k])[:, None] + 0 * ang
    bb = ang[None] + 0 * rows
    cl.grid(A.point(rows, bb, info['sleeve']['l']['ease'](rows, bb) + 0.006),
            np.stack([lin(bb, np.pi, 3 * np.pi, 0.68, 0.83), lin(rows, 0.095 * k, 0.18 * k, 0.815, 0.875)], -1),
            A.ray(rows, bb)[1], ARM_L)
    cl.rim(0.007, 0.009)
    # the strap: over the right shoulder to the left hip, under the collar
    pa = T.point(T.zc + T.rc * math.radians(50), math.radians(270), 0.0, G)
    pb = T.point(fit.z_hip + 0.02 * k, math.radians(90), 0.0, G)
    O, nrm, D, psi = fit.loop(pa, pb, 40)
    rows = np.stack([hit(T, O + nrm * s, D, 0.013 + 0.013, G) for s in (-0.019 * k, 0.019 * k)], 1)
    rows = np.concatenate([rows, rows[:1]])
    uvr = np.stack([np.stack([np.linspace(0.675, 0.995, 41), np.full(41, v)], 1) for v in (0.765, 0.795)], 1)
    cl.strip(rows, uvr, np.concatenate([D, D[:1]])[:, None] + 0 * rows)
    # the collar: three rings from a point in the neck, and the stand at the neck
    n0 = fit.body.joint['neck_01'] - [0, 0, 0.05 * k]
    al = np.radians(np.linspace(11, 349, 27))
    ends = smoothstep(0.55, 0.0, np.minimum(al - al[0], al[-1] - al))       # the points at the front hang lower
    ring = []
    for elev, lift in ((-36, 0.018), (-8, 0.027), (30, 0.032)):
        el = np.radians(elev - 16 * ends * (elev < 0))
        D = np.stack([np.sin(al) * np.cos(el), -np.cos(al) * np.cos(el), np.sin(el) + 0 * al], 1)
        ring.append(hit(T, n0, D, 0.013 + lift, G))
    axis = fit.neck[0] + fit.neck[1] * 0.03
    inward = unit((axis - ring[2]) * [1, 1, 0])
    ring.append(ring[2] + inward * 0.012 * k + [0, 0, 0.038 * k])
    P = np.stack(ring)
    UV = np.stack([np.broadcast_to(lin(al, al[0], al[-1], 0.68, 0.99), P.shape[:2]),
                   np.broadcast_to(np.array([0.615, 0.645, 0.675, 0.70])[:, None], P.shape[:2])], -1)
    cl.grid(P, UV, unit(P - n0))
    # buttons, buckle, pocket flaps
    tb = 0.055 / float(fit.width(np.array(zw), G))
    info['placket'] = tb
    for z in list(np.linspace(z_open + 0.05 * k, T.zc + 0.03 * k, 5)) + [zw]:
        p, o, sd, up = fit.frame(z, 0.0 if z == zw else tb, float(ease(z, 0)) + 0.004, G)
        if z == zw:          # the buckle
            cl.box(p + o * 0.008, np.stack([sd, up, o]), np.array([0.026, 0.021, 0.004]) * k, (0.85, 0.82, 0.905, 0.87),
                   -1, TORSO)
            continue
        hexa = np.arange(6) * np.pi / 3
        pts = p + (np.cos(hexa)[:, None] * sd + np.sin(hexa)[:, None] * up) * 0.012 * k
        uvs = np.stack([0.955 + 0.026 * np.cos(hexa), 0.845 + 0.026 * np.sin(hexa)], 1)
        ids = np.append(cl.add(pts, uvs), cl.add(p + o * 0.007, [0.955, 0.845]))
        cl.tris(np.stack([np.full(6, ids[6]), ids[:6], np.roll(ids[:6], -1)], 1), o)
    info['pockets'] = (math.radians(47), fit.z_hip - 0.01 * k)
    for sgn in (1, -1):
        th = sgn * info['pockets'][0] + np.linspace(-0.085, 0.085, 4) * k / float(fit.width(np.array(fit.z_hip), G))
        rows = np.array([info['pockets'][1], info['pockets'][1] - 0.055 * k])[:, None] + 0 * th
        tt = th[None] + 0 * rows
        lift = np.array([0.006, 0.013])[:, None] + 0 * th
        cl.grid(T.point(rows, tt, ease(rows, tt) + lift, G),
                np.stack([lin(tt, th[0], th[-1], 0.68, 0.99) if sgn > 0 else lin(tt, th[0], th[-1], 0.99, 0.68),
                          lin(rows, rows[1, 0], rows[0, 0], 0.895, 0.985)], -1), T.ray(rows, tt)[1])
    return cl.finish(), info


def make_poacher(fit, rng):
    """The hooded camouflage cloak of strips and net: to the middle of the thighs, open, the hood down."""
    T, k = fit.torso, fit.k
    cl = Cloth()
    h0 = (fit.z_hip + fit.z_knee) / 2
    G = np.maximum(blur(T.drop(T.zc - 0.03 * k), 1), T.S)
    ph = rng.uniform(0, 6.28, 6)
    wob = lambda a, th: (0.010 * np.sin(3 * th + 9 * a + ph[0]) + 0.007 * np.sin(7 * th + 23 * a + ph[1])
                         + 0.005 * np.sin(13 * th - 41 * a + ph[2]))
    gap = lambda a: (0.05 * k + 0.035 * k * smoothstep(T.zc - 0.1 * k, h0, a)) / fit.width(a, G)
    ease = lambda a, th: 0.026 + wob(a, th) + 0.03 * smoothstep(fit.z_hip + 0.1 * k, h0, a)
    uv = lambda a, th: (lin(th, 0, 2 * np.pi, 0.005, 0.70), lin(a, h0 - 0.09, fit.top, 0.005, 0.78))
    cols = 39
    low = rng.uniform(-0.07, 0.03, cols) * k
    low[::2] += 0.035 * k
    cuts, dist = fit.holes(0.10, 0.035, 0.085)
    info = dict(h0=h0, G=G, gap=gap, ease=ease, dist=dist)
    sh = shell(cl, T, fit.rows(h0, 14, 9), cols, gap, G, ease, uv, cuts, low=low)
    part = smoothstep(fit.z_crotch + 0.06 * k, fit.z_crotch - 0.06 * k, sh['A'])
    cl.lean[-1][sh['ids'] - sh['ids'].min()] = 0.05 * np.maximum(np.cos(sh['TH']), 0) * np.sign(np.sin(sh['TH'])) * part
    for side, u0, u1 in (('l', 0.71, 0.85), ('r', 0.855, 0.995)):
        A = fit.arm[side]
        end = 0.78 * A.L1
        se = lambda a, b: 0.022 + 0.006 * np.sin(5 * b + 30 * a + ph[3]) + 0.012 * smoothstep(0.05, end, a)
        suv = lambda a, b, u0=u0, u1=u1: (lin(b, np.pi, 3 * np.pi, u0, u1), lin(a, -0.07, end + 0.05, 0.30, 0.005))
        tear = rng.uniform(-0.045, 0.03, 12) * k
        ids, ang = fit.sleeve(cl, side, np.linspace(0.03, end, 4), 12, se, suv, low=tear)
        bridge(cl, hole_loop(cl, sh['ids'], A.S), A, ids[0], ang, suv, ARM_L if side == 'l' else ARM_R)
    # the hood lies on the shoulders and the upper back
    th = np.radians(np.linspace(50, 310, 17))
    part = 0.3 + 0.7 * np.cos(np.radians(lin(np.degrees(th), 50, 310, -90, 90))) ** 2          # long at the back
    a_n = T.zc + T.rc * math.radians(62)
    rows, lifts = [], []
    for down, lift in ((-3, 0.05), (10, 0.085), (27, 0.08), (44, 0.05), (54, 0.016)):
        rows.append(a_n - T.rc * math.radians(down) * (part if down > 0 else np.ones_like(part)))
        lifts.append(0.026 + lift * (0.5 + 0.5 * part) + 0.006 * np.sin(5 * th + down))
    rows, lifts = np.array(rows), np.array(lifts)
    tt = th[None] + 0 * rows
    cl.grid(T.point(rows, tt, lifts, G), np.stack([lin(tt, th[0], th[-1], 0.71, 0.995),
            lin(np.arange(5)[:, None] + 0 * tt, 0, 4, 0.45, 0.315)], -1), T.ray(rows, tt)[1])
    # torn strips and net hang from the cloth
    n_strips = (JOBS['poacher'] - 40 - sum(len(f) for f in cl.F) - 22 * 6) // 4
    made = 0
    while made < n_strips:
        on_arm = rng.random() < 0.12
        u0 = 0.008 + rng.integers(0, 7) * 0.099
        if on_arm:
            A = fit.arm['lr'[rng.integers(0, 2)]]
            a0, b0 = rng.uniform(0.04, 0.7 * A.L1), rng.uniform(1.3, 2.5) * rng.choice([-1, 1])
            p0 = A.point(a0, b0, 0.03)
            L, w = rng.uniform(0.12, 0.22) * k, rng.uniform(0.03, 0.05) * k
            out = A.ray(a0, b0)[1] * [1, 1, 0]
            pts = p0 + np.array([[0, 0, 0], [0, 0, -L * 0.5], [0, 0, -L]]) + out * np.array([[0], [0.012], [0.02]])
            wide = np.array([1, 0.9, 0.45])[:, None] * w / 2 * A.t1
            rows = np.stack([pts - wide, pts + wide], 1)
            o = np.broadcast_to(unit(out + 1e-6), rows.shape)
        else:
            a0 = rng.uniform(h0 + 0.02, T.zc + T.rc * 1.0) if rng.random() < 0.75 else rng.uniform(T.zc, T.zc + T.rc)
            th0 = rng.uniform(0, 2 * np.pi)
            L, w = rng.uniform(0.13, 0.30) * k, rng.uniform(0.03, 0.06) * k
            if abs((th0 + np.pi) % (2 * np.pi) - np.pi) < float(gap(np.array(a0))) + 0.5 * w / 0.15:
                continue
            if cuts[0](T.point(a0, th0, 0.02, G)[None])[0]:
                continue
            aa = a0 - np.array([0, 0.5, 1.0]) * L
            tw = w / float(fit.width(np.array(a0), G)) / 2
            drift = rng.uniform(-0.4, 0.4) * tw * np.array([0, 1, 2])
            lift = np.array([0.004, rng.uniform(0.012, 0.024), rng.uniform(0.018, 0.04)])
            rows = np.stack([T.point(aa, th0 + drift - tw * f, ease(aa, th0) + lift, G) for f in
                             (np.array([1, 0.9, 0.4]), -np.array([1, 0.9, 0.4]))], 1)
            o = np.broadcast_to(T.ray(aa, th0 + 0 * aa)[1][:, None], rows.shape)
        uvr = np.stack([np.stack([np.full(3, u), np.array([0.99, 0.90, 0.81])], 1) for u in (u0, u0 + 0.085)], 1)
        cl.strip(rows, uvr, o, LOOSE)
        made += 1
    info['strips'] = made
    # twigs of fir and tufts of dry grass in the shoulders and the hood
    for i in range(22):
        fir = i % 2 == 0
        a0 = T.zc + T.rc * rng.uniform(0.5, 0.98)
        th0 = math.radians(rng.choice([90, 270]) + rng.uniform(-70, 70)) if i % 3 else math.radians(rng.uniform(130, 230))
        if cuts[0](T.point(a0, th0, 0.02, G)[None])[0]:
            a0 = T.zc + T.rc * 0.55
        p, o, sd, up = fit.frame(a0, th0, float(ease(a0, th0)) + (0.05 if abs(th0 - np.pi) < 0.9 else 0.004), G)
        grp = len(cl.anchors)
        cl.anchors.append(p)
        d = unit(o * 0.8 + [0, 0, 0.25] + rng.normal(0, 0.3, 3))
        s1 = unit(np.cross(d, o + [0.01, 0.02, 0.03]))
        s2 = np.cross(d, s1)
        base = p - d * 0.02
        if fir:
            L, w = rng.uniform(0.11, 0.16) * k, rng.uniform(0.028, 0.04) * k
            for s in (s1, s2):
                pts = base + np.array([d * 0, d * 0.3 * L + s * w, d * 0.72 * L + s * w * 0.8, d * L,
                                       d * 0.72 * L - s * w * 0.8, d * 0.3 * L - s * w])
                uvs = np.array([[0.745, 0.80], [0.79, 0.86], [0.78, 0.94], [0.745, 0.99], [0.71, 0.94], [0.70, 0.86]])
                ids = cl.add(pts, uvs, TORSO, grp)
                cl.tris([[ids[0], ids[1], ids[5]], [ids[1], ids[2], ids[4]], [ids[1], ids[4], ids[5]],
                         [ids[2], ids[3], ids[4]]], np.cross(d, s))
        else:
            for b in range(4):
                db = unit(d + rng.normal(0, 0.3, 3))
                L = rng.uniform(0.08, 0.14) * k
                pts = base + np.array([s1 * 0.006, -s1 * 0.006, db * L])
                ids = cl.add(pts, [[0.805, 0.80], [0.835, 0.80], [0.82, 0.99]], TORSO, grp)
                cl.tris([ids], s2)
    return cl.finish(), info


def make_electrician(fit, rng):
    """A coil of cable over the left shoulder to the right side, a tool belt with pliers, two climbing irons."""
    T, k = fit.torso, fit.k
    cl = Cloth()
    G = T.R
    zb = fit.z_hip + 0.025 * k
    info = dict(zb=zb)
    # the belt
    th = np.linspace(0, 2 * np.pi, 33)
    rows = np.array([zb - 0.024 * k, zb + 0.024 * k])[:, None] + 0 * th
    tt = th[None] + 0 * rows
    cl.grid(T.point(rows, tt, 0.008, G), np.stack([lin(tt, 0, 2 * np.pi, 0.01, 0.99), lin(rows, rows[0, 0], rows[1, 0],
            0.905, 0.955)], -1), T.ray(rows, tt)[1], HIPS)
    cl.rim(0.006, 0.003)
    p, o, sd, up = fit.frame(zb, 0.0, 0.008, G)
    cl.box(p + o * 0.005, np.stack([sd, up, o]), np.array([0.03, 0.027, 0.005]) * k, (0.34, 0.07, 0.48, 0.26), -1, HIPS)
    # the coil: 7 turns of 12 mm cable, together on the shoulder, apart where they hang at the side
    pa = T.point(T.zc + T.rc * math.radians(57), math.radians(90), 0.0, G)
    n = 30
    info['coil'] = []
    turns = [(s, 0.0085, 3) for s in (-1.5, -0.5, 0.5, 1.5)] + [(s, 0.0195, 5) for s in (-1, 0, 1)]
    for t, (s, lift, sides) in enumerate(turns):
        ps = rng.uniform(0, 6.28, 3)
        pb = T.point(fit.z_waist + (0.09 + rng.uniform(-0.035, 0.03)) * k, math.radians(270), 0.0, G)
        O, nrm, D, psi = fit.loop(pa, pb, n)
        low = (1 - np.cos(psi)) / 2                    # 0 on the shoulder, 1 at the side
        ss = s * 0.0128 * (1 + 0.9 * low) + 0.004 * np.sin(2 * psi + ps[0]) * low + 0.002 * np.sin(5 * psi + ps[1])
        ll = lift + 0.0015 * (1 + np.sin(3 * psi + ps[2])) * (t > 3)
        path = hit(T, O + nrm * ss[:, None], D, ll, G)
        v0 = 0.56 + t * 0.046
        cl.tube(path, 0.006, sides, (0.01, v0, 0.99, v0 + 0.04), closed=True, up=D)
        info['coil'].append(path)
    girth = [np.linalg.norm(np.roll(c, -1, 0) - c, axis=1).sum() for c in info['coil']]
    info['coil_across'] = float(np.mean(girth) / np.pi)
    pb = T.point(fit.z_waist + 0.09 * k, math.radians(270), 0.0, G)
    O, nrm, D, psi = fit.loop(pa, pb, n)
    for q in (0.35, 5.9):               # tape round the bundle, on the shoulder
        i = int(q / (2 * np.pi) * n)
        c = hit(T, O[None], D[i:i + 1], 0.014, G)[0]
        tan = unit(info['coil'][5][(i + 1) % n] - info['coil'][5][i - 1])
        ang = np.linspace(0, 2 * np.pi, 9)
        ring = c + np.cos(ang)[:, None] * nrm * 0.034 + np.sin(ang)[:, None] * D[i] * 0.0155
        rows = np.stack([ring - tan * 0.011, ring + tan * 0.011], 1)
        uvr = np.stack([np.stack([np.linspace(0.01, 0.2, 9), np.full(9, v)], 1) for v in (0.972, 0.993)], 1)
        cl.strip(rows, uvr, (ring - c)[:, None] + 0 * rows)
    # the pouch with the pliers at the right hip
    p, o, sd, up = fit.frame(zb, math.radians(287), 0.009, G, hang=0.13 * k)
    grp = len(cl.anchors)
    cl.anchors.append(p)
    c = p + o * 0.024 * k - up * 0.06 * k
    cl.box(c, np.stack([sd, o, up]), np.array([0.043, 0.021, 0.068]) * k, (0.03, 0.32, 0.28, 0.50), grp, open_top=True)
    cl.box(p + o * 0.004, np.stack([sd, o, up]), np.array([0.02, 0.004, 0.03]) * k, (0.03, 0.32, 0.28, 0.50), grp)
    for s, u in ((-1, 0.33), (1, 0.37)):
        path = np.array([c + sd * s * 0.011 * k - up * 0.01, c + sd * s * 0.016 * k + up * 0.07 * k,
                         c + sd * s * 0.026 * k + up * 0.125 * k + o * 0.004])
        cl.tube(path, 0.0065 * k, 4, (u, 0.51, u + 0.03, 0.31), HIPS, grp, up=o, caps=True)
    # a roll of insulating tape at the left hip
    p, o, sd, up = fit.frame(zb, math.radians(68), 0.01, G, hang=0.09 * k)
    grp = len(cl.anchors)
    cl.anchors.append(p)
    c = p - up * 0.05 * k + o * 0.012
    ang = np.arange(8) * np.pi / 4
    cl.tube(c + (np.cos(ang)[:, None] * sd + np.sin(ang)[:, None] * up) * 0.027 * k, 0.011 * k, 4,
            (0.53, 0.06, 0.69, 0.27), HIPS, grp, closed=True, up=o)
    cl.strip(np.array([[p + up * 0.01 * k - sd * 0.006, p + up * 0.01 * k + sd * 0.006],
                       [c + up * 0.03 * k + o * 0.012 - sd * 0.006, c + up * 0.03 * k + o * 0.012 + sd * 0.006]]),
             np.array([[[0.02, 0.27], [0.06, 0.27]], [[0.02, 0.2], [0.06, 0.2]]]), o, HIPS, grp)
    # the climbing irons hang at the back of the belt: a sickle of flat steel with the plate for the boot
    for i, sgn in enumerate((1, -1)):
        p, o, sd, up = fit.frame(zb, math.pi + sgn * 0.36, 0.012, G, hang=0.27 * k)
        sd = sd * sgn                        # both hooks open to the middle of the back
        grp = len(cl.anchors)
        cl.anchors.append(p)
        r = 0.092 * k
        c = p - up * r + o * (0.01 + 0.012 * i)
        ang = np.radians(np.linspace(50, 245, 11))
        arc = c + (np.cos(ang)[:, None] * sd + np.sin(ang)[:, None] * up) * r
        cl.tube(arc, 0.0105 * k, 4, (0.43, 0.31, 0.99, 0.37), HIPS, grp, up=o, flat=0.45, caps=True)
        tip = arc[0]
        ids = cl.add(np.array([tip + sd * 0.008, tip - sd * 0.008 + up * 0.006, tip + o * 0.006,
                               tip + unit(c - tip) * 0.03]), [[0.45, 0.4], [0.47, 0.4], [0.46, 0.42], [0.46, 0.5]], HIPS, grp)
        cl.tris([[ids[0], ids[1], ids[3]], [ids[1], ids[2], ids[3]], [ids[2], ids[0], ids[3]]])
        long = unit(arc[-1] - arc[-2])
        wide = np.cross(o, long)
        pc = arc[-1] + long * 0.09 * k
        cl.box(pc, np.stack([long, wide, o]), np.array([0.1, 0.04, 0.004]) * k, (0.5, 0.39, 0.99, 0.51), grp)
        cl.box(pc + long * 0.095 * k + o * 0.012, np.stack([long, wide, o]), np.array([0.005, 0.04, 0.014]) * k,
               (0.43, 0.31, 0.6, 0.37), grp)
        for q in (-0.04, 0.05):              # the leather straps for the boot
            t = np.linspace(0, np.pi, 6)[:, None]
            mid = pc + long * q * k + wide * np.cos(t) * 0.043 * k + o * (0.004 + np.sin(t) * 0.035 * k)
            rows = np.stack([mid - long * 0.011, mid + long * 0.011], 1)
            uvr = np.stack([np.stack([np.linspace(0.02, 0.29, 6), np.full(6, v)], 1) for v in (0.07, 0.13)], 1)
            cl.strip(rows, uvr, (mid - pc)[:, None] + 0 * rows, HIPS, grp)
    return cl.finish(), info


MAKE = dict(walker=make_walker, electrician=make_electrician, poacher=make_poacher, feldsher=make_feldsher)


# ------------------------------------------------------------------------------------------------ the sheets

def figures(body, look, vest, g):
    """The look and the garment in the poses of SHEET, each turned and with its hips over the origin."""
    geo = body.look(look)
    keep = np.ones(len(geo['F']), bool) if vest else geo['kind'] != 'vest'
    tone = dict(COLOURS, suit=SUITS[look % len(SUITS)])
    colours = np.array([tone[k] for k in geo['kind'][keep]], np.float32)
    hips = np.append(body.joint['pelvis'], 1)
    out = []
    for clip, part, turn in SHEET:
        S = body.pose(clip, part)
        R = rot_axis([0, 0, 1], math.radians(turn)).T
        c = (S[body.names.index('pelvis')] @ hips)[:3] * [1, 1, 0]
        out.append(dict(P=(skin_points(geo['P'], geo['J'], geo['W'], S) - c) @ R, F=geo['F'][keep], colours=colours,
                        kinds=geo['kind'][keep], G=(skin_points(g['P'], g['J'], g['W'], S) - c) @ R,
                        N=g['N'] @ R))
    return out


CELL = (1.15, 1.95)


def soft_sheet(path, rows, g, tex, px):
    cv = Canvas(CELL[0] * len(SHEET), CELL[1] * len(rows), px)
    for r, figs in enumerate(rows):
        for c, f in enumerate(figs):
            at = np.array([(c + 0.5) * CELL[0], 0, (len(rows) - 1 - r) * CELL[1] + 0.04])
            cv.draw(f['P'] + at, f['F'], f['colours'])
            cv.draw(f['G'] + at, g['F'], uv=g['UV'], tex=tex['color'], occ=tex['orm'][..., 0])
    path.write_bytes(png_bytes(cv.image()))


def blender_sheet(path, rows, g, files, px, samples):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    def material(name, colour=None):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        if colour is not None:
            bsdf.inputs['Base Color'].default_value = (*colour, 1)
            bsdf.inputs['Roughness'].default_value = 0.8
            return m
        img = {}
        for key in ('color', 'normal', 'orm'):
            n = nt.nodes.new('ShaderNodeTexImage')
            n.image = bpy.data.images.load(str(files[key]))
            if key != 'color':
                n.image.colorspace_settings.name = 'Non-Color'
            img[key] = n
        sep = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(img['orm'].outputs['Color'], sep.inputs['Color'])
        mix = nt.nodes.new('ShaderNodeMix')
        mix.data_type = 'RGBA'
        mix.blend_type = 'MULTIPLY'
        mix.inputs['Factor'].default_value = 1
        nt.links.new(img['color'].outputs['Color'], mix.inputs['A'])
        nt.links.new(sep.outputs['Red'], mix.inputs['B'])
        nt.links.new(mix.outputs['Result'], bsdf.inputs['Base Color'])
        nt.links.new(sep.outputs['Green'], bsdf.inputs['Roughness'])
        nt.links.new(sep.outputs['Blue'], bsdf.inputs['Metallic'])
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nt.links.new(img['normal'].outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
        return m

    def add(name, P, F, mats, index=None, uv=None, normals=None):
        me = bpy.data.meshes.new(name)
        me.from_pydata(P.tolist(), [], F.tolist())
        for m in mats:
            me.materials.append(m)
        if index is not None:
            me.polygons.foreach_set('material_index', index)
        me.polygons.foreach_set('use_smooth', np.ones(len(F), bool))
        if uv is not None:
            me.uv_layers.new(name='uv').data.foreach_set('uv', uv[F.ravel()].ravel())
        if normals is not None:
            me.normals_split_custom_set_from_vertices(unit(normals).tolist())
        me.update()
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)

    cloth = material('garment')
    for r, figs in enumerate(rows):
        tone = {}
        for c, f in enumerate(figs):
            at = np.array([(c + 0.5) * CELL[0], 0, (len(rows) - 1 - r) * CELL[1] + 0.04])
            kinds = sorted(set(f['kinds']))
            for k in kinds:
                if k not in tone:
                    tone[k] = material(f'{k}{r}', f['colours'][f['kinds'] == k][0])
            add(f'look{r}{c}', f['P'] + at, f['F'], [tone[k] for k in kinds], np.searchsorted(kinds, f['kinds']))
            add(f'cloth{r}{c}', f['G'] + at, g['F'], [cloth], uv=g['UV'], normals=f['N'])
    w, h = CELL[0] * len(SHEET), CELL[1] * len(rows)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = max(w, h)
    cam.location = (w / 2, -20, h / 2)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.collection.objects.link(cam)
    scene.camera = cam
    for name, rot, power in (('key', (0.9, 0.0, -0.6), 3.2), ('fill', (1.3, 0.0, 1.1), 0.9)):
        sun = bpy.data.objects.new(name, bpy.data.lights.new(name, 'SUN'))
        sun.data.energy = power
        sun.data.angle = 0.15
        sun.rotation_euler = rot
        scene.collection.objects.link(sun)
    world = bpy.data.worlds.new('w')
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs['Color'].default_value = (0.5, 0.53, 0.58, 1)
    bg.inputs['Strength'].default_value = 0.9
    scene.world = world
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 8
    scene.render.resolution_x, scene.render.resolution_y = int(w * px), int(h * px)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'Standard'
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


# ------------------------------------------------------------------------------------------------ the textures

def noise(shape, cell, rng):
    """Smooth value noise 0..1 with cells of `cell` texels."""
    gh, gw = int(shape[0] / cell) + 2, int(shape[1] / cell) + 2
    g = rng.random((gh, gw))
    y, x = np.arange(shape[0]) / cell, np.arange(shape[1]) / cell
    i, j = y.astype(int), x.astype(int)
    f, h = y - i, x - j
    f, h = (f * f * (3 - 2 * f))[:, None], (h * h * (3 - 2 * h))[None]
    return (g[i][:, j] * (1 - f) * (1 - h) + g[i + 1][:, j] * f * (1 - h) + g[i][:, j + 1] * (1 - f) * h
            + g[i + 1][:, j + 1] * f * h)


def fbm(shape, rng, cell=64, octaves=4):
    out, amp, total = np.zeros(shape), 1.0, 0.0
    for o in range(octaves):
        out += amp * noise(shape, max(cell / 2 ** o, 1.5), rng)
        total += amp
        amp *= 0.5
    return out / total


def srgb(*c):
    return np.array(c, float)


class Atlas:
    """The three maps of a garment. Texture coordinates have v up; heights are metres."""

    def __init__(self, rng, base=(0.3, 0.3, 0.3)):
        n = TEX
        self.rng = rng
        self.c = np.tile(srgb(*base), (n, n, 1))
        self.h = np.zeros((n, n))
        self.r = np.full((n, n), 0.9)
        self.m = np.zeros((n, n))
        self.o = np.ones((n, n))

    def area(self, u0, v0, u1, v1, pad=2):
        """(rows, columns) slices of an island with its margin, and the coordinates s, t (0..1 in it) of its texels."""
        n = TEX
        c0, c1 = max(int(u0 * n) - pad, 0), min(int(math.ceil(u1 * n)) + pad, n)
        r0, r1 = max(n - int(math.ceil(v1 * n)) - pad, 0), min(n - int(v0 * n) + pad, n)
        s = ((np.arange(c0, c1) + 0.5) / n - u0) / (u1 - u0)
        t = (1 - (np.arange(r0, r1) + 0.5) / n - v0) / (v1 - v0)
        return (slice(r0, r1), slice(c0, c1)), np.broadcast_to(s[None], (r1 - r0, c1 - c0)), \
            np.broadcast_to(t[:, None], (r1 - r0, c1 - c0))

    def cloth(self, sl, colour, weave='plain', period=3.0, tone=0.06, bump=0.00025, rough=0.93):
        """Fills an island with woven cloth; returns its shape."""
        shape = self.c[sl].shape[:2]
        y, x = np.mgrid[sl[0].start:sl[0].stop, sl[1].start:sl[1].stop]
        if weave == 'twill':
            w = np.sin((x + y) * 2 * np.pi / period) * 0.6 + np.sin((x - y) * 2 * np.pi / (period * 7)) * 0.4
        elif weave == 'burlap':
            w = np.sign(np.sin(x * 2 * np.pi / period) * np.sin(y * 2 * np.pi / period)) * 0.7 \
                + self.rng.normal(0, 0.4, shape)
        elif weave == 'leather':
            w = fbm(shape, self.rng, 6, 3) * 2 - 1
        else:
            w = np.sin(x * 2 * np.pi / period) * np.sin(y * 2 * np.pi / period)
        big = fbm(shape, self.rng, 48, 4) - 0.5
        self.c[sl] = np.clip(srgb(*colour) * (1 + tone * w + 0.22 * big)[..., None], 0, 1)
        self.h[sl] = bump * w
        self.r[sl] = rough
        self.m[sl] = 0
        self.o[sl] = 1
        return shape

    def tint(self, sl, colour, k):
        """Mixes a colour into an island; k (rows, cols) 0..1."""
        k = np.clip(k, 0, 1)[..., None]
        self.c[sl] = self.c[sl] * (1 - k) + srgb(*colour) * k

    def shade(self, sl, k):
        self.c[sl] = np.clip(self.c[sl] * np.asarray(k)[..., None], 0, 1)

    def seam(self, sl, d, width=0.0025, depth=0.0008, stitch=None):
        """A sewn line where the distance field d (metres) is 0; stitch = a coordinate along it in metres."""
        line = np.exp(-(d / width) ** 2)
        self.h[sl] -= depth * line
        self.shade(sl, 1 - 0.28 * line)
        self.o[sl] *= 1 - 0.3 * line
        if stitch is not None:
            dash = (np.sin(stitch * 2 * np.pi / 0.006) > -0.2) * np.exp(-((np.abs(d) - 0.004) / 0.0012) ** 2)
            self.shade(sl, 1 + 0.35 * dash)
            self.h[sl] += 0.0004 * dash

    def maps(self):
        gy, gx = np.gradient(self.h)
        px = 0.0025
        nrm = unit(np.stack([-gx / px, gy / px, np.ones_like(gx)], -1))
        return dict(color=np.clip(self.c, 0, 1), normal=nrm * 0.5 + 0.5,
                    orm=np.clip(np.stack([self.o, self.r, self.m], -1), 0, 1))


    def fill(self, sl, colour, rough=0.9, metal=0.0, tone=0.1, cell=20):
        """A plain island with clouds of tone; returns the clouds (-0.5..0.5)."""
        n = fbm(self.c[sl].shape[:2], self.rng, cell, 3) - 0.5
        self.c[sl] = np.clip(srgb(*colour) * (1 + 2 * tone * n)[..., None], 0, 1)
        self.h[sl] = 0
        self.r[sl] = rough
        self.m[sl] = metal
        self.o[sl] = 1
        return n

    def folds(self, sl, amp=0.003, cell=28):
        """Creases of the cloth: height, and the shade of the hollows in the colour and the occlusion."""
        f = 2 * fbm(self.c[sl].shape[:2], self.rng, cell, 2) - 1
        self.h[sl] += amp * f
        self.shade(sl, 1 + 0.22 * f)
        self.o[sl] *= np.clip(1 + 0.5 * f, 0.55, 1)

    def dirt(self, sl, k, colour=(0.30, 0.25, 0.19)):
        k = np.clip(k, 0, 1)
        self.tint(sl, colour, k)
        self.r[sl] = self.r[sl] * (1 - k) + 0.98 * k

    def raise_(self, sl, k, height):
        self.h[sl] += height * k

    def stitched(self, sl, s, t, size, inset=0.006):
        """A sewn border of a rectangular island; size = (width, height) in metres. Returns the distance to its edge."""
        d = np.minimum(np.minimum(s, 1 - s) * size[0], np.minimum(t, 1 - t) * size[1])
        self.seam(sl, d - inset, 0.0015, 0.0005, (s * size[0] + t * size[1]))
        return d

    def grid(self, sl):
        return np.mgrid[sl[0].start:sl[0].stop, sl[1].start:sl[1].stop]


def torso_island(at, fit, info, u0, v0, u1, v1, a0, a1, pad=6):
    """The island of a sheet on the torso chart: slices, the angle, the height and the point of each texel."""
    sl, s, t = at.area(u0, v0, u1, v1, pad)
    th, a = s * 2 * np.pi, a0 + t * (a1 - a0)
    return sl, th, a, fit.torso.point(a, th, info['ease'](a, th), info['G'])


def sleeve_island(at, u0, v0, u1, v1, a_top, a_end):
    """The island of a sleeve (the shoulder at v1): slices, the angle round the arm, the way along it."""
    sl, s, t = at.area(u0, v0, u1, v1, 3)
    return sl, np.pi + s * 2 * np.pi, a_end + t * (a_top - a_end)


def front_edge(fit, info, th, a):
    """Metres from the edge of the front opening."""
    return (np.pi - np.abs(th - np.pi) - info['gap'](a)) * fit.width(a, info['G'])


def mix(c, colour, k):
    k = np.clip(k, 0, 1)[..., None]
    return c * (1 - k) + srgb(*colour) * k


def paint_walker(fit, info, rng):
    T, k = fit.torso, fit.k
    orange, trim, band = (0.84, 0.39, 0.10), (0.58, 0.24, 0.07), (0.82, 0.78, 0.48)
    at = Atlas(rng, trim)
    h0 = info['h0']
    sl, th, a, P = torso_island(at, fit, info, 0.02, 0.02, 0.98, 0.84, h0 - 0.01, fit.top)
    shape = at.cloth(sl, orange, 'plain', 3.0, 0.08, 0.0003)
    x, z = np.abs(P[..., 0]), P[..., 2]
    hole = info['dist'](P)
    # the sun faded the shoulders and the back
    at.tint(sl, (0.90, 0.66, 0.44), smoothstep(fit.z_waist, T.zc + 0.12 * k, z) * (0.15 + 0.7 * fbm(shape, rng, 40, 3)))
    # two bands round the waist, two over the shoulders
    b1, b2, half = h0 + 0.055 * k, h0 + 0.165 * k, 0.024 * k
    top = (a > T.zc + T.rc * 1.05) & (np.abs(np.sin(th)) > 0.8) & (hole > 0.012)
    xs = float(x[top].mean()) if top.any() else 0.1 * k
    d = np.minimum(np.minimum(np.abs(z - b1), np.abs(z - b2)), np.where(z > b2, np.abs(x - xs), 1.0))
    on = smoothstep(half + 0.002, half - 0.002, d)
    yy, xx = at.grid(sl)
    weave = 0.5 + 0.5 * np.sin((xx + yy) * np.pi / 2) * np.sin((xx - yy) * np.pi / 2)
    tone = (0.72 + 0.34 * fbm(shape, rng, 18, 3)) * (0.93 + 0.07 * weave)
    at.c[sl] = at.c[sl] * (1 - on[..., None]) + srgb(*band) * (tone * on)[..., None]
    at.raise_(sl, on, 0.0006)
    at.r[sl] = at.r[sl] * (1 - on) + 0.5 * on
    at.seam(sl, d - half, 0.0018, 0.0005, z + th * 0.15)
    # the bound edges
    edge = np.minimum(np.minimum(front_edge(fit, info, th, a), hole), a - h0)
    bind = smoothstep(0.013, 0.010, edge)
    at.tint(sl, trim, bind * 0.9)
    at.raise_(sl, bind, 0.0005)
    at.seam(sl, edge - 0.011, 0.0015, 0.0005, z + th * 0.15)
    # oil, and the dirt of the hem
    low = smoothstep(T.zc + 0.05 * k, h0, z)
    oil = smoothstep(0.64, 0.74, fbm(shape, rng, 34, 4)) * (0.35 + 0.65 * low)
    oil = np.maximum(oil, 0.45 * smoothstep(0.71, 0.77, fbm(shape, rng, 11, 3)))
    at.tint(sl, (0.11, 0.09, 0.07), 0.5 * oil)
    at.r[sl] -= 0.38 * oil
    at.dirt(sl, 0.55 * smoothstep(h0 + 0.13 * k, h0, a) * (0.4 + 1.2 * fbm(shape, rng, 12, 3)))
    at.folds(sl, 0.0022, 30)
    # the ties and their knots
    sl, s, t = at.area(0.02, 0.885, 0.82, 0.955)
    at.cloth(sl, trim, 'plain', 3.0, 0.1, 0.0003)
    at.shade(sl, 1 - 0.3 * smoothstep(0.25, 0.0, np.minimum(t, 1 - t)))
    sl, s, t = at.area(0.83, 0.885, 0.97, 0.955)
    at.cloth(sl, (0.45, 0.19, 0.06), 'plain', 3.0, 0.1, 0.0003)
    return at.maps()


def paint_feldsher(fit, info, rng):
    T, k = fit.torso, fit.k
    wool, dark, leather, mud = (0.40, 0.40, 0.42), (0.29, 0.30, 0.32), (0.27, 0.16, 0.09), (0.31, 0.27, 0.21)
    at = Atlas(rng, wool)
    h0, zw, z_open = info['h0'], info['zw'], info['z_open']
    sl, th, a, P = torso_island(at, fit, info, 0.005, 0.005, 0.665, 0.995, h0, fit.top)
    shape = at.cloth(sl, wool, 'twill', 3.0, 0.07, 0.0003)
    at.shade(sl, 0.93 + 0.14 * fbm(shape, rng, 3, 2))            # the nap of the wool
    z = P[..., 2]
    w = fit.width(a, info['G'])
    sgn = th - np.pi                                 # < 0 on the left half
    ang = lambda t0: np.abs((th - t0 + np.pi) % (2 * np.pi) - np.pi) * w
    # the left front lies over the right one; side seams, the seam and the vent of the back
    lap = (th - 1.8 * info['placket']) * w
    lap = np.where(th < np.pi, lap, 1.0)
    over = np.where(a > z_open, lap, (np.pi - np.abs(sgn)) * w - 0.004)
    at.seam(sl, over, 0.003, 0.0014)
    at.shade(sl, 1 - 0.25 * smoothstep(0.02, 0.0, over) * (over > 0))
    at.seam(sl, over + 0.009, 0.0013, 0.0004, z)
    for t0 in (np.pi / 2, 3 * np.pi / 2):
        at.seam(sl, np.where(a < T.zc - 0.05 * k, ang(t0), 1.0), 0.002, 0.0007)
    at.seam(sl, np.where(a < T.zc + T.rc * 0.8, ang(np.pi), 1.0), 0.002, 0.0009, z)
    at.seam(sl, a - (h0 + 0.035), 0.002, 0.0006, th * 0.2)
    # the shade under the belt, the collar and the pocket flaps
    at.shade(sl, 1 - 0.22 * np.exp(-((np.abs(a - zw) - 0.024 * k) / 0.012) ** 2))
    at.shade(sl, 1 - 0.2 * smoothstep(T.zc + T.rc * 0.75, T.zc + T.rc * 1.1, a))
    pt, pz = info['pockets']
    for t0 in (pt, 2 * np.pi - pt):
        dx, dz = ang(t0) - 0.082 * k, np.maximum(pz - 0.15 * k - a, a - pz)
        at.seam(sl, np.maximum(dx, dz), 0.0016, 0.0005, z + th * 0.2)        # the sewn-on pocket
    # worn edges, the mud of the hem
    n = fbm(shape, rng, 10, 3)
    at.tint(sl, (0.55, 0.54, 0.53), 0.5 * smoothstep(0.02, 0.0, a - h0) * n * 2)
    hem = smoothstep(h0 + 0.30 * k, h0, a)
    at.dirt(sl, hem * (0.25 + 1.1 * fbm(shape, rng, 16, 4)) * 0.8, mud)
    at.dirt(sl, 0.35 * smoothstep(0.60, 0.72, fbm(shape, rng, 40, 3)), (0.33, 0.31, 0.28))
    at.folds(sl, 0.0045, 34)
    # the sleeves: a cuff, a worn elbow
    for side, u0, u1 in (('l', 0.675, 0.835), ('r', 0.84, 0.995)):
        A, end = fit.arm[side], info['sleeve'][side]['end']
        sl, b, aa = sleeve_island(at, u0, 0.005, u1, 0.60, -0.07, end)
        shape = at.cloth(sl, wool, 'twill', 3.0, 0.07, 0.0003)
        at.shade(sl, 0.93 + 0.14 * fbm(shape, rng, 3, 2))
        at.seam(sl, aa - (end - 0.075), 0.002, 0.0008, b * 0.05)
        at.seam(sl, np.abs(b - 2 * np.pi) * 0.05 + (aa > end - 0.075), 0.0018, 0.0006)
        at.shade(sl, 1 - 0.12 * (aa > end - 0.075))
        at.tint(sl, (0.52, 0.51, 0.50), 0.45 * np.exp(-((aa - A.L1) / 0.05) ** 2) * (np.cos(b - 2 * np.pi) < 0.2)
                * (0.4 + fbm(shape, rng, 8, 3)))
        at.dirt(sl, 0.5 * smoothstep(end - 0.09, end, aa) * (0.3 + fbm(shape, rng, 10, 3)), mud)
        at.folds(sl, 0.004, 26)
    # the collar, the pocket flaps
    for area, size in (((0.68, 0.615, 0.99, 0.70), (0.55, 0.10)), ((0.68, 0.895, 0.99, 0.985), (0.17, 0.055))):
        sl, s, t = at.area(*area)
        at.cloth(sl, dark if size[1] > 0.07 else wool, 'twill', 3.0, 0.07, 0.0003)
        at.stitched(sl, s, t, size, 0.007)
    # the belt and its buckle, the strap of the bag, the band, a button
    sl, s, t = at.area(0.675, 0.715, 0.995, 0.75)
    at.cloth(sl, leather, 'leather', 3.0, 0.12, 0.0003, 0.55)
    at.stitched(sl, s, t, (1.1, 0.048), 0.005)
    at.tint(sl, (0.45, 0.31, 0.19), 0.5 * smoothstep(0.004, 0.0, np.minimum(t, 1 - t) * 0.048))
    sl, s, t = at.area(0.85, 0.82, 0.905, 0.87)
    at.fill(sl, (0.66, 0.53, 0.27), 0.42, 1.0, 0.08, 6)
    inner = np.maximum(np.abs(s - 0.5) / 0.5, np.abs(t - 0.5) / 0.5)
    at.shade(sl, 1 - 0.55 * smoothstep(0.62, 0.5, inner) * smoothstep(0.1, 0.16, np.abs(s - 0.5)))
    at.raise_(sl, smoothstep(0.5, 0.62, inner), 0.001)
    sl, s, t = at.area(0.675, 0.765, 0.995, 0.795)
    at.cloth(sl, (0.40, 0.38, 0.27), 'plain', 2.0, 0.14, 0.0004)
    at.stitched(sl, s, t, (1.3, 0.038), 0.005)
    sl, s, t = at.area(0.68, 0.815, 0.83, 0.875)
    at.cloth(sl, (0.90, 0.89, 0.85), 'plain', 2.0, 0.04, 0.0003, 0.85)        # plain white: no sign on it
    at.stitched(sl, s, t, (0.40, 0.085), 0.006)
    at.dirt(sl, 0.3 * smoothstep(0.55, 0.7, fbm(at.c[sl].shape[:2], rng, 12, 3)), (0.62, 0.58, 0.50))
    sl, s, t = at.area(0.925, 0.815, 0.985, 0.875)
    r = np.hypot(s - 0.5, t - 0.5) * 2
    at.fill(sl, (0.13, 0.11, 0.10), 0.4, 0.0, 0.1, 5)
    at.raise_(sl, smoothstep(0.55, 0.75, r) * smoothstep(1.0, 0.85, r), 0.0012)
    for du, dv in ((-0.14, -0.14), (0.14, -0.14), (-0.14, 0.14), (0.14, 0.14)):
        at.shade(sl, 1 - 0.8 * smoothstep(0.1, 0.06, np.hypot(s - 0.5 - du, t - 0.5 - dv)))
    return at.maps()


def paint_poacher(fit, info, rng):
    T, k = fit.torso, fit.k
    olive, brown, straw, dark = (0.30, 0.33, 0.17), (0.33, 0.25, 0.15), (0.63, 0.56, 0.33), (0.15, 0.18, 0.10)
    at = Atlas(rng, olive)

    def camo(sl, net=True):
        shape = at.cloth(sl, (0.5, 0.5, 0.5), 'burlap', 3.0, 0.12, 0.0005, 0.96)
        w = at.c[sl][..., :1] * 2
        c = np.tile(srgb(*olive), shape + (1,))
        c = mix(c, brown, smoothstep(0.50, 0.55, fbm(shape, rng, 30, 3)))
        c = mix(c, straw, smoothstep(0.57, 0.61, fbm(shape, rng, 22, 3)))
        c = mix(c, dark, smoothstep(0.60, 0.64, fbm(shape, rng, 15, 3)))
        at.c[sl] = np.clip(c * w, 0, 1)
        if net:                  # a net of 35 mm meshes sewn on, in places
            yy, xx = at.grid(sl)
            p, q = (xx + yy) % 14, (xx - yy) % 14
            line = np.exp(-(np.minimum(np.minimum(p, 14 - p), np.minimum(q, 14 - q)) / 0.9) ** 2)
            line = line * smoothstep(0.42, 0.52, fbm(shape, rng, 44, 2))
            at.tint(sl, (0.10, 0.11, 0.07), 0.75 * line)
            at.raise_(sl, line, 0.0009)
        tear = smoothstep(0.74, 0.78, fbm(shape, rng, 7, 3))          # threads and holes
        at.tint(sl, (0.07, 0.07, 0.05), 0.8 * tear)
        at.raise_(sl, tear, -0.001)
        at.o[sl] *= 1 - 0.5 * tear
        return shape

    h0 = info['h0']
    sl, th, a, P = torso_island(at, fit, info, 0.005, 0.005, 0.70, 0.78, h0 - 0.09, fit.top)
    shape = camo(sl)
    edge = np.minimum(front_edge(fit, info, th, a), info['dist'](P))
    at.tint(sl, (0.50, 0.46, 0.30), 0.6 * smoothstep(0.02, 0.0, edge) * fbm(shape, rng, 5, 2) * 1.6)      # frayed
    at.dirt(sl, smoothstep(h0 + 0.22 * k, h0 - 0.05, a) * (0.2 + 1.1 * fbm(shape, rng, 14, 3)) * 0.75, (0.24, 0.20, 0.14))
    at.folds(sl, 0.005, 26)
    end = 0.78 * fit.arm['l'].L1
    for u0, u1 in ((0.71, 0.85), (0.855, 0.995)):
        sl, b, aa = sleeve_island(at, u0, 0.005, u1, 0.30, -0.07, end + 0.05)
        shape = camo(sl)
        at.tint(sl, (0.50, 0.46, 0.30), 0.5 * smoothstep(end - 0.04, end + 0.02, aa) * fbm(shape, rng, 5, 2) * 1.6)
        at.folds(sl, 0.004, 22)
    sl, s, t = at.area(0.71, 0.315, 0.995, 0.45)
    camo(sl, False)
    at.shade(sl, 0.62 + 0.38 * smoothstep(0.0, 0.5, np.minimum(t, 1 - t)))        # the hollow of the hood
    at.seam(sl, (s - 0.5) * 0.6, 0.002, 0.0008)
    at.folds(sl, 0.005, 18)
    # the strips: seven kinds, frayed at the sides and at the tip
    for i, colour in enumerate((olive, straw, brown, dark, (0.42, 0.40, 0.22), (0.52, 0.44, 0.27), (0.22, 0.27, 0.14))):
        u0 = 0.008 + i * 0.099
        sl, s, t = at.area(u0, 0.81, u0 + 0.085, 0.99, 3)
        shape = at.cloth(sl, colour, 'burlap', 2.0, 0.16, 0.0005, 0.96)
        yy, xx = at.grid(sl)
        at.shade(sl, 1 + 0.12 * np.sin(xx * 2 * np.pi / 2.7 + 3 * fbm(shape, rng, 9, 2)))
        side = np.minimum(s, 1 - s)
        fray = smoothstep(0.22, 0.0, side) * (0.3 + 1.2 * fbm(shape, rng, 4, 2)) + smoothstep(0.35, 0.0, t) * 0.5
        at.shade(sl, 1 - 0.55 * np.clip(fray, 0, 1))
        at.shade(sl, 0.75 + 0.25 * smoothstep(1.0, 0.8, t))            # in the shade of the cloth at its root
        if i % 3 == 1:
            at.tint(sl, dark, 0.6 * smoothstep(0.52, 0.56, fbm(shape, rng, 10, 2)))
    # a twig of fir, a blade of dry grass
    sl, s, t = at.area(0.70, 0.80, 0.79, 0.99, 2)
    c = np.abs(s - 0.5)
    needles = 0.5 + 0.5 * np.sin((t - 1.1 * c) * 95)
    at.fill(sl, (0.08, 0.17, 0.08), 0.7, 0.0, 0.1, 6)
    at.c[sl] = mix(at.c[sl], (0.20, 0.34, 0.15), 0.8 * needles * smoothstep(0.03, 0.1, c))
    at.c[sl] = mix(at.c[sl], (0.26, 0.17, 0.10), smoothstep(0.06, 0.03, c))
    at.raise_(sl, needles, 0.0006)
    sl, s, t = at.area(0.80, 0.80, 0.84, 0.99, 2)
    yy, xx = at.grid(sl)
    at.fill(sl, (0.70, 0.62, 0.36), 0.8, 0.0, 0.12, 6)
    at.shade(sl, 0.85 + 0.15 * np.sin(xx * 2 * np.pi / 3.0))
    at.shade(sl, 0.8 + 0.2 * t)
    return at.maps()


def paint_electrician(fit, info, rng):
    rubber, leather, steel, rust = (0.045, 0.045, 0.05), (0.31, 0.19, 0.10), (0.36, 0.35, 0.34), (0.36, 0.19, 0.09)
    at = Atlas(rng, rubber)
    at.r[:] = 0.5

    def hide(area, size, colour=leather, inset=0.005):
        sl, s, t = at.area(*area)
        shape = at.cloth(sl, colour, 'leather', 3.0, 0.14, 0.0004, 0.6)
        d = at.stitched(sl, s, t, size, inset)
        at.tint(sl, (0.50, 0.35, 0.21), 0.55 * smoothstep(0.004, 0.0, d) * (0.5 + fbm(shape, rng, 5, 2)))      # worn edges
        at.tint(sl, (0.13, 0.08, 0.05), 0.5 * smoothstep(0.55, 0.68, fbm(shape, rng, 14, 3)))
        return sl, s, t

    def iron(area, tread=False):
        sl, s, t = at.area(*area)
        shape = at.c[sl].shape[:2]
        n = at.fill(sl, steel, 0.45, 1.0, 0.12, 8)
        r = smoothstep(0.50, 0.62, fbm(shape, rng, 12, 4))
        at.tint(sl, rust, 0.85 * r)
        at.r[sl] += 0.4 * r
        at.m[sl] -= 0.7 * r
        at.raise_(sl, r, 0.0003)
        at.tint(sl, (0.62, 0.62, 0.62), 0.5 * smoothstep(0.12, 0.0, np.minimum(t, 1 - t)) * (1 - r))      # bright edges
        if tread:
            yy, xx = at.grid(sl)
            p, q = (xx + yy) % 8, (xx - yy) % 8
            line = np.exp(-(np.minimum(np.minimum(p, 8 - p), np.minimum(q, 8 - q)) / 0.9) ** 2)
            at.raise_(sl, line, 0.0012)
            at.shade(sl, 1 - 0.3 * line)
        return sl

    # the turns of the cable: black rubber, dusty, a print each half metre
    for i in range(7):
        v0 = 0.56 + i * 0.046
        sl, s, t = at.area(0.01, v0, 0.99, v0 + 0.04, 1)
        shape = at.c[sl].shape[:2]
        at.fill(sl, srgb(*rubber) * (0.85 + 0.3 * rng.random()), 0.42, 0.0, 0.25, 30)
        dust = smoothstep(0.45, 0.75, fbm((shape[0], shape[1] // 8 + 1), rng, 10, 3)).repeat(8, 1)[:, :shape[1]]
        at.tint(sl, (0.27, 0.25, 0.23), 0.28 * dust)
        at.tint(sl, (0.20, 0.20, 0.21), 0.5 * np.exp(-((t - 0.5) / 0.12) ** 2))                            # a sheen
        mark = (np.abs(t - 0.28) < 0.09) & (((s * 30 + i * 0.37) % 1) < 0.22) & (np.sin(s * 2400) > -0.3)
        at.tint(sl, (0.55, 0.55, 0.52), 0.55 * mark)
        at.r[sl] += 0.3 * dust
    sl, s, t = at.area(0.01, 0.972, 0.2, 0.993, 1)
    at.cloth(sl, (0.72, 0.70, 0.64), 'plain', 2.0, 0.1, 0.0003, 0.8)            # cloth tape round the bundle
    # the belt with its holes, the buckle
    sl, s, t = hide((0.01, 0.905, 0.99, 0.955), (1.1, 0.048))
    for u in np.arange(0.02, 0.12, 0.018):
        for c in (u, 1 - u):
            hole = smoothstep(0.0045, 0.003, np.hypot((s - c) * 1.1, (t - 0.5) * 0.048))
            at.shade(sl, 1 - 0.85 * hole)
            at.raise_(sl, hole, -0.001)
    sl, s, t = at.area(0.34, 0.07, 0.48, 0.26)
    at.fill(sl, (0.60, 0.60, 0.58), 0.38, 1.0, 0.08, 6)
    inner = np.maximum(np.abs(s - 0.5), np.abs(t - 0.5)) * 2
    at.shade(sl, 1 - 0.6 * smoothstep(0.66, 0.56, inner) * smoothstep(0.05, 0.1, np.abs(s - 0.5)))
    at.raise_(sl, smoothstep(0.56, 0.66, inner), 0.0012)
    # the pouch, the handles of the pliers, the roll of tape, the straps
    sl, s, t = hide((0.03, 0.32, 0.28, 0.50), (0.09, 0.13), (0.25, 0.15, 0.08), 0.007)
    for cu, cv in ((0.1, 0.1), (0.9, 0.1), (0.1, 0.9), (0.9, 0.9)):
        rivet = smoothstep(0.05, 0.035, np.hypot(s - cu, (t - cv) * 1.4))
        at.c[sl] = mix(at.c[sl], (0.62, 0.60, 0.55), rivet)
        at.m[sl] = np.maximum(at.m[sl], rivet)
        at.raise_(sl, rivet, 0.001)
    for u, colour in ((0.33, (0.66, 0.10, 0.07)), (0.37, (0.66, 0.10, 0.07))):
        sl, s, t = at.area(u, 0.31, u + 0.03, 0.51, 1)
        at.fill(sl, colour, 0.5, 0.0, 0.1, 8)
        rib = 0.5 + 0.5 * np.sin(t * 2 * np.pi * 22)
        at.shade(sl, 0.8 + 0.2 * rib)
        at.raise_(sl, rib, 0.0005)
        at.tint(sl, (0.12, 0.10, 0.09), 0.7 * smoothstep(0.1, 0.0, t))            # the steel at the joint
    sl, s, t = at.area(0.53, 0.06, 0.69, 0.27)
    yy, xx = at.grid(sl)
    at.fill(sl, (0.09, 0.17, 0.46), 0.33, 0.0, 0.08, 10)
    at.shade(sl, 0.9 + 0.1 * np.sin(yy * 2 * np.pi / 3.1))
    hide((0.01, 0.06, 0.30, 0.14), (0.26, 0.024))
    hide((0.01, 0.19, 0.07, 0.28), (0.012, 0.06), inset=0.003)
    # the climbing irons: the sickle, its spike, the plate for the boot
    iron((0.43, 0.31, 0.99, 0.37))
    iron((0.43, 0.385, 0.49, 0.51))
    iron((0.50, 0.39, 0.99, 0.51), True)
    return at.maps()


PAINT = dict(walker=paint_walker, electrician=paint_electrician, poacher=paint_poacher, feldsher=paint_feldsher)


# ------------------------------------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bodies', default='m,f')
    ap.add_argument('--jobs', default=','.join(JOBS))
    ap.add_argument('--looks', default='')
    ap.add_argument('--no-sheets', action='store_true')
    ap.add_argument('--soft', action='store_true')
    ap.add_argument('--no-export', action='store_true')
    ap.add_argument('--no-check', action='store_true')
    ap.add_argument('--frames', type=int, default=FRAMES, help='frames of each clip in the check')
    ap.add_argument('--samples', type=int, default=24)
    ap.add_argument('--px', type=int, default=300)
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ([] if bpy else sys.argv[1:])
    args = ap.parse_args(argv)
    jobs = [j for j in JOBS if j in args.jobs.split(',')]
    soft = args.soft or not bpy
    (OUT / 'tex').mkdir(exist_ok=True)
    bodies, made, bad, lines = {}, {}, [], []

    def say(text):
        log(text)
        lines.append(text)

    for sex in args.bodies.split(','):
        body = bodies[sex] = Body(sex)
        fit = Fit(body)
        sk = Skinner(body)
        rest = [solid_surface(body, i) for i in body.looks]
        log(f'{sex}: height {body.H:.3f}, looks {list(body.looks)}, envelopes ready')
        made[sex] = {}
        for job in jobs:
            seed = sum(map(ord, sex + job))
            g, info = MAKE[job](fit, np.random.default_rng(seed))
            moved = settle(body, rest, g, 0.004)
            g['J'], g['W'] = skin_weights(body, sk, g)
            g['N'] = vertex_normals(g['P'], g['F'], g['grp'] >= 0)
            g['T'] = tangents(g['P'], g['N'], g['UV'], g['F'])
            tex = PAINT[job](fit, info, np.random.default_rng(seed + 1))
            g['tex'] = tex
            g['files'] = {}
            for key, img in tex.items():
                g['files'][key] = OUT / 'tex' / f'{sex}_{job}_{key}.png'
                g['png_' + key] = png_bytes(img)
                g['files'][key].write_bytes(g['png_' + key])
            n = len(g['F'])
            note = ', '.join(f'{k} {v:.3f}' if isinstance(v, float) else f'{k} {v}' for k, v in info.items()
                             if k in ('strips', 'coil_across'))
            say(f'{sex}_{job}: {n} triangles of {JOBS[job]}, {len(g["P"])} vertices, moved out by up to '
                f'{moved * 1000:.0f} mm, bones of a vertex {int((g["W"] > 0).sum(1).max())}' + (', ' + note if note else ''))
            if n > JOBS[job]:
                bad.append(f'{sex}_{job} has {n} triangles')
            if not (np.abs(g['W'].sum(1) - 1) < 1e-6).all() or (g['W'].max(1) <= 0).any():
                bad.append(f'{sex}_{job} has vertices without weights')
            made[sex][job] = g
        if not args.no_check:
            bad += check(body, rest, made[sex], say, args.frames)
        if not args.no_sheets:
            own = [int(x) for x in args.looks.split(',') if x and int(x) in body.looks]
            looks = own or {'m': [0, 10], 'f': [5, 9]}[sex]
            for job in jobs:
                g = made[sex][job]
                rows = [figures(body, lk, r == len(looks) - 1, g) for r, lk in enumerate(looks)]
                path = OUT / f'{sex}_{job}{"_soft" if soft else ""}.png'
                if soft:
                    soft_sheet(path, rows, g, g['tex'], args.px)
                else:
                    blender_sheet(path, rows, g, g['files'], args.px, args.samples)
                log(f'sheet {path} (looks {looks}, the second one with the plate carrier)')
    if not args.no_export and set(jobs) == set(JOBS) and set(bodies) == {'m', 'f'}:
        w = GlbWriter()
        for sex, body in bodies.items():
            holder, skin = w.armature(body)
            for job in jobs:
                g = made[sex][job]
                w.garment(holder, skin, f'{sex}_{job}', g, {k: g['png_' + k] for k in ('color', 'normal', 'orm')})
        w.write(DEST)
        verify(DEST, bodies, made)
        say(f'{DEST.relative_to(ROOT)}: {DEST.stat().st_size / 1e6:.1f} MB')
    (OUT / 'report.txt').write_text('\n'.join(lines + bad) + '\n')
    if bad:
        raise SystemExit('FAILED: ' + '; '.join(bad))
    log('all checks passed')


if __name__ == '__main__':
    main()
