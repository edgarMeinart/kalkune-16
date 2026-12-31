"""Amphibious mutations. The jaws, gills and eyes belong entirely to the head cut."""
import numpy as np

from ..quat import unit
from .shape import X, Y, Z, shrink_head


def replace_head(st):
    # The wet neck and the throat of the new head overlap under the jaw.
    centre = st.co['eyes'].mean(0) + (0, .046, -.037)
    for name in ('eyes', 'teeth', 'tongue', 'locks', 'socket'):
        if name in st.parts:
            st.show[name] = False
    shrink_head(st, .36)
    return centre


def muzzle(d, name, centre, profile, sides=18):
    """Transverse sections from the nape to the tip of the nose."""
    angle = np.arange(sides) * (2 * np.pi / sides)
    rings = []
    for y, z, width, top, under in profile:
        h = np.sin(angle)
        ring = np.c_[width * np.cos(angle), np.full(sides, y),
                     z + h * np.where(h > 0, top, under)]
        rings.append(centre + ring)
    d.loft(name, rings, 'head')


def frog(d):
    st = d.st
    c = replace_head(st)
    st.hinge = c + (0., -.045, -.061)
    # A squat triangular skull with a broad lip, recessed mouth and a
    # pale inflated throat that bulges over the shoulder line.
    muzzle(d, 'frogskin', c, [
        (.139, -.018, .053, .049, .042), (.083, .009, .131, .094, .061),
        (.024, .012, .171, .098, .066), (-.046, .003, .177, .092, .058),
        (-.109, -.008, .158, .07, .035), (-.158, -.014, .123, .042, .018),
        (-.183, -.017, .045, .023, .013)])
    d.pod('shade', c + (0, -.047, -.058), (.158, .131, .036), 'head', 17)
    # Pull one corner down, opening a second row of small teeth on the
    # inside of the lip. Some of the enamel is missing on the left.
    lip = np.linspace(-1.3, 1.3, 17)
    roots = c + np.c_[.155 * np.sin(lip), -.053 - .132 * np.cos(lip),
                      -.029 - .017 * np.sin(lip) - .009 * np.cos(3 * lip)]
    d.rod('gum', roots, .012, 'head', 8, .67)
    for i, p in enumerate(roots):
        if i in (0, 5, 6, 12):
            continue
        tip = p + (.005 * np.cos(i), -.005, -.014 - .021 * abs(np.sin(i * 5.3)))
        d.rod('enamel', [p, .6 * p + .4 * tip - .003 * Y, tip], [.007, .005, .0005], 'head', 5)
    lower = roots - .043 * Z + .008 * Y
    d.rod('gum_jaw', lower, .013, 'head', 7, .76)
    for i in (1, 5, 11, 12, 14):
        d.rod('mucus_jaw', [roots[i] + .003 * X, lower[i] + .007 * X,
                        lower[i] - .032 * Z - .004 * Y], [.0024, .0009, .002], 'head', 5)
    muzzle(d, 'pale_jaw', c - .025 * Z, [
        (.08, -.043, .075, .052, .044), (.019, -.063, .154, .028, .071),
        (-.066, -.077, .165, .023, .098), (-.134, -.068, .132, .013, .059),
        (-.174, -.053, .08, .016, .027), (-.183, -.05, .025, .009, .014)], 14)
    # A ribbed sac overlaps the skin of the throat. The attachment at the
    # head cut deforms with the neck, while the jaw stays on the skull.
    d.pod('pale_jaw', c + (0, -.026, -.127), (.128, .123, .11), 'head', 16)
    for i in range(-3, 4):
        t = i / 3.
        strip = c + np.array([[.09 * t, -.141, -.107], [.087 * t, -.143 + t*t*.036, -.161],
                              [.063 * t, -.117 + t*t*.022, -.206], [.039 * t, -.05, -.232]])
        d.rod('pale_jaw', strip, [.004, .008, .006, .002], 'head', 6)
    for sign, side in ((1, 'l'), (-1, 'r')):
        eye = c + (sign * .116, -.058, .078)
        d.pod('frogskin', eye, (.061, .073, .062), 'head', 10)
        d.pod('shade', eye + (.009 * sign, -.031, .002), (.057, .055, .048), 'head', 12)
        d.pod('iris', eye + (.009 * sign, -.041, .004), (.042, .049, .033), 'head', 15)
        d.pod('pupil', eye + (.015 * sign, -.083, .003), (.031, .013, .015), 'head', 11, 5)
        brow = eye + np.array([(sign * x, y, z) for x, y, z in
                                [(-.063, -.075, -.01), (-.024, -.078, .019), (.012, -.065, .038),
                                 (.043, -.029, .04), (.053, .009, .012)]])
        d.rod('frogskin', brow, [.018, .022, .025, .023, .017], 'head', 10)
        torn = c + (sign * .143, -.038, -.072)
        d.rod('wattle', [torn + .039 * Z, torn + sign * .009 * X, torn - .05 * Z,
                         torn - .12 * Z + .085 * Y], [.019, .025, .014, .007], 'head')
        # The shoulder rolls the fleshy cords below the skull.
        lower = st.H['neck_01'] + (.06 * sign, .042, -.011)
        upper = st.H['head'] + (.052 * sign, .02, -.021)
        d.rod('frogskin', [lower - .044 * Z, lower, .5 * (lower + upper), upper],
              [.04, .056, .038, .034], ['spine_03', 'neck_01',
               {'neck_01': .76, 'spine_03': .24}, {'neck_01': .65, 'head': .35}], 10)
        d.pod('pupil', c + (.054 * sign, -.15, .023), (.010, .015, .006), 'head', 7, 4)
        # Parotoid gland and paired lines of warts behind each eye.
        d.pod('mucus', c + (.153 * sign, .026, .035), (.024, .054, .03), 'head', 9, 5)
        for i in range(5):
            p = c + (sign * (.071 + .016 * (i % 3)), .006 + .019 * i, .087 - .006 * i)
            d.pod('frogskin', p, (.016, .023, .013), 'head', 7, 4)
        # A soft web spans the long fingers, with each edge weighted to
        # its neighbouring ray. The thumb stays free to grip.
        rays, weights = [], []
        for digit in ('index', 'middle', 'ring', 'pinky'):
            bones = [f'{digit}_0{n}_{side}' for n in (1, 2, 3)]
            p = [st.H[b] for b in bones]
            tip = st.end(bones[2])
            d.pod('frogskin', tip, (.013, .014, .01), bones[2], 7, 4)
            rays.append(p)
            weights.extend(bones)
        d.web('pale', rays, weights)
        leg = 'calf_' + side
        p = st.H[leg]
        d.pod('frogskin', p + (.017 * sign, .041, -.090), (.062, .072, .141), leg, 11)
        # Dorsal ridges carry the shape down the back into the hips.
        path, groups = [], []
        for spine, height in [('spine_03', .83), ('spine_03', .32), ('spine_02', .67),
                              ('spine_02', .17), ('spine_01', .48)]:
            p, normal = st.at(spine, height, (.45 * sign, 1, 0), outside=True)
            path.append(p - normal * .009)
            groups.append(spine)
        d.rod('frogskin', path, [.044, .058, .052, .043, .015], groups, 9)


def sharkhead(d):
    st = d.st
    c = replace_head(st) + (0, .017, .009)
    st.hinge = c + (0., .007, -.067)
    # Countershaded head with a blunt wedge-shaped rostrum. The upper jaw
    # overhangs the lower one, leaving room for two arcs of broken teeth.
    muzzle(d, 'sharkskin', c, [
        (.182, .009, .055, .061, .071), (.136, .008, .098, .124, .102),
        (.054, .01, .134, .137, .127), (-.02, .014, .161, .118, .096),
        (-.093, .015, .153, .093, .045), (-.178, .015, .141, .074, .032),
        (-.253, .01, .115, .052, .023), (-.294, .011, .078, .032, .015),
        (-.316, .015, .016, .016, .011)])
    muzzle(d, 'belly_jaw', c, [
        (.107, -.068, .068, .045, .044), (.035, -.081, .134, .029, .087),
        (-.077, -.108, .141, .036, .064), (-.161, -.128, .106, .021, .039),
        (-.211, -.139, .055, .017, .02), (-.22, -.139, .019, .011, .011)], 14)
    d.pod('shade', c + (0, -.058, -.075), (.133, .123, .066), 'head', 13)
    for lower, count, rx, ry, at in ((False, 17, .134, .22, -.022), (True, 15, .112, .174, -.119)):
        arc = np.linspace(-1.41, 1.41, count)
        path = c + np.c_[rx * np.sin(arc), -.031 - ry * np.cos(arc), at - .027 * np.sin(arc)**2 * (-1 if lower else 1)]
        d.rod('gum_jaw' if lower else 'gum', path, .014, 'head', 6)
        for i, p in enumerate(path):
            h = (.051 if i % 2 else .036) * np.cos(arc[i] * .64)
            h *= .39 if i in (3, 10) else d.rng.uniform(.8, 1.09)
            end = p + (-.012 * np.sin(arc[i]) + d.rng.uniform(-.005, .005), .008, h * (1 if lower else -1))
            d.rod('enamel_jaw' if lower else 'enamel', [p, p * .48 + end * .52, end],
                  [.015, .009, .001], 'head', 5, flat=.56)
    for side in (-1, 1):
        # A low brow over a dark, lidless eye. Let the brow fold back
        # along the cheek, without a ring of sclera around the pupil.
        eye = c + (side * .135, -.133, .042)
        d.pod('shade', eye, (.016, .027, .017), 'head', 9, 5)
        d.pod('pupil', eye + (.007 * side, -.004, 0), (.015, .018, .015), 'head', 10, 6)
        def lid(points):
            return eye + np.array(points) * (side, 1, 1)
        d.rod('sharkskin', lid([(-.036, -.063, -.018), (-.011, -.029, .003), (.002, .008, .021),
                                 (.001, .042, .027), (-.023, .103, .031)]),
              [.009, .016, .016, .012, .004], 'head', 8)
        d.rod('sharkskin', lid([(-.007, -.035, -.013), (.007, .005, -.018), (.012, .059, -.007)]),
              [.009, .01, .007], 'head', 7)
        if side > 0:
            for i in range(2):
                d.rod('gum', lid([(-.069, -.022 + i * .027, .039), (-.019, -.004 + i * .027, .028),
                                  (.014, .014 + i * .027, .008), (.017, .024 + i * .027, -.015)]),
                      [.003, .005, .004, .001], 'head', 5)
        d.pod('shade', c + (.079 * side, -.285, .006), (.015, .018, .007), 'head', 7, 4)
        for i in range(4):
            p = c + (side * (.156 - i * .008), -.03 + i * .029, -.008)
            d.rod('shade', [p - .062 * Z - .02 * side * X, p, p + .032 * Y + .054 * Z - .03 * side * X],
                  [.002, .008, .003], 'head', 5)
            d.rod('sharkskin', [p - .069 * Z - .02 * side * X, p + .012 * Y, p + .041 * Y + .054 * Z - .03 * side * X],
                  [.008, .018, .006], 'head', 6)
    # Deeply embed the fin along the actual contour of the shirt.
    # Work in the plane of the spine so it also fits a stooping back.
    root, _ = st.at('spine_03', .38, (0, 1, 0), 'male_casualsuit02', outside=True)
    along = unit(st.H['neck_01'] - st.H['spine_03'])
    aft = unit(np.cross(along, X))
    rings = []
    for y, z, chord, width in ((-.086, .004, .122, .036), (.009, .004, .118, .031),
                                (.075, -.002, .077, .021), (.162, -.038, .046, .014),
                                (.218, -.081, .023, .008), (.262, -.139, .002, .002)):
        a = np.arange(10) * (.2 * np.pi)
        rings.append(root + np.outer(width * np.cos(a), X) + np.outer(z - chord * np.sin(a), along)
                     + np.outer(y + .12 * chord * np.sin(a), aft))
    d.loft('sharkskin', rings, 'spine_03')
    for side in (-1, 1):
        path = [root + along * z + aft * y + X * side * x for z, y, x in
                ((.134, -.038, .008), (.084, -.001, .021), (.035, .006, .03),
                 (-.033, .009, .029), (-.076, -.002, .025), (-.132, -.045, .008))]
        d.rod('gum', path, [.007, .017, .013, .021, .014, .005], 'spine_03', 6, grooves=.19)
