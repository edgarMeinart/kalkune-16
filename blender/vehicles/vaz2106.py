"""VAZ-2106, the saloon with the four round lamps, about 1983.

Its cabin, doors, roof, glass and underbody are those of the VAZ-2107 (vaz2107.py, measured in factory drawings): `saloon` makes
them. Here are its own parts: the nose, the tail, the chrome bumpers, the hub caps, the dash with the wood strip. The places come
from photos of Wikimedia Commons (Category:VAZ-2106) and the factory data: 4.166 m long with the overriders, 1.611 m wide.
"""
import math
from mathutils import Vector
from fleet_kit import frame, round_poly
import vaz2107 as base
from vaz2107 import FORM, TAIL, WIDE, curve, dial, hood, sweep, vent

NOSE = curve([(0.27, 1.60), (0.34, 1.64), (0.48, 1.71), (0.58, 1.782), (0.80, 1.824), (0.84, 1.806)])
LAMPS = ((0.452, 0.0685), (0.612, 0.0685))        # the two lamps of a side: x, radius
LAMP_Z = 0.701
BAND = (0.604, 0.797)                             # the grille with the lamps: from, to (z)
TAIL_LAMP = (0.338, 0.690, 0.592, 0.722)


def face(x, z):
    """The y of the nose."""
    return NOSE(z) - 0.030 * (x / 0.72) ** 2


def back(x, z):
    return TAIL(z) + 0.030 * (x / 0.72) ** 2


def strip(k, mat, at, x0, x1, z, half, out, deep=0.02, n=6, node='body', **kw):
    """A level bar on the nose or the tail: `out` metres before it."""
    s = 1 if at is face else -1
    rings = []
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        rings.append([(x, at(x, z) + s * d, z + h) for d, h in ((-deep, -half), (out * 0.6, -half), (out, 0), (out * 0.6, half), (-deep, half))])
    return k.loft(node, mat, rings, **kw)


def front(k, body):
    z0, z1 = BAND
    k.cut(body, k.box(None, 'seal', (-0.708, 1.700, z0), (0.708, 1.95, z1)))
    k.cut(body, k.prism(None, 'seal', round_poly([(-0.30, 0.530), (0.30, 0.530), (0.30, 0.566), (-0.30, 0.566)], 0.012, 2), 'y', 1.700, 1.95))
    frame_ = round_poly([(-0.712, z0 - 0.005), (0.712, z0 - 0.005), (0.712, z1 + 0.005), (-0.712, z1 + 0.005)], 0.016, 2)
    loop = []
    for a, b in zip(frame_, frame_[1:] + frame_[:1]):
        n = max(1, round(abs(b[0] - a[0]) / 0.18))
        loop += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
    k.pipe('body', 'chrome', [(x, face(x, z) + 0.002, z) for x, z in loop], 0.01, seg=4, bend=1, closed=True, flat=(0.010, 0.013), density=1.5)
    # the fine grille of bright bars, the upright in the middle with the badge
    k.box('body', 'seal', (-0.70, 1.702, z0 - 0.004), (0.70, 1.712, z1 + 0.004))
    for i in range(6):
        z = z0 + 0.016 + i * (z1 - z0 - 0.032) / 5
        strip(k, 'alu', face, -0.362, 0.362, z, 0.0032, -0.006, 0.022, 4, density=1.4)
    for i in range(23):
        x = -0.352 + i * 0.032
        y = [face(x, z) - 0.010 for z in (z0, z1)]
        k.loft('body', 'alu', [[(x - 0.0022, a, z), (x + 0.0022, a, z), (x + 0.0022, a - 0.016, z), (x - 0.0022, a - 0.016, z)] for a, z in zip(y, (z0 - 0.003, z1 + 0.003))], density=1.4)
    y = face(0, LAMP_Z)
    k.prism('body', 'chrome', round_poly([(-0.027, 0.667), (0.027, 0.667), (0.027, 0.737), (-0.027, 0.737)], 0.010, 3), 'y', y - 0.020, y + 0.004, density=2)
    k.prism('body', 'red', round_poly([(-0.022, 0.672), (0.022, 0.672), (0.022, 0.732), (-0.022, 0.732)], 0.007, 3), 'y', y, y + 0.0062, density=2)
    k.prism('body', 'chrome', [(-0.015, 0.692), (0.013, 0.690), (0.017, 0.699), (0.004, 0.701), (0.004, 0.722), (-0.010, 0.703), (-0.018, 0.701)], 'y', y + 0.004, y + 0.0085, density=2)
    for s in (-1, 1):
        # a black plate carries the two lamps
        rings = []
        for i in range(5):
            x = 0.372 + (0.702 - 0.372) * i / 4
            rings.append([(s * x, face(x, z) + d, z) for z, d in ((z0 - 0.003, -0.060), (z0 - 0.003, -0.013), (z1 + 0.003, -0.013), (z1 + 0.003, -0.060))])
        k.loft('body', 'black', rings)
        k.box('body', 'chrome', (s * 0.366, face(0.37, LAMP_Z) - 0.05, z0 - 0.003), (s * 0.374, face(0.37, LAMP_Z) - 0.002, z1 + 0.003), density=1.4)
        for x, r in LAMPS:
            c, n = Vector((s * x, face(x, LAMP_Z) - 0.014, LAMP_Z)), Vector((0, 1, 0.02))
            k.lathe('body', 'black', [(r + 0.016, -0.02), (r + 0.014, 0.010), (r + 0.007, 0.014), (r + 0.005, -0.02)], c, n, 26, closed=True)
            k.lathe('body', 'chrome', [(r + 0.0065, -0.004), (r + 0.006, 0.017), (r - 0.001, 0.019), (r - 0.002, -0.004)], c, n, 26, closed=True, density=1.6)
            k.lathe('lamp_front', 'lamp_front', [(r, -0.004), (r, 0.013), (r * 0.75, 0.025), (r * 0.40, 0.031), (0, 0.033)], c, n, 24)
            k.lathe('body', 'bulb', [(0, -0.018), (r, -0.018), (r, -0.006), (0, -0.010)], c, n, 20)
        # the indicators under the lamps
        for mat, x0, x1 in (('lamp_white', 0.540, 0.606), ('amber', 0.609, 0.690)):
            rings = [[(s * x, face(x, z) + d, z) for z, d in ((0.540, -0.02), (0.542, 0.009), (0.576, 0.009), (0.578, -0.02))] for x in (x0, x1)]
            k.loft('lamp_front', mat, rings)
        k.pipe('body', 'chrome', [(s * x, face(x, z) + 0.001, z) for x, z in ((0.536, 0.535), (0.695, 0.535), (0.695, 0.583), (0.536, 0.583))], 0.005, seg=4, bend=1, closed=True, flat=(0.006, 0.008), density=1.4)
        k.box('lamp_front', 'amber', (s * 0.730, 1.555, 0.700), (s * (WIDE(1.60) + 0.010), 1.625, 0.730), 0.004, 1)
    bumper(k, [(-0.744, 1.560), (-0.748, 1.800), (-0.716, 1.842), (-0.40, 1.872), (0.0, 1.880), (0.40, 1.872), (0.716, 1.842), (0.748, 1.800), (0.744, 1.560)], 0.372, -1, (0.300, 1.876))
    k.plate((0, 1.908, 0.438), (0, 1, 0), 'Ы 21-06 ЛТ')
    k.prism('body', 'grey', [(1.50, 0.30), (1.66, 0.33), (1.67, 0.40), (1.50, 0.40)], 'x', -0.66, 0.66, 0.01, 1)


def bumper(k, path, z, way, horn):
    """The chrome blade with the rubber strip, the two overriders and the rubber corners."""
    sec = lambda pts: [(way * a, z + b) for a, b in pts]
    n = len(path)
    sweep(k, 'body', 'chrome', path, sec([(-0.030, 0.004), (-0.004, 0.0), (0.008, 0.016), (0.011, 0.044), (0.011, 0.084), (0.006, 0.116), (-0.006, 0.130), (-0.030, 0.126)]), density=1.4)
    sweep(k, 'body', 'plastic', path[2:n - 2], sec([(0.004, 0.050), (0.017, 0.053), (0.017, 0.079), (0.004, 0.082)]), density=1.1)
    for p in (path[:3], path[n - 3:]):
        sweep(k, 'body', 'plastic', p, sec([(-0.020, 0.020), (0.012, 0.020), (0.018, 0.032), (0.018, 0.100), (0.012, 0.112), (-0.020, 0.112)]))
    d = 1 if horn[1] > 0 else -1
    for s in (-1, 1):
        y = horn[1]
        poly = [(y - d * 0.03, z - 0.022), (y + d * 0.012, z - 0.016), (y + d * 0.026, z + 0.008), (y + d * 0.026, z + 0.112), (y + d * 0.010, z + 0.142), (y - d * 0.03, z + 0.150)]
        k.prism('body', 'plastic', poly, 'x', s * horn[0] - 0.031, s * horn[0] + 0.031, 0.006, 1)
        k.box('body', 'iron', (s * 0.50, y - d * 0.28, z + 0.040), (s * 0.54, y - d * 0.012, z + 0.085))


def rear(k, body):
    x0, x1, z0, z1 = TAIL_LAMP
    for s in (-1, 1):
        k.cut(body, k.box(None, 'seal', (s * (x0 - 0.006), -2.205, z0 - 0.006), (s * (x1 + 0.006), -2.45, z1 + 0.006)))
        for mat, a, b in (('lamp_white', x0, 0.424), ('lamp_rear', 0.428, 0.584), ('amber', 0.588, x1)):
            rings = [[(s * x, back(x, z) - d, z) for z, d in ((z0, -0.03), (z0 + 0.002, 0.010), ((z0 + z1) / 2, 0.016), (z1 - 0.002, 0.010), (z1, -0.03))] for x in (a, b)]
            k.loft('lamp_rear', mat, rings)
        loop = [(x0 - 0.008, z0 - 0.008), (x1 + 0.008, z0 - 0.008), (x1 + 0.008, z1 + 0.008), (x0 - 0.008, z1 + 0.008)]
        k.pipe('body', 'chrome', [(s * a, back(a, b) - 0.002, b) for a, b in loop], 0.008, seg=4, bend=1, closed=True, flat=(0.010, 0.015), density=1.4)
        k.box('body', 'chrome', (s * 0.425, back(0.42, 0.66) + 0.02, z0), (s * 0.427, back(0.42, 0.66) - 0.014, z1), density=1.4)
    # the black field between the lamps with the number
    rings = [[(x, back(x, z) - d, z) for z, d in ((z0 - 0.010, -0.02), (z0 - 0.010, 0.004), (z1 + 0.010, 0.004), (z1 + 0.010, -0.02))] for x in (-0.322, 0, 0.322)]
    k.loft('body', 'plastic', rings)
    k.plate((0, TAIL(0.657) - 0.026, 0.655), (0, -1, 0), 'Ы 21-06 ЛТ')
    strip(k, 'chrome', back, -0.16, 0.16, 0.744, 0.011, 0.020, density=1.4)
    k.cyl('body', 'chrome', (0, -2.235, 0.775), (0, -2.266, 0.775), 0.014, 0.012, seg=10)
    M = frame((-0.49, TAIL(0.765) - 0.002, 0.768), (0, -1, 0.05))
    k.text('body', 'chrome', 'ЛАДА', M, 0.044, 0.005, bold=True, density=1.6)
    k.text('body', 'chrome', '1600', frame((0.50, TAIL(0.765) - 0.002, 0.768), (0, -1, 0.05)), 0.044, 0.005, bold=True, density=1.6)
    bumper(k, [(-0.734, -1.960), (-0.738, -2.208), (-0.706, -2.248), (-0.40, -2.276), (0.0, -2.283), (0.40, -2.276), (0.706, -2.248), (0.738, -2.208), (0.734, -1.960)], 0.352, 1, (0.430, -2.276))
    k.pipe('body', 'rusty', [(0.28, -2.225, 0.243), (0.28, -2.0, 0.250), (0.27, -1.75, 0.235)], 0.021, seg=8, bend=2)
    k.cyl('body', 'rusty', (0.27, -1.80, 0.232), (0.27, -1.55, 0.232), 0.055, seg=10)


def trims(k, skin):
    """The bright strip along the crease of the side: the mark of the 2106."""
    runs = {'body': [(1.70, 0.700), (-1.160, -2.17)], 'door_F': [(0.660, -0.236)], 'door_R': [(-0.272, -1.120)]}
    for s, c in ((-1, 'L'), (1, 'R')):
        for node, spans in runs.items():
            for a, b in spans:
                n = max(3, round(abs(b - a) / 0.16))
                pts = [Vector((base.on_skin(skin, s, a + (b - a) * i / n, 0.762) + s * 0.001, a + (b - a) * i / n, 0.762)) for i in range(n + 1)]
                k.pipe(node if node == 'body' else node + c, 'chrome', pts, 0.01, seg=4, bend=1, flat=(0.0095, 0.0065), density=1.2)


def caps(k):
    """The chrome hub caps: they go to the rim of the one wheel that all four share."""
    c = Vector((-base.TRACK[0], base.AXLE, base.R))
    k.lathe('rim_FL', 'chrome', [(0.0, 0.066), (0.030, 0.065), (0.058, 0.058), (0.078, 0.044), (0.086, 0.030), (0.088, 0.018)], c, (-1, 0, 0), 24, density=1.5)
    k.lathe('rim_FL', 'black', [(0.0, 0.0685), (0.013, 0.068), (0.014, 0.060)], c, (-1, 0, 0), 12, density=1.5)


def dash(k):
    # the padded top, the wood strip, the black lower half
    for x0, x1 in ((-0.702, -0.556), (0.030, 0.702)):
        k.prism('body', 'vinyl_b', [(0.74, 0.962), (0.60, 0.972), (0.470, 0.958), (0.448, 0.938), (0.462, 0.912), (0.74, 0.905)], 'x', x0, x1, 0.010, 2, density=1.3)
    k.prism('body', 'vinyl_b', [(0.74, 0.962), (0.60, 0.972), (0.556, 0.965), (0.556, 0.80), (0.74, 0.80)], 'x', -0.565, 0.040, density=1.1)
    k.prism('body', 'plastic', [(0.74, 0.91), (0.475, 0.91), (0.470, 0.775), (0.530, 0.735), (0.74, 0.735)], 'x', 0.022, 0.702, density=1.2)
    k.prism('body', 'plastic', [(0.74, 0.91), (0.475, 0.91), (0.470, 0.775), (0.530, 0.735), (0.74, 0.735)], 'x', -0.702, -0.552, density=1.2)
    k.prism('body', 'plastic', [(0.74, 0.815), (0.466, 0.815), (0.470, 0.775), (0.530, 0.735), (0.74, 0.735)], 'x', -0.560, 0.030, density=1.2)
    for x0, x1 in ((-0.700, -0.566), (0.042, 0.700)):
        k.box('body', 'wood', (x0, 0.462, 0.852), (x1, 0.480, 0.902), density=1.5)
        for z in (0.849, 0.905):
            k.box('body', 'chrome', (x0, 0.459, z - 0.002), (x1, 0.478, z + 0.002), density=1.5)
    hood(k, -0.545, 0.018, 0.822, 1.004, 0.448, 0.57)
    k.box('body', 'wood', (-0.538, 0.492, 0.825), (0.011, 0.560, 0.997), density=1.4)
    n = (0, -1, 0.14)
    D = lambda x, z: frame((x, 0.486 + (z - 0.912) * 0.14, z), n)
    dial(k, D(-0.452, 0.914), 0.056, 0, '×1000', 0, 8000, 1000, 2, (-2.2, 2.0), (6000, 8000), 'об/мин', 'needle_tach', divide=1000)
    dial(k, D(-0.318, 0.914), 0.056, 1, 'км/ч', 0, 180, 20, 2, (-2.2, 2.2), None, '', 'needle_speed')
    for i, (x, title, lo, hi, st, still) in enumerate(((-0.216, 'масло', 0, 8, 4, 0.45), (-0.136, '°C', 50, 130, 40, 0.4), (-0.056, 'бензин', 0, 1, 0.5, 0.3))):
        dial(k, D(x, 0.906), 0.034, 2 + i, title, lo, hi, st, 2, (-1.2, 1.2), None, '', None, still)
    for i, x in enumerate((-0.700, 0.602)):
        vent(k, x + 0.014, x + 0.106, 0.795, 0.842, 0.460)
    # the middle: two round vents, the heater, the radio
    for x in (0.095, 0.185):
        k.lathe('body', 'chrome', [(0.036, -0.004), (0.036, 0.006), (0.031, 0.008), (0.029, -0.004)], (x, 0.459, 0.877), (0, -1, 0), 18, closed=True, density=1.6)
        k.cyl('body', 'seal', (x, 0.470, 0.877), (x, 0.4565, 0.877), 0.030, seg=16)
        for j in range(3):
            k.box('body', 'plastic', (x - 0.026, 0.452, 0.862 + j * 0.013), (x + 0.026, 0.460, 0.867 + j * 0.013))
    k.box('body', 'seal', (0.045, 0.456, 0.782), (0.235, 0.474, 0.840), 0.003, 1)
    for z in (0.797, 0.811, 0.825):
        k.box('body', 'chrome', (0.065, 0.452, z - 0.0015), (0.205, 0.460, z + 0.0015))
    for x, z in ((0.095, 0.797), (0.150, 0.811), (0.180, 0.825)):
        k.box('body', 'bakelite', (x - 0.007, 0.440, z - 0.006), (x + 0.007, 0.455, z + 0.006), 0.002, 1)
    k.box('body', 'plastic', (0.270, 0.450, 0.765), (0.575, 0.474, 0.842), 0.008, 2)
    k.cyl('body', 'chrome', (0.42, 0.454, 0.825), (0.42, 0.441, 0.825), 0.011, seg=10)
    k.prism('body', 'plastic', [(0.56, 0.75), (0.47, 0.745), (0.420, 0.60), (0.290, 0.435), (0.290, 0.38), (0.60, 0.38)], 'x', -0.120, 0.120, 0.010, 2)
    R = frame((0, 0.436, 0.668), (0, -0.95, 0.33))
    k.box('body', 'chrome', (-0.095, -0.028, -0.02), (0.095, 0.028, 0.005), 0.003, 1, M=R, density=1.6)
    k.box('body', 'seal', (-0.060, -0.004, 0.0), (0.060, 0.021, 0.0085), 0.002, 1, M=R, density=1.6)
    for x in (-0.078, 0.078):
        k.cyl('body', 'bakelite', R @ Vector((x, 0, 0.003)), R @ Vector((x, 0, 0.024)), 0.013, 0.011, seg=12, density=1.6)
    for i in range(5):
        k.box('body', 'bulb', (-0.056 + i * 0.023, -0.021, 0.002), (-0.038 + i * 0.023, -0.009, 0.013), 0.002, 1, M=R, density=1.6)
    # the wheel: two thin spokes, the pad, a chrome ring on it
    M = base.steering_wheel(k, (-base.SEAT_X, 0.345, 0.898), (0, -0.884, 0.468), 0.200, [math.radians(a) for a in (-8, 188)], (0.058, 0.040), thick=0.0105)
    k.lathe('steering', 'chrome', [(0.030, 0.0), (0.029, 0.006), (0.023, 0.007), (0.021, 0.0)], M.translation, M.to_3x3() @ Vector((0, 0, 1)), 18, closed=True, density=1.6)
    k.box('steering', 'red', (-0.012, -0.012, -0.002), (0.012, 0.012, 0.005), 0.002, 1, M=M, density=1.6)


def build(Kit):
    k = Kit('vaz2106', coat='7a1f1c', mud=0.38, seed=7)
    base.saloon(k, dict(FORM, nose=NOSE), front, rear, dash)
    trims(k, k.skin)
    caps(k)
    return k
