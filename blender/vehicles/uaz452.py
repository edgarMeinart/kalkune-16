"""UAZ-452, the loaf-shaped van of Ulyanovsk, the version with side windows, about 1984.

Length 4.36 m, width 1.94 m, height 2.09 m, wheelbase 2.30 m, track 1.445 m, tyres 8.40-15 (factory data). Photos of cars of
Wikimedia Commons gave the outlines and the places of the parts; the inside and the underbody are estimates after the manual.

The body is one solid: horizontal sections (`SECTIONS`), less the inside, the windows and the wheel arches.
"""
import math
from math import cos, sin, pi, tau
from mathutils import Matrix, Vector
from fleet_kit import frame, on, plan_ring, round_poly

AXLE, TRACK, TYRE = 1.15, 0.7225, 0.385
FLOOR = 0.66
WALL = 0.035
LEFT, RIGHT = (-1, 0, 0), (1, 0, 0)
SIDES = (-1, 1)
# height, half width, front, rear, radius of the front and of the rear corners
SECTIONS = [(0.600, .945, 2.000, -2.105, .25, .11), (0.630, .957, 2.025, -2.120, .25, .11), (0.780, .965, 2.080, -2.130, .26, .11), (0.950, .970, 2.105, -2.132, .27, .11),
            (1.120, .970, 2.084, -2.130, .27, .11), (1.245, .968, 2.038, -2.125, .26, .11), (1.262, .974, 2.034, -2.131, .26, .11), (1.280, .974, 2.024, -2.131, .26, .11),
            (1.297, .962, 2.008, -2.120, .26, .11), (1.450, .945, 1.934, -2.108, .26, .11), (1.650, .922, 1.840, -2.092, .25, .11), (1.865, .898, 1.722, -2.075, .25, .11),
            (1.880, .925, 1.782, -2.105, .26, .13), (1.912, .932, 1.792, -2.112, .26, .13), (1.926, .922, 1.778, -2.102, .26, .13), (1.965, .895, 1.735, -2.072, .26, .14),
            (2.010, .835, 1.650, -2.005, .27, .18), (2.045, .740, 1.530, -1.905, .28, .22), (2.070, .600, 1.370, -1.760, .30, .25), (2.085, .400, 1.120, -1.520, .25, .22)]
WINDSHIELD = [(-.765, 1.365), (.765, 1.365), (.700, 1.828), (-.700, 1.828)]
CAB_GLASS = [(1.560, 1.385), (.765, 1.385), (.765, 1.795), (1.395, 1.795)]
CAB_DOOR = [(1.700, .635), (.655, .635), (.655, 1.852), (1.465, 1.852), (1.700, 1.300)]
SIDE_DOOR = [(.120, .635), (-.665, .635), (-.665, 1.840), (.120, 1.840)]
SIDE_GLASS = [[(-.050, 1.385), (-.670, 1.385), (-.670, 1.745), (-.050, 1.745)], [(-.850, 1.385), (-1.470, 1.385), (-1.470, 1.745), (-.850, 1.745)]]
DOOR_GLASS = [(.035, 1.385), (-.580, 1.385), (-.580, 1.745), (.035, 1.745)]
HUB, COLUMN = Vector((-.50, 1.455, 1.235)), Vector((0, -.5, .866))
BENCHES = {-1: (.22, -1.42), 1: (-.72, -1.84)}      # left, right: from, to (y)


def skin(k, mat, t, low=None, high=None):
    rows = [s for s in SECTIONS if (low is None or s[0] > low + .01) and (high is None or s[0] < high)]
    rings = [plan_ring(s[0] - (t if s[0] > 1.9 else 0), *s[1:], t=t + (.034 if t > .02 and 1.87 < s[0] < 1.95 else 0)) for s in rows]
    if low is not None:
        rings.insert(0, plan_ring(low, *SECTIONS[1][1:], t=t))
    return k.loft(None, mat, rings)


def arch(y, grow=0.0):
    return round_poly([(y - .47 - grow, .3), (y + .47 + grow, .3), (y + .455 + grow, .66), (y + .34 + grow, .885 + grow), (y - .34 - grow, .885 + grow), (y - .455 - grow, .66)], [0, 0, .10, .12, .12, .10], 4)


def shell(k):
    """The body with its doors, panes and grooves."""
    outer = skin(k, 'paint', 0.0)
    tree = k.tree(outer)
    inside = skin(k, 'paint_in', WALL, low=FLOOR, high=2.08)
    for y in (AXLE, -AXLE):
        for s in SIDES:
            k.cut(inside, k.prism(None, None, arch(y, .028), 'x', s * .575, s * 1.2))
    k.cut(outer, inside)
    for y in (AXLE, -AXLE):
        for s in SIDES:
            k.cut(outer, k.prism(None, 'black', arch(y), 'x', s * .605, s * 1.2))

    def opening(n, poly, axis, s, lo, hi, node='body', r=.07):
        ring = round_poly(poly, r, 5)
        k.cut(outer, k.prism(None, 'paint', ring, axis, s * lo, s * hi))
        k.pane(n, ring, axis, s, tree, inset=.014, seal=.030, bar=.018, seal_node=node, step=.22)
    opening(0, WINDSHIELD, 'y', 1, 1.2, 2.3, r=.11)
    for s, node, n in ((-1, 'door_FL', 2), (1, 'door_FR', 3)):
        opening(n, CAB_GLASS, 'x', s, .80, 1.1, node)
    for p in SIDE_GLASS:
        opening(4, p, 'x', -1, .80, 1.1)
    opening(5, DOOR_GLASS, 'x', 1, .80, 1.1, 'door_RR')
    opening(1, SIDE_GLASS[1], 'x', 1, .80, 1.1)
    for s in SIDES:
        opening(1, [(s * .075, 1.40), (s * .600, 1.40), (s * .585, 1.755), (s * .075, 1.755)], 'y', -1, 1.95, 2.3)
    # the radiator opening in the nose
    grille = round_poly([(-.375, .695), (.375, .695), (.285, .975), (-.285, .975)], .05, 4)
    k.cut(outer, k.prism(None, 'black', grille, 'y', 1.85, 2.3))
    k.shells.append(k.copy(outer))

    # pressed lines: a band 6 mm deep in the skin, where the outline of a field stands
    band = skin(k, None, -.012)
    k.cut(band, skin(k, None, .006))
    fields = [('x', [(.560, 1.36), (.215, 1.36), (.215, 1.78), (.560, 1.78)], (-1, 1)), ('x', [(-1.60, 1.36), (-1.95, 1.36), (-1.95, 1.78), (-1.60, 1.78)], (-1, 1)),
              ('y', [(-.20, 1.075), (.20, 1.075), (.20, 1.175), (-.20, 1.175)], (1,)), ('y', [(-.705, .645), (.705, .645), (.690, 1.835), (-.690, 1.835)], (-1,))]
    for axis, poly, sides in fields:
        big, small = round_poly(poly, .05, 4), round_poly([(u + .006 * (1 if u < sum(p[0] for p in poly) / 4 else -1), v + .006 * (1 if v < sum(p[1] for p in poly) / 4 else -1)) for u, v in poly], .045, 4)
        for s in sides:
            g = k.prism(None, None, big, axis, s * .8, s * 2.4)
            k.cut(g, k.prism(None, None, small, axis, s * .7, s * 2.5))
            k.cut(g, band, 'INTERSECT', keep=True)
            k.cut(outer, g)
    slot = k.box(None, None, (-.003, -2.4, .645), (.003, -1.8, 1.835))
    k.cut(slot, band, 'INTERSECT')
    k.cut(outer, slot)

    for node, poly, s in (('door_FL', CAB_DOOR, -1), ('door_FR', CAB_DOOR, 1), ('door_RR', SIDE_DOOR, 1)):
        k.door_seal(tree, round_poly(poly, .035, 3), s, skip=lambda y, z: abs(abs(y) - AXLE) < .50 and z < .91)
        k.split_door(outer, k.prism(None, None, round_poly(poly, .035, 3), 'x', s * .835, s * 1.2), node)
        k.hinges[node] = (s * .935, poly[0][0], poly[0][1])
        door_trim(k, node, s, poly[0][0], poly[1][0], tree)
    k.give(outer, 'body')
    return tree


def door_trim(k, node, s, front, rear, tree):
    """Outer hinges, the handle, the card, the winder; the mirror and the quarter light of a cab door."""
    cab = node != 'door_RR'
    for z in (.76, 1.14) if cab else (.80, 1.60):
        p, n = on(tree, 'x', s, front - .012, z)
        k.box(node, 'paint', (p.x - s * .006, front - .085, z - .028), (p.x + s * .014, front + .004, z + .028))
        k.cyl(node, 'paint', (p.x + s * .016, front + .006, z - .040), (p.x + s * .016, front + .006, z + .040), .015, seg=10)
    p, n = on(tree, 'x', s, rear + .075, 1.18)
    k.cyl(node, 'chrome', p - n * .006, p + n * .034, .017, seg=10)
    k.pipe(node, 'chrome', [p + n * .030, p + n * .040 + Vector((0, .035, 0)), p + n * .036 + Vector((0, .115, -.004))], .009, seg=6, bend=3)
    # inside: the card stands on the sheet
    card = round_poly([(front - .09, 1.02 if cab else .72), (rear + .07, .72), (rear + .07, 1.33), (front - .09, 1.33)], .04, 3)
    k.loft(node, 'vinyl_b', [[(s * x, y, z) for y, z in card] for x in (.938, .917)], density=1.4)
    k.cyl(node, 'steel', (s * .925, rear + .30, 1.16), (s * .885, rear + .30, 1.16), .014, seg=8)
    k.pipe(node, 'steel', [(s * .889, rear + .30, 1.16), (s * .882, rear + .24, 1.215)], .007, seg=6, bend=1)
    k.cyl(node, 'bakelite', (s * .885, rear + .24, 1.215), (s * .850, rear + .24, 1.215), .013, seg=8)
    k.pipe(node, 'plastic', [(s * .925, rear + .46, 1.23), (s * .872, rear + .48, 1.235), (s * .872, rear + .68, 1.235), (s * .925, rear + .70, 1.23)], .012, seg=6, bend=2)
    if not cab:
        return
    a, b = on(tree, 'x', s, 1.235, 1.375)[0], on(tree, 'x', s, 1.235, 1.805)[0]
    k.pipe(node, 'black', [a - Vector((s * .014, 0, 0)), b - Vector((s * .014, 0, 0))], .010, seg=6, bend=1)
    a = on(tree, 'x', s, 1.60, 1.33)[0]
    k.pipe(node, 'black', [a - Vector((s * .01, 0, 0)), a + Vector((s * .10, .05, .03)), a + Vector((s * .155, .055, .10)), a + Vector((s * .16, .05, .33))], .008, seg=6, bend=3)
    M = frame(a + Vector((s * .165, .040, .215)), (-s * .30, -1, 0))
    for mat, w, h, n0, n1 in (('black', .070, .115, -.030, .010), ('mirror', .060, .104, .004, .0135)):
        k.prism(node, mat, round_poly([(-w, -h), (w, -h), (w, h), (-w, h)], .03, 3), 'z', n0, n1, M=M, density=1.5)


def front(k, tree):
    for s in SIDES:
        c, n = on(tree, 'y', 1, s * .615, 1.02)
        n = Vector((n.x * .25, 1, 0)).normalized()
        k.lathe('body', 'paint', [(.128, -.060), (.124, .010), (.112, .026), (.098, .024), (.095, .008), (.095, -.06)], c, n, 28)
        k.lathe('body', 'chrome', [(.097, .004), (.096, .020), (.087, .022), (.086, .004)], c, n, 28, closed=True, density=1.5)
        k.lathe('lamp_front', 'lamp_front', [(.088, .006), (.086, .014), (.060, .027), (.030, .033), (0, .035)], c, n, 24)
        k.lathe('body', 'bulb', [(0, -.030), (.087, -.030), (.087, .009), (0, .003)], c, n, 20)
        c, n = on(tree, 'y', 1, s * .655, .835)
        k.lathe('body', 'seal', [(.046, -.02), (.046, .008), (.038, .012), (.036, -.02)], c, n, 16, closed=True)
        k.lathe('body', 'amber', [(.0375, -.01), (.037, .012), (.022, .024), (0, .027)], c, n, 16, density=1.5)
    # the lip, the mesh and the bars of the radiator opening
    lip = round_poly([(-.385, .685), (.385, .685), (.293, .985), (-.293, .985)], .05, 4)
    k.pipe('body', 'paint', [on(tree, 'y', 1, x, z)[0] + Vector((0, .002, 0)) for x, z in lip], .013, seg=8, bend=1, closed=True)
    k.box('body', 'black', (-.36, 1.86, .70), (.36, 1.875, .97))
    for i in range(9):
        z = .722 + i * .029
        w = .375 - (z - .695) * .32 - .012
        k.box('body', 'grey', (-w - .03, 2.030, z - .004), (w + .03, 2.046, z + .004))
    for i in range(11):
        x = -.30 + i * .06
        top = .965 if abs(x) < .28 else .88
        k.box('body', 'grey', (x - .003, 2.024, .690), (x + .003, 2.037, top))
    # the bird of the factory
    p, _ = on(tree, 'y', 1, 0, 1.215)
    M = frame(p + Vector((0, -.004, 0)), (0, 1, .1), LEFT)
    for s in SIDES:
        k.prism('body', 'chrome', [(0, -.012), (s * .030, .004), (s * .075, .014), (s * .030, .016), (0, .006)][::s], 'z', 0, .010, M=M, density=2)
    k.cyl('body', 'chrome', M @ Vector((0, 0, 0)), M @ Vector((0, 0, .011)), .016, seg=14, density=2)
    # bumper: a channel, its ends turn back
    k.pipe('body', 'black', [(-.985, 1.90, .565), (-.955, 2.02, .565), (-.83, 2.105, .565), (0, 2.145, .565), (.83, 2.105, .565), (.955, 2.02, .565), (.985, 1.90, .565)], 0, seg=4, bend=4, flat=(.070, .019))
    for s in SIDES:
        k.box('body', 'iron', (s * .36, 1.70, .51), (s * .42, 2.120, .59))
        k.pipe('body', 'iron', [(s * .46, 2.12, .56), (s * .46, 2.180, .575), (s * .46, 2.190, .54), (s * .46, 2.155, .525)], .009, seg=6, bend=3)
    k.plate((0, 2.178, .570), (0, 1, 0))
    k.box('body', 'black', (-.20, 2.140, .525), (.20, 2.169, .615))
    # wipers from below
    for x, x1 in ((-.42, -.05), (.28, .62)):
        a = on(tree, 'y', 1, x, 1.335)[0]
        b = on(tree, 'y', 1, x1, 1.50)[0]
        k.cyl('body', 'black', a - Vector((0, .008, 0)), a + Vector((0, .030, .01)), .016, seg=8)
        k.pipe('body', 'black', [a + Vector((0, .024, .01)), b + Vector((0, .022, .008))], .005, seg=5, bend=1)
        u, v = on(tree, 'y', 1, x1 - .15, 1.43)[0], on(tree, 'y', 1, x1 + .13, 1.57)[0]
        k.pipe('body', 'seal', [u + Vector((0, .006, .003)), v + Vector((0, .006, .003))], .007, seg=4, bend=1)
    for s in SIDES:                     # the marker lamps over the cab, the repeaters
        c = Vector((s * .60, 1.63, 2.0))
        k.lathe('body', 'amber', [(.030, -.03), (.028, .020), (.018, .032), (0, .035)], c, (0, .5, 1), 12)


def rear(k, tree):
    for s in SIDES:
        x = s * .80
        y = on(tree, 'y', -1, x, .97)[0].y
        k.prism('body', 'black', round_poly([(x - .048, .880), (x + .048, .880), (x + .048, 1.090), (x - .048, 1.090)], .02, 3), 'y', y + .02, y - .030)
        k.prism('lamp_rear', 'lamp_rear', round_poly([(x - .040, .965), (x + .040, .965), (x + .040, 1.082), (x - .040, 1.082)], .016, 3), 'y', y - .024, y - .046)
        k.prism('body', 'amber', round_poly([(x - .040, .888), (x + .040, .888), (x + .040, .960), (x - .040, .960)], .016, 3), 'y', y - .024, y - .044)
        for z in (.80, 1.62):             # the hinges of the two leaves
            y = on(tree, 'y', -1, s * .70, z)[0].y
            k.box('body', 'paint', (s * .62, y + .006, z - .026), (s * .705, y - .013, z + .026))
            k.cyl('body', 'paint', (s * .708, y - .015, z - .040), (s * .708, y - .015, z + .040), .015, seg=10)
        k.box('body', 'black', (s * .52, -2.10, .52), (s * .94, -2.20, .60), bevel=.012, seg=1)
        k.box('body', 'iron', (s * .36, -1.90, .50), (s * .42, -2.16, .59))
        k.box('body', 'iron', (s * .40, -2.11, .54), (s * .54, -2.15, .58))
    y = on(tree, 'y', -1, .09, 1.12)[0].y
    k.cyl('body', 'chrome', (.085, y + .006, 1.12), (.085, y - .034, 1.12), .017, seg=10)
    k.pipe('body', 'chrome', [(.085, y - .032, 1.12), (.045, y - .044, 1.12), (-.040, y - .038, 1.115)], .009, seg=6, bend=3)
    k.cyl('body', 'steel', (.055, y - .018, .70), (.055, y - .018, 1.78), .008, seg=6)
    for z in (.74, 1.00, 1.30, 1.74):
        k.box('body', 'steel', (.038, y + .03, z - .018), (.072, y - .030, z + .018))
    M_y = on(tree, 'y', -1, -.40, 1.0)[0].y
    k.box('body', 'black', (-.66, M_y + .006, .945), (-.14, M_y - .008, 1.065))
    k.plate((-.40, M_y - .018, 1.005), (0, -1, 0))
    k.box('body', 'chrome', (-.45, M_y + .004, 1.072), (-.35, M_y - .034, 1.096))
    k.box('body', 'iron', (-.30, -2.10, .44), (.30, -2.21, .465))      # the step
    for s in SIDES:
        k.box('body', 'iron', (s * .27, -2.0, .455), (s * .29, -2.11, .61))
        k.box('body', 'iron', (s * .27, -2.10, .455), (s * .29, -2.14, .47))


def sides(k, tree):
    # the gutter under the edge of the roof, louvres, the fuel flap, steps, mud flaps
    for s in SIDES:
        for i in range(3):
            p = on(tree, 'x', s, .39, 1.02 + i * .045)[0]
            k.prism('body', 'paint', [(p.x - s * .006, p.z - .012), (p.x + s * .012, p.z - .010), (p.x - s * .006, p.z + .014)], 'y', .31, .47)
        k.box('body', 'grey', (s * .70, .28, .50), (s * .93, .60, .525), bevel=.006, seg=1)
        for y in (.33, .55):
            k.pipe('body', 'grey', [(s * .44, y, .58), (s * .72, y, .515), (s * .90, y, .512)], .012, seg=6, bend=1)
        for y, h in ((.655, .36), (-1.66, .30)):
            k.box('body', 'rubber', (s * .60, y - .004, h), (s * .86, y + .004, .70), density=.6)
    p, n = on(tree, 'x', -1, .385, .83)
    k.lathe('body', 'paint', [(.082, -.004), (.082, .006), (.074, .011), (0, .012)], p, n, 24)
    k.box('body', 'chrome', (p.x - .018, .345, .822), (p.x - .006, .375, .838))
    for i in range(5):                  # the ribs of the roof
        y = 1.02 - i * .62
        pts = [tree.ray_cast(Vector((x, y, 3)), Vector((0, 0, -1)))[0] + Vector((0, 0, .001)) for x in [-.80 + j * .16 for j in range(11)]]
        k.pipe('body', 'paint', pts, 0, seg=4, bend=1, flat=(.009, .040))


def wheels(k):
    section_ = [(.196, -.070), (.235, -.092), (.290, -.106), (.335, -.104), (.366, -.090), (.374, -.060), (.375, 0), (.374, .060), (.366, .090), (.335, .104), (.290, .106), (.235, .092), (.196, .070)]
    dish = [(0, -.02), (.150, -.03), (.196, -.078), (.212, -.080), (.214, .080), (.200, .084), (.190, .060), (.172, .018), (.150, .012), (.120, .034), (.080, .038), (0, .038)]
    for y, of in ((AXLE, 'F'), (-AXLE, 'R')):
        c = (-TRACK, y, TYRE)
        tyre = [k.lathe(None, 'rubber', section_, c, LEFT, 40, closed=True)]
        for s in SIDES:                 # blocks of a cross-country tread
            for i in range(20):
                a = tau * (i + (.5 if s > 0 else 0)) / 20
                rows = []
                for dx, lead, r in ((.010, .00, .3855), (.072, .045, .3845), (.101, .055, .352)):
                    rows.append([(c[0] + s * dx, y + (r + dr) * sin(a + lead + da), TYRE + (r + dr) * cos(a + lead + da)) for da, dr in ((-.096, -.022), (-.088, 0), (.088, 0), (.096, -.022))])
                tyre.append(k.loft(None, 'rubber', rows))
        rim = [k.lathe(None, 'grey', dish, c, LEFT, 32)]
        for i in range(6):
            a = tau * i / 6
            at = lambda r, x, da=0: Vector((c[0] - x, y + r * cos(a + da), TYRE + r * sin(a + da)))
            M = frame(at(.166, .018), LEFT, (0, -sin(a), cos(a)))
            rim.append(k.prism(None, 'black', round_poly([(-.030, -.012), (.030, -.012), (.030, .012), (-.030, .012)], .01, 2), 'z', -.02, .004, M=M))
            rim.append(k.cyl(None, 'steel', at(.082, .030, pi / 6), at(.082, .056, pi / 6), .013, seg=6))
        rim.append(k.lathe(None, 'iron' if of == 'R' else 'grey', [(0, .03), (.056, .034), (.054, .090), (.040, .104), (0, .106)], c, LEFT, 16))
        k.wheel([(of + 'L', c), (of + 'R', (TRACK, y, TYRE))], c, dict(tyre=tyre, rim=rim))


def chassis(k):
    u = dict(density=.45)
    for s in SIDES:
        k.box('body', 'grey', (s * .33, -2.02, .50), (s * .39, 1.96, .625), **u)
        for y in (AXLE, -AXLE):
            leaf = [(s * .46, y + .52, .52), (s * .46, y + .25, .435), (s * .46, y, .405), (s * .46, y - .25, .435), (s * .46, y - .52, .52)]
            k.pipe('body', 'iron', leaf, 0, seg=4, bend=3, flat=(.022, .045), **u)
            k.box('body', 'iron', (s * .43, y - .05, .36), (s * .49, y + .05, .45), **u)
            for e in (.50, -.50):
                k.box('body', 'iron', (s * .38, y + e - .03, .50), (s * .49, y + e + .03, .56), **u)
    for y in (1.75, .55, -.25, -1.95):
        k.box('body', 'grey', (-.34, y - .04, .51), (.34, y + .04, .607), **u)
    for y, x in ((AXLE, .12), (-AXLE, 0)):
        k.cyl('body', 'iron', (-.64, y, TYRE), (.64, y, TYRE), .045, seg=10, **u)
        k.lathe('body', 'iron', [(0, -.16), (.06, -.15), (.125, -.07), (.140, 0), (.125, .07), (.06, .15), (0, .16)], (x, y, TYRE), RIGHT, 14, **u)
        k.cyl('body', 'iron', (x, y + (.10 if y < 0 else -.10), TYRE), (x, y + (.22 if y < 0 else -.22), TYRE + .01), .05, .035, seg=10, **u)
    k.cyl('body', 'iron', (.12, .94, .39), (.06, .14, .47), .026, seg=8, **u)
    k.cyl('body', 'iron', (0, -.94, .39), (.03, -.10, .47), .026, seg=8, **u)
    k.box('body', 'iron', (-.14, -.12, .38), (.20, .18, .625), bevel=.03, seg=1, **u)       # the transfer case
    k.box('body', 'iron', (-.13, .18, .42), (.13, .62, .640), bevel=.04, seg=1, **u)        # the gearbox
    k.box('body', 'iron', (-.17, .62, .44), (.17, 1.42, .645), bevel=.05, seg=1, **u)       # the sump
    k.pipe('body', 'iron', [(-.50, 1.42, .40), (.50, 1.42, .40)], .016, seg=6, bend=1, **u)
    k.box('body', 'grey', (-.92, .22, .34), (-.44, .60, .609), bevel=.02, seg=1, **u)      # the tank behind the step
    k.pipe('body', 'rusty', [(.22, .9, .52), (.26, .3, .45), (.26, -.1, .44)], .022, seg=8, bend=3, **u)
    k.cyl('body', 'rusty', (.26, -.10, .44), (.26, -.66, .44), .070, seg=12, bevel=.012, **u)
    k.pipe('body', 'rusty', [(.26, -.64, .44), (.24, -.90, .50), (.05, -1.40, .53), (-.52, -1.75, .46), (-.60, -2.14, .44)], .022, seg=8, bend=4, **u)
    k.box('body', 'black', (-.56, 1.50, .585), (.56, 1.88, .640), **u)


def seat(k, x):
    """A front seat: a cushion and a low back of brown leatherette on a frame."""
    bulge = lambda w, d: round_poly([(-w, -d), (w, -d), (w, d), (-w, d)], .06, 4)
    for lo, hi, w, d in ((.900, .995, .225, .225),):
        k.loft('body', 'vinyl', [[(x + a * f, 1.005 + b * f, z) for a, b in bulge(w, d)] for z, f in ((lo, .94), (lo + .02, 1.0), (hi - .025, 1.0), (hi - .006, .95), (hi, .80))], density=2)
    M = frame((x, .775, 1.24), (0, 1, .22))
    k.loft('body', 'vinyl', [[M @ Vector((a * f, b * f, n)) for a, b in bulge(.215, .225)] for n, f in ((-.055, .92), (-.045, 1.0), (.030, 1.0), (.048, .95), (.055, .80))], density=2)
    for i in range(4):                  # pleats
        u = -.12 + i * .08
        k.box('body', 'vinyl', (u - .004, -.16, .050), (u + .004, .16, .060), M=M, density=2)
    for s in SIDES:
        k.pipe('body', 'grey', [(x + s * .19, 1.20, .70), (x + s * .19, 1.18, .905), (x + s * .19, .80, .905), (x + s * .19, .735, 1.10)], .013, seg=6, bend=1)
        k.pipe('body', 'grey', [(x + s * .19, .84, .68), (x + s * .19, .84, .905)], .013, seg=6, bend=1)


def cabin(k, tree):
    # the floor, the cover of the engine, the heater, the dash
    k.box('body', 'mat', (-.60, .50, .646), (.60, 1.84, .672))
    k.box('body', 'mat', (-.60, -2.06, .652), (.60, .52, .674))
    for i in range(12):
        k.box('body', 'mat', (-.50 + i * .09, -2.02, .670), (-.475 + i * .09, .45, .680))
    hood = []
    for z, w, f, b, r in ((.650, .300, 1.80, .50, .05), (.90, .292, 1.79, .51, .05), (1.06, .280, 1.76, .53, .06), (1.115, .262, 1.735, .555, .07), (1.140, .225, 1.69, .60, .08)):
        hood.append([(x, y, z - .10 * max(0, (y - 1.2)) * (z > .95)) for x, y in round_poly([(-w, b), (w, b), (w, f), (-w, f)], r, 4)])
    k.loft('body', 'vinyl_b', hood, density=1.6)
    for s in SIDES:
        for y in (.70, 1.45):
            k.box('body', 'steel', (s * .284, y - .02, .80), (s * .304, y + .02, .87), density=1.5)
    dash = [(1.930, 1.322), (1.735, 1.318), (1.690, 1.300), (1.675, 1.265), (1.690, 1.060), (1.720, 1.035), (1.930, 1.035)]
    k.prism('body', 'paint_in', dash, 'x', -.790, .790, density=1.8)
    k.box('body', 'vinyl_b', (-.770, 1.700, 1.312), (.770, 1.915, 1.330), bevel=.008, seg=2, density=1.5)
    # the cluster
    M = frame((-.50, 1.668, 1.205), (0, -.90, .42))
    k.prism('body', 'black', round_poly([(-.178, -.070), (.178, -.070), (.178, .078), (-.178, .078)], .025, 3), 'z', -.050, .010, M=M, density=2)
    k.prism('body', 'vinyl_b', [(-.190, .074), (.190, .074), (.180, .094), (-.180, .094)], 'z', -.040, .060, M=M, density=2)
    D = lambda u, v: M @ Matrix.Translation((u, v, .0105))
    k.dial(D(-.060, .004), .054, 0, 'км/ч', 0, 120, 20, needle='needle_speed')
    k.dial(D(.052, .004), .042, 1, '×1000', 0, 5000, 1000, needle='needle_tach', divide=1000, red=(4200, 5000))
    k.dial(D(-.148, .034), .023, 2, 'А', -50, 50, 50, still=.55, sweep=(-1.0, 1.0), minor=5)
    k.dial(D(-.148, -.028), .023, 3, 'масло', 0, 6, 2, still=.45, sweep=(-1.1, 1.1))
    k.dial(D(.135, .034), .023, 4, '°C', 40, 120, 40, still=.5, sweep=(-1.1, 1.1))
    k.dial(D(.135, -.028), .023, 5, 'бензин', 0, 1, .5, still=.35, sweep=(-1.1, 1.1))
    P = frame((0, 1.680, 1.165), (0, -1, .07))
    for i, x in enumerate((-.24, -.19, -.14, -.09, -.04)):
        k.cyl('body', 'chrome', P @ Vector((x, 0, -.005)), P @ Vector((x, 0, .010)), .012, seg=10, density=2)
        k.cyl('body', 'bakelite' if i % 2 else 'chrome', P @ Vector((x, 0, .008)), P @ Vector((x, -.010 if i % 2 else .012, .032)), .006, .009, seg=8, density=2)
    for x in (.03, .08):
        k.cyl('body', 'amber', P @ Vector((x, 0, -.004)), P @ Vector((x, 0, .008)), .009, seg=10, density=2)
    G = frame((.47, 1.683, 1.165), (0, -1, .07))
    k.prism('body', 'paint_in', round_poly([(-.20, -.075), (.20, -.075), (.20, .075), (-.20, .075)], .02, 3), 'z', -.02, .008, M=G, density=1.8)
    k.cyl('body', 'chrome', G @ Vector((0, .050, 0)), G @ Vector((0, .050, .022)), .012, seg=10, density=2)
    k.pipe('body', 'black', [(.22, 1.69, 1.285), (.22, 1.63, 1.285), (.72, 1.63, 1.285), (.72, 1.69, 1.285)], .010, seg=8, bend=1, density=1.5)
    k.box('body', 'grey', (.34, 1.66, .80), (.66, 1.90, 1.045), bevel=.02, seg=1, density=1.4)       # the heater
    for i in range(5):
        k.box('body', 'black', (.38, 1.650, .835 + i * .036), (.62, 1.664, .850 + i * .036), density=1.5)

    # the steering wheel and its column
    W = frame(HUB, COLUMN)
    ring = lambda r, n: [W @ Vector((r * cos(tau * i / n), r * sin(tau * i / n), 0)) for i in range(n)]
    k.pipe('steering', 'bakelite', ring(.208, 36), .0115, seg=8, bend=1, closed=True, density=2.5)
    for a in (30, 150, 270):
        d = Vector((cos(math.radians(a)), sin(math.radians(a)), 0))
        k.pipe('steering', 'bakelite', [W @ (d * .02 + Vector((0, 0, -.030))), W @ (d * .12 + Vector((0, 0, -.022))), W @ (d * .206)], .009, seg=6, bend=2, density=2)
    k.lathe('steering', 'bakelite', [(0, -.050), (.030, -.050), (.040, -.018), (.030, -.006), (0, -.004)], HUB, COLUMN, 16, density=2)
    k.lathe('steering', 'chrome', [(0, -.010), (.019, -.010), (.017, .001), (0, .003)], HUB, COLUMN, 14, density=2)
    k.origin['steering'], k.axis['steering'] = HUB, COLUMN
    foot = HUB - COLUMN * .60
    k.cyl('body', 'black', HUB - COLUMN * .046, foot, .024, seg=12, density=1.4)
    k.cyl('body', 'black', HUB - COLUMN * .075, HUB - COLUMN * .17, .036, seg=12, density=1.6)
    for s in SIDES:
        a = HUB - COLUMN * .11
        k.pipe('body', 'black', [a + Vector((s * .03, 0, 0)), a + Vector((s * .10, .02, .03)), a + Vector((s * .17, .01, .035))], .005, seg=6, bend=2, density=2)
    k.lathe('body', 'seal', [(.055, 0), (.045, .02), (.026, .045), (.024, .0)], (foot.x, foot.y, .67), (0, -.3, .9), 12, closed=True)
    for x, w in ((-.60, .035), (-.44, .035), (-.355, .022)):          # pedals
        k.pipe('body', 'black', [(x, 1.815, .68), (x, 1.79, .80), (x, 1.745, .855)], .010, seg=6, bend=2)
        k.box('body', 'rubber', (-w, -.045, -.006), (w, .045, .010), M=frame((x, 1.738, .865), (0, -.75, .65)), density=1.5)
    # levers: the gears at the cover, two of the transfer case, the handbrake
    for (x, y, z), (x1, y1, z1), r in (((.0, .62, 1.10), (-.16, .98, 1.33), .020), ((.14, .56, 1.04), (.13, .50, 1.27), .016), ((.20, .56, 1.02), (.20, .50, 1.25), .016)):
        k.pipe('body', 'steel', [(x, y, z), ((x + x1) / 2, (y + y1) / 2 - .02, (z + z1) / 2 + .05), (x1, y1, z1)], .008, seg=6, bend=4, density=1.5)
        k.lathe('body', 'bakelite', [(0, -r), (r * .75, -r * .7), (r, 0), (r * .75, r * .7), (0, r)], (x1, y1, z1), (0, 0, 1), 12, density=2)
    k.lathe('body', 'seal', [(.06, -.01), (.05, .02), (.022, .05), (0, .055)], (0, .625, 1.095), (-.3, .6, 1), 12)
    k.pipe('body', 'black', [(-.245, .72, .68), (-.25, .78, .92), (-.25, .98, 1.02)], .011, seg=6, bend=3)
    k.cyl('body', 'bakelite', (-.25, .96, 1.01), (-.25, 1.08, 1.07), .015, seg=8, density=1.5)
    for s in SIDES:
        seat(k, s * .50)
        k.prism('body', 'vinyl_b', round_poly([(s * .46 - .20, -.060), (s * .46 + .20, -.060), (s * .46 + .20, .060), (s * .46 - .20, .060)], .025, 3), 'z', -.008, .008, M=frame((0, 1.555, 1.838), (0, -.45, .89)), density=1.3)
        k.cyl('body', 'steel', (s * .46 - .20, 1.604, 1.868), (s * .46 + .20, 1.604, 1.868), .006, seg=6)
    k.prism('body', 'black', round_poly([(-.10, -.030), (.10, -.030), (.10, .030), (-.10, .030)], .015, 3), 'z', -.018, .004, M=frame((0, 1.560, 1.845), (-.25, -1, -.15)), density=1.6)
    k.prism('body', 'mirror', round_poly([(-.093, -.023), (.093, -.023), (.093, .023), (-.093, .023)], .012, 3), 'z', .0, .0075, M=frame((0, 1.560, 1.845), (-.25, -1, -.15)), density=1.6)
    k.cyl('body', 'black', (0, 1.575, 1.85), (0, 1.62, 1.935), .007, seg=6)


def hold(k, tree):
    """The room behind: the rail, the benches, the ribs, the lining, the load at the rear doors."""
    for z in (1.02, 1.30):
        k.pipe('body', 'grey', [(-.935 if z < 1.2 else -.922, .46, z), (-.28, .46, z), (.28, .46, z), (.935 if z < 1.2 else .922, .46, z)], .014, seg=8, bend=1)
    for x in (-.285, .285):
        k.cyl('body', 'grey', (x, .46, .66), (x, .46, 2.02), .015, seg=8)
    for s, (a, b) in BENCHES.items():
        for lo, hi, mat, y0, y1, x0, x1 in ((.905, .980, 'vinyl', a, b, .455, .900), (.880, .908, 'wood', a - .01, b + .01, .465, .905)):
            k.box('body', mat, (s * x0, y1, lo), (s * x1, y0, hi), bevel=.022 if mat == 'vinyl' else .0, seg=2, density=1.3)
        k.box('body', 'vinyl', (s * .870, b + .03, 1.060), (s * .948, a - .03, 1.320), bevel=.020, seg=2, density=1.3)
        for y in (a - .10, (a + b) / 2, b + .10):
            k.pipe('body', 'grey', [(s * .50, y, .668), (s * .50, y, .890), (s * .88, y, .890)], .013, seg=6, bend=1)
    for y in (.155, -.755, -1.535):
        for s in SIDES:
            if s > 0 and y > 0:
                continue
            k.loft('body', 'paint_in', [[(s * (w - d), y + e, z) for d, e in ((.030, -.030), (.052, -.022), (.052, .022), (.030, .030))] for z, w in ((1.335, .958), (1.45, .945), (1.65, .922), (1.855, .898))])
    for y in (.155, -.755, -1.535):       # roof bows
        pts = [tree.ray_cast(Vector((x, y, 3)), Vector((0, 0, -1)))[0] - Vector((0, 0, .044)) for x in [-.80 + j * .16 for j in range(11)]]
        k.pipe('body', 'paint_in', [(-.858, y, 1.85)] + pts + [(.858, y, 1.85)], 0, seg=4, bend=1, flat=(.016, .030))
    k.lathe('body', 'plate', [(.075, .004), (.072, -.014), (.045, -.028), (0, -.032)], (0, -.30, 2.040), (0, 0, 1), 18, density=1.5)
    # a spare wheel on the left rear wall, a box of tools, a can
    k.lathe('body', 'rubber', [(.20, -.08), (.29, -.10), (.36, -.085), (.372, 0), (.36, .085), (.29, .10), (.20, .08)], (-.44, -1.70, .775), (0, 0, 1), 28, closed=True)
    k.lathe('body', 'grey', [(0, -.03), (.15, -.03), (.205, -.075), (.205, .075), (.15, .02), (0, .02)], (-.44, -1.70, .775), (0, 0, 1), 20)
    k.box('body', 'wood', (.02, -2.02, .672), (.50, -1.72, .870), density=1.2)
    k.box('body', 'wood', (.01, -2.03, .866), (.51, -1.71, .890), density=1.2)
    k.box('body', 'canvas', (.60, -2.02, .672), (.76, -1.90, 1.10), bevel=.03, seg=2, density=1.2)
    k.cyl('body', 'canvas', (.68, -1.96, 1.09), (.68, -1.96, 1.13), .025, seg=10)


def build(Kit):
    k = Kit('uaz452', coat='6f7a5c', mud=.85, seed=4, rust=.018)
    tree = shell(k)
    front(k, tree)
    rear(k, tree)
    sides(k, tree)
    wheels(k)
    chassis(k)
    cabin(k, tree)
    hold(k, tree)
    k.shells.append(k.box(None, None, (-.45, -1.95, .36), (.45, 1.95, .59)))
    seats = [(-.50, .98, 1.0), (.50, .98, 1.0), (-.64, -.10, .98), (-.64, -.95, .98), (.64, -.95, .98), (.64, -1.55, .98)]
    for i, p in enumerate(seats):
        k.empties[f'seat_{i}'] = p
        k.empties[f'eye_{i}'] = Vector(p) + Vector((0, .05 if i == 0 else 0, .62))
        if 0 < i < 5:
            k.empties[f'lean_{i}'] = (math.copysign(1.11, p[0]), p[1], p[2] + .66)
    k.empties.update(exit_L=(-1.42, 1.0, .05), exit_R=(1.42, 1.0, .05), exit_4=(1.42, -.27, .05), exit_5=(1.42, -.75, .05), light_front=(0, 9.1, 1.0), engine=(0, 1.3, 1.14),
                     fuel=(-.68, .41, .47), exhaust=(-.60, -2.15, .44))
    return k
