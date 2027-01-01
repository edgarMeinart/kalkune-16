"""The clips of the dead on a car and on the BTR (Kalkune #224): the climbs, the blows from above, the hold in motion, the falls.
A climb is made in the space of its START: the root stands at 0 on the ground (or in the slot below), `f` = metres ahead, `o` = metres to its LEFT,
z = up. The hands, the ankles and the pelvis have their places there, so they stay on the plate while the root goes to the slot: `way` = the root
in each frame (o, f, z, degrees to the left, degrees nose up). The heights come from the real shape of the vehicle (hulls.py).
A slot has the pose TOP: on the knees and the palms. Each climb ends in it, each blow and each fall starts from it."""
import numpy as np

from . import quat as Q
from .climb import Climber, pose
from .hulls import Hull
from .motion import FPS, Clip, X, Y, Z, ease, jitter, keys, smooth, widen

RIGS = ('avg', 'fem', 'thin')
CAR, BTR = 0, 1
ROOF = 2.23                                                  # m: the top of the turret
TURRET = (0.0, 1.873, -1.02)
# the places on a vehicle: x, z, the way that the body looks (degrees to the left of ahead), the slot below. `fit` finds the height and the slope
SLOTS = {
    CAR: [dict(at=(0, -1.32), yaw=180), dict(at=(0, 1.86), yaw=0), dict(at=(-.18, .02), yaw=180, below=0), dict(at=(.18, .84), yaw=0, below=1)],
    BTR: [dict(at=(-.50, -2.10), yaw=180), dict(at=(.45, -2.10), yaw=172), dict(at=(-.50, .50), yaw=-26), dict(at=(.50, .50), yaw=26), dict(at=(0, 2.80), yaw=0),
          dict(turret=(0, ROOF - TURRET[1], .18), yaw=0, up=0, below=(2, 3))]}
# clip -> vehicle, slot, start: (x, z, yaw) on the ground or None = the slot below; `lip` = (f, z) of the edge that the hands take
CLIMBS = {
    'CarHoodF': dict(car=CAR, slot=0, start=(0, -2.34, 180), T=2.4, by='front'),
    'CarHoodL': dict(car=CAR, slot=0, start=(-1.27, -1.30, -90), T=2.6, by='left'),
    'CarHoodR': dict(car=CAR, slot=0, start=(1.27, -1.30, 90), T=2.6, by='right'),
    'CarTrunk': dict(car=CAR, slot=1, start=(0, 2.76, 0), T=2.4, by='rear'),
    'CarRoofF': dict(car=CAR, slot=2, start=0, T=2.4, by='slot'),
    'CarRoofR': dict(car=CAR, slot=3, start=1, T=2.4, by='slot'),
    'BtrNoseL': dict(car=BTR, slot=0, start=(-.50, -4.50, 180), T=4.0, by='front'),
    'BtrNoseR': dict(car=BTR, slot=1, start=(.55, -4.50, 180), T=4.0, by='front'),
    'BtrSideL': dict(car=BTR, slot=2, start=(-2.01, .50, -90), T=3.2, by='left'),
    'BtrSideR': dict(car=BTR, slot=3, start=(2.01, .50, 90), T=3.2, by='right'),
    'BtrRear': dict(car=BTR, slot=4, start=(0, 4.12, 0), T=3.6, by='rear'),
    'BtrTurret': dict(car=BTR, slot=5, start=2, T=2.4, by='slot')}
HIT, HITS = .50, (.27, .80)
LEAVES = .40                 # s of a slide or a throw: it is over the edge
SLOW = set(CLIMBS) | {'TopHold', 'TopSight', 'TopSlideL', 'TopSlideR', 'TopSlideB', 'TopThrown'}
INFO = dict(TopBeat=dict(hit=HIT), TopFists=dict(hit=HITS[0], hit2=HITS[1]))
FREE = dict(d=(.1, .7, .7), n=(0, .6, -.8))
_hulls = {}


def hull(k):
    if k not in _hulls:
        _hulls[k] = Hull(('car', 'btr')[k], (('exhaust',), ('btr_guns',))[k])
    return _hulls[k]


def turn(yaw):
    """The body looks to -Y in its own space, to (-sin, -cos) of `yaw` in the vehicle. Vectors (left, up, back) -> (x, y, z)."""
    a = np.radians(yaw)
    return np.array([[-np.cos(a), 0, np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])


class Place:
    """The space of a start: (o, f, z) <-> the vehicle."""

    def __init__(self, car, at, yaw):
        self.car, self.at, self.yaw = car, np.asarray(at, float), yaw
        self.M = turn(yaw)

    def out(self, p):
        """(o, f, z) -> the vehicle"""
        p = np.asarray(p, float)
        return self.at + np.stack([p[..., 0], p[..., 2], -p[..., 1]], -1) @ self.M.T

    def into(self, v):
        q = (np.asarray(v, float) - self.at) @ self.M
        return np.stack([q[..., 0], -q[..., 2], q[..., 1]], -1)

    def top(self, o, f, below=9.0):
        """The height of the vehicle at (o, f), the ground beside it."""
        x, _, z = self.out((o, f, 0))
        y = hull(self.car).top(x, z, below) if self.car is not None else self.at[1]
        return (0.0 if np.isnan(y) else y) - self.at[1]

    def normal(self, o, f, e=.05):
        a, b, c, d = self.top(o + e, f), self.top(o - e, f), self.top(o, f + e), self.top(o, f - e)
        g = np.clip([(a - b) / (2 * e), (c - d) / (2 * e)], -1.2, 1.2)
        return Q.unit(np.array([-g[0], -g[1], 1.0]))


def fit(car, i):
    """The plane under the hands, the knees and the ankles of a slot: the height at its root and the slope, degrees up ahead."""
    s = SLOTS[car][i]
    if 'z' not in s:
        s['up'] = 0.0
        if 'turret' in s:
            s['z'] = TURRET[1] + s['turret'][1]
        else:
            pl = Place(car, (s['at'][0], 0, s['at'][1]), s['yaw'])
            pts = [(k * HAND[0], HAND[1]) for k in (-1, 1)] * 2 + [(k * o, f) for k in (-1, 1) for o, f in ((.17, .18), (.17, .10), (.14, -.1), (.13, -.25))]
            a, *_ = np.linalg.lstsq(np.array([(1, f) for _, f in pts]), np.array([pl.top(*q) for q in pts]), rcond=None)
            s['z'], s['up'] = float(a[0]), float(np.degrees(np.arctan(a[1])))
    return s


def slot_place(car, i):
    s = fit(car, i)
    if 'turret' in s:
        return Place(car, np.add(TURRET, s['turret']), s['yaw'])
    return Place(car, (s['at'][0], s['z'], s['at'][1]), s['yaw'])


def start_place(c):
    if isinstance(c['start'], int):
        return slot_place(c['car'], c['start'])
    x, z, yaw = c['start']
    return Place(c['car'], (x, 0, z), yaw)


# the pose on a flat plate, against the root: hands (o out, f), ankles (o out, f, z)
HAND, ANKLE, PEL = (.25, .37), (.13, -.27, .075), (0, -.24, .30)
ROT, SPINE, HEAD = (46, 0, 0), (26, 0, 0), (-22, 0, 0)
GO_PEL, GO_ANKLE, GO_ROT, GO_SPINE, GO_HEAD = (0, -.08, .47), -.36, (68, 0, 0), (12, 0, 0), (-34, 0, 0)       # the same on hands and knees while it goes
BACK = 165                   # degrees: the foot lies on its back


class Rider(Climber):
    sinks = .15          # m that a hand can pull the body down

    # ---- a clip whose limbs hold places of the start
    def ride(self, T, steps, place, first, last, blend=(.12, .86), shake=(2, 3, 4), seed=1, loop=False):
        """`steps` = [(s, change)]: way = the root (o, f, z, yaw, up), P = the pelvis in the start, A? and F? = the palm and the ankle in the start with the weights
        G? and W?, the other keys as in climb.pose. The clip `first` ends at blend[0] s, `last` begins at the part blend[1]."""
        self.p = p = self.track(T, self.lifted(steps))
        n = len(p['P'])
        t = np.linspace(0, 1, n)
        self.way = way = p['way'].copy()
        R = Q.mul(Q.axis(Z, way[:, 3]), Q.axis(X, -way[:, 4]))
        self.R = R
        flip = np.array([1, -1, 1.0])
        root = way[:, :3] * flip
        into = lambda v: Q.rot(Q.conj(R), v * flip - root)            # the start -> the axes of the clip
        c = Clip(self.r, n, loop)
        c.t = t
        z = self.size
        calm = np.sin(np.pi * t) ** .5 if not loop else np.ones(n)
        self.push = getattr(self, 'push', None) if getattr(self, 'push', None) is not None and len(self.push) == n else np.zeros((n, 3))
        c.P[:] = into(p['P'] + self.push) * (1, 1, 1) - self.r.h('pelvis')
        a, b, g = shake
        for ax, i, amp, sd in ((X, 0, a * .3, 0), (Z, 1, b * .4, 1), (Y, 2, a * .4, 2)):
            c.turn('pelvis', ax, p['rot'][:, i] + amp * jitter(n, seed + sd, 2, 5) * calm)
        c.spine(p['spine'][:, 0] + a * jitter(n, seed + 3, 2, 5) * calm, p['spine'][:, 1] + b * jitter(n, seed + 4, 2, 5) * calm, p['spine'][:, 2])
        c.level(.8, p['head'][:, 0], p['head'][:, 1], p['head'][:, 2])
        c.neck(g * jitter(n, seed + 6, 2, 6) * calm, 1.2 * g * jitter(n, seed + 7, 2, 6) * calm, 0)
        q = {}
        for s, k in (('l', 1), ('r', -1)):
            m = np.array([k, -1, 1])
            w = np.clip(p[f'G{s}'], 0, 1)[:, None]
            q[f'a{s}'] = p[f'a{s}'] * (1 - w) + into(p[f'A{s}']) * m * w
            N = p[f'N{s}'] if f'N{s}' in p else np.array([place.normal(*x[:2]) if y > .5 else (0, 0, 1) for x, y in zip(p[f'A{s}'], w[:, 0])])
            N = Q.unit(np.stack([smooth(N[:, j], 1.0, loop) for j in range(3)], 1)) if n > 8 else N
            nn = Q.rot(Q.conj(R), -N * flip) * m
            ahead = p.get(f'D{s}', np.array([[.18, 1, 0]]))
            dd = ahead - nn * (ahead * nn).sum(1, keepdims=True)
            q[f'n{s}'], q[f'd{s}'] = Q.unit(p[f'n{s}'] * (1 - w) + nn * w), Q.unit(p[f'd{s}'] * (1 - w) + Q.unit(dd) * w)
            q[f'c{s}'], q[f'e{s}'], q[f't{s}'], q[f'k{s}'] = p[f'c{s}'], p[f'e{s}'], p[f't{s}'], p[f'k{s}']
            v = np.clip(p[f'W{s}'], 0, 1)[:, None]
            stands = p[f'F{s}'].copy()                    # a heel that comes up lifts the ankle, the toes stay
            low = (stands[:, 2] < .16) & (p[f't{s}'] < 90) & (place.car is None or way[:, 2] < .3)
            stands[:, 2] += np.where(low, .14 * np.sin(np.radians(np.clip(p[f't{s}'], 0, 90))), 0)
            hip = c.heads()[:, self.r.idx['pelvis']]
            free = (hip + p[f'f{s}'] * m * self.k)
            q[f'f{s}'], q[f'w{s}'] = (free * (1 - v) + into(stands) * v) * m * (1, 1, 1 / self.k), np.ones(n)
        self.q = q
        self.arms(c, q)
        self.legs(c, q)
        if first is not None:
            c.blend(first.frame(0, n), 1 - ease(t * T / blend[0]))
        if last is not None:
            c.blend(last.frame(0, n), ease((t - blend[1]) / (1 - blend[1])))
        c.way, c.holds = way, {k: p[k] for k in ('Gl', 'Gr', 'Wl', 'Wr', 'tl', 'tr')}
        return c

    def pressure(self, s, p, on):
        return np.clip(self.p[f'G{s}'], 0., 1.)

    def arms(self, c, p):
        r, n = self.r, c.n
        # a hand that holds a place out of reach pulls the body along the plate, and down only a little
        H = c.heads()
        want = {}
        for s, k in (('l', 1), ('r', -1)):
            m = np.array([k, -1, 1])
            q = Q.mul(Q.frame(p[f'd{s}'] * m, p[f'n{s}'] * m), self.grip[s])
            want[s] = p[f'a{s}'] * m - Q.rot(q, self.palm[s]) - H[:, r.idx[f'upperarm_{s}']], self.holds(p[f'a{s}'])
        total = np.zeros((n, 3))
        for sigma in (2.6, 1.6, 1.0):
            for i in range(25):                              # each frame alone, then the way of the body gets smooth
                go = np.zeros((n, 3))
                for d, on in want.values():
                    d = d - total
                    go += Q.unit(d * (1, 1, .5)) * (np.maximum(np.linalg.norm(d, axis=1) - .97 * r.arm, 0) * on)[:, None] * .6
                total += go
                total[:, 2] = np.maximum(total[:, 2], -self.sinks)
                if np.abs(go).max() < 2e-3:
                    break
            total = np.stack([smooth(total[:, j], sigma, False) for j in range(3)], 1)
        c.P += total
        for s, k in (('l', 1), ('r', -1)):                   # a leg that hangs goes along
            p[f'f{s}'] = p[f'f{s}'] + total * (k, -1, 1 / self.k) * (1 - np.clip(self.p[f'W{s}'], 0, 1))[:, None]
        # a hand that still does not reach only points to its place: it holds nothing
        H = c.heads()
        for s, k in (('l', 1), ('r', -1)):
            m = np.array([k, -1, 1])
            q = Q.mul(Q.frame(p[f'd{s}'] * m, p[f'n{s}'] * m), self.grip[s])
            far = np.linalg.norm(p[f'a{s}'] * m - Q.rot(q, self.palm[s]) - H[:, r.idx[f'upperarm_{s}']], axis=1) - .985 * r.arm
            self.p[f'G{s}'] = np.where(far > .015, np.minimum(self.p[f'G{s}'], .9), self.p[f'G{s}'])
        keep = self.holds
        self.holds = lambda palm: np.zeros(n, bool)
        super().arms(c, p)
        self.holds = keep

    def legs(self, c, p):
        """The knee is square to the line from the hip to the ankle, ahead of it, and a bit out."""
        H = c.heads()
        for s, k in (('l', 1), ('r', -1)):
            m = np.array([k, -1, 1])
            hip = H[:, self.r.idx[f'thigh_{s}']] * m
            # an ankle that passes the hip stays under it, or the knee turns over
            under = hip[:, 2] - .14 + np.maximum(np.linalg.norm((p[f'f{s}'] - hip)[:, :2], axis=1) - .25, 0)
            p[f'f{s}'][:, 2] = np.minimum(p[f'f{s}'][:, 2], under / self.k)
            u = Q.unit(p[f'f{s}'] * (1, 1, self.k) - hip)
            to = np.stack([np.clip(p[f'k{s}'][:, 0], 0, 3), np.maximum(-u[:, 2], .15), u[:, 1]], 1)
            p[f'k{s}'] = np.stack([smooth(to[:, j], 2.0, False) for j in range(3)], 1) if c.n > 8 else to      # a foot that passes near the hip does not turn the knee over at once
        super().legs(c, p)

    def holds(self, palm):
        s = 'l' if palm is self.q['al'] else 'r'
        return self.p[f'G{s}'] > .98

    # ---- the trunk stays out of the plates
    def clear(self, make, place):
        """Makes a clip some times: what is still in the vehicle moves the pelvis out of it."""
        self.push = None
        r = self.r
        owner = self.skin.j[np.arange(len(self.skin.j)), self.skin.w.argmax(1)]
        soft = np.isin(owner, [r.idx[b] for b in ('pelvis', 'spine_01', 'spine_02', 'spine_03', 'thigh_l', 'thigh_r', 'neck_01', 'head', 'clavicle_l', 'clavicle_r')])
        h = hull(place.car)
        for i in range(10):
            c = make()
            v = self.at(c, place, self.skin.points(c)[:, soft])
            d = h.depth(v)
            deep = d.max(1)
            if deep.max() < .025:
                break
            step = np.zeros((c.n, 3))
            tops = np.array([[place.top(*q) for q in place.into(v[k][d[k] > .5 * deep[k]])[:, :2]] if deep[k] > .015 else [0] for k in range(c.n)], dtype=object)
            for k in np.nonzero(deep > .015)[0]:
                rise = (np.array(tops[k], float) - place.into(v[k][d[k] > .5 * deep[k]])[:, 2]).max()
                hip = self.p['P'][k] + self.push[k]
                if rise < 2.5 * deep[k] + .06 or hip[2] > place.top(hip[0], hip[1] + .1) + .12:
                    step[k, 2] = min(rise, .10) - .005
                else:
                    step[k, 1] = -deep[k]
            size = np.linalg.norm(step, axis=1)
            self.push = self.push + np.stack([smooth(np.where(size > 0, step[:, j], 0), 1.5, c.loop) for j in range(3)], 1) * .9
        self.push = None
        return c

    def at(self, c, place, p):
        """Points of the clip (n, m, 3) in the vehicle."""
        q = Q.rot(self.way_turn(c)[:, None], p) * (1, -1, 1) + c.way[:, None, :3]
        return place.out(q)

    @staticmethod
    def way_turn(c):
        return Q.mul(Q.axis(Z, c.way[:, 3]), Q.axis(X, -c.way[:, 4]))

    # ---- the pose in a slot
    def seat(self, way, place, go=False):
        """TOP at the root `way` of the space `place`: the changes for `ride`. `go` = the same on hands and knees."""
        o, f, z, yaw, up = way
        q = Q.mul(Q.axis(Z, yaw), Q.axis(X, -up))
        put = lambda p: Q.rot(q, np.array([p[0], -p[1], p[2]], float)) * (1, -1, 1) + (o, f, z)
        out = dict(way=tuple(way), P=tuple(put(GO_PEL if go else PEL)), rot=GO_ROT if go else ROT, spine=GO_SPINE if go else SPINE, head=GO_HEAD if go else HEAD)
        for s, k in (('l', 1), ('r', -1)):
            h, a = put((HAND[0] * k, HAND[1], 0)), put((ANKLE[0] * k, GO_ANKLE if go else ANKLE[1], ANKLE[2]))
            if place.car is not None:
                if go and place.car == BTR and place.yaw == 180 and place.top(*a[:2]) > 1.2:
                    # Clear the lip of the driver's hatch with the shin. The
                    # ankle has to land on its far side before the hip passes.
                    if place.top(a[0], a[1] + .18) > place.top(*a[:2]) + .035:
                        a[1] += .21
                    # Catch the high side of the hatch instead of reaching
                    # through it. Keep the palm clear of the seam on top.
                    if place.top(h[0], h[1] - .21) > place.top(*h[:2]) + .14:
                        h[1] -= .21
                    elif abs(place.top(h[0], h[1] + .015) - place.top(*h[:2])) > .038:
                        h[1] += .045
                h[2] = place.top(h[0], h[1])
                a[2] = place.top(a[0], a[1]) + ANKLE[2] - .02 if abs(place.top(a[0], a[1]) - z) < .45 else a[2]
            out.update({f'A{s}': tuple(h), f'G{s}': 1.0, f'F{s}': tuple(a), f'W{s}': 1.0, f't{s}': float(BACK), f'c{s}': .3, f'e{s}': (.9, -.4, .3), f'k{s}': (.15, 1, -.5)})
        return out

    def base_pose(self, way=(0, 0, 0, 0, 0)):
        out = pose(way=way, P=(0, 0, .86), **{f'{a}{s}': v for s, k in (('l', 1), ('r', -1)) for a, v in (('A', (.2 * k, .4, 1.0)), ('G', 0.0), ('F', (.11 * k, .0 if s == 'l' else .02, .10)), ('W', 1.0))})
        for s in 'lr':
            out.update({f'a{s}': (.24, .26, 1.0), f'd{s}': FREE['d'], f'n{s}': FREE['n'], f't{s}': 0.0, f'e{s}': (.9, -.4, -.4), f'f{s}': (.12, -.2, -.7)})
        return out

    def top(self):
        if not hasattr(self, '_top'):
            flat = Place(None, (0, 0, 0), 0)
            s = {**self.base_pose(), **self.seat((0, 0, 0, 0, 0), flat)}
            self.push = None
            c = self.ride(.2, [(0, s), (.2, s)], flat, None, None, shake=(0, 0, 0))
            low = min(self.skin.lowest(c))
            self._top = c
            self.low = low
        return self._top

    @staticmethod
    def lifted(steps):
        """A hand and a knee that go are over the middle of their way."""
        now = {}
        for i, (t, change) in enumerate(steps):
            if 'lift' in change:
                s, e = change.pop('lift')
                for k in (f'A{s}', f'F{e}'):
                    a, b = np.array(now[k]), np.array(steps[i + 1][1][k])
                    change[k] = tuple((a + b) / 2 + (0, 0, .07 + .5 * abs(a[2] - b[2])))
            now.update(change)
        return steps

    def slot_way(self, place, slot):
        """The root of a slot in the space of a start."""
        to = slot_place(place.car, slot)
        o, f, z = place.into(to.at)
        yaw = (to.yaw - place.yaw + 180) % 360 - 180
        return (o, f, z, yaw, fit(place.car, slot)['up'])

    # ---- the climbs
    def crawl(self, place, t0, t1, a, b, steps):
        """On hands and knees from the root `a` to `b`: a hand and the other knee go at a time."""
        a, b = np.array(a, float), np.array(b, float)
        out = []
        dt = (t1 - t0) / steps
        at = lambda k: a + (b - a) * np.clip(k, 0, 1)
        way = lambda k: self.on(place, at(k)) if k < 1 else tuple(b)
        for i in range(steps):
            s, e = ('l', 'r') if i % 2 == 0 else ('r', 'l')
            end = i >= steps - 2                   # the last step of each limb goes to its place in TOP
            to = self.seat(b, place) if end else self.seat(way((i + 1.5) / steps), place, True)
            now, then = self.seat(way((i + .5) / steps), place, True), self.seat(way((i + 1) / steps), place, True)
            side = 1 if s == 'l' else -1
            out.append((t0 + dt * (i + .5), dict(way=now['way'], P=tuple(np.add(now['P'], (-.03 * side, 0, .01))), rot=(68, -5 * side, 0), spine=(12, -5 * side, 0), head=(-34, 7 * side, 0),
                                                 **{f'G{s}': .75, f'c{s}': .15, f't{e}': 140.0})))
            out.append((t0 + dt * (i + 1), dict(way=then['way'], P=then['P'], rot=GO_ROT, spine=GO_SPINE, head=GO_HEAD, **{f'A{s}': to[f'A{s}'], f'G{s}': 1.0, f'c{s}': .35, f'F{e}': to[f'F{e}'], f't{e}': float(BACK)})))
            out[-2][1]['lift'] = (s, e)
        return out

    def on(self, place, way):
        """The root of a crawl lies on the plate: its height and slope from the knees to the hands."""
        o, f, z, yaw, up = way
        a = np.radians(yaw)
        ahead = np.array([np.sin(a), np.cos(a)])
        pts = [place.top(*(np.array([o, f]) + ahead * d)) for d in (-.25, 0, .4)]
        pts = [p for p in pts if abs(p - z) < .6] or [z]
        slope = np.degrees(np.arctan2(pts[-1] - pts[0], .65)) if len(pts) == 3 else up
        return (o, f, float(np.mean(pts)), yaw, float(np.clip(slope, -20, 32)))

    def low_climb(self, name):
        """On a hood or a trunk: the palms on the plate, one knee, the other one, then it turns to the pane."""
        c = CLIMBS[name]
        pl, T = start_place(c), c['T']
        end = self.slot_way(pl, c['slot'])
        lip = next(f for f in np.arange(.2, 1.2, .01) if pl.top(0, f) > .6)
        H = lambda o, f: pl.top(o, f)
        side = c['by'] in ('left', 'right')
        steps = [
            (0, self.base_pose()),
            (.22, dict(P=(0, .03, .84), rot=(8, 4, 0), spine=(12, 6, 0), head=(-10, 0, 6), ar=(.24, .42, 1.22), cr=.05, al=(.26, .30, 1.10), cl=.1)),
            (.42, dict(P=(0, .10, .78), rot=(16, 0, 0), spine=(24, 0, 0), Ar=(-.25, lip + .20, H(-.25, lip + .20)), Gr=1.0, cr=.3, al=(.24, .46, 1.20), cl=.05)),
            (.55, dict(P=(0, .12, .76), rot=(20, 0, 0), spine=(28, 0, 0), head=(6, 0, 0), Al=(.26, lip + .22, H(.26, lip + .22)), Gl=1.0, cl=.3, tl=15.0, tr=25.0)),
            (.82, dict(P=(.03, lip - .16, H(0, lip + .1) + .16), rot=(46, -6, 6), spine=(28, -4, 0), head=(-16, 0, 0), Fr=(-.18, lip - .20, H(-.18, lip + .06) - .10), tr=100.0, kr=(.5, 1, 0), Fl=(.12, .10, .24), tl=60.0)),
            (1.04, dict(P=(.05, lip + .04, H(0, lip + .1) + .36), rot=(56, -4, 6), spine=(18, 0, 0), Fr=(-.16, lip - .06, H(-.16, lip + .06) + .08), tr=130.0, Fl=(.15, lip - .26, H(0, lip + .1) - .34), tl=95.0, kl=(.5, 1, 0))),
            (1.26, dict(P=(0, lip + .20, H(0, lip + .1) + .43), rot=(62, 4, 0), spine=(14, 4, 0), head=(-28, 8, 0), Fl=(.14, lip - .02, H(.14, lip + .06) + .09), tl=140.0))]
        for t, k in ((0, 0), (.42, 0), (.82, .25), (1.04, .55), (1.26, .75)):
            f = (lip + .30) * k / .75
            z = H(0, lip + .15) * ease(np.array((t - .45) / .7))
            for x, s in steps:
                if x == t:
                    s['way'] = (0, f, float(z), 0, 0)
        for x, s in steps:
            s.setdefault('way', (0, 0, 0, 0, 0))
        steps += self.crawl(pl, 1.26, T - .34, steps[-1][1]['way'], end, 3 if side else 2)
        steps.append((T, self.seat(end, pl)))
        return self.clear(lambda: self.ride(T, steps, pl, self.base, self.top(), (.16, .92), seed=sum(map(ord, name))), pl)

    def high_climb(self, name):
        """On the BTR: it jumps to the edge, hangs, pulls the chest over it, swings a knee up and crawls on."""
        c = CLIMBS[name]
        pl, T = start_place(c), c['T']
        end = self.slot_way(pl, c['slot'])
        H = lambda o, f: pl.top(o, f)
        lip = next(f for f in np.arange(.15, 1.2, .01) if pl.top(0, f) > 1.2)
        hold = lip + {'rear': .10, 'front': .14}.get(c['by'], .24)           # the side leans in: the palms lie on the slope
        h = H(0, hold)
        g = lambda o: (o, hold, H(o, hold))
        on = next((f for f in np.arange(hold, hold + .4, .01) if abs(H(0, f) - H(0, f + .3)) < .07), hold)      # here a knee lies on the plate
        far = lambda o, d: (o, on + d, H(o, on + d))
        flat = H(0, on + .2)
        tall = h > 1.7
        # Keep the trailing boot back while the hands pull the trunk up.
        # Bring the hips over the knees only after both shins clear the lip.
        steps = [
            (0, self.base_pose()),
            (.25, dict(P=(0, .02, .74), rot=(12, 0, 0), spine=(20, 0, 0), head=(-34, 0, 0), al=(.26, .10, .80), ar=(.26, .12, .82), cl=.2, cr=.2)),
            (.46, dict(P=(0, .05, .98 if tall else .90), rot=(0, 0, 0), spine=(-6, 0, 0), head=(-24, 0, 0), al=(.24, .34, h + .10), ar=(.24, .36, h + .14), dl=(0, .4, 1), dr=(0, .4, 1), cl=.05, cr=.05, tl=40.0, tr=35.0, Fl=(.11, 0, .25), Fr=(-.11, .02, .23))),
            (.60, dict(P=(0, .08, h - .92 if tall else .92), Al=g(.25), Ar=g(-.25), Gl=1.0, Gr=1.0, cl=.6, cr=.6, spine=(4, 0, 0), head=(-10, 0, 0), Wl=0.0, Wr=0.0, fl=(.11, -.12, -.70), fr=(.11, .02, -.67), tl=55.0, tr=50.0)),
            (.84, dict(P=(.02, min(.02, hold - .50), max(h - .80, .90)), rot=(-6 if tall else 2, 5, 0), spine=(-4 if tall else 8, 4, 0), head=(-20, 0, 8), fl=(.12, -.02, -.70), fr=(.12, -.16, -.76), tl=40.0)),
            (1.10, dict(P=(-.02, hold - (.44 if tall else .50), h - .30), rot=(8 if tall else 18, -5, 0), spine=(14 if tall else 24, -4, 0), head=(-20, 0, -6), fl=(.12, -.20, -.74), fr=(.14, -.16, -.66), el=(1, -.3, .6), er=(1, -.3, .6), kr=(.4, 1, .1))),
            (1.36, dict(P=(0, on - .32, flat + .03), rot=(48, 4, 0), spine=(20, 4, 0), head=(-26, 8, 0), fl=(.13, -.22, -.72), fr=(.20, -.16, -.68), tl=70.0, tr=70.0)),
            (1.49, dict(P=(.03, on - .20, flat + .14), Al=(.27, (hold + on + .38) / 2, flat + .12), Gl=.6, fr=(.30, .04, -.35), tr=100.0)),
            (1.62, dict(P=(.05, on - .10, flat + .22), rot=(66, 6, 8), spine=(8, 4, 0), head=(-26, 0, 0), Al=far(.27, .38), Gl=1.0, cl=.4, Wr=1.0, Fr=(-.30, on - .16, H(-.26, on) + .04), tr=120.0, kr=(1, .5, .2))),
            (1.74, dict(P=(.04, on + .02, flat + .33), Ar=(-.27, (hold + on + .54) / 2, flat + .12), Gr=.6)),
            (1.86, dict(P=(.03, on + .14, flat + .42), rot=(64, 0, 4), spine=(14, 0, 0), head=(-22, -8, 0), Ar=far(-.27, .54), Gr=1.0, Fr=(-.17, on, H(-.17, on) + .075), tr=150.0, kr=(.3, 1, -.2), Wl=1.0, Fl=(.15, on - .30, flat - .16), tl=110.0)),
            (2.06, dict(P=(0, on + .213, flat + .484), rot=(66, 0, 0), spine=(14, 0, 0), Fl=(.14, on + .04, H(.14, on + .04) + .075), tl=float(BACK), tr=float(BACK), kl=(.65, 1, -.4), kr=(.65, 1, -.2)))]
        roots = {0: (0, 0), .25: (0, 0), .46: (0, 0), .60: (.02, .1), .84: (.03, .16), 1.10: (.12, h * .35), 1.36: (on * .6, flat * .62), 1.49: (on * .8, flat * .76), 1.62: (on, flat * .88), 1.74: (on + .12, flat * .95), 1.86: (on + .24, flat), 2.06: (on + .36, H(0, on + .3))}
        for x, s in steps:
            s['way'] = (0, *map(float, roots[x]), 0, 0)
        n = max(2, round(np.hypot(end[0], end[1] - on - .36) / .28))
        steps += self.crawl(pl, 2.06, T - .34, self.on(pl, steps[-1][1]['way']), end, n)
        steps.append((T, self.seat(end, pl)))
        return self.clear(lambda: self.ride(T, steps, pl, self.base, self.top(), (.16, .93), seed=sum(map(ord, name))), pl)

    def up_climb(self, name):
        """From the hood or the trunk over the pane to the roof."""
        c = CLIMBS[name]
        pl, T = start_place(c), c['T']
        end = self.slot_way(pl, c['slot'])
        a = self.seat((0, 0, 0, 0, fit(c['car'], c['start'])['up']), pl)
        steps = [(0, {**self.base_pose(), **a})] + self.crawl(pl, .08, T - .34, a['way'], end, 5) + [(T, self.seat(end, pl))]
        return self.clear(lambda: self.ride(T, steps, pl, self.top(), self.top(), (.10, .93), seed=sum(map(ord, name))), pl)

    def turret_climb(self):
        """Up on the roof of the turret, then on the belly until the head hangs over its front."""
        c = CLIMBS['BtrTurret']
        pl, T = start_place(c), c['T']
        end = self.slot_way(pl, c['slot'])
        a = self.seat((0, 0, 0, 0, fit(c['car'], c['start'])['up']), pl)
        mid = np.array(end) + (0, 0, 0, 0, 0)
        mid[:2] = np.array(end[:2]) * .62
        mid[3] = end[3] * .4
        last = {**self.lie(end), 'way': end}
        steps = [(0, {**self.base_pose(), **a})] + self.crawl(pl, .08, 1.16, a['way'], self.on(pl, tuple(mid)), 3) + [(1.56, dict(last, Gl=.2, Gr=.2)), (T, last)]
        return self.clear(lambda: self.ride(T, steps, pl, self.top(), self.sight(), (.10, .80), seed=5), pl)

    # ---- on the turret, before the sight
    def lie(self, way):
        """On the belly over the roof: the head and the arms hang over the front, the legs behind the turret stay over the deck."""
        o, f, z, yaw, up = way
        q = Q.axis(Z, yaw)
        put = lambda p: tuple(Q.rot(q, np.array([p[0], -p[1], p[2]], float)) * (1, -1, 1) + (o, f, z))
        out = dict(P=put((0, -.14, .135)), rot=(86, 0, 0), spine=(4, 0, 0), head=(62, 0, 0))
        for s, k in (('l', 1), ('r', -1)):
            out.update({f'A{s}': put((.37 * k, 1.04, -.23)), f'a{s}': (.37, 1.04, -.23), f'G{s}': 0.0, f'd{s}': (.1, .1, -1), f'n{s}': (.15, 1, 0), f'c{s}': .5, f'e{s}': (1, .5, .1),
                        f'F{s}': put((.17 * k, -.98, -.12)), f'W{s}': 1.0, f't{s}': 160.0, f'k{s}': (.5, .4, -1)})
        return out

    def sight(self):
        if hasattr(self, '_sight'):
            return self._sight
        pl = Place(BTR, np.add(TURRET, SLOTS[BTR][5]['turret']), 0)
        a = {**self.base_pose(), **self.lie((0, 0, 0, 0, 0))}
        steps = [(0, a), (.36, dict(rot=(86, 5, 3), head=(50, 16, 0), al=(.38, 1.01, -.18), ar=(.35, 1.06, -.26), cr=.8)), (.80, dict(rot=(86, 0, 0), head=(66, -8, 0), al=(.35, 1.06, -.25), ar=(.35, 1.02, -.18), cl=.8, cr=.4)),
                 (1.20, dict(rot=(86, -5, -3), head=(54, -16, 0), al=(.37, 1.04, -.27), ar=(.37, .98, -.24))), (1.6, a)]
        self._sight = self.clear(lambda: self.ride(1.6, steps, pl, None, None, shake=(2, 3, 5), seed=61, loop=True), pl).close()
        return self._sight

    # ---- in a slot
    def flat(self, T, steps, seed, loop=True, last=None, shake=(2, 3, 4)):
        pl = Place(None, (0, 0, 0), 0)
        self.push = None
        s = {**self.base_pose(), **self.seat((0, 0, 0, 0, 0), pl)}
        steps = [(0, s)] + steps + ([(T, s)] if loop else [])
        c = self.ride(T, steps, pl, None if loop else self.top(), last, (.08, .62), shake, seed, loop)
        return c.close() if loop else c

    def beat(self):
        """It comes up on its knees with both fists over the head, and the whole trunk falls on them."""
        up = dict(P=(0, -.12, .48), rot=(4, 0, 0), spine=(-12, 0, 0), head=(6, 0, 0), Gl=0.0, Gr=0.0, al=(.16, .02, 1.42), ar=(.16, .0, 1.46), dl=(0, -.3, 1), dr=(0, -.3, 1), nl=(0, 1, .3), nr=(0, 1, .3), cl=1.0, cr=1.0)
        down = {f'A{s}': (.14 * k, .42, .025) for s, k in (('l', 1), ('r', -1))}
        return self.flat(1.4, [
            (.16, dict(P=(0, -.19, .39), rot=(22, 4, 0), spine=(12, 6, 0), head=(-16, 0, 0), Gl=0.0, Gr=0.0, al=(.26, .34, .62), ar=(.24, .30, .72), cl=.8, cr=.8)),
            (.33, up),
            (HIT, dict(P=(0, -.15, .38), rot=(44, 0, 0), spine=(36, 0, 0), head=(-4, 0, 0), Gl=1.0, Gr=1.0, **down)),
            (.62, dict(P=(0, -.16, .36), rot=(46, -3, 0), spine=(37, -3, 0), head=(12, 0, 4))),
            (.86, dict(P=(.02, -.23, .30), rot=(46, 5, 3), spine=(22, 6, 0), head=(-22, 12, 8))),
            (1.12, dict(P=(0, -.23, .31), rot=(46, -3, 0), spine=(26, -4, 0), head=(-14, -10, 0), Gl=.6, Gr=.6, Al=(.22, .38, .025), Ar=(-.22, .38, .025), cl=.5, cr=.5))], 71)

    def brace(self, x):
        """Keep the other knee on the roof when one shoulder winds back.
        A planted fist beyond reach would pull the whole pelvis forward."""
        return (x, .68 * self.r.arm, .025)

    def fists(self):
        """One fist after the other, quick."""
        def arm(s, k, t):
            return [(t - .16, dict(P=(0, -.24, .37), rot=(50, -8 * k, 0), spine=(24, -20 * k, 0), head=(-6, 8 * k, 0), **{f'G{s}': 0.0, f'a{s}': (.30, .02, 1.10), f'd{s}': (.1, -.2, 1), f'n{s}': (0, 1, .2), f'c{s}': 1.0})),
                    (t, dict(P=(0, -.24, .30), rot=(49, 8 * k, 0), spine=(32, 12 * k, 0), head=(0, -4 * k, 0), **{f'G{s}': 1.0, f'A{s}': self.brace(.12 * k)})),
                    (t + .09, dict(P=(0, -.24, .30), rot=(50, 9 * k, 0)))]
        return self.flat(1.06, arm('r', -1, HITS[0]) + arm('l', 1, HITS[1]), 73)

    def hold(self):
        """The vehicle moves: flat on the plate, the fingers seek an edge, the head up."""
        low = dict(P=(0, -.20, .27), rot=(62, 0, 0), spine=(16, 0, 0), head=(-34, 0, 0), Al=(.31, .33, .004), Ar=(-.31, .31, .004), Dl=(.72, .62, 0), Dr=(.72, .62, 0), cl=.48, cr=.48, Fl=(.17, -.28, .075), Fr=(-.17, -.26, .075), kl=(.7, 1, -.1), kr=(.7, 1, -.1))
        pl = Place(None, (0, 0, 0), 0)
        self.push = None
        s = {**self.base_pose(), **self.seat((0, 0, 0, 0, 0), pl), **low}
        return self.ride(1.6, [(0, s), (.34, dict(P=(.05, -.19, .27), rot=(62, 5, 5), head=(-30, 14, 0))), (.74, dict(P=(.0, -.22, .28), rot=(60, -3, 0), Ar=(-.33, .35, .004), head=(-38, 0, 0))),
                               (1.16, dict(P=(-.05, -.19, .27), rot=(63, -6, -5), head=(-30, -14, 0))), (1.6, s)], pl, None, None, shake=(2, 3, 4), seed=77, loop=True).close()

    def slide(self, k):
        """`k` 1 = to its left, -1 = to its right, 0 = back: the legs go over the edge first, the fingers scrape along the plate, then it falls on its back."""
        T = 1.0
        # Pull the boot up before the toes turn down. The local targets
        # start at the same height as the releasing feet on the plate.
        lie = self.lying
        tuck = dict(Wl=0.0, Wr=0.0, kl=(.6, 1, 0), kr=(.6, 1, 0), tl=30.0, tr=30.0)
        fly = dict(Gl=0.0, Gr=0.0, cl=.1, cr=.1)
        if k:
            a, b = ('l', 'r') if k > 0 else ('r', 'l')
            steps = [(.12, dict(P=(.05 * k, -.16, .50), rot=(48, 8 * k, -14 * k), spine=(22, -8 * k, -8 * k), head=(-24, -14 * k, 0), cl=.47, cr=.47, Al=self.brace(.22), Ar=self.brace(-.22), Fl=(.15, -.22, .28), Fr=(-.15, -.22, .28), fl=(.16, -.10, -.23), fr=(.16, -.10, -.23))),
                     (LEAVES - .10, dict(tuck, P=(.10 * k, -.14, .54), rot=(38, 24 * k, -36 * k), spine=(16, -14 * k, -14 * k), head=(-20, -20 * k, 0), fl=(.22, .20, -.18), fr=(.22, .16, -.20), G=0,
                                         **{f'G{a}': 0.0, f'a{a}': (.62, .20, .50), f'd{a}': (.8, .3, .2), f'n{a}': (0, .2, -1), f'A{b}': (-.12 * k, .36, 0)})),
                     (.60, dict(fly, P=(.10 * k, -.02, .52), rot=(-6, 20 * k, -26 * k), spine=(14, 0, 0), head=(20, 0, 0), al=(.50, .20, .95), ar=(.50, .16, .98), dl=(.5, .4, .8), dr=(.5, .4, .8), fl=(.20, .46, -.46), fr=(.20, .30, -.56)))]
        else:
            steps = [(.14, dict(P=(0, -.24, .46), rot=(56, 0, 0), spine=(22, 0, 0), head=(-30, 0, 0), cl=.8, cr=.8, Fl=(.15, -.30, .27), Fr=(-.15, -.30, .27), Al=(.24, .33, 0), Ar=(-.24, .33, 0))),
                     (LEAVES - .10, dict(tuck, P=(0, -.30, .53), rot=(40, 0, 6), spine=(24, 6, 0), head=(-34, 0, 0), Gl=0.0, Gr=0.0, al=(.26, .46, .26), ar=(.26, .42, .30), dl=(0, .8, -.2), dr=(0, .8, -.2), fl=(.20, .16, -.20), fr=(.20, .10, -.22))),
                     (.60, dict(fly, P=(0, -.20, .52), rot=(-12, 0, 6), spine=(16, 0, 0), head=(16, 0, 0), al=(.40, .40, 1.05), ar=(.44, .36, 1.10), dl=(.3, .6, .7), dr=(.3, .6, .7), fl=(.18, .48, -.44), fr=(.18, .32, -.56)))]
        for _, x in steps:
            x.pop('G', None)
        steps.append((T, dict(steps[-1][1], P=(0, -.05, .30), rot=(-60, 0, 0))))
        return self.flat(T, steps, 81 + k, False, lie)

    def thrown(self):
        """The plate goes away under it: it flies with arms and legs in the air, over the back, and falls on it."""
        T = 1.0
        steps = [(.12, dict(P=(0, -.10, .48), rot=(16, 10, 10), spine=(0, 10, 0), head=(-20, 0, 0), Gl=0.0, Gr=0.0, al=(.46, .36, .66), ar=(.50, .30, .74), cl=.05, cr=.05, Fl=(.16, -.24, .255), Fr=(-.16, -.24, .255))),
                 (.30, dict(P=(0, -.06, .66), rot=(-20, 20, 22), spine=(-14, 14, 8), head=(-10, 10, 0), al=(.66, .06, 1.10), ar=(.60, .22, 1.30), dl=(.8, 0, .6), dr=(.6, .3, .8), Wl=0.0, Wr=0.0, fl=(.22, .26, -.34), fr=(.28, .02, -.40), tl=30.0, tr=60.0, kl=(.4, 1, 0), kr=(.6, 1, 0))),
                 (.60, dict(P=(0, 0, .60), rot=(-62, 10, 10), spine=(10, -8, 0), head=(26, 0, 0), al=(.62, .30, .70), ar=(.66, .10, .80), fl=(.24, .52, -.40), fr=(.20, .30, -.58), kl=(.2, 1, .4))),
                 (T, dict(P=(0, 0, .30), rot=(-86, 0, 0), spine=(4, 0, 0)))]
        return self.flat(T, steps, 91, False, self.lying)

    def make(self, only=()):
        out = {}
        for k, c in CLIMBS.items():
            fn = self.turret_climb if k == 'BtrTurret' else (lambda k=k: self.high_climb(k)) if k.startswith('Btr') else (lambda k=k: self.up_climb(k)) if 'Roof' in k else (lambda k=k: self.low_climb(k))
            if not only or k in only:
                out[k] = fn()
        for k, fn in dict(TopBeat=self.beat, TopFists=self.fists, TopHold=self.hold, TopSight=self.sight, TopSlideL=lambda: self.slide(1), TopSlideR=lambda: self.slide(-1), TopSlideB=lambda: self.slide(0), TopThrown=self.thrown).items():
            if not only or k in only:
                out[k] = fn()
        return out


def rider(d):
    m = Rider(d.r, d.name, d.skin, d.clip('Idle1'), d.clip('CrawlIdle'))
    m.lying = d.clip('LieBack')
    return m


def make(d):
    """The group of blender/build_clips.py."""
    return rider(d).make() if d.name in RIGS else {}
