"""VAZ-2121 Niva: the 3-door off-road car with the clamshell bonnet. Made from numbers with blender/vehicles/fleet_kit.py and the workshop in
vaz2107.py.

Measured in two factory drawings (3dcar.ru/blueprints/vaz/vaz_2121_niva; getoutlines.com/blueprints/11033: 705 + 2200 + 835 mm with the
later bumpers, 1680 wide, 1640 high without load, tracks 1430 / 1400), in the manual of 1981 (niva-faq.msk.ru/tehnika/obsch/2121.pdf,
the dash on page 17) and in photos of Wikimedia Commons (Category:VAZ-2121). The bumpers here are the first ones: 3720 mm long.

    FLEET_KIT=<folder of fleet_kit.py> VEH_OUT=<folder> blender -b -P blender/vehicles/vaz2121.py -- [look] [views]

Frame: forward +Y, up +Z, right +X. The fixed panes of the sides are glass_4 and glass_5: there are no rear doors.
"""
import math, os, sys
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vaz2107 import (arch_lip, arch_shape, bench, bumper, curve, dial, door_card, empties, frame, groove, hull, jamb, light_shell, lighten, on_skin, overhead, pedals, plan,
                     round_poly, run, seat, steering_wheel, tyre, upper, vent, wiper)

AXLE, R = 1.100, 0.343
TRACK = (0.715, 0.700)
SEAT_X = 0.365
HUB_Z = 0.383               # the middle of the arches: without load the body stands 4 cm higher than in the drawing
WIDE = curve([(-1.833, 0.738), (-1.6, 0.770), (-1.2, 0.794), (-0.6, 0.805), (0.4, 0.806), (1.0, 0.802), (1.3, 0.794), (1.632, 0.776)])
TOP = curve([(-1.833, 1.080), (-1.3, 1.085), (0.50, 1.090), (0.71, 1.105), (1.126, 1.092), (1.41, 1.068), (1.56, 1.046), (1.61, 1.028), (1.632, 1.006)])
NOSE = curve([(0.34, 1.555), (0.50, 1.585), (0.62, 1.606), (0.86, 1.632), (0.93, 1.636), (0.98, 1.642), (1.01, 1.630)])
TAIL = curve([(0.34, -1.64), (0.50, -1.745), (0.68, -1.775), (0.84, -1.800), (0.93, -1.833), (1.09, -1.748)])
STATIONS = [1.632, 1.612, 1.57, 1.49, 1.40, 1.25, 1.05, 0.85, 0.68, 0.50, 0.20, -0.15, -0.50, -0.85, -1.10, -1.30, -1.50, -1.64, -1.75, -1.833]


def section(y):
    w, t = WIDE(y), TOP(y)
    e = 1.0 - 0.45 * max(0.0, min(1.0, (y - 1.35) / 0.28))
    s = max(t - 0.062 * e, 0.958)
    return [(0, 0.34), (w * 0.62, 0.34), (w - 0.075, 0.345), (w - 0.048, 0.372), (w - 0.040, 0.470), (w - 0.016, 0.505), (w - 0.006, 0.640), (w, 0.780), (w, 0.884), (w - 0.006, 0.893), (w - 0.009, 0.938),
            (w - 0.018, 0.947), (w - 0.046 * e, s), (w - 0.064 * e, t - 0.026 * e), (w - 0.12 * e, t - 0.011 * e), (0.45, t - 0.004), (0.20, t), (0, t + 0.002)]


def crown(y):
    return -0.022 * max(0.0, (y + 0.15) / 0.30) ** 2 - 0.034 * max(0.0, (-y - 0.90) / 0.60) ** 2


def levels(i=0.0):
    lv = lambda z, f, r, wf, wm, wr, bf=0.072, br=0.045, c=None, rc=0.06: plan(z, f - i, r + i, wf - i, wm - i, wr - i, bf, br, c, rc)
    return [lv(0.93, 0.690, -1.825, 0.746, 0.774, 0.731), lv(0.99, 0.640, -1.800, 0.740, 0.768, 0.729), lv(1.09, 0.556, -1.747, 0.724, 0.751, 0.712), lv(1.25, 0.425, -1.659, 0.691, 0.716, 0.680), lv(1.40, 0.302, -1.576, 0.659, 0.682, 0.648),
            lv(1.525, 0.200, -1.508, 0.632, 0.652, 0.621), lv(1.558 - i * 0.4, 0.168, -1.484, 0.612, 0.632, 0.602), lv(1.588 - i, 0.118, -1.436, 0.558, 0.578, 0.550, c=crown), lv(1.616 - i, 0.010, -1.330, 0.43, 0.45, 0.42, 0.06, 0.04, crown, 0.10),
            lv(1.632 - i, -0.110, -1.190, 0.24, 0.25, 0.24, 0.05, 0.03, crown, 0.10)]


GLASS = round_poly([(0.295, 1.106), (-0.462, 1.106), (-0.468, 1.494), (-0.040, 1.494), (0.085, 1.450)], [0.02, 0.02, 0.03, 0.10, 0.04], 4)
QUARTER = round_poly([(-0.566, 1.126), (-1.338, 1.138), (-1.246, 1.478), (-0.572, 1.492)], [0.03, 0.05, 0.07, 0.03], 4)
DOOR = round_poly([(0.469, 0.487), (-0.462, 0.487), (-0.524, 0.690), (-0.529, 1.090), (-0.507, 1.542), (0.030, 1.542), (0.139, 1.490), (0.464, 1.084)], [0.05, 0.04, 0.10, 0, 0, 0.05, 0.05, 0.02], 4)
SCREEN = round_poly([(-0.672, 1.118), (0.672, 1.118), (0.606, 1.530), (-0.606, 1.530)], 0.055, 4)
BACK = round_poly([(-0.560, 1.092), (0.560, 1.092), (0.512, 1.452), (-0.512, 1.452)], 0.055, 4)
ARCH = ((AXLE, 0.376, 0.452, 0.416, 0.504), (-AXLE, 0.380, 0.400, 0.434, 0.458))


def build(kit):
    k = kit('vaz2121', coat='a3402c', mud=0.62, seed=4)
    body = hull(k, 'paint', STATIONS, section, NOSE, TAIL, 0.034, (1.40, -1.50))
    k.cut(body, upper(k, 'paint', levels()), 'UNION')
    skin = k.tree(body)
    k.cut(body, k.prism(None, 'vinyl_b', [(0.62, 0.405), (0.62, 1.040), (-1.64, 1.040), (-1.66, 0.800), (-0.68, 0.800), (-0.68, 0.405)], 'x', -0.716, 0.716))
    k.cut(body, k.box(None, 'vinyl_b', (-0.49, -1.62, 0.560), (0.49, -0.60, 0.90)))
    inner = levels(0.040)
    inner[:2] = [[(x, y, 1.030) for x, y, z in inner[2]]]
    k.cut(body, upper(k, 'lining', inner))
    for s in (-1, 1):
        for c, rx, rz, _, _ in ARCH:
            k.cut(body, k.prism(None, 'rubber', [(c + rx + 0.006, 0.1), *arch_shape((c, HUB_Z), rx + 0.006, rz + 0.006, 0, math.pi, 18), (c - rx - 0.006, 0.1)], 'x', s * 0.505, s * 1.0))
        for g in (GLASS, QUARTER):
            k.cut(body, k.prism(None, 'paint_in', g, 'x', s * 0.50, s * 1.0))
    k.cut(body, k.prism(None, 'paint_in', SCREEN, 'y', -0.05, 1.2))
    k.cut(body, k.prism(None, 'paint_in', BACK, 'y', -1.30, -2.1))
    light_shell(k, body)

    front(k)
    rear(k, skin)
    # the clamshell: the line runs along the sides, up before the screen and across
    groove(k, body, skin, [(-0.660, 0.655), (0.660, 0.655)], 'z')
    groove(k, body, skin, [(-0.740, 0.966), (0.740, 0.966)], 'y')
    groove(k, body, skin, [(-0.600, 0.842), (-0.600, 1.10), (-0.545, 1.475), (-0.50, 1.500), (0.50, 1.500), (0.545, 1.475), (0.600, 1.10), (0.600, 0.842), (-0.600, 0.842)], 'y', -1)
    inside = k.tree(body)
    for s, side in ((-1, 'L'), (1, 'R')):
        groove(k, body, skin, [(1.600, 0.950), (0.690, 0.945), (0.640, 1.060)], 'x', s)
        if s > 0:
            groove(k, body, skin, [(-0.64, 0.74), (-0.64, 0.86), (-0.80, 0.86), (-0.80, 0.74), (-0.64, 0.74)], 'x', s, 0.004, 0.005)
        jamb(k, inside, s, DOOR)
        k.split_door(body, k.prism(None, None, DOOR, 'x', s * 0.58, s * 1.0), f'door_F{side}', 0.0035)
    lighten(body)
    k.give(body, 'body')

    k.pane(0, SCREEN, 'y', 1, skin, 0.010, seal=0.034, bar=0.006, step=0.24)
    k.pane(1, BACK, 'y', -1, skin, 0.010, seal=0.034, bar=0.006, step=0.24)
    sides(k, skin)
    wheels(k)
    under(k)
    cabin(k)
    wiper(k, skin, (0.02, 1.128), (-0.42, 1.170))
    wiper(k, skin, (-0.38, 1.125), (-0.625, 1.215))
    for i in range(14):
        x = (i - 6.5) * 0.026
        k.box('body', 'seal', (x - 0.008, 0.755, TOP(0.79) - 0.014), (x + 0.008, 0.830, TOP(0.79) + 0.0035))
    front_seat, back_seat = (-0.075, 0.655), (-0.860, 0.700)
    empties(k, [(-SEAT_X, *front_seat), (SEAT_X, *front_seat), (-0.36, *back_seat), (0.0, *back_seat), (0.36, *back_seat)], (1, 2, 4), -0.03,
            light_front=(0, 8.9, 1.0), engine=(0, 1.15, 0.88), fuel=(0.40, -1.25, 0.60), exhaust=(-0.36, -1.78, 0.36))
    return k


def front(k):
    y = lambda x: 1.662 - 0.032 * (abs(x) / 0.71) ** 2
    xs = [-0.708, -0.60, -0.46, -0.23, 0.0, 0.23, 0.46, 0.60, 0.708]
    # the black face with the lamps and the grille
    k.loft('body', 'plastic', [[(x, y(x) - d, z) for z, d in ((0.622, 0.075), (0.622, 0.016), (0.632, 0.010), (0.842, 0.010), (0.852, 0.016), (0.852, 0.075))] for x in xs], density=1.2)
    k.pipe('body', 'plastic', [(x, y(x) - 0.004, 0.626) for x in xs] + [(x, y(x) - 0.004, 0.848) for x in xs[::-1]], 0.01, seg=4, bend=1, closed=True, flat=(0.012, 0.016))
    grille = [x * 0.97 for x in xs[2:7]]
    k.loft('body', 'seal', [[(x, y(x) - d, z) for z, d in ((0.642, 0.03), (0.642, 0.0085), (0.836, 0.0085), (0.836, 0.03))] for x in grille])
    for i in range(7):
        z = 0.655 + i * 0.028
        k.loft('body', 'plastic', [[(x, y(x) + d, z + c) for c, d in ((-0.004, -0.02), (-0.003, 0.006), (0.003, 0.006), (0.004, -0.02))] for x in grille[::2]], density=1.3)
    for x in (-0.335, -0.11, 0.11, 0.335):
        k.box('body', 'plastic', (x - 0.004, y(x) - 0.02, 0.644), (x + 0.004, y(x) + 0.008, 0.834))
    for s in (-1, 1):
        c = Vector((s * 0.572, y(0.572), 0.737))
        k.lathe('body', 'chrome', [(0.084, -0.020), (0.084, 0.014), (0.089, 0.020), (0.097, 0.014), (0.100, -0.006), (0.100, -0.020)], c, (0, 1, 0), 28, density=1.5)
        k.lathe('lamp_front', 'lamp_front', [(0.0, 0.032), (0.030, 0.0305), (0.058, 0.025), (0.078, 0.016), (0.085, 0.008), (0.085, -0.012)], c, (0, 1, 0), 24)
        for j in range(3):                       # the flutes of the glass
            x = (j - 1) * 0.036
            h = 0.9 * math.sqrt(0.074 ** 2 - x * x)
            pts = [(c.x + x, c.y + 0.032 - 0.016 * ((x * x + t * t) / 0.078 ** 2), c.z + t) for t in (-h, 0, h)]
            k.pipe('lamp_front', 'lamp_front', pts, 0.003, seg=4, bend=1, flat=(0.0030, 0.0025))
        # the side lamp and the indicator above it
        f = lambda x: 1.645 - 0.034 * (abs(x) / 0.77) ** 2
        ring = lambda x, d0, d1, z0, z1: [(s * x, f(x) + d, z) for z, d in ((z0, d0), (z0, d1), (z1, d1), (z1, d0))]
        k.loft('body', 'plastic', [ring(x, -0.04, 0.012, 0.874, 0.962) for x in (0.452, 0.57, 0.688)], density=1.3)
        k.loft('lamp_front', 'lamp_front', [ring(x, 0.0, 0.019, 0.886, 0.950) for x in (0.464, 0.520)])
        k.loft('lamp_front', 'amber', [ring(x, 0.0, 0.019, 0.886, 0.950) for x in (0.524, 0.60, 0.676)])
    path = [(-0.832, 1.500), (-0.836, 1.700), (-0.800, 1.752), (-0.45, 1.788), (0.0, 1.798), (0.45, 1.788), (0.800, 1.752), (0.836, 1.700), (0.832, 1.500)]
    bumper(k, path, 0.486, -1)
    k.box('body', 'plate', (-0.262, 1.804, 0.492), (0.262, 1.810, 0.604))
    k.box('body', 'plastic', (-0.272, 1.775, 0.489), (0.272, 1.8045, 0.610))
    for s in (-1, 1):
        k.box('body', 'black', (s * 0.40, 1.50, 0.50), (s * 0.46, 1.77, 0.58))
    k.box('body', 'grey', (-0.66, 1.40, 0.335), (0.66, 1.56, 0.42), 0.02, 1)


def rear(k, skin):
    y = lambda x, z: TAIL(z) + 0.034 * (abs(x) / 0.738) ** 2
    for s in (-1, 1):
        ring = lambda x, a, b, d, back=-0.03: [(s * x, y(x, z) - o, z) for z, o in ((a, back), (a, d), (b, d), (b, back))]
        k.loft('body', 'plastic', [ring(x, 0.676, 0.808, 0.040) for x in (0.272, 0.46, 0.655)], density=1.3)
        for m, x0, x1, z0, z1 in (('amber', 0.560, 0.645, 0.686, 0.798), ('lamp_rear', 0.398, 0.556, 0.686, 0.798), ('lamp_white', 0.318, 0.394, 0.686, 0.798)):
            k.loft('lamp_rear', m, [ring(x, z0, z1, 0.053, 0.02) for x in (x0, (x0 + x1) / 2, x1)])
        for z in (0.724, 0.761):
            k.loft('body', 'plastic', [ring(x, z - 0.0015, z + 0.0015, 0.055, 0.03) for x in (0.321, 0.48, 0.642)])
        h = skin.ray_cast(Vector((s * 0.36, -4, 1.500)), Vector((0, 1, 0)))[0].y
        k.box('body', 'paint', (s * 0.332, h - 0.012, 1.470), (s * 0.388, h + 0.050, 1.522))
        k.box('body', 'rubber', (s * 0.600, -1.560, 0.220), (s * 0.800, -1.546, 0.500))
        k.box('body', 'rubber', (s * 0.600, 0.660, 0.190), (s * 0.790, 0.672, 0.440))
    k.box('body', 'plate', (-0.262, y(0, 0.74) - 0.014, 0.684), (0.262, y(0, 0.74) - 0.008, 0.796))
    # the handle with its two wings, the lamp of the number plate
    k.box('body', 'chrome', (-0.018, TAIL(0.885) - 0.030, 0.868), (0.018, TAIL(0.885) + 0.01, 0.900), density=1.5)
    k.box('body', 'chrome', (-0.070, TAIL(0.885) - 0.026, 0.880), (0.070, TAIL(0.885) - 0.016, 0.892), density=1.5)
    k.box('body', 'black', (-0.10, -1.815, 0.812), (0.10, -1.79, 0.832))
    path = [(-0.805, -1.560), (-0.815, -1.800), (-0.780, -1.858), (-0.45, -1.899), (0.0, -1.909), (0.45, -1.899), (0.780, -1.858), (0.815, -1.800), (0.805, -1.560)]
    bumper(k, path, 0.525, 1)
    for s in (-1, 1):
        k.box('body', 'black', (s * 0.40, -1.88, 0.54), (s * 0.46, -1.70, 0.62))
    k.cyl('body', 'rusty', (-0.36, -1.20, 0.385), (-0.36, -1.52, 0.385), 0.065, seg=10)
    k.pipe('body', 'rusty', [(-0.36, -1.50, 0.385), (-0.36, -1.65, 0.375), (-0.36, -1.79, 0.360)], 0.021, seg=8, bend=2)


def sides(k, skin):
    for s, c in ((-1, 'L'), (1, 'R')):
        for (y, rx, rz, ox, oz), a0, a1 in zip(ARCH, (0, -8), (190, 184)):
            arch_lip(k, 'paint', skin, s, (y, HUB_Z), (rx, rz), (ox, oz), math.radians(a0), math.radians(a1), 0.033)
        door = f'door_F{c}'
        k.pane(2 if s < 0 else 3, GLASS, 'x', s, skin, 0.010, seal=0.024, seal_node=door, bar=0.006, step=0.24)
        k.pane(4 if s < 0 else 5, QUARTER, 'x', s, skin, 0.010, seal=0.030, bar=0.006, step=0.24)
        k.pipe(door, 'chrome', [(on_skin(skin, s, 0.085, z), 0.085, z) for z in (1.110, 1.28, 1.440)], 0.01, seg=4, bend=1, flat=(0.008, 0.010), density=1.3)
        for node, a, b in (('body', 1.345, 0.480), (door, 0.455, -0.515), ('body', -0.545, -1.520)):      # the strip along the side
            n = max(4, round(abs(a - b) / 0.2))
            pts = [(on_skin(skin, s, a + (b - a) * i / n, 0.915) + s * 0.001, a + (b - a) * i / n, 0.915) for i in range(n + 1)]
            k.pipe(node, 'chrome', pts, 0.01, seg=4, bend=1, flat=(0.007, 0.005), density=1.3)
        for node, m, a, b, z in (('lamp_front', 'amber', 1.375, 1.480, 0.915), ('lamp_rear', 'lamp_rear', -1.545, -1.650, 0.915)):
            x = on_skin(skin, s, (a + b) / 2, z)
            k.box(node, m, (x - s * 0.02, a, z - 0.022), (x + s * 0.010, b, z + 0.022))
        x = on_skin(skin, s, -0.385, 1.035)
        k.box(door, 'plastic', (x - s * 0.018, -0.475, 1.012), (x + s * 0.008, -0.298, 1.060), density=1.4)
        k.box(door, 'chrome', (x + s * 0.004, -0.455, 1.030), (x + s * 0.024, -0.318, 1.048), density=1.4)
        for j in range(5):                        # the slots of the air outlet behind the pane
            a = Vector((-1.392, 1.425)).lerp(Vector((-1.480, 1.235)), j / 4)
            at = lambda dy, dz: (on_skin(skin, s, a.x + dy, a.y + dz) + s * 0.001, a.x + dy, a.y + dz)
            k.pipe('body', 'seal', [at(0.007, 0.016), at(-0.007, -0.016)], 0.01, seg=4, bend=1, flat=(0.018, 0.0035))
        gut = [(0.12, 1.545), (-0.10, 1.566), (-0.6, 1.572), (-1.1, 1.560), (-1.30, 1.535), (-1.40, 1.47)]
        k.pipe('body', 'paint', [((on_skin(skin, s, *g) or s * 0.63) + s * 0.004, *g) for g in gut], 0.008, seg=4, bend=2, flat=(0.008, 0.013))
        k.box('body', 'black', (s * 0.735, -0.700, 0.455), (s * 0.778, 0.700, 0.482))      # the dark line above the sill
        door_card(k, door, s, 0.717, -0.470, 0.445, 0.530, 1.030, (0.08, -0.22, 0.80), (0.20, 0.73))
        # the mirror on its stalk
        k.pipe(door, 'plastic', [(s * 0.752, 0.240, 1.095), (s * 0.785, 0.248, 1.150), (s * 0.815, 0.250, 1.190)], 0.010, seg=6, bend=2)
        k.box(door, 'plastic', (s * 0.752, 0.225, 1.165), (s * 0.906, 0.275, 1.265), 0.014, 2)
        k.box(door, 'mirror', (s * 0.762, 0.2215, 1.176), (s * 0.896, 0.2260, 1.254), density=1.5)
        k.hinges[door] = (s * 0.770, 0.469, 0.487)


def wheels(k):
    c = Vector((-TRACK[0], AXLE, R))
    t = tyre(k, c, R, 0.211, 0.178, -1)
    k.give(t, 'tyre_FL', 'rubber')
    k.parts['tyre_FL'].remove(t)
    p = [(0.0, 0.006), (0.052, 0.006), (0.060, 0.0), (0.098, 0.002), (0.115, 0.016), (0.165, 0.024), (0.178, 0.014), (0.186, 0.030), (0.200, 0.056), (0.218, 0.072), (0.207, 0.048), (0.204, -0.066), (0.0, -0.050)]
    rim = k.lathe(None, 'steel', p, c, (-1, 0, 0), 24, density=1.2)
    M = frame(c, (-1, 0, 0), (0, 1, 0))
    for i in range(12):
        a = math.pi * (i + 0.5) / 6
        e, n = Vector((math.cos(a), math.sin(a))), Vector((-math.sin(a), math.cos(a)))
        hole = [e * (0.142 + 0.010 * math.sin(b)) + n * 0.018 * math.cos(b) for b in (math.pi * j / 3 for j in range(6))]
        k.cut(rim, k.prism(None, 'seal', hole, 'z', -0.010, 0.08, M=M))
    more = [k.lathe(None, 'steel', [(0.0, 0.040), (0.026, 0.040), (0.034, 0.034), (0.038, 0.004)], c, (-1, 0, 0), 14, density=1.5)]
    for i in range(5):
        a = math.pi / 2 + i * 2 * math.pi / 5
        q = M @ Vector((0.070 * math.cos(a), 0.070 * math.sin(a), -0.002))
        more.append(k.cyl(None, 'steel', q, q + Vector((-0.016, 0, 0)), 0.011, 0.009, seg=6))
    k.wheel([('FL', c), ('FR', (TRACK[0], AXLE, R)), ('RL', (-TRACK[1], -AXLE, R)), ('RR', (TRACK[1], -AXLE, R))], c, {'tyre': [t], 'rim': [rim, *more]})


def under(k):
    """The beam of the rear axle with its springs and rods, the front drive, the transfer box, the shafts."""
    k.cyl('body', 'iron', (-0.62, -AXLE, R), (0.62, -AXLE, R), 0.040, seg=8)
    ball = [(0.0, -0.15), (0.05, -0.14), (0.11, -0.05), (0.122, 0.0), (0.11, 0.05), (0.06, 0.12), (0.0, 0.13)]
    k.lathe('body', 'iron', ball, (0, -AXLE, R), (0, 1, 0), 12)
    k.lathe('body', 'iron', [(r * 0.85, t * 0.85) for r, t in ball], (0.10, AXLE, R + 0.01), (0, 1, 0), 10)
    k.box('body', 'iron', (-0.50, AXLE - 0.07, 0.300), (0.50, AXLE - 0.01, 0.37), 0.02, 1)
    for s in (-1, 1):
        k.cyl('body', 'rubber', (s * 0.12, AXLE, R + 0.01), (s * 0.63, AXLE, R), 0.022, seg=6)
        k.cyl('body', 'iron', (s * 0.45, AXLE - 0.05, 0.31), (s * 0.63, AXLE, 0.27), 0.032, seg=6)
        k.cyl('body', 'black', (s * 0.47, -AXLE, 0.37), (s * 0.47, -AXLE, 0.60), 0.052, seg=8)
        k.cyl('body', 'iron', (s * 0.42, -AXLE, 0.30), (s * 0.40, -0.55, 0.36), 0.016, seg=6)
    k.box('body', 'iron', (-0.14, 0.72, 0.262), (0.14, 1.02, 0.38), 0.03, 1)
    k.box('body', 'iron', (-0.16, -0.22, 0.262), (0.13, 0.12, 0.38), 0.04, 1)
    k.cyl('body', 'iron', (0, -0.20, 0.315), (0, -0.97, 0.340), 0.028, seg=8)
    k.cyl('body', 'iron', (0.10, 0.10, 0.315), (0.10, 0.98, 0.345), 0.026, seg=8)


def cabin(k):
    k.box('body', 'mat', (-0.712, -0.678, 0.400), (0.712, 0.618, 0.420))
    k.box('body', 'mat', (-0.486, -1.615, 0.555), (0.486, -0.66, 0.575))
    k.prism('body', 'mat', [(-0.60, 0.41), (0.62, 0.41), (0.62, 0.62), (0.40, 0.56), (-0.05, 0.545), (-0.60, 0.48)], 'x', -0.150, 0.150, 0.03, 1)
    k.prism('body', 'mat', [(0.42, 0.41), (0.62, 0.41), (0.62, 0.66)], 'x', -0.712, 0.712)
    for s in (-1, 1):
        seat(k, s * SEAT_X, -0.075, 0.655, 0.49, 'vinyl', 'vinyl_b', 0.54, 0.34, length=0.49)
        k.box('body', 'mat', (s * 0.488, -1.655, 0.790), (s * 0.714, -0.685, 0.806))
    bench(k, -0.860, 0.700, 0.600, 'vinyl', 'vinyl_b', 1.120, 0.05)
    dash(k)
    # the three levers on the tunnel and the hand brake
    k.lathe('body', 'rubber', [(0.055, 0.0), (0.048, 0.02), (0.036, 0.03), (0.028, 0.055), (0.014, 0.075), (0.0, 0.078)], (0.0, 0.230, 0.548), (0, -0.15, 1), 12)
    for x, y, h, lean in ((0.0, 0.225, 0.245, -0.045), (-0.045, 0.075, 0.125, -0.02), (0.040, 0.055, 0.125, -0.02)):
        k.cyl('body', 'steel', (x, y, 0.54), (x, y + lean, 0.55 + h), 0.007, 0.006, seg=6)
        r = 1.0 if h > 0.2 else 0.72
        k.lathe('body', 'bakelite', [(0.0, -0.030 * r), (0.014 * r, -0.028 * r), (0.024 * r, -0.005), (0.022 * r, 0.012 * r), (0.010 * r, 0.022 * r), (0.0, 0.023 * r)], (x, y + lean, 0.565 + h), (0, -0.15, 1), 10)
    k.pipe('body', 'plastic', [(0.0, -0.33, 0.52), (0.0, -0.20, 0.59), (0.0, -0.10, 0.62)], 0.012, seg=6, bend=2)
    pedals(k, -SEAT_X, 0.515, 0.560)
    steering_wheel(k, (-SEAT_X, 0.235, 1.098), (0, -0.883, 0.469), 0.197, [math.radians(a) for a in (-8, 188)], (0.080, 0.032))
    overhead(k, 0.155, 1.520, 0.57)


def dash(k):
    """A black padded dash; the binnacle with five round instruments stands on it before the driver (manual, page 17)."""
    x0, x1 = -0.590, -0.140
    for a, b in ((-0.705, x0 + 0.005), (x1 - 0.005, 0.705)):
        k.prism('body', 'plastic', [(0.60, 1.030), (0.50, 1.055), (0.43, 1.078), (0.360, 1.090), (0.335, 1.060), (0.345, 0.900), (0.420, 0.855), (0.62, 0.855)], 'x', a, b, 0.012, 1, density=1.2)
    k.prism('body', 'plastic', [(0.60, 1.030), (0.50, 1.055), (0.43, 1.078), (0.405, 1.082), (0.405, 0.993), (0.339, 0.993), (0.345, 0.900), (0.420, 0.855), (0.62, 0.855)], 'x', x0 - 0.01, x1 + 0.01, density=1.2)
    shape = lambda d: round_poly([(x0 - d, 1.000), (x1 + d, 1.000), (x1 + d, 1.120 + d), (x1 - 0.055, 1.183 + d), (x0 + 0.055, 1.183 + d), (x0 - d, 1.120 + d)], [0.01, 0.01, 0.035, 0.045, 0.045, 0.035], 3)
    ring = lambda d, y: [(x, y, z) for x, z in shape(d)]
    k.loft('body', 'plastic', [ring(-0.004, 0.412), ring(-0.004, 0.330), ring(0.002, 0.322), ring(0.010, 0.327), ring(0.014, 0.412), ring(-0.004, 0.412)], caps=False, density=1.2)
    k.prism('body', 'plastic', shape(-0.002), 'y', 0.366, 0.408, density=1.2)
    D = lambda x, z: frame((x, 0.3635, z), (0, -1, 0))
    dial(k, D(-0.423, 1.110), 0.056, 0, 'x100', 0, 8000, 1000, 2, (-2.3, 2.3), (6000, 8000), 'r/min', 'needle_tach', divide=100)
    dial(k, D(-0.287, 1.110), 0.056, 1, 'km/h', 0, 180, 20, 2, (-2.3, 2.3), None, '', 'needle_speed')
    for i, (x, z, title, lo, hi, st, still) in enumerate(((-0.535, 1.128, 'L', 0, 40, 20, 0.35), (-0.535, 1.057, 'bar', 0, 8, 4, 0.5), (-0.183, 1.128, 'C', 50, 130, 40, 0.45))):
        dial(k, D(x, z), 0.028, 2 + i, title, lo, hi, st, 2, (-1.2, 1.2), None, '', None, still)
    for x, m in ((-0.196, 'red'), (-0.168, 'bulb')):
        k.cyl('body', m, (x, 0.370, 1.058), (x, 0.361, 1.058), 0.008, seg=8)
    for x in (0.02, 0.21):                     # the two round vents on the top of the middle
        c, n = Vector((x, 0.400, 1.086)), (0, -0.10, 1)
        k.lathe('body', 'plastic', [(0.046, -0.01), (0.046, 0.006), (0.054, 0.006), (0.058, -0.01)], c, n, 18)
        for j in range(5):
            w = math.sqrt(0.046 ** 2 - ((j - 2) * 0.016) ** 2)
            k.box('body', 'seal', (x - w, c.y + (j - 2) * 0.016 - 0.003, 1.082), (x + w, c.y + (j - 2) * 0.016 + 0.004, 1.091))
    # the middle: heater, switches, radio; the lid of the glove box; the shelf
    k.prism('body', 'plastic', [(0.60, 0.99), (0.325, 0.985), (0.318, 0.86), (0.380, 0.70), (0.440, 0.60), (0.60, 0.58)], 'x', -0.055, 0.285, 0.010, 1, density=1.2)
    k.box('body', 'seal', (-0.030, 0.314, 0.925), (0.260, 0.328, 0.970))
    for z in (0.938, 0.957):
        k.box('body', 'plastic', (-0.015, 0.308, z - 0.003), (0.140, 0.317, z + 0.003))
    k.box('body', 'bulb', (0.05, 0.304, 0.932), (0.062, 0.312, 0.944))
    for j in range(5):
        x = 0.005 + j * 0.055
        k.box('body', 'bakelite', (x - 0.017, 0.311, 0.880), (x + 0.017, 0.325, 0.906))
    k.box('body', 'bakelite', (-0.01, 0.318, 0.785), (0.24, 0.352, 0.838))
    for x in (0.01, 0.22):
        k.cyl('body', 'chrome', (x, 0.326, 0.811), (x, 0.308, 0.811), 0.011, 0.009, seg=8)
    k.box('body', 'plastic', (0.320, 0.332, 0.930), (0.665, 0.350, 1.050), 0.008, 1)
    k.cyl('body', 'chrome', (0.49, 0.336, 1.020), (0.49, 0.322, 1.020), 0.011, seg=8)
    k.box('body', 'plastic', (0.300, 0.300, 0.800), (0.690, 0.56, 0.816))
    vent(k, -0.690, -0.620, 0.960, 1.030, 0.338)


if __name__ == '__main__':
    run('vaz2121', build)
