"""Rest pose of the two industrial mutations. No rigid parts cross a cut."""
import numpy as np

from . import chain
from .beasts import replace_head
from .shape import X, Y, Z, shrink_head


def chainsawhead(d):
    # A small mill engine on a broken neck. Recessed covers, two exhausts,
    # Bakelite insulators, a bowed guard and a canted guide bar with dogs.
    st = d.st
    c = replace_head(st)
    d.plate('tar', c + (0, .018, -.012), (.133, .142, .135), 'head', .34)
    d.plate('ochre', c + (0, .008, -.016), (.147, .134, .111), 'head', .38)
    d.plate('iron', c + (0, -.121, -.045), (.109, .053, .061), 'head', .28)
    for sign in (-1, 1):
        p = c + (sign * .144, -.008, -.024)
        d.rod('tar', [p, p + sign * .019 * X], [.089, .079], 'head', 15)
        d.rod('iron', [p + sign * .018 * X, p + sign * .026 * X], [.072, .068], 'head', 13)
        for k in range(6):
            a = k * np.pi / 3
            q = p + (sign * .025, .049 * np.cos(a), .049 * np.sin(a))
            d.rod('tar', [q, q + sign * .006 * X], .012, 'head', 7)
        d.rod('steel', [p, p + .037 * sign * X], .017, 'head', 6)
        lamp = c + (.083 * sign, -.122, .036)
        d.rod('tar', [lamp + .024 * Y, lamp - .037 * Y], [.041, .032], 'head', 11)
        d.rod('coal', [lamp - .036 * Y, lamp - .044 * Y], [.026, .021], 'head', 10)
        rear = c + (.099 * sign, .073, .03)
        d.rod('iron', [rear, rear + (0, .082, .049), rear + (0, .114, .133)], [.036, .031, .026], 'head', 9)
        d.rod('tar', [rear + (0, .11, .131), rear + (0, .115, .136)], .021, 'head', 9)
        # Ribbed cooling fin stack.
        for i in range(4):
            q = c + (sign * .09, .04, .1 - i * .015)
            d.plate('iron', q, (.064, .061, .004), 'head')
    d.rod('tar', c + np.array([(-.138, .031, .021), (-.164, .037, .122), (-.108, .044, .192),
                                (.117, .045, .192), (.164, .034, .13), (.138, .028, .021)]),
          .021, 'head', 9)
    for i in range(5):
        d.plate('tar', c + (0, -.173, -.086 + .018 * i), (.091, .009, .004), 'head')
    # A scuffed steel bar exits above the visor, swept up towards the tip.
    start = c + (-.017, -.058, .078)
    st.guide = start
    forward, up, length = chain.FORWARD, chain.SIDE, chain.LENGTH

    def rail(r, depth):
        left = start + np.outer(np.linspace(0, length, 11, endpoint=False), forward) + r * up
        right = start + np.outer(np.linspace(length, 0, 11, endpoint=False), forward) - r * up
        a = np.linspace(0, np.pi, 7, endpoint=False)
        tip = start + length * forward + r * (np.outer(np.cos(a), up) + np.outer(np.sin(a), forward))
        return np.concatenate([left, tip, right]) + X * depth
    for name, radius, depth in (('tar', .071, .016), ('steel', .061, .018), ('iron', .048, .019)):
        d.loft(name, [rail(radius, -depth), rail(radius, depth)], 'head')
    # Stagger the cutters so a tooth can be read from either side.
    for i in range(32):
        offset, direction, normal = chain.rail(i * chain.LAP / 32, chain.RADIUS)
        p = start + offset
        sign = -1 if i % 2 else 1
        base = p + sign * .009 * X
        d.rod('steel_cutter', [base - .006 * normal, base + .014 * normal,
                        base + .021 * normal + .015 * direction], [.014, .012, .002], 'head', 5)
    tip = start + (.96 * length) * forward
    d.rod('tar', [tip - .022 * X, tip + .022 * X], .022, 'head', 9)
    d.rod('bronze', [tip - .025 * X, tip + .025 * X], .011, 'head', 7)


def pinhead(d):
    # A tiny living head between high shoulder blades. The tall shanks
    # are pins from a shuttering mould. They rise from the back in fans.
    st = d.st
    shrink_head(st, .59, .018)
    spine = st.H['spine_03']
    for side, sign in (('l', 1), ('r', -1)):
        joint = 'clavicle_' + side
        base = st.H['upperarm_' + side] * .55 + spine * .45
        base += (0, .128, .076)
        d.pod('leather', base, (.192, .115, .13), joint, 12, 6, -.32 * sign)
        for i in range(6):
            t = i / 5
            p = base + (sign * (.235 * t - .058), .044 + .034 * np.sin(i * 1.77), .072 - .087 * t)
            along = np.array([sign * (.08 + .19 * t), .163 - .055 * t, .448 - .173 * t])
            end = p + along * (1.09 if sign < 0 else .86) * (1 - .18 * (i % 2))
            # Square shanks are one prism each. Keep them intact even
            # at the far level where a decimator would erase the fan.
            d.rod('iron_pin', [p - .13 * along, end], [.037, .019], joint, 4)
            d.rod('bronze_cap', [end - .046 * along, end + .018 * along], [.043, .039], joint, 6)
            d.rod('wattle', [p - .09 * along, p + .19 * along], [.057, .03], joint, 7)
            d.rod('iron', [p + .11 * along, p + .19 * along, p + .213 * along],
                  [.046, .044, .032], joint, 8)
        for n in range(2):
            bone = 'lowerarm_' + side
            p = .74 * st.H[bone] + .26 * st.H['hand_' + side]
            p += (sign * .072, .034 + .035 * n, .017)
            end = p + (sign * (.17 - .04 * n), .102, .172 + .094 * n)
            d.rod('steel_pin', [p - (end - p) * .2, end], [.034, .017], bone, 4)
            d.rod('iron_cap', [end - (end - p) * .029, end + (end - p) * .046], .04, bone, 6)
    # A deep tarnished gorget makes the reduced cranium legible at range.
    angle = np.linspace(0, 2 * np.pi, 19, endpoint=False)
    neck = st.H['neck_01']
    d.loft('bronze', [neck + np.c_[w * np.cos(angle), .91 * w * np.sin(angle), np.full(len(angle), z)]
                      for w, z in ((.17, -.065), (.139, -.017), (.143, .007))], 'spine_03')
