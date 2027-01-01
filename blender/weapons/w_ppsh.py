"""PPSh-41 with the drum of 71 rounds, 7.62x25 (the contract: gun_kit.py). The stations are measured on a photo of a museum piece (Commons):
0.608 mm per pixel, the muzzle at y = 499."""
from gun_kit import *

LENGTH, BARREL = 843, 269
MUZZLE, BUTT = 499.0, 499.0 - 843
NOTCH, POST, LINE = 57.0, 425.0, 29.0
TRAVEL = 78.0
DRUM = 169.0, -88.0, 77.0           # y of its middle, z of its axis, radius
WOOD, MATT, BLUE, PARK = 'birch', 'blued_matt', 'blued', 'phosphate'
SIDE = 17.2                         # half the width of the receiver

TOP = [(-339, -53), (-320, -50.5), (-213, -39), (-145, -36.5), (-128, -38.5), (-110, -39), (-93, -36), (-73, -25), (-53, -9.5), (-38, -1.5), (-20, 1.0), (104, 1.0)]
LOW = [(-339, -165), (-322, -163), (-273, -151), (-195, -127), (-150, -115), (-136, -114.5), (-120, -112), (-108, -101), (-88, -81), (-63, -63.5), (-35, -54.5), (-10, -50), (104, -46)]
WIDE = [(-340, 42), (-260, 45), (-170, 42), (-120, 37), (-90, 36), (-60, 40), (-30, 44), (104, 45)]


def shell(grow=0.0, low=-20.0, n=10):
    """The section of the pressed steel: flat flanks, a round top and round lower corners."""
    w, top = SIDE + grow, 18.2 + grow
    r, q = 12.5 + grow, 7.0 + grow
    up = [(w - r + r * math.cos(a), top - r + r * math.sin(a)) for a in np.linspace(0, math.pi / 2, n)]
    down = [(w - q + q * math.sin(a), low - grow + q - q * math.cos(a)) for a in np.linspace(0, math.pi / 2, n)]
    right = down + up
    return right + [(-x, z) for x, z in right[::-1]]


def stock():
    wood = body_y(-338, 104, TOP, LOW, WIDE, WOOD, p=[(-338, 2.3), (-130, 2.0), (-60, 2.4), (-20, 4.0), (104, 5.0)], p_low=[(-338, 2.6), (-120, 2.2), (-40, 2.6), (20, 3.4), (104, 3.6)], step=5, n=48, ends=0.9)
    k = len(OUT)                                                           # the butt plate with the trap
    ext(rrect(0, -109, 43, 113, 18, 8), 'Y', BUTT, -337.4, MATT, 1.3, seg=3, cuts=[ccyl('Y', (0, 0, -110), 11.6, BUTT - 3, BUTT + 1.6, 32)])
    cyl('Y', (0, 0, -110), 11.1, BUTT + 0.3, BUTT + 3, PARK, 0.5)
    for z in (-68, -152):
        slot_screw('Y', (0, BUTT + 0.4, z), 4.0, -1.0, BLUE, deg=z)
    shear(OUT[k:], 0.07, -109)
    moved(OUT[k:], Matrix.Translation((0, BUTT - min(v.co.y for o in OUT[k:] for v in o.data.vertices), 0)))
    for o in [wood]:
        for v in o.data.vertices:
            v.co.y += max(0.0, (-v.co.y - 290) / 48) * 0.07 * (v.co.z + 109)
    swivel((0, -215, -134), BLUE, 27, 14, 1.5, -18)
    for y in (-16, 88):                                                    # the cross bolts
        for s in (-1, 1):
            lathe([(20 * s, 0), (20 * s, 6.0), (22.6 * s, 6.0), (23.0 * s, 5.4), (23.0 * s, 0)], PARK, 'X', (0, y, -19), 26)
            slot_screw('X', (22.8 * s, y, -19), 3.6, 0.6 * s, BLUE, 1.2, deg=30 * s + y)


def receiver():
    hole = [cext([(25, 3.2), (112, 3.2), (112, 11.6), (30, 11.6), (30, 15), (38, 15), (38, 19.5), (25, 19.5)], 'X', 6, 40), cbox((-9.6, 9.6), (24, 205), (-12, 12.5)), cbox((-7, 7), (60, 108), (8, 40))]
    low = [(x, max(z, -2.0)) for x, z in shell()]
    ext(shell(0, -6.0), 'Y', -30, 232, MATT, 0.5, cuts=hole)
    box((-9.4, 9.4), (26, 204), (-12.5, -11.6), 'dark', 0)
    # the end cap: a round nose with its catch
    k = [(-40, 1.0), (-38, 9), (-33, 14.6), (-25, 17.6), (-12, 18.6), (-12, 1)]
    ext(k, 'X', -15.6, 15.6, MATT, 2.2, seg=3)
    ext(shell(0.9, 2.0), 'Y', -14, 24, MATT, 0.7, cuts=[cbox((-30, 30), (-20, 30), (-30, 3))])
    box((-13, 13), (-16, 23), (18.2, 20.6), MATT, 1.2, seg=2)
    for i in range(5):
        box((-9, 9), (-11 + i * 3.2, -9.6 + i * 3.2), (20.2, 21.3), MATT, 0.3)
    for s in (-1, 1):
        lathe([(15 * s, 0), (15 * s, 3.6), (18.8 * s, 3.6), (19.2 * s, 3.0), (19.2 * s, 1.7), (17 * s, 1.5), (17 * s, 0)], PARK, 'X', (0, -12, 8), 24)
    # the lower receiver in front of the stock: the housing of the magazine, its front edge swings up to the jacket
    front = spline([(190, -45), (197, -40), (202, -31), (211, -25), (228, -21.5), (246, -19.4)], 5)
    flank = [(103, 1.5), (103, -45.5)] + front + [(246, -8), (228, 1.5)]
    well = body_y(140.5, 197.5, -8, -60, 26, None, p=8, step=30, n=24, ends=0, keep=False)
    ext(flank, 'X', -SIDE - 0.5, SIDE + 0.5, MATT, 1.6, seg=3, cuts=[well])
    box((-12.4, 12.4), (141, 197), (-14, -12.5), 'dark', 0)
    for s in (-1, 1):
        # a pressed rim round the upper edge, ribs, the hinge, a rivet
        rod([(s * (SIDE + 0.5), y, z) for y, z in spline([(112, 1.6), (160, 1.6), (200, 1.0), (216, -4), (222, -12)], 5)], 1.0, MATT, 8)
        box(sorted((s * (SIDE - 0.5), s * (SIDE + 1.7))), (106, 116), (-43, 0), MATT, 1.0, seg=2)
        lathe([(s * 12, 0), (s * 12, 6.0), (s * (SIDE + 1.9), 6.0), (s * (SIDE + 2.4), 5.4), (s * (SIDE + 2.4), 0)], BLUE, 'X', (0, 209, -10.5), 30)
        slot_screw('X', (s * (SIDE + 2.2), 209, -10.5), 3.4, 0.5 * s, PARK, 1.2, deg=50)
        pin(*sorted((s * SIDE, s * (SIDE + 1.5))), 133, -37, 2.0, PARK)
    # the plate under the stock with the guard, the catch of the magazine
    box((-10.5, 10.5), (-30, 106), (-52.6, -44), MATT, 1.2, seg=2)
    strap(spline([(0, -28, -50), (0, -25, -57), (0, -24.5, -70), (0, -20, -79), (0, -10, -82.4), (0, 16, -83), (0, 42, -82.4), (0, 53, -78), (0, 57.5, -68), (0, 58.5, -57), (0, 62, -51)], 5), 13, 2.4, BLUE)
    ext([(112, -50), (131, -50), (132, -46), (139, -46), (139, -42), (110, -42)], 'X', -8, 8, PARK, 0.9)
    ext([(108, -46), (126, -48), (127, -55), (108, -54), (104, -50)], 'X', -6, 6, PARK, 1.2, seg=2)
    for i in range(4):
        box((-5.4, 5.4), (108.5 + i * 3.4, 110.0 + i * 3.4), (-55.8, -53), PARK, 0.3)
    # the fire selector in front of the trigger
    box((-3, 3), (18, 32), (-55, -50), PARK, 0.6)
    lathe([(-69, 0), (-69, 2.6), (-67.6, 3.4), (-64, 3.4), (-62, 2.2), (-54, 2.0), (-54, 0)], PARK, 'Z', (0, 25, 0), 18)


def jacket():
    outer, inner = shell(), shell(-1.9)
    slots = []
    for c, half in ((262, 22.5), (319, 22.5), (375.5, 22.5), (432.5, 23.5)):
        slots.append(cext(rrect(c, 4.0, 2 * half, 18.4, 9.0, 7), 'X', -40, 40))                          # the windows in both flanks
        slots.append(ext([(x, y) for y, x in rrect(c, 0, 2 * half - 8, 10.0, 4.9, 6)], 'Z', -40, 0, None, 0, keep=False))
        slots.append(ext([(x, y) for y, x in rrect(c, 0, 2 * half - 4, 7.0, 3.4, 6)], 'Z', 5, 40, None, 0, keep=False) if c < 400 else ext([(x, y) for y, x in rrect(c - 18, 0, 8, 7.0, 3.4, 6)], 'Z', 5, 40, None, 0, keep=False))
    slots.append(ccyl('X', (0, 476.5, 4.0), 11.2, -40, 40, 36))
    slots.append(cext([(478, -40), (501.2, 24), (540, 24), (540, -40)], 'X', -40, 40))                    # the slanted muzzle brake
    hull = ext(inner, 'Y', 236, 494.5, None, 0, keep=False, flat=False)
    ext(outer, 'Y', 231, 520, MATT, 0.4, limit=40, cuts=[hull] + slots)
    # the slanted front wall with the hole for the bullet
    wall = [(478.6, -19.5), (480.9, -19.5), (MUZZLE - 0.4, 17.4), (MUZZLE - 2.9, 17.4)]
    ext(wall, 'X', -SIDE + 1.0, SIDE - 1.0, MATT, 0.3, cuts=[ccyl('Y', (0, 0, 0), 6.0, 470, 520, 28), cbox((-5.2, 5.2), (470, 520), (8, 40))])
    tube(190, 466, [(190, 12), (232, 12), (234, 8.6), (452, 8.2), (466, 8.0)], PARK, 3.95, 40, 36)
    box((-15.3, 15.3), (232, 236), (-18, 16), 'dark', 0)
    # the sling swivel at the left
    lathe([(-SIDE + 1, 0), (-SIDE + 1, 4.6), (-SIDE - 1.4, 4.6), (-SIDE - 2.0, 4.0), (-SIDE - 2.0, 0)], PARK, 'X', (0, 245, -11), 20)
    rod([(-SIDE - 3.0 - (0.0 if b > -6 else 0.8), 245 + a, -19 + b) for a, b in rrect(0, 0, 24, 17, 5, 4)], 1.5, BLUE, 10, closed=True)


def sights():
    # the rear sight: the base with two cheeks, the turning L with its two notches
    box((-9.5, 9.5), (35, 79), (16.5, 20.2), BLUE, 0.9, seg=2)
    hump = [(36, 18), (36, 21.6), (40, 23.0), (47, 23.6), (52, 26.5), (55, 30.0), (58.5, 31.6), (62, 30.0), (65, 26.5), (70, 23.6), (76, 23.0), (79, 21.6), (79, 18)]
    for s in (-1, 1):
        ext(hump, 'X', *sorted((s * 7.3, s * 9.3)), BLUE, 0.6)
        pin(*sorted((s * 8.0, s * 10.5)), 58.5, 24.0, 2.2, PARK)
    n = 1.05                                                               # half the notch
    u = [(-6.4, 20), (6.4, 20), (6.4, LINE - 0.9), (5.4, LINE), (n, LINE), (n, LINE - 1.3)] + [(n * math.cos(a), LINE - 1.3 - n * math.sin(a)) for a in np.radians((30, 60, 90, 120, 150))] + [(-n, LINE - 1.3), (-n, LINE), (-5.4, LINE), (-6.4, LINE - 0.9)]
    ext(u, 'Y', NOTCH - 1.2, NOTCH + 1.2, BLUE, 0)
    ext([(NOTCH + 1, 20.4), (NOTCH + 11, 20.4), (NOTCH + 11, 22.6), (NOTCH + 1, 23.6)], 'X', -6.2, 6.2, BLUE, 0.5)
    cyl('X', (0, NOTCH + 1.6, 23.6), 2.2, -7.6, 7.6, PARK, 0.4, 18)
    # the front sight: the pressed hood with the hole above, the post
    arch = [(9.6, 15.5), (9.6, 29)] + [(9.6 * math.cos(a), 29 + 9.8 * math.sin(a)) for a in np.linspace(0, math.pi, 15)][1:-1] + [(-9.6, 29), (-9.6, 15.5)]
    inner = [(7.9, 10), (7.9, 29)] + [(7.9 * math.cos(a), 29 + 8.1 * math.sin(a)) for a in np.linspace(0, math.pi, 15)][1:-1] + [(-7.9, 29), (-7.9, 10)]
    ext(arch, 'Y', 413, 437, BLUE, 0.5, limit=40, cuts=[ext(inner, 'Y', 400, 450, None, 0, keep=False), ccyl('Z', (0, 425, 0), 4.2, 30, 50, 24), ccyl('X', (0, 425, 27), 3.0, -20, 20, 20)])
    for s in (-1, 1):
        box(sorted((s * 8.4, s * 13.6)), (413.5, 436.5), (15.0, 18.9), BLUE, 0.7)
    box((-6.5, 6.5), (417, 433), (16, 20.4), BLUE, 0.7)
    cyl('Z', (0, POST, 0), 3.3, 19, 22, PARK, 0.4, 20)
    lathe([(20, 0), (20, 1.6), (LINE - 4, 1.4), (LINE, 1.05), (LINE, 0)], PARK, 'Z', (0, POST, 0), 16)


def trigger():
    sweep(spline([(0, 4, -50), (0, 1, -56), (0, -2, -63), (0, -1.6, -70), (0, 2, -76), (0, 4, -78)], 5), rrect(0, 0, 7.4, 3.4, 1.4, 3), BLUE)
    take('trigger', hinge=[0, 0.005, -0.048], travel=-9.0)


def drum():
    y, z, r = DRUM
    a, b = y - 24, y + 24
    # two pressed halves with the seam, the round steps of the lids
    lathe([(a, 0), (a, 20), (a - 1.0, 22), (a - 1.0, 56), (a + 0.6, 58), (a + 0.6, r - 3), (a + 3, r - 0.4), (a + 13, r - 0.4), (a + 14.5, r + 0.5), (a + 17, r + 0.5), (a + 18.5, r - 0.4), (b - 10, r - 0.4),
           (b - 9.4, r + 0.9), (b - 2.5, r + 0.9), (b - 0.6, r - 1), (b - 0.6, r - 8), (b + 0.8, r - 10), (b + 0.8, 34), (b - 0.8, 31), (b - 0.8, 0)], BLUE, 'Y', (0, 0, z), 96)
    for i in range(6):                                                     # the pressed spokes of the rear lid
        xf = turn('Y', i * 60 + 30, (0, 0, z))
        body_y(a - 1.9, a + 1, z + 48, z + 27, 7, BLUE, p=2.4, step=1, n=16, ends=0.7, xf=xf)
    # the key of the spring in front, the latch of the lid
    cyl('Y', (0, 0, z), 12.5, b - 2, b + 2.2, PARK, 0.9, 32)
    gear('Y', (0, 0, z), 9.4, b + 2, b + 7.4, PARK, 20, 0.7, 0.7)
    box((-2.6, 2.6), (b + 6.8, b + 8.8), (z - 11, z + 11), PARK, 0.9, seg=2)
    box((-5, 5), (b - 2, b + 2), (z - 64, z - 46), PARK, 0.9, seg=2)
    # the neck that goes into the receiver, with the lips and the upper rounds
    ext([(a + 2, -30), (b - 1, -30), (b - 1, -11.5), (b - 8, -10), (a + 2, -10)], 'X', -10.5, 10.5, BLUE, 1.0, seg=2, cuts=[cbox((-7.2, 7.2), (a + 4.5, b - 6), (-26, 0))])
    for s in (-1, 1):
        box(sorted((s * 4.8, s * 8.2)), (a + 5, b - 12), (-11, -9.6), BLUE, 0.4)
    box((-13, 13), (a + 1, b - 1), (-36, -24), BLUE, 2.0, seg=2)
    for i, x in enumerate((0, 4.2)):
        cartridge('7.62x25', (x - 1.0, a + 5.5, -14.6 - i * 8.4), 'brass')
    take('mag')


def bolt():
    lathe([(44, 0), (44, 8.4), (45, 9.2), (113, 9.2), (114, 8.4), (114, 5.0), (112.8, 4.8), (112.8, 0)], 'white_steel', 'Y', (0, 0, 1.0), 36)
    box((-9.0, 9.0), (46, 112), (-9, 6), 'white_steel', 1.0)
    # the handle with the sliding safety
    ext([(100, 3.8), (111.5, 3.8), (111.5, 11.0), (100, 11.0)], 'X', 6, 22, 'white_steel', 0.8)
    box((19.0, 27), (100.5, 111), (1.6, 13.4), PARK, 1.2, seg=2)
    lathe([(25, 0), (25, 3.4), (29, 3.2), (34, 4.4), (40, 5.6), (43, 5.2), (44.4, 3.4), (44.8, 0)], BLUE, 'X', (0, 105.8, 7.4), 28)
    for i in range(3):
        box((20.5 + i * 2, 21.5 + i * 2), (101.5, 110), (13.0, 14.0), PARK, 0.2)
    take('bolt', travel=TRAVEL / 1000)


def model():
    stock()
    receiver()
    jacket()
    sights()
    p = [v.co for o in OUT for v in o.data.vertices]
    length = max(v.y for v in p) - min(v.y for v in p)
    take('body')
    trigger()
    drum()
    bolt()
    return dict(muzzle=(0, MUZZLE, 0), sight=(0, POST, LINE), eye=(0, -150, LINE), mounts=dict(muzzle=(0, MUZZLE, 0)),
                grips=dict(grip_r=((17.5, -98, -66), (-0.10, 0.90, -0.42), (-0.97, -0.08, 0.14)), grip_l=((-14, 96, -52), (0.716, 0.697, -0.041), (0.1, 0.06, 0.99))),
                checks=[('length', length, LENGTH), ('sight radius', POST - NOTCH, 368)])
