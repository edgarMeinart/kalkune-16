"""DP-27 (Degtyarev), 7.62x54R, with the pan of 47 rounds and its bipod (the contract: gun_kit.py). The stations along the gun are measured on a photo
(Commons: 0.883 mm per pixel, the muzzle at y = 917); the photo is taken from above, so the heights come from the known sizes."""
from gun_kit import *

LENGTH, RADIUS = 1270, 610
MUZZLE, BUTT = 917.0, 917.0 - 1270
NOTCH, POST, LINE = 20.0, 630.0, 54.0
PAN = 259.0, 20.5, 131.0             # y of its axis, its underside, its radius
TRAVEL = 112.0
WOOD, BLUE, MATT, PARK, WHITE = 'birch', 'blued', 'blued_matt', 'phosphate', 'white_steel'
TOP = [(-349, 12), (-300, 10.5), (-150, 3), (-139, 1), (-126, -5.5), (-110, -9), (-78, -10)]
LOW = [(-345, -86), (-305, -89), (-294, -95), (-284, -106), (-268, -113), (-250, -114.5), (-232, -111), (-221, -101), (-213, -86), (-202, -76), (-180, -68), (-140, -59), (-128, -63), (-117, -68.5), (-106, -67), (-95, -58), (-78, -49)]
WIDE = [(-349, 42), (-260, 44), (-170, 41), (-130, 37), (-105, 35.5), (-78, 36.5)]


def many(outlines, axis, a0, a1):
    """One cutter of many prisms that do not touch."""
    bm = bmesh.new()
    for pts in outlines:
        q = ext_bm(pts, axis, a0, a1)
        me = bpy.data.meshes.new('q')
        q.to_mesh(me)
        q.free()
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    return solid(bm, None, keep=False)


def stock():
    wood = body_y(-348, -76, TOP, LOW, WIDE, WOOD, p=[(-348, 5.0), (-150, 4.0), (-125, 2.6), (-78, 3.2)], p_low=[(-348, 3.6), (-250, 3.0), (-140, 2.3), (-78, 3.2)], step=4, n=48, ends=1.0)
    k = len(OUT)
    ext(rrect(0, -37, 43, 100, 9, 6), 'Y', BUTT, -346.4, MATT, 1.3, seg=3)
    for z in (-14, -72):
        slot_screw('Y', (0, BUTT + 0.5, z), 4.2, -1.0, BLUE, deg=z)
    # the cap of the oil bottle and its bed in the comb
    lathe([(6, 0), (6, 13.4), (12.4, 13.4), (13.2, 12.6), (13.2, 9.0), (11.6, 8.6), (11.6, 0)], PARK, 'Z', (0, -296, 0), 36)
    gear('Z', (0, -296, 0), 7.6, 11, 17.4, PARK, 18, 0.6, 0.7)
    box((-1.2, 1.2), (-303.4, -288.6), (16.4, 18.6), PARK, 0.4)
    swivel((0, -182, -77), BLUE, 28, 14, 1.6, -12)
    # the tang above with its screw
    ext([(-118, -9.6), (-116, -5.6), (-96, -4.6), (-70, -4.0), (-70, -14), (-110, -12)], 'X', -8.5, 8.5, BLUE, 1.2, seg=2)
    slot_screw('Z', (0, -106, -5.4), 4.6, 1.0, PARK, 1.4, deg=20)
    ext([(-108, -69.5), (-106, -66), (-80, -47), (-80, -52.5), (-98, -63)], 'X', -8, 8, BLUE, 1.0)
    return wood


def receiver():
    slot = cbox((10, 40), (-42, 108), (-7.5, 1.0))
    prof = [(-79, -50), (-79, -8), (-66, 2), (-52, 14), (-45, 18.8), (-36, 19.4), (150, 19.4), (150, -34), (40, -35.5), (-40, -37.5), (-60, -42)]
    ext(prof, 'X', -18.2, 18.2, BLUE, 2.2, seg=3, cuts=[slot])
    box((-17, 9.8), (-44, 110), (-9, 3), 'dark', 0)
    # the front of the receiver under the pan: wider, with the ring for the hub and the feed mouth
    body_y(112, 404, [(112, 19.4), (395, 19.4), (404, 17)], [(112, -36), (380, -33), (404, -30)], [(112, 36.4), (140, 43), (380, 43), (404, 40)], BLUE, p=9, step=12, n=48, ends=1.4)
    cyl('Z', (0, PAN[0], 0), 34, 17, 20.2, BLUE, 0.9, 64)
    ext([(-7, 17), (7, 17), (7, 20.9), (-7, 20.9)], 'Y', 168, 232, WHITE, 0.7, cuts=[cbox((-4.4, 4.4), (172, 228), (15, 30))])
    for s in (-1, 1):
        for y, z, r in ((-20, -24, 2.6), (62, -26, 2.6), (128, -22, 3.2), (-62, -30, 3.4)):
            pin(*sorted((s * 17, s * (19.0 if y < 110 else 20.9))), y, z, r, PARK)
        ext([(-36, 8), (108, 8), (108, 10.2), (-36, 10.2)], 'X', *sorted((s * 17.6, s * 18.9)), BLUE, 0.5)
    for i, w in enumerate((9, 12, 7)):                                     # the marks of the factory on the top
        box((-w / 2, w / 2), (-16 - i * 6, -14.9 - i * 6), (19.0, 19.52), 'paint_white', 0)
    # the catch of the pan behind it
    ext([(119, 19), (119, 30), (123, 37), (128, 40.5), (131, 39.5), (130, 33), (133, 24), (133, 19)], 'X', -11, 11, PARK, 0.9, seg=2)
    for i in range(4):
        box((-8, 8), (118.4, 120.5), (22 + i * 3, 23.3 + i * 3), PARK, 0.3)
    # the cover of the case port below
    ext([(150, -33), (250, -33), (250, -37), (246, -38.6), (154, -38.6), (150, -37)], 'X', -13, 13, MATT, 0.9, seg=2)


def guard():
    strap(spline([(0, 46, -34), (0, 41, -40), (0, 36, -52), (0, 24, -62), (0, 6, -65.5), (0, -12, -62.5), (0, -23, -54), (0, -29, -43), (0, -33, -36)], 6), 12, 3.4, BLUE, 1.2)
    # the grip safety behind the guard
    sweep(spline([(0, -40, -37), (0, -42, -48), (0, -50, -60), (0, -61, -69), (0, -70, -73)], 5), rrect(0, 0, 9, 3.4, 1.4, 3), PARK)


def trigger():
    sweep(spline([(0, 4, -34), (0, 0.5, -40), (0, -2, -46), (0, -1, -52), (0, 3, -57), (0, 6, -59)], 5), rrect(0, 0, 7.6, 3.8, 1.5, 3), BLUE)
    take('trigger', hinge=[0, 0.005, -0.032], travel=-9.0)


def barrel():
    # the jacket with five rows of long windows, the finned barrel in it
    holes = []
    for a in (90, 38, 142, -14, 194):
        outlines = []
        for i in range(5):
            y = 443 + i * 48.5 + (0 if i < 2 else 6)
            if y + 20 < 612 and not (535 < y + 20 and y - 20 < 560):
                outlines.append([(x, yy) for yy, x in rrect(y, 0, 40, 8.6, 4.2, 5)])
        c = many(outlines, 'Z', 12, 40)
        c.data.transform(turn('Y', 90 - a))
        holes.append(c)
    lathe([(398, 15.6), (398, 20.0), (399, 20.8), (643, 20.8), (645, 19.6), (645, 15.6), (641, 18.8), (402, 18.8)], BLUE, 'Y', (0, 0, 0), 64, closed=True, cuts=holes)
    prof = [(380, 0), (380, 12)]
    y = 404
    while y < 636:
        prof += [(y, 12.4), (y + 0.8, 14.2), (y + 4.6, 14.2), (y + 5.4, 12.4)]
        y += 9.0
    lathe(prof + [(640, 12.4), (640, 0)], PARK, 'Y', (0, 0, 0), 32)
    lathe([(640, 0), (640, 17.2), (646, 17.2), (647.5, 15.6), (647.5, 0)], BLUE, 'Y', (0, 0, 0), 48)
    tube(640, 800, [(640, 10.4), (700, 10.0), (782, 9.8), (783, 8.4), (800, 8.4)], BLUE, n=40)
    for i in range(6):
        cyl('Y', (0, 0, 0), 9.0, 784 + i * 2.0, 785.2 + i * 2.0, BLUE, 0.4, 28)
    # the flash hider
    lathe([(794, 0), (794, 9.6), (795, 10.6), (812, 10.6), (813, 11.2), (818, 11.2), (819, 10.4), (822, 10.2), (916, 17.2), (MUZZLE, 16.4), (MUZZLE, 15.4), (840, 7.6), (830, 4.6), (812, 4.4), (812, 0)], BLUE, 'Y', (0, 0, 0), 48, black=(11, 12, 13))
    # below: the gas tube with the rod, the chamber with its regulator
    cyl('Y', (0, 0, -27), 9.4, 396, 604, BLUE, 0.9, 32)
    cyl('Y', (0, 0, -27), 6.6, 596, 628, WHITE, 0.6, 28)
    lathe([(606, 0), (606, 9.8), (607, 10.8), (640, 10.8), (641.5, 9.4), (648, 9.4), (649, 8.4), (649, 0)], BLUE, 'Y', (0, 0, -27), 36, cuts=[])
    ext([(610, -24), (640, -24), (636, -14), (614, -14)], 'X', -9, 9, BLUE, 1.0, seg=2)
    gear('Y', (0, 0, -27), 8.8, 648, 654, PARK, 16, 0.8, 0.6)
    for y in (452, 506):
        ext([(y - 6, -24), (y + 6, -24), (y + 6, -15), (y - 6, -15)], 'X', -7, 7, BLUE, 0.9)
    # the clamp of the bipod with its wing screw, the ring of the sling
    lathe([(536, 20), (536, 23.2), (537, 24.2), (559, 24.2), (560, 23.2), (560, 20)], PARK, 'Y', (0, 0, 0), 56, closed=True)
    for s in (-1, 1):
        ext([(538, -10), (558, -10), (558, 6), (538, 6)], 'X', *sorted((s * 22, s * 29)), PARK, 1.2, seg=2)
    slot_screw('X', (28.8, 548, -2), 5.2, 2.0, BLUE, 1.5, deg=30)
    cyl('X', (0, 548, -2), 4.6, -36, -28, PARK, 0.8, 20)
    ext([(540, 0), (556, 0), (556, -6), (540, -6)], 'X', -35.5, -33, PARK, 1.0)
    box((-10, 10), (537.5, 558.5), (-49, -21), PARK, 1.4, seg=2)
    cyl('X', (0, 548, -43), 5.6, -17, 17, BLUE, 0.9, 28)
    rod([(0, 516 + 7.5 * math.cos(t), 27 + 7.5 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 24, endpoint=False)], 1.6, PARK, 10, closed=True)
    cyl('Z', (0, 516, 0), 3.4, 18, 22.4, PARK, 0.6, 20)


def sights():
    # the base of the rear sight, high over the receiver, with the two wings at its rear
    ext([(14, 18), (118, 18), (118, 38), (112, 44), (104, 45), (98, 41), (60, 37.5), (40, 35), (14, 33)], 'X', -9.2, 9.2, BLUE, 1.0, seg=2, cuts=[cext([(5, 37), (114, 40.5), (114, 70), (5, 70)], 'X', -7.0, 7.0), cext([(26, 20), (92, 20), (92, 30), (26, 28)], 'X', -20, 20)])
    box((-6.9, 6.9), (24, 94), (19, 31), BLUE, 0)
    for s in (-1, 1):
        ext([(98, 36), (102, 46), (108, 51.5), (115, 51), (119, 45), (119, 36)], 'X', *sorted((s * 7.2, s * 10.0)), BLUE, 0.8)
        wing = [(s * 8.0, 20), (s * 11.5, 22), (s * 13.4, 40), (s * 16.5, 52), (s * 17.5, 62), (s * 14.5, 66), (s * 12.6, 64), (s * 13.6, 56), (s * 10.5, 42), (s * 8.0, 36)]
        ext(wing, 'Y', 11, 29, BLUE, 0.9, seg=2)
        pin(*sorted((s * 9, s * 11.6)), 110, 45.5, 3.0, PARK)
    leaf(110, NOTCH, LINE, 12.8, 1.8, 43, t=2.4, scale=15, drop=3.4)
    for s in (-1, 1):
        spring((s * 3.4, 60, 43), (s * 3.4, 84, 46), 1.6, 0.35, 9, PARK, 8)
    # the front sight on the jacket
    ext([(-11, 14), (11, 14), (11, 21.5), (7.5, 24), (6.5, 37), (-6.5, 37), (-7.5, 24), (-11, 21.5)], 'Y', 617, 643, BLUE, 1.1, seg=2)
    for s in (-1, 1):
        wing = [(s * 4.5, 30), (s * 6.5, 31), (s * 9.8, 40), (s * 12.5, 48), (s * 13.2, 58), (s * 11.0, 61), (s * 9.4, 59), (s * 9.9, 50), (s * 7.2, 42), (s * 4.5, 36)]
        ext(wing, 'Y', 619, 641, BLUE, 0.8, seg=2)
    cyl('Z', (0, POST, 0), 3.6, 35, 40, PARK, 0.5, 22)
    lathe([(38, 0), (38, 2.0), (LINE - 6, 1.7), (LINE, 1.25), (LINE, 0)], PARK, 'Z', (0, POST, 0), 18)


def pan():
    y, z, r = PAN
    c = (0, y, 0)
    dents, notches = [], []
    for i in range(49):
        a = 2 * math.pi * i / 49
        pts = [(118.5, -5.2), (121.0, -4.6), (121.0, 4.6), (118.5, 5.2), (113.4, 1.4), (110.4, 0.9), (110.4, -0.9), (113.4, -1.4)]
        dents.append([(q * math.cos(a) - w * math.sin(a), y + q * math.sin(a) + w * math.cos(a)) for q, w in pts])
        pts = [(83, -4.2), (89.5, -4.2), (91.2, -3.4), (92.5, -1.0), (95, -0.7), (95, 0.7), (92.5, 1.0), (91.2, 3.4), (89.5, 4.2), (83, 4.2)]
        notches.append([(q * math.cos(a) - w * math.sin(a), y + q * math.sin(a) + w * math.cos(a)) for q, w in pts])
    top = lambda q: 47.2 - 7.4 * (q / r) ** 2
    # the upper half: a low dome with its rim, the pressed ring, the dents
    prof = [(z + 6, 0), (z + 6, r - 1.0), (z + 13, r - 0.6), (z + 14, r + 0.3), (z + 17.5, r + 0.3), (z + 18.6, r - 0.8), (z + 18.4, r - 3.0), (top(124) - 0.9, 125.5), (top(120), 122.5)]
    prof += [(top(q), q) for q in (100, 80, 62)] + [(top(57), 57.5), (top(55) + 1.5, 56), (top(54) + 2.0, 54), (top(52) + 1.5, 52), (top(50), 50.5), (top(30), 30), (top(14), 14), (top(14), 0)]
    lathe(prof, BLUE, 'Z', c, 96, cuts=[many(dents, 'Z', 39.9, 60), many(notches, 'Z', 42.4, 60)])
    # the lower half, the hub
    lathe([(z, 0), (z, 36), (z + 0.6, 40), (z + 2.6, 46), (z + 2.6, r - 14), (z + 3.4, r - 8), (z + 6, r - 3.0), (z + 12.6, r - 2.2), (z + 12.6, 0)], BLUE, 'Z', c, 96, cuts=[cbox((-5.4, 5.4), (172, 226), (z - 3, z + 8))])
    lathe([(44, 0), (44, 11.0), (48.0, 11.0), (48.7, 10.2), (48.7, 0)], PARK, 'Z', c, 32)
    slot_screw('Z', (0, y, 48.6), 7.0, 1.3, WHITE, 1.6, deg=35)
    cyl('Z', (16, y + 42, 0), 1.6, 44, 47.3, 'dark', 0.2, 14)
    # the spring plate with the pulling ring, the edge of the catch
    k = len(OUT)
    ext([(94, 0.0), (116, 0.0), (117, 1.0), (94, 1.0)], 'Y', -9, 9, PARK, 0.4)
    slot_screw('Z', (106, 0, 0.9), 2.6, 0.9, PARK, 0.9, deg=70)
    rod([(94 - q, w, 1.6) for q, w in ((0, -9), (4, -9), (22, 0), (4, 9), (0, 9))], 1.1, PARK, 8, closed=True, up=(0, 0, 1))
    moved(OUT[k:], Matrix.Translation((0, y, 42.2)) @ Matrix.Rotation(math.radians(-118), 4, 'Z'))
    ext([(-10, 0), (10, 0), (12, 2), (12, 4), (-12, 4), (-12, 2)], 'Z', z + 4, z + 20, PARK, 0.5, xf=Matrix.Translation((0, y + r - 2.4, 0)))
    # the first rounds over the mouth
    for i, x in enumerate((0.0,)):
        cartridge('7.62x54R', (x, y - 88, z + 4.0))
    take('mag', axis=[0, 0, 1], hinge=[0, y / 1000, 0], step=7.35)


def bolt():
    box((-9.5, 9.5), (-20, 108), (-7.0, 0.6), WHITE, 0.8)
    k = [(9, 92, -3.2), (20, 92, -3.2), (27, 91.6, -3.6), (34, 90.6, -4.6), (43, 89.2, -5.6)]
    rings([[(x, y + 5.0 * f * math.cos(t), z + 3.4 * f * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 18, endpoint=False)] for (x, y, z), f in zip(k, (0.9, 0.9, 1.0, 1.35, 1.5))], BLUE, b=0.8, seg=2)
    lathe([(42, 0), (42, 7.0), (45, 7.4), (47.4, 5.0), (48.2, 0)], BLUE, 'X', (0, 89.2, -5.6), 26)
    box((9.4, 19.4), (82, 102), (-7.2, 0.7), PARK, 0.9)
    take('bolt', travel=TRAVEL / 1000)


def bipod():
    """Both legs opened; folded they lie back under the barrel."""
    for s in (-1, 1):
        k = len(OUT)
        cyl('Z', (0, 0, 0), 7.6, -252, -14, BLUE, 1.0, 28)
        lathe([(-20, 0), (-20, 9.2), (-4, 9.2), (-1, 7.5), (-1, 0)], PARK, 'Z', (0, 0, 0), 28)
        cyl('X', (0, 0, 0), 8.6, -5, 5, PARK, 1.0, 28)
        lathe([(-262, 0), (-262, 5), (-250, 8.6), (-240, 8.6), (-239, 7.6), (-239, 0)], PARK, 'Z', (0, 0, 0), 26)
        ext([(-16, -262), (16, -262), (17, -257), (12, -252), (-12, -252), (-17, -257)], 'X', -9, 9, PARK, 1.2, seg=2)
        ext([(-5, -259), (5, -259), (1.4, -280), (-1.4, -280)], 'X', -2.6, 2.6, PARK, 0.6)
        moved(OUT[k:], Matrix.Translation((s * 11.5, 548, -43)) @ Matrix.Rotation(math.radians(-s * 23), 4, 'Y') @ Matrix.Rotation(math.radians(7), 4, 'X'))
    take('bipod', hinge=[0, 0.548, -0.043], fold=-92.0)


def model():
    stock()
    receiver()
    guard()
    barrel()
    sights()
    p = [v.co for o in OUT for v in o.data.vertices]
    length = max(v.y for v in p) - min(v.y for v in p)
    take('body')
    trigger()
    pan()
    bolt()
    bipod()
    return dict(muzzle=(0, MUZZLE, 0), sight=(0, POST, LINE), eye=(0, -150, LINE), mounts=dict(muzzle=(0, MUZZLE, 0)),
                grips=dict(grip_r=((17.5, -98, -42), (-0.10, 0.90, -0.42), (-0.97, -0.08, 0.14)), grip_l=((-12, 200, -39), (0.716, 0.697, -0.041), (0.1, 0.06, 0.99))),
                checks=[('length', length, LENGTH), ('sight radius', POST - NOTCH, RADIUS)])
