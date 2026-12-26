"""The two edges of every road and foot way, measured in the laser scan and the orthophotos (road_rasters.py).

A `Link` is a part of one road between two nodes of the network. Links that go straight through a node make a `Strand`: it is
measured in one piece, so the edge of a main road runs on past the mouth of a side road. Along a strand, each metre, a
profile across the road gives for each cell the distance (0 road .. 1 no road) to the look of the middle of the road; the edge is
the best cut between road and no road, with a cost for a jump from one metre to the next (dynamic programming).
"""
import collections, json, math, os, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools')]
import road_rasters as R  # noqa: E402

STEP, CELL = 1.0, 0.25              # m: along the road, across it
WINDOW = 1.5                        # m: what must be no road outside the edge
REACH = {'main': 9.0, 'street': 6.5, 'service': 5.5, 'track': 4.0, 'path': 2.5}       # m: the farthest edge from the axis
# Real widths of the roads here when nothing can be measured (LVS 190-1, LVS 190-2; the old streets of the town are narrower)
RULE = {'main': 7.5, 'street': 5.5, 'service': 3.5, 'track': 2.8, 'path': 1.5}
LEAST = {'main': 5.5, 'street': 3.0, 'service': 2.4, 'track': 2.2, 'path': 1.0}
SHIFT = {'main': 2.5, 'street': 2.5, 'service': 2.0, 'track': 2.0, 'path': 1.5}       # m: how far the map can be wrong
UNSEEN = 0.33                       # a mean contrast below this is no measurement


def key(p):
    return round(p[0], 2), round(p[1], 2)


class Link:
    def __init__(self, n, road, pts, tags):
        self.n, self.road, self.pts, self.tags = n, road, [key(p) for p in pts], tags
        self.cls, self.a, self.b = road['cls'], self.pts[0], self.pts[-1]
        self.level = 1 if tags.get('bridge') and int(tags.get('layer') or 1) > 0 else -1 if tags.get('tunnel') == 'yes' or str(tags.get('layer', '')).startswith('-') else 0
        self.oneway = tags.get('oneway') == 'yes' or tags.get('junction') == 'roundabout'
        self.ring = tags.get('junction') == 'roundabout'

    def width(self):
        w = self.tags.get('width')
        try:
            return max(1.0, float(w))
        except (TypeError, ValueError):
            pass
        if self.oneway and self.cls == 'main':
            return 4.5
        if self.cls == 'path' and self.tags.get('highway') == 'cycleway':
            return 2.5
        return RULE[self.cls]


def network(town, osm):
    """The links, and {node: [(link, end 0 | 1)]} of the carriages and of the paths."""
    roads = [r for r in town['roads'] if len(r['pts']) > 1 and not (r['cls'] == 'path' and osm.get(r['id'], {}).get('highway') == 'steps')]
    use = {False: collections.Counter(), True: collections.Counter()}
    for r in roads:
        p = [key(q) for q in r['pts']]
        for k, q in enumerate(p):
            use[r['cls'] == 'path'][q] += 1 if 0 < k < len(p) - 1 else 0.5
    links = []
    for r in roads:
        foot, run = r['cls'] == 'path', []
        cnt = use[foot]
        for k, q in enumerate(map(key, r['pts'])):
            if run and q == run[-1]:
                continue
            run.append(q)
            last = k == len(r['pts']) - 1
            if (last or cnt[q] > 1) and len(run) > 1:       # another road meets here
                links.append(Link(len(links), r, run, osm.get(r['id'], {})))
                run = [q]
    nodes = {False: collections.defaultdict(list), True: collections.defaultdict(list)}
    for l in links:
        nodes[l.cls == 'path'][l.a].append((l, 0))
        nodes[l.cls == 'path'][l.b].append((l, 1))
    return links, nodes[False], nodes[True]


def heading(link, end, reach=8.0):
    """The unit direction of a link away from its end 0 or 1."""
    pts = link.pts if end == 0 else link.pts[::-1]
    a, left = pts[0], reach
    for p, q in zip(pts, pts[1:]):
        d = math.dist(p, q)
        if d >= left:
            e = (p[0] + (q[0] - p[0]) * left / d, p[1] + (q[1] - p[1]) * left / d)
            break
        left -= d
        e = q
    d = math.dist(a, e) or 1.0
    return (e[0] - a[0]) / d, (e[1] - a[1]) / d


def strands(links, nodes):
    """[[(link, turned)]]: the links that go through their nodes straight on."""
    mate = {}
    rank = {'main': 0, 'street': 1, 'service': 2, 'track': 3, 'path': 4}
    for arms in nodes.values():
        pairs = []
        for i, (l, e) in enumerate(arms):
            for m, f in arms[i + 1:]:
                if l is m or l.level != m.level or l.ring != m.ring:
                    continue
                u, v = heading(l, e), heading(m, f)
                c = -(u[0] * v[0] + u[1] * v[1])            # 1 = straight on
                if c > (0.2 if len(arms) == 2 or l.ring else 0.75):
                    pairs.append((c - 0.5 * abs(rank[l.cls] - rank[m.cls]) + 0.3 * (l.road['name'] is not None and l.road['name'] == m.road['name'])
                                  - 0.4 * (l.oneway != m.oneway), l.n, e, m.n, f))
        taken = set()
        for s, a, e, b, f in sorted(pairs, reverse=True):
            if s > -0.2 and (a, e) not in taken and (b, f) not in taken:
                taken |= {(a, e), (b, f)}
                mate[a, e], mate[b, f] = (b, f), (a, e)
    out, seen = [], set()
    by = {l.n: l for arms in nodes.values() for l, _ in arms}       # the roads or the foot ways, not both
    for l in links:
        if l.n in seen or l.n not in by:
            continue
        cur, e, walk = l.n, 0, set()                        # back to the begin of the strand
        while (cur, e) in mate and cur not in walk:
            walk.add(cur)
            cur, f = mate[cur, e]
            e = 1 - f
            if cur == l.n:
                break
        chain = []
        while cur not in seen:
            seen.add(cur)
            chain.append((by[cur], e == 1))
            nxt = mate.get((cur, 1 - e))
            if not nxt:
                break
            cur, e = nxt
        out.append(chain)
    return out


def resample(pts, step=STEP):
    p = np.array(pts, float)
    d = np.hypot(*np.diff(p, axis=0).T)
    s = np.r_[0, np.cumsum(d)]
    n = max(2, int(round(s[-1] / step)) + 1)
    t = np.linspace(0, s[-1], n)
    return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], t, s


def smooth(a, sigma, w=None):
    from scipy.ndimage import gaussian_filter1d as g
    if len(a) < 3:
        return a
    if w is None:
        return g(a, sigma, axis=0, mode='nearest')
    w = w + 1e-3
    return g(a * w, sigma, mode='nearest') / g(w, sigma, mode='nearest')


def fair(y, w=None, tol=0.12, ring=False, step=1.0):
    """The calmest line within `tol` metres of the measured one: straight pieces and even curves, as a road is built. y: (n,) or
    (n, 2) values each `step` metres; w: how sure each is (0..1). The third difference is as small as the tolerance allows."""
    from scipy.linalg import solveh_banded
    y = np.asarray(y, float)
    two = y[:, None] if y.ndim == 1 else y
    pad = min(len(two), int(24 / step)) if ring else 0
    if pad:
        two = np.r_[two[-pad:], two, two[:pad]]
    n = len(two)
    if n < 8:
        return y
    w = np.ones(n) if w is None else np.clip(np.r_[w[-pad:], w, w[:pad]] if pad else w, 0.02, 1)
    d = np.array([-1.0, 3.0, -3.0, 1.0])
    band = np.zeros((4, n))                                 # D3' D3 in the upper form of solveh_banded
    for a in range(4):
        for b in range(a, 4):
            band[3 - (b - a), b:n - 3 + b] += d[a] * d[b]
    best, lo, hi = two, 0.0, 7.0                            # the powers of ten of the weight
    for _ in range(9):
        p = (lo + hi) / 2
        m = band * 10 ** p
        m[3] += w
        z = solveh_banded(m, w[:, None] * two)
        off = np.percentile(np.hypot(*(z - two).T) if two.shape[1] == 2 else np.abs(z - two)[:, 0] * (w > 0.4), 97)
        if off <= tol:
            best, lo = z, p
        else:
            hi = p
    best = best[pad:n - pad] if pad else best
    return best[:, 0] if y.ndim == 1 else best


def viterbi(cost, jump, most):
    """The cheapest offset for each row, with `jump` for each cell of change (at most `most` cells for a row)."""
    n, k = cost.shape
    best, back = cost[0].copy(), np.zeros((n, k), np.int8)
    for i in range(1, n):
        top, arg = best.copy(), np.zeros(k, np.int8)
        for m in range(1, most + 1):
            for sgn in (m, -m):
                v = np.full(k, np.inf)
                if sgn > 0:
                    v[m:] = best[:-m]
                else:
                    v[:-m] = best[m:]
                v += jump * m
                t = v < top
                top[t], arg[t] = v[t], sgn
        best, back[i] = top + cost[i], arg
    j, out = int(np.argmin(best)), np.zeros(n, int)
    for i in range(n - 1, -1, -1):
        out[i] = j
        j -= back[i, j]
    return out


class Looks:
    """What the rasters say at points: strength of the echo, green, height, what stands above."""

    def __init__(self, rasters, solid=None, past=None):
        """past: polygons where a road was rebuilt after 2011: there the picture of 2010-2011 alone speaks."""
        self.r, self.solid, self.past = rasters, solid, None
        if past:
            from PIL import Image, ImageDraw
            im = Image.new('L', (R.COLS * R.SIDE, R.ROWS * R.SIDE))
            d = ImageDraw.Draw(im)
            for g in past:
                d.polygon([(x - R.X0, z - R.Z0) for x, z in g.exterior.coords], fill=1)
            self.past, self.old = np.array(im) > 0, R.Old(rasters)

    def at(self, X, Z):
        r = self.r
        rgb = r.sample('rgb', X, Z).astype(np.float32)
        nir = r.sample('nir', X, Z).astype(np.float32)
        red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        veg = np.where(nir > 0, (nir - red) / np.maximum(nir + red, 1), 2.2 * (green - (red + blue) / 2) / np.maximum(green, 30))
        it = r.sample('inten', X, Z).astype(np.float32)
        it[it == 0] = np.nan
        over = r.sample('over', X, Z).astype(np.float32) / 10
        veg = np.where((over > 2.2) | (rgb.sum(-1) < 90), np.nan, veg)          # a crown or a deep shadow hides the ground
        it = np.where((over > 1.0) & (over < 2.4), np.nan, it)                   # a car
        wall = np.zeros(X.shape, bool) if self.solid is None else self.solid(X, Z)
        out = dict(veg=veg, it=it, high=r.sample('high', X, Z), over=over, wall=wall, light=rgb.mean(-1))
        if self.past is not None:
            m = self.past[(np.asarray(Z) - R.Z0).astype(int).clip(0, R.ROWS * R.SIDE - 1), (np.asarray(X) - R.X0).astype(int).clip(0, R.COLS * R.SIDE - 1)]
            if m.any():                                     # green; sandy (gravel) or grey (asphalt); a crown or a shadow is dark
                c = self.old.sample(np.asarray(X)[m], np.asarray(Z)[m]).astype(np.float32)
                s = c.sum(-1)
                dark = s < 185
                out['veg'] = np.where(m, 0, out['veg'])
                out['it'], out['high'], out['over'], out['light'] = np.array(out['it']), np.array(out['high']), np.array(out['over']), np.array(out['light'])
                out['veg'][m] = np.where(dark, np.nan, (2 * c[:, 1] - c[:, 0] - c[:, 2]) / np.maximum(s, 1) * 2.6 - 0.03)
                out['it'][m] = np.where(dark, np.nan, 95 + (c[:, 0] - c[:, 2] - 20) * 1.5 + (s / 3 - 165) * 0.3)
                out['high'][m], out['over'][m], out['light'][m] = 0, 0, s / 3
        return out


VEG, ECHO, DARK = 0.09, 26.0, 40.0   # one unit of difference; asphalt is much darker than all beside it


def unlike(look, veg, it):
    """0 = like the middle of the road (veg, it: arrays that fit), 1 = no road, 0.5 = nothing is known."""
    a, b = np.abs(look['veg'] - veg) / VEG, np.abs(look['it'] - it) / np.where(np.asarray(it) < 100, DARK, ECHO)
    # a darker spot is a patch or a shadow, a greener one is grass
    a = np.where(look['veg'] < veg, a * 0.4, a)
    b = np.where(look['it'] < it, b * 0.6, b)
    one = np.isnan(a) | np.isnan(b)
    d = np.where(one, np.where(np.isnan(a), b, a), np.sqrt(np.nan_to_num(a) ** 2 + np.nan_to_num(b) ** 2))
    d = np.where(np.isnan(d), 0.5, np.clip(d / 2, 0, 1))
    return np.where(look['wall'], 1.0, d)


class Measured:
    """A strand: stations `c` (n, 2) on the corrected axis, normals `n` (to the left of the direction), edges `l` and `r` (m), `ok` (contrast)."""


def measure(chain, looks, blind, half=None):
    """blind: [(point, radius)] where another road opens the edge."""
    pts = []
    for link, turned in chain:
        p = link.pts[::-1] if turned else link.pts
        pts += p if not pts else p[1:]
    P, t, raw = resample(pts)
    cls = min((l.cls for l, _ in chain), key=list(RULE).index)
    n = len(P)
    P = np.c_[smooth(P[:, 0], 2.5), smooth(P[:, 1], 2.5)] if n > 8 else P
    P[0], P[-1] = pts[0], pts[-1]
    T = np.gradient(P, axis=0) if n > 2 else np.repeat((P[-1:] - P[:1]), n, 0)
    T = np.c_[smooth(T[:, 0], 1.5), smooth(T[:, 1], 1.5)]
    T /= np.maximum(np.hypot(*T.T), 1e-9)[:, None]
    N = np.c_[T[:, 1], -T[:, 0]]                            # x right, z down: left of the direction
    spots = {}
    s_of = {}
    s0 = 0.0
    want = np.zeros(n)
    limit = np.zeros(n)
    for link, turned in chain:
        ln = sum(math.dist(a, b) for a, b in zip(link.pts, link.pts[1:]))
        m = (t >= s0 - 1e-6) & (t <= s0 + ln + 1e-6)
        want[m], limit[m] = link.width(), REACH[link.cls]
        s_of[link.n] = (s0, s0 + ln, turned)
        s0 += ln
    reach, shift = REACH[cls], SHIFT[cls]
    D = np.arange(-reach - shift - WINDOW - 1, reach + shift + WINDOW + 1, CELL)
    X, Z = P[:, :1] + N[:, :1] * D, P[:, 1:] + N[:, 1:] * D
    looks.r.along(P, reach + shift + 3)
    L = looks.at(X, Z)
    # where the road is: the least green and the darkest band near the axis of the map
    veg = np.where(np.isnan(L['veg']), 0.12, L['veg'])
    it = np.where(np.isnan(L['it']), 120, L['it'])
    bad = smooth(np.clip((veg - 0.02) / 0.25, 0, 1) + np.clip((it - 60) / 110, 0, 1) + 3.0 * L['wall'], 4)
    band = max(3, int(want.min() * 0.7 / CELL))
    run = np.cumsum(np.c_[np.zeros(n), bad], axis=1)
    O = np.flatnonzero(np.abs(D) <= shift)
    score = (run[:, O + band // 2 + 1] - run[:, O - band // 2]) / band
    off = D[O][viterbi(score * 4 + 0.10 * D[O][None] ** 2, 0.35, 1)] if n > 6 else np.zeros(n)
    off = smooth(off, 4)
    # the look of the middle of the road, over 25 m
    near = np.abs(D[None] - off[:, None]) < np.minimum(want * 0.3, 1.3)[:, None]
    core = {}
    for q in ('veg', 'it'):
        v = np.where(near, L[q], np.nan)
        with np.errstate(all='ignore'):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                m = np.nanmedian(v, axis=1)
        good = ~np.isnan(m)
        if good.sum() < 2:
            m[:] = 0.03 if q == 'veg' else 80
        else:
            m = np.interp(np.arange(n), np.flatnonzero(good), m[good])
        from scipy.ndimage import median_filter
        core[q] = smooth(median_filter(m, min(n, 21), mode='nearest'), 4)
    dis = smooth(unlike(L, core['veg'][:, None], core['it'][:, None]), 1.2)
    sum_ = np.cumsum(np.c_[np.zeros(n), dis - 0.5], axis=1) * CELL
    high = L['high']
    w = int(WINDOW / CELL)
    out = Measured()
    edge, seen, step = {}, {}, {}
    K = np.arange(int(0.8 / CELL), int(reach / CELL) + 1)
    mid = np.clip(np.round((off - D[0]) / CELL).astype(int), 0, len(D) - 1)
    rows = np.arange(n)[:, None]
    for side, sg in (('l', 1), ('r', -1)):
        e = np.clip(mid[:, None] + sg * K[None], w + 3, len(D) - w - 4)
        at = D[e] - CELL / 2                                # where that cut lies, from the axis of the map
        inside = (sum_[rows, e] - sum_[rows, mid[:, None]]) * sg
        beyond = (sum_[rows, e + sg * w] - sum_[rows, e]) * sg
        rise = high[rows, e + 2 * sg] - high[rows, e - 2 * sg]
        curb = np.clip(smooth(rise, 3) / 0.10, 0, 1)
        # a wide road can have an island in its middle: there the axis of the map counts, not the darkest lane
        prior = 0.03 * (at * sg - want[:, None] / 2) ** 2 if cls == 'main' else (0.25 if cls == 'path' else 0.05) * (K[None] * CELL - want[:, None] / 2) ** 2
        data = inside - beyond - 0.35 * curb
        look = np.ones(n)
        for (px, pz), rad in blind:
            q = np.hypot(P[:, 0] - px, P[:, 1] - pz)
            for i in np.flatnonzero(q < rad[0]):
                if (rad[1][0] * N[i, 0] + rad[1][1] * N[i, 1]) * sg > 0.25 or rad[2]:
                    look[i] = 0
        cost = data * 4 * look[:, None] + prior * (0.3 + 0.7 * look[:, None])
        cost[at * sg > limit[:, None]] += 50
        j = viterbi(cost, 0.6, 2) if n > 3 else np.argmin(cost.sum(0, keepdims=True), 1).repeat(n)
        con = beyond[np.arange(n), j] / (0.5 * WINDOW)
        pos = refine(L, D, at[np.arange(n), j], sg)
        sure = np.clip((con - 0.15) / 0.35, 0, 1) * look    # where nothing is seen the edge runs straight between the places that are
        calm = smooth(pos, 9.0, sure + 0.02)
        if cls == 'track':                                  # nothing is seen for a long way: a track in the grass has the width of a cart
            known = np.clip(smooth(sure, 9.0) / 0.15, 0, 1)
            calm = known * calm + (1 - known) * (off + sg * want / 2)
        edge[side] = fair(smooth(sure * pos + (1 - sure) * calm, 1.0), sure, 0.13)
        seen[side] = np.where(look > 0, con, np.nan)
        step[side] = np.where(look > 0, smooth(rise[np.arange(n), j], 3), np.nan)
    lo = np.array([LEAST[cls]] * n) if not chain[0][0].oneway else np.full(n, 2.6)
    small = np.maximum(0, lo - edge['l'] + edge['r']) / 2
    out.c, out.t, out.dir, out.norm = P, t, T, N
    out.l, out.r = edge['l'] + small, edge['r'] - small
    calm = np.array([any(k.tags.get('calm') and s_of[k.n][0] - 1e-6 <= s <= s_of[k.n][1] + 1e-6 for k, _ in chain) for s in t])
    if calm.any():                                          # the crowns hide its edges: the places between them give one width and a slow line
        sure = np.clip((np.minimum(np.nan_to_num(seen['l']), np.nan_to_num(seen['r'])) - 0.3) / 0.4, 0, 1) * calm + 0.01
        order = np.argsort((out.l - out.r)[calm])
        wide = float((out.l - out.r)[calm][order][np.searchsorted(np.cumsum(sure[calm][order]), sure[calm].sum() / 2)])
        middle = smooth((out.l + out.r) / 2, 40.0, sure)
        k = smooth(calm.astype(float), 6.0)
        out.l, out.r = out.l * (1 - k) + (middle + wide / 2) * k, out.r * (1 - k) + (middle - wide / 2) * k
    out.con = seen
    out.step = step
    out.core, out.want, out.chain, out.span, out.cls = core, want, chain, s_of, cls
    return out


def refine(L, D, pos, sg, far=0.7):
    """The edge moves to the place where the profile is half way between its level inside and outside."""
    n = len(pos)
    f, top = np.zeros((n, len(D))), np.zeros(n)
    from scipy.ndimage import gaussian_filter1d
    near = (D[None] - pos[:, None]) * sg
    for q, unit in (('it', DARK), ('veg', VEG)):
        v = L[q]
        ok = ~np.isnan(v)
        v = gaussian_filter1d(np.where(ok, v, 0), 1.5, axis=0, mode='nearest') / np.maximum(gaussian_filter1d(ok.astype(float), 1.5, axis=0, mode='nearest'), 1e-3)
        a = np.where((near < -0.5) & (near > -1.5), v, np.nan)
        b = np.where((near > 0.5) & (near < 1.5), v, np.nan)
        a, b = np.nanmean(a, 1), np.nanmean(b, 1)
        w = np.minimum(np.abs(b - a) / unit, 2.0)
        w = np.where((b - a > 0) & (ok.mean(1) > 0.4), w, 0)
        f += np.nan_to_num((v - a[:, None]) / np.where(w > 0, b - a, 1)[:, None]) * w[:, None]
        top += w
    f /= np.maximum(top, 1e-6)[:, None]
    out = pos.copy()
    for i in np.flatnonzero(top > 0.7):
        k = np.flatnonzero(np.abs(near[i]) <= far)
        k = k if sg > 0 else k[::-1]                        # from the inside out
        g = f[i, k] - 0.5
        c = np.flatnonzero((g[:-1] < 0) & (g[1:] >= 0))
        if len(c):
            c = c[np.argmin(np.abs(near[i, k[c]]))]
            t = g[c] / (g[c] - g[c + 1])
            out[i] = D[k[c]] + (D[k[c + 1]] - D[k[c]]) * t
    return out


def ballast(town, wide=2.4):
    """The strips of the railways where no road crosses them."""
    import shapely
    from shapely.geometry import LineString
    roads, out = shapely.STRtree([LineString(r['pts']) for r in town['roads'] if len(r['pts']) > 1]), []
    for g in (LineString(r['pts']) for r in town['rails'] if len(r['pts']) > 1):
        over = [p.buffer(14) for k in roads.query(g, predicate='intersects') for p in shapely.get_parts(roads.geometries[k].intersection(g))]
        over += [p.buffer(14) for p in (g.interpolate(0), g.interpolate(g.length)) if roads.query(p.buffer(1.5), predicate='intersects').size]
        out += shapely.get_parts(shapely.difference(g.buffer(wide, cap_style='flat'), shapely.unary_union(over))).tolist()
    return [p for p in out if p.geom_type == 'Polygon' and p.area > 1]


def solid_layer(town, rasters):
    """A test for points: does a building stand there, or a railway lie."""
    from PIL import Image, ImageDraw
    cache = os.path.join(R.OUT, 'solid_rails.npy')
    if not os.path.exists(cache):
        im = Image.new('L', (R.COLS * R.SIDE * 2, R.ROWS * R.SIDE * 2))
        d = ImageDraw.Draw(im)
        for b in town['buildings']:
            d.polygon([((x - R.X0) * 2, (z - R.Z0) * 2) for x, z in b['pts']], fill=1)
        for g in ballast(town, 2.8):
            d.polygon([((x - R.X0) * 2, (z - R.Z0) * 2) for x, z in g.exterior.coords], fill=1)
        np.save(cache, np.array(im))
    a = np.load(cache, mmap_mode='r')
    return lambda X, Z: a[np.clip(((Z - R.Z0) * 2).astype(int), 0, a.shape[0] - 1), np.clip(((X - R.X0) * 2).astype(int), 0, a.shape[1] - 1)] > 0
