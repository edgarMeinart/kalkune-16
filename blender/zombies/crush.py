"""The clip of a zombie that a vehicle knocks down and that lives on (Kalkune #183). The bumper takes the hips back, the trunk stays
behind and folds, it sits down hard, then the back and the head strike the ground. It ends in LieBack, so LieBack and GetUpBack go
on from it. It stands on its place: the game moves and turns the body by the push."""
import numpy as np

from .motion import FPS, Clip, X, ease, keys, smooth

T = .8
SEAT = .40          # s: it sits on the ground
INFO = {'CarFold': {'hit': SEAT}}


def make(d):
    """{name: Clip} of the skeleton `d.name` (build_clips.py)."""
    r = d.r
    c = Clip(r, round(T * FPS) + 1)
    t = np.linspace(0, T, c.n)
    at = lambda p: keys(c.n, {s / T: v for s, v in p.items()})
    k, hip = r.leg / .8775, r.h('pelvis')[2]
    lie = d.clip('LieBack').frame(0, c.n)
    end = lie.P[0]
    c.P[:, 1] = at({0: 0, .10: .10 * k, .25: .16 * k, SEAT: end[1] * .6 + .1 * k, .60: end[1], T: end[1]})
    c.P[:, 2] = at({0: -.03 * k, .10: -.08 * k, .25: -.42 * hip, SEAT: end[2] + .03 * k, .60: end[2], T: end[2]})
    pelvis = at({0: 6, .10: 26, .22: 0, SEAT: -48, .56: -84, .66: -90, T: -90})
    c.turn('pelvis', X, pelvis)
    c.spine(at({0: 8, .10: 34, .24: 44, SEAT: 48, .50: 26, .60: 4, T: 4}), at({0: 0, .2: 10, .45: -6, T: 0}), at({0: 0, .2: -6, T: 0}))
    c.neck(at({0: 0, .10: 26, .24: 10, .38: 34, .50: 24, .60: -14, .68: 4, T: 0}), at({0: 0, .5: 6, T: 30}), at({0: 0, .3: 8, T: 0}))
    # the turn of the thigh and the shin against the ground: the feet stay behind the hips, then the legs fly up and drop
    for s, late, wide in (('l', 0, 9), ('r', .035, 6)):
        thigh = at({0: -4, .10 + late: -14, .25 + late: -62, SEAT + late: -112, .54 + late: -104, .70: -90, T: -90})
        shin = at({0: 6, .10 + late: 14, .25 + late: 8, SEAT + late: -52, .54 + late: -98, .68: -88, T: -90})
        foot = at({0: 0, .10: 22, .25: -10, SEAT: -50, T: -70})
        c.turn(f'thigh_{s}', X, thigh - pelvis).turn(f'calf_{s}', X, shin - thigh).turn(f'foot_{s}', X, foot - shin)
        c.turn(f'thigh_{s}', np.array([0, 1.0, 0]), (-1 if s == 'l' else 1) * at({0: 0, .25: wide, T: wide}))
    for s, late in (('l', 0), ('r', .03)):
        c.hand_to(s, at({0: (.25, .45, -.55), .10 + late: (.30, .82, -.30), .24 + late: (.62, .62, .28), SEAT + late: (.70, -.30, -.42),
                         .56: (.82, -.10, .05), T: (.75, .10, -.20)}), (.8, -.3, -.5))
        c.wrist(s, at({0: 10, .12: -30, .3: 25, .42: -40, T: 0})).fingers(s, at({0: .3, .15: .05, .45: .1, T: .35}), .3, .3, 5)
    c.blend(d.clip('Idle1').frame(0, c.n), 1 - ease(t / .09))
    c.blend(lie, ease((t - .50) / .24))
    # nothing under the ground, and from the seat on something always lies on it
    low = np.array(d.skin.lowest(c))
    w = ease((t - SEAT + .08) / .08)
    rest = d.skin.lowest(lie)[0] * ease((t - .50) / .24)          # LieBack of a fat body is a little under it
    c.P[:, 2] += rest - np.minimum(low, 0) * (1 - w) - low * w
    c.G[-1], c.P[-1] = lie.G[0], lie.P[0]
    return {'CarFold': c}
