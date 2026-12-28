"""The dead break a door (Kalkune #190). A clip stands on its root and faces the leaf: the face of the leaf is a plane, `far` metres ahead
(-Y). A blow lands at the time HIT of its clip, and the two blows of the fists change hands: the last pose of one is the first pose
of the other. The game shows the blow so that HIT is the time that the server gave. Metres are those of the world for all that
touches the door, so the knuckles of each skeleton meet the same place of the leaf."""
import numpy as np

from . import quat as Q
from .motion import FPS, Clip, X, Y, Z, ease, jitter, keys
from .clips import Maker

FAR = dict(avg=.62, thin=.62, fem=.60, fat=.68, siren=.80, brute=1.10, glutton=1.02)      # m from the root to the leaf
LOW = .95                       # the same for one that crawls
BACK, SIDE = .40, .65           # a helper stands so far behind the first one and beside it
HIT = .40                       # s: the contact in DoorHitR, DoorHitL and DoorLow
RAM = .90                       # in DoorRam
UP = 1.35                       # m: the middle of the hole; the fists land round it
PRESS = 44 / 30                 # s of the loop of a helper (15 rows a second)
STEP, STEP_S = 1.1, .70         # DoorEnter: the root goes so far in this time, by ease()
HANDS = ('DoorTest', 'DoorHitR', 'DoorHitL', 'DoorReachR', 'DoorReachL', 'DoorPressR', 'DoorPressL', 'DoorLow', 'DoorEnter')
CLIPS = dict(avg=HANDS, thin=HANDS, fem=HANDS, fat=HANDS, siren=('DoorTest', 'DoorHitR', 'DoorHitL', 'DoorReachR', 'DoorReachL', 'DoorEnter'),
             brute=('DoorRam', 'DoorEnter'), glutton=('DoorRam', 'DoorEnter'))
SLOW = {'DoorPressR', 'DoorPressL'}
CONTACT = dict(DoorHitR=HIT, DoorHitL=HIT, DoorLow=HIT, DoorRam=RAM)
INFO = {k: {'hit': v} for k, v in CONTACT.items()}
FLAT = dict(d=(.12, .25, 1), n=(0, 1, 0))         # a palm on the leaf: the way of the fingers, the way of the palm (out, ahead, up)
FIST = dict(d=(-.10, .75, -.10), n=(0, .15, -1))   # the knuckles ahead


def pose(**k):
    """pel = pelvis from its place at rest (x, ahead, up), rot, spine, head = degrees (forward, left, roll); for a side s: a = the palm or the knuckles
    (out, ahead, up) in metres, `ahead` from the leaf when `on` is 1 (0 = on it, + = through it), else from the root; d, n = the ways of the
    fingers and of the palm, c = curl, w = spread of the fingers, k = 1 the knuckles touch, e = pole of the elbow; f = how far the ball of the foot is
    from its place in Idle1 (out, ahead, up; the left foot stands ahead), t = heel up, y = toes out."""
    out = dict(pel=(0, 0, 0), rot=(0, 0, 0), spine=(0, 0, 0), head=(0, 0, 0))
    for s in 'lr':
        out.update({f'a{s}': (.26, .22, .85), f'on{s}': 0.0, f'd{s}': (0, .4, -1), f'n{s}': (-1, 0, 0), f'c{s}': .3, f'w{s}': .2, f'k{s}': 0.0,
                    f'e{s}': (.7, -.6, -.4)})
    out.update(fl=(0, 0, 0), tl=0.0, yl=8.0, fr=(0, 0, 0), tr=8.0, yr=20.0)
    out.update(k)
    return out


def hand(s, a, on=0.0, kind=None, c=.3, w=.2, k=0.0, e=(.8, -.5, -.5), **more):
    kind = {**(kind or {}), **more}
    return {f'a{s}': a, f'on{s}': on, f'c{s}': c, f'w{s}': w, f'k{s}': k, f'e{s}': e, **{f'{x}{s}': v for x, v in kind.items()}}


def mirror(p):
    """The same pose of the other side. The feet stay: a blow of the left fist comes from the same stand."""
    turn = lambda v: (v[0], -v[1], -v[2])
    out = {}
    for k, v in p.items():
        if k == 'pel':
            out[k] = (-v[0], v[1], v[2])
        elif k in ('rot', 'spine', 'head'):
            out[k] = turn(v)
        elif k[0] in 'fty':
            out[k] = v
        else:
            out[k[:-1] + ('r' if k[-1] == 'l' else 'l')] = v
    return out


# The palm of the other hand holds the body off the leaf while a fist comes back and strikes.
def rest(s):
    return hand(s, (.21, 0, 1.24), 1, FLAT, c=.14, w=.9, e=(1, -.45, -.55))


# the right fist hangs back, the left palm is on the leaf: the first pose of DoorHitR
READY = pose(pel=(-.03, -.02, -.05), rot=(5, -10, 2), spine=(6, -12, 4), head=(4, 14, 6), **rest('l'),
             **hand('r', (.34, .16, 1.28), 0, FIST, c=.6, d=(-.1, .7, .6), n=(-.5, .4, -.8), e=(.9, -.7, -.3)))


class Door(Maker):
    """`idle`, `prone` = Idle1 and CrawlIdle of the published file, the poses before and after."""

    def __init__(self, d):
        self.r, self.name, self.skin = d.r, d.name, d.skin
        rig = d.r
        self.k = rig.leg / .878
        self.size = rig.h('head')[2] / 1.64
        self.base, self.lies = d.clip('Idle1'), d.clip('CrawlIdle')
        self.far = FAR[d.name]
        r = self.r
        self.grip, self.palm, self.fist = {}, {}, {}
        for s, k in (('l', 1), ('r', -1)):
            f = r.way(f'hand_{s}')
            n = Q.unit(np.cross(f, Q.unit(r.h(f'index_01_{s}') - r.h(f'pinky_01_{s}')))) * k
            self.grip[s] = Q.conj(Q.frame(f, n))
            to = r.h(f'middle_01_{s}') - r.h(f'hand_{s}')
            self.palm[s] = .85 * to + n * .022 * self.size
            self.fist[s] = to + f * .030 * self.size - n * .010 * self.size

    def track(self, T, steps, loop=False):
        at, now = {}, {}
        for t, change in steps:
            now = {**now, **change}
            at[t / T] = now
        n = round(T * FPS) + 1
        return {k: keys(n, {t: p[k] for t, p in at.items()}, loop) for k in now}

    def clip(self, T, steps, shake=(0, 0, 0), seed=1, start=None, end=None, loop=False, root=None, late=2):
        """`start` = (s, clip): it comes out of the first frame of this clip, `end` = (from, clip): it ends in it. `root` = m that the game moves the body
        ahead. The head is `late` frames behind the shoulders."""
        p = self.track(T, steps, loop)
        n, z = len(p['pel']), self.size
        c = Clip(self.r, n, loop)
        c.t = t = np.linspace(0, 1, n)
        a, b, g = shake
        calm = 1 if loop else np.sin(np.pi * t) ** .5
        c.P[:] = p['pel'] * (z, -z, z)
        for ax, i in ((X, 0), (Z, 1), (Y, 2)):
            c.turn('pelvis', ax, p['rot'][:, i])
        c.spine(p['spine'][:, 0] + a * jitter(n, seed, 2, 6) * calm, p['spine'][:, 1] + b * jitter(n, seed + 1, 2, 5) * calm, p['spine'][:, 2] + a * jitter(n, seed + 2, 2, 5) * calm)
        c.level(.85, 0, 0, 0)
        lag = np.arange(n) - late
        lag = lag % (n - 1) if loop else np.maximum(lag, 0)
        h = p['head'][lag]
        c.neck(h[:, 0] + g * jitter(n, seed + 3, 3, 8) * calm, h[:, 1] + g * jitter(n, seed + 4, 2, 7) * calm, h[:, 2] + .7 * g * jitter(n, seed + 5, 2, 7) * calm)
        c.G = Q.unit(c.G)
        self.feet(c, p, root)
        self.arms(c, p, root)
        c.root = np.zeros(n) if root is None else root
        if start:
            c.blend(start[1].frame(0, n), 1 - ease(t * T / start[0]))
        if end:
            to = end[1].frame(0, n)
            c.blend(to, ease((t * T - end[0]) / (T - end[0])))
        return c.close() if loop else c

    def feet(self, c, p, root):
        args = {}
        go = 0 if root is None else root
        home = self.base.frame(0, 1).heads()[0]
        for s, k in (('l', 1), ('r', -1)):
            f, at = p[f'f{s}'], home[self.r.idx[f'ball_{s}']]
            ball = np.stack([at[0] + f[:, 0] * k, at[1] - f[:, 1] + go, f[:, 2]], 1)
            args[s] = (ball, p[f't{s}'], p[f'y{s}'])
        c.reach({s: (c.ankle_of(s, *a), np.ones(c.n)) for s, a in args.items()}, .985)
        for s, a in args.items():
            c.foot_at(s, *a)

    def arms(self, c, p, root):
        r, n = self.r, c.n
        z = self.size
        go = np.zeros(n) if root is None else root
        want, on = {}, {}
        for s, k in (('l', 1), ('r', -1)):
            m = np.array([k, -1, 1])
            on[s] = p[f'on{s}']
            a = p[f'a{s}']
            # on the leaf: metres of the world; else in the size of the body
            free = a * (z, z, z)
            leaf = a + np.stack([0 * go, self.far - go, 0 * go], 1)
            at = (free * (1 - on[s][:, None]) + leaf * on[s][:, None]) * m
            q = Q.mul(Q.frame(p[f'd{s}'] * m, p[f'n{s}'] * m), self.grip[s])
            touch = self.palm[s] * (1 - p[f'k{s}'][:, None]) + self.fist[s] * p[f'k{s}'][:, None]
            want[s] = (at - Q.rot(q, touch), q)
            up = np.clip((want[s][0] - c.heads()[:, r.idx[f'upperarm_{s}']]) / r.arm, -1.2, 1.2)
            c.turn(f'clavicle_{s}', Y, -k * np.clip(up[:, 2] + .15, 0, 1.2) * 20, True)
            c.turn(f'clavicle_{s}', Z, -k * np.clip(-up[:, 1], -.3, 1.1) * 14, True)
        # the shoulders come to a hand that does not reach the leaf: the back bends, the feet stay
        for _ in range(12):
            H, need = c.heads(), np.zeros(n)
            for s in 'lr':
                d = want[s][0] - H[:, r.idx[f'upperarm_{s}']]
                need = np.maximum(need, np.where(on[s] > .9, np.linalg.norm(d, axis=1) - .985 * r.arm, 0))
            if need.max() < 1e-3:
                break
            c.spine(np.degrees(need / .55) * .8)
            c.neck(-np.degrees(need / .55) * .6)
            c.G = Q.unit(c.G)          # turns about the own axes let the error of the length grow
        for s, k in (('l', 1), ('r', -1)):
            a, b, e = r.h(f'upperarm_{s}'), r.h(f'lowerarm_{s}'), r.h(f'hand_{s}')
            c.limb(f'upperarm_{s}', f'lowerarm_{s}', f'hand_{s}', want[s][0], p[f'e{s}'] * (k, -1, 1), np.cross(b - a, e - b))
            c.set(f'hand_{s}', want[s][1])
            c.fingers(s, p[f'c{s}'], p[f'w{s}'], .25, 11)

    # ---- the clips
    def test(self):
        """It meets the leaf, lays a hand on it and listens."""
        return self.clip(.5, [
            (0, pose(pel=(0, 0, -.02), rot=(6, 0, 0), spine=(12, 0, 0), head=(0, 0, 10), **hand('l', (.22, .34, 1.05), 0, FLAT, c=.25, w=.5), **hand('r', (.30, .20, .82)))),
            (.17, dict(pel=(-.02, .05, -.03), rot=(5, 6, 2), spine=(9, 6, 5), head=(2, 0, 16), **{**rest('l'), 'al': (.17, 0, 1.30)})),
            (.33, dict(pel=(-.02, .06, -.04), spine=(8, -2, 8), head=(6, -34, 20), cl=.05, **hand('r', (.32, .20, 1.0), 0, FIST, c=.45))),
            (.50, READY)], (1, 1, 2), 3, start=(.10, self.base))

    def hit(self, side):
        """The weight goes on the rear leg, the ribs turn, the fist lands with the whole body behind it."""
        steps = [
            (0, READY),
            (.13, dict(pel=(-.05, -.08, -.07), rot=(0, -18, 3), spine=(-5, -23, 8), head=(8, 26, 4), tr=2, tl=4, **hand('r', (.36, .02, 1.52), 0, FIST, c=.85, d=(-.1, .5, .9), n=(-.3, .9, -.3), e=(1, -.6, .1)))),
            (.23, dict(pel=(-.07, -.13, -.09), rot=(-4, -25, 5), spine=(-12, -32, 11), head=(14, 40, 0), **hand('r', (.33, -.04, 1.66), 0, FIST, c=.95, d=(-.15, .3, 1), n=(-.2, 1, -.1), e=(1, -.5, .3)))),
            (.333, dict(pel=(.0, .03, -.07), rot=(9, 6, -1), spine=(10, 6, -2), head=(4, 6, 6), tr=22, **hand('r', (.17, .30, 1.52), 0, FIST, c=1, k=1, d=(-.12, .8, .35), n=(-.1, .5, -.8), e=(1, -.2, .4)))),
            (.40, dict(pel=(.03, .08, -.10), rot=(13, 18, -4), spine=(24, 22, -8), head=(0, -8, 8), tr=32, **hand('r', (.07, 0, UP), 1, FIST, c=1, k=1, e=(1, -.1, .2)))),
            (.467, dict(pel=(.04, .11, -.13), rot=(14, 21, -5), spine=(28, 25, -9), head=(20, -10, 4))),
            (.53, dict(pel=(.02, .06, -.07), rot=(8, 15, -3), spine=(12, 16, -5), head=(-6, -10, 0), tr=22, onr=1, ar=(.12, -.05, 1.33), cr=.7, kr=.5)),
            (.70, mirror(READY))]
        # the other palm leaves the leaf after the contact, on its way back to its own blow
        steps[5][1].update(hand('l', (.22, -.03, 1.20), 1, FLAT, c=.2, w=.7, e=(1, -.45, -.55)))
        if side == 'l':
            steps = [(t, mirror(p)) for t, p in steps]
        c = self.clip(.7, steps, (1, 1, 2), 7 if side == 'r' else 13)
        c.hit = HIT
        return c

    def reach_in(self, side):
        """The fist went through: the hand opens in the room, feels for somebody, a splinter holds the sleeve, it comes back."""
        hit = dict(pel=(.03, .08, -.10), rot=(13, 18, -4), spine=(24, 22, -8), head=(0, -8, 8), tr=32.0, tl=4.0)
        steps = [
            (0, pose(**{**hit, **hand('l', (.22, 0, 1.20), 1, FLAT, c=.2, w=.7, e=(1, -.45, -.55)), **hand('r', (.04, .0, UP), 1, FIST, c=1, k=1, e=(1, -.1, .2))})),
            (.10, dict(pel=(.03, .14, -.08), spine=(20, 28, -8), head=(4, -24, 14), **hand('r', (.0, .17, UP), 1, FIST, c=.5, d=(0, 1, .05), n=(-.2, 0, -1), e=(1, -.3, -.2)))),
            (.20, dict(spine=(22, 34, -9), head=(-6, -34, 22), ar=(-.03, .28, UP + .03), cr=.0, wr=1.0, dr=(-.25, 1, .2))),
            (.27, dict(ar=(.05, .24, UP - .05), cr=.35, dr=(.3, 1, -.15), head=(2, -20, 16))),
            (.333, dict(spine=(19, 26, -7), ar=(.0, .13, UP), cr=.7, wr=.3)),
            (.40, mirror(READY))]
        if side == 'l':
            steps = [(t, mirror(p)) for t, p in steps]
        return self.clip(.4, steps, (0, 0, 2), 17, late=1)

    def press(self, side):
        """A helper beside the first one: a palm on his shoulder (`side` = the hand), the other one claws at the frame; it leans, slips, leans again."""
        far = self.far + BACK
        x, y = SIDE - .20, BACK + .13        # his shoulder from here (out is towards him: negative)
        o = 'l' if side == 'r' else 'r'
        near = lambda dx, dz, c: hand('r', (-x + dx, y, 1.40 + dz), 0, dict(d=(-.45, .8, .45), n=(-.25, .6, -.75)), c=c, w=.5, e=(.8, -.4, -.7))
        claw = lambda dx, dz, c, off=0.0: hand('l', (.20 + dx, far - .02 - off, 1.42 + dz), 0, dict(d=(.05, .35, 1), n=(0, 1, -.1)), c=c, w=.9, e=(1, -.3, -.5))
        z = self.size
        fix = lambda h: {k: (tuple(np.array(v) / z) if k[0] == 'a' else v) for k, v in h.items()}      # metres of the world
        P = lambda **k: k
        steps = [
            (0, pose(pel=(-.04, .20, -.10), rot=(20, -4, -3), spine=(20, -6, -4), head=(-12, 12, 12), fl=(.04, .10, 0), fr=(.03, -.18, 0), tr=38.0, **fix(near(0, 0, .35)), **fix(claw(0, 0, .3)))),
            (.36, P(pel=(-.06, .27, -.13), rot=(25, -8, -4), spine=(24, -10, -6), head=(-20, 18, 16), tr=46.0, **fix(near(.0, .0, .5)), **fix(claw(0, -.02, .5)))),
            (.80, P(pel=(-.01, .17, -.09), rot=(17, 2, 0), spine=(16, 2, 2), head=(4, -6, 4), tr=32.0, **fix(near(.03, .02, .25)), **fix(claw(.03, -.24, .75)))),
            (.97, P(pel=(-.02, .19, -.10), **fix(claw(.06, -.04, .2, .10)))),
            (1.13, P(pel=(-.05, .25, -.12), rot=(23, -5, -4), spine=(23, -8, -5), head=(-16, 10, 18), tr=43.0, **fix(claw(.0, .06, .15))))]
        if side == 'l':
            steps = [(t, mirror(p)) for t, p in steps]
        assert o
        return self.clip(PRESS, steps, (2, 2, 3), 23 if side == 'r' else 29, loop=True)

    def low(self, more=0.0):
        """One that crawls: an elbow carries the chest, the neck goes in, the shoulder strikes the foot of the leaf."""
        c = self.lies.frame(0, round(.7 * FPS) + 1)
        n = c.n
        c.t = t = np.linspace(0, 1, n)
        w = keys(n, {0: 0, .23 / .7: -1, .34 / .7: .3, .40 / .7: 1, .467 / .7: 1.03, .55 / .7: .5, 1: 0})      # −1 = back, 1 = on the leaf
        back, on = np.clip(-w, 0, 1), np.clip(w, 0, 1.1)
        r = self.r
        H = c.heads()
        c.P[:, 1] += .14 * back - (.14 + more) * on
        c.P[:, 2] += .02 * back + .05 * on
        c.turn('pelvis', Z, 6 * back - 5 * on)
        c.spine(-6 * back - 8 * on, -10 * back + 30 * on, 10 * back - 16 * on)
        shake = np.sin(np.arange(n) * 1.9) * keys(n, {0: 0, .5 / .7: 0, .58 / .7: 1, 1: 0})
        c.neck(26 * back + 34 * on, 18 * back + 34 * on + 14 * shake, 10 * shake - 14 * on)
        for s, k in (('l', 1), ('r', -1)):          # the hands stay where they lie
            a, b, e = r.h(f'upperarm_{s}'), r.h(f'lowerarm_{s}'), r.h(f'hand_{s}')
            at = H[:, r.idx[f'hand_{s}']] + np.stack([0 * on, .16 * on, 0 * on], 1)
            old = self.lies.frame(0, n).g(f'hand_{s}')
            c.limb(f'upperarm_{s}', f'lowerarm_{s}', f'hand_{s}', at, (k * .9, .5, .5), np.cross(b - a, e - b))
            c.set(f'hand_{s}', old)
        c.root = np.zeros(n)
        c.hit = HIT
        gap = self.gap(c, HIT, LOW)
        return c if more or abs(gap) < .01 else self.low(gap)

    def gap(self, c, s, far):
        """m between the body and the leaf at the time `s`."""
        y = self.skin.points(c, [round(s * FPS)])[0][:, 1]
        return far + np.partition(y, 6)[6]

    def ram(self, more=0.0):
        """The heavy ones: the head goes down, the hips drive, the right shoulder (a glutton: the chest and the belly) goes through."""
        fat = self.name == 'glutton'
        yaw = 8 if fat else 34
        tuck = lambda up=0.0: hand('r', (.14, .34, .92 + up), 0, dict(d=(-.8, .4, .3), n=(-.2, -.9, -.2)), c=.9, e=(1, .4, -.3))
        off = lambda a, u, o=.42: hand('l', (o, a, u), 0, dict(d=(0, .5, -.8), n=(-1, .1, 0)), c=.7, e=(1, -.6, 0))
        # how far the pelvis goes until the shoulder is on the leaf
        go = (self.far - (.46 if fat else .52) * self.size) / self.size + more
        c = self.clip(1.3, [
            (0, pose(pel=(0, 0, -.04), rot=(8, 0, 0), spine=(14, 0, 0), head=(0, 0, 0), **tuck(-.1), **off(.10, .85))),
            (.37, dict(pel=(-.03, -.16, -.16), rot=(12, -14, 4), spine=(26, -14, 8), head=(24, 16, 0), tl=0, tr=6, **tuck(-.12), **off(.42, 1.02))),
            (.55, dict(pel=(-.03, -.19, -.18), rot=(14, -16, 4), spine=(28, -16, 8))),
            (.70, dict(pel=(.0, .04, -.15), rot=(22, yaw * .4, -3), spine=(26, yaw * .3, -4), head=(16, -10, 0), tl=10, tr=40, **off(.05, .95))),
            (.80, dict(fr=(0, .32, .16), tr=20, tl=24)),
            (.90, dict(pel=(.02, go, -.17), rot=(22, yaw * .55, -6), spine=(18, yaw * .6, -8), head=(10, -30, 10), fr=(0, .66, 0), tr=0, tl=40, **tuck(.05), **off(-.25, .80, .5))),
            (1.0, dict(pel=(.03, go + .10, -.20), rot=(26, yaw * .6, -7), spine=(24, yaw * .6, -9), head=(26, -26, 6))),
            (1.07, dict(pel=(.02, go + .13, -.20), tl=52)),
            (1.18, dict(fl=(0, .40, .12), tl=40)),
            (1.3, dict(pel=(0, go + .30, -.12), rot=(20, 6, 0), spine=(24, 4, 0), head=(4, -4, 0), fl=(0, .82, 0), tl=0, tr=30, **tuck(-.05), **off(.35, .95)))],
            (1, 1, 2), 37, start=(.12, self.base))
        c.hit = RAM
        gap = self.gap(c, RAM, self.far)
        return c if more or abs(gap) < .01 else self.ram(gap / self.size)

    def enter(self):
        """The leaf is gone and nothing holds it any more: two steps to catch the weight, the arms ahead."""
        t = np.linspace(0, 1, round(.8 * FPS) + 1) * .8
        root = STEP * ease(t / STEP_S)
        big = self.name in ('brute', 'glutton')
        # the places of the feet are those of the floor: the root goes over them
        arm = lambda s, a, u, o=.24: hand(s, (o, a, u), 0, dict(d=(0, .8, .5), n=(0, .6, -.7)), c=.1, w=.9, e=(1, -.5, -.3))
        return self.clip(.8, [
            (0, pose(pel=(0, .10, -.06), rot=(16, 0, 0), spine=(22, 4, 0), head=(-10, 0, 0), tr=34, **arm('l', .62, 1.25), **arm('r', .55, 1.32))),
            (.10, dict(pel=(0, .16, -.10), rot=(24, 0, 0), fr=(0, .34, .10), tr=30, tl=20)),
            (.23, dict(pel=(-.02, .14, -.13), rot=(28, -4, 0), spine=(26, -6, 3), head=(-18, 6, 4), fr=(0, .74, 0), tr=0, tl=40, **arm('l', .70, 1.05), **arm('r', .50, 1.16, .34))),
            (.35, dict(pel=(-.01, .10, -.12), fl=(0, .60, .11), tl=30)),
            (.47, dict(pel=(.02, .06, -.11), rot=(20, 5, 0), spine=(22, 6, -3), head=(-12, -8, 0), fl=(0, STEP, 0), tl=0, tr=22, **arm('l', .50, .98, .36), **arm('r', .60, 1.02))),
            (.62, dict(pel=(0, .02, -.06), rot=(10, 0, 0), spine=(16, 0, 0), fr=(0, .95, .05), tr=16)),
            (.8, dict(pel=(0, 0, -.03), rot=(6, 0, 0), spine=(14, 0, 0), head=(0, 0, 8), fr=(0, STEP, 0), tr=4, **hand('l', (.26, .30, .86)), **hand('r', (.28, .24, .84))))],
            (1, 1, 3) if not big else (1, 1, 1), 41, end=(.62, self.base), root=root)

    def make(self):
        fn = dict(DoorTest=self.test, DoorHitR=lambda: self.hit('r'), DoorHitL=lambda: self.hit('l'), DoorReachR=lambda: self.reach_in('r'),
                  DoorReachL=lambda: self.reach_in('l'), DoorPressR=lambda: self.press('r'), DoorPressL=lambda: self.press('l'), DoorLow=self.low,
                  DoorRam=self.ram, DoorEnter=self.enter)
        return {k: fn[k]() for k in CLIPS[self.name]}


def make(d):
    return Door(d).make()
