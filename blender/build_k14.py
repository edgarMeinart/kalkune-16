"""Kalkūnes iela 14, the fourth house of the game. build_k16.py loads this file and calls it.

Sources (data/k14/, the owner): plan.json (tools/extract_k14.py: the lines of the sheets 03-07 and 10 of
Kalkunes14_Plans.pdf, edition 02 of 21.12.2026: walls, flat borders, partitions, doors with their arcs, windows,
loggias, stairs), Kalkunes14_Plans.pdf (sheets 08, 09: the room names; 14-16, 19-21: the facades, the levels, the
two entrances of each section and the loggias), model/house.json (the outline of the cadastre, the sections, the
flats of the register) and AGENT.md.

Package coordinates (metres): +X along the entrance facade to the right hand of a person who looks at it from the
street, +Y into the house, Z up from the floor of the 1st storey. The 3 sections S1..S3 go along +X; each has a brick
stair tower that stands out of the entrance facade (Y < 0).

The flats are the flats of the plans: each wall, door and window comes from the lines of its level. The script adds
no room and moves one door only (`plan_doors`: the plan puts the door from the hall to the front room across the end
of the wall of the toilet).

Each section has 2 entrances (sheets 03, 19): the street door D1 in the front of the tower (-0.875, 5 risers up to
the 1st floor) and the yard door D2 at the back of a niche of 1.30 m in the yard facade (-0.525, 3 risers down from
the corridor of the 1st floor). Six loggias of 3.20 x 1.19 m on each floor are cut into the yard facade at the
section edges (sheet 15: 1 + 2 + 2 + 1).

Place (AGENTS.md, section 2f): game x = package Y + AX, game z = package X + BZ, game height = Z + DZ. The house is
at a right angle to house 16 (the laser scan gives 90.7°; the model uses 90°). Blender X = game x, Blender Y = -game z.
build_k18.py gives the cell grid tools (`K`): the two houses are made in the same way.

Run alone for a check without the other houses:
  blender -b -P blender/build_k14.py -- DIR     writes DIR/k14.glb, DIR/k14_meta.json and check renders
"""
import json, math, os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K14 = os.path.join(ROOT, 'data', 'k14')
HOUSE = json.load(open(os.path.join(K14, 'model', 'house.json'), encoding='utf-8'))
LW = json.load(open(os.path.join(K14, 'plan.json'), encoding='utf-8'))['levels']
HYP = HOUSE['hypothesis']
EDGES = HYP['section_x']                  # 0 | S1 | 16.423 | S2 | 32.4055 | S3 | 48.9
LENGTH, DEPTH = EDGES[-1], HYP['depth']
BLOCKS = ['S1', 'S2', 'S3']
H = 3                                     # the index of the house in the game and in the server

# The place of the package origin (the left end of the entrance facade). The roof points of the laser scan
# (tools/extract_ground.py: class 6) give the walls of the house: game x -12.09..0.39, z -66.55..-17.65.
AX, BZ = -12.09, -66.55
# Game height of the floor of the 1st storey. build_k16.py sets it from the ground of the laser scan
# (build_site.py `levels`): the ground at the 3 street doors is the level of the doors D1 (-0.875). This value is
# for a check build without the other houses only.
DZ = -0.82

# levels of the plans (Kalkunes14_Plans.pdf, sheets 16 and 19): the street door D1 and the ground in front of it
# -0.875 (5 risers of 0.175 up to the 1st floor), the yard door D2 and its niche -0.525 (3 risers down from the
# corridor). The scan has the ground on the yard side at the height of the street side: 2 risers go down from the
# niche to the ground.
GROUND, YARD, BASE = -0.875, -0.525, HYP['basement_z']
FH, SLAB = HYP['floor_pitch'], HYP['slab']
FLOORS = ['F1', 'F2', 'F3', 'F4', 'F5']
LEVELS = ['B1'] + FLOORS
FLOOR = {f: i * FH for i, f in enumerate(FLOORS)}
LEVEL_Z = {'B1': BASE, **FLOOR}
CEIL = {'B1': -SLAB, **{f: z + FH - SLAB for f, z in FLOOR.items()}}
ATTIC, ROOF = 14.0, HYP['roof_z']         # the floor of the cold attic, the top of the attic walls
ROOF_TOP = ROOF + 0.09
TOWER_TOP = ROOF + 0.18
SILL, HEAD, DOOR_H = 0.80, 2.24, 2.05     # windows 1.44 m high on a sill of 0.8 m
OUT_T, END_T, ZONE_T, ROOM_T = 0.30, 0.32, 0.21, 0.10      # wall thickness: facades, ends, bearing walls, partitions
RECESS, RET_T = 1.00, 0.25                # the right part of a tower stands so far behind its left part; the walls there
SECT_T = 0.30                             # the wall between two sections, also the screen between two loggias
LOW_TOP = 0.30                            # the paint of the walls at the 2 entrances (below the 1st floor) ends here
DOOR_GAP = 0.001                          # round the leaf of a street or yard door: by day a wider gap shows as a white line
HALL_Y = 3.98 - ZONE_T / 2                # the face of the wall at the end of the landing
RUN = (-0.18, 2.22)                       # the flights of a stair hall, package Y (the plan: -0.53, 1.87; 0.35 m further into
                                          # the house, so that the landing in the shallow part of the tower is 0.7 m deep)
ENTRY = 1.02                              # the first riser of the 5 risers from the door D1 up to the landing
WELL = (7.63, 10.97)                      # the flight to the basement: its top at the 1st floor, its foot at the basement
STEPS = (7.85, 8.45)                      # the 3 risers down from the corridor to the yard door (sheet 03)
LOGGIA = (3.20, 11.291)                   # the width of a loggia and the face of the wall behind it (sheet 15: 3.20 x 1.19)
NICHE_Y = 11.181                          # the face of the wall with the yard door (sheet 20: the niche is 1.30 m deep)

# name: (texture key or hex colour, uv tile (m), roughness, metallic, normal key, alpha), as MATDEF in build_k16.py
MATDEF = {
    'k14_brick': ('k22_silicate', (3.12, 2.4), 0.9, 0, 'k22_silicate_n', None),      # white silicate brick: towers, ends, loggias
    'k14_panel': ('stone', (1.35, 1.35), 0.92, 0, 'stone_n', None),          # rough panels between the storeys
    'k14_infill': ('paint', (2.0, 2.0), 0.85, 0, 'paint_n', None),           # smooth warm grey fields at the windows
    'k14_base': ('paint', (2.0, 2.0), 0.9, 0, 'paint_n', None),              # the plinth
    'k14_door': ('door_planks', (2.6, 2.6), 0.6, 0, 'door_planks_n', None),  # the ribbed doors of the refuse chambers
    'k14_steel_door': ('paint', (2.0, 2.0), 0.5, 0.2, 'paint_n', None),      # the plain dark street doors
    'k14_sheet_green': ('paint', (2.0, 2.0), 0.6, 0, 'paint_n', None),       # the sheets on the screens of some loggias
    'k14_sheet_orange': ('paint', (2.0, 2.0), 0.6, 0, 'paint_n', None),
    'k14_sheet_white': ('paint', (2.0, 2.0), 0.6, 0, 'paint_n', None),
    'k14_sheet_rust': ('paint', (2.0, 2.0), 0.8, 0, 'paint_n', None),
    'k14_yard_door': ('paint', (2.0, 2.0), 0.6, 0, 'paint_n', None),         # the plain brown doors of the yard
    'k14_rail': ('paint', (2.0, 2.0), 0.85, 0, 'paint_n', None),             # the screens of the loggias
    'k14_screen_old': ('k14_screen_old', (1.45, 1.05), 0.92, 0, None, None),
    # the paint of the stair halls; build() sets the height of v = 0 after SITE.levels set DZ: the 1st floor, and for
    # the walls at the 2 entrances the ground (the band of oil paint goes on down to their floors)
    'k14_stairpaint': ('stairpaint', (4.0, FH), 0.7, 0, 'stairpaint_n', None),
    'k14_stairpaint_low': ('stairpaint', (4.0, FH), 0.7, 0, 'stairpaint_n', None),
}
# the colours of the street photos (2024, 2026) on shared textures: TINT of build_k16.py
TINT = {
    'k14_brick': ('k22_silicate', '#c4bfb1'),
    'k14_panel': ('stone', '#aaa395'),
    'k14_door': ('door_planks', '#432822'),
    'k14_steel_door': ('paint', '#2c211e'),
    'k14_sheet_green': ('paint', '#1f8a5c'),
    'k14_sheet_orange': ('paint', '#b5702c'),
    'k14_sheet_white': ('paint', '#d6d4ca'),
    'k14_sheet_rust': ('paint', '#8a6f58'),
    'k14_yard_door': ('paint', ('#7c5e4c', '#8c6d5a')),
    'k14_rail': ('paint', ('#948674', '#a39482')),
    'k14_infill': ('paint', ('#7d7466', '#8d8475')),
    'k14_base': ('paint', ('#77736b', '#85817a')),
}

K = None        # build_k18.py: the cell grid tools


def textures(k, T):
    """Weathered concrete on the uncovered yard loggia screens."""
    np = k.np
    size = 512
    yy, xx = np.mgrid[0:size, 0:size]
    grain = k.fbm(size, size, 4, 5, seed='k14_screen:grain')
    grime = k.fbm(size, size, 7, 4, seed='k14_screen:grime')
    screen = k.colorize(grain, k.rgb('#a69f93'), k.rgb('#d1cabd'))
    rng = np.random.default_rng(14016)
    streak = np.zeros(size)
    for _ in range(28):
        x = rng.uniform(0, size)
        width = rng.uniform(1, 7)
        dx = np.minimum(np.abs(np.arange(size) - x), size - np.abs(np.arange(size) - x))
        streak += rng.uniform(0.008, 0.045) * np.exp(-0.5 * (dx / width) ** 2)
    screen *= (0.96 - np.clip(streak[None, :] * (0.25 + 0.75 * yy / (size - 1)), 0, 0.18)
               + 0.05 * (grime - 0.5))[:, :, None]
    T['k14_screen_old'] = k.save_image('k14_screen_old', screen)


# ----------------------------------------------------------------------------- frames and sections

def plan_of(c):
    """Blender world -> package coordinates."""
    return (-c[1] - BZ, c[0] - AX, c[2] - DZ)


def plan_dir(n):
    return (-n[1], n[0])


def world(r):
    """Package rectangle (x0, y0, x1, y1) -> game rectangle [x0, z0, x1, z1]."""
    return [round(r[1] + AX, 3), round(r[0] + BZ, 3), round(r[3] + AX, 3), round(r[2] + BZ, 3)]


class Frame:
    """Local (u, v, level) -> Blender world, with the interface of Tr in build_k16.py. `pl` maps local to package
    coordinates; without it the frame is the package."""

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
        """`skip` and the first argument of a material callback name the faces in Blender axes: the package axes
        +X, -X, +Y, -Y are '-y', '+y', '+x', '-x'."""
        a, b = self.P(u0, v0, z0), self.P(u1, v1, z1)
        self.k.box(g, min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1]), min(a[2], b[2]), max(a[2], b[2]), mat, **kw)

    def hexa(self, g, corners, mat):
        self.k.hexa(g, [self.P(*p) for p in corners], mat)

    def beam(self, g, p0, p1, w, h, mat):
        self.k.beam(g, self.P(*p0), self.P(*p1), w, h, mat)

    def poly(self, g, pts, mat, nh=None, uv=None):
        g.poly([self.P(*p) for p in pts], mat, None if nh is None else self.V(nh), uv)


class Section:
    """One section: its edges L, R; the axis `c` of its stair hall; the tower l..r that stands `d` out of the facade;
    the axes zl, zr of the two bearing walls of the stair hall and their faces hl, hr; the faces il, ir, fi of the
    tower walls inside."""

    def __init__(self, i):
        self.i, self.name = i, BLOCKS[i]
        self.L, self.R = EDGES[i], EDGES[i + 1]
        self.c = HYP['center_x'][i]
        self.l, self.r, self.d = HYP['stair_box'][i]
        self.zl, self.zr = self.c - 1.68, self.c + 1.68
        self.hl, self.hr = self.zl + ZONE_T / 2, self.zr - ZONE_T / 2
        self.il, self.ir = self.l + OUT_T, self.r - OUT_T
        self.f, self.fi = -self.d, -self.d + OUT_T
        # The tower of the street photos: its left part (up to xf) stands out to f and has the ribbed door of the refuse
        # chamber; its right part is RECESS behind it, with the street door D1 and the 4 windows of the mid landings.
        # xi, yi: the inner faces of the return wall between the two parts and of the wall of the recess
        self.xf, self.yr = self.l + 2.42, self.f + RECESS
        self.xi, self.yi = self.xf - RET_T, self.yr + RET_T
        self.refuse = (self.l + 0.73, self.l + 1.98)
        self.door = (self.xf + 0.03, self.xf + 0.91)
        self.pane = (self.xf + 0.03, self.xf + 0.79)      # the windows above the street door
        self.canopy = (self.l - 0.25, self.r + 0.30)
        self.pad = (self.c - 1.27, self.c + 1.62)         # the asphalt from the road to the tower
        # the yard niche of the 1st floor (sheets 03, 20): between the flat border of the left flat and the room
        # behind it at the right; its wall on the right side is 0.2 m thick
        self.niche = (self.hl, NICHE_Y, self.c + 0.04, DEPTH)
        self.niche_wall = (self.c + 0.04, NICHE_Y - OUT_T, self.c + 0.24, DEPTH)
        # the loggias between their side walls: the end wall of the house or the wall between the sections goes on to
        # the yard facade (sheets 08, 15, 21)
        wl = END_T if i == 0 else SECT_T / 2
        wr = END_T if i == len(BLOCKS) - 1 else SECT_T / 2
        self.loggias = [(self.L + wl, LOGGIA[1], self.L + LOGGIA[0], DEPTH), (self.R - LOGGIA[0], LOGGIA[1], self.R - wr, DEPTH)]
        # the walls that go down below the 1st floor: at the 5 risers from the street door, and at the low end of the
        # corridor with the yard door
        self.low = [(self.hl, 0.0, self.hr, RUN[1]), (self.hl, STEPS[0], self.c - ROOM_T / 2, NICHE_Y - OUT_T)]


SECTIONS = [Section(i) for i in range(len(BLOCKS))]
BODY = (0.0, 0.0, LENGTH, DEPTH)
TOWERS = [(s.l, s.f, s.r, 0.0) for s in SECTIONS]
TOWER_PARTS = [p for s in SECTIONS for p in ((s.l, s.f, s.xf, 0.0), (s.xf, s.yr, s.r, 0.0))]      # the footprint of the towers
LOGGIAS = [g for s in SECTIONS for g in s.loggias]
CELL_Z = [FLOOR[f] - 0.23 for f in FLOORS] + [ATTIC - 0.23]
CELL_LEVELS = LEVELS + ['AT']


def pockets(lvl):
    """The parts of the body rectangle that are outside the house on a level: the loggias of the floors and, on the
    1st floor, the yard niches. In the basement the space under each niche is closed (walls on its 2 inner sides):
    it is no room, so the light of the basement does not reach the floor of the niche and the yard door (lights.js
    has one grid row for the basement up to the floor slab of the 1st floor)."""
    if lvl == 'B1':
        return [(s.hl, NICHE_Y, s.c + 0.04, DEPTH - OUT_T) for s in SECTIONS]
    return LOGGIAS + ([s.niche for s in SECTIONS] if lvl == 'F1' else [])


def block_at(x):
    return 0 if x < EDGES[1] else 1 if x < EDGES[2] else 2


# ----------------------------------------------------------------------------- the lines of the plans

def line_rect(s, t):
    x0, y0, x1, y1 = s
    return (min(x0, x1) - t / 2, min(y0, y1) - t / 2, max(x0, x1) + t / 2, max(y0, y1) + t / 2)


def plan_lines(lvl):
    """[(segment, thickness)]: the bearing walls of the stair halls and the flat borders, then the partitions."""
    S = LW[lvl]
    return [(tuple(s), ZONE_T) for s in S['ZONE']] + [(tuple(s), ROOM_T) for s in S['ROOM']]


def plan_doors(lvl):
    """The doors of one level: dict(a, b: the two ends of the opening on the wall axis; hinge: the end with the
    hinge; swing: unit vector, the side to which the plan opens the leaf, or None; t: the wall thickness).
    A door on a plan is the open leaf (hinge -> leaf end) and the arc from the other end of the opening to the leaf
    end. The basement stores have only the closed leaf in the opening.
    The plans put the door from the hall of a side flat to its front room across the end of the wall of the toilet:
    0.58 m of the opening is in the hall, the rest is in the toilet. The door moves along its wall to the face of
    that wall (0.29 m), with its width, its hinge side and its swing.
    A door in the wall behind a loggia or a yard niche is on the line of the outer face of that wall: it moves to the
    middle of the wall and gets the thickness of the wall."""
    lines = plan_lines(lvl)
    backs = {p[1] for p in pockets(lvl)}
    polys, cur = [], None
    for s in LW[lvl]['DOOR']:
        if cur and abs(cur[-1][2] - s[0]) < 1e-6 and abs(cur[-1][3] - s[1]) < 1e-6:
            cur.append(s)
        else:
            cur = [s]
            polys.append(cur)
    out, i = [], 0
    while i < len(polys):
        leaf = polys[i][0]
        arc = polys[i + 1] if i + 1 < len(polys) and len(polys[i + 1]) > 1 else None
        if len(polys[i]) == 1 and arc and abs(arc[-1][2] - leaf[2]) < 1e-6 and abs(arc[-1][3] - leaf[3]) < 1e-6:
            hinge, end = (leaf[0], leaf[1]), (arc[0][0], arc[0][1])
            n = math.hypot(leaf[2] - leaf[0], leaf[3] - leaf[1])
            swing = (round((leaf[2] - leaf[0]) / n), round((leaf[3] - leaf[1]) / n))
            i += 2
        else:
            hinge, end, swing = (leaf[0], leaf[1]), (leaf[2], leaf[3]), None
            i += 1
        along_x = abs(hinge[1] - end[1]) < 1e-6
        u, c = (0, 1) if along_x else (1, 0)          # index of the coordinate along and across the wall
        line = hinge[c]
        # the thickness of the wall that the door is in: the line that ends at the opening
        t = ROOM_T
        for (x0, y0, x1, y1), th in lines:
            p0, p1 = (x0, y0), (x1, y1)
            if abs(p0[c] - line) < 1e-6 and abs(p1[c] - line) < 1e-6 and any(abs(p[u] - q[u]) < 0.02 for p in (p0, p1) for q in (hinge, end)):
                t = max(t, th)
        # a wall across that ends on this wall inside the opening
        lo, hi = sorted((hinge[u], end[u]))
        for (x0, y0, x1, y1), th in lines:
            p0, p1 = (x0, y0), (x1, y1)
            if abs(p0[u] - p1[u]) > 1e-6 or not lo + 0.06 < p0[u] < hi - 0.06:
                continue
            if min(p0[c], p1[c]) - 0.06 <= line <= max(p0[c], p1[c]) + 0.06:
                shift = (p0[u] - th / 2 - hi) if p0[u] - lo > hi - p0[u] else (p0[u] + th / 2 - lo)
                hinge = tuple(v + shift if j == u else v for j, v in enumerate(hinge))
                end = tuple(v + shift if j == u else v for j, v in enumerate(end))
                lo, hi = lo + shift, hi + shift
        if along_x and any(abs(line - y) < 1e-3 for y in backs):
            line, t = line - OUT_T / 2, OUT_T
            hinge = (hinge[0], line)
        out.append(dict(a=(lo, line) if along_x else (line, lo), b=(hi, line) if along_x else (line, hi), hinge=hinge, swing=swing, t=t, along_x=along_x))
    return out


def door_rect(d, pad=0.0):
    """The wall across the opening of a door (pad 0), or the box of the opening across the wall."""
    (x0, y0), (x1, y1), h = d['a'], d['b'], d['t'] / 2 + pad
    return (x0, y0 - h, x1, y1 + h) if d['along_x'] else (x0 - h, y0, x1 + h, y1)


def open_gaps(lines, doors):
    """Openings without a leaf: a gap of 0.4..1.0 m between two lines of one wall with no door in it (the plans show
    such gaps at the two small rooms behind the landing of the 1st floor). Returns [(wall across the gap, box)]."""
    groups = defaultdict(list)
    for (x0, y0, x1, y1), t in lines:
        if abs(y0 - y1) < 1e-6:
            groups[(True, round(y0, 3))].append((min(x0, x1), max(x0, x1), t))
        elif abs(x0 - x1) < 1e-6:
            groups[(False, round(x0, 3))].append((min(y0, y1), max(y0, y1), t))
    taken = {(d['along_x'], round(d['a'][1] if d['along_x'] else d['a'][0], 3)): [] for d in doors}
    for d in doors:
        taken[(d['along_x'], round(d['a'][1] if d['along_x'] else d['a'][0], 3))].append(sorted((d['hinge'][0 if d['along_x'] else 1], d['a'][0 if d['along_x'] else 1], d['b'][0 if d['along_x'] else 1])))
    out = []
    for (along_x, line), segs in groups.items():
        segs.sort()
        for (a0, a1, t0), (b0, b1, t1) in zip(segs, segs[1:]):
            if not 0.4 < b0 - a1 < 1.0 or any(v[0] < b0 - 0.05 and v[-1] > a1 + 0.05 for v in taken.get((along_x, line), [])):
                continue
            h, p = min(t0, t1) / 2, min(t0, t1) / 2 + 0.03
            if along_x:
                out.append(((a1, line - h, b0, line + h), (a1, line - p, b0, line + p)))
            else:
                out.append(((line - h, a1, line + h, b0), (line - p, a1, line + p, b0)))
    return out


def window_boxes(lvl):
    """Windows of one floor as boxes across the outer walls. The sheets draw the frame of a window 0.075 m outside
    the face of its wall: the entrance facade (Y -0.075), the yard facade (12.406) and the walls behind the loggias
    (11.216)."""
    out = []
    for x0, y0, x1, y1 in LW[lvl]['WINDOW']:
        if abs(y0 + 0.075) < 1e-6 and abs(y1 + 0.075) < 1e-6:
            out.append((min(x0, x1), -0.05, max(x0, x1), OUT_T + 0.05))
    for x0, y0, x1, y1 in LW[lvl]['REAR']:
        face = y0 + 0.075
        if abs(y0 - y1) < 1e-6 and any(abs(face - v) < 1e-3 for v in (DEPTH, LOGGIA[1])):
            out.append((min(x0, x1), face - OUT_T - 0.05, max(x0, x1), face + 0.05))
    return out


def outer_walls(lvl):
    """The envelope of the body: the two long walls (the entrance facade is open at the stair halls above the
    basement), the two ends and the walls between the sections. The yard wall goes round the loggias and the
    niches: a wall behind each and a wall on its side toward the flat (the section walls and the end walls are the
    other side)."""
    # The end walls of the basement have the thickness of the package (model/build.py: 0.08 m). With the 0.32 m of the
    # floors above, the last store of S3 is 0.6 m wide and its door has a clear width of 0.56 m: no player can pass.
    end = 0.08 if lvl == 'B1' else END_T
    out = [(0.0, 0.0, end, DEPTH), (LENGTH - end, 0.0, LENGTH, DEPTH)]
    out += [(e - SECT_T / 2, 0.0, e + SECT_T / 2, DEPTH) for e in EDGES[1:-1]]
    if lvl == 'B1':
        for s in SECTIONS:
            out += [(s.hl, NICHE_Y - OUT_T, s.c + 0.04, NICHE_Y), (s.c + 0.04, NICHE_Y, s.c + 0.24, DEPTH - OUT_T)]
        return out + [(0.0, DEPTH - OUT_T, LENGTH, DEPTH), (0.0, 0.0, LENGTH, OUT_T)]
    cuts = sorted(pockets(lvl))
    x = 0.0
    for x0, y0, x1, _ in cuts:
        if x0 > x + 1e-6:
            out.append((x, DEPTH - OUT_T, x0, DEPTH))
        out.append((x0, y0 - OUT_T, x1, y0))
        x = x1
    if x < LENGTH - 1e-6:
        out.append((x, DEPTH - OUT_T, LENGTH, DEPTH))
    for s in SECTIONS:
        out += [(s.loggias[0][2], LOGGIA[1] - OUT_T, s.loggias[0][2] + OUT_T, DEPTH), (s.loggias[1][0] - OUT_T, LOGGIA[1] - OUT_T, s.loggias[1][0], DEPTH)]
        if lvl == 'F1':
            out.append(s.niche_wall)
    for s in SECTIONS:
        out += [(s.L, 0.0, s.l, OUT_T), (s.r, 0.0, s.R, OUT_T)]
    return out


# ----------------------------------------------------------------------------- facade materials

def bands(x, y, n, z0, z1):
    """The outer faces of the body between z0 and z1 as [(z0, z1, material)]. The ends (the owner: brick, not the yellow
    plaster of the photos) and the side walls of the loggias are brick. The two long facades have a plinth, a rough panel
    between the storeys and a smooth field in the height of the windows."""
    if z0 < FH and any(s.niche[0] - 0.01 < x < s.niche[2] + 0.01 and s.niche[1] - 0.01 < y < DEPTH - 0.01 for s in SECTIONS):
        return [(z0, z1, 'k14_brick')]          # the walls of the yard niche are brick (sheet 20)
    if abs(n[0]) > 0.5:
        base = GROUND + 0.665
        return [(a, b, m) for a, b, m in ((z0, min(z1, base), 'k14_base'), (max(z0, base), z1, 'k14_brick')) if b - a > 1e-6]
    marks = [GROUND + 0.665] + [v for f in FLOOR.values() for v in (f + SILL, f + HEAD)]
    cuts = sorted({z0, z1, *[v for v in marks if z0 < v < z1]})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        m = (a + b) / 2
        field = any(f + SILL <= m <= f + HEAD for f in FLOOR.values())
        out.append((a, b, 'k14_base' if m < GROUND + 0.665 else 'k14_infill' if field else 'k14_panel'))
    return out


def facade(x, y, n):
    """Material of a face of a slab edge or of an attic wall."""
    return 'k14_brick' if abs(n[0]) > 0.5 else 'k14_panel'


# ----------------------------------------------------------------------------- one level

class Level:
    """Walls, openings and rooms of one level on a cell grid (the interface of Level in build_k18.py)."""

    def __init__(self, k, lvl):
        np = self.np = k.np
        self.lvl, self.zb, self.zt = lvl, LEVEL_Z[lvl], CEIL[lvl]
        lines = plan_lines(lvl)
        doors = [d for d in plan_doors(lvl) if d['a'][1] > -0.5]       # not the street doors of the towers
        gaps = open_gaps(lines, doors)
        windows = window_boxes(lvl) if lvl != 'B1' else []
        walls = outer_walls(lvl) + [line_rect(s, t) for s, t in lines] + [door_rect(d) for d in doors] + [g[0] for g in gaps]
        boxes = [door_rect(d, 0.03) for d in doors] + [g[1] for g in gaps] + windows
        halls = [(s.hl, 0.0, s.hr, HALL_Y) for s in SECTIONS]
        cuts = pockets(lvl)
        low = [r for s in SECTIONS for r in s.low] if lvl in ('B1', 'F1') else []
        grid = self.grid = K.Grid(np, walls + boxes + [BODY] + halls + cuts + low + [(s.hl, 0.0, s.c + 0.04, DEPTH) for s in SECTIONS])
        self.low = grid.mask(low)
        self.inside = grid.mask([BODY]) & ~grid.mask(cuts)
        self.void = np.zeros(grid.shape, bool)
        self.solid = grid.mask(walls) & self.inside
        K.Level.close_slits(self)
        self.holes, self.hid = [], np.full(grid.shape, -1, np.int32)
        for d in doors:
            n = len(self.holes)
            self.add_hole('door', door_rect(d, 0.03), self.zb, self.zb + (1.9 if lvl == 'B1' else DOOR_H))
            if len(self.holes) > n:
                self.holes[-1]['plan'] = d
        for _, box in gaps:
            self.add_hole('open', box, self.zb, self.zb + DOOR_H)
        for box in windows:
            self.add_hole('window', box, self.zb + SILL, self.zb + HEAD)
        if lvl == 'B1':
            # the way from the tower to the stair hall goes over the basement wall of the entrance facade; the floor of
            # the yard niche lies on the basement wall of the yard facade
            # (its 3 walls round the closed space under the niche end below that floor: build_stair has the walls above)
            for s in SECTIONS:
                e = s.c + 0.04
                self.add_hole('open', (s.hl, -0.05, s.hr, OUT_T + 0.05), GROUND - 0.2, self.zt)
                self.add_hole('open', (s.hl, DEPTH - OUT_T - 0.05, e, DEPTH + 0.05), YARD - 0.2, self.zt)
                self.add_hole('open', (s.hl, NICHE_Y - OUT_T - 0.05, e, NICHE_Y + 0.05), YARD - 0.2, self.zt)
                self.add_hole('open', (e - 0.05, NICHE_Y, e + 0.25, DEPTH - OUT_T - 0.01), YARD - 0.2, self.zt)
        self.lab, self.count = K.components(np, self.inside & ~self.solid)
        # the stair halls: the landings (the basement: the room that the flight comes down to)
        self.halls = [int(self.lab[grid.cell(s.c - 0.8, 9.0 if lvl == 'B1' else 3.0)]) for s in SECTIONS]
        for h in self.holes:
            self.classify(h)

    def add_hole(self, kind, box, z0, z1):
        K.Level.add_hole(self, kind, box, z0, z1)

    def free_depth(self, h, side):
        return K.Level.free_depth(self, h, side)

    def region_rects(self, r):
        return K.Level.region_rects(self, r)

    def classify(self, h):
        """Direction of the wall, the rooms on its two sides, and the kind of a door."""
        grid = self.grid
        x0, y0, x1, y1 = h['rect'] = grid.rect(*h['cells'])
        h['along_x'] = along = (x1 - x0) > (y1 - y0)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        lo, hi = ((cx, y0 - 0.06), (cx, y1 + 0.06)) if along else ((x0 - 0.06, cy), (x1 + 0.06, cy))
        cells = [grid.cell(*p) for p in (lo, hi)]
        h['sides'] = [int(self.lab[c]) for c in cells]
        h['in'] = [bool(self.inside[c]) and 0.0 < p[1] < DEPTH for c, p in zip(cells, (lo, hi))]
        if h['kind'] == 'door' and not all(h['in']):
            if any(s.niche[0] < cx < s.niche[2] for s in SECTIONS):
                # the yard door D2 at the back of the niche, on the level of the niche (sheet 19)
                h['kind'], h['z0'], h['z1'] = 'yard', YARD, YARD + 2.13
            else:
                # a loggia door: glazed, on a sill of 0.1 m, as high as the windows
                h['kind'], h['z0'], h['z1'] = 'balcony', self.zb + 0.10, self.zb + HEAD
        elif h['kind'] == 'door' and self.lvl != 'B1' and set(h['sides']) & set(self.halls):
            h['kind'] = 'apt_door'


STATE = {}
WALL_MAT = {'Ванная': 'tile_wall', 'Холл': 'wallpaper_hall', 'Площадка': 'k14_stairpaint', 'Коридор': 'k14_stairpaint',
            'Мусорная камера': 'whitewash', 'Кладовая': 'whitewash', 'Подсобное помещение': 'whitewash'}
# the corridor of the 1st floor has the terrazzo of the floor slab (its low end and the flight to the basement are
# openings of the slab)
FLOOR_MAT = {'Ванная': 'tile_floor', 'Холл': 'linoleum', 'Коридор': None}
SIDE = {'L': 'L', 'C': 'M', 'R': 'R'}          # the side of a flat in the register -> the flat ID


def seeds(lvl):
    """(flat ID or None, room name, point in the room) for the rooms of one floor, from the sheets 08 and 09 of
    Kalkunes14_Plans.pdf. The side flats are mirror images of each other about the axis of the stair hall: on the
    outer side a room at each facade (the rear room has the loggia), next to the stair hall the kitchen at the
    entrance facade, the hall at the flat door, the toilet and the bathroom behind it; on the 1st floor a third room
    behind them. On the floors 2..5 the middle flat has a hall with a bathroom at the landing and 3 rooms at the yard
    facade: room, kitchen, room. On the 1st floor the corridor goes from the landing to the yard door; beside it the
    refuse room (2.1 m²), the store (1.2 m²), the flight down to the basement and a room of unknown use at the yard
    facade (sheet 08: «Н/Д»)."""
    out = []
    for s in SECTIONS:
        apt = lambda flat: f'{s.name}-{lvl}-{flat}'
        for flat, sgn, z, edge in (('L', -1, s.zl, s.L), ('R', 1, s.zr, s.R)):
            out += [(apt(flat), 'Комната 1', edge - sgn * 2.0, 2.5), (apt(flat), 'Комната 2', edge - sgn * 2.0, 9.0),
                    (apt(flat), 'Кухня', z + sgn * 1.4, 1.2), (apt(flat), 'Прихожая', z + sgn * 1.4, 3.4),
                    (apt(flat), 'Туалет', z + sgn * 2.2, 5.3), (apt(flat), 'Ванная', z + sgn * 0.75, 5.3)]
            if lvl == 'F1':
                out.append((apt(flat), 'Комната 3', z + sgn * 1.4, 9.5))
        if lvl == 'F1':
            out += [(None, 'Коридор', s.zl + 0.9, 6.5), (None, 'Мусорная камера', s.zr - 0.8, 4.76), (None, 'Кладовая', s.zr - 0.8, 5.94),
                    (None, 'Подсобное помещение', s.zr - 0.8, 11.8)]
        else:
            out += [(apt('M'), 'Комната 1', s.zl - 1.3, 10.0), (apt('M'), 'Кухня', s.c, 10.0), (apt('M'), 'Комната 2', s.zr + 1.3, 10.0),
                    (apt('M'), 'Холл', s.c - 0.8, 5.6), (apt('M'), 'Санузел', s.zr - 0.7, 5.7)]
    return out


def room_names(k, L):
    """Region number -> dict(name, apt)."""
    names = {}
    for r in L.halls:
        names[r] = dict(name='Спуск' if L.lvl == 'B1' else 'Площадка', apt=None)
    if L.lvl == 'B1':
        # the package gives no numbers to the stores: a room that a passage of the plan leads to is a store
        for s in SECTIONS:
            for x in (s.L + 1.0, s.R - 1.0):
                r = int(L.lab[L.grid.cell(x, 6.13)])
                rs = L.region_rects(r)
                if r and r not in names and rs[0][3] - rs[0][1] < 1.5:
                    names[r] = dict(name='Проход', apt=None)
        for r in range(1, L.count + 1):
            rs = L.region_rects(r)
            area = sum((q[2] - q[0]) * (q[3] - q[1]) for q in rs)
            names.setdefault(r, dict(name='Кладовая' if area < 8 else 'Подвал', apt=None))
        return names
    for apt, t, x, y in seeds(L.lvl):
        r = int(L.lab[L.grid.cell(x, y)])
        if not r or r in names:
            print('K14: the room point is in a wall or in a named room', L.lvl, apt, t, (round(x, 2), round(y, 2)), names.get(r))
        else:
            names[r] = dict(name=t, apt=apt)
    for r in range(1, L.count + 1):
        if r not in names:
            rs = L.region_rects(r)
            area = sum((q[2] - q[0]) * (q[3] - q[1]) for q in rs)
            names[r] = dict(name='Прихожая', apt=None)
            if area > 0.5:
                print('K14: room without a name', L.lvl, [round(v, 2) for v in rs[0]], round(area, 1))
    return names


def build_level(k, fr, lvl):
    np = k.np
    gs, gd = k.GEO['solid'], k.GEO['deco']
    L = Level(k, lvl)
    grid, names = L.grid, room_names(k, L)
    for h in L.holes:       # a door from the landing to a common room (the corridor of the 1st floor) is no flat door
        if h['kind'] == 'apt_door' and not any(names.get(r, {}).get('apt') for r in h['sides'] if r not in L.halls):
            h['kind'] = 'door'
    wall_mat = {**k.WALL_MAT, **WALL_MAT}

    def room_wall(r):
        return 'whitewash' if lvl == 'B1' else wall_mat.get(names[r]['name'], 'plaster')

    LOW = L.count + 1       # the tag of a face at an entrance, below the 1st floor: the number of its room + LOW

    def side(tag, x, y, n, z0, z1):
        if tag >= LOW:
            # the oil paint from the floor of the entrance up to LOW_TOP; below that floor it is the basement
            floor = GROUND if y < RUN[1] else YARD
            cuts = sorted({z0, z1, *[v for v in (floor, LOW_TOP) if z0 < v < z1]})
            return [(a, b, room_wall(tag - LOW) if (a + b) / 2 < floor or (a + b) / 2 > LOW_TOP else 'k14_stairpaint_low') for a, b in zip(cuts, cuts[1:])]
        if tag <= -2:
            kind = L.holes[-2 - tag]['kind']
            if kind == 'open' and y > DEPTH - OUT_T - 0.1:
                return [(z0, z1, 'k14_brick')]          # the basement wall at the sides of a yard niche
            if kind == 'open' and lvl == 'B1' and y < OUT_T + 0.1:
                return [(z0, z1, 'k14_stairpaint_low')]     # the way from the tower to the stair hall
            return [(z0, z1, 'concrete' if kind in ('window', 'balcony') else 'plaster' if kind == 'open' else 'frame')]
        if tag == 0:
            return bands(x, y, n, z0, z1)
        return [(z0, z1, room_wall(tag))]

    # walls: one pass for each range of height between the sills and heads of the openings
    hz0 = np.array([h['z0'] for h in L.holes] + [0.0])
    hz1 = np.array([h['z1'] for h in L.holes] + [0.0])
    cuts = sorted({L.zb, L.zt, *[min(max(v, L.zb), L.zt) for h in L.holes for v in (h['z0'], h['z1'])]})
    acc = defaultdict(list)
    tags = np.where(L.low & (L.lab > 0), L.lab + LOW, L.lab)
    for za, zc in zip(cuts, cuts[1:]):
        if zc - za < 1e-4:
            continue
        opened = (L.hid >= 0) & (hz0[L.hid] <= za + 1e-4) & (hz1[L.hid] >= zc - 1e-4)
        K.boundary(np, L.solid & ~opened, np.where(opened, -2 - L.hid, tags), acc, (za, zc))
    K.emit_sides(fr, gs, grid, acc, side)
    for h in L.holes:
        x0, y0, x1, y1 = h['rect']
        m = 'concrete' if h['kind'] in ('window', 'open', 'balcony') else 'frame'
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
        if h['kind'] == 'window':
            sgn = 1 if h['in'][1] else -1                          # into the house
            k.window_unit(fr, along, (t0 if sgn > 0 else t1) + sgn * 0.151, sgn, u0, u1, h['z0'], h['z1'])
        elif h['kind'] == 'balcony':
            sgn = 1 if h['in'][1] else -1
            line = (t0 if sgn > 0 else t1) + sgn * 0.151           # the frame sits as the frames of the windows
            k.door_leaf(f'door_J{block_at((x0 + x1) / 2) + 1}_{lvl}_{i}', fr, along, line, u0 + 0.03, u1 - 0.03, h['z0'], h['z1'] - 0.03,
                        line + sgn * 0.04, 0.06, 'frame', (0, sgn) if along else (sgn, 0), 'balcony', glass_top=h['z0'] + 0.8)
        elif h['kind'] == 'yard':
            p = h.get('plan')
            hinge_end = bool(p) and abs(p['hinge'][0] - u1) < abs(p['hinge'][0] - u0)
            h['hinge_end'] = hinge_end
            out = 1 if not h['in'][1] else -1                      # the leaf opens out into the niche (sheet 19)
            # near the outer face of the wall: the light of the corridor (lights.js) reaches 0.2 m into its walls
            line = (t1 - 0.04) if out > 0 else (t0 + 0.04)
            k.door_leaf(f'door_J{block_at((x0 + x1) / 2) + 1}_yard', fr, True, line, u0 + DOOR_GAP, u1 - DOOR_GAP, h['z0'] + DOOR_GAP, h['z1'] - DOOR_GAP,
                        line, 0.05, 'k14_yard_door', (0, out), 'entrance', hinge_end=hinge_end)
        elif h['kind'] != 'open':
            p, s = h.get('plan'), None
            hinge_end = bool(p) and abs(p['hinge'][0 if along else 1] - u1) < abs(p['hinge'][0 if along else 1] - u0)
            h['hinge_end'] = hinge_end
            if p and p['swing']:
                s = p['swing'][1 if along else 0]
            if not s:       # a store of the basement: the leaf opens into the store, not into the passage
                s = 1 if L.free_depth(h, 1) >= L.free_depth(h, 0) else -1
            mat = 'boards' if lvl == 'B1' else 'door_apartment' if h['kind'] == 'apt_door' else 'door_white'
            out = None
            if h['kind'] == 'apt_door':
                si = next((j for j, r in enumerate(h['sides']) if r in L.halls), None)
                if si is not None:                     # the side of the landing: outside of the leatherette padding
                    out = (0, -1 if si == 0 else 1) if along else (-1 if si == 0 else 1, 0)
            k.door_leaf(f'door_J{block_at((x0 + x1) / 2) + 1}_{lvl}_{i}', fr, along, line, u0 + 0.03, u1 - 0.03, h['z0'] + 0.01, h['z1'] - 0.04,
                        line, 0.04, mat, (0, s) if along else (s, 0), h['kind'], hinge_end=hinge_end, outside=out)
    if lvl != 'B1':
        K.curtain_places(k, L, names, H, (AX, BZ, DZ))
    # rooms: finish of the floors, data for the plan and the location text
    rooms, fills, apts = [], [], defaultdict(lambda: dict(rooms=0))
    floor_mat = {**k.FLOOR_MAT, **FLOOR_MAT}
    for r in range(1, L.count + 1):
        info = names[r]
        rs = L.region_rects(r)
        if info['apt'] and info['name'].startswith('Комната'):
            apts[info['apt']]['rooms'] += 1
        sec = BLOCKS[block_at((rs[0][0] + rs[0][2]) / 2)]
        for n, (x0, y0, x1, y1) in enumerate(rs):
            room = dict(name=info['name'], apt=info['apt'], sec=sec, X0=round(y0 + AX, 3), X1=round(y1 + AX, 3), Y0=round(x0 + BZ, 3), Y1=round(x1 + BZ, 3))
            if n:
                room['part'] = 1
            rooms.append(room)
            m = floor_mat.get(info['name'])
            if m and lvl != 'B1':
                zf = L.zb + k.FLOOR_LIFT.get(info['name'], 0.005)
                fr.poly(gd, [(x0, y0, zf), (x1, y0, zf), (x1, y1, zf), (x0, y1, zf)], m, (0, 0, 1))
    for room in rooms:       # the colour of a flat by its number of rooms; the common rooms and the basement are grey
        colour = k.FLAT_COLOR[apts[room['apt']]['rooms']] if room['apt'] and apts[room['apt']]['rooms'] in k.FLAT_COLOR else '#e4ebec'
        fills.append(dict(X0=room['X0'], X1=room['X1'], Y0=room['Y0'], Y1=room['Y1'], color=colour, apt=room['apt']))
    lines = []
    for c in K.rect_cover(np, L.solid & (L.hid < 0)):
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
    print('K14', lvl, 'cells', grid.shape, 'rooms', L.count, dict(doors))


# ----------------------------------------------------------------------------- slabs, attic and roof

def stair_voids(lvl):
    """The openings of the floor slab of a level: the two flights of each stair hall (the top tread of the flight
    that comes up is a part of the landing) and, on the 1st floor, the flight down to the basement, and the low end
    of the corridor with the yard door and its niche (their floor is 0.525 m lower: `build_stair`)."""
    out = []
    for s in SECTIONS:
        out += [(s.hl, 0.0, s.c, RUN[1]), (s.c, 0.0, s.hr, RUN[1] if lvl == 'F1' else RUN[1] - 0.30)]
        if lvl == 'F1':
            out += [(s.c + ROOM_T / 2, WELL[0], s.hr, WELL[1]), (s.hl, STEPS[0], s.c - ROOM_T / 2, DEPTH),
                    (s.c - ROOM_T / 2, NICHE_Y - OUT_T, s.c + 0.04, DEPTH)]
    return out


# The hatches to the roof (owner request). The plan shows the attic hatch over the landing of the 5th floor; the
# sheets show no exit to the roof (agent choice). The cold attic is only ROOF - ATTIC = 0.85 m high, less than a
# crouched player (0.88 m): the roof hatch stands in front of the attic hatch (-Y, the way the climber steps off) and
# its opening goes 0.32 m over the front edge of the attic hatch. The climber leaves the attic ladder with the head in
# the roof opening and goes up the roof ladder without a walk under the roof slab.
CURB, CURB_T = ROOF_TOP + 0.25, 0.08      # the top of the curb round the roof hatch, its wall thickness


def hatches(s):
    """(attic opening, roof opening) of the stair hall of section s, package rectangles. The attic opening is 0.90 x
    0.82 m over the landing of the 5th floor, 5 cm behind the rail at RUN[1]: its lid (0.80 m, hinged on the +Y edge)
    stands 0.80 m high when open, under the roof slab. The roof opening is 0.90 x 1.00 m; its middle is 0.18 m in front
    of the attic opening, out of the zone of the attic ladder (main.js `ladderZone`: 0.1 m round the opening)."""
    a = (s.c - 0.45, RUN[1] + 0.05, s.c + 0.45, RUN[1] + 0.87)
    r = (s.c - 0.45, a[1] - 0.68, s.c + 0.45, a[1] + 0.32)
    return a, r


def blender_rect(r):
    """Package rectangle -> Blender world (X0, X1, Y0, Y1)."""
    return r[1] + AX, r[3] + AX, -(r[2] + BZ), -(r[0] + BZ)


def attic_walls():
    return [(0.0, 0.0, LENGTH, OUT_T), (0.0, DEPTH - OUT_T, LENGTH, DEPTH), (0.0, 0.0, END_T, DEPTH), (LENGTH - END_T, 0.0, LENGTH, DEPTH)] \
        + [(e - 0.14, 0.0, e + 0.14, DEPTH) for e in EDGES[1:-1]]


def build_slabs(k, fr):
    """The floor of the basement, the floor slabs, the slab and the walls of the cold attic, the flat roof. The attic
    slab and the roof are open at the hatches of each stair hall (`hatches`); a curb stands on the roof round each
    roof hatch."""
    np = k.np
    gs = k.GEO['solid']
    voids = {lvl: stair_voids(lvl) for lvl in FLOORS}
    halls = [(s.hl, 0.0, s.hr, HALL_Y) for s in SECTIONS]
    common = [(s.hl, 0.0, s.hr, NICHE_Y - OUT_T) for s in SECTIONS]       # the landing and the corridor of the 1st floor
    roof = (-0.08, -0.08, LENGTH + 0.08, DEPTH + 0.08)
    up = [hatches(s)[0] for s in SECTIONS]          # the attic hatches
    out = [hatches(s)[1] for s in SECTIONS]         # the roof hatches
    grid = K.Grid(np, [BODY, roof] + halls + common + attic_walls() + up + out + [v for vs in voids.values() for v in vs])
    foot, land, land1 = grid.mask([BODY]), grid.mask(halls), grid.mask(common)
    in_void = lambda x, y, lvl: any(v[0] - 0.02 < x < v[2] + 0.02 and v[1] - 0.02 < y < v[3] + 0.02 for v in voids[lvl])

    def void_side(x, y, lvl):
        """The edge of a floor slab in the opening of a flight: a strip of the wall of the stair hall."""
        if lvl != 'F1':
            return 'plaster'
        if y > NICHE_Y - 0.01:
            return 'k14_brick'                          # the yard niche
        return 'k14_stairpaint_low' if any(x < s.c + ROOM_T and x > s.hl - 0.02 for s in SECTIONS) or y < RUN[1] + 0.01 else 'whitewash'
    K.extrude(k, fr, gs, grid, foot, BASE - 0.2, BASE, lambda x, y, n: None, {'concrete': foot}, None)
    for lvl in FLOORS:
        floor = foot & ~grid.mask(voids[lvl])
        side = lambda x, y, n, lvl=lvl: void_side(x, y, lvl) if in_void(x, y, lvl) else facade(x, y, n)
        top = land1 if lvl == 'F1' else land
        K.extrude(k, fr, gs, grid, floor, FLOOR[lvl] - SLAB, FLOOR[lvl], side, {'terrazzo': top, 'concrete': ~top},
                  {'concrete': floor} if lvl == 'F1' else {'stair_ceiling': floor & land, 'ceiling': floor & ~land})
    in_rect = lambda x, y, rs: any(r[0] - 0.02 < x < r[2] + 0.02 and r[1] - 0.02 < y < r[3] + 0.02 for r in rs)
    K.extrude(k, fr, gs, grid, foot & ~grid.mask(up), ATTIC - SLAB, ATTIC, lambda x, y, n: 'concrete' if in_rect(x, y, up) else facade(x, y, n),
              {'concrete': foot}, {'ceiling': foot})
    walls = grid.mask(attic_walls())
    outside = lambda x, y, n: (y < 0.01 and n[1] < 0) or (y > DEPTH - 0.01 and n[1] > 0) or (x < 0.01 and n[0] < 0) or (x > LENGTH - 0.01 and n[0] > 0)
    K.extrude(k, fr, gs, grid, walls, ATTIC, ROOF, lambda x, y, n: facade(x, y, n) if outside(x, y, n) else 'concrete', None, None)
    top = grid.mask([roof]) & ~grid.mask(out)
    K.extrude(k, fr, gs, grid, top, ROOF, ROOF_TOP, lambda x, y, n: 'concrete' if in_rect(x, y, out) else 'flashing', {'roof': top}, {'concrete': top})
    # the curbs: 4 walls on the roof round each roof hatch, their inner faces in the planes of the sides of the opening
    curb = lambda kk, cc, n: 'flashing' if kk == '+z' else 'concrete'
    for x0, y0, x1, y1 in out:
        o = CURB_T
        fr.box(gs, x0 - o, x1 + o, y0 - o, y0, ROOF_TOP, CURB, curb, skip=('-z',))
        fr.box(gs, x0 - o, x1 + o, y1, y1 + o, ROOF_TOP, CURB, curb, skip=('-z',))
        for a, b in ((x0 - o, x0), (x1, x1 + o)):
            fr.box(gs, a, b, y0, y1, ROOF_TOP, CURB, curb, skip=('-z', '-x', '+x'))


# The loggias from the street photos (April 2024, June 2026): for each loggia of LOGGIAS the floors F1..F5, the outer face of
# the screen (c concrete, w white siding, g green, o orange, r rusty sheets, d dark tiles) and '#' = glazed.
LOGGIA_LOOK = [
    ('d#', 'r#', 'g', 'w#', 'c#'),        # S1, at the end of the house
    ('w#', 'c', 'o#', 'w#', 'c#'),        # S1 | S2
    ('w#', 'c', 'w#', 'w#', 'w#'),
    ('w#', 'c#', 'w#', 'c', 'c#'),        # S2 | S3
    ('w#', 'c', 'w#', 'g', 'c#'),
    ('c', 'd#', 'c', 'c', 'w#'),          # S3, at the end of the house
]
SHEET = dict(c='k14_rail', w='k14_sheet_white', g='k14_sheet_green', o='k14_sheet_orange', r='k14_sheet_rust', d='metal_dark')


def rail_line(k, fr, pts, z):
    """A thin railing on the roof along the package points `pts`: posts each 2 m or less, two rails at 0.4 and 0.8 m."""
    gd, gc = k.GEO['deco'], k.GEO['col']
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        for h in (0.4, 0.8):
            fr.beam(gd, (x0, y0, z + h), (x1, y1, z + h), 0.03, 0.03, 'metal_dark')
        n = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / 2.0))
        for i in range(n + 1):
            x, y = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
            fr.box(gd, x - 0.015, x + 0.015, y - 0.015, y + 0.015, z, z + 0.8, 'metal_dark', skip=('-z',))
        fr.box(gc, min(x0, x1) - 0.02, max(x0, x1) + 0.02, min(y0, y1) - 0.02, max(y0, y1) + 0.02, z, z + 0.85, 'concrete')


def build_roof_rails(k, fr):
    """The railing on the edge of the roof and on the towers (street photos)."""
    e, z, zt = 0.10, ROOF_TOP, TOWER_TOP + 0.07
    first, last = SECTIONS[0], SECTIONS[-1]
    rail_line(k, fr, [(first.l - 0.1, e), (e, e), (e, DEPTH - e), (LENGTH - e, DEPTH - e), (LENGTH - e, e), (last.r + 0.1, e)], z)
    for s, t in zip(SECTIONS, SECTIONS[1:]):
        rail_line(k, fr, [(s.r + 0.1, e), (t.l - 0.1, e)], z)
    for s in SECTIONS:
        rail_line(k, fr, [(s.l + e, -e), (s.l + e, s.f + e), (s.xf - e, s.f + e), (s.xf - e, s.yr + e), (s.r - e, s.yr + e), (s.r - e, -e)], zt)


def build_foot(k, fr):
    """The light wells of the basement along the street facade (a concrete rim with a grating) and the downpipe beside
    each tower (street photos)."""
    gs, gd = k.GEO['solid'], k.GEO['deco']
    z0, z1 = GROUND, GROUND + 0.14
    for s in SECTIONS:
        for x in (s.l - 3.9, s.r + 1.9):
            a, b, d, w = x, x + 1.7, -0.62, 0.10
            fr.box(gs, a, b, d, d + w, z0, z1, 'curb', skip=('-z',))
            for p in (a, b - w):
                fr.box(gs, p, p + w, d + w, 0.0, z0, z1, 'curb', skip=('-z', '-x', '+x'))
            fr.box(gs, a + w, b - w, d + w, 0.0, z0, z0 + 0.03, 'metal_dark', skip=('-z', '-x', '+x', '-y', '+y'))
            for i in range(11):
                t = a + w + (i + 0.5) * (b - a - 2 * w) / 11
                fr.box(gd, t - 0.012, t + 0.012, d + w, 0.0, z1 - 0.03, z1 - 0.005, 'galvanized', skip=('-z',))
        fr.box(gd, s.r + 0.05, s.r + 0.11, -0.09, -0.03, GROUND, GROUND + 2.6, 'metal_dark', skip=('-z',))


def build_facade(k, fr):
    """The parts of the facades that stand out of the walls: a brick pilaster at each section edge and the small
    dark vents of the attic (6 for each wall field) on both long facades; on the yard facade a brick pilaster also at
    the inner side of each loggia and beside each yard niche (sheet 15). The screens of the loggias: a panel of 1.0 m
    with a cap, and the sheets and the glazing of LOGGIA_LOOK."""
    gs, gd, gc = k.GEO['solid'], k.GEO['deco'], k.GEO['col']
    brick = lambda kk, c, n: 'flashing' if kk == '+z' else 'k14_brick'
    for e in EDGES:         # at the ends of the house as wide as the end wall, between two loggias as the wall between them
        end = (0.0, END_T) if e == 0 else (LENGTH - END_T, LENGTH) if e == LENGTH else None
        a, b = end or (e - 0.18, e + 0.18)
        fr.box(gs, a, b, -0.12, 0.0, GROUND - 0.3, ROOF, brick, skip=('-z',))
        a, b = end or (e - SECT_T / 2, e + SECT_T / 2)
        fr.box(gs, a, b, DEPTH, DEPTH + 0.12, GROUND - 0.3, ROOF, brick, skip=('-z', '-x'))
    for s in SECTIONS:
        for a, b in ((s.L, s.l), (s.r, s.R)):
            for i in range(6):
                t = a + (i + 0.5) * (b - a) / 6
                fr.box(gd, t - 0.046, t + 0.046, -0.016, 0.0, 14.33, 14.423, 'metal_dark')
        piers = [s.loggias[0][2] + OUT_T / 2, s.loggias[1][0] - OUT_T / 2]
        for x in piers:
            fr.box(gs, x - 0.18, x + 0.18, DEPTH, DEPTH + 0.12, GROUND - 0.3, ROOF, brick, skip=('-z', '-x'))
        # beside the niche: from its left wall outward, so that the opening of the niche stays free
        fr.box(gs, s.hl - 0.36, s.hl, DEPTH, DEPTH + 0.12, GROUND - 0.3, ROOF, brick, skip=('-z', '-x'))
        for a, b in ((s.L + 0.18, piers[0] - 0.18), (piers[0] + 0.18, s.hl - 0.36), (s.hl, piers[1] - 0.18), (piers[1] + 0.18, s.R - 0.18)):
            n = max(1, round((b - a) / 2.2))
            for i in range(n):
                t = a + (i + 0.5) * (b - a) / n
                fr.box(gd, t - 0.046, t + 0.046, DEPTH, DEPTH + 0.016, 14.33, 14.423, 'metal_dark')
    # the loggia screens: between the walls on the two sides of a loggia, 1 cm behind the edge of its slab
    for looks, (a, _, b, _) in zip(LOGGIA_LOOK, LOGGIAS):
        for f, look in zip(FLOORS, looks):
            z = FLOOR[f]
            m = 'k14_screen_old' if look[0] == 'c' else SHEET[look[0]]
            rail = lambda kk, c, n: 'concrete' if kk == '+z' else m if kk == '+x' else 'k14_rail'
            fr.box(gs, a, b, DEPTH - 0.09, DEPTH - 0.01, z, z + 0.98, rail, skip=('-z',))
            if look[0] in 'gor':          # the ribs of a corrugated sheet
                n = round((b - a) / 0.2)
                for i in range(n):
                    t = a + (i + 0.5) * (b - a) / n
                    fr.box(gd, t - 0.03, t + 0.03, DEPTH - 0.01, DEPTH + 0.005, z + 0.02, z + 0.97, m, skip=('-x', '-z', '+z'))
            elif look[0] == 'w':          # siding boards
                for i in range(1, 7):
                    fr.box(gd, a, b, DEPTH - 0.01, DEPTH + 0.004, z + i * 0.14 - 0.01, z + i * 0.14 + 0.01, 'k14_rail', skip=('-x', '+y', '-y'))
            if look[1:] == '#':           # glazed: a window on the cap of the screen, up to the slab above
                k.window_unit(fr, True, DEPTH - 0.02, -1, a, b, z + 1.03, z + FH - SLAB, style='loggia')
            fr.box(gd, a, b, DEPTH - 0.11, DEPTH + 0.01, z + 0.98, z + 1.03, 'concrete', skip=('-z',))
            # The exposed loggia caps have a narrow folded drip edge. Stop at
            # each pier and keep the three-sash glazing clear.
            if look == 'c':
                fr.box(gd, a + 0.01, b - 0.01, DEPTH + 0.01, DEPTH + 0.045,
                       z + 0.982, z + 1.028, 'flashing', skip=('-x',))
            fr.box(gc, a, b, DEPTH - 0.11, DEPTH + 0.01, z, z + 1.1, 'concrete')


# ----------------------------------------------------------------------------- stair halls

def build_stair(k, s):
    """One stair hall (Kalkunes14_Plans.pdf, sheets 03, 08, 16, 19). The street door D1 in the front of the tower
    opens at the level of the ground (-0.875); 5 risers go up to the landing of the 1st floor; from each floor 2
    flights of 8 risers with a mid landing in the tower, at a window in its left side wall. The flights go from the
    bearing walls of the hall to the gap in the middle. Behind the landing of the 1st floor the corridor goes to the
    yard: 3 risers down to the yard door D2 (-0.525) and its niche, 2 risers down from the niche to the ground. Beside
    the corridor a flight of 15 risers goes down to the basement, toward the yard."""
    fr = Frame(k)
    gs, gd, gc = k.GEO['solid'], k.GEO['deco'], k.GEO['col']
    c, hl, hr, il, ir, f, fi = s.c, s.hl, s.hr, s.il, s.ir, s.f, s.fi
    xf, xi, yr, yi = s.xf, s.xi, s.yr, s.yi
    left, right = (hl, c - 0.08), (c + 0.08, hr)
    land = lambda kk, cc, n: 'terrazzo' if kk == '+z' else ('stair_ceiling' if kk == '-z' else 'plaster')
    mids = [FLOOR[lvl] + FH / 2 for lvl in FLOORS[:-1]]

    CHAMBER, BACK = mids[0] - 0.14, -0.55         # the ceiling of the refuse chamber and the front face of its back wall

    def shell(kk, cc, n):
        """A wall of the tower: brick outside and in the reveals, plaster in the stair hall."""
        x, y, z = plan_of(cc)
        if abs(n[2]) > 0.5:         # LOW_TOP: a joint of the two paints in the wall, not a face
            return None if min(abs(z - LOW_TOP), abs(z - CHAMBER)) < 0.01 else 'flashing' if z > TOWER_TOP - 0.01 else 'concrete'
        nx, ny = plan_dir(n)
        x, y = x + nx * 0.02, y + ny * 0.02          # a point in front of the face
        if z > GROUND and il < x < s.r and y > fi and (x < xi or y > yi):
            if z < CHAMBER and x < xi and y < BACK:
                return 'whitewash'
            return 'k14_stairpaint_low' if z < LOW_TOP else 'k14_stairpaint'
        # y = 0: the end of a side wall. It stands 4 to 11 cm out of the wall of the stair hall behind it.
        return 'k14_stairpaint_low' if y > 0.0 and z < LOW_TOP else 'k14_stairpaint' if y > 0.0 else 'k14_brick'

    # The tower (`Section`): the front wall with the ribbed door of the refuse chamber, the return wall, the wall of the
    # recess with the street door and 4 windows, the right wall, the left wall with 4 windows
    z0 = GROUND - 0.5
    joints = (GROUND, LOW_TOP, CHAMBER)
    across = Frame(k, lambda a, d: (d, a))
    panes = [(*s.pane, m + 0.85, m + 1.80) for m in mids]
    K.wall_with_holes(fr, gs, s.l, xf, f, fi, z0, TOWER_TOP, [(*s.refuse, GROUND, GROUND + 2.10)], shell, joints)
    K.wall_with_holes(across, gs, fi, yr, xi, xf, z0, TOWER_TOP, [], shell, joints)
    K.wall_with_holes(fr, gs, xi, s.r, yr, yi, z0, TOWER_TOP, [(*s.door, GROUND, GROUND + 2.10)] + panes, shell, joints)
    for a0, a1, za, zb in panes:
        k.window_unit(fr, True, yr + 0.10, 1, a0, a1, za, zb, style='single')
    K.wall_with_holes(across, gs, yi, 0.0, s.r - OUT_T, s.r, z0, TOWER_TOP, [], shell, joints)
    wins = [(-1.69, -0.54, m + 0.80, m + 1.98) for m in mids]
    K.wall_with_holes(across, gs, fi, 0.0, s.l, s.l + OUT_T, z0, TOWER_TOP, wins, shell, joints)
    for a0, a1, za, zb in wins:
        k.window_unit(fr, False, s.l + 0.151, 1, a0, a1, za, zb, style='single')
        # A projecting concrete lintel above each side window of the brick tower.
        # Package +X points into the wall here (Blender -Y).
        fr.box(gd, s.l - 0.055, s.l, a0 - 0.14, a1 + 0.14, zb, zb + 0.17, 'concrete', skip=('-y',))
    flash = lambda kk, cc, n: 'roof' if kk == '+z' else 'flashing'
    fr.box(gs, s.l - 0.05, xf + 0.05, f - 0.05, 0.0, TOWER_TOP, TOWER_TOP + 0.07, flash)
    fr.box(gs, xf + 0.05, s.r + 0.05, yr - 0.05, 0.0, TOWER_TOP, TOWER_TOP + 0.07, flash, skip=('+y',))

    def floors(za, zb, y1, skip=()):
        """A slab in the two parts of the tower, up to y1."""
        fr.box(gs, il, xi, fi, y1, za, zb, land, skip=skip)
        fr.box(gs, xi, ir, yi, y1, za, zb, land, skip=skip)

    floors(ATTIC - SLAB, ATTIC, 0.0, ('-x', '+x', '-y', '+y'))
    k.door_leaf(f'door_J{s.i + 1}_entrance', fr, True, yr + 0.10, s.door[0] + DOOR_GAP, s.door[1] - DOOR_GAP, GROUND + DOOR_GAP, GROUND + 2.10 - DOOR_GAP,
                yr + 0.10, 0.05, 'k14_steel_door', (0, 1), 'entrance')
    k.door_leaf(f'door_J{s.i + 1}_refuse', fr, True, f + 0.06, s.refuse[0] + DOOR_GAP, s.refuse[1] - DOOR_GAP, GROUND + DOOR_GAP, GROUND + 2.10 - DOOR_GAP,
                f + 0.06, 0.05, 'k14_door', (0, 1), 'refuse')
    fr.box(gd, s.door[1] + 0.10, s.door[1] + 0.18, yr - 0.03, yr, GROUND + 1.25, GROUND + 1.40, 'galvanized', skip=('+x',))     # the code lock
    # the refuse chamber (street photos; the report on series 103: a chamber with a door of its own beside the entrance, a chute
    # from the mid landings): its back wall and its right wall under the first mid landing, a container, the chute
    paint = lambda kk, cc, n: ('k14_stairpaint_low' if plan_of(cc)[2] < LOW_TOP else 'k14_stairpaint') if kk in ('+x', '-y') else 'whitewash' if abs(n[2]) < 0.5 else None
    for za, zb in ((GROUND, LOW_TOP), (LOW_TOP, CHAMBER)):
        fr.box(gs, il, xi, BACK, BACK + 0.12, za, zb, paint)
        fr.box(gs, xi - 0.12, xi, yr, BACK, za, zb, paint, skip=('+x', '-x'))
    fr.box(gd, xi - 0.78, xi - 0.14, fi + 0.10, fi + 0.62, GROUND, GROUND + 0.95, 'galvanized', skip=('-z',))
    px, py, pr = xi - 0.30, fi + 0.27, 0.20
    ring = [(px + pr * math.cos(math.pi * i / 4), py + pr * math.sin(math.pi * i / 4)) for i in range(9)]
    for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
        nh = ((x0 + x1) / 2 - px, (y0 + y1) / 2 - py, 0)
        fr.poly(gs, [(x0, y0, CHAMBER - 0.35), (x1, y1, CHAMBER - 0.35), (x1, y1, ATTIC - SLAB), (x0, y0, ATTIC - SLAB)], 'concrete', nh)
    for m in mids:
        fr.box(gd, px - 0.15, px + 0.15, py + pr - 0.03, py + pr + 0.04, m + 0.70, m + 1.00, 'metal_dark')
    # the canopy over both doors, the bracket of the old lamp on the brick wall
    top = lambda kk, cc, n: 'roof' if kk == '+z' else 'concrete' if kk == '-z' else 'metal_dark'
    fr.box(gs, s.canopy[0], xf, f - 0.40, f, GROUND + 2.24, GROUND + 2.40, top, skip=('+x', '-y'))
    fr.box(gs, xf, s.canopy[1], f - 0.40, yr, GROUND + 2.24, GROUND + 2.40, top, skip=('+x', '+y'))
    fr.box(gs, xf, s.r, f, yr, GROUND - 0.2, GROUND, lambda kk, cc, n: 'asphalt' if kk == '+z' else 'concrete', skip=('-z',))
    za = mids[1] + 0.9
    fr.box(gd, px - 0.33, px - 0.29, f - 0.05, f, za, za + 0.75, 'metal_dark', skip=('+x',))
    fr.beam(gd, (px - 0.31, f - 0.03, za + 0.72), (px - 0.31, f - 0.42, za + 0.98), 0.035, 0.035, 'metal_dark')
    # the entrance level: the floor at the door and under the first flights; 5 risers to the 1st floor. The basement
    # room under the stair hall has this floor as a low ceiling.
    floors(GROUND - 0.2, GROUND, 0.0, ('-z',))
    fr.box(gs, hl, c, 0.0, RUN[1], GROUND - 0.2, GROUND, land)
    fr.box(gs, c, hr, 0.0, RUN[1], GROUND - 0.2, GROUND, land)
    fr.box(gs, hl, c, RUN[1] - 0.12, RUN[1], GROUND, FLOOR['F1'] - 0.2, 'k14_stairpaint_low', skip=('-z',))
    K.flight(k, fr, right, ENTRY, GROUND, RUN[1], FLOOR['F1'], 5, rail=right[0] + 0.02, blocks=GROUND)
    # the corridor to the yard: 3 risers down, the floor of the yard door and of the niche, 3 risers to the ground.
    # The floor lies over the basement; the walls round it go down to it (the floor slab of the 1st floor is open there)
    a, b, e = hl, c - ROOM_T / 2, c + 0.04
    door = (c - 1.42, c - 0.22)                 # the opening of the yard door (sheet 03: 1.20 m)
    yard = lambda kk, cc, n: 'concrete' if kk in ('+z', '+x') else 'plaster'
    K.flight(k, fr, (a, b), STEPS[1], YARD, STEPS[0], FLOOR['F1'], 3)
    fr.box(gs, a, b, STEPS[1], DEPTH, YARD - 0.2, YARD, lambda kk, cc, n: ('terrazzo' if plan_of(cc)[1] < NICHE_Y - OUT_T else 'concrete') if kk == '+z' else yard(kk, cc, n), skip=('+y',))
    fr.box(gs, b, e, NICHE_Y - OUT_T, DEPTH, YARD - 0.2, YARD, yard, skip=('+y', '-y'))
    K.flight(k, fr, (a - 0.36, e), DEPTH + 0.72, GROUND, DEPTH + 0.12, YARD, 3, blocks=GROUND)
    fr.box(gs, a, e, DEPTH, DEPTH + 0.12, GROUND, YARD, 'concrete', skip=('-z', '-x'))
    for u0, u1 in ((a, door[0]), (door[1], e)):           # the yard wall beside the door, below the floor slab
        fr.box(gs, u0, u1, NICHE_Y - OUT_T, NICHE_Y, YARD, FLOOR['F1'], lambda kk, cc, n: 'k14_brick' if kk == '+x' else 'k14_stairpaint_low', skip=('-z', '+z'))
    fr.box(gs, e, e + 0.2, NICHE_Y - OUT_T, DEPTH - OUT_T, YARD - 0.2, -SLAB, lambda kk, cc, n: 'k14_brick' if kk == '+y' else 'plaster', skip=('+z',))
    fr.box(gs, b, c + ROOM_T / 2, STEPS[0], NICHE_Y - OUT_T, YARD - 0.2, -SLAB, lambda kk, cc, n: 'k14_stairpaint_low' if kk == '+y' else 'whitewash', skip=('+z',))
    # a brick lining of 12 cm on the right side of the niche: the face of its wall is in the light of the basement room
    # behind it (lights.js: 2 cells of 10 cm into its walls; one grid row up to the floor slab of the 1st floor), and
    # that room is dark
    fr.box(gs, e - 0.12, e, NICHE_Y, DEPTH, YARD, FH - SLAB, 'k14_brick', skip=('-y', '-z', '+z'))
    # the flights and the mid landings; the first mid landing is thinner: the street door opens under it
    for lvl, m in zip(FLOORS, mids):
        z = FLOOR[lvl]
        t = 0.14 if lvl == 'F1' else 0.2
        K.flight(k, fr, left, RUN[1], z, RUN[0] + 0.30, m, 8, rail=left[1] - 0.02)
        floors(m - t, m, RUN[0])
        fr.box(gs, hl, c, RUN[0], RUN[0] + 0.30, m - t, m, land, skip=('-x',))
        K.flight(k, fr, right, RUN[0], m, RUN[1] - 0.30, z + FH, 8, rail=right[0] + 0.02)
        # the rail of the mid landing at the gap between the flights
        fr.box(gc, c - 0.08, c + 0.08, RUN[0] - 0.02, RUN[0] + 0.02, m, m + 1.1, 'concrete')
    # the 5th floor: a rail at the edge of the landing, over the flight that comes up
    z5 = FLOOR['F5']
    for p0, p1 in (((hl, RUN[1]), (c, RUN[1])), ((c, RUN[1]), (c, RUN[1] - 0.30))):
        fr.beam(gd, (*p0, z5 + 0.94), (*p1, z5 + 0.94), 0.05, 0.05, 'handrail')
        n = max(2, round(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / 0.15))
        for i in range(n + 1):
            x, y = p0[0] + (p1[0] - p0[0]) * i / n, p0[1] + (p1[1] - p0[1]) * i / n
            fr.box(gd, x - 0.009, x + 0.009, y - 0.009, y + 0.009, z5, z5 + 0.94, 'metal_dark')
        fr.box(gc, min(p0[0], p1[0]) - 0.02, max(p0[0], p1[0]) + 0.02, min(p0[1], p1[1]) - 0.02, max(p0[1], p1[1]) + 0.02, z5, z5 + 1.1, 'concrete')
    # The hatch to the attic over the landing of the 5th floor (the plan shows its place) and the roof hatch in front
    # of it (`hatches`). The ladder to the attic stands at the edge of the opening next to the rail of the landing; the
    # climber faces the rail (-Y) and steps off forward onto the attic floor, with the head in the roof opening. The
    # lids are hinged on the +Y edge, behind the climber.
    a, r = hatches(s)
    X0, X1, Y0, Y1 = blender_rect(a)
    k.hatch_lid(f'door_J{s.i + 1}_AT_hatch', X0 + 0.01, X1 - 0.01, Y0 + 0.01, Y1 - 0.01, ATTIC + DZ - 0.04, ATTIC + DZ, '+x', 85.0)
    k.ladder(gd, X0, X1, Y0, Y1, '-x', FLOOR['F5'] + DZ, ATTIC + DZ - 0.10, ATTIC + DZ - 0.05, H)
    X0, X1, Y0, Y1 = blender_rect(r)
    o = CURB_T + 0.02
    k.hatch_lid(f'door_J{s.i + 1}_RF_hatch', X0 - o, X1 + o, Y0 - o, Y1 + o, CURB + DZ, CURB + DZ + 0.04, '+x', 105.0, 'galvanized')
    k.ladder(gd, X0, X1, Y0, Y1, '-x', ATTIC + DZ, CURB + DZ - 0.06, CURB + DZ + 0.05, H)
    # the flight down to the basement beside the corridor: 15 risers along the right wall, from the 1st floor at
    # WELL[0] down to the basement at WELL[1]; a rail on the side of the basement room under the corridor
    K.flight(k, fr, (c + ROOM_T / 2, hr), WELL[1], BASE, WELL[0], FLOOR['F1'], 15, rail=c + ROOM_T / 2 + 0.03, blocks=BASE)


# ----------------------------------------------------------------------------- lamps, switches, panels

def place_lights(k, fr):
    """Lamps, wall switches and stair panels of house 14, after those of house 18 in the lists of build_k16.py (the
    index of each is a number of the game server: the order here is a contract). Points are game points; `h` = 3 is
    the house, `sec` the section. The rules are those of house 18 (build_k18.py `place_lights`):
    - each room of a flat: one lamp at the ceiling, in the middle of the largest rectangle of the room; one switch at
      the door on the way from the landing, on the latch side, in the room (bathrooms and toilets: outside);
    - each landing: a bulb on the wall and the panel below it; the passage behind the landing of the 1st floor: a bulb
      at the ceiling; the basement: a bulb on the wall at the foot of the stairs and a bulb at the ceiling of each room on the
      way to other rooms, all on one switch at the foot of the stairs;
    - a lamp under each canopy."""
    LAMPS, SWITCHES, PANELS = k.LAMPS, k.SWITCHES, k.PANELS
    n0 = (len(LAMPS), len(SWITCHES), len(PANELS))
    gc = k.GEO['col']
    gp = lambda x, y, z: [round(y + AX, 3), round(z + DZ, 3), round(x + BZ, 3)]
    turn = lambda n: round(math.atan2(n[1], n[0]), 3)           # package normal -> turn of the model about the vertical
    grect = lambda q: [round(q[1] + AX, 3), round(q[3] + AX, 3), round(q[0] + BZ, 3), round(q[2] + BZ, 3)]
    out = lambda p, n, d=0.001: (p[0] + n[0] * d, p[1] + n[1] * d)
    crc = lambda t: k.zlib.crc32(t.encode()) / 2**32

    def lamp(kind, p, r, lvl, sec, apt, name, rooms, sw, **flags):
        LAMPS.append(dict(k=kind, p=p, r=r, lvl=lvl, apt=apt, name=name, rooms=rooms, sw=sw, h=H, sec=sec, **flags))
        return len(LAMPS) - 1

    def switch(p, n, lamps):
        SWITCHES.append(dict(p=p, r=turn(n), lamps=lamps, h=H))

    plan, misses = {}, []
    for lvl in LEVELS:
        L, names = STATE['plan'][lvl]
        way, links = K.room_ways(L, list(L.halls))
        plan[lvl] = dict(L=L, names=names, way=way, links=links, faces=K.wall_faces(k, L), leaves=K.open_leaves(L), taken=defaultdict(list))

    def spot(q, r, target, half, what, **kw):
        t = K.wall_spot(q['faces'][r], target, half, leaves=q['leaves'][r], taken=q['taken'][r], **kw)
        if t is None:
            misses.append(f'{what} room {r}')
            return None
        q['taken'][r].append(t[1])       # a fixture on the other side of a wall is not in the way
        return t

    def door_switch(q, h, r, what):
        """The place of a switch in room `r` at its door `h`: on the wall of the door, 0.15 m from the latch."""
        x0, y0, x1, y1 = h['rect']
        sg = 1 if h['sides'][1] == r else -1
        latch_hi = not h.get('hinge_end')
        if h['along_x']:
            target, want, u = ((x1 + 0.15) if latch_hi else (x0 - 0.15), y1 if sg > 0 else y0), (0, sg), 0
            hinge = x0 if latch_hi else x1
        else:
            target, want, u = (x1 if sg > 0 else x0, (y1 + 0.15) if latch_hi else (y0 - 0.15)), (sg, 0), 1
            hinge = y0 if latch_hi else y1
        behind = (lambda pt: 1.0 if (pt[u] < hinge) == latch_hi else 0.0) if h['kind'] != 'open' else None
        return spot(q, r, target, K.SWITCH_HALF, what, want=want, penalty=behind)

    for s in SECTIONS:
        name = s.name
        hall = [grect((s.hl, s.fi, s.hr, HALL_Y))]
        for col, lvl in enumerate(LEVELS):
            q = plan[lvl]
            L, names, rs = q['L'], q['names'], q['L'].halls[s.i]
            if lvl == 'B1':
                sw = len(SWITCHES)
                t = spot(q, rs, (s.hl, 11.2), 0.08, f'{name} basement bulb', want=(1, 0))
                ids = [lamp('bulb_wall', gp(*out(t[1], t[2]), BASE + 1.85), turn(t[2]), lvl, name, None, 'Спуск', [grect(v) for v in L.region_rects(rs)], sw, stair=True, column=0)]
                for r in sorted(q['way'], key=lambda r: (q['way'][r][2], r)):
                    door, before, steps = q['way'][r]
                    root = r
                    while q['way'][root][0] is not None:
                        root = q['way'][root][1]
                    rects = L.region_rects(r)
                    area = sum((v[2] - v[0]) * (v[3] - v[1]) for v in rects)
                    if root != rs or not steps or (steps > 1 and len(q['links'][r]) < 2 and area < 15):
                        continue
                    # at the ceiling: the walls of a passage are full of doors
                    ids.append(lamp('bulb_ceiling', gp((rects[0][0] + rects[0][2]) / 2, (rects[0][1] + rects[0][3]) / 2, CEIL[lvl]), 0.0, lvl, name, None,
                                    names[r]['name'], [grect(v) for v in rects], sw))
                t = spot(q, rs, (s.hl, 10.4), K.SWITCH_HALF, f'{name} basement switch', want=(1, 0))
                switch(gp(*out(t[1], t[2]), BASE + k.SW_H), t[2], ids)
                continue
            flats = sorted(((info['apt'] or '', info['name'], r) for r, info in names.items()
                            if (info['apt'] and info['apt'].startswith(f'{name}-{lvl}-')) or (info['name'] == 'Коридор' and block_at(L.region_rects(r)[0][0] + 0.2) == s.i)),
                           key=lambda t: ('LMR'.index(t[0][-1]) if t[0] else 3, t[1], t[2]))
            for apt, room, r in flats:
                rects = L.region_rects(r)
                x0, y0, x1, y1 = rects[0]
                like = {'Ванная': 'Душ', 'Холл': 'Прихожая'}.get(room, room)
                kind = k.lamp_kind(apt or name, like)
                if kind.startswith('fluor') and max(x1 - x0, y1 - y0) < 1.6:
                    kind = 'plafond'
                turn_ = crc(f'{apt}:{room}') * 2 * math.pi / 5 if kind == 'chandelier' else math.pi / 2 if kind.startswith('fluor') and x1 - x0 > y1 - y0 else 0.0
                door, before, _ = q['way'].get(r, (None, 0, 0))
                where = before if room in K.BATHS else r
                t = door_switch(q, door, where, f'{apt} {room} switch') if door else None
                if t is None:
                    misses.append(f'{apt} {room}: switch not at the door')
                    t = spot(q, r, ((x0 + x1) / 2, (y0 + y1) / 2), K.SWITCH_HALF, f'{apt} {room} switch')
                # the lamp of the corridor: in the middle of the way from the landing to the yard door, at the top of the
                # flight to the basement
                at = ((s.hl + s.c) / 2, (HALL_Y + NICHE_Y) / 2) if room == 'Коридор' else ((x0 + x1) / 2, (y0 + y1) / 2)
                i = lamp(kind, gp(*at, CEIL[lvl]), round(turn_, 3), lvl, name, apt or None, room, [grect(v) for v in rects], len(SWITCHES))
                switch(gp(*out(t[1], t[2]), FLOOR[lvl] + k.SW_H), t[2], [i])
            # the landing: the panel on the wall at its end, on the left of the door straight ahead; the bulb above it
            t = spot(q, rs, (s.hl + 0.55, HALL_Y), K.PANEL_W / 2 + 0.04, f'{name} {lvl} panel', want=(0, -1), ok=lambda x, y: y > RUN[1] + 0.3)
            (px, py), n = t[1], t[2]
            dead = dict(dead=True) if k.zlib.crc32(f'dead:K14:{name}:{lvl}'.encode()) % 100 < 12 else {}
            lamp('bulb_wall', gp(*out(t[1], n), FLOOR[lvl] + K.BULB_H), turn(n), lvl, name, None, 'Площадка', hall, -1, stair=True, column=col, **dead)
            PANELS.append(dict(p=gp(*out(t[1], n), FLOOR[lvl] + K.PANEL_H), r=turn(n), h=H, sec=name, lvl=lvl))
            w = K.PANEL_W / 2
            xs = sorted((px - n[1] * w + n[0] * 0.005, px + n[1] * w + n[0] * (0.005 + K.PANEL_D)))
            ys = sorted((py - n[0] * w + n[1] * 0.005, py + n[0] * w + n[1] * (0.005 + K.PANEL_D)))
            fr.box(gc, xs[0], xs[1], ys[0], ys[1], FLOOR[lvl] + K.PANEL_H - 0.46, FLOOR[lvl] + K.PANEL_H + 0.46, 'metal_dark')
    for s in SECTIONS:       # under the canopy of each entrance; the long side of the lamp along the facade
        lamp('bulkhead', gp(sum(s.door) / 2, (s.f + s.yr) / 2, GROUND + 2.24), round(math.pi / 2, 3), 'F1', s.name, None, 'Подъезд', [], -1, out=True)
    print('K14 lamps', len(LAMPS) - n0[0], 'switches', len(SWITCHES) - n0[1], 'panels', len(PANELS) - n0[2], 'without a place', misses)


# ----------------------------------------------------------------------------- site

ROAD = (-24.3, -18.3)        # game x of the road in front of the entrances (OpenStreetMap: way 716932374)


PATH_X = 6.0                 # game x of the path behind the house (OpenStreetMap: way 716932422)


def pads():
    """Blender rectangles (X0, X1, Y0, Y1) of the asphalt pads from each street door to the road in front of the
    house. The street doors are at the level of the ground: a pad meets the floor of the tower without a step."""
    return [(ROAD[1], s.f + AX, -(s.pad[1] + BZ), -(s.pad[0] + BZ)) for s in SECTIONS]


def yard_pads():
    """Blender rectangles (X0, X1, Y0, Y1) of the asphalt pads from the steps of each yard niche to the path behind
    the house."""
    return [(DEPTH + 0.35 + AX, PATH_X, -(s.c + 0.04 + BZ), -(s.hl + BZ)) for s in SECTIONS]


def build_site(k):
    gd = k.GEO['deco']
    G = GROUND + DZ
    asphalt = lambda kk, c, n: 'asphalt' if kk == '+z' else None
    for X0, X1, Y0, Y1 in pads() + yard_pads():
        k.box(gd, X0, X1, Y0, Y1, G, G + 0.012, asphalt)
    # the curbs of the lawn in front of the house: along the road, and on both sides of each pad (street photos)
    gs, w, h = k.GEO['solid'], 0.14, 0.10
    X0 = ROAD[1]
    sides = [(-Y1, -Y0) for _, _, Y0, Y1 in pads()]              # game z of the pads
    ends = [BZ + 0.5] + [z for a, b in sides for z in (a - w, b + w)] + [BZ + LENGTH - 0.5]
    for a, b in zip(ends[::2], ends[1::2]):
        k.box(gs, X0, X0 + w, -b, -a, G, G + h, 'curb', skip=('-z',))
    for a, b in sides:
        for z in (a - w, b):
            k.box(gs, X0, SECTIONS[0].f + AX - 0.6, -(z + w), -z, G, G + h, 'curb', skip=('-z',))


def bushes():
    """(game x, game z, scale) of the lilacs and the clipped bushes round the house (street photos); build_site.py
    `place_trees` puts the kind `lilac` of the tree atlas there."""
    big = [(-14.6, -69.6, 1.35), (-12.6, -70.6, 1.25), (-10.4, -69.8, 1.1), (-14.8, -15.6, 1.2), (-12.8, -14.9, 1.1),
           (2.9, -19.4, 1.25), (3.6, -21.6, 1.15), (3.0, -23.4, 0.95), (3.4, -52.6, 0.95), (3.7, -47.8, 1.0), (3.4, -34.6, 0.9)]
    low = [(x, s.c + BZ + d, k) for s in SECTIONS for x, d, k in ((-14.6, -3.0, 0.55), (-15.4, -3.3, 0.5))]
    low += [(-14.7, SECTIONS[0].c + BZ + 3.2, 0.5), (-14.6, SECTIONS[2].c + BZ + 3.1, 0.5), (3.2, -30.6, 0.45), (3.3, -32.0, 0.5), (3.2, -44.6, 0.45)]
    return big + low


def platform():
    """Game rectangles [x0, z0, x1, z1] where the ground is the ground of the house (GROUND + DZ): the house with
    1.5 m round it, its pads, the road in front of its entrances and the pads behind it to the path (build_site.py
    `levels`). At the end next to house 16 the rectangle stops 0.5 m from the wall: the ground of house 16 is 0.7 m
    higher."""
    return [[ROAD[0] - 0.5, BZ - 1.5, AX + DEPTH + 1.5, BZ + LENGTH + 0.5]] + [[X0, -Y1 - 0.5, X1 + 0.5, -Y0 + 0.5] for X0, X1, Y0, Y1 in yard_pads()]


def ground_holes():
    """Game polygons [(x, z)] where the ground of the site is open: the body over its basement, and the towers
    (their floor is at the level of the ground)."""
    pts = [(0.0, 0.0)]
    for s in SECTIONS:
        pts += [(s.l, 0.0), (s.l, s.f), (s.r, s.f), (s.r, 0.0)]
    pts += [(LENGTH, 0.0), (LENGTH, DEPTH), (0.0, DEPTH)]
    return [[(y + AX, x + BZ) for x, y in pts]]


def build(k):
    """Builds the house with the tools of build_k16.py (`k`: its names) and of build_k18.py. The geometry goes to
    STATE['geo'], apart from the geometry of the other houses; the doors, the window panes, the lamps and the curtain
    places go to the lists of build_k16.py."""
    global K
    K = k.K18
    k.MATDEF['k14_stairpaint'] = ('stairpaint', (4.0, FH, DZ), 0.7, 0, 'stairpaint_n', None)    # the band at F1 + 1.5 m
    k.MATDEF['k14_stairpaint_low'] = ('stairpaint', (4.0, FH, DZ + GROUND), 0.7, 0, 'stairpaint_n', None)
    saved = dict(k.GEO)
    k.GEO.clear()
    STATE.update(levels={}, apartments={}, plan={})
    fr = Frame(k)
    for lvl in LEVELS:
        build_level(k, fr, lvl)
    build_slabs(k, fr)
    build_facade(k, fr)
    build_roof_rails(k, fr)
    build_foot(k, fr)
    for s in SECTIONS:
        build_stair(k, s)
    build_site(k)
    place_lights(k, fr)
    k.FURN.house_grid(k, fr, globals(), H)      # furniture of the flats (build_furniture.py); after the lamps and switches
    STATE['geo'] = dict(k.GEO)
    k.GEO.clear()
    k.GEO.update(saved)
    per = defaultdict(lambda: defaultdict(int))
    for a, v in STATE['apartments'].items():
        per[a.split('-')[1]][v['rooms']] += 1
    print('K14 apartments', len(STATE['apartments']), {f: dict(c) for f, c in sorted(per.items())})
    print('K14 faces', {n: len(g.F) for n, g in STATE['geo'].items()})


def objects(k):
    """(object name, Geo): the static geometry in cells of one section and one level (solid__J2_F3, deco__J1_site),
    for the frustum culling and for the collapse of the game, and the collision helper col__K14."""
    out = []
    for kind in ('solid', 'deco'):
        cells = defaultdict(k.Geo)
        g = STATE['geo'].get(kind)
        for i, f in enumerate(g.F if g else []):
            pts = [g.V[v] for v in f]
            x, y, z = plan_of([sum(p[a] for p in pts) / len(pts) for a in range(3)])
            site = (z < GROUND + 0.1 and (y < -0.01 and not any(t[0] - 0.01 < x < t[2] + 0.01 and y > t[1] - 0.01 for t in TOWERS))) \
                or (z < YARD + 0.01 and y > DEPTH + 0.01)
            lvl = 'site' if site else CELL_LEVELS[sum(z >= c for c in CELL_Z)]
            o = cells[f'J{block_at(x) + 1}_{lvl}']
            b = len(o.V)
            o.V.extend(pts)
            o.UV.extend(g.UV[v] for v in f)
            o.F.append(tuple(range(b, b + len(f))))
            o.M.append(g.M[i])
        out += [(f'{kind}__{key}', c) for key, c in sorted(cells.items())]
    if 'col' in STATE['geo']:
        out.append(('col__K14', STATE['geo']['col']))
    return out


def meta():
    """Data of the house for the game (k16_meta.json, key `k14`), in the form of `k18` (build_k18.py `meta`). The
    rectangles are [x0, z0, x1, z1] in game coordinates."""
    flats = {}
    for g in HOUSE['groups']:
        if g['flat']:
            flats[f"{g['section_hyp']}-F{g['storey']}-{SIDE[g['side_hyp']]}"] = dict(no=g['flat'], area=g['area_m2'])
    apts = {a: dict(rooms=v['rooms'], **flats.get(a, {})) for a, v in sorted(STATE['apartments'].items())}
    return dict(
        name='Kalkūnes iela 14',
        x=AX, y=round(DZ, 3), z=BZ,
        boxes=[world(BODY)] + [world(t) for t in TOWER_PARTS],
        # the brick walls of each tower for the liners of the holes: [x0, z0, x1, z1, thickness], for each section
        towers=[[[round(v, 3) for v in (y0 + AX, x0 + BZ, y1 + AX, x1 + BZ, t)] for x0, y0, x1, y1, t in (
            (s.l, s.f + OUT_T / 2, s.xf, s.f + OUT_T / 2, OUT_T), (s.l + (s.hl - s.l) / 2, s.fi, s.l + (s.hl - s.l) / 2, 0.0, s.hl - s.l),
            ((s.hr + s.r) / 2, s.yi, (s.hr + s.r) / 2, 0.0, s.r - s.hr))] for s in SECTIONS],
        loggias=[world(g) for g in LOGGIAS],
        niches=[world(s.niche) for s in SECTIONS],
        blocks={s.name: world((s.L, s.f, s.R, DEPTH)) for s in SECTIONS},
        roof=round(ROOF_TOP + DZ, 3),
        top=round(TOWER_TOP + 0.07 + DZ, 3),
        ground=round(GROUND + DZ, 3),
        yard=round(YARD + DZ, 3),
        floors={**{lvl: round(LEVEL_Z[lvl] + DZ, 3) for lvl in LEVELS}, 'AT': round(ATTIC + DZ, 3)},
        ceil={**{lvl: round(CEIL[lvl] + DZ, 3) for lvl in LEVELS}, 'AT': round(ROOF + DZ, 3)},
        entry=round(GROUND + DZ, 3),
        # for the wall holes and the collapse (destruction.js): the stair halls with the towers and the flights down
        # to the basement (nothing is cut there), and the rule of `objects` for the cell of a face
        stairs=[world((s.hl, s.fi, s.hr, HALL_Y)) for s in SECTIONS],
        wells=[world((s.c + ROOM_T / 2, WELL[0], s.hr, WELL[1] + 0.3)) for s in SECTIONS],
        cells=dict(y=[round(c + DZ, 3) for c in CELL_Z], rows=[round(e + BZ, 3) for e in EDGES[1:-1]], levels=CELL_LEVELS),
        road=[ROAD[0], round(BZ - 15.0, 3), ROAD[1], round(BZ + LENGTH + 6.0, 3)],
        levels={**STATE['levels'], 'AT': dict(z=round(ATTIC + DZ, 3), rooms=[], fills=[], walls=[
            [round((r[1] + r[3]) / 2 + AX, 3), round(r[0] + BZ, 3), round((r[1] + r[3]) / 2 + AX, 3), round(r[2] + BZ, 3), round(r[3] - r[1], 3)] if r[2] - r[0] >= r[3] - r[1]
            else [round(r[1] + AX, 3), round((r[0] + r[2]) / 2 + BZ, 3), round(r[3] + AX, 3), round((r[0] + r[2]) / 2 + BZ, 3), round(r[2] - r[0], 3)]
            for r in attic_walls()])},
        apartments=apts,
    )


# ----------------------------------------------------------------------------- check build without the other houses

def _check(out_dir):
    import bpy, importlib.util, types
    from mathutils import Vector
    spec = importlib.util.spec_from_file_location('build_k16', os.path.join(ROOT, 'blender', 'build_k16.py'))
    k16 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(k16)
    me = k16.K14
    k = types.SimpleNamespace(**vars(k16))
    k.clear_scene()
    coll = bpy.data.collections.new('K14')
    bpy.context.scene.collection.children.link(coll)
    T = k.make_textures()
    k.K18.textures(k, T)
    me.textures(k, T)
    k.WT.textures(k, T)       # make_materials makes every material of MATDEF: the textures of all parts must exist
    k.K22.textures(k, T)
    k.POND.textures(k, T)
    k.PARK.textures(k, T)
    mats = k.make_materials(T)
    me.build(k)
    for name, g in me.objects(k):
        k.make_object(name, g, coll, mats)
    for name, g, hinge, angle, kind, fixed in k.DOORS:
        k.make_object(name, g, coll, mats, hinge, {'open': angle, 'kind': kind}).rotation_euler[2] = k.DOOR_TURN.get(name, 0.0)
    print('K14 hatches', [d[0] for d in k.DOORS if d[4] == 'hatch'])
    print('K14 ladders', [l for l in k.LADDERS if l['h'] == H])
    for i, pane in enumerate(k.PANES):
        if not pane['door']:
            gp = k.Geo()
            gp.poly(pane['pts'], pane['mat'], None, pane['uv'])
            k.make_object(f'pane__{i}', gp, coll, mats)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, 'k14_meta.json'), 'w', encoding='utf-8') as fh:
        json.dump(dict(k14=me.meta(), lamps=k.LAMPS, switches=k.SWITCHES, panels=k.PANELS, curtains=k.CURTAINS), fh, ensure_ascii=False)
    bpy.ops.export_scene.gltf(filepath=os.path.join(out_dir, 'k14.glb'), export_format='GLB', export_extras=True, export_yup=True)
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
    centre = Vector((DEPTH / 2 + me.AX, -(LENGTH / 2 + me.BZ), 6.0))
    views = dict(front=(-55, 12, 20), rear=(55, -10, 22), end=(-22, -55, 14), top=(0.01, 0, 95))
    # the hatches of S2: the roof hatch from above the roof, the attic ladder from the landing of the 5th floor
    s2 = me.SECTIONS[1]
    hatch = Vector((2.0 + me.AX, -(s2.c + me.BZ), me.CURB + me.DZ))
    landing = Vector((3.6 + me.AX, -(s2.c + 0.9 + me.BZ), me.FLOOR['F5'] + me.DZ + 1.6))
    shots = dict(roof_hatch=(hatch + Vector((-3.0, 2.5, 2.2)), hatch),
                 attic_hatch=(landing, Vector((2.3 + me.AX, -(s2.c + me.BZ), me.ATTIC + me.DZ - 0.6))))
    for name, off in list(views.items()) + list(shots.items()):
        if name in shots:
            cam.location, target = off
            cam.data.lens = 18 if name == 'attic_hatch' else 35
        else:
            cam.location, target = centre + Vector(off), centre
            cam.data.lens = 50
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(out_dir, f'k14_{name}.png')
        bpy.ops.render.render(write_still=True)
    # plans: each floor from above, without the levels over it
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = 52
    for lvl in ('B1', 'F1', 'F2'):
        z = me.LEVEL_Z[lvl] + me.DZ
        cam.location = centre.xy.to_3d() + Vector((0, 0, z + 2.0))
        cam.data.clip_start, cam.data.clip_end = 0.05, 2.6
        cam.rotation_euler = (0, 0, -math.pi / 2)
        scene.render.filepath = os.path.join(out_dir, f'k14_plan_{lvl}.png')
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    import sys
    _check(sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else '/tmp/k14_check')
