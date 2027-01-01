"""A zombie pulls a player out of a car (Kalkune #186): the clips of both, made in one scene so that the hands meet the body.
The scene: the middle of the pelvis of the victim on the ground is 0, X = away from the car, Y = to the rear of the car (at a left door; a
right door is the same scene turned by half a turn), Z = up. A clip stands on its own root; the way of the root in the scene
(x, y, turn) is in pulls.json, and the game places both bodies by it. The victim ends on his back with the head away from the car, the
zombie on its knees beside his chest, at the side of the rear."""
import os

import numpy as np

from . import quat as Q
from .motion import FPS, Clip, X, Y, Z, ease, jitter, keys

OUT = 1.75                    # m from the middle of the car to the place where the pelvis lies
SEAT = (.292 - OUT, .547)     # the pelvis of the driver: x in the scene, height
GRIP = .35                    # m: the root of the zombie to the pane when it presses
T = dict(CarPress=1.2, CarOpen=.8, CarDrag=1.2, GroundPin=1.6, KnockedBack=.8, SeatDragged=1.2, GroundGuard=1.6, KickFree=.8, GroundRise=14 / 15)
SLOW = {'CarPress', 'CarOpen', 'GroundPin', 'KnockedBack'}
INFO = {'CarOpen': {'hit': .45}, 'KnockedBack': {'hit': .23}}
RIGS = ('avg', 'thin', 'fem')
GAME = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'data', 'glb', 'players')


class Actor:
    """A clip in the scene. `x`, `y`, `a` = the way of its root (m, degrees; 0 = it faces the front of the car, −90 = the car)."""

    def __init__(self, rig, name):
        self.r, self.name, self.T = rig, name, T[name]
        n = round(self.T * FPS) + 1
        self.c = Clip(rig, n, name in ('CarPress', 'GroundPin', 'GroundGuard'))
        self.k = rig.leg / .8775
        self.t = np.linspace(0, self.T, n)
        self.root(0, 0, 0)

    def at(self, p):
        """A track through {second: value}, or the same value in each frame; a track stays as it is."""
        if isinstance(p, dict):
            return keys(self.c.n, {s / self.T: v for s, v in p.items()}, self.c.loop)
        p = np.asarray(p, float)
        return p if p.ndim and p.shape[0] == self.c.n else np.broadcast_to(p, (self.c.n,) + p.shape)

    def root(self, x, y, a):
        self.x, self.y, self.a = self.at(x), self.at(y), self.at(a)

    def turn(self):
        return Q.axis(Z, self.a)

    def into(self, p):
        """A place of the scene for the clip."""
        d = np.asarray(p, float) - np.stack([self.x, self.y, np.zeros(self.c.n)], 1)
        return Q.rot(Q.conj(self.turn()), np.broadcast_to(d, (self.c.n, 3)))

    def out(self, bone, off=(0, 0, 0)):
        """A joint in the scene, and a point `off` from it in the rest axes of the bone."""
        i = self.r.idx[bone]
        p = self.c.heads()[:, i] + Q.rot(self.c.G[:, i], np.broadcast_to(np.asarray(off, float), (self.c.n, 3)))
        return Q.rot(self.turn(), p) + np.stack([self.x, self.y, np.zeros(self.c.n)], 1)

    def body(self, h, ahead=0, pitch=0, yaw=0, roll=0, bend=0, twist=0, tilt=0):
        """The height of the pelvis, how far it is ahead of the root, its turns, then the back."""
        c, a = self.c, self.at
        c.P[:, 2] = a(h) - self.r.h('pelvis')[2]
        c.P[:, 1] = -a(ahead) - self.r.h('pelvis')[1]
        c.turn('pelvis', X, a(pitch)).turn('pelvis', Z, a(yaw)).turn('pelvis', Y, a(roll))
        c.spine(a(bend), a(twist), a(tilt))

    def hand(self, s, p, pole=(.7, -.2, -.6), palm=None, curl=.45, w=None):
        """The wrist at the place `p` of the scene; `pole` of the elbow = (out, ahead, up) of the body; `palm` = where it looks in the scene;
        `w` = the part of it (the rest: as the arm hung before)."""
        c, r, k = self.c, self.r, 1 if s == 'l' else -1
        up, lo, en = r.h(f'upperarm_{s}'), r.h(f'lowerarm_{s}'), r.h(f'hand_{s}')
        to = self.into(p)
        if w is not None:
            w = self.at(w)[:, None]
            to = to * w + c.heads()[:, r.idx[f'hand_{s}']] * (1 - w)
        q = self.at(pole)
        far = c.limb(f'upperarm_{s}', f'lowerarm_{s}', f'hand_{s}', to, np.stack([q[:, 0] * k, -q[:, 1], q[:, 2]], 1), np.cross(lo - up, en - lo))
        if palm is not None:
            f = r.way(f'hand_{s}')
            n = Q.unit(np.cross(f, Q.unit(r.h(f'index_01_{s}') - r.h(f'pinky_01_{s}')))) * k
            look = Q.rot(Q.conj(self.turn()), np.broadcast_to(np.asarray(palm, float), (c.n, 3)))
            arm = c.heads()[:, r.idx[f'hand_{s}']] - c.heads()[:, r.idx[f'lowerarm_{s}']]
            way = Q.unit(arm - look * (arm * look).sum(1, keepdims=True) / np.maximum((look * look).sum(1, keepdims=True), 1e-6))
            old = c.g(f'hand_{s}').copy()
            flat = Q.mul(Q.frame(way, look), np.broadcast_to(Q.conj(Q.frame(f, n)), old.shape))
            c.set(f'hand_{s}', Q.slerp(old, flat, .75 if w is None else .75 * w[:, 0]))
        c.fingers(s, self.at(curl), .3, .25, 9)
        return far

    def foot(self, s, p, pitch=0, yaw=8, pole=None):
        """The ball of the foot at the place `p` of the scene."""
        self.c.foot_at(s, self.into(p), self.at(pitch), yaw, pole=pole)

    def ankle(self, s, p, pole, point=60):
        """A leg that does not stand: its ankle at `p` = (out, ahead, up) of the body, the toes `point` degrees down."""
        c, r, k = self.c, self.r, 1 if s == 'l' else -1
        q, e = self.at(p), self.at(pole)
        way = lambda v: np.stack([v[:, 0] * k, -v[:, 1], v[:, 2]], 1)
        c.limb(f'thigh_{s}', f'calf_{s}', f'foot_{s}', way(q) * self.k, way(e), X)
        c.straight(f'foot_{s}')
        c.turn(f'foot_{s}', X, self.at(point) * .7, True)

    def rest_on(self, skin, h=0.0, w=1.0):
        """The lowest point of the body lies on the ground (by the part `w` of it), and nothing is under it."""
        low = np.array(skin.lowest(self.c)) - h
        w = self.at(w)
        self.c.P[:, 2] -= np.where(low < 0, low, low * w)

    def way(self):
        return np.round(np.stack([self.x, self.y, self.a], 1), 4).tolist()


# ------------------------------------------------------------------------------------------------ the victim

LIES = -90.0
DRAG_X = {0: SEAT[0], .20: SEAT[0] - .03, .38: SEAT[0] + .22, .53: -.95, .80: -.38, 1.02: -.05, 1.2: 0}
DRAG_H = {0: SEAT[1], .20: .56, .38: .57, .53: .52, .80: .33, 1.02: .16, 1.2: .13}


def seat_dragged(r, skin=None):
    v = Actor(r, 'SeatDragged')
    v.root(DRAG_X, {0: 0, 1.2: 0}, {0: 0, .15: -4, .53: -68, .80: -88, 1.2: LIES})
    v.body(DRAG_H, 0, {0: -8, .20: 4, .38: -24, .53: -44, .80: -62, 1.02: -80, 1.2: -88}, 0, {0: 0, .20: 6, .38: 16, .53: 9, .80: -6, 1.2: 0},
           {0: 8, .20: 22, .38: 4, .53: 10, .80: 22, 1.02: 8, 1.2: 3}, {0: 0, .20: -14, .45: 12, .80: -8, 1.2: 0}, {0: 0, .20: -8, .45: 12, .80: 6, 1.2: 0})
    v.c.neck(v.at({0: 0, .12: -6, .30: 26, .53: 34, .80: 30, 1.0: 22, 1.10: -8, 1.2: 6}), v.at({0: 10, .2: 26, .5: -8, .9: 10, 1.2: 0}), v.at({0: 0, .3: 14, .6: -10, 1.2: 0}))
    # the feet stay in the footwell, catch the sill, then the heels slide
    k = v.k
    for s, late, side in (('l', 0, 1), ('r', .06, -1)):
        v.ankle(s, {0: (.10, .46, .12 / k), .25 + late: (.12, .44, .16 / k), .45 + late: (.10, .52, .34 / k), .62 + late: (.12, .62, .30 / k), .82 + late: (.15, .66, .10 / k), 1.2: (.16, .56, .10 / k)},
                {0: (.15, .6, 1), .5: (.25, .5, 1), 1.2: (.30, .3, 1)}, {0: 0, .4: 30, .8: -10, 1.2: -20})
    # the right hand braces on the pillar and slips, the left one beats at the arm that holds him
    v.c.hand_to('l', v.at({0: (.25, .55, -.55), .14: (.45, .55, .10), .34: (.55, .30, .45), .55: (.45, .45, .35), .80: (.55, .30, .40), 1.0: (.75, .1, .05), 1.2: (.45, .45, .05)}), (.8, -.2, -.4))
    v.c.hand_to('r', v.at({0: (.25, .60, -.50), .18: (.50, .70, .05), .27: (.62, .70, .15), .45: (.60, .82, .10), .60: (.50, .75, .30), .85: (.85, .10, .10), 1.05: (.80, .15, -.2), 1.2: (.45, .45, .05)}), (.8, -.2, -.5))
    for s in 'lr':
        v.c.fingers(s, v.at({0: .6, .15: .1, .4: .45, .8: .1, 1.2: .4}), .3, .2, 3)
    if skin:
        v.rest_on(skin, 0, {0: 0, .85: 0, 1.08: 1, 1.2: 1})
    return v


def lies(v, breath=1.0):
    n = v.c.n
    b = np.sin(2 * np.pi * np.arange(n) / (n - 1)) * breath
    v.root({0: 0}, {0: 0}, {0: LIES})
    v.body(.13, 0, -88, 0, 0, 3 + 2.2 * b, 2 * jitter(n, 4, 1, 3), 1.5 * jitter(n, 5, 1, 3))
    v.c.neck(16 + 3 * b + 3 * jitter(n, 6, 2, 4), 6 * jitter(n, 7, 1, 3), 4 * jitter(n, 8, 1, 2))
    for s, side in (('l', 0), ('r', .5)):
        push = .05 * np.sin(2 * np.pi * (np.arange(n) / (n - 1) + side))
        a = np.stack([np.full(n, .16), .52 + push, np.full(n, .10 / v.k)], 1)
        v.ankle(s, a, (.30, .3, 1), -20)


def ground_guard(r, z, skin=None):
    """`z` = the zombie over him: his hands stand against its collar bones."""
    v = Actor(r, 'GroundGuard')
    lies(v)
    if skin:
        v.rest_on(skin)
    hold(v, z)
    return v.c.close() and v


def hold(v, z, w=None):
    n = v.c.n
    shake = np.stack([.006 * jitter(n, 20 + i, 4, 7) for i in range(3)], 1)
    for s, o in (('l', 'l'), ('r', 'r')):
        # his left hand is at the head side of the zombie: its left collar bone
        i = np.linspace(0, z.c.n - 1, n).round().astype(int)
        p = z.out(f'upperarm_{o}')[i] * .55 + z.out('spine_03')[i] * .45 + (0, -.085, -.07)
        v.hand(s, p + shake, (.8, .1, .3), (0, 1, .3), .25, w)


def kick_free(r, z, skin=None):
    v = Actor(r, 'KickFree')
    v.root({0: 0}, {0: 0, .37: -.05, .8: -.12}, {0: LIES, .23: LIES + 14, .5: LIES + 24, .8: LIES + 6})
    v.body({0: .13, .23: .17, .37: .20, .60: .17, .8: .20}, 0, {0: -88, .23: -78, .37: -80, .60: -70, .8: -46}, 0, {0: 0, .23: -26, .37: -30, .60: 10, .8: 30},
           {0: 3, .23: 24, .37: 6, .60: 14, .8: 24}, {0: 0, .23: -12, .45: 8, .8: 16}, {0: 0, .37: -8, .8: 10})
    v.c.neck(v.at({0: 16, .23: 30, .5: 26, .8: 10}), v.at({0: 0, .37: -18, .8: -6}), v.at({0: 0, .8: 6}))
    if skin:
        v.rest_on(skin, 0, .6)
    # the sole meets its chest, then the leg is straight
    chest = z.out('spine_03')
    foot = chest + (-.02, -.16, -.10)
    push = v.at({0: (.05, .30, .42), .23: (.05, .30, .42), .37: (.02, .62, .50), .55: (-.10, .55, .30), .8: (-.55, .16, .02)})
    w = v.at({0: 0, .16: .2, .23: 1, .30: 1, .37: 0, .8: 0})[:, None]
    lie = v.at({0: (-.52, .16, .10), .16: (-.18, .20, .36), .8: (-.52, .16, .10)})
    first = v.at({0: 0, .14: .8, .2: 1, .8: 1})[:, None]
    goal = (push * (1 - w) + foot * w) * first + lie * (1 - first)
    q = v.into(goal) * (1, 1, 1)
    c = v.c
    c.limb('thigh_r', 'calf_r', 'foot_r', q, np.broadcast_to((-.3, -.5, 1.0), (c.n, 3)), X)
    c.straight('foot_r')
    c.turn('foot_r', X, v.at({0: 0, .2: -30, .4: 0, .8: 10}), True)
    v.ankle('l', {0: (.16, .52, .10), .3: (.20, .46, .10), .8: (.16, .40, .10)}, (.30, .3, 1), -20)
    hold(v, z, {0: 1, .18: 1, .34: 0, .8: 0})
    elbow = v.at({0: 0, .45: 0, .72: 1, .8: 1})
    v.hand('r', (.42, .36, .06), (.8, -.6, -.2), (0, 0, -1), .2, elbow)
    v.hand('l', (.22, -.34, .30), (.8, -.2, .2), None, .3, v.at({0: 0, .5: 0, .8: 1}))
    return v


def ground_rise(r, idle, skin=None):
    v = Actor(r, 'GroundRise')
    v.root({0: 0, .5: -.02, .9: 0}, {0: -.12, .4: -.10, .9: 0}, {0: LIES + 6, .30: LIES - 14, .9: LIES})
    v.body({0: .20, .20: .30, .40: .46, .57: .60, .73: .82, .9: .97}, {0: 0, .4: .02, .57: .03, .9: 0}, {0: -46, .20: -8, .40: 44, .57: 46, .73: 24, .9: 2}, 0,
           {0: 30, .20: 34, .40: 16, .6: 4, .9: 0}, {0: 24, .30: 26, .57: 22, .73: 14, .9: 4}, {0: 16, .3: -10, .7: 6, .9: 0}, 0)
    v.c.neck(v.at({0: 10, .3: -14, .57: -30, .75: -14, .9: 0}), v.at({0: -6, .3: 22, .62: -26, .9: 0}), 0)
    z = v.k
    hip = v.c.heads()[:, r.idx['pelvis'], 2] / z
    # the left foot comes under him first, the right knee is on the ground until then
    v.ankle('l', {0: (.16, .40, .10), .22: (.18, .30, .10), .40: (.15, .20, .10), .57: (.13, .14, .10), .9: (.11, .03, .10)}, {0: (.3, .4, 1), .4: (.25, 1, .5), .9: (.1, 1, .1)}, {0: -10, .4: 0, .9: 0})
    v.ankle('r', {0: (.14, .50, .12), .22: (.16, .05, .12), .40: (.14, -.34, .13), .57: (.13, -.28, .13), .73: (.12, -.05, .16), .9: (.11, -.02, .10)}, {0: (.3, .4, 1), .3: (.3, 1, .2), .9: (.1, 1, .1)}, {0: 0, .3: 70, .57: 60, .8: 10, .9: 0})
    v.hand('r', (.36, .30, .10), (.9, -.4, .1), (0, 0, -1), .1, {0: 1, .52: 1, .72: 0, .9: 0})
    v.hand('l', (.34, -.24, .10), (.9, -.4, .1), (0, 0, -1), .1, {0: 0, .14: .3, .30: 1, .48: 1, .66: 0, .9: 0})
    if skin:
        v.rest_on(skin, 0, {0: 1, .3: .6, .55: 0, .9: 0})
    if idle:
        v.c.blend(idle.frame(0, v.c.n), ease((v.t - .62) / .28))
    return v


# ------------------------------------------------------------------------------------------------ the zombie

KNEEL = (.34, .60)         # the root beside the chest of the victim
DOOR_X = 1.15 - OUT        # the root at the door


def at_pane(r, name):
    z = Actor(r, name)
    z.root({0: DOOR_X}, {0: 0}, {0: LIES})
    return z


def stand(z, wide=.13, ahead=.16):
    for s, k, d in (('l', -1, ahead), ('r', 1, -ahead * .8)):
        z.foot(s, np.stack([z.x - d, z.y + k * wide, np.zeros(z.c.n)], 1), 0 if d > 0 else 22)


def car_press(r):
    z = at_pane(r, 'CarPress')
    n, k = z.c.n, z.k
    beat = z.at({0: 0, .30: .3, .40: 1, .62: .6, .87: 1.25, 1.2: 0})
    z.body(.92 * k - .02 * beat, .02 + .05 * beat, 8 + 5 * beat, 4 * np.sin(2 * np.pi * z.t / 1.2), 0, 14 + 9 * beat, z.at({0: 0, .40: 9, .53: -9, .87: 14, 1.2: 0}), z.at({0: 3, .5: -4, 1.2: 3}))
    z.c.level(.7, 4 + 8 * beat, z.at({0: -6, .4: 8, .87: -10, 1.2: -6}), z.at({0: 10, .5: -8, .9: 12, 1.2: 10}))
    pane = DOOR_X - GRIP
    for s, y, t0 in (('r', .15, .40), ('l', -.15, .53)):
        off = z.at({0: .0, t0 - .16: .22, t0 - .02: .02, t0 + .02: 0, 1.2: 0})
        p = np.stack([np.full(n, pane + .09) + off, np.full(n, y) + .01 * jitter(n, 31, 1, 3), 1.14 * k - .05 * z.at({0: .3, t0: 0, t0 + .4: 1, 1.2: .3}) + off * .5], 1)
        z.hand(s, p, (.8, -.1, -.35), (-1, 0, .15), .06)
    stand(z)
    z.c.close()
    return z


def car_open(r):
    """The left hand stays on the pane, the right one goes to the handle at the rear of the door; it steps back with the leaf."""
    z = at_pane(r, 'CarOpen')
    z.root({0: DOOR_X, .45: DOOR_X, .8: DOOR_X + .10}, {0: 0, .45: .02, .8: .10}, {0: LIES, .8: LIES})
    k = z.k
    z.body({0: .91 * k, .27: .86 * k, .45: .88 * k, .8: .90 * k}, {0: .04, .27: .06, .45: -.02, .8: 0}, {0: 12, .27: 20, .45: 6, .8: 12}, 0, 0, {0: 20, .27: 32, .45: 12, .8: 26}, {0: 0, .27: 16, .45: -14, .8: 0}, {0: 0, .27: 10, .8: 0})
    z.c.level(.75, z.at({0: 6, .2: 20, .45: 4, .8: 12}), z.at({0: 0, .15: 14, .30: -10, .8: 0}), z.at({0: 0, .3: -12, .8: 8}))
    pane = DOOR_X - GRIP
    z.hand('l', z.at({0: (pane + .09, -.15, 1.12 * k), .36: (pane + .09, -.16, 1.10 * k), .55: (pane + .30, -.25, 1.05 * k), .8: (pane + .02, -.12, 1.06 * k)}), (.8, -.1, -.3), (-1, 0, .1), .15)
    z.hand('r', z.at({0: (pane + .09, .15, 1.12 * k), .27: (pane + .08, .22, .80), .45: (pane + .14, .22, .80), .62: (pane + .36, .06, .84), .8: (pane + .02, .12, 1.0)}), (.8, -.2, -.4), (-1, 0, .1), z.at({0: .1, .27: .75, .5: .75, .8: .3}))
    stand(z)
    return z


def car_drag(r, v):
    """`v` = the victim: the hands hold his shoulders."""
    z = Actor(r, 'CarDrag')
    k = z.k
    z.root({0: DOOR_X + .10, .20: DOOR_X + .06, .53: DOOR_X + .62, .80: .52, 1.0: .60, 1.2: KNEEL[0]}, {0: .10, .53: .10, .80: .30, 1.0: .52, 1.2: KNEEL[1]}, {0: LIES, .53: LIES + 6, .80: -58, 1.0: -22, 1.2: 0})
    z.body({0: .90 * k, .20: .80 * k, .53: .76 * k, .80: .74 * k, 1.0: .62 * k, 1.2: .47 * k}, {0: 0, .20: .10, .53: -.10, .80: -.06, 1.2: 0}, {0: 12, .20: 34, .53: 30, .80: 42, 1.2: 24}, 0, {0: 0, .4: -6, .8: 6, 1.2: 0},
           {0: 26, .20: 36, .53: 26, .80: 40, 1.2: 40}, {0: 0, .3: 10, .7: -10, 1.2: 0}, {0: 0, .5: -6, 1.2: 0})
    z.c.level(.6, z.at({0: 10, .4: -4, .8: 24, 1.2: 26}), 0, z.at({0: 6, .4: -14, .9: 10, 1.2: 0}))
    grips(z, v, {0: 0, .20: 1, 1.2: 1})
    steps(z)
    return z


def grips(z, v, w):
    n = z.c.n
    i = np.linspace(0, v.c.n - 1, n).round().astype(int)
    for s, o in (('l', (.05, .02, .07)), ('r', (-.05, .02, .07))):
        p = (v.out(f'upperarm_{s}') * .7 + v.out(f'lowerarm_{s}') * .3)[i] if z.name == 'CarDrag' else v.out(f'upperarm_{s}')[i]
        z.hand(s, p + o, (.8, .1, .2), (0, -.2, -1) if z.name != 'CarDrag' else None, .5, w)


def steps(z):
    """Two steps back, a turn, then the knees go down."""
    kneel_at = {'l': (.13, -.28, .10), 'r': (.13, -.30, .10)}
    for s, plan in (('l', ((0, .16), (.30, .52), (.72, .90))), ('r', ((0, .30), (.50, .70), (.86, .98)))):
        n, t, side = z.c.n, z.t, -1 if s == 'l' else 1
        at = np.zeros((n, 3))
        pitch = np.zeros(n)
        own = lambda i: np.array([z.x[i], z.y[i], 0]) + Q.rot(Q.axis(Z, z.a[i]), np.array([.13 * (1 if s == 'l' else -1), -.02, 0]))
        spots = [own(int(round((a + b) / 2 * FPS))) for a, b in plan]
        for j, (a, b) in enumerate(plan):
            here = (t >= a - 1e-6) & (t <= b + 1e-6)
            at[here] = spots[j]
            nxt = plan[j + 1] if j + 1 < len(plan) else (1.2 + 1e-3, 1.3)
            goal = spots[j + 1] if j + 1 < len(plan) else own(n - 1)
            air = (t > b + 1e-6) & (t < nxt[0] - 1e-6)
            u = ((t - b) / (nxt[0] - b))[air]
            at[air] = spots[j] * (1 - ease(u))[:, None] + goal * ease(u)[:, None]
            at[air, 2] = .07 * np.sin(np.pi * u) * (j + 1 < len(plan))
            pitch[air] = 28 * np.sin(np.pi * u)
        at[t >= 1.2 - 1e-6] = own(n - 1)
        # the end of the clip: the shin lies on the ground
        w = ease((t - .88) / .30)
        c, r = z.c, z.r
        kn = kneel_at[s]
        k = 1 if s == 'l' else -1
        low = np.stack([np.full(n, kn[0] * k), np.full(n, -kn[1]), np.full(n, kn[2])], 1) * z.k
        ground = c.ankle_of(s, z.into(at), pitch, 8)
        goal = ground * (1 - w[:, None]) + low * w[:, None]
        c.limb(f'thigh_{s}', f'calf_{s}', f'foot_{s}', goal, np.array([.10 * k, -1.0, 0]) * (1 - w[:, None]) + np.array([.15 * k, -1.0, -.35]) * w[:, None], X)
        c.set(f'foot_{s}', Q.axis(X, pitch * (1 - w) + 72 * w))
        c.straight(f'ball_{s}')


def kneels(z, h=.47, ahead=0):
    for s in 'lr':
        z.ankle(s, (.13, -.29, .10), (.15, 1, -.35), 0)
        z.c.set(f'foot_{s}', Q.axis(X, np.full(z.c.n, 72.0)))
        z.c.straight(f'ball_{s}')


def ground_pin(r, v):
    z = Actor(r, 'GroundPin')
    n, k = z.c.n, z.k
    z.root({0: KNEEL[0]}, {0: KNEEL[1]}, {0: 0})
    down = z.at({0: .40, .50: .65, .80: .50, 1.07: 1, 1.30: .85, 1.6: .40})
    z.body((.47 - .03 * down) * k, .05 * down, 24 + 10 * down, 0, 2 * jitter(n, 11, 1, 3), 40 + 14 * down, 5 * jitter(n, 12, 1, 3), 4 * jitter(n, 13, 1, 2))
    z.c.level(.55, 26 + 6 * down + 5 * jitter(n, 14, 3, 6), z.at({0: 0, .4: 14, 1.0: -8, 1.6: 0}), z.at({0: -10, .5: 12, 1.05: -14, 1.6: -10}))
    kneels(z)
    grips(z, v, 1.0)
    z.c.close()
    return z


def knocked_back(r, v, idle):
    z = Actor(r, 'KnockedBack')
    k = z.k
    z.root({0: KNEEL[0], .23: KNEEL[0], .37: KNEEL[0], .8: KNEEL[0] + .05}, {0: KNEEL[1], .23: KNEEL[1], .37: .95, .60: 1.75, .8: 2.05}, {0: 0, .8: 0})
    z.body({0: .47 * k, .23: .46 * k, .37: .60 * k, .60: .72 * k, .8: .88 * k}, {0: 0, .23: .02, .37: -.12, .60: -.16, .8: 0}, {0: 24, .23: 30, .37: -14, .60: -12, .8: 6}, 0, {0: 0, .37: 8, .6: -8, .8: 0},
           {0: 40, .23: 44, .37: 4, .60: 6, .8: 16}, {0: 0, .4: 18, .8: 0}, 0)
    z.c.level(.6, z.at({0: 26, .23: 10, .34: 44, .60: 4, .8: 0}), 0, z.at({0: 0, .4: 16, .8: 0}))
    n, t = z.c.n, z.t
    up = ease((t - .24) / .22)
    for s, k2, y0, late in (('l', 1, .10, 0), ('r', -1, -.02, .12)):
        kneel = np.stack([np.full(n, .13 * k2), np.full(n, .29), np.full(n, .10)], 1) * k
        plant = np.stack([z.x + .14 * k2, z.at({0: .75, .36 + late * .5: .85, .52 + late: 1.72 + y0, .8: 1.98 + y0 * 1.6}), z.at({0: .02, .30: .02, .42 + late * .6: .13, .54 + late: 0, .8: 0})], 1)
        ankle = z.c.ankle_of(s, z.into(plant), 6, 8)
        goal = kneel * (1 - up[:, None]) + ankle * up[:, None]
        z.c.limb(f'thigh_{s}', f'calf_{s}', f'foot_{s}', goal, np.array([.12 * k2, -1.0, -.2]), X)
        z.c.set(f'foot_{s}', Q.axis(X, 72 * (1 - up) + 6 * up))
        z.c.straight(f'ball_{s}')
    z.c.hand_to('l', z.at({0: (.3, .8, -.3), .3: (.4, .9, .1), .45: (.8, .3, .4), .65: (.9, .1, .1), .8: (.35, .4, -.6)}), (.8, -.3, -.4))
    z.c.hand_to('r', z.at({0: (.3, .8, -.3), .3: (.4, .9, .1), .48: (.9, .2, .2), .65: (.7, .3, -.1), .8: (.35, .35, -.7)}), (.8, -.3, -.4))
    grips(z, v, {0: 1, .20: 1, .32: 0, .8: 0})
    if idle:
        z.c.blend(idle.frame(0, z.c.n), ease((z.t - .62) / .18))
    return z


# ------------------------------------------------------------------------------------------------ the files

_scene = {}


def people(which='m'):
    """The victim `which` with his rig and skin: {clip: Actor}. His hands are made against the zombie avg."""
    from .check import read_clip
    from .glb import Glb
    from .rigfile import Skin, rig_of
    if which not in _scene:
        g = Glb(os.path.join(GAME, f'chars_{which}.glb'))
        r, node, R, P = rig_of(g)
        skin = Body(g, r)
        old = {a['name']: a for a in g.j['animations']}
        _scene[which] = dict(g=g, r=r, node=node, R=R, T=P, skin=skin, idle=read_clip(g, r, node, R, P, old['Idle']))
    return _scene[which]


class Body:
    """The skin of a player for `rest_on`: the points of the mesh `body`."""

    def __init__(self, g, rig):
        from .glb import DOWN
        n = next(n for n in g.nodes if n.get('name') == 'body')
        a = g.j['meshes'][n['mesh']]['primitives'][0]['attributes']
        names = [g.nodes[j]['name'] for j in g.j['skins'][n['skin']]['joints']]
        self.rig = rig
        self.p = Q.rot(Q.conj(DOWN), g.array(a['POSITION']))[::7]
        self.j = np.array([rig.idx[x] for x in names])[g.array(a['JOINTS_0']).astype(int)][::7]
        self.w = g.array(a['WEIGHTS_0'])[::7]
        self.tri = None

    def points(self, c, frames=None):
        H = c.heads()
        fr = range(c.n) if frames is None else frames
        out = np.zeros((len(fr), len(self.p), 3))
        off = self.p[:, None] - self.rig.head[self.j]
        for i, f in enumerate(fr):
            out[i] = ((H[f][self.j] + Q.rot(c.G[f][self.j], off)) * self.w[..., None]).sum(1)
        return out

    def lowest(self, c):
        z = self.points(c)[..., 2]
        return np.partition(z, 3, 1)[:, 3]


def victim(which, zombie):
    """All clips of the victim against the clips `zombie` = {name: Actor}."""
    p = people(which)
    return {'SeatDragged': seat_dragged(p['r'], p['skin']), 'GroundGuard': ground_guard(p['r'], zombie['GroundPin'], p['skin']),
            'KickFree': kick_free(p['r'], zombie['KnockedBack'], p['skin']), 'GroundRise': ground_rise(p['r'], p['idle'], p['skin'])}


def zombie(rig, idle):
    p = people('m')
    lying = Actor(p['r'], 'GroundGuard')
    lies(lying)
    lying.rest_on(p['skin'])
    return {'CarPress': car_press(rig), 'CarOpen': car_open(rig), 'CarDrag': car_drag(rig, seat_dragged(p['r'], p['skin'])), 'GroundPin': ground_pin(rig, lying),
            'KnockedBack': knocked_back(rig, lying, idle)}


def make(d):
    """{name: Clip} of the skeleton `d.name` (build_clips.py)."""
    if d.name not in RIGS:
        return {}
    return {k: a.c for k, a in zombie(d.r, d.clip('Idle1')).items()}
