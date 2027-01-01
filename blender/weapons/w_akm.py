"""AKMN in the AK-74M hand frame. All stations in mm.

The photo is taken from below the gun: it shows the near side face 4.4 mm too high against the bore, and the underside of
the receiver as a band. The outlines of the parts on the middle plane are as measured. The marks of the side faces
(rivets, pins, the edges of the cover) stand SIDE under their place in the photo, and the bottom of the receiver is
the middle of that band: it rises to the front, as in the photo.
"""
from gun_kit import *

LENGTH, BARREL, RADIUS = 880, 415, 378
BUTT, MUZZLE, CROWN, FACE = -324, 556, 541, 126
REAR, FRONT, AIM = 132, 510, 48
EYE = (0, -150, AIM)
GRIPS = dict(grip_r=((14.5, -97.6, -93.7), (-0.019, 0.988, 0.153), (-0.986, -0.044, 0.159)),
             grip_l=((-19.3, 241.9, -11.1), (0.716, 0.697, -0.041), (-0.002, 0.061, 0.998)))

# Right view, x = 56..1871, bore row 165. Y = (x - 56) * .48485 - 324.
BOX_REAR, BOX_FRONT = -89, 166
COMB = [(-319, -3), (-225, -3.4), (-175, -3.3), (-153, -8), (-133, -4.5), (-89, 6.5)]
TOE = [(-319, -97), (-283, -87), (-222, -70), (-164, -54), (-119, -43), (-89, -37)]
CHEEK = [(-319, 34), (-305, 37), (-259, 38), (-204, 37), (-170, 34), (-143, 31), (-115, 30), (-89, 32)]
LOW, HIGH = 166, 318
BELLY = [(166, -27.5), (179, -33.5), (190, -32), (214, -24), (278, -22.6), (318, -22)]
SWELL = [(166, 32), (180, 37), (211, 38), (236, 42), (252, 42), (290, 38), (318, 34)]
WOOD_TOP, UPPER_LOW, UPPER = 16.5, 20.3, (218.8, 316.8)
GAS_Z, TUBE_R, GAS = 25.5, 7.2, 378.5          # the axis of the gas tube over the bore, the rear of the gas block
RIVETS = [(-72, 2.5), (-47, -10), (109, -14), (139, 3), (156, 2.5)]       # trunnion rivets as in the photo (+ SIDE)
PINS = [(-5, -23, 2.6), (33, -17, 3.0), (45, -19.8, 2.4), (51, -10.5, 1.6)]    # trigger, hammer, sear, its spring
SIDE = -2.5
RAIL, LIP, ROOF, HALF = 6.0, 5.6, 34.0, 17.6     # top of the receiver walls; lower edge, top and half width of the cover
HUMP = [(-83, 16.5), (-80.5, 17.5), (-70, 23.5), (-58, 33.3), (-54.5, ROOF), (160, ROOF)]    # the top line of the cover
COVER_END, BLOCK = 147.6, 146.8                  # the front of the cover, the rear face of the sight block
SLOT, PORT = 13.5, 25.0                          # the upper edges of the slot of the handle and of the ejection port
PIVOT = (-27.5, -5.5)                            # the axis of the selector
# The magazine: its rear (outer) and front (inner) edge, z: y, measured each 10 mm; the floor runs from the last points.
REAR_E = [(-18.5, 55.9), (-35, 60.5), (-45, 63), (-55, 65.2), (-65, 67.5), (-75, 69.8), (-85, 72.8), (-95, 77), (-105, 82),
          (-115, 87.2), (-125, 93.5), (-135, 100), (-145, 107.5), (-155, 116), (-165, 125.5), (-175, 137), (-185, 150),
          (-196.5, 166)]
FRONT_E = [(-16.5, 113.3), (-35, 118.5), (-45, 121), (-55, 123.8), (-65, 127.5), (-75, 132), (-85, 137.5), (-95, 144),
           (-105, 151.5), (-115, 160), (-125, 169.5), (-135, 181), (-147, 199.5)]
MAG_W = 12.6                                     # half width of the magazine
BLUE, STAMP, PARK, BLACK = 'blued', 'blued_matt', 'phosphate', 'enamel_black'
WOOD, RESIN, WHITE = 'laminate', 'bakelite', 'white_steel'
ALL, M = [], {}


def part(role, **extras):
    ALL.extend(OUT)
    take(role, **extras)


def span(ob, i=1):
    q = [v.co[i] for v in ob.data.vertices]
    return min(q), max(q)


def centre(ob):
    return sum(span(ob)) / 2


def oval_loop(path, radius, up=(1, 0, 0)):
    rod(path, radius, BLUE, n=10, closed=True, up=up)


def stock():
    # The butt plate and the wooden heel share a small rake.
    wood = body_y(-319, -87, COMB, TOE, CHEEK, WOOD, p=2.1, p_low=2.65, n=28, step=5, ends=1.6)
    for v in wood.data.vertices:
        x, y, z = v.co
        v.co.y += max(0, (-y - 284) / 35) * (z + 96) * .049
    k = len(OUT)
    plate = ext(rrect(0, -50, 35, 94, 16, 8), 'Y', BUTT, -317.8, STAMP, 1.5, seg=3,
                cuts=[ccyl('Y', (0, 0, -50), 11.6, -327, -321.9, 32)])
    cyl('Y', (0, 0, -50), 11, -323.7, -321, PARK, .5)
    box((-6.8, 6.8), (-324.6, -322.4), (-60, -57.6), BLUE, .55)
    for z in (-18, -82):
        slot_screw('Y', (0, -323.7, z), 4, -1.5, BLUE, deg=z)
    for ob in OUT[k:]:
        for v in ob.data.vertices:
            v.co.y += (v.co.z + 96) * .049
    # Lower toe radius moves the extreme point slightly forward.
    moved(OUT[k:], Matrix.Translation((0, BUTT - min(span(o)[0] for o in OUT[k:]), 0)))
    ext([(-125, -4), (-122, -.5), (-95, 6.8), (-84, 6.9), (-84, -3), (-111, -6)], 'X', -6, 6, BLACK, .6)
    for y, z in ((-116, 1), (-96, 6.3)):
        slot_screw('Z', (0, y, z), 4.1, 1.5, BLUE, deg=y)
    # Swivel bracket under the toe, with a folded loop to port.
    at = (0, -264, -81)
    k = len(OUT)
    ext(rrect(-4, -264, 14, 30, 5), 'Z', -84, -76, BLACK, .6)
    for y in (-274, -254):
        slot_screw('Z', (-4, y, -83.6), 2.8, -1.3, PARK)
    cyl('Y', (-10, 0, -85), 3.2, -271, -257, BLUE, .4, 20)
    oval_loop([(-10 - .84 * w, -264 + y, -85 - .54 * w)
               for y, w in rrect(0, 6, 27, 12, 4, 4)], 1.55, (.54, 0, -.84))
    moved(OUT[k:], turn('X', 15, at))


def diamonds(side):
    # Closed moulded panel. Its perimeter and back share the edge vertices.
    bm = bmesh.new()
    rows = []
    for i in range(24):
        row = []
        z = -53 - i * 2.9
        for j in range(9):
            y = -62 - i * 1.41 + j * 2.85
            row.append(bm.verts.new((side * 15, y, z)))
        rows.append(row)
    for a, b in zip(rows, rows[1:]):
        for j in range(8):
            q = [a[j], a[j+1], b[j+1], b[j]]
            p = (a[j].co + b[j+1].co) / 2
            p.x += side * .68
            tip = bm.verts.new(p)
            for h in range(4):
                bm.faces.new([q[h-1], q[h], tip])
    rim = rows[0] + [r[-1] for r in rows[1:-1]] + rows[-1][::-1] + [r[0] for r in rows[-2:0:-1]]
    back = [bm.verts.new((side * 10, p.co.y, p.co.z)) for p in rim]
    bm.faces.new(back)
    for j in range(len(rim)):
        bm.faces.new((rim[j-1], rim[j], back[j], back[j-1]))
    solid(bm, RESIN)


def grip():
    # Flared cap, thumb hollow, long backstrap under the animation's palm.
    stations = [(-29, -70, -21, 12), (-32, -75, -18, 14), (-36, -76, -18, 15),
                (-43, -72, -18, 15), (-51, -72, -19, 14.6), (-57, -76, -26, 14.7),
                (-69, -85, -35, 14.7), (-83, -96, -41, 14.7), (-94, -104, -47, 14.7),
                (-112, -108, -57, 14.5), (-119, -109, -58, 15), (-124, -107, -57, 15.8),
                (-128, -103, -57, 15.3), (-131, -98, -59, 13.5)]
    ob = loft([(z, 0, (a+b)/2, w, (b-a)/2, 4.8) for z, a, b, w in stations], RESIN, n=32, b=1.2,
              cuts=[ccyl('Z', (0, -81, 0), 6.8, -136, -125)])
    k = len(OUT)
    cyl('Z', (0, -81, 0), 6.3, -129.8, -124, PARK, .45, 20)
    slot_screw('Z', (0, -81, -129.3), 4.5, -1.6, BLUE)
    for o in [ob] + OUT[k:]:
        for v in o.data.vertices:
            if v.co.z < -117:
                v.co.z -= .175 * (v.co.y + 81) * min(1, (-117 - v.co.z) / 8)
    for side in (-1, 1):
        diamonds(side)
        for y in (-63.7, -37.5):
            rod([(side*14, y, -51), (side*14, y-34, -121)], 1.21, RESIN, 8)
    return ob


def bottom(y):
    """The underside of the receiver: it is 9 mm nearer to the bore at the front."""
    return -33.5 + (y + 89) * .0353


def guard():
    strap(spline([(0, -47, -31), (0, -25, -33), (0, -20, -44), (0, -18, -57), (0, -12, -64),
                  (0, -2, -65), (0, 24, -64), (0, 33, -61), (0, 36, -52)], 4), 12, 2.5, STAMP)
    # Its two feet under the receiver; the front one carries the magazine catch.
    ext([(-26, bottom(-26) + 1.5), (-25, bottom(-25) - 3.1), (8, bottom(8) - 3.1), (12, bottom(12) + 1.5)], 'X', -8, 8, BLACK, .45,
        cuts=[cbox((-5, 5), (-16, 10), (-40, -26))])
    ext([(30, bottom(30) + 1.5), (31, bottom(31) - 3.2), (52, bottom(52) - 3.2), (53, bottom(53) + 1.5)], 'X', -12, 12, BLACK, .45)
    for x in (-8, 8):
        for y in (35, 48):
            cyl('Z', (x, y, 0), 2.3, bottom(y) - 4.3, bottom(y) - 2.2, PARK, .45, 16)
    mirrored(lambda: ext([(33,-28), (52,-28), (52,-48), (48,-56), (35,-56)], 'X', 6, 8.3, STAMP, .7))
    pin(-9.4, 9.4, 44, -47, 2)
    ext([(43,-33), (51,-29), (52,-34), (47,-45), (46,-55), (44,-69), (41,-68), (43,-54), (39,-48)],
        'X', -5.7, 5.7, BLUE, .55)
    spring((-5, 44, -47), (5, 44, -47), 3.6, .65, 5, PARK, 9)


def trigger():
    ext([(-10,-19), (6,-19), (7,-30), (3,-33), (-8,-35), (-12,-30)], 'X', -4, 4, PARK, .6)
    path = spline([(0,-2,-30), (0,-5,-36), (0,-5,-44), (0,-1,-51), (0,5,-55), (0,10,-56)], 4)
    sweep(path, rrect(0, 0, 7.4, 3.3, 1.45, 3), BLUE, b=.45, limit=45)
    part('trigger', hinge=[0, PINS[0][0] / 1000, PINS[0][1] / 1000], travel=-12.0)


# ----------------------------------------------------------------------------- receiver

def u_ring(y, t=1.2, r=2.8):
    """The section of the pressed receiver: a U of 1.2 mm sheet with the rails folded in."""
    zb = bottom(y)

    def arc(cx, rr, a0, a1):
        return [(cx + rr * math.cos(math.radians(a)), zb + r + rr * math.sin(math.radians(a))) for a in np.linspace(a0, a1, 4)]
    o = [(-12.6, RAIL), (-15.4, RAIL), (-16, RAIL - .6)] + arc(-16 + r, r, 180, 270) + arc(16 - r, r, 270, 360)
    o += [(16, RAIL - .6), (15.4, RAIL), (12.6, RAIL)]
    i = [(12.6, RAIL - t), (16 - t, RAIL - t)] + arc(16 - r, r - t, 360, 270) + arc(-16 + r, r - t, 270, 180)
    i += [(-16 + t, RAIL - t), (-12.6, RAIL - t)]
    return [(x, y, z) for x, z in o + i]


def dome(x, y, z, r, h, m=BLACK, n=14):
    """A rivet head on a side face at x; h (signed) = how far it stands out."""
    s = 1 if h > 0 else -1
    lathe([(x - s * .5, 0), (x - s * .5, r), (x + h * .35, r), (x + h * .8, r * .7), (x + h, r * .3), (x + h, 0)], m, 'X', (0, y, z), n)


def capsule(x, y0, y1, z, r, m, n=10):
    """A pressed lengthwise rib with round ends: half of it stands out of the sheet."""
    lathe([(y0, 0), (y0 + .8, r * .75), (y0 + 2.2, r), (y1 - 2.2, r), (y1 - .8, r * .75), (y1, 0)], m, 'Y', (x, 0, z), n)


def receiver():
    cuts = [cbox((-13.4, 13.4), (56.8, 116.8), (-45, bottom(87) + 3.2)),         # the magazine well
            cbox((-4.7, 4.7), (-16, 12), (-45, -27)),                             # the slot of the trigger
            cbox((12, 20), (79, COVER_END), (2.5, 12))]                           # the right wall is lower at the ejection port
    for s in (-1, 1):                                                             # the dimples that guide the magazine
        lo, hi = sorted((s * 15.35, s * 18))
        cuts.append(cext(rrect(87, -13.2 + SIDE, 21, 8, 3.9, 3), 'X', lo, hi))
        for y in (77, 92):
            cuts.append(ccyl('X', (0, y, -3.5 + SIDE), 2.3, lo, hi, 12))
    M['shell'] = rings([u_ring(BOX_REAR), u_ring(BOX_FRONT)], BLACK, b=.35, cuts=cuts)
    # the trunnions: the rear one carries the stock and shows behind the cover, the front one holds the barrel
    ext([(-88.6, bottom(-88.6) + .6), (-68, bottom(-68) + .6), (-68, 5.4), (-84, 5.4), (-84, 9), (-88.6, 7.6)], 'X', -15.2, 15.2, BLACK, .5)
    ext([(119.5, bottom(119.5) + .6), (165.6, bottom(165.6) + .6), (165.6, 5.4), (124.6, 5.4), (124.6, -11), (119.5, -14)], 'X', -15.2, 15.2,
        PARK, .4, cuts=[ccyl('Y', (0, 0, 0), 6.1, 118, 136, 24)])
    cyl('Y', (0, 0, 0), 6.0, 125.2, 127, 'dark', .3, 20)                           # the chamber
    ext([(121.5, -13.5), (124.8, -9), (124.8, -5.5), (121.5, -9.5)], 'X', -4.4, 4.4, PARK, .3)      # the feed ramp
    # what one sees through the port when the bolt is back: the dark lock work with the cocked hammer
    ext([(-68.3, bottom(-68) + .6), (54.5, bottom(54.5) + .6), (54.5, -15), (-68.3, -15)], 'X', -15.1, 15.1, 'dark', 0)
    ext([(37, -21), (40, -10.8), (20, -10.5), (6, -11.2), (4, -13.5), (20, -14.5), (30, -21)], 'X', -4.5, 4.5, PARK, .5)
    spring((-9, 33, -17), (9, 33, -17), 4.4, .8, 9, PARK, 8)
    for y, z in RIVETS:
        pin(-17.0, 17.0, y, z + SIDE, 3.3, BLACK, .9)
    for y, z, r in PINS:
        pin(-16.75, 16.75, y, z, r, PARK, .35, 16)
    pin(-16.8, 16.3, *PIVOT, 2.4, PARK, .4, 14)
    dome(16, -47, -24.5, 2.0, .7)                                                 # the stop of the selector and its two notches
    for a in (-13, -24):
        y, z = PIVOT[0] + 96 * math.cos(math.radians(a)), PIVOT[1] + 96 * math.sin(math.radians(a))
        box((15.8, 16.12), (y - 2.2, y + 2.2), (z - .45, z + .45), 'dark', 0, xf=turn('X', a, (16, y, z)))
    side_rail()


def side_rail():
    """AKMN: the dovetail for the night sight on a plate with three rivets, on the left."""
    box((-17.5, -15.7), (-42, 70), (-12.5, 5.0), BLACK, .5)
    ext([(-17.2, -8.5), (-24.8, -10.6), (-24.8, 2.6), (-17.2, .5)], 'Y', -34, 62, BLACK, .5,
        cuts=[cbox((-26, -22.6), (-27, 55), (-6.6, -1.4)), cbox((-26, -23.3), (17.5, 23.5), (-14, 6)),
              cext([(-26, 57), (-22, 64), (-26, 64)], 'Z', -14, 6)])
    box((-25.4, -17.2), (-39.5, -33.7), (-11.4, 3.4), BLACK, .6)                   # the stop at the rear
    for y in (-38, 66.2):
        dome(-17.5, y, -3.8, 2.1, -.8)
    dome(-22.6, 14, -4, 2.0, -.7)
    for i, w in enumerate((1.5, 1.1, 1.5, 1.5, 1.1, 1.5)):                        # serial number on the trunnion
        box((-15.62, -15.3), (112 + i * 2.6, 112 + i * 2.6 + w), (7.2, 9.8), 'dark', 0)


# ----------------------------------------------------------------------------- cover

def arch(y, inset=0.0, low=0.0):
    """The section of the cover at y: straight sides, a round top that gets lower at the rear (HUMP)."""
    h = float(np.interp(y, [p[0] for p in HUMP], [p[1] for p in HUMP]))
    k = (h - inset - LIP) / (ROOF - LIP)
    w = HALF - inset
    pts = [(w, LIP - low)]
    for i in range(17):
        t = math.pi * i / 16
        c, s = math.cos(t), math.sin(t)
        pts.append((w * math.copysign(abs(c) ** .74, c), LIP + (15.5 + 18.5 * abs(s) ** .91 - LIP) * k))
    return [(x, y, z) for x, z in pts + [(-w, LIP - low)]]


def roof(t, y, d=0.0):
    """A point of the roof of the cover, t degrees from the right side, d under the sheet."""
    c, s = math.cos(math.radians(t)), math.sin(math.radians(t))
    return (HALF - d) * math.copysign(abs(c) ** .74, c), y, 15.5 + (18.5 - d) * abs(s) ** .91


def cover():
    ys = (-83, -80.5, -70, -58, -54.5)
    M['cover'] = rings([arch(y) for y in ys + (COVER_END,)], BLACK, b=.3, cuts=[
        rings([arch(y, 1.0, 3) for y in (-82,) + ys[1:] + (COVER_END + 5,)], None, keep=False),
        # the slot of the charging handle and the ejection port, on the right
        cext([(-9, 2), (-9, LIP + .2), (-3, SLOT), (70, SLOT), (77, PORT), (COVER_END + 6, PORT), (COVER_END + 6, 2)], 'X', 10, 24),
        # the left edge is higher over the trunnion
        cext([(97, 2), (97, LIP + .2), (103.5, 12), (COVER_END + 6, 12), (COVER_END + 6, 2)], 'X', -24, -10)])
    for i in range(9):                                                            # cross ribs
        y = -44 + i * 20.5
        way = [roof(145 - 110 * j / 14, y, 1.1 if j in (0, 14) else .35) for j in range(15)]
        sweep(way, [(-2.5, -.4), (2.5, -.4), (1.6, 1.2), (-1.6, 1.2)], BLACK, up=(0, 1, 0))
    capsule(-HALF + .25, -66, 92, 14.6 + SIDE, 1.55, BLACK)                        # lengthwise ribs
    capsule(HALF - .25, -66, -13, 14.6 + SIDE, 1.55, BLACK)
    box((-4.6, 4.6), (-86, -81.5), (8.2, 15.2), PARK, .7)                          # the button of the recoil spring guide
    box((-1.6, 1.6), (-86.25, -85.5), (9.6, 13.8), PARK, .2)


# ----------------------------------------------------------------------------- rear sight block, rear sight

def sight_block():
    # the plate that closes the mouth of the cover, with the tunnel of the piston
    rings([arch(y, 1.3, -7) for y in (BLOCK, 152)], BLACK, b=.4)
    cyl('Y', (0, 0, GAS_Z), 6.3, BLOCK - .4, BLOCK + 1, 'dark', .2, 20)
    # the wide foot over the trunnion and the barrel
    ext([(BLOCK, 3), (209.5, 3), (209.5, 19.5), (166, 19.5), (152, 24), (BLOCK, 24)], 'X', -15.5, 15.5, BLACK, .6)
    ext([(103, 3), (BLOCK + 1, 3), (BLOCK + 1, 12 - .4), (108, 12 - .4)], 'X', -15.5, -9, BLACK, .5)     # left shoulder with the number
    pin(-15.9, 15.9, 156, 14.5 + SIDE, 3.2, PARK, .35, 18)                         # the barrel pin
    ext([(150.5, 3), (209.5, 3), (209.5, 40.5), (207.5, 42.5), (199, 42.5), (197.5, 37.6), (152.5, 37.6), (150.5, 33)], 'X', -10.5, 10.5,
        BLACK, .6)

    def ramp():                                                                   # the cams that lift the leaf
        ext([(152.5, 37), (153.5, 38.3), (178, 44.2), (186, 45.6), (192, 45.2), (197.8, 41), (197.8, 37)], 'X', 5.5, 9.3, BLACK, .5)
    mirrored(ramp)
    pin(-9.9, 9.9, 193, 41.6, 1.7, PARK, .3, 12)                                   # the axis of the leaf
    # the lock of the gas tube: a lever on the right side
    at = (0, 204, 37.5)
    cyl('X', at, 4.3, 10.2, 13.0, PARK, .5, 18)
    slot_screw('X', (13.0, 204, 37.5), 2.2, .6, BLUE, deg=30)
    box((11.0, 12.5), (181, 205), (34.3, 40.7), PARK, .6, xf=turn('X', 31, at))
    for y in (183, 186, 189):
        box((12.2, 13.1), (y, y + 1.5), (34.9, 40.1), PARK, .3, xf=turn('X', 31, at))


def rear_sight():
    box((-4.6, 4.6), (135.2, 196.5), (39.9, 44.0), BLUE, .5)                       # the leaf
    M['notch'] = ext([(-7, 38.6), (7, 38.6), (7, 46.4), (5.4, AIM), (-5.4, AIM), (-7, 46.4)], 'Y', REAR, 135.6, BLUE, .15,
                     cuts=[cbox((-.72, .72), (REAR - 2, 138), (46.4, 50))])
    box((-7.6, 7.6), (139.6, 148.4), (38.7, 45.5), BLUE, .6)                       # the slider and its two catches
    gear('X', (0, 144, 42.1), 3.8, 7.3, 10.8, PARK, 14, .5)
    gear('X', (0, 144, 42.1), 3.8, -7.3, -10.8, PARK, 14, .5)
    for i in range(10):                                                           # the scale 1 to 10
        w = 3.4 if i % 2 == 0 else 2.2
        y = 153 + i * 4.5
        box((-w, w), (y - .22, y + .22), (43.7, 44.14), 'paint_white', 0)
    box((-2.6, -1.2), (149.6, 150.6), (43.7, 44.14), 'paint_white', 0)             # the mark of the battle sight


# ----------------------------------------------------------------------------- barrel, gas system, front sight, muzzle

def barrel():
    M['barrel'] = tube(FACE, CROWN, [(FACE, 8.5), (402, 8.5), (402, 7.5), (522.5, 7.5), (522.5, 6.5), (CROWN, 6.5)], BLUE,
                       bore=3.9, depth=25, n=32, ch=.5)
    lathe([(521.5, 0), (521.5, 6.75)] + [(522 + k * .5, 7.1 if k % 2 == 0 else 6.75) for k in range(12)] + [(528, 6.75), (528, 0)],
          BLUE, 'Y', (0, 0, 0), 24)                                               # the thread of the compensator
    box((-5, 5), (205, 324), (11, UPPER_LOW + .4), 'dark', 0)                     # no light between the handguards


def gas_system():
    z = GAS_Z
    # the tube with its two pressed flutes, the ring at the front
    lathe([(209, 0), (209, TUBE_R), (GAS + .5, TUBE_R), (GAS + .5, 0)], BLUE, 'Y', (0, 0, z), 28, cuts=[
        cext(rrect(349, z + 1.3, 38, 4.6, 2.2, 3), 'X', 6.25, 9), cext(rrect(349, z + 1.3, 38, 4.6, 2.2, 3), 'X', -9, -6.25)])
    cyl('Y', (0, 0, z), 8.2, 373.5, GAS + .3, BLUE, .6, 28)
    cyl('Y', (0, 0, z), 8.0, 322, 327.5, BLUE, .6, 28)
    # the gas block: a chamber in line with the tube, a neck at 45 degrees, a ring on the barrel
    lathe([(GAS, 0), (GAS, 7.8), (GAS + .8, 8.6), (397, 8.6), (406.5, 0)], BLUE, 'Y', (0, 0, z), 28)
    ext([(402, 0), (428, 0), (428, 9.6), (417.5, 12.2), (402.5, 30.5), (398, 31), (381, 31), (379, 29.5), (379, 19.5), (381, 17.6),
         (389, 17.6), (402, 12)], 'X', -6.6, 6.6, BLUE, .8)
    cyl('Y', (0, 0, 0), 9.4, 401.5, 428, BLUE, .7, 32)
    for y in (408, 421):
        pin(-7.6, 7.6, y, -6.3, 1.5, PARK, .3, 12)
    # the bayonet lug under it
    ext([(-5.4, -17.5), (5.4, -17.5), (5.4, -14.6), (3.2, -13.6), (3.2, -8.5), (-3.2, -8.5), (-3.2, -13.6), (-5.4, -14.6)], 'Y',
        412.5, 428, BLUE, .5)


def front_sight():
    cyl('Y', (0, 0, 0), 10.2, 499.5, 522.5, BLUE, .6, 32)
    # the tower: a window, the drum across it, two ears that are open at the top
    ext([(501, 6), (503.5, 26), (506.3, 40), (507.3, 47), (509.2, 49.5), (515.3, 49.5), (517.2, 47), (518.2, 40), (519.8, 26),
         (521.6, 6)], 'X', -8.2, 8.2, BLUE, .6,
        cuts=[cbox((-5.7, 5.7), (495, 530), (38.2, 60)), cext(rrect(510.8, 18, 12.4, 7, 2.6, 3), 'X', -12, 12)])
    cyl('X', (0, 510.6, 33.3), 4.6, -9, 9, PARK, .5, 20)
    M['post'] = lathe([(36, 0), (36, 1.9), (40.6, 1.9), (41, 1.5), (41, 1.0), (AIM - .2, 1.0), (AIM, .8), (AIM, 0)], BLUE, 'Z',
                      (0, FRONT, 0), 16)
    box((-4.2, 4.2), (504, 520), (-17.5, -8), BLUE, .6)                            # the lug that holds the cleaning rod
    for y in (505.5, 516.5):
        pin(-7.9, 7.9, y, -7, 1.5, PARK, .3, 12)
    cyl('Y', (7.4, 0, -4.6), 1.5, 519, 527.6, WHITE, .3, 12)                       # the detent of the compensator
    # the cleaning rod
    cyl('Y', (0, 0, -13.5), 2.4, 323, 521.5, BLUE, .3, 14)
    lathe([(520.5, 0), (520.5, 3.1), (521.2, 3.5), (526.4, 3.5), (528.6, 2.2), (528.6, 0)], BLUE, 'Y', (0, 0, -13.5), 16,
          cuts=[cbox((-.7, .7), (525.6, 530), (-18, -9))])


def compensator():
    M['comp'] = tube(527, MUZZLE, 8.6, BLUE, bore=5.2, depth=14, n=32, ch=.8, cuts=[
        cext([(545, 9.8), (557.8, -3.0), (560, -3.0), (560, 12), (545, 12)], 'X', -12, 12, xf=turn('Y', 25)),
        cbox((5.6, 9.6), (526, 529.6), (-6.3, -2.9))])

# ----------------------------------------------------------------------------- handguards

UPPER_HALF = [(16.3, UPPER_LOW), (17.0, 24), (17.0, 28.6), (14.6, 33.6), (10.6, 37.2), (5.6, 39.6), (0, 40.3)]


def upper_ring(y, grow=0.0, swell=0.0):
    k = 1 + swell * math.sin(math.pi * (y - UPPER[0]) / (UPPER[1] - UPPER[0]))
    pts = [((x + grow * (x > 0)) * k, z + grow * (.8 if z > UPPER_LOW else -.6)) for x, z in UPPER_HALF]
    return [(x, y, z) for x, z in pts + [(-x, z) for x, z in pts[-2::-1]]]


def handguards():
    # lower: laminate with the palm swells
    M['lower'] = body_y(LOW, HIGH, WOOD_TOP, BELLY, SWELL, WOOD, p=5.0, p_low=2.5, n=36, step=6, ends=1.5)
    # its retainer with the lever, and the sling loop on the left
    body_y(316.8, 325, WOOD_TOP + 1.1, curve(BELLY, HIGH) - 1.2, curve(SWELL, HIGH) + 2.6, BLACK, p=5.0, p_low=2.5, n=36, step=10, ends=.7)
    cyl('X', (0, 321, -13), 3.0, 16.6, 19.6, BLUE, .5, 16)
    ext([(318.6, -12), (323.4, -12), (322.8, -2), (319.2, -2)], 'X', 17.4, 19.0, BLUE, .5)
    cyl('X', (0, 321, 2), 2.6, -17.5, -22.6, BLACK, .4, 14)
    oval_loop([(-21.7, 321 + a, -7 + b) for a, b in rrect(0, 0, 13, 24, 5, 3)], 1.5)
    # upper: round top, two flats, two vents on each side; steel ferrules
    ys = np.linspace(UPPER[0], UPPER[1], 19)
    vents = [cext(rrect(y, UPPER_LOW, 29, 8.6, 4, 3), 'X', *x) for y in (247.5, 291.5) for x in ((11.5, 22), (-22, -11.5))]
    rings([upper_ring(y, swell=.035) for y in ys], WOOD, b=1.0, seg=2, cuts=vents)
    for y0, y1 in ((213.8, 219.6), (316.2, 322.3)):
        rings([upper_ring(y, .9) for y in (y0, y1)], BLACK, b=.5)


# ----------------------------------------------------------------------------- bolt carrier, bolt

def paddle(path, a, b, scale, m, n=14):
    """The charging handle: an oval bar along a way in the XZ plane."""
    p = [Vector(q) for q in path]
    secs = []
    for i, q in enumerate(p):
        t = (p[min(len(p) - 1, i + 1)] - p[max(0, i - 1)]).normalized()
        v = t.cross(Vector((0, 1, 0))).normalized()
        u = v.cross(t)
        secs.append([tuple(q + u * (a * scale[i] * math.cos(w)) + v * (b * scale[i] * math.sin(w)))
                     for w in (2 * math.pi * j / n for j in range(n))])
    return rings(secs, m)


def bolt():
    sec = [(-13.4, 6.8), (13.4, 6.8), (13.4, 14.5), (11.5, 19), (9.2, 19.6), (9.2, 24.5), (7.5, 28.3), (4, 30.3), (-4, 30.3), (-7.5, 28.3),
           (-9.2, 24.5), (-9.2, 19.6), (-11.5, 19), (-13.4, 14.5)]
    # the carrier: lower at the rear (it goes under the slope of the cover), cut open over the head of the bolt
    M['carrier'] = ext(sec, 'Y', 46, BLOCK - .5, PARK, .6, cuts=[
        cext([(40, 40), (40, 14), (46.5, 14), (84, 30.8), (84, 40)], 'X', -20, 20), cbox((6, 20), (100, 133), (0, 12.6))])
    paddle([(12.5, 141, 10.2), (20, 141, 10.25), (29, 141, 10.9), (37.5, 141.2, 12.4), (43, 141.6, 14.2), (45.5, 141.8, 15.2)],
           5.2, 2.9, (1, 1, 1, .97, .85, .5), BLUE)
    cyl('Y', (0, 0, GAS_Z), 4.6, BLOCK - 1.5, 300, WHITE, .5, 16)                  # the piston in the gas tube
    cyl('Y', (0, 0, GAS_Z), 6.4, 300, 368, WHITE, .8, 16)
    # the bolt in the white: its face, the right lug, the extractor
    lathe([(60, 0), (60, 8.6), (61, 9.5), (123.2, 9.5), (124, 8.7), (124, 6.0), (122.6, 5.8), (122.6, 0)], WHITE, 'Y', (0, 0, 0), 28)
    cyl('Y', (0, 0, 0), 1.2, 122.2, 122.9, 'dark', .1, 8)
    cyl('Y', (0, 0, 0), 3.2, 54, 60.5, PARK, .5, 12)
    box((8.4, 12.4), (111, 122), (-3.6, 3.6), WHITE, .6)
    box((8.7, 10.5), (103, 124.6), (-2.7, 2.7), PARK, .4, xf=turn('Y', -42))
    box((9.6, 10.9), (106, 110), (-1.2, 1.2), WHITE, .3, xf=turn('Y', -42))
    part('bolt', travel=.12)


# ----------------------------------------------------------------------------- magazine

def mag_at(t):
    """The rear point, the direction to the front and the depth of the magazine at t (0 = the lips, 1 = the floor)."""
    zr = REAR_E[0][0] + (REAR_E[-1][0] - REAR_E[0][0]) * t
    zf = FRONT_E[0][0] + (FRONT_E[-1][0] - FRONT_E[0][0]) * t
    r, f = np.array((curve(REAR_E, zr), zr)), np.array((curve(FRONT_E, zf), zf))
    depth = float(np.linalg.norm(f - r))
    return r, (f - r) / depth, depth


def mag_ring(t, inset=0.0, down=0.0, half=MAG_W, s0=0.0, s1=1.0, rad=3.2):
    r, d, depth = mag_at(t)
    n = np.array((d[1], -d[0]))                   # out of the floor
    a, b = depth * s0 + inset, depth * s1 - inset
    out = []
    for x, s in rrect(0, (a + b) / 2, 2 * (half - inset), b - a, max(.6, rad - inset * .8), 3):
        q = r + d * s + n * down
        out.append((x, q[0], q[1]))
    return out


def mag_way(f, t0, t1, x, k=22, dip=1.1):
    """A way down the side of the magazine at the part f of its depth; its ends go into the sheet."""
    way = []
    for i, t in enumerate(np.linspace(t0, t1, k)):
        r, d, depth = mag_at(t)
        q = r + d * depth * f
        way.append((x - math.copysign(dip, x) * (i in (0, k - 1)), q[0], q[1]))
    return way


def cartridge(x, y, z):
    """7.62x39: a lacquered steel case, a copper-clad bullet."""
    c = (x, 0, z)
    lathe([(y, 0), (y, 5.1), (y + .5, 5.65), (y + 1.2, 5.65), (y + 1.5, 4.9), (y + 2.5, 4.9), (y + 3.2, 5.62), (y + 30.4, 5.05), (y + 33, 4.32),
           (y + 38.6, 4.32), (y + 38.6, 0)], 'lacquer', 'Y', c, 14)
    lathe([(y + 38, 0), (y + 38, 3.95), (y + 44.5, 3.9), (y + 49, 3.2), (y + 52.8, 2.0), (y + 55, .8), (y + 55.6, 0)], 'copper', 'Y', c, 14)
    lathe([(y - .3, 0), (y - .3, 2.1), (y + .5, 2.3), (y + .5, 0)], 'brass', 'Y', c, 10)


def magazine():
    M['mag'] = rings([mag_ring(t) for t in np.linspace(0, 1, 27)], STAMP, cuts=[
        rings([mag_ring(0, 1.3, -5)] + [mag_ring(t, 1.3) for t in (0, .04, .08, .105)], None, keep=False)])
    for side in (-1, 1):
        for f in (.17, .31, .45, .59):                                            # four pressed ribs
            rod(mag_way(f, .13, .93, side * (MAG_W - .15)), 1.25, STAMP, 6)
        # the wide band before them
        sweep(mag_way(.81, .13, .9, side * MAG_W, dip=.5), [(-.4 * side, -4.4), (.75 * side, -3.4), (.75 * side, 3.4), (-.4 * side, 4.4)], STAMP)
        for t in (.935, .955):                                                    # two short ribs over the floor
            r, d, depth = mag_at(t)
            a, b = r + d * depth * .2, r + d * depth * .62
            rod([(side * (MAG_W - 1.2), *a), (side * (MAG_W - .2), *(a + d * 2)), (side * (MAG_W - .2), *(b - d * 2)), (side * (MAG_W - 1.2), *b)],
                1.1, STAMP, 6)
    # the spine at the rear with the lug of the catch, the seam at the front, the front lug
    sweep([(0, *mag_at(t)[0]) for t in np.linspace(.07, .985, 24)], [(-5.2, -.5), (5.2, -.5), (4.4, .85), (-4.4, .85)], STAMP)
    sweep([(0, *(mag_at(t)[0] + mag_at(t)[1] * mag_at(t)[2])) for t in np.linspace(.09, .985, 24)],
          [(-1.6, .5), (1.6, .5), (1.1, -.7), (-1.1, -.7)], STAMP)
    box((-6, 6), (53.6, 62), (-42, -36), STAMP, .6)
    box((-4.5, 4.5), (112, 118.6), (-24.5, -18.5), STAMP, .6)
    # the floor plate with its step and the catch of the floor
    rings([mag_ring(1, -1.3, -.4), mag_ring(1, -1.3, 1.8)], STAMP, b=.5)
    rings([mag_ring(1, 0, 1.5, 9.6, .12, .88, 2.5), mag_ring(1, 0, 2.8, 9.6, .12, .88, 2.5)], STAMP, b=.4)
    r, d, depth = mag_at(1)
    n = np.array((d[1], -d[0]))
    q = r + d * depth * .3
    rod([(0, *(q + n * 2)), (0, *(q + n * 3.6))], 2.6, PARK, 12)
    # the lips and the upper rounds, along the top line
    y0, z0 = mag_at(0)[0]
    k = len(OUT)
    lip = [(12.9, -1.5), (12.9, 3.6), (11.7, 5.5), (9.2, 6.6), (7.0, 6.7), (7.0, 5.8), (8.9, 5.6), (10.4, 4.7), (11.0, 3.2), (11.0, -1.5)]
    for s in (1, -1):
        ext([(s * x, z0 + w) for x, w in lip], 'Y', y0 + .6, y0 + 38, STAMP, .25)
    cartridge(4.9, y0 + 1.5, z0 + .3)
    cartridge(-4.9, y0 + 1.5, z0 - 5.5)
    cartridge(4.9, y0 + 1.5, z0 - 11.3)
    d = mag_at(0)[1]
    moved(OUT[k:], turn('X', math.degrees(math.atan2(d[1], d[0])), (0, y0, z0)))
    part('mag')


# ----------------------------------------------------------------------------- selector

def selector():
    """Made in the safe place of the photo, then turned down to automatic fire: the handle of the bolt runs over it."""
    at = (0, *PIVOT)
    cyl('X', at, 7.0, 16.2, 18.0, BLACK, .5, 24)
    cyl('X', at, 4.4, 17.6, 19.6, PARK, .5, 20)
    ext([(-34.5, -2.5), (-33, -9.5), (-25, -12.4), (58, 4.3), (69.5, 7.3), (71, 11), (69, 13.2), (-1.5, 13.2), (-8, 8.8), (-30, 1.6)], 'X',
        16.45, 17.65, BLACK, .45)
    rod([(17.75, -21, -10.1), (17.75, 56, 5.5)], 1.15, BLACK, 8)                   # the pressed rib along its lower edge
    ext([(58, 3.6), (70, 6.8), (70, 8.4), (58, 5.2)], 'X', 17.2, 24.5, BLACK, .5)  # the shelf for the finger
    box((23.6, 24.9), (58.5, 69.5), (4.6, 10.4), BLACK, .5, xf=turn('X', 14.9, (24, 64, 6)))
    moved(OUT, turn('X', -13, at))
    part('selector', hinge=[.016, PIVOT[0] / 1000, PIVOT[1] / 1000], travel=-11.0)


def model():
    stock()
    grip()
    guard()
    receiver()
    cover()
    sight_block()
    rear_sight()
    barrel()
    gas_system()
    front_sight()
    compensator()
    handguards()
    part('body')
    trigger()
    magazine()
    bolt()
    selector()
    y = [v for o in ALL for v in span(o)]
    shell, cov, post, notch, brl = M['shell'], M['cover'], M['post'], M['notch'], M['barrel']
    under = LOW + .6 * (HIGH - LOW)
    side = LOW + .75 * (HIGH - LOW)
    return dict(muzzle=(0, MUZZLE, 0), sight=(0, FRONT, AIM), eye=EYE,
                mounts=dict(muzzle=(0, CROWN, 0), sight=(0, 89, ROOF), under=(0, under, curve(BELLY, under)),
                            side=(-curve(SWELL, side) / 2, side, -3)),
                rail='dovetail', grips=GRIPS,
                checks=[('overall length', max(y) - min(y), LENGTH), ('butt plate', min(y), BUTT), ('muzzle', max(y), MUZZLE),
                        ('barrel', span(brl)[1] - span(brl)[0], BARREL), ('sight radius', centre(post) - span(notch)[0], RADIUS),
                        ('post over the bore', span(post, 2)[1], AIM), ('notch shoulders', span(notch, 2)[1], AIM),
                        ('receiver width', span(shell, 0)[1] - span(shell, 0)[0], 32), ('cover width', span(cov, 0)[1] - span(cov, 0)[0], 36),
                        ('receiver length', span(shell)[1] - span(shell)[0], BOX_FRONT - BOX_REAR),
                        ('magazine floor', min(span(M['mag'], 2)), -196.5)])
