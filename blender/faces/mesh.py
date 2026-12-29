"""Makes the head, the hands and the glasses of a young man in numpy: the shape of heads.json on the published body, the hair as a
part of the skin that stands off the skull, its cards, and one UV layout in which the face has the largest place."""
import json
import math
import os

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from zombies import noise as N

from . import base as B, clothes
from .likeness import camera
from .looks import LOOKS

unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
STRIP = .30                 # the lower part of the atlas: arms, chest, hands, eyes, glasses
HEAD_ISLAND = (.641, .149, .994, .818)


def normals(p, f):
    n = np.zeros_like(p)
    c = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    for k in range(3):
        np.add.at(n, f[:, k], c)
    return unit(n)


def inside(poly, p):
    """True for the points in a closed line."""
    x, y = p[:, 0], p[:, 1]
    odd = np.zeros(len(p), bool)
    for (ax, ay), (bx, by) in zip(poly, np.roll(poly, -1, 0)):
        if ay != by:
            odd ^= ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay) + ax)
    return odd


class Man:
    def __init__(self, i):
        self.id, self.look = i, LOOKS[i]
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'heads.json')) as f:
            d = json.load(f)[i]
        self.body = self.look.get('body', 'm')
        self.cam, self.h = d['camera'], B.Human(self.body)
        raw = self.h.shaped({**d['targets'], **self.look.get('targets', {})})
        self.eyes = B.proxy('low-poly', 'eyes')
        self.place = self.h.place
        body = B.published(self.body)['mesh']('body')
        base = self.place(self.h.raw)[:B.BODY]
        dist, at = cKDTree(body['p']).query(base)
        assert dist.max() < 1e-5
        self.w, self.mask = body['w'][at], body['m'][at]
        self.joints = B.published(self.body)['joints']
        self.p = self.place(raw)[:B.BODY]
        if 'cap' in self.look:                       # under the hair of the published body the skull keeps its shape
            k = N.step(.0, .025, self.p[:, 1] - self.p[5054][1] - .055) * N.step(-.02, .02, self.p[:, 2] - self.p[5054][2] - .02)
            self.p = self.p + (base - self.p) * k[:, None]
        if 'bulk' in self.look:
            self.p = clothes.bulk(self.p, self.w, self.look['bulk'])
        self.rest = self.p.copy()                    # without hair: the paint knows its places
        self.e = self.place(B.fit(self.eyes, raw))
        self.eye = [self.e[self.e[:, 0] * s > 0].mean(0) for s in (-1, 1)]
        self.er = float(np.ptp(self.e[self.e[:, 0] > 0][:, 0])) / 2
        q = self.h.quads
        self.tri = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
        self.n0 = normals(self.p, self.tri)
        z = (self.eye[0][2] + self.eye[1][2]) / 2
        hd = self.p[(self.of('head') > .9) & (np.abs(self.p[:, 2] - z - .03) < .02)]
        self.c = np.array([0, (hd[:, 1].min() + hd[:, 1].max()) / 2, z + .012])
        self.eyepoint = np.array([0, -1.45, z])
        self.uvlayout()
        self.ears = np.zeros(B.BODY, bool)
        for s in (-1, 1):
            e = self.earpts(s)
            mid = (self.p[e].min(0) + self.p[e].max(0)) / 2
            self.ears |= e | ((np.hypot(self.p[:, 1] - mid[1], (self.p[:, 2] - mid[2] + .010) * .65) < .019) & (self.p[:, 0] * s > .03))
        self.scalp()

    def of(self, *names):
        return sum(self.w[:, k] for k, b in enumerate(self.joints) if b.startswith(names))

    def pixel(self, p):
        """Places of points in the portrait."""
        return camera(self.cam, (p - self.h.off) / self.h.k, self.h.up)

    def lift(self, px, off=0.0):
        """Points of the skin of the head behind pixels of the portrait."""
        if not hasattr(self, '_front'):
            fine, nr = self.dense(self.rest, self.tri[(self.of('head')[self.tri] > .5).all(1)], .0016)
            eye = self.eyepoint
            ok = (nr * unit(eye - fine)).sum(1) > .0
            fine, nr = fine[ok], nr[ok]
            self._front = fine, nr, self.pixel(fine)
        f, nr, q = self._front
        out = []
        for x in np.atleast_2d(np.asarray(px, float)):
            d = np.hypot(*(q - x).T)
            k = np.nonzero(d < d.min() + .35)[0]
            k = k[np.argmin(f[k, 1])]
            out.append(f[k] + nr[k] * off)
        return np.array(out)

    def over(self, px):
        """(points, normals) of the head with its hair behind pixels of the portrait: the first surface."""
        if not hasattr(self, '_outer'):
            fine, nr = self.dense(self.p, self.tri[(self.of('head')[self.tri] > .5).all(1)], .002)
            self._outer = fine, nr, self.pixel(fine)
        f, nr, q = self._outer
        k = []
        for x in px:
            d = np.hypot(*(q - x).T)
            on = np.nonzero(d < d.min() + .5)[0]
            k.append(on[np.argmin(f[on, 1])])
        return f[k], nr[k]

    @staticmethod
    def dense(p, f, step, like=None):
        """Points on triangles, `step` m apart, with their normals. `like`: the shape whose sizes count, so that two shapes give the same places."""
        n = normals(p, f)
        a, b, c = (p if like is None else like)[f].transpose(1, 0, 2)
        size = np.maximum(np.linalg.norm(b - a, axis=1), np.maximum(np.linalg.norm(c - a, axis=1), np.linalg.norm(c - b, axis=1)))
        a, b, c = p[f].transpose(1, 0, 2)
        ps, ns = [], []
        lv = np.clip(np.ceil(size / step).astype(int), 1, 14)
        for k in np.unique(lv):
            on = lv == k
            for i in range(k + 1):
                for j in range(k + 1 - i):
                    u, v = (i + .2) / (k + .6), (j + .2) / (k + .6)
                    w = 1 - u - v
                    ps.append(a[on] * w + b[on] * u + c[on] * v)
                    ns.append(n[f[on, 0]] * w + n[f[on, 1]] * u + n[f[on, 2]] * v)
        return np.concatenate(ps), unit(np.concatenate(ns))

    # ---- the hair as a part of the head
    def polar(self, p):
        """(angle round the head in m: 0 = the nose, + = the right side of the picture; height over the eyes along the skull in m)."""
        d = unit(p - self.c)
        a = np.arctan2(d[:, 0], -d[:, 1])
        return np.stack([a * .092, np.arcsin(np.clip(d[:, 2], -1, 1)) * .105], 1)

    def scalp(self):
        L = self.look
        front = self.polar(self.lift(L['line']))
        ear = [self.p[np.nonzero(self.earpts(s))[0]] for s in (-1, 1)]
        back = []
        for s, e in ((1, ear[1]), (-1, ear[0])):
            top = e[np.argmax(e[:, 2])]
            q = self.polar(np.array([[s * .075, top[1] - .022, top[2] - .012], [s * .075, top[1] - .010, top[2] + .004], [s * .07, top[1] + .014, top[2] + .004], [s * .07, top[1] + .036, top[2] - .020],
                                     [s * .058, top[1] + .052, top[2] - .062], [s * .02, self.c[1] + .085, top[2] - .088]]))
            back.append(q)
        # round the head over the back: unrolled, so that the line closes at +pi and -pi
        lim = math.pi * .092
        hi = np.array([[lim, back[0][-1][1]], [lim, 9.], [-lim, 9.], [-lim, back[1][-1][1]]])
        poly = np.concatenate([front, back[0], hi, back[1][::-1]])
        self.poly = poly
        self.ring = poly[:len(front) + len(back[0]) + 1], np.concatenate([back[1][::-1], front[:1]])
        q = self.polar(self.p)
        self.hairy = self.depth(self.p)
        # how thick: from the outline of the portrait at the sides and on the top
        sk = self.p[self.of('head') > .5]
        px = self.pixel(sk)
        mid = np.array([(np.mean([a for a, _ in L['line']])), 30.])
        P, T = [], []
        dirs = unit(px - mid)
        rad = np.hypot(*(px - mid).T)
        for o in np.array(L['outline'], float):
            d = unit((o - mid)[None])[0]
            near = dirs @ d > .995
            k = np.nonzero(near)[0][np.argmax(rad[near])]
            P.append(self.polar(sk[k][None])[0])
            T.append((np.hypot(*(o - mid)) - rad[k]) / self.cam[3])
        T = np.clip(np.array(T), .003, .045)
        P, T = list(P), list(T)
        for a, z, t in ((0, .085, L['front']), (0, .10, L['front']), (lim, .0, L['back']), (-lim, .0, L['back']), (lim * .85, .06, L['back']), (-lim * .85, .06, L['back']), (lim * .9, -.05, .006), (-lim * .9, -.05, .006)):
            P.append((a, z))
            T.append(t)
        P, T = np.array(P), np.array(T)
        xyz = lambda q: np.stack([np.sin(q[:, 0] / .092) * np.cos(q[:, 1] / .105), -np.cos(q[:, 0] / .092) * np.cos(q[:, 1] / .105), np.sin(q[:, 1] / .105)], 1)
        A, D = xyz(P), xyz(q)
        w = 1 / (((D[:, None] - A[None]) ** 2).sum(2) + .012) ** 2
        thick = (w * T).sum(1) / w.sum(1)
        self.thickraw = thick
        ramp = {'forward': .010, 'left': .010, 'back': .040}.get(L['flow'], .013)
        k = N.step(-.0005, ramp, self.hairy)
        self.thick = thick * k * (self.of('head') > .5) * L.get('volume', 1)
        # behind an ear the hair is thin: it does not come out through it
        self.thick *= N.step(.004, .030, self._near.query(self.rest)[0])
        self.p = self.p + self.smooth_n() * self.thick[:, None]
        # the volume has soft lumps
        lump = N.fbm(self.rest, (38, 38, 22), L['seed'], 2)
        self.p += self.n0 * ((0 if L['flow'] == 'back' else .0022) * lump * np.clip(self.thick / .012, 0, 1))[:, None]

    def earpts(self, s):
        k = np.linalg.norm(self.earmove(s), axis=1) > .012
        return k[:B.BODY]

    def earmove(self, s):
        m = np.zeros((len(self.h.raw), 3))
        i, d = B.target(f"ears/{'l' if s > 0 else 'r'}-ear-trans-up")
        m[i] = d
        return m

    def depth(self, p):
        """Metres behind the edge of the hair (minus = on the free skin); never on the ears. `p` on the head without hair."""
        q = self.polar(p)
        odd = inside(self.poly, q)
        # the seam at the back is no edge
        d2 = np.full(len(q), 9.)
        for line in self.ring:
            for (ax, ay), (bx, by) in zip(line, line[1:]):
                dx, dy = bx - ax, by - ay
                t = np.clip(((q[:, 0] - ax) * dx + (q[:, 1] - ay) * dy) / max(dx * dx + dy * dy, 1e-12), 0, 1)
                d2 = np.minimum(d2, np.hypot(q[:, 0] - ax - t * dx, q[:, 1] - ay - t * dy))
        out = np.where(odd, d2, -d2)
        if not hasattr(self, '_near'):
            self._near = cKDTree(self.rest[self.ears])
        ear = self._near.query(p)[0]
        # the skull close behind an ear is free too: a flat ear shows it
        side = np.where(ear < .0085, -.007, 9)
        out = np.minimum(out, side)
        return out

    def smooth_n(self):
        """The way out of the skull: smooth normals, so that no two points of the hair cross."""
        d = unit((self.p - self.c) * (1.0, .92, 1.0))
        return unit(self.n0 * .45 + d * .55)

    # ---- the UV
    def uvlayout(self):
        q, uv = self.h.quads, self.h.uvs.astype(float)
        c = uv.mean(1)
        L, up = self.look, self.of
        x0, y0, x1, y1 = HEAD_ISLAND
        head = (c[:, 0] > x0) & (c[:, 1] > y0 - .002) & (c[:, 0] < x1 + .01) & (c[:, 1] < y1)
        dead = ((c[:, 1] < .14) & (c[:, 0] > .755) & (up('head')[q].mean(1) > .5)) | ((c[:, 0] < .152) & (np.abs(c[:, 1] - .59) < .044) & (up('head')[q].mean(1) > .5))       # the inside of the mouth and of the sockets
        if L['bit'] is not None:
            hid = (self.mask[q] >> L['bit'] & 1).any(1)
        else:                       # under the quilted jacket: only the neck in its collar and the hands
            suit = clothes.own(L['suit'][0])
            hands = up('hand', 'thumb', 'index', 'middle', 'ring', 'pinky') > .30
            top = suit['p'][np.abs(suit['p'][:, 0]) < .05][:, 2].max()
            neck = (up('head', 'neck', 'spine_03', 'clavicle') > .8) & ((self.p[:, 2] > top - .062) | ((np.abs(self.p[:, 0]) < .055) & (self.p[:, 1] < -.04) & (self.p[:, 2] > 1.455))) & ((np.abs(self.p[:, 0]) < .085) | (up('head') > .8))
            hid = ~(hands | neck)[q].all(1)
        keep = ~hid & ~dead
        self.keep = keep
        out = np.zeros_like(uv)
        # the head: turned upright, and its middle (the nose) as through a lens
        lens = lambda t, k: t * (1 + k) / (1 + k * np.abs(t))
        X = lens((uv[..., 1] - (y0 + y1) / 2) / ((y1 - y0) / 2), 2.6)
        Y = (.895 - uv[..., 0]) / .36
        lo, hi = -.28, .71
        Y = np.where(Y > 0, lens(Y / hi, 1.5) * hi, lens(Y / lo, .45) * lo)
        out[..., 0] = .5 + X * .493
        out[..., 1] = STRIP + .008 + (Y - lo) / (hi - lo) * (1 - STRIP - .014)
        rest = keep & ~head
        self.uv = out
        self.pack(np.nonzero(rest)[0], q, uv)

    def pack(self, ids, q, uv):
        """The other islands of the skin, the eyes and a patch for the glasses on shelves in the strip."""
        key = np.c_[q[ids].ravel(), np.round(uv[ids].reshape(-1, 2) * 16384).astype(int)]
        u, inv = np.unique(key, axis=0, return_inverse=True)
        inv = inv.reshape(-1, 4)
        e = np.concatenate([inv[:, [0, 1]], inv[:, [1, 2]], inv[:, [2, 3]]])
        _, lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(len(u),) * 2), False)
        lab = lab[inv[:, 0]]
        boxes = []
        for k in np.unique(lab):
            f = ids[lab == k]
            pts = uv[f].reshape(-1, 2)
            # metres of the body for the size: the chest and the arms get less than the hands
            a3 = np.linalg.norm(np.cross(self.p[q[f, 1]] - self.p[q[f, 0]], self.p[q[f, 3]] - self.p[q[f, 0]]), axis=1).sum()
            d1, d2 = uv[f, 1] - uv[f, 0], uv[f, 3] - uv[f, 0]
            a2 = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]).sum()
            s = math.sqrt(a3 / max(a2, 1e-12)) * (1.25 if self.of('hand', 'thumb', 'index', 'middle', 'ring', 'pinky')[q[f]].mean() > .5 else .8)
            lo, hi = pts.min(0), pts.max(0)
            w, h = (hi - lo) * s
            boxes.append([('skin', f, lo, s), w, h])
        ev = self.eyes['uv'].reshape(-1, 2)
        lo, hi = ev.min(0), ev.max(0)
        boxes.append([('eyes', None, lo, .085 / (hi[0] - lo[0])), .085, .085 * (hi[1] - lo[1]) / (hi[0] - lo[0])])
        if 'glasses' in self.look:
            boxes.append([('glasses', None, None, 1), .03, .03])
        for b in boxes:
            b.append(b[1] < b[2])
        gap, W, H = .012, .985, STRIP - .016
        lo, hi = .05, 6.

        def shelves(k):
            x, y, row, out = 0., 0., 0., []
            for b in sorted(boxes, key=lambda b: -min(b[1], b[2])):
                w, h = max(b[1], b[2]) * k + gap, min(b[1], b[2]) * k + gap
                if x + w > W:
                    x, y, row = 0., y + row, 0.
                if w > W or y + h > H:
                    return None
                out.append((b, x, y))
                x, row = x + w, max(row, h)
            return out
        for _ in range(30):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if shelves(m) else (lo, m)
        for ((kind, f, o, s), w, h, turn), x, y in shelves(lo):
            t = np.array([x + .008, y + .008])

            def to(v, o=o, s=s, turn=turn, h=h, w=w, t=t):
                a = (v - o) * s * lo
                return t + (np.stack([a[..., 1], w * lo - a[..., 0]], -1) if turn else a)
            if kind == 'skin':
                self.uv[f] = to(uv[f])
            elif kind == 'eyes':
                self.eyeuv = to(self.eyes['uv'])
            else:
                self.patch, self.patchsize = t + .015 * lo, .015 * lo
        self.scale = lo

    # ---- the glasses
    def glasses(self):
        g = self.look.get('glasses')
        if not g:
            return None
        P, F, n = [], [], 0
        face, nr = self.dense(self.rest, self.tri[(self.of('head')[self.tri] > .5).all(1)], .003)
        lens = []
        for s, e in ((-1, self.eye[0]), (1, self.eye[1])):
            c = np.array([e[0] + s * g['x'], 0, e[2] + g['z']])
            near = face[(np.abs(face[:, 0] - c[0]) < g['w'] * g.get('reach', .8)) & (np.abs(face[:, 2] - c[2]) < g['h'])]
            c[1] = min(near[:, 1].min() + .003, e[1] - self.er - .007)
            lens.append(c)
        y = min(c[1] for c in lens)

        def tube(path, size, closed=False):
            """A bar with a flat section: size = [(wide, deep)] of each point."""
            nonlocal n
            path, size = np.asarray(path, float), np.asarray(size, float)
            t = unit(np.roll(path, -1, 0) - np.roll(path, 1, 0)) if closed else unit(np.gradient(path, axis=0))
            Y = np.array([0, 1., 0]) if closed or abs(t[0][1]) < .6 else np.array([1., 0, 0])
            u = unit(np.cross(t, Y))
            v = np.cross(u, t)
            ring = [path + u * size[:, :1] * a + v * size[:, 1:] * b for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            P.append(np.stack(ring, 1).reshape(-1, 3))
            m = len(path)
            for i in range(m if closed else m - 1):
                j = (i + 1) % m
                for k in range(4):
                    a, b, c_, d = n + i * 4 + k, n + i * 4 + (k + 1) % 4, n + j * 4 + (k + 1) % 4, n + j * 4 + k
                    F.extend([(a, b, c_), (a, c_, d)])
            n += 4 * m
        a = np.arange(20) / 20 * 2 * np.pi
        bow = lambda x: .030 * (np.abs(x) / .06) ** 2.4 * .45            # the frame bends round the face
        for s, c in zip((-1, 1), lens):
            k = (np.abs(np.cos(a)) ** g['square'] + np.abs(np.sin(a)) ** g['square']) ** (-1 / g['square'])
            x, z = c[0] + s * np.cos(a) * k * g['w'], c[2] + np.sin(a) * k * g['h']
            thick = N.step(-.2, .75, np.sin(a)) * (g['top'] - g['low']) + g['low']
            tube(np.stack([x, y + bow(x), z], 1), np.stack([thick, np.full(20, .0012)], 1), True)
            xo = c[0] + s * g['w']
            zt = c[2] + g['h'] * .55
            ear = self.p[self.earpts(s)]
            top = ear[np.argmax(ear[:, 2])]
            side = np.abs(self.p[(np.abs(self.p[:, 1] - top[1] + .02) < .012) & (np.abs(self.p[:, 2] - top[2] + .010) < .010) & (self.of('head') > .5) & (self.p[:, 0] * s > 0) & ~self.earpts(s)][:, 0])
            out = max((side.max() if len(side) else .07) + .003, abs(xo) + .004)
            path = [(xo, y + bow(xo), zt), (s * (abs(xo) + .006), y + bow(xo) + .006, zt), (s * (out * .55 + abs(xo) * .45 + .004), y * .5 + top[1] * .5 - .012, zt * .5 + (top[2] - .006) * .5),
                    (s * out, top[1] - .012, top[2] - .007), (s * out, top[1] + .012, top[2] - .012)]
            tube(path, [(.0016, .0011)] * 5)
        b = [(lens[0][0] + g['w'], y + bow(.01), lens[0][2] + g['h'] * .45), (lens[0][0] * .5 + lens[1][0] * .5 - .004, y - .002, (lens[0][2] + lens[1][2]) / 2 + g['h'] * .62),
             (lens[0][0] * .5 + lens[1][0] * .5 + .004, y - .002, (lens[0][2] + lens[1][2]) / 2 + g['h'] * .62), (lens[1][0] - g['w'], y + bow(.01), lens[1][2] + g['h'] * .45)]
        tube(b, [(.0012 + .3 * g['top'], .0012)] * 4)
        P, F = np.concatenate(P), np.array(F)
        # the bars look out
        nn = normals(P, F)
        return dict(p=P, f=F, n=nn, uv=np.tile(self.patch, (len(P), 1)))

    # ---- the arrays for the file
    def arrays(self):
        q = self.h.quads[self.keep]
        uv = self.uv[self.keep]
        n = normals(self.p, self.tri)
        lv, lu = q.ravel(), uv.reshape(-1, 2)
        key = np.c_[lv, np.round(lu * 65536).astype(int)]
        _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        inv = inv.reshape(-1, 4)
        f = np.concatenate([inv[:, [0, 1, 2]], inv[:, [0, 2, 3]]])
        out = [dict(p=self.p[lv[first]], n=n[lv[first]], uv=lu[first], w=self.w[lv[first]], f=f, r=self.rest[lv[first]], v=lv[first], mh=self.h.uvs[self.keep].reshape(-1, 2)[first])]
        head = np.zeros(len(self.joints))
        head[self.joints.index('head')] = 1
        E = self.eyes
        lv, lu = E['f'].ravel(), self.eyeuv.reshape(-1, 2)
        key = np.c_[lv, np.round(lu * 65536).astype(int)]
        _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        p = self.e[lv[first]]
        out.append(dict(p=p, n=unit(p - np.where(p[:, :1] < 0, self.eye[0], self.eye[1])), uv=lu[first], w=np.tile(head, (len(p), 1)), f=inv.reshape(-1, 3), r=p, v=np.full(len(p), -1), mh=np.zeros((len(p), 2))))
        g = self.glasses()
        if g:
            out.append(dict(g, w=np.tile(head, (len(g['p']), 1)), r=g['p'], v=np.full(len(g['p']), -2), mh=np.zeros((len(g['p']), 2))))
        res, k = {}, 0
        fs = []
        for o in out:
            fs.append(o['f'] + k)
            k += len(o['p'])
        for a in ('p', 'n', 'uv', 'w', 'r', 'v', 'mh'):
            res[a] = np.concatenate([o[a] for o in out])
        res['f'] = np.concatenate(fs)
        return res
