"""The Audi 80 B3 (1986-1991, four-door saloon), made from numbers; run by blender/build_fleet.py (docs there).

The first part is the skin of a pressed steel body, which golf2.py uses too. A body has two kinds of outer surface:
    the side    x = half(y, z), the half width of the car at a place of the side view
    a ribbon    along the middle line of the car, between the two edges where it meets the sides (bonnet, roof, tail)
`sheet` lays a flat outline with holes on such a surface and gives it a thickness, so each panel has its true shut lines and
each part is closed.

Measures: 4393 x 1695 x 1397 mm, wheelbase 2546, track 1411 / 1430, tyres 175/70 R14
(https://www.adac.de/rund-ums-fahrzeug/autokatalog/marken-modelle/audi/80/b3/253710, auto-data.net). The outlines are measured
in a side photo (Wikimedia Commons, "1988 Audi 80 quattro profile.jpg").
"""
import bisect, math, os
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix
from mathutils.geometry import delaunay_2d_cdt
import fleet_kit
from fleet_kit import frame, round_poly

HALF = 0.75             # a ribbon is drawn flat: u from -HALF to HALF across the car, v along its middle line

# old plastic gone grey; the paint of a car that stood outside for twenty years; dull silver wheel trims
fleet_kit.MATERIALS.update(
    bumper=dict(color=(0.036, 0.037, 0.038), rough=0.66, dust=0.5, mud=0.55, fade=0.6, rust=0.0, chips=0.0, grain=0.3),
    gloss=dict(color=(0.012, 0.012, 0.013), rough=0.22, dust=0.5, mud=0.4, fade=0.1, rust=0.0, chips=0.0),
    silver=dict(color=(0.40, 0.40, 0.39), rough=0.45, metal=0.2, dust=0.8, mud=1.0, fade=0.3, rust=0.2, chips=0.3),
    dash=dict(color=(0.034, 0.034, 0.035), rough=0.62, dust=0.5, mud=0.0, fade=0.3, rust=0.0, chips=0.0, grain=0.5),
    tweed=dict(color=(0.165, 0.165, 0.170), rough=0.95, dust=0.5, mud=0.0, fade=0.4, rust=0.0, chips=0.0, grain=1.0),
    tweed_b=dict(color=(0.085, 0.086, 0.092), rough=0.95, dust=0.5, mud=0.0, fade=0.4, rust=0.0, chips=0.0, grain=1.0),
    primer=dict(color=(0.050, 0.048, 0.046), rough=0.8, dust=0.8, mud=1.2, fade=0.3, rust=0.6, chips=0.3, grain=0.4))
fleet_kit.MATERIALS['paint'].update(rough=0.46, rust=0.62, fade=0.55, dust=0.65)
fleet_kit.MATERIALS['paint_low'] = dict(fleet_kit.MATERIALS['paint'], rust=1.08)        # the edges of the arches and the foot of the doors rust first


# ----------------------------------------------------------------------------- curves and outlines

def curve(points):
    """A smooth function through (x, y) without overshoot (Fritsch-Carlson); constant outside."""
    p = sorted(points)
    x, y = [a for a, _ in p], [b for _, b in p]
    n = len(p)
    h = [x[i + 1] - x[i] for i in range(n - 1)]
    d = [(y[i + 1] - y[i]) / h[i] for i in range(n - 1)]
    m = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else 3 * (h[i - 1] + h[i]) / ((2 * h[i] + h[i - 1]) / d[i - 1] + (h[i] + 2 * h[i - 1]) / d[i]) for i in range(1, n - 1)] + [d[-1]]

    def at(t):
        if t <= x[0]:
            return y[0]
        if t >= x[-1]:
            return y[-1]
        i = bisect.bisect_right(x, t) - 1
        s = (t - x[i]) / h[i]
        return y[i] * (1 + 2 * s) * (1 - s) ** 2 + h[i] * m[i] * s * (1 - s) ** 2 + y[i + 1] * s * s * (3 - 2 * s) + h[i] * m[i + 1] * s * s * (s - 1)
    return at


def smoothstep(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def grow(poly, d):
    """The outline `poly` (counter-clockwise) moved outwards by `d`, or inwards when `d` < 0."""
    out, n = [], len(poly)
    for i in range(n):
        a, b, c = Vector(poly[i - 1]), Vector(poly[i]), Vector(poly[(i + 1) % n])
        e, f = (b - a).normalized(), (c - b).normalized()
        n0, n1 = Vector((e.y, -e.x)), Vector((f.y, -f.x))
        m = n0 + n1
        out.append(tuple(b + m * (d / max(0.35, 1 + n0.dot(n1)))))
    return out


def inside(p, poly):
    r, n = False, len(poly)
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i - 1], poly[i]
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < (x1 - x0) * (p[1] - y0) / (y1 - y0) + x0:
            r = not r
    return r


def near(p, loops):
    """How far `p` is from the nearest edge of the loops."""
    best = 1e9
    for l in loops:
        for i in range(len(l)):
            (x0, y0), (x1, y1) = l[i - 1], l[i]
            dx, dy = x1 - x0, y1 - y0
            t = min(max(((p[0] - x0) * dx + (p[1] - y0) * dy) / max(dx * dx + dy * dy, 1e-12), 0), 1)
            best = min(best, math.hypot(p[0] - x0 - t * dx, p[1] - y0 - t * dy))
    return best


def arc(c, r, a0, a1, n):
    """Points on a circle from the angle `a0` to `a1` (degrees)."""
    return [(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), c[1] + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def rect(u0, u1, v0, v1, r=0.0, n=3):
    p = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    return round_poly(p, r, n) if r else p


def cut_edges(loop, step, rows):
    """The loop with more points: none farther apart than `step`, and one where it crosses each row."""
    out = []
    for i in range(len(loop)):
        a, b = Vector(loop[i]), Vector(loop[(i + 1) % len(loop)])
        l = (b - a).length
        ts = [k / math.ceil(l / step) for k in range(1, math.ceil(l / step))]
        for row in rows:
            z0, z1 = row(a.x), row(b.x)
            if z0 is None or z1 is None or (a.y - z0) * (b.y - z1) >= 0:
                continue
            lo, hi = 0.0, 1.0
            for _ in range(24):
                t = (lo + hi) / 2
                q = a.lerp(b, t)
                z = row(q.x)
                if z is None:
                    break
                lo, hi = (t, hi) if (q.y - z) * (a.y - z0) > 0 else (lo, t)
            t = (lo + hi) / 2
            if min(t, 1 - t) * l > 0.006:
                ts = [s for s in ts if abs(s - t) * l > 0.03] + [t]
        out.append(tuple(a))
        last = 0.0
        for t in sorted(ts):
            if (t - last) * l > 0.006:
                out.append(tuple(a.lerp(b, t)))
                last = t
    return out


# ----------------------------------------------------------------------------- the sheets

def row(v):
    return v if callable(v) else (lambda u: v)


def sheet(k, node, mats, outline, lift, face, holes=(), cols=(), rows=(), step=0.12, thick=0.0, off=0.0, extra=(), density=1.0, sharp=None, glass=None, back=None):
    """A panel: the flat `outline` with `holes`, triangulated with the points of the grid `cols` x `rows` and of `extra`, laid
    on the surface `lift` (u, v) -> place. `face` = roughly where its outside looks. `off` moves it inwards, `thick` makes it a
    closed plate; `back` (u, v) -> does the inside exist there (where nobody sees it, it is only weight). `mats` = (outside, rim, inside); the outside may be a function of (u, v). `glass` = the number of a pane."""
    rows = [row(r) for r in rows]
    loops = [cut_edges([tuple(p) for p in l], step, rows) for l in [outline, *holes]]
    pts = [p for l in loops for p in l]
    ins = lambda p: inside(p, loops[0]) and not any(inside(p, h) for h in loops[1:])
    more = [p for p in extra if ins(p) and near(p, loops) > 0.007]
    grid = []
    for u in cols:
        for r in rows:
            v = r(u)
            if v is None or not ins((u, v)) or near((u, v), loops) < min(0.028, 0.3 * step):
                continue
            if all(math.hypot(u - q[0], v - q[1]) > 0.030 for q in more) and all(abs(u - q[0]) > 1e-6 or abs(v - q[1]) > 0.008 for q in grid):
                grid.append((u, v))
    edges, n = [], 0
    for l in loops:
        edges += [(n + i, n + (i + 1) % len(l)) for i in range(len(l))]
        n += len(l)
    vs, _, fs, orig, _, _ = delaunay_2d_cdt([Vector(p) for p in pts + more + grid], edges, [], 0, 1e-6)
    fs = [f for f in fs if ins(tuple(sum((vs[i] for i in f), Vector((0, 0))) / 3))]
    new = {o: i for i, os_ in enumerate(orig) for o in os_}
    co = [Vector(lift(v.x, v.y)) for v in vs]
    nor = [Vector() for _ in vs]
    for f in fs:
        g = (co[f[1]] - co[f[0]]).cross(co[f[2]] - co[f[0]])
        for i in f:
            nor[i] += g
    turn = sum((n.dot(Vector(face)) for n in nor), 0.0) < 0
    nor = [(-n if turn else n).normalized() if n.length > 0 else Vector(face) for n in nor]
    used = sorted({i for f in fs for i in f})
    names = []

    def slot(m):
        if m not in names:
            names.append(m)
        return names.index(m)
    bm = bmesh.new()
    top = {i: bm.verts.new(co[i] - nor[i] * off) for i in used}
    low = {i: bm.verts.new(co[i] - nor[i] * (off + thick)) for i in used} if thick else {}
    for f in fs:
        c = sum((vs[i] for i in f), Vector((0, 0))) / 3
        g = bm.faces.new([top[i] for i in (f[::-1] if turn else f)])
        g.material_index = slot(mats[0](c.x, c.y) if callable(mats[0]) else mats[0])
        if thick and (back is None or back(c.x, c.y)):
            g = bm.faces.new([low[i] for i in (f if turn else f[::-1])])
            g.material_index = slot(mats[2])
    if thick:
        edge = {}
        for f in fs:
            for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                edge[(a, b)] = True
        for a, b in edge:
            if (b, a) not in edge:
                q = [top[b], top[a], low[a], low[b]]
                g = bm.faces.new(q[::-1] if turn else q)
                g.material_index = slot(mats[1])
    if glass is not None:
        me = bpy.data.meshes.new(f'glass_{glass}')
        bm.to_mesh(me)
        bm.free()
        me.materials.append(k.glass)
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
        o = fleet_kit.link(bpy.data.objects.new(me.name, me))
        k.panes.setdefault(glass, []).append(o)
        return o
    kw = {} if sharp is None else dict(sharp=sharp)
    o = k.add(None, None, bm, density=density, recalc=False, **kw)
    if node == 'shell':
        k.shells.append(o)
        return o
    for m in names:
        o.data.materials.append(k.lamps[m] if m in k.lamps else k.material(m))
    return k.give(o, node)


def on(lift, loop, face, off=0.0):
    """The places of a flat loop on a surface, `off` inside it."""
    out = []
    for u, v in loop:
        p = Vector(lift(u, v))
        n = (Vector(lift(u + 1e-3, v)) - p).cross(Vector(lift(u, v + 1e-3)) - p).normalized()
        out.append(p - n * (off if n.dot(Vector(face)) > 0 else -off))
    return out


def seal(k, node, lift, loop, face, w=0.012, t=0.004, off=0.003, mat='seal', step=0.19):
    """A rubber strip on the edge of a hole."""
    k.pipe(node, mat, on(lift, cut_edges(loop, step, []), face, off), w / 2, seg=4, bend=1, closed=True, flat=(w / 2 * 1.414, t * 1.414))


def lens(k, node, cell, *args, **kw):
    """A sheet of lamp glass with the colour `cell` of the lamp picture: 0 clear, 1 amber, 2 red, 3 dark red."""
    return tint(sheet(k, node, (node, node, node), *args, back=lambda u, v: False, **kw), cell)


def tint(o, cell):
    """The place of each corner in the lamp picture: ribs across, one of four cells."""
    uv = (o.data.uv_layers[0] if o.data.uv_layers else o.data.uv_layers.new(name='UVMap')).uv
    v = np.array([o.data.vertices[l.vertex_index].co for l in o.data.loops])
    lo, size = v.min(0), np.maximum(v.max(0) - v.min(0), 1e-4)
    a, b = np.argsort(size[:3])[::-1][:2]
    if a == 2:
        a, b = b, a
    for i, p in enumerate(v):
        s, t = (p[a] - lo[a]) / size[a], (p[b] - lo[b]) / size[b]
        uv[i].vector = ((cell + 0.08 + 0.84 * s) / 4, 0.06 + 0.88 * t)
    return o


def lamp_glass(k):
    """The picture of the lamps: ribbed glass in four colours."""
    W, H = 256, 64
    px = np.ones((H, W, 4), np.float32)
    srgb = ((0.86, 0.87, 0.84), (0.90, 0.42, 0.06), (0.62, 0.05, 0.04), (0.33, 0.03, 0.03))
    x, y = np.meshgrid(np.arange(W), np.arange(H))
    rib = 0.90 + 0.10 * np.cos(x % 64 * 2 * np.pi / 8)
    dirt = 1.0 - 0.30 * np.clip(1 - y / 26, 0, 1)
    d = np.minimum(np.minimum(x % 64 - 5, 58 - x % 64), np.minimum(y - 4, 59 - y))
    rim = 0.45 + 0.55 * np.clip(d / 3, 0, 1)
    for c, col in enumerate(srgb):
        for i in range(3):
            px[:, c * 64:(c + 1) * 64, i] = (col[i] * rib * dirt * rim)[:, c * 64:(c + 1) * 64]
    img = bpy.data.images.new(f'veh_{k.name}_lamps', W, H)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw, img.file_format = os.path.join(fleet_kit.TEX, f'veh_{k.name}_lamps.png'), 'PNG'
    img.save()
    for m in k.lamps.values():
        nt = m.node_tree
        t = nt.nodes.new('ShaderNodeTexImage')
        t.image = img
        nt.links.new(t.outputs[0], next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color'])


# ----------------------------------------------------------------------------- the surfaces of a car

class Shape:
    """The side and the ribbons of one car. wide: (y, half width); lean: (z, how far inside that); fender, roof: the lines
    (y, z) where the side ends above the wheels and under the roof, its edge is rounded there; arches: (y, z of the hub)."""

    def __init__(self, wide, lean, fender, roof, arches, r_arch, flare, tail=None):
        self.wide, self.lean = curve(wide), curve(lean)
        self.tops = [(curve(l), min(y for y, _ in l), max(y for y, _ in l)) for l in (fender, roof, tail) if l]
        self.arches, self.r_arch, self.flare = arches, r_arch, flare

    def half(self, y, z):
        x = self.wide(y) - self.lean(z)
        for top, y0, y1 in self.tops:
            r = 0.05
            d = z - (top(y) - 0.7 * r)
            if 0 < d < r and y0 - 0.05 < y < y1 + 0.05:
                d = min(d, 0.85 * r)
                x -= (r - math.sqrt(r * r - d * d)) * smoothstep(1 - max(y0 - y, y - y1, 0.0) / 0.05)
        for hy, hz in self.arches:
            d = math.hypot(y - hy, z - hz)
            x += self.flare * smoothstep((self.r_arch + 0.052 - d) / 0.036) * smoothstep((z - 0.20) / 0.12)
        return x

    def side(self, s, off=0.0):
        """The side as a surface for `sheet`: s = -1 left, 1 right."""
        return lambda y, z: (s * (self.half(y, z) - off), y, z)

    def coat(self, y, z):
        """The paint of the side at a place."""
        return 'paint_low' if z < 0.36 or min(math.hypot(y - a, z - b) for a, b in self.arches) < self.r_arch + 0.05 else 'paint'

    def edge_rows(self):
        """Rows of points that follow the rounded edges."""
        out = []
        for top, y0, y1 in self.tops:
            for d in (0.012, 0.024, 0.040):
                out.append(lambda y, top=top, y0=y0, y1=y1, d=d: top(y) - d if y0 <= y <= y1 else None)
        return out

    def arch_points(self):
        return [p for c in self.arches for r in (0.016, 0.054) for p in arc(c, self.r_arch + r, -25, 205, 16)]

    def ribbon(self, stations, inset=0.0):
        """A surface between the sides. stations: (y, z at the edge, y, z in the middle, form) along the car; form 2 = a round
        section, 4 = flat with round shoulders. Returns (lift, [v of each station])."""
        v = [0.0]
        for a, b in zip(stations, stations[1:]):
            v.append(v[-1] + math.hypot(b[2] - a[2], b[3] - a[3]))
        c = [curve([(t, s[i]) for t, s in zip(v, stations)]) for i in range(5)]

        def lift(u, t):
            a = u / HALF
            ye, ze, yc, zc, p = (f(t) for f in c)
            g = 1 - min(abs(a), 1.0) ** p
            return a * (self.half(ye, ze) - inset), ye + (yc - ye) * g, ze + (zc - ze) * g
        return lift, v


ACROSS = (-0.70, -0.60, -0.45, -0.25, 0.0, 0.25, 0.45, 0.60, 0.70)
SIDES = ((-1, 'L'), (1, 'R'))


def frange(a, b, step):
    n = max(1, round(abs(b - a) / step))
    return [a + (b - a) * i / n for i in range(n + 1)]


def sweep(k, node, mat, path, section, **kw):
    """A bar with the section (out, z) along a path (x, y) round the car; the path runs from the right side to the left
    one, past the front or the tail. Each point of the path may have its own section as the third value."""
    rings, n = [], len(path)
    mid = Vector((sum(p[0] for p in path) / n, sum(p[1] for p in path) / n))
    for i, p in enumerate(path):
        a, b = Vector(path[max(i - 1, 0)][:2]), Vector(path[min(i + 1, n - 1)][:2])
        t = (b - a).normalized()
        m = Vector((t.y, -t.x))
        if m.dot(Vector(p[:2]) - mid) < 0:
            m = -m
        sec = p[2] if len(p) > 2 else section
        rings.append([(p[0] + m.x * d, p[1] + m.y * d, z) for d, z in sec])
    return k.loft(node, mat, rings, **kw)


def round_end(x, y0, y1, r, bow, n=4):
    """The path of a bumper from (x, y0) round the corner to the middle (0, y1) and back: `bow` = how far the middle stands out."""
    s = 1 if y1 > y0 else -1
    ye = y1 - s * bow
    half = [(x, y0), (x, (y0 + ye - s * r) / 2)] + [(x - r + r * math.cos(t), ye - s * r + s * r * math.sin(t)) for t in (math.pi / 2 * i / n for i in range(n + 1))]
    half += [(u, ye + s * bow * (1 - (u / (x - r)) ** 2)) for u in ((x - r) * 0.66, (x - r) * 0.33)]
    return half + [(0, y1)] + [(-a, b) for a, b in half[::-1]]


# ----------------------------------------------------------------------------- doors

def doors(k, S, front, rear, windows, belt, frame_mat, handle, levels, glass_off=0.008, bars=()):
    """The four doors with their panes and the frame of the body behind their gaps. `front` = the outline of the front door from
    the foot of the B pillar round the front to its top, `rear` = the rest of the opening from there round the rear. windows = the
    holes of the front and the rear door; belt(y) = the line under the windows; frame_mat = the material above it."""
    for s, side in SIDES:
        lift = S.side(s)
        whole = front + rear[1:-1]
        outs = [grow(front, -0.003), grow(rear, -0.003)]
        sheet(k, 'body', ('paint_in', 'paint_in', 'plastic'), grow(whole, 0.014), lift, (s, 0, 0), holes=[grow(o, -0.022) for o in outs],
              step=0.24, off=0.026)
        for i, (out, win) in enumerate(zip(outs, windows)):
            node = 'door_' + 'FR'[i] + side
            y0, y1 = min(p[0] for p in out), max(p[0] for p in out)
            cols = frange(y0, y1, 0.17)[1:-1]
            outer = lambda y, z: frame_mat if z > belt(y) else S.coat(y, z)
            sheet(k, node, (outer, 'paint_in', 'plastic'), out, lift, (s, 0, 0), holes=[win], cols=cols, rows=[*levels, belt, *S.edge_rows()],
                  step=0.15, thick=0.022, extra=S.arch_points(), back=lambda y, z: z > belt(y) - 0.08)
            # the trim inside: a plate, its upper roll, the arm rest with the handle, the crank, the pocket
            low = [p for p in grow(out, -0.030) if p[1] < belt(p[0]) - 0.03]
            top = [(y, belt(y) - 0.012) for y in (max(p[0] for p in low) - 0.012, min(p[0] for p in low) + 0.012)]
            sheet(k, node, ('dash', 'dash', 'dash'), low + top, lift, (-s, 0, 0), step=0.2, rows=levels, cols=frange(y0, y1, 0.25)[1:-1], off=-0.060, thick=0.036, back=lambda y, z: False)
            c = ((y0 + y1) / 2, belt((y0 + y1) / 2))
            hx = lambda y, z: S.half(y, z) - 0.060
            arm = c[0] - 0.02 - 0.06 * i
            k.box(node, 'vinyl_b', (s * (hx(arm, c[1] - 0.25) + 0.01), arm - 0.17, c[1] - 0.262), (s * (hx(arm, c[1] - 0.25) - 0.050), arm + 0.17, c[1] - 0.215), 0.014, 1)
            x = s * hx(arm, c[1] - 0.25)
            k.pipe(node, 'vinyl_b', [(x - s * 0.012, arm + 0.15, c[1] - 0.22), (x - s * 0.045, arm + 0.19, c[1] - 0.16), (x - s * 0.014, arm + 0.22, c[1] - 0.10)], 0.012, seg=6, bend=3)
            x = s * hx(arm + 0.1, c[1] - 0.08)
            k.box(node, 'chrome', (x + s * 0.004, arm + 0.06, c[1] - 0.095), (x - s * 0.010, arm + 0.14, c[1] - 0.070), 0.005, 1)
            x = s * hx(arm - 0.02, c[1] - 0.34)
            k.pipe(node, 'plastic', [(x + s * 0.01, arm - 0.02, c[1] - 0.34), (x - s * 0.030, arm - 0.02, c[1] - 0.34), (x - s * 0.034, arm - 0.11, c[1] - 0.36)], 0.008, seg=5, bend=1)
            # the pane with its rubber
            n = 2 + 2 * i + (s > 0)
            cols = frange(y0, y1, 0.25)[1:-1]
            mid = (min(p[1] for p in win) + max(p[1] for p in win)) / 2
            sheet(k, None, (None,) * 3, grow(win, 0.004), lift, (s, 0, 0), cols=cols, rows=(mid - 0.08, mid + 0.08), step=0.2, off=glass_off, glass=n)
            seal(k, node, lift, win, (s, 0, 0), 0.016, 0.005, glass_off * 0.5)
            for b in bars:
                if b[0] == i:
                    k.loft(node, 'seal', [[on(lift, [q], (s, 0, 0), d)[0] for q, d in ((b[1], 0.002), (b[2], 0.002), (b[2], 0.018), (b[1], 0.018))],
                                          [on(lift, [q], (s, 0, 0), d)[0] for q, d in ((b[4], 0.002), (b[3], 0.002), (b[3], 0.018), (b[4], 0.018))]])
            # the handle outside: a flat black grip in a shallow cup
            hy, hz, hl = handle[i]
            x = S.half(hy, hz)
            k.box(node, 'seal', (s * (x - 0.01), hy - hl / 2 + 0.01, hz - 0.030), (s * (x + 0.0015), hy + hl / 2 - 0.02, hz + 0.014), 0.001, 1)
            k.box(node, 'bumper', (s * (x - 0.004), hy - hl / 2, hz - 0.010), (s * (x + 0.016), hy + hl / 2, hz + 0.016), 0.006, 1)
            k.hinges[node] = Vector((s * (S.half(y1, 0.5) - 0.02), y1 - 0.01, min(p[1] for p in out)))


def shut(k, node, lift, line, face, w=0.005):
    """A shut line that is only drawn: a dark strip lying in the surface."""
    k.pipe(node, 'seal', on(lift, line, face, 0.0008), w / 2, seg=4, bend=1, flat=(0.0022, w / 2 * 1.414))


def strip(k, node, mat, lift, face, u0, u1, v0, v1, off=-0.007, thick=0.011, step=0.3, **kw):
    """A moulding that lies on a surface."""
    return sheet(k, node, (mat,) * 3, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], lift, face, step=step, off=off, thick=thick, **kw)


# ----------------------------------------------------------------------------- wheels, arches, floor

def wheels(k, r, width, rim, centres, kind, bare):
    """Worn tyres on steel rims; the corner `bare` has lost its trim. kind: 'plate' = the small round cap of a base model,
    'trim' = the full plastic disc with openings. Built at the left: the outside looks to -x."""
    for group in ([c for c in centres if c != bare], [bare]):
        k0 = group[0]
        c = Vector(centres[k0])
        s = -1 if c.x < 0 else 1
        ax = (s, 0, 0)
        w = width / 2
        tyre = [(rim + 0.004, -w * 0.80), (rim + 0.022, -w * 0.96), (r - 0.045, -w), (r - 0.012, -w * 0.88), (r, -w * 0.66), (r, w * 0.66), (r - 0.012, w * 0.88), (r - 0.045, w), (rim + 0.022, w * 0.96), (rim + 0.004, w * 0.80)]
        parts = [k.lathe(None, None, tyre, c, ax, 26)]
        parts[0].data.materials.append(k.material('rubber'))
        rims = []

        def rimpart(o, mat):
            o.data.materials.clear()
            o.data.materials.append(k.material(mat))
            rims.append(o)
        iron = 'iron' if k0 == bare else 'silver'
        rimpart(k.lathe(None, None, [(0, -w * 0.05), (rim - 0.014, -w * 0.05), (rim - 0.010, -w * 0.74), (rim + 0.010, -w * 0.84)], c, ax, 24, recalc=False), iron)      # seen from behind
        if sum(p.normal.x * p.area for p in rims[-1].data.polygons if abs(p.normal.x) > 0.9) * s > 0:
            rims[-1].data.flip_normals()
        dish = [(rim + 0.010, w * 0.86), (rim - 0.008, w * 0.80), (rim - 0.032, w * 0.32)]
        if k0 == bare or kind == 'plate':
            dish += [(rim * 0.66, w * 0.46), (rim * 0.56, w * 0.50), (rim * 0.40, w * 0.30), (rim * 0.20, w * 0.30), (rim * 0.18, w * 0.52), (0, w * 0.54)]
        rimpart(k.lathe(None, None, dish, c, ax, 24, recalc=False), iron)
        if sum(p.normal.x * p.area for p in rims[-1].data.polygons) * s < 0:
            rims[-1].data.flip_normals()
        M = frame(c, ax, (0, 1, 0))
        ring = lambda n, rr, a=0.0: [(rr * math.cos(2 * math.pi * i / n + a), rr * math.sin(2 * math.pi * i / n + a), 2 * math.pi * i / n + a) for i in range(n)]
        if k0 == bare or kind == 'plate':
            for u, v, a in ring(8, rim * 0.73):          # the cooling slots
                q = [M @ Vector((u + 0.019 * math.cos(t) * math.cos(a) - 0.011 * math.sin(t) * -math.sin(a) * -1, v + 0.019 * math.cos(t) * math.sin(a) + 0.011 * math.sin(t) * math.cos(a), w * 0.425)) for t in np.linspace(0, 2 * math.pi, 6, endpoint=False)]
                rimpart(k.loft(None, None, [q, [p + Vector(ax) * 0.0025 for p in q]]), 'seal')
        if k0 == bare:
            for u, v, _ in ring(4, rim * 0.30):
                rimpart(k.cyl(None, None, M @ Vector((u, v, w * 0.28)), M @ Vector((u, v, w * 0.50)), 0.011, 0.009, 6), 'rusty')
        elif kind == 'plate':
            rimpart(k.lathe(None, None, [(rim * 0.60, w * 0.47), (rim * 0.60, w * 0.56), (rim * 0.54, w * 0.66), (rim * 0.40, w * 0.70), (rim * 0.385, w * 0.665), (0, w * 0.70)], c, ax, 24), 'silver')
        else:
            rimpart(k.lathe(None, None, [(rim + 0.006, w * 0.78), (rim + 0.008, w * 0.92), (rim - 0.010, w * 0.99), (rim * 0.86, w * 0.90), (rim * 0.60, w * 0.97), (rim * 0.36, w * 1.00), (rim * 0.33, w * 0.93), (0, w * 0.96)], c, ax, 24), 'silver')
            for u, v, a in ring(7, rim * 0.73):          # the openings of the trim
                e, f = Vector((math.cos(a), math.sin(a), 0)), Vector((-math.sin(a), math.cos(a), 0))
                q = [M @ (Vector((u, v, w * 0.948 + 0.0012)) + e * p + f * t - Vector((0, 0, 0.13 * w * (1 if p < 0 else -1) * 0.2))) for p, t in ((-0.024, -0.014), (-0.030, 0), (-0.024, 0.014), (0.012, 0.030), (0.022, 0.018), (0.024, 0), (0.022, -0.018), (0.012, -0.030))]
                rimpart(k.loft(None, None, [[p - Vector(ax) * 0.012 for p in q], q]), 'seal')
        k.wheel([(n, centres[n]) for n in group], c, {'tyre': parts, 'rim': rims})


def under(k, S, r, y_ends, sill, ends, deep=0.42, pipe_x=0.33):
    """The wheel houses, the bottom plates, the silencer with its pipe, the axles. ends = (y of the corner, y of the middle, z)
    of the plates that close the bumpers from below, first the front."""
    for (hy, hz), (_, ym, z) in zip(S.arches, ends):
        for s, _ in SIDES:
            ra = S.r_arch + 0.006
            out, inn = math.asin((z - hz) / ra), math.asin((sill - hz) / ra)       # each end meets the plate behind it
            ring = [(hy + ra * math.cos(t), hz + ra * math.sin(t)) for t in (np.linspace(out, math.pi - inn, 13) if ym > 0 else np.linspace(inn, math.pi - out, 13))]
            a = [(s * (S.half(y, z) - 0.012), y, z) for y, z in ring]
            b = [(s * deep, y, z) for y, z in ring]
            k.loft('body', 'primer', [a, b], closed=False, caps=False, recalc=False)
            flip = k.parts['body'][-1]
            if sum(((Vector(p.center) - Vector((p.center.x, hy, hz))).dot(p.normal) for p in flip.data.polygons)) > 0:
                flip.data.flip_normals()
            bm = bmesh.new()
            f = bm.faces.new([bm.verts.new(p) for p in b])
            f.normal_update()
            if f.normal.x * s < 0:
                f.normal_flip()
            k.add('body', 'primer', bm, recalc=False)
            k.cyl('body', 'iron', (s * (deep - 0.05), hy, hz), (s * (abs(S.half(hy, hz)) - 0.16), hy, hz), 0.035, seg=8)
    f, b = S.arches
    ra, tail = S.r_arch, y_ends[0]
    k.box('body', 'primer', (-deep - 0.01, b[0] - 0.05, sill - 0.045), (deep + 0.01, f[0] + 0.05, sill - 0.010), 0.008, 1)
    for (hy, _), e, (_, _, z) in zip(S.arches, y_ends[::-1], ends):        # higher before and behind the axles; no view into the space above
        k.box('body', 'primer', (-deep - 0.004, hy, z - 0.030), (deep + 0.004, e, z + 0.004))
        k.box('body', 'primer', (-deep - 0.004, hy - 0.04, sill - 0.040), (deep + 0.004, hy + 0.04, z + 0.002))
    for s, _ in SIDES:
        y0, y1 = b[0] + ra * 0.93, f[0] - ra * 0.93
        k.box('body', 'primer', (s * (deep - 0.01), y0, sill - 0.030), (s * (min(S.half(y0, sill + 0.05), S.half(y1, sill + 0.05)) - 0.019), y1, sill + 0.016))
    for (hy, _), (yc, ym, z) in zip(S.arches, ends):
        x0 = [(S.half(y, z + 0.02) - 0.020, y) for y in (hy + math.copysign(ra * 0.93, ym), yc)]
        half = [*x0, (x0[1][0] * 0.66, yc + (ym - yc) * 0.7)]
        k.prism('body', 'primer', [(a, b) for a, b in half] + [(0, ym)] + [(-a, b) for a, b in half[::-1]], 'z', z, z + 0.006)
    z = sill - 0.055
    k.pipe('body', 'rusty', [(0.10, f[0] - 0.3, z), (0.08, 0.2, z), (0.10, b[0] + 0.5, z), (pipe_x - 0.05, b[0] - 0.28, z + 0.04), (pipe_x, tail + 0.10, z + 0.02), (pipe_x, tail - 0.06, z + 0.01)], 0.021, seg=6, bend=2)
    k.cyl('body', 'rusty', (pipe_x - 0.26, b[0] - 0.42, z + 0.055), (pipe_x + 0.16, b[0] - 0.42, z + 0.055), 0.072, seg=10, bevel=0.015)
    k.empties['exhaust'] = (pipe_x, tail - 0.06, z + 0.01)


# ----------------------------------------------------------------------------- the cabin

def cushion(k, mat, M, w, l, t, dip=0.022, seg=6, edge=0.055, band=None):
    """A seat cushion: w across (u), l along (v), t thick (n), rounded, hollow between its side bolsters. `band` = the cloth of its
    middle."""
    bm = bmesh.new()
    us = [-1, -0.94, -0.72, -0.48, 0.0, 0.48, 0.72, 0.94, 1]
    rows = []
    for j in range(seg + 1):
        q = -1 + 2 * j / seg
        e = 1 - abs(q) ** 7
        rows.append([bm.verts.new(M @ Vector((a * w / 2 * (1 - 0.06 * abs(q) ** 4), q * l / 2, t * (0.30 + 0.70 * (1 - abs(a) ** 9) ** 0.5 * (0.30 + 0.70 * e ** 0.5)) - dip * max(0.0, 1 - (a / 0.70) ** 2) * e))) for a in us])
    foot = [[bm.verts.new(M @ Vector((a * w / 2 * 0.95, (-1 + 2 * j / seg) * l / 2 * 0.97, 0))) for a in (-1, 1)] for j in range(seg + 1)]
    n = len(us) - 1
    for j in range(seg):
        for i in range(n):
            f = bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
            f.material_index = int(band is not None and 2 <= i <= n - 3)
        bm.faces.new((foot[j][0], rows[j][0], rows[j + 1][0], foot[j + 1][0]))
        bm.faces.new((rows[j][n], foot[j][1], foot[j + 1][1], rows[j + 1][n]))
        bm.faces.new((foot[j][1], foot[j][0], foot[j + 1][0], foot[j + 1][1]))
    bm.faces.new([foot[0][0], foot[0][1]] + rows[0][::-1])
    bm.faces.new([foot[seg][1], foot[seg][0]] + rows[seg])
    o = k.add(None, None, bm, sharp=math.radians(70))
    for m in (mat, band or mat):
        o.data.materials.append(k.material(m))
    return k.give(o, 'body')


def lean(origin, back):
    """A frame for a back rest: u across, v up the rest, n forward; `back` = degrees from upright."""
    a = math.radians(back)
    return frame(origin, (0, math.cos(a), math.sin(a)))


def seats(k, C):
    """The two front seats and the bench. C: x, front = (y, z) of the front seat point, rear = (y, z), floor."""
    fy, fz = C['front']
    ry, rz = C['rear']
    fl = C['floor']
    for s, _ in SIDES:
        x = s * C['x']
        M = frame((x, fy + 0.14, fz - 0.135), (0, -0.14, 1))
        cushion(k, 'tweed_b', M, 0.50, 0.50, 0.155, band='tweed')
        cushion(k, 'tweed_b', lean((x, fy - 0.305, fz + 0.245), 20), 0.48, 0.58, 0.15, 0.03, band='tweed')
        k.box('body', 'tweed_b', (-0.13, -0.085, -0.045), (0.13, 0.085, 0.045), 0.035, 2, M=lean((x, fy - 0.385, fz + 0.645), 14) @ Matrix.Translation((0, 0, 0.055)))
        for d in (-0.05, 0.05):
            k.cyl('body', 'chrome', (x + d, fy - 0.345, fz + 0.50), (x + d, fy - 0.365, fz + 0.60), 0.006, seg=6)
        k.box('body', 'black', (x - 0.19, fy - 0.10, fl), (x + 0.19, fy + 0.32, fz - 0.12), 0.01, 1)
    w = C['bench']
    M = frame((0, ry + 0.15, rz - 0.125), (0, -0.16, 1))
    for s in (-1, 1):
        cushion(k, 'tweed_b', M @ Matrix.Translation((s * w / 4, 0, 0)), w / 2, 0.50, 0.15, 0.028, band='tweed')
        cushion(k, 'tweed_b', lean((s * w / 4, ry - 0.215, rz + 0.20), 24), w / 2, 0.56, 0.14, 0.028, band='tweed')
    k.box('body', 'mat', (-w / 2, ry - 0.10, fl), (w / 2, ry + 0.36, rz - 0.11), 0.01, 1)
    for i, p in enumerate([(-C['x'], fy, fz), (C['x'], fy, fz), (-C['x'], ry, rz), (0, ry, rz), (C['x'], ry, rz)]):
        k.empties[f'seat_{i}'] = p
        k.empties[f'eye_{i}'] = (p[0], p[1] + (0.06 if i == 0 else 0.0 if i == 1 else 0.02), p[2] + C.get('eye', 0.62))
    for i, s, q in ((1, 1, (fy, fz)), (2, -1, (ry, rz)), (4, 1, (ry, rz))):
        k.empties[f'lean_{i}'] = (s * C['lean'], q[0] + 0.02, q[1] + C.get('eye', 0.62) + 0.06)


def steering(k, hub, tilt, r, spokes, pad, col_end):
    """The wheel (node `steering`) and its column with two stalks. tilt = degrees of the column from level."""
    a = math.radians(tilt)
    way = Vector((0, -math.cos(a), math.sin(a)))
    M = frame(hub, way)
    k.pipe('steering', 'vinyl_b', [M @ Vector((r * math.cos(t), r * math.sin(t), 0)) for t in np.linspace(0, 2 * math.pi, 26, endpoint=False)], 0.0135, seg=6, bend=1, closed=True)
    for t, w in spokes:
        t = math.radians(t)
        e, f = Vector((math.cos(t), math.sin(t), 0)), Vector((-math.sin(t), math.cos(t), 0))
        k.loft('steering', 'plastic', [[M @ (e * d + f * (g * b) + Vector((0, 0, h + q))) for g, q in ((-1, -0.006), (1, -0.006), (1, 0.005), (-1, 0.005))] for d, b, h in ((0.03, w * 1.5, -0.022), (r * 0.6, w, -0.014), (r - 0.006, w * 1.1, 0.0))])
    k.prism('steering', 'vinyl_b', round_poly(pad, 0.018, 3), 'z', -0.045, 0.014, 0.010, 2, M=M)
    k.cyl('steering', 'plastic', M @ Vector((0, 0, -0.085)), M @ Vector((0, 0, -0.04)), 0.036, seg=12)
    k.origin['steering'], k.axis['steering'] = Vector(hub), way
    k.cyl('body', 'dash', Vector(hub) - way * 0.075, Vector(hub) - way * col_end, 0.048, 0.055, 10, 0.008)
    for s in (-1, 1):
        k.pipe('body', 'plastic', [M @ Vector((s * 0.04, 0, -0.10)), M @ Vector((s * 0.11, 0.012, -0.085)), M @ Vector((s * 0.175, 0.02, -0.07))], 0.007, seg=6, bend=2)


def instruments(k, at, tilt, apart, r, speed, tach, small):
    """The two large dials before the driver, the fuel and the water dials."""
    a = math.radians(tilt)
    M = frame(at, (0, -math.cos(a), math.sin(a)))
    T = lambda u, v, n=0.0: M @ Matrix.Translation((u, v, n))
    k.dial(T(-apart, 0), r, 0, hi=speed, step=20, minor=2, sweep=(-2.2, 2.2), unit='km/h', needle='needle_speed', bezel=None)
    k.dial(T(apart, 0), r, 1, hi=tach, step=1000, minor=2, sweep=(-2.2, 2.2), red=(tach * 0.86, tach), unit='x1000', needle='needle_tach', bezel=None, divide=1000)
    for i, (u, v, title, still) in enumerate(small):
        k.dial(T(u, v, 0.001), r * 0.36, 2 + i, title, hi=1, step=0.5, minor=2, sweep=(-1.0, 1.0), still=still, bezel=None, numbers=False)
    return M


def small_things(k, C):
    """The gear lever, the hand brake, the pedals, the inner mirror, the sun visors, the belts."""
    gy, gz = C['gear']
    k.cyl('body', 'vinyl_b', (0, gy, gz - 0.02), (0, gy, gz + 0.07), 0.055, 0.018, 10)
    k.pipe('body', 'chrome', [(0, gy, gz + 0.05), (0, gy - 0.02, gz + 0.16)], 0.006, seg=6, bend=1)
    k.lathe('body', 'vinyl_b', [(0, -0.012), (0.014, -0.010), (0.022, 0.012), (0.022, 0.028), (0.014, 0.040), (0, 0.043)], (0, gy - 0.02, gz + 0.16), (0, -0.12, 1), 8)
    k.pipe('body', 'plastic', [(0.0, gy - 0.50, gz + 0.0), (0.0, gy - 0.36, gz + 0.055), (0.0, gy - 0.22, gz + 0.065)], 0.014, seg=6, bend=2)
    px, py, pz = C['pedals']
    for d, w in ((-0.12, 0.045), (0.0, 0.045), (0.12, 0.030)):
        k.box('body', 'rubber', (px + d - w, py - 0.01, pz - 0.035), (px + d + w, py + 0.01, pz + 0.035), 0.004, 1)
        k.pipe('body', 'black', [(px + d, py + 0.012, pz), (px + d, py + 0.07, pz + 0.16)], 0.008, seg=5, bend=1)
    my, mz = C['mirror']
    k.box('body', 'plastic', (-0.115, my - 0.012, mz - 0.032), (0.115, my + 0.014, mz + 0.032), 0.011, 2)
    k.box('body', 'mirror', (-0.106, my - 0.0135, mz - 0.025), (0.106, my - 0.009, mz + 0.025), 0.001, 1)
    k.pipe('body', 'plastic', [(0, my + 0.012, mz), (0, my + 0.05, mz + 0.045)], 0.008, seg=6, bend=1)


def outer_mirror(k, S, y, z, size):
    for s, side in SIDES:
        x = S.half(y, z)
        w, d, h = size
        node = f'door_F{side}'
        k.prism(node, 'bumper', [(y + 0.03, z - 0.04), (y + 0.085, z - 0.045), (y + 0.02, z + 0.045), (y - 0.015, z + 0.02)], 'x', s * (x - 0.03), s * (x + 0.035), 0.008, 1)
        k.prism(node, 'bumper', round_poly([(s * (x + 0.025), y - d * 0.3), (s * (x + w), y - d * 0.45), (s * (x + w * 0.98), y + d * 0.1), (s * (x + w * 0.6), y + d * 0.55), (s * (x + 0.03), y + d * 0.55)][::s], 0.02, 2), 'z', z - 0.01, z - 0.01 + h, 0.014, 1)
        k.prism(node, 'mirror', [(s * (x + 0.040), y - d * 0.318), (s * (x + w - 0.014), y - d * 0.440), (s * (x + w - 0.014), y - d * 0.40), (s * (x + 0.040), y - d * 0.28)], 'z', z + 0.004, z - 0.024 + h)


def wipers(k, lift, arms, face=(0, 0.5, 1)):
    """Arms and blades lying on a pane. arms: (u, v of the spindle, u, v of the far end, half length of the blade)."""
    for u0, v0, u1, v1, l in arms:
        a, m, b = on(lift, [(u0, v0), ((u0 + u1) / 2, (v0 + v1) / 2), (u1, v1)], face, -0.018)
        k.pipe('body', 'plastic', [a, m, b], 0.006, seg=5, bend=2)
        d = Vector((u1 - u0, v1 - v0)).normalized()
        k.pipe('body', 'rubber', on(lift, [(u1 + d.x * t * l, v1 + d.y * t * l) for t in (-1, -0.33, 0.33, 1)], face, -0.009), 0.006, seg=4, bend=1)


def number_plate(k, x, y, z, face, w=0.52, h=0.112, tilt=0.0):
    """An empty white plate with a dark edge: no number of a real car."""
    M = frame((x, y, z), (0, face * math.cos(tilt), math.sin(tilt)))
    k.box('body', 'seal', (-w / 2 - 0.004, -h / 2 - 0.004, -0.008), (w / 2 + 0.004, h / 2 + 0.004, 0.0), 0.002, 1, M=M)
    k.box('body', 'plate', (-w / 2, -h / 2, -0.002), (w / 2, h / 2, 0.0025), 0.001, 1, M=M)


def soft(line, r=0.06, n=3):
    """An open line with rounded corners."""
    return round_poly(line, [0.0] + [r] * (len(line) - 2) + [0.0], n)


def dashboard(k, S, C):
    """The dashboard with the hood of the instruments, the vents, the radio, the heater, the glove box, the tunnel. C: x = the
    driver, y, z = the front edge of the dash and its top, glass = [(x, y)] the edge of the windscreen on the right, floor."""
    x0, y, z, fl = -C['x'], C['y'], C['z'], C['floor']
    w = C['width']
    k.prism('body', 'dash', [(y + 0.26, z - 0.33), (y + 0.26, z - 0.012), (y + 0.03, z), (y, z - 0.02), (y - 0.008, z - 0.10), (y + 0.035, z - 0.14), (y + 0.05, z - 0.33)], 'x', -w, w, 0.012, 2)
    k.prism('body', 'dash', [(-a, b) for a, b in C['glass'][::-1] if a > 0] + C['glass'] + [(w - 0.01, y + 0.20), (-w + 0.01, y + 0.20)], 'z', z - 0.035, z - 0.014, 0.004, 1)
    b = [(y - 0.042, z - 0.115), (y - 0.011, z + 0.030), (y - 0.090, z + 0.040), (y - 0.086, z + 0.056), (y + 0.04, z + 0.064), (y + 0.19, z - 0.005), (y + 0.19, z - 0.115)]
    k.prism('body', 'dash', b, 'x', x0 - 0.205, x0 + 0.205, 0.008, 2)
    for s in (-1, 1):
        k.prism('body', 'dash', [(y - 0.040, z - 0.115), (y - 0.006, z + 0.03), (y - 0.083, z + 0.045), (y - 0.068, z - 0.06)], 'x', x0 + s * 0.190, x0 + s * 0.205, 0.003, 1)
    face = (x0, y - 0.0270, z - 0.040)
    # the middle: two vents, the radio with its tape slot, the heater with its knobs, the ash tray
    k.prism('body', 'dash', [(y + 0.20, z - 0.01), (y + 0.01, z + 0.006), (y - 0.022, z - 0.015), (y + 0.005, z - 0.30), (y - 0.06, z - 0.42), (y - 0.06, fl), (y + 0.20, fl)], 'x', -0.135, 0.135, 0.010, 2)
    M = frame((0, y - 0.0220, z - 0.015), (0, -1, 0.095))
    for s in (-1, 1):
        k.box('body', 'seal', (s * 0.012, -0.058, -0.004), (s * 0.118, -0.008, 0.002), 0.002, 1, M=M)
        for i in range(4):
            k.box('body', 'plastic', (s * 0.014, -0.0525 + i * 0.0125, 0.0), (s * 0.116, -0.0480 + i * 0.0125, 0.006), M=M)
    k.box('body', 'seal', (-0.095, -0.125, -0.004), (0.095, -0.072, 0.004), 0.003, 1, M=M)
    k.box('body', 'plastic', (-0.060, -0.098, 0.0), (0.060, -0.078, 0.007), 0.002, 1, M=M)
    for s in (-1, 1):
        k.cyl('body', 'silver', M @ Vector((s * 0.078, -0.105, 0.0)), M @ Vector((s * 0.078, -0.105, 0.016)), 0.010, 0.009, 10)
    for i in (-1, 0, 1):
        k.cyl('body', 'plastic', M @ Vector((i * 0.072, -0.170, -0.004)), M @ Vector((i * 0.072, -0.170, 0.014)), 0.023, 0.019, 12)
        k.box('body', 'plate', (i * 0.072 - 0.0015, -0.168, 0.010), (i * 0.072 + 0.0015, -0.152, 0.0152), M=M)
    k.box('body', 'plastic', (-0.090, -0.270, -0.004), (0.090, -0.215, 0.006), 0.004, 1, M=M)
    # the sides: round the outer vents, switches, the lid of the glove box
    for s in (-1, 1):
        k.box('body', 'seal', (s * (w - 0.130), y - 0.0120, z - 0.085), (s * (w - 0.030), y + 0.01, z - 0.035), 0.002, 1)
        for i in range(3):
            k.box('body', 'plastic', (s * (w - 0.128), y - 0.016, z - 0.078 + i * 0.015), (s * (w - 0.032), y + 0.002, z - 0.072 + i * 0.015))
    k.prism('body', 'dash', [(y + 0.022, z - 0.145), (y + 0.045, z - 0.30), (y + 0.06, z - 0.30), (y + 0.05, z - 0.145)], 'x', 0.17, w - 0.05, 0.006, 1)
    k.box('body', 'plastic', (0.36, y + 0.014, z - 0.175), (0.44, y + 0.04, z - 0.160), 0.003, 1)
    for i in range(3):
        k.box('body', 'plastic', (-0.175 - i * 0.0, y - 0.013, z - 0.10 + i * 0.030), (-0.140, y + 0.01, z - 0.076 + i * 0.030), 0.003, 1)
    # the tunnel between the seats
    k.prism('body', 'mat', round_poly([(-0.125, fl - 0.01), (0.125, fl - 0.01), (0.095, fl + 0.145), (-0.095, fl + 0.145)], [0, 0, 0.03, 0.03], 2), 'y', C['tunnel'], y + 0.1)
    k.box('body', 'plastic', (-0.085, -0.02, fl + 0.13), (0.085, y - 0.04, fl + 0.160), 0.010, 2)
    return face


def cabin(k, S, C):
    """Floor, walls and the shelf behind the bench: no place inside from where the road is seen through a hole."""
    fl, yf, yb = C['floor'], C['fire'], C['back']
    k.box('body', 'mat', (-0.72, yb, fl - 0.028), (0.72, yf, fl))
    k.box('body', 'mat', (-C['fire_w'], yf, fl - 0.05), (C['fire_w'], yf + 0.03, C['fire_z']))
    k.prism('body', 'mat', [(yf - 0.20, fl), (yf + 0.01, fl + 0.19), (yf + 0.01, fl)], 'x', -0.70, 0.70)
    k.box('body', 'lining', (-C['fire_w'] + 0.06, yb - 0.03, fl - 0.05), (C['fire_w'] - 0.06, yb, C['shelf'][0][2]))
    for s, _ in SIDES:
        k.box('body', 'mat', (s * 0.69, C['sill'][0], fl - 0.02), (s * (S.half(0, 0.33) - 0.045), C['sill'][1], C['sill'][2]), 0.012, 1)
        x = s * (S.half(yb + 0.15, 0.8) - 0.05)
        k.box('body', 'vinyl_b', (s * (C['bench'] / 2 - 0.03), yb - 0.02, fl), (x, C['rear_wall'], C['shelf'][0][2] + 0.005), 0.015, 1)
    z = C['shelf'][0][2]
    half = [(p[0], p[1]) for p in C['shelf']]
    k.prism('body', 'mat', [(-a, b) for a, b in half] + half[::-1], 'z', z - 0.014, z + 0.002)


def shell(k, S, side, ribbons, windows, floor):
    """The closed shell for the bullets: coarse plates, the windows open. ribbons: (lift, outline, holes, face)."""
    for s, _ in SIDES:
        sheet(k, 'shell', (None,) * 3, side, S.side(s), (s, 0, 0), holes=windows, step=0.36, cols=frange(-2.0, 1.8, 0.38), rows=(0.55, 0.92, 1.1), thick=0.03)
    for lift, outline, holes, face in ribbons:
        sheet(k, 'shell', (None,) * 3, outline, lift, face, holes=holes, step=0.34, cols=(-0.45, 0, 0.45), rows=frange(0, max(v for _, v in outline), 0.3), thick=0.03)
    k.shells.append(k.box(None, None, *floor))


# ----------------------------------------------------------------------------- the Audi 80 B3

HUB_F, HUB_R, TYRE = (1.273, 0.300), (-1.273, 0.300), 0.300
FENDER = [(1.930, 0.712), (1.900, 0.738), (1.800, 0.800), (1.600, 0.865), (1.300, 0.912), (1.000, 0.938), (0.860, 0.945)]
ROOF = [(0.234, 1.315), (0.100, 1.328), (-0.150, 1.340), (-0.450, 1.342), (-0.800, 1.333), (-1.000, 1.318), (-1.060, 1.310)]
BOOT = [(-1.700, 0.973), (-1.900, 0.971), (-2.080, 0.964), (-2.125, 0.948), (-2.150, 0.915)]
LAMP_F, LAMP_R = (0.566, 0.706), (0.652, 0.838)            # the bands of the lamps: z


def build(Kit):
    k = Kit('audi80', coat='2c3b55', mud=0.42, seed=5)
    lamp_glass(k)
    S = Shape(wide=[(2.00, 0.700), (1.93, 0.745), (1.85, 0.775), (1.70, 0.800), (1.27, 0.824), (0.80, 0.834), (0.0, 0.839), (-0.8, 0.837), (-1.27, 0.826), (-1.80, 0.800), (-2.08, 0.775), (-2.17, 0.755), (-2.25, 0.72)],
              lean=[(0.18, 0.062), (0.30, 0.022), (0.42, 0.004), (0.55, 0.0), (0.70, 0.008), (0.85, 0.028), (0.95, 0.052), (1.05, 0.098), (1.15, 0.148), (1.25, 0.204), (1.33, 0.258), (1.40, 0.31)],
              fender=FENDER, roof=ROOF, tail=BOOT, arches=[HUB_F, HUB_R], r_arch=0.330, flare=0.010)
    belt = curve([(0.75, 0.930), (-0.24, 0.948), (-1.10, 0.972)])
    levels = [0.36, 0.44, 0.535, 0.62, 0.70, 0.78, 0.86, 1.04, 1.13, 1.22]

    # ---- the outlines of the side (y, z)
    front = soft([(-0.219, 0.318), (0.800, 0.318), (0.838, 0.370), (0.842, 0.550), (0.828, 0.720), (0.790, 0.850), (0.728, 0.955), (0.470, 1.121), (0.205, 1.290), (0.080, 1.311), (-0.100, 1.318), (-0.270, 1.320)], 0.05)
    rear = soft([(-0.270, 1.320), (-0.600, 1.317), (-0.870, 1.304), (-0.915, 1.270), (-1.030, 1.075), (-1.100, 0.950), (-1.136, 0.860), (-1.138, 0.720), (-1.080, 0.640), (-0.985, 0.535), (-0.925, 0.420), (-0.895, 0.318), (-0.219, 0.318)], 0.05)
    opening = front + rear[1:-1]
    win_f = round_poly([(-0.262, 0.960), (0.648, 0.944), (0.165, 1.262), (0.060, 1.283), (-0.302, 1.291)], [0.02, 0.014, 0.05, 0.05, 0.02], 3)
    win_r = round_poly([(-1.040, 0.987), (-0.325, 0.962), (-0.364, 1.291), (-0.850, 1.277), (-0.884, 1.252)], [0.02, 0.02, 0.02, 0.03, 0.03], 3)
    quarter = round_poly([(-1.455, 1.003), (-1.112, 0.992), (-0.958, 1.252)], [0.014, 0.02, 0.014], 3)
    c_line = [(-1.060, 1.310), (-1.350, 1.155), (-1.620, 0.985)]
    side = [(-2.170, 0.330)] + arc(HUB_R, 0.330, 174.8, -7, 22) + arc(HUB_F, 0.330, 187, -5, 22) + \
        [(1.900, 0.272), (1.945, 0.500), (1.945, LAMP_F[0]), (1.866, LAMP_F[0]), (1.866, LAMP_F[1]), (1.928, LAMP_F[1])] + FENDER[1:] + \
        [(0.800, 0.955), (0.578, 1.096)] + ROOF + c_line[1:] + BOOT + \
        [(-2.184, LAMP_R[1]), (-1.980, LAMP_R[1]), (-1.980, LAMP_R[0]), (-2.205, LAMP_R[0]), (-2.200, 0.580)]
    for s, name in SIDES:
        out = (s, 0, 0)
        L = S.side(s)
        sheet(k, 'body', (S.coat, 'paint_in', 'lining'), side, L, out, holes=[opening, quarter], cols=frange(-2.1, 1.85, 0.16), rows=[*levels, 0.95, *S.edge_rows()],
              step=0.15, thick=0.022, extra=S.arch_points(), back=lambda y, z: z > 0.90 and -1.75 < y < 0.80)
        sheet(k, None, (None,) * 3, grow(quarter, 0.004), L, out, step=0.2, off=0.005, glass=1)
        seal(k, 'body', L, quarter, out, 0.020, 0.005, 0.002, mat='gloss')
        # the lamps that run round the corners, and the dark behind them
        lens(k, 'lamp_front', 1, [(1.870, 0.571), (1.9430, 0.571), (1.9265, 0.702), (1.870, 0.702)], L, out, step=0.06, off=-0.001, thick=0.01)
        lens(k, 'lamp_rear', 1, [(-2.203, 0.657), (-1.985, 0.657), (-1.985, 0.834), (-2.185, 0.834)], L, out, step=0.08, off=-0.002, thick=0.01)
        for y0, y1, z0, z1 in ((1.80, 1.93, 0.54, 0.72), (-2.18, -1.95, 0.63, 0.86)):
            sheet(k, 'body', ('seal',) * 3, rect(y0, y1, z0, z1), L, out, step=0.1, off=0.030)
        # the strip along the doors, the black sill
        for node, y0, y1, e in (('body', 0.852, 0.975, 0.0), (f'door_F{name}', -0.212, 0.834, 0.0), (f'door_R{name}', -0.935, -0.227, -0.032)):
            sheet(k, node, ('bumper',) * 3, [(y0 - (-0.018 if e else 0), 0.462), (y1 + (0.018 if node == 'body' else 0), 0.462), (y1, 0.534), (y0 + e, 0.534)], L, out, step=0.3, off=-0.0075, thick=0.012)
        sheet(k, 'body', ('bumper',) * 3, [(-0.930, 0.200), (0.930, 0.200), (0.945, 0.314), (-0.945, 0.314)], L, out, step=0.3, rows=(0.25,), off=-0.006, thick=0.024)
        # the black drip moulding of the roof
        k.pipe('body', 'gloss', [(p[0], p[1], p[2] + 0.001) for p in on(L, [(0.72, 1.006), (0.578, 1.096), *ROOF, *c_line[1:]], out, 0.0)], 0.006, seg=4, bend=1)
    doors(k, S, front, rear, (win_f, win_r), belt, 'gloss', [(-0.095, 0.832, 0.165), (-0.955, 0.848, 0.160)], levels, glass_off=0.005)
    shut(k, 'body', S.side(1), rect(-1.72, -1.535, 0.758, 0.905, 0.03) + [(-1.69, 0.758)], (1, 0, 0), 0.004)

    # ---- the ribbons
    up = (0, 0, 1)
    full = lambda v, a=0.0, b=None, e=HALF: rect(-e, e, a, v[-1] if b is None else b)
    bonnet, vb = S.ribbon([(1.928, 0.712, 1.985, 0.728, 3.2), (1.900, 0.738, 1.962, 0.762, 3.2), (1.800, 0.800, 1.870, 0.824, 3.0), (1.600, 0.865, 1.665, 0.894, 3.0), (1.300, 0.912, 1.360, 0.945, 3.0),
                           (1.000, 0.938, 1.160, 0.972, 3.0), (0.860, 0.945, 1.100, 0.979, 3.0)], 0.005)
    sheet(k, 'body', ('paint', 'paint_in', 'primer'), full(vb), bonnet, up, cols=ACROSS, rows=[0.02, 0.045, 0.09, *frange(0.15, vb[-1], 0.13)[:-1]], step=0.13, thick=0.018, back=lambda u, v: False)
    cowl, vc = S.ribbon([(0.920, 0.908, 1.170, 0.938, 3.0), (0.866, 0.926, 1.110, 0.956, 3.0), (0.795, 0.944, 1.015, 0.976, 2.6)], 0.008)
    sheet(k, 'body', ('plastic',) * 3, full(vc), cowl, up, cols=ACROSS, step=0.13, thick=0.012, back=lambda u, v: False)
    screen, vs = S.ribbon([(0.800, 0.955, 1.020, 0.985, 2.2), (0.578, 1.096, 0.735, 1.143, 2.2), (0.234, 1.315, 0.300, 1.348, 2.4)])
    ahead = (0, 0.7, 0.7)
    sheet(k, None, (None,) * 3, rect(-0.738, 0.738, 0.006, vs[-1] - 0.008), screen, ahead, cols=ACROSS[::2], rows=frange(0, vs[-1], 0.17)[1:-1], step=0.19, off=0.006, glass=0)
    seal(k, 'body', screen, rect(-0.738, 0.738, 0.008, vs[-1] - 0.010, 0.03), ahead, 0.030, 0.005, 0.003, mat='gloss', step=0.19)
    roof, vr = S.ribbon([(0.234, 1.315, 0.300, 1.348, 2.4), (0.100, 1.328, 0.120, 1.374, 2.5), (-0.150, 1.340, -0.150, 1.392, 2.6), (-0.450, 1.342, -0.420, 1.397, 2.6), (-0.800, 1.333, -0.780, 1.386, 2.6),
                         (-1.000, 1.318, -1.030, 1.355, 2.6), (-1.060, 1.310, -1.110, 1.333, 2.6)])
    sheet(k, 'body', ('paint', 'paint_in', 'lining'), full(vr), roof, up, cols=ACROSS, rows=frange(0, vr[-1], 0.14)[1:-1], step=0.14, thick=0.025)
    back, vg = S.ribbon([(-1.060, 1.310, -1.110, 1.333, 2.4), (-1.350, 1.155, -1.450, 1.176, 2.4), (-1.620, 0.985, -1.790, 1.000, 2.4)])
    behind = (0, -0.7, 0.7)
    sheet(k, None, (None,) * 3, rect(-0.738, 0.738, 0.008, vg[-1] - 0.006), back, behind, cols=ACROSS[::2], rows=frange(0, vg[-1], 0.17)[1:-1], step=0.19, off=0.005, glass=1)
    seal(k, 'body', back, rect(-0.738, 0.738, 0.010, vg[-1] - 0.008, 0.03), behind, 0.034, 0.005, 0.002, mat='gloss', step=0.19)
    lid, vl = S.ribbon([(-1.621, 0.9835, -1.7925, 0.9985, 2.6), (-1.700, 0.973, -1.860, 0.994, 3.2), (-1.900, 0.971, -2.020, 0.990, 3.4), (-2.080, 0.964, -2.175, 0.981, 3.8), (-2.125, 0.948, -2.222, 0.962, 4.0), (-2.150, 0.915, -2.238, 0.938, 4.0)], 0.005)
    sheet(k, 'body', ('paint', 'paint_in', 'primer'), full(vl), lid, up, cols=ACROSS, rows=[*frange(0.06, vl[-1] - 0.07, 0.12), vl[-1] - 0.045, vl[-1] - 0.025], step=0.13, thick=0.016, back=lambda u, v: False)
    tail, vt = S.ribbon([(-2.150, 0.915, -2.238, 0.938, 4.0), (-2.184, 0.838, -2.268, 0.838, 4.0), (-2.205, 0.652, -2.282, 0.652, 4.0), (-2.200, 0.580, -2.275, 0.580, 4.0), (-2.170, 0.330, -2.210, 0.330, 4.0)])
    rearward = (0, -1, 0)
    a, b, e, w = vt[1], vt[2], HALF, 0.298
    sheet(k, 'body', ('paint', 'paint_in', 'primer'), [(-e, 0), (e, 0), (e, a), (w, a), (w, b), (e, b), (e, vt[-1]), (-e, vt[-1]), (-e, b), (-w, b), (-w, a), (-e, a)], tail, rearward,
          cols=ACROSS, rows=(0.05, a + 0.09, b + 0.05, b + 0.15), step=0.13, thick=0.016, back=lambda u, v: False)
    sheet(k, 'body', ('seal',) * 3, rect(-0.74, 0.74, a - 0.03, b + 0.03), tail, rearward, cols=ACROSS, step=0.14, off=0.030)
    for s in (-1, 1):
        for cell, u0, u1 in ((0, 0.303, 0.378), (2, 0.381, 0.566), (2, 0.574, 0.655), (1, 0.658, 0.748)):
            lens(k, 'lamp_rear', cell, rect(*sorted((s * u0, s * u1)), a + 0.005, b - 0.005), tail, rearward, step=0.1, off=-0.002, thick=0.01)
        shut(k, 'body', tail, [(s * 0.570, 0.002), (s * 0.570, a * 0.5), (s * 0.570, a)], rearward)
        shut(k, 'body', tail, [(s * 0.570, b), (s * 0.570, b + 0.045)], rearward)
    shut(k, 'body', tail, [(u, b + 0.045) for u in frange(-0.570, 0.570, 0.15)], rearward)
    k.box('body', 'bumper', (-0.22, -2.300, 0.842), (0.22, -2.262, 0.858), 0.005, 1)
    nose, vn = S.ribbon([(1.928, 0.708, 1.985, 0.724, 3.5), (1.945, 0.562, 2.015, 0.562, 3.5), (1.945, 0.500, 2.015, 0.500, 3.5), (1.900, 0.272, 1.965, 0.272, 3.5)])
    fore = (0, 1, 0)
    sheet(k, 'body', ('paint', 'paint_in', 'primer'), full(vn, vn[1]), nose, fore, cols=ACROSS, rows=(vn[1] + 0.03,), step=0.13, thick=0.016, back=lambda u, v: False)
    sheet(k, 'body', ('seal',) * 3, rect(-0.74, 0.74, -0.0, vn[1] + 0.03), nose, fore, cols=ACROSS, step=0.14, off=0.019)
    a, b = 0.006, vn[1] - 0.004
    for s in (-1, 1):
        lens(k, 'lamp_front', 0, rect(*sorted((s * 0.342, s * 0.618)), a, b), nose, fore, cols=(s * 0.45, s * 0.53), step=0.07, off=-0.001, thick=0.01)
        lens(k, 'lamp_front', 1, rect(*sorted((s * 0.624, s * 0.748)), a, b), nose, fore, step=0.05, off=-0.001, thick=0.01)
    for i in range(7):
        v = a + 0.004 + i * (b - a - 0.008) / 6
        strip(k, 'body', 'bumper' if i in (0, 6) else 'plastic', nose, fore, -0.334, 0.334, v - 0.0045, v + 0.0045, off=-0.001 if i in (0, 6) else 0.004, thick=0.016, step=0.12)
    for u in (-0.331, 0.331):
        strip(k, 'body', 'bumper', nose, fore, u - 0.005, u + 0.005, a, b, off=-0.002, thick=0.02)

    # ---- bumpers, plates, the small things outside
    sec = [(-0.03, 0.240), (0.030, 0.238), (0.050, 0.285), (0.060, 0.390), (0.061, 0.468), (0.050, 0.474), (0.048, 0.508), (0.034, 0.534), (-0.03, 0.540)]
    sweep(k, 'body', 'bumper', round_end(0.785, 1.612, 2.017, 0.13, 0.065), sec)
    strip(k, 'body', 'seal', lambda u, v: (u, 2.0782 - 0.065 * (u / 0.615) ** 2, v), fore, -0.36, 0.36, 0.318, 0.352, off=-0.001, thick=0.004, step=0.18)
    sec = [(-0.03, 0.322), (0.028, 0.318), (0.046, 0.350), (0.058, 0.450), (0.060, 0.530), (0.048, 0.537), (0.046, 0.572), (0.032, 0.596), (-0.03, 0.602)]
    sweep(k, 'body', 'bumper', round_end(0.787, -1.612, -2.255, 0.105, 0.060), sec)
    number_plate(k, 0, 2.0800, 0.420, 1)
    number_plate(k, 0, -2.2790, 0.742, -1)
    outer_mirror(k, S, 0.600, 0.965, (0.175, 0.095, 0.110))
    wipers(k, screen, [(-0.30, 0.02, 0.06, 0.13, 0.24), (0.28, 0.02, 0.50, 0.15, 0.22)], ahead)
    wheels(k, TYRE, 0.175, 0.178, {'FL': (-0.7055, *HUB_F), 'FR': (0.7055, *HUB_F), 'RL': (-0.715, *HUB_R), 'RR': (0.715, *HUB_R)}, 'trim', 'FR')
    under(k, S, TYRE, (-2.06, 1.92), 0.250, ((1.890, 1.962, 0.276), (-2.160, -2.208, 0.334)), pipe_x=-0.30)

    # ---- the cabin
    C = dict(x=0.36, floor=0.265, front=(-0.120, 0.505), rear=(-0.900, 0.530), bench=1.30, lean=0.93, y=0.535, z=0.905, width=0.715, glass=[(0.69, 0.790), (0.55, 0.920), (0.30, 0.985), (0.0, 1.002)], tunnel=-0.72,
             fire=0.900, fire_w=0.740, fire_z=0.925, back=-1.240, shelf=[(0.700, -1.120, 0.955), (0.690, -1.560, 0.955), (0.450, -1.690, 0.955), (0.0, -1.750, 0.955)], sill=(-0.88, 0.82, 0.330), rear_wall=-1.140,
             gear=(0.22, 0.425), pedals=(-0.36, 0.74, 0.40), mirror=(0.265, 1.250))
    cabin(k, S, C)
    face = dashboard(k, S, C)
    instruments(k, face, 12, 0.086, 0.056, 220, 7000, [(0.0, 0.030, 'FUEL', 0.35), (0.0, -0.030, 'TEMP', 0.5)])
    seats(k, C)
    steering(k, (-0.36, 0.345, 0.885), 24, 0.190, [(8, 0.022), (172, 0.022), (232, 0.018), (308, 0.018)], [(-0.075, -0.060), (0.075, -0.060), (0.085, 0.045), (-0.085, 0.045)], 0.28)
    small_things(k, C)

    # ---- places and the shell
    k.empties.update(exit_L=(-1.30, -0.25, 0.05), exit_R=(1.30, -0.25, 0.05), light_front=(0, 9.0, 1.0), engine=(0, 1.55, 0.72), fuel=(0.10, -1.30, 0.38))
    coarse = [(-2.17, 0.33), (-1.60, 0.33), (-1.53, 0.52), (-1.27, 0.63), (-1.02, 0.52), (-0.94, 0.26), (0.94, 0.26), (1.02, 0.52), (1.27, 0.63), (1.53, 0.52), (1.60, 0.28), (1.90, 0.28), (1.94, 0.56), (1.92, 0.71), (1.70, 0.835), (1.30, 0.910), (0.86, 0.943), (0.80, 0.955),
              (0.234, 1.313), (-0.45, 1.340), (-1.06, 1.308), (-1.62, 0.983), (-1.90, 0.963), (-2.14, 0.915), (-2.20, 0.60)]
    thin = lambda p: [p[i] for i in range(0, len(p), 2)]
    shell(k, S, coarse, [(bonnet, full(vb), (), up), (roof, full(vr), (), up), (lid, full(vl), (), up), (tail, full(vt), (), rearward), (nose, full(vn), (), fore)], [thin(win_f), thin(win_r), thin(quarter)],
          ((-0.74, -2.10, 0.21), (0.74, 1.85, 0.25)))
    return k
