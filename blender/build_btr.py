"""Build the BTR-80 (data/glb/btr.glb, web/public/btr_meta.json; `tools/pack_glb.sh btr.glb` writes web/public/btr.glb).

The model is made here from nothing: no outside mesh, photo or texture is used. The shape follows public drawings (four
side views, a dimension drawing with the axle distances 1350 + 1700 + 1350 mm) and the public technical data: length
7.65 m, width 2.90 m, track 2.41 m, tyres KI-80A 13.00-18.

Run headless:
    tools/agent_queue.py run heavy --as <name> --why "btr.glb" --max 1800 -- blender -b -P blender/build_btr.py
    tools/pack_glb.sh btr.glb
BTR_VIEWS=<folder> also renders the check views (BTR_VIEWS_ONLY=driver,gunner limits them); BTR_QA=1 runs the mesh checks;
BTR_STATS=1 lists the triangles by line of this script; BTR_BLEND=<file> keeps the scene; BTR_RES=256 = small textures. Needs `rsvg-convert` for the drawing of the instrument panel.

Frame here (Blender): metres; forward +Y, up +Z, right +X; origin on the ground midway between the first and the last
axle. The glTF export (+Y up) gives three.js forward -Z, up +Y, right +X. `three()` converts.

glb contents (children of the root `btr`):
    btr_hull, btr_cabin, btr_glass      static
    lamp_front, lamp_rear               the lenses, own materials, emissive strength 0 (the game raises it)
    btr_turret                          origin on the ring axis, turns about +Y; child btr_guns: origin on the trunnion,
                                        turns about +X (positive = up), with the empties muzzle_kpvt, muzzle_pkt, sight
    btr_wheel_0..7                      FL FR 2L 2R 3L 3R RL RR; origin at the hub, axle along X
    btr_steer, needle_speed, needle_rpm turn about their local +Z, which points to the driver
    door_L_up ... hatch_commander       origin on the hinge; axis and open angle in btr_meta.json
    empties seat_n, eye_n, exit_n, eject
Materials: k16_btr_paint and k16_btr_parts outside, k16_btr_enamel, k16_btr_gear and k16_btr_dash inside, k16_btr_glass,
k16_btr_lamp_front, k16_btr_lamp_rear. The paint and the enamel are light tiling maps; the vertex colours give the hue,
the dust, the mud, the rust and the ambient occlusion.
"""
import bpy, bmesh, json, math, os, random, re, struct, subprocess, sys, tempfile, time
import numpy as np
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, 'data', 'glb')
PUB = os.path.join(ROOT, 'web', 'public')
TEX = os.path.join(RAW, 'btr_tex')               # the drawn textures (made again by each run, not in git)
RES = int(os.environ.get('BTR_RES', '1024'))
V = Vector
MATS = ['k16_btr_paint', 'k16_btr_parts', 'k16_btr_enamel', 'k16_btr_gear', 'k16_btr_dash', 'k16_btr_glass',
        'k16_btr_lamp_front', 'k16_btr_lamp_rear']
PAINT, PARTS, ENAMEL, GEAR, DASH, GLASS, LAMPF, LAMPR = range(8)
TILE = {PAINT: 2.0, ENAMEL: 1.1}                 # metres of one repeat
PATCHES = ['rubber', 'leather', 'gunmetal', 'steel', 'rust', 'canvas', 'wood', 'brass', 'louvre', 'floor', 'mesh', 'black']
DIM = {'black': 0.05, 'gunmetal': 0.42, 'steel': 0.72}   # these patches are drawn light, so that a tint above 1 has room
PATCH_M = 0.5                                    # metres across one patch of the atlas
# Rectangles of the dash picture (1024 x 512 px, y down)
RECTS = {'dash': (0, 0, 1024, 352), 'radio': (0, 352, 224, 160), 'fuses': (224, 352, 128, 160), 'headlamp': (352, 352, 128, 128),
         'amber': (480, 352, 64, 64), 'red': (544, 352, 96, 64), 'view': (640, 352, 128, 64), 'dome': (480, 416, 64, 64),
         'white': (544, 416, 32, 32), 'ammo': (768, 352, 256, 64), 'plate': (640, 416, 128, 96), 'gauge': (576, 416, 64, 64),
         'plate2': (768, 416, 128, 96), 'range': (896, 416, 128, 96)}


def log(*a):
    print(*a, flush=True)


def three(v):
    """Vehicle frame of Blender -> vehicle frame of the game."""
    return [round(v[0], 4), round(v[2], 4), round(-v[1], 4)]


def lin(c):
    """sRGB (0..255 triple or '#rrggbb') -> linear."""
    if isinstance(c, str):
        c = [int(c[i:i + 2], 16) for i in (1, 3, 5)]
    return tuple((x / 255 / 12.92) if x <= 10 else ((x / 255 + 0.055) / 1.055) ** 2.4 for x in c)


# Colours (sRGB), for the light detail maps (mean about 0.86 linear)
GREEN = lin('#4f5a3b')
GREEN2 = lin('#424d32')
DUST = lin('#a29678')
MUD = lin('#6d5d47')
RUST = lin('#7d3f1b')
WHITE = lin('#d9d8cc')
ENAMEL_L = lin('#b9c2b2')        # the light grey-green enamel of the walls
ENAMEL_W = lin('#d3d6ca')        # nearly white: roof
ENAMEL_D = lin('#848d80')
OCHRE = lin('#9a8450')           # the yellow of the optical devices
OD = lin('#59633c')              # ammunition boxes
BLACKP = lin('#2a2b2a')
EDGE = lin('#6b7354')              # the worn edges of the plates
GREY = lin('#8f948f')
REDP = lin('#8e1f16')
ONE = (1.0, 1.0, 1.0)


# ------------------------------------------------------------------------------------------------ mesh builder

def rot(ax, deg):
    return Matrix.Rotation(math.radians(deg), 4, ax)


def at(x, y, z):
    return Matrix.Translation((x, y, z))


def frame(o, z, x=None):
    """Matrix with the origin o, the local Z along z and the local X near x."""
    z = V(z).normalized()
    x = V(x) if x is not None else (V((1, 0, 0)) if abs(z.x) < 0.9 else V((0, 1, 0)))
    x = (x - z * x.dot(z)).normalized()
    y = z.cross(x)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = V(o)
    return m


def newell(p):
    n = V((0, 0, 0))
    for i, a in enumerate(p):
        n += V(a).cross(V(p[(i + 1) % len(p)]))
    return n.normalized()


def fillet(pts, rad, n=3):
    """Rounds the inner corners of a polyline."""
    pts = [V(p) for p in pts]
    out = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        u, w = (a - b), (c - b)
        r = min(rad, u.length * 0.49, w.length * 0.49)
        p, q = b + u.normalized() * r, b + w.normalized() * r
        for i in range(n + 1):
            t = i / n
            out.append(p.lerp(b, t).lerp(b.lerp(q, t), t))
    return out + [pts[-1]]


def rrect(w, h, r, n=2, cx=0, cy=0):
    """Rounded rectangle, counter-clockwise."""
    p = []
    for sx, sy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            p.append((cx + sx * (w / 2 - r) + r * math.cos(a), cy + sy * (h / 2 - r) + r * math.sin(a)))
    return p


def ngon(r, n, a0=0.0, cx=0, cy=0):
    return [(cx + r * math.cos(a0 + 2 * math.pi * i / n), cy + r * math.sin(a0 + 2 * math.pi * i / n)) for i in range(n)]


def inset(poly, d):
    """2D polygon (counter-clockwise) moved inwards by d."""
    out, n = [], len(poly)
    for i in range(n):
        a, b, c = V(poly[i - 1]), V(poly[i]), V(poly[(i + 1) % n])
        u, w = (b - a), (c - b)
        if u.length < 1e-9 or w.length < 1e-9:
            out.append(tuple(b))
            continue
        u, w = u.normalized(), w.normalized()
        n1, n2 = V((-u.y, u.x)), V((-w.y, w.x))
        k = 1 + n1.dot(n2)
        out.append(tuple(b + (n1 + n2) * (d / max(k, 0.3))))
    return out


def in_poly(P, poly):
    x, y = P[:, 0], P[:, 1]
    r = np.zeros(len(P), bool)
    n = len(poly)
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
        c = (y0 > y) != (y1 > y)
        if c.any():
            with np.errstate(divide='ignore', invalid='ignore'):
                r ^= c & (x < (x1 - x0) * (y - y0) / ((y1 - y0) or 1e-12) + x0)
    return r


def poly_dist(P, poly):
    d = np.full(len(P), 1e9)
    for i in range(len(poly)):
        a, b = np.array(poly[i]), np.array(poly[(i + 1) % len(poly)])
        ab = b - a
        t = np.clip(((P - a) @ ab) / max(ab @ ab, 1e-12), 0, 1)
        d = np.minimum(d, np.linalg.norm(P - (a + t[:, None] * ab), axis=1))
    return d


def tri_plane(outer, holes=(), regions=(), step=0.12, extra=()):
    """Triangulates a (nearly) flat 3D polygon with holes, colour regions and inner points every `step` metres.
    Returns [(verts, triangles)] : the face without the regions, then each region."""
    outer = [V(p) for p in outer]
    n = newell(outer)
    o = outer[0].copy()
    ax = max(((outer[i] - outer[i - 1]) for i in range(len(outer))), key=lambda e: e.length).normalized()
    ax = (ax - n * ax.dot(n)).normalized()
    ay = n.cross(ax)
    pts3, pts2, edges, loops = [], [], [], []
    for lp in [outer] + [[V(p) for p in h] for h in holes] + [[V(p) for p in r] for r in regions]:
        base = len(pts3)
        pts3 += lp
        l2 = [((p - o).dot(ax), (p - o).dot(ay)) for p in lp]
        pts2 += l2
        loops.append(l2)
        edges += [(base + i, base + (i + 1) % len(lp)) for i in range(len(lp))]
    ncon = len(pts3)
    A = np.array(loops[0])
    if step:
        lo, hi = A.min(0), A.max(0)
        nx, ny = max(1, round((hi[0] - lo[0]) / step)), max(1, round((hi[1] - lo[1]) / step))
        gx, gy = np.meshgrid(lo[0] + (np.arange(nx) + 0.5) / nx * (hi[0] - lo[0]), lo[1] + (np.arange(ny) + 0.5) / ny * (hi[1] - lo[1]))
        gx[1::2] += (hi[0] - lo[0]) / nx * 0.25
        G = np.stack([gx.ravel(), gy.ravel()], 1)
        ok = in_poly(G, loops[0])
        for h in loops[1:1 + len(holes)]:
            ok &= ~in_poly(G, h)
        for l in loops:
            ok &= poly_dist(G, l) > step * 0.35
        pts2 += [tuple(p) for p in G[ok]]
    for p in extra:
        q = ((V(p) - o).dot(ax), (V(p) - o).dot(ay))
        Q = np.array([q])
        if in_poly(Q, loops[0])[0] and not any(in_poly(Q, h)[0] for h in loops[1:1 + len(holes)]) and min(poly_dist(Q, l)[0] for l in loops) > 0.004:
            pts2.append(q)
    vs, _, fs, ov, _, _ = delaunay_2d_cdt([V(p) for p in pts2], edges, [], 0, 1e-6)
    P3 = []
    for v, src in zip(vs, ov):
        k = min(src) if src else 1 << 30
        P3.append(pts3[k] if k < ncon else o + ax * v[0] + ay * v[1])
    C = np.array([[sum(vs[i][0] for i in f) / 3, sum(vs[i][1] for i in f) / 3] for f in fs])
    keep = in_poly(C, loops[0])
    for h in loops[1:1 + len(holes)]:
        keep &= ~in_poly(C, h)
    lab = np.zeros(len(fs), int)
    for i, r in enumerate(loops[1 + len(holes):]):
        lab[in_poly(C, r)] = i + 1
    out = []
    for k in range(len(regions) + 1):
        idx, vv, ff = {}, [], []
        for f, kp, l in zip(fs, keep, lab):
            if kp and l == k:
                a, b, c = (V(vs[i]) for i in f)
                if abs((b - a).cross(c - a)) < 1e-10:
                    continue
                for i in f:
                    if i not in idx:
                        idx[i] = len(vv)
                        vv.append(P3[i])
                ff.append(tuple(idx[i] for i in f))
        out.append((vv, ff))
    return out


STATS = {} if os.environ.get('BTR_STATS') else None


def count(n):
    """Triangles by the line of the build that made them (BTR_STATS=1)."""
    f = sys._getframe(2)
    own = {'emit', 'box', 'lathe', 'cyl', 'ball', 'tube', 'prism', 'quad', 'torus', 'bolts'}
    while f.f_code.co_name in own:
        f = f.f_back
    k = (f.f_code.co_name, f.f_lineno)
    STATS[k] = STATS.get(k, 0) + n


class B:
    """Collects the primitives of one glTF node. Positions are in the vehicle frame."""

    def __init__(self, name, inside=False, origin=(0, 0, 0)):
        self.name, self.inside, self.origin = name, inside, V(origin)
        self.v, self.c, self.f, self.uv, self.m = [], [], [], [], []
        self.M = Matrix()
        self.key = None              # welding dictionary
        self.rng = random.Random(name)

    def mat(self, m):
        ins = self.inside
        if m == 'paint':
            return (ENAMEL if ins else PAINT), None
        if m in PATCHES:
            return (GEAR if ins else PARTS), m
        if m in RECTS:
            return DASH, m
        if m == 'side':
            return PARTS, m
        return {'glass': GLASS, 'lampf': LAMPF, 'lampr': LAMPR}[m], None

    def emit(self, vs, fs, mat, col, uv=None, M=None, anchor=False):
        """uv: per face a list of (u, v) in metres, or None = projection along the main axis of the face."""
        if STATS is not None:
            count(sum(len(f) - 2 for f in fs))
        mi, patch = self.mat(mat)
        if patch in DIM:
            col = tuple(c * DIM[patch] for c in col)
        T = self.M @ M if M is not None else self.M
        flip = T.determinant() < 0
        W = [T @ V(p) for p in vs]
        if uv is None:
            uv = []
            for f in fs:
                p = [V(vs[i]) for i in f]
                n = newell(p)
                a = max(range(3), key=lambda k: abs(n[k]))
                i, j = ((1, 2), (0, 2), (0, 1))[a]
                uv.append([(q[i], q[j]) for q in p])
        if mi in TILE:
            du, dv = (0, 0) if anchor else (self.rng.random(), self.rng.random())
            uv = [[(u / TILE[mi] + du, v / TILE[mi] + dv) for u, v in l] for l in uv]
        elif patch in PATCHES:
            us = [u for l in uv for u, _ in l]
            ws = [w for l in uv for _, w in l]
            u0, v0 = min(us), min(ws)
            su, sv = min(1 / PATCH_M, 1 / max(max(us) - u0, 1e-6)), min(1 / PATCH_M, 1 / max(max(ws) - v0, 1e-6))
            fu, fv = 1 - (max(us) - u0) * su, 1 - (max(ws) - v0) * sv
            ru, rv = self.rng.random() * fu, self.rng.random() * fv
            k = PATCHES.index(patch)
            px, py = (k % 4) * 0.25, 1 - (k // 4 + 1) * 0.25
            e = 6 / 1024
            uv = [[(px + e + ((u - u0) * su + ru) * (0.25 - 2 * e), py + e + ((v - v0) * sv + rv) * (0.25 - 2 * e)) for u, v in l] for l in uv]
        elif patch == 'side':                   # the strip of the tyre wall: u once around, v from the rim to the shoulder
            uv = [[(u, 0.127 + v * 0.121) for u, v in l] for l in uv]
        elif patch in RECTS:                    # uv 0..1 over the rectangle, v up
            x, y, w, h = RECTS[patch]
            uv = [[((x + 1 + u * (w - 2)) / 1024, 1 - (y + 1 + (1 - v) * (h - 2)) / 512) for u, v in l] for l in uv]
        ids = []
        for p in W:
            if self.key is not None:
                k = (round(p.x, 5), round(p.y, 5), round(p.z, 5), col)
                if k in self.key:
                    ids.append(self.key[k])
                    continue
                self.key[k] = len(self.v)
            ids.append(len(self.v))
            self.v.append(p)
            self.c.append(col)
        for f, l in zip(fs, uv):
            t = [ids[i] for i in f]
            n = V((0, 0, 0))
            for i in range(1, len(t) - 1):
                n += (self.v[t[i]] - self.v[t[0]]).cross(self.v[t[i + 1]] - self.v[t[0]])
            if n.length < 2e-8:                  # a face without an area
                continue
            if flip:
                t, l = t[::-1], l[::-1]
            self.f.append(t)
            self.uv.append(l)
            self.m.append(mi)

    # ---- primitives
    def box(self, c, s, mat='paint', col=GREEN, ch=0.004, M=None):
        """Box with chamfered edges; c = centre, s = sizes."""
        hx, hy, hz = s[0] / 2, s[1] / 2, s[2] / 2
        if max(s) < (0.05 if self.inside else 0.10):     # too small for a chamfer to show
            ch = 0
        ch = 0 if ch <= 0.003 else min(ch, hx * 0.8, hy * 0.8, hz * 0.8)
        T = at(*c) if M is None else M @ at(*c)
        if ch <= 0:
            vs = [(x, y, z) for z in (-hz, hz) for y in (-hy, hy) for x in (-hx, hx)]
            return self.emit(vs, [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)], mat, col, M=T)
        vs, ix = [], {}
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    for a in range(3):
                        ix[(sx, sy, sz, a)] = len(vs)
                        vs.append((sx * (hx if a == 0 else hx - ch), sy * (hy if a == 1 else hy - ch), sz * (hz if a == 2 else hz - ch)))
        fs = []

        def add(k):
            p = [V(vs[i]) for i in k]
            if newell(p).dot(sum(p, V((0, 0, 0)))) < 0:
                k = k[::-1]
            fs.append(tuple(k))
        for a in range(3):
            i, j = [k for k in range(3) if k != a]
            for s0 in (-1, 1):
                q = []
                for si, sj in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    k = [0, 0, 0]
                    k[a], k[i], k[j] = s0, si, sj
                    q.append(ix[(*k, a)])
                add(q)
                for s1 in (-1, 1):           # the edge along a between the faces i and j
                    k0, k1 = [0, 0, 0], [0, 0, 0]
                    k0[a], k1[a] = -1, 1
                    k0[i] = k1[i] = s0
                    k0[j] = k1[j] = s1
                    add([ix[(*k0, i)], ix[(*k1, i)], ix[(*k1, j)], ix[(*k0, j)]])
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    add([ix[(sx, sy, sz, a)] for a in range(3)])
        self.emit(vs, fs, mat, col, M=T)

    def lathe(self, o, axis, prof, mat='paint', col=GREEN, seg=16, M=None, a0=0.0, arc=360, rect=False):
        """Revolves prof = [(r, t)] about the axis through o; t runs along the axis. r = 0 makes a pole."""
        T = frame(o, axis)
        if M is not None:
            T = M @ T
        vs, rings = [], []
        full = arc >= 360
        n = seg if full else seg + 1
        for r, t in prof:
            if r <= 1e-6:
                rings.append([len(vs)] * n)
                vs.append((0, 0, t))
            else:
                rings.append(list(range(len(vs), len(vs) + n)))
                for j in range(n):
                    a = a0 + math.radians(arc) * j / seg
                    vs.append((r * math.cos(a), r * math.sin(a), t))
        L = [0.0]
        for (r0, t0), (r1, t1) in zip(prof, prof[1:]):
            L.append(L[-1] + math.hypot(r1 - r0, t1 - t0))
        rm = max(r for r, _ in prof)
        fs, uv = [], []
        for i in range(len(prof) - 1):
            p0, p1 = prof[i][0] <= 1e-6, prof[i + 1][0] <= 1e-6
            if p0 and p1:
                continue
            for j in range(seg):
                k = (j + 1) % n
                u0, u1 = math.radians(arc) * rm * j / seg, math.radians(arc) * rm * (j + 1) / seg
                q = [(rings[i][j], (u0, L[i])), (rings[i][k], (u1, L[i])), (rings[i + 1][k], (u1, L[i + 1])), (rings[i + 1][j], (u0, L[i + 1]))]
                if p0:
                    q = [q[0], q[2], q[3]]
                elif p1:
                    q = [q[0], q[1], q[2]]
                fs.append(tuple(a for a, _ in q))
                if rect:                  # flat picture: projection along the axis
                    uv.append([(vs[a][0] / rm / 2 + 0.5, vs[a][1] / rm / 2 + 0.5) for a, _ in q])
                else:
                    uv.append([b for _, b in q])
        self.emit(vs, fs, mat, col, uv, T)

    def cyl(self, p0, p1, r, mat='paint', col=GREEN, seg=12, r1=None, ch=0.0, caps=(1, 1), M=None):
        p0, p1 = V(p0), V(p1)
        h = (p1 - p0).length
        r1 = r if r1 is None else r1
        prof = [(r, 0), (r1, h)]
        if ch:
            prof = [(r - ch, 0), (r, ch), (r1, h - ch), (r1 - ch, h)]
        if caps[0]:
            prof = [(0, 0)] + prof
        if caps[1]:
            prof = prof + [(0, h)]
        self.lathe(p0, p1 - p0, prof, mat, col, seg, M)

    def ball(self, c, r, mat='paint', col=GREEN, seg=12, rings=6, M=None, axis=(0, 0, 1), t0=-1.0, t1=1.0):
        a0, a1 = math.asin(t0), math.asin(t1)
        self.lathe(c, axis, [(r * math.cos(a) if abs(abs(math.sin(a)) - 1) > 1e-6 else 0, r * math.sin(a)) for a in
                             (a0 + (a1 - a0) * i / rings for i in range(rings + 1))], mat, col, seg, M)

    def tube(self, pts, r, mat='paint', col=GREEN, seg=6, rad=0.03, n=2, caps=True, M=None, wave=0.0):
        """Tube along a polyline with rounded corners; wave > 0 = a corrugated hose."""
        pts = fillet(pts, rad, n) if rad else [V(p) for p in pts]
        P = [pts[0]]
        for p in pts[1:]:
            if (p - P[-1]).length > 1e-5:
                P.append(p)
        if wave:
            Q, d = [P[0]], 0.019
            for a, b in zip(P, P[1:]):
                k = max(1, round((b - a).length / d))
                Q += [a.lerp(b, (i + 1) / k) for i in range(k)]
            P = Q
        vs, fs, uv = [], [], []
        t = (P[1] - P[0]).normalized()
        x = t.orthogonal().normalized()
        L = 0
        ls = []
        for i, p in enumerate(P):
            d = ((P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)])).normalized()
            x = (x - d * x.dot(d)).normalized()
            y = d.cross(x)
            k = 1.0
            if 0 < i < len(P) - 1:
                k = 1 / max(0.6, math.cos((P[i + 1] - p).angle(p - P[i - 1]) / 2))
            rr = r * (1 + wave * (1 if i % 2 else -1)) if wave else r
            for j in range(seg):
                a = 2 * math.pi * j / seg
                vs.append(p + (x * math.cos(a) + y * math.sin(a)) * rr * (k if not wave else 1))
            if i:
                L += (p - P[i - 1]).length
            ls.append(L)
        for i in range(len(P) - 1):
            for j in range(seg):
                k = (j + 1) % seg
                fs.append((i * seg + j, i * seg + k, (i + 1) * seg + k, (i + 1) * seg + j))
                u0, u1 = 2 * math.pi * r * j / seg, 2 * math.pi * r * (j + 1) / seg
                uv.append([(u0, ls[i]), (u1, ls[i]), (u1, ls[i + 1]), (u0, ls[i + 1])])
        if caps:
            m = (len(P) - 1) * seg
            fs += [tuple(range(seg))[::-1], tuple(range(m, m + seg))]
            uv += [[(0, 0)] * seg, [(0, 0)] * seg]
        self.emit(vs, fs, mat, col, uv, M)

    def prism(self, poly, h, M, mat='paint', col=GREEN, ch=0.004, back=False, z0=0.0):
        """Extrudes a 2D polygon (counter-clockwise) along the local Z of M from z0 to h, with a chamfer at the top.
        back = also the face at z0, for a part that does not lie on another one."""
        n = len(poly)
        rings = [[(x, y, z0) for x, y in poly]]
        if ch:
            rings += [[(x, y, h - ch) for x, y in poly], [(x, y, h) for x, y in inset(poly, ch)]]
        else:
            rings += [[(x, y, h) for x, y in poly]]
        vs = [p for r in rings for p in r]
        fs = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(rings) - 1) for j in range(n)]
        # flat faces: triangles of the 2D triangulation (the polygon can be concave)
        m = (len(rings) - 1) * n
        _, _, tf, ov, _, _ = delaunay_2d_cdt([V(v[:2]) for v in vs[m:]], [], [tuple(range(n))], 1, 1e-7)
        top = [tuple(min(ov[i]) for i in f) for f in tf if all(ov[i] for i in f)]
        fs += [tuple(m + i for i in f) for f in top]
        if back:
            fs += [tuple(reversed(f)) for f in top]
        self.emit(vs, fs, mat, col, M=M)

    def quad(self, pts, mat, col=ONE, uv=((0, 0), (1, 0), (1, 1), (0, 1)), M=None):
        self.emit(pts, [(0, 1, 2, 3)], mat, col, [list(uv)], M)

    def torus(self, c, axis, R, r, mat='paint', col=GREEN, seg=24, sec=8, M=None):
        T = frame(c, axis)
        if M is not None:
            T = M @ T
        vs = [((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b))
              for a in (2 * math.pi * i / seg for i in range(seg)) for b in (2 * math.pi * j / sec for j in range(sec))]
        fs, uv = [], []
        for i in range(seg):
            for j in range(sec):
                k, l = (i + 1) % seg, (j + 1) % sec
                fs.append((i * sec + j, k * sec + j, k * sec + l, i * sec + l))
                uv.append([(R * 6.283 * a / seg, r * 6.283 * b / sec) for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))])
        self.emit(vs, fs, mat, col, uv, T)

    def bolts(self, pts, axis, r=0.008, h=0.006, mat='paint', col=GREEN, M=None):
        for p in pts:
            self.lathe(p, axis, [(r, -0.002), (r * 0.8, h), (0, h)], mat, col, 6, M)

    def sides(self, fn):
        """Runs fn(+1) as it is and fn(-1) mirrored in X."""
        fn(1)
        keep = self.M
        self.M = Matrix.Scale(-1, 4, (1, 0, 0)) @ keep
        fn(-1)
        self.M = keep

    def tris(self):
        return sum(len(f) - 2 for f in self.f)


# ------------------------------------------------------------------------------------------------ textures (numpy)

def fbm(n, beta, seed, lo=1, hi=None, sx=1.0, sy=1.0):
    """Tiling noise with the spectrum 1/f^beta, scaled to mean 0, deviation 1. sx, sy > 1 stretch it."""
    rng = np.random.default_rng(seed)
    fx = np.fft.fftfreq(n) * n
    f = np.hypot(fx[None, :] * sx, fx[:, None] * sy)
    amp = np.where((f >= lo) & (f <= (hi or n)), 1 / np.maximum(f, 1) ** beta, 0)
    a = np.fft.ifft2(np.fft.fft2(rng.standard_normal((n, n))) * amp).real
    return ((a - a.mean()) / a.std()).astype(np.float32)


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def scratches(n, count, seed, lmin, lmax, wmin, wmax, drift=0.3):
    """Mask of thin scratches, tiling."""
    rng = np.random.default_rng(seed)
    m = np.zeros((n, n), np.float32)
    for _ in range(count):
        L, a = rng.uniform(lmin, lmax), rng.uniform(0, math.pi)
        x, y, w, s = rng.uniform(0, n), rng.uniform(0, n), rng.uniform(wmin, wmax), rng.uniform(0.3, 1)
        k = int(L * 1.5) + 2
        t = np.linspace(0, 1, k)
        a2 = a + rng.normal(0, drift) * t
        px, py = x + np.cumsum(np.cos(a2)) * L / k, y + np.cumsum(np.sin(a2)) * L / k
        fade = s * np.minimum(1, 4 * np.minimum(t, 1 - t))
        r = int(math.ceil(w))
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                qx, qy = np.round(px + dx), np.round(py + dy)
                d = np.hypot(qx - px, qy - py)
                v = fade * np.clip(w - d + 0.5, 0, 1)
                np.maximum.at(m, (qy.astype(int) % n, qx.astype(int) % n), v)
    return m


def blur(a, k):
    n = a.shape[0]
    f2 = np.fft.fftfreq(n)[None, :] ** 2 + np.fft.fftfreq(n)[:, None] ** 2
    return np.fft.ifft2(np.fft.fft2(a) * np.exp(-2 * (math.pi * k) ** 2 * f2)).real.astype(np.float32)


def normal_map(h, px_m, tile=True):
    """h: heights in metres, row 0 at the bottom; px_m: pixels per metre."""
    if tile:
        dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * px_m / 2
        dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * px_m / 2
    else:
        dy, dx = np.gradient(h * px_m)
    nz = 1 / np.sqrt(dx * dx + dy * dy + 1)
    return np.stack([-dx * nz * 0.5 + 0.5, -dy * nz * 0.5 + 0.5, nz * 0.5 + 0.5], 2)


def mixc(a, b, t):
    return a * (1 - t[..., None]) + np.asarray(b, np.float32) * t[..., None]


def tex_paint(n):
    """Worn thick brush and spray paint on rolled armour, 2 m, light: the vertex colour gives the hue."""
    k = n / 1024
    big, mid, fine = fbm(n, 1.6, 1, 2, 24), fbm(n, 1.0, 2, 12, 200), fbm(n, 0.3, 3, 60)
    chipn = fbm(n, 1.0, 4, 10, 260)
    where = ss(0.3, 1.8, fbm(n, 1.4, 5, 2, 14))
    chips = ss(2.75, 2.92, chipn + where * 0.85)
    rim = np.clip(ss(2.35, 2.7, chipn + where * 0.75) - chips, 0, 1)
    scr = scratches(n, 150, 6, 20 * k, 190 * k, 0.35, 1.0)
    dust = ss(-0.2, 2.2, big + mid * 0.45)
    c = np.full((n, n, 3), 0.90, np.float32) * (1 + 0.035 * big + 0.03 * mid + 0.02 * fine)[..., None]
    c = mixc(c, (0.96, 0.93, 0.86), dust * 0.30)
    c = mixc(c, (0.99, 0.98, 0.95), rim * 0.55)
    c = mixc(c, (0.40, 0.33, 0.27), chips * 0.92)
    c = mixc(c, (0.98, 0.97, 0.93), scr * 0.5)
    h = big * 0.00035 + mid * 0.00010 + fine * 0.000035 - chips * 0.00035 - scr * 0.00018
    rough = np.clip(0.66 + 0.08 * dust + 0.03 * mid + 0.03 * fine - chips * 0.12 - scr * 0.10, 0.3, 1)
    metal = chips * 0.35
    return c, h, rough, metal, n / 2.0


def tex_enamel(n):
    """Glossy enamel over castings and sheet, 1.1 m, light: scuffs, grime in patches, chips to the dark steel."""
    k = n / 1024
    big, mid, fine = fbm(n, 1.5, 11, 2, 20), fbm(n, 1.0, 12, 12, 160), fbm(n, 0.2, 13, 80)
    chipn, where = fbm(n, 0.85, 14, 12, 300), ss(0.2, 1.9, fbm(n, 1.4, 15, 2, 10))
    chips = ss(2.55, 2.7, chipn + where * 0.8)
    rim = np.clip(ss(2.2, 2.5, chipn + where * 0.8) - chips, 0, 1)
    scr = scratches(n, 110, 16, 15 * k, 160 * k, 0.35, 0.9)
    grime = ss(0.2, 2.4, big + 0.6 * mid)
    c = np.full((n, n, 3), 0.90, np.float32) * (1 + 0.02 * big + 0.02 * mid + 0.012 * fine)[..., None]
    c = mixc(c, (0.62, 0.55, 0.44), grime * 0.42)
    c = mixc(c, (0.98, 0.98, 0.97), rim * 0.4)
    c = mixc(c, (0.30, 0.27, 0.24), chips * 0.9)
    c = mixc(c, (0.45, 0.42, 0.38), scr * 0.45)
    orange = fbm(n, 0.0, 17, 60, 150)
    h = big * 0.00022 + orange * 0.00004 + fine * 0.00001 - chips * 0.0003 - scr * 0.00015
    rough = np.clip(0.43 + 0.2 * grime + 0.03 * mid + 0.02 * fine + chips * 0.25 + scr * 0.15, 0.25, 1)
    return c, h, rough, chips * 0.3, n / 1.1


def tex_parts(n):
    """The atlas of the small parts: 4 x 3 patches of 0.5 m, below them the side wall of the tyre and the trodden mud."""
    q = n // 4
    C, H = np.full((n, n, 3), 0.5, np.float32), np.zeros((n, n), np.float32)
    R, MT = np.full((n, n), 0.7, np.float32), np.zeros((n, n), np.float32)
    y, x = np.mgrid[0:q, 0:q] / q

    def put(name, c, h, r, m):
        i = PATCHES.index(name)
        x0, y0 = (i % 4) * q, n - (i // 4 + 1) * q
        s = np.s_[y0:y0 + q, x0:x0 + q]
        C[s], H[s], R[s], MT[s] = np.clip(c, 0, 1), h, np.clip(r, 0.05, 1), np.clip(m, 0, 1)

    def flat(rgb, *mods):
        c = np.ones((q, q, 3), np.float32) * np.array([v / 255 for v in rgb], np.float32)
        for m in mods:
            c = c * (1 + m[..., None])
        return c
    a, b, d = fbm(q, 1.4, 21, 2, 20), fbm(q, 0.9, 22, 8, 90), fbm(q, 0.1, 23, 30)
    sc = scratches(q, 60, 24, 12, 90, 0.35, 0.8)
    wear = ss(0.7, 2.0, a + 0.7 * b)
    put('rubber', mixc(flat((48, 47, 45), 0.06 * b, 0.05 * d), (0.44, 0.39, 0.32), ss(-0.4, 2.6, a * 0.5 + 0.6 * b) * 0.40), a * 0.0004 + d * 0.0001, 0.86 + 0.05 * b, a * 0)
    crease = np.abs(fbm(q, 1.3, 25, 3, 40))
    put('leather', mixc(flat((52, 44, 38), 0.08 * b, 0.05 * d), (0.34, 0.28, 0.22), ss(0.2, 2.6, a) * 0.30), -np.exp(-crease * 9) * 0.0012 + d * 0.00012, 0.5 + 0.1 * a * 0.3 + 0.08 * b, a * 0)
    put('gunmetal', mixc(flat((112, 113, 118), 0.05 * b), (0.78, 0.76, 0.74), np.clip(wear * 0.4 + sc * 0.6, 0, 1)), -sc * 0.0002 + d * 0.00004, 0.44 + 0.05 * b - sc * 0.08, 0.35 + wear * 0.45)
    put('steel', mixc(flat((178, 175, 168), 0.05 * b), (0.52, 0.47, 0.41), ss(0.8, 2.6, a * 0.5 + 0.7 * b) * 0.35), -sc * 0.0003 + b * 0.0001, 0.42 + 0.12 * wear + 0.04 * b, 0.92 + 0 * a)
    put('rust', mixc(flat((104, 70, 48), 0.12 * b, 0.1 * d), (0.26, 0.20, 0.17), ss(-0.3, 1.6, a) * 0.75), b * 0.0004 + d * 0.0002, 0.86 + 0.05 * b, 0.1 + 0 * a)
    weave = 0.5 + 0.25 * (np.sin(x * 2 * math.pi * 64) + np.sin(y * 2 * math.pi * 64))
    put('canvas', mixc(flat((116, 106, 78), 0.06 * a, 0.10 * (weave - 0.5), 0.05 * d), (0.27, 0.24, 0.18), ss(0.5, 2.3, a) * 0.6), weave * 0.0006 + fbm(q, 1.8, 26, 2, 14) * 0.003, 0.93 + 0 * a, a * 0)
    grain = fbm(q, 1.0, 27, 2, 120, sx=1.0, sy=0.06)
    put('wood', mixc(flat((150, 112, 72), 0.10 * grain, 0.03 * d), (0.27, 0.21, 0.15), ss(0.2, 2, a) * 0.6), grain * 0.0002, 0.7 + 0.05 * grain, a * 0)
    put('brass', mixc(flat((178, 140, 74), 0.05 * b), (0.33, 0.27, 0.16), ss(0.4, 2, a) * 0.5), d * 0.00004, 0.36 + 0.08 * b, 0.9 + 0 * a)
    lou = (y * 14) % 1
    put('louvre', flat((150, 156, 142), 0.05 * b) * (0.25 + 0.75 * ss(0.25, 0.6, lou))[..., None], np.where(lou > 0.35, (lou - 0.35) * 0.018, 0), 0.6 + 0.05 * b, a * 0)
    u, w = (x * 12) % 1 - 0.5, (y * 12) % 1 - 0.5
    odd = ((np.floor(x * 12) + np.floor(y * 12)) % 2) > 0
    e0, e1 = np.where(odd, u, w), np.where(odd, w, u)
    bump = ss(0, 0.25, 1 - (e0 / 0.42) ** 2 - (e1 / 0.13) ** 2)
    put('floor', mixc(flat((104, 106, 100), 0.08 * b), (0.40, 0.34, 0.26), np.clip(ss(-0.4, 1.8, a) - bump * 0.6, 0, 1) * 0.8) * (0.85 + 0.35 * bump)[..., None], bump * 0.0022, 0.72 - 0.2 * bump + 0.05 * b, 0.25 * bump)
    gm = np.maximum(np.abs(((x * 28) % 1) - 0.5), np.abs(((y * 28) % 1) - 0.5))
    wire = ss(0.30, 0.40, gm)
    put('mesh', flat((92, 96, 86), 0.05 * b) * (0.12 + 0.88 * wire)[..., None], wire * 0.003, 0.7 + 0 * a, a * 0)
    put('black', flat((118, 118, 118), 0.1 * b), a * 0, 0.8 + 0 * a, a * 0)
    # the side wall: v = 0 at the rim .. 1 at the shoulder, u once around
    h8 = n // 8
    yy, xx = np.mgrid[0:h8, 0:n]
    v, un = yy / h8, xx / n
    s = np.s_[n // 8:n // 8 + h8, :]
    g = np.tile(fbm(n, 1.2, 31, 4, 200)[:h8], (1, 1))
    ribs = sum(np.exp(-((v - c0) / 0.02) ** 2) for c0 in (0.08, 0.30, 0.86))
    C[s] = mixc(np.ones((h8, n, 3), np.float32) * np.array([0.16, 0.155, 0.15], np.float32) * (1 + 0.05 * g)[..., None], (0.50, 0.43, 0.34), np.clip(ss(0.25, 1.0, v + 0.18 * g) * 0.75, 0, 1))
    H[s] = ribs * 0.002 + np.where((v > 0.62) & (v < 0.84), 0.003 * ss(0.35, 0.5, np.abs(((un * 60) % 1) - 0.5) * 2), 0)
    R[s], MT[s] = 0.88, 0
    s = np.s_[0:n // 8, :]
    g = fbm(n, 1.1, 33, 3, 250)[:n // 8]
    C[s] = np.array([0.42, 0.36, 0.27], np.float32) * (1 + 0.14 * g)[..., None]
    H[s], R[s], MT[s] = g * 0.003, 0.95, 0
    lab = svg_png(f'<svg xmlns="http://www.w3.org/2000/svg" width="{n}" height="{h8}"><rect width="100%" height="100%" fill="#000"/>'
                  + ''.join(f'<text x="{n * k / 4 + 20}" y="{h8 * 0.62}" font-family="DejaVu Sans" font-weight="bold" font-size="{h8 * 0.2}" letter-spacing="4" fill="#fff">{t}</text>'
                            for k, t in enumerate(('13.00-18', 'КИ-80А', '13.00-18', 'КИ-80А'))) + '</svg>')
    s = np.s_[n // 8:n // 8 + h8, :]
    H[s] += lab[..., 0] * 0.0015
    C[s] = np.clip(C[s] * (1 + 0.5 * lab[..., :1]), 0, 1)
    return C, H, R, MT, q / PATCH_M


def pixels(path):
    img = bpy.data.images.load(path)
    img.colorspace_settings.name = 'Non-Color'
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    return a.reshape(h, w, 4)


def svg_png(svg, path=None):
    """Draws an SVG with rsvg-convert; returns the pixels, row 0 = bottom."""
    d = tempfile.mkdtemp()
    s, p = os.path.join(d, 'a.svg'), path or os.path.join(d, 'a.png')
    with open(s, 'w', encoding='utf-8') as fh:
        fh.write(svg)
    subprocess.run(['rsvg-convert', '-o', p, s], check=True)
    return pixels(p)


def save_png(name, arr, noncolor):
    h, w, c = arr.shape
    if c == 3:
        arr = np.concatenate([arr, np.ones((h, w, 1), np.float32)], 2)
    img = bpy.data.images.new(name, w, h, alpha=False)
    if noncolor:
        img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(np.clip(arr, 0, 1).astype(np.float32).ravel())
    ext = 'png' if noncolor else 'jpg'
    img.filepath_raw = os.path.join(TEX, f'{name}.{ext}')
    img.file_format = 'PNG' if noncolor else 'JPEG'
    img.save(**({} if noncolor else {'quality': 92}))
    bpy.data.images.remove(img)
    return os.path.join(TEX, f'{name}.{ext}')


def make_textures():
    out = {}
    os.makedirs(TEX, exist_ok=True)
    for key, fn in (('paint', tex_paint), ('enamel', tex_enamel), ('parts', tex_parts)):
        c, h, r, m, pm = fn(RES)
        out[key] = dict(col=save_png(f'btr_{key}_color', c, False), nrm=save_png(f'btr_{key}_normal', normal_map(h, pm, key != 'parts'), True),
                        orm=save_png(f'btr_{key}_orm', np.stack([np.ones_like(r), r, m], 2), True))
    out['dash'] = dict(col=save_png('btr_dash_color', svg_png(dash_svg(False))[..., :3], False),
                       emi=save_png('btr_dash_glow', svg_png(dash_svg(True))[..., :3], False))
    return out


# ------------------------------------------------------------------------------------------------ the instrument panel (SVG)

DASH_W, DASH_H = 0.92, 0.316                     # m, 1024 x 352 px
DIALS = dict(rpm=(635, 106, 60), tyre=(784, 106, 60), speed=(915, 107, 53), oil=(295, 106, 37), oilt=(376, 106, 37), water=(455, 108, 37),
             volt=(382, 216, 33), air=(568, 240, 31), amp=(292, 216, 33))
SWEEP = 135                                      # degrees each side of "up"
LAMPS = [(83, 79, '#3d8f4a'), (115, 79, '#3d8f4a'), (179, 79, '#b0302a'), (179, 126, '#b0302a'), (83, 171, '#b98a2a'), (115, 171, '#b98a2a'),
         (149, 171, '#b0302a'), (180, 171, '#3d8f4a'), (213, 171, '#b98a2a'), (244, 171, '#b0302a'), (488, 172, '#3f64b0'), (802, 226, '#b0302a'),
         (868, 240, '#3d8f4a')]
TOGGLES = [(74, 238), (104, 238), (137, 238), (167, 238), (195, 238), (147, 100), (375, 278), (409, 278), (443, 278), (475, 278), (664, 275),
           (693, 275), (723, 275)]
KNOBS = [(77, 297, 11), (122, 297, 11), (205, 297, 11), (281, 305, 16), (568, 312, 14), (763, 275, 14), (802, 288, 14), (964, 170, 9)]


def dash_svg(glow):
    o = []
    w = o.append
    ink = '#7f9a70' if glow else '#e6e4d6'
    F = "font-family='DejaVu Sans Condensed, DejaVu Sans' font-weight='bold'"

    def text(x, y, s, size=9, fill=None, anchor='middle', rot=0):
        w(f"<text x='{x}' y='{y}' {F} font-size='{size}' text-anchor='{anchor}' fill='{fill or ink}'" + (f" transform='rotate({rot} {x} {y})'" if rot else '') + f">{s}</text>")

    def plate(x, y, bw, bh, s, size=7.5):
        if glow:
            return
        w(f"<rect x='{x - bw / 2}' y='{y - bh / 2}' width='{bw}' height='{bh}' rx='1.5' fill='#26282a' stroke='#8d9390' stroke-width='.8'/>")
        for i, t in enumerate(s.split('|')):
            text(x, y - (s.count('|') * size * 0.55) + i * size * 1.1 + size * 0.35, t, size, '#d9d8cc')

    def dial(x, y, r, vals, unit, needle=None, red=None, sub=2):
        if not glow:
            w(f"<circle cx='{x}' cy='{y}' r='{r + 3}' fill='#101112'/><circle cx='{x}' cy='{y}' r='{r}' fill='#1a1b1c'/>")
        n = len(vals) - 1
        if red:
            a0, a1 = (math.radians(-SWEEP + 2 * SWEEP * t - 90) for t in red)
            R = r * 0.9
            w(f"<path d='M{x + R * math.cos(a0)} {y + R * math.sin(a0)} A{R} {R} 0 0 1 {x + R * math.cos(a1)} {y + R * math.sin(a1)}' stroke='{'#6a1712' if glow else '#b3261c'}' stroke-width='{r * 0.08}' fill='none'/>")
        for i in range(n * sub * 2 + 1):
            a = math.radians(-SWEEP + 2 * SWEEP * i / (n * sub * 2) - 90)
            big = i % (sub * 2) == 0
            r0 = r * (0.74 if big else 0.84 if i % 2 == 0 else 0.88)
            w(f"<line x1='{x + r0 * math.cos(a)}' y1='{y + r0 * math.sin(a)}' x2='{x + r * 0.93 * math.cos(a)}' y2='{y + r * 0.93 * math.sin(a)}' stroke='{ink}' stroke-width='{1.8 if big else 0.9}'/>")
        for i, t in enumerate(vals):
            a = math.radians(-SWEEP + 2 * SWEEP * i / n - 90)
            text(x + r * 0.56 * math.cos(a), y + r * 0.56 * math.sin(a) + r * 0.08, t, max(7, r * 0.21))
        text(x, y + r * 0.62, unit, max(6, r * 0.15))
        if needle is not None:
            a = math.radians(-SWEEP + 2 * SWEEP * needle - 90)
            w(f"<line x1='{x - r * 0.2 * math.cos(a)}' y1='{y - r * 0.2 * math.sin(a)}' x2='{x + r * 0.8 * math.cos(a)}' y2='{y + r * 0.8 * math.sin(a)}' stroke='{'#8a8a78' if glow else '#efece0'}' stroke-width='2'/>")
            if not glow:
                w(f"<circle cx='{x}' cy='{y}' r='{r * 0.13}' fill='#0a0a0a' stroke='#444' stroke-width='.6'/>")
    if glow:
        w("<rect width='1024' height='512' fill='#000'/>")
    else:
        w("<defs><linearGradient id='sky' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#b9cdd8'/><stop offset='.62' stop-color='#d8dcd6'/>"
          "<stop offset='.66' stop-color='#5f6a4c'/><stop offset='1' stop-color='#7d7a5f'/></linearGradient>"
          "<radialGradient id='hl'><stop offset='0' stop-color='#fffdf0'/><stop offset='.18' stop-color='#f4f1e2'/><stop offset='.5' stop-color='#b9bcb8'/><stop offset='1' stop-color='#6f7472'/></radialGradient>"
          "<radialGradient id='dm'><stop offset='0' stop-color='#fbf6e4'/><stop offset='1' stop-color='#cfc9b4'/></radialGradient>"
          "<filter id='g' x='0' y='0' width='1' height='1'><feTurbulence type='fractalNoise' baseFrequency='.045' numOctaves='5' seed='4'/>"
          "<feColorMatrix values='0 0 0 0 .22  0 0 0 0 .19  0 0 0 0 .14  1.5 0 0 0 -.62'/></filter></defs>")
        w("<rect width='1024' height='512' fill='#8b918c'/><rect width='1024' height='352' fill='#8c948f'/>")
        w("<rect x='54' y='45' width='458' height='292' rx='14' fill='#858d88' stroke='#5f6662' stroke-width='2'/>")
        w("<path d='M640 192 H930 Q962 192 962 220 V322 Q962 338 946 338 H640 Q626 338 626 324 V206 Q626 192 640 192Z' fill='#858d88' stroke='#5f6662' stroke-width='2'/>")
        w("<rect x='92' y='4' width='364' height='30' rx='4' fill='#7d8580' stroke='#565c59' stroke-width='1.5'/>")
    dial(*DIALS['rpm'], ['0', '5', '10', '15', '20', '25', '30', '35', '40'], 'х100 об/мин', None, (0.66, 1))
    dial(*DIALS['tyre'], ['0', '1', '2', '3', '4', '5', '6'], 'ШИНЫ кгс/см²', 0.47)
    dial(*DIALS['speed'], ['0', '20', '40', '60', '80', '100'], 'км/ч', None)
    dial(*DIALS['oil'], ['0', '5', '10', '15'], 'кгс/см²', 0.42, (0, 0.12))
    dial(*DIALS['oilt'], ['40', '80', '120'], '°C', 0.40, (0.85, 1))
    dial(*DIALS['water'], ['40', '80', '120'], '°C', 0.52, (0.8, 1))
    dial(*DIALS['volt'], ['0', '15', '30'], 'В', 0.80)
    dial(*DIALS['air'], ['0', '5', '10'], 'кгс/см²', 0.66)
    dial(*DIALS['amp'], ['-', '0', '+'], 'А', 0.55)
    if not glow:
        w("<rect x='838' y='118' width='0' height='0'/>")
        w("<rect x='895' y='127' width='40' height='11' fill='#0b0b0b' stroke='#555' stroke-width='.6'/>")
        text(915, 136, '16 044', 9, '#eee')
        for x, y, c in LAMPS:
            w(f"<circle cx='{x}' cy='{y}' r='9' fill='#2b2d2c'/><circle cx='{x}' cy='{y}' r='6.5' fill='{c}'/>")
        for x, y in TOGGLES:
            w(f"<circle cx='{x}' cy='{y}' r='8' fill='#6f7572' stroke='#3f4341' stroke-width='1.2'/>")
        for x, y, r in KNOBS:
            w(f"<circle cx='{x}' cy='{y}' r='{r + 2}' fill='#6c726f'/>")
        plate(98, 100, 66, 14, 'КРАНЫ КИНГСТ.')
        plate(179, 100, 48, 10, 'ПОЖАР')
        plate(179, 146, 56, 10, 'ТОРМОЗА')
        plate(335, 154, 60, 11, 'МАСЛО')
        plate(455, 154, 42, 11, 'ВОДА')
        plate(98, 192, 66, 11, 'ВОДА В КОРП.')
        plate(165, 192, 60, 11, 'БЛОКИРОВКА')
        plate(234, 192, 58, 11, 'ДАВЛ. МАСЛА')
        plate(90, 260, 62, 15, 'ВЕНТИЛЯТОР|НАГНЕТАТЕЛЬ', 6)
        plate(166, 260, 72, 15, 'НАСОСЫ|ВОДООТКАЧКИ', 6)
        plate(77, 321, 44, 10, 'МАССА')
        plate(122, 321, 44, 10, 'СТАРТЕР')
        plate(205, 321, 40, 10, 'ЭФУ')
        plate(236, 250, 26, 58, 'ПЕРЕД|ВКЛ.|КОЛЕС|СНИЗИТЬ|СКОР.', 6)
        plate(425, 306, 118, 13, 'ПРЕДОХРАНИТЕЛИ')
        plate(488, 200, 46, 14, 'ДАЛЬНИЙ|СВЕТ', 6)
        plate(568, 338, 62, 12, 'ОСВЕЩЕНИЕ')
        plate(693, 300, 92, 15, 'ВОДОМЕТ · ЛЕБЕДКА', 7)
        plate(763, 305, 44, 11, 'ФАРЫ')
        plate(806, 316, 58, 11, 'ЖАЛЮЗИ')
        plate(868, 262, 40, 11, 'ЭФУ')
        plate(910, 316, 66, 11, 'ОТОПИТЕЛЬ')
        plate(274, 19, 340, 18, 'БТР-80   № 2414016    ЗАВОД-ИЗГОТОВИТЕЛЬ  1987', 11)
        w("<rect x='20' y='44' width='0' height='0'/><rect width='1024' height='352' filter='url(#g)'/>")
        # the radio R-173
        w("<rect x='0' y='352' width='224' height='160' fill='#5e6648'/><rect x='10' y='362' width='204' height='140' rx='4' fill='#566043' stroke='#3c432d' stroke-width='2'/>")
        w("<rect x='22' y='374' width='86' height='26' fill='#101a12' stroke='#23291a' stroke-width='2'/>")
        text(65, 395, '4 6 7 0 0', 18, '#c7e07a')
        for i in range(10):
            x, y = 26 + (i % 5) * 18, 408 + (i // 5) * 18
            w(f"<rect x='{x}' y='{y}' width='14' height='14' rx='2' fill='#d8b23a' stroke='#3a3a2a'/>")
            text(x + 7, y + 11, str(i), 9, '#1a1a1a')
        for i in range(3):
            w(f"<circle cx='{136 + i * 30}' cy='386' r='11' fill='#1a1b19' stroke='#7c8468' stroke-width='1.5'/><line x1='{136 + i * 30}' y1='386' x2='{136 + i * 30}' y2='377' stroke='#e8e6da' stroke-width='1.6'/>")
        for i in range(4):
            w(f"<circle cx='{34 + i * 24}' cy='474' r='9' fill='#262822' stroke='#8a8f7c' stroke-width='1.5'/>")
        w("<rect x='126' y='410' width='82' height='80' fill='#3c432e'/>" + ''.join(f"<rect x='{128 + i * 8}' y='412' width='4' height='76' fill='#6b7552'/>" for i in range(10)))
        text(65, 456, 'Р-173', 10)
        # fuses
        w("<rect x='224' y='352' width='128' height='160' fill='#7f8782' stroke='#555c58' stroke-width='3'/>")
        for i in range(12):
            x, y = 236 + (i % 4) * 28, 366 + (i // 4) * 40
            w(f"<rect x='{x}' y='{y}' width='20' height='24' rx='2' fill='#1c1d1d'/><rect x='{x + 7}' y='{y + 4}' width='6' height='11' fill='#c9c6b8'/>")
            text(x + 10, y + 32, ('5', '10', '15', '30')[i % 4] + 'А', 7)
        text(288, 500, 'ЩИТОК ПРЕДОХРАНИТЕЛЕЙ', 7)
        w("<rect x='352' y='352' width='128' height='128' fill='#7b807e'/><circle cx='416' cy='416' r='63' fill='url(#hl)'/>" + ''.join(f"<line x1='{360 + i * 8}' y1='{416 - math.sqrt(max(0, 62 ** 2 - (i * 8 - 56) ** 2))}' x2='{360 + i * 8}' y2='{416 + math.sqrt(max(0, 62 ** 2 - (i * 8 - 56) ** 2))}' stroke='#fff' stroke-opacity='.35' stroke-width='2'/>" for i in range(15)))
        w("<rect x='480' y='352' width='64' height='64' fill='#d2701a'/><rect x='544' y='352' width='96' height='64' fill='#a01a14'/>")
        for i in range(12):
            w(f"<line x1='480' x2='640' y1='{355 + i * 5.4}' y2='{355 + i * 5.4}' stroke='#000' stroke-opacity='.18' stroke-width='1.6'/>")
        w("<rect x='640' y='352' width='128' height='64' fill='url(#sky)'/><rect x='480' y='416' width='64' height='64' fill='url(#dm)'/>")
        w("<rect x='544' y='416' width='32' height='32' fill='#ecebe2'/>")
        dial(608, 448, 29, ['0', '5', '10'], 'кгс/см²', 0.3)
        # stencils of the ammunition boxes and the plates on the walls
        w("<rect x='768' y='352' width='256' height='64' fill='#5b6540'/>")
        text(896, 378, '14,5  БЗТ   МДЗ', 21, '#d6d4c4')
        text(896, 404, '50 ШТ.   188-86-3', 19, '#d6d4c4')
        w("<rect x='640' y='416' width='128' height='96' fill='#c8c5b6'/><rect x='644' y='420' width='120' height='88' fill='none' stroke='#23231f' stroke-width='1.5'/>")
        for i, t in enumerate(('ВНИМАНИЕ!', 'ПЕРЕД ПУСКОМ', 'ДВИГАТЕЛЯ ОТКРОЙ', 'ЖАЛЮЗИ', 'ПРОВЕРЬ МАСЛО', 'И ВОДУ')):
            text(704, 435 + i * 13, t, 11 if i else 13, '#7c1a14' if i == 0 else '#23231f')
        w("<rect x='768' y='416' width='128' height='96' fill='#26282a' stroke='#9a9c94' stroke-width='3'/>")
        for i, t in enumerate(('ДАВЛЕНИЕ В ШИНАХ', 'ШОССЕ      2,8-3,0', 'ГРУНТ      1,8-2,0', 'ПЕСОК      0,8-1,0', 'БОЛОТО    0,5')):
            text(832, 434 + i * 16, t, 10, '#d9d8cc')
        w("<rect x='896' y='416' width='128' height='96' fill='#17181a' stroke='#8d9390' stroke-width='3'/>")
        for x, col in ((918, ('Д', '4', '8', '12', '16', '20')), (958, ('КПВТ', '4', '9', '16', '26', '40')), (1000, ('ПКТ', '5', '13', '27', '48', '80'))):
            for i, t in enumerate(col):          # range in hundreds of metres, elevation in mils
                text(x, 433 + i * 14, t, 10, '#e6e4d6')
        w("<path d='M902 438 H1018 M936 422 V508 M980 422 V508' stroke='#8d9390' stroke-width='1'/>")
        w("<rect x='0' y='352' width='1024' height='160' filter='url(#g)' opacity='.55'/>")
    else:
        w("<rect x='480' y='416' width='64' height='64' fill='#fff2d0'/><rect x='22' y='374' width='86' height='26' fill='#0c1409'/>")
        text(65, 395, '4 6 7 0 0', 18, '#a5c85a')
    return "<svg xmlns='http://www.w3.org/2000/svg' width='1024' height='512' viewBox='0 0 1024 512'>" + ''.join(o) + '</svg>'


# ------------------------------------------------------------------------------------------------ the hull

AXLES = [2.2, 0.85, -0.85, -2.2]
TRACK, WHEEL_R, WHEEL_W = 2.41, 0.565, 0.335
ROOF = 1.873
RING = V((0, 1.02, ROOF))                        # the turret axis
RING_R = 0.655
ARMOUR = 0.035                                   # the distance between the outer and the inner faces
BULK = -1.15                                     # the bulkhead to the engine
SIDE_K = -(ROOF - 1.336) / (1.34 - 0.933)        # dz/dx of the upper side plate
DOOR_Y = (0.287, -0.409)


def side_x(z):
    return 1.34 + (z - 1.336) / SIDE_K


def cheek_z(x, y):
    return (2.3349 - 0.669 * x - 0.1995 * y) / 0.716


def col_x(z):
    """The outer face of the column with the lower door."""
    return 0.95 + (z - 0.63) / (1.20 - 0.63) * 0.5


def on_plane(p, q, r, y, z):
    """x of the plane through 3 points at (y, z)."""
    n = (V(q) - V(p)).cross(V(r) - V(p))
    return p[0] - (n.y * (y - p[1]) + n.z * (z - p[2])) / n.x


A_ = (0.845, 3.93, 1.40)
B_ = (0.985, 3.16, cheek_z(0.985, 3.16))
C_ = (0.83, 2.64, cheek_z(0.83, 2.64))
W_ = (1.45, 2.64, cheek_z(1.45, 2.64))
K_ = (1.34, 2.415, 1.336)
G_ = (1.31, 3.0, 0.63)
R_ = (0.933, 1.853, ROOF)
S1 = (on_plane(A_, W_, G_, 2.77, 1.03), 2.77, 1.03)
Q_ = (side_x(1.362), -3.49, 1.362)
H_ = (0.95, -3.37, 0.63)
WR = (1.45, -2.63, 1.17)
R1 = (on_plane(WR, Q_, H_, -2.72, 1.02), -2.72, 1.02)
R2 = (on_plane(WR, Q_, H_, -2.89, 0.63), -2.89, 0.63)
MR = (side_x(1.5), -3.51, 1.5)
T_ = (0.933, -3.42, ROOF)
_arc = lambda y, s: [(y + s * 0.085 * (math.cos(a) - 1), 1.60 + 0.085 * math.sin(a)) for a in (0, math.pi / 6, math.pi / 3, math.pi / 2)]
DOOR_UP = [(DOOR_Y[0], 1.27)] + _arc(DOOR_Y[0], 1) + _arc(DOOR_Y[1], -1)[::-1] + [(DOOR_Y[1], 1.27)]
DOOR_DN = [(DOOR_Y[0], 1.20), (0.215, 0.70), (0.17, 0.665), (-0.292, 0.665), (-0.337, 0.70), (DOOR_Y[1], 1.20)]
IW = 0.83                                        # the inner walls of the wheel wells


def hull_faces():
    """The hull as a list of (tag, [points]): the faces across the middle, then those of the right side."""
    f = []

    def add(tag, *p):
        f.append((tag, [tuple(q) for q in p]))
    m = lambda p: (-p[0], p[1], p[2])
    # across the middle
    add('nose_top', A_, B_, m(B_), m(A_))
    add('nose_low', m(A_), m(G_), (-IW, 3.0, 0.63), (IW, 3.0, 0.63), G_, A_)
    add('glacis', B_, C_, m(C_), m(B_))
    # periscope band: facets between the shelf (z of C) and the roof
    zs = C_[2]
    lo = [(0.89, 2.42, zs + 0.012), (0.47, 2.60, zs + 0.012), (0.23, 2.57, zs + 0.012), (0, 2.46, zs + 0.012)]
    hi = [(0.818, 2.31, ROOF), (0.45, 2.47, ROOF), (0.24, 2.44, ROOF), (0, 2.35, ROOF)]
    lof, hif = lo + [m(p) for p in lo[-2::-1]], hi + [m(p) for p in hi[-2::-1]]
    add('shelf', C_, *lof, m(C_))
    for i in range(len(lof) - 1):
        add('band', lof[i], hif[i], hif[i + 1], lof[i + 1])
    a, b = (0.933, 0.60, ROOF), (0.31, 0.16, 1.98)
    c, d, e = (0.31, -0.85, 1.98), (0.31, -1.21, ROOF), (0.933, -0.85, ROOF)
    add('roof', hif[0], R_, a, m(a), m(R_), hif[-1], *hif[-2:0:-1])
    add('rise', a, b, m(b), m(a))
    add('top', b, c, m(c), m(b))
    add('rise', c, d, m(d), m(c))
    d2 = (0.933, d[1], ROOF)
    add('deck', d, d2, T_, m(T_), m(d2), m(d))
    add('rear_up', T_, MR, m(MR), m(T_))
    add('rear_low', MR, Q_, H_, (IW, H_[1], 0.63), (-IW, H_[1], 0.63), m(H_), m(Q_), m(MR))
    N1, N2, J1, J2 = (0.557, 2.62, 0.48), (0.557, -3.14, 0.48), (IW, 3.0, 0.63), (IW, H_[1], 0.63)
    add('belly', J1, m(J1), m(N1), N1)
    add('belly', N1, m(N1), m(N2), N2)
    add('belly', N2, m(N2), m(J2), J2)
    n_mid = len(f)
    # the right side
    add('cheek', A_, W_, K_, R_, hi[0], lo[0], C_, B_)
    add('beak', A_, G_, S1, W_)
    M1, M2, M3, M3b, M4, M5 = (1.45, 2.415, 1.325), (1.45, 0.44, 1.325), (1.45, DOOR_Y[0], 1.262), (1.45, DOOR_Y[1], 1.262), (1.45, -0.56, 1.325), (1.45, -2.43, 1.325)
    L1, L2, L3, L3b, L4, L5 = (1.45, 2.415, 1.25), (1.45, 0.44, 1.25), (1.45, DOOR_Y[0], 1.20), (1.45, DOOR_Y[1], 1.20), (1.45, -0.56, 1.25), (1.45, -2.43, 1.25)
    K2, K4, K5 = (1.34, 0.44, 1.336), (1.34, -0.56, 1.336), (1.34, -2.43, 1.336)
    up = [(side_x(z), y, z) for y, z in DOOR_UP]
    add('rise', a, e, c, b)
    add('rise', c, e, d)
    add('deck', d, e, d2)
    add('side', R_, K_, K2, *up, K4, K5, Q_, MR, T_, d2, e, a)
    add('ledge', K_, W_, M1)
    add('ledge', M1, W_, L1)
    add('ledge', K_, M1, M2, K2)
    add('ledge', K2, M2, M3, up[0])
    add('ledge', up[-1], M3b, M4, K4)
    add('ledge', K4, M4, M5, K5)
    add('ledge', K5, M5, WR)
    add('ledge', K5, WR, Q_)
    add('ledge', M5, L5, WR)
    P0, P0b = (1.45, 0.568, 1.25), (1.45, -0.69, 1.25)
    add('lip', M1, L1, P0, L2, M2)
    add('lip', M2, L2, L3, M3)
    add('lip', M3b, L3b, L4, M4)
    add('lip', M4, L4, P0b, L5, M5)
    add('sill', up[0], M3, M3b, up[-1])          # the ledge on the lower door
    add('sill', M3, L3, L3b, M3b)
    dn = [(col_x(z), y, z) for y, z in DOOR_DN]
    # the column of the lower door: wider than the door
    P1, P1b = (col_x(1.0), 0.315, 1.0), (col_x(1.0), -0.437, 1.0)
    P2, P2b = (0.95, 0.24, 0.63), (0.95, -0.362, 0.63)
    add('column', L3, *dn[1:-1], L3b, P1b, P2b, P2, P1)
    add('column', L2, L3, P1)
    add('column', P0, L2, P1)
    add('column', L3b, L4, P1b)
    add('column', L4, P0b, P1b)
    inn = lambda p: (IW, p[1], p[2])
    prof = [G_, S1, W_, L1]
    for p, q in zip(prof, prof[1:]):
        add('well', p, inn(p), inn(q), q)
    add('ceil', L1, inn(L1), inn(P0), P0)
    for p, q in ((P0, P1), (P1, P2)):
        add('well', p, inn(p), inn(q), q)
    add('well', P2, inn(P2), inn(P2b), P2b)
    for p, q in ((P2b, P1b), (P1b, P0b)):
        add('well', p, inn(p), inn(q), q)
    add('ceil', P0b, inn(P0b), inn(L5), L5)
    for p, q in ((L5, WR), (WR, R1), (R1, R2)):
        add('well', p, inn(p), inn(q), q)
    add('well', R2, inn(R2), J2, H_)
    add('wall', *[inn(p) for p in (P2, P1, P0, L1, W_, S1)], J1)
    add('wall', *[inn(p) for p in (R2, R1, WR, L5, P0b, P1b, P2b)])
    add('chine', J1, inn(P2), inn(P2b), inn(R2), J2, N2, N1)
    add('rear_side', WR, R1, R2, H_, Q_)
    return f, n_mid


# openings: (tag of the face, the outline in the plane)
def glass_rects():
    """Windows of the commander and of the driver in the plate 'glacis': outlines on the plate."""
    b, c = V(B_), V(C_)
    o, u = V((0, b.y, b.z)), V((0, c.y - b.y, c.z - b.z)).normalized()
    out = []
    for x0, x1 in ((-0.615, -0.095), (0.02, 0.51)):
        w, h = x1 - x0, 0.415
        out.append([o + V((x, 0, 0)) + u * (0.10 + h / 2 + y) for x, y in rrect(w, h, 0.05, 3, (x0 + x1) / 2)])
    return out


HATCH_D = [(-0.075, 2.27), (-0.30, 1.885), (-0.40, 1.855), (-0.52, 1.88), (-0.64, 1.985), (-0.70, 2.13), (-0.685, 2.27), (-0.60, 2.375), (-0.20, 2.40),
           (-0.10, 2.36)]
HATCH_C = [(0.06, 2.37), (0.045, 2.30), (0.06, 2.10), (0.14, 1.96), (0.27, 1.88), (0.45, 1.86), (0.60, 1.93), (0.70, 2.08), (0.715, 2.24), (0.66, 2.33),
           (0.55, 2.37)]


def ring_pts(r, n=48, z=ROOF):
    return [V((RING.x + r * math.cos(2 * math.pi * i / n), RING.y + r * math.sin(2 * math.pi * i / n), z)) for i in range(n)]


def ccw(p):
    return p if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) > 0 else p[::-1]


HATCH_D, HATCH_C = ccw(HATCH_D), ccw(HATCH_C)


def digit(ch, x, y, h):
    """Stencil digit: polygons in the plane, height h."""
    s, g, w = h * 0.17, h * 0.035, h * 0.60
    m = h / 2
    box = lambda x0, x1, y0, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    seg = {'a': box(s + g, w - s - g, h - s, h), 'd': box(s + g, w - s - g, 0, s), 'g': box(s + g, w - s - g, m - s / 2, m + s / 2),
           'f': box(0, s, m + g, h), 'b': box(w - s, w, m + g, h), 'e': box(0, s, 0, m - g), 'c': box(w - s, w, 0, m - g)}
    on = {'1': 'bc', '2': 'abged', '4': 'fgbc', '6': 'afgedc', '7': 'abc', '0': 'abcdef', '3': 'abgcd', '5': 'afgcd', '8': 'abcdefg'}[ch]
    if ch == '1':
        x -= (w - s) / 2
    return [[(x + a, y + b) for a, b in seg[k]] for k in on]


NUMBER = '416'


# ------------------------------------------------------------------------------------------------ hull plates

def hull_bmesh():
    faces, mid = hull_faces()
    bm = bmesh.new()
    tag = bm.faces.layers.int.new('tag')
    names, vert = [], {}

    def add(t, pts):
        vs = []
        for p in pts:
            k = tuple(round(c, 4) for c in p)
            if k not in vert:
                vert[k] = bm.verts.new(p)
            if not vs or vert[k] is not vs[-1]:
                vs.append(vert[k])
        f = bm.faces.new(vs)
        names.append(t)
        f[tag] = len(names) - 1
    for i, (t, pts) in enumerate(faces):
        add(t, pts)
        if i >= mid:
            add(t, [(-p[0], p[1], p[2]) for p in pts][::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.faces.ensure_lookup_table()
    if next(f for f in bm.faces if names[f[tag]] == 'top').normal.z < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.normal_update()
    bad = [e for e in bm.edges if len(e.link_faces) == 1 and not any(abs(abs(v.co.x) - 0.9) < 0.6 and -0.45 < v.co.y < 0.32 for v in e.verts)]
    for e in bad:
        log('hull: open edge', [tuple(round(c, 3) for c in v.co) for v in e.verts])
    return bm, tag, names


STREAKS = []                                     # (point, length, width, colour): rust and dirt that ran down the paint


def streak(p, length, width=0.03, col=RUST):
    STREAKS.append((V(p), length, width, col))
    STREAKS.append((V((-p[0], p[1], p[2])), length * 0.8, width, col))


POCKETS = []                                     # (tag of the plate, outline): recesses of the firing ports


def plates(hull, cabin, doors):
    """The outer faces (chamfered weld seams, dense enough for the dirt), the inner faces and the edges of the openings."""
    bm, tag, names = hull_bmesh()
    # ---- inside: every vertex moves inwards by the armour
    inner = {}
    for v in bm.verts:
        N = np.array([f.normal for f in v.link_faces])
        inner[v] = v.co + V(np.linalg.lstsq(N, -ARMOUR * np.ones(len(N)), rcond=0.05)[0])
    reveal = []
    for e in bm.edges:                           # the edges of the door openings
        lf = [f for f in e.link_faces if names[f[tag]] != 'sill']
        if len(lf) == 1:
            f = lf[0]
            i = next(k for k, l in enumerate(f.loops) if l.edge is e)
            a, b = f.loops[i].vert, f.loops[(i + 1) % len(f.loops)].vert
            reveal.append((a.co.copy(), b.co.copy(), inner[b].copy(), inner[a].copy()))
    ib = bmesh.new()
    it = ib.faces.layers.int.new('tag')
    vm = {v: ib.verts.new(inner[v]) for v in bm.verts}
    for f in bm.faces:
        if names[f[tag]] != 'sill':
            g = ib.faces.new([vm[l.vert] for l in f.loops][::-1])
            g[it] = f[tag]
    geom = ib.verts[:] + ib.edges[:] + ib.faces[:]
    bmesh.ops.bisect_plane(ib, geom=geom, plane_co=(0, BULK, 0), plane_no=(0, -1, 0), clear_outer=True)
    ce = {e for e in ib.edges if len(e.link_faces) == 1 and all(abs(v.co.y - BULK) < 1e-4 for v in e.verts)}
    first = next(iter(ce))
    loop, e = [first.verts[0]], first            # the section makes the bulkhead
    while True:
        v = e.other_vert(loop[-1])
        if v is loop[0]:
            break
        loop.append(v)
        e = next(x for x in v.link_edges if x in ce and x is not e)
    if newell([v.co for v in loop]).y < 0:
        loop.reverse()
    ib.faces.new(loop)[it] = len(names)
    names.append('bulk')
    ib.normal_update()
    # ---- openings
    gl = glass_rects()
    opens = {'glacis': gl, 'roof': [[V((x, y, ROOF)) for x, y in HATCH_D], [V((x, y, ROOF)) for x, y in HATCH_C], ring_pts(RING_R)]}
    for t, hs in opens.items():
        f = next(f for f in bm.faces if names[f[tag]] == t)
        for h in hs:
            reveal.append(([p.copy() for p in h], [p - f.normal * ARMOUR for p in h]))
    # ---- inner faces
    cabin.key = {}
    for f in ib.faces:
        t = names[f[it]]
        if t in ('belly', 'chine'):
            col = ENAMEL_D
        elif t in ('roof', 'rise', 'top', 'band', 'shelf'):
            col = ENAMEL_W
        else:
            col = ENAMEL_L
        holes = [[p - (-f.normal) * ARMOUR for p in h] for h in opens.get(t, [])]
        for vs, fs in tri_plane([v.co for v in f.verts], holes, step=0.5 if t in ('belly', 'chine') else 0.27):
            cabin.emit(vs, fs, 'paint', col, anchor=True)
    cabin.key = None
    for r in reveal:
        if len(r) == 4:
            hull.emit(r, [(3, 2, 1, 0)], 'paint', GREEN)
        else:
            n = len(r[0])
            up = newell(r[0]).dot(V((0, 0.3, 1))) > 0
            fs = [(i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n)]
            hull.emit(r[0] + r[1], [q[::-1] for q in fs] if up else fs, 'paint', GREEN)
    # ---- outside: chamfer the seams
    seams = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(9)]
    nmain = len(names)
    names.append('seam')
    old = {f: f[tag] for f in bm.faces}
    r = bmesh.ops.bevel(bm, geom=seams, offset=0.0055, offset_type='OFFSET', segments=1, profile=0.5, affect='EDGES', material=-1, clamp_overlap=True)
    for f in r['faces']:
        f[tag] = nmain
    bm.normal_update()
    for e in list(bm.edges):                     # points along the seams, for the dirt and the shading
        a, b = e.verts
        n = int(e.calc_length() / 0.40)
        for i in range(n):
            e, v = bmesh.utils.edge_split(e, a, 1 / (n + 1 - i))
            a = v
            e = next((x for x in v.link_edges if x.other_vert(v) is b), e)
    bm.normal_update()
    for f in bm.faces:
        t = names[f[tag]]
        pts = [v.co.copy() for v in f.verts]
        regions, extra = [], []
        n = f.normal
        if t == 'side':
            sx = 1 if n.x > 0 else -1
            o, u, w = V((sx * side_x(1.415), -1.03 if sx > 0 else -0.63, 1.415)), V((0, sx, 0)), V((sx / SIDE_K, 0, 1)).normalized()
            for k, ch in enumerate(NUMBER):
                regions += [[o + u * a + w * b for a, b in q] for q in digit(ch, k * 0.140, 0, 0.20)]
        for p, L, wd, _ in STREAKS:
            if abs((p - f.calc_center_median()).dot(n)) < 0.03 and t != 'seam':
                dn = (V((0, 0, -1)) + n * n.z)
                if dn.length < 0.2:
                    continue
                dn.normalize()
                s = dn.cross(n)
                for k in range(7):
                    for j in (-1, 0, 1):
                        extra.append(p + dn * (L * k / 6) + s * (wd * 0.5 * j * (1 - 0.06 * k) + 0.004 * math.sin(k * 2.1)))
        holes = opens.get(t, []) + [ccw3(h, n) for q, h in POCKETS if q == t and abs((h[0] - pts[0]).dot(n)) < 0.03 and newell(ccw3(h, n)).dot(n) > 0.99]
        dest = hull if t != 'sill' else doors['door_R_down' if n.x + pts[0].x > 0 else 'door_L_down']
        dest.key = getattr(dest, 'hullkey', None) or {}
        dest.hullkey = dest.key
        step = {'belly': 0.5, 'chine': 0.4, 'ceil': 0.4, 'wall': 0.35, 'well': 0.3, 'seam': 0}.get(t, 0.36)
        for k, (vs, fs) in enumerate(tri_plane(pts, holes, [ccw3(r, n) for r in regions], step, extra)):
            col = WHITE if k else EDGE if t == 'seam' else GREEN
            dest.emit(vs, fs, 'paint', col, anchor=True)
        dest.key = None
    bm.free()
    ib.free()


def ccw3(p, n):
    return p if newell(p).dot(n) > 0 else p[::-1]


# ------------------------------------------------------------------------------------------------ the outside

def on_side(y, z):
    """Frame on the upper side plate of the right side: X forward, Y up the plate, Z out."""
    return frame((side_x(z), y, z), (-SIDE_K, 0, 1), (0, 1, 0))


SIDE_N = V((-SIDE_K, 0, 1)).normalized()
PORTS = [[(1.478, 1.459), (1.257, 1.664), (0.963, 1.664), (1.083, 1.459)], [(0.627, 1.507), (0.563, 1.672), (0.338, 1.672), (0.384, 1.507)]]


def port_outlines():
    out = []
    for p in PORTS:
        q = [V((side_x(z), y, z)) for y, z in p]
        out += [('side', q), ('side', [V((-v.x, v.y, v.z)) for v in q])]
    n = V((0.669, 0.1995, 0.716)).normalized()
    out.append(('cheek', [V((x, y, cheek_z(x, y))) for x, y in ((1.02, 2.30), (1.19, 2.21), (1.09, 1.99), (0.93, 2.10))]))
    b, c = V(B_), V(C_)
    f = lambda x, t: V((x, b.y + (c.y - b.y) * t, b.z + (c.z - b.z) * t))
    out.append(('glacis', [f(0.56, 0.22), f(0.56, 0.68), f(0.765, 0.68), f(0.765, 0.22)]))
    return out


def bar(b, p, q, r=0.011, h=0.045, n=(0, 0, 1), col=GREEN, mat='paint', seg=5):
    """Grab handle between p and q that stands h over the plate with the normal n."""
    p, q, n = V(p), V(q), V(n).normalized()
    b.tube([p - n * 0.004, p + n * h, q + n * h, q - n * 0.004], r, mat, col, seg, rad=0.028, n=1)


def pocket(b, outline, depth=0.03, col=GREEN, aim=None):
    """Recess of a firing port with its ball mount and the lever of its cover."""
    n = newell(outline)
    if n.z < 0:
        outline, n = outline[::-1], -n
    c = sum(outline, V((0, 0, 0))) / len(outline)
    low = [c + (p - c) * 0.80 - n * depth for p in outline]
    k = len(outline)
    b.emit(list(outline) + low, [(i, (i + 1) % k, (i + 1) % k + k, i + k) for i in range(k)] + [tuple(range(k, 2 * k))], 'paint', col, anchor=True)
    o = c - n * depth
    b.lathe(o, n, [(0.070, -0.004), (0.070, 0.010), (0.062, 0.016), (0.050, 0.016), (0.046, 0.010)], 'paint', col, 14)
    b.ball(o - n * 0.018, 0.050, 'paint', col, 10, 2, axis=n, t0=0.3)
    x = (outline[0] - outline[-1])
    x = (x - n * x.dot(n)).normalized() if x.length > 0 else n.orthogonal()
    b.cyl(o + n * 0.02, o + n * 0.045, 0.018, 'paint', col, 10, ch=0.003)
    b.box((0.032, 0, 0.040), (0.085, 0.022, 0.013), 'paint', col, 0.003, frame(o, n, x))
    b.cyl(o + n * 0.036 + x * 0.070, o + n * 0.062 + x * 0.070, 0.009, 'black', ONE, 8)


def hinge(b, c, axis, n, w=0.06, r=0.013, col=GREEN):
    """Welded hinge: the knuckle and 2 straps."""
    a = V(axis).normalized()
    c, n = V(c), V(n).normalized()
    s = a.cross(n)
    b.cyl(c - a * w * 0.5 + n * r, c + a * w * 0.5 + n * r, r, 'paint', col, 7)
    for k in (-1, 1):
        b.box((0, k * 0.032, r * 0.45), (w * 0.8, 0.055, r * 0.8), 'paint', col, 0, frame(c, n, a))


def lamp(b, o, d, r, rect='headlamp', lens='lampf', depth=None, col=GREEN):
    """Round lamp: housing, ring, lens; d = where it looks. The lens goes into the lens mesh b.lens[lens]."""
    o, d = V(o), V(d).normalized()
    depth = depth or r * 1.1
    b.lathe(o - d * depth, d, [(0, 0), (r * 0.55, 0), (r * 0.94, depth * 0.55), (r * 1.06, depth), (r * 1.06, depth + r * 0.16), (r * 0.93, depth + r * 0.05)], 'paint', col, 16)
    L = LENS[lens]
    k = L.M
    L.M = b.M
    x, y, w, h = RECTS[rect]
    prof = [(r * 0.95, 0), (r * 0.6, r * 0.14), (0, r * 0.2)]
    f0, T = len(L.f), len(L.uv)
    L.lathe(o + d * r * 0.05, d, prof, lens, ONE, 16, rect=True)
    for i in range(f0, len(L.f)):
        L.uv[i] = [((x + 2 + u * (w - 4)) / 1024, 1 - (y + 2 + (1 - v) * (h - 4)) / 512) for u, v in L.uv[i]]
    L.M = k


LENS = {}


def pane(b, name, lens, pts, rect):
    """Flat lens."""
    L = LENS[lens]
    k, L.M = L.M, b.M
    x, y, w, h = RECTS[rect]
    L.emit(pts, [(0, 1, 2, 3)], lens, ONE, [[((x + 2 + u * (w - 4)) / 1024, 1 - (y + 2 + (1 - v) * (h - 4)) / 512) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]])
    L.M = k


def periscope(b, o, d, up=(0, 0, 1), w=0.155, h=0.052):
    """Outer head of a TNPO: a hooded frame with the glass; d = where it looks."""
    M = frame(o, d, V(up).cross(V(d)))
    b.box((0, h / 2 + 0.010, 0.012), (w + 0.042, 0.014, 0.05), 'paint', GREEN, 0.003, M)
    b.box((0, -h / 2 - 0.006, 0.004), (w + 0.042, 0.012, 0.03), 'paint', GREEN, 0.003, M)
    for s in (-1, 1):
        b.box((s * (w / 2 + 0.006), 0, 0.005), (0.016, h + 0.02, 0.034), 'paint', GREEN, 0.003, M)
    b.box((0, 0, -0.004), (w, h, 0.014), 'black', ONE, 0, M)
    b.quad([(-w / 2 + 0.006, -h / 2 + 0.005, 0.0045), (w / 2 - 0.006, -h / 2 + 0.005, 0.0045), (w / 2 - 0.006, h / 2 - 0.005, 0.0045), (-w / 2 + 0.006, h / 2 - 0.005, 0.0045)], 'black',
           (3.0, 3.4, 3.8), M=M)


def outside(b):
    Z = V((0, 0, 1))
    for t, o in POCKETS:
        pocket(b, o)
    b.sides(lambda s: outside_side(b, s))
    # ---- the splash board, folded on the nose
    M = frame((0, 3.50, 1.452), (0, 0.075, 1), (1, 0, 0))
    vane = [(-0.93, -0.27), (0.93, -0.27), (0.945, -0.235), (0.86, 0.185), (0.83, 0.21), (0.50, 0.21), (0.44, 0.255), (-0.44, 0.255), (-0.50, 0.21), (-0.83, 0.21), (-0.86, 0.185),
            (-0.945, -0.235)]
    b.prism(vane, 0.014, M, 'paint', GREEN, 0.004, back=True)
    for i in range(8):                           # pressed ribs
        b.box((-0.70 + i * 0.2, -0.03, 0.017), (0.016, 0.30, 0.010), 'paint', GREEN, 0, M)
    b.box((0, -0.262, 0.024), (1.80, 0.012, 0.030), 'paint', GREEN, 0.004, M)
    for s in (-1, 1):
        for y in (-0.255, 0.16):
            b.box((s * 0.62, y, -0.017), (0.05, 0.03, 0.032), 'paint', GREEN, 0.003, M)
        b.tube([(s * 0.62, 3.70, 1.445), (s * 0.62, 3.955, 1.452), (s * 0.62, 4.015, 1.42), (s * 0.62, 3.99, 1.345)], 0.014, 'paint', GREEN, 6, 0.03)
        b.box((s * 0.62, 3.925, 1.345), (0.055, 0.07, 0.09), 'paint', GREEN, 0.005)
    # ---- winch hatch on the lower nose plate
    d = (V((0, 3.0, 0.63)) - V((0, 3.93, 1.40))).normalized()
    nn = V((0, -d.z, d.y)) if -d.z > 0 else V((0, d.z, -d.y))
    M = frame(V((0.225, 3.93, 1.40)) + d * 0.20, nn, (1, 0, 0))
    b.prism(rrect(0.30, 0.24, 0.045), 0.014, M, 'paint', GREEN, 0.004)
    b.prism(rrect(0.24, 0.18, 0.035), 0.022, M, 'paint', GREEN, 0.004)
    b.box((0, -0.115, 0.022), (0.05, 0.05, 0.03), 'paint', GREEN, 0.004, M)
    for s in (-1, 1):
        b.box((0.155 * s, 0.06, 0.01), (0.03, 0.03, 0.02), 'paint', GREEN, 0.003, M)
        T = frame(V((s * 0.90, 3.93, 1.40)) + d * 0.40, nn, (1, 0, 0))        # tow hooks
        b.box((0, 0, 0.008), (0.13, 0.12, 0.016), 'paint', GREEN, 0.004, T)
        b.tube([(0, 0.03, 0.01), (0, 0.03, 0.085), (0, -0.05, 0.105), (0, -0.085, 0.07), (0, -0.075, 0.035)], 0.018, 'paint', GREEN, 6, 0.03, M=T)
        b.box((0, 0.055, 0.045), (0.05, 0.02, 0.05), 'paint', GREEN, 0.004, T)
        # the tow cable eyes and the bumpers at the nose edge
        for x in (0.52, 0.72):
            b.box((s * x, 3.945, 1.375), (0.11, 0.045, 0.07), 'rubber', ONE, 0.010)
            b.box((s * x, 3.918, 1.375), (0.13, 0.02, 0.09), 'paint', GREEN, 0.004)
    # ---- the windows: frames, armour covers held up, wiper
    gl = glass_rects()
    n = V((0, 0.30, 0.52)).normalized()
    u = V((0, C_[1] - B_[1], C_[2] - B_[2])).normalized()
    for k, g in enumerate(gl):
        c = sum(g, V((0, 0, 0))) / len(g)
        w = max(p.x for p in g) - min(p.x for p in g)
        M = frame(c, n, (1, 0, 0))
        out, inn = rrect(w + 0.05, 0.415 + 0.05, 0.07, 3), rrect(w - 0.004, 0.415 - 0.004, 0.05, 3)
        ring_frame(b, out, inn, 0.012, M)
        top = c + u * 0.245
        T = frame(top + n * 0.028, n, (1, 0, 0)) @ rot('X', -112)
        b.prism([(x, y - 0.235) for x, y in rrect(w + 0.045, 0.44, 0.06, 2)], 0.010, T, 'paint', GREEN, 0.003, z0=-0.002, back=True)
        b.prism([(x, y - 0.235) for x, y in rrect(w - 0.04, 0.36, 0.05, 2)], 0.0, T, 'rubber', ONE, 0, z0=-0.010, back=True)
        for s in (-1, 1):
            hinge(b, top + V((s * (w / 2 - 0.09), 0, 0)) + n * 0.012, (1, 0, 0), n, 0.09, 0.016)
        wp = c - u * 0.19
        b.cyl(wp - n * 0.002, wp + n * 0.03, 0.012, 'gunmetal', ONE, 8)
        b.box((0.0, 0.15, 0.026), (0.010, 0.30, 0.006), 'gunmetal', ONE, 0.001, frame(wp, n, (1, 0, 0)) @ rot('Z', 24 - 48 * k))
        b.box((0.0, 0.17, 0.019), (0.017, 0.26, 0.014), 'rubber', ONE, 0.002, frame(wp, n, (1, 0, 0)) @ rot('Z', 24 - 48 * k))
    # ---- the periscope band
    for x, y, dx, dy in ((0.35, 2.545, 0.30, 1), (0.13, 2.475, -0.55, 1), (-0.13, 2.475, 0.55, 1), (-0.34, 2.548, 0, 1), (-0.68, 2.48, -0.5, 1), (0.70, 2.475, 0.5, 1)):
        periscope(b, (x, y, 1.825), (dx, dy, 0.25))
    for s in (-1, 1):                            # the sideways ones, on the upper cheek
        periscope(b, (s * 0.90, 2.10, cheek_z(0.90, 2.10) + 0.028), (s * 0.90, 0.33, 0.45), w=0.13)
        for y in (0.44, -0.55):
            periscope(b, (s * (side_x(1.80) + 0.022), y, 1.80), (s, 0, 0.55), w=0.13)
    # ---- the sight of the commander (TKN-3) with the lamp OU-3GA2 above it
    c = V((0.56, 2.515, 1.78))
    b.lathe(c - Z * 0.03, Z, [(0.165, 0), (0.135, 0.10), (0.118, 0.115), (0, 0.115)], 'paint', GREEN, 20)
    b.box(c + V((0, 0.0, 0.125)), (0.15, 0.13, 0.09), 'paint', GREEN, 0.008)
    b.quad([c + V((-0.058, 0.0662, 0.095)), c + V((-0.058, 0.0662, 0.155)), c + V((0.058, 0.0662, 0.155)), c + V((0.058, 0.0662, 0.095))], 'black', (3, 3.4, 3.8))
    lc = c + V((0, 0.03, 0.27))
    lamp(b, lc + V((0, 0.05, 0)), (0, 1, 0.02), 0.098, 'headlamp', 'lampf', 0.13)
    for s in (-1, 1):
        b.tube([c + V((s * 0.07, 0, 0.15)), c + V((s * 0.108, 0.0, 0.20)), lc + V((s * 0.104, 0.02, 0))], 0.008, 'paint', GREEN, 8, 0.02)
    # ---- the deck: covers of the radiators, crossbar, engine covers, strips
    for i in range(6):
        x = -0.755 + i * 0.302
        M = frame((x, -1.79, ROOF), Z, (0, 1, 0))
        b.prism(rrect(0.96, 0.27, 0.05, 2), 0.012, M, 'paint', GREEN, 0.004)
        b.prism(rrect(0.90, 0.215, 0.105, 3), 0.052, M, 'paint', GREEN, 0.014, z0=0.012)
        for sx in (-0.33, 0.33):
            b.bolts([M @ V((sx + a, bb, 0.052)) for a, bb in ((-0.022, 0.022), (0.022, -0.022))], Z, 0.006, 0.004)
        hinge(b, (x, -1.30, ROOF + 0.012), (1, 0, 0), Z, 0.08, 0.014)
        if i < 5:
            bar(b, (x + 0.151, -2.24, ROOF + 0.012), (x + 0.151, -2.34, ROOF + 0.012), 0.009, 0.05)
    b.box((0, -2.355, ROOF + 0.02), (1.78, 0.045, 0.040), 'paint', GREEN, 0.005)
    for s in (-1, 1):
        M = frame((s * 0.455, -2.885, ROOF), Z, (1, 0, 0))
        b.prism(rrect(0.86, 0.94, 0.05, 2), 0.014, M, 'paint', GREEN, 0.004)
        for y in (-0.34, 0.02, 0.33):
            b.box((0, y, 0.022), (0.80, 0.045, 0.018), 'paint', GREEN, 0.004, M)
        b.box((s * -0.13, 0, 0.0245), (0.04, 0.88, 0.026), 'paint', GREEN, 0.004, M)
        for x in (-0.28, 0.28):
            hinge(b, (s * 0.455 + x, -3.365, ROOF + 0.012), (1, 0, 0), Z, 0.08, 0.014)
        b.bolts([M @ V((x, y, 0.014)) for x in (-0.40, 0.40) for y in (-0.44, -0.16, 0.16, 0.44)], Z, 0.009, 0.006)
        b.lathe((s * 0.80, -1.12, ROOF - 0.01), Z, [(0.105, 0), (0.105, 0.075), (0.085, 0.10), (0, 0.106)], 'paint', GREEN, 16)          # air intakes
    b.prism(rrect(0.26, 0.62, 0.035, 2), 0.045, frame((-0.62, -3.02, ROOF), Z, (0, 1, 0)), 'paint', GREEN, 0.006, z0=0.014)
    b.cyl((0.42, -2.72, ROOF + 0.006), (0.42, -2.72, ROOF + 0.035), 0.12, 'paint', GREEN, 24, ch=0.005)
    # ---- the raised roof: rails, hatches of the troops, filler
    for s in (-1, 1):
        b.box((s * 0.205, -0.36, 1.995), (0.045, 0.92, 0.030), 'paint', GREEN, 0.005)
    b.cyl((0, -0.18, 1.978), (0, -0.18, 1.994), 0.15, 'paint', GREEN, 20, ch=0.004)
    b.bolts([(0.13 * math.cos(a), -0.18 + 0.13 * math.sin(a), 1.994) for a in (i * math.pi / 3 for i in range(6))], Z)
    b.box((0, 0.13, 1.990), (0.60, 0.05, 0.022), 'paint', GREEN, 0.005)
    # the antenna
    a = V((0.72, -0.98, ROOF))
    b.lathe(a, Z, [(0.070, -0.01), (0.070, 0.015), (0.045, 0.03), (0.036, 0.09), (0.028, 0.105), (0.022, 0.16), (0.012, 0.17), (0, 0.172)], 'black', (2.2, 2.2, 2.2), 14)
    b.tube([a + Z * 0.16, a + Z * 0.9 + V((0, -0.03, 0)), a + Z * 1.6 + V((0, -0.13, 0)), a + Z * 2.15 + V((0, -0.28, 0))], 0.0055, 'black', ONE, 5, 0.3, 5)
    # ---- the rear plate
    rear(b)
    under(b)


def ring_frame(b, out, inn, h, M, mat='paint', col=GREEN, z0=-0.002):
    """Flat frame between 2 outlines with the same number of points."""
    n = len(out)
    vs = [(x, y, z) for z in (z0, h) for x, y in out] + [(x, y, z) for z in (z0, h) for x, y in inn]
    fs = []
    for i in range(n):
        j = (i + 1) % n
        fs += [(i, j, n + j, n + i), (n + i, n + j, 3 * n + j, 3 * n + i), (3 * n + i, 3 * n + j, 2 * n + j, 2 * n + i)]
    b.emit(vs, fs, mat, col, M=M)


def outside_side(b, s):
    """The right side; mirrored for the left one (s = -1)."""
    Z = V((0, 0, 1))
    P = lambda y, z, h=0.0: V((side_x(z), y, z)) + SIDE_N * h
    # handrails, steps, eyes
    bar(b, P(1.76, 1.735), P(1.31, 1.735), 0.012, 0.055, SIDE_N)
    bar(b, P(1.92, 1.54), P(1.68, 1.54), 0.012, 0.050, SIDE_N)
    bar(b, P(-0.07, 1.775), P(-0.27, 1.775), 0.012, 0.050, SIDE_N)
    for y0, y1, yy in ((1.70, 1.40, 1.55), (-1.36, -1.66, -1.51)):       # the hanging steps between the wheels
        b.tube([(1.44, y0, 1.245), (1.36, y0 - 0.09 * (1 if y0 > y1 else -1), 0.80), (1.36, y1 + 0.09, 0.80), (1.44, y1, 1.245)], 0.014, 'paint', GREEN, 6, 0.03)
        # the stiffening pyramid behind the step
        a = [(1.40, y0 + 0.17, 1.252), (1.40, y1 - 0.17, 1.252), (IW - 0.01, y1 - 0.17, 1.252), (IW - 0.01, y0 + 0.17, 1.252)]
        c = [(1.34, yy + 0.05, 1.02), (1.34, yy - 0.05, 1.02), (IW - 0.01, yy - 0.05, 0.86), (IW - 0.01, yy + 0.05, 0.86)]
        b.emit(a + c, [(0, 1, 5, 4), (1, 2, 6, 5), (3, 0, 4, 7), (4, 5, 6, 7)], 'paint', GREEN, anchor=True)
    # the hatch over the rear axles (heater, tools) with its rail
    M = on_side(-1.47, 1.505)
    b.prism(rrect(0.58, 0.33, 0.055, 2), 0.012, M, 'paint', GREEN, 0.004)
    for z in (1.445, 1.575):
        hinge(b, P(-1.775, z, 0.008), (-0.6, 0, 0.8), SIDE_N, 0.05, 0.014)
    bar(b, P(-1.23, 1.62), P(-1.69, 1.62), 0.012, 0.045, SIDE_N)
    # hinges and rails of the door frame
    b.box((0, 0, 0.006), (0.80, 0.018, 0.012), 'paint', GREEN, 0.003, on_side(-0.06, 1.715))          # drip rail
    # ---- the exhaust: armour cap, casing with bands, cone, pipe
    ax = V((0, -1, 0))
    c = V((1.085, -1.74, 1.815))
    e = V((0, -1, -0.018)).normalized()
    b.lathe(c, e, [(0, -0.02), (0.10, -0.02), (0.150, 0.03), (0.158, 0.05), (0.158, 0.88), (0.150, 0.90), (0.112, 1.56), (0.100, 1.57), (0.100, 1.66), (0.086, 1.66), (0.086, 1.55), (0, 1.55)], 'paint', GREEN, 16)
    for t in (0.10, 0.34, 0.58, 0.82):
        b.lathe(c + e * t, e, [(0.156, 0), (0.166, 0.010), (0.156, 0.020)], 'paint', GREEN, 16)
    for t, r in ((1.05, 0.142), (1.25, 0.128), (1.45, 0.116)):
        b.lathe(c + e * t, e, [(r - 0.004, 0), (r + 0.006, 0.008), (r - 0.008, 0.017)], 'paint', GREEN, 16)
    b.lathe(c + e * 1.575, e, [(0.092, -0.01), (0.092, 0.10), (0.080, 0.10), (0.080, 0.02), (0, 0.02)], 'rust', ONE, 20)
    # the deflector in front of it
    d = [(-1.43, 1.79, 0.10), (-1.60, 1.96, 0.17), (-1.86, 1.985, 0.19), (-1.86, 1.80, 0.33), (-1.62, 1.70, 0.30)]
    q = [V((0.93 + w, y, z)) for y, z, w in d]
    b.emit(q + [p + V((-0.05, 0, -0.03)) for p in q], [(0, 1, 2, 3, 4), (5, 6, 7, 8, 9)[::-1]] + [(i + 5, (i + 1) % 5 + 5, (i + 1) % 5, i) for i in range(5)], 'paint', GREEN)
    for y in (-1.95, -2.55):
        b.box((0.985, y, 1.76), (0.05, 0.04, 0.12), 'paint', GREEN, 0.004)
    # tools: shovel, saw box, crowbar on the ledge
    b.cyl((1.385, -1.95, 1.352), (1.385, -2.38, 1.352), 0.016, 'wood', ONE, 10, ch=0.002)
    b.prism([(-0.095, 0), (0.095, 0), (0.105, 0.20), (0.06, 0.27), (0, 0.29), (-0.06, 0.27), (-0.105, 0.20)], 0.006, on_side(-1.95, 1.375) @ rot('Z', 90) @ at(-0.01, -0.29 + 0.29, 0.012) , 'gunmetal', ONE, 0.002, back=True) if s > 0 else None
    for y in (-2.02, -2.30):
        b.box((1.385, y, 1.355), (0.045, 0.02, 0.045), 'paint', GREEN, 0.003)
    b.cyl(P(-2.02, 1.475, 0.018), P(-3.05, 1.475, 0.018), 0.013, 'gunmetal', ONE, 8, ch=0.003)
    for y in (-2.15, -2.90):
        b.box((0, 0, 0.018), (0.022, 0.05, 0.034), 'paint', GREEN, 0.003, on_side(y, 1.475))
    b.bolts([P(y, 1.63) for y in (-2.22, -2.36)] + [P(y, 1.40) for y in (1.9, 1.5, 1.1, 0.8, -1.9)], SIDE_N, 0.011, 0.012)
    # ---- the cheek: headlamp with its guard, side lamp, mirror, tow cable
    n = V((0.669, 0.1995, 0.716)).normalized()
    o = V((1.235, 2.80, cheek_z(1.235, 2.80)))
    low = lambda x: -0.669 / 0.716 * x - 0.036                       # its foot follows the plate
    b.prism([(-0.10, low(-0.10)), (0.10, low(0.10)), (0.10, 0.10), (-0.10, 0.10)], 0.105, frame(o + V((0, 0.01, 0)), (0, 1, 0), (1, 0, 0)) @ Matrix.Scale(-1, 4, (0, 1, 0)), 'paint', GREEN, 0.006, back=True)
    lamp(b, o + V((0.0, 0.10, 0.225)), (0, 1, -0.02), 0.088, 'headlamp', 'lampf', 0.12)
    M = frame(o + V((0, 0.19, 0.0)), (0, 1, 0), (-1, 0, 0))
    # the arch of the guard, with a slotted lens cover
    b.tube([(-0.125, -0.150, -0.02), (-0.125, 0.235, -0.02)] + [(0.125 * math.cos(a), 0.235 + 0.125 * math.sin(a), -0.02) for a in (math.pi - i * math.pi / 8 for i in range(1, 8))] + [(0.125, 0.235, -0.02), (0.125, 0.055, -0.02)],
           0.011, 'paint', GREEN, 6, 0, M=M)
    for x in (-0.045, 0.045):
        b.tube([(x, 0.06, -0.018), (x, 0.235, 0.012), (x, 0.350, -0.018)], 0.005, 'paint', GREEN, 6, 0.06, M=M)
    b.cyl(o + V((0, 0.05, 0.08)), o + V((0, 0.05, 0.17)), 0.020, 'paint', GREEN, 8)                                  # the post of the lamp
    b.box((0.0, 0.225, -0.022), (0.250, 0.016, 0.016), 'paint', GREEN, 0, M)
    lamp(b, o + V((0.045, 0.145, 0.065)), (0, 1, 0), 0.036, 'amber', 'lampf', 0.03)
    lamp(b, V((1.06, 2.60, cheek_z(1.06, 2.60) + 0.085)), (0.05, 1, 0), 0.066, 'headlamp', 'lampf', 0.075)
    b.cyl((1.06, 2.57, cheek_z(1.06, 2.57) - 0.01), (1.06, 2.57, cheek_z(1.06, 2.57) + 0.035), 0.022, 'paint', GREEN, 10)
    m = V((1.14, 2.45, cheek_z(1.14, 2.45)))        # the mirror
    b.tube([m - n * 0.01, m + n * 0.06, m + V((0.16, 0.06, 0.30))], 0.010, 'paint', GREEN, 8, 0.04)
    T = frame(m + V((0.17, 0.06, 0.40)), (-0.12, -1, 0), (1, 0, 0))
    b.prism(rrect(0.13, 0.20, 0.035, 2), 0.016, T, 'black', (2.5, 2.5, 2.5), 0.004, z0=-0.006, back=True)
    b.prism(rrect(0.112, 0.18, 0.03, 2), 0.0205, T, 'steel', (1.2, 1.25, 1.3), 0, z0=0.015)
    if s > 0:
        # the tow cable, laid along the cheek and the ledge
        pts = [(1.02, 3.30, 0.045), (1.20, 2.96, 0.035), (1.33, 2.62, 0.03), (1.30, 2.45, 0.03), (1.18, 2.35, 0.03)]
        pts = [V((x, y, cheek_z(x, y))) + n * 0.022 for x, y, _ in pts]
        b.tube(pts, 0.014, 'steel', (0.75, 0.72, 0.68), 8, 0.12, 4)
        for p in (pts[1], pts[3]):
            b.box((0, 0, -0.006), (0.05, 0.035, 0.05), 'paint', GREEN, 0.004, frame(p, n))
        b.torus(pts[-1] + V((-0.05, -0.04, 0.05)), n, 0.045, 0.013, 'steel', ONE, 16, 8)
    # wave guards on the nose side
    a, c = V((0.93, 3.66, cheek_z(0.93, 3.66))), V((1.30, 2.90, cheek_z(1.30, 2.90)))
    b.tube([a + n * 0.005, a + n * 0.045, c + n * 0.045, c + n * 0.005], 0.015, 'paint', GREEN, 6, 0.03)


def rear(b):
    """Rear plate: guards over the lamps, water jet flap, plate lamp, lights, hooks."""
    n = V((0, -1, 0.12)).normalized()
    y = lambda z: H_[1] + (z - H_[2]) * (MR[1] - H_[1]) / (MR[2] - H_[2]) if z < 1.5 else MR[1] + (z - 1.5) * (T_[1] - MR[1]) / (T_[2] - 1.5)
    for s in (-1, 1):
        # the curved guards
        prof = [(1.62, -0.004), (1.50, 0.095), (1.36, 0.125), (1.20, 0.085), (1.10, 0.075)]
        x0, x1 = (0.44, 1.06), (0.36, 1.13)
        vs, fs = [], []
        for i, (z, d) in enumerate(prof):
            t = min(1, (1.62 - z) / 0.12)
            for k, x in enumerate((x0[0] + (x1[0] - x0[0]) * t, x0[1] + (x1[1] - x0[1]) * t)):
                vs += [(s * x, y(z) - d, z), (s * x, y(z) - d + 0.012, z - 0.004)]
        for i in range(len(prof) - 1):
            a = i * 4
            fs += [(a, a + 2, a + 6, a + 4), (a + 1, a + 5, a + 7, a + 3), (a, a + 4, a + 5, a + 1), (a + 2, a + 3, a + 7, a + 6)]
        fs += [(0, 1, 3, 2), (len(vs) - 4, len(vs) - 2, len(vs) - 1, len(vs) - 3)]
        if s > 0:
            fs = [f[::-1] for f in fs]
        b.emit(vs, fs, 'paint', GREEN)
        for x in (0.52, 0.96):                   # their oval holes and brackets
            b.prism(rrect(0.13, 0.065, 0.032, 4), 0.004, frame((s * x, y(1.40) - 0.119, 1.41), (0, -1, -0.20), (1, 0, 0)), 'black', ONE, 0)
            b.box((s * x, y(1.35) - 0.05, 1.33), (0.02, 0.12, 0.10), 'paint', GREEN, 0.004)
        # lamps
        c = V((s * 0.845, y(1.70) - 0.012, 1.70))
        M = frame(c, n, (1, 0, 0))
        b.prism(rrect(0.25, 0.125, 0.03, 2), 0.03, M, 'paint', GREEN, 0.005, z0=-0.02)
        pane(b, 'r', 'lampr', [M @ V(p) for p in ((-0.075, -0.036, 0.0315), (0.0, -0.036, 0.0315), (0.0, 0.036, 0.0315), (-0.075, 0.036, 0.0315))], 'red')
        pane(b, 'r', 'lampr', [M @ V(p) for p in ((0.006, -0.036, 0.0315), (0.075, -0.036, 0.0315), (0.075, 0.036, 0.0315), (0.006, 0.036, 0.0315))], 'red')
        for p, q in (((-0.09, 0), (0.012, 0.078)), ((0.003, 0), (0.008, 0.078)), ((0.09, 0), (0.012, 0.078)), ((0, 0.045), (0.192, 0.012)), ((0, -0.045), (0.192, 0.012))):
            b.box((p[0], p[1], 0.034), (q[0], q[1], 0.012), 'paint', GREEN, 0.003, M)
        # round fillers
        M = frame((s * 0.60, y(1.735), 1.735), n, (1, 0, 0))
        b.cyl(M @ V((0, 0, -0.01)), M @ V((0, 0, 0.022)), 0.105, 'paint', GREEN, 24, ch=0.005)
        b.box((0, -0.10, 0.018), (0.05, 0.04, 0.025), 'paint', GREEN, 0.004, M)
        b.cyl(M @ V((0, 0.03, 0.02)), M @ V((0, 0.03, 0.034)), 0.014, 'paint', GREEN, 8)
        # tow hooks and drain
        M = frame((s * 0.86, y(0.80), 0.80), n, (1, 0, 0))
        b.box((0, 0, 0.008), (0.12, 0.14, 0.018), 'paint', GREEN, 0.004, M)
        b.tube([(0, -0.03, 0.01), (0, -0.03, 0.085), (0, 0.05, 0.10), (0, 0.08, 0.06)], 0.018, 'paint', GREEN, 6, 0.03, M=M)
    # the water jet flap
    M = frame((0, y(0.90), 0.90), (0, -1, -0.137), (1, 0, 0))
    b.prism(rrect(0.92, 0.46, 0.07, 2), 0.012, M, 'paint', GREEN, 0.004)
    b.bolts([M @ V((x, yy, 0.012)) for x in (-0.42, -0.2, 0.2, 0.42) for yy in (-0.19, 0.19)], (0, -1, -0.137), 0.010, 0.007)
    drop = [(-0.31, 0.24), (-0.27, 0.285), (-0.21, 0.28), (0.12, 0.17), (0.185, 0.11), (0.20, 0.0), (0.185, -0.12), (0.12, -0.185), (-0.05, -0.19), (-0.13, -0.15)][::-1]
    b.prism(drop, 0.055, M, 'paint', GREEN, 0.010, z0=0.012)
    b.cyl(M @ V((0.03, -0.01, 0.05)), M @ V((0.03, -0.01, 0.068)), 0.135, 'paint', GREEN, 24, ch=0.006)
    b.cyl(M @ V((-0.245, 0.235, 0.05)), M @ V((-0.245, 0.235, 0.085)), 0.028, 'paint', GREEN, 12, ch=0.004)
    M = frame((0, y(1.24), 1.24), (0, -1, -0.137), (1, 0, 0))
    b.box((0, 0, 0.012), (0.28, 0.13, 0.026), 'paint', GREEN, 0.005, M)
    b.box((0, 0, 0.035), (0.14, 0.03, 0.03), 'paint', GREEN, 0.004, M)
    b.box((0, 0, 0.036), (0.03, 0.10, 0.034), 'paint', GREEN, 0.004, M)
    # the plate lamp hood, the step, the vent
    b.emit([(-0.05, y(1.80) - 0.002, 1.80), (0.05, y(1.80) - 0.002, 1.80), (0.075, y(1.52) - 0.002, 1.52), (-0.075, y(1.52) - 0.002, 1.52),
            (-0.035, y(1.80) - 0.03, 1.79), (0.035, y(1.80) - 0.03, 1.79), (0.055, y(1.52) - 0.065, 1.53), (-0.055, y(1.52) - 0.065, 1.53)],
           [(4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)], 'paint', GREEN)
    bar(b, (0.50, y(1.05), 1.05), (0.78, y(1.05), 1.05), 0.012, 0.055, (0, -1, 0))
    bar(b, (0.52, y(0.72), 0.72), (0.80, y(0.72), 0.72), 0.012, 0.07, (0, -1, 0))
    M = frame((-0.36, y(1.74), 1.74), n, (1, 0, 0))
    b.lathe(M @ V((0, 0, -0.01)), n, [(0.055, 0), (0.055, 0.06), (0.045, 0.07), (0.043, 0.02), (0, 0.02)], 'paint', GREEN, 16)


def under(b):
    """Suspension, shock absorbers and reducers behind the wheels; they fill the wells."""
    def one(s):
        for i, y in enumerate(AXLES):
            z = WHEEL_R
            for k in (-1, 1):
                b.tube([(0.50, y + k * 0.17, 0.53), (0.74, y + k * 0.12, 0.505), (0.985, y + k * 0.035, 0.47)], 0.026, 'paint', GREEN, 5, 0)       # lower arm
                b.tube([(0.80, y + k * 0.13, 0.86), (0.985, y + k * 0.03, 0.70)], 0.020, 'paint', GREEN, 5, 0)                                    # upper arm
                b.cyl((0.92, y + k * 0.21, 1.27), (0.95, y + k * 0.15, 0.93), 0.036, 'paint', GREEN, 7)                               # shocks
                b.cyl((0.95, y + k * 0.15, 0.95), (0.98, y + k * 0.09, 0.55), 0.024, 'steel', ONE, 6)
            b.box((0.995, y, 0.585), (0.07, 0.13, 0.32), 'paint', GREEN, 0)                                                                  # the steering knuckle
            b.cyl((0.80, y, z + 0.02), (1.02, y, z), 0.040, 'gunmetal', ONE, 6)                                                                 # drive shaft
            b.lathe((0.99, y, z), (1, 0, 0), [(0.10, 0), (0.13, 0.03), (0.0, 0.03)], 'paint', GREEN, 10)
            b.box((0.865, y, z + 0.02), (0.09, 0.26, 0.26), 'paint', GREEN, 0)
            b.cyl((0.60, y - 0.24, 0.50), (0.60, y + 0.24, 0.50), 0.034, 'paint', GREEN, 7)                                           # torsion bar sleeve
        # mud flap in front of the rear corner
        b.box((1.10, -2.93, 0.60), (0.40, 0.012, 0.16), 'rubber', ONE, 0.003)
    b.sides(one)
    b.lathe((0.0, -2.75, 0.482), (0, 0, -1), [(0.30, 0), (0.29, 0.012), (0.22, 0.014), (0.21, 0.004), (0, 0.004)], 'mesh', ONE, 24)
    for x, y in ((0.3, 2.1), (-0.25, 1.4), (0.2, 0.5), (-0.3, -0.5), (0.3, -1.3), (-0.3, -2.1)):
        b.cyl((x, y, 0.482), (x, y, 0.468), 0.04, 'paint', GREEN, 7)
    for x in (-0.36, -0.12, 0.12, 0.36):
        for y in (1.7, 0.2, -1.6):
            b.box((x, y, 0.478), (0.04, 1.0, 0.012), 'paint', GREEN, 0)


# ------------------------------------------------------------------------------------------------ doors and hatches

def build_doors(D, P):
    """D: builders by node name; P: metas. The hinge positions and axes in the vehicle frame."""
    for s, L in ((1, 'R'), (-1, 'L')):
        mir = Matrix.Scale(s, 4, (1, 0, 0))
        # ---- upper door
        b = D[f'door_{L}_up']
        b.M = mir
        g = 0.004
        poly = [(y + 0.061, (z - 1.27) * math.hypot(1, 1 / SIDE_K)) for y, z in DOOR_UP]
        base = frame((side_x(1.27), -0.061, 1.27), (-SIDE_K, 0, 1), (0, 1, 0))
        pts = ccw(poly)
        b.prism(inset(pts, g), 0.0, base, 'paint', GREEN, 0.004, back=False, z0=-0.024)
        q = inset(pts, 0.03)
        b.prism(q, 0.007, base, 'paint', GREEN, 0.004, back=False, z0=-0.001)            # the pressed panel
        b.lathe(base @ V((0.03, 0.29, 0.006)), SIDE_N, [(0.085, 0), (0.085, 0.012), (0.072, 0.020), (0.052, 0.020), (0.048, 0.014)], 'paint', GREEN, 20)
        b.ball(base @ V((0.03, 0.29, -0.006)), 0.052, 'paint', GREEN, 16, 5, axis=SIDE_N, t0=0.3)
        b.cyl(base @ V((0.03, 0.29, 0.03)), base @ V((0.03, 0.29, 0.060)), 0.018, 'paint', GREEN, 10, ch=0.003)
        b.box((0.07, 0.29, 0.056), (0.09, 0.022, 0.014), 'paint', GREEN, 0.003, base)
        bar(b, base @ V((-0.29, 0.10, 0.006)), base @ V((-0.12, 0.10, 0.006)), 0.011, 0.05, SIDE_N)
        b.cyl(base @ V((-0.22, 0.16, 0)), base @ V((-0.22, 0.16, 0.035)), 0.016, 'paint', GREEN, 10, ch=0.003)
        b.box((-0.22, 0.20, 0.034), (0.022, 0.11, 0.012), 'paint', GREEN, 0.003, base)
        hy = DOOR_Y[0] + 0.012
        hin = V((side_x(1.44), hy, 1.44)) + SIDE_N * 0.016
        axu = V((1 / SIDE_K, 0, 1)).normalized()
        for z in (1.33, 1.55):
            hinge(b, V((side_x(z), hy, z)) + SIDE_N * 0.002, axu, SIDE_N, 0.07, 0.016)
        b.inside = True
        inner = base @ Matrix.Scale(-1, 4, (0, 0, 1))
        b.prism(inset(pts, g), 0.040, inner, 'paint', ENAMEL_L, 0.005, back=False, z0=0.024)
        b.prism(inset(pts, 0.055), 0.050, inner, 'paint', ENAMEL_L, 0.005, back=False, z0=0.040)
        b.tube([inner @ V((x, y, 0.046)) for x, y in inset(pts, 0.022)] + [inner @ V((*inset(pts, 0.022)[0], 0.046))], 0.008, 'rubber', ONE, 6, 0)
        inside_port(b, base @ V((0.03, 0.29, -0.048)), -SIDE_N, (0, 1, 0))
        o = base @ V((-0.22, 0.16, -0.05))
        b.cyl(o, o - SIDE_N * 0.035, 0.020, 'paint', ENAMEL_D, 12, ch=0.003)
        b.box((0.06, 0, -0.03), (0.16, 0.026, 0.012), 'steel', ONE, 0.004, frame(o, SIDE_N, (0, 1, 0)) @ rot('Z', 28))
        b.cyl(o - SIDE_N * 0.036 + V((0, 0.115, 0.05)), o - SIDE_N * 0.075 + V((0, 0.115, 0.05)), 0.014, 'black', ONE, 10, ch=0.003)
        bar(b, base @ V((-0.05, 0.07, -0.05)), base @ V((0.17, 0.07, -0.05)), 0.010, 0.045, -SIDE_N, ENAMEL_D)
        b.inside = False
        P[f'door_{L}_up'] = (V((s * hin.x, hin.y, hin.z)), V((s * axu.x, axu.y, axu.z)), 118)
        # ---- lower door: the step
        b = D[f'door_{L}_down']
        b.M = mir
        o = V((0.95, -0.061, 0.63))
        up = V((0.5, 0, 0.57)).normalized()
        n = V((0.57, 0, -0.5)).normalized()
        base = frame(o, n, (0, 1, 0))
        k = 1 if (base.to_3x3() @ V((0, 1, 0))).dot(up) > 0 else -1
        poly = ccw([((y + 0.061), k * (z - 0.63) * math.hypot(0.5, 0.57) / 0.57) for y, z in DOOR_DN])
        b.prism(inset(poly, g), 0.0, base, 'paint', GREEN, 0.004, back=False, z0=-0.024)
        for t in (0.25, 0.45):
            b.box((0, k * t, 0.006), (0.30, 0.035, 0.012), 'paint', GREEN, 0.004, base)
        for y in (0.13, -0.13):
            b.box((y, k * 0.33, 0.008), (0.03, 0.42, 0.016), 'paint', GREEN, 0.004, base)
            hinge(b, base @ V((y, k * 0.052, 0.002)), (0, 1, 0), n, 0.08, 0.016)
        hin2 = base @ V((0, k * 0.046, 0.016))
        b.inside = True
        inner = base @ Matrix.Scale(-1, 4, (0, 0, 1))
        b.prism(inset(poly, g), 0.036, inner, 'paint', ENAMEL_L, 0.005, back=False, z0=0.024)
        b.prism(inset(poly, 0.05), 0.041, inner, 'rubber', ONE, 0.002, back=False, z0=0.036)
        for y in (0.20, -0.20):
            b.tube([inner @ V((y * 0.95, k * 0.62, 0.036)), inner @ V((y * 0.95, k * 0.62, 0.08)), inner @ V((y * 0.95, k * 0.52, 0.08)), inner @ V((y * 0.95, k * 0.52, 0.036))], 0.009, 'paint', ENAMEL_D, 8, 0.02)
        # the inner side of the ledge piece
        b.box((1.40, -0.061, 1.235), (0.075, DOOR_Y[0] - DOOR_Y[1] - 0.02, 0.035), 'paint', ENAMEL_L, 0.004)
        b.inside = False
        P[f'door_{L}_down'] = (V((s * hin2.x, hin2.y, hin2.z)), V((0, 1, 0)), 76)
    # ---- the hatches of the driver and of the commander
    for name, poly, h, ax in (('hatch_driver', HATCH_D, V((-0.19, 2.08, ROOF)), V((0.225, 0.385, 0)).normalized()), ('hatch_commander', HATCH_C, V((0.36, 2.385, ROOF)), V((1, 0, 0)))):
        b = D[name]
        M = at(0, 0, ROOF)
        b.prism(inset(poly, 0.004), 0.004, M, 'paint', GREEN, 0.004, back=False, z0=-0.02)
        lid = [(x, y) for x, y in inset(poly, -0.022)]
        b.prism(lid, 0.022, M, 'paint', GREEN, 0.007, z0=0.003)
        cx, cy = sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)
        b.prism([((x - cx) * 0.80 + cx, (y - cy) * 0.80 + cy) for x, y in poly], 0.034, M, 'paint', GREEN, 0.012, z0=0.022)
        for k in (-1, 1):
            hinge(b, h + ax * 0.13 * k + V((0, 0, 0.022)), ax, (0, 0, 1), 0.08, 0.018)
        b.cyl((cx + 0.02, cy - 0.10, ROOF + 0.03), (cx + 0.02, cy - 0.10, ROOF + 0.05), 0.024, 'paint', GREEN, 12, ch=0.004)
        b.inside = True
        T = at(0, 0, ROOF) @ Matrix.Scale(-1, 4, (0, 0, 1))
        b.prism(inset(poly, 0.004), 0.034, T, 'paint', ENAMEL_W, 0.004, back=False, z0=0.02)
        pad = [((x - cx) * 0.62 + cx, (y - cy) * 0.62 + cy) for x, y in poly]
        b.prism(pad, 0.052, T, 'leather', ONE, 0.012, back=False, z0=0.034)
        b.cyl((cx + 0.02, cy - 0.23, ROOF - 0.03), (cx + 0.02, cy - 0.23, ROOF - 0.055), 0.016, 'steel', ONE, 10, ch=0.003)
        b.box((cx + 0.07, cy - 0.23, ROOF - 0.055), (0.13, 0.022, 0.010), 'steel', ONE, 0.003)
        b.inside = False
        P[name] = (h + V((0, 0, 0.040)), ax, 105)


# ------------------------------------------------------------------------------------------------ the inside

NZ = V((0, 0, 1))
EYES = [(-0.36, 1.99, 1.62), (0.34, 1.99, 1.62), (-0.25, 0.86, 2.045), (0.26, -0.10, 1.70), (-0.26, -0.10, 1.70), (0.26, -0.50, 1.70), (-0.26, -0.50, 1.70), (0.26, -0.90, 1.70)]
HIPS = [(-0.36, 1.93, 0.93), (0.34, 1.93, 0.93), (-0.25, 0.80, 1.34), (0.22, -0.10, 1.02), (-0.22, -0.10, 1.02), (0.22, -0.50, 1.02), (-0.22, -0.50, 1.02), (0.22, -0.90, 1.02)]
LOOKS = [(0, 1, 0), (0, 1, 0), (0, 1, 0), (1, 0, 0), (-1, 0, 0), (1, 0, 0), (-1, 0, 0), (1, 0, 0)]
EXITS = [((-2.15, 2.0), (-1, 0, 0)), ((2.15, 2.0), (1, 0, 0)), ((-2.15, 1.0), (-1, 0, 0)), ((2.05, 0.35), (1, 0, 0)), ((-2.05, 0.30), (-1, 0, 0)), ((2.15, -0.45), (1, 0, 0)), ((-2.15, -0.45), (-1, 0, 0)),
         ((2.15, -1.25), (1, 0, 0))]
DASH_M = frame((-0.37, 2.69, 1.315), (0, -0.96, 0.28), (1, 0, 0))
STEER_O, STEER_AX = V((-0.36, 2.405, 1.185)), V((0, -0.52, 0.854)).normalized()
STEER_R = 0.215


def dpx(px, py, h=0.0):
    """Pixel of the dash picture -> point on the panel."""
    return DASH_M @ V(((px - 512) / 1024 * DASH_W, (176 - py) / 352 * DASH_H, h))


def inside_port(b, o, n, x):
    """Inner side of a firing port: the ring, the ball, the clamp with its wing nut; n = into the vehicle."""
    n = V(n).normalized()
    M = frame(o, n, x)
    b.lathe(o, n, [(0.088, -0.01), (0.088, 0.016), (0.080, 0.022), (0.060, 0.022), (0.056, 0.014)], 'paint', ENAMEL_D, 16)
    b.ball(o - n * 0.012, 0.060, 'paint', OCHRE, 12, 4, axis=n, t0=0.1)
    b.cyl(o + n * 0.040, o + n * 0.066, 0.026, 'paint', OCHRE, 12)
    b.lathe(o + n * 0.066, n, [(0.018, 0), (0.017, 0.003), (0, 0.003)], 'black', ONE, 12)
    b.box((0, 0.082, 0.026), (0.030, 0.055, 0.014), 'steel', ONE, 0.003, M)
    b.box((0, 0.095, 0.045), (0.050, 0.010, 0.026), 'steel', ONE, 0.003, M)
    b.cyl(M @ V((0, 0.095, 0.02)), M @ V((0, 0.095, 0.05)), 0.007, 'steel', ONE, 8)


def view_block(b, c, d, w=0.165, body=ENAMEL_L, frame_col=OCHRE):
    """Inner head of a TNPO-115: housing, brow pad, ochre frame, bright glass; d = towards the eye."""
    M = frame(c, d, V((0, 0, 1)).cross(V(d)))
    b.box((0, 0.052, -0.02), (w + 0.03, 0.060, 0.085), 'paint', body, 0.008, M)
    b.box((0, 0.020, 0.018), (w + 0.03, 0.016, 0.026), 'leather', (0.5, 0.5, 0.5), 0.005, M)
    for y, h in ((0.006, 0.010), (-0.050, 0.012)):
        b.box((0, y, 0.0), (w + 0.024, h, 0.034), 'paint', frame_col, 0.002, M)
    for s in (-1, 1):
        b.box((s * (w / 2 + 0.003), -0.022, -0.001), (0.016, 0.046, 0.030), 'paint', frame_col, 0.002, M)
        b.cyl(M @ V((s * (w / 2 + 0.018), -0.045, 0.012)), M @ V((s * (w / 2 + 0.018), 0.03, 0.012)), 0.005, 'steel', ONE, 6)
    b.box((0, -0.022, -0.012), (w - 0.006, 0.046, 0.012), 'black', ONE, 0, M)
    h = 0.019
    b.quad([(-w / 2 + 0.006, -0.022 - h, 0.0), (w / 2 - 0.006, -0.022 - h, 0.0), (w / 2 - 0.006, -0.022 + h, 0.0), (-w / 2 + 0.006, -0.022 + h, 0.0)], 'view', ONE, M=M)


def seat(b, x, y, z=0.86, bag=True, a=11):
    """Seat of the driver or the commander: cushion, back, tube frame, the canvas bag behind the back."""
    b.box((x, y + 0.02, z - 0.045), (0.43, 0.43, 0.085), 'leather', ONE, 0.022)
    b.box((x, y + 0.02, z + 0.002), (0.33, 0.33, 0.016), 'leather', ONE, 0.007)
    b.box((x, y + 0.02, z - 0.095), (0.41, 0.41, 0.018), 'paint', ENAMEL_D, 0.004)
    M = at(x, y - 0.205, z - 0.02) @ rot('X', a)
    b.box((0, 0, 0.29), (0.42, 0.065, 0.52), 'leather', ONE, 0.020, M)
    b.box((0, 0.037, 0.29), (0.30, 0.014, 0.40), 'leather', ONE, 0.006, M)
    b.box((0, -0.040, 0.29), (0.40, 0.014, 0.50), 'paint', ENAMEL_D, 0.004, M)
    b.tube([(-0.215, -0.02, 0.0), (-0.215, -0.02, 0.565), (0.215, -0.02, 0.565), (0.215, -0.02, 0.0)], 0.013, 'paint', BLACKP, 8, 0.05, M=M)
    if bag:
        b.box((0, -0.085, 0.24), (0.31, 0.075, 0.33), 'canvas', ONE, 0.022, M)
        b.box((0, -0.128, 0.335), (0.32, 0.014, 0.16), 'canvas', (0.85, 0.85, 0.85), 0.006, M)
        for s in (-0.08, 0.08):
            b.box((s, -0.139, 0.27), (0.022, 0.008, 0.16), 'leather', (1.5, 1.3, 1.1), 0.002, M)
            b.box((s, -0.144, 0.235), (0.028, 0.006, 0.022), 'steel', ONE, 0.002, M)
    for s in (-1, 1):
        b.tube([(x + s * 0.17, y + 0.20, z - 0.10), (x + s * 0.17, y + 0.24, 0.665)], 0.013, 'paint', ENAMEL_D, 8, 0)
        b.tube([(x + s * 0.17, y - 0.17, z - 0.10), (x + s * 0.17, y - 0.15, 0.665)], 0.013, 'paint', ENAMEL_D, 8, 0)
    b.cyl((x + 0.22, y + 0.10, z - 0.10), (x + 0.30, y + 0.12, z - 0.09), 0.007, 'steel', ONE, 8)
    b.ball((x + 0.305, y + 0.121, z - 0.089), 0.014, 'black', ONE, 10, 6)


def knob(b, o, n, r=0.012, h=0.02, col=ONE, mat='black', seg=10):
    b.lathe(o, n, [(r * 1.15, 0), (r * 1.15, h * 0.25), (r * 0.90, h * 0.35), (r * 0.80, h), (0, h)], mat, col, seg)


def toggle(b, o, n, up, a=22):
    n, up = V(n).normalized(), V(up)
    b.lathe(o, n, [(0.0075, -0.001), (0.0075, 0.004), (0.005, 0.006), (0.005, 0.009), (0, 0.009)], 'steel', ONE, 6)
    d = (n * math.cos(math.radians(a)) + up * math.sin(math.radians(a)))
    b.lathe(V(o) + n * 0.006, d, [(0.0022, 0), (0.0034, 0.017), (0, 0.021)], 'steel', (1.3, 1.3, 1.3), 6)


def ebox(b, c, s, n, face=None, col=GREY, knobs=(), up=(0, 0, 1), toggles=0, lid=True):
    """Electric box on a wall: n = its front; face = rectangle of the picture on the front; knobs = [(x, y, r)]."""
    M = frame(c, n, V(up).cross(V(n)))
    b.box((0, 0, 0), s, 'paint', col, 0.006, M)
    w, h, d = s
    if face:
        b.quad([(-w / 2 + 0.008, -h / 2 + 0.008, d / 2 + 0.0015), (w / 2 - 0.008, -h / 2 + 0.008, d / 2 + 0.0015), (w / 2 - 0.008, h / 2 - 0.008, d / 2 + 0.0015), (-w / 2 + 0.008, h / 2 - 0.008, d / 2 + 0.0015)], face, M=M)
    elif lid:
        b.box((0, 0, d / 2 + 0.002), (w * 0.86, h * 0.86, 0.008), 'paint', col, 0.003, M)
    for x, y, r in knobs:
        knob(b, M @ V((x, y, d / 2)), n, r, r * 1.5)
    for i in range(toggles):
        toggle(b, M @ V(((i - (toggles - 1) / 2) * 0.03, -h * 0.2, d / 2 + 0.005)), n, M.to_3x3() @ V((0, 1, 0)))
    for x in (-1, 1):
        for y in (-1, 1):
            b.lathe(M @ V((x * (w / 2 - 0.012), y * (h / 2 - 0.012), d / 2)), n, [(0.005, 0), (0.004, 0.003), (0, 0.004)], 'steel', ONE, 5)
    return M


def ammo_box(b, c, s, yaw=0.0, label='-Y', col=OD):
    """Ammunition box: body, lid, latch, handle and the stencil on one long side."""
    M = at(*c) @ rot('Z', yaw)
    w, d, h = s
    b.box((0, 0, -0.012), (w, d, h - 0.024), 'paint', col, 0.005, M)
    b.box((0, 0, h / 2 - 0.016), (w + 0.008, d + 0.008, 0.028), 'paint', col, 0.005, M)
    for k in (-1, 1):
        b.quad([(k * -w * 0.42, k * -(d / 2 + 0.0015), -h * 0.30), (k * w * 0.42, k * -(d / 2 + 0.0015), -h * 0.30), (k * w * 0.42, k * -(d / 2 + 0.0015), h * 0.16), (k * -w * 0.42, k * -(d / 2 + 0.0015), h * 0.16)], 'ammo', M=M)
        b.box((k * (w / 2 + 0.006), 0, h / 2 - 0.05), (0.012, 0.05, 0.075), 'steel', (0.8, 0.8, 0.75), 0.003, M)
    b.tube([(-0.055, 0, h / 2 - 0.004), (-0.055, 0, h / 2 + 0.022), (0.055, 0, h / 2 + 0.022), (0.055, 0, h / 2 - 0.004)], 0.005, 'steel', ONE, 6, 0.012, M=M)


def dome_lamp(b, o, n=(0, 0, -1)):
    n = V(n).normalized()
    b.lathe(o, n, [(0.062, -0.005), (0.062, 0.014), (0.052, 0.022), (0.047, 0.022)], 'paint', GREY, 16)
    prof = [(0.047, 0.018), (0.040, 0.034), (0.022, 0.044), (0, 0.047)]
    b.lathe(o, n, prof, 'dome', ONE, 16, rect=True)
    for a in (0, 90):
        x = n.orthogonal().normalized()
        x = Matrix.Rotation(math.radians(a), 3, n) @ x
        b.tube([V(o) + x * 0.054 + n * 0.018, V(o) + x * 0.044 + n * 0.042, V(o) + n * 0.056, V(o) - x * 0.044 + n * 0.042, V(o) - x * 0.054 + n * 0.018], 0.0028, 'steel', ONE, 4, 0.02, 1)


def cable(b, pts, r=0.007, mat='rubber', col=ONE, sag=0.0, seg=5):
    pts = [V(p) for p in pts]
    if sag:
        q = [pts[0]]
        for p0, p1 in zip(pts, pts[1:]):
            q += [p0.lerp(p1, t) - NZ * sag * 4 * t * (1 - t) for t in (0.25, 0.5, 0.75, 1)]
        pts = q
    b.tube(pts, r, mat, col, seg, 0.05, 1)


def clips(b, pts, n, w=0.04):
    for p in pts:
        b.box((0, 0, 0.004), (w, 0.014, 0.012), 'steel', ONE, 0.002, frame(p, n))


def dash(b):
    M = DASH_M
    b.box((0, 0, -0.030), (DASH_W + 0.024, DASH_H + 0.024, 0.060), 'paint', GREY, 0.010, M)
    b.quad([(-DASH_W / 2, -DASH_H / 2, 0.0015), (DASH_W / 2, -DASH_H / 2, 0.0015), (DASH_W / 2, DASH_H / 2, 0.0015), (-DASH_W / 2, DASH_H / 2, 0.0015)], 'dash', M=M)
    n = M.to_3x3() @ V((0, 0, 1))
    up = M.to_3x3() @ V((0, 1, 0))
    for k, (x, y, r) in DIALS.items():
        R = r / 1024 * DASH_W
        b.lathe(dpx(x, y), n, [(R * 1.16, 0), (R * 1.14, 0.007), (R * 1.04, 0.010), (R * 0.98, 0.007), (R * 0.97, 0.002)], 'black', (1.6, 1.6, 1.6), 28 if R > 0.04 else 20)
    for k in ('air', 'amp'):                     # hooded lamps over 2 dials
        x, y, r = DIALS[k]
        b.lathe(dpx(x, y - r * 1.5, 0.0), (n + up * -0.5), [(0.016, 0), (0.016, 0.03), (0.011, 0.036), (0, 0.036)], 'paint', BLACKP, 12)
    for x, y, c in LAMPS:
        b.lathe(dpx(x, y), n, [(0.0088, 0), (0.0088, 0.006), (0.0066, 0.007)], 'steel', ONE, 10)
        b.lathe(dpx(x, y, 0.005), n, [(0.0066, 0), (0.0045, 0.006), (0, 0.0075)], 'white', tuple(0.75 * v for v in lin(c)), 10, rect=True)
    for x, y in TOGGLES:
        toggle(b, dpx(x, y, 0.0015), n, up, 20 if (x + y) % 2 else -20)
    for x, y, r in KNOBS:
        knob(b, dpx(x, y, 0.0015), n, r / 1024 * DASH_W, r / 1024 * DASH_W * 1.6)
    b.box((902 / 1024 * DASH_W - DASH_W / 2, (176 - 262) / 352 * DASH_H, 0.022), (0.013, 0.060, 0.014), 'black', ONE, 0.004, M)       # lever of the heater
    knob(b, dpx(902, 240, 0.0015), n, 0.012, 0.022)
    for x in (12, 512, 1012):
        for y in (12, 340):
            b.lathe(dpx(x, y, 0.001), n, [(0.0065, 0), (0.0055, 0.004), (0, 0.005)], 'steel', ONE, 8)
    # the shelf up to the front plate, the pad, the brackets, the bundles of wires behind
    b.box((-0.37, 2.86, 1.462), (0.98, 0.33, 0.012), 'paint', ENAMEL_D, 0.004)
    b.box((-0.37, 2.735, 1.482), (0.96, 0.05, 0.03), 'leather', ONE, 0.010)
    for x in (-0.80, 0.05):
        b.box((x, 2.80, 1.28), (0.012, 0.18, 0.28), 'paint', GREY, 0.003)
    for i in range(6):
        x = -0.72 + i * 0.13
        cable(b, [(x, 2.74, 1.18), (x + 0.02, 2.80, 1.08 - 0.02 * (i % 3)), (x + 0.09, 2.95, 0.98), (0.10, 3.02, 0.92)], 0.008)


def cabin(b):
    n_in = -SIDE_N
    P = lambda y, z, h=0.0: V((side_x(z), y, z)) - SIDE_N * (ARMOUR + h)
    # ---- the floor: ribbed plates over the gears
    for i in range(3):
        x = -0.53 + i * 0.53
        for j in range(8):
            y = 2.66 - j * 0.515
            if y - 0.26 < BULK:
                y = (y + 0.257 + BULK) / 2
                b.box((x, y, 0.655), (0.522, 2 * abs(y - BULK) - 0.01, 0.012), 'floor', ONE, 0.002)
                break
            b.box((x, y, 0.655), (0.522, 0.507, 0.012), 'floor', ONE, 0.002)
            
    for x in (-0.53, 0, 0.53):
        b.box((x, 2.90, 0.70), (0.522, 0.10, 0.012), 'floor', ONE, 0.002)
    dash(b)
    # ---- steering column, pedals, levers
    o = STEER_O - STEER_AX * 0.02
    e = STEER_O - STEER_AX * 0.60
    b.cyl(o, e, 0.021, 'paint', BLACKP, 14)
    b.cyl(o - STEER_AX * 0.03, o - STEER_AX * 0.13, 0.030, 'paint', GREY, 14, ch=0.004)
    b.cyl(e + STEER_AX * 0.10, e - STEER_AX * 0.02, 0.045, 'paint', ENAMEL_D, 14, ch=0.005)
    b.box(e - V((0, -0.01, 0.0)), (0.12, 0.14, 0.12), 'paint', ENAMEL_D, 0.012)
    b.cyl(o - STEER_AX * 0.08, o - STEER_AX * 0.08 + V((0.13, -0.02, 0.05)), 0.005, 'steel', ONE, 8)              # turn signal switch
    b.ball(o - STEER_AX * 0.08 + V((0.135, -0.021, 0.052)), 0.010, 'black', ONE, 10, 6)
    b.box((-0.36, 2.66, 1.150), (0.10, 0.14, 0.02), 'paint', GREY, 0.004)
    for x, y, w in ((-0.55, 2.66, 0.075), (-0.24, 2.66, 0.075)):
        b.tube([(x, 2.79, 1.17), (x, 2.82, 0.90), (x, y + 0.03, 0.80)], 0.011, 'paint', BLACKP, 8, 0.06)
        b.box((0, 0, 0), (w, 0.085, 0.014), 'rubber', ONE, 0.004, at(x, y, 0.80) @ rot('X', -38))
        for k in (-0.024, 0, 0.024):
            b.box((0, k, 0.009), (w * 0.86, 0.008, 0.006), 'rubber', ONE, 0.002, at(x, y, 0.80) @ rot('X', -38))
    b.box((0, 0, 0), (0.07, 0.24, 0.014), 'rubber', ONE, 0.004, at(-0.13, 2.76, 0.775) @ rot('X', 34))
    b.cyl((-0.13, 2.67, 0.71), (-0.13, 2.67, 0.66), 0.014, 'steel', ONE, 8)
    b.box((-0.02, 2.36, 0.72), (0.17, 0.44, 0.12), 'paint', ENAMEL_D, 0.014)                                        # the box of the levers
    for x, y0, y1, h, col, kb in ((-0.06, 2.42, 2.28, 1.06, BLACKP, 0.026), (0.02, 2.44, 2.38, 0.99, ENAMEL_D, 0.017), (0.055, 2.44, 2.42, 0.97, ENAMEL_D, 0.017), (0.00, 2.24, 2.12, 0.95, ENAMEL_D, 0.016)):
        b.tube([(x, y0, 0.77), (x, (y0 + y1) / 2 + 0.03, 0.87), (x, y1, h)], 0.008, 'paint', col, 8, 0.05)
        b.ball((x, y1, h + 0.012), kb, 'black', ONE, 10, 6)
        b.lathe((x, y0, 0.775), NZ, [(0.040, 0), (0.030, 0.012), (0.034, 0.020), (0.022, 0.034), (0.026, 0.042), (0.012, 0.060)], 'rubber', ONE, 14)
    b.tube([(0.10, 2.36, 0.68), (0.10, 2.25, 0.94), (0.10, 2.12, 0.99)], 0.011, 'steel', ONE, 8, 0.04)              # parking brake
    b.cyl((0.10, 2.17, 0.971), (0.10, 2.07, 1.010), 0.016, 'black', ONE, 10, ch=0.004)
    seat(b, -0.36, 1.93)
    seat(b, 0.34, 1.93)
    # ---- the front: under and beside the windows
    ebox(b, (0.30, 2.76, 1.30), (0.20, 0.25, 0.09), (0, -0.96, 0.28), 'fuses')
    ebox(b, (0.53, 2.77, 1.33), (0.17, 0.16, 0.10), (0, -0.96, 0.28), None, OCHRE, [(-0.045, 0.03, 0.013), (0.0, 0.03, 0.013), (0.045, 0.03, 0.013)], toggles=3)
    ebox(b, (0.50, 2.80, 1.16), (0.24, 0.12, 0.10), (0, -0.96, 0.28), 'plate2', GREY)
    b.box((0.36, 2.90, 1.462), (0.52, 0.26, 0.012), 'paint', ENAMEL_D, 0.004)
    b.tube([(0.10, 2.755, 1.41), (0.64, 2.755, 1.41)], 0.012, 'paint', BLACKP, 8, 0)                                  # the hand rail
    for x in (0.14, 0.60):
        b.cyl((x, 2.755, 1.41), (x, 2.84, 1.44), 0.009, 'paint', BLACKP, 8)
    gn = V((0, 0.30, 0.52)).normalized()
    for g in glass_rects():                      # frames of the windows and their latches
        c = sum(g, V((0, 0, 0))) / len(g)
        w = max(p.x for p in g) - min(p.x for p in g)
        M = frame(c - gn * ARMOUR, -gn, (1, 0, 0))
        ring_frame(b, rrect(w + 0.07, 0.485, 0.08, 3), rrect(w - 0.004, 0.411, 0.05, 3), 0.014, M, 'rubber', ONE)
        for x in (-w / 2 + 0.05, w / 2 - 0.05):
            for y in (-0.225, 0.225):
                b.box((x, y, 0.018), (0.03, 0.045, 0.018), 'steel', ONE, 0.004, M)
        b.tube([M @ V((w * 0.30, -0.27, 0.012)), M @ V((w * 0.30, -0.27, 0.07)), M @ V((w * 0.30 - 0.05, -0.28, 0.12))], 0.008, 'steel', ONE, 8, 0.02)
        b.ball(M @ V((w * 0.30 - 0.055, -0.281, 0.125)), 0.014, 'black', ONE, 10, 6)
    # glacis port of the commander, port in the right cheek
    q = dict((t, sum(o, V((0, 0, 0))) / len(o)) for t, o in POCKETS if t in ('glacis', 'cheek'))
    inside_port(b, q['glacis'] - gn * (ARMOUR + 0.004), -gn, (1, 0, 0))
    cn = V((0.669, 0.1995, 0.716)).normalized()
    inside_port(b, q['cheek'] - cn * (ARMOUR + 0.004), -cn, (0, 1, 0))
    # ---- view blocks
    for x, y, dx, dy in ((0.135, 2.335, 0.35, -1), (-0.10, 2.335, -0.25, -1), (-0.355, 2.42, 0, -1), (-0.62, 2.38, 0.45, -1), (0.745, 2.325, -0.55, -1)):
        view_block(b, (x, y, 1.752), (dx, dy, -0.05))
    for s in (-1, 1):
        view_block(b, (s * 0.845, 2.02, 1.755), (-s, -0.25, 0), 0.13)
        for y in (0.44, -0.55):
            view_block(b, (s * 0.90, y, 1.755), (-s, 0, 0), 0.13)
    b.tube([(-0.72, 2.40, 1.715), (-0.36, 2.435, 1.715), (-0.02, 2.36, 1.715), (0.22, 2.36, 1.715)], 0.006, 'steel', ONE, 6, 0.03)
    # ---- the device of the commander: TKN-3
    b.lathe((0.56, 2.41, 1.795), -NZ, [(0.098, -0.008), (0.098, 0.010), (0.098, 0.022), (0.060, 0.022)], 'paint', ENAMEL_W, 20)
    b.lathe((0.56, 2.475, 1.757), -NZ, [(0.172, 0), (0.172, 0.022), (0.150, 0.034), (0.05, 0.034)], 'paint', ENAMEL_W, 20)
    b.box((0.56, 2.455, 1.665), (0.165, 0.135, 0.24), 'paint', OCHRE, 0.010)
    b.box((0.56, 2.383, 1.70), (0.145, 0.018, 0.14), 'paint', OCHRE, 0.006)
    b.box((0.56, 2.355, 1.758), (0.150, 0.045, 0.030), 'leather', (0.5, 0.5, 0.5), 0.010)
    for s in (-1, 1):
        o = V((0.56 + s * 0.034, 2.376, 1.700))
        b.lathe(o, (0, -1, 0.10), [(0.029, 0), (0.029, 0.012), (0.023, 0.016), (0.023, 0.036), (0.027, 0.040), (0.027, 0.056), (0.019, 0.058), (0.017, 0.046)], 'black', (2, 2, 2), 18)
        b.lathe(o + V((0, -0.045, 0.004)), (0, -1, 0.10), [(0.0175, 0), (0, 0.003)], 'view', (0.5, 0.55, 0.7), 16, rect=True)
        a = V((0.56 + s * 0.085, 2.43, 1.565))
        b.box(a, (0.03, 0.05, 0.04), 'paint', OCHRE, 0.005)
        b.cyl(a, a + V((s * 0.055, -0.055, -0.075)), 0.017, 'black', (2, 2, 2), 14, ch=0.004)
    b.bolts([(0.56 + x, 2.3865, z) for x in (-0.074, 0.074) for z in (1.565, 1.60, 1.77)], (0, -1, 0), 0.005, 0.004, 'steel', ONE)
    # ---- the radio on the right sponson, the box of the intercom
    M = ebox(b, (0.985, 2.02, 1.395), (0.31, 0.215, 0.24), (-1, 0, 0.12), 'radio', OD)
    rn = V((-1, 0, 0.12)).normalized()
    for i in range(3):
        knob(b, M @ V(((136 + i * 30) / 224 * 0.294 - 0.147, 0.0995 - 34 / 160 * 0.199, 0.122)), rn, 0.011, 0.018, (2, 2, 2))
    for i in range(4):
        b.lathe(M @ V(((34 + i * 24) / 224 * 0.294 - 0.147, 0.0995 - 122 / 160 * 0.199, 0.121)), rn, [(0.011, 0), (0.011, 0.014), (0.008, 0.016), (0, 0.016)], 'steel', ONE, 10)
        cable(b, [M @ V(((34 + i * 24) / 224 * 0.294 - 0.147, -0.052, 0.135)), M @ V((-0.10 + i * 0.03, -0.088, 0.160)), M @ V((-0.155 + 0.01 * i, -0.094, 0.10)), M @ V((-0.19, -0.090, 0.02 - 0.01 * i))], 0.006)
    ebox(b, (0.95, 1.72, 1.40), (0.17, 0.21, 0.16), (-1, 0, 0.12), None, OD, [(-0.04, 0.05, 0.014), (0.04, 0.05, 0.014)], toggles=2)
    ebox(b, (0.765, 2.30, 1.10), (0.13, 0.17, 0.06), (-1, 0, 0), None, BLACKP, [(0, 0.035, 0.018)], toggles=2)
    cable(b, [(0.735, 2.28, 1.02), (0.70, 2.24, 0.90), (0.62, 2.16, 0.92), (0.58, 2.10, 1.10)], 0.006)
    ebox(b, (-0.765, 2.14, 1.05), (0.15, 0.17, 0.06), (1, 0, 0), None, BLACKP, [(0.0, 0.035, 0.018)], toggles=1)
    b.quad([(-0.7925, 1.86, 1.02), (-0.7925, 2.02, 1.02), (-0.7925, 2.02, 1.14), (-0.7925, 1.86, 1.14)], 'plate')
    b.quad([(0.7925, 1.98, 0.95), (0.7925, 1.80, 0.95), (0.7925, 1.80, 1.085), (0.7925, 1.98, 1.085)], 'plate2')
    # ---- the left side of the driver: washer tank, heater, hoses, the hatch crank
    b.box((-0.985, 2.30, 1.38), (0.20, 0.16, 0.17), 'paint', ENAMEL_W, 0.02)
    b.cyl((-0.985, 2.30, 1.46), (-0.985, 2.30, 1.49), 0.028, 'black', (2, 2, 2), 14, ch=0.004)
    b.cyl((-0.70, 2.62, 0.98), (-0.70, 2.92, 0.98), 0.085, 'paint', ENAMEL_D, 20, ch=0.008)
    b.lathe((-0.70, 2.621, 0.98), (0, -1, 0), [(0.060, 0), (0.060, 0.004), (0, 0.005)], 'mesh', ONE, 18)
    b.tube([(-0.72, 2.80, 1.05), (-0.78, 2.72, 1.22), (-0.80, 2.60, 1.40), (-0.74, 2.55, 1.56)], 0.026, 'rubber', ONE, 7, 0.10, 3, wave=0.10)
    b.tube([(0.74, 2.86, 0.80), (0.72, 2.70, 1.0), (0.74, 2.62, 1.25), (0.72, 2.60, 1.50)], 0.026, 'rubber', ONE, 7, 0.10, 3, wave=0.10)
    b.cyl((-0.86, 2.0, 1.31), (-0.86, 1.45, 1.31), 0.045, 'canvas', ONE, 14, ch=0.008)
    b.cyl((-1.02, 2.15, 1.345), (-1.02, 0.62, 1.345), 0.038, 'canvas', (0.8, 0.85, 0.7), 14, ch=0.006)                # the spare barrel in its case
    for y in (1.95, 1.5, 1.05, 0.7):
        b.box((-1.02, y, 1.345), (0.085, 0.022, 0.085), 'leather', ONE, 0.006)
    # ---- the roof: ring of the turret, beams, cable runs, lamps
    c = V((RING.x, RING.y, ROOF - ARMOUR))
    b.lathe(c, -NZ, [(0.735, -0.004), (0.735, 0.022), (0.722, 0.030), (0.672, 0.030), (0.660, 0.022), (0.660, -0.030)], 'paint', ENAMEL_W, 44)
    b.bolts([(c.x + 0.697 * math.cos(a), c.y + 0.697 * math.sin(a), c.z - 0.030) for a in (2 * math.pi * i / 24 for i in range(24))], -NZ, 0.010, 0.008, 'steel', ONE)
    z = ROOF - ARMOUR
    for s in (-1, 1):
        b.box((s * 0.845, 1.50, z - 0.024), (0.05, 0.62, 0.050), 'paint', ENAMEL_W, 0.007)
        b.box((s * 0.845, 0.50, z - 0.024), (0.05, 0.50, 0.050), 'paint', ENAMEL_W, 0.007)
        for k, (dx, dz, r, m, col) in enumerate(((0.0, -0.060, 0.011, 'rubber', ONE), (0.022, -0.064, 0.008, 'rubber', (1.5, 1.4, 1.2)), (-0.02, -0.058, 0.006, 'steel', ONE), (0.036, -0.078, 0.008, 'rubber', ONE))):
            cable(b, [(s * (0.86 + dx), 1.95, z + dz), (s * (0.86 + dx), 1.0, z + dz - 0.004 * k), (s * (0.87 + dx), 0.2, z + dz), (s * (0.87 + dx), -1.11, z + dz)], r, m, col)
        clips(b, [(s * 0.868, y, z - 0.072) for y in (1.7, 1.3, 0.85, 0.2, -0.2, -0.8)], -NZ, 0.09)
        # the troops: ports, belts of the rifles, ribs of the plates
        for p in PORTS:
            y, zz = sum(q[0] for q in p) / 4, sum(q[1] for q in p) / 4
            o = P(y, zz, 0.004)
            inside_port(b, V((s * o.x, o.y, o.z)), (-s * SIDE_N.x, 0, -SIDE_N.z), (0, 1, 0))
        for y in (0.80, 0.335, -0.455, -0.95):
            M = frame(P(y, 1.565, 0.006), n_in, (0, 1, 0))
            M = (Matrix.Scale(-1, 4, (1, 0, 0)) @ M) if s < 0 else M
            b.box((0, 0, 0), (0.030, 0.60, 0.022), 'paint', ENAMEL_L, 0.004, M)
        # the frame of the door opening: the grab bar
        bar(b, (s * 1.02, 0.36, 1.70), (s * 1.24, 0.36, 1.40), 0.012, 0.06, (-s * SIDE_N.x, 0, -SIDE_N.z), ENAMEL_D)
        b.tube([(s * 0.785, 0.42, 0.70), (s * 0.785, 0.42, 1.26)], 0.014, 'paint', ENAMEL_D, 8, 0)
        for y in (1.95, 1.45, 0.95, -0.85):      # ribs on the inner walls of the wells
            b.box((s * 0.787, y, 0.97), (0.020, 0.040, 0.58), 'paint', ENAMEL_L, 0.004)
        b.tube([(s * 0.775, 2.55, 0.74), (s * 0.775, 0.40, 0.74)], 0.015, 'paint', ENAMEL_D, 8, 0)
        b.tube([(s * 0.770, 2.50, 0.79), (s * 0.770, 0.40, 0.79)], 0.009, 'paint', (0.35, 0.10, 0.06), 8, 0)
    # beams behind the turret
    for x in (-0.31, 0.31):
        b.box((x, -0.36, 1.935), (0.035, 0.94, 0.030), 'paint', ENAMEL_W, 0.005)
    b.box((0, 0.215, 1.925), (0.66, 0.04, 0.05), 'paint', ENAMEL_W, 0.006)
    for x, y in ((-0.62, 1.72), (0.62, 1.70)):
        dome_lamp(b, (x, y, z))
    dome_lamp(b, (0, -0.62, 1.945))
    dome_lamp(b, (0, 0.02, 1.945))
    # inner sides of the 2 hatches over the troops
    for s in (-1, 1):
        nn = V((s * 0.107, 0, 0.623)).normalized()
        zr = lambda x: 1.98 - (abs(x) - 0.31) * 0.107 / 0.623
        M = frame((s * 0.62, -0.36, zr(0.62) - ARMOUR - 0.002), -nn, (0, 1, 0))
        b.prism(rrect(0.62, 0.46, 0.07, 2), 0.018, M, 'paint', ENAMEL_W, 0.005)
        b.prism(rrect(0.52, 0.36, 0.06, 2), 0.026, M, 'paint', ENAMEL_W, 0.005, z0=0.018)
        b.torus(M @ V((0.05, 0, 0.032)), -nn, 0.095, 0.014, 'rubber', ONE, 20, 6)
        b.box((-0.17, 0.0, 0.040), (0.028, 0.19, 0.014), 'steel', ONE, 0.004, M)
        b.cyl(M @ V((-0.17, 0.08, 0.04)), M @ V((-0.17, 0.08, 0.085)), 0.012, 'black', ONE, 10, ch=0.003)
    troops(b)
    bulkhead(b)


def troops(b):
    """The benches back to back, the racks on the sponsons, the folded seats, the kit."""
    y0, y1 = 0.10, -1.11
    ym, L = (y0 + y1) / 2, y0 - y1
    b.box((0, ym, 0.80), (0.50, L, 0.235), 'paint', ENAMEL_L, 0.012)
    b.box((0, ym, 0.675), (0.56, L + 0.02, 0.03), 'paint', ENAMEL_D, 0.005)
    for s in (-1, 1):
        for k in range(3):
            y = y0 - (k + 0.5) * L / 3
            b.box((s * 0.250, y, 0.948), (0.375, L / 3 - 0.012, 0.070), 'leather', ONE, 0.020)
            M = at(s * 0.085, y, 0.975) @ rot('Y', -s * 9)
            b.box((0, 0, 0.235), (0.060, L / 3 - 0.012, 0.44), 'leather', ONE, 0.018, M)
        b.tube([(s * 0.05, y0 + 0.015, 0.92), (s * 0.02, y0 + 0.015, 1.435), (s * 0.02, y1 - 0.0, 1.435)], 0.014, 'paint', ENAMEL_D, 8, 0.05)
        for y in (y0 - 0.2, y0 - 0.60, y0 - 1.0):
            b.box((s * 0.2525, y, 0.79), (0.012, 0.28, 0.16), 'paint', ENAMEL_L, 0.004)
            b.cyl((s * 0.256, y, 0.83), (s * 0.268, y, 0.83), 0.013, 'steel', ONE, 8)
    b.emit([(-0.25, y0 + 0.004, 0.92), (0.25, y0 + 0.004, 0.92), (0.075, y0 + 0.004, 1.43), (-0.075, y0 + 0.004, 1.43)], [(3, 2, 1, 0)], 'paint', ENAMEL_L)
    # the ammunition on the right sponson, the kit on the left one
    for i, (y, x) in enumerate(((1.42, 0.975), (1.05, 0.975), (0.68, 0.975))):
        ammo_box(b, (x, y, 1.385), (0.335, 0.165, 0.200), 90)
        b.box((x, y + 0.0, 1.489), (0.200, 0.026, 0.004), 'canvas', (0.8, 0.8, 0.7), 0.001)
    ammo_box(b, (0.965, -0.655, 1.375), (0.30, 0.15, 0.175), 90)
    ammo_box(b, (0.965, -0.985, 1.375), (0.28, 0.15, 0.175), 90)
    for x in (0.86, ):
        b.box((x, 1.05, 1.315), (0.012, 1.15, 0.05), 'paint', ENAMEL_D, 0.003)
    b.box((-0.955, -0.70, 1.375), (0.22, 0.34, 0.17), 'canvas', ONE, 0.035)
    b.box((-0.842, -0.70, 1.39), (0.012, 0.10, 0.10), 'canvas', (0.6, 0.6, 0.55), 0.005)
    b.box((-0.838, -0.70, 1.39), (0.010, 0.022, 0.075), 'paint', REDP, 0.002)                                        # the first aid bag
    b.box((-0.838, -0.70, 1.39), (0.0070, 0.075, 0.022), 'paint', REDP, 0.002)
    # fire extinguisher at the door post
    c = V((-0.735, 0.55, 0.70))
    b.lathe(c, NZ, [(0, 0), (0.052, 0), (0.058, 0.012), (0.058, 0.30), (0.040, 0.345), (0.020, 0.36), (0.020, 0.385), (0, 0.385)], 'paint', REDP, 18)
    b.box(c + V((0.0, -0.02, 0.40)), (0.03, 0.09, 0.03), 'black', (2, 2, 2), 0.005)
    b.tube([c + V((0, 0.03, 0.39)), c + V((0.05, 0.07, 0.34)), c + V((0.058, 0.05, 0.12))], 0.008, 'rubber', ONE, 8, 0.04)
    for z in (0.09, 0.27):
        b.torus(c + V((0, 0, z)), NZ, 0.060, 0.005, 'steel', ONE, 18, 6)
    # 2 folded seats at the walls beside the turret
    for s in (-1, 1):
        y = 1.42
        b.box((s * 0.745, y, 0.98), (0.055, 0.36, 0.34), 'leather', ONE, 0.018)
        b.box((s * 0.710, y, 0.86), (0.030, 0.34, 0.012), 'paint', ENAMEL_D, 0.003)
        for k in (-0.13, 0.13):
            b.tube([(s * 0.785, y + k, 0.80), (s * 0.735, y + k, 0.795), (s * 0.70, y + k, 0.84)], 0.010, 'paint', ENAMEL_D, 8, 0.02)
    # clips with a canteen, a canvas roll
    b.cyl((-0.90, 0.46, 1.34), (-0.90, 0.46, 1.50), 0.055, 'paint', OD, 16, ch=0.012)
    b.cyl((-0.90, 0.46, 1.50), (-0.90, 0.46, 1.525), 0.016, 'black', (2, 2, 2), 10, ch=0.003)
    b.cyl((-1.0, -0.93, 1.34), (-0.80, -0.93, 1.34), 0.055, 'canvas', (0.75, 0.8, 0.65), 14, ch=0.01)


def bulkhead(b):
    y = BULK
    n = V((0, 1, 0))
    for s in (-1, 1):
        M = frame((s * 0.40, y, 1.30), n, (-1, 0, 0))
        b.prism(rrect(0.70, 0.80, 0.05, 2), 0.014, M, 'paint', ENAMEL_L, 0.004)
        b.bolts([M @ V((x, z, 0.014)) for x in (-0.32, 0, 0.32) for z in (-0.37, -0.12, 0.12, 0.37)], n, 0.009, 0.006, 'steel', ONE)
    # the fan and the louvres
    c = V((-0.42, y + 0.014, 1.47))
    b.lathe(c, n, [(0.155, 0), (0.155, 0.040), (0.145, 0.046), (0.138, 0.046), (0.136, 0.006), (0, 0.006)], 'paint', ENAMEL_D, 28)
    b.cyl(c + n * 0.006, c + n * 0.034, 0.034, 'paint', BLACKP, 14, ch=0.004)
    for i in range(6):
        b.box((0.082, 0, 0.018), (0.10, 0.055, 0.004), 'paint', BLACKP, 0.001, frame(c, n, (1, 0, 0)) @ rot('Z', i * 60) @ rot('X', 24))
    for r in (0.05, 0.09, 0.13):
        b.torus(c + n * 0.044, n, r, 0.0028, 'steel', ONE, 18, 4)
    for a in (0, 60, 120):
        d = V((math.cos(math.radians(a)), 0, math.sin(math.radians(a)))) * 0.14
        b.cyl(c + n * 0.044 - d, c + n * 0.044 + d, 0.003, 'steel', ONE, 5)
    b.box((-0.42, y + 0.018, 1.13), (0.42, 0.012, 0.24), 'louvre', ONE, 0.003)
    # boxes, plates, pipes
    ebox(b, (0.22, y + 0.055, 1.62), (0.26, 0.16, 0.08), n, None, GREY, [(-0.08, 0.035, 0.012), (-0.03, 0.035, 0.012)], toggles=4)
    ebox(b, (0.60, y + 0.055, 1.62), (0.20, 0.20, 0.08), n, 'fuses')
    ebox(b, (0.62, y + 0.050, 1.30), (0.17, 0.14, 0.07), n, None, OCHRE, [(0.0, 0.02, 0.02)])
    b.quad([(0.42, y + 0.0165, 1.20), (0.24, y + 0.0165, 1.20), (0.24, y + 0.0165, 1.335), (0.42, y + 0.0165, 1.335)], 'plate')
    b.lathe((0.44, y + 0.014, 1.47), n, [(0.036, 0), (0.036, 0.02), (0.030, 0.024), (0.028, 0.018)], 'black', (2, 2, 2), 18)
    b.lathe((0.44, y + 0.030, 1.47), n, [(0.0285, 0), (0, 0.0005)], 'gauge', ONE, 18, rect=True)
    for x, z0, z1, r in ((0.73, 0.70, 1.80, 0.018), (0.68, 0.70, 1.12, 0.012), (-0.73, 0.70, 1.80, 0.014), (-0.69, 0.70, 1.80, 0.009)):
        b.cyl((x, y + 0.03, z0), (x, y + 0.03, z1), r, 'paint', ENAMEL_D if r > 0.01 else REDP, 10)
        clips(b, [(x, y + 0.045, z) for z in (0.85, 1.05)], n, 0.034)
    for i in range(4):
        cable(b, [(0.14 + 0.05 * i, y + 0.08, 1.54), (0.12 + 0.06 * i, y + 0.07, 1.47 - 0.01 * i), (0.30 + 0.09 * i, y + 0.05, 1.42 - 0.012 * i), (0.66, y + 0.04, 1.42 - 0.012 * i)], 0.006, sag=0.012)
    cable(b, [(0.22, y + 0.06, 1.70), (0.10, y + 0.05, 1.78), (-0.2, y + 0.04, 1.80), (-0.80, y + 0.04, 1.77)], 0.010, sag=0.01)
    cable(b, [(0.60, y + 0.06, 1.72), (0.70, y + 0.05, 1.78), (0.84, y + 0.04, 1.76)], 0.010)
    b.box((0.40, y + 0.12, 0.76), (0.40, 0.20, 0.19), 'paint', OD, 0.008)


def steering(b):
    """The wheel in the vehicle frame; the node frame has its local -Y (glTF +Z) along the axis."""
    T = frame(STEER_O, STEER_AX, (1, 0, 0))
    b.torus((0, 0, 0), (0, 0, 1), STEER_R, 0.0135, 'black', (2.0, 2.0, 2.0), 36, 8, T)
    for i in range(3):
        a = math.radians(90 + 120 * i)
        d = V((math.cos(a), math.sin(a), 0))
        b.tube([d * 0.035 + V((0, 0, -0.030)), d * 0.10 + V((0, 0, -0.022)), d * (STEER_R - 0.004)], 0.0095, 'black', (2.0, 2.0, 2.0), 8, 0.05, M=T)
    b.lathe((0, 0, 0), (0, 0, 1), [(0.030, -0.060), (0.046, -0.050), (0.050, -0.030), (0.047, -0.014), (0.040, -0.008)], 'black', (2.0, 2.0, 2.0), 20, T)
    b.lathe((0, 0, 0), (0, 0, 1), [(0.036, -0.012), (0.034, -0.004), (0.020, 0.001), (0, 0.002)], 'black', (4.0, 4.0, 4.0), 20, T)
    for i in range(12):                          # finger grips under the rim
        a = 2 * math.pi * (i + 0.5) / 12
        b.ball((STEER_R * math.cos(a), STEER_R * math.sin(a), -0.0085), 0.0105, 'black', (2.0, 2.0, 2.0), 6, 4, T)


def needle(b, key):
    x, y, r = DIALS[key]
    R = r / 1024 * DASH_W
    o = dpx(x, y, 0.0)
    n = DASH_M.to_3x3() @ V((0, 0, 1))
    a = math.radians(-SWEEP)
    d = DASH_M.to_3x3() @ V((math.sin(a), math.cos(a), 0))
    M = frame(o, n, d)
    b.box((R * 0.36, 0, 0.0055), (R * 0.92, 0.0024, 0.0012), 'white', ONE, 0, M)
    b.lathe(o, n, [(R * 0.12, 0.003), (R * 0.12, 0.0068), (R * 0.08, 0.0082), (0, 0.0082)], 'black', (2, 2, 2), 14)


# ------------------------------------------------------------------------------------------------ the turret BPU-1

CONE_R0, CONE_R1, CONE_H = 0.76, 0.41, 0.36
TRUN = V((0, 0.27, 0.17))                        # the trunnion in the turret frame
DRUM_R, SLOT = 0.145, (-0.145, 0.255, 0.022, 0.335)
SIGHT = V((-0.255, 0.485, 0.300))
MUZZLE_K, MUZZLE_P = 1.42, 0.60                  # muzzle distances from the trunnion
PKT_X = 0.155


def cone_r(h, off=0.0):
    return CONE_R0 - off - (CONE_R0 - CONE_R1) * h / CONE_H


def slot_outline(off, n=6):
    x0, x1, h0, h1 = SLOT
    p = [(x0 + (x1 - x0) * i / n, h0) for i in range(n)] + [(x1, h0 + (h1 - h0) * i / n) for i in range(n)] + \
        [(x1 - (x1 - x0) * i / n, h1) for i in range(n)] + [(x0, h1 - (h1 - h0) * i / n) for i in range(n)]
    return [(math.asin(x / cone_r(h, off)), h) for x, h in p]


def cone_shell(b, off, h1, col, inward, n=40, h0=0.0):
    K = 0.6
    th = [-math.pi + 2 * math.pi * i / n for i in range(n + 1)]
    outer = [V((t * K, h0, 0)) for t in th] + [V((math.pi * K, h0 + (h1 - h0) * k / 3, 0)) for k in (1, 2)] + [V((t * K, h1, 0)) for t in th[::-1]] + \
            [V((-math.pi * K, h0 + (h1 - h0) * k / 3, 0)) for k in (2, 1)]
    hole = [V((t * K, h, 0)) for t, h in slot_outline(off)]
    vs, fs = tri_plane(outer, [hole], step=0.22)[0]
    P = [V((cone_r(v.y, off) * math.sin(v.x / K), cone_r(v.y, off) * math.cos(v.x / K), v.y)) for v in vs]
    b.key = {}
    b.emit(P, fs if inward else [f[::-1] for f in fs], 'paint', col, [[(vs[i].x, vs[i].y) for i in (f if inward else f[::-1])] for f in fs], anchor=True)
    b.key = None


def turret(b):
    b.M = Matrix.Translation(RING)
    X, Y = V((1, 0, 0)), V((0, 1, 0))
    # ---- outside
    cone_shell(b, 0.0, CONE_H - 0.008, GREEN, False)
    r1 = cone_r(CONE_H - 0.008)
    b.lathe((0, 0, 0), NZ, [(r1, CONE_H - 0.008), (r1 - 0.012, CONE_H), (0, CONE_H)], 'paint', GREEN, 40)
    b.lathe((0, 0, 0), NZ, [(0.700, 0.010), (0.785, 0.010), (0.785, 0.022), (0.750, 0.026)], 'paint', GREEN, 40)                 # the skirt over the ring
    out = [(cone_r(h) * math.sin(t), cone_r(h) * math.cos(t), h) for t, h in slot_outline(0.0)]
    k = len(out)
    b.emit(out + [(x, 0.16, h) for x, y, h in out], [(i, (i + 1) % k, (i + 1) % k + k, i + k) for i in range(k)], 'paint', GREEN)
    x0, x1, h0, h1 = SLOT
    for x in (x0 - 0.006, x1 + 0.006):           # the lips of the recess
        b.tube([(x, math.sqrt(cone_r(h) ** 2 - x * x) + 0.002, h) for h in (h0, 0.12, 0.23, h1 + 0.005)], 0.007, 'paint', GREEN, 8, 0)
    # the housing of the sight with its flap
    sx, sy, sh = SIGHT
    b.box((sx, sy - 0.072, sh - 0.055), (0.180, 0.144, 0.190), 'paint', GREEN, 0.010)
    M = frame((sx, sy, sh), Y, X)
    ring_frame(b, rrect(0.150, 0.105, 0.012, 2), rrect(0.116, 0.074, 0.008, 2), 0.012, M @ rot('Z', 0))
    b.quad([(-0.058, -0.037, 0.003), (0.058, -0.037, 0.003), (0.058, 0.037, 0.003), (-0.058, 0.037, 0.003)], 'black', (3.2, 3.8, 5.0), M=M)
    f = V((sx, sy - 0.01, sh + 0.052))
    b.box((0, 0.060, 0.0), (0.15, 0.12, 0.010), 'paint', GREEN, 0.003, frame(f, (0, 0.5, 0.9), X) @ rot('X', 38))
    hinge(b, f, X, (0, 0, 1), 0.10, 0.009)
    # the periscope of the gunner, plugs, eyes, handrail, side window
    b.box((-0.25, 0.0, CONE_H + 0.017), (0.20, 0.17, 0.038), 'paint', GREEN, 0.006)
    b.emit([(-0.33, 0.055, CONE_H + 0.034), (-0.17, 0.055, CONE_H + 0.034), (-0.17, -0.06, CONE_H + 0.034), (-0.33, -0.06, CONE_H + 0.034),
            (-0.315, 0.030, CONE_H + 0.100), (-0.185, 0.030, CONE_H + 0.100), (-0.185, -0.045, CONE_H + 0.100), (-0.315, -0.045, CONE_H + 0.100)],
           [(4, 5, 6, 7)[::-1], (0, 1, 5, 4)[::-1], (1, 2, 6, 5)[::-1], (2, 3, 7, 6)[::-1], (3, 0, 4, 7)[::-1]], 'paint', GREEN)
    b.quad([(-0.310, 0.0525, CONE_H + 0.047), (-0.310, 0.0395, CONE_H + 0.082), (-0.190, 0.0395, CONE_H + 0.082), (-0.190, 0.0525, CONE_H + 0.047)], 'black', (3, 3.4, 3.8))
    for a, h in ((-62, 0.17), (-118, 0.24)):
        n = V((math.sin(math.radians(a)), math.cos(math.radians(a)), 0.97)).normalized()
        p = V((cone_r(h) * math.sin(math.radians(a)), cone_r(h) * math.cos(math.radians(a)), h))
        b.lathe(p, n, [(0.060, -0.006), (0.060, 0.008), (0.052, 0.012), (0, 0.012)], 'paint', GREEN, 20)
    for a, h in ((-88, 0.20), (52, 0.24)):
        a = math.radians(a)
        n = V((math.sin(a), math.cos(a), 0.97)).normalized()
        p = V((cone_r(h) * math.sin(a), cone_r(h) * math.cos(a), h))
        periscope(b, p + n * 0.004, V((math.sin(a), math.cos(a), 0.25)), w=0.11, h=0.045)
    for a in (28, -152, 180):
        a = math.radians(a)
        p = V((0.36 * math.sin(a), 0.36 * math.cos(a), CONE_H))
        t = V((math.cos(a), -math.sin(a), 0)) * 0.035
        b.tube([p - t - NZ * 0.005, p - t * 0.8 + NZ * 0.05, p + t * 0.8 + NZ * 0.05, p + t - NZ * 0.005], 0.010, 'paint', GREEN, 8, 0.03)
    # the smoke launchers 902V
    for i in range(6):
        x = (i - 2.5) * 0.112
        yy = -math.sqrt(max(0.0, 1 - (x / 0.9) ** 2))
        p, d = V((x, yy * 0.700, 0.125)), V((0, 0.66, 0.75)).normalized()
        b.lathe(p, d, [(0, 0), (0.036, 0), (0.044, 0.012), (0.044, 0.185), (0.049, 0.187), (0.049, 0.212), (0.042, 0.212), (0.040, 0.195), (0, 0.195)], 'paint', GREEN, 10)
        b.cyl(p - d * 0.03, p, 0.018, 'black', (2, 2, 2), 8)
        b.box(p + V((0.056, 0.02, 0.035)), (0.007, 0.14, 0.13), 'paint', GREEN, 0.002)
    b.tube([(-0.345, -0.655, 0.225)] + [(x, -math.sqrt(1 - (x / 0.9) ** 2) * 0.700 + 0.012, 0.205) for x in (-0.28, -0.14, 0, 0.14, 0.28)] + [(0.345, -0.655, 0.225)], 0.010, 'paint', GREEN, 8, 0.05)
    # ---- inside
    b.inside = True
    cone_shell(b, 0.018, CONE_H - 0.018, ENAMEL_W, True, h0=-0.004)
    r = cone_r(CONE_H - 0.018, 0.018)
    b.emit(
        [(0, 0, CONE_H - 0.018)] + [(r * math.sin(2 * math.pi * i / 40 - math.pi), r * math.cos(2 * math.pi * i / 40 - math.pi), CONE_H - 0.018) for i in range(40)],
        [(0, i + 1, (i + 1) % 40 + 1) for i in range(40)], 'paint', ENAMEL_W, anchor=True)
    b.lathe((0, 0, 0), NZ, [(0.742, -0.004), (0.650, -0.004), (0.650, -0.055), (0.628, -0.060), (0.612, -0.050), (0.612, 0.012), (0.735, 0.012)][::-1], 'paint', ENAMEL_D, 44)
    for i in range(36):                          # the teeth of the ring
        a = 2 * math.pi * i / 36
        b.quad([(0.606 * math.cos(a + d), 0.606 * math.sin(a + d), h) for d, h in ((-0.03, -0.048), (0.03, -0.048), (0.03, 0.008), (-0.03, 0.008))][::-1], 'steel')
    # the frame that carries the cradle
    for x in (-0.150, 0.262):
        b.prism([(-0.13, -0.22), (0.12, -0.20), (0.13, -0.04), (0.06, 0.07), (-0.06, 0.07), (-0.16, -0.06)], 0.012, frame((x - (0.012 if x < 0 else 0), TRUN.y, TRUN.z), X, Y), 'paint', ENAMEL_D, 0.003)
        b.cyl((x - 0.02, TRUN.y, TRUN.z), (x + 0.02, TRUN.y, TRUN.z), 0.036, 'steel', ONE, 16, ch=0.004)
    b.tube([(-0.150, TRUN.y - 0.10, -0.045), (-0.150, 0.50, -0.045), (0.262, 0.50, -0.045), (0.262, TRUN.y - 0.10, -0.045)], 0.017, 'paint', ENAMEL_D, 8, 0.03)
    # elevation sector and its gearbox with the handwheel
    b.lathe((-0.172, TRUN.y, TRUN.z), X, [(0.150, 0), (0.172, 0), (0.172, 0.014), (0.150, 0.014)], 'steel', ONE, 14, a0=math.radians(150), arc=110)
    b.box((-0.205, 0.17, -0.085), (0.085, 0.13, 0.15), 'paint', GREY, 0.012)
    handwheel(b, V((-0.262, 0.13, -0.115)), V((-1, 0, 0)), 0.085, 40)
    b.cyl((-0.205, 0.13, -0.115), (-0.262, 0.13, -0.115), 0.016, 'steel', ONE, 12)
    # the traverse gearbox on the ring, left of the gunner
    b.box((-0.470, 0.27, -0.090), (0.11, 0.13, 0.15), 'paint', GREY, 0.014)
    b.cyl((-0.470, 0.27, -0.165), (-0.470, 0.27, -0.225), 0.024, 'steel', ONE, 14, ch=0.003)
    handwheel(b, V((-0.470, 0.27, -0.235)), V((0, 0, -1)), 0.100, 200)
    b.lathe((-0.470, 0.27, -0.015), NZ, [(0.028, 0), (0.028, 0.03), (0, 0.03)], 'steel', ONE, 14)
    # the sight 1PZ-2: periscope tube, body, eyepiece with the brow pad, knobs, the table of ranges
    b.box((sx, 0.375, 0.170), (0.110, 0.10, 0.25), 'paint', GREY, 0.012)
    b.box((sx, 0.265, 0.000), (0.140, 0.21, 0.165), 'paint', GREY, 0.012)
    b.box((sx, 0.150, 0.022), (0.105, 0.03, 0.100), 'paint', ENAMEL_L, 0.008)
    e = V((sx, 0.138, 0.030))
    d = V((0, -1, 0.35)).normalized()
    b.lathe(e, d, [(0.040, 0), (0.040, 0.016), (0.030, 0.022), (0.030, 0.040), (0.036, 0.046), (0.038, 0.070), (0.031, 0.074), (0.026, 0.060)], 'black', (2, 2, 2), 24)
    b.lathe(e + d * 0.060, d, [(0.0265, 0), (0, 0.004)], 'view', (0.45, 0.5, 0.65), 20, rect=True)
    b.box((sx, 0.112, 0.084), (0.130, 0.032, 0.026), 'leather', (0.5, 0.5, 0.5), 0.011)
    b.quad([(sx - 0.050, 0.2025, 0.160), (sx + 0.056, 0.2025, 0.160), (sx + 0.056, 0.2025, 0.239), (sx - 0.050, 0.2025, 0.239)], 'range')
    b.bolts([(sx + 0.003 + i * 0.076, 0.204, 0.195 + j * 0.052) for i in (-1, 1) for j in (-1, 1)], -Y, 0.006, 0.005, 'steel', ONE)
    knob(b, V((sx + 0.071, 0.24, 0.045)), X, 0.017, 0.026)
    knob(b, V((sx - 0.071, 0.24, 0.045)), -X, 0.017, 0.026)
    knob(b, V((sx - 0.071, 0.24, -0.02)), -X, 0.012, 0.018)
    b.box((sx + 0.003, 0.270, 0.195), (0.180, 0.132, 0.130), 'paint', ENAMEL_L, 0.008)                                  # the inner side of its housing
    # view blocks of the turret
    view_block(b, (-0.445, 0.115, 0.165), (0.95, -0.25, -0.1), 0.11)
    b.box((-0.25, 0.0, CONE_H - 0.045), (0.17, 0.13, 0.055), 'paint', ENAMEL_L, 0.008)
    b.box((-0.25, -0.02, CONE_H - 0.085), (0.13, 0.05, 0.030), 'paint', OCHRE, 0.005)
    b.tube([(-0.17, -0.02, CONE_H - 0.06), (-0.13, -0.05, CONE_H - 0.075), (-0.10, -0.09, CONE_H - 0.08)], 0.007, 'steel', ONE, 8, 0.02)
    b.ball((-0.095, -0.095, CONE_H - 0.08), 0.012, 'black', ONE, 10, 6)
    # the switch boxes, the lamp, the cables
    ebox(b, (-0.445, -0.150, 0.075), (0.150, 0.110, 0.060), (0.92, 0.30, 0.2), None, GREY, [(-0.045, 0.022, 0.011), (0.0, 0.022, 0.011)], toggles=3)
    dome_lamp(b, (0.02, -0.26, CONE_H - 0.020))
    cable(b, [(-0.44, -0.10, 0.02), (-0.47, 0.02, -0.02), (-0.44, 0.16, -0.03), (-0.30, 0.25, -0.07)], 0.007)
    cable(b, [(-0.43, -0.18, 0.12), (-0.33, -0.24, 0.27), (-0.12, -0.27, CONE_H - 0.03), (0.0, -0.265, CONE_H - 0.028)], 0.006)
    cable(b, [(0.27, 0.34, -0.03), (0.42, 0.22, -0.02), (0.50, -0.05, -0.02), (0.42, -0.32, -0.02), (0.18, -0.50, -0.02)], 0.009)
    # the seat on its bar, the back, the foot rest: the basket of this turret
    s = -0.25
    b.box((s, -0.605, -0.035), (0.11, 0.05, 0.075), 'paint', ENAMEL_D, 0.006)
    b.tube([(s, -0.590, -0.05), (s, -0.560, -0.25), (s, -0.425, -0.62), (s, -0.36, -0.690), (s, 0.02, -0.690)], 0.019, 'paint', ENAMEL_D, 8, 0.08, 3)
    b.box((s, -0.135, -0.662), (0.35, 0.34, 0.050), 'leather', ONE, 0.018)
    b.box((s, -0.135, -0.632), (0.27, 0.26, 0.016), 'leather', ONE, 0.007)
    M = at(s, -0.415, -0.38) @ rot('X', 14)
    b.box((0, 0, 0), (0.32, 0.050, 0.150), 'leather', ONE, 0.020, M)
    b.box((0, -0.035, 0), (0.10, 0.030, 0.060), 'paint', ENAMEL_D, 0.005, M)
    for x in (s - 0.17, s + 0.17):
        b.tube([(x, 0.555, -0.045), (x, 0.545, -0.30), (x, 0.42, -0.95), (x, 0.30, -1.035)], 0.013, 'paint', ENAMEL_D, 8, 0.08)
    b.box((s, 0.335, -1.030), (0.40, 0.16, 0.014), 'floor', ONE, 0.003)
    b.tube([(s - 0.17, 0.50, -0.55), (s + 0.17, 0.50, -0.55)], 0.011, 'paint', ENAMEL_D, 8, 0)
    # spare KPVT boxes on the ring behind the guns
    ammo_box(b, (0.36, -0.40, -0.165), (0.26, 0.135, 0.190), 38)
    b.tube([(0.50, -0.34, -0.03), (0.51, -0.35, -0.27), (0.31, -0.51, -0.27), (0.30, -0.50, -0.03)], 0.009, 'paint', ENAMEL_D, 8, 0.03)
    b.inside = False


def handwheel(b, c, n, r, a):
    """Cast handwheel with 3 spokes and the black grip; n = the side of the grip."""
    M = frame(c, n)
    b.torus((0, 0, 0), (0, 0, 1), r, 0.0095, 'steel', (1.25, 1.25, 1.25), 20, 5, M)
    b.cyl(M @ V((0, 0, -0.02)), M @ V((0, 0, 0.012)), 0.020, 'steel', ONE, 14, ch=0.003)
    for i in range(3):
        b.box((r / 2, 0, 0), (r - 0.012, 0.018, 0.008), 'steel', (1.2, 1.2, 1.2), 0.002, M @ rot('Z', a + i * 120))
    p = M @ rot('Z', a) @ V((r, 0, 0))
    n = V(n).normalized()
    b.lathe(p, n, [(0.008, 0), (0.008, 0.012), (0.014, 0.016), (0.017, 0.045), (0.015, 0.082), (0.008, 0.090), (0, 0.090)], 'black', (2, 2, 2), 14)


def cartridge(b, o, d, k=1.0):
    """14.5 x 114 round (k = 1) from its base o along d."""
    b.lathe(o, d, [(0, 0), (0.0134 * k, 0), (0.0134 * k, 0.006 * k), (0.0124 * k, 0.088 * k), (0.0082 * k, 0.098 * k), (0.0082 * k, 0.114 * k)], 'brass', ONE, 6)
    b.lathe(o, d, [(0.0076 * k, 0.112 * k), (0.0062 * k, 0.136 * k), (0, 0.155 * k)], 'rust', (1.2, 0.7, 0.45), 6)


def guns(b):
    b.M = Matrix.Translation(RING + TRUN)
    X, Y = V((1, 0, 0)), V((0, 1, 0))
    x0, x1 = SLOT[0] + 0.006, SLOT[1] - 0.006
    # the drum of the mantlet and the cone around the barrel
    b.lathe((x0, 0, 0), X, [(0, 0), (DRUM_R - 0.004, 0), (DRUM_R, 0.004), (DRUM_R, x1 - x0 - 0.004), (DRUM_R - 0.004, x1 - x0), (0, x1 - x0)], 'paint', GREEN, 40)
    b.lathe((0, 0, 0), Y, [(0.066, DRUM_R - 0.02), (0.070, DRUM_R + 0.012), (0.062, DRUM_R + 0.020), (0.050, DRUM_R + 0.024), (0.036, 0.77), (0.036, 0.800), (0.022, 0.802)], 'paint', GREEN, 24)
    for a in range(6):
        b.bolts([(0.060 * math.cos(a * math.pi / 3), DRUM_R + 0.017, 0.060 * math.sin(a * math.pi / 3))], Y, 0.007, 0.006)
    b.box((0, 0.79, 0.034), (0.030, 0.035, 0.030), 'paint', GREEN, 0.004)
    for x in (-0.043, 0.043):
        b.box((x, 0.79, 0), (0.024, 0.035, 0.022), 'paint', GREEN, 0.004)
        b.cyl((x, 0.765, 0), (x, 0.815, 0), 0.006, 'steel', ONE, 8)
    # the KPVT barrel: jacket with slots, booster, flash hider
    b.lathe((0, 0, 0), Y, [(0.0245, 0.79), (0.0245, 1.165), (0.0195, 1.170), (0.0195, 1.205), (0.0290, 1.210), (0.0290, 1.255), (0.0215, 1.262), (0.0200, 1.285), (0.0205, 1.300), (0.0300, MUZZLE_K),
                         (0.0270, MUZZLE_K), (0.0100, 1.340), (0.0085, 1.300), (0, 1.300)], 'gunmetal', ONE, 20)
    for j in range(6):
        for i in range(4):
            a = math.pi / 2 * i + (math.pi / 4 if j % 2 else 0)
            n = V((math.cos(a), 0, math.sin(a)))
            b.quad([(-0.02, -0.0055, 0), (0.02, -0.0055, 0), (0.02, 0.0055, 0), (-0.02, 0.0055, 0)], 'black', M=frame(n * 0.0262 + Y * (0.835 + j * 0.056), n, Y))
    # the PKT: port, barrel, hider
    b.lathe((PKT_X, 0, 0), Y, [(0.030, DRUM_R - 0.02), (0.032, DRUM_R + 0.008), (0.024, DRUM_R + 0.012), (0.018, DRUM_R + 0.012), (0.018, DRUM_R - 0.02)], 'paint', GREEN, 18)
    b.lathe((PKT_X, 0, 0), Y, [(0.0125, 0.10), (0.0118, 0.44), (0.0095, 0.445), (0.0095, 0.485), (0.0135, 0.490), (0.0135, 0.515), (0.0110, 0.520), (0.0155, MUZZLE_P), (0.0135, MUZZLE_P), (0.0050, 0.56), (0, 0.56)],
            'gunmetal', ONE, 16)
    # the chute of the empty cases below the KPVT
    b.box((0.062, DRUM_R - 0.022, -0.078), (0.070, 0.05, 0.045), 'paint', GREEN, 0.006)
    b.box((0.062, DRUM_R + 0.004, -0.078), (0.052, 0.003, 0.028), 'black', ONE, 0)
    # ---- inside: the cradle, the KPVT with its cover, charging gear, the PKT
    b.inside = True
    for x in (-0.074, 0.074):
        b.box((x, -0.300, -0.055), (0.014, 0.46, 0.036), 'paint', ENAMEL_D, 0.004)
    b.box((0, -0.500, -0.055), (0.158, 0.020, 0.040), 'paint', ENAMEL_D, 0.004)
    b.box((0, -0.336, -0.008), (0.112, 0.50, 0.082), 'gunmetal', (1.5, 1.5, 1.5), 0.008)                                          # receiver
    b.box((0, -0.275, 0.045), (0.100, 0.330, 0.034), 'gunmetal', (1.2, 1.2, 1.2), 0.010)                              # feed cover
    b.box((0, -0.470, 0.040), (0.070, 0.06, 0.022), 'gunmetal', ONE, 0.006)
    for y in (-0.16, -0.24, -0.32, -0.40):
        b.box((0, y, 0.063), (0.080, 0.012, 0.006), 'gunmetal', (0.8, 0.8, 0.8), 0.002)
    b.cyl((0, -0.588, -0.008), (0, -0.640, -0.008), 0.034, 'gunmetal', ONE, 18, ch=0.006)                               # buffer
    b.box((0, -0.584, -0.008), (0.096, 0.014, 0.092), 'gunmetal', ONE, 0.004)
    for x in (-0.034, 0.034):
        for z in (-0.036, 0.020):
            b.cyl((x, -0.59, z), (x, -0.600, z), 0.006, 'steel', ONE, 8)
    b.cyl((0, -0.08, -0.004), (0, -0.14, -0.004), 0.040, 'gunmetal', ONE, 18)
    b.box((0.064, -0.36, -0.010), (0.014, 0.26, 0.014), 'steel', ONE, 0.003)                                           # charging rail, spring, cable, roller
    b.cyl((0.064, -0.25, -0.010), (0.125, -0.25, -0.010), 0.008, 'steel', ONE, 10)
    b.cyl((0.110, -0.25, -0.010), (0.135, -0.25, -0.010), 0.014, 'black', (2, 2, 2), 12, ch=0.004)
    b.tube([(-0.092, 0.06, -0.085), (-0.092, -0.30, -0.085)], 0.0135, 'gunmetal', (1.5, 1.5, 1.5), 7, 0, wave=0.14)
    b.cyl((-0.092, -0.30, -0.085), (-0.092, -0.42, -0.085), 0.005, 'gunmetal', ONE, 8)
    b.lathe((-0.100, -0.43, -0.085), X, [(0, -0.002), (0.012, -0.002), (0.014, 0.001), (0.030, 0), (0.022, 0.006), (0.030, 0.012), (0.014, 0.011), (0, 0.013)], 'steel', ONE, 16)
    b.box((-0.0665, -0.20, 0.010), (0.022, 0.09, 0.05), 'paint', BLACKP, 0.005)                                       # electric trigger
    cable(b, [(-0.078, -0.20, 0.0), (-0.12, -0.24, -0.03), (-0.13, -0.10, -0.11), (-0.11, 0.05, -0.13)], 0.006)
    # the PKT
    p = PKT_X
    b.box((p, -0.235, -0.006), (0.042, 0.30, 0.070), 'gunmetal', (1.5, 1.5, 1.5), 0.006)
    b.box((p, -0.215, 0.038), (0.050, 0.215, 0.024), 'gunmetal', (0.8, 0.8, 0.8), 0.007)
    b.box((p, -0.395, -0.004), (0.036, 0.030, 0.060), 'gunmetal', ONE, 0.005)
    b.box((p, -0.420, 0.010), (0.052, 0.022, 0.024), 'paint', BLACKP, 0.005)
    b.cyl((p, -0.09, 0.0), (p, -0.14, 0.0), 0.020, 'gunmetal', ONE, 14)
    b.cyl((p, -0.10, -0.030), (p, -0.16, -0.030), 0.011, 'gunmetal', ONE, 12)
    b.box((p + 0.032, -0.31, -0.018), (0.022, 0.05, 0.010), 'steel', ONE, 0.003)
    for s in (-1, 1):
        b.box((p + s * 0.031, -0.20, -0.058), (0.012, 0.26, 0.030), 'paint', ENAMEL_D, 0.003)
    # the box of the PKT with its belt
    ammo_box(b, (0.262, -0.245, -0.095), (0.215, 0.085, 0.145), 90)
    q = [V((0.262, -0.245, -0.022)), V((0.258, -0.245, 0.030)), V((0.232, -0.245, 0.052)), V((0.200, -0.245, 0.046)), V((0.178, -0.245, 0.034))]
    belt(b, q, 0.46, 0.0155)
    # the box of the KPVT under the PKT, its belt over the guide to the feed on the right side
    ammo_box(b, (0.150, -0.350, -0.215), (0.30, 0.150, 0.190), 90)
    b.box((0.150, -0.350, -0.325), (0.170, 0.32, 0.020), 'paint', ENAMEL_D, 0.004)
    b.tube([(0.080, -0.48, -0.32), (0.080, -0.48, -0.09), (0.074, -0.44, -0.06)], 0.008, 'paint', ENAMEL_D, 8, 0.03)
    b.tube([(0.080, -0.20, -0.32), (0.080, -0.20, -0.09), (0.074, -0.18, -0.06)], 0.008, 'paint', ENAMEL_D, 8, 0.03)
    q = [V((0.112, -0.30, -0.112)), V((0.110, -0.30, -0.050)), V((0.106, -0.30, 0.010)), V((0.092, -0.30, 0.046)), V((0.062, -0.30, 0.052))]
    belt(b, q, 1.0, 0.0310)
    b.inside = False


def belt(b, pts, k, pitch):
    """A run of linked rounds along a polyline; the rounds point forward."""
    P = fillet(pts, 0.03, 3)
    L = [0.0]
    for a, c in zip(P, P[1:]):
        L.append(L[-1] + (c - a).length)
    t = pitch / 2
    while t < L[-1]:
        i = max(j for j in range(len(P) - 1) if L[j] <= t)
        p = P[i].lerp(P[i + 1], (t - L[i]) / (L[i + 1] - L[i]))
        d = (P[i + 1] - P[i]).normalized()
        cartridge(b, p - V((0, 0.057 * k, 0)), (0, 1, 0), k)
        b.box((0, 0, 0), (pitch * 0.78, 0.018 * k, 0.030 * k), 'gunmetal', ONE, 0, frame(p, d.cross(V((0, 1, 0))), d))
        t += pitch


# ------------------------------------------------------------------------------------------------ the wheels KI-80A

def wheel(b):
    """Right wheel, its centre in the origin, the outer side at +X."""
    X = V((1, 0, 0))
    seg = 36
    prof = [(0.245, -0.128), (0.330, -0.160), (0.440, -0.1675), (0.515, -0.150), (0.546, -0.105), (0.549, 0.0), (0.546, 0.105), (0.515, 0.150), (0.440, 0.1675), (0.330, 0.160), (0.245, 0.128)]
    r2v = lambda r: (r - 0.245) / (0.549 - 0.245)
    T = frame((0, 0, 0), X)
    vs = [(r * math.cos(2 * math.pi * j / seg), r * math.sin(2 * math.pi * j / seg), t) for r, t in prof for j in range(seg)]
    for lo, hi, mat in ((0, 3, 'side'), (3, 7, 'rubber'), (7, 10, 'side')):
        fs, uv = [], []
        for i in range(lo, hi):
            for j in range(seg):
                k = (j + 1) % seg
                fs.append((i * seg + j, i * seg + k, (i + 1) * seg + k, (i + 1) * seg + j))
                if mat == 'side':
                    u0, u1 = j / seg, (j + 1) / seg
                    if lo == 0:
                        u0, u1 = 1 - u0, 1 - u1
                    uv.append([(u0, r2v(prof[i][0])), (u1, r2v(prof[i][0])), (u1, r2v(prof[i + 1][0])), (u0, r2v(prof[i + 1][0]))])
                else:
                    s = 0.055
                    uv.append([(j % 8 * s, prof[i][1]), ((j % 8 + 1) * s, prof[i][1]), ((j % 8 + 1) * s, prof[i + 1][1]), (j % 8 * s, prof[i + 1][1])])
        b.emit(vs, fs, mat, ONE, uv, T)
    # the lugs: 2 x 20 slanted blocks that run over the shoulder
    n = 20
    for s in (-1, 1):
        for i in range(n):
            a0 = 2 * math.pi * (i + (0.5 if s > 0 else 0)) / n
            rows = [(0.012, 0.545, 0.5655, 0.075, 0.030), (0.110, 0.540, 0.5650, 0.0, 0.033), (0.166, 0.470, 0.492, -0.035, 0.036)]
            q = []
            for t, lo, hi, da, w in rows:
                for r, ww in ((lo, w * 1.15), (hi, w * 0.85)):
                    for k in (-1, 1):
                        a = a0 + da + k * ww / 0.55
                        q.append((r * math.cos(a), r * math.sin(a), s * (t + (0.012 if hi < 0.5 and r == hi else 0))))
            f = [(0, 1, 3, 2), (2, 3, 7, 6), (6, 7, 11, 10), (0, 2, 6, 4), (4, 6, 10, 8), (1, 5, 7, 3), (5, 9, 11, 7), (8, 10, 11, 9)]
            if s < 0:
                f = [g[::-1] for g in f]
            b.emit(q, f, 'rubber', ONE, M=T)
    # the rim, the cover with its ribs
    b.lathe((0, 0, 0), X, [(0.250, 0.120), (0.247, 0.142), (0.233, 0.142), (0.226, 0.100), (0.206, 0.097), (0.201, 0.128), (0.140, 0.150), (0.055, 0.156), (0, 0.156)], 'paint', GREEN, 24)
    b.lathe((0, 0, 0), X, [(0, -0.040), (0.150, -0.050), (0.200, -0.070), (0.215, -0.120), (0.250, -0.130)], 'paint', GREEN, 24)
    for i in range(8):
        a = 2 * math.pi * i / 8
        d = V((0, math.cos(a), math.sin(a)))
        b.box((0, 0, 0), (0.115, 0.012, 0.012), 'paint', GREEN, 0, frame(d * 0.127 + X * 0.151, X + d * 0.2, d))


# ------------------------------------------------------------------------------------------------ dirt, occlusion, meshes

SHARP = math.radians(61)


def vnormals(b):
    N = np.zeros((len(b.v), 3))
    P = np.array([tuple(v) for v in b.v])
    for f in b.f:
        a = np.zeros(3)
        for i in range(1, len(f) - 1):
            a += np.cross(P[f[i]] - P[f[0]], P[f[i + 1]] - P[f[0]])
        for i in f:
            N[i] += a
    return P, N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def mixt(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def sst(a, b, x):
    t = min(1, max(0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def weather(b, P, N, local=False):
    """Vertex colours: dust, mud, rust streaks outside; grime inside. Uses the position in the vehicle frame."""
    mi = [0] * len(b.v)
    for f, m in zip(b.f, b.m):
        for i in f:
            mi[i] = m
    out = []
    for p, n, c, m in zip(P, N, b.c, mi):
        q = V(p)
        a = noise.fractal(q * 1.3 + V((7, 3, 1)), 1.0, 2.0, 4)
        g = noise.fractal(q * 6.0, 1.0, 2.0, 3)
        if m in (PAINT, PARTS):
            if c is EDGE:                        # chipped to the primer and the steel here and there
                c = mixt(EDGE, lin('#4b3a2c'), sst(0.05, 0.45, noise.fractal(q * 3.1, 1.0, 2.0, 3)))
                c = mixt(c, GREEN, sst(0.0, 0.4, a))
            green = c is GREEN
            if green:
                c = mixt(GREEN, GREEN2, sst(-0.5, 0.6, a))
            if local:                            # the wheel: dirt grows to the tread
                r = math.hypot(p[1], p[2])
                d = 0.30 + 0.35 * sst(0.2, 0.5, r) + 0.5 * g
                c = mixt(c, MUD if m == PAINT else (0.75, 0.62, 0.45), min(0.8, max(0.08, d)) * (0.9 if m == PAINT else 0.5))
            else:
                up = max(0.0, n[2])
                d = 0.10 + 0.24 * up + 0.38 * a + 0.22 * g + 0.10 * sst(1.7, 1.0, p[2])
                rear = 0.18 * sst(-2.0, -3.4, p[1])
                c = mixt(c, DUST, min(0.46, max(0.03, d * 0.75 + rear)) * (1 if green else 0.35))
                mud = sst(1.22, 0.55, p[2] + 0.35 * g + 0.15 * a)
                c = mixt(c, MUD, 0.85 * mud)
                if m == PAINT:
                    for s, L, w, col in STREAKS:
                        e = q - s
                        if e.z < 0.02 and e.length < L * 1.05 and abs(e.y if abs(n[0]) > abs(n[1]) * 0.8 else e.x) < w * 0.35:
                            c = mixt(c, col, 0.9 * (1 - 0.8 * e.length / (L * 1.05)))
                            break
        elif m in (ENAMEL, GEAR):
            low = sst(1.05, 0.62, p[2] if not local else 1.2)
            d = 0.10 + 0.30 * a + 0.16 * g + 0.55 * low
            c = mixt(c, tuple(x * 0.52 for x in (c[0], c[1] * 0.92, c[2] * 0.78)), min(0.9, max(0, d)))
        out.append(c)
    return np.array(out)


def rays(n=32):
    """Cosine-weighted directions around +Z."""
    r = []
    for i in range(n):
        u, a = (i + 0.5) / n, i * 2.399963
        r.append((math.sqrt(u) * math.cos(a), math.sqrt(u) * math.sin(a), math.sqrt(1 - u)))
    return [V(d) for d in r]


RAYS = rays()


def occlusion(P, N, bvh, reach, power):
    ao = np.ones(len(P))
    for i, (p, n) in enumerate(zip(P, N)):
        n = V(n)
        if n.length < 0.5:
            continue
        t = n.orthogonal().normalized()
        s = n.cross(t)
        o = V(p) + n * 0.004
        h = 0.0
        for d in RAYS:
            hit = bvh.ray_cast(o, t * d.x + s * d.y + n * d.z, reach)[3]
            if hit is not None:
                h += 1 - (hit / reach) ** 0.7
        ao[i] = max(0.0, 1 - h / len(RAYS))
    return np.clip(ao, 0, 1) ** power


def bvh_of(bs, ground=False):
    vs, fs = [], []
    for b in bs:
        k = len(vs)
        vs += b.v
        fs += [[k + i for i in f] for f in b.f]
    if ground:
        k = len(vs)
        vs += [V((-9, -9, 0)), V((9, -9, 0)), V((9, 9, 0)), V((-9, 9, 0))]
        fs.append([k, k + 1, k + 2, k + 3])
    return BVHTree.FromPolygons(vs, fs)


def to_object(b, mats, cols, basis=None):
    """Mesh object with the origin and the axes of the node."""
    M = Matrix.Translation(b.origin)
    if basis is not None:
        M = M @ basis.to_4x4()
    I = M.inverted()
    me = bpy.data.meshes.new(b.name)
    me.from_pydata([I @ v for v in b.v], [], b.f)
    used = sorted(set(b.m))
    for m in used:
        me.materials.append(mats[m])
    me.polygons.foreach_set('material_index', [used.index(m) for m in b.m])
    uv = me.uv_layers.new(name='UVMap')
    uv.data.foreach_set('uv', [c for l in b.uv for p in l for c in p])
    ca = me.color_attributes.new('Color', 'FLOAT_COLOR', 'POINT')
    ca.data.foreach_set('color', np.concatenate([np.clip(cols, 0, 1), np.ones((len(cols), 1))], 1).astype(np.float32).ravel())
    me.color_attributes.active_color_index = 0
    me.color_attributes.render_color_index = 0
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.validate()
    me.set_sharp_from_angle(angle=SHARP)
    ob = bpy.data.objects.new(b.name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.matrix_world = M
    w = ob.modifiers.new('wn', 'WEIGHTED_NORMAL')
    w.keep_sharp, w.mode, w.weight = True, 'FACE_AREA', 60
    t = ob.modifiers.new('tri', 'TRIANGULATE')
    t.keep_custom_normals = True
    return ob


def make_materials(tex):
    mats = []
    imgs = {}

    def img(path, non):
        if path not in imgs:
            imgs[path] = bpy.data.images.load(path)
            imgs[path].colorspace_settings.name = 'Non-Color' if non else 'sRGB'
        return imgs[path]

    def new(name, key=None, rough=0.5, metal=0.0, emi=None, nstr=1.0):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        bs = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        bs.inputs['Roughness'].default_value, bs.inputs['Metallic'].default_value = rough, metal

        def tn(path, non):
            n = nt.nodes.new('ShaderNodeTexImage')
            n.image = img(path, non)
            return n
        if key:
            t = tex[key]
            c = tn(t['col'], False)
            mx = nt.nodes.new('ShaderNodeMix')
            mx.data_type, mx.blend_type = 'RGBA', 'MULTIPLY'
            mx.inputs[0].default_value = 1.0
            va = nt.nodes.new('ShaderNodeVertexColor')
            va.layer_name = 'Color'
            nt.links.new(c.outputs[0], mx.inputs[6])
            nt.links.new(va.outputs[0], mx.inputs[7])
            nt.links.new(mx.outputs[2], bs.inputs['Base Color'])
            if 'orm' in t:
                o = tn(t['orm'], True)
                sp = nt.nodes.new('ShaderNodeSeparateColor')
                nt.links.new(o.outputs[0], sp.inputs[0])
                nt.links.new(sp.outputs[1], bs.inputs['Roughness'])
                nt.links.new(sp.outputs[2], bs.inputs['Metallic'])
                nm = nt.nodes.new('ShaderNodeNormalMap')
                nm.inputs['Strength'].default_value = nstr
                nt.links.new(tn(t['nrm'], True).outputs[0], nm.inputs['Color'])
                nt.links.new(nm.outputs[0], bs.inputs['Normal'])
            if emi:
                e = tn(t['emi'], False)
                nt.links.new(e.outputs[0], bs.inputs['Emission Color'])
                bs.inputs['Emission Strength'].default_value = emi
        m.use_backface_culling = True
        mats.append(m)
        return m, bs
    new('k16_btr_paint', 'paint')
    new('k16_btr_parts', 'parts')
    new('k16_btr_enamel', 'enamel')
    new('k16_btr_gear', 'parts')
    new('k16_btr_dash', 'dash', 0.48, emi=1.0)
    m, bs = new('k16_btr_glass', None, 0.06)
    bs.inputs['Base Color'].default_value = (*lin('#7f9488'), 1)
    bs.inputs['Alpha'].default_value = 0.20
    m.surface_render_method = 'BLENDED'
    m.use_backface_culling = False
    new('k16_btr_lamp_front', 'dash', 0.12)
    new('k16_btr_lamp_rear', 'dash', 0.22)
    return mats


# ------------------------------------------------------------------------------------------------ the build

NODES = {}                                       # name -> (object)


def empty(name, p, parent=None, look=(0, 1, 0)):
    o = bpy.data.objects.new(name, None)
    o.empty_display_size = 0.1
    bpy.context.scene.collection.objects.link(o)
    a = math.atan2(-look[0], look[1])
    o.matrix_world = Matrix.Translation(V(p)) @ Matrix.Rotation(a, 4, 'Z')
    if parent:
        adopt(o, parent)
    NODES[name] = o
    return o


def adopt(o, parent):
    bpy.context.view_layer.update()
    mw = o.matrix_world.copy()
    o.parent = parent
    o.matrix_parent_inverse = Matrix()
    bpy.context.view_layer.update()
    o.matrix_basis = parent.matrix_world.inverted() @ mw


def convex(pts):
    """The corners of the convex hull."""
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in pts]
    r = bmesh.ops.convex_hull(bm, input=vs)
    drop = set(r['geom_interior']) | set(r['geom_unused'])
    out = [three(v.co) for v in bm.verts if v not in drop]
    bm.free()
    return out


def build():
    t0 = time.time()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in (bpy.data.meshes, bpy.data.materials):
        for x in list(c):
            c.remove(x)
    tex = make_textures()
    log(f'textures {time.time() - t0:.1f}s')
    mats = make_materials(tex)
    POCKETS.extend(port_outlines())
    for y, z, L in ((1.60, 1.735, 0.30), (1.31, 1.735, 0.22), (1.92, 1.54, 0.16), (0.30, 1.56, 0.22), (-1.775, 1.56, 0.2), (-1.23, 1.62, 0.26), (-0.27, 1.775, 0.2), (-2.6, 1.70, 0.34), (-3.05, 1.72, 0.28),
                    (-2.05, 1.70, 0.30)):
        streak((side_x(z), y, z), L, 0.05, RUST if L > 0.2 else MUD)
    for x, z, L in ((0.86, 1.66, 0.22), (0.60, 1.63, 0.28), (0.20, 1.30, 0.3)):
        streak((x, MR[1], min(z, 1.49)), L, 0.03)
    names = ['btr_hull', 'btr_cabin', 'btr_glass', 'lamp_front', 'lamp_rear', 'btr_turret', 'btr_guns', 'btr_steer', 'needle_speed', 'needle_rpm',
             'door_L_up', 'door_L_down', 'door_R_up', 'door_R_down', 'hatch_driver', 'hatch_commander']
    D = {n: B(n, n in ('btr_cabin', 'btr_steer', 'needle_speed', 'needle_rpm')) for n in names}
    LENS.update(lampf=D['lamp_front'], lampr=D['lamp_rear'])
    P = {}
    plates(D['btr_hull'], D['btr_cabin'], D)
    outside(D['btr_hull'])
    build_doors(D, P)
    cabin(D['btr_cabin'])
    turret(D['btr_turret'])
    guns(D['btr_guns'])
    steering(D['btr_steer'])
    needle(D['needle_speed'], 'speed')
    needle(D['needle_rpm'], 'rpm')
    gn = V((0, 0.30, 0.52)).normalized()
    for g in glass_rects():
        vs, fs = tri_plane([p - gn * 0.016 for p in g], step=0)[0]
        D['btr_glass'].emit(vs, fs, 'glass', ONE)
    WR_, WL_ = B('wheel_R'), B('wheel_L')
    wheel(WR_)
    WL_.M = Matrix.Scale(-1, 4, (1, 0, 0))
    wheel(WL_)
    # origins
    D['btr_turret'].origin = RING
    D['btr_guns'].origin = RING + TRUN
    for n, (o, _, _) in P.items():
        D[n].origin = o
    ax2basis = lambda a, up: Matrix((up.cross(a).normalized(), -a, up)).transposed()        # local -Y = a, local Z = up
    sup = (V((0, 0, 1)) - STEER_AX * STEER_AX.z).normalized()
    dn = (DASH_M.to_3x3() @ V((0, 0, 1))).normalized()
    dup = (DASH_M.to_3x3() @ V((0, 1, 0))).normalized()
    basis = {'btr_steer': ax2basis(STEER_AX, sup), 'needle_speed': ax2basis(dn, dup), 'needle_rpm': ax2basis(dn, dup)}
    D['btr_steer'].origin = STEER_O
    for k, n in (('speed', 'needle_speed'), ('rpm', 'needle_rpm')):
        D[n].origin = dpx(DIALS[k][0], DIALS[k][1], 0.0)
    # occlusion and dirt
    wheels = []
    for i, y in enumerate(AXLES):
        for s, src in ((-1, WL_), (1, WR_)):
            w = B(f'w{i}{s}')
            w.v, w.f = [v + V((s * TRACK / 2, y, WHEEL_R)) for v in src.v], src.f
            wheels.append(w)
    solid = [D[n] for n in names if n not in ('btr_glass',)]
    tree = bvh_of(solid + wheels, True)
    obs = {}
    for n in names:
        b = D[n]
        p, nn = vnormals(b)
        c = weather(b, p, nn) if n not in ('btr_glass', 'lamp_front', 'lamp_rear') else np.array(b.c, float)
        if n not in ('btr_glass', 'lamp_front', 'lamp_rear', 'needle_speed', 'needle_rpm'):
            lowest = {'btr_cabin': 0.32, 'btr_steer': 0.4, 'btr_turret': 0.36, 'btr_guns': 0.40}.get(n, 0.15)
            c = c * (lowest + (1 - lowest) * occlusion(p, nn, tree, 0.5, 1.0))[:, None]
        obs[n] = to_object(b, mats, c, basis.get(n))
    wm = {}
    for k, b in (('L', WL_), ('R', WR_)):
        p, nn = vnormals(b)
        c = weather(b, p, nn, True) * (0.25 + 0.75 * occlusion(p, nn, bvh_of([b]), 0.12, 1.0))[:, None]
        wm[k] = to_object(b, mats, c)
    log(f'meshes {time.time() - t0:.1f}s')
    # the node tree
    root = bpy.data.objects.new('btr', None)
    bpy.context.scene.collection.objects.link(root)
    NODES['btr'] = root
    for n in names:
        NODES[n] = obs[n]
        if n != 'btr_guns':
            adopt(obs[n], root)
    adopt(obs['btr_guns'], obs['btr_turret'])
    for i in range(8):
        s = -1 if i % 2 == 0 else 1
        src = wm['L' if s < 0 else 'R']
        o = bpy.data.objects.new(f'btr_wheel_{i}', src.data)
        bpy.context.scene.collection.objects.link(o)
        for m in src.modifiers:
            q = o.modifiers.new(m.name, m.type)
            for k in ('keep_sharp', 'mode', 'weight', 'keep_custom_normals'):
                if hasattr(m, k):
                    setattr(q, k, getattr(m, k))
        o.location = (s * TRACK / 2, AXLES[i // 2], WHEEL_R)
        adopt(o, root)
        NODES[o.name] = o
    for w in wm.values():
        bpy.data.objects.remove(w)
    # empties
    g = RING + TRUN
    pts = {'muzzle_kpvt': g + V((0, MUZZLE_K, 0)), 'muzzle_pkt': g + V((PKT_X, MUZZLE_P, 0)), 'sight': RING + SIGHT, 'eject': g + V((0.062, DRUM_R + 0.02, -0.078))}
    for n, p in pts.items():
        empty(n, p, obs['btr_guns'])
    for i in range(8):
        empty(f'seat_{i}', HIPS[i], root, LOOKS[i])
        empty(f'eye_{i}', EYES[i], root, LOOKS[i])
        (x, y), d = EXITS[i]
        empty(f'exit_{i}', (x, y, 0), root, d)
    meta = make_meta(P, pts)
    log(f'built {time.time() - t0:.1f}s')
    return obs, meta


def opening(ob, o, ax, deg):
    """The sign of the angle that moves the part outwards."""
    c = sum((ob.matrix_world @ v.co for v in ob.data.vertices), V((0, 0, 0))) / len(ob.data.vertices)
    out = V((c.x, 0, 0.0)) if ob.name.startswith('door') else V((0, 0, 1))
    m = lambda a: (Matrix.Rotation(math.radians(a), 3, ax) @ (c - o)).dot(out)
    return deg if m(30) > m(-30) else -deg


def make_meta(P, pts):
    lo, hi = V((1e9,) * 3), V((-1e9,) * 3)
    dg = bpy.context.evaluated_depsgraph_get()
    for o in NODES.values():
        if o.type == 'MESH':
            for v in o.data.vertices:
                p = o.matrix_world @ v.co
                lo, hi = V(map(min, lo, p)), V(map(max, hi, p))
    hinges = {}
    for n, (o, ax, deg) in P.items():
        a = opening(NODES[n], o, ax, deg)
        hinges[n] = {'origin': three(o), 'axis': three(ax), 'open': a, 'openRad': round(math.radians(a), 4)}
    mir = lambda q: [V(p) for p in q] + [V((-p[0], p[1], p[2])) for p in q]
    upper = mir([(0.933, 1.853, ROOF), (0.933, -3.42, ROOF), (1.45, 2.42, 1.33), (1.45, -2.45, 1.33), (1.45, 2.42, 1.2), (1.45, -2.63, 1.17), (1.32, -3.49, 1.362), (0.83, 2.41, 1.2), (0.83, -3.40, 1.2)])
    nose = mir([(0.845, 3.93, 1.40), (1.31, 3.0, 0.63), (1.45, 2.64, 1.16), (0.985, 3.16, B_[2]), (0.83, 2.64, C_[2]), (0.818, 2.31, ROOF), (0.933, 1.853, ROOF), (0.83, 2.62, 0.63), (1.34, 2.415, 1.336)])
    lower = mir([(0.83, 3.0, 0.63), (0.557, 2.62, 0.48), (0.557, -3.14, 0.48), (0.95, -3.37, 0.63), (0.83, 2.6, 1.25), (0.83, -2.9, 1.25), (1.30, -3.48, 1.25)])
    raised = mir([(0.933, 0.60, ROOF), (0.31, 0.16, 1.995), (0.31, -0.85, 1.995), (0.933, -0.85, ROOF), (0.31, -1.21, ROOF)])
    tur = [RING + V((0.76 * math.cos(a), 0.76 * math.sin(a), 0)) for a in (2 * math.pi * i / 12 for i in range(12))] + \
          [RING + V((0.42 * math.cos(a), 0.42 * math.sin(a), 0.37)) for a in (2 * math.pi * i / 12 for i in range(12))]
    hulls = [('upper', upper), ('nose', nose), ('lower', lower), ('raised', raised), ('turret', tur)]
    for n, q in hulls:
        assert len(convex(q)) <= 24, n
    lens = lambda n: [three(c) for c in islands(NODES[n])]
    dial = lambda k, u, mx: {'node': 'needle_' + k, 'origin': three(dpx(DIALS[k][0], DIALS[k][1])), 'axis': three(DASH_M.to_3x3() @ V((0, 0, 1))), 'unit': u, 'max': mx,
                             'sweep': -math.radians(2 * SWEEP)}
    p = lambda o: three(o)
    m = {
        'frame': 'metres, x right, y up, -z forward; origin on the ground midway between the first and the last axle',
        'size': [round(hi.x - lo.x, 3), round(hi.z - lo.z, 3), round(hi.y - lo.y, 3)],
        'bbox': {'min': [round(lo.x, 3), round(lo.z, 3), round(-hi.y, 3)], 'max': [round(hi.x, 3), round(hi.z, 3), round(-lo.y, 3)]},
        'body': [2.90, 2.37, 7.64], 'clearance': 0.475, 'mass': 13600,
        'wheel': {'radius': WHEEL_R, 'width': WHEEL_W, 'track': TRACK, 'axles': [-y for y in AXLES], 'steer': [0, 1, 2, 3], 'maxSteerDeg': [30, 24],
                  'positions': [three((s * TRACK / 2, y, WHEEL_R)) for y in AXLES for s in (-1, 1)]},
        'turret': {'origin': p(RING), 'axis': [0, 1, 0], 'ringRadius': RING_R},
        'guns': {'origin': p(RING + TRUN), 'originInTurret': p(TRUN), 'axis': [1, 0, 0], 'elevationDeg': [-4, 60], 'elevation': [round(math.radians(-4), 4), round(math.radians(60), 4)],
                 'muzzle_kpvt': p(pts['muzzle_kpvt']), 'muzzle_pkt': p(pts['muzzle_pkt']), 'sight': p(pts['sight']), 'eject': p(pts['eject']), 'ejectDir': [0.35, -0.15, -0.92]},
        'steer': {'origin': p(STEER_O), 'axis': p(STEER_AX), 'radius': STEER_R, 'turns': 'about the local +Z; positive = to the left'},
        'dials': {'speed': dial('speed', 'km/h', 100), 'rpm': dial('rpm', 'rpm', 4000)},
        'hinges': hinges,
        'seats': [p(v) for v in HIPS], 'eyes': [p(v) for v in EYES], 'looks': [three(v) for v in LOOKS],
        'exits': [three((x, y, 0)) for (x, y), _ in EXITS], 'exitLooks': [three(d) for _, d in EXITS],
        'lamps': {'front': lens('lamp_front'), 'rear': lens('lamp_rear')},
        'points': {'engine': p((0, -2.4, 1.3)), 'exhaust': [p((s * 1.085, -3.42, 1.785)) for s in (-1, 1)], 'exhaustDir': [0, 0, 1], 'fuel': p((0.55, -1.6, 1.1)), 'antenna': p((0.72, -0.98, ROOF)),
                   'smoke': [p(RING + V(((i - 2.5) * 0.112, -0.56, 0.29))) for i in range(6)], 'smokeDir': [0, 0.75, -0.66]},
        'windows': [[p(v) for v in (min(g, key=lambda q: q.x + q.z), max(g, key=lambda q: q.x + q.z))] for g in glass_rects()],
        'hulls': [convex(q) for _, q in hulls], 'hullParts': [n for n, _ in hulls],
    }
    return m


def islands(ob):
    """The centres of the lenses: the loose parts of a mesh, near ones joined."""
    me = ob.data
    par = list(range(len(me.vertices)))

    def root(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for p in me.polygons:
        for i in p.vertices[1:]:
            par[root(i)] = root(p.vertices[0])
    g = {}
    for i, v in enumerate(me.vertices):
        g.setdefault(root(i), []).append(ob.matrix_world @ v.co)
    c = [sum(q, V((0, 0, 0))) / len(q) for q in g.values()]
    out = []                                     # [sum, count]
    for q in c:
        k = next((k for k in out if (k[0] / k[1] - q).length < 0.12), None)
        if k:
            k[0], k[1] = k[0] + q, k[1] + 1
        else:
            out.append([q, 1])
    return [s / n for s, n in out]


def export(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.object.select_all(action='DESELECT')
    for o in NODES.values():
        o.select_set(True)
    op = bpy.ops.export_scene.gltf
    valid = set(op.get_rna_type().properties.keys())
    kw = dict(filepath=path, export_format='GLB', use_selection=True, export_extras=True, export_yup=True, export_apply=True, export_tangents=False, export_animations=False, export_image_format='AUTO',
              export_cameras=False, export_lights=False, export_texcoords=True, export_normals=True, export_materials='EXPORT', export_morph=False, export_skins=False, export_vertex_color='ACTIVE',
              export_all_vertex_colors=False)
    op(**{k: v for k, v in kw.items() if k in valid})
    data = open(path, 'rb').read()
    n = struct.unpack_from('<I', data, 12)[0]
    js = json.loads(data[20:20 + n])
    for mt in js['materials']:                   # the lamps and the dials: the glow is in the file, its strength is 0 (the game raises it)
        if mt['name'] in ('k16_btr_lamp_front', 'k16_btr_lamp_rear'):
            mt['emissiveTexture'] = {'index': mt['pbrMetallicRoughness']['baseColorTexture']['index']}
        elif mt['name'] != 'k16_btr_dash':
            continue
        assert 'emissiveTexture' in mt
        mt['emissiveFactor'] = [1.0, 1.0, 1.0]
        mt.setdefault('extensions', {})['KHR_materials_emissive_strength'] = {'emissiveStrength': 0.0}
        if 'KHR_materials_emissive_strength' not in js.setdefault('extensionsUsed', []):
            js['extensionsUsed'].append('KHR_materials_emissive_strength')
    jb = json.dumps(js, separators=(',', ':')).encode()
    jb += b' ' * (-len(jb) % 4)
    rest = data[20 + n:]
    with open(path, 'wb') as fh:
        fh.write(struct.pack('<4sII', b'glTF', 2, 20 + len(jb) + len(rest)) + struct.pack('<I4s', len(jb), b'JSON') + jb + rest)
    return js


def tri_report():
    dg = bpy.context.evaluated_depsgraph_get()
    t = {}
    for n, o in NODES.items():
        if o.type == 'MESH':
            me = o.evaluated_get(dg).to_mesh()
            t[n] = len(me.polygons)
    ext = sum(v for k, v in t.items() if k in ('btr_hull', 'btr_turret', 'btr_guns', 'lamp_front', 'lamp_rear') or k.startswith(('door', 'hatch')))
    ins = sum(v for k, v in t.items() if k in ('btr_cabin', 'btr_steer', 'needle_speed', 'needle_rpm'))
    log('triangles', t)
    if STATS:
        log('\n'.join(f'{v:6d} {k[0]}:{k[1]}' for k, v in sorted(STATS.items(), key=lambda q: -q[1])[:70]))
    log(f'outside with turret, doors, hatches {ext}, inside {ins}, one wheel {t["btr_wheel_0"]}')


def qa():
    """Checks of the shape: the inside stays within the hull, no broken faces, no overlapping faces in one plane."""
    bm, tag, names = hull_bmesh()
    tree = BVHTree.FromBMesh(bm)
    bad = []
    for v in NODES['btr_cabin'].data.vertices:
        co, n, _, d = tree.find_nearest(v.co)
        if (v.co - co).dot(n) > 0.0005:
            bad.append((round(d, 4), tuple(round(c, 3) for c in v.co)))
    bad.sort(reverse=True)
    log('QA inside pokes out of the hull:', len(bad), bad[:12])
    deep = []
    for v in NODES['btr_hull'].data.vertices:
        if v.co.y > BULK:
            co, n, _, d = tree.find_nearest(v.co)
            if (v.co - co).dot(n) < -ARMOUR - 0.002:
                deep.append((round(d, 3), tuple(round(c, 2) for c in v.co)))
    log('QA outer parts seen inside:', len(deep), sorted(set(deep), reverse=True)[:24])
    bm.free()
    for n in ('btr_hull', 'btr_cabin', 'btr_turret', 'btr_guns', 'door_R_up', 'door_R_down', 'hatch_driver', 'hatch_commander', 'btr_steer', 'btr_wheel_1'):
        me = NODES[n].data
        cells = {}
        P = [v.co for v in me.vertices]
        area = 0
        for p in me.polygons:
            if p.area < 1e-9:
                area += 1
                continue
            k = (round(p.normal.x, 2), round(p.normal.y, 2), round(p.normal.z, 2), round(p.normal.dot(p.center), 3))
            cells.setdefault(k, []).append(p)
        hits = []
        for k, ps in cells.items():
            if len(ps) < 2:
                continue
            nn = ps[0].normal
            x = nn.orthogonal().normalized()
            y = nn.cross(x)
            q = [[(P[i].dot(x), P[i].dot(y)) for i in p.vertices] for p in ps]
            for i in range(len(q)):
                a = np.array(q[i])
                c = inset2(a)
                for j in range(len(q)):
                    if i == j:
                        continue
                    b = np.array(q[j])
                    if (a.min(0) >= b.max(0) - 1e-4).any() or (b.min(0) >= a.max(0) - 1e-4).any():
                        continue
                    if in_poly(c, q[j]).any():
                        hits.append((round(ps[i].area * 1e4, 2), tuple(round(v, 3) for v in NODES[n].matrix_world @ ps[i].center)))
                        break
        hits.sort(reverse=True)
        log(f'QA {n}: zero faces {area}, overlaps in one plane {len(hits)}', hits[:14])


def inset2(a):
    c = a.mean(0)
    return np.concatenate([c[None], c + (a - c) * 0.8])


def views(folder):
    sc = bpy.context.scene
    os.makedirs(folder, exist_ok=True)
    only = set(filter(None, os.environ.get('BTR_VIEWS_ONLY', '').split(',')))
    sc.render.engine = 'CYCLES'
    p = bpy.context.preferences.addons['cycles'].preferences
    try:
        p.compute_device_type = 'OPTIX'
        p.get_devices()
        for d in p.devices:
            d.use = d.type == 'OPTIX'
        sc.cycles.device = 'GPU'
    except TypeError:
        pass
    sc.cycles.samples, sc.cycles.use_denoising = int(os.environ.get('BTR_SPP', '64')), True
    k = float(os.environ.get('BTR_SCALE', '1'))
    sc.render.resolution_x, sc.render.resolution_y = int(1280 * k), int(720 * k)
    sc.view_settings.view_transform = 'AgX'
    w = sc.world or bpy.data.worlds.new('World')
    sc.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND')
    bg.inputs['Color'].default_value, bg.inputs['Strength'].default_value = (0.62, 0.74, 0.92, 1), 0.9
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sun.data.energy, sun.data.angle, sun.data.color = 3.6, 0.02, (1, 0.93, 0.82)
    sun.rotation_euler = (math.radians(48), 0, math.radians(150))
    sc.collection.objects.link(sun)
    gm = bpy.data.materials.new('ground')
    gm.use_nodes = True
    b = next(n for n in gm.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value, b.inputs['Roughness'].default_value = (0.13, 0.12, 0.10, 1), 0.9
    me = bpy.data.meshes.new('ground')
    me.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)])
    me.materials.append(gm)
    sc.collection.objects.link(bpy.data.objects.new('ground', me))
    for x, y, z in ((-0.62, 1.72, 1.74), (0.62, 1.70, 1.74), (0, -0.62, 1.86), (0.02, 0.76, 2.12)):
        l = bpy.data.objects.new('dome', bpy.data.lights.new('dome', 'POINT'))
        l.data.energy, l.data.shadow_soft_size, l.data.color, l.location = 5.0, 0.05, (1, 0.93, 0.80), (x, y, z)
        sc.collection.objects.link(l)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    cam.data.clip_start = 0.01
    sc.collection.objects.link(cam)
    sc.camera = cam
    E = EYES
    V_ = {'front': ((-4.6, 8.2, 2.3), (0, 0.3, 1.05), 38), 'rear': ((5.2, -7.6, 2.8), (0, -0.4, 1.05), 38), 'side': ((11, 0.0, 1.5), (0, 0.0, 1.15), 40), 'top': ((0.01, -0.2, 11), (0, 0.0, 0), 40),
          'close': ((2.6, 4.9, 2.1), (0.4, 2.2, 1.55), 50), 'mid': ((3.6, 0.7, 1.9), (0.9, -0.2, 1.35), 50), 'turret': ((-1.7, 3.6, 2.9), (0, 1.0, 2.0), 45), 'deck': ((-1.9, -5.4, 3.2), (0.0, -1.6, 1.7), 45),
          'nose': ((0, 9.5, 1.5), (0, 0, 1.2), 28),
          'driver': (E[0], V(E[0]) + V((0, 1, -0.22)), 85), 'driver_r': (E[0], V(E[0]) + V((1, 0.75, -0.25)), 85), 'driver_l': (E[0], V(E[0]) + V((-1, 0.8, -0.2)), 85),
          'driver_down': (E[0], V(E[0]) + V((0.05, 1, -0.75)), 75),
          'commander': (E[1], V(E[1]) + V((0.12, 1, -0.2)), 85), 'commander_r': (E[1], V(E[1]) + V((1, 0.6, -0.3)), 85),
          'gunner': (E[2], V(E[2]) + V((0.12, 1, -0.18)), 85), 'gunner_r': (E[2], V(E[2]) + V((1, 0.15, -0.35)), 85), 'gunner_d': (E[2], V(E[2]) + V((0.1, 0.8, -0.9)), 85),
          'troop': (E[3], V(E[3]) + V((1, 0.0, -0.12)), 85), 'troop_f': (E[3], V(E[3]) + V((0.35, 1, -0.10)), 85), 'troop_b': (E[3], V(E[3]) + V((0.45, -1, -0.10)), 85),
          'cab': ((-0.05, 0.9, 1.62), (0, 2.6, 1.35), 90), 'back': ((0.0, 1.75, 1.66), (0, -1.0, 1.25), 90)}
    V_.update(open=((-4.4, 4.6, 3.0), (0, 0.6, 1.2), 45), open_in=((0.3, 1.0, 1.55), (-1.2, -0.05, 1.0), 80), open_gun=((-0.75, 1.65, 1.35), (0.05, 0.7, 1.75), 80))
    for n, (o, t, f) in V_.items():
        if n == 'open':                          # everything opened as the meta says, the turret turned, the guns up
            for h, q in META['hinges'].items():
                a = V((q['axis'][0], -q['axis'][2], q['axis'][1]))
                ob = NODES[h]
                ob.matrix_world = Matrix.Translation(ob.matrix_world.translation) @ Matrix.Rotation(q['openRad'], 4, a)
            NODES['btr_turret'].rotation_euler = (0, 0, math.radians(35))
            NODES['btr_guns'].rotation_euler = (math.radians(55), 0, 0)
            for w in range(4):
                NODES[f'btr_wheel_{w}'].rotation_euler = (0, 0, math.radians(26 if w < 2 else 19))
        if only and n not in only:
            continue
        cam.location = V(o)
        cam.rotation_euler = (V(t) - V(o)).to_track_quat('-Z', 'Y').to_euler()
        cam.data.angle = math.radians(f)
        inn = n not in ('front', 'rear', 'side', 'top', 'close', 'mid', 'turret', 'deck', 'nose', 'open')
        sc.view_settings.exposure = 1.7 if n.startswith('gunner') else 1.2 if inn else 0.0
        sc.render.image_settings.file_format = 'PNG'
        sc.render.filepath = os.path.join(folder, n + '.png')
        bpy.ops.render.render(write_still=True)
        log('view', n)


META = {}


def main():
    obs, meta = build()
    META.update(meta)
    export(os.path.join(RAW, 'btr.glb'))
    with open(os.path.join(PUB, 'btr_meta.json'), 'w', encoding='utf-8') as fh:
        json.dump(meta, fh, separators=(',', ':'), ensure_ascii=False)
        fh.write('\n')
    tri_report()
    log('size', meta['size'], 'bbox', meta['bbox'])
    if os.environ.get('BTR_QA') == '1':
        qa()
    if os.environ.get('BTR_BLEND'):
        bpy.ops.wm.save_as_mainfile(filepath=os.environ['BTR_BLEND'])
    if os.environ.get('BTR_VIEWS'):
        views(os.environ['BTR_VIEWS'])


if __name__ == '__main__':
    main()
