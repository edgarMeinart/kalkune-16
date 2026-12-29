"""Walker performance. Distances are in metres, hand targets in arm lengths."""
import numpy as np

from . import quat as Q
from .motion import Clip, FPS, X, Y, Z, keys, source, twitch, wave


def shoulders(c, name, strength, phase=0):
    """Local shoulder and upper back movement relative to the first pose of a capture."""
    time = ((c.t + phase) % 1) * source(2).dur(name)
    motion = Clip(c.rig, c.n).mocap(2, name, warp=time).local()
    local = c.local()
    for b in ('spine_02', 'spine_03', 'clavicle_l', 'clavicle_r', 'neck_01'):
        i = c.rig.idx[b]
        delta = Q.mul(Q.conj(motion[0, i]), motion[:, i])
        local[:, i] = Q.mul(local[:, i], Q.slerp(np.broadcast_to((1., 0, 0, 0), delta.shape), delta, np.full(c.n, strength)))
    c.from_local(local, c.P)


def hand(c, side, target, bend, curl, pole=(.52, -.9, -.32), twist=12):
    c.hand_to(side, target, pole)
    c.wrist(side, -bend, twist, -5)
    c.fingers(side, -np.asarray(curl), .33, -.16, 5)
    thumb = 'thumb_01_' + side
    axis = np.cross(c.rig.way(thumb), c.rig.way('hand_' + side))
    c.turn(thumb, axis, 13 + 36 * np.asarray(curl), True)


def idle(m):
    c = m.new(3, True)
    n = c.n
    breath = wave(n, 1, .12)
    shift = keys(n, {0: .68, .21: .87, .43: .45, .55: -.18, .71: -.25, .86: .35}, True)
    jerk = twitch(n, 11, 2, 4)
    c.P[:, 0] = .054 * shift
    c.P[:, 1] = .028 + .009 * breath
    c.P[:, 2] = -.05 + .013 * shift + .006 * breath
    c.turn('pelvis', X, 6).turn('pelvis', Y, -5 * shift).turn('pelvis', Z, -7)
    c.spine(21 - 3 * breath, 13 + 4 * shift, 10 * shift - 9, (.17, .31, .52))
    c.level(.88, 8 + 5 * wave(n, 1, -.06), -6 + 8 * wave(n, 1, -.19), 10 + 3 * breath)
    c.neck(3 * jerk, 9 * jerk, -4 * jerk)
    shoulders(c, 'Zombie_Idle_Loop', .46)
    for i, s in enumerate('lr'):
        sway = wave(n, 1, .08 - i * .29)
        t = twitch(n, 12 + i, 2, 4)
        hand(c, s, np.stack([.19 + .083 * i + .037 * sway, .29 - .34 * i + .074 * sway, -.834 - .091 * i + .022 * t], 1),
             9 + i * 8 + 4 * sway, .29 + .06 * i + .085 * t)
    return m.plant(c).close()


HEEL_DEPTH = .73

# Speed, stance fractions, second footfall, width, clearance, toe-off, contact angle, toe-out.
STEPS = (
    (1.224, (.624, .48), .575, .56, (.094, .046), (32, 21), (-7, -2), (6, 18)),
    (1.531, (.57, .525), .53, .66, (.11, .016), (36, 11), (-8, 0), (9, 24)),
    (1.326, (.51, .625), .448, .62, (.052, .125), (18, 35), (-2, -10), (16, 6)),
)


def walk(m, i):
    c = m.new((1.1, 1.1, 1.)[i], True)
    v, duty, half, width, lift, off, land, yaw = STEPS[i]
    n = c.n
    # Support, compression and forward spill of the trunk.
    curves = (
        {0: (0, .45, .35), .09: (.38, .68, .55), .32: (1, 0, 0), .54: (.08, .37, .1),
         .65: (-.63, 1, .88), .73: (-.88, .85, 1), .88: (-.51, .33, .49)},
        {0: (.08, .6, .3), .12: (.53, .73, .41), .29: (1, 0, .12), .54: (.09, .76, .1),
         .63: (-.51, 1, .64), .78: (-.77, .44, 1), .91: (-.38, .35, .76)},
        {0: (-.16, .64, .79), .09: (.52, 1, 1), .23: (.84, .49, .81), .44: (.02, .38, .41),
         .53: (-.5, .61, .22), .74: (-1, 0, 0), .91: (-.63, .22, .45)},
    )
    load, drop, fall = keys(n, curves[i], True).T
    def lag(a, frames):
        v = np.roll(a[:-1], frames)
        return np.r_[v, v[0]]
    stride = keys(n, {0: -1, half: 1}, True)
    c.P[:, 0] = (.064, .052, .076)[i] * load
    c.P[:, 1] = .022 - (.043, .029, .061)[i] * fall
    c.P[:, 2] = -.025 - (.085, .058, .091)[i] * drop
    c.turn('pelvis', Z, (10, 14, 11)[i] * stride).turn('pelvis', Y, -6 * load).turn('pelvis', X, 5 + 6 * drop)
    bend = lag(fall, 1)
    c.spine((10, 17, 7)[i] + (12, 6, 22)[i] * bend, -(21, 19, 28)[i] * lag(stride, 2),
            (13, 9, 15)[i] * lag(load, 1) + (-6, 6, 2)[i], (.18, .36, .46))
    jerk = twitch(n, 51 + i, 1, 2.8)
    nod = lag(fall, 3) * 1.6 - fall * .6
    c.level(.91, (3, 10, -3)[i] + 13 * nod, -8 * lag(stride, 4) + jerk * 7,
            (11, -16, 7)[i] + 6 * lag(load, 3) + jerk * 3)
    shoulders(c, 'Zombie_Walk_Fwd_Loop', .18, .16 * i)
    for j, s in enumerate('lr'):
        swing = lag(stride, (2, 4, 1)[i] + j) * (1 - 2 * j)
        reach = ((.18, -.03), (.48, -.04), (.14, .31))[i][j]
        ahead = reach + swing * ((.36, .34), (.24, .41), (.49, .31))[i][j] + .10 * lag(drop, 3)
        out = .194 + .042 * swing + (.06 + .05 * i) * bend
        down = -np.sqrt(np.maximum(.15, (.966 - .135 * reach) ** 2 - ahead ** 2 - out ** 2))
        hand(c, s, np.stack([out, ahead, down], 1), 14 - 10 * lag(swing, 3),
             .28 + .09 * j + .09 * jerk + .046 * lag(fall, j + 2))
    return m.gait(c, v / m.k, duty, half, width, lift, off, land, yaw, soft=.8, boot=HEEL_DEPTH).close()


def step(c, start, land, leave, finish, distance, height):
    n = c.n
    shift = keys(n, {0: 0, start: 0, land: 1, leave: 1, finish: 0})
    lift = np.zeros(n)
    for a, b in ((start, land), (leave, finish)):
        lift += np.sin(np.pi * np.clip((c.t - a) / (b - a), 0, 1))
    return np.stack([.032 * shift, distance * shift, height * lift], 1)


def settle(m, c):
    c.G[[0, -1]] = m.base.G[0]
    c.P[[0, -1]] = m.base.P[0]
    return c


def strike(m, bite=False):
    c = m.new(40 / FPS if bite else 1.2)
    n = c.n
    c.hit = .62 if bite else .60
    h = c.hit * FPS / (n - 1)
    a = h - .17
    lean, twist, sink, weight = keys(n, {
        0: (0, 0, 0, .35), a - .06: (-.6, -.88, .33, -.72), a: (-.56, -1, .52, -.86),
        h - .08: (.27, -.08, .03, -.2), h: (1, .78, .35, .63),
        h + .09: (.84 if bite else 1.09, 1.25, 1, 1), .72: (.63, .51, .65, .71),
        .86: (.14, -.13, .27, -.36), 1: (0, 0, 0, .35)}).T
    c.P[:, 0] = .081 * weight
    c.P[:, 1] = .02 - .164 * lean
    c.P[:, 2] = -.045 - .105 * sink
    c.turn('pelvis', X, 6 + 12 * lean).turn('pelvis', Z, -6 + (7 if bite else 19) * twist)
    c.turn('pelvis', Y, 6 * weight)
    c.spine(16 + (29 if bite else 14) * lean, 10 + (9 if bite else 33) * twist, -5 + 6 * twist)
    snap = keys(n, {0: 6, a: -18, h - .06: -11, h: 12, h + .074: 26, .72: 18, .91: 3, 1: 6})
    c.level(.94, snap, 8 * twist, 9 - 18 * twist)
    if bite:
        tear = keys(n, {0: 0, h: 0, .54: -.9, .625: 1, .71: -.32, .82: .3, 1: 0})
        c.neck(6 * tear, 22 * tear, -9 * tear)
        for i, s in enumerate('lr'):
            grab = keys(n, {0: (.16, .08, -.92), a - .057 * i: (.54, .51, -.46), h - .055: (.11, .96, .13 - .19 * i),
                            h + .04: (-.09, .76, .12 - .27 * i), .71: (.08, .53, -.44), 1: (.12, .09, -.92)})
            hand(c, s, grab, 15 + 14 * lean, keys(n, {0: .3, a: .11, h - .026: .19, .57: .56, .79: .43, 1: .3}),
                 (.92, -.22, -.53), 24)
    else:
        arc = keys(n, {0: (.13, -.05, -.94), .16: (.63, -.14, -.42), a: (.7, -.34, .41),
                       h - .085: (.74, .48, .38), h: (-.08, .99, .015), h + .075: (-.43, .58, -.52),
                       .71: (-.22, .28, -.84), .84: (.27, -.15, -.86), 1: (.13, -.05, -.94)})
        pole = keys(n, {0: (.6, -.8, -.3), .2: (.56, -.88, -.55), a: (.6, -1, -.85), h: (.94, -.05, -.4),
                        .65: (1, -.23, -.25), 1: (.6, -.8, -.3)})
        hand(c, 'r', arc, keys(n, {0: 8, a: -25, h: 1, .62: 34, 1: 9}),
             keys(n, {0: .33, a: .15, h: .12, .62: .47, 1: .33}), pole, 18)
        hand(c, 'l', keys(n, {0: (.12, .22, -.91), a: (.24, .69, -.34), h: (.51, -.18, -.67),
                              .64: (.71, -.40, -.42), .82: (.27, .33, -.71), 1: (.12, .22, -.91)}), 13, .32)
    m.ends(c, .19, .79)
    foot = step(c, a - .05, h - .024, .758, .96, -.196, .072)
    m.plant(c, foot, pitch=(0, 32 * np.clip(lean, 0, 1)))
    return settle(m, c)


def reaction(m, stagger=False):
    c = m.hold(1.2 if stagger else 14 / FPS)
    n = c.n
    k = 1 if stagger else .68
    def kick(time, recoil):
        t = time if stagger else time * 1.67
        return k * keys(n, {0: 0, t: 1, t + .14: .53, t + .32: -recoil, t + .48: .14, 1: 0})
    chest, head, hip = kick(.079, .66), kick(.154, .52), kick(.14, .21)
    back = keys(n, {0: 0, .13: .52, .31: 1, .53: .74, .78: .22, 1: 0}) if stagger else hip
    c.P[:, 1] += (.17 if stagger else .073) * back
    c.P[:, 2] -= .079 * back
    c.P[:, 0] -= .105 * back
    c.turn('pelvis', X, -9 * hip).turn('pelvis', Z, 15 * hip)
    c.spine(-32 * chest, -22 * chest, 13 * chest, (.13, .36, .51))
    c.neck(31 * chest - 39 * head, -17 * head, 9 * head)
    for s, sign in (('l', 1), ('r', -1)):
        whip = kick(.22 + sign * .023, .36)
        c.turn('upperarm_' + s, X, 38 * chest - 52 * whip)
        c.turn('upperarm_' + s, Y, -sign * (26 + sign * 11) * whip)
        c.turn('lowerarm_' + s, X, 24 * whip)
        c.wrist(s, 22 * kick(.26, .32))
    foot = step(c, .08, .297, .666, .945, .285, .074) if stagger else None
    if stagger:
        foot[:, 0] *= -2
    m.plant(c, r=foot)
    return settle(m, c)
