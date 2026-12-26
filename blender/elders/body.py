"""The body of an old person: an MPFB human of age 1.0 on the bones of the player bodies, with a bent back, and the tools
that make clothes, headwear, boots and hair for it. The order: shape the coarse meshes, `refine`, fold the fine ones."""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import build_chars as C
from zombies import noise as N, quat as Q
from zombies.glb import Glb
from zombies.human import Skeleton, create, get_co, get_weights, log, set_co, set_weights, warp
from zombies.stage import Stage, normals

ROOT = C.ROOT
CACHE = os.path.join(ROOT, 'data', 'glb', 'elders')         # stages of the build, not in git
PUB = os.path.join(ROOT, 'web', 'public')
X, Y, Z = np.eye(3)
up = lambda p: np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1)    # glTF -> Blender


class Base:
    """The published body file without its compression: rest places of the bones, clips, the vest."""

    def __init__(self, body):
        self.path = os.path.join(CACHE, f'base_{body}.glb')
        self.g = g = Glb(self.path)
        node = {n.get('name'): i for i, n in enumerate(g.nodes)}
        self.node = node
        self.joints = [g.nodes[i]['name'] for i in g.j['skins'][0]['joints']]
        _, T = g.world()
        self.head = {b: T[node[b]][0] for b in self.joints}
        self.ibm = g.array(g.j['skins'][0]['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)

    def mesh(self, name):
        """[(points, triangles, joints, weights)] of a node, Blender axes."""
        out = []
        for p in self.g.j['meshes'][self.g.nodes[self.node[name]]['mesh']]['primitives']:
            a = p['attributes']
            w = self.g.array(a['WEIGHTS_0']).astype(float)
            out.append((up(self.g.array(a['POSITION']).astype(float)), self.g.array(p['indices']).reshape(-1, 3).astype(int),
                        self.g.array(a['JOINTS_0']).astype(int), w / w.sum(1, keepdims=True)))
        return out

    def tree(self, name):
        ps, fs, n = [], [], 0
        for p, f, _, _ in self.mesh(name):
            ps.append(p)
            fs.append(f + n)
            n += len(p)
        return BVHTree.FromPolygons(np.concatenate(ps).tolist(), np.concatenate(fs).tolist())


def rig_of(body, base):
    """The skeleton of build_chars.py with the bone heads of the published file."""
    path = os.path.join(CACHE, f'rig_{body}.json')
    if not os.path.exists(path):
        C.clear_scene()
        skel, _, _, _ = create(C.BODIES[body])
        d = np.array([base.head[b] - skel.head[b] for b in skel.bones])
        off = np.median(d, 0)
        log('rig', body, 'shift', off.round(4), 'largest difference mm', round(np.abs(d - off).max() * 1000, 2))
        assert np.abs(d - off).max() < .004
        for b in skel.bones:
            skel.tail[b] = skel.tail[b] + base.head[b] - skel.head[b]
            skel.head[b] = base.head[b]
        skel.dump(path)
    return Skeleton.load(path)


class Elder(Stage):
    def __init__(self, look):
        self.look = look
        self.cfg = cfg = {**C.BODIES[look['body']], **look.get('macro', {})}
        self.S = cfg['size']
        self.base = Base(look['body'])
        self.rig = rig_of(look['body'], self.base)
        C.clear_scene()
        skel, self.parts, self.files, _ = create(cfg, look)
        self.bones = skel.bones
        self.kind = {k: k if k in ('eyes', 'teeth', 'tongue') else 'skin' if k == 'body' else 'shoes' for k in self.parts}
        maps = skel.onto(self.rig)
        for ob in self.parts.values():
            W = get_weights(ob, self.bones)
            set_co(ob, warp(get_co(ob), W, self.bones, maps))
        self.H, self.T = self.rig.head, self.rig.tail
        self.marks, self.fine, self.hair = [], False, []
        self.show = {k: k not in ('teeth', 'tongue') for k in self.parts}
        self.hide = {}                  # part -> fn(points) -> True where another part covers it
        self.bend(**look.get('bend', {}))
        co = get_co(self.parts['body'])
        self.nbase = len(co)
        e = get_co(self.parts['eyes'])
        self.eye = {s: (e[e[:, 0] * k > 0].min(0) + e[e[:, 0] * k > 0].max(0)) / 2 for s, k in (('l', 1), ('r', -1))}
        self.er = float(np.ptp(e[e[:, 0] > 0][:, 0])) / 2
        # places of the MakeHuman base mesh on the middle line: tip of the nose, lips (upper, slit), under the chin
        self.nose, self.chin = co[5054], co[5296]
        self.lips = np.array([0, co[466][1], co[474][2]])
        self.vest = self.base.tree('vest')

    # ---- the posture: the clips are those of all players, so the shape bends, not the bones
    def bend(self, hump=.020, head=(.030, .016), belly=.0, drop=.010):
        """A round upper back, the head pushed ahead and down, hanging shoulders, a soft belly."""
        s = self.S / 1.77
        H = self.H
        c = H['spine_03'] + (0, .10 * s, .06 * s)

        def fn(co, part):
            w = {k: self.weight(part, k) for k in ('head', 'neck', 'spine_03', 'clavicle', 'upperarm', 'spine_01', 'pelvis')}
            up_ = N.step(H['spine_03'][2] - .02 * s, H['neck_01'][2] + .01 * s, co[:, 2])
            k = w['head'] + w['neck'] * np.clip(.35 + .65 * N.step(H['neck_01'][2], H['head'][2], co[:, 2]), 0, 1) + .22 * up_ * (w['spine_03'] + w['clavicle'])
            k = np.clip(k, 0, 1)
            out = co.copy()
            out[:, 1] -= head[0] * s * k
            out[:, 2] -= head[1] * s * k
            d = (co - c) / (np.array([.15, .10, .13]) * s)
            g = np.exp(-(d ** 2).sum(1)) * (w['spine_03'] + w['clavicle'] + .5 * w['neck'])
            out[:, 1] += hump * s * g
            out[:, 2] -= drop * s * np.clip(np.abs(co[:, 0]) / (.18 * s), 0, 1) ** 2 * w['clavicle']
            b = H['spine_01'] + (0, -.10 * s, .0)
            e = np.exp(-(((co - b) / (np.array([.13, .12, .12]) * s)) ** 2).sum(1)) * np.clip(self.weight(part, 'spine', 'pelvis'), 0, 1)
            out[:, 1] -= belly * s * e
            return out
        self.shape(fn)

    # ---- trees and measures
    def tree_of(self, *names):
        ps, fs, n = [], [], 0
        for k in names:
            co = self.co[k] if self.fine else get_co(self.parts[k])
            ps.append(co)
            fs += [tuple(i + n for i in p.vertices) for p in self.parts[k].data.polygons]
            n += len(co)
        return BVHTree.FromPolygons(np.concatenate(ps).tolist(), fs)

    @staticmethod
    def hull(points):
        bm = bmesh.new()
        for p in points:
            bm.verts.new(p)
        r = bmesh.ops.convex_hull(bm, input=bm.verts[:])
        bmesh.ops.delete(bm, geom=[g for g in r['geom_interior'] if isinstance(g, bmesh.types.BMVert)], context='VERTS')
        t = BVHTree.FromBMesh(bm)
        bm.free()
        return t

    @staticmethod
    def far(tree, o, d):
        """The distance of the last surface from the point `o` in the direction `d` (0 = none)."""
        hit = tree.ray_cast(Vector(o + d * .6), Vector(-d), .6)
        return .6 - hit[3] if hit[0] is not None else 0.0

    def support(self, pts, cz, n=72):
        """{height: largest reach for n directions} of a point cloud about the axis (0, cz(z))."""
        a = np.arange(n) / n * 2 * np.pi
        D = np.stack([np.cos(a), np.sin(a)], 1)

        def at(z, half=.014):
            q = pts[np.abs(pts[:, 2] - z) < half][:, :2]
            if len(q) < 4:
                return np.zeros(n)
            r = ((q - (0, cz)) @ D.T).max(0)
            return r
        return at

    def clamp_vest(self, co, w):
        """Cloth stays under the plate carrier of the game: points of the trunk that would come through it go in."""
        s, H = self.S, self.H
        cy = H['spine_02'][1]
        out = co.copy()
        for i in np.nonzero((w > .35) & (co[:, 2] > .575 * s) & (co[:, 2] < .785 * s))[0]:
            o = np.array([0, cy, co[i, 2]])
            d = co[i] - o
            r = np.linalg.norm(d)
            hit = self.vest.ray_cast(Vector(o), Vector(d / r), .5)
            if hit[0] is not None and r > hit[3] - .004:
                out[i] = o + d / r * max(hit[3] - .004, .03)
        for i in np.nonzero((w > .2) & (co[:, 2] >= .755 * s) & (np.abs(np.abs(co[:, 0]) - .09) < .042))[0]:
            o = np.array([np.clip(co[i, 0], -.114, .114), cy, .74 * s])
            o[0] = np.sign(o[0]) * np.clip(abs(o[0]), .067, .113)
            d = co[i] - o
            d[0] = 0
            r = np.linalg.norm(d)
            hit = self.vest.ray_cast(Vector(o), Vector(d / r), .5)
            if hit[0] is not None and r > hit[3] - .003:
                k = o + d / r * (hit[3] - .003)
                out[i, 1:] = k[1:]
        return out

    # ---- clothes from the body
    def shell(self, name, keep, cuts=(), ease=.012, trunk=.8, smooth=6, kind='cloth', skirt=None, rim=.025, limit=True, fill=0, over=(), box=.8):
        """A garment from the skin: the faces whose points are in `keep`(co, W), cut clean by the planes `cuts` =
        (point, normal out, test(co)), pushed out by `ease` (m or fn), draped over the hollows of the trunk. `skirt` =
        dict(z1, flare, ease, pleats): goes on from the cut at the hips as one tube."""
        src = self.parts['body']
        bm = bmesh.new()
        bm.from_mesh(src.data)
        bm.verts.ensure_lookup_table()
        co = get_co(src)[:]
        W = get_weights(src, self.bones)
        ok = keep(co, lambda *n: sum(W[:, i] for i, b in enumerate(self.bones) if b.startswith(n)))
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not all(ok[v.index] for v in f.verts)], context='FACES')
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        for p, n, test in cuts:
            f = [f for f in bm.faces if test(np.array(f.calc_center_median()))]
            geom = list({v for x in f for v in x.verts}) + list({e for x in f for e in x.edges}) + f
            bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=Vector(p), plane_no=Vector(n), clear_outer=True)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        for g in src.vertex_groups:
            ob.vertex_groups.new(name=g.name)
        bpy.context.scene.collection.objects.link(ob)
        co = get_co(ob)
        W = get_weights(ob, self.bones)
        wt = lambda *n: sum(W[:, i] for i, b in enumerate(self.bones) if b.startswith(n))
        # hands and heads give no weight to a cloth: a cuff follows the forearm
        for s in 'lr':
            hand = [i for i, b in enumerate(self.bones) if b.endswith('_' + s) and b.startswith(('hand', 'thumb', 'index', 'middle', 'ring', 'pinky'))]
            lo = self.bones.index('lowerarm_' + s)
            W[:, lo] += W[:, hand].sum(1)
            W[:, hand] = 0
        nr = normals(ob)
        e = np.zeros(len(me.edges) * 2, np.int32)
        me.edges.foreach_get('vertices', e)
        e = e.reshape(-1, 2)
        cnt = np.zeros(len(me.edges), int)
        key = {tuple(sorted(x)): i for i, x in enumerate(e.tolist())}
        for p in me.polygons:
            for a, b in p.edge_keys:
                cnt[key[(a, b) if a < b else (b, a)]] += 1
        be = e[cnt == 1]
        edge = np.zeros(len(co), bool)
        edge[be.ravel()] = True

        def lap(p):
            q, c = np.zeros_like(p), np.zeros(len(p))
            for es, on in ((e, ~edge), (be, edge)):
                a, b = np.zeros_like(p), np.zeros(len(p))
                np.add.at(a, es[:, 0], p[es[:, 1]])
                np.add.at(a, es[:, 1], p[es[:, 0]])
                np.add.at(b, es.ravel(), 1)
                q[on], c[on] = a[on], b[on]
            c = np.maximum(c, 1)
            return q / c[:, None]
        ez = ease(co) if callable(ease) else np.full(len(co), float(ease))
        nn = nr
        for _ in range(4):
            nn = Q.unit(nn * .4 + lap(nn))
        p = co + nn * ez[:, None]
        for _ in range(fill):           # cloth goes straight over a hollow
            d = ((lap(p) - p) * nn).sum(1)
            p = p + nn * np.clip(d, 0, None)[:, None] * (~edge)[:, None]
        tw = np.clip(wt('spine', 'pelvis') + .4 * wt('clavicle'), 0, 1)
        cy = self.H['spine_02'][1]
        if trunk:
            tp = p[(wt('spine', 'pelvis') > .55)]
            zs = np.arange(tp[:, 2].min(), tp[:, 2].max() + .01, .012)
            sup = self.support(tp, cy)
            R = np.array([sup(z) for z in zs])
            R = C.smooth_circ(R, 2)
            # cloth hangs from the chest to the hips: straight over the waist
            env = R.copy()
            for i in range(len(zs)):
                for h in range(4, 26, 3):
                    a, b = max(i - h, 0), min(i + h, len(zs) - 1)
                    env[i] = np.maximum(env[i], (R[a] * (b - i) + R[b] * (i - a)) / max(b - a, 1))
            R = R + (env - R) * box
            R[1:-1] = (R[:-2] + 2 * R[1:-1] + R[2:]) / 4
            a = np.arctan2(p[:, 1] - cy, p[:, 0]) % (2 * np.pi) / (2 * np.pi) * R.shape[1]
            i = np.clip(np.searchsorted(zs, p[:, 2]), 0, len(zs) - 1)
            j = a.astype(int) % R.shape[1]
            g = a - np.floor(a)
            want = R[i, j] * (1 - g) + R[i, (j + 1) % R.shape[1]] * g
            r = np.linalg.norm(p[:, :2] - (0, cy), axis=1)
            k = trunk * N.step(.35, .8, tw) * N.step(.835 * self.S, .765 * self.S, p[:, 2])
            f = 1 + np.clip(want / np.maximum(r, 1e-4) - 1, 0, 1) * k
            p[:, :2] = (p[:, :2] - (0, cy)) * f[:, None] + (0, cy)
        skin = self.tree_of('body', *over)

        def push(p, k):
            q = p.copy()
            for i, x in enumerate(p):
                h, n, _, d = skin.find_nearest(Vector(x), .08)
                if h is None:
                    continue
                n = np.array(n)
                g = (x - np.array(h)) @ n
                if g < ez[i] * k:
                    q[i] = x + n * (ez[i] * k - g)
            return q
        for r in range(3):
            for _ in range(max(1, smooth // 3)):
                p = p * .5 + lap(p) * .5
            p = push(p, .75)
            if limit:
                p = self.clamp_vest(p, tw)
        set_co(ob, p)
        set_weights(ob, W, self.bones)
        if skirt:
            self.skirt(ob, W, **skirt)
        self.finish(name, ob, kind)
        if rim:
            self.rims(ob, rim)
        return ob

    def finish(self, name, ob, kind):
        self.parts[name], self.kind[name], self.show[name] = ob, kind, True
        self.files.setdefault(name, (None, None))
        for u in list(ob.data.uv_layers)[1:]:
            ob.data.uv_layers.remove(u)
        ob.data.shade_smooth()

    def skirt(self, ob, W, z0, z1, flare=.12, ease=.02, pleats=0, amp=.0, rows=12, stiff=.55):
        """Tube of cloth from the lower edge of `ob` (at the height z0) to z1."""
        cy = self.H['spine_02'][1]
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        uvl = bm.loops.layers.uv[0]
        loop = [v for v in bm.verts if v.is_boundary and abs(v.co.z - z0) < .035]
        ang = lambda v: math.atan2(v.co.y - cy, v.co.x)
        loop.sort(key=ang)
        zm = np.mean([v.co.z for v in loop])
        a = np.array([ang(v) for v in loop])
        r0 = np.array([math.hypot(v.co.x, v.co.y - cy) for v in loop])
        z_0 = np.array([v.co.z for v in loop])
        body = get_co(self.parts['body'])
        Wb = get_weights(self.parts['body'], self.bones)
        legs = body[sum(Wb[:, i] for i, b in enumerate(self.bones) if b.startswith(('thigh', 'calf', 'pelvis'))) > .5]
        sup = self.support(legs, cy)
        n = len(loop)
        aa = (a % (2 * np.pi)) / (2 * np.pi) * 72
        # the trunk widens towards the edge: no step where the tube starts
        def reach(z, r):
            q = C.smooth_circ(sup(float(z)), 3)
            j = aa.astype(int) % 72
            g = aa - np.floor(aa)
            return np.maximum(r, q[j] * (1 - g) + q[(j + 1) % 72] * g + ease)
        want = np.maximum(reach(zm - .02, r0), reach(zm - .05, r0))
        for _ in range(3):
            want = (np.roll(want, 1) + 2 * want + np.roll(want, -1)) / 4
        f = want / r0
        tr = W[:, [i for i, b in enumerate(self.bones) if b.startswith(('pelvis', 'spine', 'thigh'))]].sum(1)
        for v in bm.verts:
            t = tr[v.index] * N.step(zm + .15, zm + .005, v.co.z) if tr[v.index] > .5 else 0
            if t > 0:
                k = 1 + (np.interp(ang(v), a, f, period=2 * np.pi) - 1) * t
                v.co.x *= k
                v.co.y = cy + (v.co.y - cy) * k
        r0 = np.array([math.hypot(v.co.x, v.co.y - cy) for v in loop])
        prev, r = loop, r0
        zs = np.linspace(0, 1, rows + 1)[1:]
        last = r0
        for k in zs:
            z = z_0 + (z1 - z_0) * k
            down = zm - (zm + (z1 - zm) * k)
            s = C.smooth_circ(sup(float(z.mean())), 3)
            j = aa.astype(int) % 72
            g = aa - np.floor(aa)
            leg = s[j] * (1 - g) + s[(j + 1) % 72] * g + ease
            r = np.maximum(r0 + flare * down, leg)
            r = np.maximum(r, last * .99)
            last = r
            for _ in range(2):
                r = (np.roll(r, 1) + 2 * r + np.roll(r, -1)) / 4
            rr = r + amp * np.sin(a * pleats + 1.3 * np.sin(2 * a)) * N.step(0, .35, k) if pleats else r
            row = [bm.verts.new((rr[i] * math.cos(a[i]), cy + rr[i] * math.sin(a[i]), z[i])) for i in range(n)]
            for i in range(n):
                i2 = (i + 1) % n
                f = bm.faces.new((prev[i], row[i], row[i2], prev[i2]))
                f.smooth = True
                for l in f.loops:
                    q = i if l.vert in (prev[i], row[i]) else i + 1
                    l[uvl].uv = (3 + q / n * 2 * np.pi * .2, l.vert.co.z)
            prev = row
        old = len(ob.data.vertices)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        bm.to_mesh(ob.data)
        bm.free()
        # the front of a skirt goes with the thighs, its top with the hips
        co = get_co(ob)
        ix = self.bones.index
        W2 = np.zeros((len(co), len(self.bones)))
        W2[:old] = W
        q = co[old:]
        dz = zm - q[:, 2]
        side = N.step(-.13, .13, q[:, 0])
        hip = N.step(.20, .0, dz) * stiff + .10 * stiff / .55
        knee = N.step(self.H['calf_l'][2] + .05, self.H['calf_l'][2] - .10, q[:, 2]) * .55
        top = np.array([W[(np.abs(np.angle(np.exp(1j * (np.arctan2(co[:old, 1] - cy, co[:old, 0]) - t)))) < .25) & (co[:old, 2] < zm + .02)].mean(0) for t in a])
        T = np.tile(top, (rows, 1))
        S = np.zeros_like(T)
        S[:, ix('pelvis')] = hip
        for s, w in (('l', side), ('r', 1 - side)):
            S[:, ix('thigh_' + s)] = (1 - hip) * w * (1 - knee)
            S[:, ix('calf_' + s)] = (1 - hip) * w * knee
        k = N.step(0, .08, dz)[:, None]
        W2[old:] = T * (1 - k) + S * k
        set_weights(ob, W2 / W2.sum(1, keepdims=True), self.bones)

    def rims(self, ob, depth):
        """The open edges turn in: the cloth has a thickness and no paper edge."""
        W = get_weights(ob, self.bones)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        lay = bm.verts.layers.int.new('src')
        for v in bm.verts:
            v[lay] = v.index
        way = {}                # point of the edge -> (normal of the cloth, direction from the edge into it)
        for e in [e for e in bm.edges if e.is_boundary]:
            f = e.link_faces[0]
            t = (e.verts[1].co - e.verts[0].co).normalized()
            d = f.calc_center_median() - (e.verts[0].co + e.verts[1].co) / 2
            d = (d - t * d.dot(t)).normalized()
            for v in e.verts:
                n0, d0 = way.get(v, (Vector(), Vector()))
                way[v] = n0 + f.normal, d0 + d
        way = {v: (n.normalized(), d.normalized()) for v, (n, d) in way.items()}
        for inn, back in ((.004, .0), (.003, depth)):       # through the thickness, then up inside
            r = bmesh.ops.extrude_edge_only(bm, edges=[e for e in bm.edges if e.is_boundary])['geom']
            new = {}
            for v in [g for g in r if isinstance(g, bmesh.types.BMVert)]:
                o = next(e.other_vert(v) for e in v.link_edges if e.other_vert(v) in way)
                n, d = new[v] = way[o]
                v.co = o.co - n * inn + d * back
                v[lay] = o[lay]
            way = new
            for g in r:
                if isinstance(g, bmesh.types.BMFace):
                    g.smooth = True
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        idx = [v[lay] for v in bm.verts]
        bm.verts.layers.int.remove(lay)
        bm.to_mesh(ob.data)
        bm.free()
        set_weights(ob, W[idx], self.bones)
        # the winding: the outer side looks away from the body
        co, nr = get_co(ob), normals(ob)
        c = co.mean(0)
        if ((co - c) * nr).sum(1)[:len(W)].mean() < 0:
            ob.data.flip_normals()

    def apron(self, name, part, z0, z1, half):
        """A cloth on the front of the skirt `part` from z0 to z1, `half` radians to each side."""
        cy = self.H['spine_02'][1]
        tree = self.tree_of(part)
        J, K = 22, 15
        P = []
        for z in np.linspace(z0, z1, K):
            row = []
            for a in np.linspace(-half, half, J):
                d = np.array([math.sin(a), -math.cos(a), 0])
                o = np.array([0, cy, z])
                h = self.far(tree, o, d)
                row.append(o + d * (h + .009 + .0015 * math.sin(a * 11)))
            P.append(row)
        P = np.array(P)
        P[1:-1] = (P[:-2] + 2 * P[1:-1] + P[2:]) / 4
        W = self.near_weights(P.reshape(-1, 3), part, 4)
        self.grid(name, 'cloth', P, W)
        self.fix_winding(name, None)

    def fix_winding(self, name, c):
        """The outer side of an open sheet looks away from the body."""
        ob = self.parts[name]
        co, nr = get_co(ob), normals(ob)
        c = np.array([0, self.H['spine_02'][1], 0]) if c is None else c
        d = (co - c) * (1, 1, 0)
        if (Q.unit(d) * nr).sum(1).mean() < 0:
            ob.data.flip_normals()

    def marks_of_face(self):
        mid = (self.eye['l'] + self.eye['r']) / 2
        return dict(mid=mid.tolist(), nose=float(self.nose[2] - mid[2]), lips=float(self.lips[2] - mid[2]), seed=self.look['seed'])

    def grid(self, name, kind, P, weights, close_u=False, uv=None, cap=False, flip=False):
        """A sheet from the points P[row][column]; `uv` = the same shape, metres; `cap`: closes the last row."""
        P = np.asarray(P, float)
        K, J = P.shape[:2]
        jr = J if close_u else J - 1
        fs, us = [], []
        if uv is None:
            du = np.linalg.norm(np.diff(P, axis=1), axis=2).mean(0)
            dv = np.linalg.norm(np.diff(P, axis=0), axis=2).mean(1)
            u, v = np.r_[0, np.cumsum(du)], np.r_[0, np.cumsum(dv)]
            u = np.r_[u, u[-1] + du.mean()]
        for k in range(K - 1):
            for j in range(jr):
                j2 = (j + 1) % J
                q = [(k, j, j), (k, j2, j + 1), (k + 1, j2, j + 1), (k + 1, j, j)]
                if flip:
                    q = q[::-1]
                fs.append([a * J + b for a, b, _ in q])
                us += [(u[c], v[a]) if uv is None else tuple(uv[a][min(c, J - 1)]) for a, b, c in q]
        vs = P.reshape(-1, 3)
        if cap:
            vs = np.concatenate([vs, vs[-J:].mean(0)[None]])
            for j in range(jr):
                j2 = (j + 1) % J
                q = [(K - 1) * J + j, (K - 1) * J + j2, len(vs) - 1]
                w = [(u[j], v[-1]), (u[j + 1], v[-1]), ((u[j] + u[j + 1]) / 2, v[-1] + .02)]
                fs.append(q[::-1] if flip else q)
                us += w[::-1] if flip else w
        return self.piece(name, kind, vs, fs, us, weights)

    def piece(self, name, kind, vs, fs, us, weights):
        """A mesh with its own UV; it joins the part `name` if that is there."""
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in vs], [], [tuple(f) for f in fs])
        lay = me.uv_layers.new(name='UVMap')
        lay.data.foreach_set('uv', np.array(us, np.float32).ravel())
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        co = np.array(vs, float)
        if isinstance(weights, dict):
            W = np.zeros((len(co), len(self.bones)))
            for b, w in weights.items():
                W[:, self.bones.index(b)] = w
        elif isinstance(weights, str):
            W = self.near_weights(co, weights)
        else:
            W = weights
        set_weights(ob, W, self.bones)
        me.shade_smooth()
        if name in self.parts:
            C.activate([self.parts[name], ob], self.parts[name])
            bpy.ops.object.join()
            ob = self.parts[name]
        self.finish(name, ob, kind)
        return ob

    def solid(self, name, kind, hulls, weights, voxel=.006, smooth=8, floor=None, fn=None):
        """One soft body from the hulls of point clouds (boots, a bun): voxels, then smooth."""
        bm = bmesh.new()
        for pts in hulls:
            vs = [bm.verts.new(p) for p in pts]
            r = bmesh.ops.convex_hull(bm, input=vs)
            bmesh.ops.delete(bm, geom=[g for g in r['geom_interior'] if isinstance(g, bmesh.types.BMVert)], context='VERTS')
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        C.activate([ob])
        m = ob.modifiers.new('r', 'REMESH')
        m.mode, m.voxel_size, m.use_smooth_shade = 'VOXEL', voxel, True
        bpy.ops.object.modifier_apply(modifier=m.name)
        m = ob.modifiers.new('s', 'SMOOTH')
        m.factor, m.iterations = .5, smooth
        bpy.ops.object.modifier_apply(modifier=m.name)
        co = get_co(ob)
        if fn:
            co = fn(co)
        if floor is not None:
            co[:, 2] = np.maximum(co[:, 2], floor)
        set_co(ob, co)
        C.activate([ob])
        m = ob.modifiers.new('d', 'DECIMATE')
        m.ratio = min(1, 4000 / max(C.tri_count(ob), 1))
        bpy.ops.object.modifier_apply(modifier=m.name)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.smart_project(angle_limit=math.radians(80), island_margin=.01)
        bpy.ops.object.mode_set(mode='OBJECT')
        co = get_co(ob)
        W = self.near_weights(co) if isinstance(weights, str) else None
        if W is None:
            W = np.zeros((len(co), len(self.bones)))
            for b, w in weights.items():
                W[:, self.bones.index(b)] = w
        ob.vertex_groups.clear()
        set_weights(ob, W, self.bones)
        if name in self.parts:
            C.activate([self.parts[name], ob], self.parts[name])
            bpy.ops.object.join()
            ob = self.parts[name]
        self.finish(name, ob, kind)
        return ob

    def boots(self, name, top, thick=.012, sole=.0, toe=.010, wide=1.0, shaft=.014, heel=0.0):
        """High boots round the feet: hulls of the foot, the ankle and slices of the shin."""
        co, nr = get_co(self.parts['body']), normals(self.parts['body'])
        for s in 'lr':
            w = self.weight('body', f'foot_{s}', f'ball_{s}', f'calf_{s}')
            on = w > .5
            an = self.H['foot_' + s]
            p, n = co[on], nr[on]
            q = p + n * thick
            foot = q[p[:, 2] < an[2] * .92]
            foot = np.concatenate([foot, foot * (1, 1, 0)])
            f = foot[:, 1] < an[1] - .10
            foot[f, 1] -= toe
            foot[:, 0] = an[0] + (foot[:, 0] - an[0]) * wide
            hulls = [foot]
            # the shaft: smooth rings, a hull between each two
            zs = np.r_[an[2] * .40, an[2] * .75, np.linspace(an[2] * 1.1, top, 8)]
            ang = np.arange(28) / 28 * 2 * np.pi
            D = np.stack([np.cos(ang), np.sin(ang)], 1)
            cs, rs = [], []
            for z in zs:
                g = p[(np.abs(p[:, 2] - z) < .016) & (p[:, 1] > an[1] - (.045 if z < an[2] * 1.05 else .2))][:, :2]
                c = (g.min(0) + g.max(0)) / 2
                cs.append(c)
                rs.append(((g - c) @ D.T).max(0))
            cs, rs = np.array(cs), np.array(rs)
            for _ in range(3):
                cs[1:-1] = (cs[:-2] + 2 * cs[1:-1] + cs[2:]) / 4
                rs[1:-1] = np.maximum(rs[1:-1], (rs[:-2] + 2 * rs[1:-1] + rs[2:]) / 4)
            rs = rs + shaft
            R3 = [np.c_[c + D * q[:, None], np.full(28, z)] for c, q, z in zip(cs, rs, zs)]
            hulls += [np.concatenate(x) for x in zip(R3, R3[1:])]
            self.solid(name, 'boots', hulls, 'skin', .0055, 7, 0.0)

    # ---- fine
    def refine(self, want=60000):
        for k, ob in self.parts.items():
            kd = self.kind[k]
            if not self.show[k]:
                continue
            n = len(ob.data.vertices)
            lv = 2 if kd == 'skin' else 0 if kd == 'eyes' else 1 if kd in ('boots', 'shoes') else int(np.clip(round(math.log(want / n, 4)), 1, 3))
            if lv:
                C.activate([ob])
                m = ob.modifiers.new('s', 'SUBSURF')
                m.levels = m.render_levels = lv
                m.uv_smooth = 'NONE'
                m.boundary_smooth = 'PRESERVE_CORNERS'
                bpy.ops.object.modifier_apply(modifier=m.name)
        self.fine = True
        self.co, self.nr, self.m, self.W = {}, {}, {}, {}
        for k in self.parts:
            self.fetch(k)

    def crease(self, part, amp=.004, seed=0, elbow=.006, knee=.0, freq=(9, 9, 5), hang=0.0):
        """Folds: soft ones everywhere, rings at the elbows and knees."""
        co, nr = self.co[part], self.nr[part]
        d = amp * N.fbm(co, freq, seed, 3)
        for s in 'lr':
            for b, c, a in (('upperarm_', 'lowerarm_', elbow), ('thigh_', 'calf_', knee), ('lowerarm_', 'hand_', elbow * .8), ('calf_', 'foot_', knee * .9)):
                if not a:
                    continue
                j, o = self.H[c + s], self.H[b + s]
                ax = Q.unit(j - o)
                t = (co - j) @ ax
                w = np.clip(self.weight(part, b + s, c + s), 0, 1)
                k = np.exp(-((t + .01) / .075) ** 2) * w
                if part == 'trousers' and 'jacket' in self.parts:      # tucked into high boots
                    k = k * N.step(.25 * self.S, .31 * self.S, co[:, 2])
                ph = t * 150 + 2.4 * N.fbm(co, 14, seed + 5, 2) + 5 * N.value(co, 7, seed + 6)
                d += a * k * (np.sin(ph) * .55 + .3 * N.fbm(co, 28, seed + 7, 2))
        if hang:
            an = np.arctan2(co[:, 0], -(co[:, 1] - self.H['spine_02'][1]))
            low = N.step(self.H['pelvis'][2] + .05, self.H['pelvis'][2] - .30, co[:, 2])
            d += hang * low * N.fbm(np.stack([np.cos(an) * 4, np.sin(an) * 4, co[:, 2] * 1.2], 1), 1.0, seed + 8, 3)
        self.co[part] = co + nr * d[:, None]
        self.push(part)

    # ---- hair cards
    def cards(self, count, where, flow, length, width=.012, seed=0, seg=4, strip=(0,), lift=.002, curl=.0, stiff=.6, gap=.004, on='body', taper=.6, weights=None, outer=.5, hug=None):
        """Ribbons of hair: roots where(co, normal) (0 .. 1 = the chance), the direction flow(co, normal), `strip` = the columns
        of the hair texture. They bend down and stay `lift` over the surface."""
        rng = np.random.default_rng(seed)
        co, nr = self.co[on], self.nr[on]
        p = np.asarray(where(co, nr), float)
        ok = np.nonzero(p > rng.random(len(p)) * .999 + .001)[0]
        rng.shuffle(ok)
        pick, pts = [], np.zeros((0, 3))
        for i in ok:
            if len(pts) and (((pts - co[i]) ** 2).sum(1) < gap ** 2).any():
                continue
            pick.append(i)
            pts = np.concatenate([pts, co[i][None]])
            if len(pick) == count:
                break
        tree = self.tree_of(on)
        F = np.asarray(flow(co[pick], nr[pick]), float)
        Ln = length(co[pick]) if callable(length) else np.full(len(pick), length)
        head = self.H['head'] + (0, -.02, .08)
        V, NN, U, FF, WW = [], [], [], [], []
        w0 = self.W[on]
        for c, i in enumerate(pick):
            L = Ln[c] * (.75 + .5 * rng.random())
            n = nr[i]
            d = Q.unit(F[c] + rng.normal(0, .13, 3))
            q = co[i] - n * .0015
            path, ns = [q], [n]
            for s in range(seg):
                d = Q.unit(d + np.array([0, 0, -1]) * (1 - stiff) * .5 + rng.normal(0, curl, 3))
                q = q + d * L / seg
                hit, m, _, _ = tree.find_nearest(Vector(q))
                m = np.array(m)
                g = (q - np.array(hit)) @ m
                if g < lift * (1 + s * .3):
                    q = q + m * (lift * (1 + s * .3) - g)
                elif hug and g > hug:            # combed hair does not stand off
                    q = q - m * (g - hug)
                path.append(q)
                ns.append(m)
            path, ns = np.array(path), np.array(ns)
            t = Q.unit(np.gradient(path, axis=0))
            b = len(V)
            col = int(rng.choice(strip))
            fl = rng.random() < .5
            tw = rng.normal(0, .25)
            for s in range(seg + 1):
                sd = Q.unit(np.cross(t[s], ns[s]) + ns[s] * tw)
                w = width * (1 - taper * (s / seg) ** 2) * .5 * (.8 + .4 * rng.random() if s == 0 else 1)
                for k in (-1, 1):
                    V.append(path[s] + sd * w * k)
                    NN.append(Q.unit(ns[s] * (1 - outer) + Q.unit(path[s] - head) * outer + sd * k * .25))
                    x = (k + 1) / 2
                    U.append(((col + .02 + .96 * (1 - x if fl else x)) / 4, s / seg * .98 + .01))
                    WW.append(w0[i] if weights is None else weights)
            for s in range(seg):
                a = b + 2 * s
                FF += [(a, a + 1, a + 3), (a, a + 3, a + 2)]
        self.hair.append(dict(p=np.array(V), n=np.array(NN), uv=np.array(U), f=np.array(FF, int), w=np.array(WW)))
        log(self.look['id'], 'cards', len(pick), 'of', count)

    def covered(self, ray=.07, ring=5):
        """Points of the skin that the clothes hide, without a strip at their edges."""
        co, nr = self.co['body'], self.nr['body']
        hid = np.zeros(len(co), bool)
        tree = self.tree_of(*[k for k in self.parts if self.show[k] and self.kind[k] not in ('skin', 'eyes')])
        for i in range(len(co)):
            hid[i] = tree.ray_cast(Vector(co[i] - nr[i] * .002), Vector(nr[i]), ray)[0] is not None
        me = self.parts['body'].data
        e = np.zeros(len(me.edges) * 2, np.int32)
        me.edges.foreach_get('vertices', e)
        e = e.reshape(-1, 2)
        for _ in range(ring):
            bad = ~hid
            edge = bad[e[:, 0]] | bad[e[:, 1]]
            hid[e[edge].ravel()] = False
        for fn in self.hide.get('body', ()):
            hid |= fn(co)
        return hid
