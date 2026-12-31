"""Clips of a skeleton as numpy arrays: all frames of a bone at once. A pose is the turn of each bone from its rest pose in
the axes of the character (`G`, it faces -Y, Z is up, metres) and the shift of the pelvis (`P`)."""
import os

import numpy as np

from . import quat as Q
from .glb import Glb

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UAL1 = os.path.join(ROOT, 'data', 'ual', 'AnimationLibrary_Godot_Standard.gltf')
UAL2 = os.path.join(ROOT, 'data', 'ual', 'UAL2_Standard.glb')
FPS = 30
X, Y, Z = np.eye(3)
FINGERS = ('thumb', 'index', 'middle', 'ring', 'pinky')


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def keys(n, pts, loop=False, kind='smooth'):
    """A track of n frames through pts = {time 0 .. 1: value (a number or a list)}, monotone cubic between the keys."""
    ts = np.array(sorted(pts), float)
    vs = np.array([np.asarray(pts[t], float) for t in sorted(pts)])
    x = np.linspace(0, 1, n)
    if loop:
        ts = np.concatenate([ts[-1:] - 1, ts, ts[:1] + 1])
        vs = np.concatenate([vs[-1:], vs, vs[:1]])
        if ts[0] == ts[1]:
            ts, vs = ts[1:], vs[1:]
        if ts[-1] == ts[-2]:
            ts, vs = ts[:-1], vs[:-1]
    if len(ts) == 1:
        return np.repeat(vs, n, 0)
    flat = vs.reshape(len(ts), -1)
    h = np.diff(ts)[:, None]
    d = np.diff(flat, axis=0) / h
    m = np.zeros_like(flat)
    if len(ts) > 2:
        a, b = d[:-1], d[1:]
        w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
        with np.errstate(divide='ignore', invalid='ignore'):
            m[1:-1] = np.where(a * b > 0, (w1 + w2) / (w1 / a + w2 / b), 0)
    if loop:
        m[0], m[-1] = m[-2] if len(ts) > 2 else 0, m[1] if len(ts) > 2 else 0
    i = np.clip(np.searchsorted(ts, x, 'right') - 1, 0, len(ts) - 2)
    s = ((x - ts[i]) / (ts[i + 1] - ts[i]))[:, None]
    s = np.clip(s, 0, 1)
    hh = h[i]
    out = ((1 + 2 * s) * (1 - s) ** 2 * flat[i] + s * (1 - s) ** 2 * hh * m[i] + s * s * (3 - 2 * s) * flat[i + 1]
           + s * s * (s - 1) * hh * m[i + 1])
    return out.reshape((n,) + vs.shape[1:])


def wave(n, turns=1, phase=0.0, loop=True):
    t = np.arange(n) / ((n - 1) if loop else n)
    return np.sin(2 * np.pi * (turns * t + phase))


def jitter(n, seed, low=2, high=7, amp=1.0):
    """A nervous loop: waves with whole numbers of turns."""
    rng = np.random.default_rng(seed)
    out = np.zeros(n)
    for k in range(low, high + 1):
        out += wave(n, k, rng.random()) * rng.uniform(.4, 1)
    return amp * out / np.sqrt(high - low + 1)


def twitch(n, seed, count=2, width=4, amp=1.0):
    """Rare quick jerks, zero at both ends of the loop."""
    rng = np.random.default_rng(seed)
    x = np.arange(n)
    out = np.zeros(n)
    for _ in range(count):
        c = rng.uniform(.12, .88) * n
        d = (x - c) / width
        out += rng.choice((-1, 1)) * np.exp(-d * d * 2) * np.sin(d * 3 + 1.2)
    return amp * out * np.minimum(1, np.minimum(x, n - 1 - x) / 5)


class Rig:
    """The skeleton: bones, parents, heads and tails in metres."""

    def __init__(self, bones, parent, head, tail):
        self.bones, self.idx = list(bones), {b: i for i, b in enumerate(bones)}
        self.par = [self.idx[p] if p else -1 for p in parent]
        self.head = np.array([head[b] for b in bones], float)
        self.tail = np.array([tail[b] for b in bones], float)
        self.kids = {b: [] for b in bones}
        for b, p in zip(bones, parent):
            if p:
                self.kids[p].append(b)
        self.desc = {b: np.array(self._desc(b)) for b in bones}
        h = lambda b: self.head[self.idx[b]]
        self.h = h
        self.leg = np.linalg.norm(h('calf_l') - h('thigh_l')) + np.linalg.norm(h('foot_l') - h('calf_l'))
        self.arm = np.linalg.norm(h('lowerarm_l') - h('upperarm_l')) + np.linalg.norm(h('hand_l') - h('lowerarm_l'))
        self.ankle = h('foot_l')[2]

    def _desc(self, b):
        out, st = [], [b]
        while st:
            k = st.pop()
            out.append(self.idx[k])
            st += self.kids[k]
        return sorted(out)

    def way(self, b):
        """The direction of a bone in the rest pose, by joints (the same rule for all skeletons)."""
        end = {'pelvis': 'spine_01', 'spine_01': 'spine_02', 'spine_02': 'spine_03', 'spine_03': 'neck_01', 'neck_01': 'head'}.get(b)
        if b[-2:] in ('_l', '_r'):
            s = b[-2:]
            k = b[:-2]
            end = {'clavicle': 'upperarm', 'upperarm': 'lowerarm', 'lowerarm': 'hand', 'hand': 'middle_01', 'thigh': 'calf',
                   'calf': 'foot', 'foot': 'ball'}.get(k)
            if end is None and k[-2:] in ('01', '02'):
                end = k[:-1] + str(int(k[-1]) + 1)
            end = end and end + s
            if k == 'ball':
                return np.array([0, -1.0, 0])
            if k[-2:] == '03':
                return Q.unit(self.h(b) - self.h(k[:-1] + '2' + s))
        if end is None:
            return np.array([0, 0, 1.0])
        return Q.unit(self.h(end) - self.h(b))


class Source:
    """A library of clips with its skeleton under the MPFB names."""

    def __init__(self, path, names=None):
        self.g = Glb(path)
        node = {}
        for i, n in enumerate(self.g.nodes):
            nm = n.get('name', '')
            nm = names.get(nm) if names else {'Head': 'head'}.get(nm, nm)
            if nm:
                node[nm] = i
        self.node = node
        self.clips = {a['name']: a for a in self.g.j['animations']}
        R, T = self.g.world()
        self.R0 = {b: R[i][0] for b, i in node.items()}
        self.T0 = {b: T[i][0] for b, i in node.items()}

    def dur(self, clip):
        return max(float(self.g.j['accessors'][s['input']]['max'][0]) for s in self.clips[clip]['samplers'])

    def pose(self, clip, times):
        """The turns from the rest pose {bone: (n, 4)} and the places of the joints."""
        R, T = self.g.world(self.clips[clip], np.asarray(times, float))
        return ({b: Q.mul(R[i], Q.conj(self.R0[b])) for b, i in self.node.items()}, {b: T[i] for b, i in self.node.items()})


_src = {}


def source(k):
    if k not in _src:
        if k == 1:
            names = {'DEF-hips': 'pelvis', 'DEF-spine.001': 'spine_01', 'DEF-spine.002': 'spine_02', 'DEF-spine.003': 'spine_03',
                     'DEF-neck': 'neck_01', 'DEF-head': 'head'}
            for S in 'LR':
                s = S.lower()
                for a, b in (('shoulder', 'clavicle'), ('upper_arm', 'upperarm'), ('forearm', 'lowerarm'), ('hand', 'hand'),
                             ('thigh', 'thigh'), ('shin', 'calf'), ('foot', 'foot'), ('toe', 'ball')):
                    names[f'DEF-{a}.{S}'] = f'{b}_{s}'
                for i in (1, 2, 3):
                    names[f'DEF-thumb.0{i}.{S}'] = f'thumb_0{i}_{s}'
                    for a in ('index', 'middle', 'ring', 'pinky'):
                        names[f'DEF-f_{a}.0{i}.{S}'] = f'{a}_0{i}_{s}'
            _src[k] = Source(UAL1, names)
        else:
            _src[k] = Source(UAL2)
    return _src[k]


class Clip:
    def __init__(self, rig, n, loop=False):
        self.rig, self.n, self.loop = rig, n, loop
        self.G = np.zeros((n, len(rig.bones), 4))
        self.G[..., 0] = 1
        self.P = np.zeros((n, 3))
        self.speed = None
        self.hit = None

    # ---- reading
    def heads(self):
        H = np.zeros((self.n, len(self.rig.bones), 3))
        for i, p in enumerate(self.rig.par):
            if p < 0:
                H[:, i] = self.rig.head[i]
            else:
                H[:, i] = H[:, p] + Q.rot(self.G[:, p], self.rig.head[i] - self.rig.head[p])
            if self.rig.bones[i] == 'pelvis':
                H[:, i] += self.P
        return H

    def g(self, b):
        return self.G[:, self.rig.idx[b]]

    # ---- mocap
    def mocap(self, lib, clip, t0=0.0, t1=None, warp=None, bones=None, ground=True):
        """The pose of a source clip between the times t0 and t1 (or at the times of `warp`)."""
        s = source(lib)
        t1 = s.dur(clip) if t1 is None else t1
        ts = np.linspace(t0, t1, self.n) if warp is None else np.asarray(warp, float)
        g, T = s.pose(clip, ts)
        rig = self.rig
        fake = Rig(rig.bones, [rig.bones[p] if p >= 0 else None for p in rig.par],
                   {b: s.T0.get(b, np.zeros(3)) for b in rig.bones}, {b: s.T0.get(b, np.zeros(3)) for b in rig.bones})
        for i, b in enumerate(rig.bones):
            if b not in g or b == 'Root':
                if rig.par[i] >= 0:
                    self.G[:, i] = self.G[:, rig.par[i]]
                continue
            if bones and not b.startswith(bones):
                continue
            a0, a1 = rig.way(b), fake.way(b)
            c = Q.between(a0, a1)
            if b.startswith('hand'):        # the whole frame of the hand: its palm looks as in the source
                k = b[-1]
                f0 = Q.frame(a0, rig.h(f'index_01_{k}') - rig.h(f'pinky_01_{k}'))
                f1 = Q.frame(a1, fake.h(f'index_01_{k}') - fake.h(f'pinky_01_{k}'))
                c = Q.mul(f1, Q.conj(f0))
                self.hand_fix = getattr(self, 'hand_fix', {})
                self.hand_fix[k] = c
            elif b.split('_')[0] in FINGERS:
                f = getattr(self, 'hand_fix', {}).get(b[-1])
                if f is not None:
                    c = Q.mul(Q.between(Q.rot(f, a0), a1), f)
            self.G[:, i] = Q.mul(g[b], c)
        if not bones or 'pelvis' in bones:
            k = rig.h('pelvis')[2] / s.T0['pelvis'][2]
            self.P = (T['pelvis'] - s.T0['pelvis']) * k
        return self

    # ---- turning
    def turn(self, bone, ax, deg, own=False):
        """Turns a bone and all behind it about an axis of the character; `own`: the axis moves with the bone."""
        q = np.broadcast_to(Q.axis(ax, deg), (self.n, 4))
        i = self.rig.idx[bone]
        if own:
            q = Q.mul(Q.mul(self.G[:, i], q), Q.conj(self.G[:, i]))
        d = self.rig.desc[bone]
        self.G[:, d] = Q.mul(q[:, None], self.G[:, d])
        return self

    def spine(self, pitch=0, yaw=0, roll=0, share=(.3, .35, .35)):
        """Bends the back: pitch = forward, yaw = to the left, roll = to the left side."""
        for b, k in zip(('spine_01', 'spine_02', 'spine_03'), share):
            self.turn(b, X, np.multiply(pitch, k)).turn(b, Z, np.multiply(yaw, k)).turn(b, Y, np.multiply(roll, k))
        return self

    def neck(self, pitch=0, yaw=0, roll=0, share=(.45, .55)):
        for b, k in zip(('neck_01', 'head'), share):
            self.turn(b, X, np.multiply(pitch, k), True).turn(b, Z, np.multiply(yaw, k), True)
            self.turn(b, Y, np.multiply(roll, k), True)
        return self

    def level(self, k=1.0, pitch=0, yaw=0, roll=0):
        """Turns neck and head towards looking ahead (k = 1: the head has no turn but pitch, yaw, roll)."""
        want = Q.mul(Q.mul(Q.axis(Z, np.broadcast_to(yaw, (self.n,))), Q.axis(X, np.broadcast_to(pitch, (self.n,)))),
                     Q.axis(Y, np.broadcast_to(roll, (self.n,))))
        for b, share in (('neck_01', .5), ('head', 1.0)):
            i = self.rig.idx[b]
            new = Q.slerp(self.G[:, i], want, share * k)
            q = Q.mul(new, Q.conj(self.G[:, i]))
            d = self.rig.desc[b]
            self.G[:, d] = Q.mul(q[:, None], self.G[:, d])
        return self

    def set(self, bone, q):
        """The turn of a bone from its rest pose, all behind it goes with it."""
        i = self.rig.idx[bone]
        dq = Q.mul(np.broadcast_to(q, (self.n, 4)), Q.conj(self.G[:, i]))
        d = self.rig.desc[bone]
        self.G[:, d] = Q.mul(dq[:, None], self.G[:, d])
        return self

    def straight(self, *bones):
        """The bones (and all behind them) follow their parent as in the rest pose."""
        for b in bones:
            p = self.rig.par[self.rig.idx[b]]
            self.G[:, self.rig.desc[b]] = self.G[:, p][:, None]
        return self

    # ---- limbs
    def limb(self, up, lo, end, target, pole, hinge0):
        r = self.rig
        H = self.heads()
        S = H[:, r.idx[up]]
        a, b, c = r.h(up), r.h(lo), r.h(end)
        L1, L2 = np.linalg.norm(b - a), np.linalg.norm(c - b)
        D = target - S
        dist = np.clip(np.linalg.norm(D, axis=1), abs(L1 - L2) * 1.02 + .02 * L1, (L1 + L2) * .998)[:, None]
        u = Q.unit(D)
        pole = np.broadcast_to(pole, (self.n, 3))
        v = Q.unit(pole - u * (pole * u).sum(1, keepdims=True))
        x = (L1 * L1 - L2 * L2 + dist * dist) / (2 * dist)
        y = np.sqrt(np.maximum(L1 * L1 - x * x, 0))
        J = S + u * x + v * y
        E = S + u * dist
        d1, d2 = Q.unit(J - S), Q.unit(E - J)
        hinge = np.cross(d1, d2)
        flat = np.linalg.norm(hinge, axis=1, keepdims=True) < 1e-4
        hinge = np.where(flat, np.cross(u, v) * -1, hinge)
        for bn, d0, d in ((up, Q.unit(b - a), d1), (lo, Q.unit(c - b), d2)):
            q = Q.mul(Q.frame(d, hinge), Q.conj(Q.frame(d0, hinge0)))
            old = self.G[:, r.idx[bn]].copy()
            dq = Q.mul(q, Q.conj(old))
            ds = r.desc[bn]
            self.G[:, ds] = Q.mul(dq[:, None], self.G[:, ds])
        return np.linalg.norm(D, axis=1) - (L1 + L2)

    def hand_to(self, s, off, pole=None, scale=True):
        """The wrist to `off` = (out, ahead, up) from the shoulder joint in arm lengths; `pole` = (out, ahead, up) of the
        elbow. The shoulder blade follows a little."""
        r = self.rig
        k = 1 if s == 'l' else -1
        off = np.broadcast_to(np.asarray(off, float), (self.n, 3))
        way = np.stack([off[:, 0] * k, -off[:, 1], off[:, 2]], 1)
        pole = np.broadcast_to(np.asarray((.55, -.5, -.65) if pole is None else pole, float), (self.n, 3))
        pole = np.stack([pole[:, 0] * k, -pole[:, 1], pole[:, 2]], 1)
        # shoulder blade: up with a raised arm, ahead with a hand that reaches
        self.turn(f'clavicle_{s}', Y, -k * np.clip(way[:, 2] + .15, 0, 1.2) * 20, True)
        self.turn(f'clavicle_{s}', Z, -k * np.clip(-way[:, 1], -.3, 1.1) * 14, True)
        H = self.heads()
        T = H[:, r.idx[f'upperarm_{s}']] + way * r.arm
        a, b, c = r.h(f'upperarm_{s}'), r.h(f'lowerarm_{s}'), r.h(f'hand_{s}')
        hinge = np.cross(b - a, c - b)
        if np.linalg.norm(hinge) < 1e-3 * r.arm ** 2:
            hinge = np.cross(b - a, np.array([0, -1.0, 0]))
        self.limb(f'upperarm_{s}', f'lowerarm_{s}', f'hand_{s}', T, pole, hinge)
        return self

    def wrist(self, s, flex=0, twist=0, side=0):
        """flex = towards the palm, twist = the palm turns in (half of it in the forearm)."""
        r = self.rig
        k = 1 if s == 'l' else -1
        f = r.way(f'hand_{s}')
        across = r.h(f'index_01_{s}') - r.h(f'pinky_01_{s}')
        axl = r.way(f'lowerarm_{s}')
        self.turn(f'lowerarm_{s}', axl, np.multiply(twist, .5 * k), True)
        self.turn(f'hand_{s}', f, np.multiply(twist, .5 * k), True)
        palm = Q.unit(np.cross(f, across)) * k
        self.turn(f'hand_{s}', np.cross(f, -palm), np.multiply(flex, 1), True)
        self.turn(f'hand_{s}', palm, np.multiply(side, k), True)
        return self

    def grasp(self, s, curl=.3, spread=0., claw=0., seed=0, plant=0.):
        """Bend towards the palm. A weight-bearing hand spreads out flat.

        The rest fingers already curve by different amounts. Work in a
        basis at the wrist, with each joint measured from the preceding
        phalanx. The thumb swings across the index finger as the fist closes.
        """
        r = self.rig
        hand = f'hand_{s}'
        forward = r.way(hand)
        across = r.h(f'index_01_{s}') - r.h(f'pinky_01_{s}')
        palm = Q.unit(np.cross(forward, across)) * (1 if s == 'l' else -1)
        radial = Q.unit(across - forward * across.dot(forward))
        wrist = self.g(hand)
        free = 1. - np.clip(np.broadcast_to(plant, (self.n,)), 0., 1.)
        fan = np.clip(np.asarray(spread), 0., 1.) * free + .58 * (1. - free)
        tip = np.clip(np.asarray(claw), 0., 1.)
        bend = np.clip(np.broadcast_to(curl, (self.n,)), 0., 1.)
        rng = np.random.default_rng(seed + (s == 'r'))
        for i, digit in enumerate(FINGERS[1:]):
            # The little finger closes more tightly, the index follows.
            weight = np.clip(bend * (.955 + i * .032) * rng.uniform(.97, 1.03), 0., 1.)
            lateral = (.24, .035, -.145, -.37)[i] * fan * (1. - .68 * free * weight)
            ray = Q.unit(forward + lateral[:, None] * radial)
            hinge = np.cross(ray, palm)
            knuckle = 1. + free * (7. + 69. * weight - 4. * tip)
            middle = free * np.minimum(102., 7. + 84. * weight + 28. * tip)
            end = free * np.minimum(69., 3. + 56. * weight + 17. * tip)
            angle = 0.
            for j, flexion in enumerate((knuckle, middle, end), 1):
                b = f'{digit}_0{j}_{s}'
                angle += flexion
                rest = Q.between(r.way(b), ray)
                self.g(b)[:] = Q.mul(wrist, Q.mul(Q.axis(hinge, angle), rest))

        reach = bend * free
        for j, (open_, shut, flat) in enumerate((
            ((.42, .69, .56), (.64, .17, .75), (.43, .9, .06)),
            ((.74, .44, .48), (.71, -.54, .45), (.87, .49, .08)),
            ((.84, .19, .40), (.54, -.84, .03), (.97, .23, .03)),
        ), 1):
            b = f'thumb_0{j}_{s}'
            basis = (np.outer(free - reach, open_) + np.outer(reach, shut) + np.outer(1. - free, flat))
            ray = Q.unit(basis @ np.stack((forward, radial, palm)))
            self.g(b)[:] = Q.mul(wrist, Q.between(r.way(b), ray))
        return self


    def fingers(self, s, curl=.3, spread=0.0, claw=0.0, seed=0):
        """Legacy relative bends. Negative curl goes towards the palm.
        Use grasp() for a pose specified from flat to a closed fist."""
        r = self.rig
        k = 1 if s == 'l' else -1
        f = r.way(f'hand_{s}')
        across = Q.unit(r.h(f'index_01_{s}') - r.h(f'pinky_01_{s}'))
        palm = Q.unit(np.cross(f, across)) * k
        self.straight(*(f'{n}_01_{s}' for n in FINGERS))
        rng = np.random.default_rng(seed + (s == 'r'))
        for j, n in enumerate(FINGERS[1:]):
            d = r.way(f'{n}_01_{s}')
            ax = Q.unit(np.cross(d, -palm))
            v = 1 + (rng.random() - .5) * .35
            for i, (a, c) in enumerate(((78, -12), (95, 42), (62, 34)), 1):
                self.turn(f'{n}_0{i}_{s}', ax, np.multiply(curl, a * v) + np.multiply(claw, c * v), True)
            self.turn(f'{n}_01_{s}', palm, np.multiply(spread, (1.5 - j) * 9) * k, True)
        d = r.way(f'thumb_01_{s}')
        ax = Q.unit(np.cross(d, Q.unit(-palm * .6 - across * .5)))
        for i, a in ((1, 14), (2, 38), (3, 45)):
            self.turn(f'thumb_0{i}_{s}', ax, np.multiply(curl, a) + np.multiply(claw, a * .4), True)
        return self

    def foot_at(self, s, ball, pitch=0.0, yaw=0.0, lift_toe=None, pole=None, roll=0.0, heel=True, heel_depth=.3):
        """The foot: `ball` (n, 3) = the place of the ball joint over the floor when it lies flat (x, y; z = lift), `pitch`
        > 0 the heel is up (the foot turns about the ball), < 0 the toes are up (about the heel). Returns how far the
        leg is too short."""
        r = self.rig
        k = 1 if s == 'l' else -1
        n = self.n
        pitch, yaw = np.broadcast_to(np.asarray(pitch, float), (n,)), np.broadcast_to(np.asarray(yaw, float), (n,)) * k
        ball = np.broadcast_to(np.asarray(ball, float), (n, 3))
        a0, b0 = r.h(f'foot_{s}'), r.h(f'ball_{s}')
        base = ball + (0, 0, b0[2])
        qy = Q.axis(Z, yaw)
        qr = Q.axis(Y, np.broadcast_to(np.asarray(roll, float), (n,)) * k)
        qp = Q.mul(Q.mul(qy, qr), Q.axis(X, pitch))
        heel_off = np.array([0, a0[1] - b0[1] + heel_depth * r.ankle, -b0[2]])
        up = (pitch < 0)[:, None]
        ankle_ball = base + Q.rot(qp, a0 - b0)
        hp = base + Q.rot(qy, heel_off)
        ankle_heel = hp + Q.rot(qp, (a0 - b0) - heel_off)
        A = np.where(up, ankle_heel, ankle_ball)
        if pole is None:
            pole = Q.rot(qy, np.array([.06 * k, -1.0, .12]))
        miss = self.limb(f'thigh_{s}', f'calf_{s}', f'foot_{s}', A, pole, X)
        self.set(f'foot_{s}', qp)
        toe = np.clip(np.where(pitch > 0, pitch, 0), 0, 55) if lift_toe is None else np.broadcast_to(lift_toe, (n,))
        self.set(f'ball_{s}', Q.mul(qp, Q.axis(X, -toe)))
        return miss

    def reach(self, targets, keep=.985):
        """Lowers the pelvis so that both legs reach their ankles: `targets` = {side: ankle (n, 3), weight (n,)}."""
        r = self.rig
        for _ in range(3):
            H = self.heads()
            need = np.zeros(self.n)
            for s, (A, w) in targets.items():
                d = A - H[:, r.idx[f'thigh_{s}']]
                flat = np.hypot(d[:, 0], d[:, 1])
                most = np.sqrt(np.maximum((r.leg * keep) ** 2 - flat ** 2, 1e-6))
                need = np.maximum(need, np.where(w > .5, -d[:, 2] - most, 0))
            if need.max() < 1e-4:
                break
            self.P[:, 2] -= smooth(widen(need, 3, self.loop), 2.0, self.loop)
        return self

    def ankle_of(self, s, ball, pitch=0.0, yaw=0.0, heel_depth=.3):
        """Use the same heel / ball pivot in the reach test and in foot_at."""
        r = self.rig
        k = 1 if s == 'l' else -1
        a, b = r.h(f'foot_{s}'), r.h(f'ball_{s}')
        yaw = Q.axis(Z, np.broadcast_to(np.asarray(yaw, float) * k, (self.n,)))
        pitch = np.broadcast_to(np.asarray(pitch, float), (self.n,))
        q = Q.mul(yaw, Q.axis(X, pitch))
        heel = np.array([0, a[1] - b[1] + heel_depth * r.ankle, -b[2]])
        pivot = np.where((pitch < 0)[:, None], heel, 0.)
        return np.broadcast_to(ball, (self.n, 3)) + (0, 0, b[2]) + Q.rot(yaw, pivot) + Q.rot(q, a - b - pivot)

    def close(self):
        """The last frame of a loop is its first one."""
        self.G[-1], self.P[-1] = self.G[0], self.P[0]
        return self

    def blend(self, other, w):
        """Goes over to `other` (a Clip of the same length) by the weight w (n,)."""
        w = np.broadcast_to(np.asarray(w, float), (self.n,))
        L0, L1 = self.local(), other.local()
        self.from_local(Q.slerp(L0, L1, np.repeat(w[:, None], L0.shape[1], 1)), self.P * (1 - w[:, None]) + other.P * w[:, None])
        return self

    def local(self):
        """Turns of the bones against their parents (in the axes of the character at rest)."""
        out = self.G.copy()
        for i, p in enumerate(self.rig.par):
            if p >= 0:
                out[:, i] = Q.mul(Q.conj(self.G[:, p]), self.G[:, i])
        return out

    def from_local(self, L, P):
        for i, p in enumerate(self.rig.par):
            self.G[:, i] = L[:, i] if p < 0 else Q.mul(self.G[:, p], L[:, i])
        self.P = np.array(P, float)
        return self

    def frame(self, i, n=None):
        """A clip that holds the frame i for n frames."""
        c = Clip(self.rig, n or self.n)
        c.G[:], c.P[:] = self.G[i], self.P[i]
        return c


def widen(a, k, loop):
    out = a.copy()
    for d in range(1, k + 1):
        for s in (d, -d):
            b = np.roll(a[:-1], s) if loop else np.roll(a, s)
            if loop:
                b = np.r_[b, b[0]]
            elif s > 0:
                b[:s] = a[0]
            else:
                b[s:] = a[-1]
            out = np.maximum(out, b)
    return out


def smooth(a, sig, loop):
    k = int(sig * 3)
    w = np.exp(-.5 * (np.arange(-k, k + 1) / sig) ** 2)
    w /= w.sum()
    if loop:
        b = a[:-1]
        reps = int(np.ceil(k / len(b))) + 1
        x = np.concatenate([b] * (2 * reps + 1))
        y = np.convolve(x, w, 'same')[reps * len(b):(reps + 1) * len(b)]
        return np.r_[y, y[0]]
    return np.convolve(np.pad(a, k, 'edge'), w, 'valid')
