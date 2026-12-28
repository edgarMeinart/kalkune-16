"""The clips in which a zombie dodges the fire of a player (Kalkune #191): a duck, a side step to each side, a low lunge, a stumble.
Each has a tell of 0.30 s that the shooter can read. The body of a clip stands on its root: `root` of a clip = the metres to the left
and ahead that the root has gone in each frame, and the game moves the zombie by it (dodge_clips.json). The places of the feet and
of the hands on the ground are in the space of the START, so a planted foot stays where it is."""
import numpy as np

from . import quat as Q
from .motion import FPS, Clip, X, Y, Z, ease, jitter, keys, smooth

CLIPS = {'thin': ('DodgeLeft', 'DodgeRight', 'DodgeDuck', 'DodgeLow', 'DodgeFail'), 'fem': ('DodgeLeft', 'DodgeRight', 'DodgeDuck', 'DodgeLow', 'DodgeFail'),
         'avg': ('DodgeDuck', 'DodgeFail')}
TELL = .30         # s before the body leaves the line


class Step:
    """A foot on the ground from `a` to `b` s at (out, ahead) m; it lands with the heel at `on` degrees (< 0 = on the heel) and leaves with
    the heel at `off`, which begins `roll` s before. `lift` = m over the ground on the way to this place."""

    def __init__(self, a, b, at, on=0.0, off=45.0, roll=.12, yaw=8.0, lift=.10):
        self.a, self.b, self.at, self.on, self.off, self.roll, self.yaw, self.lift = a, b, at, on, off, roll, yaw, lift


class Dodger:
    """`base` = {name: Clip} of the published clips; `skin` finds the lowest point of the body."""

    def __init__(self, rig, name, skin=None):
        self.r, self.name, self.skin = rig, name, skin
        self.k = rig.leg / .8775
        self.hip = rig.h('pelvis')

    # ---- helpers
    def begin(self, T):
        c = Clip(self.r, round(T * FPS) + 1)
        c.T, c.t = T, np.linspace(0, T, round(T * FPS) + 1)
        return c

    @staticmethod
    def at(c, pts):
        """A track through {second: value}."""
        return keys(c.n, {s / c.T: v for s, v in pts.items()})

    def go(self, c, side=None, speed=None):
        """The way of the root: `side` = {s: m to the left}, `speed` = {s: m/s ahead}."""
        fine = np.linspace(0, c.T, 40 * (c.n - 1) + 1)
        v = np.interp(fine, sorted(speed), [speed[s] for s in sorted(speed)])
        way = np.concatenate([[0], np.cumsum((v[1:] + v[:-1]) / 2 * np.diff(fine))])
        c.root = np.stack([self.at(c, side) if side else np.zeros(c.n), way[::40]], 1)
        return c

    def body(self, c, x, f, z, pitch, yaw, roll, bend, twist, tilt):
        """The pelvis against the root (m) with its turns, then the back; degrees."""
        a = lambda p: self.at(c, p)
        c.P[:, 0], c.P[:, 1], c.P[:, 2] = a(x) * self.k, -a(f) * self.k, a(z) * self.k
        c.turn('pelvis', X, a(pitch)).turn('pelvis', Z, a(yaw)).turn('pelvis', Y, a(roll))
        c.spine(a(bend), a(twist), a(tilt))
        return c

    def look(self, c, pitch, yaw, roll, hold=.9):
        """The face stays with the shooter; the turns are against this."""
        return c.level(hold, self.at(c, pitch), self.at(c, yaw), self.at(c, roll))

    def arm(self, c, s, way, pole, curl, claw=.45, lag=0, flex=None):
        """The wrist through {s: (out, ahead, up)} in arm lengths. A loose wrist follows its arm `lag` frames later."""
        off = self.at(c, way)
        c.hand_to(s, off, self.at(c, pole) if isinstance(pole, dict) else pole)
        loose = np.zeros(c.n)
        if lag:
            v = np.gradient(off[:, 1] * .7 + off[:, 2] * .7) * FPS
            v = np.concatenate([np.repeat(v[:1], lag), v[:-lag]])
            loose = np.clip(smooth(v, 1.0, False) * -14, -45, 45)
        c.wrist(s, 8 + loose + (self.at(c, flex) if flex else 0), 12)
        c.fingers(s, self.at(c, curl), .35, claw, 31)
        return c

    def feet(self, c, l, r, keep=.985):
        """Both feet go through their steps."""
        todo, args = {}, {}
        for s, steps in (('l', l), ('r', r)):
            k = 1 if s == 'l' else -1
            n, t = c.n, c.t
            pos, pitch, yaw, on = np.zeros((n, 3)), np.zeros(n), np.zeros(n), np.zeros(n, bool)
            for i, p in enumerate(steps):
                here = (t >= p.a - 1e-6) & (t <= p.b + 1e-6)
                pos[here, :2], yaw[here], on[here] = p.at, p.yaw, True
                pitch[here] = (p.on * (1 - ease((t - p.a) / .08)) + p.off * ease((t - p.b + p.roll) / p.roll) ** 1.3)[here]
                if i + 1 < len(steps):
                    q = steps[i + 1]
                    air = (t > p.b + 1e-6) & (t < q.a - 1e-6)
                    u = ((t - p.b) / (q.a - p.b))[air]
                    e = ease(u) * .75 + u * .25
                    pos[air, :2] = np.asarray(p.at) * (1 - e[:, None]) + np.asarray(q.at) * e[:, None]
                    pos[air, 2] = q.lift * self.k * np.sin(np.pi * u ** .85) ** 1.1
                    pitch[air] = p.off + (q.on - p.off) * ease(u / .9) + 10 * np.sin(np.pi * np.clip(u / .5, 0, 1)) * (p.off > 20)
                    yaw[air] = p.yaw + (q.yaw - p.yaw) * ease(u)
            c_ = np.stack([pos[:, 0] - c.root[:, 0], -(pos[:, 1] - c.root[:, 1]), pos[:, 2]], 1)
            args[s] = (c_, pitch, yaw * 1.0, on)
            todo[s] = (c.ankle_of(s, c_, pitch, yaw), on.astype(float))
        c.reach(todo, keep)
        for s, (p, pitch, yaw, on) in args.items():
            c.foot_at(s, p, pitch, yaw, lift_toe=np.clip(pitch, 0, 60) * np.where(on, 1, .4))
        c.contact = {s: a[3] for s, a in args.items()}
        return c

    def hand_down(self, c, s, at, a, b, blend=.10):
        """The fingers and the ball of the hand stand on the ground at `at` = (out, ahead) from `a` to `b` s."""
        k = 1 if s == 'l' else -1
        r = self.r
        w = ease((c.t - a + blend) / blend) * (1 - ease((c.t - b) / (blend * 1.4)))
        H = c.heads()
        now = H[:, r.idx[f'hand_{s}']]
        goal = np.stack([at[0] - c.root[:, 0], -(at[1] - c.root[:, 1]), np.full(c.n, .085 * self.k)], 1)
        goal = goal + now * 0
        to = now * (1 - w[:, None]) + goal * w[:, None]
        old = c.g(f'hand_{s}').copy()
        sh = H[:, r.idx[f'upperarm_{s}']]
        d = (to - sh) / r.arm
        up, lo, en = r.h(f'upperarm_{s}'), r.h(f'lowerarm_{s}'), r.h(f'hand_{s}')
        elbow = H[:, r.idx[f'lowerarm_{s}']] - (sh + now) / 2
        pole = Q.unit(elbow) * (1 - w[:, None]) + np.array([.9 * k, .35, .3]) * w[:, None]
        c.limb(f'upperarm_{s}', f'lowerarm_{s}', f'hand_{s}', sh + d * r.arm, pole, np.cross(lo - up, en - lo))
        f = r.way(f'hand_{s}')
        across = Q.unit(r.h(f'index_01_{s}') - r.h(f'pinky_01_{s}'))
        palm = Q.unit(np.cross(f, across)) * k
        flat = Q.mul(Q.frame(np.array([.35 * k, -1, -.75]), np.array([0, .75, -1.0])), Q.conj(Q.frame(f, palm)))
        c.set(f'hand_{s}', Q.slerp(old, np.broadcast_to(flat, old.shape), w))
        c.palms = getattr(c, 'palms', []) + [(s, a, b)]
        return c

    # ---- the clips
    def side(self, k):
        """The step to the left (k = 1) or to the right: the outer foot digs in, the body falls off it and is caught two steps later."""
        c = self.begin(1.0)
        deep = 1.15 if self.name == 'thin' else 1.0
        m = lambda d: {t: k * v for t, v in d.items()}
        self.go(c, m({0: 0, .24: -.01, .34: .12, .47: .55, .58: .76, .70: .85, 1: .85}), {0: 2.3, .13: 1.5, .30: .35, .50: .25, .72: .35, 1: 2.6})
        self.body(c,
                  m({0: 0, .13: -.02, .26: -.075, .38: -.01, .52: .05, .62: .07, .80: -.02, 1: 0}),
                  {0: .02, .13: -.07, .28: -.02, .45: 0, .60: .03, .80: .05, 1: .05},
                  {0: -.09, .13: -.12, .25: -.235, .37: -.075, .44: -.06, .60: -.25 * deep, .78: -.15, 1: -.09},
                  {0: 14, .13: 1, .28: 17, .42: 20, .60: 34, .80: 25, 1: 17},
                  m({0: 4, .16: -16, .28: -10, .42: 12, .60: 10, .80: -6, 1: 3}),
                  m({0: 0, .13: 2, .27: 15, .40: 20, .53: 6, .64: -9, .82: 1, 1: 0}),
                  {0: 14, .13: 10, .27: 26, .42: 12, .62: 38, .82: 26, 1: 17},
                  m({0: -6, .14: -20, .27: -14, .42: 16, .60: 22, .80: 4, 1: -8}),
                  m({0: 0, .13: -10, .27: -6, .40: 6, .54: 18, .66: 14, .84: -4, 1: 0}))
        late = .05 if k < 0 else 0          # the neck of the other side corrects later
        self.look(c, {0: -4, .13: -10, .28: 4, .42: 0, .58 + late: 24, .74 + late: 6, 1: -4},
                  m({0: 0, .14: 5, .30: 4, .46: -10, .62 + late: -6, .80 + late: 7, 1: 0}),
                  m({0: 0, .13: -12, .30: -5, .44: 17, .60 + late: -14, .78 + late: 5, 1: 0}))
        lead, trail = ('l', 'r') if k > 0 else ('r', 'l')
        if k > 0:
            self.arm(c, lead, {0: (.30, .42, -.45), .13: (.45, .45, -.40), .28: (.78, .22, -.28), .40: (.88, -.02, .02), .52: (.80, .10, -.12), .66: (.05, .50, -.78), .82: (.12, .62, -.42), 1: (.22, .66, -.14)},
                     (.7, -.6, -.3), {0: .2, .28: .08, .42: .02, .64: .35, 1: .15}, .6, 1)
            self.arm(c, trail, {0: (.42, -.10, -.62), .13: (.34, .42, -.12), .27: (.22, .46, -.02), .40: (.50, -.05, -.40), .50: (.62, -.52, -.28), .66: (.36, .34, -.82), .82: (.42, .10, -.72), 1: (.48, -.28, -.52)},
                     (.6, -.8, .1), {0: .35, .27: .5, .45: .15, .66: .3, 1: .4}, .3, 2)
        else:
            self.arm(c, lead, {0: (.44, -.18, -.58), .13: (.52, .20, -.55), .28: (.70, .42, -.30), .40: (.72, .30, .16), .54: (.86, .02, -.10), .70: (.30, .30, -.86), .84: (.40, .04, -.74), 1: (.48, -.26, -.54)},
                     (.8, -.4, -.4), {0: .3, .28: .1, .44: .05, .68: .4, 1: .35}, .5, 2)
            self.arm(c, trail, {0: (.24, .60, -.20), .13: (.20, .62, .04), .27: (.10, .50, .10), .40: (.30, .28, -.30), .52: (.74, -.22, -.44), .68: (.60, -.10, -.66), .84: (.24, .52, -.44), 1: (.20, .66, -.12)},
                     (.5, -.5, -.8), {0: .2, .27: .55, .5: .1, .7: .2, 1: .15}, .55, 2)
        out = lambda s, x: x if s == 'l' else -x          # out to the own side of the foot
        push = [Step(0, .02, (out(trail, .12), -.22), 30, 50, .02, 6), Step(.12, .345, (out(trail, .26), .42), -6, 52, .13, -6, .06),
                Step(.63, .915, (.85 * k + out(trail, .15), .40), 22, 50, .14, 10, .10), Step(1.12, 1.3, (.85 * k + out(trail, .10), 1.55), 0, 0, .1, 6, .16)]
        land = [Step(0, .185, (out(lead, .13), .10), 4, 38, .12, 10), Step(.495, .775, (.85 * k + out(lead, .24), .56), 8, 46, .12, 18, .13),
                Step(1.0, 1.3, (.85 * k + out(lead, .11), 1.22), -8, 0, .1, 6, .15)]
        return self.feet(c, *((land, push) if k > 0 else (push, land)))

    def duck(self):
        """The head goes out of the line. One forearm comes up over the face, the other hand hangs to the ground."""
        c = self.begin(.9)
        g, h = ('l', 'r') if self.name != 'fem' else ('r', 'l')          # the arm that covers, the arm that hangs
        k = 1 if g == 'l' else -1
        m = lambda d: {t: k * v for t, v in d.items()}
        self.go(c, None, {0: 1.3, .12: .45, .24: 0, .74: 0, .9: 1.0})
        self.body(c,
                  m({0: 0, .20: -.02, .43: -.05, .60: -.04, .78: .01, .9: 0}),
                  {0: 0, .12: -.05, .30: -.07, .45: -.12, .60: -.13, .78: 0, .9: .02},
                  {0: -.05, .10: -.03, .20: -.10, .30: -.19, .43: -.345, .53: -.385, .62: -.365, .77: -.14, .9: -.06},
                  {0: 8, .12: -2, .30: 16, .45: 30, .60: 32, .78: 20, .9: 10},
                  m({0: 0, .15: -6, .45: -12, .60: -10, .80: 2, .9: 0}),
                  m({0: 0, .30: 4, .46: 9, .62: 7, .80: -2, .9: 0}),
                  {0: 12, .11: 2, .22: 20, .30: 30, .44: 44, .58: 48, .70: 36, .80: 20, .9: 13},
                  m({0: 0, .30: -8, .46: -18, .62: -14, .82: 4, .9: 0}),
                  m({0: 0, .30: 4, .46: 12, .62: 10, .80: -3, .9: 0}))
        # the chin goes in first; before it rises it looks at the shooter
        self.look(c, {0: 0, .11: 24, .24: 20, .44: 38, .54: 32, .64: -2, .78: -10, .9: 0}, m({0: 0, .30: -4, .46: -14, .60: 6, .78: 3, .9: 0}),
                  m({0: 0, .10: -5, .44: 14, .60: -9, .78: -4, .9: 0}))
        self.arm(c, g, {0: (.25, .35, -.60), .12: (.34, .50, -.36), .22: (.30, .56, -.08), .32: (.08, .50, .16), .43: (-.10, .42, .34), .60: (-.12, .44, .32), .74: (.10, .55, -.05), .9: (.25, .42, -.55)},
                 {0: (.5, -.5, -.7), .2: (.8, -.1, -.5), .4: (.9, .25, -.15), .66: (.9, .25, -.15), .9: (.5, -.5, -.7)}, {0: .3, .14: .05, .3: .2, .47: .7, .64: .55, .9: .3}, .4, 1, {0: 0, .3: -10, .45: 30, .62: 20, .9: 0})
        self.arm(c, h, {0: (.28, .10, -.80), .13: (.44, .16, -.62), .30: (.62, .05, -.45), .46: (.52, .22, -.74), .62: (.46, .30, -.80), .78: (.34, .30, -.72), .9: (.28, .15, -.80)},
                 (.8, -.6, .1), {0: .3, .3: .1, .5: .2, .66: .5, .9: .3}, .4, 2)
        one = [Step(0, .9, (out_(g, .17), .34), 0, 0, .1, 12)]
        two = [Step(0, .9, (out_(h, .19), -.02), 0, 0, .1, 22)]
        c.sits = two[0]
        # the heel of the foot behind comes up under the weight
        self.feet(c, *((one, two) if g == 'l' else (two, one)))
        return c

    def low(self):
        """Under the aim and ahead: the shoulders fold, the back foot drives, the front foot catches, the fingers brush the ground."""
        c = self.begin(1.1)
        first, other = ('l', 'r') if self.name != 'fem' else ('r', 'l')
        k = 1 if first == 'l' else -1
        m = lambda d: {t: k * v for t, v in d.items()}
        self.go(c, None, {0: 2.0, .12: .8, .24: .3, .34: 1.4, .47: 3.6, .56: 3.2, .68: 1.1, .80: 1.0, 1.1: 3.0})
        self.body(c,
                  m({0: 0, .25: .02, .50: -.03, .70: -.03, 1.1: 0}),
                  {0: 0, .17: -.10, .32: -.02, .48: .06, .62: 0, .80: 0, 1.1: .04},
                  {0: -.09, .17: -.17, .29: -.33, .42: -.36, .58: -.44, .68: -.47, .90: -.20, 1.1: -.10},
                  {0: 14, .17: 10, .30: 34, .47: 50, .62: 46, .75: 42, .92: 27, 1.1: 17},
                  m({0: 0, .17: 8, .32: 10, .50: -10, .66: -14, .90: 4, 1.1: 0}),
                  m({0: 0, .30: -5, .50: 6, .68: 8, .90: -2, 1.1: 0}),
                  {0: 14, .17: 36, .30: 40, .47: 26, .62: 40, .72: 44, .90: 34, 1.1: 17},
                  m({0: 0, .17: 14, .32: 12, .50: -14, .68: -18, .90: 6, 1.1: 0}),
                  m({0: 0, .30: 4, .55: -8, .70: -4, 1.1: 0}))
        self.look(c, {0: 0, .17: 14, .30: 4, .47: -8, .60: 12, .74: 2, .92: -12, 1.1: -4}, m({0: 0, .30: -8, .52: 10, .72: -6, 1.1: 0}), m({0: 0, .17: 8, .34: -10, .55: 12, .74: -8, 1.1: 0}))
        self.arm(c, first, {0: (.26, .45, -.45), .17: (.34, -.10, -.60), .30: (.42, -.20, -.52), .47: (.24, .92, -.05), .60: (.16, .80, -.52), .72: (.24, .46, -.82), .90: (.34, .10, -.72), 1.1: (.24, .62, -.20)},
                 (.8, -.5, .1), {0: .25, .3: .4, .5: .02, .66: .12, .85: .45, 1.1: .15}, .6, 1, {0: 0, .47: -25, .66: 10, 1.1: 0})
        self.arm(c, other, {0: (.44, -.15, -.58), .17: (.42, .05, -.66), .32: (.50, .20, -.55), .52: (.55, .66, -.32), .67: (.34, .72, -.66), .80: (.36, .40, -.80), .96: (.46, -.20, -.60), 1.1: (.48, -.26, -.54)},
                 (.8, -.5, .1), {0: .3, .3: .3, .55: .05, .7: .15, .9: .4, 1.1: .4}, .5, 2, {0: 0, .52: -20, .70: 12, 1.1: 0})
        front = [Step(0, .30, (out_(first, .14), .30), -4, 34, .12, 8), Step(.57, .86, (out_(first, .15), 1.30), -10, 48, .15, 10, .08), Step(1.12, 1.3, (out_(first, .10), 2.55), 0, 0, .1, 6, .16)]
        rear = [Step(0, .02, (out_(other, .12), -.42), 30, 50, .02, 6), Step(.10, .47, (out_(other, .17), -.02), 26, 62, .20, 14, .05),
                Step(.74, 1.02, (out_(other, .14), 1.42), 14, 50, .14, 8, .10), Step(1.3, 1.4, (out_(other, .1), 2.9), 0, 0, .1, 6, .14)]
        return self.feet(c, *((front, rear) if first == 'l' else (rear, front)))

    def fail(self):
        """It wants to go aside, its toe catches, one knee gives way; a hand and the other foot hold it, then it comes up again."""
        c = self.begin(1.2)
        f, h = ('r', 'l') if self.name != 'fem' else ('l', 'r')         # the foot that catches and its side, the side it wanted to go
        k = 1 if h == 'l' else -1
        m = lambda d: {t: k * v for t, v in d.items()}
        self.go(c, None, {0: 1.2, .12: .5, .24: .1, .34: .5, .46: 1.0, .60: .1, .95: .05, 1.2: 1.0})
        self.body(c,
                  m({0: 0, .20: .09, .33: .05, .47: -.05, .62: -.08, .87: -.03, 1.03: .02, 1.2: 0}),
                  {0: 0, .15: -.03, .33: .03, .47: .06, .62: .02, .87: 0, 1.2: .02},
                  {0: -.05, .12: -.05, .22: -.11, .34: -.12, .47: -.33, .58: -.475, .66: -.475, .76: -.455, .92: -.24, 1.05: -.09, 1.2: -.05},
                  {0: 8, .20: 4, .34: 16, .47: 31, .59: 43, .75: 42, .92: 28, 1.06: 12, 1.2: 9},
                  m({0: 0, .20: 14, .36: 8, .50: -14, .64: -18, .88: -8, 1.06: 4, 1.2: 0}),
                  m({0: 0, .20: 9, .34: 4, .48: -10, .62: -12, .88: -4, 1.04: 5, 1.2: 0}),
                  {0: 12, .20: 6, .34: 18, .47: 38, .59: 55, .75: 54, .88: 31, 1.03: 10, 1.2: 12},
                  m({0: 0, .20: 14, .36: 6, .50: -16, .64: -20, .88: -6, 1.04: 8, 1.2: 0}),
                  m({0: 0, .20: -8, .36: 6, .50: -12, .64: -10, .90: 2, 1.04: -5, 1.2: 0}))
        self.look(c, {0: 0, .20: -6, .36: -8, .50: 26, .62: 44, .74: 30, .88: -8, 1.04: -4, 1.2: 0}, m({0: 0, .20: 12, .38: 10, .54: -8, .70: -10, .90: 5, 1.2: 0}),
                  m({0: 0, .20: 6, .38: -10, .54: 14, .70: 10, .90: -7, 1.2: 0}), .85)
        # the arm of the side that falls goes to the ground; the free one flies up and comes back too far
        self.arm(c, f, {0: (.26, .20, -.80), .20: (.30, .30, -.66), .36: (.50, .52, -.30), .48: (.36, .72, -.50), .60: (.26, .62, -.76), .84: (.28, .52, -.80), 1.0: (.24, .32, -.82), 1.2: (.26, .20, -.80)},
                 (.8, -.5, .1), {0: .3, .36: .05, .6: .08, .9: .4, 1.2: .3}, .3, 1)
        self.arm(c, h, {0: (.26, .10, -.80), .20: (.62, .25, -.42), .36: (.82, .20, .02), .50: (.86, .0, .34), .62: (.80, -.30, .18), .76: (.56, -.10, -.50), .92: (.36, .42, -.62), 1.06: (.30, .02, -.84), 1.2: (.26, .12, -.80)},
                 (.6, -.8, .1), {0: .3, .36: .1, .52: .0, .7: .25, 1.2: .3}, .3, 2)
        stand = [Step(0, .30, (out_(h, .13), .02), 0, 30, .10, 10), Step(.47, 1.3, (out_(h, .20), .62), -8, 0, .1, 16, .05)]
        catch = [Step(0, .16, (out_(f, .15), .20), 0, 40, .10, 12), Step(.33, 1.0, (out_(f, .17), .02), 34, 62, .5, 6, .035), Step(1.12, 1.3, (out_(f, .15), .50), 6, 0, .1, 14, .07)]
        self.feet(c, *((stand, catch) if h == 'l' else (catch, stand)))
        self.hand_down(c, f, (out_(f, .43), .60 + .02 * self.k), .60, .74)
        return c

    def make(self):
        fn = dict(DodgeLeft=lambda: self.side(1), DodgeRight=lambda: self.side(-1), DodgeDuck=self.duck, DodgeLow=self.low, DodgeFail=self.fail)
        return {n: fn[n]() for n in CLIPS.get(self.name, ())}


def out_(s, x):
    """`x` m out to the side of the limb `s` (+ = left)."""
    return x if s == 'l' else -x


def make(rig, name, base=None, skin=None):
    """{name: Clip} of the skeleton `name`."""
    return Dodger(rig, name, skin).make()
