"""Soft anatomy for the two runners and two carriers of the sickness."""
import numpy as np

from .. import looks, sculpt
from ..quat import unit
from .shape import X, Y, Z


def sprinter_body(st):
    looks.bony(st, .54)
    looks.hollow(st, .63)
    looks.swell(st, 'calf', .26)
    st.jaw(18, -4, .009)
    sculpt.tailor(st, sleeve=True)
    st.keep_skin()
    sculpt.snarl(st, looks.mouth(st), 315)
    sculpt.crop(st, .059, 317, 1.80)
    c, n = st.at('head', .39, (-1, -.65, .05))
    st.crater(c, n, .031, .016, 284, limb='head')
    c, n = st.at('upperarm_l', .67, (-.1, -1, 0))
    st.crater(c, n, .04, .011, 305, limb='upperarm')
    looks.rags(st, 'male_casualsuit02', sleeve=(.41, .55), legs=(.334, .29),
               holes=[(c, .053), (st.at('spine_02', .6, (.73, -1, 0))[0], .044)], seed=183)
    st.stain(looks.mouth(st) - .045 * Z, .062, .79)


def sprinter(d):
    # Broken stop-watch with a scuffed metal bezel and a canvas band.
    st = d.st
    a, b = st.H['lowerarm_l'], st.H['hand_l']
    c, axis = .24 * a + .76 * b, unit(b - a)
    d.rod('tar', [c - .015 * axis, c + .015 * axis], .041, 'lowerarm_l', 14)
    d.rod('steel', [c - .011 * axis, c + .011 * axis], .042, 'lowerarm_l', 14)
    front = unit(np.cross(axis, Z))
    d.rod('tar', [c + .034 * front, c + .052 * front], .021, 'lowerarm_l', 12)
    d.rod('reflector', [c + .051 * front, c + .053 * front], .016, 'lowerarm_l', 12)


def jumper(d):
    st = d.st
    for side, sign in [('l', 1), ('r', -1)]:
        shin, upper = 'calf_' + side, 'thigh_' + side
        knee, ankle, hip = st.H[shin], st.H['foot_' + side], st.H[upper]
        # Calcified spurs emerge behind each enlarged calf, with an exposed
        # pair of tendons running down from the hips to the heel.
        cuff = .65 * knee + .35 * ankle + .047 * Y
        spike = [cuff + sign * .011 * X, cuff + sign * .036 * X + .067 * Y,
                 cuff + (.065 * sign, .144, .047), cuff + (.07 * sign, .209, .134)]
        d.rod('horn', spike, [.052, .044, .026, .003], shin, 10, .89, .10)
        for k in (-1, 1):
            offset = k * .031 * X
            # Two overlapping insertions at the joint. Joining the heel
            # and thigh in one strip lets the far mesh span a bent knee.
            above = [.66 * hip + .34 * knee + .043 * Y, .34 * hip + .66 * knee + .089 * Y,
                     .06 * hip + .94 * knee + .067 * Y, knee + .018 * Y]
            below = [knee + .019 * Y, .63 * knee + .37 * cuff + .045 * Y, cuff + .044 * Y,
                     ankle + .078 * Y + .061 * Z, ankle + .027 * Y]
            for bone, path, width in ((upper, above, [.033, .031, .024, .023]),
                                      (shin, below, [.024, .025, .026, .012, .008])):
                d.rod('wattle', np.add(path, offset), width, bone, 7)
                d.rod('enamel', np.add(path, offset + .017 * Y), np.array(width) * .32, bone, 5)
        for i in range(3):
            c = knee + (.04 * sign, -.019, -.048 * i)
            d.rod('enamel', [c, c + (.019 * sign, -.033, .018), c + (.036 * sign, -.055, .056)],
                  [.032, .027, .001], shin, 7)
        # A bony patella and an extra claw on the forearm.
        d.pod('horn', knee - .044 * Y, (.048, .037, .059), {upper: .35, shin: .65})
        c = st.H['lowerarm_' + side]
        d.rod('horn', [c, c + .067 * Y, c + (.06 * sign, .19, -.04)], [.046, .027, .002],
              'lowerarm_' + side, 9)


def vomit_body(st):
    st.bloat(.311, .375, .339, .252, face=.146)
    looks.swell(st, 'upperarm', .24)
    looks.swell(st, 'thigh', .21)
    st.jaw(31, -8, .008)
    sculpt.tailor(st, sleeve=True)
    sculpt.belly(st)
    st.keep_skin()
    sculpt.crop(st, .024, 451, 1.78)
    lips = looks.mouth(st)
    looks.face_hole(st, lips + (.008, .004, -.012), .032, 412, (1.24, 1.03, 1.13), .003)
    c, n = st.at('spine_01', .84, (.68, -1, 0))
    st.crater(c, n, .056, .013, 413, limb=('pelvis', 'spine'))
    looks.rags(st, 'male_casualsuit04', sleeve=(.7, .23), legs=(.068, .093),
               holes=[(c, .079)], seed=305)
    st.stain(lips - .036 * Z, .09, .7)


def vomit(d):
    st = d.st
    c = st.co['teeth'].mean(0)
    for sign in (-1, 1):
        # The right gland is ruptured. Follow the seam along the jaw
        # and break the symmetry of the silhouette under the left cheek.
        for i, scale in enumerate((1., .71, .43) if sign > 0 else (.73, .65, .56)):
            bulb = c + (sign * (.083 + i * .019), .008 + i * .023, -.042 - i * .038 + sign * .013)
            d.pod('wattle', bulb, np.array([.054, .063, .096]) * scale, 'head', 12, 7, -sign * .14)
            d.pod('mucus' if sign > 0 or i else 'gum', bulb - np.array([-.018 * sign, .048, .016]) * scale,
                  np.array([.031, .024, .044]) * scale, 'head', 10, 5)
        for i in range(3):
            p = bulb + (.009 * sign * i, -.029, .026 * (i - 1))
            d.rod('gum', [p, p + (.005 * sign, .016, .009), p + (.014 * sign, .041, .023)],
                  [.007, .01, .003], 'head', 6)
        # Sticky threads collect on the lower lip and separate into
        # drops. The exposed end rounds off under surface tension.
        lip = looks.mouth(st) + (.016 * sign, .003, -.012)
        for i in range(2 if sign > 0 else 1):
            p = lip + (.009 * i, .001, 0)
            end = p + (.008 * sign, -.017, -.058 - .015 * sign + .027 * i)
            d.rod('mucus', [p, p + (.007 * sign, -.016, -.019), .68 * end + .32 * p - .006 * Y,
                            end + .005 * Z, end + .003 * Z, end],
                  [.007, .005, .002, .0018, .003, .001], 'head', 7)


def gas(d):
    st = d.st
    c = st.co['eyes'].mean(0)
    # A broken respirator grown into the face. The narrow round apertures,
    # partially torn seal and corroded filter drums are visible in profile.
    d.pod('tar', c + (0, .012, -.042), (.131, .094, .117), 'head', 15, 8)
    d.pod('tar', c + (0, -.055, -.065), (.065, .064, .071), 'head')
    # A bent exhaust grille with one missing slat.
    valve = c + (0, -.118, -.069)
    d.rod('iron', [valve + .021 * Y, valve, valve - .008 * Y], [.051, .053, .046], 'head', 16)
    d.rod('soot', [valve, valve - .009 * Y], .04, 'head', 14)
    for i in (-2, -1, 0, 2):
        u = valve - .012 * Y + .014 * i * Z
        extent = (.042 - .003 * i * i) * X
        d.rod('iron', [u - extent, u + extent - .002 * i * Y], .004, 'head', 5)
    # A frayed canvas headband. Sample the scalp outside the ears.
    strap = []
    for angle in np.linspace(-1.32, 1.32, 13):
        p, n = st.at('head', .46, (np.sin(angle), np.cos(angle), .013), outside=True)
        strap.append(p + .004 * n)
    d.rod('leather', [c + (-.088, -.009, .032)] + strap + [c + (.088, -.009, .014)],
          .017, 'head', 6, flat=.44)
    for s in (-1, 1):
        a = c + (s * .056, -.066, .001)
        d.rod('iron', [a + .044 * Y, a, a - .012 * Y], [.052, .048, .046], 'head', 16, flat=.84)
        d.rod('bronze', [a - .008 * Y, a - .015 * Y], .044, 'head', 16, flat=.84)
        d.rod('lens', [a, a - .016 * Y, a - .019 * Y], [.04, .039, .028], 'head', 15, flat=.84)
        if s == -1:
            for i, offset in enumerate(((.026, -.024), (-.027, -.015), (-.004, .028))):
                x, z = offset
                q = a - .02 * Y
                d.rod('steel', [q, q + (.24*x, 0, .45*z), q + (.67*x, .001, .56*z), q + (x, .003, z)],
                      [.0018, .001, .0013, .0007], 'head', 4)
        f = c + (.101 * s, -.043, -.109)
        axis = unit(np.array([.5 * s, -1., -.36]))
        d.rod('iron', [f - .046 * axis, f, f + .052 * axis], [.044, .067, .059], 'head', 13)
        for i in range(3):
            u = f + i * .016 * axis
            d.rod('ochre', [u, u + .007 * axis], .068 - .002 * i, 'head', 12)
        d.rod('soot', [f, f + .056 * axis], .045, 'head', 12)
        lateral, vertical = unit(np.cross(axis, Z)), unit(np.cross(axis, np.cross(axis, Z)))
        for i in range(-2, 3):
            mid = f + .057 * axis + .014 * i * vertical
            edge = (.045 - i*i * .0024) * lateral
            d.rod('iron', [mid - edge, mid + edge], .003, 'head', 5)
        # A colony of puffballs erupts through the shoulder, facing away
        # from the eyes. The open cups have a second dark lip inside.
        for j in range(5):
            n = unit(np.array([s * (.52 + .31 * np.cos(j * 3)), .93 - .074 * j, .21 + .29 * j]))
            p, _ = st.at('spine_03', .12 + .15 * j, (n[0], n[1], 0))
            b = p + n * (.076 + .02 * (j % 2))
            r = .058 - .005 * (j % 3)
            d.rod('frogskin', [p - .032 * n, p, b, b + .029 * n, b + .054 * n],
                  [r * .66, r, r * 1.13, r * .52, r * .79], 'spine_03', 9, grooves=.1)
            d.rod('mucus', [b + .026 * n, b + .055 * n], [r * .39, r * .6], 'spine_03', 9)
            d.rod('tar', [b + .04 * n, b + .057 * n], r * .38, 'spine_03', 7)
