"""Secondary motion, hand targets and performances over the existing locomotion.

The published sample count, patches of ground contact and event time win.
All rotations are on the family skeleton. Wings ride on the clavicles.
"""
import numpy as np

from .. import quat as Q, walker
from ..clips import LOOPS
from ..motion import FPS, X, Y, Z, ease, keys, wave


def squat(c, depth, width):
    """Lower the pelvis without sliding an ankle or changing the angle of a toe."""
    h = c.heads()
    c.P[:, 2] -= depth
    for side, sign in [('l', 1), ('r', -1)]:
        end = 'foot_' + side
        ankle, orientation = h[:, c.rig.idx[end]], c.g(end).copy()
        c.limb('thigh_' + side, 'calf_' + side, end, ankle, (width * sign, -1, .14), X)
        c.set(end, orientation)


def stride(c, role, name):
    """Offset the two swings, allowing the head to settle late after footfall."""
    n = c.n
    resting = name in ('Idle1', 'Idle2', 'Weep')
    run = name.startswith('Run') or name in ('SirenRun', 'Charge')
    load = wave(n, 2, -.09)
    drag = wave(n, 1, -.21)
    kick = keys(n, {0: .04, .18: -.14, .24: .66, .29: -.31, .57: -.12, .68: .07,
                    .72: 1, .81: -.04}, True)
    if resting:
        load *= .47
    if role == 'sprinter':
        c.spine((9 if resting else 14) + 4 * load, 7 * drag, -6 * drag)
        c.neck(-9 + 3 * kick, -5 * wave(n, 1, -.26), 5 + 2 * kick)
        if not resting:
            # The right fist is still clenched. Its elbow recovers later.
            for j, side in enumerate('lr'):
                push = wave(n, 1, -.09 + .45 * j)
                ahead = .18 + (.69 if run else .48) * push
                lift = -.46 + .55 * push + .12 * wave(n, 2, -.12 + .25 * j)
                target = np.stack((.09 + .035 * drag, ahead, lift), 1)
                walker.hand(c, side, target, 8 + 14 * push, .29 + .48 * j, (.13, -.81, -.49))
        else:
            c.turn('upperarm_l', X, -16 * kick)
    elif role in ('jumper', 'frog'):
        low = role == 'frog'
        squat(c, (.211 if low else .096) + .032 * load, 1.21 if low else .47)
        c.spine((29 if low else 14) + 7 * load, -5 * drag, 5 * drag)
        c.level(.89, 1 + 6 * kick, 12 * drag, (-4 if low else 13) * drag)
        for j, side in enumerate('lr'):
            arc = wave(n, 1, .49 * j)
            if resting:
                arc *= .3
            if low:
                target = np.stack((.44 + .069 * arc, .38 + .29 * arc, -.64 - .095 * load), 1)
                walker.hand(c, side, target, -32 + 13 * arc, .08, (.9, -.31, .07))
            else:
                target = np.stack((.34 + .06 * arc, -.06 + .52 * arc, -.69 + .18 * arc), 1)
                walker.hand(c, side, target, 17 * arc, .29)
    elif role in ('vomit', 'gas'):
        retch = keys(n, {0: .18, .2: -.13, .32: 1., .48: .26, .55: .53, .87: -.14}, True)
        if role == 'vomit':
            c.spine(9 + 9 * retch, 4 * load, 7 - 5 * retch)
            c.neck(3 + 16 * retch, 8 * drag, -9 * retch)
            # One shoulder protects the gut, the other arm hangs loose.
            walker.hand(c, 'r', np.stack((-.27 + .06 * drag, .535 + .07 * retch, -.584 + .13 * retch), 1),
                        8 * kick, .33, (.91, .21, -.76))
        else:
            c.spine(-6 - 4 * retch, -5 * load, 7 * drag)
            c.neck(6 + 14 * kick, 16 * drag, 13 * load)
            c.turn('upperarm_l', Y, -18 + 7 * retch).turn('upperarm_r', Y, 18 - 8 * retch)
    elif role == 'sharkhead':
        hunt = wave(n, 1, -.34)
        c.spine(11 + 3 * kick, 13 * drag, 9 * hunt)
        c.neck(-5 + 5 * load, 19 * hunt, -8 * drag)
        for j, side in enumerate('lr'):
            trail = wave(n, 1, .47 * j - .21)
            back = -.12 + .18 * trail if resting else -.33 + .29 * trail
            down = -.81 + .12 * trail if resting else -.69 - .07 * trail
            walker.hand(c, side, np.stack((.241 + .057 * drag, back, down), 1),
                        19 + 6 * trail, .24, (.37, -.71, -.47))
    elif role == 'chainsawhead':
        # The blade pulls the body into a yaw, with a much faster shudder at the neck.
        shudder = wave(n, max(2, round(n * .26)), .13)
        c.spine(6 + 5 * load, 10 * drag, 9 + 5 * drag)
        c.neck(13 + 4 * kick + 1.6 * shudder, -8 * drag, 14 - 9 * load + 1.8 * shudder)
        c.turn('upperarm_r', X, 17 + 7 * drag)
    elif role == 'pinhead':
        c.spine((10 if run else 5) + 4 * load, -6 * drag, 8 * drag)
        c.neck(5 - 9 * kick, 11 * drag, -9 * load)
        c.turn('clavicle_r', Y, 9 + 8 * kick)
        c.turn('clavicle_l', Z, -7 + 4 * load)
    elif role in ('succubus', 'incubus'):
        light = role == 'succubus'
        c.spine(-7 + 3 * load, -9 * drag, (7 if light else -4) * drag)
        c.neck(6 + 4 * kick, 14 * wave(n, 1, -.29), 11 * drag)
        for j, side in enumerate('lr'):
            sign = 1 - 2 * j
            lift = wave(n, 1, -.13 + j * .065)
            c.turn('clavicle_' + side, Y, -sign * (12 + 10 * lift))
            c.turn('clavicle_' + side, Z, sign * (6 + 7 * kick))
            c.wrist(side, 13 * drag, 24 * kick)
            if light:
                c.turn('upperarm_' + side, X, 23 + sign * 11 * drag)
    elif role == 'witch':
        c.spine(13 + 4 * kick, -6 * drag, -9 + 4 * load)
        c.neck(-8 - 7 * kick, 26 * wave(n, 1, -.33), 14 - 9 * drag)
        if name != 'Weep':
            walker.hand(c, 'l', np.stack((-.19 + .094 * drag, .56 + .09 * load, -.16 + .26 * kick), 1),
                        21 + 9 * load, .21 - .12 * drag)
            c.wrist('r', 17 * load, 18 * drag)


def spread_wings(role, clips):
    """Splay the wings along the floor, then draw them in behind the back."""
    light = role == 'succubus'
    for name in ('LieBack', 'GetUpBack'):
        c = clips[name]
        spread = np.ones(c.n)
        if name == 'GetUpBack':
            spread -= ease((c.t - (.219 if light else .25)) / (.214 if light else .28))
        # The arms still reach for the ground while the shoulders open.
        axis = Q.rot(c.g('spine_03'), Z)
        for side, sign in [('l', 1), ('r', -1)]:
            arm = 'upperarm_' + side
            keep = c.g(arm).copy()
            c.turn('clavicle_' + side, axis, -sign * (65 if light else 74) * spread)
            c.set(arm, keep)


def flight(role, c):
    low = role == 'frog'
    extension = keys(c.n, {0: .26, .17: .94, .36: 1., .64: .32, .78: .07}, True)
    tuck = keys(c.n, {0: .4, .11: .07, .32: .14, .61: 1., .74: .81}, True)
    c.spine((19 if low else 3) + 4 * tuck, 0, (3 if low else 13) * wave(c.n))
    c.level(.89, -4 - 9 * extension, -6 * wave(c.n))
    r, h = c.rig, c.heads()
    for i, side in enumerate('lr'):
        sign = 1 - 2 * i
        hip = h[:, r.idx['thigh_' + side]]
        if low:
            delta = (.42 - .23 * extension, .31 + .4 * extension, -.37 + .15 * tuck)
            palm = (.54 - .27 * extension, .51 + .36 * extension, -.04 - .46 * tuck)
            pole = (sign * .93, -.51, .25)
        else:
            delta = (.13 - .04 * extension, .13 + .24 * extension - sign * .32, -.71 + .42 * tuck)
            palm = (.45 - .21 * extension, .57 + .31 * extension, .14 + sign * .26 * extension)
            pole = (sign * .34, -.94, .17)
        ball = hip + np.stack(delta, 1) * (r.leg * np.array([sign, 1., 1.]))
        c.foot_at(side, ball, 21 + 36 * extension, 17 if low else 5, pole=pole)
        walker.hand(c, side, np.stack(palm, 1), -22 + 39 * extension, .29 * tuck, (.79, -.58, -.13))
    c.close()


def pounce(role, clips):
    """Match both ends of flight to a supported crouch. The game adds the
    parabola, so the feet must be back on the ground on the final sample."""
    frog = role == 'frog'
    leap = clips['Leap']
    flight(role, leap)
    land = clips['LeapLand']
    rest = clips['Idle1'].frame(0, land.n)
    land.G[:], land.P[:] = rest.G, rest.P
    bend = keys(land.n, {0: .15, .12: 1., .22: .69, .31: .76, .48: .19, .62: .04, .76: .10, 1.: 0.})
    follow = keys(land.n, {0: 0., .06: -.16, .19: 1., .28: .45, .41: .59, .54: .16, .82: .04, 1.: 0.})
    squat(land, (.124 if frog else .205) * bend, 1.21 if frog else .47)
    land.spine((14 if frog else 22) * bend, -7 * follow, 8 * bend)
    land.neck(17 * follow - 12 * bend, 11 * follow, -9 * bend)
    for side, sign in [('l', 1), ('r', -1)]:
        land.turn('upperarm_' + side, X, -(27 if frog else 49) * bend)
        land.turn('upperarm_' + side, Y, -sign * (16 * bend + 13 * follow))
        land.wrist(side, -23 * follow, 18 * bend)
    # The long jumper spreads the arms to brake a little earlier.
    weight = 1 - ease(leap.t / .24) * ease((1 - leap.t) / (.30 if frog else .37))
    meet_idle(leap, land.frame(0, leap.n), weight)
    leap.close()
    leap.lands = True  # Both ends already use the landing crouch.


def bite(role, c):
    # The head shoots out of a crouch. Sideways torque comes before and
    # after contact. Let the original reach carry the contact frame itself.
    t = np.linspace(0, 1, c.n)
    hit = round(c.hit * FPS) / (c.n - 1)
    bend = keys(c.n, {0: 0, hit * .58: -1., hit - .097: -.36, hit - .054: 0.,
                       hit + .067: 0., hit + .17: .7, .82: -.17, 1.: 0.})
    if role == 'sharkhead':
        # A lateral tear immediately after the bite.
        c.spine(3 * bend, -16 * bend, 12 * bend)
        c.neck(3 * bend, -22 * bend, 15 * bend)
        c.turn('upperarm_r', X, 27 * bend)
    elif role == 'chainsawhead':
        c.spine(12 * bend, 7 * bend, -14 * bend)
        c.neck(26 * bend, -9 * bend, -34 * bend)
        c.turn('upperarm_l', X, -31 * bend)
    elif role == 'succubus':
        # Bring the wings and the two hands forward to surround the target.
        embrace = keys(c.n, {0: 0., .22: -.49, hit: .98, hit + .13: 1., .8: .17, 1.: 0.})
        c.neck(-7 * bend, 19 * bend, -23 * bend)
        for side, sign in [('l', 1), ('r', -1)]:
            c.turn('clavicle_' + side, Y, -sign * 16 * embrace)
            c.turn('clavicle_' + side, Z, -sign * 27 * embrace)
            c.wrist(side, 19 * embrace, 21 * embrace)
    elif role == 'frog':
        c.spine(9 * bend, -6 * bend, 8 * bend)
        c.neck(17 * bend, 5 * bend, -4 * bend)
        c.turn('upperarm_r', X, -32 * np.sin(np.pi * t) ** 2)


def discharge(role, c):
    # The base clip has the release at exactly one second. Expulsion and
    # the recoil of a dry cough lead into two different recoveries.
    drive = keys(c.n, {0: 0., .14: .37, .25: -.55, .39: .1, .47: -.74, .56: 1., .69: .46,
                       .78: .67, .92: -.16, 1.: 0.})
    if role == 'vomit':
        c.spine(13 * drive, -9 * drive, 7 * drive)
        c.neck(-12 * drive, 11 * drive, 16 * drive)
        c.turn('upperarm_r', Y, 18 * drive)
    else:
        vent = keys(c.n, {0: 0., .16: -.26, .36: .31, .55: 1., .79: .86, 1.: 0.})
        c.spine(-21 * vent, -18 * drive, 14 * drive)
        c.neck(17 * vent + 11 * drive, 15 * drive, -18 * drive)
        for side, sign in [('l', 1), ('r', -1)]:
            c.turn('upperarm_' + side, Y, -sign * 28 * vent)
            c.wrist(side, 17 * drive, 41 * vent)


def call(role, c):
    lift = keys(c.n, {0: 0., .11: -.25, .237: 1., .45: .62, .51: .79, .84: .15, 1.: 0.})
    after = keys(c.n, {0: 0., .16: -.14, .29: 1., .51: .42, .65: .71, .76: -.16, 1.: 0.})
    if role == 'witch':
        c.spine(11 * lift, 31 * lift - 27 * after, -21 * after)
        c.neck(-19 * after, -14 * lift, 11 * lift)
        c.turn('upperarm_l', X, -42 * lift).turn('upperarm_r', X, 21 * after)
        c.wrist('l', 33 * after, -53 * lift)
    else:
        c.spine(-12 * lift, -6 * after, -7 * lift)
        c.neck(8 * after, 18 * lift, -13 * after)
        for side, sign in [('l', 1), ('r', -1)]:
            c.turn('clavicle_' + side, Y, -sign * 24 * lift)
            c.turn('clavicle_' + side, Z, sign * 18 * after)
            c.turn('upperarm_' + side, X, -32 * lift)
            c.wrist(side, 24 * after, 31 * lift)


def meet_idle(c, idle, w):
    """Match the ankle constraints while blending into a deep crouch.

    Interpolating local knee angles alone cuts through the ground halfway
    from a tall attack pose to the splayed legs of a crouched frog.
    """
    idx = c.rig.idx
    active = (w > 0) & (w < 1)
    if not active.any():
        return c.blend(idle, w)
    targets = c.heads() * (1 - w[:, None, None]) + idle.heads() * w[:, None, None]
    turns = {b: Q.slerp(c.g(b), idle.g(b), w) for s in 'lr' for b in ('foot_' + s, 'ball_' + s)}
    c.blend(idle, w)
    exact = c.G[~active].copy()
    for s in 'lr':
        thigh, calf, foot, ball = (p + s for p in ('thigh_', 'calf_', 'foot_', 'ball_'))
        ankle = targets[:, idx[foot]]
        pole = targets[:, idx[calf]] - .5 * (targets[:, idx[thigh]] + ankle)
        c.limb(thigh, calf, foot, ankle, pole, X)
        c.set(foot, turns[foot]).set(ball, turns[ball])
    c.G[~active] = exact
    return c


def perform(role, maker, clips):
    old = clips['Idle1'].frame(0, 1)
    gaits = {'Walk1', 'Walk2', 'Walk3', 'Run1', 'Run2', 'BruteWalk', 'BellyWalk', 'SirenRun', 'Charge'}
    for name in ('Idle1', 'Idle2', 'Weep', *sorted(gaits)):
        if name in clips:
            c = clips[name]
            stride(c, role, name)
            c.close()
    if role in ('jumper', 'frog'):
        pounce(role, clips)
    if role in ('incubus', 'succubus'):
        spread_wings(role, clips)
    if role in ('gas', 'vomit'):
        discharge(role, clips['Spit'])
    if role in ('incubus', 'witch'):
        call(role, clips['Scream'])
    if role in ('chainsawhead', 'sharkhead', 'succubus', 'frog'):
        bite(role, clips['Bite'])
    if role == 'pinhead':
        slam = clips['Slam']
        start = keys(slam.n, {0: 0., .23: 1., .32: .61, .48: 0., .62: 0., .71: -.52, 1.: 0.})
        slam.spine(-12 * start, 14 * start, -6 * start)
        slam.neck(17 * start, 11 * start, 15 * start)
    # Blend back in local joint space only where an action originally
    # matched the standing pose. Crawls and grounded deaths have other ends.
    for name, c in clips.items():
        if name in LOOPS:
            continue
        t = np.linspace(0, 1, c.n)
        idle = clips['Idle1'].frame(0, c.n)
        for i, ramp in ((0, t), (-1, 1 - t)):
            match = np.abs(np.sum(c.G[i] * old.G[0], axis=1))
            if match.min() > .999999 and np.linalg.norm(c.P[i] - old.P[0]) < .001:
                weight = 1 - ease(ramp / .157)
                meet_idle(c, idle, weight)
