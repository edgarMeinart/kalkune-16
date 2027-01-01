"""Minsk MTZ-80 Belarus, unified cab, circa 1985.

Axles, envelope, tyres, body stations and seat points follow the owner's
MTZ-80 dimensions in metres. The owner's mtz_00, 01, 02 and 06 photographs
give the outlines and fittings. Hidden machinery and trim are estimates.
"""
from math import cos, sin, pi, tau, radians
from mathutils import Vector
from fleet_kit import frame, round_poly

FRONT, REAR = 1.185, -1.185          # axles
R_FRONT, R_REAR = .46, .785          # tyre radius = hub height
NOSE = 1.62                          # front of the hood; the grille stands .06 before it
HOOD = .30                           # half width of the hood
BELT = 1.60
UP = (0, 0, 1)
LEFT = (-1, 0, 0)
AHEAD = (0, 1, 0)
BODY = 'body'
SIDES = (-1, 1)
SEAT = Vector((0, -.80, 1.35))
JUMP = Vector((-.50, -.95, 1.38))
HUB = Vector((0, -.355, 1.635))
AXIS = Vector((0, -.5, .8660254))
TIP = (.2, .70, 2.38)


def hood_top(y):
    return 1.60 - .0223 * (y - .05)


def skin(z):
    # The front skin of the cab at the height z.
    return .07 - max(0, z - BELT) * .3779


def wheels(k):
    # Axial distances on the section increase towards the outer face.
    for axle, x, y, radius, count in [('F', .70, FRONT, R_FRONT, 6), ('R', .785, REAR, R_REAR, 8)]:
        c = (-x, y, radius)
        right = (x, y, radius)
        rear = axle == 'R'
        if rear:
            section = [(.474, -.153), (.583, -.2), (.678, -.188), (.742, -.132),
                       (.750, 0), (.742, .132), (.678, .188), (.583, .2), (.474, .153)]
            dish = [(0, -.06), (.446, -.143), (.487, -.155), (.49, .157),
                    (.468, .166), (.45, .057), (.369, .022), (.18, .111), (0, .111)]
            holes, nuts, hub = .364, .123, .111
        else:
            section = [(.244, -.069), (.334, -.1), (.412, -.086), (.448, -.064),
                       (.454, -.034), (.433, -.03), (.433, -.019), (.46, -.015),
                       (.46, .015), (.433, .019), (.433, .03), (.454, .034),
                       (.448, .064), (.412, .086), (.334, .1), (.244, .069)]
            dish = [(0, -.046), (.23, -.072), (.259, -.081), (.261, .083),
                    (.234, .076), (.211, .018), (.11, .049), (0, .049)]
            holes, nuts, hub = .184, .082, .049
        tyre = [k.lathe(None, 'rubber', section, c, LEFT, 56 if rear else 44, closed=True)]
        if rear:
            # Each bar bends round the shoulder. The two rows stand half a pitch apart.
            for s in SIDES:
                for i in range(19):
                    angle = tau * (i + s * .25) / 19 + pi
                    rows = []
                    for dx, lead, r in [(.005, -.004, .785), (.127, -.16, .779), (.196, -.213, .69)]:
                        ring = []
                        for da, dr in [(-.054, -.054), (-.043, 0), (.043, 0), (.054, -.054)]:
                            a = angle + lead + da
                            ring.append((-x + s * dx, y + (r + dr) * sin(a), radius + (r + dr) * cos(a)))
                        rows.append(ring)
                    tyre.append(k.loft(None, 'rubber', rows))
        rim = [k.lathe(None, 'paint', dish, c, LEFT, 44 if rear else 32)]
        for i in range(count):
            a = tau * i / count
            for r, d, length, size, mat, seg in [
                (holes, .014, .030, .032 if rear else .018, 'black', 8),
                (nuts, hub - .008, .041, .019 if rear else .014, 'steel', 6)
            ]:
                b = a + (pi / count if r == holes else 0)
                p = Vector((-x - d, y + r * cos(b), radius + r * sin(b)))
                rim.append(k.cyl(None, mat, p, p + Vector((-length, 0, 0)), size, seg=seg))
        scale = 1 if rear else .67
        cap = [(r * scale, hub + t * scale) for r, t in
               [(0, -.015), (.101, -.015), (.098, .032), (.068, .04), (.059, .082), (0, .085)]]
        rim.append(k.lathe(None, 'iron' if rear else 'black', cap, c, LEFT, 14))
        parts = dict(tyre=tyre, rim=rim)
        if rear:
            # A half turn would give the right tyre a reverse tread.
            mirrored = {n: [k.copy(o, mirror=True) for o in group] for n, group in parts.items()}
            k.wheel([('RR', right)], right, mirrored)
            k.wheel([('RL', c)], c, parts)
        else:
            k.wheel([('FL', c), ('FR', right)], c, parts)


def octagon(y, w, lo, hi, c):
    return [(x, y, z) for x, z in [(c - w, lo), (w - c, lo), (w, lo + c), (w, hi - c),
                                   (w - c, hi), (c - w, hi), (-w, hi - c), (-w, lo + c)]]


def chassis(k):
    # Clutch housing, gearbox and rear axle: one cast body. Its top is in the cab floor.
    k.loft(BODY, 'grey', [octagon(*r) for r in [
        (.11, .20, .52, .97, .07), (-.05, .225, .49, 1.012, .05), (-.60, .225, .47, 1.012, .05),
        (-.95, .235, .465, 1.012, .06), (-1.33, .235, .465, 1.012, .06), (-1.50, .20, .52, .98, .06)]], density=.5)
    k.lathe(BODY, 'grey', [(0, 0), (.19, 0), (.215, .03), (.235, .20), (.25, .22), (.25, .30), (0, .30)],
            (0, .10, .78), AHEAD, 20, density=.6)
    for s in SIDES:
        # Half-axle trumpet with the brake housing.
        k.lathe(BODY, 'grey', [(0, 0), (.16, 0), (.16, .05), (.105, .09), (.085, .50), (.11, .51), (.11, .535), (0, .535)],
                (s * .20, REAR, R_REAR), (s, 0, 0), 14, density=.5)
        # Half-frame rail and engine mounts.
        k.box(BODY, 'paint', (s * .18, .28, .63), (s * .245, 1.66, .76), density=.6)
        for y in (.50, .96):
            k.box(BODY, 'iron', (s * .12, y, .68), (s * .19, y + .06, .74), density=.5)
        # Fuel tank beneath the cab.
        k.box(BODY, 'paint', (s * .215, -.98, .70), (s * .545, -.31, 1.012), density=.5)
        # Battery box, its bracket and the step.
        k.box(BODY, 'paint', (s * .46, -.27, .72), (s * .66, .05, 1.012), density=.7)
        k.box(BODY, 'grey', (s * .21, -.20, .80), (s * .47, -.08, .86), density=.4)
        k.box(BODY, 'steel', (s * .60, -.26, .47), (s * .86, .04, .495))
        for y in (-.25, .01):
            k.box(BODY, 'steel', (s * .64, y, .48), (s * .668, y + .03, .76))
    # Front support under the radiator, the ballast bar and the tow fork.
    k.box(BODY, 'paint', (-.25, 1.165, .60), (.25, 1.64, .97), bevel=.015, density=.7)
    k.box(BODY, 'paint', (-.29, 1.14, .955), (.29, 1.61, .995), density=.5)
    k.box(BODY, 'paint', (-.30, 1.63, .63), (.30, 1.715, .79))
    for s in SIDES:
        k.box(BODY, 'iron', (s * .03, 1.70, .665), (s * .055, 1.76, .755))
    k.cyl(BODY, 'steel', (0, 1.735, .65), (0, 1.735, .78), .012, seg=6)
    # Air tank of the trailer brakes on the right, a tool box on the left.
    k.cyl(BODY, 'black', (.395, .08, .80), (.395, .66, .80), .085, seg=14, bevel=.02)
    for y in (.17, .57):
        k.cyl(BODY, 'steel', (.395, y - .015, .80), (.395, y + .015, .80), .09, seg=14)
        k.box(BODY, 'grey', (.20, y - .02, .72), (.33, y + .02, .80), density=.5)
    k.box(BODY, 'paint', (-.44, .10, .72), (-.235, .50, .92))


def spring(k, x, y, lo, hi, r, turns):
    n = int(turns * 7)
    k.pipe(BODY, 'steel', [(x + r * cos(tau * i / 7), y + r * sin(tau * i / 7), lo + (hi - lo) * i / n)
                           for i in range(n + 1)], .006, seg=4, bend=1, density=.5)


def front_axle(k):
    # Beam on a pivot under the front support.
    k.box(BODY, 'paint', (-.09, 1.10, .47), (.09, 1.27, .62))
    k.cyl(BODY, 'steel', (0, 1.08, .545), (0, 1.29, .545), .03, seg=8)
    k.box(BODY, 'paint', (-.50, 1.145, .505), (.50, 1.225, .585), bevel=.012)
    k.cyl(BODY, 'iron', (0, 1.40, .47), (0, 1.40, .61), .025, seg=8)
    for s in SIDES:
        x = s * .50
        # King pin: sleeve, pin, spring, cap, knuckle and stub axle.
        k.cyl(BODY, 'paint', (x, FRONT, .49), (x, FRONT, .70), .043, seg=10)
        k.cyl(BODY, 'steel', (x, FRONT, .40), (x, FRONT, .86), .02, seg=6)
        spring(k, x, FRONT, .70, .855, .033, 3.5)
        k.cyl(BODY, 'iron', (x, FRONT, .85), (x, FRONT, .878), .042, seg=8)
        k.box(BODY, 'iron', (x - .055, 1.14, .395), (x + .055, 1.23, .485))
        k.cyl(BODY, 'iron', (x, FRONT, R_FRONT), (s * .665, FRONT, R_FRONT), .034, seg=8)
        k.cyl(BODY, 'iron', (s * .628, FRONT, R_FRONT), (s * .66, FRONT, R_FRONT), .08, seg=10)
        # Steering arm and tie rod to the drop arm.
        k.box(BODY, 'iron', (x - .02, 1.22, .42), (x + .02, 1.40, .455))
        k.pipe(BODY, 'steel', [(s * .48, 1.385, .44), (s * .015, 1.40, .49)], .012, seg=6, bend=1)
        # Mudguard on two rods.
        rows = []
        for i in range(15):
            a = radians(68 + i * 9)
            rows.append([(s * u, FRONT + r * cos(a), R_FRONT + r * sin(a)) for u, r in
                         [(.588, .506), (.818, .506), (.818, .472), (.812, .472), (.812, .50), (.588, .50)]])
        k.loft(BODY, 'paint', rows)
        k.pipe(BODY, 'steel', [(x, FRONT, .865), (s * .60, FRONT, .963)], .008, seg=5, bend=1)
        k.pipe(BODY, 'steel', [(x, 1.15, .66), (s * .60, .70, .59)], .008, seg=5, bend=1)


def engine(k):
    # D-240: sump, block, timing cover, head, rocker cover.
    k.box(BODY, 'iron', (-.105, .44, .50), (.105, 1.03, .67), bevel=.03, density=.6)
    k.box(BODY, 'grey', (-.125, .39, .66), (.125, 1.07, 1.10))
    k.box(BODY, 'grey', (-.14, 1.06, .62), (.14, 1.10, 1.00))
    k.box(BODY, 'grey', (-.12, .41, 1.09), (.12, 1.05, 1.215))
    k.box(BODY, 'paint', (-.095, .43, 1.205), (.095, 1.03, 1.30), bevel=.03)
    k.cyl(BODY, 'black', (0, .55, 1.29), (0, .55, 1.328), .03, seg=8)
    # Pulleys, belt, fan, radiator hoses.
    k.cyl(BODY, 'iron', (0, 1.09, .74), (0, 1.135, .74), .085, seg=14)
    k.cyl(BODY, 'iron', (0, 1.04, 1.18), (0, 1.135, 1.18), .055, seg=12)
    belt = [(0, .655), (-.06, .68), (-.085, .74), (-.055, 1.18), (-.04, 1.218), (0, 1.235), (.04, 1.218),
            (.237, 1.003), (.25, .98), (.237, .955), (.215, .945), (.07, .69)]
    k.pipe(BODY, 'rubber', [(x, 1.112, z) for x, z in belt], 0, seg=4, bend=1, closed=True, flat=(.004, .009))
    k.cyl(BODY, 'iron', (0, 1.125, 1.18), (0, 1.158, 1.18), .04, seg=8)
    for i in range(4):
        M = frame((0, 1.143, 1.18), AHEAD, (cos(i * pi / 2 + .4), 0, sin(i * pi / 2 + .4)))
        k.box(BODY, 'grey', (.03, -.042, -.004), (.185, .042, .004), M=M @ frame((0, 0, 0), (0, .42, .91)))
    k.cyl(BODY, 'iron', (.03, 1.0, 1.24), (.03, 1.06, 1.24), .03, seg=8)
    k.pipe(BODY, 'rubber', [(.03, 1.04, 1.24), (.03, 1.10, 1.30), (.05, 1.18, 1.40)], .022, seg=7, bend=3)
    k.pipe(BODY, 'rubber', [(-.09, 1.09, .93), (-.13, 1.13, 1.0), (-.13, 1.19, 1.04)], .022, seg=7, bend=3)
    # Left: injection pump with governor, injectors and their pipes, intake manifold, two fuel filters.
    k.box(BODY, 'iron', (-.255, .78, .84), (-.115, 1.04, 1.02))
    k.cyl(BODY, 'iron', (-.19, .70, .93), (-.19, .79, .93), .06, seg=10)
    cylinders = (.50, .655, .81, .965)
    for i, y in enumerate(cylinders):
        v = .83 + i * .06
        k.cyl(BODY, 'steel', (-.19, v, 1.01), (-.19, v, 1.055), .012, seg=6)
        k.cyl(BODY, 'steel', (-.108, y, 1.21), (-.108, y, 1.275), .012, seg=6)
        k.pipe(BODY, 'steel', [(-.19, v, 1.05), (-.215, v, 1.15), (-.17, y, 1.27), (-.108, y, 1.27)],
               .0045, seg=4, bend=3, density=.6)
        k.box(BODY, 'iron', (-.155, y - .03, 1.135), (-.115, y + .03, 1.195))
        k.box(BODY, 'rusty', (.115, y - .03, 1.13), (.165, y + .03, 1.19))
    k.pipe(BODY, 'iron', [(-.155, .46, 1.165), (-.155, 1.0, 1.165)], .03, seg=8, bend=1)
    k.pipe(BODY, 'black', [(-.155, .48, 1.165), (-.14, .38, 1.25), (0, .32, 1.36), (.12, .29, 1.40)], .032, seg=7, bend=3)
    for y, lo, hi, r in [(.47, .90, 1.08, .045), (.585, .88, 1.03, .038)]:
        k.cyl(BODY, 'paint', (-.235, y, lo), (-.235, y, hi), r, seg=10, bevel=.008)
        k.cyl(BODY, 'alu', (-.235, y, hi - .01), (-.235, y, hi + .025), r + .005, seg=10)
        k.box(BODY, 'iron', (-.24, y - .03, hi - .005), (-.115, y + .03, hi + .018))
        k.pipe(BODY, 'steel', [(-.235, y, hi + .02), (-.25, .66, 1.13), (-.22, .80, .99)], .005, seg=4, bend=3, density=.6)
    # Right: exhaust manifold and riser, generator, oil centrifuge, starter.
    k.pipe(BODY, 'rusty', [(.165, .47, 1.16), (.165, 1.0, 1.16)], .034, seg=8, bend=1)
    k.pipe(BODY, 'rusty', [(.165, .79, 1.17), (.195, .79, 1.26), (.20, .79, 1.40), (.20, .79, 1.64)], .034, seg=8, bend=3)
    k.cyl(BODY, 'iron', (.215, .93, .98), (.215, 1.06, .98), .06, seg=10, bevel=.01)
    k.cyl(BODY, 'steel', (.215, 1.05, .98), (.215, 1.125, .98), .035, seg=8)
    k.box(BODY, 'iron', (.12, .95, .93), (.17, 1.03, 1.0))
    k.lathe(BODY, 'alu', [(0, 0), (.055, 0), (.055, .165), (.04, .20), (.015, .21), (0, .21)], (.185, .62, .865), UP, 12)
    k.box(BODY, 'iron', (.12, .57, .86), (.17, .67, .92))
    k.cyl(BODY, 'iron', (.20, .39, .80), (.20, .68, .80), .055, seg=10, bevel=.01)
    k.cyl(BODY, 'iron', (.20, .45, .875), (.20, .60, .875), .028, seg=8)
    # Muffler drum, tail pipe, air cleaner with its pre-filter.
    k.cyl(BODY, 'rusty', (.20, .79, hood_top(.79) - .01), (.20, .79, hood_top(.79) + .012), .05, seg=10)
    k.lathe(BODY, 'rusty', [(0, 1.59), (.04, 1.59), (.045, 1.615), (.075, 1.64), (.075, 2.0), (.05, 2.025),
                            (.028, 2.035), (.028, 2.05), (0, 2.05)], (.20, .79, 0), UP, 16)
    k.pipe(BODY, 'rusty', [(.2, .79, 2.03), (.2, .79, 2.20), (.2, .778, 2.30), (.2, .745, 2.355), TIP], .024, seg=8, bend=3)
    k.cyl(BODY, 'black', (.16, .27, 1.14), (.16, .27, 1.52), .10, seg=10, density=.4)
    k.cyl(BODY, 'black', (.16, .27, 1.50), (.16, .27, 1.80), .035, seg=10)
    k.lathe(BODY, 'black', [(0, 1.775), (.03, 1.775), (.075, 1.80), (.085, 1.84), (.075, 1.89), (.03, 1.92), (0, 1.92)],
            (.16, .27, 0), UP, 14)


def hood(k):
    def ring(y, t, lo):
        top = hood_top(y) - t
        r = .05 - t * .8
        return [(x, y, z) for x, z in round_poly([(t - HOOD, lo), (HOOD - t, lo), (HOOD - t, top), (t - HOOD, top)],
                                                 [0, 0, r, r], 5)]

    # One solid: hollow, open below and to the cab; the sides are open at the engine.
    sheet = k.loft(None, 'paint', [ring(.05, 0, .98), ring(NOSE, 0, .98)])
    k.cut(sheet, k.loft(None, None, [ring(-.05, .02, .90), ring(NOSE - .02, .02, .90)]))
    side = round_poly([(-.10, .90), (1.14, .90), (1.14, 1.31), (.47, 1.31), (.42, 1.12), (-.10, 1.12)],
                      [0, 0, .03, .03, 0, 0], 3)
    k.cut(sheet, k.prism(None, None, side, 'x', -.40, .40))
    # The seam of the radiator housing.
    slot = k.box(None, None, (-.32, 1.162, .96), (.32, 1.168, 1.63))
    k.cut(slot, k.loft(None, None, [ring(1.14, .008, .90), ring(1.19, .008, .90)]))
    k.cut(sheet, slot)
    k.give(sheet, BODY)
    # Radiator core and cap.
    k.box(BODY, 'black', (-.29, 1.17, .99), (.29, 1.28, 1.561), density=.5)
    k.cyl(BODY, 'steel', (0, 1.42, hood_top(1.42) - .008), (0, 1.42, hood_top(1.42) + .028), .032, seg=10)
    # Grille: a light frame, two bars and nine slats on black.
    y = NOSE
    k.box(BODY, 'black', (-.235, y - .012, 1.03), (.235, y + .012, 1.51))
    rim = k.box(None, 'white', (-.25, y - .006, 1.015), (.25, y + .06, 1.525))
    k.cut(rim, k.box(None, 'white', (-.215, y - .05, 1.05), (.215, y + .1, 1.49)))
    k.give(rim, BODY)
    for i in range(9):
        z = 1.05 + (i + .5) * .44 / 9
        k.box(BODY, 'white', (-.225, y + .008, z - .007), (.225, y + .042, z + .007))
    for x in (-.072, .072):
        k.box(BODY, 'white', (x - .009, y + .006, 1.04), (x + .009, y + .05, 1.50))
    for s in SIDES:
        # Louvres and raised letters.
        for i in range(6):
            k.box(BODY, 'paint', (s * .296, .12 + i * .048, 1.36), (s * .307, .14 + i * .048, 1.52))
        for words, at, z, size in [('БЕЛАРУСЬ', .80, 1.46, .05), ('МТЗ-80', 1.40, 1.33, .07)]:
            k.text(BODY, 'alu', words, frame((s * (HOOD - .001), at, z), (s, 0, 0), (0, s, 0)), size, .004, bold=True, density=2)


def headlamps(k):
    for s in SIDES:
        # Bracket, indicator and two lamps: bowl, chrome ring, lens.
        k.box(BODY, 'paint', (s * .29, 1.47, 1.075), (s * .60, 1.50, 1.10))
        k.box(BODY, 'black', (s * .40, 1.465, 1.00), (s * .60, 1.535, 1.085))
        k.box(BODY, 'amber', (s * .415, 1.531, 1.012), (s * .585, 1.545, 1.066))
        for x in (.42, .58):
            c = (s * x, 1.55, 1.16)
            k.lathe(BODY, 'black', [(0, -.095), (.035, -.09), (.066, -.045), (.072, -.006), (0, -.006)], c, AHEAD, 12)
            k.lathe(BODY, 'chrome', [(.058, -.004), (.062, .008), (.069, .011), (.076, .005), (.076, -.008)], c, AHEAD, 12)
            k.lathe('lamp_front', 'lamp_front', [(0, 0), (.064, 0), (.05, .012), (.028, .02), (0, .023)], c, AHEAD, 12)


def fender_band(lo, hi):
    # Side outline (y, z) of a rear fender between two depths under its top skin.
    def path(o):
        r = .845 - o
        curve = [(REAR + r * cos(radians(a)), R_REAR + r * sin(radians(a))) for a in [12 + 78 * i / 14 for i in range(15)]]
        return curve + [(-1.50 + .3216 * o, 1.63 - o), (-1.96 + .583 * o, 1.30 - .8127 * o)]
    return path(lo) + path(hi)[::-1]


def fenders(k):
    for s in SIDES:
        # Sheet from the cab wall over the tyre, rubber edge and flaps.
        k.prism(BODY, 'paint', fender_band(0, .035), 'x', s * .55, s * .96)
        k.prism(BODY, 'rubber', fender_band(.015, .07), 'x', s * .945, s * .967)
        flap = [(REAR + r * cos(radians(a)), R_REAR + r * sin(radians(a)))
                for r, angles in ((.835, (-14, -7, 0, 7, 14)), (.815, (14, 7, 0, -7, -14))) for a in angles]
        k.prism(BODY, 'rubber', flap, 'x', s * .58, s * .95)
        k.box(BODY, 'rubber', (s * .60, -1.96, 1.03), (s * .95, -1.945, 1.29))
        # Rear lamp and indicator.
        k.box(BODY, 'black', (s * .66, -1.985, 1.29), (s * .93, -1.925, 1.385))
        for x, r, node, mat in [(.855, .036, 'lamp_rear', 'lamp_rear'), (.745, .032, BODY, 'amber')]:
            k.lathe(node, mat, [(0, 0), (r, 0), (r * .8, .01), (r * .4, .015), (0, .016)], (s * x, -1.981, 1.338), (0, -1, 0), 12)


def linkage(k):
    # Lift housing, rock shaft, lift arms and rods, lower links.
    k.box(BODY, 'grey', (-.17, -1.56, .96), (.17, -1.31, 1.13), bevel=.02, density=.6)
    k.cyl(BODY, 'steel', (-.27, -1.47, 1.09), (.27, -1.47, 1.09), .03, seg=8)
    for s in SIDES:
        k.pipe(BODY, 'grey', [(s * .25, -1.47, 1.09), (s * .28, -1.80, 1.17)], 0, seg=4, bend=1, flat=(.03, .014))
        k.pipe(BODY, 'steel', [(s * .28, -1.80, 1.17), (s * .335, -1.76, .535)], .014, seg=6, bend=1)
        k.cyl(BODY, 'grey', (s * .299, -1.786, .948), (s * .313, -1.776, .789), .024, seg=8)
        k.pipe(BODY, 'grey', [(s * .23, -1.26, .50), (s * .40, -2.06, .52)], 0, seg=4, bend=1, flat=(.035, .012))
        k.cyl(BODY, 'steel', (s * .37, -2.06, .52), (s * .43, -2.06, .52), .04, seg=10)
    # Top link, PTO shaft with its guard, drawbar.
    k.box(BODY, 'grey', (-.045, -1.61, .88), (.045, -1.54, 1.05))
    k.pipe(BODY, 'steel', [(0, -1.58, .97), (0, -2.02, .93)], .016, seg=6, bend=1)
    k.cyl(BODY, 'grey', (0, -1.70, .959), (0, -1.88, .943), .027, seg=8)
    k.cyl(BODY, 'steel', (-.035, -2.04, .93), (.035, -2.04, .93), .03, seg=8)
    k.cyl(BODY, 'steel', (0, -1.48, .68), (0, -1.61, .68), .024, seg=8)
    k.box(BODY, 'paint', (-.075, -1.63, .725), (.075, -1.49, .745))
    k.box(BODY, 'iron', (-.04, -1.66, .425), (.04, -1.20, .47))
    k.box(BODY, 'iron', (-.05, -1.70, .41), (.05, -1.64, .485))
    k.cyl(BODY, 'steel', (0, -1.675, .39), (0, -1.675, .51), .012, seg=6)
    # Hydraulic couplers with hoses, number plate.
    k.box(BODY, 'iron', (.19, -1.39, 1.06), (.37, -1.315, 1.13))
    for x in (.225, .28, .335):
        k.cyl(BODY, 'steel', (x, -1.38, 1.095), (x, -1.44, 1.095), .016, seg=6)
    k.pipe(BODY, 'rubber', [(.10, -1.48, 1.12), (.13, -1.47, 1.21), (.22, -1.40, 1.22), (.25, -1.36, 1.125)], .012, seg=6, bend=3)
    k.pipe(BODY, 'rubber', [(.06, -1.50, 1.12), (.11, -1.52, 1.24), (.29, -1.42, 1.24), (.31, -1.36, 1.125)], .012, seg=6, bend=3)
    k.box(BODY, 'plate', (-.46, -1.35, 1.24), (-.22, -1.324, 1.43))
    for words, z in [('12-34', 1.375), ('ЛАТ', 1.29)]:
        k.text(BODY, 'black', words, frame((-.34, -1.349, z), (0, -1, 0)), .078, .004, bold=True, density=2)


def arch(r):
    return [(REAR + r * cos(i * pi / 36), .785 + r * sin(i * pi / 36)) for i in range(3, 19)]


def cab(k):
    # Horizontal sections. The two cuts leave a closed wheel house.
    def shell(t):
        rings = []
        for z, w, front in [(1 + t, .670, .07), (1.60, .75, .07), (2.37 - t, .677, -.221)]:
            rings.append([(s * (w - t), y, z) for s, y in
                          [(-1, -1.33 + t), (1, -1.33 + t), (1, front - t), (-1, front - t)]])
        obj = k.loft(None, 'paint_in' if t else 'paint', rings)
        profile = [(-1.45, .72), (-.30, .72)] + arch(.816 + t) + [(-1.45, 1.601 + t)]
        for s in SIDES:
            k.cut(obj, k.prism(None, None, profile, 'x', s * (.567 - t), s * .86))
        return obj

    outer = shell(0)
    tree = k.tree(outer)
    k.cut(outer, shell(.035))
    k.give(outer, BODY)

    def window(n, points, axis, s, r, seal_node=BODY):
        poly = round_poly(points, r, 3)
        limit = (.53, .84) if axis == 'x' else ((-.30, .23) if s == 1 else (1.22, 1.42))
        k.cut(outer, k.prism(None, None, poly, axis, *(s * v for v in limit)))
        k.pane(n, poly, axis, s, tree, step=2, seal=.026, bar=.017, seal_node=seal_node)

    window(0, [(-.671, 1.642), (.671, 1.642), (.622, 2.285), (-.622, 2.285)], 'y', 1, .064)
    window(1, [(-.675, 1.68), (.675, 1.68), (.614, 2.289), (-.614, 2.289)], 'y', -1, .05)
    doors = []
    for s, node, n in [(-1, 'door_FL', 2), (1, 'door_FR', 3)]:
        window(0, [(s * u, z) for u, z in [(.374, 1.19), (.602, 1.19), (.644, 1.538), (.374, 1.538)]],
               'y', 1, .033)
        window(n, [(-.788, 1.671), (-.087, 1.671), (-.289, 2.269), (-.788, 2.269)], 'x', s, .05, node)
        window(n + 2, [(-1.254, 1.68), (-.922, 1.68), (-.922, 2.269), (-1.254, 2.269)], 'x', s, .044)
        doors.append((s, node))
    k.shells.append(k.copy(outer))
    k.door_way = {'FL': 1, 'FR': 1}
    outline = [(-.856, 1.63), (-.63, 1.532), (-.464, 1.38), (-.28, 1.073),
               (.009, 1.073), (.009, 1.593), (-.247, 2.324), (-.856, 2.324)]
    for s, node in doors:
        k.door_seal(tree, round_poly(outline, .022, 2), s)
        k.split_door(outer, k.prism(None, None, round_poly(outline, .022, 2), 'x', s * .59, s * .85), node)
        k.hinges[node] = (s * .717, -.856, 1.63)
        door_trim(k, node, s)

    # Rolled edge, rain channel and head lining.
    cap = []
    for z, w, back, front in [(2.34, .702, -1.354, -.175), (2.365, .724, -1.38, -.147),
                              (2.415, .708, -1.366, -.166), (2.452, .678, -1.335, -.193),
                              (2.47, .63, -1.30, -.236)]:
        cap.append([(x, y, z) for x, y in round_poly([(-w, back), (w, back), (w, front), (-w, front)], .086)])
    k.loft(BODY, 'paint', cap)
    k.box(BODY, 'lining', (-.646, -1.30, 2.307), (.646, -.227, 2.344), density=1.5)
    for s in SIDES:
        k.box(BODY, 'black', (s * .687, -1.323, 2.346), (s * .729, -.201, 2.362))
    # Wiper: it hangs from its motor at the top of the windshield.
    k.pipe(BODY, 'black', [(-.07, -.165, 2.315), (.10, skin(1.88) + .004, 1.88)], .008, seg=6, bend=1)
    k.pipe(BODY, 'seal', [(.03, skin(2.06) - .003, 2.06), (.17, skin(1.70) - .003, 1.70)], .007, seg=5, bend=1)
    k.cyl(BODY, 'iron', (-.07, -.225, 2.32), (-.07, -.15, 2.32), .026, seg=8)


def door_trim(k, node, s):
    for z in [1.71, 2.17]:
        x = s * (.756 - .095 * (z - 1.6))
        k.cyl(node, 'black', (x, -.856, z - .039), (x, -.856, z + .039), .02, seg=8)
    card = [(-.704, 1.54), (-.423, 1.344), (-.259, 1.119), (-.049, 1.119), (-.049, 1.57), (-.704, 1.57)]
    def inside(y, z, offset=0):
        return (s * (.715 + (z - 1.6) * .13333 - offset), y, z)
    k.loft(node, 'vinyl_b', [[inside(y, z, t) for y, z in card] for t in [-.008, .018]], density=1.6)
    k.pipe(node, 'plastic', [inside(y, z, t) for y, z, t in
                             [(-.48, 1.48, .01), (-.46, 1.478, .074), (-.224, 1.478, .074), (-.204, 1.48, .01)]],
           .016, seg=7, bend=1)
    k.pipe(node, 'steel', [inside(-.141, 1.34), inside(-.141, 1.34, .049), inside(-.221, 1.38, .049)],
           .012, seg=6, bend=1)
    k.cyl(node, 'bakelite', inside(-.221, 1.38, .04), inside(-.221, 1.38, .088), .019, seg=8)
    k.pipe(node, 'black', [(s * .734, -.072, 1.551), (s * .789, -.072, 1.551),
                           (s * .789, -.195, 1.551), (s * .733, -.195, 1.551)], .013, seg=7, bend=1)
    k.pipe(node, 'black', [(s * .731, -.07, 1.616), (s * .868, .026, 1.756),
                           (s * .868, .015, 2.146), (s * .685, -.247, 2.212)], .012, seg=6, bend=1)
    m = frame((s * .872, .017, 1.97), (-s * .46, -1, .04))
    for mat, w, h, a, b in [('black', .074, .146, -.036, .01), ('mirror', .064, .135, .004, .016)]:
        k.prism(node, mat, round_poly([(-w, -h), (w, -h), (w, h), (-w, h)], .023, 2), 'z', a, b, M=m)


def roof_lamps(k):
    # Two work lamps at each end of the roof cap.
    for s in SIDES:
        for y, way in [(-.135, 1), (-1.40, -1)]:
            c = (s * .48, y, 2.405)
            k.lathe(BODY, 'black', [(0, -.075), (.03, -.07), (.052, -.03), (.056, -.002), (.056, .004), (0, .004)], c, (0, way, 0), 8)
            k.lathe(BODY, 'bulb', [(0, 0), (.05, 0), (.04, .008), (.02, .013), (0, .014)], c, (0, way, 0), 8)


def dash(k):
    # Panel under the windshield: its face looks at the driver.
    n = Vector((0, -1, 1)).normalized()
    M = frame((0, -.11, 1.545), n)
    at = lambda u, v, h=0: M @ Vector((u, v, h))
    k.prism(BODY, 'black', [(.05, 1.30), (.05, 1.625), (-.03, 1.625), (-.19, 1.465), (-.19, 1.40), (-.10, 1.30)],
            'x', -.33, .33, density=2)
    k.box(BODY, 'grey', (-.30, -.105, -.01), (.30, .105, .003), M=M, density=2.5)
    k.box(BODY, 'black', (-.075, -.13, 1.03), (.075, .045, 1.32))
    for u, v, r, cell, scale in [
        (-.19, .015, .058, 0, dict(title='об/мин', hi=3000, step=500, divide=100, unit='x100', red=(2400, 3000), needle='needle_tach')),
        (-.055, .03, .048, 1, dict(title='км/ч', hi=40, step=10, minor=5, needle='needle_speed')),
        (.06, .055, .027, 2, dict(title='°C', lo=40, hi=120, step=40, red=(100, 120), still=.55)),
        (.135, .055, .027, 3, dict(title='масло', hi=6, step=2)),
        (.21, .055, .027, 4, dict(title='воздух', hi=10, step=5, still=.65)),
        (.0975, -.02, .027, 5, dict(title='А', lo=-30, hi=30, step=30, still=.55)),
        (.1725, -.02, .027, 6, dict(title='топливо', hi=1, step=.5, still=.7, numbers=False)),
    ]:
        small = r < .04
        k.dial(frame(at(u, v, .006), n), r, cell, bezel=None if small else 'chrome', **scale)
        if small:
            k.lathe(BODY, 'chrome', [(r * .985, -.004), (r, .006), (r * 1.1, .006), (r * 1.12, -.004)],
                    at(u, v, .006), n, 12, density=2)
    # Switch row, key, pilot lamps.
    for i in range(6):
        u = -.25 + i * .06
        k.cyl(BODY, 'steel', at(u, -.085, -.002), at(u, -.085, .009), .008, seg=6, density=2)
        k.cyl(BODY, 'steel', at(u, -.085, .006), at(u, -.077, .03), .003, seg=5, density=2)
    k.cyl(BODY, 'steel', at(.27, -.06, -.002), at(.27, -.06, .012), .014, seg=8, density=2)
    k.box(BODY, 'steel', (.267, -.072, .01), (.273, -.048, .032), M=M, density=2)
    for v, mat in [(.06, 'red'), (.03, 'amber'), (0, 'bulb')]:
        k.cyl(BODY, mat, at(.275, v, -.002), at(.275, v, .008), .007, seg=6, density=2)
    # Hand throttle at the right of the panel.
    k.pipe(BODY, 'steel', [(.27, -.17, 1.45), (.29, -.27, 1.50)], .006, seg=5, bend=1)
    k.cyl(BODY, 'bakelite', (.289, -.263, 1.497), (.292, -.285, 1.507), .014, seg=8)


def steering(k):
    # Column in the body; rim, three spokes, boss and horn button turn.
    u = Vector((1, 0, 0))
    v = AXIS.cross(u)
    c = HUB + AXIS * .05
    way = lambda a: u * cos(a) + v * sin(a)
    k.cyl(BODY, 'black', HUB - AXIS * .55, HUB - AXIS * .004, .024, seg=8)
    k.cyl(BODY, 'plastic', HUB - AXIS * .16, HUB - AXIS * .03, .04, seg=10)
    k.pipe('steering', 'bakelite', [c + way(tau * i / 24) * .21 for i in range(24)], .014, seg=6, bend=1, closed=True, density=2)
    for a in (-pi / 2, pi / 6, 5 * pi / 6):
        k.pipe('steering', 'bakelite', [HUB + AXIS * .012 + way(a) * .03, c + way(a) * .203], .009, seg=6, bend=1, density=2)
    k.lathe('steering', 'bakelite', [(0, -.012), (.046, -.012), (.046, .022), (.03, .04), (0, .04)], HUB, AXIS, 14, density=2)
    k.cyl('steering', 'plastic', HUB + AXIS * .034, HUB + AXIS * .052, .022, seg=10, density=2)
    k.origin['steering'] = tuple(HUB)
    k.axis['steering'] = tuple(AXIS)


def controls(k):
    def lever(points, r=.011, knob=.024):
        k.pipe(BODY, 'steel', points, r, seg=5, bend=2)
        top = Vector(points[-1])
        k.lathe(BODY, 'bakelite', [(0, -knob), (knob * .8, -knob * .6), (knob, 0), (knob * .8, knob * .6), (0, knob)], top, UP, 6)

    def pedal(x, y, z, w, mat):
        k.pipe(BODY, 'steel', [(x, .045, z - .10), (x, y + .055, z - .06), (x, y, z)], .008, seg=5, bend=3)
        k.box(BODY, mat, (-w, -.03, -.006), (w, .03, .006), M=frame((x, y, z), (0, -.6, .8)))

    # Floor: rubber mat and the tunnel of the gearbox.
    mat = [(-.52, -1.285), (.52, -1.285), (.52, -.355), (.625, -.355), (.625, .025), (-.625, .025), (-.625, -.355), (-.52, -.355)]
    k.prism(BODY, 'mat', mat, 'z', 1.027, 1.043)
    k.box(BODY, 'paint_in', (-.11, -.62, 1.024), (.11, -.10, 1.085), bevel=.02)
    # Gear lever with its boot, range lever, parking brake.
    k.cyl(BODY, 'rubber', (0, -.40, 1.075), (.005, -.405, 1.16), .05, .018, seg=10)
    lever([(0, -.40, 1.08), (.02, -.42, 1.20), (.12, -.47, 1.34), (.17, -.50, 1.43)])
    lever([(-.06, -.30, 1.07), (-.08, -.33, 1.20), (-.12, -.38, 1.30)], .009, .02)
    lever([(-.30, -.52, 1.035), (-.30, -.50, 1.18), (-.30, -.44, 1.32)], .009, .02)
    # Pedals: clutch, two brakes, throttle.
    pedal(-.20, -.115, 1.205, .04, 'rubber')
    pedal(.16, -.115, 1.205, .036, 'rubber')
    pedal(.245, -.115, 1.205, .036, 'rubber')
    k.cyl(BODY, 'steel', (.33, -.05, 1.035), (.33, -.075, 1.10), .008, seg=5)
    k.box(BODY, 'steel', (-.025, -.06, -.005), (.025, .06, .005), M=frame((.33, -.09, 1.105), (0, -.5, .866)))
    # Hydraulic console with three levers at the right wheel house.
    k.box(BODY, 'black', (.40, -.82, 1.021), (.54, -.44, 1.30))
    for y in (-.52, -.60, -.68):
        lever([(.47, y, 1.29), (.47, y + .02, 1.38), (.47, y + .06, 1.46)], .008, .018)


def seats(k):
    # Sprung seat of the driver.
    k.box(BODY, 'black', (-.15, -.97, 1.018), (.15, -.66, 1.12))
    k.box(BODY, 'rubber', (-.12, -.94, 1.11), (.12, -.69, 1.225))
    k.box(BODY, 'black', (-.215, -.985, 1.215), (.215, -.575, 1.25))
    k.box(BODY, 'vinyl', (-.225, -.965, 1.24), (.225, -.555, 1.345), bevel=.035, density=1.5)
    back = round_poly([(-.905, 1.31), (-.89, 1.36), (-.925, 1.70), (-.955, 1.735), (-1.005, 1.725), (-.985, 1.31)], .02, 3)
    k.prism(BODY, 'vinyl', back, 'x', -.215, .215, density=1.5)
    # Jump seat on the left wheel house: pad, back pad, wall plate and strut.
    x, y = JUMP.x, JUMP.y
    k.box(BODY, 'vinyl', (x - .04, y - .15, 1.31), (x + .18, y + .15, 1.365), bevel=.02)
    k.box(BODY, 'vinyl', (x - .04, y - .13, 1.42), (x - .005, y + .13, 1.58))
    k.box(BODY, 'black', (x - .04, y - .11, 1.05), (x, y + .11, 1.32))
    k.pipe(BODY, 'steel', [(x + .14, y, 1.32), (x - .02, y, 1.10)], .01, seg=5, bend=1)


def fittings(k):
    # Sun visor, cab fan, ceiling lamp, fire extinguisher.
    k.box(BODY, 'vinyl_b', (-.33, -.43, 2.282), (.33, -.27, 2.296))
    for s in SIDES:
        k.cyl(BODY, 'steel', (s * .25, -.29, 2.29), (s * .25, -.29, 2.315), .008, seg=6)
    k.cyl(BODY, 'black', (-.42, -.31, 2.21), (-.42, -.37, 2.19), .07, seg=12)
    k.cyl(BODY, 'steel', (-.42, -.305, 2.212), (-.42, -.27, 2.224), .03, seg=8)
    k.pipe(BODY, 'steel', [(-.42, -.28, 2.22), (-.42, -.29, 2.32)], .008, seg=5, bend=1)
    k.box(BODY, 'bulb', (-.05, -1.0, 2.296), (.05, -.92, 2.312))
    k.cyl(BODY, 'alu', (.60, -1.22, 1.63), (.60, -1.22, 1.90), .042, seg=10, bevel=.008)
    k.cyl(BODY, 'black', (.60, -1.22, 1.89), (.60, -1.22, 1.94), .015, seg=6)
    k.cyl(BODY, 'steel', (.60, -1.22, 1.76), (.60, -1.22, 1.78), .045, seg=10)
    k.box(BODY, 'steel', (.58, -1.30, 1.755), (.62, -1.25, 1.785))


def shell_boxes(k):
    # Closed boxes stop the bullets at the hood, engine, cast body, axles and fenders.
    boxes = [((-.30, .09, 1.31), (.30, NOSE, 1.58)), ((-.30, 1.15, .62), (.30, NOSE, 1.30)),
             ((-.14, .38, .50), (.14, 1.12, 1.30)), ((-.235, -1.52, .45), (.235, .38, .99)),
             ((-.55, 1.14, .47), (.55, 1.23, .60)), ((-.74, -1.26, .70), (.74, -1.11, .87))]
    boxes += [((s * .57, -1.49, 1.59), (s * .96, -1.0, 1.63)) for s in SIDES]
    for lo, hi in boxes:
        k.shells.append(k.box(None, None, lo, hi))


def build(Kit):
    k = Kit('mtz80', coat='2f62a3', mud=.95, seed=1, rust=.018)
    wheels(k)
    chassis(k)
    front_axle(k)
    engine(k)
    hood(k)
    headlamps(k)
    cab(k)
    roof_lamps(k)
    fenders(k)
    linkage(k)
    dash(k)
    steering(k)
    controls(k)
    seats(k)
    fittings(k)
    shell_boxes(k)
    eye = Vector((0, 0, .62))
    k.empties.update(
        seat_0=tuple(SEAT), eye_0=tuple(SEAT + eye + Vector((0, .05, 0))),
        seat_1=tuple(JUMP), eye_1=tuple(JUMP + eye), lean_1=(-.89, JUMP.y, JUMP.z + .67),
        exit_L=(-1.45, -.2, 0), exit_R=(1.45, -.2, 0), light_front=(0, NOSE + .06 + 7, 1.0),
        engine=(0, .75, 1.30), fuel=(-.38, -.65, .86), exhaust=TIP)
    return k
