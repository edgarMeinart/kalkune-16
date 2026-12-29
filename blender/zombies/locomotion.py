"""Weight, balance and following motion for the seven builds. Units are metres and degrees."""
from dataclasses import dataclass

import numpy as np

from . import quat as Q, walker
from .motion import X, Y, Z, keys, twitch, wave


@dataclass(frozen=True)
class Bearing:
    # Centre of gravity, then time of the second footfall and delay in frames.
    back: float
    sway: float
    drop: float
    second: float
    lag: int
    # The hands lead or trail independently. The elbow has room beside the ribs.
    lead: tuple
    spread: float
    cant: float
    recoil: float


CAST = {
    'avg': Bearing(17, .060, .078, .532, 2, (.26, -.05), .20, 10, 1),
    'thin': Bearing(25, .043, .091, .456, 1, (-.12, .48), .15, -13, 1.22),
    'fem': Bearing(12, .056, .064, .545, 2, (.44, .09), .16, 16, 1.07),
    'fat': Bearing(4, .094, .046, .562, 3, (.05, .27), .41, -6, .69),
    'brute': Bearing(22, .092, .112, .442, 3, (.42, -.14), .34, 7, .52),
    'siren': Bearing(29, .034, .062, .473, 2, (.12, .54), .24, -23, 1.13),
    'glutton': Bearing(-2, .109, .058, .571, 4, (.37, .04), .48, 12, .59),
}


def delay(x, frames):
    """Lag over a closed cycle. The last sample is a duplicate of the first."""
    y = np.roll(x[:-1], frames, axis=0)
    return np.concatenate([y, y[:1]])


def idle(m, restless=False):
    if m.name == 'avg' and not restless:
        return walker.idle(m)
    b = CAST[m.name]
    c = m.new(4 if restless else 3, True)
    n = c.n
    # A pause on the weak leg, a swallow, then a late turn towards a noise.
    q = b.second
    load = keys(n, {0: .43, .14: .68, q - .16: .58, q: -.42, q + .07: -.74, .82: -.32, .91: .18}, True)
    if m.name in ('thin', 'brute', 'glutton'):
        load = -delay(load, 7)
    breath = keys(n, {0: .1, .12: -.74, .36: 1, .44: .82, .53: .18, .72: .38, .92: -.33}, True)
    pulse = twitch(n, 30 + b.lag, 2 if restless else 1, 3.2)
    if restless:
        dip = keys(n, {0: .15, .16: .28, .27: 1, .38: .66, .64: .77, .685: .15, .73: .05, .88: .35}, True)
        load += .33 * delay(dip, b.lag)
    else:
        dip = .1 * breath
    c.P[:, 0] = m.k * b.sway * load
    c.P[:, 1] = m.k * (.018 - .026 * dip - .012 * breath)
    c.P[:, 2] = m.k * (-.057 - b.drop * (.24 * (1 - abs(load)) + .66 * dip))
    c.turn('pelvis', Z, -7 * load).turn('pelvis', Y, -6 * load).turn('pelvis', X, 6 + 5 * dip)
    ribs = delay(dip, b.lag)
    c.spine(b.back + 13 * ribs - 4 * breath, 12 * delay(load, b.lag), 10 * load - b.cant * .35)
    look = keys(n, {0: 0, q - .13: -.33, q: -.84, q + .06: -.76, q + .10: .89, .80: .72, .92: .12}, True)
    c.level(.86, 7 + 24 * delay(ribs, 3) - 13 * pulse, (23 if restless else 11) * look, b.cant + 8 * pulse)
    walker.shoulders(c, 'Zombie_Idle_Loop', .27 if restless else .45, q)
    for i, side in enumerate('lr'):
        sway = delay(load, b.lag + 1 + 2 * i) * (1 - 2 * i)
        y = b.lead[i] * .62 + .18 * sway + .22 * dip
        x = b.spread + .038 * sway
        z = -np.sqrt(np.maximum(.09, .93 - x*x - y*y))
        if m.name == 'siren' and side == 'r':
            # Run a hand down a sodden lock. The wrist follows the cheek
            # while the long elbow hangs low and outside the ribs.
            brush = keys(n, {0: .28, .22: .86, .32: 1., .48: .34, .68: .04, .81: .18}, True)
            face = c.heads()[:, m.r.idx['head']]
            to = np.stack((-.133 + .038 * brush, -.188 + .026 * breath, -.284 + .18 * brush), 1)
            m.hand_on(c, side, face + Q.rot(c.g('head'), to), (.41, .06, -1), False)
            way = m.r.way('hand_r')
            across = Q.unit(m.r.h('index_01_r') - m.r.h('pinky_01_r'))
            normal = -Q.unit(np.cross(way, across))
            fingers = Q.rot(c.g('head'), np.array([-.018, .21, 1.]))
            palm = Q.rot(c.g('head'), np.array([.78, .93, -.28]))
            c.set('hand_r', Q.mul(Q.frame(fingers, palm), Q.conj(Q.frame(way, normal))))
            c.fingers(side, .09 + .24 * brush, .63 - .38 * brush, .18, 19)
            continue
        if m.name == 'glutton' and side == 'l':     # holds the split belly
            x, y, z = -.04 + .08 * breath, .68 + .05 * sway, -.51 - .08 * ribs
        curl = .30 + .16 * delay(pulse, 2 * i) + .065 * breath
        walker.hand(c, side, np.stack((x, y, z), 1), 15 - 10 * sway, curl)
    return m.plant(c).close()


def walk(m, i):
    if m.name == 'avg':
        return walker.walk(m, i)
    b = CAST[m.name]
    c = m.new((1.1, 1.1, 1.0)[i], True)
    n = c.n
    q = b.second + (0., .028, -.034)[i]
    # The drag trails on the right, the lurch catches with the left. Heavy
    # bodies keep both feet on the ground longer during the transfer.
    slow = m.name in ('fat', 'glutton')
    width = (.67, .72, .61)[i] + .10 * slow
    duty = (q + .054 + .03 * slow, 1 - q + .046 + .04 * slow)
    lift = ((.105, .062), (.116, .036), (.065, .136))[i]
    off = ((34, 21), (33, 11), (20, 37))[i]
    toe = ((8, 15), (10, 26), (17, 7))[i]
    if slow:
        lift = tuple(x * .81 for x in lift)
        off = tuple(x * .72 for x in off)
    if m.name == 'brute':
        lift = (.065, .123)
        off = (15, 33)
    stride = keys(n, {0: -1, q: 1}, True)
    load, crush, spill = keys(n, {
        0: (.16, .43, .27), .105: (.54, 1 if i == 2 else .75, .73), .26: (1, .14, .21),
        q - .055: (.22, .33, .10), q + .075: (-.66, .60 if i == 2 else 1, .92),
        q + .18: (-.87, .39, 1 if i == 1 else .57), q + .31: (-.45, .05, .20)}, True).T
    if slow:
        load += .18 * delay(load, 3)
        spill = delay(crush, b.lag)
    if m.name == 'thin':
        spill += .29 * twitch(n, 51 + i, 1, 1.9)
    c.P[:, 0] = m.k * b.sway * load
    c.P[:, 1] = m.k * (.02 - (.053 if i == 2 else .029) * spill)
    c.P[:, 2] = -m.k * (.035 + b.drop * crush)
    c.turn('pelvis', Z, (14 - 5 * slow) * stride).turn('pelvis', Y, -7 * load).turn('pelvis', X, 6 + 7 * crush)
    bend = delay(spill, b.lag)
    c.spine(b.back + (8 if i != 2 else 16) * bend, -23 * delay(stride, b.lag), 12 * delay(load, 1) - b.cant * .25)
    jerk = twitch(n, 82 + i, 1, 2)
    c.level(.86, 3 + 16 * delay(bend, 2) - 6 * bend, 9 * jerk - 7 * delay(stride, 4), b.cant + 7 * delay(load, 2))
    walker.shoulders(c, 'Zombie_Walk_Fwd_Loop', .19, .21 * i)
    for j, side in enumerate('lr'):
        swing = (1 - 2 * j) * delay(stride, b.lag + j + i)
        reach = b.lead[j] + (.08 if i == 2 else 0)
        x = b.spread + .048 * swing + .057 * bend
        y = reach + (.21 if slow else .36) * swing + .06 * delay(crush, 2)
        z = -np.sqrt(np.maximum(.08, (.96 - .17 * reach) ** 2 - x*x - y*y))
        if m.name == 'brute' and j == 1:
            y, z = -.10 + .19 * swing, -.87 + .056 * bend
        if m.name == 'siren':
            z += .25 * delay(crush, 2 + j)
        walker.hand(c, side, np.stack((x, y, z), 1), 13 - 16 * delay(swing, 3),
                    .27 + .06 * j + .09 * jerk + .06 * delay(spill, j + 2))
    speed = (1.2, 1.5, 1.3)[i] * m.st['v']
    return m.gait(c, speed, duty, q, width, lift, off, (-6, -2) if i < 2 else (-2, -8), toe, soft=.82).close()


def run(m, wild=False):
    """One stride. A short compressive catch between two different flight phases."""
    b = CAST[m.name]
    c = m.new(.5667 if wild else .6, True)
    n = c.n
    q = .5 + (b.second - .5) * .63
    heavy = m.name in ('fat', 'brute', 'glutton')
    d = (.305 if wild else .33) + .012 * heavy
    kick = .29 if wild else .24
    drive = keys(n, {0: -1, q - .12: .84, q: 1, .86: -.67}, True)
    load, drop = keys(n, {0: (.36, .34), .094: (.86, 1), d - .05: (.57, .41),
                          q - .07: (.02, -.14), q + .09: (-.98, .83),
                          q + d - .02: (-.49, .19), .945: (.05, -.27)}, True).T
    c.P[:, 0] = m.k * .55 * b.sway * load
    c.P[:, 1] = m.k * (.026 - .04 * drop)
    c.P[:, 2] = -m.k * ((.083 if wild else .034) + (.061 + .42 * b.drop) * drop)
    c.turn('pelvis', Z, 15 * drive).turn('pelvis', Y, -7 * load).turn('pelvis', X, (21 if wild else 14) + 5 * drop)
    delay_ribs = 2 if heavy else 1
    ribs = delay(drop, delay_ribs)
    c.spine(b.back * .63 + (12 if wild else 7) + 7 * ribs, -26 * delay(drive, delay_ribs), 10 * delay(load, 1))
    c.level(.91, -9 + 12 * delay(ribs, 1) - 5 * drop, 9 * delay(drive, 3), b.cant * .72 + 7 * delay(load, 2))
    for j, side in enumerate('lr'):
        swing = (1 - 2 * j) * delay(drive, 1 + heavy + j)
        x = b.spread + .11 - .097 * swing
        y = (.35 if wild else .12) + .49 * swing + b.lead[j] * .28
        z = (-.40 if wild else -.53) + .29 * swing + .13 * delay(drop, 2 + j)
        if m.name == 'brute' and j == 1:
            y, z = -.05 + .32 * swing, -.77 + .18 * swing
        elif m.name == 'siren' or (m.name == 'fem' and wild and j == 0):
            x, y, z = .17 - .16 * swing, .68 + .23 * swing, .08 + .32 * delay(swing, 1)
        elif m.name == 'thin':
            y += .19 * (swing - delay(swing, 1))
            z += .23 * delay(swing, 1)
        elif heavy:
            x += .09
            y -= .09 * delay(drop, 1)
        walker.hand(c, side, np.stack((x, y, z), 1), 8 - 28 * delay(swing, 2),
                    .24 - .14 * swing + .14 * delay(drop, 2), (.7, -.83, -.29))
    return m.gait(c, 5.2 if wild else 4.6, (d, d - .022), q, .69 if wild else .74,
                  (kick, kick - .042), (43, 36), (1, 0), (6, 12), ahead=.012, soft=.53).close()
