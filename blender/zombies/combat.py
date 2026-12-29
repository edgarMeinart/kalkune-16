"""One-shot contacts. The pelvis drives, the shoulder catches, the wrist and head follow."""
import numpy as np

from . import walker
from .locomotion import CAST
from .motion import FPS, X, Y, Z, keys


def strike(m, which):
    """High rake, low backhand, two-arm hammer or a grab followed by a wrench of the neck."""
    if m.name == 'avg' and which in ('r', 'bite'):
        return walker.strike(m, which == 'bite')
    bite, both = which == 'bite', which == 'both'
    wind_side = -1 if which == 'l' else 1
    b = CAST[m.name]
    slow = m.st['slow']
    c = m.new((1.35 if both or bite else 1.20) * slow)
    c.hit = (.62 if bite else .66 if both else .60) * slow
    n = c.n
    h = round(c.hit * FPS) / (n - 1)
    a = h - .11 - .035 * b.recoil
    # The downswing starts in the hips. The arm is still travelling back.
    throw, sink, lean, twist = keys(n, {
        0: (0, 0, 0, 0), .13: (-.6, .25, -.45, -.34), a - .06: (-1, .53, -.72, -1),
        a: (-.77, .44, -.62, -.91), h - .06: (.38, -.12, .30, -.03),
        h: (.86, .28, 1, .83), h + .087: (1, 1, .59 if bite else .92, 1.24),
        .713: (.46, .71, .60, .4), .856: (-.31, .12, -.17, -.22), 1: (0, 0, 0, 0)}).T
    c.P[:, 0] = wind_side * m.k * (b.sway + .012) * throw
    c.P[:, 1] = m.k * (.018 - (.17 if bite else .137) * lean)
    c.P[:, 2] = -m.k * (.049 + (.072 + .41 * b.drop) * sink)
    c.turn('pelvis', X, 6 + 13 * lean).turn('pelvis', Y, 6 * wind_side * throw)
    c.turn('pelvis', Z, wind_side * (6 if both or bite else 16) * twist)
    reach = 25 if bite else 19 if both else 12
    c.spine(b.back + reach * lean, wind_side * (10 if both or bite else 31) * twist, 9 * wind_side * throw)
    snap = keys(n, {0: 0, a: -13, h - .03: 2, h + .042: 21, .71: 12, .87: -4, 1: 0})
    c.level(.89, snap + b.cant * .18, 8 * twist, b.cant - wind_side * 14 * twist)
    width = b.spread
    if bite:
        tear = keys(n, {0: 0, h: 0, h + .057: -.84, h + .14: 1, .70: -.41, .83: .17, 1: 0})
        c.neck(10 * tear, 22 * tear * b.recoil, -11 * tear)
    for j, side in enumerate('lr'):
        if bite:
            target = keys(n, {0: (width, .1, -.92), a - .05 * j: (.6, .34, -.22),
                              h - .06: (.14, .94, .08 - .24 * j), h + .084: (-.05, .69, .11 - .22 * j),
                              .72: (width, .58, -.35), 1: (width, .1, -.92)})
            curl = keys(n, {0: .26, a: .11, h: .38, h + .06: .73, .72: .56, .87: .22, 1: .26})
            walker.hand(c, side, target, 8 + 22 * lean + 9 * tear, curl, (.75, -.27, -.64), 19)
        elif both or side == which:
            # The heavy right side falls like a club. The thin left side
            # sweeps up from the hip. The second hand catches a frame later.
            high = both or which == 'r' or m.name == 'brute'
            back = .73 if high else -.48
            behind = .06 if both else -.31
            lift = .69 if high else -.26
            drop = -.74 if high else .27
            lead = .025 * j if both else 0
            arc = keys(n, {0: (width, 0, -.92), .17: (width + .34, -.12, -.33),
                           a + lead: (.32 if both else .64, behind, back),
                           h - .073 + lead: (.3 if both else .65, .56, lift),
                           h: (.13 if both else -.03, .986, -.03 + .055 * j),
                           h + .084: (.16 if both else -.33, .53, drop), .72: (width, .23, -.75),
                           .84: (width + .1, -.17, -.8), 1: (width, .08, -.92)})
            whip = keys(n, {0: 10, a: -33, h: 0, h + .086: 41, .79: 15, .90: -4, 1: 10})
            curl = keys(n, {0: .3, a: .08, h: .16, h + .068: .59, .8: .44, 1: .3})
            pole = keys(n, {0: (.63, -.73, -.39), a: (.81, -.93, -.41),
                            h: (.97, -.08, -.19), .75: (.98, -.37, -.26), 1: (.63, -.73, -.39)})
            walker.hand(c, side, arc, whip, curl, pole, 17)
        else:
            counter = keys(n, {0: (width, .14, -.92), a: (width, .64, -.32),
                               h: (.51, -.18, -.62), .644: (.63, -.43, -.32),
                               .80: (width + .12, .38, -.56), 1: (width, .14, -.92)})
            walker.hand(c, side, counter, 16 - 14 * throw, .37 - .08 * lean)
    m.ends(c, .17, .78)
    catch = walker.step(c, a - .047, h - .031, .727, .958, -.174, .082) * m.k
    catch[:, 0] *= wind_side
    heel = 27 * np.clip(lean, 0, 1)
    if wind_side > 0:
        m.plant(c, l=catch, pitch=(0, heel))
    else:
        m.plant(c, r=catch, pitch=(heel, 0))
    return walker.settle(m, c)


def reaction(m, where):
    """Impact travels away from its source. Delayed hands then swing past the torso."""
    if m.name == 'avg' and where != 'head':
        return walker.reaction(m, where == 'stagger')
    stagger, high = where == 'stagger', where == 'head'
    b = CAST[m.name]
    c = m.hold(1.2 if stagger else .5 if high else .45)
    n = c.n
    side = -1 if b.second < .5 else 1

    def shock(beat):
        t = beat / (n - 1)
        return b.recoil * keys(n, {0: 0, t: 1, t + .10: .49, t + .245: -.51, t + .38: .21, .94: 0, 1: 0})

    face, ribs = (shock(1.5), shock(3.2)) if high else (shock(2 + b.lag), shock(1.8))
    hips = shock(3.5 + .55 * b.lag)
    back = keys(n, {0: 0, .13: .52, .31: 1, .53: .74, .78: .22, 1: 0}) if stagger else hips
    c.P[:, 1] += m.k * (.20 if stagger else .042) * back
    c.P[:, 2] -= m.k * (.109 if stagger else .039) * back
    c.P[:, 0] -= m.k * side * (.12 if stagger else .037) * back
    c.turn('pelvis', X, -8 * hips).turn('pelvis', Z, 14 * side * hips)
    c.spine((-11 if high else -23) * ribs, -17 * side * ribs, 10 * side * ribs, (.14, .33, .53))
    c.neck((7 if high else 21) * ribs - 33 * face, (29 if high else -15) * side * face, 12 * face)
    for j, s in enumerate('lr'):
        hands = shock(4.5 + j + .36 * b.lag)
        c.turn('upperarm_' + s, X, 27 * ribs - 38 * hands)
        c.turn('upperarm_' + s, Y, (-22 if j == 0 else 31) * hands)
        c.turn('lowerarm_' + s, X, 27 * hands)
        c.wrist(s, 22 * shock(6 + j))
    foot = walker.step(c, .074, .30, .65, .947, .29, .076) * m.k if stagger else None
    if stagger:
        foot[:, 0] *= -side * 2.2
    m.plant(c, r=foot if side > 0 else None, l=foot if side < 0 else None)
    return walker.settle(m, c)
