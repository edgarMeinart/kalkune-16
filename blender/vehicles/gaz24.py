"""GAZ-24 Volga, the saloon of the second series (1977-1985): veh_gaz24.glb. Run by blender/build_fleet.py.

Sizes: 4735 x 1800 x 1490 mm, base 2800, tracks 1476/1420 (long-vehicle.narod.ru/gaz24/book24/24_tech.htm); the lines of the body
after the 3-view drawing of dar-web.ru/tech_g24_adaptiv.php (g24sh.jpg); front, tail and cabin after the photos of that page.
From memory: the layout of the round instruments. The tachometer is not of the real car: the game wants one.
"""
import math
import numpy as np
from mathutils import Vector, Matrix
from fleet_kit import MATERIALS, frame, round_poly
from panels import Shell, rpoly, offset, table, resample

AXLE_F, AXLE_R = 1.400, -1.400
TYRE = 0.334                                    # 7.35-14: outer diameter 668 mm
TRACK_F, TRACK_R = 1.476, 1.420
B_POST = -0.229
SILL = 0.988                                    # the door cards end here
MATERIALS['vinyl_ochre'] = {**MATERIALS['vinyl'], 'color': (0.165, 0.120, 0.092)}      # the seats and the door cards

ZS = (0.25, 0.45, 0.62, 0.795, 0.83, 0.93, 1.00, 1.05, 1.25, 1.47)
MID = np.array((0.800, 0.850, 0.868, 0.878, 0.868, 0.846, 0.818, 0.785, 0.735, 0.665))


def side():
    rows = [(2.12, 0.945), (1.75, 0.985), (1.40, 1.0), (0.70, 0.998), (0.0, 1.0), (-0.70, 0.998), (-1.40, 0.998), (-2.0, 0.985), (-2.52, 0.945)]
    return table([y for y, _ in rows], ZS, [MID * f - (ZS > np.float64(1.02)) * max(0, -0.4 - y) * 0.035 for y, f in rows])


def arch(y, a, b, z0, z=TYRE, n=14):
    """Half an ellipse over a wheel, from the rear to the front, down to the height z0."""
    s = math.asin((z0 - z) / b)
    return [(y - a * math.cos(t), z + b * math.sin(t)) for t in np.linspace(s, math.pi - s, n)]


def build(Kit):
    k = Kit('gaz24', coat='2b3b34', mud=0.36, seed=5)
    arch_f, arch_r = arch(AXLE_F, 0.425, 0.385, 0.30), arch(AXLE_R, 0.420, 0.315, 0.30)
    bump = lambda x, y: 0.024 * np.clip((1.90 - y) / 0.12, 0, 1) * np.clip((y - 0.93) / 0.10, 0, 1) * np.clip((0.14 + 0.17 * np.clip((1.90 - y) / 0.95, 0, 1) ** 0.7 - np.abs(x)) / 0.035, 0, 1)
    sh = Shell(
        top_edge=[(2.000, 0.912, 0.035), (1.70, 0.945, 0.045), (1.30, 0.966, 0.05), (0.95, 0.985, 0.045), (0.78, 1.005, 0.03), (0.70, 1.035, 0.025),
                  (0.33, 1.405, 0.035), (0.20, 1.443, 0.05), (-0.25, 1.462, 0.06), (-0.70, 1.440, 0.06), (-0.95, 1.390, 0.05), (-1.20, 1.265, 0.04),
                  (-1.47, 1.065, 0.03), (-1.58, 1.005, 0.035), (-1.75, 0.972, 0.045), (-2.10, 0.940, 0.045), (-2.445, 0.880, 0.035)],
        front_edge=[(2.000, 0.912, 0.035), (2.085, 0.800, 0.04), (2.055, 0.620, 0.04), (2.000, 0.450, 0.04), (1.950, 0.385, 0.03)],
        rear_edge=[(-2.445, 0.880, 0.035), (-2.500, 0.780, 0.035), (-2.495, 0.600, 0.035), (-2.440, 0.450, 0.04), (-2.370, 0.365, 0.03)],
        bottom=[(-2.10, 0.345), (-1.84, 0.315)] + arch_r + [(-0.95, 0.275), (0.93, 0.275)] + arch_f + [(1.86, 0.365)],
        side=side(), bulge=bump,
        top_mid=[(2.07, 0.900), (2.02, 0.930), (1.70, 0.975), (1.40, 1.005), (0.95, 1.040), (0.84, 1.052), (0.80, 1.070), (0.42, 1.420), (0.27, 1.470), (-0.25, 1.490),
                 (-0.70, 1.475), (-1.00, 1.430), (-1.17, 1.345), (-1.55, 1.000), (-1.62, 0.978), (-1.90, 0.958), (-2.20, 0.930), (-2.50, 0.875)],
        front_mid=[(0.33, 1.99), (0.45, 2.03), (0.60, 2.075), (0.78, 2.115), (0.93, 2.045)],
        rear_mid=[(0.33, -2.38), (0.45, -2.46), (0.60, -2.515), (0.78, -2.525), (0.90, -2.465)], step=0.115, crown=(2.6, 3.5, 3.5))
    S, T, F, R = sh.side, sh.top, sh.front, sh.rear
    add = lambda node, mat, bm, **kw: k.add(node, mat, bm, recalc=False, **kw)

    # ------------------------------------------------------------------------- the outlines
    doors = {'F': [(0.690, 0.345), (0.690, 0.985), (0.610, 1.030), (0.285, 1.365), (0.200, 1.395), (B_POST, 1.413), (B_POST, 0.345)],
             'R': [(B_POST, 0.345), (B_POST, 1.413), (-0.60, 1.397), (-0.83, 1.345), (-1.00, 1.170), (-1.150, 0.955), (-1.130, 0.640), (-0.985, 0.420), (-0.955, 0.345)]}
    panes = {'F': rpoly([(0.470, 1.015), (0.240, 1.325), (-0.178, 1.350), (-0.178, 1.015)], [0.03, 0.05, 0.03, 0.02]),
             'R': rpoly([(-0.282, 1.015), (-0.282, 1.350), (-0.62, 1.336), (-0.775, 1.288), (-1.000, 1.015)], [0.02, 0.03, 0.15, 0.05, 0.03])}
    bonnet = [(0.690, 1.975), (0.715, 0.985), (0.36, 1.005), (-0.36, 1.005), (-0.715, 0.985), (-0.690, 1.975)]
    boot = [(0.655, -1.655), (0.690, -1.72), (0.675, -2.425), (-0.675, -2.425), (-0.690, -1.72), (-0.655, -1.655)]
    half = lambda p: p + [(-x, y) for x, y in p[::-1] if x > 0]
    front = rpoly(half([(0.700, 0.660), (0.575, 0.372), (0.30, 0.408), (0, 0.418)]) + [(-0.40, 0.752), (0, 0.782), (0.40, 0.752)], [0.05, 0.05, 0, 0, 0, 0.05, 0.05, 0, 0, 0])
    back = rpoly(half([(0.640, -1.455), (0.565, -1.165), (0.30, -1.185), (0, -1.192)]) + [(-0.35, -1.515), (0, -1.528), (0.35, -1.515)], [0.05, 0.05, 0, 0, 0, 0.05, 0.05, 0, 0, 0])
    mask = rpoly([(-0.815, 0.640), (0.815, 0.640), (0.800, 0.868), (-0.800, 0.868)], 0.03)
    grille = rpoly([(-0.585, 0.655), (0.585, 0.655), (0.585, 0.850), (-0.585, 0.850)], 0.012)

    # ------------------------------------------------------------------------- the skin
    cuts = {}
    for p, d in doors.items():
        cuts['gap' + p] = offset(d, 0.0025)
    for p, d in doors.items():
        cuts['door' + p] = offset(d, -0.0025)
        cuts['glass' + p] = panes[p]
    sk = S.cut(cuts, lines=[[(1.97, 0.795), (0.70, 0.795)], [(0.68, 0.795), (-0.22, 0.795)], [(-0.24, 0.795), (-1.12, 0.795)], [(-1.16, 0.795), (-2.44, 0.795)],
                            [(0.66, SILL), (-0.22, SILL)], [(-0.24, SILL), (-1.12, SILL)]])
    cabin = lambda m: (m[:, 1] > -1.45) & (m[:, 1] < 0.80)
    for m, s in ((False, 'R'), (True, 'L')):
        outer, inner = S.solid(sk, 'body', 0.056, cabin, m)
        add('body', 'paint', outer)
        add('body', 'paint_in', inner, density=0.6)
        for p in 'FR':
            n = f'door_{p}{s}'
            outer, upper = S.solid(sk, 'door' + p, 0.030, lambda q: q[:, 2] > SILL, m)
            add(n, 'paint', outer)
            add(n, 'paint_in', upper, density=0.6)
            add(n, 'vinyl_ochre', S.solid(sk, 'door' + p, 0.050, lambda q: q[:, 2] <= SILL, m)[1], density=0.8)
            add('body', 'paint_in', S.band(offset(doors[p], 0.0025), [(0, -0.056), (-0.022, -0.056)], mirror=m), density=0.5)      # the rebate
            add(n, 'chrome', S.band(panes[p], [(0.011, -0.001), (0.007, 0.006), (0.001, 0.006), (-0.004, -0.010)], mirror=m, step=0.3))
            k.hinges[n] = Vector(S.at(0.690 if p == 'F' else B_POST, 0.345)) * 1
            if m:
                k.hinges[n].x *= -1
    tk = T.cut({'hood': offset(bonnet, 0.003), 'bonnet': offset(bonnet, -0.003), 'bootgap': offset(boot, 0.003), 'boot': offset(boot, -0.003), 'glass0': front, 'glass1': back},
               lines=[[(0.0, 0.84), (0.55, 0.84)], [(0.0, 0.84), (-0.55, 0.84)], [(0.15, 1.88), (0.30, 1.45), (0.325, 1.03)], [(-0.15, 1.88), (-0.30, 1.45), (-0.325, 1.03)],
                      [(-0.10, 1.885), (0.10, 1.885)], [(0.11, 1.80), (0.265, 1.42), (0.285, 1.03)], [(-0.11, 1.80), (-0.265, 1.42), (-0.285, 1.03)], [(0.10, 1.785), (-0.10, 1.785)]])
    roof = lambda m: (m[:, 2] > 0.97) & (m[:, 1] < 0.90) & (m[:, 1] > -1.64)
    outer, inner = T.solid(tk, 'body', 0.035, roof)
    add('body', 'paint', outer)
    add('body', 'lining', inner, density=0.5)
    add('body', 'paint', T.sheet(tk, 'bonnet'))
    add('body', 'paint', T.sheet(tk, 'boot'))
    for p in (bonnet, boot):
        add('body', 'black', T.band(p, [(0.003, 0), (0, -0.016), (-0.003, 0)]), density=0.4)
    for p in (front, back):
        add('body', 'chrome', T.band(p, [(0.020, -0.001), (0.016, 0.007), (0.006, 0.007)], step=0.14))
        add('body', 'seal', T.band(p, [(0.006, 0.007), (-0.007, -0.012)], step=0.14))
    fk = F.cut({'mask': mask, 'grille': grille})
    add('body', 'paint', F.sheet(fk, 'body'))
    add('body', 'chrome', F.sheet(fk, 'mask'))
    add('body', 'chrome', F.band(mask, [(0.012, -0.001), (0.009, 0.012), (-0.004, 0.012), (-0.008, -0.001)]))
    add('body', 'paint', R.sheet(R.cut(), 'body'))

    # ------------------------------------------------------------------------- glass
    for no, ch, p, m in ((0, T, front, False), (1, T, back, False), (2, S, panes['F'], True), (3, S, panes['F'], False), (4, S, panes['R'], True), (5, S, panes['R'], False)):
        o = k.add(None, None, ch.pane(offset(p, 0.004), 0.010, m), recalc=False)
        o.data.materials.append(k.glass)
        o.name = f'glass_{no}'
        k.panes.setdefault(no, []).append(o)
    k.shells = [k.add(None, None, sh.ray({'side': list(panes.values()), 'left': list(panes.values()), 'top': [front, back]}), recalc=False)]

    # ------------------------------------------------------------------------- the front
    grid = k.box('body', 'black', (-0.60, 1.985, 0.640), (0.60, 2.000, 0.870), density=0.5)
    add('body', 'black', F.band(grille, [(0, 0), (0, -0.09)]), density=0.4)
    n = 37
    for i in range(n):
        x = -0.565 + 1.13 * i / (n - 1)
        w = 0.013 if i == n // 2 else 0.0075
        add('body', 'chrome', F.band([(x, 0.846), (x, 0.752), (x, 0.659)], [(w, -0.035), (w * 0.8, 0.008), (-w * 0.8, 0.008), (-w, -0.035)], closed=False), density=0.7)
    for s in (-1, 1):
        c = F.at(s * 0.705, 0.754)
        ax = (0, 1, 0.06)
        lens = c + Vector(ax) * 0.006
        k.lathe('body', 'chrome', [(0.112, -0.03), (0.112, 0.010), (0.104, 0.020), (0.092, 0.020), (0.088, 0.004)], c, ax, 26)
        k.lathe('lamp_front', 'lamp_front', [(0.089, 0.0), (0.075, 0.016), (0.045, 0.026), (0, 0.030)], lens, ax, 22)
        for x0, x1, mat, node in ((0.795, 0.868, 'amber', 'body'), (0.665, 0.775, 'lamp_front', 'lamp_front')):
            y = F.at((x0 + x1) / 2, 0.585).y
            k.box('body', 'chrome', (s * x0 - 0.006 * s, y - 0.10, 0.552), (s * x1 + 0.006 * s, y + 0.008, 0.618), 0.006, 1)
            k.box(node, mat, (s * x0, y - 0.02, 0.558), (s * x1, y + 0.020, 0.612), 0.010, 1)
        for i in range(3):                                  # the air slots below the grille
            z = 0.562 + i * 0.022
            add('body', 'black', F.band([(s * 0.02, z), (s * 0.27, z), (s * 0.52, z)][::s], [(0.007, 0.001), (0.005, 0.0035), (-0.005, 0.0035), (-0.007, 0.001)], closed=False), density=0.5)
    bar = [(0.893, 1.80), (0.895, 1.95), (0.868, 2.045), (0.800, 2.098), (0.55, 2.126), (0.28, 2.138), (0, 2.140)]
    bumper(k, bar, 0.495)
    for s in (-1, 1):
        k.box('body', 'rubber', (s * 0.300, 2.06, 0.405), (s * 0.345, 2.156, 0.590), 0.016)
    k.box('body', 'plate', (-0.26, 2.118, 0.372), (0.26, 2.128, 0.462), 0.004, 1)

    # ------------------------------------------------------------------------- the tail
    bar = [(0.893, -2.13), (0.895, -2.38), (0.868, -2.475), (0.800, -2.528), (0.55, -2.552), (0.28, -2.562), (0, -2.564)]
    bumper(k, bar, 0.495)
    for s in (-1, 1):
        k.box('body', 'rubber', (s * 0.300, -2.48, 0.425), (s * 0.345, -2.579, 0.575), 0.016)
        p = [(s * 0.735, 0.585), (s * 0.822, 0.600), (s * 0.828, 0.740), (s * 0.800, 0.815), (s * 0.745, 0.815)]
        p = rpoly(p if s > 0 else p[::-1], 0.012, 2)
        add('body', 'chrome', R.band(p, [(0.012, -0.030), (0.010, 0.016), (0.0, 0.016)]))
        add('lamp_rear', 'lamp_rear', R.band(p, [(0.001, 0.008), (-0.006, 0.026), (-0.020, 0.032)]))
        add('lamp_rear', 'lamp_rear', R.pane(offset(p, -0.020), -0.032))
        y = R.at(s * 0.60, 0.60).y
        k.box('lamp_rear', 'lamp_rear', (s * 0.560, y - 0.014, 0.570), (s * 0.640, y + 0.02, 0.625), 0.006, 1)
    add('body', 'chrome', R.band([(0.69, 0.765), (0.35, 0.765), (0, 0.765), (-0.35, 0.765), (-0.69, 0.765)], [(-0.016, -0.001), (-0.012, 0.008), (0.012, 0.008), (0.016, -0.001)][::-1], closed=False))
    add('body', 'black', R.band([(0.655, 0.855), (0.645, 0.58), (0, 0.575), (-0.645, 0.58), (-0.655, 0.855)], [(0.004, 0.0008), (-0.004, 0.0008)], closed=False), density=0.5)
    y = R.at(0, 0.66).y
    k.box('body', 'plate', (-0.255, y - 0.012, 0.600), (0.255, y + 0.01, 0.712), 0.004, 1)
    k.cyl('body', 'rusty', (-0.42, -2.20, 0.262), (-0.42, -2.480, 0.262), 0.022, seg=10)

    # ------------------------------------------------------------------------- the sides
    strip = [(0.010, -0.001), (0.006, 0.006), (-0.006, 0.006), (-0.010, -0.001)]
    for m in (False, True):
        for node, a, b in (('body', 1.955, 0.700), ('door_F', 0.682, -0.222), ('door_R', -0.236, -1.128), ('body', -1.150, -2.440)):
            n = node if node == 'body' else node + ('L' if m else 'R')
            add(n, 'chrome', S.band([(a, 0.795), (b, 0.795)], strip, closed=False, mirror=m, step=0.24))
        add('body', 'chrome', S.band([(0.90, 0.312), (-0.95, 0.312)], strip, closed=False, mirror=m, step=0.24))
        for line in (arch_f[::-1], arch_r[::-1]):
            add('body', 'paint', S.band(line, [(0.022, -0.001), (0.014, 0.011), (0.0, 0.013), (-0.004, -0.02)], closed=False, mirror=m))       # the lip
            add('body', 'black', S.band(line, [(-0.004, -0.02), (0.012, -0.30), (-0.20, -0.40), (-0.25, -0.40)], closed=False, mirror=m), density=0.35)
        x = -1 if m else 1
        for p, y in (('F', -0.06), ('R', -0.98)):
            q = S.at(y, 0.900)
            k.box(f'door_{p}{"L" if m else "R"}', 'chrome', (x * (q.x - 0.01), y - 0.075, 0.888), (x * (q.x + 0.026), y + 0.075, 0.910), 0.008, 1)
            k.cyl(f'door_{p}{"L" if m else "R"}', 'chrome', (x * (q.x - 0.01), y - 0.045, 0.868), (x * (q.x + 0.018), y - 0.045, 0.868), 0.013, seg=10)
        # the vane of the front window; the grating of the rear pillar
        pane_bar = S.band([(0.205, 1.016), (0.170, 1.334)], [(0.008, 0.003), (-0.008, 0.003)], closed=False, mirror=m)
        add('door_F' + ('L' if m else 'R'), 'chrome', pane_bar)
        q = [(-1.005, 1.250), (-1.145, 1.235), (-1.270, 1.120), (-1.125, 1.100)]
        add('body', 'chrome', S.band(q, [(0.008, -0.001), (0.006, 0.006), (-0.002, 0.006)], mirror=m))
        add('body', 'black', S.pane(q, -0.003, m), density=0.5)
        for i in range(1, 5):
            f = i / 5
            a, b = Vector(q[0]).lerp(Vector(q[3]), f), Vector(q[1]).lerp(Vector(q[2]), f)
            add('body', 'chrome', S.band([a, b], [(0.006, 0.003), (0.0, 0.010), (-0.006, 0.003)], closed=False, mirror=m), density=0.6)
    for s in (-1, 1):                                       # the mirrors stand on the wings
        b = T.at(s * 0.775, 1.17)
        h = b + Vector((s * 0.03, -0.05, 0.115))
        k.pipe('body', 'chrome', [b - Vector((0, 0, 0.01)), b + Vector((s * 0.012, -0.012, 0.06)), h], 0.006, seg=6, bend=3)
        k.lathe('body', 'chrome', [(0, 0.030), (0.030, 0.024), (0.052, 0.004), (0.050, 0.0)], h, (0, 1, 0), 16)
        k.cyl('body', 'mirror', h + Vector((0, 0.003, 0)), h - Vector((0, 0.002, 0)), 0.050, seg=16)
    for s in (-0.42, 0.10):                                 # wipers, parked to the right of the driver's side
        a, b = T.at(s, 0.815, 0.012), T.at(s + 0.16, 0.735, 0.022)
        k.pipe('body', 'steel', [a, b], 0.005, seg=5, bend=1)
        k.pipe('body', 'rubber', [T.at(s - 0.05, 0.755, 0.016), T.at(s + 0.16, 0.735, 0.016), T.at(s + 0.37, 0.715, 0.016)], 0.005, seg=5, bend=1)
        k.cyl('body', 'steel', T.at(s, 0.815, -0.01), T.at(s, 0.815, 0.02), 0.014, seg=8)
    for s in (-1, 1):
        for i in range(3):                                  # the air intake before the windscreen
            y = 0.868 + i * 0.022
            add('body', 'black', T.band([(s * 0.06, y), (s * 0.20, y), (s * 0.34, y)][::s], [(0.007, 0.001), (0.004, 0.0035), (-0.004, 0.0035), (-0.007, 0.001)], closed=False), density=0.5)

    # ------------------------------------------------------------------------- below
    k.box('body', 'black', (-0.79, -0.96, 0.245), (0.79, 0.94, 0.285), 0.01, 1, density=0.35)                # the floor
    k.box('body', 'black', (-0.48, 0.90, 0.300), (0.48, 1.97, 0.330), 0.01, 1, density=0.3)
    k.box('body', 'black', (-0.48, -2.38, 0.335), (0.48, -0.94, 0.365), 0.01, 1, density=0.3)
    k.box('body', 'iron', (-0.68, 1.33, 0.250), (0.68, 1.47, 0.310), 0.02, 1, density=0.4)                  # the front beam
    k.cyl('body', 'iron', (-0.66, AXLE_R, TYRE), (0.66, AXLE_R, TYRE), 0.045, seg=10, density=0.4)
    k.lathe('body', 'iron', [(0, -0.15), (0.09, -0.12), (0.135, 0), (0.09, 0.12), (0, 0.15)], (0, AXLE_R, TYRE - 0.01), (0, 1, 0), 12, density=0.4)
    k.pipe('body', 'rusty', [(-0.28, 0.9, 0.235), (-0.30, -0.9, 0.235), (-0.42, -1.2, 0.30), (-0.42, -2.2, 0.262)], 0.025, seg=8, bend=3, density=0.4)
    for m in (-1, 1):
        k.box('body', 'rubber', (m * 0.66, -1.875, 0.14), (m * 0.84, -1.865, 0.33), 0.003, 1, density=0.5)

    cabin_parts(k)
    wheels(k, {'FL': (-TRACK_F / 2, AXLE_F), 'FR': (TRACK_F / 2, AXLE_F), 'RL': (-TRACK_R / 2, AXLE_R), 'RR': (TRACK_R / 2, AXLE_R)}, TYRE, 0.185, 0.178)
    k.empties.update(light_front=(0, 8.9, 1.0), engine=(0, 1.35, 0.88), fuel=(0.30, -2.02, 0.42), exhaust=(-0.42, -2.55, 0.255), exit_L=(-1.38, -0.05, 0.05), exit_R=(1.38, -0.05, 0.05))
    return k


def bumper(k, half, z, mat='chrome'):
    """A pressed bumper: the line of its right half (x, y), a profile 110 mm high."""
    line = half + [(-x, y) for x, y in half[-2::-1]]
    a = np.array(line)
    way = -1 if a[len(half) - 1, 1] > 0 else 1
    d = np.gradient(a, axis=0)
    n = np.stack([d[:, 1], -d[:, 0]], 1) * way * -1
    n /= np.linalg.norm(n, axis=1)[:, None]
    prof = [(-0.030, -0.050), (-0.006, -0.056), (0.0, -0.040), (-0.006, -0.008), (-0.006, 0.008), (0.0, 0.040), (-0.006, 0.056), (-0.030, 0.050)]
    k.loft('body', mat, [[(p[0] + q[0] * o, p[1] + q[1] * o, z + h) for o, h in prof] for p, q in zip(a, n)])


def wheels(k, corners, radius, width, rim):
    """One tyre and one rim with a hub cap (made for the left), the same for all corners."""
    c = Vector((*corners['FL'], radius))
    h = width / 2
    prof = [(rim - 0.008, h * 0.62), (rim + 0.008, h * 0.86), (rim + 0.050, h), (radius - 0.040, h * 0.96), (radius - 0.010, h * 0.74), (radius, h * 0.45)]
    prof = prof + [(r, -t) for r, t in prof[::-1]]
    tyre = k.lathe(None, 'rubber', prof, c, (-1, 0, 0), 24, closed=True)
    disc = [(rim - 0.006, h * 0.60), (rim + 0.006, h * 0.74), (rim - 0.006, h * 0.76), (rim - 0.016, h * 0.56), (rim - 0.040, h * 0.36), (0.125, h * 0.46), (0.10, h * 0.44)]
    steel = k.lathe(None, 'white', disc, c, (-1, 0, 0), 24)
    cap = k.lathe(None, 'chrome', [(0.118, h * 0.44), (0.112, h * 0.60), (0.060, h * 0.70), (0.045, h * 0.80), (0, h * 0.84)], c, (-1, 0, 0), 20)
    drum = k.lathe(None, 'iron', [(rim - 0.010, h * 0.3), (rim - 0.010, -h * 0.60), (0.0, -h * 0.62)], c, (-1, 0, 0), 16, density=0.4)
    k.wheel([(n, (*corners[n], radius)) for n in ('FL', 'FR', 'RL', 'RR')], c, {'tyre': [tyre], 'rim': [steel, cap, drum]})


def seat(k, mat, x, width, y, z, depth=0.50, height=0.46, lean=0.28, ribs=5, node='body', foot=0.16):
    """A seat or a bench: the front edge of the cushion at `y`, its top at `z`; the back leans by `lean` rad. Sewn into `ribs` strips."""
    w = width / ribs
    k.box(node, mat, (x - width / 2, y - depth, z - foot), (x + width / 2, y - 0.01, z - 0.045), 0.03, 1, density=0.6)
    M = Matrix.Translation((x, y - depth + 0.02, z - 0.03)) @ Matrix.Rotation(lean, 4, 'X')
    k.box(node, mat, (-width / 2, -0.105, -0.02), (width / 2, -0.035, height), 0.03, 1, M=M, density=0.6)
    for i in range(ribs):
        a, b = -width / 2 + i * w + 0.0015, -width / 2 + (i + 1) * w - 0.0015
        for box, N in ((((a, -depth + 0.03, -0.075), (b, 0.0, 0.0)), Matrix.Translation((x, y, z))), (((a, -0.055, 0.005), (b, 0.0, height - 0.015)), M)):
            k.box(node, mat, *box, 0.016, 1, M=N, density=0.8)


def wheel_of(k, hub, axis, r, bars):
    """A steering wheel: `bars` = the angles of its spokes (0 = right, counter-clockwise for the driver)."""
    M = frame(hub, axis)
    k.pipe('steering', 'bakelite', [M @ Vector((r * math.cos(a), r * math.sin(a), 0)) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)], 0.0115, seg=7, bend=1, closed=True, density=1.5)
    k.lathe('steering', 'bakelite', [(0, 0.012), (0.036, 0.008), (0.045, -0.012), (0.030, -0.06), (0, -0.06)], hub, axis, 16, density=1.5)
    for a in bars:
        d = Vector((math.cos(a), math.sin(a), 0))
        k.pipe('steering', 'chrome', [M @ (d * 0.03 + Vector((0, 0, -0.012))), M @ (d * r * 0.6 + Vector((0, 0, -0.012))), M @ (d * (r - 0.004))], 0, seg=4, bend=2, flat=(0.007, 0.016), density=1.5)
    k.origin['steering'], k.axis['steering'] = tuple(hub), tuple(axis)
    return M


def cabin_parts(k):
    X = -0.365
    k.box('body', 'mat', (-0.80, -1.00, 0.286), (0.80, 0.76, 0.300), density=0.5)
    k.prism('body', 'mat', round_poly([(-0.15, 0.29), (0.15, 0.29), (0.11, 0.42), (-0.11, 0.42)], 0.05), 'y', -1.0, 0.76, density=0.5)
    k.prism('body', 'black', [(0.74, 0.28), (0.78, 0.28), (0.78, 0.97), (0.70, 0.97), (0.70, 0.62)], 'x', -0.79, 0.79, density=0.4)            # the bulkhead
    k.box('body', 'vinyl', (-0.78, -1.56, 0.965), (0.78, -1.10, 0.985), 0.008, 1, density=0.6)                # the shelf behind the rear bench
    k.box('body', 'black', (-0.78, -1.24, 0.29), (0.78, -1.20, 0.975), density=0.3)
    # the dash
    k.prism('body', 'plastic', round_poly([(0.505, 0.985), (0.478, 0.962), (0.470, 0.930), (0.500, 0.915), (0.505, 0.775), (0.490, 0.760), (0.540, 0.690), (0.72, 0.690), (0.755, 1.015), (0.62, 1.018)], 0.012, 2), 'x', -0.755, 0.755, density=0.8)
    k.box('body', 'wood', (-0.70, 0.494, 0.795), (0.70, 0.507, 0.905), 0.003, 1)
    k.box('body', 'chrome', (-0.705, 0.492, 0.786), (0.705, 0.503, 0.793), 0.002, 1)
    k.box('body', 'bakelite', (X - 0.215, 0.487, 0.780), (X + 0.215, 0.500, 0.912), 0.006)
    face = lambda u, z: frame((u, 0.4865, z), (0, -1, 0.02))
    k.dial(face(X + 0.072, 0.846), 0.056, 0, '', 0, 180, 20, sweep=(-2.1, 2.1), unit='km/h', needle='needle_speed')
    k.dial(face(X - 0.072, 0.846), 0.056, 1, '', 0, 6000, 1000, sweep=(-2.1, 2.1), red=(5000, 6000), unit='x1000', needle='needle_tach', divide=1000)
    for i, (t, lo, hi, st, v) in enumerate((('t', 40, 120, 40, 0.5), ('P', 0, 6, 2, 0.45), ('0 - 1', 0, 1, 1, 0.3), ('A', -30, 30, 30, 0.55))):
        k.dial(face(X + (-0.172, 0.172)[i % 2], (0.880, 0.818)[i // 2]), 0.024, 2 + i, t, lo, hi, st, sweep=(-1.2, 1.2), still=v, bezel=None)
    k.box('body', 'chrome', (-0.085, 0.484, 0.815), (0.115, 0.500, 0.890), 0.004, 1)
    k.box('body', 'plastic', (-0.040, 0.480, 0.828), (0.070, 0.490, 0.876), 0.002, 1)
    for x in (-0.062, 0.092):
        k.cyl('body', 'chrome', (x, 0.49, 0.852), (x, 0.468, 0.852), 0.012, seg=12)
    k.box('body', 'plastic', (0.170, 0.488, 0.797), (0.660, 0.500, 0.903), 0.006, 1)                          # the glove box
    k.cyl('body', 'chrome', (0.60, 0.492, 0.880), (0.60, 0.482, 0.880), 0.010, seg=10)
    for i in range(5):
        k.cyl('body', 'bakelite', (-0.10 + i * 0.05, 0.50, 0.735), (-0.10 + i * 0.05, 0.480, 0.735), 0.011, seg=8)
    axis = Vector((0, -0.877, 0.480))
    hub = Vector((X, 0.285, 0.900))
    wheel_of(k, hub, axis, 0.200, (math.radians(200), math.radians(-20)))
    k.cyl('body', 'plastic', hub - axis * 0.055, hub - axis * 0.36, 0.028, 0.034, seg=10)
    k.pipe('body', 'bakelite', [hub - axis * 0.07, hub - axis * 0.07 + Vector((-0.10, 0, 0.015)), hub - axis * 0.055 + Vector((-0.17, 0, 0.03))], 0.006, seg=6, bend=2)
    k.pipe('body', 'chrome', [(0.02, 0.36, 0.40), (0.02, 0.30, 0.55), (0.00, 0.20, 0.665)], 0.008, seg=7, bend=3)
    k.lathe('body', 'bakelite', [(0, 0.022), (0.016, 0.014), (0.018, 0), (0.010, -0.018), (0, -0.018)], (0, 0.195, 0.672), (0, -0.4, 1), 10)
    k.lathe('body', 'rubber', [(0.065, 0), (0.050, 0.025), (0.038, 0.03), (0.022, 0.07)], (0.02, 0.37, 0.395), (0, -0.3, 1), 12, density=0.7)
    for x, w in ((X - 0.10, 0.03), (X + 0.01, 0.03), (X + 0.11, 0.022)):
        k.box('body', 'rubber', (x - w, 0.585, 0.40), (x + w, 0.60, 0.465), 0.006, 1)
        k.pipe('body', 'steel', [(x, 0.60, 0.43), (x, 0.66, 0.60)], 0.007, seg=5, bend=1)
    # the seats
    for x in (X, -X):
        seat(k, 'vinyl_ochre', x, 0.60, 0.335, 0.560, lean=0.30, ribs=5, height=0.47)
    seat(k, 'vinyl_ochre', 0, 1.42, -0.500, 0.560, depth=0.52, height=0.47, lean=0.36, ribs=9)
    for s in (-1, 1):                                       # the inside of the doors
        for y0, y1 in ((-0.14, 0.24), (-0.88, -0.46)):
            n = 'door_' + ('F' if y0 > -0.3 else 'R') + ('L' if s < 0 else 'R')
            k.box(n, 'bakelite', (s * 0.775, y0, 0.735), (s * 0.828, y1, 0.765), 0.012, 1)
            k.pipe(n, 'chrome', [(s * 0.80, y1 + 0.10, 0.70), (s * 0.775, y1 + 0.10, 0.70), (s * 0.770, y1 + 0.10, 0.62)], 0.006, seg=6, bend=2)
    k.box('body', 'bakelite', (-0.11, 0.285, 1.335), (0.11, 0.300, 1.390), 0.007, 1)
    k.box('body', 'mirror', (-0.104, 0.281, 1.341), (0.104, 0.286, 1.384), density=0.6)
    k.pipe('body', 'chrome', [(0, 0.298, 1.37), (0, 0.32, 1.425)], 0.006, seg=6, bend=1)
    for s in (-1, 1):
        k.box('body', 'lining', (s * 0.10, 0.23, 1.395), (s * 0.50, 0.37, 1.408), 0.005, 1, M=Matrix.Translation((0, 0.3, 1.4)) @ Matrix.Rotation(-0.25, 4, 'X') @ Matrix.Translation((0, -0.3, -1.4)))
    for n, (x, y, z) in enumerate(((X, 0.02, 0.575), (-X, 0.02, 0.575), (X - 0.08, -0.87, 0.575), (0, -0.87, 0.575), (-X + 0.08, -0.87, 0.575))):
        k.empties[f'seat_{n}'] = (x, y, z)
        k.empties[f'eye_{n}'] = (x, y - 0.08, z + 0.62 if n < 2 else z + 0.60)
        if n in (1, 2, 4):
            k.empties[f'lean_{n}'] = (math.copysign(1.05, x), y - 0.05, z + 0.70)
