"""GAZ-53A, the flatbed truck of Gorky, about 1983.

Length 6.395 m, width 2.38 m (platform), height 2.22 m (cab), wheelbase 3.70 m, tracks 1.63 and 1.69 m, tyres 8.25-20, platform
inside 3.74 x 2.17 x 0.68 m (factory data). Photos of fire engines on this chassis (Wikimedia Commons) gave the face, the
hood, the wings and the cab; the inside and the underbody are estimates after the manual.

The cab and the front with the wings are two solids of horizontal sections; the hood is a loft along the truck.
"""
import math, random
from math import cos, sin, pi, tau
from mathutils import Matrix, Vector
from fleet_kit import frame, on, plan_ring, round_poly

AXLE, TYRE = 1.85, .47
FRONT_X, TWIN_X, TWIN = .815, .845, .125         # the twin tyres stand this far from their middle
LEFT, RIGHT = (-1, 0, 0), (1, 0, 0)
SIDES = (-1, 1)
WALL = .035
# height, half width, front, rear, radius of the front and of the rear corners
CAB = [(.840, .858, 1.460, .100, .14, .09), (.870, .870, 1.475, .088, .15, .10), (1.100, .880, 1.500, .080, .16, .10), (1.350, .880, 1.525, .080, .16, .10), (1.500, .870, 1.535, .080, .16, .10),
       (1.535, .860, 1.515, .080, .16, .10), (1.700, .832, 1.400, .085, .16, .10), (1.880, .798, 1.272, .092, .16, .10), (2.030, .768, 1.165, .100, .16, .10),
       (2.040, .788, 1.195, .078, .17, .12), (2.062, .790, 1.198, .076, .17, .12), (2.075, .780, 1.185, .088, .17, .12), (2.120, .745, 1.130, .130, .19, .15),
       (2.165, .670, 1.040, .205, .21, .18), (2.195, .560, .920, .315, .22, .20), (2.213, .400, .860, .380, .10, .10)]
NOSE = [(.700, .985, 2.395, 1.270, .17, .05), (.720, 1.005, 2.425, 1.268, .18, .05), (.800, 1.028, 2.455, 1.266, .20, .05), (.950, 1.040, 2.475, 1.265, .21, .05), (1.090, 1.040, 2.478, 1.265, .21, .05),
        (1.150, 1.033, 2.470, 1.266, .21, .05), (1.195, 1.012, 2.448, 1.268, .21, .05), (1.228, .975, 2.408, 1.272, .20, .05), (1.250, .920, 2.345, 1.280, .18, .05), (1.262, .840, 2.260, 1.290, .15, .05)]
WINDSHIELD = [(-.675, 1.560), (.675, 1.560), (.580, 2.000), (-.580, 2.000)]
DOOR = [(1.245, .880), (.345, .880), (.345, 2.020), (.900, 2.020), (1.245, 1.500)]
DOOR_GLASS = [(1.130, 1.545), (.415, 1.545), (.415, 1.970), (.865, 1.970)]
REAR_GLASS = [(-.56, 1.580), (.56, 1.580), (.56, 1.900), (-.56, 1.900)]
GRILLE = [(-.505, .800), (.505, .800), (.620, 1.140), (-.620, 1.140)]
HUB, COLUMN = Vector((-.42, 1.010, 1.475)), Vector((0, -.55, .835))
BED = (.020, -3.735, 1.085)        # the front and the rear of the platform, half width inside
FLOOR = 1.160


def cab_skin(k, mat, t, low=None, high=None):
    rows = [s for s in CAB if (low is None or s[0] > low + .01) and (high is None or s[0] < high)]
    rings = [plan_ring(s[0] - (t if s[0] > 2.07 else 0), *s[1:], bow=.08, t=t + (.020 if t > .02 and 2.035 < s[0] < 2.08 else 0)) for s in rows]
    if low is not None:
        rings.insert(0, plan_ring(low, *CAB[1][1:], bow=.08, t=t))
    return k.loft(None, mat, rings)


def arch(grow=0.0):
    r = .530 + grow
    return [(AXLE - r, .2)] + [(AXLE - r * cos(pi * i / 20), TYRE + .03 + r * sin(pi * i / 20)) for i in range(21)] + [(AXLE + r, .2)]


def groove(k, body, outer_skin, axis, poly, s, lo, hi, r=.04, w=.006):
    """A pressed line `w` wide along `poly`: what of the thin skin `outer_skin` lies between two outlines goes."""
    c = [sum(p[i] for p in poly) / len(poly) for i in (0, 1)]
    small = [(u - math.copysign(w, u - c[0]), v - math.copysign(w, v - c[1])) for u, v in poly]
    g = k.prism(None, None, round_poly(poly, r, 4), axis, s * lo, s * hi)
    k.cut(g, k.prism(None, None, round_poly(small, r, 4), axis, s * (lo - .1), s * (hi + .1)))
    k.cut(g, outer_skin, 'INTERSECT', keep=True)
    k.cut(body, g)


def cab(k):
    outer = cab_skin(k, 'paint', 0.0)
    tree = k.tree(outer)
    k.cut(outer, cab_skin(k, 'paint_in', WALL, low=.878, high=2.21))

    def opening(n, poly, axis, s, lo, hi, node='body', r=.06):
        ring = round_poly(poly, r, 5)
        k.cut(outer, k.prism(None, 'paint', ring, axis, s * lo, s * hi))
        k.pane(n, ring, axis, s, tree, inset=.014, seal=.030, bar=.018, seal_node=node, step=.24)
    opening(0, WINDSHIELD, 'y', 1, .9, 1.8, r=.09)
    opening(1, REAR_GLASS, 'y', -1, -.3, .1, r=.06)
    for s, node, n in ((-1, 'door_FL', 2), (1, 'door_FR', 3)):
        opening(n, DOOR_GLASS, 'x', s, .7, 1.0, node, .045)
    k.shells.append(k.copy(outer))
    band = cab_skin(k, None, -.012)
    k.cut(band, cab_skin(k, None, .006))
    for s, node in ((-1, 'door_FL'), (1, 'door_FR')):
        groove(k, outer, band, 'x', [(1.170, .945), (.410, .945), (.410, 1.420), (1.170, 1.420)], s, .6, 1.1)
        k.door_seal(tree, round_poly(DOOR, .035, 3), s)
        k.split_door(outer, k.prism(None, None, round_poly(DOOR, .035, 3), 'x', s * .735, s * 1.1), node)
        k.hinges[node] = (s * .850, DOOR[0][0], DOOR[0][1])
        door_trim(k, node, s, tree)
    k.give(outer, 'body')
    return tree


def door_trim(k, node, s, tree):
    front_, rear_ = DOOR[0][0], DOOR[1][0]
    for z in (.97, 1.40):
        p, n = on(tree, 'x', s, front_ - .01, z)
        k.cyl(node, 'paint', (p.x + s * .010, front_ + .004, z - .045), (p.x + s * .010, front_ + .004, z + .045), .016, seg=10)
    p, n = on(tree, 'x', s, rear_ + .075, 1.36)
    k.cyl(node, 'chrome', p - n * .006, p + n * .036, .018, seg=10)
    k.pipe(node, 'chrome', [p + n * .032, p + n * .042 + Vector((0, .035, 0)), p + n * .038 + Vector((0, .125, -.004))], .010, seg=6, bend=3)
    X = lambda z: .880 - WALL if z < 1.4 else .870 - WALL
    card = round_poly([(front_ - .10, .950), (rear_ + .07, .950), (rear_ + .07, 1.470), (front_ - .10, 1.470)], .04, 3)
    k.loft(node, 'vinyl_b', [[(s * (X(z) + d), y, z) for y, z in card] for d in (.006, -.014)], density=1.4)
    k.box(node, 'vinyl', (s * .775, rear_ + .16, 1.300), (s * .835, rear_ + .52, 1.345), bevel=.012, seg=2, density=1.5)
    k.cyl(node, 'steel', (s * .836, 1.02, 1.22), (s * .800, 1.02, 1.22), .014, seg=8)
    k.pipe(node, 'steel', [(s * .804, 1.02, 1.22), (s * .796, .955, 1.265)], .007, seg=6, bend=1)
    k.cyl(node, 'bakelite', (s * .800, .955, 1.265), (s * .765, .955, 1.265), .013, seg=8)
    k.pipe(node, 'chrome', [(s * .836, .56, 1.41), (s * .808, .56, 1.41), (s * .804, .67, 1.405)], .008, seg=6, bend=2, density=1.5)
    a, b = on(tree, 'x', s, .965, 1.53)[0], on(tree, 'x', s, .840, 1.985)[0]
    k.pipe(node, 'black', [a - Vector((s * .014, 0, 0)), on(tree, 'x', s, .965, 1.84)[0] - Vector((s * .014, 0, 0))], .009, seg=6, bend=1)
    # the mirror on its two long arms
    a, b = on(tree, 'x', s, 1.215, 1.50)[0], on(tree, 'x', s, .885, 1.995)[0]
    m = Vector((s * 1.130, 1.330, 1.780))
    k.pipe(node, 'black', [a - Vector((s * .008, 0, 0)), a + Vector((s * .03, .01, .01)), m + Vector((0, .03, -.13)), m + Vector((0, .03, .13)), b + Vector((s * .03, .01, .01)), b - Vector((s * .008, 0, 0))], .008, seg=6, bend=1)
    M = frame(m, (-s * .34, -1, 0))
    for mat, w, h, n0, n1 in (('black', .078, .135, -.032, .010), ('mirror', .068, .123, .004, .0135)):
        k.prism(node, mat, round_poly([(-w, -h), (w, -h), (w, h), (-w, h)], .03, 3), 'z', n0, n1, M=M, density=1.5)


def nose(k):
    """The front with the wings, the hood, the lamps, the grille, the bumper."""
    body = k.loft(None, 'paint', [plan_ring(*s, bow=.06) for s in NOSE])
    tree = k.tree(body)
    bay = k.loft(None, 'black', [plan_ring(z, *s[1:], bow=.06, t=.030) for z, s in [(.5, NOSE[0])] + [(s[0] - (.02 if s[0] > 1.2 else 0), s) for s in NOSE[1:-1]]])
    for s in SIDES:
        k.cut(bay, k.prism(None, None, arch(.028), 'x', s * .505, s * 1.3))
    k.cut(body, bay)
    for s in SIDES:
        k.cut(body, k.prism(None, 'black', arch(), 'x', s * .535, s * 1.3))
    k.cut(body, cab_skin(k, None, .012))
    k.cut(body, k.prism(None, 'black', round_poly(GRILLE, .05, 4), 'y', 2.2, 2.7))
    for i in range(4):
        x = -.285 + i * .190
        k.cut(body, k.prism(None, 'black', round_poly([(x - .075, 1.166), (x + .075, 1.166), (x + .075, 1.190), (x - .075, 1.190)], .011, 3), 'y', 2.30, 2.7))
    # the rolled lip of the wheel arch
    for s in SIDES:
        pts = [on(tree, 'x', s, y, z)[0] - Vector((s * .004, 0, 0)) for y, z in arch(.004)[1:-1] if z > .71]
        k.pipe('body', 'paint', [Vector((pts[0].x, pts[0].y, .705))] + pts + [Vector((pts[-1].x, pts[-1].y, .705))], .011, seg=6, bend=1)
    k.give(body, 'body')

    hood = []
    for y, w, zc, ze in ((1.400, .612, 1.543, 1.478), (1.600, .605, 1.535, 1.470), (1.800, .596, 1.522, 1.456), (2.000, .584, 1.498, 1.432), (2.200, .566, 1.457, 1.392),
                         (2.320, .548, 1.415, 1.352), (2.400, .528, 1.364, 1.315), (2.440, .508, 1.325, 1.298), (2.456, .485, 1.290, 1.282)):
        top = []
        for i in range(17):
            u = 1 - 2 * i / 16
            field = .010 * (1 - min(1, max(0, (abs(u) - .36) / .10)))
            top.append((u * w, y, ze + (zc - ze) * (1 - abs(u) ** 2.4) + field * min(1, (2.47 - y) / .2)))
        low = min(ze - .03, 1.285)
        hood.append([(w + .012, y, low - .022), (w + .030, y, low), (w + .026, y, ze - .022)] + top + [(-w - .026, y, ze - .022), (-w - .030, y, low), (-w - .012, y, low - .022)])
    hood = k.loft(None, 'paint', hood, sharp=math.radians(50))
    k.cut(hood, cab_skin(k, None, .012))
    k.shells.append(k.copy(hood))
    k.give(hood, 'body')
    k.text('body', 'chrome', 'ГАЗ', frame((0, 2.449, 1.302), (0, .95, .42), LEFT), .060, .006, bold=True, density=2)
    for s in SIDES:
        k.text('body', 'chrome', 'ГАЗ-53А', frame((s * .6355, 1.72, 1.375), (s, 0, .04), (0, s, 0)), .060, .004, bold=True, density=1.6)

    # the grille: upright bars in the sunken field, dark behind
    k.box('body', 'black', (-.66, 2.300, .76), (.66, 2.315, 1.17))
    for i in range(14):
        x = -.5525 + i * .085
        top = 1.139
        low = .801 if abs(x) < .495 else .801 + (abs(x) - .495) / .115 * .34
        if low < top - .05:
            y = on(tree, 'y', 1, x, .97)[0].y
            k.prism('body', 'white', [(x - .024, y - .055), (x + .024, y - .055), (x + .017, y - .012), (x - .017, y - .012)], 'z', low - .030, top + .020)
    k.pipe('body', 'paint', [on(tree, 'y', 1, x, z)[0] for x, z in round_poly([(u * 1.022, v + (.010 if v > 1 else -.010)) for u, v in GRILLE], .05, 4)], .013, seg=8, bend=1, closed=True)
    for s in SIDES:
        c = on(tree, 'y', 1, s * .795, .985)[0] + Vector((0, .006, 0))
        n = Vector((s * .06, 1, 0))
        k.lathe('body', 'seal', [(.132, -.06), (.130, .010), (.120, .026), (.108, .024), (.104, -.06)], c, n, 28, closed=True)
        k.lathe('body', 'chrome', [(.109, .004), (.107, .026), (.097, .029), (.096, .004)], c, n, 28, closed=True, density=1.5)
        k.lathe('body', 'bulb', [(0, -.030), (.098, -.030), (.098, .010), (0, .002)], c, n, 20)
        k.lathe('lamp_front', 'lamp_front', [(.098, .008), (.096, .018), (.068, .033), (.034, .040), (0, .042)], c, n, 24)
        c = on(tree, 'y', 1, s * .780, 1.160)[0]
        n = Vector((0, 1, .10))
        k.lathe('body', 'seal', [(.052, -.03), (.051, .008), (.043, .012), (.041, -.03)], c, n, 18, closed=True)
        k.lathe('lamp_front', 'lamp_white', [(.0425, -.01), (.041, .010), (.022, .026), (0, .029)], c, n, 16)
        p = on(tree, 'x', s, 2.20, 1.115)[0]
        k.lathe('body', 'black', [(.040, -.01), (.039, .006), (0, .006)], p, (s, 0, 0), 14)
        k.lathe('lamp_front', 'amber', [(.034, .003), (.032, .020), (.016, .032), (0, .034)], p, (s, 0, 0), 14)
    # the bumper: a white channel with two hooks
    bar = [(-1.09, 2.545), (-1.02, 2.610), (-.80, 2.645), (.80, 2.645), (1.02, 2.610), (1.09, 2.545)]
    k.loft('body', 'white', [[(x, y - d, z) for d, z in ((0, .505), (0, .675), (.018, .685), (.055, .685), (.055, .667), (.020, .660), (.020, .520), (.055, .513), (.055, .495), (.018, .495))] for x, y in bar])
    for s in SIDES:
        k.box('body', 'grey', (s * .385, 2.20, .600), (s * .455, 2.630, .655))
        k.pipe('body', 'iron', [(s * .40, 2.640, .690), (s * .40, 2.690, .740), (s * .40, 2.735, .715), (s * .40, 2.720, .665)], .015, seg=8, bend=3)
        k.box('body', 'iron', (s * .37, 2.58, .676), (s * .43, 2.655, .700))
    k.box('body', 'black', (-.24, 2.640, .530), (.24, 2.652, .650))
    k.plate((0, 2.666, .590), (0, 1, 0), '45-17 ЛАТ')
    return tree


def outside(k, tree):
    """What is on the cab: the wipers, the marker lamps, the running boards."""
    for x, x1 in ((-.40, -.10), (.22, .50)):
        a, b = on(tree, 'y', 1, x, 1.535)[0], on(tree, 'y', 1, x1, 1.70)[0]
        k.cyl('body', 'black', a - Vector((0, .010, 0)), a + Vector((0, .026, .014)), .016, seg=8)
        k.pipe('body', 'black', [a + Vector((0, .020, .012)), b + Vector((0, .020, .012))], .005, seg=5, bend=1)
        u, v = on(tree, 'y', 1, x1 - .15, 1.62)[0], on(tree, 'y', 1, x1 + .11, 1.79)[0]
        k.pipe('body', 'seal', [u + Vector((0, .004, .003)), v + Vector((0, .004, .003))], .007, seg=4, bend=1)
    for s in SIDES:
        k.box('body', 'paint', (s * .560, .16, .655), (s * 1.000, 1.285, .690), bevel=.012, seg=2)
        for i in range(7):
            k.box('body', 'grey', (s * .875, .22 + i * .14, .687), (s * .965, .29 + i * .14, .694))
        k.box('body', 'paint', (s * .835, .16, .685), (s * .858, 1.270, .850))
        for y in (.30, 1.05):
            k.box('body', 'grey', (s * .42, y - .025, .610), (s * .94, y + .025, .658))


def wheels(k):
    tyre_ = [(.258, -.070), (.300, -.094), (.370, -.110), (.425, -.108), (.452, -.094), (.458, -.060), (.459, 0), (.458, .060), (.452, .094), (.425, .108), (.370, .110), (.300, .094), (.258, .070)]

    def tyre(x, y):
        out = [k.lathe(None, 'rubber', tyre_, (x, y, TYRE), LEFT, 44, closed=True)]
        for s in SIDES:
            for i in range(20):
                a = tau * (i + (.5 if s > 0 else 0)) / 20
                rows = []
                for dx, lead, r in ((.008, 0, .4705), (.070, .030, .4695), (.104, .036, .436)):
                    rows.append([(x + s * dx, y + (r + dr) * sin(a + lead + da), TYRE + (r + dr) * cos(a + lead + da)) for da, dr in ((-.100, -.020), (-.092, 0), (.092, 0), (.100, -.020))])
                out.append(k.loft(None, 'rubber', rows))
        return out

    def disc(x, y, dish, mid, hole, nut):
        out = [k.lathe(None, 'grey', dish, (x, y, TYRE), LEFT, 36)]
        for i in range(6):
            a = tau * i / 6
            at = lambda r, d, da=0: Vector((x - d, y + r * cos(a + da), TYRE + r * sin(a + da)))
            out.append(k.prism(None, 'black', round_poly([(-.046, -.026), (.046, -.026), (.046, .026), (-.046, .026)], .022, 3), 'z', -.03, .004, M=frame(at(hole[0], hole[1]), LEFT, (0, -sin(a), cos(a)))))
            out.append(k.cyl(None, 'steel', at(nut[0], nut[1], pi / 6), at(nut[0], nut[1] + .034, pi / 6), .018, seg=6))
        out.append(k.lathe(None, 'iron', mid, (x, y, TYRE), LEFT, 16))
        return out
    # front: the disc is domed out; behind: the twin discs are deep, the long hub stands in them
    f = (-FRONT_X, AXLE, TYRE)
    dish = [(0, -.03), (.220, -.04), (.258, -.078), (.276, -.080), (.278, .080), (.262, .086), (.250, .060), (.232, .016), (.200, .030), (.150, .066), (.110, .070), (0, .070)]
    k.wheel([('FL', f), ('FR', (FRONT_X, AXLE, TYRE))], f, dict(tyre=tyre(f[0], AXLE), rim=disc(f[0], AXLE, dish, [(0, .06), (.070, .066), (.066, .118), (.050, .132), (0, .134)], (.196, .034), (.120, .064))))
    r = (-TWIN_X, -AXLE, TYRE)
    dish = [(0, -.230), (.240, -.225), (.262, -.225), (.276, -.215), (.278, .215), (.262, .222), (.250, .190), (.232, .120), (.205, .085), (.150, .060), (.110, .058), (0, .058)]
    k.wheel([('RL', r), ('RR', (TWIN_X, -AXLE, TYRE))], r, dict(tyre=tyre(r[0] - TWIN, -AXLE) + tyre(r[0] + TWIN, -AXLE),
            rim=disc(r[0], -AXLE, dish, [(0, .05), (.088, .054), (.084, .120), (.070, .190), (.052, .202), (0, .204)], (.190, .081), (.120, .050))))


def chassis(k):
    u = dict(density=.45)
    channel = lambda s, x: [(s * x, .635), (s * (x + .065), .635), (s * (x + .065), .650), (s * (x + .010), .650), (s * (x + .010), .825), (s * (x + .065), .825), (s * (x + .065), .840), (s * x, .840)]
    for s in SIDES:
        k.prism('body', 'grey', channel(-s, -.445), 'y', -3.60, 2.30, **u)
        for y, h, half in ((AXLE, .500, .58), (-AXLE, .560, .68)):
            x = s * (.410 if y > 0 else .445)
            leaf = [(x, y + half, .600), (x, y + half * .5, h + .015), (x, y, h - .015), (x, y - half * .5, h + .015), (x, y - half, .600)]
            k.pipe('body', 'iron', leaf, 0, seg=4, bend=3, flat=(.045 if y < 0 else .035, .052), **u)
            k.box('body', 'iron', (x - .055, y - .07, h - .095), (x + .055, y + .07, h + .045), **u)
            for e in (half, -half):
                k.box('body', 'iron', (x - .045, y + e - .035, .570), (x + .045, y + e + .035, .700), **u)
    for y in (2.20, 1.20, -.10, -1.00, -2.70, -3.55):
        k.box('body', 'grey', (-.420, y - .045, .655), (.420, y + .045, .820), **u)
    k.pipe('body', 'iron', [(-.66, AXLE, .47), (-.50, AXLE, .40), (0, AXLE, .385), (.50, AXLE, .40), (.66, AXLE, .47)], 0, seg=4, bend=3, flat=(.060, .050), **u)
    k.pipe('body', 'iron', [(-.62, AXLE - .18, .40), (.62, AXLE - .18, .40)], .018, seg=6, bend=1, **u)
    k.cyl('body', 'iron', (-.60, -AXLE, TYRE), (.60, -AXLE, TYRE), .075, seg=12, **u)
    k.lathe('body', 'iron', [(0, -.22), (.10, -.20), (.185, -.09), (.205, 0), (.185, .09), (.10, .20), (0, .22)], (0, -AXLE, TYRE), RIGHT, 16, **u)
    k.cyl('body', 'iron', (0, -AXLE + .15, TYRE), (0, -AXLE + .32, TYRE + .02), .07, .05, seg=10, **u)
    k.cyl('body', 'iron', (0, -1.55, .495), (0, -.12, .60), .038, seg=10, **u)
    k.cyl('body', 'iron', (0, -.08, .60), (0, 1.00, .66), .038, seg=10, **u)
    k.box('body', 'iron', (-.15, .62, .50), (.15, 1.24, .84), bevel=.05, seg=1, **u)
    k.box('body', 'iron', (-.24, 1.24, .46), (.24, 1.40, .86), bevel=.06, seg=1, **u)
    k.box('body', 'iron', (-.19, 1.38, .48), (.19, 2.08, .76), bevel=.05, seg=1, **u)
    k.box('body', 'iron', (-.30, 1.42, .74), (.30, 2.06, 1.13), bevel=.06, seg=1, **u)
    k.box('body', 'black', (-.40, 2.14, .72), (.40, 2.20, 1.20), **u)
    # the tank on the left, the battery on the right, the spare wheel, the exhaust
    k.prism('body', 'grey', round_poly([(-1.02, .500), (-.56, .500), (-.56, .900), (-1.02, .900)], .09, 4), 'y', -.28, -1.02, density=.7)
    for y in (-.42, -.88):
        k.pipe('body', 'iron', [(-.550, y, .86), (-.555, y, .915), (-.95, y, .908), (-1.026, y, .84), (-1.026, y, .56), (-.95, y, .494), (-.58, y, .494)], 0, seg=4, bend=1, flat=(.008, .024), density=.7)
    k.cyl('body', 'iron', (-.92, -.36, .89), (-.92, -.36, .945), .045, seg=12)
    k.box('body', 'grey', (-.57, -.95, .66), (-.43, -.35, .74), **u)
    k.box('body', 'grey', (.54, -.18, .520), (.98, -.56, .820), bevel=.015, seg=1, density=.7)
    k.box('body', 'grey', (.43, -.45, .66), (.56, -.30, .76), **u)
    k.lathe('body', 'rubber', [(.27, -.09), (.37, -.108), (.45, -.095), (.463, 0), (.45, .095), (.37, .108), (.27, .09)], (.42, -2.98, .54), (0, 0, 1), 28, closed=True, **u)
    k.lathe('body', 'grey', [(0, -.02), (.20, -.03), (.275, -.085), (.275, .085), (.20, .03), (0, .02)], (.42, -2.98, .54), (0, 0, 1), 20, **u)
    k.box('body', 'iron', (.38, -2.66, .630), (.46, -3.40, .660), **u)
    k.cyl('body', 'iron', (.42, -2.98, .52), (.42, -2.98, .68), .03, seg=8, **u)
    k.pipe('body', 'rusty', [(.28, 1.55, .66), (.34, 1.35, .50), (.34, .80, .50)], .028, seg=8, bend=4, **u)
    k.cyl('body', 'rusty', (.34, .82, .50), (.34, .10, .50), .085, seg=14, bevel=.015, **u)
    k.pipe('body', 'rusty', [(.34, .12, .50), (.36, -.20, .50), (.60, -.75, .44), (1.04, -.86, .42)], .028, seg=8, bend=4, **u)
    for s in SIDES:
        k.box('body', 'iron', (s * .30, .40, .57), (s * .44, .46, .64), **u)


def board(k, lo, hi, rnd, mat='wood'):
    """A plank: a little off its place, so that the light finds its edges."""
    d = [rnd.uniform(-.0025, .0025) for _ in range(3)]
    k.box('body', mat, [a + b for a, b in zip(lo, d)], [a + b for a, b in zip(hi, d)], density=.8)


def platform(k):
    rnd = random.Random(53)
    f, r, w = BED
    for s in SIDES:
        k.box('body', 'wood', (s * .385, r + .05, .836), (s * .475, f - .03, .985), density=.6)
    for i in range(8):
        y = f - .12 - i * (f - r - .24) / 7
        k.box('body', 'wood_x', (-w - .03, y - .040, .980), (w + .03, y + .040, 1.085), density=.6)
    k.box('body', 'black', (-w - .005, r + .03, 1.080), (w + .005, f - .01, 1.122), density=.5)
    n = 14
    for i in range(n):
        x0 = -w + i * 2 * w / n
        board(k, (x0 + .003, r + .035, 1.116), (x0 + 2 * w / n - .003, f - .012, FLOOR), rnd)
    top = FLOOR + .62
    for s in SIDES:                     # the drop sides: 4 boards, 2 pieces long
        for j in range(4):
            z = FLOOR - .055 + j * .168
            for y0, y1 in ((f - .01, (f + r) / 2 + .004), ((f + r) / 2 - .004, r + .01)):
                board(k, (s * (w + .004), y1, z), (s * (w + .036), y0, z + .162), rnd)
        for i in range(7):
            y = f - .16 - i * (f - r - .32) / 6
            k.box('body', 'paint', (s * (w + .024), y - .028, FLOOR - .10), (s * (w + .046), y + .028, top - .01))
            k.cyl('body', 'iron', (s * (w + .046), y - .04, FLOOR - .075), (s * (w + .046), y + .04, FLOOR - .075), .016, seg=8)
        k.box('body', 'paint', (s * (w - .002), r + .012, top - .012), (s * (w + .042), f - .012, top + .008))
        for y in (f - .005, (f + r) / 2, r + .005):
            k.box('body', 'paint', (s * (w - .010), y - .03, FLOOR - .17), (s * (w + .052), y + .03, top + .014))
        for y in (f - .10, r + .10):        # latches
            k.pipe('body', 'iron', [(s * (w + .05), y, top - .12), (s * (w + .075), y, top - .14), (s * (w + .075), y, top - .30)], .009, seg=6, bend=1)
    for y, d, high in ((f - .018, 1, 1), (r + .018, -1, 0)):
        for j in range(4):
            z = FLOOR - .055 + j * .168
            board(k, (-w + .012, y - .016, z), (w - .012, y + .016, z + .162), rnd, 'wood_x')
        for x in (-.85, -.30, .30, .85):
            k.box('body', 'paint', (x - .028, y + d * .006, FLOOR - .10), (x + .028, y + d * .027, top - .01))
            if not high:
                k.cyl('body', 'iron', (x - .04, y + d * .027, FLOOR - .075), (x + .04, y + d * .027, FLOOR - .075), .016, seg=8)
        k.box('body', 'paint', (-w + .012, y - .022, top - .010), (w - .012, y + .022, top + .006))
    # the guard behind the cab window
    for x in (-.95, -.32, .32, .95):
        k.box('body', 'paint', (x - .022, f - .042, top - .02), (x + .022, f - .004, 2.050))
    for z in (1.875, 1.965):
        board(k, (-1.0, f - .068, z), (1.0, f - .038, z + .070), rnd, 'wood_x')
    # the benches on the sides
    for s in SIDES:
        for x in (.690, .815, .940):
            board(k, (s * x, -3.10, 1.555), (s * (x + .118), -.62, 1.590), rnd)
        for y in (-.80, -1.85, -2.92):
            k.box('body', 'wood', (s * .700, y - .035, FLOOR - .004), (s * .760, y + .035, 1.560))
            k.box('body', 'wood', (s * .700, y - .030, 1.500), (s * 1.086, y + .030, 1.558))
    # what is left on the floor: a canister, a spade, a sack
    k.box('body', 'canvas', (-.30, -.13, FLOOR - .003), (-.13, -.44, FLOOR + .42), bevel=.03, seg=2)
    k.pipe('body', 'canvas', [(-.215, -.20, FLOOR + .41), (-.215, -.22, FLOOR + .46), (-.215, -.34, FLOOR + .46), (-.215, -.36, FLOOR + .41)], .011, seg=6, bend=1)
    sack = [[(.22 + .24 * f_ * cos(a) + .03 * sin(3 * a), -.33 + .17 * f_ * sin(a) + .02 * cos(2 * a), z) for a in [tau * i / 14 for i in range(14)]] for z, f_ in ((FLOOR - .004, .86), (FLOOR + .08, 1.06), (FLOOR + .24, 1.0), (FLOOR + .36, .78), (FLOOR + .42, .42), (FLOOR + .47, .30), (FLOOR + .50, .40))]
    k.loft('body', 'cloth', sack)
    k.cyl('body', 'wood', (.52, -.30, FLOOR + .022), (.44, -1.50, FLOOR + .022), .018, seg=8)
    k.loft('body', 'steel', [[(.44 + a * .11, -1.47 - b, FLOOR + c) for a, b, c in ((-1, 0, .020), (1, 0, .020), (1, .0, .012), (-1, 0, .012))], [(.42 + a * .11, -1.68 - b, FLOOR + c) for a, b, c in ((-1, 0, .010), (1, 0, .010), (1, .0, .002), (-1, 0, .002))]])
    # mud guards, lamps, the number, the hook
    for s in SIDES:
        k.pipe('body', 'grey', [(s * TWIN_X, -AXLE + .62, .74), (s * TWIN_X, -AXLE + .40, .985), (s * TWIN_X, -AXLE, 1.035), (s * TWIN_X, -AXLE - .40, .985), (s * TWIN_X, -AXLE - .64, .72)], 0, seg=4, bend=3, flat=(.006, .330), density=.6)
        k.box('body', 'rubber', (s * .610, -AXLE - .655, .30), (s * 1.075, -AXLE - .643, .76), density=.6)
        x = s * .86
        k.box('body', 'black', (x - .14, r + .10, .870), (x + .14, r + .055, .985))
        k.box('body', 'grey', (x - .03, r + .08, .960), (x + .03, r + .11, 1.09))
        k.prism('lamp_rear', 'lamp_rear', round_poly([(x - .128, .882), (x + .020, .882), (x + .020, .973), (x - .128, .973)], .012, 3), 'y', r + .060, r + .034)
        k.prism('lamp_rear', 'amber', round_poly([(x + .028, .882), (x + .128, .882), (x + .128, .973), (x + .028, .973)], .012, 3), 'y', r + .060, r + .036)
    k.box('body', 'black', (-.60, r + .09, .880), (-.08, r + .036, 1.000))
    k.box('body', 'grey', (-.37, r + .09, .99), (-.31, r + .115, 1.09))
    k.plate((-.34, r + .026, .940), (0, -1, 0), '45-17 ЛАТ')
    k.cyl('body', 'iron', (0, -3.58, .735), (0, -3.72, .735), .055, seg=12)
    k.pipe('body', 'iron', [(0, -3.70, .735), (0, -3.80, .72), (0, -3.83, .775), (0, -3.77, .80)], .020, seg=8, bend=3)


def cabin(k, tree):
    k.box('body', 'mat', (-.825, .125, .868), (.825, 1.20, .892), density=1.2)
    k.loft('body', 'mat', [[(x, y, z) for y, z in ((1.19, .870), (1.425, 1.040), (1.425, 1.065), (1.19, .892))] for x in (-.700, .700)], density=1.2)
    tunnel = round_poly([(-.19, .86), (.19, .86), (.14, 1.010), (-.14, 1.010)], [0, 0, .05, .05], 4)
    k.prism('body', 'mat', tunnel, 'y', .60, 1.40, density=1.2)
    # the dash: sheet metal with an oval field in front of the driver
    dash = [(1.465, 1.535), (1.285, 1.530), (1.235, 1.512), (1.215, 1.475), (1.225, 1.290), (1.260, 1.262), (1.440, 1.262)]
    k.prism('body', 'paint_in', dash, 'x', -.715, .715, density=1.7)
    k.prism('body', 'paint_in', round_poly([(1.20, 1.285), (1.44, 1.285), (1.44, 1.52), (1.24, 1.52)], .03, 3), 'x', -.832, .832, density=1.7)
    M = frame((-.42, 1.208, 1.415), (0, -.95, .31))
    oval = round_poly([(-.215, -.078), (.215, -.078), (.215, .078), (-.215, .078)], .070, 6)
    k.prism('body', 'paint_in', [(u * 1.07, v * 1.12) for u, v in oval], 'z', -.060, .012, M=M, density=2, bevel=.008)
    k.prism('body', 'black', oval, 'z', -.040, .0155, M=M, density=2)
    D = lambda u, v: M @ Matrix.Translation((u, v, .016))
    k.dial(D(-.062, 0), .056, 0, 'км/ч', 0, 120, 20, needle='needle_speed')
    k.dial(D(.060, 0), .046, 1, '×1000', 0, 4000, 1000, needle='needle_tach', divide=1000, red=(3200, 4000))
    k.dial(D(-.160, .032), .024, 2, 'А', -30, 30, 30, still=.55, sweep=(-1.0, 1.0), minor=3)
    k.dial(D(-.160, -.032), .024, 3, 'масло', 0, 6, 2, still=.5, sweep=(-1.1, 1.1))
    k.dial(D(.150, .032), .024, 4, '°C', 40, 120, 40, still=.5, sweep=(-1.1, 1.1))
    k.dial(D(.150, -.032), .024, 5, 'бензин', 0, 1, .5, still=.4, sweep=(-1.1, 1.1))
    P = frame((0, 1.219, 1.395), (0, -1, .05))
    for x, mat in ((-.135, 'chrome'), (-.080, 'bakelite'), (-.025, 'bakelite'), (.030, 'chrome'), (.085, 'bakelite')):
        k.cyl('body', 'chrome', P @ Vector((x, .02, -.006)), P @ Vector((x, .02, .008)), .014, seg=10, density=2)
        k.cyl('body', mat, P @ Vector((x, .02, .006)), P @ Vector((x, .02, .032)), .009, .012, seg=10, density=2)
    k.box('body', 'chrome', (-.06, -.075, -.01), (.06, -.035, .012), M=P, density=2)
    G = frame((.46, 1.219, 1.395), (0, -1, .05))
    k.prism('body', 'paint_in', round_poly([(-.18, -.075), (.18, -.075), (.18, .075), (-.18, .075)], .02, 3), 'z', -.02, .008, M=G, density=1.7)
    k.cyl('body', 'chrome', G @ Vector((0, .045, 0)), G @ Vector((0, .045, .022)), .012, seg=10, density=2)
    k.box('body', 'grey', (.10, 1.20, 1.050), (.52, 1.43, 1.280), bevel=.025, seg=2, density=1.3)
    for i in range(5):
        k.box('body', 'black', (.15, 1.191, 1.085 + i * .034), (.47, 1.204, 1.099 + i * .034), density=1.4)

    W = frame(HUB, COLUMN)
    ring = [W @ Vector((.222 * cos(tau * i / 36), .222 * sin(tau * i / 36), 0)) for i in range(36)]
    k.pipe('steering', 'bakelite', ring, .0120, seg=8, bend=1, closed=True, density=2.5)
    for a in (0, 180, 270):
        d = Vector((cos(math.radians(a)), sin(math.radians(a)), 0))
        k.pipe('steering', 'bakelite', [W @ (d * .02 + Vector((0, 0, -.034))), W @ (d * .13 + Vector((0, 0, -.026))), W @ (d * .220)], .010, seg=6, bend=2, density=2)
    k.lathe('steering', 'bakelite', [(0, -.056), (.034, -.056), (.046, -.020), (.034, -.006), (0, -.004)], HUB, COLUMN, 16, density=2)
    k.lathe('steering', 'chrome', [(0, -.010), (.022, -.010), (.020, .001), (0, .004)], HUB, COLUMN, 14, density=2)
    k.origin['steering'], k.axis['steering'] = HUB, COLUMN
    foot = HUB - COLUMN * .58
    k.cyl('body', 'black', HUB - COLUMN * .050, foot, .024, seg=12, density=1.3)
    k.cyl('body', 'black', HUB - COLUMN * .080, HUB - COLUMN * .18, .034, seg=12, density=1.6)
    a = HUB - COLUMN * .115
    k.pipe('body', 'black', [a + Vector((-.03, 0, 0)), a + Vector((-.10, .02, .03)), a + Vector((-.17, .01, .04))], .005, seg=6, bend=2, density=2)
    for x, w in ((-.56, .036), (-.34, .036), (-.245, .022)):
        k.pipe('body', 'black', [(x, 1.395, 1.03), (x, 1.345, 1.08), (x, 1.300, 1.125)], .010, seg=6, bend=2)
        k.box('body', 'rubber', (-w, -.045, -.006), (w, .045, .010), M=frame((x, 1.292, 1.135), (0, -.8, .6)), density=1.5)
    k.pipe('body', 'steel', [(0, 1.05, 1.000), (-.02, 1.00, 1.18), (-.05, .84, 1.36)], .009, seg=6, bend=4, density=1.5)
    k.lathe('body', 'bakelite', [(0, -.024), (.018, -.017), (.024, 0), (.018, .017), (0, .024)], (-.05, .84, 1.37), (0, 0, 1), 12, density=2)
    k.lathe('body', 'seal', [(.062, -.01), (.05, .02), (.022, .06), (0, .064)], (0, 1.05, 1.005), (0, -.2, 1), 12)
    k.pipe('body', 'black', [(.15, 1.00, .890), (.15, .96, 1.05), (.15, .84, 1.14)], .012, seg=6, bend=3)

    # one bench over the whole width, its back leans on the wall
    bulge = lambda a, b, c, d, r: round_poly([(a, b), (c, b), (c, d), (a, d)], r, 4)
    k.box('body', 'black', (-.700, .22, .885), (.700, .72, 1.060))
    rows = [(1.045, .97, .0), (1.060, 1, 0), (1.130, 1, 0), (1.152, .985, 0), (1.160, .94, 0)]
    k.loft('body', 'vinyl', [[(x * f_, .495 + (y - .495) * f_, z) for x, y in bulge(-.720, .215, .720, .775, .06)] for z, f_, _ in rows], density=1.8)
    B = frame((0, .285, 1.400), (0, 1, .20))
    k.loft('body', 'vinyl', [[B @ Vector((x * f_, y * f_, z)) for x, y in bulge(-.720, -.250, .720, .235, .06)] for z, f_ in ((-.070, .97), (-.055, 1), (.045, 1), (.062, .985), (.070, .94))], density=1.8)
    for i in range(11):
        x = -.60 + i * .12
        k.box('body', 'vinyl', (x - .004, -.19, .062), (x + .004, .17, .0745), M=B, density=1.8)
        k.box('body', 'vinyl', (x - .004, .30, 1.150), (x + .004, .73, 1.1645), density=1.8)
    # the lining of the roof and the back wall, visors, the mirror
    k.box('body', 'vinyl_b', (-.66, .105, 1.10), (.66, .135, 1.50), density=.8)
    for s in SIDES:
        k.prism('body', 'vinyl_b', round_poly([(s * .34 - .20, -.060), (s * .34 + .20, -.060), (s * .34 + .20, .060), (s * .34 - .20, .060)], .025, 3), 'z', -.008, .008, M=frame((0, 1.055, 1.972), (0, -.55, .83)), density=1.3)
        k.cyl('body', 'steel', (s * .34 - .20, 1.090, 2.010), (s * .34 + .20, 1.090, 2.010), .006, seg=6)
    M = frame((0, 1.090, 1.935), (-.25, -1, -.12))
    k.prism('body', 'black', round_poly([(-.10, -.030), (.10, -.030), (.10, .030), (-.10, .030)], .015, 3), 'z', -.018, .004, M=M, density=1.6)
    k.prism('body', 'mirror', round_poly([(-.093, -.023), (.093, -.023), (.093, .023), (-.093, .023)], .012, 3), 'z', 0, .0075, M=M, density=1.6)
    k.cyl('body', 'black', (0, 1.100, 1.940), (0, 1.130, 2.055), .007, seg=6)


def build(Kit):
    k = Kit('gaz53', coat='4f86a8', mud=.90, seed=5, rust=.018)
    tree = cab(k)
    nose(k)
    outside(k, tree)
    wheels(k)
    chassis(k)
    platform(k)
    cabin(k, tree)
    f, r, w = BED
    solid = lambda lo, hi: k.shells.append(k.box(None, None, lo, hi))
    k.shells.append(k.loft(None, None, [plan_ring(*s, bow=.06) for s in NOSE]))
    for s in SIDES:
        k.cut(k.shells[-1], k.prism(None, None, arch(), 'x', s * .535, s * 1.3))
        solid((s * w, r, FLOOR - .06), (s * (w + .04), f, FLOOR + .62))
    solid((-w - .02, r + .03, 1.08), (w + .02, f - .03, FLOOR))
    for y in (f, r):
        solid((-w + .01, y - .02, FLOOR - .03), (w - .01, y + .02, FLOOR + .61))
    solid((-.45, -3.60, .63), (.45, 1.20, .84))
    solid((-.31, 1.38, .48), (.31, 2.10, 1.10))
    solid((-1.02, -1.02, .50), (-.56, -.28, .90))
    seats = [(-.42, .52, 1.160), (.44, .52, 1.160), (-.86, -1.30, 1.590), (-.86, -2.50, 1.590), (.86, -1.30, 1.590), (.86, -2.50, 1.590)]
    for i, p in enumerate(seats):
        k.empties[f'seat_{i}'] = p
        k.empties[f'eye_{i}'] = Vector(p) + Vector((0, .05 if i == 0 else 0, .62))
        if i > 1:
            k.empties[f'exit_{i}'] = (math.copysign(1.65, p[0]), p[1], .05)
    k.empties.update(lean_1=(1.03, .56, 1.84), exit_L=(-1.50, .75, .05), exit_R=(1.50, .75, .05), light_front=(0, 9.5, 1.0), engine=(0, 1.75, 1.13), fuel=(-.79, -.65, .70), exhaust=(1.06, -.86, .42))
    return k
