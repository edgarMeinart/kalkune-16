"""The VW Golf II (1983-1992, five-door hatchback), made from numbers; run by blender/build_fleet.py. The skin and the cabin are
made by the functions of audi80.py.

Measures: 3985 x 1665 x 1415 mm, wheelbase 2475 (http://www.volkswagen-newsroom.com/en/vehicle-data-golf-2-profile-19471), track
1427 / 1422, overhangs 810 / 700 (auto-data.net), tyres 175/70 R13. The outlines are measured in a side photo and a drawing
(Wikimedia Commons, "VW Golf II production Year July 1988 left lateral view.jpg", "VW Golf 2 profile drawing.svg").
"""
import math
from mathutils import Vector
from fleet_kit import round_poly, frame
from audi80 import (ACROSS, HALF, SIDES, Shape, arc, cabin, curve, dashboard, doors, frange, grow, instruments, lamp_glass, lens, number_plate, on, outer_mirror, rect, round_end, seal, seats, sheet, shell,
                    shut, small_things, soft, steering, strip, sweep, tint, under, wheels, wipers)

HUB_F, HUB_R, TYRE = (1.2375, 0.2875), (-1.2375, 0.2875), 0.2875
FENDER = [(1.905, 0.728), (1.880, 0.748), (1.750, 0.797), (1.500, 0.846), (1.200, 0.879), (0.950, 0.900), (0.830, 0.908)]
ROOF = [(0.355, 1.325), (0.200, 1.343), (-0.200, 1.356), (-0.660, 1.356), (-1.050, 1.345), (-1.250, 1.328), (-1.330, 1.315)]
TAIL = [(-1.520, 1.105), (-1.700, 0.908)]
LAMP = (0.700, 0.888)


def build(Kit):
    k = Kit('golf2', coat='7a2320', mud=0.42, seed=8)
    lamp_glass(k)
    S = Shape(wide=[(2.05, 0.700), (1.96, 0.755), (1.90, 0.782), (1.80, 0.800), (1.50, 0.812), (1.2375, 0.819), (0.60, 0.824), (0.0, 0.826), (-0.80, 0.824), (-1.2375, 0.816), (-1.55, 0.801), (-1.72, 0.780), (-1.80, 0.757), (-1.90, 0.71)],
              lean=[(0.18, 0.056), (0.28, 0.024), (0.42, 0.004), (0.55, 0.0), (0.700, 0.003), (0.718, 0.012), (0.80, 0.022), (0.90, 0.042), (1.00, 0.073), (1.10, 0.105), (1.20, 0.140), (1.28, 0.172), (1.34, 0.200), (1.42, 0.245)],
              fender=FENDER, roof=ROOF, arches=[HUB_F, HUB_R], r_arch=0.325, flare=0.013)
    belt = curve([(0.75, 0.902), (-1.2, 0.908)])
    levels = [0.34, 0.44, 0.56, 0.64, 0.700, 0.718, 0.80, 1.00, 1.10, 1.20]

    # ---- the outlines of the side (y, z)
    front = soft([(-0.242, 0.300), (0.700, 0.300), (0.758, 0.345), (0.776, 0.600), (0.772, 0.760), (0.748, 0.880), (0.705, 0.937), (0.520, 1.113), (0.345, 1.279), (0.235, 1.318), (-0.050, 1.331), (-0.252, 1.334)], 0.05)
    rear = soft([(-0.252, 1.334), (-0.600, 1.335), (-0.905, 1.326), (-0.975, 1.290), (-1.217, 0.980), (-1.258, 0.880), (-1.248, 0.770), (-1.195, 0.690), (-1.020, 0.618), (-0.915, 0.520), (-0.855, 0.400), (-0.820, 0.300), (-0.242, 0.300)], 0.05)
    opening = front + rear[1:-1]
    win_f = round_poly([(-0.270, 0.933), (0.655, 0.919), (0.285, 1.270), (0.190, 1.290), (-0.280, 1.297)], [0.025, 0.014, 0.05, 0.05, 0.025], 3)
    win_r = round_poly([(-1.172, 0.934), (-0.314, 0.933), (-0.306, 1.297), (-0.905, 1.292), (-0.935, 1.272)], [0.03, 0.025, 0.025, 0.03, 0.03], 3)
    side = [(-1.760, 0.300)] + arc(HUB_R, 0.325, 177.8, -6, 22) + arc(HUB_F, 0.325, 186, -6, 22) + [(1.850, 0.253), (1.900, 0.300), (1.932, 0.500), (1.932, 0.560)] + FENDER + \
        [(0.775, 0.925), (0.565, 1.125)] + ROOF + TAIL + [(-1.736, LAMP[1]), (-1.674, LAMP[1]), (-1.674, LAMP[0]), (-1.785, LAMP[0]), (-1.790, 0.560)]
    for s, name in SIDES:
        out = (s, 0, 0)
        L = S.side(s)
        sheet(k, 'body', (S.coat, 'paint_in', 'lining'), side, L, out, holes=[opening], cols=frange(-1.70, 1.84, 0.16), rows=[*levels, 0.91, *S.edge_rows()],
              step=0.15, thick=0.022, extra=S.arch_points(), back=lambda y, z: z > 0.86 and y < 0.80)
        lens(k, 'lamp_rear', 1, [(-1.755, 0.832), (-1.679, 0.832), (-1.679, 0.884), (-1.737, 0.884)], L, out, step=0.08, off=-0.002, thick=0.01)
        lens(k, 'lamp_rear', 2, [(-1.784, 0.704), (-1.679, 0.704), (-1.679, 0.829), (-1.757, 0.829)], L, out, step=0.08, off=-0.002, thick=0.01)
        sheet(k, 'body', ('seal',) * 3, rect(-1.765, -1.645, 0.67, 0.92), L, out, step=0.1, off=0.030)
        for node, y0, y1, e in (('body', 0.786, 0.890, 0.0), (f'door_F{name}', -0.234, 0.766, 0.0), (f'door_R{name}', -0.882, -0.250, -0.024)):
            sheet(k, node, ('bumper',) * 3, [(y0 - e, 0.447), (y1 + (0.016 if node == 'body' else 0), 0.447), (y1, 0.512), (y0, 0.512)], L, out, step=0.3, off=-0.0065, thick=0.011)
        # the dark line along the waist, the black moulding in the gutter of the roof
        for node, y0, y1 in (('body', 1.880, 0.790), (f'door_F{name}', 0.765, -0.235), (f'door_R{name}', -0.250, -1.210), ('body', -1.240, -1.670)):
            shut(k, node, L, [(y, 0.709) for y in frange(y0, y1, 0.3)], out, 0.0055)
        k.pipe('body', 'gloss', on(L, [(0.740, 0.958), (0.565, 1.125), *ROOF, *TAIL], out), 0.007, seg=4, bend=1)
    bar = lambda y: [(y - 0.011, 0.930), (y + 0.011, 0.930), (y + 0.011, 1.297), (y - 0.011, 1.297)]
    doors(k, S, front, rear, (win_f, win_r), belt, 'paint', [(-0.085, 0.812, 0.175), (-1.035, 0.812, 0.170)], levels, glass_off=0.010, bars=[(1, *bar(-0.805))])
    shut(k, 'body', S.side(1), round_poly([(-1.560, 0.745), (-1.400, 0.745), (-1.400, 0.880), (-1.560, 0.880)], 0.02, 3) + [(-1.560, 0.765)], (1, 0, 0), 0.004)

    # ---- the ribbons
    up = (0, 0, 1)
    none = lambda u, v: False
    full = lambda v, a=0.0, b=None, e=HALF: rect(-e, e, a, v[-1] if b is None else b)
    bonnet, vb = S.ribbon([(1.905, 0.728, 1.944, 0.744, 3.6), (1.880, 0.748, 1.925, 0.770, 3.6), (1.750, 0.797, 1.770, 0.828, 3.4), (1.500, 0.846, 1.500, 0.879, 3.2), (1.200, 0.879, 1.220, 0.915, 3.0),
                           (0.950, 0.900, 1.040, 0.940, 3.0), (0.830, 0.908, 0.985, 0.949, 3.0)], 0.005)
    sheet(k, 'body', ('paint', 'paint_in', 'primer'), full(vb), bonnet, up, cols=ACROSS, rows=[0.02, 0.05, *frange(0.11, vb[-1], 0.14)[:-1]], step=0.14, thick=0.018, back=none)
    cowl, vc = S.ribbon([(0.890, 0.868, 1.060, 0.908, 3.0), (0.836, 0.889, 0.995, 0.928, 3.0), (0.770, 0.914, 0.925, 0.944, 2.6)], 0.008)
    sheet(k, 'body', ('plastic',) * 3, full(vc), cowl, up, cols=ACROSS, step=0.13, thick=0.012, back=none)
    screen, vs = S.ribbon([(0.775, 0.925, 0.930, 0.952, 2.3), (0.565, 1.125, 0.665, 1.166, 2.3), (0.355, 1.325, 0.405, 1.360, 2.6)])
    ahead = (0, 0.7, 0.7)
    sheet(k, None, (None,) * 3, rect(-0.735, 0.735, 0.006, vs[-1] - 0.008), screen, ahead, cols=ACROSS[::2], rows=frange(0, vs[-1], 0.17)[1:-1], step=0.19, off=0.008, glass=0)
    seal(k, 'body', screen, rect(-0.733, 0.733, 0.010, vs[-1] - 0.012, 0.03), ahead, 0.030, 0.006, 0.002, step=0.19)
    roof, vr = S.ribbon([(0.355, 1.325, 0.405, 1.360, 2.6), (0.200, 1.343, 0.220, 1.389, 2.6), (-0.200, 1.356, -0.200, 1.409, 2.8), (-0.660, 1.356, -0.660, 1.415, 2.8), (-1.050, 1.345, -1.060, 1.404, 2.8),
                         (-1.250, 1.328, -1.300, 1.376, 2.8), (-1.330, 1.315, -1.395, 1.346, 2.8)])
    sheet(k, 'body', ('paint', 'paint_in', 'lining'), full(vr), roof, up, cols=ACROSS, rows=frange(0, vr[-1], 0.15)[1:-1], step=0.15, thick=0.025)
    hatch, vt = S.ribbon([(-1.330, 1.315, -1.395, 1.345, 2.8), (-1.520, 1.105, -1.605, 1.166, 3.0), (-1.700, 0.908, -1.800, 0.975, 3.2), (-1.736, LAMP[1], -1.848, 0.918, 3.6), (-1.775, 0.800, -1.868, 0.806, 4.0),
                          (-1.785, LAMP[0], -1.874, LAMP[0], 4.0), (-1.790, 0.560, -1.868, 0.560, 4.0), (-1.760, 0.300, -1.830, 0.300, 4.0)])
    behind, rearward = (0, -0.7, 0.7), (0, -1, 0)
    a, b, w, e = vt[3], vt[5], 0.500, HALF
    window = round_poly([(-0.635, 0.075), (-0.672, vt[2] - 0.045), (0.672, vt[2] - 0.045), (0.635, 0.075)], [0.05, 0.06, 0.06, 0.05], 4)
    hole = window[::-1]
    sheet(k, 'body', ('paint', 'paint_in', 'plastic'), [(-e, 0), (e, 0), (e, a), (w, a), (w, b), (e, b), (e, vt[-1]), (-e, vt[-1]), (-e, b), (-w, b), (-w, a), (-e, a)], hatch, behind, holes=[hole],
          cols=ACROSS, rows=(vt[2], vt[2] + 0.03, a + 0.08, b + 0.07, b + 0.20), step=0.14, thick=0.018, back=lambda u, v: v < vt[2])
    sheet(k, None, (None,) * 3, grow(hole, 0.004), hatch, behind, cols=ACROSS[1:-1:2], rows=(0.22, 0.36), step=0.2, off=0.006, glass=1)
    seal(k, 'body', hatch, hole, behind, 0.030, 0.006, 0.002)
    for s in (-1, 1):
        box = lambda u0, u1, v0, v1: rect(*sorted((s * u0, s * u1)), v0, v1)
        sheet(k, 'body', ('seal',) * 3, box(0.47, 0.735, a - 0.025, b + 0.025), hatch, rearward, step=0.14, off=0.030)
        for cell, u0, u1, v0, v1 in ((1, 0.505, 0.748, a + 0.004, a + 0.066), (2, 0.574, 0.748, a + 0.069, b - 0.004), (0, 0.505, 0.571, a + 0.069, b - 0.004)):
            lens(k, 'lamp_rear', cell, box(u0, u1, v0, v1), hatch, rearward, step=0.1, off=-0.002, thick=0.01)
        # the shut line of the tailgate
        shut(k, 'body', hatch, [(s * u, v) for u, v in ((0.0, 0.016), (0.35, 0.016), (0.690, 0.020), (0.712, 0.25), (0.716, a - 0.035), (0.60, a - 0.014), (0.490, a - 0.004), (0.488, (a + b) / 2), (0.488, b + 0.085), (0.25, b + 0.09), (0.0, b + 0.09))], behind, 0.006)
    k.cyl('body', 'seal', (0, -1.866, 0.665), (0, -1.885, 0.665), 0.020, seg=10, bevel=0.004)
    k.box('body', 'bumper', (-0.20, -1.890, 0.838), (0.20, -1.862, 0.856), 0.005, 1)
    nose, vn = S.ribbon([(1.905, 0.726, 1.944, 0.740, 4.0), (1.932, 0.560, 1.972, 0.560, 4.0), (1.932, 0.500, 1.970, 0.500, 4.0), (1.900, 0.300, 1.935, 0.300, 4.0), (1.850, 0.253, 1.885, 0.253, 4.0)])
    fore = (0, 1, 0)
    lo, hi, e = 0.012, vn[1] - 0.006, 0.722
    sheet(k, 'body', ('paint', 'paint_in', 'primer'), full(vn), nose, fore, holes=[rect(-e, e, lo, hi, 0.012, 2)], cols=ACROSS, rows=(vn[1] + 0.04, vn[2] + 0.07, vn[3]), step=0.14, thick=0.016, back=none)
    sheet(k, 'body', ('seal',) * 3, rect(-0.74, 0.74, 0.0, hi + 0.02), nose, fore, cols=ACROSS, step=0.14, off=0.022)
    for i in range(7):
        v = lo + 0.010 + i * (hi - lo - 0.020) / 6
        strip(k, 'body', 'bumper', nose, fore, -0.512, 0.512, v - 0.005, v + 0.005, off=-0.002 if i in (0, 6) else 0.002, thick=0.018, step=0.16)
    for s in (-1, 1):
        for u in (0.512, 0.718):
            strip(k, 'body', 'bumper', nose, fore, s * u - 0.005, s * u + 0.005, lo, hi, off=-0.002, thick=0.02)
        p = on(nose, [(s * 0.615, (lo + hi) / 2)], fore, 0.0)[0]
        way = Vector((s * 0.05, 1, 0.13))
        k.lathe('body', 'chrome', [(0.074, -0.018), (0.081, 0.004), (0.085, 0.007), (0.088, 0.002), (0.088, -0.018)], p, way, 18)
        tint(k.lathe('lamp_front', 'lamp_front', [(0, 0.014), (0.030, 0.012), (0.058, 0.006), (0.081, -0.005)], p, way, 18), 0)
        for v in (lo + 0.005, hi - 0.005):
            strip(k, 'body', 'bumper', nose, fore, *sorted((s * 0.507, s * 0.722)), v - 0.005, v + 0.005, off=-0.002, thick=0.02)
        # the indicators sit in the bumper
        tint(k.box('lamp_front', 'lamp_front', (s * 0.500, 1.990, 0.404), (s * 0.620, 2.0315, 0.437), 0.004, 1), 1)

    # ---- bumpers, plates, the small things outside
    sec = [(-0.02, 0.385), (0.036, 0.383), (0.052, 0.398), (0.056, 0.440), (0.047, 0.449), (0.047, 0.459), (0.058, 0.468), (0.058, 0.505), (0.044, 0.520), (-0.02, 0.523)]
    sweep(k, 'body', 'bumper', round_end(0.774, 1.580, 1.992, 0.13, 0.035), sec)
    strip(k, 'body', 'seal', lambda u, v: nose(u, v), fore, -0.60, 0.60, vn[3] - 0.055, vn[3] - 0.020, off=-0.002, thick=0.006, step=0.2)
    sweep(k, 'body', 'bumper', round_end(0.774, -1.575, -1.877, 0.12, 0.035), [(d, z + 0.050) for d, z in sec])
    number_plate(k, 0, 2.0520, 0.445, 1)
    number_plate(k, 0, -1.8760, 0.770, -1)
    outer_mirror(k, S, 0.535, 0.955, (0.165, 0.090, 0.110))
    wipers(k, screen, [(-0.36, 0.02, -0.02, 0.11, 0.24), (0.16, 0.02, 0.44, 0.13, 0.22)], ahead)
    wipers(k, hatch, [(0.0, vt[2] + 0.02, 0.27, vt[2] - 0.13, 0.19)], behind)
    wheels(k, TYRE, 0.175, 0.166, {'FL': (-0.7135, *HUB_F), 'FR': (0.7135, *HUB_F), 'RL': (-0.711, *HUB_R), 'RR': (0.711, *HUB_R)}, 'plate', 'RL')
    under(k, S, TYRE, (-1.72, 1.84), 0.242, ((1.840, 1.880, 0.258), (-1.755, -1.828, 0.304)), pipe_x=-0.42)

    # ---- the cabin
    C = dict(x=0.35, floor=0.255, front=(-0.100, 0.525), rear=(-0.860, 0.550), bench=1.28, lean=0.92, eye=0.64, y=0.505, z=0.920, width=0.700, glass=[(0.685, 0.755), (0.55, 0.850), (0.30, 0.900), (0.0, 0.912)], tunnel=-0.68,
             fire=0.855, fire_w=0.740, fire_z=0.890, back=-1.200, shelf=[(0.690, -1.080, 0.925), (0.680, -1.560, 0.925), (0.450, -1.660, 0.925), (0.0, -1.700, 0.925)], sill=(-0.80, 0.74, 0.315), rear_wall=-1.120,
             gear=(0.20, 0.415), pedals=(-0.35, 0.70, 0.39), mirror=(0.340, 1.262))
    cabin(k, S, C)
    face = dashboard(k, S, C)
    instruments(k, face, 12, 0.086, 0.056, 200, 7000, [(0.0, 0.030, 'FUEL', 0.25), (0.0, -0.030, 'TEMP', 0.5)])
    seats(k, C)
    steering(k, (-0.35, 0.315, 0.900), 24, 0.190, [(12, 0.024), (168, 0.024), (245, 0.018), (295, 0.018)], [(-0.065, -0.075), (0.065, -0.075), (0.090, 0.030), (0.060, 0.050), (-0.060, 0.050), (-0.090, 0.030)], 0.27)
    small_things(k, C)

    # ---- places and the shell
    k.empties.update(exit_L=(-1.30, -0.25, 0.05), exit_R=(1.30, -0.25, 0.05), light_front=(0, 9.0, 1.0), engine=(0, 1.45, 0.72), fuel=(0.15, -1.00, 0.34))
    coarse = [(-1.76, 0.30), (-1.56, 0.30), (-1.49, 0.50), (-1.2375, 0.612), (-0.98, 0.50), (-0.91, 0.253), (0.91, 0.253), (0.98, 0.50), (1.2375, 0.612), (1.49, 0.50), (1.56, 0.26), (1.85, 0.26), (1.93, 0.50), (1.90, 0.725), (1.75, 0.795), (1.20, 0.877),
              (0.83, 0.906), (0.775, 0.925), (0.355, 1.323), (-0.20, 1.354), (-0.66, 1.354), (-1.33, 1.313), (-1.70, 0.906), (-1.78, 0.70)]
    thin = lambda p: [p[i] for i in range(0, len(p), 2)]
    shell(k, S, coarse, [(bonnet, full(vb), (), up), (roof, full(vr), (), up), (hatch, full(vt), [thin(hole)], behind), (nose, full(vn), (), fore)], [thin(win_f), thin(win_r)], ((-0.74, -1.70, 0.21), (0.74, 1.80, 0.25)))
    return k
