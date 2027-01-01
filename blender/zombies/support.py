"""Fit floor contacts after the key poses and IK. Used only at export."""
from itertools import product

import numpy as np

from . import quat as Q
from .motion import keys, smooth, widen

# Solve a resting pose before an action that hands over to it.
POSES = ('LieBack', 'LieFront', 'CrawlIdle', 'Crawl', 'CrawlAttack', 'Eat',
         'FallCrawl', 'GetUpFront', 'GetUpBack', 'LeapLand', 'Hide', 'Slam')

# Radians of motion available at each joint for the same cost as 23 mm
# of pelvis lift. Fold a thumb before lifting the whole body off its side.
LIFT = .023
FLEX = {'spine_01': .154, 'spine_02': .133, 'spine_03': .12, 'neck_01': .16, 'head': .14}
for side in ('_l', '_r'):
    for joint, weight in [('clavicle', .30), ('upperarm', .16), ('lowerarm', .26),
                          ('hand', .67), ('thumb_01', .98), ('thigh', .13), ('calf', .14), ('foot', .12)]:
        FLEX[joint + side] = weight


def gather(c, land, lunge):
    """Gather the feet for contact while the upper body is still reaching."""
    # Use the first pose of LeapLand after fitting its feet. Rotating in
    # parent space keeps curled fingers together through a long arm swing.
    loc = c.local()
    if lunge:
        # The attack can last just 0.49 s. Bring out both
        # hands early and give them time to come back before contact.
        f = keys(c.n, {0.: 0., .234: .352, .42: .586, .69: .819, 1.: 1.}) * (c.n - 1)
        p = np.minimum(c.n - 2, f.astype(int))
        loc = Q.slerp(loc[p], loc[p + 1], (f - p)[:, None])
        c.P[:] = c.P[p] + (f - p)[:, None] * (c.P[p + 1] - c.P[p])
        hips = {0.: 0., .163: .227, .43: 1., .56: .59, .706: .077, .85: .017, 1.: 0.}
        hands = {0.: 0., .087: .114, .22: .46, .394: 1., .525: .71, .66: .245, .77: .088, .9: .024, 1.: 0.}
    else:
        # A 0.95 s obstacle hop carries the body just past the loop seam.
        hips = {0.: 0., .17: .092, .291: .332, .545: 1., .65: .82, .82: .225, 1.: 0.}
        hands = {0.: 0., .147: .096, .288: .34, .501: 1., .685: .724, .86: .224, 1.: 0.}
    legs = keys(c.n, hips)
    arms = keys(c.n, hands)
    weights = np.stack([legs if n.startswith(('pelvis', 'thigh', 'calf', 'foot', 'ball')) else arms
                        for n in c.rig.bones], axis=1)
    rest = land.local()[0]
    c.from_local(Q.slerp(rest, loc, weights), land.P[0] + legs[:, None] * (c.P - land.P[0])).close()



class Floor:
    def __init__(self, skin):
        self.skin = skin
        r = skin.rig
        # The strongest influence assigns the contact to a chain. All four
        # weights still contribute to its actual position. A toe belongs to
        # its foot, a fingertip to its hand, a thumb has its own joint.
        top = skin.j[np.arange(len(skin.j)), skin.w.argmax(1)]
        names = ['pelvis', *FLEX]
        owner = np.zeros(len(r.bones), int)
        for k, name in enumerate(names):
            owner[r.desc[name]] = k
        groups = owner[top]
        self.labels, self.all, self.hull = [], [], []
        # Extreme points in 98 directions make the intermediate passes
        # inexpensive. Add the actual contact points found on full passes.
        directions = np.array([v for v in product(range(-2, 3), repeat=3) if max(map(abs, v)) == 2]).T
        for k, name in enumerate(names):
            ids = np.flatnonzero(groups == k)
            if ids.size:
                self.labels.append(name)
                self.all.append(ids)
                self.hull.append(ids[np.unique((skin.p[ids] @ directions).argmax(0))])
        self.ancestors = np.array([[r.idx[b] in r.desc[j] for j in FLEX] for b in self.labels])
        self.weight = np.asarray(list(FLEX.values()))
        self.pivots = np.asarray([r.idx[name] for name in FLEX])

    def contacts(self, c, samples, full):
        """One lowest vertex per chain per frame, in character space."""
        h = c.heads()
        groups = self.all if full else samples
        ids = np.concatenate(groups)
        z = self.skin.heights(c, h, ids)
        start, lowest = 0, []
        for i, group in enumerate(groups):
            index = group[z[:, start:start + len(group)].argmin(1)]
            start += len(group)
            lowest.append(index)
            if full:
                samples[i] = np.union1d(samples[i], index)
        index = np.stack(lowest, 1)
        j = self.skin.j[index]
        frames = np.arange(c.n)[:, None, None]
        offsets = self.skin.p[index, None] - c.rig.head[j]
        p = h[frames, j] + Q.rot(c.G[frames, j], offsets)
        return h, (p * self.skin.w[index, :, None]).sum(2)

    def project(self, h, pts, rest):
        """Linearized height constraints, projected one contact at a time."""
        # d(height)/d(rotation) = (point - pivot) cross vertical.
        arms = pts[:, :, None, :2] - h[:, None, self.pivots, :2]
        jac = arms[..., ::-1] * [1, -1] * self.ancestors[None, ..., None] * self.weight[None, None, :, None]
        n, groups = pts.shape[:2]
        jac = np.concatenate((np.full((n, groups, 1), LIFT), jac.reshape(n, groups, -1)), 2)
        norm = (jac * jac).sum(2)
        correction = np.zeros((n, jac.shape[-1]))
        # Keep a heel, knee or palm that was carrying weight near the
        # floor when a neighbouring joint takes some of the load.
        for k, name in enumerate(self.labels):
            if name.startswith(('foot', 'hand', 'lowerarm', 'calf', 'thumb')):
                diff = np.minimum(rest[:, k] - pts[:, k, 2], 0.)
                gain = np.where(rest[:, k] < .04, .67 * diff, 0.) / norm[:, k]
                correction[:, 1:] += jac[:, k, 1:] * gain[:, None]
        for k in range(groups):
            need = .001 - pts[:, k, 2] - (jac[:, k] * correction).sum(1)
            correction += jac[:, k] * (np.maximum(need, 0.) / norm[:, k])[:, None]
        return correction

    def fit(self, c, fixed, lying):
        samples = self.hull.copy()
        h, pts = self.contacts(c, samples, True)
        # The motion capture and the middle level can leave air under a
        # changing support. Lower the pose gradually towards the real skin.
        low = pts[..., 2].min(1)
        gap = np.maximum(low - .0009, 0.)
        down = np.minimum(gap, smooth(gap, 1.3, c.loop) + .002)
        down[fixed] = 0.
        c.P[:, 2] -= down
        pts[..., 2] -= down[:, None]
        h[..., 2] -= down[:, None]
        if low.min() >= .00030 and not lying:
            return

        rest = np.maximum(.001, pts[..., 2])
        # A bulky coat, hump or wing can hold the torso higher than
        # the proxy. At rest let each limb sink onto its closest support.
        if lying:
            for side in ('_l', '_r'):
                for chain in (('calf', 'foot'), ('lowerarm', 'hand', 'thumb')):
                    ids = [i for i, b in enumerate(self.labels) if b.endswith(side) and b.startswith(chain)]
                    if ids:
                        k = ids[pts[:, ids, 2].mean(0).argmin()]
                        rest[:, k] = .001
        for step in range(8):
            if step:
                h, pts = self.contacts(c, samples, step in (4, 7))
            change = self.project(h, pts, rest)
            width = 1.15 if step < 3 else .68
            amount = np.stack([smooth(x, width, c.loop) for x in change.T], 1)
            amount[fixed] = 0.
            c.P[:, 2] += amount[:, 0] * LIFT
            turns = amount[:, 1:].reshape(c.n, -1, 2) * self.weight[None, :, None]
            for k, bone in enumerate(FLEX):
                axis = np.column_stack((turns[:, k], np.zeros(c.n)))
                angle = np.degrees(np.linalg.norm(axis, axis=1))
                if angle.max() > .001:
                    c.turn(bone, axis, np.minimum(angle, 24.))

        # Nonlinear rotations and blended weights can change which point
        # is lowest. Check *every* vertex again. Leave an exact handover.
        low = self.skin.heights(c).min(1)
        gap = np.maximum(.0005 - low, 0.)
        up = np.maximum(gap, smooth(widen(gap, 1, c.loop), .85, c.loop))
        # Settle back down as weight passes from the shoulder to the hip.
        air = np.maximum(low + up - .001, 0.)
        up -= np.minimum(air, .7 * air + .3 * smooth(air, 1., c.loop))
        up[fixed] = 0.
        c.P[:, 2] += up
        if c.loop:
            c.close()

    def palms(self, c, fixed):
        """Keep a planted palm in world space after fitting the trunk.
        The surface of each glove, finger or claw sets its wrist height."""
        r = c.rig
        for s, (xy, load) in c.palms.items():
            up, lo, hand = 'upperarm_' + s, 'lowerarm_' + s, 'hand_' + s
            a, b, d = (r.h(bone) for bone in (up, lo, hand))
            hinge = np.cross(b - a, d - b)
            ids = np.concatenate([self.all[i] for i, name in enumerate(self.labels)
                                  if name in (hand, 'thumb_' + s, lo)])
            load = np.broadcast_to(load, (c.n,)).copy()
            load[fixed] = 0.
            indices = [r.idx[up], r.idx[lo]]
            start = c.G[:, indices].copy()
            wrist = c.g(hand).copy()
            target = c.heads()[:, r.idx[hand]].copy()
            target[:, :2] = xy
            for _ in range(3):
                low = self.skin.heights(c, ids=ids).min(1)
                target[:, 2] += .001 - low
                c.limb(up, lo, hand, target, (.9 if s == 'l' else -.9, .18, .34), hinge)
                c.set(hand, wrist)
            c.G[:, indices] = Q.slerp(start, c.G[:, indices], load[:, None])
        low = self.skin.heights(c).min(1)
        lift = np.maximum(.0005 - low, 0)
        lift[fixed] = 0.
        c.P[:, 2] += lift
        if c.loop:
            c.close()
