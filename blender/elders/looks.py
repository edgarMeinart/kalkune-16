"""The 4 old people (wire `look` 8 .. 11): bodies, faces, clothes of rural Latvia about 2011. Each function dresses an Elder."""
import math

import numpy as np

from zombies import noise as N, quat as Q
from zombies.human import get_co, set_co, set_weights
from zombies.looks import both
from mathutils import Vector

from . import face
from .body import X, Y, Z, normals

LOOKS = {}


def look(**kw):
    def add(fn):
        kw['dress'], kw['id'] = fn, fn.__name__
        LOOKS[fn.__name__] = kw
        return fn
    return add


SAG = {**both('eyes/*eye-bag-incr', .8), 'mouth/mouth-angles-down': .5, 'ears/l-ear-scale-incr': .6, 'ears/r-ear-scale-incr': .6,
       'mouth/mouth-upperlip-volume-decr': .5, 'mouth/mouth-lowerlip-volume-decr': .3}
WOMAN = {**SAG, 'chin/chin-width-decr': .5, 'chin/chin-jaw-drop-decr': .3, 'head/head-oval': .5}


# ---------------------------------------------------------------------------------------------------------------------
# headwear

def skull(st, pad=.0, neck=False, front=.012):
    """The hull of the head without the nose (with the neck for a scarf)."""
    co, nr = get_co(st.parts['body']), normals(st.parts['body'])
    w = st.weight('body', 'head') + (st.weight('body', 'neck') if neck else 0)
    on = (w > .6) & ((co[:, 1] > st.eye['l'][1] - front) | (co[:, 2] > st.eye['l'][2] + .022))
    return st.hull(co[on] + nr[on] * pad)


def headscarf(st, name='scarf', edge=63, off=.0075, tip=.17, coat=()):
    """A kerchief tied under the chin: arcs from jaw to jaw over the head, a corner that hangs on the back."""
    hull = skull(st, .002, True)
    A = np.array([0, st.chin[1] + .040, st.chin[2] - .002])
    S, T = 49, 26
    psi = np.linspace(0, math.pi, S)

    def pt(b, a, o):
        c = abs(math.cos(a))
        b += math.radians(11 + 11 * N.step(.1, .6, c)) * N.step(1.0, .72, c) * max(1 - max(b - math.radians(edge), 0) / math.radians(205 - edge), 0) * (b > 0)
        d = np.array([math.cos(a), -math.cos(b) * math.sin(a), math.sin(b) * math.sin(a)])
        return A + d * (st.far(hull, A, d) + o)
    rows = []
    bs = np.radians(np.r_[edge + 7, edge + 1.5, edge, edge + 1.5, np.linspace(edge + 6, 205, T)])
    offs = np.r_[.0035, .004, off * .8, off, np.full(T, off)]
    for k, (b, o) in enumerate(zip(bs, offs)):
        row = []
        for a in psi:
            near = math.exp(-(math.sin(a) / .42) ** 2)          # the folds run together at the jaw
            f = .0032 * near * math.sin(b * 21) + .0016 * math.sin(b * 9 + 3 * a) * (k > 3) + .0022 * near
            row.append(pt(b, a, o + f))
        rows.append(row)
    n_head = len(rows)
    tree = st.tree_of('body', *coat)
    outer = st.tree_of(*coat) if coat else None
    H_neck = st.H['neck_01'] * .5 + st.H['head'] * .5
    last = np.array(rows[-1])
    L = .026 + (tip - .026) * np.sin(psi) ** 2.2
    K = 9
    back = []
    p = last.copy()
    for k in range(1, K + 1):
        q = p.copy()
        for i in range(S):
            q[i] = p[i] + np.array([0, .004, -1]) * L[i] / K
            if L[i] < .025:
                continue
            # over the edge of the cardigan, not into its neck
            o = np.array([0, H_neck[1], q[i, 2]])
            r = np.linalg.norm((q[i] - o)[:2])
            w = Q.unit((q[i] - o) * (1, 1, 0))
            far = max((st.far(outer, o - (0, 0, dz), w) for dz in (0, .012, .024)), default=0) if outer else 0
            if r < far + .008 and far < .20:
                q[i] = o + w * min(far + .008, r + .022)
            h, n, _, _ = tree.find_nearest(Vector(q[i]))
            n = np.array(n)
            g = (q[i] - np.array(h)) @ n
            want = .010 + .004 * math.sin(psi[i] * 9 + k * .25)
            if g < want:
                q[i] += n * (want - g)
            q[i, 1] = max(q[i, 1], p[i, 1] - .004)
        back.append(q)
        p = q
    P = np.array(rows + [list(b) for b in back])
    W = np.zeros((P.shape[0], S, len(st.bones)))
    near = st.near_weights(P[n_head:].reshape(-1, 3)).reshape(K, S, -1)
    head = st.bones.index('head')
    W[:n_head, :, head] = 1
    for k in range(K):
        t = N.step(0, .8, (k + 1) / K)
        W[n_head + k] = near[k] * t
        W[n_head + k, :, head] += 1 - t
    st.grid(name, 'cloth', P, W.reshape(-1, len(st.bones)), flip=True)
    # the band under the chin, the knot and its two ends
    band = [[pt(math.radians(b), a, .0055 + .002 * math.sin(b * .9 + a * 3)) for a in psi] for b in np.linspace(-66, -22, 7)]
    st.grid(name, 'cloth', band, {'head': .82, 'neck_01': .18}, flip=True)
    kp = pt(math.radians(-38), math.pi / 2, .010)
    rng = np.random.default_rng(4)
    ball = [kp + Q.unit(rng.normal(size=3)) * (.017, .012, .013) for _ in range(60)]
    st.solid(name, 'cloth', [ball], {'head': .7, 'neck_01': .3}, .003, 3)
    for s in (1, -1):
        rows, p = [], kp + (s * .008, -.004, -.004)
        d = Q.unit(np.array([s * .95, -.25, -1]))
        for k in range(8):
            t = k / 7
            wd = .006 + .019 * math.sin(math.pi * min(t * .72 + .06, 1))
            side = Q.unit(np.cross(d, [0, -1, .2]))
            row = []
            for j in range(5):
                u = (j - 2) / 2
                q = p + side * u * wd + np.array([0, -.004 * math.cos(u * 4 + s), 0])
                h, n, _, _ = tree.find_nearest(Vector(q))
                g = (q - np.array(h)) @ np.array(n)
                if g < .009:
                    q = q + np.array(n) * (.009 - g)
                row.append(q)
            rows.append(row)
            p = np.mean(row, 0) + d * .0105
            d = Q.unit(d + np.array([0, .12, -.25]))
        W = st.near_weights(np.array(rows).reshape(-1, 3))
        k = np.repeat(np.linspace(.9, .25, 8), 5)[:, None]
        W = W * (1 - k)
        W[:, head] += k[:, 0] * .6
        W[:, st.bones.index('neck_01')] += k[:, 0] * .4
        st.grid(name, 'cloth', rows, W)
    # hidden: the head behind the edge of the kerchief
    y0, z0 = A[1], A[2]
    st.hide.setdefault('body', []).append(lambda co: (st.weight('body', 'head') > .5) & (np.degrees(np.arctan2(co[:, 2] - z0, -(co[:, 1] - y0))) > edge + 30) & (co[:, 2] > z0 + .01)
                                          & (co[:, 1] > st.eye['l'][1] + .02))


def rings(st, name, kind, hull, rows, n=48, tilt=0.0, cap=True, lobes=None):
    """A hat: rows of (height over the brow line, out from the skull, factor) round the head. `tilt` = m lower at the back."""
    cy = (st.eye['l'][1] + .095 * st.S / 1.77)
    zb = st.eye['l'][2]
    P = []
    a = np.arange(n) / n * 2 * np.pi
    for h, o, k in rows:
        row = []
        for w in a:
            d = np.array([math.cos(w), math.sin(w), 0])
            back = (1 + math.sin(w)) / 2
            z = zb + h - tilt * back
            c = np.array([0, cy, z])
            r = st.far(hull, c, d)
            r = (r + o) * k if r else 0
            if lobes:
                r += lobes(w, h) * (k > .3)
            row.append(c + d * r)
        P.append(row)
    P = np.array(P)
    st.grid(name, kind, P, {'head': 1.0}, close_u=True, cap=cap)
    return P, cy, zb


# ---------------------------------------------------------------------------------------------------------------------
# clothes

def torso(st, wrist=.95, low=None, high=None, test=None):
    """keep and cuts of `Elder.shell` for a jacket: to the wrists, from `high` (neck) down to `low`."""
    H = st.H
    cuts = []
    for s in 'lr':
        a, b = H['lowerarm_' + s], H['hand_' + s]
        k = 1 if s == 'l' else -1
        cuts.append((a + (b - a) * wrist, b - a, lambda c, k=k: c[0] * k > abs(H['upperarm_l'][0]) + .05))
    n = Q.unit(H['neck_01'] - H['spine_03'] + (0, -.055, 0))
    nk = H['neck_01'] + n * (high if high is not None else .012)
    st.neck_cut = nk, n
    cuts.append((nk, n, lambda c: abs(c[0]) < .13 and c[2] > H['spine_03'][2]))
    cuts.append(((0, 0, low), (0, 0, -1), lambda c: abs(c[0]) < .26 and c[2] < low + .12))

    def keep(co, w):
        return (w('spine', 'pelvis', 'clavicle', 'upperarm', 'lowerarm', 'neck', 'thigh', 'hand', 'thumb') > .35) & (co[:, 2] > low - .09) & (w('head') < .4) \
            & (w('hand', 'thumb', 'index', 'middle', 'ring', 'pinky') < .75)
    return dict(keep=keep, cuts=cuts), nk, n


def trousers(st, top, low, ease=.016, name='trousers'):
    keep = lambda co, w: (w('thigh', 'calf', 'pelvis', 'spine_01', 'foot') > .5) & (co[:, 2] > low - .06) & (co[:, 2] < top + .06) & (w('hand', 'thumb', 'lowerarm', 'index', 'middle', 'ring', 'pinky') < .1)
    cuts = [((0, 0, top), (0, 0, 1), lambda c: c[2] > top - .08), ((0, 0, low), (0, 0, -1), lambda c: c[2] < low + .08)]
    return st.shell(name, keep, cuts, ease, trunk=.5, smooth=9, rim=0, limit=True, fill=3)


def collar(st, part, nk, n, stand=.030, fall=.045, out=.007, gap=.35, name='collar', kind='cloth', spread=.012):
    """A turned collar on the neck edge of `part`; open at the front by `gap` radians."""
    ob = st.parts[part]
    co = get_co(ob)
    u = Q.unit(np.cross(n, X))
    u = u if u[1] < 0 else -u          # to the front
    v = np.cross(n, u)
    v = v if v[0] > 0 else -v
    d = co - nk
    h = d @ n
    r = d - np.outer(h, n)
    on = (np.abs(h) < .022) & (np.linalg.norm(r, axis=1) < .13)
    ang = np.arctan2(r[on] @ v, r[on] @ u)
    rad = np.linalg.norm(r[on], axis=1)
    J = 40
    a = np.linspace(gap, 2 * np.pi - gap, J)
    R = np.array([np.median(rad[np.argsort(np.abs(np.angle(np.exp(1j * (ang - t)))))[:8]]) for t in a])
    for _ in range(3):
        R[1:-1] = (R[:-2] + 2 * R[1:-1] + R[2:]) / 4
    f = np.abs(np.angle(np.exp(1j * a)))        # 0 at the front
    way = np.outer(np.cos(a), u) + np.outer(np.sin(a), v)
    tree = st.tree_of('body', part)
    rows = []
    prof = [(-.010, .002), (stand * .5, .003), (stand * .92, .005), (stand, .010), (stand * .85, .017)]
    prof += [(stand * .85 - fall * t, .018 + spread * t) for t in (.3, .6, .85, 1.0)]
    for i, (hh, o) in enumerate(prof):
        fr = N.step(1.3, .25, f)
        hx = hh * (1 - .35 * fr * (i in (1, 2))) - (i > 4) * .014 * fr * (i - 4) / 4
        row = nk + way * (R * (1 - .16 * min(max(hh, 0) / .03, 1)) + o)[:, None] + np.outer(hx, n)
        if i > 4:
            for j in range(J):
                p, m, _, _ = tree.find_nearest(Vector(row[j]))
                g = (row[j] - np.array(p)) @ np.array(m)
                if g < out:
                    row[j] += np.array(m) * (out - g)
        if gap < 0:         # one end lies over the other
            row = row + way * (.0045 * np.linspace(1, 0, J) ** 2)[:, None]
        rows.append(row)
    st.grid(name, kind, rows, 'body')
    if name == 'collar':
        st.fix_winding(name, nk)


def buttons(st, part, xs, zs, r=.011, name='buttons', depth=.004):
    tree = st.tree_of(part)
    for x in xs:
        for z in zs:
            h, n, _, _ = tree.ray_cast(Vector((x, -.8, z)), Vector((0, 1, 0)))
            if h is None:
                continue
            h, n = np.array(h), np.array(n)
            n = n if n[1] < 0 else -n
            u = Q.unit(np.cross(n, Z))
            v = np.cross(n, u)
            a = np.arange(10) / 10 * 2 * np.pi
            rows = [[h + n * o + (u * math.cos(w) + v * math.sin(w)) * r * k for w in a] for o, k in ((-.002, 1), (depth * .7, 1), (depth, .85), (depth * .7, .6))]
            st.grid(name, 'hard', rows, st.near_weights(np.array(rows).reshape(-1, 3)), close_u=True, cap=True)


def shawl(st, nk, n, r=.014, name='shawl'):
    """A knitted scarf wound round the neck: a fat ring over the collar edge, one end on the chest."""
    co = get_co(st.parts['body'])
    u = Q.unit(np.cross(n, X))
    u = u if u[1] < 0 else -u
    v = np.cross(n, u)
    hull = st.hull(co[(st.weight('body', 'neck') > .3) & (np.linalg.norm(co - nk, axis=1) < .12)])
    J, K = 36, 12
    P = []
    for j in range(J):
        a = 2 * np.pi * j / J
        d = np.cos(a) * u + np.sin(a) * v
        c0 = nk + n * (.016 + .004 * math.sin(2 * a + 1))
        R = st.far(hull, c0, d) + r * .75
        c = c0 + d * R - n * .010 * max(math.cos(a), 0)
        rr = r * (1 + .10 * math.sin(3 * a) + .08 * math.sin(7 * a + 2))
        P.append([c + d * math.cos(b) * rr * .85 + n * math.sin(b) * rr * 1.45 + 0 * v for b in np.arange(K) / K * 2 * np.pi])
    P.append(P[0])
    P = np.array(P).transpose(1, 0, 2)
    P = np.concatenate([P, P[:1]])
    st.grid(name, 'cloth', P, 'body')
    st.fix_winding(name, None)


# ---------------------------------------------------------------------------------------------------------------------
# hair

def grey_hair(st, below):
    """(where, flow) of the cards of short hair on the back and the sides of the head under a hat."""
    e = st.eye['l']
    s = st.S / 1.77

    def where(co, nr):
        y, z = co[:, 1] - e[1], co[:, 2] - e[2]
        line = .050 * s + .35 * np.clip(-z, 0, .05)        # the hair line at the temple
        earhole = np.exp(-(((y - .092 * s) / (.026 * s)) ** 2 + ((z + .012) / (.034 * s)) ** 2)) > .35
        return (st.weight('body', 'head') > .8) & (y > line) & (co[:, 2] < below + .015) & (z > -.052 * s - .15 * np.clip(y - .13, 0, 1)) & ~earhole
    flow = lambda co, nr: np.stack([nr[:, 0] * .15, np.full(len(co), .55), np.full(len(co), -.85)], 1)
    return where, flow


def brows(st, count=46, length=.013, strip=(1, 2), seed=5, up=.0165, width=.0045):
    e = st.eye['l']

    def where(co, nr):
        x, z = np.abs(co[:, 0]) - e[0], co[:, 2] - e[2]
        line = up - .0016 * ((x + .004) / .012) ** 2 - .10 * np.clip(x, 0, 1)
        return (np.abs(z - line) < .0034) & (x > -.019) & (x < .021) & (co[:, 1] < e[1] + .02) & (nr[:, 1] < -.2)
    flow = lambda co, nr: np.stack([np.sign(co[:, 0]) * 1.0, np.full(len(co), -.12), .25 - 14 * (np.abs(co[:, 0]) - .022)], 1)
    st.cards(count, where, flow, length, width, seed, 3, strip, .0012, .10, .9, .0012, taper=.5, weights=head_only(st))


def head_only(st):
    w = np.zeros(len(st.bones))
    w[st.bones.index('head')] = 1
    return w


# ---------------------------------------------------------------------------------------------------------------------
# the looks

WOOL = dict(rough=.92)


@look(no=8, body='f', macro=dict(weight=.66, muscle=.30, height=.40), age=1.0, skin='old_caucasian_female', clothes=[], bend=dict(hump=.018, head=(.018, .016), belly=.02),
      targets={**WOMAN, 'nose/nose-point-down': .5, 'nose/nose-volume-incr': .35, 'cheek/l-cheek-volume-incr': .3, 'cheek/r-cheek-volume-incr': .3, 'head/head-fat-incr': .25,
               'breast/breast-volume-vert-down': .8},
      budget=dict(body=6800, scarf=3400, cardigan=4600, skirt=2200, apron=900, boots=2600, buttons=240),
      hair=(.80, .79, .77), seed=8)
def e8(st):
    """An old woman in a flowered kerchief, a knitted cardigan, a skirt with an apron, felt boots in galoshes."""
    S = st.S
    st.boots('boots', .30 * S / 1.66, .013, shaft=.020, toe=.004, wide=1.12)
    # the skirt under the cardigan
    zc = .51 * S
    keep = lambda co, w: (w('pelvis', 'spine_01', 'thigh') > .5) & (co[:, 2] > zc - .08) & (co[:, 2] < .60 * S) & (w('lowerarm', 'hand', 'thumb', 'index', 'middle', 'ring', 'pinky') < .1)
    st.shell('skirt', keep, [((0, 0, zc), (0, 0, -1), lambda c: c[2] < zc + .09), ((0, 0, 0.545 * S), (0, 0, 1), lambda c: c[2] > .52 * S)], .010, trunk=1.0, smooth=9,
             skirt=dict(z0=zc, z1=.215 * S, flare=.17, ease=.018, pleats=15, amp=.0055), fill=8)
    t, nk, n = torso(st, .93, .51 * S, .028)
    st.shell('cardigan', t['keep'], t['cuts'], lambda co: .017 + .008 * N.step(.60 * S, .50 * S, co[:, 2]) + .004 * N.step(.24, .34, np.abs(co[:, 0])), trunk=.95, smooth=9, fill=10, rim=.02,
             skirt=dict(z0=.51 * S, z1=.455 * S, flare=.12, ease=.034, rows=5))
    st.apron('apron', 'skirt', .475 * S, .275 * S, .80)
    st.hide['skirt'] = [lambda co: co[:, 2] > .478 * S]
    headscarf(st, coat=('cardigan',))
    buttons(st, 'cardigan', (.006,), np.linspace(.51 * S, .76 * S, 6), .0095)


@look(no=9, body='f', macro=dict(weight=.48, muscle=.30, height=.45), age=1.0, skin='old_caucasian_female', clothes=[], bend=dict(hump=.014, head=(.020, .012), belly=.012),
      targets={**WOMAN, 'nose/nose-hump-incr': .5, 'nose/nose-scale-vert-incr': .3, **both('cheek/*cheek-volume-decr', .5), **both('cheek/*cheek-bones-incr', .5), 'neck/neck-scale-horiz-decr': .3,
               'breast/breast-volume-vert-down': .6},
      budget=dict(body=6600, coat=6800, collar=1100, shawl=1300, boots=2400, buttons=300, hairshell=1700, bun=900, glasses=520),
      hair=(.80, .77, .72), seed=9)
def e9(st):
    """An old woman with a grey bun and glasses, a wool coat to the knee, a knitted scarf, low boots."""
    S = st.S
    st.boots('boots', .155 * S, .008, shaft=.016, toe=.008, wide=1.0)
    zc = .51 * S
    t, nk, n = torso(st, .95, zc, .010)
    st.shell('coat', t['keep'], t['cuts'], lambda co: .017 + .004 * N.step(.60 * S, .50 * S, co[:, 2]), trunk=.95, smooth=9, fill=10, rim=.03,
             skirt=dict(z0=zc, z1=.285 * S, flare=.13, ease=.024, pleats=7, amp=.004))
    collar(st, 'coat', nk, n, .020, .075, .008, .42, spread=.030)
    shawl(st, nk, n)
    buttons(st, 'coat', (.030, -.045), np.linspace(.46 * S, .70 * S, 4), .0135)
    bun(st)
    glasses(st)


@look(no=10, body='m', macro=dict(weight=.50, muscle=.42, height=.50), age=1.0, skin='old_caucasian_male', clothes=[], bend=dict(hump=.016, head=(.012, .012), belly=.02),
      targets={**SAG, 'nose/nose-volume-incr': .6, 'nose/nose-hump-incr': .4, 'nose/nose-point-down': .4, **both('cheek/*cheek-bones-incr', .5), 'chin/chin-prominent-incr': .4,
               'head/head-square': .4, 'forehead/forehead-nubian-incr': .3},
      budget=dict(body=6200, jacket=6000, collar=900, trousers=3000, boots=2600, cap=1300, buttons=240),
      hair=(.74, .71, .66), seed=10)
def e10(st):
    """An old man in a flat cap and a quilted jacket, dark trousers in high leather boots, a grey moustache."""
    S = st.S
    st.boots('boots', .245 * S, .010, shaft=.017, toe=.012, wide=1.04)
    trousers(st, .56 * S, .20 * S, lambda co: .006 + .011 * N.step(.245 * S, .30 * S, co[:, 2]))
    st.hide['trousers'] = [lambda co: co[:, 2] < .232 * S]
    t, nk, n = torso(st, .94, .51 * S, .014)
    st.shell('jacket', t['keep'], t['cuts'], lambda co: .024 + .009 * N.step(.24, .34, np.abs(co[:, 0])), trunk=.95, smooth=9, fill=10, rim=.03,
             skirt=dict(z0=.51 * S, z1=.435 * S, flare=.06, ease=.030, rows=6, stiff=.10))
    collar(st, 'jacket', nk, n, .040, .006, .008, -.14, spread=.0)
    buttons(st, 'jacket', (.012,), np.linspace(.50 * S, .775 * S, 6), .0115)
    flat_cap(st)


@look(no=11, body='m', macro=dict(weight=.40, muscle=.34, height=.55), age=1.0, skin='old_caucasian_male', clothes=[], bend=dict(hump=.022, head=(.018, .014), belly=.008),
      targets={**SAG, 'nose/nose-scale-vert-incr': .5, 'nose/nose-hump-incr': .6, **both('cheek/*cheek-volume-decr', .8), 'head/head-rectangular': .5, 'forehead/forehead-temple-decr': .6},
      budget=dict(body=5800, coat=7000, collar=1200, trousers=1600, boots=2400, hat=2000, beard=700, buttons=260, shawl=1100),
      hair=(.84, .83, .81), seed=11)
def e11(st):
    """An old man with a full grey beard, a knitted hat, a worn long coat, trousers over boots."""
    S = st.S
    st.boots('boots', .13 * S, .009, shaft=.009, toe=.012, wide=1.04)
    trousers(st, .56 * S, .052 * S, lambda co: .018 + .008 * N.step(.20 * S, .08 * S, co[:, 2]))
    st.hide['boots'] = [lambda co: co[:, 2] > .085 * S]
    zc = .51 * S
    t, nk, n = torso(st, .95, zc, .010)
    st.shell('coat', t['keep'], t['cuts'], lambda co: .020 + .005 * N.step(.60 * S, .50 * S, co[:, 2]), trunk=.95, smooth=9, fill=10, rim=.03,
             skirt=dict(z0=zc, z1=.315 * S, flare=.09, ease=.030, pleats=5, amp=.004))
    collar(st, 'coat', nk, n, .024, .080, .009, .42, spread=.034)
    shawl(st, nk, n)
    buttons(st, 'coat', (.012,), np.linspace(.47 * S, .70 * S, 4), .0135)
    knit_hat(st)
    beard_core(st)


def flat_cap(st):
    hull = skull(st, .003)
    s = st.S / 1.77
    zb = st.eye['l'][2]
    top = st.far(hull, np.array([0, st.eye['l'][1] + .095 * s, zb]), Z) + .004
    h0 = .043 * s
    T = top + .004 + .016        # the tilt lowers the back of the crown again
    rows = [(h0 + .012, .001, 1), (h0, .001, 1), (h0 - .001, .0055, 1), (h0 + .012, .0065, 1), (h0 + .026, .0065, 1), (h0 + .029, .010, 1), (h0 + .034, .019, 1),
            (h0 + .044, .025, 1), (h0 + .055, .024, 1), (h0 + .064, .017, 1)]
    P, cy, _ = rings(st, 'cap', 'cloth', hull, rows, 48, .026 * s, cap=False, lobes=lambda w, h: (.010 * max(-math.sin(w), 0) ** 3 * (h > h0 + .03) + .0012 * math.sin(7 * w + 9 * h * 10) * (h > h0 + .03)))
    # the crown goes over the skull
    rim = P[-1]
    c = rim.mean(0)
    rs = []
    for k in (1.0, .86, .68, .48, .28, .12):
        row = []
        for j, p in enumerate(rim):
            q = c + (p - c) * k
            q[2] = p[2] * k + c[2] * (1 - k) + (T - .016 - (c[2] - zb)) * (1 - k ** 2.4) * .92
            d = Q.unit(q - np.array([0, cy, zb]))
            r = st.far(hull, np.array([0, cy, zb]), d) + .006
            if np.linalg.norm(q - (0, cy, zb)) < r:
                q = np.array([0, cy, zb]) + d * r
            q[2] += .0016 * math.sin(5 * j / 48 * 6.283 + k * 7) * (k < 1)
            row.append(q)
        rs.append(row)
    st.grid('cap', 'cloth', rs, {'head': 1.0}, close_u=True, cap=True)
    # the peak
    front = np.array([p for p in P[3]])
    a = np.linspace(-1.06, 1.06, 25)
    up_, dn = [], []
    for t in np.linspace(0, 1, 6):
        r1, r2 = [], []
        for w in a:
            ang = -math.pi / 2 + w
            j = (ang % (2 * math.pi)) / (2 * math.pi) * 48
            j0 = int(j)
            b = front[j0] * (1 - j + j0) + front[(j0 + 1) % 48] * (j - j0)
            d = Q.unit((b - (0, cy, 0)) * (1, 1, 0)) * .35 + np.array([0, -.65, 0])
            ln = .047 * s * max(math.cos(w * 1.48), 0) ** .55
            q = b + Q.unit(d) * ln * t + np.array([0, 0, -.011 * t - .005 * t * t - .012 * (w / 1.06) ** 2 * t])
            r1.append(q + (0, 0, .0045 * (1 - t ** 6)))
            r2.append(q - (0, 0, .001))
        up_.append(r1)
        dn.append(r2)
    st.grid('cap', 'cloth', up_, {'head': 1.0}, flip=False)
    st.grid('cap', 'cloth', dn, {'head': 1.0}, flip=True)
    st.hat_line = zb + h0
    lim = zb + h0 + .012
    st.hide.setdefault('body', []).append(lambda co: (co[:, 2] > lim) & (st.weight('body', 'head') > .5))


def knit_hat(st):
    hull = skull(st, .003)
    s = st.S / 1.77
    zb = st.eye['l'][2]
    cy = st.eye['l'][1] + .095 * s
    h0 = .034 * s
    rows = [(h0 + .014, .001, 1), (h0, .0015, 1), (h0 - .003, .006, 1), (h0 + .002, .011, 1), (h0 + .022, .0135, 1), (h0 + .042, .0130, 1), (h0 + .046, .009, 1), (h0 + .044, .0065, 1),
            (h0 + .052, .008, 1)]
    P, cy, _ = rings(st, 'hat', 'cloth', hull, rows, 48, .034 * s, cap=False, lobes=lambda w, h: .0012 * math.sin(3 * w + 60 * h))
    c0 = np.array([0, cy, zb + .02])
    rs = [P[-1]]
    e0 = np.array([math.asin(np.clip(Q.unit(p - c0)[2], -1, 1)) for p in P[-1]])
    for t in np.linspace(.14, .97, 9):
        row = []
        for j, p in enumerate(P[-1]):
            w = j / 48 * 2 * math.pi
            el = e0[j] + (math.pi / 2 - e0[j]) * t
            d = np.array([math.cos(w) * math.cos(el), math.sin(w) * math.cos(el), math.sin(el)])
            r = st.far(hull, c0, d) + .009 + .013 * math.sin(math.pi * min(t, 1) * .6) + .0015 * math.sin(4 * w + 8 * t)
            row.append(c0 + d * r + (0, .010 * t * t, 0))
        rs.append(row)
    st.grid('hat', 'cloth', rs, {'head': 1.0}, close_u=True, cap=True)
    st.hat_line = zb + h0
    lim = zb + h0 + .014
    st.hide.setdefault('body', []).append(lambda co: (co[:, 2] > lim) & (st.weight('body', 'head') > .5))


def beard_area(st):
    """True for the points of a head where a full beard grows."""
    m, c = st.lips, st.chin

    def fn(co):
        x, y, z = np.abs(co[:, 0]), co[:, 1] - m[1], co[:, 2] - m[2]
        cheek = -.004 + .60 * np.clip(y - .020, 0, .2) - .10 * np.clip(.03 - x, 0, 1)        # upper edge of the beard
        mouth = (x < .024) & (z > -.0065)
        return (z < cheek) & (co[:, 2] > c[2] - .022) & (y < .092) & ~mouth & (co[:, 1] < c[1] + .062)
    return fn


def beard_core(st):
    """The closed body of the beard under its strands: it keeps its shape far away, where the strands go."""
    area, m, c = beard_area(st), st.lips, st.chin
    ob = st.shell('beard', lambda co, w: area(co) & area(co + (0, 0, .013)) & (w('head', 'neck') > .7), (), .006, trunk=0, smooth=6, rim=0, limit=False)
    co = get_co(ob)
    k = N.step(m[2] - .008, c[2] + .004, co[:, 2]) * N.step(.095, .020, co[:, 1] - m[1])
    mid = N.step(.055, .0, np.abs(co[:, 0]))
    co = co + np.stack([co[:, 0] * -.12 * k, -.006 * k, -(.014 + .034 * mid) * k], 1)
    set_co(ob, co)
    set_weights(ob, np.tile(head_only(st), (len(co), 1)), st.bones)


def scalp_line(st):
    """How far (m) a point of the head is behind the hair line of a woman with combed back hair."""
    e, s = st.eye['l'], st.S / 1.66

    def fn(co):
        x, y, z = np.abs(co[:, 0]), co[:, 1] - e[1], co[:, 2] - e[2]
        # over the forehead by height, at the temple and the ear by depth, on the neck by height
        fore = z - (.064 * s - .16 * x) + .0
        side = y - (.040 * s + .30 * np.clip(.03 - z, 0, .06))
        a = np.where(z > .02 * s, np.maximum(fore, side), side)
        ear = np.hypot((y - .087 * s) / 1.0, (z + .012 * s) / 1.35) - .024 * s
        nape = z + .062 * s + .10 * np.clip(y - .12, 0, 1)
        return np.minimum(np.minimum(a, np.where(z < .022 * s, ear, 1)), nape)
    return fn


def bun(st):
    """Grey hair combed back over the ears to a knot low on the back of the head."""
    s = st.S / 1.66
    line = scalp_line(st)
    e = st.eye['l']

    def keep(co, w):
        return (line(co) > -.004) & (w('head') > .5)
    st.shell('hairshell', keep, (), lambda co: .0018 + .0095 * N.step(.0, .032, line(co)), trunk=0, smooth=3, rim=0, limit=False, fill=6)
    st.shell_line = line
    co = get_co(st.parts['body'])
    c = np.array([0, co[(st.weight('body', 'head') > .8)][:, 1].max() + .014, e[2] + .012 * s])
    st.bun_at = c
    rng = np.random.default_rng(3)
    u = Q.unit(rng.normal(size=(160, 3)))
    st.solid('bun', 'hair', [c + u * (.036, .026, .034)], {'head': 1.0}, .004, 3)


def glasses(st):
    """Thin metal frames with large round-cornered lenses (frames only)."""
    e, r = st.eye['l'], st.er
    co = get_co(st.parts['body'])
    y = min(co[(np.abs(co[:, 0] - e[0]) < .02) & (np.abs(co[:, 2] - e[2]) < .022)][:, 1].min(), e[1] - r) - .004
    a = np.arange(22) / 22 * 2 * np.pi
    for s in (1, -1):
        P = []
        for w in np.r_[a, a[0]]:
            cw, sw = math.cos(w), math.sin(w)
            k = (abs(cw) ** 2.8 + abs(sw) ** 2.8) ** (-1 / 2.8)
            q = np.array([s * (e[0] + .003) + s * cw * k * .0245, y + .010 * max(cw, 0) ** 2 + .003 * sw, e[2] - .005 + sw * k * .0195])
            nrm = np.array([s * cw, 0, sw])
            P.append([q + nrm * .0011 * math.cos(b) + Y * .0013 * math.sin(b) for b in np.arange(4) / 4 * 2 * np.pi])
        P = np.array(P).transpose(1, 0, 2)
        st.grid('glasses', 'hard', np.concatenate([P, P[:1]]), {'head': 1.0}, flip=s < 0)
        ear = np.array([s * (np.abs(co[(np.abs(co[:, 1] - e[1] - .058) < .006) & (np.abs(co[:, 2] - e[2] - .006) < .008)][:, 0]).max() + .0035), e[1] + .080, e[2] + .008])
        p0 = np.array([s * (e[0] + .0275), y + .010, e[2] + .004])
        mid = np.array([ear[0] * .98, (p0[1] * .55 + ear[1] * .45), e[2] + .006])
        path = np.array([p0, p0 * .5 + mid * .5 + (s * .003, -.004, 0), mid, ear * .6 + mid * .4, ear, ear + (0, .014, -.012)])
        bar(st, 'glasses', path, .0013)
    bar(st, 'glasses', np.array([(-.0085, y - .001, e[2] + .003), (-.004, y - .003, e[2] + .006), (.004, y - .003, e[2] + .006), (.0085, y - .001, e[2] + .003)]), .0012)


def bar(st, name, path, r):
    t = Q.unit(np.gradient(path, axis=0))
    P = []
    for p, d in zip(path, t):
        u = Q.unit(np.cross(d, Z))
        v = np.cross(d, u)
        P.append([p + (u * math.cos(b) + v * math.sin(b)) * r for b in np.arange(4) / 4 * 2 * np.pi])
    P = np.array(P).transpose(1, 0, 2)
    st.grid(name, 'hard', np.concatenate([P, P[:1]]), {'head': 1.0})


# ---------------------------------------------------------------------------------------------------------------------
# after `refine`: folds and hair

def finish(st):
    i = st.look['id']
    # what a coat covers is not there: two layers with other weights would cut through each other
    hem = {'e8': .29, 'e9': .355, 'e10': .49, 'e11': .385}[i] * st.S
    nk, nn = st.neck_cut
    nape = {'e8': .0, 'e10': .03}.get(i)
    trunk = st.weight('body', 'pelvis', 'spine', 'thigh', 'calf', 'clavicle', 'upperarm') > .5
    neck = st.weight('body', 'head', 'neck', 'spine_03', 'clavicle') > .6
    st.hide.setdefault('body', []).append(lambda co: (trunk & (co[:, 2] > hem) & ((co - nk) @ nn < -.006)) | (neck & ((co - nk) @ nn < .002) & (np.abs(co[:, 0]) < .2) & (co[:, 2] > hem)))
    if nape is not None:
        st.hide['body'].append(lambda co: neck & (co[:, 1] > nk[1] + .012) & ((co - nk) @ nn < nape + .03 * (i == 'e8')) & (co[:, 2] > hem))
    if 'trousers' in st.parts:
        st.hide.setdefault('trousers', []).append(lambda co: co[:, 2] > hem)
    low = st.co['boots'][:, 2].max() - .014 if i != 'e11' else .06 * st.S
    st.hide.setdefault('body', []).append(lambda co: (co[:, 2] < low) & (np.abs(co[:, 1] - st.H['calf_l'][1]) < .3) & (np.abs(co[:, 0]) < .35))
    L = st.marks_of_face()
    co, nr = st.co['body'], st.nr['body']
    st.co['body'] = co + nr * (face.shape(co, L, 1.0 if st.look['body'] == 'm' else .9) * (st.weight('body', 'head') > .5))[:, None]
    st.push('body')
    fold = dict(cardigan=(.0030, .007, 0), coat=(.0035, .007, 0), jacket=(.003, .006, 0), trousers=(.005, 0, .010), skirt=(.003, 0, 0), apron=(.003, 0, 0), scarf=(.0018, 0, 0), shawl=(.004, 0, 0))
    for k, (a, e, n) in fold.items():
        if k in st.parts:
            st.crease(k, a, st.look['seed'], e, n, hang=.007 if k in ('coat', 'skirt', 'apron', 'cardigan') else 0)
    e = st.eye['l']
    m = st.lips
    if i == 'e8':
        brows(st, 34, .009, (1, 2), 5, width=.0038)
    if i == 'e9':
        brows(st, 34, .009, (1, 2), 5, width=.0036)
        line = st.shell_line
        b = st.bun_at
        off_ear = lambda co: (np.abs(co[:, 0]) < .058) | (co[:, 2] > e[2] + .034)
        root = lambda co, nr: (line(co) < .009) & off_ear(co)

        def back(co, nr):       # combed over the skull to the knot
            d = Q.unit(b - co) + np.array([0, 0, .7]) * N.step(-.2, -.9, nr[:, 1])[:, None] + np.array([0, 0, .5]) * N.step(b[2], b[2] - .04, co[:, 2])[:, None]
            return Q.unit(d - nr * (d * nr).sum(1, keepdims=True))
        soft = lambda co, nr: (np.abs(line(co) - .002) < .004) & off_ear(co) & (st.weight('body', 'head') > .6)
        st.cards(150, root, lambda co, nr: back(co, nr) + nr * .03, .045, .012, 31, 5, (0,), .0012, .03, 1.0, .0045, hug=.002, on='hairshell', weights=head_only(st))
        st.cards(90, soft, lambda co, nr: back(co, nr) + nr * .02, .022, .008, 34, 3, (3,), .0010, .06, 1.0, .004, hug=.003, weights=head_only(st))
        st.cards(7, lambda co, nr: soft(co, nr) & (np.abs(co[:, 0]) > .035), lambda co, nr: Q.unit(b - co) * .5 + nr * .5 + (0, 0, -.5), .060, .006, 32, 6, (3,), .003, .10, .5, .01, weights=head_only(st))
        st.cards(26, lambda co, nr: np.ones(len(co)), lambda co, nr: np.cross(nr, Y) + nr * .25, .035, .010, 33, 4, (0, 3), .002, .12, .8, .012, on='bun', weights=head_only(st))
    if i in ('e10', 'e11'):
        where, flow = grey_hair(st, st.hat_line)
        st.cards(230 if i == 'e10' else 260, where, flow, .022 if i == 'e10' else .040, .010, 41, 3, (1, 2), .0022, .06, .8, .0045, weights=head_only(st))
        brows(st, 60, .016 if i == 'e10' else .018, (1, 2), 5, width=.0055)
        # the moustache
        n = st.nose
        lip = lambda co, nr: (np.abs(co[:, 0]) < .031) & (co[:, 2] < n[2] - .0085 - .10 * np.abs(co[:, 0])) & (co[:, 2] > m[2] + .0035 - .18 * np.abs(co[:, 0])) & (co[:, 1] < m[1] + .030) & (nr[:, 1] < -.2)
        st.cards(120, lip, lambda co, nr: np.stack([co[:, 0] * 38 + np.sign(co[:, 0]) * .12, np.full(len(co), -.35), np.full(len(co), -.8)], 1), .020 if i == 'e10' else .024, .0075, 51, 4, (1, 2), .0022, .07, .75, .0022, weights=head_only(st))
    if i == 'e11':
        c, beard = st.chin, beard_area(st)
        st.cards(170, lambda co, nr: beard(co) & (st.weight('body', 'head', 'neck') > .7), lambda co, nr: nr * .55 + np.stack([co[:, 0] * 3, np.full(len(co), -.10), np.full(len(co), -.9)], 1), lambda co: .034 + .040 * N.step(.05, .0, np.abs(co[:, 0])) * N.step(m[2] + .01, c[2] + .01, co[:, 2]), .013, 61, 5, (1, 2), .003, .08, .72, .0048, weights=head_only(st))
        st.cards(250, lambda co, nr: np.ones(len(co)), lambda co, nr: nr * .30 + np.stack([co[:, 0] * 3, np.full(len(co), -.05), np.full(len(co), -1.0)], 1),
                 lambda co: .034 + .016 * N.step(.05, .0, np.abs(co[:, 0])), .014, 62, 4, (1, 2), .002, .07, .75, .005, on='beard', weights=head_only(st))
