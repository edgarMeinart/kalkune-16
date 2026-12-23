"""Kalkūnes iela 18, the second house of the game. build_k16.py loads this file and calls it.

Sources (data/k18/): plan.json (walls and doors of the sheets AR-2, AR-3, AR-4, made by tools/extract_k18.py),
AGENT.md (the task of the owner), docs/AR6.pdf (levels), model/basement.csv (store room numbers),
osm_buildings.json (the place of the house).

Sheet coordinates (metres): +X from axis 1 to axis 6, +Y from axis A to axis J, origin at 1/A. The street doors of
the long blocks B1..B4 are on the side of the smaller Y, the loggias on the side of the larger Y; the wing B5 is at
X 0..13, Y 10.7..27.9 and its street doors look to -X. Levels are those of sheet AR-6 (0.00 is below the 1st floor).

Place (build decision, AGENTS.md): OpenStreetMap gives house 18 at a right angle to house 16, behind its section D.
Blender X = sheet Y + AX, Blender Y = -(sheet X + BZ), Blender Z = sheet level + DZ. In the game: x = sheet Y + AX,
z = sheet X + BZ.

Run alone for a check without house 16:
  blender -b -P blender/build_k18.py -- DIR     writes DIR/k18.glb, DIR/k18_meta.json and check renders
"""
import bisect, csv, json, math, os
from collections import defaultdict, deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K18 = os.path.join(ROOT, 'data', 'k18')
PLAN = json.load(open(os.path.join(K18, 'plan.json'), encoding='utf-8'))
BLOCKS = PLAN['blocks']
LONG = ('B1', 'B2', 'B3', 'B4')

AX, BZ = 83.0, -2.2          # place of the sheet origin (OpenStreetMap footprints of the houses 16 and 18)
# Game height of the level 0.00 of sheet AR-6. build_k16.py sets it from the ground of the laser scan
# (build_site.py `levels`): the ground at the pads of the 5 porches is the ground of sheet AR-6 (-0.75). This value is
# for a check build without house 16 only.
DZ = -0.21

# levels of sheet AR-6
GROUND, BASE, ENTRY = -0.75, -2.18, -0.45
FLOOR = {'F1': 0.31, 'F2': 3.07, 'F3': 5.90}
CEIL = {'B1': 0.09, 'F1': 2.86, 'F2': 5.65, 'F3': 8.54}
MID = {'F1': 1.69, 'F2': 4.485}      # the landings between the floors
ROOF, PARAPET, RAIL = 8.90, 9.10, 10.10
LEVELS = ['B1', 'F1', 'F2', 'F3']
LEVEL_Z = {'B1': BASE, **FLOOR}
SHEET = {'B1': 'B0', 'F1': 'F1', 'F2': 'F2', 'F3': 'F2'}    # the 3rd floor has no sheet: it repeats the 2nd floor
SILL, HEAD, DOOR_H = 0.85, 2.15, 2.05

# 'USER_312': the layout that the owner asked for (AGENT.md, section 5): on each landing 3 rooms on the left, 1 room
# straight ahead, 2 rooms on the right. 'ARCHIVE': the walls and doors of the sheets as they are (2 flats on each
# landing of a long block, 4 in the wing), with room names found by rule.
LAYOUT = 'USER_312'

# name: (texture key or hex colour, uv tile (m), roughness, metallic, normal key, alpha), as MATDEF in build_k16.py
MATDEF = {
    'k18_brick': ('brick', (2.0, 2.0), 0.88, 0, 'brick_n', None),            # red-brown brick of the ends and piers
    'k18_panel': ('stone', (1.35, 1.35), 0.92, 0, 'stone_n', None),          # grey bands of crushed stone
    'k18_infill': ('paint', (2.0, 2.0), 0.85, 0, 'paint_n', None),           # pale pink-beige fields at the windows
    'k18_shield': ('k18_shield', (1.0, 1.1), 0.85, 0, None, None),           # light screens of the loggias
    'k18_door': ('door_planks', (2.6, 2.6), 0.6, 0, 'door_planks_n', None),  # dark brown street doors
    'k18_gutter': ('#77848a', None, 0.5, 0.6, None, None),
    'k18_frame_green': ('#657a6b', None, 0.7, 0, None, None),
    'k18_recess': ('#484943', None, 0.95, 0, None, None),
    # the paint of the stair halls; build() sets the height of v = 0 (the 1st floor) after SITE.levels set DZ
    'k18_stairpaint': ('stairpaint', (4.0, 2.8), 0.7, 0, 'stairpaint_n', None),
}
# the mean colours of the photos (AGENT.md, section 7) on the textures of house 16: TINT of build_k16.py
TINT = {
    'k18_brick': ('brick', '#914934'),
    'k18_panel': ('stone', '#93928b'),
    'k18_door': ('door_planks', '#503833'),
    'k18_infill': ('paint', ('#b6a699', '#c8b8ac')),
}


def textures(k, T):
    """Colours of the photos (AGENT.md, section 7: brick #914934, panel #93928B, infill #BFAFA3, screen #C6C3B7,
    door #503833). The photos are not in the package: the brick, panel, door and infill use the textures of house 16
    with these mean colours (TINT); the loggia screens have their own texture."""
    np = k.np
    S = 512
    yy, xx = np.mgrid[0:S, 0:S]
    sh = k.colorize(k.fbm(S, S, 3, 5, seed='k18_shield:0'), k.rgb('#bdbaae'), k.rgb('#cfccc0'))
    # Thin dirt runs and unequal fading in the old concrete panels. This is
    # generated independently of the owner's photographs and remains tileable.
    noise = k.fbm(S, S, 6, 4, seed='k18_shield:weather')
    rng = np.random.default_rng(18016)
    streak = np.zeros(S)
    for _ in range(24):
        x = rng.uniform(0, S)
        width = rng.uniform(1.5, 8.0)
        dx = np.minimum(np.abs(np.arange(S) - x), S - np.abs(np.arange(S) - x))
        streak += rng.uniform(0.012, 0.055) * np.exp(-0.5 * (dx / width) ** 2)
    wet = 0.96 - np.clip(streak[None, :] * (0.32 + 0.68 * yy / (S - 1)), 0, 0.17)
    wet *= 0.95 + 0.1 * noise
    sh *= wet[:, :, None]
    sh[(xx < 5) | (xx > S - 6)] *= 0.82        # fine joints in the facing
    T['k18_shield'] = k.save_image('k18_shield', sh)


# ----------------------------------------------------------------------------- frames

def plan_of(c):
    """Blender world -> sheet coordinates."""
    return (-c[1] - BZ, c[0] - AX, c[2] - DZ)


def plan_dir(n):
    return (-n[1], n[0])


class Frame:
    """Local (u, v, level) -> Blender world, with the interface of Tr in build_k16.py. `pl` maps local to sheet
    coordinates (a turn by a multiple of 90 degrees and a shift); without it the frame is the sheet."""

    def __init__(self, k, pl=None):
        self.k = k
        self.pl = pl or (lambda u, v: (u, v))

    def P(self, u, v, z):
        x, y = self.pl(u, v)
        return (y + AX, -(x + BZ), z + DZ)

    def V(self, v):
        (x0, y0), (x1, y1) = self.pl(0, 0), self.pl(v[0], v[1])
        return (y1 - y0, -(x1 - x0), v[2])

    def box(self, g, u0, u1, v0, v1, z0, z1, mat, **kw):
        a, b = self.P(u0, v0, z0), self.P(u1, v1, z1)
        self.k.box(g, min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1]), min(a[2], b[2]), max(a[2], b[2]), mat, **kw)

    def hexa(self, g, corners, mat):
        self.k.hexa(g, [self.P(*p) for p in corners], mat)

    def beam(self, g, p0, p1, w, h, mat):
        self.k.beam(g, self.P(*p0), self.P(*p1), w, h, mat)

    def poly(self, g, pts, mat, nh=None, uv=None):
        g.poly([self.P(*p) for p in pts], mat, None if nh is None else self.V(nh), uv)


class Stair:
    """The stair hall of one block. Local `a` goes from the left wall to the right wall for a person who walks in,
    local `d` goes into the house; d = 0 is the entrance facade (BLOCKS[...]['front'])."""

    def __init__(self, name):
        b = BLOCKS[name]
        self.name, self.long = name, name in LONG
        self.left, self.front = b['stair'][0], b['front']
        self.W = abs(b['stair'][1] - b['stair'][0])
        self.land = b['land'] - b['front']
        self.pL = round(0.408 * self.W, 3)     # the partition between the two street doors (sheet AR-3)
        self.pR = self.pL + 0.10
        self.rb = self.pR + 0.20               # left edge of the right flight

    def pl(self, a, d):
        return (self.left + a, self.front + d) if self.long else (self.front + d, self.left - a)

    def rect(self, a0, a1, d0, d1):
        (x0, y0), (x1, y1) = self.pl(a0, d0), self.pl(a1, d1)
        return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))

    def local_dir(self, n):
        """Sheet direction -> (a, d)."""
        return (n[0], n[1]) if self.long else (-n[1], n[0])


STAIRS = {n: Stair(n) for n in BLOCKS}
D_WALL0, D_WALL1 = -1.05, -0.80     # the wall with the street doors
D_MID, D_MAIN = 0.30, 2.83          # edges of the mid landing and of the floor landing
SIDE = 0.386                        # walls of the part of a stair hall that stands out of the facade


def boxes_of(name):
    b = BLOCKS[name]
    return [tuple(q) for q in b['boxes']] if 'boxes' in b else [(b['x'][0], b['y'][0], b['x'][1], b['y'][1])]


FOOTPRINT = [q for n in BLOCKS for q in boxes_of(n)]


WING = (13.2, 10.5)                 # the wing B5: sheet x below, sheet y above
ROWS = (28.5, 45.1, 61.1)           # sheet x between the long blocks B1 | B2 | B3 | B4


def block_at(x, y):
    if x < WING[0] and y > WING[1]:
        return 'B5'
    return 'B1' if x < ROWS[0] else 'B2' if x < ROWS[1] else 'B3' if x < ROWS[2] else 'B4'


def stair_void(name, d0=-1.3):
    st = STAIRS[name]
    return st.rect(0.0, st.W, d0 if st.long else -1.06, st.land)


# ----------------------------------------------------------------------------- loggias

def _loggias():
    out = []
    bays = PLAN['levels']['F1']['bays']
    for name in LONG:
        b, by = BLOCKS[name], [tuple(q) for q in bays[name]]
        out.append(dict(block=name, axis=0, wall=b['rear'], out=1, depth=b['loggia'] - b['rear'], bays=by,
                        lo=b['x'][0] if name == 'B1' else by[0][0] - 0.183, hi=b['x'][1] if name == 'B4' else by[-1][1] + 0.147))
    # the wing (sheet AR-3): 4 bays on the end, 2 on each side
    out.append(dict(block='B5', axis=0, wall=27.870, out=1, depth=1.201, lo=0.128, hi=12.992,
                    bays=[(0.42, 3.27), (3.58, 6.42), (6.70, 9.55), (9.86, 12.70)]))
    out.append(dict(block='B5', axis=1, wall=2.191, out=-1, depth=1.201, lo=10.936, hi=17.373, bays=[(11.23, 14.08), (14.52, 17.36)]))
    out.append(dict(block='B5', axis=1, wall=11.259, out=1, depth=1.064, lo=10.936, hi=17.373, bays=[(11.23, 14.08), (14.37, 17.22)]))
    return out


def lrect(lg, u0, u1, d0, d1):
    """Sheet rectangle of a piece of a loggia: u along the wall, d out of the wall."""
    w0, w1 = sorted((lg['wall'] + lg['out'] * d0, lg['wall'] + lg['out'] * d1))
    return (u0, w0, u1, w1) if lg['axis'] == 0 else (w0, u0, w1, u1)


LOGGIAS = _loggias()
BAY_RECTS = [lrect(lg, u0, u1, 0, lg['depth']) for lg in LOGGIAS for u0, u1 in lg['bays']]
# the corner between B1 and the wing is closed (sheet AR-3)
CONNECTOR = (11.26, 10.44, 12.726, 10.94)


def roof_rects():
    out = list(FOOTPRINT) + [CONNECTOR]
    out += [STAIRS[n].rect(-SIDE, STAIRS[n].W + SIDE, -1.2, 0.0) for n in LONG]
    out += [lrect(lg, lg['lo'], lg['hi'], 0, lg['depth'] + 0.06) for lg in LOGGIAS]
    return out


# ----------------------------------------------------------------------------- facade materials

BAND = '*band'


def facade_at(x, y, z, n):
    """Material of an outer face at a sheet point, for the look of the photos: a grey plinth; the entrance facades of
    the long blocks have bands (crushed stone between the floors, pale fields at the windows); the walls behind the
    loggias are pale; all other walls are brick."""
    if z < FLOOR['F1'] - 0.005:
        return 'plinth'
    if any(r[0] - 0.03 <= x <= r[2] + 0.03 and r[1] - 0.03 <= y <= r[3] + 0.03 for r in BAY_RECTS):
        return 'k18_infill'
    # A merged lintel or sill can span several openings, with its midpoint
    # directly behind a pier. Classify that plane by the full recessed wall
    # run. The projecting brick piers themselves are built in build_loggias.
    if n[1] > 0.5 and any(lg['axis'] == 0 and abs(y - lg['wall']) < 0.003
                          and lg['lo'] <= x <= lg['hi'] for lg in LOGGIAS):
        return 'k18_infill'
    if n[1] < -0.5:
        for name in LONG:
            b = BLOCKS[name]
            if abs(y - b['front']) < 0.03 and b['x'][0] - 0.01 <= x <= b['x'][1] + 0.01 and not b['stair'][0] - 0.45 < x < b['stair'][1] + 0.45:
                return BAND
    return 'k18_brick'


def bands(mat, z0, z1):
    if mat != BAND:
        return [(z0, z1, mat)]
    cuts = sorted({z0, z1, *[v for f in FLOOR.values() for v in (f + SILL, f + HEAD) if z0 < v < z1]})
    return [(a, b, 'k18_infill' if any(f + SILL - 1e-3 <= (a + b) / 2 <= f + HEAD + 1e-3 for f in FLOOR.values()) else 'k18_panel')
            for a, b in zip(cuts, cuts[1:])]


def outer_mat(kk, c, n):
    """Material callback of a box of the envelope: flashing on top, else the facade."""
    if abs(n[2]) > 0.5:
        return 'flashing' if n[2] > 0 else 'concrete'
    x, y, z = plan_of(c)
    m = facade_at(x, y, z, plan_dir(n))
    return 'k18_panel' if m == BAND else m


# ----------------------------------------------------------------------------- the layout that the owner asked for

# The layout of a long block, from the walls of the sheet. The four blocks have the same rooms; their walls differ by
# up to 0.25 m, so each wall is found on the sheet of its own block (`hwall`, `vwall`) near its place in block B1.
#   clear  the walls of the sheet with their centre in the box go
#   drop   the doors of the sheet with their centre in the box go (the wall stays whole)
#   walls  new partitions
#   doors  (kind, box across the wall): 'door' has a leaf, 'open' has none
#   seeds  (flat, room name, point in the room)
# Left flat, 3 rooms: the kitchen of the sheet is room 3; the new kitchen takes the place of the toilet, the bath and
# the passage to them (its window is the narrow one); the front of the large room becomes a bathroom and a lobby.
# Block B3 has a different left flat on the sheet: a closed room at the narrow window (it becomes the kitchen, with a
# new door) and a bathroom behind it; the large room stays whole.
# Middle flat, 1 room: the room between the two bearing walls, with a new door from the landing (the sheets have a
# solid wall there; the owner's task gives no survey of this flat). Right flat, 2 rooms: as on the sheet.
B1_STAIR = (19.102, 21.890)


def hwall(walls, x, y, tol=0.3):
    """The thin wall along X that passes x, nearest to y."""
    c = [w for w in walls if w[2] - w[0] > w[3] - w[1] <= 0.2 and w[0] - 0.02 <= x <= w[2] + 0.02 and abs((w[1] + w[3]) / 2 - y) <= tol]
    if not c:
        raise ValueError(f'K18: no wall along X at {x:.2f}, {y:.2f}')
    return min(c, key=lambda w: abs((w[1] + w[3]) / 2 - y))


def vwall(walls, x, y, tol=0.3):
    c = [w for w in walls if w[3] - w[1] > w[2] - w[0] <= 0.2 and w[1] - 0.02 <= y <= w[3] + 0.02 and abs((w[0] + w[2]) / 2 - x) <= tol]
    if not c:
        raise ValueError(f'K18: no wall along Y at {x:.2f}, {y:.2f}')
    return min(c, key=lambda w: abs((w[0] + w[2]) / 2 - x))


def long_ops(name, lvl, walls, ops):
    b, st = BLOCKS[name], STAIRS[name]
    s1, s2 = b['stair']
    f, land, rear = b['front'], b['land'], b['rear']
    lx, rx = (lambda x: x + s1 - B1_STAIR[0]), (lambda x: x + s2 - B1_STAIR[1])
    mx = lambda x: s1 + (x - B1_STAIR[0]) * st.W / (B1_STAIR[1] - B1_STAIR[0])
    apt = lambda flat: f'{name}-{lvl}-{flat}'
    # left flat
    w1 = vwall(walls, lx(16.16), f + 1.5)            # kitchen | passage
    ops['drop'].append((s1 - 0.5, land + 0.2, s1, land + 1.6))     # the door from the hall to the middle room
    ops['seeds'] += [(apt('L'), 'Комната 2', w1[2] + 1.2, rear - 1.7), (apt('L'), 'Комната 3', w1[0] - 1.7, f + 1.7)]
    try:
        w2 = vwall(walls, lx(17.16), f + 1.5)        # passage | toilet and bath
    except ValueError:
        w2 = None
    if w2:
        hb = hwall(walls, lx(17.9), f + 3.20)        # bath | hall
        hk = hwall(walls, lx(14.4), f + 3.19)        # kitchen | large room
        wb = hwall(walls, lx(17.9), f + 2.19)        # toilet | bath
        p1 = (b['inner'][0] - 0.05, hk[3] + 1.556, (w1[0] + w1[2]) / 2, hk[3] + 1.656)      # bathroom and lobby | room 1
        bw = (w1[0] - 1.51, (hk[1] + hk[3]) / 2, w1[0] - 1.41, p1[1] + 0.05)                 # bathroom | lobby
        ops['clear'] += [(w2[0] - 0.03, f + 0.3, w2[2] + 0.03, hb[3] + 0.01), (wb[0], wb[1] - 0.02, wb[2], wb[3] + 0.02)]
        ops['drop'] += [(w1[0] - 0.05, f + 0.3, w1[2] + 0.05, f + 6.0), (w2[0] - 0.05, f + 0.3, w2[2] + 0.05, f + 4.0)]
        ops['walls'] += [p1, bw, (w1[2] - 0.05, hb[1], w2[2] + 0.05, hb[3])]
        ops['doors'] += [('open', (w1[0] - 0.08, hk[3] + 0.2, w1[2] + 0.08, hk[3] + 1.1)),
                         ('door', (w1[0] - 1.16, p1[1] - 0.06, w1[0] - 0.26, p1[3] + 0.06)),
                         ('door', (w1[0] - 1.16, hk[1] - 0.06, w1[0] - 0.26, hk[3] + 0.06)),
                         ('door', (bw[0] - 0.06, hk[3] + 0.3, bw[2] + 0.06, hk[3] + 1.1)),
                         ('door', (hb[2] - 1.37, hb[1] - 0.06, hb[2] - 0.47, hb[3] + 0.06))]
        ops['seeds'] += [(apt('L'), 'Комната 1', w1[0] - 1.8, p1[3] + 2.0), (apt('L'), 'Кухня', w1[2] + 1.3, f + 1.5),
                         (apt('L'), 'Санузел', bw[0] - 0.8, hk[3] + 0.8), (apt('L'), 'Коридор', w1[0] - 0.7, hk[3] + 0.8),
                         (apt('L'), 'Прихожая', w1[2] + 1.2, hb[3] + 0.9)]
    else:
        hs = hwall(walls, w1[2] + 0.5, f + 1.85)     # room at the narrow window | passage
        ops['doors'].append(('door', (w1[2] + 0.08, hs[1] - 0.06, w1[2] + 0.88, hs[3] + 0.06)))
        ops['seeds'] += [(apt('L'), 'Комната 1', w1[0] - 1.6, f + 6.0), (apt('L'), 'Кухня', w1[2] + 1.6, f + 1.0),
                         (apt('L'), 'Санузел', s1 - 0.8, f + 2.65), (apt('L'), 'Прихожая', w1[2] + 1.2, f + 4.4)]
    # middle flat: its door is straight ahead of the flight that comes up
    xc = s1 + 0.752 * st.W
    part = (s1 - 0.15, land + 1.762, s2 + 0.05, land + 1.862)
    bath = (mx(20.20), land + 0.01, mx(20.30), part[1] + 0.05)
    ops['walls'] += [part, bath]
    ops['doors'] += [('door', (xc - 0.45, land - 0.08, xc + 0.45, land + 0.48)),
                     ('door', (bath[0] - 0.06, land + 0.76, bath[2] + 0.06, land + 1.56)),
                     ('door', (mx(20.5), part[1] - 0.06, mx(21.3), part[3] + 0.06))]
    ops['seeds'] += [(apt('M'), 'Комната', (s1 + s2) / 2, land + 3.2), (apt('M'), 'Санузел', mx(19.6), land + 1.1),
                     (apt('M'), 'Прихожая', mx(21.1), land + 1.1)]
    # right flat, as on the sheet
    e1 = vwall(walls, rx(24.71), f + 1.5)            # passage | kitchen
    e2 = vwall(walls, rx(23.71), f + 1.5)            # toilet and bath | passage
    e3 = vwall(walls, rx(25.225), f + 6.0)           # room 2 | room 1
    hr = hwall(walls, rx(26.5), f + 3.19)            # kitchen | room 1
    tb = hwall(walls, rx(22.9), f + 2.19)            # toilet | bath
    bh = hwall(walls, rx(22.9), f + 3.20)            # bath | hall
    ops['seeds'] += [(apt('R'), 'Комната 1', e3[2] + 1.4, hr[3] + 2.5), (apt('R'), 'Комната 2', e3[0] - 1.5, rear - 1.7),
                     (apt('R'), 'Кухня', e1[2] + 1.7, f + 1.6), (apt('R'), 'Туалет', e2[0] - 0.75, f + 1.1),
                     (apt('R'), 'Ванная', e2[0] - 0.75, (tb[3] + bh[1]) / 2), (apt('R'), 'Прихожая', (e2[2] + e1[0]) / 2, f + 1.5)]



# The wing, sheet coordinates. Left (the end with the loggias): the two flats of the sheet become one flat of 3 rooms.
# Straight ahead: 1 room with the window in the side wall. Right: 2 rooms, the large room behind the wall of the
# sheet joins the flat.
WING_312 = dict(
    L=dict(clear=[(6.75, 20.95, 12.45, 23.78)], drop=[(6.75, 20.95, 12.45, 23.78), (6.75, 20.4, 7.7, 20.95)],
           doors=[('door', (6.38, 21.4, 6.74, 22.3))],
           seeds=[('Комната 1', 3.5, 26.0), ('Комната 2', 9.5, 26.0), ('Комната 3', 9.5, 22.3), ('Кухня', 1.5, 22.3),
                  ('Санузел', 3.5, 21.8), ('Прихожая', 5.4, 22.5)]),
    M=dict(clear=[(8.05, 17.80, 12.80, 20.42)], drop=[(8.05, 17.76, 12.80, 20.42), (8.9, 17.3, 9.9, 17.8)],
           walls=[(9.35, 17.60, 9.45, 20.60), (7.95, 19.20, 9.40, 19.30)],
           doors=[('door', (9.29, 18.0, 9.51, 18.85)), ('door', (8.25, 19.14, 9.05, 19.36))],
           seeds=[('Комната', 11.2, 19.0), ('Санузел', 8.7, 19.9), ('Прихожая', 8.7, 18.4)]),
    R=dict(doors=[('door', (7.65, 15.0, 8.06, 15.9))],
           seeds=[('Комната 1', 9.5, 14.0), ('Комната 2', 5.0, 12.5), ('Кухня', 3.4, 16.0), ('Санузел', 5.2, 16.5), ('Прихожая', 7.0, 16.0)]),
)

# windows of the wing that are not beside a loggia door: (box across the wall), sheet AR-3
WING_WINDOWS = [(1.384, 27.5, 3.191, 27.95), (4.483, 27.5, 5.584, 27.95), (7.536, 27.5, 8.637, 27.95), (9.929, 27.5, 11.736, 27.95),
                (2.1, 11.779, 2.56, 12.880), (2.1, 15.769, 2.56, 16.667), (10.9, 12.03, 11.33, 13.84), (10.9, 15.13, 11.33, 16.23),
                (-0.1, 22.25, 0.70, 23.05), (12.45, 21.55, 13.25, 22.45), (12.8, 18.85, 13.25, 19.65)]
# window beside the loggia door of each bay of a long block: side of the door, width (sheet AR-3)
BAY_WINDOW = [(-1, 1.853), (1, 0.835), (-1, 1.110), (-1, 0.826), (1, 1.853)]


def layout_ops(lvl, walls):
    """The layout of one floor as lists in sheet coordinates: clear, drop, walls, doors, seeds."""
    ops = dict(clear=[], drop=[], walls=[], doors=[], seeds=[])
    if LAYOUT != 'USER_312':
        return ops
    for name in LONG:
        long_ops(name, lvl, walls, ops)
    for flat, spec in WING_312.items():
        for key in ('clear', 'drop', 'walls', 'doors'):
            ops[key] += spec.get(key, [])
        ops['seeds'] += [(f'B5-{lvl}-{flat}', t, x, y) for t, x, y in spec['seeds']]
    return ops



def window_boxes(sheet):
    """Windows of one floor as boxes across their walls."""
    out = []
    for name in LONG:
        b = BLOCKS[name]
        out += [(x0, b['front'] - 0.05, x1, b['front'] + 0.36) for x0, x1 in sheet['windows'][name]]
        for (u0, u1), (side, width) in zip(sheet['bays'][name], BAY_WINDOW):
            door = next((d for d in sheet['doors'] if b['rear'] - 0.4 < (d[1] + d[3]) / 2 < b['rear'] + 0.05 and u0 < (d[0] + d[2]) / 2 < u1), None)
            if door is None:
                print('K18: no loggia door in a bay of', name, (u0, u1))
                continue
            x0, x1 = (door[0] - width, door[0]) if side < 0 else (door[2], door[2] + width)
            out.append((x0, b['rear'] - 0.36, x1, b['rear'] + 0.05))
    return out + WING_WINDOWS


# ----------------------------------------------------------------------------- cell grid

def snap(values, tol=0.008):
    groups = []
    for v in sorted(values):
        if groups and v - groups[-1][-1] <= tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [sum(g) / len(g) for g in groups]


class Grid:
    """Cells between all the lines of a set of rectangles. A mask is a bool array [x cell, y cell]."""

    def __init__(self, np, rects):
        self.np = np
        rects = list(rects) + [(-6.0, -9.0, 84.0, 36.0)]       # a margin: the border of the grid is outside the house
        self.xs = snap([r[i] for r in rects for i in (0, 2)])
        self.ys = snap([r[i] for r in rects for i in (1, 3)])
        self.shape = (len(self.xs) - 1, len(self.ys) - 1)

    @staticmethod
    def line(coords, v):
        i = bisect.bisect_left(coords, v)
        if i > 0 and (i == len(coords) or v - coords[i - 1] < coords[i] - v):
            i -= 1
        return i

    def span(self, r):
        return self.line(self.xs, r[0]), self.line(self.xs, r[2]), self.line(self.ys, r[1]), self.line(self.ys, r[3])

    def mask(self, rects):
        m = self.np.zeros(self.shape, bool)
        for r in rects:
            i0, i1, j0, j1 = self.span(r)
            m[i0:i1, j0:j1] = True
        return m

    def cell(self, x, y):
        return (min(max(bisect.bisect_right(self.xs, x) - 1, 0), self.shape[0] - 1),
                min(max(bisect.bisect_right(self.ys, y) - 1, 0), self.shape[1] - 1))

    def rect(self, i0, i1, j0, j1):
        return (self.xs[i0], self.ys[j0], self.xs[i1], self.ys[j1])


def int_runs(values):
    """Sorted integers -> [(first, last + 1)]."""
    out = []
    for v in values:
        if out and out[-1][1] == v:
            out[-1][1] = v + 1
        else:
            out.append([v, v + 1])
    return [tuple(r) for r in out]


def rect_cover(np, mask):
    """A mask as rectangles of cells [(i0, i1, j0, j1)], ends not in the rectangle."""
    out, started = [], {}
    if not mask.any():
        return out
    ii, jj = np.nonzero(mask)
    i_lo, i_hi, j_lo, j_hi = ii.min(), ii.max() + 1, jj.min(), jj.max() + 1
    for j in range(j_lo, j_hi + 1):
        cur = set()
        if j < j_hi:
            cur = {(a + i_lo, b + i_lo) for a, b in int_runs(np.flatnonzero(mask[i_lo:i_hi, j]).tolist())}
        for r in [r for r in started if r not in cur]:
            out.append((r[0], r[1], started.pop(r), j))
        for r in cur:
            started.setdefault(r, j)
    return out


def components(np, free):
    """Connected groups of free cells: (int array with the group number from 1, number of groups)."""
    nx, ny = free.shape
    fl = free.tolist()
    lab = [[0] * ny for _ in range(nx)]
    n = 0
    for i in range(nx):
        for j in range(ny):
            if fl[i][j] and not lab[i][j]:
                n += 1
                lab[i][j] = n
                q = deque([(i, j)])
                while q:
                    a, b = q.popleft()
                    for c, d in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                        if 0 <= c < nx and 0 <= d < ny and fl[c][d] and not lab[c][d]:
                            lab[c][d] = n
                            q.append((c, d))
    return np.array(lab, np.int32), n


def boundary(np, sol, tag, acc, z):
    """Adds the side faces of the solid cells to `acc`: key (axis, sign, line, first, end, tag of the cell that the
    face looks into) -> [z ranges]. axis 0: the face is on the line xs[line] and runs along y."""
    for axis in (0, 1):
        A = sol if axis == 0 else sol.T
        T = tag if axis == 0 else tag.T
        for sign in (1, -1):
            if sign > 0:
                face, look = A[:-1, :] & ~A[1:, :], T[1:, :]
            else:
                face, look = ~A[:-1, :] & A[1:, :], T[:-1, :]
            ii, jj = np.nonzero(face)
            tags = look[ii, jj].tolist()
            ii, jj = ii.tolist(), jj.tolist()
            start, n = 0, len(ii)
            for t in range(1, n + 1):
                if t == n or ii[t] != ii[start] or jj[t] != jj[t - 1] + 1 or tags[t] != tags[start]:
                    acc[(axis, sign, ii[start] + 1, jj[start], jj[t - 1] + 1, tags[start])].append(z)
                    start = t


def emit_sides(fr, g, grid, acc, mat):
    """Quads of the side faces. mat(tag, x, y, normal, z0, z1) -> [(z0, z1, material)]."""
    for (axis, sign, line, a, b, tag), zs in acc.items():
        merged = []
        for z0, z1 in sorted(zs):
            if merged and abs(merged[-1][1] - z0) < 1e-6:
                merged[-1][1] = z1
            else:
                merged.append([z0, z1])
        if axis == 0:
            p0, p1, n = (grid.xs[line], grid.ys[a]), (grid.xs[line], grid.ys[b]), (sign, 0, 0)
        else:
            p0, p1, n = (grid.xs[a], grid.ys[line]), (grid.xs[b], grid.ys[line]), (0, sign, 0)
        mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        for z0, z1 in merged:
            for za, zb, m in mat(tag, mx, my, n, z0, z1):
                if m:
                    fr.poly(g, [(*p0, za), (*p1, za), (*p1, zb), (*p0, zb)], m, n)


def extrude(k, fr, g, grid, mask, z0, z1, side, top, bottom):
    """A mask as a slab from z0 to z1. side(x, y, normal) -> material; top and bottom: {material: mask} or None."""
    np = k.np
    acc = defaultdict(list)
    boundary(np, mask, np.zeros(mask.shape, np.int32), acc, (z0, z1))
    emit_sides(fr, g, grid, acc, lambda tag, x, y, n, za, zb: bands(side(x, y, n), za, zb))
    for faces, z, up in ((top, z1, 1), (bottom, z0, -1)):
        for m, part in (faces or {}).items():
            for i0, i1, j0, j1 in rect_cover(np, mask & part):
                x0, y0, x1, y1 = grid.rect(i0, i1, j0, j1)
                fr.poly(g, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], m, (0, 0, up))


# ----------------------------------------------------------------------------- one level

def wall_at(walls, x, y):
    return next((w for w in walls if w[0] - 1e-3 <= x <= w[2] + 1e-3 and w[1] - 1e-3 <= y <= w[3] + 1e-3), None)


def in_box(r, box):
    return box[0] <= (r[0] + r[2]) / 2 <= box[2] and box[1] <= (r[1] + r[3]) / 2 <= box[3]


class Level:
    """Walls, openings and rooms of one level on a cell grid."""

    def __init__(self, k, lvl, extra_doors=()):
        np = self.np = k.np
        self.lvl, self.zb, self.zt = lvl, LEVEL_Z[lvl], CEIL[lvl]
        sheet = PLAN['levels'][SHEET[lvl]]
        walls = [tuple(w) for w in sheet['walls']]
        # a door of the sheet opens the whole wall: the wall can be thicker than the strip that the tick crosses
        deep = lambda d: (d[0] - 0.13, d[1], d[2] + 0.13, d[3]) if d[2] - d[0] < d[3] - d[1] else (d[0], d[1] - 0.13, d[2], d[3] + 0.13)
        doors = [('door', deep(tuple(d))) for d in sheet['doors']]
        windows, self.seeds = [], []
        if lvl != 'B1':
            ops = layout_ops(lvl, walls)
            for kind, box in ops['doors']:
                if wall_at(walls, (box[0] + box[2]) / 2, (box[1] + box[3]) / 2) is None and not any(in_box(box, w) for w in ops['walls']):
                    print('K18: a door of the layout is not in a wall', lvl, box)
            walls = [w for w in walls if not any(in_box(w, c) for c in ops['clear'])] + ops['walls']
            doors = [d for d in doors if not any(in_box(d[1], c) for c in ops['drop'])] + ops['doors']
            windows = window_boxes(sheet)
            self.seeds = ops['seeds']
        doors += [('door', tuple(d)) for d in extra_doors]
        # the envelope is closed also where the sheet has only one line
        for x0, y0, x1, y1 in FOOTPRINT:
            walls += [(x0, y0, x0 + 0.25, y1), (x1 - 0.25, y0, x1, y1), (x0, y0, x1, y0 + 0.25), (x0, y1 - 0.25, x1, y1)]
        voids = [stair_void(n) for n in BLOCKS]
        grid = self.grid = Grid(np, walls + [d[1] for d in doors] + windows + FOOTPRINT + voids + BAY_RECTS)
        self.inside = grid.mask(FOOTPRINT)
        self.void = grid.mask(voids) & self.inside
        self.solid = grid.mask(walls) & self.inside & ~self.void
        self.close_slits()
        # openings: a hole in the solid cells of its box, from z0 to z1
        self.holes, self.hid = [], np.full(grid.shape, -1, np.int32)
        door_h = 1.9 if lvl == 'B1' else DOOR_H
        for kind, box in doors:
            self.add_hole(kind, box, self.zb, self.zb + door_h)
        for box in windows:
            self.add_hole('window', box, self.zb + SILL, self.zb + HEAD)
        self.lab, self.count = components(np, self.inside & ~self.solid)
        for h in self.holes:
            self.classify(h)

    def close_slits(self, width=0.3):
        """A free strip narrower than `width` between two walls becomes wall: on the sheets some lines stop a little
        short of the wall that they meet."""
        np, grid = self.np, self.grid
        free = self.inside & ~self.solid & ~self.void
        for S, F, coords in ((self.solid, free, grid.xs), (self.solid.T, free.T, grid.ys)):
            for q in np.flatnonzero(F.any(axis=0)).tolist():
                for a, b in int_runs(np.flatnonzero(F[:, q]).tolist()):
                    if a > 0 and b < S.shape[0] and S[a - 1, q] and S[b, q] and coords[b] - coords[a] < width:
                        S[a:b, q] = True

    def add_hole(self, kind, box, z0, z1):
        np, grid = self.np, self.grid
        i0, i1, j0, j1 = grid.span(box)
        part = self.solid[i0:i1, j0:j1] & (self.hid[i0:i1, j0:j1] < 0)
        if not part.any():
            print('K18: an opening has no wall', self.lvl, kind, box)
            return
        ii, jj = np.nonzero(part)
        self.hid[i0:i1, j0:j1][part] = len(self.holes)
        self.holes.append(dict(kind=kind, z0=z0, z1=z1, cells=(i0 + ii.min(), i0 + ii.max() + 1, j0 + jj.min(), j0 + jj.max() + 1)))

    def classify(self, h):
        """Direction of the wall, the rooms on its two sides, and the kind of a door."""
        grid = self.grid
        x0, y0, x1, y1 = h['rect'] = grid.rect(*h['cells'])
        h['along_x'] = along = (x1 - x0) > (y1 - y0)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        lo, hi = ((cx, y0 - 0.06), (cx, y1 + 0.06)) if along else ((x0 - 0.06, cy), (x1 + 0.06, cy))
        cells = [grid.cell(*p) for p in (lo, hi)]
        h['sides'] = [int(self.lab[c]) for c in cells]
        h['in'] = [bool(self.inside[c]) for c in cells]
        if h['kind'] == 'door':
            stairs = {int(self.lab[grid.cell(*STAIRS[n].pl(STAIRS[n].W / 2, STAIRS[n].land - 0.3))]) for n in BLOCKS}
            if not all(h['in']):
                h['kind'] = 'balcony'
                h['z0'] += 0.10
                h['z1'] = self.zb + HEAD
            elif set(h['sides']) & stairs:
                h['kind'] = 'apt_door'

    def free_depth(self, h, side):
        """Free distance from a door into the room on one side (0 = smaller coordinate, 1 = larger)."""
        grid, (i0, i1, j0, j1) = self.grid, h['cells']
        sign, d = (1 if side else -1), 0.0
        if h['along_x']:
            i, j = (i0 + i1) // 2, (j1 if side else j0 - 1)
            while 0 <= j < grid.shape[1] and self.inside[i, j] and not self.solid[i, j]:
                d += grid.ys[j + 1] - grid.ys[j]
                j += sign
        else:
            i, j = (i1 if side else i0 - 1), (j0 + j1) // 2
            while 0 <= i < grid.shape[0] and self.inside[i, j] and not self.solid[i, j]:
                d += grid.xs[i + 1] - grid.xs[i]
                i += sign
        return d

    def region_rects(self, r):
        """A room as sheet rectangles, the largest first."""
        rs = [self.grid.rect(*c) for c in rect_cover(self.np, self.lab == r)]
        return sorted(rs, key=lambda q: -(q[2] - q[0]) * (q[3] - q[1]))

    def missing_doors(self, roots):
        """Rooms that no door reaches from the stairs get a door of 0.8 m in a thin wall to a room that is reached.
        Returns the boxes of the new doors. The basement sheet shows only some of the doors."""
        np, grid, lab, solid, hid = self.np, self.grid, self.lab.tolist(), self.solid.tolist(), self.hid.tolist()
        # no door beside a flight: a stair hall takes doors only at the foot of the flight
        flight = grid.mask([st.rect(0.0, st.W, -1.3, 3.05) for st in STAIRS.values()]).tolist()
        area = defaultdict(float)
        nx, ny = grid.shape
        for i in range(nx):
            w = grid.xs[i + 1] - grid.xs[i]
            for j in range(ny):
                if lab[i][j]:
                    area[lab[i][j]] += w * (grid.ys[j + 1] - grid.ys[j])
        links = defaultdict(set)
        for h in self.holes:
            a, b = h['sides']
            if h['kind'] != 'window' and a and b:
                links[a].add(b)
                links[b].add(a)
        # thin walls between two rooms: (axis, first solid line, end line, room, room) -> cells along the wall
        cand = defaultdict(list)
        coords = (grid.xs, grid.ys)
        for axis in (0, 1):
            n_along, n_across = (ny, nx) if axis == 0 else (nx, ny)
            c = coords[axis]
            at = (lambda p, q: (p, q)) if axis == 0 else (lambda p, q: (q, p))      # (across, along) -> (i, j)
            for q in range(n_along):
                p = 0
                while p < n_across - 1:
                    i, j = at(p, q)
                    a = lab[i][j]
                    if not a:
                        p += 1
                        continue
                    e = p + 1
                    while e < n_across and solid[at(e, q)[0]][at(e, q)[1]] and hid[at(e, q)[0]][at(e, q)[1]] < 0 and c[e + 1] - c[p + 1] <= 0.46:
                        e += 1
                    if e > p + 1 and e < n_across:
                        b = lab[at(e, q)[0]][at(e, q)[1]]
                        if b and b != a and not flight[i][j] and not flight[at(e, q)[0]][at(e, q)[1]]:
                            cand[(axis, p + 1, e, a, b)].append(q)
                    p += 1
        reached = set()
        todo = [r for r in roots if r]
        new = []
        while True:
            while todo:
                r = todo.pop()
                if r not in reached:
                    reached.add(r)
                    todo += links[r]
            best = None
            for (axis, p0, p1, a, b), qs in cand.items():
                if (a in reached) == (b in reached):
                    continue
                far = b if a in reached else a
                if area[far] < 1.0:
                    continue
                along = coords[1 - axis]
                for q0, q1 in int_runs(qs):
                    length = along[q1] - along[q0]
                    if length >= 0.95 and (best is None or length > best[0]):
                        best = (length, axis, p0, p1, (along[q0] + along[q1]) / 2, a, b)
            if best is None:
                break
            _, axis, p0, p1, mid, a, b = best
            t0, t1 = coords[axis][p0], coords[axis][p1]
            new.append((t0, mid - 0.4, t1, mid + 0.4) if axis == 0 else (mid - 0.4, t0, mid + 0.4, t1))
            links[a].add(b)
            links[b].add(a)
            todo.append(b if a in reached else a)
        lost = sorted(round(v, 1) for r, v in area.items() if r not in reached and v >= 1.0)
        return new, lost


# ----------------------------------------------------------------------------- build

STATE = {}
WALL_MAT = {'Ванная': 'tile_wall', 'Кладовая': 'whitewash', 'Проход': 'whitewash', 'Площадка': 'k18_stairpaint'}
FLOOR_MAT = {'Ванная': 'tile_floor'}


def room_names(k, L):
    """Region number -> dict(name, apt). The stair halls, the rooms of the layout, the store rooms of the basement."""
    names = {}
    for n, st in STAIRS.items():
        r = int(L.lab[L.grid.cell(*st.pl(st.W / 2, st.land - 0.3))])
        names[r] = dict(name='Площадка', apt=None)
    if L.lvl == 'B1':
        for row in csv.DictReader(open(os.path.join(K18, 'model', 'basement.csv'), encoding='utf-8-sig')):
            r = int(L.lab[L.grid.cell(float(row['label_x_mm']) / 1000, float(row['label_y_mm']) / 1000)])
            if r and r not in names:
                names[r] = dict(name=f'Кладовая {row["room_id"]}', apt=None)
            elif r and names[r]['name'].startswith('Кладовая'):
                names[r]['name'] += f'/{row["room_id"]}'      # two numbers of the inventory in one room of sheet AR-2
            else:
                print('K18: the number of store room', row['room_id'], 'is in a wall or in a stair hall')
        for r in range(1, L.count + 1):
            names.setdefault(r, dict(name='Проход', apt=None))
        return names
    for apt, t, x, y in L.seeds:
        r = int(L.lab[L.grid.cell(x, y)])
        if not r or r in names:
            print('K18: the room point is in a wall or in a named room', apt, t, (round(x, 2), round(y, 2)), names.get(r))
        else:
            names[r] = dict(name=t, apt=apt)
    # rooms without a name (the layout 'ARCHIVE', or a room that the layout does not know): by rule
    windowed = {s for h in L.holes if h['kind'] in ('window', 'balcony') for s in h['sides'] if s}
    for r in range(1, L.count + 1):
        if r not in names:
            rs = L.region_rects(r)
            area = sum((q[2] - q[0]) * (q[3] - q[1]) for q in rs)
            names[r] = dict(name='Комната' if r in windowed and area > 7 else 'Санузел' if area < 4.5 else 'Прихожая', apt=None)
            if LAYOUT == 'USER_312' and area > 0.5:
                print('K18: room without a name', L.lvl, [round(v, 2) for v in rs[0]], round(area, 1))
    return names


def build_level(k, fr, lvl):
    np = k.np
    gs, gd = k.GEO['solid'], k.GEO['deco']
    L = Level(k, lvl)
    if lvl == 'B1':
        roots = [int(L.lab[L.grid.cell(*st.pl(st.W / 2, st.land - 0.3))]) for st in STAIRS.values()]
        new, lost = L.missing_doors(roots)
        L = Level(k, lvl, new)
        print('K18 basement: doors of the sheet', len(PLAN['levels']['B0']['doors']), 'added', len(new), 'rooms without a way in', lost)
    grid, names = L.grid, room_names(k, L)
    wall_mat = {**k.WALL_MAT, **WALL_MAT}

    def room_wall(r):
        if lvl == 'B1':
            return 'whitewash'
        return wall_mat.get(names[r]['name'], 'plaster')

    def side(tag, x, y, n, z0, z1):
        if tag <= -2:
            return [(z0, z1, 'concrete' if L.holes[-2 - tag]['kind'] == 'window' else 'frame')]
        if tag == 0:
            return bands(facade_at(x, y, (z0 + z1) / 2, n), z0, z1)
        return [(z0, z1, room_wall(tag))]

    # walls: one pass for each range of height between the sills and heads of the openings
    hz0 = np.array([h['z0'] for h in L.holes] + [0.0])
    hz1 = np.array([h['z1'] for h in L.holes] + [0.0])
    cuts = sorted({L.zb, L.zt, *[min(max(v, L.zb), L.zt) for h in L.holes for v in (h['z0'], h['z1'])]})
    acc = defaultdict(list)
    for za, zc in zip(cuts, cuts[1:]):
        if zc - za < 1e-4:
            continue
        opened = (L.hid >= 0) & (hz0[L.hid] <= za + 1e-4) & (hz1[L.hid] >= zc - 1e-4)
        boundary(np, L.solid & ~opened, np.where(opened, -2 - L.hid, L.lab), acc, (za, zc))
    emit_sides(fr, gs, grid, acc, side)
    for h in L.holes:
        x0, y0, x1, y1 = h['rect']
        m = 'concrete' if h['kind'] in ('window', 'balcony') else 'frame'
        if h['z0'] > L.zb + 1e-3:
            fr.poly(gs, [(x0, y0, h['z0']), (x1, y0, h['z0']), (x1, y1, h['z0']), (x0, y1, h['z0'])], m, (0, 0, 1))
        if h['z1'] < L.zt - 1e-3:
            fr.poly(gs, [(x0, y0, h['z1']), (x1, y0, h['z1']), (x1, y1, h['z1']), (x0, y1, h['z1'])], m, (0, 0, -1))
    # doors and windows
    for i, h in enumerate(L.holes):
        x0, y0, x1, y1 = h['rect']
        along = h['along_x']
        u0, u1, t0, t1 = (x0, x1, y0, y1) if along else (y0, y1, x0, x1)
        line = (t0 + t1) / 2
        name = f'door_K{h_block(h)}_{lvl}_{i}'
        if h['kind'] in ('window', 'balcony'):
            sgn = 1 if h['in'][1] else -1                          # into the house
            line = (t0 if sgn > 0 else t1) + sgn * 0.151            # the frame sits as in a wall of 0.30 m
        if h['kind'] == 'window':
            k.window_unit(fr, along, line, sgn, u0, u1, h['z0'], h['z1'])
        elif h['kind'] == 'balcony':
            n = (0, sgn) if along else (sgn, 0)
            k.door_leaf(name, fr, along, line, u0 + 0.03, u1 - 0.03, h['z0'], h['z1'] - 0.03, line + sgn * 0.04, 0.06, 'frame', n, 'balcony',
                        glass_top=h['z0'] + 0.8)
        elif h['kind'] != 'open':
            s = 1 if L.free_depth(h, 1) >= L.free_depth(h, 0) else -1
            n = (0, s) if along else (s, 0)
            mat = 'boards' if lvl == 'B1' else 'door_apartment' if h['kind'] == 'apt_door' else 'door_white'
            out = None
            if h['kind'] == 'apt_door':
                si = next((j for j, r in enumerate(h['sides']) if r and names.get(r, {}).get('name') == 'Площадка'), None)
                if si is not None:                     # the side of the landing: outside of the leatherette padding
                    out = (0, -1 if si == 0 else 1) if along else (-1 if si == 0 else 1, 0)
            k.door_leaf(name, fr, along, line, u0 + 0.03, u1 - 0.03, h['z0'] + 0.01, h['z1'] - 0.04, line, 0.04, mat, n, h['kind'],
                        outside=out)
    if lvl != 'B1':
        curtain_places(k, L, names)
    # rooms: finish of the floors, data for the plan and the location text
    rooms, fills, apts = [], [], defaultdict(lambda: dict(rooms=0))
    floor_mat = {**k.FLOOR_MAT, **FLOOR_MAT}
    for r in range(1, L.count + 1):
        info = names[r]
        rs = L.region_rects(r)
        if info['apt'] and info['name'].startswith('Комната'):
            apts[info['apt']]['rooms'] += 1
        sec = block_at((rs[0][0] + rs[0][2]) / 2, (rs[0][1] + rs[0][3]) / 2)
        for n, (x0, y0, x1, y1) in enumerate(rs):
            room = dict(name=info['name'], apt=info['apt'], sec=sec, X0=round(y0 + AX, 3), X1=round(y1 + AX, 3), Y0=round(x0 + BZ, 3), Y1=round(x1 + BZ, 3))
            if n:
                room['part'] = 1
            rooms.append(room)
            m = floor_mat.get(info['name'])
            if m and lvl != 'B1':
                zf = L.zb + k.FLOOR_LIFT.get(info['name'], 0.005)
                fr.poly(gd, [(x0, y0, zf), (x1, y0, zf), (x1, y1, zf), (x0, y1, zf)], m, (0, 0, 1))
    for room in rooms:
        if room['apt'] or room['name'] == 'Площадка':
            colour = k.FLAT_COLOR[apts[room['apt']]['rooms']] if room['apt'] and apts[room['apt']]['rooms'] in k.FLAT_COLOR else '#e4ebec'
            fills.append(dict(X0=room['X0'], X1=room['X1'], Y0=room['Y0'], Y1=room['Y1'], color=colour, apt=room['apt']))
    lines = []
    for c in rect_cover(np, L.solid & (L.hid < 0)):
        x0, y0, x1, y1 = grid.rect(*c)
        if x1 - x0 >= y1 - y0:
            lines.append([round((y0 + y1) / 2 + AX, 3), round(x0 + BZ, 3), round((y0 + y1) / 2 + AX, 3), round(x1 + BZ, 3), round(y1 - y0, 3)])
        else:
            lines.append([round(y0 + AX, 3), round((x0 + x1) / 2 + BZ, 3), round(y1 + AX, 3), round((x0 + x1) / 2 + BZ, 3), round(x1 - x0, 3)])
    STATE['levels'][lvl] = dict(z=round(L.zb + DZ, 3), rooms=rooms, fills=fills, walls=lines)
    STATE['plan'][lvl] = (L, names)
    STATE['apartments'].update({a: dict(rooms=v['rooms']) for a, v in apts.items()})
    doors = defaultdict(int)
    for h in L.holes:
        doors[h['kind']] += 1
    print('K18', lvl, 'cells', grid.shape, 'rooms', L.count, dict(doors))


def h_block(h):
    x0, y0, x1, y1 = h['rect']
    return block_at((x0 + x1) / 2, (y0 + y1) / 2)[1]


def curtain_places(k, L, names, house=1, origin=None):
    """The curtain places of one floor (`curtain_place` in build_k16.py): each window of a room or of a kitchen.
    `house` = the index of the house, `origin` = its (AX, BZ, DZ): build_k14.py uses this function too.
    In a room, the loggia door beside the window is a part of one wide opening: the curtains hang on the room side of
    the door, and the tulle goes to the other side when a player opens it. In a kitchen the door stays free."""
    grid = L.grid
    AX, BZ, DZ = origin or (globals()['AX'], globals()['BZ'], globals()['DZ'])
    blocked = L.solid | ~L.inside
    for h in L.holes:
        if h['kind'] != 'window':
            continue
        sgn = 1 if h['in'][1] else -1
        region = h['sides'][1 if sgn > 0 else 0]
        info = names.get(region)
        kind = k.CURTAIN_KIND.get(info['name']) if info and info['apt'] else None
        if not kind:
            continue
        along = h['along_x']
        at = (lambda u, c: (u, c)) if along else (lambda u, c: (c, u))      # (along, across) -> sheet (x, y)
        ul, cl = (grid.xs, grid.ys) if along else (grid.ys, grid.xs)        # the grid lines along and across the wall
        x0, y0, x1, y1 = h['rect']
        u0, t0, u1, t1 = at(x0, y0) + at(x1, y1)
        # the inner wall face at the middle of the window: a wall across at an edge of the opening makes the
        # rectangle of the hole deeper than the wall
        q = grid.cell(*at((u0 + u1) / 2, (t0 if sgn > 0 else t1) + sgn * 0.02))
        while L.solid[q]:
            q = at(q[0], q[1] + sgn) if along else at(q[1], q[0] + sgn)
        face = cl[at(*q)[1] + (sgn < 0)]
        # the loggia door of the same room, in the same wall, beside the window
        door = None
        for o in L.holes:
            v0, w0, v1, w1 = at(*o['rect'][:2]) + at(*o['rect'][2:])
            if o['kind'] == 'balcony' and o['along_x'] == along and region in o['sides'] and w0 < t1 and w1 > t0 and min(abs(v1 - u0), abs(v0 - u1)) < 0.3:
                door = (v0, v1)
        a, b = (min(u0, door[0]), max(u1, door[1])) if door and kind == 'room' else (u0, u1)
        # the free wall face: to the walls in the strip of the curtains
        lo, hi = a - k.CURTAIN_SIDE, b + k.CURTAIN_SIDE
        ca, cb = sorted((face + sgn * 0.03, face + sgn * k.CURTAIN_DEPTH))
        (i0, j0), (i1, j1) = (grid.cell(*at(lo - k.CURTAIN_GAP, ca)), grid.cell(*at(hi + k.CURTAIN_GAP, cb)))
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                if blocked[i, j]:
                    n = at(i, j)[0]
                    if ul[n] + ul[n + 1] < u0 + u1:
                        lo = max(lo, ul[n + 1] + k.CURTAIN_GAP)
                    else:
                        hi = min(hi, ul[n] - k.CURTAIN_GAP)
        if door and kind != 'room':
            if door[1] <= u0 + 0.3:
                lo = max(lo, min(u0, door[1] + k.CURTAIN_GAP))
            else:
                hi = min(hi, max(u1, door[0] - k.CURTAIN_GAP))
            door = None
        levels = (L.zb + DZ, h['z0'] + DZ, h['z1'] + DZ, L.zt + DZ)
        # sheet -> game: x = sheet Y + AX, z = sheet X + BZ
        if along:
            k.curtain_place(house, kind, info['apt'], info['name'], L.lvl, 1, face + AX, sgn, a + BZ, b + BZ, lo + BZ, hi + BZ, levels,
                            door and (door[0] + BZ, door[1] + BZ))
        else:
            k.curtain_place(house, kind, info['apt'], info['name'], L.lvl, 0, face + BZ, sgn, a + AX, b + AX, lo + AX, hi + AX, levels,
                            door and (door[0] + AX, door[1] + AX))


# The roof hatch of each stair hall (owner request): an opening in the roof slab over the 3rd floor landing, behind
# the rail at its left end (local a, d of the stair hall), clear of the flight that arrives at a > rb and of the panel
# at the end of the landing. A curb of HATCH_T stands round it up to HATCH_CURB; the roof slab is open over the
# opening and its curb.
HATCH_A, HATCH_D = (0.20, 1.05), (D_MAIN + 0.05, D_MAIN + 0.90)
HATCH_CURB, HATCH_T = ROOF + 0.25, 0.08


def hatch_hole(name):
    """Sheet rectangle of the opening of the roof hatch of a block with its curb (the hole in the roof slab)."""
    (a0, a1), (d0, d1), o = HATCH_A, HATCH_D, HATCH_T
    return STAIRS[name].rect(a0 - o, a1 + o, d0 - o, d1 + o)


def build_slabs(k, fr):
    """Floor slabs, the roof with its parapet and railing."""
    np = k.np
    gs, gd, gc = k.GEO['solid'], k.GEO['deco'], k.GEO['col']
    voids = [STAIRS[n].rect(0.0, STAIRS[n].W, -1.06, D_MAIN) for n in BLOCKS]
    landings = [STAIRS[n].rect(0.0, STAIRS[n].W, D_MAIN, STAIRS[n].land) for n in BLOCKS]
    hatches = [hatch_hole(n) for n in BLOCKS]
    roof = roof_rects()
    grid = Grid(np, roof + voids + landings + hatches)
    foot = grid.mask(FOOTPRINT)
    floor = foot & ~grid.mask(voids)
    land = grid.mask(landings)
    inside_stair = lambda x, y: any(v[0] - 0.02 < x < v[2] + 0.02 and v[1] - 0.02 < y < v[3] + 0.02 for v in voids)
    side = lambda x, y, n: 'plaster' if inside_stair(x, y) else facade_at(x, y, 0.0 if z1 <= FLOOR['F1'] + 1e-3 else z1, n)
    z0, z1 = BASE - 0.2, BASE
    extrude(k, fr, gs, grid, foot, z0, z1, lambda x, y, n: None, {'concrete': foot}, None)
    for lvl in ('F1', 'F2', 'F3'):
        z0, z1 = CEIL[LEVELS[LEVELS.index(lvl) - 1]], FLOOR[lvl]
        extrude(k, fr, gs, grid, floor, z0, z1, side, {'terrazzo': land, 'concrete': ~land},
                {'concrete': floor} if lvl == 'F1' else {'stair_ceiling': floor & land, 'ceiling': floor & ~land})
    whole = grid.mask(roof)
    top = whole & ~grid.mask(hatches)
    z0, z1 = CEIL['F3'], ROOF
    # the sides of a hatch hole are hidden behind the curb (build_hatch)
    at_hatch = lambda x, y: any(h[0] - 0.01 < x < h[2] + 0.01 and h[1] - 0.01 < y < h[3] + 0.01 for h in hatches)
    extrude(k, fr, gs, grid, top, z0, z1, lambda x, y, n: None if at_hatch(x, y) else side(x, y, n), {'roof': top},
            {'ceiling': foot, 'concrete': ~foot})
    # parapet (0.2 m) on the edge of the roof, a thin metal railing on it
    acc = defaultdict(list)
    boundary(np, whole, np.zeros(whole.shape, np.int32), acc, (ROOF, PARAPET))
    for (axis, sign, line, a, b, _), _z in acc.items():
        if axis == 0:
            c, u0, u1 = grid.xs[line], grid.ys[a], grid.ys[b]
            r = (c - 0.2, u0, c, u1) if sign > 0 else (c, u0, c + 0.2, u1)
            rail = [(c - sign * 0.1, u0), (c - sign * 0.1, u1)]
        else:
            c, u0, u1 = grid.ys[line], grid.xs[a], grid.xs[b]
            r = (u0, c - 0.2, u1, c) if sign > 0 else (u0, c, u1, c + 0.2)
            rail = [(u0, c - sign * 0.1), (u1, c - sign * 0.1)]
        fr.box(gs, r[0], r[2], r[1], r[3], ROOF, PARAPET, outer_mat, skip=('-z',))
        (ax_, ay), (bx, by) = rail
        length = math.hypot(bx - ax_, by - ay)
        for zr in (PARAPET + 0.5, RAIL):
            fr.beam(gd, (ax_, ay, zr), (bx, by, zr), 0.03, 0.03, 'metal_dark')
        steps = max(1, round(length / 1.8))
        for i in range(steps + 1):
            px, py = ax_ + (bx - ax_) * i / steps, ay + (by - ay) * i / steps
            fr.box(gd, px - 0.015, px + 0.015, py - 0.015, py + 0.015, PARAPET, RAIL, 'metal_dark')
        fr.box(gc, min(ax_, bx) - 0.02, max(ax_, bx) + 0.02, min(ay, by) - 0.02, max(ay, by) + 0.02, PARAPET, RAIL + 0.1, 'concrete')
    # vent blocks on the roof: one over each bearing wall beside a stair hall
    for st in STAIRS.values():
        for a in (-0.9, st.W + 0.3):
            x0, y0, x1, y1 = st.rect(a, a + 0.6, st.land + 1.0, st.land + 2.2)
            fr.box(gs, x0, x1, y0, y1, ROOF, ROOF + 0.9, lambda kk, c, n: 'flashing' if kk == '+z' else 'k18_brick', skip=('-z',))


def wall_with_holes(sf, g, a0, a1, d0, d1, z0, z1, holes, mat, cuts=()):
    """A wall along local a with rectangular holes (a0, a1, z0, z1)."""
    xs = sorted({a0, a1, *[v for h in holes for v in h[:2] if a0 < v < a1]})
    zs = sorted({z0, z1, *[v for h in holes for v in h[2:] if z0 < v < z1], *[v for v in cuts if z0 < v < z1]})
    for xa, xb in zip(xs, xs[1:]):
        run = None
        for za, zb in list(zip(zs, zs[1:])) + [(z1, z1)]:
            xm, zm = (xa + xb) / 2, (za + zb) / 2
            filled = zb > za and not any(h[0] < xm < h[1] and h[2] < zm < h[3] for h in holes)
            split = za in cuts
            if run is not None and (not filled or split):
                sf.box(g, xa, xb, d0, d1, run, za, mat)
                run = None
            if filled and run is None:
                run = za


def flight(k, sf, band, da, za, db, zb, n, rail=None, blocks=None):
    """A flight of n risers from (da, za) up to (db, zb) in the band of local a. `rail`: the a of the handrail on the
    side of the stair well. `blocks`: the steps are solid down to this level (a flight on the ground)."""
    gd, gc = k.GEO['deco'], k.GEO['col']
    L, s = abs(db - da), (1 if db > da else -1)
    going, r = L / (n - 1), (zb - za) / n
    pitch = lambda d: za + (d - da) * s * (zb - za) / L
    a0, a1 = band
    step = lambda kk, cc, nn: 'terrazzo' if kk == '+z' else 'concrete'
    for i in range(1, n):
        ds, de = da + s * (i - 1) * going, da + s * i * going
        top = za + i * r
        lo = (lambda d: blocks) if blocks is not None else (lambda d: pitch(d) - 0.19)
        sf.hexa(gd, [(a0, ds, lo(ds)), (a1, ds, lo(ds)), (a1, de, lo(de)), (a0, de, lo(de)),
                     (a0, ds, top), (a1, ds, top), (a1, de, top), (a0, de, top)], step)
    e = 0.06 * s
    sf.hexa(gc, [(a0, da - e, za - 0.12), (a1, da - e, za - 0.12), (a1, db + e, zb - 0.12), (a0, db + e, zb - 0.12),
                 (a0, da - e, za), (a1, da - e, za), (a1, db + e, zb), (a0, db + e, zb)], 'concrete')
    if rail is not None:
        h = 0.94
        sf.beam(gd, (rail, da, za + h), (rail, db, zb + h), 0.05, 0.05, 'handrail')
        for i in range(1, n):
            dc = da + s * (i - 0.5) * going
            sf.beam(gd, (rail, dc, za + i * r), (rail, dc, pitch(dc) + h), 0.018, 0.018, 'metal_dark')
        sf.hexa(gc, [(rail - 0.02, da, za), (rail + 0.02, da, za), (rail + 0.02, db, zb), (rail - 0.02, db, zb),
                     (rail - 0.02, da, za + 1.1), (rail + 0.02, da, za + 1.1), (rail + 0.02, db, zb + 1.1), (rail - 0.02, db, zb + 1.1)], 'concrete')


def build_stair(k, name):
    """One stair hall (sheets AR-3 and AR-6): two street doors; the left door opens on the flight down to the
    basement, the right door (set back 1.19 m behind an open porch) on the flight up; flights with a turn of 180
    degrees to the 2nd and the 3rd floor; a window above each mid landing."""
    st = STAIRS[name]
    sf = Frame(k, st.pl)
    gs, gd, gc = k.GEO['solid'], k.GEO['deco'], k.GEO['col']
    W, pL, pR, rb = st.W, st.pL, st.pR, st.rb
    F1 = FLOOR['F1']
    n_blk = name[1]
    land = lambda kk, c, n: 'terrazzo' if kk == '+z' else ('stair_ceiling' if kk == '-z' else 'concrete')

    def shell(kk, c, n):
        """The door wall and the two walls that stand out of the facade: brick outside, plaster in the stair hall."""
        x, y, z = plan_of(c)
        if abs(n[2]) > 0.5:
            return 'flashing' if z > PARAPET - 0.01 else 'concrete'
        a, d = st.local_dir(plan_dir(n))
        ca = x - st.left if st.long else st.left - y
        inner = 'whitewash' if z < ENTRY - 0.2 else 'k18_stairpaint'
        outer = 'plinth' if z < F1 else 'k18_brick'
        if abs(a) > 0.5:
            if abs(ca) < 0.02:                       # the left wall of the hall; an end of the door wall is hidden
                return inner if a > 0 else None
            if abs(ca - W) < 0.02:
                return inner if a < 0 else None
            return 'k18_brick' if 0 < ca < W else outer      # the reveal of a door or a window; the side of the hall
        if ca < 0 or ca > W:
            return None if d > 0 else outer          # a side wall: against the block, or its end to the street
        # On the long row the wall between the red brick returns is
        # faced in crushed stone. Leave the wing and the reveals alone.
        if st.long and d < -0.5 and z >= F1:
            return 'k18_panel'
        return inner if d > 0 else outer

    top = PARAPET
    if st.long:
        for a0, a1 in ((-SIDE, 0.0), (W, W + SIDE)):
            for z0, z1 in ((BASE, F1), (F1, top)):
                sf.box(gs, a0, a1, -1.2, 0.0, z0, z1, shell)
        # Folded metal over the projecting stair front. The brick returns
        # already reach the roof, so the band sits on their outer faces.
        sf.box(gd, -SIDE, W + SIDE, -1.26, -1.20, 7.72, 7.88, 'galvanized', skip=('+x',))
        sf.box(gd, 0.0, W, -1.20, D_WALL0, 7.72, 7.88, 'galvanized', skip=('-x', '+x', '-y', '+y'))
    # the wall with the street doors and the stair windows
    door_top = ENTRY + 2.0
    left_door, right_port = (0.06, 1.06), (W - 1.10, W - 0.10)
    ww = min(1.67, W - 0.7)
    wins = [((W - ww) / 2, (W + ww) / 2, MID[f] + 0.50, MID[f] + 1.10) for f in MID]
    wall_with_holes(sf, gs, 0.0, W, D_WALL0, D_WALL1, BASE, top,
                    [(*left_door, ENTRY, door_top), (*right_port, ENTRY, door_top)] + wins, shell, cuts=(F1,))
    for a0, a1, z0, z1 in wins:
        k.window_unit(sf, True, (D_WALL0 + D_WALL1) / 2 - 0.026, 1, a0, a1, z0, z1)
    # entrance level: left a landing and the flight down, right the porch behind the open doorway, the door of the
    # stairs and 6 risers up to the 1st floor
    sf.box(gs, 0.0, pL, D_WALL1, 0.0, ENTRY - 0.15, ENTRY, land)
    sf.box(gs, 0.0, pL, -0.06, 0.0, BASE, ENTRY - 0.15, 'whitewash')
    sf.box(gs, pR, W, D_WALL1, 1.33, ENTRY - 0.15, ENTRY, land)
    flight(k, sf, (pR, W), 1.33, ENTRY, D_MAIN, F1, 6, blocks=ENTRY - 0.15)
    sf.box(gs, pR, W, D_MAIN - 0.10, D_MAIN, BASE, CEIL['B1'], 'whitewash')
    flight(k, sf, (0.0, pL), 3.0, BASE, 0.0, ENTRY, 11, blocks=BASE)
    part = lambda kk, c, n: 'concrete' if abs(n[2]) > 0.5 else ('whitewash' if c[2] - DZ < ENTRY - 0.2 else 'k18_stairpaint')
    sf.box(gs, pL, pR, D_WALL1, D_MID, BASE, MID['F1'] - 0.14, part)
    sf.hexa(gs, [(pL, D_MID, BASE), (pR, D_MID, BASE), (pR, D_MAIN, BASE), (pL, D_MAIN, BASE),
                 (pL, D_MID, MID['F1']), (pR, D_MID, MID['F1']), (pR, D_MAIN, F1), (pL, D_MAIN, F1)], part)
    # the door of the stairs, 1.19 m behind the doorway, under the edge of the mid landing
    dw0, dw1 = 0.211, 0.312
    stair_door = (W - 1.12, W - 0.12)
    wall_with_holes(sf, gs, pR, W, dw0, dw1, ENTRY, MID['F1'] - 0.14, [(*stair_door, ENTRY, door_top)], 'k18_stairpaint')
    k.door_leaf(f'door_K{n_blk}_entrance', sf, True, (dw0 + dw1) / 2, stair_door[0] + 0.02, stair_door[1] - 0.02, ENTRY, door_top - 0.03,
                (dw0 + dw1) / 2, 0.05, 'k18_door', (0, 1), 'entrance')
    k.door_leaf(f'door_K{n_blk}_cellar', sf, True, (D_WALL0 + D_WALL1) / 2, left_door[0] + 0.02, left_door[1] - 0.02, ENTRY, door_top - 0.03,
                (D_WALL0 + D_WALL1) / 2, 0.05, 'k18_door', (0, -1), 'basement')
    # flights and mid landings
    for lvl, nxt in (('F1', 'F2'), ('F2', 'F3')):
        z, zm, zn = FLOOR[lvl], MID[lvl], FLOOR[nxt]
        flight(k, sf, (0.02, pL), D_MAIN, z, D_MID, zm, 9, rail=pL + 0.05)
        sf.box(gs, 0.0, W, D_WALL1, D_MID, zm - 0.14, zm, land)
        flight(k, sf, (rb, W - 0.02), D_MID, zm, D_MAIN, zn, 9, rail=rb)
        rails = [(pL, rb, D_MID, zm), (pL if nxt == 'F2' else 0.05, rb, D_MAIN, zn)]
        for a0, a1, d, zr in rails:
            sf.beam(gd, (a0, d, zr + 0.94), (a1, d, zr + 0.94), 0.05, 0.05, 'handrail')
            for i in range(int((a1 - a0) / 0.15)):
                a = a0 + 0.1 + i * 0.15
                if a < a1:
                    sf.box(gd, a - 0.009, a + 0.009, d - 0.009, d + 0.009, zr, zr + 0.94, 'metal_dark')
            sf.box(gc, a0, a1, d - 0.02, d + 0.02, zr, zr + 1.1, 'concrete')
    # porch with one step, a thin canopy with a metal edge above the doors
    pa0, pa1 = (-SIDE, W + SIDE) if st.long else (0.0, W + 0.38)
    d_face = -1.2 if st.long else D_WALL0
    porch = lambda kk, c, n: 'porch' if kk != '-z' else None
    sf.box(gs, pa0, pa1, -3.10, d_face, GROUND - 0.05, ENTRY, porch)
    if st.long:
        sf.box(gs, 0.0, W, d_face, D_WALL0, GROUND - 0.05, ENTRY, porch)
    sf.box(gs, pa0, pa1, -3.40, -3.10, GROUND - 0.05, ENTRY - 0.15, porch)
    sf.box(gs, pa0 - 0.08, pa1 + 0.08, -2.90, d_face, 1.82, 1.92, lambda kk, c, n: 'galvanized' if abs(n[2]) < 0.5 else 'concrete')


def build_hatch(k, name):
    """The roof hatch of a stair hall (owner request): a curb round the opening in the roof slab, a galvanized lid on
    it (a door of the kind 'hatch', 105 degrees) and a vertical ladder from the 3rd floor landing at the edge of the
    opening next to the rail of the landing (as in house 16). The climber faces the rail (-d) and steps off forward
    onto the roof over the stair well; the lid is hinged on the far edge (+d), behind the climber."""
    st = STAIRS[name]
    sf = Frame(k, st.pl)
    gs, gd = k.GEO['solid'], k.GEO['deco']
    (a0, a1), (d0, d1), o = HATCH_A, HATCH_D, HATCH_T
    curb = lambda kk, c, n: 'flashing' if kk == '+z' else 'concrete'
    for r in ((a0 - o, a1 + o, d0 - o, d0), (a0 - o, a1 + o, d1, d1 + o), (a0 - o, a0, d0, d1), (a1, a1 + o, d0, d1)):
        sf.box(gs, *r, CEIL['F3'], HATCH_CURB, curb)

    def world(a0, a1, d0, d1):
        p, q = sf.P(a0, d0, 0.0), sf.P(a1, d1, 0.0)
        return min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1])

    def side(v):
        """The Blender side ('-x', '+x', '-y', '+y') of a local direction (a, d)."""
        x, y, _ = sf.V((*v, 0.0))
        return ('+x' if x > 0 else '-x') if abs(x) > abs(y) else ('+y' if y > 0 else '-y')

    e = o + 0.02      # the lid overhangs the curb by 0.02
    k.hatch_lid(f'door_K{name[1]}_RF_hatch', *world(a0 - e, a1 + e, d0 - e, d1 + e), HATCH_CURB + DZ, HATCH_CURB + DZ + 0.04,
                side((0, 1)), 105.0, 'galvanized')
    k.ladder(gd, *world(a0, a1, d0, d1), side((0, -1)), FLOOR['F3'] + DZ, HATCH_CURB + DZ - 0.06, HATCH_CURB + DZ + 0.05, 1)


def facade_drains(k, fr):
    """Galvanized leaders at the three inside corners of the stepped street wall."""
    gd = k.GEO['deco']
    # Shallow gutters along the entrance eaves, divided by the brick ribs.
    # The left end of each run starts beyond the previous stepped return.
    for i, name in enumerate(LONG):
        block = BLOCKS[name]
        y = block['front']
        start = BLOCKS[LONG[i - 1]]['x'][1] + 0.199 if i else block['x'][0] + 0.025
        a, b = block['stair']
        # In Blender, sheet x is -Y. Omit the ends against the stair
        # piers and the hopper 199 mm past the previous return.
        fr.box(gd, start, a - SIDE, y - 0.126, y, ROOF - 0.08, ROOF + 0.035,
               'flashing', skip=('+x', '-y', '+y') if i else ('+x', '-y'))
        fr.box(gd, b + SIDE, block['x'][1] - 0.025, y - 0.126, y, ROOF - 0.08, ROOF + 0.035,
               'flashing', skip=('+x', '+y'))
    for left, right in zip(LONG, LONG[1:]):
        # The previous block ends at a brick return. Keep both faces clear
        # of its corner and stay inside the solid pier before the first window.
        edge = BLOCKS[left]['x'][1]
        x, y = edge + 0.115, BLOCKS[right]['front']
        # A separate piece per floor keeps the pipe in the same visibility
        # cell as the wall. The two hidden end faces at each joint are omitted.
        levels = (GROUND + 0.30, FLOOR['F2'] - 0.22, FLOOR['F3'] - 0.26, ROOF - 0.11)
        for i, (a, b) in enumerate(zip(levels, levels[1:])):
            skip = ('-z', '+z') if i else ('+z',)
            fr.box(gd, x - 0.045, x + 0.045, y - 0.14, y - 0.05, a, b, 'galvanized', skip=skip)
            fr.box(gd, x - 0.06, x + 0.06, y - 0.152, y + 0.003, b - 0.48, b - 0.438, 'flashing', skip=('+x',))
        fr.box(gd, x - 0.084, x + 0.084, y - 0.19, y + 0.003, levels[-1], ROOF + 0.055,
               'galvanized', skip=('+x',))


# The photograph of the long loggia side shows an uneven mixture of open
# balconies and later enclosures. Keys are (block, bay number, floor). The wing
# has two wide visual groups. Each group consists of two bays from sheet AR-3.
# The ground-floor wing remains open, the middle floor is enclosed, and the
# upper floor is enclosed on the right. B1's red replacement panel is retained.
LOGGIA_GLAZING = {
    'B1': {'F2': (1, 2, 3), 'F3': (0, 2, 3, 4)},
    'B2': {'F2': (0, 1, 3), 'F3': (0, 1, 3, 4)},
    'B3': {'F2': (0, 2, 4), 'F3': (1, 2, 3)},
    'B4': {'F2': (0, 2, 3), 'F3': (0, 1, 3, 4)},
}


def loggia_glazing(k, fr, lg, u0, u1, floor, green=False):
    """Draw an enclosure and defer its panes until all existing IDs exist.

    k.EXTRA_PANES holds the standard pane dictionaries in world coordinates,
    with h=1. The main exporter appends and numbers them after all legacy
    panes, including the quarter, without renumbering an existing window.
    """
    z0 = FLOOR[floor] + 1.087
    z1 = {'F1': FLOOR['F2'] - 0.16, 'F2': FLOOR['F3'] - 0.16, 'F3': ROOF - 0.16}[floor]
    line = lg['wall'] + lg['out'] * (lg['depth'] - 0.04)
    first_face = len(k.GEO['deco'].F)
    first_pane = len(k.PANES)
    k.window_unit(fr, lg['axis'] == 0, line, -lg['out'], u0 + 0.015, u1 - 0.015,
                  z0, z1, style='loggia')
    if green:
        for i in range(first_face, len(k.GEO['deco'].M)):
            if k.GEO['deco'].M[i] in ('frame', 'sash'):
                k.GEO['deco'].M[i] = 'k18_frame_green'
    if not hasattr(k, 'EXTRA_PANES'):
        k.EXTRA_PANES = []
    k.EXTRA_PANES.extend(dict(pane, h=1) for pane in k.PANES[first_pane:])
    del k.PANES[first_pane:]


def build_loggias(k, fr):
    """The sheet's bays, with the loggia fronts recorded in the photographs."""
    gs, gd = k.GEO['solid'], k.GEO['deco']
    pier = lambda kk, c, n: None if abs(n[2]) > 0.5 else ('plinth' if c[2] - DZ < FLOOR['F1'] else 'k18_brick')
    for lg in LOGGIAS:
        wing_end = lg['block'] == 'B5' and lg['axis'] == 0
        edges = [lg['lo']] + [v for b in lg['bays'] for v in b] + [lg['hi']]
        for i, (u0, u1) in enumerate(zip(edges[0::2], edges[1::2])):
            if u1 - u0 > 0.02:
                # The quarter divisions remain structural, but stop behind the
                # screens. The two central supports and the end piers continue
                # to the front, as on the photographed wing.
                intermediate = wing_end and i in (1, 3)
                depth = lg['depth'] - 0.16 if intermediate else lg['depth'] + 0.06
                x0, y0, x1, y1 = lrect(lg, u0, u1, 0.0, depth)
                facing = (lambda kk, c, n: None if abs(n[2]) > 0.5 else
                          ('k18_recess' if c[2] - DZ < FLOOR['F1'] else 'k18_shield')) if intermediate else pier
                fr.box(gs, x0, x1, y0, y1, GROUND - 0.3, FLOOR['F1'], facing)
                fr.box(gs, x0, x1, y0, y1, FLOOR['F1'], CEIL['F3'], facing)
                if intermediate:
                    # Fill the screen and its cap across the narrow joint.
                    # The piers remain behind this finish and hold their slabs.
                    for f in FLOOR.values():
                        x0, y0, x1, y1 = lrect(lg, u0, u1, lg['depth'] - 0.147, lg['depth'])
                        fr.box(gs, x0, x1, y0, y1, f + 0.06, f + 1.05, 'k18_shield', skip=('-y', '+y'))
                        x0, y0, x1, y1 = lrect(lg, u0, u1, lg['depth'] - 0.11, lg['depth'])
                        fr.box(gd, x0, x1, y0, y1, f + 1.05, f + 1.087, 'metal_dark', skip=('-z', '-y', '+y'))
        for bi, (u0, u1) in enumerate(lg['bays']):
            # The base on the wing end is back in the shadow of the slab.
            # Other sides retain their original plinth.
            d1 = lg['depth'] - 0.55 if wing_end else lg['depth']
            x0, y0, x1, y1 = lrect(lg, u0, u1, d1 - 0.15, d1)
            fr.box(gs, x0, x1, y0, y1, GROUND - 0.3, FLOOR['F1'] - 0.16,
                   'k18_recess' if wing_end else 'plinth', skip=('-z',))
            for floor, f in FLOOR.items():
                x0, y0, x1, y1 = lrect(lg, u0, u1, 0.0, lg['depth'])
                fr.box(gs, x0, x1, y0, y1, f - 0.16, f - 0.02, 'concrete')
                x0, y0, x1, y1 = lrect(lg, u0, u1, lg['depth'] - 0.147, lg['depth'])
                screen = 'k18_shield'
                if lg['block'] == 'B1' and floor == 'F3' and bi >= len(lg['bays']) - 2:
                    screen = lambda side, c, n: 'wt_red' if side == '+x' else 'k18_shield'
                fr.box(gs, x0, x1, y0, y1, f + 0.06, f + 1.05, screen)
                x0, y0, x1, y1 = lrect(lg, u0 + 0.008, u1 - 0.008, lg['depth'] - 0.11, lg['depth'])
                fr.box(gd, x0, x1, y0, y1, f + 1.05, f + 1.087, 'metal_dark', skip=('-z',))
                glazed = (wing_end and (floor == 'F2' or (floor == 'F3' and bi < 2)))
                if lg['block'] in LONG:
                    glazed = bi in LOGGIA_GLAZING[lg['block']].get(floor, ())
                if glazed:
                    loggia_glazing(k, fr, lg, u0, u1, floor,
                                   green=wing_end and floor == 'F2' and bi >= 2)
    x0, y0, x1, y1 = CONNECTOR
    for z0, z1 in ((GROUND - 0.3, FLOOR['F1']), (FLOOR['F1'], CEIL['F3'])):
        fr.box(gs, x0, x1, y0, y1, z0, z1, pier)


# ----------------------------------------------------------------------------- lamps, switches, panels

BULB_H, PANEL_H = 2.20, 1.40          # the landing bulb and the centre of the panel above the floor, as in house 16
PANEL_W, PANEL_D = 0.74, 0.11         # the body of the panel
SWITCH_HALF = 0.041                   # half of the plate of a switch
BATHS = ('Санузел', 'Туалет', 'Ванная')      # their switch is outside, beside the door


def wall_faces(k, L):
    """Room number -> [(axis, sign, line, lo, hi)]: the wall faces of the room without the door and window openings.
    axis 0: the face is on sheet x = line and goes from y = lo to y = hi; `sign` is its normal (into the room)."""
    acc = defaultdict(list)
    boundary(k.np, L.solid & (L.hid < 0), L.lab, acc, 0)
    g, out = L.grid, defaultdict(list)
    for axis, sign, line, a, b, tag in acc:
        if tag > 0:
            across, along = (g.xs, g.ys) if axis == 0 else (g.ys, g.xs)
            out[tag].append((axis, sign, across[line], along[a], along[b]))
    return out


def open_leaves(L):
    """Room number -> [(x0, y0, x1, y1)]: the open leaf of each door of the room, a line from the hinge into the room.
    `door_leaf` puts the hinge at the end of the opening with the smaller coordinate; the game opens a leaf away
    from the player, so it can stand on each side."""
    out = defaultdict(list)
    for h in L.holes:
        if h['kind'] in ('door', 'apt_door', 'balcony'):
            x0, y0, x1, y1 = h['rect']
            for side, r in enumerate(h['sides']):
                s = 1 if side else -1
                if r and h['along_x']:
                    f = y1 if side else y0
                    out[r].append((x0, f, x0, f + s * (x1 - x0)))
                elif r:
                    f = x1 if side else x0
                    out[r].append((f, y0, f + s * (y1 - y0), y0))
    return out


def seg_dist(p, s):
    ax, ay, bx, by = s
    dx, dy = bx - ax, by - ay
    t = min(1.0, max(0.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / ((dx * dx + dy * dy) or 1.0)))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def wall_spot(faces, target, half, want=None, ok=None, leaves=(), taken=(), penalty=None):
    """The place on the wall faces `faces` for a fixture of the half width `half`, nearest to the sheet point
    `target`: (cost, (x, y), (nx, ny)) or None. The fixture is whole on one face (not on an opening, not across a
    corner), not behind an open leaf and not on another fixture (`taken`). `want`: the normal that is better;
    `ok(x, y)`: a test of the centre and of the two ends; `penalty((x, y))`: more cost."""
    best, m = None, half + 0.03
    for axis, sign, line, lo, hi in faces:
        if hi - lo < 2 * m:
            continue
        n = (sign, 0) if axis == 0 else (0, sign)
        t = min(max(target[1 - axis], lo + m), hi - m)
        us = {lo + m + i * 0.02 for i in range(int((hi - lo - 2 * m) / 0.02) + 1)} | {t, hi - m}
        for u in sorted(us):
            p = (line, u) if axis == 0 else (u, line)
            cost = math.hypot(p[0] - target[0], p[1] - target[1]) + (0.35 if want and n != want else 0.0) + (penalty(p) if penalty else 0.0)
            if best and cost >= best[0]:
                continue
            ends = [(line, u - half), (line, u + half)] if axis == 0 else [(u - half, line), (u + half, line)]
            if ok and not all(ok(*q) for q in [p] + ends):
                continue
            if any(seg_dist(p, s) < half + 0.11 for s in leaves) or any(math.hypot(p[0] - q[0], p[1] - q[1]) < 2 * half + 0.08 for q in taken):
                continue
            best = (cost, p, n)
    return best


def room_ways(L, roots):
    """Room number -> (door, room before it, number of doors from a stair hall): the way from the stair halls."""
    links = defaultdict(list)
    for h in L.holes:
        a, b = h['sides']
        if h['kind'] in ('door', 'open', 'apt_door') and a and b and a != b:
            links[a].append((h, b))
            links[b].append((h, a))
    way, todo = {r: (None, 0, 0) for r in roots}, deque(roots)
    while todo:
        r = todo.popleft()
        for h, o in links[r]:
            if o not in way:
                way[o] = (h, r, way[r][2] + 1)
                todo.append(o)
    return way, links


def place_lights(k, fr):
    """Lamps, wall switches and stair panels of house 18, after those of house 16 in the lists of build_k16.py (the
    index of each is a number of the game server: the order here is a contract). Points are game points; `h` = 1 is
    the house, `sec` the block.
    - each room of a flat: one lamp at the ceiling, in the middle of the largest rectangle of the room, with the kinds
      of house 16 (`lamp_kind`); one switch at the door on the way from the landing, on the latch side, in the room
      (bathrooms: outside, as in house 16);
    - each landing: a bulb on the wall and the panel below it; the basement: a bulb at the foot of the stairs and in
      each store room that is a way to other rooms, all on one switch at the foot of the stairs;
    - a lamp under each canopy."""
    LAMPS, SWITCHES, PANELS = k.LAMPS, k.SWITCHES, k.PANELS
    n0 = (len(LAMPS), len(SWITCHES), len(PANELS))
    gc = k.GEO['col']
    gp = lambda x, y, z: [round(y + AX, 3), round(z + DZ, 3), round(x + BZ, 3)]
    turn = lambda n: round(math.atan2(n[1], n[0]), 3)           # sheet normal -> turn of the model about the vertical
    grect = lambda q: [round(q[1] + AX, 3), round(q[3] + AX, 3), round(q[0] + BZ, 3), round(q[2] + BZ, 3)]
    out = lambda p, n, d=0.001: (p[0] + n[0] * d, p[1] + n[1] * d)
    crc = lambda s: k.zlib.crc32(s.encode()) / 2**32

    def lamp(kind, p, r, lvl, sec, apt, name, rooms, sw, **flags):
        LAMPS.append(dict(k=kind, p=p, r=r, lvl=lvl, apt=apt, name=name, rooms=rooms, sw=sw, h=1, sec=sec, **flags))
        return len(LAMPS) - 1

    def switch(p, n, lamps):
        SWITCHES.append(dict(p=p, r=turn(n), lamps=lamps, h=1))

    plan, misses, moved = {}, [], []     # `moved`: the switches that are not within 0.3 m of the latch on the wall of the door
    for lvl in LEVELS:
        L, names = STATE['plan'][lvl]
        halls = {n: int(L.lab[L.grid.cell(*st.pl(st.W / 2, st.land - 0.3))]) for n, st in STAIRS.items()}
        way, links = room_ways(L, list(halls.values()))
        plan[lvl] = dict(L=L, names=names, halls=halls, way=way, links=links, faces=wall_faces(k, L), leaves=open_leaves(L), taken=[])

    def spot(q, r, target, half, what, **kw):
        s = wall_spot(q['faces'][r], target, half, leaves=q['leaves'][r], taken=q['taken'], **kw)
        if s is None:
            misses.append(f'{what} room {r}')
            return None
        q['taken'].append(s[1])
        return s

    def door_switch(q, h, r, what):
        """The place of a switch in room `r` at its door `h`: on the wall of the door, 0.15 m from the latch."""
        x0, y0, x1, y1 = h['rect']
        s = 1 if h['sides'][1] == r else -1
        if h['along_x']:
            target, want, hinge, u = (x1 + 0.15, y1 if s > 0 else y0), (0, s), x0, 0
        else:
            target, want, hinge, u = (x1 if s > 0 else x0, y1 + 0.15), (s, 0), y0, 1
        behind = (lambda p: 1.0 if p[u] < hinge else 0.0) if h['kind'] != 'open' else None
        s = spot(q, r, target, SWITCH_HALF, what, want=want, penalty=behind)
        if s and s[0] > 0.3:
            moved.append((what, round(s[0], 2)))
        return s

    for name, st in STAIRS.items():
        local = (lambda x, y, st=st: (x - st.left, y - st.front) if st.long else (st.left - y, x - st.front))      # sheet -> (a, d)
        into = (0, -1) if st.long else (-1, 0)       # the normal of the wall at the end of the landing
        hall = [grect(st.rect(0.0, st.W, D_WALL1, st.land))]
        for col, lvl in enumerate(LEVELS):
            q = plan[lvl]
            L, names, rs = q['L'], q['names'], q['halls'][name]
            if lvl == 'B1':
                # the foot of the stairs: the flight comes down at d = 3.0 along the left wall
                at_foot = lambda x, y: local(x, y)[1] >= 3.1
                sw = len(SWITCHES)
                s = spot(q, rs, st.pl(0.5, st.land), 0.08, f'{name} basement bulb', want=into, ok=at_foot)
                ids = [lamp('bulb_wall', gp(*out(s[1], s[2]), BASE + 1.85), turn(s[2]), lvl, name, None, 'Спуск', hall, sw, stair=True, column=0)]
                # the store rooms on the way to other rooms, nearest to this stair hall
                for r in sorted(q['way'], key=lambda r: (q['way'][r][2], r)):
                    door, before, steps = q['way'][r]
                    root = r
                    while q['way'][root][0] is not None:
                        root = q['way'][root][1]
                    if root != rs or not steps or (steps > 1 and len(q['links'][r]) < 2):
                        continue
                    rects = L.region_rects(r)
                    c = ((rects[0][0] + rects[0][2]) / 2, (rects[0][1] + rects[0][3]) / 2)
                    s = spot(q, r, c, 0.08, f'{name} basement bulb')
                    if s:
                        ids.append(lamp('bulb_wall', gp(*out(s[1], s[2]), BASE + 1.85), turn(s[2]), lvl, name, None, names[r]['name'],
                                        [grect(v) for v in rects], sw))
                s = spot(q, rs, st.pl(0.0, 3.4), SWITCH_HALF, f'{name} basement switch', want=(1, 0) if st.long else (0, -1), ok=at_foot)
                switch(gp(*out(s[1], s[2]), BASE + k.SW_H), s[2], ids)
                continue
            flats = sorted(((info['apt'], info['name'], r) for r, info in names.items() if info['apt'] and info['apt'].startswith(f'{name}-{lvl}-')),
                           key=lambda t: ('LMR'.index(t[0][-1]), t[1], t[2]))
            for apt, room, r in flats:
                rects = L.region_rects(r)
                x0, y0, x1, y1 = rects[0]
                kind = k.lamp_kind(apt, 'Душ' if room == 'Ванная' else room)
                if kind.startswith('fluor') and max(x1 - x0, y1 - y0) < 1.6:
                    kind = 'plafond'
                # a tube lies along the long side of the room; a chandelier has a turn of its own, as in house 16
                turn_ = crc(f'{apt}:{room}') * 2 * math.pi / 5 if kind == 'chandelier' else math.pi / 2 if kind.startswith('fluor') and x1 - x0 > y1 - y0 else 0.0
                door, before, _ = q['way'].get(r, (None, 0, 0))
                where = before if room in BATHS else r
                s = door_switch(q, door, where, f'{apt} {room} switch') if door else None
                if s is None:       # no door from the landing reaches the room, or its walls have no free place
                    misses.append(f'{apt} {room}: switch not at the door')
                    s = spot(q, r, ((x0 + x1) / 2, (y0 + y1) / 2), SWITCH_HALF, f'{apt} {room} switch')
                i = lamp(kind, gp((x0 + x1) / 2, (y0 + y1) / 2, CEIL[lvl]), round(turn_, 3), lvl, name, apt, room, [grect(v) for v in rects], len(SWITCHES))
                switch(gp(*out(s[1], s[2]), FLOOR[lvl] + k.SW_H), s[2], [i])
            # the landing: the panel on the wall at its end, beside the door straight ahead; the bulb above the panel
            on_landing = lambda x, y: local(x, y)[1] >= D_MAIN + 0.05
            s = spot(q, rs, st.pl(0.752 * st.W - 0.9, st.land), PANEL_W / 2 + 0.04, f'{name} {lvl} panel', want=into, ok=on_landing)
            (px, py), n = s[1], s[2]
            dead = dict(dead=True) if k.zlib.crc32(f'dead:K18:{name}:{lvl}'.encode()) % 100 < 12 else {}
            lamp('bulb_wall', gp(*out(s[1], n), FLOOR[lvl] + BULB_H), turn(n), lvl, name, None, 'Площадка', hall, -1, stair=True, column=col, **dead)
            PANELS.append(dict(p=gp(*out(s[1], n), FLOOR[lvl] + PANEL_H), r=turn(n), h=1, sec=name, lvl=lvl))
            # collision of the body, 5 mm clear of the wall; the leaves open and close in the game (lights.js)
            w = PANEL_W / 2
            xs = sorted((px - n[1] * w + n[0] * 0.005, px + n[1] * w + n[0] * (0.005 + PANEL_D)))
            ys = sorted((py - n[0] * w + n[1] * 0.005, py + n[0] * w + n[1] * (0.005 + PANEL_D)))
            fr.box(gc, xs[0], xs[1], ys[0], ys[1], FLOOR[lvl] + PANEL_H - 0.46, FLOOR[lvl] + PANEL_H + 0.46, 'metal_dark')
    for name, st in STAIRS.items():      # under the canopy of each entrance; the long side of the lamp along the facade
        x, y = st.pl(st.W / 2, -2.0)
        lamp('bulkhead', gp(x, y, 1.82), round(math.pi / 2, 3) if st.long else 0.0, 'F1', name, None, 'Подъезд', [], -1, out=True)
    print('K18 lamps', len(LAMPS) - n0[0], 'switches', len(SWITCHES) - n0[1], 'panels', len(PANELS) - n0[2], 'without a place', misses)
    print('K18 switches away from the latch', len(moved), sorted(set(c for _, c in moved)), sorted({w.split(' ', 1)[1] for w, _ in moved}))


DRIVE = (5.75, 11.75)        # Blender Y of the drive in front of house 16 (build_k16.py)
ROAD = (72.0, 78.0)          # Blender X of the road between the two houses (OpenStreetMap: way 716932375)


def pads():
    """Blender rectangles (X0, X1, Y0, Y1) of the pads from each porch to its road: the road between the houses (ROAD)
    or the drive along the wing (DRIVE). A pad starts at the front step of the porch (build_stair)."""
    out = []
    for st in STAIRS.values():
        pa0, pa1 = (-SIDE, st.W + SIDE) if st.long else (0.0, st.W + 0.38)
        x0, y0, x1, y1 = st.rect(pa0, pa1, -3.40, -3.10)
        X0, X1, Y0, Y1 = y0 + AX, y1 + AX, -(x1 + BZ), -(x0 + BZ)
        if X0 > 79 and Y1 < 2.0:          # a long block: to the road between the houses
            out.append((ROAD[1], X0, Y0, Y1))
        else:                              # the wing: to the drive
            out.append((X0, X1, Y1, DRIVE[0]))
    return out


def build_site(k):
    """The pads from the porches to the roads. The roads are a part of the ground (build_site.py)."""
    gd = k.GEO['deco']
    G = GROUND + DZ
    asphalt = lambda kk, c, n: 'asphalt' if kk == '+z' else None
    for X0, X1, Y0, Y1 in pads():
        k.box(gd, X0, X1, Y0, Y1, G, G + 0.012, asphalt)


def platform():
    """Game rectangles [x0, z0, x1, z1] where the ground is the ground of the house (GROUND + DZ): the walls, the
    porches and the loggias with 1.5 m round them, and the pads (build_site.py `levels`)."""
    rects = [world(r) for r in list(FOOTPRINT) + [STAIRS[n].rect(-SIDE, STAIRS[n].W + SIDE, -3.4, 0.0) for n in BLOCKS]]
    rects += [world(lrect(lg, lg['lo'], lg['hi'], 0.0, lg['depth'])) for lg in LOGGIAS]
    out = [[x0 - 1.5, z0 - 1.5, x1 + 1.5, z1 + 1.5] for x0, z0, x1, z1 in rects]
    return out + [[X0 - 0.3, -Y1 - 0.3, X1 + 0.3, -Y0 + 0.3] for X0, X1, Y0, Y1 in pads()]


def ground_holes():
    """Blender rectangles (X0, X1, Y0, Y1) of the basement: the ground of the site is open there."""
    return [(y0 + AX, y1 + AX, -(x1 + BZ), -(x0 + BZ)) for x0, y0, x1, y1 in FOOTPRINT]


def build(k):
    """Builds the house with the tools of build_k16.py (`k`: its names). The geometry goes to STATE['geo'], apart from
    the geometry of house 16; the doors, the window panes and the materials go to the lists of build_k16.py."""
    k.MATDEF['k18_stairpaint'] = ('stairpaint', (4.0, 2.8, FLOOR['F1'] + DZ), 0.7, 0, 'stairpaint_n', None)    # the band at F1 + 1.5 m
    saved = dict(k.GEO)
    k.GEO.clear()
    STATE.update(levels={}, apartments={}, plan={})
    fr = Frame(k)
    for lvl in LEVELS:
        build_level(k, fr, lvl)
    build_slabs(k, fr)
    for name in BLOCKS:
        build_stair(k, name)
        build_hatch(k, name)
    build_loggias(k, fr)
    facade_drains(k, fr)
    build_site(k)
    place_lights(k, fr)
    k.FURN.house_grid(k, fr, globals(), 1)      # furniture of the flats (build_furniture.py); after the lamps and switches
    STATE['geo'] = dict(k.GEO)
    k.GEO.clear()
    k.GEO.update(saved)
    per = defaultdict(lambda: defaultdict(int))
    for a, v in STATE['apartments'].items():
        per[a.split('-')[1]][v['rooms']] += 1
    print('K18 apartments', len(STATE['apartments']), {f: dict(c) for f, c in sorted(per.items())})
    print('K18 faces', {n: len(g.F) for n, g in STATE['geo'].items()})


CELL_Z = [FLOOR['F1'] - 0.23, FLOOR['F2'] - 0.22, FLOOR['F3'] - 0.26, CEIL['F3'] - 0.01]


def objects(k):
    """(object name, Geo): the static geometry in cells of one block and one level, for the frustum culling of the
    game. The names start with K: the holes and the collapse of house 16 do not touch these cells (destruction.js)."""
    out = []
    for kind in ('solid', 'deco'):
        cells = defaultdict(k.Geo)
        g = STATE['geo'].get(kind)
        for i, f in enumerate(g.F if g else []):
            pts = [g.V[v] for v in f]
            x, y, z = plan_of([sum(p[a] for p in pts) / len(pts) for a in range(3)])
            blk = block_at(x, y)
            inside = any(q[0] - 0.5 < x < q[2] + 0.5 and q[1] - 3.5 < y < q[3] + 1.5 for q in FOOTPRINT)
            lvl = 'site' if not inside else ['B1', 'F1', 'F2', 'F3', 'RF'][sum(z >= c for c in CELL_Z)]
            o = cells[f'K{blk[1]}_{lvl}']
            b = len(o.V)
            o.V.extend(pts)
            o.UV.extend(g.UV[v] for v in f)
            o.F.append(tuple(range(b, b + len(f))))
            o.M.append(g.M[i])
        out += [(f'{kind}__{key}', c) for key, c in sorted(cells.items())]
    if 'col' in STATE['geo']:
        out.append(('col__K18', STATE['geo']['col']))
    return out


def world(r):
    """Sheet rectangle (x0, y0, x1, y1) -> game rectangle [x0, z0, x1, z1]."""
    return [round(r[1] + AX, 3), round(r[0] + BZ, 3), round(r[3] + AX, 3), round(r[2] + BZ, 3)]


def meta():
    """Data of the house for the game (k16_meta.json, key `k18`). The rectangles are [x0, z0, x1, z1] in game
    coordinates."""
    inside = list(FOOTPRINT) + [STAIRS[n].rect(-SIDE, STAIRS[n].W + SIDE, -1.2, 0.0) for n in LONG]
    blocks = {}
    for name in BLOCKS:
        qs = boxes_of(name)
        blocks[name] = world((min(q[0] for q in qs), min(q[1] for q in qs), max(q[2] for q in qs), max(q[3] for q in qs)))
    return dict(
        name='Kalkūnes iela 18',
        boxes=[world(r) for r in inside],
        loggias=[world(lrect(lg, lg['lo'], lg['hi'], 0.0, lg['depth'])) for lg in LOGGIAS],
        blocks=blocks,
        roof=round(ROOF + DZ, 3),
        top=round(RAIL + DZ, 3),
        floors={lvl: round(LEVEL_Z[lvl] + DZ, 3) for lvl in LEVELS},
        ceil={lvl: round(CEIL[lvl] + DZ, 3) for lvl in LEVELS},
        entry=round(ENTRY + DZ, 3),
        # for the wall holes and the collapse (destruction.js): the stair halls behind the wall of the street doors,
        # and the rule of `objects` for the cell of a face (levels B1 | F1 | F2 | F3 | RF by height, blocks by place)
        stairs=[world(STAIRS[n].rect(0.0, STAIRS[n].W, D_WALL1, STAIRS[n].land)) for n in BLOCKS],
        cells=dict(y=[round(c + DZ, 3) for c in CELL_Z], rows=[round(v + BZ, 3) for v in ROWS],
                   wing=[round(WING[0] + BZ, 3), round(WING[1] + AX, 3)]),
        levels=STATE['levels'],
        apartments=dict(sorted(STATE['apartments'].items())),
    )


# ----------------------------------------------------------------------------- check build without house 16

def _check(out_dir):
    import bpy, importlib.util, sys, types
    from mathutils import Vector
    spec = importlib.util.spec_from_file_location('build_k16', os.path.join(ROOT, 'blender', 'build_k16.py'))
    k16 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(k16)
    k = types.SimpleNamespace(**vars(k16))
    k.MATDEF.update(MATDEF)
    k.clear_scene()
    coll = bpy.data.collections.new('K18')
    bpy.context.scene.collection.children.link(coll)
    T = k.make_textures()
    textures(k, T)
    k.K14.textures(k, T)      # make_materials makes every material of MATDEF: the textures of all parts must exist
    k.WT.textures(k, T)
    k.K22.textures(k, T)
    k.POND.textures(k, T)
    k.PARK.textures(k, T)
    mats = k.make_materials(T)
    build(k)
    for name, g in objects(k):
        k.make_object(name, g, coll, mats)
    for name, g, hinge, angle, kind, fixed in k.DOORS:
        k.make_object(name, g, coll, mats, hinge, {'open': angle, 'kind': kind})
        bpy.data.objects[name].rotation_euler[2] = k.DOOR_TURN.get(name, 0.0)
    for i, pane in enumerate(k.PANES):
        if not pane['door']:
            gp = k.Geo()
            gp.poly(pane['pts'], pane['mat'], None, pane['uv'])
            k.make_object(f'pane__{i}', gp, coll, mats)
    for i, pane in enumerate(k.EXTRA_PANES):
        gp = k.Geo()
        gp.poly(pane['pts'], pane['mat'], None, pane['uv'])
        k.make_object(f'pane__extra{i}', gp, coll, mats)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, 'k18_meta.json'), 'w', encoding='utf-8') as fh:
        json.dump(meta(), fh, ensure_ascii=False)
    bpy.ops.export_scene.gltf(filepath=os.path.join(out_dir, 'k18.glb'), export_format='GLB', export_extras=True, export_yup=True)
    # check renders: sheet centre is about (38, 14)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'TEXTURE'
    scene.display.shading.show_shadows = False
    scene.render.resolution_x, scene.render.resolution_y = 1600, 900
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.clip_end = 500
    centre = Vector((14 + AX, -(38 + BZ), 3.0))
    views = dict(front=(-55, 10, 22), rear=(60, -5, 25), end=(5, -75, 18), wing=(-25, 75, 18), top=(0.01, 0, 120))
    # the roof hatch of B2: open lid on the curb, from the roof; and the ladder seen from the 3rd floor landing
    hx0, hy0, hx1, hy1 = hatch_hole('B2')
    hatch = Vector(((hy0 + hy1) / 2 + AX, -((hx0 + hx1) / 2 + BZ), ROOF + DZ))
    for name, g, hinge, angle, kind, fixed in k.DOORS:
        if name == 'door_K2_RF_hatch':
            bpy.data.objects[name].rotation_euler.rotate_axis('X', angle)
    shots = dict(hatch=(hatch + Vector((-3.0, -2.5, 2.2)), hatch),
                 ladder=(Vector((hatch.x + 0.65, hatch.y - 1.6, FLOOR['F3'] + DZ + 1.2)),
                         Vector((hatch.x - 0.1, hatch.y, FLOOR['F3'] + DZ + 1.9))))
    print('K18 hatches', [d[0] for d in k.DOORS if d[4] == 'hatch'])
    print('K18 ladders', [l for l in k.LADDERS if l['h'] == 1])
    shots.update({name: (centre + Vector(off), centre) for name, off in views.items()})
    for name, (loc, at) in shots.items():
        cam.data.lens = 16 if name == 'ladder' else 50
        cam.location = loc
        cam.rotation_euler = (at - loc).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(out_dir, f'k18_{name}.png')
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    import sys
    _check(sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else '/tmp/k18_check')
