"""The climb out of a burrow in short pieces that meet in shared poses (Kalkune #118). All places are in the space of the HOLE:
the middle of the hole is 0, `f` = metres ahead of it (-Y), z = 0 the ground. The palms lie on the RIM, a circle at the height 0;
the ground of the game has the same circle. A clip itself stands on its root: `out` of a piece = how far the root is ahead of the
middle of the hole in each frame, and the game moves the body by it."""
import numpy as np

from . import quat as Q
from .motion import FPS, Clip, X, Y, Z, ease, jitter, keys, smooth, widen
from .clips import Maker

RIM, BIG_RIM = .55, 1.10          # m: where the palms lie; bosses
DEEP, BIG_DEEP = .55, .80         # m: the loose soil in the hole
OUT, CRAWL_OUT, BIG_OUT = 1.0, 1.3, 1.8        # m from the middle of the hole to the place where it stands
BIG = ('brute', 'glutton', 'siren')
WALKS = ('ReachA', 'ReachB', 'BreakA', 'BreakB', 'HaulA', 'HaulB', 'Shake', 'HangDead')
PIECES = {'avg': WALKS + ('CrawlOut',), 'fem': WALKS + ('CrawlOut', 'Burst'), 'thin': ('Burst', 'HangDead'),
          'fat': ('ReachA', 'FatBreak', 'FatStuck', 'FatHaul', 'HangDead'), 'brute': ('BigReach', 'BigLift', 'BigHaul'),
          'glutton': ('BigReach', 'BigLift', 'BigHaul'), 'siren': ('SirenRise',)}
LENGTH = dict(ReachA=1.2, ReachB=1.0, BreakA=1.4, BreakB=1.2, HaulA=1.6, HaulB=1.8, Shake=1.4, HangDead=1.0, CrawlOut=1.6, Burst=1.3,
              FatBreak=1.6, FatStuck=1.5, FatHaul=2.2, BigReach=1.4, BigLift=2.0, BigHaul=2.0, SirenRise=2.4)
# What the game and the server read (climb.json). A place of a chain has 1 or 2 pieces: the bit of this place in the number of the
# chain chooses. `phase` 0 = the hand, 1 = the break, 2 = the haul, 3 = it stands.
WAIT, RATE, LATE = .8, (.88, 1.12), .5      # s at most before the start, the speed; a zombie of an open hole needs only the end of a reach
WALK = (('ReachA', 'ReachB'), ('BreakA', 'BreakB'), ('HaulA', 'HaulB'), ('', 'Shake'))
BOSS = (('BigReach',), ('BigLift',), ('BigHaul',))
CHAINS = dict(walker=WALK, maimed=WALK, screamer=WALK, runner=(('Burst',),), lurker=(('Burst',),),
              fat=(('ReachA',), ('FatBreak',), ('FatStuck',), ('', 'FatStuck'), ('FatHaul',)), crawler=(('ReachB',), ('BreakB',), ('CrawlOut',)),
              brute=BOSS, glutton=BOSS, siren=(('SirenRise',),))
PHASE = dict(ReachA=0, ReachB=0, BigReach=0, BreakA=1, BreakB=1, FatBreak=1, FatStuck=1, BigLift=1, SirenRise=1, Burst=2, HaulA=2, HaulB=2,
             CrawlOut=2, FatHaul=2, BigHaul=2, Shake=3, HangDead=1)
GROUND = Q.unit(np.array([.25, 1, .22])), np.array([0, .22, -1.0])         # the fingers and the palm of a hand on the rim


def rim(deg, r=RIM):
    """A place of the rim as (out, ahead, up)."""
    a = np.radians(deg)
    return (r * np.sin(a), r * np.cos(a), 0.0)


def pose(**k):
    """The whole pose: pel = pelvis (x, f, z); rot, spine, head = degrees (forward, left, roll); a? = palm (out, f, z), d? = way of its
    fingers, n? = of its palm, c? = curl, e? = pole of the elbow; f? = ankle (out, f, z) and w? = 0 under the pelvis .. 1 in the hole,
    t? = heel up in degrees, k? = pole of the knee."""
    out = dict(pel=(0, 0, 0), rot=(0, 0, 0), spine=(0, 0, 0), head=(0, 0, 0))
    for s in 'lr':
        out.update({f'a{s}': rim(38), f'd{s}': GROUND[0], f'n{s}': GROUND[1], f'c{s}': .3, f'e{s}': (.9, -.35, .45),
                    f'f{s}': (.10, -.05 if s == 'l' else .08, -.80), f'w{s}': 0.0, f't{s}': 45.0, f'k{s}': (.1, 1, .1)})
    out.update(k)
    return out


def both(name, v):
    return {f'{name}l': v, f'{name}r': v}


UP = dict(d=(.05, .1, 1), n=(0, 1, -.1))
# under the crust: the arms over the head
DOWN = pose(pel=(0, -.04, -1.24), rot=(0, 0, 0), spine=(-2, 0, 0), head=(18, 0, 0), al=(.10, .10, -.17), ar=(.10, .12, -.13),
            **both('d', UP['d']), **both('n', UP['n']), **both('c', .55), **both('e', (.8, .5, -.2)))
# both palms on the rim, the head under the ground
HANGS = pose(pel=(0, -.02, -.82), rot=(4, 0, 0), spine=(8, 0, 0), head=(30, 0, 0))
# the chest is out
CHEST = pose(pel=(0, .02, -.14), rot=(14, 0, 0), spine=(24, 0, 0), head=(-6, 0, 0), **both('e', (.9, -.6, .2)))
# the fat one sits in the hole like a cork
STUCK = pose(pel=(0, .0, -.40), rot=(4, 0, 0), spine=(4, 0, 0), head=(-8, 0, 0), al=rim(52), ar=rim(52), **both('e', (1, -.5, .3)))


def big(**k):
    return pose(**{**dict(al=rim(42, BIG_RIM), ar=rim(42, BIG_RIM), fl=(.16, -.05, -1.1), fr=(.16, .1, -1.1)), **k})


BIG_DOWN = big(pel=(0, -.20, -1.75), rot=(14, 0, 0), spine=(10, 0, 0), head=(20, 0, 0), al=(.22, .20, -.22), ar=(.22, .24, -.16),
               **both('d', UP['d']), **both('n', UP['n']), **both('c', .5), **both('e', (.9, .4, -.2)))
BIG_HANGS = big(pel=(0, -.12, -.98), rot=(22, 0, 0), spine=(34, 0, 0), head=(26, 0, 0))
BIG_CHEST = big(pel=(0, .02, .02), rot=(24, 0, 0), spine=(24, 0, 0), head=(-6, 0, 0), **both('e', (.9, -.6, .2)))


class Climber(Maker):
    """Makes the pieces. `idle`, `prone` = clips of the published file: the poses in which a climb ends."""

    def __init__(self, rig, name, skin, idle, prone):
        self.r, self.name, self.skin = rig, name, skin
        self.k = rig.leg / .878
        self.size = rig.h('head')[2] / 1.64
        self.base, self.lies = idle, prone
        self.big = name in BIG
        self.rim = BIG_RIM if self.big else RIM
        self.far = BIG_OUT if self.big else OUT
        r = self.r
        self.palm, self.grip = {}, {}
        for s, k in (('l', 1), ('r', -1)):
            f = r.way(f'hand_{s}')
            n = Q.unit(np.cross(f, Q.unit(r.h(f'index_01_{s}') - r.h(f'pinky_01_{s}')))) * k
            self.grip[s] = Q.conj(Q.frame(f, n))
            self.palm[s] = .85 * (r.h(f'middle_01_{s}') - r.h(f'hand_{s}')) + n * .022 * self.size

    # ---- the poses of a piece
    def track(self, T, steps):
        """`steps` = [(s, pose or the change of the pose before)] -> {name: (n, ...)}."""
        at, now = {}, {}
        for t, change in steps:
            now = {**now, **change}
            at[t / T] = now
        n = round(T * FPS) + 1
        return {k: keys(n, {t: p[k] for t, p in at.items()}) for k in now}

    def clip(self, T, steps, shake=(0, 0, 0), seed=1, out=None, end=None, feet=(1, 1)):
        """`out` = (from, to, m): when the root goes ahead (parts of the clip); `end` = (from, to, clip): when it goes over to the first frame of a clip at the new root; `feet` = the
        times from which the left and the right foot stand where that clip has them."""
        p = self.track(T, steps)
        n = len(p['pel'])
        t = np.linspace(0, 1, n)
        calm = np.sin(np.pi * np.clip(t, 0, 1)) ** .5
        c = Clip(self.r, n)
        c.t = t
        z = self.size
        c.P[:] = p['pel'] * (z, -1, z) - self.r.h('pelvis') * (1, 1, 1)
        c.P[:, 1] = -p['pel'][:, 1] - self.r.h('pelvis')[1]
        a, b, g = shake
        for ax, i, amp, sd in ((X, 0, a * .3, 0), (Z, 1, b * .4, 1), (Y, 2, a * .4, 2)):
            c.turn('pelvis', ax, p['rot'][:, i] + amp * jitter(n, seed + sd, 3, 8) * calm)
        c.spine(p['spine'][:, 0] + a * jitter(n, seed + 3, 3, 8) * calm, p['spine'][:, 1] + b * jitter(n, seed + 4, 2, 6) * calm,
                p['spine'][:, 2] + a * jitter(n, seed + 5, 3, 7) * calm)
        c.level(.8, p['head'][:, 0], p['head'][:, 1], p['head'][:, 2])
        c.neck(g * jitter(n, seed + 6, 4, 9) * calm, 1.2 * g * jitter(n, seed + 7, 3, 7) * calm, .6 * g * jitter(n, seed + 8, 3, 7) * calm)
        root = np.zeros(n) if out is None else out[2] * ease((t - out[0]) / (out[1] - out[0]))
        c.root = root
        self.arms(c, p)
        self.legs(c, p)
        if end:
            to = end[2].frame(0, n)
            to.P[:, 1] -= root[-1]
            w = ease((t - end[0]) / (end[1] - end[0]))
            c.blend(to, w)
            self.stand(c, to, feet)
        c.P[:, 1] += root
        return c

    def holds(self, palm):
        """The frames in which a palm lies on the rim."""
        return np.abs(np.hypot(np.hypot(palm[:, 0], palm[:, 1]) - self.rim, palm[:, 2])) < 1e-3

    def pressure(self, s, p, on):
        """Open the hand as it approaches a support. Stay flat while loaded."""
        held = on.astype(float)
        return np.maximum(held, smooth(widen(held, 1, False), .84, False)) if len(held) > 5 else held

    def arms(self, c, p):
        r, n = self.r, c.n
        want = {}
        for i, (s, k) in enumerate((('l', 1), ('r', -1))):
            m = np.array([k, -1, 1])
            q = Q.mul(Q.frame(p[f'd{s}'] * m, p[f'n{s}'] * m), self.grip[s])
            want[s] = (p[f'a{s}'] * m - Q.rot(q, self.palm[s]), q)
            up = np.clip((want[s][0] - c.heads()[:, r.idx[f'upperarm_{s}']]) / r.arm, -1.2, 1.2)
            c.turn(f'clavicle_{s}', Y, -k * np.clip(up[:, 2] + .15, 0, 1.2) * 20, True)
            c.turn(f'clavicle_{s}', Z, -k * np.clip(-up[:, 1], -.3, 1.1) * 14, True)
        on = {s: self.holds(p[f'a{s}']) for s in 'lr'}
        for i in range(40):          # the body comes to a hand on the rim that it cannot reach
            H, push = c.heads(), np.zeros((n, 3))
            for s in 'lr':
                d = want[s][0] - H[:, r.idx[f'upperarm_{s}']]
                far = np.linalg.norm(d, axis=1)
                push += (d / far[:, None]) * np.where(on[s], np.maximum(far - .97 * r.arm, 0), 0)[:, None] * .7
            if np.abs(push).max() < 1e-3:
                break
            size = np.linalg.norm(push, axis=1)
            near = np.abs(np.arange(n)[:, None] - np.arange(n)) + 1e3 * (size < 1e-4)      # the frames beside it go along
            way = push[near.argmin(1)]
            c.P += Q.unit(way) * smooth(widen(size, 3, False), 1.5, False)[:, None]
        for s, k in (('l', 1), ('r', -1)):
            a, b, e = r.h(f'upperarm_{s}'), r.h(f'lowerarm_{s}'), r.h(f'hand_{s}')
            c.limb(f'upperarm_{s}', f'lowerarm_{s}', f'hand_{s}', want[s][0], p[f'e{s}'] * (k, -1, 1), np.cross(b - a, e - b))
            c.set(f'hand_{s}', want[s][1])
            curl = p[f'c{s}']
            # Fists stay shut through impact. An open palm bears weight.
            flat = self.pressure(s, p, on[s]) * (1. - ease((curl - .8) / .17))
            c.grasp(s, curl, .5, .3, 11, flat)

    def legs(self, c, p):
        r = self.r
        for s, k in (('l', 1), ('r', -1)):
            m = np.array([k, -1, 1])
            w = p[f'w{s}'][:, None]
            hip = c.heads()[:, r.idx['pelvis']]
            at = (hip + p[f'f{s}'] * m * self.k) * (1 - w) + p[f'f{s}'] * m * (1, 1, self.k) * w
            c.limb(f'thigh_{s}', f'calf_{s}', f'foot_{s}', at, p[f'k{s}'] * m, X)
            c.set(f'foot_{s}', Q.axis(X, p[f't{s}']))

    def stand(self, c, to, feet):
        """Each foot comes to its place in the last pose and stands there from its time on."""
        r = self.r
        H = to.heads()
        for s, k, on in (('l', 1, feet[0]), ('r', -1, feet[1])):
            if on >= 1:
                continue
            i, w = r.idx[f'foot_{s}'], ease((c.t - on + .16) / .16)
            knee = Q.unit(H[:, r.idx[f'calf_{s}']] - (H[:, r.idx[f'thigh_{s}']] + H[:, i]) / 2)
            now, foot, ball = c.heads()[:, i], c.g(f'foot_{s}').copy(), c.g(f'ball_{s}').copy()
            own = c.heads()
            own = Q.unit(own[:, r.idx[f'calf_{s}']] - (own[:, r.idx[f'thigh_{s}']] + now) / 2)
            c.limb(f'thigh_{s}', f'calf_{s}', f'foot_{s}', now * (1 - w[:, None]) + H[:, i] * w[:, None], own * (1 - w[:, None]) + knee * w[:, None], X)
            c.set(f'foot_{s}', Q.slerp(foot, to.g(f'foot_{s}'), w))
            c.set(f'ball_{s}', Q.slerp(ball, to.g(f'ball_{s}'), w))

    # ---- the pieces
    def reach_a(self):
        """The right hand breaks through, opens and feels for the edge, the left one follows."""
        return self.clip(1.2, [
            (0, DOWN),
            (.16, dict(pel=(0, -.03, -1.00), ar=(.12, .20, .16), cr=.8)),
            (.32, dict(pel=(0, -.03, -.96), ar=(.16, .24, .24), cr=.05, dr=(.1, .35, 1), nr=(0, 1, -.3))),
            (.50, dict(ar=(.38, .30, .12), dr=(.6, .7, .3), nr=(.2, .3, -1), cr=.15)),
            (.62, dict(ar=(.22, .50, .11), dr=(.0, 1, .15), nr=(0, .2, -1), cr=.1)),
            (.76, dict(HANGS, pel=(0, -.03, -.92), al=(.16, .14, .02), cl=.7, dl=(.1, .25, 1), nl=(0, 1, -.2), cr=.45)),
            (.92, dict(pel=(0, -.02, -.86), al=(.30, .34, .16), dl=(.25, .9, .5), nl=(0, .5, -1), cl=.1)),
            (1.06, dict(HANGS, cl=.2, cr=.5)),
            (1.2, HANGS)], (4, 5, 6), 3)

    def reach_b(self):
        """Both hands at once."""
        return self.clip(1.0, [
            (0, DOWN),
            (.14, dict(pel=(0, -.03, -1.02), ar=(.14, .18, .14), al=(.16, .16, .10), **both('c', .75))),
            (.32, dict(pel=(0, -.03, -.93), ar=(.24, .26, .26), al=(.22, .28, .22), **both('c', .02), **both('d', (.2, .4, 1)), **both('n', (0, 1, -.4)))),
            (.52, dict(HANGS, pel=(0, -.02, -.90), al=(.36, .40, .12), ar=(.33, .45, .09), **both('c', .1))),
            (.66, dict(HANGS, cl=.1, cr=.45)),
            (.80, dict(cl=.5)),
            (1.0, HANGS)], (4, 7, 6), 5)

    def break_a(self):
        """The right elbow comes up on the rim, the head follows from the side."""
        return self.clip(1.4, [
            (0, HANGS),
            (.30, dict(pel=(-.05, -.02, -.74), rot=(6, 8, -14), spine=(10, 10, -16), head=(10, 0, -22), er=(1, .1, .8), cr=.55)),
            (.62, dict(pel=(-.07, .0, -.50), rot=(10, 12, -14), spine=(16, 14, -20), head=(-8, 22, -26), er=(1, -.3, .5))),
            (.84, dict(pel=(-.03, .0, -.44), spine=(26, -6, -4), head=(18, -14, 6), cl=.55)),
            (1.12, dict(pel=(.03, .02, -.20), rot=(14, -4, 6), spine=(16, -10, 8), head=(-22, -8, 6), **both('e', (.9, -.6, .2)))),
            (1.4, CHEST)], (5, 6, 7), 9)

    def break_b(self):
        """The face first."""
        return self.clip(1.2, [
            (0, HANGS),
            (.22, dict(pel=(0, -.03, -.84), head=(4, 0, 0))),
            (.50, dict(pel=(0, -.02, -.52), rot=(4, 0, 0), spine=(2, 0, 0), head=(-52, 6, 8), **both('c', .55))),
            (.74, dict(pel=(0, .0, -.42), spine=(22, 8, 4), head=(8, -16, -8))),
            (.98, dict(pel=(0, .02, -.16), rot=(12, 0, 0), spine=(12, -4, 0), head=(-30, 4, 4), **both('e', (.9, -.6, .2)))),
            (1.2, CHEST)], (4, 7, 9), 13)

    def haul_a(self, T=1.6):
        """One knee on the rim, then it stands."""
        k = T / 1.6
        return self.clip(T, [(t * k, p) for t, p in (
            (0, CHEST),
            (.30, dict(pel=(-.02, .10, .06), rot=(28, 4, -4), spine=(28, 4, 0), head=(-10, 0, 6), fr=(.18, .06, -.50), tr=50, kr=(.5, 1, .1))),
            (.55, dict(pel=(-.04, .19, .24), rot=(40, 8, -8), spine=(26, 6, 4), head=(-6, 8, 0), fr=(.20, .10, .04), wr=1, tr=78, kr=(.45, 1, -.25), fl=(.12, -.16, -.72), tl=55)),
            (.80, dict(pel=(-.05, .27, .33), rot=(48, 6, -4), spine=(24, 0, 4), head=(-10, -8, 0), fr=(.20, .19, .05), tr=84)),
            (.98, dict(pel=(-.05, .42, .47), rot=(40, -4, 2), spine=(26, -10, 0), al=(.36, .80, .03), ar=(.38, .62, .16), fl=(.22, .60, .36), wl=1, tl=30, kl=(.35, 1, .5))),
            (1.16, dict(pel=(-.02, .62, .58), rot=(34, -4, 0), spine=(28, -8, 0), al=(.34, .92, .10), ar=(.40, .70, .22), fl=(.19, 1.10, .10), tl=0, fr=(.20, .24, .10))),
            (1.36, dict(pel=(0, .84, .74), rot=(22, 0, 0), spine=(24, 4, 0), al=(.34, 1.1, .4), ar=(.38, 1.0, .45), fr=(.19, .62, .28), tr=50)),
            (1.6, dict(pel=(0, 1.0, .88), fr=(.2, .85, .10), tr=5)))], (4, 5, 6), 17, (.50, .98, OUT), (.74, 1, self.base), (.76, .97))

    def haul_b(self):
        """On the belly over the rim, then it gets up."""
        return self.clip(1.8, self.belly() + [
            (1.12, dict(pel=(.03, .62, .36), rot=(66, 0, 0), spine=(4, -8, 0), head=(-8, -10, 0), al=(.32, 1.10, .02), ar=(.34, 1.06, .02), fl=(.22, .16, .06), wl=1, tl=95, kl=(.4, .9, -.5), fr=(.22, .10, .08), wr=1, tr=95, kr=(.4, .9, -.5))),
            (1.34, dict(pel=(.02, .72, .50), rot=(52, 4, 0), spine=(18, 0, 0), ar=(.34, 1.08, .06), fr=(.20, .34, .10), tr=88, fl=(.22, .92, .24), tl=20, kl=(.3, 1, .4))),
            (1.56, dict(pel=(0, .88, .70), rot=(32, 0, 0), spine=(24, 0, 0), head=(0, 0, 0), al=(.34, 1.15, .36), ar=(.34, 1.1, .3), fl=(.18, 1.1, .1), tl=0, fr=(.2, .66, .24), tr=45)),
            (1.8, dict(pel=(0, 1.0, .88), fr=(.2, .85, .1), tr=5))], (4, 6, 7), 23, (.42, .98, OUT), (.80, 1, self.base), (.82, .98))

    def belly(self):
        flat = both('k', (.2, .5, -1))
        return [(0, CHEST),
                (.36, dict(pel=(0, .14, .04), rot=(44, 6, 4), spine=(12, 6, 0), head=(-16, 6, 0), fl=(.12, -.16, -.76), fr=(.12, -.10, -.78), **both('t', 60))),
                (.66, dict(pel=(.02, .34, .13), rot=(68, -6, -4), spine=(-4, -8, 0), head=(-20, -8, 0), fl=(.13, -.38, -.60), fr=(.14, -.34, -.58), **both('t', 95), **flat)),
                (.90, dict(pel=(.02, .43, .16), rot=(74, 5, 0), spine=(-10, 6, 0), head=(-18, 8, 0), fl=(.13, -.70, -.30), fr=(.14, -.66, -.33)))]

    def crawl_out(self):
        """On the belly over the rim, and on it stays."""
        return self.clip(1.6, self.belly() + [
            (1.14, dict(pel=(-.02, .78, .15), rot=(80, -8, 0), spine=(-14, -8, 0), al=(.30, 1.25, .02), ar=(.36, 1.02, .04), fl=(.13, -.82, -.1), fr=(.14, -.80, -.1))),
            (1.36, dict(pel=(.02, 1.12, .14), rot=(84, 8, 0), spine=(-20, 8, 0), al=(.30, 1.25, .01), ar=(.32, 1.60, .02), fl=(.13, -.85, .0), fr=(.14, -.85, .0))),
            (1.6, dict(pel=(0, CRAWL_OUT, .13)))], (4, 6, 7), 29, (.40, .98, CRAWL_OUT), (.80, 1, self.lies))

    def shake(self):
        """The shoulders throw the soil off. The feet stand."""
        c = self.base.frame(0, round(1.4 * FPS) + 1)
        c.t = np.linspace(0, 1, c.n)
        k = keys(c.n, {0: 0, .18: 1, .62: .8, 1: 0})
        w = np.sin(2 * np.pi * 4.3 * 1.4 * c.t) * k
        c.P[:, 2] -= .05 * self.k * k
        c.turn('pelvis', X, 8 * k)
        c.spine(18 * k, 24 * w, 7 * w).neck(10 * k, -16 * w, 15 * np.sin(2 * np.pi * 4.3 * 1.4 * c.t + 1) * k)
        for s, d in (('l', 1), ('r', -1)):
            c.turn(f'upperarm_{s}', Y, -d * (14 * k + 12 * np.abs(w)))
            c.turn(f'lowerarm_{s}', X, -14 * np.sin(2 * np.pi * 4.3 * 1.4 * c.t - .8) * k)
        self.stand(c, self.base.frame(0, c.n), (-1, -1))
        c.root = np.zeros(c.n)
        return c

    def hang_dead(self):
        """Dies in the hole: the chest falls on the rim, the arms stay there."""
        return self.clip(1.0, [
            (0, CHEST),
            (.16, dict(pel=(0, -.02, -.10), spine=(0, 8, 8), head=(-40, 10, 8))),
            (.42, dict(pel=(.02, .06, -.17), rot=(40, 0, 5), spine=(38, 6, 8), head=(70, 14, 12), **both('e', (1, .1, .25)), **both('c', .6))),
            (.60, dict(pel=(.02, .06, -.20), head=(60, 14, 14))),
            (1.0, dict(pel=(.02, .06, -.23), rot=(43, 0, 6), spine=(41, 6, 8), head=(74, 18, 16), **both('c', .4)))], (0, 0, 0), 31)

    def burst(self):
        """Jumps out of the ground."""
        return self.clip(1.3, [
            (0, DOWN),
            (.12, dict(pel=(0, -.03, -1.12), al=(.12, .16, .02), ar=(.12, .18, .08), fl=(.12, .1, -.55), fr=(.12, .16, -.52))),
            (.34, dict(pel=(0, .05, -.02), rot=(6, 0, 0), spine=(-8, 6, 0), head=(-24, 0, 0), al=(.30, .30, 1.0), ar=(.26, .36, 1.12), **both('d', (.2, .5, 1)), **both('n', (0, .7, -.7)), **both('c', .1), fl=(.10, -.10, -.84), fr=(.11, .0, -.82), **both('t', 65))),
            (.56, dict(pel=(0, .42, .98), rot=(24, 0, 0), spine=(20, -6, 0), head=(-10, 0, 0), al=(.34, .95, 1.42), ar=(.30, 1.02, 1.30), fl=(.13, .30, -.56), fr=(.13, -.34, -.66), tl=20, tr=70)),
            (.80, dict(pel=(0, .84, .72), rot=(30, 4, 0), spine=(32, 0, 0), head=(-4, 0, 0), al=(.40, 1.30, .62), ar=(.40, 1.22, .50), **both('d', (.3, .8, .1)), **both('n', (0, .1, -1)), fl=(.19, 1.12, .10), wl=1, tl=0, fr=(.2, .90, .10), wr=1, tr=6)),
            (.92, dict(pel=(0, .90, .58), rot=(34, 0, 0), spine=(36, 0, 0), head=(2, 0, 0), al=(.42, 1.24, .34), ar=(.42, 1.16, .26))),
            (1.3, dict(pel=(0, 1.0, .88)))], (3, 4, 6), 37, (.26, .68, OUT), (.72, 1, self.base), (.62, .62))

    def fat_break(self):
        return self.clip(1.6, [
            (0, HANGS),
            (.34, dict(pel=(-.03, -.02, -.70), rot=(5, 0, -8), spine=(10, 4, -12), head=(8, 0, -10), al=rim(44), ar=rim(44))),
            (.70, dict(pel=(.03, 0, -.52), rot=(5, 0, 8), spine=(4, -6, 10), head=(-28, 0, 8), al=rim(52), ar=rim(52))),
            (1.0, dict(pel=(0, 0, -.38), spine=(0, 0, 0), head=(-34, 0, 0), **both('e', (1, -.5, .3)))),
            (1.25, dict(pel=(0, 0, -.44), spine=(14, 0, 0), head=(14, 0, 0))),
            (1.6, STUCK)], (3, 4, 5), 41)

    def fat_stuck(self):
        """The belly does not go through: it rocks and pushes."""
        return self.clip(1.5, [
            (0, STUCK),
            (.28, dict(pel=(.05, 0, -.36), rot=(4, 6, 13), spine=(2, 8, 12), head=(-26, 0, 10))),
            (.52, dict(pel=(.02, 0, -.42), rot=(6, 0, 4), spine=(12, 0, 4), head=(10, 0, 4))),
            (.82, dict(pel=(-.05, 0, -.35), rot=(4, -6, -13), spine=(0, -8, -12), head=(-28, 0, -10))),
            (1.10, dict(pel=(-.01, 0, -.42), rot=(6, 0, -3), spine=(14, 0, -3), head=(14, 0, -4))),
            (1.5, STUCK)], (2, 3, 4), 43)

    def fat_haul(self):
        """One push, the belly is free; over the rim on one knee."""
        return self.clip(2.2, [
            (0, STUCK),
            (.26, dict(pel=(0, -.02, -.46), rot=(8, 0, 0), spine=(18, 0, 0), head=(16, 0, 0))),
            (.50, dict(pel=(0, .06, -.02), rot=(16, 0, 0), spine=(8, 0, 0), head=(-34, 0, 0))),
            (.80, dict(pel=(-.02, .14, .14), rot=(32, 6, -5), spine=(16, 4, 0), head=(-6, 0, 0), fr=(.26, .08, -.38), tr=60, kr=(.6, 1, .1))),
            (1.10, dict(pel=(-.05, .27, .33), rot=(42, 6, -6), spine=(16, 4, 0), fr=(.26, .19, .05), wr=1, tr=82, kr=(.5, 1, -.25), fl=(.14, -.14, -.72))),
            (1.36, dict(pel=(-.04, .46, .48), rot=(34, -4, 0), spine=(18, -6, 0), al=(.44, .80, .12), ar=(.46, .64, .24), fl=(.32, .62, .34), wl=1, tl=30, kl=(.5, 1, .5))),
            (1.60, dict(pel=(-.02, .66, .60), rot=(28, 0, 0), spine=(18, 0, 0), al=(.48, .95, .40), ar=(.48, .85, .40), fl=(.28, 1.10, .1), tl=0, fr=(.28, .26, .1))),
            (1.88, dict(pel=(0, .86, .74), rot=(14, 0, 0), spine=(10, 0, 0), fr=(.29, .64, .26), tr=45)),
            (2.2, dict(pel=(0, 1.0, .88), fr=(.29, .85, .1), tr=5))], (3, 4, 5), 47, (.46, .98, OUT), (.72, 1, self.base), (.75, .97))

    def big_reach(self):
        """Two great hands, a metre from each other."""
        return self.clip(1.4, [
            (0, BIG_DOWN),
            (.24, dict(pel=(0, -.18, -1.42), al=(.26, .34, .16), ar=(.28, .36, .30), **both('c', .8))),
            (.50, dict(pel=(0, -.16, -1.30), al=(.40, .50, .30), ar=(.44, .56, .40), **both('c', .05), **both('d', (.3, .7, .8)), **both('n', (0, .8, -.6)))),
            (.74, dict(BIG_HANGS, pel=(0, -.14, -1.10), al=(.66, .72, .22), cr=.1, cl=.05)),
            (.92, dict(BIG_HANGS, pel=(0, -.12, -1.02), cr=.5)),
            (1.4, BIG_HANGS)], (3, 3, 4), 53)

    def big_lift(self):
        """The bent back comes first and lifts the ground."""
        return self.clip(2.0, [
            (0, BIG_HANGS),
            (.40, dict(pel=(0, -.14, -.98), rot=(26, 0, 0), spine=(44, 0, 0), head=(44, 0, 0))),
            (.85, dict(pel=(0, -.12, -.40), rot=(34, 3, 3), spine=(48, 3, 3), head=(46, 0, 0), **both('c', .55))),
            (1.10, dict(pel=(0, -.12, -.46), rot=(34, -2, -2))),
            (1.55, dict(pel=(0, -.06, -.16), rot=(30, -2, -2), spine=(40, 0, 0), head=(20, 0, 0), **both('e', (.9, -.6, .2)))),
            (2.0, BIG_CHEST)], (2, 3, 3), 59)

    def big_haul(self):
        """One great step over the rim."""
        h = self.r.leg / 1.213
        return self.clip(2.0, [
            (0, BIG_CHEST),
            (.40, dict(pel=(0, .16, .26), rot=(40, 4, 0), spine=(28, 4, 0), fr=(.24, .30, -.60), tr=20, kr=(.4, 1, .2))),
            (.80, dict(pel=(-.05, .42, .50), rot=(46, 6, 0), spine=(26, 0, 0), fr=(.34, .86, .30), wr=1, tr=10, kr=(.4, 1, .6), fl=(.18, -.26, -.98), tl=60)),
            (1.0, dict(pel=(-.06, .60, .58), rot=(44, 4, 0), spine=(26, 0, 0), fr=(.34, 1.28, .14), tr=0)),
            (1.30, dict(pel=(-.04, 1.02, .84), rot=(32, 0, 0), spine=(24, -6, 0), al=(.6, 1.6, .5), ar=(.62, 1.5, .6), **both('d', (.2, .8, -.5)), **both('n', (0, -.2, -1)), fl=(.30, .60, .34), wl=1, tl=50, kl=(.3, 1, .3))),
            (1.60, dict(pel=(0, 1.48, 1.0), rot=(18, 0, 0), spine=(20, 0, 0), fl=(.32, 1.62, .36), tl=15)),
            (2.0, dict(pel=(0, 1.8, 1.2 * h), fl=(.34, 1.92, .13), tl=0))], (2, 3, 4), 61, (.42, .98, BIG_OUT), (.74, 1, self.base), (.90, .98))

    def siren_rise(self):
        """She rises upright without her hands, as if somebody lifts her; her toes hang."""
        c = self.base.frame(0, round(2.4 * FPS) + 1)
        n = c.n
        c.t = t = np.linspace(0, 1, n)
        up = keys(n, {0: -2.12, .10: -1.98, .55: -.42, .72: .14, .88: .10, 1: 0})
        c.root = BIG_OUT * ease((t - .46) / .46)
        still = keys(n, {0: 1, .80: 1, 1: 0})
        c.turn('pelvis', X, -8 * still)
        c.spine(-16 * still, 0, 0).neck(26 * still, 0, 10 * still + 3 * jitter(n, 67, 2, 5) * still)
        for s, k in (('l', 1), ('r', -1)):
            c.hand_to(s, np.stack([.06 + .10 * (1 - still), .12 + 0 * t, -.97 + 0 * t], 1), (.5, -.9, -.2))
            c.grasp(s, .12, .1, .1, 71)
            c.turn(f'thigh_{s}', X, (4 if s == 'l' else -6) * still).turn(f'foot_{s}', X, 58 * still, True)
        c.blend(self.base.frame(0, n), ease((t - .84) / .16))
        c.P[:, 2] += up
        return c

    def make(self):
        fn = dict(ReachA=self.reach_a, ReachB=self.reach_b, BreakA=self.break_a, BreakB=self.break_b, HaulA=self.haul_a, HaulB=self.haul_b,
                  Shake=self.shake, HangDead=self.hang_dead, CrawlOut=self.crawl_out, Burst=self.burst, FatBreak=self.fat_break,
                  FatStuck=self.fat_stuck, FatHaul=self.fat_haul, BigReach=self.big_reach, BigLift=self.big_lift, BigHaul=self.big_haul,
                  SirenRise=self.siren_rise)
        return {k: fn[k]() for k in PIECES[self.name]}


def make(d):
    """The group of blender/build_clips.py."""
    return Climber(d.r, d.name, d.skin, d.clip('Idle1'), d.clip('CrawlIdle')).make()
