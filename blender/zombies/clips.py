"""The clips of the zombies for one skeleton: motion capture of the Universal Animation Libraries (CC0) with a dead weight
on it, steps that keep the feet still, and key poses. `make(rig, name, skin)` -> {clip: Clip}; 30 frames per second."""
import numpy as np

from . import quat as Q, walker
from .motion import FPS, Clip, X, Y, Z, ease, jitter, keys, smooth, source, twitch, wave, widen

WALKER = ('Idle1', 'Walk1', 'Walk2', 'Walk3', 'AttackR', 'Bite', 'HitChest', 'Stagger')
COMMON = ('Idle1', 'Idle2', 'Walk1', 'Walk2', 'Walk3', 'Run1', 'Run2', 'Crawl', 'CrawlIdle', 'AttackR', 'AttackL', 'AttackBoth',
          'Bite', 'CrawlAttack', 'Bash', 'Scream', 'LieBack', 'LieFront', 'GetUpBack', 'GetUpFront', 'DigOut', 'Hide', 'Leap',
          'LeapLand', 'Stagger', 'FallCrawl', 'Eat', 'HitChest', 'HitHead')
EXTRA = {'brute': ('BruteWalk', 'Charge', 'Slam', 'Roar'), 'fem': ('Weep', 'SirenRun'), 'siren': ('Weep', 'SirenRun'),
         'fat': ('Spit', 'BellyWalk'), 'glutton': ('Spit', 'BellyWalk')}
LOOPS = {'Idle1', 'Idle2', 'Walk1', 'Walk2', 'Walk3', 'Run1', 'Run2', 'Crawl', 'CrawlIdle', 'Bash', 'LieBack', 'LieFront', 'Hide',
         'Leap', 'Eat', 'BruteWalk', 'Charge', 'Weep', 'SirenRun', 'BellyWalk'}
# wide = distance of the feet, out = degrees that the arms stand off the body, slow = length of the attacks, bend = hunch
STYLE = {
    'thin': dict(wide=.9, out=2, slow=.95, bend=6, v=1.0),
    'avg': dict(wide=1.0, out=4, slow=1.0, bend=0, v=1.0),
    'fem': dict(wide=.85, out=3, slow=.95, bend=0, v=1.0),
    'fat': dict(wide=1.5, out=30, slow=1.15, bend=-20, v=.85),
    'brute': dict(wide=1.35, out=12, slow=1.3, bend=10, v=1.0),
    'siren': dict(wide=.8, out=4, slow=1.1, bend=8, v=1.0),
    'glutton': dict(wide=1.55, out=32, slow=1.3, bend=-22, v=.85),
}


ARM = ('clavicle', 'upperarm', 'lowerarm', 'hand', 'thumb', 'index', 'middle', 'ring', 'pinky')


def sec(t):
    return round(t * FPS) + 1


class Maker:
    def __init__(self, rig, name, skin=None):
        self.r, self.name, self.st, self.skin = rig, name, STYLE[name], skin
        self.k = rig.leg / .86          # size of the steps
        self.base = None
        self.base = self.idle1().frame(0, 1)

    # ---- helpers
    def new(self, t, loop=False):
        c = Clip(self.r, sec(t), loop)
        c.t = np.linspace(0, 1, c.n)
        return c

    def hold(self, t):
        """The clip starts as the first frame of Idle1."""
        c = self.base.frame(0, sec(t))
        c.t = np.linspace(0, 1, c.n)
        return c

    def feet0(self):
        if self.name == 'avg':
            return {'l': (np.array([.123, -.245, 0]), 6), 'r': (np.array([-.14, -.04, 0]), 16)}
        w = self.st['wide']
        b = self.r.h('ball_l')
        L = self.r.leg
        return {'l': (np.array([abs(b[0]) * w, b[1] - .10 * L, 0]), 8), 'r': (np.array([-abs(b[0]) * w * 1.05, b[1] + .13 * L, 0]), 20)}

    def plant(self, c, l=None, r=None, pitch=(0, 0), yaw=(0, 0), bend=.985):
        """Both feet on the floor at their places (l, r = shifts (n, 3), pitch = heel up)."""
        f = self.feet0()
        args = {}
        for s, d, p, y in (('l', l, pitch[0], yaw[0]), ('r', r, pitch[1], yaw[1])):
            ball = f[s][0] + (0 if d is None else np.asarray(d, float))
            args[s] = (np.broadcast_to(ball, (c.n, 3)), p, f[s][1] + np.asarray(y, float))
        c.reach({s: (c.ankle_of(s, *a), np.ones(c.n)) for s, a in args.items()}, bend)
        for s, a in args.items():
            c.foot_at(s, *a)
        return c

    def low(self, c, arms):
        if self.skin is None:
            use = [i for i, b in enumerate(self.r.bones) if arms or not b.startswith(ARM)]
            return c.heads()[:, use, 2].min(1) - .06 * self.k
        return self.skin.lowest(c, None if arms else ARM)

    def floor(self, c, sig=2.0, lift=0.0, only_up=False, exact=False, arms=True):
        """Puts the lowest point of the skin (`arms` = False: without the arms) on the floor in each frame."""
        low = self.low(c, arms)
        need = lift - low
        if only_up:
            need = np.maximum(need, 0)
        c.P[:, 2] += need if exact or c.n < 4 else smooth(need, sig, c.loop)
        if not exact and c.n >= 4:      # what the smoothing left under the floor
            low = self.low(c, arms)
            left = np.maximum(lift - low, 0)
            c.P[:, 2] += smooth(widen(left, 2, c.loop), 1.0, c.loop)
        return c

    def arms_out(self, c, deg=None):
        d = self.st['out'] if deg is None else deg
        for s, k in (('l', 1), ('r', -1)):
            c.turn(f'upperarm_{s}', Y, -k * d)
        return c

    def ends(self, c, a=.12, b=.75, other=None):
        """Starts and ends in the pose of Idle1."""
        w = np.maximum(1 - ease(c.t / a) if a else 0 * c.t, ease((c.t - b) / (1 - b)) if b < 1 else 0 * c.t)
        o = other or self.base.frame(0, c.n)
        return c.blend(o, w)

    def gait(self, c, v, duty=.6, half=.5, width=1.0, lift=(.10, .10), off=(28, 28), land=(-8, -8), yaw=(8, 14), ahead=0.0,
             drag=(0, 0), keep=.985, soft=.55, drop=0.0, boot=None):
        """Steps: the left foot lands at t = 0, the right one at `half`. A foot on the floor goes back with exactly v m/s.
        `off` = degrees of the heel at the end of a step, `drag` = degrees of the heel of a foot that is drawn along."""
        T = (c.n - 1) / FPS
        k = self.k
        v = v * k
        c.speed = v
        c.P[:, 2] -= drop * k
        out = {}
        for i, (s, o) in enumerate((('l', 0.0), ('r', half))):
            sg = 1 if s == 'l' else -1
            b0 = self.r.h(f'ball_{s}')
            ph = (c.t - o) % 1.0
            dt = duty[i] if np.ndim(duty) else duty
            A = v * dt * T / 2
            on = ph < dt
            u = np.where(on, ph / dt, (ph - dt) / (1 - dt))
            m = -v * (1 - dt) * T * soft
            h = (2 * u ** 3 - 3 * u ** 2 + 1) * -A + (u ** 3 - 2 * u ** 2 + u) * m + (-2 * u ** 3 + 3 * u ** 2) * A + (u ** 3 - u ** 2) * m
            f = np.where(on, A * (1 - 2 * u), h) + ahead * k
            z = np.where(on, 0, lift[i] * k * np.sin(np.pi * u) ** 1.15)
            p1, p0 = off[i], land[i]
            st = np.where(u < .14, p0 * (1 - ease(u / .14)), p1 * ease((u - .55) / .45))
            sw = p1 + (p0 - p1) * ease((u - .15) / .8) + 14 * np.sin(np.pi * np.clip(u / .5, 0, 1)) * (p1 > 15)
            pitch = np.where(on, st, sw)
            if drag[i]:
                pitch = drag[i] + 6 * np.sin(2 * np.pi * ph)
                z = np.where(on, 0, .006 * k)
            ball = np.stack([np.full(c.n, abs(b0[0]) * width * self.st['wide'] * sg), b0[1] - f, z], 1)
            release = .6 if boot is None else .6 * ease(u / .31)
            toe = np.clip(pitch, 0, 60) * np.where(on, 1, 1 - release)
            out[s] = (ball, pitch, np.full(c.n, float(yaw[i])), on, toe)
        c.reach({s: (c.ankle_of(s, a[0], a[1], a[2]), a[3].astype(float)) for s, a in out.items()}, keep)
        for s, a in out.items():
            c.foot_at(s, a[0], a[1], a[2], lift_toe=a[4], heel_depth=.3 if boot is None else boot)
        c.contact = {s: a[3] for s, a in out.items()}
        return c

    def limp(self, c, s, sway=None, out=.16, ahead=.10, up=-.96, curl=.35):
        """An arm that only hangs and swings."""
        a = np.zeros(c.n) if sway is None else sway
        c.hand_to(s, np.stack([out + self.st['out'] / 60 + 0 * a, ahead + a, up + .25 * np.abs(a)], 1), (.35, -1, -.2))
        c.wrist(s, 12 + 20 * a, 20)
        c.fingers(s, curl, .1, .2, 3)
        return c

    def zwalk(self, c, amp=1.0, bones=None):
        """The upper body of the zombie walk, in step: the left foot lands at t = 0."""
        n = 60
        s = source(2)
        T = s.dur('Zombie_Walk_Fwd_Loop')
        _, J = s.pose('Zombie_Walk_Fwd_Loop', np.linspace(0, T, n, False))
        t0 = float(np.argmin(J['ball_l'][:, 1])) / n * T
        c.mocap(2, 'Zombie_Walk_Fwd_Loop', warp=(t0 + c.t * T) % T)
        c.P[:, :2] -= c.P[:, :2].mean(0)
        c.P[:, 2] *= .5
        c.spine(-9)
        c.P[-1] = c.P[0]
        return c

    # ---- standing
    def idle1(self):
        if self.name == 'avg':
            return walker.idle(self)
        c = self.new(3.0, True)
        T = source(2).dur('Zombie_Idle_Loop')
        c.mocap(2, 'Zombie_Idle_Loop', warp=c.t * T)
        c.P *= (0, 0, .35)
        c.spine(-15)
        c.P[:, 0] += .012 * self.k * wave(c.n, 1)
        c.spine(self.st['bend'] + 1.6 * wave(c.n, 1, .2), 1.5 * wave(c.n, 2, .1), 2.0 * wave(c.n, 1))
        self.arms_out(c)
        c.level(.35)
        c.neck(4 * wave(c.n, 1, .4), 5 * twitch(c.n, 5, 1) + 3 * wave(c.n, 1, .1), 9 + 6 * twitch(c.n, 8, 2, 3))
        for s in 'lr':
            c.fingers(s, .28 + .05 * wave(c.n, 1, .3 if s == 'l' else .7), .3, .35, 1)
        return self.plant(c.close())

    def idle2(self):
        """Hangs forward, sways, jerks its head."""
        c = self.new(4.0, True)
        w = wave(c.n, 1)
        c.P += np.stack([.035 * w, .02 * wave(c.n, 1, .25), np.full(c.n, -.05)], 1) * self.k
        c.turn('pelvis', X, 6 + 2 * w).turn('pelvis', Y, 3 * w)
        c.spine(26 + self.st['bend'] + 3 * wave(c.n, 1, .3), 6 * wave(c.n, 1, .15), -7 + 4 * w)
        c.neck(24 + 5 * wave(c.n, 1, .55) - 14 * twitch(c.n, 21, 2, 4), 9 * wave(c.n, 1, .8) + 16 * twitch(c.n, 4, 2, 4), 16)
        self.limp(c, 'l', .04 * wave(c.n, 1, .1))
        self.limp(c, 'r', .05 * wave(c.n, 1, .35), ahead=.2)
        c.turn('lowerarm_r', X, 10 * twitch(c.n, 9, 2, 3))
        return self.plant(c.close())

    # ---- walking
    def walk1(self):
        if self.name == 'avg':
            return walker.walk(self, 0)
        c = self.zwalk(self.new(1.1, True))
        c.spine(self.st['bend'] * .7 + 2 * wave(c.n, 2, .1), 5 * wave(c.n, 1, .05), 4 * wave(c.n, 1, .0))
        self.arms_out(c)
        c.level(.4)
        c.neck(3 * wave(c.n, 2, .3), 4 * wave(c.n, 1, .3), 12 + 3 * wave(c.n, 1))
        for s in 'lr':
            c.fingers(s, .3, .2, .3, 2)
        return self.gait(c, 1.2 * self.st['v'], .62, .5, 1.0, (.05, .085), (22, 30), (-3, -8), (16, 9)).close()

    def walk2(self):
        """Limps: the right leg is dead, the body falls over it."""
        if self.name == 'avg':
            return walker.walk(self, 1)
        c = self.new(1.1, True)
        fall = keys(c.n, {0: 0, .30: .1, .52: 1, .72: .45}, True)      # 1 = on the bad leg
        c.P[:, 2] = -(.035 + .055 * fall) * self.k
        c.P[:, 0] = (.05 * keys(c.n, {0: .4, .25: 1, .55: -1, .8: -.4}, True)) * self.k
        c.P[:, 1] = -.03 * fall * self.k
        c.turn('pelvis', X, 6 + 6 * fall).turn('pelvis', Z, 9 * wave(c.n, 1, .1)).turn('pelvis', Y, -9 * fall + 4)
        c.spine(16 + self.st['bend'] + 14 * fall, -10 * wave(c.n, 1, .12), 9 - 16 * fall)
        c.level(.55, 10)
        c.neck(8 * fall, 0, -18 + 8 * fall)
        c.hand_to('l', np.stack([.30 + .1 * fall, .30 - .35 * wave(c.n, 1, .05), -.62 - .05 * fall], 1), (.6, -.8, -.2))
        c.fingers('l', .25, .4, .45, 3)
        self.limp(c, 'r', -.10 + .22 * wave(c.n, 1, .3), out=.2)
        return self.gait(c, 1.5 * self.st['v'], (.64, .52), .52, 1.05, (.09, .02), (30, 12), (-8, 0), (6, 34), ahead=.02,
                         drag=(0, 24)).close()

    def walk3(self):
        """Arms stretched out to the prey."""
        if self.name == 'avg':
            return walker.walk(self, 2)
        c = self.zwalk(self.new(1.0, True))
        c.spine(self.st['bend'] * .6 + 4, 7 * wave(c.n, 1, .02), 4 * wave(c.n, 1, .1))
        for s, o in (('l', 0), ('r', .5)):
            w = wave(c.n, 1, o)
            up = -.02 if s == 'l' else -.14
            c.hand_to(s, np.stack([.06 + .04 * w + self.st['out'] / 120, .84 + .07 * wave(c.n, 1, o + .1), up + .07 * wave(c.n, 1, o + .3)], 1),
                      (.8, -.1, -.75))
            c.wrist(s, 18 + 12 * wave(c.n, 1, o + .45), 10)
            c.fingers(s, .12 + .1 * wave(c.n, 1, o), .7, .45, 4)
        c.level(.75, -4)
        c.neck(4 * wave(c.n, 2), 5 * wave(c.n, 1, .3), -14 + 4 * wave(c.n, 1))
        return self.gait(c, 1.3 * self.st['v'], .6, .5, .95, (.07, .06), (28, 24), (-6, -3), (9, 18)).close()

    # ---- running
    def run1(self):
        c = self.new(.6, True)
        b = wave(c.n, 2, .12)
        c.P[:, 2] = (-.05 + .035 * b) * self.k
        c.turn('pelvis', X, 16).turn('pelvis', Z, -13 * wave(c.n, 1, .22)).turn('pelvis', Y, 5 * wave(c.n, 1))
        c.spine(16 + .6 * self.st['bend'] + 3 * b, 26 * wave(c.n, 1, .22), 5 * wave(c.n, 1, .1))
        c.level(.85, -6)
        c.neck(5 * b, 8 * wave(c.n, 1, .3), 12)
        # one arm reaches, the other flaps
        w = wave(c.n, 1, .22)
        c.hand_to('l', np.stack([.22 + .05 * w, .62 + .24 * w, -.12 + .16 * w], 1), (.8, -.5, -.3))
        c.wrist('l', 15 * w, 10).fingers('l', .1, .8, .55, 5)
        c.hand_to('r', np.stack([.50 + .10 * w, .05 - .42 * w, -.48 + .22 * np.abs(w)], 1), (.6, -.7, .1))
        c.wrist('r', 30 * wave(c.n, 1, .4), 0).fingers('r', .2, .5, .5, 6)
        return self.gait(c, 4.6, .34, .5, .8, (.24, .20), (42, 38), (2, 2), (6, 12), ahead=.02, soft=.5).close()

    def run2(self):
        """Mad: bent low, both arms grab ahead, the head shakes."""
        c = self.new(.5667, True)
        b = wave(c.n, 2, .10)
        c.P[:, 2] = (-.11 + .04 * b) * self.k
        c.turn('pelvis', X, 27 + 3 * b).turn('pelvis', Z, -15 * wave(c.n, 1, .22))
        c.spine(26 + .5 * self.st['bend'] + 5 * b, 30 * wave(c.n, 1, .24), 9 * wave(c.n, 1, .05))
        c.level(.9, -14)
        c.neck(9 * wave(c.n, 3, .2), 9 * wave(c.n, 2, .3), 14 * wave(c.n, 1, .4))
        for s, o in (('l', .22), ('r', .72)):
            w = wave(c.n, 1, o)
            c.hand_to(s, np.stack([.18 - .06 * w, .60 + .36 * w, .06 + .26 * wave(c.n, 1, o + .2)], 1), (.95, -.1, -.1))
            c.wrist(s, -10 + 40 * wave(c.n, 1, o + .3), 5).fingers(s, .18 - .12 * w, .9, .7, 7)
        return self.gait(c, 5.2, .32, .5, .85, (.22, .26), (46, 46), (4, 4), (4, 4), ahead=.05, soft=.5).close()

    # ---- on the floor
    def prone(self, c, lift=0.0, arch=26, sway=0.0):
        """Lies on the belly, the chest up by `arch` degrees; the legs lie behind."""
        c.turn('pelvis', X, 87)
        c.turn('pelvis', Z, sway)
        c.spine(-np.asarray(arch, float), -.6 * np.asarray(sway, float), 0)
        for s, k in (('l', 1), ('r', -1)):
            c.turn(f'thigh_{s}', Z, k * 7 - .5 * np.asarray(sway, float))
            c.turn(f'foot_{s}', X, 74, True)
        c.P[:, 2] = -self.r.h('pelvis')[2] + .13 * self.k + np.asarray(lift, float)
        c.P[:, 1] = -self.r.h('pelvis')[1]
        return c

    def hand_on(self, c, s, pos, pole=(.8, -.3, .15), palm=True):
        """The wrist to a place in the world (n, 3), the palm on the floor."""
        r = self.r
        k = 1 if s == 'l' else -1
        for _ in range(2):      # the shoulder blade moves with the hand
            H = c.heads()[:, r.idx[f'upperarm_{s}']]
            d = (np.broadcast_to(pos, (c.n, 3)) - H) / r.arm
        c.hand_to(s, np.stack([d[:, 0] * k, -d[:, 1], d[:, 2]], 1), pole)
        if palm:
            f = r.way(f'hand_{s}')
            across = Q.unit(r.h(f'index_01_{s}') - r.h(f'pinky_01_{s}'))
            pn = Q.unit(np.cross(f, across)) * k
            want = Q.frame(np.array([.25 * -k, -1, -.12]), np.array([0, 0, -1.0]))
            c.set(f'hand_{s}', Q.mul(want, Q.conj(Q.frame(f, pn))))
        return c

    def crawl(self):
        c = self.new(1.2, True)
        self.prone(c, .02 * self.k * wave(c.n, 2, .1), 30 + 4 * wave(c.n, 2, .2), 8 * wave(c.n, 1, .02))
        c.level(.8, -4)
        c.neck(6 * wave(c.n, 2, .1), 7 * wave(c.n, 1, .1), 8)
        self.floor(c, 2, arms=False)
        self.legs_down(c)
        v = .85 * self.k
        T = 1.2
        duty = .56
        A = v * T * duty
        c.speed = v
        H = c.heads()
        for s, o in (('r', 0.0), ('l', .5)):
            k = 1 if s == 'l' else -1
            ph = (c.t - o) % 1
            on = ph < duty
            u = np.where(on, ph / duty, (ph - duty) / (1 - duty))
            m = -v * T * (1 - duty) * .6
            h = (2 * u ** 3 - 3 * u ** 2 + 1) * 0 + (u ** 3 - 2 * u ** 2 + u) * m + (-2 * u ** 3 + 3 * u ** 2) * A + (u ** 3 - u ** 2) * m
            f = np.where(on, A * (1 - u), h)
            sh = H[:, self.r.idx[f'upperarm_{s}']].mean(0)
            f0 = self.r.arm * .86 - A
            z = .035 * self.k + np.where(on, 0, .11 * self.k * np.sin(np.pi * u))
            x = abs(sh[0]) + .10 * self.k * (1 + .8 * np.where(on, 0, np.sin(np.pi * u)))
            self.hand_on(c, s, np.stack([k * x, sh[1] - f0 - f, z], 1), (.9, -.1, .35))
            c.fingers(s, np.where(on, .22, .1), .6, np.where(on, .35, .1), 8)
        return c.close()

    def crawl_idle(self, t=3.0):
        c = self.new(t, True)
        self.prone(c, 0, 24 + 3 * wave(c.n, 1), 4 * wave(c.n, 1, .3))
        c.level(.75, -6 + 5 * wave(c.n, 1, .2))
        c.neck(10 * twitch(c.n, 3, 2, 4), 14 * wave(c.n, 1, .1) + 12 * twitch(c.n, 12, 2, 4), 12)
        self.floor(c, 3, arms=False)
        self.legs_down(c)
        H = c.heads().mean(0)
        for s, a in (('l', .55), ('r', .74)):
            k = 1 if s == 'l' else -1
            sh = H[self.r.idx[f'upperarm_{s}']]
            self.hand_on(c, s, np.array([sh[0] + k * .10 * self.k, sh[1] - a * self.r.arm, .035 * self.k]), (.9, -.2, .3))
            c.fingers(s, .2 + .1 * wave(c.n, 2, .2 * k), .6, .4, 8)
        return c.close()

    def crawl_attack(self):
        c = self.new(1.2)
        idle = self.crawl_idle().frame(0, c.n)
        up = keys(c.n, {0: 0, .36: 1, .50: .35, .62: .2, 1: 0})
        hit = keys(c.n, {0: 0, .36: -.25, .49: 1, .62: .8, 1: 0})
        self.prone(c, .03 * up, 24 + 22 * up, -14 * up + 10 * hit)
        c.level(.8, -14 * up + 6 * hit)
        self.floor(c, 2, arms=False)
        self.legs_down(c)
        H = c.heads()
        sh = H[0, self.r.idx['upperarm_l']]
        self.hand_on(c, 'l', np.array([sh[0] + .10 * self.k, sh[1] - .52 * self.r.arm, .035 * self.k]), (.9, -.2, .3))
        c.hand_to('r', keys(c.n, {0: (.2, .7, -.3), .18: (.45, .35, .1), .36: (.55, .05, .62), .49: (-.02, .95, -.02), .6: (-.25, .8, -.32),
                                  1: (.2, .7, -.3)}), (.9, -.3, .1))
        c.wrist('r', keys(c.n, {0: 0, .36: -45, .49: 20, .6: 45, 1: 0}), 0).fingers('r', .15, .8, .6, 8)
        c.blend(idle, np.maximum(1 - ease(c.t / .16), ease((c.t - .7) / .3)))
        self.floor(c, 1.5, arms=False)
        c.hit = .49 * 1.2
        return c

    def legs_down(self, c, back=False):
        """Lets the legs of a lying body sink until the feet touch the floor (a round belly lifts the hips)."""
        if self.skin is None:
            return c
        for s in 'lr':
            z = self.skin.lowest(c, only=(f'calf_{s}', f'foot_{s}', f'ball_{s}'))
            z = np.full(c.n, z.mean()) if c.loop else smooth(z, 3, False)
            c.turn(f'thigh_{s}', X, np.degrees(np.arctan2(z, self.r.leg)) * (1 if back else -1))
        return c

    def lie_back(self):
        c = self.new(.5, True)
        c.P[:, 1] = Clip(self.r, 1).mocap(2, 'LayToIdle', warp=np.zeros(1)).P[0, 1]
        c.P[:, 2] = -self.r.h('pelvis')[2] + .15 * self.k
        c.turn('pelvis', X, -90).spine(4, 5, 6)
        c.neck(6, 42, 8)
        for s, k, a, kn in (('l', 1, 12, 0), ('r', -1, 5, 10)):
            c.turn(f'thigh_{s}', Z, k * a).turn(f'thigh_{s}', X, -kn).turn(f'calf_{s}', X, kn)
            c.turn(f'foot_{s}', X, 28, True).turn(f'foot_{s}', Y, -k * 32)
        self.floor(c, exact=True, arms=False)
        self.legs_down(c, True)
        H = c.heads()[0]
        for s, d, pole in (('l', (.42, -.72), (1, 0, .1)), ('r', (.72, .28), (.6, -.6, .1))):
            k = 1 if s == 'l' else -1
            sh = H[self.r.idx[f'upperarm_{s}']]
            self.hand_on(c, s, sh * (1, 1, 0) + np.array([k * d[0], d[1], 0]) * self.r.arm + (0, 0, (.045 if s == 'l' else .11) * self.k), pole, False)
            c.fingers(s, .35, .1, .3, 9)
        return c

    def lie_front(self):
        c = self.new(.5, True)
        self.prone(c, 0, -12 if self.name in ('fat', 'glutton') else 2, 0)
        c.neck(4, 62, 0)
        self.floor(c, exact=True, arms=False)
        self.legs_down(c)
        c.turn('calf_l', X, 7)
        H = c.heads()[0]
        for s, d, pole in (('l', (.30, .62), (.9, -.2, .1)), ('r', (.40, -.72), (.9, .1, .1))):
            k = 1 if s == 'l' else -1
            sh = H[self.r.idx[f'upperarm_{s}']]
            self.hand_on(c, s, sh * (1, 1, 0) + np.array([k * d[0], -d[1], 0]) * self.r.arm + (0, 0, .035 * self.k), pole)
            c.fingers(s, .25, .3, .3, 9)
        return self.floor(c, exact=True, arms=False)

    def get_up_back(self):
        c = self.new(2.4)
        T = source(2).dur('LayToIdle')
        # slow start, a jerk to the seat, a heavy last part
        c.mocap(2, 'LayToIdle', warp=np.clip(keys(c.n, {0: 0, .12: .06, .3: .36, .45: .5, .72: .8, .9: 1, 1: 1}), 0, 1) * T)
        c.neck(12 * twitch(c.n, 2, 2, 4), keys(c.n, {0: 38, .25: 0, 1: 0}), 10 * jitter(c.n, 4) * ease(c.t * 4) + 8)
        c.spine(keys(c.n, {0: 0, .3: 8, .6: 18, 1: 6}), 6 * wave(c.n, 2, 0, False), 0)
        for s in 'lr':
            c.fingers(s, .3, .4, .4, 9)
        lie = self.lie_back().frame(0, c.n)
        c.blend(lie, 1 - ease(c.t / .14))
        c.blend(self.base.frame(0, c.n), ease((c.t - .74) / .24))
        self.floor(c, 1.5)
        return self.settle(c, .82)

    def settle(self, c, a):
        """From the time `a` on the feet stand as in Idle1."""
        w = ease((c.t - a) / (1 - a) * 2.0)
        f = self.feet0()
        r = self.r
        H = c.heads()
        for s in 'lr':
            A = H[:, r.idx[f'foot_{s}']]
            B = c.ankle_of(s, f[s][0], 0, f[s][1])
            T = A * (1 - w[:, None]) + B * w[:, None]
            G0 = c.g(f'foot_{s}').copy()
            k = 1 if s == 'l' else -1
            hinge = X
            knee = H[:, r.idx[f'calf_{s}']] - (H[:, r.idx[f'thigh_{s}']] + A) / 2
            pole = Q.unit(knee) * (1 - w[:, None]) + np.array([.06 * k, -1, .1]) * w[:, None]
            c.limb(f'thigh_{s}', f'calf_{s}', f'foot_{s}', T, pole, hinge)
            q = Q.slerp(G0, np.broadcast_to(Q.axis(Z, f[s][1] * k), G0.shape), w)
            c.set(f'foot_{s}', q).set(f'ball_{s}', q)
        return c

    def rise(self, t, pts, start, end):
        """Key poses between the floor and standing. `pts` = {time: dict(z, y, pitch, spine, head, l, r (ball place, pitch),
        hl, hr (hand on the floor (x, y) or None))}, all metres for a leg of .86 m."""
        c = self.new(t)
        ts = sorted(pts)
        g = lambda f: keys(c.n, {a: f(pts[a]) for a in ts})
        k = self.k
        hip = self.r.h('pelvis')
        c.P[:, 2] = g(lambda p: p['z']) * k - hip[2]
        c.P[:, 1] = g(lambda p: p['y']) * k - hip[1]
        c.turn('pelvis', X, g(lambda p: p['pitch']))
        c.turn('pelvis', Z, g(lambda p: p.get('yaw', 0)))
        c.spine(g(lambda p: p['spine']), g(lambda p: p.get('twist', 0)), 0)
        c.level(.7, g(lambda p: p.get('head', 0)))
        for s in 'lr':
            b = g(lambda p: p[s][:3]) * k
            c.foot_at(s, b * (1 if s == 'l' else -1, 1, 1), g(lambda p: p[s][3]), 12,
                      pole=np.stack([np.full(c.n, .25 if s == 'l' else -.25), g(lambda p: p[s][4] if len(p[s]) > 4 else -1),
                                     g(lambda p: p[s][5] if len(p[s]) > 5 else -.2)], 1))
            H = c.heads()[:, self.r.idx[f'upperarm_{s}']]
            sg = 1 if s == 'l' else -1
            free = np.stack([H[:, 0] + sg * .22 * self.r.arm, H[:, 1] - .30 * self.r.arm, H[:, 2] - .80 * self.r.arm], 1)
            on = g(lambda p: float(p.get('h' + s) is not None))[:, None]
            last = [(.32, -.5)]
            place = g(lambda p: tuple(last.__setitem__(0, p['h' + s]) or last[0]) if p.get('h' + s) else last[0])
            floor = np.stack([sg * place[:, 0] * k, place[:, 1] * k, np.full(c.n, .035 * k)], 1)
            self.hand_on(c, s, floor * on + free * (1 - on), (.8, -.2, .2), False)
            c.wrist(s, -55 * on[:, 0], 0)
            c.fingers(s, .25, .5, .3, 10)
        if start is not None:
            c.blend(start.frame(0, c.n), 1 - ease(c.t / .16))
        if end is not None:
            c.blend(end.frame(0, c.n), ease((c.t - .80) / .19))
        return c

    PUSH = {     # belly -> hands and knees -> one foot -> standing
        0.0: dict(z=.13, y=0, pitch=87, spine=-4, l=(.13, .92, 0, 150, .1, -1), r=(.13, .92, 0, 150, .1, -1), hl=(.34, -.62), hr=(.34, -.55)),
        .24: dict(z=.22, y=.02, pitch=74, spine=-22, head=-14, l=(.13, .90, 0, 130, .1, -1), r=(.13, .88, 0, 130, .1, -1), hl=(.30, -.60), hr=(.32, -.52)),
        .44: dict(z=.44, y=.06, pitch=66, spine=6, head=8, l=(.14, .52, 0, 82, -.6, -1), r=(.15, .50, 0, 82, -.6, -1), hl=(.28, -.60), hr=(.30, -.52)),
        .62: dict(z=.50, y=.02, pitch=52, spine=22, head=4, twist=-8, l=(.14, -.30, 0, 0, -1, .4), r=(.15, .46, 0, 78, -.6, -1), hl=(.32, -.52), hr=None),
        .80: dict(z=.70, y=-.02, pitch=34, spine=30, head=8, l=(.13, -.22, 0, 0, -1, .2), r=(.14, .20, 0, 34, -1, 0), hl=None, hr=None),
        1.0: dict(z=.84, y=0, pitch=12, spine=20, l=(.10, -.20, 0, 0), r=(.11, .04, 0, 0), hl=None, hr=None),
    }

    def get_up_front(self):
        c = self.rise(2.5, self.PUSH, self.lie_front(), self.base)
        c.neck(8 * twitch(c.n, 6, 2, 4), 14 * twitch(c.n, 7, 3, 4), 0)
        self.floor(c, 1.6, arms=False)
        return self.settle(c, .80)

    def fall_crawl(self):
        """The leg gives way: knees, hands, belly."""
        pts = {
            0.0: self.PUSH[1.0],
            .22: dict(z=.62, y=.0, pitch=20, spine=18, twist=16, l=(.12, -.16, 0, 5), r=(.13, .24, 0, 40, -1, -.2), hl=None, hr=None),
            .42: dict(z=.44, y=-.02, pitch=36, spine=28, l=(.13, .38, 0, 70, -.8, -1), r=(.14, .48, 0, 80, -.6, -1), hl=(.32, -.58), hr=(.34, -.50)),
            .62: dict(z=.24, y=0, pitch=72, spine=-4, l=(.13, .84, 0, 120, 0, -1), r=(.13, .88, 0, 130, 0, -1), hl=(.33, -.62), hr=(.35, -.60)),
            1.0: dict(z=.14, y=0, pitch=86, spine=-22, l=(.13, .92, 0, 150, .1, -1), r=(.13, .92, 0, 150, .1, -1), hl=(.33, -.62), hr=(.35, -.66)),
        }
        c = self.rise(1.4, pts, self.base, self.crawl_idle())
        return self.floor(c, 1.4, arms=False)

    def dig_out(self):
        c = self.new(3.4)
        n, t = c.n, c.t
        size = self.r.h('head')[2] * 1.13
        k = self.k
        c.P[:, 2] = keys(n, {0: -1.42, .10: -1.12, .20: -1.0, .30: -.80, .38: -.76, .52: -.50, .60: -.47, .76: -.13, .86: -.10, 1: 0}) * size
        c.P[:, 1] = keys(n, {0: 0, .4: .02, .6: .10, .8: .06, 1: 0}) * k
        c.turn('pelvis', X, keys(n, {0: 0, .3: 6, .55: 30, .72: 38, 1: 8}))
        c.turn('pelvis', Y, 7 * jitter(n, 3, 3, 8) * np.sin(np.pi * t))
        c.spine(keys(n, {0: -6, .3: 14, .5: 26, .75: 28, 1: 8}), 14 * jitter(n, 6, 2, 6) * np.sin(np.pi * t), 0)
        c.level(.75, keys(n, {0: -34, .3: -10, .5: -14, 1: 0}))
        c.neck(10 * jitter(n, 8, 4, 9) * np.sin(np.pi * t), 12 * jitter(n, 9, 3, 7) * np.sin(np.pi * t), 0)
        kn = lambda s: 1 if s == 'l' else -1
        for s, first in (('r', 0.0), ('l', .09)):
            H = c.heads()[:, self.r.idx[f'upperarm_{s}']]
            up = H + np.stack([kn(s) * .10 * self.r.arm + 0 * t, -.12 * self.r.arm + .12 * jitter(n, 5 + kn(s), 3, 9), .98 * self.r.arm + 0 * t], 1)
            place = keys(n, {.2 + first: (.36, -.44, .03), .36: (.34, -.50, .03), .40: (.33, -.52, .14), .45: (.32, -.56, .03), .78: (.32, -.50, .03),
                             1: (.32, -.3, .3)}) * (kn(s) * k, k, k)
            w = (ease((t - .14 - first) / .10) * (1 - ease((t - .72) / .1)))[:, None]
            free = H + np.array([kn(s) * .24, -.34, -.78]) * self.r.arm
            goal = np.where((t < .5)[:, None], up, free) * (1 - w) + place * w
            self.hand_on(c, s, goal, (.95, -.3, .25), False)
            c.wrist(s, -60 * w[:, 0] - 25 * (t < .2) * jitter(n, 2, 4, 9), 0).fingers(s, .2 + .25 * jitter(n, 11 + kn(s), 3, 9) * (t < .5), .7, .5, 11)
        legs = {'l': {0: (.09, 0, 0, 40), .5: (.10, .05, 0, 45), .66: (.14, -.28, 0, 0), 1: (.12, -.26, 0, 0)},
                'r': {0: (.09, .05, 0, 45), .6: (.11, .30, 0, 55), .80: (.13, .24, 0, 40), .92: (.12, .02, 0, 0), 1: (.12, .02, 0, 0)}}
        for s in 'lr':
            b = keys(n, {a: p[:3] for a, p in legs[s].items()}) * (kn(s) * k, k, k)
            deep = keys(n, {0: 1, .5: 1, .70: 0, 1: 0}) if s == 'l' else keys(n, {0: 1, .62: 1, .82: 0, 1: 0})
            b[:, 2] += deep * (c.P[:, 2] + .04 * k)
            b[:, 2] = np.where(deep < .02, 0, np.minimum(b[:, 2], 0)) + .10 * k * np.sin(np.pi * np.clip((t - (.52 if s == 'l' else .7)) / .16, 0, 1))
            c.foot_at(s, b, keys(n, {a: p[3] for a, p in legs[s].items()}), 14)
        c.blend(self.base.frame(0, n), ease((t - .86) / .13))
        return self.settle(c, .86)

    # ---- hidden, leap
    def hide(self):
        c = self.new(3.4, True)
        c.mocap(1, 'Crouch_Idle_Loop', warp=c.t * source(1).dur('Crouch_Idle_Loop'))
        c.P[:, 2] = -(.40 + .006 * wave(c.n, 1)) * self.k * 1.0
        c.P[:, 1] = .05 * self.k
        c.spine(22 + 2 * wave(c.n, 1, .1), 6 * twitch(c.n, 31, 2, 3), 4 * twitch(c.n, 33, 2, 3))
        c.level(.6, 14)
        c.neck(0, 7 * wave(c.n, 1) + 20 * twitch(c.n, 35, 3, 3), 14 + 14 * twitch(c.n, 36, 2, 3))
        for s, o in (('l', .1), ('r', .5)):
            c.hand_to(s, np.stack([.02 + .02 * wave(c.n, 1, o), .46 + .02 * wave(c.n, 1, o), np.full(c.n, -.50)], 1), (.8, -.6, -.2))
            c.wrist(s, 45, 20).fingers(s, .4 + .15 * twitch(c.n, 40, 3, 3), .4, .5, 12)
        return self.plant(c.close(), pitch=(4, 38), l=(0, -.10 * self.k, 0), r=(0, .12 * self.k, 0))

    def leap(self):
        c = self.new(.8, True)
        w = wave(c.n, 1)
        c.P[:, 2] = .05 * self.k
        c.turn('pelvis', X, 46 + 2 * w)
        c.spine(-6 + 3 * wave(c.n, 2), 4 * w, 0)
        c.level(.9, -12)
        c.neck(4 * wave(c.n, 3), 0, 10)
        for s, o in (('l', 0), ('r', .5)):
            c.hand_to(s, np.stack([.24 + .03 * wave(c.n, 2, o), .84 + .05 * wave(c.n, 1, o), .22 + .08 * wave(c.n, 1, o + .2)], 1), (.9, -.2, .2))
            c.wrist(s, -30 + 10 * wave(c.n, 2, o), 0).fingers(s, .08, 1.0, .8, 13)
        L = self.r.leg
        H = c.heads()
        for s, a, b, p in (('l', -.10, -.62, 35), ('r', .42, -.78, 60)):
            k = 1 if s == 'l' else -1
            hip = H[:, self.r.idx[f'thigh_{s}']]
            foot = np.stack([hip[:, 0] + k * .03, hip[:, 1] + a * L + .02 * w, hip[:, 2] + b * L + .02 * w * k], 1)
            c.foot_at(s, foot, p, 5)
        return c.close()

    def leap_land(self):
        c = self.new(1.0)
        T = source(2).dur('NinjaJump_Land')
        c.mocap(2, 'NinjaJump_Land', warp=np.clip(.10 + c.t * 1.15, 0, T))
        c.spine(keys(c.n, {0: 5, .25: 26, .6: 14, 1: 0}), 0, 0)
        c.level(.6, -6)
        for s in 'lr':
            c.fingers(s, .2, .6, .5, 13)
        leap = self.leap().frame(0, c.n)
        leap.P[:, 2] += c.P[:, 2] * 0
        c.blend(leap, 1 - ease(c.t / .16))
        c.blend(self.base.frame(0, c.n), ease((c.t - .5) / .45))
        self.floor(c, 1.5)
        return self.settle(c, .55)

    # ---- hits
    def attack(self, side='r'):
        slow = self.st['slow']
        T = 1.20 * slow
        a, h = .45 / 1.20, .60 / 1.20
        c = self.new(T)
        n = c.n
        s, o = side, 'l' if side == 'r' else 'r'
        k = 1 if side == 'r' else -1       # +1: the body winds up to its right
        wind = keys(n, {0: 0, a * .75: .9, a: 1, h: -.75, h + .1: -1, .85: -.3, 1: 0})
        lean = keys(n, {0: 0, a: -1, h: 1, h + .1: 1.15, 1: 0})
        c.P[:, 1] = -(.05 * lean) * self.k
        c.P[:, 2] = -(.05 + .05 * np.abs(lean)) * self.k
        c.P[:, 0] = -k * .03 * wind * self.k
        c.turn('pelvis', X, 8 + 7 * lean).turn('pelvis', Z, -k * 16 * wind)
        c.spine(14 + self.st['bend'] + 14 * lean, -k * 34 * wind, -k * 8 * wind)
        c.level(.85, 4 * lean, 0, k * 10 * wind)
        c.hand_to(s, keys(n, {0: (.2, .2, -.85), a * .5: (.55, .0, .0), a * .85: (.58, -.22, .62), a: (.56, -.26, .70), (a + h) / 2: (.42, .60, .52),
                              h: (.02, .96, .02), h + .09: (-.38, .72, -.42), .82: (-.05, .42, -.75), 1: (.2, .2, -.85)}), keys(
                                  n, {0: (.8, -.6, -.2), a: (.9, -.3, -.2), h: (.9, -.1, .3), 1: (.8, -.6, -.2)}))
        c.wrist(s, keys(n, {0: 5, a: -50, h: 5, h + .09: 45, 1: 5}), 10).fingers(s, keys(n, {0: .3, a: .10, h: .16, h + .12: .5, 1: .3}), .7, .55, 14)
        c.hand_to(o, keys(n, {0: (.2, .2, -.85), a: (.22, .62, -.40), h: (.45, .10, -.62), 1: (.2, .2, -.85)}), (.8, -.5, -.3))
        c.fingers(o, .25, .4, .4, 15)
        self.ends(c, a * .55, .72)
        st = .10 * self.k * keys(n, {0: 0, a: 0, h: 1, .75: 1, 1: 0})
        z = .05 * self.k * np.sin(np.pi * np.clip((c.t - a) / (h - a), 0, 1)) + .04 * self.k * np.sin(np.pi * np.clip((c.t - .75) / .25, 0, 1))
        step = np.stack([0 * st, -st, z], 1)
        l, r = (step, None) if side == 'r' else (None, step - (0, .0, 0))
        self.plant(c, l, r, pitch=(0, 12 * np.clip(lean, 0, 1)) if side == 'r' else (0, 0))
        c.hit = h * T
        return c

    def attack_both(self):
        T = 1.35 * self.st['slow']
        a, h = .50 / 1.35, .66 / 1.35
        c = self.new(T)
        n = c.n
        lean = keys(n, {0: 0, a * .8: -.95, a: -1, h: 1, h + .1: 1.2, 1: 0})
        c.P[:, 1] = -.07 * lean * self.k
        c.P[:, 2] = -(.05 + .07 * np.clip(lean, 0, 2)) * self.k
        c.turn('pelvis', X, 8 + 9 * lean)
        c.spine(12 + self.st['bend'] + 26 * lean, 6 * wave(n, 1, 0, False), 0)
        c.level(.8, -4)
        for s, d in (('l', 0.0), ('r', .02)):
            c.hand_to(s, keys(n, {0: (.2, .2, -.85), a * .5: (.45, .45, .1), a: (.26 + d, .05, .93), (a + h) / 2: (.2, .62, .68), h: (.10, .95, -.05),
                                  h + .1: (.08, .72, -.58), 1: (.2, .2, -.85)}), (.95, .0, -.15))
            c.wrist(s, keys(n, {0: 5, a: -40, h: 15, h + .1: 40, 1: 5}), 0).fingers(s, .18, .7, .55, 16)
        self.ends(c, a * .5, .74)
        st = .13 * self.k * keys(n, {0: 0, a: 0, h: 1, .78: 1, 1: 0})
        z = .05 * self.k * np.sin(np.pi * np.clip((c.t - a) / (h - a), 0, 1)) + .04 * self.k * np.sin(np.pi * np.clip((c.t - .78) / .22, 0, 1))
        self.plant(c, np.stack([0 * st, -st, z], 1), None, pitch=(0, 20 * np.clip(lean, 0, 1)))
        c.hit = h * T
        return c

    def bite(self):
        T = 1.35 * self.st['slow']
        a, h = .48 / 1.35, .62 / 1.35
        c = self.new(T)
        n = c.n
        lean = keys(n, {0: 0, a: -.7, h: 1, .62: 1.05, .72: .9, 1: 0})
        shake = np.sin(np.arange(n) * 1.5) * keys(n, {0: 0, h: 0, h + .06: 1, .74: .9, .84: 0, 1: 0})
        c.P[:, 1] = -(.09 * lean) * self.k
        c.P[:, 2] = -.06 * self.k
        c.turn('pelvis', X, 8 + 10 * lean)
        c.spine(14 + self.st['bend'] + 24 * lean, 9 * shake, 0)
        c.level(.8, keys(n, {0: 0, a: -26, h: 18, .7: 10, 1: 0}))
        c.neck(6 * shake, 16 * shake, 14)
        for s in 'lr':
            c.hand_to(s, keys(n, {0: (.2, .2, -.85), a: (.34, .82, -.02), h: (.12, .72, -.10), .72: (.12, .52, -.14), 1: (.2, .2, -.85)}), (.9, -.2, -.4))
            c.wrist(s, keys(n, {0: 5, a: -20, h: 30, 1: 5}), 25).fingers(s, keys(n, {0: .3, a: .08, h: .55, .72: .6, 1: .3}), .5, .4, 17)
        self.ends(c, a * .5, .76)
        st = .10 * self.k * keys(n, {0: 0, a: 0, h: 1, .78: 1, 1: 0})
        z = .05 * self.k * np.sin(np.pi * np.clip((c.t - a) / (h - a), 0, 1)) + .04 * self.k * np.sin(np.pi * np.clip((c.t - .78) / .22, 0, 1))
        self.plant(c, np.stack([0 * st, -st, z], 1), None, pitch=(0, 14 * np.clip(lean, 0, 1)))
        c.hit = h * T
        return c

    def bash(self):
        """Fists on a door: the right one lands at a quarter, the left one at three quarters."""
        T = 1.1 * self.st['slow']
        c = self.new(T, True)
        n = c.n
        w = keys(n, {0: 1, .25: -1, .5: -.7, .75: 1}, True)      # +1: the right arm is back
        c.P[:, 2] = -.05 * self.k
        c.P[:, 1] = -.03 * self.k
        c.turn('pelvis', X, 9).turn('pelvis', Z, -7 * w)
        c.spine(12 + self.st['bend'] * .5 + 5 * wave(n, 2, .1), -20 * w, 5 * w)
        c.level(.8, -5)
        c.neck(8 * wave(n, 2, .15), 0, 10)
        for s, o in (('r', 0.0), ('l', .5)):
            t = (c.t + o) % 1
            pts = {0.0: (.36, .20, .74), .13: (.30, .30, .80), .25: (.06, .80, .30), .34: (.08, .76, .12), .6: (.32, .42, .10), .85: (.42, .20, .55)}
            m = 200
            tr = keys(m + 1, pts, True)
            off = np.stack([np.interp(t, np.linspace(0, 1, m + 1), tr[:, i]) for i in range(3)], 1)
            c.hand_to(s, off, (.85, -.1, -.6))
            c.wrist(s, 8, 25).fingers(s, .85, 0, .1, 18)
        self.plant(c.close(), pitch=(0, 14))
        c.hit = .25 * T
        return c

    def shout(self, T, up, hold, arch=24, arms=((.55, -.42, -.55), (.62, -.30, -.42)), sink=.10, back=.6):
        """Draws breath bent forward until `up`, then screams to the sky until `hold` (seconds)."""
        c = self.new(T)
        n = c.n
        a, b = up / T, hold / T
        lean = keys(n, {0: 0, a * .7: 1, a: .8, a + .10: -1, b: -.9, 1: 0})
        on = keys(n, {0: 0, a: 0, a + .06: 1, b: .9, min(b + .1, .97): 0, 1: 0})
        sh = np.sin(np.arange(n) * 2.3) * on
        c.P[:, 2] = -(.03 + sink * np.clip(lean, 0, 1) + .03 * on) * self.k
        c.P[:, 1] = -(.05 * lean) * self.k
        c.turn('pelvis', X, 6 + 10 * np.clip(lean, 0, 1) - 6 * on)
        c.spine(8 + 28 * np.clip(lean, 0, 1) - (arch + 8) * on + 1.5 * sh, 3 * sh, 0)
        c.neck(16 * np.clip(lean, 0, 1) - 34 * on * back + 3 * sh, 4 * sh, 5 * sh)
        for s in 'lr':
            c.hand_to(s, keys(n, {0: (.2, .2, -.85), a * .8: (.10, .45, -.55), a: (.12, .42, -.50), a + .10: arms[0], b: arms[1], 1: (.2, .2, -.85)}),
                      (.7, -.8, .1))
            c.wrist(s, -20 * on + 4 * sh, -30 * on).fingers(s, .35 - .22 * on, .3 + .8 * on, .3 + .5 * on, 19)
        self.ends(c, a * .4, b + .02)
        self.plant(c)
        c.hit = up + .1
        return c

    def scream(self):
        return self.shout(2.2, .45, 1.65)

    def stagger(self):
        c = self.hold(1.2)
        n, t = c.n, c.t
        j = keys(n, {0: 0, .12: 1, .35: .55, .6: .25, 1: 0})
        c.P[:, 1] += .13 * self.k * j
        c.P[:, 2] -= .05 * self.k * j
        c.turn('pelvis', X, -10 * j)
        c.spine(-26 * j + 16 * keys(n, {0: 0, .15: 0, .45: 1, 1: 0}), 24 * keys(n, {0: 0, .12: 1, .5: -.35, 1: 0}), 8 * j)
        c.neck(28 * keys(n, {0: 0, .08: 1, .22: -.7, .5: .3, 1: 0}), 0, 0)
        for s, k in (('l', 1), ('r', -1)):
            c.turn(f'upperarm_{s}', Y, -k * 42 * keys(n, {0: 0, .16: 1, .5: .4, 1: 0}))
            c.turn(f'upperarm_{s}', X, -34 * keys(n, {0: 0, .2: 1, .55: .3, 1: 0}))
        b = .26 * self.k * keys(n, {0: 0, .06: 0, .28: 1, .66: 1, .92: 0, 1: 0})
        z = .06 * self.k * (np.sin(np.pi * np.clip((t - .06) / .22, 0, 1)) + np.sin(np.pi * np.clip((t - .66) / .26, 0, 1)))
        return self.plant(c, None, np.stack([0 * b, b, z], 1), pitch=(-10 * j * 0, 0))

    def hit_add(self, clip, T, k=1.25):
        """A flinch of the capture on the pose of Idle1."""
        c = self.hold(T)
        m = Clip(self.r, c.n).mocap(1, clip)
        L0, L = self.base.frame(0, c.n).local(), m.local()
        d = Q.mul(Q.conj(L[:1]), L)
        d = Q.slerp(np.broadcast_to((1.0, 0, 0, 0), d.shape), d, np.full(d.shape[:2], min(k, 1.0)))
        for b in ('spine_01', 'spine_02', 'head'):
            i = self.r.idx[b]
            d[:, i] = Q.mul(d[:, i], Q.slerp(np.broadcast_to((1.0, 0, 0, 0), d[:, i].shape), d[:, i], np.full(c.n, .4)))
        c.from_local(Q.mul(L0, d), self.base.P[:1] + (m.P - m.P[:1]))
        kick = keys(c.n, {0: 0, .22: 1, .5: .35, 1: 0})
        if clip == 'Hit_Head':
            c.neck(-30 * kick, 26 * kick, 14 * kick).spine(-10 * kick, 12 * kick, 0)
        else:
            c.spine(-6 * kick + 14 * keys(c.n, {0: 0, .3: 0, .55: 1, 1: 0}), -26 * kick, 9 * kick).neck(12 * kick)
            c.P[:, 1] += .05 * self.k * kick
        self.ends(c, .02, .6)
        return self.plant(c)

    def eat(self):
        """Kneels over the body: tears with both hands, lifts the piece to its mouth."""
        c = self.new(3.2, True)
        n = c.n
        c.mocap(1, 'Fixing_Kneeling', warp=2.4 + .5 * wave(n, 1))
        up = keys(n, {0: 0, .18: .1, .34: 1, .52: .95, .66: 0, .82: .12}, True)
        tug = wave(n, 6) * (1 - up)
        c.spine(20 - 16 * up + 3 * tug, 7 * wave(n, 1, .2), 0)
        c.level(.5, 30 - 14 * up)
        c.neck(8 * tug + 7 * wave(n, 8) * up, 7 * wave(n, 2, .1), 8)
        for s in 'lr':
            low = np.stack([-.12 + 0 * up, .55 + .06 * tug, -.72 - .03 * tug], 1)
            mouth = np.stack([-.32 + 0 * up, .36 + .02 * tug, .12 + 0 * up], 1)
            c.hand_to(s, low * (1 - up[:, None]) + mouth * up[:, None], (.8, -.5, -.4))
            c.wrist(s, 35 + 10 * up, 25).fingers(s, .5, .2, .4, 20)
        c.close()
        return self.floor(c, 4)

    # ---- the bosses
    def weep(self):
        """Stands bent, the hands before the face, the shoulders shake."""
        c = self.new(4.0, True)
        n = c.n
        sob = np.abs(wave(n, 6)) * keys(n, {0: .3, .25: 1, .5: .4, .75: 1}, True)
        c.P[:, 2] = -(.06 + .012 * sob) * self.k
        c.P[:, 0] = .02 * wave(n, 1) * self.k
        c.turn('pelvis', X, 8)
        c.spine(28 + 4 * sob + 2 * wave(n, 1), 5 * wave(n, 1, .2), 3 * wave(n, 1))
        c.neck(28 + 5 * sob, 5 * wave(n, 1, .4), 6)
        H = c.heads()
        r = self.r
        face = H[:, r.idx['head']] + Q.rot(c.g('head'), np.array([0, -.165, .035]) * (r.h('head')[2] / 1.5))
        for s in 'lr':
            k = 1 if s == 'l' else -1
            up = Q.rot(c.g('head'), np.array([k * .055, .0, -.10]) * (r.h('head')[2] / 1.5))
            self.hand_on(c, s, face + up, (.55, .5, -1), False)
            f = r.way(f'hand_{s}')
            across = Q.unit(r.h(f'index_01_{s}') - r.h(f'pinky_01_{s}'))
            pn = Q.unit(np.cross(f, across)) * k
            up1 = Q.rot(c.g('head'), np.array([-k * .25, .10, 1.0]))
            back = Q.rot(c.g('head'), np.array([-k * .3, 1.0, 0]))
            c.set(f'hand_{s}', Q.mul(Q.frame(up1, back), Q.conj(Q.frame(f, pn))))
            c.fingers(s, .10 + .06 * sob, .35, .12, 21)
        return self.plant(c.close())

    def siren_run(self):
        c = self.new(.6333, True)
        n = c.n
        b = wave(n, 2, .10)
        c.P[:, 2] = (-.07 + .035 * b) * self.k
        c.turn('pelvis', X, 20).turn('pelvis', Z, -12 * wave(n, 1, .22))
        c.spine(20 + 4 * b, 20 * wave(n, 1, .24), 8 * wave(n, 1))
        c.level(.85, 6)
        c.neck(7 * wave(n, 4), 9 * wave(n, 3, .2), 24 + 5 * wave(n, 2))
        for s, o in (('l', .22), ('r', .72)):
            w = wave(n, 1, o)
            c.hand_to(s, np.stack([.20 - .05 * w, .82 + .13 * w, -.05 + .15 * wave(n, 1, o + .25)], 1), (.9, -.1, -.35))
            c.wrist(s, -25 + 20 * w, 0).fingers(s, .05 - .05 * w, 1.0, .7, 22)
        return self.gait(c, 5.0 / self.k ** .5, .34, .5, .7, (.18, .18), (44, 44), (4, 4), (2, 2), ahead=.04, soft=.5).close()

    def brute_walk(self):
        c = self.new(1.2, True)
        n = c.n
        b = wave(n, 2, .10)
        w = wave(n, 1, .22)
        c.P[:, 2] = (-.06 + .025 * b) * self.k
        c.P[:, 0] = .045 * self.k * wave(n, 1, .05)
        c.turn('pelvis', X, 10).turn('pelvis', Z, -9 * w).turn('pelvis', Y, 5 * wave(n, 1, .0))
        c.spine(22 + 3 * b, 17 * w, 9 * wave(n, 1, .05) - 6)
        c.level(.75, 2)
        c.neck(3 * b, 0, 6)
        c.hand_to('r', np.stack([.42 + 0 * w, .12 - .26 * w, -.80 + .08 * np.abs(w)], 1), (.8, -.7, .1))
        c.wrist('r', 15, 15).fingers('r', .45, .2, .3, 23)
        c.hand_to('l', np.stack([.42 + 0 * w, .16 + .32 * w, -.72 + .08 * np.abs(w)], 1), (.8, -.7, .1))
        c.wrist('l', 15, 15).fingers('l', .6, .1, .2, 24)
        return self.gait(c, 2.0 / self.k, .60, .5, 1.0, (.13, .13), (24, 26), (-10, -10), (14, 16)).close()

    def charge(self):
        c = self.new(.7, True)
        n = c.n
        b = wave(n, 2, .10)
        w = wave(n, 1, .22)
        c.P[:, 2] = (-.12 + .05 * b) * self.k
        c.turn('pelvis', X, 30).turn('pelvis', Z, -12 * w)
        c.spine(28 + 6 * b, 12 + 14 * w, -6 + 6 * w)
        c.level(.8, 12)
        c.neck(5 * b, -10, 0)
        # the great arm goes ahead as a ram
        c.hand_to('r', np.stack([.10 + 0 * w, .62 + .05 * w, -.10 + .05 * b], 1), (1, .3, -.1))
        c.wrist('r', 30, 40).fingers('r', .95, 0, 0, 25)
        c.hand_to('l', np.stack([.45 + 0 * w, .10 + .55 * w, -.50 + .20 * np.abs(w)], 1), (.7, -.8, .1))
        c.wrist('l', 10, 10).fingers('l', .9, 0, 0, 26)
        return self.gait(c, 7.0 / self.k, .33, .5, .95, (.24, .24), (44, 44), (0, 0), (8, 8), ahead=.06, soft=.5).close()

    def slam(self):
        T, a, h = 2.1, 1.0 / 2.1, 1.16 / 2.1
        c = self.new(T)
        n = c.n
        lean = keys(n, {0: 0, a * .6: -.9, a: -1, h: 1, h + .10: 1.12, h + .22: 1.05, 1: 0})
        c.P[:, 1] = -.12 * lean * self.k
        c.P[:, 2] = -keys(n, {0: .02, a * .3: .12, a: .02, h: .24, h + .10: .30, h + .2: .27, 1: .02}) * self.k
        c.turn('pelvis', X, 10 + 16 * lean)
        c.spine(12 + 32 * lean, keys(n, {0: 0, a: -14, h: 8, 1: 0}), 0)
        c.level(.75, keys(n, {0: 0, a: -10, h: 6, 1: 0}))
        for s, d in (('r', 0.0), ('l', .04)):
            c.hand_to(s, keys(n, {0: (.35, .2, -.8), a * .35: (.45, .35, -.55), a * .75: (.30, .10, .86), a: (.22 + d, -.10, .94), (a + h) / 2: (.16, .60, .70),
                                  h: (.12, .80, -.52), h + .10: (.12, .74, -.62), h + .22: (.14, .70, -.62), 1: (.35, .2, -.8)}), (1, .1, -.1))
            c.wrist(s, keys(n, {0: 5, a: -30, h: 20, 1: 5}), 20).fingers(s, .92, 0, 0, 27)
        self.ends(c, .16, .80)
        self.plant(c, pitch=(0, 26 * np.clip(lean, 0, 1)))
        c.hit = 1.16
        return c

    def roar(self):
        return self.shout(2.6, .70, 2.0, 20, ((.92, .10, -.12), (.95, .15, .0)), .16, .8)

    def spit(self):
        T, a, h = 1.8, .85 / 1.8, 1.0 / 1.8
        c = self.new(T)
        n = c.n
        heave = keys(n, {0: 0, .12: .5, .2: .2, a: 1, h: -1, h + .16: -.95, 1: 0})      # 1 = leans back, the belly ahead
        c.P[:, 1] = -.07 * heave * self.k
        c.P[:, 2] = -(.03 + .06 * np.clip(-heave, 0, 1)) * self.k
        c.turn('pelvis', X, -8 * heave)
        c.spine(self.st['bend'] - 20 * heave + 6, 0, 0)
        c.neck(keys(n, {0: 0, a: -36, h: 18, h + .16: 10, 1: 0}), 0, 0)
        gag = np.sin(np.arange(n) * 1.7) * keys(n, {0: 0, .1: 1, a: .6, h: 0, 1: 0})
        c.neck(4 * gag, 0, 0)
        for s in 'lr':
            c.hand_to(s, keys(n, {0: (.45, .2, -.75), a: (.52, .30, -.52), h: (.70, -.35, -.42), h + .16: (.68, -.25, -.45), 1: (.45, .2, -.75)}), (.9, -.6, 0))
            c.fingers(s, .3, .6, .4, 28)
        self.ends(c, .16, .78)
        self.plant(c)
        c.hit = 1.0
        return c

    def belly_walk(self):
        c = self.new(1.4, True)
        n = c.n
        w = wave(n, 1, .02)
        c.P[:, 0] = .07 * self.k * wave(n, 1, .06)
        c.P[:, 2] = (-.03 + .018 * wave(n, 2, .1)) * self.k
        c.turn('pelvis', X, -5).turn('pelvis', Y, 7 * w).turn('pelvis', Z, -10 * wave(n, 1, .2))
        c.spine(self.st['bend'] + 9, 13 * wave(n, 1, .2), -9 * w)
        c.level(.6, 6)
        c.neck(5 * wave(n, 2, .3), 5 * wave(n, 1), 14)
        for s, o in (('l', .2), ('r', .7)):
            a = wave(n, 1, o)
            c.hand_to(s, np.stack([.58 + .04 * wave(n, 1, o + .3), .12 + .20 * a, -.70 + .04 * np.abs(a)], 1), (.9, -.7, 0))
            c.wrist(s, 15, 10).fingers(s, .28, .5, .35, 29)
        return self.gait(c, .9 / self.k ** .5, .66, .5, 1.05, (.06, .05), (16, 18), (-4, -3), (20, 24)).close()

    def make(self, only=()):
        fn = {'Idle1': self.idle1, 'Idle2': self.idle2, 'Walk1': self.walk1, 'Walk2': self.walk2, 'Walk3': self.walk3, 'Run1': self.run1,
              'Run2': self.run2, 'Crawl': self.crawl, 'CrawlIdle': self.crawl_idle, 'AttackR': self.attack,
              'AttackL': lambda: self.attack('l'), 'AttackBoth': self.attack_both, 'Bite': self.bite, 'CrawlAttack': self.crawl_attack,
              'Bash': self.bash, 'Scream': self.scream, 'LieBack': self.lie_back, 'LieFront': self.lie_front,
              'GetUpBack': self.get_up_back, 'GetUpFront': self.get_up_front, 'DigOut': self.dig_out, 'Hide': self.hide,
              'Leap': self.leap, 'LeapLand': self.leap_land, 'Stagger': self.stagger, 'FallCrawl': self.fall_crawl, 'Eat': self.eat,
              'HitChest': lambda: self.hit_add('Hit_Chest', .45), 'HitHead': lambda: self.hit_add('Hit_Head', .5),
              'Weep': self.weep, 'SirenRun': self.siren_run, 'BruteWalk': self.brute_walk, 'Charge': self.charge, 'Slam': self.slam,
              'Roar': self.roar, 'Spit': self.spit, 'BellyWalk': self.belly_walk}
        if self.name == 'avg':
            fn.update(AttackR=lambda: walker.strike(self), Bite=lambda: walker.strike(self, True),
                      HitChest=lambda: walker.reaction(self), Stagger=lambda: walker.reaction(self, True))
        return {k: fn[k]() for k in only or COMMON + EXTRA.get(self.name, ())}


def meta(clips):
    out = {}
    for k, c in clips.items():
        m = dict(dur=round((c.n - 1) / FPS, 4), loop=k in LOOPS)
        if c.speed:
            m['speed'] = round(float(c.speed), 3)
        if c.hit:
            m['hit'] = round(float(c.hit), 3)
        out[k] = m
    return out
