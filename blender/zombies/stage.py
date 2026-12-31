"""The state of one zombie while it is built: the meshes, the masks, and the tools that wound the body and tear the
clothes. The order: shape the coarse meshes, `refine`, wound the fine meshes, then `lods` and bake.py."""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import build_chars as C
from . import noise as N, quat as Q
from .human import base_weights, create, get_co, get_weights, gown_faces, log, rig_skeleton, set_co, set_weights, warp

WOUND, BLOOD, ALPHA, DARK = 0, 1, 2, 3      # the columns of the masks
X, Y, Z = np.eye(3)


class Stage:
    def __init__(self, look, cfg):
        self.look, self.cfg = look, cfg
        self.rig = rig_skeleton(look['rig'], cfg)
        C.clear_scene()
        skel, self.parts, self.files, helper = create(cfg, look)
        self.bones = skel.bones
        self.kind = {k: k if k in ('eyes', 'teeth', 'tongue') else 'skin' if k == 'body' else
                     'shoes' if k.startswith('shoes') else 'cloth' for k in self.parts}
        mid, m1 = skel.reshape(cfg.get('bones', {}))
        m2 = mid.onto(self.rig)
        self.maps = m1, m2
        raw = get_co(self.parts['body']), get_weights(self.parts['body'], self.bones)
        self.raw_hip, self.raw_arm = skel.head['thigh_l'][2], abs(skel.head['upperarm_l'][0]) * 1.12
        low = []
        for k, ob in self.parts.items():
            W = get_weights(ob, self.bones)
            set_co(ob, warp(warp(get_co(ob), W, self.bones, m1), W, self.bones, m2))
            if k == 'body' or self.kind[k] == 'shoes':
                low.append(get_co(ob)[:, 2].min())
        h, low = self.rig.head['foot_l'][2] * 0.95, min(low)
        for ob in self.parts.values():
            co = get_co(ob)
            under = co[:, 2] < h
            co[under, 2] = h * (co[under, 2] - low) / (h - low)
            set_co(ob, co)
        self.marks = []         # wounds: (point, normal, radius, how much it bleeds)
        self.show = {k: k not in ('teeth', 'tongue') for k in self.parts}
        self.H, self.T = self.rig.head, self.rig.tail
        self.fine = False
        self.S = cfg['size']
        if helper is not None:
            self.gown_mesh(helper, m1, m2, *raw)

    # ---- points of the body
    def tree(self, part='body'):
        ob = self.parts[part]
        me = ob.data
        co = get_co(ob)
        return BVHTree.FromPolygons(co.tolist(), [tuple(p.vertices) for p in me.polygons])

    def at(self, bone, t, way, part='body', outside=False, tree=None):
        """The point of the skin beside the bone at t (0 head .. 1 tail) in the direction `way`, and its normal."""
        a, b = self.H[bone], self.end(bone)
        p = a + (b - a) * t
        ax = Q.unit(b - a)
        way = np.array(way, float)
        if abs(ax @ Q.unit(way)) < 0.95:
            way = way - ax * (ax @ way)
        way = Q.unit(way)
        tree = tree or self.tree(part)
        if outside:
            hit = tree.ray_cast(Vector(p + way * 0.6), Vector(-way))
        else:
            hit = tree.ray_cast(Vector(p), Vector(way))
        assert hit[0] is not None, (bone, t, way)
        n = np.array(hit[1])
        return np.array(hit[0]), n if n @ way > 0 else -n

    def end(self, bone):
        s = bone[-2:]
        nxt = {'upperarm': 'lowerarm', 'lowerarm': 'hand', 'thigh': 'calf', 'calf': 'foot', 'foot': 'ball'}.get(bone[:-2])
        if nxt:
            return self.H[nxt + s]
        up = {'pelvis': 'spine_01', 'spine_01': 'spine_02', 'spine_02': 'spine_03', 'spine_03': 'neck_01', 'neck_01': 'head'}
        return self.H[up[bone]] if bone in up else self.T[bone]

    def weight(self, part, *names):
        W = self.W[part] if self.fine else get_weights(self.parts[part], self.bones)
        return sum(W[:, i] for i, b in enumerate(self.bones) if b.startswith(names))

    # ---- coarse meshes
    def shape(self, fn, parts=None):
        """Moves all points by fn(co, part) -> co."""
        for k in parts or self.parts:
            set_co(self.parts[k], fn(get_co(self.parts[k]), k))

    def girth(self, bone, fn, sides='lr'):
        """The distance from the axis of a limb times fn(t, turn), t = 0 .. 1 along the bone. Works on all parts."""
        for s in sides:
            b = f'{bone}_{s}'
            a, e = self.H[b], self.end(b)
            ax, L = Q.unit(e - a), np.linalg.norm(e - a)
            for k, ob in self.parts.items():
                w = self.weight(k, b)
                if not w.any():
                    continue
                co = get_co(ob)
                t = (co - a) @ ax / L
                foot = a + np.outer(t * L, ax)
                r = co - foot
                ang = np.arctan2(r[:, 0] * (1 if s == 'l' else -1), -r[:, 1])
                f = fn(np.clip(t, 0, 1), ang)
                set_co(ob, co + r * ((f - 1) * w)[:, None])

    def jaw(self, deg, side=0.0, drop=0.0):
        """Opens the mouth: turns the lower jaw by `deg`, `side` degrees askew, `drop` metres torn off its joint."""
        body = self.parts['body']
        co = get_co(body)
        w = base_weights('jaw', len(co))
        bite = np.median(get_co(self.parts['teeth'])[:, 2])
        lips = sum(base_weights(g, len(co)) for g in ('oris01', 'oris03.L', 'oris03.R', 'oris05', 'oris07.L', 'oris07.R'))
        w = np.maximum(w, np.clip(lips * 1.5, 0, 1) * N.step(bite + .0015, bite - .0015, co[:, 2]))
        m = w > 0.5
        self.jaw_w = w
        back = co[m][:, 1].max()
        top = np.percentile(co[m][:, 2], 95)
        pivot = np.array([0, back + 0.002, top + 0.012])
        q = Q.mul(Q.axis(Y, side), Q.axis(X, deg))

        def turn(p, k):
            return p + ((Q.rot(q, p - pivot) + pivot - (0, 0, drop)) - p) * k[:, None]
        set_co(body, turn(co, w))
        self.show['teeth'] = self.show['tongue'] = True
        t = self.parts['teeth']
        tc = get_co(t)
        low = np.zeros(len(tc))
        lines = np.median(tc[:, 2])
        for isl in islands(t.data):
            if tc[isl, 2].mean() < lines:
                low[isl] = 1
        set_co(t, turn(tc, low))
        g = get_co(self.parts['tongue'])
        set_co(self.parts['tongue'], turn(g, np.full(len(g), 0.92)))

    def cut(self, part, keep):
        """Keeps the faces of a coarse or fine mesh of which all points are in `keep` (bool)."""
        ob = self.parts[part]
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        lay = bm.verts.layers.int.new('old')        # the operators number the points again
        for v in bm.verts:
            v[lay] = v.index
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not all(keep[v.index] for v in f.verts)], context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        left = np.array([v[lay] for v in bm.verts], int)
        bm.verts.layers.int.remove(lay)
        bm.to_mesh(ob.data)
        bm.free()
        if self.fine:
            for d in (self.co, self.nr, self.m, self.W):
                d[part] = d[part][left]

    # ---- fine meshes
    def refine(self, want=45000):
        for k, ob in self.parts.items():
            kd = self.kind[k]
            lv = 0
            if kd in ('skin', 'cloth', 'shoes', 'gown'):
                n = len(ob.data.vertices)
                lv = 2 if kd == 'skin' else 1 if kd == 'shoes' else max(0, min(3, math.ceil(math.log(want / n, 4))))
            elif kd in ('flesh', 'bone'):
                lv = 1
            if lv:
                C.activate([ob])
                m = ob.modifiers.new('s', 'SUBSURF')
                m.levels = m.render_levels = lv
                m.uv_smooth = 'NONE'
                m.boundary_smooth = 'ALL' if kd == 'cloth' else 'PRESERVE_CORNERS'
                bpy.ops.object.modifier_apply(modifier=m.name)
        self.fine = True
        self.co, self.nr, self.m, self.W = {}, {}, {}, {}
        for k in self.parts:
            self.fetch(k)

    def fetch(self, k):
        ob = self.parts[k]
        self.co[k] = get_co(ob)
        self.nr[k] = normals(ob)
        self.W[k] = get_weights(ob, self.bones)
        self.m.setdefault(k, np.tile(np.array([0, 0, 1, 0], np.float32), (len(self.co[k]), 1)))

    def push(self, k):
        """Writes the points of a part to its mesh and reads the new normals."""
        set_co(self.parts[k], self.co[k])
        self.nr[k] = normals(self.parts[k])

    def pieces(self, part):
        """True for the points of the upper garment of a suit (its pieces with the middle above the belt)."""
        co, up = self.co[part], np.zeros(len(self.co[part]), bool)
        for isl in islands(self.parts[part].data):
            up[isl] = co[isl, 2].mean() > self.H['spine_01'][2] - 0.02 * self.S
        return up

    def crater(self, c, n, r, depth, seed=0, rough=0.35, bleed=1.0, part='body', stretch=None, limb=None, rim=0.12):
        """A wound: the skin goes in by `depth` round c (radius r, ragged edge), the flesh in it is torn. `stretch` =
        (direction, factor) makes it long. Returns 0 .. 1 of each point (1 = deep)."""
        co, m = self.co[part], self.m[part]
        n = Q.unit(np.array(n, float))
        d = co - c
        if stretch:
            u = Q.unit(np.array(stretch[0], float))
            d = d - np.outer(d @ u, u) * (1 - 1 / stretch[1])
        dist = np.linalg.norm(d, axis=1)
        near = dist < r * 2.2
        near &= (self.nr[part] @ n) > -0.35
        if limb:
            near &= self.weight(part, *([limb] if isinstance(limb, str) else limb)) > 0.3
        i = np.nonzero(near)[0]
        p = co[i]
        e = dist[i] / r * (1 + rough * N.fbm(p, 1.3 / r, seed, 4)) + 0.05 * N.fbm(p, 6 / r, seed + 5, 2)
        inside = N.step(1.0, 0.72, e)
        fibre = N.fbm(p, 3.2 / r, seed + 9, 4)
        lip = np.exp(-((e - 1.06) / 0.09) ** 2) * rim * min(depth, 0.02)
        go = -inside * depth * (0.82 + 0.35 * fibre) + lip
        way = n * 0.65 + self.nr[part][i] * 0.35
        co[i] = p + way * go[:, None]
        m[i, WOUND] = np.maximum(m[i, WOUND], N.step(1.03, 0.93, e))
        m[i, BLOOD] = np.maximum(m[i, BLOOD], bleed * np.exp(-np.maximum(e - 0.95, 0) * 2.2))
        self.marks.append((np.array(c, float), n, r, bleed))
        self.push(part)
        out = np.zeros(len(co))
        out[i] = inside
        return out

    def stain(self, c, r, amount=1.0, seed=3):
        """Blood on the skin and the clothes round a point."""
        for k in self.parts:
            if self.kind[k] in ('skin', 'cloth', 'gown', 'shoes'):
                q = (self.co[k] - c) * (1, 1, .8)
                q[:, 2] *= np.where(q[:, 2] > 0, 1.5, 1)
                e = np.linalg.norm(q, axis=1) / r
                e = e + .55 * N.fbm(self.co[k], (2.6 / r, 2.6 / r, .9 / r), seed, 5) + .25 * N.fbm(self.co[k], 7 / r, seed + 1, 3)
                self.m[k][:, BLOOD] = np.maximum(self.m[k][:, BLOOD], amount * .85 * N.step(1.35, 0.1, e))
        self.marks.append((np.array(c, float), -Y, r * 0.8, amount))

    def hole(self, test, part='body', edge=0.006, thick=0.004):
        """Takes out the skin where test(co) < 0 (metres to the edge) and gives the edge a rim of raw flesh."""
        co, m = self.co[part], self.m[part]
        d = test(co)
        m[:, WOUND] = np.maximum(m[:, WOUND], N.step(edge, 0.0, d))
        m[:, BLOOD] = np.maximum(m[:, BLOOD], N.step(edge * 6, 0.0, d))
        ob = self.parts[part]
        self.store(part)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        kill = [f for f in bm.faces if all(d[v.index] < 0 for v in f.verts)]
        old = {e for e in bm.edges if e.is_boundary}
        bmesh.ops.delete(bm, geom=kill, context='FACES')
        rim = [e for e in bm.edges if e.is_boundary and e not in old]
        uvl = bm.loops.layers.uv[0]
        out = {}
        for e in rim:
            f = e.link_faces[0]
            uv = {l.vert: l[uvl].uv.copy() for l in f.loops}
            a, b = e.verts
            ed = uv[b] - uv[a]
            side = Vector((ed.y, -ed.x))
            mid = sum(uv.values(), Vector((0, 0))) / len(uv)
            if side.dot(mid - uv[a]) > 0:
                side = -side
            side = side * (thick / max(e.calc_length(), 1e-6))
            if side.length > .004:
                side = side.normalized() * .004
            for v in e.verts:
                key = tuple(round(x, 7) for x in v.co)
                out.setdefault(key, []).append(side)
        nrm = {v: v.normal.copy() for e in rim for v in e.verts}
        new = bmesh.ops.extrude_edge_only(bm, edges=rim)['geom']
        new_faces = {f for f in new if isinstance(f, bmesh.types.BMFace)}
        for e in [e for e in new if isinstance(e, bmesh.types.BMEdge)] + rim:
            for lp in e.link_loops:
                if lp.face in new_faces and any(o is not lp and o.vert == lp.vert for o in e.link_loops):
                    lp.face.normal_flip()
                    break
        lay = bm.verts.layers.float_color['mask'] if 'mask' in bm.verts.layers.float_color else None
        tree = {}
        for v, nn in nrm.items():
            tree[tuple(round(x, 7) for x in v.co)] = nn
        for v in new:
            if isinstance(v, bmesh.types.BMVert):
                old_at = {v: tuple(round(x, 7) for x in v.co)}
                nn = tree.get(old_at[v])
                if nn is not None:
                    v.co -= nn * thick
                for l in v.link_loops:
                    ds = out.get(old_at.get(v, ()), None)
                    if ds:
                        l[uvl].uv = l[uvl].uv + sum(ds, Vector((0, 0))) / len(ds)
                if lay is not None:
                    q = v[lay]
                    v[lay] = (1, max(q[1], 0.9), 1, q[3])
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        bm.to_mesh(ob.data)
        bm.free()
        self.m.pop(part)
        self.fetch(part)
        self.m[part] = load_mask(ob.data)

    def store(self, part):
        """The masks go to the mesh as a colour attribute."""
        me = self.parts[part].data
        a = me.attributes.get('mask') or me.attributes.new('mask', 'FLOAT_COLOR', 'POINT')
        a.data.foreach_set('color', np.ascontiguousarray(self.m[part], np.float32).ravel())

    def tear(self, part, field):
        """Tears the cloth where field (metres, n) < 0; the edge is soft over 6 mm for the alpha of the texture."""
        a = 0.5 + np.clip(field / 0.006, -1, 1) * 0.5
        self.m[part][:, ALPHA] = np.minimum(self.m[part][:, ALPHA], a)

    # ---- added parts
    def add(self, name, kind, verts, faces, weights, uv=True):
        """A new part. `weights`: {bone: w} for all points, an array (n, bones), or 'skin' (from the nearest skin)."""
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(int(i) for i in f) for f in faces])
        me.validate()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        for p in me.polygons:
            p.use_smooth = True
        co = get_co(ob)
        if isinstance(weights, dict):
            W = np.zeros((len(co), len(self.bones)))
            for b, w in weights.items():
                W[:, self.bones.index(b)] = w
        elif isinstance(weights, str):
            W = self.near_weights(co)
        else:
            W = weights
        set_weights(ob, W, self.bones)
        if uv:
            C.activate([ob])
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.mesh.normals_make_consistent(inside=False)
            bpy.ops.uv.smart_project(angle_limit=math.radians(75), island_margin=0.01)
            bpy.ops.object.mode_set(mode='OBJECT')
        if name in self.parts:      # one part of a name: join
            C.activate([self.parts[name], ob], self.parts[name])
            if self.fine:
                self.store(name)
            bpy.ops.object.join()
            ob = self.parts[name]
        self.parts[name] = ob
        self.kind[name] = kind
        self.show[name] = True
        if self.fine:
            old = self.m.pop(name, None)
            self.fetch(name)
            if old is not None:
                self.m[name][:len(old)] = old
            if kind == 'flesh':
                self.m[name][:, WOUND] = 1
                self.m[name][:, BLOOD] = 1
        return ob

    def near_weights(self, co, part='body', k=8):
        """The weights of the nearest points of the skin."""
        from mathutils.kdtree import KDTree
        ob = self.parts[part]
        base = self.co[part] if self.fine else get_co(ob)
        W = self.W[part] if self.fine else get_weights(ob, self.bones)
        t = KDTree(len(base))
        for i, p in enumerate(base):
            t.insert(p, i)
        t.balance()
        out = np.zeros((len(co), W.shape[1]))
        for i, p in enumerate(co):
            for _, j, d in t.find_n(p, k):
                out[i] += W[j] / (d + 1e-4)
        return out / out.sum(1, keepdims=True)

    def tube(self, name, kind, path, radius, weights, seed=0, sides=8, rough=0.12, flat=1.0, cap=True):
        """A bent, uneven rod along `path` (n, 3) with the radius (a number or n numbers)."""
        path = np.array(path, float)
        r = np.broadcast_to(np.asarray(radius, float), (len(path),)).copy()
        t = Q.unit(np.gradient(path, axis=0))
        u = np.cross(t[0], X if abs(t[0][0]) < 0.8 else Z)
        vs, fs = [], []
        a = np.arange(sides) / sides * 2 * np.pi
        for i in range(len(path)):
            u = Q.unit(u - t[i] * (u @ t[i]))
            v = np.cross(t[i], u)
            ring = path[i] + (np.outer(np.cos(a), u) + np.outer(np.sin(a), v) * flat) * r[i]
            k = 1 + rough * N.fbm(ring, 0.9 / max(r.max(), 1e-4), seed, 3)
            vs.append(path[i] + (ring - path[i]) * k[:, None])
        n = len(path)
        for i in range(n - 1):
            for j in range(sides):
                q = (j + 1) % sides
                fs.append((i * sides + j, i * sides + q, (i + 1) * sides + q, (i + 1) * sides + j))
        vs = np.concatenate(vs)
        if cap:
            c0, c1 = len(vs), len(vs) + 1
            vs = np.concatenate([vs, path[:1] - t[0] * r[0] * 0.5, path[-1:] + t[-1] * r[-1] * 0.5])
            for j in range(sides):
                q = (j + 1) % sides
                fs.append((q, j, c0))
                fs.append(((n - 1) * sides + j, (n - 1) * sides + q, c1))
        return self.add(name, kind, vs, fs, weights)

    def stump(self, bone, t, seed=0, stick=0.045, strips=6, long=0.09, bones=1):
        """Tears a limb off at t of `bone`: takes the skin and the clothes behind the ragged edge away, and makes the
        flesh, the broken bone and the hanging strips. Call it on the fine meshes."""
        s = bone[-2:]
        chain = {'upperarm': ('upperarm', 'lowerarm', 'hand', 'thumb', 'index', 'middle', 'ring', 'pinky'),
                 'lowerarm': ('lowerarm', 'hand', 'thumb', 'index', 'middle', 'ring', 'pinky'),
                 'thigh': ('thigh', 'calf', 'foot', 'ball'), 'calf': ('calf', 'foot', 'ball')}[bone[:-2]]
        names = tuple(c for c in self.bones if c.endswith(s) and c.split('_')[0] in chain)
        a, e = self.H[bone], self.end(bone)
        ax, L = Q.unit(e - a), np.linalg.norm(e - a)
        c = a + ax * L * t
        tree = self.tree()
        for k in list(self.parts):
            if self.kind[k] not in ('skin', 'cloth', 'shoes', 'gown'):
                continue
            co = self.co[k]
            on = self.weight(k, *names) > 0.35
            lim = 0.022 if self.kind[k] == 'skin' else 0.05
            off = 0.0 if self.kind[k] == 'skin' else (0.03 if bone.startswith('upper') or bone.startswith('thigh') else 0.02)
            d = (co - c) @ ax - off + lim * N.fbm(co, 28.0, seed, 4)
            if not on.any():
                continue
            self.m[k][:, WOUND] = np.maximum(self.m[k][:, WOUND], on * N.step(-0.022, -0.004, d) * (self.kind[k] == 'skin'))
            self.m[k][:, BLOOD] = np.maximum(self.m[k][:, BLOOD], on * N.step(-0.26, -0.01, d + 0.05 * N.fbm(co, 14, seed + 1)))
            if self.kind[k] == 'skin' or self.kind[k] == 'shoes':
                self.cut(k, ~(on & (d > 0)))
                self.push(k)
            else:
                self.tear(k, np.where(on, -d, 1.0))
        limb_r = self.end_cap(c, ax, bone, tree, seed, stick, strips, long, bones)
        self.marks.append((c, ax, limb_r, 1.0))
        return c, ax

    def end_cap(self, c, ax, bone, tree, seed=0, stick=0.045, strips=6, long=0.09, bones=1, rad=None):
        """The torn end of a limb at c: flesh, broken bone, hanging strips. `ax` looks out of the limb; `rad` = its radius
        (default: measured on the skin `tree`). Returns the radius."""
        ang = np.arange(24) / 24 * 2 * np.pi
        u = Q.unit(np.cross(ax, Y))
        v = np.cross(ax, u)
        if rad is None:
            rad = []
            for w in ang:
                way = math.cos(w) * u + math.sin(w) * v
                hit = tree.ray_cast(Vector(c - ax * 0.012), Vector(way))
                rad.append(np.linalg.norm(np.array(hit[0]) - (c - ax * 0.012)) if hit[0] else 0.04)
            rad = np.array(rad)
            rad = np.minimum(rad, np.median(rad) * 1.6)
        else:
            rad = rad * (1 + .10 * np.sin(3 * ang + seed) + .06 * np.sin(7 * ang))
        limb_r = float(rad.mean())
        # the end of the limb: rows from inside the skin to the middle
        rows = [(-0.05, 0.94), (-0.02, 0.95), (0.0, 0.9), (0.008, 0.72), (0.004, 0.5), (0.012, 0.3), (0.006, 0.12)]
        vs, fs = [], []
        for h, k in rows:
            for w, r in zip(ang, rad):
                p = c + ax * h + (math.cos(w) * u + math.sin(w) * v) * r * k
                j = 0 if k > 0.93 else 0.010
                vs.append(p + ax * j * float(N.fbm(p[None], 60, seed + 2, 3)[0]) * 1.6)
        nA = len(ang)
        for i in range(len(rows) - 1):
            for j in range(nA):
                q = (j + 1) % nA
                fs.append((i * nA + j, i * nA + q, (i + 1) * nA + q, (i + 1) * nA + j))
        vs.append(c + ax * 0.004)
        for j in range(nA):
            fs.append(((len(rows) - 1) * nA + j, (len(rows) - 1) * nA + (j + 1) % nA, len(vs) - 1))
        self.add('flesh', 'flesh', vs, fs, {bone: 1.0})
        rng = np.random.default_rng(seed)
        for b in range(bones):      # the broken bone (two in a forearm or a shin)
            o = (u * (b - (bones - 1) / 2) * 0.55 * limb_r) if bones > 1 else 0
            br = limb_r * (0.27 if bones == 1 else 0.17)
            Ls = stick * (1 if b == 0 else 0.45)
            ts = np.linspace(-0.03, Ls, 6)
            path = [c + o + ax * x + u * 0.004 * math.sin(x * 40 + b) for x in ts]
            self.tube('bone', 'bone', path, br * np.array([1, 1, 0.98, 0.94, 0.86, 0.55]), {bone: 1.0}, seed + b, 9, 0.3)
        for i in range(strips):
            w = (i + rng.random() * 0.7) / strips * 2 * np.pi
            way = math.cos(w) * u + math.sin(w) * v
            r = float(np.interp(w, ang, rad)) * (0.45 + 0.45 * rng.random())
            ln = long * rng.choice((.35, .55, .8, 1.25)) * (.8 + .4 * rng.random())
            ts = np.linspace(0, 1, 7)
            bend, ph = rng.normal(0, .35, 2), rng.random() * 6
            path = [c + way * r * (1 + 0.15 * x) + ax * (ln * x * 0.9 - 0.012) + (u * bend[0] + v * bend[1]) * ln * x * x
                    + (u * math.sin(6 * x + ph) + v * math.cos(5 * x + ph)) * .008 * x for x in ts]
            self.tube('flesh', 'flesh', path, (0.010 + 0.009 * rng.random()) * np.array([1.5, 1.4, 1.15, 1.2, 0.9, 0.95, 0.5]),
                      {bone: 1.0}, seed + 20 + i, 7, 0.4, 0.4)
        return limb_r

    def rib_cage(self, wound, pts=None, side=1, rows=range(5), top=None, seed=0, gap=0.034, inset=0.009, r=0.0062):
        """Ribs across a crater on the flank: `pts` = (z of the first rib). The ribs lie `inset` under the old skin."""
        tree = self.skin0
        ax = (self.H['spine_02'] + self.H['spine_03']) / 2
        z0 = top if top is not None else self.H['spine_03'][2]
        for i in rows:
            path = []
            for a in np.radians(np.linspace(150, 12, 22)):       # from the back to the breastbone
                way = np.array([side * math.sin(a), -math.cos(a), 0])
                z = z0 - i * gap - 0.055 * math.sin(a) ** 1.0 * 0.5 - 0.03 * (math.cos(a) + 1) * 0.5
                o = np.array([0, ax[1], z])
                hit = tree.ray_cast(Vector(o), Vector(way))
                if hit[0] is None:
                    continue
                p = np.array(hit[0])
                path.append(p - way * inset)
            self.tube('bone', 'bone', path, r * (0.85 + 0.3 * np.sin(np.linspace(0, np.pi, len(path)))), 'skin', seed + i, 6,
                      0.15, 1.5)

    def keep_skin(self):
        """Remembers the skin before the wounds (for ribs and for blood)."""
        self.skin0 = self.tree()

    # ---- cloth and hair made here
    def gown_mesh(self, helper, m1, m2, raw, Wr):
        """A long dress from the helper points of MPFB: the tights over the hips and the skirt."""
        from mathutils.kdtree import KDTree
        faces = gown_faces()
        hip = self.raw_hip
        skirt = [f for f in faces if min(f) >= 18002]
        top = max(helper[i][2] for f in skirt for i in f)
        body = [f for f in faces if max(f) < 18002 and min(helper[i][2] for i in f) > top - .05
                and max(abs(helper[i][0]) for i in f) < self.raw_arm]
        use = skirt + body
        ids = sorted({i for f in use for i in f})
        no = {i: k for k, i in enumerate(ids)}
        co = helper[ids]
        t = KDTree(len(raw))
        for i, p in enumerate(raw):
            t.insert(p, i)
        t.balance()
        W = np.zeros((len(co), len(self.bones)))
        for i, p in enumerate(co):
            for _, j, d in t.find_n(p, 6):
                W[i] += Wr[j] / (d + 1e-4)
        W /= W.sum(1, keepdims=True)
        # the skirt: left and right go over into each other, the hips hold a part
        ix = self.bones.index
        z, x = co[:, 2], co[:, 0]
        legs = N.step(hip + .02, hip - .16, z)
        side = N.step(-.16, .16, x)
        knee = N.step(hip * .62, hip * .42, z)
        S = np.zeros_like(W)
        S[:, ix('pelvis')] = .34
        for s, k in (('l', side), ('r', 1 - side)):
            S[:, ix('thigh_' + s)] = .66 * k * (1 - .55 * knee)
            S[:, ix('calf_' + s)] = .66 * k * .55 * knee
        W = W * (1 - legs[:, None]) + S * legs[:, None]
        nr = np.zeros_like(co)
        for f in use:
            p = helper[f]
            n = np.cross(p[1] - p[0], p[2] - p[0])
            for i in f:
                nr[no[i]] += n
        co = co + Q.unit(nr) * .012 * self.S / 1.7
        co = warp(warp(co, W, self.bones, m1), W, self.bones, m2)
        self.add('gown', 'gown', co, [[no[i] for i in f] for f in use], W)
        self.files['gown'] = (None, None)

    def bloat(self, wide=.36, deep=.40, up=.34, down=.25, low=.02, chest=.05, face=.25):
        """Fat: the trunk swells to a hanging ball (its radii in metres for a man of 1.77 m), with breasts, a thick neck and
        jowls. For the coarse meshes; the clothes keep their distance from the skin."""
        s = self.S / 1.77
        c = np.array([0, self.H['spine_01'][1] - .035 * s, self.H['spine_01'][2] - low * s])
        neck, head = self.H['neck_01'], self.H['head']

        def fn(co, part):
            w = np.clip(self.weight(part, 'spine', 'pelvis') + .45 * self.weight(part, 'thigh') + .25 * self.weight(part, 'clavicle'), 0, 1)
            d = co - c
            r = np.maximum(np.linalg.norm(d, axis=1), 1e-6)
            u = d / r[:, None]
            rad = np.array([wide, 1, 1]) * s
            ry = np.where(u[:, 1] < 0, deep, .24) * s
            rz = np.where(u[:, 2] > 0, up, down) * s
            R = 1 / np.sqrt((u[:, 0] / rad[0]) ** 2 + (u[:, 1] / ry) ** 2 + (u[:, 2] / rz) ** 2)
            R = R + (0 if part == 'body' else .010 * s)
            new = (r ** 7 + R ** 7) ** (1 / 7)
            out = co + u * ((new - r) * w)[:, None]
            zc = self.H['spine_03'][2] + .01 * s
            fr = np.clip(-(co[:, 1] - self.H['spine_03'][1]) / (.08 * s), 0, 1)
            for k in (1, -1):
                q = np.hypot((co[:, 0] - k * .10 * s) / (.08 * s), (co[:, 2] - zc) / (.075 * s))
                b = np.exp(-q ** 2) * fr * w
                out[:, 1] -= chest * s * b
                out[:, 2] -= chest * .8 * s * b
            n = np.clip(self.weight(part, 'neck') + .35 * self.weight(part, 'spine_03'), 0, 1) * N.step(neck[2] - .06 * s, neck[2] + .01 * s, co[:, 2])
            out[:, :2] += (co[:, :2] - neck[:2]) * (.38 * face / .25 * n)[:, None]
            h = self.weight(part, 'head') * np.exp(-((co[:, 2] - head[2] - .015 * s) / (.05 * s)) ** 2)
            out[:, 0] += co[:, 0] * face * 1.2 * h
            under = h * np.clip(-(co[:, 1] - head[1]) / (.06 * s), 0, 1)
            out[:, 1] -= .10 * face * s * under
            out[:, 2] -= .08 * face * s * under
            return out
        self.shape(fn)

    def eye_out(self, side, seed=0):
        """Tears an eye out: an empty socket. `side` = 1 left, -1 right."""
        e = self.co['eyes']
        on = e[:, 0] * side > 0
        c = (e[on].min(0) + e[on].max(0)) / 2
        r = float(np.ptp(e[on][:, 0])) / 2
        self.cut('eyes', ~on)
        self.push('eyes')
        # the lids go, a clean bowl takes the place of the eye
        head = self.weight('body', 'head') > .5
        R = r * 1.02

        def lids(co):
            d = co - c
            e = np.hypot(d[:, 0], d[:, 2] * 1.1) - R * (1 + .22 * N.fbm(co, 95, seed, 3))
            return np.where(head & (d[:, 1] < r * 2.2) & (d[:, 1] > -r * 2.5), e, 1.0)
        front = self.tree()
        self.hole(lids, thick=.003)
        J, vs, dark = 18, [], []
        rows = [(1.30, .004), (1.18, .007), (1.0, .013), (.72, .021), (.38, .025)]
        for k, deep in rows:
            for j in range(J):
                w = 2 * math.pi * j / J
                x, z = c[0] + math.cos(w) * R * k, c[2] + math.sin(w) * R * k / 1.1
                x1, z1 = c[0] + math.cos(w) * R * 1.3, c[2] + math.sin(w) * R * 1.3 / 1.1
                hit = front.ray_cast(Vector((x1, c[1] - .08, z1)), Vector((0, 1, 0)))
                y = hit[0][1] if hit[0] is not None else c[1]
                y = min(y, c[1] + r * .6)
                y = y + (c[1] - r * .3 - y) * (1.3 - k) / 1.3 + deep * self.S / 1.77
                p = np.array([x, y, z])
                vs.append(p + (0, .003 * float(N.fbm(p[None], 130, seed + 1, 2)[0]), 0))
                dark.append(N.step(1.15, .6, k))
        vs.append(np.array([c[0], c[1] - r * .3 + .026 * self.S / 1.77, c[2]]))
        dark.append(1.0)
        n = len(rows)
        fs = [(i * J + j, i * J + (j + 1) % J, (i + 1) * J + (j + 1) % J, (i + 1) * J + j) for i in range(n - 1) for j in range(J)]
        fs += [((n - 1) * J + j, (n - 1) * J + (j + 1) % J, len(vs) - 1) for j in range(J)]
        self.add('socket', 'flesh', vs, fs, {'head': 1.0})
        self.m['socket'][:, DARK] = dark
        self.marks.append((c, -Y, r * 1.1, .9))

    def nose_out(self, seed=0):
        """The nose is gone: a dark hole in raw flesh."""
        co = self.co['body']
        h = self.weight('body', 'head') > .9
        mid = h & (np.abs(co[:, 0]) < .012 * self.S / 1.77)
        up = self.co['eyes'][:, 2].mean() if len(self.co['eyes']) else self.H['head'][2] + .09
        z = co[mid & (co[:, 2] < up) & (co[:, 2] > up - .06 * self.S / 1.77)]
        tip = z[z[:, 1].argmin()]
        s = np.linalg.norm(co - tip, axis=1)
        k = N.step(.030, .010, s * (1 + .3 * N.fbm(co, 70, seed, 3)) / (self.S / 1.77)) * h
        co[:, 1] += k * .024 * self.S / 1.77
        m = self.m['body']
        m[:, WOUND] = np.maximum(m[:, WOUND], N.step(.12, .3, k))
        m[:, BLOOD] = np.maximum(m[:, BLOOD], N.step(.0, .2, k))
        two = np.minimum(np.linalg.norm((co - tip - (.006, .024, .002)) / (.6, 2, 1.4), axis=1), np.linalg.norm((co - tip - (-.006, .024, .002)) / (.6, 2, 1.4), axis=1))
        m[:, DARK] = np.maximum(m[:, DARK], h * N.step(.013, .007, two))
        co[:, 1] += h * N.step(.013, .006, two) * .008
        self.push('body')
        self.marks.append((tip + (0, .01, -.01), -Y, .014, .8))

    def tufts(self, where, count=120, length=.06, seed=0, width=.020, bald=None):
        """Short dirty hair in tufts."""
        fn = (lambda co, nr: where(co, nr) & (np.linalg.norm(co - bald[0], axis=1) > bald[1])) if bald is not None else where
        self.locks(count, fn, length, width, seed, 3, stick=.0035)

    def locks(self, count, where, length, width=.026, seed=0, seg=7, start=(0, 0, 0), stick=.009, name='locks'):
        """Grow short bundles or long draped locks from the permitted scalp, clear of the skin."""
        rng = np.random.default_rng(seed)
        co, nr = self.co['body'], self.nr['body']
        ok = np.nonzero(where(co, nr) & (self.weight('body', 'head') > .9))[0]
        tree = self.tree()
        # Do not let the general decimator flatten a lock to a single face.
        cost = 12 if seg == 3 else 2 * seg
        count = min(count, self.look['budget'].get(name, 1500) // cost)
        pick, pts = [], []
        for i in rng.permutation(ok):       # roots that keep a distance
            if all(np.linalg.norm(co[i] - p) > .011 for p in pts) or rng.random() < .004:
                pick.append(i)
                pts.append(co[i])
            if len(pick) == count:
                break
        vs, fs, uvs = [], [], []
        top = self.bones.index('head')
        solid = seg == 3
        for no, i in enumerate(pick):
            L = length * (.60 + .57 * rng.random())
            gap0 = stick * (.8 + rng.random())      # strands do not lie in one plane
            step = L / seg
            p = co[i] - nr[i] * .005
            out = Q.unit((co[i] - self.H['head'] - (0, .01, 0)) * (1, 1, 0))
            flat = out - nr[i] * (out @ nr[i])
            d = Q.unit(flat * 1.2 + nr[i] * .30 + np.array(start) + rng.normal(0, .15, 3))
            path = [p]
            for s in range(seg):
                d = Q.unit(d * (.9 if s < 2 and seg > 4 else .45) + np.array([0, 0, -1.0]) * .6 + rng.normal(0, .06, 3))
                p = p + d * step * (.45 + 1.1 * s / (seg - 1))
                for _ in range(3):
                    hit, n, _, _ = tree.find_nearest(Vector(p))
                    n = np.array(n)
                    gap = (p - np.array(hit)) @ n
                    if gap < gap0:
                        p = p + n * (gap0 - gap)
                d = Q.unit(p - path[-1])
                path.append(p)
            path = np.array(path)
            path[1:-1] = .21 * (path[2:] + path[:-2]) + .58 * path[1:-1]
            t = Q.unit(np.gradient(path, axis=0))
            base = len(vs)
            if solid:
                # A short lock has a closed, asymmetric triangular cross-section.
                # A buried root and a single point at the tip leave no card edge.
                side = Q.unit(np.cross(t[1], nr[i]))
                roll = rng.uniform(-.42, .42)
                rings = [[base], [base+1, base+2, base+3], [base+4, base+5, base+6], [base+7]]
                vs.append(path[0])
                for j, width_at in ((1, .51), (2, .38)):
                    side = Q.unit(side - t[j] * (t[j] @ side))
                    normal = np.cross(t[j], side)
                    width_at *= width * rng.uniform(.72, 1.18)
                    for a in range(3):
                        phi = a * 2 * np.pi / 3 + roll * j
                        vs.append(path[j] + width_at * (np.cos(phi) * side + .53 * np.sin(phi) * normal))
                vs.append(path[3])
                o, k = no % 8 * 1.5, width / length
                for a in range(3):
                    front, back = rings[1], rings[2]
                    b = (a + 1) % 3
                    fs.extend(((base, front[b], front[a]), (front[a], front[b], back[b], back[a]),
                               (back[a], back[b], base + 7)))
                    uvs.extend(((o + k / 2, 1), (o + k, .67), (o, .67),
                                (o, .67), (o + k, .67), (o + k, .33), (o, .33),
                                (o, .33), (o + k, .33), (o + k / 2, 0)))
                continue
            # Transport the cross-section down the lock. A new perpendicular at
            # every knot can flip by 180 degrees where the root leaves the scalp.
            axis = None
            sweep = rng.uniform(-.27, .27)
            breadth = width * rng.uniform(.78, 1.18)
            for s, q in enumerate(path):
                _, n, _, _ = tree.find_nearest(Vector(q))
                side = Q.unit(np.cross(t[s], np.array(n)))
                if axis is not None:
                    along = axis - t[s] * (axis @ t[s])
                    side = Q.unit(.71 * along + (.29 if side @ axis > 0 else -.29) * side)
                axis = side
                f = s / seg
                q = q + side * (sweep * breadth * np.sin(f * 4.5))
                w = breadth * np.interp(f, [0, .30, .68, 1], [.38, 1., .65, .065]) * .5
                vs += [q - side * w, q + side * w]
            for s in range(seg):
                a = base + 2 * s
                fs.append((a, a + 1, a + 3, a + 2))
                o = no % 8 * 1.5            # 8 pieces of the atlas for all strands
                v0, v1 = s / seg, (s + 1) / seg
                k = width / length
                uvs += [(o, 1 - v0), (o + k, 1 - v0), (o + k, 1 - v1), (o, 1 - v1)]
        vs = np.array(vs)
        # No hair can tether a severed head to the shoulders. The long
        # locks are draped over the shoulders in the bind pose.
        W = np.zeros((len(vs), len(self.bones)))
        W[:, top] = 1
        self.notes = getattr(self, 'notes', {})
        self.notes[name] = dict(solid=solid, roots=np.asarray(pts).tolist())
        ob = self.add(name, 'locks', vs, fs, W, uv=False)
        lay = ob.data.uv_layers.new(name='UVMap') if not ob.data.uv_layers else ob.data.uv_layers[0]
        lay.data.foreach_set('uv', np.array(uvs, np.float32).ravel())
        self.files[name] = (None, None)
        self.lock_len = getattr(self, 'lock_len', {})
        self.lock_len[name] = length
        m = self.m['body']
        near = where(co, nr) & (self.weight('body', 'head') > .5)
        m[near, DARK] = np.maximum(m[near, DARK], .8)

    # ---- levels
    def covered(self):
        """Points of the skin that the clothes hide."""
        co, nr = self.co['body'], self.nr['body']
        hid = np.zeros(len(co), bool)
        for k, ob in self.parts.items():
            if self.kind[k] not in ('cloth', 'shoes', 'gown'):
                continue
            a = self.m[k][:, ALPHA]
            fs = [tuple(p.vertices) for p in ob.data.polygons]
            fs = [f for f in fs if min(a[i] for i in f) > 0.9]
            tree = BVHTree.FromPolygons(self.co[k].tolist(), fs)
            for i in np.nonzero(~hid)[0]:
                p = Vector(co[i] - nr[i] * 0.004)
                if tree.ray_cast(p, Vector(nr[i]), 0.07)[0] is not None:
                    hid[i] = True
        e = np.zeros(len(self.parts['body'].data.edges) * 2, np.int32)
        self.parts['body'].data.edges.foreach_get('vertices', e)
        e = e.reshape(-1, 2)
        for _ in range(8):
            bad = ~hid
            edge = bad[e[:, 0]] | bad[e[:, 1]]
            hid[e[edge].ravel()] = False
        return hid

    def low(self, budget):
        """The near level: each part cut to its number of triangles, one mesh. `budget` = {part or kind: triangles}."""
        out = []
        names = [k for k in self.parts if self.show[k]]
        self.order = names
        for i, k in enumerate(names):
            src = self.parts[k]
            if self.kind[k] == 'cloth':     # the mask `dark` of a suit names its upper garment
                self.m[k][:, DARK] = self.pieces(k)
            self.store(k)
            ob = src.copy()
            ob.data = src.data.copy()
            bpy.context.scene.collection.objects.link(ob)
            drop = np.zeros(len(self.co[k]), bool)
            if k == 'body':
                drop = self.covered()
            elif self.kind[k] in ('cloth', 'gown', 'shoes'):
                drop = self.m[k][:, ALPHA] < 0.12
            if drop.any():
                bm = bmesh.new()
                bm.from_mesh(ob.data)
                bm.verts.ensure_lookup_table()
                bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(drop[v.index] for v in f.verts)], context='FACES')
                bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
                bm.to_mesh(ob.data)
                bm.free()
            want = budget.get(k, budget.get(self.kind[k], 1500))
            weight = None
            if k == 'body':
                W = get_weights(ob, self.bones)
                pick = lambda *n: sum(W[:, j] for j, b in enumerate(self.bones) if b.startswith(n))
                weight = np.clip(pick('head') * .8 + pick('hand', 'thumb', 'index', 'middle', 'ring', 'pinky') * .5, 0, .8)
            decimate(ob, want, weight)
            a = ob.data.attributes.new('part', 'INT', 'FACE')
            a.data.foreach_set('value', np.full(len(ob.data.polygons), i, np.int32))
            for n in [n.name for n in ob.data.attributes if n.name in ('mask', 'sharp_edge', 'sharp_face')]:
                ob.data.attributes.remove(ob.data.attributes[n])
            for j, uv in enumerate(list(ob.data.uv_layers)):
                if j == 0:
                    uv.name = 'UVMap'
            while len(ob.data.uv_layers) > 1:
                ob.data.uv_layers.remove(ob.data.uv_layers[-1])
            out.append(ob)
            log(self.look['id'], k, 'tris', C.tri_count(ob))
        C.activate(out, out[0])
        if len(out) > 1:
            bpy.ops.object.join()
        ob = out[0]
        ob.name = ob.data.name = f"z_{self.look['id']}"
        for p in ob.data.polygons:
            p.use_smooth = True
        tidy(ob)
        C.weights_cleanup(ob)
        return ob


def decimate(ob, want, weight=None):
    have = C.tri_count(ob)
    C.activate([ob])
    if have > want:
        m = ob.modifiers.new('d', 'DECIMATE')
        m.ratio = want / have
        m.use_collapse_triangulate = True
        if weight is not None:
            g = ob.vertex_groups.new(name='_keep')
            for i in np.nonzero(weight > 0.01)[0]:
                g.add([int(i)], float(weight[i]), 'REPLACE')
            m.vertex_group = '_keep'
            m.invert_vertex_group = True
            m.vertex_group_factor = 1.0
        bpy.ops.object.modifier_apply(modifier=m.name)
        if weight is not None:
            ob.vertex_groups.remove(ob.vertex_groups['_keep'])
    else:
        m = ob.modifiers.new('t', 'TRIANGULATE')
        bpy.ops.object.modifier_apply(modifier=m.name)


def tidy(ob, crumb=7):
    """Takes away loose edges and crumbs of a few points, the small faces of edges with a wrong winding."""
    small = np.zeros(len(ob.data.vertices), bool)
    for isl in islands(ob.data):
        small[isl] = len(isl) < crumb
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if small[v.index]], context='VERTS')
    bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    odd = [e for e in bm.edges if len(e.link_loops) > 2 or (len(e.link_loops) == 2 and e.link_loops[0].vert == e.link_loops[1].vert)]
    thin = {min(e.link_faces, key=lambda f: f.calc_area()) for e in odd}
    bmesh.ops.delete(bm, geom=[f for f in thin if f.calc_area() < 2e-4], context='FACES')
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=1e-5)
    bm.to_mesh(ob.data)
    bm.free()


def normals(ob):
    n = np.zeros(len(ob.data.vertices) * 3, np.float32)
    ob.data.vertices.foreach_get('normal', n)
    return n.reshape(-1, 3).astype(np.float64)


def load_mask(me):
    a = me.attributes['mask']
    out = np.zeros(len(a.data) * 4, np.float32)
    a.data.foreach_get('color', out)
    return out.reshape(-1, 4)


def islands(me):
    """Lists of the points of each connected piece."""
    n = len(me.vertices)
    e = np.zeros(len(me.edges) * 2, np.int32)
    me.edges.foreach_get('vertices', e)
    e = e.reshape(-1, 2)
    lab = np.arange(n)
    while True:
        new = lab.copy()
        np.minimum.at(new, e[:, 0], lab[e[:, 1]])
        np.minimum.at(new, e[:, 1], lab[e[:, 0]])
        new = new[new]
        if (new == lab).all():
            break
        lab = new
    return [np.nonzero(lab == k)[0] for k in np.unique(lab)]
