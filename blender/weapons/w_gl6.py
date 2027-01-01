"""RG-6 (6G30): the 40 mm revolver grenade launcher with six chambers for the VOG-25 (the contract: gun_kit.py). The sizes come from the data sheet (690 mm
with the stock out, 145 mm wide, the barrel group 160 mm in front of the cylinder) and two photos of Commons (about 0.35 mm per pixel). The bore axis =
the axis of the upper chamber."""
from gun_kit import *

LENGTH = 690
MUZZLE, BUTT = 365.0, 365.0 - 690
CAL = 20.25                         # mm, the radius of the bore
PITCH = 45.0                        # the chambers stand so far from the axis of the cylinder
AXIS = -PITCH
TUBE = 36.0, 13.2                   # z and radius of the tube of the stock
NOTCH, POST, LINE = 236.0, 347.0, 66.0
BACK, FRONT = (37.0, 62.0), (207.0, 211.5)          # the two discs
SWING = 96.0                        # the front turns about the tube for the reload
BLACK, MATT, BLUE, PARK, POLY = 'enamel_black', 'blued_matt', 'blued', 'phosphate', 'polymer'


def disc(r, n=72):
    return [(r * math.cos(t), AXIS + r * math.sin(t)) for t in np.linspace(0, 2 * math.pi, n, endpoint=False)]


def tube_():
    z, r = TUBE
    c = (0, 0, z)
    # the fixed tube with its collars, the thinner tube of the stock
    lathe([(-96, 0), (-96, r + 0.8), (-95, r + 1.8), (-84, r + 1.8), (-83, r), (-20, r), (-19.4, r + 1.4), (-12, r + 1.4), (-11.4, r), (62, r), (150, r), (150.6, r + 1.2), (168, r + 1.2), (168.8, r + 0.4), (169, 0)], BLACK, 'Y', c, 44)
    cyl('Y', c, 10.6, -312, -90, BLACK, 0.8, 36)
    for y in (-150, -205, -260):                                           # the notches of the catch
        cyl('Z', (0, y, z), 2.6, -11.2, -8, 'dark', 0.2, 16)
    cyl('X', (0, 158, z), 3.6, -15.4, 15.4, PARK, 0.5, 20)
    for s in (-1, 1):
        cyl('X', (0, 128, z + 2), 3.4, *sorted((s * 11, s * (r + 0.15))), 'dark', 0.1, 20)
    # the clamp over the rear disc with its lever
    ext([(34, 18), (34, 46), (38, 51.5), (66, 51.5), (70, 46), (70, 18)], 'X', -15.6, 15.6, BLACK, 1.8, seg=3)
    for s in (-1, 1):
        ext([(40, 20), (64, 20), (64, 46), (40, 46)], 'X', *sorted((s * 15, s * 17.2)), MATT, 1.0, seg=2)
        slot_screw('X', (s * 17.0, 52, 27), 4.0, 1.2 * s, PARK, 1.2, deg=40 * s)
    cyl('X', (0, 46, 49), 3.8, -19, 19, PARK, 0.7, 20)
    ext([(42, 46), (50, 46), (58, 52.5), (84, 53.5), (84, 55.5), (56, 55.5), (44, 53)], 'X', -7, 7, PARK, 0.7)


def rear_disc():
    a, b = BACK
    # a pan with a rim, open to the cylinder
    hub = [(a, 0), (a, 64), (a + 1.6, 67.6), (a + 4, 69.8), (b - 1, 69.8), (b, 69.0), (b, 67.4), (a + 5.4, 67.0), (a + 4.2, 65.6), (a + 4.2, 0)]
    lathe(hub, MATT, 'Y', (0, 0, AXIS), 72)
    for i in range(6):
        t = math.radians(30 + 60 * i)
        pin_ = (29 * math.cos(t), a, AXIS + 29 * math.sin(t))
        cyl('Y', (pin_[0], 0, pin_[2]), 5.5, a - 1.3, a + 1, MATT, 0.8, 24)
    cyl('Y', (0, 0, AXIS), 9.5, a - 4.5, a + 6, PARK, 1.2, 32)
    slot_screw('Y', (0, a - 4.2, AXIS), 5.4, -1.2, PARK, 1.5, deg=15)
    cyl('Y', (0, 0, 0), 9.0, a - 1.8, a + 5.0, PARK, 0.6, 28)               # the firing pin block behind the upper chamber
    # the catch of the front below, like a small hook, and its spring housing
    ext([(a + 1, AXIS - 46), (a - 14, AXIS - 42), (a - 27, AXIS - 46), (a - 30, AXIS - 56), (a - 27.6, AXIS - 57), (a - 24.4, AXIS - 49.4), (a - 14, AXIS - 46.2), (a + 1, AXIS - 51)], 'X', -6.5, 6.5, PARK, 0.9, seg=2)
    cyl('Y', (9.5, 0, AXIS - 34), 4.6, a - 12, a + 1, PARK, 0.9, 22)


def frame():
    # the two plates of the trigger group with their round windows, the blocks between them
    for s in (-1, 1):
        holes = [ccyl('X', (0, 5, -8), 18.0, -40, 40, 44), ccyl('X', (0, -32, -5), 10.5, -40, 40, 36)]
        ext([(-78, 24), (-80, 12), (-58, -9), (-42, -24), (-14, -33), (14, -33), (34, -20), (40, -16), (40, 24)], 'X', *sorted((s * 6.4, s * 9.6)), BLACK, 0.9, seg=2, cuts=holes)
        lathe([(s * 6.0, 17.6), (s * 6.0, 20.2), (s * 10.6, 20.2), (s * 11.2, 19.6), (s * 11.2, 18.2), (s * 10.6, 17.6)], BLACK, 'X', (0, 5, -8), 44, closed=True)
        for y, z in ((-62, 15), (-52, -2), (27, -18), (30, 12), (-18, 17)):
            pin(*sorted((s * 8.5, s * 11.0)), y, z, 2.6, PARK)
    box((-7, 7), (-78, 40), (11, 25), BLACK, 0.8)
    box((-7, 7), (26, 40), (-22, 14), BLACK, 0.8)
    ext([(-78, 20), (-80, 12), (-58, -9), (-50, -16), (-44, -6), (-44, 20)], 'X', -7, 7, BLACK, 0.6)
    ext([(-14, -33), (14, -33), (22, -28), (18, -25.6), (-10, -27), (-16, -25), (-24, -28)], 'X', -7.4, 7.4, BLACK, 0.8, seg=2)
    # the flag of the safety at the left
    cyl('X', (0, 20, 8), 5.4, -13.6, -9, PARK, 0.8, 24)
    ext([(18, 5), (22, 5), (24, -8), (20, -9)], 'X', -13.4, -11, PARK, 0.8, seg=2)


def grip():
    st = [(18, -71, -27, 11.5), (12, -76, -26, 14), (4, -78, -26, 15), (-6, -74, -24, 14.8), (-18, -74, -25, 14.4), (-30, -79, -32, 14.5), (-44, -87, -39, 14.7), (-58, -97, -46, 14.9), (-70, -103, -52, 15),
          (-80, -107, -56, 15.2), (-86, -107, -56, 15.8), (-91, -104, -57, 15.3), (-94, -99, -60, 13)]
    loft([(z, 0, (a + b) / 2, w, (b - a) / 2, 4.6) for z, a, b, w in st], POLY, n=36, b=1.0)
    for s in (-1, 1):
        k = len(OUT)
        knurl(s * 15.0, (-11.5, 11.5), (-32, 32), POLY, 0.8, 2.4, s)
        box(sorted((s * 12, s * 15.02)), (-11.5, 11.5), (-32, 32), POLY, 0)
        moved(OUT[k:], Matrix.Translation((0, -66, -38)) @ Matrix.Rotation(math.radians(-26), 4, 'X') @ Matrix.Translation((0, 0, 0)))
    for i in range(5):
        rod([(x, -25.5 - 0.3 * i - 1.45 * max(0, 9 * i - 8) * 0.42, -14 - 9 * i) for x in (-10, 0, 10)], 1.2, POLY, 8, up=(0, 0, 1))
    slot_screw('Z', (0, -82, -93.6), 5.0, -1.2, PARK, 1.4, deg=30)


def butt():
    # the steel bracket, the thick rubber plate with its waist
    shape = spline([(-311, 52), (-309, 30), (-309, 4), (-306, -28), (-306, -50), (-312, -66), (-320, -66)], 5)
    ring = [(-322, 54)] + [(y, z) for y, z in shape] + [(-322, -64)]
    ext(ring, 'X', -13.5, 13.5, 'rubber', 2.6, seg=3, cuts=[cbox((-40, 40), (-316.5, -311), (z, z + 11)) for z in (-52, -33, -14, 5)])
    ext([(BUTT, 50), (BUTT + 5, 56), (-318, 56), (-318, -68), (BUTT + 5, -68), (BUTT, -62)], 'X', -15.5, 15.5, 'rubber', 2.4, seg=3)
    for i in range(9):
        box((-12.5, 12.5), (BUTT - 0.55, BUTT + 1), (-52 + i * 11.5, -48 + i * 11.5), 'rubber', 0.5)
    k = [(-312, 51), (-296, 51), (-292, 46), (-292, 24), (-297, 18), (-303, 4), (-306, -46), (-310, -46), (-310, 51)]
    ext(k, 'X', -11.5, 11.5, BLACK, 1.4, seg=2)
    slot_screw('X', (11.3, -301, 36), 3.6, 1.0, PARK, 1.2, deg=70)
    slot_screw('X', (-11.3, -301, 36), 3.6, -1.0, PARK, 1.2, deg=20)


def cylinder():
    a, b = BACK[1] - 14, FRONT[0] - 1.5
    for i in range(6):
        t = math.radians(90 + 60 * i)
        c = (PITCH * math.cos(t), 0, AXIS + PITCH * math.sin(t))
        r = 21.9
        lathe([(a, 0), (a, 18.5), (a + 1.2, 19.8), (a + 6, 19.8), (a + 7, r - 0.9), (a + 8, r), (a + 30, r), (a + 30.8, r - 0.6), (a + 32.6, r - 0.6), (a + 33.4, r), (a + 76, r), (a + 76.8, r - 0.6), (a + 80.2, r - 0.6),
               (a + 81, r), (b - 24, r), (b - 23.2, r + 0.75), (b - 0.8, r + 0.75), (b, r), (b, CAL + 0.4), (b - 0.5, CAL), (b - 92, CAL), (b - 92, 0)], MATT, 'Y', c, 44, black=(23,))
        for g in range(6):                                                 # the rifling at the mouth
            w = 2 * math.pi * g / 6
            box((-1.6, 1.6), (b - 40, b - 2), (-CAL - 0.6, -CAL + 0.55), MATT, 0, xf=Matrix.Translation(c) @ Matrix.Rotation(w, 4, 'Y'))
        n = i + 1                                                          # the number of the chamber: as many strokes
        for q in range(n):
            x = (q - (n - 1) / 2) * 2.0
            box((x - 0.45, x + 0.45), (a + 13, a + 20), (r - 0.4, r + 0.14), 'paint_white', 0, xf=Matrix.Translation(c) @ Matrix.Rotation(math.radians(-60 * i), 4, 'Y'))
        # webs between the chambers
        m = math.radians(120 + 60 * i)
        box((-4.5, 4.5), (a + 9, b - 2), (-2.6, 2.6), MATT, 0.6, xf=Matrix.Translation((38.5 * math.cos(m), 0, AXIS + 38.5 * math.sin(m))) @ Matrix.Rotation(-m, 4, 'Y'))
    cyl('Y', (0, 0, AXIS), 24.5, a + 1, b - 3, MATT, 1.0, 40)
    gear('Y', (0, 0, AXIS), 27, a - 0.5, a + 5, PARK, 6, 5.0, 0.8)
    take('mag', axis=[0, 1, 0], hinge=[0, 0, AXIS / 1000], step=60.0)


def front():
    a, b = FRONT
    hole = lathe([(a - 3, 0), (a - 3, CAL), (b + 3, CAL), (b + 3, 0)], None, 'Y', (0, 0, 0), 40, keep=False)
    # the front disc with its pressed rays, a flange at its edge
    flat = ext(disc(69.5), 'Y', a, b - 1.2, MATT, 0.6, limit=40, cuts=[hole])
    lathe([(a - 4, 68.2), (a - 4, 70.0), (b - 0.6, 70.0), (b + 0.2, 69.2), (b + 0.2, 66.0), (b - 1, 65.4), (a, 65.4), (a, 68.2)], MATT, 'Y', (0, 0, AXIS), 72, closed=True)
    for i in range(6):
        m = math.radians(120 + 60 * i)
        if i in (0, 5):
            continue
        k = len(OUT)
        body_y(-58, -18, [(-58, 0.6), (-38, 2.6), (-18, 2.2)], [(-58, -2), (-18, -2)], [(-58, 5), (-38, 10), (-18, 13)], MATT, p=2.2, step=5, n=20, ends=0.8)
        # from "along y, up z" to a ray on the disc: y -> out from the hub, z -> to the front
        xf = Matrix(((0, -math.cos(m), 0, 0), (0, 0, 1, b - 1.3), (0, -math.sin(m), 0, AXIS), (0, 0, 0, 1))) @ Matrix(((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
        for o in OUT[k:]:
            for v in o.data.vertices:
                x, y, z = v.co
                v.co = (-y * math.cos(m) - x * math.sin(m), b - 1.3 + z, AXIS - y * math.sin(m) + x * math.cos(m))
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(o.data)
            bm.free()
    cyl('Y', (0, 0, AXIS), 12.5, b - 2, b + 2.4, MATT, 1.0, 36)
    cyl('Y', (0, 0, AXIS), 7.6, b + 1, b + 4.6, PARK, 0.9, 6)
    slot_screw('Y', (0, b + 4.2, AXIS), 4.0, 1.0, PARK, 1.2, deg=25)
    # the barrel with its weld, the collar to the tube
    r = 23.0
    lathe([(b - 3, CAL + 0.1), (b - 3, r + 2.6), (b - 0.5, r + 3.2), (b + 2.5, r + 2.4), (b + 4.5, r + 0.4), (b + 30, r), (MUZZLE - 1, r), (MUZZLE, r - 1), (MUZZLE, CAL + 0.9), (MUZZLE - 0.8, CAL), (b + 60, CAL)], BLACK, 'Y', (0, 0, 0), 56, closed=True, black=(9, 10))
    for g in range(12):
        box((-1.9, 1.9), (MUZZLE - 60, MUZZLE - 1.4), (-CAL - 0.5, -CAL + 0.6), MATT, 0, xf=Matrix.Rotation(2 * math.pi * g / 12, 4, 'Y'))
    z = TUBE[0]
    lathe([(169.6, 10), (169.6, 14.4), (170.4, 15.2), (196, 15.2), (197, 14.2), (197, 10)], BLACK, 'Y', (0, 0, z), 44, closed=True)
    cyl('Y', (0, 0, z), 11.5, 168, 214, BLACK, 1.0, 36)
    ext([(172, 20), (218, 20), (214, 44), (206, 48.5), (176, 48.5), (172, 46)], 'X', -9, 9, BLACK, 1.4, seg=2)
    slot_screw('X', (8.8, 190, 30), 3.4, 1.0, PARK, 1.1, deg=10)
    # the bar below that closes on the rear disc
    strap(spline([(0, b - 1, AXIS - 62), (0, b + 1.5, AXIS - 68), (0, b - 2, AXIS - 73), (0, b - 14, AXIS - 75.5), (0, 130, AXIS - 76.5), (0, 62, AXIS - 75), (0, 44, AXIS - 74)], 6), 11, 4.2, BLACK, 1.2)
    cyl('Z', (0, 50, 0), 5.0, AXIS - 78.5, AXIS - 70, PARK, 0.8, 24)
    # the front grip with its rings
    y = 302
    lathe([(-122, 0), (-122, 10.6), (-120, 12.4), (-110, 13.6), (-109, 14.6), (-106, 15.6), (-103, 14.6), (-101, 13.9), (-99, 14.8), (-96, 15.8), (-93, 14.8), (-91, 14.0), (-89, 14.9), (-86, 15.9), (-83, 14.9), (-81, 14.1), (-79, 15.0), (-76, 16.0), (-73, 15.0),
           (-70, 14.4), (-52, 15.6), (-38, 15.0), (-30, 15.6), (-26, 18), (-24, 19), (-20, 19), (-20, 0)], POLY, 'Z', (0, y, 0), 36)
    ext([(y - 30, -17), (y + 26, -17), (y + 22, -26), (y + 14, -30), (y - 16, -30), (y - 26, -26)], 'X', -12, 12, POLY, 2.4, seg=3)
    # a badge with the number on the left
    body_y(258, 276, [(258, 5.5), (276, 5.5)], [(258, -5.5), (276, -5.5)], [(258, 3), (276, 3)], MATT, p=2.2, cx=-22.6, step=3, n=20, ends=0.6)
    sights()
    take('barrels', axis=[0, 1, 0], hinge=[0, 0, TUBE[0] / 1000], travel=SWING)


def sights():
    # the folding front post in its frame
    for s in (-1, 1):
        ext([(336, 20), (358, 20), (358, 34), (352, 38), (342, 38), (336, 34)], 'X', *sorted((s * 7.6, s * 10.4)), BLACK, 0.9, seg=2)
    cyl('X', (0, 347, 31), 3.4, -12.4, 12.4, PARK, 0.7, 22)
    ext([(-7.2, 26), (7.2, 26), (7.2, 52), (5.4, 55), (-5.4, 55), (-7.2, 52)], 'Y', 342, 352, BLACK, 1.0, seg=2, cuts=[cbox((-3.0, 3.0), (330, 360), (37, 47))])
    for s in (-1, 1):
        ext([(s * 7.4, 50), (s * 5.2, 50), (s * 7.4, 58), (s * 9.0, 68), (s * 9.0, 74), (s * 11.0, 74), (s * 11.0, 66), (s * 9.4, 56)], 'Y', 342.5, 351.5, BLACK, 0.6)
    lathe([(54, 0), (54, 2.5), (60, 2.1), (LINE, 1.5), (LINE, 0)], PARK, 'Z', (0, POST, 0), 18)
    # the ladder leans a little to the rear; the lowest notch is the direct aim
    for s in (-1, 1):
        ext([(214, 20), (246, 20), (244, 38), (238, 44), (226, 44), (218, 36)], 'X', *sorted((s * 11.4, s * 14.4)), BLACK, 0.9, seg=2)
    cyl('X', (0, 234, 36), 3.6, -16.4, 16.4, PARK, 0.7, 22)
    lean = lambda z: NOTCH - 0.22 * (z - LINE)
    for s in (-1, 1):
        rail = [(lean(30) + 3, 30), (lean(118) + 2, 118), (lean(118) - 2.4, 118), (lean(60) - 4, 60), (lean(30) - 5, 30)]
        ext(rail, 'X', *sorted((s * 8.6, s * 11.0)), BLACK, 0.7)
        for i in range(5):                                                 # the teeth of the other distances
            zz = 76 + i * 8.0
            ext([(s * 8.8, zz - 2.6), (s * 8.8, zz + 2.6), (s * 5.2, zz)], 'Y', lean(zz) - 1.4, lean(zz) + 1.4, BLACK, 0.2)
    ext([(-10, 115), (10, 115), (10, 119), (-10, 119)], 'Y', lean(117) - 4, lean(117) + 1.6, BLACK, 0.7)
    n = 1.5
    u = [(-9, 48), (9, 48), (9, LINE), (n, LINE), (n, LINE - 1.5)] + [(n * math.cos(a), LINE - 1.5 - n * math.sin(a)) for a in np.radians((30, 60, 90, 120, 150))] + [(-n, LINE - 1.5), (-n, LINE), (-9, LINE)]
    ext(u, 'Y', NOTCH - 1.3, NOTCH + 1.3, BLACK, 0)
    box((-9, 9), (232, 243), (33, 49), BLACK, 0.9)


def grenade():
    """One VOG-25 before the mouth of the upper chamber, its fuze to the front. It goes back into the chamber by `travel`."""
    y = FRONT[0] + 6
    lathe([(y, 0), (y, 9), (y + 0.8, 15.5), (y + 4, 16.4), (y + 5, 19.2), (y + 18, 19.4), (y + 18.6, 20.0), (y + 22, 20.0), (y + 22.6, 19.5), (y + 62, 19.5), (y + 62.6, 19.0), (y + 64, 19.0), (y + 66, 18.6), (y + 66, 0)], 'lacquer', 'Y', (0, 0, 0), 40)
    lathe([(y + 65, 0), (y + 65, 18.4), (y + 76, 17.4), (y + 84, 15.0), (y + 90, 12.2), (y + 92, 11.4), (y + 92, 9.6), (y + 98, 9.0), (y + 101, 7.4), (y + 102, 4.5), (y + 102, 0)], 'bare', 'Y', (0, 0, 0), 40)
    for i in range(12):
        box((-1.8, 1.8), (y + 7, y + 17), (18.8, 20.1), 'lacquer', 0.3, xf=Matrix.Rotation(2 * math.pi * i / 12, 4, 'Y'))
    for i in range(4):
        cyl('Y', (9.5 * math.cos(i * math.pi / 2), 0, 9.5 * math.sin(i * math.pi / 2)), 2.0, y - 0.3, y + 1, 'dark', 0.1, 12)
    take('round', travel=0.112)


def trigger():
    sweep(spline([(0, 8, 12), (0, 5, 4), (0, 1, -4), (0, 1.4, -12), (0, 6, -19), (0, 9, -21.5)], 5), rrect(0, 0, 8.4, 4.0, 1.6, 3), PARK)
    take('trigger', hinge=[0, 0.009, 0.014], travel=-14.0)


def model():
    tube_()
    rear_disc()
    frame()
    grip()
    butt()
    low = min(v.co.y for o in OUT for v in o.data.vertices)
    take('body')
    cylinder()
    front()
    high = max(v.co.y for o in PARTS['barrels'][0] for v in o.data.vertices)
    trigger()
    grenade()
    return dict(muzzle=(0, MUZZLE, 0), sight=(0, POST, LINE), eye=(0, -150, LINE), mounts=dict(muzzle=(0, MUZZLE, 0)),
                grips=dict(grip_r=((15, -92, -42), (-0.019, 0.988, 0.153), (-0.986, -0.044, 0.159)), grip_l=((-6, 288, -62), (0.85, 0.50, 0.15), (0.1, 0.95, 0.1))),
                checks=[('length', high - low, LENGTH)])
