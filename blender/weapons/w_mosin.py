"""Mosin-Nagant 1891/30 as a sniper rifle: the PU scope on the side mount of Kochetov, the long handle of the bolt bent down, 7.62x54R (the contract:
gun_kit.py). The stations of the rifle are measured on a photo of Commons: 0.669 mm per pixel, the muzzle at y = 870."""
from gun_kit import *

LENGTH, BARREL = 1232, 730
MUZZLE, BUTT = 870.0, 870.0 - 1232
NOTCH, POST, LINE = 236.0, 832.0, 21.5
AXIS, LENS, GLASS = 46.0, 93.5, 10.5          # the PU: its axis over the bore, y and radius of the eye lens
SCOPE = 90.0, 259.0                           # 169 mm
LIFT, TRAVEL = -90.0, 105.0                   # the bolt: degrees about +Y, mm to the rear
HANDLE = 72.0
WOOD, BLUE, WHITE, PARK, BLACK = 'birch', 'blued', 'white_steel', 'phosphate', 'enamel_black'

TOP = [(-359, -55), (-340, -46), (-260, -35), (-180, -30), (-138, -29), (-128, -31.5), (-113, -37), (-99, -35.5), (-80, -29), (-50, -18), (-20, -7), (0, 0), (30, 4.5), (60, 5), (240, 5.5), (328, 6), (360, 2), (767, 1.5)]
LOW = [(-351, -157), (-300, -150), (-230, -130), (-130, -98), (-80, -82), (-30, -67), (0, -60), (40, -54), (100, -51.5), (170, -49.5), (220, -47.5), (270, -41.5), (354, -29), (366, -24), (470, -22), (767, -20.5)]
WIDE = [(-355, 41), (-280, 43), (-200, 40), (-120, 35), (-90, 35), (-50, 38), (0, 43), (60, 46), (200, 46), (300, 42), (356, 36), (375, 33), (470, 31.5), (767, 28.5)]


def stock():
    cut = [body_y(152, 268, [(152, -9), (166, -4.5), (252, -5), (268, -9.5)], [(152, -9.6), (166, -14.5), (252, -14), (268, -10)], [(152, 1), (168, 8.4), (252, 8.4), (268, 1)], None, p=2.0,
                  cx=s * 24.8, step=6, n=20, ends=0.2, keep=False) for s in (-1, 1)]
    cut += [ccyl('Y', (0, 0, 1.0), 12.0, -150, 24, 32)]                     # the way of the cocking piece over the wrist
    slots = (((0, -195, -77), 20.0), ((0, 585, -7.5), 0.0))
    for at, deg in slots:
        cut.append(ext(rrect(at[1], at[2], 21, 6.4, 3.1, 5), 'X', -40, 40, None, 0, keep=False, xf=turn('X', deg, at)))
    wood = body_y(-356, 767, TOP, LOW, WIDE, WOOD, p=[(-356, 2.2), (-130, 2.0), (-60, 2.2), (0, 3.2), (60, 4.4), (320, 4.4), (370, 3.0), (767, 2.6)], p_low=[(-356, 2.5), (-120, 2.2), (-20, 2.7), (60, 3.2), (300, 2.8), (370, 2.3), (767, 2.2)],
           step=5.5, n=48, ends=0.8, cuts=cut + [cbox((-7.9, 7.9), (51, 129), (-70, 20)), ccyl('Y', (0, 0, -22.6), 3.6, 340, 790, 20)])
    for v in wood.data.vertices:
        v.co.y += max(0.0, (-v.co.y - 300) / 56) * -0.075 * (v.co.z + 56)
    for at, deg in slots:                                                  # the steel rims of the sling slots
        half = curve(WIDE, at[1]) / 2
        for s in (-1, 1):
            k = len(OUT)
            ext(rrect(at[1], at[2], 37, 13.0, 6.3, 7), 'X', *sorted((s * (half - 1.6), s * (half + 0.35))), 'bare', 0.7, seg=2, cuts=[ext(rrect(at[1], at[2], 19.4, 5.2, 2.5, 5), 'X', -40, 40, None, 0, keep=False)])
            moved(OUT[k:], turn('X', deg, at))
        k = len(OUT)
        ext(rrect(at[1], at[2], 21.4, 6.8, 3.2, 5), 'X', -half + 1.5, half - 1.5, 'dark', 0, cuts=[ext(rrect(at[1], at[2], 20.4, 5.8, 2.7, 5), 'X', -50, 50, None, 0, keep=False)])
        moved(OUT[k:], turn('X', deg, at))
    # the butt plate: steel, bent over the heel
    k = len(OUT)
    ext(rrect(0, -107.5, 41, 103, 18, 9), 'Y', BUTT, -355.6, PARK, 1.2, seg=3)
    shear(OUT[k:], -0.075, -56)
    moved(OUT[k:], Matrix.Translation((0, BUTT - min(v.co.y for o in OUT[k:] for v in o.data.vertices), 0)))
    ext([(-358, -62), (-361, -58), (-358, -53.6), (-345, -47.0), (-322, -42.4), (-322, -44.5), (-345, -50), (-355, -56)], 'X', -7.5, 7.5, PARK, 0.7, seg=2)
    slot_screw('Y', (0, -355.9, -135), 4.4, -1.1, BLUE, deg=20)
    slot_screw('Z', (0, -331, -43.9), 3.4, 1.0, BLUE, deg=70)
    for s in (-1, 1):                                                      # the recoil bolt
        lathe([(20 * s, 0), (20 * s, 6.6), (23.0 * s, 6.6), (23.5 * s, 6.0), (23.5 * s, 0)], PARK, 'X', (0, 160, -19), 28)
        slot_screw('X', (23.3 * s, 160, -19), 4.0, 0.6 * s, BLUE, 1.3, deg=25 * s)
    # the upper handguard with its steel cap
    body_y(330, 766, [(330, 13.4), (420, 12.2), (766, 11.6)], [(330, -4), (766, -4)], [(330, 35), (380, 31), (470, 29), (766, 26)], WOOD, p=2.1, step=8, n=40, ends=0.8)
    body_y(326, 358, [(326, 14.3), (358, 14.0)], [(326, -2), (358, -2)], [(326, 36.4), (358, 33.6)], BLUE, p=2.1, step=5, n=40, ends=0.7)
    # bands with their springs, the nose cap
    for y0, y1, t, b, w in ((357, 365.5, 14.2, -27.6, 36.4), (682, 692, 13.2, -26.4, 30.6)):
        body_y(y0, y1, [(y0, t), (y1, t)], [(y0, b), (y1, b)], [(y0, w), (y1, w - 0.5)], 'bare' if y0 < 400 else BLUE, p=2.3, step=2, n=44, ends=0.8)
    for y0, y1 in ((366, 404), (640, 681)):
        for s in (1,):
            w = curve(WIDE, (y0 + y1) / 2) / 2
            body_y(y0, y1, [(y0, -5.4), (y1, -5.4)], [(y0, -9.4), (y1, -9.4)], [(y0, 2.6), (y1, 2.6)], BLUE, p=3, cx=s * (w - 0.7), step=6, n=16, ends=0.6)
    body_y(764, 791, [(764, 5), (791, 3)], [(764, -19.5), (776, -18.5), (791, -16)], [(764, 29.4), (791, 26.4)], BLUE, p=2.3, step=3, n=40, ends=1.0)
    for s in (-1, 1):
        slot_screw('X', (s * 14.0, 777, -6), 3.0, 0.8 * s, PARK, deg=35)
    # the cleaning rod with its head
    cyl('Y', (0, 0, -22.6), 3.0, 360, 842, PARK, 0.4, 20)
    lathe([(840, 0), (840, 3.0), (842, 4.4), (851, 4.4), (853, 3.4), (853, 2.0), (848, 2.0), (848, 0)], PARK, 'Y', (0, 0, -22.6), 24)
    gear('Y', (0, 0, -22.6), 4.6, 843.5, 849.5, PARK, 14, 0.4, 0.3)


def receiver():
    way = [ccyl('Y', (0, 0, 0), 9.7, -40, 136, 36)]
    # the rear: a bridge that is split for the handle, the tang; the ejection port; the ring
    sec = [(15.4 * math.cos(a), 15.4 * math.sin(a)) for a in np.radians(np.linspace(0, 180, 25))] + [(-15.4, -23), (15.4, -23)]
    ext(sec, 'Y', 10, 133, BLUE, 0.7, seg=2, cuts=way + [
        cbox((-5.8, 5.8), (4, 64), (0, 30)),                               # the slot of the handle
        cext([(62, 1.5), (126, 1.5), (126, 40), (62, 40)], 'X', -40, 9), cext([(62, -5), (122, -5), (126, 0), (126, 40), (62, 40)], 'X', 0, 40),
        cbox((-7.6, 7.6), (52, 128), (-40, 0))])
    for s in (-1, 1):                                                      # the guide of the stripper clip on the bridge
        box(sorted((s * 6.2, s * 11.2)), (53, 60), (10, 16.2), BLUE, 0.7, seg=2, cuts=[cbox(sorted((s * 5, s * 8.4)), (55.4, 57.4), (9, 20))])
    lathe([(125.5, 0), (125.5, 16.6), (126.3, 17.3), (168, 17.3), (170, 16.4), (172, 15.2), (236, 14.4), (330, 11.6), (330, 0)], BLUE, 'Y', (0, 0, 0), 48, cuts=[ccyl('Y', (0, 0, 0), 9.6, 120, 139, 36)])
    cyl('Y', (0, 0, 0), 9.8, 138.4, 141, WHITE, 0.3, 32)
    cyl('Y', (0, 0, 0), 6.3, 138.1, 140, 'dark', 0.1, 24)
    for k, w in enumerate((5.6, 7.8, 6.4, 4.2)):                          # the marks of the factory on the ring
        xf = turn('Y', 12)
        box((-w / 2, w / 2), (156 - k * 5.0, 156.9 - k * 5.0), (17.0, 17.42), 'paint_white', 0, xf=xf)
    # the tang with its screw and the sear
    ext([(-26, -16), (-26, -11.6), (-10, -10.4), (12, -9.6), (12, -20), (-6, -20)], 'X', -8.4, 8.4, BLUE, 0.9, seg=2)
    slot_screw('Z', (0, -14, -11.3), 4.2, 1.0, PARK, 1.3, deg=8)
    box((-7.4, 7.4), (60, 128), (-27, -24), 'dark', 0)
    tube(300, MUZZLE, [(300, 11.9), (420, 10.2), (640, 8.8), (800, 7.9), (MUZZLE, 7.7)], BLUE, 3.95)
    # the base of the scope mount at the left of the receiver
    ext([(92, -12), (186, -12), (186, 8.5), (180, 11.5), (98, 11.5), (92, 8.5)], 'X', -20.4, -15.5, BLUE, 1.0, seg=2)
    for y in (104, 172):
        slot_screw('X', (-20.3, y, -4), 4.6, -1.3, PARK, 1.4, deg=y)


def sights():
    # the rear sight: the base on the barrel with its two curved ramps, the leaf with the slider
    ext([(236, 9), (330, 8), (330, 15.5), (326, 21), (316, 21.5), (310, 17.5), (290, 16.5), (262, 14.5), (240, 13.5), (236, 12)], 'X', -8.6, 8.6, BLUE, 0.9, seg=2,
        cuts=[cext([(230, 15.6), (322, 17.0), (322, 40), (230, 40)], 'X', -6.4, 6.4)])
    for s in (-1, 1):
        ext([(244, 12), (256, 15.0), (280, 17.3), (300, 18.6), (312, 21.2), (320, 22.8), (326, 20.5), (328, 12)], 'X', *sorted((6.6 * s, 9.0 * s)), BLUE, 0.6)
    leaf(319, NOTCH, LINE, 11.0, 1.5, 249, t=1.9, scale=12, drop=0.6)
    # the front sight: a ring with its stem, the round hood, the post
    lathe([(820, 7), (820, 10.4), (821, 11.2), (843, 11.2), (844, 10.4), (844, 7)], BLUE, 'Y', (0, 0, 0), 40, closed=True)
    ext([(-4.6, 8), (4.6, 8), (4.0, 15), (-4.0, 15)], 'Y', 822, 842, BLUE, 0.7)
    lathe([(822, 8.0), (822, 9.3), (822.8, 9.9), (841.2, 9.9), (842, 9.3), (842, 8.0)], BLUE, 'Y', (0, 0, LINE), 44, closed=True)
    lathe([(12, 0), (12, 1.6), (LINE - 4, 1.35), (LINE, 1.0), (LINE, 0)], PARK, 'Z', (0, POST, 0), 18)


def magazine():
    # the housing with the trigger guard, one forging
    hole = cext([(48, -40), (52, -78), (128, -62), (144, -50), (144, -20), (48, -20)], 'X', -6.9, 6.9)
    ext([(36, -48), (36, -80), (41, -86.4), (74, -80.8), (120, -68.5), (143, -58.5), (156, -51), (178, -49), (178, -45), (36, -44)], 'X', -8.6, 8.6, BLUE, 0.9, seg=2, cuts=[hole])
    for s in (-1, 1):
        ext([(58, -54), (62, -75.5), (112, -64.5), (128, -56)], 'X', *sorted((8.2 * s, 9.1 * s)), BLUE, 0.5, seg=2)
        pin(*sorted((8.4 * s, 10.2 * s)), 143, -55, 3.2, PARK)
    strap(spline([(0, -36, -66), (0, -24, -66), (0, -16.5, -69), (0, -16.5, -77), (0, -9, -86), (0, 6, -89.5), (0, 24, -88.6), (0, 42, -84.6)], 5), 13, 3.0, BLUE)
    slot_screw('Z', (0, -28, -67.3), 3.6, -0.9, PARK, 1.2, deg=0)
    slot_screw('Z', (0, 168, -48.9), 4.2, -0.9, PARK, 1.2, deg=90)
    box((-8, 8), (-12, 38), (-62, -50), BLUE, 1.0, cuts=[cbox((-3.2, 3.2), (-9, 10), (-70, -40))])


def trigger():
    sweep(spline([(0, 3, -50), (0, 0, -58), (0, -3.4, -66), (0, -3.6, -74), (0, 0, -80.5), (0, 1.6, -81.8)], 5), rrect(0, 0, 6.6, 3.4, 1.4, 3), PARK)
    take('trigger', hinge=[0, 0.004, -0.046], travel=-9.0)


def floor():
    """The floor plate of the magazine with the lever of the follower, turned down about the pin in front."""
    ext([(45, -87.6), (74, -82.8), (121, -70.3), (141, -61.2), (140, -58.8), (120, -67.6), (74, -79.9), (46, -84.8)], 'X', -7.4, 7.4, BLUE, 0.6, seg=2)
    ext([(42, -84), (48, -84), (50, -90.2), (45, -90.6)], 'X', -4.6, 4.6, PARK, 0.7)
    ext([(134, -60), (120, -50), (66, -35), (66, -33), (122, -46), (138, -56)], 'X', -4.4, 4.4, PARK, 0.5)
    strap(spline([(0, 126, -64), (0, 100, -58), (0, 80, -46), (0, 72, -37)], 5), 6, 0.8, WHITE, 0.2)
    for i in range(3):
        cartridge('7.62x54R', ((1.6 if i % 2 else -1.6), 54 + i * 1.6, -14.5 - i * 12.2))
    take('mag', hinge=[0, 0.143, -0.055], travel=58.0)


def bolt():
    # the body with the long guide rib, the handle
    lathe([(24, 0), (24, 8.3), (25, 8.9), (115, 8.9), (116, 8.3), (116, 0)], WHITE, 'Y', (0, 0, 0), 40)
    way = spline([(6, HANDLE, 0), (17, HANDLE, 1.2), (26, HANDLE - 0.3, -1.5), (33, HANDLE - 1, -9), (37, HANDLE - 2, -20), (39, HANDLE - 3, -29)], 6)
    n = len(way)
    secs = []
    for i, p in enumerate(way):
        a, c = Vector(way[max(0, i - 1)]), Vector(way[min(n - 1, i + 1)])
        t = (c - a).normalized()
        v = t.cross(Vector((0, 1, 0))).normalized()
        r = curve([(0, 6.0), (0.3, 5.6), (0.75, 4.2), (1, 3.8)], i / (n - 1))
        secs.append([tuple(Vector(p) + Vector((0, 1, 0)) * q[0] + v * q[1]) for q in circle(r, 20)])
    rings(secs, BLUE)
    c = Vector(way[-1]) + Vector((0.5, -0.3, -6))
    lathe([(-9.8 * math.cos(t), 9.8 * math.sin(t)) if 0 < t < math.pi else (-9.8 * math.cos(t), 0) for t in np.linspace(0, math.pi, 17)], BLUE, 'Z', tuple(c), 32)
    box((3, 12.4), (64, 80.5), (-5.4, 5.8), WHITE, 1.4, seg=2)
    # the connecting bar at the left above, with the two lugs of the head in front
    ext([(-4.4, 7.2), (4.4, 7.2), (4.0, 10.6), (-4.0, 10.6)], 'Y', 28, 62, WHITE, 0.6, xf=turn('Y', 90))
    lathe([(116.6, 0), (116.6, 8.8), (131, 8.8), (132, 8.2), (132, 7.6), (136.8, 7.6), (136.8, 6.6), (135.4, 6.4), (135.4, 0)], WHITE, 'Y', (0, 0, 0), 40)
    cyl('Y', (0, 0, 0), 1.2, 134, 135.7, 'dark', 0.1, 12)
    for a in (0, 180):
        ext([(8, -4.2), (13.6, -4.2), (13.6, 4.2), (8, 4.2)], 'Y', 120, 130, WHITE, 0.8, xf=turn('Y', a + 90) )
    box((-2.4, 2.4), (104, 136.4), (7.6, 10.2), PARK, 0.5, xf=turn('Y', -38))
    # the cocking piece with its knurled knob
    lathe([(-4, 0), (-4, 6.2), (23, 6.4), (23, 0)], WHITE, 'Y', (0, 0, 0), 32)
    box((-3.3, 3.3), (2, 24), (-10.2, 2), WHITE, 0.6)
    gear('Y', (0, 0, 0), 9.6, -17, -6, WHITE, 32, 0.5, 1.0)
    lathe([(-17.6, 0), (-17.6, 5.6), (-16, 7.8), (-15, 7.8), (-15, 0)], WHITE, 'Y', (0, 0, 0), 32)
    lathe([(-6.4, 0), (-6.4, 8.0), (-4, 6.6), (-3, 6.2), (-3, 0)], WHITE, 'Y', (0, 0, 0), 32)
    slot_screw('Y', (0, -17.3, 0), 2.4, -0.7, PARK, 0.9, deg=12)
    take('bolt', axis=[0, 1, 0], lift=LIFT, travel=TRAVEL / 1000)


def loose():
    """One round over the open magazine, for the reload by hand under the scope, and the clip for the rifle without it."""
    cartridge('7.62x54R', (0, 50, -4.0))
    take('round', travel=0.014)
    y = 51.5
    for i in range(5):
        cartridge('7.62x54R', (0, y, 9 + i * 14.6))
    z0, z1 = 1.5, 9 + 4 * 14.6 + 9
    for s in (-1, 1):
        ext([(s * 7.5, y - 1.6), (s * 8.3, y - 1.6), (s * 8.3, y + 2.9), (s * 6.4, y + 2.9), (s * 6.4, y + 2.2), (s * 7.5, y + 2.2)], 'Z', z0, z1, PARK, 0.15)
    box((-8.3, 8.3), (y - 2.1, y - 1.3), (z0, z1), PARK, 0.3)
    take('clip', travel=0.066)


def scope():
    c = (0, 0, AXIS)
    a, b = SCOPE
    # one turned tube: the eyepiece, the body, the objective
    lathe([(LENS + 1.5, 0), (LENS + 1.5, GLASS + 0.7), (a, GLASS + 2.2), (a, 15.6), (a + 1, 16.8), (a + 9, 17.0), (a + 9.6, 16.3), (a + 11, 16.3), (a + 11.6, 17.0), (a + 30, 17.0), (a + 32, 16.2),
           (a + 42, 13.4), (a + 44, 13.0), (b - 31, 13.0), (b - 30, 13.8), (b - 27, 13.8), (b - 26, 14.8), (b - 1, 14.8), (b, 14.0), (b, 12.6), (b - 11, 11.9), (b - 11, 0)], BLACK, 'Y', c, 44, black=(0, 1, 19, 20))
    lathe([(LENS, 0), (LENS, GLASS + 0.5), (LENS + 1.6, GLASS + 0.5), (LENS + 1.6, 0)], 'glass', 'Y', c, 36)
    lathe([(b - 11.8, 0), (b - 11.8, 11.9), (b - 10.6, 11.9), (b - 9.6, 6), (b - 9.2, 0)], 'glass', 'Y', c, 36)
    # the turret block with the two drums: elevation above, windage at the left
    ext(rrect(0, AXIS, 29, 29, 8, 5), 'Y', 166, 197, BLACK, 1.2, seg=2)
    for axis, at in (('Z', (0, 181.5, AXIS + 14)), ('X', (-14, 181.5, AXIS))):
        s = 1 if axis == 'Z' else -1
        lathe([(-2 * s, 0), (-2 * s, 11.6), (2.0 * s, 11.6), (2.6 * s, 11.0), (2.6 * s, 0)], BLACK, axis, at, 36)
        lathe([(2 * s, 0), (2 * s, 9.9), (9.2 * s, 9.9), (9.8 * s, 9.3), (9.8 * s, 0)], BLACK, axis, at, 36)
        gear(axis, at, 11.0, 9.4 * s, 13.4 * s, BLACK, 30, 0.5, 0.5)
        q = list(at)
        q[2 if axis == 'Z' else 0] += 3.0 * s
        ticks(axis, tuple(q), 9.9, 0, 2.6 * s, 20, w=0.4, long_=5)
        q[2 if axis == 'Z' else 0] += 10.3 * s
        slot_screw(axis, tuple(q), 4.2, 1.2 * s, PARK, 1.0, deg=40)
        for k in range(3):
            t = math.radians(30 + 120 * k)
            e = (q[0] + 7.0 * math.cos(t), q[1] + 7.0 * math.sin(t), q[2]) if axis == 'Z' else (q[0], q[1] + 7.0 * math.cos(t), q[2] + 7.0 * math.sin(t))
            slot_screw(axis, e, 1.5, 0.6 * s, PARK, 0.5, deg=10)
    # the rings, each of two halves with their screws
    for y in (143, 211):
        lathe([(y, 12.6), (y, 15.6), (y + 0.8, 16.3), (y + 10.2, 16.3), (y + 11, 15.6), (y + 11, 12.6)], BLUE, 'Y', c, 44, closed=True)
        for s in (-1, 1):
            box(sorted((s * 14.5, s * 22)), (y + 0.4, y + 10.6), (AXIS - 4.2, AXIS - 0.25), BLUE, 0.9, seg=2)
            box(sorted((s * 14.5, s * 22)), (y + 0.4, y + 10.6), (AXIS + 0.25, AXIS + 4.2), BLUE, 0.9, seg=2)
            slot_screw('Z', (s * 18.6, y + 5.5, AXIS + 4.1), 2.7, 1.4, PARK, 0.9, deg=30 + y)
    # the arm of Kochetov: from the base at the left under the tube
    arm = [(-25.4, 1.0), (-20.6, 1.0), (-20.6, 12), (-18.5, 20), (-13, 27.0), (-6, 29.6), (11, 29.6), (11, 33.2), (-9, 33.4), (-16.5, 31.0), (-23, 24.0), (-25.4, 14)]
    ext(arm, 'Y', 122, 222, BLUE, 1.0, seg=2, cuts=[cext([(146, -5), (206, -5), (198, 22), (154, 22)], 'X', -40, -14), cbox((-4, 4), (156, 210), (20, 40))])
    ext([(98, -9), (184, -9), (184, 12), (98, 12)], 'X', -25.2, -20.8, BLUE, 1.0, seg=2)
    cyl('X', (0, 106, 1.5), 7.4, -28.5, -24, BLUE, 0.9, 32)
    for z, deg in ((7.5, 20), (-4.5, 70)):
        slot_screw('X', (-25.1, 172, z), 3.4, -1.6, PARK, 1.1, deg=deg)
    gear('X', (0, 128, -2.0), 7.0, -25.0, -33.5, BLUE, 18, 0.7, 0.7)
    slot_screw('X', (-33.3, 128, -2.0), 4.0, -0.8, PARK, 1.1, deg=15)
    take('scope')


def model():
    stock()
    receiver()
    magazine()
    sights()
    p = [v.co for o in OUT for v in o.data.vertices]
    length = max(v.y for v in p) - min(v.y for v in p)
    take('body')
    trigger()
    floor()
    bolt()
    loose()
    scope()
    return dict(muzzle=(0, MUZZLE, 0), sight=(0, LENS + 300, AXIS), eye=(0, LENS - 72, AXIS), lens=dict(pos=(0, LENS, AXIS), r=GLASS), sight_iron=(0, POST, LINE), eye_iron=(0, -150, LINE),
                mounts=dict(muzzle=(0, MUZZLE, 0), sight=(0, 148, 17.3), under=(0, 300, -37.4)), rail='dovetail',
                grips=dict(grip_r=((16.5, -72, -50), (-0.10, 0.86, -0.50), (-0.97, -0.10, 0.10)), grip_l=((-5, 255, -43), (0.55, 0.83, 0.05), (0.1, 0.0, 0.99))),
                checks=[('length', length, LENGTH), ('barrel', MUZZLE - 140, BARREL)])
