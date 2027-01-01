"""SKS-45 (Simonov), 7.62x39 mm, Tula 1954, with its folded blade bayonet (the contract: gun_kit.py). The stations are measured on the photo of
the Armémuseum (Commons): 0.563 mm per pixel, the muzzle at y = 692."""
from gun_kit import *

LENGTH, BARREL, RADIUS = 1020, 520, 480
MUZZLE, BUTT = 692.0, 692.0 - 1020
NOTCH, POST, LINE = 193.0, 673.0, 31.0
TRAVEL = 92.0                       # of the bolt carrier, mm
WOOD, BLUE, MATT, PARK = 'birch', 'blued', 'blued_matt', 'phosphate'

TOP = [(-326, -33), (-240, -28.5), (-152, -24), (-140, -24.5), (-120, -31), (-100, -33), (-82, -28.5), (-62, -18), (-46, -9), (-24, -4), (0, -2), (100, -2.5), (118, -6), (140, -10),
       (196, -10), (212, 0), (230, 1.5), (408, 1.5)]
LOW = [(-318, -143), (-300, -139), (-200, -113), (-134, -98.5), (-113, -97.5), (-102, -91), (-86, -76), (-66, -62.5), (-40, -56), (0, -53), (60, -51), (110, -49), (170, -45), (215, -40.5),
       (260, -37.5), (330, -35.5), (370, -32), (408, -26)]
WIDE = [(-320, 39), (-240, 43), (-160, 41), (-110, 36), (-85, 35), (-60, 39), (-35, 44), (0, 46), (150, 46.5), (230, 46), (320, 43), (408, 36)]
RAKE = -0.082


def stock():
    grooves = [body_y(217, 314, [(217, -12), (230, -6.5), (300, -6.5), (314, -12)], [(217, -12.6), (230, -17.5), (300, -17.5), (314, -12.6)], [(217, 1), (232, 8.6), (300, 8.6), (314, 1)],
                      None, p=2.0, cx=s * 24.6, step=6, n=20, ends=0.2, keep=False) for s in (-1, 1)]
    wood = body_y(-323.5, 408, TOP, LOW, WIDE, WOOD, p=[(-323, 2.3), (-150, 2.0), (-80, 2.1), (-40, 3.0), (20, 4.2), (408, 3.6)], p_low=[(-323, 2.6), (-110, 2.3), (-40, 2.8), (110, 3.2), (300, 2.6), (408, 2.4)],
                  step=5, n=48, ends=0.8, cuts=grooves + [cbox((-4.2, 4.2), (334, 412), (-60, -15)), cbox((-11.9, 11.9), (99.5, 194.1), (-70, 20))])
    for v in wood.data.vertices:                                           # the rake of the butt
        v.co.y += max(0.0, (-v.co.y - 280) / 43) * RAKE * (v.co.z + 33)
    # the steel butt plate with the trap of the tool case
    k = len(OUT)
    ext(rrect(0, -88, 40, 110.5, 18, 8), 'Y', BUTT, -323.0, MATT, 1.3, seg=3, cuts=[ccyl('Y', (0, 0, -92), 11.4, BUTT - 3, BUTT + 1.6, 32)])
    cyl('Y', (0, 0, -92), 10.9, BUTT + 0.3, BUTT + 3, PARK, 0.5)
    for z in (-48, -130):
        slot_screw('Y', (0, BUTT + 0.4, z), 4.0, -1.0, BLUE, deg=z)
    shear(OUT[k:], RAKE, -33)
    swivel((0, -172, -111), BLUE, 26, 20, 1.5, -14)
    for s in (-1, 1):                                                      # the cross bolts
        slot_screw('X', (21.6 * s, -52, -32), 6.3, 0.9 * s, PARK, 1.3, deg=40 * s)
        lathe([(20.5 * s, 0), (20.5 * s, 7.6), (21.9 * s, 7.6), (22.2 * s, 7.0), (22.2 * s, 0)], PARK, 'X', (0, -52, -32), 28)
        slot_screw('X', (23.0 * s, 200, -14), 4.4, 0.7 * s, PARK, 1.2, deg=15)
        lathe([(21 * s, 0), (21 * s, 6.0), (23.1 * s, 6.0), (23.4 * s, 5.5), (23.4 * s, 0)], PARK, 'X', (0, 200, -14), 28)
    # the nose cap
    ext([(-18.4, 2.0), (-18.4, -12), (-13, -24), (-6, -27), (6, -27), (13, -24), (18.4, -12), (18.4, 2.0)], 'Y', 405, 413.5, BLUE, 1.0, seg=2, cuts=[cbox((-4.2, 4.2), (400, 420), (-40, -15))])


def receiver():
    hole = cbox((-11.5, 11.5), (100, 193.6), (-34, 40))
    low_right = cext([(108, 2), (116, -4.5), (186, -4.5), (186, 30), (108, 30)], 'X', 8, 40)
    sec = [(-17, -24), (17, -24), (17, 9.5), (14.5, 12), (-14.5, 12), (-17, 9.5)]
    ext(sec, 'Y', -44, 206, BLUE, 1.0, seg=2, cuts=[hole, low_right])
    # a step along both sides, where the metal lies on the wood
    for s in (-1, 1):
        box(sorted((s * 16, s * 18.6)), (-44, 106 if s > 0 else 206), (-16, 1.2), BLUE, 0.9, seg=2)
    box((16, 18.6), (106, 206), (-16, -6.4), BLUE, 0.9, seg=2)
    # the chamber end: the face of the barrel with the feed ramp, seen when the bolt is open
    cyl('Y', (0, 0, 0), 11, 192.5, 202, 'white_steel', 0.6, 36)
    cyl('Y', (0, 0, 0), 5.4, 192.2, 198, 'dark', 0.1, 24)
    # the cover: round top, a flat step at its edges, the slot of the takedown pin
    arch = [(17.0 * math.copysign(abs(math.cos(a)) ** 0.72, math.cos(a)), 7.0 + 16.8 * math.sin(a) ** 0.72) for a in np.linspace(0, math.pi, 21)]
    ext([(-17.0, -3)] + [(x, z) for x, z in arch[::-1]] + [(17.0, -3)], 'Y', -45.5, 62, BLUE, 0.9, seg=2)
    for s in (-1, 1):
        box(sorted((s * 15, s * 17.7)), (-43, 61), (6.5, 8.0), BLUE, 0.4)
    # the takedown lever at the right rear
    cyl('X', (0, -39, 1.5), 4.6, 15, 20.2, PARK, 0.8, 24)
    ext([(-43, -2.2), (-10, -1.4), (-7, 1.2), (-10, 4.6), (-43, 5.2)], 'X', 17.5, 20.0, PARK, 0.7, seg=2)
    cyl('X', (0, -18, 1.8), 2.6, 19, 21.6, PARK, 0.6, 20)
    cyl('X', (0, -39, 1.5), 3.4, -18.6, -15, PARK, 0.6, 20)
    for i, w in enumerate((1.4, 0.7, 1.4, 0.7, 1.1)):                     # factory marks on the left
        box((-17.85, -17.5), (104 + i * 3.1, 104 + w + i * 3.1), (3.6, 6.4), 'paint_white', 0)


def sights():
    # the base with its two ears, round the barrel
    ext([(198, -6), (266, -6), (266, 24), (259, 29.5), (250, 27), (244, 21.5), (238, 21), (220, 17), (206, 15), (198, 13.5)], 'X', -12.5, 12.5, BLUE, 1.2, seg=2,
        cuts=[cext([(192, 19), (262, 23.2), (262, 50), (192, 50)], 'X', -7.1, 7.1)])
    for s in (-1, 1):
        ext([(238, 20), (240, 27), (246, 31), (252, 29), (258, 32.2), (264, 31.5), (266, 27), (266, 16), (238, 16)], 'X', *sorted((7.3 * s, 10.6 * s)), BLUE, 0.7)
        pin(*sorted((9.5 * s, 12.0 * s)), 260, 26.6, 2.6, BLUE)
    leaf(260, NOTCH, LINE, 12.6, 1.6, 203, drop=1.8)
    # the front sight: the ring on the barrel, its stem, the round hood, the post on its drum
    cyl('Y', (0, 0, 0), 11.2, 662, 677, BLUE, 1.0)
    ext([(-5.6, 6), (5.6, 6), (5.2, 24), (-5.2, 24)], 'Y', 662.8, 676.2, BLUE, 0.9, seg=2, cuts=[ccyl('X', (0, 669.5, 16.2), 3.2, -10, 10, 20)])
    cyl('X', (0, 669.5, 16.2), 2.8, -4.4, 4.4, 'white_steel', 0.5, 20)
    lathe([(661, 8.3), (661, 10.0), (661.8, 10.6), (677.2, 10.6), (678, 10.0), (678, 8.3)], BLUE, 'Y', (0, 0, LINE), 44, closed=True)
    cyl('Z', (0, POST, 0), 3.4, 20, 24.8, PARK, 0.4, 24)
    lathe([(23, 0), (23, 1.5), (27.5, 1.25), (LINE, 0.98), (LINE, 0)], PARK, 'Z', (0, POST, 0), 16)
    tube(200, MUZZLE, [(200, 10.5), (408, 9.6), (520, 9.0), (520, 7.9), (600, 7.6), (MUZZLE, 7.4)], BLUE, 3.95)


def gas():
    # the upper handguard: lengthwise reeds, three vents at each side, the steel ferrules
    sec = []
    for i in range(61):
        a = math.pi * i / 60
        r = 15.0 - (0.55 if i % 4 in (1, 2) and 6 < i < 54 else 0.0)
        sec.append((r * math.cos(a) * 1.02, 11.3 + r * math.sin(a)))
    wood = ext([(15.3, 4.2)] + sec + [(-15.3, 4.2)], 'Y', 268, 405.5, WOOD, 0, cuts=[
        cext([(y, 0), (y + 21, 0), (y + 18, 8.6), (y + 3, 8.6)], 'X', -30, 30) for y in (284, 324, 364)])
    cyl('Y', (0, 0, 16), 8.5, 268, 405, 'dark', 0.3, 24)
    for y0, y1, g in ((263.5, 269.5, 0.9), (404, 410.5, 0.7)):
        ext([(16.2 + g - 0.9, 3.6)] + [((15.3 + g) * math.cos(a), 11.3 + (15.0 + g) * math.sin(a)) for a in np.linspace(0, math.pi, 25)] + [(-16.2 - g + 0.9, 3.6)], 'Y', y0, y1, BLUE, 0.6)
    # the gas tube, its block with the slope, the plug
    cyl('Y', (0, 0, 16.8), 6.6, 408, 502, BLUE, 0.8, 36)
    lathe([(409, 7.0), (409, 9.2), (411, 9.6), (417, 9.6), (418.5, 8.8), (418.5, 6.5)], BLUE, 'Y', (0, 0, 16.8), 36, closed=True)
    ext([(498, 8), (498, 24), (509.5, 24), (513, 21.5), (522, 9), (522, 2), (498, 2)], 'X', -8.6, 8.6, BLUE, 1.6, seg=3)
    cyl('Y', (0, 0, 0), 11.6, 502, 522, BLUE, 1.0)
    pin(-9.6, 9.6, 506, 9.6, 1.8, PARK)
    cyl('Y', (0, 0, 16.8), 5.0, 508, 512, PARK, 0.5)


def bayonet():
    z = -29.0
    # the blade lies edge down in the groove of the stock, with its fuller
    fuller = [body_y(372, 536, [(372, z + 2), (384, z + 5.2), (536, z + 5.2)], [(372, z + 1), (384, z - 1.6), (536, z - 1.6)], [(372, 0.5), (384, 3.0), (536, 3.0)], None, p=2, cx=s * 3.9, step=20, n=14, ends=0.1, keep=False) for s in (-1, 1)]
    sec = lambda y, a, b, t: [(0.25, y, b), (t, y, b + 6), (t, y, a - 1), (t - 0.6, y, a), (-t + 0.6, y, a), (-t, y, a - 1), (-t, y, b + 6), (-0.25, y, b)]
    rings([sec(338, -33.5, -37.5, 0.5), sec(350, -30, -39.6, 1.5), sec(368, -24.5, -41, 2.6), sec(390, -19.5, -40.6, 3.0), sec(470, -18.0, -38.6, 3.1), sec(549, -17.4, -36.6, 3.1)], 'white_steel', cuts=fuller)
    ext([(547, -15.5), (553, -15.5), (553, -37.5), (547, -37.5)], 'X', -5.2, 5.2, PARK, 0.9, seg=2)
    box((-4.5, 4.5), (552, 562), (-32, -19), PARK, 0.8)
    gear('Y', (0, 0, -25.5), 7.4, 560, 602, PARK, 26, 0.35, 0.8)
    cyl('Y', (0, 0, -25.5), 7.6, 601, 622, BLUE, 0.9, 32)
    # the ring that goes over the muzzle
    ext([(-4, -30), (4, -30), (3.4, -45), (-3.4, -45)], 'Y', 563.5, 575, BLUE, 0.8)
    lathe([(563, 7.7), (563, 9.6), (563.9, 10.3), (575.1, 10.3), (576, 9.6), (576, 7.7)], BLUE, 'Y', (0, 0, -51.5), 36, closed=True)
    # the lug on the barrel with the pivot
    lathe([(616, 7.2), (616, 10.2), (616.8, 11), (633.2, 11), (634, 10.2), (634, 7.2)], BLUE, 'Y', (0, 0, 0), 40, closed=True)
    for s in (-1, 1):
        ext([(617, -6), (633, -6), (636, -17), (636, -24), (631, -31), (622, -31), (617, -24)], 'X', *sorted((s * 6.2, s * 8.8)), 'bare', 0.8, seg=2)
    box((-6.4, 6.4), (616.6, 633.4), (-15.4, -6), BLUE, 0.6)
    box((-5.9, 5.9), (620, 634), (-31, -19), PARK, 1.2)
    slot_screw('X', (8.7, 627, -24.5), 4.2, 1.1, BLUE, 1.3, deg=50)
    cyl('X', (0, 627, -24.5), 3.6, -10, -8, BLUE, 0.5, 20)
    # the cleaning rod under the barrel
    rod([(0, y, -12.6) for y in (409, 500, 600, 676)], 2.5, PARK, 14)
    box((-4, 4), (662.6, 676.4), (-16.4, -8), BLUE, 1.0, seg=2)
    lathe([(676, 0), (676, 3.3), (682, 3.3), (683.5, 2.2), (683.5, 0)], PARK, 'Y', (0, 0, -12.6), 20)


def guard():
    strap(spline([(0, -23, -54), (0, -20.5, -62), (0, -18.5, -74), (0, -11, -83.5), (0, 3, -87), (0, 20, -87), (0, 32, -82), (0, 36.5, -70), (0, 38, -60), (0, 41, -52)], 5), 12, 2.5, BLUE)
    box((-9.5, 9.5), (-28, 70), (-55.2, -46), BLUE, 1.4, seg=2, cuts=[cbox((-3.4, 3.4), (-10, 12), (-60, -40))])
    # the safety behind the trigger, the catch of the magazine
    ext([(-14, -52), (-10, -52), (-9, -62), (-11, -74), (-14, -74), (-13.4, -62)], 'X', 4.0, 7.2, PARK, 0.7)
    ext([(82, -46), (90, -46), (89, -56), (86, -63), (83.5, -63), (84, -55)], 'X', -5, 5, PARK, 0.8)
    for i in range(3):
        box((-5.3, 5.3), (82.9, 84.2), (-62 + i * 2.2, -61 + i * 2.2), PARK, 0.2)
    box((-11.8, 11.8), (96, 112), (-52, -44), PARK, 0.9)


def trigger():
    sweep(spline([(0, 1, -50), (0, -2, -56), (0, -5, -64), (0, -4.6, -73), (0, -1, -80), (0, 3, -84)], 5), rrect(0, 0, 7.0, 3.4, 1.4, 3), BLUE)
    take('trigger', hinge=[0, 0.002, -0.046], travel=-10.0)


def magazine():
    w = 11.6
    outline = [(110.5, -40), (113, -62), (116.5, -77), (121, -80.3), (127, -80), (166, -63.5), (186, -52.8), (203, -44), (203, -38), (110.5, -36)]
    ext(outline, 'X', -w, w, BLUE, 1.6, seg=3, cuts=[cext([(113.5, -42), (117, -63), (122, -76), (166, -60), (196, -44), (196, 0), (113.5, 0)], 'X', -w + 1.1, w - 1.1)])
    for s in (-1, 1):                                                      # the pressed panel, the rivet
        ext([(118, -52), (122, -71), (126, -73), (160, -58.5), (172, -50)], 'X', *sorted((s * (w - 0.5), s * (w + 0.7))), BLUE, 0.6, seg=2)
        pin(*sorted((s * (w - 0.5), s * (w + 1.0))), 196, -44.5, 2.8, PARK)
    ext([(108, -50), (113, -50), (116, -63), (113, -65)], 'X', -7, 7, PARK, 0.6)
    # the follower arm and the upper rounds under the bolt
    for i in range(4):
        cartridge('7.62x39', ((4.3 if i % 2 else -4.3), 116.5 + i * 0.6, -15.5 - i * 8.0))
    box((-9, 9), (118, 174), (-46, -44), PARK, 0.5)
    take('mag', hinge=[0, 0.199, -0.0445], travel=62.0)


def bolt():
    # the carrier: a round top on a flat body, the clip guide and the round handle
    top = [(13.0 * math.cos(a), 8 + 12.6 * math.sin(a)) for a in np.linspace(0, math.pi, 17)]
    ext([(13.0, -3.6)] + top + [(-13.0, -3.6)], 'Y', 54, 181, 'white_steel', 0.7, cuts=[
        cbox((-4.6, 4.6), (100, 160), (17.5, 30)), cext([(112, 1.0), (172, 1.0), (172, 6.4), (116, 6.4)], 'X', 11.8, 20)])
    ext([(178, -3), (193, -3), (193, 24.5), (190, 25.5), (181, 25.5), (178, 21)], 'X', -12.8, 12.8, 'white_steel', 0.8, cuts=[
        cbox((-5.9, 5.9), (184.6, 200), (-10, 40)), cbox((-7.4, 7.4), (187.4, 189.8), (-10, 40))])
    for i in range(4):
        box((-4.3, 4.3), (104 + i * 13, 105.2 + i * 13), (17, 18.2), 'white_steel', 0.3)
    lathe([(11, 0), (11, 5.2), (14, 5.2), (16, 6.4), (18, 7.6), (33.2, 7.8), (34.2, 7.0), (34.2, 5.6), (32.4, 4.2), (31.8, 0)], 'bare', 'X', (0, 171.5, 20.6), 36)
    # the bolt with its face and the extractor
    cyl('Y', (0, 0, 0), 9.6, 120, 188, 'white_steel', 0.6, 36)
    lathe([(187, 0), (187, 5.9), (191.5, 5.9), (191.5, 8.8), (190.5, 9.5), (184, 9.5), (184, 0)], 'bare', 'Y', (0, 0, 0), 32)
    box((6.5, 10.8), (150, 191.8), (-2.6, 2.6), PARK, 0.6)
    cyl('Y', (0, 0, 0), 1.1, 186, 187.4, 'dark', 0.1, 12)
    take('bolt', travel=TRAVEL / 1000)


def clip():
    """The stripper clip stands in the guide of the open carrier: its way down is 82 mm."""
    y = 190.5 - TRAVEL + 3.0
    for i in range(10):
        cartridge('7.62x39', ((3.6 if i % 2 else -3.6), y, 22 + i * 8.6))
    z0, z1 = 15.5, 22 + 9 * 8.6 + 7
    for s in (-1, 1):
        ext([(s * 6.3, y - 1.6), (s * 7.1, y - 1.6), (s * 7.1, y + 2.8), (s * 5.4, y + 2.8), (s * 5.4, y + 2.1), (s * 6.3, y + 2.1)], 'Z', z0, z1, PARK, 0.15)
    box((-7.1, 7.1), (y - 2.1, y - 1.3), (z0, z1), PARK, 0.3)
    take('clip', travel=0.082)


def model():
    stock()
    receiver()
    gas()
    sights()
    bayonet()
    guard()
    p = [v.co for o in OUT for v in o.data.vertices]
    length = max(v.y for v in p) - min(v.y for v in p)
    take('body')
    trigger()
    magazine()
    bolt()
    clip()
    return dict(muzzle=(0, MUZZLE, 0), sight=(0, POST, LINE), eye=(0, -105, LINE), mounts=dict(muzzle=(0, MUZZLE, 0), sight=(0, 30, 23.8)), rail='dovetail',
                grips=dict(grip_r=((17, -84, -50), (-0.10, 0.84, -0.53), (-0.97, -0.10, 0.12)), grip_l=((-5, 262, -38), (0.55, 0.83, 0.05), (0.1, 0.0, 0.99))),
                checks=[('length', length, LENGTH), ('sight radius', POST - NOTCH, RADIUS)])
