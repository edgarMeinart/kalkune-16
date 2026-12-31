"""One folded wing structure. Two silhouettes. The witch wears reed and bark."""
import numpy as np

from .. import looks, sculpt
from ..quat import unit
from .shape import X, Y, Z


def fiend_body(st):
    female = st.look['rig'] == 'fem'
    if not female:
        looks.swell(st, 'upperarm', .28)
        looks.swell(st, 'lowerarm', .19)
        looks.swell(st, 'thigh', .13)
    st.jaw(20 if female else 26, -4 if female else 6)
    sculpt.tailor(st, sleeve=True)
    st.keep_skin()
    lips = looks.mouth(st)
    if female:
        st.locks(104, looks.scalp(st, .026), .248, .019, 572, 6, start=(.41, .81, -.12), stick=.006)
        sculpt.parting(st, -.01, .093, 6, 572)
        sculpt.snarl(st, lips, 574)
    else:
        sculpt.crop(st, .047, 573, 1.79)
        looks.face_hole(st, lips + (.008, .003, -.008), .029, 573, (1.51, 1., 1.), .003)
    c, n = st.at('head', .47, (.84, -.83, -.07))
    st.crater(c, n, .022 if female else .035, .012, 563, limb='head')
    b, n = st.at('lowerarm_r', .43, (.05, -1, 0))
    st.crater(b, n, .032, .011, 564, limb='lowerarm_r')
    # Two wounds at the base of each wing, where it breaks the jacket.
    cuts = [(b, .049)]
    for s in (-1, 1):
        p, n = st.at('spine_03', .63, (.7 * s, 1., 0))
        st.stain(p, .123, .89)
        cuts.append((p, .06, (.95, 1.14, 1.55)))
    if female:
        st.stain(st.at('spine_01', .93, (-.55, -1, 0))[0], .087, .86)
    else:
        cuts.extend([(st.at('upperarm_l', .72, (.71, -.54, .02))[0], .089),
                     (st.at('spine_02', .41, (-.83, -.81, .02))[0], .058)])
    looks.rags(st, st.look['clothes'][0], sleeve=(1.34, .78), legs=(.12, .09),
               holes=cuts, seed=567)
    st.stain(looks.mouth(st) - .064 * Z, .067, .85)


def wing(d, sign, tall):
    # The clavicle drives the upper spar. A much smaller share of the
    # arm's rotation travels through the lower fingers of the folded wing.
    st = d.st
    side = 'l' if sign == 1 else 'r'
    clav = 'clavicle_' + side
    arm = 'upperarm_' + side
    spine = 'spine_03'
    shoulder = st.H[spine] + (sign * .095, .081, .10)
    outward = sign * X
    wrist = shoulder + outward * (.236 if tall else .327) + .216 * Y + (.369 if tall else .232) * Z
    elbow = shoulder + outward * .041 + .194 * Y + .033 * Z
    leading = [shoulder, elbow, .5 * (wrist + elbow) - .032 * outward, wrist, wrist + .106 * Z - .014 * Y]
    armature = [spine, {clav: .48, spine: .52}, clav, clav, clav]
    d.rod('leather', leading, [.069, .057, .028, .038, .006], armature, 10, .81, .10)
    d.rod('horn', [wrist + .068 * Z, wrist + .098 * Z - .013 * Y, wrist + .121 * Z - .049 * Y],
          [.016, .011, .001], clav)
    span = (.327 if tall else .374)
    rim = [(.61, .004, .45), (.41, .099, .67), (.12, .127, .87),
           (-.22, .106, .94), (-.54, .031, .73), (-.76, -.099, .53)]
    paths = []
    attachments = []
    for i, (x, y, z) in enumerate(rim):
        tip = wrist + outward * (x * span) + y * Y - z * Z
        tip += (.042 if tall else -.081) * Z + .032 * np.sin(i * 2.43 + sign * .55) * Y
        mid = .53 * wrist + .47 * tip + outward * (.075 * (1 - i / 6)) + .065 * Y
        start = wrist + (tip - wrist) * .03
        mix = .12 + .085 * (1 - i / 5)
        bones = [clav, clav, {arm: mix * .5, clav: 1 - mix * .5}, {arm: mix, clav: .77 - mix, spine: .23}]
        path = [start, .4 * start + .6 * mid, mid, tip]
        d.rod('leather', path, [.023, .017, .013, .002], bones, 6)
        if i % 2 == 0:
            d.rod('enamel', [tip + .042 * Z, tip, tip + .021 * outward - .052 * Z],
                  [.009, .008, .001], bones[-1], 6)
        if paths:
            # The membrane sags between the fingers and the edge has deep scallops.
            fold = (np.array(paths[-1]) + path) * .5
            fold[:, 1] -= [0., .023, .041, .018]
            fold[3] = .41 * fold[2] + .59 * fold[3]
            paths.append(fold)
            attachments.extend(bones)
        paths.append(path)
        attachments.extend(bones)
    d.web('membrane' if tall else 'shade', paths, attachments)


def fiend(d):
    st = d.st
    tall = st.look['rig'] == 'fem'
    head = st.co['eyes'].mean(0)
    for sign in (-1, 1):
        wing(d, sign, tall)
        # One pair grows in hooked vertical tines, the other in low spirals.
        r = sign * X
        root = head + r * .066 + .058 * Y + .068 * Z
        if tall:
            path = [(0, 0, 0), (.03, .003, .047), (.052, .041, .102), (.046, .078, .16),
                    (.02, .087, .209), (-.006, .06, .251), (-.009, .011, .282)]
            widths = [.046, .043, .033, .027, .018, .011, .0015]
        else:
            path = [(0, 0, 0), (.044, .079, .044), (.106, .124, .041), (.157, .139, -.033),
                    (.154, .087, -.093), (.134, .004, -.084), (.116, -.045, -.016), (.092, -.041, .018)]
            widths = [.061, .058, .053, .041, .034, .025, .014, .0015]
        tines = np.array([root + x * r + y * Y + z * Z for x, y, z in path])
        d.rod('horn_tine', tines, widths, 'head', 12, .91, .078)
        for i in ((1, 2, 3) if sign > 0 else (1, 3)):
            p = tines[i]
            offset = unit(tines[i + 1] - tines[i - 1]) * .005
            d.rod('bronze', [p - offset, p + offset], widths[i] + .002, 'head', 11)
        # A hooked brow over the eye and descending lower canines.
        d.rod('horn', [head + .006 * r + .02 * Z, head + .058 * r + .033 * Z, root],
              [.008, .014, .024], 'head', 7)
        # Locate an upper canine on each side after the pitch and roll
        # of the head. Extend that tooth through the torn lip.
        teeth = st.co['teeth']
        centre = np.median(teeth, axis=0)
        upper = teeth[(teeth[:, 2] > centre[2]) & (sign * (teeth[:, 0] - centre[0]) > .012)]
        c = upper[np.argmin(upper[:, 1])]
        d.rod('enamel', [c + .002 * Z, c - .009 * Y - .006 * Z,
                         c - .011 * Y - .016 * Z, c - .007 * Y - (.03 if tall else .034) * Z - .002 * r],
              [.006, .0057, .004, .0006], 'head', 7)
        # Extend the last three phalanges into curved claws.
        side = 'l' if sign > 0 else 'r'
        for finger in ('index', 'middle', 'ring'):
            nail = finger + '_03_' + side
            tip = st.end(nail)
            v = unit(tip - st.H[nail])
            d.rod('horn', [tip - .009 * v, tip + .019 * v, tip + .033 * v - .019 * Z],
                  [.009, .006, .001], nail, 5)


def witch(d):
    st = d.st
    c = st.co['eyes'].mean(0) + (0, .057, .055)
    # A basket of split reeds, encircled by a pair of withies.
    for i in range(2):
        t = np.linspace(0, 2 * np.pi, 26)
        line = c + np.c_[.103 * np.cos(t), .114 * np.sin(t),
                         -.015 + .02 * i + .014 * np.cos(4 * t + np.pi * i) - .031 * np.cos(t)]
        d.rod('reed' if i == 0 else 'bark', line, .012, 'head', 6)
    for i in range(11):
        t = i * (2 * np.pi / 11)
        out = np.cos(t) * X + np.sin(t) * Y
        start = c + .083 * out - (.015 + .031 * np.cos(t)) * Z
        end = start + out * d.rng.uniform(.064, .147) + Z * d.rng.uniform(.11, .259)
        mid = .53 * start + .47 * end + .018 * Y
        d.rod('bark', [start, mid, end - .039 * Z, end], [.018, .013, .008, .002], 'head', 7, grooves=.18)
        d.rod('reed', [mid, mid + .043 * out, mid + .084 * out + .053 * Z], [.009, .006, .001], 'head', 5)
        if i % 2:
            d.pod('bracken', end - .041 * Z, (.018, .015, .044), 'head', 6, 4)
    for sign, side in [(-1, 'r'), (1, 'l')]:
        # Moss around the shoulders. Trailing stems fan over the upper arms.
        for j in range(11):
            a = (j / 10 - .5) * 2.45
            u = np.cos(a) * X * sign + np.sin(a) * Y
            origin = st.H['neck_01'] + .044 * u - .034 * Z - .04 * Y
            tip = origin + u * (.15 + d.rng.uniform(.0, .068)) - Z * d.rng.uniform(.114, .313)
            joint = 'clavicle_' + side if abs(a) < .75 else 'spine_03'
            mid = .62 * origin + .38 * tip + .063 * Z
            path = [origin, mid, .33 * origin + .67 * tip + .027 * Z, tip]
            # The outer fronds make the shawl visible at the far switch.
            part = 'bracken_tip' if j in (1, 5, 9) else 'bracken'
            d.rod(part, path, [.016, .043, .033, .002], ['spine_03', joint, joint, joint], 4, .47)
            if j % 3 == 0:
                d.rod('reed', np.array(path) + .016 * u, [.007, .009, .004, .002], joint, 5)
                d.pod('verdigris', path[2] + .023 * u, (.018, .022, .018), joint, 7, 4)
        for finger in ('index', 'middle', 'ring', 'pinky'):
            nail = finger + '_03_' + side
            p = st.end(nail)
            v = unit(p - st.H[nail])
            d.rod('horn', [p - .009 * v, p + .015 * v, p + .047 * v - .019 * Z], [.008, .006, .001], nail, 5)
