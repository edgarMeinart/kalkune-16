"""The clips of the zombies for one skeleton: motion capture of the Universal Animation Libraries (CC0) with a dead weight
on it, steps that keep the feet still, and key poses. `make(rig, name, skin)` -> {clip: Clip}; 30 frames per second."""
import numpy as np

from . import combat, locomotion, quat as Q, walker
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
        self.bearing = locomotion.CAST[name]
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

    def ends(self, c, a=.12, b=.75, other=None):
        """Starts and ends in the pose of Idle1."""
        w = np.maximum(1 - ease(c.t / a) if a else 0 * c.t, ease((c.t - b) / (1 - b)) if b < 1 else 0 * c.t)
        o = other or self.base.frame(0, c.n)
        return c.blend(o, w)

    def gait(self, c, v, duty=.6, half=.5, width=1.0, lift=(.10, .10), off=(28, 28), land=(-8, -8), yaw=(8, 14), ahead=0.0,
             keep=.985, soft=.55, boot=walker.HEEL_DEPTH):
        """Steps: the left foot lands at t = 0, the right one at `half`. A foot on the floor goes back with exactly v m/s.
        `off` = degrees of the heel at the end of a step. Keep the toe planted until the boot clears the floor."""
        T = (c.n - 1) / FPS
        k = self.k
        c.speed = v = round(v * k, 3)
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
            ball = np.stack([np.full(c.n, abs(b0[0]) * width * self.st['wide'] * sg), b0[1] - f, z], 1)
            # Limit toe extension to the clearance under the ball. A relaxed
            # foot in early swing would drive its toes through the ground.
            toe = np.clip(pitch - 195 * z / k, 0, 60)
            out[s] = (ball, pitch, np.full(c.n, float(yaw[i])), on, toe)
        c.reach({s: (c.ankle_of(s, a[0], a[1], a[2], boot), a[0][:, 2] < .05 * k)
                 for s, a in out.items()}, keep)
        for s, a in out.items():
            c.foot_at(s, a[0], a[1], a[2], lift_toe=a[4], heel_depth=boot)
        c.contact = {s: a[3] for s, a in out.items()}
        return c

    def idle1(self):
        return locomotion.idle(self)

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
        H = c.heads()[:, r.idx[f'upperarm_{s}']]
        target = np.broadcast_to(pos, (c.n, 3))
        d = (target - H) / r.arm
        c.hand_to(s, np.stack([d[:, 0] * k, -d[:, 1], d[:, 2]], 1), pole)
        a, b, hand = ('upperarm_' + s, 'lowerarm_' + s, 'hand_' + s)
        hinge = np.cross(r.h(b) - r.h(a), r.h(hand) - r.h(b))
        c.limb(a, b, hand, target, np.asarray(pole) * (k, -1, 1), hinge)
        if palm:
            f = r.way(f'hand_{s}')
            across = Q.unit(r.h(f'index_01_{s}') - r.h(f'pinky_01_{s}'))
            pn = Q.unit(np.cross(f, across)) * k
            want = Q.frame(np.array([.25 * -k, -1, -.12]), np.array([0, 0, -1.0]))
            c.set(f'hand_{s}', Q.mul(want, Q.conj(Q.frame(f, pn))))
        return c

    def haul(self, c, lift, arch, sway):
        """A heavy belly forms a fulcrum. Reach down over it to take
        weight on the trailing palm instead of lifting both hands."""
        if self.name == 'glutton':
            arch = -32 + .42 * (arch - 25)
        elif self.name == 'fat':
            arch = 1 + .48 * (arch - 25)
        self.prone(c, lift, arch, sway)

    def crawl(self):
        c = self.new(1.2, True)
        b = self.bearing
        # A long drag on the sound arm, followed by a much shorter catch.
        load, rise = keys(c.n, {0: (-.3, .11), .11: (-1, .34), .34: (-.43, 1),
                                .53: (.08, .39), .62: (.77, .14), .84: (.60, .75)}, True).T
        pull = locomotion.delay(rise, b.lag)
        self.haul(c, .02 * self.k * rise, 23 + 15 * pull, (9 + .18 * b.cant) * load)
        c.P[:, 0] = b.sway * .65 * load
        c.P[:, 1] += self.k * (.04 - .08 * pull)
        c.level(.8, -8 + 14 * locomotion.delay(pull, 2))
        c.neck(3 * rise, 12 * load, .8 * b.cant - 6 * pull)
        self.floor(c, 2, arms=False)
        self.legs_down(c)
        v = .85 * self.k
        T = 1.2
        c.speed = v
        c.palms = {}
        H = c.heads()
        for s, o, duty in (('r', 0., .61), ('l', .535, .54)):
            A = v * T * duty
            k = 1 if s == 'l' else -1
            ph = (c.t - o) % 1
            on = ph < duty
            u = np.where(on, ph / duty, (ph - duty) / (1 - duty))
            m = -v * T * (1 - duty) * .6
            h = (2 * u ** 3 - 3 * u ** 2 + 1) * 0 + (u ** 3 - 2 * u ** 2 + u) * m + (-2 * u ** 3 + 3 * u ** 2) * A + (u ** 3 - u ** 2) * m
            f = np.where(on, A * (1 - u), h)
            sh = H[:, self.r.idx[f'upperarm_{s}']].mean(0)
            f0 = self.r.arm * (.698 if self.name in ('fat', 'siren') else .75) - A
            z = .035 * self.k + np.where(on, 0, .11 * self.k * np.sin(np.pi * u))
            x = abs(sh[0]) + .10 * self.k * (1 + .8 * np.where(on, 0, np.sin(np.pi * u)))
            at = np.stack([k * x, sh[1] - f0 - f, z], 1)
            self.hand_on(c, s, at, (.9, -.1, .35))
            plant = 1. - ease((z / self.k - .045) / .084)
            c.grasp(s, .22, .6, .35, 8, plant)
            c.palms[s] = at[:, :2], plant
        return c.close()

    def crawl_idle(self, t=3.0):
        c = self.new(t, True)
        b = self.bearing
        listen = keys(c.n, {0: .1, .17: .4, .45: -.2, .53: -.43, .58: 1, .72: .77, .91: .18}, True)
        self.haul(c, 0, 20 + 10 * listen, 6 * locomotion.delay(listen, b.lag))
        c.P[:, 0] = .45 * b.sway * listen
        c.level(.75, -6 + 5 * wave(c.n, 1, .2))
        c.neck(-9 * listen, 13 * wave(c.n, 1, .1) + 15 * twitch(c.n, 12, 2, 4), b.cant + 7 * listen)
        self.floor(c, 3, arms=False)
        self.legs_down(c)
        c.palms = {}
        H = c.heads().mean(0)
        for s, a in (('l', .36), ('r', .64)):
            k = 1 if s == 'l' else -1
            sh = H[self.r.idx[f'upperarm_{s}']]
            at = np.array([sh[0] + k * .10 * self.k, sh[1] - a * self.r.arm, .035 * self.k])
            self.hand_on(c, s, at, (.9, -.2, .3))
            c.palms[s] = at[:2], 1.
            c.grasp(s, .2, .6, .4, 8, plant=.95 + .05 * wave(c.n, 2, .2 * k))
        return c.close()

    def crawl_attack(self):
        c = self.new(1.2)
        rest = self.crawl_idle()
        idle = rest.frame(0, c.n)
        c.palms = {'l': rest.palms['l']}
        up = keys(c.n, {0: 0, .22: .79, .36: 1, .50: .35, .59: -.22, .71: .23, .86: -.08, 1: 0})
        hit = keys(c.n, {0: 0, .36: -.48, .49: 1, .62: .65, .78: .36, 1: 0})
        c.P[:, 0] = self.bearing.sway * (up - .65 * hit)
        self.haul(c, .03 * up, 22 + 15 * up, -14 * up + 10 * hit)
        c.P[:, 1] -= .085 * hit * self.k
        c.level(.8, -18 * up + 14 * hit)
        c.neck(7 * hit, 12 * up, self.bearing.cant * hit)
        self.floor(c, 2, arms=False)
        self.legs_down(c)
        self.hand_on(c, 'l', np.r_[rest.palms['l'][0], .035 * self.k], (.9, -.2, .3))
        c.grasp('l', plant=1.)
        c.hand_to('r', keys(c.n, {0: (.2, .7, -.3), .18: (.45, .35, .1), .36: (.55, .05, .62), .49: (-.02, .95, -.02), .6: (-.25, .8, -.32),
                                  1: (.2, .7, -.3)}), (.9, -.3, .1))
        c.wrist('r', keys(c.n, {0: 0, .36: -45, .49: 20, .6: 45, 1: 0}), 0).grasp('r', .15, .8, .6, 8)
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
        b = self.bearing
        breath = wave(c.n, 1, .06)
        c.turn('pelvis', X, -90).spine(5 + .55 * breath, .47 * b.cant, 4 + .31 * b.cant)
        c.neck(5 - .72 * breath, 34 + b.cant, 7 + .28 * b.cant)
        for s, k, a, kn in (('l', 1, 12, 0), ('r', -1, 5, 10)):
            c.turn(f'thigh_{s}', Z, k * a).turn(f'thigh_{s}', X, -kn).turn(f'calf_{s}', X, kn)
            c.turn(f'foot_{s}', X, 28, True).turn(f'foot_{s}', Y, -k * 32)
        self.floor(c, exact=True, arms=False)
        self.legs_down(c, True)
        H = c.heads()[0]
        for s, d, pole in (('l', (.42, -.72), (1, 0, .1)), ('r', (.49 + .19 * b.spread, -.61), (.88, -.34, -.22))):
            k = 1 if s == 'l' else -1
            sh = H[self.r.idx[f'upperarm_{s}']]
            self.hand_on(c, s, sh * (1, 1, 0) + np.array([k * d[0], d[1], 0]) * self.r.arm + (0, 0, (.045 if s == 'l' else .11) * self.k), pole, False)
            c.grasp(s, .35, .1, .3, 9)
        return c

    def lie_front(self):
        c = self.new(.5, True)
        self.prone(c, 0, -12 if self.name in ('fat', 'glutton') else 2, 0)
        b = self.bearing
        c.neck(4 + .7 * wave(c.n, 1, .31), (55 + .52 * b.cant) * np.sign(b.cant), 4)
        c.spine(.63 * wave(c.n, 1), b.cant * .25, 0)
        self.floor(c, exact=True, arms=False)
        self.legs_down(c)
        c.turn('calf_l', X, 7)
        H = c.heads()[0]
        for s, d, pole in (('l', (.30, .62), (.9, -.2, .1)), ('r', (.40, -.72), (.9, .1, .1))):
            k = 1 if s == 'l' else -1
            sh = H[self.r.idx[f'upperarm_{s}']]
            self.hand_on(c, s, sh * (1, 1, 0) + np.array([k * d[0], -d[1], 0]) * self.r.arm + (0, 0, .035 * self.k), pole)
            c.grasp(s, plant=1.)
        return self.floor(c, exact=True, arms=False)

    def get_up_back(self):
        c = self.new(2.4)
        T = source(2).dur('LayToIdle')
        # slow start, a jerk to the seat, a heavy last part
        b = self.bearing
        seat = .30 + .16 * (1 - b.recoil)
        c.mocap(2, 'LayToIdle', warp=keys(c.n, {0: 0, .13: .04, seat: .36, .49: .46,
                                               .56: .49, .72: .8, .91: 1, 1: 1}) * T)
        push = keys(c.n, {0: 0, seat: -.3, .54: 1, .76: -.4, .96: 0, 1: 0})
        c.P[:, 0] += .83 * b.sway * push
        c.spine(8 * push, -b.cant * push, 6 * push)
        c.neck(12 * twitch(c.n, 2, 2, 4), keys(c.n, {0: 38, .25: 0, 1: 0}), 10 * jitter(c.n, 4) * ease(c.t * 4) + 8)
        c.spine(keys(c.n, {0: 0, .3: 8, .6: 18, 1: 6}), 6 * wave(c.n, 2, 0, False), 0)
        for s in 'lr':
            c.grasp(s, .3, .4, .4, 9)
        lie = self.lie_back().frame(0, c.n)
        # Bring the elbow under the shoulder before the roll. Blending into
        # a moving capture across 180 degrees can send the hand overhead.
        brace = c.local()
        arm = self.r.desc['upperarm_r']
        rest = lie.local()
        k = round(.19 * (c.n - 1))
        roll = ease(np.linspace(0, 1, k))
        brace[:k, arm] = Q.slerp(rest[:k, arm], brace[k, arm], roll[:, None])
        c.blend(lie, 1 - ease(c.t / .18))
        joints = c.local()
        joints[:, arm] = brace[:, arm]
        c.from_local(joints, c.P)
        c.blend(self.base.frame(0, c.n), ease((c.t - .74) / .24))
        self.floor(c, 1.5, arms=False)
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
        b = self.bearing
        prop = keys(c.n, {0: 0, .19: -.42, .39: 1, .59: .23, .71: -.68, .87: .07, 1: 0})
        c.P[:, 0] += .76 * b.sway * prop
        c.turn('pelvis', Y, 7 * prop)
        c.turn('pelvis', X, g(lambda p: p['pitch']))
        c.turn('pelvis', Z, g(lambda p: p.get('yaw', 0)))
        c.spine(g(lambda p: p['spine']), g(lambda p: p.get('twist', 0)) + .66 * b.cant * prop, -7 * prop)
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
            c.grasp(s, .25, .5, .3, 10, on[:, 0])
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
        brace = keys(n, {0: 0, .22: -.72, .38: .48, .50: 1, .64: -.63, .76: .38, .92: -.16, 1: 0})
        c.P[:, 0] = self.bearing.sway * brace
        c.P[:, 1] = keys(n, {0: 0, .4: .02, .6: .10, .8: .06, 1: 0}) * k
        c.turn('pelvis', X, keys(n, {0: 0, .3: 6, .55: 30, .72: 38, 1: 8}))
        c.turn('pelvis', Y, -9 * brace + 4 * jitter(n, 3, 3, 8) * np.sin(np.pi * t))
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
            c.wrist(s, -60 * w[:, 0] - 25 * (t < .2) * jitter(n, 2, 4, 9), 0).grasp(s, .2 + .25 * jitter(n, 11 + kn(s), 3, 9) * (t < .5), .7, .5, 11, w[:, 0])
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
        b = self.bearing
        peek = keys(c.n, {0: -.1, .21: .18, .42: .12, .51: -.75, .61: -.82, .68: .9, .74: 1, .93: .12}, True)
        c.P[:, 0] = .86 * b.sway * peek
        c.P[:, 2] = -(.408 - .047 * peek + .008 * wave(c.n, 1)) * self.k
        c.turn('pelvis', Z, -7 * peek)
        c.spine(3 * peek, 16 * locomotion.delay(peek, b.lag), -10 * peek)
        c.P[:, 1] = .05 * self.k
        c.spine(22 + 2 * wave(c.n, 1, .1), 6 * twitch(c.n, 31, 2, 3), 4 * twitch(c.n, 33, 2, 3))
        c.level(.6, 14)
        c.neck(0, 7 * wave(c.n, 1) + 20 * twitch(c.n, 35, 3, 3), 14 + 14 * twitch(c.n, 36, 2, 3))
        for s, o in (('l', .1), ('r', .5)):
            c.hand_to(s, np.stack([.02 + .02 * wave(c.n, 1, o), .46 + .02 * wave(c.n, 1, o), np.full(c.n, -.50)], 1), (.8, -.6, -.2))
            c.wrist(s, 45, 20).grasp(s, .4 + .15 * twitch(c.n, 40, 3, 3), .4, .5, 12)
        return self.plant(c.close(), pitch=(4, 38), l=(0, -.10 * self.k, 0), r=(0, .12 * self.k, 0))

    def leap(self):
        c = self.new(.8, True)
        b = self.bearing
        reach = keys(c.n, {0: .09, .12: -.2, .40: .84, .55: 1, .70: .79, .9: .12}, True)
        tuck = locomotion.delay(reach, 3)
        w = wave(c.n, 1)
        c.P[:, 2] = (.039 + .033 * reach) * self.k
        c.turn('pelvis', X, 32 + 19 * tuck).turn('pelvis', Y, 7 * w)
        c.spine(11 - 13 * reach, b.cant * w, -4 * tuck)
        c.level(.92, -4 - 15 * tuck)
        c.neck(6 * reach, -6 * w, b.cant * .67)
        for j, s in enumerate('lr'):
            grab = locomotion.delay(reach, j + b.lag)
            target = np.stack([b.spread + .27 * (1 - grab), .53 + .40 * grab, .45 - .32 * tuck + .11 * w * (1 - 2 * j)], 1)
            walker.hand(c, s, target, -18 + 34 * grab, .16 + .28 * tuck, (.9, -.42, -.14))
        L = self.r.leg
        H = c.heads()
        for s, a, b, p in (('l', -.10, -.62, 35), ('r', .42, -.78, 60)):
            k = 1 if s == 'l' else -1
            hip = H[:, self.r.idx[f'thigh_{s}']]
            foot = np.stack([hip[:, 0] + k * .03, hip[:, 1] + (a + k * .12 * tuck) * L,
                             hip[:, 2] + (b + .16 * tuck) * L + .02 * w * k], 1)
            c.foot_at(s, foot, p, 5)
        return c.close()

    def leap_land(self):
        """The feet take the load before the arms swing back for balance."""
        c = self.hold(1.)
        b, t = self.bearing, c.t
        hit = .118 + .055 * (1 - b.recoil)
        bend = keys(c.n, {0: .22, hit: 1., hit + .13: .63, .37: .73, .55: .26, .73: .06, .82: .11, 1.: 0.})
        follow = keys(c.n, {0: -.12, .09: -.06, hit + .108: 1., .39: .50, .51: .61, .65: .20, .79: -.09, 1.: 0.})
        c.P[:, 2] -= (.19 + .025 * b.recoil) * self.k * bend
        c.P[:, 0] += .5 * b.sway * follow
        c.turn('pelvis', X, 6 * bend)
        c.spine((13 + 6 * b.recoil) * bend, -.47 * b.cant * follow, 8 * bend)
        c.neck(17 * follow - 12 * bend, .76 * b.cant * follow, -9 * bend)
        for s, sign in [('l', 1), ('r', -1)]:
            c.turn('upperarm_' + s, X, -(32 + 11 * sign) * bend + 16 * follow)
            c.turn('upperarm_' + s, Y, -sign * (16 * bend + 27 * follow))
            c.wrist(s, -23 * follow, 18 * bend)
        self.plant(c)
        return c.blend(self.base.frame(0, c.n), ease((t - .76) / .24))

    # ---- hits
    def bash(self):
        """Fists on a door: the right one lands at a quarter, the left one at three quarters."""
        T = 1.1 * self.st['slow']
        c = self.new(T, True)
        n = c.n
        w = keys(n, {0: 1, .25: -1, .5: -.7, .75: 1}, True)      # +1: the right arm is back
        slam = keys(n, {0: .34, .12: -.14, .25: .83, .31: 1, .43: .34,
                        .61: .07, .75: .71, .8: .84, .94: .58}, True)
        c.P[:, 2] = -(.042 + .076 * slam) * self.k
        c.P[:, 1] = -(.025 + .079 * slam) * self.k
        c.P[:, 0] = -.87 * self.bearing.sway * w
        c.turn('pelvis', Y, 7 * w)
        c.turn('pelvis', X, 9).turn('pelvis', Z, -7 * w)
        c.spine(12 + self.st['bend'] * .5 + 5 * wave(n, 2, .1), -20 * w, 5 * w)
        c.level(.8, -5)
        c.neck(12 * locomotion.delay(slam, 2) - 6 * slam, 8 * w, self.bearing.cant)
        for s, o in (('r', 0.0), ('l', .5)):
            t = (c.t + o) % 1
            pts = {0.0: (.36, .20, .74), .13: (.30, .30, .80), .25: (.06, .80, .30), .34: (.08, .76, .12), .6: (.32, .42, .10), .85: (.42, .20, .55)}
            m = 200
            tr = keys(m + 1, pts, True)
            off = np.stack([np.interp(t, np.linspace(0, 1, m + 1), tr[:, i]) for i in range(3)], 1)
            c.hand_to(s, off, (.85, -.1, -.6))
            c.wrist(s, 8, 25).grasp(s, .85, 0, .1, 18)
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
        shudder = keys(n, {0: 0, a: -.48, a + .1: 1, b - .08: .36, b: .67, b + .095: -.29, 1: 0})
        c.P[:, 0] = self.bearing.sway * shudder
        c.turn('pelvis', Z, 9 * shudder).turn('pelvis', Y, -4 * shudder)
        c.spine(4 * shudder, -self.bearing.cant * shudder, 7 * shudder)
        c.turn('pelvis', X, 6 + 10 * np.clip(lean, 0, 1) - 6 * on)
        c.spine(8 + 28 * np.clip(lean, 0, 1) - (arch + 8) * on + 1.5 * sh, 3 * sh, 0)
        c.neck(16 * np.clip(lean, 0, 1) - 34 * on * back + 3 * sh, 4 * sh, 5 * sh)
        for s in 'lr':
            lag = .052 if s == 'l' else 0
            c.hand_to(s, keys(n, {0: (.2, .2, -.85), a * .8: (.10, .45, -.55), a: (.12, .42, -.50), a + .10 + lag: arms[0], b - lag: arms[1], 1: (.2, .2, -.85)}),
                      (.7, -.8, .1))
            c.wrist(s, -20 * on + 4 * sh, -30 * on).grasp(s, .35 - .22 * on, .3 + .8 * on, .3 + .5 * on, 19)
        self.ends(c, a * .4, b + .02)
        self.plant(c)
        c.hit = up + .1
        return c

    def scream(self):
        return self.shout(2.2, .45, 1.65)

    def eat(self):
        """Kneels over the body: tears with both hands, lifts the piece to its mouth."""
        c = self.new(3.2, True)
        n = c.n
        c.mocap(1, 'Fixing_Kneeling', warp=2.4 + .5 * wave(n, 1))
        up = keys(n, {0: 0, .18: .1, .34: 1, .52: .95, .66: 0, .82: .12}, True)
        tug = keys(n, {0: -.5, .09: .8, .13: -.7, .23: 1, .35: -.2, .44: .3,
                       .50: -.6, .69: .45, .74: -.7, .80: .9, .89: -.4}, True)
        c.P[:, 0] += self.bearing.sway * .66 * tug
        c.spine(8 * locomotion.delay(tug, 2), 9 * tug, self.bearing.cant * .43 * up)
        c.spine(20 - 16 * up + 3 * tug, 7 * wave(n, 1, .2), 0)
        c.level(.5, 30 - 14 * up)
        c.neck(8 * tug + 7 * wave(n, 8) * up, 7 * wave(n, 2, .1), 8)
        for s in 'lr':
            low = np.stack([-.12 + 0 * up, .55 + .06 * tug, -.72 - .03 * tug], 1)
            mouth = np.stack([-.32 + 0 * up, .36 + .02 * tug, .12 + 0 * up], 1)
            c.hand_to(s, low * (1 - up[:, None]) + mouth * up[:, None], (.8, -.5, -.4))
            c.wrist(s, 35 + 10 * up, 25).grasp(s, .5, .2, .4, 20)
        c.close()
        return self.floor(c, 4)

    # ---- the bosses
    def weep(self):
        """Breathe in twice, shake, then look out past the covering hand."""
        c = self.new(4.0, True)
        n = c.n
        queen = self.name == 'siren'
        pull, cover, peer = keys(n, {
            0: (.11, .26, 0), .13: (.84, .63, 0), .17: (.31, .75, .04), .216: (.71, .89, 0),
            .33: (.10, 1, 0), .42: (.37, .88, 0), .49: (.25, .6, .3),
            .69: (.03, .12, 1), .79: (.12, .21, .89), .85: (.94, .36, .34), .914: (.29, .65, .04)
        }, True).T
        pulse = locomotion.delay(pull, 2) + .21 * np.abs(wave(n, 12)) * cover
        sway = keys(n, {0: .45, .29: 1, .52: -.36, .74: -.89, .91: .18}, True)
        if queen:
            sway = -locomotion.delay(sway, 20)
            peer = locomotion.delay(peer, -14)
        c.P[:, 2] = -(.066 + .033 * cover - .009 * pull) * self.k
        c.P[:, 0] = .054 * sway * self.k
        c.P[:, 1] = self.k * (.038 * cover - .026 * peer)
        c.turn('pelvis', X, 6 + 8 * cover).turn('pelvis', Y, -5 * sway)
        c.spine(16 + 13 * cover + 5 * pulse, 9 * sway + 12 * peer, 6 * locomotion.delay(sway, 3))
        if queen:
            # Curl the body below the head. Let the rain-heavy fringe
            # point down even at the bottom of the second sob.
            c.level(.88, 18 + 5 * cover + 8 * locomotion.delay(pulse, 3) - 32 * peer,
                    -17 * peer + 7 * sway, -12 + 6 * pulse)
        else:
            c.neck(17 + 10 * locomotion.delay(pulse, 3) - 30 * peer, 19 * peer, 10 + 6 * pulse)
        r = self.r
        scale = r.h('head')[2] / 1.5
        face = c.heads()[:, r.idx['head']]
        for side, sign in (('l', 1), ('r', -1)):
            part = peer if (side == 'r') == queen else peer * .19
            shake = locomotion.delay(pulse, 1 if sign == 1 else 4)
            palm = np.stack((sign * (.054 + .121 * part + .008 * shake), -.17 + .031 * part,
                             -.067 + .024 * shake - .105 * part), 1)
            self.hand_on(c, side, face + Q.rot(c.g('head'), palm * scale), (.55, .5, -1), False)
            way = r.way(f'hand_{side}')
            across = Q.unit(r.h(f'index_01_{side}') - r.h(f'pinky_01_{side}'))
            normal = Q.unit(np.cross(way, across)) * sign
            fingers = Q.rot(c.g('head'), np.array([-sign * .25, .10, 1.0]))
            back = Q.rot(c.g('head'), np.array([-sign * .3, 1.0, 0]))
            c.set(f'hand_{side}', Q.mul(Q.frame(fingers, back), Q.conj(Q.frame(way, normal))))
            c.grasp(side, .08 + .11 * shake + .16 * part, .31, .14, 21 + sign)
        return self.plant(c.close())

    def siren_run(self):
        """The screamer catches with the left foot. The Siren hooks a long arm round the prey."""
        c = self.new(.6333, True)
        n = c.n
        queen = self.name == 'siren'
        q = .448 if queen else .542
        swing = keys(n, {0: -1., q - .08: .76, q: 1., .9: -.77}, True)
        load, drop = keys(n, {0: (.47, .32), .112: (1, 1), .258: (.77, .23),
                              q - .064: (-.1, -.24), q + .112: (-1, .82),
                              q + .264: (-.4, .11), .93: (.05, -.17)}, True).T
        lag = locomotion.delay
        c.P[:, 0] = .041 * self.k * load
        c.P[:, 1] = -.028 * self.k * lag(drop, 1)
        c.P[:, 2] = -(.047 + .081 * drop) * self.k
        c.turn('pelvis', X, 14 + 8 * drop).turn('pelvis', Z, 14 * swing).turn('pelvis', Y, -8 * load)
        c.spine((26 if queen else 17) + 6 * lag(drop, 1), -22 * lag(swing, 1), 11 * lag(load, 1))
        c.level(.89, 3 + 9 * lag(drop, 3), -9 * lag(swing, 3), (-26 if queen else 13) + 6 * lag(load, 3))
        walker.shoulders(c, 'Zombie_Walk_Fwd_Loop', .16, .21)
        for j, side in enumerate('lr'):
            w = (1 - 2 * j) * lag(swing, 1 + j)
            if queen:
                # The leading hand hooks inward. The trailing elbow
                # folds and the wrist circles below shoulder height.
                path = (.29 + .19 * w, .61 + .29 * w, -.24 + .37 * lag(w, 1) - .18 * drop)
            elif j:
                path = (.29 + .09 * w, .32 + .39 * w, -.62 + .25 * lag(w, 1))
            else:
                path = (.32 - .07 * w, .81 + .08 * w, -.12 + .26 * lag(w, 1))
            walker.hand(c, side, np.stack(path, 1), -6 + 21 * lag(w, 2), .21 - .12 * w)
        return self.gait(c, 5.0 / self.k ** .5, (.318, .35), q, .75, (.16, .232),
                         (39, 47), (3, 5), (5, 11), ahead=.04, soft=.63).close()

    def brute_walk(self):
        c = self.new(1.2, True)
        lag = locomotion.delay
        q = self.bearing.second
        # The plated arm shortens the right stride. The left foot breaks
        # the fall, but the body stays over the right one before it turns.
        load, drop, stride = keys(c.n, {
            0: (.16, .55, -1), .08: (.67, .82, -.76), .22: (1, .14, .26),
            q - .05: (.19, .29, .96), q + .089: (-.79, 1, .79),
            q + .19: (-1, .64, .26), .81: (-.82, .17, -.52), .92: (-.18, .24, -.86)}, True).T
        c.P[:, 0] = self.k * .096 * load
        c.P[:, 1] = self.k * (.016 - .041 * drop)
        c.P[:, 2] = -self.k * (.052 + .091 * drop)
        c.turn('pelvis', X, 8 + 7 * drop).turn('pelvis', Z, 14 * stride).turn('pelvis', Y, -6 * load)
        c.spine(16 + 12 * lag(drop, 2), -25 * lag(stride, 2), 11 * lag(load, 2) - 5)
        c.level(.85, 5 + 13 * lag(drop, 4), -9 * lag(stride, 4), 7 - 5 * load)
        walker.shoulders(c, 'Zombie_Walk_Fwd_Loop', .22, .39)
        heavy = lag(stride, 4)
        walker.hand(c, 'r', np.stack((.37 + .08 * load, .08 - .24 * heavy, -.86 + .07 * drop), 1),
                    19 + 10 * heavy, .73 + .11 * drop, (.81, -.75, -.25))
        walker.hand(c, 'l', np.stack((.36 - .10 * load, .28 + .42 * lag(stride, 2), -.67 + .14 * stride), 1),
                    6 - 20 * stride, .24 + .12 * lag(drop, 3))
        return self.gait(c, 2.0 / self.k, (q + .059, 1 - q + .032), q, .94,
                         (.15, .076), (33, 18), (-7, -5), (11, 19)).close()

    def charge(self):
        c = self.new(.7, True)
        # Shoulder first, low over the leading knee. The elbow locks on
        # landing and the off hand keeps the heavy side from spinning out.
        lag = locomotion.delay
        q = .465
        drop, turn = keys(c.n, {0: (.42, -1), .123: (.79, -.45), .298: (0, .72),
                                q: (.53, 1), .603: (1, .58), .828: (.13, -.83)}, True).T
        c.P[:, 0] = self.k * .058 * lag(-turn, 2)
        c.P[:, 2] = -self.k * (.069 + .117 * drop)
        c.turn('pelvis', X, 24 + 6 * drop).turn('pelvis', Z, 16 * turn)
        c.spine(23 + 9 * lag(drop, 1), 13 - 21 * lag(turn, 1), -5 + 6 * turn)
        c.level(.9, 8 + 9 * lag(drop, 2), -12 - 4 * turn, 6 * lag(turn, 2))
        guard = lag(drop, 2)
        walker.hand(c, 'r', np.stack((.06 - .085 * turn, .68 + .11 * guard, -.09 + .104 * guard), 1),
                    -26 + 9 * guard, .84 + .1 * guard, (1, .23, -.12), 40)
        arm = lag(turn, 2)
        walker.hand(c, 'l', np.stack((.37 - .12 * turn, .067 + .69 * arm, -.43 + .26 * abs(arm)), 1),
                    10 - 13 * arm, .53 + .24 * guard)
        return self.gait(c, 7.0 / self.k, (.299, .34), q, .82,
                         (.31, .224), (46, 37), (0, 0), (7, 11), ahead=.06, soft=.5).close()

    def slam(self):
        c = self.new(2.1)
        n, h = c.n, 1.16 / 2.1
        # Counter-squat, lift with the trunk, then throw the elbows. The
        # support arm catches up just after the plated knuckles.
        load, sink, lean, twist = keys(n, {
            0: (0, 0, 0, 0), .154: (-.75, .48, .24, -.39), .31: (-1, .11, -.57, -1),
            .411: (-.48, .02, -.86, -.85), h - .08: (.38, .23, -.09, -.16),
            h: (.94, 1, 1., .69), h + .028: (1, .954, 1.008, .84), .675: (.84, .805, .89, .57),
            .76: (.44, .91, .71, .18), .873: (-.13, .16, -.09, -.22), 1: (0, 0, 0, 0)}).T
        c.P[:, 0] = self.k * .109 * load
        c.P[:, 1] = -self.k * .129 * lean
        c.P[:, 2] = -self.k * (.036 + .365 * sink)
        c.turn('pelvis', X, 10 + 16 * lean).turn('pelvis', Z, 9 * twist)
        catch = keys(n, {0: 0, h - .036: 0, h: 0.0, h + .028: 1, .641: .74, .763: 0, 1: 0})
        c.spine(10 + 44 * lean + 9.5 * catch, 15 * twist, -5 + 9 * load + 19 * catch)
        snap = keys(n, {0: 0, .35: -16, .49: -5, .61: 24, .69: 8, .83: 14, .91: -5, 1: 0})
        c.level(.78, snap, 9 * twist, 6 - 11 * load)
        for hand, d in (('r', 0.), ('l', .018)):
            strike = h + d
            arc = keys(n, {
                0: (.35, .2, -.8), .147: (.55, .36, -.57), .30 + d: (.34, .37, .82),
                .424 + d: (.215, -.09, .95), strike - .065: (.16, .88, .43),
                strike: (.095, .41 - 4.5 * d, -.89 - 2 * d), strike + .05: (.14, .51, -.7),
                .695: (.16, .75, -.48), .79 + d: (.42, .28, -.66), .91: (.39, -.13, -.84), 1: (.35, .2, -.8)})
            curl = keys(n, {0: .35, .34: .13, .48: .93, strike: .98, .73: .64, .88: .25, 1: .35})
            walker.hand(c, hand, arc, 6 - 13 * lean, curl, (1, .11, -.13), 21)
            c.grasp(hand, curl, .33, .16, 5)
        self.ends(c, .135, .84)
        step = walker.step(c, .311, h - .036, .74, .945, -.195, .10) * self.k
        self.plant(c, l=step, pitch=(0, 25 * np.clip(lean, 0, 1)))
        c.hit = 1.16
        return walker.settle(self, c)

    def roar(self):
        c = self.new(2.6)
        n, h = c.n, .8 / 2.6
        # It folds over its chest for breath. Two pulses of the cry travel
        # down the ribs, and the large hand is last to come to rest.
        breath, roll, open_ = keys(n, {
            0: (0, 0, 0), .124: (-.62, -.73, -.32), .203: (-1, -.53, -.37),
            h: (.79, .41, .83), .38: (1, .84, 1), .485: (.65, .71, .86),
            .562: (.93, .12, .95), .695: (.54, -.67, .74), .79: (-.27, -.33, .28),
            .87: (-.06, .25, -.04), 1: (0, 0, 0)}, False).T
        rasp = np.sin(c.t * 72) * np.clip(breath, 0, 1)
        c.P[:, 0] = .087 * self.k * roll
        c.P[:, 1] = self.k * (.054 * breath - .026)
        c.P[:, 2] = -self.k * (.112 - .087 * breath)
        c.turn('pelvis', X, 9 - 5 * breath).turn('pelvis', Z, -9 * roll)
        c.spine(15 - 24 * breath + 1.5 * rasp, 17 * roll, -7 + 7 * roll)
        c.level(.71, 7 - 35 * breath + 4 * rasp, -21 * roll, 6 + 9 * breath)
        for hand, side in (('l', 1), ('r', -1)):
            x = .37 + .37 * open_ + .04 * roll
            y = .18 - .44 * breath
            z = -.71 + (.54 if side > 0 else .38) * open_ + .084 * roll * side
            walker.hand(c, hand, np.stack((x, y, z), 1), 12 + 19 * open_, .46 - .35 * open_ + .09 * rasp)
        self.ends(c, .15, .83)
        self.plant(c)
        c.hit = .8
        return walker.settle(self, c)

    def spit(self):
        c = self.new(1.8)
        boss = self.name == 'glutton'
        # Two dry contractions, a long intake, then a short squeeze at the
        # instant of release. The Glutton tips sideways under its load.
        h = 1.0 / 1.8
        load, push, roll = keys(c.n, {
            0: (0, 0, 0), .13: (.34, .18, -.4), .21: (.11, -.05, -.27),
            .33: (.59, .08, .3), h - .09: (1, -.17, 1),
            h: (-.56, 1, .2), h + .066: (-.82, .76, -.7),
            .73: (-.44, .54, -.35), .82: (.09, -.12, .25), 1: (0, 0, 0)}).T
        chin = keys(c.n, {0: 0, .16: -.48, .26: .15, .41: -.64, h - .05: -1,
                            h: .69, h + .05: 1, .72: .38, .81: .18, .87: -.13, 1: 0})
        side = -1 if boss else 1
        c.P[:, 0] = self.k * side * (.087 if boss else .055) * roll
        c.P[:, 1] = self.k * (.057 * load - .058 * push)
        c.P[:, 2] = -self.k * (.054 + .044 * load + .102 * push)
        c.turn('pelvis', X, 10 * push - 6 * load).turn('pelvis', Z, -7 * side * roll)
        c.spine(self.bearing.back - 13 * load + (24 if boss else 18) * push, 16 * roll * side, -9 * roll * side)
        c.level(.82, 27 * chin + 7 * push, 7 * roll * side, self.bearing.cant + 5 * chin)
        for i, hand in enumerate('lr'):
            swing = keys(c.n, {0: 0, .23: .17, .41: -.28, h - .064: -.43,
                               h + i * .052: .46, .71: .28, .86: -.13, 1: 0})
            x = self.bearing.spread + .17 * push
            y = self.bearing.lead[i] + swing * side
            z = -.76 + .33 * abs(swing) + .21 * push
            if boss and i == 0:
                x, y, z = -.03 + .3 * push, .75 - .17 * load, -.37 - .23 * load
            walker.hand(c, hand, np.stack((x, y, z), 1), 12 + 19 * swing, .28 + .36 * load - .21 * push)
        self.ends(c, .12, .82)
        self.plant(c)
        c.hit = 1.0
        return c

    def belly_walk(self):
        c = self.new(1.4, True)
        b = self.bearing
        boss = self.name == 'glutton'
        lag = locomotion.delay
        q = b.second
        # Pause with both feet down. The pelvis shifts first. The shoulder
        # rolls over the new support and rebounds as the heel comes up.
        load, drop = keys(c.n, {0: (.07, .42), .116: (.47, .75), .275: (1, .23),
                                q - .07: (.26, .12), q + .09: (-.59, 1),
                                q + .19: (-.98, .51), .89: (-.45, .08)}, True).T
        ribs = lag(load, b.lag)
        sway = lag(drop, b.lag)
        c.P[:, 0] = self.k * b.sway * load
        c.P[:, 1] = self.k * (.026 - .04 * sway)
        c.P[:, 2] = -self.k * (.039 + b.drop * drop)
        c.turn('pelvis', X, -3 + 9 * drop).turn('pelvis', Y, -9 * load).turn('pelvis', Z, 12 * ribs)
        c.spine(b.back + (17 if boss else 10) * sway, -19 * lag(ribs, 2), 13 * ribs)
        c.level(.87, 4 + 13 * lag(sway, 2), -8 * lag(ribs, 2), b.cant + 7 * ribs)
        walker.shoulders(c, 'Zombie_Walk_Fwd_Loop', .17, .37)
        for i, hand in enumerate('lr'):
            swing = lag(ribs, 3 + i) * (1 - 2 * i)
            x = b.spread + .09 * drop
            y = b.lead[i] + .24 * swing
            z = -.81 + .109 * abs(swing) + .078 * sway
            if boss and i == 0:
                x, y, z = .025 + .072 * swing, .75 - .06 * drop, -.45 - .13 * sway
            walker.hand(c, hand, np.stack((x, y, z), 1), 18 - 14 * swing, .23 + .16 * sway + .22 * i)
        return self.gait(c, .9 / self.k ** .5, (q + .112, 1 - q + .148), q, .94,
                         (.051, .082) if boss else (.087, .044), (17, 11), (-5, -4), (19, 24)).close()

    def make(self, only=()):
        fn = {'Idle1': self.idle1, 'Idle2': lambda: locomotion.idle(self, True),
              'Walk1': lambda: locomotion.walk(self, 0), 'Walk2': lambda: locomotion.walk(self, 1),
              'Walk3': lambda: locomotion.walk(self, 2), 'Run1': lambda: locomotion.run(self),
              'Run2': lambda: locomotion.run(self, True), 'Crawl': self.crawl, 'CrawlIdle': self.crawl_idle, 'CrawlAttack': self.crawl_attack,
              'AttackR': lambda: combat.strike(self, 'r'), 'AttackL': lambda: combat.strike(self, 'l'),
              'AttackBoth': lambda: combat.strike(self, 'both'), 'Bite': lambda: combat.strike(self, 'bite'),
              'Bash': self.bash, 'Scream': self.scream, 'LieBack': self.lie_back, 'LieFront': self.lie_front,
              'GetUpBack': self.get_up_back, 'GetUpFront': self.get_up_front, 'DigOut': self.dig_out, 'Hide': self.hide,
              'Leap': self.leap, 'LeapLand': self.leap_land, 'Stagger': lambda: combat.reaction(self, 'stagger'),
              'FallCrawl': self.fall_crawl, 'Eat': self.eat,
              'HitChest': lambda: combat.reaction(self, 'chest'), 'HitHead': lambda: combat.reaction(self, 'head'),
              'Weep': self.weep, 'SirenRun': self.siren_run, 'BruteWalk': self.brute_walk, 'Charge': self.charge, 'Slam': self.slam,
              'Roar': self.roar, 'Spit': self.spit, 'BellyWalk': self.belly_walk}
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
