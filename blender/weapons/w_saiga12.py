"""Сайга-12 исп. 030: 12/76, barrel 430 mm, folding skeleton stock (open), walnut handguard, 8-round magazine. All stations in mm.

Photo (right view): the muzzle at x = 1901 px, 0.483 mm/px, bore row 354 (the photo is turned by about 0.6 degrees: z + 0.01 y).
Butt plate -327, muzzle 583, breech face 153, wood 167..381, rear sight notch 162, front post 518, sight line 50 over the bore.
The receiver, the cover, the lock work, the guard and the selector are the ones of w_akm.py, 34 mm wide (x * 34 / 32).
"""
from gun_kit import *
import importlib.util

_s = importlib.util.spec_from_file_location('w_akm_saiga', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'w_akm.py'))
K = importlib.util.module_from_spec(_s)               # a fresh copy of the AKM: its state is ours alone
_s.loader.exec_module(K)

LENGTH, BARREL, RADIUS = 910, 430, 356
BUTT, MUZZLE, FACE = -327, 583, 153
REAR, FRONT, AIM = 162, 518, 50                       # rear face of the notch blade, the post, the sight line
EYE = (0, -150, AIM)
WX = 34 / 32                                          # the Saiga receiver is 34 mm wide
BORE, R_BLOCK, R_MUZZLE = 9.15, 12.0, 11.0
GAS_Z = K.GAS_Z
WELL = (57.5, 148.2)                                  # the magazine well
PORT0 = 62                                            # the rear end of the long ejection port
LOW, HIGH = 167, 381                                  # the walnut handguard
TOPC = [(167, 29), (352, 29), (366, 25), (381, 22.5)]
BELLY = [(167, -23), (185, -26), (250, -27.5), (320, -27), (355, -25), (370, -20), (381, -11)]
WIDTH = [(167, 40), (188, 46), (300, 47), (360, 45), (381, 40)]
SLOTS, SLOT_Z = (243, 296, 349), 8                    # three slots at each side
# The magazine: its rear and front edge, z: y (the narrow body); the wide tower above it sits in the well.
REAR_E = [(-16, 61), (-40, 64), (-60, 68.5), (-70, 72), (-100, 86.5), (-125, 98.5), (-150, 111.5), (-175, 127), (-195, 141), (-207, 150)]
FRONT_E = [(-16, 146.6), (-50, 148.5), (-75, 153), (-100, 160), (-125, 171.5), (-150, 186), (-170, 199), (-188, 212)]
MAG_W, TOWER_W, Z0 = 13.6, 14.6, -19.8                # half widths; the height of the lips
SHELL_R, RIM_R, SHELL_L = 10.2, 11.1, 65
BLUE, STAMP, PARK, BLACK, WHITE, POLY, WOOD = 'blued', 'blued_matt', 'phosphate', 'enamel_black', 'white_steel', 'polymer', 'walnut'
ALL, M = [], {}
span, centre = K.span, K.centre


def part(role, **extras):
    if role == 'selector':
        moved(OUT, Matrix.Diagonal((WX, 1, 1, 1)))
    ALL.extend(OUT)
    take(role, **extras)


K.part, K.M, K.RESIN = part, M, POLY                  # the AKM functions make our parts, the grip is black plastic


def wide(k):
    moved(OUT[k:], Matrix.Diagonal((WX, 1, 1, 1)))


# ----------------------------------------------------------------------------- stock

def stock():
    # the hinge block behind the receiver: the axis at the left, the catch at the right
    ext([(-88.5, -40), (-88.5, 7), (-99, 7), (-110, 1), (-112, -4), (-112, -14), (-106, -27), (-100, -40)], 'X', -15, 15, BLACK, 1.2, seg=2)
    cyl('Z', (-13.2, -103.5, 0), 3.5, -36, 8.6, PARK, .6, 18)
    slot_screw('Z', (-13.2, -103.5, 8.6), 2.3, .7, BLUE, deg=20)
    cyl('X', (0, -98, -9), 4.2, 14, 17.6, PARK, .7, 20)
    for z in (-24, 0):
        K.dome(15, -94, z, 2.0, .7, PARK)
        K.dome(-15, -94, z, 2.0, -.7, PARK)
    rod([(13.8 * math.cos(a), -121 + 5 * math.sin(a), -8 + 13.8 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)],
        1.3, BLUE, 8, closed=True, up=(0, 1, 0))                                  # the sling ring on the upper tube
    # two steel tubes
    M['tube'] = cyl('Y', (0, 0, -8), 10.5, -264, -108, BLACK, .8, 32)
    cyl('Y', (0, 0, -8), 11.6, -126, -108, BLACK, .9, 32)
    rod(spline([(0, -96, -37), (0, -150, -52), (0, -200, -67), (0, -240, -79), (0, -262, -84), (0, -292, -84)], 5), 9.0, BLACK, 24)
    cyl('Y', (0, 0, -8), 12.8, -266, -240, POLY, 1.2, 32)                          # the collar of the butt on the tube
    # the butt: a plastic frame with a block between the tubes, a rubber plate with grooves
    M['butt'] = ext([(-317, 10.5), (-300, 10.5), (-262, 3.5), (-262, -20), (-257, -20), (-257, -31), (-264, -34), (-290, -34), (-296, -38),
                     (-296, -42), (-283, -42), (-283, -62), (-296, -62), (-296, -67), (-289, -71), (-285, -76), (-285, -95.5), (-291, -101),
                     (-300, -104.5), (-317, -104.5)], 'X', -15.5, 15.5, POLY, 2.0, seg=2)
    box((-15.9, 15.9), (-283.6, -282), (-60, -44), 'dark', 0)                      # the face of the block: a recess
    for z in (-10, -88):
        cyl('X', (0, -304, z), 3.0, -16.3, 16.3, PARK, .5, 16)
    M['pad'] = ext([(-327, -99), (-327, 6), (-323.5, 11.8), (-316, 11.8), (-316, -106), (-322, -106)], 'X', -17, 17, 'rubber', 2.2, seg=3,
                   cuts=[cbox((-20, 20), (-329, -325.8), (z, z + 1.8)) for z in range(-92, 0, 11)])


# ----------------------------------------------------------------------------- receiver, cover

def receiver():
    b = K.bottom
    cuts = [cbox((-TOWER_W / WX - .35, TOWER_W / WX + .35), WELL, (-45, b(100) + 3.2)),        # the magazine well
            cbox((-4.7, 4.7), (-16, 12), (-45, -27)),                                        # the slot of the trigger
            cbox((12, 20), (PORT0 + 2, K.COVER_END), (2.5, 12))]                              # the right wall is lower at the port
    for s in (-1, 1):                                                                        # the long pressed step over the well
        lo, hi = sorted((s * 15.35, s * 18))
        cuts.append(cext(rrect(112, -7 + K.SIDE, 52, 9, 3.6, 3), 'X', lo, hi))
        cuts.append(ccyl('X', (0, 76, -5 + K.SIDE), 2.4, lo, hi, 12))
    M['shell'] = rings([K.u_ring(K.BOX_REAR), K.u_ring(K.BOX_FRONT)], BLACK, b=.35, cuts=cuts)
    ext([(-88.6, b(-88.6) + .6), (-68, b(-68) + .6), (-68, 5.4), (-84, 5.4), (-84, 9), (-88.6, 7.6)], 'X', -15.2, 15.2, BLACK, .5)
    # the barrel trunnion is short: the chamber of the 12/76 begins right behind the long well
    ext([(WELL[1] + .4, b(149) + .6), (165.6, b(165.6) + .6), (165.6, 5.4), (WELL[1] + .4, 5.4)], 'X', -15.2, 15.2, PARK, .4,
        cuts=[ccyl('Y', (0, 0, 0), 11.5, 146, 157, 32)])
    cyl('Y', (0, 0, 0), 10.6, FACE - .8, FACE + 1.2, 'dark', .3, 24)                          # the chamber
    ext([(148.3, -14.5), (152, -9.5), (152, -6), (148.3, -10.5)], 'X', -5, 5, PARK, .3)      # the feed ramp
    # through the port with the bolt back: the dark lock work with the cocked hammer
    ext([(-68.3, b(-68) + .6), (54.5, b(54.5) + .6), (54.5, -15), (-68.3, -15)], 'X', -15.1, 15.1, 'dark', 0)
    ext([(37, -21), (40, -10.8), (20, -10.5), (6, -11.2), (4, -13.5), (20, -14.5), (30, -21)], 'X', -4.5, 4.5, PARK, .5)
    spring((-9, 33, -17), (9, 33, -17), 4.4, .8, 9, PARK, 8)
    for y, z in ((-72, 2.5), (-47, -10), (153.5, -10), (161, -10), (158, 2.5)):             # trunnion rivets
        K.dome(16, y, z + K.SIDE, 3.2, .9)
        K.dome(-16, y, z + K.SIDE, 3.2, -.9)
    for y, z, r in K.PINS:
        pin(-16.75, 16.75, y, z, r, PARK, .35, 16)
    pin(-16.8, 16.3, *K.PIVOT, 2.4, PARK, .4, 14)
    K.dome(16, -47, -24.5, 2.0, .7)                                                          # the stop of the selector, its notches
    for a in (-13, -24):
        y, z = K.PIVOT[0] + 96 * math.cos(math.radians(a)), K.PIVOT[1] + 96 * math.sin(math.radians(a))
        box((15.8, 16.12), (y - 2.2, y + 2.2), (z - .45, z + .45), 'dark', 0, xf=turn('X', a, (16, y, z)))
    for i, w in enumerate((2.2, 1.0, 2.2, 1.0, 1.6, 2.2, 1.0)):                               # "12/76" and the number, right side
        box((15.8, 16.12), (104 + i * 3.4, 104 + i * 3.4 + w), (-19.5, -16.6), 'dark', 0)
    K.side_rail()                                                                            # the dovetail for optics, left


def cover():
    ys, E = (-83, -80.5, -70, -58, -54.5), K.COVER_END
    M['cover'] = rings([K.arch(y) for y in ys + (E,)], BLACK, b=.3, cuts=[
        rings([K.arch(y, 1.0, 3) for y in (-82,) + ys[1:] + (E + 5,)], None, keep=False),
        # the slot of the handle and the long port of the 76 mm shell
        cext([(-9, 2), (-9, K.LIP + .2), (-3, K.SLOT), (PORT0 - 7, K.SLOT), (PORT0, K.PORT), (E + 6, K.PORT), (E + 6, 2)], 'X', 10, 24),
        cext([(97, 2), (97, K.LIP + .2), (103.5, 12), (E + 6, 12), (E + 6, 2)], 'X', -24, -10)])
    for i in range(9):                                                                       # cross ribs
        y = -44 + i * 20.5
        way = [K.roof(145 - 110 * j / 14, y, 1.1 if j in (0, 14) else .35) for j in range(15)]
        sweep(way, [(-2.5, -.4), (2.5, -.4), (1.6, 1.2), (-1.6, 1.2)], BLACK, up=(0, 1, 0))
    K.capsule(-K.HALF + .25, -66, 92, 14.6 + K.SIDE, 1.55, BLACK)
    K.capsule(K.HALF - .25, -66, -13, 14.6 + K.SIDE, 1.55, BLACK)
    box((-4.6, 4.6), (-86, -81.5), (8.2, 15.2), PARK, .7)                                     # the button of the spring guide
    box((-1.6, 1.6), (-86.25, -85.5), (9.6, 13.8), PARK, .2)
    rings([K.arch(y, 1.3, -7) for y in (K.BLOCK, 152)], BLACK, b=.4)                          # the plate that closes its mouth


def well_collar():
    """The steel collar round the magazine well, under the receiver."""
    ext(rrect(0, sum(WELL) / 2, 33.4, WELL[1] - WELL[0] + 5.5, 3, 3), 'Z', -33.5, -25.4, BLACK, .6,
        cuts=[cbox((-TOWER_W - .4, TOWER_W + .4), (WELL[0] + .2, WELL[1] + .5), (-40, -20))])


# ----------------------------------------------------------------------------- rear sight block and leaf

def sight_block():
    B = K.BLOCK
    cyl('Y', (0, 0, GAS_Z), 6.3, B - .4, B + 1, 'dark', .2, 20)                               # the tunnel of the piston
    ext([(B, 3), (167.4, 3), (167.4, 19.5), (166, 19.5), (152, 24), (B, 24)], 'X', -16.5, 16.5, BLACK, .6)
    ext([(103, 3), (B + 1, 3), (B + 1, 11.6), (108, 11.6)], 'X', -16.5, -9.6, BLACK, .5)      # the left shoulder with the number
    pin(-16.95, 16.95, 157, 12, 3.2, PARK, .35, 18)                                           # the barrel pin
    ext([(150.5, 3), (167.4, 3), (167.4, 27), (227, 27), (227, 32.5), (217, 41), (153, 41), (150.5, 36)], 'X', -10.5, 10.5, BLACK, .6)
    mirrored(lambda: ext([(160, 40), (161.5, 42.6), (199, 42.6), (203, 40)], 'X', 5.6, 8.6, BLACK, .4))      # the cams of the slider
    mirrored(lambda: ext([(203.5, 40), (205, 48.4), (216.5, 48.4), (219, 40)], 'X', 6.95, 10.4, BLACK, .6))  # the ears of the axis
    pin(-11, 11, 211, AIM - 4.8, 1.3, PARK, .3, 12)
    box((-2.6, 2.6), (167, 200), (40, 44.2), WHITE, .4)                                       # the flat spring under the leaf
    # the leaf is lower at its hinge: the eye sees the whole post through the notch
    M['leaf'], M['notch'] = leaf(211, REAR + 1.2, AIM, w=11, notch=1.7, slider=187, m=BLUE, scale=5, drop=1.5)
    at = (0, 222, 33)                                                                        # the lock of the gas tube, right
    cyl('X', at, 4.0, 10.2, 13.0, PARK, .5, 18)
    slot_screw('X', (13.0, 222, 33), 2.1, .6, BLUE, deg=30)
    box((11.0, 12.5), (200, 223), (30.2, 35.8), PARK, .6, xf=turn('X', 22, at))


# ----------------------------------------------------------------------------- barrel, gas system, front sight, muzzle

def barrel():
    # 24 mm to the gas block, a shoulder before it, 22 mm under the thread (the steps also keep the faces short for the hidden-face test)
    M['barrel'] = tube(FACE, MUZZLE - .5, [(FACE, R_BLOCK), (384.5, R_BLOCK), (385.5, R_BLOCK - .4), (497, R_BLOCK - .4), (497, R_BLOCK),
                                           (527, R_BLOCK), (527, R_MUZZLE), (MUZZLE - .5, R_MUZZLE)], BLUE, n=40, ch=.5)
    # the thread protector: a collar with wrench slots; the bore ends in it
    M['collar'] = tube(527.6, MUZZLE, [(527.6, 13.7), (531, 13.7), (531, 13.1), (534, 13.1), (534, 13.7), (MUZZLE, 13.7)], BLUE, bore=BORE,
                       depth=48, n=40, ch=.9, cuts=[cbox((-1.8, 1.8), (573, 590), (11.5, 17), xf=turn('Y', a)) for a in range(30, 360, 60)])
    gear('Y', (0, 0, 0), 14.1, 538, 552, BLUE, 40, .45, .6)                                   # its knurled band


def gas_system():
    z = GAS_Z
    lathe([(224, 0), (224, 8.0), (353, 8.0), (353, 0)], BLUE, 'Y', (0, 0, z), 28)             # the tube: its back shows over the wood
    for y in (238, 338):
        cyl('Y', (0, 0, z), 8.7, y, y + 6, BLUE, .6, 28)
    cyl('Y', (0, 0, z), 9.7, 350, 379, BLUE, .8, 28)                                          # the gas chamber in the nose of the wood
    gear('Y', (0, 0, z), 8.6, 378.4, 387, PARK, 20, .6, .8)                                   # the regulator
    slot_screw('Y', (0, 387, z), 4.2, 1.2, BLUE, w=1.4, deg=90)
    box((-3.6, 3.6), (354, 362), (z + 8, z + 11.8), BLUE, .7)                                 # the lug of the handguard
    ext([(352, 0), (381, 0), (381, z - 3), (376, z), (352, z)], 'X', -7, 7, BLUE, .8)
    cyl('Y', (0, 0, 0), 14.3, 352, 382.2, BLUE, .8, 40)
    pin(-10.6, 10.6, 368, -10, 1.5, PARK, .3, 12)


def front_sight():
    cyl('Y', (0, 0, 0), 14.3, 499, 527.6, BLUE, .7, 40)
    ext([(500.5, 8), (503, 26), (506.5, 42), (508, 49), (510, 51.5), (525, 51.5), (526.4, 49), (527, 42), (527, 8)], 'X', -8.2, 8.2, BLUE, .6,
        cuts=[cbox((-5.7, 5.7), (495, 535), (40.2, 62)), cext(rrect(514.5, 23, 13, 7.5, 2.8, 3), 'X', -12, 12)])
    cyl('X', (0, FRONT, 35.3), 4.6, -9, 9, PARK, .5, 20)
    M['post'] = lathe([(38, 0), (38, 1.9), (42.6, 1.9), (43, 1.5), (43, 1.0), (AIM - .2, 1.0), (AIM, .8), (AIM, 0)], BLUE, 'Z', (0, FRONT, 0), 16)
    for y in (506, 521):
        pin(-11.3, 11.3, y, -9.5, 1.5, PARK, .3, 12)


# ----------------------------------------------------------------------------- handguard

def handguard():
    slots = [cext(rrect(y, SLOT_Z, 25, 5.2, 2.5, 3), 'X', *x) for y in SLOTS for x in ((11, 30), (-30, -11))]
    M['wood'] = body_y(LOW, HIGH, TOPC, BELLY, WIDTH, WOOD, p=4.2, p_low=2.7, n=40, step=6, ends=3.0, cuts=slots)
    box((-11.6, 11.6), (226, 366), (2, 15), 'dark', 0)                                        # behind the slots
    rings([[(x * 1.06, y, z + .3 * (z > 0) - .5 * (z < 0)) for x, z in
            ((curve(WIDTH, LOW) / 2 * math.copysign(abs(math.cos(a)) ** (2 / (4.2 if math.sin(a) > 0 else 2.7)), math.cos(a)),
              3 + 26.6 * math.copysign(abs(math.sin(a)) ** (2 / (4.2 if math.sin(a) > 0 else 2.7)), math.sin(a)))
             for a in (2 * math.pi * (i + .5) / 40 for i in range(40)))] for y in (165.8, 170.5)], BLACK, b=.5)    # the steel ferrule at the rear
    swivel((0, 328, -30.5), BLUE, lean=75)                                                    # the sling loop below
    slot_screw('Z', (0, 300, curve(BELLY, 300) + .4), 3.4, -1.2, BLUE, deg=90)


# ----------------------------------------------------------------------------- bolt

def bolt():
    sec = [(x * WX, z) for x, z in ((-13.4, 6.8), (13.4, 6.8), (13.4, 14.5), (11.5, 19), (9.2, 19.6), (9.2, 24.5), (7.5, 28.3), (4, 30.3),
                                    (-4, 30.3), (-7.5, 28.3), (-9.2, 24.5), (-9.2, 19.6), (-11.5, 19), (-13.4, 14.5))]
    M['carrier'] = ext(sec, 'Y', 46, K.BLOCK - .5, PARK, .6, cuts=[
        cext([(40, 40), (40, 14), (46.5, 14), (84, 30.8), (84, 40)], 'X', -22, 22), cbox((6, 22), (72, 141), (0, 12.6))])
    K.paddle([(12.5, 141, 10.2), (20, 141, 10.25), (29, 141, 10.9), (37.5, 141.2, 12.4), (43, 141.6, 14.2), (45.5, 141.8, 15.2)],
             5.2, 2.9, (1, 1, 1, .97, .85, .5), BLUE)
    cyl('Y', (0, 0, GAS_Z), 4.6, K.BLOCK - 1.5, 262, WHITE, .5, 16)                           # the piston rod
    # the long bolt of the 12 gauge in the white: its face, the lug, the extractor
    lathe([(58, 0), (58, 10), (59, 11), (151.6, 11), (152.4, 10.2), (152.4, 7.5), (151, 7.3), (151, 0)], WHITE, 'Y', (0, 0, 0), 32)
    cyl('Y', (0, 0, 0), 1.3, 150.6, 151.3, 'dark', .1, 8)
    cyl('Y', (0, 0, 0), 3.4, 52, 58.5, PARK, .5, 12)
    box((9.6, 14.2), (132, 147.6), (-3.8, 3.8), WHITE, .6)
    box((9.8, 11.8), (120, 152.8), (-2.9, 2.9), PARK, .4, xf=turn('Y', -42))
    box((10.7, 12.2), (126, 131), (-1.3, 1.3), WHITE, .3, xf=turn('Y', -42))
    part('bolt', travel=.105)


# ----------------------------------------------------------------------------- magazine

def shell(y, z):
    """12/76: a red plastic hull with a star crimp, a brass head, a nickel primer."""
    c = (0, 0, z)
    lathe([(y, 0), (y, RIM_R - .7), (y + .5, RIM_R), (y + 1.5, RIM_R), (y + 1.9, SHELL_R + .15), (y + 16, SHELL_R + .15), (y + 16, 0)], 'brass', 'Y', c, 24)
    lathe([(y + 15.5, 0), (y + 15.5, SHELL_R), (y + SHELL_L - 4.5, SHELL_R), (y + SHELL_L - 1.5, 9.3), (y + SHELL_L, 7.4), (y + SHELL_L - 1.2, 5.6),
           (y + SHELL_L - 1.2, 0)], 'shell_red', 'Y', c, 24)
    lathe([(y - .3, 0), (y - .3, 2.9), (y + .4, 3.2), (y + .4, 0)], 'nickel', 'Y', c, 12)


def oval(f, t0, t1, x, df=.055):
    """A pressed oval outline down the side of the magazine."""
    a, b = K.mag_way(f - df, t0, t1, x, 9, 0), K.mag_way(f + df, t0, t1, x, 9, 0)
    cap = lambda p, q, p2, q2: tuple((np.array(p) + np.array(q)) / 2 + (np.array(p) - np.array(p2) + np.array(q) - np.array(q2)) * .45)
    rod(a + [cap(a[-1], b[-1], a[-2], b[-2])] + b[::-1] + [cap(a[0], b[0], a[1], b[1])], .85, POLY, 6, closed=True)


def magazine():
    K.REAR_E, K.FRONT_E = REAR_E, FRONT_E
    ring = lambda t, *a, **k: K.mag_ring(t, *a, half=MAG_W, rad=4.0, **k)
    hole = lambda: cbox((-12.4, 12.4), (63, 146), (-44, -8))
    M['mag'] = rings([ring(t) for t in np.linspace(0, 1, 25)], POLY, cuts=[hole()])
    # the wide tower that sits in the well, with the stop line under the collar
    M['tower'] = ext([(60, -15.6), (147.5, -15.6), (147.7, -26), (149.8, -49), (67, -68), (62.5, -42)], 'X', -TOWER_W, TOWER_W, POLY, 1.2, seg=2,
                     cuts=[hole()])
    mirrored(lambda: ext([(63.5, -40.5), (148.6, -34.5), (148.8, -36.9), (63.8, -42.9)], 'X', TOWER_W - .4, TOWER_W + .55, POLY, .3))
    box((-5, 5), (56.6, 61), (-42, -35), POLY, .7)                                            # the lug of the catch
    box((-4.5, 4.5), (146.5, 148.4), (-30, -22), POLY, .5)                                    # the front lug
    for side in (-1, 1):
        for f in (.22, .5, .78):
            oval(f, .37, .64, side * (MAG_W - .15))
        for f in (.3, .58, .86):
            oval(f, .71, .95, side * (MAG_W - .15))
    for t in np.linspace(.42, .96, 10):                                                      # cross ribs at the rear and at the front
        r, d, depth = K.mag_at(t)
        for q in (r + d * .15, r + d * (depth - .15)):
            rod([(-9.2, *q), (9.2, *q)], 1.0, POLY, 6, up=(0, 0, 1))
    rings([ring(1, -1.1, -.4), ring(1, -1.1, 2.8)], POLY, b=.7)                               # the floor plate and its catch
    r, d, depth = K.mag_at(1)
    n = np.array((d[1], -d[0]))
    q = r + d * depth * .5
    rod([(0, *(q + n * 2.4)), (0, *(q + n * 3.9))], 3.2, POLY, 14)
    # steel feed lips, the upper shells, darkness below them
    lip = [(12.7, -4), (12.7, 4.0), (11.6, 6.2), (9.4, 7.4), (7.0, 7.6), (7.0, 6.7), (9.1, 6.5), (10.8, 5.5), (11.6, 3.8), (11.6, -4)]
    for s in (1, -1):
        ext([(s * x, Z0 + w) for x, w in lip], 'Y', 62.6, 114, STAMP, .25)
    box((-12.0, 12.0), (63.4, 145.6), (-44.5, -37), 'dark', 0)
    shell(64.2, Z0 - 2.0)
    shell(64.2, Z0 - 22.2)
    part('mag')


def model():
    stock()
    K.grip()
    K.guard()
    k = len(OUT)
    receiver()
    cover()
    wide(k)
    well_collar()
    sight_block()
    barrel()
    gas_system()
    front_sight()
    handguard()
    part('body')
    K.trigger()
    magazine()
    bolt()
    K.selector()
    y = [v for o in ALL for v in span(o)]
    shell_, cov, post, notch, brl = M['shell'], M['cover'], M['post'], M['notch'], M['barrel']
    side = LOW + .75 * (HIGH - LOW)
    grips = dict(grip_r=K.GRIPS['grip_r'], grip_l=((-19.0, 235, -18.9), (0.716, 0.697, -0.041), (-0.002, 0.061, 0.998)))
    return dict(muzzle=(0, MUZZLE, 0), sight=(0, FRONT, AIM), eye=EYE,
                mounts=dict(muzzle=(0, MUZZLE, 0), sight=(0, 100, K.ROOF), side=(-curve(WIDTH, side) / 2, side, -3)),
                rail='dovetail', grips=grips,
                checks=[('overall length', max(y) - min(y), LENGTH), ('butt plate', min(y), BUTT), ('muzzle', max(y), MUZZLE),
                        ('barrel', span(M['collar'])[1] - span(brl)[0], BARREL), ('sight radius', centre(post) - span(notch)[0], RADIUS),
                        ('post over the bore', span(post, 2)[1], AIM), ('notch shoulders', span(notch, 2)[1], AIM),
                        ('receiver width', span(shell_, 0)[1] - span(shell_, 0)[0], 34), ('barrel at the block', span(brl, 0)[1] - span(brl, 0)[0], 24),
                        ('muzzle collar', span(M['collar'], 0)[1] - span(M['collar'], 0)[0], 27.4), ('handguard', span(M['wood'])[1] - span(M['wood'])[0], HIGH - LOW),
                        ('magazine floor', min(span(M['mag'], 2)), -207)])
