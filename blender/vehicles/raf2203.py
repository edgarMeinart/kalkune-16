"""RAF-2203 Latvija, the minibus of Jelgava (1976-1987): veh_raf2203.glb. Run by blender/build_fleet.py.

Sizes and lines after the drawing of Modelist-Konstruktor (modelist-konstruktor.com/avtosalon/raf_latviya, pictures 3, 4, 7 and 9):
4980 over the horns of the front bumper, 2035 over the bumpers, 1970 high, base 2630, tracks 1474/1420. The body alone is 1940 wide
(ru.wikipedia.org/wiki/РАФ-2203); 2210 (uncle-vova.com) is the width over the mirrors. The headlamps are rounded rectangles, as in that
drawing and in all photos of the serial bus. The tachometer stands in one of the small dials: the game wants one, the bus has none.
The seats of the game: 0 driver, 1 beside him, 2..4 the row behind the side door; the other benches have no seats.
"""
import math
import numpy as np
from mathutils import Vector, Matrix
from fleet_kit import MATERIALS, frame, round_poly
from panels import Shell, rpoly, offset, table, mirror_poly
from gaz24 import arch, bumper, wheels, seat, wheel_of

AXLE_F, AXLE_R = 1.315, -1.315
TYRE = 0.342                                    # 185/82 R15: outer diameter 684 mm
TRACK_F, TRACK_R = 1.474, 1.420
MATERIALS['vinyl_red'] = {**MATERIALS['vinyl'], 'color': (0.185, 0.117, 0.104)}        # the seats and the walls of the cabin
BELT, CREASE = 1.158, 0.906

ZS = (0.30, 0.47, 0.70, CREASE, BELT, 1.25, 1.50, 1.82, 2.00)
HALF = np.array((0.915, 0.945, 0.962, 0.970, 0.955, 0.938, 0.905, 0.858, 0.822))


def side():
    rows = [(2.36, 0.955), (2.10, 0.982), (1.70, 0.996), (1.00, 1.0), (0.0, 1.0), (-1.20, 1.0), (-1.90, 0.994), (-2.40, 0.975)]
    return table([y for y, _ in rows], ZS, [HALF * f for _, f in rows])


def build(Kit):
    k = Kit('raf2203', coat='8f2f22', mud=0.42, seed=8)
    arch_f, arch_r = arch(AXLE_F, 0.395, 0.390, 0.335, TYRE), arch(AXLE_R, 0.395, 0.385, 0.335, TYRE)
    sh = Shell(
        top_edge=[(2.050, 1.170, 0.05), (1.955, 1.245, 0.045), (1.49, 1.820, 0.055), (1.37, 1.893, 0.075), (1.15, 1.925, 0.10), (0.0, 1.935, 0.11),
                  (-1.50, 1.920, 0.11), (-1.90, 1.895, 0.10), (-2.13, 1.840, 0.085)],
        front_edge=[(2.050, 1.170, 0.05), (2.165, 1.060, 0.08), (2.245, 0.905, 0.10), (2.255, 0.700, 0.10), (2.235, 0.500, 0.09), (2.170, 0.405, 0.05)],
        rear_edge=[(-2.130, 1.840, 0.085), (-2.235, 1.450, 0.08), (-2.304, BELT, 0.08), (-2.365, 0.900, 0.08), (-2.370, 0.600, 0.08), (-2.330, 0.450, 0.06), (-2.300, 0.420, 0.04)],
        bottom=[(-2.00, 0.390), (-1.72, 0.360)] + arch_r + [(-0.900, 0.311), (0.900, 0.311)] + arch_f + [(1.73, 0.365), (2.05, 0.390)],
        side=side(),
        top_mid=[(2.20, 1.190), (2.165, 1.200), (2.075, 1.245), (1.54, 1.870), (1.42, 1.926), (1.30, 1.954), (1.00, 1.968), (0.0, 1.970), (-1.50, 1.957), (-1.82, 1.940), (-2.04, 1.892), (-2.16, 1.830)],
        front_mid=[(0.37, 2.285), (0.50, 2.335), (0.72, 2.366), (0.95, 2.362), (1.09, 2.290), (1.20, 2.165)],
        rear_mid=[(0.40, -2.395), (0.60, -2.430), (0.89, -2.440), (1.20, -2.375), (1.47, -2.290), (1.80, -2.160), (1.90, -2.08)], step=0.17, crown=(3.0, 3.0, 3.5))
    S, T, F, R = sh.side, sh.top, sh.front, sh.rear
    add = lambda node, mat, bm, **kw: k.add(node, mat, bm, recalc=False, **kw)

    # ------------------------------------------------------------------------- the outlines
    front_door = [(1.985, 0.487), (1.985, 1.150), (1.895, 1.250), (1.452, 1.795), (0.845, 1.800), (0.955, BELT), (0.955, 0.805),
                  (1.300, 0.812), (1.500, 0.785), (1.650, 0.700), (1.750, 0.570), (1.770, 0.487)]
    side_door = [(-0.165, 0.335), (-0.165, BELT), (-0.240, 1.800), (0.710, 1.800), (0.842, BELT), (0.825, 0.335)]
    w_front = rpoly([(1.800, 1.225), (1.770, 1.300), (1.425, 1.738), (0.905, 1.745), (0.995, 1.225)], [0.03, 0.05, 0.05, 0.05, 0.04])
    w_mid = rpoly([(0.760, 1.225), (0.655, 1.745), (-0.190, 1.745), (-0.118, 1.225)], 0.05)
    w_long = rpoly([(-0.235, 1.225), (-0.300, 1.740), (-1.900, 1.728), (-2.015, 1.225)], 0.055)
    screen = [(0.815, 1.930), (0.690, 1.548), (0.35, 1.570), (0, 1.576), (-0.35, 1.570), (-0.690, 1.548), (-0.815, 1.930), (-0.45, 2.022), (0, 2.050), (0.45, 2.022)]
    screen = rpoly(screen, [0.06, 0.06, 0, 0, 0, 0.06, 0.06, 0, 0, 0])
    back = rpoly([(0.635, 1.215), (0.585, 1.735), (-0.585, 1.735), (-0.635, 1.215)], 0.06)
    hatch = rpoly([(0.735, 0.470), (0.745, 1.100), (0.685, 1.800), (-0.685, 1.800), (-0.745, 1.100), (-0.735, 0.470)], [0.03, 0, 0.05, 0.05, 0, 0.03])
    mask = rpoly([(-0.865, 0.722), (0.865, 0.722), (0.850, 0.952), (-0.850, 0.952)], 0.05)

    # ------------------------------------------------------------------------- the skin: a white belt between two lines
    belt = lambda m: (m[:, 2] > CREASE) & (m[:, 2] < BELT)
    rest = lambda m: ~belt(m)

    def coat(node, ch, sk, name, m=False):
        add(node, 'paint', ch.sheet(sk, name, m, rest))
        add(node, 'white', ch.sheet(sk, name, m, belt))
    lines = [[S.edge(2.24, CREASE), (2.0, CREASE), (-2.1, CREASE), S.edge(-2.36, CREASE)], [S.edge(2.05, 1.17), (1.985, BELT), (-2.1, BELT), S.edge(-2.30, BELT)]]
    across = lambda ch, z: [ch.edge(0.93, z), (0.84, z), (-0.84, z), ch.edge(-0.93, z)]
    for m, s in ((False, 'R'), (True, 'L')):
        doors = {'F': front_door} if m else {'F': front_door, 'R': side_door}
        win = {'F': w_front, 'R': w_mid}
        cuts = {'gap' + p: offset(d, 0.003) for p, d in doors.items()}
        for p, d in doors.items():
            cuts['door' + p] = offset(d, -0.003)
        cuts.update(glassF=w_front, glassR=w_mid, glassB=w_long)
        sk = S.cut(cuts, lines=lines)
        coat('body', S, sk, 'body', m)
        add('body', 'paint_in', S.solid(sk, 'body', 0.056, lambda q: (q[:, 2] > BELT) & (q[:, 1] < 1.9), m)[1], density=0.6)
        add('body', 'vinyl_red', S.solid(sk, 'body', 0.056, lambda q: (q[:, 2] <= BELT) & (q[:, 1] < 2.1), m)[1], density=0.6)
        for p, d in doors.items():
            n = f'door_{p}{s}'
            coat(n, S, sk, 'door' + p, m)
            add(n, 'paint_in', S.solid(sk, 'door' + p, 0.032, lambda q: q[:, 2] > BELT, m)[1], density=0.6)
            add(n, 'vinyl_red', S.solid(sk, 'door' + p, 0.045, lambda q: q[:, 2] <= BELT, m)[1], density=0.7)
            add('body', 'paint_in', S.band(offset(d, 0.003), [(0, -0.056), (-0.024, -0.056)], mirror=m), density=0.5)
            h = S.at(1.985 if p == 'F' else 0.842, 0.487)
            k.hinges[n] = Vector((-h.x if m else h.x, h.y, h.z))
        for p, w in (('F', w_front), ('R', w_mid), ('B', w_long)):
            n = f'door_{p}{s}' if p in doors else 'body'
            add(n, 'seal', S.band(w, [(0.022, -0.001), (0.015, 0.006), (-0.005, -0.012)], mirror=m, step=0.35))
        bars = [('door_F' + s, 1.395, 1.330), ('body', -1.110, -1.150)]
        for n, y0, y1 in bars:                              # the frames of the sliding panes
            add(n, 'alu', S.band([(y1 + 0.02, 1.230), (y0 - 0.02, 1.738)][::1], [(0.009, 0.002), (-0.009, 0.002)][::-1], closed=False, mirror=m))
        x = -1 if m else 1
        # handles, the rain gutter, the lips and the insides of the arches
        for n, y in (('door_F' + s, 1.075), ('door_R' + s, -0.02)):
            if n[5] in doors:
                q = S.at(y, 1.105)
                k.box(n, 'chrome', (x * (q.x - 0.01), y - 0.085, 1.094), (x * (q.x + 0.026), y + 0.085, 1.116), 0.008, 1)
        add('body', 'paint', S.band([(1.40, 1.835), (0.5, 1.842), (-0.8, 1.842), (-2.04, 1.800)], [(0.006, -0.001), (0.004, 0.014), (-0.004, 0.014), (-0.006, -0.001)], closed=False, mirror=m), density=0.6)
        for line in (arch_f[::-1], arch_r[::-1]):
            add('body', 'paint', S.band(line, [(0.024, -0.001), (0.014, 0.010), (0.0, 0.011), (-0.004, -0.02)], closed=False, mirror=m))
            add('body', 'black', S.band(line, [(-0.004, -0.02), (0.012, -0.28), (-0.20, -0.44), (-0.30, -0.44)], closed=False, mirror=m), density=0.35)
        # panes: 2, 3 the front doors, 5 the side door; 4 the fixed ones of the left side; the long one of the right goes with the rear window
        for no, w in ((2, w_front), (4, w_mid), (4, w_long)) if m else ((3, w_front), (5, w_mid), (1, w_long)):
            pane(k, no, S.pane(offset(w, 0.004), 0.010, m, step=0.3))
        # the mirrors: 2210 mm over both
        b = S.at(1.700, 1.195)
        b.x *= x
        h = Vector((x * 1.030, 1.745, 1.385))
        k.pipe('door_F' + s, 'black', [b, b + Vector((x * 0.050, 0.010, 0.02)), h - Vector((0, 0, 0.06))], 0.008, seg=6, bend=3)
        k.box('door_F' + s, 'black', h + Vector((-0.065, -0.002, -0.095)), h + Vector((0.065, 0.028, 0.095)), 0.022, 2)
        k.box('door_F' + s, 'mirror', h + Vector((-0.056, -0.005, -0.086)), h + Vector((0.056, 0.004, 0.086)), 0.004, 1)

    tk = T.cut({'glass0': screen}, step=0.21)
    roof = lambda q: q[:, 2] > 1.17
    outer, inner = T.solid(tk, 'body', 0.040, roof)
    add('body', 'paint', outer)
    add('body', 'lining', inner, density=0.5)
    add('body', 'seal', T.band(screen, [(0.030, -0.001), (0.024, 0.008), (0.002, 0.008), (-0.008, -0.014)], step=0.16))
    pane(k, 0, T.pane(offset(screen, 0.004), 0.010))
    for x in (-0.50, -0.25, 0.0, 0.25, 0.50):               # the ribs of the roof
        add('body', 'paint', T.band([(x, -1.75), (x, -1.67), (x, -0.4), (x, 0.92), (x, 1.00)], [(0.030, -0.001), (0.015, 0.008), (-0.015, 0.008), (-0.030, -0.001)], closed=False, step=0.5, flat_ends=True), density=0.6)

    fk = F.cut({'mask': mask}, lines=[across(F, CREASE)])
    up = lambda q: q[:, 2] > CREASE
    add('body', 'paint', F.sheet(fk, 'body', where=lambda q: ~up(q)))
    add('body', 'white', F.sheet(fk, 'body', where=up))
    k.add('body', 'black', F.solid(fk, 'body', 0.05)[1], recalc=False, density=0.3)
    rk = R.cut({'gap': offset(hatch, 0.003), 'hatch': offset(hatch, -0.003), 'glass1': back}, lines=[across(R, z) for z in (CREASE, BELT)], step=0.21)
    for n in ('body', 'hatch'):
        coat('body', R, rk, n)
        add('body', 'paint_in', R.solid(rk, n, 0.040)[1], density=0.5)
    add('body', 'black', R.band(hatch, [(0.003, 0), (0, -0.018), (-0.003, 0)]), density=0.4)
    add('body', 'seal', R.band(back, [(0.026, -0.001), (0.020, 0.007), (0.001, 0.007), (-0.008, -0.012)], step=0.3))
    pane(k, 1, R.pane(offset(back, 0.004), 0.010))
    k.shells = [add(None, None, sh.ray({'side': [w_front, w_mid, w_long], 'left': [w_front, w_mid, w_long], 'top': [screen], 'rear': [back]}))]

    # ------------------------------------------------------------------------- the face
    add('body', 'plastic', F.band(mask, [(0.010, -0.001), (0.007, 0.010), (0.0, 0.010), (-0.006, -0.040)]))
    add('body', 'plastic', F.pane(offset(mask, 0.002), 0.038))
    for i in range(8):
        z = 0.745 + i * 0.0265
        add('body', 'plastic', F.band([(0.570, z), (0.19, z), (-0.19, z), (-0.570, z)], [(-0.0055, -0.037), (-0.004, -0.004), (0.004, -0.004), (0.0055, -0.037)][::-1], closed=False, step=0.4), density=0.7)
    for x in (-0.38, -0.19, 0.0, 0.19, 0.38):
        add('body', 'plastic', F.band([(x, 0.945), (x, 0.730)], [(0.005, -0.037), (0.004, -0.008), (-0.004, -0.008), (-0.005, -0.037)], closed=False), density=0.7)
    for s in (-1, 1):
        lamp = rpoly([(s * 0.725 + u, 0.838 + v) for u, v in ((-0.118, -0.088), (0.108, -0.088), (0.102, 0.088), (-0.112, 0.088))], [0.06, 0.045, 0.045, 0.06] if s < 0 else [0.045, 0.06, 0.06, 0.045], 3)
        add('body', 'plastic', F.band(lamp, [(0.014, -0.038), (0.012, 0.004), (0.002, 0.004), (-0.002, -0.006)]))
        add('lamp_front', 'lamp_front', F.band(lamp, [(0.001, -0.006), (-0.008, 0.004), (-0.026, 0.009)]))
        add('lamp_front', 'lamp_front', F.pane(offset(lamp, -0.026), -0.009))
        for x0, x1, mat in ((0.680, 0.790, 'lamp_front'), (0.800, 0.895, 'amber')):
            y = F.at(s * (x0 + x1) / 2, 0.520).y
            y1 = F.at(s * x1, 0.520).y
            k.box('body', 'plastic', (s * x0 - s * 0.006, y1 - 0.06, 0.488), (s * x1 + s * 0.006, y + 0.006, 0.556), 0.006, 1)
            k.box('lamp_front' if mat != 'amber' else 'body', mat, (s * x0, y1 - 0.03, 0.494), (s * x1, y + 0.016, 0.550), 0.010, 1)
    front = [(1.0175, 2.07), (1.017, 2.18), (0.990, 2.285), (0.900, 2.375), (0.62, 2.428), (0.30, 2.448), (0, 2.452)]
    bumper(k, front, 0.645, 'white')
    for s in (-1, 1):
        k.box('body', 'rubber', (s * 0.475, 2.37, 0.560), (s * 0.525, 2.515, 0.725), 0.020)
    k.box('body', 'plate', (-0.26, 2.335, 0.470), (0.26, 2.352, 0.580), 0.004, 1)
    for i in range(3):
        z = 0.468 + 0.020 * i
        for s in (-1, 1):
            add('body', 'black', F.band([(s * 0.62, z), (s * 0.34, z)][::s], [(0.006, 0.001), (0.004, 0.004), (-0.004, 0.004), (-0.006, 0.001)], closed=False), density=0.5)
    for s in (-0.50, 0.08):
        a = T.at(s + 0.05, 2.075, 0.015)
        k.cyl('body', 'black', T.at(s + 0.05, 2.085, -0.01), T.at(s + 0.05, 2.085, 0.022), 0.015, seg=8)
        k.pipe('body', 'steel', [a, T.at(s + 0.25, 1.990, 0.026)], 0.005, seg=5, bend=1)
        k.pipe('body', 'rubber', [T.at(s + 0.02, 2.000, 0.015), T.at(s + 0.25, 1.990, 0.015), T.at(s + 0.46, 1.970, 0.015)], 0.005, seg=5, bend=1)

    # ------------------------------------------------------------------------- the tail
    rear = [(1.0175, -2.08), (1.017, -2.22), (0.990, -2.330), (0.900, -2.405), (0.62, -2.445), (0.30, -2.461), (0, -2.465)]
    bumper(k, rear, 0.525, 'white')
    for s in (-1, 1):
        for i, (mat, node) in enumerate((('lamp_rear', 'lamp_rear'), ('bulb', 'body'), ('lamp_rear', 'lamp_rear'), ('amber', 'body'))):
            z = 0.620 + i * 0.076
            p = [(s * 0.835 + u, z + v) for u, v in ((-0.055, 0), (0.055, 0), (0.055, 0.068), (-0.055, 0.068))]
            add(node, mat, R.band(p, [(0, -0.002), (-0.004, 0.018)]))
            add(node, mat, R.pane(offset(p, -0.004), -0.018))
        p = [(s * 0.835 + u, v) for u, v in ((-0.062, 0.612), (0.062, 0.612), (0.062, 0.924), (-0.062, 0.924))]
        add('body', 'plastic', R.band(p, [(0.006, -0.002), (0.004, 0.010), (-0.008, 0.010)]))
    y = R.at(0, 0.72).y
    k.box('body', 'plate', (-0.26, y - 0.008, 0.665), (0.26, y + 0.012, 0.775), 0.004, 1)
    k.box('body', 'chrome', (-0.10, R.at(0, 0.86).y - 0.030, 0.845), (0.10, R.at(0, 0.86).y + 0.01, 0.868), 0.008, 1)
    add('body', 'paint', S.band(rpoly([(-2.06, 0.63), (-2.06, 0.79), (-2.22, 0.79), (-2.22, 0.63)], 0.02), [(0.004, 0.0), (0.0, -0.006), (-0.004, 0.004), (-0.010, 0.004)], mirror=True), density=0.7)
    k.cyl('body', 'rusty', (-0.45, -2.10, 0.300), (-0.45, -2.40, 0.300), 0.024, seg=10)

    # ------------------------------------------------------------------------- below
    k.box('body', 'black', (-0.50, -2.28, 0.345), (0.50, 2.20, 0.450), 0.01, 1, density=0.3)
    for s in (-1, 1):
        k.box('body', 'black', (s * 0.50, -0.90, 0.320), (s * 0.900, 0.90, 0.450), 0.01, 1, density=0.3)
        k.box('body', 'black', (s * 0.50, 1.73, 0.395), (s * 0.850, 2.12, 0.450), 0.01, 1, density=0.3)
        k.box('body', 'black', (s * 0.50, -2.25, 0.395), (s * 0.890, -1.73, 0.450), 0.01, 1, density=0.3)
        k.pipe('body', 'iron', [(s * 0.52, -2.05, 0.33), (s * 0.52, -1.70, 0.27), (s * 0.52, AXLE_R, 0.25), (s * 0.52, -0.90, 0.27), (s * 0.52, -0.68, 0.31)], 0, seg=4, bend=1, flat=(0.018, 0.045), density=0.3)
        k.box('body', 'rubber', (s * 0.63, -1.79, 0.15), (s * 0.84, -1.78, 0.37), 0.003, 1, density=0.5)
    k.box('body', 'iron', (-0.66, AXLE_F - 0.08, 0.250), (0.66, AXLE_F + 0.08, 0.340), 0.02, 1, density=0.4)
    k.cyl('body', 'iron', (-0.66, AXLE_R, TYRE), (0.66, AXLE_R, TYRE), 0.045, seg=10, density=0.4)
    k.lathe('body', 'iron', [(0, -0.15), (0.09, -0.12), (0.135, 0), (0.09, 0.12), (0, 0.15)], (0, AXLE_R, TYRE - 0.02), (0, 1, 0), 12, density=0.4)
    k.box('body', 'iron', (-0.22, 0.85, 0.215), (0.22, 1.10, 0.35), 0.03, 1, density=0.4)                     # the sump and the gearbox
    k.pipe('body', 'rusty', [(-0.30, 0.8, 0.30), (-0.32, -0.8, 0.30), (-0.45, -1.15, 0.33), (-0.45, -2.1, 0.30)], 0.025, seg=8, bend=3, density=0.4)

    cabin_parts(k)
    wheels(k, {'FL': (-TRACK_F / 2, AXLE_F), 'FR': (TRACK_F / 2, AXLE_F), 'RL': (-TRACK_R / 2, AXLE_R), 'RR': (TRACK_R / 2, AXLE_R)}, TYRE, 0.188, 0.191)
    k.empties.update(light_front=(0, 9.3, 1.0), engine=(0, 1.35, 0.80), fuel=(0.35, -0.55, 0.40), exhaust=(-0.45, -2.42, 0.30), exit_L=(-1.50, 1.30, 0.05), exit_R=(1.50, 0.35, 0.05))
    return k


def pane(k, no, bm):
    o = k.add(None, None, bm, recalc=False)
    o.data.materials.append(k.glass)
    o.name = f'glass_{no}'
    k.panes.setdefault(no, []).append(o)


def cabin_parts(k):
    X = -0.530
    k.box('body', 'mat', (-0.500, -2.27, 0.452), (0.500, 2.18, 0.468), density=0.5)
    for s in (-1, 1):
        for y0, y1, z in ((-0.90, 0.90, 0.468), (1.73, 2.13, 0.468), (-2.24, -1.73, 0.468)):
            k.box('body', 'mat', (s * 0.500, y0, 0.452), (s * 0.895, y1, z), density=0.5)
        k.box('body', 'vinyl_b', (s * 0.440, 0.905, 0.460), (s * 0.860, 1.725, 0.770), 0.03, 1, density=0.5)     # the boxes over the wheels
        k.box('body', 'mat', (s * 0.430, -1.720, 0.460), (s * 0.870, -0.905, 0.765), 0.03, 1, density=0.5)
    k.prism('body', 'lining', round_poly([(-0.270, 0.465), (0.270, 0.465), (0.235, 0.985), (-0.235, 0.985)], [0, 0, 0.09, 0.09]), 'y', 0.66, 1.78, 0.03, 1, density=0.7)     # the cover of the engine
    k.box('body', 'black', (0.06, 0.650, 0.56), (0.20, 0.664, 0.64), 0.004, 1, density=0.6)
    # the dash: a shelf over the whole width and the hood of the instruments
    k.prism('body', 'plastic', round_poly([(1.700, 1.222), (1.672, 1.200), (1.672, 1.135), (1.700, 1.110), (1.900, 1.100), (1.985, 1.130), (1.985, 1.215)], 0.014, 2), 'x', -0.845, 0.845, density=0.8)
    k.prism('body', 'vinyl_b', [(1.900, 0.47), (2.060, 0.47), (2.060, 1.10), (1.960, 1.13)], 'x', -0.850, 0.850, density=0.4)      # the wall before the feet
    N = Vector((0, -1, 0.42)).normalized()
    M = frame((X, 1.630, 1.245), N)
    pod = round_poly([(-0.205, -0.095), (0.205, -0.095), (0.225, -0.02), (0.165, 0.092), (-0.165, 0.092), (-0.225, -0.02)], 0.03, 3)
    k.prism('body', 'plastic', pod, 'z', -0.16, 0.0, 0.006, 1, M=M)
    k.prism('body', 'bakelite', [(u * 0.94, v * 0.92) for u, v in pod], 'z', -0.002, 0.003, M=M)
    k.box('body', 'alu', (-0.196, -0.078, 0.002), (0.196, -0.046, 0.0045), M=M)
    at = lambda u, v: M @ Matrix.Translation((u, v, 0.004))
    k.dial(at(0, 0.020), 0.060, 0, '', 0, 160, 20, sweep=(-2.1, 2.1), unit='km/h', needle='needle_speed')
    k.dial(at(-0.103, 0.006), 0.034, 1, '', 0, 6000, 1000, minor=1, sweep=(-2.1, 2.1), red=(5000, 6000), unit='x1000', needle='needle_tach', divide=1000)
    for i, (u, v, t, lo, hi, st, now) in enumerate(((-0.168, 0.0, 't', 40, 120, 40, 0.45), (0.103, 0.006, 'P', 0, 6, 2, 0.45), (0.168, 0.0, '0 - 1', 0, 1, 1, 0.3))):
        k.dial(at(u, v), 0.027, 2 + i, t, lo, hi, st, sweep=(-1.2, 1.2), still=now, bezel=None)
    for i, u in enumerate((-0.165, -0.125, -0.06, -0.025, 0.045, 0.08, 0.13, 0.165)):
        k.box('body', 'bakelite', (u - 0.010, -0.073, 0.003), (u + 0.010, -0.051, 0.013), 0.003, 1, M=M)
    for x in (-0.10, 0.62):
        k.box('body', 'black', (x, 1.666, 1.145), (x + 0.16, 1.675, 1.190), 0.003, 1, density=0.6)
    axis = Vector((0, -0.64, 0.77)).normalized()
    hub = Vector((X, 1.400, 1.180))
    wheel_of(k, hub, axis, 0.205, (math.radians(172), math.radians(8)))
    k.cyl('body', 'plastic', hub - axis * 0.055, hub - axis * 0.70, 0.026, seg=10)
    k.pipe('body', 'bakelite', [hub - axis * 0.07, hub - axis * 0.07 + Vector((-0.10, 0, 0.01)), hub - axis * 0.055 + Vector((-0.17, 0, 0.02))], 0.006, seg=6, bend=2)
    k.pipe('body', 'steel', [(-0.25, 1.30, 0.74), (-0.24, 1.24, 0.93), (-0.235, 1.16, 1.04)], 0.009, seg=7, bend=3)
    k.lathe('body', 'bakelite', [(0, 0.022), (0.016, 0.014), (0.018, 0), (0.010, -0.018), (0, -0.018)], (-0.235, 1.155, 1.048), (0, -0.4, 1), 10)
    for x, w in ((X - 0.12, 0.03), (X, 0.03), (X + 0.13, 0.022)):
        k.box('body', 'rubber', (x - w, 1.800, 0.585), (x + w, 1.818, 0.650), 0.006, 1)
        k.pipe('body', 'steel', [(x, 1.818, 0.62), (x, 1.92, 0.76)], 0.007, seg=5, bend=1)
    k.box('body', 'bakelite', (-0.13, 1.400, 1.720), (0.13, 1.416, 1.785), 0.008, 1)
    k.box('body', 'mirror', (-0.124, 1.396, 1.727), (0.124, 1.402, 1.778), density=0.6)
    k.pipe('body', 'chrome', [(0, 1.413, 1.765), (0, 1.43, 1.875)], 0.006, seg=6, bend=1)
    for x in (X, -X):
        k.box('body', 'lining', (x - 0.24, 1.33, 1.800), (x + 0.24, 1.46, 1.812), 0.005, 1, M=Matrix.Translation((0, 1.4, 1.8)) @ Matrix.Rotation(-0.55, 4, 'X') @ Matrix.Translation((0, -1.4, -1.8)))
    # the seats: red leatherette strips, as in the photo
    for x in (X, -X):
        seat(k, 'vinyl_red', x, 0.50, 1.330, 0.975, depth=0.48, height=0.56, lean=0.20, ribs=4, foot=0.20)
    rows = [(x, 0.47, -0.170, 0.47, 0.18, 3) for x in (-0.600, -0.100, 0.400)] + [(-0.355, 0.95, -0.960, 0.47, 0.18, 4), (0.560, 0.47, -0.960, 0.47, 0.18, 3), (0.0, 1.60, -1.620, 0.44, 0.08, 6)]
    for x, w, y, deep, lean, ribs in rows:
        seat(k, 'vinyl_red', x, w, y, 0.890, depth=deep, height=0.56, lean=lean, ribs=ribs, foot=0.12)
        for s in (-1, 1):
            for dy in (-0.07, -0.42):
                k.pipe('body', 'black', [(x + s * (w / 2 - 0.05), y + dy, 0.46), (x + s * (w / 2 - 0.05), y + dy, 0.80)], 0.012, seg=5, bend=1, density=0.4)
    k.pipe('body', 'chrome', [(0.88, 0.60, 1.10), (0.80, 0.60, 1.12), (0.78, 0.60, 1.20), (0.77, 0.60, 1.55), (0.84, 0.60, 1.60)], 0.012, seg=6, bend=1)       # the rail at the side door
    for s in (-1, 1):
        n = 'door_F' + ('L' if s < 0 else 'R')
        k.box(n, 'bakelite', (s * 0.865, 1.05, 1.055), (s * 0.915, 1.35, 1.085), 0.012, 1)
        k.pipe(n, 'chrome', [(s * 0.90, 1.50, 0.98), (s * 0.87, 1.50, 0.98), (s * 0.865, 1.50, 0.89)], 0.006, seg=6, bend=2)
    k.box('door_RR', 'bakelite', (0.865, 0.0, 1.035), (0.915, 0.22, 1.065), 0.012, 1)
    for n, (x, y, z, e) in enumerate(((X, 1.000, 0.990, 0.60), (-X, 1.000, 0.990, 0.60), (-0.600, -0.500, 0.905, 0.60), (-0.100, -0.500, 0.905, 0.60), (0.400, -0.500, 0.905, 0.60))):
        k.empties[f'seat_{n}'] = (x, y, z)
        k.empties[f'eye_{n}'] = (x, y - 0.06, z + e)
        if n in (1, 2, 4):
            k.empties[f'lean_{n}'] = (math.copysign(1.15, x), y + 0.02, z + e + 0.02)
