"""TOZ-34: over-and-under shotgun 12/70 of Tula, two triggers, walnut (the contract: gun_kit.py). Bore axis = the middle between the barrels."""
from gun_kit import *

LENGTH, BARREL = 1160, 711
FACE = 60.0                       # the breech face; y = 0 over the front trigger
MUZZLE, BUTT = FACE + BARREL, FACE + BARREL - LENGTH
GAP = 11.5, 10.5                  # the axis of each barrel from the middle: at the breech, at the muzzle
HINGE = 103.0, -30.0              # y, z of the pin
OPEN = -38.0                      # degrees about +X: the muzzle goes down
RIB, LINE = 27.4, 30.0            # the top of the rib, the top of the bead
STEEL_, WOOD = 'nickel', 'walnut'

TOP = [(14, -2), (-20, -4), (-50, -10), (-85, -17), (-112, -19), (-130, -15), (-148, -10.5), (-170, -10.5), (-260, -19), (-372, -31)]
BELLY = [(14, -39), (-30, -42), (-62, -47), (-92, -58), (-116, -75), (-134, -89), (-150, -93), (-163, -90), (-176, -82), (-200, -80), (-290, -117), (-372, -157)]
SIDE = [(14, 40.6), (-25, 39), (-55, 35.5), (-85, 34), (-115, 36), (-150, 36.5), (-190, 37), (-260, 43), (-330, 44), (-372, 41)]
FORE_LOW = [(114, -41), (135, -42), (200, -40), (290, -36), (345, -32), (370, -27)]
FORE_W = [(114, 44), (150, 45), (230, 43.5), (320, 40), (355, 36), (370, 30)]


def spiral(at, r, turns, x, side, start=0.0, w=0.55):
    """One scroll of the engraving on a flat side."""
    n = int(turns * 14)
    way = []
    for i in range(n + 1):
        k = i / n
        a = start + k * turns * 2 * math.pi
        q = r * (1 - 0.86 * k)
        way.append((x * side, at[0] + q * math.cos(a), at[1] + q * math.sin(a)))
    rod(way, w, STEEL_, 6)


def receiver():
    y, z = HINGE
    knuckle = [(y + 12.5 * math.cos(t), z + 12.5 * math.sin(t)) for t in np.radians(np.linspace(-92, 62, 12))]
    plates = ext([(-6, -38.5)] + knuckle + [(84, -9), (64, 3.0), (52, 6), (8, 2), (-6, -4)], 'X', -21, 21, STEEL_, 2.4, seg=3, limit=40,
                 cuts=[cbox((-14.9, 14.9), (FACE, 130), (-37.5, 60))])
    # the breech: the round shield behind the two barrels, falling to the tang
    body_y(FACE - 0.3, -4, [(60, 24.6), (51, 24.2), (42, 20), (30, 11), (14, 3.5), (-4, 0)], [(60, -39), (-4, -39)],
           [(60, 41.6), (45, 41.9), (20, 41.8), (-4, 40.4)], STEEL_, p=[(60, 2.5), (30, 3), (-4, 3.6)], p_low=5, step=4, n=44, ends=0.8)
    for s in (-1, 1):                                                      # the hinge pins
        slot_screw('X', (21 * s, y, z), 6.5, 0.9 * s, STEEL_, deg=20)
        pin(*sorted((20.2 * s, 21.9 * s)), -1 + 24, -20, 2.4, STEEL_)
    for dz, r in ((GAP[0], 4.2), (-GAP[0], 4.2)):                          # bushings of the firing pins
        cyl('Y', (0, 0, dz), r, FACE - 2, FACE + 0.25, 'white_steel', 0.3, 24)
        cyl('Y', (0, 0, dz), 1.1, FACE - 2, FACE + 0.45, 'bare', 0.2, 12)
    # the floor of the trough with the slots of the lugs
    box((-15.2, 15.2), (FACE - 1, 92), (-39, -36.4), STEEL_, 0.5, cuts=[cbox((-6.6, 6.6), (66, 84), (-38, -30))])
    # engraving: a medallion of scrolls, a dotted border, lines on the shield
    for s in (-1, 1):
        x = 21.05
        ring = [(x * s, 37 + 27 * math.cos(t), -18 + 12.5 * math.sin(t) - 0.0 * math.cos(t)) for t in np.linspace(0, 2 * math.pi, 48, endpoint=False)]
        rod(ring, 0.6, STEEL_, 6, closed=True)
        rod([(x * s, 37 + 24.4 * math.cos(t), -18 + 10.4 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 44, endpoint=False)], 0.35, STEEL_, 5, closed=True)
        for (a, b), r, t, st in (((37, -18), 6.4, 2.2, 0.5), ((25, -15), 4.3, 1.8, 2.0), ((26, -22), 3.6, 1.7, 4.0), ((49, -21), 4.3, 1.8, 5.1),
                                 ((48, -14), 3.6, 1.7, 1.0), ((18.5, -18), 2.4, 1.4, 3.0), ((55.5, -18), 2.4, 1.4, 0.0), ((37, -10.6), 2.2, 1.5, 1.5), ((37, -25.6), 2.2, 1.5, 4.5)):
            spiral((a, b), r, t, x, s, st, 0.5)
        for (ay, az), (by, bz) in (((4, -35.2), (98, -37.6)), ((76, -8), (100, -21)), ((6, -1.4), (58, 1.6))):
            n = int(math.hypot(by - ay, bz - az) / 3)
            for i in range(n):
                k = (i + 0.5) / n
                p = ay + (by - ay) * k, az + (bz - az) * k
                lathe([(x * s - 0.5 * s, 0), (x * s - 0.5 * s, 0.75), (x * s + 0.2 * s, 0.6), (x * s + 0.35 * s, 0)], STEEL_, 'X', (0, *p), 8)
    return plates


def lever():
    """The top lever on its pivot, the tang with its screw, the slide of the safety."""
    k = len(OUT)
    lathe([(-4, 0), (-4, 8.2), (2.2, 8.2), (3.4, 6.8), (3.9, 3), (3.9, 0)], STEEL_, 'Z', (0, 30, 10.5), 32)
    body_y(33, -13, [(33, 14.4), (20, 12.6), (4, 9.0), (-8, 8.6), (-13, 7.6)], [(33, 9), (20, 5), (4, 3), (-8, 3.2), (-13, 4)],
           [(33, 9), (20, 8.2), (6, 8.4), (-5, 13), (-10, 12.5), (-13, 8)], STEEL_, p=2.6, step=2.5, n=24, ends=1.2)
    for i in range(5):
        box((-4.6, 4.6), (-10.5 + i * 2.2, -9.5 + i * 2.2), (8.1, 9.2 if i else 8.9), STEEL_, 0.3)
    slot_screw('Z', (0, 30, 14.2), 3.2, 0.8, STEEL_, deg=40)
    body_y(4, -58, [(4, 0.9), (-20, -2.6), (-50, -8.8), (-58, -11)], [(4, -6), (-58, -17)], [(4, 15), (-20, 12), (-50, 10), (-58, 7)], STEEL_, p=4, step=4, n=20, ends=1)
    body_y(-25, -41, [(-25, 0.0), (-33, 0.6), (-41, -3.6)], [(-25, -6), (-41, -10)], [(-25, 7), (-33, 8), (-41, 7)], 'blued', p=3.4, step=2, n=20, ends=0.8)
    for i in range(4):
        box((-3.1, 3.1), (-36.5 + i * 2.6, -35.4 + i * 2.6), (-2.6, 0.75 - 0.10 * abs(i - 2) * 2), 'blued', 0.25)
    slot_screw('Z', (0, -50, -8.9), 3.4, 0.7, STEEL_, deg=70)
    return OUT[k:]


def stock():
    wood = body_y(12, -372.5, TOP, BELLY, SIDE, WOOD, p=[(12, 4.2), (-30, 2.9), (-85, 2.1), (-372, 2.0)], p_low=[(12, 4.5), (-40, 2.6), (-130, 2.3), (-372, 2.6)],
                  step=4.5, n=48, ends=0.8)
    panels = []
    for s in (-1, 1):                                                      # the raised drop-shaped panels behind the receiver
        panels.append(body_y(13, -82, [(13, -4), (-20, -7), (-50, -15), (-74, -25), (-82, -29)], [(13, -37.5), (-20, -39), (-50, -38), (-74, -33), (-82, -30)],
                             [(13, 7.4), (-20, 8.6), (-50, 8.4), (-74, 5), (-82, 2)], WOOD, p=3.0, cx=17.0 * s, step=4, n=32, ends=0.8))
        for v in panels[-1].data.vertices:                                 # it follows the wrist
            v.co.x -= s * max(0, (-v.co.y - 10)) * 0.045
        checker([wood], [(-88, -28), (-106, -24), (-142, -33), (-152, -56), (-140, -78), (-122, -66), (-104, -50)], s, 'walnut_cut', 2.1, 0.65)
    # the cheek piece on the left
    body_y(-175, -345, [(-175, -20), (-205, -16), (-300, -25), (-345, -36)], [(-175, -36), (-205, -62), (-300, -74), (-345, -50)],
           [(-175, 4), (-205, 15), (-300, 16), (-345, 4)], WOOD, p=2.0, cx=-16.0, step=6, n=32, ends=1.2)
    # the recoil pad: spacer, rubber with its vents
    def plate(y0, y1, grow, m, b, **kw):
        t0, b0 = curve(TOP, -372) + grow, curve(BELLY, -372) - grow
        return ext([(x * 1.0, z) for x, z in rrect(0, (t0 + b0) / 2, 41 + 2 * grow, t0 - b0, 17, 8)], 'Y', y0, y1, m, b, seg=3, **kw)
    plate(-375.4, -371.8, 0.15, 'polymer', 0.4)
    plate(BUTT, -374.8, 0.2, 'rubber', 2.6, cuts=[cbox((-40, 40), (-385.6, -378.4), (z, z + 6.4)) for z in range(-142, -46, 12)])
    for z in (-58, -130):
        cyl('Y', (0, 0, z), 3.4, BUTT + 2, BUTT - 0.05, 'dark', 0.1, 16)
    # the sling swivel
    k = len(OUT)
    cyl('Z', (0, -292, 0), 4.6, -122.5, -116, 'blued', 0.6, 20)
    cyl('X', (0, -292, -125), 3.2, -3.6, 3.6, 'blued', 0.5, 20)
    rod([(x, -292 + y, -125) for x, y in rrect(0, -7.5, 29, 15, 5, 4)], 1.5, 'blued', 10, closed=True, up=(0, 0, 1))
    moved(OUT[k:], turn('X', 22, (0, -292, -118)))


def guard():
    way = spline([(0, 47, -38), (0, 42, -43), (0, 39, -54), (0, 30, -66), (0, 12, -72.5), (0, -10, -72), (0, -32, -65), (0, -47, -55.5), (0, -62, -51),
                  (0, -84, -57), (0, -104, -68.5)], 6)
    n = len(way)
    secs = []
    for i, p in enumerate(way):
        a, c = Vector(way[max(0, i - 1)]), Vector(way[min(n - 1, i + 1)])
        t = (c - a).normalized()
        v = t.cross(Vector((1, 0, 0))).normalized()
        k = i / (n - 1)
        w = curve([(0, 7), (0.1, 9), (0.3, 11.5), (0.6, 11.5), (0.75, 9), (0.95, 8), (1, 4)], k)
        secs.append([tuple(Vector(p) + Vector((1, 0, 0)) * q[0] + v * q[1]) for q in rrect(0, 0, w, 2.7, 1.2, 3)])
    rings(secs, 'blued')
    box((-6, 6), (38, 60), (-41.6, -38), 'blued', 1.2, seg=2)
    slot_screw('Z', (0, 52, -41.4), 3.4, -0.7, 'blued', deg=10)
    slot_screw('Z', (0, -92, -62.2), 2.8, -1.3, 'blued', deg=0)
    box((-8, 8), (-44, 24), (-41.2, -37), 'blued', 1.4, seg=2)            # the trigger plate


def trigger(y, role):
    way = spline([(0, y + 2, -36), (0, y + 0.5, -42), (0, y - 0.5, -48), (0, y + 1.5, -55), (0, y + 6, -61), (0, y + 10, -63.5)], 5)
    n = len(way)
    secs = []
    for i, p in enumerate(way):
        a, c = Vector(way[max(0, i - 1)]), Vector(way[min(n - 1, i + 1)])
        v = (c - a).normalized().cross(Vector((1, 0, 0))).normalized()
        k = i / (n - 1)
        w, t = curve([(0, 4.5), (0.35, 6.4), (0.8, 6.8), (1, 4.6)], k), curve([(0, 6), (0.3, 3.6), (1, 2.2)], k)
        secs.append([tuple(Vector(p) + Vector((1, 0, 0)) * q[0] + v * q[1]) for q in rrect(0, 0, w, t, min(w, t) * 0.42, 3)])
    rings(secs, STEEL_)
    take(role, hinge=[0, (y + 4) / 1000, -0.034], travel=-9.0)


def barrels():
    tubes = []
    for s in (1, -1):
        def half(at, **kw):
            o = lathe(at, 'blued', 'Y', (0, 0, 0), 48, **kw)
            o.data.transform(Matrix(((1, 0, 0, 0), (0, 1, 0, 0), (0, s * (GAP[1] - GAP[0]) / (MUZZLE - FACE), 1, s * (GAP[0] + FACE * (GAP[0] - GAP[1]) / (MUZZLE - FACE))), (0, 0, 0, 1))))
            return o
        r = [(130, 13.45), (190, 12.9), (300, 11.9), (450, 11.1), (600, 10.8), (MUZZLE - 0.8, 10.75)]
        tubes.append(half([(130, 0)] + r + [(MUZZLE, 10.0), (MUZZLE, 9.5), (MUZZLE - 0.5, 9.1), (MUZZLE - 70, 9.1), (MUZZLE - 70, 0)], black=(9, 10)))
    # the monoblock: round above and below, flat flanks, the two chambers
    sec = [(13.9 * math.cos(t), 11.6 + 13.9 * math.sin(t)) for t in np.radians(np.linspace(0, 180, 19))] + \
          [(13.9 * math.cos(t), -11.6 + 13.9 * math.sin(t)) for t in np.radians(np.linspace(180, 360, 19))]
    holes = []
    for s in (1, -1):
        holes.append(lathe([(FACE - 2, 0), (FACE - 2, 11.35), (FACE + 2.0, 11.35), (FACE + 2.0, 10.35), (FACE + 76, 10.2), (FACE + 76, 0)], None, 'Y', (0, 0, s * GAP[0]), 36, keep=False))
    block = ext(sec, 'Y', FACE + 0.35, 140, 'blued', 0.5, cuts=holes)
    for s in (1, -1):
        cyl('Y', (0, 0, s * GAP[0]), 10.5, FACE + 74, FACE + 76.5, 'dark', 0.1, 24)
        # the ejectors: a segment of the rim on each side
        for q in (-1, 1):
            ext([(q * x, s * GAP[0] + z) for x, z in ((10.2, -3.4), (13.3, -3.4), (13.3, 3.4), (10.2, 3.4))], 'Y', FACE + 0.1, FACE + 9, 'white_steel', 0.3)
    # the flanks with the step that closes the receiver, the lugs, the hook round the pin
    for s in (-1, 1):
        ext([(FACE + 0.8, -24), (112, -24), (112, -17), (84, -7), (FACE + 0.8, 3)], 'X', *sorted((13 * s, 14.75 * s)), 'blued', 0.4)
    y, z = HINGE
    arc = [(y + 7.0 * math.cos(t), z + 7.0 * math.sin(t)) for t in np.radians(np.linspace(-100, 100, 12))]
    ext([(FACE + 1.6, -20), (FACE + 1.6, -33), (FACE + 4, -35.6), (78, -35.6), (80, -31), (87, -31), (89, -35.8)] + [(y - 7, -36.2)] + arc[::1] + [(y + 2, -20)],
        'X', -5.9, 5.9, 'white_steel', 0.5)
    box((-4, 4), (y + 4, 140), (-29, -20), 'blued', 0.5)
    # ribs at the sides between the barrels, the ventilated rib
    for s in (-1, 1):
        ext([(s * 3.2, -1.5), (s * 7.6, -3.6), (s * 7.6, 3.6), (s * 3.2, 1.5)], 'Y', 138, MUZZLE - 1.2, 'blued', 0.4)
    ext([(-3.5, RIB - 2.3), (3.5, RIB - 2.3), (3.5, RIB - 0.35), (3.15, RIB), (-3.15, RIB), (-3.5, RIB - 0.35)], 'Y', FACE + 1, MUZZLE - 1, 'blued_matt', 0)
    for i in range(int((BARREL - 8) / 2.5)):                               # the serrations against glare
        yy = FACE + 4 + i * 2.5
        box((-3.0, 3.0), (yy, yy + 1.1), (RIB - 0.4, RIB + 0.16), 'blued_matt', 0)
    yy = 78.0
    while yy < MUZZLE - 4:
        r = 13.4 - 2.65 * min(1, (yy - FACE) / 450)
        low = GAP[0] + (GAP[1] - GAP[0]) * (yy - FACE) / (MUZZLE - FACE) + r - 1.0
        if RIB - 2.3 - low > 0.5:
            ext([(yy - 5.5, low), (yy + 5.5, low), (yy + 3.4, RIB - 2.0), (yy - 3.4, RIB - 2.0)], 'X', -2.7, 2.7, 'blued', 0.4)
        yy += 30.0
    box((-3.4, 3.4), (FACE + 1, 76), (24, RIB - 2), 'blued', 0.4)
    yb = MUZZLE - 5                                                        # the bead
    cyl('Z', (0, yb, 0), 1.15, RIB - 1, RIB + 1.2, 'brass', 0.1, 16)
    lathe([(-1.5 + 3 * (1 - math.cos(t)) / 2, 1.5 * math.sin(t)) if 0 < t < math.pi else ((-1.5 if t == 0 else 1.5), 0) for t in [math.pi * i / 10 for i in range(11)]],
          'brass', 'Z', (0, yb, LINE - 1.5), 20)
    forend()
    # the front sling swivel
    k = len(OUT)
    zz = -GAP[1] - 10.9
    box((-4, 4), (452, 474), (zz - 2.4, zz + 1.6), 'blued', 0.9, seg=2)
    cyl('X', (0, 463, zz - 5.2), 3.3, -3.8, 3.8, 'blued', 0.5, 20)
    rod([(x, 463 + y, zz - 5.2) for x, y in rrect(0, -7.5, 29, 15, 5, 4)], 1.5, 'blued', 10, closed=True, up=(0, 0, 1))
    take('barrels', hinge=[0, HINGE[0] / 1000, HINGE[1] / 1000], travel=OPEN)


def forend():
    y, z = HINGE
    wood = body_y(117.5, 370, [(117.5, 17), (200, 15), (330, 11), (358, 2), (370, -8)], FORE_LOW, FORE_W, WOOD, p=2.0, p_low=2.3, step=5, n=48, ends=1.0)
    # the iron: a steel cheek that turns round the knuckle of the receiver
    ext([(-21.4, -38), (-17, -41.4), (17, -41.4), (21.4, -38), (21.4, -8), (16, 3), (-16, 3), (-21.4, -8)], 'Y', 116, 119.5, 'blued', 0.5,
        cuts=[cbox((-14.2, 14.2), (110, 125), (-26, 30))])
    for s in (-1, 1):
        checker([wood], [(168, -4), (176, -24), (210, -35), (262, -34), (300, -26), (322, -10), (300, 0), (240, 2), (190, 3)], s, 'walnut_cut', 2.2, 0.68)
        slot_screw('X', (s * 21.6, 138, -14), 3.8, 0.8 * s, 'blued', deg=30)
    # the latch below: its bed, the lever with the ridge
    body_y(206, 262, [(206, -36), (262, -33)], [(206, -40.3), (234, -40.4), (262, -37.8)], [(206, 10), (215, 15), (250, 15), (262, 9)], 'blued', p=3, step=3, n=28, ends=1)
    body_y(215, 251, [(215, -38), (251, -37)], [(215, -41.3), (233, -43.2), (251, -40)], [(215, 7), (233, 9.5), (251, 7)], 'blued', p=3, step=2.5, n=24, ends=1)
    for i in range(5):
        box((-3.6, 3.6), (226 + i * 2.6, 227.2 + i * 2.6), (-43.7, -40), 'blued', 0.25)


def shells():
    for s in (1, -1):
        c = (0, 0, s * GAP[0])
        y = FACE + 0.55
        lathe([(y, 0), (y, 3.1), (y + 0.15, 3.3), (y + 0.15, 10.6), (y + 0.5, 11.1), (y + 1.5, 11.1), (y + 1.7, 10.3), (y + 2.4, 10.15), (y + 13, 10.15), (y + 13.3, 9.95), (y + 13.3, 0)], 'brass', 'Y', c, 36)
        cyl('Y', c, 2.7, y - 0.1, y + 1, 'copper', 0.25, 20)
        # the plastic tube with the star crimp
        prof = [(y + 12.5, 0), (y + 12.5, 9.95), (y + 66.5, 9.95), (y + 69, 9.3), (y + 69.5, 8.4), (y + 67.6, 7.2), (y + 66.8, 0)]
        o = lathe(prof, 'shell_red', 'Y', c, 36)
        for v in o.data.vertices:
            if v.co.y > y + 66.7 and math.hypot(v.co.x, v.co.z - c[2]) < 8:
                v.co.y += 0.5 * math.cos(6 * math.atan2(v.co.z - c[2], v.co.x))
    take('mag', hinge=[0, HINGE[0] / 1000, HINGE[1] / 1000], travel=OPEN)


def model():
    receiver()
    lever()
    stock()
    guard()
    ys = [v.co.y for o in OUT for v in o.data.vertices]
    take('body')
    barrels()
    front = max(v.co.y for o in PARTS['barrels'][0] for v in o.data.vertices)
    shells()
    trigger(0, 'trigger')
    trigger(-27, 'trigger2')
    return dict(muzzle=(0, MUZZLE, 0), sight=(0, MUZZLE - 5, LINE), eye=(0, -190, LINE), mounts=dict(muzzle=(0, MUZZLE, 0)),
                grips=dict(grip_r=((16, -112, -42), (-0.10, 0.80, -0.59), (-0.97, -0.05, 0.10)), grip_l=((-6, 235, -42), (0.55, 0.83, 0.05), (0.15, 0.0, 0.98))),
                checks=[('length', front - min(ys), LENGTH), ('barrels', front - FACE, BARREL)])
