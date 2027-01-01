"""The skin of a car body from its outlines (Delaunay, lifted by a function). All else of a vehicle: fleet_kit.py.

Frame as fleet_kit: metres, forward +Y, up +Z, right +X. Every function returns a bmesh (give it to Kit.add with
recalc=False) or points; nothing here knows materials or nodes.

    sh = Shell(top_edge, front_edge, rear_edge, bottom, side, top_mid, front_mid, rear_mid, step=.1)
        *_edge     [(y, z, radius), ...] in the side view, as if the edge were sharp (x comes from `side`); the skin is rounded there.
                   top_edge: bonnet corner -> A pillar -> roof rail -> C pillar -> boot corner, y goes down all the way;
                   front_edge, rear_edge: from that same corner down to the lower edge.
        bottom     [(y, z), ...] the lower edge of the side from the rear to the front, with the wheel arches
        side       x = side(y, z), numpy arrays (see `table`)
        top_mid    [(y, z), ...] the profile at x = 0 (bonnet, windscreen, roof, rear window, boot)
        front_mid, rear_mid   [(z, y), ...] the profile of the nose and the tail at x = 0
        crown=(top, front, rear)   how flat the middle is (the power over the half width, 2 = an arc)
        bulge=f(x, y)              what the top has over this (a raised bonnet), m
    sh.side (u, v = y, z), sh.top (x, y), sh.front (x, z), sh.rear (x, z) are Charts; the left side = the right one with mirror=True.

    sk = chart.cut({'door': poly, 'gap': ..., 'glass': ...}, lines=[...])   the later names win; what is in none is 'body'
    chart.sheet(sk, 'body', mirror=False)                          only the outer skin
    chart.solid(sk, 'door', t=.03, where=f(points), mirror=False)  (outer skin, inner skin with the turned-in edges)
    chart.band(poly, [(out, lift), ...], closed=True, mirror=False)   strips along a line: trims, rebates, lips (flat_ends: a rib that runs out into the skin); `out` from the line to
                   the outside (to the right of the way for an open line), `lift` from the skin to the outside; list them from out to in
    chart.pane(poly, inset, mirror=False)                          a grid of glass behind the skin
    chart.edge(u, v)                                               the nearest corner of the outline: the end of a line of `cut`
    chart.at(u, v, lift=0)                                         a point of the skin (Vector)
    sh.ray(windows, t)                                             the closed shell: {'side': [polys], 'left': [polys], 'top': [...], ...}
    rpoly(points, radii), offset(poly, d), resample(poly, step), curve(points), table(ys, zs, xs), mirror_poly(poly)
"""
import bmesh, math
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

K = 1 - math.sqrt(0.5)          # the middle of a rounded right-angled edge lies K * radius inside both faces


# ----------------------------------------------------------------------------- lines

def curve(points):
    """A smooth function through (x, y) points that does not overshoot (Fritsch-Carlson)."""
    p = np.array(sorted(points), float)
    x, y = p[:, 0], p[:, 1]
    h, d = np.diff(x), np.diff(y) / np.diff(x)
    m = np.zeros(len(x))
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(x) - 1):
        if d[i - 1] * d[i] > 0:
            a, b = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (a + b) / (a / d[i - 1] + b / d[i])

    def f(q):
        q = np.clip(np.asarray(q, float), x[0], x[-1])
        i = np.clip(np.searchsorted(x, q) - 1, 0, len(h) - 1)
        t = (q - x[i]) / h[i]
        return (2 * t ** 3 - 3 * t ** 2 + 1) * y[i] + (t ** 3 - 2 * t ** 2 + t) * h[i] * m[i] + (-2 * t ** 3 + 3 * t ** 2) * y[i + 1] + (t ** 3 - t ** 2) * h[i] * m[i + 1]
    return f


def table(ys, zs, xs):
    """x(y, z) from sections: xs[i][j] at ys[i], zs[j]."""
    order = np.argsort(ys)
    ys, rows = np.array(ys, float)[order], [curve(list(zip(zs, xs[i]))) for i in order]

    def f(y, z):
        y, z = np.broadcast_arrays(np.asarray(y, float), np.asarray(z, float))
        vals = np.stack([r(z) for r in rows])              # a cubic along y through the sections (finite differences)
        q = np.clip(y, ys[0], ys[-1])
        i = np.clip(np.searchsorted(ys, q) - 1, 0, len(ys) - 2)
        slope = np.gradient(vals, ys, axis=0) if len(ys) > 2 else np.repeat((vals[1:] - vals[:1]) / (ys[1] - ys[0]), 2, 0)
        take = lambda a, k: np.take_along_axis(a, k[None], 0)[0]
        h = ys[i + 1] - ys[i]
        t = (q - ys[i]) / h
        return ((2 * t ** 3 - 3 * t ** 2 + 1) * take(vals, i) + (t ** 3 - 2 * t ** 2 + t) * h * take(slope, i)
                + (-2 * t ** 3 + 3 * t ** 2) * take(vals, i + 1) + (t ** 3 - t ** 2) * h * take(slope, i + 1))
    return f


def rpoly(points, r, n=4):
    """A 2D polygon with round corners; `r` = one radius or one for each corner."""
    p = [np.array(q, float) for q in points]
    out = []
    for i, c in enumerate(p):
        k = r[i] if isinstance(r, (list, tuple)) else r
        a, b = p[i - 1] - c, p[(i + 1) % len(p)] - c
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        cos = float(np.clip(a @ b / (la * lb), -1, 1))
        if k <= 0 or cos < -0.999:
            out.append(c)
            continue
        half = math.acos(cos) / 2
        cut = min(k / math.tan(half), la * 0.49, lb * 0.49)
        s, e = c + a / la * cut, c + b / lb * cut
        w = math.sin(half)                                  # a rational quadratic: a true arc
        for j in range(n + 1):
            t = j / n
            f = ((1 - t) ** 2, 2 * t * (1 - t) * w, t * t)
            out.append((s * f[0] + c * f[1] + e * f[2]) / sum(f))
    return [tuple(q) for q in out]


def area(poly):
    a = np.array(poly)
    b = np.roll(a, -1, 0)
    return float((a[:, 0] * b[:, 1] - b[:, 0] * a[:, 1]).sum() / 2)


def normals2(a, closed):
    """The unit mitre of each point of a line, to the right of its way (the outside of a counter-clockwise polygon)."""
    d = np.roll(a, -1, 0) - a if closed else np.diff(a, axis=0)
    n = np.stack([d[:, 1], -d[:, 0]], 1) / np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
    prev = np.roll(n, 1, 0) if closed else np.vstack([n[:1], n])
    nxt = n if closed else np.vstack([n, n[-1:]])
    m = prev + nxt
    m /= np.maximum(np.linalg.norm(m, axis=1), 1e-9)[:, None]
    return m / np.maximum((m * nxt).sum(1), 0.5)[:, None]


def offset(poly, d):
    """The polygon moved outwards by `d` (inwards: d < 0)."""
    a = np.array(poly, float)
    if area(a) < 0:
        a = a[::-1]
    return [tuple(q) for q in a + normals2(a, True) * d]


def resample(line, step, closed=True):
    """More points, so that no piece is longer than `step`."""
    a = np.array(line, float)
    b = np.roll(a, -1, 0) if closed else a[1:]
    out = []
    for p, q in zip(a, b):
        n = max(1, math.ceil(np.linalg.norm(q - p) / step - 1e-6))
        out += [p + (q - p) * i / n for i in range(n)]
    return np.array(out if closed else out + [a[-1]])


def simplify(a, tol, closed=True):
    """Fewer points, nowhere farther than `tol` from the line (Douglas-Peucker)."""
    a = np.array(a, float)

    def run(p):
        if len(p) < 3:
            return [p[0]]
        ab = p[-1] - p[0]
        t = np.clip((p - p[0]) @ ab / max(ab @ ab, 1e-12), 0, 1)
        d = np.linalg.norm(p - p[0] - t[:, None] * ab, axis=1)
        i = int(d.argmax())
        return [p[0]] if d[i] < tol else run(p[:i + 1]) + run(p[i:])
    if not closed:
        return np.array(run(a) + [a[-1]])
    k = int(np.linalg.norm(a - a[0], axis=1).argmax())
    return np.array(run(a[:k + 1]) + run(np.vstack([a[k:], a[:1]])))


def mirror_poly(poly):
    return [(-p[0], p[1]) for p in poly][::-1]


def inside(p, poly):
    """Which of the points `p` lie in the polygon."""
    a = np.array(poly)
    b = np.roll(a, -1, 0)
    hit = np.zeros(len(p), bool)
    for (x0, y0), (x1, y1) in zip(a, b):
        if y0 != y1:
            k = (p[:, 1] >= min(y0, y1)) & (p[:, 1] < max(y0, y1))
            hit ^= k & (p[:, 0] < x0 + (p[:, 1] - y0) * (x1 - x0) / (y1 - y0))
    return hit


def near(p, line, closed=True):
    """The distance of the points `p` from a line, and the place on it (index + part)."""
    a = np.array(line, float)
    b = np.roll(a, -1, 0) if closed else a[1:]
    a = a if closed else a[:-1]
    ab = b - a
    t = np.clip(((p[:, None] - a) * ab).sum(2) / np.maximum((ab * ab).sum(1), 1e-12), 0, 1)
    d = np.linalg.norm(p[:, None] - a - t[..., None] * ab, axis=2)
    i = d.argmin(1)
    k = np.arange(len(p))
    return d[k, i], i + t[k, i]


# ----------------------------------------------------------------------------- charts

class Cut:
    """A cut chart: points (2D and 3D), triangles, the name of each triangle, which points lie on a shared edge."""


class Chart:
    def __init__(self, axis, out, fn, seams, free, step):
        """`axis` = the depth ('x', 'y', 'z'), `out` = +1/-1, `fn(u, v)` = the depth of the sharp skin; `seams` = lists of (x, y, z, r)
        arrays in the order of the outline, `free` = the line (N, 2) that closes it."""
        self.k = 'xyz'.index(axis)
        self.uv = [i for i in range(3) if i != self.k]
        self.out, self.fn, self.step = out, fn, step
        self.seams, self.free = seams, free
        self.hand = (1 if self.k != 1 else -1) * out      # +1: a counter-clockwise polygon looks outwards
        pts = [s[:, self.uv] for s in seams] + ([free] if free is not None else [])
        self.outline = np.vstack([np.vstack([p[:-1]]) for p in pts])
        ex = [np.column_stack([s[:-1, self.k], np.ones(len(s) - 1)]) for s in seams]
        if free is not None:
            ex.append(np.zeros((len(free) - 1, 2)))
            ex[-1][0] = (seams[-1][-1, self.k], 1)
        self.exact = np.vstack(ex)
        line = np.vstack(seams)
        self._p, self._r = line[:, self.uv], line[:, 3]
        rest = self._raw(self._p)
        self._e = line[:, self.k] - rest

    def _raw(self, p):
        """The skin with its round edges, before the small correction that makes it meet the edges."""
        z = self.fn(p[:, 0], p[:, 1]).astype(float)
        sink = np.zeros(len(p))
        i = 0
        for s in self.seams:
            q = s[:, self.uv]
            d, at = near(p, q, False)
            r = np.interp(at, np.arange(len(s)), s[:, 3])
            w = np.maximum(0, r * (1 - K) - d)
            sink = np.maximum(sink, r - np.sqrt(np.maximum(0, r * r - w * w)))
        return z - self.out * sink

    def edge(self, u, v):
        """The corner of the outline that is nearest to (u, v): a line of `cut` that ends there leaves no open seam."""
        return tuple(self.outline[np.linalg.norm(self.outline - np.array((u, v)), axis=1).argmin()])

    def depth(self, p):
        """The depth of the skin at the 2D points `p`; the error at the edges fades out over 0.25 m."""
        p = np.atleast_2d(np.array(p, float))
        d = np.linalg.norm(p[:, None] - self._p, axis=2)
        w = 1 / (d + 1e-4) ** 2
        e = (w * self._e).sum(1) / w.sum(1)
        return self._raw(p) + e * np.exp(-(d.min(1) / 0.25) ** 2)

    def lift(self, p, by=0.0):
        p = np.atleast_2d(np.array(p, float))
        out = np.empty((len(p), 3))
        out[:, self.uv] = p
        out[:, self.k] = self.depth(p) + self.out * by               # `by`: one value or one for each point
        return out

    def at(self, u, v, lift=0.0):
        return Vector(self.lift([(u, v)], lift)[0])

    def _mesh(self, polys, lines, step, outline, exact, rows=True):
        """Delaunay with the outline, the polygons and the lines as edges, and points between them."""
        loops = [np.array(outline)] + [resample(p, step) for p in polys]
        opens = [resample(l, step, False) for l in lines]
        V, E = [], []
        for a, closed in [(a, True) for a in loops] + [(a, False) for a in opens]:
            n = len(V)
            V += a.tolist()
            E += [(n + i, n + (i + 1) % len(a)) for i in range(len(a) if closed else len(a) - 1)]
        lo, hi = loops[0].min(0), loops[0].max(0)
        heights = np.arange(lo[1] + step * 0.4, hi[1], step * 0.87)
        grid = np.array([(x + (j % 2) * step / 2, y) for j, y in enumerate(heights) for x in np.arange(lo[0] + step * 0.3, hi[0], step)]).reshape(-1, 2)
        extra = [np.empty((0, 2))]
        for s in self.seams if rows else ():                                # rows beside a round edge
            q, r = s[:, self.uv], s[:, 3]
            n = normals2(q, False)
            for f in (0.35, 0.75):
                extra += [q + n * (r * f)[:, None], q - n * (r * f)[:, None]]
        ok = []
        every = np.array(V)
        for g, gap in ((np.vstack(extra), 0.006), (grid, step * 0.55)):
            g = g[inside(g, loops[0])]
            d = np.full(len(g), 9.0)
            for a in loops:
                d = np.minimum(d, near(g, a)[0])
            for a in opens:
                d = np.minimum(d, near(g, a, False)[0])
            g = g[d > gap]
            for p in g:
                if not ok or np.min(np.linalg.norm(np.array(ok) - p, axis=1)) > gap * 1.3:
                    ok.append(p)
        V += [list(p) for p in ok]
        v, _, f, ov, _, _ = delaunay_2d_cdt([Vector(p) for p in V], E, [], 0, 1e-6)
        p = np.array([tuple(q) for q in v])
        t = np.array([tuple(q) for q in f], int)
        ab, ac = p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]
        a2 = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
        t[a2 < 0] = t[a2 < 0][:, ::-1]
        mid = p[t].mean(1)
        keep = inside(mid, outline) & (np.abs(a2) > 1e-9)
        known = np.full((len(p), 2), 0.0)
        for i, src in enumerate(ov):
            for s in src:
                if s < len(outline):
                    known[i] = exact[s]
        return p, t[keep], mid[keep], known

    def cut(self, polys=None, lines=(), step=None, outline=None, exact=None, rows=True):
        polys = polys or {}
        outline = self.outline if outline is None else outline
        exact = self.exact if exact is None else exact
        c = Cut()
        c.p, c.t, mid, known = self._mesh(list(polys.values()), lines, step or self.step, outline, exact, rows)
        c.v = self.lift(c.p)
        c.seam = known[:, 1] > 0
        c.v[c.seam, self.k] = known[c.seam, 0]
        c.name = np.array(['body'] * len(c.t), object)
        for n, q in polys.items():
            c.name[inside(mid, q)] = n
        return c

    # ------------------------------------------------------------------------- meshes

    def _faces(self, bm, v, t, flip, mirror):
        used = np.unique(t)
        x = np.array([-1, 1, 1]) if mirror else 1
        m = {i: bm.verts.new(v[i] * x) for i in used}
        turn = ((self.hand < 0) != flip) != mirror
        for a, b, c in t:
            bm.faces.new((m[a], m[c], m[b]) if turn else (m[a], m[b], m[c]))
        return m

    def sheet(self, c, name='body', mirror=False, where=None):
        bm = bmesh.new()
        t = c.t[c.name == name]
        if where:
            t = t[where(c.v[t].mean(1))]
        self._faces(bm, c.v, t, False, mirror)
        return bm

    def solid(self, c, name='body', t=0.03, where=None, mirror=False):
        """The outer skin and, where `where(middles)` holds, the inner skin `t` behind it with the walls of the free edges."""
        outer = self.sheet(c, name, mirror)
        tri = c.t[c.name == name]
        if where:
            tri = tri[where(c.v[tri].mean(1))]
        inner = bmesh.new()
        v = c.v.copy()
        v[:, self.k] -= self.out * t
        m = self._faces(inner, v, tri, True, mirror)
        sides = lambda tri: {e for a, b, d in tri for e in ((a, b), (b, d), (d, a))}
        edges = sides(c.t[c.name == name])
        x = np.array([-1, 1, 1]) if mirror else 1
        top = {}
        turn = (self.hand < 0) != mirror
        for a, b in sides(tri):
            if (b, a) in edges or (c.seam[a] and c.seam[b]):
                continue
            for i in (a, b):
                if i not in top:
                    top[i] = inner.verts.new(c.v[i] * x)
            f = (top[b], top[a], m[a], m[b])
            inner.faces.new(f[::-1] if turn else f)
        return outer, inner

    def band(self, line, levels, closed=True, mirror=False, step=None, flat_ends=False):
        a = np.array(line, float)
        if closed and area(a) < 0:
            a = a[::-1]
        a = resample(a, step or self.step, closed)
        n = normals2(a, closed)
        bm = bmesh.new()
        x = np.array([-1, 1, 1]) if mirror else 1
        hs = np.ones(len(a))
        if flat_ends:
            hs[[0, -1]] = 0
        rows = [[bm.verts.new(p * x) for p in self.lift(a + n * o, np.where(hs > 0, h, -0.001))] for o, h in levels]
        turn = (self.hand < 0) != mirror
        N = len(a)
        for p, q in zip(rows, rows[1:]):
            for i in range(N if closed else N - 1):
                j = (i + 1) % N
                f = (p[i], p[j], q[j], q[i])
                bm.faces.new(f[::-1] if turn else f)
        if not closed and len(rows) > 2 and not flat_ends:
            for i, way in ((0, 1), (-1, -1)):
                f = [r[i] for r in rows][::way]
                bm.faces.new(f[::-1] if turn else f)
        return bm

    def pane(self, poly, inset=0.012, mirror=False, step=0.16):
        p = resample(poly if area(poly) > 0 else poly[::-1], step)
        q, t, _, _ = self._mesh([], [], step, p, np.zeros((len(p), 2)), False)
        bm = bmesh.new()
        self._faces(bm, self.lift(q, -inset), t, False, mirror)
        return bm


# ----------------------------------------------------------------------------- the body

class Shell:
    def __init__(self, top_edge, front_edge, rear_edge, bottom, side, top_mid, front_mid, rear_mid, step=0.1, crown=(2.5, 2.5, 2.5), bulge=None):
        st, sf, sr = (np.column_stack([side(e[:, 0], e[:, 1]), e]) for e in (np.array(q, float) for q in (top_edge, front_edge, rear_edge)))
        self.step = step
        zc, yf, yr = curve(top_mid), curve(front_mid), curve(rear_mid)
        sharp = lambda s, i, j: curve([(q[i], q[j]) for q in s])
        xs, zs = sharp(st, 1, 0), sharp(st, 1, 2)
        fx, fy, rx, ry = sharp(sf, 2, 0), sharp(sf, 2, 1), sharp(sr, 2, 0), sharp(sr, 2, 1)

        def span(mid, edge, half, p):
            return lambda u, v: mid(v) - (mid(v) - edge(v)) * np.minimum(np.abs(u) / np.maximum(half(v), 1e-3), 1.3) ** p
        T, F, R = span(zc, zs, xs, crown[0]), span(yf, fy, fx, crown[1]), span(yr, ry, rx, crown[2])
        top = (lambda x, y: T(x, y) + bulge(x, y)) if bulge else T

        # the real edges: K * radius inside both faces (in the side view along the normal of the line)
        loop = np.vstack([sf[::-1][:-1], st[:-1], sr])          # bottom front -> bonnet corner -> boot corner -> bottom rear
        fine = resample(loop, step * 0.8, False)
        mark = lambda q: int(np.linalg.norm(fine[:, :3] - np.array(q[:3]), axis=1).argmin())
        i0, i1 = mark(st[0]), mark(st[-1])
        n = normals2(fine[:, 1:3], False)                       # y goes down along it: the right of the way is inwards or outwards
        mid = fine[:, 1:3].mean(0)
        if ((fine[:, 1:3] - mid) * n).sum() > 0:
            n = -n
        fine[:, 1:3] += n * (K * fine[:, 3])[:, None]
        fine[:, 0] = side(fine[:, 1], fine[:, 2]) - K * fine[:, 3]
        SF, ST, SR = fine[:i0 + 1], fine[i0:i1 + 1], fine[i1:]
        self.corner = (ST[0], ST[-1])

        def cross(c, y_mid, top, other):
            """The edge between the top and an end: from the corner `c` to x = 0."""
            m = max(3, math.ceil(c[0] / (step * 0.8)))
            x = c[0] * (1 - np.arange(m + 1) / m)
            z_mid = float(zc(y_mid))
            k = 1 - (x / c[0]) ** other
            return np.column_stack([x, c[1] + (y_mid - c[1]) * k, c[2] + (z_mid - K * c[3] - c[2]) * k, np.full(m + 1, c[3])])
        yt = lambda f, s: float(f(s[2]))
        TF = cross(ST[0], yt(yf, st[0]) - K * st[0][3], zc, crown[1])
        TR = cross(ST[-1], yt(yr, st[-1]) + K * st[-1][3], zc, crown[2])
        flip = lambda s: s[::-1] * np.array([-1, 1, 1, 1])
        full = lambda s: np.vstack([s, flip(s)[1:]])            # right corner -> left corner

        b = np.array(bottom, float)
        b = np.vstack([SR[-1, 1:3], b, SF[0, 1:3]])
        b = resample(b, step, False)
        self.side = Chart('x', 1, side, [SF, ST, SR], b, step)
        self.top = Chart('z', 1, top, [ST[::-1], full(TF), flip(ST)[::-1], full(TR)[::-1]], None, step)
        low = lambda s, n=12: np.column_stack([np.linspace(s[0], -s[0], n + 1), np.full(n + 1, s[2])])
        self.front = Chart('y', 1, F, [SF, full(TF), flip(SF)], low(SF[0])[::-1], step)
        self.rear = Chart('y', -1, R, [SR[::-1], full(TR), flip(SR)[::-1]], low(SR[-1])[::-1], step)
        self.charts = dict(side=self.side, top=self.top, front=self.front, rear=self.rear)

    def ray(self, windows, t=0.04, step=0.55, tol=0.022):
        """The closed shell for the bullets: the whole skin with holes at the windows, `t` thick, with a floor."""
        bm = bmesh.new()
        seams = {}

        def coarse(s):
            key = (round(float(np.abs(s[0, 0])), 5), *np.round(s[0, 1:3], 5), *np.round(s[-1, 1:3], 5))
            back = (round(float(np.abs(s[-1, 0])), 5), *np.round(s[-1, 1:3], 5), *np.round(s[0, 1:3], 5))
            if key not in seams:
                a = np.abs(s[:, 0])
                if abs(s[0, 0] + s[-1, 0]) < 1e-6 and abs(s[0, 0]) > 0.1:       # a full-width edge: the same points on both halves
                    h = len(s) // 2
                    q = simplify(s[:h + 1], tol, False)
                    q = np.vstack([q, q[::-1][1:] * np.array([-1, 1, 1, 1])])
                else:
                    q = simplify(np.column_stack([a, s[:, 1:]]), tol, False)
                seams[key], seams[back] = q, q[::-1]
            q = seams[key].copy()
            if s[:, 0].max() <= 1e-9:
                q[:, 0] *= -1
            return q
        done = []
        for name, mirror in (('side', False), ('left', True), ('top', False), ('front', False), ('rear', False)):
            ch = self.charts['side' if name == 'left' else name]
            line, ex = [], []
            for s in ch.seams:
                q = coarse(s)
                line.append(q[:-1][:, ch.uv])
                ex.append(np.column_stack([q[:-1, ch.k], np.ones(len(q) - 1)]))
            last = ch.seams[-1][-1]
            if ch.free is not None:
                f = simplify(ch.free, tol, False) if ch is self.side else ch.free[[0, -1]]
                line.append(f[:-1])
                e = np.zeros((len(f) - 1, 2))
                e[0] = (last[ch.k], 1)
                ex.append(e)
            polys = {f'w{i}': simplify(w, 0.012) for i, w in enumerate(windows.get(name, []))}
            c = ch.cut(polys, step=step, outline=np.vstack(line), exact=np.vstack(ex), rows=False)
            done.append((ch, c, mirror))
        # two charts may both have the flat triangle between the same three corners of their common edge: both go
        flat = {}
        for ch, c, mirror in done:
            o = ch.sheet(c, 'body', mirror)
            for f in o.faces:
                p = [tuple(v.co) for v in f.verts]
                flat.setdefault(frozenset(tuple(round(x, 3) for x in q) for q in p), []).append(p)
            o.free()
        for same in flat.values():
            if len(same) == 1:
                bm.faces.new([bm.verts.new(p) for p in same[0]])
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=2e-4)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=1e-4)
        # the floor: a strip between the lower edges of both sides
        top = self.side.free[:, 1].max() + 0.02
        key = lambda x, v: (round(x, 3), round(v.co.y, 3), round(v.co.z, 3))
        low = [e for e in bm.edges if e.is_boundary and max(v.co.z for v in e.verts) < top and min(v.co.x for v in e.verts) > 0.1]
        left = {key(-v.co.x, v): v for v in bm.verts if v.co.x < 0}
        for e in low:
            a, b = e.verts
            bm.faces.new((a, b, left[key(b.co.x, b)], left[key(a.co.x, a)]))
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.02)         # the inner skin folds over at shorter edges
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        bm.normal_update()
        # thick: an inner skin and the walls of the windows
        outer = bm.faces[:]
        inner = {v: bm.verts.new(v.co - v.normal * t) for v in bm.verts[:]}
        rim = [(l.vert, l.link_loop_next.vert) for e in bm.edges if e.is_boundary for l in e.link_loops]
        for f in outer:
            bm.faces.new([inner[v] for v in f.verts][::-1])
        for a, b in rim:
            bm.faces.new((b, a, inner[a], inner[b]))
        return bm
