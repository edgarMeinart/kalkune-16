"""VAZ-2107: the 4-door saloon with the tall chrome grille. Made from numbers with blender/vehicles/fleet_kit.py.

Measured in the factory drawing of 1982 (3dcar.ru/blueprints/vaz/vaz_2107_1982: 655 + 2424 + 1057 mm, 1620 wide, 1446 high without load,
tracks 1365 / 1321) and in photos of Wikimedia Commons (Category:VAZ-2107). The first half of this file is also the workshop of
vaz2121.py: body solids from tables, arch lips, bumpers, seats, the steering wheel.

    FLEET_KIT=<folder of fleet_kit.py> VEH_OUT=<folder> blender -b -P blender/vehicles/vaz2107.py -- [look] [views]

VEH_OUT gets the glb before packing, the textures and the pictures (default data/glb/vehicles_work). Frame: forward +Y, up +Z, right +X.
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.environ.get('FLEET_KIT', HERE), HERE]
from fleet_kit import Kit, frame, round_poly, link, tris, select_only
import fleet_kit


# ----------------------------------------------------------------------------- the workshop

def curve(table):
    """(place, value) pairs as a smooth function without overshoot (monotone cubic)."""
    p = sorted(table)
    n = len(p)
    d = [(p[i + 1][1] - p[i][1]) / (p[i + 1][0] - p[i][0]) for i in range(n - 1)]
    m = [d[0]] + [0.0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(d, d[1:])] + [d[-1]]

    def f(x):
        x = min(max(x, p[0][0]), p[-1][0])
        i = next((i for i in range(n - 1) if x <= p[i + 1][0]), n - 2)
        h = p[i + 1][0] - p[i][0]
        t = (x - p[i][0]) / h
        return ((1 + 2 * t) * (1 - t) ** 2 * p[i][1] + t * (1 - t) ** 2 * h * m[i] + t * t * (3 - 2 * t) * p[i + 1][1] + t * t * (t - 1) * h * m[i + 1])
    return f


def hull(k, mat, stations, section, nose, tail, bow, ends):
    """The lower body as a closed solid. `section(y)` = half a section from the middle of the floor to the middle of the top: (x, z).
    Behind `ends[1]` and before `ends[0]` the sections lean so that the last ones follow nose(z) and tail(z), `bow` rounder in plan."""
    bm = bmesh.new()
    y1, y0 = ends
    top, low = stations[0], stations[-1]

    def put(x, y, z, w):
        for lim, last, prof, s in ((y1, top, nose, 1), (y0, low, tail, -1)):
            if (y - lim) * s > 0:
                y = lim + (y - lim) / (last - lim) * (prof(z) - s * bow * (x / w) ** 2 - lim)
                break
        return bm.verts.new((x, y, z))
    rows = []
    for y in stations:
        half = section(y)
        w = max(p[0] for p in half)
        rows.append([put(x, y, z, w) for x, z in half] + [put(-x, y, z, w) for x, z in half[-2:0:-1]])
    n = len(rows[0])
    for a, b in zip(rows, rows[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    for row, y in ((rows[0], top), (rows[-1], low)):         # the end faces: level rows from side to side
        half = section(y)
        m, w = len(half), max(p[0] for p in half)
        lines = [[row[i], *[put(half[i][0] * t, y, half[i][1], w) for t in (0.5, 0.0, -0.5)], row[n - i]] for i in range(1, m - 1)]
        for a, b in zip(lines, lines[1:]):
            for i in range(4):
                bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
        for line, end in ((lines[0], row[0]), (lines[-1], row[m - 1])):
            for i in range(4):
                bm.faces.new((line[i], line[i + 1], end))
    return k.add(None, mat, bm)


def plan(z, front, rear, wf, wm, wr, bow_f, bow_r, crown=None, r=0.05):
    """One level of the upper body: a loop seen from above. Width wf at the front corner, wm in the middle, wr at the rear."""
    half = [(0.0, front)]
    for t in (0.3, 0.6, 0.85):
        half.append((wf * t, front - bow_f * t * t))
    c = front - bow_f
    half += [(wf - r * 0.45, c + r * 0.04), (wf - r * 0.12, c - r * 0.30), (wf, c - r)]
    d = rear + bow_r
    a, b = c - r, d + r
    for t in (0.15, 0.33, 0.5, 0.67, 0.85):
        s = 2 * t - 1
        half.append((wm + ((wr if s > 0 else wf) - wm) * s * s, a + (b - a) * t))
    half += [(wr, b), (wr - r * 0.12, d + r * 0.30), (wr - r * 0.45, d - r * 0.04)]
    for t in (0.85, 0.6, 0.3):
        half.append((wr * t, rear + bow_r * t * t))
    half.append((0.0, rear))
    loop = half + [(-x, y) for x, y in half[-2:0:-1]]
    return [(x, y, z + (crown(y) if crown else 0.0)) for x, y in loop]


def upper(k, mat, rings):
    """The upper body: a skin through the levels; the roof is closed by lines from side to side."""
    bm = bmesh.new()
    rows = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(rows[0])
    for a, b in zip(rows, rows[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bm.faces.new(rows[0][::-1])
    top = rows[-1]
    for i in range(n // 2):
        f = [top[i], top[i + 1], top[n - i - 1], top[(n - i) % n]]
        f = [v for j, v in enumerate(f) if v not in f[:j]]
        if len(f) > 2:
            bm.faces.new(f)
    return k.add(None, mat, bm)


def both(k, fn):
    """fn(side) for the left (-1) and the right (+1) side."""
    return [fn(-1), fn(1)]


def sweep(k, node, mat, path, section, closed=False, **kw):
    """A bar with the section (out, z) along a plan path of (x, y) or (x, y, z); `out` = to the right of the way."""
    rings, m = [], len(path)
    for i, p in enumerate(path):
        p = Vector((*p, 0.0)) if len(p) == 2 else Vector(p)
        a = Vector(path[i - 1]) if i or closed else None
        b = Vector(path[(i + 1) % m]) if i + 1 < m or closed else None
        d1 = (p.xy - a.xy).normalized() if a is not None else None
        d2 = (b.xy - p.xy).normalized() if b is not None else None
        d1, d2 = d1 or d2, d2 or d1
        t = (d1 + d2).normalized()
        out = Vector((t.y, -t.x)) / max(0.5, t.dot(d1))
        rings.append([(p.x + out.x * u, p.y + out.y * u, p.z + z) for u, z in section])
    if closed:
        rings.append(rings[0])
    return k.loft(node, mat, rings, caps=not closed, **kw)


def on_skin(tree, side, y, z):
    """The x of the skin at a place of the side view."""
    hit = tree.ray_cast(Vector((side * 3, y, z)), Vector((-side, 0, 0)))
    return None if hit[0] is None else hit[0].x


def arch_shape(c, rx, rz, a0, a1, n):
    return [(c[0] + rx * math.cos(a), c[1] + rz * math.sin(a)) for a in (a0 + (a1 - a0) * i / n for i in range(n + 1))]


def arch_lip(k, mat, tree, side, c, inner, outer, a0, a1, proud, n=14, node='body'):
    """The flared edge of a wheel arch: from the radii `outer` on the skin to `inner`, `proud` metres out, and turned in."""
    rings, last = [], None
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        ca, sa = math.cos(a), math.sin(a)
        at = lambda t, extra=0.0: (c[0] + (inner[0] + (outer[0] - inner[0]) * t + extra) * ca, c[1] + (inner[1] + (outer[1] - inner[1]) * t + extra) * sa)
        y, z = at(1.0, 0.004)
        x = on_skin(tree, side, y, max(z, c[1] + 0.03)) or last
        last = x
        fade = min(1.0, 0.35 + 4 * min(i, n - i) / n)
        ring = []
        for t, out in ((1.0, -0.002), (0.80, 0.45 * proud * fade), (0.45, 0.86 * proud * fade), (0.10, proud * fade), (0.0, 0.94 * proud * fade), (0.02, -0.040), (1.0, -0.040)):
            y, z = at(t)
            ring.append((x + side * out, y, z))
        rings.append(ring)
    return k.loft(node, mat, rings, density=1.0)


def groove(k, body, tree, points, axis, side=1, width=0.006, depth=0.008, step=0.06):
    """A dark line between two panels: `points` in the plane of the view along `axis`, laid on the skin and cut into it."""
    i = 'xyz'.index(axis)
    two = [j for j in range(3) if j != i]
    path, normals = [], []
    for a, b in zip(points, points[1:]):
        a, b = Vector(a), Vector(b)
        m = max(1, round((b - a).length / step))
        for s in range(m + (b == Vector(points[-1]))):
            p = a + (b - a) * s / m
            q, way = [0, 0, 0], [0, 0, 0]
            q[two[0]], q[two[1]], q[i], way[i] = p[0], p[1], 5.0 * side, -side
            hit = tree.ray_cast(Vector(q), Vector(way))
            if hit[0] is not None:
                n = hit[1] if hit[1].dot(Vector(way)) < 0 else -hit[1]
                path.append(hit[0])
                normals.append(n)
    rings = []
    for j, (p, n) in enumerate(zip(path, normals)):
        t = (path[min(j + 1, len(path) - 1)] - path[max(j - 1, 0)]).normalized()
        s = t.cross(n).normalized() * width / 2
        rings.append([p + s + n * 0.01, p - s + n * 0.01, p - s * 0.6 - n * depth, p + s * 0.6 - n * depth])
    k.cut(body, k.loft(None, 'seal', rings))


def jamb(k, tree, side, poly, width=0.032, lift=0.003):
    """A dark strip on the inner side of the gap of a door: no light comes through."""
    pts, rows = [Vector(p) for p in poly], [[], []]
    c = sum(pts, Vector((0, 0))) / len(pts)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        m = max(1, round((b - a).length / 0.2))
        pts2 = [a + (b - a) * i / m for i in range(m)]
        for p in pts2:
            d = (p - c).normalized() * width / 2
            hit = tree.ray_cast(Vector((side * 0.30, *(p - d * 0.3))), Vector((side, 0, 0)))
            x = min(abs(hit[0].x) if hit[0] else 0.70, 0.74) - lift
            rows[0].append((side * x, *(p - d)))
            rows[1].append((side * x, *(p + d)))
    k.loft('body', 'seal', [q + q[:1] for q in rows], caps=False, closed=False)


def lighten(body, angle=1.5):
    """Joins the faces of the cut body that lie in one plane."""
    def run(bm):
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=2e-4)
        bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(angle), use_dissolve_boundaries=False, verts=bm.verts[:], edges=bm.edges[:], delimit={'MATERIAL'})
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4], ngon_method='BEAUTY')
    edit(body, run)


def light_shell(k, solid, most=2900):
    """A light closed copy of the cut body for the bullets. No welding here: close points would pinch the skin."""
    o = link(solid.copy())
    o.data = solid.data.copy()
    o.data.materials.clear()
    edit(o, lambda bm: bmesh.ops.triangulate(bm, faces=bm.faces[:]))
    md = o.modifiers.new('few', 'DECIMATE')
    md.ratio = most * 0.97 / tris(o)
    select_only([o])
    bpy.ops.object.modifier_apply(modifier=md.name)
    k.shells.append(o)


def edit(o, fn):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    fn(bm)
    bm.to_mesh(o.data)
    bm.free()


def steering_wheel(k, hub, axis, r, spokes, pad, thick=0.0125, mat='bakelite', pad_mat='plastic'):
    """The rim, flat spokes at the angles `spokes` (0 = to the right, counted up) and a pad (half width, half height)."""
    M = frame(hub, axis)
    rim = [M @ Vector((r * math.cos(a), r * math.sin(a), 0)) for a in (2 * math.pi * i / 28 for i in range(28))]
    k.pipe('steering', mat, rim, thick, seg=6, bend=1, closed=True, density=1.3)
    for a in spokes:
        d = Vector((math.cos(a), math.sin(a), 0))
        s = Vector((-d.y, d.x, 0))
        rings = []
        for t, w, n in ((0.02, 0.030, -0.020), (r * 0.55, 0.021, -0.014), (r - thick * 0.4, 0.016, -0.002)):
            c = d * t + Vector((0, 0, n))
            rings.append([M @ (c + s * w + Vector((0, 0, 0.004))), M @ (c - s * w + Vector((0, 0, 0.004))), M @ (c - s * w - Vector((0, 0, 0.005))), M @ (c + s * w - Vector((0, 0, 0.005)))])
        k.loft('steering', pad_mat, rings, density=1.3)
    k.box('steering', pad_mat, (-pad[0], -pad[1], -0.030), (pad[0], pad[1], 0.002), 0.012, 2, M=M, density=1.4)
    k.cyl('steering', 'plastic', M @ Vector((0, 0, -0.10)), M @ Vector((0, 0, -0.03)), 0.034, 0.030, seg=12)
    k.origin['steering'], k.axis['steering'] = Vector(hub), Vector(axis)
    # the column and its stalks stay with the body
    k.cyl('body', 'plastic', M @ Vector((0, -0.006, -0.34)), M @ Vector((0, -0.006, -0.105)), 0.048, 0.042, seg=12)
    for s, up in ((-1, 0.02), (1, 0.03), (-1, -0.03)):
        k.cyl('body', 'plastic', M @ Vector((s * 0.035, 0, -0.125)), M @ Vector((s * 0.155, up, -0.095)), 0.0055, 0.0075, seg=6)
    return M


def seat(k, x, y, z, width, mat, side_mat, back=0.62, tilt=0.30, head=True, length=0.50):
    """A front seat: `y`, `z` = the place where one sits (0.10 m before the back rest, on the cushion)."""
    w = width / 2
    low = z - 0.19
    cushion = [(y + length - 0.14, z + 0.015), (y + length - 0.10, z - 0.03), (y + length - 0.12, low + 0.02), (y - 0.16, low), (y - 0.17, z - 0.01), (y + 0.02, z - 0.012)]
    k.prism('body', mat, cushion, 'x', x - w * 0.62, x + w * 0.62)
    for s in (-1, 1):
        k.prism('body', side_mat, [(p[0], p[1] + (0.022 if p[1] > z - 0.05 else 0)) for p in cushion], 'x', x + s * w * 0.60, x + s * w, 0.028, 1)
    lean = lambda t, d: (y - 0.10 - t * math.sin(tilt) - d * math.cos(tilt), z - 0.06 + t * math.cos(tilt) - d * math.sin(tilt))
    rest = [lean(0.0, 0.0), lean(back * 0.45, -0.012), lean(back, 0.02), lean(back + 0.015, 0.05), lean(back, 0.10), lean(0.0, 0.13)]
    k.prism('body', mat, rest, 'x', x - w * 0.60, x + w * 0.60)
    for s in (-1, 1):
        k.prism('body', side_mat, [(p[0] + (0.022 if i < 3 else 0), p[1]) for i, p in enumerate(rest)], 'x', x + s * w * 0.58, x + s * w * 0.97, 0.028, 1)
    if head:
        h = [lean(back + 0.035, 0.015), lean(back + 0.20, 0.03), lean(back + 0.20, 0.09), lean(back + 0.035, 0.10)]
        k.prism('body', side_mat, h, 'x', x - w * 0.52, x + w * 0.52, 0.022, 1)
        for s in (-1, 1):
            a, b = lean(back - 0.02, 0.055), lean(back + 0.06, 0.055)
            k.cyl('body', 'steel', (x + s * 0.06, *a), (x + s * 0.06, *b), 0.006, seg=6)
    for s in (-1, 1):
        k.box('body', 'black', (x + s * w * 0.75 - 0.015, y - 0.16, low - 0.10), (x + s * w * 0.75 + 0.015, y + 0.32, low + 0.01))


def bench(k, y, z, half, mat, side_mat, top, wedge=0.0):
    """The rear seat from side to side."""
    c = [(y + 0.37, z + 0.01), (y + 0.40, z - 0.05), (y + 0.37, z - 0.20), (y - 0.16, z - 0.20), (y - 0.16, z - 0.02)]
    b = [(y - 0.09, z - 0.05), (y - 0.12 - wedge * 0.5, (z + top) / 2), (y - 0.16 - wedge, top), (y - 0.22 - wedge, top + 0.01), (y - 0.30 - wedge, top - 0.02), (y - 0.26, z - 0.08)]
    for a, e, m in ((-half, -half * 0.06, mat), (half * 0.06, half, mat), (-half * 0.065, half * 0.065, side_mat)):
        k.prism('body', m, c, 'x', a, e, 0.026, 1)
        k.prism('body', m, b, 'x', a, e, 0.024, 1)


def tyre(k, c, r, rim_r, width, side, seg=26):
    """A worn winter tyre round the hub `c`; the tread has two grooves and rounded shoulders."""
    w = width / 2
    p = [(rim_r - 0.004, -w * 0.72), ((r + rim_r) / 2, -w), (r - 0.026, -w * 0.97), (r - 0.008, -w * 0.84), (r, -w * 0.66),
         (r, -w * 0.25), (r - 0.008, -w * 0.20), (r - 0.008, w * 0.20), (r, w * 0.25), (r, w * 0.66), (r - 0.008, w * 0.84), (r - 0.026, w * 0.97), ((r + rim_r) / 2, w), (rim_r + 0.014, w * 0.84), (rim_r - 0.004, w * 0.72)]
    o = k.lathe(None, None, p, c, (side, 0, 0), seg, density=0.9)
    o['sharp'] = math.radians(45)
    return o


def empties(k, seats, leans, exits, **more):
    for n, p in enumerate(seats):
        k.empties[f'seat_{n}'] = p
        k.empties[f'eye_{n}'] = (p[0], p[1] - (0.08 if n else 0.0), p[2] + 0.62)
    for n in leans:
        p = seats[n]
        k.empties[f'lean_{n}'] = (math.copysign(0.92, p[0]), p[1] - 0.05, p[2] + 0.70)
    for s, n in ((-1, 'exit_L'), (1, 'exit_R')):
        k.empties[n] = (s * 1.25, exits, 0.05)
    k.empties.update(more)


def door_card(k, node, side, x, y0, y1, z0, z1, arm, crank, mat='vinyl_b'):
    """The inner side of a door: a padded card with a rib, the arm rest, the crank of the window, the opener."""
    a, b = sorted((side * x, side * (x - 0.014)))
    k.box(node, mat, (a, y0, z0), (b, y1, z1))
    for z in (z0 + (z1 - z0) * 0.30, z0 + (z1 - z0) * 0.42):
        k.box(node, 'plastic', (side * (x - 0.012), y0 + 0.03, z - 0.004), (side * (x - 0.020), y1 - 0.03, z + 0.004))
    k.box(node, 'plastic', (side * (x - 0.01), arm[0], arm[2] - 0.03), (side * (x - 0.065), arm[1], arm[2] + 0.015), 0.014, 2)
    c = Vector((side * (x - 0.012), *crank))
    k.cyl(node, 'chrome', c, c + Vector((-side * 0.022, 0, 0)), 0.020, 0.014, seg=10)
    k.box(node, 'chrome', c + Vector((-side * 0.018, 0.0, -0.007)), c + Vector((-side * 0.027, 0.10, 0.007)))
    k.cyl(node, 'plastic', c + Vector((-side * 0.025, 0.09, 0)), c + Vector((-side * 0.055, 0.09, 0)), 0.010, 0.008, seg=8)
    k.box(node, 'chrome', (side * (x - 0.012), crank[0] + 0.17, crank[1] + 0.06), (side * (x - 0.022), crank[0] + 0.25, crank[1] + 0.09))


def wiper(k, tree, base, tip, arm_z=0.02):
    """A wiper at rest: the arm and the blade lie on the glass; `base`, `tip` = (x, z) in the front view."""
    def at(p, lift):
        h = tree.ray_cast(Vector((p[0], 4, p[1])), Vector((0, -1, 0)))
        return h[0] + Vector((0, lift, lift * 0.5))
    a, b = Vector(base), Vector(tip)
    m = a.lerp(b, 0.52)
    k.pipe('body', 'seal', [at(a, 0.010), at(a.lerp(m, 0.5), 0.030), at(m, 0.018)], 0.005, seg=5, bend=1)
    k.cyl('body', 'seal', at(a, -0.01), at(a, 0.022), 0.013, 0.010, seg=8)
    k.pipe('body', 'seal', [at(a.lerp(b, t), 0.010) for t in (0.16, 0.45, 0.72, 1.0)], 0.0045, seg=4, bend=1)


def run(name, build):
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    out = os.environ.get('VEH_OUT') or os.path.join(os.path.dirname(os.path.dirname(HERE)), 'data', 'glb', 'vehicles_work')
    os.makedirs(out, exist_ok=True)
    fleet_kit.TEX = fleet_kit.PREV = fleet_kit.RAW = out
    look = 'look' in args
    k = build(Kit)
    if look:
        for n in ('body', 'door_FL'):
            size = {}
            for o in k.parts[n]:
                m = o.data.materials[0].name
                size[m] = size.get(m, 0) + tris(o)
            print('PARTS', n, sorted(size.items(), key=lambda a: -a[1])[:9], sorted((tris(o) for o in k.parts[n]), reverse=True)[:16])
    k.finish(bake=not look, res=int(os.environ.get('VEH_RES', 1024)))
    k.review([a for a in args if a not in ('look', 'open')] or None, size=(1280, 800) if 'look' in args else (960, 640), samples=24, doors=0.9 if 'open' in args else 0.0)
    if k.fail:
        raise SystemExit('the checks failed: ' + '; '.join(k.fail))


# ----------------------------------------------------------------------------- the 2107

AXLE, R = 1.212, 0.288
TRACK = (0.6825, 0.6605)
SEAT_X = 0.32
WIDE = curve([(-2.26, 0.722), (-1.9, 0.752), (-1.5, 0.778), (-1.0, 0.793), (-0.2, 0.798), (0.7, 0.794), (1.2, 0.783), (1.55, 0.755), (1.80, 0.718)])
TOP = curve([(-2.26, 0.776), (-2.20, 0.806), (-2.08, 0.840), (-1.80, 0.888), (-1.52, 0.915), (-1.30, 0.925), (-0.2, 0.935), (0.60, 0.948), (0.90, 0.960), (1.20, 0.943), (1.48, 0.913), (1.70, 0.866), (1.78, 0.836), (1.80, 0.816)])
NOSE = curve([(0.27, 1.60), (0.34, 1.64), (0.50, 1.70), (0.60, 1.756), (0.79, 1.806), (0.84, 1.795)])
TAIL = curve([(0.27, -2.08), (0.36, -2.15), (0.50, -2.20), (0.72, -2.262), (0.79, -2.255), (0.85, -2.24)])
BULGE = curve([(0.80, 0.0), (1.0, 0.008), (1.70, 0.022), (1.80, 0.020)])


STATIONS = [1.80, 1.775, 1.72, 1.64, 1.55, 1.42, 1.25, 1.05, 0.90, 0.78, 0.60, 0.35, 0.05, -0.25, -0.55, -0.85, -1.10, -1.30, -1.50, -1.68, -1.86, -2.02, -2.13, -2.20, -2.24, -2.26]
# the outline of the lower body: half width, height of the middle line, lean of the end faces, height of the field in the middle of the bonnet
FORM = dict(wide=WIDE, top=TOP, nose=NOSE, tail=TAIL, bulge=BULGE, stations=STATIONS, ends=(1.55, -2.02), bow=0.030)


def section(y, form=FORM):
    w, t = form['wide'](y), form['top'](y)
    b = form['bulge'](y) if y > 0.8 else 0.0
    e = 1.0 - 0.80 * max(0.0, min(1.0, (y - 1.40) / 0.32)) - 0.45 * max(0.0, min(1.0, (-1.85 - y) / 0.30))      # the shoulder is sharper at the ends
    s = t - 0.050 * e
    c = min(0.772, s - 0.02)
    return [(0, 0.27), (w * 0.62, 0.27), (w - 0.060, 0.275), (w - 0.032, 0.300), (w - 0.022, 0.352), (w - 0.014, 0.440), (w - 0.004, 0.452), (w, 0.60), (w - 0.003, c - 0.008), (w - 0.013, c + 0.002),
            (w - 0.024, (c + s) / 2 + 0.002), (w - 0.040 * e, s), (w - 0.058 * e, t - 0.028 * e), (w - 0.10 * e, t - 0.016 * e), (0.352, t - 0.006 * e), (0.340, t - 0.004 * e + b), (0.17, t + b), (0, t + b + 0.002)]


def crown(y):
    return -0.030 * max(0.0, (y - 0.0) / 0.40) ** 2 - 0.030 * max(0.0, (-y - 0.60) / 0.60) ** 2


def levels(inset=0.0):
    i = inset
    lv = lambda z, f, r, wf, wm, wr, bf, br, c=None, rc=0.06: plan(z, f - i, r + i, wf - i, wm - i, wr - i, bf, br, c, rc)
    return [lv(0.86, 0.865, -1.595, 0.722, 0.752, 0.716, 0.085, 0.120), lv(0.945, 0.795, -1.525, 0.705, 0.737, 0.700, 0.083, 0.115), lv(1.10, 0.657, -1.408, 0.677, 0.708, 0.673, 0.080, 0.097), lv(1.25, 0.525, -1.294, 0.648, 0.677, 0.645, 0.075, 0.078),
            lv(1.362, 0.425, -1.208, 0.622, 0.650, 0.622, 0.070, 0.062), lv(1.392 - i * 0.4, 0.392, -1.180, 0.598, 0.626, 0.598, 0.068, 0.058), lv(1.418 - i, 0.345, -1.135, 0.545, 0.570, 0.545, 0.064, 0.050, crown),
            lv(1.434 - i, 0.262, -1.060, 0.430, 0.450, 0.430, 0.060, 0.045, crown, 0.10), lv(1.442 - i, 0.150, -0.960, 0.24, 0.25, 0.24, 0.05, 0.04, crown, 0.10)]


GLASS_F = round_poly([(0.505, 0.962), (-0.222, 0.958), (-0.222, 1.330), (0.335, 1.330), (0.352, 1.300)], [0.012, 0.012, 0.02, 0.03, 0.03], 3)
GLASS_R = round_poly([(-0.290, 0.957), (-1.085, 0.950), (-0.962, 1.225), (-0.870, 1.322), (-0.290, 1.330)], [0.012, 0.012, 0.06, 0.06, 0.02], 4)
DOOR_F = round_poly([(0.676, 0.362), (-0.252, 0.362), (-0.252, 1.352), (0.330, 1.352), (0.640, 0.955), (0.676, 0.935)], [0.03, 0, 0, 0.04, 0.03, 0.03], 3)
DOOR_R = [(-0.256, 1.352), (-0.256, 0.362), (-0.800, 0.362), (-0.832, 0.400), *arch_shape((-AXLE, 0.302), 0.400, 0.390, math.radians(18), math.radians(74), 6),
          (-1.126, 0.700), (-1.137, 0.730), (-1.137, 0.935), (-1.030, 1.205), (-0.985, 1.285), (-0.910, 1.345), (-0.880, 1.352)]
SCREEN = round_poly([(-0.655, 0.985), (0.655, 0.985), (0.585, 1.352), (-0.585, 1.352)], 0.05, 4)
BACK = round_poly([(-0.648, 0.965), (0.648, 0.965), (0.580, 1.342), (-0.580, 1.342)], 0.06, 4)


def build(kit):
    k = kit('vaz2107', coat='7c8f86', mud=0.42, seed=7)
    saloon(k, FORM, front, rear, dash)
    return k


def saloon(k, form, front, rear, dash):
    """The whole car. The VAZ-2106 has the same cabin: it gives its own outline, nose, tail and dash."""
    body = hull(k, 'paint', form['stations'], lambda y: section(y, form), form['nose'], form['tail'], form['bow'], form['ends'])
    k.cut(body, upper(k, 'paint', levels()), 'UNION')
    skin = k.skin = k.tree(body)
    # the cabin; the engine bay and the boot stay solid
    well = k.prism(None, 'vinyl_b', [(0.72, 0.305), (0.72, 0.905), (-1.36, 0.905), (-1.36, 0.64), (-0.845, 0.64), (-0.845, 0.305)], 'x', -0.722, 0.722)
    k.cut(body, well)
    k.cut(body, k.box(None, 'vinyl_b', (-0.445, -1.24, 0.305), (0.445, -0.80, 0.70)))
    inner = levels(0.036)
    inner[0] = [(x, y, 0.895) for x, y, z in inner[1]]
    k.cut(body, upper(k, 'lining', inner))
    for s in (-1, 1):
        for c, rx, rz in ((AXLE, 0.352, 0.345), (-AXLE, 0.338, 0.318)):
            k.cut(body, k.prism(None, 'rubber', [(c + rx, 0.1), *arch_shape((c, 0.302), rx, rz, 0, math.pi, 18), (c - rx, 0.1)], 'x', s * 0.475, s * 1.0))
    for s in (-1, 1):
        for g in (GLASS_F, GLASS_R):
            k.cut(body, k.prism(None, 'paint_in', g, 'x', s * 0.50, s * 1.0))
    k.cut(body, k.prism(None, 'paint_in', SCREEN, 'y', 0.20, 1.2))
    k.cut(body, k.prism(None, 'paint_in', BACK, 'y', -1.02, -1.9))
    light_shell(k, body)

    front(k, body)
    rear(k, body)
    groove(k, body, skin, [(-0.655, 1.79), (-0.672, 1.50), (-0.690, 0.905), (0.690, 0.905), (0.672, 1.50), (0.655, 1.79)], 'z')
    groove(k, body, skin, [(-0.640, -2.235), (-0.668, -1.585), (0.668, -1.585), (0.640, -2.235)], 'z')
    inside = k.tree(body)
    for s, side in ((-1, 'L'), (1, 'R')):
        groove(k, body, skin, [(-1.66, 0.70), (-1.66, 0.82), (-1.80, 0.82), (-1.80, 0.70), (-1.66, 0.70)] if s > 0 else [(1.70, 0.540), (1.50, 0.532)], 'x', s, 0.004, 0.005)
        for poly, pos in ((DOOR_F, 'F'), (DOOR_R, 'R')):
            jamb(k, inside, s, poly, lift=0.003 if pos == 'F' else 0.005)
            k.split_door(body, k.prism(None, None, poly, 'x', s * 0.60, s * 1.0), f'door_{pos}{side}', 0.0035)
    lighten(body)
    k.give(body, 'body')

    k.pane(0, SCREEN, 'y', 1, skin, 0.010, seal=0.030, bar=0.006, step=0.24)
    k.pane(1, BACK, 'y', -1, skin, 0.010, seal=0.030, bar=0.006, step=0.24)
    sides(k, skin)
    wheels(k)
    under(k)
    cabin(k)
    dash(k)
    wiper(k, skin, (0.13, 0.985), (-0.30, 1.005))
    wiper(k, skin, (-0.33, 0.985), (-0.60, 1.030))
    for x in (-0.20, 0.20):                     # the louvres of the heater before the screen
        for i in range(9):
            a = x + (i - 4) * 0.026
            z = form['top'](0.985) + form['bulge'](0.985)
            k.box('body', 'seal', (a - 0.007, 0.955, z - 0.014), (a + 0.007, 1.025, z + 0.0035))
    front_seat, back_seat = (-0.09, 0.525), (-0.93, 0.555)
    empties(k, [(-SEAT_X, *front_seat), (SEAT_X, *front_seat), (-0.36, *back_seat), (0.0, *back_seat), (0.36, *back_seat)], (1, 2, 4), -0.28,
            light_front=(0, 8.9, 1.0), engine=(0, 1.28, 0.78), fuel=(0.45, -1.72, 0.52), exhaust=(0.28, -2.20, 0.245))


def front(k, body):
    at = lambda z: NOSE(z)
    k.cut(body, k.box(None, 'seal', (-0.345, 1.70, 0.592), (0.345, 1.95, 0.818)))
    for s in (-1, 1):
        k.cut(body, k.box(None, 'seal', (s * 0.352, 1.685, 0.604), (s * 0.700, 1.95, 0.786)))
    # the grille: a broad chrome frame, a black core, the bars
    f = lambda d, z: at(z) + d
    zs = (0.584, 0.832)
    lean = (at(zs[1]) - at(zs[0]))
    M = frame((0, at(zs[0]) + 0.006, zs[0]), (0, zs[1] - zs[0], -lean), (1, 0, 0))      # v is down: n forward
    h = math.hypot(zs[1] - zs[0], lean)
    k.box('body', 'seal', (-0.335, -h + 0.01, -0.06), (0.335, -0.01, -0.035), M=M)
    for x0, x1, v0, v1 in ((-0.350, 0.350, 0.0, 0.020), (-0.350, 0.350, h - 0.026, h), (-0.350, -0.330, 0.018, h - 0.024), (0.330, 0.350, 0.018, h - 0.024)):
        k.box('body', 'chrome', (x0, -v1, -0.050), (x1, -v0, 0.014), M=M, density=1.5)
    for i in range(6):
        v = 0.040 + i * (h - 0.084) / 5
        k.box('body', 'chrome', (-0.331, -v - 0.0055, -0.040), (0.331, -v + 0.0055, -0.002), M=M, density=1.5)
    for x in (-0.11, 0.11):
        k.box('body', 'seal', (x - 0.003, -h + 0.024, -0.036), (x + 0.003, -0.02, -0.008), M=M)
    # the lamps: a fluted glass, the indicator outside it, a thin chrome edge
    for s in (-1, 1):
        y = lambda x, z: at(z) - 0.030 * (abs(x) / 0.72) ** 2
        rings = []
        for i in range(13):
            x = 0.366 + 0.222 * i / 12
            out = 0.004 if i % 2 else -0.002
            if i in (0, 12):
                out = -0.012
            rings.append([(s * x, y(x, z) + out + d, z) for z, d in ((0.618, -0.045), (0.618, -0.010), (0.632, 0.0), (0.764, 0.0), (0.778, -0.010), (0.778, -0.045))])
        k.loft('lamp_front', 'lamp_front', rings)
        rings = [[(s * x, y(x, z) - 0.004 + d, z) for z, d in ((0.618, -0.045), (0.618, -0.006), (0.778, -0.006), (0.778, -0.045))] for x in (0.594, 0.650, 0.694)]
        k.loft('lamp_front', 'amber', rings)
        loop = [(0.358, 0.610), (0.699, 0.610), (0.699, 0.785), (0.358, 0.785)]
        k.pipe('body', 'chrome', [(s * x, y(x, z) + 0.001, z) for x, z in loop], 0.006, seg=4, bend=1, closed=True, flat=(0.007, 0.010), density=1.5)
        k.box('lamp_front', 'amber', (s * 0.730, 1.575, 0.690), (s * (WIDE(1.60) + 0.008), 1.640, 0.722))
    bumper(k, [(-0.742, 1.595), (-0.745, 1.795), (-0.715, 1.828), (-0.40, 1.853), (0.0, 1.860), (0.40, 1.853), (0.715, 1.828), (0.745, 1.795), (0.742, 1.595)], 0.379, -1)
    k.box('body', 'plate', (-0.262, 1.866, 0.388), (0.262, 1.872, 0.500))
    k.box('body', 'plastic', (-0.275, 1.840, 0.380), (0.275, 1.8665, 0.508))
    k.prism('body', 'grey', [(1.50, 0.30), (1.66, 0.33), (1.67, 0.40), (1.50, 0.40)], 'x', -0.66, 0.66, 0.01, 1)


def bumper(k, path, z, way):
    """The bumper: a bright face above, black rubber below and at the corners. `way` = the side of the path that is outside."""
    n = len(path)
    sec = lambda pts: [(way * a, z + b) for a, b in pts]
    sweep(k, 'body', 'plastic', path, sec([(-0.055, 0.0), (-0.004, 0.0), (0.006, 0.010), (0.006, 0.066), (0.000, 0.074), (-0.055, 0.074)]), density=1.0)
    sweep(k, 'body', 'chrome', path[2:n - 2], sec([(-0.045, 0.072), (0.001, 0.072), (0.001, 0.118), (-0.010, 0.131), (-0.045, 0.131)]), density=1.4)
    for p in (path[:3], path[n - 3:]):
        sweep(k, 'body', 'plastic', p, sec([(-0.050, 0.070), (0.004, 0.070), (0.004, 0.122), (-0.008, 0.136), (-0.050, 0.136)]))


def rear(k, body):
    for s in (-1, 1):
        k.cut(body, k.box(None, 'seal', (s * 0.316, -2.215, 0.556), (s * 0.682, -2.45, 0.716)))
    k.cut(body, k.box(None, 'paint', (-0.304, -2.238, 0.540), (0.304, -2.45, 0.722)))
    y = lambda x, z: TAIL(z) + 0.030 * (abs(x) / 0.72) ** 2

    def lens(lens_of, s, x0, x1, z0, z1, out=0.010):
        rings = [[(s * x, y(x, z) - (out if inner else -0.02), z) for z, inner in ((z0, 0), (z0, 1), (z1, 1), (z1, 0))] for x in (x0, (x0 + x1) / 2, x1)]
        k.loft('lamp_rear', lens_of, rings)
    for s in (-1, 1):
        lens('lamp_rear', s, 0.330, 0.668, 0.643, 0.700)
        lens('amber', s, 0.502, 0.668, 0.572, 0.639)
        lens('lamp_white', s, 0.330, 0.498, 0.572, 0.639)
        loop = [(0.322, 0.563), (0.676, 0.563), (0.676, 0.709), (0.322, 0.709)]
        k.pipe('body', 'seal', [(s * a, y(a, b) - 0.006, b) for a, b in loop], 0.008, seg=4, bend=1, closed=True, flat=(0.010, 0.014))
    k.box('body', 'plate', (-0.262, TAIL(0.63) - 0.004, 0.574), (0.262, TAIL(0.63) + 0.020, 0.686))
    k.cyl('body', 'chrome', (0, -2.235, 0.752), (0, -2.268, 0.752), 0.014, 0.012, seg=10)
    k.box('body', 'chrome', (0.36, -2.243, 0.752), (0.58, -2.259, 0.764))
    bumper(k, [(-0.730, -1.990), (-0.735, -2.205), (-0.705, -2.238), (-0.40, -2.264), (0.0, -2.271), (0.40, -2.264), (0.705, -2.238), (0.735, -2.205), (0.730, -1.990)], 0.345, 1)
    # the pipe of the exhaust
    k.pipe('body', 'rusty', [(0.28, -2.215, 0.243), (0.28, -2.0, 0.250), (0.27, -1.75, 0.235)], 0.021, seg=8, bend=2)
    k.cyl('body', 'rusty', (0.27, -1.80, 0.232), (0.27, -1.55, 0.232), 0.055, seg=10)


def sides(k, skin):
    for s, c in ((-1, 'L'), (1, 'R')):
        arch_lip(k, 'paint', skin, s, (AXLE, 0.302), (0.345, 0.338), (0.405, 0.400), math.radians(-6), math.radians(186), 0.016)
        arch_lip(k, 'paint', skin, s, (-AXLE, 0.302), (0.330, 0.310), (0.388, 0.372), math.radians(-2), math.radians(186), 0.015)
        for n, door, g in ((2 if s < 0 else 3, f'door_F{c}', GLASS_F), (4 if s < 0 else 5, f'door_R{c}', GLASS_R)):
            k.pane(n, g, 'x', s, skin, 0.010, seal=0.022, seal_node=door, bar=0.006, step=0.24)
        x = on_skin(skin, s, -0.856, 1.14)
        k.pipe(f'door_R{c}', 'seal', [(on_skin(skin, s, -0.856, z), -0.856, z) for z in (0.955, 1.14, 1.322)], 0.01, seg=4, bend=1, flat=(0.010, 0.012))
        for door, a, b, hy, arm, crank in ((f'door_F{c}', 0.640, -0.236, -0.128, (0.06, -0.20, 0.66), (0.26, 0.60)), (f'door_R{c}', -0.272, -1.120, -0.995, (-0.45, -0.72, 0.68), (-0.52, 0.60))):
            strip = [(on_skin(skin, s, a + (b - a) * i / 6, 0.941) + s * 0.001, a + (b - a) * i / 6, 0.941) for i in range(7)]
            k.pipe(door, 'chrome', strip, 0.01, seg=4, bend=1, flat=(0.010, 0.006), density=1.4)
            x = on_skin(skin, s, hy, 0.830)
            k.box(door, 'plastic', (x - s * 0.012, hy - 0.084, 0.803), (x + s * 0.010, hy + 0.084, 0.857), density=1.4)
            k.box(door, 'chrome', (x + s * 0.008, hy - 0.068, 0.826), (x + s * 0.015, hy + 0.068, 0.848), density=1.4)
            y0, y1 = (-0.225, 0.650) if 'F' in door else (-0.800, -0.285)
            door_card(k, door, s, 0.724, y0, y1, 0.40, 0.900, arm, crank)
        # the black louvre behind the rear door
        quad = [(-1.120, 1.045), (-1.290, 1.045), (-1.345, 0.965), (-1.150, 0.965)]
        for j in range(5):
            t = (j + 0.5) / 5
            a, b = Vector(quad[0]).lerp(Vector(quad[3]), t), Vector(quad[1]).lerp(Vector(quad[2]), t)
            pts = [(on_skin(skin, s, *a.lerp(b, u)) + s * 0.003, *a.lerp(b, u)) for u in (0, 0.5, 1)]
            k.pipe('body', 'plastic', pts, 0.01, seg=4, bend=1, flat=(0.0095, 0.009))
        # the rain gutter and the strips of the sill
        gut = [(s * 0.655, 0.34, 1.366), (s * 0.657, 0.10, 1.370), (s * 0.658, -0.4, 1.371), (s * 0.652, -0.85, 1.368), (s * 0.643, -1.10, 1.350)]
        gut = [((on_skin(skin, s, y, z) or x) + s * 0.004, y, z) for x, y, z in gut]
        k.pipe('body', 'paint', gut, 0.008, seg=4, bend=2, flat=(0.008, 0.012), density=1.3)
        k.box('body', 'plastic', (s * 0.755, -0.80, 0.305), (s * 0.786, 0.79, 0.347))
        for z in (0.318, 0.334):
            k.box('body', 'seal', (s * 0.78, -0.78, z - 0.003), (s * 0.790, 0.77, z + 0.003))
        k.pipe('body', 'seal', [(s * 0.66, AXLE - 0.37, 0.36), (s * 0.66, AXLE - 0.39, 0.21)], 0.01, seg=4, bend=1, flat=(0.10, 0.006))
        k.box('body', 'rubber', (s * 0.59, -1.575, 0.18), (s * 0.76, -1.563, 0.36))
    mirror(k, -1, 'door_FL', (0.515, 0.985), 0.716)
    for s, c in ((-1, 'L'), (1, 'R')):
        k.hinges[f'door_F{c}'] = (s * 0.765, 0.676, 0.362)
        k.hinges[f'door_R{c}'] = (s * 0.765, -0.256, 0.362)


def mirror(k, s, node, at, x):
    y, z = at
    k.box(node, 'plastic', (s * (x - 0.02), y - 0.035, z - 0.008), (s * (x + 0.045), y + 0.035, z + 0.045), 0.010, 1)
    k.box(node, 'plastic', (s * (x + 0.040), y - 0.030, z - 0.008), (s * (x + 0.185), y + 0.045, z + 0.092), 0.014, 2)
    k.box(node, 'mirror', (s * (x + 0.050), y - 0.033, z + 0.003), (s * (x + 0.175), y - 0.029, z + 0.081), density=1.5)


def wheels(k):
    c = Vector((-TRACK[0], AXLE, R))
    t = tyre(k, c, R, 0.170, 0.172, -1)
    k.give(t, 'tyre_FL', 'rubber')
    k.parts['tyre_FL'].remove(t)
    # the pressed steel disc with its 8 slots
    p = [(0.0, 0.020), (0.064, 0.020), (0.074, 0.029), (0.100, 0.029), (0.112, 0.020), (0.140, 0.014), (0.146, 0.030), (0.160, 0.052), (0.176, 0.066), (0.165, 0.046), (0.162, -0.066), (0.0, -0.040)]
    rim = k.lathe(None, 'steel', p, c, (-1, 0, 0), 24, density=1.2)
    M = frame(c, (-1, 0, 0), (0, 1, 0))
    for i in range(8):
        a = math.pi * (i + 0.5) / 4
        d = 0.27 if i % 2 else 0.27
        arc = [(r * math.cos(a + t), r * math.sin(a + t)) for r, t in ((0.137, -d), (0.137, d), (0.118, d), (0.118, -d))]
        k.cut(rim, k.prism(None, 'seal', arc, 'z', -0.012, 0.08, M=M))
    cap = [k.lathe(None, 'plastic', [(0.0, 0.050), (0.020, 0.050), (0.030, 0.044), (0.034, 0.020)], c, (-1, 0, 0), 14, density=1.5)]
    for i in range(4):
        a = math.pi / 4 + i * math.pi / 2
        q = M @ Vector((0.049 * math.cos(a), 0.049 * math.sin(a), 0.020))
        cap.append(k.cyl(None, 'steel', q, q + Vector((-0.014, 0, 0)), 0.010, 0.008, seg=6))
    k.wheel([('FL', c), ('FR', (TRACK[0], AXLE, R)), ('RL', (-TRACK[1], -AXLE, R)), ('RR', (TRACK[1], -AXLE, R))], c, {'tyre': [t], 'rim': [rim, *cap]})


def under(k):
    """What one sees below: the beam of the rear axle, the sump, the cross member, the gearbox, the shaft."""
    k.cyl('body', 'iron', (-0.60, -AXLE, R), (0.60, -AXLE, R), 0.036, seg=8)
    k.lathe('body', 'iron', [(0.0, -0.14), (0.05, -0.13), (0.10, -0.05), (0.11, 0.0), (0.10, 0.05), (0.06, 0.11), (0.0, 0.12)], (0, -AXLE, R), (0, 1, 0), 12)
    k.box('body', 'iron', (-0.56, AXLE - 0.06, 0.215), (0.56, AXLE + 0.06, 0.30), 0.02, 1)
    for s in (-1, 1):
        k.cyl('body', 'iron', (s * 0.42, AXLE, 0.27), (s * 0.62, AXLE, R), 0.030, seg=6)
    k.box('body', 'iron', (-0.13, 0.86, 0.185), (0.13, 1.14, 0.30), 0.03, 1)
    k.box('body', 'iron', (-0.11, 0.35, 0.215), (0.11, 0.82, 0.30), 0.04, 1)
    k.cyl('body', 'iron', (0, 0.36, 0.262), (0, -1.08, 0.285), 0.030, seg=8)


def cabin(k):
    k.box('body', 'mat', (-0.718, -0.842, 0.300), (0.718, 0.718, 0.318))
    k.prism('body', 'mat', [(0.05, 0.31), (0.716, 0.31), (0.716, 0.50), (0.45, 0.43), (0.05, 0.40)], 'x', -0.145, 0.145, 0.03, 2)
    k.prism('body', 'mat', [(-0.86, 0.31), (0.06, 0.31), (0.06, 0.40), (-0.86, 0.385)], 'x', -0.11, 0.11, 0.03, 2)
    k.prism('body', 'mat', [(0.50, 0.312), (0.717, 0.312), (0.717, 0.56)], 'x', -0.716, 0.716)
    seat(k, -SEAT_X, -0.09, 0.525, 0.50, 'cloth', 'vinyl_b', 0.56, 0.32)
    seat(k, SEAT_X, -0.09, 0.525, 0.50, 'cloth', 'vinyl_b', 0.56, 0.32)
    bench(k, -0.93, 0.555, 0.655, 'cloth', 'vinyl_b', 0.965, 0.02)
    k.box('body', 'vinyl_b', (-0.66, -1.50, 0.895), (0.66, -1.20, 0.908))
    k.lathe('body', 'rubber', [(0.055, 0.0), (0.048, 0.02), (0.036, 0.03), (0.030, 0.055), (0.014, 0.075), (0.0, 0.078)], (0.0, 0.175, 0.405), (0, -0.15, 1), 12)
    k.cyl('body', 'steel', (0.0, 0.165, 0.46), (0.0, 0.130, 0.640), 0.007, 0.006, seg=6)
    k.lathe('body', 'bakelite', [(0.0, -0.030), (0.014, -0.028), (0.023, -0.005), (0.022, 0.012), (0.010, 0.022), (0.0, 0.023)], (0.0, 0.127, 0.655), (0, -0.15, 1), 12)
    k.pipe('body', 'plastic', [(0.02, -0.25, 0.41), (0.02, -0.12, 0.46), (0.02, -0.02, 0.485)], 0.012, seg=6, bend=2)
    pedals(k, -SEAT_X, 0.60, 0.44)
    overhead(k, 0.36, 1.345, 0.58)


def dash(k):
    # a long black body, the square hood over the instruments, the middle with the vents, the lid of the glove box
    for x0, x1 in ((-0.700, -0.511), (-0.044, 0.700)):
        k.prism('body', 'plastic', [(0.74, 0.895), (0.64, 0.925), (0.55, 0.949), (0.475, 0.945), (0.458, 0.925), (0.470, 0.770), (0.530, 0.735), (0.74, 0.735)], 'x', x0, x1, 0.010, 1, density=1.2)
    k.prism('body', 'plastic', [(0.74, 0.895), (0.64, 0.925), (0.552, 0.949), (0.552, 0.806), (0.466, 0.806), (0.470, 0.770), (0.530, 0.735), (0.74, 0.735)], 'x', -0.520, -0.035, density=1.2)
    hood(k, -0.50, -0.055, 0.815, 1.000, 0.452, 0.56)
    face = Vector((0, 0.487, 0.0))
    n = (0, -1, 0.14)
    D = lambda x, z: frame((x, 0.485 + (z - 0.915) * 0.14, z), n)
    k.box('body', 'plastic', (-0.492, 0.498, 0.818), (-0.063, 0.55, 0.992), density=1.2)
    dial(k, D(-0.366, 0.918), 0.056, 0, 'x1000', 0, 8000, 1000, 2, (-2.2, 2.0), (6000, 8000), 'r/min', 'needle_tach', divide=1000)
    dial(k, D(-0.212, 0.918), 0.056, 1, 'km/h', 0, 180, 20, 2, (-2.2, 2.2), None, '', 'needle_speed')
    for i, (x, z, title, lo, hi, st, still) in enumerate(((-0.462, 0.953, 'bar', 0, 8, 4, 0.45), (-0.462, 0.883, 'V', 8, 16, 4, 0.6), (-0.108, 0.953, 'C', 50, 130, 40, 0.4), (-0.108, 0.883, 'L', 0, 40, 20, 0.3))):
        dial(k, D(x, z), 0.027, 2 + i, title, lo, hi, st, 2, (-1.2, 1.2), None, '', None, still)
    for j in range(6):
        z = 0.862 + j * 0.019
        k.box('body', 'red' if j % 2 else 'seal', (-0.301, 0.490, z), (-0.283, 0.500, z + 0.010))
    for x0, x1 in ((-0.030, 0.095), (0.108, 0.233)):        # the two vents in the middle
        vent(k, x0, x1, 0.868, 0.932, 0.452)
    for x0, x1 in ((-0.672, -0.545), (0.575, 0.672)):
        vent(k, x0, x1, 0.868, 0.926, 0.452)
    k.box('body', 'seal', (-0.03, 0.455, 0.800), (0.233, 0.463, 0.855))
    for z in (0.813, 0.828, 0.843):
        k.box('body', 'plastic', (0.03, 0.449, z - 0.003), (0.20, 0.457, z + 0.003))
    for x in (0.06, 0.12, 0.17):
        k.box('body', 'bulb', (x - 0.006, 0.445, 0.822), (x + 0.006, 0.452, 0.834))
    k.box('body', 'plastic', (0.262, 0.448, 0.778), (0.560, 0.470, 0.932), 0.008, 2)
    k.cyl('body', 'chrome', (0.41, 0.452, 0.905), (0.41, 0.440, 0.905), 0.012, seg=10)
    k.box('body', 'plastic', (0.19, 0.42, 0.640), (0.690, 0.66, 0.655))
    # the console with the clock, the lever, the hand brake
    k.prism('body', 'plastic', [(0.56, 0.75), (0.47, 0.745), (0.420, 0.60), (0.290, 0.435), (0.290, 0.38), (0.60, 0.38)], 'x', -0.125, 0.155, 0.010, 2)
    q = Vector((0.015, 0.441, 0.680))
    dial(k, frame(q, (0, -0.95, 0.33)), 0.032, 6, '', 0, 12, 3, 3, (-math.pi, math.pi), None, '', None, 0.84)
    for x in (-0.07, 0.10):
        k.cyl('body', 'bakelite', (x, 0.452, 0.680), (x, 0.430, 0.688), 0.014, 0.012, seg=10)
    k.box('body', 'seal', (-0.085, 0.395, 0.590), (0.115, 0.440, 0.632))
    steering_wheel(k, (-SEAT_X, 0.345, 0.898), (0, -0.884, 0.468), 0.200, [math.radians(a) for a in (2, 178, 226, 314)], (0.070, 0.036))


def hood(k, x0, x1, z0, z1, y0, y1):
    """The frame round the instruments: open to the driver, deep to the dash."""
    loop = lambda d: [(x0 - d, z0 - d), (x1 + d, z0 - d), (x1 + d, z1 + d), (x0 - d, z1 + d)]
    ring = lambda d, y, r: [(x, y + (0.02 if z < (z0 + z1) / 2 else 0.0), z) for x, z in round_poly(loop(d), r, 3)]
    k.loft('body', 'plastic', [ring(0.0, y1, 0.018), ring(0.0, y0 + 0.004, 0.018), ring(0.004, y0, 0.022), ring(0.012, y0 + 0.003, 0.026), ring(0.016, y1, 0.030), ring(0.0, y1, 0.018)], caps=False, density=1.2)


def dial(k, M, r, *args, **kw):
    """An instrument of the kit with a light ring."""
    k.dial(M, r, *args, bezel=None, **kw)
    k.lathe('body', 'chrome', [(r * 0.99, 0.001), (r * 1.03, 0.007), (r * 1.12, -0.002)], M.translation, M.to_3x3() @ Vector((0, 0, 1)), 24 if r > 0.04 else 14, density=2.0)


def vent(k, x0, x1, z0, z1, y):
    k.box('body', 'seal', (x0, y - 0.006, z0), (x1, y + 0.012, z1))
    for i in range(4):
        z = z0 + 0.010 + (z1 - z0 - 0.020) * i / 3
        k.box('body', 'plastic', (x0 + 0.005, y - 0.011, z - 0.003), (x1 - 0.005, y - 0.003, z + 0.004))


def pedals(k, x, y, z):
    for dx, w in ((-0.10, 0.030), (0.02, 0.030), (0.14, 0.022)):
        k.box('body', 'rubber', (x + dx - w, y - 0.016, z - 0.030), (x + dx + w, y, z + 0.034))
        k.pipe('body', 'black', [(x + dx, y - 0.002, z + 0.02), (x + dx, y + 0.07, z + 0.22)], 0.007, seg=5, bend=1)


def overhead(k, y, z, half):
    """The inner mirror and the two sun visors."""
    k.box('body', 'plastic', (-0.11, y - 0.085, z - 0.085), (0.11, y - 0.060, z - 0.030), 0.008, 1)
    k.box('body', 'mirror', (-0.102, y - 0.088, z - 0.079), (0.102, y - 0.0845, z - 0.036), density=1.3)
    k.cyl('body', 'plastic', (0, y - 0.065, z - 0.055), (0, y - 0.035, z + 0.02), 0.007, seg=6)
    for s in (-1, 1):
        k.prism('body', 'lining', [(y - 0.035, z + 0.004), (y - 0.19, z + 0.036), (y - 0.19, z + 0.022), (y - 0.035, z - 0.012)], 'x', s * 0.13, s * (half - 0.06), 0.005, 1)


if __name__ == '__main__':
    run('vaz2107', build)
