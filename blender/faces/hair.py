"""The hair of the young men: which way it lies, its cards over the volume of mesh.py, and the picture of its strands."""
import numpy as np
from scipy.spatial import cKDTree

from zombies import noise as N

from .mesh import unit

band = lambda man: man.look['tail'].get('z', .030)
PART = {'sweep': .050, 'part': .012}        # m round the head from the nose: where the hair parts


def flow(man, p, n):
    """The direction in which the hair lies at points of the head."""
    kind = man.look['flow']
    q = man.polar(p)
    a, h = q[:, 0], q[:, 1]
    side = N.step(.085, .125, np.abs(a)) * N.step(.105, .075, h)
    s = np.sign(a)
    v = lambda x, y, z: np.stack([np.broadcast_to(np.asarray(t, float), a.shape) for t in (x, y, z)], 1)
    down = v(s * .1, .35, -1)
    back = N.step(.17, .22, np.abs(a))
    if kind == 'right':
        d = v(1, -.55 + .3 * N.step(.0, .09, a), -.25)
        # left of the crown the strands climb to the top
        d = np.where((side > .5)[:, None], down, d)
    elif kind == 'forward':
        d = v(.25, -1, -.35)
    elif kind == 'left':
        d = v(-.45, -1, -.3)
    elif kind == 'back':        # to the band of the tail
        d = np.array([0, man.p[:, 1][man.of('head') > .9].max() + .01, man.c[2] + band(man)]) - p
    elif kind in PART:
        t = np.where(a > PART[kind], 1., -1.)
        low = N.step(.10, .045, h)
        d = v(t * 1.0, (-.55 if kind == 'sweep' else -.12) * (1 - low), -.35 - 1.2 * low)
    else:           # from the crown to all sides, a fringe over the forehead
        crown = man.c + (0, .055, .10)
        d = p - crown + v(-.012 * N.step(.0, .03, -p[:, 1] + man.c[1]), 0, -.02)
    d = np.asarray(d, float)
    if kind not in PART and kind not in ('crown', 'back'):
        d = d * (1 - side)[:, None] + down * side[:, None]
        d = d * (1 - back)[:, None] + v(0, .1, -1) * back[:, None]
    elif kind in PART:
        d = d * (1 - back)[:, None] + v(0, .15, -1) * back[:, None]
    d = d - n * (d * n).sum(1, keepdims=True)
    return unit(d)


def cards(man, seg=4):
    """Ribbons of strands over the hair, the locks and the tail; dict of the arrays p, n, uv, f. None: the look has the hair of MakeHuman."""
    if 'cap' in man.look:
        return None
    parts = [cover(man, seg)] + [f(man) for f, k in ((locks, 'locks'), (tail, 'tail')) if k in man.look]
    n = np.cumsum([0] + [len(x['p']) for x in parts])
    return {k: np.concatenate([x[k] + (a if k == 'f' else 0) for a, x in zip(n, parts)]) for k in ('p', 'n', 'uv', 'f')}


def ribbon(P, M, width, col, flip, out):
    """The arrays of ribbons along the points P[ribbon][step] with the normals M; `width` = that of each step, `out` = the normals of the light."""
    seg = P.shape[1] - 1
    sd = unit(np.cross(unit(np.gradient(P, axis=1)), M))
    a, b = P - sd * width[..., None] * .5, P + sd * width[..., None] * .5
    u0 = (col[:, None] + np.where(flip, .98, .02)[:, None]) / 4
    u1 = (col[:, None] + np.where(flip, .02, .98)[:, None]) / 4
    v = np.tile(np.arange(seg + 1) / seg * .98 + .01, (len(P), 1))
    i = (np.arange(len(P))[:, None] * 2 * (seg + 1) + np.arange(seg)[None] * 2).ravel()
    return dict(p=np.stack([a, b], 2).reshape(-1, 3), n=np.stack([unit(out - sd * .2), unit(out + sd * .2)], 2).reshape(-1, 3),
                uv=np.stack([np.stack([np.broadcast_to(u, v.shape), v], 2) for u in (u0, u1)], 2).reshape(-1, 2),
                f=np.concatenate([np.stack([i, i + 1, i + 3], 1), np.stack([i, i + 3, i + 2], 1)]))


def locks(man, seg=6):
    """Strands along lines that were drawn in the portrait: [(line in px, how many, how wide they spread in px)]."""
    L = man.look
    rng = np.random.default_rng(L['seed'] + 40)
    P, M, W, C = [], [], [], []
    for line, count, spread in L['locks']:
        line = np.array(line, float)
        at = np.r_[0, np.cumsum(np.hypot(*np.diff(line, axis=0).T))]
        for _ in range(count):
            end = at[-1] * rng.uniform(*L.get('ends', (.80, 1.04)))
            t = np.linspace(at[-1] * rng.uniform(0, .12), end, 25)
            px = np.stack([np.interp(t, at, line[:, k]) + np.maximum(t - at[-1], 0) * (line[-1, k] - line[-2, k]) / (at[-1] - at[-2]) for k in (0, 1)], 1)
            for _ in range(4):
                px[1:-1] = (px[:-2] + 2 * px[1:-1] + px[2:]) / 4
            s = np.linspace(0, 1, 25)
            px += rng.normal(0, spread, 2) * (.5 + .5 * s)[:, None] + rng.normal(0, spread * .4, 2) * np.sin(s * np.pi)[:, None]
            p, n = man.over(px)
            up = .0015 + .0025 * rng.random() + .004 * s ** 2
            p = p + n * up[:, None]
            for _ in range(5):
                p[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
                n[1:-1] = unit(n[:-2] + 2 * n[1:-1] + n[2:])
            k = np.linspace(0, 24, seg + 1).round().astype(int)
            P.append(p[k])
            M.append(n[k])
            W.append(rng.uniform(.8, 1.2) * L.get('lockwidth', .012) * (1 - .55 * np.linspace(0, 1, seg + 1) ** 2))
            C.append(rng.choice(L.get('lockcols', (0, 1, 2))))
    P, M = np.array(P), np.array(M)
    return ribbon(P, M, np.array(W), np.array(C), rng.random(len(P)) < .5, unit(M * .55 + unit(P - man.c) * .45))


def tail(man, seg=8):
    """A tied tail: it leaves the back of the head and hangs to the shoulder blades."""
    L = man.look
    rng = np.random.default_rng(L['seed'] + 60)
    T = L['tail']
    head = man.p[man.of('head') > .9]
    back = head[:, 1].max()
    top = np.array([0, back - .006, man.c[2] + T.get('z', .030)])
    s = np.linspace(0, 1, seg + 1)
    # out from the band, then down
    mid = top + np.stack([0 * s, .052 * np.sin(np.minimum(s * 3.2, np.pi * .62)), .012 * np.sin(np.pi * np.minimum(s * 4, 1)) - T['length'] * np.maximum(s - .06, 0) ** 1.15], 1)
    fat = np.interp(s, (0, .10, .35, .75, 1), (.013, .026, .033, .025, .008)) * T.get('fat', 1)
    P, M, W, C = [], [], [], []
    for i in range(T.get('count', 76)):
        a = i * 2.399963 + rng.normal(0, .2)
        r = .35 + .65 * np.sqrt(rng.random()) if i > 20 else 1.0
        d = np.stack([np.cos(a + .5 * s), np.sin(a + .5 * s) * .72, 0 * s], 1)
        e = rng.uniform(.82, 1.05)
        c = np.stack([np.interp(s * e, s, mid[:, k]) for k in range(3)], 1)
        c[:, 2] -= np.maximum(s * e - 1, 0) * T['length']
        p = c + d * (fat * r)[:, None]
        P.append(p)
        M.append(unit(d + (0, 0, .001)))
        W.append(np.interp(s, (0, .15, .7, 1), (.012, .019, .018, .009)))
        C.append(rng.integers(0, 3))
    P, M = np.array(P), np.array(M)
    return ribbon(P, M, np.array(W), np.array(C), rng.random(len(P)) < .5, M)


def cover(man, seg):
    """The strands that lie on the hair."""
    L = man.look
    rng = np.random.default_rng(L['seed'] + 20)
    f = man.tri[(man.of('head')[man.tri] > .5).all(1)]
    top, tn = man.dense(man.p, f, .0022)
    rest, _ = man.dense(man.rest, f, .0022, man.p)
    dep = man.depth(rest)
    tree = cKDTree(top)
    head = man.c
    q = man.polar(rest)
    sides = N.step(.075, .115, np.abs(q[:, 0])) * N.step(.10, .07, q[:, 1])
    long = L['length'] * (1 - sides) + L['side'] * sides
    short = L['length'] < .025
    width = .0095 if short or L['flow'] == 'crown' else .0125
    want = L.get('count', 340)
    ok = dep > .0012
    if L['side'] < .011:        # the clipped sides are only painted
        ok &= ~((np.abs(q[:, 0]) > .100) & (q[:, 1] < .045))
    ok = np.nonzero(ok)[0]
    rng.shuffle(ok)
    # half of them at the edge, where the shape of the hair is seen, the others all over
    edge = ok[dep[ok] < .024]
    pick, pts = [], np.zeros((want, 3))
    for some, until, gap in ((edge, want * 45 // 100, .0062), (ok, want, .0095)):
        for i in some:
            if len(pick) == until:
                break
            if len(pick) and (((pts[:len(pick)] - top[i]) ** 2).sum(1) < gap ** 2).any():
                continue
            pts[len(pick)] = top[i]
            pick.append(i)
    pick = np.array(pick)
    size = long[pick] * (.75 + .5 * rng.random(len(pick)))
    wob = rng.normal(0, .13 if L['flow'] != 'crown' else .26, (len(pick), 3))
    lift0 = .0010 + .0014 * rng.random(len(pick))
    if L['flow'] == 'back':         # tight to the head
        lift0, wob = lift0 * .35, wob * .25

    def grow(size):
        x, n = top[pick] - tn[pick] * .001, tn[pick]
        path, ns = [x], [n]
        d = unit(flow(man, x, n) + wob)
        free = np.ones(len(pick))
        for s in range(seg):
            d = unit(d * .45 + unit(flow(man, x, n) + wob * .7) * .55 + n * (.08 if s == 0 and L['flow'] != 'back' else 0))
            x = x + d * (size / seg)[:, None]
            _, k = tree.query(x)
            free = np.where((dep[k] < -L.get('over', .004)) & (free > s / seg), s / seg, free)
            m = tn[k]
            g = ((x - top[k]) * m).sum(1)
            lift = lift0 * (1 + .5 * s)
            # it lies on the head, and hangs a little off it at the end
            far = lift + (.0004 if L['flow'] == 'back' else .003) * (s / seg)
            x = x + m * np.where(g < lift, lift - g, np.where(g > far, (far - g) * .8, 0))[:, None]
            n = unit(n * .4 + m * .6)
            path.append(x)
            ns.append(n)
        return path, ns, free
    # a strand ends soon after it leaves the hair: the skin of the portrait stays free
    size = size * grow(size)[2]
    size[size < .007] = 0
    path, ns, _ = grow(size)
    path, ns, some = [x[size > 0] for x in path], [x[size > 0] for x in ns], size > 0
    pick = pick[some]
    P, M = np.stack(path, 1), np.stack(ns, 1)
    s = np.arange(seg + 1) / seg
    M = unit(M + np.cross(unit(np.gradient(P, axis=1)), M) * rng.normal(0, .18, (len(pick), 1, 1)))
    col = rng.integers(0, 3 if 'locks' in L and L['flow'] == 'crown' else 4, len(pick))
    return ribbon(P, M, np.tile(width * (1 - .55 * s ** 2), (len(pick), 1)), col, rng.random(len(pick)) < .5, unit(M * .55 + unit(P - head) * .45))


def strip(look, res=512):
    """4 columns of strands, the roots at v = 0, in the colours of the look."""
    out = np.zeros((res, res, 4), np.float32)
    w = res // 4
    y, x = np.mgrid[0:res, 0:w]
    v, u = (y + .5) / res, (x + .5) / w
    dark, light = (np.array(c, np.float32) for c in look['hair'])
    tips = look['flow'] == 'crown'
    for c in range(4):
        rng = np.random.default_rng(c + 3 + look['seed'] * 11)
        a, col = np.zeros((res, w), np.float32), np.tile(dark + (light - dark) * .25, (res, w, 1))
        for _ in range((30, 24, 24, 12)[c]):
            x0, end = rng.uniform(.10, .90), rng.uniform(.55, 1.0)
            cx = x0 + (.5 - x0) * .35 * v ** 1.5 + .035 * np.sin(v * rng.uniform(3, 8) + rng.uniform(0, 6)) + rng.uniform(-.08, .08) * v
            th = rng.uniform(.040, .066) * np.clip(1.15 - (v / end) ** 2.5, 0, 1)
            k = np.clip((th - np.abs(u - cx)) * w * .8 + .5, 0, 1) * (v < end) * (th > .002)
            b = rng.random()
            t = np.clip(.15 + .70 * b * (.6 + .4 * v), 0, 1)
            if tips:            # dyed: some strands to their ends, not all
                t = np.clip(.15 * b + (rng.random() < (.10, .30, .50, 1.0)[c]) * (.25 + .60 * N.step(.05, .7, v)), 0, .9)
            col = np.where((k > a * .6)[..., None], dark + (light - dark) * t[..., None], col)
            a = np.maximum(a, k)
        edge = np.clip(np.minimum(u, 1 - u) * w / 2 - .5, 0, 1)
        a = np.minimum(a * 1.25, 1)
        if c < 3:               # closed between the strands near the root
            a = np.maximum(a, np.clip((.38 - np.abs(u - .5) * (1 + .3 * v)) / .08, 0, 1) * np.clip((.78 - v) / .35, 0, 1) * .95)
        out[:, c * w:(c + 1) * w, :3] = col
        out[:, c * w:(c + 1) * w, 3] = a * edge * N.step(.0, .16, v)          # the roots go into the hair under them
    return out


def strands(man, p, n, seed):
    """-1 .. 1: noise that is drawn out along the hair."""
    q, m = p.copy(), n
    tot = np.zeros(len(p), np.float32)
    big = np.zeros(len(p), np.float32)
    d = flow(man, q, m)
    for k in range(-5, 6):
        x = p + d * k * .0035
        tot += N.value(x, 330, seed)
        big += N.value(x, 120, seed + 1)
    return np.clip(tot / 11 * 2.6, -1, 1), np.clip(big / 11 * 2.0, -1, 1)
