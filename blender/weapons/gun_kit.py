"""The tools of the guns that are modelled by us (w_akm, w_sks, w_mosin, w_toz34, w_saiga12, w_ppsh, w_dp27, w_gl6):
`from gun_kit import *`. It has all modelling tools of blender/build_attachments.py (solid, ext, box, cbox, cext, lathe, cyl, ccyl,
screw, coin, gear, loft, rrect, turn, ticks) and the ones below. blender/build_guns.py builds, bakes and exports the guns.

Everything is in millimetres in the weapon frame: +Y forward along the bore, +Z up, +X to the right of the shooter; the
origin is on the bore axis vertically above the trigger. Each call that makes a solid adds it to the part under construction;
`take(role)` ends the part. The solids of a part may go into each other: the build deletes the faces that nobody sees.
"""
import bpy, bmesh, math, os
import numpy as np
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_A = os.path.join(ROOT, 'blender', 'build_attachments.py')
A = {'__file__': _A, '__name__': 'k16attach'}
exec(compile(open(_A).read(), _A, 'exec'), A)          # helpers only
P, OUT = A['P'], A['OUT']
for _n in ('link', 'solid', 'ext_bm', 'ext', 'box', 'cbox', 'cext', 'lathe', 'lathe_bm', 'ccyl', 'cyl', 'screw', 'coin', 'gear', 'loft', 'rrect',
           'turn', 'ticks'):
    globals()[_n] = A[_n]

# ----------------------------------------------------------------------------- materials
# name: colour (linear), roughness, metallic, wear (0..1), colour of the worn edges, metallic of them, grain (bump, mm)
STEEL = A['STEEL']
A['MATS'].update({
    'blued': ((0.020, 0.022, 0.027), 0.34, 0.92, 0.85, STEEL, 1.0, 0.006),        # polished and blued: barrels, receivers
    'blued_matt': ((0.030, 0.031, 0.034), 0.50, 0.85, 0.80, STEEL, 1.0, 0.010),   # stamped and blued: covers, magazines
    'phosphate': ((0.040, 0.041, 0.040), 0.62, 0.70, 0.70, STEEL, 1.0, 0.014),    # bolts, small parts
    'enamel_black': ((0.016, 0.016, 0.017), 0.42, 0.25, 0.90, STEEL, 1.0, 0.012), # baked enamel on phosphate (AKM receiver)
    'white_steel': ((0.36, 0.35, 0.34), 0.30, 1.00, 0.30, STEEL, 1.0, 0.006),     # a bolt in the white
    'nickel': ((0.17, 0.165, 0.155), 0.36, 0.95, 0.60, STEEL, 1.0, 0.008),          # an old coin-finish receiver (TOZ-34)
    'copper': ((0.42, 0.16, 0.08), 0.36, 1.00, 0.20, STEEL, 1.0, 0.0),
    'lacquer': ((0.055, 0.060, 0.035), 0.40, 0.55, 0.30, STEEL, 1.0, 0.0),        # green lacquered steel cases
    'shell_red': ((0.30, 0.018, 0.012), 0.46, 0.00, 0.20, (0.4, 0.1, 0.08), 0.0, 0.020),
    'paint_white': ((0.50, 0.50, 0.46), 0.60, 0.00, 0.30, STEEL, 0.2, 0.0),       # the filling of engraved numbers
})
# the woods and the resin: light colour, dark colour, roughness, size of the figure, layers (plywood), lacquer worn to
WOODS = {
    'laminate': ((0.215, 0.066, 0.016), (0.095, 0.026, 0.008), 0.34, 1.0, 1.0),   # AKM: shellac on birch plywood
    'birch': ((0.200, 0.068, 0.018), (0.070, 0.021, 0.007), 0.36, 1.0, 0.0),      # SKS, Mosin, PPSh, DP: shellac on birch
    'walnut': ((0.120, 0.046, 0.018), (0.040, 0.014, 0.006), 0.36, 1.3, 0.0),     # TOZ-34, Saiga
    'bakelite': ((0.165, 0.032, 0.009), (0.080, 0.014, 0.005), 0.30, 0.5, 0.0),   # AG-4: orange-brown resin with fibres
}
WOODS['walnut_cut'] = ((0.085, 0.032, 0.013), (0.036, 0.013, 0.006), 0.50, 1.3, 0.0)        # cut checkering: no film, no pale edges
_metal = A['make_material']


def _wood(name, edge):
    """Shellac on wood: the grain goes along Y, dark pores, a darker film where hands hold it, pale wood at worn edges, dents."""
    light, dark, rough, size, plies = WOODS[name]
    m = bpy.data.materials.new(name + ('_edge' if edge else ''))
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    bsdf = next(n for n in N if n.type == 'BSDF_PRINCIPLED')

    def sock(n, i, v):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        elif isinstance(v, tuple):
            n.inputs[i].default_value = (*v, 1)
        elif v is not None:
            L.new(v, n.inputs[i])

    def mt(op, a, b=None):
        n = N.new('ShaderNodeMath')
        n.operation = op
        sock(n, 0, a)
        sock(n, 1, b)
        return n.outputs[0]

    def ramp(v, a, b):
        n = N.new('ShaderNodeMapRange')
        n.interpolation_type = 'SMOOTHSTEP'
        sock(n, 'Value', v)
        n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = a, b
        return n.outputs[0]

    def noise(scale, detail, warp=0.0):
        mp = N.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = scale
        L.new(tc, mp.inputs['Vector'])
        n = N.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = 1.0
        n.inputs['Detail'].default_value = detail
        n.inputs['Distortion'].default_value = warp
        L.new(mp.outputs[0], n.inputs['Vector'])
        return next(o for o in n.outputs if o.type == 'VALUE')

    def mix(f, a, b):
        n = N.new('ShaderNodeMixRGB')
        sock(n, 0, f)
        sock(n, 1, a)
        sock(n, 2, b)
        return n.outputs[0]

    tc = N.new('ShaderNodeTexCoord').outputs['Object']       # metres
    k = 1 / size
    figure = noise((70 * k, 5 * k, 70 * k), 5, 1.2)
    grain = noise((700 * k, 14 * k, 700 * k), 4)
    pore = noise((1900, 55, 1900), 2)
    blot = noise((22, 16, 22), 4)
    col = mix(ramp(figure, 0.34, 0.66), dark, light)
    if plies:                                                # the glue lines of the plywood: layers over X, 1.4 mm each
        wave = N.new('ShaderNodeTexWave')
        wave.bands_direction = 'X'
        wave.inputs['Scale'].default_value = 1 / 0.0014 / 20 * math.pi
        wave.inputs['Distortion'].default_value = 1.0
        wave.inputs['Detail'].default_value = 1.0
        L.new(tc, wave.inputs['Vector'])
        col = mix(mt('MULTIPLY', ramp(wave.outputs[1], 0.55, 0.95), 0.45), col, dark)
    col = mix(mt('MULTIPLY', ramp(grain, 0.42, 0.72), 0.55), col, dark)
    col = mix(mt('MULTIPLY', ramp(pore, 0.62, 0.72), 0.5 if name != 'bakelite' else 0.15), col, tuple(c * 0.35 for c in dark))
    col = mix(mt('MULTIPLY', ramp(blot, 0.50, 0.72), 0.55), col, tuple(c * 0.45 for c in dark))
    # wear at the edges: the film is off, then dirt in the corners
    geo = N.new('ShaderNodeNewGeometry')
    bev = N.new('ShaderNodeBevel')
    bev.samples = 8
    bev.inputs['Radius'].default_value = 0.0022
    dot = N.new('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    L.new(bev.outputs[0], dot.inputs[0])
    L.new(geo.outputs['True Normal'], dot.inputs[1])
    near = mt('MAXIMUM', ramp(mt('SUBTRACT', 1.0, dot.outputs['Value']), 0.02, 0.18), 0.55 if edge else 0.0)
    dent = noise((160, 90, 160), 3)
    worn = mt('MULTIPLY', mt('MULTIPLY', near, ramp(dent, 0.42, 0.60)), 0.25 if name.endswith('_cut') else 1.0)
    pale = tuple(min(1.0, c * f) for c, f in zip(light, (1.55, 2.1, 3.0)))
    col = mix(mt('MULTIPLY', worn, 0.6 if name != 'bakelite' else 0.35), col, pale)
    ao = N.new('ShaderNodeAmbientOcclusion')
    ao.samples = 8
    ao.inputs['Distance'].default_value = 0.005
    cav = mt('SUBTRACT', 1.0, ramp(ao.outputs['AO'], 0.25, 0.9))
    col = mix(mt('MULTIPLY', cav, 0.75), col, (0.014, 0.009, 0.006))
    L.new(col, bsdf.inputs['Base Color'])
    bsdf.inputs['Metallic'].default_value = 0.0
    r = mt('ADD', rough, mt('MULTIPLY', mt('SUBTRACT', blot, 0.45), 0.35))
    L.new(mt('ADD', r, mt('MULTIPLY', worn, 0.28)), bsdf.inputs['Roughness'])
    b = N.new('ShaderNodeBump')
    b.inputs['Strength'].default_value = 1.0
    b.inputs['Distance'].default_value = 0.00012
    L.new(mt('ADD', grain, mt('MULTIPLY', ramp(dent, 0.60, 0.74), -1.6)), b.inputs['Height'])
    soft = N.new('ShaderNodeBevel')
    soft.samples = 16
    soft.inputs['Radius'].default_value = 0.0006
    L.new(soft.outputs[0], b.inputs['Normal'])
    L.new(b.outputs[0], bsdf.inputs['Normal'])
    return m


A['make_material'] = lambda name, edge: _wood(name, edge) if name in WOODS else _metal(name, edge)

# ----------------------------------------------------------------------------- curves and lofts


def curve(pts, x):
    """The smooth curve (monotone cubic: it does not swing over) through pts = [(x, value), ...] at x; flat outside."""
    X, V = np.array([p[0] for p in pts], float), np.array([p[1] for p in pts], float)
    if len(X) == 1:
        return np.full(np.shape(x), V[0]) if np.ndim(x) else float(V[0])
    if X[0] > X[-1]:
        X, V = X[::-1], V[::-1]
    h, d = np.diff(X), np.diff(V) / np.diff(X)
    m = np.zeros(len(X))
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(X) - 1):
        if d[i - 1] * d[i] > 0:
            a, b = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (a + b) / (a / d[i - 1] + b / d[i])
    q = np.clip(np.asarray(x, float), X[0], X[-1])
    i = np.clip(np.searchsorted(X, q, side='right') - 1, 0, len(h) - 1)
    t = (q - X[i]) / h[i]
    out = ((1 + 2 * t) * (1 - t) ** 2 * V[i] + t * (1 - t) ** 2 * h[i] * m[i] + t * t * (3 - 2 * t) * V[i + 1] + t * t * (t - 1) * h[i] * m[i + 1])
    return out if np.ndim(x) else float(out)


def spline(pts, n=8):
    """A smooth way (Catmull-Rom) through the points (2D or 3D), `n` pieces between two of them."""
    p = np.array(pts, float)
    q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(q) - 2):
        for k in range(n):
            t = k / n
            out.append(0.5 * (2 * q[i] + (q[i + 1] - q[i - 1]) * t + (2 * q[i - 1] - 5 * q[i] + 4 * q[i + 1] - q[i + 2]) * t ** 2 +
                              (3 * q[i] - q[i - 1] - 3 * q[i + 1] + q[i + 2]) * t ** 3))
    return [tuple(v) for v in out] + [tuple(p[-1])]


def rings(secs, m, closed_ends=True, b=0.0, **kw):
    """A skin over closed sections: secs = [[(x, y, z), ...], ...], all with the same number of points."""
    bm = bmesh.new()
    R = [[bm.verts.new(p) for p in s] for s in secs]
    n = len(R[0])
    if closed_ends:
        bm.faces.new(R[0])
        bm.faces.new(R[-1])
    for a, c in zip(R, R[1:]):
        for q in range(n):
            bm.faces.new((a[q], a[(q + 1) % n], c[(q + 1) % n], c[q]))
    return solid(bm, m, b, **kw)


def body_y(y0, y1, top, bottom, width, m, p=2.4, p_low=None, cx=0.0, step=6.0, n=40, ends=2.0, **kw):
    """A carved solid along Y (stocks, handguards, pistol-shaped wood): its side view is between the curves
    `top` and `bottom` ([(y, z), ...]) and its full width is `width` ([(y, w), ...]). The sections are superellipses:
    `p` = the exponent of the upper half, `p_low` of the lower half (2 = ellipse, 4 = a box with round corners; a number or a curve).
    `ends` rounds the two end faces (mm). `step` = the distance of the sections."""
    p_low = p if p_low is None else p_low
    at = lambda c, y: float(c) if isinstance(c, (int, float)) else curve(c, y)
    ys = list(np.linspace(y0, y1, max(3, int(abs(y1 - y0) / step) + 1)))
    s = 1 if y1 > y0 else -1
    secs = []

    def sec(y, yy, shrink):
        t, b, w = at(top, y), at(bottom, y), at(width, y) / 2
        shrink = min(shrink, 0.45 * (t - b), 0.9 * w)                       # a thin end must not turn inside out
        t, b, w = t - shrink, b + shrink, w - shrink
        c, h = (t + b) / 2, (t - b) / 2
        ring = []
        for i in range(n):
            a = 2 * math.pi * (i + 0.5) / n
            co, si = math.cos(a), math.sin(a)
            e = 2 / (at(p, y) if si > 0 else at(p_low, y))
            ring.append((cx + w * math.copysign(abs(co) ** e, co), yy, c + h * math.copysign(abs(si) ** e, si)))
        return ring
    if ends:
        secs = [sec(y0, y0, ends), sec(y0, y0 + s * ends * 0.13, ends * 0.5), sec(y0, y0 + s * ends * 0.5, ends * 0.13)]
        mid = [y for y in ys if (y - y0) * s >= ends and (y1 - y) * s >= ends]
        secs += [sec(y, y, 0) for y in mid]
        secs += [sec(y1, y1 - s * ends * 0.5, ends * 0.13), sec(y1, y1 - s * ends * 0.13, ends * 0.5), sec(y1, y1, ends)]
    else:
        secs = [sec(y, y, 0) for y in ys]
    return rings(secs, m, **kw)


def sweep(path, section, m, closed=False, up=(1, 0, 0), b=0.0, **kw):
    """`section` = [(u, v), ...] moved along `path` = [(x, y, z), ...]: u goes along `up` (default: the X axis, for ways in the YZ plane), v to
    the side of the way. `closed`: the path is a ring."""
    p = [Vector(q) for q in path]
    k = len(p)
    secs = []
    U = Vector(up).normalized()
    for i in range(k):
        a, c = (p[i - 1], p[(i + 1) % k]) if closed else (p[max(0, i - 1)], p[min(k - 1, i + 1)])
        t = (c - a).normalized()
        v = t.cross(U).normalized()
        u = v.cross(t)
        secs.append([tuple(p[i] + u * s[0] + v * s[1]) for s in section])
    if closed:
        bm = bmesh.new()
        R = [[bm.verts.new(q) for q in s] for s in secs]
        n = len(section)
        for i in range(k):
            a, c = R[i], R[(i + 1) % k]
            for q in range(n):
                bm.faces.new((a[q], a[(q + 1) % n], c[(q + 1) % n], c[q]))
        return solid(bm, m, b, **kw)
    return rings(secs, m, b=b, **kw)


def circle(r, n=14):
    return [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def rod(path, r, m, n=14, **kw):
    """A round wire along a way: sling swivels, springs, cleaning rods with a bend. `up` must not lie along the way."""
    return sweep(path, circle(r, n), m, **kw)


def strap(path, w, t, m, r=0.4, **kw):
    """A strip of sheet steel (width `w` along X, thickness `t`) along a way in the YZ plane: trigger guards, clips, bands."""
    return sweep(path, rrect(0, 0, w, t, min(r, t * 0.45), 2), m, **kw)


def spring(a, c, r, wire, turns, m='white_steel', n=12):
    """A coil spring from a to c."""
    a, c = Vector(a), Vector(c)
    d = (c - a).normalized()
    u = d.orthogonal().normalized()
    v = d.cross(u)
    k = int(turns * n)
    way = [a.lerp(c, i / k) + (u * math.cos(2 * math.pi * i / n) + v * math.sin(2 * math.pi * i / n)) * r for i in range(k + 1)]
    return rod(way, wire, m, 6, up=tuple(d))


def tube(y0, y1, r, m, bore=0.0, depth=30.0, n=48, ch=0.8, end=None, cx=0.0, cz=0.0, **kw):
    """A barrel along Y from y0 (rear) to y1 (front), with a chamfer, and with a dark bore at the front `depth` deep. `r`: a radius or the curve
    [(y, r), ...] from the rear to the front (two points at one y = a step)."""
    prof = [(y0, r), (y1, r)] if isinstance(r, (int, float)) else list(r)
    last = prof[-1][1]
    pts = [(prof[0][0], 0)] + prof[:-1] + [(y1 - ch, last), (y1, last - ch)]
    k = len(pts)
    if bore:
        pts += [(y1, bore + 0.5), (y1 - 0.5, bore), (y1 - depth, bore), (y1 - depth, 0)]
        return lathe(pts, m, 'Y', (cx, 0, cz), n, black=(k + 1, k + 2), **kw)
    return lathe(pts + [(y1, 0)], m, 'Y', (cx, 0, cz), n, **kw)


def pin(x0, x1, y, z, r, m='phosphate', dome=0.5, n=20):
    """A cross pin or a rivet with rounded heads that stands out of both sides (x0 < x1)."""
    return lathe([(x0, 0), (x0, r * 0.6), (x0 + dome, r), (x1 - dome, r), (x1, r * 0.6), (x1, 0)], m, 'X', (0, y, z), n)


def slot_screw(axis, c, r, h, m='phosphate', w=1.1, deg=25):
    """A domed screw head with a slot; `h` (signed) = how far it stands out of the seat `c`."""
    s = 1 if h > 0 else -1
    ob = lathe([(-s * 1.0, 0), (-s * 1.0, r), (h * 0.45, r), (h * 0.85, r * 0.75), (h, r * 0.4), (h, 0)], m, axis, c, 24,
               cuts=[{'X': cbox((c[0] + h * 0.35, c[0] + 2 * h + s), (c[1] - w / 2, c[1] + w / 2), (c[2] - r - 1, c[2] + r + 1)),
                      'Y': cbox((c[0] - w / 2, c[0] + w / 2), (c[1] + h * 0.35, c[1] + 2 * h + s), (c[2] - r - 1, c[2] + r + 1)),
                      'Z': cbox((c[0] - w / 2, c[0] + w / 2), (c[1] - r - 1, c[1] + r + 1), (c[2] + h * 0.35, c[2] + 2 * h + s))}[axis]])
    ob.data.transform(turn(axis, deg, c))
    return ob


def knurl(x, ys, zs, m, depth=0.75, pitch=2.2, side=1):
    """Checkering (small pyramids) on a flat side at x, in the rectangle ys, zs; `side` = the way out (+1 right, -1 left)."""
    bm = bmesh.new()
    ny, nz = max(1, round((ys[1] - ys[0]) / pitch)), max(1, round((zs[1] - zs[0]) / pitch))
    Y, Z = np.linspace(*ys, ny + 1), np.linspace(*zs, nz + 1)
    g = [[bm.verts.new((x, y, z)) for z in Z] for y in Y]
    for i in range(ny):
        for j in range(nz):
            t = bm.verts.new((x + side * depth, (Y[i] + Y[i + 1]) / 2, (Z[j] + Z[j + 1]) / 2))
            q = [g[i][j], g[i + 1][j], g[i + 1][j + 1], g[i][j + 1]]
            for a in range(4):
                bm.faces.new((q[a], q[(a + 1) % 4], t) if side > 0 else (q[(a + 1) % 4], q[a], t))
    return solid(bm, m, flat=True)


def checker(obs, outline, side, m, pitch=2.0, depth=0.65, slope=62, axis='X'):
    """Cut checkering on the curved surface of `obs`: small pyramids that lie on it. `outline` = the field as a polygon [(y, z), ...] in the
    side view (axis 'X', `side` +1 right, -1 left) or [(y, x), ...] in the view from below (axis 'Z', side -1). The lines cross at `slope` degrees."""
    from mathutils.bvhtree import BVHTree
    V, F = [], []
    for o in obs if isinstance(obs, (list, tuple)) else [obs]:
        k = len(V)
        V += [v.co[:] for v in o.data.vertices]
        F += [[k + i for i in p.vertices] for p in o.data.polygons]
    tree = BVHTree.FromPolygons(V, F)
    poly = np.array(outline, float)
    t = math.radians(slope / 2)
    a, b = np.array((math.cos(t), math.sin(t))) * pitch / math.sin(2 * t), np.array((math.cos(t), -math.sin(t))) * pitch / math.sin(2 * t)
    c = poly.mean(0)
    R = int(max(np.hypot(*(poly - c).T)) / pitch * 2) + 2

    def inside(q):
        r = False
        for i in range(len(poly)):
            (x0, y0), (x1, y1) = poly[i - 1], poly[i]
            if (y0 > q[1]) != (y1 > q[1]) and q[0] < (x1 - x0) * (q[1] - y0) / (y1 - y0) + x0:
                r = not r
        return r
    seen = {}

    def on(q, h):
        key = (round(q[0], 3), round(q[1], 3))
        if key not in seen:
            if axis == 'X':
                hit = tree.ray_cast(Vector((side * 90, q[0], q[1])), Vector((-side, 0, 0)))
            else:
                hit = tree.ray_cast(Vector((q[1], q[0], side * 190)), Vector((0, 0, -side)))
            out = Vector((side, 0, 0)) if axis == 'X' else Vector((0, 0, side))
            seen[key] = hit[0], (hit[1] if hit[1] is None or hit[1].dot(out) > 0 else -hit[1])
        p, n = seen[key]
        return None if p is None else p + n * h
    bm = bmesh.new()
    vs = {}

    def vert(i, j):
        if (i, j) not in vs:
            p = on(c + a * i + b * j, 0.04)
            vs[i, j] = bm.verts.new(p) if p is not None else None
        return vs[i, j]
    for i in range(-R, R):
        for j in range(-R, R):
            mid = c + a * (i + 0.5) + b * (j + 0.5)
            if not inside(mid):
                continue
            q = [vert(i, j), vert(i + 1, j), vert(i + 1, j + 1), vert(i, j + 1)]
            tip = on(mid, depth)
            if None in q or tip is None:
                continue
            tv = bm.verts.new(tip)
            for e in range(4):
                f = bm.faces.new((q[e], q[(e + 1) % 4], tv))
                f.normal_update()
                if f.normal.dot(seen[(round(mid[0], 3), round(mid[1], 3))][1]) < 0:
                    f.normal_flip()
    for v in [v for v in bm.verts if not v.link_faces]:
        bm.verts.remove(v)
    print(f'  checkering: {len(bm.faces) // 4} diamonds', flush=True)
    return solid(bm, m, flat=True)


def moved(obs, xf):
    """Moves solids that are made already (a list, or one)."""
    for o in obs if isinstance(obs, (list, tuple)) else [obs]:
        o.data.transform(xf)
    return obs


def mirrored(make):
    """Calls make() and adds the mirror image of its solids on the other side (x -> -x)."""
    k = len(OUT)
    make()
    for o in OUT[k:]:
        c = o.copy()
        c.data = o.data.copy()
        link(c)
        c.data.transform(Matrix.Diagonal((-1, 1, 1, 1)))
        c.data.flip_normals()
        OUT.append(c)


PARTS = {}


def take(role, **extras):
    """Ends the part under construction: `role` = body, mag, bolt, scope, barrels, trigger, clip, ...; extras go to the glTF node (positions and
    lengths in them in metres, e.g. hinge=[0, 0.05, -0.02])."""
    assert role not in PARTS, role
    assert OUT, f'{role}: nothing was made'
    PARTS[role] = (OUT[:], extras)
    OUT.clear()


# ----------------------------------------------------------------------------- things that several guns have

ROUNDS = {      # case length, length, rim r, body r at the head and at the shoulder, neck r, start of the shoulder, start of the neck, bullet r, groove
    '7.62x39': (38.7, 56.0, 5.67, 5.63, 5.03, 4.28, 30.5, 33.0, 3.95),
    '7.62x54R': (53.7, 77.0, 7.20, 6.20, 5.70, 4.25, 39.0, 43.5, 3.93),
    '7.62x25': (25.0, 34.8, 4.97, 4.90, 4.73, 4.18, 18.1, 20.3, 3.90),
}


def cartridge(kind, at, m='lacquer', n=20, xf=None):
    """A round: `at` = the middle of its base, it points to +Y."""
    case, length, rim, r0, r1, neck, s0, s1, br = ROUNDS[kind]
    x, y, z = at
    a = lathe([(y, 0), (y, 2.3), (y + 0.15, 2.4), (y, 2.6), (y, rim - 0.4), (y + 0.4, rim), (y + 1.4, rim), (y + 1.6, r0 - 0.9 if rim < 6 else r0), (y + 2.8, r0 - 0.9 if rim < 6 else r0),
               (y + 3.6, r0), (y + s0, r1), (y + s1, neck), (y + case, neck), (y + case, 0)], m, 'Y', (x, 0, z), n)
    h = length - case
    b = lathe([(y + case - 1, 0), (y + case - 1, br), (y + case + h * 0.25, br), (y + case + h * 0.5, br * 0.86), (y + case + h * 0.75, br * 0.6), (y + case + h * 0.93, br * 0.28),
               (y + length, 0.5), (y + length, 0)], 'copper', 'Y', (x, 0, z), n)
    if xf is not None:
        moved([a, b], xf)
    return a, b


def leaf(y_hinge, y_notch, line, w=13.0, notch=1.6, slider=None, t=2.0, m='blued', scale=10, drop=0.0):
    """A tangent rear sight leaf from its hinge (front) to the blade with the U notch at the rear: the shoulders of the notch are at the
    height `line`. `slider` = y of the slider with its buttons; `drop` = how much lower the leaf is at the hinge."""
    top = line - 2.3
    plate = ext([(y_hinge, top - drop - t), (y_hinge, top - drop), (y_notch + 1, top), (y_notch + 1, top - t)], 'X', -w / 2, w / 2, m, 0.3)
    # the blade: standing, with a round notch
    bl = ext([(-w / 2 - 1.6, top - t - 0.3), (w / 2 + 1.6, top - t - 0.3), (w / 2 + 1.6, line - 0.8), (w / 2 + 0.8, line), (notch / 2, line), (notch / 2, line - 0.9)] +
             [(notch / 2 * math.cos(a), line - 0.9 - notch / 2 * math.sin(a)) for a in np.radians((30, 60, 90, 120, 150))] + [(-notch / 2, line - 0.9), (-notch / 2, line), (-w / 2 - 0.8, line), (-w / 2 - 1.6, line - 0.8)],
             'Y', y_notch - 1.2, y_notch + 1.6, m, 0.0)
    cyl('X', (0, y_hinge, top - drop - t / 2), t * 0.95, -w / 2 - 1.2, w / 2 + 1.2, m, 0.3, 20)
    span = y_hinge - 9 - (y_notch + 13)
    for i in range(scale):                                                 # the lines of the scale and teeth at the edges
        y = y_notch + 13 + span * i / (scale - 1)
        z = top - drop * (y - y_notch) / (y_hinge - y_notch)
        s = 1 if i % 2 else -1
        box((0.6 if s > 0 else -w / 2 + 1.0, w / 2 - 1.0 if s > 0 else -0.6), (y, y + 0.45), (z - 0.3, z + 0.10), 'paint_white', 0)
        box((1.6 if s > 0 else -3.6, 3.6 if s > 0 else -1.6), (y + 1.2, y + 1.6), (z - 0.3, z + 0.10), 'paint_white', 0)
        box((1.6 if s > 0 else -2.1, 2.1 if s > 0 else -1.6), (y + 1.2, y + 3.4), (z - 0.3, z + 0.10), 'paint_white', 0)
        box((w / 2 - 0.4, w / 2 + 0.5), (y - 1.0, y + 1.0), (z - t + 0.3, z - 0.3), m, 0.2)
    if slider is not None:
        z = top - drop * (slider - y_notch) / (y_hinge - y_notch)
        ext([(-w / 2 - 2.2, z - t - 2.0), (w / 2 + 2.2, z - t - 2.0), (w / 2 + 2.2, z + 1.0), (w / 2 - 1.6, z + 1.9), (2.6, z + 1.9), (2.0, z + 0.35), (-2.0, z + 0.35), (-2.6, z + 1.9), (-w / 2 + 1.6, z + 1.9),
             (-w / 2 - 2.2, z + 1.0)], 'Y', slider - 4.2, slider + 4.2, m, 0.4)
        for s in (-1, 1):
            o = gear('X', (0, slider, z - t / 2 - 0.3), 2.9, *((w / 2 + 1.8, w / 2 + 4.6) if s > 0 else (-w / 2 - 1.8, -w / 2 - 4.6)), m, 12, 0.35, 0.3)
    return plate, bl


def shear(obs, per_z, z0=0.0):
    """Leans solids: y += per_z * (z - z0) (the rake of a butt plate)."""
    for o in obs if isinstance(obs, (list, tuple)) else [obs]:
        for v in o.data.vertices:
            v.co.y += per_z * (v.co.z - z0)
    return obs


def swivel(at, m='blued', w=27.0, d=12.0, r=1.5, lean=0.0):
    """A sling loop that hangs to the rear from its eye at `at`, with the eye and a foot of 9 mm above it."""
    x, y, z = at
    k = len(OUT)
    cyl('X', (0, y, z), 2.9, x - 4.2, x + 4.2, m, 0.5, 18)
    box((x - 2.6, x + 2.6), (y - 3.4, y + 3.4), (z, z + 9), m, 1.0, seg=2)
    rod([(x + a, y + b, z) for a, b in rrect(0, -d / 2, w, d, 4, 4)], r, m, 10, closed=True, up=(0, 0, 1))
    if lean:
        moved(OUT[k:], turn('X', lean, (0, y, z)))
