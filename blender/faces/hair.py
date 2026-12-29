"""The hair of the young men: which way it lies, its cards over the volume of mesh.py, and the picture of its strands."""
import numpy as np
from scipy.spatial import cKDTree

from zombies import noise as N

from .mesh import unit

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
    elif kind in PART:
        t = np.where(a > PART[kind], 1., -1.)
        low = N.step(.10, .045, h)
        d = v(t * 1.0, (-.55 if kind == 'sweep' else -.12) * (1 - low), -.35 - 1.2 * low)
    else:           # from the crown to all sides, a fringe over the forehead
        crown = man.c + (0, .055, .10)
        d = p - crown + v(-.012 * N.step(.0, .03, -p[:, 1] + man.c[1]), 0, -.02)
    d = np.asarray(d, float)
    if kind not in PART and kind != 'crown':
        d = d * (1 - side)[:, None] + down * side[:, None]
        d = d * (1 - back)[:, None] + v(0, .1, -1) * back[:, None]
    elif kind in PART:
        d = d * (1 - back)[:, None] + v(0, .15, -1) * back[:, None]
    d = d - n * (d * n).sum(1, keepdims=True)
    return unit(d)


def cards(man, seg=4):
    """Ribbons of strands over the hair; dict of the arrays p, n, uv, f."""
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
    want = 340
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

    def grow(size):
        x, n = top[pick] - tn[pick] * .001, tn[pick]
        path, ns = [x], [n]
        d = unit(flow(man, x, n) + wob)
        free = np.ones(len(pick))
        for s in range(seg):
            d = unit(d * .45 + unit(flow(man, x, n) + wob * .7) * .55 + n * (.08 if s == 0 else 0))
            x = x + d * (size / seg)[:, None]
            _, k = tree.query(x)
            free = np.where((dep[k] < -L.get('over', .004)) & (free > s / seg), s / seg, free)
            m = tn[k]
            g = ((x - top[k]) * m).sum(1)
            lift = lift0 * (1 + .5 * s)
            # it lies on the head, and hangs a little off it at the end
            far = lift + .003 * (s / seg)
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
    t = unit(np.gradient(P, axis=1))
    sd = unit(np.cross(t, M) + M * rng.normal(0, .18, (len(pick), 1, 1)))
    s = np.arange(seg + 1) / seg
    w = width * (1 - .55 * s ** 2)[None, :, None] * .5
    a, b = P - sd * w, P + sd * w
    out = unit(M * .55 + unit(P - head) * .45)
    col, flip = rng.integers(0, 4, len(pick)), rng.random(len(pick)) < .5
    u0 = (col[:, None] + np.where(flip, .98, .02)[:, None]) / 4
    u1 = (col[:, None] + np.where(flip, .02, .98)[:, None]) / 4
    v = np.tile(s * .98 + .01, (len(pick), 1))
    p = np.stack([a, b], 2).reshape(-1, 3)
    uv = np.stack([np.stack([np.broadcast_to(u0, v.shape), v], 2), np.stack([np.broadcast_to(u1, v.shape), v], 2)], 2).reshape(-1, 2)
    nr = np.stack([unit(out - sd * .2), unit(out + sd * .2)], 2).reshape(-1, 3)
    i = np.arange(len(pick))[:, None] * 2 * (seg + 1) + np.arange(seg)[None] * 2
    i = i.ravel()
    return dict(p=p, n=nr, uv=uv, f=np.concatenate([np.stack([i, i + 1, i + 3], 1), np.stack([i, i + 3, i + 2], 1)]))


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
                t = np.clip(.15 * b + (rng.random() < (.10, .30, .55, .42)[c]) * (.25 + .60 * N.step(.05, .7, v)), 0, .9)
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
