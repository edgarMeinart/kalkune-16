"""Build the sacks of the sandbag walls (Kalkune #123): data/glb/sacks.glb, then tools/pack_glb.sh sacks.glb.

Run headless (it does not touch the house scene or the Blender preferences):
    blender -b --factory-startup --python-exit-code 1 -P blender/build_sacks.py -- [options]

    --prices <data/prices.json of kalkune-16-server>   compares PIECES with the pieces of the server
    --shots <directory>      pictures of the meshes and of a test wall of 24 sacks
    --cloth <file.npz>       takes the cloth from this file; without the file it simulates (4 min) and writes it
    --blend <file.blend>     saves the meshes of the GLB (for the QA scripts)

It prints a table of all meshes (triangles, box, open edges) and the change of the outline between the levels 0 and 1, and
ends with 1 when a number is outside of its limit.

Conventions: metres. The code works in Blender axes (+Z up); the GLB has the axes of the game: game (x, y, z) = Blender
(x, z, -y). The origin is the middle of the bottom, the long side is x. The front of a piece is -z of the game = +y here.

Meshes of the GLB (each a node with the name of its mesh):
    sack_a_0, sack_a_1       the flat sack, level 0 and 1; also sack_b (a tied ear at +x), sack_c (its end at +x hangs
                             down by 25 degrees), sack_torn (half empty, sand in a tear)
    far_<piece>_<stage>      level 2 of a whole piece: straight, corner, low, embrasure; stage 0 whole, 1 torn, 2 half,
                             3 stump, 4 heap (the server has no height for the heap: it stops nobody)
Materials: sack_near (512 px), sack_far (256 px): colour, normal, and hollow / roughness / wear in red / green / blue.

A sack is two sheets of cloth on one grid (u along x, v across), sewn at their border. The simulation fills them with sand
between two plates. The low meshes take their points from the same grid, so u and v are their UV without a stretch.
Cloth and sand: data/polyhaven (hessian_230, gravelly_sand; CC0).
"""
import argparse, json, math, os, sys, time
import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HAVEN = os.path.join(ROOT, 'data', 'polyhaven', 'textures')
OUT = os.path.join(ROOT, 'data', 'glb', 'sacks.glb')

# The pieces as in data/prices.json of the server (`walls`); the legs are in the axes of the game (x, z).
PIECES = {
    'straight': dict(sacks=24, height=1.10, legs=[[-1, 0, 1, 0]]),
    'corner': dict(sacks=18, height=1.10, legs=[[0, 0, -0.53, 0.53], [0, 0, 0.53, 0.53]]),
    'low': dict(sacks=12, height=0.55, legs=[[-1, 0, 1, 0]]),
    'embrasure': dict(sacks=30, height=1.45, legs=[[-1, 0, 1, 0]], slot=[0.5, 0.72, 1.26]),
}
STAGES = [1.0, 1.0, 0.67, 0.35]        # the part of the height that stands; then the heap
HEAP = 0.20
STEP, LAYER = 0.50, 0.18               # from sack to sack, from row to row
LIMITS = (420, 120, 90)                # triangles of the levels
BOX = {'sack_a': (0.54, 0.32, 0.20), 'sack_b': (0.60, 0.32, 0.20), 'sack_torn': (None, None, 0.11)}
EAR, BEND = 0.06, 25.0
NEAR, FAR = 512, 256
W, L = 0.46, 0.67                      # a sheet
NECK, TIED = 0.74, 0.805               # the cord and the length of the sheet of sack_b
PX_12M = 2 * 12 * math.tan(math.radians(36)) / 1080      # m of a pixel at 12 m: 72 degrees upright, 1080 lines

# The places in the near texture: x, y (from below), width, height in px. S3 lies on its side.
S1, S2, S3 = (2, 2, 296, 208), (2, 214, 296, 208), (302, 2, 208, 296)
E1, E2, SAND = (302, 302, 208, 102), (302, 408, 208, 102), (2, 426, 296, 84)


def lerp(a, b, t):
    return a + (b - a) * t


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def blur(a, n=1):
    """Binomial filter on the first two axes; the border stays."""
    for _ in range(n):
        for ax in (0, 1):
            b = np.moveaxis(a, ax, 0).copy()
            b[1:-1] = (b[:-2] + 2 * b[1:-1] + b[2:]) / 4
            a = np.moveaxis(b, 0, ax)
    return a


def field(rng, shape, cells):
    """Smooth noise of about -1..1 with `cells` waves along each axis."""
    nx, ny = shape
    x, y = np.linspace(0, 1, nx)[:, None], np.linspace(0, 1, ny)[None]
    out = np.zeros(shape)
    for _ in range(14):
        k = rng.normal(size=2) * cells
        out += np.sin(2 * math.pi * (k[0] * x + k[1] * y) + rng.uniform(0, 6.283))
    return out / 14 ** 0.5 * 1.2


# ----------------------------------------------------------------------------- the cloth

def fill(seed, length, volume, box, neck=None, steps=420, weight=0.0, seam=0.085):
    """Two sheets `length` x W with sand of the volume `volume` in the place that its neighbours in a wall leave to a sack: the
    floor, a plate from above and four sides come together to `box` (x, y, z). `neck` = m from the start: there a cord closes the sack. Returns the points (upper, lower) [u, v, 3]."""
    rng = np.random.default_rng(seed)
    nu, nv = round(length / 0.005), round(W / 0.005)
    u, v = np.linspace(0, length, nu + 1), np.linspace(0, W, nv + 1)
    X, Y = np.meshgrid(u - length / 2, v - W / 2, indexing='ij')
    dome = np.sin(np.pi * np.clip(u / (neck or length), 0, 1))[:, None] * np.sin(np.pi * v / W)[None]
    P = np.stack([np.stack([X, Y, 0.06 + s * (0.012 * dome + 0.0015 * field(rng, X.shape, 7) * dome)], -1) for s in (1, -1)])
    P = P.astype(np.float32)
    Q = P.copy()
    # the cloth is not equal everywhere: so no two folds are
    rest = 1 + 0.03 * np.stack([field(rng, X.shape, 4.5) for _ in range(2)])
    lump = 1 + 0.25 * np.stack([field(rng, X.shape, 2.2) for _ in range(2)])
    du, dv = length / nu, W / nv
    links = []                                               # (first, second, length, stiffness), no point twice in one
    for (a, b), size, stiff in (((1, 0), du, 1.0), ((0, 1), dv, 1.0), ((1, 1), math.hypot(du, dv), 0.35), ((1, -1), math.hypot(du, dv), 0.35), ((3, 0), 3 * du, 0.10), ((0, 3), 3 * dv, 0.10)):
        ax, step = (0, a) if a else (1, b)
        for k in range(2 * step):
            i, j = np.arange(0, nu + 1 - a), np.arange(max(0, -b), nv + 1 - max(0, b))
            if ax == 0:
                i = i[(i % (2 * step)) == k]
            else:
                j = j[(j % (2 * step)) == k]
            if len(i) and len(j):
                I, J = np.ix_(i, j)
                links.append(((slice(None), I, J), (slice(None), I + a, J + b), size, stiff))
    k = round(neck / du) if neck else nu + 1
    phi = np.pi * v / W
    side = np.array([1, -1])[:, None, None]
    faces = slice(0, min(k, nu))
    for n in range(steps):
        t = n / steps
        near = smooth(0.1, 0.6, t)
        plate, end, flank = lerp(0.34, box[2], near), lerp(length / 2, box[0] / 2, near), lerp(W / 2, box[1] / 2, near)
        a, b = P[:, 1:, 1:] - P[:, :-1, :-1], P[:, :-1, 1:] - P[:, 1:, :-1]
        N = np.cross(a, b) / 2 * side[..., None]                # out, its length is the area of the field
        mid = (P[:, 1:, 1:] + P[:, :-1, :-1]) / 2
        now = max((mid[:, faces] * N[:, faces]).sum() / 3, 1e-4)
        press = np.clip(volume / now - 1, -0.3, 1.0) * 300 + weight * np.maximum(0.0, plate - mid[..., 2])
        press *= lump[:, :-1, :-1]
        press[:, k:] = 0
        F = np.zeros_like(P)
        f = N * press[..., None] / 4
        for s in (np.s_[:, 1:, 1:], np.s_[:, :-1, :-1], np.s_[:, 1:, :-1], np.s_[:, :-1, 1:]):
            F[s] += f
        acc = F / (du * dv) * 0.9
        acc[..., 2] -= 1.5
        move = (P - Q) * 0.965
        Q = P.copy()
        P = P + np.clip(move + acc * 0.004 ** 2 * 6, -0.003, 0.003)
        for _ in range(14):
            for first, second, size, stiff in links:
                d = P[second] - P[first]
                l = np.sqrt(np.einsum('...i,...i', d, d))[..., None]
                want = size * (rest[first] + rest[second])[..., None] / 2
                d *= stiff * 0.5 * (l - want) / np.maximum(l, 1e-9)
                P[first] += d
                P[second] -= d
            for s in (np.s_[0], np.s_[-1], np.s_[:, 0], np.s_[:, -1]):      # the seam
                P[0][s] = P[1][s] = (P[0][s] + P[1][s]) / 2 * (1, 1, 0.98) + (0, 0, 0.02 * seam)
            if neck:
                r = lerp(0.12, 0.016, smooth(0.0, 0.5, t)) * (1 + 0.28 * np.cos(13 * phi))
                x = P[:, k, :, 0].mean()
                z = 0.095
                for q, s in enumerate((1, -1)):
                    ring = np.stack([np.full(nv + 1, x), -np.cos(phi) * r, z + s * np.sin(phi) * r], -1)
                    P[q, k] = lerp(P[q, k], ring, 0.5)
            low = P[..., 2] < 0
            high = P[..., 2] > plate
            P[..., 2] = np.clip(P[..., 2], 0, plate)
            # the neighbours are round too: they leave most room at half the height
            room = 1 - 0.24 * np.abs(P[..., 2] / plate * 2 - 0.95) ** 3
            P[..., 1] = np.clip(P[..., 1], -flank * room, flank * room)
            P[..., 0] = np.clip(P[..., 0], -end * room, 9 if neck else end * room)
            grip = (low | high)[..., None]
            Q[..., :2] = np.where(grip, lerp(Q[..., :2], P[..., :2], 0.25), Q[..., :2])
    P = np.stack([blur(P[0], 1), blur(P[1], 1)])
    if neck:                                                    # the ear: the pleats open behind the cord
        d = (u[k:] - u[k])[:, None]
        x0 = P[:, k, :, 0].mean()
        wide, thick = 0.016 + 1.05 * d, 0.016 + 0.20 * d
        pleat = 1 + (0.28 + 2.0 * d) * np.cos(13 * phi)[None]
        for q, s in enumerate((1, -1)):
            P[q, k:, :, 0] = x0 + d * (0.97 - 0.10 * np.cos(2 * phi)[None])
            P[q, k:, :, 1] = -np.cos(phi)[None] * wide * lerp(1, pleat, 0.25)
            P[q, k:, :, 2] = 0.095 - 0.35 * d + s * np.sin(phi)[None] * thick * pleat
            P[q, -1, :, 2] = 0.095 - 0.35 * d[-1] + 0.006 * np.sin(13 * phi)
    return P


def inward(P):
    """The triangles of the grid that look into the sack: [sheet, u, v, 2]."""
    x = np.clip(P[..., 0], P[..., 0].min() + 0.14, P[..., 0].max() - 0.14)
    a, b, c, d = P[:, :-1, :-1], P[:, 1:, :-1], P[:, 1:, 1:], P[:, :-1, 1:]
    side = np.array([1, -1])[:, None, None]
    out = P.copy()
    out[..., 0] -= x
    out[..., 1] *= 0.6
    out[..., 2] -= P[..., 2].max() / 2
    out = unit((out[:, :-1, :-1] + out[:, 1:, :-1] + out[:, 1:, 1:] + out[:, :-1, 1:]) / 4)
    faces = np.stack([np.cross(p - a, q - a) for p, q in ((b, c), (c, d), (b, d))] + [np.cross(c - b, d - b)], -1) * side[..., None, None]
    bad = np.einsum('...ik,...i->...k', faces, out) < 1e-7
    for i, j in ((0, 0), (0, -1), (-1, 0), (-1, -1)):            # at a corner the line goes into it (sheet_faces)
        bad[:, i, j, 2:] &= i != j
        bad[:, i, j, :2] &= i == j
    return bad.any(-1)


def untuck(P, until):
    """The corners of a sack are tucked in. A light mesh cannot fold there: its points go out until each face looks out."""
    n, m = P.shape[1:3]
    for _ in range(200):
        bad = inward(P)
        if until:                 # the pleats behind the cord stay
            bad[:, until:] = False
        if not bad.any():
            break
        move = np.zeros((2, n, m), bool)
        for s in (np.s_[:, 1:, 1:], np.s_[:, :-1, :-1], np.s_[:, 1:, :-1], np.s_[:, :-1, 1:]):
            move[s] |= bad
        total, count = np.zeros_like(P), np.zeros((2, n, m, 1))
        for (s, t) in ((np.s_[:, 1:], np.s_[:, :-1]), (np.s_[:, :, 1:], np.s_[:, :, :-1])):
            total[s] += P[t]
            count[s] += 1
            total[t] += P[s]
            count[t] += 1
        for s in (np.s_[0], np.s_[-1], np.s_[:, 0], np.s_[:, -1]):      # the border has neighbours on both sheets
            both, k = total[0][s] + total[1][s], count[0][s] + count[1][s]
            total[0][s] = total[1][s] = both
            count[0][s] = count[1][s] = k
            either = move[0][s] | move[1][s]
            move[0][s] = move[1][s] = either
        P = np.where(move[..., None], lerp(P, total / count, 0.35), P)
    return P


class Sack:
    """A high model on its grid, and the lines of its low meshes."""

    def __init__(self, P, length, cols, rows, rects, turned=False):
        self.P, self.length = P, length
        self.cols, self.rows = cols, rows                        # for each level: m along u, m along v
        self.rects = rects                                       # (u from, u to, place of the upper, of the lower sheet)
        self.turned = turned
        self.u, self.v = np.linspace(0, length, P.shape[1]), np.linspace(0, W, P.shape[2])
        self.slit = self.neck = None

    def low(self, level):
        """The points (2, cols, rows, 3) of a level: the nearest ones by least squares, of level 0 to the
        cloth and of level 1 to level 0: so the outline stays at the switch."""
        cu, cv = np.array(self.cols[level]), np.array(self.rows[level])
        n, m = len(cu), len(cv)

        def hat(x, knots):
            return np.stack([np.interp(x, knots, np.eye(len(knots))[i]) for i in range(len(knots))], 1)
        Bu, Bv = hat(self.u, cu), hat(self.v, cv)
        inner = np.zeros((n, m), bool)
        inner[1:-1, 1:-1] = True
        lower = np.arange(n * m).reshape(n, m)
        lower[inner] = n * m + np.arange(inner.sum())
        count = n * m + inner.sum()
        full = np.einsum('ai,bj->abij', Bu[::2], Bv[::2]).reshape(-1, n * m)
        A = np.zeros((2 * len(full), count))
        A[:len(full), :n * m] = full
        for c, to in enumerate(lower.ravel()):
            A[len(full):, to] += full[:, c]
        if level:
            Cu, Cv = hat(self.u, np.array(self.cols[0])), hat(self.v, np.array(self.rows[0]))
            goal = np.einsum('ai,bj,qijk->qabk', Cu, Cv, self.low(0))
        else:
            goal = self.P
        rhs = goal[:, ::2, ::2].reshape(-1, 3)
        x = np.linalg.lstsq(A, rhs, rcond=None)[0]
        P = np.stack([x[:n * m].reshape(n, m, 3), x[lower]])
        P = np.clip(P, goal.min((0, 1, 2)), goal.max((0, 1, 2)))
        return untuck(P, int(np.searchsorted(cu, self.neck - 0.02)) if self.neck else None)

    def uv(self, sheet, u, v):
        """The place in the texture (0..1) of the point (u, v) in metres of a sheet, for a field between u and v."""
        mid = np.mean(u)
        for a, b, *places in self.rects:
            if a <= mid <= b:
                break
        x, y, w, h = places[sheet]
        s, t = (np.asarray(u) - a) / (b - a), np.asarray(v) / W
        if self.turned:
            s, t = 1 - s, 1 - t
        if sheet:                                                # seen from below: the other way round
            t = 1 - t
        if places[sheet] in (S3, E1, E2):
            s, t = 1 - t, s
        return np.stack([(x + s * w) / NEAR, (y + t * h) / NEAR], -1)


def normals_of(verts, tris):
    v = np.asarray(verts)
    n = np.zeros_like(v)
    f = np.cross(v[tris[:, 1]] - v[tris[:, 0]], v[tris[:, 2]] - v[tris[:, 0]])
    for i in range(3):
        np.add.at(n, tris[:, i], f)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def new_mesh(name, verts, faces, uvs, material, normals=None):
    """`uvs` for each corner of the faces."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, p)) for p in verts], [], [tuple(map(int, f)) for f in faces])
    layer = me.uv_layers.new(name='UVMap')
    layer.data.foreach_set('uv', np.asarray([q for f in uvs for q in f], np.float32).ravel())
    me.materials.append(material)
    me.shade_smooth()
    if normals is not None:
        me.normals_split_custom_set_from_vertices([tuple(map(float, n)) for n in normals])
    me.validate()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def sheet_faces(sack, points, cu, cv, slit=None):
    """The faces of the two sheets: verts, faces, uvs, params. `slit` = (row, first column, last column): the upper sheet is
    open there; the second lip gets points of its own."""
    n, m = len(cu), len(cv)
    index = np.zeros((2, n, m), int)
    verts, params, faces, uvs = [], [], [], []
    for q in range(2):
        for i in range(n):
            for j in range(m):
                if q and (i in (0, n - 1) or j in (0, m - 1)):
                    index[q, i, j] = index[0, i, j]
                else:
                    index[q, i, j] = len(verts)
                    verts.append(points[q, i, j])
                    params.append((q, cu[i], cv[j], 0))
    lip = {}
    if slit:
        row, a, b = slit
        for i in range(a + 1, b):
            lip[i] = len(verts)
            verts.append(points[0, i, row])
            params.append((0, cu[i], cv[row], 1))
            q = params[index[0, i, row]]
            params[index[0, i, row]] = (*q[:3], -1)
    for q in range(2):
        for i in range(n - 1):
            for j in range(m - 1):
                c = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                if q:
                    c.reverse()
                f = [lip[x] if slit and not q and y == slit[0] and j == slit[0] and x in lip else index[q, x, y] for x, y in c]
                # the shorter diagonal, so that a fold is no saw
                p = [verts[x] for x in f]
                order = (0, 1, 2, 3) if np.linalg.norm(p[0] - p[2]) <= np.linalg.norm(p[1] - p[3]) else (1, 2, 3, 0)
                if i in (0, n - 2) and j in (0, m - 2):          # at a corner the line goes into it: else both sheets have the same face
                    order = (0, 1, 2, 3) if (i == 0) == (j == 0) else (1, 2, 3, 0)
                f, c = [f[k] for k in order], [c[k] for k in order]
                uu, vv = [cu[x] for x, _ in c], [cv[y] for _, y in c]
                uv = sack.uv(q, uu, vv)
                for t in ((0, 1, 2), (0, 2, 3)):
                    faces.append([f[k] for k in t])
                    uvs.append([uv[k] for k in t])
    return np.array(verts), faces, uvs, params


# the tear of sack_torn: from, to along u, its place on v (m)
TEAR = (0.26, 0.41, 0.155)


def open_tear(P, u, v, side):
    """Moves points of the upper sheet (their places u, v; `side` -1 or 1 at the lips, else 0) away from the tear."""
    a, b, row = TEAR
    along = np.clip((u - a) / (b - a), 0, 1)
    wide = 0.030 * np.sin(np.pi * along) ** 0.7 * (1 + 0.22 * np.sin(11 * along + 1))
    d = v - row
    s = np.where(side != 0, side, np.sign(d))
    near = np.exp(-(d / 0.045) ** 2)
    out = P.copy()
    out[..., 1] += s * wide * near
    out[..., 2] += 0.12 * wide * np.exp(-(d / 0.018) ** 2) - 0.10 * wide * near
    return out


# ----------------------------------------------------------------------------- the high meshes

def high_mesh(name, sack, material, step=1):
    P = sack.P[:, ::step, ::step]
    slit = None
    if sack.slit:
        row = int(np.argmin(abs(sack.v[::step] - TEAR[2])))
        ends = [int(np.argmin(abs(sack.u[::step] - x))) for x in TEAR[:2]]
        slit = (row, *ends)
    verts, faces, uvs, params = sheet_faces(sack, P, sack.u[::step], sack.v[::step], slit)
    if slit:
        q, u, v, s = (np.array(x) for x in zip(*params))
        verts = np.where((q == 0)[:, None], open_tear(verts, u, v, s), verts)
    ob = new_mesh(name, verts, faces, uvs, material)
    if slit:
        join(ob, sand_patch(sack, material, 24, 8))
    return ob


def at_sheet(sack, u, v, level=None):
    """Points of the upper sheet before the tear: of the cloth, or of a low mesh."""
    S = blur(sack.P[0], 12) if level is None else sack.low(level)[0]
    gu, gv = (sack.u, sack.v) if level is None else (sack.cols[level], sack.rows[level])
    i, j = np.interp(u, gu, np.arange(len(gu))), np.interp(v, gv, np.arange(len(gv)))
    i0, j0 = np.minimum(i.astype(int), len(gu) - 2), np.minimum(j.astype(int), len(gv) - 2)
    a, b = (i - i0)[..., None], (j - j0)[..., None]
    return lerp(lerp(S[i0, j0], S[i0 + 1, j0], a), lerp(S[i0, j0 + 1], S[i0 + 1, j0 + 1], a), b)


def sand_patch(sack, material, n, m, level=None):
    """The sand in the tear: a strip that goes under the cloth on all sides."""
    a, b, row = TEAR
    s, t = np.meshgrid(np.linspace(-0.05, 1.05, n + 1), np.linspace(-1, 1, m + 1), indexing='ij')
    u = lerp(a, b, s)
    v = row + t * (0.016 + 0.030 * np.sin(np.pi * np.clip(s, 0, 1)))
    P = at_sheet(sack, u, v, level)
    P[..., 2] += 0.010 * (1 - t ** 2) * np.sin(np.pi * np.clip(s, 0, 1)) - 0.005 - 0.006 * t ** 2
    P[[0, -1], :, 2] = at_sheet(sack, u, v, level)[[0, -1], :, 2] - 0.0015      # it touches the cloth at its two ends
    return strip_mesh('sand', P, (s + 0.05) / 1.1, (t + 1) / 2 * 0.8 + 0.1, material)


def sand_uv(s, t):
    x, y, w, h = SAND
    return np.stack([(x + 2 + s * (w - 4)) / NEAR, (y + 2 + t * (h - 4)) / NEAR], -1)


def strip_mesh(name, P, s, t, material):
    n, m = P.shape[0] - 1, P.shape[1] - 1
    uv = sand_uv(s, t)
    faces, uvs = [], []
    for i in range(n):
        for j in range(m):
            for c in (((i, j), (i + 1, j), (i + 1, j + 1)), ((i, j), (i + 1, j + 1), (i, j + 1))):
                faces.append([x * (m + 1) + y for x, y in c])
                uvs.append([uv[x, y] for x, y in c])
    return new_mesh(name, P.reshape(-1, 3), faces, uvs, material)


def join(ob, *others):
    with bpy.context.temp_override(active_object=ob, object=ob, selected_editable_objects=[ob, *others], selected_objects=[ob, *others]):
        bpy.ops.object.join()
    return ob


# ----------------------------------------------------------------------------- the low meshes

def low_mesh(name, sack, level, material):
    cu, cv = sack.cols[level], sack.rows[level]
    points = sack.low(level)
    slit = None
    if sack.slit and level == 0:
        slit = (cv.index(TEAR[2]), cu.index(TEAR[0]), cu.index(TEAR[1]))
    verts, faces, uvs, params = sheet_faces(sack, points, cu, cv, slit)
    # all levels take the normals of level 0: the light does not jump at the switch
    grid = sack.low(0)
    gu, gv = np.array(sack.cols[0]), np.array(sack.rows[0])
    gn = grid_normals(grid)
    normals = []
    for q, u, v, _ in params:
        i, j = min(np.searchsorted(gu, u, 'right') - 1, len(gu) - 2), min(np.searchsorted(gv, v, 'right') - 1, len(gv) - 2)
        a, b = (u - gu[i]) / (gu[i + 1] - gu[i]), (v - gv[j]) / (gv[j + 1] - gv[j])
        g = gn[q]
        k = lerp(lerp(g[i, j], g[i + 1, j], a), lerp(g[i, j + 1], g[i + 1, j + 1], a), b)
        normals.append(k / max(np.linalg.norm(k), 1e-9))
    if slit:
        q, u, v, s = (np.array(x) for x in zip(*params))
        verts = np.where((q == 0)[:, None], open_tear(verts, u, v, s), verts)
    ob = new_mesh(name, verts, faces, uvs, material, normals)
    if slit:
        join(ob, sand_patch(sack, material, 5, 2, 0))
    elif sack.slit:                                              # level 1: a flat drop of sand on the closed cloth
        t = np.linspace(0, 2 * math.pi, 8, endpoint=False)
        s, w = 0.5 + 0.5 * np.cos(t), np.sin(t)
        P = at_sheet(sack, lerp(TEAR[0], TEAR[1], s), TEAR[2] + 0.024 * w, 1)
        mid = at_sheet(sack, np.array([(TEAR[0] + TEAR[1]) / 2]), np.array([TEAR[2]]), 1)
        P[:, 2] -= 0.003
        mid[:, 2] += 0.014
        uv = np.concatenate([sand_uv(0.1 + 0.8 * s, 0.5 + 0.35 * w), sand_uv(np.array([0.5]), np.array([0.5]))])
        faces = [[8, i, (i + 1) % 8] for i in range(8)]
        join(ob, new_mesh('sand', np.concatenate([P, mid]), faces, [[uv[k] for k in f] for f in faces], material))
    return ob


def grid_normals(P):
    """Smooth normals of the two sheets with a common border."""
    out = np.zeros_like(P)
    for q in range(2):
        a, b = P[q, 1:, 1:] - P[q, :-1, :-1], P[q, :-1, 1:] - P[q, 1:, :-1]
        f = np.cross(a, b) * (1 if q == 0 else -1)
        for s in (np.s_[1:, 1:], np.s_[:-1, :-1], np.s_[1:, :-1], np.s_[:-1, 1:]):
            out[q][s] += f
    for s in (np.s_[0], np.s_[-1], np.s_[:, 0], np.s_[:, -1]):
        both = out[0][s] + out[1][s]
        out[0][s] = both
        out[1][s] = both
    return out / np.maximum(np.linalg.norm(out, axis=-1, keepdims=True), 1e-12)


def cloth_of(file):
    if file and os.path.exists(file):
        return dict(np.load(file))
    out = dict(flat=fill(7, L, 0.0300, (0.54, 0.32, 0.20)), tied=fill(19, TIED, 0.0305, (0.54, 0.32, 0.20), neck=NECK), slack=fill(31, L, 0.0138, (0.58, 0.40, 0.112), weight=12, seam=0.03))
    if file:
        np.savez(file, **out)
    return out


def make_sacks(cloth):
    side = [0, 0.055, 0.12, 0.19, 0.27, 0.34, 0.405, W]
    even = lambda n, length: [float(x) for x in length * (0.5 - 0.5 * np.sign(np.cos(np.linspace(0, math.pi, n + 1))) * np.abs(np.cos(np.linspace(0, math.pi, n + 1))) ** 0.8)]
    rows1 = [0, 0.095, W / 2, W - 0.095, W]

    def fit(P, box, until=None):
        """To the box: x is centred, the bottom is 0."""
        for ax, want in enumerate(box):
            lo, hi = P[:, :until, :, ax].min(), P[:, :until, :, ax].max()
            k = 1 if want is None else want / (hi - lo)
            P[..., ax] = (P[..., ax] - (lo if ax == 2 else (lo + hi) / 2)) * k
        return P

    flat = fit(cloth['flat'], BOX['sack_a'])
    whole = [(0, L, S1, S2)]
    a = Sack(flat, L, (even(14, L), even(7, L)), (side, rows1), whole)

    neck, length, tied = NECK, TIED, cloth['tied']
    k = round(neck / length * (tied.shape[1] - 1))
    tail = tied[:, k:, :, 0] - tied[:, k, :, 0].mean()
    tied = fit(tied, BOX['sack_a'], until=k + 1)
    tied[:, k:, :, 0] = tied[:, k, :, 0].mean() + tail * (BOX['sack_a'][0] / 2 + EAR - tied[:, k, :, 0].mean()) / tail.max()
    collar = 0.61
    cols_b = [0, 0.03, 0.09, 0.17, 0.26, 0.35, 0.45, 0.54, collar, 0.66, 0.70, neck - 0.012, neck + 0.012, length]
    b = Sack(tied, length, (cols_b, [0, 0.07, 0.22, 0.42, collar, 0.685, neck, length]), (side, rows1), [(0, collar, S1, S2), (collar, length, E1, E2)], turned=True)
    b.neck = neck

    bent = flat.copy()
    start, reach = 0.09, 0.18                                    # the last third
    s = np.maximum(bent[..., 0] - start, 0)
    turn = math.radians(BEND) * smooth(0, 0.65, s / reach)
    grid = np.linspace(0, 0.30, 301)
    ang = math.radians(BEND) * smooth(0, 0.65, grid / reach)
    cx, cz = np.cumsum(np.cos(ang)) * 0.001, np.cumsum(np.sin(ang)) * 0.001
    h = bent[..., 2] - 0.09
    h = np.where(h > 0, h * (1 - 0.30 * smooth(0, reach, s)), h)
    on = s > 0
    x = start + np.interp(s, grid, cx) - np.sin(turn) * h
    z = 0.09 - np.interp(s, grid, cz) + np.cos(turn) * h
    bent[..., 0] = np.where(on, x, bent[..., 0])
    bent[..., 2] = np.where(on, z, bent[..., 2])
    bent[..., 1] *= -1                                           # another side of the cloth looks to the front
    bent = bent[:, :, ::-1]
    c = Sack(bent, L, (even(14, L), [0, 0.07, 0.21, 0.36, 0.45, 0.54, 0.62, L]), (side, rows1), [(0, L, S2, S1)])

    slack = fit(cloth['slack'], BOX['sack_torn'])
    cols_t = [0, 0.03, 0.08, 0.15, 0.21, TEAR[0], 0.298, 0.335, 0.372, TEAR[1], 0.46, 0.53, 0.60, 0.645, L]
    torn = Sack(slack, L, (cols_t, [0, 0.047, 0.213, 0.326, 0.45, 0.505, 0.575, L]), ([0, 0.05, 0.10, TEAR[2], 0.225, 0.30, 0.38, W], [0, 0.078, W / 2, W - 0.078, W]), [(0, L, S3, S2)])
    torn.slit = True
    return {'sack_a': a, 'sack_b': b, 'sack_c': c, 'sack_torn': torn}


# ----------------------------------------------------------------------------- pictures and materials

def load_rgb(name, size):
    """A texture of Poly Haven in linear light, [y from below, x, 3], made smaller by the mean of its pixels."""
    img = bpy.data.images.load(os.path.join(HAVEN, name))
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)[..., :3].astype(np.float64)
    px = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4)
    k = w // size
    px = px[np.arange(size * k) * h // (size * k)]                # some pictures are not quite square
    return px.reshape(size, k, size, k, 3).mean((1, 3))


def to_srgb(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - 0.055)


def image(name, px, color):
    """`px` = [y from below, x, 3] as stored in the file."""
    h, w = px.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=False)
    img.colorspace_settings.name = 'sRGB' if color else 'Non-Color'
    out = np.ones((h, w, 4), np.float32)
    out[..., :3] = np.clip(px, 0, 1)
    img.pixels.foreach_set(out.ravel())
    img.pack()
    return img


def material(name, maps=None, tint=False):
    m = bpy.data.materials.new(name)
    m.use_backface_culling = True
    nt = m.node_tree
    p = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    p.inputs['Metallic'].default_value = 0.0
    p.inputs['Roughness'].default_value = 0.95
    if maps:
        t = [nt.nodes.new('ShaderNodeTexImage') for _ in maps]
        for node, img in zip(t, maps):
            node.image = img
        if tint:                                                 # the tone of a sack in the far textures
            mix, info = nt.nodes.new('ShaderNodeVectorMath'), nt.nodes.new('ShaderNodeObjectInfo')
            mix.operation = 'MULTIPLY'
            nt.links.new(t[0].outputs[0], mix.inputs[0])
            nt.links.new(info.outputs['Color'], mix.inputs[1])
            nt.links.new(mix.outputs[0], p.inputs['Base Color'])
        else:
            nt.links.new(t[0].outputs[0], p.inputs['Base Color'])
        n = nt.nodes.new('ShaderNodeNormalMap')
        nt.links.new(t[1].outputs[0], n.inputs['Color'])
        nt.links.new(n.outputs[0], p.inputs['Normal'])
        s = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(t[2].outputs[0], s.inputs[0])
        nt.links.new(s.outputs['Green'], p.inputs['Roughness'])
    return m


def bake(kind, low, high, size, reach, samples=48):
    """Selected to active with Cycles: [y from below, x, 3]; the places that no ray met are nan."""
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples if kind == 'AO' else 1 if kind == 'NORMAL' else 4
    sc.cycles.use_denoising = False
    sc.cycles.seed = 1
    img = bpy.data.images.new('bake', size, size, alpha=True, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(np.zeros(size * size * 4, np.float32))
    m = bpy.data.materials.new('bake')
    node = m.node_tree.nodes.new('ShaderNodeTexImage')
    node.image = img
    m.node_tree.nodes.active = node
    old = low.data.materials[0]
    low.data.materials[0] = m
    for ob in sc.objects:
        ob.hide_render = ob is not low and ob not in high
        ob.select_set(ob in high or ob is low)
    bpy.context.view_layer.objects.active = low
    kw = dict(pass_filter={'COLOR'}) if kind == 'DIFFUSE' else {}
    done = bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=reach, max_ray_distance=reach * 2.5, margin=0, use_clear=False, **kw)
    assert done == {'FINISHED'}, done
    px = np.empty(size * size * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(size, size, 4).astype(np.float64)
    low.data.materials[0] = old
    bpy.data.materials.remove(m)
    bpy.data.images.remove(img)
    out = px[..., :3]
    out[px[..., 3] < 0.5] = np.nan
    return out


def shrink(a, k):
    """The mean of k x k pixels without the empty ones."""
    h, w = a.shape[0] // k, a.shape[1] // k
    b = a.reshape(h, k, w, k, 3).swapaxes(1, 2).reshape(h, w, k * k, 3)
    full = ~np.isnan(b[..., :1])
    n = full.sum(2)
    out = np.where(full, b, 0).sum(2) / np.maximum(n, 1)
    out[n[..., 0] == 0] = np.nan
    return out


def spread(a, default):
    """Fills the empty pixels from their neighbours, so that the smaller pictures have no foreign colour."""
    a = a.copy()
    for _ in range(64):
        bad = np.isnan(a[..., 0])
        if not bad.any():
            break
        p = np.pad(a, ((1, 1), (1, 1), (0, 0)), constant_values=np.nan)
        near = np.stack([p[1:-1, :-2], p[1:-1, 2:], p[:-2, 1:-1], p[2:, 1:-1]])
        ok = ~np.isnan(near[..., :1])
        mean = np.where(ok, near, 0).sum(0) / np.maximum(ok.sum(0), 1)
        fill_ = bad & ok.any(0)[..., 0]
        a[fill_] = mean[fill_]
    a[np.isnan(a[..., 0])] = default
    return a


def unit(n):
    return n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)


def cut_out(a, place):
    x, y, w, h = place
    return a[y:y + h, x:x + w]


def only(ob, places):
    """Moves the faces whose UV is in no one of `places` away from the picture. Returns the old UV."""
    layer = ob.data.uv_layers[0].data
    uv = np.empty(len(layer) * 2, np.float32)
    layer.foreach_get('uv', uv)
    new = uv.reshape(-1, 3, 2).copy()
    mid = new.mean(1) * NEAR
    ok = np.zeros(len(mid), bool)
    for x, y, w, h in places:
        ok |= (mid[:, 0] > x) & (mid[:, 0] < x + w) & (mid[:, 1] > y) & (mid[:, 1] < y + h)
    new[~ok] += 3
    layer.foreach_set('uv', new.ravel())
    return uv


def near_maps(sacks, lows, highs):
    """Colour, normal and the packed map of the near sacks."""
    k = 2
    N = np.full((NEAR, NEAR, 3), np.nan)
    A = np.full((NEAR, NEAR, 3), np.nan)
    bpy.context.scene.world.light_settings.distance = 0.06
    for title, places in (('sack_a', (S1, S2)), ('sack_b', (E1, E2)), ('sack_torn', (S3, SAND))):
        low = lows[title]
        old = only(low, places)
        for kind, to in (('NORMAL', N), ('AO', A)):
            got = shrink(bake(kind, low, [highs[title]], NEAR * k, 0.022), k)
            got = np.where(np.isnan(to), got, to)
            to[:] = got
        low.data.uv_layers[0].data.foreach_set('uv', old)
    hollow = spread(A, 1.0)[..., 0]
    folds = unit(spread(N, (0.5, 0.5, 1.0)) * 2 - 1)

    rng = np.random.default_rng(5)
    yy, xx = np.mgrid[0:NEAR, 0:NEAR]
    weave = load_rgb('hessian_230_diff_1k.jpg', 256)              # a thread has 3 px
    light = weave.mean(-1)
    weave = np.tile(weave, (3, 3, 1))
    light = np.tile((light - light.mean()) / light.std(), (3, 3))
    color, relief = np.zeros((NEAR, NEAR, 3)), np.zeros((NEAR, NEAR))
    rough, wear = np.full((NEAR, NEAR), 0.95), np.zeros((NEAR, NEAR))
    for n, place in enumerate((S1, S2, S3, E1, E2)):
        x, y, w, h = place
        ox, oy = rng.integers(0, 256, 2)
        s = np.s_[max(y - 2, 0):y + h + 2, max(x - 2, 0):x + w + 2]
        size = color[s].shape[:2]
        own = np.s_[oy:oy + size[0], ox:ox + size[1]]
        thread = light[own]
        # the gaps of the weave show sand and not a dark table
        c = weave[own] / weave.mean((0, 1)) * np.array([0.560, 0.355, 0.140])
        c = lerp(np.array([0.465, 0.297, 0.118]), c, 0.72)
        spots = field(rng, size, 3.5)
        c *= (1 + 0.07 * spots + 0.05 * field(rng, size, 9))[..., None]
        c = lerp(c, c * np.array([0.80, 0.74, 0.66]), (smooth(0.7, 1.7, field(rng, size, 2.5)) * 0.35)[..., None])      # old water
        color[s] = c
        relief[s] = 0.35 * thread
        wear[s] = np.clip(0.30 + 0.28 * field(rng, size, 5) + 0.10 * thread, 0, 1)
    dist = np.full((NEAR, NEAR), 1e3)
    along = np.zeros((NEAR, NEAR))
    for x, y, w, h in (S1, S2, S3):                               # the seam goes round the sheet
        inside = (xx >= x) & (xx < x + w) & (yy >= y) & (yy < y + h)
        dx, dy = np.minimum(xx - x, x + w - 1 - xx), np.minimum(yy - y, y + h - 1 - yy)
        dist = np.where(inside, np.minimum(dx, dy), dist)
        along = np.where(inside, np.where(dx < dy, yy, xx), along)
    for x, y, w, h in (E1, E2):                                   # only at its two sides: the ear is open
        inside = (xx >= x) & (xx < x + w) & (yy >= y) & (yy < y + h)
        dist = np.where(inside, np.minimum(xx - x, x + w - 1 - xx), dist)
        along = np.where(inside, yy, along)
    relief += np.where(dist < 1, -1.2, 0) + np.where((dist >= 1) & (dist < 9), 0.5, 0)
    for line, shift in ((3, 0), (6, 3)):                          # two lines of stitches: 3 of 5 px
        stitch = (dist == line) & ((along + shift) % 5 < 3)
        hole = (dist == line) & ~((along + shift) % 5 < 3)
        color[stitch] = np.array([0.62, 0.54, 0.40])
        color[hole] *= 0.55
        relief[stitch] += 1.0
        relief[hole] -= 1.0
        wear[stitch] *= 0.3
    color[dist < 1] *= 0.55
    # the cord round the neck of sack_b
    b = sacks['sack_b']
    row = (b.neck - b.rects[1][0]) / (b.rects[1][1] - b.rects[1][0])
    for x, y, w, h in (E1, E2):
        at = yy - (y + (1 - row) * h)                             # the sheet is turned: its end is below
        cord = (abs(at) < 5) & (xx >= x - 1) & (xx <= x + w)
        ply = np.sin((xx + at * 1.5) * 2 * math.pi / 7) * np.cos(np.clip(((at + 5) % 5 - 2.5) / 2.5, -1, 1) * math.pi / 2) ** 0.5
        color[cord] = (np.array([0.30, 0.21, 0.115]) * (1 + 0.35 * ply)[..., None])[cord]
        relief[cord] = (1.6 * np.cos(np.clip(((at + 5) % 5 - 2.5) / 2.5, -1, 1) * math.pi / 2) + 0.5 * ply)[cord]
        wear[cord] = 0.1
        frill = (at < -5) & (yy >= y) & (xx >= x) & (xx < x + w)
        fray = frill & (yy < y + 3) & ((xx * 7 + yy * 3) % 5 < 2)
        color[fray] *= 0.5
    # the threads at the tear end in the air
    x, y, w, h = S3
    tu, tv = (yy - y) / h * L, (1 - (xx - x) / w) * W
    inside = (xx >= x) & (xx < x + w) & (yy >= y) & (yy < y + h)
    lip = np.hypot(np.maximum(np.maximum(TEAR[0] - tu, tu - TEAR[1]), 0), tv - TEAR[2])
    edge = inside & (lip < 0.013 + 0.007 * np.sin(yy * 2.1) * np.sin(yy * 0.77))
    color[edge] = lerp(color[edge], np.array([0.60, 0.50, 0.34]), 0.55)
    wear[edge] = 1.0
    # sand
    x, y, w, h = SAND
    s = np.s_[y - 2:min(y + h + 2, NEAR), x - 2:x + w + 2]
    size = color[s].shape[:2]
    sand = np.tile(load_rgb('gravelly_sand_diff_1k.jpg', 256), (1, 2, 1))[:size[0], :size[1]]
    color[s] = sand / sand.mean((0, 1)) * np.array([0.46, 0.325, 0.17])
    relief[s] = (sand.mean(-1) - sand.mean()) / sand.std() * 0.5
    rough[s], wear[s] = 0.98, 0.0

    gx, gy = np.zeros_like(relief), np.zeros_like(relief)
    gx[:, 1:-1], gy[1:-1] = (relief[:, 2:] - relief[:, :-2]) / 2, (relief[2:] - relief[:-2]) / 2
    # the grain on the folds: the slopes add
    k = np.maximum(folds[..., 2:], 0.2)
    slope = np.clip(folds[..., :2] / k, -2.2, 2.2) - 0.55 * np.stack([gx, gy], -1)
    normal = unit(np.concatenate([slope, np.ones((NEAR, NEAR, 1))], -1))
    ridge = blur(np.gradient(folds[..., 0], axis=1) + np.gradient(folds[..., 1], axis=0), 2)
    wear = np.clip(wear + 5.0 * np.maximum(ridge, 0), 0, 1)
    dip = np.clip(1 - 5.0 * np.maximum(-ridge, 0), 0.5, 1)
    hollow = np.clip(hollow, 0, 1) * dip
    color *= (0.62 + 0.38 * hollow)[..., None] * (1 + 0.10 * (wear - 0.35))[..., None]
    color *= 0.345 / (color @ [0.2126, 0.7152, 0.0722]).mean()       # the issue: 0.30 to 0.45, to be read at night beside grass
    return color, normal * 0.5 + 0.5, np.stack([hollow, rough, wear], -1)


# ----------------------------------------------------------------------------- the pieces from far

def path(piece):
    """The middle line of a piece: s (m, 0 = its middle) -> Blender x, y and the direction."""
    legs = PIECES[piece]['legs']
    if len(legs) == 1:
        half = legs[0][2]
        return half, lambda s: (s, 0.0, 0.0)
    (_, _, ax, az), (_, _, bx, bz) = legs
    half = math.hypot(ax, az)
    return half, lambda s: ((bx, -bz)[0] * s / half, (bx, -bz)[1] * s / half, math.atan2(-bz, bx)) if s > 0 else (-ax * s / half, az * s / half, math.atan2(az, -ax)) if s < 0 else (0.0, 0.0, 0.0)


def rows_of(piece):
    """The sacks of a whole piece as (row, s, turn): `sacks` of them and the joints at the end of each odd row."""
    p = PIECES[piece]
    half = path(piece)[0]
    n = round((p['height'] - 0.02) / LAYER)
    out = []
    own = 0
    for r in range(n):
        first = -half + STEP / 2 + (STEP / 2 if r % 2 else 0)
        places = [first + STEP * i for i in range(round(2 * half / STEP))]
        if 'slot' in p and p['slot'][1] - 0.01 <= r * LAYER < p['slot'][2] - 0.01:
            # beside the slot: 0.75 m on each side, one sack along and one across, or one alone with the joint
            places = [(-0.75, 0), (-0.37, 1), (0.37, 1), (0.75, 0)] if r % 2 == 0 else [(-0.50, 0), (0.50, 0)]
            if r % 2:
                out += [(r, -1.0, 0), (r, 1.0, 0)]
            out += [(r, s, t) for s, t in places]
            own += len(places)
            continue
        out += [(r, s, 0) for s in places]
        own += len(places)
        if r % 2:
            out.append((r, places[0] - STEP, 0))
    assert own == p['sacks'], (piece, own)
    return n, out


def far_scene(piece, stage, highs, sand, rng):
    """The high sacks of a piece in a stage: objects that share the meshes of the high sacks."""
    half, line = path(piece)
    n, rows = rows_of(piece)
    obs = []

    def put(mesh, s, z, off=0.0, yaw=0.0, tilt=0.0, roll=0.0, flip=False, tone=None):
        ob = bpy.data.objects.new('part', highs[mesh].data)
        x, y, turn = line(s)
        m = Matrix.Translation((x - math.sin(turn) * off, y + math.cos(turn) * off, z)) @ Matrix.Rotation(turn + yaw, 4, 'Z') @ Matrix.Rotation(tilt, 4, 'Y') @ Matrix.Rotation(roll, 4, 'X')
        ob.matrix_world = m @ Matrix.Rotation(math.pi if flip else 0, 4, 'Z')
        k = 1 + 0.12 * (rng.uniform(-1, 1) if tone is None else tone)
        ob.color = (k, k, k, 1)
        bpy.context.scene.collection.objects.link(ob)
        obs.append(ob)

    def pile(s, off, wide, high):
        ob = bpy.data.objects.new('part', sand.data)
        x, y, turn = line(s)
        ob.matrix_world = Matrix.Translation((x - math.sin(turn) * off, y + math.cos(turn) * off, -0.01)) @ Matrix.Rotation(turn, 4, 'Z') @ Matrix.Diagonal((*wide, high, 1))
        ob.color = (1, 1, 1, 1)
        bpy.context.scene.collection.objects.link(ob)
        obs.append(ob)

    stands = round(PIECES[piece]['height'] * STAGES[stage] / LAYER) if stage < 4 else 0
    for r, s, across in rows:
        if r >= stands:
            continue
        broken = stage and rng.random() < (0.22 if stage == 1 else 0.3)
        sag = 0.0
        if stage == 1 and r == n - 1:
            sag = 0.05 * rng.random() + 0.02
        mesh = 'sack_torn' if broken and r == stands - 1 else rng.choice(['sack_a', 'sack_b', 'sack_c'], p=[0.72, 0.28, 0.0])
        put(mesh, s, r * LAYER - sag, off=rng.uniform(-0.02, 0.02), yaw=(math.pi / 2 if across else 0) + rng.uniform(-0.07, 0.07), tilt=rng.uniform(-0.035, 0.035) * (3 if stage and r == stands - 1 else 1), flip=rng.random() < 0.5)
        if broken and r < stands - 1:                            # sand that ran down
            pile(s, (0.19 if rng.random() < 0.5 else -0.19), (0.20, 0.13), 0.10 + 0.05 * r)
    if stage >= 2:                                               # what fell lies before and behind the wall
        fell = {2: 5, 3: 7, 4: 7}[stage] - (1 if piece == 'corner' else 0) - (2 if piece == 'low' else 0)
        for i in range(fell):
            s = lerp(-half + 0.25, half - 0.25, (i + 0.5) / fell) + rng.uniform(-0.05, 0.05)
            off = (0.36 if i % 2 else -0.36) if stage < 4 else rng.uniform(-0.22, 0.22)
            put('sack_torn' if i % 3 else 'sack_a', s, 0.0 if stage < 4 else 0.02 + 0.05 * (i % 2), off=off, yaw=rng.uniform(-0.8, 0.8), tilt=rng.uniform(-0.1, 0.1), roll=rng.uniform(-0.12, 0.12))
        pile(0, 0.0, (half * 1.02, 0.50 if stage == 4 else 0.46), {2: 0.13, 3: 0.15, 4: 0.17}[stage])
    return obs


def sand_dome(material):
    s, t = np.meshgrid(np.linspace(-1, 1, 41), np.linspace(-1, 1, 25), indexing='ij')
    rng = np.random.default_rng(3)
    r = np.clip(1 - np.sqrt(np.abs(s) ** 2.6 + np.abs(t) ** 2.2), 0, 1)
    z = smooth(0, 0.8, r) * (1 + 0.15 * field(rng, s.shape, 3))
    return strip_mesh('sand_dome', np.stack([s, t, z], -1), (s + 1) / 2, (t + 1) / 2, material)


class Far:
    """Collects the triangles of a far mesh; the UV are pixels of its place in the far texture."""

    def __init__(self):
        self.verts, self.faces, self.uvs, self.normals, self.bakes = [], [], [], [], []

    def grid(self, P, uv, flip=False, bakes=False):
        """A field of points [i, j, 3] with their UV; its normals are smooth and its own. `bakes`: its place in the texture is its own."""
        n, m = P.shape[:2]
        base = len(self.verts)
        faces = []
        for i in range(n - 1):
            for j in range(m - 1):
                c = [i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1]
                if flip:
                    c.reverse()
                for f in ((c[0], c[1], c[2]), (c[0], c[2], c[3])):
                    faces.append(f)
        V, T = P.reshape(-1, 3), uv.reshape(-1, 2)
        good = [f for f in faces if np.linalg.norm(np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]])) > 1e-7]
        N = normals_of(V, np.array(good))
        self.verts += list(V)
        self.normals += list(N)
        self.faces += [[base + k for k in f] for f in good]
        self.uvs += [[T[k] for k in f] for f in good]
        self.bakes += [bakes] * len(good)

    def fan(self, P, uv, flip=False):
        base = len(self.verts)
        P = np.asarray(P)
        order = range(1, len(P) - 1)
        faces = [(0, k + 1, k) if flip else (0, k, k + 1) for k in order]
        good = [f for f in faces if np.linalg.norm(np.cross(P[f[1]] - P[f[0]], P[f[2]] - P[f[0]])) > 1e-7]
        self.verts += list(P)
        self.normals += list(normals_of(P, np.array(good)))
        self.faces += [[base + k for k in f] for f in good]
        self.uvs += [[np.asarray(uv[k]) for k in f] for f in good]
        self.bakes += [False] * len(good)


def far_mesh(piece, stage, place, material):
    """A piece as a body along its middle line: the front half is `place` in the far texture, the back half the same turned."""
    half, line = path(piece)
    H = PIECES[piece]['height'] * (STAGES[stage] if stage < 4 else 0) or HEAP
    H = H - 0.015
    x0, y0, w, h = place
    far = Far()
    slot = PIECES[piece].get('slot')
    if slot and stage < 2:
        return wall_with_slot(piece, stage, place, material, H, slot)
    if stage == 4:
        prof = [(0, 1.0), (0.24, 0.72), (0.47, 0.0)]
        stations = [(-1.06, 0.12), (-0.72, 0.85), (-0.30, 0.78), (0.10, 1.0), (0.50, 0.75), (0.80, 0.88), (1.05, 0.12)]
        if piece == 'corner':
            stations = [(-1.06, 0.12), (-0.70, 0.85), (-0.36, 0.80), (0, 1.0), (0.36, 0.78), (0.70, 0.88), (1.05, 0.12)]
    elif stage >= 2:
        foot = min(0.17, (H - 0.05) * 0.8)
        prof = [(0, H), (0.12, H - 0.012), (0.168, H - 0.05), (0.18, foot), (0.50, 0.0)]
        stations = [(-1, 1), (-0.5, 0.96), (0, 1), (0.5, 0.95), (1, 1)]
        if slot:                                                 # the slot is open to the top now
            low = slot[1] / H if stage == 2 else 1
            prof = [(0, H), (0.155, H - 0.015), (0.18, foot), (0.50, 0.0)]
            stations = [(-1, 1), (-0.27, 1), (-0.23, low), (0.23, low), (0.27, 1), (1, 1)] if stage == 2 else [(-1, 1), (-0.5, 0.95), (0, 1), (0.5, 0.95), (1, 1)]
    else:
        prof = [(0, H), (0.12, H - 0.012), (0.165, H - 0.05), (0.165, 0.0)]
        dip = 0.05 if stage else 0.0
        stations = [(-1, 1), (-0.6, 1 - dip), (-0.2, 1), (0.2, 1 - 0.6 * dip), (0.6, 1), (1, 1 - dip)]
        if piece == 'corner':
            stations = [(-1, 1), (-0.5, 1 - dip), (0, 1), (0.5, 1 - 0.6 * dip), (1, 1)]
    arc = np.concatenate([[0], np.cumsum([math.dist(a, b) for a, b in zip(prof, prof[1:])])])
    arc /= arc[-1]

    def point(s, k, d, z):
        """A place `d` before the middle line; at a corner on the half of the angle."""
        x, y, turn = line(s * half)
        reach = 1.0
        if s == 0 and piece == 'corner':
            reach = min(1 / math.cos(abs(line(half)[2])), 1.42)
        if piece == 'corner' and d < 0:                          # inside the angle the feet of the two legs do not cross
            room, wide = max(0.22, (abs(x) - 0.03) * 1.41), prof[-1][0]
            if stage == 4:
                d *= min(1, room / wide)
            elif d < -0.18:
                d = -min(-d, room)
        return (x - math.sin(turn) * d * reach, y + math.cos(turn) * d * reach, z)
    sides = []
    for sign in (1, -1):
        P = np.array([[point(s, k, sign * d, (z * k if stage == 4 else min(z, z * k if z > 0.18 else z)) * H if stage == 4 else (z * k if z > 0.18 else z)) for d, z in prof] for s, k in stations])
        P[..., 2] = np.maximum(P[..., 2], 0)
        uv = np.array([[(x0 + (0.5 + sign * s / 2 / max(1, stations[-1][0])) * w, y0 + (1 - a) * h) for a in arc] for s, _ in stations])
        # the front looks to +y: seen from there x goes to the left
        uv[..., 0] = x0 + w - (uv[..., 0] - x0)
        for a in range(len(prof) - 1):                           # each strip has its own normals: an edge stays an edge
            far.grid(P[:, a:a + 2], uv[:, a:a + 2], flip=sign < 0, bakes=sign > 0)
        sides.append((P, uv))
    front, back = sides[0][0], sides[1][0]
    uvs = sides[0][1]
    for i, flip in ((0, True), (-1, False)):                     # the ends: from the foot up to the middle of the top
        P = np.stack([front[i], back[i]], 1)[::-1]
        inwards = np.sign(uvs[len(stations) // 2, 0, 0] - uvs[i, 0, 0])
        deep = np.array([d for d, _ in prof])[::-1] * 32
        uv = np.stack([np.stack([uvs[i, ::-1, 0] + inwards * (deep[0] + e * deep), uvs[i, ::-1, 1]], -1) for e in (-1, 1)], 1)
        far.grid(P, uv, flip=flip)
    # below: one field, dark
    base = np.stack([front[:, -1], back[:, -1]], 1)
    uvb = np.stack([uvs[:, -1], uvs[:, -1] + (0, 1.0)], 1)
    far.grid(base, uvb, flip=False)
    return finish_far(piece, stage, far, material)


def wall_with_slot(piece, stage, place, material, H, slot):
    x0, y0, w, h = place
    half = path(piece)[0]
    far = Far()
    D, top = 0.165, 0.165
    full = H + top
    xs, zs = [-half, -slot[0] / 2, slot[0] / 2, half], [0, slot[1], slot[2], H]
    dip = 0.04 if stage else 0

    def tex(x, z, over=0.0, sign=1):
        return (x0 + (0.5 - sign * x / 2 / half) * w, y0 + (z + over) / full * h)
    for sign in (1, -1):
        for i in range(3):
            for k in range(3):
                if i == 1 and k == 1:
                    continue
                q = [(x, z) for x in xs[i:i + 2] for z in zs[k:k + 2]]
                P = np.array([(x, sign * D, z - (dip if z == H and abs(x) == half else 0)) for x, z in q]).reshape(2, 2, 3)
                far.grid(P, np.array([tex(x, z, 0, sign) for x, z in q]).reshape(2, 2, 2), flip=sign > 0, bakes=sign > 0)
        P = np.array([[(x, sign * y, H - (dip if abs(x) == half else 0)) for y in (0, D)] for x in xs])
        far.grid(P, np.array([[tex(x, H, top - y, sign) for y in (0, D)] for x in xs]), flip=sign < 0, bakes=sign > 0)
    # the inside of the slot takes the free field of the picture
    a, b = tex(-slot[0] / 2, slot[1]), tex(slot[0] / 2, slot[2])
    fx, fy = min(a[0], b[0]) + 0.7, a[1] + 0.7
    fw, fh = abs(a[0] - b[0]) - 1.4, b[1] - a[1] - 1.4
    X, Z = slot[0] / 2, slot[1:]
    for P, (px, py, pw, ph) in (
            ([[(-X, -D, Z[0]), (-X, D, Z[0])], [(X, -D, Z[0]), (X, D, Z[0])]], (0, 0, 1, 0.3)),
            ([[(X, -D, Z[1]), (X, D, Z[1])], [(-X, -D, Z[1]), (-X, D, Z[1])]], (0, 0.7, 1, 0.3)),
            ([[(-X, -D, Z[1]), (-X, D, Z[1])], [(-X, -D, Z[0]), (-X, D, Z[0])]], (0, 0.33, 0.46, 0.34)),
            ([[(X, -D, Z[0]), (X, D, Z[0])], [(X, -D, Z[1]), (X, D, Z[1])]], (0.54, 0.33, 0.46, 0.34))):
        uv = [[(fx + (px + pw * i) * fw, fy + (py + ph * j) * fh) for j in (0, 1)] for i in (0, 1)]
        far.grid(np.array(P), np.array(uv), bakes=True)
    for x, flip in ((-half, True), (half, False)):
        z = H - dip
        # all points of the edges of the front and of the top: else a gap could show between them
        P = [(x, y, q) for y, q in ((0, z), (-D, z), (-D, slot[2]), (-D, slot[1]), (-D, 0), (D, 0), (D, slot[1]), (D, slot[2]), (D, z))]
        s = 1 if x > 0 else -1
        far.fan(np.array(P), [tex(x - s * (y + D), q) for _, y, q in P], flip=flip)
    P = np.array([[(x, -D, 0), (x, D, 0)] for x in xs])
    far.grid(P, np.array([[tex(x, 0), tex(x, 0.04)] for x in xs]), flip=True)
    return finish_far(piece, stage, far, material)


def finish_far(piece, stage, far, material):
    """One point for all corners at a place (the UV and the normals are of the corners), all faces out."""
    V = np.array(far.verts)
    uniq, at = np.unique(np.round(V, 5), axis=0, return_inverse=True)
    at = at.ravel()
    faces = [[int(at[k]) for k in f] for f in far.faces]
    me = bpy.data.meshes.new(f'far_{piece}_{stage}')
    me.from_pydata([tuple(map(float, p)) for p in uniq], [], faces)
    layer = me.uv_layers.new(name='UVMap')
    layer.data.foreach_set('uv', (np.array(far.uvs, np.float32) / FAR).ravel())
    me.materials.append(material)
    me.shade_smooth()
    me.normals_split_custom_set([tuple(map(float, far.normals[k])) for f in far.faces for k in f])
    ob = bpy.data.objects.new(me.name, me)
    bpy.context.scene.collection.objects.link(ob)
    # for the bake: only the faces with a place of their own, and no common points. The rays of the bake start along the mean
    # normal of a point, so at an edge they would look at the sacks from above or below
    own = [i for i, b in enumerate(far.bakes) if b]
    twin = new_mesh('bake', far.verts, [far.faces[i] for i in own], [np.array(far.uvs[i]) / FAR for i in own], material)
    return ob, twin


def far_places():
    """Columns of the far texture: 32 px for a metre along the wall, 36 px upright."""
    out, x = {}, 1
    for piece, p in PIECES.items():
        w, y = round(path(piece)[0] * 2 * 32), 2
        for stage in range(5):
            H = p['height'] * STAGES[stage] if stage < 4 else HEAP
            arc = H + 0.165 if stage < 2 else H + 0.42 if stage < 4 else 0.53
            h = round(arc * 36)
            out[piece, stage] = (x, y, w, h)
            y += h + 4
        assert y <= FAR + 2, (piece, y)
        x += w + 4
    assert x <= FAR + 3, x
    return out


def far_maps(made, highs, sand):
    size = FAR * 4
    maps = {k: np.full((FAR, FAR, 3), np.nan) for k in ('DIFFUSE', 'NORMAL', 'AO')}
    bpy.context.scene.world.light_settings.distance = 0.10
    for n, ((piece, stage), (_, twin)) in enumerate(made.items()):
        obs = far_scene(piece, stage, highs, sand, np.random.default_rng(100 + n))
        for kind, to in maps.items():
            got = shrink(bake(kind, twin, obs, size, 0.14 if stage != 1 else 0.12, samples=24), 4)
            to[:] = np.where(np.isnan(to), got, to)
        for ob in [*obs, twin]:
            bpy.data.objects.remove(ob, do_unlink=True)
    color = spread(maps['DIFFUSE'], (0.3, 0.23, 0.14))
    hollow = np.clip(spread(maps['AO'], 1.0)[..., 0], 0, 1)
    normal = unit(spread(maps['NORMAL'], (0.5, 0.5, 1.0)) * 2 - 1)
    normal[..., 2] = np.maximum(normal[..., 2], 0.25)
    normal = unit(normal)
    color *= (0.45 + 0.55 * hollow)[..., None]
    color *= 0.33 / (color @ [0.2126, 0.7152, 0.0722]).mean()
    wear = np.full((FAR, FAR), 0.35)
    return color, normal * 0.5 + 0.5, np.stack([hollow, np.full((FAR, FAR), 0.95), wear], -1)


# ----------------------------------------------------------------------------- the checks

def arrays(ob):
    v = np.array([q.co[:] for q in ob.data.vertices])
    ob.data.calc_loop_triangles()
    return v, np.array([t.vertices[:] for t in ob.data.loop_triangles])


def outline(ob, way, mm=0.002, n=512):
    """The picture of a mesh from far as a mask, `mm` for a pixel."""
    v, tris = arrays(ob)
    side = np.cross(way, (0, 0, 1))
    side = side / np.linalg.norm(side) if np.linalg.norm(side) > 1e-6 else np.array([1.0, 0, 0])
    up = np.cross(side, way)
    p = np.stack([(v @ side) / mm + n / 2, ((v - (0, 0, 0.1)) @ up) / mm + n / 2], 1)
    m = np.zeros((n, n), bool)
    for a, b, c in p[tris]:
        lo, hi = np.floor(np.minimum(np.minimum(a, b), c)).astype(int), np.ceil(np.maximum(np.maximum(a, b), c)).astype(int) + 1
        x, y = np.arange(lo[0], hi[0]) + 0.5, (np.arange(lo[1], hi[1]) + 0.5)[:, None]
        e = [(q[0] - o[0]) * (y - o[1]) - (q[1] - o[1]) * (x - o[0]) for o, q in ((a, b), (b, c), (c, a))]
        m[lo[1]:hi[1], lo[0]:hi[0]] |= ((e[0] >= 0) & (e[1] >= 0) & (e[2] >= 0)) | ((e[0] <= 0) & (e[1] <= 0) & (e[2] <= 0))
    return m


def outline_change(a, b):
    """The largest distance between the outlines of two meshes in 26 directions, in m."""
    most = 0.0
    for up in (0.0, 0.35, 0.8):
        for k in range(8 if up < 0.8 else 10):
            t = 2 * math.pi * (k + 0.3 * up) / (8 if up < 0.8 else 10)
            way = -np.array([math.cos(t) * math.cos(up), math.sin(t) * math.cos(up), math.sin(up)])
            edge = []
            for ob in (a, b):
                m = outline(ob, way)
                inner = m.copy()
                inner[1:-1, 1:-1] = m[1:-1, 1:-1] & m[:-2, 1:-1] & m[2:, 1:-1] & m[1:-1, :-2] & m[1:-1, 2:]
                edge.append(np.argwhere(m & ~inner))
            d = np.linalg.norm(edge[0][:, None] - edge[1][None], axis=-1)
            most = max(most, d.min(0).max(), d.min(1).max())
    return most * 0.002


def check(sacks, nears, fars, color, prices):
    bad = []

    def want(ok, text):
        if not ok:
            bad.append(text)
    print(f'{"mesh":22}{"triangles":>10}{"limit":>7}   {"x m":>6}{"y m":>6}{"z m":>6}  {"lowest":>7}{"open edges":>12}')
    for ob in [*nears.values(), *fars.values()]:
        v, tris = arrays(ob)
        level = int(ob.name[-1]) if ob.name.startswith('sack') else 2
        count = {}
        for t in tris:
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                count[min(a, b), max(a, b)] = count.get((min(a, b), max(a, b)), 0) + 1
        free = sum(n == 1 for n in count.values())
        one_way = {(a, b) for t in tris for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0]))}
        want(len(one_way) == 3 * len(tris), f'{ob.name}: two faces beside each other look to different sides')
        want(np.einsum('ij,ij', v[tris[:, 0]], np.cross(v[tris[:, 1]], v[tris[:, 2]])) > 0, f'{ob.name}: its faces look in')
        size = np.ptp(v, axis=0)
        print(f'{ob.name:22}{len(tris):10}{LIMITS[level]:7}   {size[0]:6.3f}{size[2]:6.3f}{size[1]:6.3f}  {v[:, 2].min():7.3f}{free:12}')
        want(len(tris) <= LIMITS[level], f'{ob.name}: {len(tris)} triangles')
        want(max(count.values()) == 2, f'{ob.name}: an edge with 3 faces')
        want(free == 0 or ob.name.startswith('sack_torn'), f'{ob.name}: {free} open edges')
        want(tuple(ob.scale) == (1, 1, 1), f'{ob.name}: a scale is left')
        name = ob.name[:-2]
        if name in BOX_ORDER:
            grid = sacks[name].low(level)
            until = None if not sacks[name].neck else int(np.searchsorted(sacks[name].cols[level], sacks[name].neck - 0.02))
            want(not inward(grid)[:, :until].any(), f'{ob.name}: a face looks into the sack')
        for i, limit in enumerate(BOX.get(name, ())):
            want(limit is None or abs(size[i] - limit) <= 0.015, f'{ob.name}: {"xyz"[i]} is {size[i]:.3f} m, not {limit}')
        if name.startswith('far_') and ob.name[-1] != '4':
            p = PIECES[name[4:]]
            H = p['height'] * STAGES[int(ob.name[-1])]
            want(abs(size[2] - H) <= 0.03, f'{ob.name}: {size[2]:.3f} m high, not {H:.3f}')
    for title in BOX.keys() | {'sack_c'}:
        d = outline_change(nears[title + '_0'], nears[title + '_1'])
        print(f'{title}: the outline changes by {d * 1000:.0f} mm between the levels 0 and 1 = {d / PX_12M:.2f} px at 12 m')
        want(d / PX_12M < 2, f'{title}: the outline changes by {d / PX_12M:.2f} px')
    for title, c in color.items():
        mean = float((c @ [0.2126, 0.7152, 0.0722]).mean())
        print(f'{title}: the mean colour is {mean:.3f} in linear light')
        want(0.30 <= mean <= 0.45, f'{title}: the mean colour is {mean:.3f}')
    x, y, w, h = S1
    print(f'a near texel is {L / w * 1000:.2f} x {W / h * 1000:.2f} mm')
    if prices:
        walls = json.load(open(prices, encoding='utf-8'))['walls']
        there = {k['id']: {q: k[q] for q in ('sacks', 'height', 'legs', 'slot') if q in k} for k in walls['kinds']}
        want(there == PIECES, f'the pieces of the server are others: {there}')
        want([s[1] for s in walls['stages']] == STAGES, f'the stages of the server are others: {walls["stages"]}')
        print(f'the pieces and stages are those of {prices}')
    for text in bad:
        print('OUTSIDE:', text)
    return not bad


# ----------------------------------------------------------------------------- pictures for a look

def shots(to, nears, fars):
    os.makedirs(to, exist_ok=True)
    sc = bpy.context.scene
    for ob in sc.objects:
        ob.hide_render = True
    sc.render.engine = 'CYCLES'
    sc.cycles.device, sc.cycles.samples, sc.cycles.use_denoising = 'CPU', 48, False
    sc.render.image_settings.file_format = 'PNG'
    sc.view_settings.view_transform = 'AgX'
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sun.data.energy, sun.data.angle = 3.5, 0.05
    sun.rotation_euler = (0.75, 0.25, 0.6)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    floor = bpy.data.meshes.new('floor')
    floor.from_pydata([(-30, -30, -0.001), (30, -30, -0.001), (30, 30, -0.001), (-30, 30, -0.001)], [], [(0, 1, 2, 3)])
    floor.materials.append(material('floor'))
    next(n for n in floor.materials[0].node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color'].default_value = (0.09, 0.10, 0.05, 1)
    floor = bpy.data.objects.new('floor', floor)
    for ob in (sun, cam, floor):
        sc.collection.objects.link(ob)
    sc.camera = cam
    sc.world.node_tree.nodes['Background'].inputs[0].default_value = (0.55, 0.65, 0.8, 1)

    def shoot(name, eye, at, lens=50, size=(1600, 900)):
        cam.location = eye
        cam.rotation_euler = (Vector(at) - Vector(eye)).to_track_quat('-Z', 'Y').to_euler()
        cam.data.lens = lens
        sc.render.resolution_x, sc.render.resolution_y = size
        sc.render.filepath = os.path.join(to, name)
        bpy.ops.render.render(write_still=True)

    def copy(ob, matrix):
        c = bpy.data.objects.new('shot', ob.data)
        c.matrix_world = matrix
        sc.collection.objects.link(c)
        return c
    for level in (0, 1):
        made = [copy(nears[f'{n}_{level}'], Matrix.Translation(((i - 1.5) * 0.75, 0, 0))) for i, n in enumerate(BOX_ORDER)]
        shoot(f'sacks_{level}.png', (0.4, -2.6, 1.3), (0, 0, 0.08), 42)
        shoot(f'sacks_{level}_back.png', (0.6, 2.4, 0.9), (0, 0, 0.08), 42)
        for c in made:
            bpy.data.objects.remove(c, do_unlink=True)
    made = [copy(ob, Matrix.Translation((stage * 2.9 - 5.8, -i * 2.6 + 3.9, 0))) for i, piece in enumerate(PIECES) for stage in range(5) for ob in (fars[piece, stage],)]
    shoot('far.png', (0, -17, 9), (0, 0, 0.2), 45)
    for c in made:
        bpy.data.objects.remove(c, do_unlink=True)
    rng = np.random.default_rng(12)
    made = []
    for r, s, end in ((r, (-1 if r % 2 else -0.75) + STEP * i, r > 1 and i == n - 1) for r, n in enumerate((5, 5, 4, 4, 3, 3)) for i in range(n)):
        name = 'sack_c' if end else str(rng.choice(['sack_a', 'sack_b'], p=[0.7, 0.3]))
        flip = not end and rng.random() < 0.5
        made.append(copy(nears[name + '_0'], Matrix.Translation((s, rng.uniform(-0.02, 0.02), r * LAYER)) @ Matrix.Rotation(rng.uniform(-0.07, 0.07) + (math.pi if flip else 0), 4, 'Z') @ Matrix.Rotation(rng.uniform(-0.03, 0.03), 4, 'Y')))
    shoot('wall.png', (0.9, -3.1, 1.6), (0.05, 0, 0.5), 45)
    shoot('wall_near.png', (0.5, -1.0, 1.2), (0.25, 0, 0.7), 45)
    for c in made:
        bpy.data.objects.remove(c, do_unlink=True)
    for ob in (sun, cam, floor):
        bpy.data.objects.remove(ob, do_unlink=True)


BOX_ORDER = ('sack_a', 'sack_b', 'sack_c', 'sack_torn')


def main():
    p = argparse.ArgumentParser(prog='build_sacks.py')
    p.add_argument('--prices')
    p.add_argument('--shots')
    p.add_argument('--blend')
    p.add_argument('--cloth')
    o = p.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.world = bpy.data.worlds.new('world')
    began = time.time()
    sacks = make_sacks(cloth_of(o.cloth))
    print(f'cloth: {time.time() - began:.0f} s')
    plain = material('sack_near')
    nears = {f'{n}_{level}': low_mesh(f'{n}_{level}', sacks[n], level, plain) for n in BOX_ORDER for level in (0, 1)}
    highs = {n: high_mesh(f'high_{n}', sacks[n], plain) for n in BOX_ORDER}
    near = near_maps(sacks, {n: nears[n + '_0'] for n in BOX_ORDER}, highs)
    color = {'sack_near': near[0]}
    images = [image(f'sack_near_{t}', to_srgb(m) if t == 'color' else m, t == 'color') for t, m in zip(('color', 'normal', 'packed'), near)]
    mat = material('sack_near_done', images)
    for ob in nears.values():
        ob.data.materials[0] = mat
    tinted = material('high', images, tint=True)
    small = {n: high_mesh(f'small_{n}', sacks[n], tinted, 2) for n in BOX_ORDER}
    sand = sand_dome(tinted)
    plain_far = material('sack_far')
    places = far_places()
    made = {key: far_mesh(*key, places[key], plain_far) for key in places}
    far = far_maps(made, small, sand)
    fars = {key: ob for key, (ob, _) in made.items()}
    color['sack_far'] = far[0]
    images = [image(f'sack_far_{t}', to_srgb(m) if t == 'color' else m, t == 'color') for t, m in zip(('color', 'normal', 'packed'), far)]
    mat_far = material('sack_far_done', images)
    for ob in fars.values():
        ob.data.materials[0] = mat_far
    for ob in [*highs.values(), *small.values(), sand]:
        bpy.data.objects.remove(ob, do_unlink=True)
    for old in (plain, plain_far, tinted):
        bpy.data.materials.remove(old)
    mat.name, mat_far.name = 'sack_near', 'sack_far'
    good = check(sacks, nears, fars, color, o.prices)
    out = [*nears.values(), *fars.values()]
    for ob in out:
        ob.hide_render = False
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_yup=True, export_animations=False, export_image_format='AUTO')
    print(OUT, os.path.getsize(OUT), 'bytes')
    if o.blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(o.blend), copy=True)
    if o.shots:
        for im in bpy.data.images:
            if im.name.startswith('sack_'):
                im.filepath_raw, im.file_format = os.path.join(os.path.abspath(o.shots), im.name + '.png'), 'PNG'
                os.makedirs(os.path.abspath(o.shots), exist_ok=True)
                im.save()
        shots(os.path.abspath(o.shots), nears, fars)
    print(f'all: {time.time() - began:.0f} s')
    if not good:
        raise SystemExit(1)


main()
