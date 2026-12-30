"""The Brute at a car and at a BTR (Kalkune #233): he hits the car away, lifts it over, heaves the BTR over, and breaks its gun.
All places are in the space of his start beside the vehicle, as in on_cars.py: (o left, f ahead, z). While he lifts, the vehicle turns
round the line on the ground under its far wheels, by `roll` degrees in each frame, and his hands go with it."""
import numpy as np

from . import quat as Q
from .motion import FPS, ease
from .on_cars import BTR, CAR, Place, Rider, TURRET

RIG = 'brute'
# from = m from the feet to the middle of the vehicle; z = along it
SWING = dict(car=CAR, x=2.06, z=.15, T=2.4, hit=35 / 30)
LIFT = dict(car=CAR, x=1.36, z=.15, T=3.2, hands=(33 / 30, 60 / 30), turn=65, power=1.7, pivot=.68, grip=(.655, .24), under=(0, -1))
HEAVE = dict(car=BTR, x=2.02, z=0.0, T=5.4, hands=(39 / 30, 123 / 30), turn=48, power=1.35, pivot=1.37, grip=(1.235, .965), under=(.68, -.73))
GUN = dict(car=BTR, far=2.12, aside=.12, T=2.6, hit=36 / 30)              # from the middle of the turret along the barrel
GUN_UP = dict(car=BTR, x=2.02, z=-2.28, T=3.6, hit=60 / 30)
CLIPS = {'BruteSwing': SWING, 'BruteLift': LIFT, 'BruteHeave': HEAVE, 'BruteGun': GUN, 'BruteGunUp': GUN_UP}
BARREL = 2.043 + .035        # m: the upper side of the barrel, level
SLOW = {'BruteHeave'}
INFO = {k: dict(hit=round(c['hit'], 4)) for k, c in CLIPS.items() if 'hit' in c}


def roll(c, t):
    """Degrees that the vehicle has turned at the second `t`."""
    a, b = c['hands']
    return c['turn'] * np.clip((np.asarray(t) - a) / (b - a), 0, 1) ** c['power']


def turned(c, o, x, y, t):
    """A point of the vehicle (x to his side, y up) in the space of the start."""
    a = np.radians(roll(c, t))
    u, v = x + c['pivot'], y
    d, z = u * np.cos(a) - v * np.sin(a), u * np.sin(a) + v * np.cos(a)
    return np.stack(np.broadcast_arrays(o, c['x'] + c['pivot'] - d, z), -1)


def side(**k):
    """The same for both hands or feet: `A=(out, f, z)`."""
    out = {}
    for name, v in k.items():
        out[name + 'l'] = v
        out[name + 'r'] = (-v[0], *v[1:]) if name in 'AFN' else v
    return out


class Heaver(Rider):
    hold = None
    sinks = .35

    def track(self, T, steps):
        p = super().track(T, steps)
        if self.hold:
            c = self.hold
            t = np.arange(len(p['P'])) / FPS
            a, b = c['hands']
            on = (t >= a - 1e-6) & (t <= b + 1e-6)
            ang = np.radians(roll(c, t))
            n = np.stack([np.zeros(len(t)), -(c['under'][0] * np.cos(ang) - c['under'][1] * np.sin(ang)), c['under'][0] * np.sin(ang) + c['under'][1] * np.cos(ang)], 1)
            for s, k in (('l', 1), ('r', -1)):
                p[f'A{s}'] = np.where(on[:, None], turned(c, k * c['wide'], *c['grip'], t), p[f'A{s}'])
                p[f'N{s}'] = np.where(on[:, None], n, p[f'N{s}'])
                p[f'D{s}'] = np.where(on[:, None], np.stack([np.full(len(t), .1), n[:, 2] * -1, n[:, 1] * -1], 1), p[f'D{s}'])
                p[f'G{s}'] = np.where(on, 1.0, p[f'G{s}'])
        # Rider can relax a grip while solving the arms. Preserve the
        # original contact window for the independent surface check.
        self.braced = {s: p[f'G{s}'] > .98 for s in 'lr'}
        return p

    def stand(self, **k):
        """He stands: the ankles, the hands beside him."""
        out = dict(way=(0, 0, 0, 0, 0), P=(0, 0, 1.24), rot=(6, 0, 0), spine=(12, 0, 0), head=(-8, 0, 0))
        out.update(side(F=(.30, 0, .13), A=(.4, .6, 1.2), N=(0, 0, 1), W=1.0, G=0.0, a=(.55, .30, 1.25), d=(.1, .5, -.9), n=(-.6, .4, -.3), D=(.1, 1, 0), c=.5, e=(1, -.5, -.2), f=(.2, 0, -1.1), k=(.3, 1, .1), t=0.0))
        out['Fl'], out['Fr'] = (.30, .06, .13), (-.30, -.10, .13)
        out.update(k)
        return out

    def do(self, name, steps, hold=None, shake=(1.2, 2, 2)):
        T = CLIPS[name]['T']
        self.hold, self.push = hold, None
        c = self.ride(T, steps, Place(None, (0, 0, 0), 0), self.base, self.base, (.25, .84), shake, seed=sum(map(ord, name)))
        self.hold = None
        return c

    def swing(self):
        """Both arms go back to his right, then through the side of the car."""
        d, h = SWING['x'] - .745, SWING['hit']
        back = dict(P=(-.16, -.14, 1.16), rot=(10, -34, -6), spine=(10, -44, -6), head=(-6, 62, 0), cl=1.0, cr=1.0,
                    al=(-.62, .16, 1.72), ar=(.92, -.34, 1.86), dl=(-.6, .2, .6), dr=(.3, -.3, .9), nl=(0, -.6, .6), nr=(-.6, .5, .4), el=(.4, .9, -.2), er=(1, -.2, .1))
        return self.do('BruteSwing', [
            (0, self.stand()),
            (.30, dict(P=(.04, .06, 1.12), rot=(18, 10, 0), spine=(22, 8, 0), head=(-26, 0, 0), al=(.72, .30, 1.35), ar=(.72, .30, 1.35), cl=.9, cr=.9)),
            (.78, back),
            (h - .20, dict(back, P=(-.18, -.18, 1.13), spine=(8, -50, -6))),
            (h - .08, dict(P=(-.02, .26, 1.08), rot=(26, -14, 0), spine=(20, -14, 0), head=(-14, 24, 0), Fl=(.34, .66, .13), tr=20.0,
                           al=(.10, .92, 1.10), ar=(.62, .55, 1.25), dl=(0, 1, 0), dr=(0, 1, 0), nl=(-.4, .9, 0), nr=(-.7, .6, 0))),
            (h, dict(P=(.04, .62, .98), rot=(40, 2, 0), spine=(24, 8, 0), head=(-22, 0, 0), Al=(.20, d, .74), Ar=(-.16, d, .72), Nl=(0, -1, 0), Nr=(0, -1, 0), Dl=(.2, 0, 1), Dr=(.2, 0, 1), Gl=1.0, Gr=1.0, tr=35.0)),
            (h + .06, dict(P=(.07, .62, .98), Al=(.24, d + .03, .74), Ar=(-.12, d + .03, .72))),
            (h + .18, dict(P=(.12, .46, 1.04), rot=(30, 24, 4), spine=(20, 30, 4), head=(-14, -20, 0), Gl=0.0, Gr=0.0, al=(.95, .72, 1.05), ar=(-.35, 1.10, 1.02), dl=(.8, .6, .1), dr=(-.7, .7, 0), nl=(.3, .6, -.4), nr=(0, .8, -.4))),
            (h + .50, dict(P=(.08, .28, 1.12), rot=(20, 14, 0), spine=(20, 14, 0), head=(-14, -10, 0), al=(.80, .40, 1.15), ar=(.10, .80, 1.15), tr=10.0)),
            (h + .74, dict(P=(.02, .08, 1.18), Fl=(.30, .30, .24), al=(.62, .34, 1.2), ar=(.5, .4, 1.2), dl=(.1, .5, -.9), dr=(.1, .5, -.9))),
            (h + .92, self.stand()), (SWING['T'], self.stand())])

    def lift(self):
        """He squats, puts the fingers under the sill, and turns the car over."""
        c = dict(LIFT, wide=.44)
        a, b = c['hands']
        g = lambda t, o=.44: tuple(turned(c, o, *c['grip'], t))
        reach = side(A=(.44, c['x'] - c['grip'][0] - .02, .17), G=1.0, N=(0, 0, -1), D=(.1, 1, 0), c=.25)
        return self.do('BruteLift', [
            (0, self.stand()),
            (.34, dict(P=(0, .02, 1.16), rot=(4, 0, 0), spine=(-6, 0, 0), head=(-14, 0, 0), **side(a=(.90, .10, 1.75), d=(.5, .3, .8), n=(0, .9, 0), c=.3))),
            (a - .22, dict(P=(0, -.30, .66), rot=(42, 0, 0), spine=(24, 0, 0), head=(-40, 0, 0), Fl=(.42, .06, .13), Fr=(-.42, -.02, .13), **side(a=(.46, .40, .30), d=(0, .9, -.3), n=(0, .2, 1), c=.25, k=(.9, 1, 0)))),
            (a - .04, dict(P=(0, -.28, .62), rot=(46, 0, 0), spine=(24, 0, 0), **reach)),
            (a + .30, dict(P=(0, -.20, .78), rot=(36, 0, 0), spine=(20, 0, 0), head=(-34, 0, 0), cl=.5, cr=.5)),
            (a + .55, dict(P=(0, .02, 1.08), rot=(24, 0, 0), spine=(16, 0, 0), head=(-20, 0, 0), Fr=(-.38, .30, .20), tr=20.0)),
            (a + .72, dict(P=(0, .26, 1.16), rot=(20, 0, 0), spine=(12, 0, 0), Fr=(-.36, .62, .13), tr=0.0, tl=20.0)),
            (b, dict(P=(0, .62, 1.12), rot=(26, 0, 0), spine=(14, 0, 0), head=(-14, 0, 0), tl=45.0, Al=g(b), Ar=g(b, -.44))),
            (b + .12, dict(P=(0, .70, 1.10), rot=(30, 0, 0), spine=(18, 0, 0), Gl=0.0, Gr=0.0, tl=50.0, **side(a=(.40, 1.62, 1.45), d=(0, .6, .8), n=(0, .9, -.3)))),
            (b + .48, dict(P=(0, .56, 1.16), rot=(18, 0, 0), spine=(16, 0, 0), head=(-8, 0, 0), tl=30.0, **side(a=(.62, 1.0, 1.25), d=(.1, .6, -.6), n=(-.4, .4, -.5)))),
            (b + .66, dict(P=(0, .30, 1.20), Fl=(.32, .20, .13), Fr=(-.34, .38, .26), tl=0.0, tr=20.0)),
            (b + .84, self.stand()), (c['T'], self.stand())], c)

    def heave(self):
        """The BTR: the hands under the slope of its side, up with the legs, step by step under it, and a last push."""
        c = dict(HEAVE, wide=.26)
        a, b = c['hands']
        g = lambda t, o=.26: turned(c, o, *c['grip'], t)
        steps = [
            (0, self.stand()),
            (.40, dict(P=(0, -.02, 1.18), rot=(0, 0, 0), spine=(-8, 0, 0), head=(-16, 0, 0), **side(a=(.95, .05, 1.70), d=(.5, .3, .8), n=(0, .9, 0), c=.9))),
            (a - .30, dict(P=(0, -.26, .86), rot=(26, 0, 0), spine=(20, 0, 0), head=(-26, 0, 0), Fl=(.40, .02, .13), Fr=(-.40, -.16, .13), **side(a=(.40, .48, .78), d=(0, .9, .2), n=(0, .5, .9), c=.2, k=(.8, 1, 0)))),
            (a - .04, dict(P=(0, -.20, .82), rot=(28, 0, 0), spine=(20, 0, 0), Gl=1.0, Gr=1.0, **side(e=(.15, -.5, -1), A=(.26, c['x'] - c['grip'][0] - .03, .92), N=(0, -.68, -.73), D=(.1, .73, .68))))]
        n = 5                                   # steps under it
        at = lambda t: float(g(t)[1])
        root = lambda t: at(t) - at(a)
        feet = {'l': (.40, .02), 'r': (-.40, -.16)}
        for i in range(n):
            t0, t1 = a + .55 + (b - a - .65) * i / n, a + .55 + (b - a - .65) * (i + 1) / n
            s = 'rl'[i % 2]
            k = 1 if s == 'l' else -1
            to = root(t1 + .15) - .02 - (.18 if i < n - 1 else .10)
            m, h = (t0 + t1) / 2, lambda t: min(1.14, .78 + .38 * float(ease((t - a) / 1.5)))
            f0 = feet[s][1]
            lean = lambda t: 30 - 10 * float(np.clip((t - a) / (b - a), 0, 1))
            steps.append((m, dict(P=(.05 * -k, root(m) - .40, h(m)), rot=(lean(m), 4 * k, 0), spine=(14, -4 * k, 0), head=(-24, 0, 6 * k), **{f'F{s}': (.34 * k, (f0 + to) / 2, .20), f't{s}': 22.0})))
            feet[s] = (.34 * k, to)
            steps.append((t1, dict(P=(.03 * k, root(t1) - .40, h(t1)), rot=(lean(t1), -3 * k, 0), spine=(14, 3 * k, 0), head=(-24, 0, 0), **{f'F{s}': (.34 * k, to, .13), f't{s}': 0.0, f't{"lr"[s == "l"]}': 24.0})))
        r = root(b)
        steps += [
            (b, dict(P=(0, r - .28, 1.16), rot=(18, 0, 0), spine=(8, 0, 0), head=(-22, 0, 0), Al=tuple(g(b)), Ar=tuple(g(b, -.26)), **{f't{"rl"[n % 2]}': 45.0})),
            (b + .16, dict(P=(0, r - .02, 1.18), rot=(24, 0, 0), spine=(10, 0, 0), Gl=0.0, Gr=0.0, **side(a=(.36, r + 1.05, 2.45), d=(0, .6, .8), n=(0, .8, .5), c=.2))),
            (b + .55, dict(P=(0, r - .14, 1.14), rot=(14, 0, 0), spine=(20, 0, 0), head=(-6, 0, 0), tl=0.0, tr=0.0, Fl=(.32, r - .06, .13), Fr=(-.32, r - .24, .13), **side(a=(.66, r + .30, 1.15), d=(.1, .4, -.9), n=(-.6, .4, -.3), c=.5))),
            (c['T'], dict(self.stand(), P=(0, r - .10, 1.24), Fl=(.30, r - .04, .13), Fr=(-.30, r - .20, .13), **side(a=(.55, r + .2, 1.25))))]
        # the root goes under the vehicle with him and stays there
        for i, (t, s) in enumerate(steps):
            s = dict(s)
            s['way'] = (0, float(max(0, r - .10) * ease((t - a - .3) / (b - a - .1))), 0, 0, 0)
            steps[i] = (t, s)
        return self.do('BruteHeave', steps, c, shake=(2.2, 2.4, 3))

    def gun(self):
        """The barrel points at him: both fists from over the head."""
        h, o, f = GUN['hit'], GUN['aside'], GUN['far'] - 1.48
        up = dict(P=(0, -.10, 1.27), rot=(-10, 0, 0), spine=(-16, 0, 0), head=(-4, 0, 0), cl=1.0, cr=1.0, **side(a=(.20, -.10, 2.72), d=(-.2, -.6, .8), n=(-.5, .8, .3), e=(1, .5, .2)))
        blow = side(N=(0, 0, 1), D=(-.15, 1, 0), G=1.0)
        return self.do('BruteGun', [
            (0, self.stand()),
            (.34, dict(P=(0, .04, 1.10), rot=(16, 0, 0), spine=(20, 0, 0), head=(-34, 0, 0), cl=.9, cr=.9, **side(a=(.62, .36, 1.30)))),
            (.80, up), (h - .18, dict(up, P=(0, -.14, 1.28), spine=(-20, 0, 0))),
            (h - .07, dict(P=(0, .04, 1.22), rot=(8, 0, 0), spine=(4, 0, 0), head=(-14, 0, 0), **side(a=(.16, .52, 2.62), d=(-.1, .7, .6), n=(-.3, .3, -.8)))),
            (h, dict(P=(0, .12, 1.18), rot=(16, 0, 0), spine=(16, 0, 0), head=(-20, 0, 0), Al=(o + .09, f, BARREL), Ar=(o - .09, f + .05, BARREL), **blow)),
            (h + .10, dict(P=(0, .10, 1.08), rot=(26, 0, 0), spine=(26, 0, 0), Al=(o + .10, f - .02, 1.70), Ar=(o - .08, f + .02, 1.70))),
            (h + .34, dict(P=(0, .06, 1.08), rot=(24, 0, 0), spine=(24, 0, 0), Al=(o + .10, f - .04, 1.72), Ar=(o - .08, f, 1.72))),
            (h + .62, dict(P=(0, .0, 1.18), rot=(10, 0, 0), spine=(14, 0, 0), head=(-10, 0, 0), Gl=0.0, Gr=0.0, cl=.6, cr=.6, **side(a=(.60, .34, 1.35)))),
            (h + .92, self.stand()), (GUN['T'], self.stand())])

    def gun_up(self):
        """The barrel looks ahead: a foot on the tyre, a knee on the deck, and one fist on the barrel."""
        h, x = GUN_UP['hit'], GUN_UP['x']
        edge = side(A=(.36, x - 1.02, 1.74), N=(0, -.72, .69), D=(.1, .69, .72), G=1.0, c=.4)
        return self.do('BruteGunUp', [
            (0, self.stand()),
            (.36, dict(P=(0, -.06, 1.02), rot=(18, 0, 0), spine=(14, 0, 0), head=(-34, 0, 0), **side(a=(.50, .46, 1.55), d=(0, .7, .7), n=(0, .8, -.5), c=.2))),
            (.58, dict(P=(0, .04, 1.20), rot=(16, 0, 0), spine=(14, 0, 0), **edge)),
            (.84, dict(P=(.06, .10, 1.34), rot=(20, 4, 0), spine=(16, 0, 0), Fr=(-.32, .42, 1.22), tr=0.0, kr=(2.5, 1, .4), tl=25.0)),
            (1.22, dict(P=(-.04, .40, 1.92), rot=(34, 0, 0), spine=(16, 0, 0), head=(-26, 0, 0), Al=(.40, x - .72, 1.92), Nl=(0, 0, 1), Dl=(.2, 1, 0), Wl=0.0, fl=(.26, -.30, -1.0), tl=50.0, Gr=.4)),
            (1.46, dict(P=(-.02, .60, 2.06), rot=(28, -14, 0), spine=(10, -20, 0), head=(-20, 24, 0), Gr=0.0, ar=(.42, .62, 3.10), dr=(0, -.4, .9), nr=(-.3, .9, .2), cr=1.0, er=(1, .3, 0), fl=(.30, -.10, -.80), tl=80.0)),
            (h - .16, dict(P=(-.02, .60, 2.08), rot=(26, -16, 0), spine=(6, -24, 0), ar=(.44, .50, 3.18))),
            (h, dict(P=(.02, .66, 2.04), rot=(68, 6, 0), spine=(24, 14, 0), head=(-34, 0, 0), Ar=(-.10, x - .02, BARREL), Nr=(0, 0, 1), Dr=(0, 1, 0), Gr=1.0)),
            (h + .10, dict(P=(.02, .66, 2.08), rot=(70, 6, 0), Ar=(-.12, x - .06, 1.96))),
            (h + .36, dict(P=(0, .60, 1.96), rot=(44, 0, 0), spine=(18, 0, 0), head=(-26, 0, 0), Gr=0.0, ar=(.46, 1.10, 1.95), dr=(0, .9, -.2), nr=(0, 0, -1), cr=.4, fl=(.28, -.34, -1.0), tl=50.0)),
            (h + .64, dict(P=(.04, .22, 1.50), rot=(22, 0, 0), spine=(16, 0, 0), Al=(.36, x - 1.02, 1.74), Nl=(0, -.72, .69), Dl=(.1, .69, .72), Ar=(-.36, x - 1.02, 1.74), Nr=(0, -.72, .69), Dr=(.1, .69, .72), Gr=1.0, fl=(.26, -.16, -1.08), tl=24.0)),
            (h + .84, dict(P=(.04, .02, 1.20), rot=(12, 0, 0), Wl=1.0, Fl=(.30, .02, .13), tl=0.0, Gl=.3, Gr=.3, Fr=(-.32, .30, .80))),
            (h + 1.04, dict(P=(0, -.02, 1.08), rot=(14, 0, 0), spine=(18, 0, 0), Gl=0.0, Gr=0.0, Fr=(-.30, -.10, .13), **side(a=(.55, .36, 1.2), d=(.1, .5, -.9), n=(-.6, .4, -.3), c=.5))),
            (h + 1.30, self.stand()), (GUN_UP['T'], self.stand())])

    def make(self, only=()):
        return {k: f() for k, f in dict(BruteSwing=self.swing, BruteLift=self.lift, BruteHeave=self.heave, BruteGun=self.gun, BruteGunUp=self.gun_up).items() if not only or k in only}


def heaver(d):
    return Heaver(d.r, d.name, d.skin, d.clip('Idle1'), d.clip('CrawlIdle'))


def make(d):
    """The group of blender/build_clips.py."""
    return heaver(d).make() if d.name == RIG else {}


def start(name, s=-1):
    """Where he stands: [x, z, yaw] in the vehicle, on its left (-1) or right side; for the blow on a barrel that points to him [m along the barrel, m beside it]."""
    c = CLIPS[name]
    if name == 'BruteGun':
        return dict(gun=[c['far'], c['aside']])
    return [round(s * c['x'], 3), c['z'], 90 * s]


assert TURRET[2] == -1.02
