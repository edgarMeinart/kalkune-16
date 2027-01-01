"""The rolling stock of the track gang, 2011. The rails belong to the tile.
In the frame of a car, a goes along the track, b across it. The rail head is 0.23 m over the ground.
"""
import math

from detail_brick import Frame, quad, hexa, obox, bar, drum, rail, tone, grey, h01, ST, RUST, SHEET, CONCRETE

STEEL, WOOD, LIGHT = ST + 'metal', ST + 'wood', ST + 'lamp'
IRON, BLACK, EDGE, OXIDE = '#393735', '#201f1d', '#81827a', '#84452a'
YELLOW, GLASS, WARM = '#dc952d', '#25383e', '#ffdb91'


def _box(sh, fr, a0, a1, b0, b1, lo, hi, colour, mat=STEEL, skip=''):
    """The same paint fades at a different rate on each plate."""
    k = 0.76 + 0.32 * h01(*fr.o, a0, b0, lo, colour)
    obox(sh, fr, a0, a1, b0, b1, lo, hi, mat, tone(mat, colour, k), skip)


def _line(sh, fr, p, q, r, colour=IRON, n=5, mat=STEEL):
    sh.rod(fr.P(*p), fr.P(*q), r, mat, tone(mat, colour), n)


def _axis(fr, a, b, da, db):
    return Frame(*fr.xz(a, b), *fr.dir(da, db)[::2], fr.y)


def _way(kit, fr, run, top, width, steps=0):
    """From the ground at a = 0 to a deck at a = run. Only the smooth slope carries the player."""
    w, de = width / 2, kit.deco
    c = [fr.P(a, b, y + d) for d in (-0.045, 0) for a, b, y in ((0, -w, 0), (run, -w, top), (run, w, top), (0, w, 0))]
    hexa(kit.col, c, CONCRETE, grey(1))
    if steps:
        for i in range(steps):
            y = top * (i + 1) / steps
            _box(de, fr, i * run / steps, (i + 1) * run / steps, -w, w, y - 0.04, y, EDGE, skip='1' if i == steps - 1 else '')
        for s in (-1, 1):
            b = s * (w - 0.022)
            bar(de, fr.P(0, b, 0.015), fr.P(run, b, top - 0.045), fr.dir(0, 1), 0.055, 0.17, STEEL, tone(STEEL, IRON))
    else:
        for i in range(5):
            b = (i - 2) * width / 5
            bar(de, fr.P(0, b, -0.035), fr.P(run, b, top - 0.035), fr.dir(0, 1), width / 5 - 0.009, 0.08,
                WOOD, tone(WOOD, '#a48157', 0.7 + 0.35 * h01(i, run)))
        for i in range(1, 9):
            x, y = run * i / 9, top * i / 9 + 0.02
            bar(de, fr.P(x, -w + 0.03, y), fr.P(x, w - 0.03, y), fr.dir(1, 0), 0.07, 0.043, WOOD, tone(WOOD, '#604734'))


def _chassis(kit, fr, end, pivot, floor, triple=False):
    """The centre sill, two bogies and the jaws of the SA-3. The lower chord of each side frame holds the spring pack."""
    so, de = kit.solid, kit.deco
    r = 0.525 if triple else 0.475
    y = 0.23 + r
    _box(so, fr, -end + 0.1, end - 0.1, -0.32, 0.32, 1.01, floor - 0.08, IRON)
    for s in (-1, 1):
        f = _axis(fr, 0, 0, s, 0)
        _box(so, f, end - 0.19, end + 0.01, -1.32, 1.32, 0.96, floor - 0.11, '#493830')
        _box(so, f, end - 0.04, end + 0.46, -0.115, 0.115, 1.075, 1.255, BLACK)
        _box(so, f, end + 0.34, end + 0.53, -0.21, 0.18, 1.02, 1.31, IRON)
        _box(de, f, end + 0.48, end + 0.60, -0.17, -0.02, 1.05, 1.28, '#59514a')
        _line(de, f, (end, 0.5, 1.12), (end + 0.26, 0.36, 0.67), 0.039, BLACK, 4)
        _line(de, f, (end + 0.25, 0.37, 0.69), (end + 0.38, 0.11, 0.61), 0.043, IRON, 4)
        span = 1.45 if triple else 0.925
        axles = (-span, 0, span) if triple else (-span, span)
        _box(so, f, pivot - 0.25, pivot + 0.25, -1.08, 1.08, 0.81, 1.13, BLACK)
        for x in axles:
            a = pivot + x
            _box(de, f, a - 0.085, a + 0.085, -1.04, 1.04, y - 0.085, y + 0.085, IRON, skip='02')
            for d in (-1, 1):
                _line(so, f, (a, d * 0.71, y), (a, d * 0.87, y), r, '#4d4741', 12 if triple else 8)
                _box(de, f, a - 0.155, a + 0.155, d * 0.92, d * 1.205, y - 0.14, y + 0.16, '#49433d')
        for d in (-1, 1):
            _box(so, f, pivot - span - 0.21, pivot + span + 0.21, d * 0.96, d * 1.155, y + 0.09, y + 0.32, IRON)
            for x in ((-span / 2, span / 2) if triple else (0,)):
                a = pivot + x
                hexa(de, [f.P(a + i * w, d * b, h) for w, h in ((0.38, 0.43), (span / len(axles) + (0.22 if triple else 0.36), 0.63))
                          for i, b in ((-1, 0.97), (1, 0.97), (1, 1.15), (-1, 1.15))], STEEL, tone(STEEL, IRON))
                for u in (-0.19, 0, 0.19):
                    drum(de, f, a + u, d * 1.105, 0.083, 0.083, 0.60, y + 0.12, STEEL, tone(STEEL, '#635145'), 5)
                for h in (0.67, 0.745):
                    _box(de, f, a - 0.25, a + 0.25, d * 1.16, d * 1.198, h, h + 0.026, BLACK)


def _sleeper(sh, fr, a, h, wood=False, resting=False):
    mat = WOOD if wood else CONCRETE
    k = h01('tie', a, h, *fr.o)
    tint = tone(WOOD, '#5e4937', 0.65 + k * 0.5) if wood else grey(0.57 + k * 0.28, k)
    hexa(sh, [fr.P(a + i * w, b, h + y) for w, y in ((0.14, 0), (0.115 if wood else 0.093, 0.19))
              for i, b in ((-1, -1.35), (1, -1.35), (1, 1.35), (-1, 1.35))], mat, tint, 'y' if resting else '')


def track_panel(kit, fr, a0=-6.25, a1=6.25, h=0.0, sleepers='concrete'):
    """A length of track. Leave the underside on the ties that can be seen from below."""
    n = max(1, round((a1 - a0) / 0.55))
    for i in range(n):
        _sleeper(kit.solid, fr, (a0 + a1) / 2 + (i - (n - 1) / 2) * 0.55, h, sleepers == 'wood', h == 0)
    for b in (-0.79, 0.79):
        for w, lo, hi, paint in ((0.075, 0.18, 0.215, IRON), (0.018, 0.215, 0.325, OXIDE), (0.038, 0.325, 0.37, EDGE)):
            _box(kit.solid, fr, a0, a1, b - w, b + w, h + lo, h + hi, paint, skip='yY' if w == 0.018 else '')

def _crate(kit, fr, a, b, y, w, d, h):
    """A packing case with two bands and a brace on each long face."""
    x0, x1 = a - w / 2, a + w / 2
    _box(kit.solid, fr, x0, x1, b - d / 2, b + d / 2, y, y + h, '#a37c50', WOOD, 'y')
    for s in (-1, 1):
        x, z = a + s * (w / 2 - 0.1), b + s * d / 2
        _box(kit.deco, fr, x - 0.04, x + 0.04, b - d / 2 - 0.02, b + d / 2 + 0.02, y + 0.008, y + h + 0.02, '#705439', WOOD)
        bar(kit.deco, fr.P(x0 + 0.145, z, y + 0.06), fr.P(x1 - 0.145, z, y + h - 0.06), fr.dir(0, 1), 0.029, 0.083, WOOD, tone(WOOD, '#bd9b68'))


def _freight(kit, fr):
    for i, a in enumerate((-5.1, -3.2, -1.3)):
        for b in (-0.62, 0.62):
            _crate(kit, fr, a, b, 1.55, 1.75, 1.1, 0.86 if i == 2 else 1.17)
    for a, b in ((0.4, -0.75), (0.4, 0), (0.4, 0.75), (1.12, -0.47), (1.12, 0.35)):
        for r, lo, hi, c in ((0.3, 1.55, 2.43, '#365362' if b else OXIDE), (0.318, 1.74, 1.79, IRON), (0.318, 2.19, 2.24, IRON)):
            drum(kit.solid, fr, a, b, r, r, lo, hi, STEEL, tone(STEEL, c), 10, 'Y' if lo == 1.55 else 'yY')
    for s in (-1, 1):
        _line(kit.solid, fr, (4.1, s * 0.81, 2.54), (4.1, s * 0.93, 2.54), 1.0, '#ab804c', 16, WOOD)
        _line(kit.deco, fr, (4.1, s * 0.92, 2.54), (4.1, s * 0.985, 2.54), 0.25, IRON, 8)
        _box(kit.solid, fr, 4.1 + s * 0.39, 4.1 + s * 0.62, -1.12, 1.12, 1.55, 1.71, '#674939', WOOD, 'y')
    _line(kit.solid, fr, (4.1, -0.83, 2.54), (4.1, 0.83, 2.54), 0.78, BLACK, 12)


def flatcar(kit, fr, load=None):
    """The side boards hang on their lower hinges. On the last stack half the ties are gone."""
    so, de = kit.solid, kit.deco
    _chassis(kit, fr, 6.7, 4.86, 1.55)
    _box(so, fr, -6.7, 6.7, -1.385, 1.385, 1.29, 1.46, IRON)
    for i in range(12):
        b = -1.38 + i * 0.23
        _box(so, fr, -6.69, 6.69, b, b + 0.224, 1.45, 1.55, '#90714d', WOOD, 'y')
    for s in (-1, 1):
        hexa(so, [fr.P(i * x, s * b, h) for x, h in ((2.65, 0.77), (4.24, 1.31))
                  for i, b in ((-1, 1.13), (1, 1.13), (1, 1.29), (-1, 1.29))], STEEL, tone(STEEL, '#493b34'), 'Y')
        _box(so, fr, s * 6.48, s * 6.68, -1.37, 1.37, 1.54, 2.05, OXIDE)
        for i in range(6):
            a = (i - 3) * 2.16
            up = h01('fold', *fr.o, i, s) > 0.43
            lo, hi = (1.53, 2.03) if up else (1.01, 1.51)
            _box(so, fr, a + 0.016, a + 2.144, s * 1.368, s * 1.435, lo, hi, '#803c2b', SHEET)
            _box(de, fr, a + 0.01, a + 2.15, s * 1.42, s * 1.46, hi - 0.052, hi + 0.009, '#532f24')
            for x in (a + 0.17, a + 1.99):
                _box(de, fr, x - 0.055, x + 0.055, s * 1.36, s * 1.484, 1.255, 1.585, IRON)
    _line(de, fr, (-6.64, -0.8, 1.81), (-6.86, -0.8, 1.81), 0.042)
    for i in range(8):
        def rim(j):
            t = math.pi * j / 4
            return (-6.838, -0.8 + 0.19 * math.cos(t), 1.81 + 0.19 * math.sin(t))
        _line(de, fr, rim(i), rim(i + 1), 0.018, '#be5339', 4)
        if i < 2:
            _line(de, fr, rim(2 * i), rim(2 * i + 4), 0.014, IRON, 4)
    if load == 'sleepers':
        for k in range(4):
            y = 1.55 + k * 0.25
            if k:
                for b in (-0.91, 0.91):
                    _box(so, fr, -6.19, 6.19, b - 0.06, b + 0.06, y - 0.07, y + 0.01, '#906f48', WOOD)
            for i in range(20 if k == 3 else 40):
                _sleeper(so, fr, (i - 19.5) * 0.31, y, resting=k == 0)
    elif load == 'panels':
        for i in range(4):
            track_panel(kit, fr, -6.25, 6.25, 1.54 + i * 0.36)
    elif load == 'boxes':
        _freight(kit, fr)



def _roof(kit, fr, end, width, eave, crown, colour):
    """The curved roof has an inner skin. The two end walls close the arch."""
    so = kit.solid
    def profile(i):
        b = width * i / 5
        return b, crown - (crown - eave) * (i / 5) ** 2

    for j in range(-5, 5):
        edge = (profile(j), profile(j + 1))
        hexa(so, [fr.P(a, b, y + t) for t in (-0.085, 0) for i, a in ((0, -end), (0, end), (1, end), (1, -end))
                  for b, y in (edge[i],)], STEEL, tone(STEEL, colour, 0.8 + 0.2 * h01(j)), ('0' if j > -5 else '') + ('2' if j < 4 else ''))
        for s in (-1, 1):
            hexa(so, [fr.P(s * x, edge[i][0] * 0.965, edge[i][1] - 0.06 if top else eave - 0.13)
                      for top in (0, 1) for i, x in ((0, end - 0.135), (0, end - 0.064), (1, end - 0.064), (1, end - 0.135))],
                 STEEL, tone(STEEL, colour), 'yY' + ('0' if j > -5 else '') + ('2' if j < 4 else ''))


def _floor(kit, fr, end, width, h, planks=False):
    _box(kit.solid, fr, -end, end, -width, width, h - 0.23, h - 0.06 if planks else h, '#453a32')
    if planks:
        for i in range(12):
            b = (i - 6) * width / 6
            _box(kit.solid, fr, -end + 0.006, end - 0.006, b, b + width / 6 - 0.005, h - 0.06, h, '#947556', WOOD, 'y')


def boxcar(kit, fr, open_sides=True, tint='#6b2f22'):
    """11-066. Two loading boards make a passage through the car."""
    so, de = kit.solid, kit.deco
    _chassis(kit, fr, 6.9, 4.86, 1.45)
    _floor(kit, fr, 6.9, 1.38, 1.45, True)
    _roof(kit, fr, 6.95, 1.43, 3.75, 4.45, '#716560')
    for s in (-1, 1):
        _box(so, fr, s * 6.79, s * 6.9, -1.372, 1.372, 1.45, 3.685, tint, SHEET, 'y')
        _box(de, fr, -6.94, 6.94, s * 1.35, s * 1.49, 3.62, 3.735, IRON)
        if open_sides:
            _way(kit, _axis(fr, 0, s * 3.98, 0, -s), 2.6, 1.45, 1.1)
        for d in (-1, 1):
            _box(so, fr, d, d * 6.79, s * 1.31, s * 1.38, 1.45, 3.68, tint, SHEET, 'y1')
            for j in range(8):
                y = 1.46 + j * 0.27
                _box(de, fr, d * 1.013, d * 6.78, s * 1.276, s * 1.32, y, y + 0.263, '#8b6345', WOOD)
            for i in range(6):
                a = d * (1.09 + i * 1.14)
                _box(de, fr, a - 0.052, a + 0.052, s * 1.36, s * 1.434, 1.32, 3.65, '#502e26')
            for x in (2.79, 5.07):
                _box(de, fr, d * (x - 0.38), d * (x + 0.38), s * 1.37, s * 1.432, 2.88, 3.43, IRON)
                _box(de, fr, d * (x - 0.335), d * (x + 0.335), s * 1.411, s * 1.45, 2.93, 3.38, tint)
            x = 1.035 if open_sides else 0
            _box(so, fr, d * x, d * (x + 1.015), s * 1.442, s * 1.513, 1.37, 3.66, tint, SHEET, '' if x else '3')
            for y in (1.55, 2.22, 2.89, 3.47):
                _box(de, fr, d * (x + 0.02), d * (x + 0.99), s * 1.5, s * 1.55, y, y + 0.064, '#563125')
            for a in (d * (x + 0.15), d * 6.54):
                _box(de, fr, a - 0.019, a + 0.019, s * (1.49 if abs(a) < 2 else 1.37), s * 1.581, 1.76, 2.1, EDGE)
    _crate(kit, fr, -4.1, -0.65, 1.45, 1.5, 0.95, 1.15)
    _crate(kit, fr, -5.8, 0.44, 1.45, 1.05, 0.88, 0.84)
    _box(so, fr, 3.47, 5.53, 0.21, 1.15, 1.45, 1.62, '#625e45', WOOD, 'y')
    _box(de, fr, 5, 5.44, 0.32, 1.06, 1.61, 1.75, '#b8af97')
    _line(de, fr, (0, 0, 4.39), (0, 0, 3.92), 0.017)
    drum(de, fr, 0, 0, 0.18, 0.055, 3.83, 3.95, STEEL, tone(STEEL, IRON), 8, 'yY')
    _line(de, fr, (0, 0, 3.76), (0, 0, 3.85), 0.075, WARM, 8, LIGHT)


def gondola(kit, fr, load='ballast'):
    """12-119. The two leaves of the west door fold back against the sides."""
    so, de = kit.solid, kit.deco
    _chassis(kit, fr, 6.35, 4.32, 1.45)
    _floor(kit, fr, 6.35, 1.45, 1.45)
    _way(kit, _axis(fr, -8.97, -0.78, 1, 0), 2.62, 1.45, 1.06)
    green = '#40554a'
    _box(so, fr, 6.24, 6.35, -1.45, 1.45, 1.45, 3.5, green, SHEET, 'y')
    for s in (-1, 1):
        _box(so, fr, -6.35, 6.24, s * 1.36, s * 1.45, 1.45, 3.5, green, SHEET, 'y1')
        _box(so, fr, -6.33, -4.995, s * 1.275, s * 1.38, 1.48, 3.44, '#344237', SHEET)
        _box(de, fr, -6.39, 6.39, s * 1.335, s * 1.536, 3.4, 3.54, '#354536')
        for i in range(9):
            a = (i - 4) * 1.555
            _box(de, fr, a - 0.076, a + 0.076, s * 1.438, s * 1.528, 1.28, 3.45, '#363f34')
            if i < 8:
                _box(de, fr, a + 0.105, a + 1.455, s * 0.12, s * 1.34, 1.428, 1.467, IRON)
                _box(de, fr, a + 0.27, a + 1.29, s * 1.41, s * 1.485, 1.16, 1.36, '#573d2e')
        for y in (1.77, 2.5, 3.22):
            _box(de, fr, -6.27, -5.08, s * 1.24, s * 1.29, y, y + 0.07, IRON)
    if load == 'ballast':
        # The first heap has been shovelled away. The slope at its foot is a way up.
        rows = []
        for i, (a, y) in enumerate(((-4.3, 1.49), (-3, 2.27), (-1.6, 3.11), (-0.3, 2.47), (1.3, 3.36),
                                    (2.7, 2.61), (4.24, 3.28), (5.4, 2.66), (6.26, 2.57))):
            row = []
            for j in range(-4, 5):
                h = max(1.48, y - 0.117 * abs(j) + 0.09 * (h01(i, j) - 0.5))
                row.append(fr.P(a, j * 0.344, h))
            rows.append(row)
        for i, (p, q) in enumerate(zip(rows, rows[1:])):
            for j in range(8):
                for k, tri in enumerate(((p[j], p[j + 1], q[j]), (q[j], p[j + 1], q[j + 1]))):
                    quad(so, tri, CONCRETE, grey(0.26 + 0.26 * h01(i, j, k)))
        # The sides end inside the steel walls. The toe of the heap goes down into the floor.
        for j in range(8):
            quad(so, [rows[0][j + 1], rows[0][j], fr.P(-4.42, j * 0.344, 1.42),
                      fr.P(-4.42, (j + 1) * 0.344, 1.42)], CONCRETE, grey(0.4))



def tank(kit, fr, tint='#77785a'):
    """A tank on two saddles. The dished heads have a narrow painted band at each weld."""
    so, de = kit.solid, kit.deco
    _chassis(kit, fr, 5.84, 3.91, 1.4)
    for s in (-1, 1):
        _box(so, fr, -5.8, 5.8, s * 0.93, s * 1.15, 1.11, 1.39, IRON)
        _box(so, fr, s * 3.33, s * 3.79, -1.17, 1.17, 1.26, 1.685, '#514238')
        for d in (-1, 1):
            _box(so, fr, s * 3.37, s * 3.75, d * 0.89, d * 1.129, 1.67, 1.99, IRON)
    end = [(4.79, 1.5), (4.94, 1.5), (5.18, 1.38), (5.34, 1.02), (5.4, 0.54)]
    rings = []
    for a, r in [(-a, r) for a, r in end[::-1]] + end:
        rings.append([fr.P(a, r * math.cos(j * math.pi / 8), 2.85 + r * math.sin(j * math.pi / 8)) for j in range(16)])
    for i, (p, q) in enumerate(zip(rings, rings[1:])):
        for j in range(16):
            colour = OXIDE if i in (3, 5) else tint
            quad(so, [p[j - 1], q[j - 1], q[j], p[j]], STEEL, tone(STEEL, colour, 0.77 + 0.25 * h01(i, j)))
    for cap in (rings[0], rings[-1][::-1]):
        quad(so, cap, STEEL, tone(STEEL, tint))
    for r, lo, hi, c in ((0.43, 4.21, 4.79, tint), (0.48, 4.78, 4.88, IRON), (0.29, 4.87, 4.94, OXIDE)):
        drum(so, fr, 0, 0, r, r, lo, hi, STEEL, tone(STEEL, c), 10, 'yY')
    _box(so, fr, -1.28, 1.28, 0.38, 1.13, 4.23, 4.35, IRON)
    for a in (-0.31, 0.31):
        for b, y, z, h in ((1.565, 0.86, 1.565, 3.58), (1.565, 3.56, 1.01, 4.35)):
            _line(de, fr, (a, b, y), (a, z, h), 0.034, IRON, 4)
        _box(de, fr, a - 0.04, a + 0.04, 1.08, 1.59, 1.24, 1.31, IRON)
    for i in range(11):
        y = 1.04 + 0.29 * i
        b = 1.565 - max(0, y - 3.57) * 0.704
        _box(de, fr, -0.33, 0.33, b - 0.025, b + 0.025, y, y + 0.037, EDGE)
    rail(kit, fr, [(-1.23, 0.41, 4.35), (1.23, 0.41, 4.35)], h=0.87, posts=3)
    for s in (-1, 1):
        rail(kit, fr, [(s * 1.23, 1.09, 4.35), (s * 0.36, 1.09, 4.35)], h=0.87)


def _vest(de, fr, a, b, y):
    """A safety vest over the rail, with a reflective band below the arms."""
    _box(de, fr, a - 0.17, a + 0.17, b - 0.053, b + 0.053, y, y + 0.39, '#fa6218')
    for s in (-1, 1):
        _box(de, fr, a + s * 0.054, a + s * 0.146, b - 0.045, b + 0.045, y + 0.37, y + 0.56, '#f76a13')
    _box(de, fr, a - 0.176, a + 0.176, b - 0.06, b + 0.06, y + 0.09, y + 0.144, '#dfdbb5')


def motor_trolley(kit, fr):
    """The gang left their vests on the back of the bench and their tools on the floor."""
    so, de = kit.solid, kit.deco
    _box(so, fr, -1.4, 1.4, -1.02, 1.02, 0.61, 0.76, '#835233')
    for a in (-0.89, 0.89):
        _box(so, fr, a - 0.09, a + 0.09, -0.951, 0.951, 0.41, 0.65, IRON)
        for s in (-1, 1):
            _line(so, fr, (a, s * 0.71, 0.47), (a, s * 0.87, 0.47), 0.24, IRON, 8)
    _box(so, fr, -1.06, 0.25, 0.26, 0.85, 0.76, 1.11, '#464337', skip='y')
    _box(so, fr, -1.1, 0.29, 0.22, 0.9, 1.1, 1.18, '#997050', WOOD)
    for a in (-1.04, 0.23):
        _box(de, fr, a - 0.025, a + 0.025, 0.845, 0.895, 1.14, 1.78, IRON)
    _box(de, fr, -1.08, 0.27, 0.855, 0.89, 1.7, 1.76, IRON)
    for a in (-0.81, -0.41, -0.01):
        _vest(de, fr, a, 0.87, 1.22)
    _box(so, fr, 0.53, 1.23, -0.41, 0.41, 0.76, 1.28, '#a44425', skip='y')
    _box(de, fr, 0.56, 1.18, -0.425, -0.397, 0.85, 1.18, BLACK)
    _line(de, fr, (1.1, 0.26, 1.22), (1.1, 0.26, 1.59), 0.053)
    for i in range(2):
        b = -0.47 - i * 0.28
        _box(de, fr, -1.19, 0.22, b - 0.026, b + 0.026, 0.76, 0.817, '#af8852', WOOD, 'y')
        _box(de, fr, 0.15, 0.26, b - 0.115, b + 0.115, 0.76, 0.872, IRON, skip='y')
    _line(de, fr, (-0.94, 0.41, 1.17), (-0.94, 0.41, 1.48), 0.069, '#527166', 6)
    _line(de, fr, (-0.94, 0.41, 1.47), (-0.94, 0.41, 1.55), 0.073, EDGE, 6)



# ----------------------------------------------------------------------------- UK-25/9-18
def _service_stair(kit, fr):
    """A temporary steel stair along the rear arm. The landing turns into the only gap in the top rail."""
    so, de = kit.solid, kit.deco
    _way(kit, _axis(fr, -18.7, 2.37, 1, 0), 9.2, 7.1, 0.7, 40)
    _box(so, fr, -9.5, -8.22, 1.18, 2.76, 6.96, 7.1, IRON)
    for s in (-1, 1):
        b = 2.37 + 0.37 * s
        rail(kit, fr, [(-18.7, b, 0), (-9.5, b, 7.1)], posts=1.35)
        for i in (1, 2, 3):
            a, h = -18.7 + 2.3 * i, 1.775 * i
            _box(so, fr, a - 0.05, a + 0.05, b - 0.05, b + 0.05, -0.15, h - 0.02, '#695649')
            bar(de, fr.P(a, b, h - 0.16), fr.P(a + 2.32, b, 0.15), fr.dir(0, 1), 0.062, 0.071, STEEL, tone(STEEL, OXIDE))
        _box(so, fr, -9.51, -9.41, b - 0.047, b + 0.047, -0.15, 7.01, '#695649')
    for a in (-9.44, -8.29):
        bar(de, fr.P(a, 1.09, 6.01), fr.P(a, 2.69, 7), fr.dir(1, 0), 0.1, 0.12, STEEL, tone(STEEL, YELLOW))
    for p, q in (((-9.46, 2.74), (-8.25, 2.74)), ((-8.25, 2.69), (-8.25, 1.21)), ((-9.48, 1.94), (-9.48, 1.21))):
        rail(kit, fr, [(*p, 7.1), (*q, 7.1)])


def _searchlight(de, fr, a, b, y):
    _line(de, fr, (a - 0.15, b, y), (a + 0.09, b, y), 0.164, IRON, 10)
    _line(de, fr, (a + 0.07, b, y), (a + 0.113, b, y), 0.133, WARM, 10, LIGHT)


def _boom(kit, fr):
    """Two girders with an open web. Each last bay is shallower at the outer end."""
    so, de = kit.solid, kit.deco
    _box(so, fr, -21.95, 21.95, -0.865, 0.865, 6.986, 7.1, '#6d6655')
    for s in (-1, 1):
        b = 1.02 * s
        _box(so, fr, -21.95, 21.95, b - 0.155, b + 0.155, 6.89, 7.1, YELLOW, skip='0' if s > 0 else '2')
        _box(so, fr, -18, 18, b - 0.17, b + 0.17, 5.9, 6.12, '#cb8121')
        _box(de, fr, -17.98, 17.98, b - 0.186, b + 0.186, 5.884, 5.94, '#633c28')
        for i in range(-12, 13):
            a = i * 1.5
            _box(de, fr, a - 0.06, a + 0.06, b - 0.103, b + 0.103, 6.09, 6.92, '#c47c26')
            if i < 12:
                low, high = (6.06, 6.96) if i % 2 else (6.96, 6.06)
                bar(de, fr.P(a, b, low), fr.P(a + 1.5, b, high), fr.dir(0, 1), 0.15 - 0.014 * (i % 2), 0.135, STEEL,
                    tone(STEEL, YELLOW, 0.68 + h01('boom', i, s) * 0.35), '13')
        for d in (-1, 1):
            hexa(so, [fr.P(d * x, b + w, y if top == 0 else 6.91) for top in (0, 1)
                      for x, w, y in ((18, -0.143, 5.91), (21.93, -0.143, 6.48), (21.93, 0.143, 6.48), (18, 0.143, 5.91))],
                 STEEL, tone(STEEL, YELLOW), 'Y3')
            for j in range(5):
                x = 18.39 + 0.742 * j
                bar(de, fr.P(d * x, s * 1.165, 6.03 + j * 0.108), fr.P(d * (x + 0.33), s * 1.165, 6.88),
                    fr.dir(0, 1), 0.034, 0.267, STEEL, tone(STEEL, BLACK))
        for x0, x1 in ([(-21.88, 21.88)] if s < 0 else [(-21.88, -9.54), (-8.18, 21.88)]):
            rail(kit, fr, [(x0, 1.15 * s, 7.1), (x1, 1.15 * s, 7.1)], posts=1.86)
        rail(kit, fr, [(s * 21.88, -1.095, 7.1), (s * 21.88, 1.095, 7.1)])
        f = _axis(fr, 0, 0, s, 0)
        _box(so, f, 21.57, 21.94, -0.92, 0.92, 6.49, 7.01, '#b36b25')
        for z in (-0.62, 0.62):
            _searchlight(de, f, 21.99, z, 6.72)
    for i in range(-11, 12):
        a = i * 1.5 + 0.75
        _box(de, fr, a - 0.065, a + 0.065, -0.96, 0.96, 6.79, 7.015, IRON)
    for i in range(-7, 8):
        b = i * 0.107
        _box(de, fr, -21.9, 21.9, b - 0.017, b + 0.017, 7.084, 7.109, '#423f36')
    _service_stair(kit, fr)


def _hoist(kit, fr, a):
    """One trolley, its two sheaves and the lower cross beam. Clamps close under the rail heads."""
    so, de = kit.solid, kit.deco
    _box(so, fr, a - 0.56, a + 0.56, -1.12, 1.12, 5.54, 5.93, '#b56620')
    _box(so, fr, a - 0.145, a + 0.145, -1.21, 1.21, 3.36, 3.57, YELLOW)
    for s in (-1, 1):
        for d in (-1, 1):
            x = a + d * 0.32
            _line(de, fr, (x, s * 1.1, 5.73), (x, s * 1.18, 5.73), 0.151, IRON, 8)
            _line(de, fr, (x, s * 0.71, 5.59), (a + d * 0.165, s * 0.71, 3.72), 0.024, BLACK, 4)
        _line(de, fr, (a, s * 0.62, 3.708), (a, s * 0.805, 3.708), 0.193, IRON, 10)
        _box(de, fr, a - 0.103, a + 0.103, s * 0.77, s * 0.85, 3.48, 3.82, '#a46020')
        _box(so, fr, a - 0.123, a + 0.123, s * 0.7, s * 0.88, 3.19, 3.41, IRON)


def _plant(kit, fr, s):
    """A pair of portal feet, their diagonal stays and the winch on this side of the deck."""
    so, de = kit.solid, kit.deco
    for d in (-1, 1):
        a = d * 5.55
        _box(so, fr, a - 0.34, a + 0.34, s * 1.25, s * 1.53, 1.5, 6.08, YELLOW, skip='y')
        _box(so, fr, a - 0.53, a + 0.53, s * 1.21, s * 1.59, 1.49, 1.77, '#925022')
        _box(de, fr, a - 0.194, a + 0.194, s * 1.514, s * 1.555, 1.75, 5.79, '#ae621d')
        bar(so, fr.P(a, s * 1.36, 4.25), fr.P(a - 1.9 * d, s * 1.36, 1.54), fr.dir(0, 1), 0.2, 0.24, STEEL, tone(STEEL, '#bc7623'))
        bar(so, fr.P(a, s * 1.39, 4.83), fr.P(a, s * 0.78, 5.74), fr.dir(1, 0), 0.32, 0.24, STEEL, tone(STEEL, YELLOW))
    _box(so, fr, -3.48, 0.24, s * 0.72, s * 1.43, 1.5, 2.29, '#b36f23', skip='y')
    _box(so, fr, -3.52, 0.28, s * 0.7, s * 1.46, 2.26, 2.36, '#67493a')
    for i in range(4):
        x = -3.35 + i * 0.886
        _box(de, fr, x, x + 0.8, s * 1.42, s * 1.455, 1.59, 2.21, YELLOW)
        for j in range(4):
            h = 1.68 + j * 0.115
            _box(de, fr, x + 0.09, x + 0.71, s * 1.445, s * 1.472, h, h + 0.043, IRON)
    _box(so, fr, 0.53, 3.3, s * 0.78, s * 1.41, 1.5, 1.86, '#a55a24', skip='y')
    _line(so, fr, (0.89, s * 1.083, 2.094), (2.91, s * 1.083, 2.094), 0.274, IRON, 12)
    for a in (0.93, 1.89, 2.89):
        _line(de, fr, (a - 0.07, s * 1.083, 2.094), (a + 0.07, s * 1.083, 2.094), 0.348, '#b16d28', 12)
    for x in (-5.78, -5.32):
        _box(de, fr, x - 0.022, x + 0.022, s * 1.52, s * 1.72, 1.69, 6.02, IRON)
    for j in range(14):
        y = 1.86 + j * 0.304
        _box(de, fr, -5.79, -5.31, s * 1.695, s * 1.742, y, y + 0.036, EDGE)


def uk25(kit, fr):
    """UK-25/9-18. The first panel hangs clear of the front buffer beam."""
    so, de = kit.solid, kit.deco
    _chassis(kit, fr, 8.1, 5.4, 1.5, True)
    _floor(kit, fr, 8.1, 1.45, 1.5)
    for s in (-1, 1):
        _plant(kit, fr, s)
        _box(so, fr, -8.09, 8.09, s * 1.4, s * 1.47, 1.21, 1.48, '#b66b23')
        _way(kit, _axis(fr, -7.5, s * 3.54, 0, -s), 2.09, 1.5, 0.9, 9)
        a = s * 5.55
        _box(so, fr, a - 0.46, a + 0.46, -1.58, 1.58, 5.52, 5.98, '#ca7b21')
    # The cab hangs outside the right leg. The return window on each end looks along the track.
    _box(so, fr, 4.56, 6.54, -2.57, -1.48, 2.6, 4.83, '#d58a26')
    _box(so, fr, 4.47, 6.63, -2.65, -1.45, 4.78, 4.94, '#674a35')
    for s in (-1, 1):
        a = 5.55 + s * 0.99
        _box(de, fr, a - 0.025, a + 0.025, -2.48, -1.64, 3.39, 4.64, GLASS)
        _box(de, fr, 5.55 + s * 0.052, 5.55 + s * 0.87, -2.599, -2.55, 3.42, 4.65, GLASS)
        _box(so, fr, a - 0.035, a + 0.035, -1.96, -1.36, 4.9, 5.98, YELLOW)
    _searchlight(de, fr, 6.61, -2.13, 3.08)
    _boom(kit, fr)
    for a in (11, 19):
        _hoist(kit, fr, a)
    track_panel(kit, fr, 8.75, 21.25, 2.9)


def _windows(kit, fr, s, wall, paint, broken, dark):
    """One side of the coach: plates round 9 windows. Some have light, one is open, one has a board."""
    so, de = kit.solid, kit.deco
    b0, b1, lo, top, sill, head = s * 1.47, s * 1.545, 1.35, 3.86, 2.26, 3.14
    at = [-8.4 + 2.1 * i for i in range(9)]
    cuts = [(a - 0.5, a + 0.5, sill, head) for a in at]
    if s > 0:
        cuts = [(-11.15, -10.35, lo, 3.32), *cuts, (10.35, 11.15, lo, 3.32)]
    a = -11.8
    for a0, a1, y0, y1 in [*cuts, (11.8, 11.8, lo, top)]:
        _box(so, fr, a, a0, b0, b1, lo, top, wall, SHEET, 'y')
        if a1 > a0:
            if y0 > lo:
                _box(so, fr, a0, a1, b0, b1, lo, y0, wall, SHEET, 'y')
            _box(so, fr, a0, a1, b0, b1, y1, top, wall, SHEET)
        a = a1
    for a0, a1 in ((-11.79, -11.17), (-10.33, 10.33), (11.17, 11.79)) if s > 0 else ((-11.79, 11.79),):
        for y, h in ((1.99, 0.1), (3.3, 0.05)):
            _box(de, fr, a0, a1, s * 1.53, s * 1.557, y, y + h, paint, skip='')
    for i, a in enumerate(at):
        for q in (a - 0.49, a + 0.45):
            _box(de, fr, q, q + 0.04, s * 1.462, s * 1.566, sill + 0.006, head - 0.006, '#b9b49d')
        if i in broken:                                                      # teeth of glass in the frame
            for q, h in ((-0.36, 0.13), (0.1, 0.2), (0.3, 0.09)):
                hexa(de, [fr.P(a + q + u, s * b, y) for u, y in ((0.0, sill + 0.002), (0.05, sill + h)) for u, b in ((u - 0.08 + u, 1.5), (u + 0.08 - u, 1.5), (u + 0.08 - u, 1.508), (u - 0.08 + u, 1.508))], STEEL, tone(STEEL, '#8fa3a6'))
        elif i in dark:
            _box(so, fr, a - 0.456, a + 0.456, s * 1.5, s * 1.52, sill, head, GLASS, skip='yY')
        elif h01('win', s, i) < 0.3:
            _box(so, fr, a - 0.47, a + 0.47, s * 1.54, s * 1.575, sill - 0.1, head + 0.08, '#8f7a55', WOOD)
        else:
            _box(so, fr, a - 0.456, a + 0.456, s * 1.5, s * 1.52, sill, head, WARM, LIGHT, 'yY')
            _box(de, fr, a - 0.02, a + 0.02, s * 1.49, s * 1.53, sill + 0.004, head - 0.004, '#b9b49d')


def crewcar(kit, fr):
    """The living coach of the gang: a passenger coach that got a stove, bunks and a tool store. One goes in at one end and out
    at the other; the corridor runs along the north side."""
    so, de = kit.solid, kit.deco
    green, paint, lo = '#3d5a40', '#b59a45', 1.35
    _chassis(kit, fr, 11.8, 8.5, lo)
    _floor(kit, fr, 11.8, 1.54, lo)
    _roof(kit, fr, 11.86, 1.6, 3.85, 4.42, '#6f716b')
    for a in (-3.2, 1.0, 4.2):                                                  # the boxes of the batteries and the tools under the floor
        _box(so, fr, a - 0.9 if abs(a) < 2 else a - 0.3, a + 0.9 if abs(a) < 2 else a + 0.3, 0.55, 1.3, 0.55, 1.13, '#2f332f', SHEET)
    for s in (-1, 1):
        _windows(kit, fr, s, green, paint, {2, 6} if s > 0 else {1, 5}, {0, 8} if s > 0 else {3, 7})
        _box(so, fr, s * 11.72, s * 11.79, -1.47, 1.47, lo, 3.73, green, SHEET, 'y')
        for b in (-0.62, 0.42):                                                 # the rubber bellows of the old passage, shut with a board
            _box(de, fr, s * 11.78, s * 11.98, b, b + 0.2, 1.5, 3.5, BLACK)
        _box(de, fr, s * 11.774, s * 11.84, -0.41, 0.41, 1.52, 3.4, '#82704f', WOOD)
        _way(kit, _axis(fr, s * 10.75, 3.53, 0, -1), 1.98, lo, 0.78, 7)
        _box(so, fr, s * 10.322, s * 10.28, 1.57, 2.3, lo + 0.02, 3.28, green, SHEET)      # the door leaf, open against the air
        for d in (-1, 1):
            _line(de, fr, (s * 10.75 + d * 0.46, 1.6, 1.62), (s * 10.75 + d * 0.46, 1.6, 2.75), 0.016, EDGE, 5)
    board = '#a08b62'
    for a in (-9.6, -4.4, 3.4, 9.6):                                            # the cross walls of the rooms; the corridor goes past them
        _box(so, fr, a - 0.025, a + 0.025, -0.475, 1.46, lo, 3.8, board, WOOD, 'y')
    a = -9.575
    for d in (-7.6, -0.6, 7.2):
        end = {-7.6: -4.425, -0.6: 3.375, 7.2: 9.575}[d]
        for a0, a1, y0 in ((a, d - 0.5, lo), (d + 0.5, end, lo), (d - 0.5, d + 0.5, 3.42)):
            _box(so, fr, a0, a1, -0.53, -0.48, y0, 3.8, board, WOOD, 'y' if y0 == lo else '')
        a = end + 0.05
    # the kitchen: the stove, the table with four mugs and the book, two stools
    _box(so, fr, -9.45, -8.8, 0.75, 1.35, lo, 2.1, '#2f2a27', RUST, 'y')
    _box(de, fr, -9.5, -8.75, 0.7, 1.4, 2.09, 2.13, IRON)
    _box(de, fr, -8.82, -8.78, 0.9, 1.2, 1.55, 1.85, '#5b4a40')
    for p, q in (((-9.2, 1.1, 2.12), (-9.2, 1.1, 4.95)), ((-9.2, 1.1, 4.93), (-9.2, 1.1, 5.03))):
        _line(de, fr, p, q, 0.065 if q[2] < 5 else 0.14, '#4b3b33', 8)
    drum(de, fr, -8.98, 0.92, 0.12, 0.08, 2.136, 2.3, STEEL, tone(STEEL, '#4e6a7a'), 9, 'Y')
    _box(so, fr, -6.7, -5.3, 0.72, 1.44, 2.05, 2.1, '#8c7350', WOOD)
    for x in (-6.62, -5.43):
        _box(so, fr, x, x + 0.07, 0.8, 0.87, lo, 2.06, '#6d583c', WOOD, 'yY')
    for i, (x, b) in enumerate(((-6.45, 0.9), (-6.1, 1.2), (-5.75, 0.88), (-5.5, 1.25))):
        drum(de, fr, x, b, 0.038, 0.042, 2.106, 2.19, STEEL, tone(STEEL, ('#dad6c8', '#3c5f78', '#dad6c8', '#8a3527')[i]), 7, 'Y')
    _box(de, fr, -6.2, -5.92, 0.8, 1.0, 2.106, 2.125, '#d9d2bd')
    for x in (-6.5, -5.45):
        drum(so, fr, x, 0.4, 0.16, 0.16, 1.75, 1.8, WOOD, tone(WOOD, '#8c7350'), 8, 'yY')
        for i in range(3):
            _line(de, fr, (x + 0.1 * math.cos(2.1 * i), 0.4 + 0.1 * math.sin(2.1 * i), 1.76), (x + 0.15 * math.cos(2.1 * i), 0.4 + 0.15 * math.sin(2.1 * i), lo), 0.016, '#6d583c', 4, WOOD)
    # the bunks: two frames of two berths; three blankets are folded, one is thrown back: he got up last
    for n, x in enumerate((-4.3, 1.45)):
        for j in (0, 1):
            y = 1.82 + 0.92 * j
            _box(so, fr, x, x + 1.9, 0.7, 1.44, y - 0.06, y, '#7c6546', WOOD)
            _box(de, fr, x + 0.02, x + 1.88, 0.73, 1.43, y - 0.005, y + 0.1, '#c8bfa6')
            _box(de, fr, x + 0.06, x + 0.42, 0.8, 1.38, y + 0.095, y + 0.2, '#e0dccf')
            if n + 2 * j == 3:
                hexa(de, [fr.P(x + u, b, h) for h in (y + 0.09, y + 0.24) for u, b in ((0.9, 0.62), (1.84, 0.7), (1.84, 1.2), (1.1, 1.41))], STEEL, tone(STEEL, '#56624f'))
            else:
                _box(de, fr, x + 1.3, x + 1.84, 0.78, 1.36, y + 0.095, y + 0.23, ('#56624f', '#7a4236', '#4b5870')[n + j])
        for x1 in (x - 0.01, x + 1.86):
            _box(so, fr, x1, x1 + 0.055, 0.665, 0.72, lo, 3.1, '#6d583c', WOOD, 'y')
    _box(so, fr, -1.4, -0.3, 0.95, 1.43, 1.86, 1.91, '#8c7350', WOOD)
    _box(so, fr, -1.35, -0.35, 1.05, 1.4, lo, 1.865, '#6d583c', WOOD, 'yY')
    for i, x in enumerate((-2.1, 0.4, 0.95)):                                    # the jackets on their hooks
        _box(de, fr, x - 0.2, x + 0.2, 1.37, 1.455, 1.62, 2.2, ('#3a4450', '#4a3f33', '#3a4450')[i])
    # the tool store
    for y in (1.75, 2.15):
        _box(so, fr, 3.49, 5.91, 0.985, 1.45, y, y + 0.045, '#8c7350', WOOD)
    for x in (3.5, 5.85):
        _box(so, fr, x, x + 0.05, 0.94, 0.99, lo, 2.3, '#6d583c', WOOD, 'y')
    for i, x in enumerate((3.75, 4.2, 4.75, 5.4)):                                # jacks, a lantern, a box of bolts
        drum(de, fr, x, 1.2, 0.075, 0.06, 1.8, 2.08, STEEL, tone(STEEL, ('#8a3527', '#8a3527', '#3b4348', '#c7a13a')[i]), 8, 'Y')
        _box(de, fr, x - 0.13, x + 0.13, 1.06, 1.34, 2.2, 2.3 + 0.1 * h01('tool', i), ('#5b5f55', '#6b4a38')[i % 2])
    for i in range(6):                                                           # the crowbars and the sleeper tongs in the corner
        _line(de, fr, (8.5 + 0.13 * i, 0.95, lo), (8.56 + 0.13 * i, 1.44, lo + 1.35 + 0.15 * (i % 3)), 0.016, ('#6b4a38', '#4b4f4f')[i % 2], 5)
    for a in (6.2, 9.1):
        _vest(de, fr, a, 1.4, 1.75)
    for a, b in ((-9.0, 0.1), (-6.0, 0.3), (-0.6, 0.3), (5.2, 0.3), (-10.7, 0.1), (10.7, 0.1), (-3.5, -0.95), (4.0, -0.95)):      # bare bulbs on a flex
        _line(de, fr, (a, b, 3.68), (a, b, 4.16 if b < -0.5 else 4.3), 0.008, BLACK, 3)
        drum(de, fr, a, b, 0.03, 0.055, 3.57, 3.69, LIGHT, (1.0, 0.86, 0.58), 7, 'yY')
