"""The clips of the dead at a wall of sandbags (Kalkune #130): the climb over it, the leap over it, the blows that tear it down.
All places are in the space of the START: the root stands at 0, `f` = metres ahead of it (-Y), z = 0 the ground. A whole wall is TOP m high and
THICK m deep, its middle is AT[clip] m ahead. A clip itself stands on its root, as in climb.py: `root` = how far the game moves the body."""
import numpy as np

from . import quat as Q
from .climb import Climber, both, pose
from .motion import FPS, ease, smooth, widen

TOP, THICK = 1.10, .32
AT = dict(WallClimb=.62, WallVault=1.0, WallTear=.62)
OVER = dict(WallClimb=1.35, WallVault=2.1)         # m that the root goes
HIT = .50                                          # s: both fists meet the sacks
CLIPS = dict(avg=('WallClimb', 'WallTear'), fem=('WallClimb', 'WallVault', 'WallTear'), thin=('WallVault', 'WallTear'), fat=('WallTear',))
INFO = dict(WallTear=dict(hit=HIT))
SLOW = {'WallClimb'}

ON = dict(d=Q.unit(np.array([.2, 1, .1])), n=np.array([0, .15, -1.0]))         # a palm that lies on the top row
FREE = dict(d=(.1, .7, .7), n=(0, .6, -.8))
FALLS = dict(d=(.15, .8, -.6), n=(0, -.5, -.9))


def hand(s, at, kind, c, e=(.9, -.4, -.4)):
    return {f'a{s}': at, f'd{s}': kind['d'], f'n{s}': kind['n'], f'c{s}': c, f'e{s}': e}


def foot(s, at, t, k=(.1, 1, .1)):
    """An ankle at a place of the ground, `t` = the heel up in degrees: on the ground the toes stay there."""
    if at[2] < .13:
        at = (at[0], at[1], at[2] + .15 * np.sin(np.radians(t)))
    return {f'f{s}': at, f'w{s}': 1.0, f't{s}': t, f'k{s}': k}


class Waller(Climber):
    def holds(self, palm):
        return np.abs(palm[:, 2] - TOP) < 1e-3

    # ---- the body stays out of the sacks
    def track(self, T, steps):
        """The poses are written for a wall at 0.55 m (the leap: 0.95 m): `wide` brings them to AT."""
        p = super().track(T, steps)
        for k in ('pel', 'al', 'ar', 'fl', 'fr'):
            p[k] = p[k] * (1, self.wide, 1)
        p['pel'] = p['pel'] + self.push
        return p

    def clear(self, make, name):
        """Makes a clip some times: what is still in the wall pushes the hips up, or back while the body stands before it."""
        r = self.r
        owner = self.skin.j[np.arange(len(self.skin.j)), self.skin.w.argmax(1)]
        soft = np.isin(owner, [r.idx[b] for b in ('pelvis', 'spine_01', 'spine_02', 'spine_03', 'thigh_l', 'thigh_r', 'neck_01', 'head', 'clavicle_l', 'clavicle_r')])
        self.wide, self.push = AT[name] / {'WallVault': .95}.get(name, .55), np.zeros(3)
        for i in range(6):
            c = make()
            pts = self.skin.points(c)[:, soft]
            f, z = -(pts[..., 1] - c.root[:, None]) - AT[name], pts[..., 2]
            up, back = TOP - z, f + THICK / 2
            into = (up > .03) & (back > .03) & (f < THICK / 2 - .03)
            n = c.n
            if self.push.ndim == 1:
                self.push = np.zeros((n, 3))
            by_top = into & (up < back)
            rise = np.where(by_top, up - .02, 0).max(1)
            away = np.where(into & ~by_top, np.minimum(back, THICK) - .02, 0).max(1)
            if max(rise.max(), away.max()) < .02:
                break
            self.push = self.push + np.stack([np.zeros(n), -smooth(widen(away, 2, False), 1.5, False), smooth(widen(rise, 2, False), 1.5, False)], 1) * .7
            self.push[:, 2] = np.minimum(self.push[:, 2], .14)
        return c

    def out_of(self, c, s):
        """It comes out of the pose in which it stands."""
        c.P[:, 1] -= c.root
        root = c.root
        c.blend(self.base.frame(0, c.n), 1 - ease(c.t * (c.n - 1) / FPS / s))
        c.P[:, 1] += root
        return c

    def over(self):
        """Slow: the palms fall on the top row, the chest comes over it, one knee, then the head goes down first on the other side."""
        up = (1, -.15, .55)
        # Stagger the ankle targets over the crest and land one foot
        # first. The hand stays on the top row through the weight transfer.
        c = self.clip(2.4, [
            (0, pose(pel=(0, 0, .86), rot=(5, 0, 0), spine=(12, 0, 0), **hand('l', (.24, .24, .95), FREE, .3), **hand('r', (.24, .26, 1.0), FREE, .3), **foot('l', (.11, .10, .10), 0), **foot('r', (.11, -.10, .10), 0))),
            (.22, dict(pel=(-.02, .05, .85), rot=(8, 4, -3), spine=(8, 8, -4), head=(-14, 0, 8), **hand('r', (.22, .36, 1.40), FREE, .05), **hand('l', (.26, .28, 1.12), FREE, .2))),
            (.40, dict(pel=(-.01, .10, .81), rot=(12, -4, 0), spine=(20, -6, 0), head=(-4, 0, 4), **hand('r', (.24, .52, TOP), ON, .35), **hand('l', (.27, .40, 1.34), FREE, .05))),
            (.56, dict(pel=(0, .10, .77), rot=(12, 0, 0), spine=(26, 0, 0), head=(16, 0, 0), **hand('l', (.25, .53, TOP), ON, .35), cr=.55, **foot('l', (.13, .10, .10), 18, (.7, .7, 0)), **foot('r', (.13, -.10, .10), 26, (.7, .7, 0)))),
            (.84, dict(pel=(-.02, .20, 1.07), rot=(24, 5, -5), spine=(20, 5, -4), head=(-20, 0, 6), cl=.6, el=up, er=up, **foot('l', (.16, .16, .40), 52, (.9, .5, 0)), **foot('r', (.14, -.06, .26), 78, (.8, .6, 0)))),
            (1.08, dict(pel=(-.04, .35, 1.22), rot=(50, 7, -8), spine=(20, 6, -6), head=(-26, 10, 0), **foot('l', (.17, .16, .62), 62, (.9, .5, 0)), **foot('r', (.24, .08, .80), 70, (1, .6, .2)))),
            (1.32, dict(pel=(-.04, .47, 1.30), rot=(62, 8, -10), spine=(14, 0, -4), head=(-22, -10, 0), **hand('l', (.26, .66, TOP), ON, .5, up), **hand('r', (.30, .64, TOP), ON, .5, up), **foot('r', (.26, .32, 1.27), 92, (.8, .9, 0)), **foot('l', (.15, .04, .86), 78, (.6, .8, 0)))),
            (1.54, dict(pel=(-.02, .68, 1.27), rot=(74, 2, -4), spine=(12, -6, 0), head=(-8, 6, 0), **hand('l', (.26, 1.06, .74), FALLS, .15), **hand('r', (.31, .69, TOP), ON, .6, up), **foot('r', (.25, .56, 1.425), 82, (.7, .9, 0)), **foot('l', (.17, .22, 1.34), 92, (.5, 1, 0)))),
            (1.70, dict(pel=(.01, .95, 1.04), rot=(76, -4, 4), spine=(22, -4, 0), head=(-4, 0, 0), **hand('l', (.28, 1.36, .20), FALLS, .1), **hand('r', (.31, 1.28, .34), FALLS, .1), **foot('r', (.24, .80, 1.35), 62, (.7, 1, .2)), **foot('l', (.19, .63, 1.40), 74, (.4, 1, 0)))),
            (1.92, dict(pel=(.02, 1.09, .66), rot=(50, 0, 3), spine=(32, 0, 0), head=(6, 0, 0), al=(.30, 1.44, .04), ar=(.32, 1.38, .06), **foot('r', (.16, 1.16, .16), 6), **foot('l', (.19, .99, .68), 49, (.3, 1, .2)))),
            (2.12, dict(pel=(0, 1.13, .64), rot=(34, 0, 0), spine=(30, 4, 0), head=(-6, 0, 0), **hand('l', (.30, 1.50, .34), FALLS, .3), **hand('r', (.32, 1.42, .30), FALLS, .3), **foot('l', (.13, 1.28, .11), 0))),
            (2.4, dict(pel=(0, 1.2, .88), **foot('l', (.11, 1.30, .10), 0), **foot('r', (.11, 1.10, .10), 0)))],
            (3, 4, 5), 71, (.12, .92, OVER['WallClimb']), (.86, 1, self.base), (.90, .97))
        return self.out_of(c, .18)

    def leap(self):
        """Quick: one palm on the top row, the legs go through under the chest."""
        # Lead with the knee early enough to clear the boot, but leave
        # space below the hip so that the pole does not flip at take-off.
        c = self.clip(1.0, [
            (0, pose(pel=(0, 0, .84), rot=(14, 0, 0), spine=(18, 0, 0), head=(-16, 0, 0), **hand('l', (.26, .34, 1.0), FREE, .3), **hand('r', (.24, .40, 1.05), FREE, .3), **foot('l', (.10, .16, .10), 0), **foot('r', (.10, -.34, .30), 60))),
            (.18, dict(pel=(0, .36, .72), rot=(20, 0, 0), spine=(22, 6, 0), head=(-20, 0, 0), **hand('r', (.20, .66, 1.36), FREE, .1), **hand('l', (.34, .62, 1.24), FREE, .1), **foot('r', (.11, .48, .10), 0), **foot('l', (.10, .16, .12), 40))),
            (.30, dict(pel=(-.02, .62, .98), rot=(26, 0, -6), spine=(16, 0, -4), **hand('r', (.20, .92, TOP), ON, .3, (1, -.4, .3)), **foot('r', (.11, .46, .24), 72, (.5, 1, .4)), **foot('l', (.16, .44, .883), 32, (.5, 1, .5)))),
            (.46, dict(pel=(-.08, .98, 1.53), rot=(30, 0, -16), spine=(12, 0, -8), head=(-14, 0, 8), **hand('l', (.52, 1.18, 1.72), FREE, .1), **foot('l', (.20, 1.02, 1.42), 16, (.5, 1, .6)), **foot('r', (.18, .69, 1.39), 38, (.96, 1, .12)))),
            (.62, dict(pel=(-.02, 1.36, 1.24), rot=(20, 0, -4), spine=(20, 0, 0), head=(-6, 0, 0), **hand('r', (.36, 1.28, 1.24), FREE, .2), **hand('l', (.46, 1.66, 1.30), FREE, .1), **foot('l', (.13, 1.66, .52), 0), **foot('r', (.14, 1.135, 1.24), 28, (.89, 1, .08)))),
            (.74, dict(pel=(0, 1.60, .70), rot=(28, 0, 0), spine=(30, 0, 0), head=(-12, 0, 0), **hand('r', (.30, 1.98, .70), FALLS, .2), **hand('l', (.36, 2.02, .78), FALLS, .2), **foot('l', (.12, 1.76, .10), 0), **foot('r', (.13, 1.5, .61), 48, (.64, 1, .19)))),
            (.86, dict(pel=(0, 1.78, .72), rot=(24, 0, 0), spine=(24, 0, 0), **foot('r', (.11, 1.96, .16), 0))),
            (1.0, dict(pel=(0, 2.0, .86), **foot('l', (.11, 2.0, .10), 10), **foot('r', (.11, 1.9, .10), 0)))],
            (2, 3, 4), 73, (.02, .96, OVER['WallVault']), (.88, 1, self.base), (.74, .97))
        return self.out_of(c, .10)

    def tear(self):
        """Both arms fall on the top row, the fingers go into the cloth, the whole weight pulls it back. A loop: a blow each time."""
        near = .49
        wide = .30 if self.name == 'fat' else .22
        grab = pose(pel=(0, .02, .82), rot=(9, 0, 0), spine=(18, 0, 0), head=(-4, 0, 0), **hand('l', (wide, near, TOP), ON, .55), **hand('r', (wide, near + .02, TOP), ON, .55),
                    **foot('l', (.13, .16, .10), 0), **foot('r', (.15, -.22, .12), 16))
        steps = [
            (0, grab),
            (.20, dict(pel=(-.02, -.06, .83), rot=(2, 5, 3), spine=(-2, 8, 4), head=(8, 8, 6), **hand('l', (wide + .06, near - .22, 1.42), FREE, .5, (1, -.5, -.1)), **hand('r', (wide + .05, near - .26, 1.52), FREE, .5, (1, -.5, 0)), tr=6)),
            (.36, dict(pel=(-.03, -.10, .84), rot=(-3, 7, 4), spine=(-10, 10, 5), head=(16, 10, 8), al=(wide + .04, near - .26, 1.66), ar=(wide + .03, near - .30, 1.74), cl=.7, cr=.7)),
            (HIT, dict(pel=(.02, .09, .76), rot=(18, -3, -2), spine=(24, -4, -3), head=(14, -6, 0), **hand('l', (wide, near + .03, TOP), ON, .85), **hand('r', (wide, near + .05, TOP), ON, .85), tr=30)),
            (.60, dict(pel=(.02, .11, .73), rot=(21, -3, -2), spine=(26, -5, -3), head=(26, -8, 4), tr=34)),
            (.86, dict(pel=(.01, -.08, .75), rot=(6, 0, 0), spine=(14, 6, 4), head=(-16, 10, 12), cl=1.0, cr=1.0, tr=8)),
            (1.04, dict(pel=(-.02, -.15, .71), rot=(2, 6, 3), spine=(14, 14, 6), head=(-8, -12, -10), **hand('l', (wide, near - .06, TOP - .05), ON, 1.0), **hand('r', (wide, near - .02, TOP), ON, 1.0), tr=0)),
            (1.20, dict(pel=(-.01, -.12, .76), rot=(4, -4, -3), spine=(8, -10, -5), head=(4, 14, 8), **hand('l', (wide + .04, near - .18, .98), FREE, .8), **hand('r', (wide, near - .05, TOP - .03), ON, 1.0))),
            (1.38, dict(pel=(0, -.03, .80), rot=(7, 0, 0), spine=(14, 0, 0), head=(-2, 0, 0), **hand('l', (wide + .02, near - .08, 1.20), FREE, .4), **hand('r', (wide + .02, near - .06, 1.22), FREE, .4), tr=12))]
        c = self.clip(1.6, steps + [(1.6, grab)], (2, 3, 4), 79)
        c.loop = True
        return c.close()

    def make(self):
        fn = dict(WallClimb=self.over, WallVault=self.leap, WallTear=self.tear)
        return {k: self.clear(fn[k], k) for k in CLIPS.get(self.name, ())}


def make(d):
    """The group of blender/build_clips.py."""
    return Waller(d.r, d.name, d.skin, d.clip('Idle1'), d.clip('CrawlIdle')).make()
